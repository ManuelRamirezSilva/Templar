# Main Menu — Design

**Date:** 2026-07-04
**Status:** Approved
**Scope:** Game-only. New main scene; select screen and gameplay unchanged except inherited font.

## Goal

A themed main menu: full-screen background art, floating TEMPLAR title, three
ornate chip buttons (Play / Settings / Quit), and the Alagard font as the
game-wide default, crimson red on menu chips.

## Verified asset facts

- `assets/menu/menu_background.png` — 1536×1024 full-scene art.
- `assets/menu/title.png` — 1536×1024, transparent margins, TEMPLAR logo.
- `assets/menu/chip.png` — 1331×666 wide ornate plate (button background).
- `assets/menu/square-chip.png` — 1536×1024 square plate (settings panel).
- `assets/alagard-font.ttf` — pixel medieval font. All currently untracked;
  committed as part of this work (`alagard.zip` left untracked).

## Design

### Flow

`menu.tscn` (new main scene) → Play → `select.tscn` → level (existing flow).
Quit exits. Settings toggles an in-scene overlay.

### `scenes/menu.tscn` + `scripts/menu.gd`

- Background TextureRect: full rect, `stretch_mode` keep-aspect-covered.
- Title TextureRect: centered, upper half, ~600 px wide. `menu.gd _process`
  bobs it: vertical offset = `sin(elapsed * 1.6) * 10` px around its base.
- VBoxContainer (centered, lower half): three TextureButtons using `chip.png`
  (~330×165 each), each with a centered Label child — Alagard, ~40 px,
  crimson red (`Color(0.86, 0.08, 0.24)`), slight dark outline.
  Hover/focus: `modulate = 1.15` white-boost; normal = 1.0.
- Button actions: Play → `change_scene_to_file("res://scenes/select.tscn")`;
  Settings → show overlay; Quit → `get_tree().quit()`.

### Settings overlay (inside `menu.tscn`)

Hidden CenterContainer: `square-chip.png` TextureRect panel (~500×~333) with
a VBox inside: "Master Volume" HSlider (0–1 → `AudioServer.set_bus_volume_db`
with `linear_to_db`), "Fullscreen" CheckButton (`DisplayServer.window_set_mode`),
and a Back label-button that hides the overlay. Session-only; no persistence.

### Game-wide font

`scenes/game_theme.tres` — a Theme whose `default_font` is the Alagard ttf,
`default_font_size = 20`. Registered in `project.godot` under
`[gui] theme/custom="res://scenes/game_theme.tres"`. Select screen labels and
the HUD coin counter inherit it; their existing size/color overrides stay.

### `project.godot`

Main scene → `res://scenes/menu.tscn`; add the `[gui]` theme setting.

## Error handling

Static scene wiring; missing assets fail loudly at load. Slider/toggle act on
engine singletons directly — no state to corrupt.

## Testing

Headless boot (menu is main scene, exercises `_ready`) + existing roster test.
Play run: title bobs, chips hover-brighten, Play reaches character select,
settings sliders work, Quit exits.

## Out of scope

Settings persistence, audio buses beyond Master, key rebinding, restyling the
character select with square-chip (possible follow-up), deleting alagard.zip.
