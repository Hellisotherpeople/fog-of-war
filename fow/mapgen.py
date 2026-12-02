"""A piece of the ground, made on a sheet.

generate(spec) builds a GameMap for one kept piece of the country.  The country itself is terrain.py's
(a function of world coordinates): spec says where the sheet lies (`origin`, in world tiles) and gives the
`world` to read; a spec with neither is a field on its own, all one kind of country (terrain.lone).
Other spec keys: biome, climate, seed, w, h, attacker_edge (the edge the enemy lies beyond, or None),
defender_side (who holds the ground), fort (0-3), front (front.Front, for where the works are dug),
sea_edge (a landing beach's edge), installations, intensity (pre-battle damage 0..2), name, special (set).
"""
from __future__ import annotations

import bisect
import random
import zlib

import numpy as np
import tcod

from . import terrain
from . import tiles as T
from .constants import MAP_H, MAP_W
from .gamemap import GameMap, Mine, Objective

OPP = {"N": "S", "S": "N", "E": "W", "W": "E"}

PALETTES = {
    "summer": dict(ground="grass", ground2="dirt", tall="tall_grass", tree="tree", tree2="tree",
                   bush="bush", field=("wheat", "wheat", "plowed", "tall_grass", "corn"),
                   road="road", water="shallow", deep="deep", trench="trench", mud="mud"),
    "autumn": dict(ground="grass_autumn", ground2="mud", tall="tall_grass", tree="tree_autumn",
                   tree2="tree", bush="bush", field=("plowed", "plowed", "grass_autumn", "mud"),
                   road="road", water="shallow", deep="deep", trench="trench", mud="mud"),
    "winter": dict(ground="snow", ground2="deep_snow", tall="deep_snow", tree="tree_snow",
                   tree2="pine", bush="bush_snow", field=("snow", "deep_snow", "snow"),
                   road="road", water="ice", deep="ice", trench="trench_snow", mud="snow"),
    "desert": dict(ground="sand", ground2="rock_ground", tall="scrub", tree="palm", tree2="palm",
                   bush="scrub", field=("sand", "rock_ground"), road="road", water="shallow",
                   deep="deep", trench="trench", mud="sand"),
    "mediterranean": dict(ground="grass_dry", ground2="rock_ground", tall="tall_grass_dry",
                          tree="olive", tree2="tree", bush="scrub",
                          field=("wheat", "grass_dry", "plowed", "tall_grass_dry"),
                          road="road", water="shallow", deep="deep", trench="trench",
                          mud="dirt"),
    "tropical": dict(ground="grass", ground2="mud", tall="kunai", tree="palm", tree2="tree",
                     bush="jungle", field=("paddy", "kunai", "tall_grass"), road="road",
                     water="shallow", deep="deep", trench="trench", mud="mud"),
    "volcanic": dict(ground="ash", ground2="rock_ground", tall="scrub", tree="dead_tree",
                     tree2="palm", bush="scrub", field=("ash", "rock_ground"), road="road",
                     water="shallow", deep="deep", trench="trench", mud="ash"),
}

# how many storeys (a church: its tower; a flat-roofed house: its roof; a barn: the hayloft)
STOREYS = {"farmhouse": 2, "house": 2, "townhouse": 3, "barn": 2, "church": 4, "factory": 2, "desert_house": 2,
           "abbey": 3, "izba": 1, "hut": 1, "shed": 1, "bunker": 1, "log_bunker": 1,
           # the landmarks (landmarks.py)
           "windmill": 3, "post_mill": 3, "chateau": 3, "station": 2, "chapel": 1, "kiln": 1, "elevator": 4,
           "bungalow": 1, "white_church": 3, "shrine": 1, "temple": 1, "pagoda": 5, "tower": 2, "white_house": 2,
           "marabout": 2, "keep": 3, "lighthouse": 4}
CELLARS = {"farmhouse": 0.78, "house": 0.7, "townhouse": 0.9, "church": 0.55, "abbey": 0.85, "izba": 0.45,
           "desert_house": 0.2, "factory": 0.5, "chateau": 0.95, "station": 0.5, "keep": 0.8, "white_house": 0.35,
           "inn": 0.8, "town_hall": 0.7, "hospital": 0.7, "school": 0.6}

STYLE = {
    # style: (wall, floor, window chance, furniture)
    "farmhouse": ("wall_stone", "floor_stone", 0.35, "house"),
    "house": ("wall_brick", "floor_wood", 0.45, "house"),
    "townhouse": ("wall_brick", "floor_wood", 0.55, "house"),
    "barn": ("wall_wood", "floor_wood", 0.1, "barn"),
    "shed": ("wall_wood", "dirt", 0.1, "barn"),
    "church": ("wall_stone", "floor_stone", 0.3, "church"),
    "izba": ("wall_log", "floor_wood", 0.3, "house"),
    "hut": ("wall_thatch", "dirt", 0.15, "hut"),
    "bunker": ("wall_concrete", "floor_concrete", 0.0, "bunker"),
    "factory": ("wall_factory", "floor_concrete", 0.25, "factory"),
    "desert_house": ("wall_stone", "floor_stone", 0.15, "house"),
    "abbey": ("wall_stone", "floor_stone", 0.25, "church"),
    "log_bunker": ("wall_log", "dirt", 0.0, "bunker"),
    # the landmarks (landmarks.py)
    "windmill": ("wall_stone", "floor_wood", 0.25, "mill"),
    "post_mill": ("wall_wood", "floor_wood", 0.2, "mill"),
    "chateau": ("wall_stone", "floor_wood", 0.55, "house"),
    "station": ("wall_brick", "floor_wood", 0.5, "station"),
    "chapel": ("wall_stone", "floor_stone", 0.2, "shrine"),
    "kiln": ("wall_brick", "dirt", 0.0, "none"),
    "elevator": ("wall_concrete", "floor_concrete", 0.12, "factory"),
    "bungalow": ("wall_wood", "floor_wood", 0.5, "house"),
    "white_church": ("wall_white", "floor_stone", 0.3, "church"),
    "shrine": ("wall_wood", "floor_wood", 0.15, "shrine"),
    "temple": ("wall_brick", "floor_stone", 0.2, "shrine"),
    "pagoda": ("wall_brick", "floor_wood", 0.3, "none"),
    "tower": ("wall_stone", "floor_stone", 0.3, "none"),
    "white_house": ("wall_white", "floor_stone", 0.2, "house"),
    "marabout": ("wall_white", "floor_stone", 0.0, "shrine"),
    "keep": ("wall_stone", "floor_stone", 0.25, "none"),
    "lighthouse": ("wall_white", "floor_stone", 0.2, "none"),
}


class Gen:
    """One piece of the ground, made on its own sheet.

    The country itself comes from terrain.py, which answers for any world coordinate: so the sheet has an
    origin, and every layer below (the kind of country, the fields, the woods, the roads, the streets of a
    town) is read off the world and not drawn on the sheet.  What is put down on this sheet alone - a
    windmill, a trench, a depot - keeps inside it."""

    def __init__(self, spec: dict):
        self.spec = spec
        self.seed = spec.get("seed", 1)
        self.rng = random.Random(self.seed)
        self.w = spec.get("w", MAP_W)
        self.h = spec.get("h", MAP_H)
        self.world = spec.get("world") or terrain.lone(spec)
        self.ox, self.oy = spec.get("origin", (0, 0))
        self.private = bool(spec.get("private"))            # a village's own sheet, made to be laid on the ground
        self.m = GameMap(self.w, self.h, self.seed)
        self.m.biome = spec.get("biome", "farmland")
        self.m.climate = spec.get("climate", "summer")
        self.m.name = spec.get("name", "sector")
        self.pal = PALETTES.get(self.m.climate, PALETTES["summer"])
        self.roads: list[list[tuple[int, int]]] = []
        self.protected = np.zeros((self.w, self.h), bool)   # don't overwrite (roads, water)
        self.positions: list[dict] = []                     # defensive positions for spawns
        self.poi: list[tuple[str, int, int, int]] = []      # candidate objectives
        self.att = spec.get("attacker_edge")
        self.fort = spec.get("fort", 0)
        self.k = (self.w * self.h) / float(MAP_W * MAP_H)    # how much more country than the standard field
        wd = self.world
        self.gx, self.gy = np.meshgrid(np.arange(self.ox, self.ox + self.w, dtype=np.int64),
                                       np.arange(self.oy, self.oy + self.h, dtype=np.int64), indexing="ij")
        self.home = wd.cell((self.ox + self.w // 2) // wd.cw, (self.oy + self.h // 2) // wd.ch)
        # which country each tile lies in (one tile further east and south, for where the fields end)
        self.cidx, self.cells, shore = wd.country(self.ox, self.oy, self.w + 1, self.h + 1)
        self.cid = self.cidx[:self.w, :self.h]
        self.shore = shore[:self.w, :self.h]                # 1 the land's edge on a coast, 2 the shallows
        self.river_d = np.full((self.w, self.h), 1e6, np.float32)   # how far each tile is from a river's middle
        self.wet: list = []                                 # (how deep in the water's hollow 0..1, the level)
        self._nz: dict = {}
        self._laid: list = []

    # ---------------------------------------------------------------- helpers
    def key(self, name: str) -> str:
        v = self.pal.get(name, name)
        return v if isinstance(v, str) else name

    def noise(self, scale=0.05, octaves=4, salt=0) -> np.ndarray:
        """The world's noise under this sheet (read it, don't write on it: the next caller gets the same array)."""
        n = self._nz.get((scale, salt))
        if n is None:
            n = self._nz[(scale, salt)] = terrain.field(self.world.seed, salt, self.ox, self.oy, self.w, self.h, scale)
        return n

    def rand(self, salt=0) -> np.ndarray:
        """A number in [0, 1) for every tile, the same for that tile on any sheet."""
        return terrain.hash01(self.gx, self.gy, self.world.seed * 31 + salt)

    def _where(self, where=None) -> np.ndarray:
        return ~self.protected if where is None else where & ~self.protected

    def put(self, x, y, key, force=False):
        if 0 <= x < self.w and 0 <= y < self.h and (force or not self.protected[x, y]):
            self.m.t[x, y] = T.ID[key]

    def get(self, x, y) -> str:
        return T.DEFS[int(self.m.t[x, y])].key

    def area_free(self, x0, y0, x1, y1) -> bool:
        if x0 < 1 or y0 < 1 or x1 >= self.w - 1 or y1 >= self.h - 1:
            return False
        return not self.protected[x0:x1 + 1, y0:y1 + 1].any()

    def _crosses(self, x0, y0, bw, bh) -> bool:
        """Would a building here lie across the edge of the piece of ground it's kept in?  (A house is kept
        whole, with its floors, by one piece; a village is not, and lies across as many as it likes.)"""
        wd = self.world
        ax, ay = self.ox + x0, self.oy + y0
        return (ax - 1) // wd.cw != (ax + bw + 1) // wd.cw or (ay - 1) // wd.ch != (ay + bh + 1) // wd.ch

    def mask_where(self, keys) -> np.ndarray:
        ids = [T.ID[k] for k in keys]
        return np.isin(self.m.t, ids)

    def depth_coord(self, x, y) -> float:
        """0 at attacker edge, 1 at defender edge."""
        a = self.att
        if a == "N":
            return y / self.h
        if a == "S":
            return 1 - y / self.h
        if a == "W":
            return x / self.w
        if a == "E":
            return 1 - x / self.w
        return 0.5

    def point_at_depth(self, depth: float, lateral: float) -> tuple[int, int]:
        a = self.att or "N"
        if a in ("N", "S"):
            y = int(depth * (self.h - 1)) if a == "N" else int((1 - depth) * (self.h - 1))
            return int(lateral * (self.w - 1)), y
        x = int(depth * (self.w - 1)) if a == "W" else int((1 - depth) * (self.w - 1))
        return x, int(lateral * (self.h - 1))

    # ---------------------------------------------------------------- the layers of a country
    def base_ground(self, where=None, tall_amt=0.15, mud_amt=0.08):
        n1 = self.noise(0.06, salt=1)
        n2 = self.noise(0.11, salt=2)
        w = self._where(where)
        t = self.m.t
        t[w] = T.ID[self.key("ground")]
        t[w & (n1 > 1 - tall_amt * 2.2)] = T.ID[self.key("tall")]
        t[w & (n2 > 1 - mud_amt * 2.5)] = T.ID[self.key("ground2")]

    def forests(self, where=None, amount=0.2, density=0.55, scale=0.035, bush=0.35, salt=3,
                tree=None, tree2=None):
        n = self.noise(scale, salt=salt)
        thresh = 1 - amount * 2.2
        mask = (n > thresh) & self._where(where)
        rnd = self.rand(salt)
        t1 = T.ID[tree or self.key("tree")]
        t2 = T.ID[tree2 or self.key("tree2")]
        b = T.ID[self.key("bush")]
        inner = mask & (n > thresh + 0.12)
        self.m.t[mask & (rnd < density * 0.6)] = t1
        self.m.t[inner & (rnd < density) & (rnd >= density * 0.6)] = t2
        self.m.t[mask & (rnd >= density) & (rnd < density + bush * (1 - density))] = b
        return mask

    def scatter(self, key, prob, where=None, salt=0):
        mask = (self.rand(zlib.crc32(key.encode()) % 100000 + 1000 + salt) < prob) & self._where(where)
        self.m.t[mask] = T.ID[key]

    def ridges(self, where=None, amount=0.08, key="cliff", scale=0.03, salt=40):
        n = self.noise(scale, octaves=3, salt=salt)
        ridge = (np.abs(n) < amount) & self._where(where)
        # passes
        ridge &= self.noise(0.1, salt=salt + 1) < 0.45
        self.m.t[ridge] = T.ID[key]
        return ridge

    def lakes(self, where=None, amount=0.08, salt=50):
        n = self.noise(0.025, octaves=3, salt=salt)
        w = self._where(where)
        thresh = 1 - amount * 2.5
        lake = (n > thresh) & w
        shore = (n > thresh - 0.06) & ~lake & w
        self.m.t[lake] = T.ID[self.key("deep")]
        self.m.t[shore] = T.ID[self.key("water")]
        self.protected |= lake
        self.wet.append((np.where(w | lake, np.clip((n - (thresh - 0.16)) / 0.1, 0.0, 1.0), 0.0), None))

    GRAINS = (12, 16, 20, 26, 34, 46, 60)

    def fields(self, where=None, style="open", min_size=14, max_size=30):
        """The fields of a country: parcels that are where they are, whoever asks, with what the country
        bounds its fields with - a bocage hedge, a fence, a dry-stone wall, nothing at all."""
        size = (min_size + max_size) * 0.42
        grain = min(self.GRAINS, key=lambda g: abs(g - size))
        wd = self.world
        xs, ys = np.meshgrid(np.arange(self.ox, self.ox + self.w + 1, dtype=np.float64),
                             np.arange(self.oy, self.oy + self.h + 1, dtype=np.float64), indexing="ij")
        # (a little wander in the lattice, so the bounds are not all ruled)
        wx = xs + 4 * terrain.field(wd.seed, 31, self.ox, self.oy, self.w + 1, self.h + 1, 1 / 38.0)
        wy = ys + 4 * terrain.field(wd.seed, 33, self.ox, self.oy, self.w + 1, self.h + 1, 1 / 38.0)
        ix, iy, _, _ = terrain.voronoi(wx, wy, grain, wd.seed + 35 + grain, 0.85)
        plot = (ix * 73856093) ^ (iy * 19349663) ^ (self.cidx.astype(np.int64) << 40)
        w, h = self.w, self.h
        ev = plot[:w, :h] != plot[1:, :h]                 # a bound on the east side of the tile
        eh = plot[:w, :h] != plot[:w, 1:]                 # ... on the south side
        where = self._where(where)
        t = self.m.t
        crops = np.array([T.ID[k] for k in tuple(self.pal["field"]) + (self.key("ground"),)], t.dtype)
        pick = (terrain.hash01(ix[:w, :h], iy[:w, :h], wd.seed + 37) * len(crops)).astype(np.int64)
        t[where] = crops[pick][where]
        if style == "terrace":
            t[where] = T.ID["plowed_ridges"]
        if style == "open":
            return
        edge = (ev | eh) & where
        blk = terrain.hash01(self.gx // 3, self.gy // 3, wd.seed + 39)
        rnd = self.rand(41)
        if style in ("bocage", "hedged"):
            t[edge & (blk > 0.11)] = T.ID["hedge"]
            if style == "bocage":
                t[edge & (blk > 0.11) & (rnd < 0.08)] = T.ID[self.key("tree")]
        elif style == "fenced":
            sel = edge & (blk > 0.14) & (rnd < 0.7)
            t[sel & eh] = T.ID["fence_h"]
            t[sel & ev] = T.ID["fence"]
        else:
            t[edge & (blk > (0.24 if style == "terrace" else 0.14))] = T.ID["low_wall"]

    # ---------------------------------------------------------------- roads & rivers
    def road(self, start, end, width=1, key=None, meander=12.0, salt=10, sunken=False):
        """A spur laid on this sheet alone (to a station, a quarry): round the houses, not through them."""
        key = key or self.key("road")
        n = self.noise(0.08, salt=salt + len(self.roads))
        cost = (1 + (n + 1) * meander).astype(np.int32)
        cost[self.m.t == T.ID["deep"]] = 40
        cost[T.HARD[self.m.t] | ~T.WALK[self.m.t] & self.protected] += 80
        if self.__dict__.get("strand") is not None:
            cost[self.strand] += 80                       # (a spur goes round a landing beach, not along it)
        from . import fastpath as _FP
        pts = _FP.path2d(cost, start, end, cardinal=2, diagonal=3)
        rid = T.ID[key]
        for x, y in pts:
            for dx in range(width):
                for dy in range(width):
                    xx, yy = x + dx, y + dy
                    if 0 <= xx < self.w and 0 <= yy < self.h:
                        if T.WATER[self.m.t[xx, yy]] >= 1 and self.get(xx, yy) != "marsh":
                            self.m.t[xx, yy] = T.ID["bridge"]
                        else:
                            self.m.t[xx, yy] = rid
                        self.protected[xx, yy] = True
        if sunken:
            # hedges on both sides (bocage sunken lane)
            for x, y in pts[2:-2]:
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    xx, yy = x + dx * width, y + dy * width
                    if 0 < xx < self.w - 1 and 0 < yy < self.h - 1 and not self.protected[xx, yy]:
                        if self.rng.random() < 0.8:
                            self.m.t[xx, yy] = T.ID["hedge"]
        self.roads.append(pts)
        return pts

    def edge_point(self, edge: str, frac: float | None = None) -> tuple[int, int]:
        f = frac if frac is not None else self.rng.uniform(0.15, 0.85)
        if edge == "N":
            return int(f * (self.w - 1)), 0
        if edge == "S":
            return int(f * (self.w - 1)), self.h - 1
        if edge == "W":
            return 0, int(f * (self.h - 1))
        return self.w - 1, int(f * (self.h - 1))

    def _roads(self):
        """The world's roads, where they cross this sheet: from village to village, bridging what they cross."""
        t = self.m.t
        marsh, bridge = T.ID["marsh"], T.ID["bridge"]
        strand = self.__dict__.get("strand")                # (a landing beach: the roads end where the sand begins)
        for rd in self.world.roads_near(self.ox, self.oy, self.w, self.h):
            pts = rd["pts"]
            lx, ly = pts[:, 0] - self.ox, pts[:, 1] - self.oy
            near = (lx >= -3) & (lx < self.w + 3) & (ly >= -3) & (ly < self.h + 3)
            run, crossing = [], []
            width = rd["width"]
            for i in np.nonzero(near)[0].tolist():
                x, y = int(lx[i]), int(ly[i])
                for dx in range(width):
                    for dy in range(width):
                        xx, yy = x + dx, y + dy
                        if not (0 <= xx < self.w and 0 <= yy < self.h) or (strand is not None and strand[xx, yy]):
                            continue
                        c = self.cells[self.cid[xx, yy]]
                        if T.WATER[t[xx, yy]] >= 1 and t[xx, yy] != marsh:
                            t[xx, yy] = bridge
                            crossing.append((xx, yy))
                        elif c.country in terrain.URBAN and self.m.climate != "desert":
                            t[xx, yy] = T.ID["cobble"]
                        elif c.country == "jungle" or rd.get("lane"):
                            t[xx, yy] = T.ID["dirt"]
                        else:
                            t[xx, yy] = T.ID[self.key("road")]
                        self.protected[xx, yy] = True
                if 0 <= x < self.w and 0 <= y < self.h and not (strand is not None and strand[x, y]):
                    run.append((x, y, i))
            if run:
                self.roads.append([(x, y) for x, y, _ in run])
                self._laid.append((rd, run))
            if crossing and not self.private:
                mx, my = crossing[len(crossing) // 2]
                self.poi.append(("the bridge", mx, my, 6))

    def _sunken(self):
        """The bocage lanes run between banks: a hedge either side, where there's room for one."""
        t = self.m.t
        rnd = self.rand(77)
        for rd, run in self._laid:
            if not rd["sunken"]:
                continue
            last = len(rd["pts"]) - 3
            for x, y, i in run:
                if i < 2 or i > last or self.cells[self.cid[x, y]].country != "bocage":
                    continue
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    xx, yy = x + dx * rd["width"], y + dy * rd["width"]
                    if 0 <= xx < self.w and 0 <= yy < self.h and not self.protected[xx, yy] and rnd[xx, yy] < 0.8:
                        t[xx, yy] = T.ID["hedge"]

    def _rivers(self):
        """The rivers the war map marks: each runs the length of its line, wandering as it goes."""
        wd = self.world
        t = self.m.t
        deep, shallow = T.ID[self.key("deep")], T.ID[self.key("water")]
        for cx in range(self.ox // wd.cw, (self.ox + self.w - 1) // wd.cw + 1):
            for cy in range(self.oy // wd.ch, (self.oy + self.h - 1) // wd.ch + 1):
                c = wd.cell(cx, cy)
                if not c.river or c.sea:
                    continue
                x0, x1 = max(0, c.x0 - self.ox), min(self.w, c.x0 + wd.cw - self.ox)
                y0, y1 = max(0, c.y0 - self.oy), min(self.h, c.y0 + wd.ch - self.oy)
                if x0 >= x1 or y0 >= y1:
                    continue
                ax = np.arange(x0, x1, dtype=np.float64) + self.ox
                ay = np.arange(y0, y1, dtype=np.float64) + self.oy
                if c.river == "v":
                    width = 4 + terrain.ihash(wd.seed, cx, 61) % 6
                    line = (cx + c.river_pos) * wd.cw
                    mid = np.rint(line + 14 * terrain.at(wd.seed, 20, np.full(len(ay), line), ay, 0.03))
                    d = np.abs(ax[:, None] - mid[None, :])
                else:
                    width = 4 + terrain.ihash(wd.seed, cy, 62) % 6
                    line = (cy + c.river_pos) * wd.ch
                    mid = np.rint(line + 10 * terrain.at(wd.seed, 20, ax, np.full(len(ax), line), 0.03))
                    d = np.abs(ay[None, :] - mid[:, None])
                sub = (slice(x0, x1), slice(y0, y1))
                half = width // 2
                wet = d <= half + 1
                t[sub][wet] = np.where(d >= half, shallow, deep)[wet]
                self.protected[sub] |= wet
                self.river_d[sub] = np.minimum(self.river_d[sub], d - half)
                # banks: mud and reeds
                bank = (d > half + 1) & (d <= half + 4) & (self.rand(21)[sub] < 0.25) & ~self.protected[sub]
                t[sub][bank] = T.ID[self.key("tall")]
        if (self.river_d < 1e5).any():
            self.wet.append((np.clip(1.0 - self.river_d / 55.0, 0.0, 1.0), 0.5))

    def _rails(self):
        """The railways: each runs the length of the country along its own line (a row or a column of the
        war map, wandering), so a train that leaves this ground arrives on the next."""
        wd = self.world
        t = self.m.t
        roads = [T.ID[k] for k in ("road", "paved", "cobble", "dirt")]
        strand = self.__dict__.get("strand")
        for axis in (0, 1):
            size, other = (wd.ch, wd.cw) if axis == 0 else (wd.cw, wd.ch)
            lo = (self.oy if axis == 0 else self.ox)
            hi = lo + (self.h if axis == 0 else self.w)
            n = self.w if axis == 0 else self.h
            along = np.arange(n, dtype=np.float64) + (self.ox if axis == 0 else self.oy)
            for line in range(lo // size - 1, (hi - 1) // size + 2):
                if terrain.ihash(wd.seed, axis, line, 151) % 100 >= (14 if axis == 0 else 9):
                    continue
                at = (line + 0.5) * size
                fixed = np.full(n, at)
                wob = terrain.at(wd.seed, 152 + axis, along if axis == 0 else fixed, fixed if axis == 0 else along, 1 / 420.0)
                across = np.rint(at + 0.22 * size * wob).astype(np.int64) - lo
                run = []
                prev = None
                for i in range(n):
                    a = int(across[i])
                    for b in ([a] if prev is None or prev == a else range(min(prev, a), max(prev, a) + 1)):
                        x, y = (i, b) if axis == 0 else (b, i)
                        if not (0 <= x < self.w and 0 <= y < self.h):
                            continue
                        if self.cells[self.cid[x, y]].sea or (strand is not None and strand[x, y]):
                            continue
                        if t[x, y] not in roads:                     # (a road stays a road: a level crossing)
                            t[x, y] = T.ID["bridge" if T.WATER[t[x, y]] >= 1 else "rail"]
                        self.protected[x, y] = True
                        run.append((x, y))
                    prev = a
                if len(run) > 20:
                    self.__dict__.setdefault("rails", []).append(run)

    def _streams(self):
        """The jungle's streams: they run where the land's own grain runs, and never stop at an edge."""
        t = self.m.t
        n = None
        for i, c in enumerate(self.cells):
            if c.country != "jungle":
                continue
            if n is None:
                n = np.abs(self.noise(1 / 230.0, salt=75))
            mask = (self.cid == i)
            t[mask & (n < 0.022)] = T.ID[self.key("water")]
            t[mask & (n < 0.009)] = T.ID[self.key("deep")]
            self.protected |= mask & (n < 0.022)
            self.wet.append((np.where(mask, np.clip(1.0 - n / 0.08, 0.0, 1.0), 0.0), None))

    # ---------------------------------------------------------------- buildings
    def building(self, x0, y0, bw, bh, style="house", ruin=0.0, door_side=None, rooms=True):
        if bw < 3 or bh < 3:
            return None
        if x0 < 1 or y0 < 1 or x0 + bw >= self.w - 1 or y0 + bh >= self.h - 1:
            return None
        if self._crosses(x0, y0, bw, bh):
            return None
        wall, floor, win_p, furn = STYLE[style]
        m = self.m
        wid, fid = T.ID[wall], T.ID[floor]
        # the footprint: not every shed in Europe is a box.  Wings, courtyards, apses and lean-tos.
        shape = "rect"
        r = self.rng.random()
        if furn == "church" and bw >= 11 and bh >= 11 and r < 0.45:
            shape = "cross"
        elif bw >= 9 and bh >= 8 and r < 0.30:
            shape = self.rng.choice(("L", "T", "U", "L"))
        elif max(bw, bh) >= 3.2 * min(bw, bh) and min(bw, bh) >= 4:
            shape = "long"
        mask = np.zeros((bw, bh), bool)
        if shape in ("rect", "long"):
            mask[:, :] = True

        def wing(ax, ay, aw, ah):
            mask[max(0, ax):min(bw, ax + aw), max(0, ay):min(bh, ay + ah)] = True

        if shape == "L":
            if bw >= bh:
                wing(0, 0, bw, max(3, bh // 2))
                wing(0, 0, max(3, bw // 2), bh)
            else:
                wing(0, 0, max(3, bw // 2), bh)
                wing(0, 0, bw, max(3, bh // 2))
        elif shape == "T":
            if bw >= bh:
                wing(0, 0, bw, max(3, bh // 2))
                wing(bw // 2 - 2, 0, 4, bh)
            else:
                wing(0, 0, max(3, bw // 2), bh)
                wing(0, bh // 2 - 2, bw, 4)
        elif shape == "U":
            wing(0, 0, bw, max(3, bh // 2))
            wing(0, 0, max(3, bw // 3), bh)
            wing(bw - max(3, bw // 3), 0, max(3, bw // 3), bh)
        elif shape == "cross":
            wing(0, bh // 2 - 2, bw, 4)
            wing(bw // 2 - 2, 0, 4, bh)
            wing(0, 0, max(3, bw // 3), bh // 3)
        if shape in ("rect", "long") and min(bw, bh) >= 5 and self.rng.random() < 0.25:
            # a chamfered or irregular corner: a bay, an apse, a lean-to pulled down
            for cx, cy, ax, ay in ((0, 0, 1, 1), (bw - 1, 0, -1, 1), (0, bh - 1, 1, -1), (bw - 1, bh - 1, -1, -1)):
                if self.rng.random() < 0.5:
                    span = self.rng.randint(1, min(3, min(bw, bh) - 2))
                    for k in range(span):
                        for j in range(span - k):
                            mask[min(bw - 1, max(0, cx + ax * k)), min(bh - 1, max(0, cy + ay * j))] = False
        if shape != "rect":
            # clear the courtyard ground the walls used to enclose
            for x in range(bw):
                for y in range(bh):
                    if not mask[x, y]:
                        m.t[x0 + x, y0 + y] = T.ID[self.key("ground")]
        m.t[x0:x0 + bw, y0:y0 + bh][mask] = wid
        inner_mask = mask.copy()
        inner_mask[0, :] = inner_mask[-1, :] = inner_mask[:, 0] = inner_mask[:, -1] = False
        inner_mask[1:, :] &= mask[:-1, :]
        inner_mask[:-1, :] &= mask[1:, :]
        inner_mask[:, 1:] &= mask[:, :-1]
        inner_mask[:, :-1] &= mask[:, 1:]
        m.t[x0:x0 + bw, y0:y0 + bh][inner_mask] = fid
        inner_cells = [(x0 + x, y0 + y) for x in range(bw) for y in range(bh) if inner_mask[x, y]]
        # partitions
        if shape == "rect" and rooms and bw >= 9 and bh >= 7 and furn in ("house", "church") and self.rng.random() < 0.8:
            px = x0 + self.rng.randint(3, bw - 4)
            m.t[px, y0 + 1:y0 + bh - 1] = wid
            gy = self.rng.randint(y0 + 1, y0 + bh - 2)
            m.t[px, gy] = T.ID["door_open"] if self.rng.random() < 0.6 else T.ID["door"]
            if bh >= 9 and self.rng.random() < 0.6:
                py = y0 + self.rng.randint(3, bh - 4)
                side = self.rng.choice([(x0 + 1, px), (px + 1, x0 + bw - 1)])
                m.t[side[0]:side[1], py] = wid
                gx = self.rng.randint(side[0], side[1] - 1)
                m.t[gx, py] = T.ID["doorway"]
        # perimeter positions, whichever side of the shape they face
        perim = []
        for x in range(bw):
            for y in range(bh):
                if not mask[x, y] or inner_mask[x, y]:
                    continue
                for dx, dy, s in ((0, -1, "N"), (0, 1, "S"), (-1, 0, "W"), (1, 0, "E")):
                    ax, ay = x + dx, y + dy
                    if not (0 <= ax < bw and 0 <= ay < bh) or not mask[ax, ay]:
                        perim.append((x0 + x, y0 + y, s))
                        break
        # windows
        if furn == "bunker":
            face = self.att or "N"
            emb = [p for p in perim if p[2] == face]
            self.rng.shuffle(emb)
            for x, y, _ in emb[: max(1, len(emb) // 2)]:
                m.t[x, y] = T.ID["embrasure"]
            # side embrasures
            for x, y, s in perim:
                if s not in (face, OPP[face]) and self.rng.random() < 0.25:
                    m.t[x, y] = T.ID["embrasure"]
            door_side = door_side or OPP[face]
        else:
            for x, y, s in perim:
                if self.rng.random() < win_p and (x + y) % 2 == 0:
                    m.t[x, y] = T.ID["window"]
        # doors
        sides = [door_side] if door_side else ["N", "S", "E", "W"]
        if door_side is None:
            self.rng.shuffle(sides)
        ndoors = 1 if furn in ("bunker", "hut") else self.rng.randint(1, 2)
        placed = 0
        for s in sides:
            cands = [(x, y) for x, y, ss in perim if ss == s]
            if not cands:
                continue
            x, y = self.rng.choice(cands[1:-1] or cands)
            ox, oy = {"N": (0, -1), "S": (0, 1), "E": (1, 0), "W": (-1, 0)}[s]
            if not (0 <= x + ox < self.w and 0 <= y + oy < self.h):
                continue
            if furn == "barn" and bw > 5:
                m.t[x, y] = T.ID["doorway"]
                if s in ("N", "S") and x + 1 < x0 + bw - 1:
                    m.t[x + 1, y] = T.ID["doorway"]
            elif furn == "bunker":
                m.t[x, y] = T.ID["doorway"]
            else:
                m.t[x, y] = T.ID["door"] if self.rng.random() < 0.75 else T.ID["door_open"]
            # keep the approach clear
            ax, ay = x + ox, y + oy
            if not T.WALK[m.t[ax, ay]] or T.TALL[m.t[ax, ay]]:
                m.t[ax, ay] = T.ID[self.key("ground")] if furn != "bunker" else T.ID[self.key("trench")]
            placed += 1
            if placed >= ndoors:
                break
        # furniture
        self._furnish(x0, y0, bw, bh, furn, inner_cells)
        # the stairs up, and a trapdoor to the cellar (against a wall, where they'd be)
        storeys = STOREYS.get(style, 1)
        if self.m.biome in ("city_ruins", "town", "factory", "village") and style in ("house", "townhouse"):
            storeys += self.rng.choice((0, 1, 1, 2, 2, 3))     # the tall streets: four floors and a stairwell
        storeys = max(1, min(7, storeys))
        inner = [(x, y) for x, y in inner_cells if T.FLOOR[m.t[x, y]] and self._against_wall(x, y)]
        self.rng.shuffle(inner)
        if storeys > 1 and inner:
            sx, sy = inner.pop()
            m.t[sx, sy] = T.ID["stairs"]
        if inner and self.rng.random() < CELLARS.get(style, 0):
            cx, cy = inner.pop()
            m.t[cx, cy] = T.ID["trapdoor"]
        # ruin
        if ruin > 0:
            self.ruin_rect(x0, y0, bw, bh, ruin)
        self.m.buildings.append((x0, y0, bw, bh, style))
        self.m.__dict__.setdefault("storeys", {})[(x0, y0, bw, bh)] = storeys
        from .floors import build as _build_floors
        _build_floors(self.m, (x0, y0, bw, bh), style, ruin, self.rng, storeys=storeys, furn=furn,
                      mask=mask, inner_mask=inner_mask)
        self.protected[x0 - 1:x0 + bw + 1, y0 - 1:y0 + bh + 1] = True
        return (x0, y0, bw, bh)

    def _furnish(self, x0, y0, bw, bh, furn, inner=None):
        m = self.m
        if inner is None:
            inner = [(x, y) for x in range(x0 + 1, x0 + bw - 1) for y in range(y0 + 1, y0 + bh - 1)
                     if T.FLOOR[m.t[x, y]] or T.ID["dirt"] == m.t[x, y]]
        if not inner:
            return
        r = self.rng
        if furn == "house":
            for _ in range(max(1, len(inner) // 14)):
                x, y = r.choice(inner)
                if self._against_wall(x, y):
                    m.t[x, y] = T.ID[r.choice(["table", "bed", "stove", "table", "crates"])]
        elif furn == "barn":
            for _ in range(max(1, len(inner) // 8)):
                x, y = r.choice(inner)
                m.t[x, y] = T.ID[r.choice(["hay", "hay", "crates"])]
        elif furn == "church":
            cx = x0 + bw // 2
            m.t[cx, y0 + 2] = T.ID["altar"]
            for y in range(y0 + 4, y0 + bh - 2, 2):
                for x in range(x0 + 2, x0 + bw - 2):
                    if abs(x - cx) > 0 and r.random() < 0.8:
                        m.t[x, y] = T.ID["pew"]
        elif furn == "factory":
            for y in range(y0 + 3, y0 + bh - 3, 4):
                for x in range(x0 + 3, x0 + bw - 3):
                    if r.random() < 0.55:
                        m.t[x, y] = T.ID["machinery"]
            for _ in range(len(inner) // 30):
                x, y = r.choice(inner)
                m.t[x, y] = T.ID["crates"]
        elif furn == "hut":
            if r.random() < 0.5:
                x, y = r.choice(inner)
                m.t[x, y] = T.ID["crates"]
        elif furn == "mill":
            m.t[x0 + bw // 2, y0 + bh // 2] = T.ID["machinery"]        # the millstones and the gearing
        elif furn == "station":
            for _ in range(max(2, len(inner) // 10)):
                x, y = r.choice(inner)
                if self._against_wall(x, y):
                    m.t[x, y] = T.ID[r.choice(["pew", "pew", "table", "crates"])]
        elif furn == "shrine":
            m.t[x0 + bw // 2, y0 + 1] = T.ID["altar"]

    def _against_wall(self, x, y):
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if not T.WALK[self.m.t[x + dx, y + dy]] and not T.DOOR[self.m.t[x + dx, y + dy]]:
                return True
        return False

    def ruin_rect(self, x0, y0, bw, bh, ruin):
        m = self.m
        r = self.rng
        for x in range(x0, x0 + bw):
            for y in range(y0, y0 + bh):
                k = self.get(x, y)
                d = T.DEFS[T.ID[k]]
                if d.key.startswith("wall") or d.window or d.door:
                    if r.random() < ruin:
                        m.t[x, y] = T.ID["rubble_heavy" if r.random() < 0.35 else "rubble"]
                    elif d.window and r.random() < 0.7:
                        m.t[x, y] = T.ID["window_broken"]
                elif d.floor or k == "dirt":
                    if r.random() < ruin * 0.35:
                        m.t[x, y] = T.ID[r.choice(["rubble", "rubble_light", "rubble_light", "rubble_heavy"])]
                    elif r.random() < ruin * 0.05:
                        m.t[x, y] = T.ID["crater"]

    # ---------------------------------------------------------------- settlements
    def village(self, cx, cy, n=8, styles=("farmhouse", "house", "barn", "shed"), ruin=0.0,
                church=True, spread=22):
        built = []
        # prefer spots near roads
        road_pts = [p for rd in self.roads for p in rd
                    if abs(p[0] - cx) < spread * 1.3 and abs(p[1] - cy) < spread]
        if church and self.rng.random() < 0.7:
            for _ in range(30):
                bw, bh = self.rng.randint(9, 13), self.rng.randint(14, 18)
                if self.rng.random() < 0.5:
                    bw, bh = bh, bw
                x, y = cx + self.rng.randint(-8, 8) - bw // 2, cy + self.rng.randint(-8, 8) - bh // 2
                if self.area_free(x - 1, y - 1, x + bw + 1, y + bh + 1):
                    b = self.building(x, y, bw, bh, "church", ruin=ruin)
                    if b:
                        built.append(b)
                        self.poi.append(("the church", x + bw // 2, y + bh // 2, 9))
                        # churchyard
                        for _ in range(12):
                            gx = x + self.rng.randint(-4, bw + 3)
                            gy = y + self.rng.randint(-4, bh + 3)
                            if 0 < gx < self.w - 1 and 0 < gy < self.h - 1 and not self.protected[gx, gy]:
                                self.m.t[gx, gy] = T.ID["grave"]
                        break
        tries = 0
        while len(built) < n and tries < n * 25:
            tries += 1
            style = self.rng.choice(styles)
            if style in ("barn",):
                bw, bh = self.rng.randint(6, 14), self.rng.randint(5, 10)
            elif style == "shed":
                bw, bh = self.rng.randint(3, 7), self.rng.randint(3, 5)
            elif style == "hut":
                bw, bh = self.rng.randint(4, 8), self.rng.randint(4, 7)
            elif style in ("farmhouse", "house", "izba", "desert_house"):
                if self.rng.random() < 0.3:                 # a long house, a cottage with a lean-to
                    bw, bh = self.rng.randint(9, 15), self.rng.randint(4, 7)
                else:
                    bw, bh = self.rng.randint(5, 12), self.rng.randint(5, 10)
            else:
                bw, bh = self.rng.randint(5, 12), self.rng.randint(5, 9)
            if self.rng.random() < 0.5:
                bw, bh = bh, bw
            if road_pts and self.rng.random() < 0.7:
                rx, ry = self.rng.choice(road_pts)
                off = self.rng.choice([(2, 2), (-bw - 2, 2), (2, -bh - 2), (-bw - 2, -bh - 2)])
                x, y = rx + off[0] + self.rng.randint(-2, 2), ry + off[1] + self.rng.randint(-2, 2)
            else:
                x = cx + self.rng.randint(-spread, spread) - bw // 2
                y = cy + self.rng.randint(-spread, spread) - bh // 2
            if not self.area_free(x - 1, y - 1, x + bw + 1, y + bh + 1):
                continue
            b = self.building(x, y, bw, bh, style, ruin=ruin)
            if b:
                built.append(b)
                if style in ("farmhouse", "house", "izba") and self.rng.random() < 0.4:
                    self._garden(x, y, bw, bh)
                if style in ("farmhouse", "house", "izba", "desert_house") and len(built) < n \
                        and self.rng.random() < 0.16:
                    # a terrace: the next house shares the gable wall
                    w2, h2 = max(4, bh + self.rng.randint(-2, 2)), max(4, bw + self.rng.randint(-2, 2))
                    if self.rng.random() < 0.5:
                        nx, ny, ww, hh = x + bw, y, w2, bh
                    else:
                        nx, ny, ww, hh = x, y + bh, bw, h2
                    if self.area_free(nx - 1, ny - 1, nx + ww + 1, ny + hh + 1):
                        b2 = self.building(nx, ny, ww, hh, self.rng.choice(("house", "izba", "farmhouse")),
                                           ruin=ruin)
                        if b2:
                            built.append(b2)
        if built:
            self.poi.append(("the village", cx, cy, 12))
        if self.rng.random() < 0.5:
            wx, wy = cx + self.rng.randint(-6, 6), cy + self.rng.randint(-6, 6)
            if 0 < wx < self.w - 1 and 0 < wy < self.h - 1 and not self.protected[wx, wy]:
                self.m.t[wx, wy] = T.ID["well"]
        return built

    def _garden(self, x, y, bw, bh):
        side = self.rng.choice(["N", "S", "E", "W"])
        gw, gh = bw, self.rng.randint(4, 7)
        if side in ("E", "W"):
            gw, gh = self.rng.randint(4, 7), bh
        gx = x if side in ("N", "S") else (x - gw if side == "W" else x + bw)
        gy = y if side in ("E", "W") else (y - gh if side == "N" else y + bh)
        hedge = self.rng.choice(["garden_hedge", "fence", "low_wall"])
        for xx in range(gx, gx + gw):
            for yy in range(gy, gy + gh):
                if not (0 < xx < self.w - 1 and 0 < yy < self.h - 1) or self.protected[xx, yy]:
                    continue
                border = xx in (gx, gx + gw - 1) or yy in (gy, gy + gh - 1)
                if border and self.rng.random() < 0.85:
                    k = hedge
                    if hedge == "fence":
                        k = "fence" if xx in (gx, gx + gw - 1) else "fence_h"
                    self.m.t[xx, yy] = T.ID[k]
                elif not border and self.rng.random() < 0.15:
                    self.m.t[xx, yy] = T.ID[self.key("tree")]

    def _urban(self):
        """The streets and blocks of the towns that reach this sheet.

        The streets are the world's (terrain.World.streets), so two pieces of one town meet street for
        street; a town's own shape is the ground its country covers, out to where the houses thin."""
        wd = self.world
        towns = [i for i, c in enumerate(self.cells) if c.country in terrain.URBAN]
        if not towns:
            return
        m = self.m
        urb = np.zeros((self.w, self.h), bool)
        for i in towns:
            c = self.cells[i]
            mask = self.cid == i
            if c.country == "town":
                r = c.rng("town")
                rad = min(wd.cw, wd.ch) * r.uniform(0.34, 0.46)
                d = np.hypot(self.gx - c.hub[0], (self.gy - c.hub[1]) * 1.15)
                mask = mask & (d < rad * (1 + 0.3 * self.noise(1 / 45.0, salt=83)))
            urb |= mask
        if self.private:
            self.protected |= urb             # (a village's sheet only needs to know where the town is)
            return
        road = T.ID["cobble"] if m.climate not in ("desert",) else T.ID["road"]
        saved = self.rng
        cx, cy = self.home.cx, self.home.cy
        px = wd.streets(0, cx) + [wd.cw]
        py = wd.streets(1, cy) + [wd.ch]
        square = {}
        for i in towns:
            c = self.cells[i]
            if (c.cx, c.cy) == (cx, cy):
                hx, hy = (c.hub[0] - c.x0, c.hub[1] - c.y0) if c.country == "town" else (wd.cw // 2, wd.ch // 2)
                square[(max(0, bisect.bisect_right(px, hx) - 1), max(0, bisect.bisect_right(py, hy) - 1))] = c
        for i in range(len(px) - 1):
            for j in range(len(py) - 1):
                bx0, bx1 = px[i] + 3, px[i + 1] - 2
                by0, by1 = py[j] + 3, py[j + 1] - 2
                mx, my = (bx0 + bx1) // 2, (by0 + by1) // 2
                if not (0 <= mx < self.w and 0 <= my < self.h) or not urb[mx, my] or \
                        (T.WATER[m.t[px[i]:px[i + 1], py[j]:py[j + 1]]] >= 1).any():
                    continue                  # (nobody built in the river: the blocks stop at its bank)
                c = self.cells[self.cid[mx, my]]
                r = c.rng("town")
                r.random()
                ruin = r.uniform(0.35, 0.6) if c.country == "city_ruins" else (c.ruin if c.ruin is not None else 0.12)
                # the street on its west and north, the pavement on its east and south
                m.t[px[i]:bx1 + 2, py[j]:by0] = road
                m.t[px[i]:bx0, py[j]:by1 + 2] = road
                m.t[bx1:bx1 + 2, py[j]:by1 + 2] = road
                m.t[px[i]:bx1 + 2, by1:by1 + 2] = road
                self.rng = random.Random(terrain.ihash(wd.seed, self.ox + bx0, self.oy + by0, 47))
                if (i, j) in square:
                    m.t[bx0:bx1, by0:by1] = road
                    cw, ch = min(11, bx1 - bx0 - 2), min(15, by1 - by0 - 2)
                    self.building(bx0 + 1, by0 + 1, cw, ch, "church", ruin=ruin * 0.8)
                    self.poi.append(("the church", bx0 + 1 + cw // 2, by0 + 1 + ch // 2, 9))
                    self.poi.append(("the town square", (bx0 + bx1) // 2, (by0 + by1) // 2, 10))
                else:
                    self._town_block(bx0, by0, bx1, by1, ruin, "townhouse")
                self.protected[px[i]:bx1 + 2, py[j]:by1 + 2] = True
        self.rng = saved
        # tram lines down a long street or two (the same street in the next piece of the city)
        ruins = [c for c in (self.cells[i] for i in towns) if c.country == "city_ruins"]
        if ruins:
            if terrain.ihash(wd.seed, cx, 53) % 2:
                x = px[terrain.ihash(wd.seed, cx, 54) % (len(px) - 1)] + 1
                col = m.t[x, :]
                col[np.isin(col, (T.ID["cobble"], T.ID["paved"]))] = T.ID["rail"]
            if terrain.ihash(wd.seed, cy, 55) % 2:
                y = py[terrain.ihash(wd.seed, cy, 56) % (len(py) - 1)] + 1
                row = m.t[:, y]
                row[np.isin(row, (T.ID["cobble"], T.ID["paved"]))] = T.ID["rail"]

    def _town_block(self, bx0, by0, bx1, by1, ruin, style):
        """Row houses sharing walls around a courtyard."""
        m = self.m
        r = self.rng
        bh_blk = by1 - by0
        if bh_blk < 4:
            return
        max_d = max(4, (bh_blk - 2) // 2) if bh_blk >= 10 else bh_blk
        depth = min(r.randint(5, 9), max_d)
        wid = T.ID[STYLE[style][0]]
        # courtyard fill
        m.t[bx0:bx1, by0:by1] = T.ID[self.key("ground2") if r.random() < 0.5 else "dirt"]
        # an alley or two through the block, and uneven frontages
        for _ in range(r.randint(0, 2)):
            ax = r.randint(bx0 + 4, max(bx0 + 4, bx1 - 5))
            m.t[ax:ax + 2, by0:by1] = T.ID["dirt"]
        # split frontage into houses along top and (when the block is deep enough) bottom
        if bh_blk >= 10:
            bd = min(depth + (1 if r.random() < 0.3 else 0), bh_blk - depth)
            rows = ((by0, depth), (by1 - bd, bd))
        else:
            bd = 0
            rows = ((by0, depth),)
        for (yy, hh) in rows:
            x = bx0
            while x < bx1 - 3:
                wdt = min(r.randint(5, 9), bx1 - x)
                if wdt < 4:
                    break
                if r.random() < 0.9:
                    self.protected[x - 1:x + wdt + 1, yy - 1:yy + hh + 1] = False
                    self.building(x, yy, wdt, hh, style, ruin=ruin, rooms=False,
                                  door_side="N" if yy == by0 else "S")
                x += wdt - 1
        # side buildings
        if by1 - by0 - 2 * depth > 4:
            for xx in (bx0, bx1 - depth):
                if r.random() < 0.6:
                    self.building(xx, by0 + depth - 1, depth, by1 - by0 - 2 * depth + 2, style,
                                  ruin=ruin, rooms=False)
        # courtyard clutter
        for _ in range(r.randint(0, 3)):
            cx, cy = r.randint(bx0 + 1, bx1 - 2), r.randint(by0 + depth, max(by0 + depth, by1 - depth - 1))
            cy = min(cy, by1 - 1)                  # (a shallow block has no yard deeper than itself)
            if T.WALK[m.t[cx, cy]] and not T.FLOOR[m.t[cx, cy]]:
                m.t[cx, cy] = T.ID[r.choice(["crates", "tree", "wreck", "rubble"])]
        del wid

    def factory_district(self, ruin=0.4):
        m = self.m
        r = self.rng
        # rail lines
        for _ in range(r.randint(1, 2)):
            if r.random() < 0.5:
                y = r.randint(10, self.h - 10)
                m.t[10:self.w - 10, y] = T.ID["rail"]
                self.protected[10:self.w - 10, y] = True
            else:
                x = r.randint(10, self.w - 10)
                m.t[x, 10:self.h - 10] = T.ID["rail"]
                self.protected[x, 10:self.h - 10] = True
        # big halls
        halls = 0
        for _ in range(60):
            bw, bh = r.randint(20, 40), r.randint(14, 26)
            x, y = r.randint(3, self.w - bw - 3), r.randint(3, self.h - bh - 3)
            if self.area_free(x - 2, y - 2, x + bw + 2, y + bh + 2):
                self.building(x, y, bw, bh, "factory", ruin=ruin)
                halls += 1
                if halls == 1:
                    self.poi.append(("the assembly hall", x + bw // 2, y + bh // 2, 12))
                elif halls == 2:
                    self.poi.append(("the foundry", x + bw // 2, y + bh // 2, 12))
                if halls >= 6:
                    break
        # yards: crates, wrecks, rubble, small offices
        for _ in range(12):
            bw, bh = r.randint(5, 9), r.randint(5, 8)
            x, y = r.randint(3, self.w - bw - 3), r.randint(3, self.h - bh - 3)
            if self.area_free(x - 1, y - 1, x + bw + 1, y + bh + 1):
                self.building(x, y, bw, bh, "house", ruin=ruin)
        self.scatter("crates", 0.01)
        self.scatter("rubble", 0.05)
        self.scatter("rubble_heavy", 0.01)
        self.scatter("wreck", 0.002)

    def orchard(self, x0, y0, bw, bh, key=None):
        k = T.ID[key or self.key("tree")]
        for x in range(x0, x0 + bw, 3):
            for y in range(y0, y0 + bh, 3):
                if 0 < x < self.w - 1 and 0 < y < self.h - 1 and not self.protected[x, y]:
                    self.m.t[x, y] = k
        self.poi.append(("the orchard", x0 + bw // 2, y0 + bh // 2, 8))

    # ---------------------------------------------------------------- defences
    def _own_depth(self):
        """Tiles behind the holder's line for every tile (and one further east and south): the line itself is
        nought, the enemy's ground below it.  None where nobody holds the ground against anyone."""
        side = self.spec.get("defender_side")
        fr = self.spec.get("front")
        w, h = self.w + 1, self.h + 1
        if fr is not None and side:
            xs, ys = np.meshgrid(np.arange(self.ox, self.ox + w, dtype=np.float64),
                                 np.arange(self.oy, self.oy + h, dtype=np.float64), indexing="ij")
            d = fr.depth(xs, ys)
            return d if side == "allies" else -d
        if not self.att:
            return None
        # a field made on its own: the line runs across it, two fifths of the way in from the attacker's edge
        xs, ys = np.meshgrid(np.arange(w, dtype=np.float64), np.arange(h, dtype=np.float64), indexing="ij")
        d = {"N": ys, "S": self.h - 1 - ys, "W": xs, "E": self.w - 1 - xs}[self.att]
        return d - 0.42 * (self.h if self.att in ("N", "S") else self.w)

    def _facing(self, d, x, y) -> str:
        """Which way the enemy lies from a spot (the edge of the map on his side)."""
        x, y = max(1, min(self.w - 1, x)), max(1, min(self.h - 1, y))
        gx, gy = d[x + 1, y] - d[x - 1, y], d[x, y + 1] - d[x, y - 1]
        if abs(gx) > abs(gy):
            return "W" if gx > 0 else "E"
        return "N" if gy > 0 else "S"

    def _contour(self, f) -> np.ndarray:
        """The tiles a level line of f (given one tile further east and south) passes through."""
        w, h = self.w, self.h
        up = f[:w, :h] > 0
        return (up != (f[1:, :h] > 0)) | (up != (f[:w, 1:] > 0))

    def defences(self, level: int, side_edge: str | None = None):
        """Trenches, wire, bunkers, MG nests and mines for whoever holds this ground.

        They follow the front (front.py), not the sheet: the main line runs some way behind it, wandering
        and zigzagging as dug lines do, with its wire and mines out toward the enemy - and it runs on
        into the next piece of ground, because the front does."""
        d = self._own_depth()
        if level <= 0 or d is None:
            return
        r = self.rng
        t = self.m.t
        wd = self.world
        w, h = self.w, self.h
        core = d[:w, :h]
        if not (core < 240).any() or not (core > 20).any():
            return                               # (the line is nowhere near: nobody dug here)
        gxe, gye = np.meshgrid(np.arange(self.ox, self.ox + w + 1, dtype=np.int64),
                               np.arange(self.oy, self.oy + h + 1, dtype=np.int64), indexing="ij")
        wander = 10 * terrain.field(wd.seed, 131, self.ox, self.oy, w + 1, h + 1, 1 / 160.0)
        zig = (terrain.hash01(gxe // 5, gye // 5, wd.seed + 133) - 0.5) * 7
        base = d - wander - zig
        lines = 1 + (level >= 2) + (level >= 3 and terrain.ihash(self.home.seed, 135) % 10 < 6)
        wire_off = 5 + terrain.ihash(wd.seed, 137) % 5
        tr = T.ID[self.key("trench")]
        roadish = np.isin(t, [T.ID[k] for k in ("road", "rubble", "rubble_light")])
        can_dig = (T.DIG[t] | roadish) & (T.WATER[t] == 0) & (~self.protected | (t == T.ID["road"]))
        rnd, rnd2 = self.rand(141), self.rand(142)
        for li in range(lines):
            L0 = 34 + 38 * li
            cut = self._contour(base - L0) & can_dig & (rnd > 0.015)
            t[cut] = tr
            # the line in lengths a section holds
            left = {(int(x), int(y)) for x, y in np.argwhere(cut)}
            while left:
                seg, todo = [], [left.pop()]
                while todo and len(seg) < 30:
                    x, y = todo.pop()
                    seg.append((x, y))
                    for dx in (-1, 0, 1):
                        for dy in (-1, 0, 1):
                            if (x + dx, y + dy) in left:
                                left.discard((x + dx, y + dy))
                                todo.append((x + dx, y + dy))
                left.update(todo)
                if len(seg) >= 4:
                    mid = seg[len(seg) // 2]
                    self.positions.append(dict(kind="trench", x=mid[0], y=mid[1], tiles=seg))
            # parapet sandbags on the side the enemy is
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                sx = slice(max(0, dx), w + min(0, dx))
                sy = slice(max(0, dy), h + min(0, dy))
                ox_ = slice(max(0, -dx), w + min(0, -dx))
                oy_ = slice(max(0, -dy), h + min(0, -dy))
                # (the tile at [sx, sy] is the trench tile at [ox_, oy_]'s neighbour in direction (dx, dy))
                bag = cut[ox_, oy_] & (core[sx, sy] < core[ox_, oy_] - 0.3) & T.WALK[t[sx, sy]] & (t[sx, sy] != tr) & \
                    (rnd2[sx, sy] < 0.14 * level)
                t[sx, sy][bag] = T.ID["sandbags"]
            if li == 0:
                # the wire belt in front, and the mines in front of the wire
                free = T.WALK[t] & ~self.protected & (t != tr)
                wire = self._contour(base - (L0 - wire_off)) & free & (rnd < 0.8)
                t[wire] = T.ID["wire"]
                if level >= 2:
                    t[self._contour(base - (L0 - wire_off - 1)) & free & (rnd < 0.5)] = T.ID["wire"]
                if level >= 2 or "minefields" in self.spec.get("special", ()):
                    f = (base - (L0 - wire_off - 2))[:w, :h]
                    field = (f < 0) & (f > -4 * level) & free & (t != T.ID["wire"]) & (rnd2 < 0.05 * level)
                    for x, y in np.argwhere(field):
                        self.add_mine(int(x), int(y), "smine" if rnd[x, y] < 0.3 else "ap")
                    t[self._contour(base - (L0 - wire_off - 1)) & free & (rnd2 > 0.996)] = T.ID["sign"]
        main = (base[:w, :h] - 34)
        inside = np.zeros((w, h), bool)
        inside[4:-4, 4:-4] = True
        free = inside & ~self.protected

        def spots(lo, hi):
            pts = [(int(x), int(y)) for x, y in np.argwhere(free & (main > lo) & (main < hi))]
            r.shuffle(pts)
            return pts[:40]
        # bunkers
        nb = {1: 0, 2: r.randint(1, 2), 3: r.randint(2, 4)}.get(level, 0)
        for x, y in spots(-6, 30)[:nb * 4]:
            if nb and self._bunker(x, y, self._facing(d, x, y)):
                nb -= 1
        # MG nests
        for x, y in spots(-8, 40)[:level + r.randint(0, 2)]:
            self._mg_nest(x, y, self._facing(d, x, y))
        # foxholes
        for x, y in spots(-6, 90)[:8 * level + r.randint(0, 8)]:
            if T.DIG[t[x, y]]:
                t[x, y] = T.ID["foxhole"]
                self.positions.append(dict(kind="foxhole", x=x, y=y))
        # AT obstacles where a road comes up to the line
        if level >= 2:
            for rd in self.roads:
                for x, y in rd:
                    if -14 < main[x, y] < -9 and r.random() < 0.4:
                        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                            xx, yy = x + dx * 2, y + dy * 2
                            if 0 < xx < w - 1 and 0 < yy < h - 1 and T.WALK[t[xx, yy]]:
                                t[xx, yy] = T.ID["teeth" if r.random() < 0.5 else "hedgehog"]
        # AT ditch (deep defence belts)
        if level >= 3 and self.home.country in ("steppe", "farmland") and terrain.ihash(self.home.seed, 139) % 10 < 6:
            gap = terrain.hash01(self.gx // 12, self.gy // 12, wd.seed + 143) < 0.08
            t[self._contour(base - 6) & ~self.protected & ~gap & T.WALK[t]] = T.ID["atditch"]

    def add_mine(self, x, y, kind):
        side = self.spec.get("defender_side") or ""
        mn = Mine(kind, side)
        if side:
            mn.known.add(side)
        self.m.mines[(x, y)] = mn

    def _bunker(self, x, y, face):
        r = self.rng
        style = "log_bunker" if self.m.biome in ("jungle", "forest") or self.m.climate in ("tropical",) \
            and r.random() < 0.6 else "bunker"
        bw, bh = r.randint(5, 7), r.randint(5, 6)
        if face in ("E", "W"):
            bw, bh = bh, bw
        x -= bw // 2
        y -= bh // 2
        if not self.area_free(x - 1, y - 1, x + bw + 1, y + bh + 1):
            return None                          # (not on a house, a road or the river)
        was, self.att = self.att, face           # (its embrasures look where the enemy is)
        b = self.building(x, y, bw, bh, style)
        self.att = was
        if b:
            label = f"bunker {r.choice(['WN', 'Stp', 'B', 'DOT'])}-{r.randint(1, 99)}"
            self.positions.append(dict(kind="bunker", x=x + bw // 2, y=y + bh // 2, rect=b, name=label))
            self.poi.append((label, x + bw // 2, y + bh // 2, 6))
        return b

    def _mg_nest(self, x, y, face):
        if not (3 < x < self.w - 3 and 3 < y < self.h - 3) or self.protected[x, y]:
            return
        fx, fy = {"N": (0, -1), "S": (0, 1), "W": (-1, 0), "E": (1, 0)}[face]
        self.m.t[x, y] = T.ID["foxhole"] if T.DIG[self.m.t[x, y]] else self.m.t[x, y]
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if dx == dy == 0:
                    continue
                # leave the rear open
                if (dx, dy) == (-fx, -fy) or (fx == 0 and dy == -fy) or (fy == 0 and dx == -fx):
                    continue
                xx, yy = x + dx, y + dy
                if T.WALK[self.m.t[xx, yy]]:
                    self.m.t[xx, yy] = T.ID["sandbags"]
        self.positions.append(dict(kind="mg_nest", x=x, y=y))

    # ---------------------------------------------------------------- damage
    def battle_damage(self, intensity: float):
        r = self.rng
        n = int(intensity * r.randint(15, 40))
        for _ in range(n):
            x, y = r.randint(2, self.w - 3), r.randint(2, self.h - 3)
            rad = r.choice((0, 0, 1, 1, 2))
            for dx in range(-rad, rad + 1):
                for dy in range(-rad, rad + 1):
                    if dx * dx + dy * dy > rad * rad + 1:
                        continue
                    xx, yy = x + dx, y + dy
                    d = self.m.tile(xx, yy)
                    if d.dig and not self.protected[xx, yy] and d.key not in ("trench", "foxhole"):
                        self.m.t[xx, yy] = T.ID["crater_big" if rad >= 2 and dx == dy == 0 else "crater"]
                    elif d.key.startswith("tree") or d.key in ("pine", "olive", "palm"):
                        self.m.t[xx, yy] = T.ID["dead_tree" if r.random() < 0.6 else "stump"]
                    elif d.key.startswith("wall") and r.random() < 0.5:
                        self.m.t[xx, yy] = T.ID["rubble"]
            self.m.scorch[max(0, x - rad - 1):x + rad + 2, max(0, y - rad - 1):y + rad + 2] = 1
        # wrecks
        for _ in range(int(intensity * r.randint(0, 4))):
            x, y = r.randint(5, self.w - 6), r.randint(5, self.h - 6)
            if T.WALK[self.m.t[x, y]] and not T.FLOOR[self.m.t[x, y]] and not T.WATER[self.m.t[x, y]]:
                self.m.t[x, y] = T.ID["wreck"]

    # ---------------------------------------------------------------- beach
    def beach(self, sea_edge: str):
        """Sea along one edge, then surf, wet sand, dry sand, shingle, bluffs."""
        r = self.rng
        n = self.noise(0.04, octaves=2, salt=31)
        depth_len = self.h if sea_edge in ("N", "S") else self.w
        lat_len = self.w if sea_edge in ("N", "S") else self.h
        # (the beach is one beach: every piece of this coast has the same bands of sea and sand)
        wr = random.Random(terrain.ihash(self.world.seed, 71))
        sea_d = wr.randint(18, 26)
        bands = [("deep", sea_d), ("surf", 3), ("shallow", wr.randint(8, 12)),
                 ("wet_sand", wr.randint(12, 18)), ("sand", wr.randint(10, 16))]
        if self.m.climate != "volcanic":
            bands.append(("shingle", wr.randint(2, 4)))
        else:
            bands = [(b if b != "sand" else "ash", d) for b, d in bands]
            bands = [(b if b != "wet_sand" else "ash", d) for b, d in bands]
        total = sum(d for _, d in bands)
        self.beach_depth = total
        self.strand = np.zeros((self.w, self.h), bool)       # the sea and the sand: no road, rail or village here
        for lat in range(lat_len):
            off = int(n[min(lat, self.w - 1) if sea_edge in ("N", "S") else 0,
                        0 if sea_edge in ("N", "S") else min(lat, self.h - 1)] * 4)
            d = 0
            for key, bd in bands:
                for k in range(bd + (off if key == "deep" else 0)):
                    if d >= depth_len:
                        break
                    x, y = self._beach_xy(sea_edge, d, lat)
                    self.m.t[x, y] = T.ID[key]
                    self.protected[x, y] = True
                    self.strand[x, y] = True
                    d += 1
        # bluffs: scrub, tall grass, rock outcrops with draws (gaps)
        bluff0 = total
        bluff_d = wr.randint(8, 14)
        draws = [r.randint(10, lat_len - 10) for _ in range(r.randint(2, 4))]
        for lat in range(lat_len):
            in_draw = any(abs(lat - dr) < 4 for dr in draws)
            for k in range(bluff_d):
                x, y = self._beach_xy(sea_edge, bluff0 + k, lat)
                if not (0 <= x < self.w and 0 <= y < self.h):
                    continue
                if in_draw:
                    self.m.t[x, y] = T.ID["road" if abs(lat - min(draws, key=lambda d: abs(d - lat))) < 1 else self.key("tall")]
                else:
                    rr = r.random()
                    self.m.t[x, y] = T.ID["cliff" if rr < 0.12 and 2 < k < bluff_d - 2 else
                                          self.key("tall") if rr < 0.6 else self.key("bush")
                                          if self.m.climate != "volcanic" else "rock_ground"]
                self.protected[x, y] = True
        # beach obstacles
        for lat in range(3, lat_len - 3, 3):
            for band_start, band_len, prob in ((sea_d + 3, 10, 0.35), (sea_d + 13, 12, 0.25)):
                if r.random() < prob:
                    d = band_start + r.randint(0, band_len)
                    x, y = self._beach_xy(sea_edge, d, lat + r.randint(-1, 1))
                    if 0 <= x < self.w and 0 <= y < self.h:
                        self.m.t[x, y] = T.ID["hedgehog"]
                        if r.random() < 0.3:
                            ax, ay = self._beach_xy(sea_edge, d + 1, lat)
                            if 0 <= ax < self.w and 0 <= ay < self.h:
                                self.add_mine(ax, ay, "at")
        # mines on the dry sand and wire at the shingle
        for lat in range(lat_len):
            if r.random() < 0.12:
                x, y = self._beach_xy(sea_edge, total - r.randint(1, 12), lat)
                if 0 <= x < self.w and 0 <= y < self.h:
                    self.add_mine(x, y, "ap")
            if r.random() < 0.7:
                x, y = self._beach_xy(sea_edge, total + 1, lat)
                if 0 <= x < self.w and 0 <= y < self.h and T.WALK[self.m.t[x, y]]:
                    self.m.t[x, y] = T.ID["wire"]
        # strongpoints on the bluffs
        for i, dr in enumerate(draws):
            dd = bluff0 + bluff_d + r.randint(0, 6)
            x, y = self._beach_xy(sea_edge, dd, dr + r.choice((-8, 8)))
            bw, bh = r.randint(6, 8), r.randint(5, 6)
            if sea_edge in ("E", "W"):
                bw, bh = bh, bw
            x = max(2, min(self.w - bw - 3, x - bw // 2))
            y = max(2, min(self.h - bh - 3, y - bh // 2))
            self.protected[x - 1:x + bw + 1, y - 1:y + bh + 1] = False
            b = self.building(x, y, bw, bh, "bunker")
            if b:
                label = f"WN {r.randint(60, 74)}"
                self.positions.append(dict(kind="bunker", x=x + bw // 2, y=y + bh // 2, rect=b, name=label))
                self.poi.append((f"strongpoint {label}", x + bw // 2, y + bh // 2, 7))
        # trench along the bluff top
        self.beach_inland = bluff0 + bluff_d
        self.poi.append(("the draw", *self._beach_xy(sea_edge, bluff0 + bluff_d // 2, draws[0]), 7))
        return total

    def _beach_xy(self, edge, d, lat):
        if edge == "N":
            return lat, d
        if edge == "S":
            return lat, self.h - 1 - d
        if edge == "W":
            return d, lat
        return self.w - 1 - d, lat

    # ---------------------------------------------------------------- terrain features
    # ---------------------------------------------------------------- the countries
    # Each lays its own ground, fields and woods on the part of the sheet that is its country (`w`), from
    # the world's noise and its cell's own dice: so it comes out the same from whichever sheet it is seen.
    def land_sea(self, w, c):
        self.m.t[w] = T.ID["deep"]
        self.m.t[w & (self.shore == 2)] = T.ID["shallow"]
        self.protected |= w

    def _shore(self):
        """Where the land meets a sea that is not a landing beach: a strand, and the shallows off it."""
        t = self.m.t
        strand = (self.shore == 1) & ~self.protected & T.WALK[t] & ~T.FLOOR[t]
        t[strand] = T.ID["ash" if self.m.climate == "volcanic" else "sand"]
        t[strand & (self.rand(88) < 0.25)] = T.ID["ash" if self.m.climate == "volcanic" else "wet_sand"]

    def land_farmland(self, w, c):
        L = c.land
        self.base_ground(w)
        self.fields(w, style=L["style"], min_size=L["small"], max_size=L["big"])
        self.forests(w, amount=L["woods"])
        self.scatter("hay", 0.002, w & self.mask_where(["wheat", "plowed"]))
        if L["ridged"]:
            self.scatter("plowed_ridges", 0.05, w & self.mask_where(["plowed"]))
        self.scatter(self.key("tree"), 0.004, w)

    def land_bocage(self, w, c):
        L = c.land
        self.base_ground(w, tall_amt=0.1)
        self.fields(w, style="bocage", min_size=L["small"], max_size=L["big"])
        self.forests(w, amount=L["woods"])
        self.scatter("haystack", 0.0012, w)
        self.scatter("gate", 0.001, w)

    def land_forest(self, w, c):
        L = c.land
        self.base_ground(w, tall_amt=0.05)
        self.forests(w, amount=L["woods"], density=L["density"], scale=0.02,
                     bush=L["bush"],
                     tree=self.key("tree2") if self.m.climate != "summer" else "pine",
                     tree2=self.key("tree"))
        if self.m.climate == "summer" and L["lakes"]:
            self.lakes(w, 0.05)
        self.scatter("log", 0.004, w)
        self.scatter("boulder", 0.002, w)
        # tree bursts - shattered trees
        self.scatter("dead_tree", 0.004, w & self.mask_where([self.key("tree"), self.key("tree2"), "pine"]))

    def land_village(self, w, c):
        self.land_farmland_light(w, c)

    def land_farmland_light(self, w, c):
        self.base_ground(w)
        self.fields(w, style=c.land.get("style", "open"))
        self.forests(w, amount=0.08)

    def land_town(self, w, c):
        # the outskirts: market gardens and small fields up to the last houses
        self.base_ground(w)
        self.fields(w, style=c.land.get("style", "fenced"), min_size=10, max_size=22)
        self.forests(w, amount=0.05)

    def land_city_ruins(self, w, c):
        self.base_ground(w, tall_amt=0.02, mud_amt=0.2)
        t = self.m.t
        t[w & ~self.protected & (t == T.ID[self.key("ground")])] = T.ID["rubble_light"]
        streets = w & self.mask_where(["cobble", "rubble_light", "dirt", "mud"])
        crater = (self.rand(1201) < 0.02) & streets
        t[crater] = T.ID["crater"]
        self.scatter("rubble_heavy", 0.01, w)
        self.scatter("wreck", 0.002, w)
        self.scatter("dead_tree", 0.003, w)

    def land_factory(self, w, c):
        self.base_ground(w, tall_amt=0.02, mud_amt=0.3)
        t = self.m.t
        t[w & ~self.protected & (t == T.ID[self.key("ground")])] = T.ID["rubble_light"]

    def land_steppe(self, w, c):
        self.base_ground(w, tall_amt=0.3)
        if self.m.climate == "summer":
            self.fields(w, style="open", min_size=30, max_size=70)
            crops = w & self.mask_where(["wheat", "corn"])
            self.scatter("sunflower", 0.8, crops & (self.noise(0.05, salt=77) > 0.3))
        # balkas: winding gullies of scrub and trees, down the ravines the lie of the land cuts (relief.py)
        balka = (np.abs(self.noise(0.018, octaves=3, salt=903)) < 0.016) & self._where(w)
        rr = self.rand(91)
        t = self.m.t
        t[balka & (rr < 0.45)] = T.ID[self.key("bush")]
        t[balka & (rr >= 0.45) & (rr < 0.55)] = T.ID[self.key("tree")]
        t[balka & (rr >= 0.55)] = T.ID[self.key("tall")]
        self.forests(w, amount=0.04)
        self.scatter("hay", 0.001, w)

    def land_desert(self, w, c):
        L = c.land
        self.base_ground(w, tall_amt=0.12, mud_amt=0.15)
        if L.get("scarp"):                   # the escarpment
            self.ridges(w, amount=0.03, key="cliff", scale=0.02)
        self.scatter("boulder", 0.004, w)
        self.scatter("scrub", 0.03, w)
        if L.get("salt"):
            self.scatter("salt_pan", 0.006, w & self.mask_where(["sand"]))

    def land_hills(self, w, c):
        L = c.land
        self.base_ground(w, tall_amt=0.25, mud_amt=0.25)
        self.ridges(w, amount=0.035, key="cliff", scale=0.025)
        self.scatter("boulder", 0.006, w)
        self.forests(w, amount=0.12, density=0.35)
        if self.m.climate in ("mediterranean", "desert"):
            # terraced and walled plots on the slopes that face the right way
            self.fields(w & (self.noise(0.012, salt=95) > 0.1), style=L.get("style", "walls"),
                        min_size=10, max_size=20)
        if L.get("ridged"):
            self.scatter("plowed_ridges", 0.02, w & self.mask_where([self.key("ground")]))
        if L.get("sheep"):
            self.scatter("sheepfold", 0.004, w & self.mask_where([self.key("ground"), "grass", "grass_dry"]))

    def land_mountain(self, w, c):
        t = self.m.t
        ok = self._where(w)
        t[ok] = T.ID["rock_ground"]
        n = self.noise(0.05, salt=5)
        t[ok & (n > 0.45)] = T.ID[self.key("tall")]
        t[ok & (n < -0.5)] = T.ID[self.key("ground")]
        self.ridges(w, amount=0.07, key="cliff", scale=0.028)
        self.ridges(w, amount=0.03, key="cliff", scale=0.05, salt=45)
        self.scatter("boulder", 0.02, w)
        self.scatter("scrub", 0.03, w)
        self.forests(w, amount=0.08, density=0.3, tree="olive" if self.m.climate == "mediterranean" else None)

    def land_abbey(self, w, c):
        self.land_mountain(w, c)

    def land_marsh(self, w, c):
        self.base_ground(w)
        n = self.noise(0.04, salt=60)
        ok = self._where(w)
        t = self.m.t
        t[ok & (n > 0.1)] = T.ID["marsh"]
        t[ok & (n > 0.45)] = T.ID[self.key("water")]
        t[ok & (n > 0.7)] = T.ID[self.key("deep")]
        self.wet.append((np.where(w, np.clip((n - 0.25) / 0.2, 0.0, 1.0), 0.0), None))
        self.forests(w, amount=0.08)

    def land_jungle(self, w, c):
        self.base_ground(w, tall_amt=0.35)
        n = self.noise(0.035, salt=70)
        ok = self._where(w)
        mask = ok & (n > -0.35)
        rnd = self.rand(71)
        t = self.m.t
        t[mask & (rnd < 0.62)] = T.ID["jungle"]
        t[mask & (rnd >= 0.62) & (rnd < 0.72)] = T.ID["tree"]
        t[mask & (rnd >= 0.72) & (rnd < 0.8)] = T.ID["palm"]
        t[ok & (n > 0.55) & (rnd < 0.3 + c.land.get("bamboo", 0.1))] = T.ID["bamboo"]
        self.ridges(w, amount=0.025, key="cliff", scale=0.03)

    def land_volcanic(self, w, c):
        t = self.m.t
        ok = self._where(w)
        t[ok] = T.ID["ash"]
        n = self.noise(0.05, salt=80)
        t[ok & (n > 0.4)] = T.ID["rock_ground"]
        t[ok & (n < -0.55)] = T.ID["scrub"]
        self.ridges(w, amount=0.04, key="cliff", scale=0.03)
        self.scatter("boulder", 0.015, w)
        self.scatter("dead_tree", 0.004, w)
        self.scatter("spider_hole", 0.004, w & self.mask_where(["ash", "rock_ground"]))

    def ground(self):
        """Everything that is the world's and not this sheet's: water, roads, streets, and each country's land."""
        self._streams()
        self._rivers()
        self._roads()
        self._rails()
        self._urban()
        for i, c in enumerate(self.cells):
            w = self.cid == i
            if w.any():
                getattr(self, f"land_{c.country}", self.land_farmland)(w, c)
        self._shore()
        self._sunken()

    # ---------------------------------------------------------------- what stands on this sheet alone
    def _patches(self):
        """The small things of the country this sheet lies in: an orchard, a clearing, a cistern.  They are
        put down whole, inside the sheet, so none of them needs the sheet next door."""
        r = self.rng
        b = self.home.country
        cl = self.m.climate
        t = self.m.t
        k = self.k

        def spot(mx=20, my=20):
            return r.randint(min(mx, self.w // 3), self.w - min(mx, self.w // 3) - 1), \
                r.randint(min(my, self.h // 3), self.h - min(my, self.h // 3) - 1)

        def inside(x, y):
            return 0 < x < self.w - 1 and 0 < y < self.h - 1 and not self.protected[x, y]
        hx, hy = self.home.hub[0] - self.ox, self.home.hub[1] - self.oy
        if b not in ("sea", "town", "city_ruins", "factory", "abbey") and 5 <= hx < self.w - 5 and 5 <= hy < self.h - 5 \
                and len(self.roads) >= 2:
            self.poi.append(("the crossroads", hx, hy, 7))
        orchards = 0
        if b in ("farmland", "farmland_light"):
            orchards = r.randint(0, 3)
        elif b == "bocage":
            orchards = r.randint(1, 4)
        if k >= 1.3 and b in ("farmland", "bocage", "village", "hills") and cl not in ("winter", "desert"):
            orchards += int((k - 1) * 1.5 + r.random())
        for _ in range(orchards):
            ox, oy = spot(25, 20)
            if self.area_free(ox, oy, ox + 14, oy + 10):
                self.orchard(ox, oy, 14, 10)
        if k >= 1.3 and b in ("steppe", "farmland", "hills", "marsh"):
            for _ in range(int(k - 1 + r.random())):
                x, y = spot()
                self.poi.append((r.choice(("the copse", "the gully", "the rise", "the crossroads")), x, y, 8))
        if b == "forest":
            for _ in range(r.randint(2, 7)):
                cx, cy = spot(15, 15)
                rad = r.randint(5, 12)
                for x in range(cx - rad, cx + rad):
                    for y in range(cy - rad, cy + rad):
                        if (x - cx) ** 2 + (y - cy) ** 2 < rad * rad and inside(x, y):
                            t[x, y] = T.ID[self.key("ground") if r.random() < 0.8 else self.key("tall")]
                self.poi.append(("the clearing", cx, cy, 8))
            if r.random() < 0.35:                    # a burnt patch, and the men who cut it
                bx, by = spot(40, 30)
                for _ in range(r.randint(30, 70)):
                    x, y = bx + r.randint(-12, 12), by + r.randint(-9, 9)
                    if inside(x, y):
                        t[x, y] = T.ID["burnt" if r.random() < 0.6 else "dead_tree"]
                for _ in range(3):
                    x, y = bx + r.randint(-8, 8), by + r.randint(-6, 6)
                    if inside(x, y):
                        t[x, y] = T.ID["cordwood"]
                self.poi.append(("the burnt clearing", bx, by, 8))
        elif b == "steppe":
            balka = np.argwhere((np.abs(self.noise(0.018, octaves=3, salt=903)) < 0.016)[8:-8, 8:-8])
            if len(balka):
                x, y = balka[r.randrange(len(balka))]
                self.poi.append(("the balka", int(x) + 8, int(y) + 8, 8))
        elif b == "desert":
            if r.random() < 0.4:                     # a cistern and its trough
                cx, cy = spot()
                if inside(cx, cy) and inside(cx + 1, cy):
                    t[cx, cy] = T.ID["well"]
                    t[cx + 1, cy] = T.ID["water_trough"]
                    self.poi.append(("the cistern", cx, cy, 6))
            if r.random() < 0.3:
                ox, oy = spot()
                for _ in range(20):
                    x, y = ox + r.randint(-6, 6), oy + r.randint(-5, 5)
                    if inside(x, y):
                        t[x, y] = T.ID["palm"]
            self.poi.append(("the ridge", self.w // 2 + r.randint(-30, 30) * self.w // 270,
                             self.h // 2 + r.randint(-20, 20) * self.h // 180, 10))
        elif b == "hills":
            for _ in range(r.randint(0, 2)):
                sx, sy = spot(30, 25)
                for _ in range(r.randint(6, 12)):
                    x, y = sx + r.randint(-5, 5), sy + r.randint(-4, 4)
                    if inside(x, y):
                        t[x, y] = T.ID["sheepfold" if r.random() < 0.5 else "tall_grass"]
            self.poi.append((f"Hill {r.randint(80, 600)}", self.w // 2 + r.randint(-40, 40) * self.w // 270,
                             self.h // 2 + r.randint(-25, 25) * self.h // 180, 10))
        elif b in ("mountain", "abbey"):
            x, y = spot(40, 30)
            self.poi.append((f"Point {r.randint(400, 700)}", x, y, 8))
            if b == "abbey":
                cx, cy = self.w // 2, self.h // 2
                self.protected[cx - 30:cx + 30, cy - 20:cy + 20] = False
                t[cx - 28:cx + 28, cy - 18:cy + 18] = T.ID["rock_ground"]
                self.building(cx - 24, cy - 14, 48, 28, "abbey", ruin=0.55)
                self.building(cx - 8, cy - 10, 16, 20, "church", ruin=0.6)
                self.poi.append(("the abbey", cx, cy, 14))
                self.scatter("crater_big", 0.01, self.mask_where(["rock_ground", "rubble_light", "rubble"]))
        elif b == "marsh":
            self.poi.append(("the causeway", *self.roads[0][len(self.roads[0]) // 2], 8)
                            if self.roads else ("the marsh", self.w // 2, self.h // 2, 10))
        elif b == "jungle":
            if r.random() < 0.5:                     # old paddies gone to seed
                px, py = spot(40, 30)
                for x in range(px, px + r.randint(10, 22)):
                    for y in range(py, py + r.randint(6, 12)):
                        if inside(x, y) and r.random() < 0.8:
                            t[x, y] = T.ID["paddy" if r.random() < 0.5 else "paddy_stubble"]
            self.poi.append(("the ridge", *spot(40, 30), 9))
        elif b == "volcanic":
            if r.random() < 0.5:
                y = r.randint(30, max(31, self.h - 30))
                t[10:self.w - 10, y:y + 6] = T.ID["runway"]
                self.protected[10:self.w - 10, y:y + 6] = True
                self.poi.append(("the airfield", self.w // 2, y + 3, 12))
        elif b == "factory":
            self.factory_district(ruin=r.uniform(0.25, 0.55))
            self.scatter("crater", 0.02, self.mask_where(["rubble_light", "dirt", "mud", "rail"]))
        elif b == "city_ruins":
            # barricades, and the wire and wreckage dragged across the streets between them
            for _ in range(r.randint(4, 10)):
                x, y = r.randint(5, self.w - 12), r.randint(5, self.h - 12)
                horiz = r.random() < 0.5
                for j in range(r.randint(3, 6)):
                    xx, yy = (x + j, y) if horiz else (x, y + j)
                    if T.WALK[t[xx, yy]] and not T.FLOOR[t[xx, yy]]:
                        t[xx, yy] = T.ID[r.choice(["sandbags", "rubble_heavy", "hedgehog", "crates"])]
            for _ in range(r.randint(3, 7)):
                x, y = r.randint(5, self.w - 15), r.randint(5, self.h - 15)
                horiz = r.random() < 0.5
                for j in range(r.randint(4, 9)):
                    xx, yy = (x + j, y) if horiz else (x, y + j)
                    if T.WALK[t[xx, yy]] and not T.FLOOR[t[xx, yy]] and r.random() < 0.7:
                        t[xx, yy] = T.ID["wire"]
            # cellars under the courtyards, and the grates the people hid in
            for bld in self.m.buildings[:]:
                x0, y0, bw, bh = bld[:4]
                if bw >= 6 and bh >= 6 and r.random() < 0.35 and \
                        -1 in (self.m.__dict__.get("storey_plan") or {}).get(tuple(bld[:4]), {}):
                    t[x0 + bw // 2, y0 + bh // 2] = T.ID["trapdoor"]

    # ---------------------------------------------------------------- villages: made once, laid where they fall
    def _features(self):
        for f in self.world.features_near(self.ox, self.oy, self.w, self.h):
            self.stamp(feature(self.world, f))

    def stamp(self, s):
        """Lay a village's own sheet on this one: the part of it that falls here."""
        dx, dy = s["x0"] - self.ox, s["y0"] - self.oy
        sw, sh = s["t"].shape
        x0, y0, x1, y1 = max(0, dx), max(0, dy), min(self.w, dx + sw), min(self.h, dy + sh)
        if x0 >= x1 or y0 >= y1:
            return
        dst = (slice(x0, x1), slice(y0, y1))
        src = (slice(x0 - dx, x1 - dx), slice(y0 - dy, y1 - dy))
        ch = s["changed"][src]
        drowned = set()
        strand = self.__dict__.get("strand")
        if strand is not None and strand[dst].any():
            # (the village was laid out on its own sheet, which has no sea: a house that would stand in the
            # water or on the sand of this one is not built, and no lane or garden of it is laid there)
            ch = ch & ~strand[dst]
            for b in s["buildings"]:
                a0, b0 = max(x0, b[0] + dx), max(y0, b[1] + dy)
                a1, b1 = min(x1, b[0] + dx + b[2]), min(y1, b[1] + dy + b[3])
                if a0 < a1 and b0 < b1 and strand[a0:a1, b0:b1].any():
                    drowned.add(b[:4])
                    ch[a0 - x0:a1 - x0, b0 - y0:b1 - y0] = False
        self.m.t[dst][ch] = s["t"][src][ch]
        self.protected[dst] |= s["prot"][src]
        for (bx, by, bw, bh, style) in s["buildings"]:
            lx, ly = bx + dx, by + dy
            if (bx, by, bw, bh) in drowned:
                continue
            if lx >= 1 and ly >= 1 and lx + bw < self.w - 1 and ly + bh < self.h - 1:
                self.m.buildings.append((lx, ly, bw, bh, style))
                n = s["storeys"].get((bx, by, bw, bh))
                if n is not None:
                    self.m.__dict__.setdefault("storeys", {})[(lx, ly, bw, bh)] = n
                plan = s["plans"].get((bx, by, bw, bh))
                if plan is not None:
                    self.m.__dict__.setdefault("storey_plan", {})[(lx, ly, bw, bh)] = {
                        z: arr.copy() for z, arr in plan.items()}
        for name, x, y, rad in s["poi"]:
            if 5 <= x + dx < self.w - 5 and 5 <= y + dy < self.h - 5:
                self.poi.append((name, x + dx, y + dy, rad))

    # ---------------------------------------------------------------- installations
    INSTALLATION_NAMES = {
        "depot": "supply depot", "artillery": "artillery battery", "aa": "flak position",
        "hq": "command post", "aid": "aid station", "motor_pool": "motor pool",
        "airfield": "airfield", "fortress": "fortress", "naval_base": "naval base",
    }

    def installation(self, kind: str, side: str, depth: float | None = None, lat: float | None = None):
        """Place a base/installation belonging to `side`.  Returns its record."""
        from .homefront import FACILITIES, build
        if kind in FACILITIES:
            return build(self, kind, side)
        r = self.rng
        defender = self.spec.get("defender_side")
        if depth is None:
            if not self.att:
                depth = r.uniform(0.3, 0.7)
            elif side == defender:
                depth = r.uniform(0.8, 0.9)
            else:
                depth = r.uniform(0.1, 0.2)
        lat = lat if lat is not None else r.uniform(0.2, 0.8)
        cx, cy = self.point_at_depth(depth, lat)
        size = {"depot": (34, 22), "artillery": (40, 18), "aa": (26, 18), "hq": (26, 20),
                "aid": (24, 16), "motor_pool": (34, 22), "airfield": (150, 30),
                "fortress": (70, 34), "naval_base": (44, 34)}[kind]
        sw, sh = size
        if self.att in ("E", "W") and kind not in ("airfield", "naval_base"):
            sw, sh = sh, sw
        x0 = max(3, min(self.w - sw - 3, cx - sw // 2))
        y0 = max(3, min(self.h - sh - 3, cy - sh // 2))
        if kind == "naval_base":
            sea = self.spec.get("sea_edge")
            if sea is None:
                kind = "depot"                   # no water on this map: a naval supply depot inland
                sw, sh = 34, 22
            else:
                # on the waterline: find where the land starts, halfway along the shore
                lat_i = int((self.w if sea in ("N", "S") else self.h) * r.uniform(0.3, 0.7))
                shore = 0
                for d in range(0, (self.h if sea in ("N", "S") else self.w) // 2):
                    x, y = self._beach_xy(sea, d, lat_i)
                    if not T.WATER[self.m.t[x, y]]:
                        shore = d
                        break
                along, deep = (44, 34) if sea in ("N", "S") else (34, 44)
                sw, sh = along, deep
                sx, sy = self._beach_xy(sea, max(0, shore - 12), lat_i)
                if sea == "N":
                    x0, y0 = sx - sw // 2, sy
                elif sea == "S":
                    x0, y0 = sx - sw // 2, sy - sh + 1
                elif sea == "W":
                    x0, y0 = sx, sy - sh // 2
                else:
                    x0, y0 = sx - sw + 1, sy - sh // 2
                x0 = max(1, min(self.w - sw - 1, x0))
                y0 = max(1, min(self.h - sh - 1, y0))
                self.naval_shore = (sea, shore, lat_i)
        if kind == "airfield":
            x0, sw = 10, self.w - 20
        rx, ry = x0 + sw // 2, y0 + sh // 2
        rname = f"the {self.INSTALLATION_NAMES[kind]}"
        rec = dict(kind=kind, side=side, x=rx, y=ry, rect=(x0, y0, sw, sh),
                   name=rname, spots=[])
        # clear the ground (but keep water)
        urban = self.m.biome in ("town", "city_ruins", "factory", "abbey")
        for x in range(x0, x0 + sw):
            for y in range(y0, y0 + sh):
                if not T.WATER[self.m.t[x, y]]:
                    if urban:
                        self.m.t[x, y] = T.ID["dirt"] if r.random() < 0.7 else T.ID["rubble_light"]
                    else:
                        self.m.t[x, y] = T.ID[self.key("ground")] if r.random() < 0.8 else T.ID["dirt"]
        self.protected[x0:x0 + sw, y0:y0 + sh] = False
        getattr(self, f"_inst_{kind}")(rec, x0, y0, sw, sh)
        self.protected[x0 - 1:x0 + sw + 1, y0 - 1:y0 + sh + 1] = True
        self.positions.append(rec)
        self.poi.append((rname, rx, ry, max(8, min(sw, sh) // 2)))
        return rec

    def _perimeter(self, x0, y0, sw, sh, key="wire", gate_side=None, gaps=2):
        gate_side = gate_side or (self.att and OPP[self.att]) or "S"
        pts = []
        for x in range(x0, x0 + sw):
            pts.append((x, y0, "N"))
            pts.append((x, y0 + sh - 1, "S"))
        for y in range(y0 + 1, y0 + sh - 1):
            pts.append((x0, y, "W"))
            pts.append((x0 + sw - 1, y, "E"))
        side_pts = [p for p in pts if p[2] == gate_side]
        gate = side_pts[len(side_pts) // 2] if side_pts else pts[0]
        for x, y, sd in pts:
            if abs(x - gate[0]) + abs(y - gate[1]) <= 1:
                continue
            if self.rng.random() < 0.03 * gaps:
                continue
            if T.WALK[self.m.t[x, y]]:
                self.m.t[x, y] = T.ID[key]
        return gate

    def _tent(self, x, y, tw=5, th=4, cots=True):
        for xx in range(x, x + tw):
            for yy in range(y, y + th):
                if not (0 < xx < self.w - 1 and 0 < yy < self.h - 1):
                    return
        self.m.t[x:x + tw, y:y + th] = T.ID["canvas"]
        self.m.t[x + 1:x + tw - 1, y + 1:y + th - 1] = T.ID["dirt"]
        self.m.t[x + tw // 2, y + th - 1] = T.ID["doorway"]
        if cots:
            for xx in range(x + 1, x + tw - 1, 2):
                self.m.t[xx, y + 1] = T.ID["bed"]

    def _gun_pit(self, x, y, ring="sandbags", open_side=None):
        open_side = open_side or (self.att and OPP[self.att]) or "S"
        ox, oy = {"N": (0, -1), "S": (0, 1), "E": (1, 0), "W": (-1, 0)}[open_side]
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                xx, yy = x + dx, y + dy
                if not (0 < xx < self.w - 1 and 0 < yy < self.h - 1):
                    continue
                edge = max(abs(dx), abs(dy)) == 2
                if edge:
                    if (dx * ox + dy * oy) == 2 and abs(dx * oy + dy * ox) <= 1:
                        self.m.t[xx, yy] = T.ID["gun_pit"]
                    elif self.rng.random() < 0.85:
                        self.m.t[xx, yy] = T.ID[ring]
                else:
                    self.m.t[xx, yy] = T.ID["gun_pit"]

    def _inst_depot(self, rec, x0, y0, sw, sh):
        gate = self._perimeter(x0, y0, sw, sh, "wire")
        r = self.rng
        # stacks in rows with aisles
        for y in range(y0 + 3, y0 + sh - 3, 4):
            for x in range(x0 + 3, x0 + sw - 3):
                if (x - x0) % 7 in (0, 1, 2, 3) and r.random() < 0.8:
                    self.m.t[x, y] = T.ID["ammo_stack" if r.random() < 0.65 else "fuel_drums"]
                    if r.random() < 0.5:
                        self.m.t[x, y + 1] = T.ID["ammo_stack" if r.random() < 0.65 else "crates"]
        self._tent(x0 + sw - 8, y0 + 2, 6, 4, cots=False)
        # camouflage nets over part of it
        for _ in range(sw * sh // 25):
            x, y = r.randint(x0 + 1, x0 + sw - 2), r.randint(y0 + 1, y0 + sh - 2)
            if self.get(x, y) in (self.key("ground"), "dirt"):
                self.m.t[x, y] = T.ID["camo_net"]
        self._mg_nest_at(gate[0] + {"N": 0, "S": 0, "E": 2, "W": -2}.get(gate[2], 0),
                         gate[1] + {"N": -2, "S": 2}.get(gate[2], 0))
        rec["spots"] += [("truck", x0 + 4 + i * 5, y0 + sh - 3) for i in range(r.randint(1, 3))]
        rec["spots"].append(("crate", x0 + sw // 2, y0 + sh // 2))
        rec["spots"].append(("qm", x0 + sw - 5, y0 + 7))

    def _mg_nest_at(self, x, y):
        if not (2 < x < self.w - 3 and 2 < y < self.h - 3):
            return
        self.m.t[x, y] = T.ID["gun_pit"]
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if (dx or dy) and self.rng.random() < 0.75:
                    self.m.t[x + dx, y + dy] = T.ID["sandbags"]
        self.positions.append(dict(kind="mg_nest", x=x, y=y))

    def _inst_artillery(self, rec, x0, y0, sw, sh):
        r = self.rng
        n = r.randint(3, 4)
        horiz = self.att in ("N", "S") or not self.att
        for i in range(n):
            if horiz:
                gx, gy = x0 + 5 + i * (sw - 10) // max(1, n - 1), y0 + sh // 2 - 2
            else:
                gx, gy = x0 + sw // 2 - 2, y0 + 5 + i * (sh - 10) // max(1, n - 1)
            self._gun_pit(gx, gy)
            rec["spots"].append(("howitzer", gx, gy))
            for _ in range(8):
                nx, ny = gx + r.randint(-4, 4), gy + r.randint(-4, 4)
                if self.get(nx, ny) in (self.key("ground"), "dirt"):
                    self.m.t[nx, ny] = T.ID["camo_net"]
        # ammunition bunker and crew dugouts behind the line
        bx, by = (x0 + sw // 2 - 3, y0 + sh - 7) if horiz else (x0 + sw - 8, y0 + sh // 2 - 3)
        self.building(bx, by, 6, 5, "log_bunker", door_side=None)
        for x in range(bx + 1, bx + 5):
            if T.FLOOR[self.m.t[x, by + 2]] or self.get(x, by + 2) == "dirt":
                self.m.t[x, by + 2] = T.ID["ammo_stack"]
        for _ in range(6):
            fx, fy = x0 + r.randint(2, sw - 3), y0 + r.randint(2, sh - 3)
            if T.DIG[self.m.t[fx, fy]]:
                self.m.t[fx, fy] = T.ID["foxhole"]
        self._tent(x0 + 2, y0 + 1, 5, 4)
        rec["spots"].append(("crate", bx + 3, by - 2))

    def _inst_aa(self, rec, x0, y0, sw, sh):
        r = self.rng
        pts = [(x0 + 5, y0 + 5), (x0 + sw - 6, y0 + 5), (x0 + 5, y0 + sh - 6), (x0 + sw - 6, y0 + sh - 6)]
        r.shuffle(pts)
        for gx, gy in pts[: r.randint(2, 4)]:
            self._gun_pit(gx, gy)
            rec["spots"].append(("aagun", gx, gy))
        self._tent(x0 + sw // 2 - 3, y0 + sh // 2 - 2, 6, 4, cots=False)
        self.m.t[x0 + sw // 2, y0 + sh // 2 - 3] = T.ID["antenna"]
        for _ in range(5):
            x, y = r.randint(x0 + 1, x0 + sw - 2), r.randint(y0 + 1, y0 + sh - 2)
            if self.get(x, y) in (self.key("ground"), "dirt"):
                self.m.t[x, y] = T.ID["ammo_stack"]

    def _inst_hq(self, rec, x0, y0, sw, sh):
        r = self.rng
        if r.random() < 0.5:
            b = self.building(x0 + 4, y0 + 4, sw - 8, sh - 10, "farmhouse")
        else:
            b = self.building(x0 + sw // 2 - 4, y0 + sh // 2 - 3, 9, 7, "bunker")
        self.protected[x0:x0 + sw, y0:y0 + sh] = False
        if b:
            floor = [(x, y) for x in range(b[0]+1, b[0]+b[2]-1) for y in range(b[1]+1, b[1]+b[3]-1)
                     if T.FLOOR[self.m.t[x, y]] and T.WALK[self.m.t[x, y]]]
            if floor:
                rx, ry = min(floor, key=lambda p: abs(p[0]-rec['x'])+abs(p[1]-rec['y']))
                self.m.t[rx, ry] = T.ID['radio_set']
            ax, ay = b[0] + b[2], b[1] - 1
            if 0 < ax < self.w - 1 and 0 < ay < self.h - 1:
                self.m.t[ax, ay] = T.ID["antenna"]
        self._perimeter(x0, y0, sw, sh, "sandbags" if r.random() < 0.4 else "wire", gaps=4)
        self._tent(x0 + 2, y0 + sh - 5, 5, 4)
        rec["spots"] += [("car", x0 + sw - 4, y0 + sh - 3), ("guards", x0 + sw // 2, y0 + sh - 2),
                         ("intel", x0 + sw // 2, y0 + sh // 2)]

    def _inst_naval_base(self, rec, x0, y0, sw, sh):
        """A quay along the shore, piers out into the water, a harbour office, a warehouse, fuel tanks."""
        m = self.m
        sea, shore, lat_i = getattr(self, "naval_shore", (None, 0, 0))
        if sea is None:
            return self._inst_depot(rec, x0, y0, sw, sh)
        L = sw if sea in ("N", "S") else sh              # along the shore
        a0 = x0 if sea in ("N", "S") else y0

        def xy(d, a):                                   # d: depth from the sea edge, a: along the shore
            return self._beach_xy(sea, d, a)

        def put(d, a, key):
            x, y = xy(d, a)
            if 0 < x < self.w - 1 and 0 < y < self.h - 1:
                m.t[x, y] = T.ID[key]
        # the quay: a paved strip on the waterline
        for a in range(a0, a0 + L):
            for d in range(shore - 1, shore + 3):
                put(d, a, "paved")
            put(shore - 1, a, "paved")
        for a in range(a0 + 2, a0 + L - 2, 6):
            put(shore - 1, a, "bollard")
        # piers out into the water
        piers = [a0 + L // 4, a0 + (3 * L) // 4]
        for pa in piers:
            for d in range(max(1, shore - 12), shore):
                put(d, pa, "pier")
                put(d, pa + 1, "pier")
            put(max(1, shore - 12), pa - 1, "bollard")
        # behind the quay: the harbour office, a warehouse, fuel tanks, stacks of stores
        off = None
        bx, by = xy(shore + 5, a0 + 3)
        bx2, by2 = xy(shore + 12, a0 + 12)
        ox0, oy0 = min(bx, bx2), min(by, by2)
        off = self.building(ox0, oy0, 10, 8, "house", rooms=False)
        wx, wy = xy(shore + 5, a0 + L - 18)
        wx2, wy2 = xy(shore + 14, a0 + L - 4)
        self.building(min(wx, wx2), min(wy, wy2), max(3, abs(wx2 - wx)), max(3, abs(wy2 - wy)), "barn", rooms=False)
        for k in range(8):
            put(shore + 18 + k % 3, a0 + L // 2 - 3 + k // 3 * 2, "fuel_drums")
        for k in range(6):
            put(shore + 5 + k // 2, a0 + L // 2 - 2 + k % 2 * 3, "crates")
        self.protected[x0:x0 + sw, y0:y0 + sh] = False
        # wire round the landward side only (the water is the other wall)
        cx0, cy0 = xy(shore + 3, a0)
        cx1, cy1 = xy(min(shore + 3 + 24, (self.h if sea in ("N", "S") else self.w) - 2), a0 + L - 1)
        ix0, iy0, ix1, iy1 = min(cx0, cx1), min(cy0, cy1), max(cx0, cx1), max(cy0, cy1)
        if ix1 - ix0 > 4 and iy1 - iy0 > 4:
            self._perimeter(ix0, iy0, ix1 - ix0 + 1, iy1 - iy0 + 1, "wire", gaps=3)
            for x in range(ix0, ix1 + 1):
                for y in range(iy0, iy1 + 1):
                    if m.t[x, y] == T.ID["wire"] and self._near_quay(x, y):
                        m.t[x, y] = T.ID["paved"]          # the quay stays open end to end
        px, py = xy(shore, piers[0])
        ofx, ofy = (off[0] + off[2] // 2, off[1] + off[3] // 2) if off else xy(shore + 8, a0 + 8)
        rec["spots"] += [("pier", px, py), ("guards", *xy(shore + 20, a0 + L // 2)), ("crate", *xy(shore + 4, a0 + L // 2)),
                         ("truck", *xy(shore + 16, a0 + L - 8))]
        rec["staff_at"] = {"port_officer": (ofx, ofy), "clerk": (ofx + 1, ofy),
                           "mp": xy(shore + 3, piers[0] + 3), "cook": xy(shore + 16, a0 + 6)}

    def _near_quay(self, x, y):
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if 0 <= x + dx < self.w and 0 <= y + dy < self.h and \
                        self.m.t[x + dx, y + dy] in (T.ID["paved"], T.ID["bollard"]):
                    return True
        return False

    def _inst_aid(self, rec, x0, y0, sw, sh):
        r = self.rng
        for i in range(r.randint(2, 3)):
            self._tent(x0 + 2 + i * 7, y0 + 3, 6, 5, cots=True)
        cx, cy = x0 + sw // 2, y0 + sh - 4
        for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            self.m.t[cx + dx, cy + dy] = T.ID["redcross"]
        rec["spots"] += [("ambulance", x0 + sw - 3, y0 + sh - 2), ("medkit", x0 + 4, y0 + 5),
                         ("medkit", x0 + 11, y0 + 5), ("aidstaff", cx, cy - 2)]

    def _inst_motor_pool(self, rec, x0, y0, sw, sh):
        r = self.rng
        self.building(x0 + 2, y0 + 2, min(18, sw - 6), min(10, sh - 8), "barn")
        self._perimeter(x0, y0, sw, sh, "fence_h", gaps=5)
        for _ in range(8):
            x, y = r.randint(x0 + 2, x0 + sw - 3), r.randint(y0 + sh // 2, y0 + sh - 3)
            if self.get(x, y) in (self.key("ground"), "dirt"):
                self.m.t[x, y] = T.ID["fuel_drums" if r.random() < 0.5 else "crates"]
        for i in range(r.randint(2, 4)):
            rec["spots"].append(("tank_parked", x0 + 5 + i * 7, y0 + sh - 5))
        rec["spots"].append(("crate", x0 + sw - 4, y0 + 4))

    def side_nation(self, side):
        """The main air force / army of a side in this theatre, and the year (for which aircraft)."""
        from .data.theatres import THEATRES
        th = THEATRES.get(self.spec.get("theatre") or "")
        if th is None:
            return ("germany" if side == "axis" else "usa"), 1943.5
        dt = th.get("date", (1943, 6))
        try:
            nat = th["sides"][side][0][0]
        except (KeyError, IndexError, TypeError):
            nat = "germany" if side == "axis" else "usa"
        return nat, dt[0] + (dt[1] - 1) / 12.0

    def _inst_airfield(self, rec, x0, y0, sw, sh):
        from . import parked as PK
        r = self.rng
        ry = y0 + sh // 2 - 4
        self.m.t[x0:x0 + sw, ry:ry + 6] = T.ID["runway"]
        # hangars along the top
        for i in range(r.randint(2, 3)):
            hx = x0 + 10 + i * (sw // 3)
            self.building(hx, y0 + 1, 18, 9, "factory")
        self.protected[x0:x0 + sw, y0:y0 + sh] = False
        # the dispersal below the runway: aircraft at their real size, noses to the runway, the fighters in
        # earth revetments
        nat, year = self.side_nation(rec.get("side"))
        sch = PK.scheme(nat, year, self.m.climate)
        dy0 = ry + 7
        x = x0 + 8
        want = r.randint(4, 8)
        placed = 0
        while x < x0 + sw - 12 and placed < want:
            roles = ("fighter", "fighterbomber") if r.random() < 0.65 else \
                ("bomber", "divebomber", "attacker", "transport", "torpedo")
            pac = self.m.climate == "tropical" or self.spec.get("lang") in ("ja", "mel")
            model = PK.pick(nat, year, roles, r, pacific=pac)
            if model is None:
                break
            w, h = PK.box(model, 0)
            if dy0 + h >= y0 + sh - 1 or not PK.fits(self.m, model, x, dy0, 0):
                model = PK.pick(nat, year, ("fighter", "fighterbomber"), r, pacific=pac)
                if model is None:
                    break
                w, h = PK.box(model, 0)
                if dy0 + h >= y0 + sh - 1 or not PK.fits(self.m, model, x, dy0, 0):
                    x += 3
                    continue
            PK.place(self.m, model, x, dy0, 0, nat, scheme=sch)
            placed += 1
            if w <= 9:
                for yy in range(dy0 + 1, dy0 + h + 1):
                    for xx in (x - 1, x + w):
                        if T.WALK[self.m.t[xx, yy]] and self.m.t[xx, yy] not in PK.ids():
                            self.m.t[xx, yy] = T.ID["rubble_earth"]
                for xx in range(x - 1, x + w + 1):
                    if T.WALK[self.m.t[xx, dy0 + h]] and self.m.t[xx, dy0 + h] not in PK.ids():
                        self.m.t[xx, dy0 + h] = T.ID["rubble_earth"]
            elif r.random() < 0.5:
                for xx in range(x, x + w, 2):
                    if T.WALK[self.m.t[xx, dy0 + h]] and self.m.t[xx, dy0 + h] not in PK.ids():
                        self.m.t[xx, dy0 + h] = T.ID["camo_net"]
            x += w + r.randint(3, 5)
        for _ in range(12):
            x, y = x0 + r.randint(2, sw - 3), y0 + sh - r.randint(1, 3)
            if 0 < y < self.h - 1 and self.get(x, y) in (self.key("ground"), "dirt"):
                self.m.t[x, y] = T.ID["fuel_drums" if r.random() < 0.6 else "ammo_stack"]
        for gx, gy in ((x0 + 4, y0 + sh - 4), (x0 + sw - 5, y0 + sh - 4)):
            self._gun_pit(gx, gy)
            rec["spots"].append(("aagun", gx, gy))

    def _inst_fortress(self, rec, x0, y0, sw, sh):
        """A strongpoint complex: casemates, bunkers, trenches, obstacles."""
        r = self.rng
        att = self.att or "N"
        horiz = att in ("N", "S")
        front = {"N": y0, "S": y0 + sh - 1, "W": x0, "E": x0 + sw - 1}[att]
        # dragon's teeth / AT ditch line in front
        for k in range(sw if horiz else sh):
            x, y = (x0 + k, front) if horiz else (front, y0 + k)
            if k % 9 not in (4,) and 0 < x < self.w - 1 and 0 < y < self.h - 1:
                self.m.t[x, y] = T.ID["teeth" if r.random() < 0.7 else "hedgehog"]
        fx, fy = {"N": (0, 1), "S": (0, -1), "W": (1, 0), "E": (-1, 0)}[att]  # into the fortress
        # wire belt and mines just inside the teeth
        for k in range(sw if horiz else sh):
            bx, by = (x0 + k, front) if horiz else (front, y0 + k)
            for d in (2, 3):
                x, y = bx + fx * d, by + fy * d
                if 0 < x < self.w - 1 and 0 < y < self.h - 1 and r.random() < 0.85:
                    self.m.t[x, y] = T.ID["wire"]
            for d in range(4, 8):
                x, y = bx + fx * d, by + fy * d
                if 0 < x < self.w - 1 and 0 < y < self.h - 1 and r.random() < 0.12:
                    self.add_mine(x, y, "smine" if r.random() < 0.4 else "ap")
        # casemates (AT guns) and MG bunkers along a line
        nb = r.randint(3, 5)
        bunkers = []
        for i in range(nb):
            lat = (i + 0.5) / nb
            if horiz:
                bx, by = x0 + int(lat * sw) - 3, (y0 + 10 if att == "N" else y0 + sh - 16)
            else:
                bx, by = (x0 + 10 if att == "W" else x0 + sw - 16), y0 + int(lat * sh) - 3
            bwid, bhgt = (7, 6) if horiz else (6, 7)
            b = self.building(bx, by, bwid, bhgt, "bunker")
            self.protected[x0:x0 + sw, y0:y0 + sh] = False
            if b:
                bunkers.append(b)
                cx, cy = bx + bwid // 2, by + bhgt // 2
                label = f"casemate {r.choice(['WN', 'Stp', 'Wn'])}-{r.randint(1, 99)}"
                kind = "casemate" if i % 2 == 0 else "bunker"
                self.positions.append(dict(kind="bunker", x=cx, y=cy, rect=b, name=label))
                if kind == "casemate":
                    # the gun sits just behind the embrasure
                    gx, gy = cx - fx * 1, cy - fy * 1
                    rec["spots"].append(("atgun", gx, gy))
        # connecting trench behind the bunkers
        if len(bunkers) >= 2:
            tr = T.ID[self.key("trench")]
            for a, b in zip(bunkers, bunkers[1:]):
                p = (a[0] + a[2] // 2 + fx * (a[3] // 2 + 2), a[1] + a[3] // 2 + fy * (a[3] // 2 + 2))
                q = (b[0] + b[2] // 2 + fx * (b[3] // 2 + 2), b[1] + b[3] // 2 + fy * (b[3] // 2 + 2))
                for pt in tcod.los.bresenham(p, q):
                    x, y = int(pt[0]), int(pt[1])
                    if 0 < x < self.w - 1 and 0 < y < self.h - 1 and T.WALK[self.m.t[x, y]]:
                        self.m.t[x, y] = tr
            self.positions.append(dict(kind="trench", x=(p[0] + q[0]) // 2, y=(p[1] + q[1]) // 2))
        # command bunker at the rear
        rx, ry = (x0 + sw // 2 - 4, y0 + sh - 9) if att == "N" else \
                 (x0 + sw // 2 - 4, y0 + 2) if att == "S" else \
                 (x0 + sw - 11, y0 + sh // 2 - 3) if att == "W" else (x0 + 2, y0 + sh // 2 - 3)
        self.building(rx, ry, 9, 7, "bunker")
        self.protected[x0:x0 + sw, y0:y0 + sh] = False
        self.m.t[min(self.w - 2, rx + 9), max(1, ry - 1)] = T.ID["antenna"]
        rec["spots"].append(("guards", rx + 4, ry + 3))
        for _ in range(4):
            self._mg_nest_at(x0 + r.randint(4, sw - 5), y0 + r.randint(4, sh - 5))

    # ---------------------------------------------------------------- objectives
    def pick_objectives(self, n=None):
        n = n or self.rng.randint(3, 4) + (1 if self.k >= 1.8 else 0) + (1 if self.k >= 3.5 else 0)
        poi = list(self.poi)
        self.rng.shuffle(poi)
        chosen: list[Objective] = []
        if self.att:
            # the fight is for the middle and the defender's ground, not the attacker's own rear
            poi = [p for p in poi if self.depth_coord(p[1], p[2]) >= 0.3] or poi
        attacker_side = None
        if self.spec.get("defender_side"):
            attacker_side = "allies" if self.spec["defender_side"] == "axis" else "axis"
        own_rear = {r["name"] for r in self.positions if r.get("side") == attacker_side and r.get("spots") is not None}
        poi = [p for p in poi if p[0] not in own_rear] or poi

        def priority(p):
            name = p[0]
            pr = 0
            if any(k in name for k in ("battery", "depot", "command post", "flak", "airfield", "fortress",
                                       "church", "bunker", "casemate", "strongpoint", "bridge", "abbey",
                                       "hall", "foundry", "square", "windmill", "station", "château", "cemetery",
                                       "castle", "fort", "lighthouse", "radar", "elevator", "kolkhoz",
                                       "collective", "brickworks", "quarry", "slag", "plantation", "mission",
                                       "shrine", "pagoda", "marabout", "tomb", "oasis", "landing", "airstrip",
                                       "sawmill", "oil tanks", "tank farm", "water tower", "calvary", "tanks",
                                       "graveyard", "halt", "railway")):
                pr -= 1
            return (pr, -self.depth_coord(p[1], p[2]) * 0.5 + self.rng.random() * 0.6)

        # ensure spread
        for name, x, y, rad in sorted(poi, key=priority):
            if not (5 <= x < self.w - 5 and 5 <= y < self.h - 5):
                continue
            if any(abs(o.x - x) + abs(o.y - y) < 35 for o in chosen):
                continue
            if any(o.name == name for o in chosen):
                name = f"the {'north' if y < self.h / 2 else 'south'}{'west' if x < self.w / 2 else 'east'}ern {name[4:] if name.startswith('the ') else name}"
            chosen.append(Objective(name, x, y, rad))
            if len(chosen) >= n:
                break
        # fill with generic points if needed
        while len(chosen) < (3 if self.k >= 1.8 else 2):
            d = self.rng.uniform(0.45, 0.8)
            x, y = self.point_at_depth(d, self.rng.uniform(0.2, 0.8))
            x, y = max(5, min(self.w - 6, x)), max(5, min(self.h - 6, y))
            chosen.append(Objective(self.rng.choice(["the treeline", "the high ground", "the hedgerow",
                                                     "the road junction"]), x, y, 8))
        self.m.objectives = chosen

    # ---------------------------------------------------------------- run
    def run(self) -> GameMap:
        b = self.m.biome
        spec = self.spec
        sea = spec.get("sea_edge")
        if sea and b != "sea":
            self.beach(sea)                       # the shore first: the country behind keeps off the sand
        self.ground()                             # the world's own: water, roads, streets, each country's land
        if self.home.sea:
            from .relief import make as relief
            relief(self)
            self.m.init_hp()
            self.m.refresh()
            self.m.gen_positions = self.positions
            return self.m
        self._features()                          # the villages that lie on this ground (terrain.plan)
        self._patches()                           # this sheet's own orchards, clearings, works
        self.regional()                           # the country's own: vines, birches, dunes, reeds, cane
        from . import landmarks
        landmarks.place(self)                     # windmills, stations, châteaux, cemeteries... (landmarks.py)
        self.defences(self.fort)
        landmarks.fortify(self)
        for kind, side in spec.get("installations", []):
            try:
                self.installation(kind, side)
            except (IndexError, ValueError):
                pass
        from .homefront import dress
        dress(self)
        self.battle_damage(spec.get("intensity", 0.5))
        from . import tableaux
        tableaux.place(self)                      # a convoy, a dump, a crash: something happened here
        self.pick_objectives()
        from .relief import make as relief
        relief(self)                              # the lie of the land, with the named hills real hills
        from .plan import tag_objectives
        tag_objectives(self.m)                    # what each objective is: height, crossing, village...
        self.dress_slopes()
        self.m.init_hp()
        self.m.refresh()
        self.m.gen_positions = self.positions
        return self.m

    def regional(self):
        """What makes this country look like itself: Italian vineyards and cypresses behind dry-stone walls,
        birch woods in Russia, spruce plantations in the Hürtgen, Norman apple orchards, dunes and wadis and
        camel thorn in the desert, reeds at the water's edge, sugar cane and mangroves in the Pacific."""
        m = self.m
        t = m.t
        clim = m.climate
        lang = self.spec.get("lang")
        east = self.spec.get("east")
        rnd = self.rand(501)
        free = ~self.protected

        def swap(src, dst, p, mask=None):
            if src not in T.ID:
                return
            sel = (t == T.ID[src]) & (rnd < p) & free
            if mask is not None:
                sel &= mask
            t[sel] = T.ID[dst]
        if clim == "mediterranean":
            patch = self.noise(0.03, octaves=2, salt=510) > 0.15
            for crop in ("wheat", "plowed"):
                swap(crop, "vineyard", 1.0, patch)
            swap("tree", "cypress", 0.3)
            swap("low_wall", "drystone", 1.0)
        if east and clim in ("summer", "autumn"):
            swap("tree", "birch", 0.45)
            swap("tree_autumn", "birch", 0.35)
        if clim == "autumn" and lang in ("de", "be", "nl"):
            swap("tree", "fir", 0.65)
            swap("tree_autumn", "fir", 0.55)
        if lang == "fr" and clim == "summer":
            near = np.zeros(t.shape, bool)
            for (x0, y0, bw, bh, _st) in m.buildings:
                near[max(0, x0 - 12):x0 + bw + 12, max(0, y0 - 12):y0 + bh + 12] = True
            swap("tree", "apple_tree", 0.7, near)
        if clim == "desert":
            ridges = np.abs(self.noise(0.035, octaves=2, salt=511)) < 0.05
            swap("sand", "dune", 1.0, ridges)
            swap("scrub", "camelthorn", 0.7)
            # the wadis: dry beds that wander on across the desert (the world's, so they never stop at an edge)
            wadi = (np.abs(self.noise(1 / 190.0, salt=512)) < 0.012) & free & T.WALK[t]
            t[wadi] = T.ID["wadi"]
        wet = np.isin(t, [T.ID[k] for k in ("shallow", "marsh", "paddy") if k in T.ID])
        if wet.any():
            edge = np.zeros(t.shape, bool)
            edge[1:, :] |= wet[:-1, :]
            edge[:-1, :] |= wet[1:, :]
            edge[:, 1:] |= wet[:, :-1]
            edge[:, :-1] |= wet[:, 1:]
            edge &= ~wet
            for g in ("grass", "tall_grass", "grass_dry", "grass_autumn", "kunai", "mud"):
                swap(g, "reeds", 0.45, edge)
            if clim == "tropical":
                swap("tree", "mangrove", 0.8, edge)
                swap("palm", "mangrove", 0.4, edge)
        if clim == "tropical" and lang == "ja":
            patch = self.noise(0.03, octaves=2, salt=513) > 0.2
            for crop in ("kunai", "tall_grass", "paddy"):
                swap(crop, "sugarcane", 1.0, patch & (t != T.ID["paddy"]) if crop != "paddy" else patch & (rnd < 0.0))

    def dress_slopes(self):
        """After the heightmap: scree and bare rock on the steep hillsides; Okinawa's tombs on its slopes."""
        m = self.m
        e = m.__dict__.get("elev")
        if e is None:
            return
        t = m.t
        g = np.hypot(np.gradient(e, axis=0), np.gradient(e, axis=1))
        rnd = self.rand(520)
        free = ~self.protected
        ground = np.isin(t, [T.ID[k] for k in ("rock_ground", "grass_dry", "grass", "ash", "scrub", "tall_grass_dry")
                             if k in T.ID])
        if m.biome in ("mountain", "abbey", "hills", "volcanic") and m.climate != "tropical":
            t[ground & free & (g > 1.1) & (rnd < 0.55)] = T.ID["scree"]
            t[ground & free & (g > 1.4) & (rnd > 0.985)] = T.ID["outcrop"]
        if self.spec.get("lang") == "ja":
            cand = np.argwhere(ground & free & (g > 0.25) & (g < 1.2) & (rnd < 0.004))
            for x, y in cand[:14]:
                t[x, y] = T.ID["tomb"]
                if x + 1 < self.w and free[x + 1, y] and T.WALK[t[x + 1, y]]:
                    t[x + 1, y] = T.ID["tomb"]

_FEATURES: dict = {}


def feature(world, f):
    """A village on its own sheet: the country that lies under it, then its houses.  Made once and kept, so
    every piece of ground it lies across is given the same village."""
    key = (world.seed, world.cw, world.ch, f["seed"], f["x"], f["y"])
    s = _FEATURES.get(key)
    if s is None:
        c = world.cell(*f["cell"])
        hx, hy = f["hx"], f["hy"]
        spec = dict(c.d, biome=c.country, w=2 * hx + 1, h=2 * hy + 1, origin=(f["x"] - hx, f["y"] - hy),
                    seed=f["seed"], world=world, private=True)
        spec.pop("sea_edge", None)
        g = Gen(spec)
        g.ground()
        before, shut = g.m.t.copy(), g.protected.copy()
        g.rng = random.Random(f["seed"])
        if f.get("clear"):                          # the village's clearing in the jungle
            for x in range(hx - 14, hx + 14):
                for y in range(hy - 10, hy + 10):
                    if 0 < x < g.w - 1 and 0 < y < g.h - 1 and not g.protected[x, y]:
                        g.m.t[x, y] = T.ID[f["clear"] if g.rng.random() < 0.3 else "grass"]
        built = g.village(hx, hy, n=f["n"], styles=f["styles"], ruin=f["ruin"] or 0.0, church=f["church"],
                          spread=f["spread"])
        if built and f.get("poi"):
            g.poi.append((f["poi"], hx, hy, 9 if f["poi"] == "the farm" else 8))
        s = dict(x0=f["x"] - hx, y0=f["y"] - hy, t=g.m.t, changed=g.m.t != before, prot=g.protected & ~shut,
                 buildings=list(g.m.buildings), storeys=dict(g.m.__dict__.get("storeys") or {}),
                 plans=dict(g.m.__dict__.get("storey_plan") or {}), poi=list(g.poi))
        if len(_FEATURES) > 96:
            _FEATURES.clear()
        _FEATURES[key] = s
    return s
def generate(spec: dict) -> GameMap:
    return Gen(spec).run()
