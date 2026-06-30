#!/usr/bin/env python3
"""Procedurally generate Templar level JSON specs for the VLM dataset.

Each level is a base ground level (with jumpable water holes) plus a field of
small floating platforms above it. Terrain is emitted as a SURFACE / heightmap
target: every shape carries only its walkable top edge — `ground` runs (which the
converter fills down to the waterline) and `platform` ledges (filled a fixed
slab). The VLM only has to predict *where* the surfaces are, not paint the filled
volume; the converter reconstructs the body deterministically. No decorative
props (added downstream); coins/chests (`items`) sit on the highest platforms to
reward climbing. Levels are 16:9 to match the user's drawing canvas. Jump physics
(scripts/player.gd) set soft reach bounds — playability is not guaranteed (the
real pipeline starts from user drawings), only plausible, jumpable spacing.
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


def generate_level(rng, index):
    # 16:9 levels matching the user's drawing canvas: pick a height, derive the
    # width from the 16:9 ratio (within a tile of rounding).
    H = rng.randint(18, 27)
    W = round(H * 16 / 9)
    waterline_row = H - 1
    floor_bottom = waterline_row - 1          # lowest solid ground row (above water)
    ground_band = waterline_row - 3           # nominal ground surface height
    hi = 2                                    # highest row a platform may sit at
    GAP = MAX_GAP_TILES
    RISE = MAX_RISE_TILES

    terrain = []                              # surface shapes: ground / platform
    ground_runs = []                          # (c0, c1, row)
    occupied = set()                          # filled cells, for overlap checks

    def fill_ground(c0, c1, row):
        for cc in range(c0, c1 + 1):
            for rr in range(row, floor_bottom + 1):
                occupied.add((cc, rr))

    def fill_platform(c0, c1, row):
        for cc in range(c0, c1 + 1):
            for rr in range(row, row + PLATFORM_THICKNESS):
                occupied.add((cc, rr))

    # 1. base ground: surface runs at varied heights (verticality) separated by
    #    jumpable water holes (a hole exposes the water below)
    c = 0
    while c < W:
        if c >= W - 1:                          # no room for a width-2 run at the edge
            break                               # trailing gap is closed below
        c1 = min(c + rng.randint(5, 12) - 1, W - 1)
        if c1 - c < 1:                          # keep every run at least 2 wide
            c1 = c + 1
        row = max(hi + 2, min(floor_bottom - 1, ground_band + rng.randint(-2, 1)))
        terrain.append({"type": "ground", "row": row, "col_start": c, "col_end": c1})
        ground_runs.append((c, c1, row))
        fill_ground(c, c1, row)
        if c1 >= W - 1:
            break
        c = c1 + 1 + rng.randint(2, GAP)        # jumpable hole, then the next run
    if ground_runs[-1][1] < W - 1:              # close trailing gap so the exit has ground
        c0, last_c1, row = ground_runs[-1]
        terrain[-1]["col_end"] = W - 1
        fill_ground(last_c1 + 1, W - 1, row)
        ground_runs[-1] = (c0, W - 1, row)

    # 2. floating platform field — thin solid ledges above the ground, kept clear
    #    of each other and the ground so they read as separate surfaces
    anchors = list(ground_runs)
    platforms = []

    def fits(c0, c1, row):
        if c0 < 0 or c1 >= W or not (hi <= row <= ground_band - 2):
            return False
        for cc in range(c0 - 1, c1 + 2):
            for rr in range(row - 1, row + PLATFORM_THICKNESS + 1):
                if (cc, rr) in occupied:
                    return False
        return True

    for _ in range(W):
        ac0, ac1, arow = rng.choice(anchors)
        w = rng.randint(3, 6)
        row = max(hi, min(ground_band - 2, arow - rng.randint(1, RISE)))
        gap = rng.randint(2, GAP)
        c0 = ac1 + gap if rng.random() < 0.5 else ac0 - gap - w
        c1 = c0 + w - 1
        if fits(c0, c1, row):
            terrain.append({"type": "platform", "row": row, "col_start": c0, "col_end": c1})
            fill_platform(c0, c1, row)
            platforms.append((c0, c1, row))
            anchors.append((c0, c1, row))

    # spawn on the leftmost ground run; exit on the rightmost (far-right column)
    g0c0, g0c1, g0row = ground_runs[0]
    spawn_col = g0c0 + rng.randint(0, min(2, g0c1 - g0c0))
    spawn_row = g0row - 1
    save_col = spawn_col
    exit_col = W - 1
    exit_row = ground_runs[-1][2] - 1
    reserved = {spawn_col, save_col, exit_col}

    # standable surfaces: top edge of every ground run and platform
    spots = []
    for (c0, c1, row) in ground_runs + platforms:
        spots += [(cc, row) for cc in range(c0, c1 + 1)]

    # 3. rewards on the highest platforms (chest highest, coins on the next few)
    items = []
    high = sorted(platforms, key=lambda p: p[2])
    if high:
        c0, c1, row = high[0]
        items.append({"type": "chest", "col": (c0 + c1) // 2, "row": row - 1})
    for rank, (c0, c1, row) in enumerate(high[1: 1 + rng.randint(5, 8)]):
        n_coins = 2 if rank < 3 else 1
        cx = (c0 + c1) // 2
        for j in range(min(n_coins, c1 - c0 + 1)):
            items.append({"type": "coin", "col": min(c1, cx + j), "row": row - 1})
    item_cols = {it["col"] for it in items}

    # 4. enemies on surfaces, clear of doors/spawn and item columns
    enemy_spots = [(cc, row) for (cc, row) in spots
                   if cc not in reserved and cc not in item_cols]
    rng.shuffle(enemy_spots)
    n = min(rng.randint(2, 6), len(enemy_spots))
    enemies = [{"col": cc, "row": row - 1} for (cc, row) in enemy_spots[:n]]

    return {
        "name": "level%03d" % index,
        "biome": "GrassLand",
        "width_tiles": W,
        "height_tiles": H,
        "waterline_row": waterline_row,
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
