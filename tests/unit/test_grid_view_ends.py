"""A view that drags a grid's ends (ExtentElem -> DatumPlaneRec) draws the grid between them."""
from rvt_prt.elements.grids import _view_end

# a grid along -x through the origin: plane u runs -x, so the model ends are u = -100 and u = 20,
# stored as distances 100 (bubble) and -20 (other end)
PLANE = {"m_origin": [0.0, 0.0, 0.0], "m_xVec": [-1.0, 0.0, 0.0], "m_yVec": [0.0, 0.0, 1.0],
         "m_Envelope": {"m_corners": [[-100.0, -10.0], [20.0, 30.0]]}}


def _rec(bubble, free, flags):
    return {"m_bubbleEnd": bubble, "m_freeEnd": free, "m_bubbleEnd3d": 100.0, "m_freeEnd3d": -20.0,
            "m_endBubbleOverrides": flags}


def test_a_moved_bubble_end_is_drawn_where_the_view_puts_it():
    (b, f) = _view_end(PLANE, _rec(80.0, 0.0, 0x20))
    assert b == (80.0, 0.0) and f == (-20.0, 0.0)  # the other end, unmoved, at the model end


def test_both_ends_moved():
    assert _view_end(PLANE, _rec(80.0, -5.0, 0x30)) == ((80.0, 0.0), (-5.0, 0.0))


def test_a_record_that_moves_neither_end_changes_nothing():
    assert _view_end(PLANE, _rec(0.0, 0.0, 0x08)) is None
