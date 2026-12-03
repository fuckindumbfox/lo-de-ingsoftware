"""Unit tests that close the coverage gaps found in the baseline run.

These tests target branches and lines that the original 156-test suite left
uncovered in ``accounts``, ``catalog``, ``routines`` and ``scheduling``.
"""

from datetime import time
from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import StudentProfile
from accounts.services import create_student
from routines.forms import WorkoutLogEntryForm
from routines.models import Routine, RoutineItem, WorkoutLog, WorkoutLogEntry
from routines.services import _format_student_profile
from scheduling.models import Reservation, TimeBlock

from .helpers import (
    make_admin,
    make_block,
    make_exercise,
    make_student,
    routine_post_data,
)


class AccountServiceGapTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_admin()
        cls.student = make_student()
        cls.other = make_student("qa-bruno", first_name="Bruno", last_name="Díaz")

    def test_generate_username_adds_a_suffix_on_collision(self):
        first, _ = create_student(first_name="Ana")
        second, _ = create_student(first_name="Ana")

        self.assertEqual(first.username, "ana")
        self.assertEqual(second.username, "ana2")
        self.assertEqual(
            StudentProfile.objects.filter(user__in=[first, second]).count(), 2
        )

    def test_create_form_get_renders_the_empty_form(self):
        self.client.force_login(self.admin)

        response = self.client.get(reverse("panel_student_create"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "accounts/student_form.html")
        self.assertIn("form", response.context)

    def test_non_htmx_booking_error_uses_messages_framework(self):
        self.client.force_login(self.student)
        block = make_block(self.admin, capacity=1)
        Reservation.objects.create(student=self.other, block=block)

        response = self.client.post(
            reverse("student_book_block", args=[block.pk]),
            follow=True,
        )

        self.assertRedirects(response, reverse("student_reservations"))
        self.assertContains(response, "Sin disponibilidad para este horario.")
        self.assertFalse(
            Reservation.objects.filter(student=self.student, block=block).exists()
        )

    def test_non_htmx_cancel_success_uses_messages_framework(self):
        self.client.force_login(self.student)
        block = make_block(self.admin)
        Reservation.objects.create(student=self.student, block=block)

        response = self.client.post(
            reverse("student_cancel_reservation", args=[block.pk]),
            follow=True,
        )

        self.assertRedirects(response, reverse("student_reservations"))
        self.assertContains(response, "Reserva cancelada.")
        self.assertFalse(
            Reservation.objects.filter(
                student=self.student,
                block=block,
                cancelled_at__isnull=True,
            ).exists()
        )

    def test_non_htmx_cancel_error_uses_messages_framework(self):
        self.client.force_login(self.student)
        block = make_block(self.admin)

        response = self.client.post(
            reverse("student_cancel_reservation", args=[block.pk]),
            follow=True,
        )

        self.assertRedirects(response, reverse("student_reservations"))
        self.assertContains(
            response,
            "No tienes una reserva activa en este bloque.",
        )


class CatalogGapTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_admin()
        cls.student = make_student()
        cls.active = make_exercise("Sentadilla")
        cls.inactive = make_exercise("Press banca", active=False)
        cls.other_inactive = make_exercise("Curl mancuerna", active=False)

    def setUp(self):
        self.client.force_login(self.admin)

    def test_create_form_get_renders(self):
        response = self.client.get(reverse("catalog:exercise_create"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "catalog/exercise_form.html")
        self.assertIn("form", response.context)

    def test_update_form_get_renders(self):
        response = self.client.get(
            reverse("catalog:exercise_update", args=[self.active.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "catalog/exercise_form.html")
        self.assertEqual(response.context["exercise"], self.active)

    def test_activate_view_only_accepts_post(self):
        response = self.client.get(
            reverse("catalog:exercise_activate", args=[self.inactive.pk])
        )

        self.assertEqual(response.status_code, 405)

    def test_editing_a_routine_still_offers_its_current_inactive_exercise(self):
        routine = Routine.objects.create(
            student=self.student,
            created_by=self.admin,
            kind=Routine.Kind.ASSIGNED,
            is_current=True,
        )
        RoutineItem.objects.create(
            routine=routine,
            exercise=self.inactive,
            sets=3,
            load="10 kg",
            order=1,
        )

        response = self.client.get(
            reverse("panel_student_routine", args=[self.student.pk])
        )

        form = response.context["formset"].forms[0]
        queryset = form.fields["exercise"].queryset
        self.assertIn(self.inactive, queryset)
        self.assertNotIn(self.other_inactive, queryset)

    def test_inactive_exercise_remains_in_the_student_history(self):
        routine = Routine.objects.create(
            student=self.student,
            created_by=self.student,
            kind=Routine.Kind.SELF,
            is_current=True,
        )
        RoutineItem.objects.create(
            routine=routine,
            exercise=self.inactive,
            sets=4,
            load="12 kg",
            order=1,
        )
        self.inactive.deactivate()

        response = self.client.get(
            reverse("panel_student_history", args=[self.student.pk])
        )

        self.assertContains(response, "Press banca")


class RoutineGapTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_admin()
        cls.student = make_student()
        cls.squat = make_exercise("Sentadilla")
        cls.row = make_exercise("Remo")

    def test_string_representations(self):
        routine = Routine.objects.create(
            student=self.student,
            created_by=self.admin,
            kind=Routine.Kind.ASSIGNED,
        )
        item = RoutineItem.objects.create(
            routine=routine,
            exercise=self.squat,
            sets=4,
            load="20 kg",
            order=1,
        )
        log = WorkoutLog.objects.create(student=self.student)
        entry = WorkoutLogEntry.objects.create(
            log=log,
            exercise=self.squat,
            sets_reps="3x10",
            load="15k",
        )
        custom = WorkoutLogEntry.objects.create(
            log=log,
            custom_exercise_name="Remo con banda",
            sets_reps="3x12",
            load="Banda",
        )

        self.assertEqual(str(routine), "Rutina de Ana Pérez (Asignada)")
        self.assertEqual(str(item), "Sentadilla - 4 x 20 kg")
        self.assertEqual(str(log), f"Bitácora de Ana Pérez ({log.date})")
        self.assertEqual(str(entry), "Sentadilla - 3x10 (15k)")
        self.assertEqual(str(custom), "Remo con banda - 3x12 (Banda)")

    def test_profile_formatter_handles_missing_data(self):
        self.assertEqual(
            _format_student_profile(None),
            "sin perfil registrado",
        )
        empty_profile = SimpleNamespace(
            goal="",
            weight_kg=None,
            height_cm=None,
            injuries="",
        )
        self.assertEqual(
            _format_student_profile(empty_profile),
            "sin datos registrados",
        )

    @patch("routines.views.get_ai_routine_advice")
    def test_blank_ai_response_uses_the_spanish_fallback(self, mock_advice):
        mock_advice.return_value = "   "
        self.client.force_login(self.student)

        response = self.client.post(
            reverse("student_ai_chat"),
            {"message": "Quiero una rutina"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "No obtuve una respuesta. Intenta reformular tu consulta.",
        )

    def test_entry_form_keeps_its_current_inactive_exercise(self):
        log = WorkoutLog.objects.create(student=self.student)
        entry = WorkoutLogEntry.objects.create(
            log=log,
            exercise=self.squat,
            sets_reps="3x10",
            load="15k",
        )
        self.squat.deactivate()

        form = WorkoutLogEntryForm(instance=entry)

        self.assertIn(self.squat, form.fields["exercise"].queryset)

    def test_self_routine_versioning_deprecates_the_previous_version(self):
        self.client.force_login(self.student)
        url = reverse("student_routine_build")

        self.client.post(
            url,
            routine_post_data(
                [{"exercise": self.squat.pk, "sets": 3, "load": "10 kg"}],
                notes="Versión 1",
            ),
        )
        first = Routine.objects.get(
            student=self.student,
            kind=Routine.Kind.SELF,
            is_current=True,
        )

        self.client.post(
            url,
            routine_post_data(
                [{"exercise": self.row.pk, "sets": 4, "load": "20 kg"}],
                notes="Versión 2",
            ),
        )

        first.refresh_from_db()
        current = Routine.objects.get(
            student=self.student,
            kind=Routine.Kind.SELF,
            is_current=True,
        )
        self.assertFalse(first.is_current)
        self.assertEqual(current.replaces, first)
        self.assertEqual(current.notes, "Versión 2")
        self.assertEqual(current.items.get().exercise, self.row)


class SchedulingGapTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_admin()
        cls.student = make_student()

    def setUp(self):
        self.client.force_login(self.admin)

    def test_create_form_get_renders(self):
        response = self.client.get(reverse("scheduling:time_block_create"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "scheduling/time_block_form.html")
        self.assertIn("form", response.context)

    def test_update_form_get_renders(self):
        block = make_block(self.admin)

        response = self.client.get(
            reverse("scheduling:time_block_update", args=[block.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "scheduling/time_block_form.html")
        self.assertEqual(response.context["time_block"], block)

    def test_string_representations(self):
        block = TimeBlock.objects.create(
            date=timezone.localdate(),
            start_time=time(9, 0),
            end_time=time(10, 30),
            created_by=self.admin,
        )
        reservation = Reservation.objects.create(
            student=self.student,
            block=block,
        )

        self.assertEqual(
            str(block),
            f"{block.date} 09:00-10:30",
        )
        self.assertEqual(
            str(reservation),
            f"{self.student} - {block}",
        )
