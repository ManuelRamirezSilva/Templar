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
