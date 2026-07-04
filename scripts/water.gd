extends Node2D
## Water is taken out: levels (including VLM-generated ones) still instance
## this scene plus a WaterBody shading rect, so remove both at runtime.
## Git history has the old animated waterline if it ever comes back.

@export var width_px: float = 1000.0  # kept so level scenes still load


func _ready() -> void:
	var body := get_parent().get_node_or_null("WaterBody")
	if body:
		body.queue_free()
	queue_free()
