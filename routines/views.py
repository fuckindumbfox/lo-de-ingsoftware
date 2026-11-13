import markdown
from django.shortcuts import render
from django.views.decorators.http import require_POST

from accounts.decorators import student_required

from .services import AIServiceError, get_ai_routine_advice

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
            "advice": markdown.markdown(advice),
            "user_message": user_message,
        },
    )
