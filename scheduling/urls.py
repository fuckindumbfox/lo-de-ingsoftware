from django.urls import path

from . import views

app_name = "scheduling"

urlpatterns = [
    path("", views.time_block_list, name="time_block_list"),
    path("nuevo/", views.time_block_create, name="time_block_create"),
    path(
        "<int:pk>/editar/",
        views.time_block_update,
        name="time_block_update",
    ),
    path("<int:pk>/cerrar/", views.time_block_close, name="time_block_close"),
    path(
        "<int:pk>/reabrir/",
        views.time_block_reopen,
        name="time_block_reopen",
    ),
]
