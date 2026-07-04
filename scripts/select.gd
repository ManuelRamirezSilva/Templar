extends Control
# Character select: one portrait button per Roster.PLAYERS entry.

func _ready() -> void:
	var grid: GridContainer = $Center/VBox/Grid
	for id in Roster.PLAYERS:
		var cfg: Dictionary = Roster.PLAYERS[id]
		var box := VBoxContainer.new()
		var btn := TextureButton.new()
		var portrait := AtlasTexture.new()
		portrait.atlas = load("%s/%s-Idle.png" % [cfg.dir, cfg.dir.get_file()])
		portrait.region = Rect2(0, 0, 100, 100)
		btn.texture_normal = portrait
		btn.ignore_texture_size = true
		btn.stretch_mode = TextureButton.STRETCH_KEEP_ASPECT_CENTERED
		btn.custom_minimum_size = Vector2(140, 140)
		btn.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
		btn.pressed.connect(_pick.bind(id))
		var label := Label.new()
		label.text = cfg.dir.get_file()
		label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		box.add_child(btn)
		box.add_child(label)
		grid.add_child(box)


func _pick(id: String) -> void:
	Game.character = id
	get_tree().change_scene_to_file("res://scenes/level002.tscn")
