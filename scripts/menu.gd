extends Control

const CHIP_TEX := preload("res://assets/menu/chip.png")
const CHIP_REGION := Rect2(0, 121, 1331, 424)  # content bbox — crops transparent padding
const CRIMSON := Color(0.86, 0.08, 0.24)

@onready var title: TextureRect = $Title
@onready var chips: VBoxContainer = $Chips
@onready var overlay: Control = $Overlay
@onready var volume: HSlider = $Overlay/Center/Panel/Content/Volume
@onready var fullscreen: CheckButton = $Overlay/Center/Panel/Content/Fullscreen

var _title_base_y := 0.0
var _t := 0.0


func _ready() -> void:
	_title_base_y = title.position.y
	for entry in [["Play", _on_play], ["Settings", _on_settings], ["Quit", _on_quit]]:
		chips.add_child(_chip(entry[0], entry[1]))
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


func _chip(label_text: String, action: Callable) -> TextureButton:
	var b := TextureButton.new()
	var at := AtlasTexture.new()
	at.atlas = CHIP_TEX
	at.region = CHIP_REGION
	b.texture_normal = at
	b.ignore_texture_size = true
	b.stretch_mode = TextureButton.STRETCH_KEEP_ASPECT_CENTERED
	b.custom_minimum_size = Vector2(300, 96)
	b.mouse_entered.connect(func(): b.modulate = Color(1.15, 1.15, 1.15))
	b.mouse_exited.connect(func(): b.modulate = Color.WHITE)
	b.pressed.connect(action)
	var l := Label.new()
	l.text = label_text
	l.set_anchors_preset(Control.PRESET_FULL_RECT)
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	l.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	l.add_theme_font_size_override("font_size", 36)
	l.add_theme_color_override("font_color", CRIMSON)
	l.add_theme_color_override("font_outline_color", Color(0.1, 0.02, 0.02))
	l.add_theme_constant_override("outline_size", 6)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	b.add_child(l)
	return b


func _on_play() -> void:
	get_tree().change_scene_to_file("res://scenes/select.tscn")


func _on_settings() -> void:
	overlay.visible = true


func _on_quit() -> void:
	get_tree().quit()
