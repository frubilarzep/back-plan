from rest_framework import serializers

from .models import AgentRun, Subtask, Task


class SubtaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = Subtask
        fields = ["id", "title", "done", "position", "suggested_by_ai"]
        read_only_fields = ["id"]


class AgentRunSerializer(serializers.ModelSerializer):
    class Meta:
        model = AgentRun
        fields = ["id", "model", "status", "latency_ms", "created_at"]
        read_only_fields = fields


class TaskSerializer(serializers.ModelSerializer):
    subtasks = SubtaskSerializer(many=True, read_only=True)
    owner = serializers.HiddenField(default=serializers.CurrentUserDefault())

    class Meta:
        model = Task
        fields = [
            "id",
            "owner",
            "title",
            "description",
            "status",
            "category",
            "ai_reasoning",
            "analyzed_at",
            "subtasks",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "ai_reasoning", "analyzed_at", "created_at", "updated_at"]

    def validate_title(self, value: str) -> str:
        value = value.strip()
        if not value:
            raise serializers.ValidationError("El título no puede estar vacío.")
        return value

    def validate_description(self, value: str) -> str:
        if len(value) > 2000:
            raise serializers.ValidationError("La descripción no puede superar los 2000 caracteres.")
        return value


class SubtaskBulkSerializer(serializers.Serializer):
    titles = serializers.ListField(
        child=serializers.CharField(max_length=200),
        min_length=1,
        max_length=10,
    )
    suggested_by_ai = serializers.BooleanField(default=False)
