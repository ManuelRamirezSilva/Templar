# Level dataset pipeline (Sub-projects A & B)

Produces the paired data for the sketch → VLM → JSON work. Two pairing sources:
- **A — screenshots:** `(whole-level screenshot, ground-truth JSON)` (Godot render).
- **B — sketches:** `(hand-drawn-style sketch, ground-truth JSON)` rendered
  directly from the JSON (`render_sketch.py`) — this is the **training** input for
  the fine-tuned VLM; the screenshots are kept for the screenshot→JSON eval.

## Build the whole training dataset (one command)

```bash
# gen specs -> render sketch/label pairs (+ .tscn for the screenshot eval branch).
# Deterministic for a given --seed: (n, variants, seed) reproduces it exactly.
python3 tools/build_full_dataset.py --n 2000 --variants 3 --seed 42 --tscn
```

Output under `dataset/` (git-ignored, reproducible from the seed):

```
dataset/levels/levelNNN.json        ground-truth specs
dataset/sketches/<tag>.png + .json  training pairs (B); <tag> = levelNNN[_vK]
dataset/sketch_pairs.jsonl          {"image","label"} index for the trainer
dataset/tscn/levelNNN.tscn          only with --tscn (for the screenshot eval)
dataset/manifest.json               params + counts + schema_version
```

The Godot **screenshot capture** (Sub-project A, for the screenshot→JSON eval) is
a separate engine step — render the `.tscn`s with `capture.tscn` (below). The
sketch pairs need no engine.

### Or run the stages individually

```bash
python3 tools/gen_levels.py --n 200 --seed 42 --out dataset/levels   # 1. specs
python3 tools/build_dataset.py                                       # 2. -> .tscn
godot --path . res://tools/capture.tscn                              # 3. -> PNG (windowed, NOT --headless)
```

Generated levels are **16:9** (matching the user's drawing canvas) with
varied-height ground and floating platforms, and **no decorative props** (props
are added downstream with the background). Terrain is a **surface / heightmap
target**: each `terrain_shapes` entry carries only its walkable top edge
(`ground` / `platform`) and the converter reconstructs the filled volume — so the
VLM predicts the surface profile it reads well, not the exact filled extent.

## Render hand-drawn sketches (Sub-project B)

```bash
# every dataset/levels/*.json -> dataset/sketches/<name>.png + co-located .json,
# 3 jittered variants each (augmentation), reproducible for a given --seed
python3 tools/render_sketch.py batch --src dataset/levels --out dataset/sketches \
    --variants 3 --seed 7 --size 1024x576

python3 tools/render_sketch.py one dataset/levels/level000.json out.png   # single
python3 tools/render_sketch.py one ... --mono                             # pencil-only
```

Sketches are rendered straight from the JSON at the abstraction a person draws at
(rough platform boxes, hatched ground baselines, an "S" for spawn, simple
enemy/coin/chest icons, colour-coded doors, a wavy waterline) with jittered
multi-pass strokes — matching the user-drawing distribution far better than
edge-detecting a screenshot would. Colour legend and primitives live in
`render_sketch.py`.

If Godot is installed as a Flatpak, step 3 is:

```bash
flatpak run org.godotengine.Godot --path "$(pwd)" res://tools/capture.tscn
```

## Eval (image → JSON) — `vlm_spike.py`

Blind-prediction eval, schema-aligned to the surface terrain target. Works on any
staged `level*.png` (Godot screenshots or rendered sketches):

```bash
python3 tools/vlm_spike.py stage --src dataset --out dataset/eval --seed 7
# per image, print the prompt (W,H supplied — never inferred by the model):
python3 tools/vlm_spike.py prompt --img img_00.png --w 34 --h 19 \
    --out dataset/predictions/img_00.pred.json
# dispatch a predictor per image -> dataset/predictions/img_NN.pred.json, then:
python3 tools/vlm_spike.py score
```

Terrain is scored on the **surface (top-edge) profile** the model predicts, not a
reconstructed filled volume. Scored fields: terrain (IoU + ±1-row recall), spawn,
enemies, items (coin/chest), doors, dims/waterline. Props are no longer scored
(the schema/target has none). The canonical prompt lives in `vlm_spike.py`
(`PREDICT_PROMPT`) so it can't drift from the schema.

## Adding hand-designed (agent-authored) levels

For realistic design variety alongside the procedural bulk, have an agent
author level specs using `docs/environment/level_tscn_format.md` (section 7
schema) and `docs/environment/level_design_patterns.md`. Save each as
`dataset/levels/levelNNN.json`. They go through the same steps 2–3 and are
validated by the converter.

## Tests

```bash
python3 -m pytest tools/        # gen_levels, converter, build, vlm_spike, render_sketch
```
