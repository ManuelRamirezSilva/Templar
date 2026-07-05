# Sketch Input: Tablet → VLM → Playable Level — Design

**Date:** 2026-07-05
**Status:** Implemented 2026-07-05 (commits `8409e05`…`5e5ac78`; plan:
[`../plans/2026-07-05-sketch-input.md`](../plans/2026-07-05-sketch-input.md)).
All tools tests pass (79). Outstanding manual checks: S Pen feel on the actual
Tab S10, and one in-game click-through with a real model-generated level.
**Scope:** New `tools/sketch_server.py` + small menu/select edits. No changes
to the dataset pipeline or the trained model.

## Goal

The user draws a level sketch on a tablet (Samsung Tab S10, S Pen) or any
browser, hits "Build level", and the level appears in the running game:

```
tablet browser → GET / (canvas page) → POST /sketch (PNG)
  → save dataset/inbox/community_NNN.png
  → Qwen2.5-VL (OpenAI-compatible endpoint, SFT_PROMPT)
  → validate/repair JSON → save dataset/inbox/community_NNN.json
  → build_tscn() → scenes/community_NNN.tscn
  → "Community" chip on the main menu → Game.start(playlist)
```

## Current state (verified)

- `tools/tscn_from_json.py` exposes `build_tscn(spec)` (pure function); its
  `main()` writes `scenes/<name>.tscn`.
- `tools/make_sft_data.py` defines `SFT_PROMPT` — the exact instruction the
  model was fine-tuned on; `{W}`/`{H}` filled via `str.replace`.
- Levels are 16:9: H ∈ [18,27], W = round(H·16/9). Eval staging used 34×19.
- `game.gd` has `start(levels: Array[String])` + playlist; the comment in it
  already anticipates "the VLM level-generation flow".
- `menu.gd` builds chips from a list; `select.gd` `_pick()` calls
  `Game.start(["res://scenes/level002.tscn"])`.
- Running from the project dir, Godot loads freshly written `.tscn` files.

## Design

### `tools/sketch_server.py` (new, stdlib only)

- `http.server.ThreadingHTTPServer`, flags: `--port 8080`,
  `--vlm-url http://127.0.0.1:8000/v1`, `--vlm-model` (required),
  `--w 34 --h 19`.
- `GET /` → one embedded HTML page (string in the same file):
  - `<canvas>` locked to W:H aspect, white background, drawn via pointer
    events (S Pen / finger / mouse).
  - Tools: pen, eraser, clear, one-level undo (ImageData stack), pen width.
  - Palette matching the sketch legend: black (terrain), green (start), red
    (enemy), gold (coin), brown (chest), teal (save door), blue (exit door /
    water).
  - "Build level" → `canvas.toBlob` → `POST /sketch`, status line shows
    building… / ready / error text.
- `POST /sketch` (body = PNG bytes):
  1. Save to `dataset/inbox/community_NNN.png` (NNN = next free; every
     submission is kept — free dataset growth).
  2. Call `{vlm-url}/chat/completions` via `urllib` with the base64 PNG +
     `SFT_PROMPT` imported from `make_sft_data` (W/H substituted). 120 s
     timeout.
  3. Repair/validate the reply: strip code fences/prose around the JSON,
     `json.loads`, force `name = community_NNN`, `biome = "GrassLand"`,
     `width_tiles/height_tiles` = server W/H, default missing keys
     (`props: []`, `has_water`, doors), clamp all cols/rows into grid.
  4. Save JSON next to the sketch, `build_tscn()` →
     `scenes/community_NNN.tscn`.
  5. Reply `{"ok": true, "name": ...}` or `{"ok": false, "error": ...}`
     (readable message; sketch already saved either way).
- Serving the model is out of scope: `swift deploy` / vLLM provides the
  OpenAI-compatible endpoint the `--vlm-url` flag points at.

### Godot: Community playlist

- `menu.gd`: a "Community" chip after Play, shown only when
  `community_*.tscn` files exist in `res://scenes/`. Pressing it stores the
  list (newest first, by file mtime) in `Game.queued_levels` and opens the
  character select.
- `game.gd`: `var queued_levels: Array[String] = []`.
- `select.gd` `_pick()`: `Game.start(Game.queued_levels if non-empty else
  ["res://scenes/level002.tscn"])`, clearing `queued_levels` after use.
  Playing draws newest-first; exit doors advance through older ones.

## Error handling

- VLM timeout / connection refused / invalid JSON → `{"ok": false, error}`;
  the page shows it; the sketch PNG is already on disk.
- Malformed POST (empty body, not PNG) → 400. Server never crashes on a bad
  request (per-request try/except).
- Community chip hidden when no community levels exist.

## Testing

- `tools/test_sketch_server.py`: run the handler against a fake VLM (a local
  `http.server` returning a canned completion) — POST a tiny PNG, assert the
  sketch, JSON, and a parseable `.tscn` land in the right places; unit tests
  for the JSON repair (fences, missing keys, out-of-range coords).
- Godot side verified manually (menu chip → select → play).

## Skipped (YAGNI)

- Auth/HTTPS (trusted LAN only), multi-user queueing, exported-build support
  (game runs from the project dir), native tablet app, in-game level browser
  UI beyond the single chip.
