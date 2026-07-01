import os, re, sys, json, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen_levels import generate_level
from render_sketch import render_batch
from build_full_dataset import generate_levels, write_pairs_index
from make_sft_data import build, level_id, SFT_PROMPT


def _dataset(n=12, variants=2, seed=3, style_manifest=True):
    root = tempfile.mkdtemp()
    levels = os.path.join(root, "levels")
    sketches = os.path.join(root, "sketches")
    generate_levels(n, seed, levels)
    manifest = os.path.join(root, "sketch_styles.json") if style_manifest else None
    render_batch(levels, sketches, variants=variants, seed=seed, style_manifest=manifest)
    write_pairs_index(sketches, levels, os.path.join(root, "sketch_pairs.jsonl"))
    return root


def _read(path):
    return [json.loads(ln) for ln in open(path) if ln.strip()]


def _lids(recs):
    # level id from the image filename: level003_v1.png -> level003
    return {re.sub(r"_v\d+$", "", os.path.splitext(os.path.basename(r["images"][0]))[0])
            for r in recs}


def test_records_have_chat_shape_and_valid_target():
    root = _dataset()
    out = os.path.join(root, "sft")
    build(root, out, val_frac=0.25, test_frac=0.25, seed=0)
    recs = _read(os.path.join(out, "train.jsonl"))
    assert recs
    for r in recs[:20]:
        assert len(r["images"]) == 1 and os.path.exists(r["images"][0])
        u, a = r["messages"]
        assert u["role"] == "user" and a["role"] == "assistant"
        assert u["content"].startswith("<image>\n") and "tile grid" in u["content"]
        spec = json.loads(a["content"])                 # assistant target is valid JSON
        assert spec["biome"] == "GrassLand"
        assert str(spec["width_tiles"]) in u["content"]  # W/H supplied in the prompt
        assert "terrain_shapes" in spec and "has_water" in spec


def test_assistant_target_matches_label_exactly():
    root = _dataset()
    out = os.path.join(root, "sft")
    build(root, out, val_frac=0.2, test_frac=0.2, seed=1)
    for split in ("train", "val", "test"):
        for r in _read(os.path.join(out, split + ".jsonl")):
            stem = os.path.splitext(os.path.basename(r["images"][0]))[0]
            base = re.sub(r"_v\d+$", "", stem)
            label = json.load(open(os.path.join(root, "levels", base + ".json")))
            assert json.loads(r["messages"][1]["content"]) == label


def test_splits_are_level_disjoint():
    root = _dataset()
    out = os.path.join(root, "sft")
    build(root, out, val_frac=0.25, test_frac=0.25, seed=0)
    tr = _lids(_read(os.path.join(out, "train.jsonl")))
    va = _lids(_read(os.path.join(out, "val.jsonl")))
    te = _lids(_read(os.path.join(out, "test.jsonl")))
    assert tr and va and te
    assert tr.isdisjoint(va) and tr.isdisjoint(te) and va.isdisjoint(te)


def test_split_is_deterministic():
    root = _dataset()
    a, b = os.path.join(root, "a"), os.path.join(root, "b")
    build(root, a, seed=0, val_frac=0.25, test_frac=0.25)
    build(root, b, seed=0, val_frac=0.25, test_frac=0.25)
    for split in ("train", "val", "test"):
        assert open(os.path.join(a, split + ".jsonl")).read() == \
               open(os.path.join(b, split + ".jsonl")).read()


def test_holdout_style_isolates_unseen_style():
    root = _dataset()
    out = os.path.join(root, "sft")
    build(root, out, val_frac=0.25, test_frac=0.25, seed=0, holdout_style="mono")
    styles = json.load(open(os.path.join(root, "sketch_styles.json")))

    def style_of(rec):
        return styles[os.path.basename(rec["images"][0])]

    ts = _read(os.path.join(out, "test_style.jsonl"))
    assert ts, "expected some held-out mono sketches"
    assert all("mono" in style_of(r) for r in ts)                 # only the held-out style
    for split in ("train", "val"):
        assert all("mono" not in style_of(r) for r in _read(os.path.join(out, split + ".jsonl")))


if __name__ == "__main__":
    for _name, _fn in sorted(globals().items()):
        if _name.startswith("test_") and callable(_fn):
            _fn(); print("ok", _name)
    print("ALL PASS")
