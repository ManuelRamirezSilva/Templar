# Tileset Structure: 47-Tile Blob Autotile

Canonical, **environment-agnostic** layout for every main terrain tileset.
Each biome (GrassLand, etc.) reuses this exact grid — only the artwork and the
`.png` source path change. Do **not** re-document this grid per environment;
reference this file instead.

**Type:** Standard 47-tile "blob" autotile.
**Bitmask:** 8-neighbor (4 sides + 4 corners) — Godot terrain set, full 3×3.
**Tile size:** `16x16`.
**Grid:** 12 columns × 4 rows (positions are atlas coords `(x, y)`, `(0,0)` = top-left).

| (x, y)   | Name                              || (x, y)   | Name                              |
| :------- | :-------------------------------- || :------- | :-------------------------------- |
| `(0, 0)` | Outer Corner Top-Left             || `(6, 0)` | Inner Missing TL & TR             |
| `(1, 0)` | Outer Edge Top                    || `(7, 0)` | Inner Missing TL & BL             |
| `(2, 0)` | Outer Corner Top-Right            || `(8, 0)` | Inner Missing TR & BR             |
| `(3, 0)` | Pillar Top                        || `(9, 0)` | Inner Missing BL & BR             |
| `(4, 0)` | Inner Corner Missing Top-Left     || `(10,0)` | Inner Missing TL & BR             |
| `(5, 0)` | Inner Corner Missing Top-Right    || `(11,0)` | Inner Missing TR & BL             |
| `(0, 1)` | Outer Edge Left                   || `(6, 1)` | Inner Missing TL, TR, BL          |
| `(1, 1)` | Center Solid                      || `(7, 1)` | Inner Missing TL, TR, BR          |
| `(2, 1)` | Outer Edge Right                  || `(8, 1)` | Inner Missing TL, BL, BR          |
| `(3, 1)` | Pillar Middle                     || `(9, 1)` | Inner Missing TR, BL, BR          |
| `(4, 1)` | Inner Corner Missing Bottom-Left  || `(10,1)` | Inner Missing All Corners         |
| `(5, 1)` | Inner Corner Missing Bottom-Right || `(11,1)` | Left Edge + Missing BR            |
| `(0, 2)` | Outer Corner Bottom-Left          || `(6, 2)` | Bottom Edge + Missing TL          |
| `(1, 2)` | Outer Edge Bottom                 || `(7, 2)` | Bottom Edge + Missing TR          |
| `(2, 2)` | Outer Corner Bottom-Right         || `(8, 2)` | Left Edge + Missing TR            |
| `(3, 2)` | Pillar Bottom                     || `(9, 2)` | Right Edge + Missing TL           |
| `(4, 2)` | Top Edge + Missing BL             || `(10,2)` | Right Edge + Missing BL           |
| `(5, 2)` | Top Edge + Missing BR             || `(11,2)` | Top Edge + Missing BL & BR        |
| `(0, 3)` | Bar Left End                      || `(6, 3)` | Right Edge + Missing TL & BL      |
| `(1, 3)` | Bar Middle                        || `(7, 3)` | Top & Left Edge + Missing BR      |
| `(2, 3)` | Bar Right End                     || `(8, 3)` | Top & Right Edge + Missing BL     |
| `(3, 3)` | Isolated                          || `(9, 3)` | Bottom & Left Edge + Missing TR   |
| `(4, 3)` | Bottom Edge + Missing TL & TR     || `(10,3)` | Bottom & Right Edge + Missing TL  |
| `(5, 3)` | Left Edge + Missing TR & BR       ||          |                                   |

## Per-biome instances

Anything a biome adds *beyond* this grid — asset path, non-blob extras (slopes,
bridges, decals), background-wall autotiles — is the only thing worth a
per-environment note. The blob grid above is shared and never repeated.

| Biome     | Main terrain `.png`                                                        |
| :-------- | :------------------------------------------------------------------------- |
| GrassLand | `res://assets/environment/GrassLand/Terrain/Grassland_Terrain_47Tiles.png` |
