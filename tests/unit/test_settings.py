"""Unit tests for a print's settings (settings.PrintSettings) and Revit's view print options."""
import pytest

from rvt_prt.render import linework, state
from rvt_prt.settings import PrintSettings


def test_settings_given_over_a_base_over_the_environment(monkeypatch):
    monkeypatch.setenv("RVT_PRT_COLOUR", "grey")
    monkeypatch.setenv("RVT_PRT_CLEAN_LINES", "1")
    env = PrintSettings.of()
    assert env.colour == "grey" and env.clean_lines and not env.layers
    base = PrintSettings(colour="black", links_blue=True)
    got = PrintSettings.of(base, colour=None, layers=True)
    assert (got.colour, got.links_blue, got.layers, got.clean_lines) == ("black", True, True, False)  # the base's, not the environment's
    assert base.layers is False  # not changed


def test_a_setting_misnamed_or_out_of_range_is_said():
    with pytest.raises(TypeError, match="colur"):
        PrintSettings.of(colur="black")
    with pytest.raises(ValueError, match="sepia"):
        PrintSettings.of(colour="sepia")


def test_halftone_thin_lines_and_links_in_blue(monkeypatch):
    monkeypatch.setattr(state, "PEN_PATH", None)
    grey = linework.LINK_GREY
    monkeypatch.setattr(state, "HALFTONE_THIN", False)
    monkeypatch.setattr(state, "LINKS_BLUE", False)
    assert linework._print_look(1, grey, 0.01)(grey, 0.58) == (grey, 0.58)
    monkeypatch.setattr(state, "HALFTONE_THIN", True)
    assert linework._print_look(1, grey, 0.01)(grey, 0.58) == ((0.0, 0.0, 0.0), 0.18)
    assert linework._print_look(0, (0.0, 0.0, 0.0), 0.01)((1, 0, 0), 0.58) == ((1, 0, 0), 0.58)  # not halftone: as drawn
    monkeypatch.setattr(state, "LINKS_BLUE", True)
    assert linework._print_look(1, grey, 0.01)(grey, 0.58) == (linework.LINK_BLUE, 0.18)
    assert linework._print_look(0, (0.0, 0.0, 0.0), 0.01)((1, 0, 0), 0.58) == ((1, 0, 0), 0.58)  # the host's not blue


def test_hidden_unreferenced_view_tags(monkeypatch):
    import types
    from rvt_prt.elements import datums
    always = (-1e9, 1e9, 0.0)  # an extent seen at any cut and scale
    markers = [((0.0, 0.0), 0.1, [((1.0, 0.0), always, 11, 21), ((0.0, 1.0), always, 12, 22)], 31),  # 11 placed, 12 not
               ((5.0, 0.0), 0.1, [((1.0, 0.0), always, 13, 23)], 32)]  # its one view on no sheet
    sections = [(((0.0, 2.0), (4.0, 2.0)), always, {}, 14, 24)]
    monkeypatch.setattr(datums, "read", lambda path: (markers, sections, []))
    v = types.SimpleNamespace(view_basis=((1, 0, 0), (0, 1, 0), (0, 0, 1)), hidden_elements=frozenset(), view_origin=(0, 0, 0), crop=None,
                              offset=(0.0, 0.0), scale=0.01, view_range=None)
    every = datums.plan_marks(v, "model.rvt")
    assert [(k, vid) for k, _d, vid in every] == [("circle", None), ("line", 11), ("line", 12), ("circle", None),
                                                  ("line", 13), ("line", 14)]
    placed = {11, 14}
    some = datums.plan_marks(v, "model.rvt", shows_view=lambda vid: vid in placed)
    assert [(k, vid) for k, _d, vid in some] == [("circle", None), ("line", 11), ("line", 14)]  # the second marker gone whole
    v.hidden_elements = frozenset({22, 32, 24})  # an arrow, a marker and a section line, hidden one by one
    assert [(k, vid) for k, _d, vid in datums.plan_marks(v, "model.rvt")] == [("circle", None), ("line", 11)]


def test_raster_quality_scales_images_down_never_up(monkeypatch):
    import pymupdf  # the test builds its image directly
    from rvt_prt import pdf
    from rvt_prt.render import paper
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 600, 300), False)
    pix.set_rect(pix.irect, (200, 30, 30))
    data = pix.tobytes("png")
    rect = pdf.Rect(0, 0, 144, 72)  # 2 x 1 in: 300 x 150 pixels at 150 dpi
    monkeypatch.setattr(state, "RASTER_DPI", None)
    assert paper.raster_pixels(rect, data) is None
    monkeypatch.setattr(state, "RASTER_DPI", 150)
    assert paper.raster_pixels(rect, data) == (300, 150)
    assert pdf.image_size(paper.compact_image(data, (300, 150))) == (300, 150)
    monkeypatch.setattr(state, "RASTER_DPI", 600)
    assert paper.raster_pixels(rect, data) is None  # fewer pixels than that already
    assert PrintSettings.of(raster_quality="presentation").raster_quality == "presentation"
    with pytest.raises(ValueError, match="raster quality"):
        PrintSettings.of(raster_quality="ultra")


def test_settings_saved_and_loaded_and_overridden(tmp_path, monkeypatch):
    monkeypatch.setenv("RVT_PRT_COLOUR", "grey")
    f = tmp_path / "office.json"
    PrintSettings.of(colour="black", paper="A3", layers=True, file_name="<pn>-<s>").save(f)
    loaded = PrintSettings.load(f)
    assert (loaded.colour, loaded.paper, loaded.layers, loaded.file_name) == ("black", "A3", True, "<pn>-<s>")
    got = PrintSettings.of(loaded, layers=False, zoom="50")  # given over the file's, the file's over the environment's
    assert (got.colour, got.layers, got.zoom) == ("black", False, "50")
    f.write_text('{"rvt-prt print settings": 1, "colour": "sepia"}')
    with pytest.raises(ValueError, match="sepia"):
        PrintSettings.load(f)
    f.write_text('{"rvt-prt print settings": 1, "papper": "A3"}')
    with pytest.raises(ValueError, match="papper"):
        PrintSettings.load(f)
    f.write_text('{"colour": "black"}')
    with pytest.raises(ValueError, match="not a settings file"):
        PrintSettings.load(f)


def test_raster_processing_is_a_pdfs_and_has_no_layers():
    PrintSettings.of(raster=True, layers=True).apply("pdf")
    assert state.RASTER and not state.LAYERS
    PrintSettings.of(raster=True, layers=True).apply("dwfx")
    assert not state.RASTER and not state.LAYERS
    PrintSettings.of(layers=True).apply("pdf")
    assert not state.RASTER and state.LAYERS
    PrintSettings().apply("pdf")
