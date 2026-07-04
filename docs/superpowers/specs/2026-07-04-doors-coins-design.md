# Next-Level Doors & Collectable Coins — Design

**Date:** 2026-07-04
**Status:** Approved
**Scope:** Game-only. No VLM pipeline changes.

## Goal

1. Pressing interact (`S`/`Down`) while standing at an exit door advances to
   the *next level in a runtime playlist* — not a hardcoded chain. The playlist
   is the hook for the planned "VLM infers the following levels from the first
   one" flow.
2. Coins become collectable on touch, counted on the HUD.

## Current state (verified)

- `door.gd` already implements stand + interact → `change_scene_to_file(target_scene)`;
  empty `target_scene` = decorative. The `interact` action (S + Down) already
  exists in `project.godot`.
- ExitDoors in level000/002/006/057 have `target_scene = ""` (dead ends).
  level1↔level2 and level3→level4 use explicit targets; level4 points to a
  **nonexistent** level5.
- Coins are decorative `Sprite2D`s (texture `assets/items/coin.png`, 14×14,
  scale 2) under an `Items` node: 8 in level002, 8 in level000, 1 in level057.

## Design

### Playlist in `Game` autoload (`scripts/game.gd`)

- `var playlist: Array[String] = []`, `var level_index := 0`, `var coins := 0`.
- `func start(levels: Array[String])` — set playlist, reset index and coins,
  change scene to the first entry.
- `func next_level()` — advance index and change scene; past the end (or empty
  playlist) → reset playlist state and return to `res://scenes/select.tscn`.
- The select screen's `_pick()` calls
  `Game.start(["res://scenes/level002.tscn"])` instead of changing scene
  directly. A future VLM pipeline passes a longer array to the same call.

### Door changes (`scripts/door.gd`)

- New `@export var next_door := false`.
- Interact priority: explicit `target_scene` if set; else `Game.next_level()`
  if `next_door`; else decorative. SaveDoors stay decorative.
- `.tscn` edits: ExitDoors in level000/002/006/057 get `next_door = true`.
  level4's broken `target_scene = "res://scenes/level5.tscn"` is replaced with
  `next_door = true`.

### Coins

- New `scenes/coin.tscn` + `scripts/coin.gd`: Area2D (collision_mask 2 =
  player), Sprite2D with the existing coin texture (scale 2, filter nearest).
  On player contact: call `collect_coin()` on the player, `queue_free()`.
- `player.gd`: `collect_coin()` increments `Game.coins` and refreshes the HUD;
  `_die()` resets `Game.coins` to 0 (count is lost on death, carries across
  levels otherwise).
- HUD: second label line `Coins: N` under the hearts in `player.tscn`.
- The decorative coin `Sprite2D`s in level000/002/057 become `coin.tscn`
  instances at the same positions. Chests stay decorative.

## Error handling

- `next_level()` with an empty/exhausted playlist goes to the select screen
  (covers running a level scene directly with F6 too).
- Door with neither `target_scene` nor `next_door` does nothing (unchanged).

## Testing

Play-through: collect coins (counter climbs), die (counter resets to 0),
stand on ExitDoor and press S → select screen (playlist of one). Existing
headless roster test must still pass. Plus a headless boot check for parse
errors.

## Out of scope

- VLM generation of the playlist itself, chest interactions, coin sounds,
  per-level coin persistence semantics beyond "reset on death".
