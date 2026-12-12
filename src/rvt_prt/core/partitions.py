"""Worksets: the file's table of worksets and the workset each element is on.

- `Global/PartitionTable` (inflated): a u16 class tag, a u32 1 and a u32 count, then that many
  entries, each a 16-byte GUID, its u32 workset id, four u32 and a byte not read here, a u32
  length and the workset's name in as many UTF-16 characters, and a u32 1. Every file has one:
  a file never shared lists only its own workset ("Workset1" at id 0, or one entry); a workshared
  one lists its user worksets, its standards worksets ("Line Styles", "Wall Types") and one per
  view ('View "Floor Plan: Level 1"').
- `Global/ElemTable` (inflated), in the 40-byte records of Revit 2024 and later (rvt-rs's
  elem_table frame: a u16, a u32 record count, then the records): the element's id is the u64 at
  byte 20 of its record and its workset id the u32 at byte 36, the record's last. Read so, the
  ids rise strictly through all 149,060 records of a 156 MB workshared MEP model (2025), its
  element records but 24 among them, and the worksets are those of its PartitionTable: its solar
  panels on "LV SYS" and its ductwork on "VENTILATION & AC SYS", worksets its fire-system plans
  hide and Revit's exports of them leave out. The u64 at byte 0 rises too, but not strictly
  (121 times not on that model).

A view's choices are its WorksetVisibilityViewSettings (model/worksets.py), by GUID.
Earlier releases' 28-byte records are not read: their elements are on no workset here.
"""
import struct

import numpy as np

from . import container, memory

_ELEM = np.dtype([("a", "<u8"), ("mid", "V12"), ("id", "<u8"), ("owner", "<u8"), ("workset", "<u4")])


@memory.per_file
def table(path):
    """{GUID bytes: workset id} of the file's worksets ({} when the table does not read so)."""
    try:
        d = container.open_file(path).inflated("Global/PartitionTable")
        (count,) = struct.unpack_from("<I", d, 6)
        out, o = {}, 10
        for _ in range(count):
            guid = d[o:o + 16]
            (wid,) = struct.unpack_from("<I", d, o + 16)
            (n,) = struct.unpack_from("<I", d, o + 37)
            o += 41 + 2 * n + 4
            if len(guid) < 16 or o > len(d):
                return {}
            out[bytes(guid)] = wid
        return out
    except (KeyError, OSError, struct.error, ValueError):
        return {}


@memory.per_file
def elements(path):
    """{element id: workset id} of the file's elements, when it is workshared ({} when it is not,
    or its ElemTable is not of 40-byte records)."""
    if len(table(path)) < 2:
        return {}
    try:
        d = container.open_file(path).inflated("Global/ElemTable")
        (n,) = struct.unpack_from("<I", d, 2)
    except (KeyError, OSError, struct.error, ValueError):
        return {}
    if n == 0 or 6 + 40 * n > len(d):
        return {}
    recs = np.frombuffer(d, _ELEM, count=n, offset=6)
    ids = recs["id"]
    if not bool(np.all(ids[1:] > ids[:-1])):
        return {}  # not this layout
    return dict(zip(ids.tolist(), recs["workset"].tolist()))
