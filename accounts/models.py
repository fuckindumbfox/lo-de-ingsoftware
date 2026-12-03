from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "admin", "Administrador"
        STUDENT = "student", "Alumno"

    role = models.CharField(
        "rol",
        max_length=20,
        choices=Role.choices,
        default=Role.STUDENT,
    )
    phone = models.CharField("teléfono", max_length=30, blank=True)

    def __str__(self):
        return self.get_full_name() or self.username


class StudentProfile(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="student_profile",
        verbose_name="usuario",
    )
    weight_kg = models.DecimalField(
        "peso (kg)",
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
    )
    height_cm = models.PositiveIntegerField("altura (cm)", null=True, blank=True)
    goal = models.CharField("objetivo", max_length=255, blank=True)
    injuries = models.TextField("lesiones", blank=True)
    medical_notes = models.TextField("notas médicas", blank=True)

    class Meta:
        verbose_name = "perfil de alumno"
        verbose_name_plural = "perfiles de alumnos"

    def __str__(self):
        return f"Perfil de {self.user}"


class StudentActivityLog(models.Model):
    class ActionType(models.TextChoices):
        ACCOUNT_CREATED = "account_created", "Cuenta creada"
        ROUTINE_ASSIGNED = "routine_assigned", "Rutina asignada"
        ROUTINE_SELF_CREATED = "routine_self_created", "Rutina propia creada"
        BOOKING_CREATED = "booking_created", "Reserva creada"
        BOOKING_CANCELED = "booking_canceled", "Reserva cancelada"
        WORKOUT_LOGGED = "workout_logged", "Bitácora registrada"
        PROFILE_UPDATED = "profile_updated", "Perfil actualizado"

    BADGE_CLASSES = {
        ActionType.ACCOUNT_CREATED: "text-bg-primary",
        ActionType.ROUTINE_ASSIGNED: "text-bg-primary",
        ActionType.ROUTINE_SELF_CREATED: "text-bg-info",
        ActionType.BOOKING_CREATED: "text-bg-success",
        ActionType.BOOKING_CANCELED: "text-bg-warning",
        ActionType.WORKOUT_LOGGED: "text-bg-dark",
        ActionType.PROFILE_UPDATED: "text-bg-secondary",
    }

    student = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="activity_logs",
        verbose_name="alumno",
    )
    actor = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="activity_actions",
        verbose_name="realizado por",
    )
    action_type = models.CharField(
        "tipo de acción",
        max_length=32,
        choices=ActionType.choices,
    )
    description = models.CharField("descripción", max_length=255)
    created_at = models.DateTimeField("registrado el", auto_now_add=True)

    class Meta:
        verbose_name = "registro de actividad"
        verbose_name_plural = "registros de actividad"
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.student} - {self.get_action_type_display()}"

    @property
    def badge_class(self):
        return self.BADGE_CLASSES.get(self.action_type, "text-bg-secondary")

    @property
    def actor_label(self):
        if self.actor_id is None:
            return "Sistema"
        if self.actor.role == User.Role.ADMIN:
            return "Entrenador"
        return "Alumno"
