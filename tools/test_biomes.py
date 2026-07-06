"""Every biome config must reference only assets that exist on disk, and
build_tscn must produce a valid scene for each biome."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tscn_from_json import BIOMES, build_tscn

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SPEC = {
    "name": "x", "width_tiles": 34, "height_tiles": 19,
    "waterline_row": 17, "has_water": True,
    "player_spawn": {"col": 2, "row": 15},
    "terrain_shapes": [
        {"type": "ground", "row": 16, "col_start": 0, "col_end": 33},
        {"type": "platform", "row": 12, "col_start": 8, "col_end": 12},
        {"type": "bridge", "row": 10, "col_start": 15, "col_end": 19},
    ],
    "props": [], "items": [], "enemies": [],
    "save_door": {"col": 3, "row": 15, "target_scene": ""},
    "exit_door": {"col": 30, "row": 15, "target_scene": ""},
}


def _exists(res_path):
    return os.path.exists(os.path.join(ROOT, res_path[len("res://"):]))


def test_biome_assets_exist():
    for name, cfg in BIOMES.items():
        for key in ("tiles47", "extra", "background", "save_door", "exit_door"):
            assert _exists(cfg[key]), (name, key, cfg[key])
        for alias, path in cfg["props"].items():
            assert _exists(path), (name, alias, path)


def test_background_scene_textures_exist():
    for cfg in BIOMES.values():
        scene = os.path.join(ROOT, cfg["background"][len("res://"):])
        for res in re.findall(r'path="(res://[^"]+)"', open(scene).read()):
            assert _exists(res), res


def test_build_tscn_every_biome():
    for name, cfg in BIOMES.items():
        spec = json.loads(json.dumps(SPEC))
        spec["biome"] = name
        # three biome-native props, dropped onto the ground row
        spec["props"] = [{"type": t, "col": 20 + i, "row": 15}
                         for i, t in enumerate(list(cfg["props"])[:3])]
        tscn = build_tscn(spec)
        assert tscn.startswith("[gd_scene")
        assert cfg["tiles47"] in tscn and cfg["extra"] in tscn
        assert cfg["background"] in tscn
        assert cfg["save_door"] in tscn and cfg["exit_door"] in tscn
        # bridge row (x,4) tiles are declared only where the sheet has them
        assert ("0:4/0 = 0" in tscn) == cfg["bridge_tiles"], name


def test_enemy_pools_exist_in_roster():
    """Every biome's enemy pool must name kinds defined in Roster.ENEMIES,
    and build_tscn must stamp a kind on each enemy instance."""
    roster = open(os.path.join(ROOT, "scripts", "roster.gd")).read()
    for name, cfg in BIOMES.items():
        assert cfg["enemy_kinds"], name
        for kind in cfg["enemy_kinds"]:
            assert '"%s":' % kind in roster, (name, kind)
    spec = json.loads(json.dumps(SPEC))
    spec["biome"] = "Dungeon"
    spec["enemies"] = [{"col": 5, "row": 15}, {"col": 20, "row": 15}]
    tscn = build_tscn(spec)
    assert tscn.count('kind = "') == 2
    # explicit spec type always wins over the biome pool
    spec["enemies"] = [{"col": 5, "row": 15, "type": "werebear"}]
    assert 'kind = "werebear"' in build_tscn(spec)


def test_blob47_total_and_spot_checks():
    """The blob table covers all 256 neighbour combos, and key tiles match the
    pack's structure guide (which is what the art actually draws)."""
    from itertools import product
    from tscn_from_json import blob47
    seen = set()
    for bits in product((0, 1), repeat=8):
        xy = blob47(*bits)
        assert 0 <= xy[0] < 12 and 0 <= xy[1] < 4
        seen.add(xy)
    assert len(seen) == 47
    #                n  e  s  w  nw ne sw se
    assert blob47(1, 1, 1, 1, 0, 1, 1, 1) == (5, 1)   # interior missing NW
    assert blob47(1, 1, 1, 1, 1, 0, 1, 1) == (6, 1)   # interior missing NE
    assert blob47(1, 1, 1, 1, 1, 1, 0, 1) == (5, 2)   # interior missing SW
    assert blob47(1, 1, 1, 1, 1, 1, 1, 0) == (6, 2)   # interior missing SE
    assert blob47(1, 1, 1, 1, 0, 0, 0, 0) == (9, 1)   # interior missing all
    assert blob47(0, 1, 1, 1, 0, 0, 1, 1) == (1, 0)   # top edge full


def test_unknown_biome_raises():
    spec = json.loads(json.dumps(SPEC))
    spec["biome"] = "Lava"
    try:
        build_tscn(spec)
        assert False, "should raise"
    except ValueError as e:
        assert "Lava" in str(e)


def test_default_biome_is_grassland():
    tscn = build_tscn(json.loads(json.dumps(SPEC)))  # no "biome" key
    assert "Grassland_Terrain_47Tiles.png" in tscn
