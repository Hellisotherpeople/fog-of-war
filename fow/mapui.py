"""The battlefield map in your hand: ground you've walked, your section's marks on it, and the places
you've been told about.

Only what the soldier knows is on the sheet.  Unexplored ground stays blank, and an enemy appears at
the moment you can see him and no sooner.  The pencil is yours: 1 to 5 write a danger, a rally point,
a firing position, a cache or a casualty, and 0 rubs one out.
"""
from __future__ import annotations

import tcod.event as E

from . import marks as MK
from . import tiles as T
from .constants import SCREEN_H, SCREEN_W, UI_DIM, UI_HI, UI_TEXT
from .senses import player_can_see_actor


class MapState:
    """A full-screen sheet of the ground in hand."""

    title = "Battlefield map"

    def __init__(self, app, game, play=None, live=None):
        self.app = app
        self.game = game
        self.play = play
        self.live = bool(play) if live is None else live    # (a dead man reviews, he doesn't walk)
        p = game.player
        self.cx, self.cy = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
        self.vx0: int = 0
        self.vy0: int = 0
        self._scrolled = False
        self.scale = 1              # z: tiles to a character (1, 2, 4): the near ground, or the whole fight
        self.note = ""
        self.inspect = None

    # ---------------------------------------------------------------- view
    def _view_size(self, con=None):
        W = con.width if con is not None else getattr(self, "_w", SCREEN_W)
        H = con.height if con is not None else getattr(self, "_h", SCREEN_H)
        return max(10, W - 33), max(6, H - 7)

    def _scroll(self, vw, vh):
        m = self.game.map
        self.cx = max(0, min(m.w - 1, self.cx))
        self.cy = max(0, min(m.h - 1, self.cy))
        s = self.scale
        if not self._scrolled:
            self._scrolled = True
            self.vx0, self.vy0 = self.cx - vw * s // 2, self.cy - vh * s // 2
        if self.cx < self.vx0 + 2 * s:
            self.vx0 = self.cx - 2 * s
        elif self.cx > self.vx0 + (vw - 3) * s:
            self.vx0 = self.cx - (vw - 3) * s
        if self.cy < self.vy0 + s:
            self.vy0 = self.cy - s
        elif self.cy > self.vy0 + (vh - 2) * s:
            self.vy0 = self.cy - (vh - 2) * s
        self.vx0 = max(0, min(m.w - vw * s, self.vx0))
        self.vy0 = max(0, min(m.h - vh * s, self.vy0))

    def render(self, con):
        con.clear()
        self._w, self._h = con.width, con.height
        W, H = con.width, con.height
        g = self.game
        m = g.map
        p = g.player
        ox, oy = 2, 2
        vw, vh = self._view_size(con)
        self._scroll(vw, vh)
        con.print(2, 0, f"BATTLEFIELD MAP - {m.name} ({g.time_feel()}, {g.weather})  [{self.scale}x]", fg=UI_HI)
        sheet = "with a map sheet" if p.has_tool("map") is not None else "from what you remember of the walk"
        px, py = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
        dx, dy = self.cx - px, self.cy - py
        if not dx and not dy:
            where = "you are here"
        else:
            from .play import yards
            from .senses import direction_word
            where = f"{direction_word(dx, dy)}, {yards(max(abs(dx), abs(dy)))}"
        con.print(2, 1, f"Grid {self.cx}, {self.cy} - {where}; pencilled {sheet}.", fg=UI_DIM)
        # ground
        s = self.scale
        pick = _significant(m, self.vx0, self.vy0, vw, vh, s) if s > 1 else None
        for vy in range(vh):
            if self.vy0 + vy * s >= m.h:
                break
            for vx in range(vw):
                x = self.vx0 + vx * s
                y = self.vy0 + vy * s
                if x >= m.w:
                    break
                if pick is not None and vx < pick.shape[0] and vy < pick.shape[1]:
                    # (several tiles to a character: the one that matters most on a map - a house, a road, water)
                    x, y = x + int(pick[vx, vy]) // s, y + int(pick[vx, vy]) % s
                if not m.explored[x, y]:
                    con.print(ox + vx, oy + vy, " ", fg=(40, 40, 40), bg=(10, 10, 10))
                    continue
                t = int(m.t[x, y])
                ch = chr(int(T.GLYPHS[t, int(m.var[x, y]) % T.MAXV]))
                bg = tuple(int(c) for c in T.BG[t]) if not m.visible[x, y] else \
                    tuple(int(min(255, int(c) * 1.25)) for c in T.BG[t])
                if (x // s) % 10 == 0 or (y // s) % 10 == 0:
                    bg = tuple(min(255, c + 16) for c in bg)          # the grid, for reporting a place
                con.print(ox + vx, oy + vy, ch, fg=tuple(int(c) for c in T.FG[t]), bg=bg)
        # things on it
        for a in g.actors:
            if not a.alive:
                continue
            own = a is p or (a.side == p.side and p.squad is not None and a.squad is p.squad)
            if not own and not player_can_see_actor(g, a):
                continue
            x, y = a.x, a.y
            if not (self.vx0 <= x < self.vx0 + vw * s and self.vy0 <= y < self.vy0 + vh * s):
                continue
            con.print(ox + (x - self.vx0) // s, oy + (y - self.vy0) // s, "@" if a is p else "·",
                      fg=(255, 245, 140) if a is p else (130, 190, 255) if a.side == p.side else (255, 95, 75))
        for v in g.vehicles:
            if v.dead:
                continue
            x, y = v.x, v.y
            if not (self.vx0 <= x < self.vx0 + vw * s and self.vy0 <= y < self.vy0 + vh * s):
                continue
            if v.side != p.side and p.vehicle is not v and not any(
                    m.in_bounds(cx, cy) and m.visible[cx, cy] for cx, cy in v.cells()):
                continue
            con.print(ox + (x - self.vx0) // s, oy + (y - self.vy0) // s, "▮",
                      fg=(120, 190, 255) if v.side == p.side else (255, 95, 75))
        # captured-paper intelligence (enemy bunkers, MG nests, depots, HQs)
        _INTEL_CH = {"bunker": "B", "mg": "M", "depot": "D", "hq": "H", "arty": "A"}
        for rec in (p.ai.get("map_intel") or ()):
            ix_, iy_ = int(rec.get("x", -1)), int(rec.get("y", -1))
            if self.vx0 <= ix_ < self.vx0 + vw * s and self.vy0 <= iy_ < self.vy0 + vh * s:
                con.print(ox + (ix_ - self.vx0) // s, oy + (iy_ - self.vy0) // s,
                          _INTEL_CH.get(rec.get("kind", ""), "!"), fg=(245, 130, 95))
        _draw_plan(self, con, ox, oy, vw, vh)
        legend = self._objectives() if p.has_tool("map") is not None else []
        for letter, o, who, mine in legend:
            if not (self.vx0 <= o.x < self.vx0 + vw * s and self.vy0 <= o.y < self.vy0 + vh * s):
                continue
            con.print(ox + (o.x - self.vx0) // s, oy + (o.y - self.vy0) // s, letter, fg=(20, 20, 20) if mine else self._held_col(who),
                      bg=(250, 220, 120) if mine else None)
        for x, y, mk in MK.on_map(g, p.side):
            if not (self.vx0 <= x < self.vx0 + vw * s and self.vy0 <= y < self.vy0 + vh * s):
                continue
            ch = MK.KINDS[mk["kind"]][0]
            con.print(ox + (x - self.vx0) // s, oy + (y - self.vy0) // s, ch, fg=MK.color(mk, g.turn))
        for x, y, rec, col in MK.sightings(g):
            if not (self.vx0 <= x < self.vx0 + vw * s and self.vy0 <= y < self.vy0 + vh * s):
                continue
            con.print(ox + (x - self.vx0) // s, oy + (y - self.vy0) // s, "▮" if rec.get("v") else "×", fg=col)
        # cursor
        if self.vx0 <= self.cx < self.vx0 + vw * s and self.vy0 <= self.cy < self.vy0 + vh * s:
            t = int(m.t[self.cx, self.cy])
            ch = chr(int(T.GLYPHS[t, int(m.var[self.cx, self.cy]) % T.MAXV])) if m.explored[self.cx, self.cy] else " "
            con.print(ox + (self.cx - self.vx0) // s, oy + (self.cy - self.vy0) // s, ch, fg=(20, 20, 20), bg=(245, 225, 120))
        # the mark list, nearest first (reserve room for OBJECTIVES below)
        sx = W - 30
        con.print(sx, 1, "YOUR MARKS", fg=UI_HI)
        rows = sorted(MK.on_map(g, p.side),
                      key=lambda t: max(abs(t[0] - px), abs(t[1] - py)))
        if not rows:
            con.print(sx, 2, "None yet. 1-5 write one.", fg=UI_DIM)
        obj_reserve = (min(len(legend), 8) + 2) if legend else 0
        room = max(3, H - 7 - obj_reserve)
        self._mark_rows = rows[:room]
        for i, (x, y, mk) in enumerate(self._mark_rows):
            d = max(abs(x - px), abs(y - py))
            glyph, name, _c = MK.KINDS[mk["kind"]]
            label = f"{name} '{mk['note']}'" if mk.get("note") else name
            con.print(sx, 2 + i, f"{glyph} {label[:14]}  {d * 2}m ({x},{y})"[:29], fg=MK.color(mk, g.turn))
        y = 2 + max(1, len(self._mark_rows)) + 1      # (below the marks, or below "None yet", with a gap)
        self._obj_rows = []
        if legend and y < H - 5:
            con.print(sx, y, "OBJECTIVES", fg=UI_HI)
            con.print(sx + 11, y, "ours", fg=self._held_col(p.side))
            con.print(sx + 16, y, "theirs", fg=self._held_col("x"))
            con.print(sx + 23, y, "?", fg=self._held_col(None))
            y += 1
            for letter, o, who, mine in legend:
                if y >= H - 4:
                    break
                d = max(abs(o.x - px), abs(o.y - py))
                tail = f" {d * 2}m"
                name = o.name[4:] if o.name.startswith("the ") else o.name
                room_o = 29 - 2 - len(tail) - (2 if mine else 0)
                con.print(sx, y, f"{letter} {name[:room_o]}{tail}" + (" <" if mine else ""),
                          fg=self._held_col(who), bg=(60, 52, 24) if mine else None)
                self._obj_rows.append((y, o.x, o.y))
                y += 1
        # the edge of the sheet
        con.print(1, H - 4, MK.LINE + "  ×/▮ last seen  B/M/D/H intel", fg=UI_DIM)
        con.print(1, H - 3, "0 rub out  Enter walk  o send  r rally  e note  f arty  s smoke  z zoom  Tab obj  Home you  / find  Esc",
                  fg=UI_DIM)
        if self.inspect is not None and self.play is not None:
            lines, _title = self.play.describe_tile(self.inspect[0], self.inspect[1], brief=True)
            shown = lines[-6:]
            if shown:
                bw = min(W - 4, max(len(ln) for ln, _ in shown) + 4)
                y0 = H - 3 - len(shown) - 1
                con.draw_rect(1, y0, bw, len(shown), ord(" "), bg=(16, 18, 22))
                for i, (ln, col) in enumerate(shown):
                    con.print(2, y0 + i, ln[:bw - 2], fg=col, bg=(16, 18, 22))
        if self.note:
            con.print(2, H - 5, self.note[:W - 4], fg=(240, 190, 120))

    # ---------------------------------------------------------------- input
    @staticmethod
    def _held_col(who, side=None):
        return (230, 220, 120) if who is None else (255, 140, 120) if who == "x" else (140, 200, 255)

    def _objectives(self):
        """[(letter, objective, 'ours'-side / "x" for theirs / None for not known, whether your orders name it)],
        nearest first. The moving window holds several sectors' ground (and several churches): each gets
        its own letter, the nearest A, and the one your orders send you to is picked out. Who holds what is
        what you've seen, been told or had reported, not the truth of it. (orders.legend: the same letters
        as the minimap and the pencil marks on the view.)"""
        g = self.game
        p = g.player
        from .orders import legend
        return [(e["letter"], e["ob"], p.side if e["held"] == "ours" else None if e["held"] is None else "x",
                 e["mine"]) for e in legend(g)]

    def _speak(self):
        """For a screen reader: the cursor's ground and the marks on it, nothing more."""
        if not (getattr(self.app, "settings", None) or {}).get("screen_reader"):
            return
        from . import screenreader
        p = self.game.player
        px, py = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
        dx, dy = self.cx - px, self.cy - py
        from .senses import direction_word
        where = "here" if not dx and not dy else direction_word(dx, dy)
        lines, _t = (self.play.describe_tile(self.cx, self.cy, brief=True) if self.play is not None
                     else ([], None))
        marks = ", ".join(mk["kind"] for mk in MK.at(self.game, self.cx, self.cy))
        spoken = "; ".join(t for t, _c in lines[:2])
        screenreader.say(f"{where}, {self.cx}, {self.cy}. {spoken}" + (f" Marks: {marks}." if marks else ""))

    def _mark(self, kind):
        mk = MK.place(self.game, self.cx, self.cy, kind)
        if mk is None:
            self.note = "Nothing there to write on - you haven't seen it."
            return
        self.note = f"Marked: {MK.KINDS[kind][1]}."

    def _search(self):
        g = self.game
        m = g.map
        from .ui import search_choices
        out = []
        for label, x, y in m.labels:
            if m.in_bounds(x, y) and m.explored[x, y]:
                out.append((label, (x, y), "on the ground", UI_TEXT))
        if g.player.has_tool("map") is not None:
            for letter, o, who, mine in self._objectives():
                out.append((f"{letter} {o.name}", (o.x, o.y), "your orders" if mine else "objective",
                            (250, 220, 120)))
        for x, y, mk in MK.on_map(g, g.player.side):
            out.append((MK.KINDS[mk["kind"]][1].title(), (x, y), "your mark", MK.KINDS[mk["kind"]][2]))
        for rec in (g.player.ai.get("map_intel") or ()):
            ix_, iy_ = int(rec.get("x", -1)), int(rec.get("y", -1))
            if m.in_bounds(ix_, iy_):
                out.append((f"Intel: {rec.get('kind', 'position')}", (ix_, iy_), "captured papers", (245, 130, 95)))

        def pick(xy):
            self.cx, self.cy = xy
            self.inspect = xy
        return search_choices(self.app, "Find on the map", out, pick)

    def on_key(self, key):
        c = key.char
        mv = key.move()
        if key.sym == E.KeySym.F1 or c == "?":
            return self.play.cmd_help() if self.play is not None else None
        if c == "/":
            return self._search()
        if c in MK.KEY:
            return self._mark(MK.KEY[c])
        if c == "0":
            n = MK.clear_at(self.game, self.cx, self.cy)
            self.note = f"Rubbed out {n} mark{'s' if n != 1 else ''}." if n else "Nothing marked there."
            return
        if c == "e":
            note = MK.cycle_note(self.game, self.cx, self.cy)
            self.note = f"Note: {note}" if note else "Nothing marked there."
            return
        if c in ("n", "N"):
            p = self.game.player
            rows = sorted(MK.on_map(self.game, p.side),
                          key=lambda t: max(abs(t[0] - p.x), abs(t[1] - p.y)))
            if rows:
                i = next((i for i, (x, y, _m) in enumerate(rows) if (x, y) == (self.cx, self.cy)), -1)
                i = (i + (-1 if c == "N" else 1)) % len(rows)
                self.cx, self.cy = rows[i][0], rows[i][1]
                self._speak()
            return
        if key.sym == E.KeySym.HOME or c == "@":
            p = self.game.player
            self.cx, self.cy = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
            return self._speak()
        if key.sym == E.KeySym.PAGEUP:
            self.cy -= 10 * self.scale
            self.inspect = None
            return self._speak()
        if key.sym == E.KeySym.PAGEDOWN:
            self.cy += 10 * self.scale
            self.inspect = None
            return self._speak()
        if mv:
            k = (5 if key.is_run() else 1) * self.scale
            self.cx += mv[0] * k
            self.cy += mv[1] * k
            self.inspect = None
            return self._speak()
        if c == "z":
            self.scale = {1: 2, 2: 4}.get(self.scale, 1)       # nearer, wider: the plan wants the wide sheet
            self._scrolled = False
            return
        if key.sym == E.KeySym.TAB:
            props = [q for q in self._proposals()]
            if props:
                i = (self.__dict__.get("prop_i", -1) + (-1 if key.shift else 1)) % len(props)
                self.prop_i = i
                self.cx, self.cy = props[i][1]
                self._speak()
            return
        if c == "x" or c == ";":
            self.inspect = (self.cx, self.cy)
            return
        if c == "o" and self.live and self.play is not None:
            self.app.pop()
            return self.play._order_move((self.cx, self.cy))
        if c == "r" and self.live and self.play is not None:
            self.app.pop()
            return self.play._order_rally((self.cx, self.cy))
        if c in ("f", "s") and self.live and self.play is not None:
            if not self.play._can_radio():
                self.note = "You have no radio."
                return
            self.app.pop()
            cb = self.play._fire_mission if c == "f" else self.play._smoke_mission
            return self.play.enter_mode("radio_target", (self.cx, self.cy), {"cb": cb})
        if key.sym in (E.KeySym.RETURN, E.KeySym.KP_ENTER):
            self.app.pop()
            if self.live and self.play is not None and not self.play.start_travel(self.cx, self.cy):
                self.game.msg("You can't see a way there.", "info")
            return
        if key.sym == E.KeySym.ESCAPE or c in ("M", "m", "q"):
            self.app.pop()

    def _proposals(self):
        """The obvious places: objectives, then your rally points."""
        out = [(f"{letter} {o.name}", (o.x, o.y)) for letter, o, _w, _m in self._objectives()] \
            if self.game.player.has_tool("map") is not None else []
        out += [("Rally point", (x, y)) for x, y, mk in MK.on_map(self.game, self.game.player.side)
                if mk["kind"] == "rally"]
        return out

    def on_click(self, tx, ty, b):
        W = getattr(self, "_w", SCREEN_W)
        if tx >= W - 30:
            if b == 1:
                for oy_, ox_, oyy_ in getattr(self, "_obj_rows", ()):
                    if ty == oy_:
                        self.cx, self.cy = ox_, oyy_
                        self._speak()
                        return
                rows = getattr(self, "_mark_rows", None)
                if rows is None:
                    p = self.game.player
                    rows = sorted(MK.on_map(self.game, p.side),
                                  key=lambda t: max(abs(t[0] - p.x), abs(t[1] - p.y)))
                i = ty - 2
                if 0 <= i < len(rows):
                    self.cx, self.cy = rows[i][0], rows[i][1]
                    self._speak()
            return
        ox, oy = 2, 2
        vw, vh = self._view_size()
        x, y = self.vx0 + (tx - ox) * self.scale, self.vy0 + (ty - oy) * self.scale
        if 0 <= tx - ox < vw and 0 <= ty - oy < vh:
            same = (x, y) == (self.cx, self.cy)
            self.cx, self.cy = x, y
            self._speak()
            if b == 3:
                self.inspect = (x, y)
            elif same:
                self.app.pop()
                if self.live and self.play is not None:
                    self.play.start_travel(x, y)
            return
        if b == 3:
            self.app.pop()


_WEIGHT = None


def _significant(m, x0, y0, vw, vh, s):
    """For a sheet drawn s tiles to a character: which tile of each block to show (its index in the block),
    the one a map-maker would keep - a building before a road, a road before water, a hedge before grass -
    among the ones you've seen."""
    global _WEIGHT
    import numpy as np
    if _WEIGHT is None:
        w = np.ones(len(T.DEFS), np.int16)
        for i, d in enumerate(T.DEFS):
            k = d.key
            w[i] = 9 if k.startswith(("wall", "window", "door", "floor", "embrasure", "stairs")) else \
                8 if k in ("road", "paved", "cobble", "bridge", "rail", "runway") else \
                7 if d.water else 6 if k in ("trench", "trench_snow", "wire", "sandbags", "teeth", "atditch") else \
                5 if k in ("hedge", "low_wall", "fence", "fence_h", "cliff") else 4 if d.tall else 1
        _WEIGHT = w
    bw, bh = min(vw, (m.w - x0) // s), min(vh, (m.h - y0) // s)
    if bw <= 0 or bh <= 0:
        return np.zeros((0, 0), np.int64)
    blk = (slice(x0, x0 + bw * s), slice(y0, y0 + bh * s))
    t = m.t[blk].reshape(bw, s, bh, s).transpose(0, 2, 1, 3).reshape(bw, bh, s * s)
    seen = m.explored[blk].reshape(bw, s, bh, s).transpose(0, 2, 1, 3).reshape(bw, bh, s * s)
    return np.where(seen, _WEIGHT[t], -1).argmax(axis=2)


def _arrow(dx, dy) -> str:
    return ("►" if dx > 0 else "◄") if abs(dx) >= abs(dy) else ("▼" if dy > 0 else "▲")


def _plan_marks(game):
    """The company's plan as it was given to the player's section, as marks for the sheet:
    (kind, from, to, label, colour).  Its own part is drawn heavier."""
    from . import plan as PL
    p = game.player
    sq = p.squad
    pl, role = PL.for_squad(game, sq)
    if pl is None:
        return []
    m = game.map

    def spot(key):
        if key is None:
            return None
        if len(key) == 2:
            x, y = PL.to_local(game, key)
        else:
            x, y = key[1], key[2]
        return (int(x), int(y)) if m.in_bounds(x, y) else None

    def party(r):
        pts = [s.anchor() for s in game.squads if s.side == p.side and pl["roles"].get(s.id) == r and s.anchor()]
        return (sum(a[0] for a in pts) // len(pts), sum(a[1] for a in pts) // len(pts)) if pts else None
    out = []
    blue, pale, fire, green = (110, 170, 255), (150, 180, 220), (255, 170, 90), (150, 220, 140)
    main, fix = spot(pl.get("main")), spot(pl.get("fix"))
    if pl["posture"] == "attack":
        for r, to, name, col in (("main", main, "MAIN EFFORT", blue), ("fix", fix, "SUPPORTING", pale)):
            a = party(r)
            if a and to:
                out.append(("arrow", a, to, name, col, role == r))
        a = party("support")
        if a and main:
            out.append(("fire", a, main, "FIRE", fire, role == "support"))
        lim = spot(pl.get("limit"))
        if lim:
            out.append(("limit", lim, pl["toward"], "LIMIT OF ADVANCE", (240, 220, 130), False))
        for n, ph in enumerate(pl.get("phases") or ()):
            for k in ph:
                s = spot(k)
                if s:
                    out.append(("bound", s, None, str(n + 1), (240, 220, 130), False))
    else:
        op = spot(pl.get("outpost"))
        if op:
            out.append(("post", op, None, "OUTPOST", pale, role == "outpost"))
        if main:
            out.append(("post", main, None, "MAIN LINE", blue, role == "main"))
        c = spot(pl.get("counter"))
        res = PL.to_local(game, pl["reserve_at"]) if pl.get("reserve_at") else None
        if c and res and m.in_bounds(*res):
            out.append(("fire", res, c, "COUNTER-ATTACK", green, role == "reserve"))
    if pl.get("reserve_at"):
        res = PL.to_local(game, pl["reserve_at"])
        if m.in_bounds(*res):
            out.append(("post", res, None, "RESERVE", green, role == "reserve"))
    return out


def _draw_plan(self, con, ox, oy, vw, vh):
    """The plan pencilled on the sheet: the main effort and the supporting attack as arrows, the guns' line of
    fire, the reserve, the bound each objective falls in and the line the attack stops on."""
    import tcod
    g = self.game
    if g.player.has_tool("map") is None:
        return

    def put(x, y, s, col, bg=None):
        sx, sy = ox + (x - self.vx0) // self.scale, oy + (y - self.vy0) // self.scale
        if ox <= sx and sx + len(s) <= ox + vw and oy <= sy < oy + vh:
            con.print(sx, sy, s, fg=col, bg=bg)
    for kind, a, b, label, col, mine in _plan_marks(g):
        if kind in ("arrow", "fire"):
            pts = tcod.los.bresenham(a, b).tolist()
            step = 1 if kind == "arrow" and mine else 2 if kind == "arrow" else 3
            for n, (x, y) in enumerate(pts[1:-1]):
                if n % step == 0:
                    put(int(x), int(y), "▪" if kind == "arrow" and mine else "·", col)
            if len(pts) > 3:
                hx, hy = int(pts[-2][0]), int(pts[-2][1])
                put(hx, hy, _arrow(b[0] - a[0], b[1] - a[1]), col)
                mx, my = int(pts[len(pts) // 2][0]), int(pts[len(pts) // 2][1])
                put(mx + 1, my - 1, label, (20, 20, 20), col)
        elif kind == "limit":
            tx, ty = b
            for k in range(-12, 13):                       # a line across the way the attack is going
                put(int(a[0] - ty * k + tx * 5), int(a[1] + tx * k + ty * 5), "═" if abs(ty) >= abs(tx) else "║", col)
            put(int(a[0] + tx * 5) - len(label) // 2, int(a[1] + ty * 5) + 1, label, (20, 20, 20), col)
        elif kind == "bound":
            put(a[0] + 1, a[1], label, (20, 20, 20), col)
        else:
            put(a[0] - len(label) // 2, a[1] - 1, f"[{label}]" if mine else label, (20, 20, 20), col)


def open_map(app, game, play):
    app.push(MapState(app, game, play))
