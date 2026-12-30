"""Draws the rain radar around the location as an animated GIF.

The history as measured, then the next hour extrapolated from the motion of
the rain. The map is drawn from a bundled outline (Natural Earth, public domain),
so no map service is contacted. Everything here is blocking: run in an executor.
"""

from __future__ import annotations

from datetime import tzinfo
from functools import cache
import io
import json
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from pydmi.radar import NODATA, Radar, RadarFrame

SIZE = 600
_BAR = 34  # height of the time bar at the bottom
_DIR = Path(__file__).parent

_SEA = (24, 32, 44)
_LAND = (52, 60, 72)
_COAST = (104, 116, 134)
_BORDER = (88, 96, 112)
_TEXT = (214, 220, 230)
_TEXT_DIM = (150, 160, 176)
_HOME = (255, 255, 255)
_FORECAST = (255, 190, 70)
_NO_COVERAGE = (0, 0, 0, 80)

# dBZ -> RGBA: blue (light) - green - yellow - orange - red - magenta (hail).
_STOPS = (
    (5, (120, 200, 255, 0)),
    (10, (110, 190, 255, 140)),
    (18, (40, 130, 245, 175)),
    (25, (30, 190, 90, 195)),
    (32, (240, 225, 40, 210)),
    (38, (250, 150, 20, 225)),
    (45, (235, 50, 30, 235)),
    (52, (200, 0, 120, 245)),
    (60, (190, 60, 255, 250)),
)
_MIN_DBZ = 7


@cache
def _map_data() -> dict[str, Any]:
    with (_DIR / "frontend" / "radar_map.json").open(encoding="utf-8") as file:
        return json.load(file)


@cache
def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(_DIR / "radar_font.ttf"), size)


def _colours(dbz: np.ndarray) -> np.ndarray:
    """RGBA for dBZ values."""
    levels = [stop[0] for stop in _STOPS]
    value = np.nan_to_num(dbz, nan=-99.0, neginf=-99.0)
    rgba = np.stack(
        [np.interp(value, levels, [stop[1][ch] for stop in _STOPS]) for ch in range(4)], axis=-1
    )
    rgba[value < _MIN_DBZ] = 0
    return rgba.astype(np.uint8)


class _View:
    """The square of the radar grid that the image shows."""

    def __init__(self, radar: Radar, radius_km: float) -> None:
        self.grid = radar.grid
        self.half = radius_km * 1000 / radar.grid.pixel_m
        self.col, self.row = (
            float(v) for v in radar.grid.to_pixels(radar.latitude, radar.longitude)
        )

    @property
    def box(self) -> tuple[float, float, float, float]:
        return (
            self.col - self.half,
            self.row - self.half,
            self.col + self.half,
            self.row + self.half,
        )

    def points(self, lat: Any, lon: Any, size: int) -> np.ndarray:
        """Image x, y for coordinates."""
        col, row = self.grid.to_pixels(lat, lon)
        scale = size / (2 * self.half)
        return np.stack(
            [(col - self.col + self.half) * scale, (row - self.row + self.half) * scale], axis=-1
        )


def _draw_map(view: _View) -> Image.Image:
    """Land, coast and borders, drawn at double size for smooth lines."""
    size = SIZE * 2
    image = Image.new("RGB", (size, size), _SEA)
    draw = ImageDraw.Draw(image)

    def line(flat: list[float]) -> list[tuple[float, float]] | None:
        xy = view.points(np.array(flat[1::2]), np.array(flat[0::2]), size)
        low, high = xy.min(axis=0), xy.max(axis=0)
        if (high < 0).any() or (low > size).any():
            return None
        return [tuple(p) for p in xy.tolist()]

    data = _map_data()
    for key, fill in (("land", _LAND), ("lakes", _SEA)):
        for flat in data[key]:
            if points := line(flat):
                draw.polygon(points, fill=fill)
                draw.line(points, fill=_COAST, width=2)
    for flat in data["borders"]:
        if points := line(flat):
            draw.line(points, fill=_BORDER, width=2)
    return image.resize((SIZE, SIZE), Image.Resampling.LANCZOS)


def _draw_labels(view: _View) -> Image.Image:
    """Town names (most important first, as many as fit) and the location."""
    layer = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    font = _font(14)
    centre = SIZE / 2
    taken = [(centre - 12, centre - 12, centre + 12, centre + 12)]
    for name, lat, lon in _map_data()["cities"]:
        x, y = view.points(lat, lon, SIZE).tolist()
        box = draw.textbbox((x + 6, y), name, font=font, anchor="lm")
        area = (x - 10, box[1] - 6, box[2] + 10, box[3] + 6)
        if x < 4 or box[1] < 4 or box[2] > SIZE - 4 or box[3] > SIZE - _BAR - 4:
            continue
        if any(
            area[0] < t[2] and t[0] < area[2] and area[1] < t[3] and t[1] < area[3] for t in taken
        ):
            continue
        taken.append(area)
        draw.ellipse((x - 2, y - 2, x + 2, y + 2), fill=_TEXT)
        draw.text(
            (x + 6, y),
            name,
            font=font,
            anchor="lm",
            fill=_TEXT,
            stroke_width=2,
            stroke_fill=(*_SEA, 200),
        )
    draw.ellipse((centre - 7, centre - 7, centre + 7, centre + 7), outline=_SEA, width=5)
    draw.ellipse((centre - 6, centre - 6, centre + 6, centre + 6), outline=_HOME, width=3)
    return layer


def _draw_bar(image: Image.Image, frames: list[RadarFrame], index: int, tz: tzinfo) -> None:
    """Time of the frame, and where it is in the animation."""
    draw = ImageDraw.Draw(image)
    top = SIZE - _BAR
    draw.rectangle((0, top, SIZE, SIZE), fill=_SEA)
    frame = frames[index]
    newest = max(f.time for f in frames if not f.forecast)
    colour = _FORECAST if frame.forecast else _TEXT
    minutes = round((frame.time - newest).total_seconds() / 60)
    label = f"{frame.time.astimezone(tz):%H:%M}" + (f"  +{minutes} min" if minutes > 0 else "")
    middle = top + _BAR // 2
    draw.text((12, middle), label, font=_font(18), anchor="lm", fill=colour)
    draw.text((SIZE - 12, middle), "DMI", font=_font(14), anchor="rm", fill=_TEXT_DIM)
    left, step = 170, min(24, 340 / len(frames))
    gap = 4 if step > 10 else 2
    for i, other in enumerate(frames):
        x = left + i * step
        fill = _FORECAST if other.forecast else _TEXT
        if i <= index:
            draw.rectangle((x, middle - 3, x + step - gap, middle + 3), fill=fill)
        else:
            draw.rectangle((x, middle - 1, x + step - gap, middle + 1), fill=_BORDER)


def _palette(frame: Image.Image) -> Image.Image:
    """One palette for all frames: the map's own colours plus every rain colour.

    Built from the rain scale rather than from the frames, so that a small red
    cell is not dropped for being rare.
    """
    base = frame.quantize(96, method=Image.Quantize.MEDIANCUT).getpalette()[: 96 * 3]
    rain = _colours(np.linspace(_MIN_DBZ, 60, 72)).astype(float)
    alpha = rain[:, 3:] / 255
    colours = [_SEA, _LAND, _COAST, _TEXT, _TEXT_DIM, _HOME, _FORECAST, _BORDER]
    for background in (_SEA, _LAND):
        mixed = rain[:, :3] * alpha + np.array(background) * (1 - alpha)
        colours += [tuple(c) for c in mixed.round().astype(int).tolist()]
    flat = [*base, *(v for colour in colours for v in colour)]
    image = Image.new("P", (1, 1))
    image.putpalette(flat + flat[:3] * (256 - len(flat) // 3))
    return image


def render_radar(radar: Radar, radius_km: float, tz: tzinfo) -> bytes:
    """Animated GIF of the history and, if the motion is known, the next hour."""
    view = _View(radar, radius_km)
    base, labels = _draw_map(view), _draw_labels(view)
    frames = [*radar.frames, *radar.forecast_frames()]
    newest = len(radar.frames) - 1

    images = []
    for index, frame in enumerate(frames):
        table = _colours(frame.dbz_table)
        table[NODATA] = _NO_COVERAGE
        rain = Image.fromarray(table[frame.raw]).resize(
            (SIZE, SIZE), Image.Resampling.BILINEAR, box=view.box
        )
        image = base.convert("RGBA")
        image.alpha_composite(rain)
        image.alpha_composite(labels)
        image = image.convert("RGB")
        _draw_bar(image, frames, index, tz)
        images.append(image)

    palette = _palette(images[0])
    images = [i.quantize(palette=palette, dither=Image.Dither.NONE) for i in images]
    # A long history plays faster, so that a round stays within about 15 seconds.
    normal = max(250, min(450, 11000 // len(images)))
    durations = [1200 if i in (newest, len(images) - 1) else normal for i in range(len(images))]
    out = io.BytesIO()
    images[0].save(
        out,
        "GIF",
        save_all=True,
        append_images=images[1:],
        duration=durations,
        loop=0,
        optimize=False,
    )
    return out.getvalue()


def frame_png(frame: RadarFrame) -> bytes:
    """One radar image as a transparent PNG on the radar's own grid, for the card."""
    table = _colours(frame.dbz_table)
    table[NODATA] = (128, 128, 128, 80)  # suits both the light and the dark map
    raw = frame.raw
    image = Image.frombytes("P", (raw.shape[1], raw.shape[0]), raw.tobytes())
    image.putpalette(table[:, :3].tobytes())
    out = io.BytesIO()
    image.save(out, "PNG", transparency=table[:, 3].tobytes(), compress_level=6)
    return out.getvalue()
