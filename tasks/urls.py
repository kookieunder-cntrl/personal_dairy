from django.urls import path

from .views import (
    FocusRoomView,
    TaskCreateView,
    TaskDeleteView,
    TaskDetailView,
    TaskListView,
    TaskUpdateView,
    login_view,
    logout_view,
    password_recovery_view,
    register_view,
    diary_view,
    toggle_task,
    mood_tracker,
    calendar_view,
    gratitude,
    memories,
    private_photo,
    settings_view,
    dashboard_view,
)

app_name = 'tasks'

urlpatterns = [
    path('login/', login_view, name='login'),
    path('register/', register_view, name='register'),
    path('recover/', password_recovery_view, name='recover'),
    path('logout/', logout_view, name='logout'),
    path('diary/', diary_view, name='diary'),
    path('', dashboard_view, name='task-list'),
    path('todo/', TaskListView.as_view(), name='todo-list'),
    path('calendar/', calendar_view, name='calendar'),
    path('focus/', FocusRoomView.as_view(), name='focus'),
    path('moods/', mood_tracker, name='moods'),
    path('gratitude/', gratitude, name='gratitude'),
    path('memories/', memories, name='memories'),
    path('settings/', settings_view, name='settings'),
    path('private-photo/<str:kind>/<int:pk>/', private_photo, name='private-photo'),
    path('task/<int:pk>/toggle/', toggle_task, name='task-toggle'),
    path('task/create/', TaskCreateView.as_view(), name='task-create'),
    path('task/<int:pk>/', TaskDetailView.as_view(), name='task-detail'),
    path('task/<int:pk>/edit/', TaskUpdateView.as_view(), name='task-update'),
    path('task/<int:pk>/delete/', TaskDeleteView.as_view(), name='task-delete'),
]