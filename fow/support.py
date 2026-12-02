"""Off-map artillery, naval gunfire and air power."""
from __future__ import annotations

from typing import Any

import math

from . import tiles as T
from .combat import hit_actor, hit_vehicle
from .constants import SIDES, other_side
from .data.nations import equip_sources
from .data.vehicles import AIRCRAFT, BATTERIES


def available(pool: dict, nation: str, year: float):
    srcs = equip_sources(nation, year) + [nation]
    out = [t for t in pool.values() if any(s in t.nations for s in srcs) and t.years[0] <= year < t.years[1]]
    return out


class FireMission:
    def __init__(self, side, battery, x, y, fire_turn, caller, rounds, spread, bias):
        self.side = side
        self.battery = battery
        self.x = x
        self.y = y
        self.fire_turn = fire_turn
        self.caller = caller
        self.rounds = rounds
        self.spread = spread
        self.bias = bias


class Aircraft:
    squadron: Any
    drop_id: Any
    skysea_id: Any
    kind: str
    torpedo: bool
    smoke_marked: bool

    def __init__(self, at, side, nation, x, y, tx, ty, mode):
        self.at = at
        self.side = side
        self.nation = nation
        self.x = float(x)
        self.y = float(y)
        self.tx = tx
        self.ty = ty
        self.mode = mode          # strafe, dive, bomb, carpet, recon
        self.hp = at.hp
        self.dead = False
        self.done = False
        ang = math.atan2(ty - y, tx - x)
        self.dx = math.cos(ang)
        self.dy = math.sin(ang)
        self.attacked = False
        self.bombs = [list(b) for b in at.bombs]
        self.rockets = [list(r) for r in at.rockets]
        self.passes = 0

    @property
    def glyph(self):
        a = math.atan2(self.dy, self.dx)
        o = int(round(a / (math.pi / 2))) % 4
        return "►▼◄▲"[o]


class Support:
    def __init__(self, game):
        self.game = game
        th = game.theatre
        self.arty_level = dict(th["arty"])
        self.air_level = dict(th["air"])
        self.missions = {s: 0.0 for s in SIDES}
        self.queue: list[FireMission] = []
        self.aircraft: list[Aircraft] = []
        self.next_sortie = {s: game.turn + game.rng.randint(120, 600) for s in SIDES}
        self.batteries = {}
        for s in SIDES:
            nat = game.side_nation(s)
            bats = [b for b in available(BATTERIES, nat, game.year) if b.freq > 0]
            self.batteries[s] = bats
            self.missions[s] = 1 + 3 * self.arty_level.get(s, 0.5)
        self.planes = {s: [p for p in available(AIRCRAFT, game.side_nation(s), game.year)] for s in SIDES}

    # ------------------------------------------------------------ artillery: real batteries (fires.py)
    @property
    def fires(self):
        g = self.game
        f = g.__dict__.get("fires")
        if f is None:
            from .fires import Fires
            f = g.fires = Fires(g)
        return f

    def request_fire(self, side, x, y, caller=None, battery=None, rounds=None, delay=None,
                     silent=False, smoke=False) -> bool:
        """A call for fire: a battery that can reach and is free takes it, and fires the rounds it has."""
        return self.fires.call(self.game, side, x, y, caller=caller, rounds=rounds, delay=delay, silent=silent,
                               smoke=smoke) is not None

    def barrage(self, side, x, y, radius, rounds, delay=0, naval=False, kinds=None):
        """A scheduled bombardment (preparation, harassing fire, or the navy offshore): every battery in range
        that's free takes a share."""
        return self.fires.barrage(self.game, side, x, y, radius, rounds, delay, naval, kinds=kinds)

    def update(self):
        g = self.game
        rng = g.rng
        self.fires.update(g)
        if g.sector is not None and g.turn % 10 == 0:
            self.missions = {s: float(len(self.fires.ready(g, s))) for s in SIDES}    # (batteries free, for anyone asking)
        # air (at sea, the aircraft that come are the ones the war at sea sends: aboard.py)
        for s in SIDES:
            if g.__dict__.get("domain") == "aboard":
                self.next_sortie[s] = g.turn + 600
                continue
            if g.turn >= self.next_sortie[s]:
                lvl = self.air_level.get(s, 0.3) * (g.strategic.support_mult(s, "air", g.sector)
                                                     if g.strategic else 1.0)
                pol = g.__dict__.get("politics") or {}
                if pol.get("side") == s and pol.get("air"):
                    lvl *= 1.5              # political priority: the squadrons look to this front
                gap = max(200, int(1400 * max(0.1, 1.2 - lvl)) + rng.randint(200, 900))
                if pol.get("side") == s and pol.get("air"):
                    gap = max(120, int(gap * 0.65))
                self.next_sortie[s] = g.turn + gap
                if g.weather not in ("fog", "sandstorm") and rng.random() < lvl:
                    if g.__dict__.get("landing") is not None:
                        from .landing import sortie_gate
                        if not sortie_gate(g, s):
                            continue          # turned back over the fleet, or gone for the ships instead
                    self.launch_sortie(s)
        self.update_aircraft()

    # ------------------------------------------------------------ air
    def launch_sortie(self, side, target=None, roles=None, quiet=False):
        g = self.game
        from .weather import flight_factor
        if flight_factor(g) < .25:
            if not quiet and side == g.player.side:
                g.msg("Radio: 'Flying suspended. Weather has closed the field.'", "radio")
            return False
        rng = g.rng
        night = g.is_night()
        # a squadron with aircraft on the ground, fuelled and armed: what flies is what it has
        sqn = self.fires.squadron_for(g, side, roles, night)
        if sqn is None:
            if not quiet and side == g.player.side and target is not None:
                g.msg("Radio: 'Negative on air - nothing's available. Every squadron's up or refuelling.'", "radio")
            return False
        at = sqn.at
        # pick a target: the densest known enemy cluster, sometimes a mistake
        brain = g.brains[side]
        cl = brain.clusters(radius=8, min_size=2, max_age=60)
        # Smoke near the target marks the ground for the pilots: tighter run, less chance of misidentification
        m = g.map
        smoke_marked = False
        if target is not None:
            tx, ty = target
            x0, x1 = max(0, int(tx) - 6), min(m.w, int(tx) + 7)
            y0, y1 = max(0, int(ty) - 6), min(m.h, int(ty) + 7)
            if x1 > x0 and y1 > y0 and float(m.smoke[x0:x1, y0:y1].max()) >= 0.45:
                smoke_marked = True
        else:
            if cl:
                _, tx, ty, _ = cl[0]
            else:
                # hunt along the enemy's side of the map
                e_edge = g.home_edge(other_side(side))
                tx, ty = g.random_point_near_edge(e_edge, depth=0.35)
            x0, x1 = max(0, int(tx) - 6), min(m.w, int(tx) + 7)
            y0, y1 = max(0, int(ty) - 6), min(m.h, int(ty) + 7)
            if x1 > x0 and y1 > y0 and float(m.smoke[x0:x1, y0:y1].max()) >= 0.45:
                smoke_marked = True
            if not smoke_marked and rng.random() < 0.15:
                # misidentification: the pilot picks the wrong hedgerow
                tx += rng.randint(-40, 40)
                ty += rng.randint(-30, 30)
        tx = max(2, min(m.w - 3, tx))
        ty = max(2, min(m.h - 3, ty))
        # they come from their airfield's direction (from the runway itself, if it's on this map)
        here = (g.sector.x, g.sector.y)
        if sqn.sec == here:
            field = next((r for r in (getattr(m, "gen_positions", None) or []) if r.get("kind") == "airfield"
                          and r.get("side") == side), None)
            sx, sy = (field["x"], field["y"]) if field else (m.w // 2, m.h // 2)
            ang = math.atan2(ty - sy, tx - sx)
        else:
            ex, ey, _d = self.fires.bearing_point(g, sqn.sec, None)
            ang = math.atan2(ty - ey, tx - ex)
            sx = tx - math.cos(ang) * (m.w * 0.8)
            sy = ty - math.sin(ang) * (m.h * 0.8)
        role = at.role
        mode = {"fighter": "strafe", "fighterbomber": rng.choice(["strafe", "bomb"]),
                "divebomber": "dive", "attacker": "strafe", "bomber": "bomb", "heavybomber": "carpet",
                "nightbomber": "bomb"}.get(role, "strafe")
        n = 1
        if role in ("fighterbomber", "fighter", "attacker") and rng.random() < 0.6:
            n = 2
        if role in ("bomber",):
            n = rng.randint(2, 3)
        if role == "heavybomber":
            n = rng.randint(3, 6)
        n = max(1, min(n, sqn.ready(g.turn)))
        spread_xy = 2.0 if smoke_marked else 4.0
        for i in range(n):
            off = (rng.uniform(-spread_xy, spread_xy), rng.uniform(-spread_xy, spread_xy))
            ac = Aircraft(at, side, g.side_nation(side), sx + off[0] - i * 6 * math.cos(ang),
                          sy + off[1] - i * 6 * math.sin(ang), tx + off[0] * (1.2 if smoke_marked else 2.0),
                          ty + off[1] * (1.2 if smoke_marked else 2.0), mode)
            ac.squadron = sqn.id
            ac.smoke_marked = smoke_marked
            self.aircraft.append(ac)
        self.fires.sortie_out(g, sqn, n)
        if side == g.player.side and target is not None and not quiet:
            g.msg(f"Radio: '{n} {at.name}{'s' if n > 1 else ''} of {sqn.name.split(' (')[0]} on the way.'", "radio")
        friendly = side == g.player.side
        g.audio("aircraft", g.player.x, g.player.y, 58)
        if at.siren and not friendly:
            g.audio("stuka", tx, ty, 90)
        if not quiet:
            g.msg(f"You hear {at.sound} - {'friendly' if friendly else 'enemy'} aircraft!"
                  if g.player.body.deaf <= 0 else "Something roars overhead.", "warn" if not friendly else "radio")
        if at.siren and not friendly:
            g.msg("A rising, unearthly wail - a Stuka is diving!", "death")
        return True

    def update_aircraft(self):
        g = self.game
        m = g.map
        keep = []
        for ac in self.aircraft:
            if ac.done:
                continue
            spd = ac.at.speed
            for _ in range(spd):
                ac.x += ac.dx
                ac.y += ac.dy
                dtt = math.hypot(ac.tx - ac.x, ac.ty - ac.y)
                if not ac.attacked and dtt < (7 if ac.mode in ("strafe",) else 2):
                    self.attack(ac)
                    ac.attacked = True
            # AA fire at the aircraft
            if 0 <= ac.x < m.w and 0 <= ac.y < m.h:
                self.aa_fire(ac)
            if ac.dead:
                q = self._squadron(ac)
                if q is not None:
                    self.fires.plane_lost(g, q)
                continue
            # left the map: home to its airfield
            if (ac.x < -40 or ac.x > m.w + 40 or ac.y < -40 or ac.y > m.h + 40) and ac.attacked:
                ac.done = True
                q = self._squadron(ac)
                if q is not None:
                    self.fires.plane_back(g, q)
                continue
            keep.append(ac)
        self.aircraft = keep

    def clear_air(self):
        """You've gone elsewhere: whatever was overhead flies home as usual, off-screen."""
        for ac in self.aircraft:
            if ac.dead or getattr(ac, "done", False):
                continue
            q = self._squadron(ac)
            if q is not None:
                self.fires.plane_back(self.game, q)
        self.aircraft = []

    def _squadron(self, ac):
        sid = getattr(ac, "squadron", None)
        if sid is None:
            return None
        return next((q for q in self.fires.squadrons if q.id == sid), None)

    def attack(self, ac):
        g = self.game
        rng = g.rng
        at = ac.at
        tx, ty = int(ac.tx), int(ac.ty)
        if ac.mode == "drop":
            from .agents import drop_now
            drop_now(g, ac)                       # containers on parachutes, if the lights are there
            return
        if ac.mode in ("strafe",) or (ac.mode == "bomb" and not ac.bombs):
            # a line of fire along the flight path
            for dmg, rng_t, rounds in at.guns:
                for i in range(rounds):
                    k = rng.uniform(-8, 8)
                    x = int(round(tx + ac.dx * k + rng.gauss(0, 1.2)))
                    y = int(round(ty + ac.dy * k + rng.gauss(0, 1.2)))
                    self.air_round(ac, x, y, dmg, at.cannon_pen if dmg >= 90 else 0)
            g.emit_sound(tx, ty, 90, "aircraft", f"a {at.name} strafing", ac.side, None)
        if ac.rockets:
            r_spread = 3 if getattr(ac, "smoke_marked", False) else 5
            for r in ac.rockets:
                pen, power, count = r
                for _ in range(count):
                    x = tx + rng.randint(-r_spread, r_spread)
                    y = ty + rng.randint(-r_spread, r_spread)
                    g.schedule_shell(x, y, 1, power, 3, 20, 22, None, f"a rocket from a {at.name}",
                                     whistle=False, side=ac.side, pen=pen)
                r[2] = 0
            ac.rockets = []
        if ac.bombs:
            s_mult = 0.65 if getattr(ac, "smoke_marked", False) else 1.0
            for b in ac.bombs:
                power, radius, count = b
                for _ in range(count):
                    if ac.mode == "carpet":
                        k = rng.uniform(-25, 25)
                        x = int(tx + ac.dx * k + rng.gauss(0, 6 * s_mult))
                        y = int(ty + ac.dy * k + rng.gauss(0, 6 * s_mult))
                    elif ac.mode == "dive":
                        x = int(tx + rng.gauss(0, 2.5 * s_mult))
                        y = int(ty + rng.gauss(0, 2.5 * s_mult))
                    else:
                        x = int(tx + rng.gauss(0, 6 * s_mult))
                        y = int(ty + rng.gauss(0, 6 * s_mult))
                    g.schedule_shell(x, y, rng.randint(1, 3), power, radius, int(power / 8), 26, None,
                                     f"a bomb from a {at.name}", whistle=True, side=ac.side,
                                     sound="the whistle of falling bombs")
                b[2] = 0
            ac.bombs = []

    def air_round(self, ac, x, y, dmg, pen):
        g = self.game
        m = g.map
        if not m.in_bounds(x, y):
            return
        rng = g.rng
        # Check exposed upper-floor (roof/parapet) occupants top-down first so ground/cellar actors don't mask them
        from .floors import tile_at as _ftile
        a = None
        best_z = 0
        for (ux, uy, uz), o in (getattr(g, "soldier_at_z", None) or {}).items():
            if (ux, uy) == (x, y) and uz > best_z and o.alive:
                fd = _ftile(m, x, y, uz)
                if fd is not None and fd.key in ("roof_slate", "parapet"):
                    a = o
                    best_z = uz
        if a is None:
            a = g.soldier_at.get((x, y))
        if a is not None and a.alive and a.z >= 0:
            st = 2 if a.downed else a.stance
            chance = {0: 0.55, 1: 0.45, 2: 0.4}[st] * (1 - m.pos_cover[x, y] / 140)
            if a.z == 0 and (T.FLOOR[m.t[x, y]] or T.TALL[m.t[x, y]]):
                chance *= 0.35    # roofs and canopy
            if rng.random() < chance:
                hit_actor(g, a, dmg * 0.6, "gunshot", None, f"{ac.at.name} gunfire")
        v = g.vehicle_at.get((x, y))
        if v is not None and not v.dead:
            hit_vehicle(g, v, pen or 12, dmg, x, y, None, f"{ac.at.name} cannon", kind="ap" if pen else "bullet",
                        face=3)
        # suppression everywhere near the line (cellars are sheltered)
        for o in g.near(x, y, 2):
            if o.z >= 0:
                o.suppression = min(100.0, o.suppression + 6)
        g.effect_explosion(x, y, 0)

    def aa_fire(self, ac):
        g = self.game
        m = g.map
        rng = g.rng
        enemy = other_side(ac.side)
        # dedicated AA guns (must have working gun and ammunition)
        for v in g.vehicles:
            if v.side != enemy or not v.active or not v.vt.aa or not v.gun_ok:
                continue
            if v.he <= 0 and v.ap <= 0 and v.mg_ammo <= 0:
                continue
            d = math.hypot(v.x - ac.x, v.y - ac.y)
            if d < 60 and rng.random() < 0.5:
                if v.he > 0:
                    v.he -= 1
                elif v.ap > 0:
                    v.ap -= 1
                elif v.mg_ammo > 0:
                    v.mg_ammo = max(0, v.mg_ammo - 10)
                g.emit_sound(v.x, v.y, 85, "cannon", "the pom-pom of flak", v.side, v)
                if rng.random() < 0.10 * (1 - d / 80):
                    ac.hp -= rng.uniform(30, 80)
        # machine guns in the open blaze away (must be loaded, unjammed, and not inside a closed room/cellar)
        shooters = 0
        for a in g.actors:
            if a.side != enemy or not a.active or a.is_player or a.weapon is None:
                continue
            w = a.weapon
            if w.t.kind != "gun" or w.t.cat not in ("lmg", "hmg") or w.jammed or w.loaded <= 0:
                continue
            if a.z < 0 or (a.z == 0 and m.in_bounds(a.x, a.y) and T.FLOOR[m.t[a.x, a.y]]):
                continue
            if math.hypot(a.x - ac.x, a.y - ac.y) < 30:
                shooters += 1
                if shooters > 6:
                    break
                if rng.random() < 0.3:
                    w.loaded = max(0, w.loaded - min(w.loaded, 5))
                    a.fired_turn = g.turn
                    if rng.random() < 0.02:
                        ac.hp -= rng.uniform(10, 40)
        if ac.hp <= 0 and not ac.dead:
            ac.dead = True
            cx = int(ac.x + ac.dx * rng.randint(3, 15))
            cy = int(ac.y + ac.dy * rng.randint(3, 15))
            g.msg(f"A {ac.at.name} is hit! It trails smoke and plunges "
                  f"{'into the sea' if g.__dict__.get('domain') == 'aboard' else 'toward the ground'}!", "warn",
                  (int(ac.x), int(ac.y)))
            if g.map.in_bounds(cx, cy):
                g.schedule_shell(cx, cy, 2, 200, 3, 20, 20, None, f"a crashing {ac.at.name}",
                                 whistle=False, fire=3, side=None)
