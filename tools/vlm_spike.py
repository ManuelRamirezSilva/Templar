#!/usr/bin/env python3
"""Stage clean screenshots for blind VLM prediction, and score predicted
level JSON against ground truth.

    python3 tools/vlm_spike.py stage [--src dataset --out dataset/eval --seed 7]
    python3 tools/vlm_spike.py score [--truth dataset --pred dataset/predictions]
    python3 tools/vlm_spike.py selfcheck
"""
import os, sys, json, glob, argparse, random, shutil


# ---------- terrain rasterization ----------

def terrain_cells(shapes):
    """Surface cells (col,row) covered by terrain_shapes. floor_bar and
    floating_platform are both horizontal runs at a row, treated identically."""
    cells = set()
    for s in shapes:
        if "col_start" in s and "col_end" in s and "row" in s:
            for c in range(s["col_start"], s["col_end"] + 1):
                cells.add((c, s["row"]))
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
        "props": prop_scores(pred.get("props", []), truth["props"], tol),
        "exit_door": door_scores(pred.get("exit_door"), truth.get("exit_door"), tol),
        "save_door": door_scores(pred.get("save_door"), truth.get("save_door"), tol),
        "dims_ok": {
            "width": pred.get("width_tiles") == truth["width_tiles"],
            "height": pred.get("height_tiles") == truth["height_tiles"],
            "waterline": pred.get("waterline_row") == truth["waterline_row"],
        },
    }


def _selfcheck():
    truth = {
        "width_tiles": 10, "height_tiles": 8, "waterline_row": 7,
        "player_spawn": {"col": 1, "row": 5},
        "terrain_shapes": [{"type": "floor_bar", "row": 6, "col_start": 0, "col_end": 4}],
        "props": [{"type": "tree", "col": 3, "row": 5}],
        "enemies": [{"col": 2, "row": 5}],
        "save_door": {"col": 1, "row": 5}, "exit_door": {"col": 4, "row": 5},
    }
    s = score_level(truth, truth)
    assert s["terrain"]["iou"] == 1.0, s
    assert s["spawn_dist"] == 0
    assert s["enemies"]["recall"] == 1.0
    assert s["props"]["type_acc"] == 1.0
    assert s["exit_door"]["hit"]
    bad = json.loads(json.dumps(truth))
    bad["terrain_shapes"] = [{"type": "floor_bar", "row": 2, "col_start": 7, "col_end": 9}]
    bad["enemies"] = [{"col": 9, "row": 1}]
    bad["exit_door"] = {"col": 9, "row": 1}
    d = score_level(bad, truth)
    assert d["terrain"]["iou"] == 0.0, d
    assert d["enemies"]["recall"] == 0.0
    assert not d["exit_door"]["hit"]
    print("vlm_spike self-check OK")
