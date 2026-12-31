"""Legends on their sheets."""
from rvt_prt.elements import titleblock
from rvt_prt.model import layout, viewports, views


def test_a_legends_viewport_has_its_name_and_no_model(monkeypatch):
    """A legend names none of its viewports (it can be on many sheets): "view 9" was its title."""
    sheet = views.View(1, "Doors", "", {"number": "A601"}, drawing_id=5)
    legend = views.View(9, "Door Types", "", kind="DBViewLegend")
    port = viewports.Viewport(3, "", 0.0, (0, 0, 0), (0, 0, 0), 0.02, 5, 9)
    monkeypatch.setattr(views, "read", lambda rf, path: [sheet, legend])
    monkeypatch.setattr(viewports, "read", lambda rf, path: [port])
    monkeypatch.setattr(titleblock, "for_sheets", lambda rf, path, sheets: {})
    monkeypatch.setattr(layout, "_paper", lambda tb: (0.0, 0.0, (1.0, 1.0)))
    placed = layout._sheets(None, "m")[0].viewports[0]
    assert (placed.view_name, placed.title, placed.drafting) == ("Door Types", "Door Types", True)
