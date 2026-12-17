"""Unit tests for views printed on their own (layout.view_kind, RevitModel.select_views)."""
import pytest

from rvt_prt.api import RevitModel
from rvt_prt.model import layout


def test_views_are_named_by_their_kind_as_revit_exports_them():
    assert layout.view_kind("DBViewPlan") == "Floor Plan"
    assert layout.view_kind("DBViewPlan", reflected=True) == "Ceiling Plan"
    assert layout.view_kind("DBViewSection", viewer_class="Section") == "Section"
    assert layout.view_kind("DBViewSection", viewer_class="InteriorElevArrow") == "Elevation"
    assert layout.view_kind("DBViewAnonDrafting") == "Drafting View"
    assert layout.view_kind("DBViewSchedule") is None  # not a view printed on its own


def view(label, name):
    placed = layout.Placed("", name, 0.01, (0, 0, 1, 1), (0, 0), 0, view_id=hash(label))
    return layout.Sheet(label, "", {}, (1, 1), [placed])


def test_views_are_chosen_by_name_or_kind_and_name_with_wildcards():
    model = RevitModel.__new__(RevitModel)
    model.path = "model.rvt"
    model._views = [view("Floor Plan - Level 1", "Level 1"), view("Ceiling Plan - Level 1", "Level 1"),
                    view("Section - Section 1", "Section 1")]
    assert [v.number for v in model.select_views(["level 1"])] == ["Floor Plan - Level 1", "Ceiling Plan - Level 1"]
    assert [v.number for v in model.select_views(["Ceiling*", "Ceiling Plan - Level 1"])] == ["Ceiling Plan - Level 1"]
    with pytest.raises(LookupError, match='"Level 9"'):
        model.select_views(["Section*", "Level 9"])
