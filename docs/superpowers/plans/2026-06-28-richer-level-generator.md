# Richer Level Generator — Implementation Plan

> **⚠️ Superseded schema (2026-06-30):** this plan builds terrain from filled
> `solid_block` rectangles and its Task 6 prediction prompt asks for them. Terrain
> is now a **surface / heightmap target** — `terrain_shapes` entries carry only a
> walkable top edge (`ground` / `platform`), the converter reconstructs the filled
> volume, props are not predicted, and levels are 16:9. Kept as a historical
> record; the current schema is in `docs/environment/level_tscn_format.md` §7 and
> the live, canonical prediction prompt is `tools/vlm_spike.py` `PREDICT_PROMPT`
> (use `python3 tools/vlm_spike.py prompt --img … --w … --h …`).

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make `gen_levels.py` produce richer single levels — varied-height ground, 2D solid chunks, floating islands — with no decorative props, then re-run the VLM spike on the harder dataset.

**Architecture:** Reuse the converter's existing `solid_block` autotiling. The generator builds a per-column ground heightfield (merged into `solid_block`s), adds floating `solid_block` islands and 1-row `floating_platform` ledges, places entities on walkable surfaces, and emits `props: []`. Small ripple fixes: dedupe overlapping cells in the converter, rasterize `solid_block` in the scorer, and supply grid dims in the VLM prompt.

**Tech Stack:** Python 3 (stdlib only), GDScript capture (Godot 4.7, `DISPLAY=:1`), Claude Sonnet vision via the Agent tool.

Spec: `docs/superpowers/specs/2026-06-28-richer-level-generator-design.md`.
Branch: `vlm-screenshot-spike` (continues from the spike — its tooling is needed).
**Pytest note:** this repo needs `-p no:launch_testing -p no:launch_ros` on every pytest run (broken ROS2 plugin).

---

## File Structure

- **Modify** `tools/gen_levels.py` — new terrain model + entity placement; remove props.
- **Modify** `tools/test_gen_levels.py` — drop the playability/floor_bar tests, add new property tests.
- **Modify** `tools/tscn_from_json.py` — `_expand_shapes` dedupes overlapping cells and returns column-major sorted.
- **Modify** `tools/vlm_spike.py` — `terrain_cells` rasterizes `solid_block`.
- **Modify** `tools/test_vlm_spike.py` — add a solid_block rasterization test.
- **Modify** `docs/environment/level_tscn_format.md` (§7) and `tools/README.md`.
- **Modify** `docs/superpowers/specs/2026-06-28-vlm-screenshot-spike-findings.md` — re-run addendum.
- **Output (git-ignored):** regenerated `dataset/`, `dataset/eval/`, `dataset/predictions/`.

---

## Task 1: New terrain model in `gen_levels.py`

**Files:**
- Modify: `tools/gen_levels.py` — replace `PROP_TYPES` + `_floor_bars` + `_platforms` + `generate_level` (currently lines 42–122). Keep everything above line 42 (physics helpers) and `main()`/`__main__` below.
- Test: `tools/test_gen_levels.py`

- [ ] **Step 1: Rewrite the tests**

In `tools/test_gen_levels.py`: **delete** `test_all_floor_gaps_are_jumpable` and `test_first_and_last_floor_reach_edges` (the generator no longer emits `floor_bar` and playability is no longer guaranteed). **Keep** `test_jump_distance_matches_physics`, `test_gap_jumpable_boundary`, `test_generated_spec_has_required_keys`, `test_generated_spec_converts`, and `test_props_and_enemies_clear_of_doors_and_spawn`. **Add** these tests (and add `from tscn_from_json import _expand_shapes` to the imports):

```python
def _terrain_cells(spec):
    cells = set()
    for s in spec["terrain_shapes"]:
        if "row_start" in s:
            for r in range(s["row_start"], s["row_end"] + 1):
                for c in range(s["col_start"], s["col_end"] + 1):
                    cells.add((c, r))
        else:
            for c in range(s["col_start"], s["col_end"] + 1):
                cells.add((c, s["row"]))
    return cells


def test_generator_emits_no_props():
    rng = random.Random(0)
    for i in range(30):
        assert generate_level(rng, i)["props"] == []


def test_has_solid_block_ground():
    rng = random.Random(1)
    for i in range(20):
        types = {s["type"] for s in generate_level(rng, i)["terrain_shapes"]}
        assert "solid_block" in types, types


def test_ground_at_both_edges():
    # spawn stands on the far-left ground column, exit on the far-right column
    rng = random.Random(2)
    for i in range(20):
        spec = generate_level(rng, i)
        assert spec["player_spawn"]["col"] == 0
        assert spec["exit_door"]["col"] == spec["width_tiles"] - 1


def test_levels_have_verticality():
    # across a batch, ground surfaces span several distinct heights
    rng = random.Random(3)
    heights = set()
    for i in range(20):
        for s in generate_level(rng, i)["terrain_shapes"]:
            if "row_start" in s:
                heights.add(s["row_start"])
    assert len(heights) >= 3, heights


def test_enemies_stand_on_terrain():
    rng = random.Random(4)
    for i in range(30):
        spec = generate_level(rng, i)
        cells = _terrain_cells(spec)
        for e in spec["enemies"]:
            assert (e["col"], e["row"] + 1) in cells, (i, e)


def test_no_duplicate_terrain_cells_after_expand():
    rng = random.Random(5)
    for i in range(30):
        spec = generate_level(rng, i)
        flat = _expand_shapes(spec["terrain_shapes"])
        coords = [(c, r) for (c, r, *_rest) in flat]
        assert len(coords) == len(set(coords)), i
```

- [ ] **Step 2: Run the new tests, verify they FAIL**

Run: `cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar" && python3 -m pytest -p no:launch_testing -p no:launch_ros tools/test_gen_levels.py -v`
Expected: the new tests FAIL (current generator emits props and floor_bars, no solid_block). `test_no_duplicate_terrain_cells_after_expand` may error until Task 2; that's fine — it passes once Task 2 lands.

- [ ] **Step 3: Implement — replace lines 42–122 of `tools/gen_levels.py` with:**

```python
def _heightfield(rng, W, lo, hi):
    """Per-column ground surface row (smaller = higher). None = pit (no ground).
    Plateaus of random height with occasional pits give real verticality."""
    surf = []
    while len(surf) < W:
        if rng.random() < 0.15:
            surf.extend([None] * rng.randint(1, MAX_GAP_TILES))          # pit
        else:
            surf.extend([rng.randint(lo, hi)] * rng.randint(2, 10))      # plateau
    surf = surf[:W]
    # spawn stands on the far-left ground, exit on the far-right — both ends need
    # ground, not a pit
    if surf[0] is None:
        surf[0] = rng.randint(lo, hi)
    if surf[-1] is None:
        surf[-1] = rng.randint(lo, hi)
    return surf


def _ground_blocks(surf, floor_bottom):
    """Merge consecutive equal-height columns into one filled solid_block from the
    surface down to floor_bottom (no internal seam between same-height runs)."""
    blocks = []
    c = 0
    while c < len(surf):
        v = surf[c]
        if v is None:
            c += 1
            continue
        start = c
        while c < len(surf) and surf[c] == v:
            c += 1
        blocks.append({"type": "solid_block", "row_start": v, "row_end": floor_bottom,
                       "col_start": start, "col_end": c - 1})
    return blocks


def _islands(rng, W, lo):
    """Floating solid chunks placed high, above the ground band."""
    out = []
    top = max(2, lo - 2)
    for _ in range(rng.randint(1, 4)):
        h = rng.randint(2, 4)
        w = rng.randint(2, 6)
        c0 = rng.randint(0, max(0, W - w))
        r0 = rng.randint(2, top)
        out.append({"type": "solid_block", "row_start": r0, "row_end": r0 + h - 1,
                    "col_start": c0, "col_end": min(c0 + w - 1, W - 1)})
    return out


def _ledges(rng, W, lo):
    """Thin one-row pass-through platforms at varied heights."""
    out = []
    for _ in range(rng.randint(1, 4)):
        w = rng.randint(2, 5)
        c0 = rng.randint(0, max(0, W - w))
        r = rng.randint(3, max(3, lo))
        out.append({"type": "floating_platform", "row": r,
                    "col_start": c0, "col_end": min(c0 + w - 1, W - 1)})
    return out


def generate_level(rng, index):
    W = rng.randint(40, 100)
    H = rng.randint(20, 30)
    waterline_row = H - 1
    floor_bottom = waterline_row - 1           # lowest solid ground row (above water)
    lo = max(2, H // 3)                         # highest the ground may rise
    hi = floor_bottom - 1                       # lowest (shallowest) ground surface

    surf = _heightfield(rng, W, lo, hi)
    islands = _islands(rng, W, lo)
    ledges = _ledges(rng, W, lo)
    terrain = _ground_blocks(surf, floor_bottom) + islands + ledges

    # standable spots: (col, surface_top_row). A thing standing there sits one row
    # above the surface tile.
    spots = [(c, v) for c, v in enumerate(surf) if v is not None]
    for b in islands:
        spots += [(c, b["row_start"]) for c in range(b["col_start"], b["col_end"] + 1)]
    for p in ledges:
        spots += [(c, p["row"]) for c in range(p["col_start"], p["col_end"] + 1)]

    ground_cols = [c for c, v in enumerate(surf) if v is not None]
    spawn_col, exit_col = ground_cols[0], ground_cols[-1]
    save_col = spawn_col
    spawn_row = surf[spawn_col] - 1
    exit_row = surf[exit_col] - 1
    reserved = {spawn_col, save_col, exit_col}

    # enemies stand on random surfaces, never on a door/spawn column
    enemy_spots = [(c, top) for (c, top) in spots if c not in reserved]
    rng.shuffle(enemy_spots)
    n = min(rng.randint(1, 5), len(enemy_spots))
    enemies = [{"col": c, "row": top - 1} for (c, top) in enemy_spots[:n]]

    return {
        "name": "level%03d" % index,
        "biome": "GrassLand",
        "width_tiles": W,
        "height_tiles": H,
        "waterline_row": waterline_row,
        "player_spawn": {"col": spawn_col, "row": spawn_row},
        "terrain_shapes": terrain,
        "props": [],
        "enemies": enemies,
        "save_door": {"col": save_col, "row": spawn_row, "target_scene": ""},
        "exit_door": {"col": exit_col, "row": exit_row, "target_scene": ""},
    }
```

This removes `PROP_TYPES`, `_floor_bars`, `_platforms`, and the old `generate_level`. Leave `is_gap_jumpable`, `max_jump_*`, `MAX_GAP_TILES`, `MAX_RISE_TILES`, `main()`, and the `__main__` self-check untouched.

- [ ] **Step 4: Run the gen suite (Task 2 not done yet → expect only the dedupe test to fail)**

Run: `cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar" && python3 -m pytest -p no:launch_testing -p no:launch_ros tools/test_gen_levels.py -v`
Expected: all pass **except** `test_no_duplicate_terrain_cells_after_expand` (needs Task 2). If any *other* test fails, fix before continuing.

- [ ] **Step 5: Commit**

```bash
cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar"
git add tools/gen_levels.py tools/test_gen_levels.py
git commit -m "feat: heightfield+islands terrain, no props in generated levels

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 2: Dedupe overlapping cells in the converter

**Files:**
- Modify: `tools/tscn_from_json.py` — replace `_expand_shapes` (lines 78–126).

- [ ] **Step 1: The failing test already exists**

`test_no_duplicate_terrain_cells_after_expand` (added in Task 1) currently fails/errs because overlapping islands/ledges produce duplicate `(col,row)` cells. Confirm it fails:
Run: `cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar" && python3 -m pytest -p no:launch_testing -p no:launch_ros tools/test_gen_levels.py::test_no_duplicate_terrain_cells_after_expand -v`
Expected: FAIL (duplicate coords).

- [ ] **Step 2: Implement — replace `_expand_shapes` (lines 78–126) with:**

```python
def _expand_shapes(shapes: list) -> list:
    """Expand terrain_shapes into a flat, de-duplicated, column-major list of
    (col, row, src, ax, ay). A tile cell can hold only one tile, so overlapping
    shapes are resolved last-shape-wins."""
    cells = {}
    for s in shapes:
        t = s["type"]
        if t == "floor_bar":
            r = s["row"]
            for c in range(s["col_start"], s["col_end"] + 1):
                ax, ay = _BAR_L if c == s["col_start"] else _BAR_R if c == s["col_end"] else _BAR_M
                cells[(c, r)] = (0, ax, ay)
        elif t == "floating_platform":
            r = s["row"]
            for c in range(s["col_start"], s["col_end"] + 1):
                ax, ay = _FP_L if c == s["col_start"] else _FP_R if c == s["col_end"] else _FP_M
                cells[(c, r)] = (1, ax, ay)
        elif t == "solid_block":
            r0, r1 = s["row_start"], s["row_end"]
            c0, c1 = s["col_start"], s["col_end"]
            for r in range(r0, r1 + 1):
                for c in range(c0, c1 + 1):
                    top, bot, left, right = r == r0, r == r1, c == c0, c == c1
                    if   top and left:   ax, ay = _TL
                    elif top and right:  ax, ay = _TR
                    elif bot and left:   ax, ay = _BL
                    elif bot and right:  ax, ay = _BR
                    elif top:            ax, ay = _TE
                    elif bot:            ax, ay = _BE
                    elif left:           ax, ay = _LE
                    elif right:          ax, ay = _RE
                    else:                ax, ay = _CS
                    cells[(c, r)] = (0, ax, ay)
        else:
            raise ValueError(f"Unknown terrain shape type: {t!r}")
    return [(c, r, src, ax, ay) for (c, r), (src, ax, ay) in sorted(cells.items())]
```

(`sorted(cells.items())` orders by `(col, row)` = column-major, which the tile encoder requires.)

- [ ] **Step 3: Run tests**

Run: `cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar" && python3 -m pytest -p no:launch_testing -p no:launch_ros tools/test_gen_levels.py tools/test_level_from_spec.py -v`
Expected: all pass (including the dedupe test and the existing converter tests).

- [ ] **Step 4: Commit**

```bash
cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar"
git add tools/tscn_from_json.py
git commit -m "fix: dedupe + column-major sort terrain cells in converter

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 3: Rasterize `solid_block` in the scorer

**Files:**
- Modify: `tools/vlm_spike.py` — `terrain_cells` (the Task-3-of-the-spike function).
- Modify: `tools/test_vlm_spike.py` — add a test.

- [ ] **Step 1: Write the failing test — APPEND to `tools/test_vlm_spike.py`**

```python
def test_terrain_cells_solid_block():
    from vlm_spike import terrain_cells
    cells = terrain_cells([{"type": "solid_block", "row_start": 4, "row_end": 5,
                            "col_start": 0, "col_end": 1}])
    assert cells == {(0, 4), (1, 4), (0, 5), (1, 5)}
```

- [ ] **Step 2: Run, verify FAIL**

Run: `cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar" && python3 -m pytest -p no:launch_testing -p no:launch_ros tools/test_vlm_spike.py::test_terrain_cells_solid_block -v`
Expected: FAIL — current `terrain_cells` ignores shapes without a `row` key, returns empty set.

- [ ] **Step 3: Implement — replace the `terrain_cells` function in `tools/vlm_spike.py` with:**

```python
def terrain_cells(shapes):
    """Solid cells (col,row) covered by terrain_shapes. solid_block fills a
    rectangle; floor_bar / floating_platform are one-row horizontal runs."""
    cells = set()
    for s in shapes:
        if "row_start" in s and "row_end" in s and "col_start" in s and "col_end" in s:
            for r in range(s["row_start"], s["row_end"] + 1):
                for c in range(s["col_start"], s["col_end"] + 1):
                    cells.add((c, r))
        elif "row" in s and "col_start" in s and "col_end" in s:
            for c in range(s["col_start"], s["col_end"] + 1):
                cells.add((c, s["row"]))
    return cells
```

- [ ] **Step 4: Run the full scorer suite, verify PASS**

Run: `cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar" && python3 -m pytest -p no:launch_testing -p no:launch_ros tools/test_vlm_spike.py -v && python3 tools/vlm_spike.py selfcheck`
Expected: all tests pass (8 now), and `vlm_spike self-check OK`.

- [ ] **Step 5: Commit**

```bash
cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar"
git add tools/vlm_spike.py tools/test_vlm_spike.py
git commit -m "feat: scorer rasterizes solid_block terrain

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 4: Update docs

**Files:**
- Modify: `docs/environment/level_tscn_format.md` (§7 JSON schema)
- Modify: `tools/README.md`

- [ ] **Step 1: Update the schema doc (§7)**

In `docs/environment/level_tscn_format.md` §7, after the existing JSON example, add a note block:

```markdown
> **Dataset generation note (2026-06-28):** the procedural generator
> (`tools/gen_levels.py`) now emits **no props** — decorative props (trees,
> bushes, flowers, stones) are added downstream with the background, so generated
> dataset levels carry `"props": []`. Terrain is built from `solid_block`
> (filled 2D ground masses and floating islands) and one-row `floating_platform`
> ledges; `floor_bar` is no longer generated (still supported by the converter).
> Props remain fully supported in this schema and the converter for hand-authored
> and downstream levels.
```

- [ ] **Step 2: Update `tools/README.md`**

Add a short line under the pipeline description noting the generator now produces richer levels (heightfield ground, solid_block chunks/islands, no props), e.g. after the `gen_levels.py` bullet:

```markdown
Generated levels have varied-height ground, 2D solid chunks and floating islands,
and **no decorative props** (props are added downstream with the background).
```

- [ ] **Step 3: Commit**

```bash
cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar"
git add docs/environment/level_tscn_format.md tools/README.md
git commit -m "docs: note no-props + solid_block generation

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 5: Regenerate the richer dataset (operational)

- [ ] **Step 1: Clear stale artifacts, regenerate, build**

```bash
cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar"
rm -rf scenes/_dataset dataset/level*.png dataset/level*.json dataset/eval dataset/eval_mapping.json dataset/predictions
python3 tools/gen_levels.py --n 12 --seed 42 --out dataset/levels
python3 tools/build_dataset.py
```
Expected: `wrote 12 levels` then `converted 12, failed 0`. If any fail, inspect the printed exception and fix the generator before proceeding.

- [ ] **Step 2: Capture clean PNGs**

Run: `cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar" && flatpak run org.godotengine.Godot --path "$(pwd)" res://tools/capture.tscn`
Expected: 12 `captured levelNNN` lines, 12 `dataset/levelNNN.png`.

- [ ] **Step 3: Eyeball 2–3 captures (Read them)**

Confirm by eye: varied-height ground (not one flat row), at least some floating islands/platforms, enemies standing on surfaces, visible knight (spawn) and exit door, water at the bottom, flat sky, and **no trees/props**. If the ground looks flat or props appear, the generator changes are incomplete — revisit Task 1.

---

## Task 6: Re-run the spike on the richer dataset (operational)

- [ ] **Step 1: Stage anonymized images**

```bash
cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar"
python3 tools/vlm_spike.py stage --src dataset --out dataset/eval --seed 7
mkdir -p dataset/predictions
```

- [ ] **Step 2: Dispatch one blind subagent per `dataset/eval/img_NN.png`**

For each image, first compute its grid: `W = width_px/48`, `H = height_px/48` (controller reads the staged PNG size — this is a capture parameter, not ground truth). Dispatch a `general-purpose` Sonnet agent with EXACTLY this prompt (substitute `NN`, `W`, `H`):

```
You are a vision system converting a screenshot of a 2D side-scrolling platformer
level into structured JSON. Read ONLY dataset/eval/img_NN.png — do not open any
other file.

This level is a W x H tile grid (each tile 48x48 px). Coordinates are (col,row):
col 0 = leftmost, row 0 = topmost. An object's position is the tile its base occupies.

Identify:
- terrain_shapes: the solid green-topped ground and platforms.
  * Filled 2D masses (the ground, and floating solid islands/chunks): use
    {"type":"solid_block","row_start":R0,"row_end":R1,"col_start":A,"col_end":B}
    where R0 is the top (grass) row, R1 the bottom row of the filled mass.
  * Thin one-row ledges: use
    {"type":"floating_platform","row":R,"col_start":A,"col_end":B}.
- enemies: small turtle/creature sprites. Each {"col":C,"row":R}.
- player_spawn: the knight's tile. {"col":C,"row":R}.
- save_door (near the left/start) and exit_door (near the right/end):
  {"col":C,"row":R,"target_scene":""}. Omit a door key if not visible.
- waterline_row: row where the water surface begins (bottom strip).

There are NO decorative props in this image — do not output a props list.

Using the Write tool, write a SINGLE JSON object (no prose, no fences) to
dataset/predictions/img_NN.pred.json with keys: name ("img_NN"), biome
("GrassLand"), width_tiles (W), height_tiles (H), waterline_row, player_spawn,
terrain_shapes, enemies, save_door, exit_door. Then reply: DONE
```

Run several in parallel. Wait until all 12 `dataset/predictions/img_NN.pred.json` exist (a background `until` loop on the file count gives one wake-up).

- [ ] **Step 3: Score**

Run: `cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar" && python3 tools/vlm_spike.py score`
Expected: per-level table + `AGGREGATE (n=12)` + `wrote dataset/predictions/scores.json`.

---

## Task 7: Findings addendum

**Files:**
- Modify: `docs/superpowers/specs/2026-06-28-vlm-screenshot-spike-findings.md`

- [ ] **Step 1: Append a "Re-run on richer dataset" section**

Add the new aggregate table, compare to the flat-level run (terrain IoU, spawn error, enemy/exit-door, dims), note whether supplying grid dims removed the grid-collapse failure mode, and give an updated read on solid_block terrain reconstruction. Keep the original section intact for comparison.

- [ ] **Step 2: Commit**

```bash
cd "/home/tron-mrs/Documents/2026/Vision Artificial Avanzada/Templar"
git add docs/superpowers/specs/2026-06-28-vlm-screenshot-spike-findings.md
git commit -m "docs: spike re-run on richer (verticality+chunks, no-props) dataset

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Self-Review (plan vs spec)

- **Spec coverage:** heightfield ground + islands + ledges → Task 1; no props → Task 1 (`props: []`) + Task 4 docs; reuse solid_block → Tasks 1–2; soft bounds / no playability proof → Task 1 (dropped jumpability tests, MAX_GAP_TILES used only for pit widths); scorer solid_block → Task 3; prompt grid-dims + no props + solid_block vocab → Task 6; re-run + findings → Tasks 6–7. ✔
- **Placeholder scan:** every code step has complete code; operational steps have exact commands and the full prompt. ✔
- **Type/name consistency:** `_heightfield`/`_ground_blocks`/`_islands`/`_ledges`/`generate_level` consistent; terrain `solid_block` keys (`row_start,row_end,col_start,col_end`) match across generator, converter, scorer, and prompt; `_expand_shapes` signature unchanged (still returns 5-tuples). ✔
- **Ordering:** Task 1's dedupe test intentionally fails until Task 2 — called out explicitly in Task 1 Step 4 and Task 2 Step 1. ✔
- **Risk:** capture display dependency unchanged (works); harder eval expected to lower scores — recorded honestly in Task 7. ✔
