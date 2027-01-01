"""Line patterns as dash lengths (model.pens)."""
from types import SimpleNamespace as NS

from rvt_prt.model import pens


def test_a_dot_is_a_short_stroke_its_pattern_grows_by(monkeypatch):
    seg = lambda kind, points: {"m_type": kind, "m_data": points / pens.PT_PER_FT}
    elem = NS(objects=[NS(name="LinePattern", fields={"m_segs": [seg(0, 17.0), seg(1, 4.25), seg(2, 0.0), seg(1, 4.25)]})])
    monkeypatch.setattr(pens, "_records", lambda path, name: [(5, elem)])
    assert pens._line_patterns("m.rvt") == {5: (17.0, 4.25, 1.5, 4.25)}
