"""The rear keeps the line alive: hot food, full canteens, and relief.

A company cannot fight for ever.  The field kitchen at the dump is a real cook with real rations, and men
down from the line get a hot meal and their canteens filled before they go back.  A section that has been
in it too long, is blown, and is down to a handful is relieved by a fresh one when there is a fresh one to
spare - the fresh men take over the ground and the fought-out men walk back.  It is done in a lull: nobody
changes over in the open with the enemy shooting, so the ground has to have been quiet a quarter of an hour.

Everything is counted: the rations come off the sector's food, the relieving section has to exist and be
nearby.  Relief is for AI-led sections on both sides; the player's own section is relieved by its chain of
command only if the player isn't leading it.
"""
from __future__ import annotations

from .constants import SIDES

FEED_RADIUS = 9
FED_TURNS = 3600
ROTATE_LULL = 900             # a quarter of an hour since they were last shot at: a relief is not made under fire
ROTATE_REST = 1800            # and the relief holds for half an hour before it can be swapped again


def _kitchens(game, side):
    for rec in getattr(game.map, "gen_positions", None) or []:
        if rec.get("side") == side and not rec.get("destroyed") and rec.get("kind") in (
                "depot", "food_depot", "hq"):
            yield rec


def feed(game) -> None:
    """The cooks dish up.  A man with a full belly and a full canteen fights better than one without."""
    from .sustain import stores, take
    for side in SIDES:
        cooks = [a for a in game.actors if a.side == side and a.alive and a.state == "ok" and
                 a.role in ("cook",) and not a.ai.get("civilian")]
        if not cooks:
            continue
        for cook in cooks:
            if cook.z != 0 or game.turn - cook.ai.get("fed_turn", -9999) < 300:
                continue
            near_food = any(max(abs(cook.x - r["x"]), abs(cook.y - r["y"])) <= 6 for r in _kitchens(game, side))
            if not near_food:
                continue
            fed = 0
            p = game.player
            men = sorted(game.near(cook.x, cook.y, FEED_RADIUS, side),
                         key=lambda m: (m is not p, m.id))
            for m in men:
                if fed >= 12 or m is cook or not m.alive or m.state != "ok" or m.vehicle is not None or m.z != cook.z:
                    continue
                if game.turn - m.ai.get("fed_turn", -9999) < FED_TURNS:
                    continue
                sec = game.sector_for(m)
                if stores(sec, side)["food"] < 0.1 or not take(sec, side, "food", 0.1):
                    break
                from .needs import of as _needs_of, tally as _tally
                need = _needs_of(m)
                need["hunger"] = max(0.0, need["hunger"] - 30)
                need["thirst"] = max(0.0, need["thirst"] - 15)
                can = m.find(lambda i: i.t.tool == "canteen")
                if can is not None:
                    can.uses = max(can.uses, can.t.uses)      # (and the canteens are really filled)
                if not m.is_player:
                    _tally(game, "kitchen")
                rested = m.squad is not None and _resting(game, m.squad)
                m.morale = min(100.0, m.morale + (4.0 if rested else 1.5))
                m.fatigue = max(0.0, m.fatigue - (6.0 if rested else 0.5))
                if rested and m.weapon is not None and getattr(m.weapon, "condition", 1.0) < 0.95:
                    m.weapon.condition = min(1.0, m.weapon.condition + 0.08)   # (hot food and a pull-through in the lull)
                m.ai["fed_turn"] = game.turn
                fed += 1
            if fed:
                cook.ai["fed_turn"] = game.turn
                p = game.player
                if p is not None and p.side == side and max(abs(p.x - cook.x), abs(p.y - cook.y)) <= FEED_RADIUS:
                    game.msg(f"{cook.last_name} ladles out a hot meal and fills canteens. "
                             f"'Get it down you. You've got ten minutes.'", "good")


def _resting(game, sq) -> bool:
    """Swapped within the last half hour (rep["relieved"] is the turn the rest ends)."""
    return sq.rep.get("relieved", 0) > game.turn


def _line(sq) -> bool:
    """A section of the line: not the aid post, the staff or the stores (three men at full strength look
    fought out to a count, and a surgeon sent up to hold a hedge is no relief), and not a crew with its gun."""
    return sq.kind not in ("staff", "rear", "aid", "supply", "hq") and not sq.vehicles and \
        not sq.__dict__.get("convoy") and not sq.__dict__.get("no_count")


def _sheltered_billet(game, side, back):
    """Find a roofed friendly building or depot near `back` so a relieved section rests under cover."""
    m = game.map
    if m is None or back is None:
        return back
    best = None
    for rec in getattr(m, "gen_positions", None) or ():
        if rec.get("side") == side and not rec.get("destroyed") and rec.get("kind") in ("depot", "food_depot", "hq", "aid"):
            rx, ry = rec.get("x", 0), rec.get("y", 0)
            if m.in_bounds(rx, ry) and m.walk[rx, ry]:
                d = max(abs(rx - back[0]), abs(ry - back[1]))
                if d <= 36 and (best is None or d < best[0]):
                    best = (d, (rx, ry))
    if best is not None:
        return best[1]
    for b in getattr(m, "buildings", None) or ():
        bx, by = b[0] + b[2] // 2, b[1] + b[3] // 2
        if m.in_bounds(bx, by) and m.walk[bx, by]:
            d = max(abs(bx - back[0]), abs(by - back[1]))
            if d <= 24 and (best is None or d < best[0]):
                best = (d, (bx, by))
    return best[1] if best is not None else back


def rotate(game) -> None:
    """A section that has had enough is relieved by a fresh one, if there is one."""
    for side in SIDES:
        idle = [q for q in game.squads if q.side == side and q.members and not q.gone and not q.player_led and
                _line(q) and
                q.order.kind in ("hold", "defend", "idle") and q.anchor() is not None and
                q.strength() >= 5 and q.__dict__.get("initial", 0) and q.morale > 35 and
                game.turn - q.last_contact > 120 and not _resting(game, q)]
        if not idle:
            continue
        for sq in list(game.squads):
            if sq.side != side or not sq.members or sq.gone or sq.player_led or _resting(game, sq) or \
                    not _line(sq) or sq.rep.get("lull_stage") == "rest" or \
                    sq.order.kind not in ("hold", "defend", "attack", "dig"):
                continue
            if game.turn - sq.last_contact < ROTATE_LULL:
                continue                              # (still in it, or only just out: they hold till it is quiet)
            if sq.strength() > max(3, sq.__dict__.get("initial", 9) * 0.5):
                continue
            anc = sq.anchor()
            if anc is None:
                continue
            others = [q for q in idle if q is not sq and q.kind == sq.kind]   # (its own kind, and not itself)
            if not others:
                continue
            fresh = min(others, key=lambda q: max(abs(q.anchor()[0] - anc[0]), abs(q.anchor()[1] - anc[1])))
            back = fresh.anchor()
            if max(abs(back[0] - anc[0]), abs(back[1] - anc[1])) > 45:
                continue
            billet = _sheltered_billet(game, side, back)
            # swap them over: the fresh section takes the ground and the order; the battered one goes to a billet
            from .ai import Order
            take_pos = sq.order.target if sq.order.target is not None else anc
            fresh.order = Order(sq.order.kind, target=take_pos, obj=sq.order.obj,
                                radius=sq.order.radius, issued=game.turn, roe=sq.order.roe)
            fresh.arrived = False
            fresh.rep["relieved"] = game.turn + ROTATE_REST
            sq.order = Order("move", target=billet, radius=6, issued=game.turn)
            sq.arrived = False
            sq.rep["relieved"] = game.turn + ROTATE_REST
            sq.rep["relieved_by"] = fresh.id
            sq.rep["billet"] = billet
            sq.rep["lull_stage"] = "rest"
            idle.remove(fresh)
            p = game.player
            if p is not None and sq is p.squad:
                game.msg(f"{fresh.name} comes up through you to take the ground over: you're relieved. "
                         f"Back to the billet for hot food, a pull-through, and sleep.", "good")
                from . import diary
                diary.entry(game, "lull", f"Relieved off the line by {fresh.name}. Heading back to a billet to eat and sleep.")
            elif p is not None and sq.side == p.side and max(abs(anc[0] - p.x), abs(anc[1] - p.y)) < 25:
                game.msg(f"{fresh.name} files past to relieve {sq.name} on the line.", "info")
            net = getattr(game, "opponents", None)
            if net is not None:
                from .opponent import net as say_net
                say_net(game, side, f"{sq.name.casefold()} relieved by {fresh.name.casefold()}; lines hold.")
            if not idle:
                break


def tick(game) -> None:
    if game.map is None or game.domain != "land":
        return
    if game.turn % 60 == 0:
        feed(game)
        rotate(game)
