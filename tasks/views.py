from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view, inline_serializer
from rest_framework import permissions, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response

from .models import Subtask, Task
from .serializers import SubtaskBulkSerializer, TaskSerializer


_detail_response = inline_serializer(
    name="Detail",
    fields={"detail": serializers.CharField()},
)


@extend_schema_view(
    list=extend_schema(
        parameters=[
            OpenApiParameter(
                "status",
                str,
                enum=Task.Status.values,
                description="Filtra las tareas por estado.",
            ),
        ],
    ),
)
class TaskViewSet(viewsets.ModelViewSet):
    serializer_class = TaskSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # generación del schema OpenAPI
            return Task.objects.none()
        qs = Task.objects.filter(owner=self.request.user).prefetch_related("subtasks")
        status_filter = self.request.query_params.get("status")
        if status_filter in Task.Status.values:
            qs = qs.filter(status=status_filter)
        return qs

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    @extend_schema(
        request=None,
        responses={
            200: inline_serializer(
                name="SubtaskSuggestions",
                fields={"suggestions": serializers.ListField(child=serializers.CharField())},
            ),
            503: _detail_response,
            504: _detail_response,
        },
    )
    @action(detail=True, methods=["post"], url_path="suggest-subtasks")
    def suggest_subtasks(self, request: Request, pk: int | None = None) -> Response:
        """Llama al agente de IA y devuelve subtareas sugeridas (sin guardar)."""
        from .agent import suggest_subtasks_for_task

        task = self.get_object()
        try:
            suggestions = suggest_subtasks_for_task(task)
        except TimeoutError:
            return Response(
                {"detail": "El agente tardó demasiado. Intenta de nuevo."},
                status=status.HTTP_504_GATEWAY_TIMEOUT,
            )
        except RuntimeError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response({"suggestions": suggestions})

    @extend_schema(request=SubtaskBulkSerializer, responses={201: TaskSerializer})
    @action(detail=True, methods=["post"], url_path="subtasks")
    def save_subtasks(self, request: Request, pk: int | None = None) -> Response:
        """Guarda las subtareas aceptadas por el usuario (reemplaza las existentes)."""
        task = self.get_object()
        serializer = SubtaskBulkSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        suggested_by_ai = serializer.validated_data.get("suggested_by_ai", False)
        titles: list[str] = serializer.validated_data["titles"]

        task.subtasks.all().delete()
        new_subtasks = [
            Subtask(
                task=task,
                title=title.strip(),
                position=i,
                suggested_by_ai=suggested_by_ai,
            )
            for i, title in enumerate(titles)
            if title.strip()
        ]
        Subtask.objects.bulk_create(new_subtasks)

        # Re-fetch para limpiar el caché del ORM y devolver las subtareas recién creadas
        task = Task.objects.prefetch_related("subtasks").get(pk=task.pk)

        return Response(
            TaskSerializer(task, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )
