#!/usr/bin/env python3
"""Procedurally generate Templar level JSON specs for the VLM dataset.

Levels are drawn from a set of distinct ARCHETYPES (classic islands, few long
platforms, combat arena, vertical climb, pillars, staircase, plateaus, sparse
open) so the dataset is heterogeneous — we don't know how the user will design
their levels, so the training data must cover many structures, water/no-water,
sparse/dense, horizontal/vertical, etc.

Terrain is emitted as a SURFACE / heightmap target: every shape carries only its
walkable top edge — `ground` runs (filled down to the waterline by the converter:
floors, pillars, cliffs) and `platform` ledges (a fixed thin slab). The VLM only
predicts *where* the surfaces are, not the filled volume. `has_water` toggles the
lethal water body. No decorative props (added downstream); coins/chests (`items`)
reward reaching the highest surfaces. Levels are 16:9 to match the user's drawing
canvas. Jump physics (scripts/player.gd) set soft reach bounds — playability is
not guaranteed (the real pipeline starts from user drawings), only plausible
spacing.
"""
import os
import json
import random
import argparse

# --- player physics, mirrored from scripts/player.gd ---
TILE = 48
SPEED = 330.0
JUMP_VELOCITY = 560.0      # magnitude
GRAVITY = 1400.0


def max_jump_distance_tiles() -> float:
    """Horizontal distance a single ground jump covers, in tiles."""
    airtime = 2.0 * JUMP_VELOCITY / GRAVITY   # up + down
    return SPEED * airtime / TILE             # ~5.5


def max_jump_height_tiles() -> float:
    """Apex height of a single jump, in tiles."""
    return (JUMP_VELOCITY ** 2) / (2.0 * GRAVITY) / TILE   # ~2.33


# Conservative integer budgets. Gaps use the single-jump bound (minus a tile of
# takeoff/landing margin). Platform rise uses the double-jump bound (the player
# has MAX_AIR_JUMPS = 1), so vertical layouts have some variety while staying
# reachable.
MAX_GAP_TILES = int(max_jump_distance_tiles()) - 1          # 4
MAX_RISE_TILES = int(2 * max_jump_height_tiles())           # 4


def is_gap_jumpable(gap_tiles: int) -> bool:
    return gap_tiles <= MAX_GAP_TILES


# The converter fills a `platform` surface downward by this many rows (kept in
# sync with PLATFORM_THICKNESS in tscn_from_json.py). Generated terrain is a
# SURFACE / heightmap target: every shape carries only its walkable top edge, so
# the VLM predicts where surfaces are and the converter reconstructs the filled
# volume below.
PLATFORM_THICKNESS = 2


def _fill_cells(shape, floor_bottom):
    """Filled cells the converter will produce for a surface shape: `ground` fills
    down to the waterline (tall masses, pillars, cliffs), `platform` fills a thin
    fixed slab."""
    c0, c1 = shape["col_start"], shape["col_end"]
    if shape["type"] == "ground":
        r0, r1 = shape["row"], floor_bottom
    else:
        r0, r1 = shape["row"], min(shape["row"] + PLATFORM_THICKNESS - 1, floor_bottom)
    return {(c, r) for c in range(c0, c1 + 1) for r in range(r0, r1 + 1)}


class _Canvas:
    """Accumulates non-overlapping terrain surfaces for one level. `add` rejects a
    shape that would overlap existing terrain or is narrower than 2 tiles, so
    surfaces always read as distinct ledges/masses."""

    def __init__(self, W, floor_bottom):
        self.W, self.fb = W, floor_bottom
        self.terrain, self.occ = [], set()

    def add(self, kind, row, c0, c1):
        c0, c1 = max(0, c0), min(self.W - 1, c1)
        if c1 - c0 < 1:                                  # min width 2
            return False
        row = max(1, min(row, self.fb))
        s = {"type": kind, "row": row, "col_start": c0, "col_end": c1}
        cells = _fill_cells(s, self.fb)
        if cells & self.occ:
            return False
        self.occ |= cells
        self.terrain.append(s)
        return True

    def ground(self, row, c0, c1):
        return self.add("ground", row, c0, c1)

    def platform(self, row, c0, c1):
        return self.add("platform", row, c0, c1)


def _water_setup(rng, H, want_water):
    """Pick the waterline. No water -> waterline below the map (H), so the floor
    can fill the whole bottom and the renderer/converter draw no water body."""
    if want_water:
        return True, (H - 1 if rng.random() < 0.7 else H - 2)
    return False, H


# ── Archetypes ───────────────────────────────────────────────────────────────
# Each returns a dict: terrain, has_water, waterline_row, exit_pref ("right" or
# "top"), enemy_range, item_count. They deliberately differ in structure so the
# dataset is heterogeneous (no single "water + many short platforms" mould).

def arch_islands(rng, W, H):
    """Classic: bottom ground with jumpable water holes + a dense field of short
    floating platforms."""
    has_water, wl = _water_setup(rng, H, True)
    cv = _Canvas(W, wl - 1)
    band = (wl - 1) - rng.randint(1, 3)
    c = 0
    while c < W - 1:
        c1 = min(c + rng.randint(4, 9), W - 1)
        cv.ground(max(3, min(cv.fb - 1, band + rng.randint(-2, 1))), c, c1)
        c = c1 + 1 + rng.randint(2, MAX_GAP_TILES)
    cv.ground(band, max(0, W - rng.randint(3, 6)), W - 1)          # right landing
    top = max(2, band - 8)
    for _ in range(W):
        w = rng.randint(3, 6)
        c0 = rng.randint(0, max(0, W - w))
        cv.platform(rng.randint(top, max(top, band - 2)), c0, c0 + w - 1)
    return dict(terrain=cv.terrain, has_water=has_water, waterline_row=wl,
                exit_pref="right", enemy_range=(2, 6), item_count=rng.randint(4, 9))


def arch_long_platforms(rng, W, H):
    """A few long platforms at very different heights, wide gaps between."""
    has_water, wl = _water_setup(rng, H, rng.random() < 0.6)
    cv = _Canvas(W, wl - 1)
    base = cv.fb - rng.randint(0, 2)
    cv.ground(base, 0, rng.randint(4, 8))                          # start ledge
    for _ in range(rng.randint(2, 4)):
        w = rng.randint(10, max(12, W // 2))
        c0 = rng.randint(0, max(0, W - w))
        cv.platform(rng.randint(3, cv.fb - 2), c0, c0 + w - 1)
    cv.ground(max(3, base - rng.randint(0, 3)), max(0, W - rng.randint(5, 9)), W - 1)
    return dict(terrain=cv.terrain, has_water=has_water, waterline_row=wl,
                exit_pref="right", enemy_range=(1, 4), item_count=rng.randint(2, 5))


def arch_combat_arena(rng, W, H):
    """A solid floor, no water, few/no platforms, lots of enemies to fight."""
    has_water, wl = _water_setup(rng, H, False)
    cv = _Canvas(W, wl - 1)
    floor_row = cv.fb - rng.randint(1, 3)
    cv.ground(floor_row, 0, W - 1)                                 # full solid floor
    for _ in range(rng.randint(0, 2)):
        w = rng.randint(4, 9)
        c0 = rng.randint(0, max(0, W - w))
        cv.platform(rng.randint(3, max(3, floor_row - 3)), c0, c0 + w - 1)
    return dict(terrain=cv.terrain, has_water=has_water, waterline_row=wl,
                exit_pref="right", enemy_range=(6, 14), item_count=rng.randint(0, 3))


def arch_vertical_climb(rng, W, H):
    """Platforms stacked upward in a zig-zag — climb from the bottom to a top exit."""
    has_water, wl = _water_setup(rng, H, rng.random() < 0.5)
    cv = _Canvas(W, wl - 1)
    cv.ground(cv.fb - rng.randint(0, 1), 0, rng.randint(3, 6))     # start ground
    row, side = cv.fb - 2, 0
    while row > 3:
        w = rng.randint(3, 6)
        c0 = (rng.randint(0, max(0, W // 2)) if side == 0
              else rng.randint(W // 3, max(W // 3, W - w)))
        cv.platform(row, c0, c0 + w - 1)
        side ^= 1
        row -= rng.randint(2, 3)
    return dict(terrain=cv.terrain, has_water=has_water, waterline_row=wl,
                exit_pref="top", enemy_range=(1, 4), item_count=rng.randint(3, 7))


def arch_pillars(rng, W, H):
    """Tall narrow ground columns rising from the floor, gaps between them."""
    has_water, wl = _water_setup(rng, H, rng.random() < 0.6)
    cv = _Canvas(W, wl - 1)
    cv.ground(cv.fb - rng.randint(0, 1), 0, rng.randint(2, 4))     # start ground
    c = rng.randint(3, 6)
    while c < W - 2:
        w = rng.randint(2, 3)
        cv.ground(rng.randint(3, cv.fb - 1), c, c + w - 1)         # tall column
        c += w + rng.randint(2, MAX_GAP_TILES)
    cv.ground(cv.fb - rng.randint(0, 2), W - rng.randint(2, 4), W - 1)
    return dict(terrain=cv.terrain, has_water=has_water, waterline_row=wl,
                exit_pref="right", enemy_range=(2, 6), item_count=rng.randint(2, 6))


def arch_staircase(rng, W, H):
    """A continuous staircase of ground steps ascending or descending."""
    has_water, wl = _water_setup(rng, H, rng.random() < 0.3)
    cv = _Canvas(W, wl - 1)
    direction = rng.choice([-1, 1])
    step_w = rng.randint(3, 6)
    row = cv.fb - 1 if direction == -1 else max(3, cv.fb - max(1, W // step_w))
    c = 0
    while c < W:
        c1 = min(c + step_w - 1, W - 1)
        cv.ground(row, c, c1)
        row = max(3, min(cv.fb - 1, row + direction))
        c = c1 + 1
    return dict(terrain=cv.terrain, has_water=has_water, waterline_row=wl,
                exit_pref="right", enemy_range=(2, 6), item_count=rng.randint(2, 6))


def arch_plateaus(rng, W, H):
    """Wide mesas at very different heights — adjacent ones form cliffs, gaps form
    pits/water."""
    has_water, wl = _water_setup(rng, H, rng.random() < 0.5)
    cv = _Canvas(W, wl - 1)
    c = 0
    while c < W:
        c1 = min(c + rng.randint(6, 14) - 1, W - 1)
        cv.ground(rng.randint(max(3, cv.fb - 9), cv.fb - 1), c, c1)
        c = c1 + 1 + rng.randint(0, MAX_GAP_TILES)                 # 0 = cliff, >0 = pit
    if cv.terrain[-1]["col_end"] < W - 1:
        cv.ground(rng.randint(max(3, cv.fb - 9), cv.fb - 1),
                  cv.terrain[-1]["col_end"] + 1, W - 1)
    return dict(terrain=cv.terrain, has_water=has_water, waterline_row=wl,
                exit_pref="right", enemy_range=(2, 6), item_count=rng.randint(3, 7))


def arch_sparse_open(rng, W, H):
    """Mostly empty: a floor and 1-3 platforms, very few entities — wide open."""
    has_water, wl = _water_setup(rng, H, rng.random() < 0.5)
    cv = _Canvas(W, wl - 1)
    floor_row = cv.fb - rng.randint(0, 2)
    cv.ground(floor_row, 0, W - 1)
    for _ in range(rng.randint(1, 3)):
        w = rng.randint(4, 9)
        c0 = rng.randint(0, max(0, W - w))
        cv.platform(rng.randint(3, max(3, floor_row - 3)), c0, c0 + w - 1)
    return dict(terrain=cv.terrain, has_water=has_water, waterline_row=wl,
                exit_pref="right", enemy_range=(0, 3), item_count=rng.randint(0, 3))


ARCHETYPES = [
    arch_islands, arch_long_platforms, arch_combat_arena, arch_vertical_climb,
    arch_pillars, arch_staircase, arch_plateaus, arch_sparse_open,
]


def _standable_tops(terrain, occupied, ground_only=False):
    """Surface tops (col,row) with nothing directly above them (so a thing can
    stand there)."""
    tops = []
    for s in terrain:
        if ground_only and s["type"] != "ground":
            continue
        r = s["row"]
        for c in range(s["col_start"], s["col_end"] + 1):
            if (c, r - 1) not in occupied:
                tops.append((c, r))
    return tops


def _place_items(spots, count, reserved):
    """Reward exploration: a chest on the highest reachable spot, coins on the
    next-highest, one per column, clear of reserved (door/spawn) columns."""
    cand = sorted((s for s in spots if s[0] not in reserved), key=lambda t: (t[1], t[0]))
    chosen, used = [], set()
    for (c, r) in cand:
        if c in used:
            continue
        chosen.append((c, r))
        used.add(c)
        if len(chosen) >= count:
            break
    if not chosen:
        return [], set()
    items = [{"type": "chest", "col": chosen[0][0], "row": chosen[0][1] - 1}]
    items += [{"type": "coin", "col": c, "row": r - 1} for (c, r) in chosen[1:]]
    return items, used


def generate_level(rng, index, arch=None, enemy_boost=0, height=None):
    # 16:9 levels matching the user's drawing canvas: pick a height, derive the
    # width from the 16:9 ratio (within a tile of rounding).
    # arch/enemy_boost/height let gen_story.py steer difficulty; defaults keep
    # the dataset path byte-identical (same rng draws in the same order).
    H = height if height else rng.randint(18, 27)
    W = round(H * 16 / 9)

    arch = arch or rng.choice(ARCHETYPES)
    core = arch(rng, W, H)
    terrain = core["terrain"]
    has_water = core["has_water"]
    waterline_row = core["waterline_row"]
    floor_bottom = waterline_row - 1
    occupied = set().union(*(_fill_cells(s, floor_bottom) for s in terrain)) if terrain else set()

    spots = _standable_tops(terrain, occupied)
    ground_tops = _standable_tops(terrain, occupied, ground_only=True) or spots

    # spawn on the leftmost stable ground; save door shares its column
    spawn_col, spawn_surf = min(ground_tops, key=lambda t: (t[0], -t[1]))
    spawn_row = spawn_surf - 1
    save_col = spawn_col

    # exit: far-right surface, or the highest one for vertical climbs
    if core["exit_pref"] == "top":
        exit_col, exit_surf = min(spots, key=lambda t: (t[1], -t[0]))
    else:
        exit_col, exit_surf = max(spots, key=lambda t: (t[0], -t[1]))
    if exit_col == spawn_col and len(spots) > 1:                   # avoid stacking on spawn
        alt = [s for s in spots if s[0] != spawn_col]
        exit_col, exit_surf = max(alt, key=lambda t: (t[0], -t[1]))
    exit_row = exit_surf - 1
    reserved = {spawn_col, save_col, exit_col}

    items, item_cols = _place_items(spots, core["item_count"], reserved)

    # enemies on surfaces, clear of doors/spawn and item columns. shuffle selects
    # WHICH spots become enemies; the output list is sorted below.
    enemy_spots = [(c, r) for (c, r) in spots if c not in reserved and c not in item_cols]
    rng.shuffle(enemy_spots)
    lo, hi = core["enemy_range"]
    n = min(rng.randint(lo, hi) + enemy_boost, len(enemy_spots))
    enemies = [{"col": c, "row": r - 1} for (c, r) in enemy_spots[:n]]

    # Canonical array order: the autoregressive training target follows one
    # consistent, visually-grounded convention (left-to-right, top-to-bottom)
    # instead of an arbitrary order that injects log(k!) nats of unlearnable noise
    # into the loss. Order-agnostic for the scorer/converter; only training cares.
    terrain.sort(key=lambda s: (s["col_start"], s["row"]))
    items.sort(key=lambda it: (it["col"], it["row"]))
    enemies.sort(key=lambda e: (e["col"], e["row"]))

    return {
        "name": "level%03d" % index,
        "biome": "GrassLand",
        "width_tiles": W,
        "height_tiles": H,
        "waterline_row": waterline_row,
        "has_water": has_water,
        "player_spawn": {"col": spawn_col, "row": spawn_row},
        "terrain_shapes": terrain,
        "props": [],
        "items": items,
        "enemies": enemies,
        "save_door": {"col": save_col, "row": spawn_row, "target_scene": ""},
        "exit_door": {"col": exit_col, "row": exit_row, "target_scene": ""},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default="dataset/levels")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    rng = random.Random(args.seed)
    for i in range(args.n):
        spec = generate_level(rng, i)
        with open(os.path.join(args.out, "level%03d.json" % i), "w") as f:
            json.dump(spec, f, indent=2)
    print("wrote %d levels to %s" % (args.n, args.out))


if __name__ == "__main__":
    # self-check the reach budget on every run, then generate
    assert is_gap_jumpable(MAX_GAP_TILES)
    assert not is_gap_jumpable(MAX_GAP_TILES + 10)
    main()
