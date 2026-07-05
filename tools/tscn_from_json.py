"""
Convert a level JSON spec into a Godot 4 .tscn file.

Usage:
    python3 tools/tscn_from_json.py scenes/level3.json

Output is written to scenes/<name>.tscn (name comes from the JSON).

JSON spec keys
--------------
name            str        scene file stem (output: scenes/<name>.tscn)
biome           str        must be "GrassLand" (only biome supported)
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
      Supported types: tree, chopped, trunk, bush, flower1, flower2, flower3,
      stone1, stone3, tall1, tall2, grassup
enemies         list of {col, row}
save_door       {col, row, target_scene}
exit_door       {col, row, target_scene}
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.decode_tilemap import encode_tilemap

# ── Atlas tile constants (source 0, 47Tiles) ─────────────────────────────────
_TL = (0, 0); _TE = (1, 0); _TR = (2, 0)
_LE = (0, 1); _CS = (1, 1); _RE = (2, 1)
_BL = (0, 2); _BE = (1, 2); _BR = (2, 2)
_BAR_L = (0, 3); _BAR_M = (1, 3); _BAR_R = (2, 3)

# ExtraTiles (source 1) — floating platform + wood bridge (deck only).
# Scaffolding/supports are decoration added downstream, kept out of the dataset
# so the bare deck can't confuse the VLM.
_FP_L = (2, 0); _FP_M = (3, 0); _FP_R = (4, 0)
_BR_L = (0, 4); _BR_M = (2, 4); _BR_R = (3, 4)   # wood bridge left / mid(no support) / right

# ── Prop asset paths ──────────────────────────────────────────────────────────
_PROP_PATHS = {
    "tree":    "res://assets/environment/GrassLand/Props/GrassLand_Tree.png",
    "chopped": "res://assets/environment/GrassLand/Props/GrassLand_ChoppedTree.png",
    "trunk":   "res://assets/environment/GrassLand/Props/GrassLand_LoneTrunk.png",
    "bush":    "res://assets/environment/GrassLand/Props/GrassLand_Bush.png",
    "flower1": "res://assets/environment/GrassLand/Props/GrassLand_Flower_1.png",
    "flower2": "res://assets/environment/GrassLand/Props/GrassLand_Flower_2.png",
    "flower3": "res://assets/environment/GrassLand/Props/GrassLand_Flower_3.png",
    "stone1":  "res://assets/environment/GrassLand/Props/GrassLand_Stone_1.png",
    "stone3":  "res://assets/environment/GrassLand/Props/GrassLand_Stone_3.png",
    "tall1":   "res://assets/environment/GrassLand/Props/GrassLand_TallGrass_1.png",
    "tall2":   "res://assets/environment/GrassLand/Props/GrassLand_TallGrass_2.png",
    "grassup": "res://assets/environment/GrassLand/Props/GrassLand_GrassUp.png",
}

# Props whose feet should rest on the floor rather than being tile-centred.
# Value is source-pixel height; position_y = (row+1)*48 - (height*3)//2
_TALL_PROPS = {"tree": 80}

# Collectible items (incentives) — rendered tile-centred above their platform.
_ITEM_PATHS = {
    "coin":  "res://assets/items/coin.png",
    "chest": "res://assets/items/chest.png",
}


def _blob_tile(c, r, solid):
    """Full 47-tile blob autotile pick from 8 neighbours (per
    docs/environment/tileset_47_structure.md), so masses tile with correct edges,
    outer corners AND inner (concave) corners — e.g. where a descending wall meets
    an adjacent floor (L junction)."""
    def s(dc, dr):
        return (c + dc, r + dr) in solid
    U, D, L, R = s(0, -1), s(0, 1), s(-1, 0), s(1, 0)
    UL, UR, DL, DR = s(-1, -1), s(1, -1), s(-1, 1), s(1, 1)
    n = U + D + L + R
    if n == 0:
        return (3, 3)                                  # isolated
    if n == 1:
        if D: return (3, 0)                            # pillar top
        if U: return (3, 2)                            # pillar bottom
        if R: return (0, 3)                            # bar left end
        return (2, 3)                                  # bar right end
    if n == 2:
        if U and D: return (3, 1)                      # pillar middle
        if L and R: return (1, 3)                      # bar middle
        if D and R: return (0, 0) if DR else (7, 3)    # TL outer corner
        if D and L: return (2, 0) if DL else (8, 3)    # TR
        if U and R: return (0, 2) if UR else (9, 3)    # BL
        return (2, 2) if UL else (10, 3)               # BR (U and L)
    if n == 3:
        if not U:                                      # top edge — lower corners
            if DL and DR: return (1, 0)
            if DR: return (4, 2)
            if DL: return (5, 2)
            return (11, 2)
        if not D:                                      # bottom edge — upper corners
            if UL and UR: return (1, 2)
            if UR: return (6, 2)
            if UL: return (7, 2)
            return (4, 3)
        if not L:                                      # left edge — right corners
            if UR and DR: return (0, 1)
            if DR: return (8, 1)
            if UR: return (11, 1)
            return (5, 3)
        if UL and DL: return (2, 1)                    # right edge — left corners
        if DL: return (9, 2)
        if UL: return (10, 2)
        return (6, 3)
    # n == 4: interior — pick by which diagonal corners are missing
    m = {name for name, present in
         (("TL", UL), ("TR", UR), ("BL", DL), ("BR", DR)) if not present}
    return {
        frozenset():                  (1, 1),
        frozenset({"TL"}):            (4, 0),
        frozenset({"TR"}):            (5, 0),
        frozenset({"BL"}):            (4, 1),
        frozenset({"BR"}):            (5, 1),
        frozenset({"TL", "TR"}):      (6, 0),
        frozenset({"TL", "BL"}):      (7, 0),
        frozenset({"TR", "BR"}):      (8, 0),
        frozenset({"BL", "BR"}):      (9, 0),
        frozenset({"TL", "BR"}):      (10, 0),
        frozenset({"TR", "BL"}):      (11, 0),
        frozenset({"TL", "TR", "BL"}): (6, 1),
        frozenset({"TL", "TR", "BR"}): (7, 1),
        frozenset({"TL", "BL", "BR"}): (8, 1),
        frozenset({"TR", "BL", "BR"}): (9, 1),
    }.get(frozenset(m), (10, 1))                       # all four missing


# Rows a `platform` surface fills downward (kept in sync with
# gen_levels.PLATFORM_THICKNESS).
PLATFORM_THICKNESS = 2


def _expand_shapes(shapes: list, floor_bottom: int) -> list:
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
            r = s["row"]
            for c in range(s["col_start"], s["col_end"] + 1):
                ax, ay = _BR_L if c == s["col_start"] else _BR_R if c == s["col_end"] else _BR_M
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


def _atlas1_block() -> str:
    phys = "PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)"
    declared = [
        (0, 4, True), (1, 4, True),
        (2, 0, True), (2, 4, True),
        (3, 0, True), (3, 4, True),
        (4, 0, True), (4, 4, False),
    ]
    lines = []
    for ax, ay, has_phys in declared:
        lines.append(f"{ax}:{ay}/0 = 0")
        if has_phys:
            lines.append(f"{ax}:{ay}/0/physics_layer_0/polygon_0/points = {phys}")
    return "\n".join(lines)


def _prop_position(prop: dict) -> tuple[float, float]:
    col, row, ptype = prop["col"], prop["row"], prop["type"]
    px = col * 48 + 24.0
    if ptype in _TALL_PROPS:
        py = float((row + 1) * 48 - (_TALL_PROPS[ptype] * 3) // 2)
    else:
        py = float(row * 48 + 24)
    return px, py


def _door_position(col: int, row: int) -> tuple[float, float]:
    # Entry door sprite is 16×32 source px → 48×96 world px; feet on floor
    return float(col * 48 + 24), float((row + 1) * 48 - (32 * 3) // 2)


def build_tscn(spec: dict) -> str:
    W          = spec["width_tiles"]
    water_row  = spec["waterline_row"]
    water_y    = water_row * 48
    floor_y    = water_y - 48  # row above waterline is typically floor, but use water_y

    terrain_cells = _expand_shapes(spec.get("terrain_shapes", []), water_row - 1)
    terrain_b64   = encode_tilemap(terrain_cells)

    # Collect unique prop types to emit ext_resources for each
    prop_types_needed = list(dict.fromkeys(p["type"] for p in spec.get("props", [])))
    missing = [pt for pt in prop_types_needed if pt not in _PROP_PATHS]
    if missing:
        raise ValueError(f"Unknown prop type(s): {missing}")

    # Build ext_resource block
    base_resources = [
        ('Texture2D',    'res://assets/environment/GrassLand/Terrain/Grassland_Terrain_47Tiles.png', 'terrain_tex'),
        ('Texture2D',    'res://assets/environment/GrassLand/Terrain/Grassland_Terrain_ExtraTiles.png', 'extra_tex'),
        ('PackedScene',  'res://scenes/background.tscn',  'bg'),
        ('PackedScene',  'res://scenes/player.tscn',      'player'),
        ('PackedScene',  'res://scenes/enemy.tscn',       'enemy'),
        ('PackedScene',  'res://scenes/door.tscn',        'door'),
        ('PackedScene',  'res://scenes/water.tscn',       'water'),
        ('Texture2D',    'res://assets/environment/GrassLand/Props/GrassLand_Entry_1.png', 'entry1'),
        ('Texture2D',    'res://assets/environment/GrassLand/Props/GrassLand_Entry_2.png', 'entry2'),
    ]
    prop_resources = [
        ('Texture2D', _PROP_PATHS[pt], f"t_{pt}") for pt in prop_types_needed
    ]
    item_types_needed = list(dict.fromkeys(it["type"] for it in spec.get("items", [])))
    missing_items = [it for it in item_types_needed if it not in _ITEM_PATHS]
    if missing_items:
        raise ValueError(f"Unknown item type(s): {missing_items}")
    item_resources = [
        ('Texture2D', _ITEM_PATHS[it], f"i_{it}") for it in item_types_needed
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
    cam_limit = water_y - 50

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
        px, py = _prop_position(p)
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
[node name="{nname}" type="Sprite2D" parent="Items"]
texture_filter = 1
scale = Vector2(2, 2)
position = Vector2({ix}, {iy})
texture = ExtResource("i_{it['type']}")""")

    # Enemy nodes
    enemy_nodes = []
    for i, e in enumerate(spec.get("enemies", [])):
        ex = float(e["col"] * 48 + 24)
        ey = float(e["row"] * 48 + 24)
        enemy_nodes.append(f"""
[node name="Enemy{i}" parent="." instance=ExtResource("enemy")]
position = Vector2({ex}, {ey})""")

    # Door nodes
    sd = spec["save_door"]
    ed = spec["exit_door"]
    sx, sy = _door_position(sd["col"], sd["row"])
    ex_, ey_ = _door_position(ed["col"], ed["row"])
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
{_atlas1_block()}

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
