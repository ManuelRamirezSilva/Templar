#!/usr/bin/env python3
"""Render a hand-drawn-style level *sketch* directly from a level JSON spec.

Sub-project B. Instead of stylizing a game screenshot (which traces every tile
silhouette and so sits in a different distribution from what a person actually
draws), we render the sketch straight from the ground-truth JSON at the
*abstraction level a human sketches at*: rough boxes for platforms, a long
hatched baseline for ground, an "S" for the player start, simple creature/coin/
chest icons, colour-coded doors, and a wavy waterline — all drawn with jittered,
multi-pass "rough" strokes on a white whiteboard canvas.

This gives perfect sketch<->label correspondence for free, costs no GPU, and —
crucially — matches the abstraction and colour-legend convention the real user
will draw with, which is the main lever against the synthetic->real domain gap.

Colour legend (what the model learns colour -> class from):
    ground / platform  near-black     enemy       red
    player start "S"   green          coin        gold
    save door          teal           chest       brown
    exit door          blue           water       blue

Usage:
    # one spec -> one sketch
    python3 tools/render_sketch.py one dataset/levels/level000.json out.png

    # batch a folder of specs, K jittered variants each (augmentation)
    python3 tools/render_sketch.py batch --src dataset/levels --out dataset/sketches \
        --variants 3 --seed 7 --size 1024x576

    python3 tools/render_sketch.py selfcheck
"""
import os
import sys
import json
import glob
import math
import random
import zlib
import argparse
import shutil

from PIL import Image, ImageDraw

# Supersample factor: draw big, downsample with antialiasing for smooth strokes.
SS = 2

# Default whiteboard canvas (16:9, matching the level + the user's drawing screen).
DEFAULT_SIZE = (1024, 576)

# How many rows a `platform` slab is drawn as (mirrors the converter).
PLATFORM_THICKNESS = 2

WHITE = (255, 255, 255)

# Semantic colour legend. `mono=True` collapses everything to pencil grey.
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
MONO = (45, 45, 50)


# ──────────────────────────────────────────────────────────────────────────────
# tile <-> pixel mapping
# ──────────────────────────────────────────────────────────────────────────────
class Grid:
    """Maps tile (col,row) to canvas pixels. A uniform scale keeps tiles square
    and the level is centred with a small margin (a person rarely fills the
    sheet edge-to-edge)."""

    def __init__(self, width_tiles, height_tiles, size):
        cw, ch = size
        margin = 0.04 * min(cw, ch)
        self.scale = min((cw - 2 * margin) / width_tiles,
                         (ch - 2 * margin) / height_tiles)
        self.ox = (cw - self.scale * width_tiles) / 2
        self.oy = (ch - self.scale * height_tiles) / 2

    def corner(self, col, row):
        """Top-left pixel of a tile."""
        return (self.ox + col * self.scale, self.oy + row * self.scale)

    def center(self, col, row):
        return (self.ox + (col + 0.5) * self.scale,
                self.oy + (row + 0.5) * self.scale)


# ──────────────────────────────────────────────────────────────────────────────
# "rough" hand-drawn primitives
# ──────────────────────────────────────────────────────────────────────────────
def _rough_line(draw, p0, p1, color, width, rng, jitter, passes=2):
    """A wobbly line: endpoints nudged (overshoot), interior points pushed off
    the straight path perpendicularly, drawn 1-2 times for a sketchy look."""
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy) or 1.0
    px, py = -dy / length, dx / length            # unit perpendicular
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


def _rough_rect(draw, box, color, width, rng, jitter):
    """Four rough lines; endpoint jitter gives the corners a hand-drawn
    overshoot/gap. `box` = (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = box
    _rough_line(draw, (x0, y0), (x1, y0), color, width, rng, jitter)
    _rough_line(draw, (x1, y0), (x1, y1), color, width, rng, jitter)
    _rough_line(draw, (x1, y1), (x0, y1), color, width, rng, jitter)
    _rough_line(draw, (x0, y1), (x0, y0), color, width, rng, jitter)


def _rough_circle(draw, center, r, color, width, rng, jitter, closed=True):
    """A wobbly ring, optionally left slightly open (hand-drawn)."""
    cx, cy = center
    n = 16
    start = rng.uniform(0, math.tau)
    span = math.tau * (1.0 if closed else rng.uniform(0.82, 0.95))
    pts = []
    for i in range(n + 1):
        a = start + span * i / n
        rr = r + rng.uniform(-jitter, jitter)
        pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
    draw.line(pts, fill=color, width=width, joint="curve")


def _dot(draw, center, r, color):
    cx, cy = center
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=color)


# ──────────────────────────────────────────────────────────────────────────────
# element renderers (each takes draw, grid, rng, style)
# ──────────────────────────────────────────────────────────────────────────────
def _draw_S(draw, center, size, color, width, rng):
    """A hand-drawn 'S' for the player start — one vertical sine period reads as
    an S to the eye."""
    cx, cy = center
    h, amp = size, size * 0.34
    n = 22
    pts = []
    for i in range(n + 1):
        t = i / n
        y = cy - h / 2 + h * t
        x = cx + amp * math.sin(2 * math.pi * t)
        pts.append((x + rng.uniform(-1, 1) * SS, y + rng.uniform(-1, 1) * SS))
    draw.line(pts, fill=color, width=width, joint="curve")


def _draw_ground(draw, grid, shape, color, width, rng, jitter):
    """Ground = a bold wobbly surface line along the top edge with short hatch
    ticks hanging below it (the human shorthand for 'solid ground here'),
    not the whole filled mass."""
    c0, c1, row = shape["col_start"], shape["col_end"], shape["row"]
    x0, y = grid.corner(c0, row)
    x1, _ = grid.corner(c1 + 1, row)
    _rough_line(draw, (x0, y), (x1, y), color, width, rng, jitter)
    # hatch ticks below the surface line
    step = grid.scale * 0.7
    tick = grid.scale * 0.55
    x = x0 + step * 0.5
    while x < x1:
        _rough_line(draw, (x, y), (x - tick * 0.4, y + tick), color,
                    max(1, width - SS), rng, jitter * 0.6, passes=1)
        x += step


def _draw_platform(draw, grid, shape, color, width, rng, jitter):
    """Platform = a small rough rectangle (a discrete ledge), visually distinct
    from the long hatched ground baseline."""
    c0, c1, row = shape["col_start"], shape["col_end"], shape["row"]
    x0, y0 = grid.corner(c0, row)
    x1, y1 = grid.corner(c1 + 1, row + PLATFORM_THICKNESS)
    _rough_rect(draw, (x0, y0, x1, y1), color, width, rng, jitter)


def _draw_enemy(draw, grid, col, row, color, width, rng, jitter):
    """A little creature: wobbly head + two eyes."""
    cx, cy = grid.center(col, row)
    r = grid.scale * 0.34
    _rough_circle(draw, (cx, cy), r, color, width, rng, jitter)
    _dot(draw, (cx - r * 0.35, cy - r * 0.1), max(1.5, width * 0.7), color)
    _dot(draw, (cx + r * 0.35, cy - r * 0.1), max(1.5, width * 0.7), color)


def _draw_coin(draw, grid, col, row, color, width, rng, jitter):
    cx, cy = grid.center(col, row)
    _rough_circle(draw, (cx, cy), grid.scale * 0.26, color, width, rng, jitter)


def _draw_chest(draw, grid, col, row, color, width, rng, jitter):
    cx, cy = grid.center(col, row)
    s = grid.scale * 0.32
    _rough_rect(draw, (cx - s, cy - s * 0.7, cx + s, cy + s), color, width, rng, jitter)
    _rough_line(draw, (cx - s, cy - s * 0.05), (cx + s, cy - s * 0.05),
                color, max(1, width - SS), rng, jitter, passes=1)   # lid
    _dot(draw, (cx, cy - s * 0.05), max(1.5, width * 0.6), color)   # latch


def _draw_door(draw, grid, col, row, color, width, rng, jitter):
    """A tall arched doorway (2 tiles high, 1 wide) with a knob."""
    x0, y1 = grid.corner(col, row + 1)
    x1, _ = grid.corner(col + 1, row + 1)
    _, y0 = grid.corner(col, row - 1)
    _rough_line(draw, (x0, y1), (x0, y0 + grid.scale * 0.3), color, width, rng, jitter)
    _rough_line(draw, (x1, y1), (x1, y0 + grid.scale * 0.3), color, width, rng, jitter)
    # arched top
    midx = (x0 + x1) / 2
    arch = [(x0, y0 + grid.scale * 0.3), (midx, y0), (x1, y0 + grid.scale * 0.3)]
    arch = [(x + rng.uniform(-1, 1) * SS, y + rng.uniform(-1, 1) * SS) for x, y in arch]
    draw.line(arch, fill=color, width=width, joint="curve")
    _dot(draw, (x1 - grid.scale * 0.22, (y0 + y1) / 2), max(1.5, width * 0.7), color)


def _draw_water(draw, grid, width_tiles, waterline_row, color, width, rng, jitter):
    x0, y = grid.corner(0, waterline_row)
    x1, _ = grid.corner(width_tiles, waterline_row)
    for band in range(2):
        yy = y + band * grid.scale * 0.45
        n = max(4, int((x1 - x0) / (14 * SS)))
        pts = []
        for i in range(n + 1):
            x = x0 + (x1 - x0) * i / n
            pts.append((x, yy + math.sin(i * 0.9 + band) * 3 * SS + rng.uniform(-1, 1) * SS))
        draw.line(pts, fill=color, width=max(1, width - SS), joint="curve")


# ──────────────────────────────────────────────────────────────────────────────
# top-level render
# ──────────────────────────────────────────────────────────────────────────────
def render_sketch(spec, seed=0, size=DEFAULT_SIZE, mono=False):
    """Render `spec` to a hand-drawn-style PIL.Image (RGB, white background)."""
    rng = random.Random(seed)
    cw, ch = size
    img = Image.new("RGB", (cw * SS, ch * SS), WHITE)
    draw = ImageDraw.Draw(img)
    grid = Grid(spec["width_tiles"], spec["height_tiles"], (cw * SS, ch * SS))

    def col(name):
        return MONO if mono else PALETTE[name]

    # per-sketch style jitter (so a batch of variants looks hand-varied)
    base_w = max(2 * SS, grid.scale * rng.uniform(0.1, 0.16))
    jit = grid.scale * rng.uniform(0.05, 0.1)
    w = int(round(base_w))

    # water first (behind), then terrain, then entities on top
    _draw_water(draw, grid, spec["width_tiles"], spec["waterline_row"],
                col("water"), w, rng, jit)

    for s in spec.get("terrain_shapes", []):
        if s["type"] == "ground":
            _draw_ground(draw, grid, s, col("terrain"), w, rng, jit)
        elif s["type"] == "platform":
            _draw_platform(draw, grid, s, col("terrain"), w, rng, jit)

    for it in spec.get("items", []):
        if it["type"] == "coin":
            _draw_coin(draw, grid, it["col"], it["row"], col("coin"), w, rng, jit)
        elif it["type"] == "chest":
            _draw_chest(draw, grid, it["col"], it["row"], col("chest"), w, rng, jit)

    for e in spec.get("enemies", []):
        _draw_enemy(draw, grid, e["col"], e["row"], col("enemy"), w, rng, jit)

    sd, ed = spec.get("save_door"), spec.get("exit_door")
    if sd:
        _draw_door(draw, grid, sd["col"], sd["row"], col("save"), w, rng, jit)
    if ed:
        _draw_door(draw, grid, ed["col"], ed["row"], col("exit"), w, rng, jit)

    sp = spec["player_spawn"]
    _draw_S(draw, grid.center(sp["col"], sp["row"]), grid.scale * 1.1,
            col("spawn"), w + SS, rng)

    return img.resize((cw, ch), Image.LANCZOS)


# ──────────────────────────────────────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────────────────────────────────────
def _parse_size(s):
    w, h = s.lower().split("x")
    return int(w), int(h)


def render_one(json_path, out_path, seed=0, size=DEFAULT_SIZE, mono=False):
    with open(json_path) as f:
        spec = json.load(f)
    render_sketch(spec, seed=seed, size=size, mono=mono).save(out_path)
    return out_path


def render_batch(src, out, variants=1, seed=7, size=DEFAULT_SIZE, mono=False):
    """Render every src/*.json to out/. With variants>1, each spec gets K
    jittered sketches (levelNNN_vK.png) and a co-located JSON label copy so each
    (png, json) pair is self-contained for training."""
    os.makedirs(out, exist_ok=True)
    paths = sorted(glob.glob(os.path.join(src, "*.json")))
    n = 0
    for p in paths:
        stem = os.path.splitext(os.path.basename(p))[0]
        with open(p) as f:
            spec = json.load(f)
        for k in range(variants):
            tag = stem if variants == 1 else "%s_v%d" % (stem, k)
            # deterministic, distinct seed per (level, variant). crc32 is a
            # stable string hash (unlike hash(), which PYTHONHASHSEED randomizes).
            s = (seed * 1_000_003 + zlib.crc32(stem.encode()) + k) & 0x7FFFFFFF
            render_sketch(spec, seed=s, size=size, mono=mono).save(
                os.path.join(out, tag + ".png"))
            shutil.copyfile(p, os.path.join(out, tag + ".json"))
            n += 1
    print("rendered %d sketches from %d specs -> %s" % (n, len(paths), out))
    return n


def _selfcheck():
    spec = {
        "name": "t", "biome": "GrassLand", "width_tiles": 32, "height_tiles": 18,
        "waterline_row": 17, "player_spawn": {"col": 2, "row": 13},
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
    c = render_sketch(spec, seed=2)
    assert a.tobytes() != c.tobytes(), "different seed should differ"
    # ink was actually laid down (not a blank sheet)
    import numpy as np
    arr = np.asarray(a)
    assert (arr < 250).any(axis=2).mean() > 0.01, "sketch looks blank"
    print("render_sketch self-check OK")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    o = sub.add_parser("one", help="render a single spec")
    o.add_argument("json_path")
    o.add_argument("out_path")
    o.add_argument("--seed", type=int, default=0)
    o.add_argument("--size", type=_parse_size, default=DEFAULT_SIZE)
    o.add_argument("--mono", action="store_true")

    b = sub.add_parser("batch", help="render a folder of specs")
    b.add_argument("--src", default="dataset/levels")
    b.add_argument("--out", default="dataset/sketches")
    b.add_argument("--variants", type=int, default=1)
    b.add_argument("--seed", type=int, default=7)
    b.add_argument("--size", type=_parse_size, default=DEFAULT_SIZE)
    b.add_argument("--mono", action="store_true")

    sub.add_parser("selfcheck")
    args = ap.parse_args()

    if args.cmd == "one":
        print("wrote", render_one(args.json_path, args.out_path,
                                  args.seed, args.size, args.mono))
    elif args.cmd == "batch":
        render_batch(args.src, args.out, args.variants, args.seed, args.size, args.mono)
    else:
        _selfcheck()


if __name__ == "__main__":
    main()
