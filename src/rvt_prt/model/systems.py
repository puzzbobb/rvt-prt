"""MEP system graphics: the line colour each system type gives its elements, read from the object graph.

Decoded:
- System types (RbsHvacSystemType, RbsPipingSystemType, RbsElectricalSystemType, RbsSystemType):
  - m_symbolInfo -> SymbolInfo: m_name (system classification / type name: "Supply Air", "Vent");
  - m_oSystemOverrides -> SystemOverrides:
    - m_oOverrideGraphicSettings -> OverrideGraphicSettings:
      - m_oProjPenColor -> GStyleColorOverrider: m_color (0x00BBGGRR integer).
  - m_RiseDropSettings (RbsHvacSystemType): the symbol on its upright ducts (model2d.riser_mark).
- Systems (RbsHvacSystem, RbsPipingSystem, RbsElectricalSystem, RbsSystem):
  - m_typeId (ref): the system's type id.
An element names its system; with no system, or an unset colour, none.
"""
import functools
import struct

from ..core import objgraph

TYPE_CLASSES = ("RbsHvacSystemType", "RbsPipingSystemType", "RbsElectricalSystemType", "RbsSystemType")
SYSTEM_CLASSES = ("RbsHvacSystem", "RbsPipingSystem", "RbsElectricalSystem", "RbsSystem")
# the objects element_systems reads an element's system from: a cell's m_systemId, a connector's m_idSystem
CONNECTOR_CLASSES = ("MEPAnalyticalModelCell", "SegmentConnectorCalculation", "MEPFamilyConnectorCalculationHvac",
                     "MEPFamilyConnectorCalculationPiping")


# what an OverrideGraphicSettings' objects are saved as, one after the other and in its fields'
# order, from its projection pen's colour on: GStyleColorOverrider m_color twice (projection, cut);
# GFillPatternOverrider m_fillPatternId, m_isForeground four times (surface and background, of the
# projection and of the cut); GFillColorOverrider m_color, m_isForeground four times, as they;
# GSurfacesTransparencyOverrider m_transparency
_OVERRIDERS = struct.Struct("<ii" + "q?" * 4 + "i?" * 4 + "i")


def _last_pen_colour(g, i, body):
    """The projection pen's m_color of the OverrideGraphicSettings object `i` of a system type
    whose record could not be read to its end, or None. An add-in's data on the type (extensible
    storage: ESEntity, whose layout is the add-in's own schema) stops the reading before the
    overrides, which are the record's last objects and of fixed sizes: they are read back from its
    end, where they are what they should be (each pattern and colour flagged as foreground or
    background in turn, a transparency of 0 to 100). An MEP model printed every duct and pipe of
    86 such system types in black; their edges print in these colours."""
    if not g.partial or i != len(g.objects) - 1 or len(body) < _OVERRIDERS.size:
        return None
    got = _OVERRIDERS.unpack(body[-_OVERRIDERS.size:])
    flags = got[3:10:2] + got[11:18:2]
    if flags != (True, False) * 4 or not 0 <= got[-1] <= 100 or any(not 0 <= c <= 0x1000000 for c in (*got[:2], *got[10:17:2])):
        return None
    return got[0]


def _read(path):
    types = {}
    names = {}
    risers = {}
    bodies = objgraph.channel_bodies(path, 102)
    for eid, g in objgraph.elements(path, TYPE_CLASSES):
        root = g.objects[0]
        if root.fields.get("m_RiseDropSettings") is not None:
            risers[eid] = root.fields["m_RiseDropSettings"]
        sym_ptr = root.fields.get("m_symbolInfo")
        if sym_ptr:
            s_idx = g.target(0, sym_ptr)
            if s_idx is not None:
                names[eid] = g.objects[s_idx].fields.get("m_name", "")

        ov_ptr = root.fields.get("m_oSystemOverrides")
        if not ov_ptr:
            types[eid] = None
            continue
        t_idx = g.target(0, ov_ptr)
        if t_idx is None:
            types[eid] = None
            continue
        sys_ov = g.objects[t_idx]
        ogs_ptr = sys_ov.fields.get("m_oOverrideGraphicSettings")
        if not ogs_ptr:
            types[eid] = None
            continue
        ogs_idx = g.target(t_idx, ogs_ptr)
        if ogs_idx is None:
            types[eid] = None
            continue
        ogs = g.objects[ogs_idx]
        col_ptr = ogs.fields.get("m_oProjPenColor")
        if not col_ptr:
            types[eid] = None
            continue
        col_idx = g.target(ogs_idx, col_ptr)
        c_val = g.objects[col_idx].fields.get("m_color") if col_idx is not None else _last_pen_colour(g, ogs_idx, bodies.get(eid, b""))
        if c_val is None or not 0 <= c_val < 0xFFFFFF:  # 0x1000000: no colour of its own
            types[eid] = None
        else:
            r = (c_val & 0xFF) / 255.0
            g_c = ((c_val >> 8) & 0xFF) / 255.0
            b = ((c_val >> 16) & 0xFF) / 255.0
            types[eid] = (r, g_c, b)

    systems = {}
    system_names = {}
    for eid, g in objgraph.elements(path, SYSTEM_CLASSES):
        root = g.objects[0]
        tid = objgraph.ref(root.fields.get("m_typeId"))
        if tid is not None:
            systems[eid] = tid
        if root.fields.get("m_strName"):
            system_names[eid] = root.fields["m_strName"]

    return {"types": types, "systems": systems, "names": names, "system_names": system_names, "risers": risers}


@functools.cache
def read(path):
    from ..core import diskcache
    return diskcache.cached(path, "systems", ("systems", "objgraph", "registry", "container"), lambda: _read(path))


def colour_of_system(path, system_id):
    d = read(path)
    t = d["systems"].get(system_id)
    return d["types"].get(t) if t is not None else None


def riser_symbol_of_system(path, system_id):
    """The rise/drop symbol of a duct system's type (m_RiseDropSettings), or None."""
    d = read(path)
    return d["risers"].get(d["systems"].get(system_id))


def name_of_system(path, system_id):
    """A system's own name (m_strName: "Building Sanitary", "Mechanical Supply Air 3")."""
    return read(path)["system_names"].get(system_id, "")


def classification_of_system(path, system_id):
    """The system classification string of a system's type (its name: "Supply Air", "Vent")."""
    d = read(path)
    t = d["systems"].get(system_id)
    return d["names"].get(t) if t is not None else None


def colour_of_element(path, element_id):
    """The line colour an element has of its system, or None: one joined to several systems has
    none. In Revit's plans of Snowdon HVAC its heat recovery units and the Plumbing link's sinks and
    basins, on three or four systems each, print without one (all 86 that could be matched), 739
    of 744 elements on one system in its colour."""
    sids = _joined_systems(path).get(element_id, ())
    return colour_of_system(path, sids[0]) if len(sids) == 1 else None


def element_systems(path):
    """{element id: system id}, the first of an element joined to several (_joined_systems)."""
    return _first_systems(path)


@functools.cache
def _first_systems(path):
    return {eid: sids[0] for eid, sids in _joined_systems(path).items()}


@functools.cache
def _joined_systems(path):
    """{element id: (system id, ...) in order}, decoded from MEP connectors and analytical model cells in the object graph."""
    from ..core import diskcache

    def compute():
        out = {}
        bodies = objgraph.channel_bodies(path, 102)
        dec = objgraph.decoder(path)
        # a record holds one of these objects only if its class tag is among its bytes (as a
        # pointer's target: the pointer stores the tag); the others are not decoded (Snowdon
        # Architectural: 7,787 instances, none an MEP connector's)
        tags = [struct.pack("<H", c.tag) for n in CONNECTOR_CLASSES if (c := dec.reg.named(n)) is not None]
        for eid, b in sorted(bodies.items()):
            cname = objgraph.class_name(dec, b)
            if cname is None or not (cname.startswith("Rbs") or cname == "FamilyInstance"):
                continue
            if not any(t in b for t in tags):
                continue
            try:
                g = dec.graph(b)
            except Exception:
                continue
            sids = set()
            for o in g.objects:
                if o.name == "MEPAnalyticalModelCell":
                    x = objgraph.ref(o.fields.get("m_systemId"))
                    if x is not None:
                        sids.add(x)
                elif o.name in CONNECTOR_CLASSES[1:]:
                    x = objgraph.ref(o.fields.get("m_idSystem"))
                    if x is not None:
                        sids.add(x)
            if sids:
                out[eid] = tuple(sorted(sids))
        return out
    return diskcache.cached(path, "joined_systems", ("systems", "objgraph", "registry", "container"), compute)

