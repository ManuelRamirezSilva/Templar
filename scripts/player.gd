extends CharacterBody2D

const SPEED := 220.0
const JUMP_VELOCITY := -560.0
const GRAVITY := 1400.0
const MAX_HEALTH := 3
const INVINCIBLE_TIME := 1.0
const KNOCKBACK := Vector2(180, -260)

@onready var sprite: AnimatedSprite2D = $AnimatedSprite2D
@onready var hitbox: Area2D = $Hitbox
@onready var hud: Label = $HUD/Health

var attacking := false
var stagger := false   # locked in hurt anim
var invincible := false
var dead := false
var health := MAX_HEALTH


func _ready() -> void:
	hitbox.monitoring = false
	sprite.animation_finished.connect(_on_anim_finished)
	hitbox.body_entered.connect(_on_hitbox_body_entered)
	_update_hud()


func _physics_process(delta: float) -> void:
	if not is_on_floor():
		velocity.y += GRAVITY * delta

	if dead or stagger:
		velocity.x = move_toward(velocity.x, 0, SPEED * 0.05)
		move_and_slide()
		return

	if Input.is_action_just_pressed("jump") and is_on_floor():
		velocity.y = JUMP_VELOCITY

	if Input.is_action_just_pressed("attack") and not attacking:
		_start_attack()

	var dir := Input.get_axis("move_left", "move_right")
	if attacking:
		velocity.x = move_toward(velocity.x, 0, SPEED)
	else:
		velocity.x = dir * SPEED
		if dir != 0:
			sprite.flip_h = dir < 0
			hitbox.position.x = abs(hitbox.position.x) * (-1 if dir < 0 else 1)

	move_and_slide()
	_update_anim(dir)


func _start_attack() -> void:
	attacking = true
	hitbox.monitoring = true
	sprite.play("attack")


func _on_anim_finished() -> void:
	if sprite.animation == "attack":
		attacking = false
		hitbox.monitoring = false


func _update_anim(dir: float) -> void:
	if attacking:
		return
	if not is_on_floor():
		sprite.play("jump")
	elif dir != 0:
		sprite.play("walk")
	else:
		sprite.play("idle")


func _on_hitbox_body_entered(body: Node) -> void:
	if body.is_in_group("enemy") and body.has_method("die"):
		body.die()


func take_damage() -> void:
	if invincible or dead:
		return
	health -= 1
	_update_hud()
	velocity = Vector2(KNOCKBACK.x * (1.0 if sprite.flip_h else -1.0), KNOCKBACK.y)
	if health <= 0:
		_die()
		return
	invincible = true
	stagger = true
	sprite.play("hurt")
	await get_tree().create_timer(0.3).timeout
	stagger = false
	# blink out the rest of the i-frames
	var t := 0.3
	while t < INVINCIBLE_TIME:
		modulate.a = 0.3 if int(t * 12) % 2 == 0 else 1.0
		await get_tree().create_timer(0.07).timeout
		t += 0.07
	modulate.a = 1.0
	invincible = false


func _die() -> void:
	dead = true
	invincible = true
	hitbox.monitoring = false
	sprite.play("death")
	await get_tree().create_timer(1.5).timeout
	get_tree().reload_current_scene()


func _update_hud() -> void:
	hud.text = "HP " + "♥".repeat(max(health, 0))
