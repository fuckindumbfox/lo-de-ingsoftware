from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db.models import ProtectedError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from openai import OpenAIError

from accounts.models import StudentActivityLog, StudentProfile, User
from catalog.models import Exercise

from .forms import WorkoutLogEntryForm, WorkoutLogEntryFormSet, WorkoutLogForm
from .models import Routine, RoutineItem, WorkoutLog, WorkoutLogEntry
from .services import (
    AIServiceError,
    get_ai_routine_advice,
    group_workout_logs_by_week,
    render_ai_markdown,
)


def routine_post_data(items, *, notes="", total_forms=4, initial_forms=0):
    data = {
        "notes": notes,
        "items-TOTAL_FORMS": str(total_forms),
        "items-INITIAL_FORMS": str(initial_forms),
        "items-MIN_NUM_FORMS": "0",
        "items-MAX_NUM_FORMS": "1000",
    }
    for index, item in enumerate(items):
        data[f"items-{index}-exercise"] = str(item["exercise"])
        data[f"items-{index}-sets"] = str(item["sets"])
        data[f"items-{index}-load"] = item["load"]
    return data


class RoutineFormTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username="admin-profesor",
            password="test-pass-123",
            role=User.Role.ADMIN,
        )
        cls.student = User.objects.create_user(
            username="student-ana",
            password="test-pass-123",
        )
        cls.active_exercise = Exercise.objects.create(name="Sentadilla")
        cls.inactive_exercise = Exercise.objects.create(
            name="Press banca",
            is_active=False,
        )

    def setUp(self):
        self.client.force_login(self.admin)
        self.url = reverse(
            "panel_student_routine",
            args=[self.student.pk],
        )

    def test_only_active_exercises_are_offered(self):
        response = self.client.get(self.url)

        self.assertContains(response, "Sentadilla")
        self.assertNotContains(response, "Press banca")

    def test_create_routine(self):
        response = self.client.post(
            self.url,
            routine_post_data(
                [
                    {
                        "exercise": self.active_exercise.pk,
                        "sets": 4,
                        "load": "20 kg",
                    }
                ],
                notes="Fuerza base",
            ),
        )

        self.assertRedirects(response, self.url)
        routine = Routine.objects.get(
            student=self.student,
            is_current=True,
        )
        self.assertEqual(routine.kind, Routine.Kind.ASSIGNED)
        self.assertEqual(routine.created_by, self.admin)
        self.assertEqual(routine.notes, "Fuerza base")
        self.assertIsNone(routine.replaces)

        item = routine.items.get()
        self.assertEqual(item.exercise, self.active_exercise)
        self.assertEqual(item.sets, 4)
        self.assertEqual(item.load, "20 kg")
        self.assertEqual(item.order, 1)

    def test_sets_and_load_are_required(self):
        response = self.client.post(
            self.url,
            routine_post_data(
                [
                    {
                        "exercise": self.active_exercise.pk,
                        "sets": "",
                        "load": "",
                    }
                ]
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Las series son obligatorias.")
        self.assertContains(response, "La carga es obligatoria.")
        self.assertFalse(Routine.objects.filter(student=self.student).exists())

    def test_inactive_exercise_is_rejected(self):
        response = self.client.post(
            self.url,
            routine_post_data(
                [
                    {
                        "exercise": self.inactive_exercise.pk,
                        "sets": 3,
                        "load": "10 kg",
                    }
                ]
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Selecciona un ejercicio activo.")
        self.assertFalse(Routine.objects.filter(student=self.student).exists())

    def test_at_least_one_exercise_is_required(self):
        response = self.client.post(
            self.url,
            routine_post_data([]),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Agrega al menos un ejercicio a la rutina.")
        self.assertFalse(Routine.objects.filter(student=self.student).exists())


class RoutineVersioningTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username="admin-profesor",
            password="test-pass-123",
            role=User.Role.ADMIN,
        )
        cls.student = User.objects.create_user(
            username="student-ana",
            password="test-pass-123",
        )
        cls.squat = Exercise.objects.create(name="Sentadilla")
        cls.row = Exercise.objects.create(name="Remo")
        cls.routine = Routine.objects.create(
            student=cls.student,
            created_by=cls.admin,
            kind=Routine.Kind.ASSIGNED,
            notes="Rutina original",
            is_current=True,
        )
        cls.old_item = RoutineItem.objects.create(
            routine=cls.routine,
            exercise=cls.squat,
            sets=3,
            load="10 kg",
            order=1,
        )

    def setUp(self):
        self.client.force_login(self.admin)
        self.url = reverse(
            "panel_student_routine",
            args=[self.student.pk],
        )

    def test_edit_creates_a_new_version_and_deprecates_the_old_one(self):
        data = routine_post_data(
            [{"exercise": self.row.pk, "sets": 5, "load": "30 kg"}],
            notes="Rutina actualizada",
            total_forms=4,
            initial_forms=1,
        )
        data["items-0-id"] = str(self.old_item.pk)

        response = self.client.post(self.url, data)

        self.assertRedirects(response, self.url)

        event = StudentActivityLog.objects.get(
            student=self.student,
            action_type=StudentActivityLog.ActionType.ROUTINE_ASSIGNED,
        )
        self.assertEqual(event.actor, self.admin)
        self.assertIn("Rutina asignada", event.description)
        self.routine.refresh_from_db()
        self.assertFalse(self.routine.is_current)

        new_routine = Routine.objects.get(
            student=self.student,
            is_current=True,
        )
        self.assertNotEqual(new_routine.pk, self.routine.pk)
        self.assertEqual(new_routine.replaces, self.routine)
        self.assertEqual(new_routine.created_by, self.admin)
        self.assertEqual(new_routine.notes, "Rutina actualizada")

        new_item = new_routine.items.get()
        self.assertEqual(new_item.exercise, self.row)
        self.assertEqual(new_item.sets, 5)
        self.assertEqual(new_item.load, "30 kg")
        self.assertEqual(new_item.order, 1)

        self.old_item.refresh_from_db()
        self.assertEqual(self.old_item.sets, 3)
        self.assertEqual(self.old_item.load, "10 kg")
        self.assertEqual(self.routine.items.count(), 1)
        self.assertEqual(
            Routine.objects.filter(
                student=self.student,
                is_current=True,
            ).count(),
            1,
        )

    def test_removing_every_exercise_is_rejected(self):
        data = routine_post_data(
            [],
            notes="Rutina vacía",
            total_forms=4,
            initial_forms=1,
        )
        data["items-0-id"] = str(self.old_item.pk)
        data["items-0-exercise"] = str(self.squat.pk)
        data["items-0-sets"] = "3"
        data["items-0-load"] = "10 kg"
        data["items-0-DELETE"] = "on"

        response = self.client.post(self.url, data)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Agrega al menos un ejercicio a la rutina.")
        self.routine.refresh_from_db()
        self.assertTrue(self.routine.is_current)
        self.assertEqual(
            Routine.objects.filter(student=self.student).count(),
            1,
        )


class StudentRoutineViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username="admin-profesor",
            password="test-pass-123",
            role=User.Role.ADMIN,
        )
        cls.student = User.objects.create_user(
            username="student-ana",
            password="test-pass-123",
            first_name="Ana",
        )
        cls.other_student = User.objects.create_user(
            username="student-bruno",
            password="test-pass-123",
            first_name="Bruno",
        )
        cls.squat = Exercise.objects.create(
            name="Sentadilla",
            description="Trabajo de piernas",
        )
        cls.other_exercise = Exercise.objects.create(
            name="Remo búlgaro",
            description="Trabajo de espalda",
        )
        cls.inactive_exercise = Exercise.objects.create(
            name="Press banca",
            is_active=False,
        )

        cls.routine = Routine.objects.create(
            student=cls.student,
            created_by=cls.admin,
            kind=Routine.Kind.ASSIGNED,
            is_current=True,
        )
        RoutineItem.objects.create(
            routine=cls.routine,
            exercise=cls.squat,
            sets=4,
            load="20 kg",
            order=1,
        )

        other_routine = Routine.objects.create(
            student=cls.other_student,
            created_by=cls.admin,
            kind=Routine.Kind.ASSIGNED,
            is_current=True,
        )
        RoutineItem.objects.create(
            routine=other_routine,
            exercise=cls.other_exercise,
            sets=3,
            load="15 kg",
            order=1,
        )

    def setUp(self):
        self.client.force_login(self.student)

    def test_mi_rutina_shows_current_assigned_routine_in_cards(self):
        response = self.client.get(reverse("student_routine"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "student/routine.html")
        self.assertContains(response, "Sentadilla")
        self.assertContains(response, "Trabajo de piernas")
        self.assertContains(response, "4 series")
        self.assertContains(response, "20 kg")

    def test_mi_rutina_does_not_show_another_students_data(self):
        response = self.client.get(reverse("student_routine"))

        self.assertNotContains(response, "Remo búlgaro")
        self.assertNotContains(response, "15 kg")

    def test_build_form_only_offers_active_exercises(self):
        response = self.client.get(reverse("student_routine_build"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "student/routine_build.html")
        self.assertContains(response, "Sentadilla")
        self.assertNotContains(response, "Press banca")

    def test_create_self_assigned_routine(self):
        response = self.client.post(
            reverse("student_routine_build"),
            routine_post_data(
                [
                    {
                        "exercise": self.squat.pk,
                        "sets": 5,
                        "load": "25 kg",
                    }
                ],
                notes="Mi rutina propia",
            ),
        )

        self.assertRedirects(response, reverse("student_routine_build"))
        routine = Routine.objects.get(
            student=self.student,
            kind=Routine.Kind.SELF,
            is_current=True,
        )
        self.assertEqual(routine.created_by, self.student)
        self.assertEqual(routine.notes, "Mi rutina propia")
        self.assertIsNone(routine.replaces)

        item = routine.items.get()
        self.assertEqual(item.exercise, self.squat)
        self.assertEqual(item.sets, 5)
        self.assertEqual(item.load, "25 kg")

        event = StudentActivityLog.objects.get(
            student=self.student,
            action_type=StudentActivityLog.ActionType.ROUTINE_SELF_CREATED,
        )
        self.assertEqual(event.actor, self.student)
        self.assertIn("rutina propia", event.description)

    def test_student_gets_403_for_another_students_routines(self):
        response = self.client.get(
            reverse(
                "panel_student_history",
                args=[self.other_student.pk],
            )
        )
        self.assertEqual(response.status_code, 403)

        response = self.client.get(
            reverse(
                "panel_student_routine",
                args=[self.other_student.pk],
            )
        )
        self.assertEqual(response.status_code, 403)


class AdminStudentHistoryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username="admin-profesor",
            password="test-pass-123",
            role=User.Role.ADMIN,
        )
        cls.student = User.objects.create_user(
            username="student-ana",
            password="test-pass-123",
            first_name="Ana",
        )
        cls.assigned_exercise = Exercise.objects.create(name="Sentadilla")
        cls.current_exercise = Exercise.objects.create(name="Remo")
        cls.previous_exercise = Exercise.objects.create(name="Plancha")

        assigned = Routine.objects.create(
            student=cls.student,
            created_by=cls.admin,
            kind=Routine.Kind.ASSIGNED,
            is_current=True,
        )
        RoutineItem.objects.create(
            routine=assigned,
            exercise=cls.assigned_exercise,
            sets=4,
            load="20 kg",
            order=1,
        )

        previous = Routine.objects.create(
            student=cls.student,
            created_by=cls.student,
            kind=Routine.Kind.SELF,
            is_current=False,
        )
        RoutineItem.objects.create(
            routine=previous,
            exercise=cls.previous_exercise,
            sets=3,
            load="12 kg",
            order=1,
        )

        current = Routine.objects.create(
            student=cls.student,
            created_by=cls.student,
            kind=Routine.Kind.SELF,
            is_current=True,
            replaces=previous,
        )
        RoutineItem.objects.create(
            routine=current,
            exercise=cls.current_exercise,
            sets=5,
            load="30 kg",
            order=1,
        )

    def setUp(self):
        self.client.force_login(self.admin)

    def test_history_tab_lists_self_assigned_routine_versions(self):
        response = self.client.get(
            reverse(
                "panel_student_history",
                args=[self.student.pk],
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "accounts/student_history.html")
        self.assertContains(response, "Historial")
        self.assertContains(response, "Remo")
        self.assertContains(response, "Plancha")
        self.assertContains(response, "Vigente")
        self.assertContains(response, "Histórica")
        self.assertNotContains(response, "Sentadilla")


class AIChatViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username="admin-profesor",
            password="test-pass-123",
            role=User.Role.ADMIN,
        )
        cls.student = User.objects.create_user(
            username="student-ai",
            password="test-pass-123",
        )
        cls.profile = StudentProfile.objects.create(
            user=cls.student,
            goal="Ganar fuerza",
            weight_kg="70.00",
            height_cm=175,
            injuries="Molestia de rodilla",
        )
        Exercise.objects.create(name="Sentadilla")
        Exercise.objects.create(name="Press banca", is_active=False)

    def setUp(self):
        self.client.force_login(self.student)

    @patch("routines.views.get_ai_routine_advice")
    def test_ai_chat_view_returns_advice_fragment(self, mock_advice):
        mock_advice.return_value = "Te recomiendo sentadilla."

        response = self.client.post(
            reverse("student_ai_chat"),
            {"message": "Quiero ganar fuerza"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response,
            "routines/partials/chat_bubble.html",
        )
        self.assertContains(response, "Te recomiendo sentadilla.")
        self.assertContains(response, "Quiero ganar fuerza")
        self.assertNotContains(response, "<html")

        mock_advice.assert_called_once()
        profile, message = mock_advice.call_args.args
        self.assertEqual(profile, self.profile)
        self.assertEqual(message, "Quiero ganar fuerza")

    def test_routine_build_page_contains_the_ai_chat_controls(self):
        response = self.client.get(reverse("student_routine_build"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            reverse("student_routine_build"),
            "/mi/armar-rutina/",
        )
        self.assertContains(response, 'id="chat-history"')
        self.assertContains(response, 'id="ai-chat-message"')
        self.assertContains(response, 'hx-target="#chat-history"')
        self.assertContains(response, 'hx-swap="beforeend"')
        self.assertContains(
            response,
            f'hx-post="{reverse("student_ai_chat")}"',
        )
        self.assertContains(response, "Pedir recomendación")
        self.assertContains(response, "js/ai-chat.js")
        self.assertContains(response, "ai-chat-fab")
        self.assertContains(response, 'data-bs-toggle="offcanvas"')
        self.assertContains(response, 'data-bs-target="#ai-chat-offcanvas"')
        self.assertContains(
            response, 'class="offcanvas offcanvas-end ai-chat-offcanvas"'
        )
        self.assertContains(response, 'data-bs-dismiss="offcanvas"')
        self.assertContains(response, "js/bootstrap.bundle.min.js")

    @patch("routines.views.get_ai_routine_advice")
    def test_ai_markdown_is_rendered_as_html(self, mock_advice):
        mock_advice.return_value = "**Fuerza**\n\n- Sentadilla\n- Remo con barra"

        response = self.client.post(
            reverse("student_ai_chat"),
            {"message": "Quiero ganar fuerza"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "<strong>Fuerza</strong>")
        self.assertContains(response, "<li>Sentadilla</li>")
        self.assertNotContains(response, "**Fuerza**")

    @patch("routines.views.get_ai_routine_advice")
    def test_empty_message_does_not_call_the_ai(self, mock_advice):
        response = self.client.post(
            reverse("student_ai_chat"),
            {"message": "   "},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Escribe una consulta para el asistente.")
        mock_advice.assert_not_called()

    @patch("routines.views.get_ai_routine_advice")
    def test_ai_error_is_shown_in_the_fragment(self, mock_advice):
        mock_advice.side_effect = AIServiceError("request_failed")

        response = self.client.post(
            reverse("student_ai_chat"),
            {"message": "Quiero una rutina"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "No pudimos obtener una respuesta del asistente.",
        )

    def test_admin_cannot_use_the_ai_chat(self):
        self.client.force_login(self.admin)

        response = self.client.post(
            reverse("student_ai_chat"),
            {"message": "Quiero una rutina"},
        )

        self.assertEqual(response.status_code, 403)


class AIMarkdownSanitizationTests(TestCase):
    def test_markdown_formatting_is_preserved(self):
        rendered = render_ai_markdown("**Fuerza**\n\n- Sentadilla\n- Remo")

        self.assertIn("<strong>Fuerza</strong>", rendered)
        self.assertIn("<li>Sentadilla</li>", rendered)

    def test_raw_html_is_escaped_instead_of_rendered(self):
        rendered = render_ai_markdown("<script>alert(1)</script>")

        self.assertNotIn("<script>", rendered)
        self.assertIn("&lt;script&gt;", rendered)

    def test_image_payload_is_escaped_instead_of_rendered(self):
        rendered = render_ai_markdown("<img src=x onerror=alert(1)>")

        self.assertNotIn("<img", rendered)
        self.assertIn("&lt;img", rendered)

    def test_javascript_links_are_neutralized(self):
        rendered = render_ai_markdown("[haz clic](javascript:alert(1))")

        self.assertNotIn("javascript:", rendered)
        self.assertIn('href="#"', rendered)

    def test_obfuscated_and_dangerous_url_schemes_are_neutralized(self):
        payloads = (
            "[x](JaVaScRiPt:alert(1))",
            "[x](data:text/html;base64,PHNjcmlwdD4=)",
            "[x](//evil.example/ruta)",
        )

        for payload in payloads:
            with self.subTest(payload=payload):
                rendered = render_ai_markdown(payload)

                self.assertNotIn("javascript", rendered.lower())
                self.assertNotIn("data:", rendered.lower())
                self.assertNotIn('href="//', rendered.lower())
                self.assertIn('href="#"', rendered)

    def test_safe_links_are_kept(self):
        rendered = render_ai_markdown("[sitio](https://ejemplo.cl)")

        self.assertIn('href="https://ejemplo.cl"', rendered)


class AIServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.student = User.objects.create_user(
            username="student-service-ai",
            password="test-pass-123",
        )
        cls.profile = StudentProfile.objects.create(
            user=cls.student,
            goal="Ganar fuerza",
            weight_kg="70.00",
            height_cm=175,
            injuries="Molestia de rodilla",
        )
        Exercise.objects.create(name="Sentadilla")
        Exercise.objects.create(name="Press banca", is_active=False)

    def _completion(self, content="Entrena con sentadilla."):
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
        )

    @override_settings(DEEPSEEK_API_KEY="test-key")
    @patch("routines.services.OpenAI")
    def test_uses_deepseek_chat_model_and_exact_spanish_system_prompt(
        self, mock_openai
    ):
        mock_openai.return_value.chat.completions.create.return_value = (
            self._completion()
        )

        advice = get_ai_routine_advice(self.profile, "Quiero ganar fuerza")

        self.assertEqual(advice, "Entrena con sentadilla.")
        mock_openai.assert_called_once_with(
            api_key="test-key",
            base_url="https://api.deepseek.com",
        )

        create = mock_openai.return_value.chat.completions.create
        create.assert_called_once()
        kwargs = create.call_args.kwargs
        self.assertEqual(kwargs["model"], "deepseek-chat")
        self.assertEqual(
            kwargs["messages"][0],
            {
                "role": "system",
                "content": (
                    "Eres un entrenador personal chileno. "
                    "Perfil del alumno: objetivo: Ganar fuerza, "
                    "peso: 70.00 kg, altura: 175 cm, "
                    "lesiones: Molestia de rodilla. "
                    "REGLA ESTRICTA: Solo puedes recomendar ejercicios de "
                    "esta lista: Sentadilla. "
                    "Responde breve, motivador y en español de Chile."
                ),
            },
        )
        self.assertEqual(
            kwargs["messages"][1],
            {"role": "user", "content": "Quiero ganar fuerza"},
        )
        self.assertNotIn("Press banca", kwargs["messages"][0]["content"])

    @override_settings(DEEPSEEK_API_KEY="")
    def test_missing_api_key_raises_service_error(self):
        with self.assertRaises(AIServiceError) as ctx:
            get_ai_routine_advice(self.profile, "Hola")

        self.assertEqual(ctx.exception.code, "missing_api_key")

    @override_settings(DEEPSEEK_API_KEY="test-key")
    @patch("routines.services.OpenAI")
    def test_openai_failure_raises_request_failed(self, mock_openai):
        mock_openai.return_value.chat.completions.create.side_effect = OpenAIError(
            "boom"
        )

        with self.assertRaises(AIServiceError) as ctx:
            get_ai_routine_advice(self.profile, "Hola")

        self.assertEqual(ctx.exception.code, "request_failed")


def workout_log_post_data(entries, *, log_date=None, weight="77.00", notes=""):
    data = {
        "date": (log_date or timezone.localdate()).isoformat(),
        "recorded_weight_kg": weight,
        "notes": notes,
        "entries-TOTAL_FORMS": str(len(entries)),
        "entries-INITIAL_FORMS": "0",
        "entries-MIN_NUM_FORMS": "0",
        "entries-MAX_NUM_FORMS": "1000",
    }
    for index, entry in enumerate(entries):
        data[f"entries-{index}-exercise"] = str(entry.get("exercise", ""))
        data[f"entries-{index}-custom_exercise_name"] = entry.get("custom", "")
        data[f"entries-{index}-sets_reps"] = entry.get("sets_reps", "3x10")
        data[f"entries-{index}-load"] = entry.get("load", "15k")
    return data


class WorkoutLogModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.student = User.objects.create_user(
            username="student-bitacora",
            password="test-pass-123",
        )
        cls.exercise = Exercise.objects.create(name="Sentadilla")

    def test_defaults_match_the_paper_logbook(self):
        log = WorkoutLog.objects.create(student=self.student)

        self.assertEqual(log.date, timezone.localdate())
        self.assertIsNone(log.recorded_weight_kg)
        self.assertEqual(log.notes, "")

    def test_weight_is_optional_and_stored_as_decimal(self):
        log = WorkoutLog.objects.create(
            student=self.student,
            recorded_weight_kg="77.00",
        )

        log.refresh_from_db()
        self.assertEqual(log.recorded_weight_kg, Decimal("77.00"))

    def test_entries_are_deleted_with_the_log(self):
        log = WorkoutLog.objects.create(student=self.student)
        WorkoutLogEntry.objects.create(
            log=log,
            exercise=self.exercise,
            sets_reps="3x10",
            load="15k",
        )

        log.delete()

        self.assertEqual(WorkoutLogEntry.objects.count(), 0)

    def test_logs_are_listed_newest_first(self):
        older = WorkoutLog.objects.create(
            student=self.student,
            date=timezone.localdate() - timedelta(days=3),
        )
        newer = WorkoutLog.objects.create(student=self.student)

        self.assertEqual(
            list(WorkoutLog.objects.filter(student=self.student)),
            [newer, older],
        )


class WorkoutLogEntryModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.student = User.objects.create_user(
            username="student-entradas",
            password="test-pass-123",
        )
        cls.exercise = Exercise.objects.create(name="Peso muerto")
        cls.log = WorkoutLog.objects.create(student=cls.student)

    def test_exercise_is_optional_when_a_custom_name_is_given(self):
        entry = WorkoutLogEntry(
            log=self.log,
            custom_exercise_name="Remo con banda",
            sets_reps="3x12",
            load="Banda verde",
        )

        entry.full_clean()
        entry.save()

        self.assertEqual(entry.display_name(), "Remo con banda")

    def test_requires_an_exercise_or_a_custom_name(self):
        entry = WorkoutLogEntry(
            log=self.log,
            sets_reps="3x10",
            load="15k",
        )

        with self.assertRaises(ValidationError) as ctx:
            entry.full_clean()

        self.assertIn("custom_exercise_name", ctx.exception.message_dict)

    def test_catalog_exercise_is_protected_from_deletion(self):
        WorkoutLogEntry.objects.create(
            log=self.log,
            exercise=self.exercise,
            sets_reps="4x8",
            load="40k",
        )

        with self.assertRaises(ProtectedError):
            self.exercise.delete()

    def test_display_name_prefers_the_catalog_exercise(self):
        entry = WorkoutLogEntry.objects.create(
            log=self.log,
            exercise=self.exercise,
            sets_reps="4x8",
            load="40k",
        )

        self.assertEqual(entry.display_name(), "Peso muerto")


class WorkoutLogFormTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.student = User.objects.create_user(
            username="student-formulario",
            password="test-pass-123",
        )
        cls.active_exercise = Exercise.objects.create(name="Sentadilla")
        cls.inactive_exercise = Exercise.objects.create(
            name="Press banca",
            is_active=False,
        )
        cls.log = WorkoutLog(student=cls.student)

    def test_log_form_defaults_to_today_and_weight_is_optional(self):
        form = WorkoutLogForm(instance=self.log)

        self.assertEqual(form.initial["date"], timezone.localdate())
        self.assertFalse(form.fields["recorded_weight_kg"].required)

        bound_form = WorkoutLogForm(
            data={
                "date": timezone.localdate().isoformat(),
                "recorded_weight_kg": "",
                "notes": "",
            },
            instance=self.log,
        )

        self.assertTrue(bound_form.is_valid(), bound_form.errors)

    def test_log_form_rejects_a_non_numeric_weight(self):
        form = WorkoutLogForm(
            data={
                "date": timezone.localdate().isoformat(),
                "recorded_weight_kg": "peso alto",
                "notes": "",
            },
            instance=self.log,
        )

        self.assertFalse(form.is_valid())
        self.assertIn("recorded_weight_kg", form.errors)

    def test_entry_form_accepts_a_custom_exercise(self):
        form = WorkoutLogEntryForm(
            data={
                "exercise": "",
                "custom_exercise_name": "Remo con banda",
                "sets_reps": "3x12",
                "load": "Banda verde",
            }
        )

        self.assertTrue(form.is_valid(), form.errors)

    def test_entry_form_rejects_a_row_without_any_exercise(self):
        form = WorkoutLogEntryForm(
            data={
                "exercise": "",
                "custom_exercise_name": "",
                "sets_reps": "3x10",
                "load": "15k",
            }
        )

        self.assertFalse(form.is_valid())
        self.assertIn("custom_exercise_name", form.errors)

    def test_inactive_exercises_are_not_offered(self):
        form = WorkoutLogEntryForm()

        self.assertIn(self.active_exercise, form.fields["exercise"].queryset)
        self.assertNotIn(self.inactive_exercise, form.fields["exercise"].queryset)

    def test_formset_requires_at_least_one_entry(self):
        formset = WorkoutLogEntryFormSet(
            data={
                "entries-TOTAL_FORMS": "1",
                "entries-INITIAL_FORMS": "0",
                "entries-MIN_NUM_FORMS": "0",
                "entries-MAX_NUM_FORMS": "1000",
                "entries-0-exercise": "",
                "entries-0-custom_exercise_name": "",
                "entries-0-sets_reps": "",
                "entries-0-load": "",
            },
            instance=self.log,
        )

        self.assertFalse(formset.is_valid())
        self.assertIn(
            "Registra al menos un ejercicio en la sesión.",
            formset.non_form_errors(),
        )


class WorkoutLogViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username="admin-bitacora",
            password="test-pass-123",
            role=User.Role.ADMIN,
        )
        cls.student = User.objects.create_user(
            username="student-vista",
            password="test-pass-123",
            first_name="Ana",
        )
        cls.other_student = User.objects.create_user(
            username="student-otro",
            password="test-pass-123",
        )
        cls.exercise = Exercise.objects.create(name="Sentadilla")
        cls.second_exercise = Exercise.objects.create(name="Remo con barra")

    def setUp(self):
        self.client.force_login(self.admin)
        self.url = reverse("panel_student_logbook_new", args=[self.student.pk])

    def _create_current_routine(self):
        routine = Routine.objects.create(
            student=self.student,
            created_by=self.admin,
            kind=Routine.Kind.ASSIGNED,
            is_current=True,
        )
        RoutineItem.objects.create(
            routine=routine,
            exercise=self.exercise,
            sets=4,
            load="20 kg",
            order=1,
        )
        RoutineItem.objects.create(
            routine=routine,
            exercise=self.second_exercise,
            sets=3,
            load="30 kg",
            order=2,
        )
        return routine

    def test_url_is_the_expected_admin_route(self):
        self.assertEqual(self.url, f"/panel/alumnos/{self.student.pk}/bitacora/nueva/")

    def test_admin_sees_the_empty_logbook_form(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "routines/workout_log_form.html")
        self.assertContains(response, "Nueva sesión")
        self.assertContains(response, "Guardar sesión")
        self.assertContains(response, "Agregar ejercicio")
        self.assertContains(response, 'id="workout-log-form"')
        self.assertContains(response, 'id="workout-log-rows"')
        self.assertContains(
            response,
            f'value="{timezone.localdate().isoformat()}"',
        )
        self.assertContains(response, "Sin rutina vigente para precargar.")
        self.assertContains(response, "js/workout-log.js")

    def test_prefill_button_appears_with_a_current_routine(self):
        self._create_current_routine()

        response = self.client.get(self.url)

        self.assertContains(response, "Cargar desde rutina actual")

    def test_prefill_copies_the_current_routine(self):
        self._create_current_routine()

        response = self.client.get(f"{self.url}?desde=rutina")

        formset = response.context["formset"]
        self.assertEqual(formset.extra, 0)
        self.assertEqual(
            formset.initial_extra,
            [
                {
                    "exercise": self.exercise,
                    "sets_reps": "4x",
                    "load": "20 kg",
                },
                {
                    "exercise": self.second_exercise,
                    "sets_reps": "3x",
                    "load": "30 kg",
                },
            ],
        )

    def test_admin_creates_a_session_with_catalog_and_custom_entries(self):
        response = self.client.post(
            self.url,
            workout_log_post_data(
                [
                    {
                        "exercise": self.exercise.pk,
                        "sets_reps": "3x10",
                        "load": "15k",
                    },
                    {
                        "custom": "Remo con banda",
                        "sets_reps": "3x12",
                        "load": "Banda verde",
                    },
                ],
                notes="Buena sesión",
            ),
        )

        self.assertRedirects(response, self.url)
        log = WorkoutLog.objects.get(student=self.student)
        self.assertEqual(log.recorded_weight_kg, Decimal("77.00"))
        self.assertEqual(log.notes, "Buena sesión")
        self.assertEqual(log.entries.count(), 2)
        self.assertEqual(
            log.entries.first().display_name(),
            "Sentadilla",
        )
        self.assertEqual(
            log.entries.last().display_name(),
            "Remo con banda",
        )

        event = StudentActivityLog.objects.get(
            student=self.student,
            action_type=StudentActivityLog.ActionType.WORKOUT_LOGGED,
        )
        self.assertEqual(event.actor, self.admin)
        self.assertIn(log.date.strftime("%d/%m/%Y"), event.description)

    def test_weight_and_notes_are_optional(self):
        response = self.client.post(
            self.url,
            workout_log_post_data(
                [{"exercise": self.exercise.pk}],
                weight="",
                notes="",
            ),
        )

        self.assertRedirects(response, self.url)
        log = WorkoutLog.objects.get(student=self.student)
        self.assertIsNone(log.recorded_weight_kg)
        self.assertEqual(log.notes, "")

    def test_a_session_without_exercises_is_rejected(self):
        response = self.client.post(
            self.url,
            workout_log_post_data([]),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Registra al menos un ejercicio en la sesión.")
        self.assertFalse(WorkoutLog.objects.exists())

    def test_a_row_without_exercise_is_rejected(self):
        response = self.client.post(
            self.url,
            workout_log_post_data([{"exercise": "", "custom": ""}]),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Indica un ejercicio del catálogo")
        self.assertFalse(WorkoutLog.objects.exists())

    def test_date_is_required(self):
        data = workout_log_post_data([{"exercise": self.exercise.pk}])
        data["date"] = ""

        response = self.client.post(self.url, data)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(WorkoutLog.objects.exists())

    def test_recent_sessions_are_listed_for_that_student_only(self):
        WorkoutLog.objects.create(
            student=self.student,
            date=timezone.localdate(),
            recorded_weight_kg="77.00",
            notes="Sesión de fuerza",
        )
        WorkoutLog.objects.create(
            student=self.other_student,
            date=timezone.localdate(),
            notes="No corresponde",
        )

        response = self.client.get(self.url)

        self.assertContains(response, "Sesión de fuerza")
        self.assertContains(response, "Peso: 77 kg")
        self.assertNotContains(response, "No corresponde")

    def test_students_cannot_open_the_logbook_view(self):
        self.client.force_login(self.student)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

    def test_unknown_student_returns_404(self):
        response = self.client.get(reverse("panel_student_logbook_new", args=[9999]))

        self.assertEqual(response.status_code, 404)


class WorkoutLogWeekGroupingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.student = User.objects.create_user(
            username="student-semanas",
            password="test-pass-123",
        )

    def _log(self, log_date):
        return WorkoutLog.objects.create(student=self.student, date=log_date)

    def test_groups_logs_by_iso_week_newest_first(self):
        older = self._log(date(2026, 11, 24))
        newer = self._log(date(2026, 11, 26))
        previous_week = self._log(date(2026, 11, 18))

        weeks = group_workout_logs_by_week(
            [older, newer, previous_week],
        )

        self.assertEqual(
            [week["start"] for week in weeks],
            [
                date(2026, 11, 23),
                date(2026, 11, 16),
            ],
        )
        self.assertEqual(weeks[0]["label"], "Semana del 23 Nov 2026")
        self.assertEqual(weeks[1]["label"], "Semana del 16 Nov 2026")
        self.assertEqual(weeks[0]["logs"], [newer, older])
        self.assertEqual(weeks[1]["logs"], [previous_week])

    def test_week_end_is_sunday(self):
        weeks = group_workout_logs_by_week([self._log(date(2026, 11, 23))])

        self.assertEqual(weeks[0]["end"], date(2026, 11, 29))

    def test_empty_logs_return_no_groups(self):
        self.assertEqual(group_workout_logs_by_week([]), [])


class StudentHistoryViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username="admin-historial",
            password="test-pass-123",
            role=User.Role.ADMIN,
        )
        cls.student = User.objects.create_user(
            username="student-historial",
            password="test-pass-123",
            first_name="Ana",
            last_name="Rojas",
        )
        cls.other_student = User.objects.create_user(
            username="student-ajeno",
            password="test-pass-123",
        )
        cls.exercise = Exercise.objects.create(name="Ext. de cuádriceps")

    def setUp(self):
        self.client.force_login(self.admin)
        self.url = reverse("panel_student_history", args=[self.student.pk])

    def _create_log(self, log_date, *, student=None, weight="77.00"):
        log = WorkoutLog.objects.create(
            student=student or self.student,
            date=log_date,
            recorded_weight_kg=weight,
            notes="Buena sesión",
        )
        if student is None:
            WorkoutLogEntry.objects.create(
                log=log,
                exercise=self.exercise,
                sets_reps="3x10",
                load="15k",
            )
        return log

    def test_url_is_the_expected_admin_route(self):
        self.assertEqual(
            self.url,
            f"/panel/alumnos/{self.student.pk}/historial/",
        )

    def test_legacy_logbook_url_redirects_to_history(self):
        response = self.client.get(
            reverse("panel_student_logbook", args=[self.student.pk])
        )

        self.assertRedirects(response, self.url)

    def test_shows_notebook_sheets_grouped_by_week(self):
        self._create_log(date(2026, 11, 25))

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "accounts/student_history.html")
        self.assertContains(response, "Bitácora de Entrenamientos")
        self.assertContains(response, "Semana del 23 Nov 2026")
        self.assertContains(response, "Ana Rojas")
        self.assertContains(response, "25 de noviembre de 2026")
        self.assertContains(response, "Peso: 77 kg")
        self.assertContains(response, "Ext. de cuádriceps")
        self.assertContains(response, "3x10 = 15k")
        self.assertContains(response, "Buena sesión")

    def test_shows_the_activity_timeline(self):
        StudentActivityLog.objects.create(
            student=self.student,
            actor=self.admin,
            action_type=StudentActivityLog.ActionType.ROUTINE_ASSIGNED,
            description="Rutina asignada (versión #1).",
        )

        response = self.client.get(self.url)

        self.assertContains(response, "Registro de Actividad")
        self.assertContains(response, "Rutina asignada")
        self.assertContains(response, "Entrenador")
        self.assertContains(response, "Rutina asignada (versión #1).")

    def test_uses_a_bootstrap_accordion_with_the_first_week_open(self):
        self._create_log(date(2026, 11, 25))
        self._create_log(date(2026, 11, 24))
        self._create_log(date(2026, 11, 18))

        response = self.client.get(self.url)

        self.assertContains(response, 'data-bs-toggle="collapse"')
        self.assertContains(response, "Semana del 16 Nov 2026")
        self.assertContains(response, "2 días")
        weeks = response.context["weeks"]
        self.assertEqual(len(weeks), 2)
        self.assertEqual(weeks[0]["start"], date(2026, 11, 23))

    def test_register_day_button_links_to_the_new_log_form(self):
        self._create_log(date(2026, 11, 25))

        response = self.client.get(self.url)

        new_url = reverse("panel_student_logbook_new", args=[self.student.pk])
        self.assertContains(response, "+ Registrar día")
        self.assertContains(response, f'href="{new_url}"')

    def test_empty_state_offers_to_register_the_first_day(self):
        response = self.client.get(self.url)

        self.assertContains(
            response,
            "Todavía no hay sesiones registradas para este alumno.",
        )
        self.assertContains(response, "+ Registrar día")

    def test_other_students_logs_are_not_shown(self):
        self._create_log(date(2026, 11, 25), student=self.other_student)

        response = self.client.get(self.url)

        self.assertNotContains(response, "Semana del 23 Nov 2026")
        self.assertEqual(response.context["sessions_count"], 0)

    def test_students_cannot_open_the_logbook_history(self):
        self.client.force_login(self.student)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)
