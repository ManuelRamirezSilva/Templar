#!/usr/bin/env python3
"""Stage clean screenshots for blind VLM prediction, and score predicted
level JSON against ground truth.

    python3 tools/vlm_spike.py stage [--src dataset --out dataset/eval --seed 7]
    python3 tools/vlm_spike.py prompt --img img_00.png --w 34 --h 19 \
        --out dataset/predictions/img_00.pred.json
    python3 tools/vlm_spike.py score [--truth dataset --pred dataset/predictions]
    python3 tools/vlm_spike.py selfcheck
"""
import os, sys, json, glob, argparse, random, shutil


# Canonical blind-prediction prompt — kept next to the scorer so the eval and the
# JSON schema can't drift apart. `stage` produces the images; dispatch one
# predictor (subagent / model) per image with this prompt, then `score`.
PREDICT_PROMPT = '''You are a vision system converting an image of a 2D side-scrolling platformer
level into structured JSON. Read ONLY {image} — do not open any other file.

This level is a {W} x {H} tile grid (each tile 48x48 px). Coordinates are
(col,row): col 0 = leftmost, row 0 = topmost. An object's position is the tile
its base occupies.

Terrain is described by SURFACES — only the walkable TOP EDGE of each piece,
never its filled body. Do NOT output row_end or filled rectangles.
- ground: the base ground the player stands on (it meets the water at the bottom).
  Each run: {{"type":"ground","row":R,"col_start":A,"col_end":B}} where R is the
  surface (top) row.
- platform: a floating ledge above the ground.
  {{"type":"platform","row":R,"col_start":A,"col_end":B}}.

Also identify:
- player_spawn: the player start, marked with an "S". {{"col":C,"row":R}}.
- enemies: small creature sprites. Each {{"col":C,"row":R}}.
- items: coins and chests. Each {{"type":"coin"|"chest","col":C,"row":R}}.
- save_door (near the start) and exit_door (near the end — far side or up top):
  {{"col":C,"row":R,"target_scene":""}}. Omit a door key if not visible.
- has_water: true if a body of water fills the bottom of the level, false if the
  bottom is solid ground (no water). waterline_row: the row where the water
  surface begins (use height_tiles if there is no water).

There are NO decorative props — do not output a props list.

Using the Write tool, write a SINGLE JSON object (no prose, no fences) to
{out} with keys: name ("{name}"), biome ("GrassLand"), width_tiles ({W}),
height_tiles ({H}), waterline_row, has_water, player_spawn, terrain_shapes,
items, enemies, save_door, exit_door. Then reply: DONE'''


# ---------- terrain rasterization ----------

def terrain_cells(shapes):
    """Surface (top-edge) cells (col,row) for each terrain shape.

    Terrain is a SURFACE / heightmap target: every shape (`ground`, `platform`,
    or legacy floor_bar/floating_platform) gives only its walkable top edge via a
    `row`, so terrain is scored on the surface profile the VLM actually predicts —
    not a reconstructed filled volume. Legacy `solid_block` is scored by its top
    row (`row_start`) for backward compatibility."""
    cells = set()
    for s in shapes:
        if "col_start" not in s or "col_end" not in s:
            continue
        r = s.get("row", s.get("row_start"))
        if r is None:
            continue
        for c in range(s["col_start"], s["col_end"] + 1):
            cells.add((c, r))
    return cells


def terrain_scores(pred_shapes, truth_shapes):
    p, t = terrain_cells(pred_shapes), terrain_cells(truth_shapes)
    inter = len(p & t)
    union = len(p | t) or 1
    # row-tolerant recall: a truth cell counts as found if pred has terrain in
    # the same column within +/-1 row (separates "wrong row" from "missed").
    tol = sum(any((c, r + dr) in p for dr in (-1, 0, 1)) for (c, r) in t)
    return {
        "iou": inter / union,
        "precision": inter / (len(p) or 1),
        "recall": inter / (len(t) or 1),
        "recall_row_tol": tol / (len(t) or 1),
        "n_pred": len(p), "n_truth": len(t),
    }


# ---------- point-object matching ----------

def _pt(o):
    return (o["col"], o["row"])


def _dist(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))   # Chebyshev, in tiles


def match_points(pred, truth, tol=2):
    """Greedy nearest-neighbour match within `tol` tiles.
    Returns (true_positives, mean_matched_dist, matched_pairs[(ti,pi)])."""
    pp = [_pt(o) for o in pred]
    tt = [_pt(o) for o in truth]
    cand = []
    for ti, a in enumerate(tt):
        for pi, b in enumerate(pp):
            d = _dist(a, b)
            if d <= tol:
                cand.append((d, ti, pi))
    cand.sort()
    used_t, used_p, matched = set(), set(), []
    for d, ti, pi in cand:
        if ti in used_t or pi in used_p:
            continue
        used_t.add(ti); used_p.add(pi); matched.append((d, ti, pi))
    tp = len(matched)
    mean_d = sum(d for d, _, _ in matched) / tp if tp else 0.0
    return tp, mean_d, [(ti, pi) for _, ti, pi in matched]


def point_scores(pred, truth, tol=2):
    tp, mean_d, _ = match_points(pred, truth, tol)
    return {"precision": tp / (len(pred) or 1), "recall": tp / (len(truth) or 1),
            "mean_dist": mean_d, "n_pred": len(pred), "n_truth": len(truth)}


def prop_scores(pred, truth, tol=2):
    tp, mean_d, matched = match_points(pred, truth, tol)
    type_ok = sum(1 for ti, pi in matched
                  if pred[pi].get("type") == truth[ti].get("type"))
    return {"precision": tp / (len(pred) or 1), "recall": tp / (len(truth) or 1),
            "mean_dist": mean_d, "type_acc": type_ok / tp if tp else 0.0,
            "n_pred": len(pred), "n_truth": len(truth)}


def door_scores(pred_door, truth_door, tol=2):
    if not truth_door or not pred_door:
        return {"hit": False, "dist": None}
    d = _dist(_pt(pred_door), _pt(truth_door))
    return {"hit": d <= tol, "dist": d}


def score_level(pred, truth, tol=2):
    return {
        "terrain": terrain_scores(pred.get("terrain_shapes", []), truth["terrain_shapes"]),
        "spawn_dist": _dist(_pt(pred["player_spawn"]), _pt(truth["player_spawn"]))
            if pred.get("player_spawn") else None,
        "enemies": point_scores(pred.get("enemies", []), truth["enemies"], tol),
        "items": prop_scores(pred.get("items", []), truth.get("items", []), tol),
        "exit_door": door_scores(pred.get("exit_door"), truth.get("exit_door"), tol),
        "save_door": door_scores(pred.get("save_door"), truth.get("save_door"), tol),
        "dims_ok": {
            "width": pred.get("width_tiles") == truth["width_tiles"],
            "height": pred.get("height_tiles") == truth["height_tiles"],
            "waterline": pred.get("waterline_row") == truth["waterline_row"],
            "has_water": pred.get("has_water") == truth.get("has_water"),
        },
    }


def _selfcheck():
    truth = {
        "width_tiles": 10, "height_tiles": 8, "waterline_row": 7, "has_water": True,
        "player_spawn": {"col": 1, "row": 5},
        "terrain_shapes": [
            {"type": "ground", "row": 6, "col_start": 0, "col_end": 4},
            {"type": "platform", "row": 3, "col_start": 6, "col_end": 8},
        ],
        "items": [{"type": "coin", "col": 2, "row": 4}, {"type": "chest", "col": 4, "row": 4}],
        "enemies": [{"col": 2, "row": 5}],
        "save_door": {"col": 1, "row": 5}, "exit_door": {"col": 4, "row": 5},
    }
    s = score_level(truth, truth)
    assert s["terrain"]["iou"] == 1.0, s
    assert s["dims_ok"]["has_water"]
    assert s["spawn_dist"] == 0
    assert s["enemies"]["recall"] == 1.0
    assert s["items"]["recall"] == 1.0 and s["items"]["type_acc"] == 1.0
    assert s["exit_door"]["hit"]
    bad = json.loads(json.dumps(truth))
    bad["terrain_shapes"] = [{"type": "ground", "row": 2, "col_start": 7, "col_end": 9}]
    bad["enemies"] = [{"col": 9, "row": 1}]
    bad["exit_door"] = {"col": 9, "row": 1}
    d = score_level(bad, truth)
    assert d["terrain"]["iou"] == 0.0, d
    assert d["enemies"]["recall"] == 0.0
    assert not d["exit_door"]["hit"]
    print("vlm_spike self-check OK")


# ---------- staging (anonymized, blind) ----------

def stage(src, out, seed):
    pngs = sorted(glob.glob(os.path.join(src, "level*.png")))
    if not pngs:
        sys.exit("no level*.png in " + src)
    os.makedirs(out, exist_ok=True)
    order = list(range(len(pngs)))
    random.Random(seed).shuffle(order)
    mapping = {}
    for staged_i, src_i in enumerate(order):
        name = os.path.splitext(os.path.basename(pngs[src_i]))[0]   # levelNNN
        img = "img_%02d.png" % staged_i
        shutil.copyfile(pngs[src_i], os.path.join(out, img))
        mapping[img] = name
    # mapping lives OUTSIDE the staging dir so a subagent that lists `out`
    # cannot recover the correspondence
    map_path = out.rstrip("/") + "_mapping.json"
    with open(map_path, "w") as f:
        json.dump(mapping, f, indent=2)
    print("staged %d images -> %s  (mapping: %s)" % (len(pngs), out, map_path))


# ---------- scoring run + report ----------

def load_pred(path):
    txt = open(path).read().strip()
    if txt.startswith("```"):            # tolerate fenced ```json ... ``` output
        txt = txt.split("```")[1]
        if txt.startswith("json"):
            txt = txt[4:]
    return json.loads(txt)


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else 0.0


def score_all(truth_dir, pred_dir, mapping_path):
    mapping = json.load(open(mapping_path))
    rows = []
    for img, name in sorted(mapping.items()):
        pred_path = os.path.join(pred_dir, img.replace(".png", ".pred.json"))
        truth_path = os.path.join(truth_dir, name + ".json")
        if not os.path.exists(pred_path):
            print("MISSING pred:", pred_path); continue
        try:
            pred = load_pred(pred_path)
        except Exception as exc:
            print("UNPARSEABLE pred %s: %r" % (pred_path, exc)); continue
        rows.append((name, score_level(pred, json.load(open(truth_path)))))

    print("\n%-9s %6s %6s %6s %7s %7s %6s" %
          ("level", "t.IoU", "t.rTol", "spawn", "enem.R", "item.R", "exitD"))
    for name, s in rows:
        print("%-9s %6.2f %6.2f %6s %7.2f %7.2f %6s" % (
            name, s["terrain"]["iou"], s["terrain"]["recall_row_tol"],
            s["spawn_dist"], s["enemies"]["recall"], s["items"]["recall"],
            "hit" if s["exit_door"]["hit"] else "MISS"))

    agg = {
        "n": len(rows),
        "terrain_iou": _mean([s["terrain"]["iou"] for _, s in rows]),
        "terrain_recall_row_tol": _mean([s["terrain"]["recall_row_tol"] for _, s in rows]),
        "spawn_dist": _mean([s["spawn_dist"] for _, s in rows]),
        "enemy_recall": _mean([s["enemies"]["recall"] for _, s in rows]),
        "enemy_precision": _mean([s["enemies"]["precision"] for _, s in rows]),
        "item_recall": _mean([s["items"]["recall"] for _, s in rows]),
        "item_precision": _mean([s["items"]["precision"] for _, s in rows]),
        "item_type_acc": _mean([s["items"]["type_acc"] for _, s in rows]),
        "exit_door_hit_rate": _mean([1.0 if s["exit_door"]["hit"] else 0.0 for _, s in rows]),
        "waterline_acc": _mean([1.0 if s["dims_ok"]["waterline"] else 0.0 for _, s in rows]),
        "has_water_acc": _mean([1.0 if s["dims_ok"]["has_water"] else 0.0 for _, s in rows]),
        "dims_wh_acc": _mean([1.0 if (s["dims_ok"]["width"] and s["dims_ok"]["height"]) else 0.0
                              for _, s in rows]),
    }
    print("\nAGGREGATE (n=%d):" % agg["n"])
    for k, v in agg.items():
        if k != "n":
            print("  %-24s %.3f" % (k, v))
    out = os.path.join(pred_dir, "scores.json")
    with open(out, "w") as f:
        json.dump({"aggregate": agg,
                   "per_level": {n: s for n, s in rows}}, f, indent=2)
    print("\nwrote", out)
    return agg


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("stage")
    sp.add_argument("--src", default="dataset")
    sp.add_argument("--out", default="dataset/eval")
    sp.add_argument("--seed", type=int, default=7)
    pr = sub.add_parser("prompt", help="print the blind-prediction prompt for one image")
    pr.add_argument("--img", required=True, help="staged image filename, e.g. img_00.png")
    pr.add_argument("--w", type=int, required=True, help="grid width in tiles")
    pr.add_argument("--h", type=int, required=True, help="grid height in tiles")
    pr.add_argument("--out", help="prediction output path (default dataset/predictions/<img>.pred.json)")
    sc = sub.add_parser("score")
    sc.add_argument("--truth", default="dataset")
    sc.add_argument("--pred", default="dataset/predictions")
    sc.add_argument("--mapping", default="dataset/eval_mapping.json")
    sub.add_parser("selfcheck")
    args = ap.parse_args()
    if args.cmd == "stage":
        stage(args.src, args.out, args.seed)
    elif args.cmd == "prompt":
        name = os.path.splitext(os.path.basename(args.img))[0]
        out = args.out or os.path.join("dataset/predictions", name + ".pred.json")
        print(PREDICT_PROMPT.format(image=args.img, W=args.w, H=args.h, name=name, out=out))
    elif args.cmd == "score":
        score_all(args.truth, args.pred, args.mapping)
    else:
        _selfcheck()


if __name__ == "__main__":
    main()
