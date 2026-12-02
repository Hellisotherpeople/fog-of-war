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

from typing import Any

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


def _go_far(game, a, x, y, margin=36, stance=None):
    """Path toward (x, y) with a wide window and a greedy single-step fallback so orders never stall."""
    c = _go(game, a, x, y, margin=margin, stance=stance)
    if c:
        return c
    from . import actions as A
    from .ai import fix_stance
    m = game.map
    best = None
    cur_d = math.hypot(x - a.x, y - a.y)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            if dx == 0 and dy == 0:
                continue
            nx, ny = a.x + dx, a.y + dy
            if not m.in_bounds(nx, ny) or not m.walk[nx, ny] or m.water[nx, ny] >= 2 or m.fire[nx, ny] > 0:
                continue
            if game.actor_at(nx, ny, a.z) is not None or (nx, ny) in game.vehicle_at:
                continue
            nd = math.hypot(x - nx, y - ny)
            if nd < cur_d - 0.15 and (best is None or nd < best[0]):
                best = (nd, dx, dy)
    if best is not None:
        if stance is not None:
            fix_stance(game, a, stance)
        return A.move(game, a, best[1], best[2])
    return None


def _squad_commander(game, a, sq):
    """Your squad's living NPC commander when you are under orders in a section (None if leading or solo)."""
    if sq is None or sq.player_led or sq.leader is None or sq.leader is a:
        return None
    sup = sq.leader
    if not sup.active or sup.downed or sup.side != a.side:
        return None
    return sup


def _under_higher_order(game) -> bool:
    """True when an authorized independent mission/base/field order supersedes the squad sergeant."""
    from .orders import governing
    primary = governing(game)
    return bool(primary and primary["key"] in ("mission", "base", "field"))


def _beside(game, a, v, stance=1, margin=14):
    """A step toward the nearest free tile against a vehicle's hull."""
    cells = set(v.cells())
    spots = [(cx + dx, cy + dy) for cx, cy in cells for dx in (-1, 0, 1) for dy in (-1, 0, 1)
             if (cx + dx, cy + dy) not in cells and game.map.in_bounds(cx + dx, cy + dy)
             and game.map.walk[cx + dx, cy + dy] and (cx + dx, cy + dy) not in game.vehicle_at]
    if not spots:
        return None
    return _go(game, a, *min(spots, key=lambda q: _dist(a, q[0], q[1])), margin=margin, stance=stance)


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
        if not vis:
            post = MED.nearest_aid(game, a)
            if post is not None and _dist(a, post[0], post[1]) <= 60:
                from .sustain import stores
                if stores(game.sector_for(a), a.side).get("medical", 0) >= 1:
                    card(game, "supply", "Going to the aid post for dressings", post[:2])
                    c = _go(game, a, post[0], post[1])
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
    "commando": lambda g, a, v, s, n: _engineer(g, a, v, s),
    "saboteur": lambda g, a, v, s, n: _engineer(g, a, v, s),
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


def can_direct_vehicle(game, a, v) -> bool:
    """True when `a` has command or driving authority over `v` (can tell the driver where to go)."""
    if v is None or v.dead or v.side != a.side or a not in v.crew_actors:
        return False
    held = game.__dict__.get("autopilot")
    seat = held.get("veh")[1] if isinstance(held, dict) and held.get("veh") and held["veh"][0] == v.id else None
    if seat in ("commander", "driver"):
        return True
    if v.ai.get("player_tank") or v.crew <= 1:
        return True
    if v.squad is not None and (v.squad.leader is a or v.squad.player_led):
        return True
    others = [c.rank for c in v.crew_actors if c is not a and c.alive]
    return a.rank > max(others, default=-1)


def _vehicle_dropoff_spot(game, v, tx, ty) -> tuple[int, int]:
    """Nearest tile to (tx, ty) that vehicle `v` can actually drive onto (e.g. right outside an aid post)."""
    m = game.map
    tx, ty = int(tx), int(ty)
    if m.in_bounds(tx, ty) and m.vcost[tx, ty] > 0 and game.vehicle_at.get((tx, ty)) in (None, v):
        return (tx, ty)
    best = None
    for r in range(1, 15):
        for dx in range(-r, r + 1):
            for dy in (-r, r) if abs(dx) < r else range(-r, r + 1):
                x, y = tx + dx, ty + dy
                if not m.in_bounds(x, y) or m.vcost[x, y] <= 0:
                    continue
                ov = game.vehicle_at.get((x, y))
                if ov is not None and ov is not v:
                    continue
                d_tgt = abs(dx) + abs(dy)
                d_veh = abs(x - v.x) + abs(y - v.y)
                key = (d_tgt, d_veh)
                if best is None or key < best[0]:
                    best = (key, (x, y))
        if best is not None:
            return best[1]
    return (tx, ty)


def _clear_vehicle_auto_dest(game, v) -> None:
    ad = v.ai.pop("auto_dest", None)
    if isinstance(ad, dict) and ad.get("orig_order") is not None and v.squad is not None:
        v.squad.order = ad["orig_order"]
        v.squad.arrived = False


def _set_vehicle_auto_dest(game, v, x, y, kind, label="", raw=None) -> bool:
    """Assign an autopilot destination to `v`. Returns True when newly set (for one-time announcements)."""
    old = v.ai.get("auto_dest")
    same = isinstance(old, dict) and old.get("kind") == kind and old.get("raw", (old.get("x"), old.get("y"))) == (raw or (x, y))
    orig = old.get("orig_order") if isinstance(old, dict) else (v.squad.order if v.squad is not None else None)
    v.ai["auto_dest"] = dict(x=int(x), y=int(y), raw=raw or (int(x), int(y)), kind=kind, label=label,
                             issued=old.get("issued", game.turn) if same else game.turn, orig_order=orig)
    return not same


def _order_edge(game, o, nav) -> str | None:
    """Authorized sector edge when the active order routes to another sector, else None."""
    if o is None:
        return None
    key = o["key"]
    p = game.player
    here = (game.sector.x, game.sector.y) if game.sector is not None else None
    if here is None:
        return None
    from .base import _next_edge, _done
    if key == "field":
        return (game.__dict__.get("field_order") or {}).get("edge")
    if key == "medical" and nav is not None and str(nav[2]) == "Fall back for medical attention":
        return game.home_edge(p.side)
    if key == "mission":
        ms = game.__dict__.get("mission") or {}
        lbl = str(nav[2]) if nav is not None else ""
        if lbl.startswith("Return toward") or ms.get("kind") in ("evader", "breakout"):
            if ms.get("rally_destination"):
                return _next_edge(game, tuple(ms["rally_destination"]["sector"]))
            return ms.get("home") or game.home_edge(p.side)
        if lbl == "Return to the mission sector" and ms.get("_start_sector") is not None:
            sec = ms["_start_sector"]
            return _next_edge(game, (sec.x, sec.y))
        return None
    if key == "base":
        bo = game.__dict__.get("base_order") or {}
        tgt = bo.get("by", {}).get("sector") if _done(game, bo) else bo.get("sector")
        if tgt is not None and tuple(tgt) != here:
            return _next_edge(game, tuple(tgt))
        return None
    if key == "service":
        dest = (p.ai.get("service_order") or {}).get("destination") or {}
        if dest.get("sector") is not None and tuple(dest["sector"]) != here:
            return _next_edge(game, tuple(dest["sector"]))
        return None
    if key == "personnel":
        from . import recognition as R
        dest = (R.state(game).get("report_order") or {}).get("destination") or {}
        if dest.get("sector") is not None and tuple(dest["sector"]) != here:
            return _next_edge(game, tuple(dest["sector"]))
        return None
    if key == "intelligence":
        dest = (p.ai.get("intelligence_order") or {}).get("destination") or {}
        if dest.get("sector") is not None and tuple(dest["sector"]) != here:
            return _next_edge(game, tuple(dest["sector"]))
        return None
    if key.startswith("contact:"):
        dest = ((p.ai.get("contact_orders") or {}).get(key.split(":")[1]) or {}).get("destination") or {}
        if dest.get("sector") is not None and tuple(dest["sector"]) != here:
            return _next_edge(game, tuple(dest["sector"]))
        return None
    return None


def _save_return_tank(game, a, v) -> None:
    """Remember `v` and your seat so autopilot climbs back in once the medical care / errand is done."""
    if a not in v.crew_actors:
        return
    held = game.__dict__.get("autopilot")
    seat = held.get("veh")[1] if isinstance(held, dict) and held.get("veh") and held["veh"][0] == v.id else None
    a.ai["return_vehicle"] = v.id
    if seat:
        a.ai["return_seat"] = seat
    v.ai["player_tank"] = True
    v.ai["player_left_turn"] = game.turn
    v.ai["awaiting_commander"] = a.id


def _vehicle_auto(game, a, v, where) -> None:
    """Full objective-driven autopilot while inside or riding a vehicle `v`."""
    from . import actions as A, maintenance as MT, medical as MED, medevac as MV, vdamage as VD
    from .orders import navigation

    # 0. Emergency: severe fire inside the hull -> bail out immediately
    if VD.fire_stage(v) >= 2 and not v.dead:
        _clear_vehicle_auto_dest(game, v)
        if A.exit_vehicle(game, a):
            game.msg(f"The {v.vt.name} is burning up! You bail out.", "warn")
            return

    # 1. Self first aid inside the vehicle if carrying dressings/morphine/splint
    b = a.body
    if MED.can_help(game, a, a) and (b.bleed_rate() > 0.3 or a.downed or b.effective_pain() > 75 or b.infection() > 35):
        if game.turn - a.ai.get("_v_aid_t", -99) >= 3:
            a.ai["_v_aid_t"] = game.turn
            c = MED.first_aid(game, a, a) or A.treat(game, a, a)
            if c:
                card(game, "aid", f"Treating your wounds inside the {v.vt.name}", (v.x, v.y))
                return

    o, picked = _chosen(game)
    key = o["key"] if o is not None else None
    direct = can_direct_vehicle(game, a, v) and v.mobile and not v.vt.static
    need_med = (key == "medical") or (a.ai.get("to_aid") is not None) or MV.needs_medical_attention(game)

    # 2. Active radio medevac: hold the vehicle still so stretcher-bearers can reach you
    if key == "medevac":
        if direct:
            _set_vehicle_auto_dest(game, v, v.x, v.y, "hold", "Waiting for stretcher-bearers")
        card(game, "aid", f"In the {v.vt.name}: holding position for the stretcher party", (v.x, v.y))
        return

    # 3. Wounded & needing medical attention: commander has driver drop them off at the aid station,
    #    then the crew returns to the line while they get treated and later return to the tank
    if need_med:
        pt = MV.care_target(game)
        if direct and pt is not None and not pt[2].startswith("Call stretcher"):
            if pt[2] == "Fall back for medical attention":
                edge = game.home_edge(a.side)
                if edge is not None and v.near(pt[0], pt[1]) <= 4 and game.__dict__.get("landscape") is None:
                    _clear_vehicle_auto_dest(game, v)
                    try:
                        if game.travel(edge):
                            return
                    except Exception:
                        pass
                dx, dy = _vehicle_dropoff_spot(game, v, pt[0], pt[1])
                _set_vehicle_auto_dest(game, v, dx, dy, "travel", pt[2], raw=pt[:2])
                card(game, "aid", f"{where} of the {v.vt.name}: pulling back for medical attention", pt[:2])
                return
            dx, dy = _vehicle_dropoff_spot(game, v, pt[0], pt[1])
            arrived = (v.near(pt[0], pt[1]) <= 5 or
                       (v.near(dx, dy) <= 2 and v.near(pt[0], pt[1]) <= 14) or
                       (v.stuck >= 4 and v.near(pt[0], pt[1]) <= 18))
            if arrived:
                _save_return_tank(game, a, v)
                _clear_vehicle_auto_dest(game, v)
                if A.exit_vehicle(game, a):
                    a.ai["to_aid"] = game.turn
                    a.ai.pop("aid_wait", None)
                    a.ai.pop("aid_try", None)
                    place = "aid station" if "aid" in pt[2].lower() else "medic"
                    game.msg(f"The {v.vt.name} pulls up by the {place}. You climb down while the crew heads back to the line.", "info")
                    card(game, "aid", f"Dropped off at the {place} — going in for treatment", pt[:2])
                    return
            else:
                place = "the aid station" if "aid" in pt[2].lower() else pt[2].lower()
                if _set_vehicle_auto_dest(game, v, dx, dy, "aid_dropoff", pt[2], raw=pt[:2]):
                    game.msg(f"You tell the driver to take you to {place}. Driver: 'Hang on — heading straight there.'", "info")
                card(game, "aid", f"{where} of the {v.vt.name}: driving you to {place}", pt[:2])
                return
        # Cannot direct vehicle (passenger, immobile tank, junior seat, or radio-only medevac)
        if (a.downed or MV.critical_wounds(game) or (pt is not None and pt[2].startswith("Call stretcher"))) and \
                MV.can_call(game)[0]:
            if MV.request(game):
                card(game, "aid", "Calling stretcher-bearers on the vehicle radio", (v.x, v.y))
                return
        if not a.downed and pt is not None and (not direct or not v.mobile):
            _save_return_tank(game, a, v)
            _clear_vehicle_auto_dest(game, v)
            if A.exit_vehicle(game, a):
                a.ai["to_aid"] = game.turn
                a.ai.pop("aid_wait", None)
                game.msg(f"You climb out of the {v.vt.name} to make for {pt[2].lower().replace('get to ', '')}.", "info")
                card(game, "aid", pt[2], pt[:2])
                return

    # 4. Fire mission from your seat
    try:
        if _fire_mission(game, a, o):
            return
    except Exception:
        import os
        if os.environ.get("FOW_DEBUG"):
            raise

    # 5. Vehicle fuel / rearming awareness (automatically radio for fuel bowser when running dry)
    if a in v.crew_actors and MT.low_on_fuel(v) and float(v.ai.get("fuel", 100.0)) < 18.0:
        if VD.has_radio(game, v) and game.turn - v.ai.get("_auto_fuel_call", -999) > 300:
            v.ai["_auto_fuel_call"] = game.turn
            MT.call_fuel_truck(game, v.side, target=(v.x, v.y))
    if v.ai.get("refueling"):
        card(game, "fix", f"{where} of the {v.vt.name}: refuelling ({int(v.ai.get('fuel', 0))}%)", (v.x, v.y))
        return
    if v.ai.get("rearming"):
        card(game, "fix", f"{where} of the {v.vt.name}: taking aboard ammunition", (v.x, v.y))
        return

    # 6. Active objective routing while in a vehicle
    nav = navigation(game)
    if direct and o is not None and nav is not None:
        edge = _order_edge(game, o, nav)
        if edge is not None:
            if v.near(nav[0], nav[1]) <= 4 and game.__dict__.get("landscape") is None and hasattr(game, "travel"):
                _clear_vehicle_auto_dest(game, v)
                try:
                    if game.travel(edge):
                        return
                except Exception:
                    pass
            dx, dy = _vehicle_dropoff_spot(game, v, nav[0], nav[1])
            _set_vehicle_auto_dest(game, v, dx, dy, "travel", nav[2], raw=nav[:2])
            card(game, "orders", f"{where} of the {v.vt.name}: driving toward {nav[2]}", nav[:2])
            return
        if key == "service" and (a.ai.get("service_order") or {}).get("kind") == "repair" and \
                a.ai["service_order"].get("vehicle") == v.id:
            _clear_vehicle_auto_dest(game, v)      # maintenance.ordered_workshop handles local workshop drive
        else:
            ms = game.__dict__.get("mission") or {}
            on_foot_order = (key in ("personnel", "intelligence", "base", "liberty", "awol") or
                             (isinstance(key, str) and key.startswith("contact:")) or o.get("task") is not None or
                             (key in ("mission", "field") and ms.get("kind") not in ("take", "hold", "rearguard")))
            if on_foot_order:
                dx, dy = _vehicle_dropoff_spot(game, v, nav[0], nav[1])
                arrived = (v.near(nav[0], nav[1]) <= 5 or
                           (v.near(dx, dy) <= 2 and v.near(nav[0], nav[1]) <= 12) or
                           (v.stuck >= 4 and v.near(nav[0], nav[1]) <= 16))
                if arrived:
                    _save_return_tank(game, a, v)
                    _clear_vehicle_auto_dest(game, v)
                    if A.exit_vehicle(game, a):
                        game.msg(f"The {v.vt.name} pulls up at {nav[2]}. You climb down.", "info")
                        card(game, "orders", f"At {nav[2]} — climbing down", nav[:2])
                        return
                else:
                    _set_vehicle_auto_dest(game, v, dx, dy, "errand", nav[2], raw=nav[:2])
                    card(game, "orders", f"{where} of the {v.vt.name}: driving to {nav[2]}", nav[:2])
                    return
            elif key in ("squad", "command", "echelon:platoon", "echelon:company", "mission"):
                need_drive = picked or v.squad is None or v.squad.order.kind in ("hold", "idle", "follow") or \
                    key in ("command", "mission")
                if need_drive and v.near(nav[0], nav[1]) > 8:
                    dx, dy = _vehicle_dropoff_spot(game, v, nav[0], nav[1])
                    _set_vehicle_auto_dest(game, v, dx, dy, "combat", nav[2], raw=nav[:2])
                    card(game, "orders", f"{where} of the {v.vt.name}: advancing on {nav[2]}", nav[:2])
                    return
                _clear_vehicle_auto_dest(game, v)
    elif a in v.passengers:
        # Passenger riding someone else's vehicle: ride while it's taking you there, hop off on arrival/stall/wrong way
        if nav is not None:
            bo = game.__dict__.get("base_order") if key == "base" else None
            riding_supply = bool(bo and bo.get("kind") == "supply_run" and bo.get("truck") == v.id)
            if not riding_supply:
                d = _dist(a, nav[0], nav[1])
                rn: dict[str, Any] | None = a.ai.get("_ride_nav")
                if not isinstance(rn, dict) or rn.get("pt") != nav[:2] or rn.get("vid") != v.id:
                    rn = dict(vid=v.id, pt=nav[:2], best=d, pos=(v.x, v.y), moved_at=game.turn)
                    a.ai["_ride_nav"] = rn
                else:
                    if d < rn["best"]:
                        rn["best"] = d
                    if (v.x, v.y) != rn["pos"]:
                        rn["pos"] = (v.x, v.y)
                        rn["moved_at"] = game.turn
                stalled = game.turn - rn["moved_at"] > 15
                wrong_way = d > rn["best"] + 10
                if d <= 10 or not v.mobile or stalled or wrong_way:
                    a.ai.pop("_ride_nav", None)
                    if A.exit_vehicle(game, a):
                        game.msg(f"You hop down off the {v.vt.name} to get on with your orders.", "info")
                        card(game, "orders", f"Hopping off the {v.vt.name} for {nav[2]}", nav[:2])
                        return
            card(game, "ride", f"Riding the {v.vt.name} toward {nav[2]}", nav[:2])
            return
        card(game, "ride", f"Riding the {v.vt.name}", (v.x, v.y))
        return
    else:
        _clear_vehicle_auto_dest(game, v)

    _machine(game, a, v, where)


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
    from . import tiles as T
    d = game.duty
    k = t["kind"]
    tgt = t.get("target")
    who = d._actor(game, tgt) if isinstance(tgt, int) else None
    by = d._actor(game, t["by"])
    pt = tuple(tgt[:2]) if isinstance(tgt, (tuple, list)) else None
    if k != "down":
        # Urgent orders from your commander run unless you're pinned flat or in point-blank melee
        urgent = k in ("come", "help", "ammo", "fire")
        if a.suppression > (75 if urgent else 55) or (vis and near_enemy <= (5 if urgent else 8)):
            return None
        # Non-combat tasks wait under fire ONLY if compliance_pause is holding the clock or plenty of time remains
        hot = a.suppression > 12 or game.turn - a.hit_turn < 25
        time_left = t.get("deadline", 10 ** 9) - game.turn
        if k in WAITS | {"gun"} and (t.get("_priority_paused") or time_left > 25):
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
            return _go_far(game, a, who.x, who.y, stance=1)
        from . import medical as MED
        c = MED.first_aid(game, a, who) or A.treat(game, a, who)
        if c:
            _credit(game, "patched", who)
            return c
        t["tried"] = True                        # (nothing he carries will hold it: he tried)
        return None
    if k == "ammo" and who is not None:
        if _dist(a, who.x, who.y) > 2:
            return _go_far(game, a, who.x, who.y, stance=1)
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
            return _go_far(game, a, *pt, margin=36)
        if it is not None and it in game.map.items_at(*pt):
            c = A.pickup(game, a, it, pt[0], pt[1])
            if c:
                return c
            if a.invent.hands is not None and a.invent.hands is not it:
                A.drop(game, a, a.invent.hands)
                return A.pickup(game, a, it, pt[0], pt[1]) or 100
        return None
    if k == "come" and who is not None:
        if _dist(a, who.x, who.y) > 3:
            st = 1 if (vis or a.suppression > 15) else 0
            return _go_far(game, a, who.x, who.y, margin=40, stance=st)
        return None
    if k == "fire" and pt is not None:
        w = a.weapon
        if w is None or w.t.kind != "gun":
            gun = next((i for i in a.inv if i.t.kind == "gun" and i.functional), None)
            if gun is not None:
                return A.wield(game, a, gun) or 100
            return None
        if w.jammed:
            return A.unjam(game, a)
        if w.loaded <= 0:
            return A.reload(game, a)
        from .senses import los_clear
        if _dist(a, pt[0], pt[1]) > max(8, int(w.t.rng * 1.4)):
            return _go_far(game, a, pt[0], pt[1], stance=1)
        if not los_clear(game, a.x, a.y, pt[0], pt[1], high=a.z > 0, z0=a.z, z1=0):
            # Step 1 tile to gain a clear line of fire on the ordered point
            m = game.map
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if not (dx or dy):
                        continue
                    nx, ny = a.x + dx, a.y + dy
                    if m.in_bounds(nx, ny) and m.walk[nx, ny] and game.actor_at(nx, ny, a.z) is None and \
                            (nx, ny) not in game.vehicle_at and los_clear(game, nx, ny, pt[0], pt[1], high=a.z > 0, z0=a.z, z1=0):
                        return A.move(game, a, dx, dy)
            return _go_far(game, a, pt[0], pt[1], stance=1)
        ai.fix_stance(game, a, ai.want_stance(game, a, True, False, False))
        c = ai.safe_fire(game, a, pt[0], pt[1], None, area=True)
        if c:
            return c
        return A.fire(game, a, pt[0], pt[1], None, area=True)
    if k == "dig":
        if a.has_tool("shovel") is None:
            return None
        m = game.map
        spot = pt or a.pos
        # Pick a diggable tile within radius 2 of the ordered spot (matching duty._check_task)
        dig_spot = None
        if m.in_bounds(a.x, a.y) and T.DIG[m.t[a.x, a.y]] and (a.x - spot[0]) ** 2 + (a.y - spot[1]) ** 2 <= 4:
            dig_spot = (a.x, a.y)
        else:
            best_d = 999
            for dx in range(-2, 3):
                for dy in range(-2, 3):
                    if dx * dx + dy * dy > 4:
                        continue
                    nx, ny = int(spot[0]) + dx, int(spot[1]) + dy
                    if not m.in_bounds(nx, ny) or not m.walk[nx, ny] or not T.DIG[m.t[nx, ny]]:
                        continue
                    if (nx, ny) != (a.x, a.y) and (game.actor_at(nx, ny, a.z) is not None or (nx, ny) in game.vehicle_at):
                        continue
                    dd = _dist(a, nx, ny)
                    if dd < best_d:
                        best_d = dd
                        dig_spot = (nx, ny)
        if dig_spot is None:
            return None
        if (a.x, a.y) != dig_spot:
            c = _go_far(game, a, *dig_spot, stance=1)
            if c:
                return c
        return A.dig(game, a)
    if k == "runner" and who is not None:
        if _dist(a, who.x, who.y) > 1:
            return _go_far(game, a, who.x, who.y, margin=40)
        return 100
    if k == "fetch" and pt is not None:
        if a.ai.get("resupplied_turn", -1) >= t["issued"]:
            if by is not None and _dist(a, by.x, by.y) > 4:
                return _go_far(game, a, by.x, by.y, margin=40)
            return None
        if _dist(a, *pt) > 1:
            return _go_far(game, a, *pt, margin=40)
        c = A.resupply(game, a)
        if a.ai.get("resupplied_turn", -1) < t["issued"]:
            a.ai["resupplied_turn"] = game.turn  # (pouches already full: what he carries is what he brings)
        return c or 100
    if k == "scout" and pt is not None:
        if t.get("leg") == "out":
            return _go_far(game, a, *pt, margin=36, stance=1)
        if by is not None and _dist(a, by.x, by.y) > 3:
            return _go_far(game, a, by.x, by.y, margin=36)
        return None
    if k in ("track", "shells", "recover"):
        v = next((v for v in game.vehicles if v.id == t.get("vid")), None)
        if v is None or v.dead:
            return None
        if k == "shells":
            return _shells(game, a, v)
        if v.near(a.x, a.y) > 1:
            a.ai.pop("helping", None)
            return _beside(game, a, v, margin=32)
        a.ai["helping"] = v.id
        return 100
    if k == "escort":
        from .prisoners import prisoners_of
        edge = game.home_edge(a.side)
        if prisoners_of(game, a) and edge:
            x, y = game._edge_exit_point(edge, (a.x, a.y), 6)
            if _dist(a, x, y) > 2:
                return _go_far(game, a, x, y, margin=40)
        return None
    if k == "evac" and who is not None:
        if a.carrying is not None:
            return ai.evacuate_act(game, a, vis)
        if _dist(a, who.x, who.y) > 1:
            return _go_far(game, a, who.x, who.y, margin=36, stance=1)
        c = A.pick_up(game, a, who)
        if not c:
            t["tried"] = True
        return c
    if k == "restock" and pt is not None:
        from .medical import at_aid_post
        if not at_aid_post(game, a):
            return _go_far(game, a, *pt, margin=40)
        return 220 if _draw_supplies(game, a) else None
    if k == "wire" and pt is not None:
        if _dist(a, *pt) > 1:
            return _go_far(game, a, *pt, margin=36, stance=1)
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
                return _go_far(game, a, *pt, margin=36, stance=1)
            c = A.place_charge(game, a, ch, pt[0], pt[1])
            if c:
                a.ai["last_charge"] = game.turn
                return c
        return ai.engineer_act(game, a, vis, sq)
    if k in ("relay", "rally"):
        if where is not None and _dist(a, *where) > 1:
            return _go_far(game, a, *where, margin=36)
        if k == "rally" and who is not None and who.alive:
            who.suppression = max(0.0, who.suppression - 25.0)
            who.morale = min(100.0, who.morale + 18.0)
            a.say("Steady! On your feet — we're right here!", game.turn, 3)
            return 120
        return 100 if k == "rally" else None
    return None


def _follow_commander(game, a, vis, sq, near_enemy):
    """Stay out of trouble when serving in a commander's squad: dress a comrade bleeding out at your
    feet before neglect triggers, and keep with your leader / section order instead of straggling."""
    sup = _squad_commander(game, a, sq)
    if sup is None or a.vehicle is not None or _under_higher_order(game):
        return None
    duty = getattr(game, "duty", None)
    # 1. Prevent neglect penalties: dress a comrade bleeding heavily right beside you if no medic is there
    if not (vis and near_enemy <= 5) and a.suppression <= 65 and duty is not None and duty._has_dressing(a):
        for o in game.near(a.x, a.y, 2, a.side):
            if o is a or not o.alive or o.vehicle is not None or o.body.bleed_rate() < 1.5:
                continue
            if any(m.role in ("medic", "surgeon") and m.active and _dist(m, o.x, o.y) <= 3
                   for m in game.near(o.x, o.y, 3, a.side)):
                continue
            from . import actions as A, medical as MED
            if _dist(a, o.x, o.y) > 1:
                c = _go_far(game, a, o.x, o.y, stance=1)
                if c:
                    card(game, "treat", f"Helping {game.name_of(o)} before he bleeds out", (o.x, o.y))
                    return c
            c = MED.first_aid(game, a, o) or A.treat(game, a, o)
            if c:
                _credit(game, "patched", o)
                card(game, "treat", f"Dressing {game.name_of(o)}'s wounds", (o.x, o.y))
                return c
    # 2. Stay with your commander / never straggle rearward into desertion warnings
    if a.ai.get("to_aid") is not None or a.carrying is not None or a.suppression > 75 or (vis and near_enemy <= 5):
        return None
    dist_sup = _dist(a, sup.x, sup.y)
    on_job = duty is not None and duty._on_the_job(game, sq, sup)
    warned = duty is not None and getattr(duty, "desert_warn", 0) > 0
    if (dist_sup > 12 and not on_job) or (warned and dist_sup > 6):
        st = 1 if (vis or a.suppression > 15 or game.turn - sq.last_contact <= 45) else 0
        c = _go_far(game, a, sup.x, sup.y, margin=40, stance=st)
        if c:
            card(game, "orders", f"Keeping up with {sup.rank_short} {sup.last_name}", (sup.x, sup.y))
            return c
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
        else:
            where = "Passenger"
        _vehicle_auto(game, a, v, where)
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
    from . import actions as A, ai, medical as MED, medevac as MV, tiles as T
    b = a.body
    # 0. Currently under anaesthetic on the operating table
    if a.ai.get("surgery") is not None:
        card(game, "aid", "On the operating table — under anaesthetic")
        return 100
    # 1. Stop bleeding / dress / splint / morphine yourself first if carrying supplies
    if MED.can_help(game, a, a) and (b.bleed_rate() > 0.5 or near_enemy > 10 or a.downed):
        c = MED.first_aid(game, a, a) or A.treat(game, a, a)
        if c:
            card(game, "aid", "Treating your own wounds")
            return c
    # 2. Critically wounded or downed with a radio near: call stretcher-bearers automatically
    if (a.downed or MV.critical_wounds(game)) and MV.can_call(game)[0] and not MED.at_aid_post(game, a):
        c = MV.request(game)
        if c:
            card(game, "aid", "Calling stretcher-bearers on the radio")
            return c
    if a.downed:
        return None
    # 3. Already at an aid station: receive treatment, get onto a cot, mend until fit for duty
    if MED.at_aid_post(game, a):
        a.ai.pop("aid_try", None)
        if MED.fit_for_duty(a) and not MV.needs_medical_attention(game):
            for k in ("to_aid", "at_aid", "aid_since", "aid_try"):
                a.ai.pop(k, None)
            game.msg("Patch by patch you've come right. The doctor signs you back to your unit.", "good")
            return None
        medics = [m for m in game.near(a.x, a.y, 2, a.side) if m is not a and m.active and not m.downed and
                  m.role in ("medic", "surgeon") and MED.can_help(game, m, a)]
        if medics:
            c = MED.first_aid(game, medics[0], a)
            if c:
                card(game, "aid", f"Being treated by {medics[0].rank_short} {medics[0].last_name}")
                return c
        surgeons = [m for m in game.near(a.x, a.y, 18, a.side) if m is not a and m.active and not m.downed and
                    m.role == "surgeon"]
        since = a.ai.setdefault("aid_since", game.turn)
        if MED.needs_surgery(b) and not surgeons and game.turn - since >= 180:
            MV.evacuate_from_aid(game)
            card(game, "aid", "Being evacuated from the aid station to hospital")
            return 100
        if T.DEFS[int(game.map.t[a.x, a.y])].key != "bed":
            cot = MED.cot_near(game, a.x, a.y, radius=8)
            if cot is not None and cot != (a.x, a.y) and T.DEFS[int(game.map.t[cot[0], cot[1]])].key == "bed":
                c = _go(game, a, cot[0], cot[1], margin=12)
                if c:
                    card(game, "aid", "Getting onto a cot at the aid station", cot)
                    return c
        ai.fix_stance(game, a, 2)
        card(game, "aid", "Resting at the aid station until fit for duty")
        return 100
    # 4. Move to the nearest friendly medic, aid station, radio call, or rear edge
    pt = MV.care_target(game)
    if pt is None:
        return None
    if pt[2].startswith("Call stretcher") and MV.can_call(game)[0]:
        c = MV.request(game)
        if c:
            card(game, "aid", "Calling stretcher-bearers on the radio")
            return c
        return None
    if a.ai.get("aid_wait", -1) > game.turn and "aid post" in pt[2].lower():
        return None
    if pt[2] == "Fall back for medical attention" and _dist(a, pt[0], pt[1]) <= 2:
        edge = game.home_edge(a.side)
        if edge is not None and game.__dict__.get("landscape") is None and hasattr(game, "travel"):
            try:
                if game.travel(edge):
                    return 100
            except Exception:
                pass
    if _dist(a, pt[0], pt[1]) > 1:
        c = _go(game, a, pt[0], pt[1], stance=1)
        if c:
            card(game, "aid", pt[2], pt[:2])
            return c
        return None
    # 5. Arrived beside a field medic: receive treatment
    medics = [m for m in game.near(a.x, a.y, 2, a.side) if m is not a and m.active and not m.downed and
              m.role in ("medic", "surgeon") and MED.can_help(game, m, a)]
    if medics:
        c = MED.first_aid(game, medics[0], a)
        if c:
            card(game, "aid", f"Being treated by {medics[0].rank_short} {medics[0].last_name}")
            return c
    return None


def _return_to_vehicle(game, a, vis, near_enemy):
    """After medical discharge or an on-foot errand, walk back to your tank and reclaim your seat."""
    vid = a.ai.get("return_vehicle")
    if vid is None or a.vehicle is not None or a.downed:
        return None
    from . import actions as A, medevac as MV
    if MV.needs_medical_attention(game) or a.ai.get("to_aid") is not None:
        return None
    if vis and near_enemy <= 12:
        return None
    v = next((v for v in game.vehicles if v.id == vid and not v.dead and v.side == a.side and not v.burning), None)
    if v is None:
        a.ai.pop("return_vehicle", None)
        a.ai.pop("return_seat", None)
        game.msg("Your old vehicle is gone. You head back to rejoin your unit.", "info")
        return None
    if v.near(a.x, a.y) <= 1:
        seat = a.ai.get("return_seat")
        c = A.enter_vehicle(game, a, v, force_crew=True)
        if c:
            if seat:
                from . import crew as C
                if seat in C.stations(v.vt):
                    v.player_station = seat
            from .succession import keep
            keep(game)
            a.ai.pop("return_vehicle", None)
            a.ai.pop("return_seat", None)
            v.ai.pop("awaiting_commander", None)
            game.msg(f"You climb back into your {v.vt.name} and resume your post.", "good")
            card(game, "mount", f"Back aboard your {v.vt.name}", (v.x, v.y))
        return c
    c = _beside(game, a, v, stance=1 if vis else None, margin=36)
    if c:
        card(game, "mount", f"Returning to your {v.vt.name}", (v.x, v.y))
    return c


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
                if game.travel(edge):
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
        if key == "medevac":
            from . import actions as A, medical as MED
            if MED.can_help(game, a, a) and a.body.bleed_rate() > 0.5:
                c = MED.first_aid(game, a, a) or A.treat(game, a, a)
                if c:
                    card(game, "aid", "Treating your wounds while waiting for stretchers")
                    return c
            if not vis:
                card(game, "aid", "Waiting where you are for the stretcher party")
                return 100
            return None
        alone = sq is None or not any(m is not a and m.active for m in sq.members)
        picked = game.__dict__.get("order_focus") == key
        idle_lead = sq is not None and sq.leader is a and sq.order.kind in ("hold", "idle", "follow")
        if not ((alone or picked or idle_lead) and key in ("squad", "command", "echelon:platoon", "echelon:company")):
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
        # If leading an idle squad on a picked/command objective, pull the section with you
        if key in ("squad", "command", "echelon:platoon", "echelon:company") and sq is not None and \
                sq.leader is a and sq.order.kind in ("hold", "idle", "follow"):
            from .ai import Order
            sq.order = Order("attack", target=(nav[0], nav[1]), radius=5, issued=game.turn)
            sq.arrived = False
        c = _go(game, a, nav[0], nav[1])
        if c:
            card(game, "orders", f"Your orders: {nav[2]}", nav[:2])
            return c
        return None
    # Cross authorized sector boundaries automatically on multi-sector journeys
    edge = _order_edge(game, o, nav)
    if edge is not None and game.__dict__.get("landscape") is None and hasattr(game, "travel"):
        try:
            if game.travel(edge):
                return 100
        except Exception:
            pass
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
            c = _medical_care(game, a, vis, near_enemy)
            if c:
                return c
            if a.ai.get("to_aid") is not None:
                card(game, "aid", "At the aid post, being patched up")
                return None
        elif post is not None:
            d = _dist(a, post[0], post[1])
            best = a.ai.get("aid_try")
            if best is None or d < best[0]:
                a.ai["aid_try"] = best = (d, game.turn)
            if game.turn - best[1] <= 90:
                card(game, "aid", "Going back to the aid station", post[:2])
                return None
            # a minute and a half and no nearer: there's no way back he can find, and standing in a field
            # waiting for one helps nobody.  He stays with the section (and isn't sent again for a while).
            for k in ("to_aid", "at_aid", "aid_since", "aid_try"):
                a.ai.pop(k, None)
            a.ai["aid_wait"] = game.turn + 1200
            game.msg("You can't find a way back to the aid station from here. You stay with the section.", "warn")
        else:
            c = _medical_care(game, a, vis, near_enemy)
            if c:
                return c
    # 1. Immediate life-saving self-aid if actively bleeding hard, then commander's direct orders FIRST
    #    so autopilot never gets written up for ignoring a superior while eating, sleeping or looting.
    sup = _squad_commander(game, a, sq)
    higher = _under_higher_order(game)
    if a.body.bleed_rate() > 1.2 and (a.medical("tourniquet") or a.medical("pressure") or a.medical("bandage") or a.medical("kit")):
        c = _survival(game, a, vis, near_enemy)
        if c:
            return c
    o, picked = _chosen(game)
    # A personal order from a superior (duty.py) takes priority unless the player explicitly focused a higher order
    if not (picked and o is not None and o.get("task") is None and o["key"] in ("mission", "base", "field")):
        c = _task(game, a, vis, sq, near_enemy)
        if c:
            return c
    # Stay with your squad commander and prevent neglect/desertion trouble when in an NPC-led section
    c = _follow_commander(game, a, vis, sq, near_enemy)
    if c:
        return c
    after = a.ai.get("after")
    if after is not None and sq is not None:
        from .consolidate import act as lull_act
        labels = {"watch": "Watching the front", "dress": "Seeing to the wounded", "tags": "Taking the tags",
                  "search": "Turning over the enemy dead", "ammo": "Filling pouches"}
        c = lull_act(game, a, vis, sq)
        if c:
            card(game, "lull", labels.get(after[0], "Setting the section right"))
            return c
    # When under a squad commander in active combat, don't wander off for non-urgent survival chores
    in_squad_fight = sup is not None and not higher and game.turn - sq.last_contact <= 60
    if not in_squad_fight or a.body.bleed_rate() > 0.35:
        c = _survival(game, a, vis, near_enemy)
        if c:
            return c
    # If discharged from the aid station (or finished an errand) with our tank waiting, remount before
    # marching off on foot to combat/squad/mission orders
    if a.ai.get("return_vehicle") is not None and (
            o is None or o["key"] in ("squad", "command", "echelon:platoon", "echelon:company") or
            (o["key"] == "mission" and (game.__dict__.get("mission") or {}).get("kind") in ("take", "hold", "rearguard"))):
        c = _return_to_vehicle(game, a, vis, near_enemy)
        if c:
            return c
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
    c = _return_to_vehicle(game, a, vis, near_enemy)
    if c:
        return c
    alone = sq is None or not any(m is not a and m.active for m in sq.members)
    # When serving under a squad commander whose section is actively moving/assaulting/retreating,
    # stay in formation and follow the squad order instead of running off on solo role errands.
    squad_moving = (sup is not None and not higher and sq is not None and
                    sq.order.kind in ("attack", "assault", "flank", "retreat", "rally", "move", "follow", "regroup", "suppress")
                    and not sq.arrived)
    near_sup = sup is None or _dist(a, sup.x, sup.y) <= 9
    job = ROLE_JOBS.get(a.role)
    if job is not None and (not squad_moving) and (not in_squad_fight or near_sup):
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
