import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen_levels import max_jump_distance_tiles, is_gap_jumpable, MAX_GAP_TILES
import random
from gen_levels import generate_level
from tscn_from_json import build_tscn   # the existing converter is the validation oracle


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


def test_all_floor_gaps_are_jumpable():
    rng = random.Random(0)
    for i in range(50):
        spec = generate_level(rng, i)
        bars = sorted(
            (s for s in spec["terrain_shapes"] if s["type"] == "floor_bar"),
            key=lambda s: s["col_start"],
        )
        for a, b in zip(bars, bars[1:]):
            gap = b["col_start"] - a["col_end"] - 1
            assert is_gap_jumpable(gap), (i, gap)


def test_first_and_last_floor_reach_edges():
    spec = generate_level(random.Random(3), 0)
    bars = sorted(
        (s for s in spec["terrain_shapes"] if s["type"] == "floor_bar"),
        key=lambda s: s["col_start"],
    )
    assert bars[0]["col_start"] == 0
    assert bars[-1]["col_end"] == spec["width_tiles"] - 1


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


if __name__ == "__main__":
    for _name, _fn in sorted(globals().items()):
        if _name.startswith("test_") and callable(_fn):
            _fn(); print("ok", _name)
    print("ALL PASS")
