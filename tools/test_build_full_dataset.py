import os, sys, json, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from build_full_dataset import build


def test_build_produces_pairs_and_manifest():
    out = tempfile.mkdtemp()
    m = build(n=4, variants=2, seed=42, out=out)
    assert m["counts"]["levels"] == 4
    assert m["counts"]["sketches"] == 8
    assert m["counts"]["pairs"] == 8
    # every sketch png has a co-located json label
    sk = os.path.join(out, "sketches")
    pngs = [f for f in os.listdir(sk) if f.endswith(".png")]
    assert len(pngs) == 8
    for p in pngs:
        assert os.path.exists(os.path.join(sk, p[:-4] + ".json"))
    # manifest + jsonl index exist and line up
    assert os.path.exists(os.path.join(out, "manifest.json"))
    lines = open(os.path.join(out, "sketch_pairs.jsonl")).read().splitlines()
    assert len(lines) == 8
    rec = json.loads(lines[0])
    assert "image" in rec and "label" in rec


def test_build_is_reproducible():
    a, b = tempfile.mkdtemp(), tempfile.mkdtemp()
    build(n=3, variants=1, seed=7, out=a)
    build(n=3, variants=1, seed=7, out=b)
    # identical specs
    fa = sorted(os.listdir(os.path.join(a, "levels")))
    assert fa == sorted(os.listdir(os.path.join(b, "levels")))
    for f in fa:
        assert open(os.path.join(a, "levels", f)).read() == \
               open(os.path.join(b, "levels", f)).read()
    # identical sketch bytes (deterministic renderer)
    sk = sorted(f for f in os.listdir(os.path.join(a, "sketches")) if f.endswith(".png"))
    for f in sk:
        assert open(os.path.join(a, "sketches", f), "rb").read() == \
               open(os.path.join(b, "sketches", f), "rb").read()


def test_build_with_tscn():
    out = tempfile.mkdtemp()
    m = build(n=2, variants=1, seed=1, out=out, make_tscn=True)
    assert m["counts"]["tscn"] == 2
    tscn = [f for f in os.listdir(os.path.join(out, "tscn")) if f.endswith(".tscn")]
    assert len(tscn) == 2


if __name__ == "__main__":
    for _name, _fn in sorted(globals().items()):
        if _name.startswith("test_") and callable(_fn):
            _fn(); print("ok", _name)
    print("ALL PASS")
