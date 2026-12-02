"""Ballistics, explosions, damage to people, vehicles and terrain."""
from __future__ import annotations


import math

import numpy as np
import tcod

from . import tiles as T
from .body import PART_NAME
from .data.items import ITEMS
from .entities import riding
from .gamemap import octant

# silhouette half-width (tiles) and vertical exposure by stance
HALF_WIDTH = {0: 0.34, 1: 0.30, 2: 0.26}
VERTICAL = {0: 0.95, 1: 0.78, 2: 0.52}
LOW_COVER_STANCE = {0: 0.45, 1: 0.85, 2: 1.0}


# ====================================================================== accuracy

# ====================================================================== marksmanship
#
# Aim is a sight picture that takes time to build: a snap shot, an aimed shot, careful aim, a
# precise shot (and, through a scope, a long steady one).  Every level costs time - more for a
# long, heavy rifle than a pistol, more still if you're blown or hurt - and moving, flinching or
# switching targets throws it away.  Recoil is what each shot does to the next: it kicks the muzzle
# off the target and takes a moment to settle.  Full-power rifle rounds kick hard; a pistol-calibre
# SMG barely does, but a burst climbs.  Prone, braced, on a bipod or tripod, it's tamed.

CAL_KICK = {"3006": 1.0, "303": 0.95, "762r": 1.0, "792": 1.0, "792ds": 1.0, "8x56": 1.05, "8lebel": 1.0,
            "77jp": 0.95, "75fr": 0.9, "65jp": 0.7, "65it": 0.75, "792k": 0.6, "30carb": 0.4, "12ga": 1.3,
            "45acp": 0.42, "9mm": 0.3, "9glis": 0.3, "9x25": 0.34, "762t": 0.3, "763m": 0.3, "765l": 0.22,
            "8nambu": 0.25, "38200": 0.3, "55boys": 2.6, "145": 2.8, "20mm": 3.2}
AIM_MULT = (1.0, 0.78, 0.63, 0.53, 0.45)
AIM_WORD = ("snap shot", "aimed", "careful aim", "precise", "dead steady")
AIM_BASE = {"pistol": 45, "smg": 55, "shotgun": 50, "carbine": 60, "rifle": 75, "sniper": 90, "lmg": 90,
            "hmg": 70, "at_rifle": 100, "at_launcher": 110, "at_disposable": 100, "assault": 65}


def kick(t) -> float:
    """Degrees the muzzle jumps per round, standing, for an average man."""
    k = t.get("kick")
    if k:
        return k
    e = CAL_KICK.get(t.cal, max(0.2, t.dmg / 42.0))
    return 1.6 * e / max(0.6, t.weight / 4.0) ** 0.6


# Tiles a shooter can rest a forend or bipod on (standing in a trench/window, or behind low cover).
_REST_IN_KEYS = frozenset(("foxhole", "trench", "trench_snow", "dugout", "sandbags", "window", "window_broken",
                           "loophole", "scrape", "crater", "crater_big", "spider_hole"))
_REST_FLOOR_KEYS = frozenset(("upper_window", "upper_window_broken", "loophole", "parapet", "balcony"))
_REST_ADJ_KEYS = frozenset(("sandbags", "low_wall", "window", "window_broken", "loophole", "hedge", "rubble",
                            "rubble_heavy", "log", "crates", "boulder", "cordwood", "sacks", "handcart",
                            "water_trough", "sleeper_stack", "sheepfold", "teeth", "wall_brick", "wall_stone",
                            "wall_wood", "wall_log", "wall_concrete"))
_REST_LABEL = {
    "sandbags": "sandbags", "low_wall": "low wall", "window": "windowsill", "window_broken": "windowsill",
    "upper_window": "windowsill", "upper_window_broken": "windowsill", "loophole": "loophole",
    "parapet": "parapet", "balcony": "railing", "foxhole": "foxhole lip", "trench": "trench parapet",
    "trench_snow": "trench parapet", "dugout": "dugout lip", "scrape": "earth lip", "crater": "crater rim",
    "crater_big": "crater rim", "spider_hole": "hole lip", "hedge": "hedgerow", "rubble": "rubble",
    "rubble_heavy": "rubble", "log": "fallen trunk", "crates": "crates", "boulder": "rock",
    "cordwood": "stacked wood", "sacks": "sacks", "handcart": "cart", "water_trough": "trough",
    "sleeper_stack": "sleepers", "sheepfold": "wall", "teeth": "concrete",
    "wall_brick": "wall corner", "wall_stone": "wall corner", "wall_wood": "wall corner",
    "wall_log": "wall corner", "wall_concrete": "wall corner",
}


def weapon_rested(game, shooter, tx: int | None = None, ty: int | None = None) -> tuple[bool, str]:
    """(is_rested, short_reason) when a shooter's forend/bipod is steadied on cover or ground (zero RNG)."""
    if game is None or shooter is None or getattr(shooter, "vehicle", None) is not None:
        return False, ""
    w = getattr(shooter, "weapon", None)
    if w is None or w.t.kind != "gun" or w.t.cat in ("pistol", "mortar", "flamer"):
        return False, ""
    if shooter.moved_turn >= game.turn:
        return False, ""
    t = w.t
    if t.deploy and getattr(shooter, "deployed", False):
        return True, "tripod"
    st = getattr(shooter, "stance", 0)
    if st == 2 and t.cat in ("lmg", "hmg", "at_rifle"):
        return True, "bipod"
    m = game.map
    if m is None or not m.in_bounds(shooter.x, shooter.y):
        return False, ""
    z = getattr(shooter, "z", 0)
    if z > 0:
        from . import floors as FL
        ft = FL.tile_at(m, shooter.x, shooter.y, z)
        if ft is not None and ft.key in _REST_FLOOR_KEYS and st in (0, 1):
            return True, _REST_LABEL.get(ft.key, ft.name)
        return False, ""
    if z < 0:
        return False, ""
    # In-tile defensive firing position (foxhole, trench, crater rim, loophole, sandbags)
    here_key = T.DEFS[int(m.t[shooter.x, shooter.y])].key
    if here_key in _REST_IN_KEYS:
        if here_key in ("scrape", "crater", "crater_big") and st == 0:
            pass
        else:
            return True, _REST_LABEL.get(here_key, here_key)
    # Adjacent cover in the firing direction (or any direction for HUD status when tx is None)
    if st == 2:
        return False, ""
    if tx is not None and ty is not None:
        dx, dy = tx - shooter.x, ty - shooter.y
        sx = (1 if dx > 0 else -1 if dx < 0 else 0)
        sy = (1 if dy > 0 else -1 if dy < 0 else 0)
        checks = []
        if sx or sy:
            checks.append((sx, sy))
            if sx and sy:
                checks.append((sx, 0))
                checks.append((0, sy))
    else:
        checks = ((0, -1), (1, 0), (0, 1), (-1, 0))
    for cx, cy in checks:
        nx, ny = shooter.x + cx, shooter.y + cy
        if not m.in_bounds(nx, ny):
            continue
        k = T.DEFS[int(m.t[nx, ny])].key
        if k not in _REST_ADJ_KEYS:
            continue
        # Solid full walls only act as a corner rest when peeking or diagonal, not firing flat into the brick
        if k.startswith("wall_") and tx is not None and ty is not None and (cx, cy) == (sx, sy) and not getattr(shooter, "peek", None):
            continue
        if st == 0 and k in ("rubble", "log", "low_wall", "sandbags", "sacks", "water_trough", "teeth"):
            continue                               # (standing straight up behind knee-high cover isn't a rest)
        return True, _REST_LABEL.get(k, k)
    return False, ""


def recoil_per_round(a, t, rested: bool = False) -> float:
    r = kick(t)
    st = a.stance
    r *= {0: 1.0, 1: 0.75, 2: 0.45}[st]
    if t.deploy and a.deployed:
        r *= 0.3                                  # tripod
    elif t.cat == "lmg" and st == 2:
        r *= 0.7                                  # on its bipod
    elif rested:
        r *= 0.72                                 # forend/bipod steadied on cover
    from .skills import recoil_mult
    r *= recoil_mult(a)                           # a trained shoulder holds it down; a tired one doesn't
    from .physique import recoil_mult as held
    r *= held(a)                                  # (shoulders and weight behind the butt: his body's, not a trait's)
    if "shaky" in a.traits:
        r *= 1.15
    return r


def settle_recoil(a):
    """Once a second: the muzzle comes back down."""
    r = getattr(a, "recoil", 0.0)
    if r:
        a.recoil = 0.0 if r < 0.08 else r * 0.35


def max_aim(a, t) -> int:
    if t.cat == "shotgun":
        return 1
    if t.cat in ("pistol", "smg"):
        return 2
    if t.cat in ("at_launcher", "at_disposable"):
        return 2
    return 4 if t.scope else 3


def aim_time(a, t, game=None, tx: int | None = None, ty: int | None = None) -> int:
    """Moves to add one level of aim."""
    c = AIM_BASE.get(t.cat, 70)
    if t.cat in ("lmg", "hmg") and (a.stance == 2 or a.deployed):
        c *= 0.8
    elif t.weight > 6 and a.stance == 0:
        c *= 1.3                                   # a heavy gun held up offhand
    if game is not None:
        rested, rwhy = weapon_rested(game, a, tx, ty)
        if rested and rwhy not in ("tripod", "bipod"):
            c *= 0.84                              # resting the barrel settles the sights faster
    c *= 1 + a.body.aim_penalty() * 0.25
    if a.stamina < 35:
        c *= 1.3                                   # chest heaving, the sights won't settle
    if a.suppression > 30:
        c *= 1 + (a.suppression - 30) / 70
    from .skills import aim_time_mult
    c *= aim_time_mult(a, t.cat == "hmg")          # a trained eye (and hands that aren't numb)
    from .familiar import slow
    c *= slow(a, t)                                # whose sights are these?
    return int(c)


def aim_level(a, tx, ty) -> int:
    """The aim you'd have on (tx, ty) right now."""
    if a.aim_turns <= 0 or a.aim_target is None:
        return 0
    ax, ay = a.aim_target
    d = max(abs(ax - tx), abs(ay - ty))
    if d == 0:
        return a.aim_turns
    if d == 1:
        return max(0, a.aim_turns - 1)             # he moved a step: follow him, lose a little
    return 0


def after_shot_aim(a, t, rounds):
    """What firing does to the sight picture."""
    if rounds > 1:
        a.aim_turns = 0
        return
    bolt = t.cat in ("rifle", "sniper", "at_rifle") and t.shot_cost >= 100
    a.aim_turns = max(0, a.aim_turns - (2 if bolt else 1))


def _shooter_disp(game, shooter, weapon) -> tuple[float, float]:
    """Shooter-invariant dispersion base and multiplier (cached per actor/turn/state)."""
    t = weapon.t
    ai = getattr(shooter, "ai", None)
    nd = ai.get("needs") if isinstance(ai, dict) else None
    key = (game.turn, id(weapon), shooter.stance, int(shooter.suppression), round(weapon.condition, 2),
           int(weapon.heat), shooter.moved_turn >= game.turn - 1, shooter.deployed,
           int(getattr(shooter, "stamina", 100.0)), int(getattr(shooter, "fatigue", 0.0)),
           int(shooter.morale), round(getattr(shooter, "recoil", 0.0), 2),
           len(shooter.body.wounds), int(shooter.body.pain), int(shooter.body.morphine),
           round(shooter.body.__dict__.get("temp", 37.0), 1),
           int(ai.get("sleep_debt", 0.0)) if isinstance(ai, dict) else 0,
           int(nd.get("hunger", 0.0)) if isinstance(nd, dict) else 0,
           int(nd.get("thirst", 0.0)) if isinstance(nd, dict) else 0)
    c = shooter.__dict__.get("_disp_cache")
    if c is not None and c[0] == key:
        return c[1]
    from .skills import level, aim_mult, suppress_mult
    from .familiar import sloppy
    d = t.disp + (1 - weapon.condition) * 2.5
    skill = level(shooter, "gunnery" if t.cat == "hmg" else "marksmanship")
    d += max(0.0, (8 - skill)) * 0.14
    st = shooter.stance
    if t.deploy and not (st == 2 or shooter.deployed):
        d += 2.4                     # firing a tripod MG from the hip
    d += {0: 0.9, 1: 0.45, 2: 0.0}[st] * (1.4 if t.cat in ("lmg", "hmg") else 1.0)
    if shooter.moved_turn >= game.turn - 1:
        d += 1.2
    d += shooter.suppression / 28.0 * suppress_mult(shooter)      # (rounds going past shake a steady man less)
    d += shooter.body.aim_penalty()
    d += max(0.0, 35.0 - getattr(shooter, "stamina", 100.0)) / 35.0 * 0.9     # heaving chest
    if weapon.heat > 60:
        d += (weapon.heat - 60) / 25
    d += sloppy(shooter, t)
    if "temp" in shooter.body.__dict__:
        from .thermal import aim_penalty
        d += aim_penalty(shooter)                  # shaking with cold, or reeling in the heat
    if ai is not None:
        from .pace import aim_penalty as pace_penalty
        d += pace_penalty(game, shooter)           # firing on the run, or too tired to hold it steady
    mult = aim_mult(shooter, t.cat == "hmg")
    if ai is not None:
        if ai.get("ranged", -1) > game.turn and shooter.moved_turn < game.turn - 10:
            mult *= 0.88                           # ranged-in firing position (garrison.py)
        if ai.get("volley", -1) >= game.turn:
            mult *= 0.85                           # ambush volley (doctrine.py: feuerueberfall)
    sq = getattr(shooter, "squad", None)
    if sq is not None:
        fire_mod = (getattr(sq.order, "mod", None) or {}).get("fire", 1.0)
        if fire_mod and fire_mod != 1.0:
            mult /= max(0.5, min(1.5, fire_mod))   # concentrated fire drill vs hurried charge
    res = (d, mult)
    shooter.__dict__["_disp_cache"] = (key, res)
    return res


def dispersion(game, shooter, weapon, tx: int, ty: int, burst_index: int = 0) -> float:
    """Total angular error (degrees, 1 sigma) for a shot."""
    t = weapon.t
    base_d, mult = _shooter_disp(game, shooter, weapon)
    dist = math.hypot(tx - shooter.x, ty - shooter.y)
    from .weather import aim_penalty as weather_aim
    d = (base_d + weather_aim(game, shooter, dist)) * mult
    # darkness and smoke along the sight line degrade target acquisition
    from .senses import daylight
    dl = daylight(game)
    if dl < 0.5 and dist > 6:
        lit = game.__dict__.get("lit")
        m = game.map
        t_lit = bool(lit is not None and m.in_bounds(tx, ty) and lit[tx, ty])
        if not t_lit:
            d += (0.5 - dl) * min(2.4, dist * 0.08)
    m = game.map
    if m.smoke_box is not None and m.in_bounds(tx, ty):
        midx, midy = (shooter.x + tx) // 2, (shooter.y + ty) // 2
        sm = max(float(m.smoke[tx, ty]), float(m.smoke[midx, midy]))
        if sm > 0.35:
            d += min(2.5, sm * 0.85)
    if burst_index > 0:
        d += burst_index * 0.15
    sq = getattr(shooter, "squad", None)
    if sq is not None:
        fo = sq.rep.get("fire_order")
        if fo is not None and game.turn - fo[2] <= 8 and abs(fo[0] - tx) <= 2 and abs(fo[1] - ty) <= 2:
            d *= fo[3]                             # the section leader's fire control order: the range, the mark
    # careful aim
    lvl = min(aim_level(shooter, tx, ty), len(AIM_MULT) - 1)
    d *= AIM_MULT[lvl]
    # weapon rested on cover / bipod (steady forend cuts angular sway)
    rested, rwhy = weapon_rested(game, shooter, tx, ty)
    if rested and rwhy != "tripod":
        d *= 0.72 if t.cat in ("lmg", "hmg", "at_rifle", "sniper") else 0.80
    # the last round's kick (and this burst's climb) hasn't settled
    d += getattr(shooter, "recoil", 0.0)
    if t.scope and dist < 8:
        d += 0.8                 # scopes are useless up close
    if "crack_shot" in shooter.traits:
        d *= 0.8
    if "shaky" in shooter.traits:
        d *= 1.25
    return max(0.08, d)


def estimate_hit(game, shooter, weapon, target) -> float:
    """Rough probability that a single aimed shot hits the target (for AI and UI)."""
    dx, dy = target.x - shooter.x, target.y - shooter.y
    dist = max(1.0, math.hypot(dx, dy))
    sig = math.radians(dispersion(game, shooter, weapon, target.x, target.y))
    lateral_sigma = max(0.02, dist * math.tan(sig))
    stance = getattr(target, "stance", 0)
    hw = HALF_WIDTH.get(stance, 0.3) if not hasattr(target, "vt") else 0.55
    # probability |N(0, s)| < hw
    p_lat = math.erf(hw / (lateral_sigma * math.sqrt(2)))
    p_vert = VERTICAL.get(stance, 0.9) if not hasattr(target, "vt") else 1.0
    m = game.map
    if not hasattr(target, "vt"):
        from .floors import cover_from as _fcover
        fc = _fcover(game, target, shooter) if getattr(target, "z", 0) != 0 else 0
        cov = max(m.cover_toward(target.x, target.y, shooter.x, shooter.y), fc) / 100.0
        pos = max(m.pos_cover[target.x, target.y], fc) / 100.0
        p_vert *= (1 - pos * {0: 0.4, 1: 0.75, 2: 0.95}[stance])
        p_cover = 1 - cov * LOW_COVER_STANCE[stance]
        dz = (getattr(target, "z", 0) or 0) - (getattr(shooter, "z", 0) or 0)
        if dz:
            # shooting up at a window is awkward; shooting down is easy - and the angle exposes him
            p_cover *= 0.82 if dz > 0 else 1.08
            p_vert *= 1.05 if dz < 0 else 0.95
    else:
        p_cover = 1.0
    rng_pen = 1.0
    if dist > weapon.t.rng:
        rng_pen = max(0.1, 1 - (dist - weapon.t.rng) / (weapon.t.rng * 1.5))
    return max(0.0, min(0.99, p_lat * p_vert * p_cover * rng_pen))


def describe_chance(p: float) -> tuple[str, tuple]:
    if p > 0.75:
        return "a sure thing", (140, 240, 140)
    if p > 0.5:
        return "a good shot", (180, 230, 120)
    if p > 0.3:
        return "a fair chance", (230, 210, 100)
    if p > 0.15:
        return "a long shot", (240, 160, 80)
    if p > 0.05:
        return "a prayer", (240, 110, 80)
    return "hopeless", (200, 70, 70)


# ====================================================================== firing

def fire_weapon(game, shooter, weapon, tx: int, ty: int, target=None, *, mode=None,
                area=False, suppress_mult: float = 1.0, min_rounds: int = 0) -> int:
    if shooter.is_player and game.__dict__.get("drill"):
        game.stats["drill_shots"] += 1
    from .conduct import attack
    with attack(game, shooter, (tx, ty), target):
        return _fire_weapon(game, shooter, weapon, tx, ty, target, mode=mode, area=area,
                            suppress_mult=suppress_mult, min_rounds=min_rounds)


def _fire_weapon(game, shooter, weapon, tx, ty, target=None, *, mode=None, area=False,
                 suppress_mult: float = 1.0, min_rounds: int = 0):
    """Fire the wielded gun at a tile.  Returns moves spent."""
    t = weapon.t
    if not weapon.functional:
        if shooter.is_player:
            game.msg(f"The {t.name} is broken. It needs replacement or workshop repair.", "warn")
        return 50
    if t.cat == "flamer":
        return fire_flamer(game, shooter, weapon, tx, ty)
    if t.cat == "mortar":
        return fire_mortar(game, shooter, weapon, tx, ty)
    if t.cat in ("at_launcher", "at_disposable"):
        return fire_launcher(game, shooter, weapon, tx, ty, target)
    if weapon.jammed:
        return 50
    if weapon.loaded <= 0:
        game.emit_sound(shooter.x, shooter.y, 8, "click", "a dry click", shooter.side, shooter)
        return 50
    mode = mode or weapon.mode_name
    if target is not None or area:
        from .skills import use
        use(game, shooter, "gunnery" if t.cat == "hmg" else "marksmanship", 0.04)  # a round at a real target: a little
    rounds = 1
    cost = t.shot_cost
    if mode == "auto" or (t.modes == ("auto",)):
        rounds = min(weapon.loaded, t.burst + game.rng.randint(-1, 2))
        cost = t.burst_cost
    if min_rounds > rounds and weapon.loaded > rounds:
        rounds = min(weapon.loaded, min_rounds)
        cost = int(cost * (1.0 + 0.55 * (rounds - 1)))
    rounds = max(1, rounds)
    rested, _ = weapon_rested(game, shooter, tx, ty)
    ox, oy = shooter.x, shooter.y
    base_ang = math.atan2(ty + 0.5 - (oy + 0.5), tx + 0.5 - (ox + 0.5))
    max_range = max(t.rng * 3, 30)
    hits = 0
    # sustained fire wanders
    wander = 0.0
    for i in range(rounds):
        if weapon.loaded <= 0:
            break
        weapon.loaded -= 1
        if i >= 1 and t.mag > 10 and shooter.is_player:
            weapon.known_rounds = False           # (a burst from a big magazine: you've lost count)
        if weapon.heat <= 0:
            game.__dict__.setdefault("hot_guns", []).append(weapon)       # (it cools in anybody's hands, or nobody's)
        weapon.heat += t.heat
        shooter.stats["shots"] += 1
        # jam check
        jam = t.jam * (1 + max(0.0, weapon.heat - 70) / 40)
        jam += (1 - weapon.condition) * .12
        if weapon.mag_item is not None:
            jam += (1 - weapon.mag_item.condition) * .18
        rounds_condition = (weapon.mag_item.data or {}).get("rounds_condition", 1.) if weapon.mag_item is not None else \
            (weapon.data or {}).get("rounds_condition", 1.)
        jam += (1 - rounds_condition) * .18
        if weapon.data and game.turn - weapon.data.get("clean", -10 ** 9) < 3 * 86400:
            jam *= 0.5                            # (the armourer's been over it: a new spring, clean and oiled)
        if game.map.climate in ("desert", "volcanic"):
            jam *= 1.8
        if game.map.climate == "winter":
            jam *= 1.3
        if weapon.mag_item is not None and not weapon.mag_item.functional:
            jam = 1.
        if game.rng.random() < jam:
            weapon.jammed = True
            if shooter.is_player:
                game.msg(f"Your {t.name} jams!", "warn")
            break
        disp = dispersion(game, shooter, weapon, tx, ty, i)
        if area:
            disp += 2.0
        err = math.radians(game.rng.gauss(0, disp)) + wander
        if rounds > 1:
            wander += math.radians(game.rng.gauss(0, 0.25))
        shooter.recoil = min(6.0, getattr(shooter, "recoil", 0.0) + recoil_per_round(shooter, t, rested=rested))
        for _ in range(t.pellets):
            ang = base_ang + err + (math.radians(game.rng.gauss(0, 2.5)) if t.pellets > 1 else 0)
            res = trace_projectile(game, ox, oy, ang, max_range, t.dmg, t.pen, "bullet", shooter,
                                   target, t.name, mg=(t.cat in ("lmg", "hmg")),
                                   eff_range=t.rng, suppress_mult=suppress_mult)
            if res == "hit":
                hits += 1
    shooter.stats["hits"] += hits
    if hits and target is not None and getattr(target, "side", shooter.side) != shooter.side:
        from .skills import learn
        learn(game, shooter, "hit", 0.5 + min(2.0, math.hypot(tx - ox, ty - oy) / 25.0))   # (a hit teaches: more, at range)
    shooter.fired_turn = game.turn
    shooter.deployed = shooter.deployed or (t.deploy and shooter.stance == 2)
    loud = t.loud
    game.emit_sound(ox, oy, loud, "gunfire", t.sound, shooter.side, shooter, weapon=t.id, extra=rounds)
    game.effect_flash(ox, oy)
    # en-bloc clips fly out when empty (and a Garand pings)
    if t.feed == "clip" and weapon.loaded == 0 and weapon.mag_item is not None:
        weapon.mag_item = None
    if t.feed == "clip" and weapon.loaded == 0 and t.id == "m1_garand":
        game.emit_sound(ox, oy, 25, "ping", "the ping of an ejected Garand clip", shooter.side, shooter)
        if shooter.is_player:
            game.msg("*ping* The empty clip flies out.", "info")
    after_shot_aim(shooter, t, rounds)
    from .familiar import learn, level
    fam = level(shooter, t)
    if fam < 1.0:
        if t.cat in ("rifle", "sniper", "at_rifle", "shotgun") and t.shot_cost >= 100:
            cost = int(cost * (1 + (1 - fam) * 0.4))   # fumbling the bolt
        learn(game, shooter, t, 0.0035 * min(rounds, 4))
    return cost


def trace_projectile(game, ox: int, oy: int, ang: float, max_range: float, dmg: float, pen: float,
                     kind: str, shooter, intended, source_name: str, *, mg=False,
                     from_explosion=False, eff_range=40, skip_first=True, air=False, ricochets=0,
                     z: int | None = None, suppress_mult: float = 1.0) -> str:
    """Trace a single projectile.  Returns 'hit', 'terrain', 'vehicle' or 'miss'."""
    m = game.map
    cos_a, sin_a = math.cos(ang), math.sin(ang)
    fx = ox + 0.5 + cos_a * max_range
    fy = oy + 0.5 + sin_a * max_range
    path = tcod.los.bresenham((ox, oy), (int(math.floor(fx)), int(math.floor(fy))))
    sx, sy = ox + 0.5, oy + 0.5
    rng = game.rng
    shooter_side = shooter.side if shooter is not None else None
    sz = z if z is not None else (getattr(shooter, "z", 0) if shooter is not None and hasattr(shooter, "body") else 0)
    tz = getattr(intended, "z", sz) if intended is not None and hasattr(intended, "body") else sz
    up = sz > 0
    cellar = sz < 0
    own_top = None
    if up and not from_explosion and shooter is not None and hasattr(shooter, "body"):
        from .floors import inside, open_top
        own_top = open_top(game, shooter)
    if cellar:
        from .floors import tile_at as _ftile
    endx, endy = ox, oy
    result = "miss"
    n = len(path)
    energy = dmg
    through = 1.0          # energy left after punching through cover
    above = _men_above(game, intended) if not cellar else {}
    for i in range(1 if skip_first else 0, n):
        x, y = int(path[i][0]), int(path[i][1])
        if not (0 <= x < m.w and 0 <= y < m.h):
            break
        endx, endy = x, y
        dist = math.hypot(x - ox, y - oy)
        # damage falloff past effective range
        if kind == "bullet":
            energy = dmg * through * (max(0.35, 1 - (dist - eff_range) / (eff_range * 2.5)) if dist > eff_range else 1.0)
        elif kind == "frag":
            energy = dmg * through * max(0.25, 1 - dist / max_range)
        # ---- creatures
        if cellar:
            a = game.actor_at(x, y, sz)
        elif tz > 0 and above and (x, y) in above:
            a = above[(x, y)]                         # aimed upstairs: ground-floor men don't shield the window
        else:
            a = game.soldier_at.get((x, y))
            if a is not None and a.z < 0:
                a = None                              # (under the floor: nothing flying from above reaches the cellar)
            if above and (a is None or a is shooter):
                cand = above.get((x, y))
                if cand is not None and (from_explosion or cand is intended or cand.z == sz or (intended is None and air)):
                    a = cand
                elif cand is not None and intended is None and dist >= 3.0 and rng.random() < 0.35:
                    a = cand                          # area/suppressive fire can catch men in upper windows
        if a is not None and (a is not shooter or from_explosion or ricochets) and a.alive:
            cx, cy = x + 0.5 - sx, y + 0.5 - sy
            perp = abs(cx * sin_a - cy * cos_a)
            st = 2 if a.downed else a.stance
            hw = HALF_WIDTH[st]
            if a.moved_turn >= game.turn - 1 and a.ai.get("pace_now") in ("run", "sprint") and not from_explosion:
                hw *= 0.75 if a.ai.get("pace_now") == "run" else 0.6     # a running man is hard to lead
            if from_explosion:
                hw += 0.15
            if perp < hw + 0.02:
                vert = VERTICAL[st]
                pc = m.pos_cover[x, y] / 100.0
                if a.z > 0:
                    from .floors import cover_from
                    pc = (cover_from(game, a, shooter) if shooter is not None else 0) / 100.0   # his sill, not the street's
                if not air:
                    vert *= (1 - pc * {0: 0.4, 1: 0.75, 2: 0.95}[st])
                else:
                    vert = 0.8 * (1 - pc * 0.5)
                if from_explosion and st == 2:
                    vert *= 0.6
                if rng.random() < vert:
                    hit_actor(game, a, energy, "fragment" if kind == "frag" else "gunshot",
                              shooter, source_name, from_pos=(ox, oy))
                    result = "hit"
                    break
            # near miss: heavy suppression handled below
        # ---- someone leaning out of cover into this tile
        pa = getattr(game, "peek_at", {}).get((x, y))
        if pa is not None and pa is not shooter and pa.alive and getattr(pa, "peek", None) and \
                (pa.z == sz if cellar else pa.z >= 0) and \
                (pa.x + pa.peek[0], pa.y + pa.peek[1]) == (x, y):
            cx, cy = x + 0.5 - sx, y + 0.5 - sy
            if abs(cx * sin_a - cy * cos_a) < 0.35 and rng.random() < 0.3:
                hit_actor(game, pa, energy, "fragment" if kind == "frag" else "gunshot", shooter, source_name,
                          from_pos=(ox, oy), part=rng.choice(("head", "head", "r_arm", "l_arm", "torso")))
                result = "hit"
                break
        # ---- vehicles
        v = None if cellar else game.vehicle_at.get((x, y))
        if v is not None and v is not shooter and v is not getattr(shooter, "vehicle", None) and not v.dead:
            if i > 0 or not skip_first:
                # Plunging small-arms fire from upper floors drops straight into open-topped hulls/crews.
                vface = 3 if (up and not from_explosion and v.vt.open_top and dist <= sz * 12) else None
                hit_vehicle(game, v, (pen if pen else (4 if kind == "bullet" else 2)) * through, energy, ox, oy,
                            shooter, source_name, kind="bullet" if kind == "bullet" else "frag", face=vface)
                result = "vehicle"
                break
        # ---- terrain
        if cellar:
            fd = _ftile(m, x, y, sz)
            if fd is None or (not fd.see and not fd.walk):
                result = "terrain"
                break
            tid = fd.id
        else:
            tid = m.t[x, y]
        if own_top is not None and inside(own_top, x, y):
            continue                                  # out through the belfry, over the parapet
        cover = T.COVER[tid]
        if up and cover > 0 and T.SEE[tid] and not T.TALL[tid]:
            cover = 0                                 # fired down from a window: over the hedges and the walls
        if cover > 0 and not air:
            see = T.SEE[tid]
            tall = T.TALL[tid]
            chance = 0.0
            if not see and cover >= 90:
                chance = 1.0
            elif dist <= 1.5 and see:
                chance = 0.0          # shooting over/through your own cover
            else:
                nxt = None
                if i + 1 < n:
                    nx_, ny_ = int(path[i + 1][0]), int(path[i + 1][1])
                    nxt = game.soldier_at.get((nx_, ny_))
                if nxt is not None:
                    st = 2 if nxt.downed else nxt.stance
                    chance = cover / 100.0 * (0.85 if tall else LOW_COVER_STANCE[st])
                else:
                    chance = cover / 100.0 * (0.55 if tall else 0.2)
            if from_explosion:
                chance = min(1.0, chance * 1.3)
            if chance > 0 and rng.random() < chance:
                from .ballistics import impact, surface_normal
                previous = tuple(int(c) for c in path[max(0, i - 1)])
                normal = surface_normal(m, x, y, (cos_a, sin_a), previous)
                outcome, retained, outgoing = impact(T.DEFS[int(tid)], energy, pen * through,
                                                     (cos_a, sin_a), normal, kind, rng.random())
                if not cellar:
                    projectile_hits_tile(game, x, y, energy, pen * through, kind, outcome=outcome)
                if outcome == "ricochet" and ricochets < 2 and max_range - dist > 2:
                    game.emit_sound(x, y, 45, "ricochet", "a bullet ricocheting", None, None)
                    reflected = math.atan2(outgoing[1], outgoing[0]) + math.radians(rng.uniform(-3, 3))
                    result = trace_projectile(game, *previous, reflected, (max_range - dist) * math.sqrt(retained),
                                              energy * retained, pen * through * retained, kind, shooter, None,
                                              source_name + " (ricochet)", mg=mg, eff_range=max(1, eff_range - dist),
                                              ricochets=ricochets + 1, z=sz)
                    break
                if outcome != "penetrate":
                    result = "terrain"
                    break
                through *= retained
                energy *= retained
                if energy < 8:
                    result = "terrain"
                    break
        elif not T.SEE[tid] and not T.WALK[tid]:
            if not air:
                result = "terrain"
                break
    # suppression along the path
    if kind == "bullet":
        amt = (9.0 if mg else 6.0) * suppress_mult
        if dmg >= 60:
            amt = 14.0 * suppress_mult
        suppress_line(game, ox, oy, endx, endy, amt, shooter_side, exclude=shooter, z=sz)
    elif kind == "frag":
        suppress_line(game, ox, oy, endx, endy, 2.0, None, exclude=None, z=sz)
    if kind == "bullet":
        game.effect_tracer(ox, oy, endx, endy, mg)
    return result


def _men_above(game, intended=None) -> dict:
    """The men on upper floors by the tile they stand over (they keep their own store: game.soldier_at_z).
    One to a tile: the man aimed at, else the lowest."""
    out = {}
    for (x, y, z), a in (getattr(game, "soldier_at_z", None) or {}).items():
        if z <= 0:
            continue
        o = out.get((x, y))
        if o is None or a is intended or (o is not intended and z < o.z):
            out[(x, y)] = a
    return out


def _man_in_path(game, x, y, above, shooter=None):
    """Who a rocket or a shell meets over this tile: the man on the ground, else the man at the window above
    it (the same reading as trace_projectile; nothing flying reaches the cellar)."""
    a = game.soldier_at.get((x, y))
    if a is not None and a.z < 0:
        a = None
    if above and (a is None or a is shooter):
        a = above.get((x, y), a)
    return a


def _men_in_flame(game, x, y, above):
    """Flame fills what it is put into: the man on the ground and the man on the floor over him both burn
    (a jet through the door goes up the stairwell and out of the upper windows)."""
    a = game.soldier_at.get((x, y))
    out = [a] if a is not None and a.z >= 0 else []
    b = above.get((x, y)) if above else None
    if b is not None and b is not a:
        out.append(b)
    return out


def projectile_hits_tile(game, x, y, energy, pen, kind, outcome=None) -> bool:
    """Damage a tile from a bullet/fragment.  Returns True if it passes through."""
    m = game.map
    tid = int(m.t[x, y])
    d = T.DEFS[tid]
    if d.window and d.key == "window":
        damage_tile(game, x, y, 999)
        if game.player and math.hypot(x - game.player.x, y - game.player.y) < 20:
            game.emit_sound(x, y, 35, "glass", "breaking glass", None, None)
        return True
    if T.HP[tid] > 0:
        damage_tile(game, x, y, max(1, energy / 12))
    if outcome is None:
        from .ballistics import impact
        outcome = impact(d, energy, pen, kind=kind)[0]
    return outcome == "penetrate"


def _nerve(a) -> float:
    """What fire coming in does to this man (skills.suppress_mult: a boy flinches, an old hand doesn't)."""
    from .skills import suppress_mult
    return suppress_mult(a)


def suppress_line(game, x0, y0, x1, y1, amount, shooter_side, exclude=None, z=0):
    pos, actors = game.actor_array()
    if not actors:
        return
    sx, sy = x1 - x0, y1 - y0
    L2 = float(sx * sx + sy * sy)
    if L2 < 1:
        return
    index = game.__dict__.get("_native_near")
    if index is not None and hasattr(index, "segment_near"):
        hits = index.segment_near(float(x0), float(y0), float(x1), float(y1), 2.2, 0.02)
    else:
        p0 = np.array([x0, y0], np.float32)
        seg = np.array([sx, sy], np.float32)
        rel = pos - p0
        tproj = np.clip((rel @ seg) / L2, 0.0, 1.0)
        closest = p0 + np.outer(tproj, seg)
        d = np.sqrt(((pos - closest) ** 2).sum(axis=1))
        hits = [(int(k), float(d[k])) for k in np.nonzero((d < 2.2) & (tproj > 0.02))[0]]
    cellar = z < 0
    for k, dk in hits:
        a = actors[k]
        az = getattr(a, "z", 0)
        if a is exclude or not a.alive:
            continue
        if cellar:
            if az != z:
                continue                          # cellar fire only suppresses men in the cellar
        elif az < 0:
            continue                              # surface fire doesn't suppress men down in a cellar
        f = (1 - dk / 2.2)
        mult = 0.35 if (shooter_side is not None and a.side == shooter_side) else 1.0
        before = a.suppression
        a.suppression = min(100.0, a.suppression + amount * f * mult * (0.6 if a.stance == 2 else 1.0) *
                            _nerve(a))
        if shooter_side is not None and a.side != shooter_side:
            a.ai["fired_on"] = (int(x0), int(y0), game.turn)      # the crack and the thump: where it came from
            if before < 65.0 <= a.suppression and not a.ai.get("civilian") and \
                    game.__dict__.get("_pin_msg_turn") != game.turn:
                by_player = (exclude is not None and getattr(exclude, "is_player", False)) or \
                    (game.player is not None and game.player.vehicle is not None and
                     game.player.vehicle is exclude and game.player.vehicle.player_crewed)
                if by_player:
                    from .senses import player_can_see_actor
                    if player_can_see_actor(game, a):
                        game.__dict__["_pin_msg_turn"] = game.turn
                        game.msg(f"Your fire pins the {a.role_name.lower()} down!", "good")
        if a.is_player and dk < 1.3 and game.turn != game.ai_last_whizz:
            game.ai_last_whizz = game.turn
            game.near_miss()


def suppress_zone(game, ox: int, oy: int, tx: int, ty: int, amount: float, shooter_side,
                  exclude=None, radius: int = 2, z: int = 0) -> int:
    """Beaten-zone suppression splash around (tx, ty) from deliberate covering fire (zero RNG)."""
    m = game.map
    if m is None or not m.in_bounds(tx, ty):
        return 0
    pinned = 0
    cellar = z < 0
    for a in game.near(tx, ty, radius, None):
        if a is exclude or not a.alive or a.vehicle is not None:
            continue
        az = getattr(a, "z", 0)
        if cellar:
            if az != z:
                continue
        elif az < 0:
            continue
        d = math.hypot(a.x - tx, a.y - ty)
        if d > radius + 0.5:
            continue
        if not blast_clear(m, tx, ty, a.x, a.y, z=az):
            continue
        f = max(0.3, 1.0 - d / (radius + 1.0))
        mult = 0.25 if (shooter_side is not None and a.side == shooter_side) else 1.0
        before = a.suppression
        a.suppression = min(100.0, a.suppression + amount * f * mult * (0.65 if a.stance == 2 else 1.0) * _nerve(a))
        if shooter_side is not None and a.side != shooter_side:
            a.ai["fired_on"] = (int(ox), int(oy), game.turn)
            if before < 65.0 <= a.suppression:
                pinned += 1
                if not a.ai.get("civilian") and game.__dict__.get("_pin_msg_turn") != game.turn:
                    by_player = (exclude is not None and getattr(exclude, "is_player", False)) or \
                        (game.player is not None and game.player.vehicle is not None and
                         game.player.vehicle is exclude and game.player.vehicle.player_crewed)
                    if by_player:
                        from .senses import player_can_see_actor
                        if player_can_see_actor(game, a):
                            game.__dict__["_pin_msg_turn"] = game.turn
                            game.msg(f"Your suppressing fire pins the {a.role_name.lower()} down!", "good")
    return pinned


# ====================================================================== damage to people

def hit_actor(game, a, dmg, kind, attacker, source, from_pos=None, part=None, silent=False):
    if not a.alive:
        return None
    if a.ai.get("drill_target") and game.__dict__.get("drill"):
        game.stats["drill_hits"] += 1
    rng = game.rng
    covered = False
    if from_pos is not None and a.stance > 0:
        cov = game.map.cover_toward(a.x, a.y, from_pos[0], from_pos[1])
        covered = cov >= 50
    if part is None:
        part = a.body.pick_part(rng, 2 if a.downed else a.stance, covered)
    # helmet
    if part == "head" and a.helmet is not None and kind in ("gunshot", "fragment", "blast") and dmg < 60:
        p = (a.helmet.t.prot_frag if kind in ("fragment", "blast") else a.helmet.t.prot_bullet) * a.helmet.condition
        a.helmet.condition -= dmg / 800
        if rng.random() < p:
            if a.is_player:
                game.msg("Something slams into your helmet! Your ears ring.", "hurt")
            elif game.can_see(a.x, a.y):
                game.msg(f"A round spangs off {game.name_of(a)}'s helmet.", "combat", a.pos)
            a.body.stunned = max(a.body.stunned, 2)
            a.suppression = min(100, a.suppression + 30)
            return None
    if kind in ("gunshot", "fragment"):
        from .equipment import damage as damage_equipment
        # A hit can perforate the clothes, webbing or pack at that part of the body.
        candidates = ([a.invent.slots.get("body")] if part == "torso" else [])
        if part == "torso" and rng.random() < .35:
            candidates.append(a.invent.slots.get(rng.choice(("rig", "pack"))))
        if part in ("l_arm", "r_arm") and rng.random() < .2:
            candidates.append(a.weapon)
        for item in candidates:
            if item is not None and not damage_equipment(game, item, dmg * .45, a.x, a.y):
                a.remove_item(item)
    dmg *= rng.uniform(0.75, 1.25)
    already_incapacitated = a.downed or not a.body.conscious
    res = a.body.damage(rng, part, dmg, kind)
    if a.downed != already_incapacitated:
        game.note_status(a)
    if res.get('dead'):
        a.ai['incapacitated_before_fatal_hit'] = already_incapacitated
    a.hit_turn = game.turn
    pl = game.player
    if pl is not None and attacker is not None and (attacker is pl or attacker is pl.vehicle) and a is not pl:
        duty = getattr(game, "duty", None)
        if duty is not None:
            if a.side == pl.side or a.ai.get('civilian'):
                duty.on_friendly_hit(game, a, killed=res.get("dead", False), attacker=attacker)
            elif a.state == "surrendered" and not a.ai.get("_shot_as_pow"):
                a.ai["_shot_as_pow"] = True
                duty.on_prisoner_shot(game, a)
    a.suppression = min(100, a.suppression + 35)
    game.map.blood[a.x, a.y] = min(255, int(game.map.blood[a.x, a.y]) + 60)
    if dmg > 30:
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            xx, yy = a.x + dx, a.y + dy
            if game.map.in_bounds(xx, yy) and rng.random() < 0.3:
                game.map.blood[xx, yy] = min(255, int(game.map.blood[xx, yy]) + 30)
    if attacker is not None and hasattr(attacker, "side"):
        a.body.killer = attacker
    pname = PART_NAME[part]
    if not silent:
        game.report_hit(a, attacker, pname, res, kind, source, from_pos=from_pos)
    if res.get("dead"):
        cause = {"gunshot": f"a {source} round", "fragment": f"{source} fragments",
                 "blast": source, "burn": "burns", "cut": source, "blunt": source}.get(kind, source)
        if part == "head" and kind == "gunshot":
            cause += " to the head"
        a.body.cause = a.body.cause or cause
        game.kill(a, attacker)
    else:
        if res.get("disabled") and part in ("l_leg", "r_leg"):
            a.stance = 2
        if a.body.downed() or not a.body.conscious:
            a.stance = 2
        game.on_wounded(a, attacker, res)
    return res


# ====================================================================== vehicles

FACE_NAMES = ("front", "side", "rear", "top")


def vehicle_face(v, ox, oy) -> int:
    o = octant(ox - v.x, oy - v.y)
    if o < 0:
        return 3
    rel = (o - v.facing) % 8
    if rel in (0,):
        return 0
    if rel in (1, 7):
        return 0 if hash((ox, oy, v.id)) % 2 else 1
    if rel in (2, 6):
        return 1
    if rel in (3, 5):
        return 1 if hash((ox, oy, v.id)) % 2 else 2
    return 2


def _riders_hit(game, v, source, attacker=None):
    """Men riding on the outside of a tank take what hits it: splinters, spall, the blast."""
    for a in list(v.passengers):
        if riding(a) and a.alive and game.rng.random() < 0.45:
            hit_actor(game, a, game.rng.uniform(10, 45), "fragment", attacker, f"a hit on the {v.vt.name} ({source})")


def hit_vehicle(game, v, pen, dmg, ox, oy, attacker, source, kind="ap", he_power=0, face=None, aim=None, cal=0):
    was_alive, hp, crew = not v.dead, v.hp, v.crew
    v.ai["hit_turn"] = game.turn
    if attacker is not None and (ox, oy) != (v.x, v.y):
        v.ai["hit_dir"] = octant(ox - v.x, oy - v.y)          # (the crew look round to where it came from)
    if v.passengers:
        _riders_hit(game, v, source, attacker)
    result = _hit_vehicle(game, v, pen, dmg, ox, oy, attacker, source, kind, he_power, face, aim, cal)
    p = game.player
    if was_alive and p is not None and attacker is not None and (attacker is p or attacker is p.vehicle) \
            and v is not p.vehicle and v.side == p.side and (v.hp < hp or v.crew < crew or v.dead):
        game.duty.on_friendly_hit(game, v, attacker=attacker)
    return result


def _hit_vehicle(game, v, pen, dmg, ox, oy, attacker, source, kind="ap", he_power=0, face=None, aim=None, cal=0):
    """A hit on a vehicle: which plate, at what angle, whether it got in, and what lay in its path
    (vdamage.resolve).  Returns the hit's story, or None if it was a wreck already."""
    from . import vdamage as VD
    if v.dead:
        return None
    return VD.resolve(game, v, pen, dmg, ox, oy, attacker, source, kind, he_power, face, aim, cal)


def _vehicle_crew_casualty(game, v, attacker, source, seen, quiet=False):
    """A crewman (or a man riding) hit: one of the manned seats, at random."""
    from . import vdamage as VD
    VD.random_crew_hit(game, v, attacker, source, seen, quiet=quiet)


def destroy_vehicle(game, v, attacker, source, catastrophic=False):
    if v.dead:
        return
    from . import vdamage as VD
    VD.credit(game, v, attacker, source, "blown up" if catastrophic else "destroyed")
    escaped = VD.escapers(game, v, catastrophic)     # (worked out while she still stands: who reaches a hatch)
    v.dead = True
    v.hp = 0
    # Witnesses see the knockout before its solid wreck tiles obscure the point
    # of impact. Recording afterward would lose almost every tank kill report.
    if attacker is not None and hasattr(attacker, "kills") and not VD.peek(v).get("counted"):
        attacker.kills += 1
        pv = game.player.vehicle if game.player is not None else None
        if attacker is game.player or (pv is not None and attacker is pv):
            game.stats["vehicles_killed"] += 1
            game.command.on_kill(game, v)
            from . import renown
            renown.event(game, "vehicle")
    if v.ai.get("convoy"):
        from .rear import convoy_hit
        convoy_hit(game, v, attacker)             # a cut in the road on the war map
    m = game.map
    cells = v.cells()
    game.lift_vehicle(v)
    # the hulk stays where it died, as big as the vehicle was
    wrecked = []
    for cx, cy in cells:
        if m.in_bounds(cx, cy) and not T.WATER[m.t[cx, cy]]:
            m.set(cx, cy, "wreck")
            wrecked.append((cx, cy))
    if wrecked:
        m.refresh_rect(min(c[0] for c in wrecked), min(c[1] for c in wrecked),
                       max(c[0] for c in wrecked) + 1, max(c[1] for c in wrecked) + 1)
    m.fire[v.x, v.y] = max(int(m.fire[v.x, v.y]), 3)
    m.lights.append([v.x, v.y, 5, game.turn + 400])
    if game.can_see(v.x, v.y):
        game.msg(f"{game.name_of_vehicle(v)} is destroyed!", "death", v.pos)
    game.emit_sound(v.x, v.y, 95 if catastrophic else 80, "explosion",
                    "a vehicle cooking off" if catastrophic else "a heavy explosion", None, None)
    if catastrophic:
        explode(game, v.x, v.y, 180, 3, frags=20, frag_dmg=22, attacker=attacker,
                source=f"an exploding {v.vt.name}", crater=False, fire=2, self_vehicle=v)
    # survivors bail out
    game.bail_out(v, escaped, catastrophic)
    if escaped:
        VD.bailed(game, v, escaped)


def abandon_vehicle(game, v):
    if v.abandoned or v.dead:
        return
    from . import vdamage as VD
    out = VD.escapers(game, v)                     # the hatches each man can reach; the wounded; the fire
    VD.credit(game, v, *(VD.peek(v).get("last_by") or (None, None)), "abandoned")
    v.abandoned = True
    game.bail_out(v, out, False)
    v.crew = 0
    VD.bailed(game, v, out)
    if game.can_see(v.x, v.y):
        game.msg(f"Hatches fly open on {game.name_of_vehicle(v)}: the crew are bailing out!" if out else
                 f"A hatch opens on {game.name_of_vehicle(v)}. Nobody comes out.", "combat", v.pos)


# ====================================================================== terrain

def damage_tile(game, x: int, y: int, dmg: float) -> bool:
    m = game.map
    if not m.in_bounds(x, y):
        return False
    tid = int(m.t[x, y])
    if T.HP[tid] <= 0:
        return False
    m.hp[x, y] -= int(dmg)
    if m.hp[x, y] > 0:
        return False
    into = int(T.INTO[tid])
    if tid in T.EXPLODE:
        p, r, f = T.EXPLODE[tid]
        game.pending_explosions.append([x, y, p, r, f, game.rng.randint(0, 3)])
    if T.DOOR[tid] and game.can_see(x, y):
        game.msg("A door is blown off its hinges.", "combat", (x, y))
    m.t[x, y] = into
    m.hp[x, y] = T.HP[into]
    # bridge collapse
    if T.DEFS[tid].key == "bridge":
        game.msg("The bridge collapses into the water!", "warn", (x, y))
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                xx, yy = x + dx, y + dy
                if m.in_bounds(xx, yy) and m.t[xx, yy] == tid and game.rng.random() < 0.6:
                    m.t[xx, yy] = into
        game.mark_terrain_dirty(x - 2, y - 2, x + 3, y + 3)
    else:
        game.mark_terrain_dirty(x, y)
    return True


# ====================================================================== explosions

def explode(game, x: int, y: int, power: float, radius: int, *, frags: int = 0,
            frag_dmg: float = 20, pen: float = 0, attacker=None, source="an explosion",
            crater=True, fire: int = 0, smoke: float = 0, self_vehicle=None, air_burst=False,
            contact=False, z: int = 0, direct_vehicle=None, ox: int | None = None, oy: int | None = None):
    from .conduct import attack
    with attack(game, attacker, (x, y), collateral=True):
        return _explode(game, x, y, power, radius, frags=frags, frag_dmg=frag_dmg, pen=pen,
                        attacker=attacker, source=source, crater=crater, fire=fire, smoke=smoke,
                        self_vehicle=self_vehicle, air_burst=air_burst, contact=contact, z=z,
                        direct_vehicle=direct_vehicle, ox=ox, oy=oy)


def _explode(game, x, y, power, radius, *, frags=0, frag_dmg=20, pen=0, attacker=None,
             source="an explosion", crater=True, fire=0, smoke=0, self_vehicle=None, air_burst=False,
             contact=False, z=0, direct_vehicle=None, ox=None, oy=None):
    m = game.map
    rng = game.rng
    if not m.in_bounds(x, y):
        return
    from . import floors as FLOORS
    if power >= 12:
        FLOORS.breach(game, x, y, power, z)     # the floor over the blast, and under it
    game.effect_explosion(x, y, radius)
    loud = min(120, 80 + power / 12)
    game.emit_sound(x, y, loud, "explosion", source, None, None, power=power)
    water = T.WATER[m.t[x, y]]
    if water >= 2:
        power *= 0.6
        frags = frags // 4
        crater = False
        game.effect_splash(x, y)
        game.audio("splash", x, y, 70)
    from .equipment import blast as damage_equipment
    damage_equipment(game, x, y, power, radius)
    # ---- blast on soldiers
    pos, actors = game.actor_array()
    if power >= 20:
        imp = game.__dict__.setdefault("impacts", [])      # (where the shells are falling: ai.beaten_zone)
        imp.append((x, y, game.turn))
        if len(imp) > 60:
            del imp[:len(imp) - 60]
    if actors:
        d = np.sqrt(((pos - np.array([x, y], np.float32)) ** 2).sum(axis=1))
        if power >= 20:
            for k in np.nonzero(d <= radius + 10)[0]:
                actors[k].ai["near_shell"] = game.turn          # close enough to throw yourself flat
        for k in np.nonzero(d <= radius + 0.5)[0]:
            a = actors[k]
            if not a.alive or a.vehicle is not None:
                continue
            dist = float(d[k])
            if dist > 0.5 and not blast_clear(m, x, y, a.x, a.y, z=z if a.z == z else 0):
                continue
            f = max(0.0, 1 - dist / (radius + 1)) ** 1.6
            dmg = power * 0.55 * f
            a.ai["shelled"] = game.turn
            if a.z < 0 and z >= 0:
                dmg *= 0.08                          # in the cellar under a surface blast: dust, ringing ears, alive
                f *= 0.3
            elif a.z != z:
                dmg *= 0.35 if a.z > 0 else 0.5      # a floor between you and it: breaks the blast, not the shrapnel
                f *= 0.6
            st = 2 if a.downed else a.stance
            if dist >= 1:
                dmg *= {0: 1.0, 1: 0.8, 2: 0.55}[st]
                pc = m.pos_cover[a.x, a.y] / 100.0
                dmg *= (1 - pc * 0.8) if not air_burst else (1 - pc * 0.3)
            else:
                dmg *= 1.6
            if dmg >= 3:
                hits = 1 + (dmg > 40) + (dmg > 90)
                for _ in range(hits):
                    part = a.body.pick_part(rng, st)
                    hit_actor(game, a, dmg / hits, "blast", attacker, source, part=part,
                              silent=(_ > 0))
                    if not a.alive:
                        break
            if a.alive:
                a.suppression = min(100.0, a.suppression + 50 * f + 15)
                if f > 0.15:
                    a.body.deaf = max(a.body.deaf, int(40 * f) + 5)
                    if a.stance < 2 and rng.random() < f:
                        a.stance = 2
                        a.moves -= 100
    # ---- fragments
    if frags > 0:
        n = min(frags, 48)
        fd = frag_dmg * (frags / n) ** 0.5
        rrange = radius * 2.6 + 3
        for _ in range(n):
            ang = rng.uniform(0, math.tau)
            trace_projectile(game, x, y, ang, rrange * rng.uniform(0.5, 1.0), fd, 2, "frag",
                             attacker if attacker is not None else None, None, source,
                             from_explosion=True, skip_first=False, air=air_burst, z=z)
    # ---- vehicles
    for v in list(game.vehicles):
        if v.dead or v is self_vehicle:
            continue
        if abs(v.x - x) + abs(v.y - y) > radius + 16:
            continue
        dist = min(math.hypot(cx - x, cy - y) for cx, cy in v.cells())
        if dist <= radius + 8:
            v.ai["near_blast"] = game.turn          # shells bursting close: heads down, hatches shut
        if dist <= radius:
            f = max(0.0, 1 - dist / (radius + 1))
            # Direct-fire HE hits the face toward the shooter, NOT the thin roof (face=3 is for plunging indirect fire)
            direct = v is direct_vehicle and ox is not None and oy is not None
            face = None if direct else (3 if dist < 1 else None)
            hx, hy = (ox, oy) if direct else (x, y)
            hit_vehicle(game, v, pen, power * 0.4 * f, hx, hy, attacker, source, kind="he",
                        he_power=power * f + pen * 8 * (dist < 1), face=face)
            if fire and dist < 1.5 and not v.dead:
                # a bottle on the engine deck: burning petrol, not blast, is what it does to a tank
                from . import vdamage as _VD
                _VD.flame_hit(game, v, "deck", 0.75, seen=game.can_see(v.x, v.y))
    # ---- terrain
    rt = int(max(0, min(radius, power / 110)))
    for dx in range(-rt, rt + 1):
        for dy in range(-rt, rt + 1):
            dist = math.hypot(dx, dy)
            if dist > rt + 0.3:
                continue
            xx, yy = x + dx, y + dy
            if not m.in_bounds(xx, yy):
                continue
            tdmg = power * 2.2 * (1 - dist / (rt + 1.2))
            if contact and dist == 0:
                # A deliberately seated demolition charge couples into the
                # contacted structure. This game-scale factor makes masonry
                # breachable while reinforced concrete still takes repeat work.
                # Nearby terrain and soldiers receive the ordinary blast.
                tdmg *= 5
            damage_tile(game, xx, yy, tdmg)
            m.scorch[xx, yy] = 1
            if fire and rng.random() < 0.5:
                ignite(game, xx, yy, fire)
            elif power > 150 and T.FLAM[m.t[xx, yy]] > 20 and rng.random() < 0.15:
                ignite(game, xx, yy, 1)
    if crater and power >= 70 and not water:
        key = "crater_big" if power >= 380 else "crater"
        cx, cy = x, y
        if T.DIG[m.t[cx, cy]] or T.DEFS[int(m.t[cx, cy])].key in ("road", "paved", "cobble", "runway",
                                                                   "rubble_light", "burnt", "shingle"):
            m.set(cx, cy, key)
            game.mark_terrain_dirty(cx, cy)
        if power >= 700:
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if m.in_bounds(cx + dx, cy + dy) and T.DIG[m.t[cx + dx, cy + dy]]:
                    m.set(cx + dx, cy + dy, "crater")
            game.mark_terrain_dirty(cx - 1, cy - 1, cx + 2, cy + 2)
    # dust / smoke puff
    dust = smoke if smoke else min(3.0, power / 120)
    if dust > 0:
        r = max(1, int(radius / 2)) if not smoke else 3
        m.smoke[max(0, x - r):x + r + 1, max(0, y - r):y + r + 1] += dust
    if game.is_night():
        m.lights.append([x, y, max(3, radius + 2), game.turn + 1])
    # sympathetic mine detonation
    for dx in range(-2, 3):
        for dy in range(-2, 3):
            mn = m.mines.get((x + dx, y + dy))
            if mn and rng.random() < 0.3 * power / 200:
                del m.mines[(x + dx, y + dy)]
                game.pending_explosions.append([x + dx, y + dy, 70 if mn.kind != "at" else 200,
                                                2 if mn.kind != "at" else 3, 0, 1])


def blast_clear(m, x0, y0, x1, y1, z: int = 0) -> bool:
    if z != 0:
        from .floors import tile_at as _ftile
        for px, py in tcod.los.bresenham((x0, y0), (x1, y1))[1:-1]:
            fd = _ftile(m, px, py, z)
            if fd is not None and not fd.walk and not fd.see and fd.cover >= 90:
                return False
        return True
    for px, py in tcod.los.bresenham((x0, y0), (x1, y1))[1:-1]:
        tid = m.t[px, py]
        if not T.WALK[tid] and not T.SEE[tid] and T.COVER[tid] >= 90:
            return False
    return True


def ignite(game, x, y, intensity=2):
    m = game.map
    if not m.in_bounds(x, y):
        return
    if T.WATER[m.t[x, y]]:
        return
    if T.FLAM[m.t[x, y]] > 0 or intensity >= 3:
        m.fire[x, y] = max(int(m.fire[x, y]), intensity * 20)


# ====================================================================== special weapons

def fire_flamer(game, shooter, weapon, tx, ty) -> int:
    t = weapon.t
    if weapon.loaded <= 0:
        return 50
    weapon.loaded -= 1
    ox, oy = shooter.x, shooter.y
    dist = min(t.rng, max(1, int(math.hypot(tx - ox, ty - oy))))
    ang = math.atan2(ty - oy, tx - ox)
    game.emit_sound(ox, oy, t.loud, "flamer", t.sound, shooter.side, shooter)
    m = game.map
    pts = []
    for k in range(1, dist + 1):
        wob = game.rng.gauss(0, 0.12)
        x = int(round(ox + math.cos(ang + wob) * k))
        y = int(round(oy + math.sin(ang + wob) * k))
        if not m.in_bounds(x, y):
            break
        pts.append((x, y))
        if not T.WALK[m.t[x, y]] and not T.SEE[m.t[x, y]]:
            # splashes against walls and through embrasures
            break
    above = _men_above(game)
    for i, (x, y) in enumerate(pts):
        spread = [(x, y)] + ([(x + game.rng.randint(-1, 1), y + game.rng.randint(-1, 1))]
                             if i > dist // 2 else [])
        for sx, sy in spread:
            if not m.in_bounds(sx, sy):
                continue
            ignite(game, sx, sy, 3)
            for a in _men_in_flame(game, sx, sy, above):
                if a is not shooter and a.alive:
                    a.body.burning = max(a.body.burning, game.rng.randint(3, 8))
                    hit_actor(game, a, t.dmg * game.rng.uniform(0.7, 1.3), "burn", shooter, "a flamethrower")
                    a.suppression = 100
            v = game.vehicle_at.get((sx, sy))
            if v and not v.dead:
                if v.vt.open_top or v.static:
                    for _ in range(2):
                        _vehicle_crew_casualty(game, v, shooter, "a flamethrower", True)
                else:
                    from . import vdamage as _VD
                    _VD.flame_hit(game, v, "deck", 0.35, seen=game.can_see(v.x, v.y))   # (down through the louvres)
    # flames through embrasures roast bunker occupants
    if pts:
        ex, ey = pts[-1]
        if T.WINDOW[m.t[ex, ey]]:
            for dx in range(-2, 3):
                for dy in range(-2, 3):
                    a = game.soldier_at.get((ex + dx, ey + dy))
                    if a and a.alive and a is not shooter and game.rng.random() < 0.6:
                        hit_actor(game, a, t.dmg, "burn", shooter, "a flamethrower")
                        a.suppression = 100
    game.effect_flame(pts)
    shooter.fired_turn = game.turn
    return t.shot_cost


def fire_launcher(game, shooter, weapon, tx, ty, target=None) -> int:
    t = weapon.t
    if weapon.loaded <= 0:
        return 50
    ox, oy = shooter.x, shooter.y
    dist = math.hypot(tx - ox, ty - oy)
    if dist < t.min_rng:
        if shooter.is_player:
            game.msg("Too close - the warhead won't even arm at this range.", "warn")
        return 0
    weapon.loaded -= 1
    disp = dispersion(game, shooter, weapon, tx, ty) + (0.5 if dist > t.rng else 0)
    ang = math.atan2(ty + 0.5 - (oy + 0.5), tx + 0.5 - (ox + 0.5)) + math.radians(game.rng.gauss(0, disp))
    game.emit_sound(ox, oy, t.loud, "rocket", t.sound, shooter.side, shooter)
    game.effect_flash(ox, oy)
    # backblast (1 and 2 tiles behind the tube)
    if t.backblast:
        for step in (1, 2):
            bx, by = int(round(ox - math.cos(ang) * step)), int(round(oy - math.sin(ang) * step))
            if (bx, by) == (ox, oy) or not game.map.in_bounds(bx, by):
                continue
            a = game.actor_at(bx, by, shooter.z)          # (the man behind him on his own storey)
            if a and a is not shooter and a.alive:
                hit_actor(game, a, game.rng.uniform(14, 34) if step == 1 else game.rng.uniform(10, 26),
                          "burn", shooter, "backblast")
        bx, by = int(round(ox - math.cos(ang) * 2)), int(round(oy - math.sin(ang) * 2))
        game.map.smoke[max(0, bx - 1):bx + 2, max(0, by - 1):by + 2] += 1.0
        # firing from inside a roofed room is dangerous (open roofs and parapets vent freely)
        enclosed = bool(T.FLOOR[game.map.t[ox, oy]]) if shooter.z == 0 else False
        if shooter.z != 0:
            from .floors import tile_at as _ftile
            fd = _ftile(game.map, ox, oy, shooter.z)
            enclosed = bool(fd is not None and fd.key not in ("roof_slate", "parapet"))
        if enclosed:
            hit_actor(game, shooter, game.rng.uniform(5, 20), "blast", shooter, "backblast in an enclosed space")
    m = game.map
    max_r = int(t.rng * 1.6)
    path = tcod.los.bresenham((ox, oy), (int(ox + math.cos(ang) * max_r), int(oy + math.sin(ang) * max_r)))
    impact = None
    hit_v = None
    iz = 0                                            # the storey it bursts on
    above = _men_above(game, target)
    own = getattr(shooter, "vehicle", None)
    from .floors import inside
    own_house = m.building_at(ox, oy) if shooter.z > 0 else None
    aimed_house = m.building_at(target.x, target.y) if target is not None and getattr(target, "z", 0) > 0 else None
    for i in range(1, len(path)):
        x, y = int(path[i][0]), int(path[i][1])
        if not m.in_bounds(x, y):
            break
        v = game.vehicle_at.get((x, y))
        if v and not v.dead and v is not own:         # (fired from the back of his own carrier it goes over the side)
            from . import vdamage as VD
            hit_vehicle(game, v, t.pen * game.rng.uniform(0.9, 1.05), 220, ox, oy, shooter, t.name, kind="heat",
                        aim=VD.aim_point(v, ox, oy, t.pen, dist, "heat"))
            impact = (x, y)
            hit_v = v
            break
        a = _man_in_path(game, x, y, above, shooter)
        if a and a is not shooter and a.alive and (a is target or game.rng.random() < 0.35):
            impact, iz = (x, y), max(0, a.z)
            break
        if own_house is not None and inside(own_house[0], x, y):
            continue                                  # out of his own upper window: the walls below aren't in the way
        tid = m.t[x, y]
        if (not T.WALK[tid] and T.COVER[tid] > 40) or (T.COVER[tid] > 60 and game.rng.random() < 0.5):
            impact = (x, y)
            if aimed_house is not None and target is not None and inside(aimed_house[0], x, y):
                iz = target.z                         # (aimed at the upper window: it is that storey's wall it hits)
            damage_tile(game, x, y, t.pen * 3)
            break
        if target is None and i >= max(abs(tx - ox), abs(ty - oy)) + game.rng.randint(-1, 1):
            impact = (x, y)
            break
    if impact is None:
        impact = (int(path[-1][0]), int(path[-1][1]))
        if not m.in_bounds(*impact):
            impact = (max(0, min(m.w - 1, impact[0])), max(0, min(m.h - 1, impact[1])))
    game.effect_tracer(ox, oy, impact[0], impact[1], False, rocket=True)
    explode(game, impact[0], impact[1], t.blast, t.blast_r, frags=t.frags, frag_dmg=t.frag_dmg,
            attacker=shooter, source=f"a {t.name} warhead", crater=False, z=iz, self_vehicle=hit_v)
    shooter.fired_turn = game.turn
    if t.cat == "at_disposable" and shooter.weapon is weapon:
        shooter.remove_item(weapon)
        game.map.add_item(ox, oy, weapon)  # spent tube
        weapon.data = {"spent": True}
    return t.shot_cost


def fire_mortar(game, shooter, weapon, tx, ty, *, smoke: bool = False, scatter: bool = True) -> int:
    t = weapon.t
    # Mortars need overhead clearance: cannot fire from cellars or under a roofed floor
    m = game.map
    roofed = shooter.z < 0 or (shooter.z == 0 and bool(T.FLOOR[m.t[shooter.x, shooter.y]]))
    if shooter.z > 0:
        from .floors import tile_at as _ftile
        fd = _ftile(m, shooter.x, shooter.y, shooter.z)
        roofed = bool(fd is not None and fd.key not in ("roof_slate", "parapet"))
    if roofed:
        if shooter.is_player:
            game.msg("You can't fire a mortar under a roof — move into the open.", "warn")
        return 0
    ammo = shooter.ammo_for(weapon)
    if ammo is None:
        return 50
    dist = math.hypot(tx - shooter.x, ty - shooter.y)
    if dist < t.min_rng or dist > t.rng:
        return 0
    ammo.count -= 1
    if ammo.count <= 0:
        shooter.remove_item(ammo)
    game.emit_sound(shooter.x, shooter.y, t.loud, "mortar", t.sound, shooter.side, shooter)
    # scatter grows with range and skill (skipped when fire direction centre already applied mission scatter)
    from .skills import now, use
    use(game, shooter, "gunnery", 0.5)
    if scatter:
        sig = dist * 0.06 + (8 - now(shooter, "gunnery")) * 0.45 + shooter.suppression / 40
        ix = int(round(tx + game.rng.gauss(0, sig)))
        iy = int(round(ty + game.rng.gauss(0, sig)))
    else:
        ix, iy = int(tx), int(ty)
    flight = 3 + int(dist / 15)
    game.schedule_shell(ix, iy, flight, t.blast, t.blast_r, t.frags, t.frag_dmg, shooter,
                        f"a {t.name} bomb", whistle=True, side=shooter.side, smoke=smoke)
    shooter.fired_turn = game.turn
    return t.shot_cost


def melee_attack(game, attacker, target, move=None) -> int:
    """Hand to hand: see melee.py."""
    from .melee import attack
    return attack(game, attacker, target, move)


def vehicle_fire_main(game, v, tx, ty, target=None, ammo=None, *, ordered=False) -> bool:
    from .conduct import attack
    with attack(game, v, (tx, ty), target, controlled=ordered):
        return _vehicle_fire_main(game, v, tx, ty, target, ammo)


def _vehicle_fire_main(game, v, tx, ty, target=None, ammo=None):
    mt = v.mount
    if mt is None or not v.gun_ok or v.reload > 0:
        return False
    from . import vdamage as VD
    if v.vt.turret and not v.static and VD.traverse(v) in ("hand", "jammed") and \
            (octant(tx - v.x, ty - v.y) - v.turret) % 8 not in (0, 1, 7):
        return False                                   # the gun doesn't point there, and won't swing quickly
    # Fixed casemate / static gun arc enforcement (cannot shoot sideways out of hull)
    if not v.vt.turret and abs((octant(tx - v.x, ty - v.y) - v.facing + 4) % 8 - 4) > 1:
        return False
    rng = game.rng
    ammo = ammo or v.ammo_choice
    if mt.flame:
        # the fuel trailer: 400 gallons, about eighty one-second bursts
        fuel = v.ai.setdefault("flame_fuel", 80)
        if fuel <= 0:
            if v.player_crewed:
                game.msg(f"The {v.vt.name}'s flame fuel is gone.", "warn")
            return False
        v.ai["flame_fuel"] = fuel - 1
        if v.vt.turret and VD.turret_turns(v):
            v.turret = octant(tx - v.x, ty - v.y)
        own_cells = set(v.cells())
        pts = []
        ang = math.atan2(ty - v.y, tx - v.x)
        dist = min(mt.rng, int(math.hypot(tx - v.x, ty - v.y)))
        for k in range(1, dist + 1):
            x, y = int(round(v.x + math.cos(ang) * k)), int(round(v.y + math.sin(ang) * k))
            if not game.map.in_bounds(x, y):
                break
            if (x, y) in own_cells:
                continue
            pts.append((x, y))
            if not T.WALK[game.map.t[x, y]] and not T.SEE[game.map.t[x, y]]:
                break
        above = _men_above(game)
        for x, y in pts:
            ignite(game, x, y, 3)
            for a in _men_in_flame(game, x, y, above):
                if a.alive and a.vehicle is not v:
                    hit_actor(game, a, 45, "burn", v, f"{v.vt.name}'s flame gun")
                    a.body.burning = max(a.body.burning, 4)
                    a.suppression = 100
            ov = game.vehicle_at.get((x, y))
            if ov and ov is not v and not ov.dead:
                if ov.vt.open_top or ov.static:
                    for _ in range(2):
                        _vehicle_crew_casualty(game, ov, v, f"{v.vt.name}'s flame gun", True)
                else:
                    VD.flame_hit(game, ov, "deck", 0.5, seen=game.can_see(ov.x, ov.y))
        game.effect_flame(pts)
        game.emit_sound(v.x, v.y, 70, "flamer", "the roar of a flame tank", v.side, v)
        v.reload = int(mt.reload_cost * VD.reload_mult(v))
        v.fired_turn = game.turn
        VD.fire_strain(game, v)
        return True
    if ammo == "ap" and v.ap <= 0:
        ammo = "he"
    if ammo == "he" and v.he <= 0:
        ammo = "ap" if v.ap > 0 else None
    if ammo is None:
        return False
    if ammo == "ap":
        v.ap -= 1
    else:
        v.he -= 1
    if v.vt.turret and VD.turret_turns(v):
        v.turret = octant(tx - v.x, ty - v.y)
    elif not v.vt.turret:
        v.turret = v.facing
    dist = math.hypot(tx - v.x, ty - v.y)
    disp = mt.disp + (0.6 if v.moved_turn >= game.turn - 1 else 0) + (0.8 if v.ai.get("shaken", 0) > game.turn else 0)
    disp += VD.gun_disp(v)                             # a damaged gun, cracked or smashed sights
    disp += 0.4 * max(0, 4 - v.crew)
    # weather, darkness, smoke, and target movement affect tank gunnery too
    from .weather import aim_penalty as _w_aim
    disp += _w_aim(game, v, dist) * 0.7
    from .senses import daylight as _daylight
    dl = _daylight(game)
    if dl < 0.5 and dist > 8:
        lit = game.__dict__.get("lit")
        if not (lit is not None and game.map.in_bounds(tx, ty) and lit[tx, ty]):
            disp += (0.5 - dl) * min(1.8, dist * 0.05)
    if game.map.smoke_box is not None and game.map.in_bounds(tx, ty):
        sm = max(float(game.map.smoke[tx, ty]), float(game.map.smoke[(v.x + tx) // 2, (v.y + ty) // 2]))
        if sm > 0.35:
            disp += min(2.0, sm * 0.7)
    if target is not None and getattr(target, "moved_turn", -99) >= game.turn - 1:
        disp += 0.5
    gl = v.ai.get("gunnery")
    if gl is None:
        gl = v.ai["gunnery"] = round(game.rng.gauss(5.5, 1.3), 1)      # the crew's skill at their gun
    p = game.player
    if p is not None and p.vehicle is v and v.player_station == "gunner":
        from .skills import now, use
        gl = now(p, "gunnery")
        use(game, p, "gunnery", 1.0)
    disp += max(0.0, 6 - gl) * 0.15
    disp *= max(0.6, 1.45 - gl * 0.085)            # a crew that knows its gun; one that is still reading the plate
    from .familiar import vehicle_learn, vehicle_level
    disp += (1 - vehicle_level(v)) * 0.8               # a captured gun's strange sight
    vehicle_learn(v, 0.03)
    ang = math.atan2(ty + 0.5 - (v.y + 0.5), tx + 0.5 - (v.x + 0.5)) + math.radians(rng.gauss(0, disp))
    game.emit_sound(v.x, v.y, 95, "cannon", f"the boom of a {mt.name}", v.side, v)
    game.effect_flash(v.x, v.y)
    m = game.map
    max_r = int(mt.rng * 1.5)
    path = tcod.los.bresenham((v.x, v.y), (int(v.x + math.cos(ang) * max_r), int(v.y + math.sin(ang) * max_r)))
    impact = None
    direct_veh = None
    iz = 0
    above = _men_above(game, target if hasattr(target, "body") else None)
    for i in range(1, len(path)):
        x, y = int(path[i][0]), int(path[i][1])
        if not m.in_bounds(x, y):
            break
        ov = game.vehicle_at.get((x, y))
        if ov and ov is not v and not ov.dead:
            if ammo == "ap":
                hit_d = math.hypot(x - v.x, y - v.y)
                pen = mt.ap_pen * max(0.6, 1 - hit_d / (mt.rng * 3))
                # where the gunner lays: yours to say (the vehicle menu); otherwise where the round will go in
                aim = v.ai.get("aim_point") if v.player_crewed else None
                aim = aim or VD.aim_point(ov, v.x, v.y, pen, hit_d)
                story = hit_vehicle(game, ov, pen * rng.uniform(0.9, 1.05), mt.ap_dmg, v.x, v.y, v, mt.name,
                                    kind="ap", aim=aim, cal=mt.cal_mm)
                if story and story.get("outcome") in ("pen", "boom") and p is not None and p.vehicle is v:
                    VD._learn(game, p, "gunnery", 2.0)
                impact = (x, y)
                game.effect_tracer(v.x, v.y, x, y, False, rocket=True)
                v.reload = int(mt.reload_cost * VD.reload_mult(v))
                v.fired_turn = game.turn
                VD.fire_strain(game, v)
                return True
            impact = (x, y)
            direct_veh = ov
            break
        a = _man_in_path(game, x, y, above)           # (the sniper in the church tower is what a tank gun is for)
        if a and a.alive and (a is target or rng.random() < 0.25):
            if ammo == "ap":
                hit_actor(game, a, 150, "gunshot", v, f"{mt.name} shell")
                continue
            impact, iz = (x, y), max(0, a.z)
            break
        tid = m.t[x, y]
        if (not T.WALK[tid] and T.COVER[tid] >= 40 and i > 1) or (T.COVER[tid] > 55 and rng.random() < 0.3 and i > 1):
            impact = (x, y)
            if target is not None and getattr(target, "z", 0) > 0:
                from .floors import inside
                ah = m.building_at(target.x, target.y)
                if ah is not None and inside(ah[0], x, y):
                    iz = target.z                     # aimed at an upstairs window: burst on that storey
            if ammo == "ap":
                damage_tile(game, x, y, mt.ap_pen * 4)
            break
        if (x, y) == (tx, ty) and ammo == "he":
            impact = (x, y)
            break
    if impact is None:
        impact = (int(path[-1][0]), int(path[-1][1]))
        impact = (max(0, min(m.w - 1, impact[0])), max(0, min(m.h - 1, impact[1])))
    game.effect_tracer(v.x, v.y, impact[0], impact[1], False, rocket=True)
    if ammo == "he":
        explode(game, impact[0], impact[1], mt.he_power, mt.he_radius, frags=mt.he_frags,
                frag_dmg=22, attacker=v, source=f"a {mt.name} HE shell", z=iz,
                direct_vehicle=direct_veh, ox=v.x, oy=v.y)
    else:
        game.effect_explosion(impact[0], impact[1], 0)
    v.reload = int(mt.reload_cost * VD.reload_mult(v))
    v.fired_turn = game.turn
    VD.fire_strain(game, v)
    return True


def vehicle_fire_mg(game, v, tx, ty, target=None, idxs=None, *, ordered=False) -> bool:
    from .conduct import attack
    with attack(game, v, (tx, ty), target, controlled=ordered):
        return _vehicle_fire_mg(game, v, tx, ty, target, idxs)


def _vehicle_fire_mg(game, v, tx, ty, target=None, idxs=None):
    """A burst from machine gun(s) idxs (default: the first).  Each gun has its own burst."""
    if v.dead or v.abandoned or not v.vt.mgs or v.mg_ammo <= 0 or v.crew <= 0:
        return False
    from . import vdamage as VD
    idxs = [i for i in (idxs if idxs is not None else [0]) if i < len(v.vt.mgs) and VD.mg_ok(v, i)]
    if not idxs:
        return False
    dist = math.hypot(tx - v.x, ty - v.y)
    env_disp = VD.gun_disp(v) * 0.6
    from .weather import aim_penalty as _w_aim
    env_disp += _w_aim(game, v, dist) * 0.6
    from .senses import daylight as _daylight
    dl = _daylight(game)
    if dl < 0.5 and dist > 8:
        lit = game.__dict__.get("lit")
        if not (lit is not None and game.map.in_bounds(tx, ty) and lit[tx, ty]):
            env_disp += (0.5 - dl) * min(1.8, dist * 0.05)
    if game.map.smoke_box is not None and game.map.in_bounds(tx, ty):
        sm = max(float(game.map.smoke[tx, ty]), float(game.map.smoke[(v.x + tx) // 2, (v.y + ty) // 2]))
        if sm > 0.35:
            env_disp += min(2.0, sm * 0.7)
    base = math.atan2(ty + 0.5 - (v.y + 0.5), tx + 0.5 - (v.x + 0.5))
    fired = 0
    for gi in idxs:
        if v.mg_ammo <= 0:
            break
        mid = v.vt.mgs[gi]
        mg = ITEMS[mid]
        rounds = min(v.mg_ammo, mg.burst + game.rng.randint(0, 3))
        v.mg_ammo -= rounds
        fired += rounds
        for i in range(rounds):
            disp = mg.disp + 0.6 + env_disp + (0.8 if v.moved_turn >= game.turn - 1 else 0) + i * 0.1 + \
                (1 - v.ai.get("fam", 1.0) if v.ai.get("captured") else 0) * 0.6
            ang = base + math.radians(game.rng.gauss(0, disp))
            trace_projectile(game, v.x, v.y, ang, mg.rng * 3, mg.dmg, mg.pen, "bullet", v, target, mg.name,
                             mg=True, eff_range=mg.rng)
    mid = v.vt.mgs[idxs[0]]
    mg = ITEMS[mid]
    game.emit_sound(v.x, v.y, mg.loud, "gunfire", mg.sound, v.side, v, weapon=mid, extra=fired)
    game.effect_flash(v.x, v.y)
    v.fired_turn = game.turn
    return True
