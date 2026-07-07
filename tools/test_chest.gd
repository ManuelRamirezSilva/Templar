extends Node
# Headless check: chest placeholder upgrade, open animation, ability pick,
# and HUD slot unlock, end to end inside level002.
# Run: flatpak run org.godotengine.Godot --path "$(pwd)" --headless res://tools/test_chest.tscn


func _ready() -> void:
	get_tree().create_timer(10.0).timeout.connect(func():
		printerr("FAIL: timed out")
		get_tree().quit(1))
	add_child(load("res://scenes/level002.tscn").instantiate())
	await get_tree().create_timer(0.3).timeout

	var chests := []
	for a in find_children("*", "Area2D", true, false):
		if a is Chest:
			chests.append(a)
	_assert(chests.size() == 1, "placeholder upgraded to 1 live chest, got %d" % chests.size())
	var chest: Chest = chests[0]
	_assert(chest.sprite.sprite_frames.get_frame_count("open") == 4, "open anim has 4 frames")

	var player: Node2D = get_tree().get_first_node_in_group("player")
	player.global_position = chest.global_position
	await get_tree().create_timer(1.5).timeout  # touch + open animation + UI up

	_assert(get_tree().paused, "tree paused while picking")
	var buttons := chest.find_children("*", "BaseButton", true, false)
	_assert(buttons.size() == 3, "3 ability cards offered, got %d" % buttons.size())
	(buttons[0] as BaseButton).pressed.emit()
	await get_tree().process_frame

	_assert(not get_tree().paused, "tree unpaused after pick")
	_assert(Game.abilities.size() == 1, "one ability unlocked")
	var color: String = Game.abilities.keys()[0]  # color -> level since chest leveling
	var slot: TextureRect = player.slots_box.get_child(player.SLOT_COLORS.find(color))
	_assert("icons_slots_locked" not in slot.texture.resource_path, "HUD slot shows unlocked icon")

	# knight's melee hitbox tip follows the combo step's measured weapon reach
	var hb: Area2D = player.get_node("Hitbox")
	var hs: CollisionShape2D = hb.get_node("HitboxShape")
	_assert(absf(hb.position.x) + hs.shape.size.x / 2.0 == 60.0, "knight step-1 tip at 60")
	player.combo_step = 3
	player._do_attack_step()
	_assert(absf(hb.position.x) + hs.shape.size.x / 2.0 == 123.0, "knight step-3 tip at 123")
	player._cancel_attack()

	# HUD coin icon spins
	_assert(player.get_node("HUD/CoinRow/CoinIcon").texture is AnimatedTexture, "HUD coin animated")

	# water is taken out: the prop and its shading remove themselves
	_assert(find_children("Water", "", true, false).is_empty(), "water prop removed")
	_assert(find_children("WaterBody", "", true, false).is_empty(), "water shading removed")

	# coin spin animation built from the sheet
	var coin: AnimatedSprite2D = find_children("*", "AnimatedSprite2D", true, false).filter(
		func(s): return s.get_parent().name.begins_with("Coin"))[0]
	_assert(coin.sprite_frames.get_frame_count("spin") == 13, "coin has 13 spin/shine frames")
	_assert(coin.is_playing(), "coin animation playing")

	# hearts share one shimmer AnimatedTexture
	var heart: TextureRect = player.hearts_box.get_child(0)
	_assert(heart.texture is AnimatedTexture and heart.texture.frames == 6, "heart shimmer texture")
	# resting frame must be pixel-identical to the standalone heart icon
	var got: Image = (heart.texture as AnimatedTexture).get_frame_texture(0).get_image()
	var ref: Image = (load("res://assets/icons/heart.png") as Texture2D).get_image()
	if ref.is_compressed():
		ref.decompress()
	_assert(got.get_size() == ref.get_size(), "heart frame 0 size matches heart.png")
	var bad := 0
	for y in ref.get_height():
		for x in ref.get_width():
			# transparent pixels carry junk RGB that differs between imports — skip
			if (got.get_pixel(x, y).a > 0.0 or ref.get_pixel(x, y).a > 0.0) \
					and got.get_pixel(x, y) != ref.get_pixel(x, y):
				bad += 1
	_assert(bad == 0, "heart frame 0 visible pixels match heart.png (%d differ)" % bad)

	# archer skeleton: shooting while wandering (dir != 0) must not freeze it
	var arch := (load("res://scenes/enemy.tscn") as PackedScene).instantiate()
	arch.kind = "skeleton_archer"
	player.get_parent().add_child(arch)
	arch.global_position = player.global_position + Vector2(-300, 0)
	arch.think_timer.stop()
	arch.dir = 1.0
	await get_tree().create_timer(1.4).timeout  # shoots immediately; anim well over
	_assert(not arch.attacking, "archer not stuck in attacking after shot")

	# melee swing stretches the contact box to the weapon tip, then restores
	var orc := (load("res://scenes/enemy.tscn") as PackedScene).instantiate()
	orc.kind = "orc"
	player.get_parent().add_child(orc)
	orc.global_position = player.global_position + Vector2(-2000, 0)  # out of aggro
	orc.think_timer.stop()
	var base_w: float = orc.dmg_shape.shape.size.x
	_assert(base_w == 72.0, "orc contact box sized from sprite (72)")
	orc._melee_attack()
	_assert(orc.dmg_shape.shape.size.x == 72.0 / 2.0 + 70.0, "orc swing reaches weapon tip")
	_assert(orc.dmg_shape.position.x != 0.0, "orc swing box shifted forward")
	orc._on_anim_finished()
	_assert(orc.dmg_shape.shape.size.x == base_w and orc.dmg_shape.position.x == 0.0,
		"orc contact box restored after swing")

	# hp bar is always visible (mobs read at a glance) and reflects damage
	_assert(orc.bar.visible, "enemy hp bar visible")
	_assert(is_equal_approx(orc.bar_fill.size.x, 46.0), "enemy hp bar starts full")
	orc.hit(1)
	_assert(is_equal_approx(orc.bar_fill.size.x, 46.0 * 2.0 / 3.0), "enemy hp bar reflects damage")

	# player stats readout in the HUD
	_assert("DMG" in player.stats_label.text and "SPD" in player.stats_label.text,
		"player stats shown in HUD")

	# ESC opens the pause menu and pauses; ESC again closes
	_press_esc()
	await get_tree().process_frame
	_assert(get_tree().paused, "ESC pauses the tree")
	var pause: Pause = null
	for n in player.get_children():
		if n is Pause:
			pause = n
	_assert(pause != null and pause.menu.visible, "pause menu visible")
	_press_esc()
	await get_tree().process_frame
	_assert(not get_tree().paused, "ESC again unpauses")
	_assert(not pause.menu.visible, "pause menu hidden")

	print("chest test: PASS")
	get_tree().quit(0)


func _press_esc() -> void:
	var down := InputEventAction.new()
	down.action = "ui_cancel"
	down.pressed = true
	Input.parse_input_event(down)
	var up := InputEventAction.new()
	up.action = "ui_cancel"
	Input.parse_input_event(up)


func _assert(cond: bool, what: String) -> void:
	if not cond:
		printerr("FAIL: " + what)
		get_tree().quit(1)
