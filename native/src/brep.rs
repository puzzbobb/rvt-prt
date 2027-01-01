//! A family solid's B-rep walked in Rust: `rvt_prt.elements.savedgraphics`'s `_face_rings` and
//! `_solid_edges`, over the objects the record reader made (`Obj` and `Ptr` named tuples).
//!
//! A `BRep` is made once for a symbol's graph. `rings(gi)` gives each face of the solid `gi` its
//! loops as closed (u, v) rings, `edges(gi)` every edge of it as an xyz polyline: the numbers the
//! Python code makes, in the same order of operations (numpy's `@` is the fused multiply-add
//! chain its BLAS uses; sin, cos and tan are the C library's, as numpy's are). Either is None
//! where the Python code would fail in a way other than the few it expects (a face it skips, a
//! surface it does without), for Python to do that solid itself.
use std::collections::{HashMap, HashSet};
use std::rc::Rc;

use pyo3::exceptions::{PyIndexError, PyKeyError};
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyDict, PyList, PyTuple};

/// savedgraphics.STEP: the angle step along curved edges and surfaces.
const STEP: f64 = std::f64::consts::PI / 32.0;

/// Why a walk stopped. `Key`: what the Python code catches where it walks a face (a KeyError,
/// IndexError or ValueError: the face is skipped, a neighbour's surface done without). `Other`:
/// anything else, for which the solid goes back to Python.
#[derive(Clone, Copy, Debug)]
enum E {
    Key,
    Other,
}

type R<T> = Result<T, E>;

/// A solid's faces with rings: their indices, each one's count of rings, each ring's count of
/// points, the rings' (u, v) points.
type Rings = (Vec<usize>, Vec<usize>, Vec<usize>, Vec<f64>);

fn py_err(py: Python<'_>, e: PyErr) -> E {
    if e.is_instance_of::<PyKeyError>(py) || e.is_instance_of::<PyIndexError>(py) {
        E::Key
    } else {
        E::Other
    }
}

type V3 = [f64; 3];

#[derive(Clone)]
enum Curve {
    Line { o: V3, d: V3 },
    Arc { c: V3, x: V3, y: V3, r: f64 },
    Ellipse { c: V3, x: V3, y: V3, xl: f64, yl: f64 },
}

/// savedgraphics._profile: a surface's profile curve, `lo` and `hi` its end parameters.
#[derive(Clone)]
struct Profile {
    curve: Curve,
    lo: f64,
    hi: f64,
}

impl Profile {
    fn at(&self, t: f64) -> V3 {
        let mut p = [0.0; 3];
        match &self.curve {
            Curve::Line { o, d } => {
                for k in 0..3 {
                    p[k] = o[k] + t * d[k];
                }
            }
            Curve::Arc { c, x, y, r } => {
                let (ct, st) = (t.cos(), t.sin());
                for k in 0..3 {
                    p[k] = c[k] + r * (ct * x[k] + st * y[k]);
                }
            }
            Curve::Ellipse { c, x, y, xl, yl } => {
                let (a, b) = (xl * t.cos(), yl * t.sin());
                for k in 0..3 {
                    p[k] = c[k] + a * x[k] + b * y[k];
                }
            }
        }
        p
    }
}

/// savedgraphics._Surface.
enum Surf {
    Plane { o: V3, x: V3, y: V3 },
    Cyl { c: V3, x: V3, y: V3, z: V3, r: Option<f64> },
    Cone { c: V3, x: V3, y: V3, z: V3, r: f64, sin: f64, cos: f64 },
    Rev { c: V3, x: V3, y: V3, z: V3, p: Profile },
    Ruled { p1: Profile, p2: Profile },
}

impl Surf {
    fn curved(&self) -> bool {
        !matches!(self, Surf::Plane { .. })
    }

    fn eval(&self, u: f64, v: f64) -> R<V3> {
        let mut p = [0.0; 3];
        match self {
            Surf::Plane { o, x, y } => {
                for k in 0..3 {
                    p[k] = o[k] + u * x[k] + v * y[k];
                }
            }
            Surf::Cyl { c, x, y, z, r } => {
                let r = r.ok_or(E::Other)?;
                let (cu, su) = (u.cos(), u.sin());
                for k in 0..3 {
                    p[k] = c[k] + r * (cu * x[k] + su * y[k]) + v * z[k];
                }
            }
            Surf::Cone { c, x, y, z, r, sin, cos } => {
                // v runs along the cone's side
                let rad = r + v * sin;
                let (cu, su) = (u.cos(), u.sin());
                for k in 0..3 {
                    p[k] = c[k] + rad * (cu * x[k] + su * y[k]) + v * cos * z[k];
                }
            }
            Surf::Rev { c, x, y, z, p: prof } => {
                let q = prof.at(v);
                let (cu, su) = (u.cos(), u.sin());
                let lx = q[0] * cu - q[1] * su;
                let ly = q[0] * su + q[1] * cu;
                for k in 0..3 {
                    p[k] = c[k] + lx * x[k] + ly * y[k] + q[2] * z[k];
                }
            }
            Surf::Ruled { p1, p2 } => {
                let a = p1.at(p1.lo + u * (p1.hi - p1.lo));
                let b = p2.at(p2.lo + u * (p2.hi - p2.lo));
                for k in 0..3 {
                    p[k] = a[k] * (1.0 - v) + b[k] * v;
                }
            }
        }
        Ok(p)
    }
}

/// savedgraphics._densify: points added every STEP of parameter, in its order of operations.
fn densify(uv: Vec<[f64; 2]>, rev: bool) -> R<Vec<[f64; 2]>> {
    if uv.len() < 2 {
        return Ok(uv);
    }
    let mut out = Vec::with_capacity(uv.len());
    out.push(uv[0]);
    for w in uv.windows(2) {
        let ([a0, a1], [b0, b1]) = (w[0], w[1]);
        let (du, dv) = (b0 - a0, b1 - a1);
        let mut d = du.abs();
        if rev && dv.abs() > d {
            d = dv.abs();
        }
        let n = (d / STEP).ceil();
        if !n.is_finite() || n > 1e7 {
            return Err(E::Other); // math.ceil fails on NaN and infinity
        }
        let k = (n as i64).max(1);
        let r = 1.0 / k as f64;
        for j in 1..k {
            let t = j as f64 * r;
            out.push([a0 + t * du, a1 + t * dv]);
        }
        out.push([a0 + du, a1 + dv]);
    }
    Ok(out)
}

/// savedgraphics._chain: segments joined end to end into a ring, or None.
fn chain(segs: &[Vec<[f64; 2]>]) -> Option<Vec<[f64; 2]>> {
    let first = segs.first()?;
    for rev in [false, true] {
        let mut out: Vec<[f64; 2]> = if rev { first.iter().rev().copied().collect() } else { first.clone() };
        let mut ok = true;
        for s in &segs[1..] {
            let [lx, ly] = *out.last()?;
            let (a, b) = (s[0], s[s.len() - 1]);
            if (lx - a[0]).hypot(ly - a[1]) < 1e-6 {
                out.extend_from_slice(&s[1..]);
            } else if (lx - b[0]).hypot(ly - b[1]) < 1e-6 {
                out.extend(s[..s.len() - 1].iter().rev().copied());
            } else {
                ok = false;
                break;
            }
        }
        if ok && out.len() >= 3 {
            return Some(out);
        }
    }
    None
}

fn num(v: &Bound<'_, PyAny>) -> R<f64> {
    if v.is_none() {
        return Err(E::Other);
    }
    v.extract::<f64>().map_err(|_| E::Other)
}

fn vec3(v: &Bound<'_, PyAny>) -> R<V3> {
    let l = v.cast::<PyList>().map_err(|_| E::Other)?;
    if l.len() != 3 {
        return Err(E::Other);
    }
    Ok([num(&l.get_item(0).map_err(|_| E::Other)?)?, num(&l.get_item(1).map_err(|_| E::Other)?)?,
        num(&l.get_item(2).map_err(|_| E::Other)?)?])
}

fn pair(v: &Bound<'_, PyAny>) -> R<[f64; 2]> {
    let l = v.cast::<PyList>().map_err(|_| E::Other)?;
    if l.len() != 2 {
        return Err(E::Other);
    }
    Ok([num(&l.get_item(0).map_err(|_| E::Other)?)?, num(&l.get_item(1).map_err(|_| E::Other)?)?])
}

/// `d[key]`, a KeyError a `Key`.
fn field<'py>(d: &Bound<'py, PyDict>, key: &str) -> R<Bound<'py, PyAny>> {
    d.get_item(key).map_err(|_| E::Other)?.ok_or(E::Key)
}

/// `v[i]` (a list's item or a dict's value), Python's errors told apart.
fn item<'py>(v: &Bound<'py, PyAny>, i: impl IntoPyObject<'py>) -> R<Bound<'py, PyAny>> {
    v.get_item(i).map_err(|e| py_err(v.py(), e))
}

#[pyclass(unsendable, module = "rvt_prt._native")]
pub struct BRep {
    objects: Py<PyList>,
    edges: Py<PyDict>,
    ptr_type: Py<PyAny>,
    tokens: Option<HashMap<i64, usize>>,
    /// each face's surface (savedgraphics._surface), or why it has none
    surfaces: HashMap<usize, Result<Rc<Surf>, E>>,
}

impl BRep {
    fn obj<'py>(&self, py: Python<'py>, i: usize) -> R<(String, Bound<'py, PyDict>)> {
        let o = self.objects.bind(py).get_item(i).map_err(|_| E::Other)?;
        let t = o.cast::<PyTuple>().map_err(|_| E::Other)?;
        let name: String = t.get_item(1).map_err(|_| E::Other)?.extract().map_err(|_| E::Other)?;
        let fields = t.get_item(3).map_err(|_| E::Other)?.cast_into::<PyDict>().map_err(|_| E::Other)?;
        Ok((name, fields))
    }

    /// objgraph.Graph.target
    fn target(&mut self, py: Python<'_>, source: usize, ptr: &Bound<'_, PyAny>) -> R<Option<usize>> {
        if !ptr.is_instance(self.ptr_type.bind(py)).map_err(|_| E::Other)? {
            return Ok(None);
        }
        let t = ptr.cast::<PyTuple>().map_err(|_| E::Other)?;
        let token = t.get_item(0).map_err(|_| E::Other)?;
        if !token.is_truthy().map_err(|_| E::Other)? {
            return Ok(None);
        }
        let token: i64 = token.extract().map_err(|_| E::Other)?;
        let key = (source, t.get_item(2).map_err(|_| E::Other)?);
        if let Some(hit) = self.edges.bind(py).get_item(key).map_err(|_| E::Other)? {
            if hit.is_none() {
                return Ok(None);
            }
            // a target queued but never read, past the end of a partial graph: none
            let hit: usize = hit.extract().map_err(|_| E::Other)?;
            return Ok((hit < self.objects.bind(py).len()).then_some(hit));
        }
        if token == 0xFFFF_FFFF {
            return Ok(None);
        }
        if self.tokens.is_none() {
            let mut map = HashMap::new();
            for (i, o) in self.objects.bind(py).iter().enumerate() {
                if let Ok(t) = o.get_item(2).and_then(|t| t.extract::<i64>()) {
                    map.entry(t).or_insert(i);
                }
            }
            self.tokens = Some(map);
        }
        Ok(self.tokens.as_ref().and_then(|m| m.get(&token).copied()))
    }

    fn targets(&mut self, py: Python<'_>, source: usize, ptrs: &Bound<'_, PyAny>) -> R<Vec<Option<usize>>> {
        let l = ptrs.cast::<PyList>().map_err(|_| E::Other)?;
        let mut out = Vec::with_capacity(l.len());
        for p in l.iter() {
            out.push(self.target(py, source, &p)?);
        }
        Ok(out)
    }

    /// savedgraphics._faces
    fn faces(&mut self, py: Python<'_>, gi: usize) -> R<Vec<usize>> {
        let (_, f) = self.obj(py, gi)?;
        let Some(ptrs) = f.get_item("m_pFaces").map_err(|_| E::Other)? else { return Ok(vec![]) };
        Ok(self.targets(py, gi, &ptrs)?.into_iter().flatten().collect())
    }

    fn profile(&mut self, py: Python<'_>, i: Option<usize>) -> R<Profile> {
        let i = i.ok_or(E::Key)?; // _profile(None): None, a ValueError
        let (name, f) = self.obj(py, i)?;
        let curve = match name.as_str() {
            "GLine" => Curve::Line { o: vec3(&field(&f, "m_origin")?)?, d: vec3(&field(&f, "m_dirVec")?)? },
            "GArc" => Curve::Arc {
                c: vec3(&field(&f, "m_center")?)?,
                x: vec3(&field(&f, "m_xVec")?)?,
                y: vec3(&field(&f, "m_yVec")?)?,
                r: num(&field(&f, "m_radius")?)?,
            },
            "GEllipse" => Curve::Ellipse {
                c: vec3(&field(&f, "m_center")?)?,
                x: vec3(&field(&f, "m_xVec")?)?,
                y: vec3(&field(&f, "m_yVec")?)?,
                // read when evaluated in Python: missing, it fails where it is used
                xl: num(&field(&f, "m_xLen").map_err(|_| E::Other)?)?,
                yl: num(&field(&f, "m_yLen").map_err(|_| E::Other)?)?,
            },
            _ => return Err(E::Key),
        };
        let ends = field(&f, "m_endParams")?;
        let ends = ends.cast::<PyList>().map_err(|_| E::Other)?;
        if ends.len() != 2 {
            return Err(E::Key); // unpacking: a ValueError
        }
        let lo = num(&ends.get_item(0).map_err(|_| E::Other)?)?;
        let hi = num(&ends.get_item(1).map_err(|_| E::Other)?)?;
        Ok(Profile { curve, lo, hi })
    }

    fn make_surface(&mut self, py: Python<'_>, si: usize) -> R<Surf> {
        let (name, f) = self.obj(py, si)?;
        let v = |k: &str| -> R<V3> { vec3(&field(&f, k)?) };
        Ok(match name.as_str() {
            "Plane" => Surf::Plane { o: v("m_origin")?, x: v("m_xVec")?, y: v("m_yVec")? },
            "CylSurf" | "ConeSurf" => {
                let (c, x, y, z) = (v("m_center")?, v("m_xVec")?, v("m_yVec")?, v("m_zVec")?);
                let opt = |k: &str| -> R<Option<f64>> {
                    match f.get_item(k).map_err(|_| E::Other)? {
                        Some(x) if !x.is_none() => Ok(Some(num(&x)?)),
                        _ => Ok(None),
                    }
                };
                let (r, half) = (opt("m_radius")?, opt("m_halfAngle")?);
                if name == "CylSurf" {
                    Surf::Cyl { c, x, y, z, r }
                } else {
                    // `(self.r or 0.0)` and `self.half or 0.0`
                    let half = half.unwrap_or(0.0);
                    Surf::Cone { c, x, y, z, r: r.unwrap_or(0.0), sin: half.sin(), cos: half.cos() }
                }
            }
            "SurfRev" => {
                let (c, x, y, z) = (v("m_center")?, v("m_xVec")?, v("m_yVec")?, v("m_zVec")?);
                let ptr = field(&f, "m_pProfileCurve")?;
                let t = self.target(py, si, &ptr)?;
                Surf::Rev { c, x, y, z, p: self.profile(py, t)? }
            }
            "RuledSurf" => {
                let p1 = field(&f, "m_pProfileCurve1")?;
                let p2 = field(&f, "m_pProfileCurve2")?;
                let (t1, t2) = (self.target(py, si, &p1)?, self.target(py, si, &p2)?);
                Surf::Ruled { p1: self.profile(py, t1)?, p2: self.profile(py, t2)? }
            }
            _ => return Err(E::Key), // ValueError("surface ...")
        })
    }

    /// savedgraphics._surface: the surface of face `fi`.
    fn surface(&mut self, py: Python<'_>, fi: usize) -> R<Rc<Surf>> {
        if let Some(s) = self.surfaces.get(&fi) {
            return s.clone();
        }
        let s = (|| {
            let (_, f) = self.obj(py, fi)?;
            let ptr = field(&f, "m_pSurf")?;
            let si = self.target(py, fi, &ptr)?.ok_or(E::Other)?; // _Surface(g, None): a TypeError
            Ok(Rc::new(self.make_surface(py, si)?))
        })();
        self.surfaces.insert(fi, s.clone());
        s
    }

    /// savedgraphics._edge_uv_list
    fn edge_uv(&self, e: &Bound<'_, PyDict>, side: usize) -> R<Vec<[f64; 2]>> {
        let ends = field(e, "m_firstAndLastEdgePnts")?;
        let inner = field(e, "m_interiorEdgePnts")?;
        let inner = inner.cast::<PyList>().map_err(|_| E::Other)?;
        let mut pts = Vec::with_capacity(inner.len() + 2);
        pts.push(pair(&item(&item(&item(&ends, 0)?, "uv")?, side)?)?);
        for p in inner.iter() {
            pts.push(pair(&item(&item(&p, "uv")?, side)?)?);
        }
        pts.push(pair(&item(&item(&item(&ends, 1)?, "uv")?, side)?)?);
        Ok(pts)
    }

    /// An Edge's faces, and the side of it face `fi` is on (0 where it is on neither).
    fn sides(&mut self, py: Python<'_>, ei: usize, e: &Bound<'_, PyDict>, fi: usize) -> R<(Vec<Option<usize>>, usize)> {
        let faces = field(e, "m_pFace")?;
        let sides = self.targets(py, ei, &faces)?;
        let side = sides.iter().position(|&s| s == Some(fi)).unwrap_or(0);
        Ok((sides, side))
    }

    fn next_edge(&mut self, py: Python<'_>, ei: usize, e: &Bound<'_, PyDict>, side: usize) -> R<Option<usize>> {
        let next = field(e, "m_next")?;
        let ptr = item(&next, side)?;
        self.target(py, ei, &ptr)
    }

    /// savedgraphics._face_rings
    fn face_rings(&mut self, py: Python<'_>, fi: usize, surf: &Surf) -> R<Vec<Vec<[f64; 2]>>> {
        let (_, f) = self.obj(py, fi)?;
        let mut li = self.target(py, fi, &field(&f, "m_pFirstLoop")?)?;
        let mut loops = HashSet::new();
        let mut rings = vec![];
        while let Some(l) = li {
            if !loops.insert(l) {
                break;
            }
            let (_, lo) = self.obj(py, l)?;
            let mut segs = vec![];
            let mut cur = self.target(py, l, &field(&lo, "m_next")?)?;
            let mut seen = HashSet::new();
            while let Some(c) = cur {
                if c == l || !seen.insert(c) {
                    break;
                }
                let (name, e) = self.obj(py, c)?;
                if name != "Edge" {
                    return Err(E::Other);
                }
                let (sides, side) = self.sides(py, c, &e, fi)?;
                let mut uv = self.edge_uv(&e, side)?;
                let other = if sides.len() == 2 { sides[1 - side] } else { None };
                if let (Surf::Plane { o, x, y }, Some(other)) = (surf, other) {
                    let os = match self.surface(py, other) {
                        Ok(s) => Some(s),
                        Err(E::Key) => None,
                        Err(E::Other) => return Err(E::Other),
                    };
                    if let Some(os) = os.filter(|s| s.curved()) {
                        // refined on the curved neighbour, back into the plane: numpy's d @ x
                        let xx = x[2].mul_add(x[2], x[1].mul_add(x[1], x[0] * x[0]));
                        let yy = y[2].mul_add(y[2], y[1].mul_add(y[1], y[0] * y[0]));
                        let pts = densify(self.edge_uv(&e, 1 - side)?, matches!(*os, Surf::Rev { .. }))?;
                        uv = Vec::with_capacity(pts.len());
                        for [u, v] in pts {
                            let p = os.eval(u, v)?;
                            let d = [p[0] - o[0], p[1] - o[1], p[2] - o[2]];
                            let du = d[2].mul_add(x[2], d[1].mul_add(x[1], d[0] * x[0]));
                            let dv = d[2].mul_add(y[2], d[1].mul_add(y[1], d[0] * y[0]));
                            uv.push([du / xx, dv / yy]);
                        }
                    }
                } else if surf.curved() {
                    uv = densify(uv, matches!(surf, Surf::Rev { .. }))?;
                }
                segs.push(uv);
                cur = self.next_edge(py, c, &e, side)?;
            }
            if let Some(ring) = chain(&segs) {
                rings.push(ring);
            }
            li = self.target(py, l, &field(&lo, "m_nextLoop")?)?;
        }
        Ok(rings)
    }

    /// savedgraphics._loop_edges
    fn loop_edges(&mut self, py: Python<'_>, fi: usize) -> R<Vec<usize>> {
        let (_, f) = self.obj(py, fi)?;
        let mut li = self.target(py, fi, &field(&f, "m_pFirstLoop")?)?;
        let (mut out, mut loops) = (vec![], HashSet::new());
        while let Some(l) = li {
            if !loops.insert(l) {
                break;
            }
            let (_, lo) = self.obj(py, l)?;
            let mut cur = self.target(py, l, &field(&lo, "m_next")?)?;
            let mut seen = HashSet::new();
            while let Some(c) = cur {
                if c == l || !seen.insert(c) {
                    break;
                }
                let (name, e) = self.obj(py, c)?;
                if name != "Edge" {
                    break;
                }
                out.push(c);
                let (_, side) = self.sides(py, c, &e, fi)?;
                cur = self.next_edge(py, c, &e, side)?;
            }
            li = self.target(py, l, &field(&lo, "m_nextLoop")?)?;
        }
        Ok(out)
    }

    fn solid_rings(&mut self, py: Python<'_>, gi: usize) -> R<Rings> {
        let (mut faces, mut counts, mut lengths, mut coords) = (vec![], vec![], vec![], vec![]);
        for fi in self.faces(py, gi)? {
            let surf = match self.surface(py, fi) {
                Ok(s) => s,
                Err(E::Key) => continue,
                Err(E::Other) => return Err(E::Other),
            };
            let rings = match self.face_rings(py, fi, &surf) {
                Ok(r) => r,
                Err(E::Key) => continue,
                Err(E::Other) => return Err(E::Other),
            };
            if rings.is_empty() {
                continue;
            }
            faces.push(fi);
            counts.push(rings.len());
            for r in rings {
                lengths.push(r.len());
                coords.extend(r.into_iter().flatten());
            }
        }
        Ok((faces, counts, lengths, coords))
    }

    fn solid_edges(&mut self, py: Python<'_>, gi: usize) -> R<(Vec<usize>, Vec<f64>)> {
        let (mut done, mut lengths, mut coords) = (HashSet::new(), vec![], vec![]);
        for fi in self.faces(py, gi)? {
            for ei in self.loop_edges(py, fi)? {
                if !done.insert(ei) {
                    continue;
                }
                let (_, e) = self.obj(py, ei)?;
                let sides = self.targets(py, ei, &field(&e, "m_pFace")?)?;
                let mut best: Option<(usize, Rc<Surf>)> = None;
                for (side, face) in sides.iter().enumerate() {
                    let Some(face) = *face else { continue };
                    let s = match self.surface(py, face) {
                        Ok(s) => s,
                        Err(E::Key) => continue,
                        Err(E::Other) => return Err(E::Other),
                    };
                    if best.as_ref().is_none_or(|b| s.curved() && !b.1.curved()) {
                        best = Some((side, s));
                    }
                }
                let Some((side, s)) = best else { continue };
                let mut uv = self.edge_uv(&e, side)?;
                if s.curved() {
                    uv = densify(uv, matches!(*s, Surf::Rev { .. }))?;
                }
                lengths.push(uv.len());
                for [u, v] in uv {
                    coords.extend(s.eval(u, v)?);
                }
            }
        }
        Ok((lengths, coords))
    }
}

fn floats<'py>(py: Python<'py>, v: &[f64]) -> Bound<'py, PyBytes> {
    let mut b = Vec::with_capacity(v.len() * 8);
    for x in v {
        b.extend_from_slice(&x.to_ne_bytes());
    }
    PyBytes::new(py, &b)
}

#[pymethods]
impl BRep {
    /// A graph's B-rep: its objects and edges (objgraph.Graph) and the Ptr named tuple.
    #[new]
    fn new(objects: Bound<'_, PyList>, edges: Bound<'_, PyDict>, ptr_type: Bound<'_, PyAny>) -> Self {
        BRep { objects: objects.unbind(), edges: edges.unbind(), ptr_type: ptr_type.unbind(), tokens: None, surfaces: HashMap::new() }
    }

    /// The faces of solid `gi` with rings, as (face indices, each one's count of rings, each
    /// ring's count of points, the rings' (u, v) points as float64 bytes); None for Python to walk.
    #[allow(clippy::type_complexity)]
    fn rings<'py>(&mut self, py: Python<'py>, gi: usize)
        -> Option<(Vec<usize>, Vec<usize>, Vec<usize>, Bound<'py, PyBytes>)> {
        let (faces, counts, lengths, coords) = self.solid_rings(py, gi).ok()?;
        Some((faces, counts, lengths, floats(py, &coords)))
    }

    /// Every edge of solid `gi` as an xyz polyline: (each one's count of points, their points as
    /// float64 bytes); None for Python to walk.
    fn edges<'py>(&mut self, py: Python<'py>, gi: usize) -> Option<(Vec<usize>, Bound<'py, PyBytes>)> {
        let (lengths, coords) = self.solid_edges(py, gi).ok()?;
        Some((lengths, floats(py, &coords)))
    }
}
