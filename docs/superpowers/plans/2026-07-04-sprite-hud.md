# Sprite HUD Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the text HUD with sprite hearts, a coin icon + count, and six locked ability-slot icons top-right.

**Architecture:** One-time PIL extraction creates `assets/icons/heart.png` + `coin.png`. `player.tscn`'s HUD gets three containers (Hearts, CoinRow, Slots); `player.gd` builds heart/slot TextureRects in code (heart count varies per character) and `_update_hud()` darkens lost hearts via modulate. Spec: `docs/superpowers/specs/2026-07-04-sprite-hud-design.md`.

**Tech Stack:** Godot 4.7 (flatpak), GDScript, python3 + PIL for the one-off extraction.

---

## Verified facts

- Heart sprite: `assets/items/coins-chests-etc-2-0-noborders.png` rect **(400, 225, 416, 240)** → 16×15 full red heart, white outline (visually confirmed).
- `assets/items/coin.png` is 14×14. Slot icons `assets/abilities/icons_slots_locked/<Color>Locked.png` are 16×16; colors: Red, Blue, Green, Yellow, Purple, White.
- `player.tscn` header is `[gd_scene load_steps=4 format=3]`; HUD is a CanvasLayer with two Labels (`Health`, `Coins`).
- `player.gd` references: `@onready var hud: Label = $HUD/Health`, `@onready var coin_hud: Label = $HUD/Coins`; `_update_hud()` writes both; `_ready` calls `_update_hud()` last.
- TextureRect enums (Godot 4): `expand_mode = 1` (EXPAND_IGNORE_SIZE), `stretch_mode = 5` (STRETCH_KEEP_ASPECT_CENTERED). `texture_filter = 1` = nearest.
- Game pixel scale is 3× → heart 48×45, slots 48×48, coin 42×42 on screen.

---

### Task 1: Extract the icons

**Files:**
- Create: `assets/icons/heart.png`, `assets/icons/coin.png` (+ Godot `.import` files)

- [ ] **Step 1: Extract heart, copy coin**

```bash
mkdir -p assets/icons
python3 - <<'EOF'
from PIL import Image
im = Image.open("assets/items/coins-chests-etc-2-0-noborders.png").convert("RGBA")
im.crop((400, 225, 416, 240)).save("assets/icons/heart.png")
print("heart.png", Image.open("assets/icons/heart.png").size)
EOF
cp assets/items/coin.png assets/icons/coin.png
```

Expected: `heart.png (16, 15)`.

- [ ] **Step 2: Generate .import files**

Run: `flatpak run org.godotengine.Godot --path "$(pwd)" --headless --import 2>&1 | grep -i error`
Expected: no errors; `assets/icons/*.png.import` now exist.

- [ ] **Step 3: Commit**

```bash
git add assets/icons
git commit -m "feat: extracted heart + coin UI icons"
```

---

### Task 2: Sprite HUD in player scene + script

**Files:**
- Modify: `scenes/player.tscn` (HUD section + header + ext_resource)
- Modify: `scripts/player.gd` (HUD refs, `_build_hud`, `_update_hud`)

- [ ] **Step 1: Update `scenes/player.tscn`**

a. Header: `[gd_scene load_steps=4 format=3]` → `[gd_scene load_steps=5 format=3]`.

b. After the Script ext_resource line, add:

```
[ext_resource type="Texture2D" path="res://assets/icons/coin.png" id="coin_icon"]
```

c. Replace everything from `[node name="Health" type="Label" parent="HUD"]` to the end of the `Coins` label (end of file) with:

```
[node name="Hearts" type="HBoxContainer" parent="HUD"]
offset_left = 16.0
offset_top = 12.0
offset_right = 400.0
offset_bottom = 60.0
theme_override_constants/separation = 6

[node name="CoinRow" type="HBoxContainer" parent="HUD"]
offset_left = 16.0
offset_top = 64.0
offset_right = 400.0
offset_bottom = 108.0
theme_override_constants/separation = 10

[node name="CoinIcon" type="TextureRect" parent="HUD/CoinRow"]
texture_filter = 1
custom_minimum_size = Vector2(42, 42)
expand_mode = 1
stretch_mode = 5
texture = ExtResource("coin_icon")

[node name="CoinCount" type="Label" parent="HUD/CoinRow"]
theme_override_colors/font_color = Color(1, 0.9, 0.3, 1)
theme_override_colors/font_outline_color = Color(0, 0, 0, 1)
theme_override_constants/outline_size = 6
theme_override_font_sizes/font_size = 28
text = "0"
vertical_alignment = 1

[node name="Slots" type="HBoxContainer" parent="HUD"]
anchors_preset = 1
anchor_left = 1.0
anchor_right = 1.0
offset_left = -340.0
offset_top = 12.0
offset_right = -16.0
offset_bottom = 60.0
grow_horizontal = 0
theme_override_constants/separation = 6
alignment = 2
```

- [ ] **Step 2: Update `scripts/player.gd`**

a. Replace

```gdscript
@onready var hud: Label = $HUD/Health
@onready var coin_hud: Label = $HUD/Coins
```

with

```gdscript
@onready var hearts_box: HBoxContainer = $HUD/Hearts
@onready var coin_count: Label = $HUD/CoinRow/CoinCount
@onready var slots_box: HBoxContainer = $HUD/Slots
```

b. Add below the `PROJECTILE` const:

```gdscript
const HEART_TEX := preload("res://assets/icons/heart.png")
const SLOT_COLORS := ["Red", "Blue", "Green", "Yellow", "Purple", "White"]
```

c. In `_ready`, insert `_build_hud()` on the line before `_update_hud()`.

d. Add after `_on_hitbox_body_entered`:

```gdscript
func _build_hud() -> void:
	for i in max_health:
		hearts_box.add_child(_icon_rect(HEART_TEX, Vector2(48, 45)))
	for color in SLOT_COLORS:
		var tex: Texture2D = load("res://assets/abilities/icons_slots_locked/%sLocked.png" % color)
		slots_box.add_child(_icon_rect(tex, Vector2(48, 48)))


static func _icon_rect(tex: Texture2D, size: Vector2) -> TextureRect:
	var r := TextureRect.new()
	r.texture = tex
	r.custom_minimum_size = size
	r.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	r.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	r.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	return r
```

e. Replace `_update_hud` with:

```gdscript
func _update_hud() -> void:
	# lost hearts stay visible, just darkened
	for i in hearts_box.get_child_count():
		hearts_box.get_child(i).modulate = Color.WHITE if i < health else Color(0.25, 0.25, 0.25)
	coin_count.text = str(Game.coins)
```

- [ ] **Step 3: Verify headless**

Run: `flatpak run org.godotengine.Godot --path "$(pwd)" --headless res://scenes/level002.tscn --quit-after 120 2>&1 | grep -i error`
Expected: no output.
Run: `flatpak run org.godotengine.Godot --path "$(pwd)" --headless --script res://tools/test_roster.gd`
Expected: `roster test: PASS`.

- [ ] **Step 4: Play-test**

Run: `flatpak run org.godotengine.Godot --path "$(pwd)"`
Expected: hearts row top-left (count matches character: swordsman 2, templar 4), coin icon + yellow number below, six colored locked slots top-right; taking a hit darkens the last heart; coins tick the number.

- [ ] **Step 5: Commit**

```bash
git add scenes/player.tscn scripts/player.gd
git commit -m "feat: sprite HUD with hearts, coin counter, ability slots"
```
