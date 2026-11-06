from django import forms

from .models import Exercise


class ExerciseForm(forms.ModelForm):
    class Meta:
        model = Exercise
        fields = ["name", "description"]
        labels = {
            "name": "Nombre",
            "description": "Descripción",
        }
        widgets = {
            "name": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "autofocus": True,
                    "placeholder": "Ej. Sentadilla",
                }
            ),
            "description": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "Descripción opcional",
                }
            ),
        }
        error_messages = {
            "name": {
                "required": "El nombre del ejercicio es obligatorio.",
            },
        }
