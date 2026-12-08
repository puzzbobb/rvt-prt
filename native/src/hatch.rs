//! A cut pattern grid's runs inside a region: patterns._spans's scanline, edge by edge.
//!
//! patterns._spans makes, for one grid, a (lines x edges) table of where each pattern line
//! crosses each ring edge, sorts each line's crossings and pairs them up inside / outside. Here
//! each edge visits only the lines it crosses. The numbers are numpy's: each edge's s0, s1, a0, a1
//! and each crossing's t made by the same products, sums and quotients in the same order (no fused
//! multiply-add), a line's crossings sorted and paired as there, the table's width (its most
//! crossings, less one where that is odd) applying to every line.

use pyo3::prelude::*;
use pyo3::types::PyBytes;

fn f64s(b: &[u8]) -> Vec<f64> {
    b.chunks_exact(8).map(|c| f64::from_le_bytes(c.try_into().unwrap())).collect()
}

/// (rows, run starts, run ends) as bytes (i64, f64, f64): for the grid's lines k = k0 .. k0 +
/// count - 1 (line k at offset k * off along the normal `n` from `o`, shifted by k * sh along
/// `d`), the runs along each line inside the region whose ring edges run from `p0` to `p1`
/// ((E, 2) f64 each), in line order, then along the line.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn hatch_spans<'py>(
    py: Python<'py>, p0: &[u8], p1: &[u8], o: (f64, f64), n: (f64, f64), d: (f64, f64), off: f64, sh: f64, k0: i64,
    count: usize,
) -> (Bound<'py, PyBytes>, Bound<'py, PyBytes>, Bound<'py, PyBytes>) {
    let (p0, p1) = (f64s(p0), f64s(p1));
    let edges = p0.len() / 2;
    let mut rows: Vec<Vec<f64>> = vec![Vec::new(); count];
    for e in 0..edges {
        let (x0, y0, x1, y1) = (p0[2 * e], p0[2 * e + 1], p1[2 * e], p1[2 * e + 1]);
        let s0 = (x0 - o.0) * n.0 + (y0 - o.1) * n.1;
        let s1 = (x1 - o.0) * n.0 + (y1 - o.1) * n.1;
        let a0 = (x0 - o.0) * d.0 + (y0 - o.1) * d.1;
        let a1 = (x1 - o.0) * d.0 + (y1 - o.1) * d.1;
        let (lo, hi) = (s0.min(s1), s0.max(s1));
        if lo.partial_cmp(&hi) != Some(std::cmp::Ordering::Less) {
            continue; // crosses no line (and NaN ends cross none, as numpy's comparisons say)
        }
        // the lines whose c = k * off may lie in [lo, hi), a line wider either way, each tried
        // as numpy tries it
        let (ka, kb) = ((lo / off).floor(), (hi / off).floor());
        let (kmin, kmax) = (ka.min(kb) as i64 - 1, ka.max(kb) as i64 + 1);
        for k in kmin.max(k0)..=kmax.min(k0 + count as i64 - 1) {
            let c = (k as f64) * off;
            if lo <= c && c < hi {
                let t = a0 + (c - s0) / (s1 - s0) * (a1 - a0) - (k as f64) * sh;
                rows[(k - k0) as usize].push(t);
            }
        }
    }
    let m = rows.iter().map(|r| r.len()).max().unwrap_or(0);
    let width = m - m % 2;
    let (mut ri, mut ta, mut tb) = (Vec::new(), Vec::new(), Vec::new());
    for (r, row) in rows.iter_mut().enumerate() {
        row.sort_by(|a, b| a.total_cmp(b));
        let mut j = 0;
        while j + 1 < width {
            let a = row.get(j).copied().unwrap_or(f64::INFINITY);
            let b = row.get(j + 1).copied().unwrap_or(f64::INFINITY);
            if b.is_finite() && b > a {
                ri.extend_from_slice(&(r as i64).to_le_bytes());
                ta.extend_from_slice(&a.to_le_bytes());
                tb.extend_from_slice(&b.to_le_bytes());
            }
            j += 2;
        }
    }
    (PyBytes::new(py, &ri), PyBytes::new(py, &ta), PyBytes::new(py, &tb))
}
