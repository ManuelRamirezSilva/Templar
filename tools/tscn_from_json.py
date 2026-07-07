"""
Convert a level JSON spec into a Godot 4 .tscn file.

Usage:
    python3 tools/tscn_from_json.py scenes/level3.json

Output is written to scenes/<name>.tscn (name comes from the JSON).

JSON spec keys
--------------
name            str        scene file stem (output: scenes/<name>.tscn)
biome           str        one of BIOMES: GrassLand (default), Desert, SnowLand,
                           Dungeon. Picks terrain/prop/door art + background scene.
width_tiles     int        level width in tiles
height_tiles    int        level height in tiles
waterline_row   int        row where water starts (lethal bottom)
player_spawn    {col, row}

terrain_shapes  list of SURFACE shapes — each carries only a walkable top edge,
      and the converter reconstructs the filled volume below (a surface/heightmap
      target so the VLM predicts where terrain is, not its exact filled extent):
  ground            {row, col_start, col_end}
      Base ground run; filled from `row` down to the waterline (floor_bottom).
  platform          {row, col_start, col_end}
      Floating ledge; filled from `row` down PLATFORM_THICKNESS rows.
  Both are blob-autotiled (source 0) so touching masses integrate with correct
  edges/corners.

  Legacy filled/thin shapes are still accepted for hand-authored levels:
  solid_block {row_start,row_end,col_start,col_end} (filled rectangle),
  floor_bar / floating_platform / bridge {row, col_start, col_end} (one-row runs).

bg_walls        DEPRECATED / IGNORED.
      Previously filled a rectangle with the flat BG_Wall_Center tile, which —
      because the converter has no real bg autotiling — painted a uniform violet
      block that hid the parallax Background. The BgWalls layer is no longer
      emitted, so the parallax Background always shows through. This key is
      accepted (for backward compatibility) but has no effect.

props           list of {type, col, row}
      Supported types are per biome (keys of BIOMES[biome]["props"]), e.g.
      GrassLand: tree, chopped, trunk, bush, flower1..3, stone1, stone3,
      tall1, tall2, grassup. Shared aliases (tree, bush, stone1, ...) map to
      biome-appropriate art where it exists.
enemies         list of {col, row}
save_door       {col, row, target_scene}
exit_door       {col, row, target_scene}
"""

import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.decode_tilemap import encode_tilemap

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _png_height(res_path: str) -> int:
    """Pixel height of a res:// PNG, read straight from the IHDR header."""
    with open(os.path.join(ROOT, res_path[len("res://"):]), "rb") as f:
        return struct.unpack(">II", f.read(24)[16:])[1]

# ── Atlas tile constants (source 0, 47Tiles) ─────────────────────────────────
_BAR_L = (0, 3); _BAR_M = (1, 3); _BAR_R = (2, 3)

# ExtraTiles (source 1) — floating platform + wood bridge (deck only).
# Scaffolding/supports are decoration added downstream, kept out of the dataset
# so the bare deck can't confuse the VLM.
_FP_L = (2, 0); _FP_M = (3, 0); _FP_R = (4, 0)
_BR_L = (0, 4); _BR_M = (2, 4); _BR_R = (3, 4)   # wood bridge left / mid(no support) / right

# ── Biome configs ─────────────────────────────────────────────────────────────
# Every biome pack shares the canonical 12x4 47-tile blob sheet and the same
# floating-platform coords (2,0)-(4,0) on its ExtraTiles sheet, so the autotiler
# and platform tiles work unchanged. Only GrassLand's sheet has wood-bridge
# tiles (row 4); biomes without them render `bridge` shapes as platforms.
_ENV = "res://assets/environment"


def _props(biome, names):
    """{spec alias: prop file stem} -> {alias: res:// texture path}."""
    return {alias: f"{_ENV}/{biome}/Props/{biome}_{stem}.png"
            for alias, stem in names.items()}


BIOMES = {
    "GrassLand": {
        "tiles47":    f"{_ENV}/GrassLand/Terrain/Grassland_Terrain_47Tiles.png",
        "extra":      f"{_ENV}/GrassLand/Terrain/Grassland_Terrain_ExtraTiles.png",
        "background": "res://scenes/background.tscn",
        "save_door":  f"{_ENV}/GrassLand/Props/GrassLand_Entry_1.png",
        "exit_door":  f"{_ENV}/GrassLand/Props/GrassLand_Entry_2.png",
        "bridge_tiles": True,
        "enemy_kinds": ["slime"],
        "props": _props("GrassLand", {
            "tree": "Tree", "chopped": "ChoppedTree", "trunk": "LoneTrunk",
            "bush": "Bush", "flower1": "Flower_1", "flower2": "Flower_2",
            "flower3": "Flower_3", "stone1": "Stone_1", "stone3": "Stone_3",
            "tall1": "TallGrass_1", "tall2": "TallGrass_2", "grassup": "GrassUp"}),
    },
    "Desert": {
        "tiles47":    f"{_ENV}/Desert/Terrain/Desert_Terrain_47Tiles.png",
        "extra":      f"{_ENV}/Desert/Terrain/Desert_Terrain_ExtraTiles.png",
        "background": "res://scenes/background_desert.tscn",
        "save_door":  f"{_ENV}/Desert/Props/Desert_Entry_1.png",
        "exit_door":  f"{_ENV}/Desert/Props/Desert_Entry_2.png",
        "bridge_tiles": False,
        "enemy_kinds": ["orc", "skeleton", "skeleton_archer"],
        "props": _props("Desert", {
            "tree": "Tree", "cactus1": "Cactus_1", "cactus2": "Cactus_2",
            "cactus3": "Cactus_3", "bush": "DryBush_1", "bush2": "DryBush_2",
            "stone1": "Rock_1", "stone3": "Rock_2", "skull": "AnimalSkull",
            "bones": "AnimalBones", "sand": "Sand"}),
    },
    "SnowLand": {
        "tiles47":    f"{_ENV}/SnowLand/Terrain/SnowLand_Terrain_47Tiles.png",
        "extra":      f"{_ENV}/SnowLand/Terrain/SnowLand_Terrain_ExtraTiles.png",
        "background": "res://scenes/background_snowland.tscn",
        # only one door asset in the pack — save and exit share it
        "save_door":  f"{_ENV}/SnowLand/Props/SnowLand_Door.png",
        "exit_door":  f"{_ENV}/SnowLand/Props/SnowLand_Door.png",
        "bridge_tiles": False,
        "enemy_kinds": ["werewolf", "werebear", "skeleton"],
        "props": _props("SnowLand", {
            "tree": "Tree", "trunk": "Trunk", "bush": "Bush_1", "bush2": "Bush_2",
            "flower1": "Flower", "stone1": "Stone_1", "stone3": "Stone_2",
            "snowpile1": "SnowPile_1", "snowpile2": "SnowPile_2",
            "snowman": "Snowman_1", "icepick": "IcePick_1"}),
    },
    "Dungeon": {
        "tiles47":    f"{_ENV}/Dungeon/Terrain/Dungeon_Terrain_47Tiles.png",
        "extra":      f"{_ENV}/Dungeon/Terrain/Dungeon_Terrain_ExtraTiles.png",
        "background": "res://scenes/background_dungeon.tscn",
        "save_door":  f"{_ENV}/Dungeon/Props/Dungeon_Door1.png",
        "exit_door":  f"{_ENV}/Dungeon/Props/Dungeon_Door2.png",
        "bridge_tiles": False,
        "enemy_kinds": ["skeleton", "greatsword_skeleton", "armored_skeleton", "skeleton_archer"],
        "props": _props("Dungeon", {
            "coffin1": "Coffin1", "coffin2": "Coffin2", "jar1": "Jar1",
            "jar2": "Jar2", "skull": "Skull", "bone": "Bone",
            "ribcage": "RibCage", "debris1": "Debris1", "debris2": "Debris2",
            "web1": "SpiderWeb1", "web2": "SpiderWeb2", "sword": "OldSword1"}),
    },
    "Cave": {
        "tiles47":    f"{_ENV}/Cave/Terrain/Cave_Terrain_47Tiles.png",
        "extra":      f"{_ENV}/Cave/Terrain/Cave_Terrain_ExtraTiles.png",
        "background": "res://scenes/background_cave.tscn",
        # no door art in the pack — GrassLand's Entry art is generic dark
        # cave-opening rock, save = dark hole, exit = glowing opening
        "save_door":  f"{_ENV}/GrassLand/Props/GrassLand_Entry_1.png",
        "exit_door":  f"{_ENV}/GrassLand/Props/GrassLand_Entry_3.png",
        "bridge_tiles": True,  # lantern-deck bridge at the same coords as GrassLand
        "enemy_kinds": ["slime", "skeleton", "skeleton_archer"],
        "props": _props("Cave", {
            "stone1": "StoneMound_Small", "stone3": "StoneMound_Big",
            "mound_l": "StoneMound_Left", "mound_r": "StoneMound_Right",
            "jewel1": "JewelFloor_Small", "jewel2": "JewelFloor_Big",
            "stalactite1": "Stalactite_Left", "stalactite2": "Stalactite_Right",
            "stalactites": "Stalactites", "pickaxe": "BrokenPickaxe",
            "bones": "ExplorerBones", "bag": "LostBag_Red",
            "helmet": "LostHelmet_Red"}),
    },
    "Factory": {
        "tiles47":    f"{_ENV}/Factory/Terrain/Factory_Terrain_47Tiles.png",
        "extra":      f"{_ENV}/Factory/Terrain/Factory_Terrain_ExtraTiles.png",
        "background": "res://scenes/background_factory.tscn",
        # no door art in the pack — Dungeon's metal grate/gate art fits
        "save_door":  f"{_ENV}/Dungeon/Props/Dungeon_Grid1.png",
        "exit_door":  f"{_ENV}/Dungeon/Props/Dungeon_BigDoor.png",
        "bridge_tiles": False,
        "enemy_kinds": ["orc", "elite_orc", "armored_orc"],
        "props": _props("Factory", {
            # piece names encode their open ends, e.g. DownRight connects
            # down + right — a floor run is pipe_dr, pipe_h..., pipe_dl
            "pipe_h": "BigPipe_StraightHorizontal",
            "pipe_v": "BigPipe_StraightVertical",
            "pipe_ur": "BigPipe_UpRight", "pipe_ul": "BigPipe_UpLeft",
            "pipe_dr": "BigPipe_DownRight", "pipe_dl": "BigPipe_DownLeft",
            "valve": "BigPipe_ValveHorizontal",
            "tee_up": "BigPipe_3wayUp",
            "cap_down": "BigPipe_StopDown", "cap_left": "BigPipe_StopLeft",
            "cap_right": "BigPipe_StopRight",
            "spipe_h": "SmallPipe_StraightHorizontal",
            "spipe_v": "SmallPipe_StraightVertical",
            "handle": "Handle_Mid"}),
    },
    "Stronghold": {
        "tiles47":    f"{_ENV}/Stronghold/Terrain/Stronghold_Terrain_47Tiles.png",
        "extra":      f"{_ENV}/Stronghold/Terrain/Stronghold_Terrain_ExtraTiles.png",
        "background": "res://scenes/background_stronghold.tscn",
        "save_door":  f"{_ENV}/Stronghold/Props/Stronghold_Door.png",
        "exit_door":  f"{_ENV}/Stronghold/Props/Stronghold_BigDoor.png",
        "bridge_tiles": False,
        "enemy_kinds": ["elite_orc", "armored_orc", "orc_rider"],
        "props": _props("Stronghold", {
            "barrel": "Barrel", "chair": "Chair", "table_l": "Table_Left",
            "table": "Table_Mid", "table_r": "Table_Right",
            "shield1": "Shield1", "shield2": "Shield2", "sword": "Sword1",
            "armor": "Armor", "jar": "WaterJar", "cross": "Cross",
            "flag": "SignFlag", "rack": "SpearRack"}),
    },
}

# Collectible items (incentives) — live scenes: coins are touch pickups
# (coin.gd bumps Game.coins), chests open into ability picks (chest.gd).
_ITEM_SCENES = {
    "coin":  "res://scenes/coin.tscn",
    "chest": "res://scenes/chest.tscn",
}


# Canonical 47-blob mapping, decoded from the pack's own structure guide
# (assets/environment/47Tiles_Structure_Guide.png: white lining = exposed side,
# white dot = open diagonal). Shared by every biome sheet. Keyed by
# (solid sides, missing diagonals); a diagonal only counts when both its
# adjacent sides are solid.
def _bk(sides, miss=""):
    return (frozenset(sides.split()), frozenset(miss.split()))


_BLOB47 = {
    _bk(""): (3, 3),                                              # isolated
    _bk("S"): (3, 0), _bk("N"): (3, 2),                           # pillar caps
    _bk("E"): (0, 3), _bk("W"): (2, 3),                           # bar ends
    _bk("N S"): (3, 1), _bk("E W"): (1, 3),                       # pillar/bar mid
    # outer corners: diagonal present / missing
    _bk("S E"): (0, 0), _bk("S E", "SE"): (4, 0),                 # top-left
    _bk("S W"): (2, 0), _bk("S W", "SW"): (7, 0),                 # top-right
    _bk("N E"): (0, 2), _bk("N E", "NE"): (4, 3),                 # bottom-left
    _bk("N W"): (2, 2), _bk("N W", "NW"): (7, 3),                 # bottom-right
    # edges: full / one far diagonal missing / both missing
    _bk("W E S"): (1, 0), _bk("W E S", "SW"): (5, 0),             # top edge
    _bk("W E S", "SE"): (6, 0), _bk("W E S", "SW SE"): (9, 0),
    _bk("W E N"): (1, 2), _bk("W E N", "NW"): (5, 3),             # bottom edge
    _bk("W E N", "NE"): (6, 3), _bk("W E N", "NW NE"): (9, 2),
    _bk("N S E"): (0, 1), _bk("N S E", "NE"): (4, 1),             # left edge
    _bk("N S E", "SE"): (4, 2), _bk("N S E", "NE SE"): (8, 1),
    _bk("N S W"): (2, 1), _bk("N S W", "NW"): (7, 1),             # right edge
    _bk("N S W", "SW"): (7, 2), _bk("N S W", "NW SW"): (10, 1),
    # interior: by which diagonals are missing
    _bk("N E S W"): (1, 1),
    _bk("N E S W", "NW"): (5, 1), _bk("N E S W", "NE"): (6, 1),
    _bk("N E S W", "SW"): (5, 2), _bk("N E S W", "SE"): (6, 2),
    _bk("N E S W", "NW NE"): (11, 1), _bk("N E S W", "SW SE"): (11, 0),
    _bk("N E S W", "NE SE"): (8, 3), _bk("N E S W", "NW SW"): (9, 3),
    _bk("N E S W", "NW SE"): (11, 2), _bk("N E S W", "NE SW"): (10, 3),
    _bk("N E S W", "NE SW SE"): (8, 0), _bk("N E S W", "NW SW SE"): (10, 0),
    _bk("N E S W", "NW NE SE"): (8, 2), _bk("N E S W", "NW NE SW"): (10, 2),
    _bk("N E S W", "NW NE SW SE"): (9, 1),
}
assert len(_BLOB47) == 47

_DIAGS = {"NW": (-1, -1), "NE": (1, -1), "SW": (-1, 1), "SE": (1, 1)}


def blob47(n, e, s, w, nw, ne, sw, se):
    """47-blob tile pick from 8 neighbour solidity flags."""
    sides = frozenset(d for d, v in (("N", n), ("E", e), ("S", s), ("W", w)) if v)
    miss = frozenset(d for d, v in (("NW", nw), ("NE", ne), ("SW", sw), ("SE", se))
                     if d[0] in sides and d[1] in sides and not v)
    return _BLOB47[(sides, miss)]


def _blob_tile(c, r, solid):
    """Full 47-tile blob autotile pick from 8 neighbours, so masses tile with
    correct edges, outer corners AND inner (concave) corners — e.g. where a
    descending wall meets an adjacent floor (L junction)."""
    def at(dc, dr):
        return (c + dc, r + dr) in solid
    return blob47(at(0, -1), at(1, 0), at(0, 1), at(-1, 0),
                  at(-1, -1), at(1, -1), at(-1, 1), at(1, 1))


# Rows a `platform` surface fills downward (kept in sync with
# gen_levels.PLATFORM_THICKNESS).
PLATFORM_THICKNESS = 2


def _expand_shapes(shapes: list, floor_bottom: int, bridge_tiles: bool = True) -> list:
    """Expand SURFACE terrain shapes into a flat, de-duplicated, column-major list
    of (col, row, src, ax, ay). Each shape carries only its walkable top edge; the
    converter reconstructs the filled volume below:
        ground   {row, col_start, col_end}  -> filled row..floor_bottom (to water)
        platform {row, col_start, col_end}  -> filled row..row+PLATFORM_THICKNESS-1
    Legacy shapes are still accepted for hand-authored levels:
        solid_block {row_start,row_end,col_start,col_end} (filled rectangle),
        floor_bar / floating_platform / bridge {row, ...} (thin one-row runs).
    Solid cells are unioned and blob-autotiled by 4/8-neighbour occupancy so
    touching masses integrate into one mass; thin runs draw their own tiles over
    solids. Overlaps resolve last-shape-wins."""
    # 1. union of every solid (filled) cell, then blob-autotile each by neighbours
    solid = set()
    for s in shapes:
        t = s["type"]
        if t == "ground":
            for c in range(s["col_start"], s["col_end"] + 1):
                for r in range(s["row"], floor_bottom + 1):
                    solid.add((c, r))
        elif t == "platform":
            r1 = min(s["row"] + PLATFORM_THICKNESS - 1, floor_bottom)
            for c in range(s["col_start"], s["col_end"] + 1):
                for r in range(s["row"], r1 + 1):
                    solid.add((c, r))
        elif t == "solid_block":
            for r in range(s["row_start"], s["row_end"] + 1):
                for c in range(s["col_start"], s["col_end"] + 1):
                    solid.add((c, r))
    cells = {(c, r): (0, *_blob_tile(c, r, solid)) for (c, r) in solid}

    # 2. thin special-tile runs (drawn over solids on overlap)
    for s in shapes:
        t = s["type"]
        if t in ("ground", "platform", "solid_block"):
            continue
        elif t == "floor_bar":
            r = s["row"]
            for c in range(s["col_start"], s["col_end"] + 1):
                ax, ay = _BAR_L if c == s["col_start"] else _BAR_R if c == s["col_end"] else _BAR_M
                cells[(c, r)] = (0, ax, ay)
        elif t == "floating_platform":
            r = s["row"]
            for c in range(s["col_start"], s["col_end"] + 1):
                ax, ay = _FP_L if c == s["col_start"] else _FP_R if c == s["col_end"] else _FP_M
                cells[(c, r)] = (1, ax, ay)
        elif t == "bridge":
            # biomes without wood-bridge art render bridges as floating platforms
            bl, bm, br = (_BR_L, _BR_M, _BR_R) if bridge_tiles else (_FP_L, _FP_M, _FP_R)
            r = s["row"]
            for c in range(s["col_start"], s["col_end"] + 1):
                ax, ay = bl if c == s["col_start"] else br if c == s["col_end"] else bm
                cells[(c, r)] = (1, ax, ay)
        else:
            raise ValueError(f"Unknown terrain shape type: {t!r}")
    return [(c, r, src, ax, ay) for (c, r), (src, ax, ay) in sorted(cells.items())]


def _atlas0_block() -> str:
    phys = "PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)"
    lines = []
    for ax in range(12):
        for ay in range(4):
            lines.append(f"{ax}:{ay}/0 = 0")
            lines.append(f"{ax}:{ay}/0/physics_layer_0/polygon_0/points = {phys}")
    return "\n".join(lines)


def _atlas1_block(bridge_tiles: bool = True) -> str:
    phys = "PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)"
    declared = [(2, 0, True), (3, 0, True), (4, 0, True)]
    if bridge_tiles:  # wood-bridge row exists only on the GrassLand sheet
        declared += [(0, 4, True), (1, 4, True), (2, 4, True),
                     (3, 4, True), (4, 4, False)]
    lines = []
    for ax, ay, has_phys in declared:
        lines.append(f"{ax}:{ay}/0 = 0")
        if has_phys:
            lines.append(f"{ax}:{ay}/0/physics_layer_0/polygon_0/points = {phys}")
    return "\n".join(lines)


def _prop_position(prop: dict, prop_paths: dict) -> tuple[float, float]:
    # Feet rest on the tile's bottom edge; for 16px-tall art this equals
    # tile-centred, for taller art (trees, doors) it stops them sinking in.
    col, row = prop["col"], prop["row"]
    h = _png_height(prop_paths[prop["type"]])
    return col * 48 + 24.0, float((row + 1) * 48 - (h * 3) // 2)


def _door_position(col: int, row: int, tex: str) -> tuple[float, float]:
    return float(col * 48 + 24), float((row + 1) * 48 - (_png_height(tex) * 3) // 2)


def build_tscn(spec: dict) -> str:
    biome = spec.get("biome", "GrassLand")
    if biome not in BIOMES:
        raise ValueError(f"Unknown biome {biome!r}; supported: {list(BIOMES)}")
    cfg        = BIOMES[biome]
    prop_paths = cfg["props"]
    W          = spec["width_tiles"]
    water_row  = spec["waterline_row"]
    water_y    = water_row * 48
    floor_y    = water_y - 48  # row above waterline is typically floor, but use water_y

    terrain_cells = _expand_shapes(spec.get("terrain_shapes", []), water_row - 1,
                                   cfg["bridge_tiles"])
    terrain_b64   = encode_tilemap(terrain_cells)

    # Collect unique prop types to emit ext_resources for each
    prop_types_needed = list(dict.fromkeys(p["type"] for p in spec.get("props", [])))
    missing = [pt for pt in prop_types_needed if pt not in prop_paths]
    if missing:
        raise ValueError(f"Unknown prop type(s) for {biome}: {missing}")

    # Build ext_resource block
    base_resources = [
        ('Texture2D',    cfg["tiles47"],                  'terrain_tex'),
        ('Texture2D',    cfg["extra"],                    'extra_tex'),
        ('PackedScene',  cfg["background"],               'bg'),
        ('PackedScene',  'res://scenes/player.tscn',      'player'),
        ('PackedScene',  'res://scenes/enemy.tscn',       'enemy'),
        ('PackedScene',  'res://scenes/door.tscn',        'door'),
        ('PackedScene',  'res://scenes/water.tscn',       'water'),
        ('Texture2D',    cfg["save_door"],                'entry1'),
        ('Texture2D',    cfg["exit_door"],                'entry2'),
    ]
    prop_resources = [
        ('Texture2D', prop_paths[pt], f"t_{pt}") for pt in prop_types_needed
    ]
    item_types_needed = list(dict.fromkeys(it["type"] for it in spec.get("items", [])))
    missing_items = [it for it in item_types_needed if it not in _ITEM_SCENES]
    if missing_items:
        raise ValueError(f"Unknown item type(s): {missing_items}")
    item_resources = [
        ('PackedScene', _ITEM_SCENES[it], f"i_{it}") for it in item_types_needed
    ]
    all_resources = base_resources + prop_resources + item_resources
    n_ext = len(all_resources)
    n_sub = 3  # atlas0, atlas1, tileset
    load_steps = n_ext + n_sub

    ext_block = "\n".join(
        f'[ext_resource type="{rtype}" path="{path}" id="{rid}"]'
        for rtype, path, rid in all_resources
    )

    spawn  = spec["player_spawn"]
    spawn_x = float(spawn["col"] * 48 + 24)
    spawn_y = float(spawn["row"] * 48 + 24)
    # Camera floor: one full tile below the lowest walkable surface row, so the
    # base platform is on screen (the old water_y - 50 cropped it entirely).
    tops = [s.get("row", s.get("row_start"))
            for s in spec.get("terrain_shapes", [])]
    tops = [r for r in tops if r is not None]
    cam_limit = (max(tops) + 2) * 48 if tops else water_y

    wb_right  = W * 48 + 400
    wb_bottom = water_y + 2000
    water_w   = W * 48 + 800

    # Levels can opt out of the lethal water body (has_water=False) — e.g. combat
    # arenas with a solid floor. Default True for backward compatibility.
    water_block = ""
    if spec.get("has_water", True):
        water_block = f"""[node name="WaterBody" type="ColorRect" parent="."]
z_index = -4
offset_left = -400.0
offset_top = {float(water_y)}
offset_right = {float(wb_right)}
offset_bottom = {float(wb_bottom)}
color = Color(0.1, 0.34, 0.55, 0.65)

[node name="Water" parent="." instance=ExtResource("water")]
z_index = -3
position = Vector2(-400.0, {float(water_y - 24)})
width_px = {float(water_w)}
"""

    # Props nodes
    prop_nodes = []
    for i, p in enumerate(spec.get("props", [])):
        px, py = _prop_position(p, prop_paths)
        nname = f"{p['type'].capitalize()}{i}"
        prop_nodes.append(f"""
[node name="{nname}" type="Sprite2D" parent="Props"]
texture_filter = 1
scale = Vector2(3, 3)
position = Vector2({px}, {py})
texture = ExtResource("t_{p['type']}")""")

    # Item nodes (coins/chests) — tile-centred above their platform
    item_nodes = []
    for i, it in enumerate(spec.get("items", [])):
        ix = float(it["col"] * 48 + 24)
        iy = float(it["row"] * 48 + 24)
        nname = f"{it['type'].capitalize()}{i}"
        item_nodes.append(f"""
[node name="{nname}" parent="Items" instance=ExtResource("i_{it['type']}")]
position = Vector2({ix}, {iy})""")

    # Enemy nodes — kind comes from the spec if given, else a deterministic pick
    # from the biome's pool (position-hashed so a level always builds the same)
    enemy_nodes = []
    pool = cfg["enemy_kinds"]
    for i, e in enumerate(spec.get("enemies", [])):
        ex = float(e["col"] * 48 + 24)
        ey = float(e["row"] * 48 + 24)
        kind = e.get("type") or pool[(e["col"] * 7 + e["row"] * 13) % len(pool)]
        enemy_nodes.append(f"""
[node name="Enemy{i}" parent="." instance=ExtResource("enemy")]
position = Vector2({ex}, {ey})
kind = "{kind}\"""")

    # Door nodes
    sd = spec["save_door"]
    ed = spec["exit_door"]
    sx, sy = _door_position(sd["col"], sd["row"], cfg["save_door"])
    ex_, ey_ = _door_position(ed["col"], ed["row"], cfg["exit_door"])
    # Doors without an explicit target advance Game's playlist (door.gd
    # next_door) — this is what lets community levels chain newest -> older.
    ed_next = "" if ed["target_scene"] else "\nnext_door = true"
    door_nodes = f"""
[node name="SaveDoor" parent="." instance=ExtResource("door")]
position = Vector2({sx}, {sy})
door_texture = ExtResource("entry1")
target_scene = "{sd['target_scene']}"

[node name="ExitDoor" parent="." instance=ExtResource("door")]
position = Vector2({ex_}, {ey_})
door_texture = ExtResource("entry2")
target_scene = "{ed['target_scene']}"{ed_next}
"""

    return f"""[gd_scene load_steps={load_steps} format=3]

{ext_block}

[sub_resource type="TileSetAtlasSource" id="atlas0"]
texture = ExtResource("terrain_tex")
texture_region_size = Vector2i(16, 16)
{_atlas0_block()}

[sub_resource type="TileSetAtlasSource" id="atlas1"]
texture = ExtResource("extra_tex")
texture_region_size = Vector2i(16, 16)
{_atlas1_block(cfg["bridge_tiles"])}

[sub_resource type="TileSet" id="tileset"]
tile_size = Vector2i(16, 16)
physics_layer_0/collision_layer = 1
sources/0 = SubResource("atlas0")
sources/1 = SubResource("atlas1")

[node name="Level" type="Node2D"]

[node name="Background" parent="." instance=ExtResource("bg")]

{water_block}
[node name="Terrain" type="TileMapLayer" parent="."]
texture_filter = 1
scale = Vector2(3, 3)
tile_map_data = PackedByteArray("{terrain_b64}")
tile_set = SubResource("tileset")

[node name="Props" type="Node2D" parent="."]
z_index = -1
{"".join(prop_nodes)}

[node name="Items" type="Node2D" parent="."]
{"".join(item_nodes)}

[node name="Player" parent="." instance=ExtResource("player")]
position = Vector2({spawn_x}, {spawn_y})
z_index = 5

[node name="Camera2D" parent="Player"]
limit_bottom = {cam_limit}
{"".join(enemy_nodes)}
{door_nodes}"""


def main():
    if len(sys.argv) != 2:
        print(f"Usage: python3 {sys.argv[0]} <path/to/level.json>", file=sys.stderr)
        sys.exit(1)

    json_path = sys.argv[1]
    with open(json_path) as f:
        spec = json.load(f)

    tscn_content = build_tscn(spec)

    out_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scenes")
    out_path = os.path.join(out_dir, f"{spec['name']}.tscn")
    with open(out_path, "w") as f:
        f.write(tscn_content)

    print(f"Wrote {out_path}")
    print(f"  {len(spec.get('terrain_shapes', []))} terrain shapes")
    print(f"  {len(spec.get('props', []))} props")
    print(f"  {len(spec.get('enemies', []))} enemies")


if __name__ == "__main__":
    main()
