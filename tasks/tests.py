from io import BytesIO
from tempfile import TemporaryDirectory
import json

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .models import DiaryEntry, Memory, MoodEntry, Task


class MochiDiaryTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='muskan', password='safe-test-password')
        self.client.force_login(self.user)

    def test_dashboard_and_personal_pages_render(self):
        paths = (
            reverse('tasks:task-list'),
            reverse('tasks:todo-list'),
            reverse('tasks:diary'),
            reverse('tasks:calendar'),
            reverse('tasks:moods'),
            reverse('tasks:gratitude'),
            reverse('tasks:memories'),
            reverse('tasks:settings'),
        )
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_diary_mood_and_task_creation_and_task_completion(self):
        self.client.post(reverse('tasks:diary'), {
            'title': 'A lovely day',
            'body': 'I noticed the sunshine.',
            'entry_date': timezone.localdate().isoformat(),
            'mood': 'happy',
            'tags': 'sunshine, small joys',
            'journal_prompt': 'What made me smile?',
            'journal_note': '',
        })
        diary_entry = DiaryEntry.objects.get(owner=self.user, title='A lovely day')
        self.assertIn('sunshine', diary_entry.body)

        self.client.post(reverse('tasks:moods'), {
            'mood': 'grateful',
            'entry_date': timezone.localdate().isoformat(),
            'note': 'A calm moment.',
        })
        self.assertTrue(MoodEntry.objects.filter(owner=self.user, mood='grateful').exists())

        self.client.post(reverse('tasks:task-create'), {
            'title': 'Read a chapter',
            'description': 'A little reading.',
            'status': 'todo',
            'priority': 'low',
            'category': 'personal',
            'due_date': timezone.localdate().isoformat(),
        })
        task = Task.objects.get(owner=self.user, title='Read a chapter')
        response = self.client.post(reverse('tasks:task-toggle', args=(task.pk,)))
        self.assertRedirects(response, reverse('tasks:todo-list'))
        task.refresh_from_db()
        self.assertEqual(task.status, Task.Status.DONE)

    def test_personal_pages_and_task_actions_are_owner_scoped(self):
        entry = DiaryEntry.objects.create(owner=self.user, title='Private thoughts')
        task = Task.objects.create(owner=self.user, title='Private reminder')
        other_user = User.objects.create_user(username='another', password='safe-test-password')
        self.client.force_login(other_user)

        diary_response = self.client.get(reverse('tasks:diary'))
        self.assertNotContains(diary_response, 'Private thoughts')
        self.assertEqual(self.client.get(f"{reverse('tasks:diary')}?entry={entry.pk}").status_code, 404)
        self.assertEqual(self.client.get(reverse('tasks:task-detail', args=(task.pk,))).status_code, 404)
        self.assertEqual(self.client.post(reverse('tasks:task-toggle', args=(task.pk,))).status_code, 404)
        self.assertEqual(self.client.get(reverse('tasks:private-photo', args=('entry', entry.pk))).status_code, 404)

    def test_uploaded_memory_photo_is_validated_and_private(self):
        image_bytes = BytesIO()
        Image.new('RGB', (2, 2), color=(238, 210, 232)).save(image_bytes, format='PNG')
        image = SimpleUploadedFile('little-memory.png', image_bytes.getvalue(), content_type='image/png')
        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(reverse('tasks:memories'), {
                    'title': 'A little picnic',
                    'description': 'Under the soft afternoon sun.',
                    'memory_date': timezone.localdate().isoformat(),
                    'category': 'everyday',
                    'photo': image,
                })
                self.assertEqual(response.status_code, 302)
                memory = Memory.objects.get(owner=self.user, title='A little picnic')
                photo_response = self.client.get(reverse('tasks:private-photo', args=('memory', memory.pk)))
                self.assertEqual(photo_response.status_code, 200)
                photo_response.close()
                other_user = User.objects.create_user(username='guest', password='safe-test-password')
                self.client.force_login(other_user)
                denied_response = self.client.get(reverse('tasks:private-photo', args=('memory', memory.pk)))
                self.assertEqual(denied_response.status_code, 404)
                denied_response.close()

    def test_gratitude_and_memory_can_be_edited_and_deleted(self):
        today = timezone.localdate().isoformat()
        self.client.post(reverse('tasks:gratitude'), {
            'entry_date': today,
            'grateful_1': 'A kind friend',
            'grateful_2': 'A quiet morning',
            'grateful_3': '',
            'note': 'Rest is productive too.',
            'self_care': ['water', 'rest'],
        })
        gratitude = self.user.gratitude_entries.get(entry_date=today)
        self.assertEqual(gratitude.self_care, ['water', 'rest'])
        self.client.post(reverse('tasks:gratitude'), {
            'entry_id': gratitude.pk,
            'entry_date': today,
            'grateful_1': 'Updated gratitude',
            'grateful_2': '',
            'grateful_3': '',
            'note': '',
        })
        gratitude.refresh_from_db()
        self.assertEqual(gratitude.grateful_1, 'Updated gratitude')

        self.client.post(reverse('tasks:memories'), {
            'title': 'First memory',
            'description': 'A tiny moment.',
            'memory_date': today,
            'category': 'everyday',
        })
        memory = Memory.objects.get(owner=self.user, title='First memory')
        self.client.post(reverse('tasks:memories'), {
            'memory_id': memory.pk,
            'title': 'Edited memory',
            'description': 'Still a tiny moment.',
            'memory_date': today,
            'category': 'people',
        })
        memory.refresh_from_db()
        self.assertEqual(memory.title, 'Edited memory')
        self.client.post(reverse('tasks:memories'), {
            'action': 'delete',
            'memory_id': memory.pk,
        })
        self.assertFalse(Memory.objects.filter(pk=memory.pk).exists())

    def test_personal_data_import_is_transactional_and_exportable(self):
        payload = {
            'format': 'mochi-diary-v1',
            'diary_entries': [{
                'title': 'Backup page',
                'body': 'A saved thought.',
                'entry_date': timezone.localdate().isoformat(),
                'mood': 'peaceful',
                'tags': 'backup',
            }],
            'mood_entries': [],
            'tasks': [],
            'gratitude_entries': [],
            'memories': [],
        }
        backup = SimpleUploadedFile('backup.json', json.dumps(payload).encode(), content_type='application/json')
        response = self.client.post(reverse('tasks:settings'), {'action': 'import', 'backup': backup})
        self.assertRedirects(response, reverse('tasks:settings'))
        self.assertTrue(DiaryEntry.objects.filter(owner=self.user, title='Backup page').exists())

        exported = self.client.post(reverse('tasks:settings'), {'action': 'export'})
        self.assertEqual(exported.status_code, 200)
        self.assertEqual(exported['Content-Disposition'], 'attachment; filename="mochi-diary-backup.json"')
        data = json.loads(exported.content)
        self.assertEqual(data['diary_entries'][0]['title'], 'Backup page')

        broken_payload = {
            'format': 'mochi-diary-v1',
            'diary_entries': [{'title': 'Should roll back', 'body': 'not saved'}],
            'mood_entries': [{'mood': 'not-a-mood'}],
        }
        broken_backup = SimpleUploadedFile('broken.json', json.dumps(broken_payload).encode(), content_type='application/json')
        self.client.post(reverse('tasks:settings'), {'action': 'import', 'backup': broken_backup})
        self.assertFalse(DiaryEntry.objects.filter(owner=self.user, title='Should roll back').exists())
