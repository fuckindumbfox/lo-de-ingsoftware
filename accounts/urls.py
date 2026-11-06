from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("", views.home_redirect, name="home"),
    path("login/", views.RoleBasedLoginView.as_view(), name="login"),
    path(
        "logout/",
        auth_views.LogoutView.as_view(next_page="login"),
        name="logout",
    ),
    path("panel/", views.PanelHomeView.as_view(), name="panel_home"),
    path(
        "panel/students/",
        views.panel_placeholder,
        {"section": "Alumnos"},
        name="panel_students",
    ),
    path(
        "panel/time-blocks/",
        views.panel_placeholder,
        {"section": "Horarios"},
        name="panel_time_blocks",
    ),
    path("mi/", views.StudentHomeView.as_view(), name="student_home"),
    path(
        "mi/routine/",
        views.student_placeholder,
        {"section": "Mi rutina"},
        name="student_routine",
    ),
    path(
        "mi/reservations/",
        views.student_placeholder,
        {"section": "Reservas"},
        name="student_reservations",
    ),
]
