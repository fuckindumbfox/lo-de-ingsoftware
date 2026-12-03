"""Measure response time, P95 and SQL query count for the main views.

The script talks to the real local SQLite database through Django's test
client, so it measures query time plus template rendering (no HTTP stack).
It refuses to run when the assistant key is not empty or the database is not
the local ``db.sqlite3``.

Usage:
    uv run python evidencias_qa/measure_performance.py --label 10k
    uv run python evidencias_qa/measure_performance.py --label 100k
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import random
import statistics
import sys
import time
from pathlib import Path
from urllib.parse import quote

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings_perf")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.db import connection  # noqa: E402
from django.test import Client  # noqa: E402
from django.test.utils import CaptureQueriesContext  # noqa: E402

from accounts.models import User  # noqa: E402
from catalog.models import Exercise  # noqa: E402
from routines.models import Routine, RoutineItem  # noqa: E402
from scheduling.models import Reservation, TimeBlock  # noqa: E402

ADMIN_USERNAME = "profesor"
OUTPUT_DIR = BASE_DIR / "evidencias_qa"


def _abort(message):
    print(f"ABORT: {message}")
    raise SystemExit(1)


def _guard_environment():
    engine = settings.DATABASES["default"]["ENGINE"]
    name = str(settings.DATABASES["default"]["NAME"])
    if not engine.endswith("sqlite3") or Path(name).name != "db.sqlite3":
        _abort(
            "performance measurements only run against the local db.sqlite3 "
            f"(engine={engine}, name={name})"
        )
    if settings.DEEPSEEK_API_KEY:
        _abort("DEEPSEEK_API_KEY must be empty; use config.settings_perf")


def _percentile(values, percentile):
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (percentile / 100) * (len(ordered) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def _pick_search_term():
    names = list(
        User.objects.filter(
            role=User.Role.STUDENT,
            username__startswith="perf_",
        ).values_list("first_name", flat=True)[:400]
    )
    random.shuffle(names)
    fallback = None
    for name in names:
        if not name:
            continue
        matches = User.objects.filter(
            role=User.Role.STUDENT,
            first_name__icontains=name,
        ).count()
        if 50 <= matches <= 120:
            return name, matches
        if fallback is None and 5 <= matches <= 400:
            fallback = (name, matches)
    if fallback is not None:
        return fallback
    if names:
        return names[0], User.objects.filter(
            role=User.Role.STUDENT,
            first_name__icontains=names[0],
        ).count()
    return "Ana", None


def _measure(client, path, repeats):
    warmup = client.get(path)
    _ = warmup.content  # force template rendering
    status = warmup.status_code

    durations = []
    body_size = 0
    for _ in range(repeats):
        started = time.perf_counter()
        response = client.get(path)
        body = response.content
        durations.append((time.perf_counter() - started) * 1000)
        body_size = len(body)
        status = response.status_code

    with CaptureQueriesContext(connection) as captured:
        response = client.get(path)
        _ = response.content

    statements = [query["sql"] for query in captured.captured_queries]
    detail = [
        {
            "ms": round(float(query["time"]) * 1000, 2),
            "sql": " ".join(query["sql"].split())[:400],
        }
        for query in captured.captured_queries
    ]
    return {
        "status": status,
        "mean_ms": round(statistics.fmean(durations), 2),
        "median_ms": round(statistics.median(durations), 2),
        "p95_ms": round(_percentile(durations, 95), 2),
        "min_ms": round(min(durations), 2),
        "max_ms": round(max(durations), 2),
        "queries": len(statements),
        "unique_queries": len(set(statements)),
        "response_bytes": body_size,
        "samples_ms": [round(value, 2) for value in durations],
        "query_detail": detail,
    }


def main():
    parser = argparse.ArgumentParser(description="Measure the main views.")
    parser.add_argument("--label", required=True, help="Scenario label, e.g. 10k")
    parser.add_argument("--repeats", type=int, default=10)
    args = parser.parse_args()

    _guard_environment()
    random.seed(2026)

    admin = User.objects.filter(username=ADMIN_USERNAME).first()
    if admin is None:
        _abort("run seed_demo and seed_rendimiento.py first")
    student = (
        User.objects.filter(
            role=User.Role.STUDENT,
            username__startswith="perf_",
        )
        .order_by("username")
        .first()
    )
    if student is None:
        _abort("no synthetic student found; run seed_rendimiento.py first")

    search_term, matches = _pick_search_term()

    admin_client = Client()
    admin_client.force_login(admin)
    student_client = Client()
    student_client.force_login(student)

    cases = [
        ("panel_home", "GET /panel/", admin_client, "/panel/"),
        (
            "student_list",
            "GET /panel/alumnos/ (listado)",
            admin_client,
            "/panel/alumnos/",
        ),
        (
            "student_search",
            f"GET /panel/alumnos/?q={search_term} (busqueda)",
            admin_client,
            f"/panel/alumnos/?q={quote(search_term)}",
        ),
        (
            "exercise_list",
            "GET /panel/catalogo/",
            admin_client,
            "/panel/catalogo/",
        ),
        ("student_home", "GET /mi/", student_client, "/mi/"),
        (
            "student_reservations",
            "GET /mi/reservas/",
            student_client,
            "/mi/reservas/",
        ),
    ]

    results = {}
    print(
        f"label={args.label} repeats={args.repeats} "
        f"search_term={search_term!r} search_matches={matches}"
    )
    for key, label, client, path in cases:
        result = _measure(client, path, args.repeats)
        results[key] = {**result, "label": label, "path": path}
        print(
            f"{key}: status={result['status']} "
            f"mean={result['mean_ms']}ms p95={result['p95_ms']}ms "
            f"queries={result['queries']} unique={result['unique_queries']} "
            f"bytes={result['response_bytes']}"
        )

    db_path = Path(settings.DATABASES["default"]["NAME"])
    dataset = {
        "users": User.objects.count(),
        "students": User.objects.filter(role=User.Role.STUDENT).count(),
        "exercises": Exercise.objects.count(),
        "routines": Routine.objects.count(),
        "routine_items": RoutineItem.objects.count(),
        "time_blocks": TimeBlock.objects.count(),
        "reservations": Reservation.objects.count(),
        "active_reservations": Reservation.objects.filter(
            cancelled_at__isnull=True
        ).count(),
    }
    payload = {
        "label": args.label,
        "repeats": args.repeats,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "environment": {
            "platform": platform.platform(),
            "processor": platform.processor(),
            "cpu_count": os.cpu_count(),
            "python": sys.version.split()[0],
        },
        "database": {
            "engine": settings.DATABASES["default"]["ENGINE"],
            "name": db_path.name,
            "size_bytes": db_path.stat().st_size,
            "deepseek_api_key_empty": settings.DEEPSEEK_API_KEY == "",
        },
        "dataset": dataset,
        "search": {"term": search_term, "matches": matches},
        "results": results,
    }
    output = OUTPUT_DIR / f"_perf_{args.label}.json"
    output.write_text(
        json.dumps(payload, indent=2, ensure_ascii=True),
        encoding="utf-8",
    )
    print(f"metrics written: {output.relative_to(BASE_DIR)}")


if __name__ == "__main__":
    main()
