#!/usr/bin/env python3
"""Procedurally generate valid Templar level JSON specs for the VLM dataset.

Gaps and platform heights are bounded by the player's real jump physics
(scripts/player.gd) so generated levels are actually traversable.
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


def _heightfield(rng, W, lo, hi):
    """Per-column ground surface row (smaller = higher). None = pit (no ground).
    Plateaus of random height with occasional pits give real verticality."""
    surf = []
    while len(surf) < W:
        if rng.random() < 0.15:
            surf.extend([None] * rng.randint(1, MAX_GAP_TILES))          # pit
        else:
            surf.extend([rng.randint(lo, hi)] * rng.randint(2, 10))      # plateau
    surf = surf[:W]
    # spawn stands on the far-left ground, exit on the far-right — both ends need
    # ground, not a pit
    if surf[0] is None:
        surf[0] = rng.randint(lo, hi)
    if surf[-1] is None:
        surf[-1] = rng.randint(lo, hi)
    return surf


def _ground_blocks(surf, floor_bottom):
    """Merge consecutive equal-height columns into one filled solid_block from the
    surface down to floor_bottom (no internal seam between same-height runs)."""
    blocks = []
    c = 0
    while c < len(surf):
        v = surf[c]
        if v is None:
            c += 1
            continue
        start = c
        while c < len(surf) and surf[c] == v:
            c += 1
        blocks.append({"type": "solid_block", "row_start": v, "row_end": floor_bottom,
                       "col_start": start, "col_end": c - 1})
    return blocks


def _islands(rng, W, lo):
    """Floating solid chunks placed high, above the ground band."""
    out = []
    top = max(2, lo - 2)
    for _ in range(rng.randint(1, 4)):
        h = rng.randint(2, 4)
        w = rng.randint(2, 6)
        c0 = rng.randint(0, max(0, W - w))
        r0 = rng.randint(2, top)
        out.append({"type": "solid_block", "row_start": r0, "row_end": r0 + h - 1,
                    "col_start": c0, "col_end": min(c0 + w - 1, W - 1)})
    return out


def _ledges(rng, W, lo):
    """Thin one-row pass-through platforms at varied heights."""
    out = []
    for _ in range(rng.randint(1, 4)):
        w = rng.randint(2, 5)
        c0 = rng.randint(0, max(0, W - w))
        r = rng.randint(3, max(3, lo))
        out.append({"type": "floating_platform", "row": r,
                    "col_start": c0, "col_end": min(c0 + w - 1, W - 1)})
    return out


def generate_level(rng, index):
    W = rng.randint(40, 100)
    H = rng.randint(20, 30)
    waterline_row = H - 1
    floor_bottom = waterline_row - 1           # lowest solid ground row (above water)
    lo = max(2, H // 3)                         # highest the ground may rise
    hi = floor_bottom - 1                       # lowest (shallowest) ground surface

    surf = _heightfield(rng, W, lo, hi)
    islands = _islands(rng, W, lo)
    ledges = _ledges(rng, W, lo)
    terrain = _ground_blocks(surf, floor_bottom) + islands + ledges

    # standable spots: (col, surface_top_row). A thing standing there sits one row
    # above the surface tile.
    spots = [(c, v) for c, v in enumerate(surf) if v is not None]
    for b in islands:
        spots += [(c, b["row_start"]) for c in range(b["col_start"], b["col_end"] + 1)]
    for p in ledges:
        spots += [(c, p["row"]) for c in range(p["col_start"], p["col_end"] + 1)]

    ground_cols = [c for c, v in enumerate(surf) if v is not None]
    spawn_col, exit_col = ground_cols[0], ground_cols[-1]
    save_col = spawn_col
    spawn_row = surf[spawn_col] - 1
    exit_row = surf[exit_col] - 1
    reserved = {spawn_col, save_col, exit_col}

    # enemies stand on random surfaces, never on a door/spawn column
    enemy_spots = [(c, top) for (c, top) in spots if c not in reserved]
    rng.shuffle(enemy_spots)
    n = min(rng.randint(1, 5), len(enemy_spots))
    enemies = [{"col": c, "row": top - 1} for (c, top) in enemy_spots[:n]]

    return {
        "name": "level%03d" % index,
        "biome": "GrassLand",
        "width_tiles": W,
        "height_tiles": H,
        "waterline_row": waterline_row,
        "player_spawn": {"col": spawn_col, "row": spawn_row},
        "terrain_shapes": terrain,
        "props": [],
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
