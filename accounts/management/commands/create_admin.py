"""Create or update the single production administrator account."""

import os

from django.core.management.base import BaseCommand, CommandError

from accounts.models import User

DEFAULT_USERNAME = "admin"
DEFAULT_EMAIL = "admin@gym.local"


class Command(BaseCommand):
    help = (
        "Create or update the production admin account using the "
        "ADMIN_USERNAME, ADMIN_EMAIL and ADMIN_PASSWORD environment variables."
    )

    def handle(self, *args, **options):
        password = os.environ.get("ADMIN_PASSWORD", "")
        if not password.strip():
            raise CommandError(
                "ADMIN_PASSWORD is required. Set it in the environment before "
                "running create_admin."
            )

        username = os.environ.get("ADMIN_USERNAME", "").strip()
        if not username:
            username = DEFAULT_USERNAME

        email = os.environ.get("ADMIN_EMAIL", "").strip()
        if not email:
            email = DEFAULT_EMAIL

        user, created = User.objects.get_or_create(
            username=username,
            defaults={"email": email},
        )
        user.email = email
        user.role = User.Role.ADMIN
        user.is_staff = True
        user.is_superuser = True
        user.set_password(password)
        user.save()

        action = "Created" if created else "Updated"
        self.stdout.write(self.style.SUCCESS(f"{action} admin user '{username}'."))
