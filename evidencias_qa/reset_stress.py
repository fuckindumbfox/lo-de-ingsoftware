"""Reset the dedicated stress blocks between Locust stages (local only)."""

import json
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings_perf")

import django  # noqa: E402

django.setup()

from scheduling.models import Reservation  # noqa: E402

STATE = json.loads(
    (Path(__file__).resolve().parent / "_perf_state.json").read_text(encoding="utf-8")
)
block_ids = STATE["stress_block_ids"]
queryset = Reservation.objects.filter(block_id__in=block_ids)
removed = queryset.count()
queryset.delete()
print(f"stress reservations removed: {removed}")
