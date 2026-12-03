"""Vendor third-party frontend assets into the static directory."""

import re
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

# Source maps are not vendored, so drop the references to keep
# collectstatic (manifest storage) from failing on missing files.
SOURCE_MAP_RE = re.compile(r"\n?(?://#|/\*#)\s*sourceMappingURL=\S+\s*(?:\*/)?\s*$")

ASSETS = (
    (
        "https://cdn.jsdelivr.net/npm/bootstrap@5.3.8/dist/css/bootstrap.min.css",
        Path("static") / "css" / "bootstrap.min.css",
    ),
    (
        "https://cdn.jsdelivr.net/npm/bootstrap@5.3.8/dist/js/bootstrap.bundle.min.js",
        Path("static") / "js" / "bootstrap.bundle.min.js",
    ),
    (
        "https://cdn.jsdelivr.net/npm/htmx.org@2.0.8/dist/htmx.min.js",
        Path("static") / "js" / "htmx.min.js",
    ),
    (
        "https://storage.googleapis.com/workbox-cdn/releases/7.3.0/workbox-sw.js",
        Path("static") / "js" / "workbox-sw.js",
    ),
    (
        "https://storage.googleapis.com/workbox-cdn/releases/7.3.0/"
        "workbox-core.prod.js",
        Path("static") / "js" / "workbox" / "workbox-core.prod.js",
    ),
    (
        "https://storage.googleapis.com/workbox-cdn/releases/7.3.0/"
        "workbox-routing.prod.js",
        Path("static") / "js" / "workbox" / "workbox-routing.prod.js",
    ),
    (
        "https://storage.googleapis.com/workbox-cdn/releases/7.3.0/"
        "workbox-strategies.prod.js",
        Path("static") / "js" / "workbox" / "workbox-strategies.prod.js",
    ),
    (
        "https://storage.googleapis.com/workbox-cdn/releases/7.3.0/"
        "workbox-expiration.prod.js",
        Path("static") / "js" / "workbox" / "workbox-expiration.prod.js",
    ),
)


class Command(BaseCommand):
    help = (
        "Download Bootstrap 5.3 CSS, Bootstrap bundle JS, HTMX 2.x and "
        "Workbox 7.3 into the static directory."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help="Overwrite files that already exist.",
        )

    def handle(self, *args, **options):
        for url, relative_path in ASSETS:
            target = Path(settings.BASE_DIR) / relative_path

            if target.exists() and not options["force"]:
                self.stdout.write(
                    f"Skipping {relative_path.as_posix()} (already exists)."
                )
                continue

            target.parent.mkdir(parents=True, exist_ok=True)
            request = Request(
                url,
                headers={"User-Agent": "gym-app-vendor-assets/1.0"},
            )

            try:
                with urlopen(request, timeout=30) as response:
                    content = response.read().decode("utf-8")
            except (OSError, UnicodeDecodeError, URLError) as exc:
                raise CommandError(f"Could not download {url}: {exc}") from exc

            if target.suffix in {".js", ".css"}:
                content = SOURCE_MAP_RE.sub("\n", content)

            target.write_text(content, encoding="utf-8")
            self.stdout.write(
                self.style.SUCCESS(f"Downloaded {relative_path.as_posix()}")
            )
