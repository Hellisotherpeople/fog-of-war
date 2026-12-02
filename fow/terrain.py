"""The ground as a function of where it is.

Nothing here knows about a piece of map.  Every question is asked of a world coordinate (tiles, two
metres each, unbounded) and answered from the world's seed alone: what kind of country a spot lies in,
where the roads between the villages run, where the houses of a village stand.  A rectangle of ground
therefore comes out the same whichever piece of it is made first and however it is cut up for keeping,
and the pieces it is kept in (mapgen makes one at a time) show nowhere on it.

The war map's cells still say what the country is like about each place - a town here, forest there, the
river down this line - the way a map sheet does.  The ground does not stop at their edges: the countries
meet along field boundaries that wander, the roads run from village to village, and a village stands
where it stands, on whichever pieces it happens to lie across.
"""
from __future__ import annotations

import math
import random

import numpy as np
import tcod

M32 = 0xFFFFFFFF
URBAN = ("town", "city_ruins")
ALLOTMENT = 22           # the grain the countries meet along: about a field


# ---------------------------------------------------------------- numbers from places
def ihash(*vals) -> int:
    """One integer from several: the seed of whatever is made at a place."""
    n = 0x9E3779B1
    for v in vals:
        n = ((n ^ (int(v) & M32)) * 0x85EBCA6B) & M32
        n ^= n >> 13
        n = (n * 0xC2B2AE35) & M32
        n ^= n >> 16
    return n & 0x7FFFFFFF


def hash01(ix, iy, seed):
    """A number in [0, 1) for each lattice point (arrays or plain integers)."""
    n = (np.asarray(ix, np.int64) * 374761393 + np.asarray(iy, np.int64) * 668265263 +
         ((int(seed) * 2147483647) & M32)) & M32
    n = ((n ^ (n >> 13)) * 1274126177) & M32
    n = ((n ^ (n >> 16)) * 2246822519) & M32
    n = (n ^ (n >> 15)) & M32
    return n.astype(np.float64) / 4294967296.0


_NOISE: dict = {}


def _simplex(seed: int):
    n = _NOISE.get(seed)
    if n is None:
        if len(_NOISE) > 256:
            _NOISE.clear()
        n = _NOISE[seed] = tcod.noise.Noise(2, algorithm=tcod.noise.Algorithm.SIMPLEX, seed=seed)
    return n


def field(seed, salt, x0, y0, w, h, scale) -> np.ndarray:
    """Smooth noise in [-1, 1] over the rectangle of world ground at (x0, y0): one field per salt, for ever."""
    n = _simplex((int(seed) * 7919 + int(salt)) & 0x7FFFFFFF)
    xs = ((np.arange(w, dtype=np.float64) + x0) * scale).astype(np.float32)
    ys = ((np.arange(h, dtype=np.float64) + y0) * scale).astype(np.float32)
    return n.sample_ogrid([xs, ys])


def at(seed, salt, xs, ys, scale) -> np.ndarray:
    """The same noise at any points."""
    n = _simplex((int(seed) * 7919 + int(salt)) & 0x7FFFFFFF)
    xs = (np.asarray(xs, np.float64) * scale).astype(np.float32)
    ys = (np.asarray(ys, np.float64) * scale).astype(np.float32)
    return n[xs, ys]


def voronoi(xs, ys, spacing, seed, jitter=0.8):
    """The jittered lattice site nearest each point: (site ix, site iy, site x, site y)."""
    gx = np.floor(xs / spacing).astype(np.int64)
    gy = np.floor(ys / spacing).astype(np.int64)
    best = np.full(np.shape(xs), np.inf)
    bix = np.zeros(np.shape(xs), np.int64)
    biy = np.zeros(np.shape(xs), np.int64)
    bsx = np.zeros(np.shape(xs))
    bsy = np.zeros(np.shape(xs))
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            cx, cy = gx + dx, gy + dy
            sx = (cx + 0.5 + (hash01(cx, cy, seed) - 0.5) * jitter) * spacing
            sy = (cy + 0.5 + (hash01(cx, cy, seed + 7) - 0.5) * jitter) * spacing
            d = (sx - xs) ** 2 + (sy - ys) ** 2
            closer = d < best
            best = np.where(closer, d, best)
            bix = np.where(closer, cx, bix)
            biy = np.where(closer, cy, biy)
            bsx = np.where(closer, sx, bsx)
            bsy = np.where(closer, sy, bsy)
    return bix, biy, bsx, bsy


# ---------------------------------------------------------------- what the war map says of a place
ROAD_CHANCE = {"desert": 0.35, "mountain": 0.5, "abbey": 0.5, "volcanic": 0.4, "jungle": 0.5, "forest": 0.55}
MAIN_ROAD = ("town", "city_ruins", "village", "factory")


class Cell:
    """One cell of the war map, as the ground needs to know it: the kind of country, and what was built there."""

    def __init__(self, world, cx, cy, d):
        self.world = world
        self.cx, self.cy = cx, cy
        self.biome = d.get("biome", "farmland")
        self.seed = int(d.get("seed", 1))
        self.river = d.get("river")
        self.river_pos = d.get("river_pos", 0.5) or 0.5
        self.sea_edge = d.get("sea_edge")
        self.inland = d.get("inland", "farmland")
        self.climate = d.get("climate", "summer")
        self.east = bool(d.get("east"))
        self.lang = d.get("lang")
        self.ruin = d.get("ruin")
        self.d = d
        self._plan = None
        self._land = None

    @property
    def sea(self) -> bool:
        return self.biome == "sea"

    @property
    def country(self) -> str:
        """The kind of country, for the ground: a beach is its hinterland with a shore on it."""
        return self.inland if self.biome == "beach" else self.biome

    def rng(self, what) -> random.Random:
        return random.Random(ihash(self.seed, sum(map(ord, what))))

    @property
    def x0(self):
        return self.cx * self.world.cw

    @property
    def y0(self):
        return self.cy * self.world.ch

    @property
    def land(self):
        """This country's own dice: how its fields are bounded, how wooded it is (the ground is laid from
        these, and a map of it is drawn from them)."""
        if self._land is None:
            self._land = land(self)
        return self._land

    @property
    def plan(self):
        if self._plan is None:
            self._plan = plan(self)
        return self._plan

    @property
    def hub(self):
        """Where this country's roads meet: its village, or a crossroads."""
        return self.plan[0]

    @property
    def features(self):
        return self.plan[1]


class World:
    """The country as a whole: cells looked up as they are asked for, and what joins them."""
    tag: tuple[object, ...] | None = None

    def __init__(self, cw, ch, seed, source, settled=None):
        self.cw, self.ch = int(cw), int(ch)
        self.seed = int(seed) & 0x7FFFFFFF
        self.source = source              # (cx, cy) -> what the war map says is there
        self.settled = settled or (lambda cx, cy: True)   # has the war got as far as that cell yet?
        self._cells: dict = {}
        self._rolled: dict = {}           # cells nobody has needed yet: the country is known, the war's marks aren't
        self._roads: dict = {}
        self.k = (self.cw * self.ch) / float(180 * 120)

    def cell(self, cx, cy) -> Cell:
        key = (cx, cy)
        c = self._cells.get(key)
        if c is not None:
            return c
        if not self.settled(cx, cy):
            c = self._rolled.get(key)
            if c is None:
                c = self._rolled[key] = Cell(self, cx, cy, self.source(cx, cy))
            return c
        self._rolled.pop(key, None)
        c = self._cells[key] = Cell(self, cx, cy, self.source(cx, cy))
        return c

    # ------------------------------------------------------------ which country a spot lies in
    def _warp(self, x, y):
        """Where a point is looked up on the war map: itself, pushed about by the lie of the land."""
        m = min(self.cw, self.ch)
        return (x + 0.24 * m * at(self.seed, 902, x, y, 1 / 300.0) + 0.10 * m * at(self.seed, 906, x, y, 1 / 110.0)
                + 8 * at(self.seed, 904, x, y, 1 / 60.0),
                y + 0.24 * m * at(self.seed, 903, x, y, 1 / 300.0) + 0.10 * m * at(self.seed, 907, x, y, 1 / 110.0)
                + 8 * at(self.seed, 905, x, y, 1 / 60.0))

    def _pinned(self, cx, cy) -> bool:
        """A landing beach and the water in front of it lie where the war map puts them (the assault's
        boats, lanes and timetable are laid on that shore); every other coast wanders."""
        c = self.cell(cx, cy)
        if c.biome == "beach":
            return True
        return c.sea and any(self.cell(cx + dx, cy + dy).biome == "beach"
                             for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))

    def lookup(self, xs, ys):
        """The cell each world point lies in, point by point: (cx array, cy array).  (For a map of the
        country: the ground itself is dealt out by the allotment, in `country`.)"""
        xs, ys = np.asarray(xs, np.float64), np.asarray(ys, np.float64)
        tx, ty = self._warp(xs, ys)
        cx, cy = np.floor(tx / self.cw).astype(np.int64), np.floor(ty / self.ch).astype(np.int64)
        px, py = np.floor(xs / self.cw).astype(np.int64), np.floor(ys / self.ch).astype(np.int64)
        fixed = np.zeros(cx.shape, bool)
        for ax, ay in ((px, py), (cx, cy)):
            keys = ax * 100003 + ay
            for k in np.unique(keys):
                sel = keys == k
                i = int(np.argmax(sel))
                if self._pinned(int(ax.flat[i]), int(ay.flat[i])):
                    fixed |= sel
        return np.where(fixed, px, cx), np.where(fixed, py, cy)

    def cell_at(self, x, y) -> Cell:
        """The cell a world point lies in."""
        cx, cy = self.lookup(np.array([float(x)]), np.array([float(y)]))
        return self.cell(int(cx[0]), int(cy[0]))

    def country(self, x0, y0, w, h):
        """For the rectangle at (x0, y0): an index for each tile, the cells the indexes stand for, and the
        shore (1 the land's edge, 2 the shallows).

        A tile takes the country of the allotment it lies in, and the allotments are dealt to the cells by
        a wandering rule, so two countries meet along field boundaries and not along a ruler.  The sea meets
        the land along a line that wanders the same way, tile by tile."""
        xs, ys = np.meshgrid(np.arange(x0, x0 + w, dtype=np.float64), np.arange(y0, y0 + h, dtype=np.float64),
                             indexing="ij")
        _, _, sx, sy = voronoi(xs, ys, ALLOTMENT, self.seed + 901, 0.9)
        ax, ay = self._warp(sx, sy)                      # by the allotment: the countries
        tx, ty = self._warp(xs, ys)                      # by the tile: the coast
        cells, index = [], {}

        def look(fx, fy):
            cx, cy = np.floor(fx / self.cw).astype(np.int64), np.floor(fy / self.ch).astype(np.int64)
            keys = cx * 100003 + cy
            out = np.zeros(cx.shape, np.int16)
            for k in np.unique(keys):
                sel = keys == k
                i = int(np.argmax(sel))
                key = (int(cx.flat[i]), int(cy.flat[i]))
                if key not in index:
                    index[key] = len(cells)
                    cells.append(self.cell(*key))
                out[sel] = index[key]
            return out
        plain, land, coast = look(xs, ys), look(ax, ay), look(tx, ty)
        near = [look(tx + dx, ty + dy) for dx, dy in ((5, 0), (-5, 0), (0, 5), (0, -5))]
        sea = np.array([c.sea for c in cells])
        pin = np.array([self._pinned(c.cx, c.cy) for c in cells])
        # the sea is the tile's own answer; the land an allotment's (and where an allotment's answer is the
        # sea but the tile's is land, the tile's)
        cid = np.where(sea[coast] | sea[land], coast, land)
        fixed = pin[plain] | pin[cid]
        cid = np.where(fixed, plain, cid).astype(np.int16)
        wet = sea[cid]
        other = np.zeros(wet.shape, bool)
        for n in near:
            other |= sea[n] != wet
        shore = np.where(other & ~fixed, np.where(wet, 2, 1), 0).astype(np.int8)
        return cid, cells, shore

    def weights(self, x0, y0, w, h):
        """How much of each neighbouring cell's lie of the land a tile has: [(cell, weight array)], summing to 1."""
        def axis(start, n, size):
            u = (np.arange(start, start + n, dtype=np.float64) + 0.5) / size - 0.5
            i = np.floor(u).astype(np.int64)
            f = u - i
            f = f * f * (3 - 2 * f)
            return {int(c): np.where(i == c, 1 - f, 0.0) + np.where(i + 1 == c, f, 0.0)
                    for c in np.unique(np.concatenate([i, i + 1]))}
        cols, rows = axis(x0, w, self.cw), axis(y0, h, self.ch)
        return [(self.cell(cx, cy), np.outer(wx, wy).astype(np.float32))
                for cx, wx in cols.items() for cy, wy in rows.items()]

    # ------------------------------------------------------------ roads
    def _wants(self, a, b) -> bool:
        a, b = sorted((a, b))
        ca, cb = self.cell(*a), self.cell(*b)
        if ca.sea or cb.sea:
            return False
        p = min(ROAD_CHANCE.get(ca.country, 0.6), ROAD_CHANCE.get(cb.country, 0.6))
        if a[0] != b[0] and a[1] != b[1]:
            p *= 0.45                     # (a road across the corner: fewer, but they break the grid)
        else:
            p *= 0.85
        return ihash(self.seed, a[0], a[1], b[0], b[1], 5) % 1000 < p * 1000

    def linked(self, a, b) -> bool:
        """Does a road run between these two neighbouring cells?  (The same answer from either end.)"""
        if self.cell(*a).sea or self.cell(*b).sea:
            return False
        if self._wants(a, b):
            return True
        if a[0] != b[0] and a[1] != b[1]:
            return False                  # (only the roads along and across are ever forced)
        for c, o in ((a, b), (b, a)):
            cell = self.cell(*c)
            dx, dy = o[0] - c[0], o[1] - c[1]
            # a river is crossed, on both banks; and no place is off the roads altogether
            if (cell.river == "v" and dy == 0) or (cell.river == "h" and dx == 0):
                return True
            if dx == 0 and not any(self._wants(c, (c[0] + ex, c[1] + ey))
                                   for ex, ey in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                return True
        return False

    def road(self, a, b):
        """The road between two neighbouring cells' hubs: its tiles in order, and what sort of road it is."""
        a, b = sorted((a, b))
        rd = self._roads.get((a, b))
        if rd is None:
            ca, cb = self.cell(*a), self.cell(*b)
            seed = ihash(self.seed, a[0], a[1], b[0], b[1], 9)
            main = ca.country in MAIN_ROAD or cb.country in MAIN_ROAD
            rd = dict(pts=curve(ca.hub, cb.hub, seed, meander=0.07), width=2 if main else 1, seed=seed,
                      sunken=ihash(seed, 3) % 100 < 80)
            if len(self._roads) > 400:
                self._roads.clear()
            self._roads[(a, b)] = rd
        return rd

    def lanes(self, cell):
        """The tracks from a cell's outlying farms and hamlets to its hub."""
        hit = self._roads.get(("lanes", cell.cx, cell.cy))
        if hit is not None:
            return hit
        out = []
        hx, hy = cell.hub
        for f in cell.features:
            if f["kind"] == "village" and math.hypot(f["x"] - hx, f["y"] - hy) > f["spread"] + 12:
                seed = ihash(cell.seed, f["x"], f["y"], 11)
                out.append(dict(pts=curve((f["x"], f["y"]), (hx, hy), seed, meander=0.1), width=1, seed=seed,
                                sunken=ihash(seed, 3) % 100 < 50, lane=True))
        self._roads[("lanes", cell.cx, cell.cy)] = out
        return out

    def roads_near(self, x0, y0, w, h, pad=4):
        """Every road with a tile in (or just beside) the rectangle."""
        c0x, c1x = (x0 - pad) // self.cw - 1, (x0 + w + pad) // self.cw + 1
        c0y, c1y = (y0 - pad) // self.ch - 1, (y0 + h + pad) // self.ch + 1
        out = []
        for cx in range(c0x, c1x + 1):
            for cy in range(c0y, c1y + 1):
                if self.cell(cx, cy).sea:
                    continue
                for o in ((cx + 1, cy), (cx, cy + 1), (cx + 1, cy + 1), (cx + 1, cy - 1)):
                    if self.linked((cx, cy), o):
                        out.append(self.road((cx, cy), o))
                out.extend(self.lanes(self.cell(cx, cy)))
        keep = []
        for rd in out:
            p = rd["pts"]
            if ((p[:, 0] >= x0 - pad) & (p[:, 0] < x0 + w + pad) & (p[:, 1] >= y0 - pad) & (p[:, 1] < y0 + h + pad)).any():
                keep.append(rd)
        return keep

    def way(self, a, b, limit=4000):
        """The way across country from world point a to world point b, by the roads: the points to make for,
        in order.  (Roads go round what a straight line would walk into - a river has a bridge where a road
        crosses it - so a long journey is planned along them, and each leg of it on the ground as it is met.)"""
        import heapq
        ca = (int(a[0] // self.cw), int(a[1] // self.ch))
        cb = (int(b[0] // self.cw), int(b[1] // self.ch))
        if ca == cb or math.hypot(a[0] - b[0], a[1] - b[1]) < 160 or self.cell(*ca).sea or self.cell(*cb).sea:
            return [tuple(a), tuple(b)]
        goal = self.cell(*cb).hub
        seen, came = {ca: 0.0}, {}
        heap = [(math.hypot(self.cell(*ca).hub[0] - goal[0], self.cell(*ca).hub[1] - goal[1]), ca)]
        while heap and len(seen) < limit:
            _, c = heapq.heappop(heap)
            if c == cb:
                break
            hx, hy = self.cell(*c).hub
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                n = (c[0] + dx, c[1] + dy)
                if not self.linked(c, n):
                    continue
                nx, ny = self.cell(*n).hub
                cost = seen[c] + math.hypot(nx - hx, ny - hy)
                if cost < seen.get(n, 1e18):
                    seen[n] = cost
                    came[n] = c
                    heapq.heappush(heap, (cost + math.hypot(nx - goal[0], ny - goal[1]), n))
        if cb not in came:
            return [tuple(a), tuple(b)]            # (no road joins them: across country, as best a man can)
        cells = [cb]
        while cells[-1] != ca:
            cells.append(came[cells[-1]])
        cells.reverse()
        out = [tuple(a)]
        for c, n in zip(cells, cells[1:]):
            pts = self.road(c, n)["pts"]
            if (c, n) != tuple(sorted((c, n))):
                pts = pts[::-1]
            out.extend((int(x), int(y)) for x, y in pts[::6])
        out.append(tuple(b))
        return out

    # ------------------------------------------------------------ the streets of a town
    def streets(self, axis, index):
        """Where the streets cross one cell's width (axis 0) or height (axis 1): the same lines for every town
        that reaches here, so the town on one side of a line and the town on the other are one town."""
        size = self.cw if axis == 0 else self.ch
        r = random.Random(ihash(self.seed, axis, index, 41))
        out = [0]
        while out[-1] < size:
            out.append(out[-1] + r.randint(15, 23))
        out.pop()
        if size - out[-1] < 11 and len(out) > 1:
            out.pop()                     # (no sliver of a block against the next line)
        return out

    # ------------------------------------------------------------ what stands near a piece of ground
    def features_near(self, x0, y0, w, h):
        """The villages, hamlets and farms with any part in the rectangle (the ones that are really built:
        where two would stand on each other, the larger is the one that's there)."""
        c0x, c1x = x0 // self.cw - 1, (x0 + w - 1) // self.cw + 1
        c0y, c1y = y0 // self.ch - 1, (y0 + h - 1) // self.ch + 1
        out = []
        for cx in range(c0x, c1x + 1):
            for cy in range(c0y, c1y + 1):
                for f in self.cell(cx, cy).features:
                    if f["x"] + f["hx"] < x0 or f["x"] - f["hx"] >= x0 + w or \
                            f["y"] + f["hy"] < y0 or f["y"] - f["hy"] >= y0 + h:
                        continue
                    if not self._crowded(f):
                        out.append(f)
        return out

    def _crowded(self, f) -> bool:
        cx, cy = f["cell"]
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for g in self.cell(cx + dx, cy + dy).features:
                    if g is f or g["rank"] <= f["rank"]:
                        continue
                    if abs(g["x"] - f["x"]) <= g["hx"] + f["hx"] and abs(g["y"] - f["y"]) <= g["hy"] + f["hy"]:
                        return True
        return False


def lone(spec) -> World:
    """A world that is all one kind of country, for a field made on its own (a test, a drill ground)."""
    w, h = spec.get("w", 180), spec.get("h", 120)
    base = {k: spec.get(k) for k in ("biome", "climate", "inland", "east", "lang", "ruin", "sea_edge")}
    base = {k: v for k, v in base.items() if v is not None}
    river, seed = spec.get("river"), spec.get("seed", 1)

    def source(cx, cy):
        d = dict(base, seed=seed if (cx, cy) == (0, 0) else ihash(seed, cx, cy))
        if (river == "v" and cx == 0) or (river == "h" and cy == 0):
            d["river"] = river
        if (cx, cy) != (0, 0):
            d.pop("sea_edge", None)
            if d.get("biome") == "beach":
                d["biome"] = d.get("inland", "bocage")
        return d
    return World(w, h, seed, source)


# ---------------------------------------------------------------- lines on the ground
def curve(a, b, seed, meander=0.07) -> np.ndarray:
    """The tiles of a road from a to b, in order: the straight line, wandering as a road does."""
    ax, ay, bx, by = float(a[0]), float(a[1]), float(b[0]), float(b[1])
    length = math.hypot(bx - ax, by - ay)
    if length < 1:
        return np.array([[int(round(ax)), int(round(ay))]], np.int64)
    r = random.Random(seed)
    f1, f2 = r.uniform(0.6, 1.4), r.uniform(1.8, 3.2)
    p1, p2 = r.uniform(0, 1), r.uniform(0, 1)
    amp = meander * length * r.uniform(0.5, 1.0)
    t = np.linspace(0.0, 1.0, int(length * 2.5) + 2)
    off = amp * np.sin(np.pi * t) * (0.65 * np.sin(2 * np.pi * (f1 * t + p1)) + 0.35 * np.sin(2 * np.pi * (f2 * t + p2)))
    nx, ny = -(by - ay) / length, (bx - ax) / length
    x = np.rint(ax + (bx - ax) * t + nx * off).astype(np.int64)
    y = np.rint(ay + (by - ay) * t + ny * off).astype(np.int64)
    keep = np.ones(len(x), bool)
    keep[1:] = (x[1:] != x[:-1]) | (y[1:] != y[:-1])
    return np.stack([x[keep], y[keep]], axis=1)


# ---------------------------------------------------------------- a country's own dice
def land(c: Cell) -> dict:
    r = c.rng("land")
    b = c.country
    d: dict[str, object] = dict(woods=0.0, wood_scale=0.035, wood_salt=3, wood_at=None)
    if b == "farmland":
        d.update(style=r.choice(["open", "fenced", "fenced", "walls", "hedged", "open"]), small=r.randint(12, 20),
                 big=r.randint(26, 40), woods=r.uniform(0.06, 0.2), ridged=r.random() < 0.4)
    elif b == "bocage":
        d.update(small=r.randint(10, 16), big=r.randint(22, 34), woods=r.uniform(0.03, 0.12))
    elif b == "forest":
        d.update(woods=r.uniform(0.4, 0.7), density=r.uniform(0.35, 0.6), bush=r.uniform(0.3, 0.55),
                 lakes=r.random() < 0.5, wood_scale=0.02)
    elif b in ("village", "farmland_light"):
        d.update(style=r.choice(["open", "fenced"]), woods=0.08)
    elif b == "town":
        d.update(style=r.choice(["fenced", "hedged", "walls"]), woods=0.05)
    elif b == "steppe":
        d.update(woods=0.04)
    elif b == "desert":
        d.update(scarp=r.random() < 0.6, salt=r.random() < 0.3)
    elif b == "hills":
        d.update(style=r.choice(("walls", "terrace", "walls")), ridged=r.random() < 0.5, sheep=r.random() < 0.45,
                 woods=0.12)
    elif b in ("mountain", "abbey"):
        d.update(woods=0.08)
    elif b == "marsh":
        d.update(woods=0.08)
    elif b == "jungle":
        d.update(bamboo=r.uniform(0, 0.25), wood_scale=0.035, wood_salt=70, wood_at=-0.35)
    if d["wood_at"] is None:
        w_val = d["woods"]
        d["wood_at"] = 1 - (w_val if isinstance(w_val, (int, float)) else 0.0) * 2.2       # (the same threshold mapgen.Gen.forests cuts the noise at)
    return d


# ---------------------------------------------------------------- what was built in a country
def _styles(c):
    if c.climate == "desert":
        return ("desert_house",)
    if c.climate == "tropical":
        return ("hut", "hut", "house")
    if c.east:
        return ("izba", "izba", "barn", "shed")
    return ("farmhouse", "house", "barn", "shed")


def plan(c: Cell):
    """A cell's hub and its settlements, from its own seed: (hub, [feature])."""
    wd = c.world
    cw, ch = wd.cw, wd.ch
    r = c.rng("plan")
    b = c.country
    feats = []
    cap = max(8, ch // 2 - 30)            # (a village reaches no further than the cell next door)

    def pos(mx=30, my=25):
        return c.x0 + r.randint(min(mx, cw // 3), cw - min(mx, cw // 3)), \
            c.y0 + r.randint(min(my, ch // 3), ch - min(my, ch // 3))

    def village(x, y, n, styles=None, church=True, spread=22, ruin=0.0, poi=None, clear=None):
        spread = min(spread, cap)
        feats.append(dict(kind="village", x=int(x), y=int(y), n=n, styles=styles or _styles(c), church=church,
                          spread=spread, ruin=ruin, poi=poi, clear=clear, cell=(c.cx, c.cy),
                          hx=int(spread * 1.3) + 28, hy=spread + 28,
                          seed=ihash(c.seed, len(feats), 23), rank=(n, ihash(c.seed, len(feats), 29))))

    # (anywhere in the middle two thirds of its own ground: so the roads between such places run every way,
    # and no map of them shows the squares the war is kept in)
    j = 7 if c.country in URBAN + ("factory", "abbey") else 3      # (a town keeps to the middle of its own country)
    hub = (c.x0 + cw // 2 + r.randint(-cw // j, cw // j), c.y0 + ch // 2 + r.randint(-ch // j, ch // j))
    farm = ("izba", "barn", "shed") if c.east or b == "steppe" else ("hut",) if c.climate == "tropical" or b == "jungle" \
        else ("desert_house",) if c.climate == "desert" else ("farmhouse", "barn", "shed")
    if c.sea or b in ("sea",):
        return hub, feats
    if b in ("farmland", "farmland_light"):
        village(*hub, n=r.randint(3, 11), spread=r.randint(18, 36))
        if r.random() < 0.25:                           # a second hamlet across the fields
            village(*pos(), n=r.randint(2, 5), styles=("farmhouse", "barn", "shed"), church=False, spread=10)
    elif b == "bocage":
        for _ in range(r.randint(1, 4)):
            village(*pos(), n=r.randint(2, 5), styles=("farmhouse", "barn", "shed"), church=r.random() < 0.25,
                    spread=r.randint(8, 16), poi="the farm" if r.random() < 0.6 else None)
    elif b == "forest":
        if r.random() < 0.4:
            village(*pos(), n=r.randint(2, 5), styles=("izba", "barn", "shed") if c.climate == "winter"
                    else ("farmhouse", "barn", "shed"), church=False)
    elif b == "village":
        village(*hub, n=r.randint(10, 18), ruin=c.ruin if c.ruin is not None else 0.1, spread=30)
    elif b == "steppe":
        village(*hub, n=r.randint(4, 9), styles=("izba", "izba", "barn", "shed"), spread=18)
    elif b == "desert":
        if r.random() < 0.5:
            village(*pos(), n=r.randint(1, 4), styles=("desert_house",), church=False, spread=8, poi="the bir")
    elif b == "hills":
        village(*pos(), n=r.randint(2, 5), styles=("farmhouse", "farmhouse", "shed") if c.climate != "tropical"
                else ("hut",), church=False, spread=12)
    elif b in ("mountain", "abbey"):
        for _ in range(r.randint(1, 3)):
            x, y = pos(25, 20)
            if b == "abbey" and abs(x - c.x0 - cw // 2) < 60 and abs(y - c.y0 - ch // 2) < 50:
                continue                                # (the abbey has the summit)
            village(x, y, n=r.randint(1, 3), styles=("farmhouse", "shed"), church=False, spread=8, ruin=0.4)
    elif b == "marsh":
        if r.random() < 0.5:
            village(*pos(), n=r.randint(2, 4), church=False)
    elif b == "jungle":
        if r.random() < 0.5:
            village(*pos(), n=r.randint(3, 6), styles=("hut",), church=False, spread=10, clear="kunai")
    if c.biome == "beach" and b not in ("volcanic", "jungle"):
        village(c.x0 + cw // 2 + r.randint(-30, 30), c.y0 + ch // 2 + r.randint(-10, 10), n=r.randint(3, 7),
                styles=("farmhouse", "house", "barn"))
    # a bigger country is more of the same: outlying farms and hamlets
    if wd.k >= 1.3 and b not in ("town", "city_ruins", "factory", "abbey", "volcanic", "desert") and c.biome != "beach":
        for _ in range(int((wd.k - 1) * 2.2 + r.random())):
            village(*pos(20, 16), n=r.randint(1, 4), styles=farm, church=False, spread=9,
                    poi=r.choice(("the farm", "the outlying farm", "the hamlet")) if r.random() < 0.5 else None)
    # the hub keeps out of the river
    if c.river:
        line = (c.cx + c.river_pos) * cw if c.river == "v" else (c.cy + c.river_pos) * ch
        i = 0 if c.river == "v" else 1
        if abs(hub[i] - line) < 34:
            side = 1 if r.random() < 0.5 else -1
            moved = int(line + side * 34)
            hub = (moved, hub[1]) if i == 0 else (hub[0], moved)
            for f in feats:
                if (f["x"], f["y"]) != hub and abs((f["x"], f["y"])[i] - line) < f["spread"] + 30:
                    f["x" if i == 0 else "y"] = int(line + side * (f["spread"] + 30))
            if feats and b in ("farmland", "farmland_light", "village", "steppe"):
                feats[0]["x"], feats[0]["y"] = hub
    return hub, feats
