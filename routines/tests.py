from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.urls import reverse
from openai import OpenAIError

from accounts.models import StudentProfile, User
from catalog.models import Exercise

from .models import Routine, RoutineItem
from .services import AIServiceError, get_ai_routine_advice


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
