from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.db import IntegrityError, transaction
from django.db.models import Count
from django import forms
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, UserCreationForm
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.utils.http import url_has_allowed_host_and_scheme
from django.contrib.auth import update_session_auth_hash
from django.urls import reverse
from datetime import date, timedelta
import calendar as calendar_module
import json
import mimetypes
from html.parser import HTMLParser
from html import escape
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    UpdateView,
    TemplateView,
)

from .forms import (
    DiaryEntryForm,
    GratitudeEntryForm,
    MemoryForm,
    MoodEntryForm,
    TaskForm as OwnerTaskForm,
    UserProfileForm,
)
from .models import DiaryEntry, GratitudeEntry, Memory, MoodEntry, Profile, Task, UserProfile


class SafeDiaryHTML(HTMLParser):
    allowed_tags = {
        'p', 'br', 'b', 'strong', 'i', 'em', 'u', 'div', 'span',
        'h1', 'h2', 'h3', 'blockquote', 'ul', 'ol', 'li', 'img',
        'a', 'hr', 'pre',
    }

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.output = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag not in self.allowed_tags:
            return
        safe_attrs = []
        attrs_map = dict(attrs)
        if tag == 'a' and attrs_map.get('href', '').startswith(('http://', 'https://', 'mailto:')):
            safe_attrs.append(('href', attrs_map['href']))
        if tag == 'img':
            src = attrs_map.get('src', '')
            if src.startswith('data:image/') or src.startswith(('http://', 'https://')):
                safe_attrs.append(('src', src))
            if attrs_map.get('alt'):
                safe_attrs.append(('alt', attrs_map['alt']))
            safe_attrs.append(('class', 'diary-pasted-image'))
        if tag == 'span':
            if 'glitter-underline' in attrs_map.get('class', ''):
                safe_attrs.append(('class', 'glitter-underline'))
        self.output.append('<' + tag + ''.join(f' {key}="{escape(value, quote=True)}"' for key, value in safe_attrs) + '>')

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in {'br', 'hr', 'img'}:
            self.output.append(f'</{tag}>')

    def handle_endtag(self, tag):
        if tag.lower() in self.allowed_tags - {'br', 'hr', 'img'}:
            self.output.append(f'</{tag.lower()}>')

    def handle_data(self, data):
        self.output.append(escape(data))


def sanitize_diary_html(value):
    parser = SafeDiaryHTML()
    parser.feed(value or '')
    parser.close()
    return ''.join(parser.output)


class RegistrationForm(UserCreationForm):
    password_hint = forms.CharField(max_length=200)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username',)


def register_view(request):
    if request.user.is_authenticated:
        return redirect('tasks:task-list')
    if request.method == 'POST':
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            Profile.objects.create(
                user=user,
                password_hint=form.cleaned_data['password_hint'].strip(),
            )
            login(request, user)
            UserProfile.objects.create(user=user, display_name=user.username)
            messages.success(request, 'Welcome to your little universe, Muskan!')
            return redirect('tasks:task-list')
    else:
        form = RegistrationForm()
    return render(request, 'tasks/register.html', {'form': form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect('tasks:task-list')
    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            login(request, form.get_user())
            next_url = request.POST.get('next') or request.GET.get('next')
            if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
                return redirect(next_url)
            return redirect('tasks:task-list')
    else:
        form = AuthenticationForm(request)
    return render(request, 'tasks/login.html', {'form': form})


@login_required
@require_POST
def logout_view(request):
    logout(request)
    return redirect('tasks:login')


def password_recovery_view(request):
    username = ''
    hint = None
    user = None
    step = request.POST.get('step', 'find')

    if request.method == 'POST' and step == 'find':
        username = request.POST.get('username', '').strip()
        user = User.objects.filter(username=username).select_related('profile').first()
        if user and hasattr(user, 'profile'):
            hint = user.profile.password_hint
        else:
            messages.error(request, 'No account was found with that username.')

    elif request.method == 'POST' and step == 'reset':
        username = request.POST.get('username', '').strip()
        new_password = request.POST.get('new_password', '')
        confirm_password = request.POST.get('confirm_password', '')
        user = User.objects.filter(username=username).select_related('profile').first()

        if not user or not hasattr(user, 'profile'):
            messages.error(request, 'No account was found.')
            hint = None
        elif new_password != confirm_password:
            hint = user.profile.password_hint
            messages.error(request, 'The new passwords do not match.')
        elif len(new_password) < 8:
            hint = user.profile.password_hint
            messages.error(request, 'The password must be at least 8 characters.')
        else:
            user.set_password(new_password)
            user.save()
            messages.success(request, 'Your password has been reset. Please sign in.')
            return redirect('tasks:login')

    return render(request, 'tasks/recover.html', {
        'username': username,
        'hint': hint,
    })


@login_required
def diary_view(request):
    entries = DiaryEntry.objects.filter(owner=request.user)
    query = request.GET.get('q', '').strip()
    mood_filter = request.GET.get('mood', '').strip()
    tag_filter = request.GET.get('tag', '').strip()
    date_filter = request.GET.get('date', '').strip()
    if query:
        entries = entries.filter(title__icontains=query) | entries.filter(body__icontains=query)
    if mood_filter:
        entries = entries.filter(mood=mood_filter)
    if tag_filter:
        entries = entries.filter(tags__icontains=tag_filter)
    if date_filter and parse_date(date_filter):
        entries = entries.filter(entry_date=parse_date(date_filter))

    entry_id = request.POST.get('entry_id') or request.GET.get('entry')
    entry = get_object_or_404(DiaryEntry, pk=entry_id, owner=request.user) if entry_id else None
    if request.method == 'POST':
        if request.POST.get('action') == 'delete' and entry:
            entry.delete()
            messages.success(request, 'Your entry has been tucked away.')
            return redirect('tasks:diary')
        form = DiaryEntryForm(request.POST, request.FILES, instance=entry)
        if form.is_valid():
            saved_entry = form.save(commit=False)
            saved_entry.owner = request.user
            saved_entry.body = sanitize_diary_html(saved_entry.body)
            saved_entry.save()
            messages.success(request, 'Your thoughts are safely saved.')
            return redirect(f"{reverse('tasks:diary')}?entry={saved_entry.pk}")
    else:
        form = DiaryEntryForm(instance=entry, initial={'entry_date': timezone.localdate()})
    return render(request, 'tasks/diary.html', {
        'entries': entries,
        'entry': entry,
        'form': form,
        'query': query,
        'mood_filter': mood_filter,
        'tag_filter': tag_filter,
        'date_filter': date_filter,
        'mood_choices': DiaryEntry._meta.get_field('mood').choices,
    })


class TaskListView(LoginRequiredMixin, ListView):
    model = Task
    context_object_name = 'tasks'
    template_name = 'tasks/task_list.html'

    def get_queryset(self):
        return Task.objects.filter(owner=self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        today = timezone.localdate()
        owned_tasks = Task.objects.filter(owner=self.request.user)
        done_today = owned_tasks.filter(status=Task.Status.DONE, updated_at__date=today)
        due_today = owned_tasks.filter(due_date=today)
        planned_today = set(due_today.values_list('pk', flat=True)) | set(done_today.values_list('pk', flat=True))

        completed_today = done_today.count()
        planned_count = len(planned_today)
        productivity = round((completed_today / planned_count * 100)) if planned_count else 0

        context.update({
            'today': today,
            'completed_today': completed_today,
            'planned_today': planned_count,
            'productivity': productivity,
        })
        return context


class TaskDetailView(LoginRequiredMixin, DetailView):
    model = Task
    context_object_name = 'task'
    template_name = 'tasks/task_detail.html'

    def get_queryset(self):
        return Task.objects.filter(owner=self.request.user)


class TaskCreateView(LoginRequiredMixin, CreateView):
    model = Task
    form_class = OwnerTaskForm
    template_name = 'tasks/task_form.html'
    success_url = reverse_lazy('tasks:todo-list')

    def form_valid(self, form):
        form.instance.owner = self.request.user
        return super().form_valid(form)

class TaskUpdateView(LoginRequiredMixin, UpdateView):
    model = Task
    form_class = OwnerTaskForm
    template_name = 'tasks/task_form.html'
    success_url = reverse_lazy('tasks:todo-list')
    def get_queryset(self):
        return Task.objects.filter(owner=self.request.user)


class TaskDeleteView(LoginRequiredMixin, DeleteView):
    model = Task
    context_object_name = 'task'
    template_name = 'tasks/task_confirm_delete.html'
    success_url = reverse_lazy('tasks:todo-list')

    def get_queryset(self):
        return Task.objects.filter(owner=self.request.user)


class FocusRoomView(LoginRequiredMixin, TemplateView):
    template_name = 'tasks/focus.html'


@login_required
def dashboard_view(request):
    today = timezone.localdate()
    tasks = Task.objects.filter(owner=request.user)
    completed = tasks.filter(status=Task.Status.DONE, updated_at__date=today).count()
    planned_ids = set(tasks.filter(due_date=today).values_list('pk', flat=True)) | set(
        tasks.filter(status=Task.Status.DONE, updated_at__date=today).values_list('pk', flat=True)
    )
    profile, _ = UserProfile.objects.get_or_create(
        user=request.user,
        defaults={'display_name': request.user.username},
    )
    quotes = (
        'You are allowed to grow at your own pace.',
        'Small joys make a beautiful life.',
        'You are doing better than you think.',
        'Make room for the things that make you feel like you.',
    )
    return render(request, 'tasks/dashboard.html', {
        'today': today,
        'completed_today': completed,
        'planned_today': len(planned_ids),
        'productivity': round(completed / len(planned_ids) * 100) if planned_ids else 0,
        'recent_entries': DiaryEntry.objects.filter(owner=request.user)[:4],
        'today_mood': MoodEntry.objects.filter(owner=request.user, entry_date=today).first(),
        'today_tasks': tasks.filter(due_date=today, status__in=(Task.Status.TODO, Task.Status.IN_PROGRESS))[:4],
        'profile': profile,
        'quote': quotes[today.toordinal() % len(quotes)],
        'entry_count': DiaryEntry.objects.filter(owner=request.user).count(),
    })

@login_required
@require_POST
def toggle_task(request, pk):
    task = get_object_or_404(Task, pk=pk, owner=request.user)
    task.status = Task.Status.TODO if task.status == Task.Status.DONE else Task.Status.DONE
    task.save(update_fields=('status', 'updated_at'))
    return redirect('tasks:todo-list')


@login_required
def mood_tracker(request):
    today = timezone.localdate()
    mood_id = request.POST.get('mood_id') or request.GET.get('edit')
    entry = get_object_or_404(MoodEntry, pk=mood_id, owner=request.user) if mood_id else None
    if request.method == 'POST':
        mood_id = request.POST.get('mood_id')
        if mood_id:
            entry = get_object_or_404(MoodEntry, pk=mood_id, owner=request.user)
        form = MoodEntryForm(request.POST, instance=entry)
        if form.is_valid():
            saved = form.save(commit=False)
            saved.owner = request.user
            try:
                saved.save()
            except IntegrityError:
                form.add_error('entry_date', 'A mood is already recorded for that day. Edit that entry instead.')
            else:
                messages.success(request, 'Your mood has been recorded with care.')
                return redirect('tasks:moods')
    else:
        if entry is None:
            entry = MoodEntry.objects.filter(owner=request.user, entry_date=today).first()
        form = MoodEntryForm(instance=entry, initial={'entry_date': today})

    month_start = today.replace(day=1)
    moods = MoodEntry.objects.filter(owner=request.user)
    weekly = moods.filter(entry_date__gte=today - timedelta(days=6), entry_date__lte=today)
    monthly = moods.filter(entry_date__gte=month_start, entry_date__lte=today)
    most_common = monthly.values('mood').annotate(total=Count('id')).order_by('-total').first()
    mood_totals = list(monthly.values('mood').annotate(total=Count('id')).order_by('-total'))
    for row in mood_totals:
        row['label'] = MoodEntry.Mood(row['mood']).label
        row['percent'] = round(row['total'] / monthly.count() * 100) if monthly.exists() else 0
    return render(request, 'tasks/mood_tracker.html', {
        'form': form,
        'entry': entry,
        'moods': moods[:30],
        'weekly_moods': weekly,
        'weekly_count': weekly.count(),
        'monthly_count': monthly.count(),
        'most_common': MoodEntry.Mood(most_common['mood']).label if most_common else None,
        'mood_totals': mood_totals,
        'today': today,
    })


@login_required
def calendar_view(request):
    today = timezone.localdate()
    try:
        year = int(request.GET.get('year', today.year))
        month = int(request.GET.get('month', today.month))
        selected = date(year, month, 1)
    except (ValueError, TypeError):
        selected = today.replace(day=1)
    first = selected.replace(day=1)
    previous = (first - timedelta(days=1)).replace(day=1)
    next_month = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
    weeks = calendar_module.Calendar(firstweekday=0).monthdatescalendar(selected.year, selected.month)
    entry_dates = set(DiaryEntry.objects.filter(
        owner=request.user,
        entry_date__gte=min(day for week in weeks for day in week),
        entry_date__lte=max(day for week in weeks for day in week),
    ).values_list('entry_date', flat=True))
    mood_dates = set(MoodEntry.objects.filter(
        owner=request.user,
        entry_date__gte=min(day for week in weeks for day in week),
        entry_date__lte=max(day for week in weeks for day in week),
    ).values_list('entry_date', flat=True))
    calendar_weeks = [
        [
            {
                'date': day,
                'in_month': day.month == selected.month,
                'is_today': day == today,
                'has_entry': day in entry_dates,
                'has_mood': day in mood_dates,
            }
            for day in week
        ]
        for week in weeks
    ]
    return render(request, 'tasks/calendar.html', {
        'calendar_weeks': calendar_weeks,
        'selected_month': selected,
        'previous_month': previous,
        'next_month': next_month,
    })


@login_required
def gratitude(request):
    today = timezone.localdate()
    entry_id = request.POST.get('entry_id') or request.GET.get('edit')
    entry = get_object_or_404(GratitudeEntry, pk=entry_id, owner=request.user) if entry_id else None
    if request.method == 'POST':
        form = GratitudeEntryForm(request.POST, instance=entry)
        if form.is_valid():
            saved = form.save(commit=False)
            saved.owner = request.user
            duplicate = GratitudeEntry.objects.filter(
                owner=request.user, entry_date=saved.entry_date,
            ).exclude(pk=saved.pk).exists()
            if duplicate:
                form.add_error('entry_date', 'A gratitude note already exists for that day; edit it from your history.')
            else:
                saved.save()
                form.save_m2m()
                messages.success(request, 'A little love for yourself, saved.')
                return redirect('tasks:gratitude')
    else:
        form = GratitudeEntryForm(instance=entry, initial={'entry_date': today})
    return render(request, 'tasks/gratitude.html', {
        'form': form,
        'entry': entry,
        'gratitude_entries': GratitudeEntry.objects.filter(owner=request.user)[:10],
        'affirmation': [
            'I am becoming the person I always wanted to be.',
            'I deserve happiness and peace.',
            'Small progress is still progress.',
            'I am allowed to take my time.',
            'I am proud of myself for trying.',
        ][today.toordinal() % 5],
    })


@login_required
def memories(request):
    memory_id = request.POST.get('memory_id') or request.GET.get('edit')
    memory = get_object_or_404(Memory, pk=memory_id, owner=request.user) if memory_id else None
    if request.method == 'POST':
        if request.POST.get('action') == 'delete':
            memory_id = request.POST.get('memory_id')
            get_object_or_404(Memory, pk=memory_id, owner=request.user).delete()
            messages.success(request, 'Memory removed from your vault.')
            return redirect('tasks:memories')
        form = MemoryForm(request.POST, request.FILES, instance=memory)
        if form.is_valid():
            saved = form.save(commit=False)
            saved.owner = request.user
            saved.save()
            messages.success(request, 'A little memory saved in your vault.')
            return redirect('tasks:memories')
    else:
        form = MemoryForm(instance=memory, initial={'memory_date': timezone.localdate()})
    return render(request, 'tasks/memories.html', {
        'form': form,
        'editing_memory': memory,
        'memories': Memory.objects.filter(owner=request.user),
    })


@login_required
def private_photo(request, kind, pk):
    model = {'entry': DiaryEntry, 'memory': Memory}.get(kind)
    if model is None:
        raise Http404
    item = get_object_or_404(model, pk=pk, owner=request.user)
    if not item.photo:
        raise Http404
    content_type = mimetypes.guess_type(item.photo.name)[0] or 'application/octet-stream'
    if content_type not in {'image/png', 'image/jpeg', 'image/gif', 'image/webp'}:
        raise Http404
    response = FileResponse(item.photo.open('rb'), content_type=content_type)
    response['Cache-Control'] = 'private, no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    return response


def _export_personal_data(user):
    return {
        'format': 'mochi-diary-v1',
        'diary_entries': list(DiaryEntry.objects.filter(owner=user).values(
            'title', 'body', 'entry_date', 'mood', 'tags', 'journal_prompt', 'journal_note',
        )),
        'mood_entries': list(MoodEntry.objects.filter(owner=user).values('mood', 'note', 'entry_date')),
        'tasks': list(Task.objects.filter(owner=user).values(
            'title', 'description', 'status', 'priority', 'category', 'due_date',
        )),
        'gratitude_entries': list(GratitudeEntry.objects.filter(owner=user).values(
            'entry_date', 'grateful_1', 'grateful_2', 'grateful_3', 'note', 'self_care',
        )),
        'memories': list(Memory.objects.filter(owner=user).values(
            'title', 'description', 'memory_date', 'category',
        )),
    }


@login_required
def settings_view(request):
    profile, _ = UserProfile.objects.get_or_create(
        user=request.user,
        defaults={'display_name': request.user.username},
    )
    if request.method == 'POST' and request.POST.get('action') == 'export':
        response = JsonResponse(_export_personal_data(request.user), json_dumps_params={'indent': 2})
        response['Content-Disposition'] = 'attachment; filename="mochi-diary-backup.json"'
        return response
    if request.method == 'POST' and request.POST.get('action') == 'clear':
        if request.POST.get('confirm_clear') == 'yes':
            for model in (DiaryEntry, MoodEntry, Task, GratitudeEntry, Memory):
                model.objects.filter(owner=request.user).delete()
            messages.success(request, 'Your diary data has been cleared.')
        else:
            messages.error(request, 'Please confirm before clearing your personal data.')
        return redirect('tasks:settings')
    action = request.POST.get('action') if request.method == 'POST' else ''
    if action == 'password':
        password_form = PasswordChangeForm(request.user, request.POST)
        profile_form = UserProfileForm(instance=profile)
        if password_form.is_valid():
            updated_user = password_form.save()
            update_session_auth_hash(request, updated_user)
            messages.success(request, 'Your password has been updated.')
            return redirect('tasks:settings')
    elif action == 'import':
        profile_form = UserProfileForm(instance=profile)
        password_form = PasswordChangeForm(request.user)
        uploaded = request.FILES.get('backup')
        try:
            if not uploaded or uploaded.size > 1024 * 1024:
                raise ValueError('Choose a JSON backup smaller than 1 MB.')
            payload = json.loads(uploaded.read().decode('utf-8'))
            if not isinstance(payload, dict) or payload.get('format') != 'mochi-diary-v1':
                raise ValueError('This file is not a Mochi Diary backup.')
            with transaction.atomic():
                counts = import_personal_data(request.user, payload)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, ValidationError, IntegrityError) as error:
            messages.error(request, str(error) or 'The backup could not be imported.')
        else:
            messages.success(request, f"Imported {counts} personal records. Photo files are not included in backups.")
        return redirect('tasks:settings')
    elif action == 'profile':
        profile_form = UserProfileForm(request.POST, instance=profile)
        password_form = PasswordChangeForm(request.user)
        if profile_form.is_valid():
            profile_form.save()
            messages.success(request, 'Your little space has been updated.')
            return redirect('tasks:settings')
    else:
        profile_form = UserProfileForm(instance=profile)
        password_form = PasswordChangeForm(request.user)
    return render(request, 'tasks/settings.html', {
        'profile_form': profile_form,
        'password_form': password_form,
    })


def import_personal_data(user, payload):
    collections = {
        'diary_entries': (DiaryEntry, ('title', 'body', 'entry_date', 'mood', 'tags', 'journal_prompt', 'journal_note')),
        'mood_entries': (MoodEntry, ('mood', 'note', 'entry_date')),
        'tasks': (Task, ('title', 'description', 'status', 'priority', 'category', 'due_date')),
        'gratitude_entries': (GratitudeEntry, ('entry_date', 'grateful_1', 'grateful_2', 'grateful_3', 'note', 'self_care')),
        'memories': (Memory, ('title', 'description', 'memory_date', 'category')),
    }
    count = 0
    with transaction.atomic():
        for key, (model, fields) in collections.items():
            rows = payload.get(key, [])
            if not isinstance(rows, list) or len(rows) > 500:
                raise ValueError(f'The {key} section must contain no more than 500 records.')
            for row in rows:
                if not isinstance(row, dict):
                    raise ValueError(f'An item in {key} is not a valid record.')
                values = {field: row.get(field) for field in fields if field in row}
                date_field = 'memory_date' if model is Memory else ('due_date' if model is Task else 'entry_date')
                if values.get(date_field):
                    parsed = parse_date(values[date_field])
                    if parsed is None:
                        raise ValueError(f'Invalid date in {key}.')
                    values[date_field] = parsed
                instance = model(owner=user, **values)
                instance.full_clean()
                instance.save()
                count += 1
    return count


