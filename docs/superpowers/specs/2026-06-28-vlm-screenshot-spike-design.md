# Sub-project C — VLM screenshot→JSON spike (design)

> **⚠️ Superseded schema (2026-06-30):** terrain is now a **surface / heightmap
> target** — `terrain_shapes` entries carry only a walkable top edge (`ground` /
> `platform`), never filled rectangles, and props are no longer a prediction
> target. Kept as a historical record; current schema in
> `docs/environment/level_tscn_format.md` §7 and prompt in `tools/vlm_spike.py`.

**Date:** 2026-06-28
**Status:** approved, pending implementation plan
**Depends on:** Sub-project A (dataset capture) — reuses `gen_levels.py`,
`build_dataset.py`, `capture_levels.gd`.

## Goal

Measure whether Claude vision can reconstruct a level's ground-truth JSON from a
**clean game screenshot**, and produce a failure taxonomy. This is a
**de-risking probe**, not a product: a cheap go/no-go signal for whether the
sketch→VLM→JSON pipeline (Sub-project B stylization) is worth building.

Logic: if the VLM cannot reconstruct JSON from a maximally-legible clean image,
hand-drawn sketches will be strictly harder — so learn that now, before
investing in stylization.

## Scope

**In:** clean-up of the captured images for legibility, prediction via fresh
subagents, a scorer, and a findings report with a go/no-go recommendation.

**Out:** any stylization / sketch generation (that is B), any change to the game
itself, training or fine-tuning a model, an Anthropic-API script (subagents
suffice for the spike; productionize later only if the path proves out).

## Inputs

The existing `(screenshot, ground-truth JSON)` pipeline from A, with two
legibility fixes applied first (see below). Ground-truth JSON is the generator's
simplified schema:

```json
{ "name", "biome", "width_tiles", "height_tiles", "waterline_row",
  "player_spawn": {"col","row"},
  "terrain_shapes": [{"type":"floor_bar","row","col_start","col_end"}],
  "props":    [{"type","col","row"}],
  "enemies":  [{"col","row"}],
  "save_door": {"col","row","target_scene"},
  "exit_door": {"col","row","target_scene"} }
```

Tile pitch in the screenshot is **48 px** (16 px source × 3× scale); a level is
`width_tiles × height_tiles` tiles.

## Legibility fixes (apply before the spike)

The spike tests the **clean best-case**. Two known issues from A would inject
noise or hide prediction targets, so we remove them at the root first:

1. **Strip the parallax background.** `capture_levels.gd`: hide the `Background`
   node (forest + clouds + sky parallax) before rendering and place a flat
   sky-blue `ColorRect` behind everything so the backdrop is a clean solid
   colour, not transparency. **Water stays** — `waterline_row` is a prediction
   target. The real parallax is re-added downstream at tscn-generation time, so
   nothing is lost.
2. **Keep prediction targets unoccluded.** `gen_levels.py`: exclude the spawn
   tile and both door tiles from prop placement. Then the knight (player start),
   the exit door (end door), and the enemies are never hidden behind a prop.
   Root-cause fix, cleaner than z-order tricks.

Re-generate ~12 specs, re-build tscns, re-capture. `DISPLAY=:1` is present so the
windowed Godot capture runs here directly (no xvfb needed).

## Prediction mechanism: fresh subagents

One fresh `Agent` per image. Each receives only the staged screenshot, the tile
pitch (48 px), the prop/object vocabulary, and the target JSON schema; it outputs
**only** JSON, saved as `dataset/predictions/img_NN.pred.json`.

**Anti-peeking is mandatory.** A fresh subagent told to predict for
`dataset/level000.png` could simply open the adjacent `level000.json` and copy
it, which would invalidate the experiment. Mitigation: stage **anonymized**
copies into `dataset/eval/img_NN.png` (shuffled names), in a directory that
contains *no* ground truth. A private `dataset/eval/mapping.json` (held by the
orchestrator, never shown to subagents) maps `img_NN → levelNNN`.

**Assumption (stated explicitly):** subagents are *given* the tile pitch (48 px)
and derive grid dimensions / waterline from the image. Grid resolution is a fixed
design parameter of the target representation, not part of the hard task — this
isolates the real test (reading geometry & objects) from pixel↔tile arithmetic.

## Scoring — `tools/vlm_spike.py` (stdlib only)

Subcommands: `stage` (anonymized staging + mapping) and `score`. The scorer
compares each `(pred, truth)` on a **canonical** representation so it is robust
to how the JSON is structured:

- **Terrain (primary):** rasterize `terrain_shapes` → set of solid `(col,row)`
  cells for both, compute **IoU + precision/recall**. (Rasterize all shape
  types; currently only `floor_bar` exists — extend if the generator adds more.)
- **Player spawn:** tile distance (L1).
- **Enemies / props:** greedy match within ±2 tiles → precision/recall + mean
  matched error; props additionally get type-accuracy on matched pairs.
- **Exit door (end door):** matched within tolerance → hit/miss + error.
  **Save door:** scored but flagged as co-located with spawn (low independent
  signal).
- **Dimensions:** `width_tiles` / `height_tiles` / `waterline_row` exact-match
  booleans.

Output: a per-level table + aggregate means to stdout, plus a small report.
Ships with a `__main__` self-check (identical pred ⇒ perfect scores; shifted
pred ⇒ degraded) so the scoring logic itself is verified.

## Sample size

~12 clean levels (procedural; include any hand-authored specs if present). Enough
for a defensible go/no-go read and a failure taxonomy; not a benchmark.

## Success criteria (for the spike)

The spike succeeds as an *experiment* when the scorer runs and yields a defensible
numeric read plus a qualitative failure taxonomy. Rough go/no-go bands for B:

- **Proceed to B:** terrain IoU ≳ 0.7 and objects (spawn, enemies, exit door)
  localized within ~2 tiles.
- **Fix prompt/representation before B:** terrain IoU ≲ 0.4 or systematic
  structural failure.
- **Iterate the prompt once, then re-judge:** middle band.

## Deliverables

- `gen_levels.py`, `capture_levels.gd` — legibility fixes.
- `tools/vlm_spike.py` — `stage` + `score`, with self-check.
- `dataset/eval/` (staged images + mapping) and `dataset/predictions/`
  (both under the git-ignored `dataset/`).
- `docs/superpowers/specs/2026-06-28-vlm-screenshot-spike-findings.md` —
  aggregate metrics, failure taxonomy, go/no-go recommendation.

## Deliberately not done

No stylization, no model training, no API script, no fixes beyond what makes the
prediction targets legible. The probe is intentionally minimal.

## Risks

- **Display flakiness:** capture depends on `DISPLAY=:1`; if rendering fails,
  surface immediately rather than silently falling back.
- **Small N:** ~12 levels gives direction, not precision; the findings state this.
- **Prompt sensitivity:** a poor first prompt can understate true capability; the
  middle-band rule allows one prompt iteration before judging.
