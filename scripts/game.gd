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

# Coins collected this run. Carries across levels, reset on death.
var coins := 0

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
	if playlist.is_empty():
		get_tree().change_scene_to_file("res://scenes/select.tscn")
		return
	get_tree().change_scene_to_file(playlist[0])


func next_level() -> void:
	level_index += 1
	if level_index < playlist.size():
		get_tree().change_scene_to_file(playlist[level_index])
	else:
		# playlist exhausted (or level launched directly, e.g. F6) -> select
		playlist = []
		level_index = 0
		get_tree().change_scene_to_file("res://scenes/select.tscn")
