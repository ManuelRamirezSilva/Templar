<p align="center">
  <img src="templar_logo.png" width="160" alt="Templar">
</p>

# Templar: Fine-Tuning a Vision-Language Model to Turn Sketches into Playable Levels

Disclaimer: Templar is an unfinished project that needs adjustments in order for the VLM to fully work as intended.

Templar teaches a vision-language model to **read hand-drawn sketches of platformer levels and describe them as structured data**. We fine-tuned **Qwen2.5-VL (7B) with QLoRA** on a synthetic dataset we built from scratch, and wrapped the model in a pipeline that turns its output into levels you can play in a Godot game.

| Hand-drawn sketch (input) | Generated level (output) |
|:---:|:---:|
| <img src="report/source/figs/run_sketch.png" width="400" alt="Hand-drawn sketch of a level"> | <img src="report/source/figs/run_1.png" width="400" alt="Playable level generated from the sketch"> |

- **Valid JSON for 100 of 100 test sketches**, including 50 in a drawing style held out of training.
- **About 10% mean character difference** from the reference JSON.
- **Trained on a single RTX 4090**, with only 3,025 sketches.

📄 **Full report:** [English](report/Report_EN.pdf) · [Español](ramirezsilva_laffaye_tpf.pdf)

**Contents:** [Pipeline](#the-pipeline) · [Design decisions](#key-design-decisions) · [Fine-tuning](#fine-tuning) · [Results](#results) · [Reproducing it](#reproducing-it) · [The game](#the-game) · [Repository layout](#repository-layout)

## The pipeline

```
TRAINING
  procedural levels (JSON) ──► rendered sketches ──► QLoRA fine-tuning of Qwen2.5-VL
     8 level archetypes          5 styles per level     frozen vision encoder, 4-bit base

INFERENCE
  hand-drawn sketch ──► fine-tuned VLM ──► JSON ──► repair ──► converter ──► playable scene
                        └── learned ──┘   └────────── deterministic code ──────────┘
```

The guiding principle was to **give the model only the part of the problem that needs a model**: interpreting the drawing. Everything that can be computed exactly is left to ordinary code.

## Key design decisions

### A compact target instead of the engine's own format

Godot stores levels as `.tscn` files: long, repetitive, and with the tile map in a binary encoding that a language model cannot produce reliably. We designed a small JSON schema that keeps only what changes between levels, and [`tscn_from_json.py`](tools/tscn_from_json.py) expands it into the full scene, which is about 12 times longer, filling in the terrain and choosing among 47 tile variants for each cell.

### Predict surfaces, not volumes

Before building the dataset, we ran a [feasibility study](docs/superpowers/specs/2026-06-28-vlm-screenshot-spike-findings.md) with an off-the-shelf VLM on game screenshots. It led to two changes:

- **The grid size is given to the model, not inferred.** When asked to work out the level's dimensions, the model got them wrong in 3 of 12 levels, which misplaced everything else. Once they were in the prompt, it got them right every time.
- **Terrain is described by its walkable top edge.** Models located terrain well but struggled to outline the exact filled blocks. A sketch shows where you can step, not how deep the ground goes, so the model now predicts surfaces and the converter fills in the rest.

### Synthetic data with built-in style variety

No dataset of sketches paired with levels existed, so we generated one:

- **Levels** come from [`gen_levels.py`](tools/gen_levels.py), which builds eight archetypes (islands, staircases, pillars, arenas and others) with spacing based on the character's real jump physics.
- **Sketches** are drawn directly from each JSON by [`render_sketch.py`](tools/render_sketch.py), which randomizes how every element is drawn, along with stroke thickness, wobble and color.

All the versions of a level share the same label, which pushes the model to **read the content and ignore the drawing style**.

| | |
|:---:|:---:|
| <img src="report/source/figs/style_a.png" width="400" alt="Level drawn in a scribbled color style"> | <img src="report/source/figs/style_b.png" width="400" alt="Same level drawn in pencil only"> |
| <img src="report/source/figs/style_c.png" width="400" alt="Same level with triangle enemies"> | <img src="report/source/figs/style_d.png" width="400" alt="Same level in the spiky style held out of training"> |

<p align="center"><em>One level in four styles, all with the same label. The bottom-right style, with spiky enemies, was held out of training to test generalization.</em></p>

### A canonical order for lists

The model writes its answer one token at a time, so the order of enemies, items and terrain becomes part of what it must predict. We always sort them left to right and top to bottom. Otherwise, the model would be penalized for an ordering that the image says nothing about.

### Output that never breaks the game

At inference time, `repair_spec` in [`sketch_server.py`](tools/sketch_server.py) moves out-of-range coordinates back onto the grid, drops malformed entries and fills in a missing start point or doors, so that imperfect predictions still produce a level that loads.

## Fine-tuning

| | |
|---|---|
| Base model | Qwen2.5-VL-7B-Instruct |
| Method | QLoRA: 4-bit base weights, with LoRA adapters on the language model |
| Vision encoder | Frozen, to preserve its pre-trained representations |
| Loss | Computed only on the JSON answer |
| Training data | 3,025 sketches, plus 375 for validation |
| Hardware | One NVIDIA RTX 4090 (24 GB) |
| Framework | [ms-swift](https://github.com/modelscope/ms-swift) |

Data is split **by level, not by image**, so different drawings of the same level never end up in both training and validation or test. The `spiky` style is also excluded from training and validation entirely.

## Results

We evaluated 50 sketches from each of two test sets, with deterministic decoding:

| Test set | What it measures | Valid JSON | Exact match | Mean character difference |
|---|---|:---:|:---:|:---:|
| `test` | Levels not seen in training | 100% | 0% | 10.4% (97.1 characters) |
| `test_style` | A drawing style not seen in training | 100% | 0% | 8.9% (83.3 characters) |

The character difference is the Levenshtein distance to the reference JSON, as a percentage of its length.

- **The model learned the format completely.** Every response could be parsed.
- **It captures the overall structure but makes local errors.** Exact match is a strict test, since one coordinate off by a single tile is enough to fail, and no prediction passed it.
- **It coped with an unseen drawing style.** The error was comparable to that on new levels, which suggests that training on many styles worked.

**Limitations and next steps.** Compute time was the main constraint: we generated 200,000 sketches but could only train on about 3,000, so the first step is to train on the full set. The evaluation is also small, and it measures text difference rather than how well each object is placed. We have not yet measured how much of its general ability the model lost by specializing.

## Reproducing it

The data and serving scripts need Python 3 and Pillow. Fine-tuning and serving also need [ms-swift](https://github.com/modelscope/ms-swift), bitsandbytes and a GPU.

**1. Build the dataset.** This produces 1,000 levels in 5 styles each, and the split used for training:

```bash
python3 tools/build_full_dataset.py --n 1000 --variants 5
python3 tools/render_sketch.py batch --src dataset/levels --out dataset/sketches \
    --variants 5 --style-manifest dataset/sketch_styles.json
python3 tools/make_sft_data.py --data dataset --out dataset/sft --holdout-style spiky
```

The second command re-renders the same sketches and records the style of each one, which the third needs in order to hold a style out.

**2. Fine-tune:**

```bash
swift sft --model Qwen/Qwen2.5-VL-7B-Instruct --train_type lora \
    --quant_method bnb --quant_bits 4 --freeze_vit true \
    --dataset dataset/sft/train.jsonl --val_dataset dataset/sft/val.jsonl
```

**3. Serve the model and evaluate it:**

```bash
swift deploy --adapters output/<run-dir>/checkpoint-<N>

python3 tools/eval_vlm.py --data dataset/sft/test.jsonl       --vlm-model <served-name> --limit 50
python3 tools/eval_vlm.py --data dataset/sft/test_style.jsonl --vlm-model <served-name> --limit 50
```

**Run the tests** (needs `pytest`):

```bash
python3 -m pytest tools/
```

[`tools/README.md`](tools/README.md) documents every script in detail. The dataset and test results are also on [Google Drive](https://drive.google.com/drive/u/2/folders/1IH0BsKiXBXpeXbz2HgDPoz847xfoZ8MQ).

## The game

The game is where the model gets used: a 2D roguelike platformer built in **Godot 4.7**, with combat, upgrades and seven visual themes.

- **Inference mode:** draw a level on the built-in canvas and play it. Meanwhile, the model re-reads your sketch with some randomness (temperature 0.8) to prepare the next level, in a new theme and with more enemies, so one drawing is enough to keep playing.
- **Story mode:** a fixed campaign of seven levels that needs no model.

| | | |
|:---:|:---:|:---:|
| <img src="report/source/figs/run_4.png" width="260" alt="Desert level"> | <img src="report/source/figs/run_5.png" width="260" alt="Snow level"> | <img src="report/source/figs/run_7.png" width="260" alt="Factory level"> |

<p align="center"><em>Follow-up levels generated from the sketch at the top of this page.</em></p>

**To play:** open the project in Godot 4.7 and press **F5**. For inference mode, also start the sketch server and point it at the machine serving the model:

```bash
python3 tools/sketch_server.py --vlm-url http://<gpu-machine-ip>:8000/v1
```

The server also has a drawing page for browsers and tablets, at `http://<game-pc-ip>:8080`.

**Controls:** move with `A`/`D` or the arrow keys, jump with `Space` or `W`, attack with `J` or `Enter`, dash with `K` or `Shift`, block with `L`, and interact with `S` or `↓`.

## Repository layout

| Path | Contents |
|---|---|
| `tools/` | The machine learning pipeline: data generation, rendering, evaluation, conversion and serving, with tests |
| `docs/` | Level format, design documents and the feasibility study |
| `report/` | Report in English, with its LaTeX source |
| `scenes/`, `scripts/`, `assets/` | The Godot game |

## Authors

Manuel Ramírez Silva and Felipe Laffaye. Final project for *Advanced Computer Vision*, Universidad de San Andrés, 2026.

## Credits

- **Multi Platformer Tileset** by Diego "Shackhal" del Solar (CC0).
- **Tiny RPG Character Asset Pack** — used per its license.
- **Ability icons** by jfranci_px — used per the included license.
- **Alagard** pixel font by Hewett Tsoi.
