class_name Frames
# Builds SpriteFrames at runtime from the asset pack's uniform spritesheet
# strips (square frames, count = width / height). Replaces hand-authored .tres.

# canonical animation -> filename suffix variants found in the pack
const VARIANTS := {
	"idle": ["Idle"],
	"walk": ["Walk", "Walk01"],
	"jump": ["Jump"],
	"attack": ["Attack01", "Attack"],
	"attack2": ["Attack02"],
	"attack3": ["Attack03", "Attack3"],
	"block": ["Block"],
	"hurt": ["Hurt"],
	"death": ["Death", "DEATH"],
}
const SPEEDS := {
	"idle": 8.0, "walk": 12.0, "jump": 12.0, "attack": 14.0, "attack2": 16.0,
	"attack3": 16.0, "block": 12.0, "hurt": 10.0, "death": 8.0,
}
const LOOPING := ["idle", "walk"]


# dir e.g. "res://assets/characters/Characters(100x100)/Wizard/Wizard";
# sheets inside are named "<dir basename>-<Variant>.png"
static func build(dir: String) -> SpriteFrames:
	var prefix := dir.get_file()
	var sf := SpriteFrames.new()
	for anim in VARIANTS:
		for variant in VARIANTS[anim]:
			var path := "%s/%s-%s.png" % [dir, prefix, variant]
			if ResourceLoader.exists(path):
				add_strip(sf, anim, path, anim in LOOPING, SPEEDS[anim])
				break
	# characters without a Jump sheet reuse the first walk frame
	if not sf.has_animation("jump") and sf.has_animation("walk"):
		sf.add_animation("jump")
		sf.set_animation_speed("jump", SPEEDS["jump"])
		sf.set_animation_loop("jump", false)
		sf.add_frame("jump", sf.get_frame_texture("walk", 0))
	if sf.has_animation("default"):
		sf.remove_animation("default")
	return sf


static func add_strip(sf: SpriteFrames, anim: String, path: String, loop: bool, fps := 12.0) -> void:
	var tex: Texture2D = load(path)
	if tex == null:
		push_warning("Frames: missing sheet " + path)
		return
	var size := tex.get_height()
	var count := int(tex.get_width() / size)
	if not sf.has_animation(anim):
		sf.add_animation(anim)
	sf.set_animation_speed(anim, fps)
	sf.set_animation_loop(anim, loop)
	for i in count:
		var at := AtlasTexture.new()
		at.atlas = tex
		at.region = Rect2(i * size, 0, size, size)
		sf.add_frame(anim, at)
