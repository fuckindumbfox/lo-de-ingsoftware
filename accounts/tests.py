import os
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.urls import reverse

from catalog.models import Exercise
from routines.models import Routine, WorkoutLog
from scheduling.models import TimeBlock

from .models import StudentActivityLog, StudentProfile, User


class UserModelTests(TestCase):
    def test_new_user_defaults_to_student_role(self):
        user = User.objects.create_user(
            username="student-one",
            password="test-pass-123",
        )

        self.assertEqual(user.role, User.Role.STUDENT)

    def test_student_profile_is_linked_to_user(self):
        user = User.objects.create_user(
            username="student-two",
            password="test-pass-123",
        )

        profile = StudentProfile.objects.create(user=user, goal="Fuerza")

        self.assertEqual(user.student_profile, profile)
        self.assertEqual(str(profile), f"Perfil de {user}")


class AuthRedirectTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username="admin-profesor",
            password="test-pass-123",
            first_name="Profesor",
            role=User.Role.ADMIN,
        )
        cls.student = User.objects.create_user(
            username="student-ana",
            password="test-pass-123",
            first_name="Ana",
        )

    def test_login_page_is_in_spanish(self):
        response = self.client.get(reverse("login"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "accounts/login.html")
        self.assertContains(response, "Ingresar")
        self.assertContains(response, "Contraseña")

    def test_admin_login_redirects_to_panel(self):
        response = self.client.post(
            reverse("login"),
            {"username": "admin-profesor", "password": "test-pass-123"},
        )

        self.assertRedirects(response, reverse("panel_home"))

    def test_student_login_redirects_to_student_area(self):
        response = self.client.post(
            reverse("login"),
            {"username": "student-ana", "password": "test-pass-123"},
        )

        self.assertRedirects(response, reverse("student_home"))

    def test_login_honors_next_parameter(self):
        response = self.client.post(
            f"{reverse('login')}?next={reverse('student_reservations')}",
            {"username": "student-ana", "password": "test-pass-123"},
        )

        self.assertRedirects(response, reverse("student_reservations"))

    def test_home_redirects_anonymous_user_to_login(self):
        response = self.client.get(reverse("home"))

        self.assertRedirects(response, reverse("login"))

    def test_home_redirects_admin_to_panel(self):
        self.client.force_login(self.admin)

        response = self.client.get(reverse("home"))

        self.assertRedirects(response, reverse("panel_home"))

    def test_home_redirects_student_to_student_area(self):
        self.client.force_login(self.student)

        response = self.client.get(reverse("home"))

        self.assertRedirects(response, reverse("student_home"))

    def test_logout_redirects_to_login_and_closes_session(self):
        self.client.force_login(self.student)

        response = self.client.post(reverse("logout"))

        self.assertRedirects(response, reverse("login"))
        protected_response = self.client.get(reverse("student_home"))
        self.assertRedirects(
            protected_response,
            f"{reverse('login')}?next={reverse('student_home')}",
        )


class AccessControlTests(TestCase):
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

    def test_anonymous_user_is_redirected_from_panel(self):
        response = self.client.get(reverse("panel_home"))

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('panel_home')}",
        )

    def test_anonymous_user_is_redirected_from_student_area(self):
        response = self.client.get(reverse("student_home"))

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('student_home')}",
        )

    def test_student_gets_403_in_panel(self):
        self.client.force_login(self.student)

        response = self.client.get(reverse("panel_home"))

        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "Acceso denegado", status_code=403)

    def test_admin_gets_403_in_student_area(self):
        self.client.force_login(self.admin)

        response = self.client.get(reverse("student_home"))

        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "Acceso denegado", status_code=403)

    def test_student_cannot_access_panel_subpages(self):
        self.client.force_login(self.student)

        for url_name in (
            "panel_student_list",
            "catalog:exercise_list",
            "scheduling:time_block_list",
        ):
            with self.subTest(url_name=url_name):
                response = self.client.get(reverse(url_name))
                self.assertEqual(response.status_code, 403)

    def test_admin_cannot_access_student_subpages(self):
        self.client.force_login(self.admin)

        for url_name in (
            "student_routine",
            "student_routine_build",
            "student_reservations",
        ):
            with self.subTest(url_name=url_name):
                response = self.client.get(reverse(url_name))
                self.assertEqual(response.status_code, 403)

    def test_admin_can_access_panel(self):
        self.client.force_login(self.admin)

        response = self.client.get(reverse("panel_home"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "panel/home.html")

    def test_student_can_access_student_area(self):
        self.client.force_login(self.student)

        response = self.client.get(reverse("student_home"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "student/home.html")

    def test_panel_navigation_is_shown_only_to_admin(self):
        self.client.force_login(self.admin)

        response = self.client.get(reverse("panel_home"))

        self.assertContains(response, "Alumnos")
        self.assertContains(response, "Catálogo")
        self.assertContains(response, "Horarios")
        self.assertNotContains(response, "Reservas")

    def test_student_navigation_is_shown_only_to_student(self):
        self.client.force_login(self.student)

        response = self.client.get(reverse("student_home"))

        self.assertContains(response, "Mi rutina")
        self.assertContains(response, "Reservas")
        self.assertNotContains(response, "Catálogo")


class StudentAdminViewTests(TestCase):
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
            last_name="Pérez",
            role=User.Role.STUDENT,
        )
        StudentProfile.objects.create(user=cls.student, goal="Fuerza")

    def setUp(self):
        self.client.force_login(self.admin)

    def test_list_is_under_panel_alumnos(self):
        self.assertEqual(reverse("panel_student_list"), "/panel/alumnos/")

    def test_list_searches_by_name(self):
        other = User.objects.create_user(
            username="student-bruno",
            password="test-pass-123",
            first_name="Bruno",
            last_name="Díaz",
            role=User.Role.STUDENT,
        )
        StudentProfile.objects.create(user=other, goal="Resistencia")

        response = self.client.get(
            reverse("panel_student_list"),
            {"q": "ana"},
        )

        self.assertContains(response, "Ana Pérez")
        self.assertNotContains(response, "Bruno")

    def test_list_paginates_twenty_five_students_per_page(self):
        User.objects.bulk_create(
            [
                User(
                    username=f"page-student-{index:02d}",
                    first_name=f"Alumno {index:02d}",
                    role=User.Role.STUDENT,
                )
                for index in range(1, 31)
            ]
        )

        first_page = self.client.get(reverse("panel_student_list"))
        self.assertEqual(len(first_page.context["students"]), 25)
        self.assertEqual(first_page.context["page_obj"].number, 1)
        self.assertContains(first_page, "Mostrando 1 a 25 de 31 registros")
        self.assertContains(first_page, "Siguiente")

        second_page = self.client.get(reverse("panel_student_list"), {"page": 2})
        self.assertEqual(len(second_page.context["students"]), 6)
        self.assertEqual(second_page.context["page_obj"].number, 2)
        self.assertContains(second_page, "Mostrando 26 a 31 de 31 registros")

    def test_pagination_keeps_the_search_query_and_handles_invalid_pages(self):
        User.objects.bulk_create(
            [
                User(
                    username=f"search-student-{index:02d}",
                    first_name=f"Buscado {index:02d}",
                    role=User.Role.STUDENT,
                )
                for index in range(1, 31)
            ]
        )

        response = self.client.get(
            reverse("panel_student_list"),
            {"q": "Buscado", "page": 2},
        )
        self.assertContains(response, "q=Buscado")
        self.assertNotContains(response, "??")
        self.assertEqual(response.context["page_obj"].number, 2)

        beyond = self.client.get(
            reverse("panel_student_list"),
            {"page": 999},
        )
        self.assertEqual(beyond.status_code, 200)
        self.assertEqual(
            beyond.context["page_obj"].number,
            beyond.context["page_obj"].paginator.num_pages,
        )

    def test_admin_creates_student_with_account_and_profile(self):
        response = self.client.post(
            reverse("panel_student_create"),
            {
                "username": "carla-soto",
                "first_name": "Carla",
                "last_name": "Soto",
                "email": "carla@correo.cl",
                "password": "ClaveSegura-2026",
                "phone": "+56 9 5555 1234",
                "goal": "Fuerza",
                "injuries": "Molestia en rodilla",
            },
        )

        created = User.objects.get(username="carla-soto")
        detail_url = reverse("panel_student_detail", args=[created.pk])
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, detail_url)
        self.assertEqual(created.role, User.Role.STUDENT)
        self.assertEqual(created.get_full_name(), "Carla Soto")
        self.assertEqual(created.email, "carla@correo.cl")
        self.assertEqual(created.phone, "+56 9 5555 1234")
        self.assertTrue(created.check_password("ClaveSegura-2026"))
        self.assertEqual(created.student_profile.goal, "Fuerza")
        self.assertEqual(created.student_profile.injuries, "Molestia en rodilla")

        detail = self.client.get(detail_url)
        self.assertContains(detail, "Alumno creado correctamente.")

        event = StudentActivityLog.objects.get(
            student=created,
            action_type=StudentActivityLog.ActionType.ACCOUNT_CREATED,
        )
        self.assertEqual(event.actor, self.admin)
        self.assertEqual(event.description, "Cuenta creada por el entrenador")

    def test_create_allows_optional_email_and_profile_fields(self):
        response = self.client.post(
            reverse("panel_student_create"),
            {
                "username": "sin-correo",
                "first_name": "Sin",
                "last_name": "Correo",
                "email": "",
                "password": "ClaveSegura-2026",
                "phone": "",
                "goal": "",
                "injuries": "",
            },
        )

        self.assertEqual(response.status_code, 302)
        created = User.objects.get(username="sin-correo")
        self.assertEqual(created.email, "")
        self.assertEqual(created.phone, "")
        self.assertEqual(created.student_profile.goal, "")
        self.assertEqual(created.student_profile.injuries, "")

    def test_create_rejects_a_duplicate_username(self):
        student_count = User.objects.count()

        response = self.client.post(
            reverse("panel_student_create"),
            {
                "username": "student-ana",
                "first_name": "Otra",
                "last_name": "Persona",
                "password": "ClaveSegura-2026",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFormError(
            response.context["form"],
            "username",
            "Ya existe una cuenta con ese nombre de usuario.",
        )
        self.assertEqual(User.objects.count(), student_count)

    def test_create_rejects_a_weak_password(self):
        response = self.client.post(
            reverse("panel_student_create"),
            {
                "username": "clave-debil",
                "first_name": "Clave",
                "last_name": "Debil",
                "password": "123",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("password", response.context["form"].errors)
        self.assertFalse(User.objects.filter(username="clave-debil").exists())

    def test_create_requires_username_name_and_password(self):
        student_count = User.objects.filter(role=User.Role.STUDENT).count()

        response = self.client.post(
            reverse("panel_student_create"),
            {
                "username": "",
                "first_name": "",
                "last_name": "",
                "email": "",
                "password": "",
                "phone": "",
                "goal": "",
                "injuries": "",
            },
        )

        self.assertEqual(response.status_code, 200)
        form = response.context["form"]
        for field in ("username", "first_name", "last_name", "password"):
            with self.subTest(field=field):
                self.assertIn(field, form.errors)
        self.assertEqual(
            User.objects.filter(role=User.Role.STUDENT).count(),
            student_count,
        )

    def test_list_page_has_the_new_student_button(self):
        response = self.client.get(reverse("panel_student_list"))

        self.assertContains(response, "+ Nuevo Alumno")

    def test_detail_tabs_render(self):
        detail_url = reverse(
            "panel_student_detail",
            args=[self.student.pk],
        )
        routine_url = reverse(
            "panel_student_routine",
            args=[self.student.pk],
        )
        payments_url = reverse(
            "panel_student_payments",
            args=[self.student.pk],
        )

        response = self.client.get(detail_url)
        self.assertTemplateUsed(response, "accounts/student_detail.html")
        self.assertContains(response, "Cuenta")
        self.assertContains(response, "Perfil")

        response = self.client.get(routine_url)
        self.assertTemplateUsed(response, "accounts/student_routine.html")
        self.assertContains(response, "Rutina vigente")
        self.assertContains(response, "Crear rutina")

        response = self.client.get(payments_url)
        self.assertTemplateUsed(response, "accounts/student_payments.html")
        self.assertContains(response, "próximamente")
        self.assertContains(response, "nav-link disabled")

    def test_students_get_403_on_all_student_admin_views(self):
        self.client.force_login(self.student)
        urls = [
            reverse("panel_student_list"),
            reverse("panel_student_create"),
            reverse("panel_student_detail", args=[self.student.pk]),
            reverse("panel_student_routine", args=[self.student.pk]),
            reverse("panel_student_payments", args=[self.student.pk]),
        ]

        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 403)

        response = self.client.post(
            reverse("panel_student_create"),
            {"first_name": "Intruso"},
        )
        self.assertEqual(response.status_code, 403)


class SeedDemoCommandTests(TestCase):
    def test_seed_demo_creates_dataset_and_prints_admin_credentials(self):
        output = StringIO()

        call_command("seed_demo", stdout=output)

        printed = output.getvalue()
        self.assertTrue(printed.isascii())
        self.assertIn("Admin username: profesor", printed)
        self.assertIn("Admin password: gym-demo-2026", printed)

        admin = User.objects.get(username="profesor")
        self.assertEqual(admin.role, User.Role.ADMIN)
        self.assertTrue(admin.check_password("gym-demo-2026"))
        self.assertEqual(User.objects.filter(role=User.Role.STUDENT).count(), 5)
        self.assertEqual(StudentProfile.objects.count(), 5)
        self.assertEqual(Exercise.objects.count(), 16)
        self.assertEqual(Exercise.objects.filter(is_active=False).count(), 3)
        self.assertEqual(
            Routine.objects.filter(kind=Routine.Kind.ASSIGNED).count(),
            3,
        )

        logs = WorkoutLog.objects.all()
        self.assertGreaterEqual(logs.count(), 9)
        self.assertTrue(all(log.entries.exists() for log in logs))

        activity = StudentActivityLog.objects.all()
        self.assertGreaterEqual(activity.count(), 10)
        for action_type in StudentActivityLog.ActionType:
            self.assertTrue(
                activity.filter(action_type=action_type).exists(),
                action_type,
            )

        blocks = list(TimeBlock.objects.all())
        self.assertEqual(len(blocks), 5)
        self.assertTrue(any(block.is_open is False for block in blocks))
        self.assertTrue(
            any(
                block.reservations.filter(cancelled_at__isnull=True).count()
                >= block.capacity
                for block in blocks
            )
        )
        self.assertFalse(User.objects.filter(username__icontains="diego").exists())


class StudentActivityLogModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username="admin-actividad",
            password="test-pass-123",
            role=User.Role.ADMIN,
        )
        cls.student = User.objects.create_user(
            username="student-actividad",
            password="test-pass-123",
        )

    def test_actor_label_distinguishes_trainer_from_student(self):
        trainer_event = StudentActivityLog.objects.create(
            student=self.student,
            actor=self.admin,
            action_type=StudentActivityLog.ActionType.ROUTINE_ASSIGNED,
            description="Rutina asignada (versión #1).",
        )
        student_event = StudentActivityLog.objects.create(
            student=self.student,
            actor=self.student,
            action_type=StudentActivityLog.ActionType.ROUTINE_SELF_CREATED,
            description="El alumno creó una rutina propia (versión #1).",
        )

        self.assertEqual(trainer_event.actor_label, "Entrenador")
        self.assertEqual(student_event.actor_label, "Alumno")

    def test_actor_is_optional_and_defaults_to_system(self):
        event = StudentActivityLog.objects.create(
            student=self.student,
            action_type=StudentActivityLog.ActionType.PROFILE_UPDATED,
            description="Perfil actualizado.",
        )

        self.assertEqual(event.actor_label, "Sistema")
        self.assertIsNotNone(event.created_at)

    def test_each_action_type_has_a_badge_and_spanish_label(self):
        for action_type, label in StudentActivityLog.ActionType.choices:
            with self.subTest(action_type=action_type):
                event = StudentActivityLog(
                    student=self.student,
                    action_type=action_type,
                    description="Evento de prueba.",
                )
                self.assertTrue(event.badge_class.startswith("text-bg-"))
                event.full_clean()
                self.assertEqual(str(event), f"{self.student} - {label}")


class CreateAdminCommandTests(TestCase):
    ENV_KEYS = {"ADMIN_USERNAME", "ADMIN_EMAIL", "ADMIN_PASSWORD"}

    def _call_command(self, **env):
        cleaned = {
            key: value for key, value in os.environ.items() if key not in self.ENV_KEYS
        }
        cleaned.update(env)
        output = StringIO()
        with mock.patch.dict(os.environ, cleaned, clear=True):
            call_command("create_admin", stdout=output)
        return output.getvalue()

    def test_creates_admin_from_environment(self):
        output = self._call_command(
            ADMIN_USERNAME="entrenador",
            ADMIN_EMAIL="entrenador@gym.local",
            ADMIN_PASSWORD="prod-pass-123",
        )

        admin = User.objects.get(username="entrenador")
        self.assertEqual(admin.role, User.Role.ADMIN)
        self.assertEqual(admin.email, "entrenador@gym.local")
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.check_password("prod-pass-123"))
        self.assertTrue(output.isascii())
        self.assertIn("Created admin user 'entrenador'.", output)

    def test_uses_defaults_when_optional_variables_are_absent(self):
        self._call_command(ADMIN_PASSWORD="prod-pass-123")

        admin = User.objects.get(username="admin")
        self.assertEqual(admin.email, "admin@gym.local")
        self.assertEqual(admin.role, User.Role.ADMIN)
        self.assertTrue(admin.check_password("prod-pass-123"))

    def test_rerun_updates_the_existing_admin(self):
        self._call_command(
            ADMIN_EMAIL="first@gym.local",
            ADMIN_PASSWORD="first-pass",
        )
        output = self._call_command(
            ADMIN_EMAIL="second@gym.local",
            ADMIN_PASSWORD="second-pass",
        )

        self.assertEqual(User.objects.filter(username="admin").count(), 1)
        admin = User.objects.get(username="admin")
        self.assertEqual(admin.email, "second@gym.local")
        self.assertTrue(admin.check_password("second-pass"))
        self.assertFalse(admin.check_password("first-pass"))
        self.assertIn("Updated admin user 'admin'.", output)

    def test_promotes_an_existing_user_instead_of_duplicating(self):
        User.objects.create_user(
            username="admin",
            password="student-pass",
            email="old@example.com",
        )

        self._call_command(ADMIN_PASSWORD="prod-pass-123")

        self.assertEqual(User.objects.count(), 1)
        admin = User.objects.get(username="admin")
        self.assertEqual(admin.role, User.Role.ADMIN)
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.check_password("prod-pass-123"))

    def test_missing_password_aborts_with_a_clear_error(self):
        with self.assertRaisesMessage(CommandError, "ADMIN_PASSWORD"):
            self._call_command()

        self.assertFalse(User.objects.filter(username="admin").exists())

    def test_empty_password_aborts_with_a_clear_error(self):
        with self.assertRaisesMessage(CommandError, "ADMIN_PASSWORD"):
            self._call_command(ADMIN_PASSWORD="   ")

        self.assertFalse(User.objects.filter(username="admin").exists())
