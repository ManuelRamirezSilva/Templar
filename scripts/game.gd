extends Node

# Selected playable character id (a key of Roster.PLAYERS).
# Set by the select screen; survives scene reloads on death.
var character := "knight"

# Level playlist: exit doors (next_door) advance through it. Filled by the
# select screen today; later by the VLM level-generation flow.
var playlist: Array[String] = []
var level_index := 0

# Community levels queued by the menu's Community chip; consumed (and cleared)
# by the select screen's _pick().
var queued_levels: Array[String] = []

# Inference mode: the sketch scene builds infer_* levels via the sketch server
# (tools/sketch_server.py); while one is played, /followup generates the next
# level (same sketch, different biome) in the background and it is appended to
# the playlist so the exit door chains into it.
const SKETCH_SERVER := "http://127.0.0.1:8080"  # ponytail: same-machine demo; make it a setting if it ever runs remote
var _followup_pending := false

# Keep in sync with BIOMES in tools/tscn_from_json.py.
const BIOMES := ["GrassLand", "Desert", "SnowLand", "Dungeon", "Cave",
	"Factory", "Stronghold"]
# Biomes played this inference run — follow-ups cycle through the unplayed
# ones before repeating. Seeded by sketch.gd with the first level's biome.
var biomes_played: Array[String] = []

# Levels passed this run (exit doors crossed). Shown in the HUD; every 7
# enemies spawn upgraded (enemy.gd) and follow-up levels gain extra enemies.
var levels_passed := 0

# Coins collected this run. Carries across levels, reset on death.
var coins := 0

# Coin level-ups: +1 point to every stat, +2 to one random one per level
# (player.gd applies the points). Each level costs one coin more than the
# last — 3, 4, 5, ... — so thresholds sit at 3, 7, 12, 18, ... total coins.
# Stored here (like abilities) to survive scene changes; reset on death / new run.
const LEVEL_UP_COINS := 3
var player_level := 0
var stat_points: Dictionary = {}  # stat name (player.STATS) -> points


func coins_for_level(level: int) -> int:
	return level * LEVEL_UP_COINS + int(level * (level - 1) / 2.0)

# Ability catalog: one per HUD slot color, unlocked by opening chests.
const ABILITIES := {
	"Red":    {"name": "Might",      "desc": "+1 attack damage",        "icon": "Red1"},
	"Blue":   {"name": "Sky Leap",   "desc": "+1 mid-air jump",         "icon": "Blue2"},
	"Green":  {"name": "Vitality",   "desc": "+1 max heart",            "icon": "Green2"},
	"Yellow": {"name": "Swiftness",  "desc": "+20% move speed",         "icon": "Yellow2"},
	"Purple": {"name": "Shadowstep", "desc": "Dash cooldown halved",    "icon": "Purple2"},
	"White":  {"name": "Aegis",      "desc": "Hit protection lasts 2x", "icon": "White4"},
}

# Abilities held this run: color (key of ABILITIES) -> level (1+). Chests can
# grant the same color again to level it up. Lost on death, reset on start().
var abilities: Dictionary = {}


# 3 -> "III"; 0 or less -> "" (no numeral on locked slots)
static func roman(n: int) -> String:
	var out := ""
	var vals := [1000, 900, 500, 400, 100, 90, 50, 40, 10, 9, 5, 4, 1]
	var syms := ["M", "CM", "D", "CD", "C", "XC", "L", "XL", "X", "IX", "V", "IV", "I"]
	for i in vals.size():
		while n >= vals[i]:
			out += syms[i]
			n -= vals[i]
	return out


func start(levels: Array[String]) -> void:
	playlist = levels
	level_index = 0
	coins = 0
	abilities = {}
	player_level = 0
	stat_points = {}
	levels_passed = 0
	if playlist.is_empty():
		get_tree().change_scene_to_file("res://scenes/select.tscn")
		return
	get_tree().change_scene_to_file(playlist[0])
	_maybe_generate_followup()
	_maybe_capture_level()


func next_level() -> void:
	if level_index + 1 >= playlist.size() and _followup_pending:
		return  # follow-up still generating — the door works once it lands
	levels_passed += 1
	level_index += 1
	if level_index < playlist.size():
		get_tree().change_scene_to_file(playlist[level_index])
		_maybe_generate_followup()
		_maybe_capture_level()
	else:
		playlist = []
		level_index = 0
		get_tree().change_scene_to_file("res://scenes/select.tscn")


# Fire-and-forget: while the player plays the last infer_* level of the
# playlist, ask the sketch server for the follow-up (same sketch, new biome).
func _maybe_generate_followup() -> void:
	if _followup_pending or playlist.is_empty() or level_index + 1 < playlist.size():
		return
	var current: String = playlist[level_index].get_file().get_basename()
	if not current.begins_with("infer_"):
		return
	_followup_pending = true
	var biome := _next_biome()
	# append to the playlist we started from — if the player begins another
	# run meanwhile, start() rebinds `playlist` and this append is a no-op
	var pl := playlist
	var http := HTTPRequest.new()
	add_child(http)
	if http.request(SKETCH_SERVER + "/followup?name=" + current
			+ "&biome=" + biome + "&level=" + str(levels_passed + 2),
			[], HTTPClient.METHOD_POST) == OK:
		var res: Array = await http.request_completed
		var body: Variant = JSON.parse_string(
			(res[3] as PackedByteArray).get_string_from_utf8())
		if typeof(body) == TYPE_DICTIONARY and body.get("ok", false):
			pl.append("res://scenes/%s.tscn" % body["name"])
			biomes_played.append(body.get("biome", biome))
	http.queue_free()
	_followup_pending = false


# Whole-level screenshot of the infer level being entered, POSTed to the
# sketch server for the run record (dataset/runs/). Renders a frozen second
# copy of the scene in an offscreen SubViewport — same technique as
# tools/capture_levels.gd — so the shot covers the full level, not the camera.
func _maybe_capture_level() -> void:
	var path: String = playlist[level_index]
	var lname := path.get_file().get_basename()
	if not lname.begins_with("infer_"):
		return
	var scene: PackedScene = load(path)
	if scene == null:
		return
	var level := scene.instantiate()
	var terrain := level.get_node_or_null("Terrain") as TileMapLayer
	var rect: Rect2i = terrain.get_used_rect() if terrain else Rect2i(0, 0, 34, 19)
	var vp := SubViewport.new()
	vp.size = Vector2i((rect.position.x + rect.size.x) * 48,
			(rect.position.y + rect.size.y + 2) * 48)
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	vp.add_child(level)
	add_child(vp)
	# freeze entities at authored positions; full-level view, no HUD
	level.process_mode = Node.PROCESS_MODE_DISABLED
	var cam := level.get_node_or_null("Player/Camera2D") as Camera2D
	if cam:
		cam.enabled = false
	var hud := level.get_node_or_null("Player/HUD")
	if hud:
		hud.visible = false
	await RenderingServer.frame_post_draw
	await RenderingServer.frame_post_draw
	var png := vp.get_texture().get_image().save_png_to_buffer()
	vp.queue_free()
	var http := HTTPRequest.new()
	add_child(http)
	if http.request_raw(SKETCH_SERVER + "/shot?name=" + lname,
			["Content-Type: image/png"], HTTPClient.METHOD_POST, png) == OK:
		await http.request_completed
	http.queue_free()


# Follow-ups tour every biome before any repeats; each new cycle starts from
# a random biome (never the one just played), so runs don't loop identically.
func _next_biome() -> String:
	var pool := BIOMES.filter(func(b): return b not in biomes_played)
	if pool.is_empty():
		var last: Variant = biomes_played.back() if not biomes_played.is_empty() else ""
		biomes_played.clear()
		pool = BIOMES.filter(func(b): return b != last)
	return pool.pick_random() as String
