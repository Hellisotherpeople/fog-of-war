//! Fused stencil, preserving NumPy's f32 rounding and neighbor addition order.
use crate::array2;
use crate::workers::pool;
use numpy::{PyArray2, PyReadonlyArray2};
use pyo3::prelude::*;
use rayon::prelude::*;

#[pyfunction]
pub fn diffuse<'py>(
    py: Python<'py>,
    smoke: PyReadonlyArray2<'py, f32>,
    wx: i32,
    wy: i32,
    drift: bool,
    rain: bool,
) -> Bound<'py, PyArray2<f32>> {
    let s = smoke.as_array();
    let (w, h) = s.dim();
    let n = w * h;
    let kernel = |input: &[f32], i: usize| -> f32 {
        let (x0, y0) = (i / h, i % h);
        let (x, y) = if drift {
            let sx = x0 as i64 - wx as i64;
            let sy = y0 as i64 - wy as i64;
            if sx < 0 || sx >= w as i64 || sy < 0 || sy >= h as i64 {
                return 0.0;
            }
            (sx as usize, sy as usize)
        } else {
            (x0, y0)
        };
        let j = x * h + y;
        let mut nb = 0.0f32;
        if x > 0 {
            nb += input[j - h];
        }
        if x + 1 < w {
            nb += input[j + h];
        }
        if y > 0 {
            nb += input[j - 1];
        }
        if y + 1 < h {
            nb += input[j + 1];
        }
        let mut value = input[j] * 0.55f32 + nb * 0.1f32;
        if drift {
            value *= 0.97f32;
        }
        value *= if rain { 0.9f32 } else { 0.96f32 };
        if value < 0.02 { 0.0 } else { value }
    };
    let out: Vec<f32> = if n < 262144 {
        if let Some(slice) = s.as_slice() {
            (0..n).map(|i| kernel(slice, i)).collect()
        } else {
            let input: Vec<f32> = s.iter().copied().collect();
            (0..n).map(|i| kernel(&input, i)).collect()
        }
    } else {
        let input: Vec<f32> = if let Some(slice) = s.as_slice() {
            slice.to_vec()
        } else {
            s.iter().copied().collect()
        };
        py.detach(|| pool().install(|| (0..n).into_par_iter().map(|i| kernel(&input, i)).collect()))
    };
    array2(py, w, h, out)
}

#[pyfunction]
pub fn env_scan(
    fire: PyReadonlyArray2<'_, i16>,
    smoke: PyReadonlyArray2<'_, f32>,
) -> (bool, bool) {
    let f = fire.as_array();
    let s = smoke.as_array();
    let has_fire = f.iter().any(|&v| v > 0);
    let has_smoke = s.iter().any(|&v| v > 0.01f32);
    (has_fire, has_smoke)
}
