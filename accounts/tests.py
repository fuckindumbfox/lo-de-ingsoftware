from django.test import TestCase
from django.urls import reverse

from .models import StudentProfile, User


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
            "panel_students",
            "catalog:exercise_list",
            "panel_time_blocks",
        ):
            with self.subTest(url_name=url_name):
                response = self.client.get(reverse(url_name))
                self.assertEqual(response.status_code, 403)

    def test_admin_cannot_access_student_subpages(self):
        self.client.force_login(self.admin)

        for url_name in ("student_routine", "student_reservations"):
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
