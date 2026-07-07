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
dataset/sketches/levelNNN[_vK].png  sketches (B); K = variant
dataset/sketch_pairs.jsonl          {"image","label"} index for the trainer
dataset/tscn/levelNNN.tscn          only with --tscn (for the screenshot eval)
dataset/manifest.json               params + counts + schema_version
```

Specs and sketches live in separate folders, and the JSON is never duplicated.
Each sketch's label is its spec: `sketches/levelNNN_vK.png` maps back to
`levels/levelNNN.json` via the pairs index (variant suffix stripped).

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
# every dataset/levels/*.json -> dataset/sketches/levelNNN[_vK].png (no JSON copy),
# 3 variants each — EACH VARIANT A DIFFERENT STYLE. Reproducible for a given --seed.
# (--out defaults to rendering in place beside the specs if omitted.)
python3 tools/render_sketch.py batch --src dataset/levels --out dataset/sketches \
    --variants 3 --seed 7 --style-manifest dataset/sketch_styles.json

python3 tools/render_sketch.py one dataset/levels/level000.json out.png   # single
python3 tools/render_sketch.py one ... --mono                             # force pencil-only
```

Sketches are rendered straight from the JSON at the abstraction a person draws at,
matching the user-drawing distribution far better than edge-detecting a screenshot
would. Each render samples a **`Style`** (a "style bank"): per-element glyph
choices (ground hatch/outline/scribble, platform rect/round/shelf/hatch, enemy
eyes/spiky/triangle/squiggle, coin/chest/door/water/start-marker variants), pen
width, line wobbliness, stroke passes, and colour-vs-monochrome with jittered
colours. **Content is identical across styles** (it's pinned to the JSON), so the
K variants of a level give the same label in K different hand styles — the
multi-style augmentation that drives style-invariance (the shared JSON target is
the supervision pulling them together). `--style-manifest` records the style id
per image (a domain label) for downstream style-invariance training. Style bank
and primitives live in `render_sketch.py`.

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

## Fine-tune data (chat SFT + splits) — `make_sft_data.py`

Turn `dataset/` into chat-format JSONL for Qwen2.5-VL SFT (ms-swift /
LLaMA-Factory `{"messages":[...], "images":[...]}`), split by level:

```bash
python3 tools/make_sft_data.py --data dataset --out dataset/sft \
    --holdout-style mono            # needs dataset/sketch_styles.json
```

Emits `dataset/sft/{train,val,test}.jsonl` (+ `test_style.jsonl` when a style is
held out) and `split_summary.json`. Each record fuses the sketch (user turn), the
instruction with this level's grid size (W/H supplied, as at inference), and the
compact **canonical** level JSON (assistant turn = the loss target). Splits are
**by level** so a level's style-variants never leak across train/val/test;
`--holdout-style <substr>` pulls those sketches out of train/val into
`test_style.jsonl` to measure style generalization (train never sees that style).
Point the trainer at `train.jsonl`/`val.jsonl`; evaluate predictions with
`vlm_spike.py score`.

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

## Sketch server (draw on a tablet → playable level)

1. Serve the fine-tuned model with an OpenAI-compatible endpoint, e.g.
   `swift deploy --model <checkpoint>` or `vllm serve <checkpoint>` (default
   `http://127.0.0.1:8000/v1`).
2. `python3 tools/sketch_server.py --vlm-model <served-model-name>`
3. On the tablet (same Wi-Fi): open `http://<pc-ip>:8080`, draw using the
   legend colors (black terrain, green start, red enemy, gold coin, brown
   chest, teal save door, blue exit door/water), pick a biome from the
   dropdown (applied after the VLM — never drawn into the sketch).

Two authoring flows on the page:

- **Community** — hit **Build level**. One drawing becomes
  `scenes/community_NNN.tscn`; the game's **Community** chip plays these
  newest-first.
- **Create** — hit **Add to creation** for each level you draw (choosing its
  biome first). Each becomes `scenes/create_NNN.tscn` and appears as a card in
  the strip below the canvas. **Drag the cards** (or use the ◀ ▶ ✕ buttons) to
  order/remove them, then **Save creation** — this writes `scenes/creation.json`,
  the ordered playlist the game's **Create** chip plays in that exact order (exit
  doors chain through it). Reordering only rewrites the manifest; the `.tscn`
  files stay put.

Every submission is kept as `dataset/inbox/{community,create}_NNN.png` (+ the
predicted `.json`) — failed generations included — so real sketches accumulate as
future training data.
