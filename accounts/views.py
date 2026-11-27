from itertools import groupby

from django.contrib import messages
from django.contrib.auth.views import LoginView
from django.db.models import Count, Exists, OuterRef, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.views.generic import TemplateView

from routines.forms import RoutineForm, RoutineItemFormSet
from routines.models import Routine
from routines.services import (
    create_routine_version,
    group_workout_logs_by_week,
)
from scheduling.models import Reservation, TimeBlock
from scheduling.services import BookingError, book_block, cancel_reservation

from .decorators import admin_required, student_required
from .forms import SpanishAuthenticationForm, StudentCreateForm
from .mixins import AdminRequiredMixin, StudentRequiredMixin
from .models import StudentActivityLog, User
from .services import create_student, log_activity

STUDENT_CREDENTIALS_SESSION_KEY = "student_credentials"


class RoleBasedLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = SpanishAuthenticationForm
    redirect_authenticated_user = True

    def get_success_url(self):
        redirect_url = self.get_redirect_url()
        if redirect_url:
            return redirect_url
        if self.request.user.role == User.Role.ADMIN:
            return reverse("panel_home")
        return reverse("student_home")


def home_redirect(request):
    if not request.user.is_authenticated:
        return redirect("login")
    if request.user.role == User.Role.ADMIN:
        return redirect("panel_home")
    return redirect("student_home")


class PanelHomeView(AdminRequiredMixin, TemplateView):
    template_name = "panel/home.html"


class StudentHomeView(StudentRequiredMixin, TemplateView):
    template_name = "student/home.html"


def _get_student(pk):
    return get_object_or_404(
        User.objects.select_related("student_profile"),
        pk=pk,
        role=User.Role.STUDENT,
    )


def _routine_items_from_formset(formset):
    items = []
    for item_form in formset.forms:
        data = item_form.cleaned_data
        if not data or data.get("DELETE") or not data.get("exercise"):
            continue
        items.append(
            {
                "exercise": data["exercise"],
                "sets": data["sets"],
                "load": data["load"],
            }
        )
    return items


@admin_required
def panel_student_list(request):
    query = request.GET.get("q", "").strip()
    students = User.objects.filter(role=User.Role.STUDENT).select_related(
        "student_profile"
    )

    if query:
        students = students.filter(
            Q(first_name__icontains=query) | Q(last_name__icontains=query)
        )

    students = students.order_by("first_name", "last_name", "username")
    return render(
        request,
        "accounts/student_list.html",
        {"students": students, "query": query},
    )


@admin_required
def panel_student_create(request):
    if request.method == "POST":
        form = StudentCreateForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            student, password = create_student(
                first_name=data["first_name"],
                phone=data["phone"],
                weight_kg=data["weight_kg"],
                height_cm=data["height_cm"],
                goal=data["goal"],
                injuries=data["injuries"],
            )
            request.session[STUDENT_CREDENTIALS_SESSION_KEY] = {
                "student_id": student.pk,
                "username": student.username,
                "password": password,
            }
            messages.success(request, "Alumno creado correctamente.")
            return redirect("panel_student_detail", pk=student.pk)
    else:
        form = StudentCreateForm()

    return render(request, "accounts/student_form.html", {"form": form})


@admin_required
def panel_student_detail(request, pk):
    student = _get_student(pk)
    credentials = request.session.get(STUDENT_CREDENTIALS_SESSION_KEY)

    if credentials and credentials.get("student_id") == student.pk:
        credentials = request.session.pop(STUDENT_CREDENTIALS_SESSION_KEY)
    else:
        credentials = None

    return render(
        request,
        "accounts/student_detail.html",
        {
            "student": student,
            "profile": getattr(student, "student_profile", None),
            "credentials": credentials,
            "active_tab": "datos",
        },
    )


@admin_required
def panel_student_routine(request, pk):
    student = _get_student(pk)
    current_routine = (
        student.routines.filter(
            kind=Routine.Kind.ASSIGNED,
            is_current=True,
        )
        .prefetch_related("items__exercise")
        .first()
    )
    routine_instance = current_routine or Routine(
        student=student,
        created_by=request.user,
        kind=Routine.Kind.ASSIGNED,
    )

    if request.method == "POST":
        form = RoutineForm(request.POST, instance=routine_instance)
        formset = RoutineItemFormSet(request.POST, instance=routine_instance)

        form_is_valid = form.is_valid()
        formset_is_valid = formset.is_valid()

        if form_is_valid and formset_is_valid:
            items = _routine_items_from_formset(formset)

            routine = create_routine_version(
                student=student,
                created_by=request.user,
                previous=current_routine,
                notes=form.cleaned_data["notes"],
                items=items,
            )
            log_activity(
                student=student,
                actor=request.user,
                action_type=StudentActivityLog.ActionType.ROUTINE_ASSIGNED,
                description=f"Rutina asignada (versión #{routine.pk}).",
            )
            messages.success(
                request,
                f"Rutina guardada como versión #{routine.pk}.",
            )
            return redirect("panel_student_routine", pk=student.pk)
    else:
        form = RoutineForm(instance=routine_instance)
        formset = RoutineItemFormSet(instance=routine_instance)

    return render(
        request,
        "accounts/student_routine.html",
        {
            "student": student,
            "routine": current_routine,
            "form": form,
            "formset": formset,
            "active_tab": "rutina",
        },
    )


@admin_required
def panel_student_history(request, pk):
    student = _get_student(pk)
    routines = student.routines.filter(kind=Routine.Kind.SELF).prefetch_related(
        "items__exercise"
    )
    weeks = group_workout_logs_by_week(
        student.workout_logs.prefetch_related("entries__exercise")
    )
    activity_logs = student.activity_logs.select_related("actor")
    return render(
        request,
        "accounts/student_history.html",
        {
            "student": student,
            "routines": routines,
            "weeks": weeks,
            "sessions_count": sum(len(week["logs"]) for week in weeks),
            "activity_logs": activity_logs,
            "active_tab": "historial",
        },
    )


@admin_required
def panel_student_payments(request, pk):
    student = _get_student(pk)
    return render(
        request,
        "accounts/student_payments.html",
        {"student": student, "active_tab": "pagos"},
    )


@student_required
def student_routine(request):
    routine = (
        request.user.routines.filter(
            kind=Routine.Kind.ASSIGNED,
            is_current=True,
        )
        .prefetch_related("items__exercise")
        .first()
    )
    return render(request, "student/routine.html", {"routine": routine})


@student_required
def student_routine_build(request):
    current_routine = (
        request.user.routines.filter(
            kind=Routine.Kind.SELF,
            is_current=True,
        )
        .prefetch_related("items__exercise")
        .first()
    )
    routine_instance = current_routine or Routine(
        student=request.user,
        created_by=request.user,
        kind=Routine.Kind.SELF,
    )

    if request.method == "POST":
        form = RoutineForm(request.POST, instance=routine_instance)
        formset = RoutineItemFormSet(request.POST, instance=routine_instance)

        form_is_valid = form.is_valid()
        formset_is_valid = formset.is_valid()

        if form_is_valid and formset_is_valid:
            items = _routine_items_from_formset(formset)
            routine = create_routine_version(
                student=request.user,
                created_by=request.user,
                previous=current_routine,
                notes=form.cleaned_data["notes"],
                items=items,
                kind=Routine.Kind.SELF,
            )
            log_activity(
                student=request.user,
                actor=request.user,
                action_type=(StudentActivityLog.ActionType.ROUTINE_SELF_CREATED),
                description=(
                    f"El alumno creó una rutina propia (versión #{routine.pk})."
                ),
            )
            messages.success(
                request,
                f"Tu rutina fue guardada como versión #{routine.pk}.",
            )
            return redirect("student_routine_build")
    else:
        form = RoutineForm(instance=routine_instance)
        formset = RoutineItemFormSet(instance=routine_instance)

    return render(
        request,
        "student/routine_build.html",
        {
            "routine": current_routine,
            "form": form,
            "formset": formset,
        },
    )


@student_required
def student_reservations(request):
    blocks = list(
        TimeBlock.objects.filter(
            date__gte=timezone.localdate(),
            is_open=True,
        )
        .annotate(
            taken=Count(
                "reservations",
                filter=Q(reservations__cancelled_at__isnull=True),
            ),
            is_booked=Exists(
                Reservation.objects.filter(
                    block=OuterRef("pk"),
                    student=request.user,
                    cancelled_at__isnull=True,
                )
            ),
        )
        .order_by("date", "start_time")
    )
    grouped = [
        {"date": day, "blocks": list(day_blocks)}
        for day, day_blocks in groupby(blocks, key=lambda block: block.date)
    ]
    return render(
        request,
        "student/reservations.html",
        {"grouped_blocks": grouped},
    )


BOOKING_ERROR_MESSAGES = {
    "closed": "Este bloque ya está cerrado.",
    "full": "Sin disponibilidad para este horario.",
    "already_booked": "Ya tienes una reserva en este bloque.",
    "not_booked": "No tienes una reserva activa en este bloque.",
}


def _booking_error_message(exc):
    return BOOKING_ERROR_MESSAGES.get(
        exc.code,
        "No se pudo completar la reserva.",
    )


def _block_card_context(block, student, error_message=None):
    taken = block.reservations.filter(cancelled_at__isnull=True).count()
    block.taken = taken
    block.is_booked = block.reservations.filter(
        student=student,
        cancelled_at__isnull=True,
    ).exists()
    return {"time_block": block, "error_message": error_message}


@student_required
@require_POST
def student_book_block(request, pk):
    block = get_object_or_404(TimeBlock, pk=pk)
    error_message = None

    try:
        book_block(student=request.user, block=block)
    except BookingError as exc:
        error_message = _booking_error_message(exc)

    if request.headers.get("HX-Request"):
        block.refresh_from_db()
        return render(
            request,
            "student/_time_block_card.html",
            _block_card_context(block, request.user, error_message),
        )

    if error_message:
        messages.error(request, error_message)
    else:
        messages.success(request, "Reserva confirmada.")
    return redirect("student_reservations")


@student_required
@require_POST
def student_cancel_reservation(request, pk):
    block = get_object_or_404(TimeBlock, pk=pk)
    error_message = None

    try:
        cancel_reservation(student=request.user, block=block)
    except BookingError as exc:
        error_message = _booking_error_message(exc)

    if request.headers.get("HX-Request"):
        block.refresh_from_db()
        return render(
            request,
            "student/_time_block_card.html",
            _block_card_context(block, request.user, error_message),
        )

    if error_message:
        messages.error(request, error_message)
    else:
        messages.success(request, "Reserva cancelada.")
    return redirect("student_reservations")
