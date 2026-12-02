"""The assault landing: one operation for the army, the navy and the air.

A landing is a timetable.  H-hour follows the bombardment; the assault infantry touch down first with the
engineers who clear lanes through the obstacles, then the support weapons, then the tanks and the guns in
tank lighters, then the follow-up battalions, the command group with its naval shore fire control party, the
aid station and the beach dump.  The boats are a finite pool that shuttles: a boat lost on the beach is not
there for the next wave.  A wave goes where the earlier ones got ashore or where a lane was blown, is held at
the line of departure when the beach is a killing ground, and piles up when the sand is not cleared.

Everything in it is somewhere.  The force afloat is the order of battle's own counters in the sea sector off
the beach (what a staff screen shows is what lands).  The ships are `skysea.Ship`s on their stations offshore,
the very ones the war at sea sails and sinks; their guns are `fires.ShipBattery`s, so a ship lost is her fire
lost, and coast guns and aircraft can lose her.  A Pacific landing's aircraft are its carriers' air groups.
Supply comes over the beach once a dump is ashore, in proportion to the transports still afloat.

The plan is theatre data (`data/theatres.py`, LANDINGS): the same machinery lands Omaha, Iwo Jima, Gela, and
anything with "landing" in its special and no plan of its own.

Two grains.  With the beach on your map the boats, the men and the shells are real (`tick`, `craft_act`).
From a ship or a cockpit, or from another part of the war, the same table runs on the war map's counters
(`strategic_tick`), and what it did to the beach is kept and put on the ground when someone next walks it.
"""
from __future__ import annotations

from typing import Any

import math
from collections import Counter

from . import tiles as T
from .constants import other_side

SEAWARD = {"N": (0, -1), "S": (0, 1), "W": (-1, 0), "E": (1, 0)}
VEHICLE_UNITS = ("tank", "td", "atgun", "ht")
CRAFT_VID = {"lcvp": "lcvp", "lvt": "lvt", "lcm": "lcm3", "lct": "lct6"}
CRAFT_NAME = {"lcvp": "LCVP", "lvt": "LVT", "lcm": "LCM", "lct": "LCT", "dd": "DD tank"}
PER_LCT = 2
BEACH_TILES = ("wet_sand", "sand", "ash", "shingle", "hedgehog", "wire", "crater", "crater_big", "wreck")
SAND = ("wet_sand", "sand", "ash", "shingle")         # the strand itself (the rest is what stands on it)
LANE_W = 30
TURNAROUND = 300              # seconds from the line of departure to the transport and back, loaded
CYCLE = 660                   # ... and the whole round trip, beach to beach
MAX_LOD = 110                 # tiles: how far out the boats form up, at most (220 m: the last of the run-in)
ENGINEER_WORK = 1800          # engineer-seconds among the obstacles to blow one lane (a team, four minutes)
DANGER_CLOSE = 26             # tiles: the ships will not fire this near their own men


# ====================================================================== the operation

class Landing:
    def __init__(self, side, sec, sea, edge, plan, w, h):
        self.side = side
        self.sec = tuple(sec)             # the beach's sector
        self.sea = tuple(sea) if sea else None
        self.edge = edge                  # the edge of that sector the sea is on
        self.plan = plan
        self.w, self.h = w, h
        self.h_turn = 0
        self.serials: list[dict] = []
        self.lanes: list[dict] = []
        self.exits: list[int] = []        # lateral positions of the draws through the bluff
        self.craft: dict[str, dict] = {}
        self.ships: list = []             # skysea.Ship
        self.targets: list = []           # (lat, d) of the defences the bombardment is laid on
        self.touched = None               # the turn the first ramp went down
        self.lifted = None                # the turn the naval fire lifted inland
        self.air_done = False
        self.dump = None                  # (lat, d) of the beach dump, once it is ashore
        self.aid = False
        self.sfcp = None                  # actor id of the naval liaison ashore
        self.reserve = Counter()          # units afloat that are in no serial (a floating reserve)
        self.lost = Counter()             # units that never got ashore
        self.landed = Counter()           # men, vehicles, craft lost...
        self.roll = {}                    # actor id -> lane, for counting who died where
        self.scars = []                   # (lat, d, big) shell holes made while the beach was counters
        self.coarse_wrecks = 0
        self.afloat = Counter()           # the force still in the ships: units, as the war map counts them
        self.log: list[dict] = []
        self.said = {}
        self.over = False

    def note(self, game, kind, **kw):
        self.log.append(dict(t=game.turn, kind=kind, **kw))
        if len(self.log) > 600:
            del self.log[:200]


def of(game):
    return game.__dict__.get("landing")


def plan_for(game):
    from .data.theatres import GENERIC_LANDING, LANDINGS
    return LANDINGS.get(game.theatre_id) or GENERIC_LANDING


def detailed(game, L) -> bool:
    """Is the beach on the player's map, as ground?"""
    if game.map is None or game.__dict__.get("domain", "land") != "land" or game.__dict__.get("aboard"):
        return False
    land = game.__dict__.get("landscape")
    if land is not None and land.frame is game.map:
        # (the surf and the water the boats form up on must both be on the frame: a player gone inland has
        # left the landing to the war map)
        if not L.lanes:
            return True
        lane = L.lanes[len(L.lanes) // 2]
        m = game.map
        return m.in_bounds(*xy(game, L, lane["lat"], lane["d_top"])) and \
            m.in_bounds(*xy(game, L, lane["lat"], lane["d_deep"] - 16))
    return game.sector is not None and (game.sector.x, game.sector.y) == L.sec


# ---------------------------------------------------------------- where things are
def _to_frame(game, L, x, y):
    land = game.__dict__.get("landscape")
    if land is not None and land.frame is game.map:
        return land.local(L.sec[0], L.sec[1], x, y)
    return x, y


def _to_cell(game, L, x, y):
    land = game.__dict__.get("landscape")
    if land is not None and land.frame is game.map:
        wx, wy = land.world_pos(x, y)
        return wx - L.sec[0] * land.w, wy - L.sec[1] * land.h
    return x, y


def xy(game, L, lat, d):
    """A point of the beach on your map: `lat` along the shore, `d` tiles in from the sector's sea edge
    (negative: out to sea)."""
    lat, d = int(lat), int(d)
    c = {"N": (lat, d), "S": (lat, L.h - 1 - d), "W": (d, lat), "E": (L.w - 1 - d, lat)}[L.edge]
    return _to_frame(game, L, *c)


def ld(game, L, x, y):
    cx, cy = _to_cell(game, L, x, y)
    return {"N": (cx, cy), "S": (cx, L.h - 1 - cy), "W": (cy, cx), "E": (cy, L.w - 1 - cx)}[L.edge]


def lane_at(L, lat):
    if not L.lanes:
        return None
    n = len(L.lanes)
    span = L.w if L.edge in ("N", "S") else L.h
    return L.lanes[max(0, min(n - 1, int(lat * n / span)))]


def _sea_sector(game, L):
    return game.strategic.at(*L.sea) if L.sea else None


def _beach_sector(game, L):
    return game.strategic.at(*L.sec)


# ====================================================================== setting it up

def open_assault(game, sector, side, units, edge):
    """The landing begins (spawn.populate, for the side that comes from the sea).  Builds the operation from the
    theatre's plan and the force that is really afloat, and puts the boats of the first waves on the water."""
    from .strategic import DIRS
    st = game.strategic
    plan = plan_for(game)
    dx, dy = DIRS[edge]
    sea = st.at(sector.x + dx, sector.y + dy)
    if sea is None or sea.biome != "sea":
        sea = next((n for n in st.neighbors(sector) if n.biome == "sea"), None)
    m = game.map
    L = Landing(side, (sector.x, sector.y), (sea.x, sea.y) if sea is not None else None, edge, plan, m.w, m.h)
    game.landing = L
    L.h_turn = game.turn + int(plan.get("lead", 3) * 60)
    # the force: what was told off for this beach, and everything in the ships behind it.  All of it is afloat
    # until a boat puts it ashore, and it is counted there.
    pool = Counter({k: n for k, n in units.items() if n > 0})
    if sea is not None:
        pool.update({k: n for k, n in sea.units[side].items() if n > 0})
        hold = st.__dict__.setdefault("landing_hold", set())
        hold.add((sea.x, sea.y))
    L.afloat = Counter(pool)
    _mirror(game, L)
    sector.units[side] = Counter()
    st.__dict__.setdefault("fleets", [])
    st.fleets = [f for f in st.fleets if f is not L] + [L]
    _survey(game, L)
    _build_serials(game, L, pool)
    _build_fleet(game, L)
    fires = game.support.fires                 # (made here if it wasn't: it finds the fleet through game.landing)
    fires.populate_fleet(game)
    _build_air(game, L, fires)
    _beachhead(game, L)
    L.note(game, "open", h=L.h_turn, force=dict(pool), serials=len(L.serials))
    # the boats that are already on the water as the game opens: everything up to the first infantry
    # (for a soldier.  A sailor or an airman never sees this ground as ground: his landing runs on the war map,
    # and boats put on a map that is about to be folded away would take their men with them.)
    setup = game.setup or {}
    if setup.get("service") in ("navy", "air") or str(game.__dict__.get("scenario", "")).startswith(("sea:", "air:")):
        return L
    for s in L.serials:
        if s["craft"] == "dd":
            continue
        _muster(game, L, s, opening=True)
        while s["queue"]:
            if not _launch_one(game, L, s):
                break
        if s["state"] == "forming" and not s["queue"]:
            s["state"] = "inbound"
        if any(k in s["units"] for k in ("inf", "mg", "eng", "hq")):
            break
    return L


def _profile(game, L, lat, depth, strict=True):
    """One line up the beach from the sea: (where the water shoals for good, the first sand above the tide,
    where the sand ends).  None if that line is no beach - something stands in the water on it, or the first
    dry ground is not sand.  Not `strict`: the best that can be said of such a line, still in that order."""
    m = game.map
    d_deep = d_dry = d_top = None
    for d in range(depth):
        x, y = xy(game, L, lat, d)
        if not m.in_bounds(x, y):
            break
        w = int(m.water[x, y])
        key = T.DEFS[int(m.t[x, y])].key
        if w >= 2:
            if d_dry is not None:
                break                               # (water again behind the strand: the sand ended there)
            d_deep = None                           # (deep water beyond it: that was something standing in the sea)
            continue
        if d_deep is None:
            d_deep = d
        if w:
            continue
        if d_dry is None:
            if key in SAND:
                d_dry = d
            elif key not in BEACH_TILES:
                if strict:
                    return None
                d_dry = d
        elif key not in BEACH_TILES:
            d_top = d
            break
    if strict and (d_dry is None or d_top is None or d_top - d_dry < 3):
        return None
    d_deep = 2 if d_deep is None else d_deep
    d_dry = d_deep + 8 if d_dry is None else max(d_dry, d_deep + 1)
    d_top = min(depth - 2, d_dry + 30) if d_top is None else d_top
    return d_deep, d_dry, max(d_top, d_dry + 1)


def _survey(game, L):
    """The beach as the planners' chart has it: lanes, where the water shoals, where the sand ends, the draws."""
    m = game.map
    span = L.w if L.edge in ("N", "S") else L.h
    depth = L.h if L.edge in ("N", "S") else L.w
    n = max(2, span // LANE_W)
    names = list(L.plan.get("sectors") or [])
    hog = T.ID["hedgehog"]
    for i in range(n):
        mid = int((i + 0.5) * span / n)
        # the lane's line runs up clean beach: the nearest to its middle that does (a wall standing in the
        # water, a quay, a house on the sand are no place to put a boat's ramp down)
        lat, found = mid, None
        for k in range(LANE_W // 2 - 2):
            for la in ((mid,) if k == 0 else (mid - k, mid + k)):
                if found is None and 0 <= la < span:
                    found = _profile(game, L, la, depth)
                    lat = la if found is not None else lat
            if found is not None:
                break
        d_deep, d_dry, d_top = found or _profile(game, L, mid, depth, strict=False)
        obstacles = 0
        for la in range(max(0, lat - LANE_W // 2), min(span, lat + LANE_W // 2)):
            for d in range(max(0, d_deep - 2), min(depth, d_dry + 18)):
                x, y = xy(game, L, la, d)
                if m.in_bounds(x, y) and m.t[x, y] == hog:
                    obstacles += 1
        L.lanes.append(dict(i=i, name=names[i] if i < len(names) else f"lane {i + 1}", lat=lat, d_deep=d_deep,
                            d_dry=d_dry, d_top=d_top, obstacles=obstacles, cleared=None if obstacles else 0,
                            work=0, wrecks=0, dead=[], sand=0, inland=0))
    # the exits: roads through the bluff
    row = max(l["d_top"] for l in L.lanes) + 3
    road = {T.ID[k] for k in ("road", "track", "path") if k in T.ID}
    last = -99
    for la in range(span):
        x, y = xy(game, L, la, row)
        if m.in_bounds(x, y) and int(m.t[x, y]) in road and la - last > 6:
            L.exits.append(la)
            last = la
    # what the bombardment is laid on: the works on and behind the bluff
    for rec in getattr(m, "gen_positions", None) or []:
        if rec.get("kind") in ("bunker", "mg_nest", "trench", "atgun", "pillbox", "artillery"):
            la, d = ld(game, L, rec["x"], rec["y"])
            if 0 <= la < span and 0 <= d < depth:
                L.targets.append((la, d, rec.get("kind")))
    L.targets.sort(key=lambda t: (t[2] != "bunker", t[1]))
    del L.targets[14:]
    if not L.targets:
        L.targets = [(l["lat"], l["d_top"] + 6, "bluff") for l in L.lanes]
    # the chart goes on the map sheet
    for l in L.lanes:
        x, y = xy(game, L, l["lat"], l["d_dry"] + 3)
        if m.in_bounds(x, y):
            m.labels.append((l["name"], x, y))
    for k, la in enumerate(L.exits):
        x, y = xy(game, L, la, row)
        if m.in_bounds(x, y):
            m.labels.append((f"Exit {k + 1}", x, y))


def _build_serials(game, L, pool):
    """The landing table: the plan's weights turned into whole units of the force that is afloat."""
    rows = L.plan["serials"]
    cap = int(44 * max(0.5, game.__dict__.get("troop_scale", 1.0)))
    force = Counter(pool)
    total = sum(force.values())
    if total > cap:
        # more afloat than the beach (or the machine) can take: the last of the infantry is a floating reserve
        over = total - cap
        take = min(over, max(0, force["inf"] - 6))
        force["inf"] -= take
        L.reserve["inf"] += take
    alloc = [Counter() for _ in rows]
    for k, n in sorted(force.items()):
        if n <= 0:
            continue
        ws = [float(r["load"].get(k, 0)) for r in rows]
        if sum(ws) <= 0:
            ws = [float(r["load"].get("inf", 0)) for r in rows]      # (it rides with the rifle companies)
        if sum(ws) <= 0:
            ws = [1.0] * len(rows)
        tot = sum(ws)
        exact = [n * w / tot for w in ws]
        base = [int(e) for e in exact]
        order = sorted(range(len(rows)), key=lambda i: (-(exact[i] - base[i]), i))
        for i in order[:n - sum(base)]:
            base[i] += 1
        for i, b in enumerate(base):
            if b:
                alloc[i][k] = b
    num = 0
    for r, units in zip(rows, alloc):
        extra = next((f for f in ("medical", "supply") if r.get(f)), None)
        if not units and not extra:
            continue
        num += 1
        L.serials.append(dict(n=num, at=r["at"], due=L.h_turn + int(r["at"] * 60), name=r["name"], craft=r["craft"],
                              units=Counter(units), extra=extra, gaps=bool(r.get("gaps")), sfcp=bool(r.get("sfcp")),
                              state="afloat", queue=[], boats=[], lanes=[], held=0, launched=0, touched=0, men=0,
                              vehicles=0, lost=0, founder=0, diverted=False, go=0))
    for s in L.serials:
        s["due"] = max(s["due"], game.turn + 20)
    # the boat pool: enough for the waves that fall inside one round trip of each other, and a spare.  (Waves
    # five minutes apart are different boats; the wave an hour later is the same ones come back.)
    need = Counter()
    per = [(s["due"], Counter(q["kind"] for q in _loads(s) if q["kind"] != "dd")) for s in L.serials]
    for due, _c in per:
        window = Counter()
        for d2, c2 in per:
            if due <= d2 < due + CYCLE:
                window.update(c2)
        for k, n in window.items():
            need[k] = max(need[k], n)
    for k, n in need.items():
        n += 1
        L.craft[k] = dict(total=n, free=n, back=[], lost=0)


def _loads(s) -> list[dict]:
    """One serial as boatloads."""
    out = []
    craft = s["craft"]
    inf = [k for k, n in sorted(s["units"].items()) if k not in VEHICLE_UNITS for _ in range(n)]
    veh = [k for k, n in sorted(s["units"].items()) if k in VEHICLE_UNITS for _ in range(n)]
    out: list[dict[str, Any]] = []
    if craft == "dd":
        return [dict(kind="dd", squads=[], cargo=[k]) for k in veh]
    boat = craft if craft in ("lcvp", "lvt", "lcm") else "lcm"
    for k in inf:
        out.append(dict(kind=boat, squads=[k], cargo=[]))
    if veh:
        if craft == "lct":
            for i in range(0, len(veh), PER_LCT):
                out.append(dict(kind="lct", squads=[], cargo=veh[i:i + PER_LCT]))
        else:
            out += [dict(kind="lcm", squads=[], cargo=[k]) for k in veh]
    if s.get("extra"):
        out.append(dict(kind=boat, squads=[], cargo=[], extra=s["extra"]))
    if s.get("sfcp") and out:
        first = next((q for q in out if "hq" in q["squads"]), out[0])
        first["sfcp"] = True
    if s.get("gaps"):
        for q in out:
            if "eng" in q["squads"]:
                q["gaps"] = True
    return out


def _build_fleet(game, L):
    """The ships on their stations off the beach: real ones, the same objects the war at sea sails."""
    from .data.ships import SHIPS
    from .skysea import SEC, Ship
    if L.sea is None:
        return
    nat = game.side_nation(L.side)
    sx, sy = SEAWARD[L.edge]
    cx, cy = (L.sec[0] + 0.5) * SEC, (L.sec[1] + 0.5) * SEC
    fleet = [f for f in L.plan.get("fleet") or [] if f[1] in SHIPS]
    for i, (name, sid, off) in enumerate(fleet):
        side_step = (i - (len(fleet) - 1) / 2) * 7
        x = cx + sx * (SEC / 2 + off) + (side_step if sx == 0 else 0)
        y = cy + sy * (SEC / 2 + off) + (side_step if sy == 0 else 0)
        s = Ship(sid, L.side, nat, x, y, 90 if sx == 0 else 0, name=name)
        s.kn = s.order_kn = 0.0
        s.ai = dict(role="station", station=(x, y), landing=True, auto_fire=True)
        gun = s.st["main"] or s.st["sec"]
        if gun:
            # her bombardment allowance: what was really fired off a beach in a day
            s.ai["shells"] = s.ai["shells_max"] = gun[1] * (25 if gun[0] >= 280 else 60 if gun[0] >= 150 else 150)
        L.ships.append(s)


def _build_air(game, L, fires):
    """Whose aircraft these are: a land-based landing adds the bombers its plan names; a carrier landing flies
    its carriers' own air groups and nothing else."""
    from .data.vehicles import AIRCRAFT
    from .fires import CarrierSquadron, Squadron
    air = L.plan.get("air") or {}
    nat = game.side_nation(L.side)
    if air.get("base") == "carrier":
        from .skysea import CARRIER_AIR, _latest
        fires.squadrons = [q for q in fires.squadrons if q.side != L.side]
        kinds = CARRIER_AIR.get(nat) or CARRIER_AIR["usa"]
        for s in L.ships:
            if s.air is None:
                continue
            for idx, ids in enumerate(kinds):
                aid = _latest(nat, game.year, ids)
                if aid is None or aid not in AIRCRAFT or s.air[idx] <= 0:
                    continue
                fires.squadrons.append(CarrierSquadron(fires._id(), L.side, nat, aid, L.sea, s, idx,
                                                       f"{AIRCRAFT[aid].name}s, {s.name.split(' (')[0]}"))
    prep = air.get("prep")
    if prep and prep[0] in AIRCRAFT and not any(q.side == L.side and q.atype == prep[0] for q in fires.squadrons):
        back = fires._rear_point(game, L.side)
        fires.squadrons.append(Squadron(fires._id(), L.side, nat, prep[0], back, prep[1] * 2,
                                        prep[2] or f"{AIRCRAFT[prep[0]].name} squadron"))


# ====================================================================== every turn, on the ground

def tick(game):
    L = of(game)
    if L is None or L.over or not detailed(game, L):
        return
    t = game.turn
    _fire_plan(game, L)
    _launch(game, L)
    if t % 5 == 2:
        _boats(game, L)
    if t % 30 == 11:
        _mirror(game, L)
        _beach_state(game, L)
        _beachhead(game, L)
        _talk(game, L)
    if t % 60 == 23:
        coast_guns(game, L)


# ---------------------------------------------------------------- the waves
def _launch(game, L):
    t = game.turn
    lod = _lod(game, L)
    run_in = int(lod * 1.15) + 12
    for s in L.serials:
        if s["state"] == "afloat":
            if t < s["due"] - run_in - 2 * (sum(s["units"].values()) + 1):
                continue
            if s["craft"] == "dd":
                if t >= s["due"] - 30:
                    _swim(game, L, s)
                continue
            _muster(game, L, s)
            if s["state"] != "forming":
                continue
        if s["state"] == "forming":
            if not s["queue"]:
                s["state"] = "inbound"
                continue
            if t >= s.get("next", 0):
                s["next"] = t + 2                     # (a boat every two seconds: they form line, not a heap)
                if _launch_one(game, L, s):
                    return
                if t > s["due"] + 300:
                    _carry_over(game, L, s)


def _lod(game, L) -> int:
    """How far out from the surf the boats form up: as far as there is open water inside the fight."""
    lane = L.lanes[len(L.lanes) // 2]
    m = game.map
    land = game.__dict__.get("landscape")
    p = game.player
    for D in range(MAX_LOD, 9, -10):
        x, y = xy(game, L, lane["lat"], lane["d_deep"] - D)
        if not m.in_bounds(x, y) or not m.in_bounds(*xy(game, L, lane["lat"], lane["d_deep"] - D - 8)):
            continue
        if m.water[x, y] < 2:
            continue
        if land is not None and land.frame is m and p is not None and \
                math.hypot(x - p.x, y - p.y) > land.radius - 14:
            continue
        return D
    return max(4, lane["d_deep"] - 4)


def _lane_score(lane, t):
    recent = sum(1 for d in lane["dead"] if d > t - 420)
    return ((3.0 if lane["inland"] >= 3 else 0.0) + (2.0 if lane["cleared"] is not None else 0.0) - 0.5 * recent
            - 1.5 * lane["wrecks"] - (2.0 if lane["sand"] >= 24 else 0.0))


def _hot(lane, t) -> bool:
    return sum(1 for d in lane["dead"] if d > t - 420) >= 5 and lane["inland"] < 3


def _jammed(lane) -> bool:
    return lane["sand"] >= 24 or lane["wrecks"] >= 3


def _muster(game, L, s, opening=False):
    """The control vessel looks at the beach and sends the wave in - to the lanes where the last one got
    ashore - or holds it at the line of departure."""
    t = game.turn
    loads = _loads(s)
    if not loads:
        s["state"] = "ashore"
        return
    lanes = L.lanes
    n = len(loads)
    k = max(1, min(len(lanes), n if s["craft"] in ("lcvp", "lvt") else (n + 1) // 2))
    planned = sorted({int((j + 0.5) * len(lanes) / k) for j in range(k)})
    chosen = planned
    vehicles = any(q["cargo"] for q in loads)
    if L.touched is not None and not opening:
        if len(game.actors) > 1000 and s["held"] < 6:
            return _hold(game, L, s, "the beach can take no more yet", 180)
        ranked = sorted(lanes, key=lambda l: (-_lane_score(l, t), abs(l["i"] - planned[0])))
        cool = [l for l in ranked if not _hot(l, t)]
        if not cool and s["held"] < 2:
            return _hold(game, L, s, "the beach is a killing ground", 300)
        if vehicles and s["held"] < 3 and all(_jammed(l) for l in lanes):
            return _hold(game, L, s, "there is no room on the sand for vehicles", 300)
        if vehicles:
            open_ = [l for l in (cool or ranked) if l["cleared"] is not None and not _jammed(l)]
            if not open_ and s["held"] < 2:
                return _hold(game, L, s, "no lane is cleared through the obstacles for vehicles", 240)
            ranked = open_ or cool or ranked
        else:
            ranked = cool or ranked
        best = _lane_score(ranked[0], t)
        if best > 0 or any(_hot(lanes[i], t) or _jammed(lanes[i]) for i in planned):
            good = [l for l in ranked if _lane_score(l, t) >= best - 1.5][:k]
            chosen = sorted(l["i"] for l in good)
    if chosen != planned:
        s["diverted"] = True
        L.note(game, "divert", serial=s["n"], to=[lanes[i]["name"] for i in chosen],
               planned=[lanes[i]["name"] for i in planned])
        _say(game, L, f"divert{s['n']}", ours=f"Wave {s['n']} is diverted to {_names(L, chosen)}.",
             theirs=None)
    s["lanes"] = chosen
    s["queue"] = loads
    s["state"] = "forming"
    s["due"] = max(s["due"], t + 2 * n + 6)
    L.note(game, "muster", serial=s["n"], name=s["name"], craft=s["craft"], boats=n, lanes=_names(L, chosen),
           units=dict(s["units"]))


def _hold(game, L, s, why, wait):
    s["held"] += 1
    s["due"] = game.turn + wait + 60
    for later in L.serials:
        if later is not s and later["state"] == "afloat" and later["n"] > s["n"] and later["due"] < s["due"]:
            later["due"] = s["due"] + 30 * (later["n"] - s["n"])       # (nothing overtakes it at the line)
    L.note(game, "hold", serial=s["n"], why=why)
    _say(game, L, f"hold{s['n']}.{s['held']}", ours=f"Wave {s['n']} ({s['name']}) is held offshore: {why}.",
         theirs="The boats are circling offshore. They are not coming in.")


def _names(L, idxs) -> str:
    ns = [L.lanes[i]["name"] for i in idxs]
    return ns[0] if len(ns) == 1 else ", ".join(ns[:-1]) + " and " + ns[-1]


def _carry_over(game, L, s):
    """No boats came back for these: they wait for the next wave that uses the same craft."""
    rest = s["queue"]
    s["queue"] = []
    s["state"] = "inbound"
    nxt = next((o for o in L.serials if o["n"] > s["n"] and o["state"] == "afloat" and o["craft"] == s["craft"]), None)
    moved = Counter()
    extra_carry = None
    sfcp_carry = False
    gaps_carry = False
    for q in rest:
        if q.get("extra"):
            extra_carry = extra_carry or q["extra"]
        if q.get("sfcp"):
            sfcp_carry = True
        if q.get("gaps"):
            gaps_carry = True
        for k in q["squads"] + q["cargo"]:
            moved[k] += 1
            s["units"][k] -= 1
    if nxt is not None:
        nxt["units"].update(moved)
        if extra_carry and not nxt.get("extra"):
            nxt["extra"] = extra_carry
        if sfcp_carry:
            nxt["sfcp"] = True
        if gaps_carry:
            nxt["gaps"] = True
    else:
        L.reserve.update(moved)
        if extra_carry:
            L.__dict__.setdefault("extra_reserve", []).append(extra_carry)
    L.note(game, "short", serial=s["n"], left=dict(moved), boats_lost=sum(c["lost"] for c in L.craft.values()))
    _say(game, L, f"short{s['n']}", ours=f"Wave {s['n']} goes in short: not enough boats came back.", theirs=None)


def _afloat(game, L):
    return L.afloat


def on_frame(game):
    """The moving world has just taken the beach and its water onto the frame (streaming.ensure)."""
    L = of(game)
    if L is not None and not L.over:
        _mirror(game, L)
        sea = _sea_sector(game, L)
        if sea is not None:
            sea.units[L.side] = L.afloat


def _mirror(game, L):
    """The force afloat is counted in the sea sector off the beach, where a staff screen looks for it.  In the
    moving world that water is on the frame and is counted from what is on it: the force rides there as a wave
    that is never due (the boats take from it), so the count stays what is really in the ships."""
    sea = _sea_sector(game, L)
    if sea is None:
        return
    sea.units[L.side] = L.afloat
    land = game.__dict__.get("landscape")
    if land is not None and land.frame is game.map:
        ws = land.reserves.setdefault(L.sea, [])
        w = next((w for w in ws if w.get("afloat")), None)
        if w is None:
            ws.append(dict(side=L.side, units=L.afloat, edge=L.edge, turn=10 ** 9, landing=True, afloat=True))
        elif w["units"] is not L.afloat:
            w["units"] = L.afloat


def _launch_one(game, L, s) -> bool:
    """One boat of the serial onto the line of departure.  False: no boat free yet, or no room; try again."""
    from .ai import Order, Squad
    from .data.vehicles import VEHICLES
    from .entities import Vehicle
    from .spawn import facing_from_edge, make_squad, pick_nation, squad_kind_for, vehicle_spot
    q = s["queue"][0]
    pool = L.craft.get(q["kind"])
    _returns(game, L)
    if pool is None or pool["free"] <= 0:
        return False
    afloat = _afloat(game, L)
    # what is really still afloat of this boatload (a transport sunk took its share down with her)
    rem = dict(afloat)
    squads, cargo = [], []
    for k in q["squads"]:
        if rem.get(k, 0) > 0:
            squads.append(k)
            rem[k] -= 1
    for k in q["cargo"]:
        if rem.get(k, 0) > 0:
            cargo.append(k)
            rem[k] -= 1
    if not squads and not cargo and not q.get("extra"):
        s["queue"].pop(0)
        for k in q["squads"] + q["cargo"]:
            L.lost[k] += 1
        return True
    lane = L.lanes[s["lanes"][s["launched"] % len(s["lanes"])]]
    slot = s["launched"] // len(s["lanes"])
    lat = lane["lat"] + (0, -9, 9, -5, 5, -12, 12)[slot % 7]
    vid = CRAFT_VID[q["kind"]]
    vt = VEHICLES[vid]
    face = facing_from_edge(L.edge)
    lod = _lod(game, L)
    spot = None
    for back in (0, 8, 16, -8):
        x, y = xy(game, L, lat, lane["d_deep"] - lod - back)
        if game.map.in_bounds(x, y):
            spot = vehicle_spot(game, x, y, vt, 4, face)
            if spot is not None:
                break
    if spot is None:
        return False
    nat = s.get("nation") or pick_nation(game, L.side)
    s["nation"] = nat
    v = Vehicle(vid, L.side, nat, spot[0], spot[1], face)
    v.ai.update(serial=s["n"], lane=lane["i"], touch=lat, lc="hold", craft=q["kind"])
    if cargo:
        v.ai["cargo"] = list(cargo)
    if q.get("extra"):
        v.ai["extra"] = q["extra"]
    game.add_vehicle(v)
    first = None
    for k in squads:
        sq = make_squad(game, L.side, nat, squad_kind_for(game, L.side, nat, k), 0, 0, place_members=False)
        for a in sq.members:
            a.vehicle = v
            a.x, a.y = v.x, v.y
            v.passengers.append(a)
            game.actors.append(a)
        sq.order = Order("attack", obj=None, target=None, issued=game.turn)
        if q.get("gaps") and k == "eng":
            sq.rep["gap"] = lane["i"]
            sq.order = Order("hold", target=xy(game, L, lane["lat"], (lane["d_deep"] + lane["d_dry"]) // 2 + 4),
                             radius=7, issued=game.turn, src="staff")
        if q.get("sfcp") and first is None:
            _liaison(game, L, sq)
        if first is None:
            first = sq
            sq.vehicles.append(v)
    if q.get("extra") == "medical":
        first = first or _aid_party(game, L, v, nat)
    if first is None:
        first = Squad(L.side, nat, "boat", f"{vt.name} crew")
        first.no_count = True
        first.vehicles.append(v)
        game.squads.append(first)
    v.squad = first
    cmd = getattr(game, "command", None)
    if cmd is not None and game.__dict__.get("player") is not None:
        for sq in game.squads:
            if getattr(sq, "formation", None) is None and sq.side == L.side and sq.members:
                cmd.attach_squad(game, sq)
    for k in squads + cargo:
        afloat[k] -= 1
        if afloat[k] <= 0:
            del afloat[k]
    s["queue"].pop(0)
    s["launched"] += 1
    s["boats"].append(v)
    L.__dict__.setdefault("boats", []).append(v)
    pool["free"] -= 1
    return True


def _liaison(game, L, sq):
    """The naval shore fire control party: an officer of the ship's company with a radio on the ships' net."""
    from .command import has_radio
    man = next((a for a in sq.members if has_radio(a)), None) or sq.leader or (sq.members[0] if sq.members else None)
    if man is None:
        return
    give_radio(man)
    man.ai["sfcp"] = True
    L.sfcp_afloat = man.id


def give_radio(man) -> bool:
    """A set on the ships' net for the liaison: his kit makes room for it."""
    from .command import has_radio
    from .entities import Item
    if has_radio(man):
        return True
    tid = {"usa": "scr536", "germany": "feldfu"}.get(man.nation, "ws38")
    for _ in range(30):
        if man.add_item(Item(tid)) is not None:
            return True
        spare = [it for it in man.inv if it is not man.weapon and it.t.kind not in ("gun", "container", "armor")
                 and it.where not in ("hands", "head", "body")]
        if not spare:
            return False
        # (first what is not ammunition, biggest first; in the end his spare clips too)
        man.remove_item(max(spare, key=lambda it: (it.t.kind not in ("mag", "clip", "ammo"),
                                                   it.t.volume * max(1, it.count))))
    return has_radio(man)


def _aid_party(game, L, v, nat):
    from .ai import Order, Squad
    from .spawn import make_soldier
    sq = Squad(L.side, nat, "aid", "aid station")
    sq.no_count = True
    sq.arrived = True
    for role in ("surgeon", "medic", "medic"):
        a = make_soldier(game, nat, role, rank=11 if role == "surgeon" else None)
        a.squad = sq
        sq.members.append(a)
        a.vehicle = v
        a.x, a.y = v.x, v.y
        v.passengers.append(a)
        game.actors.append(a)
    sq.leader = sq.members[0]
    sq.initial = len(sq.members)
    sq.order = Order("hold", target=(v.x, v.y), radius=6)
    sq.vehicles.append(v)
    game.squads.append(sq)
    v.ai["aid_squad"] = sq.id
    return sq


def _swim(game, L, s):
    """The DD tanks: launched from their craft out at sea, swimming in under canvas screens.  In a sea they
    founder; the ones that don't crawl out of the surf ahead of the infantry."""
    from .ai import Order
    from .spawn import make_vehicle_squad, pick_nation
    from .weather import sea_state
    rng = game.rng
    afloat = _afloat(game, L)
    sea = max(float(L.plan.get("swell") or 0.0), sea_state(game))
    founder = max(0.04, min(0.93, 0.08 + 0.23 * sea))
    nat = pick_nation(game, L.side)
    lanes = L.lanes
    n = 0
    for q in _loads(s):
        unit = q["cargo"][0]
        if afloat.get(unit, 0) <= 0:
            continue
        afloat[unit] -= 1
        lane = lanes[(n * len(lanes)) // max(1, sum(s["units"].values())) % len(lanes)]
        n += 1
        if rng.random() < founder:
            s["founder"] += 1
            L.lost[unit] += 1
            continue
        x, y = xy(game, L, lane["lat"] + rng.randint(-6, 6), lane["d_deep"] + 3)
        sq = make_vehicle_squad(game, L.side, nat, unit, x, y, 1, edge=L.edge)
        if sq is None:
            s["founder"] += 1
            L.lost[unit] += 1
            continue
        sq.order = Order("attack", obj=None, target=None, issued=game.turn)
        for v in sq.vehicles:
            v.ai["dd"] = True
        s["vehicles"] += 1
        L.landed["vehicles"] += 1
    s["state"] = "ashore"
    s["touched"] = n
    L.note(game, "dd", serial=s["n"], launched=n, foundered=s["founder"], ashore=s["vehicles"], sea=round(sea, 1))
    if n:
        got = s["vehicles"]
        _say(game, L, f"dd{s['n']}",
             ours=(f"The swimming tanks: {n} launched, {s['founder']} gone down in the swell, {got} crawling "
                   f"out of the surf." if s["founder"] else f"The swimming tanks are coming ashore: {got} of them."),
             theirs=(f"Tanks! {got} of them coming up out of the sea itself!" if got else None))
        if got:
            from .commander import commander_update
            commander_update(game, L.side)


# ---------------------------------------------------------------- one boat
def craft_act(game, v) -> int:
    """A landing craft of the table (ai.vehicle_act): hold at the line of departure, run in on her lane, ground,
    drop the ramp, unload, back off the beach and go out for the next load."""
    from .vdamage import can_move
    L = of(game)
    st = v.ai
    if L is None:
        st.pop("serial", None)
        return 100
    m = game.map
    phase = st.get("lc", "run")
    sx, sy = SEAWARD[L.edge]
    ix, iy = -sx, -sy
    amphib = v.vt.water == "amphib"
    if phase == "hold":
        s = _serial(L, st.get("serial"))
        lane = L.lanes[st.get("lane", 0)]
        la, d = ld(game, L, v.x, v.y)
        due = s["due"] if s is not None else game.turn
        f = 0.031 * v.vt.speed                        # seconds a tile, for this kind of boat
        if game.turn < due - int((lane["d_deep"] - d) * f) - 8:
            # circling at the line of departure: stand out as far as it lies, and wait for the clock
            if d > lane["d_deep"] - _lod(game, L) and can_move(v) and \
                    game.turn < due - int((lane["d_deep"] - d + 2) * 2 * f) - 20:
                bx, by = v.x + sx * (max(v.size) // 2 + 2), v.y + sy * (max(v.size) // 2 + 2)
                if m.in_bounds(bx, by) and m.water[bx, by] >= 2:
                    c = game.try_move_vehicle(v, sx, sy, reverse=True)
                    if c is not None:
                        return c
            return 100
        st["lc"] = phase = "run"
    if phase == "run":
        here = int(m.water[v.x, v.y])
        if amphib:
            la, d = ld(game, L, v.x, v.y)
            lane = L.lanes[st.get("lane", 0)]
            if (here == 0 and (d >= lane["d_dry"] + 7 or v.stuck > 2)) or (here <= 1 and v.stuck > 6):
                return _beached(game, L, v)
        elif here <= 1 or v.stuck > 2:
            return _beached(game, L, v)
        if not can_move(v):
            v.stuck += 1                              # dead in the water: the ramp goes down where she lies
            if v.stuck > 20:
                return _beached(game, L, v)           # (out in deep water: over the side and swim for it)
            return 100
        if v.stuck > 40:
            return _beached(game, L, v)               # boxed in among the wrecks
        la, d = ld(game, L, v.x, v.y)
        err = st.get("touch", la) - la
        step = (1 if err > 1 else -1 if err < -1 else 0)
        lx, ly = (1, 0) if ix == 0 else (0, 1)
        tries = []
        if step:
            tries.append((ix + lx * step, iy + ly * step))
        tries += [(ix, iy), (ix + lx, iy + ly), (ix - lx, iy - ly)]
        ahead = max(v.size) // 2 + 1
        hog = T.ID["hedgehog"]
        for dx, dy in tries:
            x, y = v.x + dx * ahead, v.y + dy * ahead
            if not m.in_bounds(x, y):
                continue
            if m.t[x, y] == hog:
                if game.rng.random() < 0.15 * tide(game, L):
                    from .combat import hit_vehicle
                    hit_vehicle(game, v, 100, 40, x, y, None, "a beach obstacle", kind="ap", face=0)
                continue
            o = game.vehicle_at.get((x, y))
            if o is not None and o is not v:
                continue
            if m.water[x, y] >= 1 or (amphib and m.walk[x, y]):
                c = game.try_move_vehicle(v, dx, dy)
                if c is not None:
                    v.stuck = 0
                    return c
        v.stuck += 1                                  # aground or boxed in: the ramp goes down (at 3)
        return 100
    if phase == "beached":
        return _unload(game, L, v)
    if phase == "retract":
        if game.turn < st.get("retract_at", 0) or st.get("broached"):
            return 100
        if not can_move(v):
            return 100                                # she is going nowhere: a wreck in the surf
        if v.passengers:
            # nobody rides back out: the coxswain puts them over the ramp
            if any(p.is_player for p in v.passengers):
                game.msg("The coxswain: '" + _own_words(game, "Off my boat! I'm going back for the next wave.") + "'",
                         "shout")
            game.disembark_all(v)
            if v.passengers:
                return 100
        la, d = ld(game, L, v.x, v.y)
        lane = L.lanes[st.get("lane", 0)]
        x, y = v.x + sx * (max(v.size) // 2 + 2), v.y + sy * (max(v.size) // 2 + 2)
        land = game.__dict__.get("landscape")
        far = d <= lane["d_deep"] - 34 or not m.in_bounds(x, y) or \
            (land is not None and land.frame is m and game.player is not None and
             math.hypot(v.x - game.player.x, v.y - game.player.y) > land.radius - 8)
        if far:
            return _home(game, L, v)
        for dx, dy in ((sx, sy), (sx + (sy != 0), sy + (sx != 0)), (sx - (sy != 0), sy - (sx != 0))):
            bx, by = v.x + dx, v.y + dy
            if m.in_bounds(bx, by) and (m.water[bx, by] >= 1 or amphib):
                c = game.try_move_vehicle(v, dx, dy, reverse=True)
                if c is not None:
                    st["stall"] = 0
                    return c
        st["stall"] = st.get("stall", 0) + 1
        if st["stall"] > 120:
            st["broached"] = True                     # boxed in by wrecks: she stays
        return 100
    return 100


def _serial(L, n):
    return next((s for s in L.serials if s["n"] == n), None)


def _beached(game, L, v) -> int:
    st = v.ai
    st["lc"] = "beached"
    st["ramp"] = game.turn
    s = _serial(L, st.get("serial"))
    game.msg_near(v.x, v.y, "The ramp slams down!", "warn")
    game.emit_sound(v.x, v.y, 60, "ramp", "a landing craft ramp dropping", v.side, v)
    if L.touched is None:
        L.touched = game.turn
        L.note(game, "touchdown", serial=st.get("serial"))
        if L.lifted is None:
            _lift(game, L)
    men = len(v.passengers)
    if s is not None:
        s["touched"] += 1
        s["men"] += men
    L.landed["men"] += men
    L.landed["boats"] += 1
    la, d = ld(game, L, v.x, v.y)
    L.note(game, "ramp", serial=st.get("serial"), craft=st.get("craft"), lane=L.lanes[st.get("lane", 0)]["name"],
           lat=int(la), men=men, cargo=list(st.get("cargo") or ()))
    from .weather import sea_state
    if v.vt.water != "amphib" and game.rng.random() < 0.035 * max(float(L.plan.get("swell") or 0), sea_state(game)):
        st["broached"] = True
        game.msg_near(v.x, v.y, "The boat broaches in the surf and swings broadside to the beach.", "warn")
        L.note(game, "broach", serial=st.get("serial"))
    return _unload(game, L, v)


def _unload(game, L, v) -> int:
    st = v.ai
    game.disembark_all(v, automatic=True)
    if st.get("extra") and not st.get("extra_done"):
        st["extra_done"] = True
        _ashore_extra(game, L, v, st["extra"])
    cargo = st.get("cargo")
    if cargo:
        if game.turn >= st.get("roll", 0):
            st["roll"] = game.turn + 6
            if _roll_off(game, L, v, cargo[0]):
                cargo.pop(0)
                st["tries"] = 0
            else:
                st["tries"] = st.get("tries", 0) + 1
                if st["tries"] > 40:
                    # no way off the ramp: wrecks, obstacles, vehicles nose to tail.  She backs off with it.
                    L.note(game, "refused", serial=st.get("serial"), cargo=list(cargo))
                    _afloat(game, L).update(cargo)
                    L.reserve.update(cargo)
                    st["cargo"] = cargo = []
        if cargo:
            return 100
    if v.passengers and game.turn - st.get("ramp", 0) < 90:
        return 100
    if not v.passengers or game.turn - st.get("ramp", 0) >= 90:
        st["lc"] = "retract"
        st["retract_at"] = game.turn + 6
        for sq in [q for q in game.squads if v in q.vehicles and q.members]:
            sq.vehicles.remove(v)
    return 100


def _roll_off(game, L, v, unit) -> bool:
    """A tank down the ramp onto the beach.  False if there is nowhere for it to go."""
    from .ai import Order
    from .commander import commander_update
    from .spawn import make_vehicle_squad
    sx, sy = SEAWARD[L.edge]
    lane = L.lanes[v.ai.get("lane", 0)]
    bow = max(v.size) // 2 + 3
    x, y = v.x - sx * bow, v.y - sy * bow
    if unit == "atgun":
        x, y = xy(game, L, v.ai.get("touch", lane["lat"]), lane["d_dry"] + 4)   # manhandled above the tide line
    n0 = len(game.squads)
    if unit == "atgun":
        sq = make_vehicle_squad(game, L.side, v.nation, unit, x, y, 1, Order("hold", target=(x, y)), edge=L.edge)
    else:
        sq = make_vehicle_squad(game, L.side, v.nation, unit, x, y, 1, edge=L.edge)
        if sq is None and unit == "td":
            sq = make_vehicle_squad(game, L.side, v.nation, "tank", x, y, 1, edge=L.edge)
    if sq is None:
        del game.squads[n0:]
        return False
    if unit != "atgun":
        sq.order = Order("attack", obj=None, target=None, issued=game.turn)
    for nv in sq.vehicles:
        nv.ai["landed"] = game.turn
    cmd = getattr(game, "command", None)
    if cmd is not None and getattr(sq, "formation", None) is None:
        cmd.attach_squad(game, sq)
    s = _serial(L, v.ai.get("serial"))
    if s is not None:
        s["vehicles"] += 1
    L.landed["vehicles"] += 1
    L.landed[unit] += 1
    L.note(game, "rolloff", serial=v.ai.get("serial"), unit=unit, type=sq.vehicles[0].vt.name,
           lane=lane["name"])
    if unit != "atgun":
        commander_update(game, L.side)
    game.msg_near(v.x, v.y, f"A {sq.vehicles[0].vt.name} grinds down the ramp into the surf.", "info")
    return True


def _ashore_extra(game, L, v, what):
    """The aid station sets up above the tide line; the beach dump is where the lighter put it."""
    from .spawn import free_tile_near, rear_staff
    m = game.map
    lane = L.lanes[v.ai.get("lane", 0)]
    lat = v.ai.get("touch", lane["lat"])
    x, y = xy(game, L, lat, min(lane["d_top"] - 2, lane["d_dry"] + 8))
    pt = free_tile_near(game, x, y, 10)
    if pt is None:
        return
    x, y = pt
    if what == "medical":
        recs = getattr(m, "gen_positions", None)
        if recs is None:
            m.gen_positions = recs = []
        for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            xx, yy = x + dx, y + dy + 2
            if m.in_bounds(xx, yy) and m.walk[xx, yy] and not m.water[xx, yy]:
                m.set(xx, yy, "redcross")
        m.refresh()
        recs.append(dict(kind="aid", side=L.side, x=x, y=y, rect=(max(1, x - 4), max(1, y - 3), 9, 7),
                         name="the beach aid station", spots=[], no_staff=True))
        for sq in game.squads:
            if sq.id == v.ai.get("aid_squad"):
                sq.order.target = (x, y)
        L.aid = True
        L.note(game, "aid", lane=lane["name"])
        _say(game, L, "aid", ours=f"The battalion aid station is ashore on {lane['name']}.", theirs=None)
    elif what == "supply":
        from .entities import Item
        for k in range(4):
            p2 = free_tile_near(game, x + (k % 2) * 2 - 1, y + k // 2, 4)
            if p2 is not None:
                m.add_item(p2[0], p2[1], Item("ammo_crate"))
        if L.dump is None:
            rear_staff(game, L.side, v.nation, x, y, "quartermaster", "beach dump")
            L.dump = ld(game, L, x, y)
            m.labels.append(("Beach dump", x, y))
            _say(game, L, "dump", ours=f"A beach dump is ashore on {lane['name']}: ammunition above the tide line.",
                 theirs=None)
            _more_supply(game, L)
        L.landed["supply"] += 1
        L.note(game, "dump", lane=lane["name"])
        _beachhead(game, L)


def _more_supply(game, L):
    """Once there is a dump the lighters keep coming, as long as there are transports to load them from."""
    last = max(s["due"] for s in L.serials)
    n = max(s["n"] for s in L.serials)
    for k in range(1, 9):
        L.serials.append(dict(n=n + k, at=None, due=max(last, game.turn) + 600 * k, name="ammunition lighter",
                              craft="lcm", units=Counter(), extra="supply", gaps=False, sfcp=False, state="afloat",
                              queue=[], boats=[], lanes=[], held=0, launched=0, touched=0, men=0, vehicles=0, lost=0,
                              founder=0, diverted=False, go=0))


def _home(game, L, v) -> int:
    """Back at the line of departure: she goes out to the transports for the next load."""
    game.lift_vehicle(v)
    v.ai["home"] = game.turn
    v.dead = True
    v.x = v.y = -1
    if v.squad is not None and v in v.squad.vehicles:
        v.squad.vehicles.remove(v)
    pool = L.craft.get(v.ai.get("craft"))
    if pool is not None:
        pool["back"].append(game.turn + TURNAROUND)
    L.note(game, "home", serial=v.ai.get("serial"), craft=v.ai.get("craft"))
    return 100


def _returns(game, L):
    for pool in L.craft.values():
        if pool["back"]:
            ready = [t for t in pool["back"] if t <= game.turn]
            if ready:
                pool["back"] = [t for t in pool["back"] if t > game.turn]
                pool["free"] += len(ready)


def _boats(game, L):
    """Who made it and who did not."""
    m = game.map
    _returns(game, L)
    live = []
    for v in L.__dict__.get("boats", ()):
        if v.ai.get("home") or v.ai.get("counted"):
            continue
        stranded = not v.dead and v.ai.get("lc") == "retract" and \
            (v.ai.get("broached") or game.turn - v.ai.get("ramp", game.turn) > 480)
        if not v.dead and not stranded:
            live.append(v)
            continue
        v.ai["counted"] = True
        s = _serial(L, v.ai.get("serial"))
        if s is not None:
            s["lost"] += 1
        pool = L.craft.get(v.ai.get("craft"))
        if pool is not None:
            pool["lost"] += 1
            pool["total"] -= 1
        for k in v.ai.get("cargo") or ():
            L.lost[k] += 1
        L.landed["boats_lost"] += 1
        lane = L.lanes[v.ai.get("lane", 0)]
        wrecked = stranded
        if v.dead and v.x >= 0:
            # she burns and settles where she was hit: in the shallows a hulk the next wave must steer round
            for cx, cy in v.cells():
                if m.in_bounds(cx, cy) and int(m.water[cx, cy]) == 1:
                    m.set(cx, cy, "wreck")
                    wrecked = True
            if wrecked:
                m.refresh()
        if wrecked:
            lane["wrecks"] += 1
        L.note(game, "boat_lost", serial=v.ai.get("serial"), craft=v.ai.get("craft"), lane=lane["name"],
               ramped=bool(v.ai.get("ramp")), cargo=list(v.ai.get("cargo") or ()), wreck=wrecked,
               how="stranded" if stranded else "destroyed")
    L.boats = live
    for s in L.serials:
        if s["state"] == "inbound" and all(v.ai.get("ramp") or v.dead for v in s["boats"]):
            s["state"] = "ashore"
            L.note(game, "wave", serial=s["n"], name=s["name"], craft=s["craft"], boats=s["launched"],
                   touched=s["touched"], lost=s["lost"], men=s["men"], vehicles=s["vehicles"],
                   lanes=_names(L, s["lanes"]) if s["lanes"] else "", diverted=s["diverted"], held=s["held"])


# ---------------------------------------------------------------- the beach
def tide(game, L) -> float:
    """How bad the obstacles are for a boat: on a rising tide they go under, unseen, as the morning goes on."""
    if L.plan.get("tide") != "rising":
        return 1.0
    return 1.0 + min(1.5, max(0, game.turn - L.h_turn) / 3600.0)


def _beach_state(game, L):
    """Every half minute: who is on the sand, who is past it, who died where; the engineers' work on the lanes."""
    t = game.turn
    for l in L.lanes:
        l["sand"] = l["inland"] = 0
        l["dead"] = [d for d in l["dead"] if d > t - 900]
    seen = {}
    eng = Counter()
    span = L.w if L.edge in ("N", "S") else L.h
    for a in game.actors:
        if a.side != L.side or not a.alive or a.vehicle is not None:
            continue
        la, d = ld(game, L, a.x, a.y)
        if not 0 <= la < span:
            continue
        lane = lane_at(L, la)
        if d < lane["d_deep"] - 4:
            continue
        if d >= lane["d_top"] + 3:
            if not a.downed:
                lane["inland"] += 1
            continue
        seen[a.id] = lane["i"]
        if not a.downed:
            lane["sand"] += 1
            if a.role in ("engineer", "seabee") and a.suppression < 75 and \
                    lane["d_deep"] - 2 <= d <= lane["d_dry"] + 18:
                eng[lane["i"]] += 1
    alive = {a.id for a in game.actors if a.alive}
    for aid, li in L.roll.items():
        if aid not in seen and aid not in alive:
            L.lanes[li]["dead"].append(t)
    L.roll = seen
    for li, n in eng.items():
        lane = L.lanes[li]
        if lane["cleared"] is None:
            lane["work"] += n * 30
            if lane["work"] >= ENGINEER_WORK:
                _blow_gap(game, L, lane)
    _off_the_beach(game, L)
    # the gap teams go on to the next lane, or are released to the fight
    for sq in game.squads:
        li = sq.rep.get("gap") if sq.side == L.side else None
        if li is None:
            continue
        mine = [a for a in sq.members if a.active and not a.downed]
        if L.lanes[li]["cleared"] is None and len(mine) >= 2 and t - sq.order.issued < 1500:
            continue
        from .ai import Order
        nxt = [l for l in L.lanes if l["cleared"] is None and abs(l["i"] - li) == 1]
        if nxt and len(mine) >= 3 and not sq.rep.get("gap2") and any(a.vehicle is None for a in mine):
            l2 = nxt[0]
            sq.rep["gap"] = l2["i"]
            sq.rep["gap2"] = True
            sq.order = Order("hold", target=xy(game, L, l2["lat"], (l2["d_deep"] + l2["d_dry"]) // 2 + 4), radius=7,
                             issued=t, src="staff")
        elif any(a.vehicle is None for a in mine) or not mine:
            sq.rep.pop("gap", None)
            sq.order = Order("attack", obj=None, target=None, issued=t)
            from .commander import commander_update
            commander_update(game, L.side)


def _off_the_beach(game, L):
    """The beachmaster's rule: nobody stays in the surf.  A section that has been on the sand two minutes and
    is getting nowhere (no order that takes it inland, or an objective it cannot find a way to) is sent up to
    the nearest exit; once it is off the beach it is the company commander's again."""
    from .ai import Order
    from .commander import commander_update
    t = game.turn
    span = L.w if L.edge in ("N", "S") else L.h
    freed = False
    for sq in game.squads:
        if sq.side != L.side or not sq.members or sq.player_led or sq.rep.get("gap") is not None or \
                getattr(sq, "no_count", False) or sq.order.src == "player":
            continue
        a = sq.leader if sq.leader is not None and sq.leader.active else next((x for x in sq.members if x.active), None)
        if a is None or a.vehicle is not None or a.downed:
            continue
        la, d = ld(game, L, a.x, a.y)
        if not 0 <= la < span:
            continue
        lane = lane_at(L, la)
        off = sq.rep.get("off_beach")
        if off is not None:
            if d >= lane["d_top"] + 2 or t - off > 420:
                sq.rep.pop("off_beach", None)
                sq.rep.pop("on_beach", None)
                sq.order = Order("attack", obj=None, target=None, issued=t)
                freed = True
            continue
        if d < lane["d_deep"] - 4 or d >= lane["d_top"]:
            sq.rep.pop("on_beach", None)
            continue
        seen = sq.rep.get("on_beach")
        if seen is None or d >= seen[1] + 6:
            sq.rep["on_beach"] = (t, d)
            continue
        if t - seen[0] < 120 or t - sq.last_contact < 20:
            continue
        ex = min(L.exits, key=lambda e: abs(e - la)) if L.exits else lane["lat"]
        if abs(ex - la) > 70:
            ex = lane["lat"]
        tx, ty = xy(game, L, ex, lane["d_top"] + 4)
        if not game.map.in_bounds(tx, ty) or not game.map.walk[tx, ty]:
            tx, ty = xy(game, L, ex, lane["d_top"] - 2)
        sq.order = Order("move", target=(tx, ty), radius=5, issued=t, src="staff")
        sq.rep["off_beach"] = t
        L.landed["sent_off_beach"] += 1
        if game.player is not None and game.player.squad is sq:
            game.msg("A beachmaster, bawling over the surf: '" +
                     _own_words(game, "Get off the beach! Up to the exit - move!") + "'", "shout")
    if freed:
        commander_update(game, L.side)


def _blow_gap(game, L, lane):
    """The engineers' charges go: a lane through the obstacles wide enough for a tank lighter."""
    m = game.map
    hog = T.ID["hedgehog"]
    sx, sy = SEAWARD[L.edge]
    n = 0
    for la in range(lane["lat"] - LANE_W // 2 + 1, lane["lat"] + LANE_W // 2):
        for d in range(max(0, lane["d_deep"] - 3), lane["d_dry"] + 20):
            x, y = xy(game, L, la, d)
            if not m.in_bounds(x, y) or m.t[x, y] != hog:
                continue
            under = "shallow" if m.in_bounds(x + sx, y + sy) and m.water[x + sx, y + sy] >= 1 else "wet_sand"
            m.set(x, y, under)
            m.mines.pop((x, y), None)
            n += 1
            if n % 3 == 0:
                game.effect_explosion(x, y, 2)
    m.refresh()
    game.terrain_dirty = True
    lane["cleared"] = game.turn
    x, y = xy(game, L, lane["lat"], lane["d_dry"])
    game.emit_sound(x, y, 100, "explosion", "demolition charges going off along the obstacles", None, None)
    m.labels.append((f"Gap, {lane['name']}", x, y))
    L.note(game, "gap", lane=lane["name"], obstacles=n)
    _say(game, L, f"gap{lane['i']}", ours=f"The engineers blow a gap in the obstacles on {lane['name']}. The lane is open.",
         theirs="A string of explosions among the obstacles: their engineers are opening a lane.")


def _beachhead(game, L):
    """What comes over the beach.  Until a dump is ashore the ammunition is what was carried; after it, supply
    is as good as the transports that are still afloat."""
    st = game.strategic
    f = supply_factor(L)
    bh = st.__dict__.setdefault("beachhead", {})
    key = (L.side, L.sec[0], L.sec[1])
    bh[key] = f
    sup = getattr(st, "supply", None)
    if sup:
        sup[key] = f


def supply_factor(L) -> float:
    if L.dump is None:
        return 0.2
    aps = [s for s in L.ships if s.cls in ("ap", "lst")]
    if not aps:
        return 0.9
    live = sum(1 for s in aps if s.alive and not s.ai.get("withdrawn"))
    return 0.25 + 0.7 * live / len(aps)


def carried_ashore(game, side) -> bool:
    """Is this side's supply here what it brought in the boats (and no road's failure)?"""
    L = of(game)
    return L is not None and side == L.side and game.sector is not None and (game.sector.x, game.sector.y) == L.sec


def aid_pending(game, side) -> bool:
    """The landing's own aid station comes in a boat; nobody sets one up on the sand before the first wave."""
    L = of(game)
    return L is not None and side == L.side and not L.aid and not L.over and \
        game.sector is not None and (game.sector.x, game.sector.y) == L.sec


def from_the_sea(game, side) -> bool:
    """No lorries drive in off the sea: what this side gets on and behind the beach comes in boats."""
    L = of(game)
    return L is not None and side == L.side and not L.over and game.sector is not None and \
        abs(game.sector.x - L.sec[0]) + abs(game.sector.y - L.sec[1]) <= 3


def afloat_units(game, side) -> Counter:
    """The landing force still in the ships off the player's beach (for a staff screen: it is what will land)."""
    L = of(game)
    if L is None or side != L.side or game.sector is None or (game.sector.x, game.sector.y) != L.sec:
        return Counter()
    return Counter(_afloat(game, L))


# ====================================================================== the ships' guns

def _batteries(game, L):
    return [b for b in game.support.fires.batteries if getattr(b, "ship", None) is not None and b.side == L.side
            and not b.lost and b.ship in L.ships]


def ship_km(game, L, ship) -> float:
    """How far off the beach she lies."""
    from .skysea import SEC
    cx, cy = (L.sec[0] + 0.5) * SEC, (L.sec[1] + 0.5) * SEC
    return max(0.2, (math.hypot(ship.x - cx, ship.y - cy) - SEC / 2) * 0.1)


def _fire_plan(game, L):
    t = game.turn
    rng = game.rng
    if L.lifted is None:
        prep = L.plan.get("prep")
        if prep and t % 10 == 3:
            fires = game.support.fires
            for b in _batteries(game, L):
                if b.mission is not None or b.guns <= 0 or \
                        b.ammo <= b.ammo_max * (0.88 if b.bt.mm >= 280 else 0.92):
                    continue                          # (these are the last minutes of it: most was fired before)
                la, d, _k = L.targets[rng.randrange(len(L.targets))]
                x, y = xy(game, L, la + rng.gauss(0, prep["error"] * 0.5),
                          d + abs(rng.gauss(0, prep["error"])) + rng.uniform(0, prep["inland"]))
                x = max(1, min(game.map.w - 2, x))
                y = max(1, min(game.map.h - 2, y))
                fires.start(game, b, ("map", None, (x, y)), None, b.guns if b.bt.mm >= 280 else b.guns * 2,
                            rng.randint(4, 30), True)
                if b.mission is not None:
                    b.mission["prep"] = True
                    b.mission["bias"] = [0.0, 0.0]
                    L.landed["prep_rounds"] += b.mission["rounds"]
        if t >= L.h_turn + 150 or (not prep and t >= L.h_turn):
            _lift(game, L)
    elif t % 300 == 151:
        _opportunity(game, L)
    air = (L.plan.get("air") or {}).get("prep")
    if air and not L.air_done and t >= L.h_turn - 170:
        L.air_done = True
        _air_prep(game, L, air)


def _lift(game, L):
    """The first boats are touching down: the fire on the beach lifts and walks inland."""
    L.lifted = game.turn
    fires = game.support.fires
    rng = game.rng
    lifted = 0
    for b in _batteries(game, L):
        mi = b.mission
        if mi is None or not mi.get("prep"):
            continue
        lane = L.lanes[rng.randrange(len(L.lanes))]
        x, y = xy(game, L, lane["lat"], lane["d_top"] + 45 + rng.randint(0, 30))
        x = max(1, min(game.map.w - 2, x))
        y = max(1, min(game.map.h - 2, y))
        sec, pos = fires.map_address(game, (x, y))
        mi["target"] = ("sector", sec, pos)
        mi["rounds"] = min(mi["rounds"], b.guns)
        lifted += 1
    L.note(game, "lift", ships=lifted)
    if L.plan.get("prep"):
        _say(game, L, "lift", ours="The naval gunfire lifts off the beach and walks inland.",
             theirs="The shelling lifts off the forward positions and goes over, inland. They are coming now.")


def _opportunity(game, L):
    """A destroyer close in, firing over open sights at what she can see for herself from the sea."""
    rng = game.rng
    fires = game.support.fires
    ships = [b for b in _batteries(game, L) if b.mission is None and b.ammo > 20 and
             b.ship.cls in ("dd", "de", "cl") and ship_km(game, L, b.ship) < 4.0]
    if not ships or game.is_night():
        return
    brain = game.brains[L.side]
    cl = brain.clusters(radius=8, min_size=2, max_age=90)
    for c in cl[:4]:
        tx, ty = c[1], c[2]
        la, d = ld(game, L, tx, ty)
        lane = lane_at(L, la)
        if lane is None or d > lane["d_top"] + 45:
            continue                                  # (out of her sight behind the bluff)
        if _friends_near(game, L.side, tx, ty, DANGER_CLOSE):
            continue
        b = rng.choice(ships)
        fires.start(game, b, ("map", None, (tx, ty)), None, b.guns * 2, rng.randint(20, 60), True)
        if b.mission is not None:
            b.mission["bias"] = [rng.gauss(0, 4), rng.gauss(0, 4)]
            L.note(game, "opportunity", ship=b.name, rounds=b.mission["rounds"])
            _say(game, L, f"opp{game.turn // 600}",
                 ours=f"{b.name.split(' (')[0]} has closed the beach and is firing over open sights.", theirs=None)
        return


def _friends_near(game, side, x, y, r) -> bool:
    return any(a.alive and abs(a.x - x) <= r and abs(a.y - y) <= r for a in game.near(x, y, r, side))


def liaison(game, L, caller):
    """The shore fire control party a caller can pass a request through: himself; one within a shout; or, over
    the battalion net, the one that is ashore - as long as the liaison's own set is working."""
    if caller is None or not hasattr(caller, "ai"):
        return None
    from .command import has_radio
    from .intelligence import radio_link
    if caller.ai.get("sfcp"):
        return caller if radio_link(game, caller) else None
    for a in game.near(caller.x, caller.y, 10, caller.side):
        if a.ai.get("sfcp") and a.active and not a.downed and a.vehicle is None and radio_link(game, a):
            return a
    man = liaison_ashore(game, L)
    if man is not None and man.active and has_radio(caller) and radio_link(game, man):
        return man
    return None


def screen_call(game, side, x, y, caller, cands):
    """Who may answer a call for fire (fires.Fires.call).  The ships answer only a naval shore fire control
    party, ashore with a working radio - and not when the target is in among their own men."""
    L = of(game)
    if L is None or caller is None or not any(getattr(b, "ship", None) is not None for b in cands):
        return cands
    ships = [b for b in cands if getattr(b, "ship", None) is not None]
    rest = [b for b in cands if getattr(b, "ship", None) is None]
    player = getattr(caller, "is_player", False)
    if hasattr(caller, "ai") and liaison(game, L, caller) is None:
        if player and not rest:
            game.msg("No naval fire control party within call: the ships are not on a rifle company's net.", "radio")
        return rest
    if _friends_near(game, side, x, y, DANGER_CLOSE):
        heavy = [b for b in ships if b.ship.cls in ("bb", "ca")]
        ships = [b for b in ships if b not in heavy and game.rng.random() < 0.5]
        L.note(game, "refused", why="danger close")
        if player and not ships and not rest:
            game.msg("Radio: '" + _own_words(game, "Negative. That is inside our own troops. Will not fire.") + "'",
                     "radio")
    return rest + ships


def liaison_ashore(game, L):
    """The shore fire control party, if it is ashore and alive."""
    if L.sfcp is None:
        return None
    return next((a for a in game.actors if a.id == L.sfcp and a.alive and not a.downed), None)


def barrage_kinds(game, side, kinds, x, y):
    """A planned concentration asked of the guns by a commander ashore (fires.Fires.barrage): the ships are in
    it only if their liaison is ashore to pass it, and the target is clear of their own men."""
    L = of(game)
    if L is None or side != L.side or "naval" not in kinds or L.over:
        return kinds
    if liaison_ashore(game, L) is None or _friends_near(game, side, x, y, DANGER_CLOSE):
        return tuple(k for k in kinds if k != "naval") or ("none",)
    return kinds


def after_call(game, b, caller):
    """A naval mission goes by voice to the liaison, by key to the ship, to her plot and to her guns: it takes
    longer than the mortars - and once in a while the first salvo is short, toward the sea and your own men."""
    L = of(game)
    if L is None or getattr(b, "ship", None) is None or b.mission is None or caller is None:
        return
    rng = game.rng
    m = b.mission
    m["start"] += rng.randint(50, 140)
    m["naval_call"] = True
    L.landed["calls"] += 1
    short = rng.random() < 0.12
    if short:
        sx, sy = SEAWARD[L.edge]
        k = rng.uniform(18, 40)
        m["bias"] = [sx * k + rng.gauss(0, 3), sy * k + rng.gauss(0, 3)]
    L.note(game, "call", ship=b.name, rounds=m["rounds"], caller=getattr(caller, "name", None), short=short)


# ---------------------------------------------------------------- the coast guns and the ships
def coast_guns(game, L, chance=0.5):
    """The defender's batteries that can reach fire on the ships standing off; the ships answer."""
    rng = game.rng
    fires = game.support.fires
    ships = [s for s in L.ships if s.alive and not s.ai.get("withdrawn")]
    if not ships:
        return
    enemy = other_side(L.side)
    for b in fires.batteries:
        if b.side != enemy or b.kind != "gun" or b.lost or b.guns <= 0 or b.ammo < 8 or b.mission is not None:
            continue
        if game.turn < b.__dict__.get("_coast_next", 0):
            continue
        back = fires.km(game, b, L.sec, None)
        inr = [s for s in ships if back + ship_km(game, L, s) <= b.range_km]
        if not inr:
            continue
        b._coast_next = game.turn + rng.randint(420, 900)
        if rng.random() > chance:
            continue
        s = min(inr, key=lambda s: ship_km(game, L, s)) if rng.random() < 0.6 else rng.choice(inr)
        n = min(b.ammo, b.guns * 3)
        b.ammo -= n
        b.fired += n
        km = back + ship_km(game, L, s)
        p = 0.035 * {"bb": 2.0, "ca": 1.6, "cl": 1.5, "cv": 2.0, "cve": 1.7, "ap": 1.7, "lst": 1.5}.get(s.cls, 1.0) / \
            (1 + km / 4)
        hits = sum(rng.random() < p for _ in range(n))
        L.note(game, "coast", battery=b.name, ship=s.name, rounds=n, hits=hits)
        if detailed(game, L) and game.map is not None:
            fires._distant_report(game, b, n)
        for _ in range(hits):
            ship_hit(game, L, s, b.bt.power * 0.9, f"a {b.bt.cal} shell from the shore")
        if hits:
            _say(game, L, f"hit{s.id}.{game.turn // 300}",
                 ours=f"{s.name.split(' (')[0]} is hit by a shore battery.",
                 theirs=f"Our coast guns are hitting a {_cls(s)} offshore.")
        _answer(game, L, b)


def _cls(s):
    from .data.ships import CLASS_NAME
    return CLASS_NAME.get(s.cls, "ship")


def _answer(game, L, b):
    """Counter-battery: a ship that is free and in reach takes the gun that fired on the fleet."""
    fires = game.support.fires
    rng = game.rng
    back = fires.km(game, b, L.sec, None)
    free = [sb for sb in _batteries(game, L) if sb.mission is None and sb.ammo > sb.ammo_max * 0.25 and sb.guns > 0
            and back + ship_km(game, L, sb.ship) <= sb.range_km]
    if not free:
        return
    sb = max(free, key=lambda q: (q.bt.power, q.ammo))
    fires.start(game, sb, ("sector", b.sec, b.pos), None, sb.guns * (1 if sb.bt.mm >= 280 else 3),
                rng.randint(60, 180), True)
    if sb.mission is not None:
        sb.mission["cb_target"] = b.id
        L.landed["counter_battery"] += 1
        L.note(game, "counter_battery", ship=sb.name, at=b.name, rounds=sb.mission["rounds"])


def ship_hit(game, L, s, dmg, what):
    """A hit on one of the landing's ships, from the shore or the air - by the sea war's own rules when it
    is running, and by the same arithmetic when it is not."""
    ss = game.__dict__.get("skysea")
    rng = game.rng
    if ss is not None and s in ss.ships:
        ss._ship_hit(s, dmg, dmg * 0.1, what, fire=rng.random() < 0.12)
        if s.hp <= 0 and not s.sunk:
            ss._sink(s)
    else:
        k = 0.3 if "shell" in what else 0.6
        s.hp -= dmg * k
        if rng.random() < 0.08 and s.st["main"]:
            s.turret_out = min(s.st["main"][1] - 1, s.turret_out + 1)
        if s.air is not None and rng.random() < 0.4:
            s.air = [max(0, a - rng.randint(1, 4)) for a in s.air]
        if s.hp <= 0:
            s.sunk = True
    _ship_state(game, L, s)


def _ship_state(game, L, s):
    prev = s.ai.get("noted")
    if prev == "sunk" or (prev == "withdrawn" and not s.sunk):
        return
    if s.sunk:
        s.ai["noted"] = "sunk"
    elif s.hp < 0.4 * s.st["hp"] and not s.player:
        s.ai["withdrawn"] = True
        s.ai["noted"] = "withdrawn"
    else:
        return
    how = s.ai["noted"]
    st = game.strategic
    lost_units = Counter()
    if s.cls in ("ap", "lst"):
        # the battalions still in her go with her (or back to England with her)
        others = [o for o in L.ships if o.cls in ("ap", "lst") and o is not s and o.alive and not o.ai.get("withdrawn")]
        share = 1.0 / (len(others) + 1)
        afloat = _afloat(game, L)
        for k, n in list(afloat.items()):
            take = int(n * share + 0.5) if how == "sunk" else int(n * share * 0.5)
            if take > 0:
                afloat[k] -= take
                lost_units[k] += take
                if afloat[k] <= 0:
                    del afloat[k]
        L.lost.update(lost_units)
    if s.air is not None:
        s.air = [0 for _ in s.air]
    name = s.name.split(" (")[0]
    words = (f"{name} is sinking off the beach." if how == "sunk" else
             f"{name} is on fire and hauling off the gun line. Her guns are out of it.")
    if lost_units:
        words += f" The {sum(lost_units.values())} units still in her are lost to the landing."
    st.news.append(words)
    L.note(game, "ship_lost", ship=s.name, how=how, units=dict(lost_units))
    _say(game, L, f"ship{s.id}", ours=words,
         theirs=f"A {_cls(s)} offshore is {'going down' if how == 'sunk' else 'burning and turning away'}!")
    _beachhead(game, L)


# ---------------------------------------------------------------- the air
def _air_prep(game, L, air):
    """The bombing before H-hour, by the aircraft the plan names, from where they really are."""
    from .data.vehicles import AIRCRAFT
    at = AIRCRAFT.get(air[0])
    if at is None:
        return
    lane = L.lanes[len(L.lanes) // 2]
    m = game.map
    x, y = xy(game, L, lane["lat"], lane["d_top"] + air[3])
    x, y = max(3, min(m.w - 4, x)), max(3, min(m.h - 4, y))
    ok = game.support.launch_sortie(L.side, target=(x, y), roles=(at.role,), quiet=True)
    L.note(game, "air_prep", type=at.name, ok=bool(ok), inland=air[3])
    if ok:
        _say(game, L, "airprep", ours=f"{at.name}s overhead, going in to bomb the defences.",
             theirs="Bombers overhead. Take cover!")


def sortie_gate(game, side) -> bool:
    """May this side's next sortie come over the beach (support.Support.update)?  Air superiority over the
    fleet and the beach decides: the other side's fighters turn it back or shoot it down, or it goes for the
    ships instead of the sand."""
    L = of(game)
    if L is None or L.over:
        return True
    fires = game.support.fires
    rng = game.rng
    if side == L.side:
        return True
    raid = fires.squadron_for(game, side, None, game.is_night())
    if raid is None:
        return True
    cover = [q for q in fires.squadrons if q.side == L.side and q.at.role in ("fighter", "fighterbomber")
             and q.ready(game.turn) > 0]
    if cover:
        q = max(cover, key=lambda q: q.planes)
        if rng.random() < min(0.85, 0.2 + 0.04 * q.planes):
            raid.planes = max(0, raid.planes - 1)
            raid.lost += 1
            raid.ready_at = game.turn + 1800
            if rng.random() < 0.3:
                q.planes = max(0, q.planes - 1)
                q.lost += 1
            L.note(game, "intercept", raid=raid.name, cover=q.name)
            _say(game, L, f"cap{game.turn // 300}",
                 ours="High up, fighters turn a raid back short of the beach. One falls burning.",
                 theirs="Our aircraft are turned back by the fighters over the fleet.")
            return False
    ships = [s for s in L.ships if s.alive and not s.ai.get("withdrawn")]
    if ships and rng.random() < 0.5:
        s = rng.choice(ships)
        n = max(1, min(3, raid.ready(game.turn)))
        at = raid.at
        power = max([b[0] for b in at.bombs] or [120])
        hits = down = 0
        for _ in range(n):
            if rng.random() < min(0.6, 0.012 * s.st["aa"][0]):
                raid.planes = max(0, raid.planes - 1)
                raid.lost += 1
                down += 1
            elif rng.random() < 0.3:
                hits += 1
                ship_hit(game, L, s, power * 0.8, f"a bomb from a {at.name}")
        raid.sorties += 1
        raid.ready_at = game.turn + 3600
        L.note(game, "air_raid", ship=s.name, planes=n, hits=hits, shot_down=down, type=at.name)
        _say(game, L, f"raid{game.turn // 300}",
             ours=f"Aircraft over the ships! {s.name.split(' (')[0]} is firing everything she has"
                  f"{' - and is hit' if hits else ''}.",
             theirs=f"Our {at.name}s are going for the ships offshore.")
        return False
    return True


# ====================================================================== from a ship or a cockpit: the war map's grain

def strategic_tick(game):
    """Every strategic tick (fires.Fires.strategic_tick).  With the beach on your map only the ships' own
    business is done here; otherwise the whole table runs on the war map's counters."""
    L = of(game)
    if L is None or L.over:
        return
    for s in L.ships:
        _ship_state(game, L, s)
    _mirror(game, L)
    st = game.strategic
    beach = _beach_sector(game, L)
    if beach is None:
        return
    enemy = other_side(L.side)
    if L.touched is not None and beach.control == L.side and not beach.units[enemy] and \
            all(s["state"] == "ashore" for s in L.serials if s["at"] is not None):
        _close(game, L)
        return
    if detailed(game, L):
        return
    rng = game.rng
    afloat = _afloat(game, L)
    t = game.turn
    # the waves, as counters
    for s in L.serials:
        if s["state"] != "afloat" or t < s["due"]:
            continue
        s["state"] = "ashore"
        if L.touched is None:
            L.touched = L.lifted = t
        got = Counter()
        fort = getattr(beach, "fort", 1)
        hold = sum(beach.units[enemy].values())
        for k, n in s["units"].items():
            for _ in range(min(n, afloat.get(k, 0))):
                afloat[k] -= 1
                if s["craft"] == "dd":
                    lost = rng.random() < min(0.93, 0.08 + 0.23 * float(L.plan.get("swell") or 0))
                else:
                    lost = rng.random() < min(0.35, 0.02 * fort + 0.012 * hold)
                if lost:
                    L.lost[k] += 1
                    s["lost"] += 1
                    L.coarse_wrecks += 1
                else:
                    got[k] += 1
        for k in [k for k, n in afloat.items() if n <= 0]:
            del afloat[k]
        s["men"] = sum(n for k, n in got.items() if k not in VEHICLE_UNITS) * 10
        s["vehicles"] = sum(n for k, n in got.items() if k in VEHICLE_UNITS)
        L.landed["men"] += s["men"]
        L.landed["vehicles"] += s["vehicles"]
        if s["extra"] == "medical":
            L.aid = True
        if s["extra"] == "supply" and L.dump is None and L.lanes:
            mid = L.lanes[len(L.lanes) // 2]
            L.dump = (mid["lat"], mid["d_dry"] + 6)
            _more_supply(game, L)
        if got:
            land = game.__dict__.get("landscape")
            if land is not None and L.sec in getattr(st, "materialized", ()):
                # that ground is men, not counters: they come on over the sea edge like any wave
                land.reserves.setdefault(L.sec, []).append(dict(side=L.side, units=got, edge=L.edge,
                                                                turn=t + 30, landing=True))
            else:
                beach.units[L.side].update(got)
        L.note(game, "wave", serial=s["n"], name=s["name"], craft=s["craft"], coarse=True, landed=dict(got),
               lost=s["lost"], men=s["men"], vehicles=s["vehicles"])
        if s["at"] is not None:
            _say(game, L, f"cw{s['n']}",
                 ours=f"Signal from the control vessel: wave {s['n']} ({s['name']}) is on the beach"
                      + (f"; {s['lost']} boatload{'s' if s['lost'] > 1 else ''} lost." if s["lost"] else "."),
                 theirs=None)
    # the ships fire on the defences, by the same rounds they have
    for b in _batteries(game, L):
        if b.ammo <= b.ammo_max * 0.3 or not beach.units[enemy]:
            continue
        n = min(b.ammo - int(b.ammo_max * 0.3), b.guns * 4)
        if n <= 0:
            continue
        b.ammo -= n
        b.fired += n
        shell_beach(game, L, b.ship, n, b.bt.power, spread=14 if L.touched else 8)
    coast_guns(game, L, chance=0.35)
    _beachhead(game, L)


def shell_beach(game, L, ship, rounds, power, spread=10):
    """Rounds from a ship on the beach defences while the beach is counters: the defenders are worn down on
    the war map, and where the shells fell is remembered for when the ground is next walked."""
    st = game.strategic
    beach = _beach_sector(game, L)
    enemy = other_side(L.side)
    rng = game.rng
    if beach is not None and beach.units[enemy]:
        # (as good as the plan's gunnery: a bombardment that goes long over the bluffs kills few)
        err = (L.plan.get("prep") or {}).get("error", 14)
        st._attrit(beach.units[enemy], rounds * power / 20000.0 / (1 + err / 8.0), enemy)
        if rng.random() < 0.004 * rounds:
            beach.fort = max(0, getattr(beach, "fort", 0) - 1)
    span = L.w if L.edge in ("N", "S") else L.h
    for _ in range(min(rounds, 40)):
        if L.targets and rng.random() < 0.7:
            la, d, _k = L.targets[rng.randrange(len(L.targets))]
        else:
            lane = L.lanes[rng.randrange(len(L.lanes))]
            la, d = lane["lat"], lane["d_top"] + rng.randint(0, 20)
        L.scars.append((int(max(1, min(span - 2, la + rng.gauss(0, spread)))), int(d + rng.gauss(0, spread)),
                        power >= 600))
    del L.scars[:-400]
    L.landed["shells_ashore"] += rounds
    L.note(game, "salvo", ship=ship.name, rounds=rounds)


def salvo_ashore(game, ship, shore_sector, gun) -> bool:
    """A salvo from a ship of the war at sea at a shore target (skysea.SkySea.shore_salvo).  If the target is
    the landing beach it falls on that beach: True, and the sea war does nothing more about it."""
    L = of(game)
    if L is None or tuple(shore_sector) != L.sec:
        return False
    power = 280 * (gun[0] / 127.0) ** 1.33
    shell_beach(game, L, ship, gun[1], power)
    return True


def materialize(game):
    """Someone walks the beach again (skysea_exit.to_land): the shell holes and the wrecks the battle made
    while it was counters are put on the ground."""
    L = of(game)
    if L is None or not detailed(game, L) or not (L.scars or L.coarse_wrecks):
        return 0
    m = game.map
    n = 0
    for la, d, big in L.scars:
        x, y = xy(game, L, la, d)
        if not m.in_bounds(x, y) or m.water[x, y] or not m.walk[x, y] or T.FLOOR[m.t[x, y]]:
            continue
        m.set(x, y, "crater_big" if big else "crater")
        m.scorch[x, y] = 200
        n += 1
    rng = game.rng
    for _ in range(min(L.coarse_wrecks, 12)):
        lane = L.lanes[rng.randrange(len(L.lanes))]
        x, y = xy(game, L, lane["lat"] + rng.randint(-10, 10), lane["d_deep"] + rng.randint(2, 7))
        if m.in_bounds(x, y) and int(m.water[x, y]) == 1:
            m.set(x, y, "wreck")
            lane["wrecks"] += 1
            n += 1
    L.scars = []
    L.coarse_wrecks = 0
    m.refresh()
    game.terrain_dirty = True
    L.note(game, "materialize", marks=n)
    return n


def _close(game, L):
    """The beach is taken and the table is run: it is a port now, and the war goes on inland."""
    L.over = True
    st = game.strategic
    hold = st.__dict__.get("landing_hold")
    if hold and L.sea in hold:
        hold.discard(L.sea)
    L.note(game, "closed")


# ---------------------------------------------------------------- the sea and the air join it
def join_sea(ss, game):
    """You have put to sea off a landing (skysea_missions.put_to_sea): the bombardment force is there, the same
    ships, on their stations."""
    L = of(game)
    if L is None or L.over:
        return []
    from .skysea import SEC
    cx, cy = (L.sec[0] + 0.5) * SEC, (L.sec[1] + 0.5) * SEC
    if math.hypot(ss.cx * SEC + SEC / 2 - cx, ss.cy * SEC + SEC / 2 - cy) > 8 * SEC:
        return []
    added = []
    for s in L.ships:
        if s.alive and s not in ss.ships and s.side == game.player.side:
            ss.ships.append(s)
            added.append(s)
    for s in L.ships:
        if s.alive and s.side != game.player.side and s not in ss.ships:
            ss.ships.append(s)
    return added


def shore_target(ss, game, side):
    """The shore a bombardment mission is given off a landing: the landing beach."""
    L = of(game)
    if L is None or L.over or side != L.side:
        return None
    from .skysea import SEC
    b = _beach_sector(game, L)
    if b is None or not b.units[other_side(side)]:
        return None
    return ((b.x + 0.5) * SEC, (b.y + 0.5) * SEC, f"the defences of {L.plan.get('name', b.name)}", (b.x, b.y))


def enlist_ship(game, ship):
    """The player's own ship joins the bombardment force: her guns are a battery the shore can call."""
    L = of(game)
    if L is None or L.over or ship.side != L.side or ship in L.ships:
        return False
    gun = ship.st["main"] or ship.st["sec"]
    if gun and "shells" not in ship.ai:
        ship.ai["shells"] = ship.ai["shells_max"] = gun[1] * (25 if gun[0] >= 280 else 60 if gun[0] >= 150 else 150)
    ship.ai["landing"] = True
    L.ships.append(ship)
    game.support.fires.populate_fleet(game)
    return True


def sea_for(game, side):
    """The sea sector a ship of the landing's side puts to sea on: the water off its beach."""
    L = of(game)
    if L is None or L.over or side != L.side or L.sea is None:
        return None
    return _sea_sector(game, L)


def berth_ship(game, side, kind, rank):
    """A sailor sent to bombard the landing beach, who asked for no particular ship, serves in one of the
    landing's own: a destroyer close in for a junior man, a battleship for a senior one."""
    L = of(game)
    if L is None or L.over or side != L.side or kind != "bombard" or (game.setup or {}).get("ship"):
        return None
    ships = [s for s in L.ships if s.alive and s.st["main"] and not s.ai.get("withdrawn")]
    if not ships:
        return None
    big = [s for s in ships if s.cls in ("bb", "ca", "cl")]
    small = [s for s in ships if s.cls in ("dd", "de")]
    pool = big if rank >= 13 and big else small or ships
    return pool[0]


def follow_up(game, ship, kinds):
    """What a ship of the landing's force is given when her job is done (naval.after_action): the landing
    still needs her guns, or her flak over the anchorage."""
    L = of(game)
    if L is None or L.over or ship not in L.ships:
        return kinds
    beach = _beach_sector(game, L)
    if beach is not None and beach.units[other_side(L.side)] and ship.st["main"] and ship.ai.get("shells", 0) > 0:
        return ["bombard"]
    return ["cover"]


def air_target(game, side):
    """Close support flown for the landing's side goes over its beach, as long as the enemy holds it."""
    L = of(game)
    if L is None or L.over or side != L.side:
        return None
    b = _beach_sector(game, L)
    return b if b is not None and b.units[other_side(side)] else None


def sortie_out(game, ss, plane):
    """The aircraft you fly is one of a squadron's that exists (fires.py), if one flies the type: it is out
    while you are, and lost if you are."""
    if of(game) is None or game.__dict__.get("support") is None:
        return
    fires = game.support.fires
    q = next((q for q in fires.squadrons if q.side == plane.side and q.atype == plane.at_id and q.planes > 0), None)
    if q is not None:
        fires.sortie_out(game, q, 1)
        ss.mission["squadron"] = q.id


def sortie_back(game, ss, over):
    sid = (getattr(ss, "mission", None) or {}).get("squadron") if ss is not None else None
    if sid is None or game.__dict__.get("support") is None:
        return
    fires = game.support.fires
    q = next((q for q in fires.squadrons if q.id == sid), None)
    if q is None:
        return
    if isinstance(over, tuple) and over[0] == "landed":
        fires.plane_back(game, q)
    else:
        fires.plane_lost(game, q)


def ground_targets(ss, game, c, side, kind):
    """Close support over the landing beach (skysea_missions.launch_air): the targets are that beach's own guns
    and works, and its flak is its own anti-aircraft guns.  None if this is not the landing's ground."""
    L = of(game)
    if L is None or (c.x, c.y) != L.sec or kind not in ("attack", "dive"):
        return None
    from .skysea import SEC
    enemy = other_side(side)
    land = game.__dict__.get("landscape")
    cx, cy = (c.x + 0.5) * SEC, (c.y + 0.5) * SEC
    out = []
    real = []
    if land is not None:
        for v in land.vehicles.values():
            if v.dead or v.side != enemy or not (v.static or v.vt.vtype in ("tank", "td", "spg")):
                continue
            wx, wy = land.world_pos(v.x, v.y) if v.id in land.active_vehicles else (v.x, v.y)
            if (wx // land.w, wy // land.h) == L.sec:
                real.append((v, wx - L.sec[0] * land.w, wy - L.sec[1] * land.h))
    for v, lx, ly in real[:8]:
        out.append(dict(id=10_000 + len(ss.ground) + len(out), kind="artillery" if v.static else "tanks",
                        x=cx + (lx / L.w - 0.5) * SEC * 0.8, y=cy + (ly / L.h - 0.5) * SEC * 0.8,
                        hp=float(v.hp) * 2, side=enemy, name=f"{v.vt.name} at {c.name}", sector=(c.x, c.y), dead=False,
                        vehicle=v.id))
    if not out:
        for i, (la, d, k) in enumerate(L.targets[:4]):
            out.append(dict(id=10_000 + len(ss.ground) + i, kind="strongpoint", x=cx + (la / max(1, L.w) - 0.5) * 20,
                            y=cy + (d / max(1, L.h) - 0.5) * 20, hp=400.0, side=enemy,
                            name=f"{'strongpoint' if k == 'bunker' else k.replace('_', ' ')} at {c.name}",
                            sector=(c.x, c.y), dead=False, landing=(la, d)))
    ss.ground += out
    # its flak is the guns that are there
    aa = [v for v, _x, _y in real if v.vt.aa]
    mgs = sum(c.units[enemy].get(k, 0) for k in ("mg", "inf")) if not real else \
        sum(1 for v, _x, _y in real if v.vt.mgs)
    ss.flak = [f for f in ss.flak if math.hypot(f["x"] - cx, f["y"] - cy) > 1]
    ss.flak.append(dict(x=cx, y=cy, r=SEC * 0.7, heavy=4 * len(aa), light=3 * len(aa) + min(12, mgs), side=enemy,
                        landing=True, guns=[v.id for v in aa]))
    L.note(game, "air_targets", n=len(out), aa=len(aa), real=len(real))
    return out


def ground_killed(game, g2, src) -> bool:
    """A close-support aircraft has destroyed one of the beach's own guns (skysea.SkySea._ground_dead)."""
    L = of(game)
    vid = g2.get("vehicle")
    if L is None:
        return False
    if vid is None:
        # one of the beach's works, while the beach is counters: its garrison is worn down on the war map and
        # the bomb hole is remembered for the ground
        beach = _beach_sector(game, L)
        enemy = other_side(L.side)
        if beach is not None and beach.units[enemy]:
            game.strategic._attrit(beach.units[enemy], 1.5, enemy)
        if g2.get("landing"):
            L.scars.append((int(g2["landing"][0]), int(g2["landing"][1]), True))
        L.note(game, "air_kill", what=g2.get("name"), by=getattr(src, "name", None))
        return True
    land = game.__dict__.get("landscape")
    v = land.vehicles.get(vid) if land is not None else None
    if v is not None and not v.dead:
        v.dead = True
        v.hp = 0
        v.crew = 0
        v.abandoned = True
        ss = game.__dict__.get("skysea")
        if ss is not None:
            for f in ss.flak:
                if f.get("landing") and vid in f.get("guns", ()):
                    f["guns"].remove(vid)
                    f["heavy"] = 4 * len(f["guns"])
                    f["light"] = max(0, f["light"] - 3)
    L.note(game, "air_kill", what=g2.get("name"), by=getattr(src, "name", None))
    return True


# ====================================================================== what the player is told

def _say(game, L, key, ours=None, theirs=None):
    """Once each: to a man of the landing, or to a defender who can see the sea (a look-out, a field telephone)."""
    if key in L.said or game.__dict__.get("player") is None:
        return
    L.said[key] = game.turn
    p = game.player
    text = ours if p.side == L.side else theirs
    if text:
        game.msg(text, "radio" if p.side == L.side else "warn")


def _own_words(game, english, **fmt) -> str:
    """What a coxswain, a beachmaster, a look-out says, in your own army's words (the line tables; the English
    here is what he says if they have nothing)."""
    from .speechdir import said_in
    p = game.player
    return said_in(game, p.nation, p.side, english, **fmt) if p is not None else english.format(**fmt)


def _clock(game, turn) -> str:
    import datetime
    return (game.now() + datetime.timedelta(seconds=turn - game.turn)).strftime("%H:%M")


def _h(at) -> str:
    return "H-hour" if at == 0 else f"H{'+' if at > 0 else '-'}{abs(at)}"


def _load_words(s) -> str:
    names = {"inf": "rifle section", "mg": "machine-gun section", "mortar": "mortar section", "eng": "engineer team",
             "hq": "command group", "at": "anti-tank team", "sniper": "sniper team", "tank": "tank",
             "td": "tank destroyer", "atgun": "gun", "ht": "half-track"}
    parts = []
    for k in ("inf", "eng", "mg", "mortar", "at", "sniper", "hq", "tank", "td", "ht", "atgun"):
        n = s["units"].get(k, 0)
        if n:
            parts.append(f"{n} {names[k]}{'s' if n > 1 else ''}")
    if s.get("extra") == "medical":
        parts.append("surgeon and orderlies")
    if s.get("extra") == "supply":
        parts.append("ammunition")
    return ", ".join(parts)


def player_serial(game, L):
    p = game.__dict__.get("player")
    v = p.vehicle if p is not None else None
    if v is not None and v.ai.get("serial") is not None:
        return _serial(L, v.ai["serial"])
    return None


def player_lane(game, L):
    p = game.__dict__.get("player")
    if p is None:
        return None
    v = p.vehicle
    if v is not None and v.ai.get("lane") is not None:
        return L.lanes[v.ai["lane"]]
    la, _d = ld(game, L, p.x, p.y)
    span = L.w if L.edge in ("N", "S") else L.h
    return lane_at(L, la) if 0 <= la < span else None


def _exit_words(game, L, lane) -> str:
    if not L.exits or lane is None:
        return ""
    ex = min(L.exits, key=lambda e: abs(e - lane["lat"]))
    off = ex - lane["lat"]
    # (left and right as a man coming in from the sea has them)
    flip = L.edge in ("N", "E")
    yards = int(abs(off) * 2.2 / 10) * 10
    if yards < 30:
        return "The exit is the draw straight up from it."
    right = (off > 0) != flip
    return f"The exit is the draw {yards} yards to the {'right' if right else 'left'}."


def briefing(game) -> list[str]:
    """The landing, as it was told to the man who is going to be in it - or as it looks from the bluff."""
    L = of(game)
    p = game.__dict__.get("player")
    if L is None or p is None:
        return []
    out = [""]
    ships = [s for s in L.ships if s.st["main"]]
    if p.side != L.side:
        by = Counter(_cls(s) for s in L.ships)
        seen = ", ".join(f"{n} {k}{'s' if n > 1 else ''}" for k, n in by.items())
        out.append("What the look-outs report. " + (f"Ships off the beach since first light: {seen}. " if seen else "")
                   + "Landing craft are forming up beyond the surf. They will come in waves; nobody knows how many.")
        guns = [b for b in game.support.fires.batteries if b.side == p.side and b.kind == "gun" and not b.lost]
        if guns:
            out.append(f"Coast artillery in reach of the anchorage: {len(guns)} "
                       f"batter{'ies' if len(guns) > 1 else 'y'}. The ships will answer when it fires.")
        return out
    out.append(f"The landing table. {L.plan.get('name', 'The beach')}, H-hour {_clock(game, L.h_turn)}.")
    mine = player_serial(game, L)
    for s in L.serials:
        if s["at"] is None:
            continue
        boats = len(_loads(s))
        craft = (f"{boats} swimming" if s["craft"] == "dd" else
                 f"{boats} {CRAFT_NAME.get(s['craft'], 'boat')}{'s' if boats > 1 else ''}")
        out.append(f"  {_h(s['at']):7s} {s['name']}: {_load_words(s)} ({craft})"
                   + ("   <- your wave" if s is mine else ""))
    if L.reserve:
        out.append(f"  Floating reserve, not in the table: {sum(L.reserve.values())} rifle sections.")
    lane = player_lane(game, L)
    if lane is not None:
        out.append(f"Your beach is {lane['name']}. {_exit_words(game, L, lane)}")
    if p.__dict__.get("service") in ("navy", "air"):
        out.append("You are not in the boats: you are part of what gets them ashore.")
    prep = L.plan.get("prep")
    if ships:
        names = _and([s.name.split(" (")[0] for s in ships])
        if prep:
            out.append(f"The fire plan. {names} fire on the beach defences until the first boats touch down, "
                       f"then lift inland.")
        else:
            out.append(f"The fire plan. No bombardment: the landing is made by surprise. {names} stand off to "
                       f"fire when they are asked.")
        sf = next((s for s in L.serials if s["sfcp"]), None)
        if sf is not None:
            out.append(f"After that the ships fire only for the naval shore fire control party, which lands at "
                       f"{_h(sf['at'])}. Until it is ashore with its radio nobody on the beach can call them.")
    air = (L.plan.get("air") or {}).get("prep")
    if air:
        from .data.vehicles import AIRCRAFT
        out.append(f"Air. {air[1]} {AIRCRAFT[air[0]].name}s bomb the defences before H-hour."
                   + (" The rest is the carriers' own air groups." if (L.plan.get('air') or {}).get('base') == 'carrier'
                      else ""))
    out.append("Supply. What you carry is what you have until a beach dump is ashore.")
    return out


def _and(xs):
    xs = list(xs)
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def orders_line(game, text) -> str:
    """The orders line with the landing's clock on it: time to H-hour and to the next wave (by your watch, if
    you have one), your beach and its exit; for a defender, what his observers can see forming up."""
    L = of(game)
    p = game.__dict__.get("player")
    if L is None or L.over or p is None or not detailed(game, L):
        return text
    t = game.turn
    watch = p.has_tool("watch") is not None
    nxt = next((s for s in L.serials if s["state"] in ("afloat", "forming") and s["at"] is not None), None)
    if p.side != L.side:
        bits = []
        coming = [s for s in L.serials if s["state"] == "inbound" or (s["state"] == "forming" and s["boats"])]
        if coming:
            n = sum(1 for s in coming for v in s["boats"] if not v.dead and not v.ai.get("ramp"))
            if n:
                bits.append(f"{n} landing craft coming in")
        if nxt is not None and nxt["due"] - t < 420 and not game.is_night():
            mins = max(1, (nxt["due"] - t) // 60)
            bits.append(f"more boats forming up offshore, {'about ' + str(mins) + ' min' if watch else 'not long'} out")
        waves = sum(1 for s in L.serials if s["state"] == "ashore" and s["touched"])
        if waves:
            bits.append(f"{waves} wave{'s' if waves > 1 else ''} landed so far")
        return text + (" [Look-outs: " + "; ".join(bits) + ".]" if bits else "")
    bits = []
    lane = player_lane(game, L)
    if lane is not None and (p.vehicle is not None or lane["sand"] or t < L.h_turn + 1200):
        bits.append(f"{lane['name']}" + (", lane open" if lane["cleared"] is not None and lane["obstacles"] else ""))
        ex = _exit_words(game, L, lane)
        if ex and p.vehicle is None:
            bits.append("exit: " + ex.rstrip(".").replace("The exit is ", ""))
    if watch:
        d = L.h_turn - t
        bits.append(f"H-hour in {max(1, d // 60)} min" if d > 30 else f"H+{max(0, -d) // 60}")
    if nxt is not None:
        if watch:
            bits.append(f"next wave ({nxt['name']}) {_clock(game, nxt['due'])}" + (", held" if nxt["held"] else ""))
        elif nxt["due"] - t < 300:
            bits.append("the next wave is forming up offshore")
    return text + (" [" + "; ".join(bits) + ".]" if bits else "")


def sea_line(game) -> str:
    """For a man in one of the ships: how the landing he is firing for stands, as the signals have it."""
    L = of(game)
    p = game.__dict__.get("player")
    if L is None or L.over or p is None or p.side != L.side:
        return ""
    t = game.turn
    waves = sum(1 for s in L.serials if s["state"] == "ashore" and s["at"] is not None)
    nxt = next((s for s in L.serials if s["state"] == "afloat" and s["at"] is not None), None)
    d = L.h_turn - t
    bits = [f"H-hour in {max(1, d // 60)} min" if d > 30 else f"H+{max(0, -d) // 60}",
            f"{waves} wave{'s' if waves != 1 else ''} ashore", f"{sum(L.afloat.values())} units still in the transports"]
    if nxt is not None:
        bits.append(f"next wave {_clock(game, nxt['due'])}")
    return f" [{L.plan.get('name', 'The landing')}: " + "; ".join(bits) + ".]"


def _talk(game, L):
    """The things said once as the landing goes: H-hour, a wave seen coming, the liaison ashore."""
    t = game.turn
    p = game.__dict__.get("player")
    if p is None:
        return
    for s in L.serials:
        if s["state"] in ("forming", "inbound") and s["boats"] and s["craft"] != "dd" and \
                any(v.ai.get("lc") != "hold" for v in s["boats"]):
            n = len(s["boats"])
            what = {"lcvp": "landing craft", "lvt": "amphibian tractors", "lcm": "tank lighters",
                    "lct": "tank landing craft"}.get(s["craft"], "boats")
            _say(game, L, f"wave{s['n']}",
                 ours=None if player_serial(game, L) is s else f"Wave {s['n']} is going in: {s['name']}.",
                 theirs="Look-out: '" + _own_words(game, "{n} {what} in line, coming in on {where}!", n=n, what=what,
                                                   where=_names(L, s["lanes"])) + "'" if s["lanes"] else None)
    if t >= L.h_turn:
        _say(game, L, "hhour", ours="H-hour.", theirs=None)
    if L.sfcp is None:
        man = next((a for a in game.actors if a.ai.get("sfcp") and a.alive and a.vehicle is None), None)
        if man is not None:
            la, d = ld(game, L, man.x, man.y)
            lane = lane_at(L, max(0, min((L.w if L.edge in ("N", "S") else L.h) - 1, la)))
            if d >= lane["d_dry"]:
                L.sfcp = man.id
                L.note(game, "sfcp", lane=lane["name"])
                _say(game, L, "sfcp", ours=f"The naval shore fire control party is ashore on {lane['name']}. "
                                           f"The ships can be called through it.", theirs=None)
