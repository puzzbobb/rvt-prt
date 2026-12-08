//! Spans of a section's lines hidden behind triangles: sections._behind's pairs and hit test.
//!
//! sections._behind tries each (segment, triangle) pair whose boxes meet (the segment's box across
//! the view against the triangle's slab boxes, sections._boxes) and keeps, of each segment, the
//! parameter spans that lie behind a triangle and within its outline grown by `grow`. In numpy that
//! is many small array operations a block of 1,024 segments; here it is one pass a segment.
//!
//! The numbers are numpy's: each product, sum and quotient in the order sections._behind makes
//! it (no fused multiply-add), NaNs dropping a pair as they do there. Which pairs are tried does
//! not change what is found: every pair whose boxes meet is tried, once (numpy tries one once a
//! slab, to the same spans). A segment's spans are merged as sections._union merges them, offset
//! by 4 x the segment's index, so the merged ends are numpy's to the bit.

use pyo3::prelude::*;
use pyo3::types::PyBytes;
use std::collections::HashMap;

fn f64s(b: &[u8]) -> Vec<f64> {
    b.chunks_exact(8).map(|c| f64::from_le_bytes(c.try_into().unwrap())).collect()
}

fn i64s(b: &[u8]) -> Vec<i64> {
    b.chunks_exact(8).map(|c| i64::from_le_bytes(c.try_into().unwrap())).collect()
}

fn bytes_of<T: Copy, const N: usize>(v: &[T], f: impl Fn(T) -> [u8; N]) -> Vec<u8> {
    let mut out = Vec::with_capacity(v.len() * N);
    for &x in v {
        out.extend_from_slice(&f(x));
    }
    out
}

/// Cells a box covers past which it is tried against every segment, or a segment's box against
/// every box (sections._Grid.LIMIT).
const LIMIT: i64 = 4096;

struct Grid {
    origin: [f64; 2],
    cell: f64,
    n: i64,
    cells: HashMap<i64, Vec<u32>>,
    big: Vec<u32>,
}

impl Grid {
    fn new(lo: &[[f64; 2]], hi: &[[f64; 2]]) -> Grid {
        let mut origin = [f64::INFINITY; 2];
        let mut top = [f64::NEG_INFINITY; 2];
        let mut sizes: Vec<f64> = Vec::with_capacity(lo.len());
        for (a, b) in lo.iter().zip(hi) {
            for k in 0..2 {
                origin[k] = origin[k].min(a[k]);
                top[k] = top[k].max(b[k]);
            }
            sizes.push((b[0] - a[0]).max(b[1] - a[1]).max(0.0));
        }
        let extent = (top[0] - origin[0]).max(top[1] - origin[1]).max(1e-9);
        sizes.sort_by(|a, b| a.total_cmp(b));
        let median = if sizes.is_empty() { 1.0 } else { sizes[sizes.len() / 2] };
        let cell = (median * 2.0).max(extent / 65536.0).max(1e-9);
        let n = (extent / cell) as i64 + 2;
        let mut g = Grid { origin, cell, n, cells: HashMap::new(), big: Vec::new() };
        for (i, (a, b)) in lo.iter().zip(hi).enumerate() {
            let (c0, c1) = (g.at(a), g.at(b));
            if (c1[0] - c0[0] + 1) * (c1[1] - c0[1] + 1) > LIMIT {
                g.big.push(i as u32);
                continue;
            }
            for ix in c0[0]..=c1[0] {
                for iy in c0[1]..=c1[1] {
                    g.cells.entry(ix * g.n + iy).or_default().push(i as u32);
                }
            }
        }
        g
    }

    fn at(&self, p: &[f64; 2]) -> [i64; 2] {
        let f = |k: usize| (((p[k] - self.origin[k]) / self.cell).floor().max(0.0) as i64).min(self.n - 1);
        [f(0), f(1)]
    }
}

/// One pair's span of the segment (p, d) behind the triangle `t` (corners across the view, inward
/// edge normals `nn`, plane z = a x + b y + c), as sections._behind works it out; None where it
/// keeps none.
#[allow(clippy::too_many_arguments)]
fn hit(p: &[f64; 3], d: &[f64; 3], t: &[f64], nn: &[f64], plane: &[f64], grow: f64, behind: f64) -> Option<(f64, f64)> {
    let (pa, pb, pc) = (plane[0], plane[1], plane[2]);
    let dd = pa * d[0] + pb * d[1] - d[2];
    let dc = behind - (pa * p[0] + pb * p[1] + pc - p[2]);
    // np.maximum: NaN where dd is NaN, and a comparison with NaN is false
    let m = if dd.is_nan() { f64::NAN } else if dd > 0.0 { dd } else { 0.0 };
    if dc.partial_cmp(&(m + 1e-12)) != Some(std::cmp::Ordering::Less) {
        return None; // not behind it anywhere along the segment (or NaN)
    }
    let mut nd = [0.0f64; 4];
    let mut c = [0.0f64; 4];
    for k in 0..3 {
        nd[k] = nn[2 * k] * d[0] + nn[2 * k + 1] * d[1];
        c[k] = -grow - (nn[2 * k] * (p[0] - t[2 * k]) + nn[2 * k + 1] * (p[1] - t[2 * k + 1]));
    }
    nd[3] = dd;
    c[3] = dc;
    let mut lo = f64::NEG_INFINITY;
    let mut hi = f64::INFINITY;
    for k in 0..4 {
        if nd[k].abs() <= 1e-15 && c[k] >= 0.0 {
            return None;
        }
        let r = c[k] / nd[k];
        if nd[k] > 0.0 {
            if r.is_nan() {
                return None; // numpy's max: NaN, and hi > NaN is false
            }
            lo = lo.max(r);
        } else if nd[k] < 0.0 {
            if r.is_nan() {
                return None;
            }
            hi = hi.min(r);
        }
    }
    let lo = lo.max(0.0);
    let hi = hi.min(1.0);
    if hi > lo { Some((lo, hi)) } else { None }
}

/// (segment, lo, hi) as bytes (int64, float64, float64) of the merged spans of `segs` (m, 2, 3),
/// globally numbered `sidx`, behind triangles (k, 3, 2 corners; k, 3, 2 normals; k, 3 planes)
/// whose slab boxes (b, 2 lo; b, 2 hi; b triangle) meet them: those pairs whose meeting box's left
/// edge, max(segment's least x, triangle's least x - grow), lies in [x0, x1) (sections._behind's strips).
#[pyfunction]
#[allow(clippy::too_many_arguments)]
#[pyo3(signature = (segs, sidx, tris, normals, planes, blo, bhi, box_tri, grow, behind, x0, x1))]
pub fn behind_spans<'py>(
    py: Python<'py>, segs: &[u8], sidx: &[u8], tris: &[u8], normals: &[u8], planes: &[u8], blo: &[u8], bhi: &[u8],
    box_tri: &[u8], grow: f64, behind: f64, x0: f64, x1: f64,
) -> (Bound<'py, PyBytes>, Bound<'py, PyBytes>, Bound<'py, PyBytes>) {
    let segs = f64s(segs);
    let sidx = i64s(sidx);
    let tris = f64s(tris);
    let normals = f64s(normals);
    let planes = f64s(planes);
    let lo: Vec<[f64; 2]> = f64s(blo).chunks_exact(2).map(|c| [c[0], c[1]]).collect();
    let hi: Vec<[f64; 2]> = f64s(bhi).chunks_exact(2).map(|c| [c[0], c[1]]).collect();
    let box_tri: Vec<usize> = i64s(box_tri).into_iter().map(|i| i as usize).collect();
    let ntri = tris.len() / 6;
    // each triangle's least x across the view less grow, as sections._behind's `tl`
    let tl: Vec<f64> = (0..ntri).map(|i| tris[6 * i].min(tris[6 * i + 2]).min(tris[6 * i + 4]) - grow).collect();
    let grid = Grid::new(&lo, &hi);
    let (mut out_s, mut out_lo, mut out_hi) = (Vec::new(), Vec::new(), Vec::new());
    let mut seen = vec![u32::MAX; ntri];
    let mut found: Vec<u32> = Vec::new();
    let mut spans: Vec<(f64, f64)> = Vec::new();
    for (j, s) in segs.chunks_exact(6).enumerate() {
        let a = [s[0], s[1], s[2]];
        let d = [s[3] - s[0], s[4] - s[1], s[5] - s[2]];
        let qlo = [s[0].min(s[3]), s[1].min(s[4])];
        let qhi = [s[0].max(s[3]), s[1].max(s[4])];
        found.clear();
        let mut meet = |b: u32, found: &mut Vec<u32>| {
            let (l, h) = (&lo[b as usize], &hi[b as usize]);
            if qlo[0] <= h[0] && qhi[0] >= l[0] && qlo[1] <= h[1] && qhi[1] >= l[1] {
                let t = box_tri[b as usize];
                if seen[t] != j as u32 {
                    seen[t] = j as u32;
                    found.push(t as u32);
                }
            }
        };
        let (c0, c1) = (grid.at(&qlo), grid.at(&qhi));
        if (c1[0] - c0[0] + 1) * (c1[1] - c0[1] + 1) > LIMIT {
            for b in 0..lo.len() as u32 {
                meet(b, &mut found);
            }
        } else {
            for ix in c0[0]..=c1[0] {
                for iy in c0[1]..=c1[1] {
                    if let Some(bs) = grid.cells.get(&(ix * grid.n + iy)) {
                        for &b in bs {
                            meet(b, &mut found);
                        }
                    }
                }
            }
            for &b in &grid.big {
                meet(b, &mut found);
            }
        }
        spans.clear();
        for &t in &found {
            let t = t as usize;
            let r = qlo[0].max(tl[t]);
            if !(r >= x0 && r < x1) {
                continue;
            }
            if let Some(span) = hit(&a, &d, &tris[6 * t..6 * t + 6], &normals[6 * t..6 * t + 6], &planes[3 * t..3 * t + 3], grow, behind) {
                spans.push(span);
            }
        }
        if spans.is_empty() {
            continue;
        }
        // sections._union: in order of lo, offset by 4 x the segment's index
        spans.sort_by(|p, q| p.0.total_cmp(&q.0));
        let si = sidx[j];
        let off = si as f64 * 4.0;
        let mut first = spans[0].0 + off;
        let mut reach = spans[0].1 + off;
        for &(l, h) in &spans[1..] {
            let (a, b) = (l + off, h + off);
            if a > reach {
                out_s.push(si);
                out_lo.push(first - off);
                out_hi.push(reach - off);
                first = a;
            }
            reach = reach.max(b);
        }
        out_s.push(si);
        out_lo.push(first - off);
        out_hi.push(reach - off);
    }
    (
        PyBytes::new(py, &bytes_of(&out_s, i64::to_le_bytes)),
        PyBytes::new(py, &bytes_of(&out_lo, f64::to_le_bytes)),
        PyBytes::new(py, &bytes_of(&out_hi, f64::to_le_bytes)),
    )
}
