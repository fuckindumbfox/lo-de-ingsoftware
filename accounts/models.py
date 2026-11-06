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
