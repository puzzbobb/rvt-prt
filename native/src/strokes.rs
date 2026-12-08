//! Strokes' path operators as text: primitives.stroke_ops's numbers formatted.
//!
//! A view's linework is written to the page as `x y m x y l` operators, every coordinate as
//! Python's `%.3f` writes it: hundreds of thousands of numbers a plan. Rust's `{:.3}` gives the
//! same text: the decimal nearest the number's exact binary value, ties to even, a negative zero
//! (or a negative number that rounds to it) as `-0.000`. Only NaN is spelt differently (`NaN`, not
//! `nan`), and is written as Python writes it. Numbers under 10^12 are written by `thousandths`,
//! to the same text several times faster.

use pyo3::prelude::*;
use std::fmt::Write;

fn number(out: &mut String, x: f64) {
    if x.is_nan() {
        out.push_str("nan");
    } else if x.abs() < 1e12 {
        thousandths(out, x);
    } else {
        write!(out, "{x:.3}").unwrap();
    }
}

/// `x` (|x| < 1e12) to three places as `{:.3}` writes it, faster: the integer nearest x * 1000,
/// ties to even. p + e is x * 1000 exactly (e by a fused multiply-add); p's fraction f is exact,
/// and as e is at most half p's spacing, x * 1000 is nearer floor(p) or floor(p) + 1 as f is below
/// or above a half, and only at a half does e decide, a tie where it is 0.
fn thousandths(out: &mut String, x: f64) {
    let p = x * 1000.0;
    let e = x.mul_add(1000.0, -p);
    let fl = p.floor();
    let f = p - fl;
    let mut n = fl as i64;
    if f > 0.5 || (f == 0.5 && (e > 0.0 || (e == 0.0 && n % 2 != 0))) {
        n += 1;
    }
    if n < 0 || (n == 0 && x.is_sign_negative()) {
        out.push('-');
    }
    let m = n.unsigned_abs();
    let mut buf = [0u8; 24];
    let mut i = buf.len();
    let mut v = m;
    for k in 0.. {
        if k == 3 {
            i -= 1;
            buf[i] = b'.';
        }
        i -= 1;
        buf[i] = b'0' + (v % 10) as u8;
        v /= 10;
        if v == 0 && k >= 3 {
            break;
        }
    }
    out.push_str(std::str::from_utf8(&buf[i..]).unwrap());
}

/// The operators of strokes: for stroke i, `heads[i]`, then `counts[i]` segments of `nums` (x0,
/// y0, x1, y1 each, f64 little-endian, the strokes' one after another) as `x0 y0 m x1 y1 l`, then
/// `S Q`, each on a line of its own.
#[pyfunction]
pub fn stroke_text(heads: Vec<String>, counts: &[u8], nums: &[u8]) -> PyResult<String> {
    let counts: Vec<i64> = counts.chunks_exact(8).map(|c| i64::from_le_bytes(c.try_into().unwrap())).collect();
    let nums: Vec<f64> = nums.chunks_exact(8).map(|c| f64::from_le_bytes(c.try_into().unwrap())).collect();
    if heads.len() != counts.len() || counts.iter().any(|&n| n < 0) || counts.iter().sum::<i64>() as usize * 4 != nums.len() {
        return Err(pyo3::exceptions::PyValueError::new_err("strokes do not match their numbers"));
    }
    let mut out = String::with_capacity(nums.len() * 9 + heads.iter().map(|h| h.len() + 4).sum::<usize>());
    let mut at = 0;
    for (head, &n) in heads.iter().zip(&counts) {
        out.push_str(head);
        for _ in 0..n {
            let s = &nums[at..at + 4];
            number(&mut out, s[0]);
            out.push(' ');
            number(&mut out, s[1]);
            out.push_str(" m ");
            number(&mut out, s[2]);
            out.push(' ');
            number(&mut out, s[3]);
            out.push_str(" l\n");
            at += 4;
        }
        out.push_str("S Q\n");
    }
    Ok(out)
}
