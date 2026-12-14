"""Unit tests for a sheet's paper: its title block's extent, from its lines or its sheet plane."""
from rvt_prt.elements import titleblock
from rvt_prt.model import layout


def frame(x0, y0, x1, y1):
    """A rectangle of lines, inches in, sheet feet out."""
    x0, y0, x1, y1 = (v / 12 for v in (x0, y0, x1, y1))
    return [(x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)]


def block(lines, plane_in=None):
    return titleblock.TitleBlock(1, lines, [], [], sheet=plane_in and tuple(v / 12 for v in plane_in))


def inches(paper):
    left, bottom, (w, top) = paper
    return round(left * 12, 2), round(bottom * 12, 2), round(w * 12, 2), round(top * 12, 2)


def test_an_a0_frame_in_lines_is_the_paper_where_the_plane_outgrows_it():
    # corner marks 2.8 in left of the origin: the frame's own left edge is the page's
    tb = block(frame(-2.8, 0.01, 44.01, 33.12), (-2.8, -0.86, 59.32, 33.78))
    assert inches(layout._paper(tb)) == (-2.8, 0.01, 46.81, 33.12)


def test_the_plane_is_the_paper_where_the_lines_are_only_the_title_box():
    # a parametric frame not drawn in lines, its origin the paper's lower right
    tb = block(frame(-7.48, 0.2, -0.2, 11.5), (-46.81, 0.0, 0.0, 33.11))
    assert inches(layout._paper(tb)) == (-46.81, 0.0, 46.81, 33.11)


def test_a_plane_of_a_paper_size_is_kept_over_lines_inside_it():
    tb = block(frame(0.61, 0.08, 8.09, 10.94), (0.02, -0.24, 8.29, 11.46))
    assert inches(layout._paper(tb)) == (0.02, -0.24, 8.27, 11.46)


def test_a_frame_of_a_paper_size_off_the_origin_is_the_paper():
    # an A3 frame drawn 2.5 mm right of and 1 mm below the sheet origin: the page is the A3
    tb = block(frame(0.098, -0.039, 16.634, 11.654), (0.098, -0.039, 16.634, 11.654))
    assert inches(layout._paper(tb)) == (0.1, -0.04, 16.54, 11.65)


def test_a_title_block_not_of_a_paper_size_is_measured_from_the_origin():
    tb = block(frame(0.5, 0.5, 20.0, 15.0))
    assert inches(layout._paper(tb)) == (0.0, 0.0, 20.0, 15.0)


def test_paper_sizes_either_way_round():
    assert titleblock.is_paper_size((0, 0, 42 / 12, 30 / 12))
    assert titleblock.is_paper_size((0, 0, 11.69 / 12, 16.54 / 12))
    assert not titleblock.is_paper_size((0, 0, 62.12 / 12, 34.64 / 12))
