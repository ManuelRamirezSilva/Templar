# Tileset Structure: 47-Tile Blob Autotile

Canonical, **environment-agnostic** layout for every main terrain tileset.
Each biome (GrassLand, etc.) reuses this exact grid — only the artwork and the
`.png` source path change. Do **not** re-document this grid per environment;
reference this file instead.

**Type:** Standard 47-tile "blob" autotile.
**Bitmask:** 8-neighbor (4 sides + 4 corners) — Godot terrain set, full 3×3.
**Tile size:** `16x16`.
**Grid:** 12 columns × 4 rows (positions are atlas coords `(x, y)`, `(0,0)` = top-left).

"Missing X" = that diagonal neighbour is empty, so the art shows an inner
(concave) notch at that corner. Decoded from
`assets/environment/47Tiles_Structure_Guide.png` (white lining = exposed side,
white dot = open diagonal); the machine-readable version is `_BLOB47` in
[`tools/tscn_from_json.py`](../../tools/tscn_from_json.py).

| (x, y)   | Name                              || (x, y)   | Name                              |
| :------- | :-------------------------------- || :------- | :-------------------------------- |
| `(0, 0)` | Outer Corner Top-Left             || `(6, 0)` | Top Edge + Missing SE             |
| `(1, 0)` | Outer Edge Top                    || `(7, 0)` | Outer Corner Top-Right, no diag   |
| `(2, 0)` | Outer Corner Top-Right            || `(8, 0)` | Inner Missing NE, SW, SE          |
| `(3, 0)` | Pillar Top                        || `(9, 0)` | Top Edge + Missing SW & SE        |
| `(4, 0)` | Outer Corner Top-Left, no diag    || `(10,0)` | Inner Missing NW, SW, SE          |
| `(5, 0)` | Top Edge + Missing SW             || `(11,0)` | Inner Missing SW & SE             |
| `(0, 1)` | Outer Edge Left                   || `(6, 1)` | Inner Missing NE                  |
| `(1, 1)` | Center Solid                      || `(7, 1)` | Right Edge + Missing NW           |
| `(2, 1)` | Outer Edge Right                  || `(8, 1)` | Left Edge + Missing NE & SE       |
| `(3, 1)` | Pillar Middle                     || `(9, 1)` | Inner Missing All Corners         |
| `(4, 1)` | Left Edge + Missing NE            || `(10,1)` | Right Edge + Missing NW & SW      |
| `(5, 1)` | Inner Missing NW                  || `(11,1)` | Inner Missing NW & NE             |
| `(0, 2)` | Outer Corner Bottom-Left          || `(6, 2)` | Inner Missing SE                  |
| `(1, 2)` | Outer Edge Bottom                 || `(7, 2)` | Right Edge + Missing SW           |
| `(2, 2)` | Outer Corner Bottom-Right         || `(8, 2)` | Inner Missing NW, NE, SE          |
| `(3, 2)` | Pillar Bottom                     || `(9, 2)` | Bottom Edge + Missing NW & NE     |
| `(4, 2)` | Left Edge + Missing SE            || `(10,2)` | Inner Missing NW, NE, SW          |
| `(5, 2)` | Inner Missing SW                  || `(11,2)` | Inner Missing NW & SE             |
| `(0, 3)` | Bar Left End                      || `(6, 3)` | Bottom Edge + Missing NE          |
| `(1, 3)` | Bar Middle                        || `(7, 3)` | Outer Corner Bottom-Right, no diag|
| `(2, 3)` | Bar Right End                     || `(8, 3)` | Inner Missing NE & SE             |
| `(3, 3)` | Isolated                          || `(9, 3)` | Inner Missing NW & SW             |
| `(4, 3)` | Outer Corner Bottom-Left, no diag || `(10,3)` | Inner Missing NE & SW             |
| `(5, 3)` | Bottom Edge + Missing NW          || `(11,3)` | (unused)                          |

## Per-biome instances

Anything a biome adds *beyond* this grid — asset path, non-blob extras (slopes,
bridges, decals), background-wall autotiles — is the only thing worth a
per-environment note. The blob grid above is shared and never repeated.

| Biome     | Main terrain `.png`                                                        |
| :-------- | :------------------------------------------------------------------------- |
| GrassLand | `res://assets/environment/GrassLand/Terrain/Grassland_Terrain_47Tiles.png` |
