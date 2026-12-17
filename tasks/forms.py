from django import forms

from .models import DiaryEntry, GratitudeEntry, Memory, MoodEntry, Task, UserProfile


class StyledModelForm(forms.ModelForm):
    def apply_styles(self):
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault('class', 'check-control')
            elif isinstance(field.widget, forms.SelectMultiple):
                field.widget.attrs.setdefault('class', 'form-control')
            else:
                field.widget.attrs.setdefault('class', 'form-control')


class DiaryEntryForm(StyledModelForm):
    class Meta:
        model = DiaryEntry
        fields = ('title', 'body', 'entry_date', 'mood', 'tags', 'journal_prompt', 'journal_note', 'photo')
        widgets = {
            'entry_date': forms.DateInput(attrs={'type': 'date'}),
            'body': forms.Textarea(attrs={'rows': 12, 'placeholder': 'Let your thoughts find their way onto the page...'}),
            'journal_note': forms.Textarea(attrs={'rows': 3}),
            'tags': forms.TextInput(attrs={'placeholder': 'comma, separated, tags'}),
            'journal_prompt': forms.TextInput(attrs={'placeholder': 'What made today meaningful?'}),
            'photo': forms.ClearableFileInput(attrs={'accept': 'image/png,image/jpeg,image/gif,image/webp'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_styles()


class MoodEntryForm(StyledModelForm):
    class Meta:
        model = MoodEntry
        fields = ('mood', 'entry_date', 'note')
        widgets = {
            'entry_date': forms.DateInput(attrs={'type': 'date'}),
            'note': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Anything you want to note about today?'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_styles()


class TaskForm(StyledModelForm):
    class Meta:
        model = Task
        fields = ('title', 'description', 'status', 'priority', 'category', 'due_date')
        widgets = {
            'due_date': forms.DateInput(attrs={'type': 'date'}),
            'description': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_styles()


class GratitudeEntryForm(StyledModelForm):
    self_care = forms.MultipleChoiceField(
        required=False,
        choices=(
            ('water', 'Drink some water'),
            ('fresh_air', 'Get a little fresh air'),
            ('stretch', 'Stretch or move gently'),
            ('rest', 'Take a restful break'),
            ('kindness', 'Say something kind to myself'),
        ),
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = GratitudeEntry
        fields = ('entry_date', 'grateful_1', 'grateful_2', 'grateful_3', 'note')
        widgets = {
            'entry_date': forms.DateInput(attrs={'type': 'date'}),
            'note': forms.Textarea(attrs={'rows': 3, 'placeholder': 'A gentle reminder for yourself...'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields['self_care'].initial = self.instance.self_care
        self.apply_styles()

    def save(self, commit=True):
        entry = super().save(commit=False)
        entry.self_care = self.cleaned_data['self_care']
        if commit:
            entry.save()
        return entry


class MemoryForm(StyledModelForm):
    class Meta:
        model = Memory
        fields = ('title', 'description', 'memory_date', 'category', 'photo')
        widgets = {
            'memory_date': forms.DateInput(attrs={'type': 'date'}),
            'description': forms.Textarea(attrs={'rows': 4}),
            'photo': forms.ClearableFileInput(attrs={'accept': 'image/png,image/jpeg,image/gif,image/webp'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_styles()


class UserProfileForm(StyledModelForm):
    class Meta:
        model = UserProfile
        fields = ('display_name', 'theme', 'accent_color')
        widgets = {'accent_color': forms.TextInput(attrs={'type': 'color'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_styles()

    def clean_accent_color(self):
        color = self.cleaned_data['accent_color']
        if len(color) != 7 or not color.startswith('#') or any(char not in '0123456789abcdefABCDEF' for char in color[1:]):
            raise forms.ValidationError('Choose a valid hex color.')
        return color
