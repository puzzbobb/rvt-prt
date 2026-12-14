//! Spans of a family's lines inside the triangles of its solids that may hide them:
//! savedgraphics._covered's pairs and hit test.
//!
//! savedgraphics._covered tries each (segment, triangle) pair whose boxes meet (an STRtree of the
//! triangles' boxes), of the solids `over` says may hide the segment, and keeps the parameter span
//! of the segment strictly inside the triangle, inset. In numpy that is a tree, a query and a dozen
//! array operations over every pair, per symbol: 13 of the 58 s Snowdon HVAC's plans of its six
//! links took in the browser version's first print. Here it is one pass a segment.
//!
//! The numbers are numpy's: each triangle turned anticlockwise and its edge normals made as
//! _covered makes them, each product, sum and quotient in its order (no fused multiply-add), NaNs
//! dropping a pair as they do there. A segment's spans come in the order of its solids and their
//! triangles, not the tree's; _uncovered_parts sorts them, to the same parts.

use pyo3::prelude::*;
use pyo3::types::PyBytes;

fn f64s(b: &[u8]) -> Vec<f64> {
    b.chunks_exact(8).map(|c| f64::from_le_bytes(c.try_into().unwrap())).collect()
}

/// A triangle as _covered keeps it: anticlockwise corners, inward unit edge normals, box.
struct Tri {
    p: [[f64; 2]; 3],
    n: [[f64; 2]; 3],
    lo: [f64; 2],
    hi: [f64; 2],
}

/// The triangle (corners [x0, y0, x1, y1, x2, y2]), or None where it is edge-on (twice its area
/// 1e-10 or less).
fn tri(c: &[f64]) -> Option<Tri> {
    let mut p = [[c[0], c[1]], [c[2], c[3]], [c[4], c[5]]];
    let (e1, e2) = ([p[1][0] - p[0][0], p[1][1] - p[0][1]], [p[2][0] - p[0][0], p[2][1] - p[0][1]]);
    let a2 = e1[0] * e2[1] - e1[1] * e2[0];
    if !(a2.abs() > 1e-10) {
        return None;
    }
    if a2 < 0.0 {
        p.swap(0, 2); // t[:, ::-1]
    }
    let mut n = [[0.0; 2]; 3];
    for j in 0..3 {
        let q = p[(j + 1) % 3];
        let edge = [q[0] - p[j][0], q[1] - p[j][1]];
        let v = [-edge[1], edge[0]];
        let norm = (v[0] * v[0] + v[1] * v[1]).sqrt();
        n[j] = [v[0] / norm, v[1] / norm];
    }
    let lo = [p[0][0].min(p[1][0]).min(p[2][0]), p[0][1].min(p[1][1]).min(p[2][1])];
    let hi = [p[0][0].max(p[1][0]).max(p[2][0]), p[0][1].max(p[1][1]).max(p[2][1])];
    Some(Tri { p, n, lo, hi })
}

/// The span (lo, hi) of the segment p + s d, 0 <= s <= 1, strictly inside the triangle inset by
/// `inset`, or None.
fn span(p: [f64; 2], d: [f64; 2], t: &Tri, inset: f64) -> Option<(f64, f64)> {
    let (mut lo, mut hi) = (f64::NEG_INFINITY, f64::INFINITY);
    let mut outside = false;
    for j in 0..3 {
        let nn = t.n[j];
        let nd = nn[0] * d[0] + nn[1] * d[1];
        let c = inset - (nn[0] * (p[0] - t.p[j][0]) + nn[1] * (p[1] - t.p[j][1]));
        let r = c / nd;
        // np.max / np.min over the three: a NaN among them is the result
        if nd > 0.0 {
            lo = if r.is_nan() || lo.is_nan() { f64::NAN } else { lo.max(r) };
        } else if nd < 0.0 {
            hi = if r.is_nan() || hi.is_nan() { f64::NAN } else { hi.min(r) };
        }
        outside |= nd.abs() <= 1e-15 && c >= 0.0;
    }
    // np.maximum(lo, 0.0) / np.minimum(hi, 1.0) keep a NaN
    let lo = if lo.is_nan() { lo } else { lo.max(0.0) };
    let hi = if hi.is_nan() { hi } else { hi.min(1.0) };
    if !outside && hi > lo {
        Some((lo, hi))
    } else {
        None
    }
}

/// (spans (k, 2) f64 as bytes, by segment; `at` (s + 1) with segment j's spans at
/// spans[at[j]:at[j + 1]]) of the segments `segs` ((s, 2, 2) f64 as bytes) inside the triangles of
/// the solids `over` ((s, n) bool as bytes) says may hide them; solid k's triangles are
/// tris[starts[k]:starts[k + 1]] of `tris` ((m, 3, 2) f64 as bytes).
#[pyfunction]
pub fn covered_spans<'py>(py: Python<'py>, segs: &[u8], over: &[u8], tris: &[u8], starts: Vec<usize>, inset: f64)
                          -> PyResult<(Bound<'py, PyBytes>, Vec<i64>)> {
    let (segs, tris) = (f64s(segs), f64s(tris));
    let (s, k) = (segs.len() / 4, starts.len().saturating_sub(1));
    if over.len() != s * k || starts.last().copied().unwrap_or(0) * 6 != tris.len() {
        return Err(pyo3::exceptions::PyValueError::new_err("covered_spans: sizes do not match"));
    }
    let (spans, at) = py.detach(|| {
        let solids: Vec<Vec<Tri>> = (0..k).map(|j| tris[starts[j] * 6..starts[j + 1] * 6].chunks_exact(6).filter_map(tri).collect()).collect();
        let (mut spans, mut at) = (Vec::new(), Vec::with_capacity(s + 1));
        at.push(0i64);
        for i in 0..s {
            let g = &segs[i * 4..i * 4 + 4];
            let (p, d) = ([g[0], g[1]], [g[2] - g[0], g[3] - g[1]]);
            let (lo, hi) = ([g[0].min(g[2]), g[1].min(g[3])], [g[0].max(g[2]), g[1].max(g[3])]);
            for (j, solid) in solids.iter().enumerate() {
                if over[i * k + j] == 0 {
                    continue;
                }
                for t in solid {
                    // the boxes meet (an STRtree query's envelopes: touching counts)
                    if t.lo[0] <= hi[0] && t.hi[0] >= lo[0] && t.lo[1] <= hi[1] && t.hi[1] >= lo[1] {
                        if let Some((a, b)) = span(p, d, t, inset) {
                            spans.push(a);
                            spans.push(b);
                        }
                    }
                }
            }
            at.push((spans.len() / 2) as i64);
        }
        (spans, at)
    });
    let bytes: Vec<u8> = spans.iter().flat_map(|v| v.to_le_bytes()).collect();
    Ok((PyBytes::new(py, &bytes), at))
}
