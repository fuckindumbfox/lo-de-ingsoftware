from django import forms
from django.contrib.auth.forms import AuthenticationForm


class SpanishAuthenticationForm(AuthenticationForm):
    username = forms.CharField(
        label="Usuario",
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "autofocus": True,
                "autocomplete": "username",
            }
        ),
    )
    password = forms.CharField(
        label="Contraseña",
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control",
                "autocomplete": "current-password",
            }
        ),
    )


class StudentCreateForm(forms.Form):
    first_name = forms.CharField(
        label="Nombre completo",
        max_length=150,
        error_messages={
            "required": "El nombre del alumno es obligatorio.",
        },
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "autofocus": True,
                "placeholder": "Ej. Ana Pérez",
            }
        ),
    )
    phone = forms.CharField(
        label="Teléfono",
        max_length=30,
        required=False,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "+56 9 1234 5678",
            }
        ),
    )
    weight_kg = forms.DecimalField(
        label="Peso (kg)",
        max_digits=5,
        decimal_places=2,
        min_value=0,
        required=False,
        widget=forms.NumberInput(
            attrs={
                "class": "form-control",
                "step": "0.01",
                "placeholder": "Ej. 72.50",
            }
        ),
    )
    height_cm = forms.IntegerField(
        label="Altura (cm)",
        min_value=1,
        max_value=300,
        required=False,
        widget=forms.NumberInput(
            attrs={
                "class": "form-control",
                "placeholder": "Ej. 170",
            }
        ),
    )
    goal = forms.CharField(
        label="Objetivo",
        max_length=255,
        required=False,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Ej. Ganar fuerza",
            }
        ),
    )
    injuries = forms.CharField(
        label="Lesiones",
        required=False,
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 3,
                "placeholder": "Lesiones o molestias a considerar",
            }
        ),
    )
