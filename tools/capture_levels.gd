# Renders every scenes/_dataset/*.tscn to a whole-level PNG in dataset/.
# Run with:  godot --path . res://tools/capture.tscn   (windowed, NOT --headless)
extends Node

const TILE := 48
const LEVELS_JSON_DIR := "res://dataset/levels"
const TSCN_DIR := "res://scenes/_dataset"
const OUT_DIR := "res://dataset"


func _ready() -> void:
	await _capture_all()
	get_tree().quit()


func _capture_all() -> void:
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(OUT_DIR))
	var dir := DirAccess.open(LEVELS_JSON_DIR)
	if dir == null:
		push_error("no levels dir: " + LEVELS_JSON_DIR)
		return
	var names := []
	for f in dir.get_files():
		if f.ends_with(".json"):
			names.append(f.get_basename())
	names.sort()
	for name in names:
		await _capture_one(name)
		print("captured ", name)


func _capture_one(name: String) -> void:
	var spec = JSON.parse_string(
		FileAccess.get_file_as_string("%s/%s.json" % [LEVELS_JSON_DIR, name]))
	if spec == null:
		push_error("bad json: " + name)
		return

	var scene: PackedScene = load("%s/%s.tscn" % [TSCN_DIR, name])
	if scene == null:
		push_error("missing tscn: " + name)
		return

	var vp := SubViewport.new()
	vp.size = Vector2i(int(spec["width_tiles"]) * TILE, int(spec["height_tiles"]) * TILE)
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	var level := scene.instantiate()
	vp.add_child(level)
	add_child(vp)

	# Dataset images are for VLM analysis: strip the parallax background
	# (forest + clouds + sky) and replace it with a flat sky fill so terrain,
	# props, enemies and doors read cleanly. Water stays — waterline is a
	# prediction target. The real parallax is re-added downstream at
	# tscn-generation time, so nothing is lost here.
	var bg := level.get_node_or_null("Background")
	if bg:
		bg.visible = false
	var sky := ColorRect.new()
	sky.color = Color(0.4, 0.55, 0.85)   # flat sky-blue
	sky.z_index = -100
	sky.size = Vector2(vp.size)
	sky.position = Vector2.ZERO
	level.add_child(sky)

	# freeze entities at authored positions; drop the gameplay camera so the
	# viewport renders from world origin and covers the whole level
	level.process_mode = Node.PROCESS_MODE_DISABLED
	var cam := level.get_node_or_null("Player/Camera2D")
	if cam:
		cam.enabled = false
	var hud := level.get_node_or_null("Player/HUD")
	if hud:
		hud.visible = false

	await RenderingServer.frame_post_draw
	await RenderingServer.frame_post_draw

	var img := vp.get_texture().get_image()
	img.save_png("%s/%s.png" % [ProjectSettings.globalize_path(OUT_DIR), name])

	# co-locate the ground-truth JSON next to the PNG
	var gt := FileAccess.get_file_as_string("%s/%s.json" % [LEVELS_JSON_DIR, name])
	var out := FileAccess.open("%s/%s.json" % [OUT_DIR, name], FileAccess.WRITE)
	out.store_string(gt)
	out.close()

	vp.queue_free()
