from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.password_validation import validate_password

from .models import User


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


class AdminCreateStudentForm(forms.Form):
    username = forms.CharField(
        label="Usuario",
        max_length=150,
        error_messages={
            "required": "El nombre de usuario es obligatorio.",
        },
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "autofocus": True,
                "autocomplete": "off",
                "placeholder": "Ej. ana-perez",
            }
        ),
    )
    first_name = forms.CharField(
        label="Nombre",
        max_length=150,
        error_messages={
            "required": "El nombre del alumno es obligatorio.",
        },
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Ej. Ana",
            }
        ),
    )
    last_name = forms.CharField(
        label="Apellido",
        max_length=150,
        error_messages={
            "required": "El apellido del alumno es obligatorio.",
        },
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Ej. Pérez",
            }
        ),
    )
    email = forms.EmailField(
        label="Correo electrónico",
        required=False,
        widget=forms.EmailInput(
            attrs={
                "class": "form-control",
                "placeholder": "Ej. ana@correo.cl",
            }
        ),
    )
    password = forms.CharField(
        label="Contraseña inicial",
        help_text="Mínimo 8 caracteres.",
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control",
                "autocomplete": "new-password",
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

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError(
                "Ya existe una cuenta con ese nombre de usuario."
            )
        return username

    def clean_password(self):
        password = self.cleaned_data["password"]
        validate_password(password)
        return password
