"""Agente de IA para sugerir subtareas dado el título y descripción de una tarea."""

import os
import time
from typing import Any

from pydantic import BaseModel, ConfigDict

from .models import AgentRun, Task

_DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"
_DEFAULT_DEEPSEEK_MODEL = "deepseek-chat"


class _Suggestion(BaseModel):
    """Esquema de salida estructurada del agente."""

    model_config = ConfigDict(extra="forbid")

    subtasks: list[str]
    reasoning: str
    category: str


def suggest_subtasks_for_task(task: Task) -> list[str]:
    """Sugiere subtareas para la tarea dada. Registra la llamada en AgentRun."""
    provider = os.environ.get("LLM_PROVIDER", "groq").lower()
    if provider == "fake":
        return _fake_suggest(task)
    if provider == "deepseek":
        return _llm_suggest(task, provider="deepseek")
    return _llm_suggest(task, provider="groq")


# ---------------------------------------------------------------------------
# Fake provider (tests / CI sin clave)
# ---------------------------------------------------------------------------

def _fake_suggest(task: Task) -> list[str]:
    suggestions = [
        f"Definir alcance de «{task.title}»",
        f"Investigar dependencias para «{task.title}»",
        f"Implementar solución de «{task.title}»",
        f"Revisar y validar «{task.title}»",
    ]
    _record_agent_run(
        task=task,
        model="fake",
        output={"subtasks": suggestions, "reasoning": "Modo fake", "category": ""},
        status=AgentRun.Status.SUCCESS,
        latency_ms=0,
    )
    return suggestions


# ---------------------------------------------------------------------------
# LLM providers (Groq + DeepSeek)
# ---------------------------------------------------------------------------

def _llm_suggest(task: Task, *, provider: str) -> list[str]:
    model_name, llm = _build_llm(provider)
    structured_llm = llm.with_structured_output(
        _Suggestion,
        method="json_schema",
        strict=True,
    )

    messages = _build_messages(task)
    input_payload: dict[str, Any] = {
        "title": task.title,
        "description": task.description,
    }

    start = time.monotonic()
    try:
        result: _Suggestion = structured_llm.invoke(messages)
        latency_ms = int((time.monotonic() - start) * 1000)
    except Exception as exc:
        latency_ms = int((time.monotonic() - start) * 1000)
        _record_agent_run(
            task=task,
            model=model_name,
            output=None,
            status=AgentRun.Status.ERROR,
            latency_ms=latency_ms,
            error=str(exc),
            input_payload=input_payload,
        )
        _raise_typed_error(exc)

    output_payload = {
        "subtasks": result.subtasks,
        "reasoning": result.reasoning,
        "category": result.category,
    }
    _record_agent_run(
        task=task,
        model=model_name,
        output=output_payload,
        status=AgentRun.Status.SUCCESS,
        latency_ms=latency_ms,
        input_payload=input_payload,
    )

    # Actualizar razonamiento y fecha de análisis en la tarea
    _update_task_ai_fields(task, result)

    return result.subtasks


def _build_llm(provider: str):
    if provider == "groq":
        from langchain_groq import ChatGroq

        model_name = os.environ.get("GROQ_MODEL", _DEFAULT_GROQ_MODEL)
        api_key = os.environ.get("GROQ_API_KEY", "")
        return model_name, ChatGroq(model=model_name, api_key=api_key, temperature=0)

    if provider == "deepseek":
        from langchain_openai import ChatOpenAI

        model_name = os.environ.get("DEEPSEEK_MODEL", _DEFAULT_DEEPSEEK_MODEL)
        api_key = os.environ.get("DEEPSEEK_API_KEY", "")
        return model_name, ChatOpenAI(
            model=model_name,
            api_key=api_key,
            base_url="https://api.deepseek.com/v1",
            temperature=0,
        )

    raise ValueError(f"Proveedor LLM desconocido: {provider!r}")


def _build_messages(task: Task) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": (
                "Eres un asistente experto en gestión de proyectos. "
                "Tu objetivo es descomponer tareas en subtareas accionables y concretas. "
                "Responde SIEMPRE con JSON válido que cumpla el esquema indicado. "
                "Las subtareas deben ser entre 3 y 6, en español, breves y orientadas a la acción."
            ),
        },
        {
            "role": "user",
            "content": (
                "Descompón la siguiente tarea en subtareas accionables.\n\n"
                f"Título:\n```\n{task.title}\n```\n\n"
                f"Descripción:\n```\n{task.description or '(sin descripción)'}\n```\n\n"
                "Devuelve las subtareas, tu razonamiento breve y la categoría más adecuada "
                f"entre: {', '.join(Task.Category.values)}."
            ),
        },
    ]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _record_agent_run(
    task: Task,
    *,
    model: str,
    output: dict[str, Any] | None,
    status: str,
    latency_ms: int,
    error: str = "",
    input_payload: dict[str, Any] | None = None,
) -> AgentRun:
    if input_payload is None:
        input_payload = {"title": task.title, "description": task.description}
    return AgentRun.objects.create(
        task=task,
        model=model,
        input=input_payload,
        output=output,
        status=status,
        error=error,
        latency_ms=latency_ms,
    )


def _update_task_ai_fields(task: Task, result: _Suggestion) -> None:
    from django.utils import timezone

    update_fields: list[str] = ["ai_reasoning", "analyzed_at"]
    task.ai_reasoning = result.reasoning
    task.analyzed_at = timezone.now()

    if result.category in Task.Category.values:
        task.category = result.category
        update_fields.append("category")

    task.save(update_fields=update_fields)


def _raise_typed_error(exc: Exception) -> None:
    msg = str(exc).lower()
    if "timeout" in msg or "timed out" in msg:
        raise TimeoutError("El agente tardó demasiado.") from exc
    if "429" in msg or "rate limit" in msg:
        raise RuntimeError("Límite de peticiones del agente alcanzado. Intenta más tarde.") from exc
    raise RuntimeError(f"Error del agente: {exc}") from exc
