"""Which viewports show their view's title (ViewportAttributes.m_showLabel)."""
import pytest

from rvt_prt.model import viewports
from rvt_prt.model.viewports import Viewport


@pytest.mark.parametrize("setting, shown", [(0, [False] * 3), (1, [True] * 3), (2, [False, True, True])])
def test_a_title_shows_always_never_or_among_several_viewports(monkeypatch, setting, shown):
    vps = [Viewport(i, "1", 1.0, (0, 0), (0, 0), 1.0, sheet, 10 + i, attr_id=5) for i, sheet in enumerate((100, 200, 200))]
    monkeypatch.setattr(viewports, "placed_viewports", lambda rf, path: vps)
    monkeypatch.setattr(viewports, "title_types", lambda path, ids: {5: (setting, None, True)})
    monkeypatch.setattr(viewports, "viewer_frames", lambda path, ids: {})
    assert [v.show_title for v in viewports.read(None, "m")] == shown
