import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sketch_server import extract_json, repair_spec


SPEC = {
    "name": "x", "biome": "GrassLand", "width_tiles": 34, "height_tiles": 19,
    "waterline_row": 17, "has_water": True,
    "player_spawn": {"col": 2, "row": 15},
    "terrain_shapes": [{"type": "ground", "row": 16, "col_start": 0, "col_end": 33}],
    "props": [], "items": [{"type": "coin", "col": 5, "row": 15}],
    "enemies": [{"col": 8, "row": 15}],
    "save_door": {"col": 3, "row": 15, "target_scene": ""},
    "exit_door": {"col": 30, "row": 15, "target_scene": ""},
}


def test_extract_json_plain():
    assert extract_json(json.dumps(SPEC))["biome"] == "GrassLand"


def test_extract_json_fenced_with_prose():
    text = "Here is the level:\n```json\n" + json.dumps(SPEC) + "\n```\nDone."
    assert extract_json(text)["width_tiles"] == 34


def test_extract_json_none_raises():
    try:
        extract_json("no json here")
        assert False, "should raise"
    except ValueError:
        pass


def test_repair_valid_spec_forces_identity():
    out = repair_spec(json.loads(json.dumps(SPEC)), "community_007", 34, 19)
    assert out["name"] == "community_007"
    assert out["biome"] == "GrassLand"
    assert (out["width_tiles"], out["height_tiles"]) == (34, 19)
    assert out["terrain_shapes"] == SPEC["terrain_shapes"]
    assert out["items"] == SPEC["items"]
    assert out["exit_door"]["target_scene"] == ""


def test_repair_fills_and_clamps():
    broken = {
        "terrain_shapes": [
            {"type": "ground", "row": 99, "col_start": 40, "col_end": -3},
            {"type": "lava", "row": 1, "col_start": 0, "col_end": 1},   # unknown type
            {"type": "platform", "row": 5},                              # missing cols
        ],
        "items": [{"type": "gem", "col": 1, "row": 1}, {"type": "coin", "col": 99, "row": 1}],
        "enemies": [{"col": 1}, {"col": 3, "row": 99}],
        "player_spawn": None,
    }
    out = repair_spec(broken, "community_000", 34, 19)
    # clamped into grid, cols reordered; bad entries dropped
    assert out["terrain_shapes"] == [
        {"type": "ground", "row": 18, "col_start": 0, "col_end": 33}]
    assert out["items"] == [{"type": "coin", "col": 33, "row": 1}]
    assert out["enemies"] == [{"col": 3, "row": 18}]
    # required keys defaulted so build_tscn can't KeyError
    for key in ("player_spawn", "save_door", "exit_door", "waterline_row",
                "has_water", "props"):
        assert key in out
    assert out["save_door"]["target_scene"] == ""
    assert 0 <= out["player_spawn"]["col"] < 34
