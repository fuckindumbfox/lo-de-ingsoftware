from django import forms

from .models import TimeBlock


class TimeBlockForm(forms.ModelForm):
    capacity = forms.IntegerField(
        label="Capacidad",
        min_value=1,
        required=False,
        initial=6,
        widget=forms.NumberInput(
            attrs={
                "class": "form-control",
                "min": 1,
            }
        ),
    )

    class Meta:
        model = TimeBlock
        fields = ["date", "start_time", "end_time", "capacity"]
        labels = {
            "date": "Fecha",
            "start_time": "Hora de inicio",
            "end_time": "Hora de término",
        }
        widgets = {
            "date": forms.DateInput(
                attrs={
                    "class": "form-control",
                    "type": "date",
                }
            ),
            "start_time": forms.TimeInput(
                attrs={
                    "class": "form-control",
                    "type": "time",
                }
            ),
            "end_time": forms.TimeInput(
                attrs={
                    "class": "form-control",
                    "type": "time",
                }
            ),
        }

    def clean_capacity(self):
        return self.cleaned_data.get("capacity") or 6
