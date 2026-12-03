"""Integration tests: transactions, HTMX partials and the DeepSeek boundary.

No test in this module reaches ``api.deepseek.com``: the OpenAI client is always
replaced with ``unittest.mock.patch`` and the API key is controlled with
``override_settings``.
"""

from unittest.mock import patch

from django.db import IntegrityError, connection
from django.test import TestCase, override_settings
from django.urls import reverse
from openai import OpenAIError

from accounts.models import StudentActivityLog
from routines.models import Routine
from routines.services import create_routine_version
from scheduling.models import Reservation
from scheduling.services import book_block, cancel_reservation

from .helpers import (
    completion,
    make_admin,
    make_block,
    make_exercise,
    make_student,
)


class TransactionIntegrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_admin()
        cls.student = make_student()
        cls.squat = make_exercise("Sentadilla")

    def test_booking_rolls_back_when_activity_logging_fails(self):
        block = make_block(self.admin, capacity=2)

        with patch(
            "scheduling.services.log_activity",
            side_effect=RuntimeError("logging failed"),
        ):
            with self.assertRaises(RuntimeError):
                book_block(student=self.student, block=block)

        self.assertFalse(Reservation.objects.filter(block=block).exists())

    def test_cancel_rolls_back_when_activity_logging_fails(self):
        block = make_block(self.admin, capacity=2)
        reservation = book_block(student=self.student, block=block)

        with patch(
            "scheduling.services.log_activity",
            side_effect=RuntimeError("logging failed"),
        ):
            with self.assertRaises(RuntimeError):
                cancel_reservation(student=self.student, block=block)

        reservation.refresh_from_db()
        self.assertIsNone(reservation.cancelled_at)

    def test_routine_version_rolls_back_on_item_failure(self):
        previous = Routine.objects.create(
            student=self.student,
            created_by=self.admin,
            kind=Routine.Kind.ASSIGNED,
            is_current=True,
        )

        with self.assertRaises(IntegrityError):
            create_routine_version(
                student=self.student,
                created_by=self.admin,
                previous=previous,
                notes="Versión inválida",
                items=[{"exercise": self.squat, "sets": None, "load": "10 kg"}],
            )

        previous.refresh_from_db()
        self.assertTrue(previous.is_current)
        self.assertEqual(
            Routine.objects.filter(student=self.student).count(),
            1,
        )


class HTMXIntegrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_admin()
        cls.student = make_student()
        cls.squat = make_exercise("Sentadilla")
        cls.inactive = make_exercise("Press banca", active=False)

    def test_booking_and_cancelling_swap_only_the_card(self):
        block = make_block(self.admin, capacity=2)
        self.client.force_login(self.student)

        booking = self.client.post(
            reverse("student_book_block", args=[block.pk]),
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(booking.status_code, 200)
        self.assertTemplateUsed(booking, "student/_time_block_card.html")
        self.assertContains(booking, f'id="time-block-{block.pk}"')
        self.assertContains(booking, "1 de 2 cupos disponibles")
        self.assertContains(booking, "Cancelar reserva")
        self.assertNotContains(booking, "<html")
        self.assertTrue(
            Reservation.objects.filter(
                student=self.student,
                block=block,
                cancelled_at__isnull=True,
            ).exists()
        )

        cancellation = self.client.post(
            reverse("student_cancel_reservation", args=[block.pk]),
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(cancellation.status_code, 200)
        self.assertTemplateUsed(cancellation, "student/_time_block_card.html")
        self.assertContains(cancellation, "2 de 2 cupos disponibles")
        self.assertContains(cancellation, "Reservar")
        self.assertNotContains(cancellation, "<html")
        self.assertFalse(
            Reservation.objects.filter(
                student=self.student,
                block=block,
                cancelled_at__isnull=True,
            ).exists()
        )

        actions = list(
            StudentActivityLog.objects.filter(student=self.student).values_list(
                "action_type", flat=True
            )
        )
        self.assertCountEqual(
            actions,
            [
                StudentActivityLog.ActionType.BOOKING_CREATED,
                StudentActivityLog.ActionType.BOOKING_CANCELED,
            ],
        )

    def test_catalog_search_returns_only_the_list_partial(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("catalog:exercise_list"),
            {"q": "senta"},
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "catalog/_exercise_list.html")
        self.assertTemplateNotUsed(response, "base.html")
        self.assertContains(response, "Sentadilla")
        self.assertNotContains(response, "Press banca")

    @patch("routines.views.get_ai_routine_advice")
    def test_ai_chat_returns_a_markdown_fragment_over_htmx(self, mock_advice):
        mock_advice.return_value = "**Fuerza**\n\n- Sentadilla"
        self.client.force_login(self.student)

        response = self.client.post(
            reverse("student_ai_chat"),
            {"message": "Quiero ganar fuerza"},
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "routines/partials/chat_bubble.html")
        self.assertContains(response, "<strong>Fuerza</strong>")
        self.assertContains(response, "<li>Sentadilla</li>")
        self.assertNotContains(response, "<html")
        mock_advice.assert_called_once()


class DeepSeekIntegrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_admin()
        cls.student = make_student()
        cls.squat = make_exercise("Sentadilla")
        cls.row = make_exercise("Remo con barra")
        cls.inactive = make_exercise("Press banca", active=False)

    @override_settings(DEEPSEEK_API_KEY="qa-fake-key")
    @patch("routines.services.OpenAI")
    def test_view_service_and_client_render_markdown_without_network(self, mock_openai):
        mock_openai.return_value.chat.completions.create.return_value = completion(
            "**Fuerza**\n\n- Sentadilla\n- Remo con barra"
        )
        self.client.force_login(self.student)

        response = self.client.post(
            reverse("student_ai_chat"),
            {"message": "Quiero ganar fuerza"},
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "<strong>Fuerza</strong>")
        self.assertContains(response, "<li>Sentadilla</li>")
        self.assertContains(response, "<li>Remo con barra</li>")

        mock_openai.assert_called_once_with(
            api_key="qa-fake-key",
            base_url="https://api.deepseek.com",
        )
        create = mock_openai.return_value.chat.completions.create
        create.assert_called_once()
        kwargs = create.call_args.kwargs
        self.assertEqual(kwargs["model"], "deepseek-chat")

        system_prompt = kwargs["messages"][0]["content"]
        self.assertIn("objetivo: Ganar fuerza", system_prompt)
        self.assertIn("lesiones: Molestia de rodilla", system_prompt)
        self.assertIn("Sentadilla", system_prompt)
        self.assertIn("Remo con barra", system_prompt)
        self.assertNotIn("Press banca", system_prompt)

    @override_settings(DEEPSEEK_API_KEY="")
    @patch("routines.services.OpenAI")
    def test_missing_key_never_instantiates_the_client(self, mock_openai):
        self.client.force_login(self.student)

        response = self.client.post(
            reverse("student_ai_chat"),
            {"message": "Quiero una rutina"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "El asistente no está configurado. Avisa a tu profesor.",
        )
        mock_openai.assert_not_called()

    @override_settings(DEEPSEEK_API_KEY="qa-fake-key")
    @patch("routines.services.OpenAI")
    def test_api_error_is_handled_without_a_server_error(self, mock_openai):
        mock_openai.return_value.chat.completions.create.side_effect = OpenAIError(
            "simulated outage"
        )
        self.client.force_login(self.student)

        response = self.client.post(
            reverse("student_ai_chat"),
            {"message": "Quiero una rutina"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "No pudimos obtener una respuesta del asistente. Intenta nuevamente.",
        )

    def test_sqlite_select_for_update_semantics_are_explicit(self):
        """CA-52: SQLite ignores row locks; the concurrency test is skipped.

        On PostgreSQL this assertion flips and the dedicated
        ``BookingConcurrencyTests`` (TransactionTestCase + threads) runs.
        """
        if connection.vendor == "sqlite":
            self.assertFalse(connection.features.has_select_for_update)
        else:
            self.assertTrue(connection.features.has_select_for_update)
