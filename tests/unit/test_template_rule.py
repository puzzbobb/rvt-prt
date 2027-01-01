"""Whose Visibility/Graphics a view has: its template's for what the template sets (views.ruled_by)."""
from rvt_prt.model import views


def test_a_template_rules_what_it_does_not_leave_to_its_views(monkeypatch):
    table = {1: ({}, 9, frozenset()), 9: ({}, None, frozenset({views.VIEW_MODEL})), 2: ({}, None, frozenset()), 3: ({}, 8, frozenset())}
    monkeypatch.setattr(views, "int_params", lambda rf, path: table)
    assert views.ruled_by(None, "m", 1, views.VIEW_FILTERS) == 9
    assert views.ruled_by(None, "m", 1, views.VIEW_MODEL, views.VIEW_ANNOTATION) is None
    assert views.ruled_by(None, "m", 2, views.VIEW_FILTERS) is None  # no template
    assert views.ruled_by(None, "m", 3, views.VIEW_FILTERS) is None is views.ruled_by(None, "m", 4, views.VIEW_FILTERS)  # not in the file
