from django.contrib.auth import get_user_model
from django.test import TestCase

from .models import AgentRun, Subtask, Task


class TaskModelTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user('ana', password='x')

    def test_defaults(self):
        task = Task.objects.create(owner=self.user, title='Preparar informe')
        self.assertEqual(task.status, Task.Status.PENDING)
        self.assertIsNone(task.category)
        self.assertIsNone(task.analyzed_at)

    def test_subtasks_ordered_by_position(self):
        task = Task.objects.create(owner=self.user, title='T')
        Subtask.objects.create(task=task, title='segunda', position=2)
        Subtask.objects.create(task=task, title='primera', position=1)
        self.assertEqual(
            list(task.subtasks.values_list('title', flat=True)),
            ['primera', 'segunda'],
        )

    def test_agent_run_error_without_output(self):
        task = Task.objects.create(owner=self.user, title='T')
        run = AgentRun.objects.create(
            task=task,
            input={'title': 'T', 'description': ''},
            status=AgentRun.Status.ERROR,
            error='timeout',
        )
        self.assertEqual(run.model, 'llama-3.3-70b-versatile')
        self.assertIsNone(run.output)

    def test_delete_task_cascades(self):
        task = Task.objects.create(owner=self.user, title='T')
        Subtask.objects.create(task=task, title='s')
        AgentRun.objects.create(task=task, input={}, status=AgentRun.Status.SUCCESS)
        task.delete()
        self.assertFalse(Subtask.objects.exists())
        self.assertFalse(AgentRun.objects.exists())
