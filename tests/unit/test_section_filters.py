"""A view filter on sections tests each section's view parameters, so a plan hides the section
marks its filters hide."""
from rvt_prt.model.filters import Filter

SECTIONS, SYSTEM = -2000200, 4180  # a project parameter on section views
TREE = ("and", False, [("not", ("rule", SYSTEM, "FilterStringContains", "Ss_70 - LIGHTING"))])


def test_a_filter_on_a_sections_parameter_hides_the_sections_not_of_its_value():
    f = Filter(1, "Doc Section - lighting", frozenset({SECTIONS}), tree=TREE)
    assert f.matches(SECTIONS, None, {SYSTEM: "Ss_55 - FIRE EXTINGUISHING"})
    assert not f.matches(SECTIONS, None, {SYSTEM: "Ss_70 - LIGHTING SYSTEMS"})


def test_a_section_without_the_parameter_or_with_a_number_is_not_guessed_hidden():
    f = Filter(1, "Doc Section - lighting", frozenset({SECTIONS}), tree=TREE)
    assert not f.matches(SECTIONS, None, {})
    assert not f.matches(SECTIONS, None, {SYSTEM: 3})
    assert not f.matches(SECTIONS, None)
