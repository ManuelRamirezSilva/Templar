extends CharacterBody2D

const GRAVITY := 1400.0
const PROJECTILE := preload("res://scenes/projectile.tscn")
const COIN := preload("res://scenes/coin.tscn")

# a key of Roster.ENEMIES — pick per instance in the editor inspector
@export var kind := "slime"

@onready var sprite: AnimatedSprite2D = $AnimatedSprite2D
@onready var think_timer: Timer = $ThinkTimer
@onready var damage_area: Area2D = $DamageArea
@onready var dmg_shape: CollisionShape2D = $DamageArea/DamageShape

var cfg: Dictionary
var dmg_w := 52.0
var speed := 70.0
var health := 2
var max_health := 2
var level := 1
var bar: Node2D
var bar_fill: ColorRect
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
	max_health = health
	damage = cfg.get("damage", 1)
	# every 7 levels the run passes, enemies spawn upgraded: each tier adds a
	# random 1-3 levels (rolled per enemy). A level = +1 hp; every 2nd, +1 dmg.
	for _t in int(Game.levels_passed / 7.0):
		level += randi_range(1, 3)
	health += level - 1
	max_health = health
	damage += int((level - 1) / 2.0)
	_build_bar()
	behavior = cfg.get("behavior", "wander")
	# contact box sized to this mob's sprite (roster dmg_w)
	dmg_w = cfg.get("dmg_w", 52.0)
	dmg_shape.shape = dmg_shape.shape.duplicate()
	dmg_shape.shape.size.x = dmg_w
	sprite.play("idle")
	think_timer.timeout.connect(_pick_move)
	# DamageArea only monitors during a melee swing — walking into an enemy is
	# harmless; damage lands mid-attack, in front of it (see _on_touch_player)
	damage_area.monitoring = false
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
	elif behavior == "wander" and in_aggro and cooldown_t <= 0.0:
		# wanderers don't pursue, but lunge when the player strays close
		var wdx: float = player.position.x - position.x
		if absf(wdx) <= cfg.get("atk_range", 0.0):
			dir = 0.0
			sprite.flip_h = wdx < 0
			_melee_attack()

	if is_on_wall() and dir != 0:
		dir = -dir

	velocity.x = dir * speed
	move_and_slide()

	if dir != 0:
		sprite.flip_h = dir < 0
		sprite.play("walk")
	elif not attacking:
		sprite.play("idle")


# small hp bar above the head; always visible so mobs read at a glance.
# The enemy's level sits right above it.
func _build_bar() -> void:
	bar = Node2D.new()
	var lv := Label.new()
	lv.text = "Lv %d" % level
	lv.position = Vector2(-24, -108)
	lv.size = Vector2(48, 20)
	lv.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	lv.add_theme_font_size_override("font_size", 13)
	lv.add_theme_color_override("font_outline_color", Color.BLACK)
	lv.add_theme_constant_override("outline_size", 6)
	lv.mouse_filter = Control.MOUSE_FILTER_IGNORE
	bar.add_child(lv)
	var bg := ColorRect.new()
	bg.color = Color(0, 0, 0, 0.7)
	bg.size = Vector2(48, 7)
	bg.position = Vector2(-24, -84)
	bg.mouse_filter = Control.MOUSE_FILTER_IGNORE
	bar.add_child(bg)
	bar_fill = ColorRect.new()
	bar_fill.color = Color(0.86, 0.12, 0.16)
	bar_fill.size = Vector2(46, 5)
	bar_fill.position = Vector2(-23, -83)
	bar_fill.mouse_filter = Control.MOUSE_FILTER_IGNORE
	bar.add_child(bar_fill)
	add_child(bar)


func _pick_move() -> void:
	if dead:
		return
	dir = [-1.0, 0.0, 1.0][randi() % 3]
	think_timer.wait_time = randf_range(0.6, 1.8)


func _melee_attack() -> void:
	# ponytail: the swing is the tell; damage stays contact-based (DamageArea),
	# no separate melee-window hitbox. During the swing the contact box
	# stretches forward to the weapon tip (roster atk_range, measured from the
	# attack sprite), then snaps back in _on_anim_finished.
	attacking = true
	cooldown_t = cfg.cooldown
	var tip: float = cfg.get("atk_range", 70.0)
	dmg_shape.shape.size.x = dmg_w / 2.0 + tip
	dmg_shape.position.x = (tip - dmg_w / 2.0) / 2.0 * (-1.0 if sprite.flip_h else 1.0)
	# arm the hitbox for the swing; enabling monitoring re-reports bodies
	# already inside, so a point-blank player still gets hit
	damage_area.monitoring = true
	sprite.play("attack")


func _shoot(player: Node2D) -> void:
	attacking = true
	# stop to shoot: with dir != 0 the walk anim would replace "attack" this same
	# frame, its loop never finishes, and `attacking` stays stuck true (frozen enemy)
	dir = 0.0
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
		damage_area.monitoring = false
		dmg_shape.shape.size.x = dmg_w
		dmg_shape.position.x = 0.0


func _on_touch_player(body: Node) -> void:
	# only lands mid-swing, and only on the side the enemy is facing
	if dead or not attacking:
		return
	var forward := -1.0 if sprite.flip_h else 1.0
	if (body.position.x - position.x) * forward < 0.0:
		return
	if body.has_method("take_damage"):
		body.take_damage(damage)


func hit(dmg := 1) -> void:
	if dead:
		return
	health -= dmg
	bar_fill.size.x = 46.0 * maxf(health, 0) / max_health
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
	bar.visible = false
	damage_area.monitoring = false
	# every kill drops a coin (deferred: die() runs inside a physics signal,
	# and adding an Area2D during signal flushing is blocked)
	var c := COIN.instantiate()
	# enemy origin = feet; lift by half the coin sprite (16x16 at scale 2)
	# so it rests on the floor instead of sinking halfway in
	c.position = position + Vector2(0, -16)
	get_parent().add_child.call_deferred(c)
	sprite.play("death")
	await sprite.animation_finished
	queue_free()
