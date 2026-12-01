from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from .models import AgentRun, Subtask, Task

User = get_user_model()


# ---------------------------------------------------------------------------
# Tests de modelos (unitarios)
# ---------------------------------------------------------------------------

class TaskModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('ana', password='x')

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
        # El default fue corregido de llama-3.3-70b-versatile (deprecado en Groq)
        self.assertEqual(run.model, 'openai/gpt-oss-120b')
        self.assertIsNone(run.output)

    def test_delete_task_cascades(self):
        task = Task.objects.create(owner=self.user, title='T')
        Subtask.objects.create(task=task, title='s')
        AgentRun.objects.create(task=task, input={}, status=AgentRun.Status.SUCCESS)
        task.delete()
        self.assertFalse(Subtask.objects.exists())
        self.assertFalse(AgentRun.objects.exists())

    def test_str_representations(self):
        task = Task.objects.create(owner=self.user, title='Mi tarea')
        subtask = Subtask.objects.create(task=task, title='Mi subtarea')
        self.assertEqual(str(task), 'Mi tarea')
        self.assertEqual(str(subtask), 'Mi subtarea')

    def test_task_ordering_newest_first(self):
        t1 = Task.objects.create(owner=self.user, title='Primera')
        t2 = Task.objects.create(owner=self.user, title='Segunda')
        ids = list(Task.objects.values_list('id', flat=True))
        self.assertEqual(ids[0], t2.id)
        self.assertEqual(ids[1], t1.id)


# ---------------------------------------------------------------------------
# Tests del agente (unitarios — sin red)
# ---------------------------------------------------------------------------

class AgentFakeProviderTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('bot', password='x')
        self.task = Task.objects.create(
            owner=self.user,
            title='Organizar reunión de equipo',
            description='Coordinar disponibilidad y reservar sala',
        )

    def test_fake_provider_returns_list(self):
        with patch.dict('os.environ', {'LLM_PROVIDER': 'fake'}):
            from .agent import suggest_subtasks_for_task
            suggestions = suggest_subtasks_for_task(self.task)
        self.assertIsInstance(suggestions, list)
        self.assertGreater(len(suggestions), 0)
        for s in suggestions:
            self.assertIsInstance(s, str)
            self.assertTrue(s.strip())

    def test_fake_provider_logs_agent_run(self):
        with patch.dict('os.environ', {'LLM_PROVIDER': 'fake'}):
            from .agent import suggest_subtasks_for_task
            suggest_subtasks_for_task(self.task)
        run = AgentRun.objects.get(task=self.task)
        self.assertEqual(run.status, AgentRun.Status.SUCCESS)
        self.assertEqual(run.model, 'fake')
        self.assertIsNotNone(run.output)
        self.assertIn('subtasks', run.output)

    def test_fake_provider_latency_recorded(self):
        with patch.dict('os.environ', {'LLM_PROVIDER': 'fake'}):
            from .agent import suggest_subtasks_for_task
            suggest_subtasks_for_task(self.task)
        run = AgentRun.objects.get(task=self.task)
        self.assertIsNotNone(run.latency_ms)

    def test_groq_timeout_raises_timeout_error(self):
        with patch.dict('os.environ', {'LLM_PROVIDER': 'groq', 'GROQ_API_KEY': 'fake-key'}):
            with patch('tasks.agent._build_llm') as mock_build:
                mock_llm = mock_build.return_value[1]
                mock_build.return_value = ('openai/gpt-oss-120b', mock_llm)
                mock_llm.with_structured_output.return_value.invoke.side_effect = Exception('connection timed out')
                from importlib import reload
                import tasks.agent as agent_module
                with self.assertRaises(TimeoutError):
                    agent_module._llm_suggest(self.task, provider='groq')

    def test_error_logs_agent_run_as_error(self):
        with patch.dict('os.environ', {'LLM_PROVIDER': 'groq', 'GROQ_API_KEY': 'fake-key'}):
            with patch('tasks.agent._build_llm') as mock_build:
                mock_llm = mock_build.return_value[1]
                mock_build.return_value = ('openai/gpt-oss-120b', mock_llm)
                mock_llm.with_structured_output.return_value.invoke.side_effect = Exception('error')
                import tasks.agent as agent_module
                try:
                    agent_module._llm_suggest(self.task, provider='groq')
                except RuntimeError:
                    pass
        run = AgentRun.objects.get(task=self.task)
        self.assertEqual(run.status, AgentRun.Status.ERROR)
        self.assertIsNone(run.output)


# ---------------------------------------------------------------------------
# Tests de API (integración)
# ---------------------------------------------------------------------------

class TaskAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user('marcos', password='testpass123')
        self.other_user = User.objects.create_user('otro', password='testpass123')
        self.client.force_authenticate(user=self.user)

    # --- CRUD básico ---

    def test_create_task(self):
        resp = self.client.post('/api/tasks/', {'title': 'Nueva tarea', 'description': 'desc'})
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.data['title'], 'Nueva tarea')
        self.assertEqual(Task.objects.filter(owner=self.user).count(), 1)

    def test_list_returns_only_own_tasks(self):
        Task.objects.create(owner=self.user, title='Mía')
        Task.objects.create(owner=self.other_user, title='Ajena')
        resp = self.client.get('/api/tasks/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resp.data), 1)
        self.assertEqual(resp.data[0]['title'], 'Mía')

    def test_retrieve_own_task(self):
        task = Task.objects.create(owner=self.user, title='T')
        resp = self.client.get(f'/api/tasks/{task.id}/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_cannot_retrieve_other_users_task(self):
        task = Task.objects.create(owner=self.other_user, title='Ajena')
        resp = self.client.get(f'/api/tasks/{task.id}/')
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    def test_update_task(self):
        task = Task.objects.create(owner=self.user, title='Viejo')
        resp = self.client.patch(f'/api/tasks/{task.id}/', {'title': 'Nuevo'})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        task.refresh_from_db()
        self.assertEqual(task.title, 'Nuevo')

    def test_delete_task(self):
        task = Task.objects.create(owner=self.user, title='Eliminar')
        resp = self.client.delete(f'/api/tasks/{task.id}/')
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Task.objects.filter(id=task.id).exists())

    def test_filter_by_status(self):
        Task.objects.create(owner=self.user, title='Pendiente', status=Task.Status.PENDING)
        Task.objects.create(owner=self.user, title='Hecha', status=Task.Status.DONE)
        resp = self.client.get('/api/tasks/?status=pending')
        self.assertEqual(len(resp.data), 1)
        self.assertEqual(resp.data[0]['title'], 'Pendiente')

    def test_unauthenticated_request_rejected(self):
        self.client.force_authenticate(user=None)
        resp = self.client.get('/api/tasks/')
        # 401 (no 403): con JWT el front usa el 401 para volver al login
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_title_blank_returns_400(self):
        resp = self.client.post('/api/tasks/', {'title': '   '})
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_response_includes_subtasks_field(self):
        task = Task.objects.create(owner=self.user, title='T')
        resp = self.client.get(f'/api/tasks/{task.id}/')
        self.assertIn('subtasks', resp.data)
        self.assertEqual(resp.data['subtasks'], [])

    # --- Acción: suggest-subtasks ---

    def test_suggest_subtasks_with_fake_provider(self):
        task = Task.objects.create(owner=self.user, title='Lanzar producto')
        with patch.dict('os.environ', {'LLM_PROVIDER': 'fake'}):
            resp = self.client.post(f'/api/tasks/{task.id}/suggest-subtasks/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn('suggestions', resp.data)
        self.assertIsInstance(resp.data['suggestions'], list)
        self.assertGreater(len(resp.data['suggestions']), 0)

    def test_suggest_subtasks_logs_agent_run(self):
        task = Task.objects.create(owner=self.user, title='Tarea con agente')
        with patch.dict('os.environ', {'LLM_PROVIDER': 'fake'}):
            self.client.post(f'/api/tasks/{task.id}/suggest-subtasks/')
        self.assertEqual(AgentRun.objects.filter(task=task).count(), 1)

    def test_suggest_subtasks_timeout_returns_504(self):
        task = Task.objects.create(owner=self.user, title='Tarea lenta')
        with patch('tasks.agent.suggest_subtasks_for_task', side_effect=TimeoutError):
            resp = self.client.post(f'/api/tasks/{task.id}/suggest-subtasks/')
        self.assertEqual(resp.status_code, status.HTTP_504_GATEWAY_TIMEOUT)

    def test_suggest_subtasks_runtime_error_returns_503(self):
        task = Task.objects.create(owner=self.user, title='Tarea con error')
        with patch('tasks.agent.suggest_subtasks_for_task', side_effect=RuntimeError('sin cuota')):
            resp = self.client.post(f'/api/tasks/{task.id}/suggest-subtasks/')
        self.assertEqual(resp.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertIn('detail', resp.data)

    def test_suggest_subtasks_other_user_task_returns_404(self):
        task = Task.objects.create(owner=self.other_user, title='Ajena')
        with patch.dict('os.environ', {'LLM_PROVIDER': 'fake'}):
            resp = self.client.post(f'/api/tasks/{task.id}/suggest-subtasks/')
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    # --- Acción: save-subtasks ---

    def test_save_subtasks_creates_subtasks(self):
        task = Task.objects.create(owner=self.user, title='T')
        resp = self.client.post(
            f'/api/tasks/{task.id}/subtasks/',
            {'titles': ['Paso 1', 'Paso 2', 'Paso 3']},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(task.subtasks.count(), 3)

    def test_save_subtasks_replaces_previous(self):
        task = Task.objects.create(owner=self.user, title='T')
        Subtask.objects.create(task=task, title='Vieja', position=0)
        self.client.post(
            f'/api/tasks/{task.id}/subtasks/',
            {'titles': ['Nueva 1', 'Nueva 2']},
            format='json',
        )
        titles = list(task.subtasks.values_list('title', flat=True))
        self.assertNotIn('Vieja', titles)
        self.assertEqual(len(titles), 2)

    def test_save_subtasks_marks_suggested_by_ai(self):
        task = Task.objects.create(owner=self.user, title='T')
        self.client.post(
            f'/api/tasks/{task.id}/subtasks/',
            {'titles': ['IA sugirió esto'], 'suggested_by_ai': True},
            format='json',
        )
        subtask = task.subtasks.first()
        self.assertTrue(subtask.suggested_by_ai)

    def test_save_subtasks_empty_list_returns_400(self):
        task = Task.objects.create(owner=self.user, title='T')
        resp = self.client.post(
            f'/api/tasks/{task.id}/subtasks/',
            {'titles': []},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_save_subtasks_assigns_position(self):
        task = Task.objects.create(owner=self.user, title='T')
        self.client.post(
            f'/api/tasks/{task.id}/subtasks/',
            {'titles': ['Primero', 'Segundo', 'Tercero']},
            format='json',
        )
        positions = list(task.subtasks.order_by('position').values_list('position', flat=True))
        self.assertEqual(positions, [0, 1, 2])
