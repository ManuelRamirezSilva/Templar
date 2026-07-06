extends Control
# Character select: one square-chip card per Roster.PLAYERS entry.

const SQUARE_CHIP := preload("res://assets/menu/square-chip.png")
const SQUARE_REGION := Rect2(242, 80, 1052, 844)  # content bbox — crops transparent padding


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
		btn.add_child(_portrait(cfg.dir))
		var label := Label.new()
		label.text = cfg.dir.get_file()
		label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		box.add_child(btn)
		box.add_child(label)
		grid.add_child(box)
	var back := Ui.chip_button("Back", Vector2(220, 70), 28)
	back.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	back.pressed.connect(func(): get_tree().change_scene_to_file("res://scenes/menu.tscn"))
	$Center/VBox.add_child(back)


# The 100x100 idle frames are mostly empty space; crop to the character's
# actual pixels so portraits render big inside the card.
func _portrait(dir: String) -> TextureRect:
	var sheet: Texture2D = load("%s/%s-Idle.png" % [dir, dir.get_file()])
	var img := sheet.get_image()
	if img.is_compressed():
		img.decompress()
	var used := img.get_region(Rect2i(0, 0, 100, 100)).get_used_rect().grow(4) \
		.intersection(Rect2i(0, 0, 100, 100))
	var portrait := AtlasTexture.new()
	portrait.atlas = sheet
	portrait.region = Rect2(used)
	var p := TextureRect.new()
	p.texture = portrait
	p.set_anchors_preset(Control.PRESET_FULL_RECT)
	p.offset_left = 16.0
	p.offset_top = 8.0
	p.offset_right = -16.0
	p.offset_bottom = -8.0
	p.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	p.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	p.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	p.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return p


func _pick(id: String) -> void:
	Game.character = id
	var levels: Array[String] = Game.queued_levels.duplicate()
	Game.queued_levels.clear()
	if levels.is_empty():
		levels = _story_levels()   # the campaign: new biome + harder each level
	if levels.is_empty():
		levels = ["res://scenes/level002.tscn"]
	Game.start(levels)


# story_NN_<biome>.tscn written by tools/gen_story.py; NN = campaign order
# (one level per biome, difficulty ramping). Exit doors chain via next_door.
func _story_levels() -> Array[String]:
	var found: Array[String] = []
	var dir := DirAccess.open("res://scenes")
	if dir == null:
		return found
	for f in dir.get_files():
		if f.begins_with("story_") and f.ends_with(".tscn"):
			found.append("res://scenes/" + f)
	found.sort()
	return found
