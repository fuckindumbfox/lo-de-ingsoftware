import html
import re
from datetime import timedelta

import markdown
from django.conf import settings
from django.db import transaction
from openai import OpenAI, OpenAIError

from catalog.models import Exercise

from .models import Routine, RoutineItem

DEEPSEEK_BASE_URL = "https://api.deepseek.com"

_HTML_URL_ATTRIBUTE = re.compile(r'(?i)\b(href|src)="([^"]*)"')
_SAFE_URL_PREFIXES = ("http://", "https://", "mailto:", "/", "#", "?")


def _sanitize_url_attribute(match):
    """Keep safe link targets and neutralize dangerous URL schemes."""
    attribute, url = match.groups()
    normalized = re.sub(r"[\s\x00-\x1f]+", "", html.unescape(url)).lower()
    if normalized.startswith("//") or not normalized.startswith(_SAFE_URL_PREFIXES):
        return f'{attribute}="#"'
    return match.group(0)


def render_ai_markdown(text):
    """Render AI Markdown after neutralizing raw HTML and unsafe URLs.

    ``python-markdown`` passes raw HTML through unchanged, so the text is
    escaped before rendering. Links are restricted to http(s), mailto and
    relative anchors to block ``javascript:``/``data:`` payloads.
    """
    escaped = html.escape(text or "", quote=False)
    rendered = markdown.markdown(escaped)
    return _HTML_URL_ATTRIBUTE.sub(_sanitize_url_attribute, rendered)


class AIServiceError(Exception):
    """Raised when the AI advice service cannot produce a response."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _format_student_profile(student_profile):
    if student_profile is None:
        return "sin perfil registrado"

    parts = []
    if student_profile.goal:
        parts.append(f"objetivo: {student_profile.goal}")
    if student_profile.weight_kg:
        parts.append(f"peso: {student_profile.weight_kg} kg")
    if student_profile.height_cm:
        parts.append(f"altura: {student_profile.height_cm} cm")
    if student_profile.injuries:
        parts.append(f"lesiones: {student_profile.injuries}")

    return ", ".join(parts) or "sin datos registrados"


def get_ai_routine_advice(student_profile, user_message):
    """Request routine advice from DeepSeek using the active exercise catalog."""
    if not settings.DEEPSEEK_API_KEY:
        raise AIServiceError("missing_api_key")

    active_exercises = ", ".join(
        Exercise.objects.active().values_list("name", flat=True)
    )
    system_message = (
        "Eres un entrenador personal chileno. "
        f"Perfil del alumno: {_format_student_profile(student_profile)}. "
        "REGLA ESTRICTA: Solo puedes recomendar ejercicios de esta lista: "
        f"{active_exercises}. "
        "Responde breve, motivador y en español de Chile."
    )

    client = OpenAI(
        api_key=settings.DEEPSEEK_API_KEY,
        base_url=DEEPSEEK_BASE_URL,
    )

    try:
        completion = client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": system_message},
                {"role": "user", "content": user_message},
            ],
            temperature=0.7,
        )
    except OpenAIError as exc:
        raise AIServiceError("request_failed") from exc

    return completion.choices[0].message.content or ""


@transaction.atomic
def create_routine_version(
    *,
    student,
    created_by,
    previous,
    notes,
    items,
    kind=Routine.Kind.ASSIGNED,
):
    """Create a new routine version and deprecate the previous one."""
    if previous is not None:
        previous.is_current = False
        previous.save(update_fields=["is_current"])

    routine = Routine.objects.create(
        student=student,
        created_by=created_by,
        kind=kind,
        notes=notes,
        is_current=True,
        replaces=previous,
    )

    for order, item in enumerate(items, start=1):
        RoutineItem.objects.create(
            routine=routine,
            exercise=item["exercise"],
            sets=item["sets"],
            load=item["load"],
            order=order,
        )

    return routine


SPANISH_MONTHS = (
    "Ene",
    "Feb",
    "Mar",
    "Abr",
    "May",
    "Jun",
    "Jul",
    "Ago",
    "Sep",
    "Oct",
    "Nov",
    "Dic",
)


def group_workout_logs_by_week(logs):
    """Group workout logs into ISO weeks, newest week and day first."""
    groups = []
    current_start = None

    for log in sorted(logs, key=lambda item: item.date, reverse=True):
        week_start = log.date - timedelta(days=log.date.weekday())

        if week_start != current_start:
            current_start = week_start
            groups.append(
                {
                    "start": week_start,
                    "end": week_start + timedelta(days=6),
                    "label": (
                        f"Semana del {week_start.day} "
                        f"{SPANISH_MONTHS[week_start.month - 1]} "
                        f"{week_start.year}"
                    ),
                    "logs": [],
                }
            )

        groups[-1]["logs"].append(log)

    return groups
