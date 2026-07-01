#!/usr/bin/env python3
"""Render a hand-drawn-style level *sketch* directly from a level JSON spec.

Sub-project B. Instead of stylizing a game screenshot (which traces every tile
silhouette and so sits in a different distribution from what a person actually
draws), we render the sketch straight from the ground-truth JSON at the
*abstraction level a human sketches at*.

STYLE BANK (domain diversity). A real user won't draw enemies as a circle with
two eyes, or mark the floor with diagonal hatching — they have their own
conventions. So instead of one fixed look, each sketch samples a `Style`: a
config that picks, per element, *how* it is drawn (glyph variant for ground,
platform, enemy, coin, chest, door, water, the start marker), plus pen width,
line wobbliness, stroke passes, and colour vs monochrome. Content is identical
across styles (it's pinned to the JSON); only the *style* changes. Rendering the
same level with different seeds therefore yields the same content in many
different hand styles — the multi-style augmentation that makes the model's
content representation style-invariant (the same JSON target across styles is the
supervision that pulls them together).

Colour legend (semantics carried by colour; shapes vary by style):
    ground / platform  near-black     enemy       red
    player start       green          coin        gold
    save door          teal           chest       brown
    exit door          blue           water       blue
Monochrome styles drop colour and rely on shape/position (like a real pencil
sketch); colours are also lightly jittered per style.

Usage:
    python3 tools/render_sketch.py one dataset/levels/level000.json out.png

    # batch a folder of specs, K variants each (each variant a different STYLE).
    # Sketches written in place next to the specs unless --out is given.
    python3 tools/render_sketch.py batch --src dataset/levels --variants 3 --seed 7 \
        --style-manifest dataset/sketch_styles.json

    python3 tools/render_sketch.py selfcheck
"""
import os
import json
import glob
import math
import random
import zlib
import argparse
from dataclasses import dataclass

from PIL import Image, ImageDraw

# Supersample factor: draw big, downsample with antialiasing for smooth strokes.
SS = 2

# Default whiteboard canvas (16:9, matching the level + the user's drawing screen).
DEFAULT_SIZE = (1024, 576)

# How many rows a `platform` slab is drawn as (mirrors the converter).
PLATFORM_THICKNESS = 2

WHITE = (255, 255, 255)

# Semantic colour legend (the base; styles jitter it or go monochrome).
PALETTE = {
    "terrain": (35, 35, 40),
    "spawn":   (40, 160, 55),
    "enemy":   (205, 45, 45),
    "coin":    (220, 170, 30),
    "chest":   (140, 90, 45),
    "save":    (30, 150, 150),
    "exit":    (60, 90, 200),
    "water":   (70, 120, 210),
}


# ──────────────────────────────────────────────────────────────────────────────
# Style: the per-sketch drawing style (the "domain")
# ──────────────────────────────────────────────────────────────────────────────
def _jitter_color(c, rng, amt=20):
    return tuple(min(255, max(0, int(ch + rng.uniform(-amt, amt)))) for ch in c)


@dataclass
class Style:
    """How one sketch is drawn. Content is fixed by the JSON; this only controls
    appearance, so two styles of the same level share the same label."""
    width_scale: float          # pen thickness multiplier
    jitter_scale: float         # line wobbliness multiplier
    passes: int                 # 1 = single clean stroke, 2 = sketchy double
    mono: bool                  # pencil-only (no colour)
    ink: tuple                  # mono ink colour
    palette: dict               # per-semantic colour (jittered) when not mono
    margin: float               # canvas margin fraction
    platform: str
    ground: str
    enemy: str
    coin: str
    chest: str
    door: str
    water: str
    spawn: str

    # glyph vocabularies (each axis is an independent style choice)
    PLATFORM = ("rect", "round", "shelf", "hatch")
    GROUND = ("diag", "vert", "outline", "scribble")
    ENEMY = ("eyes", "spiky", "triangle", "squiggle")
    COIN = ("ring", "ring_dot", "star", "diamond")
    CHEST = ("lid", "cross", "trapezoid")
    DOOR = ("arch", "rect", "knob", "trapezoid")
    WATER = ("waves", "ripples", "straight", "zigzag")
    SPAWN = ("S", "arrow", "flag", "star")

    @classmethod
    def sample(cls, rng, force_mono=False):
        mono = True if force_mono else (rng.random() < 0.25)
        ink = (rng.randint(20, 60),) * 3 if mono else (0, 0, 0)
        palette = {} if mono else {k: _jitter_color(v, rng) for k, v in PALETTE.items()}
        return cls(
            width_scale=rng.uniform(0.6, 1.8),
            jitter_scale=rng.uniform(0.4, 2.0),
            passes=rng.choice([1, 1, 2]),
            mono=mono, ink=ink, palette=palette,
            margin=rng.uniform(0.03, 0.09),
            platform=rng.choice(cls.PLATFORM),
            ground=rng.choice(cls.GROUND),
            enemy=rng.choice(cls.ENEMY),
            coin=rng.choice(cls.COIN),
            chest=rng.choice(cls.CHEST),
            door=rng.choice(cls.DOOR),
            water=rng.choice(cls.WATER),
            spawn=rng.choice(cls.SPAWN),
        )

    @classmethod
    def canonical(cls):
        """The original fixed look — useful as a reference / for tests."""
        return cls(1.0, 1.0, 2, False, (0, 0, 0), dict(PALETTE), 0.04,
                   "rect", "diag", "eyes", "ring_dot", "lid", "arch", "waves", "S")

    def color(self, key):
        return self.ink if self.mono else self.palette[key]

    def name(self):
        """Short style id (a domain label for downstream style-invariance work)."""
        return "%s-%s-%s-%s-%s-%s-%s-%s-%s-w%.1f-j%.1f-p%d" % (
            self.platform, self.ground, self.enemy, self.coin, self.chest,
            self.door, self.water, self.spawn, "mono" if self.mono else "col",
            self.width_scale, self.jitter_scale, self.passes)


@dataclass
class Pen:
    width: int
    jitter: float
    passes: int


# ──────────────────────────────────────────────────────────────────────────────
# tile <-> pixel mapping
# ──────────────────────────────────────────────────────────────────────────────
class Grid:
    """Maps tile (col,row) to canvas pixels. Uniform scale keeps tiles square; the
    level is centred with a (style-controlled) margin."""

    def __init__(self, width_tiles, height_tiles, size, margin=0.04):
        cw, ch = size
        m = margin * min(cw, ch)
        self.scale = min((cw - 2 * m) / width_tiles, (ch - 2 * m) / height_tiles)
        self.ox = (cw - self.scale * width_tiles) / 2
        self.oy = (ch - self.scale * height_tiles) / 2

    def corner(self, col, row):
        return (self.ox + col * self.scale, self.oy + row * self.scale)

    def center(self, col, row):
        return (self.ox + (col + 0.5) * self.scale, self.oy + (row + 0.5) * self.scale)


# ──────────────────────────────────────────────────────────────────────────────
# "rough" hand-drawn primitives
# ──────────────────────────────────────────────────────────────────────────────
def _rough_line(draw, p0, p1, color, width, rng, jitter, passes=2):
    """A wobbly line: endpoints nudged, interior points pushed off the straight
    path perpendicularly, drawn 1-2 times for a sketchy look."""
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy) or 1.0
    px, py = -dy / length, dx / length
    nseg = max(2, int(length // (16 * SS)))
    for _ in range(passes):
        e0 = (x0 + rng.uniform(-jitter, jitter), y0 + rng.uniform(-jitter, jitter))
        e1 = (x1 + rng.uniform(-jitter, jitter), y1 + rng.uniform(-jitter, jitter))
        pts = [e0]
        for i in range(1, nseg):
            t = i / nseg
            off = rng.gauss(0, jitter * 0.6)
            bx = e0[0] + (e1[0] - e0[0]) * t
            by = e0[1] + (e1[1] - e0[1]) * t
            pts.append((bx + px * off, by + py * off))
        pts.append(e1)
        draw.line(pts, fill=color, width=width, joint="curve")


def _rough_poly(draw, pts, color, width, rng, jitter, passes=2, closed=True):
    """A rough polygon/polyline — each edge is a rough line."""
    seq = list(pts) + [pts[0]] if closed else list(pts)
    for a, b in zip(seq, seq[1:]):
        _rough_line(draw, a, b, color, width, rng, jitter, passes)


def _rough_rect(draw, box, color, width, rng, jitter, passes=2):
    x0, y0, x1, y1 = box
    _rough_poly(draw, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)],
                color, width, rng, jitter, passes, closed=True)


def _rough_round_rect(draw, box, color, width, rng, jitter, passes=2):
    x0, y0, x1, y1 = box
    r = min(x1 - x0, y1 - y0) * 0.25
    pts = [(x0 + r, y0), (x1 - r, y0), (x1, y0 + r), (x1, y1 - r),
           (x1 - r, y1), (x0 + r, y1), (x0, y1 - r), (x0, y0 + r)]
    _rough_poly(draw, pts, color, width, rng, jitter, passes, closed=True)


def _rough_circle(draw, center, r, color, width, rng, jitter, closed=True):
    cx, cy = center
    n = 16
    start = rng.uniform(0, math.tau)
    span = math.tau * (1.0 if closed else rng.uniform(0.82, 0.95))
    pts = [(cx + math.cos(start + span * i / n) * (r + rng.uniform(-jitter, jitter)),
            cy + math.sin(start + span * i / n) * (r + rng.uniform(-jitter, jitter)))
           for i in range(n + 1)]
    draw.line(pts, fill=color, width=width, joint="curve")


def _star_points(cx, cy, R, r, n=5, rot=-math.pi / 2):
    return [(cx + math.cos(rot + math.pi * i / n) * (R if i % 2 == 0 else r),
             cy + math.sin(rot + math.pi * i / n) * (R if i % 2 == 0 else r))
            for i in range(2 * n)]


def _dot(draw, center, r, color):
    cx, cy = center
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=color)


# ──────────────────────────────────────────────────────────────────────────────
# element renderers — each dispatches on the style's glyph choice
# ──────────────────────────────────────────────────────────────────────────────
def _draw_S(draw, center, size, color, width, rng):
    cx, cy = center
    h, amp = size, size * 0.34
    pts = []
    for i in range(23):
        t = i / 22
        y = cy - h / 2 + h * t
        x = cx - amp * math.sin(2 * math.pi * t)        # -sin -> a real "S"
        pts.append((x + rng.uniform(-1, 1) * SS, y + rng.uniform(-1, 1) * SS))
    draw.line(pts, fill=color, width=width, joint="curve")


def _draw_ground(draw, grid, shape, floor_row, style, pen, rng):
    c0, c1, row = shape["col_start"], shape["col_end"], shape["row"]
    color = style.color("terrain")
    x0, y = grid.corner(c0, row)
    x1, _ = grid.corner(c1 + 1, row)
    fy = grid.corner(c0, floor_row + 1)[1]
    thin = max(1, pen.width - SS)
    _rough_line(draw, (x0, y), (x1, y), color, pen.width, rng, pen.jitter, pen.passes)  # top
    _rough_line(draw, (x0, y), (x0, fy), color, thin, rng, pen.jitter, 1)               # sides
    _rough_line(draw, (x1, y), (x1, fy), color, thin, rng, pen.jitter, 1)
    g = style.ground
    if g == "outline":
        _rough_line(draw, (x0, fy), (x1, fy), color, thin, rng, pen.jitter, 1)
    elif g == "diag":
        x, step = x0 + grid.scale * 0.5, grid.scale * 0.9
        while x < x1:
            _rough_line(draw, (x, y + grid.scale * 0.15),
                        (x - grid.scale * 0.5, min(fy, y + grid.scale)),
                        color, thin, rng, pen.jitter * 0.5, 1)
            x += step
    elif g == "vert":
        x, step = x0 + grid.scale * 0.8, grid.scale * 0.8
        while x < x1 - 1:
            _rough_line(draw, (x, y + grid.scale * 0.1), (x, min(fy, y + grid.scale * 1.2)),
                        color, thin, rng, pen.jitter * 0.5, 1)
            x += step
    elif g == "scribble":
        for _ in range(int((x1 - x0) / (grid.scale * 0.8)) + 1):
            sx = rng.uniform(x0, x1)
            sy = rng.uniform(y + grid.scale * 0.1, min(fy, y + grid.scale * 1.2))
            _rough_line(draw, (sx, sy),
                        (sx + rng.uniform(-grid.scale * 0.5, grid.scale * 0.5),
                         sy + rng.uniform(-grid.scale * 0.2, grid.scale * 0.2)),
                        color, thin, rng, pen.jitter * 0.6, 1)


def _draw_platform(draw, grid, shape, style, pen, rng):
    c0, c1, row = shape["col_start"], shape["col_end"], shape["row"]
    color = style.color("terrain")
    x0, y0 = grid.corner(c0, row)
    x1, y1 = grid.corner(c1 + 1, row + PLATFORM_THICKNESS)
    thin = max(1, pen.width - SS)
    p = style.platform
    if p == "round":
        _rough_round_rect(draw, (x0, y0, x1, y1), color, pen.width, rng, pen.jitter, pen.passes)
    elif p == "shelf":
        _rough_line(draw, (x0, y0), (x1, y0), color, pen.width, rng, pen.jitter, pen.passes)
        x, step = x0 + grid.scale * 0.5, grid.scale * 0.7
        while x < x1:
            _rough_line(draw, (x, y0), (x, y0 + grid.scale * 0.5), color, thin, rng,
                        pen.jitter * 0.6, 1)
            x += step
    elif p == "hatch":
        _rough_rect(draw, (x0, y0, x1, y1), color, pen.width, rng, pen.jitter, 1)
        x, step = x0 + grid.scale * 0.6, grid.scale * 0.6
        while x < x1:
            _rough_line(draw, (x, y1), (x - grid.scale * 0.4, y0), color, thin, rng,
                        pen.jitter * 0.5, 1)
            x += step
    else:  # rect
        _rough_rect(draw, (x0, y0, x1, y1), color, pen.width, rng, pen.jitter, pen.passes)


def _draw_enemy(draw, grid, col, row, style, pen, rng):
    cx, cy = grid.center(col, row)
    color = style.color("enemy")
    r = grid.scale * 0.34
    eye = max(1.5, pen.width * 0.7)
    e = style.enemy
    if e == "spiky":
        _rough_poly(draw, _star_points(cx, cy, r, r * 0.55, 8), color, pen.width, rng,
                    pen.jitter * 0.7, closed=True)
    elif e == "triangle":
        _rough_poly(draw, [(cx, cy - r), (cx + r, cy + r), (cx - r, cy + r)],
                    color, pen.width, rng, pen.jitter, closed=True)
        _dot(draw, (cx, cy), max(1.5, pen.width * 0.6), color)
    elif e == "squiggle":
        pts = [(cx - r + 2 * r * i / 6, cy + (r * 0.6 if i % 2 else -r * 0.6)) for i in range(7)]
        _rough_poly(draw, pts, color, pen.width, rng, pen.jitter, closed=False)
    else:  # eyes
        _rough_circle(draw, (cx, cy), r, color, pen.width, rng, pen.jitter)
        _dot(draw, (cx - r * 0.35, cy - r * 0.1), eye, color)
        _dot(draw, (cx + r * 0.35, cy - r * 0.1), eye, color)


def _draw_coin(draw, grid, col, row, style, pen, rng):
    cx, cy = grid.center(col, row)
    color = style.color("coin")
    R = grid.scale * 0.26
    c = style.coin
    if c == "star":
        _rough_poly(draw, _star_points(cx, cy, R, R * 0.45, 5), color, pen.width, rng,
                    pen.jitter * 0.6, closed=True)
    elif c == "diamond":
        _rough_poly(draw, [(cx, cy - R), (cx + R, cy), (cx, cy + R), (cx - R, cy)],
                    color, pen.width, rng, pen.jitter, closed=True)
    else:  # ring / ring_dot
        _rough_circle(draw, (cx, cy), R, color, pen.width, rng, pen.jitter)
        if c == "ring_dot":
            _dot(draw, (cx, cy), max(1.5, pen.width * 0.6), color)


def _draw_chest(draw, grid, col, row, style, pen, rng):
    cx, cy = grid.center(col, row)
    color = style.color("chest")
    s = grid.scale * 0.32
    thin = max(1, pen.width - SS)
    ch = style.chest
    if ch == "cross":
        _rough_rect(draw, (cx - s, cy - s * 0.7, cx + s, cy + s), color, pen.width, rng,
                    pen.jitter, pen.passes)
        _rough_line(draw, (cx - s, cy - s * 0.7), (cx + s, cy + s), color, thin, rng, pen.jitter, 1)
        _rough_line(draw, (cx + s, cy - s * 0.7), (cx - s, cy + s), color, thin, rng, pen.jitter, 1)
    elif ch == "trapezoid":
        _rough_poly(draw, [(cx - s * 0.7, cy - s * 0.7), (cx + s * 0.7, cy - s * 0.7),
                           (cx + s, cy + s), (cx - s, cy + s)], color, pen.width, rng,
                    pen.jitter, closed=True)
        _rough_line(draw, (cx - s * 0.8, cy - s * 0.05), (cx + s * 0.8, cy - s * 0.05),
                    color, thin, rng, pen.jitter, 1)
    else:  # lid
        _rough_rect(draw, (cx - s, cy - s * 0.7, cx + s, cy + s), color, pen.width, rng,
                    pen.jitter, pen.passes)
        _rough_line(draw, (cx - s, cy - s * 0.05), (cx + s, cy - s * 0.05), color, thin,
                    rng, pen.jitter, 1)
        _dot(draw, (cx, cy - s * 0.05), max(1.5, pen.width * 0.6), color)


def _draw_door(draw, grid, col, row, color, style, pen, rng):
    x0, y1 = grid.corner(col, row + 1)
    x1, _ = grid.corner(col + 1, row + 1)
    _, y0 = grid.corner(col, row - 1)
    top = y0 + grid.scale * 0.3
    knob = max(2, pen.width * 0.8)
    d = style.door
    if d == "trapezoid":
        tdx = (x1 - x0) * 0.15
        _rough_line(draw, (x0, y1), (x0 + tdx, top), color, pen.width, rng, pen.jitter, pen.passes)
        _rough_line(draw, (x1, y1), (x1 - tdx, top), color, pen.width, rng, pen.jitter, pen.passes)
        _rough_line(draw, (x0 + tdx, top), (x1 - tdx, top), color, pen.width, rng, pen.jitter, 1)
        return
    _rough_line(draw, (x0, y1), (x0, top), color, pen.width, rng, pen.jitter, pen.passes)  # sides
    _rough_line(draw, (x1, y1), (x1, top), color, pen.width, rng, pen.jitter, pen.passes)
    if d == "arch":
        arch = [(x0, top), ((x0 + x1) / 2, y0), (x1, top)]
        arch = [(x + rng.uniform(-1, 1) * SS, yy + rng.uniform(-1, 1) * SS) for x, yy in arch]
        draw.line(arch, fill=color, width=pen.width, joint="curve")
        _dot(draw, (x1 - grid.scale * 0.22, (y0 + y1) / 2), knob, color)
    elif d == "knob":
        _rough_line(draw, (x0, top), (x1, top), color, pen.width, rng, pen.jitter, pen.passes)
        _dot(draw, (x1 - grid.scale * 0.2, (top + y1) / 2), knob, color)
    else:  # rect
        _rough_line(draw, (x0, top), (x1, top), color, pen.width, rng, pen.jitter, pen.passes)
        _rough_line(draw, (x0, y1), (x1, y1), color, pen.width, rng, pen.jitter, 1)


def _draw_water(draw, grid, width_tiles, waterline_row, color, style, pen, rng):
    x0, y = grid.corner(0, waterline_row)
    x1, _ = grid.corner(width_tiles, waterline_row)
    thin = max(1, pen.width - SS)
    w = style.water
    if w == "ripples":
        n = max(4, int((x1 - x0) / (grid.scale * 0.9)))
        for i in range(n):
            x = x0 + (x1 - x0) * (i + 0.5) / n
            _rough_line(draw, (x - grid.scale * 0.25, y + grid.scale * 0.1),
                        (x + grid.scale * 0.25, y + grid.scale * 0.1),
                        color, thin, rng, pen.jitter * 0.5, 1)
        return
    bands = 1 if w == "zigzag" else 2
    for band in range(bands):
        yy = y + band * grid.scale * 0.45
        n = max(4, int((x1 - x0) / (14 * SS)))
        pts = []
        for i in range(n + 1):
            x = x0 + (x1 - x0) * i / n
            if w == "waves":
                dy = math.sin(i * 0.9 + band) * 3 * SS
            elif w == "zigzag":
                dy = 3 * SS if i % 2 else -3 * SS
            else:  # straight
                dy = 0
            pts.append((x, yy + dy + rng.uniform(-1, 1) * SS))
        draw.line(pts, fill=color, width=thin, joint="curve")


def _draw_spawn(draw, grid, col, row, style, pen, rng):
    cx, cy = grid.center(col, row)
    color = style.color("spawn")
    size = grid.scale * 1.1
    width = pen.width + SS
    s = style.spawn
    if s == "arrow":
        _rough_line(draw, (cx, cy - size * 0.6), (cx, cy + size * 0.2), color, width, rng,
                    pen.jitter, pen.passes)
        _rough_line(draw, (cx, cy + size * 0.2), (cx - size * 0.25, cy - size * 0.1), color,
                    width, rng, pen.jitter, 1)
        _rough_line(draw, (cx, cy + size * 0.2), (cx + size * 0.25, cy - size * 0.1), color,
                    width, rng, pen.jitter, 1)
    elif s == "flag":
        _rough_line(draw, (cx - size * 0.2, cy + size * 0.5), (cx - size * 0.2, cy - size * 0.5),
                    color, width, rng, pen.jitter, pen.passes)
        _rough_poly(draw, [(cx - size * 0.2, cy - size * 0.5), (cx + size * 0.3, cy - size * 0.3),
                           (cx - size * 0.2, cy - size * 0.1)], color, width, rng, pen.jitter,
                    closed=True)
    elif s == "star":
        _rough_poly(draw, _star_points(cx, cy, size * 0.45, size * 0.2, 5), color, width, rng,
                    pen.jitter * 0.6, closed=True)
    else:  # S
        _draw_S(draw, (cx, cy), size, color, width, rng)


# ──────────────────────────────────────────────────────────────────────────────
# top-level render
# ──────────────────────────────────────────────────────────────────────────────
def render_sketch(spec, seed=0, size=DEFAULT_SIZE, mono=False, style=None):
    """Render `spec` to a hand-drawn-style PIL.Image. If `style` is None one is
    sampled from `seed` (so different seeds -> different styles); `mono=True`
    forces a pencil-only style."""
    rng = random.Random(seed)
    if style is None:
        style = Style.sample(rng, force_mono=mono)

    cw, ch = size
    img = Image.new("RGB", (cw * SS, ch * SS), WHITE)
    draw = ImageDraw.Draw(img)
    grid = Grid(spec["width_tiles"], spec["height_tiles"], (cw * SS, ch * SS), style.margin)

    base_w = grid.scale * 0.13
    pen = Pen(max(SS, int(round(base_w * style.width_scale))),
              grid.scale * 0.07 * style.jitter_scale, style.passes)

    floor_row = min(spec["waterline_row"] - 1, spec["height_tiles"] - 1)

    if spec.get("has_water", True):
        _draw_water(draw, grid, spec["width_tiles"], spec["waterline_row"],
                    style.color("water"), style, pen, rng)

    for s in spec.get("terrain_shapes", []):
        if s["type"] == "ground":
            _draw_ground(draw, grid, s, floor_row, style, pen, rng)
        elif s["type"] == "platform":
            _draw_platform(draw, grid, s, style, pen, rng)

    for it in spec.get("items", []):
        if it["type"] == "coin":
            _draw_coin(draw, grid, it["col"], it["row"], style, pen, rng)
        elif it["type"] == "chest":
            _draw_chest(draw, grid, it["col"], it["row"], style, pen, rng)

    for e in spec.get("enemies", []):
        _draw_enemy(draw, grid, e["col"], e["row"], style, pen, rng)

    sd, ed = spec.get("save_door"), spec.get("exit_door")
    if sd:
        _draw_door(draw, grid, sd["col"], sd["row"], style.color("save"), style, pen, rng)
    if ed:
        _draw_door(draw, grid, ed["col"], ed["row"], style.color("exit"), style, pen, rng)

    sp = spec["player_spawn"]
    _draw_spawn(draw, grid, sp["col"], sp["row"], style, pen, rng)

    return img.resize((cw, ch), Image.LANCZOS)


# ──────────────────────────────────────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────────────────────────────────────
def _parse_size(s):
    w, h = s.lower().split("x")
    return int(w), int(h)


def _variant_seed(stem, seed, k):
    # deterministic, distinct per (level, variant); crc32 is a stable string hash
    return (seed * 1_000_003 + zlib.crc32(stem.encode()) + k) & 0x7FFFFFFF


def render_one(json_path, out_path, seed=0, size=DEFAULT_SIZE, mono=False):
    with open(json_path) as f:
        spec = json.load(f)
    render_sketch(spec, seed=seed, size=size, mono=mono).save(out_path)
    return out_path


def render_batch(src, out=None, variants=1, seed=7, size=DEFAULT_SIZE, mono=False,
                 style_manifest=None):
    """Render every src/*.json to `out` (default: in place). Each variant uses a
    distinct seed, so the K variants of a level come out in K different STYLES.
    With `style_manifest`, also write {sketch.png: style_name} there (a domain
    label per image, for style-invariance training)."""
    out = out or src
    os.makedirs(out, exist_ok=True)
    paths = sorted(glob.glob(os.path.join(src, "*.json")))
    n, styles = 0, {}
    for p in paths:
        stem = os.path.splitext(os.path.basename(p))[0]
        with open(p) as f:
            spec = json.load(f)
        for k in range(variants):
            tag = stem if variants == 1 else "%s_v%d" % (stem, k)
            s = _variant_seed(stem, seed, k)
            render_sketch(spec, seed=s, size=size, mono=mono).save(
                os.path.join(out, tag + ".png"))
            if style_manifest is not None:
                styles[tag + ".png"] = Style.sample(random.Random(s), force_mono=mono).name()
            n += 1
    if style_manifest is not None:
        with open(style_manifest, "w") as f:
            json.dump(styles, f, indent=2)
    print("rendered %d sketches from %d specs -> %s" % (n, len(paths), out))
    return n


def _selfcheck():
    spec = {
        "name": "t", "biome": "GrassLand", "width_tiles": 32, "height_tiles": 18,
        "waterline_row": 17, "has_water": True, "player_spawn": {"col": 2, "row": 13},
        "terrain_shapes": [
            {"type": "ground", "row": 14, "col_start": 0, "col_end": 6},
            {"type": "platform", "row": 9, "col_start": 12, "col_end": 16},
        ],
        "props": [], "items": [{"type": "coin", "col": 13, "row": 8},
                               {"type": "chest", "col": 20, "row": 4}],
        "enemies": [{"col": 14, "row": 8}],
        "save_door": {"col": 1, "row": 13, "target_scene": ""},
        "exit_door": {"col": 31, "row": 13, "target_scene": ""},
    }
    a = render_sketch(spec, seed=1)
    b = render_sketch(spec, seed=1)
    assert a.size == DEFAULT_SIZE, a.size
    assert a.tobytes() == b.tobytes(), "same seed must be deterministic"
    assert a.tobytes() != render_sketch(spec, seed=2).tobytes(), "different seed should differ"
    # many seeds -> several distinct styles
    names = {Style.sample(random.Random(i)).name() for i in range(20)}
    assert len(names) >= 5, ("too few styles", names)
    import numpy as np
    arr = np.asarray(a)
    assert (arr < 250).any(axis=2).mean() > 0.01, "sketch looks blank"
    print("render_sketch self-check OK  (%d distinct styles / 20 seeds)" % len(names))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    o = sub.add_parser("one", help="render a single spec")
    o.add_argument("json_path")
    o.add_argument("out_path")
    o.add_argument("--seed", type=int, default=0)
    o.add_argument("--size", type=_parse_size, default=DEFAULT_SIZE)
    o.add_argument("--mono", action="store_true")

    b = sub.add_parser("batch", help="render a folder of specs (in place by default)")
    b.add_argument("--src", default="dataset/levels")
    b.add_argument("--out", default=None, help="output dir (default: alongside --src)")
    b.add_argument("--variants", type=int, default=1)
    b.add_argument("--seed", type=int, default=7)
    b.add_argument("--size", type=_parse_size, default=DEFAULT_SIZE)
    b.add_argument("--mono", action="store_true", help="force all sketches pencil-only")
    b.add_argument("--style-manifest", default=None,
                   help="also write {sketch.png: style_name} JSON here")

    sub.add_parser("selfcheck")
    args = ap.parse_args()

    if args.cmd == "one":
        print("wrote", render_one(args.json_path, args.out_path,
                                  args.seed, args.size, args.mono))
    elif args.cmd == "batch":
        render_batch(args.src, args.out, args.variants, args.seed, args.size, args.mono,
                     args.style_manifest)
    else:
        _selfcheck()


if __name__ == "__main__":
    main()
