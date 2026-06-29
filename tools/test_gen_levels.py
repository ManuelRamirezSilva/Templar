import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen_levels import max_jump_distance_tiles, is_gap_jumpable, MAX_GAP_TILES, MAX_THICK
import random
from gen_levels import generate_level
from tscn_from_json import build_tscn   # the existing converter is the validation oracle
from tscn_from_json import _expand_shapes


def test_jump_distance_matches_physics():
    # SPEED 330, |JUMP_VELOCITY| 560, GRAVITY 1400 -> airtime 0.8s -> 264px -> 5.5 tiles
    d = max_jump_distance_tiles()
    assert 5.0 < d < 6.0, d


def test_gap_jumpable_boundary():
    assert is_gap_jumpable(MAX_GAP_TILES)
    assert not is_gap_jumpable(MAX_GAP_TILES + 10)


REQUIRED_KEYS = (
    "name", "width_tiles", "height_tiles", "waterline_row",
    "player_spawn", "terrain_shapes", "props", "enemies",
    "save_door", "exit_door",
)


def test_generated_spec_has_required_keys():
    spec = generate_level(random.Random(0), 0)
    for k in REQUIRED_KEYS:
        assert k in spec, k


def test_generated_spec_converts():
    spec = generate_level(random.Random(0), 0)
    assert build_tscn(spec).startswith("[gd_scene"), "converter rejected generated spec"


def test_props_and_enemies_clear_of_doors_and_spawn():
    # The player start, save door and exit door tiles must never have a prop or
    # an enemy on them, so they stay visible for the VLM to predict.
    rng = random.Random(0)
    for i in range(100):
        spec = generate_level(rng, i)
        reserved = {
            spec["player_spawn"]["col"],
            spec["save_door"]["col"],
            spec["exit_door"]["col"],
        }
        sr = spec["player_spawn"]["row"]
        for p in spec["props"]:
            assert not (p["row"] == sr and p["col"] in reserved), (i, "prop", p)
        for e in spec["enemies"]:
            assert not (e["row"] == sr and e["col"] in reserved), (i, "enemy", e)


def _terrain_cells(spec):
    cells = set()
    for s in spec["terrain_shapes"]:
        if "row_start" in s:
            for r in range(s["row_start"], s["row_end"] + 1):
                for c in range(s["col_start"], s["col_end"] + 1):
                    cells.add((c, r))
        else:
            for c in range(s["col_start"], s["col_end"] + 1):
                cells.add((c, s["row"]))
    return cells


def test_generator_emits_no_props():
    rng = random.Random(0)
    for i in range(30):
        assert generate_level(rng, i)["props"] == []


def test_has_solid_block_ground():
    rng = random.Random(1)
    for i in range(20):
        types = {s["type"] for s in generate_level(rng, i)["terrain_shapes"]}
        assert "solid_block" in types, types


def test_spawn_near_left_on_ground_and_exit_right():
    rng = random.Random(2)
    for i in range(20):
        spec = generate_level(rng, i)
        cells = _terrain_cells(spec)
        sp = spec["player_spawn"]
        assert sp["col"] <= 2                          # leftmost / almost leftmost
        assert (sp["col"], sp["row"] + 1) in cells     # standing on a ground island
        assert spec["exit_door"]["col"] == spec["width_tiles"] - 1


def test_levels_have_verticality():
    rng = random.Random(3)
    heights = set()
    for i in range(20):
        for s in generate_level(rng, i)["terrain_shapes"]:
            if "row_start" in s:
                heights.add(s["row_start"])
    assert len(heights) >= 3, heights


def test_enemies_stand_on_terrain():
    rng = random.Random(4)
    for i in range(30):
        spec = generate_level(rng, i)
        cells = _terrain_cells(spec)
        for e in spec["enemies"]:
            assert (e["col"], e["row"] + 1) in cells, (i, e)


def test_no_duplicate_terrain_cells_after_expand():
    rng = random.Random(5)
    for i in range(30):
        spec = generate_level(rng, i)
        flat = _expand_shapes(spec["terrain_shapes"])
        coords = [(c, r) for (c, r, *_rest) in flat]
        assert len(coords) == len(set(coords)), i


def test_no_tall_pillars():
    # structures are small/medium: every solid_block is at most MAX_THICK tall
    rng = random.Random(6)
    for i in range(30):
        for s in generate_level(rng, i)["terrain_shapes"]:
            if "row_start" in s:
                assert s["row_end"] - s["row_start"] + 1 <= MAX_THICK, (i, s)


def test_bridges_appear():
    # wood bridges show up across a batch (probabilistic, but near-certain over 40)
    rng = random.Random(7)
    seen = False
    for i in range(40):
        if any(s["type"] == "bridge" for s in generate_level(rng, i)["terrain_shapes"]):
            seen = True
            break
    assert seen, "no bridges generated across 40 levels"


def test_no_terrain_at_or_below_waterline():
    rng = random.Random(8)
    for i in range(30):
        spec = generate_level(rng, i)
        wl = spec["waterline_row"]
        for (c, r) in _terrain_cells(spec):
            assert r < wl, (i, c, r, wl)


def test_min_platform_width():
    # no single-tile blocks: every solid_block spans at least 2 columns
    rng = random.Random(11)
    for i in range(30):
        for s in generate_level(rng, i)["terrain_shapes"]:
            if "row_start" in s:
                assert s["col_end"] - s["col_start"] + 1 >= 2, (i, s)


def test_items_reward_exploration():
    # coins and chests appear and sit on a platform (so the player must reach them)
    rng = random.Random(12)
    saw_coin = saw_chest = False
    for i in range(20):
        spec = generate_level(rng, i)
        cells = _terrain_cells(spec)
        for it in spec.get("items", []):
            assert it["type"] in ("coin", "chest"), it
            assert (it["col"], it["row"] + 1) in cells, (i, it)
            saw_coin |= it["type"] == "coin"
            saw_chest |= it["type"] == "chest"
    assert saw_coin and saw_chest


def test_islands_do_not_overlap():
    # solid_blocks must not share cells — islands stay separated (playable, clean)
    rng = random.Random(15)
    for i in range(30):
        spec = generate_level(rng, i)
        total, union = 0, set()
        for s in spec["terrain_shapes"]:
            if "row_start" in s:
                cs = {(c, r) for c in range(s["col_start"], s["col_end"] + 1)
                              for r in range(s["row_start"], s["row_end"] + 1)}
                total += len(cs)
                union |= cs
        assert total == len(union), (i, total - len(union))


def test_spec_with_items_converts():
    spec = generate_level(random.Random(13), 0)
    assert spec["items"], "expected items"
    tscn = build_tscn(spec)
    assert 'name="Items"' in tscn
    assert "res://assets/items/coin.png" in tscn or "res://assets/items/chest.png" in tscn


if __name__ == "__main__":
    for _name, _fn in sorted(globals().items()):
        if _name.startswith("test_") and callable(_fn):
            _fn(); print("ok", _name)
    print("ALL PASS")
