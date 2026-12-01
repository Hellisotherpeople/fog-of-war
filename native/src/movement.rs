//! Score a soldier's complete neighborhood in one call. Random ties stay on the game RNG.
use crate::routes::DistanceField;
use crate::spatial::SpatialIndex;
use numpy::{PyReadonlyArray1, PyReadonlyArray2};
use pyo3::{exceptions::PyValueError, prelude::*};

fn sample_into(
    field: &Bound<'_, PyAny>,
    points: &[(usize, usize); 9],
    valid: &[bool; 9],
    n: usize,
    out: &mut [f64; 9],
) -> PyResult<()> {
    if let Ok(a) = field.extract::<PyReadonlyArray2<'_, i32>>() {
        let a = a.as_array();
        let (rows, cols) = a.dim();
        for i in 0..n {
            if !valid[i] {
                continue;
            }
            let (x, y) = points[i];
            if x >= rows || y >= cols {
                return Err(PyValueError::new_err("movement field shape mismatch"));
            }
            out[i] = a[(x, y)] as f64;
        }
        Ok(())
    } else {
        let mut a = field.extract::<PyRefMut<'_, DistanceField>>()?;
        for i in 0..n {
            if !valid[i] {
                continue;
            }
            let (x, y) = points[i];
            out[i] = a.sample(x, y)? as f64;
        }
        Ok(())
    }
}

#[allow(clippy::too_many_arguments)]
fn score_core(
    tiles: PyReadonlyArray2<'_, i32>,
    fire: PyReadonlyArray2<'_, i16>,
    walk: PyReadonlyArray1<'_, bool>,
    doors: PyReadonlyArray1<'_, i8>,
    water: PyReadonlyArray1<'_, i8>,
    x: i64,
    y: i64,
    occupancy: &[i8; 9],
    mines: Option<&[bool]>,
    maps: Vec<(Bound<'_, PyAny>, f64)>,
    exposure: Option<PyReadonlyArray2<'_, f32>>,
    exposure_weight: f64,
    cohesion: Option<(f64, f64)>,
    spread: f64,
    stay_bias: f64,
    avoid_fire: bool,
    mates: &[(i64, i64)],
    keep: Option<(Bound<'_, PyAny>, f64, f64)>,
    swap_cost: f64,
    unit: f64,
    big: f64,
) -> PyResult<Vec<f64>> {
    let t = tiles.as_array();
    let fire = fire.as_array();
    let walk = walk.as_array();
    let doors = doors.as_array();
    let water = water.as_array();
    let exp = exposure.as_ref().map(|a| a.as_array());
    if mines.is_some_and(|m| m.len() != 9)
        || fire.dim() != t.dim()
        || exp.as_ref().is_some_and(|a| a.dim() != t.dim())
    {
        return Err(PyValueError::new_err("invalid movement snapshot"));
    }
    let (rows, cols) = t.dim();
    let mut points = [(0usize, 0usize); 9];
    let mut steps = [(0i64, 0i64, 0usize, 0usize); 9];
    let mut scores = [0.0f64; 9];
    let mut valid = [false; 9];
    let mut n = 0usize;
    for dx in -1..=1 {
        for dy in -1..=1 {
            let (px, py) = (x + dx, y + dy);
            let j = ((dx + 1) * 3 + dy + 1) as usize;
            if px < 0 || py < 0 || px >= rows as i64 || py >= cols as i64 {
                continue;
            }
            let tid = t[(px as usize, py as usize)] as usize;
            if tid >= walk.len() || tid >= doors.len() || tid >= water.len() {
                return Err(PyValueError::new_err("invalid terrain id"));
            }
            let stay = dx == 0 && dy == 0;
            if !stay && (!(walk[tid] || doors[tid] != 0) || occupancy[j] < 0) {
                continue;
            }
            points[n] = (px as usize, py as usize);
            steps[n] = (dx, dy, j, tid);
            scores[n] = if !stay && occupancy[j] > 0 {
                swap_cost
            } else {
                0.0
            };
            valid[n] = true;
            n += 1;
        }
    }
    let mut sampled = [0.0f64; 9];
    for (map, weight) in maps {
        sample_into(&map, &points, &valid, n, &mut sampled)?;
        for i in 0..n {
            if !valid[i] {
                continue;
            }
            let value = sampled[i];
            if value >= big / 2.0 {
                valid[i] = false;
            } else {
                scores[i] += weight * value;
            }
        }
    }
    if let Some((map, distance, weight)) = keep {
        sample_into(&map, &points, &valid, n, &mut sampled)?;
        for i in 0..n {
            if !valid[i] {
                continue;
            }
            let value = sampled[i];
            if value < big / 2.0 {
                scores[i] += weight * (value - distance * unit).abs();
            }
        }
    }
    let mut out = vec![f64::INFINITY; 9];
    for i in 0..n {
        if !valid[i] {
            continue;
        }
        let (px, py) = points[i];
        let (dx, dy, j, tid) = steps[i];
        let s = &mut scores[i];
        if let Some(e) = exp.as_ref() {
            *s += exposure_weight * e[(px, py)] as f64 * unit;
        }
        if let Some((cx, cy)) = cohesion {
            let d = (px as f64 - cx).abs().max((py as f64 - cy).abs());
            if d > spread {
                *s += (d - spread) * unit * 1.5;
            }
        }
        if !mates.is_empty() {
            let count = mates
                .iter()
                .filter(|&&(mx, my)| (mx - px as i64).abs() <= 1 && (my - py as i64).abs() <= 1)
                .count();
            if count > 1 {
                *s += (count - 1) as f64 * 1.2;
            }
        }
        if avoid_fire && fire[(px, py)] > 0 {
            *s += 60.0;
        }
        if dx != 0 || dy != 0 {
            if mines.is_some_and(|m| m[j]) {
                *s += 200.0;
            }
            if water[tid] >= 2 {
                *s += 40.0;
            }
            *s += 0.4;
        } else {
            *s -= stay_bias;
        }
        out[j] = *s;
    }
    Ok(out)
}

#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn step_scores(
    tiles: PyReadonlyArray2<'_, i32>,
    fire: PyReadonlyArray2<'_, i16>,
    walk: PyReadonlyArray1<'_, bool>,
    doors: PyReadonlyArray1<'_, i8>,
    water: PyReadonlyArray1<'_, i8>,
    x: i64,
    y: i64,
    occupancy: Vec<i8>,
    mines: Vec<bool>,
    maps: Vec<(Bound<'_, PyAny>, f64)>,
    exposure: Option<PyReadonlyArray2<'_, f32>>,
    exposure_weight: f64,
    cohesion: Option<(f64, f64)>,
    spread: f64,
    stay_bias: f64,
    avoid_fire: bool,
    mates: Vec<(i64, i64)>,
    keep: Option<(Bound<'_, PyAny>, f64, f64)>,
    swap_cost: f64,
    unit: f64,
    big: f64,
) -> PyResult<Vec<f64>> {
    if occupancy.len() != 9 {
        return Err(PyValueError::new_err("invalid movement snapshot"));
    }
    let mut occ = [0i8; 9];
    occ.copy_from_slice(&occupancy);
    score_core(
        tiles,
        fire,
        walk,
        doors,
        water,
        x,
        y,
        &occ,
        Some(&mines),
        maps,
        exposure,
        exposure_weight,
        cohesion,
        spread,
        stay_bias,
        avoid_fire,
        &mates,
        keep,
        swap_cost,
        unit,
        big,
    )
}

/// Fused SpatialIndex + step_scores: zero intermediate occupancy/mates Python list round-trips.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn step_scores_indexed(
    index: &SpatialIndex,
    side: i8,
    skip: usize,
    crowd: bool,
    tiles: PyReadonlyArray2<'_, i32>,
    fire: PyReadonlyArray2<'_, i16>,
    walk: PyReadonlyArray1<'_, bool>,
    doors: PyReadonlyArray1<'_, i8>,
    water: PyReadonlyArray1<'_, i8>,
    x: i64,
    y: i64,
    mines: Option<Vec<bool>>,
    maps: Vec<(Bound<'_, PyAny>, f64)>,
    exposure: Option<PyReadonlyArray2<'_, f32>>,
    exposure_weight: f64,
    cohesion: Option<(f64, f64)>,
    spread: f64,
    stay_bias: f64,
    avoid_fire: bool,
    keep: Option<(Bound<'_, PyAny>, f64, f64)>,
    swap_cost: f64,
    unit: f64,
    big: f64,
) -> PyResult<Vec<f64>> {
    let mut occ = [0i8; 9];
    let mut mates = Vec::with_capacity(if crowd { 8 } else { 0 });
    index.fill_context(x as f64, y as f64, side, skip, crowd, &mut occ, &mut mates);
    score_core(
        tiles,
        fire,
        walk,
        doors,
        water,
        x,
        y,
        &occ,
        mines.as_deref(),
        maps,
        exposure,
        exposure_weight,
        cohesion,
        spread,
        stay_bias,
        avoid_fire,
        &mates,
        keep,
        swap_cost,
        unit,
        big,
    )
}
