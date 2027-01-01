"""A saved solid's cone: its v is the length along the side, as the flat face its rim borders shows."""
import math
from types import SimpleNamespace

import pytest

from rvt_prt.elements.savedgraphics import _Surface


def test_a_cones_v_runs_along_its_side():
    # an emergency light's shade (an MEP model): Revit's rim, by its flat face, is 0.4101 ft in radius at
    # -0.1969 ft; with v as the height it was drawn 0.4201 in radius, and one of a wider cone 1.28 for 0.29
    half, tip, v = 0.21866894587394162, -2.0423228346456748, 1.8904905793333566
    cone = SimpleNamespace(name="ConeSurf", fields={
        "m_center": [0, 0, tip], "m_xVec": [1, 0, 0], "m_yVec": [0, 1, 0], "m_zVec": [0, 0, 1], "m_halfAngle": half})
    s = _Surface(SimpleNamespace(objects=[cone]), 0)
    (x, y, z), = s.eval([math.pi / 2, v])
    assert (x, y, z) == (pytest.approx(0, abs=1e-9), pytest.approx(0.410105, abs=1e-5), pytest.approx(-0.196850, abs=1e-5))
