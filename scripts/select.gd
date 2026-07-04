extends Control
# Character select: one square-chip card per Roster.PLAYERS entry.

const SQUARE_CHIP := preload("res://assets/menu/square-chip.png")
const SQUARE_REGION := Rect2(238, 79, 1059, 837)  # content bbox — crops transparent padding


func _ready() -> void:
	var grid: GridContainer = $Center/VBox/Grid
	for id in Roster.PLAYERS:
		var cfg: Dictionary = Roster.PLAYERS[id]
		var box := VBoxContainer.new()
		var btn := TextureButton.new()
		var chip := AtlasTexture.new()
		chip.atlas = SQUARE_CHIP
		chip.region = SQUARE_REGION
		btn.texture_normal = chip
		btn.ignore_texture_size = true
		btn.stretch_mode = TextureButton.STRETCH_KEEP_ASPECT_CENTERED
		btn.custom_minimum_size = Vector2(208, 164)
		btn.mouse_entered.connect(func(): btn.modulate = Color(1.15, 1.15, 1.15))
		btn.mouse_exited.connect(func(): btn.modulate = Color.WHITE)
		btn.pressed.connect(_pick.bind(id))
		var portrait := AtlasTexture.new()
		portrait.atlas = load("%s/%s-Idle.png" % [cfg.dir, cfg.dir.get_file()])
		portrait.region = Rect2(0, 0, 100, 100)
		var p := TextureRect.new()
		p.texture = portrait
		p.set_anchors_preset(Control.PRESET_FULL_RECT)
		p.offset_left = 20.0
		p.offset_top = 2.0
		p.offset_right = -20.0
		p.offset_bottom = -2.0
		p.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		p.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		p.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
		p.mouse_filter = Control.MOUSE_FILTER_IGNORE
		btn.add_child(p)
		var label := Label.new()
		label.text = cfg.dir.get_file()
		label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		box.add_child(btn)
		box.add_child(label)
		grid.add_child(box)


func _pick(id: String) -> void:
	Game.character = id
	Game.start(["res://scenes/level002.tscn"])
