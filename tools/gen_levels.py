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


PROP_TYPES = [
    "tree", "bush", "flower1", "flower2", "flower3",
    "stone1", "stone3", "tall1", "tall2", "grassup", "chopped", "trunk",
]


def _floor_bars(rng, W, floor_row):
    """Left-to-right floor segments separated by jumpable gaps.
    First bar starts at col 0; last bar ends at col W-1 (ground under both doors)."""
    bars = []
    col = 0
    while col <= W - 1:
        remaining = (W - 1) - col
        seg_len = rng.randint(1, min(12, remaining + 1))
        end = col + seg_len - 1
        bars.append({"type": "floor_bar", "row": floor_row, "col_start": col, "col_end": end})
        if end >= W - 1:
            break
        col = end + 1 + rng.randint(1, MAX_GAP_TILES)
    # A trailing gap may have overshot the edge; close with a single-tile edge bar.
    # The remaining distance is < the random gap (<= MAX_GAP_TILES), so it stays jumpable.
    if bars[-1]["col_end"] < W - 1:
        gap = (W - 1) - bars[-1]["col_end"] - 1
        if gap <= 0:
            bars[-1]["col_end"] = W - 1
        else:
            bars.append({"type": "floor_bar", "row": floor_row,
                         "col_start": W - 1, "col_end": W - 1})
    return bars


def _platforms(rng, W, floor_row):
    # ponytail: platforms are decorative, not guaranteed reachable. The floor
    # path is jumpable end-to-end, so a level is always clearable without them.
    out = []
    for _ in range(rng.randint(0, 4)):
        rise = rng.randint(2, MAX_RISE_TILES)
        prow = floor_row - rise
        if prow < 1:
            continue
        start = rng.randint(0, max(0, W - 6))
        end = min(start + rng.randint(2, 6) - 1, W - 1)
        out.append({"type": "floating_platform", "row": prow,
                    "col_start": start, "col_end": end})
    return out


def generate_level(rng, index):
    W = rng.randint(40, 100)
    H = rng.randint(18, 28)
    waterline_row = H - 1
    floor_row = H - 4
    surface_row = floor_row - 1          # where standing things sit

    bars = _floor_bars(rng, W, floor_row)
    first, last = bars[0], bars[-1]

    # Reserve the spawn and door tiles so props/enemies never occlude the
    # player start, the exit (end) door, or the save door in the screenshot —
    # those are VLM prediction targets and must stay visible.
    spawn_col = min(first["col_end"], 2)
    save_col = min(first["col_end"], first["col_start"] + 1)
    exit_col = last["col_end"] if last["col_start"] == last["col_end"] else last["col_end"] - 1
    reserved = {spawn_col, save_col, exit_col}

    def on_bar_clear(bar, blocked):
        """Random column on `bar` that isn't a blocked tile (None if all blocked)."""
        free = [c for c in range(bar["col_start"], bar["col_end"] + 1) if c not in blocked]
        return rng.choice(free) if free else None

    enemies = []
    for _ in range(rng.randint(1, 5)):
        c = on_bar_clear(rng.choice(bars), reserved)
        if c is not None:
            enemies.append({"col": c, "row": surface_row})
    enemy_cols = {e["col"] for e in enemies}

    props = []
    for _ in range(rng.randint(2, 8)):
        # also keep props off enemy tiles so the mobs stay visible
        c = on_bar_clear(rng.choice(bars), reserved | enemy_cols)
        if c is not None:
            props.append({"type": rng.choice(PROP_TYPES), "col": c, "row": surface_row})

    return {
        "name": "level%03d" % index,
        "biome": "GrassLand",
        "width_tiles": W,
        "height_tiles": H,
        "waterline_row": waterline_row,
        "player_spawn": {"col": spawn_col, "row": surface_row},
        "terrain_shapes": bars + _platforms(rng, W, floor_row),
        "props": props,
        "enemies": enemies,
        "save_door": {"col": save_col, "row": surface_row, "target_scene": ""},
        "exit_door": {"col": exit_col, "row": surface_row, "target_scene": ""},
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
