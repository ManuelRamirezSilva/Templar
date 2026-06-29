# Sub-project A — Dataset Capture — Design

**Date:** 2026-06-28
**Status:** Approved design, pre-implementation

## Context

The larger goal is a pipeline that turns a hand-drawn level sketch into a playable
Godot level:

```
sketch → VLM → level.json → tscn_from_json.py → level.tscn
```

The last two stages already exist (`tools/tscn_from_json.py`, committed in 38e8c9b).
This spec covers **Sub-project A only**: producing the raw training/eval dataset of
paired `(whole-level screenshot, ground-truth JSON)`. It is the foundation for the
later sub-projects:

- **B — Stylization:** screenshot → hand-drawn-sketch image.
- **C — VLM + eval:** sketch → JSON inference, plus metrics against ground truth.

A is scoped on its own because nothing downstream can happen without the
`(image, JSON)` pairs, and the whole-level camera capture is the named blocker.

## Goal

A `dataset/` folder of paired files: for each level, a native-resolution PNG showing
the entire level and the exact JSON spec it was built from. Levels come from a
**hybrid** source — bulk procedural generation plus a few agent-authored levels for
design variety.

## Architecture

```
tools/gen_levels.py      (NEW)   procedural JSON specs ──┐
agent-authored JSON      (procedure, ~5-10 by hand) ─────┤
                                                         ▼
                              dataset/levels/levelNNN.json   (ground truth)
                                                         │
                          tscn_from_json.py (EXISTS, batch wrapper)
                                                         ▼
                              scenes/_dataset/levelNNN.tscn
                                                         │
tools/capture_levels.gd  (NEW)   SubViewport render, camera off, 1 frame
                                                         ▼
                              dataset/levelNNN.png  +  dataset/levelNNN.json
```

Everything reuses the existing converter; no change to the game itself.

## Components

### 1. `tools/gen_levels.py` — procedural generator

CLI: `python3 tools/gen_levels.py --n 200 --seed 42 --out dataset/levels`

Emits N valid level specs matching the schema in
`docs/environment/level_tscn_format.md` (section 7). Randomizes within constraints
to cover the feature space the VLM must learn:

- `width_tiles` (≈40–100), `height_tiles` (≈18–28), `waterline_row` near the bottom.
- `player_spawn` on a floor tile.
- `terrain_shapes`: floor bars with gaps, floating platforms, solid blocks.
- `props`, `enemies`: random counts/types/positions on valid surfaces.
- `save_door` near the start, `exit_door` near the end.

**Playability constraint (the one non-trivial bit of logic).** Gaps between floor
bars and the height/distance to floating platforms are bounded by the player's
actual jump reach, derived from the constants in `scripts/player.gd`
(`SPEED = 330`, `JUMP_VELOCITY = -560`, `GRAVITY = 1400`):

- Max airtime `t = 2 * |JUMP_VELOCITY| / GRAVITY` → max horizontal jump distance
  `SPEED * t` (in world px), converted to tiles (÷48).
- Max jump height `JUMP_VELOCITY² / (2 * GRAVITY)` → tiles.

Generated gaps must be ≤ max jump distance and platforms ≤ max jump height above a
reachable surface. This keeps levels traversable rather than producing unplayable
geometry. With `MAX_AIR_JUMPS = 1` (double jump) the budget is generous; the
generator uses the single-jump bound as a conservative default so levels are
clearable even without the air jump.

**Determinism.** Seeded via Python `random.Random(seed)` so a `(n, seed)` pair
reproduces the exact dataset.

**Self-check** (ponytail rule — this is the non-trivial logic): a `__main__` /
`assert`-based check that a known-jumpable gap is accepted and a known-impossible
gap is rejected by the reachability helper.

### 2. Agent-authored levels — procedure, not code

Prompt an agent with the existing schema docs
(`docs/environment/level_tscn_format.md`, `level_design_patterns.md`) to author
~5–10 "designed" levels for realistic layout variety. Save the JSON into
`dataset/levels/` with the same `levelNNN.json` naming. They flow through the same
convert + capture path as procedural levels. No new code beyond the shared
validation step below.

### 3. Batch convert + validate

A thin wrapper (small addition to / loop around `tscn_from_json.py`) that:

- Reads every `dataset/levels/*.json`.
- Converts each to `scenes/_dataset/levelNNN.tscn`.
- Treats a conversion failure as a rejected spec (logged, skipped) — this is the
  validation gate for both procedural and agent-authored levels.

`scenes/_dataset/` is a scratch dir (gitignored) — the `.tscn` files are
intermediate; only the PNGs and JSON are the dataset.

### 4. `tools/capture_levels.gd` — whole-level capture

A standalone Godot scene + script run via:
`godot --path . res://tools/capture.tscn` (windowed, **not** `--headless` —
headless has no render device and PNGs come out blank).

Per level, in a single run looping over all `scenes/_dataset/*.tscn`:

1. Instance the level into a `SubViewport` sized exactly to
   `width_tiles*48 × height_tiles*48` (read from the paired JSON, or from the
   level's own node data).
2. Set the player's `Camera2D.enabled = false`. With no active Camera2D the
   SubViewport renders from world origin `(0,0)`, which — since level content spans
   `(0,0)`–`(W,H)` — covers the entire level.
3. Wait one frame (`await RenderingServer.frame_post_draw` or a process frame) so
   textures/first anim frame are drawn.
4. `subviewport.get_texture().get_image().save_png("dataset/levelNNN.png")`.
5. Copy the paired JSON to `dataset/levelNNN.json`.

Then `get_tree().quit()`.

**Known limit:** SubViewport / GPU texture max dimension (commonly 16384px). At the
capped `width_tiles ≤ 100`, max width is 4800px — well within range.

## Output layout

```
dataset/
  levels/
    level000.json        # ground-truth specs (generator/agent output, source of truth)
    level001.json
    ...
  level000.png           # whole-level screenshot   ┐ the paired
  level000.json          # co-located ground truth  ┘ training example
  level001.png
  level001.json
  ...
```

Co-locating the JSON next to the PNG keeps each example self-contained for the
downstream VLM/eval code; `dataset/levels/` is just the generator's working output.

## Defaults (confirmed with user)

1. **Capture includes everything** — player at spawn, enemies, doors, props — at
   frame 0. The VLM must predict these, so they must be visible.
2. **Native-resolution PNG**, one per level, no resize. Downstream resizes if needed.
3. **Capture from Godot**, not a Python re-rasterizer — faithful game art, no
   duplicated render logic.

## Out of scope (YAGNI)

- Stylization (Sub-project B), VLM inference and eval (Sub-project C).
- Image slicing for very wide levels — add only if extreme aspect ratio measurably
  hurts the VLM.
- Data augmentation (random anim frames, jitter, lighting) — easy to add later if
  the dataset is too clean.

## Testing

- `gen_levels.py`: self-check on the jump-reachability helper (one jumpable gap
  accepted, one impossible gap rejected) — the only non-trivial logic.
- Convert step: a generated dataset is considered valid only if every spec converts
  via `tscn_from_json.py` (existing converter is the oracle).
- Capture: manual verification on a handful of levels that the PNG shows the whole
  level top-to-bottom with entities visible (visual check; no automated assertion —
  rendering correctness is not unit-testable without the engine).

## Loose ends to fix alongside (from the prior review)

- Untrack `tools/__pycache__/` and add `__pycache__/` to `.gitignore`.
- Add `scenes/_dataset/` to `.gitignore`.
- Decide `project.godot` `main_scene` (currently `level4`, likely leftover).
