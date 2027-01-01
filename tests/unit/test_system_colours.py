"""A system type's line colour read past an add-in's unreadable data (systems._last_pen_colour)."""
import struct
from types import SimpleNamespace

from rvt_prt.model import systems

NONE = 0x1000000


def tail(colour, flags=(1, 0, 1, 0), clear=0):
    out = struct.pack("<ii", colour, NONE)
    out += b"".join(struct.pack("<q?", -1, f) for f in flags) + b"".join(struct.pack("<i?", NONE, f) for f in flags)
    return out + struct.pack("<i", clear)


def graph(partial=True, n=3):
    return SimpleNamespace(partial=partial, objects=[None] * n)


def test_the_colour_is_read_from_the_records_end():
    assert systems._last_pen_colour(graph(), 2, b"an add-in's entity" + tail(0x1E00AA)) == 0x1E00AA


def test_nothing_is_taken_where_the_end_is_not_overrides():
    body = b"an add-in's entity" + tail(0x1E00AA)
    assert systems._last_pen_colour(graph(partial=False), 2, body) is None  # read whole: its pointer is what it is
    assert systems._last_pen_colour(graph(), 1, body) is None  # other objects follow the settings
    assert systems._last_pen_colour(graph(), 2, body + b"\1") is None and systems._last_pen_colour(graph(), 2, b"short") is None
    assert systems._last_pen_colour(graph(), 2, tail(0x1E00AA, flags=(1, 1, 1, 0))) is None
    assert systems._last_pen_colour(graph(), 2, tail(0x1E00AA, clear=101)) is None
