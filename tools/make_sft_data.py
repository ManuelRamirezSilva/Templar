#!/usr/bin/env python3
"""Turn the sketch dataset into chat-format SFT data + train/val/test splits.

Reads the neutral interchange produced by build_full_dataset.py
(`dataset/sketch_pairs.jsonl` + `dataset/levels/*.json`) and emits one chat
record per sketch in the `{"messages": [...], "images": [...]}` JSONL that
ms-swift / LLaMA-Factory consume for Qwen2.5-VL SFT.

Each record fuses the three pieces a trainer needs into one example:
  - the sketch image (user turn),
  - the instruction + this level's grid size (user turn) — supplying W/H keeps
    the coordinate frame correct, as at inference time,
  - the canonical level JSON, compact-serialized (assistant turn = the target the
    loss is computed on).

Splits are BY LEVEL (a level's style-variants stay together) so nothing leaks:
  train.jsonl / val.jsonl / test.jsonl        -> content generalization
  test_style.jsonl  (with --holdout-style)    -> style generalization: sketches
      whose drawing style matches the substring are pulled OUT of train/val and
      set aside (content the model otherwise saw, in a style it never trained on).

Usage:
    python3 tools/make_sft_data.py --data dataset --out dataset/sft
    python3 tools/make_sft_data.py --data dataset --out dataset/sft \
        --holdout-style mono            # needs dataset/sketch_styles.json

Then point the trainer at dataset/sft/{train,val}.jsonl (see tools/README.md).
"""
import os
import json
import random
import argparse

# Training-time instruction. Unlike vlm_spike.PREDICT_PROMPT (an agentic eval
# prompt that tells a tool-using subagent to Write a file and reply DONE), this
# asks the model to emit the JSON directly as its completion. {W}/{H} are filled
# per level via str.replace so the JSON braces below stay literal.
SFT_PROMPT = """You convert a hand-drawn sketch of a 2D side-scrolling platformer level into a JSON level spec.

The level is a {W} x {H} tile grid (each tile 48x48 px). Coordinates are (col,row): col 0 = leftmost, row 0 = topmost. An object's position is the tile its base occupies.

Terrain is described by SURFACES — only the walkable TOP EDGE of each piece, never its filled body. Do NOT output row_end or filled rectangles.
- ground: the base ground the player stands on (it meets the water at the bottom). {"type":"ground","row":R,"col_start":A,"col_end":B} where R is the surface (top) row.
- platform: a floating ledge above the ground. {"type":"platform","row":R,"col_start":A,"col_end":B}.

Also identify:
- player_spawn: the start, drawn as a marker (an "S", arrow, flag or star). {"col":C,"row":R}.
- enemies: small creature sprites. Each {"col":C,"row":R}.
- items: coins and chests. Each {"type":"coin"|"chest","col":C,"row":R}.
- save_door (near the start) and exit_door (near the end). {"col":C,"row":R,"target_scene":""}.
- waterline_row and has_water (false when the bottom is solid ground, not water).
There are no decorative props (props is always []).

Output ONLY a single JSON object (no prose, no code fences) with keys: name, biome, width_tiles, height_tiles, waterline_row, has_water, player_spawn, terrain_shapes, props, items, enemies, save_door, exit_door."""


def load_pairs(data_root):
    path = os.path.join(data_root, "sketch_pairs.jsonl")
    if not os.path.exists(path):
        raise SystemExit("no sketch_pairs.jsonl in %s — run build_full_dataset.py first" % data_root)
    return [json.loads(ln) for ln in open(path) if ln.strip()]


def level_id(label_rel):
    """'levels/level000.json' -> 'level000'."""
    return os.path.splitext(os.path.basename(label_rel))[0]


def split_levels(level_ids, val_frac, test_frac, seed):
    ids = sorted(set(level_ids))
    random.Random(seed).shuffle(ids)
    n = len(ids)
    n_test = int(n * test_frac)
    n_val = int(n * val_frac)
    test = set(ids[:n_test])
    val = set(ids[n_test:n_test + n_val])
    train = set(ids[n_test + n_val:])
    return train, val, test


def build_record(data_root, image_rel, label_rel, relative=False):
    with open(os.path.join(data_root, label_rel)) as f:
        spec = json.load(f)                              # keys already canonical
    prompt = SFT_PROMPT.replace("{W}", str(spec["width_tiles"])).replace(
        "{H}", str(spec["height_tiles"]))
    target = json.dumps(spec, separators=(",", ":"), ensure_ascii=False)  # compact
    img = image_rel if relative else os.path.abspath(os.path.join(data_root, image_rel))
    return {
        "images": [img],
        "messages": [
            {"role": "user", "content": "<image>\n" + prompt},
            {"role": "assistant", "content": target},
        ],
    }


def build(data, out, val_frac=0.1, test_frac=0.1, seed=0,
          holdout_style=None, style_manifest=None, relative=False):
    pairs = load_pairs(data)
    train_lv, val_lv, test_lv = split_levels(
        [level_id(p["label"]) for p in pairs], val_frac, test_frac, seed)

    styles = {}
    if holdout_style:
        style_manifest = style_manifest or os.path.join(data, "sketch_styles.json")
        if not os.path.exists(style_manifest):
            raise SystemExit(
                "--holdout-style needs a style manifest (%s). Re-render sketches with "
                "`render_sketch.py batch --style-manifest ...`." % style_manifest)
        styles = json.load(open(style_manifest))

    buckets = {"train": [], "val": [], "test": [], "test_style": []}
    for p in pairs:
        lid = level_id(p["label"])
        style = styles.get(os.path.basename(p["image"]), "")
        if lid in test_lv:
            b = "test"
        elif holdout_style and holdout_style in style:
            b = "test_style"                             # unseen style, seen content
        elif lid in val_lv:
            b = "val"
        else:
            b = "train"
        buckets[b].append(build_record(data, p["image"], p["label"], relative))

    os.makedirs(out, exist_ok=True)
    counts = {}
    for name, recs in buckets.items():
        if name == "test_style" and not holdout_style:
            continue
        path = os.path.join(out, name + ".jsonl")
        with open(path, "w") as f:
            for r in recs:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        counts[name] = len(recs)

    summary = {
        "counts": counts,
        "levels": {"train": len(train_lv), "val": len(val_lv), "test": len(test_lv)},
        "params": {"val_frac": val_frac, "test_frac": test_frac, "seed": seed,
                   "holdout_style": holdout_style, "relative": relative},
    }
    with open(os.path.join(out, "split_summary.json"), "w") as f:
        json.dump(summary, f, indent=2)

    print("wrote SFT data -> %s" % out)
    for k, v in counts.items():
        print("  %-11s %d records" % (k + ".jsonl", v))
    print("  (levels: %d train / %d val / %d test)" %
          (len(train_lv), len(val_lv), len(test_lv)))
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="dataset", help="dataset root (has sketch_pairs.jsonl)")
    ap.add_argument("--out", default="dataset/sft")
    ap.add_argument("--val-frac", type=float, default=0.1)
    ap.add_argument("--test-frac", type=float, default=0.1)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--holdout-style", default=None,
                    help="style-name substring to set aside as an unseen-style test set")
    ap.add_argument("--style-manifest", default=None,
                    help="path to render_sketch --style-manifest output (default: <data>/sketch_styles.json)")
    ap.add_argument("--relative", action="store_true",
                    help="write image paths relative to --data instead of absolute")
    args = ap.parse_args()
    build(args.data, args.out, args.val_frac, args.test_frac, args.seed,
          args.holdout_style, args.style_manifest, args.relative)


if __name__ == "__main__":
    main()
