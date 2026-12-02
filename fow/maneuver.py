"""What an order will do, worked out before it is given.

An order used to be a word and a spot: "flank", there.  Which way round, by what ground, who went and who
stayed to shoot was settled man by man as it happened, so nobody - the player least of all - could say
beforehand what "flank" would mean.  Here it is settled first, as a section leader settles it: the way
round (left or right, whichever is cheaper in ground and in danger, unless he says), the route the
flanking party takes to it, the position it reaches, who goes and who stays with the gun.  The same plan
is drawn on the map while the order is being chosen (planview.py) and is what the men then carry out
(ai.py reads the side and the party from it), so what was shown is what happens - as far as the enemy
allows.

Everything is worked out from what the side knows (the brain's maps: the ground, and the enemy as reported),
never from where the enemy really is.
"""
from __future__ import annotations

from typing import Any

import math


SAFE, WATCHED = 0.35, 1.5            # danger on a tile (brain.exposure): below, out of sight; above, under his guns
STEP = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))


def split(sq):
    """(the party that goes, the party that stays and fires): the gun and its number two stay; the rest go
    with the leader.  A section without a gun divides in two."""
    men = [a for a in sq.active_members()]
    base = [a for a in men if (a.weapon is not None and a.weapon.t.cat in ("lmg", "hmg")) or
            a.role in ("lmg_assistant", "hmg_assistant")]
    if not base or len(base) >= len(men):
        base = [a for a in men if a.id % 2 == 1 and a is not sq.leader]
    stay = {a.id for a in base}
    return [a for a in men if a.id not in stay], base


def goes_round(sq, a) -> bool:
    """Is this man in the flanking party?"""
    fl = sq.__dict__.get("rep", {}).get("flank")
    if fl and "base" in fl:
        return a.id not in fl["base"]
    return a.id % 2 == 0


def _descend(field, start, limit=600):
    """The way down a distance field from a tile: the route a man following it would take."""
    w, h = field.shape
    x, y = int(start[0]), int(start[1])
    if not (0 <= x < w and 0 <= y < h):
        return []
    out = [(x, y)]
    v = int(field.item(x, y))
    for _ in range(limit):
        if v <= 1:
            break
        best = None
        for dx, dy in STEP:
            xx, yy = x + dx, y + dy
            if 0 <= xx < w and 0 <= yy < h:
                n = int(field.item(xx, yy))
                if n < v and (best is None or n < best[0]):
                    best = (n, xx, yy)
        if best is None:
            break
        v, x, y = best
        out.append((x, y))
    return out


def _danger(brain, route):
    ex = brain.exposure
    if ex is None:
        return [0.0] * len(route)
    return [float(ex[x, y]) for x, y in route]


def _summary(route, danger):
    open_tiles = sum(1 for d in danger if d >= WATCHED)
    seen_tiles = sum(1 for d in danger if SAFE <= d < WATCHED)
    return dict(yards=int(len(route) * 2.2), seconds=int(len(route) * 2.6) + 20, open_yards=int(open_tiles * 2.2),
                seen_yards=int(seen_tiles * 2.2))


def route(game, sq, target, covered=True):
    """The way a section goes to a spot: the covered way, as its men will take it."""
    brain = game.brains[sq.side]
    anc = sq.anchor()
    m = game.map
    if anc is None or not m.in_bounds(*target) or brain.cost is None:
        return None
    if sq.vehicles and not sq.active_members():
        live_v = [v for v in sq.vehicles if not v.dead]
        if not live_v:
            return None
        wheeled = any(v.vt.vtype in ("car", "truck", "armcar") for v in live_v)
        crush = min(v.vt.crush for v in live_v)
        field = brain.vehicle_map(int(target[0]), int(target[1]), crush, wheeled)
    else:
        field = brain.point_map(int(target[0]), int(target[1]), covered=covered)
    if field is None:
        return None
    pts = _descend(field, anc)
    if len(pts) < 2:
        return None
    danger = _danger(brain, pts)
    return dict(kind="move", target=tuple(target), route=pts, danger=danger, start=tuple(anc), **_summary(pts, danger))


def flank(game, sq, target, side=None):
    """Round by the left or the right: the party that goes, its way round, where it ends, and who stays.

    `side` is -1 (left, looking at the enemy), 1 (right) or None for the better of the two."""
    brain = game.brains[sq.side]
    anc = sq.anchor()
    m = game.map
    if anc is None or not m.in_bounds(*target) or brain.cost is None:
        return None
    tx, ty = int(target[0]), int(target[1])
    options = {}
    for s in (-1, 1):
        field = brain.flank_map(("plan", sq.id, s, tx, ty, int(anc[0]) // 4, int(anc[1]) // 4), tx, ty, anc[0], anc[1], side=s)
        if field is None:
            continue
        pts = _descend(field, anc)
        if len(pts) < 2 and int(field.item(int(anc[0]), int(anc[1]))) > 1:
            continue
        danger = _danger(brain, pts)
        options[s] = dict(route=pts, danger=danger, cost=len(pts) + 6.0 * sum(danger), **_summary(pts, danger))
    if not options:
        return None
    best = min(options, key=lambda s: options[s]["cost"])
    pick = side if side in options else best
    o = options[pick]
    go, stay = split(sq)
    end = o["route"][-1]
    other = options.get(-pick)
    return dict(kind="flank", target=(tx, ty), side=pick, best=best, route=o["route"], danger=o["danger"],
                start=tuple(anc), end=end, go=[a.id for a in go], base=[a.id for a in stay],
                yards=o["yards"], seconds=o["seconds"], open_yards=o["open_yards"], seen_yards=o["seen_yards"],
                other=None if other is None else dict(route=other["route"], yards=other["yards"],
                                                      open_yards=other["open_yards"]))


ROUTED = ("move", "attack", "assault", "defend", "rally", "come", "regroup", "ambush", "ambush_at", "retreat")


def base_kind(kind) -> str:
    """The plain order under a drill's name (a Stoss is an assault, an infiltration a flank)."""
    from .doctrine import DRILLS
    d = DRILLS.get(kind)
    return d.get("kind", kind) if isinstance(d, dict) else kind


def shows(kind) -> bool:
    """Is this an order whose plan can be drawn before it is given?"""
    return base_kind(kind) in ROUTED + ("flank", "suppress")


def plan(game, squads, kind, target, side=None):
    """The plan for an order of this kind to this spot, for the first of the units it goes to."""
    kind = base_kind(kind)
    sq = next((s for s in squads if s.active_members() or any(not v.dead for v in s.vehicles)), None)
    if sq is None or target is None:
        return None
    if kind == "flank":
        return flank(game, sq, target, side)
    if kind in ROUTED:
        p = route(game, sq, target, covered=kind != "assault")
        if p is not None:
            p["kind"] = kind
        return p
    if kind == "suppress":
        anc = sq.anchor()
        if anc is None:
            return None
        from .senses import los_clear
        men = [a for a in sq.active_members() if a.weapon is not None]
        can = [a.id for a in men if los_clear(game, a.x, a.y, int(target[0]), int(target[1]))]
        return dict(kind="suppress", target=tuple(target), start=tuple(anc), route=[], danger=[], can=can,
                    cannot=[a.id for a in men if a.id not in can], yards=int(math.hypot(target[0] - anc[0], target[1] - anc[1]) * 2.2))
    return None


def shown(game, p):
    """The plan as it can honestly be drawn for the player: over ground he has seen, the way itself; over
    ground he has not, only the fact of it - a straight pencil stroke to where the known way picks up again,
    with no colour, so the drawing gives away no hedge gap or stream he has never laid eyes on.  (The men
    still go by the ground as they find it.)"""
    if p is None or not p.get("route"):
        return p
    import tcod
    seen = game.map.explored
    route, danger = p["route"], p["danger"]
    out_r, out_d, i, blind = [], [], 0, 0
    while i < len(route):
        x, y = route[i]
        if seen[x, y]:
            out_r.append((x, y))
            out_d.append(danger[i])
            i += 1
            continue
        j = i
        while j < len(route) and not seen[route[j][0], route[j][1]]:
            j += 1
        a = route[i - 1] if i else route[i]
        b = route[j] if j < len(route) else route[-1]
        for sx, sy in tcod.los.bresenham(a, b)[1:(None if j >= len(route) else -1)]:
            out_r.append((int(sx), int(sy)))
            out_d.append(None)
        blind += j - i
        i = j
    q: dict[str, Any] = dict(p, route=out_r, danger=out_d, blind_yards=int(blind * 2.2))
    known = [d for d in out_d if d is not None]
    q["open_yards"] = int(sum(1 for d in known if d >= WATCHED) * 2.2)
    q["seen_yards"] = int(sum(1 for d in known if SAFE <= d < WATCHED) * 2.2)
    if q.get("end") is not None and out_r:
        q["end"] = out_r[-1]
    other = q.get("other")
    if isinstance(other, dict):
        q["other"] = dict(other, route=[pt for pt in other["route"] if seen[pt[0], pt[1]]])
    return q


def words(game, p, sq=None) -> str:
    """The plan in a line, for the strip under the map."""
    if p is None:
        return "No way there that the section knows of."
    if p["kind"] == "suppress":
        n, k = len(p["can"]), len(p["cannot"])
        return f"{n} can put fire on it from where they are" + (f"; {k} cannot see it" if k else "") + f" ({p['yards']} yd)."
    risk = "out of his sight all the way" if not p["open_yards"] and not p["seen_yards"] else \
        f"{p['open_yards']} yd under his guns" if p["open_yards"] else f"{p['seen_yards']} yd where he may see them"
    if p.get("blind_yards"):
        # (nothing is promised about ground nobody has looked at)
        risk = (f"{p['blind_yards']} yd of it over ground not yet seen" if risk.startswith("out of") else
                risk + f", {p['blind_yards']} yd over ground not yet seen")
    if p["kind"] == "flank":
        way = "left" if p["side"] < 0 else "right"
        s = f"Round by the {way}: {len(p['go'])} go ({p['yards']} yd, about {max(1, p['seconds'] // 60)} min, {risk}); " \
            f"{len(p['base'])} stay and fire."
        if p["side"] != p["best"]:
            s += " The other way is easier."
        elif p.get("other"):
            s += f" (s: the other way, {p['other']['yards']} yd.)"
        return s
    verb = {"assault": "Straight in", "retreat": "Back", "rally": "Back to it"}.get(p["kind"], "By the covered way")
    return f"{verb}: {p['yards']} yd, about {max(1, p['seconds'] // 60)} min, {risk}."


def bind(game, sq, target, side=None):
    """The order has reached the section: its leader settles the way round, and the men are told off."""
    p = flank(game, sq, target, side)
    rep = sq.__dict__.setdefault("rep", {})
    if p is None:
        rep.pop("flank", None)
        return None
    # (origin, target: map points that move with the frame - streaming.records knows them by these names)
    rep["flank"] = dict(origin=p["start"], target=p["target"], side=p["side"], base=list(p["base"]))
    return p
