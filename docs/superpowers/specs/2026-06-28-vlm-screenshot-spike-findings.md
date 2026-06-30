# Sub-project C — VLM screenshot→JSON spike (findings)

> **⚠️ Schema changed after these runs (2026-06-30):** every metric here was
> measured against the old terrain representation (filled `solid_block`
> rectangles, props as a target). Acting on this doc's own recommendation, terrain
> became a **surface / heightmap target** — `terrain_shapes` carry only a walkable
> top edge (`ground` / `platform`) and the eval now scores the surface profile,
> not reconstructed volume (`tools/vlm_spike.py` `terrain_cells`). The strict-IoU
> numbers below are therefore not comparable to the current surface-scored eval;
> the structural conclusions still hold. Current schema:
> `docs/environment/level_tscn_format.md` §7.

**Date:** 2026-06-28
**Spec:** `2026-06-28-vlm-screenshot-spike-design.md`
**Plan:** `../plans/2026-06-28-vlm-screenshot-spike.md`
**Model under test (the "VLM"):** Claude Sonnet (vision), 12 fresh blind subagents.
**Sample:** 12 procedural GrassLand levels, clean (no-parallax) captures,
prediction targets unoccluded. Anonymized so predictors could not see ground truth.

## Headline

**The screenshot → JSON path works.** On 8 of 12 levels the VLM reconstructs the
terrain almost perfectly (IoU ≥ 0.91, usually exactly 1.0) and localizes the
player start, exit door, and enemies within ~1–2 tiles. The middling *aggregate*
(terrain IoU 0.65) is dragged down almost entirely by a single, **fixable** prompt
artifact, not by any perceptual limit.

## Aggregate metrics (n=12)

| Metric | Value |
|---|---|
| terrain IoU (strict cell) | **0.652** |
| terrain recall (±1 row tolerant) | 0.665 |
| player-spawn mean error (tiles) | 3.33 |
| enemy recall / precision | 0.643 / 0.706 |
| prop recall | 0.389 |
| prop type-accuracy | 0.326 |
| exit-door hit rate (≤2 tiles) | 0.667 |
| waterline-row exact | 0.667 |
| width&height exact | 0.750 |

Per-level terrain IoU is **bimodal**: `{1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 0.91, 0.91}`
on 8 levels vs `{0.0, 0.0, 0.0, 0.0}` on 4. There is almost nothing in between —
the model either nails the level or has the wrong coordinate frame entirely.

## Failure taxonomy

1. **Grid-dimension collapse — 3/12 (level004, level010, level011).** The model
   emitted a generic **32×8 / 32×12** grid instead of the true size (e.g. 86×22,
   54×19, 72×28). Every coordinate is then in the wrong frame → IoU 0, spawn off
   by 8–13 tiles, doors/enemies missed. **Cause:** the prompt asked the model to
   *compute* `width_tiles/height_tiles` from image pixel dimensions; vision models
   don't reliably read exact pixel counts and fell back to a default grid.
   **This is the dominant score-killer** and is a prompt issue, not a perception
   issue — the same model read 8 other levels of identical style perfectly.

2. **Vertical band offset — 1/12 (level001).** Correct dimensions, but terrain
   rows predicted ~4 rows too high (pred rows 9–16 vs truth 14–18) and waterline
   off by 3. A row-calibration slip; smaller than the collapse, and within ±1-row
   tolerance it partially recovers (recall_row_tol 0.09 — still mostly missed).

3. **Prop weakness — all levels.** Props are the hardest target: recall 0.39,
   type-accuracy 0.33. Small, visually similar sprites (tree/bush/stone/flower
   variants) are missed or mislabeled. Lowest gameplay value, so lowest priority.

4. **Systematic ~1-tile spawn/object offset — the "successes".** Even on perfect
   levels, the knight's tile is often reported one tile right/down (feet-vs-tile
   ambiguity). Harmless at ±2-tile tolerance; cosmetic.

**Strong points:** terrain *structure* (where the bars are, left-to-right) is read
very well when the frame is right; enemies (distinct turtles) and the exit door are
usually found; waterline and dimensions are correct on the majority.

## Conditional result (the real signal)

Excluding the 3 grid-collapse levels — i.e. assuming the trivially-fixable dims
issue is fixed — mean terrain IoU rises to **0.87** across the remaining 9 levels,
and to **~0.97** if level001's band offset is also excluded. That is the model's
actual ceiling on this task: near-perfect terrain reconstruction.

## Verdict vs the spec's go/no-go bands

Raw aggregate (IoU 0.65, spawn 3.3 tiles) lands in the **middle band**
("iterate the prompt once, then re-judge"). But the diagnosis is unambiguous: the
path is **viable**. The model can see and reconstruct these levels; the gap to a
"proceed" score is one known prompt fix.

## Recommended next step (one prompt fix, then re-judge)

Apply the spec's own stated assumption that the prompt failed to honor: **give the
VLM the grid dimensions** instead of asking it to compute them.

- In the prediction prompt, replace "compute width_tiles/height_tiles from pixels"
  with the explicit values, e.g. *"This level is a `W`×`H` tile grid (48px tiles)."*
  `W`,`H` come from the capture (`vp.size / 48`) and are a fixed design parameter,
  not part of the task.
- Predicted impact: eliminates failure mode 1 (3/12 levels), likely lifting
  terrain IoU from 0.65 to ~0.85–0.9 and spawn error from 3.3 to ~1 tile — clearly
  into the "proceed" band.
- Secondary (optional): a one-line row-reference hint ("row 0 = top of image,
  ground is near the bottom") may address failure mode 2.
- Props stay weak; that is acceptable for a first pass and is the least critical
  field. Revisit only if prop fidelity proves to matter downstream.

## Implication for Sub-project B (stylization)

Clean game screenshots → JSON is feasible with a capable VLM and a corrected
prompt. B's job — closing the gap from clean screenshots to hand-drawn sketches —
is therefore worth building, **but** note that this spike removed the parallax
background and guaranteed unoccluded targets. Sketches will reintroduce ambiguity
(line noise, imprecise grids, stylized sprites), so B should expect the grid-frame
and prop-identification problems to get harder, and should lean on the same
mitigation: supply the grid explicitly rather than asking the model to infer it.

## Reproduce

```bash
python3 tools/gen_levels.py --n 12 --seed 42 --out dataset/levels
python3 tools/build_dataset.py
flatpak run org.godotengine.Godot --path "$(pwd)" res://tools/capture.tscn
python3 tools/vlm_spike.py stage --src dataset --out dataset/eval --seed 7
# dispatch one blind subagent per dataset/eval/img_NN.png -> dataset/predictions/img_NN.pred.json
python3 tools/vlm_spike.py score      # -> dataset/predictions/scores.json
```

Raw scores: `dataset/predictions/scores.json` (git-ignored; reproducible).

---

# Addendum — re-run on the richer dataset (2026-06-28)

After Sub-project A′ (`2026-06-28-richer-level-generator-design.md`) the dataset
changed substantially: **verticality + 2D `solid_block` chunks/islands**, **no
decorative props**, and the VLM prompt now **supplies the grid dimensions** (the
fix this findings doc recommended). Same 12-level / blind-subagent / Sonnet setup.

## Aggregate comparison

| metric | flat levels (props, grid computed) | richer levels (no props, grid supplied) |
|---|---|---|
| terrain IoU (strict) | 0.65 | **0.42** |
| terrain recall (±1 row) | 0.67 | **0.72** |
| player-spawn error (tiles) | 3.33 | **1.42** |
| width&height exact | 0.75 | **1.00** |
| enemy recall | 0.64 | 0.35 |
| exit-door hit rate | 0.67 | 0.33 |
| waterline exact | 0.67 | 0.00 |

(Mean terrain precision 0.55 / recall 0.62 on the richer set; per-level
`n_pred ≈ n_truth`, so the model gets the cell *count* roughly right but not the
exact alignment.)

## What this shows

1. **The grid-dims fix worked, decisively.** Supplying `W×H` took dimension
   accuracy 75% → **100%**, eliminated every coordinate-frame collapse, and cut
   spawn error 3.3 → **1.4 tiles**. The dominant failure mode from the first run
   is gone — the spike's recommendation is validated.

2. **Strict terrain IoU dropped (0.65 → 0.42) but row-tolerant recall rose
   (0.72).** The model reads *where* terrain is — pillars, plateaus, islands,
   ledges, ~72% correct within ±1 row — but the **exact filled 2D extent** of tall
   solid masses (their precise top, bottom, and width) is imprecise. With the new
   `solid_block` target you must nail four bounds per mass, and strict cell IoU
   punishes a pillar that is one row too short or one column too narrow. This is
   the real, expected difficulty of the richer representation, and it is the
   frontier to attack next.

3. **Small sprites on busy scenes are harder.** Enemy recall (0.35) and exit-door
   detection (0.33) fell on the taller, more cluttered levels — turtles and the
   small door sprite are easy to miss among many pillars.

4. **Waterline exact-match is 0.00 but irrelevant.** The model misjudges the exact
   water row by 1–2; it is always `height_tiles − 1` by construction, so it is
   trivially derivable and not worth optimizing.

## Takeaways for Sub-project B (stylization)

- Structurally the path is robust even on hard geometry: correct frame, good spawn
  localization, ~72% terrain structure. The pipeline does not fall apart.
- The hard problem is **precise 2D extent of solid masses** and **small-sprite
  detection**. Sketches will make both harder, so B should plan for it.
- Concrete lever: because row-tolerant terrain recall (0.72) far exceeds strict
  IoU (0.42), a **surface/heightmap terrain target** (predict the top profile of
  each mass, which the model reads well) instead of exact filled rectangles would
  likely recover most of the lost IoU. Worth prototyping before/with B.

---

# Addendum 2 — locked-in generator (dense, separated, + items) (2026-06-28)

The generator was iterated to its current form: a base **ground level with water
holes** plus a **dense field of separated small/medium platforms** (verticality +
lateral complexity), **L/stairs** shapes, **wooden bridges**, and **coins/chests**
on the highest platforms. **No props.** Coins/chests are now VLM prediction
targets too (scored by position + coin/chest type). Same 12-level blind-Sonnet
setup, grid dims supplied.

## Aggregate (n=12)

| metric | run 1 (flat) | run 2 (richer) | run 3 (dense + items) |
|---|---|---|---|
| terrain IoU (strict) | 0.65 | 0.42 | **0.33** |
| terrain recall (±1 row) | 0.67 | 0.72 | **0.71** |
| player-spawn error (tiles) | 3.33 | 1.42 | **1.33** |
| width&height exact | 0.75 | 1.00 | **1.00** |
| exit-door hit rate | 0.67 | 0.33 | **0.75** |
| enemy recall | 0.64 | 0.35 | 0.40 |
| **item recall** | — | — | **0.41** |
| **item type-accuracy** | — | — | **0.96** |
| waterline exact | 0.67 | 0.00 | 0.17 |

## Read

- **Strict terrain IoU keeps falling (0.33) as the levels get denser/harder**, but
  **row-tolerant recall holds steady at ~0.71 across all three runs** — the model
  reliably reads *where* terrain is; pinning the exact filled extent of dozens of
  small separated platforms is the persistent frontier. This re-confirms the
  surface/heightmap-target recommendation.
- **Spawn (1.3 tiles), dims (100%), exit-door (0.75) are solid** — supplying the
  grid keeps the coordinate frame correct even on busy scenes.
- **Items: detection is the gap, not classification.** Recall ~0.41 (small sprites
  are easy to miss — one level even RGB-confused the chest with bridge planks), but
  **type-accuracy is 0.96**: when the model spots an item it almost always gets
  coin-vs-chest right. Same story as enemies (recall ~0.40) — small-object recall
  on cluttered scenes is the weak axis.
- **High variance per level**: e.g. level004 hit IoU 0.94 and item recall 0.92,
  while the busiest levels sit near 0.25 — difficulty tracks platform density.

## Net

The pipeline is structurally robust on hard, realistic levels (correct frame,
good spawn/exit/dims, near-perfect item typing). The open problems for
Sub-project B (sketches) are **exact 2D terrain extent** and **small-object
recall** — both expected to get harder on hand-drawn input, and both with clear
levers (heightmap terrain target; larger/clearer item rendering or a detection
pass). Recommended: proceed to B with these two as the known risks to design for.

