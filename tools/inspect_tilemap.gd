## EditorScript: decodes tile_map_data and cross-references the TileMapLayer API.
##
## Usage:
##   1. Open any level .tscn in the Godot editor (so it is the active scene).
##   2. Open this script in the Script editor.
##   3. File → Run (or Ctrl+Shift+X).
##   4. Read the Output panel.
##
## Confirmed tile_map_data format (12 bytes per cell + 2-byte terminator):
##   bytes  0-1   int16 LE   alternative_tile_id  (0 = no flip/rotate)
##   bytes  2-3   int16 LE   cell_x
##   bytes  4-5   int16 LE   cell_y
##   bytes  6-7   int16 LE   source_id            (0 = main tileset, 1 = ExtraTiles)
##   bytes  8-9   int16 LE   atlas_x
##   bytes 10-11  int16 LE   atlas_y

@tool
extends EditorScript

func _run() -> void:
	var root: Node = get_scene()
	if root == null:
		push_error("No scene open.")
		return

	var layer: TileMapLayer = root.get_node_or_null("Terrain")
	if layer == null:
		push_error("No TileMapLayer named 'Terrain' found under scene root.")
		return

	var raw: PackedByteArray = layer.tile_map_data
	print("=== tile_map_data: %d bytes ===" % raw.size())

	var cells := layer.get_used_cells()
	print("=== API reports %d cells ===" % cells.size())
	print("")
	print("%-14s | %-28s | %-28s" % ["cell(x,y)", "raw fields", "API lookup"])
	print("--------------------------------------------------------------------------------")

	var stride := 12
	var n_records := (raw.size() - 2) / stride
	for i in range(n_records):
		var off := i * stride

		var alt  := _i16(raw, off + 0)
		var cx   := _i16(raw, off + 2)   # cell_x
		var cy   := _i16(raw, off + 4)   # cell_y
		var sid  := _i16(raw, off + 6)   # source_id
		var ax   := _i16(raw, off + 8)   # atlas_x
		var ay   := _i16(raw, off + 10)  # atlas_y

		var cell    := Vector2i(cx, cy)
		var api_src := layer.get_cell_source_id(cell)
		var api_atc := layer.get_cell_atlas_coords(cell)
		var api_alt := layer.get_cell_alternative_tile(cell)

		var raw_hex := ""
		for b in range(stride):
			raw_hex += "%02x " % raw[off + b]

		var match_sym := "✓" if (api_src == sid and api_atc.x == ax and api_atc.y == ay and api_alt == alt) else "✗"
		print("(%4d,%4d)  %s raw: alt=%d src=%d ax=%d ay=%d | api: src=%d ax=%d ay=%d alt=%d | %s" % \
			  [cx, cy, match_sym, alt, sid, ax, ay, api_src, api_atc.x, api_atc.y, api_alt, raw_hex.strip_edges()])

	var trailer_off := n_records * stride
	print("")
	var trailer_str := "Trailer bytes: "
	for b in range(trailer_off, raw.size()):
		trailer_str += "%02x " % raw[b]
	print(trailer_str)


func _i16(buf: PackedByteArray, off: int) -> int:
	var v: int = buf[off] | (buf[off + 1] << 8)
	if v >= 32768:
		v -= 65536
	return v
