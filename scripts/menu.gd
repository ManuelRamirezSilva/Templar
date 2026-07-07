extends Control

@onready var title: TextureRect = $Title
@onready var chips: VBoxContainer = $Chips
@onready var overlay: Control = $Overlay
@onready var volume: HSlider = $Overlay/Center/Panel/Content/Volume
@onready var fullscreen: CheckButton = $Overlay/Center/Panel/Content/Fullscreen

var _title_base_y := 0.0
var _t := 0.0


func _ready() -> void:
	_title_base_y = title.position.y
	# Two play modes: Story = the scheduled campaign (story_NN_* levels),
	# Inference = draw a level in-game and the VLM builds it (plus follow-ups).
	var entries := [["Story", _on_play], ["Inference", _on_inference]]
	if not _community_levels().is_empty():
		entries.append(["Community", _on_community])
	if not _creation_levels().is_empty():
		entries.append(["Create", _on_create])
	entries.append_array([["Settings", _on_settings], ["Quit", _on_quit]])
	for entry in entries:
		# one column growing up from the bottom edge; 4 chips just clear the
		# title. ponytail: a 5th/6th chip (community/create present) overlaps
		# it — shrink to ~50px or split columns again if that combo ever ships
		var b := Ui.chip_button(entry[0], Vector2(362, 79), 34)
		b.pressed.connect(entry[1])
		chips.add_child(b)
	volume.value = db_to_linear(AudioServer.get_bus_volume_db(0))
	volume.value_changed.connect(func(v): AudioServer.set_bus_volume_db(0, linear_to_db(maxf(v, 0.0001))))
	fullscreen.button_pressed = DisplayServer.window_get_mode() == DisplayServer.WINDOW_MODE_FULLSCREEN
	fullscreen.toggled.connect(func(on): DisplayServer.window_set_mode(
		DisplayServer.WINDOW_MODE_FULLSCREEN if on else DisplayServer.WINDOW_MODE_WINDOWED))
	$Overlay/Center/Panel/Content/Back.pressed.connect(func(): overlay.visible = false)


func _process(delta: float) -> void:
	# the floating title: a slow sine bob around its resting spot
	_t += delta
	title.position.y = _title_base_y + sin(_t * 1.6) * 4.0


func _on_play() -> void:
	get_tree().change_scene_to_file("res://scenes/select.tscn")


func _on_inference() -> void:
	get_tree().change_scene_to_file("res://scenes/sketch.tscn")


func _on_settings() -> void:
	overlay.visible = true


func _on_quit() -> void:
	get_tree().quit()


func _community_levels() -> Array[String]:
	# community_NNN.tscn written by tools/sketch_server.py; NNN order == age,
	# so reverse-sorted = newest first.
	var found: Array[String] = []
	var dir := DirAccess.open("res://scenes")
	if dir == null:
		return found
	for f in dir.get_files():
		if f.begins_with("community_") and f.ends_with(".tscn"):
			found.append("res://scenes/" + f)
	found.sort()
	found.reverse()
	return found


func _on_community() -> void:
	Game.queued_levels = _community_levels()
	get_tree().change_scene_to_file("res://scenes/select.tscn")


func _creation_levels() -> Array[String]:
	# Create-mode playlist authored on the sketch server (scenes/creation.json).
	# The play order IS the array order the user arranged by drag-drop; exit doors
	# chain through it. Only levels that still exist are kept.
	var found: Array[String] = []
	if not FileAccess.file_exists("res://scenes/creation.json"):
		return found
	var data: Variant = JSON.parse_string(
		FileAccess.get_file_as_string("res://scenes/creation.json"))
	if typeof(data) != TYPE_DICTIONARY:
		return found
	for p in data.get("playlist", []):
		if typeof(p) == TYPE_STRING and ResourceLoader.exists(p):
			found.append(p as String)
	return found


func _on_create() -> void:
	Game.queued_levels = _creation_levels()
	get_tree().change_scene_to_file("res://scenes/select.tscn")
