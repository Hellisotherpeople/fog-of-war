//! Compact derived position index. Python actors remain authoritative; moves update the index.
use numpy::{PyReadonlyArray1, PyReadonlyArray2};
use pyo3::{exceptions::PyValueError, prelude::*};
use rayon::prelude::*;
use std::collections::{HashMap, HashSet};

#[pyclass]
pub struct SpatialIndex {
    positions: Vec<(f64, f64)>,
    buckets: HashMap<(i64, i64), Vec<usize>>,
    sides: Vec<i8>,          // side code per actor, for the neighbourhood query
    flags: Vec<i8>,          // bit 0 player, bit 1 downed
    zs: Vec<i8>,             // floor storey (0 = ground, >0 = upstairs, <0 = cellar)
    vehicles: HashSet<(i64, i64)>,
}

fn cell(x: f64, y: f64) -> (i64, i64) {
    ((x / 16.0).floor() as i64, (y / 16.0).floor() as i64)
}

impl SpatialIndex {
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn fill_context(
        &self,
        x: f64,
        y: f64,
        side: i8,
        skip: usize,
        crowd: bool,
        occ: &mut [i8; 9],
        mates: &mut Vec<(i64, i64)>,
    ) {
        *occ = [0i8; 9];
        let has_veh = !self.vehicles.is_empty();
        let ix = x as i64;
        let iy = y as i64;
        for dx in -1..=1i64 {
            for dy in -1..=1i64 {
                let px = ix + dx;
                let py = iy + dy;
                let i = ((dx + 1) * 3 + dy + 1) as usize;
                if has_veh && self.vehicles.contains(&(px, py)) {
                    occ[i] = -1;
                    continue;
                }
                if let Some(ids) = self.buckets.get(&cell(px as f64, py as f64)) {
                    for &k in ids {
                        if self.zs[k] != 0 {
                            continue;
                        }
                        let p = self.positions[k];
                        if p.0 == px as f64 && p.1 == py as f64 {
                            let f = self.flags[k];
                            occ[i] = if self.sides[k] != side || f & 1 != 0 || f & 2 != 0 {
                                -1
                            } else {
                                1
                            };
                            break;
                        }
                    }
                }
            }
        }
        mates.clear();
        if crowd {
            let (cx, cy) = cell(x, y);
            for bx in cx - 1..=cx + 1 {
                for by in cy - 1..=cy + 1 {
                    if let Some(ids) = self.buckets.get(&(bx, by)) {
                        for &k in ids {
                            if k == skip {
                                continue;
                            }
                            let p = self.positions[k];
                            if self.sides[k] == side
                                && (p.0 - x).abs() <= 2.0
                                && (p.1 - y).abs() <= 2.0
                            {
                                mates.push((p.0 as i64, p.1 as i64));
                            }
                        }
                    }
                }
            }
        }
    }

    fn query(&self, x: f64, y: f64, radius: f64) -> Vec<usize> {
        if radius < 0.0 || !radius.is_finite() || !x.is_finite() || !y.is_finite() {
            return Vec::new();
        }
        let lo = cell(x - radius, y - radius);
        let hi = cell(x + radius, y + radius);
        let inside = |i: usize| {
            let p = self.positions[i];
            (p.0 - x).abs() <= radius && (p.1 - y).abs() <= radius
        };
        let mut out = Vec::new();
        let width = hi.0 as i128 - lo.0 as i128 + 1;
        let height = hi.1 as i128 - lo.1 as i128 + 1;
        if width.saturating_mul(height) > self.positions.len() as i128 {
            out.extend((0..self.positions.len()).filter(|&i| inside(i)));
        } else {
            for bx in lo.0..=hi.0 {
                for by in lo.1..=hi.1 {
                    if let Some(ids) = self.buckets.get(&(bx, by)) {
                        out.extend(ids.iter().copied().filter(|&i| inside(i)));
                    }
                }
            }
            out.sort_unstable(); // Original roster order, independent of buckets/worker scheduling.
        }
        out
    }
}

#[pymethods]
impl SpatialIndex {
    #[new]
    #[pyo3(signature = (pos, sides=None, flags=None, zs=None))]
    fn new(
        pos: PyReadonlyArray2<'_, f32>,
        sides: Option<PyReadonlyArray1<'_, i8>>,
        flags: Option<PyReadonlyArray1<'_, i8>>,
        zs: Option<PyReadonlyArray1<'_, i8>>,
    ) -> PyResult<Self> {
        let a = pos.as_array();
        if a.ncols() != 2 || a.iter().any(|v| !v.is_finite()) {
            return Err(PyValueError::new_err(
                "finite positions with two columns required",
            ));
        }
        let positions: Vec<_> = a
            .rows()
            .into_iter()
            .map(|p| (p[0] as f64, p[1] as f64))
            .collect();
        let n = positions.len();
        let sides: Vec<i8> = sides.map(|s| s.as_array().to_vec()).unwrap_or_else(|| vec![0; n]);
        let flags: Vec<i8> = flags.map(|f| f.as_array().to_vec()).unwrap_or_else(|| vec![0; n]);
        let zs: Vec<i8> = zs.map(|z| z.as_array().to_vec()).unwrap_or_else(|| vec![0; n]);
        if sides.len() != n || flags.len() != n || zs.len() != n {
            return Err(PyValueError::new_err("side/flag/z length mismatch"));
        }
        let mut buckets: HashMap<_, Vec<_>> = HashMap::new();
        for (i, &(x, y)) in positions.iter().enumerate() {
            buckets.entry(cell(x, y)).or_default().push(i);
        }
        Ok(Self {
            positions,
            buckets,
            sides,
            flags,
            zs,
            vehicles: HashSet::new(),
        })
    }
    fn set_vehicles(&mut self, cells: Vec<(i64, i64)>) {
        self.vehicles.clear();
        self.vehicles.extend(cells);
    }
    fn set_flags(&mut self, flags: PyReadonlyArray1<'_, i8>) -> PyResult<()> {
        let f = flags.as_array();
        if f.len() != self.positions.len() {
            return Err(PyValueError::new_err("flag length mismatch"));
        }
        self.flags = f.to_vec();
        Ok(())
    }
    fn set_flag(&mut self, index: usize, flag: i8) -> PyResult<()> {
        if index >= self.flags.len() {
            return Err(PyValueError::new_err("invalid actor index"));
        }
        self.flags[index] = flag;
        Ok(())
    }
    fn set_z(&mut self, index: usize, z: i8) -> PyResult<()> {
        if index >= self.zs.len() {
            return Err(PyValueError::new_err("invalid actor index"));
        }
        self.zs[index] = z;
        Ok(())
    }

    #[pyo3(signature = (side, x, y, max_radius=None))]
    fn nearest_of_side(&self, side: i8, x: f64, y: f64, max_radius: Option<f64>) -> Option<(usize, f64)> {
        if self.positions.is_empty() || !x.is_finite() || !y.is_finite() {
            return None;
        }
        let limit_r = max_radius.filter(|r| r.is_finite() && *r >= 0.0);
        let max_d2 = limit_r.map_or(f64::INFINITY, |r| r * r);
        let mut best_i: Option<usize> = None;
        let mut best_d2 = f64::INFINITY;
        // Expanding 16x16 bucket rings when a finite search radius is supplied (e.g. sound max_hear).
        if let Some(mr) = limit_r {
            let max_ring = ((mr / 16.0).ceil() as i64) + 1;
            let (cx, cy) = cell(x, y);
            let ring_area = (2 * max_ring + 1).saturating_mul(2 * max_ring + 1) as usize;
            if ring_area <= self.positions.len() {
                for ring in 0..=max_ring {
                    if ring > 1 {
                        let min_dist = ((ring - 1) as f64) * 16.0;
                        if min_dist * min_dist > best_d2 {
                            break;
                        }
                    }
                    for bx in (cx - ring)..=(cx + ring) {
                        for by in (cy - ring)..=(cy + ring) {
                            if ring > 0 && bx > cx - ring && bx < cx + ring && by > cy - ring && by < cy + ring {
                                continue;
                            }
                            if let Some(ids) = self.buckets.get(&(bx, by)) {
                                for &i in ids {
                                    if self.sides[i] != side {
                                        continue;
                                    }
                                    let (px, py) = self.positions[i];
                                    let dx = px - x;
                                    let dy = py - y;
                                    let d2 = dx * dx + dy * dy;
                                    if d2 <= max_d2 && (d2 < best_d2 || (d2 == best_d2 && best_i.is_none_or(|b| i < b))) {
                                        best_d2 = d2;
                                        best_i = Some(i);
                                    }
                                }
                            }
                        }
                    }
                }
                return best_i.map(|i| (i, best_d2));
            }
        }
        for (i, &(px, py)) in self.positions.iter().enumerate() {
            if self.sides[i] != side {
                continue;
            }
            let dx = px - x;
            let dy = py - y;
            let d2 = dx * dx + dy * dy;
            if d2 <= max_d2 && d2 < best_d2 {
                best_d2 = d2;
                best_i = Some(i);
            }
        }
        best_i.map(|i| (i, best_d2))
    }

    /// Occupancy for the nine cells around a man, and the mates within two: the raw material of one step.
    fn context(
        &self,
        x: f64,
        y: f64,
        side: i8,
        vehicles: Vec<(i64, i64)>,
        skip: usize,
    ) -> (Vec<i8>, Vec<(i64, i64)>) {
        let mut occ = vec![0i8; 9];
        for dx in -1..=1i64 {
            for dy in -1..=1i64 {
                let px = x as i64 + dx;
                let py = y as i64 + dy;
                let i = ((dx + 1) * 3 + dy + 1) as usize;
                if vehicles.contains(&(px, py)) {
                    occ[i] = -1;
                    continue;
                }
                if let Some(ids) = self.buckets.get(&cell(px as f64, py as f64)) {
                    for &k in ids {
                        if self.zs[k] != 0 {
                            continue;
                        }
                        let p = self.positions[k];
                        if p.0 == px as f64 && p.1 == py as f64 {
                            let f = self.flags[k];
                            occ[i] = if self.sides[k] != side || f & 1 != 0 || f & 2 != 0 { -1 } else { 1 };
                            break;
                        }
                    }
                }
            }
        }
        let mut mates = Vec::new();
        let (cx, cy) = cell(x, y);
        for bx in cx - 1..=cx + 1 {
            for by in cy - 1..=cy + 1 {
                if let Some(ids) = self.buckets.get(&(bx, by)) {
                    for &k in ids {
                        if k == skip {
                            continue;
                        }
                        let p = self.positions[k];
                        if self.sides[k] == side && (p.0 - x).abs() <= 2.0 && (p.1 - y).abs() <= 2.0 {
                            mates.push((p.0 as i64, p.1 as i64));
                        }
                    }
                }
            }
        }
        (occ, mates)
    }

    /// Cached-vehicle variant of `context`: O(1) HashSet lookup, no per-step vehicle list copy.
    fn context_cached(
        &self,
        x: f64,
        y: f64,
        side: i8,
        skip: usize,
        crowd: bool,
    ) -> (Vec<i8>, Vec<(i64, i64)>) {
        let mut occ = vec![0i8; 9];
        let has_veh = !self.vehicles.is_empty();
        for dx in -1..=1i64 {
            for dy in -1..=1i64 {
                let px = x as i64 + dx;
                let py = y as i64 + dy;
                let i = ((dx + 1) * 3 + dy + 1) as usize;
                if has_veh && self.vehicles.contains(&(px, py)) {
                    occ[i] = -1;
                    continue;
                }
                if let Some(ids) = self.buckets.get(&cell(px as f64, py as f64)) {
                    for &k in ids {
                        if self.zs[k] != 0 {
                            continue;
                        }
                        let p = self.positions[k];
                        if p.0 == px as f64 && p.1 == py as f64 {
                            let f = self.flags[k];
                            occ[i] = if self.sides[k] != side || f & 1 != 0 || f & 2 != 0 { -1 } else { 1 };
                            break;
                        }
                    }
                }
            }
        }
        let mut mates = Vec::new();
        if crowd {
            let (cx, cy) = cell(x, y);
            for bx in cx - 1..=cx + 1 {
                for by in cy - 1..=cy + 1 {
                    if let Some(ids) = self.buckets.get(&(bx, by)) {
                        for &k in ids {
                            if k == skip {
                                continue;
                            }
                            let p = self.positions[k];
                            if self.sides[k] == side && (p.0 - x).abs() <= 2.0 && (p.1 - y).abs() <= 2.0 {
                                mates.push((p.0 as i64, p.1 as i64));
                            }
                        }
                    }
                }
            }
        }
        (occ, mates)
    }

    /// Actors within `radius` of segment (x0, y0) -> (x1, y1) with projection > min_t, in roster order.
    fn segment_near(
        &self,
        x0: f64,
        y0: f64,
        x1: f64,
        y1: f64,
        radius: f64,
        min_t: f64,
    ) -> Vec<(usize, f64)> {
        let sx = x1 - x0;
        let sy = y1 - y0;
        let l2 = sx * sx + sy * sy;
        if l2 < 1.0 || radius <= 0.0 || !l2.is_finite() {
            return Vec::new();
        }
        let r2 = radius * radius;
        let lo = cell(x0.min(x1) - radius, y0.min(y1) - radius);
        let hi = cell(x0.max(x1) + radius, y0.max(y1) + radius);
        let mut out = Vec::new();
        for bx in lo.0..=hi.0 {
            for by in lo.1..=hi.1 {
                if let Some(ids) = self.buckets.get(&(bx, by)) {
                    for &k in ids {
                        let (px, py) = self.positions[k];
                        let rx = px - x0;
                        let ry = py - y0;
                        let t = ((rx * sx + ry * sy) / l2).clamp(0.0, 1.0);
                        if t <= min_t {
                            continue;
                        }
                        let dx = px - (x0 + t * sx);
                        let dy = py - (y0 + t * sy);
                        let d2 = dx * dx + dy * dy;
                        if d2 < r2 {
                            out.push((k, d2.sqrt()));
                        }
                    }
                }
            }
        }
        out.sort_unstable_by_key(|&(k, _)| k);
        out
    }

    /// True if any friendly actor lies inside the firing cone from (x0, y0) toward (tx, ty).
    #[allow(clippy::too_many_arguments)]
    fn friend_in_cone(
        &self,
        x0: f64,
        y0: f64,
        tx: f64,
        ty: f64,
        side: i8,
        skip: i64,
        cone: f64,
        extra: f64,
        ignore_player: bool,
    ) -> bool {
        let dx = tx - x0;
        let dy = ty - y0;
        let len = dx.hypot(dy);
        if len < 0.5 || !len.is_finite() {
            return false;
        }
        let ux = dx / len;
        let uy = dy / len;
        let max_along = len + extra;
        let pad = 1.1 + max_along * cone;
        let ex = x0 + ux * max_along;
        let ey = y0 + uy * max_along;
        let lo = cell(x0.min(ex) - pad, y0.min(ey) - pad);
        let hi = cell(x0.max(ex) + pad, y0.max(ey) + pad);
        for bx in lo.0..=hi.0 {
            for by in lo.1..=hi.1 {
                if let Some(ids) = self.buckets.get(&(bx, by)) {
                    for &k in ids {
                        if k as i64 == skip || self.sides[k] != side || self.zs[k] < 0 {
                            continue;
                        }
                        if ignore_player && (self.flags[k] & 1) != 0 {
                            continue;
                        }
                        let (px, py) = self.positions[k];
                        let rx = px - x0;
                        let ry = py - y0;
                        let along = rx * ux + ry * uy;
                        if along > 0.4 && along < max_along {
                            let perp = (rx * uy - ry * ux).abs();
                            if perp < 1.1 + along * cone {
                                return true;
                            }
                        }
                    }
                }
            }
        }
        false
    }
    fn move_to(&mut self, index: usize, x: f64, y: f64) -> PyResult<()> {
        if index >= self.positions.len() || !x.is_finite() || !y.is_finite() {
            return Err(PyValueError::new_err("invalid actor position"));
        }
        let old = cell(self.positions[index].0, self.positions[index].1);
        let new = cell(x, y);
        if old != new {
            if let Some(ids) = self.buckets.get_mut(&old) {
                ids.retain(|&i| i != index);
            }
            self.buckets.entry(new).or_default().push(index);
        }
        self.positions[index] = (x, y);
        Ok(())
    }
    fn near(&self, x: f64, y: f64, radius: f64) -> Vec<usize> {
        self.query(x, y, radius)
    }

    /// The `limit` nearest within the square, tie-broken by roster order (stable on squared distance).
    fn nearest(&self, x: f64, y: f64, radius: f64, limit: usize) -> Vec<usize> {
        if limit == 0 || radius < 0.0 || !radius.is_finite() || !x.is_finite() || !y.is_finite() {
            return Vec::new();
        }
        let r2 = radius * radius;
        let lo = cell(x - radius, y - radius);
        let hi = cell(x + radius, y + radius);
        let mut scored: Vec<(f64, usize)> = Vec::new();
        let width = hi.0 as i128 - lo.0 as i128 + 1;
        let height = hi.1 as i128 - lo.1 as i128 + 1;
        if width.saturating_mul(height) > self.positions.len() as i128 {
            for (i, &(px, py)) in self.positions.iter().enumerate() {
                let d2 = (px - x).powi(2) + (py - y).powi(2);
                if d2 <= r2 {
                    scored.push((d2, i));
                }
            }
        } else {
            for bx in lo.0..=hi.0 {
                for by in lo.1..=hi.1 {
                    if let Some(ids) = self.buckets.get(&(bx, by)) {
                        for &i in ids {
                            let (px, py) = self.positions[i];
                            let d2 = (px - x).powi(2) + (py - y).powi(2);
                            if d2 <= r2 {
                                scored.push((d2, i));
                            }
                        }
                    }
                }
            }
        }
        let cmp = |a: &(f64, usize), b: &(f64, usize)| {
            a.0.partial_cmp(&b.0)
                .unwrap_or(std::cmp::Ordering::Equal)
                .then_with(|| a.1.cmp(&b.1))
        };
        if scored.len() > limit {
            scored.select_nth_unstable_by(limit, cmp);
            scored.truncate(limit);
        }
        scored.sort_unstable_by(cmp);
        scored.into_iter().map(|(_, i)| i).collect()
    }
    fn near_many(&self, py: Python<'_>, queries: Vec<(f64, f64, f64)>) -> Vec<Vec<usize>> {
        py.detach(|| {
            if queries.len() < 16 {
                queries
                    .iter()
                    .map(|&(x, y, r)| self.query(x, y, r))
                    .collect()
            } else {
                crate::workers::pool().install(|| {
                    queries
                        .par_iter()
                        .map(|&(x, y, r)| self.query(x, y, r))
                        .collect()
                })
            }
        })
    }
}
