from django.test import TestCase
from django.urls import reverse

from accounts.models import User

from .models import Exercise


class ExerciseManagerTests(TestCase):
    def test_active_returns_only_active_exercises(self):
        active = Exercise.objects.create(name="Sentadilla")
        inactive = Exercise.objects.create(name="Press banca", is_active=False)

        active_ids = set(Exercise.objects.active().values_list("id", flat=True))

        self.assertEqual(active_ids, {active.id})
        self.assertNotIn(inactive.id, active_ids)

    def test_new_exercise_is_active_by_default(self):
        exercise = Exercise.objects.create(name="Peso muerto")

        self.assertTrue(exercise.is_active)

    def test_activate_and_deactivate_methods(self):
        exercise = Exercise.objects.create(name="Remo")

        exercise.deactivate()
        exercise.refresh_from_db()
        self.assertFalse(exercise.is_active)

        exercise.activate()
        exercise.refresh_from_db()
        self.assertTrue(exercise.is_active)


class ExerciseCatalogViewTests(TestCase):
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
        cls.active_exercise = Exercise.objects.create(
            name="Sentadilla",
            description="Trabajo de piernas",
        )
        cls.inactive_exercise = Exercise.objects.create(
            name="Press banca",
            description="Trabajo de pecho",
            is_active=False,
        )

    def setUp(self):
        self.client.force_login(self.admin)

    def test_list_is_served_under_panel_catalogo(self):
        self.assertEqual(reverse("catalog:exercise_list"), "/panel/catalogo/")

    def test_list_shows_all_exercises_and_marks_inactive_ones(self):
        response = self.client.get(reverse("catalog:exercise_list"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "catalog/exercise_list.html")
        self.assertContains(response, "Sentadilla")
        self.assertContains(response, "Press banca")
        self.assertContains(response, "exercise-inactive")
        self.assertContains(response, "Inactivo")

    def test_search_filters_by_name_case_insensitively(self):
        response = self.client.get(
            reverse("catalog:exercise_list"),
            {"q": "SENTA"},
        )

        self.assertContains(response, "Sentadilla")
        self.assertNotContains(response, "Press banca")

    def test_search_accepts_post_fallback(self):
        response = self.client.post(
            reverse("catalog:exercise_list"),
            {"q": "press"},
        )

        self.assertContains(response, "Press banca")
        self.assertNotContains(response, "Sentadilla")

    def test_search_without_results_shows_spanish_message(self):
        response = self.client.get(
            reverse("catalog:exercise_list"),
            {"q": "natación"},
        )

        self.assertContains(
            response,
            "No se encontraron ejercicios con ese nombre.",
        )

    def test_htmx_search_returns_only_the_list_partial(self):
        response = self.client.get(
            reverse("catalog:exercise_list"),
            {"q": "senta"},
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "catalog/_exercise_list.html")
        self.assertTemplateNotUsed(response, "base.html")
        self.assertContains(response, 'id="exercise-list"')

    def test_list_paginates_and_htmx_links_target_the_partial(self):
        Exercise.objects.bulk_create(
            [Exercise(name=f"Ejercicio {index:02d}") for index in range(1, 31)]
        )

        first_page = self.client.get(reverse("catalog:exercise_list"))
        self.assertEqual(len(first_page.context["exercises"]), 25)
        self.assertEqual(first_page.context["page_obj"].number, 1)
        self.assertContains(first_page, "Mostrando 1 a 25 de 32 registros")

        second_page = self.client.get(
            reverse("catalog:exercise_list"),
            {"page": 2},
        )
        self.assertEqual(len(second_page.context["exercises"]), 7)

        htmx_partial = self.client.get(
            reverse("catalog:exercise_list"),
            {"page": 2},
            HTTP_HX_REQUEST="true",
        )
        self.assertTemplateUsed(htmx_partial, "catalog/_exercise_list.html")
        self.assertTemplateNotUsed(htmx_partial, "base.html")
        self.assertContains(htmx_partial, 'hx-target="#exercise-list"')
        self.assertNotContains(htmx_partial, "??")
        self.assertContains(htmx_partial, "Siguiente")

    def test_create_requires_a_name(self):
        response = self.client.post(
            reverse("catalog:exercise_create"),
            {"name": "", "description": "Sin nombre"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "El nombre del ejercicio es obligatorio.")
        self.assertFalse(Exercise.objects.filter(name="").exists())

    def test_create_saves_an_active_exercise(self):
        response = self.client.post(
            reverse("catalog:exercise_create"),
            {"name": "Remo con barra", "description": "Trabajo de espalda"},
        )

        self.assertRedirects(response, reverse("catalog:exercise_list"))
        exercise = Exercise.objects.get(name="Remo con barra")
        self.assertTrue(exercise.is_active)
        self.assertEqual(exercise.description, "Trabajo de espalda")

    def test_edit_updates_an_exercise(self):
        response = self.client.post(
            reverse(
                "catalog:exercise_update",
                args=[self.active_exercise.pk],
            ),
            {"name": "Sentadilla goblet", "description": "Piernas"},
        )

        self.assertRedirects(response, reverse("catalog:exercise_list"))
        self.active_exercise.refresh_from_db()
        self.assertEqual(self.active_exercise.name, "Sentadilla goblet")

    def test_edit_requires_a_name_and_keeps_previous_value(self):
        response = self.client.post(
            reverse(
                "catalog:exercise_update",
                args=[self.active_exercise.pk],
            ),
            {"name": "", "description": "Piernas"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "El nombre del ejercicio es obligatorio.")
        self.active_exercise.refresh_from_db()
        self.assertEqual(self.active_exercise.name, "Sentadilla")

    def test_deactivate_view(self):
        response = self.client.post(
            reverse(
                "catalog:exercise_deactivate",
                args=[self.active_exercise.pk],
            ),
        )

        self.assertRedirects(response, reverse("catalog:exercise_list"))
        self.active_exercise.refresh_from_db()
        self.assertFalse(self.active_exercise.is_active)

    def test_activate_view(self):
        response = self.client.post(
            reverse(
                "catalog:exercise_activate",
                args=[self.inactive_exercise.pk],
            ),
        )

        self.assertRedirects(response, reverse("catalog:exercise_list"))
        self.inactive_exercise.refresh_from_db()
        self.assertTrue(self.inactive_exercise.is_active)

    def test_toggle_views_only_accept_post(self):
        response = self.client.get(
            reverse(
                "catalog:exercise_deactivate",
                args=[self.active_exercise.pk],
            ),
        )

        self.assertEqual(response.status_code, 405)

    def test_students_cannot_access_catalog_views(self):
        self.client.force_login(self.student)

        response = self.client.get(reverse("catalog:exercise_list"))
        self.assertEqual(response.status_code, 403)

        response = self.client.post(
            reverse("catalog:exercise_create"),
            {"name": "Remo", "description": ""},
        )
        self.assertEqual(response.status_code, 403)

        response = self.client.post(
            reverse(
                "catalog:exercise_deactivate",
                args=[self.active_exercise.pk],
            ),
        )
        self.assertEqual(response.status_code, 403)
        self.active_exercise.refresh_from_db()
        self.assertTrue(self.active_exercise.is_active)

    def test_anonymous_users_are_sent_to_login(self):
        self.client.logout()

        response = self.client.get(reverse("catalog:exercise_list"))

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('catalog:exercise_list')}",
        )
