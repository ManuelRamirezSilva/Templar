<p align="center">
  <img src="templar_logo.png" width="200" alt="Templar">
</p>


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
- **Coin level-ups** — enemies drop a coin on death; at 3, 7, 12, 18, ...
  total coins (each level costs one more) the player levels up: +1 point to
  every stat (HP, DMG, SPD, JUMP, DASH, GUARD) and +2 to one random stat.
  Levels persist across the run's levels and are lost on death. Combo swings
  that visibly sweep behind the character (knight, axeman, soldier, templar)
  also hit behind.
- **Run counter & defeat** — the HUD counts how many levels deep the run is;
  losing all hearts ends the run on the You Lost screen with the level
  reached. Every 7 levels passed, enemies spawn upgraded 1-3 levels each
  (rolled per enemy, level shown above their hp bar): +1 hp per level, +1
  damage every 2nd.
- **Real TileMapLayer level** — built from a 16×16 `TileSet` sliced from the
  GrassLand 47-tile sheet, with per-tile collision. Editor-paintable.

## Level dataset & VLM pipeline (Advanced Computer Vision)

Beyond the demo, this repo generates a dataset of `(level screenshot,
ground-truth JSON)` pairs and tests whether a vision model can reconstruct the
JSON from the image — the basis for a `sketch → VLM → level` authoring pipeline.

```bash
python3 tools/gen_levels.py --n 12 --seed 42 --out dataset/levels   # procedural levels
python3 tools/build_dataset.py                                      # JSON -> .tscn (validation gate)
flatpak run org.godotengine.Godot --path "$(pwd)" res://tools/capture.tscn   # render clean PNGs
python3 tools/vlm_spike.py stage      # stage anonymized images for blind prediction
python3 tools/vlm_spike.py score      # score predicted JSON vs ground truth
```

Generated levels have a ground level with jumpable water holes plus a field of
separated small/medium platforms (verticality + lateral complexity), L/stairs
shapes, wooden bridges, and coins/chests — no decorative props (added
downstream). `dataset/` is git-ignored and fully reproducible from the seed.
See [`tools/README.md`](tools/README.md) for the pipeline and
[`docs/superpowers/specs/2026-06-28-vlm-screenshot-spike-findings.md`](docs/superpowers/specs/2026-06-28-vlm-screenshot-spike-findings.md)
for results.

## Play modes

- **Story** — the scheduled campaign: `scenes/story_NN_<biome>.tscn`
  (`tools/gen_story.py`), one level per biome, exit doors chaining in order.
- **Inference** — draw the level *in the game*: a canvas scene with the
  legend-colored palette the VLM was trained on (pen / rect / circle tools,
  outline or filled) plus a biome picker. Build sends the PNG to the sketch
  server, and the generated level plays immediately. While you play it, the
  game asks the server in the background for a **follow-up level** — the same
  sketch re-run at temperature 0.8 — and appends it to the playlist, so the
  exit door drops you into a fresh variation. Follow-ups tour every biome
  before any repeats (each cycle starts from a random one) and each level
  gains extra enemies, so the endless run keeps getting harder.

## Sketch → level, live

The authoring loop is wired end to end: draw a level (in-game Inference mode,
or on any browser/tablet), and it becomes playable in the running game.

```bash
# 1. serve the fine-tuned Qwen2.5-VL (any OpenAI-compatible endpoint)
swift deploy --model <checkpoint>            # or: vllm serve <checkpoint>
# 2. start the sketch server (model name auto-detected from the endpoint)
python3 tools/sketch_server.py
# 3. in the game: main menu -> Inference -> draw -> Build level
#    (or open http://<pc-ip>:8080 in a browser and draw there)
```

`tools/sketch_server.py` turns sketches into levels: each submission is saved
to `dataset/inbox/`, sent to the VLM with the same `SFT_PROMPT` the model was
trained on, the predicted JSON is repaired, and a playable
`scenes/<mode>_NNN.tscn` is written. Endpoints: `/sketch` (browser Community
drops), `/create` + `/order` (browser Create playlists), `/infer` (in-game
Inference mode) and `/followup` (background next-level generation). The biome
is picked by the user — **GrassLand, Desert, SnowLand, Dungeon, Cave, Factory
or Stronghold** (`BIOMES` in `tools/tscn_from_json.py`) — and applied after
the VLM, so one model serves every biome. A **Community** chip appears on the
game's main menu whenever browser-submitted levels exist — newest first, exit
doors chaining to older ones. Every submitted sketch is kept (failures
included) as future training data, and each Inference run also gets a
self-contained record in `dataset/runs/<first-level>/`: the original sketch
plus, per inference (first level and follow-ups, in play order), its spec and
a whole-level render the game captures as the level starts playing. Design:
[`docs/superpowers/specs/2026-07-05-sketch-input-design.md`](docs/superpowers/specs/2026-07-05-sketch-input-design.md),
[`docs/superpowers/specs/2026-07-07-inference-mode-design.md`](docs/superpowers/specs/2026-07-07-inference-mode-design.md).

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
  items/                Coins / chests spritesheet + extracted sprites
tools/                  Dataset generation + VLM scoring pipeline (see tools/README.md)
docs/                   Level format, tileset, design specs, and spike findings
```

## Running

Open the project in Godot 4.7 and press **F5** (`scenes/level.tscn` is the main
scene).

## Credits

- **Multi Platformer Tileset** by Diego "Shackhal" del Solar (CC0).
- **Tiny RPG Character Asset Pack** — used per its license.
