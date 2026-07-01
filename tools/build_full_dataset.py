#!/usr/bin/env python3
"""Build the full training dataset in one reproducible command.

Wires the Python-only stages together. Specs and sketches live in separate
folders, with no redundant JSON copies — the pairs index maps each sketch to its
spec across the two folders:

    gen_levels  ->  dataset/levels/levelNNN.json         (ground-truth specs)
    render_sketch -> dataset/sketches/levelNNN[_vK].png  (sketches, B)
    [--tscn]    ->  dataset/tscn/levelNNN.tscn           (for the screenshot eval, A)
    sketch_pairs.jsonl  ->  {"image": sketches/...png, "label": levels/...json}

Everything is deterministic for a given --seed (generator and renderer are both
seeded), so `(n, variants, seed)` reproduces the exact dataset. The Godot
screenshot capture (Sub-project A) is a separate, engine-dependent step — see the
note printed at the end / tools/README.md.

    python3 tools/build_full_dataset.py --n 2000 --variants 3 --seed 42
    python3 tools/build_full_dataset.py --n 50 --variants 1 --tscn   # + .tscn
"""
import os
import re
import sys
import json
import random
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_levels import generate_level
from render_sketch import render_batch, DEFAULT_SIZE, _parse_size
from build_dataset import build_dataset

SCHEMA_VERSION = "surface-1"   # terrain_shapes = ground/platform top-edge surfaces


def generate_levels(n, seed, levels_dir):
    """Write n deterministic specs to levels_dir; return their paths."""
    os.makedirs(levels_dir, exist_ok=True)
    rng = random.Random(seed)
    paths = []
    for i in range(n):
        spec = generate_level(rng, i)
        p = os.path.join(levels_dir, "level%03d.json" % i)
        with open(p, "w") as f:
            json.dump(spec, f, indent=2)
        paths.append(p)
    return paths


_VARIANT_SUFFIX = re.compile(r"_v\d+$")


def write_pairs_index(sketches_dir, levels_dir, out_path):
    """Emit a JSONL training index: one {"image","label"} per sketch, paths
    relative to the dataset root so a loader can consume it directly. The label
    is the single spec JSON in levels/ — a sketch levelNNN_vK.png maps back to
    levelNNN.json (the variant suffix is stripped), so the spec is never
    duplicated even though the two live in separate folders."""
    root = os.path.dirname(os.path.abspath(out_path))
    pngs = sorted(f for f in os.listdir(sketches_dir) if f.endswith(".png"))
    n = 0
    with open(out_path, "w") as f:
        for png in pngs:
            base = _VARIANT_SUFFIX.sub("", png[:-4])      # levelNNN_v2 -> levelNNN
            label = base + ".json"
            if not os.path.exists(os.path.join(levels_dir, label)):
                continue
            rec = {
                "image": os.path.relpath(os.path.join(sketches_dir, png), root),
                "label": os.path.relpath(os.path.join(levels_dir, label), root),
            }
            f.write(json.dumps(rec) + "\n")
            n += 1
    return n


def build(n, variants, seed, out, size=DEFAULT_SIZE, mono=False, make_tscn=False):
    levels_dir = os.path.join(out, "levels")
    sketches_dir = os.path.join(out, "sketches")
    os.makedirs(out, exist_ok=True)

    print("1/%d  generating %d level specs (seed %d)" % (3 if make_tscn else 2, n, seed))
    level_paths = generate_levels(n, seed, levels_dir)

    print("2/%d  rendering sketches (%d variant(s) each)" %
          (3 if make_tscn else 2, variants))
    # render to a separate folder — no duplicated JSON (the index links the two)
    n_sketches = render_batch(levels_dir, sketches_dir, variants=variants,
                              seed=seed, size=size, mono=mono)

    n_tscn = 0
    if make_tscn:
        print("3/3  converting specs to .tscn (for the screenshot eval branch)")
        n_tscn, failed = build_dataset(levels_dir, os.path.join(out, "tscn"))
        if failed:
            print("  WARNING: %d spec(s) failed to convert" % len(failed))

    pairs_index = os.path.join(out, "sketch_pairs.jsonl")
    n_pairs = write_pairs_index(sketches_dir, levels_dir, pairs_index)

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "params": {"n": n, "variants": variants, "seed": seed,
                   "size": list(size), "mono": mono, "tscn": make_tscn},
        "counts": {"levels": len(level_paths), "sketches": n_sketches,
                   "pairs": n_pairs, "tscn": n_tscn},
        "layout": {
            "levels": "levels/levelNNN.json (ground-truth specs)",
            "sketches": "sketches/levelNNN[_vK].png (sketches; label is levels/levelNNN.json)",
            "pairs_index": os.path.basename(pairs_index),
            "tscn": "tscn/levelNNN.tscn" if make_tscn else None,
        },
    }
    with open(os.path.join(out, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)

    print("\nDONE  %d specs -> %d sketch/label pairs  (%s)" %
          (len(level_paths), n_pairs, out))
    print("  index:    %s" % pairs_index)
    print("  manifest: %s" % os.path.join(out, "manifest.json"))
    if make_tscn:
        print("\nScreenshot eval branch (needs Godot, not run here):")
        print("  godot --path . res://tools/capture.tscn   # renders dataset/levelNNN.png")
    return manifest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=2000, help="number of level specs")
    ap.add_argument("--variants", type=int, default=3,
                    help="jittered sketch variants per spec")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default="dataset")
    ap.add_argument("--size", type=_parse_size, default=DEFAULT_SIZE,
                    help="sketch canvas WxH (default 1024x576)")
    ap.add_argument("--mono", action="store_true", help="pencil-only sketches")
    ap.add_argument("--tscn", action="store_true",
                    help="also emit .tscn for the screenshot eval branch")
    args = ap.parse_args()
    build(args.n, args.variants, args.seed, args.out,
          size=args.size, mono=args.mono, make_tscn=args.tscn)


if __name__ == "__main__":
    main()
