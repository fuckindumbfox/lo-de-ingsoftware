"""URL configuration for the gym management project."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("panel/catalogo/", include("catalog.urls")),
    path("panel/horarios/", include("scheduling.urls")),
    path("", include("accounts.urls")),
]
