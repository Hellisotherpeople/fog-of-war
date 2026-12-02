"""Verbs shared by the player and the AI.  Each returns the moves it costs (or None if impossible)."""
from __future__ import annotations

from .constants import cap

import math
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .entities import Actor

import tcod

from . import floors as FLOORS
from . import tiles as T
from .combat import explode, fire_weapon, hit_actor, melee_attack
from .data.items import ITEMS, ammo_id
from .entities import Item
from .pace import COST as PACE_COST, DRAIN as PACE_DRAIN, FATIGUE as PACE_FATIGUE, LOUD as PACE_LOUD, pace_of
from .relief import climb as slope
from .skills import fitness_mult, level as skill_level, use as skill_use
from .stealth import fieldcraft

STANCE_MOVE = {0: 1.0, 1: 1.45, 2: 3.2}
STANCE_NAME = {0: "standing", 1: "crouching", 2: "prone"}


# ====================================================================== movement

FLOOR_WORD = {-1: "the cellar", 0: "the ground floor", 1: "the first floor", 2: "the second floor",
              3: "the top of the tower"}


def floor_word(game, a) -> str:
    z = a.z
    if z <= 0:
        return FLOOR_WORD.get(z, "the ground floor")
    b = game.map.building_at(a.x, a.y)
    if b is not None and z >= b[1] - 1:
        style = next((bb[4] for bb in game.map.buildings if tuple(bb[:4]) == b[0]), "")
        top = {"church": "the bell tower", "desert_house": "the flat roof", "barn": "the hayloft",
               "white_church": "the bell tower", "tower": "the top of the tower", "keep": "the battlements",
               "lighthouse": "the lantern gallery", "pagoda": "the top of the pagoda",
               "elevator": "the top of the elevator", "marabout": "the roof", "white_house": "the flat roof",
               "windmill": "the cap of the mill", "post_mill": "the cap of the mill"}.get(style)
        if top:
            return top
    return FLOOR_WORD.get(z, f"floor {z}")


def climb(game, a, dz: int) -> int | None:
    """Up the stairs (a floor at a time) or down them; down through the trapdoor into the cellar, and up
    again.  None if there's no way that way from here."""
    m = game.map
    t = m.tile(a.x, a.y).key
    z = a.z
    b = m.building_at(a.x, a.y, a.z)
    from . import floors as FLOORS
    if a.vehicle is not None:
        return None
    here = FLOORS.tile_at(m, a.x, a.y, z)
    at_stair = t == "stairs" or (here is not None and here.key == "stairwell")
    nz = None
    dug = False
    if dz > 0:
        if z < 0 and t == "trapdoor":
            nz = 0
        elif z < 0 and m.walk[a.x, a.y] and FLOORS.trapdoor_in(m, b[0] if b is not None else None) is None:
            nz, dug = 0, True                     # the trapdoor went with the house: out where the floor has fallen in
        elif z >= 0 and at_stair and b is not None and z < b[1] - 1:
            nz = z + 1
        elif z == 0 and a.carrying is None and t in ("window_broken", "window") and b is not None and b[1] > 1 and \
                FLOORS.walkable(m, a.x, a.y, 1):
            nz = 1
    else:
        if z > 0 and at_stair:
            nz = z - 1
        elif z > 0 and a.carrying is None and here is not None and here.key in ("upper_window_broken", "upper_window"):
            nz = 0
        elif z == 0 and t == "trapdoor" and FLOORS.tile_at(m, a.x, a.y, -1) is not None:
            nz = -1                               # (only where there is a cellar under it)
    if nz is None:
        return None
    dropped = z > 0 and nz == 0 and not at_stair
    o = game.actor_at(a.x, a.y, nz)
    if o is not None and o is not a and o is not a.carrying:
        if a.is_player:
            game.msg("Somebody is standing in the way.", "info")
        return None                               # (one man to a tile, on every storey)
    game.pop_actor_at(a, a.x, a.y, z)
    a.z = nz
    if a.carrying is not None and a.carrying.alive:
        c = a.carrying
        game.pop_actor_at(c, c.x, c.y, c.z)
        c.x, c.y, c.z = a.x, a.y, nz
        game.note_move(c)
    if dropped:
        a.stance = 2
        if a.is_player:
            game.msg("You get out over the sill and drop.", "info")
        if z >= 2:
            from .combat import hit_actor
            dmg = (z - 1) * game.rng.uniform(10, 20)
            hit_actor(game, a, dmg, "blunt", None, "the drop from an upper window",
                      part=game.rng.choice(("l_leg", "r_leg", "torso")), silent=not a.is_player)
    if dug and a.is_player:
        game.msg("The trapdoor is gone. You haul yourself out through the fallen floor.", "info")
    if a.alive:
        game.set_actor_at(a, a.x, a.y, a.z)
        if not dropped:
            a.stance = min(a.stance, 1)
        game.note_move(a)
        if a.is_player:
            game.msg(f"You {'climb' if a.z > z else 'go down'} to {floor_word(game, a)}.", "info")
            game.player_fov()
    return (900 if dug else 400) if abs(a.z - z) else 100


def move(game, a, dx: int, dy: int, allow_swap=True):
    m = game.map
    if a.peek:
        unpeek(game, a)
    nx, ny = a.x + dx, a.y + dy
    if not m.in_bounds(nx, ny):
        return None
    z = a.z
    if z != 0:
        b0 = m.building_at(a.x, a.y, a.z)
        b1 = m.building_at(nx, ny, z)
        # (the same house - or the next one where the two share the tile: a party wall belongs to both)
        if b0 is None or b1 is None or (b1[0] != b0[0] and FLOORS.plan(m, b0[0], z) is not None and not (
                b0[0][0] <= nx < b0[0][0] + b0[0][2] and b0[0][1] <= ny < b0[0][1] + b0[0][3]
                and FLOORS.plan(m, b0[0], z)[nx - b0[0][0], ny - b0[0][1]])):
            if a.is_player:
                game.msg("You're upstairs: the stairwell or the stairs are the way back down (>).", "info")
            return None
        fd = FLOORS.tile_at(m, nx, ny, z)
        if fd is None:
            return None
        tid = fd.id
    else:
        tid = int(m.t[nx, ny])
    # doors open when walked into
    if T.DOOR[tid] == 1:
        if z != 0:
            FLOORS.set_at(m, nx, ny, z, "door_open")
        else:
            m.set(nx, ny, "door_open")
            m.refresh_at(nx, ny)
        game.emit_sound(nx, ny, 20, "door", "a door creaking open", a.side, a)
        return 100
    if not (FLOORS.walkable(m, nx, ny, z) if z != 0 else T.WALK[tid]):
        return None                               # (upstairs the sill and the parapet are places to stand)
    if z == 0 and game.vehicle_at.get((nx, ny)) is not None:
        return None
    other = game.actor_at(nx, ny, z)
    if other is not None and other is not a:
        # (a prisoner on his feet makes way: for you if he is yours, and for any armed man of the side that
        # holds him - an escort boxed in by its own column of prisoners stood there till the war ended)
        own_pw = other.state == "surrendered" and not other.downed and \
            (other.ai.get("captor") == a.id if a.is_player else other.side != a.side and a.state == "ok")
        if not own_pw and (not allow_swap or (other.side != a.side and not other.ai.get("civilian")) or other.is_player or (
                not other.active and not other.downed)):
            return None
        # swap places with a friendly (but not back and forth)
        if other.downed and not a.is_player:
            return None
        lead = a.squad is not None and a.squad.leader is a and other.squad is a.squad
        if not a.is_player and not lead and (other.ai.get("swapped", -9) >= game.turn - 2 or
                                             a.ai.get("swapped", -9) >= game.turn - 2):
            return None                           # (his own men make way for a section leader, every time)
        a.ai["swapped"] = game.turn
        other.ai["swapped"] = game.turn
        game.set_actor_at(other, a.x, a.y, z)
        game.set_actor_at(a, nx, ny, z)
        other.x, other.y = a.x, a.y
        a.x, a.y = nx, ny
        a.moved_turn = game.turn
        for o in (a, other):                      # (neither of them is still laid on anything, or on his bipod)
            o.deployed = False
            o.aim_turns = 0
        game.note_move(a)
        game.note_move(other)
        return int(150 * STANCE_MOVE[a.stance])
    # entanglement
    if a.entangled > 0:
        a.entangled -= 1
        game.emit_sound(a.x, a.y, 25, "wire", "the clink of someone caught on wire", a.side, a)
        if a.is_player:
            game.msg("You struggle against the barbed wire.", "warn")
        return 100
    cost = T.COST[tid]
    water = T.WATER[tid]
    if water >= 1 and a.stance == 2:
        a.stance = 1
    mult = STANCE_MOVE[a.stance]
    if a.body.downed() and a.body.conscious:
        mult = max(mult, 3.5)
        a.stance = 2
    pace = pace_of(game, a) if water < 2 else "walk"
    a.ai["pace_now"] = pace
    mult *= PACE_COST[pace]
    cost = int(cost * mult * slope(game.map, a.x, a.y, a.x + dx, a.y + dy))     # the slope: up is slow
    if dx != 0 and dy != 0:
        cost = int(cost * 1.1)
    # carrying a wounded comrade (slower for a slight bearer under a heavy man: physique.haul)
    haul = 1.0
    if a.carrying is not None:
        from .physique import haul as _haul
        haul = _haul(a, a.carrying)
        cost = int(cost * 1.8 * haul)
    old = (a.x, a.y)
    game.pop_actor_at(a, old[0], old[1], z)
    a.x, a.y = nx, ny
    if dx:
        a.face = 1 if dx > 0 else -1
    game.set_actor_at(a, nx, ny, z)
    game.note_move(a)
    a.moved_turn = game.turn
    a.deployed = False
    a.aim_turns = 0
    a.ai.pop("stuck_in", None)
    if z != 0 and T.DEFS[tid].key == "floor_hole":
        FLOORS.fall(game, a)
        if not a.alive:
            return max(40, cost)
        z = a.z
        tid = int(m.t[a.x, a.y]) if z == 0 else tid
    # (a man who steps up to a smashed window stays in the room: going out over the sill is `climb`, and his choice)
    a.stats["distance"] += 1
    if a.carrying is not None:
        c = a.carrying
        if c.alive and max(abs(c.x - old[0]), abs(c.y - old[1])) > 2:
            put_down(game, a)                     # he isn't with you any more
        elif c.alive and (game.actor_at(c.x, c.y, c.z) is c or (c.x, c.y) == old) and game.actor_at(*old, z) is None:
            game.pop_actor_at(c, c.x, c.y, c.z)
            c.x, c.y = old
            c.z = z
            game.set_actor_at(c, old[0], old[1], z)
            game.note_move(c)
        elif not c.alive:
            put_down(game, a)
    # wire
    if tid == T.ID["wire"]:
        if game.rng.random() < 0.6:
            a.entangled = game.rng.randint(1, 4)
            if a.is_player:
                game.msg("Barbs snag your uniform and flesh!", "hurt")
            if game.rng.random() < 0.4:
                hit_actor(game, a, game.rng.uniform(2, 6), "cut", None, "barbed wire", silent=True)
    # footsteps (check RNG before fieldcraft() so skipped footsteps don't compute stealth skills)
    ploud = PACE_LOUD[pace]
    if ploud > 0 and game.rng.random() < 0.35 * ploud:
        loud = ((30, 24, 16)[a.stance] + T.SOUND[tid] * 2) * ploud * \
            (fieldcraft(a) if pace in ("sneak", "walk") else 1.0)
        if loud > 0:
            game.emit_sound(nx, ny, int(loud), "footsteps", "running feet" if pace != "walk" else "movement", a.side, a)
    # mines (ground level only: upper floors and cellars do not trigger surface mines)
    mn = m.mines.get((nx, ny)) if z == 0 else None
    if mn is not None:
        trigger_mine(game, a, nx, ny, mn)
    # breath: crawling and heavy loads wear you out
    load = 1.0 + max(0.0, a.weight_now(game.turn) - 18.0) / 22.0
    drain = (0.22, 0.45, 0.9)[a.stance] * (T.COST[tid] / 100.0) * load * PACE_DRAIN[pace]
    if a.carrying is not None:
        drain *= 2.0 * haul
    if water >= 2:
        drain += 1.5
    if getattr(a.body, "temp", 37.0) > 38.5:
        drain *= 1.4                           # labouring in the heat
    drain *= fitness_mult(a)                   # the fit keep their wind
    if drain > 0.6 and game.rng.random() < 0.05:
        skill_use(game, a, "fitness", 1.0)
    if pace == "sneak" and game.rng.random() < 0.08 and a.ai.get("near_enemy_turn", -99) > game.turn - 30:
        skill_use(game, a, "stealth", 1.0)           # creeping with the enemy close: it teaches you
    a.stamina = max(0.0, a.stamina - drain)
    a.fatigue = min(100.0, a.fatigue + PACE_FATIGUE[pace] * load * (T.COST[tid] / 100.0)
                    * (2.0 if a.carrying is not None else 1.0))
    # deep water
    if water >= 2:
        game.swimming(a)
    else:
        a.body.drown = 0
    return max(40, cost)


def trigger_mine(game, a, x, y, mn):
    m = game.map
    known = a.side in mn.known
    if mn.kind == "at" and game.rng.random() > 0.05:
        return
    if known and game.rng.random() > 0.08:
        return
    del m.mines[(x, y)]
    if mn.kind == "smine":
        if a.is_player:
            game.msg("*click* ... Something under your boot. S-mine!", "death")
        else:
            game.msg("A metallic click...", "sound", (x, y), heard=True)
        game.pending_explosions.append([x, y, 60, 3, 0, 1, "smine"])
        return
    game.msg("A mine goes off!" if not a.is_player else "The ground erupts beneath you - a mine!",
             "death", (x, y))
    leg = game.rng.choice(("l_leg", "r_leg"))
    hit_actor(game, a, game.rng.uniform(55, 95), "blast", None, "an anti-personnel mine", part=leg)
    explode(game, x, y, 30, 1, frags=0, source="an anti-personnel mine", crater=False)


def set_stance(game, a, s: int) -> int:
    if s == a.stance:
        return 0
    if s < 2 and a.body.downed():
        if a.is_player:
            game.msg("You can't get up. Your legs won't hold you.", "hurt")
        return 0
    if game.map.water[a.x, a.y] >= 1 and s == 2:
        return 0
    cost = {(0, 1): 40, (1, 0): 40, (0, 2): 70, (1, 2): 50, (2, 1): 70, (2, 0): 110}[(a.stance, s)]
    a.stance = s
    a.aim_turns = 0
    if s < 2:
        a.deployed = False
    return cost


# ====================================================================== weapons

def reload(game, a, weapon=None, speed=False) -> int | None:
    from .ammo import reload as ammo_reload
    w = weapon or a.weapon
    if w is None or w.t.kind != "gun":
        return None
    if w.jammed:
        return unjam(game, a)
    cost = ammo_reload(game, a, w, speed=speed)
    if cost:
        if a.is_player and game.__dict__.get("drill"):
            game.stats["drill_reloads"] += 1
        from .familiar import learn, level, slow
        f = level(a, w.t)
        if f < 1.0:
            if a.is_player and f < 0.35 and a.ai.get("fumble_msg") != w.t.id:
                a.ai["fumble_msg"] = w.t.id
                game.msg(f"You fumble with the {w.t.name}'s unfamiliar catch before it gives.", "info")
            cost = int(cost * slow(a, w.t))
            learn(game, a, w.t, 0.025)
        from .skills import handling_mult
        cost = int(cost * handling_mult(a))        # drilled hands, or cold and clumsy ones
    return cost


def unjam(game, a) -> int:
    w = a.weapon
    if w is None or not w.functional or not w.jammed:
        return 0
    if w.mag_item is not None and not w.mag_item.functional:
        from .ammo import reload
        cost = reload(game, a, w)
        if cost is not None:
            w.jammed = False
            if a.is_player:
                game.msg("You replace the broken magazine.", "info")
            return cost
        if a.is_player:
            game.msg("The magazine is broken. Unload it and find a serviceable replacement.", "warn")
        return 100
    from .familiar import learn, level, slow
    f = level(a, w.t)
    learn(game, a, w.t, 0.03)
    from .skills import handling_mult
    hm = handling_mult(a)                          # (immediate action is a drill: the trained clear it first time)
    if game.rng.random() < min(0.95, 0.7 * (0.5 + 0.5 * f) / hm):
        w.jammed = False
        if a.is_player:
            game.msg(f"You clear the jam in your {w.t.name}.", "info")
        if w.loaded > 0:
            w.loaded -= 1
    elif a.is_player:
        game.msg("You work the action. Still stuck." if f > 0.5 else
                 "You work the action - or what you think is the action. Still stuck.", "warn")
    return int(game.rng.randint(120, 260) * slow(a, w.t) * hm)


def cycle_mode(a) -> str:
    w = a.weapon
    if w is None or w.t.kind != "gun":
        return ""
    w.mode = (w.mode + 1) % len(w.t.modes)
    return w.mode_name


def launching(a, item) -> bool:
    """A rifle grenade wants a rifle in the hands and its cup on the muzzle; a bottle is a bottle."""
    return bool(item.t.get("launch")) and a.weapon is not None and a.weapon.t.kind == "gun" \
        and a.weapon.t.cat in ("rifle", "carbine", "smg", "sniper", "assault")


def throw_range(a, item) -> int:
    t = item.t
    if t.get("launch"):
        # fired, not thrown: a rifle grenade carries about fifty yards, and no further from the shoulder
        base = 24 if launching(a, item) else 7
        if a.stance == 2:
            base -= 6
        elif a.stance == 1:
            base -= 2
    else:
        base = 13 + t.throw
    if t.weight > 1.0:
        base -= int((t.weight - 1.0) * 5)
    if not t.get("launch"):
        if a.stance == 2:
            base -= 4
        elif a.stance == 1:
            base -= 1
    if a.body.hp["r_arm"] <= 0 and a.body.hp["l_arm"] <= 0:
        base = 2
    elif a.body.hp["r_arm"] <= 0 or a.body.hp["l_arm"] <= 0:
        base -= 4
    return max(2, base)


def throw(game, a, item, tx, ty, cook: int = 0) -> int | None:
    from .conduct import attack
    with attack(game, a, (tx, ty)):
        return _throw(game, a, item, tx, ty, cook)


def _throw(game, a, item, tx, ty, cook=0):
    face(a, tx)
    t = item.t
    if t.kind not in ("grenade", "explosive"):
        return None
    rng = game.rng
    launch = launching(a, item)
    if t.get("launch") and not launch:
        if a.is_player:
            game.msg("No rifle in your hands: you can only lob the grenade a few yards.", "warn")
    elif launch:
        from .familiar import learn
        learn(game, a, a.weapon.t, 0.02)
    maxr = throw_range(a, item)
    dx, dy = tx - a.x, ty - a.y
    dist = math.hypot(dx, dy)
    if dist > maxr:
        s = maxr / dist
        tx, ty = a.x + int(round(dx * s)), a.y + int(round(dy * s))
        dist = maxr
    # scatter
    sig = 0.35 + dist * 0.06 + (8 - a.skill) * 0.09 + a.suppression / 45 if launch else \
        0.5 + dist * 0.09 + (8 - a.skill) * 0.12 + a.suppression / 35
    from .skills import throw_mult
    sig *= throw_mult(a)                           # a practised arm; a shaking one
    if a.stance == 2:
        sig += 0.6
    lx = int(round(tx + rng.gauss(0, sig)))
    ly = int(round(ty + rng.gauss(0, sig)))
    # trace flight: stops at walls, bounces off trees/windows
    m = game.map
    pk = a.peek
    ox, oy = (a.x + pk[0], a.y + pk[1]) if pk else (a.x, a.y)     # thrown from round the corner
    path = tcod.los.bresenham((ox, oy), (lx, ly))
    land = (ox, oy)
    broke = False
    from . import floors as _FL
    for i in range(1, len(path)):
        x, y = int(path[i][0]), int(path[i][1])
        if not m.in_bounds(x, y):
            break
        if a.z < 0:
            d = _FL.tile_at(m, x, y, a.z)
            if d is None or (not d.walk and not d.window):
                break
            land = (x, y)
            continue
        if a.z > 0:
            fd = _FL.tile_at(m, x, y, a.z)
            if fd is not None:
                if fd.window and fd.key == "upper_window":
                    _FL.set_at(m, x, y, a.z, "upper_window_broken")
                    if not broke:
                        game.emit_sound(x, y, 35, "glass", "breaking glass", a.side, a)
                        broke = True
                    land = (x, y)
                    continue
                if not fd.walk and not fd.window and fd.key != "parapet":
                    if not fd.see and fd.cover >= 90:
                        break
                land = (x, y)
                continue
        tid = m.t[x, y]
        d = T.DEFS[int(tid)]
        if d.window and d.key == "window":
            m.set(x, y, "window_broken")
            m.refresh_at(x, y)
            if not broke:                 # one smash to hear, however many panes it goes through
                game.emit_sound(x, y, 35, "glass", "breaking glass", a.side, a)
                broke = True
        if not d.walk and not d.window:
            # a solid wall stops it dead (it drops back where it last was); a hedge or a tree mostly does;
            # a low wall or a sandbag parapet it sails over - but it never comes to rest on top of one
            if (not d.see and d.cover >= 90) or (d.tall and rng.random() < 0.4):
                break
            continue
        land = (x, y)
    armed = True
    if launch:
        # a rifle grenade arms a few yards out: fire one into the next room and it's a dud on the floor
        game.emit_sound(a.x, a.y, 55, "rifle", "the crack of a rifle grenade", a.side, a)
        game.effect_flash(a.x, a.y)
        game.effect_tracer(ox, oy, land[0], land[1], rocket=True)
        if max(abs(land[0] - ox), abs(land[1] - oy)) < 4:
            armed = False
    # take it out of inventory
    access = a.access_cost(item)
    thrown = a.remove_item(item, 1) if item.count > 1 else a.remove_item(item)
    thrown.count = 1
    lz = 0
    if a.z and m.building_at(a.x, a.y, a.z) is not None and m.building_at(*land) is not None and \
            m.building_at(*land)[0] == m.building_at(a.x, a.y, a.z)[0]:
        if _FL.tile_at(m, land[0], land[1], a.z) is not None:
            lz = a.z
    elif a.z == 0 and m.building_at(a.x, a.y) is None and m.building_at(*land) is not None:
        # Thrown from outside into a first-floor upper window where an enemy is spotted
        up_tgt = next((o for (ux, uy, uz), o in (getattr(game, "soldier_at_z", None) or {}).items()
                       if uz == 1 and max(abs(ux - land[0]), abs(uy - land[1])) <= 1 and o.alive and o.side != a.side),
                      None)
        if up_tgt is not None and game.actor_at(land[0], land[1], 0) is None:
            lz = up_tgt.z
    thrown.data = dict(thrown.data or {}, z=lz)
    v = game.vehicle_at.get(land) if lz == 0 else None
    if v is not None and not v.dead and t.charge in ("magnetic", "bundle"):
        thrown.data["on_vehicle"] = v.id          # a magnetic charge thrown onto a hull goes off on it
        if a.is_player:
            game.msg(f"The {t.name} claps onto the {v.vt.name}, fuse burning!", "warn")
    a.stats["grenades"] += 1
    if a.is_player:
        if launch:
            game.msg(f"You slip the {t.name} over the muzzle and fire.", "combat")
            if not armed:
                game.msg("Too close - it won't have armed.", "warn")
        else:
            game.msg(f"You throw the {t.name}.", "combat")
    elif game.can_see(a.x, a.y):
        game.msg(f"{cap(game.name_of(a))} fires a rifle grenade!" if launch else
                 f"{cap(game.name_of(a))} throws a grenade!", "warn", a.pos)
    if not launch:
        a.say(game.shout(a, "grenade"), game.turn)
        game.effect_throw(a.x, a.y, land[0], land[1])
    if thrown.data and thrown.data.get("live") is not None:
        # throwing back a live grenade: the same fuse keeps burning
        game.drop_live(thrown, land[0], land[1])
        game.map.add_item(land[0], land[1], thrown)
    else:
        if not armed:
            thrown.data = dict(thrown.data or {}, dud=True)
        game.land_explosive(thrown, land[0], land[1], a, cook)
    if a.is_player and t.gtype == "smoke" and game.__dict__.get("drill"):
        game.stats["drill_smokes"] = game.stats.get("drill_smokes", 0) + 1
    a.fired_turn = game.turn
    return (220 if launch else 140) + access // 2


def place_charge(game, a, item, x, y) -> int | None:
    t = item.t
    if t.kind != "explosive":
        return None
    placed = a.remove_item(item, 1) if item.count > 1 else a.remove_item(item)
    placed.count = 1
    from .anim import note
    note(game, "charge", x, y, a.id)              # (for the screen only: anim.py)
    if a.is_player:
        a.ai["last_charge"] = game.turn
    if a.z and game.map.building_at(a.x, a.y, a.z) is not None:
        placed.data = dict(placed.data or {}, z=a.z)
    v = game.vehicle_at.get((x, y)) if a.z == 0 else None
    if v is not None:
        placed.data = dict(placed.data or {}, on_vehicle=v.id)
    pencil = next((i for i in a.inv if i.t.tool == "time_pencil"), None) if t.charge in (
        "plastic", "block", "magnetic", "satchel") else None
    if pencil is not None:
        # a time pencil: ten minutes on the band - and they ran fast in the heat and slow in the cold
        a.remove_item(pencil, 1) if pencil.count > 1 else a.remove_item(pencil)
        from .thermal import ambient
        temp = ambient(game)
        delay = int(600 * game.rng.uniform(0.75, 1.3) * (1.0 - (temp - 12) * 0.01))
        game.land_explosive(placed, x, y, a, t.fuse - delay, placed_charge=True, hidden=True)
        if a.is_player:
            game.msg(f"You press the {t.name} home, squeeze the time pencil to break the ampoule and pull the "
                     f"safety strip. Ten minutes on the band - give or take. Walk away.", "warn")
        from .skills import level, use
        use(game, a, "demolitions", 3.0)
        return int(400 * max(0.55, 1.35 - level(a, "demolitions") * 0.09))
    game.land_explosive(placed, x, y, a, 0, placed_charge=True)
    if a.is_player:
        game.msg(f"You set the {t.name}. {t.fuse} seconds. MOVE!", "warn")
    a.say(game.shout(a, "grenade"), game.turn)
    from .skills import level, use
    use(game, a, "demolitions", 3.0)
    return int(250 * max(0.55, 1.35 - level(a, "demolitions") * 0.09))   # the trained set it fast


def peek(game, a, dx, dy) -> int | None:
    """Lean out of cover (round a corner, over a wall, out of a window) without leaving it."""
    m = game.map
    x, y = a.x + dx, a.y + dy
    if (dx, dy) == (0, 0) or not m.in_bounds(x, y) or a.vehicle is not None:
        return None
    if a.z != 0:
        if not FLOORS.see_through(m, x, y, a.z):
            return None
    else:
        if not m.see[x, y]:
            return None                      # solid wall: nothing to lean into
        if (x, y) in game.vehicle_at:
            return None
    unpeek(game, a)
    a.peek = (dx, dy)
    game.peek_at = getattr(game, "peek_at", {})
    game.peek_at[(x, y)] = a
    if dx:
        a.face = 1 if dx > 0 else -1
    return 40


def unpeek(game, a):
    pk = a.peek
    if pk:
        pa = getattr(game, "peek_at", {})
        if pa.get((a.x + pk[0], a.y + pk[1])) is a:
            del pa[(a.x + pk[0], a.y + pk[1])]
    a.peek = None


class _Leaning:
    """Shoot or throw from where your head is, not from behind the wall."""

    def __init__(self, a, game=None):
        self.a = a
        self.game = game
        self.pk = a.peek
        self.orig = (a.x, a.y)

    def __enter__(self):
        if self.pk:
            self.a.x += self.pk[0]
            self.a.y += self.pk[1]

    def __exit__(self, *exc):
        if self.pk:
            self.a.x -= self.pk[0]
            self.a.y -= self.pk[1]
            if not self.a.alive and self.game is not None:
                self.game.pop_actor_at(self.a, self.orig[0], self.orig[1], self.a.z)


def pick_up(game, a, patient) -> int | None:
    """Take a casualty over your shoulder (or by the webbing) to drag him out."""
    if a.carrying is not None or patient is a or patient.vehicle is not None or a.vehicle is not None:
        return None
    if max(abs(a.x - patient.x), abs(a.y - patient.y)) > 1 or not patient.alive or patient.z != a.z:
        return None
    if patient.ai.get("carried_by") is not None or patient.ai.get("surgery") is not None:
        return None
    a.carrying = patient
    patient.ai["carried_by"] = a.id
    patient.stance = 2
    game.msg_for(a, patient, f"grab{'s' if not a.is_player else ''} "
                             f"{'you' if patient.is_player else game.name_of(patient)} by the webbing", "info")
    return 150


def put_down(game, a, spot=None):
    """Let go of whoever you're carrying (onto a cot, if you name one)."""
    c = a.carrying
    a.carrying = None
    if c is None:
        return
    c.ai.pop("carried_by", None)
    if spot is not None and c.alive and game.actor_at(spot[0], spot[1], c.z) is None:
        game.pop_actor_at(c, c.x, c.y, c.z)
        c.x, c.y = spot
    if c.alive and c.vehicle is None:
        game.set_actor_at(c)             # (a carried man keeps no tile of his own until he's put down)
    if spot is not None and c.alive:
        game.note_move(c)


def face(a, tx):
    """Turn to face a point (left or right: that's all a figure on the map can show)."""
    if tx != a.x:
        a.face = 1 if tx > a.x else -1


def melee(game, a, target, move=None) -> int:
    face(a, target.x)
    return melee_attack(game, a, target, move)


def fire(game, a, tx, ty, target=None, area=False) -> int | None:
    w = a.weapon
    if w is None or w.t.kind != "gun":
        return None
    if a.ai.get("grapple") is not None and w.t.cat != "pistol":
        from .melee import grappling
        if grappling(game, a) is not None:
            if a.is_player:
                game.msg("You can't bring a long gun round with a man locked onto you. Fight - or tear free.", "warn")
            return None
    a.ai.pop("stuck_in", None)                   # (a round fired frees a stuck bayonet - they were taught that)
    face(a, tx)
    if w.jammed:
        return unjam(game, a)
    t = w.t
    if t.cat == "mortar":
        if a.stance != 2:
            set_stance(game, a, 2)
        ammo = a.ammo_for(w)
        if ammo is None:
            return None
        return fire_weapon(game, a, w, tx, ty, target)
    if w.loaded <= 0:
        return reload(game, a)
    if a.is_player:
        a.ai["last_shot"] = (tx, ty, game.turn)
    with _Leaning(a, game):
        return fire_weapon(game, a, w, tx, ty, target, area=area)


def suppress_fire(game, a, tx, ty) -> int | None:
    """Deliberate suppressing fire onto a tile (window, hedge, smoke, last-seen spot)."""
    w = a.weapon
    if w is None or w.t.kind != "gun":
        return None
    if w.t.cat in ("mortar", "flamer", "at_launcher", "at_disposable"):
        if a.is_player:
            game.msg(f"You can't lay suppressing fire with a {w.t.name}.", "info")
        return None
    if a.ai.get("grapple") is not None and w.t.cat != "pistol":
        from .melee import grappling
        if grappling(game, a) is not None:
            if a.is_player:
                game.msg("You can't bring a long gun round with a man locked onto you. Fight - or tear free.", "warn")
            return None
    a.ai.pop("stuck_in", None)
    face(a, tx)
    if w.jammed:
        return unjam(game, a)
    if w.loaded <= 0:
        return reload(game, a)
    if a.is_player:
        a.ai["last_shot"] = (tx, ty, game.turn)
    auto = "auto" in (w.t.modes or ())
    min_r = 0 if auto else (3 if w.t.shot_cost < 90 else 2)
    smul = 1.65 if auto else 1.55
    with _Leaning(a, game):
        cost = fire_weapon(game, a, w, tx, ty, None, mode=("auto" if auto else None),
                           area=True, suppress_mult=smul, min_rounds=min_r)
    if cost:
        from .combat import suppress_zone
        amt = 22.0 if w.t.cat in ("lmg", "hmg") else (18.0 if auto else 14.0)
        suppress_zone(game, a.x, a.y, tx, ty, amt, a.side, exclude=a, radius=2, z=getattr(a, "z", 0))
    return cost


# ====================================================================== items

def pickup(game, a, item, x=None, y=None) -> int | None:
    """Pick an item up off the ground.  None if there's no room for it."""
    m = game.map
    x = a.x if x is None else x
    y = a.y if y is None else y
    if item.t.kind == "corpse":
        return None
    live = item.data and item.data.get("live") is not None
    if live:
        if a.invent.hands is not None and not a.invent.can_add(item):
            if a.is_player:
                game.msg("Your hands and kit are full — you can't grab it!", "warn")
            return None
        m.remove_item(x, y, item)
        game.pick_live(item, a)
        if a.invent.hands is None:
            a.invent.hands = item
            item.where = "carried"
        else:
            a.add_item(item)
        return 60
    if item.t.kind == "armor" and item.t.slot == "head" and a.helmet is None:
        m.remove_item(x, y, item)
        a.helmet = item
        _enemy_helmet_warning(game, a, item)
        return 150
    before = item.count
    if a.add_item(item) is None:
        if item.count == before:
            return None
        # Some of a stack fitted. Its remainder stays at the original location,
        # but actually picking up those supplies still takes an action.
    else:
        m.remove_item(x, y, item)
    if a.is_player:
        from .entities import lose_count
        lose_count(item)
    return 80 + a.access_cost(item) // 3


def _enemy_helmet_warning(game, a, item):
    if not a.is_player:
        return
    from .data.items import HELMETS
    from .data.nations import NATIONS
    owners = [n for n, hid in HELMETS.items() if hid == item.tid]
    if owners and all(NATIONS.get(n, {}).get("side") != a.side for n in owners):
        game.msg(f"You put on the {item.t.name}. At a distance, your own side will see an enemy helmet.", "warn")


def drop(game, a, item, count=None) -> int:
    if item is a.helmet:
        a.helmet = None
        game.map.add_item(a.x, a.y, item)
        return 60
    it = a.remove_item(item, count)
    game.map.add_item(a.x, a.y, it)
    if item.data and item.data.get("live") is not None:
        game.drop_live(item, a.x, a.y)
    return 50


def wield(game, a, item) -> int | None:
    if item is a.weapon:
        return 0
    cost = a.access_cost(item) + 50
    if not a.wield(item):
        return None
    a.ai.pop("stuck_in", None)
    if item.t.kind == "gun":
        from .familiar import first_look, level
        first_look(game, a, item.t)
        cost = int(cost * (1 + (1 - level(a, item.t)) * 0.3))
    return cost


def drink(game, a, item) -> int:
    t = item.t
    if not item.functional or item.uses <= 0 or not a.invent.contains(item):
        return 0
    if t.tool == "canteen":
        needs = a.ai.setdefault("needs", dict(hunger=0., thirst=0., infection=0.))
        needs["thirst"] *= 1 - item.condition
        a.morale = min(100, a.morale + 4)
        a.suppression = max(0, a.suppression - 10)
        if getattr(a.body, "temp", 37.0) > 37.4:
            a.body.temp -= 0.5                 # water, in the heat, is life
        a.stamina = min(100.0, a.stamina + 8)
    elif t.tool == "flask":
        a.body.alcohol += 1.0
        a.body.pain = max(0, a.body.pain - 10)
        a.morale = min(100, a.morale + 8)
    a.consume_use(item)
    return 150


def treat(game, medic, patient, item=None, part=None) -> int | None:
    """Apply first aid.  medic may be the patient."""
    b = patient.body
    self_aid = medic is patient
    rng = game.rng
    quality = 1.0 if medic.role == "medic" else 0.8
    if self_aid:
        quality -= 0.15
        if b.arms_ok() == 0:
            return None
    if item is None:
        # pick the right treatment automatically - and if there's nothing for the wound, the pain or the blood
        wound = b.worst_wound()
        if part is not None:
            wound = b.bleeding_wound(part) or next((w for w in b.wounds if w.part == part), None)
        if wound is not None:
            burns = [w for w in b.wounds if w.burn and not w.bandaged]
            broken = [w for w in b.wounds if w.fracture and not b.splinted_at(w.part)]
            limbs = [w for w in b.wounds if w.part not in ("head", "torso") and not w.bandaged
                     and (w.arterial or w.bleed > 6)]
            if limbs and medic.medical("tourniquet"):
                item = medic.medical("tourniquet")
            elif burns and medic.medical("burn"):
                item = medic.medical("burn")
            elif limbs and medic.medical("pressure"):
                item = medic.medical("pressure")
            elif broken and medic.find(lambda i: i.t.tool == "splint"):
                item = medic.find(lambda i: i.t.tool == "splint")
            else:
                item = medic.medical("pressure") or medic.medical("burn") or medic.medical("bandage") \
                    or medic.medical("sulfa")
        if item is None and b.infection() > 35 and medic.medical("penicillin"):
            item = medic.medical("penicillin")
        if item is None and b.effective_pain() > 70 and medic.medical("morphine"):
            item = medic.medical("morphine")
        if item is None and b.blood < 3800 and medic.medical("plasma"):
            item = medic.medical("plasma")
    if item is None:
        return None
    if not item.functional:
        return None
    quality *= item.condition
    med = item.t.med or ("splint" if item.t.tool == "splint" else None)
    cost = 300
    if self_aid:
        who = "yourself" if medic.is_player else medic.himself
    else:
        who = "you" if patient.is_player else game.name_of(patient)
    if med in ("bandage", "kit", "pressure", "burn"):
        w = b.bandage(quality, part=part, turn=game.turn, pressure=(med == "pressure"), burn=(med == "burn"))
        if w is None:
            return None
        cost = 280 if not self_aid else 380
        if med == "kit":
            item.uses -= 1
            # a medic's bag treats everything at once over time
            while b.worst_wound() is not None and item.uses > 0 and rng.random() < 0.7:
                b.bandage(quality, turn=game.turn)
                item.uses -= 1
                cost += 150
            if b.effective_pain() > 60:
                b.morphine += 50
            if item.uses <= 0:
                medic.remove_item(item)
        else:
            _consume(medic, item)
        medic.stats["bandaged"] += 1
        verb = {"pressure": "presses a pad hard onto the bleeding point",
                "burn": "lays a clean, greased dressing over the burns"}.get(
                    med, f"bandage{'s' if not medic.is_player else ''} {who}")
        game.msg_for(medic, patient, verb, "good")
    elif med == "sulfa":
        if b.antisepsis(0.8, game.turn) == 0:
            return None
        patient.ai["antiseptic_until"] = max(patient.ai.get("antiseptic_until", 0), game.turn + int(14400 * item.condition))
        need = patient.ai.get("needs")
        if isinstance(need, dict):
            need["infection"] = max(0.0, need.get("infection", 0.0) * (1 - 0.55 * item.condition))
        _consume(medic, item)
        cost = 120
        game.msg_for(medic, patient, f"sprinkle{'s' if not medic.is_player else ''} sulfa powder on the wound", "good")
    elif med == "penicillin":
        if b.antisepsis(1.6, game.turn) == 0 and b.infection() < 20:
            return None
        b.pain = max(0.0, b.pain - 4)
        patient.ai["antiseptic_until"] = max(patient.ai.get("antiseptic_until", 0), game.turn + int(28800 * item.condition))
        need = patient.ai.get("needs")
        if isinstance(need, dict):
            need["infection"] = max(0.0, need.get("infection", 0.0) * (1 - 0.8 * item.condition))
        _consume(medic, item)
        cost = 240
        game.msg_for(medic, patient, f"give{'s' if not medic.is_player else ''} {who} a shot of penicillin", "good")
    elif med == "splint":
        broken = [w for w in b.wounds if w.fracture and not b.splinted_at(w.part)]
        if not broken:
            return None
        part = max(broken, key=lambda w: w.bleed).part
        b.splint(part, game.turn, item.condition)
        if item.t.uses:
            _consume(medic, item)
        cost = 420
        game.msg_for(medic, patient, f"splint{'s' if not medic.is_player else ''} the broken "
                                     f"{'leg' if 'leg' in part else 'arm'}", "good")
    elif med == "tourniquet":
        if b.tourniquet(game.turn) is None:
            return None
        _consume(medic, item)
        cost = int(200 / max(.15, item.condition))
        game.msg_for(medic, patient, f"cinch{'es' if not medic.is_player else ''} a tourniquet on {who}", "good")
    elif med == "morphine":
        b.morphine += item.t.power * item.condition
        _consume(medic, item)
        cost = 100
        game.msg_for(medic, patient, f"jab{'s' if not medic.is_player else ''} a morphine syrette into {who}", "good")
    elif med == "plasma":
        b.heal_blood(item.t.power * item.condition)
        _consume(medic, item)
        cost = 600
        game.msg_for(medic, patient, f"rig{'s' if not medic.is_player else ''} a bottle of plasma for {who}", "good")
    if cost and med in ("bandage", "kit") and medic.is_player and game.__dict__.get("drill"):
        game.stats["drill_bandages"] = game.stats.get("drill_bandages", 0) + 1
        if patient is not medic:
            game.stats["drill_buddy"] = game.stats.get("drill_buddy", 0) + 1
    return cost


def _consume(owner, item):
    if item.count > 1:
        item.count -= 1
    else:
        owner.remove_item(item)


def digging_rate(game, a):
    """Work per digging action, also used for honest time estimates and order deadlines."""
    shovel = a.has_tool("shovel")
    if shovel is None:
        return 0.
    rate = (.65 + skill_level(a, "construction") * .07) * (.5 if game.map.climate == "winter" else 1)
    if game.map.tile(a.x, a.y).key in ("crater", "crater_big"):
        rate *= 2
    return rate * shovel.condition


def digging_seconds(game, a, kind="foxhole"):
    progress = a.dig_progress if a.ai.get("dig_at") == a.pos and a.ai.get("dig_kind", "foxhole") == kind else 0
    need = DIG_KIND.get(kind, 7200)
    return math.ceil(max(0, need - progress) / max(.01, digging_rate(game, a)) * 100 / max(1, a.speed(game.turn)))


DIG_KIND = {"scrape": 1200, "foxhole": 7200}


def dig(game, a, kind="foxhole") -> int | None:
    m = game.map
    tid = m.t[a.x, a.y]
    upper = FLOORS.tile_at(m, a.x, a.y, a.z) if a.z else None
    if kind == "loop":
        if not a.z or upper is None or upper.key not in ("upper_window", "upper_window_broken"):
            return None
        bag = a.has_tool("sandbags")
        if bag is None:
            return None
        if bag.uses <= 1:
            a.remove_item(bag)
        else:
            bag.uses -= 1
        FLOORS.set_at(m, a.x, a.y, a.z, "loophole")
        game.emit_sound(a.x, a.y, 18, "digging", "sandbags thumped into place", a.side, a)
        if a.is_player:
            game.msg("You pile sandbags into the window up to a firing slit. Better.", "good")
        return 300
    if kind == "sandbags":
        if a.z or not T.WALK[tid] or T.WATER[tid] or T.FLOOR[tid] or \
                m.tile(a.x, a.y).key in ("sandbags", "foxhole", "trench", "trench_snow"):
            return None
        bag = a.has_tool("sandbags")
        if bag is None:
            return None
        if bag.uses <= 1:
            a.remove_item(bag)
        else:
            bag.uses -= 1
        m.set(a.x, a.y, "sandbags")
        m.refresh_at(a.x, a.y)
        game.emit_sound(a.x, a.y, 18, "digging", "sandbags thumped down", a.side, a)
        if a.is_player:
            game.msg("You build up the sandbags in front of you, a course at a time.", "good")
        return 300
    if a.z:
        return None
    if not T.DIG[tid] or T.DEFS[int(tid)].key in ("foxhole", "trench", "trench_snow", "scrape", "loophole"):
        return None
    if not a.has_tool("shovel"):
        return None
    if a.ai.get("dig_at") != (a.x, a.y) or a.ai.get("dig_kind") != kind:
        a.ai["dig_at"] = (a.x, a.y)
        a.ai["dig_kind"] = kind
        a.dig_progress = 0
    rate = digging_rate(game, a) * (game.__dict__.get("_prefs") or {}).get("build_speed", 1.0)
    skill_use(game, a, "construction", .015)
    old_prog = a.dig_progress
    a.dig_progress += rate
    a.ai["dig_work_until"] = game.turn + max(2, math.ceil(100 / max(1, a.speed(game.turn))))
    if int(old_prog // 10) != int(a.dig_progress // 10):
        game.emit_sound(a.x, a.y, 22, "digging", "digging", a.side, a)
    need = DIG_KIND.get(kind, 7200)
    if a.dig_progress >= need:
        a.dig_progress = 0
        m.set(a.x, a.y, ("scrape" if kind == "scrape" else
                         "foxhole" if m.climate != "winter" else "trench_snow"))
        m.refresh_at(a.x, a.y)
        if a.is_player:
            game.msg("You have a scrape to lie in." if kind == "scrape" else
                     "You finish your foxhole. It isn't much, but it's home.", "good")
        return 100
    return 100


def cut_wire(game, a, x, y) -> int | None:
    m = game.map
    if T.DEFS[int(m.t[x, y])].key != "wire":
        return None
    if not a.has_tool("wirecutters"):
        if a.is_player:
            game.msg("You need wire cutters.", "warn")
        return None
    m.set(x, y, "dirt")
    m.refresh_at(x, y)
    from .anim import note
    note(game, "wire", x, y, a.id)                # (for the screen only: anim.py)
    game.emit_sound(x, y, 18, "wire", "the snip of wire cutters", a.side, a)
    return int(300 / max(.15, a.has_tool("wirecutters").condition))


def pop_vehicle_smoke(game, v, threat=None) -> bool:
    """Fire the vehicle's smoke dischargers to screen its front/threat arc."""
    if v is None or v.dead or v.smoke <= 0:
        return False
    if threat is not None and game.turn - v.ai.get("smoke_turn", -999) < 45:
        return False
    v.smoke -= 1
    v.ai["smoke_turn"] = game.turn
    m = game.map
    if threat is not None:
        dx = threat.x - v.x
        dy = threat.y - v.y
        d = max(1.0, math.hypot(dx, dy))
        sx = max(0, min(m.w - 1, int(round(v.x + dx / d * 3))))
        sy = max(0, min(m.h - 1, int(round(v.y + dy / d * 3))))
    else:
        from .constants import OCTANT_VEC
        hdir = v.ai.get("hit_dir") if game.turn - v.ai.get("hit_turn", -999) <= 25 else None
        facing = hdir if hdir is not None else getattr(v, "turret", v.facing)
        fx, fy = OCTANT_VEC[int(facing) % 8]
        sx = max(0, min(m.w - 1, v.x + fx * 3))
        sy = max(0, min(m.h - 1, v.y + fy * 3))
    game.smoke_sources.append([sx, sy, 24, 1.9])
    game.emit_sound(v.x, v.y, 45, "pop", "the thump of smoke dischargers", v.side, v)
    if game.can_see(v.x, v.y) or (game.player is not None and game.player.vehicle is v):
        game.msg(f"The {v.vt.name} pops smoke! ({v.smoke} left)", "combat")
    return True


def fire_flare(game, a, tx, ty) -> int | None:
    fg = a.has_tool("flaregun")
    if fg is None or fg.uses <= 0:
        return None
    fg.uses -= 1
    dist = min(35, math.hypot(tx - a.x, ty - a.y))
    ang = math.atan2(ty - a.y, tx - a.x)
    fx = int(a.x + math.cos(ang) * dist + game.rng.gauss(0, 3))
    fy = int(a.y + math.sin(ang) * dist + game.rng.gauss(0, 3))
    fx = max(0, min(game.map.w - 1, fx))
    fy = max(0, min(game.map.h - 1, fy))
    game.map.lights.append([fx, fy, 16, game.turn + 70])
    game.emit_sound(a.x, a.y, 55, "flare", "the pop of a flare pistol", a.side, a)
    game.msg("A flare arcs up and bursts, bathing the ground in white light." if a.is_player
             else "A flare goes up!", "warn", (fx, fy))
    return 120


def resupply(game, a) -> int | None:
    """Take ammunition from an adjacent ammo stack / crate."""
    m = game.map
    near = False
    dump_xy = None
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            x, y = a.x + dx, a.y + dy
            if not m.in_bounds(x, y):
                continue
            if T.DEFS[int(m.t[x, y])].key == "ammo_stack":
                near = True
                dump_xy = (x, y)
            for it in m.items_at(x, y):
                if it.functional and it.tid == "ammo_crate":
                    near = True
    if not near:
        return None
    from .sustain import stores, take
    from .loot import dump_owner, stock_ammo_dump
    if dump_xy is not None:
        stock_ammo_dump(game, *dump_xy)
        dump_side, _ = dump_owner(game, *dump_xy)
    else:
        dump_side = a.side
    sec = (game.sector_at(a.x, a.y) if hasattr(game, "sector_at") else None) or game.sector
    if stores(sec, dump_side)["ammo"] < .01:
        if a.is_player:
            game.msg("The ammunition reserve is exhausted. The next convoy must get through.", "warn")
            a.ai["_resupply_dry_turn"] = game.turn
        return None
    got = []
    from .ammo import give_ammo, sources
    guns = [i for i in a.inv if i.t.kind == "gun" and i.t.cal]
    for g in guns:
        before_all = a.ammo_count(g) + g.loaded
        budget = int(stores(sec, dump_side)["ammo"] * 100)
        # top up seated magazine and part-used spare magazines first, then draw full ones
        if g.mag_item is not None and g.mag_item.functional and g.loaded < g.mag_item.t.mag and budget > 0:
            added_seat = min(budget, g.mag_item.t.mag - g.loaded)
            g.loaded += added_seat
            g.mag_item.loaded = g.loaded
            g.known_rounds = True
            budget -= added_seat
        for src in sources(a, g):
            if src.t.kind == "mag" and src.loaded < src.t.mag:
                added = min(budget, src.t.mag - src.loaded)
                src.loaded += added
                budget -= added
                src.known_rounds = True
        have = a.ammo_count(g)
        want = min(budget, max(0, g.t.mag * (4 if g.t.cat not in ("lmg", "hmg") else 3) - have))
        if want > 0:
            give_ammo(a, g, want, create_pack=False)
        added = max(0, (a.ammo_count(g) + g.loaded) - before_all)
        if added:
            take(sec, dump_side, "ammo", added / 100)
            got.append(ITEMS[g.t.magtype].name if g.t.get("magtype") else ITEMS[ammo_id(g.t.cal)].name)
    from .data.roles import pick_grenade
    cur_g = len(a.grenades())
    if cur_g < 2:
        gid = pick_grenade(game.rng, a.nation, game.year)
        n = min(2 - cur_g, int(stores(sec, dump_side)["ammo"] * 2))
        if gid and n:
            bundle = Item(gid, n)
            complete = a.add_item(bundle) is not None
            received = n if complete else n - bundle.count
            if received:
                take(sec, dump_side, "ammo", received / 2)
                got.append(ITEMS[gid].name)
    if got:
        a.ai["resupplied_turn"] = game.turn
    if a.is_player:
        if got and dump_side != a.side:
            game.msg("You raid the enemy dump and fill your pouches: " + ", ".join(got) + ".", "good")
        else:
            game.msg(("You fill your pouches: " + ", ".join(got) + ".") if got else
                     "You're already carrying all you can use.", "good" if got else "info")
    return 400 if got else 100


# ====================================================================== vehicles

def displace_one_crew(game, v, keep=None) -> bool:
    """Order one non-player crewman out of a full vehicle to free a crew seat."""
    if v.dead or v.crew <= 0:
        return False
    cands = [a for a in list(v.crew_actors) if a is not keep and not a.is_player and a.alive]
    if cands:
        victim = min(cands, key=lambda a: (a.rank, a.id))
        if exit_vehicle(game, victim) is not None:
            return True
        spot = game.free_around(v, prefer_away_from=game.brain_enemy_center(v.side))
        if spot is None:
            return False
        v.crew_actors.remove(victim)
        v.crew = max(0, v.crew - 1)
        victim.vehicle = None
        victim.x, victim.y = spot
        game.place_on_map(victim)
        victim.stance = 1
        return True
    # anonymous crewman: step him out onto the ground beside the hull
    spot = game.free_around(v, prefer_away_from=game.brain_enemy_center(v.side))
    if spot is None:
        return False
    from .spawn import make_soldier, place
    v.crew = max(0, v.crew - 1)
    man = make_soldier(game, v.nation, "tank_crew" if not v.vt.static else "at_soldier")
    man.side = v.side
    man.squad = v.squad
    if v.squad is not None:
        if man not in v.squad.members:
            v.squad.members.append(man)
        if v.active and v not in v.squad.vehicles:
            v.squad.vehicles.append(v)
        v.squad.gone = False
    place(game, man, spot[0], spot[1], 3)
    return True


def dismount_vehicle(game, v, *, crew=True, riders=True, keep=None) -> int:
    """Order crew and/or hull riders/passengers out of a friendly vehicle."""
    if v.dead:
        return 0
    moved = 0
    if riders:
        for a in list(v.passengers):
            if a is keep or not a.alive:
                continue
            if exit_vehicle(game, a) is not None:
                a.ai.pop("mount_for", None)
                moved += 1
    if crew:
        for a in list(v.crew_actors):
            if a is keep or not a.alive:
                continue
            if exit_vehicle(game, a) is not None:
                a.ai.pop("crew_for", None)
                moved += 1
        # also step out any remaining anonymous crew (leaving 1 if keep is crewing inside)
        keep_n = 1 if (keep is not None and keep in v.crew_actors) else 0
        while v.crew > keep_n:
            if not displace_one_crew(game, v, keep=keep):
                break
            moved += 1
        if keep_n == 0 and v.crew == 0:
            v.abandoned = True
        v.ai["dismounted_until"] = game.turn + 180
    return moved


def order_mount(game, leader, v, *, as_crew=False, radius=12, actor=None) -> tuple[int, int]:
    """Order subordinate soldier(s) to crew or mount/ride a friendly vehicle.
    Returns (boarded_now, coming)."""
    if v.dead or v.side != leader.side:
        return (0, 0)
    from .maintenance import riders_capacity
    crew_need = max(0, v.vt.crew - v.crew) if as_crew else 0
    ride_need = max(0, riders_capacity(v) - len(v.passengers)) if not as_crew else 0
    slots = crew_need if as_crew else ride_need
    if slots <= 0:
        return (0, 0)
    if actor is not None:
        cands = [actor]
    else:
        cands = []
        for a in game.near(v.x, v.y, radius, leader.side):
            if a is leader or a.is_player or not a.active or a.downed or a.vehicle is not None or a.z != 0:
                continue
            if a.ai.get("civilian") or a.carrying is not None:
                continue
            ok = (a.squad is leader.squad and leader.squad is not None and (leader.squad.player_led or leader.squad.leader is leader)) or \
                 (a.squad is not None and game.command.authority(game, a.squad)[0]) or (leader.rank > a.rank)
            if ok:
                cands.append(a)
        cands.sort(key=lambda a: (0 if a.squad is leader.squad else 1, v.near(a.x, a.y)))
    if as_crew:
        v.ai.pop("dismounted_until", None)
    boarded = coming = 0
    for a in cands:
        if slots <= 0:
            break
        if as_crew:
            a.ai["crew_for"] = v.id
            a.ai.pop("mount_for", None)
        else:
            a.ai["mount_for"] = v.id
            a.ai.pop("crew_for", None)
        if v.near(a.x, a.y) <= 1 and a.z == 0:
            c = enter_vehicle(game, a, v, force_crew=as_crew)
            if c is not None:
                a.ai.pop("crew_for", None)
                a.ai.pop("mount_for", None)
                boarded += 1
                slots -= 1
                continue
        coming += 1
        slots -= 1
    return (boarded, coming)


HOP_ON_SHOUT = {
    "germany": "Aufsitzen! Kommt hoch!",
    "ussr": "На броню! Давай!",
    "france": "Montez! Allez!",
    "italy": "Salite! Forza!",
    "japan": "乗れ！急げ！",
}

RIDE_ACCEPT_WORDS = (
    "Right behind you!",
    "Save my boots — coming!",
    "Move over, make room!",
    "Good man — climbing up!",
    "I'll take the lift!",
)

RIDE_DECLINE_WORDS = {
    "too_hot": "Too hot to sit on that engine deck!",
    "holding_ground": "We've got orders to hold this line!",
    "wrong_way": "Wrong way for us, mate!",
    "burning": "She's on fire — no thanks!",
    "immobile": "She's not going anywhere!",
    "damaged": "She's too shot up to ride!",
    "busy": "Got my hands full here!",
    "heavy_weapon": "Can't haul this up on the hull!",
    "own_orders": "We've got our own job here!",
}


def _vehicle_heading_target(game, v):
    """Where a vehicle is heading (its autopilot/squad target, else a point ahead along its facing)."""
    ad = v.ai.get("auto_dest")
    if isinstance(ad, dict) and ad.get("x") is not None and ad.get("y") is not None:
        return (int(ad["x"]), int(ad["y"]))
    if v.squad is not None and not v.player_crewed:
        from .ai import order_target
        t = order_target(game, v.squad)
        if t is not None:
            return t
    from .footprint import FACING_VEC
    fx, fy = FACING_VEC[v.facing % 8]
    return (v.x + fx * 25, v.y + fy * 25)


def evaluate_ride_invite(game, caller, v, a) -> tuple[bool, str]:
    """Intelligent decision by a friendly soldier (even one you don't command) on whether to hop on `v`."""
    if v.dead or v.side != a.side or not a.active or a.downed or a.vehicle is not None or a.z != 0:
        return False, "busy"
    if v.burning:
        return False, "burning"
    if v.vt.static or not v.mobile:
        return False, "immobile"
    if v.hp < v.vt.hp * 0.45:
        return False, "damaged"
    ai = a.ai
    if ai.get("civilian") or a.carrying is not None or ai.get("litter") or ai.get("post") is not None or \
            ai.get("to_aid") is not None or ai.get("escort") is not None or ai.get("escort_prisoner") is not None or \
            ai.get("crew_for") is not None or ai.get("sleeping") is not None or a.role == "surgeon":
        return False, "busy"
    sq = a.squad
    if sq is not None and sq.kind in ("aid", "staff", "supply", "rear"):
        return False, "busy"
    enclosed = v.vt.seats > 0
    # Tactical safety: nobody climbs onto an exposed tank hull in the teeth of a close firefight
    from .senses import update_actor_vision
    vis = getattr(a, "_last_vis", None)
    if vis is None:
        vis = update_actor_vision(game, a)
    near_enemy = min((math.hypot(e.x - a.x, e.y - a.y) for e in vis if getattr(e, "alive", True)), default=999.0)
    if (not enclosed and (a.suppression > 50 or near_enemy < 16)) or \
            (enclosed and (a.suppression > 70 or near_enemy < 10)):
        return False, "too_hot"
    # Direct subordinate of the caller (own squad or in your actual chain of command, not just higher rank)
    sub = (sq is not None and sq is caller.squad and (sq.player_led or sq.leader is caller)) or \
          (sq is not None and caller.is_player and game.command.in_chain(game, sq))
    # Squad objective & directional alignment
    sq_dest = None
    if sq is not None:
        from .ai import order_target
        sq_dest = order_target(game, sq)
    dist_obj = math.hypot(sq_dest[0] - a.x, sq_dest[1] - a.y) if sq_dest is not None else 0.0
    # Holding ground already reached: stay in the foxholes unless commanded or wounded/retreating
    holding = sq is not None and sq.order.kind in ("defend", "hold", "dig", "ambush") and \
        (sq.arrived or (sq_dest is not None and dist_obj <= 12))
    if holding and not sub and sq is not v.squad and sq.state not in ("retreat", "rout"):
        return False, "holding_ground"
    # Direction check: is the vehicle heading roughly the same way as the soldier's objective?
    v_dest = _vehicle_heading_target(game, v)
    cos_sim = 0.0
    if sq_dest is not None and dist_obj > 10 and v_dest is not None:
        vx, vy = v_dest[0] - v.x, v_dest[1] - v.y
        sx, sy = sq_dest[0] - a.x, sq_dest[1] - a.y
        vm = math.hypot(vx, vy)
        sm = math.hypot(sx, sy)
        if vm > 2 and sm > 2:
            cos_sim = (vx * sx + vy * sy) / (vm * sm)
            if cos_sim < -0.25 and not sub and a.fatigue < 65:
                return False, "wrong_way"
    # Weighted willingness score
    score = 0.0
    if enclosed:
        score += 2.0
    if a.nation == "ussr":
        score += 1.5                             # tankovy desant: Soviet infantry rode tank hulls as doctrine
    if sub:
        score += 3.0
    if sq is v.squad:
        score += 2.5
    if sq_dest is not None:
        if cos_sim >= 0.45:
            score += 2.4 + (1.4 if dist_obj > 25 else 0.0)
        elif cos_sim >= 0.0:
            score += 0.9 + (0.8 if dist_obj > 30 else 0.0)
        elif dist_obj > 25:
            score += 0.3
    else:
        score += 1.1                             # unattached or moving loosely: happy for a ride
    if sq is not None and sq.order.kind in ("attack", "assault", "move", "flank", "retreat"):
        score += 0.9
    if a.fatigue > 30 or a.stamina < 60:
        score += 1.8
    from .medical import missing_hp
    if missing_hp(a.body) > 0:
        score += 1.2
    if a.role in ("smg_gunner", "rifleman", "engineer", "at_soldier", "commando", "paratrooper"):
        score += 0.7
    elif a.role in ("sniper", "scout", "saboteur"):
        score -= 1.0
    elif a.role in ("mortarman", "hmg_gunner"):
        score -= 1.4
    # Squad cohesion: if a mate is already riding or coming for this vehicle, pile on together
    if sq is not None and any(m is not a and m.active and (m.vehicle is v or m.ai.get("mount_for") == v.id)
                              for m in sq.members):
        score += 2.4
    if caller.rank > a.rank:
        score += min(1.0, 0.25 * (caller.rank - a.rank))
    if caller.is_player:
        try:
            from .people import opinion
            op = opinion(game, a)
            score += max(-1.0, min(1.2, op / 40.0))
        except Exception:
            pass
    if sq is None or game.turn - sq.last_contact > 30:
        score += 0.7
    if score >= 1.5:
        return True, "yes"
    if a.role in ("mortarman", "hmg_gunner"):
        return False, "heavy_weapon"
    return False, "own_orders"


def invite_riders(game, caller, v, *, radius=16, actor=None) -> dict:
    """Yell 'Hop on!' from or beside a friendly vehicle — nearby men decide intelligently whether to climb on.
    Returns dict(boarded, coming, accepted, declined)."""
    from .maintenance import riders_capacity
    accepted: list[Actor] = []
    declined: list[tuple[Actor, str]] = []
    out: dict[str, Any] = dict(boarded=0, coming=0, accepted=accepted, declined=declined)
    if v.dead or v.side != caller.side:
        return out
    slots = max(0, riders_capacity(v) - len(v.passengers))
    if slots <= 0:
        return out
    shout = HOP_ON_SHOUT.get(caller.nation, "Hop on! Climb aboard!")
    caller.say(shout, game.turn, 3)
    game.emit_sound(v.x, v.y, 45, "shout", shout, caller.side, caller)
    if actor is not None:
        cands = [actor]
    else:
        cands = [a for a in game.near(v.x, v.y, radius, caller.side)
                 if a is not caller and not a.is_player and a.active and not a.downed and
                 a.vehicle is None and a.z == 0 and not a.ai.get("civilian")]
        # Leaders evaluate first so squad cohesion cascades naturally to their section
        cands.sort(key=lambda a: (0 if (a.squad is not None and a.squad.leader is a) else 1, v.near(a.x, a.y)))
    for a in cands:
        if slots <= 0:
            break
        ok, why = evaluate_ride_invite(game, caller, v, a)
        if not ok:
            out["declined"].append((a, why))
            continue
        sq_dest = None
        if a.squad is not None:
            from .ai import order_target
            sq_dest = order_target(game, a.squad)
        a.ai["mount_for"] = v.id
        a.ai.pop("crew_for", None)
        a.ai["vol_ride"] = dict(vid=v.id, since=game.turn, goal=sq_dest, caller=caller.id,
                                best=math.hypot(sq_dest[0] - v.x, sq_dest[1] - v.y) if sq_dest else None)
        out["accepted"].append(a)
        if v.near(a.x, a.y) <= 1 and a.z == 0:
            c = enter_vehicle(game, a, v, ride_only=True)
            if c is not None:
                a.ai.pop("mount_for", None)
                out["boarded"] += 1
                slots -= 1
                continue
        out["coming"] += 1
        slots -= 1
    if out["accepted"]:
        speaker = out["accepted"][0]
        from . import translate
        if translate.in_english(speaker):
            speaker.say(game.rng.choice(RIDE_ACCEPT_WORDS), game.turn, 3, tone="talk")
    elif out["declined"]:
        speaker, why = out["declined"][0]
        from . import translate
        if translate.in_english(speaker):
            speaker.say(RIDE_DECLINE_WORDS.get(why, "Got our own orders!"), game.turn, 3, tone="talk")
    return out


def enter_vehicle(game, a, v, *, force_crew=False, ride_only=False) -> int | None:
    if v.dead:
        return None
    if a.side != v.side and not (v.abandoned or v.crew == 0):
        return None
    if v.near(a.x, a.y) > 1:
        return None
    if a.z or a.carrying is not None:
        return None                              # (not from an upper window or a cellar, nor with a man on his back)
    cap = v.vt.seats
    want_crew = not ride_only and (
        force_crew or a.role in ("tank_crew", "crew", "gunner", "artillery", "at_soldier") or
        a.ai.get("crew_for") == v.id or v.crew == 0 or v.abandoned or
        (a.is_player and v.ai.get("player_tank")))
    if want_crew:
        # crew position (an authorized commander pulling rank can displace a crewman)
        if force_crew and not v.abandoned and v.crew >= v.vt.crew:
            if not displace_one_crew(game, v, keep=a):
                return None
        if v.abandoned or v.crew < v.vt.crew:
            v.crew += 1
            v.abandoned = False
            v.ai.pop("dismounted_until", None)
            if v.side != a.side or (v.squad is not None and v.squad.side != a.side):
                # changing hands: it leaves the old owners' squad (and their strength, and their orders)
                if v.squad is not None and v in v.squad.vehicles:
                    v.squad.vehicles.remove(v)
                v.squad = a.squad if a.squad is not None and a.squad.side == a.side else None
            if v.squad is not None:
                if v not in v.squad.vehicles:
                    v.squad.vehicles.append(v)
                v.squad.gone = False
            v.side = a.side
            if a.peek:
                unpeek(game, a)
            game.remove_from_map(a)
            a.vehicle = v
            a.x, a.y = v.x, v.y
            v.crew_actors.append(a)
            # someone else's machine: the gears, the traverse, the breech are all strange
            from .data.nations import NATIONS
            vside = NATIONS.get(v.nation, {}).get("side")
            if vside is not None and vside != a.side and not v.ai.get("captured"):
                v.ai["captured"] = True
                v.ai["fam"] = 0.15 + (0.1 if "veteran" in a.traits else 0)
                v.ai["captured_turn"] = game.turn
                if a.is_player:
                    game.msg(f"You drop into the enemy {v.vt.name}. Nothing is where it should be. And to your own "
                             f"side it's an enemy {v.vt.name}, until you paint something on it.", "warn")
            if a.is_player:
                from .crew import default_seat
                v.player_crewed = True
                v.player_station = default_seat(v, a.role)
                v.ai["player_tank"] = True
            return 200
    from .maintenance import riders_capacity
    cap = riders_capacity(v)                     # (a tank with no seats inside has room on the hull)
    if len(v.passengers) >= cap:
        return None
    if a.peek:
        unpeek(game, a)
    game.remove_from_map(a)
    a.vehicle = v
    a.x, a.y = v.x, v.y
    v.passengers.append(a)                       # (no seat inside: on the outside - entities.riding)
    a.ai.pop("rider", None)
    return 150


def exit_vehicle(game, a) -> int | None:
    v = a.vehicle
    if v is None:
        return None
    if a.peek:
        unpeek(game, a)
    spot = game.free_around(v, prefer_away_from=game.brain_enemy_center(a.side))
    if spot is None:
        return None
    if a in v.passengers:
        v.passengers.remove(a)
        a.ai.pop("rider", None)
        a.ai.pop("vol_ride", None)
    if a in v.crew_actors:
        v.crew_actors.remove(a)
        v.crew = max(0, v.crew - 1)
        if a.is_player:
            v.player_crewed = False
            v.player_station = None
            v.ai["player_tank"] = True
            v.ai["player_left_turn"] = game.turn
    a.vehicle = None
    a.x, a.y = spot
    game.place_on_map(a)
    a.stance = 1
    return 150
