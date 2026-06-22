"""Checks for level_from_spec. Run: python3 tools/test_level_from_spec.py"""
import base64, re, pathlib
import level_from_spec as L

ROOT = pathlib.Path(__file__).resolve().parents[1]


def ground_truth_b64():
    txt = (ROOT / "scenes" / "terrain.tscn").read_text()
    return re.search(r'tile_map_data = PackedByteArray\("([^"]+)"\)', txt).group(1)


def test_roundtrip_bytes():
    """Decoding then re-encoding our real terrain must be byte-identical to Godot's."""
    b64 = ground_truth_b64()
    cells = L.decode_tile_map_data(b64)
    assert L.encode_tile_map_data(cells) == b64, "round-trip changed the bytes"


def test_decode_is_sane():
    """Field order is right: coords in range, source 0/1, atlas inside the sheets."""
    cells = L.decode_tile_map_data(ground_truth_b64())
    assert cells, "decoded zero cells"
    for x, y, src, ax, ay, alt in cells:
        assert 0 <= x < 200 and 0 <= y < 200, (x, y)
        assert src in (0, 1), src
        assert 0 <= ax < 13 and 0 <= ay < 6, (ax, ay)
        assert alt == 0, alt


def test_autotile_block():
    """A 3x3 solid block: center is Center Solid (1,1); corners are outer corners."""
    grid = ["###", "###", "###"]
    by_xy = {(x, y): (ax, ay) for x, y, s, ax, ay, a in L.autotile(grid)}
    assert by_xy[(1, 1)] == (1, 1), "center should be Center Solid"
    assert by_xy[(0, 0)] == (0, 0), "top-left should be Outer Corner Top-Left"
    assert by_xy[(2, 2)] == (2, 2), "bottom-right should be Outer Corner Bottom-Right"


def test_autotile_inner_corners():
    """Concave junctures (wall meets floor) get inner-corner tiles, not flat filler."""
    g = ["####", "####", "##..", "##.."]
    by = {(x, y): (ax, ay) for x, y, s, ax, ay, a in L.autotile(g)}
    assert by[(1, 1)] == (5, 1), "missing bottom-right corner"
    g2 = ["####", "####", "..##", "..##"]
    by2 = {(x, y): (ax, ay) for x, y, s, ax, ay, a in L.autotile(g2)}
    assert by2[(2, 1)] == (4, 1), "missing bottom-left corner"


def test_autotile_pillar_and_bar():
    grid = [".#.", ".#.", ".#."]  # vertical 1-wide pillar
    by_xy = {(x, y): (ax, ay) for x, y, s, ax, ay, a in L.autotile(grid)}
    assert by_xy[(1, 0)] == (3, 0), "pillar top"
    assert by_xy[(1, 1)] == (3, 1), "pillar middle"
    assert by_xy[(1, 2)] == (3, 2), "pillar bottom"


def test_bridge_cells_use_source1():
    """Bridges emit ExtraTiles (source 1): left end, mids, right end."""
    cells = L.bridge_cells({"bridges": [{"col": 5, "row": 3, "len": 3}]})
    assert [(x, y, s, ax, ay) for x, y, s, ax, ay, _ in cells] == [
        (5, 3, 1, 0, 4), (6, 3, 1, 2, 4), (7, 3, 1, 3, 4)]


def test_platform_cells_use_source1():
    """Floating platforms emit ExtraTiles (source 1): left, mids, right caps."""
    cells = L.platform_cells({"platforms": [{"col": 5, "row": 3, "len": 3}]})
    assert [(x, y, s, ax, ay) for x, y, s, ax, ay, _ in cells] == [
        (5, 3, 1, 2, 0), (6, 3, 1, 3, 0), (7, 3, 1, 4, 0)]


def test_bridge_posts_add_scaffold():
    """A bridge with `posts` drops decorative scaffold posts (4,4) under its middle."""
    cells = L.bridge_cells({"bridges": [{"col": 0, "row": 0, "len": 3, "posts": 2}]})
    assert [(x, y) for x, y, s, ax, ay, _ in cells if (ax, ay) == (4, 4)] == [(1, 1), (1, 2)]
    # without posts, no scaffold (keeps the basic bridge test valid)
    plain = L.bridge_cells({"bridges": [{"col": 0, "row": 0, "len": 3}]})
    assert not [c for c in plain if c[3:5] == (4, 4)]


def test_bg_cells_fill():
    """Background fill: top row = rocky top border, rows below = center wall."""
    cells = L.bg_cells({"bg_fill": [{"col": 0, "row": 0, "w": 2, "h": 2}]})
    assert sorted((x, y, ax, ay) for x, y, s, ax, ay, _ in cells) == [
        (0, 0, 2, 3), (0, 1, 2, 4), (1, 0, 2, 3), (1, 1, 2, 4)]


def test_no_duplicate_ext_resource_ids():
    """Godot rejects duplicate ext_resource ids; the tileset block must not re-add them."""
    tscn = L.build_level_tscn({"name": "t", "terrain": ["##", "##"]})
    ids = re.findall(r'\[ext_resource [^\]]*id="([^"]+)"\]', tscn)
    assert len(ids) == len(set(ids)), f"duplicate ext_resource ids: {ids}"


def test_build_tscn_roundtrips_terrain():
    """Emitted scene parses back to the same terrain cells we put in."""
    spec = {
        "name": "t",
        "terrain": ["###", "#.#", "###"],
        "player_start": [1, 1],
        "exit": [2, 0],
        "enemies": [{"type": "slime", "col": 1, "row": 0}],
        "props": [{"type": "tree", "col": 0, "row": 0}],
    }
    tscn = L.build_level_tscn(spec)
    assert 'type="Node2D"' in tscn and 'name="Terrain"' in tscn
    assert 'instance=ExtResource' in tscn  # player/enemy instanced
    b64 = re.search(r'PackedByteArray\("([^"]+)"\)', tscn).group(1)
    emitted = {(x, y) for x, y, *_ in L.decode_tile_map_data(b64)}
    assert emitted == {(0, 0), (1, 0), (2, 0), (0, 1), (2, 1), (0, 2), (1, 2), (2, 2)}


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in fns:
        fn()
        print("PASS", fn.__name__)
    print(f"\n{len(fns)} passed")
