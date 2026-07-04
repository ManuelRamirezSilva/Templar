extends SceneTree
# Headless check: every roster entry builds valid SpriteFrames and required
# animations exist with >0 frames; projectile sheets load.
# Run: flatpak run org.godotengine.Godot --path "$(pwd)" --headless --script res://tools/test_roster.gd

const RosterC = preload("res://scripts/roster.gd")
const FramesC = preload("res://scripts/frames.gd")


func _init() -> void:
	var fails := 0
	for id in RosterC.PLAYERS:
		var cfg: Dictionary = RosterC.PLAYERS[id]
		var need := ["idle", "walk", "jump", "attack", "hurt", "death"]
		if cfg.block:
			need.append("block")
		if cfg.combo >= 2:
			need.append("attack2")
		if cfg.combo >= 3:
			need.append("attack3")
		fails += _check("player " + id, cfg.dir, need)
		if cfg.ranged and not ResourceLoader.exists(cfg.projectile.sheet):
			printerr("FAIL player %s: projectile sheet missing: %s" % [id, cfg.projectile.sheet])
			fails += 1
	for id in RosterC.ENEMIES:
		var cfg: Dictionary = RosterC.ENEMIES[id]
		fails += _check("enemy " + id, cfg.dir, ["idle", "walk", "attack", "hurt", "death"])
		if cfg.get("behavior") == "ranged" and not ResourceLoader.exists(cfg.projectile.sheet):
			printerr("FAIL enemy %s: projectile sheet missing: %s" % [id, cfg.projectile.sheet])
			fails += 1
	print("roster test: " + ("PASS" if fails == 0 else "%d FAILURES" % fails))
	quit(1 if fails > 0 else 0)


func _check(label: String, dir: String, need: Array) -> int:
	var sf := FramesC.build(dir)
	var bad := 0
	for anim in need:
		if not sf.has_animation(anim) or sf.get_frame_count(anim) == 0:
			printerr("FAIL %s: missing animation '%s'" % [label, anim])
			bad += 1
	return bad
