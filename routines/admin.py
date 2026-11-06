from django.contrib import admin

from .models import Routine, RoutineItem


class RoutineItemInline(admin.TabularInline):
    model = RoutineItem
    extra = 1


@admin.register(Routine)
class RoutineAdmin(admin.ModelAdmin):
    list_display = (
        "student",
        "kind",
        "is_current",
        "date_created",
        "created_by",
        "replaces",
    )
    list_filter = ("kind", "is_current")
    search_fields = (
        "student__username",
        "student__first_name",
        "student__last_name",
    )
    inlines = [RoutineItemInline]


@admin.register(RoutineItem)
class RoutineItemAdmin(admin.ModelAdmin):
    list_display = ("routine", "exercise", "sets", "load", "order")
    list_filter = ("exercise",)
