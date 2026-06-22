extends Node2D
## Animated waterline: tiles GrassLand_WaterSurfaceAnim across width_px, with
## sparse rising bubbles. Built in code so it needs no .tres companion files.

@export var width_px: float = 1000.0

const SURFACE := preload("res://assets/environment/GrassLand/Props/Animated/GrassLand_WaterSurfaceAnim.png")
const BUBBLES := preload("res://assets/environment/GrassLand/Props/Animated/GrassLand_WaterBubbles.png")
const TILE := 48  # 16px frame * 3 scale


func _ready() -> void:
	var surface := _frames(SURFACE, 5, "surface", 8.0)
	var bubbles := _frames(BUBBLES, 5, "bubbles", 6.0)
	var count := int(ceil(width_px / TILE))
	for i in range(count):
		# i % 5 phase-offsets each tile so the surface doesn't bob in lockstep
		_add(surface, "surface", Vector2(i * TILE, 0), i % 5)
		if i % 7 == 3:
			_add(bubbles, "bubbles", Vector2(i * TILE, TILE * 0.4), i % 5)


func _frames(sheet: Texture2D, n: int, anim: String, fps: float) -> SpriteFrames:
	var sf := SpriteFrames.new()
	sf.add_animation(anim)
	sf.set_animation_loop(anim, true)
	sf.set_animation_speed(anim, fps)
	for i in range(n):
		var at := AtlasTexture.new()
		at.atlas = sheet
		at.region = Rect2(i * 16, 0, 16, 16)
		sf.add_frame(anim, at)
	return sf


func _add(frames: SpriteFrames, anim: String, pos: Vector2, start_frame: int) -> void:
	var s := AnimatedSprite2D.new()
	s.sprite_frames = frames
	s.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	s.centered = false
	s.scale = Vector2(3, 3)
	s.position = pos
	s.play(anim)
	s.frame = start_frame
	add_child(s)
