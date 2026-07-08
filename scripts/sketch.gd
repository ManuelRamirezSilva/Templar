extends Control
# Inference mode: draw a level in-game with the legend colors the VLM was
# trained on, pick a biome, and Build POSTs the PNG to tools/sketch_server.py
# (/infer). The generated infer_NNN.tscn plays right away; Game then asks the
# server for follow-up levels in other biomes while you play (see game.gd).

# Color -> meaning, same palette as the training sketches (LEGEND in
# tools/sketch_server.py / tools/render_sketch.py).
const LEGEND := {
	"terrain": Color("#111111"), "start": Color("#1a9c26"),
	"enemy": Color("#d21f1f"), "coin": Color("#d4a017"),
	"chest": Color("#7a4a12"), "save door": Color("#0f8f8f"),
	"exit door / water": Color("#1f4fd2"),
}
# How the training sketches draw each element (glyph vocab of
# tools/render_sketch.py) — shown in the in-canvas legend panel.
const LEGEND_HELP := [
	["terrain", "ground: big filled shape - platform: small slab"],
	["start", "player start: arrow / flag / S mark"],
	["enemy", "small figure: circle w/ eyes, spiky blob"],
	["coin", "small ring or dot"],
	["chest", "box with a lid line"],
	["save door", "door arch near the start"],
	["exit door / water", "door arch at the goal"],
	["exit door / water", "water: wavy line along the bottom"],
]
var _color: Color = LEGEND["terrain"]
var _erasing := false
var _tool := "pen"  # pen | rect | circle
var _fill := false  # rect/circle: filled shape instead of outline
var _start := Vector2.ZERO
var _line: Line2D = null
var _poly: Polygon2D = null

var _status: Label
var _biome: OptionButton
var _build_btn: Button
var _width: HSlider
var _legend: PanelContainer

@onready var viewport: SubViewport = $VBox/Center/Canvas/View
@onready var strokes: Node2D = $VBox/Center/Canvas/View/Strokes
@onready var bar: HBoxContainer = $VBox/Bar


func _ready() -> void:
	var tools := ButtonGroup.new()
	for t in ["pen", "rect", "circle"]:
		var tb := Button.new()
		tb.text = t.capitalize()
		tb.add_theme_font_size_override("font_size", 16)
		tb.toggle_mode = true
		tb.button_group = tools
		tb.button_pressed = t == "pen"
		tb.toggled.connect(func(on: bool): if on: _tool = t)
		bar.add_child(tb)
	var fill := Button.new()
	fill.text = "Fill"
	fill.add_theme_font_size_override("font_size", 16)
	fill.toggle_mode = true
	fill.toggled.connect(func(on: bool): _fill = on)
	bar.add_child(fill)
	var colors := ButtonGroup.new()
	var first := true
	for cname in LEGEND:
		var sw := _swatch(cname, LEGEND[cname], colors)
		bar.add_child(sw)
		if first:
			sw.button_pressed = true
			first = false
	var eraser := Button.new()
	eraser.text = "Eraser"
	eraser.add_theme_font_size_override("font_size", 16)
	eraser.toggle_mode = true
	eraser.button_group = colors
	eraser.toggled.connect(func(on: bool): if on: _erasing = true)
	bar.add_child(eraser)
	_width = HSlider.new()
	_width.min_value = 2
	_width.max_value = 24
	_width.value = 5
	_width.custom_minimum_size = Vector2(70, 0)
	_width.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	bar.add_child(_width)
	_add_button("Undo", _undo)
	_add_button("Clear", _clear)
	_biome = OptionButton.new()
	_biome.add_theme_font_size_override("font_size", 16)
	for b in Game.BIOMES:
		_biome.add_item(b)
	bar.add_child(_biome)
	_build_btn = _add_button("Build", _build)
	var legend_btn := Button.new()
	legend_btn.text = "Legend"
	legend_btn.add_theme_font_size_override("font_size", 16)
	legend_btn.toggle_mode = true
	legend_btn.button_pressed = true
	legend_btn.toggled.connect(func(on: bool): _legend.visible = on)
	bar.add_child(legend_btn)
	_status = Label.new()
	_status.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_status.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_status.clip_text = true
	bar.add_child(_status)
	_add_button("Back", func(): get_tree().change_scene_to_file("res://scenes/menu.tscn"))
	$VBox/Center/Canvas.gui_input.connect(_canvas_input)
	_legend = _make_legend()
	$VBox/Center/Canvas.add_child(_legend)


func _swatch(cname: String, col: Color, group: ButtonGroup) -> Button:
	var b := Button.new()
	b.toggle_mode = true
	b.button_group = group
	b.custom_minimum_size = Vector2(30, 30)
	b.tooltip_text = cname
	var sb := StyleBoxFlat.new()
	sb.bg_color = col
	sb.set_corner_radius_all(6)
	var sb_on: StyleBoxFlat = sb.duplicate()
	sb_on.border_color = Color.WHITE
	sb_on.set_border_width_all(3)
	b.add_theme_stylebox_override("normal", sb)
	b.add_theme_stylebox_override("hover", sb)
	b.add_theme_stylebox_override("pressed", sb_on)
	b.toggled.connect(func(on: bool):
		if on:
			_color = col
			_erasing = false)
	return b


func _add_button(text: String, on_press: Callable) -> Button:
	var b := Button.new()
	b.text = text
	b.add_theme_font_size_override("font_size", 16)  # keep the bar in one row
	b.pressed.connect(on_press)
	bar.add_child(b)
	return b


# Semi-transparent "how to draw" card overlaid on the canvas corner; entries
# mirror the glyphs the training sketches use, so drawings stay in-distribution.
func _make_legend() -> PanelContainer:
	var panel := PanelContainer.new()
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0.08, 0.08, 0.08, 0.85)
	sb.set_corner_radius_all(8)
	sb.set_content_margin_all(10)
	panel.add_theme_stylebox_override("panel", sb)
	var v := VBoxContainer.new()
	panel.add_child(v)
	var title := Label.new()
	title.text = "How to draw"
	title.add_theme_font_size_override("font_size", 14)
	title.add_theme_color_override("font_color", Color(1, 1, 1))
	v.add_child(title)
	for entry in LEGEND_HELP:
		var row := HBoxContainer.new()
		var swatch := ColorRect.new()
		swatch.color = LEGEND[entry[0]]
		swatch.custom_minimum_size = Vector2(12, 12)
		swatch.size_flags_vertical = Control.SIZE_SHRINK_CENTER
		var lab := Label.new()
		lab.text = entry[1]
		lab.add_theme_font_size_override("font_size", 12)
		lab.add_theme_color_override("font_color", Color(0.88, 0.88, 0.88))
		row.add_child(swatch)
		row.add_child(lab)
		v.add_child(row)
	panel.set_anchors_and_offsets_preset(
		Control.PRESET_TOP_RIGHT, Control.PRESET_MODE_MINSIZE, 8)
	return panel


func _canvas_input(e: InputEvent) -> void:
	if e is InputEventMouseButton and e.button_index == MOUSE_BUTTON_LEFT:
		if e.pressed:
			_start = e.position
			if _tool != "pen" and _fill:
				_poly = Polygon2D.new()
				_poly.color = Color.WHITE if _erasing else _color
				_poly.polygon = _shape_points(e.position)
				strokes.add_child(_poly)
				return
			_line = Line2D.new()
			_line.width = _width.value * (4.0 if _erasing else 1.0)
			_line.default_color = Color.WHITE if _erasing else _color
			_line.begin_cap_mode = Line2D.LINE_CAP_ROUND
			_line.end_cap_mode = Line2D.LINE_CAP_ROUND
			_line.joint_mode = Line2D.LINE_JOINT_ROUND
			if _tool == "pen":
				_line.add_point(e.position)
				_line.add_point(e.position + Vector2(0.01, 0))  # a click leaves a dot
			else:
				_line.points = _shape_points(e.position)
			strokes.add_child(_line)
		else:
			_line = null
			_poly = null
	elif e is InputEventMouseMotion:
		if _poly:
			_poly.polygon = _shape_points(e.position)
		elif _line and _tool == "pen":
			_line.add_point(e.position)
		elif _line:
			_line.points = _shape_points(e.position)


# Rect/circle live preview: the outline (or fill polygon) between the drag
# corners, rebuilt every motion event.
func _shape_points(cur: Vector2) -> PackedVector2Array:
	var pts := PackedVector2Array()
	var r := Rect2(_start, cur - _start).abs()
	if _tool == "rect":
		for p in [r.position, Vector2(r.end.x, r.position.y), r.end,
				Vector2(r.position.x, r.end.y), r.position]:
			pts.append(p)
	else:  # ellipse inscribed in the drag box
		var c := r.get_center()
		for i in 49:
			var a := TAU * i / 48.0
			pts.append(c + Vector2(cos(a) * r.size.x, sin(a) * r.size.y) * 0.5)
	return pts


func _undo() -> void:
	var n := strokes.get_child_count()
	if n > 0:
		strokes.get_child(n - 1).free()


func _clear() -> void:
	for c in strokes.get_children():
		c.free()


func _build() -> void:
	_build_btn.disabled = true
	_status.text = "building…"
	await RenderingServer.frame_post_draw
	var png := viewport.get_texture().get_image().save_png_to_buffer()
	var http := HTTPRequest.new()
	add_child(http)
	var biome := _biome.get_item_text(_biome.selected)
	if http.request_raw(Game.SKETCH_SERVER + "/infer?biome=" + biome,
			["Content-Type: image/png"], HTTPClient.METHOD_POST, png) != OK:
		http.queue_free()
		_fail("could not reach the sketch server")
		return
	var res: Array = await http.request_completed
	http.queue_free()
	var body: Variant = JSON.parse_string(
		(res[3] as PackedByteArray).get_string_from_utf8())
	if typeof(body) != TYPE_DICTIONARY:
		_fail("no server — run tools/sketch_server.py")
		return
	if not body.get("ok", false):
		_fail(str(body.get("error", "unknown error")))
		return
	var q: Array[String] = ["res://scenes/%s.tscn" % body["name"]]
	Game.queued_levels = q
	# seed the biome cycle: follow-ups tour the not-yet-played biomes
	Game.biomes_played.clear()
	Game.biomes_played.append(biome)
	get_tree().change_scene_to_file("res://scenes/select.tscn")


func _fail(msg: String) -> void:
	_status.text = "failed: " + msg
	_build_btn.disabled = false
