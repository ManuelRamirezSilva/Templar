extends Area2D
## A portal door: stand on it and press "interact" (S / Down).
## target_scene set = go there; next_door = advance Game's playlist;
## neither = decorative (e.g. a save point with nowhere to go yet).

@export_file("*.tscn") var target_scene: String = ""
@export var next_door := false
@export var door_texture: Texture2D

var _player_inside := false


func _ready() -> void:
	if door_texture:
		$Sprite2D.texture = door_texture
	body_entered.connect(func(b): if b.is_in_group("player"): _player_inside = true)
	body_exited.connect(func(b): if b.is_in_group("player"): _player_inside = false)


func _process(_delta: float) -> void:
	if not _player_inside or not Input.is_action_just_pressed("interact"):
		return
	if target_scene != "":
		get_tree().change_scene_to_file(target_scene)
	elif next_door:
		Game.next_level()
