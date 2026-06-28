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
    """Add one small/medium solid platform (min width 2 — no single-tile blocks)."""
    c0, c1 = max(0, c0), min(W - 1, c1)
    if c1 - c0 < 1:                      # bump single-tile blocks up to width 2
        c1 = min(W - 1, c0 + 1)
        c0 = max(0, c1 - 1)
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
    # A base ground level (with jumpable holes that drop to the water) plus a
    # field of small/medium platforms floating above it — complex across BOTH
    # axes. Coins/chests sit on the high platforms to reward climbing.
    W = rng.randint(50, 110)
    H = rng.randint(18, 26)
    waterline_row = H - 1
    ground_top = waterline_row - 3      # 3-thick base ground sits just above water
    hi = 2                              # highest platform surface
    GAP = MAX_GAP_TILES                 # ~4 lateral reach
    RISE = MAX_RISE_TILES               # ~4 vertical reach (double jump)

    terrain, placed, bridges = [], [], []

    # 1. base ground with jumpable holes (a hole exposes the water below)
    c = 0
    while c < W:
        run = min(rng.randint(6, 16), W - c)
        _add_rect(terrain, placed, ground_top, c, c + run - 1, 3, W, waterline_row)
        c += run
        if c < W - 3:
            c += rng.randint(2, GAP)            # hole
    if placed[-1]["c1"] < W - 1:                # exit needs ground at the right edge
        _add_rect(terrain, placed, ground_top, W - rng.randint(4, 8), W - 1, 3, W, waterline_row)
    n_ground = len(placed)

    # 2. dense floating field above the ground — many small/medium platforms
    #    reachable by jumping, spread across BOTH axes for vertical + lateral
    #    complexity (build off any existing platform, bias upward)
    for _ in range(W // 3):
        base = rng.choice(placed)
        gap = rng.randint(2, GAP)
        c0 = base["c1"] + gap if rng.random() < 0.5 else base["c0"] - gap - rng.randint(2, 5)
        top = max(hi, min(ground_top - 2, base["top"] - rng.randint(1, RISE)))
        w = rng.randint(2, 6)
        roll = rng.random()
        if roll < 0.2:
            cur = _add_L(rng, terrain, placed, top, c0, w, W, waterline_row)
        elif roll < 0.38:
            cur = _add_stairs(rng, terrain, placed, top, c0, w, W, waterline_row, ground_top - 2)
        else:
            cur = _add_rect(terrain, placed, top, c0, c0 + w - 1,
                            rng.randint(1, MAX_THICK), W, waterline_row)
        if cur is None:
            continue
        # vertical web: often stack another ledge above, building height
        if rng.random() < 0.5:
            _add_rect(terrain, placed, max(hi, cur["top"] - rng.randint(2, RISE)),
                      cur["c0"] + rng.randint(-1, 2), cur["c0"] + rng.randint(2, 5),
                      1, W, waterline_row)
        # wood bridge across a same-height gap
        if gap >= 2 and abs(top - base["top"]) <= 1:
            a, b = sorted((base["c1"], cur["c0"]))
            if b - a >= 2 and rng.random() < 0.4:
                bridges.append({"type": "bridge", "row": top, "col_start": a + 1, "col_end": b - 1})
    terrain += bridges
    floating = placed[n_ground:]

    spawn_col = placed[0]["c0"]
    exit_col = W - 1
    save_col = spawn_col
    reserved = {spawn_col, save_col, exit_col}

    # 3. coins/chests reward climbing — on the highest floating platforms
    # rewards scale with difficulty: chest on the highest platform, and more coins
    # the higher (harder to reach) the platform.
    items = []
    high = sorted(floating, key=lambda p: p["top"])      # highest (smallest row) first
    if high:
        tp = high[0]
        items.append({"type": "chest", "col": (tp["c0"] + tp["c1"]) // 2, "row": tp["top"] - 1})
    for rank, p in enumerate(high[1: 1 + rng.randint(5, 8)]):
        n_coins = 2 if rank < 3 else 1                   # highest reachable ledges get a cluster
        cx = (p["c0"] + p["c1"]) // 2
        for j in range(min(n_coins, p["c1"] - p["c0"] + 1)):
            items.append({"type": "coin", "col": min(p["c1"], cx + j), "row": p["top"] - 1})
    item_cols = {it["col"] for it in items}

    # 4. enemies on platform tops, clear of doors/spawn and item tiles
    spots = [(c, p["top"]) for p in placed for c in range(p["c0"], p["c1"] + 1)]
    enemy_spots = [(c, t) for (c, t) in spots if c not in reserved and c not in item_cols]
    rng.shuffle(enemy_spots)
    n = min(rng.randint(2, 6), len(enemy_spots))
    enemies = [{"col": c, "row": t - 1} for (c, t) in enemy_spots[:n]]

    return {
        "name": "level%03d" % index,
        "biome": "GrassLand",
        "width_tiles": W,
        "height_tiles": H,
        "waterline_row": waterline_row,
        "player_spawn": {"col": spawn_col, "row": ground_top - 1},
        "terrain_shapes": terrain,
        "props": [],
        "items": items,
        "enemies": enemies,
        "save_door": {"col": save_col, "row": ground_top - 1, "target_scene": ""},
        "exit_door": {"col": exit_col, "row": ground_top - 1, "target_scene": ""},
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
