"""Annotation elements, from the records' object graphs (channel 102).

TextNote: m_ownerDBViewId; m_orig (the text's anchor, model feet), m_upVec, m_baseVec;
m_lineWidth (paper feet: 0.106 ft for a 1.27 in wide note); m_attrId (its text type); m_flags
(the anchor, see TextNote.anchor); m_oSavedRtfData -> RtfData (the RTF; \\fsN its size in
half-points, which can be stale: the type's size is what prints); m_leaders -> Leader (m_end,
m_elbow, m_anchor). Its text type (TextNoteAttributes) holds the Width Factor, the built-in
parameter TEXT_WIDTH_SCALE (-1006327) in its ParamValueSetDouble, 1 where it is unset: Revit's
print sets the type's text squeezed to it (a 2.5 mm Verdana type of 0.8 prints its notes with the
text matrix 8 0 0 10, 10 pt type 0.8 as wide, in a 156 MB MEP model's plans), and its Color, by
its graphics style (titleblock.type_colour).
IndependentTag: m_ownerDBViewId, m_symbolId (the tag type), TagOrientationCell.m_headLocation,
TagReferenceWithLeader (m_referenceIdKey: the tagged element; m_isLeaderEnabled; m_elbowOffset and
m_endOffset from the head). Revit 2022 to 2024 write TaggedElem (m_taggedId) in its place (2022's
leader flag the tag's own m_leader); before 2022 the tag's own fields hold them all (m_absHeadPos,
m_taggedElementId, m_leader, m_elbowOffset, m_endOffset).
A tag's label names parameters of what it tags (TagNoteData.m_paramDataFormattingArr); _labelled.
"""
import dataclasses
import functools
import re
from dataclasses import dataclass

from ..model import units

RTF = b"{\\rtf"
CAP_HEIGHT = 0.716  # Arial's cap height per em: Revit's text size is the cap height
# ... and of fonts whose own differs, by what Revit made of their types' sizes (the RTF's \fs, in half
# points): Verdana's types of 1.8, 2.5, 3.5, 5, 7 and 30 mm are 14, 20, 27, 39, 55 and 234 (an MEP
# model's 2,700 notes, and its Revit prints), all six only at 0.7253 to 0.7268; Georgia's of 3/32" is 20,
# not Arial's 19 (Snowdon Architectural); Trebuchet MS's of 27 points is 38, at 0.7152 or less
# (Snowdon's title block)
CAP_HEIGHTS = {"georgia": 0.692, "verdana": 0.726, "trebuchet ms": 0.715}
MODULES = ("annotations", "objgraph", "registry", "titleblock", "schedules", "savedgraphics", "pens", "families", "roomtags", "filters",
           "units", "dimensions")


def _disk(name, fn):
    @functools.cache
    def wrapper(rf, path):
        from ..core import diskcache
        return diskcache.cached(path, name, MODULES, lambda: fn(rf, path))
    wrapper.__doc__ = fn.__doc__
    return wrapper


def TYPE_FONTS(rf, path):
    from . import schedules
    return schedules.text_fonts(rf, path)


@dataclass
class TextNote:
    element_id: int
    owner_view: int
    origin: tuple  # model feet, the text box's top-left
    text: str
    size_pt: float
    width_ft: float | None  # paper feet
    align: str | None = None  # RTF \\qc / \\qr: the lines' alignment inside the box; None follows the anchor
    flags: int = 0x2240  # TextElement.m_flags: box anchor at m_orig (see anchor())
    leaders: list | None = None  # [(end, elbow, anchor)] model points, TextNote.m_leaders
    family: str = "Arial"  # RTF \\fonttbl
    lines: list | None = None  # [(text, bold, italic, indent twips)] per RTF paragraph
    width_factor: float = 1.0  # its text type's Width Factor: the text's width, x its font's
    colour: tuple | None = None  # its text type's Color (titleblock.type_colour), None for black
    tab: int = 720  # twips between its tab stops (RTF \\deftab)
    base: tuple = (1.0, 0.0, 0.0)  # the way it reads, in the model (m_baseVec): turned about its origin
    whole: bool = False  # m_bNoWrapping: its lines are never wrapped, however narrow its box
    opaque: bool = False  # its text type's Background: its lines hide what is under them
    border: tuple | None = None  # its type's Show Border: (how far it stands off the box, its line's width), points

    def anchor(self):
        """(horizontal, vertical) anchor of m_orig on the text box, from m_flags as measured on
        Snowdon: 0x40 left, 0x80 centre, 0x100 right; 0x200 top, 0x400 middle, 0x800 bottom."""
        h = "centre" if self.flags & 0x80 else "right" if self.flags & 0x100 else "left"
        v = "middle" if self.flags & 0x400 else "bottom" if self.flags & 0x800 else "top"
        return h, v


def _decode_hex(body, rtf):
    """`body` with its runs of `\\'hh` escapes decoded in the code page of the font they are in
    (titleblock.rtf_codecs); its `\\fN` words are kept."""
    from .titleblock import rtf_codecs, rtf_hex
    fonts, codec = rtf_codecs(rtf)
    font = [None]

    def sub(m):
        if m.group(1) is not None:
            font[0] = int(m.group(1))
            return m.group(0)
        return rtf_hex(m.group(2), fonts.get(font[0], codec))
    return re.sub(r"\\f(\d+)(?![0-9])|((?:\\'[0-9a-fA-F]{2})+)", sub, body)


def points(size_ft, family):
    """The size in points Revit prints a text type of `size_ft` at, to the half point."""
    return round(size_ft * 864 / CAP_HEIGHTS.get((family or "").lower(), CAP_HEIGHT) * 2) / 2


def rtf_to_text(rtf: str):
    """Plain text and the first \\fs size (points) of a RichEdit RTF block."""
    m = re.search(r"\\fs(\d+)", rtf)
    size = int(m.group(1)) / 2 if m else 9.0
    body = rtf[rtf.find("\\pard"):] if "\\pard" in rtf else rtf
    body = re.sub(r"\\par[d]?\b ?", lambda m_: "\n" if m_.group(0).startswith("\\par") and not m_.group(0).startswith("\\pard") else "", body)
    body = body.replace("\\_", "-").replace("\\~", "\u00a0").replace("\\-", "")
    body = _decode_hex(body, rtf)
    body = re.sub(r"\\u(-?\d+)\??", lambda m_: chr(int(m_.group(1)) % 65536), body)
    from .titleblock import RTF_CHARS
    body = re.sub(r"\\([a-z]+) ?", lambda m_: RTF_CHARS.get(m_.group(1), "\n" if m_.group(1) == "line" else m_.group(0)), body)
    body = re.sub(r"\\[a-zA-Z]+-?\d* ?", "", body)
    body = body.replace("{", "").replace("}", "").replace("\r", "")
    return "\n".join(line.strip() for line in body.strip("\n").split("\n")).strip(), size


def _styled(line, bold, italic, underlined):
    """A line (titleblock.rtf_lines) in its text type's Bold, Italic and Underline besides its own:
    an MEP model's notes of a bold type, their RTF without a \\b, print bold."""
    text, b, i, indent, first, runs, under = line
    if runs:
        runs = [(t, rb or bold, ri or italic) for t, rb, ri in runs]
        if len({r[1:] for r in runs}) == 1:
            runs = None
    return text, b or bold, i or italic, indent, first, runs, under or underlined


def _text_boxes(path):
    """{text type id: (opaque, border)}, TextNote's of its notes: m_background 0 is Opaque; the
    border (m_textBoxVisibility) stands m_leaderOffsetSheet off the box, in the type's own line
    weight (an MEP model's notes laid out as a table: 1.417 points, pen 1, as Revit's print)."""
    from ..core import objgraph
    from ..model import pens
    out = {}
    for eid, g in objgraph.elements(path, ("TextNoteAttributes",)):
        f = g.objects[0].fields
        attr = f.get("m_lineAndTextAttr") or {}
        border = None
        if f.get("m_textBoxVisibility"):
            pen = pens.category_pens(path).get(objgraph.ref(attr.get("m_categoryId")), {}).get(pens.PROJECTION, 1)
            border = ((f.get("m_leaderOffsetSheet") or 0.0) * 864, pens.annotation_width_pt(path, pen) or pens.MIN_PT)
        out[eid] = (attr.get("m_background") == 0, border)
    return out


def _text_notes(rf, path):
    """Every TextNote."""
    from ..core import objgraph
    from . import titleblock as _tb
    fonts = TYPE_FONTS(rf, path)
    widths = _tb.width_factors(path)
    colours = _tb.type_colours(path)
    styles = {}  # {text type id: its Bold, Italic, Underline}, where any is set
    for eid, g in objgraph.elements(path, ("TextNoteAttributes",)):
        attr = g.objects[0].fields.get("m_lineAndTextAttr") or {}
        style = tuple(bool(attr.get(k)) for k in ("m_bBold", "m_bItalic", "m_bUnderline"))
        if any(style):
            styles[eid] = style
    boxes = _text_boxes(path)
    out = []
    for eid, g in objgraph.elements(path, ("TextNote",)):
        f = g.objects[0].fields
        j = g.target(0, f.get("m_oSavedRtfData"))
        runs = f.get("m_arrTextFragments")
        if (j is None and not runs) or not f.get("m_orig"):
            continue
        rtf = bytes(g.objects[j].fields.get("m_arrRtfStream", [])).decode("cp1252", "replace") if j is not None else ""
        kept = _tb.fragment_lines(runs) if j is None else None  # before Revit 2017
        text, size = rtf_to_text(rtf) if kept is None else ("\n".join(line[0].strip() for line in kept), 9.0)
        align = _tb.alignment(f.get("m_flags", 0))
        # Revit sizes a note by its type (the RTF's \fs can be stale: M101's "Electrical
        # Transformer Pad" says 25 pt, its type 10352 is 3/32" and prints 9.5 pt); the type's size
        # is the cap height (points)
        typed = fonts.get(objgraph.ref(f.get("m_attrId")))
        if typed:
            size = points(typed[1], typed[0])
        note = TextNote(eid, objgraph.ref(f.get("m_ownerDBViewId")), tuple(f["m_orig"]), text.rstrip("\x00").strip(), size,
                        f.get("m_lineWidth"), align, f.get("m_flags", 0x2240) & 0xFFFF)
        note.family = _tb.rtf_family(rtf) if kept is None or not typed else typed[0] or "Arial"
        note.lines = _tb.rtf_lines(rtf)[0] if kept is None else kept
        stop = re.search(r"\\deftab(\d+)", rtf)
        if stop and int(stop[1]):
            note.tab = int(stop[1])
        style = styles.get(objgraph.ref(f.get("m_attrId")))
        if style:
            note.lines = [_styled(line, *style) for line in note.lines]
        note.base = tuple(f.get("m_baseVec") or (1.0, 0.0, 0.0))
        note.width_factor = widths.get(objgraph.ref(f.get("m_attrId")), 1.0)
        note.colour = colours.get(objgraph.ref(f.get("m_attrId")))
        note.whole = bool(f.get("m_bNoWrapping"))
        note.opaque, note.border = boxes.get(objgraph.ref(f.get("m_attrId")), (False, None))
        note.leaders = []
        for ptr in f.get("m_leaders", []):
            k = g.target(0, ptr)
            if k is not None:
                lf = g.objects[k].fields
                note.leaders.append((tuple(lf["m_end"]), tuple(lf["m_elbow"]), tuple(lf["m_anchor"])))
        out.append(note)
    return out


text_notes = _disk("text_notes", _text_notes)


ALL_MODEL_MARK = -1001203  # Autodesk BuiltInParameter
RBS_SIZE = -1114240  # a duct's Size ("8\"ø"), the label of Snowdon's duct tag 162121
TRAY_WIDTH, TRAY_HEIGHT = -1140122, -1140121  # a cable tray's
LEADER_ARROWHEAD = -1006315  # a tag type's: its LeaderStyle
RBS_DIAMETER = -1114103  # a round duct's diameter ("6\""), the flex-duct tag 313476's label


@dataclass
class LeaderEnd:
    """A LeaderStyle: what a leader ends in, `size` and `angle` in paper feet and radians."""
    kind: int  # m_tickType: 7 a heavy end, 8 an arrow
    size: float = 0.0
    angle: float = 0.0
    filled: bool = False


@dataclass
class Tag:
    element_id: int
    owner_view: int
    head: tuple  # model feet: the label's centre
    tagged: int | None
    text: str | None = None
    angle: float = 0.0  # degrees, counter-clockwise in view coordinates (set when placed)
    leader: tuple | None = None  # (elbow, end) model points, when the leader is enabled
    end: LeaderEnd | None = None  # what its leader ends in, its type's
    attached: bool = False  # its leader ends on what it tags (m_endOffset 0): on its centreline,
    linked: tuple | None = None  # (RvtLinkInstance id, element id in its file) of a linked model's element
    axis: tuple | None = None  # its (end, end), model feet, where it is a duct, pipe or tray
    outlined: bool = False  # or, a family instance's, at the outline met on the way to its origin
    level: bool = True  # drawn horizontal (TagOrientationCell.m_orientation 0)
    symbol_id: int | None = None  # IndependentTag.m_symbolId: the tag family type
    values: dict | None = None  # {BuiltInParameter id: text} of the tagged element
    graphics: tuple | None = None  # its type's family's curves and labels (roomtags._graphics), of
    category: int | None = None  # that BuiltInCategory: a tag labelled by `values` alone (_labelled)


def string_params(rf, path, element_ids, param):
    """{element id: value} of a string parameter (ParamValueSetAString) of the given elements
    (Snowdon's Mark: -1001203)."""
    from ..core import objgraph
    bodies = objgraph.channel_bodies(path, 102)
    dec = objgraph.decoder(path)
    out = {}
    for eid in element_ids:
        if eid not in bodies:
            continue
        try:
            g = dec.graph(bodies[eid])
        except Exception:  # a record the decoder cannot read: no value
            continue
        for o in g.objects:
            if o.name == "ParamValueSetAString":
                for e in o.fields.get("m_paramSet", []):
                    if e["m_paramId"]["m_id"]["m_id64"] == param and isinstance(e.get("m_value"), str) and e["m_value"]:
                        out[eid] = e["m_value"]
    return out


def mep_sizes(path, classes=("RbsDuctCurve", "RbsFlexDuctCurve")):
    """{element id: (width or diameter, height, round)} of ducts and flex ducts, or the given
    RbsCurve classes (m_dWidthOrDiameter, m_dHeight; round where the type's profile is round:
    width = height)."""
    from ..core import objgraph
    out = {}
    for eid, g in objgraph.elements(path, classes):
        f = g.objects[0].fields
        w, h = f.get("m_dWidthOrDiameter"), f.get("m_dHeight")
        if w:
            out[eid] = (w, h, g.objects[0].name == "RbsFlexDuctCurve" or not h or abs(w - h) < 1e-9)
    return out


def _tags(rf, path):
    """IndependentTags: owner view, head, tagged element, leader, tag type. Text: a duct's size,
    an element's Mark."""
    from ..core import objgraph
    out = []
    for eid, g in objgraph.elements(path, ("IndependentTag",)):
        f = g.objects[0].fields
        orient = next((o.fields for o in g.objects if o.name == "TagOrientationCell"), None)
        ref = next((o.fields for o in g.objects if o.name in ("TagReferenceWithLeader", "TaggedElem")), None)
        if orient is not None and ref is not None:
            head = tuple(orient["m_headLocation"])
            # TagReferenceWithLeader from Revit 2025; TaggedElem (m_taggedId) in 2022 to 2024
            item = ref["m_referenceIdKey"]["m_hostOrLinkElemId"] if "m_referenceIdKey" in ref else ref["m_taggedId"]
            on = ref["m_isLeaderEnabled"] if "m_isLeaderEnabled" in ref else f.get("m_leader")  # the tag's own in 2022
            leader = on and (ref["m_elbowOffset"]["m_xyz"], ref["m_endOffset"]["m_xyz"])
        elif "m_absHeadPos" in f:  # before: the tag's own fields
            head = tuple(f["m_absHeadPos"])
            item = f["m_taggedElementId"]
            leader = f.get("m_leader") and (f["m_elbowOffset"], f["m_endOffset"])
        else:
            continue
        tagged = objgraph.ref(item["m_linkInstOrHostId"])
        tag = Tag(eid, objgraph.ref(f.get("m_ownerDBViewId")), head, tagged, symbol_id=objgraph.ref(f.get("m_symbolId")))
        in_link = objgraph.ref(item.get("m_linkRef"))
        if tagged is not None and in_link is not None:
            tag.linked = (tagged, in_link)  # told in tags(), from the link's file
        tag.level = not (orient or f).get("m_orientation") and not (orient or f).get("m_rotationAngle")
        if leader:
            el, en = leader
            # plan offsets only: the third component is not a height (181.0 on tag 1490313)
            tag.leader = ((head[0] + el[0], head[1] + el[1], head[2]), (head[0] + en[0], head[1] + en[1], head[2]))
            tag.attached = not any(abs(x) > 1e-9 for x in en)
        out.append(tag)
    sizes = mep_sizes(path)
    marks = string_params(rf, path, {t.tagged for t in out if t.tagged is not None and t.tagged not in sizes and not t.linked}, ALL_MODEL_MARK)
    size = _sizer(path)
    for t in out:
        t.values = {}
        if not t.linked:
            _named(t, sizes.get(t.tagged), marks.get(t.tagged), size)
    trays = {e: {TRAY_WIDTH: size(w, "electrical:cableTraySize"), TRAY_HEIGHT: size(h or 0.0, "electrical:cableTraySize")}
             for e, (w, h, _round) in mep_sizes(path, ("CableTray",)).items()}
    _labelled(path, [t for t in out if t.text is None and t.tagged is not None and not t.linked and t.symbol_id is not None], trays)
    _leaders(path, [t for t in out if t.leader])
    return out


def _sizer(path):
    """size(feet, spec): a size's text in the project's units for it, a duct's by default."""
    formats = units.project_formats(str(path))
    return lambda v, spec="hvac:ductSize": units.format_number(v, formats.get(f"autodesk.spec.aec.{spec}") or ("inches", "inchDoubleQuote", 0.01), True)


def _named(t, sized, mark, size):
    """A tag's text and values: a duct's size (mep_sizes' `sized`), another element's Mark."""
    if sized:
        w, h, rnd = sized
        t.text = f"{size(w)}ø" if rnd else f"{size(w)}x{size(h)}"
        t.values = {RBS_SIZE: t.text, RBS_DIAMETER: size(w)}
    elif mark is not None:
        t.text = mark
        t.values = {ALL_MODEL_MARK: t.text}


def tags(rf, path):
    """The model's tags (_tags); those of linked models' elements told what they tag from the
    links' files, each read when its own file changes."""
    out = _disk_tags(rf, path)
    if not any(t.linked for t in out):
        return out
    import hashlib

    from ..core import diskcache
    from ..geometry import links
    size, out = _sizer(path), [dataclasses.replace(t) for t in out]
    for link in links.read(rf, path):
        mine = [t for t in out if t.linked and t.linked[0] == link.instance_id]
        if not mine or link.path is None:
            continue
        lp, ids = str(link.path), sorted({t.linked[1] for t in mine})
        key = hashlib.sha1(repr(ids).encode()).hexdigest()[:8]
        sizes, marks, lines = diskcache.cached(lp, f"tagged_{key}", MODULES, lambda: _tagged(lp, ids))  # noqa: B023
        place = lambda p: tuple(o + sum(c * a[k] for c, a in zip(p, link.axes)) for k, o in enumerate(link.origin))  # noqa: B023
        for t in mine:
            _named(t, sizes.get(t.linked[1]), marks.get(t.linked[1]), size)
            line = lines.get(t.linked[1])
            if line is not None:
                line = tuple(map(place, line))
                t.axis = line if line[0] != line[1] else None
            _attach(t, line)
    for t in out:
        if t.linked and not t.text:
            t.leader = None
    return out


def _tagged(path, ids):
    """({id: mep_sizes' size}, {id: Mark}, {id: _centreline}) of a linked model's elements `ids`."""
    from ..core import container, objgraph
    bodies, dec = objgraph.channel_bodies(path, 102), objgraph.decoder(path)
    sizes = {e: s for e, s in mep_sizes(path).items() if e in ids}
    marks = string_params(container.RevitFile(path), path, set(ids) - set(sizes), ALL_MODEL_MARK)
    lines = {e: line for e in ids if e in bodies and (g := dec.graph(bodies[e])) is not None and (line := _centreline(g)) is not None}
    return sizes, marks, lines


def _attach(t, line):
    """An attached leader's end, on the (end, end) `line` of what it tags; without one no leader."""
    if t.leader and t.attached:
        t.leader = (t.leader[0], (*nearest(t.leader[0], *line), t.head[2])) if line is not None else None
        t.outlined = line is not None and line[0] == line[1]


def nearest(p, a, b):
    """The point of the segment a-b nearest to p, in plan."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    u = min(1.0, max(0.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n)) if n else 0.0
    return a[0] + u * dx, a[1] + u * dy


def _leaders(path, tags):
    """The leaders' ends: what they end in, and an attached one's point on what it tags. Of a duct,
    pipe or tray that is its centreline's nearest to the elbow (Snowdon's M201 and M102: a straight
    leader, one with a corner, and one to the end of a duct); of a family instance its origin."""
    from ..core import objgraph
    bodies, dec = objgraph.channel_bodies(path, 102), objgraph.decoder(path)
    ends, curves = {None: None}, {}
    for t in tags:
        if t.symbol_id not in ends:
            ends[t.symbol_id] = _leader_end(dec, bodies, t.symbol_id)
        t.end = ends[t.symbol_id]
        if not t.attached or t.linked:
            continue
        if t.tagged not in curves:
            g = dec.graph(bodies[t.tagged]) if t.tagged in bodies else None
            curves[t.tagged] = _centreline(g) if g is not None else None
        _attach(t, curves[t.tagged])


def _centreline(g):
    """(end, end) of a duct's, pipe's or tray's line; a family instance's origin twice."""
    for o in g.objects:
        f = o.fields
        if o.name == "GLine" and g.objects[0].name in CURVES:
            return tuple(tuple(c + s * d for c, d in zip(f["m_origin"], f["m_dirVec"])) for s in f["m_endParams"])
        if o.name == "InstanceInfo" and g.objects[0].name == "FamilyInstance":
            return (tuple(f["m_Trf"]["m_or"]),) * 2
    return None


CURVES = ("RbsDuctCurve", "RbsPipeCurve", "CableTray", "RbsConduitCurve")


def _leader_end(dec, bodies, symbol):
    from ..core import objgraph
    from .dimensions import TICK_ANGLE, TICK_SIZE, _doubles
    g = dec.graph(bodies[symbol]) if symbol in bodies else None
    for o in g.objects if g is not None else ():
        for e in (o.fields.get("m_paramSet") or []) if o.name == "ParamValueSetElementId" else ():
            style = objgraph.ref(e["m_value"]) if e["m_paramId"]["m_id"]["m_id64"] == LEADER_ARROWHEAD else None
            if style in bodies:
                s = dec.graph(bodies[style])
                f, q = s.objects[0].fields, _doubles(s)
                return LeaderEnd(f.get("m_tickType"), q.get(TICK_SIZE, 0.0), q.get(TICK_ANGLE, 0.0), bool(f.get("m_arrowFilled")))
    return None


def _labelled(path, tags, sizes):
    """The tags that have neither a size nor a Mark: what their type's labels name, from the tagged
    element and its type (filters.texts) and `sizes` ({element id: {parameter id: text}}), such as a luminaire's Type Mark: an MEP model's 214
    lighting tags, "L1" on 152, "S1" on 46 and "L2" on 16, as Revit prints them. A tag one of
    whose labels names a parameter that is not read (a pipe's system abbreviation) is left without:
    part of its label would read as all of it. So is one that is not horizontal: none to
    compare with."""
    from ..core import objgraph
    from ..model import filters
    from . import families, roomtags
    if not tags:
        return
    docs, recs = families.documents(path), families.records(path)
    graphics = {s: roomtags._graphics(path, docs, recs, s) for s in {t.symbol_id for t in tags}}
    names = {s: {p.param for _t, parts in g[1] for p in parts} for s, g in graphics.items() if g is not None}
    values = filters.texts(path, frozenset().union(*names.values()), sorted({t.tagged for t in tags}))
    values = {t.tagged: {**values.get(t.tagged, {}), **sizes.get(t.tagged, {})} for t in tags}
    known = {p for v in values.values() for p in v}  # the parameters that are texts: empty where not stored
    for t in tags:
        if names.get(t.symbol_id) and names[t.symbol_id] <= known and t.level:
            t.values, t.graphics = values.get(t.tagged, {}), graphics[t.symbol_id]
            t.category = families.element_id(recs.fields(objgraph.ref(recs.fields(t.symbol_id).get("m_familyId"))).get("m_categoryId"))


_disk_tags = _disk("tags", _tags)


@dataclass
class DetailCurve:
    element_id: int
    owner_view: int
    points: list  # model points along the curve (2 for a line, sampled for an arc)
    style: int | None = None  # its line style: the curve's m_GInfo.m_categoryId, a GStyleElem


def curve_object(g):
    """A CurveElem graph's curve: the GLine, GArc or GEllipse its CurveElemDriver's m_pCrv points
    to. Else the first of them that has a length: an arc's record holds a GLine too, of no
    length at its centre (m_endParams 0, 0), before its GArc. A detail spline's driver holds the
    line between its ends, and its MultilineData the spline drawn (GNurbSpline)."""
    for i, o in enumerate(g.objects):
        j = g.target(i, o.fields["m_oCrv"]) if o.name == "MultilineData" and o.fields.get("m_oCrv") is not None else None
        if j is not None and g.objects[j].name == "GNurbSpline":
            return g.objects[j]
    drv = next((i for i, o in enumerate(g.objects) if o.name == "CurveElemDriver"), None)
    j = g.target(drv, g.objects[drv].fields.get("m_pCrv")) if drv is not None and g.objects[drv].fields.get("m_pCrv") is not None else None
    if j is not None and g.objects[j].name in ("GLine", "GArc", "GEllipse"):
        return g.objects[j]
    curves = [o for o in g.objects if o.name in ("GLine", "GArc", "GEllipse")]
    real = [o for o in curves if not (o.name == "GLine" and len(set(o.fields.get("m_endParams") or ())) == 1)]
    return (real or curves or [None])[0]


def curve_style(g, curve):
    """The line style (a GStyleElem) of a CurveElem graph's `curve`: what its m_GInfo names, else what
    the element does (m_categoryId). Where both are set they are one, on all 35,759 curves of three
    models; 657 others name it on the element alone (an MEP model's orange busbars, which had
    printed as thin black lines)."""
    from ..core import objgraph
    style = objgraph.ref((curve.fields.get("m_GInfo") or {}).get("m_categoryId"))
    return objgraph.ref(g.objects[0].fields.get("m_categoryId")) if style is None else style


def _detail_curves(rf, path):
    """CurveElem records (detail and model lines): m_ownerDBViewId and the curve its
    m_pCurveDriver holds (curve_object, in the record's graph), and its line
    style (curve_style)."""
    from ..core import objgraph
    from . import savedgraphics
    out = []
    for eid, g in objgraph.elements(path, ("CurveElem",)):
        curve = curve_object(g)
        if curve is None:
            continue
        pts = savedgraphics._curve_points(curve.name, curve.fields)
        if pts is None:
            continue
        owner = objgraph.ref(g.objects[0].fields.get("m_ownerDBViewId"))
        style = curve_style(g, curve)
        out.append(DetailCurve(eid, owner if owner is not None else 2**64 - 1, [tuple(float(x) for x in q) for q in pts],
                               style))
    return out


detail_curves = _disk("detail_curves", _detail_curves)


def _font_families(rf, path):
    """The font families the file's texts name, sorted: its text and label types' (FontElem
    m_name, titleblock.text_types), its text notes' (their RTF's \\fonttbl) and, in its loaded
    families' documents, their types' and their notes' and labels' (a title block's)."""
    from . import dimensions, families
    from . import titleblock as _tb
    names = {font[0] for font in _tb.text_types(path).values() if font[0]}
    names |= {n.family for n in text_notes(rf, path) if n.family}
    names |= {d.style.family for d in dimensions.read(rf, path) if d.texts}
    recs = families.records(path)
    in_documents = {eid for bodies in recs.docs.values() for eid in bodies}
    for eid in recs.of(("FontElem", "TextNote", "TagNote"), in_documents):
        g = recs.graph(eid)
        for o in g.objects if g is not None else ():
            if o.name == "Font" and o.fields.get("m_name"):
                names.add(o.fields["m_name"])
            elif o.name == "RtfData":
                names.add(_tb.rtf_family(bytes(o.fields.get("m_arrRtfStream", b"")).decode("cp1252", "replace"), ""))
    return sorted({n.strip() for n in names if n.strip()}, key=str.lower)


@functools.cache
def font_families(rf, path):
    from ..core import diskcache
    return diskcache.cached(path, "font_families", MODULES + ("families", "dimensions"), lambda: _font_families(rf, path))


font_families.__doc__ = _font_families.__doc__
