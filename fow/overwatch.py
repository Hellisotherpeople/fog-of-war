"""Player tactical overwatch: brace on a firing lane and snap-fire when an enemy enters it.

Obeys the exact same ballistics, ammo, recoil, LOS, suppression, and move-cost rules as manual fire.
Never touches game.rng unless the player has explicitly set overwatch and a shot is fired.
"""
from __future__ import annotations

import math

from . import actions as A
from . import combat as CB
from .senses import los_clear, player_can_see_actor, vehicle_visible

HALF_ANGLE_DEG = 35.0
HALF_ANGLE_RAD = math.radians(HALF_ANGLE_DEG)
SUPPRESS_BREAK = 75.0


def active(p) -> dict | None:
    if p is None:
        return None
    ow = p.ai.get("overwatch")
    return ow if isinstance(ow, dict) else None


def clear(game, p, reason: str | None = None):
    if p is None:
        return
    if p.ai.pop("overwatch", None) is not None and reason and game is not None and p.is_player:
        game.msg(reason, "info")


def can_watch(game, p, mg: bool = False) -> tuple[bool, str]:
    if p is None or not p.alive or not p.body.conscious:
        return False, "You're in no state to hold a lane."
    if p.state == "captive":
        return False, "You're a prisoner — you have no weapon to hold a lane with."
    if p.downed:
        return False, "You're down — get patched up first."
    if p.suppression >= SUPPRESS_BREAK:
        return False, "You're too pinned down to hold steady on a lane."
    if p.vehicle is not None:
        v = p.vehicle
        if not v.player_crewed or v.dead:
            return False, "You aren't manning a gun here."
        from . import crew as C
        ok, why = C.can(v, "mg" if mg else "main")
        if not ok:
            return False, why
        if not mg and v.mount is not None:
            if v.ammo_choice == "ap" and v.ap <= 0 and v.he <= 0:
                return False, "No main-gun rounds left."
            if v.ammo_choice == "he" and v.he <= 0 and v.ap <= 0:
                return False, "No main-gun rounds left."
        elif mg and v.mg_ammo <= 0:
            return False, "No machine-gun ammunition left."
        return True, ""
    w = p.weapon
    if w is None or w.t.kind != "gun":
        return False, "You need a firearm in your hands to watch a lane."
    if w.t.cat in ("mortar", "flamer"):
        return False, f"You can't hold snap-fire overwatch with a {w.t.name}."
    if w.jammed:
        return False, f"Your {w.t.name} is jammed — clear it first (r)."
    if w.loaded <= 0:
        return False, f"Your {w.t.name} is empty — reload first (r)."
    return True, ""


def set_watch(game, p, tx: int, ty: int, *, z: int | None = None, mg: bool = False) -> bool:
    ok, why = can_watch(game, p, mg=mg)
    if not ok:
        game.msg(why, "warn")
        return False
    ox, oy = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
    pz = 0 if p.vehicle is not None else getattr(p, "z", 0)
    if (tx, ty) == (ox, oy):
        game.msg("Pick a direction or lane to watch.", "info")
        return False
    ang = math.atan2(ty - oy, tx - ox)
    if p.vehicle is not None:
        v = p.vehicle
        rng = min(60, int(v.mount.rng if (not mg and v.mount is not None) else 36))
    else:
        rng = max(8, min(65, int(p.weapon.t.rng)))
    tz = pz if z is None else int(z)
    p.ai["overwatch"] = {
        "x": int(tx),
        "y": int(ty),
        "z": tz,
        "ang": ang,
        "rng": rng,
        "origin": (ox, oy, pz, id(p.vehicle) if p.vehicle is not None else 0),
        "mg": bool(mg),
        "since": game.turn,
    }
    p.aim_target = (int(tx), int(ty))
    p.aim_turns = max(1, getattr(p, "aim_turns", 0))
    from .senses import direction_word
    dword = direction_word(tx - ox, ty - oy)
    if p.vehicle is not None:
        game.msg(f"Gun laid {dword} — watching the lane. (Wait with . or z; * or moving cancels.)", "info")
    else:
        game.msg(f"You settle over the sights, watching {dword}. (Wait with . or z; * or moving cancels.)", "info")
    return True


def _angle_diff(a: float, b: float) -> float:
    d = (a - b + math.pi) % (2.0 * math.pi) - math.pi
    return abs(d)


def _pick_target(game, p, ow: dict):
    """Find the best visible hostile target inside the watched cone with clear LOS."""
    m = game.map
    ox, oy = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
    pz = 0 if p.vehicle is not None else getattr(p, "z", 0)
    ang = ow["ang"]
    rng = ow["rng"]
    mg = bool(ow.get("mg"))
    is_veh = p.vehicle is not None
    w = None if is_veh else p.weapon
    at_only = (not is_veh and w is not None and w.t.cat in ("at_launcher", "at_disposable"))
    high = is_veh or pz > 0

    best = None
    best_key = None

    # Check hostile vehicles
    want_veh = is_veh or at_only or (w is not None and w.t.cat == "at_rifle")
    for v in game.vehicles:
        if v.side == p.side or v.dead or v.abandoned:
            continue
        if not want_veh and not v.vt.open_top and v.vt.armor[0] > 6:
            continue
        dx, dy = v.x - ox, v.y - oy
        d = math.hypot(dx, dy)
        if d < 1.5 or d > rng:
            continue
        if _angle_diff(math.atan2(dy, dx), ang) > HALF_ANGLE_RAD:
            continue
        if not vehicle_visible(game, v):
            continue
        if not los_clear(game, ox, oy, v.x, v.y, high=True, z0=pz, z1=0):
            continue
        moved = getattr(v, "moved_turn", -999) >= game.turn - 1
        key = (0 if moved else 1, 0 if (at_only or (is_veh and not mg)) else 1, d)
        if best_key is None or key < best_key:
            best_key = key
            best = v

    # Check hostile soldiers (unless holding an anti-tank launcher)
    if not at_only and not (is_veh and not mg and p.vehicle.ammo_choice == "ap" and p.vehicle.ap > 0 and p.vehicle.he <= 0):
        from .ai import friends_in_line
        for a in game.actors:
            if a.side == p.side or not a.alive or a.state != "ok" or a.ai.get("civilian") or a.vehicle is not None:
                continue
            if a.downed:
                continue
            dx, dy = a.x - ox, a.y - oy
            d = math.hypot(dx, dy)
            if d < 1.0 or d > rng:
                continue
            if _angle_diff(math.atan2(dy, dx), ang) > HALF_ANGLE_RAD:
                continue
            if not player_can_see_actor(game, a):
                continue
            az = getattr(a, "z", 0)
            if not los_clear(game, ox, oy, a.x, a.y, high=high or az > 0, z0=pz, z1=az):
                continue
            if not is_veh and friends_in_line(game, p, a.x, a.y, cone=0.05, extra=2.0):
                continue
            moved = getattr(a, "moved_turn", -999) >= game.turn - 1
            fired = getattr(a, "fired_turn", -999) >= game.turn - 1
            key = (0 if moved else (1 if fired else 2), 1, d)
            if best_key is None or key < best_key:
                best_key = key
                best = a

    return best


def check(game) -> bool:
    """Called once per world_turn after NPCs act. Fires a real snap-shot if an enemy enters the watched lane."""
    p = getattr(game, "player", None)
    if p is None or game.__dict__.get("autopilot") or game.__dict__.get("domain", "land") != "land":
        return False
    ow = active(p)
    if ow is None:
        return False
    ox, oy = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
    pz = 0 if p.vehicle is not None else getattr(p, "z", 0)
    origin = (ox, oy, pz, id(p.vehicle) if p.vehicle is not None else 0)
    if origin != ow.get("origin"):
        clear(game, p)
        return False
    ok, why = can_watch(game, p, mg=bool(ow.get("mg")))
    if not ok:
        clear(game, p, f"Overwatch broken — {why[0].lower() + why[1:]}" if why else "Overwatch broken.")
        return False
    # Refresh player's sight so any enemy who just stepped into the lane is honestly seen
    if hasattr(game, "player_fov"):
        game.player_fov()
    # Holding the lane steadily improves aim along it
    if p.vehicle is None and p.weapon is not None and p.weapon.t.kind == "gun":
        mx = CB.max_aim(p, p.weapon.t)
        p.aim_turns = min(mx, getattr(p, "aim_turns", 0) + 1)
    tgt = _pick_target(game, p, ow)
    if tgt is None:
        return False
    # Fire!
    is_v = getattr(tgt, "vt", None) is not None
    label = tgt.vt.name if is_v else f"{tgt.rank_short} {tgt.last_name}"
    p.aim_target = (tgt.x, tgt.y)
    fired = False
    cost = 100
    if p.vehicle is not None:
        v = p.vehicle
        if ow.get("mg"):
            fired = bool(CB.vehicle_fire_mg(game, v, tgt.x, tgt.y, target=tgt, ordered=True))
            cost = 100
        else:
            if v.reload > 0:
                return False
            fired = bool(CB.vehicle_fire_main(game, v, tgt.x, tgt.y, target=tgt, ordered=True))
            cost = 120
    else:
        c = A.fire(game, p, tgt.x, tgt.y, tgt)
        if c:
            fired = True
            cost = c
    if fired:
        p.moves = min(p.moves, 0) - max(0, cost - 100)
        game.msg(f"Movement in your lane — you snap-fire at the {label}!", "combat")
        game.__dict__["_overwatch_fired"] = game.turn
        clear(game, p)
        return True
    return False
