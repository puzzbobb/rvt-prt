"""A plan view's linework of one model (linkgeom.plan_lines), and a section's or elevation's of
every model (sections.lines), kept on disk between prints.

What plan_lines returns depends on the model's file, where it is placed, and the view's range,
direction, detail level, phase and what it hides: not on the sheet, nor on the output format. It
is over half of the time a heavy plan sheet takes to draw, and nearly all of a section's or an
elevation's (Snowdon Towers Architectural's A200: 97 of its 101 s), so it is kept, in
<cache>/cache/<host file>.views/<generation>/<key>.pkl:

- the generation names the code: when it changes, the folder is a new one and the old ones are
  removed;
- the key names the model (its file, size and mtime: `stamp`), its placement and the view's
  parameters; a section's or an elevation's names every model it draws. When one model of a job
  changes, only the linework drawn from it is worked out again (an edited link: the plans' of the
  other models read back); what was kept of its earlier file is left to the limit below.

A model's folder is kept under RVT_PRT_VIEWS_MB (default 1024; 0 keeps nothing): past it, the
files read or written longest ago are removed (a file read is touched, so its time is its last
use). A plan view no element of a model reaches keeps no file for that model: it is worked out
again at no cost, and a job of many linked models would otherwise keep one for most models and
views.

Segment lists (linkgeom._Owned) are kept as one array each, with their owners and styles as
codes (Lines).
"""
import hashlib
import os
import pathlib
import pickle
import shutil

import numpy as np

from . import state

_FOLDER = {}  # {generation: its folder, or None when it cannot be used}: once a process


def _stamp(path):
    try:
        st = pathlib.Path(path).stat()
        return (str(path), st.st_size, st.st_mtime_ns)
    except OSError:
        return (str(path), 0, 0)


def stamp(path):
    """What linework drawn from the model file `path` is valid for: its size and mtime; where the
    model is not known (None), every model's of the print (they all name it then)."""
    return _stamp(path) if path else tuple(_stamp(p) for p in _sources())


def _sources():
    """The files of the models being drawn (state.LINK_ITEMS), the host's first."""
    out = [state.PEN_PATH]
    for item in state.LINK_ITEMS:
        saved = getattr(item[2], "saved", None) if item else None
        if saved is not None:
            out.append(saved.path)
    return [p for p in out if p]


def folder():
    """This print's folder of kept linework (made, earlier generations removed), or None where
    nothing may be kept: no host model, or a cache folder that is not this user's alone."""
    from ..core import diskcache, paths
    if state.PEN_PATH is None:
        return None
    key = repr((diskcache.package_hash(), os.environ.get("LINK_SKIP", "")))
    gen = hashlib.sha1(key.encode()).hexdigest()[:12]
    if gen not in _FOLDER:
        try:
            root = diskcache.DIR / f"{pathlib.Path(state.PEN_PATH).name}.views"
            paths.private(root)
            ok = diskcache._trusted() and paths.trusted(root)
            if ok:
                for old in root.iterdir():
                    if old.name != gen:
                        shutil.rmtree(old, ignore_errors=True) if old.is_dir() else old.unlink(missing_ok=True)
                paths.private(root / gen)
            _FOLDER[gen] = root / gen if ok else None
        except OSError:
            _FOLDER[gen] = None
    return _FOLDER[gen]


class Lines:
    """Segments as kept: (N, 2, 2) `arr`, and each one's owner and graphics style (as
    linkgeom._Owned's `.owners`, `.styles`) as codes into tables of the distinct ones, so that
    reading them back makes no Python object a segment."""
    __slots__ = ("arr", "owner_codes", "owner_table", "style_codes", "style_table")

    def __init__(self, arr, owner_codes, owner_table, style_codes, style_table):
        self.arr, self.owner_codes, self.owner_table = arr, owner_codes, owner_table
        self.style_codes, self.style_table = style_codes, style_table

    def __len__(self):
        return len(self.arr)

    def __iter__(self):
        return iter(self.arr)

    def __array__(self, dtype=None, copy=None):
        return self.arr if dtype is None else self.arr.astype(dtype, copy=False)

    @property
    def owners(self):
        return [self.owner_table[c] for c in self.owner_codes.tolist()]

    @property
    def styles(self):
        return [self.style_table[c] for c in self.style_codes.tolist()]


def _codes(values):
    """(codes, table): `values` as indices into the list of the distinct ones, first met first."""
    index, codes = {}, []
    for v in values:
        c = index.get(v)
        if c is None:
            c = index[v] = len(index)
        codes.append(c)
    return np.asarray(codes, np.int64), list(index)


def coded(segs):
    """`segs` (a linkgeom._Owned or Lines) as Lines."""
    if isinstance(segs, Lines):
        return segs
    n = len(segs)
    arr = np.asarray(segs, dtype=np.float64).reshape(n, 2, 2) if n else np.zeros((0, 2, 2))
    oc, ot = _codes(getattr(segs, "owners", None) or [None] * n)
    sc, st = _codes(getattr(segs, "styles", None) or [None] * n)
    return Lines(arr, oc, ot, sc, st)


def _pack(segs):
    from ..geometry import linkgeom
    if isinstance(segs, (linkgeom._Owned, Lines)):
        c = coded(segs)
        return ("lines", c.arr, c.owner_codes, c.owner_table, c.style_codes, c.style_table)
    return ("plain", segs)


def _unpack(packed):
    if packed[0] == "plain":
        return packed[1]
    if packed[0] != "lines":
        raise ValueError(packed[0])  # an earlier layout: worked out again (read)
    return Lines(*packed[1:])


def pack(res):
    if len(res) == 2:  # a section's (cut, projected)
        return ("section", _pack(res[0]), _pack(res[1]))
    cuts, proj, regions, coloured, dashed = res
    return (_pack(cuts), _pack(proj), regions, {rgb: _pack(s) for rgb, s in coloured.items()}, _pack(dashed))


def unpack(packed):
    if packed[0] == "section":
        return (_unpack(packed[1]), _unpack(packed[2]))
    cuts, proj, regions, coloured, dashed = packed
    return (_unpack(cuts), _unpack(proj), regions, {rgb: _unpack(s) for rgb, s in coloured.items()}, _unpack(dashed))


def file_for(key):
    """Where the linework named by `key` (any repr-able value) is kept, or None (folder)."""
    d = folder()
    return None if d is None else d / (hashlib.sha1(repr(key).encode()).hexdigest()[:24] + ".pkl")


def read(f):
    """The linework kept in `f`, or None."""
    try:
        with f.open("rb") as fh:
            return unpack(pickle.load(fh))
    except Exception:  # noqa: BLE001 - absent, cut off, or of another layout: worked out again
        return None


def limit():
    """Bytes a model's kept linework may take (RVT_PRT_VIEWS_MB), 0 for none kept."""
    try:
        return max(0, int(float(os.environ.get("RVT_PRT_VIEWS_MB", "1024")) * 1e6))
    except ValueError:
        return int(1024e6)


_SIZE = {}  # {folder: bytes it holds, as this process last found it and has written since}


def _trim(d, cap):
    """Remove the files of `d` used longest ago till it holds 90% of `cap` at most; what it holds then."""
    files = []
    for e in os.scandir(d):
        try:
            if e.name.endswith(".pkl"):
                st = e.stat()
                files.append((st.st_mtime_ns, st.st_size, e.path))
        except OSError:
            pass  # removed meanwhile by another sheet's process
    total = sum(f[1] for f in files)
    if total > cap:
        for _t, size, path in sorted(files):
            if total <= 0.9 * cap:
                break
            try:
                os.unlink(path)
                total -= size
            except OSError:
                pass
    return total


def write(f, res):
    """Keep `res` (plan_lines' five, or sections.lines' two) as `f`, whole or not at all, the folder
    then trimmed to limit(); a full disk is no error."""
    cap = limit()
    if not cap:
        return
    try:
        data = pickle.dumps(pack(res), protocol=pickle.HIGHEST_PROTOCOL)
        tmp = f.with_name(f"{f.name}.{os.getpid()}.tmp")
        tmp.write_bytes(data)
        os.replace(tmp, f)
        d = f.parent
        if d not in _SIZE:
            _SIZE[d] = _trim(d, cap)
        else:
            _SIZE[d] += len(data)
            if _SIZE[d] > cap:
                _SIZE[d] = _trim(d, cap)
    except OSError:
        pass


def _empty(res):
    return all(len(x) == 0 for x in res)


def kept(key, compute, keep_empty=True):
    """compute() (plan_lines' five, or sections.lines' two), read from disk where this `key` was
    worked out before. A result with nothing in it is not kept unless `keep_empty`."""
    f = file_for(key)
    if f is None:
        return compute()
    res = read(f) if f.exists() else None
    if res is None:
        res = compute()
        if keep_empty or not _empty(res):
            write(f, res)
    else:
        try:
            os.utime(f)  # used: kept longest (_trim)
        except OSError:
            pass
    return res
