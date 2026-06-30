# VLM screenshot→JSON spike — Implementation Plan

> **⚠️ Superseded schema (2026-06-30):** terrain is now a **surface / heightmap
> target** — `terrain_shapes` entries carry only a walkable top edge (`ground` /
> `platform`), never filled rectangles (`solid_block` / `row_start,row_end`), and
> props are no longer a prediction target. This dated plan is kept as a historical
> record; for the current schema and the live prediction prompt see
> `docs/environment/level_tscn_format.md` §7 and `tools/vlm_spike.py`
> (`PREDICT_PROMPT`).

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Measure whether Claude vision can reconstruct a level's ground-truth JSON from a clean game screenshot, as a go/no-go signal before building stylization (Sub-project B).

**Architecture:** Make captured images maximally legible (strip parallax background in `capture_levels.gd`; keep player-start / doors / enemies unoccluded in `gen_levels.py`). Stage anonymized copies so blind fresh subagents predict JSON without being able to peek at ground truth. Score predicted vs ground-truth JSON with a stdlib-only scorer (`tools/vlm_spike.py`): rasterized terrain IoU + tolerance-based object matching. Write a findings report with a go/no-go recommendation.

**Tech Stack:** Python 3.13 (stdlib only), GDScript (Godot 4.7, windowed capture via `DISPLAY=:1`), Claude vision via the Agent tool.

Spec: `docs/superpowers/specs/2026-06-28-vlm-screenshot-spike-design.md`
Schema reference: `docs/environment/level_tscn_format.md` §7.

---

## File Structure

- **Modify** `tools/gen_levels.py` — keep spawn + door tiles clear of props/enemies (legibility fix).
- **Modify** `tools/test_gen_levels.py` — add a test asserting the new property.
- **Modify** `tools/capture_levels.gd` — hide `Background` parallax, add a flat sky `ColorRect`.
- **Create** `tools/vlm_spike.py` — `stage` / `score` / `selfcheck` subcommands.
- **Create** `tools/test_vlm_spike.py` — unit tests for the scorer.
- **Output (git-ignored)** `dataset/eval/img_NN.png`, `dataset/eval_mapping.json`, `dataset/predictions/img_NN.pred.json`, `dataset/predictions/scores.json`.
- **Create** `docs/superpowers/specs/2026-06-28-vlm-screenshot-spike-findings.md` — results + go/no-go.

Branch: `vlm-screenshot-spike` (already checked out; spec already committed there).

---

## Task 1: Keep prediction targets unoccluded in `gen_levels.py`

**Files:**
- Modify: `tools/gen_levels.py:89-122` (`generate_level`)
- Test: `tools/test_gen_levels.py`

- [ ] **Step 1: Write the failing test**

Add to `tools/test_gen_levels.py` (after `test_first_and_last_floor_reach_edges`):

```python
def test_props_and_enemies_clear_of_doors_and_spawn():
    # The player start, save door and exit door tiles must never have a prop or
    # an enemy on them, so they stay visible for the VLM to predict.
    rng = random.Random(0)
    for i in range(100):
        spec = generate_level(rng, i)
        reserved = {
            spec["player_spawn"]["col"],
            spec["save_door"]["col"],
            spec["exit_door"]["col"],
        }
        sr = spec["player_spawn"]["row"]
        for p in spec["props"]:
            assert not (p["row"] == sr and p["col"] in reserved), (i, "prop", p)
        for e in spec["enemies"]:
            assert not (e["row"] == sr and e["col"] in reserved), (i, "enemy", e)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar" && python3 -m pytest tools/test_gen_levels.py::test_props_and_enemies_clear_of_doors_and_spawn -v`
Expected: FAIL — current code places props/enemies on reserved columns via `on_bar`.

(No pytest? Run `python3 tools/test_gen_levels.py` — it runs all tests and will `AssertionError` on the new one.)

- [ ] **Step 3: Write minimal implementation**

Replace `generate_level`'s body from the `bars = _floor_bars(...)` line through the `return { ... }` (currently `tools/gen_levels.py:96-122`) with:

```python
    bars = _floor_bars(rng, W, floor_row)
    first, last = bars[0], bars[-1]

    # Reserve the spawn and door tiles so props/enemies never occlude the
    # player start, the exit (end) door, or the save door in the screenshot —
    # those are VLM prediction targets and must stay visible.
    spawn_col = min(first["col_end"], 2)
    save_col = min(first["col_end"], first["col_start"] + 1)
    exit_col = last["col_end"] if last["col_start"] == last["col_end"] else last["col_end"] - 1
    reserved = {spawn_col, save_col, exit_col}

    def on_bar_clear(bar, blocked):
        """Random column on `bar` that isn't a blocked tile (None if all blocked)."""
        free = [c for c in range(bar["col_start"], bar["col_end"] + 1) if c not in blocked]
        return rng.choice(free) if free else None

    enemies = []
    for _ in range(rng.randint(1, 5)):
        c = on_bar_clear(rng.choice(bars), reserved)
        if c is not None:
            enemies.append({"col": c, "row": surface_row})
    enemy_cols = {e["col"] for e in enemies}

    props = []
    for _ in range(rng.randint(2, 8)):
        # also keep props off enemy tiles so the mobs stay visible
        c = on_bar_clear(rng.choice(bars), reserved | enemy_cols)
        if c is not None:
            props.append({"type": rng.choice(PROP_TYPES), "col": c, "row": surface_row})

    return {
        "name": "level%03d" % index,
        "biome": "GrassLand",
        "width_tiles": W,
        "height_tiles": H,
        "waterline_row": waterline_row,
        "player_spawn": {"col": spawn_col, "row": surface_row},
        "terrain_shapes": bars + _platforms(rng, W, floor_row),
        "props": props,
        "enemies": enemies,
        "save_door": {"col": save_col, "row": surface_row, "target_scene": ""},
        "exit_door": {"col": exit_col, "row": surface_row, "target_scene": ""},
    }
```

This removes the old `on_bar`, `props`, `enemies`, `save_col`, `exit_col` lines and replaces them; `spawn_col` is now named once and reused.

- [ ] **Step 4: Run the full gen test suite to verify all pass**

Run: `cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar" && python3 tools/test_gen_levels.py`
Expected: `ALL PASS` (the new test plus the existing jumpability/keys/converter/edge tests).

- [ ] **Step 5: Commit**

```bash
cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar"
git add tools/gen_levels.py tools/test_gen_levels.py
git commit -m "feat: keep spawn/door tiles clear of props/enemies for VLM legibility

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 2: Strip parallax background in `capture_levels.gd`

**Files:**
- Modify: `tools/capture_levels.gd` (`_capture_one`, after `vp.add_child(level)`)

No unit test (GDScript render) — verified empirically by the capture in Task 5.

- [ ] **Step 1: Add the background-strip + flat-sky code**

In `tools/capture_levels.gd`, locate in `_capture_one`:

```gdscript
	var level := scene.instantiate()
	vp.add_child(level)
	add_child(vp)
```

Insert immediately after `add_child(vp)`:

```gdscript

	# Dataset images are for VLM analysis: strip the parallax background
	# (forest + clouds + sky) and replace it with a flat sky fill so terrain,
	# props, enemies and doors read cleanly. Water stays — waterline is a
	# prediction target. The real parallax is re-added downstream at
	# tscn-generation time, so nothing is lost here.
	var bg := level.get_node_or_null("Background")
	if bg:
		bg.visible = false
	var sky := ColorRect.new()
	sky.color = Color(0.4, 0.55, 0.85)   # flat sky-blue
	sky.z_index = -100
	sky.size = Vector2(vp.size)
	sky.position = Vector2.ZERO
	level.add_child(sky)
```

- [ ] **Step 2: Commit (render verification deferred to Task 5)**

```bash
cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar"
git add tools/capture_levels.gd
git commit -m "feat: capture clean (no-parallax) images for VLM dataset

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 3: Scorer core — terrain rasterization + IoU (`vlm_spike.py`)

**Files:**
- Create: `tools/vlm_spike.py`
- Create: `tools/test_vlm_spike.py`

- [ ] **Step 1: Write the failing test**

Create `tools/test_vlm_spike.py`:

```python
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vlm_spike import terrain_cells, terrain_scores


def test_terrain_cells_floor_bar():
    cells = terrain_cells([{"type": "floor_bar", "row": 6, "col_start": 0, "col_end": 2}])
    assert cells == {(0, 6), (1, 6), (2, 6)}


def test_iou_identical():
    sh = [{"type": "floor_bar", "row": 6, "col_start": 0, "col_end": 4}]
    s = terrain_scores(sh, sh)
    assert s["iou"] == 1.0 and s["recall"] == 1.0


def test_iou_partial():
    a = [{"type": "floor_bar", "row": 6, "col_start": 0, "col_end": 3}]   # 4 cells
    b = [{"type": "floor_bar", "row": 6, "col_start": 2, "col_end": 5}]   # overlap {2,3}
    s = terrain_scores(a, b)
    assert abs(s["iou"] - 2 / 6) < 1e-9


def test_recall_row_tol():
    a = [{"type": "floor_bar", "row": 5, "col_start": 0, "col_end": 2}]   # one row up
    b = [{"type": "floor_bar", "row": 6, "col_start": 0, "col_end": 2}]
    s = terrain_scores(a, b)
    assert s["iou"] == 0.0
    assert s["recall_row_tol"] == 1.0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar" && python3 -m pytest tools/test_vlm_spike.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'vlm_spike'` (or ImportError for the functions).

- [ ] **Step 3: Write minimal implementation**

Create `tools/vlm_spike.py`:

```python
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar" && python3 -m pytest tools/test_vlm_spike.py -v`
Expected: PASS (4 tests).

- [ ] **Step 5: Commit**

```bash
cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar"
git add tools/vlm_spike.py tools/test_vlm_spike.py
git commit -m "feat: vlm_spike terrain rasterization + IoU scoring

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 4: Scorer — object matching, per-level score, self-check

**Files:**
- Modify: `tools/vlm_spike.py` (append functions)
- Modify: `tools/test_vlm_spike.py` (append tests)

- [ ] **Step 1: Write the failing test**

Append to `tools/test_vlm_spike.py`:

```python
from vlm_spike import match_points, score_level, _selfcheck


def test_match_points_within_tol():
    pred = [{"col": 2, "row": 5}, {"col": 9, "row": 1}]
    truth = [{"col": 3, "row": 5}]
    tp, mean_d, matched = match_points(pred, truth, tol=2)
    assert tp == 1 and matched == [(0, 0)]


def test_match_points_out_of_tol():
    tp, _, _ = match_points([{"col": 9, "row": 9}], [{"col": 0, "row": 0}], tol=2)
    assert tp == 0


def test_score_level_selfcheck():
    _selfcheck()   # asserts perfect-vs-degraded internally; raises on regression
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar" && python3 -m pytest tools/test_vlm_spike.py -v`
Expected: FAIL — `ImportError: cannot import name 'match_points'`.

- [ ] **Step 3: Write minimal implementation**

Append to `tools/vlm_spike.py`:

```python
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar" && python3 -m pytest tools/test_vlm_spike.py -v`
Expected: PASS (7 tests).

- [ ] **Step 5: Commit**

```bash
cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar"
git add tools/vlm_spike.py tools/test_vlm_spike.py
git commit -m "feat: vlm_spike object matching, per-level score, self-check

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 5: `stage` / `score` CLI + regenerate clean dataset

**Files:**
- Modify: `tools/vlm_spike.py` (append `stage`, `score_all`, `load_pred`, `main`)

- [ ] **Step 1: Append CLI + staging + report code**

Append to `tools/vlm_spike.py`:

```python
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
          ("level", "t.IoU", "t.rTol", "spawn", "enem.R", "prop.R", "exitD"))
    for name, s in rows:
        print("%-9s %6.2f %6.2f %6s %7.2f %7.2f %6s" % (
            name, s["terrain"]["iou"], s["terrain"]["recall_row_tol"],
            s["spawn_dist"], s["enemies"]["recall"], s["props"]["recall"],
            "hit" if s["exit_door"]["hit"] else "MISS"))

    agg = {
        "n": len(rows),
        "terrain_iou": _mean([s["terrain"]["iou"] for _, s in rows]),
        "terrain_recall_row_tol": _mean([s["terrain"]["recall_row_tol"] for _, s in rows]),
        "spawn_dist": _mean([s["spawn_dist"] for _, s in rows]),
        "enemy_recall": _mean([s["enemies"]["recall"] for _, s in rows]),
        "enemy_precision": _mean([s["enemies"]["precision"] for _, s in rows]),
        "prop_recall": _mean([s["props"]["recall"] for _, s in rows]),
        "prop_type_acc": _mean([s["props"]["type_acc"] for _, s in rows]),
        "exit_door_hit_rate": _mean([1.0 if s["exit_door"]["hit"] else 0.0 for _, s in rows]),
        "waterline_acc": _mean([1.0 if s["dims_ok"]["waterline"] else 0.0 for _, s in rows]),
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
    sc = sub.add_parser("score")
    sc.add_argument("--truth", default="dataset")
    sc.add_argument("--pred", default="dataset/predictions")
    sc.add_argument("--mapping", default="dataset/eval_mapping.json")
    sub.add_parser("selfcheck")
    args = ap.parse_args()
    if args.cmd == "stage":
        stage(args.src, args.out, args.seed)
    elif args.cmd == "score":
        score_all(args.truth, args.pred, args.mapping)
    else:
        _selfcheck()


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Verify the self-check runs via CLI**

Run: `cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar" && python3 tools/vlm_spike.py selfcheck`
Expected: `vlm_spike self-check OK`

- [ ] **Step 3: Commit**

```bash
cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar"
git add tools/vlm_spike.py
git commit -m "feat: vlm_spike stage + score CLI

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 6: Regenerate the clean dataset (operational)

**Files:** none committed (`dataset/`, `scenes/_dataset/` are git-ignored).

- [ ] **Step 1: Clear stale artifacts and regenerate 12 specs**

```bash
cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar"
rm -rf scenes/_dataset dataset/level*.png dataset/level*.json dataset/eval dataset/eval_mapping.json dataset/predictions
python3 tools/gen_levels.py --n 12 --seed 42 --out dataset/levels
python3 tools/build_dataset.py
```
Expected: `wrote 12 levels to dataset/levels` then `converted 12, failed 0`.

- [ ] **Step 2: Capture clean PNGs via Godot**

Run: `cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar" && flatpak run org.godotengine.Godot --path "$(pwd)" res://tools/capture.tscn`
Expected: 12 lines `captured levelNNN`, then process quits. 12 `dataset/levelNNN.png` + co-located `.json` appear.

If the window cannot open (no display), STOP and surface it — capture is a hard dependency for this spike. Do not silently fall back.

- [ ] **Step 3: Eyeball one capture to confirm the legibility fixes**

Open `dataset/level000.png` (Read it). Confirm by eye:
- No forest/cloud parallax band; backdrop is a flat sky-blue (water strip still present at the bottom).
- The knight (player start), the exit door near the right end, and the turtles are all visible — not hidden behind trees/bushes.

If a door or the spawn is still occluded, the Task 1 fix is incomplete — revisit before proceeding. If the backdrop is transparent/black instead of sky-blue, the Task 2 `ColorRect` isn't covering — revisit.

---

## Task 7: Blind prediction via fresh subagents (operational)

**Files (git-ignored output):** `dataset/eval/`, `dataset/eval_mapping.json`, `dataset/predictions/img_NN.pred.json`

- [ ] **Step 1: Stage anonymized images**

```bash
cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar"
python3 tools/vlm_spike.py stage --src dataset --out dataset/eval --seed 7
mkdir -p dataset/predictions
```
Expected: `staged 12 images -> dataset/eval  (mapping: dataset/eval_mapping.json)`. Confirm `dataset/eval/` contains ONLY `img_NN.png` (no JSON).

- [ ] **Step 2: Dispatch one fresh subagent per staged image**

For each `dataset/eval/img_NN.png` (NN = 00..11), dispatch a `general-purpose` Agent with EXACTLY this prompt (substitute the path). Do NOT reveal the mapping or mention `levelNNN`. Run several in parallel.

```
You are analyzing a screenshot of a 2D side-scrolling platformer level. Read the
image at dataset/eval/img_NN.png and output a JSON description of it. Read ONLY
that one image file — do not list or open any other file.

The level is a grid of tiles, each tile 48x48 pixels. Compute:
  width_tiles  = image_width_px  / 48
  height_tiles = image_height_px / 48
Coordinates are (col, row): col 0 = leftmost tile, row 0 = topmost tile. An
object's position is the tile its base occupies.

What to identify:
- terrain_shapes: the solid green-topped ground/platform bars the character
  stands on. Express each as {"type":"floor_bar","row":R,"col_start":A,"col_end":B}
  where R is the row of the bar's TOP surface and A..B the columns it spans.
  One entry per contiguous horizontal bar (including raised floating platforms).
- props: scenery sprites. Each {"type":T,"col":C,"row":R} where T is one of:
  tree, bush, flower1, flower2, flower3, stone1, stone3, tall1, tall2, grassup,
  chopped, trunk. Pick the closest type.
- enemies: the small turtle/creature sprites. Each {"col":C,"row":R}.
- player_spawn: the tile of the knight character. {"col":C,"row":R}.
- save_door: the door near the start (left). exit_door: the door near the end
  (right). Each {"col":C,"row":R,"target_scene":""}. If a door is not visible,
  omit that key.
- waterline_row: the row where the water surface begins (near the bottom).

Output ONLY a single JSON object with keys: name (use "img_NN"), biome
("GrassLand"), width_tiles, height_tiles, waterline_row, player_spawn,
terrain_shapes, props, enemies, save_door, exit_door. No prose, no markdown
fences.
```

Save each subagent's returned text verbatim to `dataset/predictions/img_NN.pred.json`. (The scorer's `load_pred` tolerates ```json fences if any slip through.)

- [ ] **Step 2b: Sanity-check coverage**

Run: `cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar" && ls dataset/predictions/*.pred.json | wc -l`
Expected: `12`. If fewer, re-dispatch the missing `img_NN`.

---

## Task 8: Score + write findings (operational + doc)

**Files:**
- Create: `docs/superpowers/specs/2026-06-28-vlm-screenshot-spike-findings.md`

- [ ] **Step 1: Run the scorer**

Run: `cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar" && python3 tools/vlm_spike.py score`
Expected: a per-level table, an `AGGREGATE (n=12)` block, and `wrote dataset/predictions/scores.json`.

- [ ] **Step 2: Spot-check 2 predictions against their images**

Use `dataset/eval_mapping.json` to find two `img_NN → levelNNN`. Read each `img_NN.png` and compare its `.pred.json` to `dataset/levelNNN.json` by eye. Note concrete failure modes (e.g. "merged adjacent bars", "off-by-one row", "missed exit door", "hallucinated prop", "wrong prop type"). These become the taxonomy.

- [ ] **Step 3: Write the findings doc**

Create `docs/superpowers/specs/2026-06-28-vlm-screenshot-spike-findings.md` with:
- The aggregate metrics table (paste from the scorer output).
- Failure taxonomy: 3-6 concrete, observed failure modes with examples.
- Go/no-go verdict against the spec's bands (terrain IoU ≳0.7 + objects within ~2 tiles → proceed to B; IoU ≲0.4 or structural failure → fix prompt/representation first; middle → iterate prompt once, re-judge).
- If middle-band: one concrete prompt tweak to try, then re-run Tasks 7–8 once.
- Recommendation for Sub-project B (stylization) given the result.

- [ ] **Step 4: Commit the findings**

```bash
cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar"
git add docs/superpowers/specs/2026-06-28-vlm-screenshot-spike-findings.md
git commit -m "docs: VLM screenshot spike findings + go/no-go for stylization

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Self-Review (plan vs spec)

- **Spec coverage:** legibility fixes → Tasks 1–2; anonymized blind prediction → Tasks 5(stage)/7; scorer (terrain IoU, object matching, doors-separate, dims) → Tasks 3–5; sample ~12 → Task 6; findings + go/no-go → Task 8. ✔ All spec sections mapped.
- **Out-of-scope guard:** no stylization, no API script, no model training present. ✔
- **Anti-peeking:** staging writes images-only into `dataset/eval/`; mapping written to a sibling path outside it; subagent prompt forbids reading other files. ✔
- **Type consistency:** `terrain_cells`/`terrain_scores`/`match_points`/`score_level`/`stage`/`score_all`/`load_pred`/`_selfcheck` names match across tasks and tests; scorer keys (`iou`, `recall_row_tol`, `spawn_dist`, `exit_door.hit`) used consistently in `score_all`. ✔
- **Risk:** capture display dependency is called out as a hard stop in Task 6 Step 2 (no silent fallback). ✔
