#!/usr/bin/env python3
"""Procedurally generate Templar level JSON specs for the VLM dataset.

Each level is a base ground level (with jumpable water holes) plus a field of
small/medium floating platforms above it, spread across both axes. Terrain is
`solid_block` masses (blob-autotiled) + one-row `floating_platform` ledges +
wooden `bridge` spans; complex shapes (L / stairs) are kept >=2 tiles thick and
islands are >=1 tile apart. No decorative props (added downstream); coins/chests
(`items`) sit on the highest platforms to reward climbing. Jump physics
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


def _rect_cells(top, c0, c1, thick, W, waterline_row):
    """Cells + solid_block dict for one rectangle (min width 2), or (None, None)."""
    c0, c1 = max(0, c0), min(W - 1, c1)
    if c1 - c0 < 1:
        return None, None
    top = max(1, min(top, waterline_row - 1))
    bot = min(waterline_row - 1, top + min(thick, MAX_THICK) - 1)
    cells = {(c, r) for c in range(c0, c1 + 1) for r in range(top, bot + 1)}
    return cells, [{"type": "solid_block", "row_start": top, "row_end": bot,
                    "col_start": c0, "col_end": c1}]


def _L_cells(rng, top, c0, w, W, waterline_row):
    """Weird shape: a 2-thick horizontal arm + a 2-wide leg dropping at one end."""
    ac, ad = _rect_cells(top, c0, c0 + w - 1, 2, W, waterline_row)
    if ac is None:
        return None, None
    legc = c0 if rng.random() < 0.5 else c0 + w - 2
    lc, ld = _rect_cells(top + 2, legc, legc + 1, rng.randint(2, 3), W, waterline_row)
    return (ac | lc, ad + ld) if lc else (ac, ad)


def _stairs_cells(rng, top, c0, w, W, waterline_row, lo):
    """Weird shape: 2-3 stepped 2-thick blocks forming a staircase."""
    n = rng.randint(2, 3)
    sw = max(2, w // n)
    d = rng.choice([-1, 1])
    cells, dicts, t = set(), [], top
    for i in range(n):
        t = max(2, min(lo, t))
        cc, dd = _rect_cells(t, c0 + i * sw, c0 + i * sw + sw - 1, 2, W, waterline_row)
        if cc:
            cells |= cc
            dicts += dd
        t += d
    return (cells, dicts) if cells else (None, None)


def generate_level(rng, index):
    # Base ground (with jumpable water holes) + a field of small/medium floating
    # platforms above it. Islands are kept >=1 tile apart so they read cleanly and
    # stay playable; complex shapes (L / stairs) are >=2 tiles thick so they
    # autotile with proper edges AND inner corners.
    W = rng.randint(50, 110)
    H = rng.randint(18, 26)
    waterline_row = H - 1
    ground_top = waterline_row - 3
    hi = 2
    GAP = MAX_GAP_TILES
    RISE = MAX_RISE_TILES

    terrain, placed = [], []

    # 1. base ground: runs separated by jumpable holes (a hole exposes the water)
    c = 0
    while c < W:
        c1 = min(c + rng.randint(6, 16) - 1, W - 1)
        _add_rect(terrain, placed, ground_top, c, c1, 3, W, waterline_row)
        if c1 >= W - 1:
            break
        c = c1 + 1 + rng.randint(2, GAP)        # jumpable hole, then the next run
    if placed[-1]["c1"] < W - 1:                # close any trailing gap so the exit has ground
        terrain[-1]["col_end"] = W - 1
        placed[-1]["c1"] = W - 1

    occupied = {(col, r) for s in terrain
                for col in range(s["col_start"], s["col_end"] + 1)
                for r in range(s["row_start"], s["row_end"] + 1)}

    def fits(cells):
        for (col, r) in cells:
            if not (hi <= r <= ground_top - 2):
                return False
            for dc in (-1, 0, 1):
                for dr in (-1, 0, 1):
                    if (col + dc, r + dr) in occupied:
                        return False
        return True

    # 2. floating field — only keep platforms that don't touch existing terrain
    floating = []
    for _ in range(W):
        anchor = rng.choice(placed + floating)
        gap = rng.randint(2, GAP)
        w = rng.randint(3, 7)
        top = max(hi, min(ground_top - 2, anchor["top"] - rng.randint(1, RISE)))
        c0 = anchor["c1"] + gap if rng.random() < 0.5 else anchor["c0"] - gap - w
        roll = rng.random()
        if roll < 0.22:
            cells, dicts = _L_cells(rng, top, c0, w, W, waterline_row)
        elif roll < 0.4:
            cells, dicts = _stairs_cells(rng, top, c0, w, W, waterline_row, ground_top - 2)
        else:
            cells, dicts = _rect_cells(top, c0, c0 + w - 1, rng.randint(2, 3), W, waterline_row)
        if cells and fits(cells):
            terrain += dicts
            occupied |= cells
            t = min(r for (_col, r) in cells)
            cols = sorted(_col for (_col, r) in cells if r == t)
            floating.append({"top": t, "c0": cols[0], "c1": cols[-1]})

    # 3. wood bridges across clear, same-height gaps between platforms
    rows = {}
    for p in floating:
        rows.setdefault(p["top"], []).append(p)
    for top, ps in rows.items():
        ps.sort(key=lambda p: p["c0"])
        for a, b in zip(ps, ps[1:]):
            g0, g1 = a["c1"] + 1, b["c0"] - 1
            if 2 <= g1 - g0 + 1 <= GAP + 1 and rng.random() < 0.5 \
                    and all((col, top) not in occupied for col in range(g0, g1 + 1)):
                terrain.append({"type": "bridge", "row": top, "col_start": g0, "col_end": g1})
                occupied |= {(col, top) for col in range(g0, g1 + 1)}

    # spawn on the leftmost ground island (its left edge, slight variation)
    gnd = placed[0]
    spawn_col = gnd["c0"] + rng.randint(0, min(2, gnd["c1"] - gnd["c0"]))
    exit_col, save_col = W - 1, spawn_col
    reserved = {spawn_col, save_col, exit_col}

    # 4. rewards scale with difficulty: chest on the highest platform, more coins
    #    the higher (harder to reach) the platform.
    items = []
    high = sorted(floating, key=lambda p: p["top"])
    if high:
        tp = high[0]
        items.append({"type": "chest", "col": (tp["c0"] + tp["c1"]) // 2, "row": tp["top"] - 1})
    for rank, p in enumerate(high[1: 1 + rng.randint(5, 8)]):
        n_coins = 2 if rank < 3 else 1
        cx = (p["c0"] + p["c1"]) // 2
        for j in range(min(n_coins, p["c1"] - p["c0"] + 1)):
            items.append({"type": "coin", "col": min(p["c1"], cx + j), "row": p["top"] - 1})
    item_cols = {it["col"] for it in items}

    # 5. enemies on platform tops, clear of doors/spawn and item tiles
    spots = [(col, p["top"]) for p in (placed + floating) for col in range(p["c0"], p["c1"] + 1)]
    enemy_spots = [(col, t) for (col, t) in spots if col not in reserved and col not in item_cols]
    rng.shuffle(enemy_spots)
    n = min(rng.randint(2, 6), len(enemy_spots))
    enemies = [{"col": col, "row": t - 1} for (col, t) in enemy_spots[:n]]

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
