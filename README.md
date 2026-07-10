<p align="center">
  <img src="templar_logo.png" width="200" alt="Templar">
</p>


# Templar

A 2D platformer built with **Godot 4.7** where you **draw your own levels by
hand**: a sketch (drawn in-game or in a browser) is sent to a QLoRA fine-tuned
**Qwen2.5-VL** that turns it into a structured JSON level spec, and a
deterministic converter turns that JSON into a playable Godot scene. Fight
slimes, collect coins, level up, and walk through the exit door into the next
level — generated from your own drawing.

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

## Dataset & fine-tuning pipeline (Advanced Computer Vision)

The repo generates its own training data: procedural level specs (JSON) are
rendered into hand-drawn-style sketches in multiple synthetic "hand styles"
(same level, different handwriting), giving `(sketch, JSON)` pairs for
supervised fine-tuning.

These are the exact commands of our training run (on the GPU machine, repo at
`/home/alumno1/tp-final-vision-avanzada/Templar`):

```bash
# 1. Dataset: 1000 procedural level specs x 5 hand styles each
#    -> dataset/levels/*.json + dataset/sketches/*.png + sketch_pairs.jsonl
python3 tools/build_full_dataset.py --n 1000 --variants 5
#    Re-render with the per-image style manifest (same seed -> identical
#    sketches; the manifest records which hand style each image uses).
python3 tools/render_sketch.py batch --src dataset/levels --out dataset/sketches \
    --variants 5 --style-manifest dataset/sketch_styles.json

# 2. Chat-format SFT splits, split BY LEVEL so no level leaks across splits,
#    with the "spiky" hand style held out of training entirely:
#    -> 3025 train / 375 val / 500 test / 1100 test_style sketches
python3 tools/make_sft_data.py --data dataset --out dataset/sft --holdout-style spiky

# 3. QLoRA fine-tune (frozen vision encoder, 4-bit NF4 base, LoRA adapters on
#    the language model) on a single RTX 4090 24GB. Full hyperparameters are
#    recorded in the checkpoint's args.json by ms-swift.
swift sft --model Qwen/Qwen2.5-VL-7B-Instruct --train_type lora \
    --quant_method bnb --quant_bits 4 --freeze_vit true \
    --dataset dataset/sft/train.jsonl --val_dataset dataset/sft/val.jsonl

# 4. Serve the fine-tuned checkpoint (OpenAI-compatible, port 8000)
swift deploy --adapters output/<run-dir>/checkpoint-<N>

# 5. Score it on the first 50 sketches of each test split
#    (model name = the id shown by `swift deploy` / GET /v1/models)
python3 tools/eval_vlm.py --data dataset/sft/test.jsonl       --vlm-model <served-name> --limit 50
python3 tools/eval_vlm.py --data dataset/sft/test_style.jsonl --vlm-model <served-name> --limit 50
```

Generated levels have a varied-height ground with jumpable water holes plus
floating platforms, enemies, coins/chests and an exit door — no decorative
props (added downstream by the converter). `dataset/` is git-ignored and fully
reproducible from the seed. See [`tools/README.md`](tools/README.md) for the
full pipeline.

**Results**: fine-tuned on the 3025 training sketches, the model returns valid
JSON for 100% of the 50 evaluated sketches in both test splits — unseen levels
(`test`) and the held-out spiky drawing style (`test_style`) — with a mean
character-level (Levenshtein) distance to the reference spec of 10.4% and 8.9%
of the target length respectively, and no exact matches. An earlier
screenshot→JSON feasibility spike is documented in
[`docs/superpowers/specs/2026-06-28-vlm-screenshot-spike-findings.md`](docs/superpowers/specs/2026-06-28-vlm-screenshot-spike-findings.md).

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
# 1. on the GPU machine: serve the fine-tuned Qwen2.5-VL (see step 4 above)
swift deploy --adapters output/<run-dir>/checkpoint-<N>
# 2. on the game machine: start the sketch server pointing at it
#    (model name auto-detected from the endpoint; omit --vlm-url if local)
python3 tools/sketch_server.py --vlm-url http://<gpu-machine-ip>:8000/v1
# 3. in the game: main menu -> Inference -> draw -> Build level
#    (or open http://<game-pc-ip>:8080 in a browser and draw there)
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
  menu.tscn             Main menu (Story / Inference / Community)
  sketch.tscn           In-game drawing canvas (Inference mode)
  story_NN_*.tscn       Story campaign levels (tools/gen_story.py)
  player.tscn           Knight + camera + HUD
  enemy.tscn            Slime
scripts/                Player, enemies, menu, sketch canvas, game flow
assets/
  characters/           Tiny RPG Character Asset Pack
  environment/          Multi Platformer Tileset
  items/                Coins / chests spritesheet + extracted sprites
  abilities/            Ability icons pack
tools/                  Dataset generation, JSON->tscn converter, sketch
                        server, and VLM eval (see tools/README.md)
docs/                   Level format, tileset, design specs, and spike findings
```

## Running

Open the project in Godot 4.7 and press **F5** (`scenes/menu.tscn` is the main
scene). Story mode works offline; Inference mode needs the sketch server and a
served VLM checkpoint (see above).

## Credits

- **Multi Platformer Tileset** by Diego "Shackhal" del Solar (CC0).
- **Tiny RPG Character Asset Pack** — used per its license.
- **Ability icons** by jfranci_px — used per the included license.
- **Alagard** pixel font by Hewett Tsoi.
