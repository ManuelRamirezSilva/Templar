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
