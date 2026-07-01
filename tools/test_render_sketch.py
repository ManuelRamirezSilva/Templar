import os, sys, json, random, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np
from gen_levels import generate_level
from render_sketch import (render_sketch, render_batch, Grid, Style, DEFAULT_SIZE,
                           PALETTE, _selfcheck)


def _spec(seed=0):
    return generate_level(random.Random(seed), 0)


def test_selfcheck():
    _selfcheck()


def test_canvas_size_and_aspect():
    img = render_sketch(_spec(), seed=1, size=(1024, 576))
    assert img.size == (1024, 576)
    img2 = render_sketch(_spec(), seed=1, size=(800, 450))
    assert img2.size == (800, 450)


def test_determinism_same_seed():
    s = _spec(3)
    assert render_sketch(s, seed=5).tobytes() == render_sketch(s, seed=5).tobytes()


def test_variants_differ():
    s = _spec(3)
    assert render_sketch(s, seed=5).tobytes() != render_sketch(s, seed=6).tobytes()


def test_grid_maps_inside_canvas():
    s = _spec(4)
    g = Grid(s["width_tiles"], s["height_tiles"], DEFAULT_SIZE)
    for (col, row) in [(0, 0), (s["width_tiles"], s["height_tiles"]),
                       (s["width_tiles"] // 2, s["height_tiles"] // 2)]:
        x, y = g.corner(col, row)
        assert -1 <= x <= DEFAULT_SIZE[0] + 1, (col, row, x)
        assert -1 <= y <= DEFAULT_SIZE[1] + 1, (col, row, y)


def test_sketch_is_not_blank():
    arr = np.asarray(render_sketch(_spec(2), seed=1))
    ink = (arr < 250).any(axis=2).mean()
    assert ink > 0.01, ink


def _has_ink_near(arr, grid, col, row, color=None, win=18):
    """True if non-white (optionally near a target colour) pixels exist in a
    window around the tile centre."""
    cx, cy = grid.center(col, row)
    cx, cy = int(cx), int(cy)
    h, w, _ = arr.shape
    y0, y1 = max(0, cy - win), min(h, cy + win)
    x0, x1 = max(0, cx - win), min(w, cx + win)
    patch = arr[y0:y1, x0:x1].astype(int)
    nonwhite = (patch < 250).any(axis=2)
    if color is None:
        return nonwhite.any()
    near = (np.abs(patch - np.array(color)).sum(axis=2) < 120)
    return (nonwhite & near).any()


def test_ink_appears_near_elements():
    # use the canonical (fixed, colour-exact) style so the colour checks are stable
    s = _spec(7)
    style = Style.canonical()
    img = render_sketch(s, seed=11, style=style)
    arr = np.asarray(img)
    g = Grid(s["width_tiles"], s["height_tiles"], DEFAULT_SIZE, style.margin)
    sp = s["player_spawn"]
    assert _has_ink_near(arr, g, sp["col"], sp["row"], PALETTE["spawn"]), "no spawn marker"
    ed = s["exit_door"]
    assert _has_ink_near(arr, g, ed["col"], ed["row"]), "no exit door"
    if s["enemies"]:
        e = s["enemies"][0]
        assert _has_ink_near(arr, g, e["col"], e["row"], PALETTE["enemy"]), "no enemy"


def test_styles_differ_across_seeds():
    # different seeds sample meaningfully different styles (not just line wobble)
    names = {Style.sample(random.Random(i)).name() for i in range(30)}
    assert len(names) >= 10, names
    # and a glyph axis actually varies (e.g. the enemy is not always "eyes")
    enemies = {Style.sample(random.Random(i)).enemy for i in range(40)}
    assert len(enemies) >= 3, enemies


def test_same_content_different_style_pairs():
    # the key property for style-invariance training: SAME level, DIFFERENT styles
    s = _spec(5)
    a = render_sketch(s, seed=100, style=Style.sample(random.Random(100)))
    b = render_sketch(s, seed=100, style=Style.sample(random.Random(777)))
    assert a.tobytes() != b.tobytes(), "two styles of one level should look different"
    assert Style.sample(random.Random(100)).name() != Style.sample(random.Random(777)).name()


def test_canonical_is_deterministic():
    assert Style.canonical() == Style.canonical()
    s = _spec(1)
    st = Style.canonical()
    assert render_sketch(s, seed=3, style=st).tobytes() == \
           render_sketch(s, seed=3, style=st).tobytes()


def test_force_mono_drops_colour():
    # a forced-mono style draws in near-grey ink (r≈g≈b), no saturated colour
    assert Style.sample(random.Random(4), force_mono=True).mono
    arr = np.asarray(render_sketch(_spec(6), seed=2, mono=True)).astype(int)
    dark = (arr < 200).any(axis=2)
    if dark.any():
        spread = (arr.max(axis=2) - arr.min(axis=2))[dark]
        assert np.median(spread) < 40, "mono sketch has colour"


def test_style_manifest_written(tmp_path=None):
    root = tempfile.mkdtemp()
    levels = os.path.join(root, "levels")
    os.makedirs(levels)
    rng = random.Random(2)
    for i in range(2):
        with open(os.path.join(levels, "level%03d.json" % i), "w") as f:
            json.dump(generate_level(rng, i), f)
    manifest = os.path.join(root, "styles.json")
    render_batch(levels, variants=2, seed=7, style_manifest=manifest)
    styles = json.load(open(manifest))
    assert len(styles) == 4                              # 2 levels x 2 variants
    assert all(k.endswith(".png") for k in styles)
    # the two variants of a level use different styles
    assert styles["level000_v0.png"] != styles["level000_v1.png"]


def test_batch_renders_in_place_without_duplicating_json():
    root = tempfile.mkdtemp()
    levels = os.path.join(root, "levels")
    os.makedirs(levels)
    rng = random.Random(1)
    for i in range(3):
        with open(os.path.join(levels, "level%03d.json" % i), "w") as f:
            json.dump(generate_level(rng, i), f)
    n = render_batch(levels, variants=2, seed=7)         # out defaults to src (in place)
    assert n == 6
    files = os.listdir(levels)
    pngs = sorted(f for f in files if f.endswith(".png"))
    jsons = [f for f in files if f.endswith(".json")]
    assert len(pngs) == 6                                # levelNNN_v0/_v1 .png
    assert len(jsons) == 3                               # specs only — no JSON copies
    # reproducible across runs (stable seeding) — render again to a side dir
    out2 = os.path.join(root, "out2")
    render_batch(levels, out2, variants=2, seed=7)
    sample = pngs[0]
    a = open(os.path.join(levels, sample), "rb").read()
    b = open(os.path.join(out2, sample), "rb").read()
    assert a == b, "batch render not reproducible"


if __name__ == "__main__":
    for _name, _fn in sorted(globals().items()):
        if _name.startswith("test_") and callable(_fn):
            _fn(); print("ok", _name)
    print("ALL PASS")
