from django.conf import settings
from django.db import models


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
