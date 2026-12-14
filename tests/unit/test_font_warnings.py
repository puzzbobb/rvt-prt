"""A family the file names but this machine lacks is drawn in a substitute and warned of, once a
print; a family found is drawn in its own file, without a warning."""
from rvt_prt.model import fonts


def test_a_missing_family_is_warned_of_once_with_what_draws_it(monkeypatch, capsys):
    monkeypatch.setattr(fonts, "registry", lambda: {("arial narrow", False, False): "/f/ARIALN.TTF",
                                                    ("liberation sans", False, False): "/f/LiberationSans.ttf"})
    fonts.file_for.cache_clear()
    fonts.SUBSTITUTED.clear()
    assert fonts.file_for(("Arial Narrow", True, False)) == "/f/ARIALN.TTF"  # its own family, regular for bold
    assert fonts.file_for(("Verdana", False, False)) == "/f/LiberationSans.ttf"
    assert fonts.file_for(("Verdana", True, False)) == "/f/LiberationSans.ttf"
    assert fonts.SUBSTITUTED == {"Verdana": "Liberation Sans"}
    fonts.warn_substituted()
    err = capsys.readouterr().err.splitlines()
    assert len(err) == 1 and err[0].startswith("rvt-prt: warning: font Verdana not found; its text is drawn in Liberation Sans")
    fonts.warn_substituted()  # the next print starts afresh
    assert capsys.readouterr().err == ""


def test_with_no_font_at_all_the_built_in_helvetica_is_named(monkeypatch, capsys):
    monkeypatch.setattr(fonts, "registry", lambda: {})
    fonts.file_for.cache_clear()
    fonts.SUBSTITUTED.clear()
    assert fonts.file_for(("Arial", False, False)) is None
    fonts.warn_substituted()
    assert "font Arial not found; its text is drawn in the built-in Helvetica" in capsys.readouterr().err
