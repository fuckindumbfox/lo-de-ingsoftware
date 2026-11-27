from django.db import transaction
from django.utils.crypto import get_random_string
from django.utils.text import slugify

from .models import StudentActivityLog, StudentProfile, User


def log_activity(*, student, actor, action_type, description):
    """Append an event to the student's activity timeline."""
    return StudentActivityLog.objects.create(
        student=student,
        actor=actor,
        action_type=action_type,
        description=description,
    )


def generate_username(name):
    base = slugify(name) or "alumno"
    candidate = base
    suffix = 2

    while User.objects.filter(username=candidate).exists():
        candidate = f"{base}{suffix}"
        suffix += 1

    return candidate


@transaction.atomic
def create_student(
    *,
    first_name,
    phone="",
    weight_kg=None,
    height_cm=None,
    goal="",
    injuries="",
):
    """Create a student user and profile, returning the user and temp password."""
    password = get_random_string(12)
    user = User(
        username=generate_username(first_name),
        first_name=first_name.strip(),
        phone=phone.strip(),
        role=User.Role.STUDENT,
    )
    user.set_password(password)
    user.save()

    StudentProfile.objects.create(
        user=user,
        weight_kg=weight_kg,
        height_cm=height_cm,
        goal=goal.strip(),
        injuries=injuries.strip(),
    )

    return user, password
