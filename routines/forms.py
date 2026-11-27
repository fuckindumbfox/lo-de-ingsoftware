from django import forms
from django.db.models import Q
from django.forms.models import BaseInlineFormSet, inlineformset_factory

from catalog.models import Exercise

from .models import Routine, RoutineItem, WorkoutLog, WorkoutLogEntry


class RoutineForm(forms.ModelForm):
    class Meta:
        model = Routine
        fields = ["notes"]
        labels = {"notes": "Notas"}
        widgets = {
            "notes": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 2,
                    "placeholder": "Notas opcionales para el alumno",
                }
            ),
        }


class RoutineItemForm(forms.ModelForm):
    exercise = forms.ModelChoiceField(
        queryset=Exercise.objects.none(),
        label="Ejercicio",
        error_messages={
            "required": "Selecciona un ejercicio.",
            "invalid_choice": "Selecciona un ejercicio activo.",
        },
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    sets = forms.IntegerField(
        label="Series",
        min_value=1,
        error_messages={
            "required": "Las series son obligatorias.",
            "min_value": "Las series deben ser al menos 1.",
        },
        widget=forms.NumberInput(
            attrs={
                "class": "form-control",
                "min": 1,
                "placeholder": "Ej. 4",
            }
        ),
    )
    load = forms.CharField(
        label="Carga",
        max_length=50,
        error_messages={
            "required": "La carga es obligatoria.",
        },
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Ej. 20 kg",
            }
        ),
    )

    class Meta:
        model = RoutineItem
        fields = ["exercise", "sets", "load"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        exercise_filter = Q(is_active=True)

        if self.instance and self.instance.pk:
            exercise_filter |= Q(pk=self.instance.exercise_id)

        self.fields["exercise"].queryset = Exercise.objects.filter(exercise_filter)


class BaseRoutineItemFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return

        selected = [
            form
            for form in self.forms
            if form.cleaned_data
            and not form.cleaned_data.get("DELETE", False)
            and form.cleaned_data.get("exercise")
        ]
        if not selected:
            raise forms.ValidationError("Agrega al menos un ejercicio a la rutina.")


RoutineItemFormSet = inlineformset_factory(
    Routine,
    RoutineItem,
    form=RoutineItemForm,
    formset=BaseRoutineItemFormSet,
    extra=4,
    can_delete=True,
)


class WorkoutLogForm(forms.ModelForm):
    class Meta:
        model = WorkoutLog
        fields = ["date", "recorded_weight_kg", "notes"]
        labels = {
            "date": "Fecha de la sesión",
            "recorded_weight_kg": "Peso del día (kg)",
            "notes": "Notas",
        }
        widgets = {
            "date": forms.DateInput(
                attrs={"class": "form-control", "type": "date"},
                format="%Y-%m-%d",
            ),
            "recorded_weight_kg": forms.NumberInput(
                attrs={
                    "class": "form-control",
                    "step": "0.1",
                    "min": 0,
                    "placeholder": "Ej. 77",
                }
            ),
            "notes": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 2,
                    "placeholder": "Ej. Buena sesión, sin molestias",
                }
            ),
        }


class WorkoutLogEntryForm(forms.ModelForm):
    exercise = forms.ModelChoiceField(
        queryset=Exercise.objects.none(),
        required=False,
        label="Ejercicio del catálogo",
        empty_label="Sin ejercicio del catálogo",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    custom_exercise_name = forms.CharField(
        required=False,
        label="Ejercicio personalizado",
        max_length=120,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Ej. Remo con banda",
            }
        ),
    )
    sets_reps = forms.CharField(
        label="Series x reps",
        max_length=50,
        error_messages={"required": "Indica las series y repeticiones."},
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "Ej. 3x10"}
        ),
    )
    load = forms.CharField(
        label="Carga",
        max_length=50,
        error_messages={"required": "Indica la carga usada."},
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "Ej. 15k"}
        ),
    )

    class Meta:
        model = WorkoutLogEntry
        fields = [
            "exercise",
            "custom_exercise_name",
            "sets_reps",
            "load",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        exercise_filter = Q(is_active=True)

        if self.instance and self.instance.pk and self.instance.exercise_id:
            exercise_filter |= Q(pk=self.instance.exercise_id)

        self.fields["exercise"].queryset = Exercise.objects.filter(exercise_filter)


class BaseWorkoutLogEntryFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return

        selected = [
            form
            for form in self.forms
            if form.cleaned_data
            and not form.cleaned_data.get("DELETE", False)
            and (
                form.cleaned_data.get("exercise")
                or form.cleaned_data.get("custom_exercise_name")
            )
        ]
        if not selected:
            raise forms.ValidationError("Registra al menos un ejercicio en la sesión.")


WorkoutLogEntryFormSet = inlineformset_factory(
    WorkoutLog,
    WorkoutLogEntry,
    form=WorkoutLogEntryForm,
    formset=BaseWorkoutLogEntryFormSet,
    extra=3,
    can_delete=True,
)
