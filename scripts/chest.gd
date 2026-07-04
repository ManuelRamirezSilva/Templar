class_name Chest
extends Area2D
# Touch chest: plays the open animation, then offers 1 of 3 locked abilities.
# The chosen one is applied to the player and unlocked in the HUD.

const SHEET := preload("res://assets/items/coins-chests-etc-2-0.png")
# Open animation of the brown chest in the STORAGE section of the sheet:
# 4 frames, 16px apart, lid rising. chest.png (the closed placeholder) is frame 0.
const FRAME_XS := [16, 32, 48, 64]
const FRAME_RECT := Rect2(0, 542, 16, 18)

var opened := false

@onready var sprite: AnimatedSprite2D = $Sprite


func _ready() -> void:
	var frames := SpriteFrames.new()
	frames.add_animation("open")
	frames.set_animation_loop("open", false)
	frames.set_animation_speed("open", 8.0)
	for x in FRAME_XS:
		var at := AtlasTexture.new()
		at.atlas = SHEET
		at.region = Rect2(Vector2(x, FRAME_RECT.position.y), FRAME_RECT.size)
		frames.add_frame("open", at)
	sprite.sprite_frames = frames
	sprite.animation = "open"
	sprite.frame = 0
	body_entered.connect(_on_body_entered)


# Levels from the VLM pipeline place chests as plain Sprite2D nodes named
# Chest* — swap those placeholders for live chest scenes at level start.
static func upgrade_placeholders(root: Node) -> void:
	var scene: PackedScene = load("res://scenes/chest.tscn")
	for s in root.find_children("Chest*", "Sprite2D", true, false):
		var c := scene.instantiate()
		c.position = s.position
		s.get_parent().add_child.call_deferred(c)
		s.queue_free()


func _on_body_entered(body: Node) -> void:
	if opened or not body.is_in_group("player") or body.get("dead"):
		return
	opened = true
	sprite.play("open")
	await sprite.animation_finished
	_offer_abilities(body)


func _offer_abilities(player: Node) -> void:
	var locked: Array = Game.ABILITIES.keys().filter(func(c): return c not in Game.abilities)
	locked.shuffle()
	var offer := locked.slice(0, 3)
	if offer.is_empty():
		return  # everything already unlocked; the chest is just decor

	var layer := CanvasLayer.new()
	layer.process_mode = Node.PROCESS_MODE_ALWAYS
	add_child(layer)
	get_tree().paused = true

	var dim := ColorRect.new()
	dim.color = Color(0, 0, 0, 0.6)
	dim.set_anchors_preset(Control.PRESET_FULL_RECT)
	layer.add_child(dim)
	var center := CenterContainer.new()
	center.set_anchors_preset(Control.PRESET_FULL_RECT)
	layer.add_child(center)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 24)
	center.add_child(box)
	var title := Label.new()
	title.text = "Choose an ability"
	title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	title.add_theme_font_size_override("font_size", 40)
	title.add_theme_constant_override("outline_size", 8)
	title.add_theme_color_override("font_outline_color", Color.BLACK)
	box.add_child(title)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 24)
	row.alignment = BoxContainer.ALIGNMENT_CENTER
	box.add_child(row)
	for color in offer:
		row.add_child(_ability_card(color, player, layer))


func _ability_card(color: String, player: Node, layer: CanvasLayer) -> TextureButton:
	var info: Dictionary = Game.ABILITIES[color]
	var b := Ui.square_chip_button(Vector2(320, 256))
	var v := VBoxContainer.new()
	v.set_anchors_preset(Control.PRESET_FULL_RECT)
	v.offset_left = 36.0
	v.offset_top = 26.0
	v.offset_right = -36.0
	v.offset_bottom = -26.0
	v.alignment = BoxContainer.ALIGNMENT_CENTER
	v.add_theme_constant_override("separation", 10)
	v.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var icon := TextureRect.new()
	icon.texture = load("res://assets/abilities/icons/%s.png" % info.icon)
	icon.custom_minimum_size = Vector2(96, 96)
	icon.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	icon.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	icon.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	icon.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	v.add_child(icon)
	var name_l := Label.new()
	name_l.text = info.name
	name_l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	name_l.add_theme_font_size_override("font_size", 28)
	name_l.add_theme_color_override("font_color", Ui.CRIMSON)
	v.add_child(name_l)
	var desc_l := Label.new()
	desc_l.text = info.desc
	desc_l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	desc_l.autowrap_mode = TextServer.AUTOWRAP_WORD
	desc_l.custom_minimum_size = Vector2(240, 0)
	desc_l.add_theme_font_size_override("font_size", 18)
	v.add_child(desc_l)
	b.add_child(v)
	b.pressed.connect(func():
		get_tree().paused = false
		layer.queue_free()
		player.unlock_ability(color))
	return b
