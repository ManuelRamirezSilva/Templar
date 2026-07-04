# Environment: GrassLand
**Description:** A classic, vibrant 2D platformer or top-down environment featuring lush grassy surfaces, deep dirt undergrounds, and wooden structures. It is designed to be a welcoming, early-game biome with clear visual distinction between solid ground, slopes, and background walls.
**Global Design Rules:** Always ensure a clear visual hierarchy where foreground walkable tiles stand out against the darker, muted background walls. Ensure walkable paths are continuous, using slopes to connect varying elevations naturally.

---

## Tileset 1: Grassland_Terrain_47Tiles (main terrain)
**Godot Source File:** `res://assets/environment/GrassLand/Terrain/Grassland_Terrain_47Tiles.png`
**Terrain Set ID / Layer:** `0 / Foreground_Terrain`

Standard 47-tile blob set — grid layout, tile names, and bitmask logic are shared across all biomes. See [`../tileset_47_structure.md`](../tileset_47_structure.md). The art is grass-on-top, dirt body; nothing biome-specific deviates from the canonical grid.

---

## Tileset 2: Grassland_Terrain_ExtraTiles
**Godot Source File:** `res://assets/environment/GrassLand/Terrain/Grassland_Terrain_ExtraTiles.png`
**Terrain Set ID / Layer:** `1 / Foreground_Details_and_Structures`
**Tile Size:** `16x16`

Non-blob extras — directional/decorative tiles that are *not* part of the 47-tile structure. Sheet is 13 cols × 6 rows; blank cells are unused.

### Functional Categories
* **Slopes:** Top and start variants in `[dark inside]` and `[dirt inside]` flavors, plus inner-slope starts and full inner slopes.
* **Floating platforms:** Top-collision-only left/mid/right, with slope continuations that connect back to grass.
* **Wood structures:** Bridges (left/mid/right) and T-scaffold/posts that support them.
* **Walls & interiors:** Grass walls, dark/dirt interior fills, and top dirt-wall + grass-hat caps (paired with grass-start tiles below them).

### Tile Definitions Grid

| Tile Atlas Coords (X, Y) | Description |
| :--- | :--- |
| `(0, 0)` | Slope left->right (top) [dark inside] |
| `(1, 0)` | Slope right->left (top) [dark inside] |
| `(2, 0)` | Floating platform left (top collision only) |
| `(3, 0)` | Floating platform mid (top collision only) |
| `(4, 0)` | Floating platform right (top collision only) |
| `(5, 0)` | Floating platform slope right->left 1 (continuation) |
| `(6, 0)` | Floating platform slope right->left 2 (connects to grass) |
| `(7, 0)` | Floating platform slope right->left 2 (connects to grass) |
| `(8, 0)` | Floating platform slope left->right 1 (continuation) |
| `(10, 0)` | Slope left->right (top) [dirt inside] |
| `(11, 0)` | Slope right->left (top) [dirt inside] |
| `(0, 1)` | Slope left->right (top start) [dark inside] |
| `(1, 1)` | Slope right->left (top start) [dark inside] |
| `(2, 1)` | Normal terrain with left inner slope start [dark inside] |
| `(3, 1)` | Normal terrain with right inner slope start [dark inside] |
| `(4, 1)` | Slope left->right (top start) + inner slope start [dark inside] |
| `(6, 1)` | Wall with right->left slope start (walls both sides) |
| `(7, 1)` | Wall with left->right slope start (walls both sides) |
| `(10, 1)` | Slope left->right start [dirt inside] |
| `(11, 1)` | Slope right->left start [dirt inside] |
| `(0, 2)` | Inner left->right slope start [dark inside] |
| `(1, 2)` | Inner right->left slope start [dark inside] |
| `(2, 2)` | Slope right->left (top start) [dark inside][bottom dirt] |
| `(3, 2)` | Slope left->right (top start) [dark inside][bottom dirt] |
| `(4, 2)` | Slope right->left (top start) + inner slope start [dark inside] |
| `(5, 2)` | Grass wall left [dark inside] |
| `(6, 2)` | Grass wall right [dark inside] |
| `(7, 2)` | Messy grass [dark inside] |
| `(8, 2)` | Bottom facing grass [dark inside] |
| `(10, 2)` | Top corner left dirt wall + grass hat [dirt inside] (1/4 empty) |
| `(11, 2)` | Top mid dirt wall + grass hat [dirt inside] (1/4 empty) |
| `(12, 2)` | Top corner right dirt wall + grass hat [dirt inside] (1/4 empty) |
| `(0, 3)` | Inner slope right->left full [dark inside] |
| `(1, 3)` | Inner slope left->right full [dark inside] |
| `(2, 3)` | Solo block platform |
| `(5, 3)` | Dark dirt interior 1 |
| `(6, 3)` | Dark dirt interior 2 |
| `(7, 3)` | Dark dirt interior 3 |
| `(10, 3)` | Grass start of (10,2) [goes below it] |
| `(11, 3)` | Patchy dirt interior |
| `(12, 3)` | Grass start of (12,2) [goes below it] |
| `(0, 4)` | Left wood bridge |
| `(1, 4)` | Mid wood bridge connects to scaffold |
| `(2, 4)` | Mid wood bridge no support |
| `(3, 4)` | Right wood bridge |
| `(4, 4)` | Wood scaffold post |
| `(5, 4)` | Grass wall left [dark inside] 2 |
| `(6, 4)` | Grass wall right [dark inside] 2 |
| `(10, 4)` | Dirt interior 1 |
| `(11, 4)` | Dirt interior 2 |
| `(12, 4)` | Dirt interior 3 |
| `(0, 5)` | Left wood T scaffold |
| `(1, 5)` | Mid wood + scaffold |
| `(2, 5)` | Wood scaffold post landscape |
| `(3, 5)` | Right wood T scaffold |
| `(5, 5)` | Dark interior wall left |
| `(6, 5)` | Dark interior wall right |
| `(10, 5)` | Dirt interior 1 |
| `(11, 5)` | Dirt interior 2 |
| `(12, 5)` | Dirt interior 3 |

### Autotile / Bitmask Logic
* **Slopes:** Directional, placed manually. Pick the `[dark inside]` or `[dirt inside]` variant to match the fill behind the slope; use the `(top)` tiles mid-slope and `(top start)` tiles where the slope meets flat grass.
* **Floating platforms:** Top collision only — left/mid/right caps, with the slope-continuation tiles to taper an edge back down to grass.
* **Wood bridges:** 3-tile linear (Left / Mid / Right); drop scaffold posts beneath the "connects to scaffold" mid tile for support.
* **Interiors & walls:** Manual fill for carved-out terrain — dark/dirt interior variants plus paired top dirt-wall + grass-hat caps (the `(x,3)` grass-start tile sits directly below its `(x,2)` cap).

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
* **Transition Logic:** When placing Slopes from Tileset 2, the bottom and top edges must align perfectly with the top-edge grass tiles from Tileset 1 to ensure smooth player collision and movement.
* **Exclusions:** For enclosed caves, carve out the terrain and fill the empty space behind it with Tileset 3 (`GrassLand_BgAutotile`) rather than leaving the inner-missing void tiles from the main set exposed.

