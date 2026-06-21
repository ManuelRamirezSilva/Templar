# AI Level Generation Guidelines: Advanced Platformer Topology

**Target AI Agent:** Claude (Level Design & Topology Generation)
**Core Design Philosophy:** Metroidvania / "Hollow Knight" Architecture
**Objective:** Use this document as your primary rulebook when generating level layouts, tilemaps, and room structures.

---

## 1. Macro-Structure: Map Complexity & Flow
When generating the overarching map or individual large zones, adhere to the "Hollow Knight" philosophy of level design. The environment must feel organic, interconnected, and highly vertical.

* **Non-Linearity & Looping Paths:** Avoid straight left-to-right corridors. Create branching paths where one route leads to progression and the other leads to a dead-end with a reward (secret item, lore, or geo/currency). Loop paths back into known areas using one-way unlockable shortcuts (e.g., breakable walls or doors that only open from one side).
* **Verticality:** Emphasize vertical exploration. Include deep drop-downs (shafts) and towering ascents requiring platforming skills. 
* **Room Variety:** Alternate between tight, claustrophobic transit tunnels and massive, cavernous rooms. 
* **Safe Zones vs. Hostile Zones:** Clearly define safe areas (e.g., benches/save points) with calm geometry, contrasted by chaotic, hazard-filled combat arenas.

## 2. Terrain Volume: Solid Filling (Body Centers)
A common mistake in AI level generation is creating terrain out of 1-tile thick lines. Ground, walls, and ceilings must have physical volume and mass to feel grounded.

* **The "Filler" Rule:** The space between the walkable floor of an upper room and the ceiling of the room below it **must be completely filled** with solid "Body Center" or "Core" tiles. 
* **No Hollow Shells:** Never generate a platform or wall that is just an outline. If a wall is 10 tiles thick, the outer ring is the "Edge" tileset, and the inner 8x8 space must be strictly populated by "Filler/Dirt" tiles.
* **Visual Weight:** Thicker terrain makes the world feel ancient and subterranean. Use large blocks of solid space to separate distinct biomes or hidden rooms.

## 3. Platforming Mechanics: Floating Islands
When breaking up large cavernous spaces, use Floating Islands to create traversal challenges.

* **Varying Proportions:** Do not make all islands the same size. Mix small, single-tile pillars (requiring precise jumps) with larger, multi-tiered islands that can host enemies or props.
* **Organic Shapes:** Avoid perfectly rectangular islands. Taper the bottoms using sloped or underside tiles so they look like chunks of earth ripped from the ground, not floating boxes.
* **Jump Spacing:** Calculate the distance between islands based on the player's movement capabilities (e.g., standard jump, dash, double jump). Leave maximum-distance gaps for high-tension platforming sequences.

## 4. The Abyss Mechanic (Lethal Pits)
To enforce tension and risk, incorporate bottomless pits or lethal hazard zones.

* **The Abyss Zone:** The absolute bottom boundary of platforming-heavy rooms should be defined as "The Abyss." 
* **Consequence of Failure:** Falling into the Abyss results in instant death (or a screen transition that respawns the player at the last stable platform with a health penalty).
* **Visual Framing:** Do not just leave the bottom of the map empty. Frame the Abyss with dark, fading background tiles, hazard spikes, or a specific "Void" tile layer to visually communicate danger to the player before they fall.
* **No Safety Nets:** Beneath challenging Floating Island sequences, there should be no solid ground—only the Abyss.

## 5. Set Dressing: Prop Density & Placement
A level is only halfway done once the collision geometry is placed. You must layer props heavily to breathe life into the environment.

* **Foreground & Background Props:** Distinguish between props the player can interact with (destructible pots, tall grass they can slash) and background atmospheric props (ancient pillars, statues, hanging chains).
* **Ceiling & Wall Decor:** Do not just decorate the floors. Ceilings should be populated with hanging moss, stalactites, or glowing flora. Walls should have structural supports, cracks, or embedded fossils.
* **Clustering:** Place props in logical clusters rather than an even, uniform spread. For example, place a dense cluster of glowing mushrooms near a water source, while leaving a dry, high-traffic platform mostly bare.
* **Storytelling via Props:** Use props to tell the history of the room. A combat arena might have broken weapons and damaged background statues, whereas a hidden sanctuary might have pristine flora and untouched artifacts.

---
**Execution Prompt for Claude:** *"When you are ready to generate a room layout, confirm that you have loaded these constraints. Ensure your output defines the 'Filler' spaces, specifies the exact coordinates for 'Floating Islands', marks the 'Abyss' boundary, and includes a layer strictly for 'Props'."*