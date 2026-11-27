from django.contrib import admin

from .models import Routine, RoutineItem, WorkoutLog, WorkoutLogEntry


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


class WorkoutLogEntryInline(admin.TabularInline):
    model = WorkoutLogEntry
    extra = 0


@admin.register(WorkoutLog)
class WorkoutLogAdmin(admin.ModelAdmin):
    list_display = ("student", "date", "recorded_weight_kg")
    list_filter = ("date",)
    search_fields = (
        "student__username",
        "student__first_name",
        "student__last_name",
    )
    inlines = [WorkoutLogEntryInline]


@admin.register(WorkoutLogEntry)
class WorkoutLogEntryAdmin(admin.ModelAdmin):
    list_display = ("log", "display_name", "sets_reps", "load")
    search_fields = (
        "exercise__name",
        "custom_exercise_name",
        "log__student__username",
    )
