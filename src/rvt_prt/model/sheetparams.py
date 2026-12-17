"""A sheet's parameters by the names Revit shows them, and the --where filters that select sheets
by them (`rvt-prt list` and `print`, RevitModel.select_sheets).

The built-in ones are the sheet view's own fields (views.py: m_sheetNumber, m_bScheduled,
m_issueDate, m_drawnBy, ...), and its current revision's: the latest (by ProjectRevision
m_sequenceNumber) of the revisions the sheet lists (m_explicitlyPresentRevisionIds, as its title
block's revision label: schedules.sheet_revision_numbers numbers it as the sheet does). A project or shared parameter's value is keyed by its parameter
element's id (views.View.params), and the element (ParamElemProject, ParamElemExternal for a shared
parameter) holds its definition: a ParamDef* object whose m_caption is the name Revit shows
(Snowdon's "Sheet Group", ParamDefString) and whose class is its kind (ParamDefYesNo stored as 0 or
1 in ParamValueSetInt).

A filter is NAME=VALUE (the value, * and ? as wildcards), NAME!=VALUE (anything else) or NAME~TEXT
(the value contains TEXT). Names and values are compared without regard to case; a parameter a
sheet has no value for is "". Several filters must all hold.
"""
import fnmatch
import functools
import re

REVISION = ("Current Revision", "Current Revision Date", "Current Revision Description",
            "Current Revision Issued To", "Current Revision Issued By")
BUILT_IN = ("Sheet Number", "Sheet Name", "Appears In Sheet List", "Sheet Issue Date",
            "Drawn By", "Checked By", "Designed By", "Approved By") + REVISION
_FIELDS = {"Sheet Issue Date": "issue_date", "Drawn By": "drawn_by", "Checked By": "checked_by",
           "Designed By": "designed_by", "Approved By": "approved_by"}  # views.SHEET_FIELDS
_OPERATORS = ("!=", "~", "=")  # in the order a filter is split at: "!=" before its "="


def _definitions(path):
    """{parameter element id: (name, ParamDef class)} of the model's parameters."""
    from ..core import objgraph
    out = {}
    for eid, g in objgraph.elements(path, ("ParamElem*",)):
        d = next((o for o in g.objects if o.name.startswith("ParamDef")), None)
        caption = d.fields.get("m_caption") if d else None
        if isinstance(caption, str) and caption:
            out[eid] = (caption, d.name)
    return out


@functools.cache
def definitions(path):
    from ..core import diskcache
    return diskcache.cached(path, "param_definitions", ("sheetparams", "objgraph", "registry"),
                            lambda: _definitions(path))


def _shown(value, kind):
    if kind == "ParamDefYesNo" and isinstance(value, int):
        return "Yes" if value else "No"
    return str(value)


def revisions(rf, path, sheets):
    """{sheet number: [(number, date, description, issued to, issued by)]} of the revisions each
    sheet lists, in the project's order (m_sequenceNumber), numbered as on that sheet."""
    from ..elements import schedules
    project = schedules.revisions(rf, path)
    order = schedules._numbering(str(path))[1]
    out = {}
    for s in sheets:
        numbers = schedules.sheet_revision_numbers(path, [r for r in s.revisions if r in project])
        out[s.number] = [(numbers[r], project[r][2], project[r][1], project[r][3], project[r][4])
                         for r in sorted(numbers, key=lambda r: order[r][0])]
    return out


def of(sheet, defs, revs=()):
    """{name: value as Revit shows it} of a layout.Sheet: the built-in parameters (the current
    revision's from `revs`, the sheet's revisions as `revisions` gives them), then its project
    and shared ones in name order. A name a built-in parameter has is not taken by another."""
    out = {"Sheet Number": sheet.number, "Sheet Name": sheet.name,
           "Appears In Sheet List": "Yes" if sheet.scheduled else "No"}
    for name, key in _FIELDS.items():
        out[name] = sheet.fields.get(key) or ""
    out.update(zip(REVISION, revs[-1] if revs else ("",) * len(REVISION)))
    custom = {}
    for pid, value in sheet.custom.items():
        if pid in defs:
            name, kind = defs[pid]
            custom.setdefault(name, _shown(value, kind))
    for name in sorted(custom, key=str.lower):
        out.setdefault(name, custom[name])
    return out


def parse(text):
    """(name, operator, value) of a filter, or ValueError saying what one looks like."""
    for op in _OPERATORS:
        name, sep, value = text.partition(op)
        if sep and name.strip():
            return name.strip(), op, value.strip()
    raise ValueError(f"not a filter: {text!r} (NAME=VALUE, NAME!=VALUE or NAME~TEXT, "
                     "e.g. \"Appears In Sheet List=Yes\")")


def _yes_no(value):
    return {"true": "yes", "1": "yes", "false": "no", "0": "no"}.get(value, value)


def matches(params, flt):
    """Whether a sheet's parameters ({name: value}) satisfy a parsed filter."""
    name, op, wanted = flt
    lowered = {k.lower(): v for k, v in params.items()}
    value = str(lowered.get(name.lower(), "")).lower()
    wanted = wanted.lower()
    if value in ("yes", "no"):
        wanted = _yes_no(wanted)
    if op == "~":
        return wanted in value
    hit = fnmatch.fnmatchcase(value, wanted)
    return hit if op == "=" else not hit


def select(sheets, params, filters, known=()):
    """The sheets whose parameters (params: {sheet number: {name: value}}) satisfy every filter
    (strings, or parsed). A filter naming no parameter any sheet has, nor one of `known`, is a
    LookupError listing the names there are: a misspelt name would otherwise match nothing, or all."""
    parsed = [parse(f) if isinstance(f, str) else f for f in filters]
    names = {n.lower(): n for p in params.values() for n in p}
    names.update({n.lower(): n for n in known if n.lower() not in names})
    for name, _op, _value in parsed:
        if name.lower() not in names:
            raise LookupError(f"no sheet parameter named {name!r}; the sheets have: "
                              + ", ".join(sorted({n for p in params.values() for n in p}, key=str.lower)))
    return [s for s in sheets if all(matches(params.get(s.number, {}), f) for f in parsed)]


# --- file names (`print --name`) ---------------------------------------------------------------

NAME_FIELDS = {"s": "Sheet Number", "sn": "Sheet Name", "r": "Current Revision", "rd": "Current Revision Date",
               "pn": "Project Number", "f": "File Name", "t": "Print Time"}
PROJECT = ("Project Number", "Project Name", "Client Name", "Project Issue Date")  # names' project fields
DEFAULT_NAME = "<s> - <sn>"  # as Revit names separate files
DEFAULT_DATE_FORMAT = "yyyy-MM-dd"
_FIELD = re.compile(r"<([^<>]+)>")
_DATE_TOKEN = re.compile(r"yyyy|yy|MMMM|MMM|MM|M|dd|d|HH|H|mm|ss")
_KEPT = " -_.()"  # what a name keeps besides letters and digits


def date_text(when, fmt=None):
    """A datetime as `fmt` writes it, in the tokens .NET and Revit's add-ins take: yyyy, yy, MMMM
    (December), MMM (Dec), MM, M, dd, d, HH, H, mm (minutes), ss; anything else as it is
    ("yy-MM-dd": "26-12-17"). Default DEFAULT_DATE_FORMAT."""
    tokens = {"yyyy": f"{when.year:04d}", "yy": f"{when.year % 100:02d}", "MMMM": when.strftime("%B"),
              "MMM": when.strftime("%b"), "MM": f"{when.month:02d}", "M": str(when.month), "dd": f"{when.day:02d}",
              "d": str(when.day), "HH": f"{when.hour:02d}", "H": str(when.hour), "mm": f"{when.minute:02d}",
              "ss": f"{when.second:02d}"}
    return _DATE_TOKEN.sub(lambda m: tokens[m.group(0)], fmt or DEFAULT_DATE_FORMAT)


def _safe(text, invalid="_"):
    """`text` with each character a file name cannot hold (all but letters, digits and _KEPT)
    replaced by `invalid` ("" drops them)."""
    return "".join(c if c.isalnum() or c in _KEPT else invalid for c in text)


def file_name(template, params, date, invalid="_"):
    """A file name (no extension) from `template` (filled): characters a file name cannot hold
    become `invalid`."""
    name = filled(template, params, date)
    return _safe(name, invalid).strip(" .-_") or _safe(str(params.get("Sheet Number", "sheet")), invalid)


def filled(template, params, date):
    """`template` with its fields filled: <s> the sheet number, <sn> its name, <d> `date` (the
    print's, as date_text writes it), <r> its current revision, <rd> that revision's date, <pn>
    the project number, <f> the model's file name and <t> the print's time where `params` hold
    them ("File Name", "Print Time"), and <NAME> any sheet or project parameter (`params`, {name:
    value}) by name, in any case. A field with no value is left out with the separator before it
    (" - ", "_"), or after it at the start. A field naming no parameter is a LookupError."""
    lowered = {k.lower(): v for k, v in params.items()}

    def field(m):
        key = m.group(1).strip()
        if key.lower() == "d":
            return date or "\0"
        name = NAME_FIELDS.get(key.lower(), key)
        if name.lower() not in lowered:
            raise LookupError(f"no sheet or project parameter named {key!r} in {template!r}: use <s> (sheet "
                              "number), <sn> (sheet name), <d> (date), <t> (time), <f> (file name), <r> (current "
                              "revision), <rd> (its date), <pn> (project number) or a parameter's name, as "
                              "`rvt-prt list --params` shows them")
        return str(lowered[name.lower()] or "") or "\0"

    name = _FIELD.sub(field, template)
    return re.sub(r"^\0[ _-]*|[ _-]*\0", "", name)  # an empty field and the separator before it: "<s>_<r> <sn>"


def file_names(template, sheets, params, date, project=None, invalid="_"):
    """{sheet number: file name} of `sheets` by `template` (file_name), the sheet's parameters
    over the `project`'s ({name: value}); a name two sheets would share is told apart by " (2)",
    " (3)", ... after the first."""
    out, seen = {}, {}
    for s in sheets:
        own = params.get(s.number, {"Sheet Number": s.number, "Sheet Name": s.name})
        name = file_name(template, {**(project or {}), **own}, date, invalid)
        n = seen[name.lower()] = seen.get(name.lower(), 0) + 1
        out[s.number] = name if n == 1 else f"{name} ({n})"
    return out


def texts(template, sheets, params, date, project=None):
    """{sheet number: `template` filled for it (filled)}, the sheet's parameters over the
    `project`'s: a plot stamp's or a watermark's text."""
    return {s.number: filled(template, {**(project or {}), **params.get(s.number, {"Sheet Number": s.number,
                                                                                    "Sheet Name": s.name})}, date)
            for s in sheets}


def folder_name(template, project, date, invalid="_"):
    """An output path with its fields filled in: <d> `date`, <pn> and the project's parameters
    (`project`, {name: value}) by name; each value's characters a file name cannot hold made
    `invalid`, the rest of the path as written ("issue/<pn>/PDF"). LookupError as file_name."""
    lowered = {k.lower(): v for k, v in project.items()}

    def field(m):
        key = m.group(1).strip()
        if key.lower() == "d":
            return _safe(date, invalid)
        name = NAME_FIELDS.get(key.lower(), key)
        if name.lower() not in lowered:
            raise LookupError(f"no project parameter named {key!r} in the output {template!r}: use <d> (date), <pn> "
                              f"(project number) or one of {', '.join(PROJECT)}")
        return _safe(str(lowered[name.lower()] or ""), invalid)

    return _FIELD.sub(field, str(template))
