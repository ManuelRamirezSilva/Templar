extends Node
# Headless check: coin level-ups (ramping thresholds 3, 7, 12, ...; +1 point
# to every stat, +2 to one random one), persistence via Game, enemy coin
# drops, and combo backswing hitboxes.
# Run: flatpak run org.godotengine.Godot --path "$(pwd)" --headless res://tools/test_levelup.tscn


func _ready() -> void:
	get_tree().create_timer(10.0).timeout.connect(func():
		printerr("FAIL: timed out")
		get_tree().quit(1))
	Game.coins = 0
	Game.player_level = 0
	Game.stat_points = {}
	Game.abilities = {}
	Game.levels_passed = 0
	add_child(load("res://scenes/level002.tscn").instantiate())
	await get_tree().create_timer(0.3).timeout
	var player: CharacterBody2D = get_tree().get_first_node_in_group("player")
	var dmg0: int = player.base_damage
	var spd0: float = player.speed
	var hp0: int = player.max_health
	var jumps0: int = player.max_air_jumps

	player.collect_coin()
	player.collect_coin()
	_assert(Game.player_level == 0, "no level-up before 3 coins")
	_assert(player.base_damage == dmg0, "stats untouched before 3 coins")

	player.collect_coin()
	_assert(Game.player_level == 1, "3rd coin levels up")
	var total := 0
	for stat in player.STATS:
		total += Game.stat_points.get(stat, 0)
	_assert(total == player.STATS.size() + 1, "+1 per stat plus +2 on the random one")
	_assert(Game.stat_points.values().max() == 2, "exactly one stat got the +2")
	_assert(player.base_damage >= dmg0 + 1, "DMG grew")
	_assert(player.speed >= spd0 + 20.0, "SPD grew")
	_assert(player.max_health >= hp0 + 1, "HP grew")
	_assert(player.max_air_jumps >= jumps0 + 1, "JUMP grew")
	_assert(player.hearts_box.get_child_count() == player.max_health,
		"HUD hearts follow max HP")
	_assert("LVL 1" in player.stats_label.text, "HUD shows the level")

	# each level costs one coin more: thresholds at 3, 7, 12, ...
	_assert(Game.coins_for_level(1) == 3 and Game.coins_for_level(2) == 7
		and Game.coins_for_level(3) == 12, "thresholds ramp 3, 7, 12")
	for _i in 3:  # coins 4-6: still level 1
		player.collect_coin()
	_assert(Game.player_level == 1, "level 2 not reached at 6 coins")
	player.collect_coin()  # 7th
	_assert(Game.player_level == 2, "7th coin reaches level 2")

	# points persist through Game: a fresh player spawns with the same stats
	var p2: CharacterBody2D = (load("res://scenes/player.tscn") as PackedScene).instantiate()
	add_child(p2)
	await get_tree().process_frame
	_assert(p2.base_damage == player.base_damage, "DMG persists to a fresh player")
	_assert(is_equal_approx(p2.speed, player.speed), "SPD persists")
	_assert(p2.max_health == player.max_health, "HP persists")
	_assert(p2.max_air_jumps == player.max_air_jumps, "JUMP persists")

	# combo steps with a visible backsweep also hit behind (knight step 2)
	player.combo_step = 2
	player._do_attack_step()
	var hb: Area2D = player.get_node("Hitbox")
	var hs: CollisionShape2D = hb.get_node("HitboxShape")
	_assert(hb.position.x - hs.shape.size.x / 2.0 == -51.0, "knight step-2 covers 51px behind")
	_assert(hb.position.x + hs.shape.size.x / 2.0 == 81.0, "knight step-2 tip at 81")
	player._cancel_attack()

	# enemies drop a coin where they die
	var enemy := (load("res://scenes/enemy.tscn") as PackedScene).instantiate()
	add_child(enemy)
	enemy.global_position = Vector2(4000.0, -4000.0)  # far from the player
	await get_tree().process_frame
	var before := _coin_count()
	enemy.die()
	await get_tree().process_frame  # coin is added deferred
	_assert(_coin_count() == before + 1, "dead enemy dropped a coin")
	_assert(enemy.level == 1, "no levels passed -> level-1 enemy")

	# every 7 levels passed, enemies spawn 1-3 levels stronger per tier
	Game.levels_passed = 7
	var e2 := (load("res://scenes/enemy.tscn") as PackedScene).instantiate()
	add_child(e2)
	e2.global_position = Vector2(4000.0, -4000.0)
	await get_tree().process_frame
	_assert(e2.level >= 2 and e2.level <= 4, "one tier -> level 2-4, got %d" % e2.level)
	_assert(e2.max_health == e2.cfg.hp + e2.level - 1, "upgraded hp follows level")
	var lv_labels: Array = e2.bar.get_children().filter(func(n): return n is Label)
	_assert(lv_labels.size() == 1 and lv_labels[0].text == "Lv %d" % e2.level,
		"enemy level shown above the hp bar")
	Game.levels_passed = 0

	print("levelup test: PASS")
	get_tree().quit(0)


func _coin_count() -> int:
	var n := 0
	for c in get_children():
		if c is Coin:
			n += 1
	return n


func _assert(cond: bool, what: String) -> void:
	if not cond:
		printerr("FAIL: " + what)
		get_tree().quit(1)
