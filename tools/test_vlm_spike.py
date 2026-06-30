import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vlm_spike import terrain_cells, terrain_scores


def test_terrain_cells_floor_bar():
    cells = terrain_cells([{"type": "floor_bar", "row": 6, "col_start": 0, "col_end": 2}])
    assert cells == {(0, 6), (1, 6), (2, 6)}


def test_iou_identical():
    sh = [{"type": "floor_bar", "row": 6, "col_start": 0, "col_end": 4}]
    s = terrain_scores(sh, sh)
    assert s["iou"] == 1.0 and s["recall"] == 1.0


def test_iou_partial():
    a = [{"type": "floor_bar", "row": 6, "col_start": 0, "col_end": 3}]   # 4 cells
    b = [{"type": "floor_bar", "row": 6, "col_start": 2, "col_end": 5}]   # overlap {2,3}
    s = terrain_scores(a, b)
    assert abs(s["iou"] - 2 / 6) < 1e-9


def test_recall_row_tol():
    a = [{"type": "floor_bar", "row": 5, "col_start": 0, "col_end": 2}]   # one row up
    b = [{"type": "floor_bar", "row": 6, "col_start": 0, "col_end": 2}]
    s = terrain_scores(a, b)
    assert s["iou"] == 0.0
    assert s["recall_row_tol"] == 1.0


from vlm_spike import match_points, score_level, _selfcheck


def test_match_points_within_tol():
    pred = [{"col": 2, "row": 5}, {"col": 9, "row": 1}]
    truth = [{"col": 3, "row": 5}]
    tp, mean_d, matched = match_points(pred, truth, tol=2)
    assert tp == 1 and matched == [(0, 0)]


def test_match_points_out_of_tol():
    tp, _, _ = match_points([{"col": 9, "row": 9}], [{"col": 0, "row": 0}], tol=2)
    assert tp == 0


def test_score_level_selfcheck():
    _selfcheck()   # asserts perfect-vs-degraded internally; raises on regression


def test_terrain_cells_surface_shapes():
    # ground / platform are SURFACE shapes: only the top edge (row) is scored,
    # never the filled volume below — that is the converter's job, not the VLM's.
    from vlm_spike import terrain_cells
    cells = terrain_cells([
        {"type": "ground", "row": 5, "col_start": 0, "col_end": 2},
        {"type": "platform", "row": 3, "col_start": 4, "col_end": 5},
    ])
    assert cells == {(0, 5), (1, 5), (2, 5), (4, 3), (5, 3)}


def test_terrain_cells_legacy_solid_block_top_row():
    # legacy solid_block is scored by its top row only (backward compat)
    from vlm_spike import terrain_cells
    cells = terrain_cells([{"type": "solid_block", "row_start": 4, "row_end": 5,
                            "col_start": 0, "col_end": 1}])
    assert cells == {(0, 4), (1, 4)}
