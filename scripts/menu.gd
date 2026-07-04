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
	for entry in [["Play", _on_play], ["Settings", _on_settings], ["Quit", _on_quit]]:
		var b := Ui.chip_button(entry[0])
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


func _on_settings() -> void:
	overlay.visible = true


func _on_quit() -> void:
	get_tree().quit()
