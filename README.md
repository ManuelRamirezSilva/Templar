# Templar

A small 2D platformer demo built with **Godot 4.7**. You play a Knight on a
GrassLand level, jumping across an ascending staircase of platforms while
wandering slimes try to bump into you.

## Gameplay

- **Move** — `A` / `D` or `←` / `→`
- **Jump** — `Space` or `W`
- **Attack** — `J` or `Enter`

Swing your sword to kill slimes. Touching a slime costs a heart (with brief
invincibility and knockback). Lose all 3 hearts and the level restarts.

## Features

- **Knight player** (`CharacterBody2D`) — run, jump, and a sword attack with a
  hitbox enabled only during the swing. Idle / walk / jump / attack / hurt /
  death animations.
- **Slime enemies** — wander randomly (pick left / idle / right at intervals),
  turn around at walls, deal contact damage, and play a death animation when
  killed.
- **Health & combat** — 3-heart HUD, i-frames with blink, knockback, death and
  scene respawn. Collision layers separate world / player / enemy so hitboxes
  only hit the right targets.
- **Real TileMapLayer level** — built from a 16×16 `TileSet` sliced from the
  GrassLand 47-tile sheet, with per-tile collision. Editor-paintable.

## Project layout

```
scenes/
  level.tscn            Main scene (player, enemies, terrain, background)
  player.tscn           Knight + camera + HUD
  enemy.tscn            Slime
  terrain.tscn          Baked TileMapLayer
  terrain_tileset.tres  TileSet (GrassLand atlas + physics)
  knight_frames.tres    Knight SpriteFrames
  slime_frames.tres     Slime SpriteFrames
scripts/
  player.gd             Movement, jump, attack, health/death
  enemy.gd              Random wander + contact damage
assets/
  characters/           Tiny RPG Character Asset Pack
  environment/          Multi Platformer Tileset
```

## Running

Open the project in Godot 4.7 and press **F5** (`scenes/level.tscn` is the main
scene).

## Credits

- **Multi Platformer Tileset** by Diego "Shackhal" del Solar (CC0).
- **Tiny RPG Character Asset Pack** — used per its license.
