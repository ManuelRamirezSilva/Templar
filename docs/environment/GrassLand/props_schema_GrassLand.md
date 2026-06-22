# Props Schema: GrassLand

**Description:** Foreground and ambient decoration for the GrassLand biome — trees,
flora, stones, trunks, doorways, and **animated** props (water surface, bubbles,
butterfly). Props carry no collision; they only dress the scene. Layer them in
logical clusters (a dense patch near a feature, bare ground on high-traffic
platforms) rather than spreading them evenly — see `../level_design_patterns.md`.

All sizes below are the **source pixel size**. Everything renders at `scale = 3`
(so a 16×16 prop is 48×48 on screen — one terrain tile) with `texture_filter = 1`
(nearest) and usually `z_index = -1` so props sit just behind the player.

---

## Placement convention (how the level converter emits props)

Props live under a `Props` node. A prop placed at tile `(col, row)` is centred in
that cell: `position = (col*48 + 24, row*48 + 24)`.

**Exception — tall props that should stand on the ground** (doors, big trees): a
centred tall sprite sinks half-buried into the floor. Rest its *feet* on the
surface instead: `y = (row+1)*48 − (height*3)/2`. The converter does this for
door sprites automatically.

---

## Static Props (`Props/`)

| Prop | File | Size | Use |
| :--- | :--- | :--- | :--- |
| Tree | `GrassLand_Tree.png` | 64×80 | Large canopy tree — the signature silhouette. Stands on ground; rest feet on surface. |
| Chopped Tree | `GrassLand_ChoppedTree.png` | 32×16 | A felled/stumped tree — combat-arena storytelling. |
| Lone Trunk | `GrassLand_LoneTrunk.png` | 16×16 | A single stump. |
| Trunk Left / Center1 / Center2 / Right | `GrassLand_Trunk_Left.png`, `_Center1`, `_Center2`, `_Right` | 16×16 each | **Modular log** — chain Left + Center(s) + Right horizontally to build a fallen-log bridge or platform dressing. |
| Bush | `GrassLand_Bush.png` | 16×16 | Leafy shrub; good destructible-looking clutter. |
| Tall Grass 1 / 2 | `GrassLand_TallGrass_1.png`, `_2` | 16×16 | Grass tufts the knight can stand in / slash. |
| Grass Up | `GrassLand_GrassUp.png` | 16×16 | Upward grass blades — edge/ledge trim. |
| Flower 1 / 2 / 3 | `GrassLand_Flower_1.png`, `_2`, `_3` | 16×16 | Small flowers — sanctuary and reward-area accents. |
| Stone 1 / 2 | `GrassLand_Stone_1.png`, `_2` | 16×16 | Small rocks. |
| Stone 3 | `GrassLand_Stone_3.png` | 32×16 | Wider rock. |
| Entry 1 / 2 / 3 | `GrassLand_Entry_1.png`, `_2`, `_3` | 16×32 | **Doorways.** Entry_1 = save point, Entry_2 = exit/portal, Entry_3 = shrine/reward arch. Tall — rest feet on the floor. Wired as portal doors via `door.tscn`. |
| Details | `GrassLand_Details.png` | 176×80 | A **multi-prop sheet** (mixed small details). Not a single sprite — slice with `region_rect` to pull individual bits. |

---

## Animated Props (`Props/Animated/`)

Horizontal strips of 16×16 frames. Drive them with an `AnimatedSprite2D` +
`SpriteFrames` (slice each strip into N frames of 16×16, like
`scenes/knight_frames.tres`), looping unless noted.

| Prop | File | Size | Frames | Use |
| :--- | :--- | :--- | :--- | :--- |
| **Water Surface** | `GrassLand_WaterSurfaceAnim.png` | 80×16 | 5 × 16² | Animated waterline. Tile horizontally along the **top of a water body** (the level's bottom limit). Loop. |
| **Water Bubbles** | `GrassLand_WaterBubbles.png` | 80×16 | 5 × 16² | Rising bubbles — ambient water life, or a splash where something enters the water. Loop. |
| **Water Bubbles (Gone)** | `GrassLand_WaterBubblesGone.png` | 96×16 | 6 × 16² | The bubble burst/dissipate variant — play **once** after Water Bubbles for a pop. |
| Butterfly | `GrassLand_Butterfly.png` | 64×16 | 4 × 16² | Ambient flying critter — drift it slowly across calm/safe zones. Loop. |

### Water at the bottom limit

The level's lethal bottom boundary reads as **water**, not a void. It's a deep
`ColorRect` body with an animated waterline on top: `scenes/water.tscn`
(`scripts/water.gd`) tiles `Water Surface` across the level width with sparse
`Water Bubbles`. The converter instances it automatically at the waterline.
Falling in is still lethal (see `FALL_LIMIT` in `scripts/player.gd`).

---

## Spec keys the level generator already accepts

In a level JSON spec, `props: [{type, col, row}]` accepts these `type` aliases:
`tree, chopped, trunk, bush, flower1, flower2, flower3, stone1, stone3, tall1,
tall2, grassup`. Doors use the dedicated `save_door` / `exit` / `reward` keys (not
the props list). The water surface + bubbles are wired in via `water.tscn`;
the butterfly is documented but not yet placed — add an `AnimatedSprite2D`
emitter for it when you want ambient critters.
