"""Cross-cutting controls CT-01..CT-07 and environment isolation checks."""

from pathlib import Path

from django.conf import settings
from django.test import TestCase
from django.urls import reverse

from catalog.models import Exercise
from routines.models import Routine, RoutineItem
from scheduling.models import Reservation

from .helpers import make_admin, make_block, make_student


class CrossCuttingUAT(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_admin()
        cls.ana = make_student()
        cls.bruno = make_student("qa-bruno", first_name="Bruno", last_name="Díaz")
        cls.squat = Exercise.objects.create(name="Sentadilla")
        cls.block = make_block(cls.admin, capacity=2)
        Reservation.objects.create(student=cls.bruno, block=cls.block)
        cls.routine = Routine.objects.create(
            student=cls.bruno,
            created_by=cls.admin,
            kind=Routine.Kind.ASSIGNED,
            is_current=True,
        )
        RoutineItem.objects.create(
            routine=cls.routine,
            exercise=cls.squat,
            sets=3,
            load="15 kg",
            order=1,
        )

    def test_ct_01_students_only_see_their_own_data(self):
        self.client.force_login(self.ana)

        for url in (
            reverse("panel_home"),
            reverse("panel_student_list"),
            reverse("panel_student_detail", args=[self.bruno.pk]),
            reverse("panel_student_routine", args=[self.bruno.pk]),
            reverse("panel_student_history", args=[self.bruno.pk]),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

        page = self.client.get(reverse("student_reservations"))
        self.assertNotContains(page, "Cancelar reserva")
        self.assertContains(page, "1 de 2 cupos disponibles")

    def test_ct_02_interface_is_in_spanish(self):
        login_page = self.client.get(reverse("login"))
        self.assertContains(login_page, "Contraseña")
        self.assertContains(login_page, "Ingresar")
        self.assertNotContains(login_page, "Username")
        self.assertNotContains(login_page, "Password")

        self.client.force_login(self.admin)
        panel = self.client.get(reverse("panel_home"))
        self.assertContains(panel, "Alumnos")
        self.assertContains(panel, "Catálogo")
        self.assertContains(panel, "Horarios")

        self.client.force_login(self.ana)
        home = self.client.get(reverse("student_home"))
        self.assertContains(home, "Mi rutina")
        self.assertContains(home, "Reservas")

    def test_ct_03_no_hardcoded_trainer_name(self):
        templates_dir = Path(settings.BASE_DIR) / "templates"
        offenders = []
        for path in templates_dir.rglob("*.html"):
            text = path.read_text(encoding="utf-8")
            if "diego" in text.lower():
                offenders.append(path.name)

        self.assertEqual(offenders, [])

        self.client.force_login(self.ana)
        page = self.client.get(reverse("student_routine"))
        self.assertContains(page, "tu profesor")

    def test_ct_04_assets_are_vendored_and_no_cdn_is_used(self):
        templates_dir = Path(settings.BASE_DIR) / "templates"
        blocked = ("cdn.", "unpkg", "jsdelivr", "cdnjs")
        offenders = []
        for path in templates_dir.rglob("*.html"):
            text = path.read_text(encoding="utf-8").lower()
            if any(host in text for host in blocked):
                offenders.append(path.name)
        self.assertEqual(offenders, [])

        for relative in (
            "static/css/bootstrap.min.css",
            "static/js/bootstrap.bundle.min.js",
            "static/js/htmx.min.js",
        ):
            with self.subTest(asset=relative):
                self.assertTrue((Path(settings.BASE_DIR) / relative).exists())

        self.client.force_login(self.admin)
        page = self.client.get(reverse("panel_home"))
        self.assertContains(page, "/static/css/bootstrap.min.css")
        self.assertContains(page, "/static/js/htmx.min.js")

    def test_ct_05_navigation_is_server_rendered(self):
        self.client.force_login(self.admin)
        panel = self.client.get(reverse("panel_home")).content.decode("utf-8")
        for href in ("/panel/alumnos/", "/panel/catalogo/", "/panel/horarios/"):
            with self.subTest(href=href):
                self.assertIn(f'href="{href}"', panel)
        self.assertIn('action="/logout/"', panel)
        self.assertIn('method="post"', panel)

        self.client.force_login(self.ana)
        student = self.client.get(reverse("student_home")).content.decode("utf-8")
        for href in ("/mi/routine/", "/mi/reservas/"):
            with self.subTest(href=href):
                self.assertIn(f'href="{href}"', student)

    def test_ct_06_layout_is_mobile_first(self):
        self.client.force_login(self.ana)
        page = self.client.get(reverse("student_home"))

        self.assertContains(
            page,
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
        )
        self.assertContains(page, "student-container")
        self.assertContains(page, "mobile-nav")

    def test_ct_07_repository_and_database_are_isolated(self):
        gitignore = (Path(settings.BASE_DIR) / ".gitignore").read_text(encoding="utf-8")
        for entry in (".env", "db.sqlite3", "evidencias_qa/*"):
            with self.subTest(entry=entry):
                self.assertIn(entry, gitignore)

        env_example = (
            (Path(settings.BASE_DIR) / ".env.example")
            .read_text(encoding="utf-8")
            .lower()
        )
        self.assertNotIn("supabase", env_example)
        self.assertNotIn("supabase", gitignore.lower())

        self.assertEqual(
            settings.DATABASES["default"]["ENGINE"],
            "django.db.backends.sqlite3",
        )
