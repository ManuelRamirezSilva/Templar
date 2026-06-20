extends CharacterBody2D

const SPEED := 70.0
const GRAVITY := 1400.0
const CONTACT_DAMAGE := 1

@onready var sprite: AnimatedSprite2D = $AnimatedSprite2D
@onready var think_timer: Timer = $ThinkTimer
@onready var damage_area: Area2D = $DamageArea

var dir := 0.0  # -1, 0, or 1
var dead := false


func _ready() -> void:
	add_to_group("enemy")
	think_timer.timeout.connect(_pick_move)
	damage_area.body_entered.connect(_on_touch_player)
	_pick_move()


func _physics_process(delta: float) -> void:
	if not is_on_floor():
		velocity.y += GRAVITY * delta

	if dead:
		velocity.x = 0
		move_and_slide()
		return

	if is_on_wall() and dir != 0:
		dir = -dir

	velocity.x = dir * SPEED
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


func _on_touch_player(body: Node) -> void:
	if not dead and body.has_method("take_damage"):
		body.take_damage()


func die() -> void:
	if dead:
		return
	dead = true
	damage_area.monitoring = false
	sprite.play("death")
	await sprite.animation_finished
	queue_free()
