#!/usr/bin/env python3
"""Build a Godot level .tscn from a simple JSON spec.

The spec keeps the AI's job easy: it draws terrain as an ASCII grid ('#'=solid,
anything else=empty) and lists entities by tile coordinate. This script does the
two things an LLM can't do reliably:

  1. 47-blob autotiling   (neighbour analysis -> correct edge/corner/filler tile)
  2. PackedByteArray encoding of TileMapLayer.tile_map_data (byte-exact to Godot)

Usage:
    python3 tools/level_from_spec.py room.json [out.tscn]
    python3 tools/level_from_spec.py --selftest

Spec format (JSON):
    {
      "name": "room_01",
      "terrain": ["..###..", "..#.#..", "..###.."],   # ASCII grid, rows top->bottom
      "player_start": [col, row],
      "exit":         [col, row],
      "save_door":    [col, row],          # optional
      "enemies": [{"type":"slime","col":c,"row":r}],
      "props":   [{"type":"tree","col":c,"row":r}]
    }
"""
import base64, json, re, struct, sys, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]

# 1 terrain tile = 16px art * 3x layer scale = 48px world.
TILE_PX = 48
HEADER = b"\x00\x00"          # TileMapLayer.tile_map_data format header
CELL = struct.Struct("<hhHHHH")  # x, y, source_id, atlas_x, atlas_y, alternative

# --- Full 47-tile "blob" autotiling, atlas coords from tileset_47_structure.md ---
# A corner only "connects" when both its edges AND its diagonal are solid; otherwise
# the cell shows an inner-corner notch there. That's what makes wall-floor junctures
# render correctly instead of as flat centre filler.

# Fully-surrounded cell: tile by which inner corners are MISSING.
_INNER = {
    frozenset(): (1, 1),
    frozenset({"NW"}): (4, 0), frozenset({"NE"}): (5, 0),
    frozenset({"SW"}): (4, 1), frozenset({"SE"}): (5, 1),
    frozenset({"NW", "NE"}): (6, 0), frozenset({"NW", "SW"}): (7, 0),
    frozenset({"NE", "SE"}): (8, 0), frozenset({"SW", "SE"}): (9, 0),
    frozenset({"NW", "SE"}): (10, 0), frozenset({"NE", "SW"}): (11, 0),
    frozenset({"NW", "NE", "SW"}): (6, 1), frozenset({"NW", "NE", "SE"}): (7, 1),
    frozenset({"NW", "SW", "SE"}): (8, 1), frozenset({"NE", "SW", "SE"}): (9, 1),
    frozenset({"NW", "NE", "SW", "SE"}): (10, 1),
}


def _blob47(n, e, s, w, nw, ne, sw, se):
    # a corner "connects" only with both its edges and its diagonal
    cnw, cne = n and w and nw, n and e and ne
    csw, cse = s and w and sw, s and e and se
    opens = 4 - (n + e + s + w)
    if opens == 4:
        return (3, 3)                                       # isolated
    if opens == 3:                                          # one solid side -> stub
        return (3, 0) if s else (3, 2) if n else (0, 3) if e else (2, 3)
    if opens == 2:
        if n and s:
            return (3, 1)                                   # vertical pillar middle
        if e and w:
            return (1, 3)                                   # horizontal bar middle
        if s and e:
            return (0, 0) if cse else (7, 3)                # top-left outer corner
        if s and w:
            return (2, 0) if csw else (8, 3)                # top-right outer corner
        if n and e:
            return (0, 2) if cne else (9, 3)                # bottom-left outer corner
        return (2, 2) if cnw else (10, 3)                   # n,w -> bottom-right corner
    if opens == 1:
        if not n:                                           # top edge: far corners SW,SE
            return ((1, 0) if csw and cse else (5, 2) if csw else (4, 2) if cse else (11, 2))
        if not s:                                           # bottom edge: far corners NW,NE
            return ((1, 2) if cnw and cne else (7, 2) if cnw else (6, 2) if cne else (4, 3))
        if not e:                                           # right edge: far corners NW,SW
            return ((2, 1) if cnw and csw else (10, 2) if cnw else (9, 2) if csw else (6, 3))
        return ((0, 1) if cne and cse else (11, 1) if cne else (8, 2) if cse else (5, 3))  # left edge
    miss = {c for c, ok in (("NW", cnw), ("NE", cne), ("SW", csw), ("SE", cse)) if not ok}
    return _INNER[frozenset(miss)]

# Prop type -> texture resource. Lifted from scenes/level.tscn.
PROPS = "Tree ChoppedTree LoneTrunk Bush Flower_1 Flower_2 Flower_3 Stone_1 " \
        "Stone_3 TallGrass_1 TallGrass_2 GrassUp Entry_1 Entry_2 Entry_3".split()
PROP_TEX = {p.lower().replace("_", ""):
            f"res://assets/environment/GrassLand/Props/GrassLand_{p}.png" for p in PROPS}
PROP_TEX.update({  # friendly aliases used in specs
    "tree": PROP_TEX["tree"], "chopped": PROP_TEX["choppedtree"],
    "trunk": PROP_TEX["lonetrunk"], "bush": PROP_TEX["bush"],
    "flower1": PROP_TEX["flower1"], "flower2": PROP_TEX["flower2"],
    "flower3": PROP_TEX["flower3"], "stone1": PROP_TEX["stone1"],
    "stone3": PROP_TEX["stone3"], "tall1": PROP_TEX["tallgrass1"],
    "tall2": PROP_TEX["tallgrass2"], "grassup": PROP_TEX["grassup"],
    "save_door": PROP_TEX["entry1"], "exit": PROP_TEX["entry2"],
    "reward": PROP_TEX["entry3"],
})

# Tileset sub-resources, verbatim from scenes/terrain.tscn (ids atlas0/atlas1/tileset).
# Slice from the first [sub_resource] to the [node]; the two ext_resource lines the
# tileset needs are re-declared separately as TERRAIN_EXT to keep ids unique.
_TS = (ROOT / "scenes" / "terrain.tscn").read_text()
TILESET_BLOCK = _TS[_TS.index("[sub_resource"):_TS.index("[node name=")]
# the two terrain PNG ext_resources the tileset needs (ids "1" and "2")
TERRAIN_EXT = '[ext_resource type="Texture2D" path="res://assets/environment/GrassLand/' \
    'Terrain/Grassland_Terrain_47Tiles.png" id="1"]\n' \
    '[ext_resource type="Texture2D" path="res://assets/environment/GrassLand/' \
    'Terrain/Grassland_Terrain_ExtraTiles.png" id="2"]\n'


def encode_tile_map_data(cells):
    out = bytearray(HEADER)
    for c in cells:
        out += CELL.pack(*c)
    return base64.b64encode(bytes(out)).decode()


def decode_tile_map_data(b64):
    raw = base64.b64decode(b64)
    body = raw[len(HEADER):]
    return [CELL.unpack_from(body, i) for i in range(0, len(body), CELL.size)]


def autotile(terrain):
    """ASCII grid -> list of (x, y, source_id, atlas_x, atlas_y, alternative)."""
    solid = {(x, y) for y, row in enumerate(terrain) for x, ch in enumerate(row) if ch == "#"}
    cells = []
    for (x, y) in sorted(solid):
        def at(dx, dy):
            return (x + dx, y + dy) in solid
        ax, ay = _blob47(at(0, -1), at(1, 0), at(0, 1), at(-1, 0),
                         at(-1, -1), at(1, -1), at(-1, 1), at(1, 1))
        cells.append((x, y, 0, ax, ay, 0))
    return cells


def _png_height(res_path):
    """Pixel height of a res:// PNG, read straight from the IHDR header."""
    raw = (ROOT / res_path.replace("res://", "")).read_bytes()
    return struct.unpack(">II", raw[16:24])[1]


# ExtraTiles (source 1) features. Atlas coords from the GrassLand tilemap schema.
BRIDGE_ATLAS = {"left": (0, 4), "mid": (2, 4), "right": (3, 4)}
PLATFORM_ATLAS = {"left": (2, 0), "mid": (3, 0), "right": (4, 0)}  # wooden floating platforms
SCAFFOLD = (4, 4)                                                  # decorative post (no collision)


def _strip(runs, atlas, src=1):
    """Horizontal runs of (col, row, length) -> left/mid/right caps from `atlas`."""
    cells = []
    for c, r, n in runs:
        for i in range(n):
            part = "mid" if n == 1 else "left" if i == 0 else "right" if i == n - 1 else "mid"
            cells.append((c + i, r, src) + atlas[part] + (0,))
    return cells


def bridge_cells(spec):
    """Wooden bridges; `posts: N` also drops decorative scaffold posts below the middle."""
    cells = _strip([(b["col"], b["row"], b["len"]) for b in spec.get("bridges", [])], BRIDGE_ATLAS)
    for b in spec.get("bridges", []):
        for dy in range(1, b.get("posts", 0) + 1):
            cells.append((b["col"] + b["len"] // 2, b["row"] + dy, 1) + SCAFFOLD + (0,))
    return cells


def platform_cells(spec):
    """spec['platforms'] = [{col,row,len}] -> wooden floating platforms (source 1)."""
    return _strip([(p["col"], p["row"], p["len"]) for p in spec.get("platforms", [])], PLATFORM_ATLAS)


# Background-wall layer: a separate tileset (no collision) painted behind the terrain.
BG_TEX = "res://assets/environment/GrassLand/Terrain/GrassLand_BgAutotile.png"
BG_CENTER, BG_TOP = (2, 4), (2, 3)
BG_TILESET = (
    '[sub_resource type="TileSetAtlasSource" id="bgatlas"]\n'
    'texture = ExtResource("bgtex")\n'
    'texture_region_size = Vector2i(16, 16)\n'
    '2:3/0 = 0\n2:4/0 = 0\n\n'
    '[sub_resource type="TileSet" id="bgtileset"]\n'
    'tile_size = Vector2i(16, 16)\n'
    'sources/0 = SubResource("bgatlas")\n'
)


def bg_cells(spec):
    """spec['bg_fill'] = [{col,row,w,h}] -> dark cave-wall fill (top row = rocky border)."""
    cells = []
    for f in spec.get("bg_fill", []):
        for dy in range(f["h"]):
            ax, ay = BG_TOP if dy == 0 else BG_CENTER
            for dx in range(f["w"]):
                cells.append((f["col"] + dx, f["row"] + dy, 0, ax, ay, 0))
    return cells


def _sprite(name, tex_id, col, row):
    x, y = col * TILE_PX + TILE_PX // 2, row * TILE_PX + TILE_PX // 2
    return (f'\n[node name="{name}" type="Sprite2D" parent="Props"]\n'
            f"texture_filter = 1\nscale = Vector2(3, 3)\n"
            f"position = Vector2({x}, {y})\ntexture = ExtResource(\"{tex_id}\")\n")


def build_level_tscn(spec):
    terrain = spec["terrain"]
    W = max(len(r) for r in terrain) * TILE_PX
    H = len(terrain) * TILE_PX
    cells = autotile(terrain) + bridge_cells(spec) + platform_cells(spec)
    data = encode_tile_map_data(cells)
    bg = bg_cells(spec)

    # collect ext_resources: scenes + every texture actually used
    ext = [('bg', "PackedScene", "res://scenes/background.tscn"),
           ('player', "PackedScene", "res://scenes/player.tscn"),
           ('enemy', "PackedScene", "res://scenes/enemy.tscn"),
           ('door', "PackedScene", "res://scenes/door.tscn"),
           ('water', "PackedScene", "res://scenes/water.tscn")]
    if bg:
        ext.append(('bgtex', "Texture2D", BG_TEX))
    tex_ids = {}  # path -> id

    def tex(path):
        if path not in tex_ids:
            tid = f"t{len(tex_ids)}"
            tex_ids[path] = tid
            ext.append((tid, "Texture2D", path))
        return tex_ids[path]

    props_nodes = ""
    if spec.get("reward"):
        c, r = spec["reward"]
        props_nodes += _sprite("Reward", tex(PROP_TEX["reward"]), c, r)

    # save + exit are portal doors (interact = S / Down). target_scene empty = decorative.
    door_nodes = ""
    for key, name, tkey in (("save_door", "SaveDoor", "save_target"),
                            ("exit", "ExitDoor", "exit_target")):
        if spec.get(key):
            c, r = spec[key]
            # rest the door's feet on the floor surface (cell below), not the cell centre,
            # otherwise a tall door sprite sinks half-buried into the ground
            x = c * TILE_PX + TILE_PX // 2
            y = (r + 1) * TILE_PX - (_png_height(PROP_TEX[key]) * 3) // 2
            door_nodes += (
                f'\n[node name="{name}" parent="." instance=ExtResource("door")]\n'
                f"position = Vector2({x}, {y})\n"
                f'door_texture = ExtResource("{tex(PROP_TEX[key])}")\n'
                f'target_scene = "{spec.get(tkey, "")}"\n')

    for i, p in enumerate(spec.get("props", [])):
        path = PROP_TEX.get(p["type"])
        if not path:
            continue
        props_nodes += _sprite(f"Prop{i}", tex(path), p["col"], p["row"])

    enemies = ""
    for i, e in enumerate(spec.get("enemies", [])):
        x = e["col"] * TILE_PX + TILE_PX // 2
        y = e["row"] * TILE_PX + TILE_PX // 2
        enemies += (f'\n[node name="Enemy{i}" parent="." instance=ExtResource("enemy")]\n'
                    f"position = Vector2({x}, {y})\n")

    px, py = spec.get("player_start", [1, 1])
    px = px * TILE_PX + TILE_PX // 2
    py = py * TILE_PX + TILE_PX // 2

    ext_lines = TERRAIN_EXT + "".join(
        f'[ext_resource type="{t}" path="{p}" id="{i}"]\n' for i, t, p in ext)
    n_sub = TILESET_BLOCK.count("[sub_resource")
    load_steps = len(ext) + 2 + n_sub + (2 if bg else 0) + 1  # +2 terrain PNGs

    bg_sub = ("\n" + BG_TILESET) if bg else ""
    bg_node = (
        f'[node name="BgWalls" type="TileMapLayer" parent="."]\nz_index = -2\n'
        f"texture_filter = 1\nscale = Vector2(3, 3)\n"
        f'tile_map_data = PackedByteArray("{encode_tile_map_data(bg)}")\n'
        f'tile_set = SubResource("bgtileset")\n\n') if bg else ""

    return (
        f"[gd_scene load_steps={load_steps} format=3]\n\n"
        f"{ext_lines}\n{TILESET_BLOCK.rstrip()}\n{bg_sub}\n"
        f'[node name="Level" type="Node2D"]\n\n'
        f'[node name="Background" parent="." instance=ExtResource("bg")]\n\n'
        f'[node name="WaterBody" type="ColorRect" parent="."]\nz_index = -4\n'
        f"offset_left = -400.0\noffset_top = {float(H + 24)}\n"
        f"offset_right = {float(W + 400)}\noffset_bottom = {float(H + 1700)}\n"
        f"color = Color(0.1, 0.34, 0.55, 0.65)\n\n"
        f'[node name="Water" parent="." instance=ExtResource("water")]\nz_index = -3\n'
        f"position = Vector2(-400, {float(H)})\nwidth_px = {float(W + 800)}\n\n"
        f"{bg_node}"
        f'[node name="Terrain" type="TileMapLayer" parent="."]\n'
        f"texture_filter = 1\nscale = Vector2(3, 3)\n"
        f'tile_map_data = PackedByteArray("{data}")\ntile_set = SubResource("tileset")\n\n'
        f'[node name="Props" type="Node2D" parent="."]\nz_index = -1\n{props_nodes}\n'
        f'[node name="Player" parent="." instance=ExtResource("player")]\n'
        f"position = Vector2({px}, {py})\n"
        # clamp the view so the screen bottom stops at the water line, not the void below
        f'[node name="Camera2D" parent="Player"]\nlimit_bottom = {int(H) + TILE_PX}\n'
        f"{enemies}{door_nodes}"
    )


def _selftest():
    import subprocess
    r = subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name(
        "test_level_from_spec.py"))], cwd=str(pathlib.Path(__file__).parent))
    sys.exit(r.returncode)


def main(argv):
    if not argv or argv[0] == "--selftest":
        return _selftest()
    spec = json.loads(pathlib.Path(argv[0]).read_text())
    out = pathlib.Path(argv[1]) if len(argv) > 1 else ROOT / "scenes" / f"{spec.get('name','level')}.tscn"
    out.write_text(build_level_tscn(spec))
    print(f"wrote {out}  ({len(spec['terrain'][0])}x{len(spec['terrain'])} tiles)")


if __name__ == "__main__":
    main(sys.argv[1:])
