from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import admin_required, student_required
from accounts.models import StudentActivityLog, User
from accounts.services import log_activity

from .forms import WorkoutLogEntryFormSet, WorkoutLogForm
from .models import Routine, WorkoutLog
from .services import AIServiceError, get_ai_routine_advice, render_ai_markdown

AI_ERROR_MESSAGES = {
    "missing_api_key": ("El asistente no está configurado. Avisa a tu profesor."),
    "request_failed": (
        "No pudimos obtener una respuesta del asistente. Intenta nuevamente."
    ),
}


@student_required
@require_POST
def ai_chat_view(request):
    user_message = request.POST.get("message", "").strip()

    if not user_message:
        return render(
            request,
            "routines/partials/chat_bubble.html",
            {"error": "Escribe una consulta para el asistente."},
        )

    student_profile = getattr(request.user, "student_profile", None)

    try:
        advice = get_ai_routine_advice(student_profile, user_message)
    except AIServiceError as exc:
        return render(
            request,
            "routines/partials/chat_bubble.html",
            {
                "error": AI_ERROR_MESSAGES.get(
                    exc.code,
                    "No pudimos obtener una respuesta del asistente.",
                ),
                "user_message": user_message,
            },
        )

    if not advice.strip():
        advice = "No obtuve una respuesta. Intenta reformular tu consulta."

    return render(
        request,
        "routines/partials/chat_bubble.html",
        {
            "advice": render_ai_markdown(advice),
            "user_message": user_message,
        },
    )


def _routine_log_initial(routine):
    return [
        {
            "exercise": item.exercise,
            "sets_reps": f"{item.sets}x",
            "load": item.load,
        }
        for item in routine.items.all()
    ]


@admin_required
def panel_student_logbook(request, pk):
    return redirect("panel_student_history", pk=pk)


@admin_required
def panel_student_logbook_new(request, pk):
    student = get_object_or_404(User, pk=pk, role=User.Role.STUDENT)
    current_routine = (
        student.routines.filter(
            kind=Routine.Kind.ASSIGNED,
            is_current=True,
        )
        .prefetch_related("items__exercise")
        .first()
    )
    log = WorkoutLog(student=student)

    if request.method == "POST":
        form = WorkoutLogForm(request.POST, instance=log)
        formset = WorkoutLogEntryFormSet(request.POST, instance=log)

        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                log = form.save(commit=False)
                log.student = student
                log.save()
                formset.instance = log
                formset.save()
                log_activity(
                    student=student,
                    actor=request.user,
                    action_type=(StudentActivityLog.ActionType.WORKOUT_LOGGED),
                    description=(
                        f"Sesión del {log.date:%d/%m/%Y} registrada en la bitácora."
                    ),
                )
            messages.success(request, "Sesión registrada en la bitácora.")
            return redirect("panel_student_logbook_new", pk=student.pk)
    else:
        initial_entries = None
        if request.GET.get("desde") == "rutina" and current_routine:
            initial_entries = _routine_log_initial(current_routine)

        form = WorkoutLogForm(instance=log)
        formset = WorkoutLogEntryFormSet(instance=log, initial=initial_entries)
        if initial_entries:
            formset.extra = 0

    recent_logs = student.workout_logs.prefetch_related("entries__exercise")[:10]

    return render(
        request,
        "routines/workout_log_form.html",
        {
            "student": student,
            "form": form,
            "formset": formset,
            "current_routine": current_routine,
            "recent_logs": recent_logs,
            "active_tab": "historial",
        },
    )
