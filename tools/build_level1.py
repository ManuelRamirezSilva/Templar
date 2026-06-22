#!/usr/bin/env python3
"""Author Templar's first level (+ a small level2 the exit portal leads to).

Hybrid: teaching ramp over a recovery floor -> cluster-island arena over the
water. Islands are chunky tapered 'ripped-earth' blobs, not squares. Wooden
bridges span some water gaps. Asserts every required water hop is jumpable,
then runs the converter to scenes/level1.tscn and scenes/level2.tscn.

Run: python3 tools/build_level1.py
"""
import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import level_from_spec as L

W, H = 110, 24
GROUND_TOP = 22                      # recovery floor top row (teaching half)
grid = [["."] * W for _ in range(H)]


def rect(x0, x1, y0, y1):
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if 0 <= x < W and 0 <= y < H:
                grid[y][x] = "#"


def blob(x0, x1, top, rows, taper=1):
    """Flat walkable top, underside tapers inward -> a chunky organic island."""
    for i in range(rows):
        a, b = x0 + i * taper, x1 - i * taper
        if a > b:
            break
        rect(a, b, top + i, top + i)


# frame + teaching half (recovery floor: a missed hop is a small drop, not death)
rect(0, 1, 0, 23)
rect(108, 109, 0, 23)
rect(2, 49, GROUND_TOP, 23)

# single-jump teach: two chunky blocks with a 3-tile gap
blob(18, 21, 20, 2)
blob(25, 28, 20, 2)
# double-jump teach: a floating chunk 3 up / 5 across
blob(33, 37, 17, 3)

# arena over the water (a miss here is lethal); islands vary in size + taper
ISLANDS = [(52, 55, 20, 3), (59, 61, 18, 4), (65, 67, 20, 3),
           (72, 75, 17, 4), (80, 83, 19, 3), (86, 92, 20, 4)]
for x0, x1, top, rows in ISLANDS:
    blob(x0, x1, top, rows)
blob(64, 67, 14, 2)                  # high reward island

# wooden bridges over the water (walkable; `posts` drops scaffolds toward the water)
BRIDGES = [{"col": 56, "row": 20, "len": 3, "posts": 2},
           {"col": 84, "row": 20, "len": 2, "posts": 2}]
# wooden floating platforms (top-collision) — an alternate high route through the arena
PLATFORMS = [{"col": 62, "row": 16, "len": 3}, {"col": 77, "row": 14, "len": 3}]
# dark cave wall behind the arena: islands/bridges silhouette against it, sky stays above
BG_FILL = [{"col": 49, "row": 14, "w": 47, "h": 10}]

# vertical ascent to a high exit (double-jump chain)
ASCENT = [(94, 96, 18, 2), (97, 99, 15, 2), (100, 102, 12, 2)]
for x0, x1, top, rows in ASCENT:
    blob(x0, x1, top, rows)
rect(103, 107, 9, 11)                # exit ledge

# reachability: every required water hop must be jumpable (bridges are a bonus)
PATH = [(2, 49, GROUND_TOP)] + [(a, b, t) for a, b, t, _ in ISLANDS] + \
       [(a, b, t) for a, b, t, _ in ASCENT] + [(103, 107, 9)]


def check_path(path):
    for (ax0, ax1, atop), (bx0, bx1, btop) in zip(path, path[1:]):
        dx = bx0 - ax1 - 1
        dy = (atop - 1) - (btop - 1)
        ok = (dx <= 4 and dy <= 2) or (dx <= 6 and dy <= 4)
        move = "single" if (dx <= 4 and dy <= 2) else "double"
        assert ok, f"unreachable hop x{ax1}->x{bx0}: dx={dx} dy={dy}"
        print(f"  x{ax1:>3} -> x{bx0:<3}  dx={dx} dy={dy:+d}  ({move})")


print("level1 reachability:")
check_path(PATH)

level1 = {
    "name": "level1",
    "terrain": ["".join(r) for r in grid],
    "player_start": [5, 21],
    "save_door": [3, 21],                       # decorative save point (no target)
    "exit": [104, 8],
    "exit_target": "res://scenes/level2.tscn",  # portal: S / Down at the exit door
    "reward": [65, 13],
    "bridges": BRIDGES,
    "platforms": PLATFORMS,
    "bg_fill": BG_FILL,
    "enemies": [{"type": "slime", "col": c, "row": r} for c, r in [
        (30, 21), (27, 19), (35, 16),
        (60, 17), (66, 19), (73, 16), (81, 18), (89, 19), (66, 13)]],
    "props": [{"type": t, "col": c, "row": r} for t, c, r in [
        ("grassup", 6, 21), ("tree", 8, 21), ("bush", 10, 21), ("flower1", 12, 21),
        ("tall1", 14, 21), ("tree", 16, 21),                    # sanctuary
        ("tree", 44, 21), ("trunk", 46, 21), ("flower3", 37, 16),  # teaching
        ("flower1", 53, 19), ("tree", 59, 17), ("tall2", 75, 16),
        ("stone1", 83, 18), ("tree", 88, 19), ("chopped", 91, 19),  # arena
        ("flower2", 64, 13), ("flower3", 67, 13)]],                  # reward
}

# --- a small destination room so the exit portal actually leads somewhere ---
g2w, g2h = 32, 14
g2 = [["."] * g2w for _ in range(g2h)]


def rect2(x0, x1, y0, y1):
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            g2[y][x] = "#"


rect2(0, 1, 0, 13)
rect2(30, 31, 0, 13)
rect2(2, 29, 12, 13)                 # floor
rect2(10, 13, 9, 9)
rect2(18, 21, 8, 8)                  # two platforms
level2 = {
    "name": "level2",
    "terrain": ["".join(r) for r in g2],
    "player_start": [4, 11],
    "exit": [27, 11],
    "exit_target": "res://scenes/level1.tscn",   # portal back to level 1
    "bridges": [{"col": 14, "row": 9, "len": 4, "posts": 2}],
    "bg_fill": [{"col": 2, "row": 1, "w": 28, "h": 12}],   # enclosed dark interior room
    "platforms": [{"col": 23, "row": 6, "len": 3}],
    "enemies": [{"type": "slime", "col": c, "row": r} for c, r in [(12, 8), (20, 7), (24, 11)]],
    "props": [{"type": t, "col": c, "row": r} for t, c, r in [
        ("tree", 6, 11), ("bush", 8, 11), ("tree", 25, 11), ("flower1", 16, 11)]],
}

root = pathlib.Path(__file__).resolve().parents[1]
for spec in (level1, level2):
    (root / "tools" / f"{spec['name']}.json").write_text(json.dumps(spec, indent=2))
    (root / "scenes" / f"{spec['name']}.tscn").write_text(L.build_level_tscn(spec))
    print(f"wrote {spec['name']}: {len(spec['terrain'][0])}x{len(spec['terrain'])}, "
          f"{len(spec.get('enemies', []))} slimes, {len(spec.get('bridges', []))} bridges")
