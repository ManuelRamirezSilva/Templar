import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_story import CAMPAIGN, FLOOR_PROPS, build_campaign, exit_reachable
from tscn_from_json import BIOMES, build_tscn


def test_campaign_one_level_per_biome_in_order():
    specs = build_campaign(seed=7)
    assert [s["biome"] for s in specs] == [b for b, _ in CAMPAIGN]
    names = [s["name"] for s in specs]
    assert names == sorted(names)  # file order == play order


def test_campaign_levels_are_beatable():
    for spec in build_campaign(seed=7):
        assert exit_reachable(spec), spec["name"]
        assert spec["exit_door"]["target_scene"] == ""  # next_door chaining


def test_campaign_difficulty_ramps():
    specs = build_campaign(seed=7)
    heights = [s["height_tiles"] for s in specs]
    assert heights == sorted(heights) and heights[0] < heights[-1]
    assert len(specs[-1]["enemies"]) > len(specs[0]["enemies"])


def test_campaign_has_biome_props():
    # every floor-prop alias must exist in its biome's prop set
    for biome, aliases in FLOOR_PROPS.items():
        for a in aliases:
            assert a in BIOMES[biome]["props"], (biome, a)
    for spec in build_campaign(seed=7):
        assert spec["props"], spec["name"]
        cols = {p["col"] for p in spec["props"]}
        assert spec["exit_door"]["col"] not in cols  # props keep clear of doors


def test_factory_pipes_connect():
    """Factory props form contiguous horizontal runs: an end piece on each
    side, straights/valve/tee in the middle, risers capped above a tee."""
    spec = next(s for s in build_campaign(seed=7) if s["biome"] == "Factory")
    rows = {}
    for p in spec["props"]:
        rows.setdefault(p["row"], []).append(p)
    for r, ps in rows.items():
        ps.sort(key=lambda p: p["col"])
        runs, run = [], [ps[0]]
        for p in ps[1:]:
            if p["col"] == run[-1]["col"] + 1:
                run.append(p)
            else:
                runs.append(run)
                run = [p]
        runs.append(run)
        for run in runs:
            if len(run) == 1:
                assert run[0]["type"] == "cap_down"  # riser stub above a tee
                below = [q for q in spec["props"]
                         if q["col"] == run[0]["col"] and q["row"] == r + 1]
                assert below and below[0]["type"] == "tee_up"
            else:
                assert run[0]["type"] in ("pipe_dr", "cap_right"), run[0]
                assert run[-1]["type"] in ("pipe_dl", "cap_left"), run[-1]
                for p in run[1:-1]:
                    assert p["type"] in ("pipe_h", "valve", "tee_up"), p


def test_campaign_builds_tscn():
    for spec in build_campaign(seed=7):
        tscn = build_tscn(spec)
        assert tscn.startswith("[gd_scene")
        assert spec["biome"] in tscn  # biome art referenced
