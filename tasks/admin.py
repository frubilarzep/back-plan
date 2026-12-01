from django.contrib import admin

from .models import AgentRun, Subtask, Task


class SubtaskInline(admin.TabularInline):
    model = Subtask
    extra = 0


class AgentRunInline(admin.TabularInline):
    model = AgentRun
    extra = 0
    can_delete = False
    fields = ('created_at', 'model', 'status', 'latency_ms')
    readonly_fields = fields
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ('title', 'owner', 'status', 'category', 'analyzed_at', 'created_at')
    list_filter = ('status', 'category')
    search_fields = ('title', 'description')
    readonly_fields = ('created_at', 'updated_at')
    inlines = [SubtaskInline, AgentRunInline]


@admin.register(AgentRun)
class AgentRunAdmin(admin.ModelAdmin):
    list_display = ('task', 'model', 'status', 'latency_ms', 'created_at')
    list_filter = ('status', 'model')
    readonly_fields = ('created_at',)
