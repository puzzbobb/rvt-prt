"""Schedules placed on sheets: the Sheet Index (M000), the title block's revision table, and other
schedules, decoded from the object graph.

Decoded:
- DBViewSchedule:
  - m_viewName: schedule name;
  - ScheduleSchema: category id, sort fields (ScheduleSortField), fields (ScheduleField: heading, width, hidden, param),
    filters (ScheduleFilter: field id, filter type, value), grand totals.
  - ScheduleSegmentRec: fixed height (e.g. revision schedule).
  - TableCellStyle: font name, text size, bold flag, horizontal and vertical alignments.
  - Text types (m_bodyTextTypeId, m_headerTextTypeId, m_titleTextTypeId) resolved against FontElem objects.
- ProjectRevision: m_description, m_issuedBy, m_issuedTo, m_date, m_numberStr.
- ScheduleInstance: m_ownerDBViewId, origin_XYZ, m_scheduleId.
"""
import functools
import math
import re
from dataclasses import dataclass, field

from ..core import objgraph


@dataclass
class Field:
    name: str
    param: int  # BuiltInParameter (or a parameter element id)
    width: float  # feet
    hidden: bool = False
    field_id: int | None = None  # ScheduleFieldId, as sort fields and filters name it
    number_format: tuple | None = None  # (unit, symbol, accuracy) its numbers print in (units.format_number)
    total: bool = False  # "Calculate totals" (m_displayType 1): summed in footers and the grand total


@dataclass
class SortField:
    field_id: int
    flags: int  # m_groupingFlags: 0x02 header, 0x04 footer, 0x10 blank line, 0x20 footer title, 0x40 footer count
    descending: bool = False


@dataclass
class CellStyle:
    font: str
    size_px: float  # m_textSize, 1/96 in (12 = 1/8")
    bold: bool = False
    halign: int = 0  # m_horizontalAlignment: 0 left, 1 centre, 2 right
    width_factor: float = 1.0  # the schedule's text type's (titleblock.width_factors): its text squeezed to it

    @property
    def size_pt(self):
        """As Revit prints it: px × 25/24, to the half point up (12 → 12.5, 18 → 19, 9 → 9.5,
        18.9 → 20)."""
        return math.ceil(self.size_px * 25 / 24 * 2 - 1e-6) / 2


@dataclass
class Schedule:
    schedule_id: int
    name: str
    columns: list  # [(header, width ft)]
    fixed_height: float | None = None  # feet
    hidden: list = field(default_factory=list)  # hidden field names (sort / group keys)
    fields: list = field(default_factory=list)  # [Field], in record order
    sort: list = field(default_factory=list)  # [SortField]
    filters: list = field(default_factory=list)  # [(field id, filter type, value)]
    grand_total: tuple = (False, False, False, False)  # shown, title, count, totals
    category: int | None = None  # BuiltInCategory
    text_types: tuple = ()  # (body, header, title) TextNoteAttributes ids
    title_style: CellStyle | None = None
    header_styles: list = field(default_factory=list)  # [CellStyle] per visible column
    body_styles: list = field(default_factory=list)  # [CellStyle] per visible column
    title_height: float | None = None  # feet: the title row's stored height, its least (TableRowData m_dHeight)
    grid_style: int | None = None  # the body grid's line style (ScheduleSchema m_bodyGridCategoryId)
    outline_style: int | None = None  # the outline's (m_outlineGridCategoryId: Snowdon's Sheet Index, Wide Lines)
    top_down: bool = True  # m_bBuildScheduleTopDown: else its header at the foot, its rows above it
    show_headers: bool = True  # m_showHeaders
    show_outline: bool = True  # m_showOutline: else its outline is drawn as its grid
    title: str | None = None  # a revision schedule's printed title (m_altScheduleTitle, where m_showTitle)
    spacer: bool = False  # m_showInitialSpacer ("Blank row before data"): an empty row between its header and its rows
    show_title: bool = True  # m_showTitle


@dataclass
class ScheduleOnSheet:
    instance_id: int
    owner_view: int
    origin: tuple  # top-left, sheet feet
    schedule: Schedule
    rows: list = field(default_factory=list)  # [[cell text]]
    table: list | None = None  # [(kind, cells)] for element schedules (table_rows)


def _cat_id(v):
    if not isinstance(v, dict):
        return None
    return v.get("m_id", {}).get("m_id64") if isinstance(v.get("m_id"), dict) else v.get("m_id64")


@functools.cache
def text_fonts(rf, path):
    """{text type id: (font name, size ft)} from FontElem."""
    out = {}
    for _eid, g in objgraph.elements(path, ("FontElem",)):
        root = g.objects[0]
        owner = objgraph.ref(root.fields.get("m_ownerId"))
        f_obj = next((o for o in g.objects if o.name == "Font"), None)
        if owner and f_obj:
            out[owner] = (f_obj.fields.get("m_name"), f_obj.fields.get("m_size"))
    return out


def _builtin_id(v):
    """An ElementId field's id, a built-in one (negative) included; None for -1 or absent."""
    x = v.get("m_id", {}).get("m_id64") if isinstance(v, dict) else None
    return x if isinstance(x, int) and x != -1 else None


def definitions(rf, path):
    """All DBViewSchedule definitions decoded from the object graph, kept on disk: every print,
    warm ones too, decoded every schedule view (a large MEP model's 265, 0.8 s of its warm print)."""
    from ..core import diskcache
    return diskcache.cached(path, "schedule_definitions", ITEM_MODULES, lambda: _definitions(rf, path))


def _definitions(rf, path):
    from . import titleblock
    fonts = text_fonts(rf, path)
    factors = titleblock.width_factors(path)
    out = {}
    for eid, g in objgraph.elements(path, ("DBViewSchedule",)):
        root = g.objects[0]
        name = root.fields.get("m_viewName", "")
        schema_idx = next((i for i, o in enumerate(g.objects) if o.name == "ScheduleSchema"), None)
        schema_obj = g.objects[schema_idx] if schema_idx is not None else None
        seg_obj = next((o for o in g.objects if o.name == "ScheduleSegmentRec"), None)
        fixed = seg_obj.fields.get("m_height") if seg_obj else None

        cols = []
        aligns = []  # (heading's, cells') of each column shown
        hidden_names = []
        fields = []
        sort = []
        filters = []
        cat = None
        grand_total = (False, False, False, False)
        text_types = ()

        b_id = objgraph.ref(root.fields.get("m_bodyTextTypeId"))
        h_id = objgraph.ref(root.fields.get("m_headerTextTypeId"))
        t_id = objgraph.ref(root.fields.get("m_titleTextTypeId"))
        if b_id in fonts and h_id in fonts and t_id in fonts:
            text_types = (b_id, h_id, t_id)

        if schema_obj and schema_idx is not None:
            cat = _cat_id(schema_obj.fields.get("m_categoryId"))
            grand_total = (
                bool(schema_obj.fields.get("m_showGrandTotal")),
                bool(schema_obj.fields.get("m_showGrandTotalTitle")),
                bool(schema_obj.fields.get("m_showGrandTotalCount")),
                True,
            )
            for s_ptr in schema_obj.fields.get("m_sortFieldArr", []):
                s_idx = g.target(schema_idx, s_ptr)
                if s_idx is not None:
                    sf = g.objects[s_idx].fields
                    fid = sf.get("m_fieldId", {}).get("m_id")
                    flg = sf.get("m_groupingFlags", 0)
                    desc = sf.get("m_sortOrder", 0) == 1
                    sort.append(SortField(fid, flg, desc))

            for f_ptr in schema_obj.fields.get("m_filterArr", []):
                f_idx = g.target(schema_idx, f_ptr)
                if f_idx is not None:
                    ff = g.objects[f_idx].fields
                    fid = ff.get("m_fieldId", {}).get("m_id")
                    ftype = ff.get("m_filterType", 0)
                    val_dict = ff.get("m_value", {})
                    stype = val_dict.get("m_storageType")
                    if stype == 3:
                        v = val_dict.get("m_str", {}).get("m_str", "")
                    elif stype == 1:
                        v = val_dict.get("m_int")
                    elif stype == 2:
                        v = val_dict.get("m_dbl")
                    else:
                        v = ""
                    filters.append((fid, ftype, v))

            field_objs = []
            for f_ptr in schema_obj.fields.get("m_pFields", []):
                f_idx = g.target(schema_idx, f_ptr)
                if f_idx is not None:
                    field_objs.append(g.objects[f_idx])

            field_id_list = [item.get("m_id") for item in schema_obj.fields.get("m_fieldIds", [])]
            for idx, fo in enumerate(field_objs):
                f_id = field_id_list[idx] if idx < len(field_id_list) else idx
                fld_name = fo.fields.get("m_columnHeading", "")
                fld_width = fo.fields.get("m_columnWidth", 0.0)
                hidden = bool(fo.fields.get("m_hidden"))
                param = _cat_id(fo.fields.get("m_paramElemId")) or 0
                f_item = Field(fld_name, param, fld_width, hidden, f_id, _number_format(path, g, fo, param),
                               fo.fields.get("m_displayType") == 1)
                fields.append(f_item)
                if hidden:
                    hidden_names.append(fld_name)
                else:
                    cols.append((fld_name, fld_width))
                    i = g.objects.index(fo)
                    aligns.append([(g.objects[j].fields.get("m_horizontalAlignment") or 0) if ptr is not None and (j := g.target(i, ptr)) is not None
                                   else default for ptr, default in ((fo.fields.get("m_oHeaderStyle"), 1), (fo.fields.get("m_oStyle"), 0))])

        schema = schema_obj.fields if schema_obj else {}
        if cat != REVISIONS or schema.get("m_bFixedHeight", True) is False:
            fixed = None  # as high as its rows: its stored height is not used

        sched = Schedule(eid, name, cols, fixed, hidden_names, fields, sort, filters, grand_total, cat, text_types)

        if text_types:
            # each column's own alignments (its field's m_oHeaderStyle, m_oStyle): an MEP model's
            # revision table prints its numbers and dates centred, its descriptions to the left
            font = lambda i, tt=text_types: CellStyle(fonts[tt[i]][0], fonts[tt[i]][1] * 12 * 96)
            sched.title_style = font(2)
            sched.header_styles = [CellStyle(font(1).font, font(1).size_px, False, head) for head, _body in aligns]
            sched.body_styles = [CellStyle(font(0).font, font(0).size_px, False, body) for _head, body in aligns]

        style_objs = [
            (
                CellStyle(
                    o.fields.get("m_fontName"),
                    o.fields.get("m_textSize"),
                    bool(o.fields.get("m_flag", 0) & 4),
                    o.fields.get("m_horizontalAlignment", 0),
                ),
                o.fields.get("m_verticalAlignment", 0),
            )
            for o in g.objects
            if o.name == "TableCellStyle"
        ]
        cells = style_objs[2 * len(fields):]
        ncol = len(cols)
        if ncol:
            for h in range(len(cells) - ncol + 1):
                run = cells[h:h + ncol]
                if all(va == 8 for _c, va in run):
                    sched.header_styles = [c for c, _va in run]
                    if h > 0:
                        sched.title_style = cells[h - 1][0]
                    body_cells = cells[h + ncol:h + 2 * ncol]
                    if len(body_cells) == ncol and all(va == 0 for _c, va in body_cells):
                        sched.body_styles = [c for c, _va in body_cells]
                    break
        # built-in line styles: negative ids, which objgraph.ref reads as none
        sched.grid_style = _builtin_id(schema.get("m_bodyGridCategoryId"))
        sched.outline_style = _builtin_id(schema.get("m_outlineGridCategoryId"))
        if cat == REVISIONS and schema.get("m_showTitle"):
            sched.title = schema.get("m_altScheduleTitle") or None
        sched.show_title = schema.get("m_showTitle", True) is not False
        sched.spacer = bool(schema.get("m_showInitialSpacer"))
        for styles, tid in (([sched.title_style], t_id), (sched.header_styles, h_id), (sched.body_styles, b_id)):
            for style in styles:
                if style is not None:
                    style.width_factor = factors.get(tid, 1.0)
        sched.top_down = schema.get("m_bBuildScheduleTopDown", True) is not False
        sched.show_headers = schema.get("m_showHeaders", True) is not False
        sched.show_outline = schema.get("m_showOutline", True) is not False
        # the title row's height: the header section's (m_index 0) first row (Snowdon's Sheet
        # Index: 0.4167 in, its title printed in a 30 pt row; its body rows store 1/6 in and
        # print taller, at their text's height)
        for i, o in enumerate(g.objects):
            if o.name == "ScheduleSectionData" and o.fields.get("m_index") == 0 and o.fields.get("m_rows"):
                j = g.target(i, o.fields["m_rows"][0])
                if j is not None and g.objects[j].name == "TableRowData":
                    sched.title_height = g.objects[j].fields.get("m_dHeight")
                break
        out[eid] = sched
    return out


def _number_format(path, g, fo, param):
    """A schedule field's number format: its own FormatOptions (m_pFormatOptions), or with
    m_bUseDefault the project's for its parameter's spec (units.project_formats)."""
    from ..model import units
    i = g.objects.index(fo)
    j = g.target(i, fo.fields.get("m_pFormatOptions")) if fo.fields.get("m_pFormatOptions") is not None else None
    own = g.objects[j].fields if j is not None else {}
    if own and not own.get("m_bUseDefault", True):
        return units.format_options(own)
    spec = _param_spec(path, param)
    return units.project_formats(path).get(units.spec_key(spec)) if spec else None


def _param_spec(path, param):
    """A parameter element's spec (ParamDefValue m_specTypeId), or None."""
    body = objgraph.channel_bodies(path, 102).get(param) if param and param > 0 else None
    if body is None:
        return None
    try:
        g = objgraph.decoder(path).graph(body)
    except Exception:
        return None
    return next((o.fields.get("m_specTypeId", {}).get("m_typeId") for o in g.objects if o.name.startswith("ParamDef")), None)


def _disk(name, fn):
    """fn(path), kept on disk with the schedules' items (ITEM_MODULES), so that a warm print
    reads none of the file's records."""
    @functools.cache
    def wrapper(path):
        from ..core import diskcache
        return diskcache.cached(path, name, ITEM_MODULES, lambda: fn(path))
    wrapper.__doc__ = fn.__doc__
    return wrapper


def revisions(rf, path):
    """{revision id: (number, description, date, issued to, issued by)}: ProjectRevision
    m_numberStr, m_description, m_date, m_issuedTo, m_issuedBy."""
    return _revisions(str(path))


def _read_revisions(path):
    return {
        eid: (f.get("m_numberStr", ""), f.get("m_description", ""), f.get("m_date", ""), f.get("m_issuedTo", ""),
              f.get("m_issuedBy", ""))
        for eid, g in objgraph.elements(path, ("ProjectRevision",))
        for f in [g.objects[0].fields]
    }


_revisions = _disk("revisions", _read_revisions)


@functools.cache
def _numbering(path):
    """(per sheet, {revision id: (sequence number, its numbering sequence id, project number)},
    {sequence id: number(k), the k-th number it gives}): AllProjectRevisions m_revisionNumbering
    (1: each sheet numbers its own revisions), ProjectRevision m_sequenceNumber,
    m_revisionNumberingSequenceId and m_numberStr, and each RevisionNumberingSequence's settings:
    Alphanumeric (m_sequence, its values doubled, tripled, ... once used up: "0000" after "08"),
    Numeric (m_startNumber, m_incrementSize, m_minimumDigits), both between m_prefixStr and
    m_suffixStr ("P" and 2 digits: P01)."""
    per_sheet, revs, settings = _numbering_read(path)
    seqs = {}
    for eid, (values, prefix, suffix, a, d, n) in settings.items():
        if values:
            seqs[eid] = lambda k, v=values, px=prefix, sx=suffix: px + v[k % len(v)] * (k // len(v) + 1) + sx
        else:
            seqs[eid] = lambda k, a=a, d=d, n=n, px=prefix, sx=suffix: px + str(a + k * d).zfill(n) + sx
    return per_sheet, revs, seqs


def _read_numbering(path):
    """_numbering's, each sequence's settings as (values, prefix, suffix, start, increment, digits)."""
    per_sheet = any(g.objects[0].fields.get("m_revisionNumbering") == 1
                    for _eid, g in objgraph.elements(path, ("AllProjectRevisions",)))
    revs = {eid: (f.get("m_sequenceNumber", 0), objgraph.ref(f.get("m_revisionNumberingSequenceId")), f.get("m_numberStr", ""))
            for eid, g in objgraph.elements(path, ("ProjectRevision",)) for f in [g.objects[0].fields]}
    seqs = {}
    for eid, g in objgraph.elements(path, ("RevisionNumberingSequence",)):
        st = next((o.fields for o in g.objects[1:] if o.name.endswith("RevisionSettings")), None)
        if st is None:
            continue
        prefix, suffix = st.get("m_prefixStr") or "", st.get("m_suffixStr") or ""
        values = [v.get("m_str", "") for v in st.get("m_sequence", []) if isinstance(v, dict)]
        if values or "m_startNumber" in st:
            seqs[eid] = (values, prefix, suffix, st.get("m_startNumber", 1), st.get("m_incrementSize", 1), st.get("m_minimumDigits", 1))
    return per_sheet, revs, seqs


_numbering_read = _disk("revision_numbering", _read_numbering)


def sheet_revision_numbers(path, ids):
    """{revision id: its number on a sheet showing revisions `ids`}: with per-sheet numbering the
    k-th of the sheet's revisions of its sequence (in sequence order) takes the sequence's k-th
    number; else the project's (m_numberStr)."""
    per_sheet, revs, seqs = _numbering(str(path))
    ids = [r for r in ids if r in revs]
    if not per_sheet:
        return {r: revs[r][2] for r in ids}
    out = {}
    for r in sorted(ids, key=lambda r: revs[r][0]):
        seq = revs[r][1]
        if seq not in seqs:
            out[r] = revs[r][2]
            continue
        k = sum(1 for q in out if revs[q][1] == seq)
        out[r] = seqs[seq](k)
    return out


def _read_instances(path):
    """[(instance id, owner view id, (x, y) top-left sheet feet, schedule id)]: ScheduleInstance
    m_ownerDBViewId, origin_XYZ, m_scheduleId."""
    out = []
    for eid, g in objgraph.elements(path, ("ScheduleInstance",)):
        f = g.objects[0].fields
        xyz = (f.get("origin_XYZ") or {}).get("m_xyz")
        if xyz:
            out.append((eid, objgraph.ref(f.get("m_ownerDBViewId")), (xyz[0], xyz[1]), objgraph.ref(f.get("m_scheduleId"))))
    return out


_instances = _disk("schedule_instances", _read_instances)


def on_sheets(rf, path, sheets, elevations=None):
    """Every schedule instance with its rows, attached to sheets by owner view."""
    defs = definitions(rf, path)
    revs = revisions(rf, path)
    from ..model import views
    sheet_revs = {v.sheet["number"]: [r for r in v.revisions if r in revs] for v in views.read(rf, path) if v.sheet}
    listed = [s for s in sheets if s.scheduled]  # "Appears In Sheet List"
    out = []
    for eid, owner, origin, sid in _instances(path):
        sched = defs.get(sid) if sid is not None else None
        if sched is None:
            continue
        out.append(ScheduleOnSheet(eid, owner, origin, sched))

    for so in out:
        cat = so.schedule.category
        params = [f.param for f in so.schedule.fields if not f.hidden]  # the shown columns, in order
        if cat in (MEP_SPACES, MECHANICAL_EQUIPMENT):
            so.table = table_rows(so.schedule, items(rf, path, so.schedule, elevations or {}))
            continue
        if cat == REVISIONS:
            sheet = next((s for s in sheets if s.view_id == so.owner_view), None)
            ids = sheet_revs.get(sheet.number, []) if sheet else []
            numbers = sheet_revision_numbers(path, ids)
            field = lambda r, k: numbers.get(r, revs[r][0]) if k == 0 else revs[r][k]
            so.rows = [[field(r, REVISION_FIELDS[p]) if p in REVISION_FIELDS else "" for p in params] for r in ids]
        elif cat == SHEETS:
            so.rows = [cells for _kind, cells in table_rows(so.schedule, [_sheet_item(s) for s in listed])]
        else:
            rows = family_items(path, cat)
            if rows:
                so.table = table_rows(so.schedule, rows)
    return out


def _sheet_item(sheet):
    """A sheet as a sheet list's element (table_rows): its number, name and own parameters."""
    item = {pid: (str(v), v if isinstance(v, (int, float)) else str(v), None) for pid, v in sheet.custom.items() if v is not None}
    item[SHEET_NUMBER] = (sheet.number, sheet.number, None)
    item[SHEET_NAME] = (sheet.name, sheet.name, None)
    return item


@dataclass
class Table:
    """A schedule as data, its cells as printed: the schedule's name, the sheets it is placed on
    with these rows (a revision schedule's differ by sheet), its column headings and rows."""
    name: str
    sheets: list  # sheet numbers
    columns: list  # [heading]
    rows: list  # [[cell text]]: its rows, group headers and footers and grand total; blank rows left out
    kinds: list  # per row: "row", or "header", "footer", "total" (table_rows)


def tables(placed, sheets):
    """[Table] of the schedules `placed` (on_sheets) with rows: one per schedule and distinct
    rows, by name then first sheet number."""
    number = {s.view_id: s.number for s in sheets}
    found = {}
    for so in placed:
        kept = [(kind, list(r)) for kind, r in (so.table if so.table is not None else [("row", r) for r in so.rows])
                if any(str(c).strip() for c in r)]
        if not kept:
            continue
        key = (so.schedule.schedule_id, tuple((kind, tuple(r)) for kind, r in kept))
        if key not in found:
            found[key] = Table(so.schedule.name, [], [h for h, _w in so.schedule.columns], [r for _k, r in kept],
                               [k for k, _r in kept])
        sheet = number.get(so.owner_view)
        if sheet is not None and sheet not in found[key].sheets:
            found[key].sheets.append(sheet)
    for t in found.values():
        t.sheets.sort()
    return sorted(found.values(), key=lambda t: (t.name, t.sheets))


def family_items(path, category):
    """The schedule items of a category of family instances (a schedule of generic annotations,
    say): [{param: (text, sort key, number or None)}], each instance's family parameters, shared
    ones included, by parameter id (FamilyParams m_params: its type's, then its type variant's,
    then its own; m_str for text), and its family and type names. The last to hold a parameter
    gives its value, an empty one too: 12 symbols of an MEP model's cable schedules hold no device,
    cores or 0 A of their own where their variant names a breaker of 800 A, and Revit prints
    them blank and "0 A"."""
    from ..core import diskcache
    return diskcache.cached(path, f"schedule_family_items_{-category}", ITEM_MODULES + ("families",),
                            lambda: _family_items(path, category))


def _family_items(path, category):
    from . import families
    recs = families.records(path)
    docs = families.documents(path)
    out = []
    for iid in recs.of(("FamilyInstance",), recs.project):
        fam = families.instance_family(recs, iid)
        if fam not in docs or docs[fam].category != category:
            continue
        g = recs.graph(iid)
        info = next((o for o in g.objects if o.name == "InstanceInfo"), None) if g is not None else None
        master = objgraph.ref(g.objects[0].fields.get("m_masterSymbolId")) if g is not None else None
        variant = objgraph.ref(info.fields.get("m_symbolId")) if info is not None else None
        row = {ELEM_FAMILY_PARAM: (docs[fam].name, docs[fam].name, None)}
        sym = recs.graph(master) if master is not None else None
        name = next((o.fields.get("m_name") for o in sym.objects if o.name == "SymbolInfo"), "") if sym else ""
        row[ELEM_TYPE_PARAM] = (name, name, None)
        for gg in (sym, recs.graph(variant) if variant is not None else None, g):
            for o in gg.objects if gg is not None else ():
                if o.name != "FamilyParams":
                    continue
                for e in o.fields.get("m_params", []):
                    pid = objgraph.ref(e.get("m_paramId"))
                    if pid is None:
                        continue
                    text = e.get("m_str") or ""
                    number = None if text else e.get("m_value") or 0.0
                    row[pid] = (text, text or number, number)
        out.append(row)
    return out


MEP_SPACES = -2003600
REVISIONS = -2006070  # a revision schedule (on a title block)
SHEETS = -2003100  # a sheet list
# REVISION_NUM, _DESCRIPTION, _DATE, _ISSUED_TO, _ISSUED_BY -> revisions() (a "Chk." column's
# -1011955 shows m_issuedBy)
REVISION_FIELDS = {-1011951: 0, -1011952: 1, -1011953: 2, -1011954: 3, -1011955: 4}
SHEET_NUMBER, SHEET_NAME = -1007401, -1007400
MECHANICAL_EQUIPMENT = -2001140
ALL_MODEL_MARK = -1001203
ELEM_FAMILY_PARAM = -1002051
ELEM_TYPE_PARAM = -1002050
FAMILY_LEVEL_PARAM = -1002062

FILTERS = {
    2: lambda v, x: v == x,
    3: lambda v, x: v != x,
    8: lambda v, x: x in v,
    9: lambda v, x: x not in v,
    10: lambda v, x: v.startswith(x),
    11: lambda v, x: not v.startswith(x),
    12: lambda v, x: v.endswith(x),
    13: lambda v, x: not v.endswith(x),
}


ITEM_MODULES = ("schedules", "titleblock", "spaces", "annotations", "objgraph", "registry", "container")


def items(rf, path, sched, elevations):
    """The schedule's elements as [{param: (text, sort key, number or None)}], disk-cached per
    category (all they depend on of the schedule) and storey elevations."""
    import hashlib

    from ..core import diskcache
    levels = hashlib.sha1(repr(sorted(elevations.items())).encode()).hexdigest()[:10]
    return diskcache.cached(path, f"schedule_items_{-sched.category}_{levels}", ITEM_MODULES,
                            lambda: _items(rf, path, sched, elevations))


def _items(rf, path, sched, elevations):
    from ..model import spaces as sp
    names = sp.level_names(rf, path)
    level = lambda lid: (names.get(lid, ""), (elevations.get(names.get(lid), 0.0), names.get(lid, "")), None)
    spaces = sp.read(rf, path, elevations)
    out = []
    if sched.category == MEP_SPACES:
        for s in spaces:
            if s.area is None:
                continue  # unplaced
            out.append({
                sp.ROOM_NUMBER: (s.number, s.number, None),
                sp.ROOM_NAME: (s.name, s.name, None),
                sp.ROOM_AREA: (f"{round(s.area)} SF", s.area, s.area),
                sp.ROOM_LEVEL_ID: level(s.level_id),
            })
    elif sched.category == MECHANICAL_EQUIPMENT:
        from . import annotations
        family_cats = {}
        family_names = {}
        for fid, g in objgraph.elements(path, ("Family",)):
            root = g.objects[0]
            if "m_name" in root.fields:
                family_names[fid] = root.fields["m_name"]
            for o in g.objects:
                if "m_categoryId" in o.fields:
                    cid = o.fields["m_categoryId"].get("m_id", {}).get("m_id64")
                    family_cats[fid] = cid
                    break

        sym_family = {}
        sym_names = {}
        for sid, g in objgraph.elements(path, ("FamilySymbol",)):
            fid = objgraph.ref(g.objects[0].fields.get("m_familyId"))
            if fid:
                sym_family[sid] = fid
            for o in g.objects:
                if o.name == "SymbolInfo" and "m_name" in o.fields:
                    sym_names[sid] = o.fields["m_name"]
                    break

        mech_insts = []
        for eid, g in objgraph.elements(path, ("FamilyInstance",)):
            sid = objgraph.ref(g.objects[0].fields.get("m_masterSymbolId"))
            fid = sym_family.get(sid)
            cat = family_cats.get(fid)
            if cat == MECHANICAL_EQUIPMENT:
                lvl = objgraph.ref(g.objects[0].fields.get("m_assocLevelId"))
                loc = None
                for o in g.objects:
                    if o.name == "InstanceInfo" and "m_Trf" in o.fields:
                        loc = o.fields["m_Trf"].get("m_or")
                        break
                mech_insts.append((eid, lvl, loc, family_names.get(fid, ""), sym_names.get(sid, "")))

        marks = annotations.string_params(rf, path, {eid for eid, *_ in mech_insts}, ALL_MODEL_MARK)
        for eid, lvl, loc, fam, typ in mech_insts:
            s = sp.containing(spaces, loc[0], loc[1], loc[2], lvl) if loc else None
            mark = marks.get(eid, "")
            out.append({
                sp.ROOM_NUMBER: (s.number if s else "", s.number if s else "", None),
                sp.ROOM_NAME: (s.name if s else "", s.name if s else "", None),
                ALL_MODEL_MARK: (mark, mark, None),
                ELEM_FAMILY_PARAM: (fam, fam, None),
                ELEM_TYPE_PARAM: (typ, typ, None),
                FAMILY_LEVEL_PARAM: level(lvl),
            })
    return out


def _sort_key(value):
    """A value's place in a sorted schedule: numbers (a value some elements lack) before texts, and
    the digits in a text by their number: an MEP model's cables M1 to M16 print M1, M2, ... M10 in
    Revit, not M1, M10, M11."""
    if isinstance(value, str):
        return 1, [(0, int(t), "") if t.isdecimal() else (1, 0, t) for t in re.findall(r"\d+|\D+", value)]
    return (0 if isinstance(value, (int, float)) else 2), value


def table_rows(sched, elements):
    """[(kind, cells)] with kind "row", "blank", "header", "footer" or "total", as Revit prints
    them: the filters applied, sorted by the sort fields, grouped by the first when it has a
    header or footer. An empty row comes first where the schedule asks for one (spacer: all three
    of Snowdon's, with and without groups), and one between groups where its sort field does."""
    by_id = {f.field_id: f for f in sched.fields}
    visible = [f for f in sched.fields if not f.hidden]
    for fid, ftype, value in sched.filters:
        f, test = by_id.get(fid), FILTERS.get(ftype)
        if f and test:
            elements = [e for e in elements if test(e.get(f.param, ("",))[0], value)]
    keys = [(by_id[s.field_id].param, s.descending) for s in sched.sort if s.field_id in by_id]
    for param, desc in reversed(keys):
        elements = sorted(elements, key=lambda e: _sort_key(e.get(param, ("", ""))[1]), reverse=desc)
    from ..model import units

    def cell(e, f):
        text, _key, number = (*e.get(f.param, ("", "", None)), None, None)[:3]
        if not text and number is not None and f.number_format:
            return units.format_number(number, f.number_format)
        return text
    cells = lambda e: [cell(e, f) for f in visible]

    def totals(group, first):
        row = [""] * len(visible)
        for i, f in enumerate(visible):
            nums = [e[f.param][2] for e in group if f.param in e and e[f.param][2] is not None]
            if nums and f.total:
                row[i] = units.format_number(sum(nums), f.number_format) if f.number_format else f"{round(sum(nums))} SF"
        row[0] = first
        return row

    out = [("blank", [""] * len(visible))] if sched.spacer else []
    g = sched.sort[0] if sched.sort else None
    if g is not None and g.flags & 0x16 and g.field_id in by_id:
        param = by_id[g.field_id].param
        groups = []
        for e in elements:
            v = e.get(param, ("",))[0]
            if groups and groups[-1][0] == v:
                groups[-1][1].append(e)
            else:
                groups.append((v, [e]))
        for k, (v, group) in enumerate(groups):
            if k and g.flags & 0x10:
                out.append(("blank", [""] * len(visible)))
            if g.flags & 0x02:  # a header: the group's value, from the first column
                out.append(("header", [v] + [""] * (len(visible) - 1)))
            out += [("row", cells(e)) for e in group]
            if g.flags & 0x04:
                title = v if g.flags & 0x20 else ""
                if g.flags & 0x40:
                    title = f"{title}: {len(group)}" if title else str(len(group))
                out.append(("footer", totals(group, title)))
    else:
        out += [("row", cells(e)) for e in elements]
    shown, title, count, _tot = sched.grand_total
    if shown:
        text = "Grand total" if title else ""
        if count:
            text = f"{text}: {len(elements)}" if text else str(len(elements))
        out.append(("total", totals(elements, text)))
    return out
