from django.conf import settings
from django.db import models


class Task(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pendiente'
        DONE = 'done', 'Hecha'

    class Category(models.TextChoices):
        PERSONAL = 'personal', 'Personal'
        TRABAJO = 'trabajo', 'Trabajo'
        URGENTE = 'urgente', 'Urgente'
        ESTUDIO = 'estudio', 'Estudio'
        OTRO = 'otro', 'Otro'

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='tasks',
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    category = models.CharField(
        max_length=10,
        choices=Category.choices,
        null=True,
        blank=True,
    )
    ai_reasoning = models.TextField(blank=True)
    # NULL = la tarea aún no ha sido analizada por la IA
    analyzed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['owner', 'status'])]

    def __str__(self):
        return self.title


class Subtask(models.Model):
    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name='subtasks',
    )
    title = models.CharField(max_length=200)
    done = models.BooleanField(default=False)
    position = models.PositiveIntegerField(default=0)
    suggested_by_ai = models.BooleanField(default=False)

    class Meta:
        ordering = ['task', 'position', 'id']

    def __str__(self):
        return self.title


class AgentRun(models.Model):
    """Historial de llamadas al agente de IA para una tarea."""

    class Status(models.TextChoices):
        SUCCESS = 'success', 'Éxito'
        ERROR = 'error', 'Error'

    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name='agent_runs',
    )
    model = models.CharField(max_length=100, default='llama-3.3-70b-versatile')
    # {title, description}
    input = models.JSONField()
    # {category, subtasks, reasoning}; NULL si la llamada falló
    output = models.JSONField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices)
    error = models.TextField(blank=True)
    latency_ms = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.task} · {self.status} · {self.created_at:%Y-%m-%d %H:%M}'
