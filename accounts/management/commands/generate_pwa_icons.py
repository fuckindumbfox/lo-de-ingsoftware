"""Generate the PWA icons with the Python standard library only."""

import struct
import zlib
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

BACKGROUND = (15, 23, 42)
RING = (30, 41, 59)
PLATE = (248, 250, 252)
BAR = (45, 212, 191)

SIZES = (192, 512)
SUPERSAMPLE = 3


def _png_chunk(kind, data):
    checksum = zlib.crc32(kind + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", checksum)


def _png_bytes(width, height, rows):
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    body = b"".join(b"\x00" + row for row in rows)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", zlib.compress(body, 9))
        + _png_chunk(b"IEND", b"")
    )


class Canvas:
    """Minimal RGB canvas with the few shapes needed for the icon."""

    def __init__(self, size, color):
        self.size = size
        self.pixels = bytearray(color * (size * size))

    def fill_rect(self, x0, y0, x1, y1, color):
        left = max(0, int(round(x0)))
        top = max(0, int(round(y0)))
        right = min(self.size, int(round(x1)))
        bottom = min(self.size, int(round(y1)))
        if left >= right or top >= bottom:
            return

        row = bytes(color) * (right - left)
        for y in range(top, bottom):
            start = (y * self.size + left) * 3
            self.pixels[start : start + len(row)] = row

    def fill_circle(self, cx, cy, radius, color):
        cx = int(round(cx))
        cy = int(round(cy))
        radius = int(round(radius))
        for y in range(cy - radius, cy + radius + 1):
            if not 0 <= y < self.size:
                continue
            dy = y - cy
            span = int((radius * radius - dy * dy) ** 0.5)
            self.fill_rect(cx - span, y, cx + span + 1, y + 1, color)

    def fill_capsule(self, x0, y0, x1, y1, color):
        if x1 - x0 >= y1 - y0:
            radius = (y1 - y0) / 2
            self.fill_rect(x0 + radius, y0, x1 - radius, y1, color)
            cy = (y0 + y1) / 2
            self.fill_circle(x0 + radius, cy, radius, color)
            self.fill_circle(x1 - radius, cy, radius, color)
        else:
            radius = (x1 - x0) / 2
            self.fill_rect(x0, y0 + radius, x1, y1 - radius, color)
            cx = (x0 + x1) / 2
            self.fill_circle(cx, y0 + radius, radius, color)
            self.fill_circle(cx, y1 - radius, radius, color)


def _draw_emblem(canvas):
    size = canvas.size
    canvas.fill_circle(size * 0.5, size * 0.5, size * 0.44, RING)
    canvas.fill_capsule(
        size * 0.30,
        size * 0.455,
        size * 0.70,
        size * 0.545,
        BAR,
    )
    canvas.fill_capsule(
        size * 0.285,
        size * 0.39,
        size * 0.35,
        size * 0.61,
        PLATE,
    )
    canvas.fill_capsule(
        size * 0.65,
        size * 0.39,
        size * 0.715,
        size * 0.61,
        PLATE,
    )
    canvas.fill_capsule(
        size * 0.205,
        size * 0.32,
        size * 0.275,
        size * 0.68,
        PLATE,
    )
    canvas.fill_capsule(
        size * 0.725,
        size * 0.32,
        size * 0.795,
        size * 0.68,
        PLATE,
    )


def _downsample(canvas, factor):
    size = canvas.size // factor
    area = factor * factor
    rows = []

    for y in range(size):
        row = bytearray(size * 3)
        for x in range(size):
            red = green = blue = 0
            for sy in range(factor):
                offset = ((y * factor + sy) * canvas.size + x * factor) * 3
                for sx in range(factor):
                    index = offset + sx * 3
                    red += canvas.pixels[index]
                    green += canvas.pixels[index + 1]
                    blue += canvas.pixels[index + 2]
            out = x * 3
            row[out] = red // area
            row[out + 1] = green // area
            row[out + 2] = blue // area
        rows.append(bytes(row))

    return rows


def build_icon(size):
    canvas = Canvas(size * SUPERSAMPLE, BACKGROUND)
    _draw_emblem(canvas)
    return _png_bytes(size, size, _downsample(canvas, SUPERSAMPLE))


class Command(BaseCommand):
    help = "Generate the 192 px and 512 px PWA icons in static/icons."

    def handle(self, *args, **options):
        target_dir = Path(settings.BASE_DIR) / "static" / "icons"
        target_dir.mkdir(parents=True, exist_ok=True)

        for size in SIZES:
            target = target_dir / f"icon-{size}.png"
            target.write_bytes(build_icon(size))
            self.stdout.write(self.style.SUCCESS(f"Generated {target.as_posix()}"))
