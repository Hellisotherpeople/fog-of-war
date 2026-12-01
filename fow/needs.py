"""Looking after himself.

A soldier is not fed, watered and put to bed by the army: he does it, in the gaps the war leaves him.  He
drinks from his own canteen and eats from his own pouch, fills the canteen at a well or at the kitchen,
puts a dressing on his own cut, tops up his pouches at the stack, and gets his head down when he is
falling over and somebody else is awake.  A man with nothing asks the man beside him, and only if the
section is at rest does he walk back to the dump.

It is one loop for every man on the field, both sides, and for you when your training has you (jobs.py
puts what it does on the panel).  None of it happens in contact; a sentry eats at his post and does not
leave it or sleep on it; a leader sees his men fed before himself and sleeps only behind a sentry.

It has to be cheap: sustain.tick marks the men who want something once a minute (a.ai["want"]), and only
those are asked, a few at a time, and a man who found nothing doesn't look again for a while.
"""
from __future__ import annotations

QUIET = 45           # seconds since the section's last contact (garrison.QUIET: the same quiet)
WANT = 45            # hungry or thirsty enough to think about it
ACT = 55             # and enough to stop and do it
REST_ORDERS = ("defend", "hold", "dig", "ambush")


def of(a) -> dict:
    """His hunger, thirst and infection.  Men don't arrive at a battle fed to the minute: the first time it is
    asked, an ordinary soldier is somewhere through his day (by his number, not by the dice)."""
    n = a.ai.get("needs")
    if n is None:
        if a.is_player:
            n = dict(hunger=0., thirst=0., infection=0.)
        else:
            n = dict(hunger=float(a.id * 37 % 62), thirst=float(a.id * 53 % 60), infection=0.)
        a.ai["needs"] = n
    return n


def tally(game, what, n=1) -> None:
    """How often the other men did it (the player's own are in his log)."""
    t = game.__dict__.setdefault("needs_tally", {})
    t[what] = t.get(what, 0) + n


def flag(game, a, need, dirty=False) -> None:
    """Once a minute, from sustain.tick: does he want anything?  (No kit is looked through here.)"""
    w = a.weapon
    dry = w is not None and w.t.kind == "gun" and w.t.cal and w.t.cat != "at_disposable" and \
        w.loaded <= max(0, w.t.mag // 3) and a.ammo_count(w) < max(1, w.t.mag)
    if need["hunger"] > WANT or need["thirst"] > WANT or dirty or dry or a.fatigue > 55 or \
            a.ai.get("sleep_debt", 0.0) > 60:
        a.ai["want"] = True
    else:
        a.ai.pop("want", None)


def quiet(game, a, vis, sq) -> bool:
    """Nobody in sight, nothing coming in, and the section out of contact for as long as it takes to settle."""
    if vis or a.suppression > 5 or game.turn - a.hit_turn < 20:
        return False
    return sq is None or game.turn - sq.last_contact >= QUIET


def sentry(game, a) -> bool:
    c = a.ai.get("chore")
    return c is not None and c[0] == "watch" and c[1] > game.turn


def at_rest(game, sq) -> bool:
    """The section is holding ground and settled (what garrison.tick asks before it sets a routine)."""
    return sq.state in ("hold", "idle") and sq.order.kind in REST_ORDERS and \
        game.turn - sq.last_contact >= QUIET


def free(game, a, sq) -> bool:
    """May he leave where he stands, or shut his eyes?  Not a sentry, not a man with a post, a casualty or a
    job in hand; and his section at rest (your own section waits on your word, not on its stomach)."""
    ai = a.ai
    c = ai.get("chore")
    if c is not None and c[1] > game.turn and c[0] != "rest":
        return False                              # (on sentry, or detailed to work: garrison.py)
    if a.carrying is not None or ai.get("post") is not None or ai.get("to_aid") is not None \
            or ai.get("runner") or ai.get("support_job") or ai.get("litter") or ai.get("escort") is not None \
            or ai.get("escort_prisoner") is not None:
        return False
    if sq is None:
        return True
    if sq.player_led and not a.is_player:
        return False
    return at_rest(game, sq)


def ai_on(a) -> bool:
    """Away seeing to it (walking to the dump, or to a mate)."""
    return bool(a.ai.get("need_on"))


def _dist(a, x, y) -> int:
    return max(abs(a.x - x), abs(a.y - y))


def _go(game, a, x, y, margin=14):
    from .ai import path_step
    return path_step(game, a, x, y, margin=margin)


def _kitchens(game, side) -> list:
    """Our dumps, kitchens and headquarters on this ground (the list is read again once a minute)."""
    c = game.__dict__.get("_kitchens")
    if c is None or c[0] != id(game.map) or not 0 <= game.turn - c[1] < 60:
        by = {}
        for r in getattr(game.map, "gen_positions", None) or ():
            if r.get("kind") in ("depot", "food_depot", "hq") and not r.get("destroyed"):
                by.setdefault(r.get("side"), []).append(r)
        c = game.__dict__["_kitchens"] = (id(game.map), game.turn, by)   # (the map by its id: nothing to save)
    return c[2].get(side, ())


def _kitchen(game, a, radius):
    """The nearest of our dumps, kitchens or headquarters within reach: (distance, record)."""
    best = None
    for r in _kitchens(game, a.side):
        if r.get("destroyed"):
            continue
        d = _dist(a, r["x"], r["y"])
        if d <= radius and (best is None or d < best[0]):
            best = (d, r)
    return best


def _water_beside(game, a) -> bool:
    from . import tiles as T
    m = game.map
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            x, y = a.x + dx, a.y + dy
            if m.in_bounds(x, y) and T.DEFS[int(m.t[x, y])].key in ("well", "water_trough"):
                return True
    return False


def _food_spots(game) -> list:
    """Where rations and canteens lie on the ground (looked over once a minute, for everyone)."""
    c = game.__dict__.get("_food_spots")
    if c is None or c[0] != id(game.map) or game.turn - c[1] >= 60 or game.turn < c[1]:
        spots = [pos for pos, items in getattr(game.map, "items", {}).items()
                 if any(i.functional and (i.t.tool == "ration" or (i.t.tool == "canteen" and i.uses > 0))
                        for i in items)]
        c = game.__dict__["_food_spots"] = (id(game.map), game.turn, spots)
    return c[2]


def _eat(game, a, it, n) -> int:
    from .actions import _consume
    n["hunger"] *= 1 - it.condition
    _consume(a, it)
    a.morale = min(100, a.morale + 3)
    if not a.is_player:
        tally(game, "meals")
    return 400


def _spare(o, tool):
    """What a mate can let go of: a second ration, or a pull at a canteen that isn't nearly dry."""
    if tool == "ration":
        its = [i for i in o.inv if i.t.tool == "ration" and i.functional]
        if sum(i.count for i in its) >= 2 or (its and of(o)["hunger"] < 25):
            return its[0]
        return None
    return o.find(lambda i: i.t.tool == "canteen" and i.functional and i.uses >= 2)


def _ask(game, a, sq, n, key, tool, tell):
    """Nothing of his own: the man beside him."""
    mate = None
    for o in sq.members:
        if o is a or not o.active or o.downed or o.vehicle is not None or o.ai.get("sleeping") is not None:
            continue
        if o.is_player and not game.__dict__.get("autopilot"):
            continue                              # (nobody goes through your pack while you're looking)
        d = _dist(a, o.x, o.y)
        if d > 6 or getattr(o, "z", 0) != getattr(a, "z", 0) or (mate is not None and d >= mate[0]):
            continue
        it = _spare(o, tool)
        if it is not None:
            mate = (d, o, it)
    if mate is None:
        return None
    d, o, it = mate
    if tell:
        tell("hunger" if key == "hunger" else "drink",
             f"Asking {game.name_of(o)} for " + ("something to eat" if key == "hunger" else "a drink"), (o.x, o.y))
    if d > 1:
        return _go(game, a, o.x, o.y)
    from . import speechdir
    speechdir.asked(game, a, o, key)              # (he asks; the mate holds it out: words, nothing else)
    if tool == "ration":
        got = o.remove_item(it, 1)
        if a.add_item(got) is None:
            game.map.add_item(a.x, a.y, got)
        if a.is_player:
            game.msg(f"{game.name_of(o).capitalize()} digs a ration out of {o.his} pack for you.", "good")
    else:
        o.consume_use(it)
        n["thirst"] *= 0.4
        a.stamina = min(100.0, a.stamina + 5)
        if a.is_player:
            game.msg(f"{game.name_of(o).capitalize()} passes you {o.his} canteen.", "good")
        else:
            tally(game, "drinks")
    if not a.is_player:
        tally(game, "shared")
    return 200


def _feed_men_first(game, a, sq, it, n):
    """A leader with one ration and a hungrier man beside him with none."""
    for o in sq.members:
        if o is a or not o.active or o.downed or o.vehicle is not None or _dist(a, o.x, o.y) > 3 or o.is_player:
            continue
        if of(o)["hunger"] > n["hunger"] + 15 and o.find(lambda i: i.t.tool == "ration") is None:
            got = a.remove_item(it, 1)
            if o.add_item(got) is None:
                game.map.add_item(o.x, o.y, got)
            from . import speechdir
            speechdir.shared(game, a, o)
            if a.is_player:
                game.msg(f"You give {game.name_of(o)} your ration. {o.He} needs it more.", "good")
            else:
                tally(game, "shared")
            return 200
    return None


def _provisions(game, a, sq, n, off, tell):
    """Nothing in the pouches: the well, the dump, a mate, a tin on the ground."""
    from . import actions as A
    key = "thirst" if n["thirst"] >= n["hunger"] else "hunger"
    tool = "canteen" if key == "thirst" else "ration"
    can = a.find(lambda i: i.t.tool == "canteen")
    near = _kitchen(game, a, 35 if off else 8)
    at_dump = near is not None and near[0] <= 8
    # water: a well beside him, or the dump - he drinks his fill there, and fills the canteen if he has one
    if (n["thirst"] > WANT or (can is not None and can.uses < can.t.uses and n["thirst"] > 20)) and \
            (at_dump or _water_beside(game, a)):
        if n["thirst"] > WANT:
            n["thirst"] *= 0.1
            a.stamina = min(100.0, a.stamina + 8)
            if not a.is_player:
                tally(game, "drinks")
        if can is not None and can.uses < can.t.uses:
            can.uses = can.t.uses
            if not a.is_player:
                tally(game, "refills")
        if tell:
            tell("drink", "Drinking at the dump" if at_dump else "Drinking at the well")
        if a.is_player:
            game.msg("You drink your fill" + (" and top up your canteen." if can is not None else "."), "good")
        return 200
    # food: the kitchen feeds a man who walks up to it, off the sector's stores
    if n["hunger"] > WANT and at_dump:
        from .sustain import stores, take
        sec = game.sector_for(a)
        if stores(sec, a.side)["food"] > 0.4 and take(sec, a.side, "food", .2):
            n["hunger"] *= 0.2
            a.morale = min(100, a.morale + 3)
            if tell:
                tell("eat", "Eating at the dump")
            if a.is_player:
                game.msg("You get a meal at the dump.", "good")
            else:
                tally(game, "meals")
            return 400
    if sq is not None and n[key] > ACT:
        c = _ask(game, a, sq, n, key, tool, tell)
        if c:
            return c
    if not off:
        return None
    # a leader stays with his section unless he's going under
    if sq is not None and sq.leader is a and len(sq.members) > 1 and n[key] < 80:
        return None
    if near is not None:
        r = near[1]
        if sq is not None and not ai_on(a) and \
                sum(1 for o in sq.members if o is not a and ai_on(o)) >= max(1, len(sq.members) // 3):
            return None                           # (a third of the section away at a time, no more)
        if tell:
            tell("hunger", "Going back for food" if key == "hunger" else "Going back for water", (r["x"], r["y"]))
        if not a.is_player and a.ai.get("need_trip", -9999) < game.turn - 600:
            a.ai["need_trip"] = game.turn
            tally(game, "trips")
        return _go(game, a, r["x"], r["y"])
    best = None
    for x, y in _food_spots(game):
        d = _dist(a, x, y)
        if d <= 22 and (best is None or d < best[0]):
            best = (d, x, y)
    if best is not None:
        d, x, y = best
        if tell:
            tell("hunger", "Getting food off the ground", (x, y))
        if d <= 1:
            it = next((i for i in game.map.items_at(x, y)
                       if i.functional and (i.t.tool == "ration" or (i.t.tool == "canteen" and i.uses > 0))), None)
            if it is not None:
                return A.pickup(game, a, it, x, y)
            return None
        return _go(game, a, x, y)
    return None


def _low_ammo(a) -> bool:
    w = a.weapon
    if w is None or w.t.kind != "gun" or not getattr(w.t, "mag", 0):
        return False
    return a.ammo_count(w) < max(3, w.t.mag // 2)


def _ammo_spot(game, a):
    """A crate or a stack within reach (the ground is only read again every half minute)."""
    from . import tiles as T
    m = game.map
    c = a.ai.get("ammo_spot")
    if c is not None and c[0] == id(m) and game.turn - c[1] < 30 and _dist(a, c[2], c[3]) <= 3:
        return c[4]
    spot = None
    for (x, y), items in getattr(m, "items", {}).items():
        if abs(x - a.x) > 24 or abs(y - a.y) > 24:
            continue
        if any(i.functional and i.tid == "ammo_crate" for i in items):
            spot = (x, y)
            break
    if spot is None:
        import numpy as np
        x0, y0 = max(0, a.x - 24), max(0, a.y - 24)
        hits = np.argwhere(m.t[x0:a.x + 25, y0:a.y + 25] == T.ID["ammo_stack"]) if "ammo_stack" in T.ID else ()
        best = None
        for hx, hy in hits:
            x, y = int(hx) + x0, int(hy) + y0
            d = abs(x - a.x) + abs(y - a.y)
            if best is None or d < best[0]:
                best = (d, x, y)
        if best is not None:
            spot = best[1:]
    a.ai["ammo_spot"] = (id(m), game.turn, a.x, a.y, spot)
    return spot


def _may_sleep(game, a, sq) -> bool:
    """Somebody has to be awake.  A leader sleeps only behind a posted sentry; a man only if the section has
    a sentry out or two others with their eyes open."""
    if sq is None or len(sq.members) <= 1:
        return True
    up = 0
    for o in sq.members:
        if o is a or not o.active or o.downed or o.ai.get("sleeping") is not None:
            continue
        if sentry(game, o):
            return True
        up += 1
    return up >= 2 and sq.leader is not a


def act(game, a, vis, sq, near_enemy=999, tell=None):
    """A few seconds of looking after himself: the cost of what he did, or None (nothing wanted, or not now).

    `tell(kind, text, target)` is how a watched man says what he is at (jobs.card); nobody else says anything."""
    if a.vehicle is not None or a.downed or not quiet(game, a, vis, sq):
        return None
    ai = a.ai
    if ai.get("need_next", 0) > game.turn and not ai.get("need_on") and not ai.get("ammo_on"):
        return None                               # (he looked a moment ago, and there was nothing for it)
    n = of(a)
    b = a.body
    from . import actions as A
    # water, then food, out of his own kit - where he stands (a sentry too)
    if n["thirst"] > ACT:
        it = a.find(lambda i: i.t.tool == "canteen" and i.functional and i.uses > 0)
        if it is not None:
            if tell:
                tell("drink", "Drinking")
            if not a.is_player:
                tally(game, "drinks")
            return A.drink(game, a, it) or 150
    if n["hunger"] > ACT:
        it = a.find(lambda i: i.t.tool == "ration" and i.functional)
        if it is not None:
            if sq is not None and sq.leader is a:
                c = _feed_men_first(game, a, sq, it, n)
                if c:
                    return c
            if tell:
                tell("eat", "Eating a ration")
            return _eat(game, a, it, n)
    off = free(game, a, sq)
    if max(n["hunger"], n["thirst"]) > WANT and not sentry(game, a):
        c = _provisions(game, a, sq, n, off, tell)
        ai["need_on"] = bool(c)                   # (on his way: keep at it; nothing found: not again for a bit)
        if c:
            return c
    elif ai.get("need_on"):
        ai["need_on"] = False
    # a dressing on his own wound
    if b.wounds and any(not w.bandaged and not w.tourniquet and w.bleed > 0.2 for w in b.wounds):
        if a.medical("pressure") or a.medical("bandage") or a.medical("tourniquet"):
            if tell:
                tell("self", "Dressing your own wound")
            c = A.treat(game, a, a)
            if c:
                if not a.is_player:
                    tally(game, "dressings")
                return c
    # sleep: at night, or when he's falling down - in cover, off duty, and with somebody awake
    if off and a.fatigue > 55 and near_enemy > 45 and ai.get("sleeping") is None:
        from . import sleep as SL
        if game.is_night() or a.fatigue > 85 or SL.debt(a) > 60:
            from . import tiles as T
            m = game.map
            bed = T.DEFS[int(m.t[a.x, a.y])].key in ("bed", "hospital_bed")
            if (bed or m.pos_cover[a.x, a.y] >= 20 or a.has_tool("blanket")) and _may_sleep(game, a, sq) and \
                    SL.can(game, a)[0]:
                if tell:
                    tell("sleep", "Getting his head down" if game.is_night() else "Sleeping where he stands")
                if SL.begin(game, a):
                    from . import speechdir
                    speechdir.bedtime(game, a, sq)        # ("Get your head down.")
                    if not a.is_player:
                        tally(game, "sleeps_unbidden")    # (of the "sleeps": the ones no sergeant ordered)
                    return 100
    # rest: flat, out of the sights, when he's dead on his feet and nobody needs him on them
    if (off or a.fatigue > 92) and a.fatigue > 82 and near_enemy > 40:   # (past ninety he drops where he is)
        a.stance = 2
        a.fatigue = max(0.0, a.fatigue - 0.12)
        a.stamina = min(100.0, a.stamina + 0.4)
        if tell:
            tell("rest", "Resting - dead on your feet")
        return 300
    # ammunition: the stack beside him at any quiet moment; a walk to it only off duty
    if near_enemy > 20 and not sentry(game, a) and _low_ammo(a):
        spot = _ammo_spot(game, a)
        c = None
        if spot is not None and (off or _dist(a, *spot) <= 1):
            if tell:
                tell("ammo", "Topping up your pouches", spot)
            if _dist(a, *spot) <= 1:
                c = A.resupply(game, a)
                if not c or c <= 100:             # (nothing there for him: don't stand at the stack asking)
                    ai["ammo_spot"] = (id(game.map), game.turn + 270, a.x, a.y, None)
                    c = None
            else:
                c = _go(game, a, *spot)
        ai["ammo_on"] = bool(c)
        if c:
            return c
    elif ai.get("ammo_on"):
        ai["ammo_on"] = False
    # nothing he can do about it now: don't go through it all again for a while
    ai["need_next"] = game.turn + (10 if a.is_player else 20 + a.id % 20)
    if max(n["hunger"], n["thirst"]) <= WANT and a.fatigue <= 55 and ai.get("sleep_debt", 0.0) <= 60:
        ai.pop("want", None)
    return None
