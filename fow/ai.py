"""Squad, soldier, vehicle and commander AI.

Movement is decided by rolling downhill on a weighted sum of Dijkstra maps
(see brain.py).  Behaviour states only change the weights:

  advance        objective(covered) 1.0, exposure 3, cohesion
  bound          objective(covered) 1.0, exposure 6        (half the squad at a time)
  take cover     safety 1.0, objective 0.1
  assault        threat_dist 1.0, exposure 0.5
  flank          flank map 1.0, exposure 4
  keep range     |threat_dist - R| 1.0, exposure 2          (MGs, snipers, tanks)
  retreat        home 1.0, exposure 3
  rout           flee 1.0
  banzai         threat_dist 1.0
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .entities import Actor, Vehicle
    from .gamemap import Objective

import math

import numpy as np
import tcod

from . import actions as A
from . import maneuver as _maneuver
from . import native_movement as _native_mv
from . import tiles as T
from . import translate
from .brain import contact_kind
from .combat import aim_level, aim_time, estimate_hit, hit_vehicle, max_aim, vehicle_fire_main, vehicle_fire_mg
from .constants import BIG, other_side
from .strategic import DIRS as EDGE_VEC
from .data.items import ITEMS
from .data.nations import NATIONS
from .data.phrases import phrase
from .footprint import FACING_VEC
from .gamemap import octant
from .entities import riding
from .senses import update_actor_vision
from . import judgement as J
from .judgement import reload_sense as _reload_sense

UNIT = 4.0   # dijkstra units per tile (cost 2 * cardinal 2)


ROE_NAME = {"free": "fire at will", "return": "return fire only", "hold": "hold fire"}


class Order:
    __slots__ = ("kind", "target", "obj", "radius", "issued", "src", "roe", "until", "world_objective",
                 "mod", "drill")

    def __init__(self, kind: str, target=None, obj=None, radius=6, issued=0, src="ai", roe="free"):
        # attack, assault, defend, move, hold, retreat, follow, suppress, flank, ambush, dig,
        # mount, dismount, regroup
        self.kind = kind
        self.target = target
        self.obj = obj
        self.world_objective = None
        self.radius = radius
        self.issued = issued
        self.src = src            # "ai" (the side's plan) or "player" (your orders stand until changed)
        self.roe = roe            # free / return / hold
        self.until = None
        self.mod = {}             # the drill's weights (doctrine.py)
        self.drill = None

    def __setstate__(self, state):
        # saves from before orders had a source and rules of engagement
        slots = state[1] if isinstance(state, tuple) else state
        self.src = "ai"
        self.roe = "free"
        self.until = None
        self.mod = {}
        self.drill = None
        for k, v in (slots or {}).items():
            setattr(self, k, v)
        if not hasattr(self, "world_objective"):
            self.world_objective = None

    def describe(self, game) -> str:
        if self.drill:
            from .doctrine import DRILLS
            return DRILLS[self.drill]["label"]
        m = game.map
        if self.obj is not None and self.obj < len(m.objectives):
            name = m.objectives[self.obj].name
        else:
            name = "the marked position"
        return {"attack": f"Take {name}", "defend": f"Hold {name}", "move": f"Move to {name}",
                "hold": "Hold this position", "retreat": "Fall back", "follow": "Follow the leader",
                "assault": f"Assault {name}", "suppress": f"Suppress {name}", "flank": f"Flank {name}",
                "ambush": f"Ambush at {name}", "dig": "Dig in", "mount": "Mount up",
                "dismount": "Dismount", "regroup": "Regroup on the leader", "rally": "Rally on that point",
                "resupply": "Draw ammunition"}.get(self.kind, self.kind)


class Squad:
    _next = 1
    no_count: bool = False
    sally: dict[str, Any] | None = None
    fired_from: tuple[int, int] | None = None
    members: list[Actor]
    vehicles: list[Vehicle]
    leader: Actor | None
    order: Order
    positions_order: Order | None
    flank_target: tuple[int, int] | None
    home_edge: str | None

    def __init__(self, side: str, nation: str, kind: str, name: str = ""):
        self.id = Squad._next
        Squad._next += 1
        self.side = side
        self.nation = nation
        self.kind = kind
        self.name = name or f"squad {self.id}"
        self.members: list = []
        self.vehicles: list = []
        self.leader = None
        self.order = Order("hold")
        self.state = "idle"
        self.state_turn = 0
        self.last_contact = -999
        self.morale = 60.0
        self.initial = 0
        self.positions: dict = {}
        self.phase = 0
        self.flank_target = None
        self.home_edge = None
        self.player_led = False
        self.arrived = False
        self.embarked = None
        self.casualty_report = 0
        self.shouted = {}
        self.positions_order = None
        # command
        self.formation = None
        self.gone = False
        self.short = ""
        self.callsign = ""
        self.leader_grade = 3        # for crews with no individual leader on the map (tanks, guns)
        self.next_report = 0
        self.rep = {}                # what the unit last told its commander

    def add_morale(self, delta: float):
        """Apply a decaying event morale modifier that survives squad_update recomputation."""
        cur = float(self.rep.get("morale_mod", 0.0))
        self.rep["morale_mod"] = max(-25.0, min(25.0, cur + float(delta)))
        self.morale = max(0.0, min(100.0, self.morale + float(delta)))

    def active_members(self):
        return [m for m in self.members if m.active and m.vehicle is None]

    def strength(self) -> float:
        # (the wounded gone back to the aid post aren't in the line)
        # Detailed AI sleeping outside the circle is not a casualty.
        s = sum(1 for m in self.members if m.state == 'ok' and not m.downed and m.ai.get("to_aid") is None
                and m.ai.get("at_aid") is None)
        s += sum(4 for v in self.vehicles if not v.dead and not v.abandoned and v.crew > 0)
        return s

    def anchor(self):
        if self.leader is not None and self.leader.active:
            if self.leader.vehicle is not None:
                return self.leader.vehicle.pos
            return self.leader.pos
        act = self.active_members()
        if act:
            return (sum(m.x for m in act) // len(act), sum(m.y for m in act) // len(act))
        v = next((v for v in self.vehicles if v.active), None)
        if v is not None:
            return v.pos
        return None


# ====================================================================== movement helpers

def crowd_penalty(game, a, x, y, mates=None) -> float:
    """Discourage bunching up: one buddy is fine, a clump draws fire."""
    if mates is None:
        mates = _mates_near(game, a)
    n = sum(1 for mx, my in mates if abs(mx - x) <= 1 and abs(my - y) <= 1)
    return max(0, n - 1) * 1.2


def _mates_near(game, a):
    """Friends within two tiles (every step a man considers is within one of him)."""
    return [(o.x, o.y) for o in game.near(a.x, a.y, 2, a.side) if o is not a]


def best_step(game, a, maps, exposure_w=0.0, cohesion=None, spread=4, stay_bias=0.0,
              avoid_fire=True, crowd=True, keep_range=None, swap_cost=2 * UNIT):
    """Choose the neighbour (or stay) minimising the weighted desire.  Returns (dx,dy) or None."""
    m = game.map
    brain = game.brains[a.side]
    exp = brain.exposure if exposure_w else None
    rng = game.rng
    best = None
    best_score = None
    handled, step = _native_mv.choose(game, a, maps, exp, exposure_w, cohesion, spread, stay_bias,
                                      avoid_fire, None, keep_range, swap_cost, UNIT, crowd)
    if handled:
        return step
    mates = _mates_near(game, a) if crowd else None
    # (this runs for every man who moves, every second: locals, and .item() for single cells)
    mt, fire, mines = m.t, m.fire, m.mines
    walk_t, door_t, water_t = T.WALK, T.DOOR, T.WATER
    sa, va = game.soldier_at, game.vehicle_at
    w_, h_ = m.w, m.h
    side = a.side
    half = BIG // 2
    live = [(mp, w) for mp, w in maps if mp is not None and w != 0]
    kr = keep_range if keep_range is not None and keep_range[0] is not None else None
    ax, ay = a.x, a.y
    for dx in (-1, 0, 1):
        x = ax + dx
        if x < 0 or x >= w_:
            continue
        for dy in (-1, 0, 1):
            y = ay + dy
            if y < 0 or y >= h_:
                continue
            stay = dx == 0 and dy == 0
            s = 0.0
            if not stay:
                tid = mt.item(x, y)
                if not (walk_t[tid] or door_t[tid]):
                    continue
                if (x, y) in va:
                    continue
                o = sa.get((x, y))
                if o is not None:
                    if o.side != side or o.is_player or o.downed:
                        continue
                    s = swap_cost                     # (a mate there: you change places - A.move)
            ok = True
            for mp, w in live:
                v = mp.item(x, y)
                if v >= half:
                    ok = False
                    break
                s += w * v
            if not ok:
                continue
            if kr is not None:
                v = kr[0].item(x, y)
                if v < half:
                    s += kr[2] * abs(v - kr[1] * UNIT)
            if exp is not None:
                s += exposure_w * exp.item(x, y) * UNIT
            if cohesion is not None:
                d = max(abs(x - cohesion[0]), abs(y - cohesion[1]))
                if d > spread:
                    s += (d - spread) * UNIT * 1.5
            if mates:
                n = 0                             # (crowd_penalty, inline: this runs for every step considered)
                for mx, my in mates:
                    if -1 <= mx - x <= 1 and -1 <= my - y <= 1:
                        n += 1
                if n > 1:
                    s += (n - 1) * 1.2
            if avoid_fire and fire.item(x, y) > 0:
                s += 60
            if not stay:
                mn = mines.get((x, y))
                if mn is not None and side in mn.known:
                    s += 200
                if water_t[tid] >= 2:
                    s += 40
                # moving costs a little so units don't jitter
                s += 0.4
            else:
                s -= stay_bias
            s += rng.random() * 0.5
            if best_score is None or s < best_score:
                best_score = s
                best = (dx, dy)
    if best is None or best == (0, 0):
        return None
    return best


def do_step(game, a, step) -> int | None:
    if step is None:
        return None
    cost = A.move(game, a, step[0], step[1])
    return cost


def path_step(game, a, tx, ty, margin=10) -> int | None:
    """Follow a short A*-style path to (tx,ty) computed on a cropped window."""
    if (a.x, a.y) == (tx, ty):
        return None
    if a.z:
        from .floors import step_path
        c = step_path(game, a, tx, ty)
        if c is not None:
            return c
        # no way across this floor: the stairs are how the squad's business is reached
        return None
    m = game.map
    if not m.in_bounds(tx, ty):
        # A destination beyond the simulated frame (a reframe moved it out): head for the nearest point of it.
        tx, ty = min(max(tx, 0), m.w - 1), min(max(ty, 0), m.h - 1)
        if (a.x, a.y) == (tx, ty):
            return None
    ai = a.ai
    path = ai.get("path")
    goal = ai.get("path_goal")
    near_goal = goal is not None and max(abs(goal[0] - tx), abs(goal[1] - ty)) <= 1
    if path and (goal == (tx, ty) or near_goal) and ai.get("path_turn", -99) > game.turn - 15:
        if path and path[0] == (a.x, a.y):
            path.pop(0)
        if path:
            nx, ny = path[0]
            if max(abs(nx - a.x), abs(ny - a.y)) == 1:
                o = game.soldier_at.get((nx, ny))
                if o is None or (o.side == a.side and not o.is_player and not o.downed):
                    c = A.move(game, a, nx - a.x, ny - a.y)
                    if c is not None:
                        if (a.x, a.y) == (nx, ny):
                            path.pop(0)
                        return c
    # if a wide search just proved this goal unreachable, don't burn a fresh path2d every second
    pf = ai.get("path_fail")
    if margin < 30 and pf is not None and game.turn - pf[2] < 8 and max(abs(pf[0] - tx), abs(pf[1] - ty)) <= 2:
        return None
    m = game.map
    x0 = max(0, min(a.x, tx) - margin)
    x1 = min(m.w, max(a.x, tx) + margin + 1)
    y0 = max(0, min(a.y, ty) - margin)
    y1 = min(m.h, max(a.y, ty) + margin + 1)
    brain = game.brains[a.side]
    cost = brain.exp_cost[x0:x1, y0:y1].copy() if brain.exp_cost is not None else \
        np.maximum(1, T.COST[m.t[x0:x1, y0:y1]] // 50).astype(np.int32)
    # doors are passable
    doors = T.DOOR[m.t[x0:x1, y0:y1]] == 1
    cost[doors] = 3
    # other soldiers are soft obstacles (only those in the window: a spatial query, not the whole roster)
    reach = max(x1 - x0, y1 - y0)
    for o in game.near((x0 + x1) // 2, (y0 + y1) // 2, reach):
        if o is a:
            continue
        sx, sy = o.x, o.y
        if x0 <= sx < x1 and y0 <= sy < y1 and cost[sx - x0, sy - y0] > 0:
            cost[sx - x0, sy - y0] += 8
    # a vehicle's hull is not ground (the map of the going doesn't know where the lorries are parked: a man
    # sent through one walked into its side every second for as long as it stood there)
    for v in game.vehicles:
        if v.dead or not (x0 - 4 <= v.x < x1 + 4 and y0 - 4 <= v.y < y1 + 4):
            continue
        for vx, vy in v.cells():
            if x0 <= vx < x1 and y0 <= vy < y1:
                cost[vx - x0, vy - y0] = 0
    if cost[tx - x0, ty - y0] == 0:
        # target not walkable: go next to it
        cost[tx - x0, ty - y0] = 1
    from . import fastpath as _FP
    try:
        p = _FP.path2d(cost, (a.x - x0, a.y - y0), (tx - x0, ty - y0), cardinal=2, diagonal=3)
    except Exception:
        return None
    pts = [(px + x0, py + y0) for px, py in p]
    if len(pts) < 2:
        # no way inside the window - but the gap in the hedge may be further round than that: look wider
        # (now and then, not every second, for a man who is really shut in)
        if margin < 30:
            pf = ai.get("path_fail")
            if pf is None or game.turn - pf[2] >= 8 or max(abs(pf[0] - tx), abs(pf[1] - ty)) > 2:
                c = path_step(game, a, tx, ty, margin=30)
                if c is None:
                    ai["path_fail"] = (tx, ty, game.turn)
                return c
        return None
    ai["path"] = pts[1:]
    ai["path_goal"] = (tx, ty)
    ai["path_turn"] = game.turn
    nx, ny = pts[1]
    if (nx, ny) == (tx, ty) and not T.WALK[m.t[nx, ny]] and not T.DOOR[m.t[nx, ny]]:
        return None
    c = A.move(game, a, nx - a.x, ny - a.y)
    if c is not None and (a.x, a.y) == (nx, ny):
        ai["path"].pop(0)
    return c


def dist(a, b) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


def friends_in_line(game, a, tx, ty, cone=0.04, extra=12.0) -> bool:
    """True if a friendly soldier is inside the cone of fire short of (or just past) the target."""
    pos, acts = game.actor_array()
    if not acts:
        return False
    x0, y0 = a.x, a.y
    az = getattr(a, "z", 0) if hasattr(a, "body") else 0
    dx, dy = tx - x0, ty - y0
    L = math.hypot(dx, dy)
    if L < 0.5:
        return False
    renegade = bool(getattr(game, "renegade", False))
    index = game.__dict__.get("_native_near")
    if az == 0 and index is not None and hasattr(index, "friend_in_cone"):
        slot = game.__dict__.get("_arr_index", {}).get(a.id, -1) if hasattr(a, "body") else -1
        return bool(index.friend_in_cone(float(x0), float(y0), float(tx), float(ty),
                                         0 if a.side == "allies" else 1, int(slot),
                                         float(cone), float(extra), renegade))
    ux, uy = dx / L, dy / L
    rel = pos - np.array([x0, y0], np.float32)
    along = rel[:, 0] * ux + rel[:, 1] * uy
    perp = np.abs(rel[:, 0] * uy - rel[:, 1] * ux)
    idx = np.nonzero((along > 0.4) & (along < L + extra) & (perp < 1.1 + along * cone))[0]
    for k in idx:
        o = acts[k]
        if o is not a and o.side == a.side and o.alive and not (renegade and o.is_player):
            oz = getattr(o, "z", 0)
            if az < 0 and oz != az:
                continue                          # cellar fire never hits surface actors
            if az >= 0 and oz < 0:
                continue                          # surface/upstairs fire never hits cellar actors
            if az > 0 and oz == 0 and L > 8.0 and along[k] < 4.0:
                continue                          # firing down from an upper window clears men hugging the wall below
            return True
    return False


def safe_fire(game, a, tx, ty, target=None, area=False):
    """Fire only if no friend is in the way; otherwise shuffle sideways."""
    w = a.weapon
    cone = 0.04 if w is None or w.t.kind != "gun" else max(0.03, math.radians(w.t.disp * 2.5))
    if friends_in_line(game, a, tx, ty, cone=cone + (0.03 if area else 0)):
        brain = game.brains[a.side]
        st = best_step(game, a, [(brain.safety, 0.3)], exposure_w=0.5) if brain.safety is not None else None
        c = do_step(game, a, st)
        return c or 100
    if target is not None and not area and a.moved_turn >= game.turn:
        # he's moved this second: what he saw from where he was may not be there from here
        from .senses import los_clear
        if not los_clear(game, a.x, a.y, tx, ty):
            return 100
    return A.fire(game, a, tx, ty, target, area=area) or 100


# ====================================================================== targeting

def respects_red_cross(shooter, e) -> bool:
    """An unarmed medic wearing the armband: most armies held their fire.  The Japanese didn't, and
    on the Eastern Front neither side did."""
    if e.role not in ("medic", "surgeon") or not e.has_tool("brassard"):
        return False
    w = e.weapon
    if w is not None and w.t.kind == "gun":
        return False                              # a medic with a rifle in his hands is a rifleman
    if shooter.nation == "japan":
        return False
    east = {shooter.nation, e.nation}
    if "ussr" in east and east & {"germany", "finland", "hungary", "romania", "italy"}:
        return False
    return True


def threat_value(e, shooter, game=None) -> float:
    if getattr(e, "vt", None) is not None:
        return 5.0
    if e.state != "ok":
        return 0.0
    if respects_red_cross(shooter, e):
        return 0.05                               # not a target - though bullets don't read armbands
    if e.downed:
        return 0.15
    k = contact_kind(e)
    v = {"mg": 3.0, "hmg": 3.5, "sniper": 2.5, "officer": 2.2, "mortar": 1.4}.get(k, 1.0)
    if e.role in ("at_soldier",) and shooter.squad and shooter.squad.vehicles:
        v = 3.0
    if e.role == "radioman":
        v = 1.8
    if e.is_player:
        if game is not None:
            from .renown import threat
            v *= threat(game, e)
    return v


def can_hurt_vehicle(a, v) -> bool:
    w = a.weapon
    if w is None or w.t.kind != "gun":
        return False
    t = w.t
    if t.cat in ("at_launcher", "at_disposable"):
        return True
    if t.cat == "at_rifle":
        return min(v.vt.armor[1], v.vt.armor[2]) < t.pen + 5
    return bullets_hurt(a, v, t.pen, t.rng) > 0


def bullets_hurt(shooter, v, pen, rng) -> int:
    """Can bullets from here do this vehicle any harm?  Through the armour it's showing you, if they go
    through it (combat._hit_vehicle: bullets that get in under 25 mm); at the crew of an open-topped vehicle
    or a gun from anywhere but dead ahead; at the men riding on its hull; at a commander with his head out.
    Otherwise it's sparks off the plate and rounds you'll want later.
    2: they'll do real harm; 1: only to a head out of the hatch (worth it when there's nothing better); 0: none."""
    from .combat import vehicle_face
    vt = v.vt
    face = vehicle_face(v, shooter.x, shooter.y)
    d = math.hypot(v.x - shooter.x, v.y - shooter.y)
    if vt.open_top and getattr(shooter, "z", 0) > 0 and d <= shooter.z * 12:
        return 2                                  # plunging fire from upper windows into an open top
    if (vt.open_top or v.static) and (face != 0 or v.static):
        return 2
    if any(riding(r) and r.alive for r in v.passengers):
        return 2
    arm = vt.armor[min(face, 2)]
    eff = (pen or 0) * max(0.5, 1.0 - d / max(1.0, rng * 3.0))       # (it falls off with range)
    if arm < 25 and eff >= arm:
        return 2
    if not v.buttoned and not vt.open_top and not v.static and vt.vtype not in ("truck", "car", "lc") and d < 25:
        from .vdamage import hatch_user
        return 1 if hatch_user(v) is not None else 0                   # his head out of the hatch
    return 0


def mg_can_hurt(v, idxs, e) -> int:
    """A vehicle's machine gun (the first of idxs): men, soft things - and armour only if it's thin enough
    for these rounds on the side it's showing (bullets_hurt: 2 real harm, 1 a head out of a hatch, 0 none)."""
    vt = getattr(e, "vt", None)
    if vt is None:
        return 2 if e.active else 0
    if e.dead or e.abandoned:
        return 0
    mg = ITEMS[v.vt.mgs[idxs[0]]] if idxs and idxs[0] < len(v.vt.mgs) else None
    if mg is None:
        return 2 if _soft(e) else 0
    return bullets_hurt(v, e, mg.pen, mg.rng)


def choose_target(game, a, vis):
    w = a.weapon
    if w is None or w.t.kind != "gun":
        return None
    best = None
    best_s = 0.0
    t = game.turn
    foc = a.squad.__dict__.get("focus") if a.squad is not None else None
    if foc is not None and t - foc[1] > 8:
        foc = None
    fo = a.ai.get("fired_on")
    if fo is not None and t - fo[2] > 6:
        fo = None
    aim = a.aim_target
    from .judgement import target_sense
    sense = target_sense(a)                       # (a green man shoots at the nearest; an old hand at the gun)
    for e in vis:
        if getattr(e, "vt", None) is not None:
            if e.dead or e.abandoned or not can_hurt_vehicle(a, e):
                continue
            d = dist(a, e)
            if d > w.t.rng * 1.2:
                continue
            s = 6.0 / (1 + d / 20)
        else:
            if not e.alive or e.state != "ok":
                continue
            d = dist(a, e)
            if w.t.cat in ("at_launcher", "at_disposable"):
                # don't waste rockets on single riflemen unless close or in a building
                if d > 12 and not T.FLOOR[game.map.t[e.x, e.y]]:
                    continue
            if respects_red_cross(a, e) and (w.t.cat == "sniper" or d > 3):
                continue                          # a man picking his shot doesn't pick the medic
            p = estimate_hit(game, a, w, e)
            s = threat_value(e, a, game) ** sense * (0.2 + p) / (1 + d / 30)
            if e.is_player:
                from . import renown as _RN
                s *= 1.05 * _RN.threat(game, e)
            if aim is not None and aim == (e.x, e.y):
                s *= 1.35                         # he's in your sights already: the aim you've taken counts
            if foc is not None and foc[0] == e.id:
                s *= 1.4                          # the target your section leader called
            if fo is not None and max(abs(e.x - fo[0]), abs(e.y - fo[1])) <= 2:
                s *= 1.5                          # the man shooting at you
        if s > best_s:
            best_s = s
            best = e
    return best


def in_cover_from(game, a, ex, ey) -> float:
    m = game.map
    if a.z != 0:
        from . import floors as _FL
        fd = _FL.tile_at(m, a.x, a.y, a.z)
        if fd is None:
            return 0.0
        cov = float(fd.pos_cover)
        if fd.key in ("upper_window", "upper_window_broken", "loophole", "parapet"):
            cov = max(cov, 55.0 if fd.key != "loophole" else 75.0)
        return cov
    return max(m.cover_toward(a.x, a.y, ex, ey), float(m.pos_cover[a.x, a.y]))


def want_stance(game, a, engaged: bool, moving: bool, threat_close: bool) -> int:
    m = game.map
    pos = m.pos_cover[a.x, a.y]
    if m.water[a.x, a.y] >= 1:
        return 1
    if a.body.downed():
        return 2
    if not engaged:
        return 0 if moving else (1 if a.suppression > 5 or pos > 30 else 0)
    if pos >= 45:
        return 1 if not moving else 1
    if moving:
        return 2 if a.suppression > 55 else 1
    w = a.weapon
    if w is not None and w.t.kind == "gun" and w.t.cat in ("lmg", "hmg", "sniper", "mortar", "at_rifle"):
        return 2
    if threat_close:
        return 1
    # behind a window or tall cover, crouch to see out
    if T.FLOOR[m.t[a.x, a.y]]:
        return 1
    return 2


def fix_stance(game, a, s) -> int:
    if a.stance != s:
        return A.set_stance(game, a, s) or 0
    return 0


# ====================================================================== squad logic

def squad_update(game, sq: Squad):
    t = game.turn
    sq.members = [m for m in sq.members if m.alive and m.state == "ok"]
    sq.vehicles = [v for v in sq.vehicles if v.active or v.__dict__.get('_stream_dormant') and not v.dead]
    if not sq.members and not sq.vehicles:
        sq.gone = True
        return False
    # leader succession
    if sq.leader is None or (not sq.leader.active and not sq.leader.__dict__.get('_stream_dormant')) or \
            sq.leader not in sq.members or sq.leader.downed:
        cands = [m for m in sq.members if m.active and not m.downed]
        cands = [m for m in cands if not m.ai.get("relieved")] or cands      # (a man relieved of it stays relieved)
        if cands:
            new = max(cands, key=lambda m: (m.is_player and sq.player_led, m.command_grade, m.skill))
            old_leader = sq.leader
            if old_leader is not None and new is not old_leader and old_leader.is_player is False:
                if game.rng.random() < 0.7 and not new.is_player:
                    new.say(phrase(game.rng, new.nation, "follow_me"), t)
            sq.leader = new
            cmd = getattr(game, "command", None)
            if cmd is not None and new is not old_leader:
                cmd.on_leader_change(game, sq, old_leader, new)
        elif sq.leader is not None and sq.leader.alive and sq.leader.state != "ok":
            # He has put his hands up (or gone off the map) and there is nobody on his feet to take over: the
            # section has no leader, rather than one who is a prisoner.  (When a stunned man came round before
            # the next look, the squad was still being led from the enemy's cage.)
            sq.leader = None
    if sq.initial == 0:
        sq.initial = max(1, len(sq.members) + 4 * len(sq.vehicles))
    brain = game.brains[sq.side]
    # contact
    seen = False
    for m in sq.members:
        if m.visible and m.vis_turn >= t - 3:
            seen = True
            break
    for v in sq.vehicles:
        if v.visible and v.vis_turn >= t - 3:
            seen = True
    if not seen:
        # rounds cracking past: that's contact, whether or not anyone's seen who fired them
        for mm in sq.members:
            fo = mm.ai.get("fired_on")
            if fo is not None and t - fo[2] <= 3 and mm.active:
                seen = True
                sq.fired_from = (fo[0], fo[1], t)
                break
    if seen:
        sq.last_contact = t
    from .intent import update as update_intent
    update_intent(game, sq)
    # morale
    doc = NATIONS[sq.nation]["doctrine"]
    alive = sq.strength()
    cas = 1 - alive / max(1, sq.initial)
    act = [m for m in sq.members if m.active]
    avg_sup = sum(m.suppression for m in act) / max(1, len(act))
    avg_mor = sum(m.morale for m in act) / max(1, len(act)) if act else 50.0
    lead_bonus = J.lead_bonus(game, sq)           # (the man himself, and what the section thinks of him)
    mmod = float(sq.rep.get("morale_mod", 0.0))
    if abs(mmod) > 0.05:
        mmod *= 0.992
        sq.rep["morale_mod"] = mmod
    elif "morale_mod" in sq.rep:
        sq.rep.pop("morale_mod", None)
        mmod = 0.0
    mod = getattr(sq.order, "mod", None) or {}
    sq.morale = max(0.0, min(100.0, avg_mor - cas * 35 - avg_sup * 0.15 + lead_bonus + mmod + mod.get("morale", 0.0)))
    _o = sq.order
    if mod.get("volley") and sq.rep.get("volley_set") != _o.issued:
        sq.rep["volley_set"] = _o.issued
        _o.roe = "hold"
    if mod.get("decoy") and sq.rep.get("decoy_issued") != _o.issued:
        sq.rep["decoy_issued"] = _o.issued
        from .doctrine import decoys
        decoys(game, sq, _o.target or sq.anchor() or (game.player.x, game.player.y))
    if mod.get("initiative") and _o.target is not None and sq.rep.get("initiative_issued") != _o.issued:
        # Auftragstaktik: the leader is given the mission and the ground, and the way is his (intent.py)
        sq.rep["initiative_issued"] = _o.issued
        sq.rep["intent"] = dict(mission="seize", target=tuple(_o.target), freedom="free", risk="normal",
                                source="ai" if _o.src == "ai" else "player", issued=t, strength=sq.strength(),
                                next=t, completed=False)
    if mod.get("probe") and _o.kind in ("attack", "move", "assault"):
        frm = sq.rep.get("probe_from")
        if frm is None or frm[0] != _o.issued:
            frm = sq.rep["probe_from"] = (_o.issued, sq.anchor())
        if seen and t - _o.issued > 3 and frm[1] is not None:
            # it went to draw fire, and it has: back with what it found, by bounds, not on into the position
            back = Order("rally", target=tuple(frm[1]), radius=4, issued=t, src=_o.src, roe=_o.roe)
            back.mod = {"bounds": True, "smoke": True}
            sq.order = back
            sq.arrived = False
            sq.rep.pop("probe_from", None)
            sq.rep["initiative_note"] = "The probe drew fire; coming back with what it found."
            mod = back.mod
            lead = sq.leader
            if lead is not None and lead.active and not lead.is_player:
                lead.say(phrase(game.rng, lead.nation, "o_regroup"), t)
            p = game.player
            if p is not None and sq.side == p.side and (p.squad is sq or _o.src == "player"):
                game.msg(f"{sq.short or sq.name}: the probe has drawn fire. They are coming back.", "radio")
    # enemy tanks nearby with no AT weapon
    if brain.contacts:
        tanks = [c for c in brain.live_contacts(15, False) if c.kind == "tank"]
        anc = sq.anchor()
        if tanks and anc:
            near = [c for c in tanks if abs(c.x - anc[0]) + abs(c.y - anc[1]) < 25]
            if near and not any(m.weapon and m.weapon.t.cat in ("at_launcher", "at_disposable", "at_rifle")
                                for m in act):
                sq.morale -= 15
    # state machine
    old = sq.state
    o = sq.order
    kind = o.kind
    if kind == "ambush" and _ambush_sprung(game, sq):
        o.kind = kind = "defend" if o.obj is not None else "hold"
        o.roe = "free"
        sq.arrived = True
        lead = sq.leader if sq.leader is not None and sq.leader.active else None
        if (getattr(o, "mod", None) or {}).get("volley"):
            for mm in sq.members:
                mm.ai["volley"] = t + 8          # the Feuerüberfall: one heavy volley before he can answer
            if lead is not None:
                game.emit_sound(lead.x, lead.y, 70, "shout", "the fire ambush", sq.side, lead)
        if lead is not None:
            lead.say(phrase(game.rng, lead.nation, "ambush_fire"), t, 3)
            if lead.has_tool("whistle"):
                game.emit_sound(lead.x, lead.y, 60, "whistle", "a whistle blast", sq.side, lead)
    collapse = sq.morale < 5 and cas > 0.45 and not sq.player_led
    if mod.get("banzai") and sq.state not in ("rout",) and (
            o.src != "ai" or sq.state == "banzai" or t - sq.last_contact < 20):
        # (an officer who chooses it himself brings them up first: the charge starts when they've met the
        # enemy, not from the far side of the field)
        sq.state = "banzai"
    elif mod.get("watch"):
        sq.arrived = True
        sq.state = "hold"
    elif mod.get("infiltrate") and o.target is not None and t - sq.last_contact >= 4 and sq.state != "assault":
        sq.flank_target = o.target
        sq.state = "flank"
    elif mod.get("hold_on_arrival") and sq.arrived:
        sq.state = "hold"
    elif collapse and kind in ("suppress", "ambush", "flank", "dig", "mount", "regroup", "resupply"):
        if sq.state not in ("banzai", "rout"):          # roll once, don't flip every update
            sq.state = "banzai" if doc.get("banzai") and game.rng.random() < 0.7 else "rout"
    elif kind == "suppress":
        sq.state = "suppress"
    elif kind == "ambush":
        sq.state = "hold" if sq.arrived else "advance"
    elif kind in ("dig", "mount", "dismount"):
        sq.state = "hold"
        sq.arrived = True
    elif kind == "regroup":
        sq.state = "follow"
    elif kind == "resupply":
        sq.state = "resupply"
    elif kind == "flank" and o.target is not None:
        anc0 = sq.anchor()
        far = anc0 is None or max(abs(anc0[0] - o.target[0]), abs(anc0[1] - o.target[1])) > 7
        if far and sq.state != "assault":
            sq.flank_target = o.target
            sq.state = "flank"
        else:
            sq.state = "assault"
    elif sq.player_led and o.kind not in ("move", "attack", "assault", "retreat", "rally"):
        if o.kind == "hold":
            sq.state = "hold"
        elif o.kind == "defend":
            sq.state = "hold" if sq.arrived else "advance"
        else:
            sq.state = "engaged" if t - sq.last_contact < 6 else "follow"
    elif o.kind in ("retreat", "rally"):
        sq.state = "retreat" if not sq.arrived else "hold"
    elif sq.player_led and o.kind in ("move", "attack", "assault") and t - sq.last_contact >= 8:
        sq.state = "hold" if sq.arrived else "advance"
    elif sq.morale < 5 and cas > 0.45:
        if sq.state not in ("banzai", "rout"):
            sq.state = "banzai" if doc.get("banzai") and game.rng.random() < 0.7 else "rout"
    elif sq.morale < 18 and cas > 0.35 and o.kind not in ("defend",) and sq.state != "hold":
        sq.state = "retreat"
    elif t - sq.last_contact < 8:
        if sq.state not in ("assault", "flank", "banzai") or t - sq.state_turn > 40:
            sq.state = decide_engagement(game, sq)
    elif t - sq.last_contact < 30 and o.kind in ("attack", "move"):
        sq.state = "advance"
    else:
        if o.kind in ("attack", "move", "assault"):
            if sq.arrived:
                sq.state = "hold"
            else:
                sq.state = "advance"
        elif o.kind in ("defend", "hold"):
            sq.state = "hold" if sq.arrived else "advance"
        else:
            sq.state = "hold"
    rally(game, sq)
    if sq.state != old:
        sq.state_turn = t
        on_state_change(game, sq, old)
    # arrival
    anc = sq.anchor()
    tgt = order_target(game, sq)
    if anc and tgt and o.kind not in ("suppress", "flank", "regroup"):
        d = max(abs(anc[0] - tgt[0]), abs(anc[1] - tgt[1]))
        near_r = max(3, o.radius // 2) if o.kind == "attack" else max(4, o.radius)
        if o.kind == "attack" and sq.kind in ("mg", "mortar", "hq", "sniper", "at", "atgun"):
            near_r = {"mortar": 28, "hq": 18, "sniper": 24, "mg": 14, "at": 10, "atgun": 18}[sq.kind]
        if d <= near_r:
            if not sq.arrived:
                sq.arrived = True
                sq.positions = {}
                if sq.player_led and sq.rep.get("queue"):
                    from .orders import next_queued
                    if next_queued(game, sq):
                        sq.arrived = False
        elif d > o.radius + 12:
            sq.arrived = False
    if seen and t % 4 == 0:
        designate(game, sq)
    if sq.state == "bound":
        bound_phase(game, sq)
    else:
        sq.phase = (t // 10) % 2
        sq.__dict__.pop("bph", None)
    if sq.state in ("assault", "bound", "flank", "advance", "engaged") and t % 6 == 0:
        call_smoke(game, sq, breaking=(sq.state == "engaged" and sq.morale < 45))
    elif sq.state == "retreat" and mod.get("smoke") and t % 3 == 0 and t - sq.last_contact < 12:
        call_smoke(game, sq, breaking=True)       # breaking contact: smoke between you and him
    if sq.state in ("hold", "engaged", "advance") and t % 10 == 0:
        beaten_zone(game, sq)
    from .squadcare import dispatch
    dispatch(game, sq)
    J.watch(game, sq)                             # what the men make of the man leading them
    return True


def designate(game, sq):
    """The section leader's fire control order: the target that matters, and everybody on it - the machine
    gun first (the British 'fire control order', the German Feuerbefehl, the Soviet tselukazanie)."""
    t = game.turn
    anc = sq.anchor()
    if anc is None:
        return
    from .judgement import controls_fire
    if not controls_fire(game, sq):
        return                                    # nobody names a target: every man shoots at his own
    best, bs = None, 0.0
    looked = set()
    for mm in sq.members:
        if not mm.active or mm.vis_turn < t - 2:
            continue
        for e in mm.visible:
            if id(e) in looked:
                continue
            looked.add(id(e))
            if getattr(e, "vt", None) is not None or not e.alive or e.state != "ok" or e.downed:
                continue                          # (tanks are the anti-tank men's business)
            sc = threat_value(e, mm, game) / (1 + math.hypot(e.x - anc[0], e.y - anc[1]) / 40)
            mod = getattr(sq.order, "mod", None) or {}
            if mod.get("schwerpunkt") and sq.order.target is not None:
                # the point of main effort: a target near it matters more than one that is merely close
                sc *= 1 + max(0.0, 1 - math.hypot(e.x - sq.order.target[0], e.y - sq.order.target[1]) / 30)
            if mod.get("fire"):
                sc *= mod["fire"]
            if sc > bs:
                bs, best = sc, e
    if best is None:
        return
    if sq.side == game.player.side and contact_kind(best) in ("mg", "hmg", "atgun", "tank", "sniper") and \
            t - sq.rep.get("pencilled", -999) > 30:
        from . import marks as MK
        lead = sq.leader if sq.leader is not None and sq.leader.active else None
        if MK.place(game, best.x, best.y, "danger", lead):
            sq.rep["pencilled"] = t
            if lead is not None and not lead.is_player and game.player.squad is sq:
                from .cmdui import KIND_WORD
                game.msg(f"{game.name_of(lead)} pencils the {KIND_WORD.get(contact_kind(best), 'enemy')} on the map.",
                         "info")
    old = sq.__dict__.get("focus")
    sq.focus = (best.id, t)
    J.fire_order(game, sq, best)                  # (the range and the mark, called by a man who can judge them)
    lead = sq.leader
    if (old is None or old[0] != best.id) and contact_kind(best) in ("mg", "hmg") and lead is not None and \
            lead.active and not lead.is_player and game.rng.random() < 0.5:
        lead.say(phrase(game.rng, lead.nation, "fire_control"), t)


def beaten_zone(game, sq):
    """The shells keep landing on the same ground: the enemy has it registered.  Men in holes can sit it
    out; a section in the open that stays there dies there - it shifts its positions off the beaten zone."""
    t = game.turn
    imp = [i for i in game.__dict__.get("impacts", ()) if t - i[2] <= 40]
    if len(imp) < 3:
        return
    anc = sq.anchor()
    if anc is None:
        return
    near = [i for i in imp if max(abs(i[0] - anc[0]), abs(i[1] - anc[1])) <= 10]
    if len(near) < 3:
        return
    m = game.map
    act = sq.active_members()
    if not act or sum(float(m.pos_cover[mm.x, mm.y]) for mm in act) / len(act) >= 45:
        return                                    # dug in: sit tight
    cx = sum(i[0] for i in near) / len(near)
    cy = sum(i[1] for i in near) / len(near)
    sq.beaten = (cx, cy, 8, t + 240)
    sq.positions = {}
    sq._pos_try = -99


def _is_firebase_member(mm) -> bool:
    """Support weapons stay in the base of fire during bounding overwatch."""
    if mm.role in ("lmg_gunner", "hmg_gunner", "lmg_assistant", "hmg_assistant", "sniper"):
        return True
    w = mm.weapon
    return w is not None and w.t.kind == "gun" and w.t.cat in ("lmg", "hmg")


def bound_phase(game, sq):
    """Fire and movement: one team moves while the other shoots - and the teams change over when the movers
    are down in cover, not by the clock (a rush is three to five seconds: 'I'm up, he sees me, I'm down')."""
    t = game.turn
    ph = sq.__dict__.get("bph")
    if ph is None:
        ph = sq.bph = [sq.phase, t]
    el = t - ph[1]
    if el >= 4:
        brain = game.brains[sq.side]
        movers = [mm for mm in sq.members if mm.active and not _is_firebase_member(mm) and
                  ((mm is sq.leader and ph[0] == 1) or (mm is not sq.leader and mm.id % 2 == ph[0]))]
        ec = brain.enemy_center
        m = game.map
        down = all(mm.moved_turn < t - 1 or brain.exposure_at(mm.x, mm.y) < 0.5 or
                   (ec is not None and max(m.cover_toward(mm.x, mm.y, int(ec[0]), int(ec[1])),
                                           float(m.pos_cover[mm.x, mm.y])) >= 40) for mm in movers)
        if down or el >= 14:
            ph[0] ^= 1
            ph[1] = t
    sq.phase = ph[0]


def call_smoke(game, sq, breaking=False):
    """Crossing ground a machine gun or an anti-tank gun covers: a smoke grenade between them and it.
    (Breaking contact, whoever is shooting will do: the smoke is to get away behind.)"""
    t = game.turn
    if t - sq.__dict__.get("smoke_turn", -999) < 90:
        return
    anc = sq.anchor()
    if anc is None:
        return
    from .judgement import smoke_targets
    guns = smoke_targets(game, sq, anc, breaking)     # (what the section can see - if its leader thinks of smoke)
    if not guns:
        return
    c = min(guns, key=lambda c: (c.x - anc[0]) ** 2 + (c.y - anc[1]) ** 2)
    for mm in sq.members:
        if not mm.active or mm.downed or mm.is_player:
            continue
        sm = next((g for g in mm.grenades() if g.t.gtype == "smoke"), None)
        if sm is None:
            continue
        d = math.hypot(c.x - mm.x, c.y - mm.y)
        k = min(A.throw_range(mm, sm), d * 0.45, 12) / max(1.0, d)
        mm.ai["throw_smoke"] = (int(mm.x + (c.x - mm.x) * k), int(mm.y + (c.y - mm.y) * k), t)
        sq.smoke_turn = t
        lead = sq.leader
        if lead is not None and lead.active and not lead.is_player:
            lead.say(phrase(game.rng, lead.nation, "smoke"), t)
        return


def rally(game, sq):
    """A section that's fallen back without orders doesn't run off the field: a few hundred yards back, in
    cover, the leader stops it and gets it in order (retreat_act holds it there) - and as soon as its
    nerve comes back it's in the fight again, as before."""
    t = game.turn
    ral = sq.__dict__.get("rally")
    if sq.state != "retreat" or sq.order.kind == "retreat":
        if ral is not None:
            sq.__dict__.pop("rally", None)
        return
    anc = sq.anchor()
    if anc is None:
        return
    if sq.order.kind == "rally" and sq.order.target is not None:
        sq.rally = {"from": 0, "start": t, "at": tuple(sq.order.target)}
        return
    brain = game.brains[sq.side]
    home = brain.home
    if home is None:
        return
    if ral is None:
        from . import marks as MK
        fall = MK.nearest(game, anc[0], anc[1], "rally", 70, sq.side)
        if fall is not None:
            # a marker already left on the ground is where the section goes when it breaks
            sq.rally = {"from": int(home[anc[0], anc[1]]), "start": t, "at": (fall[1], fall[2])}
            lead = sq.leader
            if lead is not None and lead.active and not lead.is_player:
                lead.say(phrase(game.rng, lead.nation, "o_regroup"), t)
            return
        sq.rally = {"from": int(home[anc[0], anc[1]]), "start": t, "at": None}
        return
    if ral.get("at") is None:
        back = ral["from"] - int(home[anc[0], anc[1]])
        if (back >= 25 * UNIT and brain.exposure_at(anc[0], anc[1]) < 0.4) or back >= 45 * UNIT or \
                int(home[anc[0], anc[1]]) <= 8 * UNIT:
            ral["at"] = anc
            lead = sq.leader
            if lead is not None and lead.active and not lead.is_player:
                lead.say(phrase(game.rng, lead.nation, "o_regroup"), t)


def leashed(sq) -> bool:
    """A squad the player leads in person keeps to the player - unless sent off with an order."""
    return sq.player_led and sq.order.kind in ("follow", "hold", "defend", "dig", "ambush", "regroup", "rally")


def _ambush_sprung(game, sq) -> bool:
    """An ambush fires when the enemy walks into it - or when it's discovered."""
    t = game.turn
    from .judgement import ambush_range
    near = ambush_range(game, sq)                 # (a leader who can't hold his men springs it early)
    for m in sq.members:
        if not m.active:
            continue
        if m.hit_turn >= t - 3 or m.suppression > 35:
            return True
        for e in m.visible:
            if getattr(e, "alive", True) and max(abs(e.x - m.x), abs(e.y - m.y)) <= near:
                return True
    return False


def roe_allows(game, a, target) -> bool:
    """Rules of engagement: may this soldier open fire on this target?"""
    sq = a.squad
    if sq is None or a.is_player:
        return True
    roe = getattr(sq.order, "roe", "free")
    if roe == "free":
        return True
    t = game.turn
    d = max(abs(target.x - a.x), abs(target.y - a.y))
    under_fire = a.hit_turn >= t - 20 or a.suppression > 20 or \
        any(m.hit_turn >= t - 10 for m in sq.members if m.alive)
    if roe == "return":
        return under_fire or d <= 8
    # hold fire: only in self-defence
    if d <= 3 or a.hit_turn >= t - 5:
        if sq.order.kind != "ambush":
            sq.order.roe = "free"
            if sq.leader is not None and sq.leader.active:
                sq.leader.say(phrase(game.rng, sq.leader.nation, "seen_fire"), t)
        return True
    return False


def decide_engagement(game, sq) -> str:
    from .judgement import engagement
    pick = engagement(game, sq)                   # the section leader's own appreciation, as good as he is
    if pick is not None:
        return pick
    doc = NATIONS[sq.nation]["doctrine"]
    brain = game.brains[sq.side]
    anc = sq.anchor()
    if anc is None:
        return "engaged"
    contacts = brain.nearest_contacts(anc[0], anc[1], 8, max_age=10)
    if not contacts:
        ff = sq.__dict__.get("fired_from")
        if ff is not None and game.turn - ff[2] <= 6 and sq.order.kind in ("attack", "assault", "move") and sq.kind not in ("mg", "mortar", "sniper", "hq", "at"):
            return "bound"                        # fired on from somewhere out there: fire and movement
        return "engaged"
    near = [c for c in contacts if abs(c.x - anc[0]) + abs(c.y - anc[1]) < 14]
    ours = sq.strength()
    theirs = len([c for c in contacts if abs(c.x - anc[0]) + abs(c.y - anc[1]) < 25])
    enemy_sup = 0.0
    for c in contacts:
        r = c.ref
        if r is not None and getattr(r, "vt", None) is None:
            enemy_sup += r.suppression
    enemy_sup /= max(1, len(contacts))
    o = sq.order.kind
    rng = game.rng
    if sq.kind in ("mg", "mortar", "sniper", "hq", "at"):
        return "engaged"
    if doc.get("banzai") and sq.morale < 30 and rng.random() < 0.5:
        return "banzai"
    if o in ("attack", "assault", "move") or (o == "defend" and near and ours > theirs * 2):
        # the last fifty yards go in when the enemy's heads are down (fire superiority) - or when we're on
        # top of him and there are twice as many of us
        close = [c for c in near if max(abs(c.x - anc[0]), abs(c.y - anc[1])) <= 8]
        ready = enemy_sup > 40 or (close and ours >= theirs * 2.0)
        mod = getattr(sq.order, "mod", None) or {}
        if mod.get("storm") and theirs:
            return "assault"                      # the storm party goes straight in, along the dead ground
        if near and ready and rng.random() < 0.3 + doc["aggression"] * 0.5:
            return "assault"
        if mod.get("bounds"):
            return "bound"                        # the drill is fire and movement: no wandering round a flank
        big = [c for c in contacts if c.kind in ("mg", "hmg", "bunker", "atgun")]
        if big and ours >= 4 and rng.random() < 0.35 + (1 - doc["aggression"]) * 0.3:
            sq.flank_target = (big[0].x, big[0].y)
            _maneuver.bind(game, sq, sq.flank_target)
            return "flank"
        return "bound"
    return "engaged"


def on_state_change(game, sq, old):
    leader = sq.leader
    if leader is None or not leader.active:
        return
    st = sq.state
    key = {"assault": "attack", "bound": "attack", "banzai": "attack", "retreat": "retreat",
           "rout": "retreat", "flank": None, "engaged": "contact"}.get(st)
    if key:
        leader.say(game.shout(leader, key), game.turn)
        if st in ("assault", "banzai") and leader.has_tool("whistle"):
            game.emit_sound(leader.x, leader.y, 60, "whistle", "a whistle blast", sq.side, leader)
    if st == "flank" and game.rng.random() < 0.8:
        leader.say(phrase(game.rng, leader.nation, "flank"), game.turn)
    from .heroism import brave, cowardly
    if st == "assault":
        brave(game, leader, "charge", getattr(sq, "focus", None))
    elif st == "banzai":
        brave(game, leader, "charge")
    elif st in ("rout", "retreat") and st != old:
        cowardly(game, leader, "break")
    if st == "hold" and sq.order.kind in ("attack", "move", "defend") and sq.positions_order is not sq.order:
        sq.positions = {}


def order_target(game, sq):
    o = sq.order
    if o.kind in ("follow", "regroup") and sq.leader is not None:
        return sq.leader.pos
    if o.obj is not None and o.obj < len(game.map.objectives):
        ob = game.map.objectives[o.obj]
        if J.lost(sq):
            return J.where(game, sq, (ob.x, ob.y))    # (where he thinks it is)
        return (ob.x, ob.y)
    return o.target


def assign_positions(game, sq):
    """Pick defensive positions around the order target for each member."""
    tgt = order_target(game, sq)
    anc = sq.anchor()
    if tgt is None:
        tgt = anc
    if tgt is None:
        return
    m = game.map
    if not m.in_bounds(*tgt):
        # Continue the movement order until its destination enters the frame.
        # Off-map targets cannot provide real defensive positions or sight lines.
        sq.positions = {}
        return
    brain = game.brains[sq.side]
    ec = brain.enemy_center
    if ec is None:
        e_edge = game.home_edge(other_side(sq.side))
        ec = {"N": (tgt[0], 0), "S": (tgt[0], m.h - 1), "W": (0, tgt[1]), "E": (m.w - 1, tgt[1])}.get(
            e_edge, (m.w // 2, m.h // 2))
    # a machine gun, a sniper or an anti-tank gun in the attack doesn't go onto the objective: it takes up a
    # support-by-fire position where it's got to, with a field of fire over the objective
    support = sq.kind in ("mg", "sniper", "at") and sq.order.kind == "attack" and anc is not None
    obj = tgt
    if support:
        tgt, ec = anc, obj
    r = max(6, sq.order.radius + 2) if not support else 7
    x0, x1 = max(1, tgt[0] - r), min(m.w - 1, tgt[0] + r + 1)
    y0, y1 = max(1, tgt[1] - r), min(m.h - 1, tgt[1] + r + 1)
    xs = np.arange(x0, x1)[:, None]
    ys = np.arange(y0, y1)[None, :]
    dx = ec[0] - xs
    dy = ec[1] - ys
    oct_idx = (np.round(np.arctan2(-dy, dx) / (math.pi / 4)).astype(np.int32)) % 8
    cov = np.take_along_axis(m.cover_dir[:, x0:x1, y0:y1], oct_idx[None], axis=0)[0]
    score = np.maximum(cov, m.pos_cover[x0:x1, y0:y1]) + m.conceal[x0:x1, y0:y1] * 0.25
    win = T.WINDOW[m.t[x0:x1, y0:y1]]
    # tiles just inside windows / embrasures are prime firing positions
    near_win = np.zeros_like(win)
    near_win[1:, :] |= win[:-1, :]
    near_win[:-1, :] |= win[1:, :]
    near_win[:, 1:] |= win[:, :-1]
    near_win[:, :-1] |= win[:, 1:]
    score = score + near_win * 45
    if support:
        bx0, by0 = max(0, min(x0, obj[0] - 1)), max(0, min(y0, obj[1] - 1))
        bx1, by1 = min(m.w, max(x1, obj[0] + 2)), min(m.h, max(y1, obj[1] + 2))
        fov = tcod.map.compute_fov(m.see[bx0:bx1, by0:by1], (obj[0] - bx0, obj[1] - by0),
                                   radius=max(bx1 - bx0, by1 - by0), algorithm=tcod.constants.FOV_SYMMETRIC_SHADOWCAST)
        score = score + fov[x0 - bx0:x1 - bx0, y0 - by0:y1 - by0] * 60     # sees the objective
    bz = sq.__dict__.get("beaten")
    if bz is not None and bz[3] > game.turn:
        score = score - (((xs - bz[0]) ** 2 + (ys - bz[1]) ** 2) <= bz[2] ** 2) * 80
    d2 = (xs - tgt[0]) ** 2 + (ys - tgt[1]) ** 2
    score = score - np.sqrt(d2) * 1.5
    walk = m.walk[x0:x1, y0:y1] & (T.DOOR[m.t[x0:x1, y0:y1]] == 0)
    score = J.site(game, sq, score)               # (a leader with no eye for ground sites them by guess)
    score = np.where(walk, score, -1e9)
    flat = np.argsort(score, axis=None)[::-1]
    claimed = set()
    for other in game.squads:
        if other is not sq and other.side == sq.side and other.positions:
            claimed.update(other.positions.values())
    taken = list(claimed)
    n_claimed = len(taken)
    members = [mm for mm in sq.members if mm.active and not mm.is_player]
    sq.positions = {}
    sq.positions_order = sq.order
    W = x1 - x0
    Hh = y1 - y0
    # a spot within two steps (Manhattan) of one already claimed is no good: mark those on a grid of the
    # window once, instead of checking every candidate against every claimed spot on the field
    blocked = [[False] * Hh for _ in range(W)]

    def block(tx, ty):
        for ddx in (-2, -1, 0, 1, 2):
            bx = tx - x0 + ddx
            if bx < 0 or bx >= W:
                continue
            k = 2 - abs(ddx)
            col = blocked[bx]
            for ddy in range(-k, k + 1):
                by = ty - y0 + ddy
                if 0 <= by < Hh:
                    col[by] = True
    for tx, ty in taken:
        if x0 - 3 < tx < x1 + 3 and y0 - 3 < ty < y1 + 3:
            block(tx, ty)
    need = len(members)
    got = 0
    for idx in flat:
        if got >= need:
            break
        px, py = divmod(int(idx), Hh)
        if score[px, py] < -1e8:
            break
        if blocked[px][py]:
            continue
        X, Y = px + x0, py + y0
        taken.append((X, Y))
        got += 1
        block(X, Y)
    # the machine guns get the best spots; each of the rest goes to the nearest man without one (a section
    # taking up a position doesn't cross itself to do it)
    spots = J.share_out(game, sq, None, taken[n_claimed:])
    guns = [mm for mm in members if mm.weapon and mm.weapon.t.cat in ("lmg", "hmg")][:len(spots)]
    for mm, p in zip(guns, spots):
        sq.positions[mm.id] = p
    rest = [mm for mm in members if mm.id not in sq.positions]
    for p in spots[len(guns):]:
        if not rest:
            break
        mm = min(rest, key=lambda q: (q.x - p[0]) ** 2 + (q.y - p[1]) ** 2)
        rest.remove(mm)
        sq.positions[mm.id] = p


# ====================================================================== soldier AI

def soldier_act(game, a) -> int:
    ai = a.ai
    if ai.get("civilian"):
        from .homefront import act
        return act(game, a) if a.alive and a.body.conscious else 100
    if not a.alive:
        return 100
    if a.is_player and game.__dict__.get("autopilot"):
        from .jobs import watch as job_watch
        job_watch(game, a)                        # (what you handed over stays handed over; the panel says what he's at)
    b = a.body
    if not b.conscious:
        return 100
    if ai.get("drill_target") or ai.get("drill_instructor"):
        return 100                                # (on the range they stand still and don't shoot back)
    if a.vehicle is not None:
        return 100
    if a.state == "surrendered":
        if ai.get("camp_prisoner") and not a.downed:
            from .camp import person_act
            return person_act(game, a) or 100         # (behind the wire he mills about; he isn't walking to anybody's rear)
        return surrendered_act(game, a)
    if a.state != "ok":
        return 100
    if ai.get("grapple") is not None:
        from .melee import attack, grappling
        g = grappling(game, a)
        if g is not None:
            return attack(game, a, g)                 # locked together: nothing else exists
    m = game.map
    sq = a.squad
    brain = game.brains[a.side]
    # ---- immediate survival
    if m.water[a.x, a.y] >= 2:
        return swim_act(game, a)
    if a.ai.get("sleeping") is not None:
        from .sleep import act as sleep_act
        return sleep_act(game, a)          # (sleep.act wakes him for fire, water, shells and company)
    if m.fire[a.x, a.y] > 0 or b.burning:
        st = best_step(game, a, [(brain.safety, 0.2)], avoid_fire=True)
        if b.burning and game.rng.random() < 0.5:
            b.burning = max(0, b.burning - 2)
            a.stance = 2
            return 100
        c = do_step(game, a, st)
        if c:
            return c
    if game.explosives:
        danger = game.explosive_danger(a.x, a.y, 4, z=a.z)
        if danger is not None:
            return evade_explosive(game, a, danger)
    if a.entangled:
        return A.move(game, a, 0, 0) or 100
    # ---- behind the wire
    if a.ai.get("camp_prisoner") or a.ai.get("camp_guard"):
        from .camp import person_act
        c = person_act(game, a)
        if c:
            return c
    # ---- wounded
    if a.downed:
        return downed_act(game, a)
    check = game.__dict__.get("identity_check")
    if check and check["guard"] == a.id:
        from .identity import observer
        if observer(game, check) is a:
            return 100
    sstate0 = sq.state if sq is not None else "hold"
    if a.stance != 2 and game.turn - ai.get("near_shell", -99) <= 2 and sstate0 not in (
            "assault", "banzai", "flank", "bound", "retreat", "rout") and m.water[a.x, a.y] < 1 and not (T.FLOOR[m.t[a.x, a.y]] and m.pos_cover[a.x, a.y] >= 45):
        return fix_stance(game, a, 2) or 100      # the whistle, the crump: flat on your face
    ts = ai.pop("throw_smoke", None)
    if ts is not None and game.turn - ts[2] < 10:
        sm = next((g for g in a.grenades() if g.t.gtype == "smoke"), None)
        if sm is not None:
            fix_stance(game, a, 1 if a.stance == 0 else a.stance)
            return A.throw(game, a, sm, ts[0], ts[1]) or 100
    if ai.get("litter"):
        from .medevac import bearer_act
        update_actor_vision(game, a)
        return bearer_act(game, a) or 100         # a stretcher-bearer on a call: to the man, and back
    if ai.get("crew_for") is not None and not a.is_player:
        vid = ai["crew_for"]
        tv = next((v for v in game.vehicles if v.id == vid and not v.dead and
                   v.side == a.side and v.crew < v.vt.crew), None)
        if tv is None:
            ai.pop("crew_for", None)
        elif tv.near(a.x, a.y) <= 1 and a.z == 0:
            c = A.enter_vehicle(game, a, tv)
            ai.pop("crew_for", None)
            if c and a in tv.crew_actors:
                # Clear oldest seat_out if crew just reinforced
                so = tv.ai.get("seat_out")
                if isinstance(so, dict) and so:
                    so.pop(next(iter(so)), None)
                if game.player is not None and game.player.vehicle is tv:
                    game.msg(f"{a.rank_short} {a.last_name} climbs in and mans an empty station.", "good")
                return c
            if c:
                return c
        elif a.z == 0:
            adj = [(cx + dx, cy + dy) for cx, cy in tv.cells()
                   for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                   if m.in_bounds(cx + dx, cy + dy) and m.walk[cx + dx, cy + dy]
                   and (cx + dx, cy + dy) not in game.vehicle_at]
            gx, gy = min(adj, key=lambda xy: abs(xy[0] - a.x) + abs(xy[1] - a.y)) if adj else (tv.x, tv.y)
            c = path_step(game, a, gx, gy, margin=24)
            if c:
                fix_stance(game, a, 1 if brain.exposure_at(a.x, a.y) > 0.3 else 0)
                return c
    if ai.get("mount_for") is not None and not a.is_player:
        from .maintenance import riders_capacity
        vid = ai["mount_for"]
        tv = next((v for v in game.vehicles if v.id == vid and not v.dead and
                   v.side == a.side and len(v.passengers) < riders_capacity(v)), None)
        if tv is None or a.suppression > 75:
            ai.pop("mount_for", None)
        elif tv.near(a.x, a.y) <= 1 and a.z == 0:
            c = A.enter_vehicle(game, a, tv, ride_only=True)
            ai.pop("mount_for", None)
            if c:
                return c
        elif a.z == 0:
            adj = [(cx + dx, cy + dy) for cx, cy in tv.cells()
                   for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                   if m.in_bounds(cx + dx, cy + dy) and m.walk[cx + dx, cy + dy]
                   and (cx + dx, cy + dy) not in game.vehicle_at]
            gx, gy = min(adj, key=lambda xy: abs(xy[0] - a.x) + abs(xy[1] - a.y)) if adj else (tv.x, tv.y)
            c = path_step(game, a, gx, gy, margin=24)
            if c:
                fix_stance(game, a, 1 if brain.exposure_at(a.x, a.y) > 0.3 else 0)
                return c
    vis = update_actor_vision(game, a)
    if a.z or (a.suppression > 70 and ai.get("shelled", -999) >= game.turn - 20) or \
            (not a.z and m.tile(a.x, a.y).key in ("stairs", "trapdoor")):
        from .floors import ai_act
        c = ai_act(game, a, vis, sq)                  # the stairs, upper windows, the cellar (with live vision)
        if c:
            return c
    # Building clearing: attacking infantry on ground floor ascend stairs if an enemy is spotted/known upstairs in this house
    if not a.z and sq is not None and sq.order.kind in ("attack", "assault") and not a.is_player:
        b_here = m.building_at(a.x, a.y)
        if b_here is not None and b_here[1] > 1:
            from .floors import inside as _finside, _stairs_in
            up_en = [e for e in vis if getattr(e, "vt", None) is None and getattr(e, "z", 0) > 0 and
                     _finside(b_here[0], e.x, e.y)]
            if not up_en:
                up_en = [c for c in brain.live_contacts(15, False)
                         if c.ref is not None and getattr(c.ref, "alive", False) and
                         getattr(c.ref, "z", 0) > 0 and _finside(b_here[0], c.x, c.y)]
            if up_en:
                st = _stairs_in(m, b_here[0])
                if st is not None:
                    if (a.x, a.y) == st:
                        c = A.climb(game, a, 1)
                        if c:
                            return c
                    else:
                        c = path_step(game, a, st[0], st[1])
                        if c:
                            return c
    if not vis and ai.get("talking", 0) > game.turn and a.suppression < 30:
        return 100                                # talking to you (talk.py): he stays put for it
    if vis:
        from .intelligence import observe
        for e in vis:
            observe(game, a, e)
        if sq is not None:
            sq.last_contact = game.turn
        if ai.get("last_contact_shout", -99) < game.turn - 40 and game.rng.random() < 0.3:
            ai["last_contact_shout"] = game.turn
            e = vis[0]
            if getattr(e, "vt", None) is not None:
                a.say(game.shout(a, "tank"), game.turn)
            elif contact_kind(e) in ("mg", "hmg"):
                a.say(game.shout(a, "mg"), game.turn)
            elif contact_kind(e) == "sniper":
                a.say(game.shout(a, "sniper"), game.turn)
            else:
                a.say(game.shout(a, "contact"), game.turn)
    if sq is not None and sq.rep.get("construction") and not vis:
        from .fieldworks import act as build_act
        cost = build_act(game, a, vis)
        if cost is not None:
            return cost
    near_enemy = min((dist(a, e) for e in vis), default=999) if vis else 999
    bleed = b.bleed_rate() if b.wounds else 0.0
    if bleed > 1.5 and (near_enemy > 12 or bleed > 5):
        c = A.treat(game, a, a)                   # (a medic bleeding out patches himself first too)
        if c:
            return c
    # ---- the weather: water in the heat; a roof when freezing (if nobody's shooting)
    tmp = b.__dict__.get("temp", 37.0)
    if tmp > 38.8 and ai.get("drank", -99) < game.turn - 300:
        cw = a.find(lambda i: i.t.tool == "canteen" and i.uses > 0)
        if cw is not None:
            ai["drank"] = game.turn
            return A.drink(game, a, cw)
    if (tmp < 35.4 or tmp > 39.3) and near_enemy > 25 and \
            (sq is None or getattr(sq, "state", "idle") in ("idle", "hold", "follow", "regroup", "dig")):
        c = seek_shelter(game, a)
        if c:
            return c
    # ---- personal morale
    doc = NATIONS[a.nation]["doctrine"]
    if a.suppression > 85 and a.morale < 35 and game.rng.random() < 0.3 and not doc.get("banzai"):
        # cower
        fix_stance(game, a, 2)
        return 100
    sstate = sstate0
    if sstate == "rout" or (a.morale < 10 and a.suppression > 50):
        if a.is_player and not vis and a.suppression < 20 and a.morale >= 10 and game.__dict__.get("autopilot"):
            from .jobs import broken as job_broken
            c = job_broken(game, a, vis, sq, near_enemy)      # (the section is broken, he isn't: jobs.py)
            if c:
                return c
        return rout_act(game, a, vis, near_enemy)
    # ---- night illumination flares (officers/defenders taking unseen fire in the dark)
    if game.is_dark and not a.is_player and not vis and a.suppression > 15 and ai.get("fired_on"):
        fx, fy, ft = ai["fired_on"]
        if game.turn - ft <= 10 and game.turn - ai.get("flare_turn", -999) > 90:
            fg = a.has_tool("flaregun")
            if fg is not None and fg.uses > 0:
                ai["flare_turn"] = game.turn
                c = A.fire_flare(game, a, fx, fy)
                if c:
                    return c
    # ---- weapon upkeep
    w = a.weapon
    if w is not None and w.t.kind == "gun":
        if w.jammed:
            return A.unjam(game, a)
        if w.loaded <= 0 and w.t.cat not in ("mortar",):
            if a.ammo_for(w) is not None:
                if near_enemy < 20 and in_cover_from(game, a, *(vis[0].pos if vis else (a.x, a.y))) < 40:
                    st = best_step(game, a, [(brain.safety, 1.0)])
                    c = do_step(game, a, st)
                    if c:
                        return c
                if game.rng.random() < 0.2:
                    a.say(game.shout(a, "reload"), game.turn)
                return A.reload(game, a) or 100
            else:
                from .ammo import needs_refill, fill_magazine, sources
                if needs_refill(a, w) and near_enemy > 12:
                    mags = [m for m in sources(a, w) if m.t.kind == "mag" and m.loaded < m.t.mag]
                    if not mags and w.mag_item is not None and w.mag_item.functional and w.loaded < w.mag_item.t.mag:
                        mags = [w.mag_item]
                    if mags:
                        n = fill_magazine(a, mags[0], 10)
                        if n:
                            if mags[0] is w.mag_item:
                                w.loaded = mags[0].loaded
                            return n * 50
                # Scavenge compatible ammo or a loaded gun on our feet / adjacent tile when completely dry
                if not a.is_player and near_enemy > 4:
                    c = _scavenge_combat_weapon(game, a, w)
                    if c:
                        return c
                alt = switch_weapon(game, a)
                if alt:
                    return alt
        elif w.t.cat == "mortar" and a.ammo_for(w) is None and not a.is_player:
            alt = switch_weapon(game, a)
            if alt:
                return alt
            if near_enemy > 4:
                c = _scavenge_combat_weapon(game, a, w)
                if c:
                    return c
    elif w is None or w.t.kind not in ("gun", "melee"):
        alt = switch_weapon(game, a)
        if alt:
            return alt
        if not a.is_player and near_enemy > 4:
            c = _scavenge_combat_weapon(game, a, w)
            if c:
                return c
    if w is not None and w.t.kind == "gun" and not vis and 0 < w.loaded <= w.t.mag // 2 and w.t.mag >= 5 and \
            w.loaded <= w.t.mag * _reload_sense(a) and near_enemy > 15 and w.t.cat not in ("mortar", "at_launcher") and \
            (sq is None or game.turn - sq.last_contact > 2) and game.turn - ai.get("tac_reload", -99) > 20:
        ai["tac_reload"] = game.turn
        c = A.reload(game, a)                     # a lull: a full magazine on now, not when he's out
        if c:
            return c
    # ---- walking a prisoner of ours back to the rear
    if ai.get("escort_prisoner") is not None and a.side == game.player_side:
        c = prisoner_escort_act(game, a)
        if c:
            return c
    # ---- escorting a prisoner (you) to the rear
    if ai.get("escort") is not None:
        c = escort_act(game, a)
        if c:
            return c
    # ---- carrying a message
    if ai.get("personnel_dispatch"):
        from .career import runner_act as personnel_runner
        c = personnel_runner(game, a, vis)
        if c:
            return c
    if ai.get("situation_dispatch"):
        from .dispatches import act as dispatch_act
        c = dispatch_act(game, a, vis)
        if c:
            return c
    if ai.get("runner"):
        c = runner_act(game, a, vis)
        if c:
            return c
    if ai.get("support_job"):
        from .squadcare import act as support_act
        c = support_act(game, a, vis)
        if c:
            return c
    if ai.get("mate"):
        from .comrades import act as mate_act
        c = mate_act(game, a, vis, sq, near_enemy)    # something on for the man beside him (comrades.py)
        if c:
            return c
    # ---- the lull after a fight
    if a.ai.get("after") is not None and sq is not None and not a.is_player:
        from .consolidate import act as lull_act
        c = lull_act(game, a, vis, sq)
        if c:
            return c
    # ---- his own needs: food, water, a dressing, sleep - in a quiet moment, a few men at a time (needs.py)
    if ai.get("want") and not vis and not a.is_player and \
            ((game.turn + a.id) % 3 == 0 or ai.get("need_on") or ai.get("ammo_on")):   # (on his way: he keeps going)
        from .needs import act as needs_act
        c = needs_act(game, a, vis, sq, near_enemy)
        if c:
            return c
    # ---- the trade (autopilot: your man does his job; jobs.py)
    if a.is_player and game.__dict__.get("autopilot"):
        from .jobs import act as job_act
        c = job_act(game, a, vis, sq, sstate, near_enemy)
        if c:
            return c
    # ---- roles
    role_cost = role_act(game, a, vis, sq, sstate, near_enemy)
    if role_cost:
        return role_cost
    # ---- work on the position when it's quiet
    if sq is not None and sstate == "hold" and ai.get("chore"):
        from .garrison import act as garrison_act
        c = garrison_act(game, a, sq, vis)
        if c:
            return c
    # ---- squad behaviour
    if sstate == "banzai":
        return banzai_act(game, a, vis)
    if sstate == "retreat":
        return retreat_act(game, a, vis)
    if sstate == "flank" and sq is not None and not _maneuver.goes_round(sq, a) and not (vis and near_enemy < 10) \
            and sq.__dict__.get("rep", {}).get("flank"):
        c = suppress_order_act(game, a, sq)        # the party that stays keeps his head down while the rest go round
        if c:
            return c
    if sstate == "suppress" and not (vis and near_enemy < 10):
        c = suppress_order_act(game, a, sq)
        if c:
            return c
    if vis:
        return engage_act(game, a, vis, sq, sstate)
    if ai.get("cover_for", 0) > game.turn and sq is not None:
        c = suppress_known(game, a, sq, force=True)          # a mate asked him to cover him (talk.py)
        if c:
            return c
    fo = ai.get("fired_on")
    if (fo is None or game.turn - fo[2] > 4) and sq is not None:
        fo = sq.__dict__.get("fired_from")         # (where the section's being fired on from)
    if fo is not None and game.turn - fo[2] <= 4 and sstate not in ("assault", "flank"):
        c = maybe_grenade(game, a, [])
        if c:
            return c
        c = return_fire(game, a, sq, fo)
        if c:
            return c
    # (the party going round goes round: it is the party that stays that keeps the enemy's head down)
    rounding = sstate == "flank" and sq is not None and _maneuver.goes_round(sq, a)
    if sq is not None and game.turn - sq.last_contact < 12 and not rounding:
        c = suppress_known(game, a, sq)
        if c:
            return c
    if sq is not None and not leashed(sq) and sstate in ("flank", "assault", "bound") and ai.get("to_aid") is None:
        bound_ok = not _is_firebase_member(a) and ((sq.phase == 1) if a is sq.leader else (a.id % 2 == sq.phase))
        if (sstate != "bound" or bound_ok) and (sstate != "flank" or rounding):
            c = maneuver_step(game, a, sq, sstate, None)
            if c:
                return c
    if ai.get("errand") is not None:
        from .social import errand_act
        c = errand_act(game, a)                   # a quiet moment: to a dead friend, or the enemy's pockets
        if c:
            return c
    return move_with_squad(game, a, sq, sstate)


def switch_weapon(game, a) -> int | None:
    # prefer any loaded gun or gun with ammo, the better made the better; then a melee weapon
    from . import quality
    guns = [i for i in a.inv if i.t.kind == "gun" and i is not a.weapon and
            (i.loaded > 0 or a.ammo_for(i) is not None) and i.t.cat not in ("mortar",)]
    if guns:
        g = max(guns, key=lambda i: (i.t.cat not in ("at_disposable",), quality.score(i.t),
                                     i.loaded > 0, i.t.dmg * max(1, i.t.burst)))
        return A.wield(game, a, g)
    if a.weapon is None or a.weapon.t.kind != "melee":
        mel = [i for i in a.inv if i.t.kind == "melee"]
        if mel and (a.weapon is None or not (a.weapon.t.kind == "gun" and a.weapon.t.bayonet)):
            return A.wield(game, a, max(mel, key=lambda i: i.t.dmg))
    return None


def engage_act(game, a, vis, sq, sstate) -> int:
    brain = game.brains[a.side]
    rng = game.rng
    w = a.weapon
    target = choose_target(game, a, vis)
    near = [e for e in vis if getattr(e, "vt", None) is None and e.active]
    closest = min(near, key=lambda e: dist(a, e)) if near else None
    cd = dist(a, closest) if closest else 999
    # melee range
    if closest is not None and cd < 1.5 and closest.z == a.z:       # (not the man on the floor above)
        if w is None or w.t.kind == "melee" or (w.t.kind == "gun" and (w.loaded == 0 or w.t.cat in ("at_launcher", "at_disposable", "mortar", "at_rifle")) ) or rng.random() < 0.35:
            return A.melee(game, a, closest)
    # grenades at enemies in cover / groups
    c = maybe_grenade(game, a, near) if (closest is None or roe_allows(game, a, closest)) else None
    if c:
        return c
    if target is None:
        # nothing we can hurt: e.g. tanks with no AT weapon -> take cover
        st = best_step(game, a, [(brain.safety, 1.0)], exposure_w=2.0)
        c = do_step(game, a, st)
        if c:
            return c
        fix_stance(game, a, 2)
        return 100
    td = dist(a, target)
    cover = in_cover_from(game, a, target.x, target.y)
    if sstate not in ("assault", "banzai"):
        c = assault_tank(game, a, vis)
        if c:
            return c
        c = hide_from_tanks(game, a, vis)
        if c:
            return c
    # bounding / assault / flank movement takes priority for the maneuver element
    moving = False
    if sq is not None and not leashed(sq):
        team = a.id % 2
        if sstate == "bound" and not _is_firebase_member(a) and ((sq.phase == 1) if a is sq.leader else (team == sq.phase)):
            moving = True
        elif sstate == "assault":
            moving = rng.random() < J.goes(game, a, sq)      # (his nerve, and what he thinks of who ordered it)
        elif sstate == "flank" and _maneuver.goes_round(sq, a):
            moving = True
    if sq is not None and sq.player_led and not a.is_player and sq.order.kind == "follow":
        # stay near the player-leader, whatever the enemy is doing
        anc = sq.anchor()
        if anc and max(abs(a.x - anc[0]), abs(a.y - anc[1])) > 7:
            c = path_step(game, a, anc[0], anc[1])
            if c:
                fix_stance(game, a, 1)
                return c
    if moving:
        c = maneuver_step(game, a, sq, sstate, target)
        if c:
            return c
    if cover < 35 and td > 4 and sstate not in ("assault", "banzai") and J.uses_ground(game, a):
        c = fire_position(game, a, target, cover)
        if c:
            fix_stance(game, a, 1)
            return c
    # exposed? find cover first unless the enemy is very close or we're an assault
    if cover < 35 and td > 6 and sstate not in ("assault",) and a.suppression + (20 if td < 25 else 0) > 15:
        if brain.safety is not None and int(brain.safety.item(a.x, a.y)) <= 20:
            st = best_step(game, a, [(brain.safety, 1.0)], exposure_w=1.0)
            c = do_step(game, a, st)
            if c:
                fix_stance(game, a, 1)
                return c
    s = want_stance(game, a, True, False, td < 6)
    c = fix_stance(game, a, s)
    if c:
        return c
    # fire - if the rules of engagement allow it
    if not roe_allows(game, a, target):
        fix_stance(game, a, 2 if a.stance < 2 else a.stance)
        return 100
    if td >= 4 and (J.reacting(game, a, sq) or J.freezes(game, a)):
        # the second it takes to believe it - and the men who, under fire, never did pull the trigger
        fix_stance(game, a, 2 if a.stance < 2 and sstate not in ("assault", "banzai") else a.stance)
        return 100
    if w is not None and w.t.kind == "gun":
        p = estimate_hit(game, a, w, target) if getattr(target, "vt", None) is None else 0.5
        suppressor = w.t.cat in ("lmg", "hmg")
        thresh = 0.02 if suppressor else (0.05 if td < w.t.rng else 0.1)
        if a.suppression > 60:
            thresh *= 2
        thresh /= (sq.order.mod.get("fire", 1.0) if sq is not None else 1.0)
        if a.ai.get("volley", 0) > game.turn:
            thresh = 0.0                          # the first volley goes out whatever the range
        if sq is not None and sstate in ("hold", "engaged") and sq.order.kind in ("defend", "hold") and \
                not suppressor:
            t = game.turn
            fo = a.ai.get("fired_on")
            opened = sq.__dict__.get("opened", -999)
            hold_d, hold_p = J.fire_discipline(game, sq, a)      # (how long this section can be made to wait)
            if a.hit_turn < t - 20 and (fo is None or t - fo[2] > 10) and t - opened > 30 and td >= hold_d and \
                    p < hold_p:
                fix_stance(game, a, 2 if a.stance == 0 else a.stance)
                return 100                        # hold your fire till they're close: don't give yourself away
            sq.opened = t                         # (once the section's opened up, it all fires)
        if p >= thresh or td < 8:
            # aim at long range
            # take aim when there's time for it: at range, not under the gun, and it'd help
            lvl = aim_level(a, target.x, target.y)
            want = 0
            if w.t.cat in ("rifle", "sniper", "at_rifle", "at_launcher", "at_disposable", "carbine") and p < 0.6:
                want = 1 if td > 12 else 0
                if td > 25:
                    want = 2
                if w.t.cat == "sniper":
                    want = max_aim(a, w.t)
                if a.suppression > 40:
                    want = min(want, 1)
                if "veteran" in a.traits or a.skill >= 7:
                    want = min(max_aim(a, w.t), want + (1 if td > 18 else 0))
            elif w.t.cat == "lmg" and td > 20 and a.stance == 2 and p < 0.3:
                want = 1
            if lvl < want:
                a.aim_target, a.aim_turns = target.pos, lvl + 1
                return aim_time(a, w.t)
            a.aim_target = target.pos
            if w.t.modes and "auto" in w.t.modes and "single" in w.t.modes:
                w.mode = w.t.modes.index("auto" if td < 15 or suppressor else "single")
            return safe_fire(game, a, target.x, target.y, target)
        # too far to hit: close the distance if attacking, else wait
        if sq is not None and sq.order.kind in ("attack", "move") and sstate != "hold":
            c = maneuver_step(game, a, sq, "bound", target)
            if c:
                return c
        return 100
    if w is not None and w.t.kind == "melee":
        if sstate in ("assault", "banzai") or cd < 6:
            c = path_step(game, a, closest.x, closest.y) if closest else None
            if c:
                return c
    return 100


def fire_position(game, a, target, cover_now) -> int | None:
    """A step to a spot with more cover toward him that still has a line of fire on him: a man behind a wall
    he can't see over is safe, and no use to anyone.  (Tried now and then, not every second.)"""
    from .relief import body_height
    from .senses import los_clear
    t = game.turn
    if a.ai.get("fp_try", -99) > t - 6:
        return None
    a.ai["fp_try"] = t
    m = game.map
    brain = game.brains[a.side]
    sa, va = game.soldier_at, game.vehicle_at
    hb = body_height(target)
    best, bs = None, cover_now + 15
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            x, y = a.x + dx, a.y + dy
            if (not dx and not dy) or not m.in_bounds(x, y) or not m.walk[x, y] or (x, y) in sa or (x, y) in va:
                continue
            if m.fire[x, y] > 0 or m.water[x, y] >= 1:
                continue
            mn = m.mines.get((x, y))
            if mn is not None and a.side in mn.known:
                continue
            c = max(m.cover_toward(x, y, target.x, target.y), float(m.pos_cover[x, y]))
            sc = c - brain.exposure_at(x, y) * 6
            if sc <= bs:
                continue
            if not los_clear(game, x, y, target.x, target.y, False, 1.1, hb):
                continue
            best, bs = (dx, dy), sc
    return do_step(game, a, best) if best is not None else None


def assault_munition(game, a):
    """What he's carrying that can be put on a tank by hand: a magnetic charge, a bundle, an AT grenade or a
    bottle.  (Best first: a hollow charge, then the thrown stuff.)"""
    for it in a.inv:
        if it.t.kind == "explosive" and it.t.charge in ("magnetic", "bundle") and it.functional:
            return it
    for it in a.inv:
        if it.t.kind == "grenade" and it.t.gtype in ("at", "molotov") and it.functional:
            return it
    return None


def assault_tank(game, a, vis) -> int | None:
    """A tank his rifle can't hurt, close enough to run at: get alongside and put a charge on it - or a
    bottle on the engine deck.  (Real infantry killed tanks this way, into the flank at ten yards, and it
    was the bravest thing on the field.)"""
    if a.vehicle is not None or a.suppression > 80:
        return None
    t = game.turn
    if a.ai.get("assault_t", -99) > t - 2:
        return None
    it = assault_munition(game, a)
    if it is None:
        return None
    v = None
    for e in vis:
        if getattr(e, "vt", None) is None or e.dead or e.abandoned or e.side == a.side:
            continue
        if can_hurt_vehicle(a, e) and a.weapon is not None and a.weapon.loaded > 0:
            continue
        d = dist(a, e)
        if d > 14 or d < 1:
            continue
        if v is None or d < dist(a, v):
            v = e
    if v is None:
        return None
    if not roe_allows(game, a, v):
        return None
    a.ai["assault_t"] = t
    dn = v.near(a.x, a.y)
    d = dist(a, v)
    if it.t.kind == "explosive" and dn <= 1:
        hx, hy = min(v.cells(), key=lambda xy: abs(xy[0] - a.x) + abs(xy[1] - a.y))
        game.msg(f"{game.name_of(a).capitalize()} slaps a charge on the {v.vt.name}!", "warn", v.pos)
        return A.place_charge(game, a, it, hx, hy)
    if it.t.kind == "grenade" and dn <= min(5, A.throw_range(a, it)) and (dn <= 1 or _throw_clear(game, a, v.x, v.y)):
        c = A.throw(game, a, it, v.x, v.y)
        if c is None:
            return None
        a.ai["assault_t"] = t + 4
        return c
    # run in: keep low, and use what cover the way gives
    fix_stance(game, a, 1)
    # (the way to the hull: a field, not a point - a bare (x, y) here raised, and the man stood in front of
    # the tank instead of running at it)
    maps = [(game.brains[a.side].point_map(v.x, v.y, covered=True, radius=1), 1.0)]
    safety = game.brains[a.side].safety
    if safety is not None:
        maps.append((safety, 0.4))
    step = best_step(game, a, maps, exposure_w=1.5, spread=2)
    c = do_step(game, a, step)
    if c and d > 8:
        fix_stance(game, a, 2)
    return c


def hide_from_tanks(game, a, vis) -> int | None:
    """A tank he can do nothing to, its machine guns sweeping: out of its sight or behind something solid
    first (the anti-tank men deal with it), and flat if there's nothing."""
    m = game.map
    tk = None
    for e in vis:
        if getattr(e, "vt", None) is not None and not e.dead and not e.abandoned and not can_hurt_vehicle(a, e) \
                and e.side != a.side and max(e.vt.armor[:3]) > 8 and dist(a, e) < 35:
            if tk is None or dist(a, e) < dist(a, tk):
                tk = e
    if tk is None:
        return None
    here = max(m.cover_toward(a.x, a.y, tk.x, tk.y), float(m.pos_cover[a.x, a.y]))
    if here >= 50:
        return None
    t = game.turn
    if a.ai.get("tank_hide", -99) <= t - 4:
        a.ai["tank_hide"] = t
        sa, va = game.soldier_at, game.vehicle_at
        best, bs = None, here + 15
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                x, y = a.x + dx, a.y + dy
                if (not dx and not dy) or not m.in_bounds(x, y) or not m.walk[x, y] or (x, y) in sa or \
                        (x, y) in va or m.fire[x, y] > 0:
                    continue
                c = max(m.cover_toward(x, y, tk.x, tk.y), float(m.pos_cover[x, y]))
                if c > bs:
                    best, bs = (dx, dy), c
        if best is not None:
            c = do_step(game, a, best)
            if c:
                fix_stance(game, a, 1)
                return c
    if a.stance != 2:
        return fix_stance(game, a, 2) or None
    return None


def return_fire(game, a, sq, fo) -> int | None:
    """Shot at by a man he can't see: fire back at where it came from - the flash in the hedge, the crack
    from the treeline - near enough, not exactly (he heard it, he didn't see it)."""
    from .senses import los_clear
    w = a.weapon
    if w is None or w.t.kind != "gun" or w.loaded <= 0 or w.t.cat in ("mortar", "at_launcher", "at_disposable",
                                                                       "at_rifle", "flamer", "sniper"):
        return None
    if sq is not None and getattr(sq.order, "roe", "free") == "hold":
        return None                               # (hold fire means hold fire)
    rng = game.rng
    if rng.random() > (0.8 if w.t.cat in ("lmg", "hmg") else 0.45):
        return None
    ox, oy = fo[0], fo[1]
    d = math.hypot(ox - a.x, oy - a.y)
    if d < 3 or d > w.t.rng * 1.2:
        return None
    veh = game.vehicle_at.get((ox, oy))
    if veh is not None and veh.side != a.side and not can_hurt_vehicle(a, veh):
        return None                               # it came from a tank: firing back would only give you away
    j = max(1, int(d / 12))
    tx = min(game.map.w - 1, max(0, ox + rng.randint(-j, j)))
    ty = min(game.map.h - 1, max(0, oy + rng.randint(-j, j)))
    if not los_clear(game, a.x, a.y, tx, ty):
        return None
    if any(o.alive and o.vehicle is None for o in game.near(tx, ty, 3, a.side)):
        return None
    fix_stance(game, a, want_stance(game, a, True, False, False))
    if w.t.modes and "single" in w.t.modes and w.t.cat not in ("lmg", "hmg"):
        w.mode = w.t.modes.index("single")
    return safe_fire(game, a, tx, ty, None, area=True)


def maneuver_step(game, a, sq, sstate, target) -> int | None:
    brain = game.brains[a.side]
    anc = sq.anchor() if sq else None
    if sstate == "assault" and brain.threat_dist is not None:
        storm = sq is not None and (getattr(sq.order, "mod", None) or {}).get("storm")
        st = best_step(game, a, [(brain.threat_dist, 1.0)], exposure_w=(3.0 if storm else 0.5) * J.care(game, sq),
                       cohesion=anc, spread=max(2, int(round((4 if storm else 6) * J.spacing(game, sq)))))
        fix_stance(game, a, 1 if a.stance == 2 else a.stance)
        return do_step(game, a, st)
    if sstate == "flank" and sq is not None and sq.flank_target is not None:
        fx, fy = sq.flank_target
        # the way round the leader settled on when the order came (maneuver.bind): the same side, and the
        # same axis however far round the party has got
        fl = sq.__dict__.get("rep", {}).get("flank")
        if fl and tuple(fl.get("target") or ()) == (fx, fy):
            mp = brain.flank_map(("sq", sq.id, fl["side"], fx, fy), fx, fy, fl["origin"][0], fl["origin"][1],
                                 side=fl["side"])
            # (the party keeps together round its own middle, not round a leader who stayed with the gun)
            party = [m for m in sq.active_members() if _maneuver.goes_round(sq, m)]
            if party:
                anc = (sum(m.x for m in party) // len(party), sum(m.y for m in party) // len(party))
        else:
            mp = brain.flank_map(("sq", sq.id), fx, fy, anc[0] if anc else a.x, anc[1] if anc else a.y)
        if mp is not None:
            if int(mp.item(a.x, a.y)) <= 2:
                # Wait until at least half the flanking party has closed on the jump-off before launching the assault
                flankers = [m for m in sq.active_members() if _maneuver.goes_round(sq, m)]
                ready_n = sum(1 for m in flankers if int(mp.item(m.x, m.y)) <= 3)
                if not flankers or ready_n * 2 >= len(flankers):
                    sq.state = "assault"
                    sq.state_turn = game.turn
                return None
            st = best_step(game, a, [(mp, 1.0)], exposure_w=4.0 * J.ground_sense(a), cohesion=anc, spread=5)
            return do_step(game, a, st)
    # bound toward the objective (or the enemy) through covered ground
    tgt = order_target(game, sq) if sq else None
    mp = None
    if sq is not None and sq.order.obj is not None and sq.order.obj < len(game.map.objectives) and \
            not J.lost(sq):
        mp = brain.objective_map(sq.order.obj, covered=J.covered_way(game, sq))
    elif tgt is not None:
        mp = brain.point_map(tgt[0], tgt[1], covered=True, radius=2)
    elif brain.threat_dist is not None:
        mp = brain.threat_dist
    if mp is None:
        return None
    # don't advance into point-blank range of the enemy unless assaulting
    if target is not None and dist(a, target) < 8:
        return None
    ec = brain.enemy_center
    if ec is not None and in_cover_from(game, a, int(ec[0]), int(ec[1])) >= 40 and a.suppression > 70:
        return None                               # pinned, but in cover: stay down and fire back
    if a.stance == 2 and (ec is None or in_cover_from(game, a, int(ec[0]), int(ec[1])) < 40):
        fix_stance(game, a, 1)                    # up - you don't crawl across open ground under fire
    wary = (J.care(game, sq) * J.ground_sense(a)) if sq is not None else J.ground_sense(a)
    st = best_step(game, a, [(mp, 1.0)], exposure_w=6.0 * wary, cohesion=anc,
                   spread=max(2, int(round(6 * (J.spacing(game, sq) if sq is not None else 1.0)))))
    c = do_step(game, a, st)
    if c:
        cov = in_cover_from(game, a, int(ec[0]), int(ec[1])) if ec is not None else 0.0
        fix_stance(game, a, 2 if cov >= 40 and a.suppression >= 55 else 1)    # a rush: down in cover, or keep going
    return c


def _no_friends_near(game, a, x, y, r=3, z=None) -> bool:
    tz = a.z if z is None else z
    for dx in range(-r, r + 1):
        for dy in range(-r, r + 1):
            o = game.actor_at(x + dx, y + dy, tz)
            if o is not None and o.alive and o is not a and o.side == a.side:
                return False
    return True


def _throw_clear(game, a, tx, ty, blast_r=3) -> bool:
    """True if a thrown grenade won't bounce off a solid wall right back onto the thrower or friendlies."""
    import tcod.los
    m = game.map
    path = tcod.los.bresenham((a.x, a.y), (tx, ty))
    land = (a.x, a.y)
    for i in range(1, len(path)):
        x, y = int(path[i][0]), int(path[i][1])
        if not m.in_bounds(x, y):
            break
        if a.z != 0:
            from . import floors as _FL
            fd = _FL.tile_at(m, x, y, a.z)
            if fd is not None and not fd.walk and not fd.window and fd.key != "parapet" and not fd.see and fd.cover >= 90:
                break
        else:
            d = T.DEFS[int(m.t[x, y])]
            if not d.walk and not d.window and not d.see and d.cover >= 90:
                break
        land = (x, y)
    if math.hypot(land[0] - a.x, land[1] - a.y) < max(2.5, blast_r):
        return False
    return _no_friends_near(game, a, land[0], land[1], r=blast_r)


def maybe_grenade(game, a, near) -> int | None:
    # a rifle grenade first: it reaches three times as far as an arm, and a tank will stop for one
    rg = [g for g in a.grenades() if g.t.get("launch") and A.launching(a, g)]
    if rg:
        arm = min(A.throw_range(a, g) for g in rg)
        seen_v = [e for e in a.visible if getattr(e, "vt", None) is not None and not e.dead and
                  not e.abandoned and e.side != a.side and 3 < dist(a, e) <= arm and roe_allows(game, a, e)]
        for v in sorted(seen_v, key=lambda e: dist(a, e)):
            g = next((g for g in rg if g.t.gtype == "rifle_at"), None)
            if g is None:
                continue
            if _no_friends_near(game, a, v.x, v.y, z=0) and _throw_clear(game, a, v.x, v.y):
                return A.throw(game, a, g, v.x, v.y)
    if near:
        he = next((g for g in a.grenades() if g.t.gtype == "rifle_he"), None)
        if he is not None and A.launching(a, he):
            for e in sorted(near, key=lambda e: dist(a, e)):
                if not (8 <= dist(a, e) <= A.throw_range(a, he)):
                    continue
                if game.map.pos_cover[e.x, e.y] > 40 or T.FLOOR[game.map.t[e.x, e.y]]:
                    if _no_friends_near(game, a, e.x, e.y, z=e.z) and _throw_clear(game, a, e.x, e.y) and game.rng.random() < 0.3:
                        return A.throw(game, a, he, e.x, e.y)
                    break
    gr = [g for g in a.grenades() if g.t.gtype in ("frag", "stick", "gammon")]
    if not gr:
        return None
    g = gr[0]
    rng_max = A.throw_range(a, g)
    m = game.map
    storm = a.squad is not None and (getattr(a.squad.order, "mod", None) or {}).get("storm")
    for e in sorted(near, key=lambda e: dist(a, e)):
        d = dist(a, e)
        if d < 4 or d > rng_max:
            continue
        in_cover = m.pos_cover[e.x, e.y] > 40 or m.cover_toward(e.x, e.y, a.x, a.y) > 50 or T.FLOOR[m.t[e.x, e.y]]
        cluster = sum(1 for o in near if abs(o.x - e.x) <= 2 and abs(o.y - e.y) <= 2) >= 2
        if not (in_cover or cluster):
            continue
        if not _no_friends_near(game, a, e.x, e.y, z=e.z) or not _throw_clear(game, a, e.x, e.y):
            continue
        if game.rng.random() < (0.7 if storm else 0.35):     # (a storm party goes in behind its grenades)
            return A.throw(game, a, g, e.x, e.y, cook=1 if game.rng.random() < 0.3 else 0)
    # Also lob a grenade into a room/foxhole where an enemy just fired from or ducked out of sight
    if not near:
        cand = None
        fo = a.ai.get("fired_on")
        if fo is not None and game.turn - fo[2] <= 6:
            cand = (fo[0], fo[1])
        else:
            cs = game.brains[a.side].nearest_contacts(a.x, a.y, 1, max_age=5)
            if cs and not cs[0].sound:
                cand = (cs[0].x, cs[0].y)
        if cand is not None:
            cx, cy = int(cand[0]), int(cand[1])
            d = math.hypot(cx - a.x, cy - a.y)
            if 4 <= d <= rng_max and m.in_bounds(cx, cy) and \
                    (m.pos_cover[cx, cy] > 40 or T.FLOOR[m.t[cx, cy]]) and \
                    _no_friends_near(game, a, cx, cy) and _throw_clear(game, a, cx, cy):
                if game.rng.random() < (0.45 if storm else 0.20):
                    return A.throw(game, a, g, cx, cy, cook=1 if game.rng.random() < 0.3 else 0)
    return None


def _scavenge_combat_weapon(game, a, cur_w) -> int | None:
    """When dry in combat, pick up compatible ammo or a loaded gun from the ground right beside you."""
    from .ammo import compatible
    m = game.map
    for dx in (0, 1, -1):
        for dy in (0, 1, -1):
            nx, ny = a.x + dx, a.y + dy
            if not m.in_bounds(nx, ny):
                continue
            items = m.items_at(nx, ny)
            if not items:
                continue
            for it in items:
                if not it.functional:
                    continue
                if cur_w is not None and cur_w.t.kind == "gun" and compatible(it, cur_w) and \
                        (it.loaded > 0 if it.t.kind == "mag" else it.count > 0):
                    if dx == 0 and dy == 0:
                        return A.pickup(game, a, it) or 100
                    return A.move(game, a, dx, dy)
                if it.t.kind == "gun" and it.t.cat not in ("mortar", "at_disposable") and it.loaded > 0:
                    if dx == 0 and dy == 0:
                        if A.pickup(game, a, it):
                            return A.wield(game, a, it) or 100
                    else:
                        return A.move(game, a, dx, dy)
    return None


def suppress_known(game, a, sq, force=False) -> int | None:
    """Fire at the last known position of an unseen enemy (MG teams especially; anyone asked to cover a mate)."""
    w = a.weapon
    if w is None or w.t.kind != "gun" or w.loaded <= 0:
        return None
    if getattr(sq.order, "roe", "free") != "free":
        return None
    overwatch = sq.state == "bound" and (_is_firebase_member(a) or
                                         (a is not sq.leader and a.id % 2 != sq.phase) or
                                         (a is sq.leader and sq.phase != 1))
    if w.t.cat not in ("lmg", "hmg") and not force and not (sq.state in ("bound", "engaged") and
                                                            game.rng.random() < (0.6 if overwatch else 0.25)):
        return None
    brain = game.brains[a.side]
    cs = brain.nearest_contacts(a.x, a.y, 4, max_age=10)
    for c in cs:
        d = math.hypot(c.x - a.x, c.y - a.y)
        if d > w.t.rng * 1.3 or d < 3:
            continue
        ref = c.ref
        if ref is not None and getattr(ref, "vt", None) is not None and not can_hurt_vehicle(a, ref):
            continue                              # (a tank your rounds only rattle off: leave it to the AT men)
        # need a line of fire to near the contact
        from .senses import los_clear
        if los_clear(game, a.x, a.y, c.x, c.y):
            near_friend = any(o.alive and o.vehicle is None for o in game.near(c.x, c.y, 3, a.side))
            if near_friend:
                continue
            fix_stance(game, a, want_stance(game, a, True, False, False))
            return safe_fire(game, a, c.x, c.y, None, area=True)
    return None


def move_with_squad(game, a, sq, sstate) -> int:
    brain = game.brains[a.side]
    m = game.map
    if a.ai.get("to_aid") is not None:
        return 100                                    # (the walking wounded are going back, not with the squad)
    mission = game.__dict__.get("mission") or {}
    withdrawing = mission.get("kind") == "breakout" and mission.get("stage") == "break" or \
        mission.get("kind") == "rearguard" and mission.get("stage") == "withdraw"
    if withdrawing and not a.is_player and sq is not None and not sq.player_led and a.id in mission.get("roster", ()):
        # The NPC-led group has the same withdrawal briefing as the player. Combat and medical AI
        # still run first; this replaces its ordinary marching destination, not its actions.
        from .mission_evidence import rally_point
        target = rally_point(game, mission)
        if target and max(abs(a.x-target[0]), abs(a.y-target[1])) > 4:
            return path_step(game, a, *target[:2]) or 100
        return 100
    if a.is_player and game.__dict__.get("autopilot"):
        from .orders import active, navigation
        current = active(game)
        if current and current["key"] in ("mission", "field"):
            pt = navigation(game)
            if pt and max(abs(pt[0] - a.x), abs(pt[1] - a.y)) > 2:
                return path_step(game, a, pt[0], pt[1]) or 100
            return 100             # no unrelated squad attack when the briefing says observe, hold or withdraw
    if sq is None:
        fix_stance(game, a, want_stance(game, a, False, False, False))
        return 100
    kind = sq.order.kind
    mod = getattr(sq.order, "mod", None) or {}
    exp_mul = mod.get("exposure", 1.0) * J.care(game, sq)
    spread = max(2, int(round(4 * mod.get("spread", 1.0) * J.spacing(game, sq))))
    if mod.get("echelon") and not sq.arrived and sstate not in ("hold", "engaged") and \
            sq.leader is not None and a is not sq.leader and a.id % 2 and \
            max(abs(a.x - sq.leader.x), abs(a.y - sq.leader.y)) <= 12:
        return 100                                # the second echelon waits for the first to get on with it
    if kind == "resupply":
        c = resupply_act(game, a, sq)
        if c:
            return c
    if kind == "mount":
        c = mount_act(game, a, sq)
        if c:
            return c
    if kind == "regroup":
        anc = sq.anchor()
        if anc is not None and a is not sq.leader:
            if max(abs(a.x - anc[0]), abs(a.y - anc[1])) > 2:
                c = path_step(game, a, anc[0], anc[1])
                if c:
                    fix_stance(game, a, 1)
                    return c
            fix_stance(game, a, 1 if a.stance == 0 else a.stance)
            return 100
    if sstate == "suppress":
        fix_stance(game, a, 1 if a.stance == 0 else a.stance)
        return 100
    # hold: go to the assigned position, dig in
    if mod.get("consolidate"):
        if a is sq.leader and game.turn - sq.last_contact > 10 and not sq.rep.get("consolidate"):
            from . import consolidate as _cons
            _cons.begin(game, sq)
        if a.weapon is not None and a.weapon.t.kind == "gun" and \
                a.weapon.loaded < a.weapon.t.mag and a.ammo_for(a.weapon) is not None:
            return A.reload(game, a) or 100
    if sstate == "hold" or (sq.arrived and kind in ("defend", "hold", "attack", "move", "ambush", "dig")):
        if not sq.positions and game.turn - sq.__dict__.get("_pos_try", -99) > 15:
            # (if there was nowhere to go, don't look again for every man, every second)
            sq._pos_try = game.turn
            assign_positions(game, sq)
        pos = sq.positions.get(a.id)
        if pos is not None and (a.x, a.y) != pos:
            c = path_step(game, a, pos[0], pos[1])
            if c:
                fix_stance(game, a, 0 if brain.exposure_at(a.x, a.y) < 0.5 else 1)
                return c
        s = want_stance(game, a, False, False, False)
        if kind == "ambush":
            s = 2                      # lie still and let them come
        c = fix_stance(game, a, 1 if s == 0 and game.turn - sq.last_contact < 60 else s)
        if c:
            return c
        eager = kind == "dig" or mod.get("dig_on_arrival")      # (taken, and dug in at once)
        quiet = 5 if eager else 30
        if m.pos_cover[a.x, a.y] < (55 if eager else 40) and a.has_tool("shovel") \
                and T.DIG[m.t[a.x, a.y]] and game.turn - sq.last_contact > quiet and kind != "ambush":
            return A.dig(game, a) or 100
        return 100
    if sstate == "follow" or sq.order.kind == "follow":
        anc = sq.anchor()
        if anc and max(abs(a.x - anc[0]), abs(a.y - anc[1])) > 3:
            c = path_step(game, a, anc[0], anc[1])
            if c:
                fix_stance(game, a, sq.leader.stance if sq.leader else 0)
                return c
        fix_stance(game, a, sq.leader.stance if sq.leader is not None else 0)
        return 100
    # advance toward the order target
    anc = sq.anchor()
    mp = None
    if sq.order.obj is not None and sq.order.obj < len(m.objectives) and not J.lost(sq):
        mp = brain.objective_map(sq.order.obj, covered=J.covered_way(game, sq))
    else:
        tgt = order_target(game, sq)
        if tgt is not None:
            mp = brain.point_map(tgt[0], tgt[1], covered=True, radius=2)
    if mp is None:
        return 100
    prog = a.ai.get("prog")
    okey = (sq.order.kind, sq.order.obj, sq.order.target, sq.order.issued)
    if prog is None or prog[2] != okey or len(prog) < 5 or max(abs(a.x - prog[3]), abs(a.y - prog[4])) >= 4:
        # (getting somewhere is ground covered, not the map's figure: that changes under a man standing still
        # every time the enemy is seen somewhere new)
        a.ai["prog"] = prog = (0, game.turn, okey, a.x, a.y)
    stuck = game.turn - prog[1] > 40 and game.turn - sq.last_contact > 30
    if a is sq.leader:
        # wait for stragglers (the wounded at the aid post, carriers, and holding 2nd echelon aren't stragglers)
        echelon = bool(mod.get("echelon"))
        mem = [mm for mm in sq.active_members() if mm.ai.get("at_aid") is None and mm.ai.get("to_aid") is None
               and not mm.downed and mm.carrying is None and not (echelon and mm is not a and mm.id % 2)]
        far = [mm for mm in mem if max(abs(mm.x - a.x), abs(mm.y - a.y)) > 8]
        if len(far) > len(mem) // 2 and game.rng.random() < 0.6 and not stuck:
            fix_stance(game, a, 1)
            return 100
        # attacks go in together: don't run far ahead of the other squads on this objective
        if sq.order.kind == "attack" and sq.order.obj is not None and game.turn - sq.order.issued < 600:
            mine = int(mp.item(a.x, a.y))
            others = []
            for o2 in game.squads:
                if o2 is sq or o2.side != sq.side or o2.order.obj != sq.order.obj or o2.order.kind != "attack":
                    continue
                an2 = o2.anchor()
                ld2 = o2.leader
                if ld2 is not None and ld2.ai.get("prog") and game.turn - ld2.ai["prog"][1] > 60:
                    continue                          # (they're stuck themselves: don't wait on them)
                if an2 is not None and o2.state in ("advance", "bound", "engaged"):
                    others.append(int(mp.item(an2[0], an2[1])))
            if others and mine < min(others) - 14 * UNIT and game.rng.random() < 0.8 and not stuck:
                fix_stance(game, a, 1)
                return 100
        if stuck:
            # getting nowhere for the crowd and the road: push on, round the others or through them
            st = best_step(game, a, [(mp, 1.0)], exposure_w=0.5, crowd=False, stay_bias=-3.0, swap_cost=0.5)
        else:
            # (his men keep within a few yards of him, some of them in front: he goes through them, or the
            # whole section stands in the lane waiting for one another)
            st = best_step(game, a, [(mp, 1.0)], exposure_w=(2.0 if sstate == "advance" else 0.8) * exp_mul,
                           swap_cost=0.5)
    else:
        st = best_step(game, a, [(mp, 1.0)], exposure_w=(2.0 if not stuck else 0.5) * exp_mul, cohesion=anc,
                       spread=spread, crowd=not stuck, stay_bias=-2.0 if stuck else 0.0,
                       swap_cost=0.5 if stuck else 2 * UNIT)
    c = do_step(game, a, st)
    if c:
        fix_stance(game, a, 1 if (game.turn - sq.last_contact < 30 or brain.exposure_at(a.x, a.y) > 0.8) else 0)
        return c
    return 100


def suppress_order_act(game, a, sq) -> int | None:
    """Ordered to suppress a position: put rounds into it whether or not anyone is seen."""
    from .senses import los_clear
    tgt = sq.order.target
    w = a.weapon
    if tgt is None or w is None or w.t.kind != "gun" or w.t.cat in ("mortar", "at_launcher", "at_disposable",
                                                                       "flamer"):
        return None
    if w.loaded <= 0:
        return None
    tx, ty = tgt
    if not game.map.in_bounds(tx, ty):
        return None                               # (the frame has moved on and left the place behind)
    d = math.hypot(tx - a.x, ty - a.y)
    if d > w.t.rng * 1.6:
        return None
    rng = game.rng
    if los_clear(game, a.x, a.y, tx, ty):
        heavy = w.t.cat in ("lmg", "hmg")
        # riflemen fire steadily, the guns keep up a beaten zone
        if not heavy and rng.random() < 0.45:
            fix_stance(game, a, 2 if a.stance < 2 and a.suppression > 20 else a.stance)
            return 100
        fix_stance(game, a, want_stance(game, a, True, False, False))
        jx = min(game.map.w - 1, max(0, tx + rng.randint(-2, 2)))
        jy = min(game.map.h - 1, max(0, ty + rng.randint(-2, 2)))
        mod = getattr(sq.order, "mod", None) or {}
        if mod.get("recon_fire"):
            # not one spot: the likely cover round it, a burst into each hedge and window in turn
            mm = game.map
            r = max(3, sq.order.radius)
            best, bs = None, -1.0
            for _ in range(5):
                cx, cy = tx + rng.randint(-r, r), ty + rng.randint(-r, r)
                if not mm.in_bounds(cx, cy):
                    continue
                sc = float(mm.conceal[cx, cy]) + float(mm.pos_cover[cx, cy]) + (40 if T.WINDOW[mm.t[cx, cy]] else 0)
                if sc > bs and los_clear(game, a.x, a.y, cx, cy):
                    best, bs = (cx, cy), sc
            if best is not None:
                jx, jy = best
        return safe_fire(game, a, jx, jy, None, area=True)
    # shift a few yards to get a line of fire
    best = None
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            x, y = a.x + dx, a.y + dy
            if (dx or dy) and game.map.in_bounds(x, y) and game.map.walk[x, y] and \
                    (x, y) not in game.soldier_at and los_clear(game, x, y, tx, ty):
                best = (dx, dy)
                break
        if best:
            break
    if best is not None:
        fix_stance(game, a, 1)
        return do_step(game, a, best)
    return None


def resupply_act(game, a, sq) -> int | None:
    """Walk back to the dump, fill your pouches, wait for the others."""
    o = sq.order
    if o.target is None:
        return None
    tx, ty = o.target
    done = a.ai.get("resupplied") == o.issued
    if not done:
        if max(abs(a.x - tx), abs(a.y - ty)) <= 1:
            a.ai["resupplied"] = o.issued
            return A.resupply(game, a) or 100
        # stand next to the stack (it can't be walked on)
        c = path_step(game, a, tx, ty, margin=20)
        if c:
            fix_stance(game, a, 0)
            return c
        a.ai["resupplied"] = o.issued       # can't get there: give up
        return 100
    if all(m.ai.get("resupplied") == o.issued for m in sq.members if m.active and not m.downed) or \
            game.turn - o.issued > 300:
        o.kind = "hold"
        o.target = sq.anchor()
        sq.arrived = True
        sq.positions = {}
        if sq.leader is not None and sq.leader.active and game.rng.random() < 0.7:
            sq.leader.say(phrase(game.rng, sq.leader.nation, "resupplied"), game.turn, tone="talk")
    return None


def mount_act(game, a, sq) -> int | None:
    """Climb aboard the unit's transport (or any friendly one close by with room)."""
    if a.vehicle is not None:
        return 100
    cands = [v for v in sq.vehicles if v.active and len(v.passengers) < v.vt.seats]
    if not cands:
        cands = [v for v in game.vehicles if v.side == a.side and v.active and not v.dead and v.vt.seats > 0
                 and len(v.passengers) < v.vt.seats and v.near(a.x, a.y) < 20]
    if not cands:
        return None
    v = min(cands, key=lambda v: v.near(a.x, a.y))
    if v.near(a.x, a.y) <= 1:
        c = A.enter_vehicle(game, a, v)
        if c and v not in sq.vehicles:
            sq.vehicles.append(v)
            if v.squad is None or not v.squad.members:
                v.squad = sq
        return c or 100
    return path_step(game, a, v.x, v.y)


def escort_act(game, a) -> int | None:
    """Walk the prisoner back: a few paces ahead, waiting when he lags."""
    p = game.player
    if p is None or p.id != a.ai.get("escort") or getattr(game, "pow", None) is None or \
            game.pow.get("stage") != "march":
        a.ai.pop("escort", None)
        return None
    brain = game.brains[a.side]
    d = max(abs(p.x - a.x), abs(p.y - a.y))
    if d > 4:
        c = path_step(game, a, p.x, p.y)
        return c or 100
    if brain.home is None:
        return 100
    st = best_step(game, a, [(brain.home, 1.0)], crowd=False)
    fix_stance(game, a, 0)
    return do_step(game, a, st) or 100


def runner_act(game, a, vis) -> int | None:
    """A runner carries an order across the battlefield on foot."""
    job = a.ai.get("runner")
    cmd = getattr(game, "command", None)
    if not job or cmd is None:
        a.ai["runner"] = None
        return None
    dest = cmd.runner_destination(game, job)
    if dest is None:
        a.ai["runner"] = None
        return None
    if max(abs(a.x - dest[0]), abs(a.y - dest[1])) <= 2:
        cmd.runner_arrived(game, a, job)
        a.ai["runner"] = None
        return 100
    if vis and min(dist(a, e) for e in vis) < 6 and game.rng.random() < 0.3:
        return None        # fight for your life first
    c = path_step(game, a, dest[0], dest[1], margin=30)
    if c:
        fix_stance(game, a, 0 if a.suppression < 30 else 1)
    return c


def retreat_act(game, a, vis) -> int:
    brain = game.brains[a.side]
    if brain.home is None:
        return 100
    sq = a.squad
    order = sq.order if sq is not None else None
    ral = sq.__dict__.get("rally") if sq is not None else None
    rallying = order is not None and order.target is not None and (
        order.kind == "rally" or (order.kind == "retreat" and (order.mod or {}).get("bounds")))
    if order is not None and order.kind == "retreat" and order.target is not None:
        ral = {"at": order.target}                # (told where to fall back to: there, not the map's edge)
    if rallying:
        ral = {"at": order.target}
        # back by bounds: half the section moves while the other half keeps the enemy's head down
        ph = sq.__dict__.setdefault("rph", [a.id % 2, game.turn])
        if game.turn - ph[1] >= 5:
            ph[0] ^= 1
            ph[1] = game.turn
        if a.id % 2 != ph[0] and not a.is_player:
            fix_stance(game, a, 2 if vis else 1)
            if vis and a.weapon is not None and a.weapon.t.kind == "gun" and a.weapon.loaded > 0:
                t = choose_target(game, a, vis)
                if t is not None:
                    return safe_fire(game, a, t.x, t.y, t)
            return 100
    if ral is not None and ral.get("at") is not None:
        rx, ry = ral["at"]
        if max(abs(a.x - rx), abs(a.y - ry)) > 3:
            c = path_step(game, a, rx, ry)
            if c:
                fix_stance(game, a, 1 if a.suppression < 60 else 2)
                return c
        fix_stance(game, a, 2 if vis else 1)
        if vis and a.weapon and a.weapon.t.kind == "gun" and a.weapon.loaded > 0:
            t = choose_target(game, a, vis)
            if t:
                return safe_fire(game, a, t.x, t.y, t)
        return 100
    if int(brain.home.item(a.x, a.y)) == 0:
        game.exit_map(a, "withdrew")
        return 100
    # covering fire now and then
    if vis and a.weapon and a.weapon.t.kind == "gun" and a.weapon.loaded > 0 and game.rng.random() < 0.25:
        t = choose_target(game, a, vis)
        if t:
            return safe_fire(game, a, t.x, t.y, t)
    st = best_step(game, a, [(brain.home, 1.0)], exposure_w=3.0, crowd=True)
    c = do_step(game, a, st)
    if c:
        fix_stance(game, a, 1 if a.suppression < 60 else 2)
        return c
    return 100


def seek_shelter(game, a):
    """Get under a roof (or into shade): out of the wind and the snow, or out of the sun."""
    m = game.map
    if T.FLOOR[m.t[a.x, a.y]]:
        if a.stance == 0:
            a.stance = 1
        return None                              # already in; stay put and let the squad carry on
    cache = m.__dict__.get("_floors")
    if cache is None or cache[0] != game.turn // 600:
        pts = np.argwhere(T.FLOOR[m.t])
        m._floors = cache = (game.turn // 600, pts)
    pts = cache[1]
    if len(pts) == 0:
        return None
    d = np.abs(pts[:, 0] - a.x) + np.abs(pts[:, 1] - a.y)
    i = int(np.argmin(d))
    if d[i] > 30:
        return None
    tx, ty = int(pts[i][0]), int(pts[i][1])
    if a.ai.get("shelter_msg", -99) < game.turn - 600 and game.rng.random() < 0.3:
        a.ai["shelter_msg"] = game.turn
        a.say({"germany": "Mir ist so kalt...", "ussr": "Kholodno...", "usa": "I can't feel my feet.",
               "uk": "Bloody freezing."}.get(a.nation, "...") if getattr(a.body, "temp", 37) < 36 else
              {"germany": "Wasser...", "usa": "Gotta get out of this sun."}.get(a.nation, "..."), game.turn, 3)
    return path_step(game, a, tx, ty)


def rout_act(game, a, vis, near_enemy) -> int:
    brain = game.brains[a.side]
    doc = NATIONS[a.nation]["doctrine"]
    nq = getattr(game, "no_quarter", {}).get(a.side, 0)
    from .data.special import SPECIAL
    fan = 0.15 if "fanatic" in SPECIAL.get(a.__dict__.get("unit_type"), {}).get("flags", ()) else 1.0
    if near_enemy < 7 and game.rng.random() < 0.25 * doc.get("surrender", 1.0) * (0.35 ** min(3, nq)) * fan:
        game.surrender(a)
        return 100
    if a.ai.get("routing") is None:
        a.ai["routing"] = game.turn
        a.say(game.shout(a, "retreat"), game.turn)
        # throw away heavy stuff
        if a.weapon is not None and a.weapon.t.weight > 9 and game.rng.random() < 0.5:
            A.drop(game, a, a.weapon)
    if brain.home is not None and int(brain.home.item(a.x, a.y)) == 0:
        game.exit_map(a, "fled")
        return 100
    rm = brain.rout_map()
    maps = [(rm, 1.0)] if rm is not None else ([(brain.home, 1.0)] if brain.home is not None else [])
    st = best_step(game, a, maps, crowd=False)
    c = do_step(game, a, st)
    if c:
        fix_stance(game, a, 0 if a.suppression < 70 else 1)
        return c
    return 100


def banzai_act(game, a, vis) -> int:
    brain = game.brains[a.side]
    if a.ai.get("banzai") is None:
        a.ai["banzai"] = game.turn
        a.say(game.shout(a, "attack"), game.turn, 5)
        a.suppression = 0
        a.morale = 100
        if a.weapon is not None and a.weapon.t.kind == "gun" and not a.weapon.t.bayonet:
            mel = [i for i in a.inv if i.t.kind == "melee"]
            if mel:
                A.wield(game, a, mel[0])
    near = [e for e in vis if getattr(e, "vt", None) is None and e.active]
    if near:
        e = min(near, key=lambda e: dist(a, e))
        if dist(a, e) < 1.5 and e.z == a.z:
            return A.melee(game, a, e)
        if dist(a, e) < 5 and a.weapon and a.weapon.t.kind == "gun" and a.weapon.loaded > 0 and game.rng.random() < 0.3:
            return safe_fire(game, a, e.x, e.y, e)
    fix_stance(game, a, 0)
    if brain.threat_dist is not None:
        st = best_step(game, a, [(brain.threat_dist, 1.0)], crowd=True)
        c = do_step(game, a, st)
        if c:
            return c
    return 100


def downed_act(game, a) -> int:
    b = a.body
    brain = game.brains[a.side]
    cb = a.ai.get("carried_by")
    if cb is not None:
        # still being carried?  Not if the man carrying him is down, gone, or has let go
        carrier = next((o for o in game.actors if o.id == cb), None)
        if carrier is None or not carrier.active or carrier.downed or carrier.carrying is not a:
            if carrier is not None and carrier.carrying is a:
                A.put_down(game, carrier)
            a.ai.pop("carried_by", None)
            if a.alive and a.vehicle is None:
                game.set_actor_at(a)
    if a.ai.get("carried_by") is not None or a.ai.get("surgery") is not None or a.ai.get("at_aid") is not None:
        return 100
    if b.bleed_rate() > 0.4:
        c = A.treat(game, a, a)
        if c:
            return c
    if a.ai.get("medic_call", -99) < game.turn - 25 and game.rng.random() < 0.5:
        a.ai["medic_call"] = game.turn
        a.say(game.shout(a, "medic"), game.turn, 3)
        game.emit_sound(a.x, a.y, 45, "scream", game.shout(a, "medic"), a.side, a)
    # crawl to safety
    if brain.safety is not None and int(brain.safety.item(a.x, a.y)) > 0 and b.legs_ok() + b.arms_ok() >= 2:
        st = best_step(game, a, [(brain.safety, 1.0)], crowd=False)
        c = do_step(game, a, st)
        if c:
            return c
    # the badly wounded may still fire a pistol
    return 100


def prisoner_escort_act(game, a) -> int | None:
    """A soldier you've handed a prisoner to: back to the rear with him, then back to the war (off the map)."""
    pid = a.ai.get("escort_prisoner")
    pw = next((o for o in game.actors if o.id == pid and o.alive and o.state == "surrendered"), None)
    if pw is None:
        a.ai.pop("escort_prisoner", None)
        return None
    brain = game.brains[a.side]
    if brain.home is None:
        return None
    if int(brain.home.item(a.x, a.y)) == 0:
        credit = pw.ai.get("credit")
        game.exit_map(pw, "captured")
        if credit is not None and game.player is not None and credit == game.player.id:
            game.duty.on_prisoner_delivered(game, pw)
        a.ai.pop("escort_prisoner", None)
        game.exit_map(a, "withdrew")
        return 100
    if pw.downed:
        # he can't walk: nobody is marched back on his face. Leave him for the stretcher-bearers
        pw.ai["pw_order"] = "stay"
        a.ai.pop("escort_prisoner", None)
        a.ai.pop("escort_wait", None)
        return None
    if max(abs(pw.x - a.x), abs(pw.y - a.y)) > 4:
        # wait for him - and if he doesn't come, go back and fetch him; give it up after a few minutes
        since = a.ai.setdefault("escort_wait", game.turn)
        if game.turn - since > 240:
            a.ai.pop("escort_prisoner", None)
            a.ai.pop("escort_wait", None)
            return None
        if game.turn - since > 12:
            return path_step(game, a, pw.x, pw.y, margin=20) or 100
        return 100
    a.ai.pop("escort_wait", None)
    st = best_step(game, a, [(brain.home, 1.0)], exposure_w=2.0, crowd=False)
    c = do_step(game, a, st)
    return c or 100


def surrendered_act(game, a) -> int:
    # a prisoner follows the man who took him (or sits where he's told, or walks back on his own);
    # otherwise he walks toward the captor's rear
    enemy = other_side(a.side)
    brain = game.brains[enemy]
    cap = a.ai.get("captor")
    p = game.player
    order = a.ai.get("pw_order", "follow")
    if a.downed:
        return 100
    if order == "stay" and cap is not None:
        a.stance = 2 if a.stance != 2 else a.stance
        return 100
    if order == "rear" and brain.home is not None:
        if int(brain.home.item(a.x, a.y)) == 0:
            game.exit_map(a, "captured")
            return 100
        st = best_step(game, a, [(brain.home, 1.0)], crowd=False)
        return do_step(game, a, st) or 100
    escort = None
    if cap is not None and (p is None or cap != p.id):
        escort = next((o for o in game.actors if o.id == cap and o.active), None)
    if escort is not None:
        # a comrade of yours is walking him back
        d = max(abs(escort.x - a.x), abs(escort.y - a.y))
        if int(brain.home.item(a.x, a.y)) <= 2 * UNIT if brain.home is not None else False:
            game.exit_map(a, "captured")
            return 100
        road = escort.squad.__dict__.get("convoy") if escort.squad is not None else None
        if road and road.get("kind") == "prisoners" and escort.squad.order.target is not None:
            # A column going down the road to the rear is marched in front of the rifles, not trailed behind
            # them.  (Following at the guard's heels they closed round him at the start line, a guard does not
            # walk through the enemy, and the whole column stood where it was put down.)
            tx, ty = escort.squad.order.target
            if d > 6:
                return path_step(game, a, escort.x, escort.y) or 100      # strung out: close up on the guard
            return path_step(game, a, tx, ty) or 100
        if d > 1:
            c = path_step(game, a, escort.x, escort.y)
            if c:
                return c
        return 100
    if cap is not None and p is not None and cap == p.id and p.alive and p.state == "ok":
        d = max(abs(p.x - a.x), abs(p.y - a.y))
        # handed over behind our lines: near our own map edge, or at one of our posts
        behind = brain.home is not None and int(brain.home.item(a.x, a.y)) <= 7 * UNIT
        at_post = any(r.get("side") == enemy and r.get("kind") in ("hq", "depot", "aid") and
                      r["rect"][0] <= a.x < r["rect"][0] + r["rect"][2] and r["rect"][1] <= a.y < r["rect"][1] + r["rect"][3]
                      for r in getattr(game.map, "gen_positions", []) or [])
        if (behind or at_post) and d <= 5:
            game.exit_map(a, "captured")
            return 100
        if 2 < d < 30:
            c = path_step(game, a, p.x, p.y)
            if c:
                a.stance = 0
                return c
        if d <= 2:
            return 100
    if brain.home is None:
        return 100
    if int(brain.home.item(a.x, a.y)) == 0:
        game.exit_map(a, "captured")
        return 100
    if a.ai.get("guarded", False) or game.rng.random() < 0.5:
        return 100
    st = best_step(game, a, [(brain.home, 1.0)], crowd=False)
    return do_step(game, a, st) or 100


def swim_act(game, a) -> int:
    # drop heavy things if drowning
    if a.body.drown > 2 and a.carried_weight() > 14:
        heavy = sorted(a.inv, key=lambda i: -i.weight)
        if heavy:
            A.drop(game, a, heavy[0])
            return 100
    m = game.map
    best = None
    bd = 999
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            x, y = a.x + dx, a.y + dy
            if m.in_bounds(x, y) and m.walk[x, y] and m.water[x, y] < 2 and (x, y) not in game.soldier_at:
                return A.move(game, a, dx, dy) or 150
    # swim toward the shore / away from our entry edge
    brain = game.brains[a.side]
    mp = brain.threat_dist if brain.threat_dist is not None else brain.home
    tgt = order_target(game, a.squad) if a.squad else None
    if tgt is not None:
        c = path_step(game, a, tgt[0], tgt[1])
        if c:
            return c
    # no way to it that the map knows (deep water is no route): strike out for the nearest ground to stand on
    x0, y0 = max(0, a.x - 24), max(0, a.y - 24)
    land = np.argwhere(m.walk[x0:a.x + 25, y0:a.y + 25] & (m.water[x0:a.x + 25, y0:a.y + 25] < 2))
    if len(land):
        i = int(np.argmin(np.maximum(np.abs(land[:, 0] + x0 - a.x), np.abs(land[:, 1] + y0 - a.y))))
        sx, sy = int(land[i, 0]) + x0, int(land[i, 1]) + y0
        dx, dy = int(sx > a.x) - int(sx < a.x), int(sy > a.y) - int(sy < a.y)     # (a.x may be a numpy int)
        for ddx, ddy in ((dx, dy), (dx, 0), (0, dy)):
            if (ddx or ddy) and m.in_bounds(a.x + ddx, a.y + ddy) and (a.x + ddx, a.y + ddy) not in game.soldier_at:
                c = A.move(game, a, ddx, ddy)
                if c:
                    return c
    st = best_step(game, a, [(mp, 1.0)] if mp is not None else [])
    return do_step(game, a, st) or 150


def evade_explosive(game, a, ex) -> int:
    x, y = ex
    a.say(game.shout(a, "grenade"), game.turn)
    best = None
    bs = -1
    z = a.z
    if z != 0:
        from . import floors as _FL
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            nx, ny = a.x + dx, a.y + dy
            if not game.map.in_bounds(nx, ny):
                continue
            if dx or dy:
                if z != 0:
                    if not _FL.walkable(game.map, nx, ny, z) or game.actor_at(nx, ny, z) is not None:
                        continue
                elif not game.map.walk[nx, ny] or (nx, ny) in game.soldier_at or (nx, ny) in game.vehicle_at:
                    continue
            d = math.hypot(nx - x, ny - y) + (0.0 if z != 0 else game.map.pos_cover[nx, ny] / 30.0)
            if d > bs:
                bs = d
                best = (dx, dy)
    if best and best != (0, 0) and math.hypot(a.x - x, a.y - y) < 3.5:
        c = A.move(game, a, *best)
        if c:
            return c
    return A.set_stance(game, a, 2) or 60


# ====================================================================== roles

def _willing(game, receiver) -> bool:
    """Routine help is dependable; a renegade or badly distrusted man can be refused."""
    if not receiver.is_player:
        return True
    if getattr(game, "renegade", False):
        return False
    rep = getattr(game, "duty", None).rep if getattr(game, "duty", None) is not None else 0.0
    return rep > -40 or game.rng.random() < max(0.1, 0.75 + rep / 120)


def buddy_aid_act(game, a, vis, near_enemy=999) -> int | None:
    """A mate bleeding near you and no medic about: patch him up.  Your buddy, you go to further, and sooner
    (social.wounded: he called his name)."""
    hb = a.ai.get("help_buddy")
    if hb is None and (near_enemy < 12 or a.ai.get("aid_cd", -99) > game.turn - 30):
        return None
    from .squadcare import sees, aid_claimed
    if hb is not None and game.turn - hb[1] >= 150:
        a.ai.pop("help_buddy", None)              # (too long ago: he's not still "on his way" to anyone)
        hb = None
    if hb is not None and near_enemy >= 6:
        o = next((m for m in game.near(a.x, a.y, 12, a.side) if m.id == hb[0]), None)
        if o is None or not o.alive or o.state != "ok" or o.ai.get("carried_by") or not sees(game, a, o, 12) or \
                (not o.downed and o.body.bleed_rate() < 0.5):
            a.ai.pop("help_buddy", None)
        elif dist(a, o) <= 1.5:
            a.ai.pop("help_buddy", None)
            if o.body.bleed_rate() >= 0.5 and (a.medical("bandage") is not None or a.medical("tourniquet") is not None):
                a.ai["aid_cd"] = game.turn
                return A.treat(game, a, o)
        else:
            fix_stance(game, a, 1)
            c = path_step(game, a, o.x, o.y)
            if c:
                return c
    if near_enemy < 12:
        return None
    if a.ai.get("aid_cd", -99) > game.turn - 25:
        return None
    if a.medical("bandage") is None and a.medical("tourniquet") is None:
        return None
    best = None
    for o in game.near(a.x, a.y, 7, a.side):
        if o is a or not o.alive or o.vehicle is not None or o.state != "ok":
            continue
        if o.body.bleed_rate() < 0.8 or o.ai.get("carried_by"):
            continue
        if not sees(game, a, o, 7) or (dist(a, o) > 1.5 and aid_claimed(game, o, a)):
            continue
        if any(m is not o and m.role in ("medic", "surgeon") and m.active and not m.downed and
               m.ai.get("patient") == o.id and dist(m, o) < dist(a, o)
               for m in game.near(o.x, o.y, 6, a.side)):
            continue
        if best is None or o.body.bleed_rate() > best.body.bleed_rate():
            best = o
    if best is None:
        a.ai["aid_cd"] = game.turn - 19          # nobody needs him: look again in a few seconds
        return None
    if not _willing(game, best):
        a.ai["aid_cd"] = game.turn
        return None
    if dist(a, best) <= 1.5:
        a.ai["aid_cd"] = game.turn
        return A.treat(game, a, best)
    a.ai["help_buddy"] = (best.id, game.turn)       # (committed: he goes on to him every second, not one in three)
    return path_step(game, a, best.x, best.y)


def share_ammo_act(game, a, vis, near_enemy=999) -> int | None:
    """A gunner running dry and you carry his calibre: take it over."""
    if near_enemy < 12 or a.ai.get("ammo_cd", -99) > game.turn - 40:
        return None
    from .ammo import hand_over_possible, hand_over, spare_rounds
    from .squadcare import sees, claimed
    best = None
    for o in game.near(a.x, a.y, 6, a.side):
        if o is a or not o.active or o.vehicle is not None:
            continue
        w = o.weapon
        if w is None or w.t.kind != "gun" or not w.t.cal or w.t.cat in ("at_disposable", "flamer"):
            continue
        if max(abs(o.x - a.x), abs(o.y - a.y)) > 6:
            continue
        if w.loaded > w.t.mag // 2 or spare_rounds(o, w) >= w.t.mag:
            continue
        if not sees(game, a, o, 6) or (dist(a, o) > 1.5 and claimed(game, o, "ammo", a)):
            continue
        if hand_over_possible(a, w):
            best = o
            break
    if best is None:
        a.ai["ammo_cd"] = game.turn - 30          # nobody short: look again in ten seconds
        return None
    if not _willing(game, best):
        a.ai["ammo_cd"] = game.turn
        return None
    if dist(a, best) <= 1.5:
        a.ai["ammo_cd"] = game.turn
        n = hand_over(game, a, best, best.weapon)
        if n:
            a.say(phrase(game.rng, a.nation, "share_ammo"), game.turn)
            if best.is_player:
                game.msg(f"{a.rank_short} {a.last_name} hands you ammunition for your {best.weapon.t.name}.", "good")
        return 120
    return path_step(game, a, best.x, best.y)


# who'll put down his rifle to heave on a track or pass up shells when it's quiet
HANDS = frozenset(("rifleman", "smg_gunner", "engineer", "at_soldier", "lmg_assistant", "hmg_assistant", "tank_crew",
                   "partisan", "volkssturm", "commando", "scout", "paratrooper", "saboteur"))


def role_act(game, a, vis, sq, sstate, near_enemy=999) -> int | None:
    r = a.role
    if a.carrying is not None:
        return evacuate_act(game, a, vis)
    if sq is not None and sq.__dict__.get("task") is not None:
        from .tasks import act as task_act
        c = task_act(game, a, vis, sq)            # the job his leader gave the squad: scavenging, the wounded...
        if c:
            return c
    post = a.ai.get("post")
    if post is not None and game.__dict__.get("domain") != "aboard" and not vis and \
            game.turn - getattr(sq, "last_contact", -9999) > 60 and max(abs(a.x - post[0]), abs(a.y - post[1])) > 1:
        # a man with a post goes back to it when nothing's happening (the clerk to his typewriter)
        c = path_step(game, a, post[0], post[1], margin=20)
        if c:
            return c
    if r == "surgeon":
        if not (a.is_player and game.__dict__.get("autopilot") and sq is not None and not sq.player_led
                and sq.leader is not None and sq.leader is not a and sq.leader.active
                and max(abs(a.x - sq.leader.x), abs(a.y - sq.leader.y)) > 10):
            return surgeon_act(game, a, vis)
    if r == "medic":
        if not (a.is_player and game.__dict__.get("autopilot") and sq is not None and not sq.player_led
                and sq.leader is not None and sq.leader is not a and sq.leader.active
                and max(abs(a.x - sq.leader.x), abs(a.y - sq.leader.y)) > 10):
            c = medic_act(game, a, vis, near_enemy)
            if c or a.ai.get("to_aid") is None:
                return c                              # (a medic hit badly enough goes back like any other man)
    c = wounded_act(game, a, vis)
    if c:
        return c
    if r not in ("medic", "surgeon") and (game.turn % 3 == a.id % 3 or a.ai.get("help_buddy") is not None):
        c = buddy_aid_act(game, a, vis, near_enemy) or share_ammo_act(game, a, vis, near_enemy)
        if c:
            return c
    if game.vehicles and r in HANDS and (a.ai.get("helping_v") is not None or game.turn % 5 == a.id % 5):
        if not (a.is_player and game.__dict__.get("autopilot") and sq is not None and not sq.player_led
                and sq.leader is not None and sq.leader is not a and sq.leader.active
                and max(abs(a.x - sq.leader.x), abs(a.y - sq.leader.y)) > 10):
            from .maintenance import help_act
            c = help_act(game, a, vis, sq)
            if c:
                return c
            a.ai.pop("helping_v", None)
    if r in ("officer", "radioman"):
        c = officer_act(game, a, vis, sq)
        if c:
            return c
    w = a.weapon
    if w is not None and w.t.kind == "gun":
        cat = w.t.cat
        if cat == "mortar":
            return mortar_act(game, a, vis, sq)
        if cat in ("at_launcher", "at_disposable", "at_rifle"):
            c = at_act(game, a, vis, sq)
            if c:
                return c
        if cat == "sniper":
            c = sniper_act(game, a, vis, sq)
            if c:
                return c
        if cat == "flamer":
            c = flamer_act(game, a, vis, sq)
            if c:
                return c
    if r in ("motor_sergeant", "mechanic"):
        c = fitter_act(game, a, near_enemy)
        if c:
            return c
    if r in ("engineer", "commando", "saboteur"):
        c = engineer_act(game, a, vis, sq)
        if c:
            return c
    if r in ("lmg_assistant", "hmg_assistant") and sq is not None:
        c = assistant_act(game, a, sq)
        if c:
            return c
    return None


def medic_act(game, a, vis, near_enemy=999) -> int | None:
    """Triage: the worst case you can reach first.  Treat, then get him out."""
    from . import medical as MED
    from .squadcare import sees, aid_claimed
    if a.carrying is not None:
        return evacuate_act(game, a, vis)
    beside = next((o for o in game.near(a.x, a.y, 2, a.side)
                   if o is not a and o.alive and o.downed and o.z == a.z and
                   o.ai.get("carried_by") is None and o.ai.get("at_aid") is None and
                   (MED.needs_care(o.body) < 1.0 or o.body.bleed_rate() < 0.3)), None)
    if beside is not None and (MED.nearest_aid(game, a) is not None or near_enemy < 15):
        a.ai["patient"] = beside.id
        return A.pick_up(game, a, beside)
    if near_enemy <= 10:
        a.ai["med_enemy"] = game.turn
    calm = game.turn - a.ai.get("med_enemy", -99) > 8          # (a few quiet seconds before he goes out again)
    committed = a.ai.get("patient")
    best = None
    bs = (-99, 0.0)
    sightings = a.ai.setdefault('casualty_sightings', {})
    sightings = a.ai['casualty_sightings'] = {k: v for k, v in sightings.items() if game.turn - v[1] <= 30}
    triage = a.ai.setdefault('casualty_triage', {})
    a.ai['casualty_triage'] = triage = {k:v for k,v in triage.items() if k in sightings}
    for o in game.near(a.x, a.y, 42, a.side):
        if not o.alive or o.state != "ok" or o.vehicle is not None or o is a:
            continue
        if o.ai.get("surgery") is not None or o.ai.get("carried_by") is not None:
            continue
        d = dist(a, o)
        if d > 42 or o.z != a.z:
            continue
        if o.id not in sightings and not o.downed and MED.needs_care(o.body) < 1:
            continue  # no possible care decision; avoid tracing a healthy man's sight line
        seen = sees(game, a, o, 42)
        if not seen:
            if o.id not in sightings or o.id not in triage:
                continue
            last_pos, last_turn = sightings[o.id]
            d = math.hypot(a.x-last_pos[0], a.y-last_pos[1])
            tier, need = triage[o.id]
            score = (-tier, need/(1+d*.12)+(3 if committed == o.id else 0))
            if score > bs:
                bs, best = score, o
            continue
        b = o.body
        need = MED.needs_care(b)
        if need >= 1.0 and not MED.can_help(game, a, o):
            need = 0.0
        # a stabilised man who can't walk still needs carrying out
        if o.downed and b.bleed_rate() < 0.05 and not MED.at_aid_post(game, o) and \
                (calm or (committed == o.id and near_enemy > 5)):
            need = max(need, 12.0)
        if need < 1.0:
            continue
        if d > 1.5 and aid_claimed(game, o, a):
            continue
        sightings[o.id] = (o.pos, game.turn)
        tier = MED.triage(b)
        triage[o.id] = (tier, need)
        # Lower triage tier is more urgent (0=immediate, 1=delayed, 2=minimal): negate so higher score wins
        s = (-tier, need / (1.0 + d * 0.12) + (3 if committed == o.id else 0))
        if s > bs:
            bs, best = s, o
    if best is None:
        # nobody still needing treatment: a treated man still can't walk, so get him out of the line
        carried = next((o for o in game.near(a.x, a.y, 4, a.side)
                        if o is not a and o.alive and o.downed and o.ai.get("carried_by") is None
                        and o.ai.get("at_aid") is None and o.z == a.z), None)
        if carried is not None:
            a.ai["patient"] = carried.id
            if dist(a, carried) <= 1.5:
                a.ai.pop("patient", None)
                if MED.nearest_aid(game, a) is not None or near_enemy < 15:
                    return A.pick_up(game, a, carried)
            c = path_step(game, a, carried.x, carried.y)
            if c:
                return c
        a.ai.pop("patient", None)
        return None
    a.ai["patient"] = best.id                     # (pace.py: a medic with a patient runs)
    if dist(a, best) <= 1.5 and sees(game, a, best, 2):
        a.ai.pop("patient", None)
        fix_stance(game, a, 1 if a.stance == 0 else a.stance)
        c = MED.first_aid(game, a, best) if MED.can_help(game, a, best) else None
        if c:
            if best.is_player and game.rng.random() < 0.5:
                a.say(phrase(game.rng, a.nation, "medic_comfort", her=best.female), game.turn, tone="talk")
            return c
        # nothing more to be done here: carry him out of it
        if best.downed and best.body.bleed_rate() < 0.3:
            post = MED.nearest_aid(game, a)
            if post is not None or near_enemy < 15:
                return A.pick_up(game, a, best)
        return None
    if a.ai.get("coming_shout", -99) < game.turn - 30:
        a.ai["coming_shout"] = game.turn
        a.say(phrase(game.rng, a.nation, "medic_coming", her=best.female), game.turn)
    target = sightings[best.id][0]
    if max(abs(a.x - target[0]), abs(a.y - target[1])) <= 1 and target != best.pos:
        sightings.pop(best.id, None)
        a.ai.pop('patient', None)
        return None
    c = path_step(game, a, *target, margin=42)
    if c:
        fix_stance(game, a, 0 if near_enemy > 18 and a.suppression < 35 else 1)
    return c


def evacuate_act(game, a, vis) -> int | None:
    """Dragging a casualty: to the aid station if there is one, else to cover and down."""
    from . import medical as MED
    c = a.carrying
    if c is None or not c.alive:
        A.put_down(game, a)
        return None
    post = MED.nearest_aid(game, a)
    brain = game.brains[a.side]
    if post is not None:
        px, py, rect = post
        if MED.at_aid_post(game, a):
            spot = MED.cot_near(game, a.x, a.y, 6)
            A.put_down(game, a, spot)
            c.ai["at_aid"] = game.turn
            c.ai["to_aid"] = game.turn
            from .skills import learn
            learn(game, a, "carried", 1.0 + (a.suppression > 30))    # (brought in: more, under fire)
            if game.can_see(a.x, a.y):
                game.msg_for(a, c, f"lay{'s' if not a.is_player else ''} "
                                   f"{'you' if c.is_player else game.name_of(c)} on a cot at the aid station", "info")
            return 150
        step = path_step(game, a, px, py, margin=30)
        if step:
            fix_stance(game, a, 1)
            return step
    # no aid station (or no way there): out of the line of fire, then set him down
    if brain.safety is not None and int(brain.safety.item(a.x, a.y)) > 0:
        st = best_step(game, a, [(brain.safety, 1.0)], crowd=False)
        cst = do_step(game, a, st)
        if cst:
            return cst
    A.put_down(game, a)
    return 100


def surgeon_act(game, a, vis) -> int | None:
    """The aid station: stabilise, operate, send the mended back."""
    from . import medical as MED
    op = a.ai.get("operating")
    if op is not None:
        pt = next((o for o in game.actors if o.id == op), None)
        if pt is not None and pt.alive and pt.ai.get("surgery") is not None:
            return 100                  # at the table
        a.ai.pop("operating", None)
    if a.carrying is not None:
        return evacuate_act(game, a, vis)
    if not MED.at_aid_post(game, a):
        post = MED.nearest_aid(game, a)
        if post is not None:
            return path_step(game, a, post[0], post[1], margin=30)
        return medic_act(game, a, vis)
    best = None
    bs = 0.0
    for o in game.near(a.x, a.y, 14, side=a.side):
        if o.side != a.side or not o.alive or o is a or o.z != a.z or o.vehicle is not None or o.ai.get("surgery") is not None:
            continue
        if max(abs(o.x - a.x), abs(o.y - a.y)) > 14 or not MED.at_aid_post(game, o):
            continue
        need = MED.needs_care(o.body) + (40 if MED.needs_surgery(o.body) else 0)
        if need > bs:
            bs, best = need, o
    if best is None:
        return 100                      # nobody on the stretchers: he waits at the post (the medics bring them)
    if dist(a, best) > 1.5:
        return path_step(game, a, best.x, best.y)
    if best.body.bleed_rate() > 0.3 and MED.can_help(game, a, best):
        return MED.first_aid(game, a, best)
    if MED.needs_surgery(best.body):
        return MED.begin_surgery(game, a, best) or 100
    return MED.first_aid(game, a, best) if MED.can_help(game, a, best) else 100


def wounded_act(game, a, vis) -> int | None:
    """The walking wounded head back to the aid station, and come back when they're mended."""
    if a.ai.get("to_aid") is None:
        return None
    from . import medical as MED
    if vis and min(dist(a, e) for e in vis) < 10:
        a.ai["wa_fight"] = game.turn
        return None                     # fight first
    if game.turn - a.ai.get("wa_fight", -99) < 8:
        return None                     # (and a few seconds more before he turns his back on them)
    if MED.at_aid_post(game, a):
        if a.is_player:
            from . import medevac as MV
            mended = MED.fit_for_duty(a) and not MV.needs_medical_attention(game)
        else:
            mended = MED.fit_for_duty(a)
        if mended:
            a.ai.pop("to_aid", None)
            a.ai.pop("at_aid", None)
            a.ai.pop("aid_since", None)
            if a.is_player:
                game.msg("Patch by patch you've come right. The doctor signs you back to your unit.", "good")
            elif game.rng.random() < 0.5:
                a.say(game.rng.choice(["Back to it.", "Right. Where's my squad?"]) if translate.in_english(a)
                      else "", game.turn, tone="talk")
            return None
        since = a.ai.setdefault("aid_since", game.turn)
        if game.turn - since > 1800 and not a.is_player:
            # not coming back to the line: the ambulance takes him down the road to the clearing station
            if a.squad is not None and a in a.squad.members:
                a.squad.members.remove(a)
                if a.squad.leader is a:
                    a.squad.leader = None
            if hasattr(game, "remove_actor"):
                game.remove_actor(a)
            return 100
        if a.is_player and T.DEFS[int(game.map.t[a.x, a.y])].key != "bed":
            cot = MED.cot_near(game, a.x, a.y, radius=8)
            if cot is not None and cot != (a.x, a.y) and T.DEFS[int(game.map.t[cot[0], cot[1]])].key == "bed":
                c = path_step(game, a, cot[0], cot[1], margin=12)
                if c:
                    return c
        fix_stance(game, a, 2)
        return 100
    post = MED.nearest_aid(game, a)
    if post is None:
        a.ai.pop("to_aid", None)
        return None
    return path_step(game, a, post[0], post[1], margin=30)


def officer_act(game, a, vis, sq) -> int | None:
    brain = game.brains[a.side]
    if brain.arty_cooldown > 0 or game.turn % 5 != a.id % 5:
        return None
    # need a radio: carry one or have the radioman adjacent
    has_radio = a.has_tool("radio") is not None
    if not has_radio and sq is not None:
        for mm in sq.members:
            if mm is not a and mm.active and mm.has_tool("radio") and dist(mm, a) <= 3:
                has_radio = True
                break
    if not has_radio:
        return None
    if a.role == "radioman" and sq is not None and any(mm.role == "officer" and mm.active for mm in sq.members):
        return None
    doc = NATIONS[a.nation]["doctrine"]
    if game.rng.random() > doc.get("arty", 0.7):
        return None
    clusters = brain.clusters(radius=7, min_size=3, max_age=60)
    if vis:
        local = [e for e in vis if e.side != a.side]
        if local:
            clusters.insert(0, (len(local), local[0].x, local[0].y, local))
    for weight, cx, cy, group in clusters:
        # danger close check
        danger_close = any(o.alive and abs(o.x - cx) + abs(o.y - cy) < 12 for o in game.near(cx, cy, 12, a.side))
        if danger_close and game.rng.random() > 0.08:
            continue
        ok = game.support.request_fire(a.side, cx, cy, caller=a)
        if ok:
            brain.arty_cooldown = 120
            from .skills import learn
            learn(game, a, "fire_mission", 1.0)
            a.say(phrase(game.rng, a.nation, "fire_mission"), game.turn, 4)
            return 300
    return None


def mortar_act(game, a, vis, sq) -> int | None:
    w = a.weapon
    brain = game.brains[a.side]
    if a.ammo_for(w) is None:
        # Out of mortar bombs: switch to sidearm/carbine instead of firing an empty tube
        alt = next((i for i in a.inv if i is not w and i.functional and i.t.kind == "gun" and
                    i.t.cat != "mortar" and (i.loaded > 0 or a.ammo_for(i) is not None)), None)
        if alt is not None:
            return A.wield(game, a, alt) or 100
        return None
    if sq is not None and getattr(sq.order, "roe", "free") == "hold":
        return None                               # (hold fire means the tube as well)
    # Enemies inside minimum mortar range: switch to sidearm or pull back
    close_vis = [e for e in vis if dist(a, e) < w.t.min_rng]
    if close_vis:
        alt = next((i for i in a.inv if i is not w and i.functional and i.t.kind == "gun" and
                    i.t.cat != "mortar" and (i.loaded > 0 or a.ammo_for(i) is not None)), None)
        if alt is not None:
            return A.wield(game, a, alt) or 100
        st = best_step(game, a, [(brain.safety, 1.0), (brain.flee, 0.8)])
        c = do_step(game, a, st)
        if c:
            return c
        return 100
    # Mortars cannot fire from cellars or under a roofed floor — step outside first
    m = game.map
    if a.z < 0 or (a.z == 0 and T.FLOOR[m.t[a.x, a.y]]):
        if a.z < 0:
            return None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                nx, ny = a.x + dx, a.y + dy
                if (dx or dy) and m.in_bounds(nx, ny) and m.walk[nx, ny] and not T.FLOOR[m.t[nx, ny]] and \
                        game.actor_at(nx, ny, 0) is None:
                    c_mv = A.move(game, a, dx, dy)
                    if c_mv:
                        return c_mv
        return None
    from .intelligence import radio_link, local_contacts
    cs = brain.clusters(radius=5, min_size=2, max_age=60) if radio_link(game, a) else []
    cs += [(1, e.x, e.y, [e]) for e in vis]
    if sq is not None:
        cs += [(1, c["x"], c["y"], [c]) for c in local_contacts(game, sq, 30)]
    for weight, cx, cy, group in cs:
        d = math.hypot(cx - a.x, cy - a.y)
        if w.t.min_rng <= d <= w.t.rng:
            if any(o.alive and abs(o.x - cx) + abs(o.y - cy) < 5 for o in game.near(cx, cy, 5, a.side)):
                continue
            fix_stance(game, a, 2)
            return A.fire(game, a, cx, cy)
    return None


def _backblast_hazard(game, a, tx, ty) -> bool:
    """True if firing a backblast rocket from (a.x, a.y) toward (tx, ty) would roast the shooter or a friend."""
    m = game.map
    if a.z == 0 and T.FLOOR[m.t[a.x, a.y]]:
        return True
    if a.z != 0:
        from .floors import tile_at as _ftile
        fd = _ftile(m, a.x, a.y, a.z)
        if fd is not None and fd.key not in ("roof_slate", "parapet"):
            return True
    ang = math.atan2(ty - a.y, tx - a.x)
    for step in (1, 2):
        bx, by = int(round(a.x - math.cos(ang) * step)), int(round(a.y - math.sin(ang) * step))
        behind = game.actor_at(bx, by, a.z)
        if behind is not None and behind.alive and behind.side == a.side:
            return True
    return False


def at_act(game, a, vis, sq) -> int | None:
    brain = game.brains[a.side]
    w = a.weapon
    # visible vehicles first
    vehs = [e for e in vis if getattr(e, "vt", None) is not None and not e.dead and not e.abandoned]
    if not vehs:
        cs = [c for c in brain.live_contacts(20, False) if c.kind in ("tank", "vehicle", "atgun")]
        if not cs:
            return None
        c = min(cs, key=lambda c: (c.x - a.x) ** 2 + (c.y - a.y) ** 2)
        if math.hypot(c.x - a.x, c.y - a.y) > 45:
            return None
        v = c.ref
        if v is None:
            return None
        if getattr(v, "side", None) == a.side:
            # an old sighting of a tank that's since been taken by our side
            from .familiar import mistakable
            if not mistakable(game, v, a.side) or max(abs(a.x - v.x), abs(a.y - v.y)) < 10:
                brain.contacts.pop(c.id, None) if hasattr(c, "id") else None
                if v.ai.get("captured"):
                    v.ai["recognised"] = max(v.ai.get("recognised", -1), game.turn + 240)
                return None
        if (v.x, v.y) != (c.x, c.y):
            # stalk toward where it was last seen
            return path_step(game, a, c.x, c.y) if max(abs(a.x - c.x), abs(a.y - c.y)) > 6 else None
        tx_est, ty_est = c.x, c.y
    else:
        v = min(vehs, key=lambda e: dist(a, e))
        tx_est, ty_est = v.x, v.y
    d = dist(a, v)
    in_range = d <= w.t.rng and d >= w.t.min_rng
    visible = v in vis
    if visible and not roe_allows(game, a, v):
        return None                               # (an ambush isn't sprung by the man with the rocket)
    # side/rear shots preferred (only inspect live facing when actually in sight — never leak unseen facing)
    if visible:
        rel = (octant(a.x - v.x, a.y - v.y) - v.facing) % 8
        good_angle = rel in (2, 3, 4, 5, 6)
    else:
        good_angle = False
    if visible and in_range and (good_angle or d < 10 or w.t.cat == "at_disposable" or game.rng.random() < 0.4):
        if w.t.backblast and _backblast_hazard(game, a, v.x, v.y):
            # Step clear of an enclosed room or a comrade directly behind the tube before firing
            m = game.map
            if a.z == 0:
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        nx, ny = a.x + dx, a.y + dy
                        if (dx or dy) and m.in_bounds(nx, ny) and m.walk[nx, ny] and not T.FLOOR[m.t[nx, ny]] and \
                                game.actor_at(nx, ny, 0) is None:
                            c_mv = A.move(game, a, dx, dy)
                            if c_mv:
                                return c_mv
            # Never blast yourself indoors if no safe outdoor step exists
            if a.z == 0 and T.FLOOR[m.t[a.x, a.y]]:
                return None
            if a.z != 0:
                from .floors import tile_at as _ftile
                fd = _ftile(m, a.x, a.y, a.z)
                if fd is not None and fd.key not in ("roof_slate", "parapet"):
                    return None
        fix_stance(game, a, 1 if w.t.cat != "at_rifle" else 2)
        if w.t.cat == "at_launcher" and w.loaded <= 0:
            return A.reload(game, a)
        if a.ai.get("at_aim") != v.id or aim_level(a, v.x, v.y) < 1:
            a.ai["at_aim"] = v.id
            a.aim_target = v.pos
            a.aim_turns = 1
            return aim_time(a, w.t)
        a.ai["at_aim"] = None
        return safe_fire(game, a, v.x, v.y, v)
    # stalk around the flank/rear (using contact coordinates when unseen, live facing only when visible)
    if visible:
        fvec = {0: (1, 0), 1: (1, -1), 2: (0, -1), 3: (-1, -1), 4: (-1, 0), 5: (-1, 1), 6: (0, 1), 7: (1, 1)}[v.facing]
        fx, fy = v.x + fvec[0] * 6, v.y + fvec[1] * 6
    else:
        fx, fy = a.x, a.y
    mp = brain.flank_map(("veh", v.id, tx_est // 3, ty_est // 3, a.side), tx_est, ty_est, fx, fy,
                         rmin=max(3, w.t.min_rng), rmax=max(8, int(w.t.rng * 0.8)))
    if mp is not None and int(mp.item(a.x, a.y)) > 0:
        st = best_step(game, a, [(mp, 1.0)], exposure_w=3.0)
        c = do_step(game, a, st)
        if c:
            fix_stance(game, a, 1)
            return c
    if visible and in_range and not (w.t.backblast and _backblast_hazard(game, a, v.x, v.y)):
        return safe_fire(game, a, v.x, v.y, v)
    return None


def sniper_act(game, a, vis, sq) -> int | None:
    shots = a.ai.get("shots_here", 0)
    brain = game.brains[a.side]
    if shots >= 3 or (a.hit_turn > game.turn - 5 and a.suppression > 30):
        # relocate to another concealed spot
        tgt = a.ai.get("reloc")
        if tgt is None or (a.x, a.y) == tgt:
            m = game.map
            best = None
            bs = -1e9
            for _ in range(30):
                x = a.x + game.rng.randint(-14, 14)
                y = a.y + game.rng.randint(-14, 14)
                if not m.in_bounds(x, y) or not m.walk[x, y]:
                    continue
                s = m.conceal[x, y] + m.pos_cover[x, y] - brain.exposure_at(x, y) * 30
                if s > bs:
                    bs, best = s, (x, y)
            a.ai["reloc"] = best
            tgt = best
        if tgt is not None and (a.x, a.y) != tgt:
            c = path_step(game, a, tgt[0], tgt[1])
            if c:
                fix_stance(game, a, 1)
                return c
        a.ai["shots_here"] = 0
        a.ai["reloc"] = None
    if vis:
        # snipers pick officers, gunners and radiomen
        pref = [e for e in vis if getattr(e, "vt", None) is None and e.active and
                (e.role in ("officer", "radioman", "squad_leader", "sniper") or contact_kind(e) in ("mg", "hmg"))]
        # (the one that matters most, and the nearer of two alike - not whoever he happened to see first)
        tgt = max(pref, key=lambda e: threat_value(e, a, game) / (1 + dist(a, e) / 60)) if pref else None
        if tgt is not None and not roe_allows(game, a, tgt):
            tgt = None
        if tgt is not None:
            w = a.weapon
            if w.loaded <= 0:
                return A.reload(game, a)
            want_st = 1 if a.z > 0 else 2
            fix_stance(game, a, want_st)
            lvl = aim_level(a, tgt.x, tgt.y)
            if lvl < max_aim(a, w.t):
                a.aim_turns = lvl + 1
                a.aim_target = tgt.pos
                return aim_time(a, w.t)
            a.ai["shots_here"] = shots + 1
            return safe_fire(game, a, tgt.x, tgt.y, tgt)
    return None


def flamer_act(game, a, vis, sq) -> int | None:
    w = a.weapon
    if w.loaded <= 0:
        return None
    m = game.map
    # Also roast enemy guns, open-top vehicles, and tanks in flame reach
    vehs = [e for e in vis if getattr(e, "vt", None) is not None and not e.dead and not e.abandoned
            and e.side != a.side and e.near(a.x, a.y) <= w.t.rng + 4]
    for v in sorted(vehs, key=lambda e: e.near(a.x, a.y)):
        if not roe_allows(game, a, v):
            continue
        if v.near(a.x, a.y) <= w.t.rng and not friends_in_line(game, a, v.x, v.y, cone=0.15):
            return A.fire(game, a, v.x, v.y, v)
    near = [e for e in vis if getattr(e, "vt", None) is None and e.active and dist(a, e) <= w.t.rng + 6]
    for e in near:
        d = dist(a, e)
        entrenched = m.pos_cover[e.x, e.y] > 40 or T.FLOOR[m.t[e.x, e.y]]
        if not roe_allows(game, a, e):
            continue
        if d <= w.t.rng and not friends_in_line(game, a, e.x, e.y, cone=0.15):
            return A.fire(game, a, e.x, e.y, e)
        if entrenched:
            c = path_step(game, a, e.x, e.y)
            if c:
                fix_stance(game, a, 1)
                return c
    return None


def fitter_act(game, a, near_enemy=999) -> int | None:
    """The motor pool's men go to the broken machine, not the other way round."""
    if near_enemy < 12:
        return None
    from . import maintenance as MT
    h = a.ai.get("helping")
    if h is not None:
        v = next((v for v in game.vehicles if v.id == h), None)
        if v is not None and v.near(a.x, a.y) <= 2 and MT.repairs(v):
            return 100
        a.ai.pop("helping", None)
    best = None
    for v in game.vehicles:
        if v.side != a.side or v.dead or v.abandoned or not MT.repairs(v):
            continue
        d = v.near(a.x, a.y)
        if d > 34:
            continue
        if best is None or d < best[0]:
            best = (d, v)
    if best is None:
        return None
    v = best[1]
    if v.near(a.x, a.y) <= 1:
        a.ai["helping"] = v.id
        return 100
    cells = set(v.cells())
    spots = [(cx + dx, cy + dy) for cx, cy in cells for dx in (-1, 0, 1) for dy in (-1, 0, 1)
             if (cx + dx, cy + dy) not in cells and game.map.in_bounds(cx + dx, cy + dy)
             and game.map.walk[cx + dx, cy + dy] and (cx + dx, cy + dy) not in game.vehicle_at]
    if not spots:
        return None
    tx, ty = min(spots, key=lambda q: max(abs(q[0] - a.x), abs(q[1] - a.y)))
    c = path_step(game, a, tx, ty)
    if c:
        fix_stance(game, a, 1)
    return c


def engineer_act(game, a, vis, sq) -> int | None:
    m = game.map
    # cut wire blocking the way
    if a.has_tool("wirecutters"):
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                x, y = a.x + dx, a.y + dy
                if m.in_bounds(x, y) and T.DEFS[int(m.t[x, y])].key == "wire" and game.rng.random() < 0.5:
                    return A.cut_wire(game, a, x, y)
    ch = a.find(lambda i: i.t.kind == "explosive")
    if ch is None:
        return None
    # target: enemy bunker positions (occupied embrasures) or vehicles within 12
    vehs = [e for e in vis if getattr(e, "vt", None) is not None and not e.dead and not e.abandoned
            and dist(a, e) < 12]
    tgt = None
    if vehs:
        v = vehs[0]
        # a tank is several tiles long: go for the nearest part of the hull, not its centre
        tgt = min(v.cells(), key=lambda c: max(abs(c[0] - a.x), abs(c[1] - a.y)))
        if v.near(a.x, a.y) <= 1:
            return A.place_charge(game, a, ch, tgt[0], tgt[1])
        # walk to a free tile beside that hull cell (the hull itself can't be stood on)
        side = next(((tgt[0] + dx, tgt[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                     if m.in_bounds(tgt[0] + dx, tgt[1] + dy) and m.walk[tgt[0] + dx, tgt[1] + dy]
                     and (tgt[0] + dx, tgt[1] + dy) not in game.vehicle_at), None)
        c = path_step(game, a, *(side or tgt))
        if c:
            fix_stance(game, a, 1)
        return c
    else:
        for e in vis:
            if getattr(e, "vt", None) is None and m.pos_cover[e.x, e.y] >= 45 and dist(a, e) < 14:
                tgt = e.pos
                break
    if tgt is None:
        return None
    if max(abs(a.x - tgt[0]), abs(a.y - tgt[1])) <= 1:
        return A.place_charge(game, a, ch, tgt[0], tgt[1])
    c = path_step(game, a, tgt[0], tgt[1])
    if c:
        fix_stance(game, a, 1)
    return c


def assistant_act(game, a, sq) -> int | None:
    """Feed the gunner: carry magazines or belts to him when he runs low."""
    from .ammo import sources
    for g in sq.members:
        if g is a or not g.active or g.weapon is None or g.weapon.t.kind != "gun":
            continue
        if g.weapon.t.cat not in ("lmg", "hmg"):
            continue
        if g.ammo_count(g.weapon) >= g.weapon.t.mag:
            continue
        mine = [m for m in sources(a, g.weapon) if (m.t.kind == "mag" and m.loaded > 0) or m.t.kind == "ammo"]
        if not mine:
            continue
        if dist(a, g) <= 1.5:
            it = mine[0]
            before = it.count
            a.invent.remove(it)
            if g.add_item(it) is None:
                received = before - it.count
                if a.add_item(it) is None:
                    game.map.add_item(a.x, a.y, it)
                if not received:
                    continue
            a.say(phrase(game.rng, a.nation, "ammo"), game.turn)
            return 150
        return path_step(game, a, g.x, g.y)
    return None


# ====================================================================== vehicles

VEH_RANGE = {"tank": 45, "td": 55, "spg": 50, "ltank": 35, "tankette": 25, "armcar": 30,
             "halftrack": 25, "truck": 0, "car": 20, "lc": 20, "amtrac": 25}


def vehicle_act(game, v) -> int:
    if v.dead:
        return 100
    if v.burning:
        from .vdamage import burn
        if burn(game, v):                         # (the fire, the crew's fight with it, the ammunition: vdamage)
            return 100
    if not v.active:
        return 100
    if v.ai.get("reload_turn") != game.turn:
        v.ai["reload_turn"] = game.turn
        v.reload = max(0, v.reload - 100 * max(0.4, v.crew / max(1, v.vt.crew))
                       * (0.5 + 0.5 * v.ai.get("fam", 1.0) if v.ai.get("captured") else 1.0))
    vis = update_actor_vision(game, v)
    brain = game.brains[v.side]
    for e in vis:
        from .intelligence import observe
        observe(game, v, e)
    sq = v.squad
    if sq is not None and vis:
        sq.last_contact = game.turn
    vt = v.vt
    from . import crew as C
    seat = C.player_seat(v)
    if not v.player_crewed:
        if v.ai.get("serial") is not None:
            from .landing import craft_act
            return craft_act(game, v)       # a boat of the landing table: its own run in, and out again
        # empty landing craft back off to the sea and leave
        if vt.vtype == "lc" and not v.passengers and v.ai.get("ramp"):
            return landing_craft_withdraw(game, v)
        # landing craft & transports
        if vt.vtype in ("lc", "amtrac", "truck", "halftrack", "car") and v.passengers:
            c = transport_act(game, v, vis)
            if c:
                return c
    if v.passengers and game.turn % 2 == 0:
        _volunteer_riders_tick(game, v, vis)
    if sq is not None and sq.order.kind == "mount" and v.vt.seats > 0 and not v.player_crewed:
        aim_turret(game, v, vis, None)
        return 100               # wait for the infantry to climb aboard
    # ---- shoot: every manned station on its own
    res, tgt = vehicle_gunnery(game, v, vis, sq)
    if res == "traverse":
        return 150 if not v.static else 250
    if res == "crank":
        from .vdamage import HAND_TRAVERSE
        return HAND_TRAVERSE
    aim_turret(game, v, vis, tgt)
    # ---- move: the driver, on the commander's word (yours, if you're the commander or at the wheel)
    if not v.mobile or not C.ai_manned(v, "driver"):
        return 100
    if seat in ("driver", "commander"):
        return 100
    if res == "main":
        return 100               # a short halt to fire
    return vehicle_move(game, v, vis, tgt)


def _roe_ok(v, sq, tgt) -> bool:
    if tgt is None or sq is None or getattr(sq.order, "roe", "free") == "free":
        return True
    d = max(abs(tgt.x - v.x), abs(tgt.y - v.y))
    under_fire = getattr(v, "suppression", 0) > 10 or v.hp < v.vt.hp * 0.9
    return d <= 4 or (sq.order.roe == "return" and (under_fire or d <= 10))


def _soft(e) -> bool:
    """A machine gun's business: men, and things without armour."""
    vt = getattr(e, "vt", None)
    if vt is None:
        return e.active
    return not e.dead and not e.abandoned and max(vt.armor) <= 8


def _designated(game, v, vis):
    """The commander's target, if it's still there to be shot at."""
    tid = v.ai.get("designated")
    if tid is None:
        return None
    for e in vis:
        if e.id == tid:
            if getattr(e, "vt", None) is not None and (e.dead or e.abandoned):
                break
            if getattr(e, "vt", None) is None and not e.active:
                break
            return e
    if game.turn - v.ai.get("designated_turn", game.turn) > 30:
        v.ai.pop("designated", None)
    return None


def vehicle_gunnery(game, v, vis, sq):
    """The gunner on the main gun and coax, each other machine gunner on his own gun.
    Returns (what happened, the main target): 'main', 'traverse', 'mg' or None."""
    from . import crew as C
    vt = v.vt
    if sq is not None and sq.order.kind == "mount" and vt.seats > 0 and not v.player_crewed:
        return None, None
    res = None
    des = _designated(game, v, vis)
    tgt, ammo = vehicle_choose_target(game, v, vis)
    if des is not None:
        tgt = des
        if getattr(des, "vt", None) is not None:
            ammo = "ap" if v.ap > 0 and not _soft(des) else ("he" if v.he > 0 else None)
        else:
            ammo = "he" if v.he > 0 and max(abs(des.x - v.x), abs(des.y - v.y)) > 3 else None
        if v.mount is not None and v.mount.flame:
            ammo = "flame" if max(abs(des.x - v.x), abs(des.y - v.y)) <= v.mount.rng else None
    hold = v.player_crewed and C.player_seat(v) == "commander" and v.ai.get("hold_fire")
    if hold and des is None:
        tgt = None
    if des is None and not _roe_ok(v, sq, tgt):
        tgt = None
    mg_cd = v.ai.setdefault("mg_cd", {})
    # the gunner: main gun, or the coax when the target's soft
    if tgt is not None and C.ai_manned(v, "gunner"):
        from . import vdamage as VD
        laid = True
        if VD.turreted(vt) and VD.traverse(v) == "power":
            # the turret comes round, an eighth of the way a second, before the gun (and the coax) can be laid on it
            aim_turret(game, v, vis, tgt)
            laid = (octant(tgt.x - v.x, tgt.y - v.y) - v.turret) % 8 in (0, 1, 7)
        if vt.main:
            want = octant(tgt.x - v.x, tgt.y - v.y)
            tr = VD.traverse(v)
            if not vt.turret or v.static or tr == "jammed":
                gun = v.turret if tr == "jammed" else v.facing
                diff = (want - gun) % 8
                if diff not in (0, 1, 7):
                    # traverse the hull / gun carriage - unless you're driving and haven't turned it
                    if C.player_seat(v) == "driver":
                        if v.ai.get("asked_turn", -99) < game.turn - 20:
                            v.ai["asked_turn"] = game.turn
                            side = "left" if diff <= 4 else "right"
                            game.msg(f"Gunner: 'Target {side}! Swing her {side}!'" +
                                     (" The turret's jammed!" if tr == "jammed" else ""), "radio")
                        tgt = None
                    elif not v.static and not (VD.can_move(v) and C.ai_manned(v, "driver")):
                        tgt = None                  # the gun can't be brought to bear: it waits for something in its arc
                    else:
                        step = 1 if diff <= 4 else -1
                        if game.turn_vehicle(v, v.facing + step):
                            if tr != "jammed":
                                v.turret = v.facing
                            return "traverse", tgt
                        tgt = None                  # hull blocked from turning: let MGs fire and vehicle_move reposition
            elif tr == "hand":
                diff = (want - v.turret) % 8
                if diff not in (0, 1, 7):
                    v.turret = (v.turret + (1 if diff <= 4 else -1)) % 8     # cranking the handwheel
                    return "crank", tgt
        if tgt is not None and laid:
            blocked = friends_in_line(game, v, tgt.x, tgt.y, cone=0.05) or VD.hull_in_lane(game, v, tgt.x, tgt.y, tgt)
            if not blocked and vt.main and v.gun_ok and v.reload <= 0 and ammo is not None:
                if vehicle_fire_main(game, v, tgt.x, tgt.y, tgt, ammo):
                    res = "main"
            idxs = C.mgs_for(v, "gunner")
            if res is None and idxs and not blocked and mg_can_hurt(v, idxs, tgt) and dist(v, tgt) < 45 \
                    and C.mg_arc_ok(v, idxs[0], tgt.x, tgt.y) and mg_cd.get("gunner", -1) < game.turn:
                if vehicle_fire_mg(game, v, tgt.x, tgt.y, tgt, idxs=idxs):
                    mg_cd["gunner"] = game.turn
                    res = "mg"
    # the other machine guns: each gunner finds his own work in his own arc
    for st in C.stations(vt):
        if st in ("gunner", "driver", "loader", "loader2", "commander") or not C.ai_manned(v, st):
            continue
        if mg_cd.get(st, -1) >= game.turn:
            continue
        idxs = C.mgs_for(v, st)
        if not idxs:
            continue
        cands = []
        if des is not None and mg_can_hurt(v, idxs, des):
            cands.append(des)                     # (what the commander points at, if the gun can do anything to it)
        if hold:
            cands = cands[:1]
        else:
            # each gunner on what his rounds will actually hurt: men, soft-skins, thin plate from the side
            # it's showing, an open top - not sparks off a Tiger's glacis
            graded = [(mg_can_hurt(v, idxs, e), e) for e in vis if e is not des]
            cands += [e for g_, e in sorted(((g_, e) for g_, e in graded if g_ > 0),
                                            key=lambda ge: (-ge[0], dist(v, ge[1])))]
        for e in cands[:6]:
            if dist(v, e) >= 40 or not C.mg_arc_ok(v, idxs[0], e.x, e.y):
                continue
            if e is not des and not _roe_ok(v, sq, e):
                continue
            if friends_in_line(game, v, e.x, e.y, cone=0.06):
                continue
            if vehicle_fire_mg(game, v, e.x, e.y, e, idxs=idxs):
                mg_cd[st] = game.turn
                res = res or "mg"
            break
    return res, tgt


SCAN = (0, 1, 0, -1, 2, 1, 0, -2, -1, 0, 1, -1)    # a gunner searching his arc, an eighth at a time


def aim_turret(game, v, vis, tgt):
    """Where the gun points between shots.  The gunner lays on his target, or on the most dangerous thing he can see,
    or toward where a hit just came from or where enemy armour is known to be; failing all of that he searches his
    sector of the enemy's side, and on the move the gun rides over the line of advance.  A powered turret swings an
    eighth of the way round a second, so a threat on the flank takes seconds to answer; nobody cranks a dead one
    round just to look about."""
    from . import crew as C
    from . import vdamage as VD
    t = game.turn
    if not VD.turreted(v.vt) or v.ai.get("slew_turn") == t or not C.ai_manned(v, "gunner") or \
            VD.traverse(v) != "power":
        return
    v.ai["slew_turn"] = t
    diff = (_turret_want(game, v, vis, tgt) - v.turret) % 8
    if diff:
        v.turret = (v.turret + (1 if diff <= 4 else -1)) % 8


def _turret_want(game, v, vis, tgt):
    """The octant the gunner wants the gun on now."""
    t = game.turn
    if tgt is not None:
        return octant(tgt.x - v.x, tgt.y - v.y)
    best, bs = None, 0.0
    for e in vis:
        if getattr(e, "vt", None) is not None:
            if e.dead or e.abandoned:
                continue
            s = 4.0 if contact_kind(e) in ("tank", "atgun") else 2.0
        else:
            if not e.active:
                continue
            s = 3.0 if e.role == "at_soldier" else 1.0
        s /= 1 + dist(v, e) / 30
        if s > bs:
            bs, best = s, e
    if best is not None:
        d = octant(best.x - v.x, best.y - v.y)
        v.ai["watch"] = (d, t + 25)                    # (and keeps watching there a while after it's gone)
        return d
    if v.ai.get("hit_dir") is not None and t - v.ai.get("hit_turn", -999) < 30:
        return v.ai["hit_dir"]
    watch = v.ai.get("watch")
    if watch is not None and watch[1] > t:
        return watch[0]
    cs = [c for c in armour_contacts(game, v.side) if max(abs(c.x - v.x), abs(c.y - v.y)) <= 70]
    if cs:
        c = min(cs, key=lambda c: (c.x - v.x) ** 2 + (c.y - v.y) ** 2)
        return octant(c.x - v.x, c.y - v.y)
    if v.ai.get("turret_front", -1) > t:
        return v.facing
    moving = v.moved_turn >= t - 2
    axis = v.ai.get("axis")
    if axis is None or axis[1] != t // 60:
        edge = game.home_edge(other_side(v.side))
        axis = v.ai["axis"] = (octant(*EDGE_VEC[edge]) if edge in EDGE_VEC else None, t // 60)
    base = axis[0]
    if base is None or (moving and (base - v.facing) % 8 in (3, 4, 5)):
        base = v.facing                                 # (nothing known, or driving away from the enemy's side)
    else:
        base += v.id % 3 - 1                            # a platoon's guns cover neighbouring arcs, not one
    off = SCAN[((t + v.id * 5) // 6 + v.id) % len(SCAN)]
    return (base + (max(-1, min(1, off)) if moving else off)) % 8


def armour_contacts(game, side):
    """The enemy tanks and guns the side knows of (once a turn, for every crew that asks)."""
    b = game.brains[side]
    c = b.__dict__.get("_armour")
    if c is None or c[0] != game.turn:
        c = b._armour = (game.turn, [c for c in b.live_contacts(20, False) if c.kind in ("tank", "atgun")])
    return c[1]


def vehicle_choose_target(game, v, vis):
    best = None
    bs = 0.0
    ammo = None
    mt = v.mount
    for e in vis:
        d = dist(v, e)
        if getattr(e, "vt", None) is not None:
            from .vdamage import can_hurt, worth_a_round
            if not worth_a_round(game, v, e):
                continue                          # a wreck, a tank burning, one its crew has left
            if mt is None:
                continue
            if mt.flame:
                if d <= mt.rng and v.ai.get("flame_fuel", 80) > 0:
                    s = (6.5 if (e.vt.open_top or e.static) else 4.5) / (1 + d / 20)
                    if s > bs:
                        bs, best, ammo = s, e, "flame"
                continue
            from .combat import vehicle_face
            if v.he > 0 and d > 3 and (_soft(e) or contact_kind(e) == "atgun"):
                # a gun behind its shield, a lorry: high explosive, not a solid shot through the canvas -
                # and the anti-tank gun before anything else that isn't a tank
                s = (7.0 if contact_kind(e) == "atgun" else 3.0) / (1 + d / 40)
                if s > bs:
                    bs, best, ammo = s, e, "he"
                continue
            face = vehicle_face(e, v.x, v.y)
            arm = e.vt.armor[min(face, 2)]
            pen = mt.ap_pen * max(0.6, 1 - d / (mt.rng * 3))
            if v.ap <= 0:
                # Heavy HE (105mm/122mm/152mm) can still wreck tracks/optics or crack armor when out of AP
                if v.he > 0 and mt.he_power >= 160 and d > 4:
                    s = 3.5 / (1 + d / 40)
                    if s > bs:
                        bs, best, ammo = s, e, "he"
                continue
            if pen < arm * 0.75 and not can_hurt(e, v.x, v.y, pen, d):
                continue                          # it'd bounce: hold the round for a flank shot or a softer target
            s = (8.0 if pen > arm * 0.9 else 1.5) / (1 + d / 40)
            if e.vt.vtype in ("tank", "td", "spg"):
                s *= 1.5
            if s > bs:
                bs, best, ammo = s, e, "ap"
        else:
            if not e.active:
                continue
            if mt is not None and mt.flame:
                if d <= mt.rng:
                    s = 4.0
                    if s > bs:
                        bs, best, ammo = s, e, "flame"
                continue
            inf_vis = [o for o in vis if getattr(o, "vt", None) is None and o.active]
            cluster = sum(1 for o in inf_vis if abs(o.x - e.x) <= 3 and abs(o.y - e.y) <= 3)
            fort = game.map.pos_cover[e.x, e.y] > 40 or T.FLOOR[game.map.t[e.x, e.y]]
            no_mg = not v.vt.mgs or v.mg_ammo <= 0
            danger_inf = e.role in ("at_soldier", "engineer")
            use_he = mt is not None and v.he > 0 and d > 2 and (
                cluster >= 2 or fort or contact_kind(e) in ("mg", "hmg", "atgun") or danger_inf or
                (no_mg and d <= 25))
            s = (1.0 + cluster * 0.8 + (2.4 if danger_inf else 0)) / (1 + d / 30)
            if use_he:
                s *= 1.6
            if s > bs:
                bs, best, ammo = s, e, ("he" if use_he else None)
    return best, ammo


def _pop_vehicle_smoke(game, v, threat=None) -> bool:
    """Fire the vehicle's smoke dischargers to break LOS when outgunned or penetrated."""
    if game.turn - v.ai.get("smoke_turn", -999) < 45:
        return False
    return A.pop_vehicle_smoke(game, v, threat=threat)


def outgunned(game, v, vis):
    """Armour or AT guns in sight that can kill this vehicle and that it can do nothing to from here."""
    from .combat import vehicle_face
    mt = v.mount
    worst, wd = None, 0.0
    thin = v.vt.armor[0] < 30
    for e in vis:
        if getattr(e, "vt", None) is None or e.dead or e.abandoned:
            continue
        is_gun = e.vt.vtype in ("atgun", "fieldgun", "aagun")
        if is_gun and not thin and mt is not None and v.he > 0 and v.gun_ok:
            continue                              # tanks with HE fight guns; thin-skins & HE-dry vehicles pull back
        emt = e.mount
        if emt is None or emt.flame or e.ap <= 0 or not e.gun_ok:
            continue
        d = dist(v, e)
        if d > emt.rng * 1.2:
            continue
        if emt.ap_pen * max(0.6, 1 - d / (emt.rng * 3)) < v.vt.armor[min(vehicle_face(v, e.x, e.y), 2)]:
            continue                              # he can't get through what we're showing him
        if not is_gun and mt is not None and not mt.flame and v.ap > 0 and v.gun_ok and \
                mt.ap_pen * max(0.6, 1 - d / (mt.rng * 3)) >= e.vt.armor[min(vehicle_face(e, v.x, v.y), 2)] * 0.75:
            continue                              # we can hurt him too: that's a fight
        if worst is None or d < wd:
            worst, wd = e, d
    return worst


def _seek_hull_down(game, v, tgt) -> int | None:
    """When halting to engage from open ground, nudge 1 tile behind a crest or low wall/wreck."""
    if not v.mobile or v.vt.static or v.vt.vtype in ("truck", "car", "lc") or game.turn - v.ai.get("hd_try", -99) < 8:
        return None
    m = game.map
    from . import vdamage as _VD
    if _VD.is_hull_down(game, v, tgt.x, tgt.y):
        return None
    cur_cov = max(m.cover_toward(v.x, v.y, tgt.x, tgt.y), float(m.pos_cover[v.x, v.y]))
    if cur_cov >= 35:
        return None
    v.ai["hd_try"] = game.turn
    e_arr = m.__dict__.get("elev")
    from .senses import los_clear
    best = None
    bs = cur_cov
    ox, oy = v.x, v.y
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            if dx == dy == 0:
                continue
            nx, ny = ox + dx, oy + dy
            if not m.in_bounds(nx, ny) or m.vcost[nx, ny] <= 0 or (nx, ny) in game.vehicle_at:
                continue
            cov = max(m.cover_toward(nx, ny, tgt.x, tgt.y), float(m.pos_cover[nx, ny]))
            # Reward sitting behind a crest/berm (higher tile ahead of the hull), not skylining atop a hilltop
            if e_arr is not None:
                tdx = 0 if tgt.x == nx else (1 if tgt.x > nx else -1)
                tdy = 0 if tgt.y == ny else (1 if tgt.y > ny else -1)
                step = 2 if max(v.size) >= 3 else 1
                ax, ay = nx + tdx * step, ny + tdy * step
                if m.in_bounds(ax, ay) and 0.35 <= float(e_arr[ax, ay]) - float(e_arr[nx, ny]) <= 2.2:
                    cov += 25.0
            if cov > bs + 12 and los_clear(game, nx, ny, tgt.x, tgt.y, high=True):
                bs, best = cov, (dx, dy)
    if best is not None:
        return game.try_move_vehicle(v, best[0], best[1])
    return None


def vehicle_move(game, v, vis, tgt) -> int:
    brain = game.brains[v.side]
    sq = v.squad
    vt = v.vt
    wheeled = vt.vtype in ("car", "truck", "armcar")
    # armour she can't hurt that can kill her: pop smoke if equipped, back out of sight, front toward threat
    if vt.vtype != "lc":
        big = outgunned(game, v, vis)
        og = v.ai.get("outgunned")
        if big is not None:
            v.ai["outgunned"] = (big.x, big.y, game.turn, big.id)
            _pop_vehicle_smoke(game, v, big)
            return vehicle_step_away(game, v, big)
        if v.smoke > 0 and game.turn - v.ai.get("hit_turn", -999) <= 2 and v.hp < v.vt.hp * 0.75:
            _pop_vehicle_smoke(game, v, tgt)
        if og is not None:
            c = brain.contacts.get(og[3]) if len(og) > 3 else None
            gone = c is None or c.ref is None or c.ref.dead or c.ref.abandoned
            if gone or game.turn - og[2] > 45 or max(abs(v.x - og[0]), abs(v.y - og[1])) > 60:
                v.ai.pop("outgunned", None)
            else:
                return face_the_threat(game, v, vis) or 100
    # retreat order: reverse toward home edge even when Order("retreat") has target=None
    if sq is not None and sq.order.kind == "retreat":
        dest = order_target(game, sq)
        if dest is None:
            _pop_vehicle_smoke(game, v, tgt)
            hm = brain.home
            if hm is not None and int(hm[v.x, v.y]) < BIG // 2:
                here_h = int(hm[v.x, v.y])
                cands = []
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        if dx == dy == 0:
                            continue
                        nx, ny = v.x + dx, v.y + dy
                        if game.map.in_bounds(nx, ny) and (nx, ny) not in game.vehicle_at:
                            val = int(hm[nx, ny])
                            if val < here_h:
                                cands.append((val, dx, dy))
                cands.sort()
                for _, dx, dy in cands[:4]:
                    c = game.try_move_vehicle(v, dx, dy, reverse=bool(tgt or vis))
                    if c is not None:
                        return c
            return face_the_threat(game, v, vis) or 100
    # autopilot commander's directed destination (aid-station drop-off, travel, errand, or chosen objective)
    ad = v.ai.get("auto_dest")
    if ad is not None:
        if not game.__dict__.get("autopilot") or game.player is None or game.player.vehicle is not v:
            v.ai.pop("auto_dest", None)
            if isinstance(ad, dict) and ad.get("orig_order") is not None and sq is not None:
                sq.order = ad["orig_order"]
            ad = None
    ad_kind = ad.get("kind") if isinstance(ad, dict) else None
    if ad_kind == "hold":
        return face_the_threat(game, v, vis) or 100
    direct_run = ad_kind in ("aid_dropoff", "travel", "errand")
    # hold at good range if engaging (skipped on urgent drop-off/travel runs; gunner still shoots defensively)
    if tgt is not None and not direct_run:
        d = dist(v, tgt)
        rng_want = VEH_RANGE.get(vt.vtype, 35)
        if d < 9 and getattr(tgt, "vt", None) is None and tgt.role in ("at_soldier", "engineer"):
            return vehicle_step_away(game, v, tgt)
        if d <= rng_want and (v.reload > 0 or game.rng.random() < 0.8):
            hd = _seek_hull_down(game, v, tgt)
            if hd is not None:
                return hd
            return face_the_threat(game, v, vis) or 100
    dest = None
    if isinstance(ad, dict) and ad.get("x") is not None and ad.get("y") is not None:
        dest = (int(ad["x"]), int(ad["y"]))
    elif sq is not None:
        dest = order_target(game, sq)
        if sq.members and sq.leader is not None and sq.leader.active and sq.kind not in ("tank", "ltank", "td", "spg") \
                and sq.leader.vehicle is not v:
            dest = sq.leader.pos
    if dest is None:
        return 100
    if max(abs(v.x - dest[0]), abs(v.y - dest[1])) <= (1 if direct_run else 3):
        return face_the_threat(game, v, vis) or 100
    if not direct_run and sq is not None and sq.kind in ("tank", "ltank", "td", "spg", "armcar", "halftrack") and \
            not v.passengers and waits_for_infantry(game, v, dest):
        return face_the_threat(game, v, vis) or 100
    crush = vt.crush
    wide = v.size[1] >= 2
    mp = brain.vehicle_map(dest[0], dest[1], crush, wheeled, wide=wide)
    if wide and (mp is None or int(mp[v.x, v.y]) >= BIG // 2):
        # no way through at full width: try the narrow way and squeeze where it can
        mp = brain.vehicle_map(dest[0], dest[1], crush, wheeled)
    if mp is None:
        return 100
    # places it recently couldn't fit into: try another line for a while
    avoid = v.ai.setdefault("avoid", {})
    for k in [k for k, t0 in avoid.items() if game.turn - t0 > 90]:
        del avoid[k]
    if avoid:
        # (the only way on was one of them: without this she'd sit at the corner until the war ended)
        alt = brain.vehicle_detour(dest[0], dest[1], crush, wheeled, wide, avoid)
        if alt is not None and int(alt[v.x, v.y]) < BIG // 2:
            mp = alt
    if hasattr(mp, "prepare"):
        mp.prepare(v.x, v.y, 1)
    here = int(mp[v.x, v.y]) + brain.exposure_at(v.x, v.y) * 2
    reversing = sq is not None and sq.order.kind == "retreat" and bool(vis or tgt)
    steps = []
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            if dx == dy == 0:
                continue
            x, y = v.x + dx, v.y + dy
            if not game.map.in_bounds(x, y):
                continue
            val = int(mp[x, y])
            if val >= BIG // 2:
                continue
            ov = game.vehicle_at.get((x, y))
            if ov is not None and ov is not v:
                continue
            if (x, y) in avoid:
                continue
            o = game.soldier_at.get((x, y))
            if o is not None and (o.downed if o.side == v.side else not o.downed) or \
                    (o is not None and o.is_player):
                continue                              # (our men on their feet scramble clear: try_move_vehicle)
            # prefer to keep the front toward the enemy
            val += brain.exposure_at(x, y) * 2
            val += game.rng.random()
            if val < here:
                steps.append((val, dx, dy))
    steps.sort()
    for val, dx, dy in steps[:4]:
        c = game.try_move_vehicle(v, dx, dy, reverse=reversing)
        if c is not None:
            return c
        avoid[(v.x + dx, v.y + dy)] = game.turn
    if steps:
        # boxed in: back up a tile and try another line
        v.stuck += 1
        if v.stuck > 2:
            fx, fy = FACING_VEC[v.facing]
            c = game.try_move_vehicle(v, -fx, -fy, reverse=True)
            if c is not None:
                return c
    return 100


def waits_for_infantry(game, v, dest) -> bool:
    """Tanks go forward with the infantry, not ahead of it: alone in the hedges or the streets a tank is blind
    and the first man with a Panzerfaust or a PIAT kills it.  A tank more than a hundred yards ahead of the
    nearest of our own riflemen going the same way halts until they come up."""
    t = game.turn
    ck = v.ai.get("inf_wait")
    if ck is not None and ck[0] == t // 4:
        return ck[1]
    if not J.combined_arms(game, v):
        v.ai["inf_wait"] = (t // 4, False)        # a commander who sends the armour on alone
        return False
    dv = max(abs(v.x - dest[0]), abs(v.y - dest[1]))
    best = None
    for q in game.squads:
        if q.side != v.side or q.kind in ("tank", "ltank", "td", "spg", "mortar", "hq", "staff", "rear", "aid", "supply") or q.gone or \
                q.__dict__.get("convoy") or not q.members:
            continue
        if q.order.kind in ("defend", "dig", "ambush", "retreat", "resupply") and q.arrived:
            continue
        anc = q.anchor()
        if anc is None or max(abs(anc[0] - v.x), abs(anc[1] - v.y)) > 35:
            continue
        di = max(abs(anc[0] - dest[0]), abs(anc[1] - dest[1]))
        if best is None or di < best:
            best = di
    wait = best is not None and dv < best - 12 and game.turn - v.ai.get("hit_turn", -999) > 20
    v.ai["inf_wait"] = (t // 4, wait)
    return wait


def face_the_threat(game, v, vis=None) -> int | None:
    """Halted, turn front armour toward whatever can knock it out (armour, AT guns, AT infantry, or last hit)."""
    if v.vt.static or v.moved_turn >= game.turn - 1 or game.turn % 3:
        return None
    want = None
    cs = [c for c in armour_contacts(game, v.side) if max(abs(c.x - v.x), abs(c.y - v.y)) <= 70]
    if cs:
        c = min(cs, key=lambda c: (c.x - v.x) ** 2 + (c.y - v.y) ** 2)
        want = octant(c.x - v.x, c.y - v.y)
    elif vis:
        at_inf = [e for e in vis if getattr(e, "vt", None) is None and e.active and e.role in ("at_soldier", "engineer")]
        if at_inf:
            e = min(at_inf, key=lambda e: dist(v, e))
            want = octant(e.x - v.x, e.y - v.y)
    if want is None and v.ai.get("hit_dir") is not None and game.turn - v.ai.get("hit_turn", -999) < 25:
        want = v.ai["hit_dir"]
    if want is None:
        return None
    diff = (want - v.facing) % 8
    # Box-armoured heavy tanks (Tiger/KV-1: thick side armour) benefit from angling ±45°; front-heavy tanks square up.
    box_heavy = v.vt.armor[0] >= 75 and v.vt.armor[1] >= v.vt.armor[0] * 0.65
    if box_heavy:
        if diff in (1, 7):
            return None
        if diff == 0:
            step = (v.facing + (1 if v.id % 2 else -1)) % 8
            return 150 if game.turn_vehicle(v, step) else None
    elif diff == 0:
        return None
    step = (v.facing + (1 if diff <= 4 else -1)) % 8
    return 150 if game.turn_vehicle(v, step) else None


def vehicle_step_away(game, v, threat) -> int:
    if not v.mobile:
        return 100
    # If flanked from the side/rear, swing frontal armour toward the threat before reversing out
    want = octant(threat.x - v.x, threat.y - v.y)
    diff = (want - v.facing) % 8
    if diff not in (0, 1, 7):
        step = (v.facing + (1 if diff <= 4 else -1)) % 8
        if game.turn_vehicle(v, step):
            return 150
    cands = []
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            x, y = v.x + dx, v.y + dy
            if (dx or dy) and game.map.in_bounds(x, y):
                d = math.hypot(x - threat.x, y - threat.y)
                if d > dist(v, threat):
                    cands.append((-d, dx, dy))
    cands.sort()
    for _, dx, dy in cands[:4]:
        c = game.try_move_vehicle(v, dx, dy, reverse=True)
        if c is not None:
            return c
    return 100


def _volunteer_riders_tick(game, v, vis) -> None:
    """Volunteer tank-desant / hitched riders intelligently hop off on close contact, arrival, or wrong heading."""
    near_enemy = min((dist(v, e) for e in vis if getattr(e, "alive", True)), default=999.0)
    enclosed = v.vt.seats > 0
    hot = v.burning or v.hp < v.vt.hp * 0.4 or (game.turn - v.ai.get("hit_turn", -999) <= 2) or \
        (near_enemy < (10 if enclosed else 18))
    dropped_hot = dropped_goal = 0
    for a in list(v.passengers):
        if a.is_player or not a.alive:
            continue
        vr = a.ai.get("vol_ride")
        if not isinstance(vr, dict) or vr.get("vid") != v.id:
            continue
        age = game.turn - vr.get("since", game.turn)
        if hot:
            if A.exit_vehicle(game, a) is not None:
                a.ai.pop("vol_ride", None)
                dropped_hot += 1
            continue
        goal = None
        if a.squad is not None:
            goal = order_target(game, a.squad)
        if goal is None:
            goal = vr.get("goal")
        if goal is not None:
            d = math.hypot(goal[0] - v.x, goal[1] - v.y)
            best = vr.get("best")
            if best is None or d < best:
                vr["best"] = best = d
            arrived = age >= 5 and d <= 14
            wrong_way = age >= 25 and best is not None and d > best + 14
            if arrived or wrong_way:
                if A.exit_vehicle(game, a) is not None:
                    a.ai.pop("vol_ride", None)
                    dropped_goal += 1
                continue
        if not v.mobile and age >= 15:
            if A.exit_vehicle(game, a) is not None:
                a.ai.pop("vol_ride", None)
                dropped_goal += 1
    p = game.player
    if p is not None and p.vehicle is v:
        if dropped_hot:
            who = "The rider jumps" if dropped_hot == 1 else f"{dropped_hot} riders jump"
            game.msg(f"{who} off the {v.vt.name} into cover!", "info")
        elif dropped_goal:
            who = "A rider hops" if dropped_goal == 1 else f"{dropped_goal} riders hop"
            game.msg(f"{who} down off the {v.vt.name} to rejoin their section.", "info")


def transport_act(game, v, vis) -> int | None:
    """Carry passengers toward the objective; dismount on contact or arrival."""
    vt = v.vt
    m = game.map
    sq = v.squad
    if sq is not None and sq.order.kind == "mount" and vt.vtype != "lc":
        return 100                 # loaded and waiting for the word
    dest = order_target(game, sq) if sq is not None else None
    near_enemy = min((dist(v, e) for e in vis), default=999)
    arrived = dest is not None and max(abs(v.x - dest[0]), abs(v.y - dest[1])) < 12
    if vt.vtype == "lc":
        # landing craft: keep going until shallow water blocks us, then drop the ramp
        ahead_blocked = True
        mp = game.brains[v.side].vehicle_map(dest[0], dest[1], 0, False) if dest else None
        shallow = m.water[v.x, v.y] <= 1
        stuck = v.stuck > 2
        if shallow or stuck or v.ai.get("ramp"):
            if not v.ai.get("ramp"):
                v.ai["ramp"] = game.turn
                game.msg_near(v.x, v.y, "The ramp slams down!", "warn")
                game.emit_sound(v.x, v.y, 60, "ramp", "a landing craft ramp dropping", v.side, v)
            game.disembark_all(v, automatic=True)
            return 100
        # move toward the beach through water
        return landing_craft_step(game, v)
    lp = v.ai.get("last_pos")
    if lp is None or (lp[0], lp[1]) != (v.x, v.y):
        v.ai["last_pos"] = lp = (v.x, v.y, game.turn)
    idle = game.turn - lp[2] > 60 and v.passengers              # (no way on for a minute: out and walk)
    if near_enemy < 22 or arrived or v.hp < vt.hp * 0.6 or idle:
        game.disembark_all(v, automatic=True)
        return 150
    return None


def landing_craft_step(game, v) -> int:
    m = game.map
    from .vdamage import can_move
    if not can_move(v):
        v.stuck += 1                     # dead in the water: the ramp goes down where she lies
        return 100
    edge = game.home_edge(v.side)
    step = {"N": (0, 1), "S": (0, -1), "W": (1, 0), "E": (-1, 0)}.get(edge, (0, 1))
    tries = [step, (step[0] + (step[1] != 0), step[1] + (step[0] != 0)),
             (step[0] - (step[1] != 0), step[1] - (step[0] != 0))]
    ahead = max(v.size) // 2 + 1                   # (the water in front of her bow, not under her own hull)
    for dx, dy in tries:
        x, y = v.x + dx * ahead, v.y + dy * ahead
        if not m.in_bounds(x, y):
            continue
        if T.DEFS[int(m.t[x, y])].key == "hedgehog":
            # ripped open on the obstacles
            if game.rng.random() < 0.15:
                hit_vehicle(game, v, 100, 40, x, y, None, "a beach obstacle", kind="ap", face=0)
            continue
        if m.water[x, y] >= 1:
            c = game.try_move_vehicle(v, dx, dy)
            if c is not None:                      # (only a move that happened counts as getting in)
                v.stuck = 0
                return c
    v.stuck += 1                                   # aground, or boxed in: the ramp goes down (at 2)
    return 100


def landing_craft_withdraw(game, v) -> int:
    from .vdamage import can_move
    if not can_move(v):
        return 100                       # she's going nowhere: a wreck in the surf
    edge = game.home_edge(v.side)
    step = {"N": (0, -1), "S": (0, 1), "W": (-1, 0), "E": (1, 0)}.get(edge, (0, -1))
    x, y = v.x + step[0], v.y + step[1]
    m = game.map
    gap = {"N": v.y, "S": m.h - 1 - v.y, "W": v.x, "E": m.w - 1 - v.x}.get(edge, 99)
    if not m.in_bounds(x, y) or gap <= max(v.size):
        game.lift_vehicle(v)                 # her stern's at the edge of the map: off she goes
        v.dead = True
        v.x = v.y = -1
        return 100
    if m.water[x, y] >= 1 and game.vehicle_at.get((x, y)) in (None, v):
        return game.move_vehicle(v, step[0], step[1], reverse=True)
    return 100
