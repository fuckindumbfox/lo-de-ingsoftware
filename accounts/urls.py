from django.contrib.auth import views as auth_views
from django.urls import path

from routines import views as routines_views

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
        "panel/alumnos/",
        views.panel_student_list,
        name="panel_student_list",
    ),
    path(
        "panel/alumnos/nuevo/",
        views.panel_student_create,
        name="panel_student_create",
    ),
    path(
        "panel/alumnos/<int:pk>/",
        views.panel_student_detail,
        name="panel_student_detail",
    ),
    path(
        "panel/alumnos/<int:pk>/rutina/",
        views.panel_student_routine,
        name="panel_student_routine",
    ),
    path(
        "panel/alumnos/<int:pk>/historial/",
        views.panel_student_history,
        name="panel_student_history",
    ),
    path(
        "panel/alumnos/<int:pk>/pagos/",
        views.panel_student_payments,
        name="panel_student_payments",
    ),
    path(
        "panel/alumnos/<int:pk>/bitacora/",
        routines_views.panel_student_logbook,
        name="panel_student_logbook",
    ),
    path(
        "panel/alumnos/<int:pk>/bitacora/nueva/",
        routines_views.panel_student_logbook_new,
        name="panel_student_logbook_new",
    ),
    path("mi/", views.StudentHomeView.as_view(), name="student_home"),
    path(
        "mi/routine/",
        views.student_routine,
        name="student_routine",
    ),
    path(
        "mi/armar-rutina/",
        views.student_routine_build,
        name="student_routine_build",
    ),
    path(
        "mi/routine/ai/",
        routines_views.ai_chat_view,
        name="student_ai_chat",
    ),
    path(
        "mi/reservas/",
        views.student_reservations,
        name="student_reservations",
    ),
    path(
        "mi/reservas/<int:pk>/reservar/",
        views.student_book_block,
        name="student_book_block",
    ),
    path(
        "mi/reservas/<int:pk>/cancelar/",
        views.student_cancel_reservation,
        name="student_cancel_reservation",
    ),
]
