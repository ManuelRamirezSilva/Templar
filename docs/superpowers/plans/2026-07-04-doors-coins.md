# Next-Level Doors & Collectable Coins Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Exit doors advance through a runtime level playlist on interact (S/Down), and coins are collected on touch into a HUD counter.

**Architecture:** The `Game` autoload gains `playlist`/`level_index`/`coins` plus `start()` and `next_level()`. `door.gd` gets a `next_door` flag that calls `Game.next_level()`. A new `coin.tscn` (Area2D) replaces the decorative coin Sprite2Ds; pickup calls `collect_coin()` on the player, which updates a new HUD label. Spec: `docs/superpowers/specs/2026-07-04-doors-coins-design.md`.

**Tech Stack:** Godot 4.7 (flatpak), GDScript. No new dependencies.

---

## Verified codebase facts

- `door.gd` (Area2D, mask 2) already handles stand + `interact` (S/Down, exists in `project.godot`) → `change_scene_to_file(target_scene)`; empty target = decorative.
- ExitDoor blocks in level000/002/006/057 all read `door_texture = ExtResource("entry2")` then `target_scene = ""`. SaveDoors use `entry1`. level4's ExitDoor has `target_scene = "res://scenes/level5.tscn"` — level5 doesn't exist.
- Coin nodes are uniform across level000 (Coin1–8), level002 (Coin1–8), level057 (Coin1):

  ```
  [node name="CoinN" type="Sprite2D" parent="Items"]
  texture_filter = 1
  scale = Vector2(2, 2)
  position = Vector2(X, Y)
  texture = ExtResource("i_coin")
  ```

  All three levels declare `[ext_resource type="Texture2D" path="res://assets/items/coin.png" id="i_coin"]`. `coin.png` is 14×14.
- `scripts/game.gd` currently holds only `var character := "knight"`. `select.gd._pick()` sets `Game.character` and changes scene to level002 directly.
- Player HUD: single `Label` at `$HUD/Health` (offsets 16/12→300/50, font 28, outline 6), updated by `_update_hud()`. `_die()` awaits 1.5 s then `reload_current_scene()`.
- Verification commands: headless boot `flatpak run org.godotengine.Godot --path "$(pwd)" --headless --quit-after 2`; roster test `... --headless --script res://tools/test_roster.gd`.

---

### Task 1: Playlist + coins state in `Game`

**Files:**
- Modify: `scripts/game.gd` (full replacement below)

- [ ] **Step 1: Replace `scripts/game.gd` with:**

```gdscript
extends Node

# Selected playable character id (a key of Roster.PLAYERS).
# Set by the select screen; survives scene reloads on death.
var character := "knight"

# Level playlist: exit doors (next_door) advance through it. Filled by the
# select screen today; later by the VLM level-generation flow.
var playlist: Array[String] = []
var level_index := 0

# Coins collected this run. Carries across levels, reset on death.
var coins := 0


func start(levels: Array[String]) -> void:
	playlist = levels
	level_index = 0
	coins = 0
	if playlist.is_empty():
		get_tree().change_scene_to_file("res://scenes/select.tscn")
		return
	get_tree().change_scene_to_file(playlist[0])


func next_level() -> void:
	level_index += 1
	if level_index < playlist.size():
		get_tree().change_scene_to_file(playlist[level_index])
	else:
		# playlist exhausted (or level launched directly, e.g. F6) -> select
		playlist = []
		level_index = 0
		get_tree().change_scene_to_file("res://scenes/select.tscn")
```

- [ ] **Step 2: Verify headless boot**

Run: `flatpak run org.godotengine.Godot --path "$(pwd)" --headless --quit-after 2 2>&1 | grep -i error`
Expected: no output, exit 0.

- [ ] **Step 3: Commit**

```bash
git add scripts/game.gd
git commit -m "feat: level playlist + coin count in Game autoload"
```

---

### Task 2: `next_door` doors + select screen uses the playlist

**Files:**
- Modify: `scripts/door.gd`, `scripts/select.gd:27-29`
- Modify: `scenes/level000.tscn`, `scenes/level002.tscn`, `scenes/level006.tscn`, `scenes/level057.tscn`, `scenes/level4.tscn` (ExitDoor lines)

- [ ] **Step 1: Replace `scripts/door.gd` with:**

```gdscript
extends Area2D
## A portal door: stand on it and press "interact" (S / Down).
## target_scene set = go there; next_door = advance Game's playlist;
## neither = decorative (e.g. a save point with nowhere to go yet).

@export_file("*.tscn") var target_scene: String = ""
@export var next_door := false
@export var door_texture: Texture2D

var _player_inside := false


func _ready() -> void:
	if door_texture:
		$Sprite2D.texture = door_texture
	body_entered.connect(func(b): if b.is_in_group("player"): _player_inside = true)
	body_exited.connect(func(b): if b.is_in_group("player"): _player_inside = false)


func _process(_delta: float) -> void:
	if not _player_inside or not Input.is_action_just_pressed("interact"):
		return
	if target_scene != "":
		get_tree().change_scene_to_file(target_scene)
	elif next_door:
		Game.next_level()
```

- [ ] **Step 2: In `scripts/select.gd`, change `_pick` to:**

```gdscript
func _pick(id: String) -> void:
	Game.character = id
	Game.start(["res://scenes/level002.tscn"])
```

- [ ] **Step 3: Mark the ExitDoors**

In each of `scenes/level000.tscn`, `scenes/level002.tscn`, `scenes/level006.tscn`, `scenes/level057.tscn`, replace (only in the **ExitDoor** block — the SaveDoor uses `entry1`):

```
door_texture = ExtResource("entry2")
target_scene = ""
```

with:

```
door_texture = ExtResource("entry2")
next_door = true
```

In `scenes/level4.tscn`, replace the line `target_scene = "res://scenes/level5.tscn"` with `next_door = true`.

- [ ] **Step 4: Verify headless boot**

Run: `flatpak run org.godotengine.Godot --path "$(pwd)" --headless --quit-after 2 2>&1 | grep -i error`
Expected: no output.

- [ ] **Step 5: Commit**

```bash
git add scripts/door.gd scripts/select.gd scenes/level000.tscn scenes/level002.tscn scenes/level006.tscn scenes/level057.tscn scenes/level4.tscn
git commit -m "feat: next_door doors advance the Game playlist"
```

---

### Task 3: Collectable coins

**Files:**
- Create: `scripts/coin.gd`, `scenes/coin.tscn`
- Modify: `scripts/player.gd` (two additions), `scenes/player.tscn` (HUD label)
- Modify: `scenes/level000.tscn`, `scenes/level002.tscn`, `scenes/level057.tscn` (coin nodes)

- [ ] **Step 1: Write `scripts/coin.gd`**

```gdscript
extends Area2D
# Touch pickup: bumps Game.coins via the player, then disappears.


func _ready() -> void:
	body_entered.connect(_on_body_entered)


func _on_body_entered(body: Node) -> void:
	if body.has_method("collect_coin"):
		body.collect_coin()
		queue_free()
```

- [ ] **Step 2: Write `scenes/coin.tscn`**

```
[gd_scene load_steps=3 format=3]

[ext_resource type="Script" path="res://scripts/coin.gd" id="1"]
[ext_resource type="Texture2D" path="res://assets/items/coin.png" id="2"]

[sub_resource type="CircleShape2D" id="shape"]
radius = 14.0

[node name="Coin" type="Area2D"]
collision_layer = 0
collision_mask = 2
script = ExtResource("1")

[node name="Sprite2D" type="Sprite2D" parent="."]
texture_filter = 1
scale = Vector2(2, 2)
texture = ExtResource("2")

[node name="CollisionShape2D" type="CollisionShape2D" parent="."]
shape = SubResource("shape")
```

- [ ] **Step 3: Player pickup + HUD**

In `scripts/player.gd`:

a. Change the `@onready` block to add the coins label:

```gdscript
@onready var hud: Label = $HUD/Health
@onready var coin_hud: Label = $HUD/Coins
```

b. Add after `take_damage`:

```gdscript
func collect_coin() -> void:
	Game.coins += 1
	_update_hud()
```

c. In `_die()`, add `Game.coins = 0` as the first line (death forfeits the run's coins).

d. Extend `_update_hud`:

```gdscript
func _update_hud() -> void:
	hud.text = "HP " + "♥".repeat(max(health, 0))
	coin_hud.text = "Coins: %d" % Game.coins
```

In `scenes/player.tscn`, add after the `Health` label node:

```
[node name="Coins" type="Label" parent="HUD"]
offset_left = 16.0
offset_top = 52.0
offset_right = 300.0
offset_bottom = 90.0
theme_override_colors/font_color = Color(1, 0.9, 0.3, 1)
theme_override_colors/font_outline_color = Color(0, 0, 0, 1)
theme_override_constants/outline_size = 6
theme_override_font_sizes/font_size = 28
text = "Coins: 0"
```

- [ ] **Step 4: Convert decorative coins to pickups (scripted)**

Run this from the repo root (mechanical rewrite of 17 identical blocks across 3 files):

```bash
python3 - <<'EOF'
import re

for f in ["scenes/level000.tscn", "scenes/level002.tscn", "scenes/level057.tscn"]:
    s = open(f).read()
    s = s.replace(
        '[ext_resource type="Texture2D" path="res://assets/items/coin.png" id="i_coin"]',
        '[ext_resource type="Texture2D" path="res://assets/items/coin.png" id="i_coin"]\n'
        '[ext_resource type="PackedScene" path="res://scenes/coin.tscn" id="coin"]')
    s, n = re.subn(
        r'\[node name="(Coin\d+)" type="Sprite2D" parent="Items"\]\n'
        r'texture_filter = 1\n'
        r'scale = Vector2\(2, 2\)\n'
        r'position = (Vector2\([^)]*\))\n'
        r'texture = ExtResource\("i_coin"\)\n',
        r'[node name="\1" parent="Items" instance=ExtResource("coin")]\nposition = \2\n',
        s)
    s = re.sub(r'load_steps=(\d+)',
               lambda m: 'load_steps=%d' % (int(m.group(1)) + 1), s, count=1)
    open(f, "w").write(s)
    print(f, "coins converted:", n)
EOF
```

Expected output: `level000 ... 8`, `level002 ... 8`, `level057 ... 1`. (The now-unused `i_coin` ext_resource declaration is harmless and left in place.)

- [ ] **Step 5: Verify**

Run: `flatpak run org.godotengine.Godot --path "$(pwd)" --headless res://scenes/level002.tscn --quit-after 120 2>&1 | grep -i "error"`
Expected: no output.
Run the roster test: `flatpak run org.godotengine.Godot --path "$(pwd)" --headless --script res://tools/test_roster.gd`
Expected: `roster test: PASS`.

- [ ] **Step 6: Play-test**

Run: `flatpak run org.godotengine.Godot --path "$(pwd)"`
Expected: pick a character → touch a coin → "Coins: 1"; die → HUD shows "Coins: 0" after respawn; stand on the ExitDoor, press `S` → back to the select screen (playlist of one).

- [ ] **Step 7: Commit**

```bash
git add scripts/coin.gd scenes/coin.tscn scripts/player.gd scenes/player.tscn scenes/level000.tscn scenes/level002.tscn scenes/level057.tscn
git commit -m "feat: collectable coins with HUD counter"
```
