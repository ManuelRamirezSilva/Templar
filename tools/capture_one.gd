# One-off: render a single level to a whole-level PNG (needs display, NOT --headless).
# flatpak run org.godotengine.Godot --path . res://tools/capture_one.tscn
extends Node

const TILE := 48
const LEVEL := "res://scenes/level972.tscn"
const OUT := "res://level972.png"


func _ready() -> void:
	var scene: PackedScene = load(LEVEL)
	var level := scene.instantiate()
	var terrain := level.get_node_or_null("Terrain") as TileMapLayer
	var rect: Rect2i = terrain.get_used_rect() if terrain else Rect2i(0, 0, 34, 19)
	var vp := SubViewport.new()
	vp.size = Vector2i((rect.position.x + rect.size.x) * TILE,
			(rect.position.y + rect.size.y + 2) * TILE)
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	vp.add_child(level)
	add_child(vp)
	level.process_mode = Node.PROCESS_MODE_DISABLED
	var cam := level.get_node_or_null("Player/Camera2D") as Camera2D
	if cam:
		cam.enabled = false
	var hud := level.get_node_or_null("Player/HUD")
	if hud:
		hud.visible = false
	await RenderingServer.frame_post_draw
	await RenderingServer.frame_post_draw
	vp.get_texture().get_image().save_png(OUT)
	print("saved ", OUT)
	get_tree().quit()
