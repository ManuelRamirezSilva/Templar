# Playable Characters & Harder Enemies Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Grow the game from 1 playable character + 1 enemy to 9 playable characters + 11 enemy types, data-driven from one config file, with a character-select screen.

**Architecture:** One roster dictionary (`roster.gd`) holds all stats. A runtime builder (`frames.gd`) slices the uniform 100×100 spritesheet strips into `SpriteFrames`, so no hand-authored `.tres`. `player.gd` and `enemy.gd` stay the only actor scripts, parameterized by roster entries. One shared projectile scene serves player archers/casters and the Skeleton Archer. Spec: `docs/superpowers/specs/2026-07-04-characters-enemies-design.md`.

**Tech Stack:** Godot 4.7 (flatpak `org.godotengine.Godot`), GDScript. No new dependencies.

---

## Verified codebase facts (do not re-derive)

- Collision layers: **1 = world, 2 = player, 4 = enemy**. Player `Hitbox` Area2D has mask 4; enemy `DamageArea` has mask 2.
- Input actions in `project.godot`: `move_left`, `move_right`, `jump`, `attack`, `dash`, `block`, `interact`. Main scene is currently `res://scenes/level002.tscn`. There is **no `[autoload]` section yet**.
- Every character sheet is a horizontal strip of square 100×100 frames at
  `res://assets/characters/Characters(100x100)/<Name>/<Name>/<Name>-<Anim>.png`.
  Frame count = width ÷ height.
- Naming quirks (all verified on disk): Wizard death sheet is `Wizard-DEATH.png`; Swordsman's third attack is `Swordsman-Attack3.png` (no zero); Knight Templar and Lancer use `Walk01.png`/`Walk02.png`; Priest and Skeleton Archer have a single `-Attack.png`; only Knight has `-Jump.png`; Block exists for Knight, Knight Templar, Armored Orc, Skeleton, Orc rider.
- Projectile sprites: `res://assets/characters/Arrow(Projectile)/Arrow01(32x32).png` (32×32, 1 frame), `res://assets/characters/Magic(Projectile)/Wizard-Attack01_Effect.png` (1000×100, 10 frames), `res://assets/characters/Magic(Projectile)/Priest-Attack_effect.png` (500×100, 5 frames). The generic square-frame slicer handles all three.
- Animation speeds used by the existing `knight_frames.tres` (replicate): idle 8, walk 12, jump 12, attack 14, attack2 16, attack3 16, block 12, hurt 10, death 8. Only `idle` and `walk` loop.
- `knight_frames.tres` / `slime_frames.tres` are referenced **only** by `player.tscn` / `enemy.tscn` — safe to delete once those scenes stop referencing them.
- `take_damage()` is called only from `scripts/enemy.gd`; adding a default-valued parameter breaks nothing.
- Generated dataset scenes (`scenes/_dataset/*.tscn`, git-ignored) instance `player.tscn`/`enemy.tscn`; runtime frame building keeps them working (enemy `kind` defaults to `"slime"`, `Game.character` defaults to `"knight"`).
- Godot run command: `flatpak run org.godotengine.Godot --path "$(pwd)" ...` (version 4.7.stable, verified working).
- `scripts/player.gd` currently: melee 3-hit combo via `Hitbox` window, block, dash, double-jump, `take_damage()`, HUD label. `scripts/enemy.gd`: slime wander (ThinkTimer picks -1/0/1), contact damage via `DamageArea`, `hit(dmg)`.

**Deliberate simplification (differs from spec wording):** chaser enemies play their attack animation as the tell, but damage stays contact-based via the existing `DamageArea` — no separate melee-window Area2D. The DamageArea already covers the player at attack range; a second area would duplicate it. Marked with a `ponytail:` comment in code.

**Branch:** work directly on the current branch (`vlm-screenshot-spike`, which already carries the spec commit).

---

### Task 1: `Game` autoload

**Files:**
- Create: `scripts/game.gd`
- Modify: `project.godot` (add `[autoload]` section)

- [ ] **Step 1: Create the autoload script**

`scripts/game.gd`:

```gdscript
extends Node

# Selected playable character id (a key of Roster.PLAYERS).
# Set by the select screen; survives scene reloads on death.
var character := "knight"
```

- [ ] **Step 2: Register it in `project.godot`**

Insert between the `[input]` section's end and `[physics]` (exact position doesn't matter; alphabetical section order is conventional):

```ini
[autoload]

Game="*res://scripts/game.gd"
```

- [ ] **Step 3: Verify the project still parses**

Run: `flatpak run org.godotengine.Godot --path "$(pwd)" --headless --quit-after 2`
Expected: exits without script errors (import chatter is fine).

- [ ] **Step 4: Commit**

```bash
git add scripts/game.gd project.godot
git commit -m "feat: Game autoload holding selected character"
```

---

### Task 2: Frames builder + roster + headless test

**Files:**
- Create: `scripts/frames.gd`, `scripts/roster.gd`
- Test: `tools/test_roster.gd`

- [ ] **Step 1: Write the failing test**

`tools/test_roster.gd`:

```gdscript
extends SceneTree
# Headless check: every roster entry builds valid SpriteFrames and required
# animations exist with >0 frames; projectile sheets load.
# Run: flatpak run org.godotengine.Godot --path "$(pwd)" --headless --script res://tools/test_roster.gd

const RosterC = preload("res://scripts/roster.gd")
const FramesC = preload("res://scripts/frames.gd")


func _init() -> void:
	var fails := 0
	for id in RosterC.PLAYERS:
		var cfg: Dictionary = RosterC.PLAYERS[id]
		var need := ["idle", "walk", "jump", "attack", "hurt", "death"]
		if cfg.block:
			need.append("block")
		if cfg.combo >= 2:
			need.append("attack2")
		if cfg.combo >= 3:
			need.append("attack3")
		fails += _check("player " + id, cfg.dir, need)
		if cfg.ranged and not ResourceLoader.exists(cfg.projectile.sheet):
			printerr("FAIL player %s: projectile sheet missing: %s" % [id, cfg.projectile.sheet])
			fails += 1
	for id in RosterC.ENEMIES:
		var cfg: Dictionary = RosterC.ENEMIES[id]
		fails += _check("enemy " + id, cfg.dir, ["idle", "walk", "attack", "hurt", "death"])
		if cfg.get("behavior") == "ranged" and not ResourceLoader.exists(cfg.projectile.sheet):
			printerr("FAIL enemy %s: projectile sheet missing: %s" % [id, cfg.projectile.sheet])
			fails += 1
	print("roster test: " + ("PASS" if fails == 0 else "%d FAILURES" % fails))
	quit(1 if fails > 0 else 0)


func _check(label: String, dir: String, need: Array) -> int:
	var sf := FramesC.build(dir)
	var bad := 0
	for anim in need:
		if not sf.has_animation(anim) or sf.get_frame_count(anim) == 0:
			printerr("FAIL %s: missing animation '%s'" % [label, anim])
			bad += 1
	return bad
```

- [ ] **Step 2: Run it to verify it fails**

Run: `flatpak run org.godotengine.Godot --path "$(pwd)" --headless --script res://tools/test_roster.gd; echo "exit=$?"`
Expected: FAILS — cannot preload `res://scripts/roster.gd` (doesn't exist yet), non-zero exit.

- [ ] **Step 3: Write `scripts/frames.gd`**

```gdscript
class_name Frames
# Builds SpriteFrames at runtime from the asset pack's uniform spritesheet
# strips (square frames, count = width / height). Replaces hand-authored .tres.

# canonical animation -> filename suffix variants found in the pack
const VARIANTS := {
	"idle": ["Idle"],
	"walk": ["Walk", "Walk01"],
	"jump": ["Jump"],
	"attack": ["Attack01", "Attack"],
	"attack2": ["Attack02"],
	"attack3": ["Attack03", "Attack3"],
	"block": ["Block"],
	"hurt": ["Hurt"],
	"death": ["Death", "DEATH"],
}
const SPEEDS := {
	"idle": 8.0, "walk": 12.0, "jump": 12.0, "attack": 14.0, "attack2": 16.0,
	"attack3": 16.0, "block": 12.0, "hurt": 10.0, "death": 8.0,
}
const LOOPING := ["idle", "walk"]


# dir e.g. "res://assets/characters/Characters(100x100)/Wizard/Wizard";
# sheets inside are named "<dir basename>-<Variant>.png"
static func build(dir: String) -> SpriteFrames:
	var prefix := dir.get_file()
	var sf := SpriteFrames.new()
	for anim in VARIANTS:
		for variant in VARIANTS[anim]:
			var path := "%s/%s-%s.png" % [dir, prefix, variant]
			if ResourceLoader.exists(path):
				add_strip(sf, anim, path, anim in LOOPING, SPEEDS[anim])
				break
	# characters without a Jump sheet reuse the first walk frame
	if not sf.has_animation("jump") and sf.has_animation("walk"):
		sf.add_animation("jump")
		sf.set_animation_speed("jump", SPEEDS["jump"])
		sf.set_animation_loop("jump", false)
		sf.add_frame("jump", sf.get_frame_texture("walk", 0))
	if sf.has_animation("default"):
		sf.remove_animation("default")
	return sf


static func add_strip(sf: SpriteFrames, anim: String, path: String, loop: bool, fps := 12.0) -> void:
	var tex: Texture2D = load(path)
	if tex == null:
		push_warning("Frames: missing sheet " + path)
		return
	var size := tex.get_height()
	var count := int(tex.get_width() / size)
	if not sf.has_animation(anim):
		sf.add_animation(anim)
	sf.set_animation_speed(anim, fps)
	sf.set_animation_loop(anim, loop)
	for i in count:
		var at := AtlasTexture.new()
		at.atlas = tex
		at.region = Rect2(i * size, 0, size, size)
		sf.add_frame(anim, at)
```

- [ ] **Step 4: Write `scripts/roster.gd`**

```gdscript
class_name Roster
# The single source of truth for every playable character and enemy type.
# ponytail: stat numbers are first-pass guesses — tune in-engine, not here.

const CHARS := "res://assets/characters/Characters(100x100)"

const ARROW := {
	"sheet": "res://assets/characters/Arrow(Projectile)/Arrow01(32x32).png",
	"speed": 900.0, "scale": 2.0,
}
const WIZARD_BOLT := {
	"sheet": "res://assets/characters/Magic(Projectile)/Wizard-Attack01_Effect.png",
	"speed": 700.0, "scale": 2.0,
}
const PRIEST_BOLT := {
	"sheet": "res://assets/characters/Magic(Projectile)/Priest-Attack_effect.png",
	"speed": 700.0, "scale": 2.0,
}

# player fields: dir, speed, hp, combo (1-3), block, ranged
# optional: reach (hitbox x multiplier), damage (base, default 1), projectile
const PLAYERS := {
	"knight": {"dir": CHARS + "/Knight/Knight", "speed": 330.0, "hp": 3,
		"combo": 3, "block": true, "ranged": false},
	"templar": {"dir": CHARS + "/Knight Templar/Knight Templar", "speed": 320.0,
		"hp": 4, "combo": 3, "block": true, "ranged": false},
	"swordsman": {"dir": CHARS + "/Swordsman/Swordsman", "speed": 380.0, "hp": 2,
		"combo": 3, "block": false, "ranged": false},
	"soldier": {"dir": CHARS + "/Soldier/Soldier", "speed": 340.0, "hp": 3,
		"combo": 3, "block": false, "ranged": false},
	"lancer": {"dir": CHARS + "/Lancer/Lancer", "speed": 330.0, "hp": 3,
		"combo": 3, "block": false, "ranged": false, "reach": 1.6},
	"axeman": {"dir": CHARS + "/Armored Axeman/Armored Axeman", "speed": 260.0,
		"hp": 4, "combo": 3, "block": false, "ranged": false, "damage": 2},
	"archer": {"dir": CHARS + "/Archer/Archer", "speed": 360.0, "hp": 2,
		"combo": 1, "block": false, "ranged": true, "projectile": ARROW},
	"wizard": {"dir": CHARS + "/Wizard/Wizard", "speed": 300.0, "hp": 2,
		"combo": 1, "block": false, "ranged": true, "projectile": WIZARD_BOLT},
	"priest": {"dir": CHARS + "/Priest/Priest", "speed": 300.0, "hp": 3,
		"combo": 1, "block": false, "ranged": true, "projectile": PRIEST_BOLT},
}

# enemy fields: dir, behavior (wander|chase|ranged), speed, hp, damage
# chase/ranged also use: aggro, atk_range, cooldown; ranged uses projectile
const ENEMIES := {
	"slime": {"dir": CHARS + "/Slime/Slime", "behavior": "wander",
		"speed": 70.0, "hp": 2, "damage": 1},
	"orc": {"dir": CHARS + "/Orc/Orc", "behavior": "chase", "speed": 110.0,
		"hp": 3, "damage": 1, "aggro": 350.0, "atk_range": 70.0, "cooldown": 1.2},
	"elite_orc": {"dir": CHARS + "/Elite Orc/Elite Orc", "behavior": "chase",
		"speed": 120.0, "hp": 5, "damage": 2, "aggro": 400.0, "atk_range": 80.0,
		"cooldown": 1.4},
	"orc_rider": {"dir": CHARS + "/Orc rider/Orc rider", "behavior": "chase",
		"speed": 170.0, "hp": 4, "damage": 1, "aggro": 450.0, "atk_range": 80.0,
		"cooldown": 1.0},
	"skeleton": {"dir": CHARS + "/Skeleton/Skeleton", "behavior": "chase",
		"speed": 100.0, "hp": 2, "damage": 1, "aggro": 350.0, "atk_range": 70.0,
		"cooldown": 1.0},
	"greatsword_skeleton": {"dir": CHARS + "/Greatsword Skeleton/Greatsword Skeleton",
		"behavior": "chase", "speed": 90.0, "hp": 4, "damage": 2, "aggro": 350.0,
		"atk_range": 90.0, "cooldown": 1.6},
	"armored_orc": {"dir": CHARS + "/Armored Orc/Armored Orc", "behavior": "chase",
		"speed": 60.0, "hp": 6, "damage": 2, "aggro": 300.0, "atk_range": 70.0,
		"cooldown": 1.8},
	"armored_skeleton": {"dir": CHARS + "/Armored Skeleton/Armored Skeleton",
		"behavior": "chase", "speed": 60.0, "hp": 6, "damage": 2, "aggro": 300.0,
		"atk_range": 70.0, "cooldown": 1.8},
	"werewolf": {"dir": CHARS + "/Werewolf/Werewolf", "behavior": "chase",
		"speed": 200.0, "hp": 2, "damage": 1, "aggro": 500.0, "atk_range": 60.0,
		"cooldown": 0.8},
	"werebear": {"dir": CHARS + "/Werebear/Werebear", "behavior": "chase",
		"speed": 160.0, "hp": 5, "damage": 2, "aggro": 450.0, "atk_range": 90.0,
		"cooldown": 1.5},
	"skeleton_archer": {"dir": CHARS + "/Skeleton Archer/Skeleton Archer",
		"behavior": "ranged", "speed": 60.0, "hp": 2, "damage": 1, "aggro": 600.0,
		"atk_range": 0.0, "cooldown": 2.0, "projectile": ARROW},
}
```

- [ ] **Step 5: Run the test to verify it passes**

Run: `flatpak run org.godotengine.Godot --path "$(pwd)" --headless --script res://tools/test_roster.gd; echo "exit=$?"`
Expected: `roster test: PASS`, `exit=0`. If any `FAIL ...: missing animation` prints, the variant list in `frames.gd` doesn't match a sheet name — fix `VARIANTS`, not the assets.

- [ ] **Step 6: Commit**

```bash
git add scripts/frames.gd scripts/roster.gd tools/test_roster.gd
git commit -m "feat: character/enemy roster + runtime SpriteFrames builder with headless test"
```

---

### Task 3: Shared projectile

**Files:**
- Create: `scripts/projectile.gd`, `scenes/projectile.tscn`

- [ ] **Step 1: Write `scripts/projectile.gd`**

```gdscript
extends Area2D
# One projectile for everyone: arrows and magic bolts, player- or enemy-fired.
# The spawner calls setup() before add_child().

var dir := Vector2.RIGHT
var speed := 700.0
var damage := 1
var from_player := true


func setup(pcfg: Dictionary, direction: Vector2, player_shot: bool, dmg: int) -> void:
	dir = direction.normalized()
	speed = pcfg.get("speed", 700.0)
	damage = dmg
	from_player = player_shot
	rotation = dir.angle()
	# world is layer 1; hit enemies (4) when player-fired, the player (2) otherwise
	collision_mask = (1 | 4) if player_shot else (1 | 2)
	var sf := SpriteFrames.new()
	Frames.add_strip(sf, "fly", pcfg.sheet, true)
	sf.remove_animation("default")
	var spr: AnimatedSprite2D = $AnimatedSprite2D
	spr.sprite_frames = sf
	spr.scale = Vector2.ONE * pcfg.get("scale", 2.0)
	spr.play("fly")


func _ready() -> void:
	body_entered.connect(_on_body_entered)
	get_tree().create_timer(3.0).timeout.connect(queue_free)


func _physics_process(delta: float) -> void:
	position += dir * speed * delta


func _on_body_entered(body: Node) -> void:
	# collision_mask already restricts contacts to world + the right target
	if from_player and body.has_method("hit"):
		body.hit(damage)
	elif not from_player and body.has_method("take_damage"):
		body.take_damage(damage)
	queue_free()
```

Note: `$AnimatedSprite2D` is safe inside `setup()` even before `_ready()` because the scene is instantiated (children exist) before the spawner calls it.

- [ ] **Step 2: Write `scenes/projectile.tscn`**

```
[gd_scene load_steps=3 format=3]

[ext_resource type="Script" path="res://scripts/projectile.gd" id="1"]

[sub_resource type="CircleShape2D" id="shape"]
radius = 8.0

[node name="Projectile" type="Area2D"]
collision_layer = 0
collision_mask = 5
script = ExtResource("1")

[node name="AnimatedSprite2D" type="AnimatedSprite2D" parent="."]
texture_filter = 1

[node name="CollisionShape2D" type="CollisionShape2D" parent="."]
shape = SubResource("shape")
```

- [ ] **Step 3: Verify the project still parses**

Run: `flatpak run org.godotengine.Godot --path "$(pwd)" --headless --quit-after 2`
Expected: no script errors.

- [ ] **Step 4: Commit**

```bash
git add scripts/projectile.gd scenes/projectile.tscn
git commit -m "feat: shared projectile scene for arrows and magic bolts"
```

---

### Task 4: Data-driven player (melee + ranged)

**Files:**
- Modify: `scripts/player.gd` (full replacement below)
- Modify: `scenes/player.tscn` (drop the .tres reference)
- Delete: `scenes/knight_frames.tres`

- [ ] **Step 1: Replace `scripts/player.gd` with:**

```gdscript
extends CharacterBody2D

const JUMP_VELOCITY := -560.0
const GRAVITY := 1400.0
const INVINCIBLE_TIME := 1.0
const STAGGER_TIME := 0.3
const JUMP_WINDUP := 0.1        # jump anim plays this long before liftoff
const KNOCKBACK := Vector2(260, -260)
const FALL_LIMIT := 1400.0      # past this depth you fell into a pit -> respawn
const MAX_AIR_JUMPS := 1        # extra mid-air jumps (1 = double jump)
const DASH_SPEED := 900.0
const DASH_TIME := 0.18         # ponytail: dash feel — tune DASH_* in-engine
const DASH_COOLDOWN := 0.5
const PROJECTILE := preload("res://scenes/projectile.tscn")

@onready var sprite: AnimatedSprite2D = $AnimatedSprite2D
@onready var hitbox: Area2D = $Hitbox
@onready var hud: Label = $HUD/Health

# per-character config, applied from Roster.PLAYERS[Game.character] in _ready
var cfg: Dictionary
var speed := 330.0
var max_health := 3
var max_combo := 3
var can_block := false
var ranged := false
var base_damage := 1

var attacking := false
var dead := false
var health := 3
var stagger_t := 0.0
var invincible_t := 0.0
var jump_windup_t := 0.0
var blink_t := 0.0
var air_jumps_left := 0
var dash_t := 0.0
var dash_cd_t := 0.0
var dash_dir := 1.0
var blocking := false
var combo_step := 0          # 0 idle, 1 attack, 2 attack2, 3 attack3
var combo_buffer := false    # next combo hit queued during the current swing
var current_damage := 1


func _ready() -> void:
	add_to_group("player")
	if not Roster.PLAYERS.has(Game.character):
		push_error("unknown character '%s', falling back to knight" % Game.character)
	cfg = Roster.PLAYERS.get(Game.character, Roster.PLAYERS["knight"])
	sprite.sprite_frames = Frames.build(cfg.dir)
	speed = cfg.speed
	max_health = cfg.hp
	health = max_health
	max_combo = cfg.combo
	can_block = cfg.block
	ranged = cfg.ranged
	base_damage = cfg.get("damage", 1)
	hitbox.position.x = 30.0 * cfg.get("reach", 1.0)
	sprite.play("idle")
	hitbox.monitoring = false
	sprite.animation_finished.connect(_on_anim_finished)
	hitbox.body_entered.connect(_on_hitbox_body_entered)
	_update_hud()


func _physics_process(delta: float) -> void:
	if is_on_floor():
		air_jumps_left = MAX_AIR_JUMPS
	else:
		velocity.y += GRAVITY * delta

	# fell off the world into a pit -> die / respawn
	if not dead and position.y > FALL_LIMIT:
		_die()
		return

	_tick_invincibility(delta)

	if dead:
		velocity.x = move_toward(velocity.x, 0, speed)
		move_and_slide()
		return

	if stagger_t > 0.0:
		stagger_t -= delta
		velocity.x = move_toward(velocity.x, 0, speed * 0.05)
		move_and_slide()
		return

	if dash_cd_t > 0.0:
		dash_cd_t -= delta

	# dash: a fixed-duration horizontal burst, gravity suspended
	if dash_t > 0.0:
		dash_t -= delta
		velocity = Vector2(dash_dir * DASH_SPEED, 0.0)
		move_and_slide()
		if dash_t <= 0.0:
			dash_cd_t = DASH_COOLDOWN
		return
	if Input.is_action_just_pressed("dash") and dash_cd_t <= 0.0:
		dash_dir = -1.0 if sprite.flip_h else 1.0
		var ddir := Input.get_axis("move_left", "move_right")
		if ddir != 0.0:
			dash_dir = signf(ddir)
			sprite.flip_h = ddir < 0.0
		dash_t = DASH_TIME
		_cancel_attack()
		sprite.play("jump")
		velocity = Vector2(dash_dir * DASH_SPEED, 0.0)
		move_and_slide()
		return

	# block: a rooted defensive stance; negates damage in take_damage()
	if can_block and is_on_floor() and not attacking and Input.is_action_pressed("block"):
		blocking = true
		velocity.x = 0.0
		sprite.play("block")
		move_and_slide()
		return
	blocking = false

	# wind up the ground jump: anim plays first, liftoff a beat later.
	# in mid-air, spend an air jump instantly (a wind-up airborne feels wrong)
	if jump_windup_t > 0.0:
		jump_windup_t -= delta
		if jump_windup_t <= 0.0 and is_on_floor():
			velocity.y = JUMP_VELOCITY
	elif Input.is_action_just_pressed("jump"):
		if is_on_floor():
			jump_windup_t = JUMP_WINDUP
			_cancel_attack()
			sprite.play("jump")
		elif air_jumps_left > 0:
			velocity.y = JUMP_VELOCITY
			air_jumps_left -= 1
			_cancel_attack()
			sprite.play("jump")

	if Input.is_action_just_pressed("attack"):
		if attacking:
			if not ranged and combo_step < max_combo:
				combo_buffer = true
		elif ranged:
			_shoot()
		else:
			combo_step = 1
			_do_attack_step()

	var dir := Input.get_axis("move_left", "move_right")
	# you can move freely while attacking, on the ground or in the air
	velocity.x = dir * speed
	if dir != 0:
		sprite.flip_h = dir < 0
		hitbox.position.x = abs(hitbox.position.x) * (-1 if dir < 0 else 1)

	move_and_slide()
	_update_anim(dir)


func _tick_invincibility(delta: float) -> void:
	if dead or invincible_t <= 0.0:
		return
	invincible_t -= delta
	blink_t += delta
	modulate.a = 0.35 if int(blink_t * 12) % 2 == 0 else 1.0
	if invincible_t <= 0.0:
		modulate.a = 1.0


func _cancel_attack() -> void:
	# Force-end an in-progress swing. Call this whenever something interrupts the
	# attack animation (jump, dash, hit) — otherwise its animation_finished never
	# fires and `attacking` stays stuck true, freezing all further animation.
	attacking = false
	hitbox.monitoring = false
	combo_step = 0
	combo_buffer = false


func _do_attack_step() -> void:
	# combo: step 1 = attack, 2 = attack2, 3 = attack3 (heavier hit)
	attacking = true
	hitbox.monitoring = true
	current_damage = base_damage + (1 if combo_step == 3 else 0)
	sprite.play("attack" if combo_step == 1 else "attack%d" % combo_step)


func _shoot() -> void:
	attacking = true
	sprite.play("attack")
	var facing := -1.0 if sprite.flip_h else 1.0
	var p := PROJECTILE.instantiate()
	p.setup(cfg.projectile, Vector2(facing, 0.0), true, base_damage)
	p.position = position + Vector2(facing * 40.0, -30.0)
	get_parent().add_child(p)


func _on_anim_finished() -> void:
	if sprite.animation in ["attack", "attack2", "attack3"]:
		if combo_buffer and combo_step < max_combo:
			combo_buffer = false
			combo_step += 1
			_do_attack_step()
		else:
			attacking = false
			hitbox.monitoring = false
			combo_step = 0
			combo_buffer = false


func _update_anim(dir: float) -> void:
	if attacking:
		return
	if jump_windup_t > 0.0 or not is_on_floor():
		sprite.play("jump")
	elif dir != 0:
		sprite.play("walk")
	else:
		sprite.play("idle")


func _on_hitbox_body_entered(body: Node) -> void:
	if body.is_in_group("enemy") and body.has_method("hit"):
		body.hit(current_damage)


func take_damage(amount := 1) -> void:
	if invincible_t > 0.0 or dead:
		return
	if blocking:
		# guarded: no damage, just a small shove backward
		velocity.x = KNOCKBACK.x * 0.3 * (1.0 if sprite.flip_h else -1.0)
		return
	health -= amount
	_update_hud()
	# a hit cancels any in-progress attack, else `attacking` stays stuck true
	# (its anim never finishes) and locks horizontal movement afterwards
	_cancel_attack()
	jump_windup_t = 0.0
	velocity = Vector2(KNOCKBACK.x * (1.0 if sprite.flip_h else -1.0), KNOCKBACK.y)
	if health <= 0:
		_die()
		return
	invincible_t = INVINCIBLE_TIME
	stagger_t = STAGGER_TIME
	blink_t = 0.0
	sprite.play("hurt")


func _die() -> void:
	dead = true
	invincible_t = 999.0
	hitbox.monitoring = false
	sprite.play("death")
	await get_tree().create_timer(1.5).timeout
	get_tree().reload_current_scene()


func _update_hud() -> void:
	hud.text = "HP " + "♥".repeat(max(health, 0))
```

Diff vs the old file, for review sanity: `SPEED`/`MAX_HEALTH` consts → `speed`/`max_health` vars from cfg; `_ready` applies roster config and builds frames; attack input gains the ranged branch; `_do_attack_step` uses `base_damage`; new `_shoot()`; block gated on `can_block`; combo capped at `max_combo`; `take_damage(amount := 1)`. Everything else is unchanged.

- [ ] **Step 2: Update `scenes/player.tscn`**

Remove the SpriteFrames ext_resource and its use. Change the header line
`[gd_scene load_steps=5 format=3]` → `[gd_scene load_steps=4 format=3]`,
delete the line
`[ext_resource type="SpriteFrames" path="res://scenes/knight_frames.tres" id="2"]`,
and in the `AnimatedSprite2D` node delete these three lines:

```
sprite_frames = ExtResource("2")
animation = &"idle"
autoplay = "idle"
```

- [ ] **Step 3: Delete the now-unreferenced .tres**

```bash
git rm scenes/knight_frames.tres
```

(Verified: only `player.tscn` referenced it.)

- [ ] **Step 4: Verify**

Run: `flatpak run org.godotengine.Godot --path "$(pwd)" --headless --quit-after 2`
Expected: no script errors, no "missing resource" errors.

Then run the game and smoke-test as knight (default) — move, jump, 3-hit combo, block:
`flatpak run org.godotengine.Godot --path "$(pwd)" res://scenes/level002.tscn`

- [ ] **Step 5: Commit**

```bash
git add scripts/player.gd scenes/player.tscn
git commit -m "feat: data-driven player with ranged attack support"
```

---

### Task 5: Data-driven enemies (wander / chase / ranged)

**Files:**
- Modify: `scripts/enemy.gd` (full replacement below)
- Modify: `scenes/enemy.tscn` (drop the .tres reference)
- Delete: `scenes/slime_frames.tres`

- [ ] **Step 1: Replace `scripts/enemy.gd` with:**

```gdscript
extends CharacterBody2D

const GRAVITY := 1400.0
const PROJECTILE := preload("res://scenes/projectile.tscn")

# a key of Roster.ENEMIES — pick per instance in the editor inspector
@export var kind := "slime"

@onready var sprite: AnimatedSprite2D = $AnimatedSprite2D
@onready var think_timer: Timer = $ThinkTimer
@onready var damage_area: Area2D = $DamageArea

var cfg: Dictionary
var speed := 70.0
var health := 2
var damage := 1
var behavior := "wander"
var dir := 0.0  # -1, 0, or 1
var dead := false
var attacking := false
var cooldown_t := 0.0


func _ready() -> void:
	add_to_group("enemy")
	if not Roster.ENEMIES.has(kind):
		push_error("unknown enemy kind '%s', falling back to slime" % kind)
	cfg = Roster.ENEMIES.get(kind, Roster.ENEMIES["slime"])
	sprite.sprite_frames = Frames.build(cfg.dir)
	speed = cfg.speed
	health = cfg.hp
	damage = cfg.get("damage", 1)
	behavior = cfg.get("behavior", "wander")
	sprite.play("idle")
	think_timer.timeout.connect(_pick_move)
	damage_area.body_entered.connect(_on_touch_player)
	sprite.animation_finished.connect(_on_anim_finished)
	_pick_move()


func _physics_process(delta: float) -> void:
	if not is_on_floor():
		velocity.y += GRAVITY * delta

	if dead:
		velocity.x = 0
		move_and_slide()
		return

	if cooldown_t > 0.0:
		cooldown_t -= delta

	# hold still while the attack animation plays
	if attacking:
		velocity.x = 0
		move_and_slide()
		return

	# untyped on purpose: get_first_node_in_group returns Node, and we poke
	# player-specific properties (.dead) dynamically
	var player = get_tree().get_first_node_in_group("player")
	var in_aggro: bool = player != null and not player.dead \
		and position.distance_to(player.position) < cfg.get("aggro", 0.0)

	if behavior == "chase" and in_aggro:
		var dx: float = player.position.x - position.x
		if absf(dx) <= cfg.atk_range:
			dir = 0.0
			sprite.flip_h = dx < 0
			if cooldown_t <= 0.0:
				_melee_attack()
		else:
			dir = signf(dx)
	elif behavior == "ranged" and in_aggro and cooldown_t <= 0.0:
		_shoot(player)

	if is_on_wall() and dir != 0:
		dir = -dir

	velocity.x = dir * speed
	move_and_slide()

	if dir != 0:
		sprite.flip_h = dir < 0
		sprite.play("walk")
	else:
		sprite.play("idle")


func _pick_move() -> void:
	if dead:
		return
	dir = [-1.0, 0.0, 1.0][randi() % 3]
	think_timer.wait_time = randf_range(0.6, 1.8)


func _melee_attack() -> void:
	# ponytail: the swing is the tell; damage stays contact-based (DamageArea),
	# no separate melee-window hitbox
	attacking = true
	cooldown_t = cfg.cooldown
	sprite.play("attack")


func _shoot(player: Node2D) -> void:
	attacking = true
	cooldown_t = cfg.cooldown
	sprite.flip_h = player.position.x < position.x
	sprite.play("attack")
	var from := position + Vector2(0, -40)
	var p := PROJECTILE.instantiate()
	p.setup(cfg.projectile, player.position + Vector2(0, -30) - from, false, damage)
	p.position = from
	get_parent().add_child(p)


func _on_anim_finished() -> void:
	if sprite.animation == "attack":
		attacking = false


func _on_touch_player(body: Node) -> void:
	if not dead and body.has_method("take_damage"):
		body.take_damage(damage)


func hit(dmg := 1) -> void:
	if dead:
		return
	health -= dmg
	if health <= 0:
		die()
		return
	# took a hit but survived — flash red
	modulate = Color(1, 0.4, 0.4)
	var tw := create_tween()
	tw.tween_property(self, "modulate", Color.WHITE, 0.25)


func die() -> void:
	if dead:
		return
	dead = true
	damage_area.monitoring = false
	sprite.play("death")
	await sprite.animation_finished
	queue_free()
```

- [ ] **Step 2: Update `scenes/enemy.tscn`**

Same surgery as player.tscn: header `load_steps=5` → `load_steps=4`, delete
`[ext_resource type="SpriteFrames" path="res://scenes/slime_frames.tres" id="2"]`,
and in `AnimatedSprite2D` delete:

```
sprite_frames = ExtResource("2")
animation = &"idle"
autoplay = "idle"
```

- [ ] **Step 3: Delete the .tres**

```bash
git rm scenes/slime_frames.tres
```

- [ ] **Step 4: Verify**

Run: `flatpak run org.godotengine.Godot --path "$(pwd)" --headless --quit-after 2`
Expected: no errors. Then play `level002` (same command as Task 4) — the three existing enemies still wander as slimes and die to the sword.

- [ ] **Step 5: Commit**

```bash
git add scripts/enemy.gd scenes/enemy.tscn
git commit -m "feat: enemy kinds with wander/chase/ranged behaviors"
```

---

### Task 6: Character select screen

**Files:**
- Create: `scripts/select.gd`, `scenes/select.tscn`
- Modify: `project.godot` (main scene)

- [ ] **Step 1: Write `scripts/select.gd`**

```gdscript
extends Control
# Character select: one portrait button per Roster.PLAYERS entry.

func _ready() -> void:
	var grid: GridContainer = $Center/VBox/Grid
	for id in Roster.PLAYERS:
		var cfg: Dictionary = Roster.PLAYERS[id]
		var box := VBoxContainer.new()
		var btn := TextureButton.new()
		var portrait := AtlasTexture.new()
		portrait.atlas = load("%s/%s-Idle.png" % [cfg.dir, cfg.dir.get_file()])
		portrait.region = Rect2(0, 0, 100, 100)
		btn.texture_normal = portrait
		btn.ignore_texture_size = true
		btn.stretch_mode = TextureButton.STRETCH_KEEP_ASPECT_CENTERED
		btn.custom_minimum_size = Vector2(140, 140)
		btn.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
		btn.pressed.connect(_pick.bind(id))
		var label := Label.new()
		label.text = cfg.dir.get_file()
		label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		box.add_child(btn)
		box.add_child(label)
		grid.add_child(box)


func _pick(id: String) -> void:
	Game.character = id
	get_tree().change_scene_to_file("res://scenes/level002.tscn")
```

- [ ] **Step 2: Write `scenes/select.tscn`**

```
[gd_scene load_steps=2 format=3]

[ext_resource type="Script" path="res://scripts/select.gd" id="1"]

[node name="Select" type="Control"]
anchors_preset = 15
anchor_right = 1.0
anchor_bottom = 1.0
script = ExtResource("1")

[node name="Bg" type="ColorRect" parent="."]
anchors_preset = 15
anchor_right = 1.0
anchor_bottom = 1.0
color = Color(0.12, 0.14, 0.2, 1)

[node name="Center" type="CenterContainer" parent="."]
anchors_preset = 15
anchor_right = 1.0
anchor_bottom = 1.0

[node name="VBox" type="VBoxContainer" parent="Center"]
theme_override_constants/separation = 24

[node name="Title" type="Label" parent="Center/VBox"]
theme_override_font_sizes/font_size = 36
text = "TEMPLAR — Choose your character"
horizontal_alignment = 1

[node name="Grid" type="GridContainer" parent="Center/VBox"]
columns = 5
theme_override_constants/h_separation = 16
theme_override_constants/v_separation = 16
```

- [ ] **Step 3: Point the main scene at it**

In `project.godot`, change
`run/main_scene="res://scenes/level002.tscn"` → `run/main_scene="res://scenes/select.tscn"`.

- [ ] **Step 4: Verify manually**

Run: `flatpak run org.godotengine.Godot --path "$(pwd)"`
Expected: select screen with 9 labeled portraits; clicking Archer loads the level and `J` fires arrows that kill slimes; clicking Wizard fires bolts; Knight still plays exactly as before. Death reloads the level with the same character.

- [ ] **Step 5: Commit**

```bash
git add scripts/select.gd scenes/select.tscn project.godot
git commit -m "feat: character select screen as main scene"
```

---

### Task 7: Enemy variety in level002 + final check

**Files:**
- Modify: `scenes/level002.tscn` (enemy instances around line 222)

- [ ] **Step 1: Assign kinds to the existing enemies and add three more**

In `scenes/level002.tscn`, replace:

```
[node name="Enemy0" parent="." instance=ExtResource("enemy")]
position = Vector2(1368.0, 72.0)
[node name="Enemy1" parent="." instance=ExtResource("enemy")]
position = Vector2(2088.0, 744.0)
[node name="Enemy2" parent="." instance=ExtResource("enemy")]
position = Vector2(1032.0, 552.0)
```

with:

```
[node name="Enemy0" parent="." instance=ExtResource("enemy")]
position = Vector2(1368.0, 72.0)
kind = "skeleton"
[node name="Enemy1" parent="." instance=ExtResource("enemy")]
position = Vector2(2088.0, 744.0)
kind = "orc"
[node name="Enemy2" parent="." instance=ExtResource("enemy")]
position = Vector2(1032.0, 552.0)
[node name="Enemy3" parent="." instance=ExtResource("enemy")]
position = Vector2(1600.0, 1032.0)
kind = "skeleton_archer"
[node name="Enemy4" parent="." instance=ExtResource("enemy")]
position = Vector2(1800.0, 1032.0)
kind = "werewolf"
[node name="Enemy5" parent="." instance=ExtResource("enemy")]
position = Vector2(700.0, 1032.0)
kind = "armored_skeleton"
```

(Enemy2 keeps the default `"slime"`. Ground level is y≈1032 — same as the player start.)

- [ ] **Step 2: Play-test the mix**

Run: `flatpak run org.godotengine.Godot --path "$(pwd)"`
Expected: armored skeleton lumbers at you near the start (2-heart hits — block them as knight/templar), skeleton archer shoots arrows on the ground stretch, werewolf sprints when you get close, orc and skeleton chase on the platforms, slime still wanders.

- [ ] **Step 3: Re-run the headless roster test**

Run: `flatpak run org.godotengine.Godot --path "$(pwd)" --headless --script res://tools/test_roster.gd; echo "exit=$?"`
Expected: `roster test: PASS`, `exit=0`.

- [ ] **Step 4: Commit**

```bash
git add scenes/level002.tscn
git commit -m "feat: varied enemy kinds in level002"
```
