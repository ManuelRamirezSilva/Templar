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
const SLOT_COLORS := ["Red", "Blue", "Green", "Yellow", "Purple", "White"]
# Stats grown by coin level-ups (every Game.LEVEL_UP_COINS coins); one point
# per stat per level, +2 on a random one. See _apply_stat_point for the steps.
const STATS := ["HP", "DMG", "SPD", "JUMP", "DASH", "GUARD"]

# heart shimmer/flip frames from the item sheet (row identical to icons/heart.png)
const ITEM_SHEET := preload("res://assets/items/coins-chests-etc-2-0.png")
const HEART_FRAME_XS := [400, 416, 432, 448, 464, 480]
const HEART_FRAME_Y := 225  # content is y 225-240; higher and the row above bleeds in
static var heart_tex: AnimatedTexture
static var coin_tex: AnimatedTexture

@onready var sprite: AnimatedSprite2D = $AnimatedSprite2D
@onready var hitbox: Area2D = $Hitbox
@onready var hearts_box: HBoxContainer = $HUD/Hearts
@onready var coin_count: Label = $HUD/CoinRow/CoinCount
@onready var slots_box: HBoxContainer = $HUD/Slots

# per-character config, applied from Roster.PLAYERS[Game.character] in _ready
var cfg: Dictionary
var speed := 330.0
var max_health := 3
var max_combo := 3
var can_block := false
var ranged := false
var base_damage := 1

# base values above; chest abilities bump these per-run copies
var max_air_jumps := MAX_AIR_JUMPS
var dash_cooldown := DASH_COOLDOWN
var invincible_time := INVINCIBLE_TIME

var tips: Array = [60.0]
var backs: Array = []
var hitbox_shape: CollisionShape2D
var stats_label: Label
var level_label: Label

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
	for color in Game.abilities:
		for _lv in Game.abilities[color]:
			_apply_ability_stats(color)
	for stat in Game.stat_points:
		for _p in Game.stat_points[stat]:
			_apply_stat_point(stat)
	health = max_health
	# melee hitbox spans from the body edge to the weapon tip of the current
	# combo step (roster "tips", measured per attack animation); steps whose
	# swing sweeps behind the character (roster "backs") also cover the back
	tips = cfg.get("tips", [60.0])
	backs = cfg.get("backs", [])
	hitbox_shape = $Hitbox/HitboxShape
	hitbox_shape.shape = hitbox_shape.shape.duplicate()
	_set_reach(1)
	sprite.play("idle")
	hitbox.monitoring = false
	sprite.animation_finished.connect(_on_anim_finished)
	hitbox.body_entered.connect(_on_hitbox_body_entered)
	_build_hud()
	_update_hud()
	add_child(Pause.new())
	Chest.upgrade_placeholders(get_parent())


func _physics_process(delta: float) -> void:
	if is_on_floor():
		air_jumps_left = max_air_jumps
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
			dash_cd_t = dash_cooldown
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


func _set_reach(step: int) -> void:
	var i := clampi(step, 1, tips.size()) - 1
	var tip: float = tips[i]
	var back: float = backs[i] if i < backs.size() else 0.0
	# swing with a backsweep covers [-back, tip]; a plain thrust [20, tip]
	var near := -back if back > 0.0 else 20.0
	hitbox_shape.shape.size.x = tip - near
	# keep the current facing; only the distance changes
	var facing := -1.0 if hitbox.position.x < 0.0 else 1.0
	hitbox.position.x = facing * (tip + near) / 2.0


func _do_attack_step() -> void:
	# combo: step 1 = attack, 2 = attack2, 3 = attack3 (heavier hit)
	attacking = true
	hitbox.monitoring = true
	_set_reach(combo_step)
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
	invincible_t = invincible_time
	stagger_t = STAGGER_TIME
	blink_t = 0.0
	sprite.play("hurt")


func _build_hud() -> void:
	for i in max_health:
		hearts_box.add_child(_icon_rect(_heart_texture(), Vector2(48, 45)))
	for color in SLOT_COLORS:
		var slot := _icon_rect(_slot_texture(color), Vector2(48, 48))
		# ability level as a roman numeral in the slot's bottom-right corner
		var lv := Label.new()
		lv.name = "Lv"
		lv.set_anchors_preset(Control.PRESET_BOTTOM_RIGHT)
		lv.grow_horizontal = Control.GROW_DIRECTION_BEGIN
		lv.grow_vertical = Control.GROW_DIRECTION_BEGIN
		lv.add_theme_font_size_override("font_size", 16)
		lv.add_theme_color_override("font_outline_color", Color.BLACK)
		lv.add_theme_constant_override("outline_size", 8)
		slot.add_child(lv)
		slots_box.add_child(slot)
	_update_slots()
	$HUD/CoinRow/CoinIcon.texture = _coin_texture()
	# stat bullet list on the right, under the ability slots; refreshed by _update_hud
	stats_label = Label.new()
	stats_label.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	stats_label.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	stats_label.offset_right = -16.0
	stats_label.offset_top = 72.0
	stats_label.add_theme_font_size_override("font_size", 20)
	stats_label.add_theme_color_override("font_outline_color", Color.BLACK)
	stats_label.add_theme_constant_override("outline_size", 12)
	$HUD.add_child(stats_label)
	# run progress counter, top-centre: how many levels deep this run is
	level_label = Label.new()
	level_label.set_anchors_preset(Control.PRESET_CENTER_TOP)
	level_label.grow_horizontal = Control.GROW_DIRECTION_BOTH
	level_label.offset_top = 20.0
	level_label.add_theme_font_size_override("font_size", 34)
	level_label.add_theme_color_override("font_outline_color", Color.BLACK)
	level_label.add_theme_constant_override("outline_size", 12)
	$HUD.add_child(level_label)


# Shared AnimatedTextures cropped out of the item sheet into ImageTextures
# once (AnimatedTexture can't use AtlasTexture).
static func _sheet_anim(xs: Array, y: int, h: int, dur0: float, dur: float) -> AnimatedTexture:
	var img := ITEM_SHEET.get_image()
	if img.is_compressed():
		img.decompress()
	var tex := AnimatedTexture.new()
	tex.frames = xs.size()
	for i in xs.size():
		var region := img.get_region(Rect2i(xs[i], y, 16, h))
		tex.set_frame_texture(i, ImageTexture.create_from_image(region))
		tex.set_frame_duration(i, dur0 if i == 0 else dur)
	return tex


# hearts hold on the full frame, then do a quick shine-flip in sync
static func _heart_texture() -> AnimatedTexture:
	if not heart_tex:
		heart_tex = _sheet_anim(HEART_FRAME_XS, HEART_FRAME_Y, 15, 2.0, 0.09)
	return heart_tex


# the HUD coin spins continuously, same frames as the world pickups
static func _coin_texture() -> AnimatedTexture:
	if not coin_tex:
		coin_tex = _sheet_anim(Coin.FRAME_XS, Coin.FRAME_Y, 16, 0.1, 0.1)
	return coin_tex


static func _slot_texture(color: String) -> Texture2D:
	if color in Game.abilities:
		return load("res://assets/abilities/icons/%s.png" % Game.ABILITIES[color].icon)
	return load("res://assets/abilities/icons_slots_locked/%sLocked.png" % color)


func _apply_ability_stats(color: String) -> void:
	match color:
		"Red": base_damage += 1
		"Blue": max_air_jumps += 1
		"Green":
			max_health += 1
			health = mini(health + 1, max_health)
		"Yellow": speed *= 1.2
		"Purple": dash_cooldown *= 0.5
		"White": invincible_time *= 2.0


# Called by an opened chest with the ability the player picked. Picking a
# color you already hold levels it up (its stat bonus applies again).
func unlock_ability(color: String) -> void:
	Game.abilities[color] = Game.abilities.get(color, 0) + 1
	_apply_ability_stats(color)
	_update_slots()
	while hearts_box.get_child_count() < max_health:
		hearts_box.add_child(_icon_rect(_heart_texture(), Vector2(48, 45)))
	_update_hud()


func _update_slots() -> void:
	for i in SLOT_COLORS.size():
		var slot: TextureRect = slots_box.get_child(i)
		slot.texture = _slot_texture(SLOT_COLORS[i])
		slot.get_node("Lv").text = Game.roman(Game.abilities.get(SLOT_COLORS[i], 0))


static func _icon_rect(tex: Texture2D, size: Vector2) -> TextureRect:
	var r := TextureRect.new()
	r.texture = tex
	r.custom_minimum_size = size
	r.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	r.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	r.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	return r


func collect_coin() -> void:
	Game.coins += 1
	if Game.coins >= Game.coins_for_level(Game.player_level + 1):
		_level_up()
	_update_hud()


# On reaching the next coin threshold (3, 7, 12, 18, ... — each level costs
# one coin more): +1 point to every stat, +2 to one random.
func _level_up() -> void:
	Game.player_level += 1
	var bonus: String = STATS.pick_random()
	for stat in STATS:
		var points := 2 if stat == bonus else 1
		Game.stat_points[stat] = Game.stat_points.get(stat, 0) + points
		for _p in points:
			_apply_stat_point(stat)
	while hearts_box.get_child_count() < max_health:
		hearts_box.add_child(_icon_rect(_heart_texture(), Vector2(48, 45)))
	_announce("LEVEL UP %d!  +2 %s" % [Game.player_level, bonus])


# One stat point. Steps sized so a point is felt without going silly;
# DASH floors at 0.1s so the cooldown never hits zero.
func _apply_stat_point(stat: String) -> void:
	match stat:
		"HP":
			max_health += 1
			health = mini(health + 1, max_health)
		"DMG": base_damage += 1
		"SPD": speed += 20.0
		"JUMP": max_air_jumps += 1
		"DASH": dash_cooldown = maxf(dash_cooldown - 0.05, 0.1)
		"GUARD": invincible_time += 0.2


func _announce(text: String) -> void:
	var l := Label.new()
	l.text = text
	l.set_anchors_preset(Control.PRESET_CENTER_TOP)
	l.grow_horizontal = Control.GROW_DIRECTION_BOTH
	l.offset_top = 90.0
	l.add_theme_font_size_override("font_size", 28)
	l.add_theme_color_override("font_outline_color", Color.BLACK)
	l.add_theme_constant_override("outline_size", 10)
	$HUD.add_child(l)
	var tw := create_tween()
	tw.tween_property(l, "modulate:a", 0.0, 1.5).set_delay(0.8)
	tw.tween_callback(l.queue_free)


func _die() -> void:
	# run over — the lose screen reads the run's tallies, Game.start() resets
	# them when the next run begins
	dead = true
	invincible_t = 999.0
	hitbox.monitoring = false
	sprite.play("death")
	await get_tree().create_timer(1.5).timeout
	get_tree().paused = false  # a chest pick could be up mid-death; never leave frozen
	get_tree().change_scene_to_file("res://scenes/lose.tscn")


func _update_hud() -> void:
	# lost hearts stay visible, just darkened
	for i in hearts_box.get_child_count():
		hearts_box.get_child(i).modulate = Color.WHITE if i < health else Color(0.25, 0.25, 0.25)
	coin_count.text = str(Game.coins)
	level_label.text = "LEVEL %d" % (Game.levels_passed + 1)
	stats_label.text = "- LVL %d (%d/%d)\n- DMG %d\n- SPD %d\n- JUMP %d\n- DASH %.1fs\n- GUARD %.1fs" % [
		Game.player_level, Game.coins, Game.coins_for_level(Game.player_level + 1),
		base_damage, speed, max_air_jumps + 1, dash_cooldown, invincible_time]
