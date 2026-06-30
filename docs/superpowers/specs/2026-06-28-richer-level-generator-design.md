# Sub-project A′ — richer level generator (design)

> **⚠️ Superseded schema (2026-06-30):** this spec's terrain model uses filled
> `solid_block {row_start,row_end,...}` rectangles. That was later replaced by a
> **surface / heightmap target** — `terrain_shapes` entries carry only a walkable
> top edge (`ground` / `platform`) and the converter reconstructs the filled
> volume — because the spike showed VLMs read the surface far better than the
> exact filled extent. Levels are also now 16:9. Kept as a historical record;
> current schema in `docs/environment/level_tscn_format.md` §7.

**Date:** 2026-06-28
**Status:** approved, pending implementation plan
**Updates:** Sub-project A (`2026-06-28-dataset-capture-design.md`) — replaces the
*generator's* terrain model and prop policy; the build/capture pipeline is unchanged.
**Motivated by:** the VLM spike (`2026-06-28-vlm-screenshot-spike-findings.md`)
proved screenshot→JSON is viable; we now want a harder, more realistic dataset.

## Goal

Generate richer single levels — real verticality, 2D solid chunks and floating
islands — that look like plausible hand-designable platformer levels, and drop
purely-decorative props from the dataset. One self-contained level per screenshot
(not multi-room). The dataset exists for the VLM to **read**, so levels need to
look plausible, not be provably playable.

## Decisions (from brainstorming)

- **Scope:** richer single levels (verticality + chunks/islands), not an
  interconnected multi-room metroidvania map.
- **Playability:** not required. The real pipeline is user-*drawn* sketches →
  level, so traversability is the author's concern; the downstream model
  auto-adjusts and the player's double-jump (1 air-jump) covers a lot. The
  generator keeps only *soft* plausible bounds, no clearability guarantee.
- **Props:** removed from generated maps entirely. Decoration (trees, bushes,
  flowers, stones, …) is added downstream with the background. VLM targets become
  terrain + enemies + player start + doors + waterline. (Props stay supported in
  the schema/converter for downstream use — only the generator stops emitting them
  and the VLM prompt stops asking for them.)

## Terrain model — heightfield + islands (reuses existing `solid_block`)

The converter (`tscn_from_json.py`) **already** supports
`solid_block {row_start,row_end,col_start,col_end}` with full autotile
corners/edges/center, so no new tiling code is needed.

- **Varied-height ground (verticality):** build a per-column surface heightfield,
  then group consecutive equal-height columns into one `solid_block` spanning
  `[surface_row .. floor_bottom_row] × [run_start .. run_end]`, where
  `floor_bottom_row = waterline_row - 1`. Adjacent runs of different heights render
  as cliffs/steps; some columns have **no** ground (pits to the water). This gives
  plateaus, pillars, ledges, and drops.
- **Floating islands / chunks:** several `solid_block`s, ~2–4 rows tall and ~2–6
  wide, placed at varied heights above the ground.
- **Thin ledges:** keep the 1-row `floating_platform` for pass-through ledges.
- `floor_bar` is no longer emitted by the generator (still supported by the
  converter for backward compatibility).
- **Verticality target:** surface heights and island/platform heights spread over
  a meaningful vertical band (roughly the lower half up toward ~H/3), not a single
  flat row.

## Entities

- **player_spawn:** standing on a ground surface near the left (first non-pit
  column), at `row = surface_top - 1`.
- **save_door:** at/near the spawn surface. **exit_door:** on a surface near the
  right end (may be elevated).
- **enemies (1–5):** each standing on the top row of some walkable surface (ground
  top, island top, or platform), at `row = surface_top - 1`.
- **Reserved tiles:** spawn and both door columns stay clear of enemies (and there
  are no props now), so prediction targets are never occluded — carried over from
  Sub-project A's legibility fix.

## Soft plausibility bounds (not enforced playability)

Keep the jump-physics helpers as *guidance* for sane ranges (pit widths, height
steps, platform spacing) so levels look designable, but do not prove a clearable
path. Double-jump (`MAX_AIR_JUMPS = 1`) informs the upper reach bound used for
these soft ranges.

## Ripple changes

1. **`tools/vlm_spike.py` `terrain_cells`:** also rasterize `solid_block` (full
   filled rectangle). Currently it only handles shapes with a `row` key, so it
   would silently miss all solid_block cells. One-block change + a test. The IoU /
   matching downstream is unaffected (still per-cell).
2. **VLM prompt (for the re-run):** (a) give the grid dimensions explicitly — the
   spike's recommended fix that lifts terrain IoU; (b) no props; (c) richer terrain
   vocabulary — `solid_block {row_start,row_end,col_start,col_end}` for filled 2D
   masses, plus a 1-row shape for thin ledges.
3. **Docs:** update `docs/environment/level_tscn_format.md` §7 (note generator
   emits no props; show `solid_block` ground/island usage) and `tools/README.md`.

## Re-run the spike on the new dataset

After regenerating ~12 richer levels and recapturing, re-run the blind-prediction +
scoring flow (Sub-project C) on them, with the corrected prompt. This becomes the
**real** eval: harder geometry, no prop noise, grid-dims supplied. Record updated
metrics in the spike findings (or an addendum).

## Success criteria

- Generated specs convert cleanly (the `build_dataset.py` validation gate passes)
  and render to legible clean screenshots showing varied-height ground, at least
  some floating islands/platforms, enemies on surfaces, visible spawn + exit door,
  and **no** trees/props.
- `terrain_cells` rasterizes solid_block correctly (unit test).
- The re-run produces updated, interpretable spike metrics on the harder dataset.

## Out of scope

Multi-room/interconnected maps, ability-gating, backtracking, non-rectangular
terrain blobs (rectangles compose well enough), new biomes, and stylization (that
remains Sub-project B).

## Risks

- **Adjacent same-height ground runs** must be merged into one block or they render
  an internal vertical seam; the heightfield grouping handles this.
- **Islands overlapping the ground band** could look odd; bias island placement
  above the local surface.
- **Harder eval:** richer geometry plus solid_block output may lower VLM scores
  vs the flat-level spike; that is expected and is the point — record it honestly.
