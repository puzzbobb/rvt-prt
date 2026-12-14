//! Planar faces' trimmed (u, v) regions triangulated: savedgraphics._triangulate's batch.
//!
//! Each region (a polygon or several, holes by even-odd) is a constrained Delaunay triangulation
//! of its rings' points with every ring edge a constraint (spade), its triangles those reached
//! from outside across an odd count of ring edges. GEOS's constrained_delaunay_triangles, which
//! the Python side calls without the extension, triangulates the same region: the triangles cover
//! the same area, and differ only where a region's points are cocircular (a rectangle's two
//! diagonals). It runs about 60 times slower in the browser version than natively (78.8 s of
//! 11,187 regions in Snowdon HVAC's first print with its six links).

use pyo3::prelude::*;
use pyo3::types::PyBytes;
use spade::{ConstrainedDelaunayTriangulation, Point2, Triangulation};
use std::collections::VecDeque;

type Cdt = ConstrainedDelaunayTriangulation<Point2<f64>>;

/// One region's triangles [x0, y0, x1, y1, x2, y2, ...] (counter-clockwise), or None where its
/// points do not triangulate (a coordinate not finite or out of range).
fn region(rings: &[&[f64]]) -> Option<Vec<f64>> {
    let mut cdt = Cdt::new();
    for ring in rings {
        let mut handles = Vec::with_capacity(ring.len() / 2);
        for p in ring.chunks_exact(2) {
            if !p[0].is_finite() || !p[1].is_finite() {
                return None;
            }
            handles.push(cdt.insert(Point2::new(p[0], p[1])).ok()?);
        }
        for k in 0..handles.len() {
            let (a, b) = (handles[k], handles[(k + 1) % handles.len()]);
            if a != b {
                cdt.add_constraint_and_split(a, b, |p| p);
            }
        }
    }
    // each inner face's parity: the count of ring edges crossed from outside, even or odd
    let mut parity: Vec<Option<bool>> = vec![None; cdt.num_all_faces()];
    let mut queue = VecDeque::new();
    for e in cdt.directed_edges() {
        if e.face().is_outer() {
            if let Some(inner) = e.rev().face().as_inner() {
                let i = inner.fix().index();
                if parity[i].is_none() {
                    parity[i] = Some(e.is_constraint_edge());
                    queue.push_back(inner);
                }
            }
        }
    }
    while let Some(face) = queue.pop_front() {
        let odd = parity[face.fix().index()].unwrap_or(false);
        for e in face.adjacent_edges() {
            if let Some(next) = e.rev().face().as_inner() {
                let i = next.fix().index();
                if parity[i].is_none() {
                    parity[i] = Some(odd ^ e.is_constraint_edge());
                    queue.push_back(next);
                }
            }
        }
    }
    let mut out = Vec::new();
    for face in cdt.inner_faces() {
        if parity[face.fix().index()] == Some(true) {
            for v in face.vertices() {
                let p = v.position();
                out.push(p.x);
                out.push(p.y);
            }
        }
    }
    Some(out)
}

/// A region's points (shapely's get_coordinates of a polygon or multipolygon: each ring closed,
/// its first point again at its end) as its open rings; None where a ring is not closed.
fn rings_of(xy: &[f64]) -> Option<Vec<&[f64]>> {
    let mut out = Vec::new();
    let mut at = 0;
    while at < xy.len() {
        let (x, y) = (xy[at], xy[at + 1]);
        let close = (at + 6..xy.len()).step_by(2).find(|&k| xy[k] == x && xy[k + 1] == y)?;
        out.push(&xy[at..close]);
        at = close + 2;
    }
    Some(out)
}

/// (triangles as bytes (T, 3, 2) f64, each region's count of triangles, -1 where it does not
/// triangulate): of the regions whose points are `coords` ((N, 2) f64 as bytes; each region's
/// rings in turn, each closed), `region_points` the points of each region in turn.
#[pyfunction]
pub fn triangulate<'py>(py: Python<'py>, coords: &[u8], region_points: Vec<usize>) -> PyResult<(Bound<'py, PyBytes>, Vec<i64>)> {
    let xy: Vec<f64> = coords.chunks_exact(8).map(|c| f64::from_le_bytes(c.try_into().unwrap())).collect();
    if region_points.iter().sum::<usize>() * 2 != xy.len() {
        return Err(pyo3::exceptions::PyValueError::new_err("triangulate: counts do not match the points"));
    }
    let (out, counts) = py.detach(|| {
        let (mut out, mut counts) = (Vec::new(), Vec::with_capacity(region_points.len()));
        let mut at = 0;
        for n in &region_points {
            match rings_of(&xy[at..at + 2 * n]).and_then(|rings| region(&rings)) {
                Some(t) => {
                    counts.push((t.len() / 6) as i64);
                    out.extend(t);
                }
                None => counts.push(-1),
            }
            at += 2 * n;
        }
        (out, counts)
    });
    let bytes: Vec<u8> = out.iter().flat_map(|v| v.to_le_bytes()).collect();
    Ok((PyBytes::new(py, &bytes), counts))
}
