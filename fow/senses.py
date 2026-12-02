"""Vision, light and hearing."""
from __future__ import annotations

from .weather import visibility as weather_visibility, masking as weather_masking

import math

import numpy as np
import tcod

from . import tiles as T
from .constants import COMPASS
from . import fastpath as FP
from .difficulty import get as _diff
from .entities import riding
from .floors import inside
from .floors import open_top as _open_top
from .relief import body_height, crest_clear, elevation, eye_height, flat, over_the_top
from .stealth import camo_mult, fieldcraft
from .stealth import notice as _notice
from .vdamage import hatch_user as _hatch_user, optics_mult as _optics_mult
from .crew import manned as _crew_manned

DAY_RANGE = 62
NIGHT_RANGE = 7
WEATHER_VIS = {"clear": 1.0, "overcast": 0.92, "rain": 0.7, "snow": 0.6, "fog": 0.28,
               "sandstorm": 0.25}
WEATHER_SOUND = {"clear": 0, "overcast": 0, "rain": 6, "snow": 3, "fog": -2, "sandstorm": 10}


def daylight(game) -> float:
    """0 (night) .. 1 (full day), from where the sun really was: this battle's latitude and longitude,
    the date, and the clock the battle's times are given in."""
    cache = getattr(game, "_daylight_cache", None)
    if cache is not None and cache[0] == game.clock:
        return cache[1]
    v = _daylight(game)
    game._daylight_cache = (game.clock, v)
    return v


def _where(game):
    th = getattr(game, "theatre", None) or {}
    sun = th.get("sun")
    if sun is None:
        from .data.theatres import THEATRES
        sun = THEATRES.get(th.get("id"), {}).get("sun") or (50.0, 10.0, 1)
    return sun


def _sky(game):
    """(sun elevation, moon elevation, moon illuminated fraction), degrees and 0..1."""
    lat, lon, tz = _where(game)
    n = game.now()
    doy = n.timetuple().tm_yday
    t = n.hour + n.minute / 60 + n.second / 3600
    decl = -23.44 * math.cos(2 * math.pi / 365 * (doy + 10))
    b = 2 * math.pi * (doy - 81) / 364
    eot = 9.87 * math.sin(2 * b) - 7.53 * math.cos(b) - 1.5 * math.sin(b)       # minutes
    solar = t + (4 * lon - 60 * tz + eot) / 60
    ha = 15 * (solar - 12)
    la, de = math.radians(lat), math.radians(decl)

    def elev(h, d):
        return math.degrees(math.asin(max(-1.0, min(1.0, math.sin(la) * math.sin(d) +
                                                     math.cos(la) * math.cos(d) * math.cos(math.radians(h))))))
    sun = elev(ha, de)
    # the moon: its age from a known new moon (6 Jan 2000, 18:14 GMT); it trails the sun by its age, and
    # stands opposite the sun's declination when it's full
    import datetime as _dt
    utc = n - _dt.timedelta(hours=tz)
    age = ((utc - _dt.datetime(2000, 1, 6, 18, 14)).total_seconds() / 86400.0) % 29.530589
    ph = 2 * math.pi * age / 29.530589
    moon = elev(ha - 360 * age / 29.530589, de * math.cos(ph))
    return sun, moon, (1 - math.cos(ph)) / 2


def _daylight(game) -> float:
    e = _sky(game)[0]
    if e >= 5:
        return 1.0
    if e >= 0:
        return 0.85 + 0.03 * e                       # the sun on the horizon: long shadows, but day
    if e >= -6:
        return 0.4 + 0.45 * (e + 6) / 6              # civil twilight: you can see to work
    if e >= -12:
        return 0.08 + 0.32 * (e + 12) / 6            # nautical twilight: shapes against the sky
    if e >= -18:
        return 0.08 * (e + 18) / 6
    return 0.0


MOON_RANGE = 16                   # tiles the full moon, high in a clear sky, adds to what you can make out
MOON_CLOUD = {"clear": 1.0, "overcast": 0.3, "rain": 0.15, "storm": 0.06, "blizzard": 0.08, "snow": 0.3, "fog": 0.5, "sandstorm": 0.2}


def moonlight(game) -> float:
    """0..1: how much the moon lights the ground (its phase, its height, the cloud)."""
    c = getattr(game, "_moon_cache", None)
    if c is not None and c[0] == game.clock // 60:
        return c[1]
    _sun, moon, frac = _sky(game)
    v = frac * max(0.0, min(1.0, math.sin(math.radians(moon)) * 3)) * MOON_CLOUD.get(game.weather, 1.0)
    game._moon_cache = (game.clock // 60, v)
    return v


def base_view_range(game) -> float:
    d = daylight(game)
    nr = NIGHT_RANGE + MOON_RANGE * moonlight(game)
    r = nr + (DAY_RANGE - nr) * d
    r *= weather_visibility(game)
    return max(4.0, r)


def viewer_range(game, viewer) -> float:
    r = game.view_range_cache
    if getattr(viewer, "is_player", False) is False and getattr(viewer, "side", None) != game.player_side:
        r *= _diff(game, "enemy_spot")          # the enemy looks as hard as the preset says
    if getattr(viewer, "vt", None) is not None:
        return r * vehicle_eye(viewer, game.turn)
    if not viewer.body.conscious:
        return 0
    if viewer.suppression > 40:
        r *= 1 - (viewer.suppression - 40) / 150
    if viewer.stance == 2:
        r *= 0.9
    if viewer.role in ("officer", "sniper", "squad_leader", "scout", "commando"):
        # the binoculars round his neck (looked for now and then, not every time he looks up)
        bk = viewer.__dict__.get("_binoc")
        if bk is None or game.turn - bk[0] > 60 or game.turn < bk[0]:
            binoculars = viewer.has_tool("binoculars")
            bk = viewer._binoc = (game.turn, binoculars.condition if binoculars else 0.)
        if bk[1]:
            r *= 1 + .25 * bk[1]
    return r


def vehicle_eye(v, turn=None) -> float:
    """How far a vehicle's crew sees, against a man on foot.  The commander with his head out of the hatch
    (and binoculars round his neck, standing eight feet up) sees furthest; buttoned up, it's periscopes
    and vision blocks, and worse if they're cracked; with no commander, only the gunner's sight and the
    driver's visor.  Open-topped vehicles, guns and lorries see like the men in them."""
    seat = _hatch_user(v)
    if seat is None:
        return 1.0
    if seat in _crew_manned(v) or (v.player_crewed and v.player_station == seat):
        return 1.15 if not v.buttoned else 0.65 * _optics_mult(v, turn)
    return 0.5 * _optics_mult(v, turn)


def player_eye(game):
    """Where you can look from where you sit: (all-round multiple, [(angle, half-width, multiple)...]).
    On foot it's all round.  In a tank it's your seat: the commander (head out, or through the cupola);
    the gunner, his sight - a narrow magnified cone where the gun points, and nothing else; the driver,
    his visor forward; the bow gunner, his ball-mount sight; the loader, one periscope; a passenger in a
    closed hull, the vision ports.  Riders, open-topped vehicles and lorries: you see as you would on foot."""
    p = game.player
    v = p.vehicle
    if v is None or riding(p):
        return 1.0, []
    from .vdamage import hatch_user, optics_mult
    hatch = hatch_user(v)
    if hatch is None:
        return 1.0, []
    if not v.player_crewed:
        return 0.3, []
    seat = v.player_station
    om = optics_mult(v, game.turn)
    from .footprint import FACING_VEC
    turret = math.atan2(FACING_VEC[v.turret % 8][1], FACING_VEC[v.turret % 8][0])
    hull = math.atan2(FACING_VEC[v.facing % 8][1], FACING_VEC[v.facing % 8][0])
    cones = []
    if seat == "gunner" and v.vt.main:
        cones.append((turret, math.radians(20), 1.3 * om))
    if seat == hatch:
        return (1.15 if not v.buttoned else 0.65 * om), cones
    if seat == "gunner":
        return 0.25, cones
    if seat == "driver":
        return 0.25, [(hull, math.radians(50), 0.7 * om)]
    if seat.startswith("mg"):
        return 0.25, [(hull, math.radians(25), 0.6 * om)]
    if seat == "loader":
        return 0.35 * om, []
    return 0.3, []


def eye_mult_at(game, x, y) -> float:
    """The player's looking multiple toward one tile (see player_eye)."""
    base, cones = game.__dict__.get("_peye") or player_eye(game)
    if not cones:
        return base
    p = game.player
    ox, oy = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
    if (x, y) == (ox, oy):
        return max([base] + [c[2] for c in cones])
    a = math.atan2(y - oy, x - ox)
    best = base
    for ang, half, mult in cones:
        d = abs((a - ang + math.pi) % (2 * math.pi) - math.pi)
        if d <= half and mult > best:
            best = mult
    return best


def concealment_factor(game, viewer, target) -> float:
    """Multiplier on detection range for a target (1 = fully exposed).  It's the target's: where he is,
    how he's lying, whether he's moving or firing - so it's worked out once per target per moment,
    not once per man looking at him."""
    key = (game.turn, target.x, target.y, getattr(target, "z", 0), getattr(target, "stance", -1),
           getattr(target, "moved_turn", -1), getattr(target, "fired_turn", -1), id(game.map))
    cc = target.__dict__.get("_conceal") if hasattr(target, "__dict__") else None
    if cc is not None and cc[0] == key:
        return cc[1]
    f = _concealment(game, target)
    try:
        target._conceal = (key, f)
    except AttributeError:
        pass
    return f


def _concealment(game, target) -> float:
    m = game.map
    if getattr(target, "vt", None) is not None:
        f = 1.0 - m.conceal[target.x, target.y] / 250.0
        if target.fired_turn >= game.turn - 3 or target.moved_turn >= game.turn - 1:
            f = 1.0
        return f
    tz = getattr(target, "z", 0)
    if tz != 0:
        from .floors import tile_at as _ftile
        fd = _ftile(m, target.x, target.y, tz)
        c = (fd.conceal if fd is not None else 0) / 100.0
    else:
        c = m.conceal[target.x, target.y] / 100.0
    st = 2 if target.downed else target.stance
    c *= {0: 0.35, 1: 0.75, 2: 1.0}[st]
    f = 1.0 - c
    if st == 2:
        f *= 0.7
    elif st == 1:
        f *= 0.9
    f *= camo_mult(game, target)
    if target.moved_turn >= game.turn - 1:
        move = {"sneak": 0.05, "walk": 0.2, "run": 0.35, "sprint": 0.5}.get(target.ai.get("pace_now", "walk"), 0.2)
        f = min(1.0, f + move * (fieldcraft(target) if target.ai.get("pace_now") in ("sneak", "walk") else 1.0))
    if target.fired_turn >= game.turn - 2:
        # muzzle flash and noise give you away (a sniper with a flash hider less so)
        w = target.weapon
        quiet = w is not None and w.t.loud < 62
        f = max(f, 0.6 if quiet else 1.0)
    if "camouflaged" in target.traits:
        f *= 0.85
    return max(0.05, f)


def lit_at(game, x, y) -> bool:
    lit = game.lit
    return lit is not None and bool(lit[x, y])


def compute_light(game):
    """Light mask for night: flares, fires, burning vehicles, muzzle flashes."""
    m = game.map
    if daylight(game) > 0.6:
        game.lit = None
        return
    m.lights = [light for light in m.lights if light[3] >= game.turn]
    fx, fy = np.nonzero(m.fire > 0)
    lights = [(x,y,r,0) for x,y,r,_ in m.lights]
    lights.extend((int(x),int(y),3,1) for x,y in zip(fx[:200],fy[:200]))
    key = (id(m), m.w, m.h, tuple(lights))
    cached = game.__dict__.get('_light_cache')
    if cached is not None and cached[0] == key:
        game.lit = cached[1]
        return
    from . import native
    result = native.light_mask(m.w, m.h, lights)
    if result is not None:
        game._light_cache = (key,result)
        game.lit = result
        return
    lit = np.zeros((m.w, m.h), bool)
    xs = np.arange(m.w)[:, None]
    ys = np.arange(m.h)[None, :]
    keep = []
    for L in m.lights:
        x, y, r, until = L
        if until < game.turn:
            continue
        keep.append(L)
        x0, x1 = max(0, x - r), min(m.w, x + r + 1)
        y0, y1 = max(0, y - r), min(m.h, y + r + 1)
        sub = (xs[x0:x1] - x) ** 2 + (ys[:, y0:y1] - y) ** 2 <= r * r
        lit[x0:x1, y0:y1] |= sub
    m.lights = keep
    # fires light their surroundings
    fx, fy = np.nonzero(m.fire > 0)
    for x, y in zip(fx[:200], fy[:200]):
        lit[max(0, x - 3):x + 4, max(0, y - 3):y + 4] = True
    game.lit = lit
    game._light_cache = (key,lit)


def _line_clear(see, x0, y0, x1, y1, m=None, h0=1.6, h1=1.6) -> bool:
    pts = tcod.los.bresenham((x0, y0), (x1, y1))
    if len(pts) <= 2:
        return True
    inner = pts[1:-1]
    if not bool(see[inner[:, 0], inner[:, 1]].all()):
        return False
    if m is not None:
        return crest_clear(m, pts, h0, h1)          # and no crest between (relief.py)
    return True


def los_clear(game, x0, y0, x1, y1, high=False, h0=1.6, h1=1.6, z0=0, z1=0) -> bool:
    """Can a line be drawn between two tiles without hitting anything opaque?  `high`: one end is up in a
    vehicle, and sees over crops and undergrowth (see tiles.SEE_HIGH).  h0, h1: how high the eye and the
    target are above their ground, against the lie of the land between them (relief.py).

    Most soldiers stand still most of the time, so the answer for the terrain is kept until the
    terrain changes; smoke is checked on top, and only where there is smoke."""
    m = game.map
    if z0 or z1:
        if (z0 < 0) != (z1 < 0):
            return False
        if z0 < 0:
            from .floors import see_through as _fsee
            for px, py in tcod.los.bresenham((x0, y0), (x1, y1))[1:-1]:
                if not _fsee(m, int(px), int(py), z0) or m.smoke[int(px), int(py)] >= 1.5:
                    return False
            return True
        high = True
        h0 += z0 * 3.0
        h1 += z1 * 3.0
    if abs(x1 - x0) <= 1 and abs(y1 - y0) <= 1:
        return True
    rel = not flat(m)
    if rel and not high:
        high = over_the_top(m, x0, y0, x1, y1, h0) or over_the_top(m, x1, y1, x0, y0, h1)
    mm = m if rel else None
    sb = m.__dict__.get("smoke_box")
    if sb is not None and not (max(x0, x1) < sb[0] or min(x0, x1) > sb[2] or max(y0, y1) < sb[1] or
                               min(y0, y1) > sb[3]):
        return _line_clear(m.high() if high else m.see, x0, y0, x1, y1, mm, h0, h1)   # through smoke: no shortcuts
    slot = "_los_hi" if high else "_los"
    cache = m.__dict__.get(slot)
    ver = m.__dict__.get("see_base_version", m.version)
    blocks = m.__dict__.get('_see_blocks')
    generation = id(blocks) if blocks is not None else ver
    if cache is None or cache[0] != generation or len(cache[1]) > 250000:
        cache = (generation, {})
        m.__dict__[slot] = cache
    if (x0, y0) <= (x1, y1):
        key, ha, hb = (x0, y0, x1, y1), h0, h1
    else:
        key, ha, hb = (x1, y1, x0, y0), h1, h0
    if rel:
        # (the heights themselves, not the nearest half-metre: a standing man's eye and his body are a tenth of a
        # metre apart, and over a crest that tenth is the difference between seeing a prone man and not - the
        # answer must not be whichever of the two happened to ask first)
        key = key + (ha, hb)
    cached = cache[1].get(key)
    if cached is not None and cached[0] == ver:
        return cached[2]
    token = (blocks[min(x0,x1)//32:max(x0,x1)//32+1,
                    min(y0,y1)//32:max(y0,y1)//32+1].tobytes() if blocks is not None else ver)
    value = cached[2] if cached is not None and cached[1] == token else _line_clear(
        m.high_base() if high else m.see_base, key[0], key[1], key[2], key[3], mm, ha, hb)
    cache[1][key] = (ver, token, value)
    return value


def _high(e) -> bool:
    """Up in (or on) a vehicle, or on an upper storey: sees over hedges and crops, and is seen over them."""
    return getattr(e, "vt", None) is not None or getattr(e, "vehicle", None) is not None or (getattr(e, "z", 0) or 0) > 0


def can_detect(game, viewer, target, dist=None, r=None, conceal=None) -> bool:
    if (viewer.z < 0) != (target.z < 0):
        return False                                  # nobody in a cellar sees out, or is seen from outside
    if dist is None:
        dist = math.hypot(target.x - viewer.x, target.y - viewer.y)
    if r is None:
        r = viewer_range(game, viewer)
    from .floors import height_advantage, los_clear as _floor_los
    r *= height_advantage(viewer, target)              # a man upstairs sees further down than up
    if r <= 0:
        return False
    if conceal is None:
        conceal = concealment_factor(game, viewer, target)
    fr = r * conceal
    # in the dark (the eye range r already knows how dark: twilight, moon, cloud): a flash or a light
    # shows a man further off than you could otherwise make him out
    if game.is_dark:
        if target.fired_turn >= game.turn - 1:
            fr = max(fr, 45)
        if lit_at(game, target.x, target.y):
            fr = max(fr, DAY_RANGE * weather_visibility(game) * 0.6 * conceal)
    pk = peek_point(target)
    if dist > fr:
        if pk is None:
            return False
    elif (dist <= 1.5 and viewer.z == target.z) or _sight_line(game, viewer, target):
        return True                                   # (at arm's length on his own storey; a floor between them is a floor)
    if viewer.z or target.z:
        if not _floor_los(game, viewer, target):
            return False
    if pk is not None:
        # only a head and a shoulder round the corner: harder to spot
        pd = math.hypot(pk[0] - viewer.x, pk[1] - viewer.y)
        return pd <= fr * 0.55 and los_clear(game, viewer.x, viewer.y, pk[0], pk[1])
    return False


def _sight_line(game, viewer, target) -> bool:
    """The line between two men, for seeing: the terrain, the crests, and the floor plans when either is
    upstairs.  A man at a window or over a parapet is not blinded by the house he stands in."""
    if viewer.z or target.z:
        from .floors import los_clear as _floor_los
        if not _floor_los(game, viewer, target):
            return False
        # Two men on the same upper floor or cellar inside the same building use that storey's plan, not ground doors.
        if viewer.z == target.z:
            bv = game.map.building_at(viewer.x, viewer.y, viewer.z)
            bt = game.map.building_at(target.x, target.y, target.z)
            if bv is not None and bt is not None and bv[0] == bt[0]:
                return True
    tops = [r for r in (_open_top(game, viewer), _open_top(game, target)) if r is not None]
    if not tops:
        return los_clear(game, viewer.x, viewer.y, target.x, target.y, _high(viewer) or _high(target),
                         eye_height(viewer), body_height(target))
    m = game.map
    pts = tcod.los.bresenham((viewer.x, viewer.y), (target.x, target.y))
    see = m.high()
    for x, y in pts[1:-1]:
        if not see[x, y] and not any(inside(r, x, y) for r in tops):
            return False
    return crest_clear(m, pts, eye_height(viewer), body_height(target))


def peek_point(a):
    """Where a soldier leaning out of cover has his head, or None."""
    pk = a.peek
    if not pk or a.vehicle is not None or not a.alive or a.downed:
        return None
    return a.x + pk[0], a.y + pk[1]


def update_actor_vision(game, a):
    """Refresh what an AI soldier or vehicle can see."""
    if a.vis_turn == game.turn:
        return a.visible
    a.vis_turn = game.turn
    vis = []
    r = viewer_range(game, a)
    if r <= 0:
        a.visible = vis
        return vis
    r_eye = r
    r_cand = r
    if a.z > 0:
        from .floors import height_advantage
        r_cand = r_eye * height_advantage(a, None)
    dark = game.is_dark
    if dark:
        r_cand = max(r_cand, 45)                  # flashes and lit targets can be seen far off at night
    pos, ents = game.enemy_array(a.side)
    if len(ents) == 0:
        a.visible = vis
        return vis
    idx = game.enemy_candidates(a, (6.0 if a.z < 0 else r_cand) + 2.0)
    ax, ay = a.x, a.y
    if not len(idx):
        a.visible = vis
        return vis
    m = game.map
    if a.z < 0:
        # In the cellar: short-range candle/lantern sight against enemies in the same cellar
        from .floors import los_clear as _floor_los
        for k in idx:
            e = ents[k]
            if getattr(e, "vt", None) is not None or getattr(e, "z", 0) != a.z:
                continue
            dk = math.hypot(e.x - ax, e.y - ay)
            if dk <= 6.0 and _floor_los(game, a, e):
                vis.append(e)
                a.known[e.id] = (e.x, e.y, game.turn, e)
        a.visible = vis
        return vis
    batch = FP.lines_ready() and _open_top(game, a) is None and not a.z
    seen = []                                         # (e, distance, eff_fr, clear_ok), nearest first
    wait = []                                         # ... the ones whose line of sight is still to be drawn
    turn = game.turn
    if batch:
        for k in idx:
            e = ents[k]
            dk = math.hypot(e.x - ax, e.y - ay)
            if dk > r_cand:
                break                         # (nearest first: everything after is further)
            if e.z < 0:
                continue
            cf = concealment_factor(game, a, e)
            fr = r_eye * cf
            if dark:
                if e.fired_turn >= turn - 1:
                    fr = max(fr, 45.0)
                if lit_at(game, e.x, e.y):
                    fr = max(fr, DAY_RANGE * weather_visibility(game) * 0.6 * cf)
            if e.z or peek_point(e) is not None or _open_top(game, e) is not None:    # (upstairs: the floor plans decide)
                if can_detect(game, a, e, dk, r=r_eye, conceal=cf):
                    seen.append((e, dk, fr, True))
                continue
            if dk > fr:
                continue
            item = (e, dk, fr, dk <= 1.5)
            seen.append(item)
            if dk > 1.5:
                wait.append(item)
        if wait:
            ok = FP.sight_lines(m.see, m.high(), elevation(m), not flat(m), ax, ay, eye_height(a), _high(a),
                             np.array([w[0].x for w in wait], np.int64), np.array([w[0].y for w in wait], np.int64),
                             np.array([body_height(w[0]) for w in wait], np.float64),
                             np.array([_high(w[0]) for w in wait], np.bool_))
            clear = {id(w[0]): bool(v) for w, v in zip(wait, ok)}
            seen = [s_ if s_[3] else (s_[0], s_[1], s_[2], clear.get(id(s_[0]), False)) for s_ in seen]
    else:
        # (without numba: one line at a time)
        seen = []
        for k in idx:
            e = ents[k]
            dk = math.hypot(e.x - ax, e.y - ay)
            if dk > r_cand:
                continue
            cf = concealment_factor(game, a, e)
            fr = r_eye * cf
            if a.z > 0:
                from .floors import height_advantage
                fr *= height_advantage(a, e)
            if dark:
                if e.fired_turn >= turn - 1:
                    fr = max(fr, 45.0)
                if lit_at(game, e.x, e.y):
                    fr = max(fr, DAY_RANGE * weather_visibility(game) * 0.6 * cf)
            seen.append((e, dk, fr, can_detect(game, a, e, dk, r=r_eye, conceal=cf)))
    for e, dk, eff_fr, ok in seen:
        if not ok:
            continue
        # in plain sight, or not yet made out: seeing takes a moment (see stealth.py)
        fr = eff_fr if getattr(e, "vt", None) is None else max(eff_fr, r_eye)
        if not _notice(game, a, e, dk, fr):
            continue
        vis.append(e)
        a.known[e.id] = (e.x, e.y, game.turn, e)
    a.visible = vis
    return vis


def player_fov(game):
    p = game.player
    m = game.map
    if p.vehicle is not None:
        ox, oy = p.vehicle.x, p.vehicle.y
    else:
        ox, oy = p.x, p.y
    if not p.body.conscious:
        m.visible[:] = False
        return
    if getattr(p, "z", 0) < 0:
        # In the cellar: short-range candle/lantern sight inside the cellar floor plan
        from .floors import tile_at as _ftile
        csee = np.zeros((m.w, m.h), bool)
        b = m.building_at(ox, oy, p.z)
        if b is not None:
            x0b, y0b, bw, bh = b[0]
            for x in range(max(0, x0b), min(m.w, x0b + bw)):
                for y in range(max(0, y0b), min(m.h, y0b + bh)):
                    d = _ftile(m, x, y, p.z)
                    csee[x, y] = bool(d is not None and (d.see or d.window) and m.smoke[x, y] < 1.5)
        fov = tcod.map.compute_fov(csee, (ox, oy), radius=6, light_walls=True,
                                   algorithm=tcod.constants.FOV_SYMMETRIC_SHADOWCAST)
        fov[ox, oy] = True
        m.visible[:] = fov
        m.explored |= fov
        return
    eye = player_eye(game)
    game._peye = eye
    base, cones = eye
    top = max([base] + [c[2] for c in cones])
    R = float(game.view_range_cache)                   # daylight, twilight, moon and weather are all in it
    lit_r = max(45.0, DAY_RANGE * weather_visibility(game) * 0.6) if game.is_dark else 0.0
    r = int(max(R * top, 8, lit_r * top)) + 2
    from .relief import viewshed
    eye_h = eye_height(p)
    up = p.vehicle is not None or eye_h >= 2.5 or _on_a_rise(m, ox, oy) or p.z > 0
    see = m.high() if up else m.see              # up in a vehicle, a window or on a rise you see over the corn
    from .floors import open_top, tile_at as _ftile
    roof = open_top(game, p)                      # (not `top`: that is the best looking multiple, used below)
    if roof is not None:
        see = see.copy()                          # up in the belfry, on the roof: all round, over the walls
        tx0, ty0, tbw, tbh = roof
        see[tx0:tx0 + tbw, ty0:ty0 + tbh] = True
    if p.z > 0:
        # the storey's own walls and windows, over the elevated view of the ground
        from .floors import height_advantage
        b = m.building_at(ox, oy, p.z)
        if b is not None:
            x0b, y0b, bw, bh = b[0]
            see = see.copy()
            for x in range(max(0, x0b), min(m.w, x0b + bw)):
                for y in range(max(0, y0b), min(m.h, y0b + bh)):
                    d = _ftile(m, x, y, p.z)
                    see[x, y] = bool((d is None or d.see or d.window) and m.smoke[x, y] < 1.5)
        h_mult = height_advantage(p, None)
        R *= h_mult
        r = min(max(m.w, m.h), int(r * h_mult))
    fov = tcod.map.compute_fov(see, (ox, oy), radius=r, light_walls=True,
                               algorithm=tcod.constants.FOV_SYMMETRIC_SHADOWCAST)
    vs = viewshed(m, ox, oy, r, eye_h, 1.2)       # and not over the crest of a hill (relief.py)
    if vs is not None:
        fov &= vs
    pk = peek_point(p)
    if pk is not None and m.in_bounds(*pk):
        # leaning out: you see what the corner hid
        fov |= tcod.map.compute_fov(m.see, pk, radius=r, light_walls=True,
                                    algorithm=tcod.constants.FOV_SYMMETRIC_SHADOWCAST)
    # how far you can look in each direction (your seat), and in the dark only as far as the light allows
    x0, x1 = max(0, ox - r), min(m.w, ox + r + 1)
    y0, y1 = max(0, oy - r), min(m.h, oy + r + 1)
    dx = (np.arange(x0, x1) - ox)[:, None].astype(np.float32)
    dy = (np.arange(y0, y1) - oy)[None, :].astype(np.float32)
    dist = np.sqrt(dx * dx + dy * dy)
    if cones:
        mult = np.full(dist.shape, base, np.float32)
        ang = np.arctan2(dy, dx)
        for a0, half, mu in cones:
            dd = np.abs((ang - a0 + math.pi) % (2 * math.pi) - math.pi)
            mult = np.where(dd <= half, np.maximum(mult, mu), mult)
        mult[ox - x0, oy - y0] = top
    else:
        mult = np.float32(base)
    reach = dist <= np.maximum(R * mult, 1.5)
    if lit_r and game.lit is not None:
        reach |= game.lit[x0:x1, y0:y1] & (dist <= lit_r * mult)
    win = np.zeros_like(fov)
    win[x0:x1, y0:y1] = reach
    fov &= win
    m.visible[:] = fov
    m.explored |= fov
    mem = m.memory()
    mem[fov] = m.t[fov]                            # (what you see now is what you'll remember)


def _on_a_rise(m, x, y) -> bool:
    """Standing well above the ground round about (a knoll, a crest): the crops below don't hide the field."""
    e = m.__dict__.get("elev")
    if e is None:
        return False
    x0, x1, y0, y1 = max(0, x - 6), min(m.w, x + 7), max(0, y - 6), min(m.h, y + 7)
    return float(e[x, y]) - float(e[x0:x1, y0:y1].mean()) >= 3.0


def vehicle_visible(game, v) -> bool:
    """True if any cell of vehicle `v` is currently inside the player's visible map."""
    m = game.map
    if m is None or v is None:
        return False
    return any(m.in_bounds(cx, cy) and bool(m.visible[cx, cy]) for cx, cy in v.cells())


def player_can_see_actor(game, a) -> bool:
    p = game.player
    if a is p:
        return True
    if a.vehicle is not None or a.__dict__.get('_stream_dormant'):
        return False
    m = game.map
    if not m.in_bounds(a.x, a.y) or not m.visible[a.x, a.y]:
        return False
    az, pz = getattr(a, "z", 0), getattr(p, "z", 0)
    if (az < 0) != (pz < 0) or (az != pz and (az < 0 or pz < 0)):
        return False
    if az != pz and p.vehicle is None:
        from .floors import los_clear as _floor_los
        if not _floor_los(game, p, a):
            return False                              # (another storey: only what the stairwell or the window shows)
    if a.side == p.side:
        return True
    viewer = p.vehicle if p.vehicle is not None else p
    dist = math.hypot(a.x - viewer.x, a.y - viewer.y)
    if dist <= 2:
        return True
    r = game.view_range_cache * eye_mult_at(game, a.x, a.y)
    if pz > 0 and p.vehicle is None:
        from .floors import height_advantage
        r *= height_advantage(p, a)
    if p.vehicle is None and p.suppression > 40:
        r *= 1 - (p.suppression - 40) / 150
    if game.player_binoculars:
        binoculars = p.has_tool("binoculars")
        r *= 1 + .6 * (binoculars.condition if binoculars else 0.)
    fr = r * concealment_factor(game, p, a)
    if game.is_dark:
        if a.fired_turn >= game.turn - 1:
            fr = max(fr, 45)
        if lit_at(game, a.x, a.y):
            fr = max(fr, DAY_RANGE * weather_visibility(game) * 0.6 * concealment_factor(game, p, a))
    return dist <= fr


# ====================================================================== hearing

def sound_at(game, sx, sy, loud, lx, ly) -> float:
    d = math.hypot(lx - sx, ly - sy)
    level = loud - 20 * math.log10(max(1.0, d)) - weather_masking(game)
    if d > 3 and loud < 90:
        # walls only ever muffle: below the threshold already, or clear even at the worst, skip the trace
        if level < HEAR_THRESHOLD:
            return level
        if level - 30 >= HEAR_THRESHOLD + 30:
            return level - 30
        from . import native
        if native.core is not None and hasattr(native.core, "sound_attenuation"):
            level -= native.core.sound_attenuation(game.map.t, T.SOUND, int(sx), int(sy), int(lx), int(ly))
        else:
            pts = tcod.los.bresenham((sx, sy), (lx, ly))[1:-1]
            if len(pts):
                att = T.SOUND[game.map.t[pts[:, 0], pts[:, 1]]].sum()
                level -= min(30, att * 0.5)
    return level


HEAR_THRESHOLD = 12


# (screen coordinates: y is down, so 2 is south)
OCTANTS = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))


def octant(dx, dy) -> int:
    """The eight-way bearing, 0 east, clockwise.  (One facing for words, arrows and pictures.)"""
    return int(round(math.atan2(dy, dx) / (math.pi / 4))) % 8


def steady_octant(prev, dx, dy, hold=math.radians(10)) -> int:
    """The bearing, but not yet changed: an arrow on a boundary must not flicker tile by tile.

    A direction only changes once it is `hold` past the old one's sector, so a man shifting his
    feet beside a corner keeps the arrow he had.
    """
    if dx == 0 and dy == 0:
        return octant(dx, dy) if prev is None else prev
    if prev is None:
        return octant(dx, dy)
    off = (math.atan2(dy, dx) - prev * (math.pi / 4) + math.pi) % (2 * math.pi) - math.pi
    return prev if abs(off) <= math.pi / 8 + hold else octant(dx, dy)


def direction_word(dx, dy, bearing=None) -> str:
    if dx == 0 and dy == 0:
        return "right here"
    return COMPASS[OCTANTS[octant(dx, dy) if bearing is None else bearing]]


def distance_word(d) -> str:
    if d < 6:
        return "very close"
    if d < 18:
        return "close by"
    if d < 45:
        return "nearby"
    if d < 110:
        return "in the distance"
    return "far off"


ONOMATOPOEIA = {
    "gunfire": "crack", "mg": "brrrt", "smg": "rat-tat", "explosion": "BOOM", "cannon": "BOOM",
    "mortar": "thunk", "rocket": "whoosh", "flamer": "WHOOSH", "ping": "ping", "click": "click",
    "glass": "tinkle", "melee": "!", "engine": "rumble", "ricochet": "clang", "footsteps": "...",
    "penetration": "CLANG", "scream": "AAH", "whistle": "fweee", "aircraft": "drone",
    "shell": "shriek", "shout": "!", "wire": "clink", "digging": "chk",
}
