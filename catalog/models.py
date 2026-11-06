from django.db import models


class ExerciseManager(models.Manager):
    def active(self):
        return self.filter(is_active=True)


class Exercise(models.Model):
    name = models.CharField("nombre", max_length=120)
    description = models.TextField("descripción", blank=True)
    is_active = models.BooleanField("activo", default=True)

    objects = ExerciseManager()

    class Meta:
        verbose_name = "ejercicio"
        verbose_name_plural = "ejercicios"
        ordering = ["name"]

    def __str__(self):
        return self.name

    def activate(self):
        self.is_active = True
        self.save(update_fields=["is_active"])

    def deactivate(self):
        self.is_active = False
        self.save(update_fields=["is_active"])
