class_name Coin
extends Area2D
# Touch pickup: bumps Game.coins via the player, then disappears.
# Spins and shimmers using the frame rows next to coin.png in the item sheet.

const SHEET := preload("res://assets/items/coins-chests-etc-2-0.png")
const FRAME_XS := [64, 80, 96, 112, 128, 144, 176, 192, 208, 224, 240, 256, 272]
const FRAME_Y := 16


func _ready() -> void:
	var frames := SpriteFrames.new()
	frames.add_animation("spin")
	frames.set_animation_speed("spin", 10.0)
	for x in FRAME_XS:
		var at := AtlasTexture.new()
		at.atlas = SHEET
		at.region = Rect2(x, FRAME_Y, 16, 16)
		frames.add_frame("spin", at)
	$Sprite.sprite_frames = frames
	$Sprite.play("spin")
	body_entered.connect(_on_body_entered)


func _on_body_entered(body: Node) -> void:
	if body.has_method("collect_coin"):
		body.collect_coin()
		queue_free()
