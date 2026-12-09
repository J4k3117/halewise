# SPDX-License-Identifier: AGPL-3.0-only

"""Neutral drawn silhouettes for the demo's progress photos (no real people, no new dependencies).

A figure is a handful of smooth polygons built from a parametric body outline: ``fat`` (1 = start of the cut,
0 = lean) widens waist, hips, thighs and belly. The same geometry renders as SVG (:func:`render_svg`) and as PNG
(:func:`render_png`, a small scanline rasterizer with anti-aliasing and a pure-Python PNG encoder on ``zlib``).
"""

import math
import struct
import zlib
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Final, Literal

type Pose = Literal["front", "side"]
type Point = tuple[float, float]
type Color = tuple[int, int, int]

WIDTH: Final = 360
HEIGHT: Final = 540
SUBSAMPLES: Final = 4
"""Sub-rows per pixel row (vertical anti-aliasing); horizontal edges are covered exactly."""
CURVE_STEPS: Final = 6
"""Points per segment of the smoothed outlines."""

BACKGROUND_TOP: Final[Color] = (222, 218, 211)
BACKGROUND_BOTTOM: Final[Color] = (196, 191, 182)
FIGURE: Final[Color] = (74, 79, 88)
ARM: Final[Color] = (92, 98, 108)
SHADOW: Final[Color] = (150, 145, 137)


@dataclass(frozen=True, slots=True)
class Layer:
    """Polygons filled with one color (their union; ``opacity`` below 1 for soft shapes)."""

    polygons: tuple[tuple[Point, ...], ...]
    color: Color
    opacity: float = 1.0


@dataclass(frozen=True, slots=True)
class Scene:
    """A picture: a vertical background gradient and layers painted in order."""

    width: int
    height: int
    top: Color
    bottom: Color
    layers: tuple[Layer, ...] = field(default=())


# --------------------------------------------------------------------------------------------------
# Geometry
# --------------------------------------------------------------------------------------------------
def _catmull(p0: float, p1: float, p2: float, p3: float, t: float) -> float:
    """One coordinate of a Catmull-Rom segment from ``p1`` (t=0) to ``p2`` (t=1)."""
    return 0.5 * (
        2 * p1
        + (p2 - p0) * t
        + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
        + (3 * p1 - p0 - 3 * p2 + p3) * t * t * t
    )


def smooth(points: Sequence[Point], steps: int = CURVE_STEPS) -> tuple[Point, ...]:
    """Return a closed Catmull-Rom curve through ``points``."""
    count = len(points)
    result: list[Point] = []
    for index in range(count):
        p0, p1, p2, p3 = (points[(index + offset) % count] for offset in (-1, 0, 1, 2))
        for step in range(steps):
            t = step / steps
            result.append((_catmull(p0[0], p1[0], p2[0], p3[0], t), _catmull(p0[1], p1[1], p2[1], p3[1], t)))
    return tuple(result)


def ellipse(cx: float, cy: float, rx: float, ry: float, steps: int = 48) -> tuple[Point, ...]:
    """Return an ellipse as polygon."""
    return tuple(
        (cx + rx * math.cos(2 * math.pi * k / steps), cy + ry * math.sin(2 * math.pi * k / steps))
        for k in range(steps)
    )


def _mirror(cx: float, half: Sequence[Point]) -> list[Point]:
    """Right half (offsets from ``cx``) top to bottom -> closed outline: right side down, left side up."""
    right = [(cx + dx, y) for dx, y in half]
    left = [(cx - dx, y) for dx, y in reversed(half)]
    return right + left


def _transform(polygon: Sequence[Point], dx: float, dy: float, scale: float, cx: float) -> tuple[Point, ...]:
    """Scale around ``(cx, bottom of the figure)`` and shift."""
    ground = 524.0
    return tuple((cx + (x - cx) * scale + dx, ground + (y - ground) * scale + dy) for x, y in polygon)


def front_figure(fat: float, cx: float = 180.0) -> list[tuple[Point, ...]]:
    """Polygons of a figure facing the camera; ``fat`` in ``[0, 1]`` (1 = heavier)."""
    f = min(max(fat, 0.0), 1.0)
    torso = [  # right half: offsets from the centre line, top to bottom, ending at the crotch
        (15 + 2 * f, 106),
        (18 + 3 * f, 122),
        (34 + 3 * f, 132),
        (56 + 2 * f, 140),
        (66 + 2 * f, 152),
        (61 + 3 * f, 196),
        (58 + 7 * f, 226),
        (46 + 19 * f, 284),
        (50 + 19 * f, 314),
        (58 + 12 * f, 350),
        (56 + 10 * f, 390),
        (43 + 5 * f, 446),
        (43 + 4 * f, 474),
        (25, 510),
        (32, 524),
        (7, 524),
        (10, 508),
        (13 + 1 * f, 474),
        (11 + 2 * f, 446),
        (max(6 - 5 * f, 1.0), 398),
        (0, 370),
    ]
    arm = [
        (64 + 2 * f, 142),
        (81 + 4 * f, 162),
        (86 + 6 * f, 214),
        (89 + 6 * f, 262),
        (95 + 4 * f, 304),
        (99 + 2 * f, 338),
        (104, 362),
        (97, 382),
        (88, 372),
        (86, 338),
        (80 + 3 * f, 304),
        (73 + 5 * f, 262),
        (69 + 5 * f, 214),
        (63 + 3 * f, 196),
    ]
    right_arm = [(cx + dx, y) for dx, y in arm]
    left_arm = [(cx - dx, y) for dx, y in arm]
    return [
        ellipse(cx, 70, 28, 36),
        smooth(_mirror(cx, torso)),
        smooth(right_arm),
        smooth(left_arm),
    ]


def side_figure(fat: float, cx: float = 180.0) -> tuple[list[tuple[Point, ...]], tuple[Point, ...]]:
    """Polygons of a figure in profile (facing right) and its arm; ``fat`` in ``[0, 1]`` (1 = heavier)."""
    f = min(max(fat, 0.0), 1.0)
    body = [  # clockwise from the front of the neck
        (14, 104),
        (15 + 1 * f, 124),
        (30 + 5 * f, 160),
        (33 + 7 * f, 204),
        (24 + 24 * f, 262),
        (24 + 31 * f, 298),
        (21 + 22 * f, 334),
        (18 + 9 * f, 364),
        (21 + 5 * f, 400),
        (17 + 2 * f, 446),
        (14, 482),
        (11, 512),
        (40, 518),
        (40, 525),
        (-12, 525),
        (-9, 506),
        (-18 - 3 * f, 466),
        (-14, 442),
        (-22 - 5 * f, 400),
        (-32 - 10 * f, 362),
        (-24 - 5 * f, 318),
        (-27 - 3 * f, 254),
        (-31 - 3 * f, 184),
        (-14, 128),
        (-11, 104),
    ]
    arm = [
        (-15, 140),
        (14 + 2 * f, 140),
        (16 + 3 * f, 204),
        (13 + 3 * f, 262),
        (19 + 2 * f, 312),
        (23, 354),
        (13, 372),
        (5, 352),
        (0, 312),
        (-6 - 2 * f, 262),
        (-12 - 2 * f, 204),
    ]
    return (
        [ellipse(cx + 5, 70, 31, 36), smooth([(cx + dx, y) for dx, y in body])],
        smooth([(cx + dx, y) for dx, y in arm]),
    )


def scene(pose: Pose, fat: float, *, dx: float = 0.0, scale: float = 1.0, light: float = 0.0) -> Scene:
    """Return the picture of one progress photo.

    Args:
        pose: ``front`` or ``side``.
        fat: Body fat look in ``[0, 1]`` (1 = start of the cut).
        dx: Horizontal shift in pixels (the person never stands at exactly the same spot).
        scale: Size factor (distance to the camera).
        light: Brightness change of the background in ``[-1, 1]``.
    """
    cx = WIDTH / 2
    if pose == "front":
        figure, arm = front_figure(fat, cx), None
    else:
        figure, arm = side_figure(fat, cx)
    polygons = tuple(_transform(polygon, dx, 0.0, scale, cx) for polygon in figure)
    shadow = _transform(ellipse(cx, 526, 70 + 14 * fat, 9), dx, 0.0, scale, cx)
    layers = [Layer((shadow,), SHADOW, 0.55), Layer(polygons, FIGURE)]
    if arm is not None:  # a lighter arm, so it stays visible in front of the body
        layers.append(Layer((_transform(arm, dx, 0.0, scale, cx),), ARM))

    def shade(color: Color) -> Color:
        red, green, blue = (min(255, max(0, round(channel + 14 * light))) for channel in color)
        return red, green, blue

    return Scene(
        width=WIDTH,
        height=HEIGHT,
        top=shade(BACKGROUND_TOP),
        bottom=shade(BACKGROUND_BOTTOM),
        layers=tuple(layers),
    )


# --------------------------------------------------------------------------------------------------
# SVG
# --------------------------------------------------------------------------------------------------
def _hex(color: Color) -> str:
    return "#{:02x}{:02x}{:02x}".format(*color)


def render_svg(picture: Scene) -> str:
    """Return the picture as SVG document."""
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{picture.width}" height="{picture.height}" '
        f'viewBox="0 0 {picture.width} {picture.height}">',
        '<defs><linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{_hex(picture.top)}"/>'
        f'<stop offset="1" stop-color="{_hex(picture.bottom)}"/></linearGradient></defs>',
        f'<rect width="{picture.width}" height="{picture.height}" fill="url(#bg)"/>',
    ]
    for layer in picture.layers:
        path = " ".join(
            "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y in polygon) + " Z" for polygon in layer.polygons
        )
        opacity = f' fill-opacity="{layer.opacity:g}"' if layer.opacity < 1 else ""
        parts.append(f'<path d="{path}" fill="{_hex(layer.color)}"{opacity}/>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


# --------------------------------------------------------------------------------------------------
# Raster
# --------------------------------------------------------------------------------------------------
type Edge = tuple[float, float, float, float]
"""``(y_top, y_bottom, x at y_top, dx/dy)`` of a non-horizontal polygon edge."""


def _edges(polygon: Sequence[Point]) -> list[Edge]:
    edges: list[Edge] = []
    for index, (x0, y0) in enumerate(polygon):
        x1, y1 = polygon[(index + 1) % len(polygon)]
        if y0 == y1:
            continue
        if y0 > y1:
            x0, y0, x1, y1 = x1, y1, x0, y0
        edges.append((y0, y1, x0, (x1 - x0) / (y1 - y0)))
    return edges


def _row_buckets(polygon: Sequence[Point], height: int) -> list[list[Edge]]:
    """Edges per pixel row they touch (so each sub-row only tests a few edges)."""
    buckets: list[list[Edge]] = [[] for _ in range(height)]
    for edge in _edges(polygon):
        first = max(0, math.floor(edge[0]))
        last = min(height - 1, math.floor(edge[1]))
        for row in range(first, last + 1):
            buckets[row].append(edge)
    return buckets


def _spans(edges: Sequence[Edge], y: float) -> list[tuple[float, float]]:
    """Inside intervals of one polygon on the line ``y`` (even-odd rule)."""
    xs = sorted(x + (y - top) * slope for top, bottom, x, slope in edges if top <= y < bottom)
    return [(xs[i], xs[i + 1]) for i in range(0, len(xs) - 1, 2)]


def _union(spans: list[tuple[float, float]]) -> list[tuple[float, float]]:
    spans.sort()
    merged: list[tuple[float, float]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            if end > merged[-1][1]:
                merged[-1] = (merged[-1][0], end)
        else:
            merged.append((start, end))
    return merged


def _coverage(
    layer_buckets: Sequence[list[list[Edge]]], row: int, width: int
) -> tuple[list[float], int, int]:
    """Coverage (0..1) of one pixel row by a layer, plus the touched x range ``[lo, hi)``."""
    diff = [0.0] * (width + 1)
    edge_part = [0.0] * (width + 1)
    weight = 1.0 / SUBSAMPLES
    lo, hi = width, 0
    for sub in range(SUBSAMPLES):
        y = row + (sub + 0.5) / SUBSAMPLES
        spans: list[tuple[float, float]] = []
        for buckets in layer_buckets:
            if buckets[row]:
                spans.extend(_spans(buckets[row], y))
        for start, end in _union(spans):
            start, end = max(0.0, start), min(float(width), end)
            if end <= start:
                continue
            first, last = int(start), int(end)
            lo, hi = min(lo, first), max(hi, min(width, last + 1))
            if first == last:
                edge_part[first] += (end - start) * weight
                continue
            edge_part[first] += (first + 1 - start) * weight
            diff[first + 1] += weight
            diff[last] -= weight
            edge_part[last] += (end - last) * weight
    coverage = [0.0] * width
    running = 0.0
    for x in range(lo, hi):
        running += diff[x]
        coverage[x] = min(1.0, running + edge_part[x])
    return coverage, lo, hi


def rasterize(picture: Scene) -> bytes:
    """Return the raw RGB rows of the picture, each prefixed with PNG filter byte 0."""
    width, height = picture.width, picture.height
    layers = [
        ([_row_buckets(polygon, height) for polygon in layer.polygons], layer) for layer in picture.layers
    ]
    out = bytearray()
    for row in range(height):
        t = row / max(1, height - 1)
        background = [round(a + (b - a) * t) for a, b in zip(picture.top, picture.bottom, strict=True)]
        pixels = bytearray(bytes(background) * width)
        for buckets, layer in layers:
            coverage, lo, hi = _coverage(buckets, row, width)
            red, green, blue = layer.color
            for x in range(lo, hi):
                alpha = coverage[x] * layer.opacity
                if alpha <= 0:
                    continue
                i = 3 * x
                if alpha >= 1:
                    pixels[i], pixels[i + 1], pixels[i + 2] = red, green, blue
                else:
                    keep = 1 - alpha
                    pixels[i] = round(pixels[i] * keep + red * alpha)
                    pixels[i + 1] = round(pixels[i + 1] * keep + green * alpha)
                    pixels[i + 2] = round(pixels[i + 2] * keep + blue * alpha)
        out.append(0)
        out += pixels
    return bytes(out)


def _chunk(kind: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    )


def encode_png(width: int, height: int, rows: bytes) -> bytes:
    """Return an 8-bit RGB PNG of filtered ``rows`` (see :func:`rasterize`)."""
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(rows, 9))
        + _chunk(b"IEND", b"")
    )


def render_png(picture: Scene) -> bytes:
    """Return the picture as PNG file content."""
    return encode_png(picture.width, picture.height, rasterize(picture))
