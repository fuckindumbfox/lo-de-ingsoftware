from django.urls import path

from . import views

app_name = "catalog"

urlpatterns = [
    path("", views.exercise_list, name="exercise_list"),
    path("nuevo/", views.exercise_create, name="exercise_create"),
    path("<int:pk>/editar/", views.exercise_update, name="exercise_update"),
    path("<int:pk>/activar/", views.exercise_activate, name="exercise_activate"),
    path(
        "<int:pk>/desactivar/",
        views.exercise_deactivate,
        name="exercise_deactivate",
    ),
]
