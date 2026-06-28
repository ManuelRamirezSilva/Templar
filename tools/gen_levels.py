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


MAX_THICK = 3   # platforms are small/medium: at most 3 tiles thick (no tall pillars)


def _add_rect(terrain, placed, top, c0, c1, thick, W, waterline_row):
    """Add one small/medium solid platform; record its top surface in `placed`."""
    c0, c1 = max(0, c0), min(W - 1, c1)
    if c1 < c0:
        return None
    top = max(1, min(top, waterline_row - 1))
    bot = min(waterline_row - 1, top + min(thick, MAX_THICK) - 1)
    terrain.append({"type": "solid_block", "row_start": top, "row_end": bot,
                    "col_start": c0, "col_end": c1})
    p = {"top": top, "c0": c0, "c1": c1}
    placed.append(p)
    return p


def _add_L(rng, terrain, placed, top, c0, w, W, waterline_row):
    """Weird shape: a horizontal arm plus a short leg at one end (blob-merged)."""
    p = _add_rect(terrain, placed, top, c0, c0 + w - 1, rng.randint(1, 2), W, waterline_row)
    if p is None:
        return None
    leg = p["c1"] if rng.random() < 0.5 else p["c0"]
    _add_rect(terrain, placed, top + 1, leg, leg + rng.randint(0, 1),
              rng.randint(1, MAX_THICK), W, waterline_row)
    return p


def _add_stairs(rng, terrain, placed, top, c0, w, W, waterline_row, lo):
    """Weird shape: 2-3 stepped blocks (blob-merged into a staircase)."""
    n = rng.randint(2, 3)
    sw = max(1, w // n)
    d = rng.choice([-1, 1])
    first, t = None, top
    for i in range(n):
        t = max(2, min(lo, t))
        pp = _add_rect(terrain, placed, t, c0 + i * sw, c0 + i * sw + sw - 1,
                       rng.randint(1, 2), W, waterline_row)
        first = first or pp
        t += d
    return first


def generate_level(rng, index):
    # A connected field of small/medium platforms spread across BOTH axes — each
    # placed within jump reach of an existing one, so the player can hop between
    # them. Less linear and not built from tall pillars.
    W = rng.randint(50, 110)
    H = rng.randint(16, 24)
    waterline_row = H - 1
    lo = waterline_row - 2          # lowest platform surface (just above water)
    hi = 2                          # highest surface
    GAP = MAX_GAP_TILES             # ~4 lateral jump reach
    RISE = MAX_RISE_TILES           # ~4 vertical reach (double jump)

    def reach_top(base_top, dy):
        return max(hi, min(lo, base_top + dy))

    terrain, placed, bridges = [], [], []
    cur = _add_rect(terrain, placed, lo, 0, rng.randint(3, 6), rng.randint(1, MAX_THICK),
                    W, waterline_row)

    x = cur["c1"]
    while x < W - 7:
        base = rng.choice(placed[-3:])                 # build off a recent platform
        gap = rng.randint(2, GAP)
        top = reach_top(base["top"], rng.randint(-RISE, RISE))
        c0 = base["c1"] + gap
        w = rng.randint(2, 6)
        roll = rng.random()
        if roll < 0.18:
            cur = _add_L(rng, terrain, placed, top, c0, w, W, waterline_row)
        elif roll < 0.33:
            cur = _add_stairs(rng, terrain, placed, top, c0, w, W, waterline_row, lo)
        else:
            cur = _add_rect(terrain, placed, top, c0, c0 + w - 1,
                            rng.randint(1, MAX_THICK), W, waterline_row)
        if cur is None:
            x += 3
            continue
        # wood bridge spanning a same-height gap we just crossed
        if abs(top - base["top"]) <= 1 and gap >= 2 and rng.random() < 0.5:
            bridges.append({"type": "bridge", "row": base["top"],
                            "col_start": base["c1"] + 1, "col_end": c0 - 1})
        # vertical complexity: sometimes stack a small ledge above
        if rng.random() < 0.45:
            up = reach_top(top, -rng.randint(2, RISE))
            _add_rect(terrain, placed, up, c0 + rng.randint(-2, 1),
                      c0 + rng.randint(1, 4), 1, W, waterline_row)
        x = max(x + 2, cur["c1"])

    cur = _add_rect(terrain, placed, reach_top(lo, -rng.randint(0, 6)),
                    W - rng.randint(3, 6), W - 1, rng.randint(1, MAX_THICK), W, waterline_row)
    terrain += bridges

    first, last = placed[0], cur
    spawn_col, spawn_row = first["c0"], first["top"] - 1
    exit_col, exit_row = last["c1"], last["top"] - 1
    save_col = spawn_col
    reserved = {spawn_col, save_col, exit_col}

    spots = [(c, p["top"]) for p in placed for c in range(p["c0"], p["c1"] + 1)]
    enemy_spots = [(c, t) for (c, t) in spots if c not in reserved]
    rng.shuffle(enemy_spots)
    n = min(rng.randint(2, 6), len(enemy_spots))
    enemies = [{"col": c, "row": t - 1} for (c, t) in enemy_spots[:n]]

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
