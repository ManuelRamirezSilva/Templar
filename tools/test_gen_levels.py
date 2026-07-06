import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen_levels import max_jump_distance_tiles, is_gap_jumpable, MAX_GAP_TILES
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


def _surface_cells(spec):
    """Top-edge (walkable surface) cells of every terrain shape."""
    cells = set()
    for s in spec["terrain_shapes"]:
        for c in range(s["col_start"], s["col_end"] + 1):
            cells.add((c, s["row"]))
    return cells


def test_generator_emits_no_props():
    rng = random.Random(0)
    for i in range(30):
        assert generate_level(rng, i)["props"] == []


def test_terrain_is_surface_schema():
    # every shape is a SURFACE: a typed top edge (row + col span), with NO filled
    # extent (row_start/row_end) for the VLM to paint.
    rng = random.Random(1)
    for i in range(30):
        shapes = generate_level(rng, i)["terrain_shapes"]
        for s in shapes:
            assert s["type"] in ("ground", "platform"), s
            assert "row" in s and "col_start" in s and "col_end" in s, s
            assert "row_start" not in s and "row_end" not in s, s


def test_ground_is_always_present():
    rng = random.Random(1)
    for i in range(20):
        types = {s["type"] for s in generate_level(rng, i)["terrain_shapes"]}
        assert "ground" in types, types


def test_levels_are_16_9():
    # width:height matches 16:9 within a tile of rounding
    rng = random.Random(9)
    for i in range(30):
        spec = generate_level(rng, i)
        W, H = spec["width_tiles"], spec["height_tiles"]
        assert abs(W - H * 16 / 9) <= 0.5, (i, W, H)


def test_spawn_and_exit_stand_on_terrain():
    # spawn and exit are placed on real surfaces (archetypes vary where the exit
    # is — far right, or up top for vertical climbs — so don't assume positions)
    rng = random.Random(2)
    for i in range(40):
        spec = generate_level(rng, i)
        cells = _surface_cells(spec)
        sp, ex = spec["player_spawn"], spec["exit_door"]
        assert (sp["col"], sp["row"] + 1) in cells, (i, "spawn", sp)
        assert (ex["col"], ex["row"] + 1) in cells, (i, "exit", ex)


def test_has_water_flag_present_and_bool():
    rng = random.Random(20)
    for i in range(30):
        hw = generate_level(rng, i)["has_water"]
        assert isinstance(hw, bool), hw


def test_no_water_levels_put_waterline_off_map():
    # when a level has no water, the waterline sits at/below the map bottom so
    # nothing reads as a water body
    rng = random.Random(21)
    for i in range(60):
        spec = generate_level(rng, i)
        if not spec["has_water"]:
            assert spec["waterline_row"] >= spec["height_tiles"], spec["waterline_row"]


def test_archetype_variety():
    # the generator must produce structurally DIFFERENT levels, not one mould
    rng = random.Random(123)
    waters, plat_counts, enemy_counts = set(), [], []
    for i in range(120):
        spec = generate_level(rng, i)
        waters.add(spec["has_water"])
        plat_counts.append(sum(1 for s in spec["terrain_shapes"] if s["type"] == "platform"))
        enemy_counts.append(len(spec["enemies"]))
    assert waters == {True, False}, "some levels should have water, some not"
    assert any(p == 0 for p in plat_counts), "some levels should have no platforms"
    assert max(plat_counts) >= 6, "some levels should be platform-dense"
    assert max(enemy_counts) >= 6, "some levels should be combat-heavy"
    assert min(enemy_counts) <= 1, "some levels should be near-empty of enemies"


def test_levels_have_verticality():
    rng = random.Random(3)
    heights = set()
    for i in range(20):
        for s in generate_level(rng, i)["terrain_shapes"]:
            heights.add(s["row"])
    assert len(heights) >= 3, heights


def test_enemies_stand_on_terrain():
    rng = random.Random(4)
    for i in range(30):
        spec = generate_level(rng, i)
        cells = _surface_cells(spec)
        for e in spec["enemies"]:
            assert (e["col"], e["row"] + 1) in cells, (i, e)


def test_no_duplicate_terrain_cells_after_expand():
    rng = random.Random(5)
    for i in range(30):
        spec = generate_level(rng, i)
        flat = _expand_shapes(spec["terrain_shapes"], spec["waterline_row"] - 1)
        coords = [(c, r) for (c, r, *_) in flat]
        assert len(coords) == len(set(coords)), i


def test_no_terrain_at_or_below_waterline():
    rng = random.Random(8)
    for i in range(30):
        spec = generate_level(rng, i)
        wl = spec["waterline_row"]
        # surfaces sit above the waterline, and the deepest converter fill
        # (floor_bottom = wl - 1) stays above it too
        for (c, r) in _surface_cells(spec):
            assert r < wl, (i, c, r, wl)
        flat = _expand_shapes(spec["terrain_shapes"], wl - 1)
        for (c, r, *_) in flat:
            assert r < wl, (i, c, r, wl)


def test_min_platform_width():
    # no single-tile shapes: every surface spans at least 2 columns
    rng = random.Random(11)
    for i in range(30):
        for s in generate_level(rng, i)["terrain_shapes"]:
            assert s["col_end"] - s["col_start"] + 1 >= 2, (i, s)


def test_items_reward_exploration():
    # coins and chests appear and sit on a platform (so the player must reach them)
    rng = random.Random(12)
    saw_coin = saw_chest = False
    for i in range(20):
        spec = generate_level(rng, i)
        cells = _surface_cells(spec)
        for it in spec.get("items", []):
            assert it["type"] in ("coin", "chest"), it
            assert (it["col"], it["row"] + 1) in cells, (i, it)
            saw_coin |= it["type"] == "coin"
            saw_chest |= it["type"] == "chest"
    assert saw_coin and saw_chest


def test_surfaces_do_not_share_cells():
    # surface top edges never overlap — shapes read as separate ledges
    rng = random.Random(15)
    for i in range(30):
        spec = generate_level(rng, i)
        total, union = 0, set()
        for s in spec["terrain_shapes"]:
            cs = {(c, s["row"]) for c in range(s["col_start"], s["col_end"] + 1)}
            total += len(cs)
            union |= cs
        assert total == len(union), (i, total - len(union))


def test_output_arrays_are_canonically_sorted():
    # terrain_shapes / items / enemies come out in one consistent order
    # (left-to-right, top-to-bottom) so the autoregressive training target is
    # learnable, not an arbitrary permutation.
    rng = random.Random(17)
    for i in range(40):
        spec = generate_level(rng, i)
        terr = [(s["col_start"], s["row"]) for s in spec["terrain_shapes"]]
        items = [(it["col"], it["row"]) for it in spec["items"]]
        enemies = [(e["col"], e["row"]) for e in spec["enemies"]]
        assert terr == sorted(terr), (i, "terrain", terr)
        assert items == sorted(items), (i, "items", items)
        assert enemies == sorted(enemies), (i, "enemies", enemies)


def test_spec_with_items_converts():
    spec = generate_level(random.Random(13), 0)
    assert spec["items"], "expected items"
    tscn = build_tscn(spec)
    assert 'name="Items"' in tscn
    # items are live scenes (touch-pickup coins / openable chests), not sprites
    assert "res://scenes/coin.tscn" in tscn or "res://scenes/chest.tscn" in tscn


if __name__ == "__main__":
    for _name, _fn in sorted(globals().items()):
        if _name.startswith("test_") and callable(_fn):
            _fn(); print("ok", _name)
    print("ALL PASS")
