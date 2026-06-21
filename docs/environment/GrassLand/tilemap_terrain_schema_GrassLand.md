# Environment: GrassLand
**Description:** A classic, vibrant 2D platformer or top-down environment featuring lush grassy surfaces, deep dirt undergrounds, and wooden structures. It is designed to be a welcoming, early-game biome with clear visual distinction between solid ground, slopes, and background walls.
**Global Design Rules:** Always ensure a clear visual hierarchy where foreground walkable tiles stand out against the darker, muted background walls. Ensure walkable paths are continuous, using slopes to connect varying elevations naturally.

---

## Tileset 1: Grassland_Terrain_47Tiles
**Godot Source File:** `res://assets/environment/GrassLand/Terrain/Grassland_Terrain_47Tiles.png`
**Terrain Set ID / Layer:** `0 / Foreground_Terrain`
**Tile Size:** `16x16` *(Assumed standard)*

### Functional Categories
* **Walkable Surfaces:** Top row grass tiles, isolated grass platforms.
* **Walls/Barriers:** Left/Right vertical dirt edges, bottom dirt ceilings.
* **Background/Empty Space:** The deep navy blue/purple void tiles within enclosed terrain.
* **Hazards/Special:** N/A in this specific base set.

### Tile Definitions Grid
*(Note: X, Y coordinates are representative of a standard grid layout where 0,0 is the top-left tile)*

| Tile Atlas Coords (X, Y) | Semantic Name | Visual Description | Usage Context & Rules |
| :--- | :--- | :--- | :--- |
| `(1, 0)` | `Grass_Top_Center` | Flat grassy surface over dirt. | Place horizontally to create standard walking paths. |
| `(0, 0)` | `Grass_Corner_Left` | Grassy surface with a rounded left dirt edge. | Use at the left-facing edge of a raised platform. |
| `(2, 0)` | `Grass_Corner_Right` | Grassy surface with a rounded right dirt edge. | Use at the right-facing edge of a raised platform. |
| `(1, 1)` | `Dirt_Body_Center` | Solid brown/purple dirt. | Use to fill the inner mass of the terrain below the grass line. |
| `(0, 4)` | `Bottom_Corner_Left` | Dirty surface with a rounded left dirt edge. | Use at the left-facing bottom edge of a raised platform. |
| `(2, 4)` | `Bottom_Corner_Right` | Dirty surface with a rounded right dirt edge. | Use at the right-facing bottom edge of a raised platform. |
| `(1, 3)` | `Dirt_Ceiling` | Bottom edge of a dirt block facing downward. | Use for overhangs and ceilings above the player's head. |
| `(5, 1)` | `Inner_Corner_Void` | Deep navy background with internal dirt corners. | Use where terrain carves inward to reveal the deep background void. |

### Autotile / Bitmask Logic
* **Rule 1:** This is a standard 47-tile "blob" autotile set. The bitmask should be configured to check all 8 neighboring directions (corners and sides) to automatically place the correct grassy tops, dirt walls, and inner corners based on how the designer paints the terrain mass.

---

## Tileset 2: Grassland_Terrain_ExtraTiles
**Godot Source File:** `res://tassets/environment/GrassLand/Terrain/Grassland_Terrain_ExtraTiles.png`
**Terrain Set ID / Layer:** `1 / Foreground_Details_and_Structures`
**Tile Size:** `16x16`

### Functional Categories
* **Primary Elements:** Steep slopes, gentle slopes, thin platforms.
* **Structural Supports:** Wooden bridges, wooden fences, background pillars.

### Tile Definitions Grid

| Tile Atlas Coords (X, Y) | Semantic Name | Visual Description | Usage Context & Rules |
| :--- | :--- | :--- | :--- |
| `(0, 0)` | `Steep_Slope_Left` | 45-degree grassy incline facing left. | Place to create steep hills. Must connect smoothly to flat grass tiles at the top and bottom. |
| `(3, 0)` | `Gentle_Slope_Left` | 22.5-degree (half-height) grassy incline. | Use in pairs to create long, gradual ascents. |
| `(2, 3)` | `Floating_Platform` | Thin dirt tile with grass on top and dirt underneath. | Place in mid-air for jumping puzzles where full terrain blocks are too bulky. |
| `(0, 6)` | `Wooden_Bridge_Center` | Horizontal wooden planks bound by rope. | Place horizontally over gaps or voids to create non-terrain walkways. |
| `(3, 6)` | `Wooden_Pillar` | Vertical wooden support beam. | Place beneath bridges or floating platforms to ground them visually to the terrain below. |
| `(7, 4)` | `Dirt_Patch_Decals` | Small clumps of dirt/rocks on a transparent background. | Layer on top of flat grass or inner dirt tiles to add visual texture and break up repetition. |

### Autotile / Bitmask Logic
* **Rule 1:** Slopes generally require directional placement or a dedicated slope terrain set.
* **Rule 2:** The wooden bridge tiles act as a simple 3-tile linear autotile (Left End, Middle, Right End) connecting horizontally.

---

## Tileset 3: GrassLand_BgAutotile
**Godot Source File:** `res://assets/environment/GrassLand/Terrain/GrassLand_BgAutotile.png`
**Terrain Set ID / Layer:** `-1 / Background_Walls`
**Tile Size:** `16x16`

### Functional Categories
* **Background Walls:** Solid dark purple dirt background.
* **Borders/Transitions:** Orange rocky edges that frame the background.

### Tile Definitions Grid

| Tile Atlas Coords (X, Y) | Semantic Name | Visual Description | Usage Context & Rules |
| :--- | :--- | :--- | :--- |
| `(2, 4)` | `BG_Wall_Center` | Solid, dark magenta/purple background dirt. | Fill large background areas to give depth to caves or enclosed spaces. |
| `(1, 3)` | `BG_Border_TopLeft` | Dark purple background with a rocky orange top-left frame. | Place at the top-left extremity of a background wall mass. |
| `(2, 3)` | `BG_Border_Top` | Dark purple background with a rocky orange top frame. | Place along the top edge of a background wall to transition to open sky or void. |
| `(3, 1)` | `BG_Standalone` | A single dark tile entirely surrounded by orange rocks. | Use for small 1x1 background windows or scattered rocky details in the background layer. |

### Autotile / Placement Logic
* **Rule 1:** This functions as a 3x3 minimal autotile (or a 9-slice pattern). It will automatically generate rocky borders along the outer edges of painted regions, filling the inside with the solid purple background.

---

## Inter-Tileset Rules & Interactions
* **Z-Indexing / Layering:** Tileset 3 (`GrassLand_BgAutotile`) must always be rendered on a negative Z-index or background layer, strictly behind Tileset 1 and Tileset 2. Tileset 2 (`ExtraTiles`) shares the same collision layer as Tileset 1 but may be drawn on a higher Z-index if decals or bridges overlap main terrain corners.
* **Transition Logic:** When placing Slopes from Tileset 2, the bottom and top edges must align perfectly with the `Grass_Top_Center` tiles from Tileset 1 to ensure smooth player collision and movement.
* **Exclusions:** Do not use the `Inner_Corner_Void` (deep navy) tiles from Tileset 1 if the space is meant to be an enclosed cave; instead, carve out the terrain and fill the empty space behind it with Tileset 3 (`GrassLand_BgAutotile`).