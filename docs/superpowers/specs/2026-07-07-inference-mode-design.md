# Inference mode + camera-limit fix — design

Date: 2026-07-07. Status: implemented.

## Problem

1. **Camera:** generated levels set `limit_bottom = water_y - 50`, which put
   the view bottom *above* the lowest terrain row — the base platform was
   never visible during play.
2. **Modes:** the game needed two explicit play modes: the scheduled (story)
   campaign, and an *inference* mode where the player sketches the level
   in-game (the tablet/browser sketch page is no longer the primary flow) and
   the VLM builds it — plus a follow-up level generated in a different biome
   while the first one is being played.

## Decisions

- **Camera** (`tools/tscn_from_json.py`): `limit_bottom = (lowest walkable
  top row + 2) * 48` — one full tile visible below the last playable tile.
  Falls back to `water_y` when a spec has no terrain shapes. Story levels
  regenerated (same seed; only the camera line changed).
- **Menu** (`scripts/menu.gd`): `Play` renamed to **Story**; new **Inference**
  chip opens `scenes/sketch.tscn`.
- **In-game canvas** (`scenes/sketch.tscn` + `scripts/sketch.gd`): a
  1024×576 `SubViewport` (the training-sketch resolution) drawn on with
  `Line2D` strokes — legend palette identical to the training sketches,
  eraser/undo/clear, width slider, biome picker. *Build* captures the
  viewport PNG and POSTs it to the sketch server's `/infer`; the resulting
  `infer_NNN.tscn` is queued and the normal character-select flow starts it.
  The Python server stays the backend — porting the VLM call, JSON repair and
  tscn conversion into GDScript would duplicate the whole pipeline for
  nothing.
- **Follow-up** (`scripts/game.gd` + `/followup` in
  `tools/sketch_server.py`): whenever the *last* playlist entry being played
  is an `infer_*` level, `Game` fires one background HTTP request. The server
  re-runs the VLM on the *same sketch* at `FOLLOWUP_TEMPERATURE = 0.8` (the
  variation knob) with a randomly-picked different biome, writes the next
  `infer_NNN.tscn`, and the game appends it to the playlist — the exit door
  (`next_door`) chains into it. Entering the follow-up triggers the next one,
  so the chain continues until the player leaves. If the player reaches the
  exit before generation finishes, the door simply does nothing until the
  level lands (press again).

## Out of scope / deliberate

- Exported builds: runtime-written `.tscn` files only load in editor-run
  projects (`res://` = project dir). This is a course demo; fine.
- No retry/queue on follow-up failure — the exit door falls back to the
  select screen, same as an exhausted playlist.
- Server URL hardcoded to `127.0.0.1:8080` (`Game.SKETCH_SERVER`).
