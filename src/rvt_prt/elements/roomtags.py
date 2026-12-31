"""Room tags: spatial element tags showing room/space number and name, read from the object graph.

Decoded:
- RoomTag (tag 3708):
  - m_ownerDBViewId (ref): the viewport/view owning the tag;
  - m_oTagOrientationCell -> TagOrientationCell: m_headLocation (x, y, z) in model feet;
  - m_bLeader: whether the leader line is active;
  - m_leaderAnchor: the anchor point (x, y, z) where the leader points;
  - m_elbowOffset: offset from headLocation to the leader elbow point.
  - m_taggedRoomElemId: m_linkInstOrHostId (ref) and m_linkRef (m_id64, -1 for the host model):
    the room or space the tag shows. For a room in a linked model m_linkInstOrHostId is the
    RvtLinkInstance and m_linkRef the room's RoomElem id in the linked file. Snowdon HVAC: 214 of
    221 tags name a host RoomElem, 7 a room of the Plumbing or Electrical link (Revit prints
    those rooms' numbers and names, M200).
- A tag takes the number and name of the room it names, in the host or in a linked model that is
  found. Otherwise (an id not found) the room is resolved by spatial containment: the tag sits in
  one of the model's spaces (spaces.py). Where spaces stack, the one on the view's level wins.
- A tag is drawn from its type's family document (m_symbolId -> FamilySymbol m_familyId): the
  curves and labels the type's Yes/No parameters leave visible, its reference lines not (Snowdon
  HVAC's space tag: a 54 x 18 pt box and two 12.5 pt Arial labels, area and volume hidden; a 156 MB
  MEP model's room tag: no box, one 7 pt Verdana label of the name and, after a line break, the
  number, its 10 pt variant hidden), the family's origin at m_headLocation, paper feet.
"""
import functools
import math
from dataclasses import dataclass, field

from ..core import objgraph
from ..model import spaces as S

ROOM_NAME, ROOM_NUMBER = -1006900, -1006901  # BuiltInParameter of a tag label (spaces' tags label the same)
NEAREST_FT = 12.0  # how far a tag may sit from a space's location point to take its text


@dataclass
class TagStyle:
    box_half_w: float = 27.0
    box_h: float = 18.0
    box_y_offset: float = 22.5
    num_dy: float = 5.1
    name_dy: float = 25.6
    font_size: float = 12.5
    font_name: str = "Arial"
    # {tag type (FamilySymbol) id: ([curve point lists], [(FamilyText, [titleblock.LabelPart])])}:
    # what each type's family draws, family (paper) feet about the tag's head
    graphics: dict = field(default_factory=dict)
    # {tag type id: its family's category}: room tags or, for an MEP model's spaces, space tags
    categories: dict = field(default_factory=dict)


MODULES = ("roomtags", "families", "titleblock", "spaces", "objgraph", "levels", "layout")


def _disk(name, fn):
    @functools.cache
    def wrapper(rf, path):
        from ..core import diskcache
        return diskcache.cached(path, name, MODULES, lambda: fn(rf, path))
    wrapper.__doc__ = fn.__doc__
    return wrapper


def _graphics(path, docs, recs, symbol):
    """(curves, [(FamilyText, [LabelPart])]) a tag type's family draws, those its type's Yes/No
    parameters show; None where its family document is not read."""
    from . import families
    from .titleblock import LabelPart
    fam = objgraph.ref(recs.fields(symbol).get("m_familyId"))
    if fam not in docs:
        return None
    vis, values = families.visibility(recs, docs[fam]), families.instance_values(recs, symbol)
    curves = families._visible_curves(path, docs, recs, fam, vis, values)
    labels = []
    for t in families.family_texts(path, fam, standalone=False):
        if not families._shown(vis, values, t.element_id):
            continue
        f = recs.fields(t.element_id)
        parts = [LabelPart(d["m_paramId"]["m_id"]["m_id64"], d.get("m_prefix") or "", d.get("m_suffix") or "",
                           bool(d.get("m_bLeadingLineBreak")), d.get("m_leadingSpaces", 1))
                 for d in f.get("m_paramDataFormattingArr", []) if isinstance(d, dict) and "m_paramId" in d]
        labels.append((t, parts))
    return curves, labels


def _tag_style(rf, path):
    """Each tag type's family graphics (_graphics), and the box and texts of the most used one,
    which place a tag about its leader and draw a tag whose family is not read."""
    import collections
    from . import families
    docs = families.documents(path)
    recs = families.records(path)
    # the family of the tags' type (RoomTag m_symbolId -> FamilySymbol m_familyId), the most used
    symbols = collections.Counter(objgraph.ref(g.objects[0].fields.get("m_symbolId")) for _eid, g in objgraph.elements(path, ("RoomTag",)))
    graphics = {s: gr for s in symbols if s is not None and (gr := _graphics(path, docs, recs, s)) is not None}
    categories = {s: families.element_id(recs.fields(objgraph.ref(recs.fields(s).get("m_familyId"))).get("m_categoryId"))
                  for s in symbols if s is not None}
    main = next((s for s, _n in symbols.most_common() if s in graphics), None)
    if main is None:
        return TagStyle(categories=categories)
    curves, labels = graphics[main]
    # the box from the curves the type shows: a reference line's crosshair (113 pt across in a
    # 156 MB MEP model's tag) is not drawn, and a tag drawing none has no box
    pts = [p for c in curves if getattr(c, "fill", None) is None for p in c]  # a filled region is no line
    half_w = (max(abs(p[0]) for p in pts) * 864) if pts else 0.0
    box_min_y = min(p[1] for p in pts) * 864 if pts else 0.0
    box_max_y = max(p[1] for p in pts) * 864 if pts else 0.0
    box_h = box_max_y - box_min_y
    box_y_offset = -box_min_y

    texts = [t for t, _parts in labels]
    num_note = next((t for t in texts if t.param == ROOM_NUMBER), None)
    name_note = next((t for t in texts if t.param == ROOM_NAME), None)

    size = num_note.size_pt if num_note else 12.5
    fname = num_note.family if num_note else "Arial"
    num_y = num_note.origin[1] * 864 if num_note else -13.16
    name_y = name_note.origin[1] * 864 if name_note else 0.0

    num_dy = round(box_y_offset + num_y - size * 0.34, 1)
    name_dy = round(box_y_offset + name_y + size * 0.25, 1)

    return TagStyle(half_w, box_h, box_y_offset, num_dy, name_dy, size, fname, graphics, categories)


tag_style = _disk("tag_style", _tag_style)


@dataclass
class RoomTag:
    element_id: int
    owner_view: int
    head: tuple | None  # model XYZ (leader anchor point)
    point: tuple  # model XYZ (tag location)
    elbow: tuple | None = None  # model XYZ (leader elbow point)
    number: str = ""
    name: str = ""
    linked: tuple | None = None  # (RvtLinkInstance id, RoomElem id in that link) of a linked room
    symbol: int | None = None  # its type (FamilySymbol), whose family draws it


def _read(rf, path, view_names=None, elevations=None):
    from shapely.geometry import Point
    if elevations is None:
        from ..model import levels as L
        elevations = L.read(rf, path)
    from ..model import layout
    all_sheets = layout.sheets(rf, path)
    if view_names is None:
        view_names = {v.view_id: v.view_name for s in all_sheets for v in s.viewports}
    view_ranges = {v.view_id: (min(v.view_range[0], v.view_range[3]), v.view_range[2]) for s in all_sheets for v in s.viewports if v.view_range}
    every = S.read(rf, path, elevations)
    by_id = {s.space_id: s for s in every}
    spaces = [s for s in every if s.outline is not None]
    levels = S.level_names(rf, path)
    out = {}
    for eid, g in objgraph.elements(path, ("RoomTag",)):
        root = g.objects[0]
        owner = objgraph.ref(root.fields.get("m_ownerDBViewId"))
        cell_idx = g.target(0, root.fields.get("m_oTagOrientationCell"))
        cell = g.objects[cell_idx] if cell_idx is not None else None
        # no TagOrientationCell before Revit 2022: the tag's own m_point
        head_loc = cell.fields.get("m_headLocation") if cell else root.fields.get("m_point")
        if not head_loc:
            continue
        point = tuple(head_loc)
        has_leader = root.fields.get("m_bLeader")
        anchor = root.fields.get("m_leaderAnchor")
        elbow_off = root.fields.get("m_elbowOffset")

        head = tuple(anchor) if (has_leader and anchor) else None
        elbow = tuple(h + e for h, e in zip(point, elbow_off)) if (head and elbow_off) else None

        t = RoomTag(eid, owner, head, point, elbow, symbol=objgraph.ref(root.fields.get("m_symbolId")))
        tagged = root.fields.get("m_taggedRoomElemId") or {}
        target, in_link = objgraph.ref(tagged.get("m_linkInstOrHostId")), objgraph.ref(tagged.get("m_linkRef"))
        if target is not None and in_link is not None:
            t.linked = (target, in_link)  # named in read(), from the link's own cached spaces
        room = by_id.get(target) if in_link is None else None
        if room is not None:
            t.number, t.name = room.number, room.name
            out[eid] = t
            continue
        p = Point(point[0], point[1])
        cands = [s for s in spaces if s.outline.contains(p)]
        vr = view_ranges.get(owner)
        if vr:
            v_bot, v_cut = vr
            cands = [s for s in cands if s.base is not None and s.top is not None and max(s.base, v_bot) <= min(s.top, v_cut) + 0.1]
        view = (view_names or {}).get(owner)
        def same_level(s, v=view, r=vr):
            return levels.get(s.level_id) == v or (
                s.top is not None and s.base is not None and (s.top - s.base > 15.0) and r and max(s.base, r[0]) <= min(s.top, r[1]) + 0.1
            )
        best = next((s for s in cands if levels.get(s.level_id) == view), None)
        best = best or next((s for s in cands if s.base is not None and s.top is not None and vr and max(s.base, vr[0]) <= min(s.top, vr[1]) + 0.1 and (levels.get(s.level_id) == view or not view or same_level(s))), None)
        best = best or (cands[0] if len(cands) == 1 and (same_level(cands[0]) if view else True) else None)
        if not best and view:
            near = [(math.hypot(sp.point[0] - point[0], sp.point[1] - point[1]), sp) for sp in spaces
                    if sp.point and levels.get(sp.level_id) == view]
            near = [n for n in near if n[0] < NEAREST_FT]
            best = min(near, key=lambda n: n[0])[1] if near else None
        if best:
            t.number, t.name = best.number, best.name
        out[eid] = t
    return list(out.values())


_disk_read = _disk("room_tags", lambda rf, path: _read(rf, path))


def read(rf, path, view_names=None, elevations=None):
    """Room tags with their space's number and name."""
    if view_names is not None or elevations is not None:
        tags = _read(rf, path, view_names, elevations)
    else:
        tags = _disk_read(rf, path)
    return _linked_names(rf, path, tags)


def _linked_names(rf, path, tags):
    """Tags of rooms in linked models given those rooms' numbers and names, read from each link
    found (its own disk cache, so an edited link is read afresh). A tag whose link is not found
    keeps the room it sits in."""
    wanted = {t.linked[0] for t in tags if t.linked}
    if not wanted:
        return tags
    import dataclasses
    from ..core import container
    from ..geometry import links
    rooms = {}
    for link in links.read(rf, path):
        if link.instance_id in wanted and link.path is not None:
            lp = str(link.path)
            try:
                rooms[link.instance_id] = {s.space_id: s for s in S.read(container.RevitFile(lp), lp)}
            except Exception as e:  # an unreadable link leaves its tags as they are
                import sys
                print(f"rvt-prt: warning: rooms of linked model {link.file_name} not read ({e}); "
                      "its rooms' tags show the room they sit in", file=sys.stderr)
    out = []
    for t in tags:
        room = rooms.get(t.linked[0], {}).get(t.linked[1]) if t.linked else None
        out.append(dataclasses.replace(t, number=room.number, name=room.name) if room else t)
    return out
