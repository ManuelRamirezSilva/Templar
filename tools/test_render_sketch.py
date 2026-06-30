import os, sys, json, random, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np
from gen_levels import generate_level
from render_sketch import (render_sketch, render_batch, Grid, DEFAULT_SIZE,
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
    s = _spec(7)
    img = render_sketch(s, seed=11)
    arr = np.asarray(img)
    g = Grid(s["width_tiles"], s["height_tiles"], DEFAULT_SIZE)
    sp = s["player_spawn"]
    assert _has_ink_near(arr, g, sp["col"], sp["row"], PALETTE["spawn"]), "no spawn S"
    ed = s["exit_door"]
    assert _has_ink_near(arr, g, ed["col"], ed["row"]), "no exit door"
    if s["enemies"]:
        e = s["enemies"][0]
        assert _has_ink_near(arr, g, e["col"], e["row"], PALETTE["enemy"]), "no enemy"


def test_batch_writes_pairs_and_is_reproducible():
    root = tempfile.mkdtemp()
    levels = os.path.join(root, "levels")
    os.makedirs(levels)
    rng = random.Random(1)
    for i in range(3):
        with open(os.path.join(levels, "level%03d.json" % i), "w") as f:
            json.dump(generate_level(rng, i), f)
    out1 = os.path.join(root, "out1")
    out2 = os.path.join(root, "out2")
    n1 = render_batch(levels, out1, variants=2, seed=7)
    n2 = render_batch(levels, out2, variants=2, seed=7)
    assert n1 == n2 == 6
    # each png has a co-located json label
    pngs = [f for f in os.listdir(out1) if f.endswith(".png")]
    assert len(pngs) == 6
    for p in pngs:
        assert os.path.exists(os.path.join(out1, p.replace(".png", ".json")))
    # reproducible across runs (stable seeding)
    sample = sorted(pngs)[0]
    a = open(os.path.join(out1, sample), "rb").read()
    b = open(os.path.join(out2, sample), "rb").read()
    assert a == b, "batch render not reproducible"


if __name__ == "__main__":
    for _name, _fn in sorted(globals().items()):
        if _name.startswith("test_") and callable(_fn):
            _fn(); print("ok", _name)
    print("ALL PASS")
