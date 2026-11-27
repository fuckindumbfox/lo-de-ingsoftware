from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class Routine(models.Model):
    class Kind(models.TextChoices):
        ASSIGNED = "assigned", "Asignada"
        SELF = "self", "Propia"

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="routines",
        verbose_name="alumno",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_routines",
        verbose_name="creada por",
    )
    kind = models.CharField(
        "tipo",
        max_length=20,
        choices=Kind.choices,
        default=Kind.ASSIGNED,
    )
    date_created = models.DateTimeField("fecha de creación", auto_now_add=True)
    notes = models.TextField("notas", blank=True)
    is_current = models.BooleanField("vigente", default=True)
    replaces = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        related_name="replaced_by",
        null=True,
        blank=True,
        verbose_name="reemplaza a",
    )

    class Meta:
        verbose_name = "rutina"
        verbose_name_plural = "rutinas"
        ordering = ["-date_created"]

    def __str__(self):
        return f"Rutina de {self.student} ({self.get_kind_display()})"


class RoutineItem(models.Model):
    routine = models.ForeignKey(
        Routine,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name="rutina",
    )
    exercise = models.ForeignKey(
        "catalog.Exercise",
        on_delete=models.PROTECT,
        related_name="routine_items",
        verbose_name="ejercicio",
    )
    sets = models.PositiveIntegerField("series")
    load = models.CharField("carga", max_length=50)
    order = models.PositiveIntegerField("orden", default=0)

    class Meta:
        verbose_name = "ejercicio de rutina"
        verbose_name_plural = "ejercicios de rutina"
        ordering = ["order", "id"]

    def __str__(self):
        return f"{self.exercise} - {self.sets} x {self.load}"


class WorkoutLog(models.Model):
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="workout_logs",
        verbose_name="alumno",
    )
    date = models.DateField("fecha", default=timezone.localdate)
    recorded_weight_kg = models.DecimalField(
        "peso registrado (kg)",
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
    )
    notes = models.TextField("notas", blank=True)

    class Meta:
        verbose_name = "bitácora"
        verbose_name_plural = "bitácoras"
        ordering = ["-date", "-id"]

    def __str__(self):
        return f"Bitácora de {self.student} ({self.date})"


class WorkoutLogEntry(models.Model):
    log = models.ForeignKey(
        WorkoutLog,
        on_delete=models.CASCADE,
        related_name="entries",
        verbose_name="bitácora",
    )
    exercise = models.ForeignKey(
        "catalog.Exercise",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="workout_log_entries",
        verbose_name="ejercicio",
    )
    custom_exercise_name = models.CharField(
        "ejercicio personalizado",
        max_length=120,
        blank=True,
    )
    sets_reps = models.CharField("series x repeticiones", max_length=50)
    load = models.CharField("carga", max_length=50)

    class Meta:
        verbose_name = "ejercicio de bitácora"
        verbose_name_plural = "ejercicios de bitácora"
        ordering = ["id"]

    def clean(self):
        super().clean()
        if self.exercise_id is None and not self.custom_exercise_name.strip():
            raise ValidationError(
                {
                    "custom_exercise_name": (
                        "Indica un ejercicio del catálogo o escribe uno personalizado."
                    )
                }
            )

    def display_name(self):
        if self.exercise_id:
            return self.exercise.name
        return self.custom_exercise_name

    def __str__(self):
        return f"{self.display_name()} - {self.sets_reps} ({self.load})"
