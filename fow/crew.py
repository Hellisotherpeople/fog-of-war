"""Crew stations.

A tank is five men doing five jobs.  The driver drives and sees through a slit; the
gunner lays and fires the main gun and the coaxial MG; the loader feeds it; the bow
gunner (the radio operator, usually) has a hull machine gun that points where the hull
points; the commander, head out of the hatch, finds targets and tells everyone else
what to do.  Short-handed crews double up: a three-man turret, a commander who is also
the gunner, a gun nobody's firing.

Every weapon belongs to a station.  Each manned station works on its own: the bow
gunner hoses a treeline while the gunner lays on a tank, and neither waits on the
other.  If you're in one of the seats you do that job and no other - the others are
done by the men around you, or not at all.
"""
from __future__ import annotations

from .gamemap import octant

NAMES = {"commander": "Commander", "gunner": "Gunner", "loader": "Loader", "driver": "Driver",
         "mg1": "Bow gunner", "mg2": "Machine gunner", "mg3": "Machine gunner", "mg0": "Machine gunner", "loader2": "Second loader"}
SHORT = {"commander": "Cdr", "gunner": "Gun", "loader": "Ldr", "loader2": "Ld2", "driver": "Drv", "mg0": "MG", "mg1": "Bow",
         "mg2": "MG", "mg3": "MG"}


def reinforce_tick(game) -> None:
    """Seamless automatic crew reinforcements for undermanned tanks, armoured vehicles, and guns.

    1. Immediate field remanning: nearby dismounted tank/gun crew (or willing infantry for essential seats)
       automatically walk over and climb aboard undermanned vehicles/guns.
    2. Frequent rear replacement drafts: dispatches trained replacement crew from the rear who walk right
       up and fill unmanned seats so vehicles stay fighting without manual micromanagement.
    """
    if game.__dict__.get("domain", "land") != "land" or game.map is None:
        return
    t = game.turn
    p = game.player
    # Track who is already heading to crew each vehicle
    heading: dict[int, int] = {}
    for a in game.actors:
        vid = a.ai.get("crew_for") if a.alive else None
        if vid is not None:
            heading[vid] = heading.get(vid, 0) + 1
    for v in game.vehicles:
        if v.dead or v.vt.crew < 2:
            continue
        if v.ai.get("dismounted_until", -999) > t:
            continue
        if v.abandoned:
            # Allow dismounted tank crews to reman quiet, salvageable, non-burning armed friendly vehicles
            from . import vdamage as _VD
            if v.burning or _VD.peek(v).get("burnt"):
                continue
            armed = (v.vt.main and _VD.state(v, "gun") > _VD.OUT and (v.ap + v.he) > 0) or \
                (any(_VD.state(v, f"mg{i}") > _VD.OUT for i in range(len(v.vt.mgs or ()))) and v.mg_ammo > 0)
            if not armed or any(e.side != v.side and e.active for e in game.near(v.x, v.y, 16)):
                continue
        # Hold the player's seat briefly after they step out (or while away at the aid post) so nobody snatches it
        awaiting = v.ai.get("awaiting_commander") == (p.id if p is not None else None) and \
            p is not None and p.alive and p.vehicle is None and t - v.ai.get("player_left_turn", -999) < 2400
        reserved = 1 if (awaiting or (v.ai.get("player_tank") and p is not None and p.alive and p.vehicle is None and
                         t - v.ai.get("player_left_turn", -999) < 90 and v.near(p.x, p.y) <= 20)) else 0
        need = v.vt.crew - v.crew - heading.get(v.id, 0) - reserved
        if need <= 0:
            continue
        is_player_v = p is not None and p.vehicle is v
        # 1. Nearby dismounted trained crew first (or nearby spare infantry if player's vehicle / unmanned gun)
        cands = []
        for a in game.near(v.x, v.y, 24, v.side):
            if a.is_player or not a.active or a.downed or a.vehicle is not None or a.z != 0:
                continue
            if a.ai.get("crew_for") is not None or a.ai.get("litter") or a.ai.get("post") is not None or \
                    a.ai.get("to_aid") is not None or a.carrying is not None:
                continue
            if a.squad is not None and (a.squad.leader is a or a.squad.player_led):
                continue
            trained = a.role in ("tank_crew", "crew", "gunner", "artillery", "at_soldier")
            if not trained:
                if not (is_player_v or v.crew <= 1 or v.vt.static) or max(abs(a.x - v.x), abs(a.y - v.y)) > 12:
                    continue
                if a.role not in ("rifleman", "smg_gunner", "lmg_assistant", "hmg_assistant"):
                    continue
            cands.append((0 if trained else 1, max(abs(a.x - v.x), abs(a.y - v.y)), a))
        cands.sort(key=lambda e: (e[0], e[1]))
        for _, _, a in cands[:need]:
            a.ai["crew_for"] = v.id
            heading[v.id] = heading.get(v.id, 0) + 1
            need -= 1
            if is_player_v:
                game.msg(f"{a.rank_short} {a.last_name} runs over to fill an empty seat on your {v.vt.name}.", "info")
        if need <= 0 or v.abandoned:
            continue
        # 2. Automatic trained rear replacement draft (more frequent for the player's tank/gun)
        cadence = 120 if is_player_v else 240
        if t - v.ai.get("crew_draft", -999) < cadence:
            continue
        from .logistics import sector_supply
        if sector_supply(game, v.side) < 0.2:
            continue
        from .spawn import make_soldier, place, free_tile_near
        v.ai["crew_draft"] = t
        role = "tank_crew" if not v.vt.static else "at_soldier"
        edge = game.home_edge(v.side)
        dx, dy = {"N": (0, -16), "S": (0, 16), "W": (-16, 0), "E": (16, 0)}.get(edge or "N", (0, -16))
        m = game.map
        sx = max(2, min(m.w - 3, v.x + dx))
        sy = max(2, min(m.h - 3, v.y + dy))
        spawned = 0
        for _ in range(min(need, 2 if is_player_v else 1)):
            spot = free_tile_near(game, sx, sy, 8) or free_tile_near(game, v.x, v.y, 12)
            if spot is None:
                break
            rep = make_soldier(game, v.nation, role)
            rep.side = v.side
            rep.squad = v.squad
            if v.vt.static:
                rep.skills["gunnery"] = max(rep.skills.get("gunnery", 5.0), 6.5)
            rep.ai["crew_for"] = v.id
            place(game, rep, spot[0], spot[1], 3)
            if v.squad is not None:
                if rep not in v.squad.members:
                    v.squad.members.append(rep)
                if v.active and v not in v.squad.vehicles:
                    v.squad.vehicles.append(v)
                v.squad.gone = False
            from . import looks
            looks.of(rep)
            spawned += 1
        if spawned and is_player_v:
            what = "crewman" if spawned == 1 else f"{spawned} replacement crewmen"
            game.msg(f"Replacement {what} coming up from the rear to man your {v.vt.name}.", "good")


def _mg_station(vt, i) -> str:
    """Which seat works machine gun i."""
    if vt.aa and not vt.main:
        return "gunner"                    # the quad mount: one man, four guns
    if i == 0 and (vt.main is None or vt.turret):
        return "gunner"                    # the coax - or the only gun
    return f"mg{i}"


def stations(vt) -> list[str]:
    """Seats in the order a crew fills them."""
    out = []
    if not vt.static:
        out.append("driver")
    if vt.main or vt.mgs:
        out.append("gunner")
    if vt.main and vt.crew >= 3:
        out.append("loader")
        if vt.get("loaders", 1) > 1:
            out.append("loader2")
    for i in range(len(vt.mgs or ())):
        s = _mg_station(vt, i)
        if s not in out:
            out.append(s)
    if vt.crew >= 3:
        out.append("commander")
    return out


def name(vt, st) -> str:
    if st.startswith("mg"):
        if vt.open_top or vt.static:
            return "Machine gunner"
        return "Bow gunner" if vt.main else "Hull gunner"
    if st == "gunner" and not vt.main:
        return "Gunner"
    return NAMES.get(st, st.title())


def manned(v) -> set:
    """The seats with a man in them.  The crew fills the important seats first - but a man just hit
    leaves his seat empty until the others have pulled him clear and one of them climbed across
    (v.ai["seat_out"], cleared by vdamage.tick)."""
    out_now = v.ai.get("seat_out") or {}
    key = (v.crew, v.player_crewed, v.__dict__.get("player_station"), tuple(sorted(out_now)))
    cache = v.__dict__.get("_manned")
    if cache and cache[0] == key:
        return cache[1]
    seats = stations(v.vt)
    n = v.crew
    out = set()
    ps = v.__dict__.get("player_station") if v.player_crewed else None
    if ps in seats:
        out.add(ps)
        n -= 1
    for s in seats:
        if n <= 0:
            break
        if s not in out and s not in out_now:
            out.add(s)
            n -= 1
    v._manned = (key, out)
    return out


def is_manned(v, st) -> bool:
    return st in manned(v)


def ai_manned(v, st) -> bool:
    """Manned by someone other than you."""
    return st in manned(v) and not (v.player_crewed and v.__dict__.get("player_station") == st)


def player_seat(v):
    return v.__dict__.get("player_station") if v.player_crewed else None


def default_seat(v, role=None) -> str:
    """Where you sit when you climb in: the most important empty seat (or the commander's)."""
    seats = stations(v.vt)
    # the seats not already filled by the rest of the crew (who fill them in order)
    others = v.crew - 1 if v.player_crewed else v.crew
    free = seats[max(0, others):]
    if free:
        return free[0]
    return seats[0] if seats else "driver"


def mgs_for(v, st) -> list[int]:
    return [i for i in range(len(v.vt.mgs or ())) if _mg_station(v.vt, i) == st]


def mg_arc_ok(v, i, tx, ty) -> bool:
    """Can MG i bear on the tile?  A bow gun or turretless hull MG only points where the hull does,
    and a jammed/hand-cranked turret coaxial MG only bears where the turret points."""
    vt = v.vt
    if vt.open_top or vt.static:
        return True
    want = octant(tx - v.x, ty - v.y)
    st = _mg_station(vt, i)
    if st == "gunner":
        from . import vdamage as VD
        if VD.turreted(vt):
            if VD.traverse(v) in ("hand", "jammed"):
                return (want - v.turret) % 8 in (0, 1, 7)
            return True
        if not vt.turret:
            return (want - v.facing) % 8 in (0, 1, 7)
        return True
    return (want - v.facing) % 8 in (0, 1, 7)


def can(v, action) -> tuple[bool, str]:
    """May the player, in their seat, do this?  Returns (ok, why not)."""
    st = player_seat(v)
    if st is None:
        return False, "You're a passenger."
    vt = v.vt
    if action == "drive":
        if vt.static:
            return False, "It doesn't drive."
        if st == "driver":
            return True, ""
        if st == "commander":
            return (True, "") if is_manned(v, "driver") else (False, "Nobody's in the driver's seat.")
        return False, f"You're the {name(vt, st).lower()} - the driver drives."
    if action == "main":
        if not vt.main:
            return False, "There's no main gun."
        if st == "gunner":
            return True, ""
        if st == "commander":
            return (True, "") if is_manned(v, "gunner") else (False, "Nobody's on the gun.")
        return False, f"You're the {name(vt, st).lower()} - the gunner has the gun."
    if action == "mg":
        if st == "commander":
            return (True, "") if any(ai_manned(v, _mg_station(vt, i)) for i in range(len(vt.mgs or ()))) \
                else (False, "Nobody's on the machine guns.")
        if mgs_for(v, st):
            return True, ""
        return False, f"You're the {name(vt, st).lower()} - there's no machine gun at your seat."
    if action == "ammo":
        return (True, "") if st in ("loader", "loader2", "gunner", "commander") else (False, "The loader chooses the rounds.")
    return True, ""


def target_word(e) -> str:
    vt = getattr(e, "vt", None)
    if vt is not None:
        return {"tank": "tank", "ltank": "light tank", "tankette": "tankette", "td": "tank destroyer",
                "spg": "assault gun", "halftrack": "half-track", "armcar": "armoured car", "truck": "truck",
                "car": "car", "atgun": "anti-tank gun", "aagun": "flak gun", "fieldgun": "gun",
                "lc": "landing craft", "amtrac": "amtrac"}.get(vt.vtype, "vehicle")
    role = getattr(e, "role", "")
    if role in ("lmg_gunner", "hmg_gunner"):
        return "machine gun"
    if role == "at_soldier":
        return "bazooka team"
    return "infantry"


def clock_word(v, tx, ty) -> str:
    """Target direction as a clock bearing off the hull's nose."""
    import math
    fx, fy = _FV[v.facing % 8]
    hull = math.atan2(fy, fx)
    ang = math.atan2(ty - v.y, tx - v.x)
    rel = (ang - hull) % (2 * math.pi)                 # clockwise on screen (y down)
    hour = int(round(rel / (2 * math.pi) * 12)) % 12
    return f"{12 if hour == 0 else hour} o'clock"


from .footprint import FACING_VEC as _FV   # noqa: E402


def seat_help(v, st) -> str:
    vt = v.vt
    if st == "driver":
        return "Move keys drive."
    if st == "gunner":
        bits = []
        if vt.main:
            bits.append("f fires the " + ("gun" if not vt.turret else "main gun") + ", F picks the round")
            if vt.turret:
                bits.append("move keys traverse the turret")
        if mgs_for(v, "gunner"):
            bits.append("v the " + ("coax" if vt.main else "machine gun"))
        s = "; ".join(bits) + "."
        return s[:1].upper() + s[1:] if bits else ""
    if st in ("loader", "loader2"):
        return "r hurries the next round, F changes the round."
    if st.startswith("mg"):
        return "v fires your gun" + ("" if vt.open_top or vt.static else " (it points where the hull points)") + "."
    if st == "commander":
        return "Move keys order the driver; f and v give the gunners a target; e for crew orders."
    return ""
