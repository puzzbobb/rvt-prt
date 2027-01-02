"""Unit tests for a title block's text as Revit prints it: label sizes from their text types,
lines of mixed style, text that reads up the sheet, and hyphens that read back as typed."""
import pytest

from rvt_prt import pdf
from rvt_prt.elements import titleblock
from rvt_prt.render.text import draw_text_block, put_text, tb_font


@pytest.mark.parametrize("nominal_pt, printed", [(6.75, 9.5), (9, 12.5), (13.5, 19), (18, 25), (27, 38), (45, 63)])
def test_a_label_prints_at_its_text_types_size_as_revit_prints_it(nominal_pt, printed):
    assert titleblock.printed_size(nominal_pt / 864, family="Trebuchet MS") == printed  # Snowdon's and test02's title blocks


def test_a_label_reading_up_the_sheet_prints_larger():
    assert titleblock.printed_size(9 / 864, turned=True) == 13.5  # Snowdon's Date/Time Stamp
    assert titleblock.printed_size(6.75 / 864, turned=True) == 10.0  # test02's


def test_a_labels_size_is_its_fonts_capitals():
    size = lambda mm, family=None: titleblock.printed_size(mm / 304.8, family=family)
    assert size(5) == size(5, "Arial") == 20.0
    assert [size(mm, "Verdana") for mm in (1.8, 3.0, 5, 7)] == [7.0, 11.5, 19.5, 27.5]  # an MEP model's title blocks
    assert [size(mm, "Arial Narrow") for mm in (2.5, 3, 5, 7)] == [10.0, 12.0, 20.0, 27.5]  # another's


def test_a_sheets_scale_starts_with_a_space():
    from rvt_prt.render import paper
    from rvt_prt.render.text import wrap
    assert paper._sheet_scale(1 / 100) == " 1 : 100"
    assert paper._sheet_scale(1 / 96) == "1/8\" = 1'-0\""
    assert wrap(" 1 : 100", 200, 20.0) == [" 1 : 100"]


def test_a_line_of_one_style_has_no_runs_and_a_mixed_one_has_each():
    lines, size = titleblock.rtf_lines(r"{\rtf1\pard\fs25\i All italic:\i0\par Planning\i :\i0\par\b  Bold\b0  words \b too\b0\par}")
    assert size == 12.5
    assert lines[0][:3] == ("All italic:", False, True) and lines[0][5] is None
    assert lines[1][0] == "Planning:" and lines[1][5] == [("Planning", False, False), (":", False, True)]
    assert [r[1:] for r in lines[2][5]] == [(True, False), (False, False), (True, False)]
    assert "".join(r[0] for r in lines[2][5]) == lines[2][0]


def _spans(doc):
    return [(s["text"].strip(), s["font"], round(s["size"], 1), tuple(round(d) for d in line["dir"]))
            for b in doc[0].get_text("dict")["blocks"] for line in b.get("lines", []) for s in line["spans"] if s["text"].strip()]


def test_a_block_is_drawn_in_its_runs_fonts_and_along_its_direction():
    doc = pdf.new_document()
    page = doc.new_page(width=400, height=300)
    draw_text_block(page, (100 / 864, 200 / 864), 0, 0x240, [("Planning:", False, False, 0, 0, [("Planning", False, False), (":", False, True)])], 12.5)
    draw_text_block(page, (300 / 864, 50 / 864), 0, 0x240, [("14/11/2026", False, False)], 13.5, base=(0.0, 1.0))
    spans = _spans(doc)
    assert [s[0] for s in spans[:2]] == ["Planning", ":"] and spans[0][1] != spans[1][1]
    assert spans[2][0] == "14/11/2026" and spans[2][2] == 13.5 and spans[2][3] == (0, -1)  # up the page


@pytest.mark.parametrize("family", ["Trebuchet MS", "Arial"])
def test_a_hyphen_reads_back_as_the_hyphen_typed(family):
    doc = pdf.new_document()
    page = doc.new_page(width=300, height=100)
    put_text(page, (20, 50), "7765328-33-M", fontname=tb_font(False, False, family), fontsize=12)
    back = pdf.open_document(pdf.finished_bytes(doc, []))
    assert back[0].get_text().strip() == "7765328-33-M"


def test_rtf_named_characters_and_line_breaks_are_read():
    from rvt_prt.elements import annotations
    rtf = r"{\rtf1\pard\fs19 Set to: \b Auto \f1\lang0\endash\f0\lang1033  Internal\b0  end\par One\line Two \ldblquote q\rdblquote\par}"
    lines, _ = titleblock.rtf_lines(rtf)
    assert [line[0] for line in lines] == ["Set to: Auto – Internal end", "One", "Two “q”"]
    assert lines[0][5][1] == ("Auto – Internal", True, False)
    assert annotations.rtf_to_text(rtf)[0] == "Set to: Auto – Internal end\nOne\nTwo “q”"


def test_runs_wrap_where_the_plain_line_wraps_each_keeping_its_font():
    # Whichever font files are installed: bold may be wider than regular, so a line of mixed runs
    # need not break where the same line all in regular does. What holds with any font is checked.
    from rvt_prt.render.text import text_len, wrap, wrap_runs
    regular, bold = ("Trebuchet MS", False, False), ("Trebuchet MS", True, False)
    runs = [("Ensure that Positioning is set to: ", regular), ("Auto – Internal Origin to Internal Origin", bold),
            (" and then click Open.", regular)]
    plain = "".join(t for t, _f in runs)
    size = 9.5

    def text(line):
        return "".join(t for t, _f in line)

    def width(line):
        return sum(text_len(t, f, size) for t, f in line)

    for width_pt in (120, 200, 300, 600):
        # runs of one font wrap exactly as their plain text does
        one_font = wrap_runs([(t, regular) for t, _f in runs], width_pt, size)
        assert [text(line) for line in one_font] == wrap(plain, width_pt, size, regular)

        got = wrap_runs(runs, width_pt, size)
        assert " ".join(text(line).rstrip(" ") for line in got) == plain  # broken only between words
        bold_words = "Auto – Internal Origin to Internal Origin".split(" ")
        for line in got:
            for t, f in line:  # each run keeps its font
                assert all((w in bold_words) == (f == bold) for w in t.split())
        for k, line in enumerate(got):
            if " " in text(line).strip():  # a line of one word may be wider than the column
                assert width(line) <= width_pt
            if k + 1 < len(got):  # greedy: the next line's first word would not have fitted
                word = []  # the next line's first word, which may span runs
                for t, f in got[k + 1]:
                    word.append((t.split(" ")[0], f))
                    if " " in t:
                        break
                tail_text, tail_font = line[-1]  # the space between words is in the font before it
                assert width(line[:-1] + [(tail_text + " ", tail_font)] + word) > width_pt
    first = wrap_runs(runs, 300, size)[0]
    assert first[0] == ("Ensure that Positioning is set to: ", regular) and first[1][1] == bold


def test_title_block_lines_are_spaced_by_their_text_types_size(not_installed):
    from rvt_prt.render.text import TB_PITCH_NOMINAL
    doc = pdf.new_document()
    page = doc.new_page(width=600, height=400)
    lines = [("First", True, False), ("Second", False, False), ("Third", False, False)]
    draw_text_block(page, (50 / 864, 300 / 864), 0, 0x240, lines, 19.0, nominal=13.5)
    ys = [line["spans"][0]["origin"][1] for b in page.get_text("dict")["blocks"] for line in b.get("lines", [])]
    assert len(ys) == 3
    assert ys[1] - ys[0] == pytest.approx(TB_PITCH_NOMINAL * 13.5, abs=0.01)  # 23.8 pt, as Revit's M000
    assert ys[2] - ys[1] == pytest.approx(TB_PITCH_NOMINAL * 13.5, abs=0.01)


def test_a_block_of_a_narrower_type_prints_its_text_as_much_narrower():
    def span(wf):
        doc = pdf.new_document()
        page = doc.new_page(width=400, height=300)
        draw_text_block(page, (100 / 864, 200 / 864), 0, 0x240, [("COPYRIGHT RESERVED", False, False)], 10, "Arial",
                        width_factor=wf)
        back = pdf.open_document(pdf.finished_bytes(doc, []))
        xs = [c["origin"][0] for b in back[0].get_text("rawdict")["blocks"] for line in b["lines"]
              for s in line["spans"] for c in s["chars"]]
        return xs[-1] - xs[0]  # character origins: the text reader's boxes ignore the squeeze
    assert abs(span(0.8) - 0.8 * span(1.0)) < 0.05


def _origins(page):
    return [(s["origin"][0], s["origin"][1], s["text"]) for b in page.get_text("dict")["blocks"]
            for line in b.get("lines", []) for s in line["spans"]]


def test_a_list_items_text_starts_at_its_types_tab_stop():
    from rvt_prt.render.text import tab_stop
    assert tab_stop(5.0, 28.35) == pytest.approx(28.35)
    assert tab_stop(28.35, 28.35) == pytest.approx(56.7)  # a tab at a stop moves on to the next
    doc = pdf.new_document()
    page = doc.new_page(width=600, height=400)
    lines = [("1.\tThese models are issued for information only.", False, False),
             ("12.\tThe last item, whose words run past the box and wrap back to its left.", False, False)]
    draw_text_block(page, (50 / 864, 300 / 864), 250 / 864, 0x240, lines, 10.0, "Arial Narrow", tab=28.35)
    spans = _origins(page)
    starts = {t.split(" ")[0]: x for x, _y, t in spans}
    assert starts["1."] == pytest.approx(50, abs=0.01) and starts["12."] == pytest.approx(50, abs=0.01)
    assert starts["These"] == pytest.approx(78.35, abs=0.01) and starts["The"] == pytest.approx(78.35, abs=0.01)
    assert len(spans) == 5 and min(x for x, _y, _t in spans[-1:]) == pytest.approx(50, abs=0.01)  # wrapped to the left
    assert not any("\t" in t or "\x00" in t for _x, _y, t in spans)


@pytest.mark.parametrize("family, size, pitch", [
    ("Trebuchet MS", 19.0, 23.81),  # Snowdon's M000
    ("Arial Narrow", 10.0, 11.81), ("Arial Narrow", 20.0, 22.69)])  # a 39-sheet MEP model's prints
def test_title_block_lines_are_as_far_apart_as_their_font_lays_them(family, size, pitch):
    from rvt_prt.model import gdi
    if not gdi.line_height((family, False, False), size):
        pytest.skip(f"needs {family}")
    doc = pdf.new_document()
    page = doc.new_page(width=600, height=400)
    draw_text_block(page, (50 / 864, 300 / 864), 0, 0x240, [("One", False, False), ("Two", False, False)], size, family)
    ys = [y for _x, y, _t in _origins(page)]
    assert ys[1] - ys[0] == pytest.approx(pitch, abs=0.01)


def test_a_fixed_texts_lines_are_spaced_by_its_box_outside_the_measured_families(not_installed):
    def pitch(family, box):
        doc = pdf.new_document()
        page = doc.new_page(width=600, height=400)
        draw_text_block(page, (50 / 864, 300 / 864), 0, 0x240, [("One", False, False), ("Two", False, False)], 10.0,
                        family, nominal=7.087, box_height=box)
        ys = [y for _x, y, _t in _origins(page)]
        return ys[1] - ys[0]
    assert pitch("Arial Narrow", 23.64) == pytest.approx(11.82, abs=0.01)  # Revit's 11.81 apart
    assert pitch("Trebuchet MS", 23.64) == pytest.approx(1.763 * 7.087, abs=0.01)  # its measured rule
    assert pitch("Arial Narrow", 60.0) == pytest.approx(1.763 * 7.087, abs=0.01)  # a box not of its lines


def test_a_labels_lines_are_spaced_by_the_whole_lines_its_box_holds():
    from rvt_prt.render.text import box_pitch
    assert box_pitch(90.77, None, 24.98) == pytest.approx(22.69, abs=0.01)  # four lines
    assert box_pitch(22.68, None, 24.98) == pytest.approx(22.68)
    assert box_pitch(153.55, 13, 12.49) == pytest.approx(11.81, abs=0.01)
    assert box_pitch(40.0, 1, 12.49) == 12.49  # a box not of its lines


def test_a_lines_trailing_space_hangs_past_its_box_rather_than_wrapping():
    from rvt_prt.render.text import text_len, wrap, wrap_runs
    font = ("Arial", False, False)
    line = "10No. LOOPS TO LUMINAIRES TO SERVE"
    width = text_len(line, font, 10) + 1  # the words fit; with the space after them they do not
    assert text_len(line + " ", font, 10) > width
    assert wrap(line + " ", width, 10, font) == [line + " "]
    assert wrap(line + " NEXT", width, 10, font) == [line, "NEXT"]
    assert len(wrap_runs([(line + " ", font)], width, 10)) == 1
