"""An order's plan, drawn on the ground it is for (the plan itself is maneuver.py).

While an order is being chosen the map shows what it will do: the way the men go, coloured by what
the enemy (as known) can do to them along it - green where they are out of his sight, amber where he may
see them, red where they cross under his guns; the position the flanking party makes for; the party that
stays, and its line of fire; the last rush in.  A light runs down the route in the direction of march.
Under it lies the danger itself as a wash over the ground (heat), so the route's colour can be read
against the country it avoids.
"""
from __future__ import annotations

import numpy as np

from .maneuver import SAFE, WATCHED

GREEN, AMBER, RED = (110, 220, 120), (245, 200, 90), (245, 95, 70)
OURS, FIRE, FAINT = (120, 170, 255), (255, 120, 90), (150, 150, 150)


def colour(danger) -> tuple:
    return RED if danger >= WATCHED else AMBER if danger >= SAFE else GREEN


def marks(plan, clk=0.0):
    """Every mark of a plan as (x, y, sign, (r, g, b), alpha): sign is 'dot', 'bracket' or 'ring'."""
    out = []
    if plan is None:
        return out
    from tcod import los
    tgt = plan["target"]
    other = plan.get("other")
    if other:
        for x, y in other["route"][::2]:
            out.append((x, y, "dot", FAINT, 110))
    route = plan.get("route") or []
    lit = int(clk * 9) % 8 if clk else -1
    for i, (x, y) in enumerate(route):
        d = plan["danger"][i]
        if d is None:                                  # (ground not yet seen: a stroke of the pencil, no promise)
            if i % 2 == 0:
                out.append((x, y, "dot", FAINT, 170))
            continue
        col = colour(d)
        if i % 8 == lit:
            col = (255, 255, 255)                      # (the light that runs the way the men will go)
        out.append((x, y, "dot", col, 235))
    if plan["kind"] == "flank":
        ex, ey = plan["end"]
        out.append((ex, ey, "bracket", OURS, 240))
        if plan.get("base"):
            sx, sy = plan["start"]
            out.append((sx, sy, "ring", FIRE, 220))
            # the party that stays: its line of fire
            for n, (x, y) in enumerate(los.bresenham((sx, sy), tgt).tolist()[1:-1]):
                if n % 3 == 0:
                    out.append((int(x), int(y), "dot", FIRE, 150))
        # and the party that went: its last rush
        for x, y in los.bresenham((ex, ey), tgt).tolist()[1:-1]:
            out.append((int(x), int(y), "dot", RED, 230))
    elif plan["kind"] == "suppress" and plan.get("can"):
        sx, sy = plan["start"]
        for n, (x, y) in enumerate(los.bresenham((sx, sy), tgt).tolist()[1:-1]):
            if n % 2 == 0:
                out.append((int(x), int(y), "dot", FIRE, 200))
    return out


def heat(game, side, xs, ys):
    """The danger as the side knows it, over the map window [xs, ys]: (colour array, strength 0..1)."""
    ex = game.brains[side].exposure
    shape = game.map.t[xs, ys].shape
    col = np.zeros(shape + (3,), np.float32)
    if ex is None:
        return col, np.zeros(shape, np.float32)
    e = ex[xs, ys]
    col[...] = AMBER
    col[e >= WATCHED] = RED
    a = np.where(e >= SAFE, 0.16 + 0.3 * np.clip((e - SAFE) / 2.5, 0.0, 1.0), 0.0).astype(np.float32)
    return col, a


def cover(game, xs, ys):
    """What the ground gives a man, over the map window [xs, ys]: (colour array, strength 0..1).  Green where it
    stops a bullet; pale where it only hides him."""
    m = game.map
    hard = np.maximum(m.cover[xs, ys], m.pos_cover[xs, ys]).astype(np.float32) / 100.0
    hide = m.conceal[xs, ys].astype(np.float32) / 100.0
    col = np.zeros(hard.shape + (3,), np.float32)
    col[...] = (200, 215, 190)
    col[hard >= 0.25] = (90, 200, 110)
    a = np.where(hard >= 0.25, 0.14 + 0.34 * np.clip(hard, 0.0, 1.0), np.where(hide >= 0.3, 0.16 * hide, 0.0))
    return col, a.astype(np.float32)


def cells(con, cam, plan, clk=0.0):
    """The same marks a character at a time (no pictures)."""
    for x, y, sign, col, _a in marks(plan, clk):
        if cam.on_screen(x, y):
            sx, sy = cam.to_screen(x, y)
            con.print(sx, sy, {"dot": "·", "bracket": "□", "ring": "○"}[sign], fg=col)
