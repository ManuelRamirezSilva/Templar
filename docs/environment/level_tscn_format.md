# Level `.tscn` Format — Agent Reference

This document explains how to read and write Godot 4 `.tscn` files for this project.
Read it in full before generating a level.

---

## 1. How a `.tscn` file is structured

A `.tscn` (text scene) file has four sections, in order:

### Header
```
[gd_scene load_steps=N format=3]
```
`N` **must equal the exact count** of `[ext_resource]` + `[sub_resource]` lines that follow.
Count them and set N accordingly. Off by one causes a Godot load warning.

### External resources
```
[ext_resource type="Texture2D" path="res://assets/..." id="my_id"]
[ext_resource type="PackedScene" path="res://scenes/player.tscn" id="player"]
```
References to files on disk. `id` is a string label you assign freely.
Reference it later with `ExtResource("my_id")`.
Types used in this project: `Texture2D`, `PackedScene`.

### Sub-resources (inline resource definitions)
```
[sub_resource type="TileSetAtlasSource" id="atlas0"]
texture = ExtResource("terrain_tex")
texture_region_size = Vector2i(16, 16)
1:1/0 = 0
1:1/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
```
Defined directly inside the file. The `X:Y/0 = 0` line **declares that a tile exists** at
atlas column X, row Y. The `physics_layer_0` line adds a full-tile collision box.
Only tiles you explicitly declare here get collision.

### Node tree
```
[node name="Level" type="Node2D"]           ← root node — no parent field

[node name="Terrain" type="TileMapLayer" parent="."]
texture_filter = 1
scale = Vector2(3, 3)
tile_map_data = PackedByteArray("...")
tile_set = SubResource("tileset")

[node name="Player" parent="." instance=ExtResource("player")]
position = Vector2(264, 1032)
```
Each `[node]` declares one scene-tree node. `parent="."` = child of root.
`parent="Props"` = child of the node named Props.
Instanced scenes use `instance=` instead of `type=`, and any property you set
after the declaration **overrides the exported default** from that sub-scene
(e.g. `door_texture`, `target_scene`).

---

## 2. Coordinate system

| Unit | Size |
|------|------|
| Source tile | 16 × 16 px |
| Scale applied to TileMapLayer | 3× |
| **1 tile in world space** | **48 × 48 px** |

`tile (col, row)` → world position `(col × 48, row × 48)` (top-left of tile).
For props centred in a tile: `(col × 48 + 24, row × 48 + 24)`.
For tall props whose feet rest on the surface (doors, trees): `y = (row+1) × 48 − (sprite_height_px × 3) / 2`.

All `position`, `offset_left`, `offset_right`, `offset_top`, `offset_bottom`, and
`limit_bottom` values in the file are in these world-space pixels.

---

## 3. Required node hierarchy for a level

```
Level                (Node2D, root)
├── Background       (instance: res://scenes/background.tscn)
├── WaterBody        (ColorRect)      ← the lethal water fill behind the waterline
├── Water            (instance: res://scenes/water.tscn)   ← animated waterline
├── BgWalls          (TileMapLayer)   ← background wall tiles, z_index = -2
├── Terrain          (TileMapLayer)   ← foreground collidable tiles
├── Props            (Node2D, z_index = -1)
│   ├── <Sprite2D per prop>
│   └── ...
├── Player           (instance: res://scenes/player.tscn)
│   └── Camera2D     (set limit_bottom here)
├── Enemy0 … EnemyN  (instance: res://scenes/enemy.tscn)
├── SaveDoor         (instance: res://scenes/door.tscn)
└── ExitDoor         (instance: res://scenes/door.tscn)
```

### WaterBody sizing
```
[node name="WaterBody" type="ColorRect" parent="."]
z_index = -4
offset_left  = -400.0                      ← extend a little left of level start
offset_top   = <waterline_y>               ← y where water surface sits
offset_right = <level_width_tiles * 48 + 400>
offset_bottom = <offset_top + 2000>        ← extend far down below screen
color = Color(0.1, 0.34, 0.55, 0.65)
```

### Water (animated waterline)
```
[node name="Water" parent="." instance=ExtResource("water")]
z_index = -3
position = Vector2(-400, <waterline_y - 24>)
width_px = <level_width_tiles * 48 + 800.0>
```
`width_px` is an exported property; set it to cover the full level width plus margins.

### Camera2D limit_bottom
The `Camera2D` is a child of Player. Set its `limit_bottom` to stop the camera
just above the waterline so the player doesn't see below it:
```
[node name="Camera2D" parent="Player"]
limit_bottom = <waterline_y - 50>
```
A typical value for a level ~25 tiles tall (waterline at row 25 = y 1200) is `1200`.

---

## 4. TileSet sub-resources

Each level needs these sub-resources **in this order** before the `[node]` blocks.

### Terrain tileset (Tileset 1 + 2)

```gdscript
[sub_resource type="TileSetAtlasSource" id="atlas0"]
texture = ExtResource("terrain_tex")      # Grassland_Terrain_47Tiles.png
texture_region_size = Vector2i(16, 16)
# Declare every atlas tile that needs collision: X:Y/0 = 0 + physics points
0:0/0 = 0
0:0/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
# ... one block per collidable tile (see example_room.tscn for full list)

[sub_resource type="TileSetAtlasSource" id="atlas1"]
texture = ExtResource("extra_tex")        # Grassland_Terrain_ExtraTiles.png
texture_region_size = Vector2i(16, 16)
# Declare only the extra tiles your level actually uses (slopes, platforms, etc.)
0:4/0 = 0
0:4/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
# ...

[sub_resource type="TileSet" id="tileset"]
tile_size = Vector2i(16, 16)
physics_layer_0/collision_layer = 1
sources/0 = SubResource("atlas0")
sources/1 = SubResource("atlas1")
```

### Background wall tileset (Tileset 3 — separate TileSet, not combined with terrain)

```gdscript
[sub_resource type="TileSetAtlasSource" id="bgatlas"]
texture = ExtResource("bgtex")            # GrassLand_BgAutotile.png
texture_region_size = Vector2i(16, 16)
2:3/0 = 0      # BG_Border_Top tile (no physics — background only)
2:4/0 = 0      # BG_Wall_Center tile

[sub_resource type="TileSet" id="bgtileset"]
tile_size = Vector2i(16, 16)
# No physics_layer here — bg walls have no collision
sources/0 = SubResource("bgatlas")
```

The `BgWalls` TileMapLayer references `bgtileset`; the `Terrain` layer references `tileset`.
They are **separate TileSet resources**. Do not combine them.

---

## 5. The tile_map_data field — confirmed binary encoding

```
tile_map_data = PackedByteArray("AAAAAAkAAAAA...")
```

This is a base64-encoded binary blob. The format has been reverse-engineered and is
fully writable. Use `tools/decode_tilemap.py` to encode or decode it.

### Record layout

```
12 bytes per tile cell, all fields int16 little-endian:

  bytes  0-1   int16 LE   alternative_tile_id   always 0 (no flip / rotate)
  bytes  2-3   int16 LE   cell_x                tile column (0 = leftmost)
  bytes  4-5   int16 LE   cell_y                tile row    (0 = topmost)
  bytes  6-7   int16 LE   source_id             0 = Grassland_47Tiles  1 = ExtraTiles
  bytes  8-9   int16 LE   atlas_x               column in the tileset texture (0–11 for src 0)
  bytes 10-11  int16 LE   atlas_y               row    in the tileset texture (0–3  for src 0)

Terminator: 2 bytes  0x00 0x00  (always appended after the last cell record)
```

### Sort order

Tiles are stored **column-major, ascending**: sorted first by `cell_x`, then by `cell_y`
within each column. An encoder that doesn't sort will produce a blob Godot rejects.

### Python encoder (tools/decode_tilemap.py)

```python
from tools.decode_tilemap import encode_tilemap

cells = [
    # (cell_x, cell_y, source_id, atlas_x, atlas_y)
    (0,  22, 0, 0, 0),   # Outer Corner Top-Left at col 0, row 22
    (1,  22, 0, 1, 0),   # Outer Edge Top
    (2,  22, 0, 1, 0),
    # ...
]
b64 = encode_tilemap(cells)
# Paste the result into:  tile_map_data = PackedByteArray("<b64>")
```

### Verification: inspect_tilemap.gd

`tools/inspect_tilemap.gd` is an EditorScript that decodes the live `tile_map_data`
from the open scene and cross-references each record with the TileMapLayer API,
printing a ✓/✗ match symbol per cell. Run it inside Godot to validate a generated blob.

---

## 6. Door instances

`door.tscn` exposes two exported properties. Override them after the `[node]` line:

```
[node name="SaveDoor" parent="." instance=ExtResource("door")]
position = Vector2(<col * 48>, <(row+1) * 48 - 48>)   ← feet on floor
door_texture = ExtResource("entry1")      # entry1 = save, entry2 = exit, entry3 = reward
target_scene = ""                         # empty = decorative (save point)

[node name="ExitDoor" parent="." instance=ExtResource("door")]
position = Vector2(<col * 48>, <(row+1) * 48 - 48>)
door_texture = ExtResource("entry2")
target_scene = "res://scenes/level2.tscn"
```

---

## 7. JSON level spec schema (recommended agent output format)

```json
{
  "name": "level3",
  "biome": "GrassLand",
  "width_tiles": 44,
  "height_tiles": 25,
  "waterline_row": 24,
  "player_spawn": { "col": 2, "row": 21 },
  "terrain_shapes": [
    { "type": "ground",   "row": 22, "col_start": 0,  "col_end": 6 },
    { "type": "ground",   "row": 21, "col_start": 9,  "col_end": 16 },
    { "type": "platform", "row": 15, "col_start": 12, "col_end": 16 }
  ],
  "items": [
    { "type": "coin",  "col": 13, "row": 14 },
    { "type": "chest", "col": 30, "row": 6 }
  ],
  "props": [],
  "enemies": [
    { "col": 10, "row": 20 },
    { "col": 20, "row": 14 }
  ],
  "save_door":  { "col": 1,  "row": 21, "target_scene": "" },
  "exit_door":  { "col": 43, "row": 8,  "target_scene": "res://scenes/level4.tscn" }
}
```

Terrain is a **surface / heightmap target**: each `terrain_shapes` entry carries
only its walkable top edge — `ground` (filled down to the waterline by the
converter) or `platform` (a fixed-thickness ledge) — never a filled `row_end`.
Levels are **16:9** (width derived from height). `props` is supported but the
generator emits `[]` (decoration is added downstream). See the dataset note below
for the converter's legacy filled/thin vocabulary.

> **Dataset generation note (2026-06-30):** the procedural generator
> (`tools/gen_levels.py`) now emits terrain as a **surface / heightmap target** in
> a `terrain_shapes` list — every shape carries only its walkable **top edge**, so
> the VLM predicts *where* surfaces are (which it reads well) and the converter
> reconstructs the filled volume below deterministically:
>
> ```json
> "terrain_shapes": [
>   { "type": "ground",   "row": 15, "col_start": 0,  "col_end": 4 },
>   { "type": "platform", "row": 11, "col_start": 6,  "col_end": 9 }
> ]
> ```
>
> `ground` runs fill from `row` down to the waterline (`waterline_row - 1`) — used
> for floors, tall pillars and cliffs; `platform` ledges fill a fixed
> `PLATFORM_THICKNESS` (2-row) slab. No shape contains a `row_end` — the bottom is
> never a prediction target. A boolean **`has_water`** toggles the lethal water
> body: when `false` the bottom is solid ground and `waterline_row` is set to
> `height_tiles` (off-map). Generated levels are **16:9** (width derived from
> height) and are drawn from several **archetypes** (classic islands, few long
> platforms, combat arena, vertical climb, pillars, staircase, plateaus, sparse
> open) so the dataset spans many structures. The generator emits **no props**
> (`"props": []` — decoration is added downstream) and an **`items`** list of
> collectibles — `{"type":"coin"|"chest","col","row"}` — on the highest surfaces
> to reward exploration.
>
> The converter still accepts the legacy filled/thin vocabulary
> (`solid_block {row_start,row_end,...}`, `floor_bar`, `floating_platform`,
> `bridge`) and `props` for hand-authored / downstream levels; only the generator
> and the VLM target switched to the surface schema.

---

## 8. Minimal `.tscn` skeleton

Copy this and fill in the blanks. Count ext_resource + sub_resource lines and set `load_steps`.

```
[gd_scene load_steps=<COUNT> format=3]

[ext_resource type="Texture2D" path="res://assets/environment/GrassLand/Terrain/Grassland_Terrain_47Tiles.png" id="terrain_tex"]
[ext_resource type="Texture2D" path="res://assets/environment/GrassLand/Terrain/Grassland_Terrain_ExtraTiles.png" id="extra_tex"]
[ext_resource type="Texture2D" path="res://assets/environment/GrassLand/Terrain/GrassLand_BgAutotile.png" id="bgtex"]
[ext_resource type="PackedScene" path="res://scenes/background.tscn" id="bg"]
[ext_resource type="PackedScene" path="res://scenes/player.tscn" id="player"]
[ext_resource type="PackedScene" path="res://scenes/enemy.tscn" id="enemy"]
[ext_resource type="PackedScene" path="res://scenes/door.tscn" id="door"]
[ext_resource type="PackedScene" path="res://scenes/water.tscn" id="water"]
[ext_resource type="Texture2D" path="res://assets/environment/GrassLand/Props/GrassLand_Entry_1.png" id="entry1"]
[ext_resource type="Texture2D" path="res://assets/environment/GrassLand/Props/GrassLand_Entry_2.png" id="entry2"]
[ext_resource type="Texture2D" path="res://assets/environment/GrassLand/Props/GrassLand_Entry_3.png" id="entry3"]
[ext_resource type="Texture2D" path="res://assets/environment/GrassLand/Props/GrassLand_Tree.png" id="t_tree"]
[ext_resource type="Texture2D" path="res://assets/environment/GrassLand/Props/GrassLand_Bush.png" id="t_bush"]
[ext_resource type="Texture2D" path="res://assets/environment/GrassLand/Props/GrassLand_Flower_1.png" id="t_flower1"]
[ext_resource type="Texture2D" path="res://assets/environment/GrassLand/Props/GrassLand_Flower_2.png" id="t_flower2"]
[ext_resource type="Texture2D" path="res://assets/environment/GrassLand/Props/GrassLand_Flower_3.png" id="t_flower3"]
[ext_resource type="Texture2D" path="res://assets/environment/GrassLand/Props/GrassLand_TallGrass_1.png" id="t_tall1"]
[ext_resource type="Texture2D" path="res://assets/environment/GrassLand/Props/GrassLand_TallGrass_2.png" id="t_tall2"]
[ext_resource type="Texture2D" path="res://assets/environment/GrassLand/Props/GrassLand_Stone_1.png" id="t_stone1"]
[ext_resource type="Texture2D" path="res://assets/environment/GrassLand/Props/GrassLand_Stone_3.png" id="t_stone3"]
[ext_resource type="Texture2D" path="res://assets/environment/GrassLand/Props/GrassLand_GrassUp.png" id="t_grassup"]
[ext_resource type="Texture2D" path="res://assets/environment/GrassLand/Props/GrassLand_LoneTrunk.png" id="t_trunk"]
[ext_resource type="Texture2D" path="res://assets/environment/GrassLand/Props/GrassLand_ChoppedTree.png" id="t_chopped"]

[sub_resource type="TileSetAtlasSource" id="atlas0"]
texture = ExtResource("terrain_tex")
texture_region_size = Vector2i(16, 16)
0:0/0 = 0
0:0/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
0:1/0 = 0
0:1/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
0:2/0 = 0
0:2/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
0:3/0 = 0
0:3/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
1:0/0 = 0
1:0/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
1:1/0 = 0
1:1/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
1:2/0 = 0
1:2/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
1:3/0 = 0
1:3/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
2:0/0 = 0
2:0/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
2:1/0 = 0
2:1/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
2:2/0 = 0
2:2/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
2:3/0 = 0
2:3/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
3:0/0 = 0
3:0/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
3:1/0 = 0
3:1/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
3:2/0 = 0
3:2/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
3:3/0 = 0
3:3/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
4:0/0 = 0
4:0/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
4:1/0 = 0
4:1/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
4:2/0 = 0
4:2/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
4:3/0 = 0
4:3/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
5:0/0 = 0
5:0/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
5:1/0 = 0
5:1/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
5:2/0 = 0
5:2/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
5:3/0 = 0
5:3/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
6:0/0 = 0
6:0/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
6:1/0 = 0
6:1/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
6:2/0 = 0
6:2/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
6:3/0 = 0
6:3/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
7:0/0 = 0
7:0/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
7:1/0 = 0
7:1/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
7:2/0 = 0
7:2/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
7:3/0 = 0
7:3/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
8:0/0 = 0
8:0/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
8:1/0 = 0
8:1/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
8:2/0 = 0
8:2/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
8:3/0 = 0
8:3/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
9:0/0 = 0
9:0/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
9:1/0 = 0
9:1/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
9:2/0 = 0
9:2/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
9:3/0 = 0
9:3/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
10:0/0 = 0
10:0/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
10:1/0 = 0
10:1/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
10:2/0 = 0
10:2/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
10:3/0 = 0
10:3/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
11:0/0 = 0
11:0/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
11:1/0 = 0
11:1/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
11:2/0 = 0
11:2/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
11:3/0 = 0
11:3/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)

[sub_resource type="TileSetAtlasSource" id="atlas1"]
texture = ExtResource("extra_tex")
texture_region_size = Vector2i(16, 16)
0:4/0 = 0
0:4/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
1:4/0 = 0
1:4/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
2:0/0 = 0
2:0/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
2:4/0 = 0
2:4/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
3:0/0 = 0
3:0/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
3:4/0 = 0
3:4/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
4:0/0 = 0
4:0/0/physics_layer_0/polygon_0/points = PackedVector2Array(-8, -8, 8, -8, 8, 8, -8, 8)
4:4/0 = 0

[sub_resource type="TileSet" id="tileset"]
tile_size = Vector2i(16, 16)
physics_layer_0/collision_layer = 1
sources/0 = SubResource("atlas0")
sources/1 = SubResource("atlas1")

[sub_resource type="TileSetAtlasSource" id="bgatlas"]
texture = ExtResource("bgtex")
texture_region_size = Vector2i(16, 16)
2:3/0 = 0
2:4/0 = 0

[sub_resource type="TileSet" id="bgtileset"]
tile_size = Vector2i(16, 16)
sources/0 = SubResource("bgatlas")

[node name="Level" type="Node2D"]

[node name="Background" parent="." instance=ExtResource("bg")]

[node name="WaterBody" type="ColorRect" parent="."]
z_index = -4
offset_left = -400.0
offset_top = <waterline_row * 48>
offset_right = <(width_tiles * 48) + 400.0>
offset_bottom = <(waterline_row * 48) + 2000.0>
color = Color(0.1, 0.34, 0.55, 0.65)

[node name="Water" parent="." instance=ExtResource("water")]
z_index = -3
position = Vector2(-400, <(waterline_row * 48) - 24.0>)
width_px = <(width_tiles * 48) + 800.0>

[node name="BgWalls" type="TileMapLayer" parent="."]
z_index = -2
texture_filter = 1
scale = Vector2(3, 3)
tile_map_data = PackedByteArray("<generated>")
tile_set = SubResource("bgtileset")

[node name="Terrain" type="TileMapLayer" parent="."]
texture_filter = 1
scale = Vector2(3, 3)
tile_map_data = PackedByteArray("<generated>")
tile_set = SubResource("tileset")

[node name="Props" type="Node2D" parent="."]
z_index = -1

[node name="Prop0" type="Sprite2D" parent="Props"]
texture_filter = 1
scale = Vector2(3, 3)
position = Vector2(<col * 48 + 24>, <row * 48 + 24>)
texture = ExtResource("t_tree")

[node name="Player" parent="." instance=ExtResource("player")]
position = Vector2(<spawn_col * 48 + 24>, <spawn_row * 48 + 24>)
[node name="Camera2D" parent="Player"]
limit_bottom = <waterline_row * 48 - 50>

[node name="Enemy0" parent="." instance=ExtResource("enemy")]
position = Vector2(<col * 48 + 24>, <row * 48 + 24>)

[node name="SaveDoor" parent="." instance=ExtResource("door")]
position = Vector2(<col * 48 + 24>, <(row + 1) * 48 - 48>)
door_texture = ExtResource("entry1")
target_scene = ""

[node name="ExitDoor" parent="." instance=ExtResource("door")]
position = Vector2(<col * 48 + 24>, <(row + 1) * 48 - 48>)
door_texture = ExtResource("entry2")
target_scene = "res://scenes/levelN.tscn"
```

---

## 9. Checklist before handing off a generated level

- [ ] `load_steps` equals the count of `[ext_resource]` + `[sub_resource]` lines
- [ ] `BgWalls` uses `bgtileset` (not `tileset`)
- [ ] `Terrain` uses `tileset` (not `bgtileset`)
- [ ] Every collidable atlas tile has both the `X:Y/0 = 0` line **and** the `physics_layer_0` line
- [ ] `tile_map_data` on both TileMapLayers is populated (via converter script, not by hand)
- [ ] `Water.width_px` matches the level width
- [ ] `WaterBody` and `Water` Y positions match `waterline_row * 48`
- [ ] `Camera2D.limit_bottom` is set on the Player's child Camera2D
- [ ] Each door has `door_texture` and `target_scene` set
- [ ] No terrain tile is declared in `atlas1` unless it is explicitly listed in `tilemap_terrain_schema_GrassLand.md`
- [ ] Props are positioned with `z_index = -1` (set on the parent `Props` node, not per-sprite)
- [ ] Tall props (tree, doors) use feet-on-floor Y formula, not centred Y
