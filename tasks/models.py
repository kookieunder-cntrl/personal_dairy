from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from .validators import validate_image_upload


class Task(models.Model):
    class Status(models.TextChoices):
        TODO = 'todo', 'To do'
        IN_PROGRESS = 'in_progress', 'In progress'
        DONE = 'done', 'Done'

    class Priority(models.TextChoices):
        LOW = 'low', 'Low'
        MEDIUM = 'medium', 'Medium'
        HIGH = 'high', 'High'

    class Category(models.TextChoices):
        COLLEGE = 'college', 'College'
        PERSONAL = 'personal', 'Personal'
        SELF_CARE = 'self_care', 'Self-care'
        GOALS = 'goals', 'Goals'
        OTHER = 'other', 'Other'

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.TODO,
    )
    priority = models.CharField(
        max_length=10,
        choices=Priority.choices,
        default=Priority.MEDIUM,
    )
    due_date = models.DateField(null=True, blank=True)
    category = models.CharField(
        max_length=20,
        choices=Category.choices,
        default=Category.OTHER,
    )
    owner = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='tasks',
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title


class Profile(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='profile',
    )
    password_hint = models.CharField(max_length=200)

    def __str__(self):
        return f"{self.user.username} profile"


class DiaryEntry(models.Model):
    MOOD_CHOICES = (
        ('happy', 'Happy'),
        ('sad', 'Sad'),
        ('excited', 'Excited'),
        ('anxious', 'Anxious'),
        ('peaceful', 'Peaceful'),
        ('angry', 'Angry'),
        ('grateful', 'Grateful'),
        ('tired', 'Tired'),
        ('loved', 'Loved'),
        ('confused', 'Confused'),
        ('thoughtful', 'Thoughtful'),
    )

    owner = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='diary_entries',
    )
    title = models.CharField(max_length=180)
    body = models.TextField(blank=True)
    journal_prompt = models.CharField(max_length=260, blank=True)
    journal_note = models.TextField(blank=True)
    mood = models.CharField(max_length=40, choices=MOOD_CHOICES, blank=True)
    entry_date = models.DateField(default=timezone.localdate)
    tags = models.CharField(max_length=240, blank=True)
    photo = models.ImageField(upload_to='diary/photos/', blank=True, validators=[validate_image_upload])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return self.title


class MoodEntry(models.Model):
    class Mood(models.TextChoices):
        HAPPY = 'happy', 'Happy'
        SAD = 'sad', 'Sad'
        EXCITED = 'excited', 'Excited'
        ANXIOUS = 'anxious', 'Anxious'
        PEACEFUL = 'peaceful', 'Peaceful'
        ANGRY = 'angry', 'Angry'
        GRATEFUL = 'grateful', 'Grateful'
        TIRED = 'tired', 'Tired'
        LOVED = 'loved', 'Loved'
        CONFUSED = 'confused', 'Confused'

    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='mood_entries')
    mood = models.CharField(max_length=20, choices=Mood.choices)
    note = models.TextField(blank=True)
    entry_date = models.DateField(default=timezone.localdate)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-entry_date', '-updated_at']
        constraints = [
            models.UniqueConstraint(fields=('owner', 'entry_date'), name='unique_daily_mood_per_user'),
        ]

    def __str__(self):
        return f'{self.get_mood_display()} — {self.entry_date}'


class GratitudeEntry(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='gratitude_entries')
    entry_date = models.DateField(default=timezone.localdate)
    grateful_1 = models.CharField(max_length=240, blank=True)
    grateful_2 = models.CharField(max_length=240, blank=True)
    grateful_3 = models.CharField(max_length=240, blank=True)
    note = models.TextField(blank=True)
    self_care = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-entry_date']
        constraints = [
            models.UniqueConstraint(fields=('owner', 'entry_date'), name='unique_daily_gratitude_per_user'),
        ]

    def __str__(self):
        return f'Gratitude — {self.entry_date}'


class Memory(models.Model):
    class Category(models.TextChoices):
        EVERYDAY = 'everyday', 'Everyday'
        PEOPLE = 'people', 'People'
        PLACES = 'places', 'Places'
        MILESTONES = 'milestones', 'Milestones'
        OTHER = 'other', 'Other'

    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='memories')
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    memory_date = models.DateField(default=timezone.localdate)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.EVERYDAY)
    photo = models.ImageField(upload_to='diary/memories/', blank=True, validators=[validate_image_upload])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-memory_date', '-created_at']

    def __str__(self):
        return self.title


class UserProfile(models.Model):
    class Theme(models.TextChoices):
        LIGHT = 'light', 'Dreamy light'
        DARK = 'dark', 'Midnight lilac'

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='diary_profile')
    display_name = models.CharField(max_length=80, blank=True)
    theme = models.CharField(max_length=10, choices=Theme.choices, default=Theme.LIGHT)
    accent_color = models.CharField(max_length=7, default='#c8b6f0')

    def __str__(self):
        return f'{self.user.username} diary settings'
