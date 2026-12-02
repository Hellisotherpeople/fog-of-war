"""The situation map: the country and the war on it, drawn as a staff draws them.

One sheet, no squares.  The ground is read off the world (terrain.py) point by point - woods, built-up
places, water, the shape of the hills - and the war is pencilled over it in the two colours: a wash for
whose ground it is, strongest at the line and thinning to the rear; the line itself; a counter for each
unit where it stands; an arrow for each order given.  All of it is what the man's map has been told
(intelligence.map_sector), so the line he sees is the line as last reported, and a report an hour old is
drawn fainter.

`sheet` samples the view once and keeps it; `paint` (the picture painter "sitmap") turns it into an image
for the interface, and `cells` gives the same sheet a character at a time where there are no pictures.
"""
from __future__ import annotations

from typing import Any

import math

import numpy as np

from . import terrain
from .constants import ALLIES, other_side

PAPER = (222, 212, 184)
TABLE = (46, 42, 36)
WOOD = (150, 182, 128)
JUNGLE = (112, 158, 104)
BUILT = (186, 112, 92)
WATER = (104, 150, 196)
SEA = (150, 180, 206)
MARSH = (168, 198, 186)
SAND = (228, 208, 156)
ROCK = (198, 186, 164)
INK = (60, 54, 44)
OURS = (52, 96, 190)
THEIRS = (196, 58, 48)
GROUND = {"desert": SAND, "volcanic": (150, 144, 138), "mountain": ROCK, "abbey": ROCK, "hills": (214, 204, 172),
          "steppe": (226, 216, 170), "marsh": MARSH}
AMP = {"farmland": 10, "bocage": 14, "village": 8, "town": 5, "city_ruins": 4, "factory": 3, "forest": 22,
       "steppe": 16, "desert": 5, "hills": 42, "mountain": 95, "abbey": 95, "marsh": 2, "jungle": 34, "volcanic": 24}
SHEETS: dict = {}                 # token -> Sheet, for the painter to find (the last few asked for)


class Sheet:
    x0: float
    y0: float
    tiles: float
    step: float
    nx: int
    ny: int
    views: dict
    keys: set
    known: Any
    side: str
    img: Any
    outline: Any
    items: list
    kind: str
    focus: Any


def player_world(game):
    """Where the player stands, in world tiles."""
    p = game.player
    ls = game.__dict__.get("landscape")
    if ls is not None and ls.frame is game.map and game.domain == "land":
        return ls.world_pos(p.x, p.y)
    return game.sector.x * game.map_w + p.x, game.sector.y * game.map_h + p.y


def sheet(game, x0, y0, tiles, nx, ny, knows, has_map, selected=None, orders=()):
    """Sample the war as the player's map has it over the world rectangle at (x0, y0), `tiles` across.

    nx by ny samples; `knows(cx, cy)` says whether a cell is on his sheet at all."""
    from .intelligence import map_sector
    from .front import Front
    wd = game.world()
    st = game.strategic
    side = game.player.side
    step = tiles / float(nx)
    xs, ys = np.meshgrid(x0 + (np.arange(nx) + 0.5) * step, y0 + (np.arange(ny) + 0.5) * step, indexing="ij")
    cx, cy = wd.lookup(xs, ys)
    keys = cx * 100003 + cy
    img = np.empty((nx, ny, 3), np.float32)
    img[:] = PAPER
    known = np.zeros((nx, ny), bool)
    land = np.zeros((nx, ny), bool)
    amp = np.zeros((nx, ny), np.float32)
    views = {}
    rnd = terrain.hash01(np.floor(xs / 3).astype(np.int64), np.floor(ys / 3).astype(np.int64), wd.seed + 3)
    # each cell's samples, found once (a wide sheet has hundreds of cells: asking the whole sheet "is this
    # one mine?" for each of them was most of the wait)
    flat = keys.ravel()
    order = np.argsort(flat, kind="stable")
    cuts = np.flatnonzero(np.diff(flat[order])) + 1
    xf, yf, rf = xs.ravel(), ys.ravel(), rnd.ravel()
    imf, knf, laf, amf = img.reshape(-1, 3), known.ravel(), land.ravel(), amp.ravel()
    cxf, cyf = cx.ravel(), cy.ravel()
    for sel in np.split(order, cuts):
        key = (int(cxf[sel[0]]), int(cyf[sel[0]]))
        ok = knows(*key)
        c = wd.cell(*key)
        view = map_sector(game, st.at(*key, create=ok)) if ok else None
        views[key] = (c, view, ok)
        if not ok:
            imf[sel] = TABLE
            continue
        knf[sel] = True
        if c.sea:
            imf[sel] = SEA
            continue
        laf[sel] = True
        b = c.country
        amf[sel] = AMP.get(b, 10)
        imf[sel] = GROUND.get(b, PAPER)
        L = c.land
        px_, py_ = xf[sel], yf[sel]
        if L["woods"] > 0 or b == "jungle":
            n = terrain.at(wd.seed, L["wood_salt"], px_, py_, L["wood_scale"])
            imf[sel[n > L["wood_at"]]] = JUNGLE if b == "jungle" else WOOD
        if b in terrain.URBAN:
            built = np.ones(len(sel), bool)
            if b == "town":
                r = c.rng("town")
                rad = min(wd.cw, wd.ch) * r.uniform(0.34, 0.46)
                d = np.hypot(px_ - c.hub[0], (py_ - c.hub[1]) * 1.15)
                built = d < rad * (1 + 0.3 * terrain.at(wd.seed, 83, px_, py_, 1 / 45.0))
            imf[sel[built & (rf[sel] < 0.72)]] = BUILT       # (hatched, as a built-up area is on a map)
        if b == "marsh":
            imf[sel[terrain.at(wd.seed, 60, px_, py_, 0.04) > 0.45]] = WATER
        if b == "jungle":
            imf[sel[np.abs(terrain.at(wd.seed, 75, px_, py_, 1 / 230.0)) < 0.022 + 0.004 * step]] = WATER
        if c.river:
            if c.river == "v":
                line = (c.cx + c.river_pos) * wd.cw
                d = np.abs(px_ - (line + 14 * terrain.at(wd.seed, 20, np.full(len(sel), line), py_, 0.03)))
            else:
                line = (c.cy + c.river_pos) * wd.ch
                d = np.abs(py_ - (line + 10 * terrain.at(wd.seed, 20, px_, np.full(len(sel), line), 0.03)))
            imf[sel[d < max(4.0, step * 1.2)]] = WATER
    # the shape of the ground: light from the north-west on the land's own noise
    n1 = terrain.at(wd.seed, 901, xs, ys, 0.011) * amp
    gx = np.zeros_like(n1)
    gy = np.zeros_like(n1)
    gx[1:-1, :] = n1[2:, :] - n1[:-2, :]
    gy[:, 1:-1] = n1[:, 2:] - n1[:, :-2]
    shade = np.clip(1.0 - (gx + gy) / (step * 9.0), 0.78, 1.14)
    img[land] *= shade[land][:, None]
    # whose ground it is, as reported: a wash, strongest at the line
    def reported(ax, ay):
        v = views.get((ax, ay))
        if v is None:
            ok = knows(ax, ay)
            v = views[(ax, ay)] = (wd.cell(ax, ay), map_sector(game, st.at(ax, ay, create=ok)) if ok else None, ok)
        return v[1].control if v[1] is not None else None
    # (the places taken and lost, where the sheet covers them: the line is drawn round them)
    held = {pt: who for pt, who in (game.__dict__.get("places_taken") or {}).items()
            if knows(int(pt[0] // wd.cw), int(pt[1] // wd.ch))}
    fr = Front(wd, reported, held)
    depth = fr.depth(xs, ys)
    uq, inv_ = np.unique(keys, return_inverse=True)
    spoken = {key[0] * 100003 + key[1] for key, (c, view, ok) in views.items()
              if view is not None and view.control is not None and not c.sea}
    told = np.array([k in spoken for k in uq])[inv_].reshape(keys.shape)
    mine = (depth > 0) == (side == ALLIES)
    # (the wash thins out where the reports stop: a staff shades what it knows and lets the rest fade)
    from .relief import _blur
    soft = np.clip(_blur((told & land).astype(np.float32), max(2, nx // 60)) * 1.6 - 0.3, 0.0, 1.0)
    wash = (soft * np.where(land, 0.07 + 0.3 * np.exp(-np.abs(depth) / 420.0), 0.0))[..., None]
    col = np.where(mine[..., None], np.array(OURS, np.float32), np.array(THEIRS, np.float32))
    img = img * (1 - wash) + col * wash
    # the line: where the surface changes sign between two reported places
    sign = depth > 0
    edge = np.zeros((nx, ny), bool)
    edge[:-1, :] |= sign[:-1, :] != sign[1:, :]
    edge[:, :-1] |= sign[:, :-1] != sign[:, 1:]
    near = told.copy()
    near[:-1, :] &= told[1:, :]
    near[:, :-1] &= told[:, 1:]
    edge &= near & land
    grow = edge.copy()
    grow[1:, :] |= edge[:-1, :]
    grow[:, 1:] |= edge[:, :-1]
    img[grow & mine] = OURS
    img[grow & ~mine] = THEIRS
    # (what he knows of the country ends in a torn edge, not a ruled one)
    if not known.all():
        from .relief import _blur as _soften
        fade = np.clip(_soften(known.astype(np.float32), max(2, nx // 70)) * 1.5 - 0.25, 0.0, 1.0)
        fade[~known] = 0.0
        img = img * fade[..., None] + np.array(TABLE, np.float32) * (1.0 - fade[..., None])
    sh = Sheet()
    sh.x0, sh.y0, sh.tiles, sh.step, sh.nx, sh.ny = x0, y0, tiles, step, nx, ny
    sh.img = np.clip(img, 0, 255).astype(np.uint8)
    sh.views, sh.keys, sh.known = views, keys, known
    sh.side = side
    sh.items = _items(game, wd, sh, views, has_map, orders)
    if tiles / (nx / 5.0) >= 60:
        sh.items = _regiments(game, sh.items)          # (a wide sheet shows regiments, not every battalion)
    # the boundaries between our own units in the line, pencilled thin (a unit's ground is its to hold)
    uniq, inv = np.unique(keys, return_inverse=True)
    formed = {key[0] * 100003 + key[1] for key, (c, view, ok) in views.items()
              if view is not None and view.control == side and not c.sea and _power(view.units[side]) >= 2.5}
    own = np.array([k in formed for k in uniq])[inv].reshape(keys.shape)
    edge = np.zeros((nx, ny), bool)
    edge[:-1, :] |= (keys[:-1, :] != keys[1:, :]) & own[:-1, :] & own[1:, :]
    edge[:, :-1] |= (keys[:, :-1] != keys[:, 1:]) & own[:, :-1] & own[:, 1:]
    ii, jj = np.meshgrid(np.arange(nx), np.arange(ny), indexing="ij")
    edge &= (np.abs(depth) < 1.3 * max(wd.cw, wd.ch)) & (((ii + jj) // 3) % 2 == 0)
    sh.img[edge] = (sh.img[edge] * 0.45 + np.array(INK) * 0.55).astype(np.uint8)
    sh.outline = None
    if selected is not None:
        s = keys == selected[0] * 100003 + selected[1]
        o = np.zeros((nx, ny), bool)
        o[:-1, :] |= s[:-1, :] != s[1:, :]
        o[:, :-1] |= s[:, :-1] != s[:, 1:]
        sh.outline = o
    return sh


def _stands(game, wd):
    """Where the units on the ground about the player really stand, by the piece of ground they are kept on:
    ({cell: (x, y)} for our own, from where their sections are; the same for the enemy, from where he has
    been reported).  A counter is drawn there, not at the middle of a square."""
    ls = game.__dict__.get("landscape")
    ours, theirs = {}, {}
    if ls is None or ls.frame is not game.map or game.domain != "land":
        return ours, theirs
    side = game.player.side
    acc = {}
    for sq in ls.squads.values():
        if sq.side != side or getattr(sq, "no_count", False) or sq.kind in ("staff", "rear", "aid", "supply"):
            continue
        a = next((m for m in sq.members if m.alive and m.state == "ok"), None)
        if a is None:
            continue
        wx, wy = ls.world_pos(*a.pos) if a.id in ls.active_actors else a.pos
        k = (int(wx // wd.cw), int(wy // wd.ch))
        s = acc.setdefault(k, [0.0, 0.0, 0])
        s[0] += wx
        s[1] += wy
        s[2] += 1
    ours = {k: (s[0] / s[2], s[1] / s[2]) for k, s in acc.items() if s[2] >= 2}
    acc = {}
    ox, oy = ls.origin
    for c in game.brains[side].contacts.values():
        wx, wy = c.x + ox, c.y + oy
        k = (int(wx // wd.cw), int(wy // wd.ch))
        s = acc.setdefault(k, [0.0, 0.0, 0])
        s[0] += wx
        s[1] += wy
        s[2] += 1
    theirs = {k: (s[0] / s[2], s[1] / s[2]) for k, s in acc.items() if s[2] >= 2}
    return ours, theirs


def _items(game, wd, sh, views, has_map, orders):
    """What is pencilled on the sheet: roads, villages, the units as reported, orders, the player."""
    from .intelligence import map_report
    from .strategic import power
    side = game.player.side
    out = []
    y1 = sh.y0 + sh.step * sh.ny
    known = {k for k, (c, v, ok) in views.items() if ok}
    ours_at, theirs_at = _stands(game, wd)
    for rd in wd.roads_near(int(sh.x0), int(sh.y0), int(sh.tiles), int(y1 - sh.y0), pad=40):
        pts = rd["pts"]
        mid = pts[len(pts) // 2]
        if (int(mid[0] // wd.cw), int(mid[1] // wd.ch)) in known:
            out.append(("road", pts[:: max(1, int(sh.step))], rd["width"] > 1 and not rd.get("lane")))
    for (cx, cy), (c, view, ok) in views.items():
        if not ok or c.sea:
            continue
        for f in c.features:
            if f["kind"] == "village":
                out.append(("village", f["x"], f["y"], f["n"]))
        if view is None:
            continue
        hx, hy = c.hub
        name = getattr(view, "name", "")
        if name:
            # (how much a place matters on a map: a town at any scale, a village nearer, a farm name closest)
            out.append(("name", hx, hy, name, 2 if c.country in ("town", "city_ruins") else
                        1 if c.country == "village" else 0))
        if not has_map:
            continue
        rep = map_report(game, view)
        stale = bool(rep) and game.turn - rep["turn"] >= 1800
        own = power(view.units[side])
        if own >= 2.5:                     # (a formed unit: a few men guarding a dump get no counter)
            u = view.units[side]
            kind = "armour" if u.get("tank", 0) + u.get("td", 0) > u.get("inf", 0) else "infantry"
            ux, uy = ours_at.get((cx, cy), (hx - 30, hy))
            out.append(("unit", ux, uy, True, kind, min(4, int(own / 5 + 0.99)), stale,
                        view.fort and view.control == side, (cx, cy)))
        if rep and rep.get("enemy_known"):
            foe = view.units[other_side(side)]
            if power(foe) >= 0.5:
                kind = "armour" if foe.get("tank", 0) + foe.get("td", 0) > foe.get("inf", 0) else "infantry"
                ux, uy = theirs_at.get((cx, cy), (hx + 30, hy))
                out.append(("unit", ux, uy, False, kind, min(4, int(power(foe) / 5 + 0.99)), stale,
                            view.fort and view.control != side, (cx, cy)))
        inst = [(k, s == side) for k, s, okk in view.installations
                if okk and (s == side or (rep and rep.get("enemy_known")))]
        for n, (k, mine_i) in enumerate(inst[:3]):
            out.append(("inst", hx - 20 + n * 26, hy + 34, k, mine_i, stale))
    for o in orders:
        src = wd.cell(*o["src"]).hub
        if o["kind"] in ("attack", "move") and o.get("dst"):
            out.append(("arrow", src, wd.cell(*o["dst"]).hub, o["kind"]))
        else:
            out.append(("order", src[0], src[1] - 34, o["kind"]))
    # the company's plan as it was given to him: the main effort, the supporting attack, the guns' line
    if has_map and game.domain == "land" and game.map is not None:
        from .mapui import _plan_marks
        from .spawn import map_origin
        ox, oy = map_origin(game)
        for kind, a, b, label, _col, mine in _plan_marks(game):
            if kind in ("arrow", "fire") and b is not None:
                out.append(("arrow", (a[0] + ox, a[1] + oy), (b[0] + ox, b[1] + oy),
                            "fire" if kind == "fire" else "main" if label == "MAIN EFFORT" else "support"))
    for mk in game.__dict__.get("map_marks", ()) or ():
        out.append(("mark", mk["wx"], mk["wy"], mk["kind"]))
    px, py = player_world(game)
    out.append(("you", px, py))
    return out


def _power(units) -> float:
    from .strategic import power
    return power(units)


def _regiments(game, items):
    """Three battalions side by side along the line drawn as their regiment: one counter where they stand
    between them, a third stroke over the box, their strength together."""
    st = game.strategic
    groups, out = {}, []
    for it in items:
        if it[0] != "unit":
            out.append(it)
            continue
        lat, dep = st._axes(*it[8])
        groups.setdefault((it[3], lat // 3, dep // 2), []).append(it)
    for (own, _lat, _dep), its in groups.items():
        x = sum(i[1] for i in its) / len(its)
        y = sum(i[2] for i in its) / len(its)
        kind = "armour" if sum(i[4] == "armour" for i in its) * 2 > len(its) else "infantry"
        out.append(("unit", x, y, own, kind, min(4, max(1, round(sum(i[5] for i in its) / 2))),
                    all(i[6] for i in its), any(i[7] for i in its), its[0][8], 3))
    return out


def arrow_path(a, b, n=24):
    """The curve an order's arrow is drawn along (and its chevrons march along), in world tiles."""
    ax, ay, bx, by = float(a[0]), float(a[1]), float(b[0]), float(b[1])
    length = math.hypot(bx - ax, by - ay) or 1.0
    nx, ny = -(by - ay) / length, (bx - ax) / length
    t = np.linspace(0.08, 0.92, n)
    bow = 0.12 * length * np.sin(np.pi * t)
    return np.stack([ax + (bx - ax) * t + nx * bow, ay + (by - ay) * t + ny * bow], axis=1)


# ---------------------------------------------------------------- the picture
def paint(c, arg):
    """icons painter: the sheet named by `arg`, filling the canvas."""
    from PIL import Image, ImageDraw
    sh = SHEETS.get(arg)
    if sh is None:
        return
    W, H = c.W, c.H
    base = Image.fromarray(np.ascontiguousarray(np.transpose(sh.img, (1, 0, 2))), "RGB").resize((W, H), Image.Resampling.BILINEAR)
    c.img.paste(base.convert("RGBA"))
    d = ImageDraw.Draw(c.img, "RGBA")
    k = W / float(sh.tiles)                # pixels a tile

    def px(x, y):
        return ((x - sh.x0) * k, (y - sh.y0) * k)
    u = max(2.0, W / 420.0)                # the pencil's width
    cu = u * max(0.5, min(1.0, 36.0 * sh.nx / (5.0 * sh.tiles)))     # a counter's: smaller on a wider sheet
    ours, theirs = OURS + (255,), THEIRS + (255,)
    for it in sh.items:
        if it[0] == "road":
            pts = [px(x, y) for x, y in it[1]]
            if len(pts) > 1:
                d.line(pts, fill=(118, 96, 70, 255) if it[2] else (140, 122, 96, 200), width=int(u * (1.4 if it[2] else 0.8)))
    for it in sh.items:
        if it[0] == "village":
            x, y = px(it[1], it[2])
            r = u * (1.2 + min(it[3], 14) * 0.16)
            for j in range(min(5, 1 + it[3] // 3)):
                ox, oy = ((j * 37) % 7 - 3) * u * 0.9, ((j * 53) % 5 - 2) * u * 0.9
                d.rectangle([x + ox - r * 0.5, y + oy - r * 0.4, x + ox + r * 0.5, y + oy + r * 0.4], fill=INK + (235,))
    if not sh.known.all():
        # (a road is not drawn off the edge of the sheet: the table shows through)
        off = Image.fromarray((np.transpose(~sh.known) * 255).astype(np.uint8), "L").resize((W, H), Image.Resampling.NEAREST)
        c.img.paste(Image.new("RGBA", (W, H), TABLE + (255,)), mask=off)
        d = ImageDraw.Draw(c.img, "RGBA")
    if sh.outline is not None and sh.outline.any():
        o = Image.fromarray((np.transpose(sh.outline) * 255).astype(np.uint8), "L").resize((W, H), Image.Resampling.BILINEAR)
        ink = Image.new("RGBA", (W, H), (250, 226, 120, 255))
        c.img.paste(ink, mask=o.point(lambda v: 255 if v > 60 else 0))
        d = ImageDraw.Draw(c.img, "RGBA")
    for it in sh.items:
        if it[0] == "arrow":
            path = [px(x, y) for x, y in arrow_path(it[1], it[2])]
            col = (THEIRS if it[3] == "attack" else (214, 132, 40) if it[3] == "fire" else OURS) + (235,)
            wide = int(u * (3.2 if it[3] in ("attack", "main") else 1.6))
            d.line(path, fill=col, width=wide, joint="curve")
            (x0, y0), (x1, y1) = path[-3], path[-1]
            a = math.atan2(y1 - y0, x1 - x0)
            h = u * (8 if it[3] in ("attack", "main") else 5)
            d.polygon([(x1 + math.cos(a) * h, y1 + math.sin(a) * h),
                       (x1 + math.cos(a + 2.4) * h, y1 + math.sin(a + 2.4) * h),
                       (x1 + math.cos(a - 2.4) * h, y1 + math.sin(a - 2.4) * h)], fill=col)
    for it in sh.items:
        if it[0] == "unit":
            _counter(d, px(it[1], it[2]), cu * (1.25 if len(it) > 9 else 1.0), it[3], it[4], it[5], it[6], it[7],
                     it[9] if len(it) > 9 else 2)
        elif it[0] == "inst":
            _installation(d, px(it[1], it[2]), cu, it[3], it[4] if len(it) > 4 else True,
                          it[5] if len(it) > 5 else False)
        elif it[0] == "order":
            x, y = px(it[1], it[2])
            col = (OURS if it[3] in ("hold", "air") else (176, 132, 30)) + (255,)
            if it[3] == "hold":            # a held line: the fieldwork sign
                d.arc([x - u * 9, y - u * 5, x + u * 9, y + u * 9], 200, 340, fill=col, width=int(u * 1.6))
                for j in range(-2, 3):
                    d.line([x + j * u * 3.4, y - u * 4.4 + abs(j) * u * 1.2, x + j * u * 3.4, y - u * 7 + abs(j) * u * 1.2],
                           fill=col, width=int(u))
            elif it[3] == "arty":          # the guns' priority: a target sign
                d.ellipse([x - u * 5, y - u * 5, x + u * 5, y + u * 5], outline=col, width=int(u * 1.3))
                d.line([x - u * 8, y, x + u * 8, y], fill=col, width=int(u))
                d.line([x, y - u * 8, x, y + u * 8], fill=col, width=int(u))
            else:
                d.polygon([(x, y - u * 6), (x + u * 7, y + u * 4), (x, y + u), (x - u * 7, y + u * 4)], outline=col)
        elif it[0] == "mark":
            x, y = px(it[1], it[2])
            col = (60, 130, 60, 255) if it[3] == "rally" else (190, 50, 40, 255)
            d.ellipse([x - u * 3, y - u * 3, x + u * 3, y + u * 3], outline=col, width=int(u * 1.2))
        elif it[0] == "you":
            x, y = px(it[1], it[2])
            d.ellipse([x - u * 4, y - u * 4, x + u * 4, y + u * 4], fill=(250, 240, 150, 255), outline=INK + (255,),
                      width=int(u))
            d.ellipse([x - u * 1.3, y - u * 1.3, x + u * 1.3, y + u * 1.3], fill=INK + (255,))
    del ours, theirs


def _counter(d, at, u, own, kind, strength, stale, fort, echelon=2):
    """A unit as the staff draw it: a box in its side's colour with its arm inside, its size above, and a
    stroke beneath for each part of its strength.  A stale report is drawn broken."""
    x, y = at
    col = (OURS if own else THEIRS) + (255 if not stale else 150,)
    w, h = u * 9, u * 6
    box = [x - w, y - h, x + w, y + h]
    d.rectangle(box, fill=(236, 228, 204, 235 if not stale else 150), outline=col, width=int(u * 1.5))
    if kind == "armour":
        d.ellipse([x - w * 0.62, y - h * 0.5, x + w * 0.62, y + h * 0.5], outline=col, width=int(u * 1.3))
    else:
        d.line([x - w, y - h, x + w, y + h], fill=col, width=int(u * 1.2))
        d.line([x - w, y + h, x + w, y - h], fill=col, width=int(u * 1.2))
    for j in range(echelon):               # a battalion: two strokes over the box; a regiment: three
        sx = x + (j - (echelon - 1) / 2.0) * u * 3.0
        d.line([sx, y - h - u * 4.2, sx, y - h - u * 1.2], fill=col, width=int(u * 1.3))
    for j in range(strength):
        d.rectangle([x - w + j * u * 4.6, y + h + u * 1.4, x - w + j * u * 4.6 + u * 3.2, y + h + u * 3], fill=col)
    if fort:
        d.arc([x - w - u * 4, y - h - u * 2, x + w + u * 4, y + h + u * 9], 200, 340, fill=col, width=int(u * 1.3))


def _installation(d, at, u, kind, own=True, stale=False):
    x, y = at
    base_col = (40, 96, 60) if own else THEIRS
    col = base_col + (145 if stale else 255,)
    r = u * 4
    if kind == "artillery":
        d.ellipse([x - r * 0.6, y - r * 0.6, x + r * 0.6, y + r * 0.6], fill=col)
        d.rectangle([x - r, y - r, x + r, y + r], outline=col, width=int(u))
    elif kind in ("hq",):
        d.rectangle([x - r, y - r * 0.7, x + r, y + r * 0.7], outline=col, width=int(u * 1.2))
        d.line([x - r, y - r * 0.7, x - r, y + r * 1.8], fill=col, width=int(u * 1.2))
    elif kind in ("aid", "hospital"):
        d.rectangle([x - r, y - r, x + r, y + r], fill=(240, 236, 224, 255), outline=col, width=int(u))
        d.line([x - r * 0.6, y, x + r * 0.6, y], fill=(190, 40, 40, 255), width=int(u * 1.6))
        d.line([x, y - r * 0.6, x, y + r * 0.6], fill=(190, 40, 40, 255), width=int(u * 1.6))
    elif kind == "airfield":
        d.line([x - r * 1.4, y, x + r * 1.4, y], fill=col, width=int(u * 1.4))
        d.line([x, y - r, x, y + r * 0.8], fill=col, width=int(u * 1.4))
    elif kind in ("fortress",):
        d.polygon([(x, y - r * 1.2), (x + r * 1.1, y - r * 0.3), (x + r * 0.7, y + r), (x - r * 0.7, y + r),
                   (x - r * 1.1, y - r * 0.3)], outline=col)
    else:                                  # a depot, a park, a base: stores
        d.rectangle([x - r, y - r * 0.7, x + r, y + r * 0.7], outline=col, width=int(u * 1.2))
        d.line([x - r, y - r * 0.7, x + r, y + r * 0.7], fill=col, width=int(u))


def register():
    """Give the sheet to the picture painters (icons.py) under the key 'sitmap|<token>'."""
    from . import icons
    if "sitmap" not in icons.PAINTERS:
        icons.PAINTERS["sitmap"] = (lambda arg, pw, ph: pw / float(ph), paint)
        icons.FULL.add("sitmap")


def keep(token, sh):
    if len(SHEETS) > 6:
        for k in list(SHEETS)[:-4]:
            del SHEETS[k]
    SHEETS[token] = sh
