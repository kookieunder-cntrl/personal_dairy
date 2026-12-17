from django.contrib import admin
from .models import DiaryEntry, GratitudeEntry, Memory, MoodEntry, Task, UserProfile


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ('title', 'owner', 'status', 'priority', 'category', 'due_date', 'created_at')
    list_filter = ('status', 'priority', 'category')
    search_fields = ('title', 'description')


@admin.register(DiaryEntry)
class DiaryEntryAdmin(admin.ModelAdmin):
    list_display = ('title', 'owner', 'entry_date', 'mood', 'updated_at')
    list_filter = ('mood', 'entry_date')
    search_fields = ('title', 'body', 'tags')


@admin.register(MoodEntry)
class MoodEntryAdmin(admin.ModelAdmin):
    list_display = ('owner', 'entry_date', 'mood')
    list_filter = ('mood', 'entry_date')


@admin.register(GratitudeEntry)
class GratitudeEntryAdmin(admin.ModelAdmin):
    list_display = ('owner', 'entry_date', 'created_at')
    list_filter = ('entry_date',)


@admin.register(Memory)
class MemoryAdmin(admin.ModelAdmin):
    list_display = ('title', 'owner', 'memory_date', 'category')
    list_filter = ('category', 'memory_date')
    search_fields = ('title', 'description')


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'display_name', 'theme')
