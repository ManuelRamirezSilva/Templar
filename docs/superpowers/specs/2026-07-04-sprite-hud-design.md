# Sprite HUD: Hearts, Coins, Ability Slots — Design

**Date:** 2026-07-04
**Status:** Approved
**Scope:** Game-only. HUD visuals in `player.tscn`/`player.gd` plus one asset extraction.

## Goal

Replace the two text HUD labels with sprites: heart icons for HP, a coin icon
with a count, and a top-right row of six locked ability-slot icons (one per
future ability type/color).

## Verified asset facts

- `assets/icons/` does not exist yet; it will be created to hold extracted UI
  icons (same pattern as the extracted `assets/items/coin.png`).
- The items sheet `assets/items/coins-chests-etc-2-0-noborders.png` contains a
  clean full red heart with white outline at pixel rect **(400, 225)–(416, 240)**
  (16×15).
- `assets/items/coin.png` (14×14) already exists — copied to `assets/icons/`.
- `assets/abilities/icons_slots_locked/` holds 16×16 `<Color>Locked.png` icons
  in six colors: Red, Blue, Green, Yellow, Purple, White (plus Empty/Notif
  variants, unused for now).

## Design

### Assets

New `assets/icons/heart.png` (extracted once via a PIL one-liner) and
`assets/icons/coin.png` (copy). Committed with their Godot `.import` files.

### HUD layout (`player.tscn`, `HUD` CanvasLayer)

- `HUD/Hearts` — HBoxContainer at top-left (16, 12). Children created in code:
  one TextureRect per max-health point (48×45, nearest filter). Full heart =
  normal; lost heart = same texture with `modulate = Color(0.25, 0.25, 0.25)`.
  Code-built because max HP varies per character (2–4).
- `HUD/CoinRow` — HBoxContainer below hearts (16, ~64): TextureRect coin icon
  (42×42) + Label count (existing outlined font style, text = number only).
- `HUD/Slots` — HBoxContainer anchored top-right (grow left, 16 px margins).
  Children created in code: six 48×48 TextureRects loading
  `<Color>Locked.png` in order Red, Blue, Green, Yellow, Purple, White.
  Static placeholders — no ability system yet.
- The old `Health` and `Coins` Labels are removed.

### `player.gd`

- `_ready` builds the hearts (after roster config sets `max_health`) and the
  slot row; `_update_hud()` sets each heart's modulate by index vs current
  health and the coin count text. No other logic changes.

## Error handling

Missing icon file would surface as a Godot load error at startup — assets are
committed, no runtime fallback needed.

## Testing

Headless boot + roster test still pass. Visual check via a play run
(hearts darken when hit, coin count ticks, six colored slots top-right).

## Out of scope

Ability system/unlocking, slot interaction, Empty/Notif slot states, animated
hearts, half-hearts.
