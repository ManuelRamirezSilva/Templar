extends Control
# Defeat screen: shown by player.gd _die() when all hearts are lost.
# Displays how far the run got; Menu goes home. Game.start() resets the run.


func _ready() -> void:
	$Center/VBox/Stats.text = "Reached level %d   ·   %d coins" % [
		Game.levels_passed + 1, Game.coins]
	var b := Ui.chip_button("Menu", Vector2(280, 72), 28)
	b.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	b.pressed.connect(func(): get_tree().change_scene_to_file("res://scenes/menu.tscn"))
	$Center/VBox.add_child(b)
