extends Node

# Selected playable character id (a key of Roster.PLAYERS).
# Set by the select screen; survives scene reloads on death.
var character := "knight"

# Level playlist: exit doors (next_door) advance through it. Filled by the
# select screen today; later by the VLM level-generation flow.
var playlist: Array[String] = []
var level_index := 0

# Coins collected this run. Carries across levels, reset on death.
var coins := 0


func start(levels: Array[String]) -> void:
	playlist = levels
	level_index = 0
	coins = 0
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
