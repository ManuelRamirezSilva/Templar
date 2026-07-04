class_name Roster
# The single source of truth for every playable character and enemy type.
# ponytail: stat numbers are first-pass guesses — tune in-engine, not here.

const CHARS := "res://assets/characters/Characters(100x100)"

const ARROW := {
	"sheet": "res://assets/characters/Arrow(Projectile)/Arrow01(32x32).png",
	"speed": 900.0, "scale": 2.0,
}
const WIZARD_BOLT := {
	"sheet": "res://assets/characters/Magic(Projectile)/Wizard-Attack01_Effect.png",
	"speed": 700.0, "scale": 2.0,
}
const PRIEST_BOLT := {
	"sheet": "res://assets/characters/Magic(Projectile)/Priest-Attack_effect.png",
	"speed": 700.0, "scale": 2.0,
}

# player fields: dir, speed, hp, combo (1-3), block, ranged
# optional: tip (melee hitbox reach in world px — measured as the farthest
# weapon pixel across the character's attack animation frames, sprite scale 3),
# damage (base, default 1), projectile
const PLAYERS := {
	"knight": {"dir": CHARS + "/Knight/Knight", "speed": 330.0, "hp": 3,
		"combo": 3, "block": true, "ranged": false, "tip": 123.0},
	"templar": {"dir": CHARS + "/Knight Templar/Knight Templar", "speed": 320.0,
		"hp": 4, "combo": 3, "block": true, "ranged": false, "tip": 84.0},
	"swordsman": {"dir": CHARS + "/Swordsman/Swordsman", "speed": 380.0, "hp": 2,
		"combo": 3, "block": false, "ranged": false, "tip": 132.0},
	"soldier": {"dir": CHARS + "/Soldier/Soldier", "speed": 340.0, "hp": 3,
		"combo": 3, "block": false, "ranged": false, "tip": 78.0},
	"lancer": {"dir": CHARS + "/Lancer/Lancer", "speed": 330.0, "hp": 3,
		"combo": 3, "block": false, "ranged": false, "tip": 117.0},
	"axeman": {"dir": CHARS + "/Armored Axeman/Armored Axeman", "speed": 260.0,
		"hp": 4, "combo": 3, "block": false, "ranged": false, "damage": 2,
		"tip": 135.0},
	"archer": {"dir": CHARS + "/Archer/Archer", "speed": 360.0, "hp": 2,
		"combo": 1, "block": false, "ranged": true, "projectile": ARROW},
	"wizard": {"dir": CHARS + "/Wizard/Wizard", "speed": 300.0, "hp": 2,
		"combo": 1, "block": false, "ranged": true, "projectile": WIZARD_BOLT},
	"priest": {"dir": CHARS + "/Priest/Priest", "speed": 300.0, "hp": 3,
		"combo": 1, "block": false, "ranged": true, "projectile": PRIEST_BOLT},
}

# enemy fields: dir, behavior (wander|chase|ranged), speed, hp, damage
# chase/ranged also use: aggro, atk_range, cooldown; ranged uses projectile
const ENEMIES := {
	"slime": {"dir": CHARS + "/Slime/Slime", "behavior": "wander",
		"speed": 70.0, "hp": 2, "damage": 1},
	"orc": {"dir": CHARS + "/Orc/Orc", "behavior": "chase", "speed": 110.0,
		"hp": 3, "damage": 1, "aggro": 350.0, "atk_range": 70.0, "cooldown": 1.2},
	"elite_orc": {"dir": CHARS + "/Elite Orc/Elite Orc", "behavior": "chase",
		"speed": 120.0, "hp": 5, "damage": 2, "aggro": 400.0, "atk_range": 80.0,
		"cooldown": 1.4},
	"orc_rider": {"dir": CHARS + "/Orc rider/Orc rider", "behavior": "chase",
		"speed": 170.0, "hp": 4, "damage": 1, "aggro": 450.0, "atk_range": 80.0,
		"cooldown": 1.0},
	"skeleton": {"dir": CHARS + "/Skeleton/Skeleton", "behavior": "chase",
		"speed": 100.0, "hp": 2, "damage": 1, "aggro": 350.0, "atk_range": 70.0,
		"cooldown": 1.0},
	"greatsword_skeleton": {"dir": CHARS + "/Greatsword Skeleton/Greatsword Skeleton",
		"behavior": "chase", "speed": 90.0, "hp": 4, "damage": 2, "aggro": 350.0,
		"atk_range": 90.0, "cooldown": 1.6},
	"armored_orc": {"dir": CHARS + "/Armored Orc/Armored Orc", "behavior": "chase",
		"speed": 60.0, "hp": 6, "damage": 2, "aggro": 300.0, "atk_range": 70.0,
		"cooldown": 1.8},
	"armored_skeleton": {"dir": CHARS + "/Armored Skeleton/Armored Skeleton",
		"behavior": "chase", "speed": 60.0, "hp": 6, "damage": 2, "aggro": 300.0,
		"atk_range": 70.0, "cooldown": 1.8},
	"werewolf": {"dir": CHARS + "/Werewolf/Werewolf", "behavior": "chase",
		"speed": 200.0, "hp": 2, "damage": 1, "aggro": 500.0, "atk_range": 60.0,
		"cooldown": 0.8},
	"werebear": {"dir": CHARS + "/Werebear/Werebear", "behavior": "chase",
		"speed": 160.0, "hp": 5, "damage": 2, "aggro": 450.0, "atk_range": 90.0,
		"cooldown": 1.5},
	"skeleton_archer": {"dir": CHARS + "/Skeleton Archer/Skeleton Archer",
		"behavior": "ranged", "speed": 60.0, "hp": 2, "damage": 1, "aggro": 600.0,
		"atk_range": 0.0, "cooldown": 2.0, "projectile": ARROW},
}
