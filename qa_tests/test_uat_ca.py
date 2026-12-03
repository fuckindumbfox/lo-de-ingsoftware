"""End-to-end acceptance tests (UAT) driven by the Django test client.

One test per acceptance criterion (CA-01..CA-61), using real sessions for the
trainer (``/panel/``) and students (``/mi/`` and ``/mi/armar-rutina/``).
"""

from datetime import time, timedelta
from unittest.mock import patch

from django.db import connection
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from openai import OpenAIError

from accounts.models import StudentActivityLog, User
from catalog.models import Exercise
from routines.models import Routine, RoutineItem
from scheduling.models import Reservation, TimeBlock

from .helpers import (
    QA_PASSWORD,
    completion,
    make_admin,
    make_block,
    make_exercise,
    make_student,
    routine_post_data,
)


class RF01AccessUAT(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_admin()
        cls.student = make_student()

    def test_ca_01_admin_login_redirects_to_panel(self):
        response = self.client.post(
            reverse("login"),
            {"username": "qa-profesor", "password": QA_PASSWORD},
        )

        self.assertRedirects(response, reverse("panel_home"))
        panel = self.client.get(reverse("panel_home"))
        self.assertEqual(panel.status_code, 200)
        self.assertTemplateUsed(panel, "panel/home.html")

    def test_ca_02_student_login_redirects_to_mi(self):
        response = self.client.post(
            reverse("login"),
            {"username": "qa-alumno", "password": QA_PASSWORD},
        )

        self.assertRedirects(response, reverse("student_home"))
        home = self.client.get(reverse("student_home"))
        self.assertEqual(home.status_code, 200)
        self.assertTemplateUsed(home, "student/home.html")

    def test_ca_03_anonymous_is_redirected_to_login(self):
        self.assertRedirects(
            self.client.get(reverse("home")),
            reverse("login"),
        )
        for url in (reverse("panel_home"), reverse("student_home")):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertRedirects(
                    response,
                    f"{reverse('login')}?next={url}",
                )

    def test_ca_04_student_gets_403_in_panel(self):
        self.client.force_login(self.student)

        response = self.client.get(reverse("panel_student_list"))

        self.assertEqual(response.status_code, 403)

    def test_ca_05_admin_gets_403_in_student_area(self):
        self.client.force_login(self.admin)

        response = self.client.get(reverse("student_reservations"))

        self.assertEqual(response.status_code, 403)

    def test_ca_06_logout_closes_the_session(self):
        self.client.force_login(self.student)

        response = self.client.post(reverse("logout"))

        self.assertRedirects(response, reverse("login"))
        protected = self.client.get(reverse("student_home"))
        self.assertRedirects(
            protected,
            f"{reverse('login')}?next={reverse('student_home')}",
        )

    def test_ca_07_invalid_credentials_show_a_spanish_error(self):
        response = self.client.post(
            reverse("login"),
            {"username": "qa-alumno", "password": "incorrecta"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.assertNotIn("_auth_user_id", self.client.session)


class RF02StudentsUAT(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_admin()
        cls.ana = make_student("qa-ana", first_name="Ana", last_name="Pérez")
        cls.bruno = make_student("qa-bruno", first_name="Bruno", last_name="Díaz")

    def setUp(self):
        self.client.force_login(self.admin)

    def test_ca_08_list_only_contains_students(self):
        response = self.client.get(reverse("panel_student_list"))

        self.assertEqual(response.status_code, 200)
        students = set(response.context["students"].values_list("pk", flat=True))
        self.assertEqual(students, {self.ana.pk, self.bruno.pk})
        self.assertNotIn(self.admin.pk, students)

    def test_ca_09_search_filters_by_name_and_handles_empty_results(self):
        response = self.client.get(reverse("panel_student_list"), {"q": "ANA"})
        self.assertContains(response, "Ana Pérez")
        self.assertNotContains(response, "Bruno Díaz")

        empty = self.client.get(reverse("panel_student_list"), {"q": "zzzz"})
        self.assertContains(empty, "No se encontraron alumnos con ese nombre.")

    def test_ca_10_creation_validation(self):
        empty = self.client.post(reverse("panel_student_create"), {})
        self.assertEqual(empty.status_code, 200)
        for field in ("username", "first_name", "last_name", "password"):
            with self.subTest(field=field):
                self.assertIn(field, empty.context["form"].errors)

        weak = self.client.post(
            reverse("panel_student_create"),
            {
                "username": "qa-debil",
                "first_name": "Clave",
                "last_name": "Débil",
                "password": "123",
            },
        )
        self.assertIn("password", weak.context["form"].errors)

        form = self.client.get(reverse("panel_student_create"))
        self.assertEqual(form.status_code, 200)
        self.assertTemplateUsed(form, "accounts/student_form.html")

    def test_ca_11_duplicate_username_is_rejected_case_insensitively(self):
        response = self.client.post(
            reverse("panel_student_create"),
            {
                "username": "QA-ANA",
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

    def test_ca_12_creation_builds_user_profile_and_activity(self):
        response = self.client.post(
            reverse("panel_student_create"),
            {
                "username": "qa-carla",
                "first_name": "Carla",
                "last_name": "Soto",
                "email": "carla@qa.cl",
                "password": "ClaveSegura-2026",
                "phone": "+56 9 5555 1234",
                "goal": "Resistencia",
                "injuries": "Molestia lumbar",
            },
        )

        created = User.objects.get(username="qa-carla")
        self.assertRedirects(
            response,
            reverse("panel_student_detail", args=[created.pk]),
        )
        self.assertEqual(created.role, User.Role.STUDENT)
        self.assertEqual(created.student_profile.goal, "Resistencia")
        self.assertTrue(
            StudentActivityLog.objects.filter(
                student=created,
                actor=self.admin,
                action_type=StudentActivityLog.ActionType.ACCOUNT_CREATED,
            ).exists()
        )

    def test_ca_13_detail_and_tabs_render(self):
        detail = self.client.get(reverse("panel_student_detail", args=[self.ana.pk]))
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, "Cuenta")
        self.assertContains(detail, "Perfil")

        routine = self.client.get(reverse("panel_student_routine", args=[self.ana.pk]))
        self.assertEqual(routine.status_code, 200)
        self.assertTemplateUsed(routine, "accounts/student_routine.html")

        history = self.client.get(reverse("panel_student_history", args=[self.ana.pk]))
        self.assertEqual(history.status_code, 200)
        self.assertTemplateUsed(history, "accounts/student_history.html")

        payments = self.client.get(
            reverse("panel_student_payments", args=[self.ana.pk])
        )
        self.assertEqual(payments.status_code, 200)
        self.assertContains(payments, "próximamente")

    def test_ca_14_student_cannot_read_another_students_file(self):
        self.client.force_login(self.ana)

        for url in (
            reverse("panel_student_detail", args=[self.bruno.pk]),
            reverse("panel_student_routine", args=[self.bruno.pk]),
            reverse("panel_student_history", args=[self.bruno.pk]),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)


class RF03CatalogUAT(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_admin()
        cls.ana = make_student()
        cls.squat = make_exercise("Sentadilla", description="Piernas")
        cls.press = make_exercise("Press banca", active=False)
        cls.curl = make_exercise("Curl mancuerna", active=False)

    def setUp(self):
        self.client.force_login(self.admin)

    def test_ca_15_list_shows_all_and_searches_by_name(self):
        response = self.client.get(reverse("catalog:exercise_list"))
        self.assertContains(response, "Sentadilla")
        self.assertContains(response, "Press banca")
        self.assertContains(response, "Inactivo")

        filtered = self.client.get(
            reverse("catalog:exercise_list"),
            {"q": "SENTA"},
        )
        self.assertContains(filtered, "Sentadilla")
        self.assertNotContains(filtered, "Press banca")

    def test_ca_16_create_requires_name_and_defaults_to_active(self):
        invalid = self.client.post(
            reverse("catalog:exercise_create"),
            {"name": "", "description": "Sin nombre"},
        )
        self.assertContains(invalid, "El nombre del ejercicio es obligatorio.")

        created = self.client.post(
            reverse("catalog:exercise_create"),
            {"name": "Peso muerto", "description": "Espalda"},
        )
        self.assertRedirects(created, reverse("catalog:exercise_list"))
        exercise = Exercise.objects.get(name="Peso muerto")
        self.assertTrue(exercise.is_active)

    def test_ca_17_edit_updates_fields_and_keeps_inactive_state(self):
        response = self.client.post(
            reverse("catalog:exercise_update", args=[self.squat.pk]),
            {"name": "Sentadilla goblet", "description": "Piernas"},
        )
        self.assertRedirects(response, reverse("catalog:exercise_list"))
        self.squat.refresh_from_db()
        self.assertEqual(self.squat.name, "Sentadilla goblet")
        self.assertTrue(self.squat.is_active)

        self.client.post(
            reverse("catalog:exercise_update", args=[self.press.pk]),
            {"name": "Press inclinado", "description": "Pecho"},
        )
        self.press.refresh_from_db()
        self.assertEqual(self.press.name, "Press inclinado")
        self.assertFalse(self.press.is_active)

    def test_ca_18_inactive_exercise_leaves_new_routines_but_stays_in_history(self):
        routine = Routine.objects.create(
            student=self.ana,
            created_by=self.ana,
            kind=Routine.Kind.SELF,
            is_current=True,
        )
        RoutineItem.objects.create(
            routine=routine,
            exercise=self.squat,
            sets=4,
            load="20 kg",
            order=1,
        )
        self.squat.deactivate()

        form = self.client.get(reverse("panel_student_routine", args=[self.ana.pk]))
        queryset = form.context["formset"].forms[0].fields["exercise"].queryset
        self.assertNotIn(self.squat, queryset)

        catalog = self.client.get(reverse("catalog:exercise_list"))
        self.assertContains(catalog, "Sentadilla")
        self.assertContains(catalog, "Inactivo")

        history = self.client.get(reverse("panel_student_history", args=[self.ana.pk]))
        self.assertContains(history, "Sentadilla")

    def test_ca_19_reactivated_exercise_returns_to_the_selector(self):
        self.squat.deactivate()
        self.squat.activate()

        response = self.client.get(reverse("panel_student_routine", args=[self.ana.pk]))
        queryset = response.context["formset"].forms[0].fields["exercise"].queryset
        self.assertIn(self.squat, queryset)

    def test_ca_20_current_inactive_exercise_stays_in_its_routine(self):
        routine = Routine.objects.create(
            student=self.ana,
            created_by=self.admin,
            kind=Routine.Kind.ASSIGNED,
            is_current=True,
        )
        RoutineItem.objects.create(
            routine=routine,
            exercise=self.press,
            sets=3,
            load="30 kg",
            order=1,
        )

        response = self.client.get(reverse("panel_student_routine", args=[self.ana.pk]))

        form = response.context["formset"].forms[0]
        self.assertIn(self.press, form.fields["exercise"].queryset)
        self.assertNotIn(self.curl, form.fields["exercise"].queryset)

    def test_ca_21_student_cannot_access_catalog_views(self):
        self.client.force_login(self.ana)

        self.assertEqual(
            self.client.get(reverse("catalog:exercise_list")).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                reverse("catalog:exercise_create"),
                {"name": "Remo"},
            ).status_code,
            403,
        )

    def test_ca_22_toggle_views_reject_get(self):
        for name in ("catalog:exercise_deactivate", "catalog:exercise_activate"):
            with self.subTest(name=name):
                response = self.client.get(reverse(name, args=[self.squat.pk]))
                self.assertEqual(response.status_code, 405)


class RF04AssignedRoutinesUAT(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_admin()
        cls.ana = make_student()
        cls.bruno = make_student("qa-bruno", first_name="Bruno", last_name="Díaz")
        cls.squat = make_exercise("Sentadilla")
        cls.row = make_exercise("Remo con barra")
        cls.current = Routine.objects.create(
            student=cls.ana,
            created_by=cls.admin,
            kind=Routine.Kind.ASSIGNED,
            notes="Fuerza base",
            is_current=True,
        )
        RoutineItem.objects.create(
            routine=cls.current,
            exercise=cls.squat,
            sets=4,
            load="20 kg",
            order=1,
        )

    def setUp(self):
        self.client.force_login(self.admin)
        self.url = reverse("panel_student_routine", args=[self.ana.pk])

    def test_ca_23_assignment_validates_items(self):
        empty = self.client.post(self.url, routine_post_data([]))
        self.assertContains(empty, "Agrega al menos un ejercicio a la rutina.")

        missing = self.client.post(
            self.url,
            routine_post_data([{"exercise": self.squat.pk, "sets": "", "load": ""}]),
        )
        self.assertContains(missing, "Las series son obligatorias.")
        self.assertContains(missing, "La carga es obligatoria.")

        valid = self.client.post(
            self.url,
            routine_post_data(
                [{"exercise": self.row.pk, "sets": 3, "load": "15 kg"}],
                notes="Nueva versión",
            ),
        )
        self.assertRedirects(valid, self.url)

    def test_ca_24_new_version_replaces_and_deprecates_the_previous(self):
        response = self.client.post(
            self.url,
            routine_post_data(
                [{"exercise": self.row.pk, "sets": 5, "load": "30 kg"}],
                notes="Versión 2",
            ),
        )
        self.assertRedirects(response, self.url)

        self.current.refresh_from_db()
        self.assertFalse(self.current.is_current)
        new = Routine.objects.get(
            student=self.ana,
            kind=Routine.Kind.ASSIGNED,
            is_current=True,
        )
        self.assertEqual(new.replaces, self.current)
        self.assertEqual(new.notes, "Versión 2")

    def test_ca_25_student_sees_the_current_assigned_routine(self):
        self.client.force_login(self.ana)

        response = self.client.get(reverse("student_routine"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Sentadilla")
        self.assertContains(response, "4 series")
        self.assertContains(response, "20 kg")
        self.assertContains(response, "Fuerza base")

    def test_ca_26_student_without_routine_gets_an_empty_state(self):
        self.client.force_login(self.bruno)

        response = self.client.get(reverse("student_routine"))

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.context["routine"])
        self.assertContains(response, "Aún no tienes una rutina asignada")

    def test_ca_27_history_is_kept_and_only_current_is_shown_to_the_student(self):
        older = Routine.objects.create(
            student=self.ana,
            created_by=self.admin,
            kind=Routine.Kind.ASSIGNED,
            is_current=False,
        )
        RoutineItem.objects.create(
            routine=older,
            exercise=self.row,
            sets=2,
            load="10 kg",
            order=1,
        )
        self.current.replaces = older
        self.current.save(update_fields=["replaces"])

        self.client.force_login(self.ana)
        response = self.client.get(reverse("student_routine"))

        self.assertContains(response, "Sentadilla")
        self.assertNotContains(response, "Remo con barra")
        self.assertEqual(
            Routine.objects.filter(
                student=self.ana,
                kind=Routine.Kind.ASSIGNED,
            ).count(),
            2,
        )

    def test_ca_28_student_cannot_assign_routines(self):
        self.client.force_login(self.ana)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)


class RF05OwnRoutineUAT(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_admin()
        cls.ana = make_student()
        cls.bruno = make_student("qa-bruno", first_name="Bruno", last_name="Díaz")
        cls.squat = make_exercise("Sentadilla")
        cls.row = make_exercise("Remo con barra")
        cls.assigned = Routine.objects.create(
            student=cls.ana,
            created_by=cls.admin,
            kind=Routine.Kind.ASSIGNED,
            is_current=True,
        )
        RoutineItem.objects.create(
            routine=cls.assigned,
            exercise=cls.squat,
            sets=4,
            load="20 kg",
            order=1,
        )

    def setUp(self):
        self.url = reverse("student_routine_build")

    def test_ca_29_student_can_open_the_builder(self):
        self.client.force_login(self.ana)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "student/routine_build.html")

    def test_ca_30_saving_creates_versions_and_logs_activity(self):
        self.client.force_login(self.ana)

        self.client.post(
            self.url,
            routine_post_data(
                [{"exercise": self.squat.pk, "sets": 3, "load": "10 kg"}],
            ),
        )
        first = Routine.objects.get(
            student=self.ana,
            kind=Routine.Kind.SELF,
            is_current=True,
        )
        self.client.post(
            self.url,
            routine_post_data(
                [{"exercise": self.row.pk, "sets": 4, "load": "20 kg"}],
            ),
        )

        first.refresh_from_db()
        current = Routine.objects.get(
            student=self.ana,
            kind=Routine.Kind.SELF,
            is_current=True,
        )
        self.assertFalse(first.is_current)
        self.assertEqual(current.replaces, first)
        self.assertEqual(
            StudentActivityLog.objects.filter(
                student=self.ana,
                action_type=StudentActivityLog.ActionType.ROUTINE_SELF_CREATED,
            ).count(),
            2,
        )

    def test_ca_31_builder_only_accepts_active_exercises_and_required_fields(self):
        self.client.force_login(self.ana)
        inactive = make_exercise("Press banca", active=False)

        rejected = self.client.post(
            self.url,
            routine_post_data([{"exercise": inactive.pk, "sets": 3, "load": "30 kg"}]),
        )
        self.assertContains(rejected, "Selecciona un ejercicio activo.")

        missing = self.client.post(
            self.url,
            routine_post_data([{"exercise": self.squat.pk, "sets": "", "load": ""}]),
        )
        self.assertContains(missing, "Las series son obligatorias.")
        self.assertContains(missing, "La carga es obligatoria.")

        empty = self.client.post(self.url, routine_post_data([]))
        self.assertContains(empty, "Agrega al menos un ejercicio a la rutina.")

    def test_ca_32_admin_history_keeps_own_routine_versions(self):
        self.client.force_login(self.ana)
        self.client.post(
            self.url,
            routine_post_data(
                [{"exercise": self.squat.pk, "sets": 3, "load": "10 kg"}]
            ),
        )
        self.client.post(
            self.url,
            routine_post_data([{"exercise": self.row.pk, "sets": 4, "load": "20 kg"}]),
        )

        self.client.force_login(self.admin)
        history = self.client.get(reverse("panel_student_history", args=[self.ana.pk]))

        self.assertContains(history, "Sentadilla")
        self.assertContains(history, "Remo con barra")
        self.assertContains(history, "Vigente")
        self.assertContains(history, "Histórica")

    def test_ca_33_own_routine_does_not_touch_the_assigned_one(self):
        self.client.force_login(self.ana)
        self.client.post(
            self.url,
            routine_post_data([{"exercise": self.row.pk, "sets": 4, "load": "20 kg"}]),
        )

        self.assigned.refresh_from_db()
        self.assertTrue(self.assigned.is_current)
        self.assertEqual(self.assigned.items.get().exercise, self.squat)

        page = self.client.get(reverse("student_routine"))
        self.assertContains(page, "Sentadilla")
        self.assertNotContains(page, "Remo con barra")

    def test_ca_34_another_students_own_routine_is_not_visible(self):
        other = Routine.objects.create(
            student=self.bruno,
            created_by=self.bruno,
            kind=Routine.Kind.SELF,
            is_current=True,
        )
        RoutineItem.objects.create(
            routine=other,
            exercise=self.row,
            sets=4,
            load="99 kg",
            order=1,
        )

        self.client.force_login(self.ana)
        page = self.client.get(reverse("student_routine"))
        builder = self.client.get(self.url)

        self.assertNotContains(page, "99 kg")
        self.assertNotContains(builder, "99 kg")
        self.assertEqual(reverse("student_routine"), "/mi/routine/")
        self.assertEqual(reverse("student_routine_build"), "/mi/armar-rutina/")


class RF06SchedulesUAT(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_admin()
        cls.ana = make_student()
        cls.today_block = make_block(cls.admin, days=0, start=time(9, 0))
        cls.tomorrow_block = make_block(cls.admin, days=1, start=time(11, 0))
        cls.reserved_block = make_block(cls.admin, days=1, start=time(13, 0))
        cls.closed_block = make_block(
            cls.admin,
            days=1,
            start=time(15, 0),
            is_open=False,
        )
        cls.past_block = make_block(cls.admin, days=-1, start=time(9, 0))
        Reservation.objects.create(student=cls.ana, block=cls.reserved_block)

    def setUp(self):
        self.client.force_login(self.admin)

    def test_ca_35_list_groups_upcoming_blocks_only(self):
        response = self.client.get(reverse("scheduling:time_block_list"))

        self.assertEqual(response.status_code, 200)
        dates = [group["date"] for group in response.context["grouped_blocks"]]
        self.assertIn(timezone.localdate(), dates)
        self.assertIn(timezone.localdate() + timedelta(days=1), dates)
        self.assertNotIn(self.past_block.date, dates)

    def test_ca_36_create_validates_fields_and_defaults_capacity(self):
        empty = self.client.post(
            reverse("scheduling:time_block_create"),
            {"date": "", "start_time": "", "end_time": "", "capacity": ""},
        )
        for field in ("date", "start_time", "end_time"):
            with self.subTest(field=field):
                self.assertIn(field, empty.context["form"].errors)

        zero = self.client.post(
            reverse("scheduling:time_block_create"),
            {
                "date": "2026-12-20",
                "start_time": "09:00",
                "end_time": "10:00",
                "capacity": "0",
            },
        )
        self.assertIn("capacity", zero.context["form"].errors)

        created = self.client.post(
            reverse("scheduling:time_block_create"),
            {
                "date": "2026-12-20",
                "start_time": "09:00",
                "end_time": "10:00",
            },
        )
        self.assertRedirects(created, reverse("scheduling:time_block_list"))
        self.assertEqual(TimeBlock.objects.get(date="2026-12-20").capacity, 6)

    def test_ca_37_end_time_must_be_after_start_time(self):
        for end in ("09:00", "08:00"):
            with self.subTest(end=end):
                response = self.client.post(
                    reverse("scheduling:time_block_create"),
                    {
                        "date": "2026-12-21",
                        "start_time": "09:00",
                        "end_time": end,
                        "capacity": "6",
                    },
                )
                self.assertContains(
                    response,
                    "La hora de término debe ser posterior a la hora de inicio.",
                )
                self.assertFalse(TimeBlock.objects.filter(date="2026-12-21").exists())

    def test_ca_38_editing_preserves_reservations(self):
        response = self.client.post(
            reverse("scheduling:time_block_update", args=[self.reserved_block.pk]),
            {
                "date": self.reserved_block.date.isoformat(),
                "start_time": "13:30",
                "end_time": "14:30",
                "capacity": "8",
            },
        )

        self.assertRedirects(response, reverse("scheduling:time_block_list"))
        self.reserved_block.refresh_from_db()
        self.assertEqual(self.reserved_block.capacity, 8)
        self.assertEqual(self.reserved_block.reservations.count(), 1)

    def test_ca_39_close_warns_and_closes(self):
        warning = self.client.get(
            reverse("scheduling:time_block_close", args=[self.reserved_block.pk])
        )
        self.assertContains(
            warning,
            "Si lo cierras, estos alumnos se verán afectados:",
        )
        self.assertContains(warning, "Ana Pérez")

        closed = self.client.post(
            reverse("scheduling:time_block_close", args=[self.reserved_block.pk])
        )
        self.assertRedirects(closed, reverse("scheduling:time_block_list"))
        self.reserved_block.refresh_from_db()
        self.assertFalse(self.reserved_block.is_open)

    def test_ca_40_reopening_makes_the_block_bookable_again(self):
        response = self.client.post(
            reverse("scheduling:time_block_reopen", args=[self.closed_block.pk])
        )
        self.assertRedirects(response, reverse("scheduling:time_block_list"))
        self.closed_block.refresh_from_db()
        self.assertTrue(self.closed_block.is_open)

        self.client.force_login(self.ana)
        page = self.client.get(reverse("student_reservations"))
        self.assertContains(page, "15:00")

    def test_ca_41_student_cannot_manage_schedules(self):
        self.client.force_login(self.ana)

        self.assertEqual(
            self.client.get(reverse("scheduling:time_block_list")).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                reverse("scheduling:time_block_create"),
                {
                    "date": "2026-12-22",
                    "start_time": "09:00",
                    "end_time": "10:00",
                },
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                reverse("scheduling:time_block_close", args=[self.today_block.pk])
            ).status_code,
            403,
        )


class RF07BookingsUAT(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_admin()
        cls.ana = make_student()
        cls.bruno = make_student("qa-bruno", first_name="Bruno", last_name="Díaz")
        cls.open_block = make_block(cls.admin, days=1, start=time(9, 0), capacity=2)
        cls.closed_block = make_block(
            cls.admin,
            days=1,
            start=time(8, 0),
            is_open=False,
        )
        cls.past_block = make_block(cls.admin, days=-1, start=time(7, 0))

    def setUp(self):
        self.client.force_login(self.ana)

    def test_ca_42_list_shows_open_upcoming_blocks_with_spots_and_state(self):
        Reservation.objects.create(student=self.bruno, block=self.open_block)

        response = self.client.get(reverse("student_reservations"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "1 de 2 cupos disponibles")
        self.assertNotContains(response, "08:00")
        self.assertNotContains(response, "07:00")

    def test_ca_43_booking_creates_a_reservation_and_takes_a_spot(self):
        response = self.client.post(
            reverse("student_book_block", args=[self.open_block.pk])
        )

        self.assertRedirects(response, reverse("student_reservations"))
        self.assertEqual(self.open_block.spots_left, 1)
        self.assertTrue(
            Reservation.objects.filter(
                student=self.ana,
                block=self.open_block,
                cancelled_at__isnull=True,
            ).exists()
        )

    def test_ca_44_double_booking_is_rejected(self):
        Reservation.objects.create(student=self.ana, block=self.open_block)

        response = self.client.post(
            reverse("student_book_block", args=[self.open_block.pk]),
            follow=True,
        )

        self.assertContains(response, "Ya tienes una reserva en este bloque.")
        self.assertEqual(
            Reservation.objects.filter(
                student=self.ana,
                block=self.open_block,
                cancelled_at__isnull=True,
            ).count(),
            1,
        )

    def test_ca_45_full_block_is_rejected(self):
        block = make_block(self.admin, days=1, start=time(10, 0), capacity=1)
        Reservation.objects.create(student=self.bruno, block=block)

        response = self.client.post(
            reverse("student_book_block", args=[block.pk]),
            follow=True,
        )

        self.assertContains(response, "Sin disponibilidad para este horario.")
        self.assertFalse(
            Reservation.objects.filter(student=self.ana, block=block).exists()
        )

    def test_ca_46_closed_block_is_rejected(self):
        response = self.client.post(
            reverse("student_book_block", args=[self.closed_block.pk]),
            follow=True,
        )

        self.assertContains(response, "Este bloque ya está cerrado.")
        self.assertFalse(
            Reservation.objects.filter(
                student=self.ana,
                block=self.closed_block,
            ).exists()
        )

    def test_ca_47_cancelling_frees_the_spot_and_allows_rebooking(self):
        first = self.client.post(
            reverse("student_book_block", args=[self.open_block.pk])
        )
        self.assertRedirects(first, reverse("student_reservations"))
        reservation = Reservation.objects.get(
            student=self.ana,
            block=self.open_block,
            cancelled_at__isnull=True,
        )

        cancel = self.client.post(
            reverse("student_cancel_reservation", args=[self.open_block.pk])
        )
        self.assertRedirects(cancel, reverse("student_reservations"))
        reservation.refresh_from_db()
        self.assertIsNotNone(reservation.cancelled_at)
        self.assertEqual(self.open_block.spots_left, 2)

        again = self.client.post(
            reverse("student_book_block", args=[self.open_block.pk])
        )
        self.assertRedirects(again, reverse("student_reservations"))
        self.assertTrue(
            Reservation.objects.filter(
                student=self.ana,
                block=self.open_block,
                cancelled_at__isnull=True,
            ).exists()
        )

    def test_ca_48_cancel_without_a_reservation_shows_an_error(self):
        response = self.client.post(
            reverse("student_cancel_reservation", args=[self.open_block.pk]),
            follow=True,
        )

        self.assertContains(
            response,
            "No tienes una reserva activa en este bloque.",
        )

    def test_ca_49_htmx_returns_a_partial_and_plain_post_redirects(self):
        htmx = self.client.post(
            reverse("student_book_block", args=[self.open_block.pk]),
            HTTP_HX_REQUEST="true",
        )
        self.assertEqual(htmx.status_code, 200)
        self.assertTemplateUsed(htmx, "student/_time_block_card.html")
        self.assertNotContains(htmx, "<html")

        self.client.post(
            reverse("student_cancel_reservation", args=[self.open_block.pk]),
            HTTP_HX_REQUEST="true",
        )
        plain = self.client.post(
            reverse("student_book_block", args=[self.open_block.pk])
        )
        self.assertRedirects(plain, reverse("student_reservations"))

    def test_ca_50_booking_endpoints_require_post_and_csrf(self):
        get_response = self.client.get(
            reverse("student_book_block", args=[self.open_block.pk])
        )
        self.assertEqual(get_response.status_code, 405)

        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.ana)
        csrf_response = csrf_client.post(
            reverse("student_book_block", args=[self.open_block.pk])
        )
        self.assertEqual(csrf_response.status_code, 403)
        self.assertFalse(
            Reservation.objects.filter(
                student=self.ana,
                block=self.open_block,
            ).exists()
        )

    def test_ca_51_another_students_reservation_is_protected(self):
        Reservation.objects.create(student=self.bruno, block=self.open_block)

        response = self.client.post(
            reverse("student_cancel_reservation", args=[self.open_block.pk]),
            follow=True,
        )

        self.assertContains(
            response,
            "No tienes una reserva activa en este bloque.",
        )
        self.assertTrue(
            Reservation.objects.filter(
                student=self.bruno,
                block=self.open_block,
                cancelled_at__isnull=True,
            ).exists()
        )
        page = self.client.get(reverse("student_reservations"))
        self.assertNotContains(page, "Cancelar reserva")

    def test_ca_52_concurrency_is_documented_as_not_applicable_on_sqlite(self):
        if connection.vendor == "sqlite":
            # select_for_update() is a no-op here: the threaded concurrency
            # test is skipped by @skipUnlessDBFeature("has_select_for_update").
            self.assertFalse(connection.features.has_select_for_update)
        else:
            self.assertTrue(connection.features.has_select_for_update)


class RF08AIChatUAT(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_admin()
        cls.ana = make_student()
        cls.squat = make_exercise("Sentadilla")
        cls.press = make_exercise("Press banca", active=False)

    def setUp(self):
        self.client.force_login(self.ana)

    def test_ca_53_builder_exposes_the_floating_assistant(self):
        response = self.client.get(reverse("student_routine_build"))

        self.assertContains(response, "ai-chat-fab")
        self.assertContains(response, 'data-bs-target="#ai-chat-offcanvas"')
        self.assertContains(
            response,
            f'hx-post="{reverse("student_ai_chat")}"',
        )
        self.assertContains(response, 'hx-target="#chat-history"')
        self.assertContains(response, "Pedir recomendación")

    def test_ca_54_only_students_can_use_the_chat(self):
        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.post(
                reverse("student_ai_chat"),
                {"message": "Hola"},
            ).status_code,
            403,
        )

        self.client.logout()
        anonymous = self.client.post(
            reverse("student_ai_chat"),
            {"message": "Hola"},
        )
        self.assertEqual(anonymous.status_code, 302)

    @patch("routines.views.get_ai_routine_advice")
    def test_ca_55_empty_query_does_not_call_the_service(self, mock_advice):
        response = self.client.post(
            reverse("student_ai_chat"),
            {"message": "   "},
        )

        self.assertContains(response, "Escribe una consulta para el asistente.")
        mock_advice.assert_not_called()

    @override_settings(DEEPSEEK_API_KEY="qa-fake-key")
    @patch("routines.services.OpenAI")
    def test_ca_56_prompt_contains_profile_and_only_active_exercises(self, mock_openai):
        mock_openai.return_value.chat.completions.create.return_value = completion(
            "Entrena con sentadilla."
        )

        response = self.client.post(
            reverse("student_ai_chat"),
            {"message": "Quiero ganar fuerza"},
        )
        self.assertEqual(response.status_code, 200)

        prompt = mock_openai.return_value.chat.completions.create.call_args.kwargs[
            "messages"
        ][0]["content"]
        self.assertIn("objetivo: Ganar fuerza", prompt)
        self.assertIn("lesiones: Molestia de rodilla", prompt)
        self.assertIn("Sentadilla", prompt)
        self.assertNotIn("Press banca", prompt)
        self.assertIn("español de Chile", prompt)

    @override_settings(DEEPSEEK_API_KEY="qa-fake-key")
    @patch("routines.services.OpenAI")
    def test_ca_57_markdown_response_is_rendered_as_html(self, mock_openai):
        mock_openai.return_value.chat.completions.create.return_value = completion(
            "**Fuerza**\n\n- Sentadilla"
        )

        response = self.client.post(
            reverse("student_ai_chat"),
            {"message": "Quiero ganar fuerza"},
        )

        self.assertContains(response, "<strong>Fuerza</strong>")
        self.assertContains(response, "<li>Sentadilla</li>")
        self.assertNotContains(response, "**Fuerza**")

    @override_settings(DEEPSEEK_API_KEY="")
    @patch("routines.services.OpenAI")
    def test_ca_58_missing_key_shows_a_configuration_notice(self, mock_openai):
        response = self.client.post(
            reverse("student_ai_chat"),
            {"message": "Quiero una rutina"},
        )

        self.assertContains(
            response,
            "El asistente no está configurado. Avisa a tu profesor.",
        )
        mock_openai.assert_not_called()

    @override_settings(DEEPSEEK_API_KEY="qa-fake-key")
    @patch("routines.services.OpenAI")
    def test_ca_59_api_failure_is_handled_in_spanish(self, mock_openai):
        mock_openai.return_value.chat.completions.create.side_effect = OpenAIError(
            "simulated outage"
        )

        response = self.client.post(
            reverse("student_ai_chat"),
            {"message": "Quiero una rutina"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "No pudimos obtener una respuesta del asistente. Intenta nuevamente.",
        )

    @override_settings(DEEPSEEK_API_KEY="qa-fake-key")
    @patch("routines.services.OpenAI")
    def test_ca_60_chat_does_not_create_or_save_routines(self, mock_openai):
        mock_openai.return_value.chat.completions.create.return_value = completion(
            "Prueba sentadilla."
        )
        routines_before = Routine.objects.count()

        self.client.post(
            reverse("student_ai_chat"),
            {"message": "Quiero una rutina"},
        )

        self.assertEqual(Routine.objects.count(), routines_before)

    @override_settings(DEEPSEEK_API_KEY="qa-fake-key")
    @patch("routines.services.OpenAI")
    def test_ca_61_recommendation_stays_inside_the_active_catalog(self, mock_openai):
        mock_openai.return_value.chat.completions.create.return_value = completion(
            "Te recomiendo **sentadilla** para ganar fuerza."
        )

        response = self.client.post(
            reverse("student_ai_chat"),
            {"message": "Tengo molestia de rodilla, ¿qué hago?"},
        )

        self.assertContains(response, "sentadilla")
        self.assertNotContains(response, "Press banca")
        prompt = mock_openai.return_value.chat.completions.create.call_args.kwargs[
            "messages"
        ][0]["content"]
        self.assertIn("Solo puedes recomendar ejercicios", prompt)
        self.assertNotIn("Press banca", prompt)
