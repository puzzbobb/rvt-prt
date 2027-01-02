"""A view's detail elements are drawn in its draw order, back to front; what it does not list
comes after, regions under lines and families, each by id."""
from rvt_prt.model.views import detail_rank


def test_listed_elements_first_in_their_order():
    order = {30: (0, 0), 10: (1, 0), 11: (1, 1), 20: (2, 0)}  # 10 and 11: a group's members at its place
    kinds = {30: 2, 10: 1, 11: 0, 20: 1, 5: 2, 7: 0, 6: 1}
    drawn = sorted(kinds, key=lambda e: detail_rank(order, e, kinds[e]))
    assert drawn == [30, 10, 11, 20, 7, 5, 6]


def test_an_unlisted_region_is_under_an_older_symbol():
    # a legend's region made after the symbol inside it
    assert detail_rank({}, 900, 0) < detail_rank({}, 100, 2)
    assert detail_rank({}, None, 2) < detail_rank({}, 100, 2)  # a family a title block nests


def test_a_line_drawn_after_a_symbol_lies_over_its_mask():
    assert detail_rank({}, 100, 1) < detail_rank({}, 200, 2)  # a breaker on a cable drawn before it
    assert detail_rank({}, 200, 2) < detail_rank({}, 300, 1)  # a loop drawn over an alarm panel
