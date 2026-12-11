"""Unit tests for the schema registry (registry.py) and the object-graph decoder (objgraph.py)."""
import struct

import pytest

from rvt_prt.core import objgraph, paths, registry


def _name(s, width):
    b = s.encode()
    return struct.pack("<H" if width == 2 else "<I", len(b)) + b


def _field(name, raw, extra=b""):
    return _name(name, 4) + struct.pack("<I", raw) + extra


def _schema(opaque=True):
    # tag 12 Point {m_xyz: 3 x f64}; tag 13 Node {m_p: Point inline, m_next: pointer, m_n: i32}
    point = b"\0\0" + _name("Point", 2) + b"\0\0" + struct.pack("<II", 0, 1) + _field("m_xyz", 0x1007, struct.pack("<I", 3)) + struct.pack("<I", 0) * opaque
    node = (b"\0\0" + _name("Node", 2) + b"\0\0" + struct.pack("<II", 0, 3)
            + _field("m_p", 0x000e, struct.pack("<H", 12)) + _field("m_next", 0x010e) + _field("m_n", 0x0004) + struct.pack("<I", 0) * opaque)
    return point + node + bytes(8)


def test_registry_reads_classes_and_descriptors():
    r = registry.parse(_schema())
    assert [c.name for c in r.classes] == ["Point", "Node"]
    f = r.named("Node").fields
    assert (f[0].base, f[0].modifier, f[0].references) == (14, 0, [12])
    assert (f[1].base, f[1].modifier) == (14, 1)
    assert r.named("Point").fields[0].array_count == 3


def test_registry_reads_pre_2014_classes_without_opaque_counts():
    old, new = registry.parse(_schema(opaque=False)), registry.parse(_schema())
    assert [(c.name, [f.raw for f in c.fields]) for c in old.classes] == [(c.name, [f.raw for f in c.fields]) for c in new.classes]


def test_graph_follows_pointers_in_first_seen_order():
    r = registry.parse(_schema())
    node = lambda xyz, token, n: struct.pack("<3d", *xyz) + (struct.pack("<IH", token, 13) if token else struct.pack("<I", 0)) + struct.pack("<i", n)
    body = struct.pack("<H", 13) + node((1, 2, 3), 7, 10) + node((4, 5, 6), 0, 20)
    g = objgraph.Decoder(r).graph(body)
    assert [o.name for o in g.objects] == ["Node", "Node"]
    assert g.objects[0].fields["m_p"]["m_xyz"] == [1.0, 2.0, 3.0] and g.objects[1].fields["m_n"] == 20
    assert g.target(0, g.objects[0].fields["m_next"]) == 1 and g.objects[1].token == 7


def test_a_partial_graph_does_not_point_past_its_objects():
    # the root points to an object of a class the catalog lacks: the graph stops before it
    r = registry.parse(_schema())
    body = struct.pack("<H", 13) + struct.pack("<3d", 1, 2, 3) + struct.pack("<IH", 7, 999) + struct.pack("<i", 10)
    g = objgraph.Decoder(r).graph(body)
    assert g.partial and len(g.objects) == 1
    assert g.target(0, g.objects[0].fields["m_next"]) is None


def _same(a, b):
    """Equal and of the same types all the way down (True is not 1, 1.0 is not 1)."""
    if type(a) is not type(b):
        return False
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    if isinstance(a, dict):
        return list(a) == list(b) and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, float) and a != a:
        return b != b
    return a == b


@pytest.mark.parametrize("name", ["test02/TestProject2.rvt", "testfamily/TestProject.rvt", "testfamily/Test_Furniture.rfa"])
def test_the_rust_reader_reads_every_record_as_the_python_one(name):
    """Every record of the file (channels 102 and 103, and embedded families'), read by both: the
    same objects, types included, the same edges and partial flag, or a ValueError from both."""
    path = paths.ROOT / "oracle" / name
    if not path.exists():
        pytest.skip(f"{name} not unpacked")
    dec = objgraph.decoder(str(path))
    if dec.native is None:
        pytest.skip("the extension has no GraphReader")
    plain, keyed = objgraph._bodies(str(path))
    n = 0
    for bodies in [plain[102], plain[103], *keyed.values()]:
        for body in bodies.values():
            try:
                want = dec._graph(body)
            except Exception:  # noqa: BLE001 - graph() makes any of them a ValueError
                with pytest.raises(ValueError):
                    dec.native.graph(body)
                continue
            objects, edges, partial = dec.native.graph(body)
            assert _same(want.objects, objects) and _same(list(want.edges.items()), list(edges.items()))
            assert want.partial == partial
            n += 1
    assert n > 1000


def test_the_python_reader_is_used_where_asked_for(monkeypatch):
    monkeypatch.setenv("RVT_PRT_PY_GRAPH", "1")
    assert objgraph.Decoder(registry.parse(_schema())).native is None
