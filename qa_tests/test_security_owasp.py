"""OWASP Top 10 regression tests for the gym management app.

Covers A01 (broken access control), A03 (injection and XSS) and A05
(security misconfiguration and CSRF). The suite runs against the local
SQLite database and never reaches the real AI provider: ``config.settings``
forces ``DEEPSEEK_API_KEY = ""`` while the test runner is active.
"""

from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.hashers import PBKDF2PasswordHasher
from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import User
from catalog.models import Exercise
from routines.models import Routine, RoutineItem
from scheduling.models import Reservation

from .helpers import (
    QA_PASSWORD,
    make_admin,
    make_block,
    make_exercise,
    make_student,
)


class SecurityBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_admin()
        cls.ana = make_student("sec-ana", first_name="Ana", last_name="Pérez")
        cls.bruno = make_student("sec-bruno", first_name="Bruno", last_name="Díaz")
        cls.exercise = make_exercise("Sentadilla")
        cls.block = make_block(cls.admin, capacity=6)
        cls.bruno_routine = Routine.objects.create(
            student=cls.bruno,
            created_by=cls.admin,
            notes="Rutina privada de Bruno",
        )
        RoutineItem.objects.create(
            routine=cls.bruno_routine,
            exercise=cls.exercise,
            sets=3,
            load="10 kg",
            order=1,
        )


class InjectionTests(SecurityBase):
    SQLI_PAYLOADS = (
        "' OR 1=1 --",
        '" OR "1"="1',
        "'; DROP TABLE accounts_user; --",
        "1' UNION SELECT username, password FROM accounts_user --",
    )
    SPECIAL_PAYLOADS = (
        "%",
        "_",
        "\\",
        "\x00",
        "';--",
        "<script>alert(1)</script>",
        "<img src=x onerror=alert(1)>",
    )

    def setUp(self):
        self.client.force_login(self.admin)

    def test_student_search_is_not_vulnerable_to_sql_injection(self):
        users_before = User.objects.count()

        for payload in self.SQLI_PAYLOADS:
            with self.subTest(payload=payload):
                response = self.client.get(
                    reverse("panel_student_list"),
                    {"q": payload},
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(User.objects.count(), users_before)
                self.assertEqual(len(response.context["students"]), 0)

    def test_student_search_escapes_special_characters(self):
        for payload in self.SPECIAL_PAYLOADS:
            with self.subTest(payload=payload):
                response = self.client.get(
                    reverse("panel_student_list"),
                    {"q": payload},
                )
                self.assertEqual(response.status_code, 200)

        xss = self.client.get(
            reverse("panel_student_list"),
            {"q": "<script>alert(1)</script>"},
        )
        self.assertNotContains(xss, "<script>alert(1)</script>")
        self.assertContains(xss, "&lt;script&gt;alert(1)&lt;/script&gt;")

    def test_exercise_search_is_not_vulnerable_to_sql_injection(self):
        exercises_before = Exercise.objects.count()

        for payload in self.SQLI_PAYLOADS:
            with self.subTest(payload=payload):
                response = self.client.get(
                    reverse("catalog:exercise_list"),
                    {"q": payload},
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(Exercise.objects.count(), exercises_before)
                self.assertEqual(len(response.context["exercises"]), 0)

        for payload in self.SPECIAL_PAYLOADS:
            with self.subTest(payload=payload):
                response = self.client.get(
                    reverse("catalog:exercise_list"),
                    {"q": payload},
                )
                self.assertEqual(response.status_code, 200)

    def test_routine_form_rejects_injected_exercise_ids(self):
        self.client.force_login(self.ana)
        form_data = {
            "notes": "Intento de inyección",
            "items-TOTAL_FORMS": "1",
            "items-INITIAL_FORMS": "0",
            "items-MIN_NUM_FORMS": "0",
            "items-MAX_NUM_FORMS": "1000",
            "items-0-exercise": "1 OR 1=1",
            "items-0-sets": "3; DROP TABLE routines_routine;",
            "items-0-load": "10 kg",
        }

        response = self.client.post(reverse("student_routine_build"), form_data)

        self.assertEqual(response.status_code, 200)
        self.assertIn("exercise", response.context["formset"].errors[0])
        self.assertIn("sets", response.context["formset"].errors[0])
        self.assertFalse(Routine.objects.filter(student=self.ana).exists())

    def test_booking_endpoints_reject_invalid_block_ids(self):
        self.client.force_login(self.ana)

        missing = self.client.post(reverse("student_book_block", args=[999_999]))
        self.assertEqual(missing.status_code, 404)

        malformed = self.client.post("/mi/reservas/1%20OR%201=1/reservar/")
        self.assertEqual(malformed.status_code, 404)
        self.assertFalse(
            Reservation.objects.filter(
                student=self.ana,
                cancelled_at__isnull=True,
            ).exists()
        )

    def test_htmx_booking_with_another_students_reservation_is_safe(self):
        Reservation.objects.create(student=self.bruno, block=self.block)
        self.client.force_login(self.ana)

        response = self.client.post(
            reverse("student_cancel_reservation", args=[self.block.pk]),
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "No tienes una reserva activa en este bloque.",
        )
        self.assertTrue(
            Reservation.objects.filter(
                student=self.bruno,
                block=self.block,
                cancelled_at__isnull=True,
            ).exists()
        )


class XSSMarkdownTests(SecurityBase):
    XSS_PAYLOADS = (
        "<script>alert(1)</script>",
        "<img src=x onerror=alert(1)>",
        "[haz clic](javascript:alert(1))",
        "![imagen](javascript:alert(1))",
    )

    def setUp(self):
        self.client.force_login(self.ana)

    @patch("routines.views.get_ai_routine_advice")
    def test_ai_chat_never_returns_raw_html(self, mock_advice):
        for payload in self.XSS_PAYLOADS:
            with self.subTest(payload=payload):
                mock_advice.return_value = payload
                response = self.client.post(
                    reverse("student_ai_chat"),
                    {"message": "Recomiéndame una rutina"},
                )

                self.assertEqual(response.status_code, 200)
                content = response.content.decode("utf-8")
                self.assertNotIn("<script>alert(1)</script>", content)
                self.assertNotIn("<img src=x", content)
                self.assertNotIn("javascript:", content)
                if "<script" in payload:
                    self.assertIn("&lt;script&gt;", content)
                if "<img" in payload:
                    self.assertIn("&lt;img", content)
                if "javascript:" in payload:
                    self.assertIn('="#"', content)

    @patch("routines.views.get_ai_routine_advice")
    def test_ai_chat_still_renders_safe_markdown(self, mock_advice):
        mock_advice.return_value = (
            "**Fuerza**\n\n- Sentadilla\n\n[Más info](https://ejemplo.cl)"
        )

        response = self.client.post(
            reverse("student_ai_chat"),
            {"message": "Quiero ganar fuerza"},
        )

        self.assertContains(response, "<strong>Fuerza</strong>")
        self.assertContains(response, "<li>Sentadilla</li>")
        self.assertContains(response, 'href="https://ejemplo.cl"')

    def test_stored_student_name_is_escaped_in_the_admin_list(self):
        self.client.force_login(self.admin)
        make_student(
            "sec-xss",
            first_name="<script>alert(1)</script>",
            last_name="Prueba",
        )

        response = self.client.get(reverse("panel_student_list"))

        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "&lt;script&gt;alert(1)&lt;/script&gt;")


class AccessControlTests(SecurityBase):
    def test_student_cannot_read_admin_pages(self):
        self.client.force_login(self.ana)
        admin_urls = (
            reverse("panel_home"),
            reverse("panel_student_list"),
            reverse("panel_student_create"),
            reverse("panel_student_detail", args=[self.bruno.pk]),
            reverse("panel_student_routine", args=[self.bruno.pk]),
            reverse("panel_student_history", args=[self.bruno.pk]),
            reverse("panel_student_payments", args=[self.bruno.pk]),
            reverse("panel_student_logbook_new", args=[self.bruno.pk]),
            reverse("catalog:exercise_list"),
            reverse("catalog:exercise_create"),
            reverse("catalog:exercise_update", args=[self.exercise.pk]),
            reverse("scheduling:time_block_list"),
            reverse("scheduling:time_block_create"),
            reverse("scheduling:time_block_update", args=[self.block.pk]),
            reverse("scheduling:time_block_close", args=[self.block.pk]),
        )

        for url in admin_urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_student_cannot_post_to_admin_endpoints(self):
        self.client.force_login(self.ana)
        exercises_before = Exercise.objects.count()
        posts = (
            (reverse("panel_student_create"), {}),
            (reverse("panel_student_routine", args=[self.bruno.pk]), {}),
            (reverse("catalog:exercise_create"), {"name": "Inyectado"}),
            (
                reverse("catalog:exercise_update", args=[self.exercise.pk]),
                {"name": "Modificado"},
            ),
            (reverse("catalog:exercise_activate", args=[self.exercise.pk]), {}),
            (reverse("catalog:exercise_deactivate", args=[self.exercise.pk]), {}),
            (reverse("scheduling:time_block_create"), {}),
            (
                reverse("scheduling:time_block_update", args=[self.block.pk]),
                {},
            ),
            (reverse("scheduling:time_block_close", args=[self.block.pk]), {}),
            (reverse("scheduling:time_block_reopen", args=[self.block.pk]), {}),
        )

        for url, data in posts:
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url, data).status_code, 403)

        self.assertEqual(Exercise.objects.count(), exercises_before)
        self.exercise.refresh_from_db()
        self.assertEqual(self.exercise.name, "Sentadilla")
        self.assertTrue(self.exercise.is_active)
        self.block.refresh_from_db()
        self.assertTrue(self.block.is_open)

    def test_student_cannot_access_another_students_data(self):
        self.client.force_login(self.ana)

        self.assertEqual(
            self.client.get(
                reverse("panel_student_detail", args=[self.bruno.pk])
            ).status_code,
            403,
        )
        own_routine = self.client.get(reverse("student_routine"))
        self.assertNotContains(own_routine, "Rutina privada de Bruno")

        Reservation.objects.create(student=self.bruno, block=self.block)
        page = self.client.get(reverse("student_reservations"))
        self.assertNotContains(page, "Cancelar reserva")

    def test_ai_chat_rejects_wrong_methods_and_roles(self):
        self.client.force_login(self.ana)
        self.assertEqual(
            self.client.get(reverse("student_ai_chat")).status_code,
            405,
        )

        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.post(
                reverse("student_ai_chat"),
                {"message": "Hola"},
            ).status_code,
            403,
        )

        self.client.logout()
        self.assertEqual(
            self.client.get(reverse("student_ai_chat")).status_code,
            302,
        )
        self.assertEqual(
            self.client.post(
                reverse("student_ai_chat"),
                {"message": "Hola"},
            ).status_code,
            302,
        )

    def test_anonymous_users_are_redirected_to_login(self):
        for url in (
            reverse("panel_home"),
            reverse("panel_student_list"),
            reverse("student_home"),
            reverse("student_reservations"),
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertIn(reverse("login"), response.url)

    def test_admin_cannot_open_student_only_pages(self):
        self.client.force_login(self.admin)

        self.assertEqual(
            self.client.get(reverse("student_home")).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse("student_reservations")).status_code,
            403,
        )


class CsrfAndConfigurationTests(SecurityBase):
    def test_post_without_csrf_token_is_rejected(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.ana)

        plain = client.post(reverse("student_book_block", args=[self.block.pk]))
        htmx = client.post(
            reverse("student_book_block", args=[self.block.pk]),
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(plain.status_code, 403)
        self.assertEqual(htmx.status_code, 403)
        self.assertFalse(
            Reservation.objects.filter(
                student=self.ana,
                block=self.block,
            ).exists()
        )

    def test_post_with_csrf_token_succeeds(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.ana)
        page = client.get(reverse("student_reservations"))
        token = page.cookies[settings.CSRF_COOKIE_NAME].value

        response = client.post(
            reverse("student_book_block", args=[self.block.pk]),
            HTTP_X_CSRFTOKEN=token,
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            Reservation.objects.filter(
                student=self.ana,
                block=self.block,
                cancelled_at__isnull=True,
            ).exists()
        )

    def test_admin_forms_require_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        page = client.get(reverse("catalog:exercise_create"))
        self.assertContains(page, "csrfmiddlewaretoken")

        rejected = client.post(
            reverse("catalog:exercise_create"),
            {"name": "Ejercicio sin token"},
        )
        self.assertEqual(rejected.status_code, 403)
        self.assertFalse(Exercise.objects.filter(name="Ejercicio sin token").exists())

        token = page.cookies[settings.CSRF_COOKIE_NAME].value
        accepted = client.post(
            reverse("catalog:exercise_create"),
            {"name": "Ejercicio con token", "csrfmiddlewaretoken": token},
        )
        self.assertEqual(accepted.status_code, 302)
        self.assertTrue(Exercise.objects.filter(name="Ejercicio con token").exists())

    def test_templates_include_csrf_tokens(self):
        login_page = self.client.get(reverse("login"))
        self.assertContains(login_page, "csrfmiddlewaretoken")

        self.client.force_login(self.ana)
        reservations = self.client.get(reverse("student_reservations"))
        self.assertContains(reservations, "csrfmiddlewaretoken")

    def test_session_and_csrf_cookie_flags(self):
        client = Client()
        login_page = client.get(reverse("login"))
        csrf_cookie = login_page.cookies[settings.CSRF_COOKIE_NAME]
        self.assertFalse(bool(csrf_cookie["httponly"]))
        self.assertEqual(csrf_cookie["samesite"], "Lax")
        self.assertEqual(bool(csrf_cookie["secure"]), settings.CSRF_COOKIE_SECURE)

        response = client.post(
            reverse("login"),
            {
                "username": self.ana.username,
                "password": QA_PASSWORD,
                "csrfmiddlewaretoken": csrf_cookie.value,
            },
        )
        self.assertEqual(response.status_code, 302)

        session_cookie = response.cookies[settings.SESSION_COOKIE_NAME]
        self.assertTrue(bool(session_cookie["httponly"]))
        self.assertEqual(session_cookie["samesite"], "Lax")
        self.assertEqual(
            bool(session_cookie["secure"]),
            settings.SESSION_COOKIE_SECURE,
        )

    def test_security_headers_are_present(self):
        response = self.client.get(reverse("login"))

        self.assertEqual(response["X-Frame-Options"], "DENY")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertIn(
            "django.middleware.security.SecurityMiddleware",
            settings.MIDDLEWARE,
        )
        self.assertIn(
            "django.middleware.csrf.CsrfViewMiddleware",
            settings.MIDDLEWARE,
        )
        self.assertEqual(
            settings.SECURE_PROXY_SSL_HEADER,
            ("HTTP_X_FORWARDED_PROTO", "https"),
        )

    def test_secrets_are_read_from_the_environment(self):
        settings_source = (
            Path(settings.BASE_DIR) / "config" / "settings.py"
        ).read_text(encoding="utf-8")

        self.assertIn('SECRET_KEY = env("SECRET_KEY")', settings_source)
        self.assertIn(
            'DEEPSEEK_API_KEY = env("DEEPSEEK_API_KEY", default="")',
            settings_source,
        )
        self.assertNotRegex(settings_source, r"SECRET_KEY\s*=\s*[\"'][^\"']+[\"']")
        self.assertNotRegex(settings_source, r"sk-[A-Za-z0-9]{12,}")
        self.assertEqual(settings.DEEPSEEK_API_KEY, "")

    def test_env_files_and_database_are_ignored(self):
        gitignore = (Path(settings.BASE_DIR) / ".gitignore").read_text(encoding="utf-8")
        for entry in (".env", "db.sqlite3", ".coverage"):
            with self.subTest(entry=entry):
                self.assertIn(entry, gitignore)

        env_example = (Path(settings.BASE_DIR) / ".env.example").read_text(
            encoding="utf-8"
        )
        self.assertIn("DEEPSEEK_API_KEY=your_key_here", env_example)

    def test_sqlite_has_a_busy_timeout_for_local_development(self):
        database = settings.DATABASES["default"]
        if database["ENGINE"] != "django.db.backends.sqlite3":
            self.skipTest("PostgreSQL keeps its own connection options")

        self.assertEqual(database["OPTIONS"]["timeout"], 20)

    def test_passwords_use_pbkdf2_by_default(self):
        if not settings.PASSWORD_HASHERS[0].endswith(PBKDF2PasswordHasher.__name__):
            self.skipTest("The performance settings swap the default hasher")

        user = User.objects.create_user(
            username="sec-hash",
            password="ClaveSegura-2026",
        )
        self.assertTrue(user.password.startswith("pbkdf2_sha256$"))
        self.assertTrue(user.check_password("ClaveSegura-2026"))
