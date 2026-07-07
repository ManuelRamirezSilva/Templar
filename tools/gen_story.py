#!/usr/bin/env python3
"""Generate the story campaign: one level per biome, each harder than the last.

The game's Play flow (scripts/select.gd) picks up scenes/story_NN_*.tscn as its
default playlist; every exit door has next_door, so passing a level drops you
into the next one. Difficulty ramps three ways with the level index: harder
terrain archetypes, +index extra enemies, and a taller/wider map. Unlike the
dataset generator, every story level is re-rolled until a conservative
jump-physics BFS proves the exit is reachable from the spawn.

Usage:
    python3 tools/gen_story.py [--seed 7] [--out scenes]
"""
import argparse
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_levels import (MAX_GAP_TILES, _fill_cells,
                        _standable_tops, generate_level,
                        arch_sparse_open, arch_staircase, arch_islands,
                        arch_plateaus, arch_long_platforms, arch_pillars,
                        arch_vertical_climb, arch_combat_arena)
from tscn_from_json import build_tscn

# Biome progression (pastoral -> hostile -> the enemy's keep), each with a pool
# of archetypes matching its difficulty tier.
_GENTLE = [arch_sparse_open, arch_staircase]
_TRICKY = [arch_islands, arch_plateaus, arch_long_platforms]
_BRUTAL = [arch_pillars, arch_vertical_climb, arch_combat_arena]
CAMPAIGN = [
    ("GrassLand",  _GENTLE),
    ("Desert",     _GENTLE),
    ("SnowLand",   _TRICKY),
    ("Cave",       _TRICKY),
    ("Dungeon",    _TRICKY),
    ("Factory",    _BRUTAL),
    ("Stronghold", _BRUTAL),
]

# Decorative floor props per biome — subsets of BIOMES[biome]["props"] that
# read well standing on the ground (no ceiling stalactites / wall webs).
# Factory is absent on purpose: its pipes only make sense connected, so it
# gets assembled pipe runs (_pipe_runs) instead of random singles.
FLOOR_PROPS = {
    "GrassLand": ["tree", "chopped", "trunk", "bush", "flower1", "flower2",
                  "flower3", "stone1", "stone3", "tall1", "tall2", "grassup"],
    "Desert":    ["tree", "cactus1", "cactus2", "cactus3", "bush", "bush2",
                  "stone1", "stone3", "skull", "bones", "sand"],
    "SnowLand":  ["tree", "trunk", "bush", "bush2", "flower1", "stone1",
                  "stone3", "snowpile1", "snowpile2", "snowman", "icepick"],
    "Cave":      ["stone1", "stone3", "mound_l", "mound_r", "jewel1", "jewel2",
                  "pickaxe", "bones", "bag", "helmet"],
    "Dungeon":   ["coffin1", "coffin2", "jar1", "jar2", "skull", "bone",
                  "ribcage", "debris1", "debris2", "sword"],
    "Stronghold": ["barrel", "chair", "table_l", "table", "table_r", "shield1",
                   "shield2", "sword", "jar", "cross", "rack", "flag", "armor"],
}


def _used_cols(spec):
    used = {spec["player_spawn"]["col"], spec["save_door"]["col"],
            spec["exit_door"]["col"]}
    used |= {it["col"] for it in spec["items"]}
    return used


def _pipe_runs(rng, spec):
    """Factory decoration: connected pipe assemblies lying on flat tops. Each
    run is end + straights/valve + end, where ends either dive into the ground
    (Down elbows) or are capped (Stop pieces); some runs grow a capped riser."""
    used = _used_cols(spec)
    props = []
    for s in spec["terrain_shapes"]:
        w = s["col_end"] - s["col_start"] + 1
        if w < 5 or rng.random() < 0.25:
            continue
        n = rng.randint(3, min(7, w - 2))
        c0 = rng.randint(s["col_start"] + 1, s["col_end"] + 1 - n)
        if any(c in used for c in range(c0, c0 + n)):
            continue
        r = s["row"] - 1
        buried = rng.random() < 0.5
        left, right = ("pipe_dr", "pipe_dl") if buried else ("cap_right", "cap_left")
        kinds = [left] + [rng.choice(["pipe_h", "pipe_h", "valve"])
                          for _ in range(n - 2)] + [right]
        if n >= 4 and rng.random() < 0.6:      # riser: tee up to a capped stub
            i = rng.randint(1, n - 2)
            kinds[i] = "tee_up"
            props.append({"type": "cap_down", "col": c0 + i, "row": r - 1})
        props += [{"type": t, "col": c0 + i, "row": r} for i, t in enumerate(kinds)]
    return props


def scatter_props(rng, spec, biome):
    """Drop decorative props on standable tops, skipping columns already used
    by the spawn, doors or items. Purely cosmetic (Props z_index -1)."""
    if biome == "Factory":
        return _pipe_runs(rng, spec)
    fb = spec["waterline_row"] - 1
    occ = set().union(*(_fill_cells(s, fb) for s in spec["terrain_shapes"]))
    tops = _standable_tops(spec["terrain_shapes"], occ)
    used = _used_cols(spec)
    props, next_col = [], 0
    for c, r in sorted(tops):
        if c < next_col or c in used:
            continue
        props.append({"type": rng.choice(FLOOR_PROPS[biome]), "col": c, "row": r - 1})
        next_col = c + rng.randint(1, 3)
    return props


def exit_reachable(spec):
    """Conservative BFS from spawn to exit over standable surface tops, using
    the generator's MAX_GAP_TILES horizontal budget (one more when dropping).
    Rising hops are stricter than the dataset BFS: rise is capped at 3 tiles
    (a comfortable double jump, not a frame-perfect MAX_RISE_TILES one) and
    the takeoff column must be clear for the whole climb — checking landing
    spots only let layouts through where an overhang blocked the sole ascent
    (the original story_05 spawn pit was inescapable in practice)."""
    # ponytail: no mid-arc collision model; simulate the jump parabola if
    # another impossible layout ever slips through.
    fb = spec["waterline_row"] - 1
    occ = set().union(*(_fill_cells(s, fb) for s in spec["terrain_shapes"]))
    tops = _standable_tops(spec["terrain_shapes"], occ)
    start = (spec["player_spawn"]["col"], spec["player_spawn"]["row"] + 1)
    goal = (spec["exit_door"]["col"], spec["exit_door"]["row"] + 1)

    def clear_climb(c, r, rise):
        # rows above the takeoff tile, up to one over the landing height
        return all((c, r - k) not in occ for k in range(2, rise + 3))

    frontier, seen = [start], {start}
    while frontier:
        c, r = frontier.pop()
        if (c, r) == goal:
            return True
        for c2, r2 in tops:
            if (c2, r2) in seen:
                continue
            dc, rise = abs(c2 - c), r - r2
            ok = (dc <= MAX_GAP_TILES and rise <= 3 and clear_climb(c, r, rise)) \
                if rise > 0 else dc <= MAX_GAP_TILES + 1
            if ok:
                seen.add((c2, r2))
                frontier.append((c2, r2))
    return False


def build_campaign(seed=7):
    rng = random.Random(seed)
    specs = []
    for i, (biome, tier) in enumerate(CAMPAIGN):
        for _ in range(200):  # re-roll until provably beatable
            spec = generate_level(rng, i, arch=rng.choice(tier),
                                  enemy_boost=i, height=18 + i)
            if exit_reachable(spec):
                break
        else:
            raise RuntimeError("no reachable layout for campaign level %d" % i)
        spec["name"] = "story_%02d_%s" % (i + 1, biome.lower())
        spec["biome"] = biome
        spec["props"] = scatter_props(rng, spec, biome)
        specs.append(spec)
    return specs


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default=os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scenes"))
    args = ap.parse_args()
    for spec in build_campaign(args.seed):
        path = os.path.join(args.out, spec["name"] + ".tscn")
        with open(path, "w") as f:
            f.write(build_tscn(spec))
        print("wrote %s  (%s, %dx%d, %d enemies)" % (
            path, spec["biome"], spec["width_tiles"], spec["height_tiles"],
            len(spec["enemies"])))


if __name__ == "__main__":
    main()
