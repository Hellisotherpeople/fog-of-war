"""The minutes after a fight.

A section doesn't go straight on.  The firing dies, the wounded are seen to, pouches are filled from the
men who have too much and the men who have none, the dead are tagged and their papers taken, the enemy's
kit is turned over, a report goes back, and someone is told to watch the front while it happens.  Then the
line dresses itself and waits for the next thing.

This is the lull, not a scripted cutscene: every chore is the ordinary action machinery, the war carries on
around it, and a fresh contact ends it at once.
"""
from __future__ import annotations

import math

LULL = 120          # seconds since the last contact before a section settles
LENGTH = 300        # and how long the lull is worth having
RADIUS = 26
COOLDOWN = 900


def _enemy_close(game, sq, r=RADIUS + 14) -> bool:
    anc = sq.anchor()
    if anc is None:
        return True
    for a in game.near(anc[0], anc[1], r):
        if a.side != sq.side and a.alive and a.state == "ok":
            return True
    return False


def state(game) -> dict:
    return game.__dict__.setdefault("consolidate", {})


def begin(game, sq) -> None:
    if state(game).get(sq.id) is not None:
        return
    t = game.turn
    rec = dict(since=t, until=t + LENGTH, sq=sq.id)
    state(game)[sq.id] = rec
    sq.rep["consolidate"] = rec
    anc = sq.anchor()
    dead = _bodies(game, anc[0], anc[1], RADIUS, sq.side) if anc is not None else []
    # tasks for the lull, worst first
    # (the section's own, and whoever is lying on the ground it holds: a man down half a mile away is his
    # own section's and the bearers' business, and used to set every lull on the field to dressing him)
    wounded = [a for a in game.actors if a.alive and a.side == sq.side and a.downed and
               a.ai.get("carried_by") is None and a.ai.get("at_aid") is None and
               (a.squad is sq or anc is not None and max(abs(a.x - anc[0]), abs(a.y - anc[1])) <= RADIUS)]
    enemies = _bodies(game, anc[0], anc[1], RADIUS, sq.side, own=False) if anc is not None else []
    rec["own"] = sorted({(x, y) for x, y, _c in dead})
    rec["foe"] = sorted({(x, y) for x, y, _c in enemies})
    men = [m for m in sq.members if m.active and not m.downed and m.vehicle is None]
    # the sentry is the steadiest AI man (never pick the player as sole sentry when others can watch)
    men.sort(key=lambda m: (1 if m.is_player else 0, -m.morale))
    ai_men = [m for m in men if not m.is_player]
    sentry_name = ai_men[0].last_name if ai_men else "someone"
    for i, m in enumerate(men):
        m.ai.pop("after", None)
        if i == 0 and len(men) > 2:
            m.ai["after"] = ("watch", t + LENGTH)
        elif wounded:
            m.ai["after"] = ("dress", t + LENGTH)
        elif dead:
            m.ai["after"] = ("tags", t + LENGTH)
        elif enemies:
            m.ai["after"] = ("search", t + LENGTH)
        else:
            m.ai["after"] = ("ammo", t + LENGTH)
    p = game.player
    if p is not None and sq is p.squad:
        game.msg(f"The firing's died down. 'Get the wounded seen to. Top up. Tags off the dead. {sentry_name}, watch "
                 "the front.' The section moves like tired men.", "info")
        from . import diary
        diary.entry(game, "lull", "The lull after it. Wounded, pouches, tags, and someone watching the hedge.")


def end(game, sq, why="done") -> None:
    rec = state(game).pop(sq.id, None)
    sq.rep.pop("consolidate", None)
    if rec is None:
        return
    for m in sq.members:
        m.ai.pop("after", None)
    if why == "contact":
        p = game.player
        if p is not None and sq is p.squad:
            game.msg("That's the lull over - here they come again.", "warn")
    elif why == "orders":
        sq.rep["consolidated"] = game.turn       # (cut short: no second lull straight after)
    else:
        sq.rep["consolidated"] = game.turn
        sq.morale = min(100.0, sq.morale + 4)
        p = game.player
        if p is not None and sq is p.squad:
            game.msg("The section has its pouches full, its wounded dressed and the front watched. It can fight "
                     "again.", "good")
            from . import diary
            diary.entry(game, "lull", "We were given the minutes to put ourselves right. It helped.")


def tick(game) -> None:
    if game.map is None or game.domain != "land":
        return
    if game.turn % 20:
        return
    for sq in list(game.squads):
        if sq.gone or not sq.members:
            continue
        rec = state(game).get(sq.id)
        if rec is not None:
            if game.turn - sq.last_contact < 15 and _enemy_close(game, sq, 15):
                end(game, sq, "contact")
            elif _ordered_on(sq, rec):
                end(game, sq, "orders")
            elif game.turn >= rec["until"]:
                end(game, sq)
            continue
        if sq.rep.get("consolidated") and game.turn - sq.rep["consolidated"] < COOLDOWN:
            continue
        if sq.player_led and sq is not game.player.squad:
            pass
        if game.turn - sq.last_contact < LULL or sq.last_contact < 0:
            continue
        if sq.order.kind in ("retreat", "rout", "resupply") or sq.__dict__.get("task"):
            continue
        if _enemy_close(game, sq):
            continue
        if any(a.ai.get("sleeping") is not None for a in sq.members):
            continue
        begin(game, sq)


def _ordered_on(sq, rec) -> bool:
    """You've given the section something else to do since the lull began."""
    o = sq.order
    return getattr(o, "src", "ai") == "player" and o.issued > rec["since"] and o.kind not in ("hold", "defend", "dig")


def _bodies(game, x, y, r, side, own=True):
    """Where the dead lie within r: [(x, y, corpse)], our own or theirs (the dead are bodies on the ground,
    not men on the roll: game.actors and game.near only know the living)."""
    out = []
    for (bx, by), items in game.map.items.items():
        if abs(bx - x) > r or abs(by - y) > r:
            continue
        for it in items:
            if it.t.kind == "corpse" and it.data and (it.data.get("side") == side) == own:
                out.append((bx, by, it))
    return out


def _on_body(game, a, kind, bx, by):
    """What he came to this body for: a tag off one of ours, rounds that fit his weapon off one of theirs."""
    from .ammo import compatible
    from .entities import things_at
    w = a.weapon
    for it, holder in things_at(game.map, bx, by):
        if holder is None:
            continue
        if kind == "tags" and it.t.tool == "dogtags":
            return it, holder
        if kind == "search" and w is not None and compatible(it, w) and (it.t.kind != "mag" or it.loaded > 0):
            return it, holder
    return None


def act(game, a, vis, sq) -> int | None:
    """A chore in the lull.  None: nothing for him, get on with the ordinary life of the section."""
    after = a.ai.get("after")
    if after is None:
        return None
    rec = state(game).get(sq.id)
    if rec is None:
        a.ai.pop("after", None)           # (he's changed sections, or the lull ended without him)
        return None
    if _ordered_on(sq, rec):
        end(game, sq, "orders")
        return None
    kind = after[0]
    t = game.turn
    if vis:
        return None                       # eyes up: the lull can wait a moment
    if kind == "watch":
        a.stance = 1 if a.stance == 0 else a.stance
        return 100
    if kind == "dress":
        from . import medical as MED
        hurt = [o for o in game.near(a.x, a.y, 20, a.side)
                if o.alive and o.ai.get("carried_by") is None and o.ai.get("at_aid") is None
                and (o.downed or o.body.bleed_rate() > 0.05) and MED.can_help(game, a, o)]
        if not hurt:
            a.ai["after"] = ("ammo", t + 120)
            return None
        o = min(hurt, key=lambda o: math.hypot(o.x - a.x, o.y - a.y))
        if max(abs(o.x - a.x), abs(o.y - a.y)) > 1:
            from .ai import path_step
            return path_step(game, a, o.x, o.y)
        if MED.can_help(game, a, o):
            return MED.first_aid(game, a, o)
        a.ai["after"] = ("ammo", t + 120)
        return None
    if kind in ("tags", "search"):
        bodies = [q for q in rec.get("own" if kind == "tags" else "foe", ())     # (found when the lull began)
                  if max(abs(q[0] - a.x), abs(q[1] - a.y)) <= 18 and _on_body(game, a, kind, *q) is not None]
        if not bodies:
            a.ai["after"] = ("watch", t + 120) if kind == "search" else ("ammo", t + 120)
            return None
        bx, by = min(bodies, key=lambda q: math.hypot(q[0] - a.x, q[1] - a.y))
        if max(abs(bx - a.x), abs(by - a.y)) > 1:
            from .ai import path_step
            return path_step(game, a, bx, by)
        from .entities import return_thing, take_thing
        it, holder = _on_body(game, a, kind, bx, by)
        take_thing(game.map, bx, by, it, holder)
        if a.add_item(it) is None:
            return_thing(game.map, bx, by, it, holder)       # (no room for it: leave it on him)
            a.ai["after"] = ("ammo", t + 120)
            return None
        if kind == "tags":
            a.ai["after"] = ("ammo", t + 120)                # one tag each: the rest are for the other men
        return 100
    if kind == "ammo":
        from .ammo import hand_over, hand_over_possible
        for o in game.near(a.x, a.y, 8, a.side):
            if o is a or not o.active or o.downed or o.weapon is None:
                continue
            if o.ammo_count(o.weapon) >= o.weapon.t.mag * 2:
                continue
            if not hand_over_possible(a, o.weapon):
                continue                  # (nothing of his that fits that man's weapon)
            if max(abs(o.x - a.x), abs(o.y - a.y)) > 1:
                from .ai import path_step
                return path_step(game, a, o.x, o.y)
            if hand_over(game, a, o, o.weapon, max_items=1):
                return 120
        has_foe = bool(rec.get("foe"))
        a.ai["after"] = ("search" if (has_foe and a is not sq.members[0]) else "watch", t + 120)
        return None
    a.ai.pop("after", None)
    return None


def line(game, sq) -> str | None:
    rec = state(game).get(sq.id) if sq is not None else None
    if rec is None:
        return None
    left = max(0, rec["until"] - game.turn)
    return f"consolidating ({left // 60}m{left % 60:02d} left)"
