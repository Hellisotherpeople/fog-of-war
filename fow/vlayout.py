"""Where a round strikes a vehicle, how thick the plate is there, and what lies behind it.

A vehicle is drawn here as a box of plates round three compartments.  A tank has its driver (and the
hull gunner, and in most German and American tanks the gearbox) in front, the fighting compartment
under the turret with the ammunition, and the engine behind a firewall at the back.  An armoured car
is the same with wheels; a lorry and a half-track have the engine in front of the cab and the men or
the load behind; a gun is a barrel on a carriage behind a shield with its crew kneeling round it; a
landing craft is a ramp, a well full of men, and a coxswain and an engine at the stern.

Three questions are answered, from the geometry of shooter and target and the vehicle's data:

    strike(v, ox, oy, rng, ...)   which plate (a zone), at what angle off its face, how far along
    plate(vt, zone)               how many millimetres that plate is worth, square on
    path(v, zone, side, t)        the things behind it, in the order a round going on would meet them

What breaking any of them costs is vdamage.py.
"""
from __future__ import annotations

import math
from functools import lru_cache

from .constants import OCTANT_VEC

# ---------------------------------------------------------------- zones
ZONES = ("turret_front", "mantlet", "turret_side", "turret_rear", "turret_top",
         "hull_upper", "hull_lower", "hull_side", "hull_side_lower", "hull_rear", "hull_top", "engine_deck",
         "belly", "running_gear", "shield", "carriage", "crew", "cab", "bonnet", "body", "ramp")
_SHORT = {"turret_front": "tf", "mantlet": "mn", "turret_side": "ts", "turret_rear": "tr", "turret_top": "tt",
          "hull_upper": "hu", "hull_lower": "hl", "hull_side": "hs", "hull_side_lower": "sl", "hull_rear": "hr",
          "hull_top": "ht", "engine_deck": "ed", "belly": "be"}
# what the crew and a man looking at the wreck call the plate
ZONE_WORD = {"turret_front": "turret front", "mantlet": "gun mantlet", "turret_side": "turret side",
             "turret_rear": "turret rear", "turret_top": "turret roof", "hull_upper": "hull front",
             "hull_lower": "lower hull front", "hull_side": "hull side", "hull_side_lower": "lower hull side",
             "hull_rear": "hull rear", "hull_top": "hull roof", "engine_deck": "engine deck", "belly": "belly",
             "running_gear": "running gear", "shield": "gun shield", "carriage": "carriage", "crew": "crew",
             "cab": "cab", "bonnet": "bonnet", "body": "body", "ramp": "ramp"}
# ... and what a man watching from a distance can tell: the turret, the hull, the tracks
ZONE_SEEN = {"turret_front": "turret", "mantlet": "turret", "turret_side": "turret", "turret_rear": "turret",
             "turret_top": "turret", "hull_upper": "hull", "hull_lower": "hull", "hull_side": "hull",
             "hull_side_lower": "hull", "hull_rear": "hull", "hull_top": "hull", "engine_deck": "engine deck",
             "belly": "hull", "running_gear": "tracks", "shield": "shield", "carriage": "carriage",
             "crew": "crew", "cab": "cab", "bonnet": "bonnet", "body": "body", "ramp": "ramp"}

TANKS = ("tank", "ltank", "tankette", "td", "spg", "amtrac")
FRONT_ENGINED = ("truck", "car", "halftrack")
FRONT_DRIVE_NATIONS = ("germany", "usa", "italy", "japan", "hungary", "poland", "romania")
GUNNER_RIGHT = ("usa", "uk", "canada", "australia")          # the gunner sits right of the breech; left elsewhere


def kind_of(vt) -> str:
    """The box it is drawn as: 'tank', 'armcar', 'soft' (engine in front of the cab), 'gun', 'boat'."""
    k = vt.vtype
    if vt.static:
        return "gun"
    if k == "lc":
        return "boat"
    if k in TANKS:
        return "tank"
    if k == "armcar":
        return "armcar"
    return "soft"


@lru_cache(maxsize=None)
def _layout(vid: str) -> dict:
    from .data import vehicles as D
    vt = D.VEHICLES[vid]
    home = vt.nations[0] if vt.nations else ""
    kind = kind_of(vt)
    hat = D.HATCHES.get(vid)
    if hat is None:
        hat = (2, 2 if vt.crew >= 5 else 1)
    drive = D.DRIVE.get(vid) or ("front" if home in FRONT_DRIVE_NATIONS else "rear")
    if kind != "tank":
        drive = "front" if kind == "soft" else "rear"
    wet = vid in D.WET_STOWAGE
    # where the rounds are: dry in the sponsons over the tracks (the Sherman, the Panzer IV, the Tiger and
    # Panther), in bins on the floor (the T-34 and KV, the wet Shermans), or in the turret bustle
    racks = "floor" if wet or home in ("ussr", "france", "japan") else "sponson"
    if home == "uk" or vid in ("is2", "t34_85"):
        racks = "turret" if vid in ("is2", "t34_85", "cromwell", "churchill", "crusader") else "floor"
    return dict(kind=kind, drive=drive, wet=wet, racks=racks, diesel=vid in D.DIESEL,
                fuel="side" if vid in ("t34_76", "t34_85") else "rear",
                gunner="R" if home in GUNNER_RIGHT else "L", hull_hatches=hat[0], turret_hatches=hat[1],
                skirts=frozenset(D.SKIRTS.get(vid, ())), plates=D.PLATES.get(vid))


def layout(vt) -> dict:
    return _layout(vt.id)


def has_turret(vt) -> bool:
    from .vdamage import turreted
    return turreted(vt) and kind_of(vt) in ("tank", "armcar")


def plate(vt, zone) -> float:
    """Millimetres of the plate at a zone, struck square on."""
    lay = layout(vt)
    short = _SHORT.get(zone)
    if short and lay["plates"] and short in lay["plates"]:
        return float(lay["plates"][short])
    f, s, r, top = vt.armor
    if zone == "turret_front" or zone == "hull_upper" or zone == "shield" or zone == "ramp":
        return float(f)
    if zone == "mantlet":
        return f * 1.15
    if zone == "hull_lower":
        return f * 0.85
    if zone in ("turret_side", "hull_side", "cab", "body"):
        return float(s)
    if zone == "bonnet":
        return float(max(f, s) if lay["kind"] == "soft" else s)
    if zone == "hull_side_lower":
        return s * 0.9
    if zone in ("turret_rear", "hull_rear"):
        return float(r)
    if zone in ("turret_top", "hull_top"):
        return float(top)
    if zone == "engine_deck":
        return top * 0.8
    if zone == "belly":
        return max(4.0, top * 0.8) if lay["kind"] in ("tank", "armcar") else float(top)
    if zone == "running_gear":
        return 20.0 if lay["kind"] == "tank" else 6.0          # a track link and a road wheel; a tyre
    return 0.0                                                # the carriage, the crew: nothing in the way


def skirted(vt, zone) -> bool:
    return _SHORT.get(zone) in layout(vt)["skirts"]


# ---------------------------------------------------------------- where it strikes
def bearing(facing: int, x, y, ox, oy) -> float:
    """Degrees from the way it faces round to the shooter: 0 dead ahead, +90 its left... the sign says
    which side, the size how far round (180 dead astern)."""
    hx, hy = OCTANT_VEC[facing % 8]
    dx, dy = ox - x, oy - y
    if dx == 0 and dy == 0:
        return 0.0
    return math.degrees(math.atan2(hy * dx - hx * dy, hx * dx + hy * dy))


def _facet(beta, length, width, rng):
    """Which wall of a box a round from bearing beta meets, by how much of each it can see; the angle off
    that wall's face."""
    b = math.radians(abs(beta))
    front = width * max(0.0, math.cos(b))
    rear = width * max(0.0, -math.cos(b))
    side = length * math.sin(b)
    r = rng.random() * (front + rear + side)
    if r < front:
        return "front", abs(beta)
    if r < front + rear:
        return "rear", 180.0 - abs(beta)
    return "side", abs(90.0 - abs(beta))


AIM = ("centre", "turret", "hull", "tracks")


def strike(v, ox, oy, rng, face=None, aim=None, low=False):
    """(zone, degrees off the plate's face, side 'L'/'R', how far back along the hull 0..1).

    face: None works it out from where the round came from; 0/1/2 force a wall square on (a beach obstacle
    met head on); 3 is from above (a shell dropping, an aircraft); `low` is from underneath (a mine)."""
    vt = v.vt
    kind = kind_of(vt)
    L, W = v.size
    L, W = max(1.0, float(L)), max(0.8, float(W))
    beta = bearing(v.body_facing if kind != "gun" else v.facing, v.x, v.y, ox, oy)
    side = "L" if beta >= 0 else "R"
    if rng.random() < 0.5 and abs(beta) < 20:
        side = "R" if side == "L" else "L"                 # (dead ahead: either half of the plate)
    t = rng.random()
    if low:
        return "belly", 0.0, side, t * 0.6
    if face == 3:
        if kind == "tank" or kind == "armcar":
            r = rng.random()
            if has_turret(vt) and r < 0.3:
                return "turret_top", 0.0, side, 0.5
            return ("engine_deck", 0.0, side, 0.85) if t > 0.66 else ("hull_top", 0.0, side, t)
        return {"gun": "crew", "boat": "body"}.get(kind, "body" if t > 0.4 else "bonnet"), 0.0, side, t
    if face in (0, 1, 2):
        wall, theta = ("front", "side", "rear")[face], 0.0
        beta = (0.0, 90.0, 180.0)[face]
    else:
        wall = None
    if kind == "gun":
        # the shield covers the men from the front; from the flank they are in the open
        ahead = abs(beta) < 50
        r = rng.random()
        if ahead and vt.armor[0] > 0 and r < 0.55:
            return "shield", abs(beta), side, 0.3
        return ("carriage", 0.0, side, 0.3) if r < 0.75 else ("crew", 0.0, side, 0.6)
    if kind == "boat":
        if wall is None:
            wall, theta = _facet(beta, L, W, rng)
        if wall == "front":
            return "ramp", theta, side, 0.0
        return ("hull_rear", theta, side, 0.9) if wall == "rear" or t > 0.75 else ("body", theta, side, t)
    if kind == "soft":
        if wall is None:
            wall, theta = _facet(beta, L, W, rng)
        if aim == "tracks" and rng.random() < 0.4 or rng.random() < (0.18 if wall == "side" else 0.08):
            return "running_gear", theta, side, t
        if wall == "front":
            return ("bonnet", theta, side, 0.1) if rng.random() < 0.6 else ("cab", theta, side, 0.35)
        if wall == "rear":
            return "body", theta, side, 0.85
        return ("bonnet", theta, side, t) if t < 0.28 else ("cab", theta, side, t) if t < 0.5 else \
            ("body", theta, side, t)
    # ---- a tank, an armoured car: the turret, the hull, the running gear
    tur = has_turret(vt)
    p_tur = 0.3 if tur else 0.0
    if wall is None:
        wall, theta = _facet(beta, L, W, rng)
    p_gear = 0.2 if wall == "side" else 0.09
    if aim == "turret" and tur:
        p_tur, p_gear = 0.6, p_gear * 0.4
    elif aim == "hull":
        p_tur, p_gear = p_tur * 0.4, p_gear * 0.7
    elif aim == "tracks":
        p_tur, p_gear = p_tur * 0.3, 0.55 if wall == "side" else 0.3
    r = rng.random()
    if r < p_gear:
        return "running_gear", theta, side, t
    if r < p_gear + p_tur:
        if face in (0, 1, 2):
            tb = beta
        else:
            tb = bearing(v.turret, v.x, v.y, ox, oy)
        tside = "L" if tb >= 0 else "R"
        twall, tth = _facet(tb, 1.2, 1.0, rng)
        if twall == "front":
            return ("mantlet" if rng.random() < 0.35 else "turret_front"), tth, tside, 0.45
        return ("turret_rear" if twall == "rear" else "turret_side"), tth, tside, 0.5
    if wall == "front":
        return ("hull_lower" if rng.random() < 0.36 else "hull_upper"), theta, side, 0.0
    if wall == "rear":
        return "hull_rear", theta, side, 1.0
    return ("hull_side_lower" if rng.random() < 0.3 else "hull_side"), theta, side, t


def effective(vt, zone, theta) -> float:
    """What the plate is worth to a round meeting it theta degrees off square."""
    c = math.cos(math.radians(min(75.0, max(0.0, theta))))
    return plate(vt, zone) / max(0.26, c)


# ---------------------------------------------------------------- what's behind the plate
def _crew_side(lay, side, front=("driver", "mg1")):
    """The man on the side that was hit first, then the one beyond him."""
    return front if side == "L" else front[::-1]


def path(v, zone, side, t) -> list:
    """What a round coming in through `zone` would meet, nearest first: (thing, chance it is in the way).
    A thing is a part (vdamage.parts_for), a seat (crew.stations), or 'passengers'."""
    vt = v.vt
    lay = layout(vt)
    kind = lay["kind"]
    near, far = ("gunner", "loader") if (side == "L") == (lay["gunner"] == "L") else ("loader", "gunner")
    d_near, d_far = _crew_side(lay, side)
    fdrive = lay["drive"] == "front"
    racks = lay["racks"]
    engine = [("engine", 0.65), ("radiator", 0.3), ("fuel", 0.4 if lay["fuel"] == "rear" else 0.1)] + \
        ([] if fdrive else [("transmission", 0.4)])
    fighting = [("ammo", {"sponson": 0.75, "floor": 0.4, "turret": 0.2}[racks] * (0.5 if lay["wet"] else 1.0)),
                ("fuel", 0.45 if lay["fuel"] == "side" else 0.0), (near, 0.3), ("turret", 0.15), ("traverse", 0.12),
                (far, 0.2), ("commander", 0.12)]
    driving = [(d_near, 0.5), ("transmission", 0.35 if fdrive else 0.0), ("radio", 0.2), (d_far, 0.3),
               ("optics", 0.1)]
    if kind == "gun":
        men = [("gunner", 0.45), ("loader", 0.4), ("commander", 0.3), ("mg0", 0.2)]
        if zone == "shield":
            return [("sight", 0.3), ("gun", 0.25)] + men
        if zone == "carriage":
            return [("gun", 0.6), ("sight", 0.3), ("ammo", 0.2)] + [(s, p * 0.4) for s, p in men]
        return men + [("ammo", 0.15)]
    if kind == "boat":
        if zone == "ramp":
            return [("passengers", 0.8), ("passengers", 0.5), ("mg0", 0.15)]
        if zone == "hull_rear":
            return [("engine", 0.6), ("driver", 0.4), ("fuel", 0.35), ("transmission", 0.25), ("mg0", 0.2),
                    ("mg1", 0.2)]
        return [("passengers", 0.7), ("passengers", 0.35), ("driver", 0.15)]
    if kind == "soft":
        cab = [("driver", 0.5), ("gunner", 0.3), ("mg0", 0.15), ("radio", 0.15)]
        if zone == "bonnet":
            return [("radiator", 0.6), ("engine", 0.7), ("transmission", 0.25)] + [(s, p * 0.4) for s, p in cab]
        if zone == "cab":
            return cab + [("fuel", 0.25), ("passengers", 0.25)]
        if zone == "running_gear":
            return [("tracks", 1.0), ("transmission", 0.15)]
        if zone == "belly":
            return [("tracks", 1.0), ("transmission", 0.4), ("driver", 0.3), ("passengers", 0.3)]
        return [("passengers", 0.6), ("fuel", 0.35), ("ammo", 0.2), ("passengers", 0.3), ("gunner", 0.2),
                ("mg0", 0.15), ("transmission", 0.15)]
    # ---- tanks and armoured cars
    turret = [("gun", 0.3), ("sight", 0.25), ("mg0", 0.1), (near, 0.45), ("traverse", 0.2), (far, 0.3),
              ("commander", 0.25), ("ammo", 0.4 if racks == "turret" else 0.15), ("radio", 0.2 if not fdrive else 0.05),
              ("turret", 0.12)]
    if zone == "mantlet":
        return [("gun", 0.55), ("sight", 0.35), ("mg0", 0.2)] + turret[3:]
    if zone == "turret_front":
        return turret
    if zone == "turret_side":
        return [(near, 0.5), ("gun", 0.3), ("traverse", 0.2), ("commander", 0.3), (far, 0.3),
                ("ammo", 0.4 if racks == "turret" else 0.15), ("turret", 0.15), ("sight", 0.1)]
    if zone == "turret_rear":
        return [("ammo", 0.5 if racks == "turret" else 0.05), ("radio", 0.3 if not fdrive else 0.05),
                ("commander", 0.4), ("loader", 0.25), ("gun", 0.2), ("gunner", 0.2)]
    if zone == "turret_top":
        return [("commander", 0.4), ("optics", 0.3), (near, 0.25), (far, 0.25), ("gun", 0.15)]
    if zone == "hull_upper":
        return driving + fighting + [("engine", 0.25)]
    if zone == "hull_lower":
        return [("transmission", 0.7 if fdrive else 0.0), (d_near, 0.3), ("ammo", 0.3 if racks == "floor" else 0.05),
                (d_far, 0.15)] + fighting[2:]
    if zone in ("hull_side", "hull_side_lower"):
        pre = [("tracks", 0.6)] if zone == "hull_side_lower" else []
        if t < 0.28:
            return pre + [(d_near, 0.55), ("transmission", 0.3 if fdrive else 0.0), ("radio", 0.2), (d_far, 0.35)]
        if t < 0.66:
            mid = list(fighting)
            if zone == "hull_side_lower":
                mid[0] = ("ammo", 0.6 if racks == "floor" else 0.2)
            return pre + mid
        return pre + engine
    if zone == "running_gear":
        return [("tracks", 1.0)]
    if zone == "hull_rear":
        return [("radiator", 0.4)] + engine + [("ammo", 0.1), ("loader", 0.12), ("commander", 0.1)]
    if zone == "hull_top":
        return [(d_near, 0.3), (d_far, 0.3), ("ammo", 0.2), (near, 0.2), ("optics", 0.2)]
    if zone == "engine_deck":
        return [("engine", 0.6), ("radiator", 0.4), ("fuel", 0.35)]
    if zone == "belly":
        return [("tracks", 0.9), ("transmission", 0.35 if fdrive else 0.0), (d_near, 0.3), (d_far, 0.25),
                ("ammo", 0.35 if racks == "floor" else 0.05)]
    return []


def compartment(zone, t) -> str:
    """'driving', 'fighting', 'turret' or 'engine': where the round is when it gets in."""
    if zone in ("turret_front", "mantlet", "turret_side", "turret_rear", "turret_top", "shield", "crew",
                "carriage"):
        return "turret"
    if zone in ("hull_rear", "engine_deck", "bonnet"):
        return "engine"
    if zone in ("hull_upper", "hull_lower", "cab"):
        return "driving"
    if zone in ("hull_side", "hull_side_lower", "hull_top", "belly"):
        return "driving" if t < 0.28 else "fighting" if t < 0.66 else "engine"
    return "fighting"


# ---------------------------------------------------------------- hatches
def hatch_of(vt, seat) -> str | None:
    """The hatch a seat gets out by: 'hull', 'turret', or None (over the side: an open top, a lorry, a gun)."""
    kind = kind_of(vt)
    if kind not in ("tank", "armcar") or vt.open_top and seat not in ("driver", "mg1"):
        return None
    if seat in ("driver", "mg1") and kind == "tank":
        return "hull"
    return "turret" if has_turret(vt) or kind == "tank" else "hull"
