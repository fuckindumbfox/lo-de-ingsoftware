import json
import struct
from pathlib import Path

from django.conf import settings
from django.test import TestCase
from django.urls import reverse


class PWAViewsTests(TestCase):
    def test_service_worker_is_served_as_javascript_from_the_root(self):
        response = self.client.get(reverse("service_worker"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/javascript")
        self.assertEqual(response["Service-Worker-Allowed"], "/")

        content = response.content.decode("utf-8")
        self.assertIn("importScripts", content)
        self.assertIn("workbox.setConfig", content)
        self.assertIn("NetworkFirst", content)
        self.assertIn("CacheFirst", content)
        self.assertIn("NetworkOnly", content)
        self.assertIn(reverse("offline"), content)

    def test_service_worker_is_never_cached(self):
        response = self.client.get(reverse("service_worker"))

        self.assertIn("no-cache", response["Cache-Control"])

    def test_offline_page_renders_with_a_retry_button(self):
        response = self.client.get(reverse("offline"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Sin conexión")
        self.assertContains(response, "Reintentar")

    def test_manifest_is_valid_json_and_lists_both_icons(self):
        manifest_path = Path(settings.BASE_DIR) / "static" / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        self.assertEqual(manifest["start_url"], "/")
        self.assertEqual(manifest["display"], "standalone")
        self.assertEqual(manifest["lang"], "es-CL")
        self.assertTrue(manifest["theme_color"])
        self.assertTrue(manifest["background_color"])
        self.assertEqual(
            {icon["sizes"] for icon in manifest["icons"]},
            {"192x192", "512x512"},
        )

        for icon in manifest["icons"]:
            relative_path = icon["src"].removeprefix("/static/")
            data = (manifest_path.parent / relative_path).read_bytes()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
            width, height = struct.unpack(">II", data[16:24])
            self.assertEqual(f"{width}x{height}", icon["sizes"])

    def test_base_template_links_the_manifest_and_registers_the_worker(self):
        response = self.client.get(reverse("login"))

        self.assertContains(response, 'rel="manifest"')
        self.assertContains(response, 'rel="apple-touch-icon"')
        self.assertContains(response, 'name="theme-color"')
        self.assertContains(response, "navigator.serviceWorker")
