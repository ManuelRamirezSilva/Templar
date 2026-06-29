# Level dataset pipeline (Sub-project A)

Produces paired `(whole-level screenshot, ground-truth JSON)` for the
sketch → VLM → JSON work.

## Run the whole pipeline

```bash
# 1. generate N valid levels (deterministic for a given seed)
python3 tools/gen_levels.py --n 200 --seed 42 --out dataset/levels

# 2. convert each spec to a .tscn (rejects malformed specs)
python3 tools/build_dataset.py

# 3. render each level to a full PNG  (windowed, NOT --headless)
godot --path . res://tools/capture.tscn
```

Output: `dataset/levelNNN.png` + `dataset/levelNNN.json` pairs.
`dataset/` is git-ignored — it is fully reproducible from the seed.

Generated levels have varied-height ground, 2D solid chunks and floating islands,
and **no decorative props** (props are added downstream with the background).

If Godot is installed as a Flatpak, step 3 is:

```bash
flatpak run org.godotengine.Godot --path "$(pwd)" res://tools/capture.tscn
```

## Adding hand-designed (agent-authored) levels

For realistic design variety alongside the procedural bulk, have an agent
author level specs using `docs/environment/level_tscn_format.md` (section 7
schema) and `docs/environment/level_design_patterns.md`. Save each as
`dataset/levels/levelNNN.json`. They go through the same steps 2–3 and are
validated by the converter.

## Tests

```bash
python3 tools/test_gen_levels.py
python3 tools/test_build_dataset.py
```
