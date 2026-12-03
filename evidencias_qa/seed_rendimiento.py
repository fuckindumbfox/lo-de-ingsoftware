"""Populate the local SQLite database with a large synthetic dataset.

This script is restricted to the local ``db.sqlite3`` file. It aborts when the
configured engine is not SQLite or when ``DEEPSEEK_API_KEY`` is not empty.

Usage:
    uv run python evidencias_qa/seed_rendimiento.py --total 10000
    uv run python evidencias_qa/seed_rendimiento.py --total 100000

Every run first removes the rows created by the previous run and then adds
realistic students, profiles, exercises, routines (with versions and items),
time blocks and active reservations. Demo data created by ``seed_demo`` stays
untouched. Plain ASCII output only, for Windows terminals.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from collections import defaultdict
from datetime import time as dt_time
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings_perf")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.contrib.auth.hashers import MD5PasswordHasher, make_password  # noqa: E402
from django.db import transaction  # noqa: E402
from django.utils import timezone  # noqa: E402
from faker import Faker  # noqa: E402

from accounts.models import StudentProfile, User  # noqa: E402
from catalog.models import Exercise  # noqa: E402
from routines.models import Routine, RoutineItem  # noqa: E402
from scheduling.models import Reservation, TimeBlock  # noqa: E402

PERF_PREFIX = "perf_"
PERF_PASSWORD = "gym-demo-2026"
ADMIN_USERNAME = "profesor"
STATE_PATH = BASE_DIR / "evidencias_qa" / "_perf_state.json"
BATCH_SIZE = 2000
STRESS_BLOCK_COUNT = 100
EXERCISE_PREFIX = "[Perf] "

GOALS = (
    "Ganar fuerza",
    "Ganar masa muscular",
    "Perder grasa",
    "Resistencia",
    "Tonificar",
    "Movilidad",
)
INJURIES = (
    "",
    "",
    "",
    "Molestia lumbar",
    "Dolor de rodilla",
    "Esguince de tobillo",
    "Hombro sensible",
)
LOADS = (
    "Peso corporal",
    "10 kg",
    "15 kg",
    "20 kg",
    "30 kg",
    "40 kg",
    "Banda verde",
    "30 s",
)
EXERCISE_BASES = (
    "Sentadilla",
    "Peso muerto",
    "Press de banca",
    "Remo",
    "Dominada",
    "Press militar",
    "Curl de biceps",
    "Extension de triceps",
    "Zancada",
    "Hip thrust",
    "Plancha",
    "Elevacion lateral",
    "Jalon al pecho",
    "Face pull",
    "Prensa",
    "Gemelo",
    "Apertura",
    "Remo invertido",
    "Puente de gluteo",
    "Hollow hold",
)
EQUIPMENT = (
    "con barra",
    "con mancuernas",
    "en polea",
    "con banda",
    "en maquina",
    "con kettlebell",
    "unilateral",
)
CHUNK = 500


def _abort(message):
    print(f"ABORT: {message}")
    raise SystemExit(1)


def _guard_environment():
    engine = settings.DATABASES["default"]["ENGINE"]
    name = str(settings.DATABASES["default"]["NAME"])
    if not engine.endswith("sqlite3") or Path(name).name != "db.sqlite3":
        _abort(
            "performance seeding only runs against the local db.sqlite3 "
            f"(engine={engine}, name={name})"
        )
    if settings.DEEPSEEK_API_KEY:
        _abort("DEEPSEEK_API_KEY must be empty; use config.settings_perf")


def _count_rows():
    return {
        "users": User.objects.count(),
        "student_profiles": StudentProfile.objects.count(),
        "exercises": Exercise.objects.count(),
        "routines": Routine.objects.count(),
        "routine_items": RoutineItem.objects.count(),
        "time_blocks": TimeBlock.objects.count(),
        "reservations": Reservation.objects.count(),
    }


def _total(counts):
    return sum(counts.values())


def _chunks(values, size=CHUNK):
    for start in range(0, len(values), size):
        yield values[start : start + size]


def _cleanup_previous():
    """Remove rows created by the previous performance run."""
    block_ids = []
    if STATE_PATH.exists():
        try:
            state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            block_ids = state.get("block_ids", [])
        except (json.JSONDecodeError, OSError):
            block_ids = []

    deleted_blocks = 0
    for chunk in _chunks(block_ids):
        deleted_blocks += TimeBlock.objects.filter(pk__in=chunk).delete()[0]

    # Self routines point to their author with PROTECT, so they must go first.
    deleted_routines, _ = Routine.objects.filter(
        student__username__startswith=PERF_PREFIX
    ).delete()

    deleted_users, _ = User.objects.filter(username__startswith=PERF_PREFIX).delete()

    # Exercises are protected by routine items, so they go last.
    deleted_exercises, _ = Exercise.objects.filter(
        name__startswith=EXERCISE_PREFIX
    ).delete()

    if deleted_blocks or deleted_routines or deleted_users or deleted_exercises:
        print(
            "cleaned previous run: "
            f"blocks_rows={deleted_blocks} routine_rows={deleted_routines} "
            f"user_rows={deleted_users} exercise_rows={deleted_exercises}"
        )


def _fast_password_hash():
    """One MD5 hash, shared by every synthetic account.

    The hash is only used by disposable performance accounts; ``seed_demo``
    restores the demo credentials with Django's default PBKDF2 hasher.
    """
    return make_password(PERF_PASSWORD, hasher=MD5PasswordHasher())


def _reset_demo_logins(password_hash):
    """Keep demo credentials but make load-test logins cheap."""
    updated = User.objects.filter(username=ADMIN_USERNAME).update(
        password=password_hash
    )
    print(f"demo admin password re-hashed for load tests: rows={updated}")


def _build_students(count, password_hash, fake):
    students = []
    for index in range(1, count + 1):
        first_name = fake.first_name()
        last_name = fake.last_name()
        students.append(
            User(
                username=f"{PERF_PREFIX}{index:06d}",
                first_name=first_name[:150],
                last_name=last_name[:150],
                email=f"{PERF_PREFIX}{index:06d}@example.cl",
                phone=fake.phone_number()[:30],
                role=User.Role.STUDENT,
                password=password_hash,
                is_active=True,
                is_staff=False,
                is_superuser=False,
            )
        )
    User.objects.bulk_create(students, batch_size=BATCH_SIZE)
    if any(student.pk is None for student in students):
        _abort("bulk_create did not return user primary keys")
    print(f"students created: {len(students)}")
    return students


def _build_profiles(students, fake):
    profiles = []
    for student in students:
        profiles.append(
            StudentProfile(
                user_id=student.pk,
                weight_kg=Decimal(str(round(random.uniform(45, 120), 2))),
                height_cm=random.randint(145, 200),
                goal=random.choice(GOALS),
                injuries=random.choice(INJURIES),
                medical_notes="",
            )
        )
    StudentProfile.objects.bulk_create(profiles, batch_size=BATCH_SIZE)
    print(f"profiles created: {len(profiles)}")


def _build_exercises(count, fake):
    exercises = []
    for index in range(1, count + 1):
        exercises.append(
            Exercise(
                name=(
                    f"{EXERCISE_PREFIX}{random.choice(EXERCISE_BASES)} "
                    f"{random.choice(EQUIPMENT)} #{index:04d}"
                ),
                description=fake.sentence(nb_words=8),
                is_active=random.random() < 0.88,
            )
        )
    Exercise.objects.bulk_create(exercises, batch_size=BATCH_SIZE)
    if any(exercise.pk is None for exercise in exercises):
        _abort("bulk_create did not return exercise primary keys")
    print(f"exercises created: {len(exercises)}")
    return exercises


def _build_routines(students, admin, count, fake):
    """Create routine chains: base routines plus extra versions of some."""
    if not students:
        return []
    base_count = int(count * 0.8)
    base_students = random.sample(students, min(base_count, len(students)))
    specs = []
    for student in base_students:
        kind = Routine.Kind.ASSIGNED
        if random.random() < 0.28:
            kind = Routine.Kind.SELF
        specs.append((student, kind))

    if not specs:
        return []
    while len(specs) < count:
        specs.append(random.choice(tuple(specs)))

    routines = []
    for student, kind in specs:
        routines.append(
            Routine(
                student_id=student.pk,
                created_by_id=(student.pk if kind == Routine.Kind.SELF else admin.pk),
                kind=kind,
                notes=fake.sentence(nb_words=6),
                is_current=True,
            )
        )
    Routine.objects.bulk_create(routines, batch_size=BATCH_SIZE)
    if any(routine.pk is None for routine in routines):
        _abort("bulk_create did not return routine primary keys")

    groups = defaultdict(list)
    for routine in routines:
        groups[(routine.student_id, routine.kind)].append(routine)

    for group in groups.values():
        group.sort(key=lambda routine: routine.pk)
        for previous, current in zip(group, group[1:], strict=False):
            previous.is_current = False
            current.replaces_id = previous.pk

    Routine.objects.bulk_update(
        routines,
        ["is_current", "replaces"],
        batch_size=BATCH_SIZE,
    )
    versions = sum(len(group) - 1 for group in groups.values())
    print(f"routines created: {len(routines)} (version links={versions})")
    return routines


def _build_items(routines, exercises, count):
    active = [exercise for exercise in exercises if exercise.is_active]
    if not active or not routines:
        print("routine items skipped: no active exercise or no routine")
        return
    count = max(count, len(routines))
    base, remainder = divmod(count, len(routines))
    items = []
    for index, routine in enumerate(routines):
        amount = base + (1 if index < remainder else 0)
        for order in range(1, amount + 1):
            items.append(
                RoutineItem(
                    routine_id=routine.pk,
                    exercise_id=random.choice(active).pk,
                    sets=random.randint(2, 5),
                    load=random.choice(LOADS),
                    order=order,
                )
            )
    RoutineItem.objects.bulk_create(items, batch_size=BATCH_SIZE)
    print(f"routine items created: {len(items)}")


def _build_blocks(admin, count):
    today = timezone.localdate()
    span_days = 760  # 730 days back, 30 days ahead
    blocks = []
    for index in range(count):
        offset = -730 + int(index * span_days / max(count, 1))
        start_hour = random.randint(6, 20)
        blocks.append(
            TimeBlock(
                date=today + timedelta(days=min(offset, 30)),
                start_time=dt_time(start_hour, 0),
                end_time=dt_time(start_hour + 1, 0),
                capacity=6,
                is_open=random.random() < 0.88,
                created_by_id=admin.pk,
            )
        )
    TimeBlock.objects.bulk_create(blocks, batch_size=BATCH_SIZE)
    if any(block.pk is None for block in blocks):
        _abort("bulk_create did not return time block primary keys")
    open_future = sum(1 for block in blocks if block.is_open and block.date >= today)
    print(f"time blocks created: {len(blocks)} (open and future={open_future})")
    return blocks


def _build_stress_blocks(admin):
    """Dedicated future blocks with free spots for the Locust write path."""
    today = timezone.localdate()
    blocks = []
    for index in range(STRESS_BLOCK_COUNT):
        blocks.append(
            TimeBlock(
                date=today + timedelta(days=7 + index),
                start_time=dt_time(6, 0),
                end_time=dt_time(7, 0),
                capacity=6,
                is_open=True,
                created_by_id=admin.pk,
            )
        )
    TimeBlock.objects.bulk_create(blocks, batch_size=BATCH_SIZE)
    ids = [block.pk for block in blocks]
    print(f"stress blocks created: {len(ids)}")
    return ids


def _build_reservations(blocks, students, count):
    open_blocks = [block for block in blocks if block.is_open]
    if not open_blocks or not students:
        print("reservations skipped: no open block or no student")
        return
    quotas = [[] for _ in open_blocks]
    for index in range(count):
        quotas[index % len(open_blocks)].append(index)

    student_ids = [student.pk for student in students]
    reservations = []
    for block, slots in zip(open_blocks, quotas, strict=False):
        if not slots:
            continue
        chosen = random.sample(student_ids, min(len(slots), block.capacity))
        for student_id in chosen:
            reservations.append(Reservation(student_id=student_id, block_id=block.pk))

    Reservation.objects.bulk_create(reservations, batch_size=BATCH_SIZE)
    print(f"active reservations created: {len(reservations)}")


def _plan_counts(remaining):
    weights = {
        "students": 0.12,
        "profiles": 0.12,
        "routines": 0.10,
        "items": 0.34,
        "blocks": 0.12,
        "reservations": 0.18,
        "exercises": 0.02,
    }
    counts = {key: int(remaining * weight) for key, weight in weights.items()}
    counts["profiles"] = counts["students"]
    counts["exercises"] = max(counts["exercises"], 1)
    counts["routines"] = max(counts["routines"], 1)
    return counts


def main():
    parser = argparse.ArgumentParser(
        description="Seed the local SQLite database for performance tests."
    )
    parser.add_argument(
        "--total",
        type=int,
        required=True,
        help="Approximate total number of rows across the tracked models.",
    )
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()

    _guard_environment()
    random.seed(args.seed)
    Faker.seed(args.seed)
    fake = Faker("es_CL")

    started = time.perf_counter()
    _cleanup_previous()

    admin = User.objects.filter(username=ADMIN_USERNAME).first()
    if admin is None or admin.role != User.Role.ADMIN:
        _abort("run 'uv run python manage.py seed_demo' before seeding")
    password_hash = _fast_password_hash()
    _reset_demo_logins(password_hash)

    before = _count_rows()
    remaining = max(args.total - _total(before), 0)
    if remaining == 0:
        print(f"dataset already has {_total(before)} rows; nothing to add")
        return

    counts = _plan_counts(remaining)
    print(
        "planned rows: " + " ".join(f"{key}={value}" for key, value in counts.items())
    )

    with transaction.atomic():
        students = _build_students(counts["students"], password_hash, fake)
        _build_profiles(students, fake)
        exercises = _build_exercises(counts["exercises"], fake)
        routines = _build_routines(students, admin, counts["routines"], fake)
        _build_items(routines, exercises, counts["items"])
        blocks = _build_blocks(admin, counts["blocks"])
        stress_block_ids = _build_stress_blocks(admin)
        _build_reservations(blocks, students, counts["reservations"])

    after = _count_rows()
    elapsed = time.perf_counter() - started
    state = {
        "total_target": args.total,
        "total_after": _total(after),
        "counts": after,
        "students": counts["students"],
        "block_ids": [block.pk for block in blocks] + stress_block_ids,
        "stress_block_ids": stress_block_ids,
        "seed": args.seed,
        "elapsed_seconds": round(elapsed, 2),
        "generated_at": timezone.now().isoformat(),
    }
    STATE_PATH.write_text(
        json.dumps(state, indent=2, ensure_ascii=True),
        encoding="utf-8",
    )

    print(
        f"done: target={args.total} total_rows={_total(after)} elapsed={elapsed:.2f}s"
    )
    print("rows by model: " + " ".join(f"{k}={v}" for k, v in after.items()))
    print(f"state file: {STATE_PATH.relative_to(BASE_DIR)}")


if __name__ == "__main__":
    main()
