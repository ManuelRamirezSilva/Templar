# Dataset Capture (Sub-project A) Implementation Plan

> **⚠️ Superseded schema (2026-06-30):** terrain is now a **surface / heightmap
> target** — `terrain_shapes` entries carry only a walkable top edge (`ground` /
> `platform`), never filled rectangles (`solid_block` / `row_start,row_end`), and
> props are no longer a prediction target. This dated plan is kept as a historical
> record; the current schema lives in `docs/environment/level_tscn_format.md` §7,
> and the full dataset now builds via `tools/build_full_dataset.py`.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Produce a `dataset/` folder of paired `(whole-level screenshot.png, ground-truth level.json)` from procedurally- and agent-generated Godot levels.

**Architecture:** A seeded Python generator emits valid level JSON specs (gaps/heights bounded by the player's real jump physics so levels are traversable). The existing `tscn_from_json.py` converts each to a `.tscn`. A Godot script renders each level into a `SubViewport` sized to the level's exact pixel dimensions — gameplay camera disabled, entities frozen — and saves one PNG per level next to its JSON.

**Tech Stack:** Python 3 stdlib only (`json`, `random`, `argparse`, `glob`); Godot 4 GDScript. Tests are plain-`python3` assert scripts (the repo has no test framework — don't add one).

---

## File structure

| File | Responsibility |
|---|---|
| `tools/gen_levels.py` (new) | Procedural level-spec generator + jump-reach helpers + CLI |
| `tools/test_gen_levels.py` (new) | Assert-based checks for reach helpers and generated specs |
| `tools/build_dataset.py` (new) | Batch-convert `dataset/levels/*.json` → `scenes/_dataset/*.tscn` (validation gate) |
| `tools/test_build_dataset.py` (new) | Assert-based check that generated specs all convert |
| `tools/capture_levels.gd` (new) | Whole-level SubViewport render → PNG + co-located JSON |
| `tools/capture.tscn` (new) | One-node scene that runs the capture script |
| `tools/README.md` (new) | 3-command pipeline + agent-authored-level procedure |
| `.gitignore` (new) | Ignore `__pycache__/`, `scenes/_dataset/`, regenerable `dataset/` |

All Python tools live in `tools/` and import siblings via `sys.path.insert(0, dir-of-this-file)`.

---

## Task 1: Jump-reach helpers

**Files:**
- Create: `tools/gen_levels.py`
- Test: `tools/test_gen_levels.py`

- [ ] **Step 1: Write the failing test**

Create `tools/test_gen_levels.py`:

```python
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen_levels import max_jump_distance_tiles, is_gap_jumpable, MAX_GAP_TILES


def test_jump_distance_matches_physics():
    # SPEED 330, |JUMP_VELOCITY| 560, GRAVITY 1400 -> airtime 0.8s -> 264px -> 5.5 tiles
    d = max_jump_distance_tiles()
    assert 5.0 < d < 6.0, d


def test_gap_jumpable_boundary():
    assert is_gap_jumpable(MAX_GAP_TILES)
    assert not is_gap_jumpable(MAX_GAP_TILES + 10)


if __name__ == "__main__":
    for _name, _fn in sorted(globals().items()):
        if _name.startswith("test_") and callable(_fn):
            _fn(); print("ok", _name)
    print("ALL PASS")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 tools/test_gen_levels.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'gen_levels'`

- [ ] **Step 3: Write minimal implementation**

Create `tools/gen_levels.py`:

```python
#!/usr/bin/env python3
"""Procedurally generate valid Templar level JSON specs for the VLM dataset.

Gaps and platform heights are bounded by the player's real jump physics
(scripts/player.gd) so generated levels are actually traversable.
"""
import os
import json
import random
import argparse

# --- player physics, mirrored from scripts/player.gd ---
TILE = 48
SPEED = 330.0
JUMP_VELOCITY = 560.0      # magnitude
GRAVITY = 1400.0


def max_jump_distance_tiles() -> float:
    """Horizontal distance a single ground jump covers, in tiles."""
    airtime = 2.0 * JUMP_VELOCITY / GRAVITY   # up + down
    return SPEED * airtime / TILE             # ~5.5


def max_jump_height_tiles() -> float:
    """Apex height of a single jump, in tiles."""
    return (JUMP_VELOCITY ** 2) / (2.0 * GRAVITY) / TILE   # ~2.33


# Conservative integer budgets. Gaps use the single-jump bound (minus a tile of
# takeoff/landing margin). Platform rise uses the double-jump bound (the player
# has MAX_AIR_JUMPS = 1), so vertical layouts have some variety while staying
# reachable.
MAX_GAP_TILES = int(max_jump_distance_tiles()) - 1          # 4
MAX_RISE_TILES = int(2 * max_jump_height_tiles())           # 4


def is_gap_jumpable(gap_tiles: int) -> bool:
    return gap_tiles <= MAX_GAP_TILES
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 tools/test_gen_levels.py`
Expected: `ok test_gap_jumpable_boundary` / `ok test_jump_distance_matches_physics` / `ALL PASS`

- [ ] **Step 5: Commit**

```bash
git add tools/gen_levels.py tools/test_gen_levels.py
git commit -m "feat: jump-reach helpers for level generation"
```

---

## Task 2: Level generator

**Files:**
- Modify: `tools/gen_levels.py` (add generator + CLI)
- Modify: `tools/test_gen_levels.py` (add generator tests)

- [ ] **Step 1: Write the failing tests**

Add to `tools/test_gen_levels.py` (above the `__main__` block), and add `generate_level` to the import from `gen_levels`, plus a `build_tscn` import:

```python
import random
from gen_levels import generate_level
from tscn_from_json import build_tscn   # the existing converter is the validation oracle

REQUIRED_KEYS = (
    "name", "width_tiles", "height_tiles", "waterline_row",
    "player_spawn", "terrain_shapes", "props", "enemies",
    "save_door", "exit_door",
)


def test_generated_spec_has_required_keys():
    spec = generate_level(random.Random(0), 0)
    for k in REQUIRED_KEYS:
        assert k in spec, k


def test_generated_spec_converts():
    spec = generate_level(random.Random(0), 0)
    assert build_tscn(spec).startswith("[gd_scene"), "converter rejected generated spec"


def test_all_floor_gaps_are_jumpable():
    rng = random.Random(0)
    for i in range(50):
        spec = generate_level(rng, i)
        bars = sorted(
            (s for s in spec["terrain_shapes"] if s["type"] == "floor_bar"),
            key=lambda s: s["col_start"],
        )
        for a, b in zip(bars, bars[1:]):
            gap = b["col_start"] - a["col_end"] - 1
            assert is_gap_jumpable(gap), (i, gap)


def test_first_and_last_floor_reach_edges():
    spec = generate_level(random.Random(3), 0)
    bars = sorted(
        (s for s in spec["terrain_shapes"] if s["type"] == "floor_bar"),
        key=lambda s: s["col_start"],
    )
    assert bars[0]["col_start"] == 0
    assert bars[-1]["col_end"] == spec["width_tiles"] - 1
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 tools/test_gen_levels.py`
Expected: FAIL — `ImportError: cannot import name 'generate_level'`

- [ ] **Step 3: Write minimal implementation**

Add to `tools/gen_levels.py`:

```python
PROP_TYPES = [
    "tree", "bush", "flower1", "flower2", "flower3",
    "stone1", "stone3", "tall1", "tall2", "grassup", "chopped", "trunk",
]


def _floor_bars(rng, W, floor_row):
    """Left-to-right floor segments separated by jumpable gaps.
    First bar starts at col 0; last bar ends at col W-1 (ground under both doors)."""
    bars = []
    col = 0
    while col <= W - 1:
        remaining = (W - 1) - col
        seg_len = rng.randint(1, min(12, remaining + 1))
        end = col + seg_len - 1
        bars.append({"type": "floor_bar", "row": floor_row, "col_start": col, "col_end": end})
        if end >= W - 1:
            break
        col = end + 1 + rng.randint(1, MAX_GAP_TILES)
    # A trailing gap may have overshot the edge; close with a single-tile edge bar.
    # The remaining distance is < the random gap (<= MAX_GAP_TILES), so it stays jumpable.
    if bars[-1]["col_end"] < W - 1:
        gap = (W - 1) - bars[-1]["col_end"] - 1
        if gap <= 0:
            bars[-1]["col_end"] = W - 1
        else:
            bars.append({"type": "floor_bar", "row": floor_row,
                         "col_start": W - 1, "col_end": W - 1})
    return bars


def _platforms(rng, W, floor_row):
    out = []
    for _ in range(rng.randint(0, 4)):
        rise = rng.randint(2, MAX_RISE_TILES)
        prow = floor_row - rise
        if prow < 1:
            continue
        start = rng.randint(0, max(0, W - 6))
        end = min(start + rng.randint(2, 6) - 1, W - 1)
        out.append({"type": "floating_platform", "row": prow,
                    "col_start": start, "col_end": end})
    return out


def generate_level(rng, index):
    W = rng.randint(40, 100)
    H = rng.randint(18, 28)
    waterline_row = H - 1
    floor_row = H - 4
    surface_row = floor_row - 1          # where standing things sit

    bars = _floor_bars(rng, W, floor_row)
    first, last = bars[0], bars[-1]

    def on_bar(bar):
        return rng.randint(bar["col_start"], bar["col_end"])

    props = [{"type": rng.choice(PROP_TYPES), "col": on_bar(rng.choice(bars)),
              "row": surface_row} for _ in range(rng.randint(2, 8))]
    enemies = [{"col": on_bar(rng.choice(bars)), "row": surface_row}
               for _ in range(rng.randint(1, 5))]

    save_col = min(first["col_end"], first["col_start"] + 1)
    exit_col = last["col_end"] if last["col_start"] == last["col_end"] else last["col_end"] - 1

    return {
        "name": "level%03d" % index,
        "biome": "GrassLand",
        "width_tiles": W,
        "height_tiles": H,
        "waterline_row": waterline_row,
        "player_spawn": {"col": min(first["col_end"], 2), "row": surface_row},
        "terrain_shapes": bars + _platforms(rng, W, floor_row),
        "props": props,
        "enemies": enemies,
        "save_door": {"col": save_col, "row": surface_row, "target_scene": ""},
        "exit_door": {"col": exit_col, "row": surface_row, "target_scene": ""},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default="dataset/levels")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    rng = random.Random(args.seed)
    for i in range(args.n):
        spec = generate_level(rng, i)
        with open(os.path.join(args.out, "level%03d.json" % i), "w") as f:
            json.dump(spec, f, indent=2)
    print("wrote %d levels to %s" % (args.n, args.out))


if __name__ == "__main__":
    # self-check the reach budget on every run, then generate
    assert is_gap_jumpable(MAX_GAP_TILES)
    assert not is_gap_jumpable(MAX_GAP_TILES + 10)
    main()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 tools/test_gen_levels.py`
Expected: all `ok test_*` lines then `ALL PASS`

- [ ] **Step 5: Smoke-test the CLI**

Run: `python3 tools/gen_levels.py --n 5 --seed 1 --out /tmp/lv && ls /tmp/lv`
Expected: `wrote 5 levels to /tmp/lv` and files `level000.json`…`level004.json`

- [ ] **Step 6: Commit**

```bash
git add tools/gen_levels.py tools/test_gen_levels.py
git commit -m "feat: procedural level generator with jumpable geometry"
```

---

## Task 3: Batch convert + validation gate

**Files:**
- Create: `tools/build_dataset.py`
- Test: `tools/test_build_dataset.py`

- [ ] **Step 1: Write the failing test**

Create `tools/test_build_dataset.py`:

```python
import os, sys, json, tempfile, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen_levels import generate_level
from build_dataset import build_dataset


def test_all_generated_specs_convert():
    root = tempfile.mkdtemp()
    levels = os.path.join(root, "levels")
    out = os.path.join(root, "tscn")
    os.makedirs(levels)
    rng = random.Random(7)
    for i in range(5):
        with open(os.path.join(levels, "level%03d.json" % i), "w") as f:
            json.dump(generate_level(rng, i), f)
    ok, failed = build_dataset(levels, out)
    assert ok == 5, (ok, failed)
    assert len([n for n in os.listdir(out) if n.endswith(".tscn")]) == 5


if __name__ == "__main__":
    test_all_generated_specs_convert()
    print("ALL PASS")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 tools/test_build_dataset.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'build_dataset'`

- [ ] **Step 3: Write minimal implementation**

Create `tools/build_dataset.py`:

```python
#!/usr/bin/env python3
"""Convert every dataset/levels/*.json into scenes/_dataset/<name>.tscn.

A spec the converter rejects is logged and skipped — this is the validation
gate for both procedural and agent-authored levels.
"""
import os
import sys
import json
import glob

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tscn_from_json import build_tscn


def build_dataset(levels_dir="dataset/levels", out_dir="scenes/_dataset"):
    os.makedirs(out_dir, exist_ok=True)
    ok = 0
    failed = []
    for path in sorted(glob.glob(os.path.join(levels_dir, "*.json"))):
        with open(path) as f:
            spec = json.load(f)
        try:
            tscn = build_tscn(spec)
        except Exception as exc:                      # malformed spec -> skip
            failed.append((path, repr(exc)))
            continue
        name = spec.get("name") or os.path.splitext(os.path.basename(path))[0]
        with open(os.path.join(out_dir, name + ".tscn"), "w") as f:
            f.write(tscn)
        ok += 1
    print("converted %d, failed %d" % (ok, len(failed)))
    for path, exc in failed:
        print("  FAIL", path, exc)
    return ok, failed


if __name__ == "__main__":
    build_dataset()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 tools/test_build_dataset.py`
Expected: `converted 5, failed 0` then `ALL PASS`

- [ ] **Step 5: Commit**

```bash
git add tools/build_dataset.py tools/test_build_dataset.py
git commit -m "feat: batch JSON->tscn conversion with validation gate"
```

---

## Task 4: Whole-level capture

Rendering can't be unit-tested without the engine, so this task ends in a **manual** verification step, not an assert.

**Files:**
- Create: `tools/capture_levels.gd`
- Create: `tools/capture.tscn`

- [ ] **Step 1: Write the capture script**

Create `tools/capture_levels.gd`:

```gdscript
# Renders every scenes/_dataset/*.tscn to a whole-level PNG in dataset/.
# Run with:  godot --path . res://tools/capture.tscn   (windowed, NOT --headless)
extends Node

const TILE := 48
const LEVELS_JSON_DIR := "res://dataset/levels"
const TSCN_DIR := "res://scenes/_dataset"
const OUT_DIR := "res://dataset"


func _ready() -> void:
	await _capture_all()
	get_tree().quit()


func _capture_all() -> void:
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(OUT_DIR))
	var dir := DirAccess.open(LEVELS_JSON_DIR)
	if dir == null:
		push_error("no levels dir: " + LEVELS_JSON_DIR)
		return
	var names := []
	for f in dir.get_files():
		if f.ends_with(".json"):
			names.append(f.get_basename())
	names.sort()
	for name in names:
		await _capture_one(name)
		print("captured ", name)


func _capture_one(name: String) -> void:
	var spec = JSON.parse_string(
		FileAccess.get_file_as_string("%s/%s.json" % [LEVELS_JSON_DIR, name]))
	if spec == null:
		push_error("bad json: " + name)
		return

	var scene: PackedScene = load("%s/%s.tscn" % [TSCN_DIR, name])
	if scene == null:
		push_error("missing tscn: " + name)
		return

	var vp := SubViewport.new()
	vp.size = Vector2i(int(spec["width_tiles"]) * TILE, int(spec["height_tiles"]) * TILE)
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	var level := scene.instantiate()
	vp.add_child(level)
	add_child(vp)

	# freeze entities at authored positions; drop the gameplay camera so the
	# viewport renders from world origin and covers the whole level
	level.process_mode = Node.PROCESS_MODE_DISABLED
	var cam := level.get_node_or_null("Player/Camera2D")
	if cam:
		cam.enabled = false
	var hud := level.get_node_or_null("Player/HUD")
	if hud:
		hud.visible = false

	await RenderingServer.frame_post_draw
	await RenderingServer.frame_post_draw

	var img := vp.get_texture().get_image()
	img.save_png("%s/%s.png" % [ProjectSettings.globalize_path(OUT_DIR), name])

	# co-locate the ground-truth JSON next to the PNG
	var gt := FileAccess.get_file_as_string("%s/%s.json" % [LEVELS_JSON_DIR, name])
	var out := FileAccess.open("%s/%s.json" % [OUT_DIR, name], FileAccess.WRITE)
	out.store_string(gt)
	out.close()

	vp.queue_free()
```

- [ ] **Step 2: Write the capture scene**

Create `tools/capture.tscn`:

```
[gd_scene load_steps=2 format=3]

[ext_resource type="Script" path="res://tools/capture_levels.gd" id="1"]

[node name="Capture" type="Node"]
script = ExtResource("1")
```

- [ ] **Step 3: Generate a tiny dataset and convert it**

Run:
```bash
python3 tools/gen_levels.py --n 3 --seed 1 --out dataset/levels
python3 tools/build_dataset.py
```
Expected: `wrote 3 levels` then `converted 3, failed 0`, and `scenes/_dataset/level000.tscn`…`level002.tscn` exist.

- [ ] **Step 4: Run the capture (manual verification)**

Run: `godot --path . res://tools/capture.tscn`
(If `godot` isn't on PATH, use the absolute path to the Godot 4 binary. Do **not** add `--headless` — it has no renderer and PNGs come out blank/transparent.)

Expected: console prints `captured level000`…`level002`, then Godot quits. Verify:
- `dataset/level000.png`, `dataset/level001.png`, `dataset/level002.png` exist.
- Each `dataset/levelNNN.json` exists next to its PNG.
- Open one PNG: the **entire** level is visible top-to-bottom — terrain, props, enemies, both doors, and the player at spawn. No follow-camera cropping.

If the gameplay camera still crops the view, change `cam.enabled = false` to `cam.queue_free()` in `_capture_one` and re-run.

- [ ] **Step 5: Commit**

```bash
git add tools/capture_levels.gd tools/capture.tscn
git commit -m "feat: whole-level screenshot capture via SubViewport"
```

---

## Task 5: Ignore generated artifacts + README + cleanup

**Files:**
- Create: `.gitignore`
- Create: `tools/README.md`
- Modify: tracked `tools/__pycache__/` (untrack)

- [ ] **Step 1: Write `.gitignore`**

Create `.gitignore` at repo root:

```gitignore
# Python
__pycache__/
*.pyc

# Generated dataset intermediates and outputs (regenerable from gen_levels seed)
scenes/_dataset/
dataset/

# Godot editor cache
.godot/
```

- [ ] **Step 2: Untrack the committed bytecode**

Run:
```bash
git rm -r --cached tools/__pycache__
```
Expected: removes `tools/__pycache__/*.pyc` from the index (files stay on disk).

- [ ] **Step 3: Write `tools/README.md`**

Create `tools/README.md`:

```markdown
# Level dataset pipeline (Sub-project A)

Produces paired `(whole-level screenshot, ground-truth JSON)` for the
sketch → VLM → JSON work.

## Run the whole pipeline

```bash
# 1. generate N valid levels (deterministic for a given seed)
python3 tools/gen_levels.py --n 200 --seed 42 --out dataset/levels

# 2. convert each spec to a .tscn (rejects malformed specs)
python3 tools/build_dataset.py

# 3. render each level to a full PNG  (windowed, NOT --headless)
godot --path . res://tools/capture.tscn
```

Output: `dataset/levelNNN.png` + `dataset/levelNNN.json` pairs.
`dataset/` is git-ignored — it is fully reproducible from the seed.

## Adding hand-designed (agent-authored) levels

For realistic design variety alongside the procedural bulk, have an agent
author level specs using `docs/environment/level_tscn_format.md` (section 7
schema) and `docs/environment/level_design_patterns.md`. Save each as
`dataset/levels/levelNNN.json`. They go through the same steps 2–3 and are
validated by the converter.

## Tests

```bash
python3 tools/test_gen_levels.py
python3 tools/test_build_dataset.py
```
```

- [ ] **Step 4: Commit**

```bash
git add .gitignore tools/README.md
git commit -m "chore: ignore generated artifacts, untrack bytecode, document pipeline"
```

---

## Out of scope (do not build here)

- Stylization (screenshot → sketch) — Sub-project B.
- VLM inference and eval metrics — Sub-project C.
- Image slicing for very wide levels — only if extreme aspect ratio hurts the VLM.
- `project.godot` `main_scene` is currently `level4` (leftover). Leave it to the user — not part of this pipeline.

## Self-review notes

- Spec coverage: generator (T1–2), playability + self-check (T1–2), agent-authored procedure (T5 README), batch convert/validate (T3), capture (T4), output layout (T2/T4), gitignore + loose ends (T5). All spec sections covered.
- `build_tscn` required keys (`width_tiles`, `waterline_row`, `player_spawn`, `save_door`, `exit_door`) are all emitted by `generate_level`; `height_tiles` is included for the capture step even though the converter ignores it.
- Names consistent across tasks: `generate_level`, `build_dataset`, `is_gap_jumpable`, `MAX_GAP_TILES`, node paths `Player/Camera2D` / `Player/HUD`.
