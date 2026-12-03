"""Shared factories and payload builders for the QA test suite."""

from datetime import time, timedelta

from django.utils import timezone

from accounts.models import StudentProfile, User
from catalog.models import Exercise
from scheduling.models import TimeBlock

QA_PASSWORD = "qa-pass-123"


def make_admin(username="qa-profesor", **kwargs):
    defaults = {
        "password": QA_PASSWORD,
        "role": User.Role.ADMIN,
        "first_name": "Profesor",
        "last_name": "QA",
    }
    defaults.update(kwargs)
    return User.objects.create_user(username=username, **defaults)


def make_student(
    username="qa-alumno",
    *,
    first_name="Ana",
    last_name="Pérez",
    with_profile=True,
    **kwargs,
):
    defaults = {
        "password": QA_PASSWORD,
        "role": User.Role.STUDENT,
        "first_name": first_name,
        "last_name": last_name,
    }
    defaults.update(kwargs)
    user = User.objects.create_user(username=username, **defaults)
    if with_profile:
        StudentProfile.objects.create(
            user=user,
            goal="Ganar fuerza",
            weight_kg="70.00",
            height_cm=175,
            injuries="Molestia de rodilla",
        )
    return user


def make_exercise(name="Sentadilla", *, active=True, description=""):
    return Exercise.objects.create(
        name=name,
        description=description,
        is_active=active,
    )


def make_block(
    admin,
    *,
    days=1,
    start=time(9, 0),
    end=time(10, 0),
    capacity=6,
    is_open=True,
):
    return TimeBlock.objects.create(
        date=timezone.localdate() + timedelta(days=days),
        start_time=start,
        end_time=end,
        capacity=capacity,
        is_open=is_open,
        created_by=admin,
    )


def routine_post_data(items, *, notes="", total_forms=4, initial_forms=0):
    data = {
        "notes": notes,
        "items-TOTAL_FORMS": str(total_forms),
        "items-INITIAL_FORMS": str(initial_forms),
        "items-MIN_NUM_FORMS": "0",
        "items-MAX_NUM_FORMS": "1000",
    }
    for index, item in enumerate(items):
        data[f"items-{index}-exercise"] = str(item["exercise"])
        data[f"items-{index}-sets"] = str(item["sets"])
        data[f"items-{index}-load"] = item["load"]
    return data


def completion(content):
    """Build a minimal OpenAI chat completion object for mocks."""
    from types import SimpleNamespace

    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )
