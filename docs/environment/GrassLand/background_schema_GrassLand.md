# Background Assets: GrassLand
**Description:** A vibrant, multi-layered parallax background featuring a bright sky, rolling hills, and distinct forest silhouettes. It is designed to establish depth in a classic 2D platformer, with interchangeable assets to support both daytime and nighttime aesthetics.
**Global Background Rules:** All backgrounds are strictly 2D Parallax layers. They must loop infinitely on the X-axis and remain anchored on the Y-axis. To ensure a seamless loop, the parallax mirror vector must perfectly match the pixel width of the respective asset.

---

## Layer Hierarchy (Back to Front)
*The following layers are listed in order of depth. Layer 0 is the absolute furthest back (e.g., the sky), and subsequent layers come closer to the playable camera.*

### Layer 0: Distant Sky
**Godot Source File:** `res://assets/environment/GrassLand/Background/GrassLand_Background_1.png`
**Z-Index / Canvas Layer:** `-100`
**Parallax Motion Scale (X, Y):** `(0.0, 0.0)` *(Moves completely with the camera to appear infinitely far away)*
**Texture Mirroring / Repeat:** `Repeat X`

#### Visual Description
A flat, bright blue sky gradient populated with distant, static, fluffy white clouds painted directly into the backdrop.

#### Composition & Placement Rules
* **Offset / Anchoring:** Anchor to the top-left of the viewport. Y-offset should be set to 0.
* **Logic Rules:** This layer must remain completely static in relation to the camera. Do not apply any automatic scrolling or X/Y parallax motion.

---

### Layer 1: Distant Forest (Day / Night Variants)
**Godot Source Files:** `res://assets/environment/GrassLand/Background/GrassLand_Background_2_2.png` *(Day Forest — vibrant green)* | `res://assets/environment/GrassLand/Background/GrassLand_Background_2_1.png` *(Night Forest — dark purple/indigo)*

> **Note:** `_2_1` is the **night** variant and `_2_2` is the **day** variant — verified from the art. (Earlier docs had these reversed.)
**Z-Index / Canvas Layer:** `-90`
**Parallax Motion Scale (X, Y):** `(0.1, 0.0)`
**Texture Mirroring / Repeat:** `Repeat X`

#### Visual Description
A dense, repeating silhouette of a leafy treeline resting on a solid brown/blue dirt block. The Day variant features vibrant green leaves, while the Night variant is tinted with dark purple and muted indigo tones.

#### Composition & Placement Rules
* **Offset / Anchoring:** Align the bottom edge of this sprite below the horizon line so the bottom fill extends infinitely downwards behind the foreground.
* **Logic Rules:** Moves very slowly to simulate deep distance. Swap the active texture between the Day and Night variant via script based on the current level's time-of-day configuration.

---

### Layer 2: Midground Grass (Daygrass / Nightgrass Fill)
**Godot Source Files:** `res://assets/environment/GrassLand/Background/GrassLand_Background_3.png` *(Detailed Daygrass)* | `res://assets/environment/GrassLand/Background/GrassLand_Background_4.png` *(Base Grass Fill)*
**Z-Index / Canvas Layer:** `-80`
**Parallax Motion Scale (X, Y):** `(0.3, 0.0)`
**Texture Mirroring / Repeat:** `Repeat X`

#### Visual Description
Rolling grassy plains. The primary Daygrass file (`Background_4`) features a textured green top edge dotted with tiny yellow flowers. The solid green base (`Background_3`) acts as a filler to drop below the textured edge. 

#### Composition & Placement Rules
* **Offset / Anchoring:** Y-offset should place this layer visually in front of the forest base but well behind the playable terrain.
* **Logic Rules:** Scrolls significantly faster than the forest but slower than the foreground. For nighttime scenes, apply a darker modulate/canvas tint to these layers to match the Night Forest palette.

---

### Layer 3: Foreground Grabble Grass
**Godot Source File:** `res://assets/environment/GrassLand/Background/GrassLand_Background_5.png`
**Z-Index / Canvas Layer:** `-70`
**Parallax Motion Scale (X, Y):** `(0.6, 0.1)`
**Texture Mirroring / Repeat:** `Repeat X`

#### Visual Description
A detailed slice of terrain showing thick green grass layered over a chunky, rocky cross-section of brown dirt and gravel (grabble), transitioning into deep navy at the bottom.

#### Composition & Placement Rules
* **Offset / Anchoring:** Place this layer low on the Y-axis so it sits directly behind the playable Tilemap terrain (Layer 0 of the actual level).
* **Logic Rules:** This is the fastest moving background layer, providing an immediate sense of depth relative to the player's movement. It should have slight Y-axis parallax (`0.1`) to adjust slightly when the player jumps.

---

## Dynamic Background Elements (Optional)
*Use this section for standalone background props that are not repeating layers, but spawn dynamically (e.g., moving clouds, flying birds, or shooting stars).*

| Asset Name | Godot Source File | Visual Description | Spawning & Movement Logic |
| :--- | :--- | :--- | :--- |
| `Cloud 1` | `res://assets/environment/GrassLand/Background/GrassLand_Cloud_1.png` | A wide, flat-bottomed fluffy white cloud. | Spawn randomly off-screen left/right between Y: 20 and Y: 100. Move horizontally at 15px/sec. Destroy when fully off-screen. |
| `Cloud 2` | `res://assets/environment/GrassLand/Background/GrassLand_Cloud_2.png` | A medium-sized, symmetrical puffy cloud. | Spawn off-screen left/right. Move horizontally at 25px/sec. Apply a slight Z-index variation to layer it in front of or behind other clouds. |
| `Cloud 3` | `res://assets/environment/GrassLand/Background/GrassLand_Cloud_3.png` | A smaller, dense, lumpy cloud. | Spawn randomly off-screen left/right at higher elevations (Y: 10 to Y: 50). Move horizontally at 10px/sec. Destroy when fully off-screen. |