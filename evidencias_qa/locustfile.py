"""Locust load profile for the local gym app (SQLite + runserver).

Reads ``evidencias_qa/_perf_state.json`` to know the dedicated stress blocks.
Every student session picks one of those blocks at random, so the
book/cancel task always performs a real write instead of fighting for the
same six spots.

Run (server already listening on 127.0.0.1:8000):
    uv run locust -f evidencias_qa/locustfile.py --headless \
        -u 50 -r 10 -t 40s --host http://127.0.0.1:8000 --only-summary
"""

from __future__ import annotations

import json
import os
import random
import re
from pathlib import Path

from locust import HttpUser, between, task

STATE_PATH = Path(__file__).resolve().parent / "_perf_state.json"
if not STATE_PATH.exists():
    raise RuntimeError(
        "Missing evidencias_qa/_perf_state.json. "
        "Run seed_rendimiento.py before the stress test."
    )

STATE = json.loads(STATE_PATH.read_text(encoding="utf-8"))
STRESS_BLOCKS = STATE["stress_block_ids"]
STUDENT_COUNT = int(STATE["students"])
STUDENT_POOL = min(int(os.getenv("PERF_STUDENT_POOL", "1000")), STUDENT_COUNT)

ADMIN_USERNAME = os.getenv("PERF_ADMIN_USERNAME", "profesor")
PASSWORD = os.getenv("PERF_PASSWORD", "gym-demo-2026")
CSRF_RE = re.compile(r'name="csrfmiddlewaretoken" value="([^"]+)"')


class GymUser(HttpUser):
    abstract = True
    network_timeout = 120.0

    def _login(self, username):
        page = self.client.get("/login/", name="GET /login/")
        page.raise_for_status()
        match = CSRF_RE.search(page.text)
        if match is None:
            raise RuntimeError("CSRF token not found on the login page")
        response = self.client.post(
            "/login/",
            data={
                "username": username,
                "password": PASSWORD,
                "csrfmiddlewaretoken": match.group(1),
            },
            headers={"Referer": f"{self.host}/login/"},
            name="POST /login/",
        )
        response.raise_for_status()
        if response.url.rstrip("/").endswith("/login"):
            raise RuntimeError(f"login failed for {username}")


class AdminUser(GymUser):
    weight = 1
    wait_time = between(1.0, 2.0)

    def on_start(self):
        self._login(ADMIN_USERNAME)

    @task
    def panel_home(self):
        self.client.get("/panel/", name="GET /panel/")


class StudentUser(GymUser):
    weight = 4
    wait_time = between(0.5, 1.0)

    def on_start(self):
        index = random.randint(1, STUDENT_POOL)
        self._login(f"perf_{index:06d}")
        self.block_id = random.choice(STRESS_BLOCKS)

        page = self.client.get("/mi/reservas/", name="GET /mi/reservas/ (inicio)")
        page.raise_for_status()
        match = CSRF_RE.search(page.text)
        if match is None:
            raise RuntimeError("CSRF token not found on the reservations page")
        self.csrf = match.group(1)
        self.headers = {
            "HX-Request": "true",
            "Referer": f"{self.host}/mi/reservas/",
        }

    @task(4)
    def student_home(self):
        self.client.get("/mi/", name="GET /mi/")

    @task(3)
    def reservations(self):
        self.client.get("/mi/reservas/", name="GET /mi/reservas/")

    @task(2)
    def book_and_cancel(self):
        self.client.post(
            f"/mi/reservas/{self.block_id}/reservar/",
            data={"csrfmiddlewaretoken": self.csrf},
            headers=self.headers,
            name="POST /mi/reservas/[id]/reservar/ (HTMX)",
        )
        self.client.post(
            f"/mi/reservas/{self.block_id}/cancelar/",
            data={"csrfmiddlewaretoken": self.csrf},
            headers=self.headers,
            name="POST /mi/reservas/[id]/cancelar/ (HTMX)",
        )
