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
	elif not attacking:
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
