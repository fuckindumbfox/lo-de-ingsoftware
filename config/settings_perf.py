"""Settings for the local performance and stress phase.

It reuses the regular development configuration and forces the AI assistant
off, so no load test can ever reach the DeepSeek API or spend real credit.

Usage:
    uv run python manage.py runserver --settings=config.settings_perf
    $env:DJANGO_SETTINGS_MODULE = "config.settings_perf"
"""

from .settings import *  # noqa: F403

# Empty on purpose: the assistant must report "not configured" and never
# instantiate the OpenAI client during performance or stress runs.
DEEPSEEK_API_KEY = ""

# Django's test client uses the "testserver" host when no server name is given.
ALLOWED_HOSTS = [*ALLOWED_HOSTS, "testserver"]  # noqa: F405

# Disposable performance accounts use a cheap MD5 hash so hundreds of Locust
# logins do not dominate the CPU. Demo credentials are restored by seed_demo.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
