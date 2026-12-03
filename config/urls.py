"""URL configuration for the gym management project."""

from django.contrib import admin
from django.urls import include, path

from . import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("sw.js", views.service_worker, name="service_worker"),
    path("offline/", views.offline, name="offline"),
    path("panel/catalogo/", include("catalog.urls")),
    path("panel/horarios/", include("scheduling.urls")),
    path("", include("accounts.urls")),
]
