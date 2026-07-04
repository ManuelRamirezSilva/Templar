class_name Ui
# Shared menu widgets.

const CHIP_TEX := preload("res://assets/menu/chip.png")
const CHIP_REGION := Rect2(0, 122, 1331, 403)  # content bbox — crops transparent padding
const CRIMSON := Color(0.86, 0.08, 0.24)


static func chip_button(label_text: String, size := Vector2(300, 96), font_size := 36) -> TextureButton:
	var b := TextureButton.new()
	var at := AtlasTexture.new()
	at.atlas = CHIP_TEX
	at.region = CHIP_REGION
	b.texture_normal = at
	b.ignore_texture_size = true
	b.stretch_mode = TextureButton.STRETCH_KEEP_ASPECT_CENTERED
	b.custom_minimum_size = size
	b.mouse_entered.connect(func(): b.modulate = Color(1.15, 1.15, 1.15))
	b.mouse_exited.connect(func(): b.modulate = Color.WHITE)
	var l := Label.new()
	l.text = label_text
	l.set_anchors_preset(Control.PRESET_FULL_RECT)
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	l.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	l.add_theme_font_size_override("font_size", font_size)
	l.add_theme_color_override("font_color", CRIMSON)
	l.add_theme_color_override("font_outline_color", Color(0.1, 0.02, 0.02))
	l.add_theme_constant_override("outline_size", 6)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	b.add_child(l)
	return b
