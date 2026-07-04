extends Area2D
# Touch pickup: bumps Game.coins via the player, then disappears.


func _ready() -> void:
	body_entered.connect(_on_body_entered)


func _on_body_entered(body: Node) -> void:
	if body.has_method("collect_coin"):
		body.collect_coin()
		queue_free()
