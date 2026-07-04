class_name Pause
extends CanvasLayer
# ESC in a level: pause + Continue / Settings / Quit. Settings mirrors the
# main menu overlay (volume + fullscreen) on a square chip panel.
# ponytail: settings widgets duplicated from menu.tscn; extract a shared
# scene if a third copy ever appears.

var menu: Control
var main_box: VBoxContainer
var settings_panel: Control


func _init() -> void:
	layer = 2
	process_mode = Node.PROCESS_MODE_ALWAYS


func _ready() -> void:
	menu = Control.new()
	menu.set_anchors_preset(Control.PRESET_FULL_RECT)
	menu.visible = false
	add_child(menu)

	var dim := ColorRect.new()
	dim.color = Color(0, 0, 0, 0.6)
	dim.set_anchors_preset(Control.PRESET_FULL_RECT)
	menu.add_child(dim)
	var center := CenterContainer.new()
	center.set_anchors_preset(Control.PRESET_FULL_RECT)
	menu.add_child(center)

	main_box = VBoxContainer.new()
	main_box.add_theme_constant_override("separation", 8)
	center.add_child(main_box)
	for entry in [["Continue", _close], ["Settings", _show_settings], ["Quit", _quit]]:
		var b := Ui.chip_button(entry[0])
		b.pressed.connect(entry[1])
		main_box.add_child(b)

	settings_panel = _build_settings()
	settings_panel.visible = false
	center.add_child(settings_panel)


func _unhandled_input(event: InputEvent) -> void:
	if not event.is_action_pressed("ui_cancel"):
		return
	if menu.visible:
		_close()
	elif not get_tree().paused:  # already paused by something else (chest pick)
		menu.visible = true
		get_tree().paused = true


func _close() -> void:
	menu.visible = false
	main_box.visible = true
	settings_panel.visible = false
	get_tree().paused = false


func _show_settings() -> void:
	main_box.visible = false
	settings_panel.visible = true


func _quit() -> void:
	get_tree().paused = false
	get_tree().change_scene_to_file("res://scenes/menu.tscn")


func _build_settings() -> Control:
	var panel := TextureRect.new()
	panel.texture = Ui.square_chip_texture()
	panel.custom_minimum_size = Vector2(520, 411)
	panel.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	panel.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	var content := VBoxContainer.new()
	content.set_anchors_preset(Control.PRESET_FULL_RECT)
	content.offset_left = 80.0
	content.offset_top = 60.0
	content.offset_right = -80.0
	content.offset_bottom = -60.0
	content.alignment = BoxContainer.ALIGNMENT_CENTER
	content.add_theme_constant_override("separation", 12)
	panel.add_child(content)

	var vol_label := Label.new()
	vol_label.text = "Master Volume"
	vol_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	content.add_child(vol_label)
	var volume := HSlider.new()
	volume.custom_minimum_size = Vector2(200, 16)
	volume.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	volume.max_value = 1.0
	volume.step = 0.05
	var bg := StyleBoxFlat.new()
	bg.bg_color = Color(0.12, 0.08, 0.08, 0.9)
	bg.set_corner_radius_all(3)
	var fill := StyleBoxFlat.new()
	fill.bg_color = Color(0.86, 0.08, 0.24)
	fill.set_corner_radius_all(3)
	volume.add_theme_stylebox_override("slider", bg)
	volume.add_theme_stylebox_override("grabber_area", fill)
	volume.add_theme_stylebox_override("grabber_area_highlight", fill)
	volume.value = db_to_linear(AudioServer.get_bus_volume_db(0))
	volume.value_changed.connect(func(v): AudioServer.set_bus_volume_db(0, linear_to_db(maxf(v, 0.0001))))
	content.add_child(volume)

	var fullscreen := CheckButton.new()
	fullscreen.flat = true
	fullscreen.text = "Fullscreen"
	fullscreen.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	fullscreen.button_pressed = DisplayServer.window_get_mode() == DisplayServer.WINDOW_MODE_FULLSCREEN
	fullscreen.toggled.connect(func(on): DisplayServer.window_set_mode(
		DisplayServer.WINDOW_MODE_FULLSCREEN if on else DisplayServer.WINDOW_MODE_WINDOWED))
	content.add_child(fullscreen)

	var back := Button.new()
	back.flat = true
	back.text = "Back"
	back.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	back.pressed.connect(func():
		settings_panel.visible = false
		main_box.visible = true)
	content.add_child(back)
	return panel
