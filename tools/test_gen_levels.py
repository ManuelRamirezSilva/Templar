import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen_levels import max_jump_distance_tiles, is_gap_jumpable, MAX_GAP_TILES


def test_jump_distance_matches_physics():
    # SPEED 330, |JUMP_VELOCITY| 560, GRAVITY 1400 -> airtime 0.8s -> 264px -> 5.5 tiles
    d = max_jump_distance_tiles()
    assert 5.0 < d < 6.0, d


def test_gap_jumpable_boundary():
    assert is_gap_jumpable(MAX_GAP_TILES)
    assert not is_gap_jumpable(MAX_GAP_TILES + 10)


if __name__ == "__main__":
    for _name, _fn in sorted(globals().items()):
        if _name.startswith("test_") and callable(_fn):
            _fn(); print("ok", _name)
    print("ALL PASS")
