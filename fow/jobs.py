"""The trade.

Autopilot (A) hands your soldier to his training, and his training is his job.  A medic doesn't stand in the
line waiting to be told: he listens for the shouting, works through the casualties worst-first, and carries
the ones who can't walk back to the aid post.  An engineer goes at the wire.  The motor sergeant goes to the
tank with the thrown track.  A radioman keeps with the commander and the set.  A gunner gets on his gun.

It is the same AI every man on the field runs, and the same actions, pathing and costs; this only chooses
what a good man in that trade would do with his next few seconds, and says so in the panel so you can watch
the job being done and take it back.

The order of things, each second: what he must do to stay alive is the ordinary soldier AI's and comes
before any of this; then the lull after a fight, his own needs (needs.py: the same loop every man runs), an
order with his name on it (duty.py: done, not just walked to), an order with a place of its own, his trade,
and last his section - which the squad AI moves and fights, with him in it.  Nothing here marches him at an
objective on his own: that is the section's business, and it goes by bounds.
"""
from __future__ import annotations

import math

CARD = "player_job"

# what a corporal would say he's doing it for
NARRATE = {
    "triage": "picks the worst case he can reach first and keeps his head down on the way",
    "treat": "works from the side the fire is coming from",
    "evac": "keeps the casualty's head below the parapet and takes the shortest way back",
    "sweep": "works forward by bounds, watching the hedge line",
    "supply": "fills his pouches before the next one, not after",
    "wire": "gets low and cuts from the side",
    "charge": "goes in with the fuse already broken",
    "fix": "looks at the job before he puts his hands in it",
    "report": "goes to the leader rather than guessing",
    "eat": "eats while he can",
    "drink": "fills his canteen and drinks",
    "sleep": "sleeps with his boots on and his rifle under the edge of the blanket",
    "rest": "gets flat and rests his legs",
    "self": "dresses it himself rather than wait for a medic",
    "ammo": "tops up from the stack, keeping low",
    "orders": "moves on his orders without being chivvied",
    "task": "does what he was told, and is seen doing it",
    "post": "goes back to the aid station where he's wanted",
    "operate": "works down the table, worst first",
    "mount": "gets back to the machine before it goes on without him",
    "aid": "takes himself back while he can still walk",
}
# what he is at from second to second isn't news: it's on the panel, not in the log
SILENT = frozenset(("fight", "march", "hold", "lead", "crew", "down", "out", "alone", "lull", "ride"))


def _about(a, text):
    from .women import about
    return about(a, text)


def card(game, kind, text, target=None, why="") -> None:
    """Put the current job on the panel, and say so once when it changes."""
    old = game.__dict__.get(CARD) or {}
    new = dict(kind=kind, text=text, target=target, why=why, at=game.turn,
               since=game.turn if old.get("kind") != kind else old.get("since", game.turn))
    game.__dict__[CARD] = new
    if old.get("kind") != kind or old.get("text") != text:
        if kind not in SILENT:
            said = game.__dict__.setdefault("_job_said", {})
            if said.get("text") == text and game.turn - said.get("turn", -999) < 60:
                return                            # (back at the same job a moment later: he said so already)
            game.__dict__["_job_said"] = dict(text=text, turn=game.turn)
            prefs = game.__dict__.get("_prefs") or {}
            note = NARRATE.get(kind) if prefs.get("autopilot_narrate", True) else None
            game.msg(f"You get on with the job: {text[0].lower() + text[1:]}" +
                     (_about(game.player, f" - he {note}") if note else ""), "info")


def clear(game):
    game.__dict__.pop(CARD, None)
    game.__dict__.pop("_job_said", None)


def _dist(a, x, y) -> int:
    return max(abs(a.x - x), abs(a.y - y))


def _go(game, a, x, y, margin=14, stance=None):
    from .ai import path_step, fix_stance
    c = path_step(game, a, x, y, margin=margin)
    if c and stance is not None:
        fix_stance(game, a, stance)
    return c


def _beside(game, a, v, stance=1):
    """A step toward the nearest free tile against a vehicle's hull."""
    cells = set(v.cells())
    spots = [(cx + dx, cy + dy) for cx, cy in cells for dx in (-1, 0, 1) for dy in (-1, 0, 1)
             if (cx + dx, cy + dy) not in cells and game.map.in_bounds(cx + dx, cy + dy)
             and game.map.walk[cx + dx, cy + dy] and (cx + dx, cy + dy) not in game.vehicle_at]
    if not spots:
        return None
    return _go(game, a, *min(spots, key=lambda q: _dist(a, q[0], q[1])), stance=stance)


def _needs(a):
    from .needs import of
    return of(a)


def _low_ammo(a) -> bool:
    from .needs import _low_ammo as low
    return low(a)


def _sup(game, a, radius=25):
    """The nearest man it's proper to ask for orders (a leader, not a private)."""
    best = None
    for o in game.near(a.x, a.y, radius, a.side):
        if o is a or not o.active or o.downed or o.rank < a.rank + 1:
            continue
        d = _dist(a, o.x, o.y)
        if d > 1 and (best is None or d < best[0]):
            if o.rank >= 4 or o.role in ("squad_leader", "platoon_sergeant", "officer", "first_sergeant"):
                best = (d, o)
    return None if best is None else best[1]


def _survival(game, a, vis, near_enemy):
    """Eat, drink, dress a wound, rest, top up the pouches - what a man does without being told.

    These come before the trade: nobody goes on a casualty sweep for a medic with an empty canteen and a
    head full of static.  It is needs.act, the loop every soldier on the field runs; here it also puts what
    he is doing on the panel."""
    from .needs import act as needs_act
    return needs_act(game, a, vis, a.squad, near_enemy,
                     tell=lambda kind, text, target=None: card(game, kind, _about(a, text), target))


def _medical_low(a) -> bool:
    return a.medical("bandage") is None and a.medical("pressure") is None and a.medical("tourniquet") is None \
        and a.medical("kit") is None


def _draw_supplies(game, a) -> bool:
    """At the aid post, fill the pouches out of the stores (a real draw, off the sector's medical stock)."""
    from .sustain import stores, take
    from .medical import at_aid_post
    if not at_aid_post(game, a):
        return False
    sec = game.sector_for(a)
    if stores(sec, a.side)["medical"] < 0.2:
        return False
    got = 0
    for _ in range(4):
        if not _medical_low(a) and got >= 3:
            break
        if stores(sec, a.side)["medical"] < 0.2:
            break
        from .entities import Item
        it = Item("bandage")
        if a.add_item(it) is None:
            break
        take(sec, a.side, "medical", 0.2)
        got += 1
    if got:
        game.msg(f"You draw {got} field dressing{'s' if got != 1 else ''} at the aid post.", "good")
    return bool(got)


def _loose_medical(game, a, radius=22):
    """Field dressings off the dead and the ground, when the pouches are empty."""
    best = None
    m = game.map
    for (x, y), items in list(getattr(m, "items", {}).items()):
        if abs(x - a.x) > radius or abs(y - a.y) > radius:
            continue
        for it in items:
            if it.t.kind == "medical" or it.t.tool in ("kit", "antiseptic"):
                d = math.hypot(x - a.x, y - a.y)
                if best is None or d < best[0]:
                    best = (d, x, y)
                break
    return best


def _credit(game, kind, who):
    d = getattr(game, "duty", None)
    if d is not None and who is not None and not who.is_player:
        d.good_deed(game, kind, who)


# ============================================================================ the jobs
def _medic(game, a, vis, sq, near_enemy):
    from . import medical as MED
    from . import ai

    if a.carrying is not None:
        c = a.carrying
        post = MED.nearest_aid(game, a)
        word = "an aid post" if post is None else "the aid post"
        card(game, "evac", f"Carrying {game.name_of(c) if c.is_player is False else 'you'} to {word}",
             post and post[:2])
        cost = ai.evacuate_act(game, a, vis)
        if a.carrying is None and c.alive:
            _credit(game, "rescue", c)            # (brought in: the same line in the book as doing it by hand)
        return cost

    if _medical_low(a):
        if MED.at_aid_post(game, a):
            card(game, "supply", "Drawing dressings at the aid post")
            if _draw_supplies(game, a):
                return 220
        loose = _loose_medical(game, a) if not vis else None
        if loose is not None:
            _, x, y = loose
            card(game, "supply", "Getting dressings off the ground", (x, y))
            if _dist(a, x, y) <= 1:
                it = next((i for i in game.map.items_at(x, y)
                           if i.t.kind == "medical" or i.t.tool in ("kit", "antiseptic")), None)
            else:
                it = None
            if it is not None:
                from . import actions as A
                return A.pickup(game, a, it, x, y)
            c = _go(game, a, x, y)
            if c:
                return c

    # a casualty named by a call, or one you can see: the same triage every medic runs
    before = a.ai.get("patient")
    c = ai.medic_act(game, a, vis, near_enemy)
    if a.ai.get("patient") is not None and a.ai.get("patient") != before:
        o = next((q for q in game.near(a.x, a.y, 50, a.side) if q.id == a.ai.get("patient")), None)
        if o is not None:
            post = MED.nearest_aid(game, a)
            card(game, "triage", f"Going to {game.name_of(o)} - {MED.TRIAGE[MED.triage(o.body)]}",
                 (o.x, o.y), why="an aid post" if post else "")
    elif c:
        o = next((q for q in game.near(a.x, a.y, 4, a.side) if q.id == a.ai.get("patient")), None)
        card(game, "treat", f"Treating {game.name_of(o)}" if o is not None and o is not a else "Treating a casualty")
    if c:
        return c

    # nothing in sight: sweep toward the nearest wounded man you know of (the shouter, the last one seen)
    best = None
    for o in game.near(a.x, a.y, 70, a.side):
        if not o.alive or o.state != "ok" or o is a or o.vehicle is not None:
            continue
        if not o.downed and not MED.needs_care(o.body):
            continue
        if o.ai.get("at_aid") is not None or o.ai.get("carried_by") is not None:
            continue
        d = math.hypot(o.x - a.x, o.y - a.y)
        if d > 70:
            continue
        if best is None or d < best[0]:
            best = (d, o)
    # a casualty the player pencilled on the map: a stretcher-bearer works through those first, further off
    from . import marks as MK
    marked = None
    for x, y, mk in MK.on_map(game, a.side):
        if mk["kind"] != "casualty":
            continue
        for o in game.near(x, y, 3, a.side):
            if not o.alive or o.state != "ok" or o is a or o.vehicle is not None or o.ai.get("carried_by") is not None:
                continue
            if not o.downed and not MED.needs_care(o.body):
                continue
            d = math.hypot(o.x - a.x, o.y - a.y)
            if d <= 140 and (marked is None or d < marked[0]):
                marked = (d, o)
    if marked is not None:
        best = marked
    if best is not None:
        o = best[1]
        if _dist(a, o.x, o.y) > 1:
            card(game, "sweep", f"Sweeping for {game.name_of(o)}, down ahead", (o.x, o.y))
            c = _go(game, a, o.x, o.y, stance=1)
            if c:
                return c
    return None


def _engineer(game, a, vis, sq):
    from . import ai
    from . import tiles as T
    m = game.map
    if a.has_tool("wirecutters"):
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                x, y = a.x + dx, a.y + dy
                if m.in_bounds(x, y) and T.DEFS[int(m.t[x, y])].key == "wire":
                    card(game, "wire", "Cutting the wire", (x, y))
                    c = ai.engineer_act(game, a, vis, sq)
                    if c:
                        return c
    if a.find(lambda i: i.t.kind == "explosive") is not None:
        c = ai.engineer_act(game, a, vis, sq)
        if c:
            card(game, "charge", "Going in with a charge")
            return c
    # no target for a charge: wire in the section's way (an engineer on a held line leaves his own wire alone)
    if a.has_tool("wirecutters") and (sq is None or sq.order.kind in ("attack", "assault", "move", "flank")):
        for r in range(2, 12):
            ring = [(dx, dy) for dx in range(-r, r + 1) for dy in (-r, r)] + \
                   [(dx, dy) for dx in (-r, r) for dy in range(-r + 1, r)]
            for dx, dy in ring:
                x, y = a.x + dx, a.y + dy
                if m.in_bounds(x, y) and T.DEFS[int(m.t[x, y])].key == "wire":
                    c = _go(game, a, x, y, stance=1)
                    if c:
                        card(game, "wire", "Going to the wire", (x, y))
                        return c
                    break
    if sq is not None and sq.rep.get("construction"):
        from .fieldworks import act as build_act
        c = build_act(game, a, vis)
        if c:
            card(game, "works", "Working on the position")
            return c
    return None


def _fitter(game, a, vis):
    from . import maintenance as MT
    best = None
    for v in game.vehicles:
        if v.side != a.side or v.dead or v.abandoned or not MT.repairs(v) and not MT.shells_short(v):
            continue
        d = v.near(a.x, a.y)
        if d > 40:
            continue
        need = len(MT.repairs(v)) * 10 + (MT.shells_short(v) / 20)
        if best is None or need / (1 + d * 0.1) > best[0]:
            best = (need / (1 + d * 0.1), v)
    if best is None:
        a.ai.pop("helping", None)
        return None
    v = best[1]
    jobs = MT.repairs(v)
    if v.near(a.x, a.y) <= 1:
        a.ai["helping"] = v.id
        left = MT.work_left(v)
        if left is not None and left[2] == "parts":
            card(game, "fix", f"The {v.vt.name}: {MT.REPAIR_WORD[left[0]]} is stripped and waiting on spare parts "
                              f"- the truck is sent for")
        elif not MT.quiet(game, v):
            card(game, "fix", f"By the {v.vt.name}: nobody works on her while she's being shot at")
        else:
            card(game, "fix", f"Working on the {v.vt.name}" + (f" - {MT.REPAIR_WORD[jobs[0]]}" if jobs else " - rounds") +
                 (f", about {left[1]} min more" if left and left[1] else ""))
        return 100
    a.ai.pop("helping", None)
    card(game, "fix", f"Going to the {v.vt.name}", (v.x, v.y))
    return _beside(game, a, v)


def _crew(game, a):
    """On foot between machines: get back to your own tank."""
    best = None
    for v in game.vehicles:
        if v.side != a.side or v.dead or v.abandoned or v.burning:
            continue
        if v.crew >= v.vt.crew and len(v.passengers) >= v.vt.seats:
            continue                             # (every seat taken: the crew never outnumbers its seats)
        d = v.near(a.x, a.y)
        if d > 30:
            continue
        if best is None or d < best[0]:
            best = (d, v)
    if best is None:
        return None
    v = best[1]
    if v.near(a.x, a.y) <= 1:
        from . import actions as A
        c = A.enter_vehicle(game, a, v)
        if c:
            from .succession import keep
            keep(game)                           # (autopilot: the crew keeps the machine, you keep watching)
            card(game, "mount", f"Climbing into the {v.vt.name}")
        return c
    card(game, "mount", f"Going back to the {v.vt.name}", (v.x, v.y))
    return _beside(game, a, v, stance=None)


def _officer(game, a, vis, sq):
    from . import ai
    c = ai.officer_act(game, a, vis, sq)
    if c:
        card(game, "fire", "Calling for fire")
        return c
    if sq is not None and sq.leader is not None and sq.leader is not a and sq.leader.active and \
            a.role == "radioman" and not vis:
        if _dist(a, sq.leader.x, sq.leader.y) > 3:
            c = _go(game, a, sq.leader.x, sq.leader.y, stance=1)
            if c:
                card(game, "lead", "Keeping the set with the commander", (sq.leader.x, sq.leader.y))
                return c
    return None


def _surgeon(game, a, vis):
    from . import medical as MED
    from . import ai
    if not MED.at_aid_post(game, a):
        post = MED.nearest_aid(game, a)
        if post is not None:
            card(game, "post", "Getting back to the aid station", post[:2])
            return _go(game, a, post[0], post[1])
        return None
    card(game, "operate", "At the aid station")
    return ai.surgeon_act(game, a, vis)


ROLE_JOBS = {
    "medic": _medic,
    "surgeon": lambda g, a, v, s, n: _surgeon(g, a, v),
    "engineer": lambda g, a, v, s, n: _engineer(g, a, v, s),
    "seabee": lambda g, a, v, s, n: _engineer(g, a, v, s),
    "motor_sergeant": lambda g, a, v, s, n: _fitter(g, a, v),
    "tank_crew": lambda g, a, v, s, n: None if a.vehicle is not None else _crew(g, a),
    "officer": lambda g, a, v, s, n: _officer(g, a, v, s),
    "squad_leader": lambda g, a, v, s, n: _officer(g, a, v, s),
    "platoon_sergeant": lambda g, a, v, s, n: _officer(g, a, v, s),
    "first_sergeant": lambda g, a, v, s, n: _officer(g, a, v, s),
    "sergeant_major": lambda g, a, v, s, n: _officer(g, a, v, s),
    "radioman": lambda g, a, v, s, n: _officer(g, a, v, s),
}


# orders that end in something only you can do (a talk, a form, a choice): he walks there and hands you back
YOURS = frozenset(("personnel", "intelligence", "service", "base", "liberty", "awol"))


class _Hands:
    """The little of the interface the gun drill asks for (fires.fire_player_round wants only the game)."""
    def __init__(self, game):
        self.game = game


def _chosen(game):
    """(the order the book has active, did you pick it yourself) - what the arrow and Enter point at."""
    from .orders import active
    o = active(game)
    return o, o is not None and game.__dict__.get("order_focus") == o["key"]


def _fire_mission(game, a, o):
    """The battery's fire mission, your share of it: lay on the numbers and fire, round after round."""
    sup = getattr(game, "support", None)
    if sup is None or game.map is None or (o is not None and o["key"] != "fire" and
                                           game.__dict__.get("order_focus") == o["key"]):
        return None                              # (you chose another order in the book: that one first)
    f = sup.fires
    pm = f.player_mission(game)
    if pm is None:
        return None
    a.ai["mission_fired"] = game.turn
    c = f.fire_player_round(_Hands(game))
    left = pm[1].get("player_left", 0)
    if c:
        card(game, "fire", ("Dropping bombs down the tube" if pm[0].kind == "mortar" else "Serving the gun") +
             f" on the fire mission - {left} more to go" if left > 0 else "Fire mission: rounds complete")
    return c


def service_vehicle(game, a):
    """The vehicle his repair order is about (service.py), if it's still there to be repaired."""
    t = a.ai.get("service_order")
    if not t or t.get("kind") != "repair":
        return None
    return next((v for v in game.vehicles if v.id == t.get("vehicle") and not v.dead), None)


def _repair_words(game, v):
    """What is being done about what's wrong with her, in a line for the panel - or None if nothing is wrong.

    The work itself is maintenance.py's, the same for every hull on the field: the crew (he is one of them)
    put a track back where she stands when it's quiet; the rest wants the fitters, who are driven to or
    sent for."""
    from . import maintenance as MT
    todo = MT.repairs(v)
    hull = v.hp < v.vt.hp
    if not todo and not hull:
        return None
    word = MT.REPAIR_WORD[todo[0]] if todo else "the hull"
    if not MT.quiet(game, v):
        return f"{word[0].upper() + word[1:]} wants seeing to, but nobody climbs out while she's being shot at"
    if MT.at_motor_pool(game, v):
        left = MT.work_left(v)
        mins = f" - about {left[1]} min" if left and left[1] else ""
        if left and left[2] == "parts":
            return f"In the motor pool: {word} is waiting on spare parts"
        return f"In the motor pool: the fitters have {word}{mins}"
    left = MT.work_left(v)
    fitters = MT.fitters_near(game, v)
    if fitters and todo and MT.JOBS[todo[0]][2] and left is not None and left[2] == "":
        return f"The fitters are on {word} - about {left[1]} min more"
    if v.ai.get("to_repair") is not None and v.mobile:
        return f"Taking her back to the workshop for {word}"
    if left is not None and left[2] == "parts":
        return f"The work on {word} is done and waiting for spare parts to come up"
    skilled = bool(todo) and MT.JOBS[todo[0]][2]
    if (skilled or not todo) and not MT.fitters_near(game, v):
        coming = any(t.side == v.side and not t.dead and t.ai.get("supply_run") and not t.ai["supply_run"].get("going")
                     for t in game.vehicles)
        if not v.mobile or not todo:
            return f"{word[0].upper() + word[1:]} needs the fitters: " + \
                ("their truck is on its way up" if coming else "sent for, and waiting where she stands")
        return f"{word[0].upper() + word[1:]} needs the fitters" + (": their truck is on its way up" if coming else
                                                                  " - no workshop on this ground; they're sent for")
    if left is not None and left[1]:
        return f"Out with the crew on {word} - about {left[1]} min more"
    return f"Out with the crew on {word}"


def _machine(game, a, v, where):
    """In his seat on autopilot: the gun served on a fire mission, and what the crew is doing about damage.
    (Where she goes is the vehicle AI's: maintenance._seek_repair takes her to the workshop his orders name.)"""
    o, _ = _chosen(game)
    try:
        if _fire_mission(game, a, o):
            return
    except Exception:
        import os
        if os.environ.get("FOW_DEBUG"):
            raise
    words = _repair_words(game, v)
    if words is not None:
        return card(game, "fix", f"{where} of the {v.vt.name}: {words[0].lower() + words[1:]}", (v.x, v.y))
    card(game, "crew", f"{where} of the {v.vt.name}: the crew fights it", (v.x, v.y))


def _own_vehicle(game, a, v, vis, near_enemy):
    """On foot, with his vehicle's repair the order in hand: back to her; a hand on the track if that's the
    job and it's quiet; otherwise into his seat, and she is taken where she can be mended."""
    from . import maintenance as MT
    from . import actions as A
    if v.abandoned and v.crew <= 0 and v.side != a.side:
        return None
    todo = MT.repairs(v)
    word = MT.REPAIR_WORD[todo[0]] if todo else "the hull"
    if v.near(a.x, a.y) > 1:
        a.ai.pop("helping", None)
        c = _beside(game, a, v, stance=None)
        if c:
            card(game, "fix", f"Going back to the {v.vt.name}: {word}", (v.x, v.y))
        return c
    hands_on = bool(todo) and (not MT.JOBS[todo[0]][2] or MT.fitters_near(game, v)) and MT.quiet(game, v)
    if hands_on:
        a.ai["helping"] = v.id
        left = MT.work_left(v)
        card(game, "fix", f"Working on {word} of the {v.vt.name}" +
             (f" - about {left[1]} min more" if left and left[1] else ""), (v.x, v.y))
        return 100
    a.ai.pop("helping", None)
    c = A.enter_vehicle(game, a, v)
    if c:
        from .succession import keep
        keep(game)
        card(game, "mount", f"Climbing back into the {v.vt.name}")
    return c


# ============================================================================ an order with his name on it
TASK_WORD = {"help": "Seeing to {who}", "ammo": "Taking ammunition to {who}", "gun": "Getting on the gun",
             "down": "Getting down", "come": "Going to {who}", "fire": "Firing where {he} pointed",
             "dig": "Digging in", "runner": "Running a message to {who}", "fetch": "Fetching ammunition",
             "scout": "Having a look over the hedge", "track": "Helping with the track",
             "shells": "Carrying shells to the tank", "escort": "Walking the prisoners back",
             "evac": "Bringing {who} in", "restock": "Drawing dressings", "wire": "Cutting the wire",
             "charge": "Placing a charge", "recover": "Putting the vehicle right",
             "relay": "Carrying the message across", "rally": "Steadying {who}"}


WAITS = frozenset(("dig", "runner", "fetch", "scout", "track", "shells", "recover", "escort", "restock", "relay"))


def _current_task(game):
    """The superior's task to be at now: the one the book has active, else the nearest deadline not set
    aside for something senior."""
    d = getattr(game, "duty", None)
    if d is None or not d._tasks():
        return None
    from .orders import book
    live = [o for o in book(game) if o.get("task") is not None and not o.get("deferred")]
    if not live:
        return None
    o = next((o for o in live if o.get("active")), None) or min(live, key=lambda o: o.get("due") or 10 ** 12)
    return o["task"]


def _shells(game, a, v):
    """A crate off the truck and up into the tank (maintenance.take_crate and hand_up, without the hands)."""
    from . import maintenance as MT
    hands = a.invent.hands
    crate = hands if hands is not None and hands.tid == "shell_crate" else \
        next((i for i in a.inv if i.tid == "shell_crate"), None)
    if crate is not None:
        if v.near(a.x, a.y) > 1:
            return _beside(game, a, v)
        have = int((crate.data or {}).get("rounds", MT.CRATE_ROUNDS))
        n = min(MT.shells_short(v), have)
        if n <= 0:
            return 100
        MT._load_rounds(v, n)
        rem = have - n
        if rem > 0:
            crate.data = dict(crate.data or {}, rounds=rem)
        elif a.invent.hands is crate:
            a.invent.hands = None
        else:
            a.remove_item(crate)
        v.ai["handed_by_player"] = v.ai.get("handed_by_player", 0) + n
        game.msg(f"You pass {n} rounds up to the loader, one at a time.", "good")
        return int(n * MT.STOW_TIME * 1.5 * 100)
    trucks = [tr for tr in game.vehicles if tr.side == a.side and MT.is_supply_truck(tr)]
    if not trucks or a.invent.hands is not None:
        return None
    tr = min(trucks, key=lambda tr: tr.near(a.x, a.y))
    if tr.near(a.x, a.y) > 1:
        return _beside(game, a, tr)
    from .entities import Item
    take = min(MT.CRATE_ROUNDS, int(tr.ai.get("cargo", 0)))
    if take <= 0:
        return None
    it = Item("shell_crate")
    it.data = dict(rounds=take)
    it.where = "carried"
    a.invent.hands = it
    tr.ai["cargo"] = max(0, tr.ai["cargo"] - take)
    game.msg(f"The driver swings a crate of {take} shells down into your arms. It's heavy.", "info")
    return 300


def _task(game, a, vis, sq, near_enemy):
    """Carry out a superior's order - the action itself, as Enter and your own hands would do it.

    None means there's nothing to be done about it this second (he's fighting, or it can't be done): the
    deadline is the superior's to keep, and duty.py keeps it the same for a man on his training as for you."""
    t = _current_task(game)
    if t is None:
        return None
    c = _do_task(game, a, vis, sq, near_enemy, t)
    if c:
        d = game.duty
        tgt = t.get("target")
        who = d._actor(game, tgt) if isinstance(tgt, int) else None
        where = (who.x, who.y) if who is not None else (tuple(tgt[:2]) if isinstance(tgt, (tuple, list)) else None)
        card(game, "task", TASK_WORD.get(t["kind"], _about(game.player, "Doing what he was told")).format(
            who=game.name_of(who) if who is not None else "him", he=getattr(d._actor(game, t["by"]), "he", "he")), where)
    return c


def _do_task(game, a, vis, sq, near_enemy, t):
    from . import actions as A
    from . import ai
    d = game.duty
    k = t["kind"]
    tgt = t.get("target")
    who = d._actor(game, tgt) if isinstance(tgt, int) else None
    by = d._actor(game, t["by"])
    pt = tuple(tgt[:2]) if isinstance(tgt, (tuple, list)) else None
    if k != "down":
        if a.suppression > 45 or (vis and near_enemy <= 8):
            return None                          # (pinned, or they're on top of him: he fights)
        # under fire the deadline waits (orders.compliance_pause), and so does anything that can: nobody
        # runs a message or goes for a gun lying in the open through it.  The wounded, the dry gunner, the
        # wire and "fire there!" are the fight itself.
        hot = a.suppression > 8 or game.turn - a.hit_turn < 30
        if (hot and k in WAITS | {"gun"}) or (vis and k in WAITS):
            return None
    name = game.name_of(who) if who is not None else "him"
    where = (who.x, who.y) if who is not None else pt
    if k == "down":
        if a.stance != 2:
            return ai.fix_stance(game, a, 2) or 100
        return None
    if k == "help" and who is not None:
        if _dist(a, who.x, who.y) > 1:
            return _go(game, a, who.x, who.y, stance=1)
        from . import medical as MED
        c = MED.first_aid(game, a, who) or A.treat(game, a, who)
        if c:
            _credit(game, "patched", who)
            return c
        t["tried"] = True                        # (nothing he carries will hold it: he tried)
        return None
    if k == "ammo" and who is not None:
        if _dist(a, who.x, who.y) > 2:
            return _go(game, a, who.x, who.y, stance=1)
        from .ammo import hand_over
        n = hand_over(game, a, who, who.weapon)
        if n:
            game.msg(f"You pass {name} {n} lot{'s' if n != 1 else ''} of ammunition.", "good")
            return 120
        t["given"] = True                        # (nothing that fits his gun any more: he's told so)
        return 100
    if k == "gun" and pt is not None:
        it = t.get("item")
        if it is not None and it in a.inv:
            return A.wield(game, a, it) or 100
        if _dist(a, *pt) > 1:
            return _go(game, a, *pt)
        if it is not None and it in game.map.items_at(*pt):
            return A.pickup(game, a, it, pt[0], pt[1])
        return None
    if k == "come" and who is not None:
        if _dist(a, who.x, who.y) > 3:
            return _go(game, a, who.x, who.y)
        return None
    if k == "fire" and pt is not None:
        w = a.weapon
        if w is None or w.t.kind != "gun":
            return None
        if w.loaded <= 0:
            return A.reload(game, a)
        ai.fix_stance(game, a, ai.want_stance(game, a, True, False, False))
        return ai.safe_fire(game, a, pt[0], pt[1], None, area=True)
    if k == "dig":
        spot = pt or a.pos
        if _dist(a, *spot) > 0:
            c = _go(game, a, *spot)
            if c:
                return c
        if a.has_tool("shovel") is None:
            return None
        return A.dig(game, a)
    if k == "runner" and who is not None:
        if _dist(a, who.x, who.y) > 1:
            return _go(game, a, who.x, who.y)
        return 100
    if k == "fetch" and pt is not None:
        if a.ai.get("resupplied_turn", -1) >= t["issued"]:
            if by is not None and _dist(a, by.x, by.y) > 4:
                return _go(game, a, by.x, by.y)
            return None
        if _dist(a, *pt) > 1:
            return _go(game, a, *pt)
        c = A.resupply(game, a)
        if a.ai.get("resupplied_turn", -1) < t["issued"]:
            a.ai["resupplied_turn"] = game.turn  # (pouches already full: what he carries is what he brings)
        return c or 100
    if k == "scout" and pt is not None:
        if t.get("leg") == "out":
            return _go(game, a, *pt, stance=1)
        if by is not None and _dist(a, by.x, by.y) > 3:
            return _go(game, a, by.x, by.y)
        return None
    if k in ("track", "shells", "recover"):
        v = next((v for v in game.vehicles if v.id == t.get("vid")), None)
        if v is None or v.dead:
            return None
        if k == "shells":
            return _shells(game, a, v)
        if v.near(a.x, a.y) > 1:
            a.ai.pop("helping", None)
            return _beside(game, a, v)
        a.ai["helping"] = v.id
        return 100
    if k == "escort":
        from .prisoners import prisoners_of
        edge = game.home_edge(a.side)
        if prisoners_of(game, a) and edge:
            x, y = game._edge_exit_point(edge, (a.x, a.y), 6)
            if _dist(a, x, y) > 2:
                return _go(game, a, x, y)
        return None
    if k == "evac" and who is not None:
        if a.carrying is not None:
            return ai.evacuate_act(game, a, vis)
        if _dist(a, who.x, who.y) > 1:
            return _go(game, a, who.x, who.y, stance=1)
        c = A.pick_up(game, a, who)
        if not c:
            t["tried"] = True
        return c
    if k == "restock" and pt is not None:
        from .medical import at_aid_post
        if not at_aid_post(game, a):
            return _go(game, a, *pt)
        return 220 if _draw_supplies(game, a) else None
    if k == "wire" and pt is not None:
        if _dist(a, *pt) > 1:
            return _go(game, a, *pt, stance=1)
        from . import tiles as T
        m = game.map
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                wx, wy = pt[0] + dx, pt[1] + dy
                if m.in_bounds(wx, wy) and T.DEFS[int(m.t[wx, wy])].key == "wire" and _dist(a, wx, wy) <= 1:
                    c = A.cut_wire(game, a, wx, wy)
                    if c:
                        return c
        return ai.engineer_act(game, a, vis, sq)
    if k == "charge":
        ch = next((i for i in a.inv if i.functional and i.t.kind == "explosive" and i.t.charge != "mine"), None)
        if ch is not None and pt is not None:
            if _dist(a, *pt) > 1:
                return _go(game, a, *pt, stance=1)
            c = A.place_charge(game, a, ch, pt[0], pt[1])
            if c:
                a.ai["last_charge"] = game.turn
                return c
        return ai.engineer_act(game, a, vis, sq)
    if k in ("relay", "rally"):
        if where is not None and _dist(a, *where) > 1:
            return _go(game, a, *where)
        if k == "rally" and who is not None and who.alive:
            who.suppression = max(0.0, who.suppression - 25.0)
            who.morale = min(100.0, who.morale + 18.0)
            a.say("Steady! On your feet — we're right here!", game.turn, 3)
            return 120
        return 100 if k == "rally" else None
    return None


# ============================================================================ what he is at, on the panel
def watch(game, a) -> None:
    """Before anything else each second (ai.soldier_act): keep what autopilot handed over handed over, and
    say what he is at when it isn't a job at all - in the turret, flat on his back, out cold."""
    from .succession import keep
    keep(game)
    v = a.vehicle
    if v is not None and a in v.crew_actors and (v.abandoned or v.crew <= 0) and not v.dead:
        # the rest of the crew are gone and she's been given up: he doesn't sit in her waiting to burn
        from . import actions as A
        if A.exit_vehicle(game, a):
            game.msg(f"You're the last {'one' if a.female else 'man'} in the {v.vt.name}. You get out.", "warn")
            v = None
    if v is not None:
        from . import crew as C
        if a in v.crew_actors:
            held = game.__dict__.get("autopilot")
            seat = held.get("veh") if isinstance(held, dict) else None
            where = C.name(v.vt, seat[1]) if seat and seat[0] == v.id and seat[1] else "Crew"
            _machine(game, a, v, where)
        else:
            card(game, "ride", f"Riding the {v.vt.name}", (v.x, v.y))
    elif not a.body.conscious:
        card(game, "out", "Out cold")
    elif a.downed:
        card(game, "down", "Down - doing what you can for yourself, and calling for a medic")
    elif a.ai.get("sleeping") is not None:
        card(game, "sleep", "Asleep")
    elif game.turn - (game.__dict__.get(CARD) or {}).get("at", -99) > 6:
        # something older than any job has had him for a few seconds (soldier_act never got as far as the
        # trade): say what, so the panel isn't showing the last thing he was doing before it
        m = game.map
        sq = a.squad
        if m.water[a.x, a.y] >= 2:
            card(game, "out", "In deep water - making for the shore")
        elif a.entangled:
            card(game, "out", "Caught on the wire")
        elif m.fire[a.x, a.y] > 0 or a.body.burning:
            card(game, "out", "Getting clear of the fire")
        elif a.ai.get("grapple") is not None:
            card(game, "fight", "Hand to hand")
        elif a.suppression > 60:
            card(game, "fight", "Pinned down")
        elif sq is not None and sq.state in ("rout", "retreat") or a.morale < 10:
            card(game, "march", "Falling back" if sq is None or game.turn - sq.last_contact < 60 else
                 "The section is broken - gone to ground with what's left of it")
        elif a.z:
            card(game, "march", "Inside - finding the stairs")
        elif sq is not None and sq.rep.get("construction"):
            card(game, "hold", "Working on the position")
        else:
            card(game, "fight", _about(a, "Seeing to himself and his weapon"))


def _section_card(game, a, vis, sq, near_enemy):
    """Nothing of his own to do: he is one of the section, and the squad AI has him."""
    if vis and near_enemy < 40:
        return card(game, "fight", "In the fight")
    if sq is None:
        return card(game, "alone", "On your own - looking for your people")
    lead = sq.leader is a
    chore = a.ai.get("chore")
    if chore is not None and chore[1] > game.turn:
        from .garrison import CHORE_WORD
        return card(game, "hold", _about(game.player,
                                         f"Holding the position - {CHORE_WORD.get(chore[0], 'standing to')}"))
    if sq.state in ("hold", "idle", "dig") or sq.arrived:
        return card(game, "hold", "Holding the position" + (" with your section" if lead else ""))
    if sq.state in ("retreat", "rout"):
        return card(game, "march", "Falling back with the section")
    from .ai import order_target
    what = (sq.order.describe(game) or "").strip().rstrip(".")
    what = what[0].lower() + what[1:] if what else "moving"
    card(game, "lead" if lead else "march", ("Leading the section: " if lead else "With the section: ") + what,
         order_target(game, sq))


def broken(game, a, vis, sq, near_enemy):
    """His section has broken and gone to ground, with nobody shooting at it now, and he has his own nerve
    still: a sergeant's order to him is still an order, and he still eats and sleeps (ai.soldier_act asks
    this before the rout takes him).  None: he goes where the rest of them go."""
    if not a.is_player or not game.__dict__.get("autopilot"):
        return None
    c = _task(game, a, vis, sq, near_enemy)
    if c:
        return c
    if game.turn - sq.last_contact > 60 if sq is not None else True:
        c = _survival(game, a, vis, near_enemy)
        if c:
            return c
        o, _ = _chosen(game)
        c = _own_order(game, a, vis, sq, near_enemy, o)
        if c:
            return c
        if a.role in ("motor_sergeant", "medic", "surgeon"):
            return ROLE_JOBS[a.role](game, a, vis, sq, near_enemy)   # (his trade doesn't stop for their nerves)
    return None


def _hand_back(game, sig, why):
    """An order has come to the part that is yours: say so, and don't walk him there again for the same one."""
    game.__dict__["_job_waits"] = sig
    from .succession import set_autopilot
    set_autopilot(game, False, why)
    return 100


def _medical_care(game, a, vis, near_enemy):
    """Autopilot self-care and seeking proper medical attention when badly wounded."""
    from . import actions as A, medical as MED, medevac as MV
    b = a.body
    # 1. Stop bleeding / dress / splint / morphine yourself first if carrying supplies
    if MED.can_help(game, a, a) and (b.bleed_rate() > 0.8 or near_enemy > 10 or a.downed):
        c = MED.first_aid(game, a, a) or A.treat(game, a, a)
        if c:
            card(game, "aid", "Treating your own wounds")
            return c
    # 2. Critically wounded or downed with a radio near: call stretcher-bearers automatically
    if (a.downed or MV.critical_wounds(game)) and MV.can_call(game)[0]:
        c = MV.request(game)
        if c:
            card(game, "aid", "Calling stretcher-bearers on the radio")
            return c
    if a.downed or a.ai.get("aid_wait", -1) > game.turn:
        return None
    # 3. Move to the nearest friendly medic or aid station
    pt = MV.care_target(game)
    if pt is None:
        return None
    if _dist(a, pt[0], pt[1]) > 1:
        c = _go(game, a, pt[0], pt[1], stance=1)
        if c:
            card(game, "aid", pt[2], pt[:2])
            return c
        return None
    # 4. Arrived beside a medic or at an aid station: receive treatment
    medics = [m for m in game.near(a.x, a.y, 2, a.side) if m is not a and m.active and not m.downed and
              m.role in ("medic", "surgeon") and MED.can_help(game, m, a)]
    if medics:
        c = MED.first_aid(game, medics[0], a)
        if c:
            card(game, "aid", f"Being treated by {medics[0].rank_short} {medics[0].last_name}")
            return c
    if MED.at_aid_post(game, a):
        card(game, "aid", "Resting at the aid station for treatment")
        return 100
    return None


def _enlist_act(game, a, ms):
    """Carry out every stage of the First Hour ('enlist') automatically under autopilot."""
    from . import actions as A
    stage = ms.get("stage")
    m = game.map
    if stage == "issue":
        # Pick up issued rifle/kit from the stores table and wield the rifle
        pts = [(xy, its) for xy, its in m.items.items() if its and max(abs(xy[0] - a.x), abs(xy[1] - a.y)) <= 20]
        if pts:
            xy, its = min(pts, key=lambda kv: abs(kv[0][0] - a.x) + abs(kv[0][1] - a.y))
            if (a.x, a.y) != xy:
                c = _go(game, a, xy[0], xy[1])
                if c:
                    card(game, "orders", "Drawing kit from the stores table", xy)
                    return c
            for it in list(its):
                c = A.pickup(game, a, it)
                if c:
                    if it.t.kind == "gun" and a.weapon is None:
                        A.wield(game, a, it)
                    card(game, "orders", f"Picking up {it.t.name}")
                    return c
        if a.weapon is None:
            gun = next((i for i in a.inv if i.t.kind == "gun" and i.functional), None)
            if gun is not None:
                return A.wield(game, a, gun) or 100
        card(game, "orders", "Signing for your kit at the stores table")
        return 100
    if stage == "range" and ms.get("board"):
        bx, by = ms["board"]
        w = a.weapon
        if w is None or w.t.kind != "gun":
            gun = next((i for i in a.inv if i.t.kind == "gun" and i.functional), None)
            if gun is not None:
                return A.wield(game, a, gun) or 100
            return None
        d = max(abs(a.x - bx), abs(a.y - by))
        if d > 10:
            c = _go(game, a, bx, by)
            if c:
                card(game, "orders", "Moving to the zeroing board", (bx, by))
                return c
        if w.loaded <= 0:
            c = A.reload(game, a)
            if c:
                return c
        card(game, "orders", "Zeroing rifle on the board", (bx, by))
        return A.fire(game, a, bx, by) or 100
    if stage == "report":
        nco = next((o for o in game.actors if o.id == ms.get("nco") and o.alive), None)
        if nco is not None and _dist(a, nco.x, nco.y) > 2:
            c = _go(game, a, nco.x, nco.y)
            if c:
                card(game, "orders", f"Reporting to {nco.rank_short} {nco.last_name}", (nco.x, nco.y))
                return c
        card(game, "orders", "Reporting to the sergeant")
        return 100
    if stage == "patrol" and ms.get("patrol"):
        px, py = ms["patrol"]
        if _dist(a, px, py) > 2:
            c = _go(game, a, px, py, stance=1)
            if c:
                card(game, "orders", "Walking the patrol line", (px, py))
                return c
        return 100
    return None


def _mission_act(game, a, vis, ms, nav, key, sig):
    """Carry out mission/field interactions on arrival (sabotage, steal, collect, edge travel, away)."""
    from . import actions as A
    kind, stage = ms.get("kind"), ms.get("stage")
    # Sector-edge travel (return/exfil/mission sector/field visit)
    edge = None
    if key == "field":
        edge = (game.__dict__.get("field_order") or {}).get("edge")
    elif nav is not None:
        lbl = str(nav[2])
        if lbl.startswith("Return toward"):
            edge = ms.get("home") or game.home_edge(a.side)
        elif lbl == "Return to the mission sector":
            from .base import _next_edge
            sector = ms.get("_start_sector", game.sector)
            edge = _next_edge(game, (sector.x, sector.y))
    if edge is not None and nav is not None and _dist(a, nav[0], nav[1]) <= 2:
        if hasattr(game, "travel"):
            try:
                game.travel(edge)
                return 100
            except Exception:
                pass
        return _hand_back(game, sig, f"At the sector edge ({nav[2]}): Enter to cross.")
    if kind == "agent" and stage == "away":
        brain = game.brains[a.side]
        from . import ai
        mp = brain.flee if brain.flee is not None else brain.home
        if mp is not None:
            st = ai.best_step(game, a, [(mp, 1.0)], exposure_w=2.5)
            c = ai.do_step(game, a, st)
            if c:
                card(game, "orders", "Breaking contact and relocating")
                return c
        return None
    if stage == "steal" and ms.get("doc"):
        m = game.map
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                nx, ny = a.x + dx, a.y + dy
                if not m.in_bounds(nx, ny):
                    continue
                for it in list(m.items_at(nx, ny)):
                    if it.tid == ms["doc"] or it.t.tool in ("document", "orders", "map"):
                        if (nx, ny) != (a.x, a.y):
                            return _go(game, a, nx, ny)
                        return A.pickup(game, a, it) or 100
    if stage in ("plant", "destroy") and nav is not None and _dist(a, nav[0], nav[1]) <= 2:
        ch = next((i for i in a.inv if i.functional and i.t.kind == "explosive" and i.t.charge != "mine"), None)
        if ch is not None:
            if _dist(a, nav[0], nav[1]) > 1:
                return _go(game, a, nav[0], nav[1], stance=1)
            c = A.place_charge(game, a, ch, nav[0], nav[1])
            if c:
                a.ai["last_charge"] = game.turn
                card(game, "orders", "Setting demolition charge", nav[:2])
                return c
    if stage == "collect" and ms.get("dz"):
        m = game.map
        for dx in range(-3, 4):
            for dy in range(-3, 4):
                nx, ny = a.x + dx, a.y + dy
                if m.in_bounds(nx, ny) and m.items_at(nx, ny):
                    if (nx, ny) != (a.x, a.y):
                        return _go(game, a, nx, ny)
                    return A.pickup(game, a, m.items_at(nx, ny)[0]) or 100
    if kind == "agent" and stage in ("dz", "send", "photo", "find") and nav is not None and _dist(a, nav[0], nav[1]) <= 2:
        return _hand_back(game, sig, f"Arrived at {nav[2]} — ready for your action.")
    return None


def _own_order(game, a, vis, sq, near_enemy, o):
    """The active order, when it has a place or a job of its own (not a superior's task, not the section's
    order): carried out as far as a man can without you, and handed back where it needs you."""
    if o is None or o.get("task") is not None:
        return None
    key = o["key"]
    if key == "medical":
        c = _medical_care(game, a, vis, near_enemy)
        if c:
            return c
    c = _fire_mission(game, a, o)                 # (a mortarman's share of the platoon's fire mission)
    if c:
        return c
    if key in ("squad", "command", "fire", "conduct", "medevac", "echelon:platoon", "echelon:company"):
        if key == "medevac" and not vis:
            card(game, "aid", "Waiting where you are for the stretcher party")
            return 100
        alone = sq is None or not any(m is not a and m.active for m in sq.members)
        if not (alone and key in ("squad", "command")):
            return None
    pressed = a.suppression > 20 or game.turn - a.hit_turn < 8 or (vis and near_enemy <= 25)
    if pressed:
        return None                               # (with the enemy on him he fights first)
    # First Hour ('enlist') runs seamlessly under autopilot
    ms = game.__dict__.get("mission") or {}
    if key == "mission" and ms.get("kind") == "enlist":
        c = _enlist_act(game, a, ms)
        if c:
            return c
    from .orders import navigation, execution_signature
    try:
        sig = execution_signature(game)
    except (AttributeError, KeyError, TypeError):
        sig = (key, o.get("issued"))              # (an order whose own record has gone: the key will do)
    waits = game.__dict__.get("_job_waits") == sig
    # ---- his vehicle's repair: back to her, a hand on the track, or into his seat and off to the workshop
    if key == "service" and (a.ai.get("service_order") or {}).get("kind") == "repair":
        v = service_vehicle(game, a)
        return _own_vehicle(game, a, v, vis, near_enemy) if v is not None else None
    # ---- the adjutant's guard & supply runs
    bo = game.__dict__.get("base_order") if key == "base" else None
    if bo and bo.get("kind") == "supply_run" and bo.get("stage") != "done" and a.vehicle is None:
        tr = next((v for v in game.vehicles if v.id == bo.get("truck") and not v.dead), None)
        if tr is not None:
            if tr.near(a.x, a.y) > 1:
                c = _beside(game, a, tr)
                if c:
                    card(game, "orders", f"Going to board {tr.vt.name}", (tr.x, tr.y))
                    return c
            from . import actions as A
            c = A.enter_vehicle(game, a, tr)
            if c:
                card(game, "orders", f"Boarding {tr.vt.name} for supply run")
                return c
    if bo and bo.get("kind") == "guard" and bo.get("stage") != "done" and \
            tuple(bo.get("sector") or ()) == (game.sector.x, game.sector.y):
        post = tuple(bo["post"])
        if _dist(a, *post) > 1:
            c = _go(game, a, *post)
            if c:
                card(game, "orders", "Going to your guard post", post)
                return c
        rest = max(0, (bo.get("start") or game.turn) + bo["secs"] - game.turn)
        card(game, "orders", f"Standing your guard - about {max(1, rest // 60)} minutes to go", post)
        return 100
    # ---- absent, or ashore: the man who can put it right, and then it's yours to say
    if key in ("liberty", "awol") and not waits:
        from . import base as BASE
        staff = BASE.staff_here(game, "port_officer") + ([] if key == "liberty" else BASE.staff_here(game, "adjutant"))
        if staff:
            who = min(staff, key=lambda q: _dist(a, q.x, q.y))
            if _dist(a, who.x, who.y) > 1:
                c = _go(game, a, who.x, who.y)
                if c:
                    card(game, "orders", f"Going to the {who.role_name.lower()}", (who.x, who.y))
                    return c
            return _hand_back(game, sig, f"You're in front of the {who.role_name.lower()}, and what you say to "
                                         f"{who.him} is yours to say.")
        return None
    nav = navigation(game)
    if waits and nav is not None and _dist(a, nav[0], nav[1]) > 4:
        game.__dict__.pop("_job_waits", None)
        waits = False
    if key in ("mission", "field") and not waits:
        if nav is not None and _dist(a, nav[0], nav[1]) > 2:
            c = _go(game, a, nav[0], nav[1])
            if c:
                card(game, "orders", f"Your orders: {nav[2]}", nav[:2])
                return c
            return None
        c = _mission_act(game, a, vis, ms, nav, key, sig)
        if c:
            return c
        return None
    if nav is None or waits:
        return None
    if _dist(a, nav[0], nav[1]) > 2:
        c = _go(game, a, nav[0], nav[1])
        if c:
            card(game, "orders", f"Your orders: {nav[2]}", nav[:2])
            return c
        return None
    if key in YOURS or key.startswith("contact:"):
        # there: and what happens there is a conversation, a signature, a decision - or the road off this
        # ground - which is yours, not his
        leg = str(nav[2]).startswith(("Route to", "to ")) or "edge" in str(nav[2]).lower()
        return _hand_back(game, sig, (f"You've come to the way off this ground ({nav[2]}): the journey on is "
                                      f"yours to take - Enter." if leg else
                                      f"You're there ({nav[2]}), and this is yours to see to: Enter gets on "
                                      f"with it."))
    return None


def act(game, a, vis, sq, sstate, near_enemy):
    """One turn of your trade.  None hands it back to the ordinary soldier AI."""
    if not a.is_player or not game.__dict__.get("autopilot"):
        return None
    if a.ai.get("to_aid") is not None:
        # (an order from the man standing over him comes before taking himself to the rear)
        c = _task(game, a, vis, sq, near_enemy)
        if c:
            return c
        # the walking wounded: the same way back, and the same wait on a cot, as any other man (ai.wounded_act)
        from .medical import at_aid_post, nearest_aid
        post = nearest_aid(game, a)
        if post is not None and at_aid_post(game, a):
            a.ai.pop("aid_try", None)
            card(game, "aid", "At the aid post, being patched up")
            return None
        d = _dist(a, post[0], post[1]) if post is not None else None
        best = a.ai.get("aid_try")
        if d is not None and (best is None or d < best[0]):
            a.ai["aid_try"] = best = (d, game.turn)
        if d is not None and game.turn - best[1] <= 90:
            card(game, "aid", "Going back to the aid station", post[:2])
            return None
        # a minute and a half and no nearer: there's no way back he can find, and standing in a field
        # waiting for one helps nobody.  He stays with the section (and isn't sent again for a while).
        for k in ("to_aid", "at_aid", "aid_since", "aid_try"):
            a.ai.pop(k, None)
        a.ai["aid_wait"] = game.turn + 1200
        game.msg("You can't find a way back to the aid station from here. You stay with the section.", "warn")
    after = a.ai.get("after")
    if after is not None and sq is not None:
        from .consolidate import act as lull_act
        labels = {"watch": "Watching the front", "dress": "Seeing to the wounded", "tags": "Taking the tags",
                  "search": "Turning over the enemy dead", "ammo": "Filling pouches"}
        c = lull_act(game, a, vis, sq)
        if c:
            card(game, "lull", labels.get(after[0], "Setting the section right"))
            return c
    c = _survival(game, a, vis, near_enemy)
    if c:
        return c
    # What the book has active is what he works: the order you picked there yourself before anything a
    # sergeant shouts after it (survival and the fight came first, above and in the soldier AI); otherwise a
    # superior's task, then the order with a place of its own - the aid post, a repair, headquarters, a
    # message - and only then the trade (a fitter at his own work never got anywhere).  The section's own
    # order is the section's to carry out, by bounds, with him in it.
    o, picked = _chosen(game)
    c = _own_order(game, a, vis, sq, near_enemy, o) if picked and o.get("task") is None else None
    if c:
        return c
    c = _task(game, a, vis, sq, near_enemy)
    if c:
        return c
    if not picked or o.get("task") is not None:
        c = _own_order(game, a, vis, sq, near_enemy, o)
        if c:
            return c
    alone = sq is None or not any(m is not a and m.active for m in sq.members)
    job = ROLE_JOBS.get(a.role)
    if job is not None:
        c = job(game, a, vis, sq, near_enemy)
        if c:
            return c
    if alone and o is None and not vis and near_enemy > 30:
        sup = _sup(game, a)
        if sup is not None and _dist(a, sup.x, sup.y) > 2:
            c = _go(game, a, sup.x, sup.y, stance=1)
            if c:
                card(game, "report", f"Reporting to {game.name_of(sup)} for orders", (sup.x, sup.y))
                return c
    _section_card(game, a, vis, sq, near_enemy)
    return None
