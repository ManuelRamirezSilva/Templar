extends CharacterBody2D

const SPEED := 330.0            # 1.5x of the original 220
const JUMP_VELOCITY := -560.0
const GRAVITY := 1400.0
const MAX_HEALTH := 3
const INVINCIBLE_TIME := 1.0
const STAGGER_TIME := 0.3
const JUMP_WINDUP := 0.1        # jump anim plays this long before liftoff
const KNOCKBACK := Vector2(260, -260)
const FALL_LIMIT := 1400.0      # past this depth you fell into a pit -> respawn

@onready var sprite: AnimatedSprite2D = $AnimatedSprite2D
@onready var hitbox: Area2D = $Hitbox
@onready var hud: Label = $HUD/Health

var attacking := false
var dead := false
var health := MAX_HEALTH
var stagger_t := 0.0
var invincible_t := 0.0
var jump_windup_t := 0.0
var blink_t := 0.0


func _ready() -> void:
	hitbox.monitoring = false
	sprite.animation_finished.connect(_on_anim_finished)
	hitbox.body_entered.connect(_on_hitbox_body_entered)
	_update_hud()


func _physics_process(delta: float) -> void:
	if not is_on_floor():
		velocity.y += GRAVITY * delta

	# fell off the world into a pit -> die / respawn
	if not dead and position.y > FALL_LIMIT:
		_die()
		return

	_tick_invincibility(delta)

	if dead:
		velocity.x = move_toward(velocity.x, 0, SPEED)
		move_and_slide()
		return

	if stagger_t > 0.0:
		stagger_t -= delta
		velocity.x = move_toward(velocity.x, 0, SPEED * 0.05)
		move_and_slide()
		return

	# wind up the jump: anim plays first, liftoff a beat later
	if jump_windup_t > 0.0:
		jump_windup_t -= delta
		if jump_windup_t <= 0.0 and is_on_floor():
			velocity.y = JUMP_VELOCITY
	elif Input.is_action_just_pressed("jump") and is_on_floor():
		jump_windup_t = JUMP_WINDUP
		sprite.play("jump")

	if Input.is_action_just_pressed("attack") and not attacking:
		_start_attack()

	var dir := Input.get_axis("move_left", "move_right")
	# a ground attack roots you; an air attack keeps your forward momentum
	if attacking and is_on_floor():
		velocity.x = move_toward(velocity.x, 0, SPEED)
	else:
		velocity.x = dir * SPEED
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
	if jump_windup_t > 0.0 or not is_on_floor():
		sprite.play("jump")
	elif dir != 0:
		sprite.play("walk")
	else:
		sprite.play("idle")


func _on_hitbox_body_entered(body: Node) -> void:
	if body.is_in_group("enemy") and body.has_method("hit"):
		body.hit()


func take_damage() -> void:
	if invincible_t > 0.0 or dead:
		return
	health -= 1
	_update_hud()
	# a hit cancels any in-progress attack, else `attacking` stays stuck true
	# (its anim never finishes) and locks horizontal movement afterwards
	attacking = false
	hitbox.monitoring = false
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
