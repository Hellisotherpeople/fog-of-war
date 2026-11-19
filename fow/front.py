"""The front: where one side's ground ends and the other's begins, as a line across the country.

The war is kept by the piece (strategic.py: who holds each cell of the war map, and with what).  The
line between the two sides is kept nowhere.  It is read off those holdings here, as a surface over the
country - how far behind its own line any spot lies - and the front is where that surface is nought.
The surface wanders with the same rule the countries meet by (terrain.World._warp), so the line bends
round a wood and along a valley instead of running down a ruler.

Asked of what really is (Game.front) it tells the map generator where to dig and the spawner where the
outposts, the main line and the reserves stand.  Asked of what a man's map says (sitmap.py), it draws
the line he has been told of, which may be an hour old.
"""
from __future__ import annotations

import math

import numpy as np

from .constants import ALLIES

REACH = 5                 # how many cells off the line a place can tell how far off it is


class Front:
    def __init__(self, world, control):
        self.world = world
        self.control = control            # (cx, cy) -> side or None
        self._side: dict = {}
        self._depth: dict = {}

    def side(self, cx, cy):
        key = (cx, cy)
        if key not in self._side:
            self._side[key] = self.control(cx, cy)
        return self._side[key]

    def _nearest(self, cx, cy, want):
        """(distance in tiles, side) of the nearest cell `want` accepts, ring by ring."""
        wd = self.world
        near = min(wd.cw, wd.ch)
        best = None
        for r in range(1, REACH + 1):
            for dx in range(-r, r + 1):
                for dy in range(-r, r + 1):
                    if max(abs(dx), abs(dy)) != r:
                        continue
                    o = self.side(cx + dx, cy + dy)
                    if o is None or not want(o):
                        continue
                    # (the line lies half a cell short of the first cell that isn't ours)
                    dist = math.hypot(dx * wd.cw, dy * wd.ch) * (1 - 0.5 / r)
                    if best is None or dist < best[0]:
                        best = (dist, o)
            if best is not None and best[0] <= (r + 0.5) * near:
                break
        return best

    def cell_depth(self, cx, cy) -> float:
        """Tiles from a cell's middle to the line: positive on the Allies' ground, negative on the Axis'."""
        key = (cx, cy)
        d = self._depth.get(key)
        if d is None:
            s = self.side(cx, cy)
            if s is None:                 # the sea, no man's water: it takes after the nearest shore
                hit = self._nearest(cx, cy, lambda o: True)
                s = hit[1] if hit else None
            if s is None:
                d = 0.0
            else:
                hit = self._nearest(cx, cy, lambda o: o != s)
                dist = hit[0] if hit else (REACH + 0.5) * min(self.world.cw, self.world.ch)
                d = dist if s == ALLIES else -dist
            self._depth[key] = d
        return d

    def depth(self, xs, ys) -> np.ndarray:
        """For each world point: tiles behind the line (positive: the Allies' ground; negative: the Axis')."""
        wd = self.world
        wx, wy = wd._warp(np.asarray(xs, np.float64), np.asarray(ys, np.float64))
        u, v = wx / wd.cw - 0.5, wy / wd.ch - 0.5
        i, j = np.floor(u).astype(np.int64), np.floor(v).astype(np.int64)
        fu, fv = u - i, v - j
        out = np.zeros(np.shape(wx), np.float64)
        for di in (0, 1):
            for dj in (0, 1):
                wgt = (fu if di else 1 - fu) * (fv if dj else 1 - fv)
                ci, cj = i + di, j + dj
                keys = ci * 100003 + cj
                d = np.zeros(np.shape(wx), np.float64)
                for k in np.unique(keys):
                    sel = keys == k
                    n = int(np.argmax(sel))
                    d[sel] = self.cell_depth(int(ci.flat[n]), int(cj.flat[n]))
                out += wgt * d
        return out

    def at(self, x, y):
        """One spot: (whose ground, tiles behind that side's line, the unit vector toward the enemy)."""
        pts = self.depth(np.array([x, x + 8, x - 8, x, x]), np.array([y, y, y, y + 8, y - 8]))
        d = float(pts[0])
        gx, gy = float(pts[1] - pts[2]), float(pts[3] - pts[4])
        n = math.hypot(gx, gy) or 1.0
        sign = -1.0 if d >= 0 else 1.0     # (depth falls toward the enemy on the Allies' side, rises on the Axis')
        from .constants import AXIS
        return (ALLIES if d >= 0 else AXIS), abs(d), (sign * gx / n, sign * gy / n)
