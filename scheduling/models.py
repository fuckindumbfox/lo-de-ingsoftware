from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


class TimeBlock(models.Model):
    date = models.DateField("fecha")
    start_time = models.TimeField("hora de inicio")
    end_time = models.TimeField("hora de término")
    capacity = models.PositiveIntegerField("capacidad", default=6)
    is_open = models.BooleanField("abierto", default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_time_blocks",
        verbose_name="creado por",
    )

    class Meta:
        verbose_name = "bloque horario"
        verbose_name_plural = "bloques horarios"
        ordering = ["date", "start_time"]

    def __str__(self):
        return f"{self.date} {self.start_time:%H:%M}-{self.end_time:%H:%M}"

    def clean(self):
        super().clean()
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValidationError(
                {
                    "end_time": (
                        "La hora de término debe ser posterior a la hora de inicio."
                    )
                }
            )

    def spots_taken(self):
        return self.reservations.filter(cancelled_at__isnull=True).count()

    @property
    def spots_left(self):
        taken = getattr(self, "taken", None)
        if taken is None:
            taken = self.spots_taken()
        return max(self.capacity - taken, 0)


class Reservation(models.Model):
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reservations",
        verbose_name="alumno",
    )
    block = models.ForeignKey(
        TimeBlock,
        on_delete=models.CASCADE,
        related_name="reservations",
        verbose_name="bloque horario",
    )
    created_at = models.DateTimeField("fecha de reserva", auto_now_add=True)
    cancelled_at = models.DateTimeField("fecha de cancelación", null=True, blank=True)

    class Meta:
        verbose_name = "reserva"
        verbose_name_plural = "reservas"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "block"],
                condition=Q(cancelled_at__isnull=True),
                name="unique_active_reservation_per_student_block",
            )
        ]

    def __str__(self):
        return f"{self.student} - {self.block}"
