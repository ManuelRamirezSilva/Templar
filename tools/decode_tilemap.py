"""
Godot 4 TileMapLayer — tile_map_data encoder / decoder.

CONFIRMED FORMAT (12 bytes per cell + 2-byte terminator):
  bytes  0-1   int16 LE   alternative_tile_id  (0 = no flip/rotate)
  bytes  2-3   int16 LE   cell_x
  bytes  4-5   int16 LE   cell_y
  bytes  6-7   int16 LE   source_id            (0 = main tileset, 1 = ExtraTiles)
  bytes  8-9   int16 LE   atlas_x
  bytes 10-11  int16 LE   atlas_y
  [after last cell]  00 00   terminator

Usage
-----
    # Decode an existing blob (paste from PackedByteArray("...") in a .tscn)
    python3 tools/decode_tilemap.py

    # Encode a list of cells into a base64 string you can paste into a .tscn
    from tools.decode_tilemap import encode_tilemap
    cells = [
        # (cell_x, cell_y, source_id, atlas_x, atlas_y)
        (0, 22, 0, 0, 0),   # Outer Corner Top-Left
        (1, 22, 0, 1, 0),   # Outer Edge Top
    ]
    print(encode_tilemap(cells))
"""

import base64
import struct

# ── example_room.tscn Terrain tile_map_data (paste your own to decode) ───────
_SAMPLE = (
    "AAAAAAkAAAAAAAMAAAABAAkAAAABAAMAAAACAAcAAAAAAAMAAAACAAkAAAABAAMAAAAD"
    "AAcAAAABAAMAAAADAAkAAAABAAMAAAAEAAMAAAAAAAMAAAAEAAcAAAABAAMAAAAEAAkA"
    "AAABAAMAAAAFAAMAAAABAAMAAAAFAAcAAAACAAMAAAAFAAkAAAABAAMAAAAGAAMAAAAB"
    "AAMAAAAGAAkAAAABAAMAAAAHAAMAAAACAAMAAAAHAAUAAAAAAAMAAAAHAAkAAAABAAMA"
    "AAAIAAUAAAABAAMAAAAIAAkAAAABAAMAAAAJAAUAAAABAAMAAAAJAAkAAAABAAMAAAAK"
    "AAUAAAACAAMAAAAKAAkAAAABAAMAAAALAAkAAAABAAMAAAAMAAkAAAABAAMAAAANAAkA"
    "AAABAAMAAAAOAAkAAAABAAMAAAAPAAkAAAACAAMAAAA="
)
# ─────────────────────────────────────────────────────────────────────────────

STRUCT = struct.Struct("<6h")   # 6 x int16 LE = 12 bytes


def decode_tilemap(b64: str) -> list[tuple]:
    """Decode a PackedByteArray base64 string → list of (alt, x, y, src, ax, ay)."""
    raw = base64.b64decode(b64)
    n = len(raw)
    assert (n - 2) % 12 == 0, f"Unexpected size {n}: expected (N*12 + 2) bytes"
    cells = []
    for i in range((n - 2) // 12):
        cells.append(STRUCT.unpack_from(raw, i * 12))
    return cells


def encode_tilemap(cells: list[tuple]) -> str:
    """
    Encode cells → PackedByteArray base64 string ready to paste into a .tscn.

    Each cell is (cell_x, cell_y, source_id, atlas_x, atlas_y).
    alternative_tile_id is always 0 (no flip/rotate).
    Cells are sorted by (y, x) — the order Godot uses internally.
    """
    cells_sorted = sorted(cells, key=lambda c: (c[1], c[0]))
    buf = bytearray()
    for (x, y, src, ax, ay) in cells_sorted:
        buf += STRUCT.pack(0, x, y, src, ax, ay)
    buf += b"\x00\x00"   # terminator
    return base64.b64encode(bytes(buf)).decode()


# ── CLI: decode the sample and print a human-readable table ──────────────────
if __name__ == "__main__":
    cells = decode_tilemap(_SAMPLE)
    print(f"Total cells: {len(cells)}\n")
    print(f"{'alt':>4} {'x':>5} {'y':>5} {'src':>4} {'ax':>4} {'ay':>4}")
    print("-" * 35)
    for alt, x, y, src, ax, ay in cells:
        print(f"{alt:4d} {x:5d} {y:5d} {src:4d} {ax:4d} {ay:4d}")

    print("\n── Encoding round-trip check ──")
    simple = [(0, 9, 0, 0, 0), (1, 9, 0, 1, 0), (2, 9, 0, 2, 0)]
    b64 = encode_tilemap(simple)
    decoded = [(x, y, src, ax, ay) for (_, x, y, src, ax, ay) in decode_tilemap(b64)]
    assert decoded == simple, f"Round-trip failed: {decoded}"
    print("OK — encode → decode matches input.")
    print(f"  Base64 output (3 cells): {b64}")
