# Playable Characters & Harder Enemies — Design

**Date:** 2026-07-04
**Status:** Approved
**Scope:** Game-only. No changes to the VLM level-JSON schema, sketch renderer, or dataset pipeline.

## Goal

Grow the game from 1 playable character (Knight) + 1 enemy (Slime) to 9 playable
characters + 11 enemy types, using the Tiny RPG Character Asset Pack already in
`assets/characters/Characters(100x100)/`. Data-driven: one player script, one
enemy script, one config file.

## Asset facts (verified)

- Every character sheet is a horizontal strip of 100×100 frames; frame count =
  width ÷ 100.
- Every character has Idle, Walk, Attack01, Hurt, Death. Most have Attack02;
  many have Attack03. Only Knight has Jump. Knight, Knight Templar, Armored
  Orc, Skeleton, Orc Rider have Block. Knight Templar and Lancer name their
  walk sheets `Walk01`/`Walk02`. Priest has a single `Attack` + `Heal`;
  Skeleton Archer has a single `Attack`.
- Projectile sprites exist: `assets/characters/Arrow(Projectile)/` (arrows) and
  `assets/characters/Magic(Projectile)/` (wizard/priest attack effects).

## Roster

**Playable (9):**

| Character | Style | Notes |
|---|---|---|
| Knight | melee, 3-hit combo | current behavior, unchanged |
| Swordsman | melee | faster, lighter |
| Soldier | melee | balanced |
| Lancer | melee | longer hitbox reach |
| Armored Axeman | melee | slow, heavy hits |
| Knight Templar | melee | has block |
| Archer | ranged (arrow) | |
| Wizard | ranged (magic) | |
| Priest | ranged (magic) | single attack, no combo; Heal is out of scope |

**Enemies (11):**

| Enemy | Behavior | Notes |
|---|---|---|
| Slime | wander | current behavior, unchanged |
| Orc | chase | baseline chaser |
| Elite Orc | chase | more HP/damage |
| Orc Rider | chase | fast |
| Skeleton | chase | fragile |
| Greatsword Skeleton | chase | heavy hits |
| Armored Orc | chase (tank) | slow, high HP, deals 2 damage |
| Armored Skeleton | chase (tank) | slow, high HP, deals 2 damage |
| Werewolf | chase (fast) | high speed, low HP |
| Werebear | chase (fast) | high speed, high damage |
| Skeleton Archer | ranged | fires arrows at the player on cooldown |

## Components

### `scripts/roster.gd` — the single config

A class with two const Dictionaries, `PLAYERS` and `ENEMIES`, keyed by id
(e.g. `"archer"`, `"werewolf"`). Entry fields:

- common: `dir` (sprite folder path), `speed`, `hp`
- player: `ranged: bool`, `projectile_sprite`, `combo` (1–3 steps),
  `has_block: bool`
- enemy: `behavior` (`"wander" | "chase" | "ranged"`), `damage` (hearts per
  hit), `aggro_range`, `attack_range`, `attack_cooldown`

Stat values are first-pass guesses tuned in-engine later; the schema, not the
numbers, is the contract.

### `scripts/frames.gd` — runtime SpriteFrames builder

Static helper that builds a `SpriteFrames` from a character folder:
load each PNG strip, slice into 100×100 `AtlasTexture`s, register under
canonical animation names (`idle`, `walk`, `jump`, `attack`, `attack2`,
`attack3`, `block`, `hurt`, `death`). Fallbacks:

- no Jump sheet → `jump` = a single Walk frame
- `Walk01` naming → used for `walk`
- missing Attack02/03 → combo capped at available steps
- missing Block → blocking disabled for that character
- non-looping: attack*, hurt, death, jump (matches current .tres setup)

`scenes/knight_frames.tres` and `scenes/slime_frames.tres` become unused and
are deleted along with their references.

### `scripts/game.gd` — autoload

`var character := "knight"`. Set by the select screen, read by the player.
Survives scene reloads (death/respawn keeps the chosen character).

### `scripts/player.gd` — modified

- On `_ready`: look up `Roster.PLAYERS[Game.character]`, build frames, apply
  speed/hp/combo/block config.
- Attack: melee path unchanged (hitbox window). Ranged path spawns
  `projectile.tscn` toward the facing direction instead of enabling the hitbox.
- Block input ignored for characters without `has_block`.
- Combo capped at the character's `combo` count.

### `scripts/projectile.gd` + `scenes/projectile.tscn` — shared

Area2D moving in a straight line. Spawner sets: sprite texture, direction,
speed, damage, and collision mask (player-fired hits enemies; enemy-fired hits
the player). Despawns on hit, wall contact, or a 3 s lifetime.

### `scripts/enemy.gd` — modified

- `@export var kind := "slime"` — paint enemies in the editor by instancing
  `enemy.tscn` and picking the kind in the inspector.
- On `_ready`: look up `Roster.ENEMIES[kind]`, build frames, apply stats.
- Behaviors:
  - **wander** — existing slime logic (random dir + wall turn), unchanged.
  - **chase** — wander until the player is within `aggro_range`, then move
    toward the player; within `attack_range`, stop and play `attack` with an
    active melee window and `attack_cooldown` between swings. Contact damage
    stays as a fallback.
  - **ranged** — stand/wander; when the player is within `aggro_range` and
    the cooldown is ready, play `attack` and fire a projectile at the player.
- `take_damage()` on the player gains an `amount := 1` parameter; tanks pass 2.

### `scenes/select.tscn` + `scripts/select.gd` — character select

Becomes the project main scene. A `GridContainer` of `TextureButton`s, one per
playable character, portrait = first Idle frame (AtlasTexture). Click → set
`Game.character` → `change_scene_to_file` the level. Death still reloads the
current level with the same character.

### Level content

Place a handful of varied enemies (chaser, tank, ranged, fast) in the main
playable level as a demonstration. Generated dataset levels are untouched.

## Error handling

- Unknown `kind`/character id → push_error and fall back to slime/knight.
- Missing sprite file → frames builder skips the animation and push_warning;
  fallbacks above keep the game running.

## Testing

One headless check, `tools/test_roster.gd` (run via
`godot --headless --script`): for every roster entry, build the frames and
assert the required animations exist with >0 frames, and that referenced
projectile sprites load. Fails loudly if an asset path or naming quirk breaks.

## Out of scope

- VLM pipeline / level JSON schema / dataset generation
- Priest Heal, character-specific collision shapes, enemy knockback tuning,
  sound, per-character HUD art
