extends Control
# Victory screen: shown by Game.next_level() when the run's last exit door
# is passed. Displays the run's tally; Menu goes home.


func _ready() -> void:
	$Center/VBox/Stats.text = "Level %d   ·   %d coins" % [Game.player_level, Game.coins]
	var b := Ui.chip_button("Menu", Vector2(280, 72), 28)
	b.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	b.pressed.connect(func(): get_tree().change_scene_to_file("res://scenes/menu.tscn"))
	$Center/VBox.add_child(b)
