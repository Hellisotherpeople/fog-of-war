#!/usr/bin/env python3
"""Every screen a player can reach, opened and drawn.

The fuzzer presses keys at random, and so seldom opens the box three menus down that only a colonel with a
casualty on his hands is ever shown.  This goes there on purpose: it puts the player in one situation after
another (a rifleman, a general, a man in a tank seat, a prisoner, a man with a sergeant waiting on his answer),
and from the battle view presses every key, opens every menu, takes every entry of every menu and of whatever
that opens, to a sensible depth, drawing each state the way the window draws it.  Anything that raises is
reported with the keys that led to it, which replay it from the same start.

    python tools/sweep_screens.py                     every situation, in sprites and in text
    python tools/sweep_screens.py --list              the situations
    python tools/sweep_screens.py officer,title       just those
    python tools/sweep_screens.py --mode text --depth 3 --budget 400 general
    python tools/sweep_screens.py --quick             a few seconds of it (what the tests run)
    python tools/sweep_screens.py --replay 'officer|text|C > opt 2 > Return'

Keys go in through the window's own event handler (`App.dispatch`), so a key the window never passes on to
the screen is found too.  Exits 1 if anything broke.  `tests/test_screens_open.py` runs a cut-down sweep.
"""
from __future__ import annotations

import json
import os
import pickle
import sys
import tempfile
import time
import traceback
import zlib
from collections import Counter, deque

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("FOW_HOME", tempfile.mkdtemp(prefix="fow_home_"))   # never the player's saves or memorial
os.environ["FOW_DEBUG"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))          # (scene.py: ground a situation owns)

import scene as S  # noqa: E402
import tcod  # noqa: E402
import tcod.sdl.render  # noqa: E402
import tcod.event as E  # noqa: E402

from fow import keybinds  # noqa: E402
from fow.constants import SCREEN_H, SCREEN_W, VIEW_W  # noqa: E402
from fow.game import Game  # noqa: E402
from fow.play import Key, PlayState  # noqa: E402
from fow.ui import App, MenuState  # noqa: E402

MODES = {"sprites": dict(sprites=True, pictures=True), "text": dict(sprites=False, pictures=False)}
QUIET = dict(sound=False, autosave=False, fast_quiet=False, preload="off", seen_intro=True)

# ---------------------------------------------------------------------------- what gets pressed
SYMS = {"Return": "RETURN", "Esc": "ESCAPE", "Tab": "TAB", "Space": "SPACE", "Backspace": "BACKSPACE",
        "Delete": "DELETE", "Home": "HOME", "End": "END", "PgUp": "PAGEUP", "PgDn": "PAGEDOWN", "Up": "UP",
        "Down": "DOWN", "Left": "LEFT", "Right": "RIGHT", "KP5": "KP_5", "KP0": "KP_0",
        **{f"F{i}": f"F{i}" for i in (1, 5, 6, 7, 8, 9, 10, 11, 12)}}
# what the battle view answers to: every binding, every other letter it reads, the function keys
PLAY_CHARS = sorted({d for d, _l, _g in keybinds.BINDS.values() if len(d) == 1} |
                    set("/QfFrtcpig,dwaBx;mP?eoODRzCqZS@YvsV+=-GW!'TAEXNJKM<>."))
PLAY_SYMS = ["Return", "Tab", "Backspace", "Space", "Esc", "Home", "KP5", "F1", "F5", "F6", "F7", "F8", "F9",
             "F10", "F11", "Shift+Right", "Ctrl+Right"]
MODE_KEYS = ["Return", "Tab", "Shift+Tab", "Esc", "Home", "F5", "F1", "a", "A", "c", "s", ".", "f", "t", "x",
             "l", "H", "+", "-", "?", "0", "1", "2", "3", "4", "5"]
INV_KEYS = ["Return", "Tab", "PgDn", "PgUp", "Right", "Down", "Esc", "/", "s", "r", "[", "]", "i"]
INV_ITEM_KEYS = ["x", "e", "l", "u", "c", "d", "q", "Return"]
ANY_KEYS = ["Return", "Esc", "Tab", "Shift+Tab", "Space", "Backspace", "Delete", "Home", "End", "PgUp", "PgDn",
            "Up", "Down", "Left", "Right", "F1", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "KP5"] + \
    list("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789?/+-=<>[],.;'!@")
# (keys the game writes on the screen for the player to press: each must reach the screen it is pressed on)
PROMISED = [d for d, _l, _g in keybinds.BINDS.values()] + ["F1", "F5", "F6", "F7", "F10", "F11", "1", "5", "0"]
CAP_OPTIONS = 40          # entries tried in one menu
CAP_ROWS = 70             # rows gone down to on a screen with a list of its own
CAP_DRIFT = 10            # keys pressed on one screen before it is opened afresh


def _event(name):
    """The window's event for a key by its name here."""
    mod = E.Modifier.NONE
    while "+" in name and len(name) > 1 and name.split("+", 1)[0] in ("Shift", "Ctrl"):
        head, name = name.split("+", 1)
        mod |= E.Modifier.SHIFT if head == "Shift" else E.Modifier.CTRL
    if name in SYMS:
        return E.KeyDown(scancode=E.Scancode.UNKNOWN, sym=getattr(E.KeySym, SYMS[name]), mod=mod)
    return E.TextInput(text=name)


class Broke(Exception):
    pass


class Sweep:
    """One headless window, one situation at a time."""

    def __init__(self, window=True, out=print):
        self.lines = []

        def say(line):
            self.lines.append(line)
            out(line)
        self.out = say
        self.app = App()
        self.app.settings.update(QUIET)
        self.app.context = self.ctx = self._present = None
        if window:
            from fow.gfx import Graphics
            self.ctx = tcod.context.new(width=1440, height=900, tileset=self.app.tileset)
            self.app.context = self.ctx
            self.app.gfx = Graphics(self.ctx, self.app.settings)
            # (everything is composed as it would be shown; only the last hand-over to a screen nobody is
            # looking at is left out, which is most of the time a frame takes here)
            self._present = tcod.sdl.render.Renderer.present
            tcod.sdl.render.Renderer.present = lambda r: None
        self.crashes = {}                 # (exception, where) -> record
        self.dead = {}                    # key -> first place it was dropped
        self.reached = Counter()          # kind of state -> how many distinct ones
        self.names = Counter()            # which: the screen's class, the menu a box came from, the mode
        self.inputs = self.frames = self.restores = 0
        self._keys = 0
        init = Key.__init__

        def counted(key, *a, **kw):       # (a key the window passes on is made into one of these)
            self._keys += 1
            init(key, *a, **kw)
        Key.__init__ = counted
        self._unpatch = lambda: setattr(Key, "__init__", init)

    def close(self):
        self._unpatch()
        if self._present is not None:
            tcod.sdl.render.Renderer.present = self._present
        if self.ctx is not None:
            self.ctx.close()

    # ------------------------------------------------------------------ one situation
    def run(self, name, mode, depth=5, budget=1500, seconds=None, thin=None):
        """thin: at most so many of the keys and clicks of any one screen, evenly taken (its entries are
        always all taken): the cut-down sweep."""
        build, prep, first = SITUATIONS[name]
        self.name, self.mode, self.prep = name, mode, prep
        self.settings0 = dict(self.app.settings, **MODES[mode])
        self._settings()
        self.game, self.build = build(), build
        try:
            self.blob = pickle.dumps(self.game, pickle.HIGHEST_PROTOCOL) if self.game is not None else None
        except Exception:
            self.blob = None                  # (a game that can't be written down is made again each time)
        self.digest0 = None
        seen, queue, late = set(), deque([((), 0)]), set()
        t0 = time.perf_counter()
        nodes = 0
        try:
            self.reset(())
        except Broke:
            return
        self.digest0 = self._digest()
        seen.add(self._sig())
        while queue and nodes < budget and (seconds is None or time.perf_counter() - t0 < seconds):
            path, deep = queue.popleft()
            nodes += 1
            began = time.perf_counter()
            try:
                self.reset(path)
            except Broke:
                continue
            # (a screen that is slow to open again - the war map draws its sheet afresh - waits till the quick
            # ones are done, and is then kept open longer between fresh starts)
            slow = time.perf_counter() - began >= 0.4
            if slow and path and path not in late and queue:
                late.add(path)
                queue.append((path, deep))
                nodes -= 1
                continue
            patience = 8 * CAP_DRIFT if slow else CAP_DRIFT
            here, war = self._sig(), self._digest()
            drift = []
            moves = first if first and not path else self.moves()
            if thin and not (first and not path):
                rest = [m for m in moves if m[0] not in ("opt", "menu", "kitopt")]
                keep = set(rest[::max(1, -(-len(rest) // thin))]) | {("key", "1"), ("key", "0")}   # (a mark, and off)
                moves = [m for m in moves if m[0] in ("opt", "menu", "kitopt") or m in keep]
            for move in moves:
                if seconds is not None and time.perf_counter() - t0 > 1.5 * seconds:
                    break                     # (one slow screen is not given the whole of the time)
                self.inputs += 1
                full = path + tuple(drift) + (move,)
                keys = self._keys
                try:
                    self._guard(full, "input", lambda: self.apply(move))
                    if move[0] == "key" and self._keys == keys and move[1] in PROMISED:
                        self.dead.setdefault(move[1], f"{name}|{mode}|{show(full)}")
                    self.draw(full, 1)
                except Broke:
                    drift = self._back(path)
                    continue
                sig = self._sig()
                if sig != here:
                    if sig not in seen:
                        seen.add(sig)
                        self.reached[sig[0]] += 1
                        which = sig[2].split(".")[0] if sig[0] == "box" else \
                            sig[1] if sig[0] in ("screen", "list", "mode") else ""
                        self.names[f"{sig[0]}: {which}"] += 1
                        try:
                            self.draw(full, 3)             # (a new screen: a few frames of it, and what it does alone)
                        except Broke:
                            drift = self._back(path)
                            continue
                        if deep + 1 < depth and not self._elsewhere():
                            queue.append((full, deep + 1))
                    drift = self._back(path)
                elif self._digest() != war or len(drift) >= patience or self._settings_changed():
                    drift = self._back(path)
                else:
                    drift.append(move)
        self.out(f"  {name:<18} {mode:<8} {nodes:>5} screens opened, {len(queue):>4} left unopened, "
                 f"{time.perf_counter() - t0:6.1f} s")

    def _elsewhere(self):
        """A battle begun from the menus is a battle: the situations that start in one sweep it."""
        st = self.app.states[-1] if self.app.states else None
        return self.game is None and (isinstance(st, PlayState) or type(st).__name__ == "GeneratingState")

    def _back(self, path):
        try:
            self.reset(path)
        except Broke:
            pass
        return []

    def _guard(self, path, phase, fn):
        try:
            return fn()
        except Broke:
            raise
        except Exception as ex:
            tb = traceback.extract_tb(ex.__traceback__)
            at = next((f for f in reversed(tb) if os.sep + "fow" + os.sep in f.filename), tb[-1])
            key = (type(ex).__name__, os.path.basename(at.filename), at.lineno)
            rec = self.crashes.setdefault(key, dict(n=0, where=f"{self.name}|{self.mode}|{show(path)}", phase=phase,
                                                    error=f"{type(ex).__name__}: {ex}", tb=traceback.format_exc()))
            rec["n"] += 1
            raise Broke() from ex

    # ------------------------------------------------------------------ getting to a state
    def _settings(self):
        st = self.app.settings
        if dict(st) != self.settings0:
            st.clear()
            st.update(self.settings0)
            if self.app.gfx is not None:
                self.app.gfx.enable_sprites(st["sprites"])
                self.app.gfx.check_resize(force=True)

    def _settings_changed(self):
        return dict(self.app.settings) != self.settings0

    def _digest(self):
        """Has the war moved on?  (Cheap, and on the safe side: a different answer means start again.)"""
        g = self.game
        if g is None or g.player is None:
            return None
        p = g.player
        small = (g.turn, g.clock, p.x, p.y, p.z, p.stance, p.alive, len(g.actors), len(g.vehicles), len(g.squads),
                 g.game_over, getattr(g.map, "w", 0), p.vehicle.id if p.vehicle is not None else None,
                 getattr(p, "pace", None), bool(g.__dict__.get("autopilot")), bool(p.ai.get("sleeping")))
        orders = [(sq.order.kind, sq.order.target, getattr(sq.order, "roe", None)) for sq in g.squads]
        parts = (g.rng.getstate(), [(i.t.id, getattr(i, "uses", 0), getattr(i, "rounds", 0)) for i in p.inv],
                 (p.body.hp, len(p.body.wounds)), orders, g.__dict__.get("comrades"), g.pow, g.mission,
                 len(g.__dict__.get("map_marks") or ()))
        return small, tuple(zlib.crc32(repr(v).encode()) for v in parts)

    def reset(self, path):
        """The situation as it began, then the keys of `path` again."""
        app = self.app
        self._settings()
        if self.game is not None and (self.digest0 is None or self._digest() != self.digest0):
            if self.digest0 is not None:
                kept = {k: v for k, v in (self.game.__dict__.get("_nb_cache") or {}).items() if v[0][0] != "saved"}
                if self.blob is None:
                    self.game = self.build()
                else:
                    self.game = pickle.loads(self.blob)
                    self.game._arr_turn, self.game._arr, self.game._enemy_arr = -1, None, {}
                    self.game._reset_counters()
                self.game.__dict__["_nb_cache"] = kept       # (the ground next door is the same ground)
                self.restores += 1
        self._guard((), "start", lambda: self.prep(app, self.game))
        self.draw((), 1)
        for i, move in enumerate(path):
            self._guard(path[:i + 1], "input", lambda: self.apply(move))
            self.draw(path[:i + 1], 1, present=False)

    def draw(self, path, frames=1, present=True):
        """A frame as the window's loop makes one; between frames, whatever the screen does on its own."""
        app = self.app

        def frame():
            if not app.states:
                return
            st = app.states[-1]
            con = app.console
            st.render(con)
            from fow import anim
            anim.interface(con, st, app.settings, VIEW_W)
            if app.settings.get("colorsafe"):
                from fow.colorsafe import apply as colorsafe
                colorsafe(con)
            if app.settings.get("high_contrast"):
                from fow.contrast import apply as contrast
                contrast(con)
            if app.gfx is not None and present:
                app.gfx.present(con, getattr(st, "layers", None), getattr(st, "overlay", None),
                                getattr(st, "map_offset", None))
            self.frames += 1

        def tick():
            st = app.states[-1] if app.states else None
            if st is not None and hasattr(st, "tick") and getattr(st, "wants_tick", lambda: False)():
                if hasattr(st, "anim_next"):
                    st.anim_next = 0
                st.tick()

        for i in range(frames):
            self._guard(path, "draw", frame)
            if i + 1 < frames:
                self._guard(path, "tick", tick)

    # ------------------------------------------------------------------ one input
    def apply(self, move):
        app = self.app
        if not app.states:
            return
        st = app.states[-1]
        ps = st if isinstance(st, PlayState) else None
        kind = move[0]
        app._last_kp_period = app._last_kp_digit = 0.0      # (fingers are slower than this: each key is its own)
        if kind == "key":
            return app.dispatch(_event(move[1]))
        if kind == "down":                                  # down a screen's own list to a row, and a key there
            for _ in range(move[1]):
                app.dispatch(_event("Down"))
            return app.dispatch(_event(move[2]))
        if kind == "opt":                                   # an entry of the box on top
            pop = ps.popups[-1] if ps is not None and ps.popups else None
            if pop is not None and move[1] < len(pop.options):
                pop.sel = move[1]
                app.dispatch(_event("Return"))
            return
        if kind == "menu":                                  # an entry of a full-screen list
            if isinstance(st, MenuState) and move[1] < len(st.options):
                st.sel = move[1]
                app.dispatch(_event("Return"))
            return
        if kind == "click":                                 # a text cell, any screen
            if hasattr(st, "on_click"):
                x, y = move[1], move[2]
                st.on_click(x + 0.5, y + 0.5, move[3]) if ps is not None else st.on_click(x, y, move[3])
                if hasattr(st, "on_release"):
                    st.on_release(x, y, move[3])
            return
        if kind == "wheel":
            if hasattr(st, "on_wheel"):
                st.on_wheel(move[1])
            return
        if ps is None:
            return
        if kind in ("rclick", "lclick", "hover", "at"):     # a place on the ground
            cell = self._cell(ps, move[1], move[2])
            if cell is None:
                return
            ps.on_mouse_motion(*cell)
            ps.hover_t = ps.look_t = 0.0                    # (the look has rested there long enough to be told)
            ps.hover_quiet = False
            if kind == "rclick":
                ps.on_click(cell[0], cell[1], 3)
            elif kind == "lclick":
                ps.on_click(cell[0], cell[1], 1)
            elif kind == "at":
                app.dispatch(_event(move[3]))
            return
        inv = ps.inv_screen
        if inv is None:
            return
        if kind == "cell":                                  # a thing in the kit, and what is done with it
            if move[1] < len(inv.cells):
                inv.cursor = move[1]
                if move[2] == "menu":
                    x, y, _w, _h = inv.cells[move[1]]["rect"]
                    inv.on_click(x, y, 3)
                else:
                    app.dispatch(_event(move[2]))
        elif kind == "kitopt":
            if inv.menu is not None and move[1] < len(inv.menu.options):
                inv.menu.sel = move[1]
                app.dispatch(_event("Return"))

    @staticmethod
    def _cell(ps, x, y):
        """The text cell (fractional) the middle of a ground tile is drawn at, if it is in view."""
        cam = ps.cam
        gfx = getattr(ps.app, "gfx", None)
        if cam.fx0 is not None:
            c = ((x - cam.fx0 + 0.5) * cam.tx, (y - cam.fy0 + 0.5) * cam.ty)
        else:
            kx, ky = gfx.map_scale() if gfx is not None else (1.0, 1.0)
            c = ((x - cam.x0 + 0.5) * kx, (y - cam.y0 + 0.5) * ky)
        return c if ps._map_at(*c) == (x, y) else None

    # ------------------------------------------------------------------ what can be done from here
    def moves(self):
        app = self.app
        if not app.states:
            return []
        st = app.states[-1]
        key = lambda names: [("key", n) for n in names]     # noqa: E731
        grid = [("click", x, y, 1) for y in range(2, SCREEN_H, 6) for x in range(3, SCREEN_W, 13)]
        if isinstance(st, PlayState):
            ps = st
            g = ps.game
            if g.map is None or g.player is None:
                return key(["Esc", "Return"])
            inv = ps.inv_screen
            if inv is not None:
                if inv.menu is not None:
                    return [("kitopt", i) for i, o in enumerate(inv.menu.options) if o[3]][:CAP_OPTIONS] + key(["Esc"])
                out, had = key(INV_KEYS), set()
                for k, c in enumerate(inv.cells):
                    it = c.get("item")
                    what = (c["kind"], it.t.id if it is not None else None, c["pane"] is inv.own)
                    if what in had or (it is None and c["kind"] not in ("search", "tab")):
                        continue
                    had.add(what)
                    out += [("cell", k, a) for a in (["menu"] + INV_ITEM_KEYS if it is not None else ["Return"])]
                return out
            if ps.popups:
                pop = ps.popups[-1]
                opts = [("opt", i) for i in pop.indices() if pop.options[i][3]][:CAP_OPTIONS]
                return opts + key(["Down", "/", "y", "Esc"]) + [("wheel", -1)]
            places = self._places(ps)
            if ps.mode != "normal":
                return [("at", x, y, "Return") for _w, x, y in places[:6]] + \
                    [("hover", x, y) for _w, x, y in places[:6]] + key(MODE_KEYS)
            out = key(PLAY_CHARS) + key(PLAY_SYMS)
            out += [("rclick", x, y) for _w, x, y in places] + [("hover", x, y) for _w, x, y in places]
            out += [("lclick", x, y) for _w, x, y in places[:3]]
            out += [("click", x, y, b) for y in range(1, SCREEN_H, 4) for x in (VIEW_W + 3, VIEW_W + 18, SCREEN_W - 4)
                    for b in (1, 3)] + [("wheel", 1), ("wheel", -1)]
            return out
        if isinstance(st, MenuState):
            return [("menu", i) for i in range(len(st.options))][:CAP_OPTIONS] + \
                key(["Down", "/", "Esc", "Left", "Right", "Tab", "F1", "?", "PgDn"]) + [("wheel", -1)]
        rows = max([len(v) for k, v in st.__dict__.items() if k in ("items", "rows", "sections", "options", "entries",
                                                                     "lines", "units", "binds")
                    and isinstance(v, (list, tuple, dict))] + [len(getattr(type(st), "ROWS", ()))])
        down = [("down", n, k) for n in range(1, min(rows, CAP_ROWS)) for k in ("Return", "Right", "Left")] \
            if isinstance(st.__dict__.get("sel"), int) else []
        return key(ANY_KEYS) + down + grid + [("wheel", -1), ("wheel", 1)]

    @staticmethod
    def _places(ps):
        """Somewhere of each kind in reach to point at: yourself, a friend, one of theirs, a casualty, a vehicle,
        things lying about, the kinds of ground and whatever has been built on it."""
        g = ps.game
        p = g.player
        m = g.map
        px, py = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
        out, had = [("you", px, py)], set()

        def add(what, x, y, cap=1):
            if had_n[what] < cap and m.in_bounds(x, y) and (x, y) not in had:
                had_n[what] += 1
                had.add((x, y))
                out.append((what, x, y))
        had_n = Counter()
        near = lambda o: max(abs(o.x - px), abs(o.y - py))          # noqa: E731
        for a in sorted(g.actors, key=near):
            if a is p or near(a) > 14 or a.z != p.z:
                continue
            what = ("friend" if a.side == p.side else "enemy") + ("" if a.alive else " dead") + \
                (" down" if a.alive and (a.downed or not a.body.conscious) else "") + \
                (" beside" if near(a) <= 1 else "") + ":" + (a.role if near(a) <= 1 else "") + \
                (a.state if a.state != "ok" else "")
            add(what, a.x, a.y)
        for v in sorted(g.vehicles, key=near):
            if near(v) <= 20:
                add(("our " if v.side == p.side else "their ") + ("wreck" if v.dead else v.vt.vtype) +
                    (" beside" if near(v) <= 2 else ""), v.x, v.y)
        lying = [xy for xy, items in m.items.items() if items and max(abs(xy[0] - px), abs(xy[1] - py)) <= 10]
        for x, y in sorted(lying, key=lambda xy: (max(abs(xy[0] - px), abs(xy[1] - py)), xy)):
            add("things" + (" beside" if max(abs(x - px), abs(y - py)) <= 1 else ""), x, y)
        for r in range(1, 13):
            for dx, dy in ((r, 0), (0, r), (-r, 0), (0, -r), (r, r), (-r, -r), (r, -r), (-r, r)):
                x, y = px + dx, py + dy
                if m.in_bounds(x, y):
                    add("ground:" + m.tile(x, y).key + (" beside" if r == 1 else ""), x, y)
        for rec in getattr(m, "gen_positions", ()) or ():
            if max(abs(rec["x"] - px), abs(rec["y"] - py)) <= 20:
                add("post:" + str(rec.get("kind")), rec["x"], rec["y"])
        return out[:28]

    # ------------------------------------------------------------------ what a state is
    def _sig(self):
        """What screen this is, coarsely: two boxes with the same entries from the same hand are one."""
        app = self.app
        if not app.states:
            return ("closed",)
        st = app.states[-1]
        if isinstance(st, PlayState):
            g = st.game
            inv = st.inv_screen
            if inv is not None:
                menu = inv.menu
                return ("kit", bool(inv.sources), inv.held is not None,
                        tuple(str(o[1])[:16] for o in menu.options if isinstance(o[1], str)) if menu else None)
            if st.popups:
                pop = st.popups[-1]
                cb = pop.data.get("cb")
                vals = tuple(sorted({str(o[1])[:18] for o in pop.options if isinstance(o[1], (str, bool, type(None)))}))
                return ("box", len(st.popups), getattr(cb, "__qualname__", ""), pop.kind, vals[:14],
                        bool(pop.lines), bool(pop.pic))
            if st.mode != "normal":
                return ("mode", st.mode, (st.pending or {}).get("kind") if isinstance(st.pending, dict) else None)
            return ("battle", g.game_over, g.player.body.conscious if g.player is not None else None,
                    g.__dict__.get("domain"), bool(g.__dict__.get("autopilot")), g.map is None)
        if isinstance(st, MenuState):
            return ("list", type(st).__name__, str(st.title)[:30], len(st.options) if len(st.options) < 4 else 4)
        d = st.__dict__
        tell = tuple((k, d[k][0] if isinstance(d[k], tuple) and d[k] else d[k])
                     for k in ("tab", "page", "mode", "view", "layer", "kind", "section", "pane", "focus", "typing",
                               "picking", "stage", "step", "order", "level", "zoom", "show", "topic", "unit", "what",
                               "sub", "capturing", "confirm", "awaiting", "orders_menu", "live", "inspect")
                     if k in d and isinstance(d[k][0] if isinstance(d[k], tuple) and d[k] else d[k],
                                              (str, int, bool, type(None))))
        return ("screen", type(st).__name__, getattr(st, "play", None) is not None, tell,
                str(getattr(st, "title", ""))[:30])


def show(path):
    """The keys of a path, as a person would read them."""
    out = []
    for m in path:
        k = m[0]
        out.append(m[1] if k == "key" else f"opt {m[1]}" if k == "opt" else f"entry {m[1]}" if k == "menu" else
                   f"click {m[1]},{m[2]},{m[3]}" if k == "click" else f"wheel {m[1]}" if k == "wheel" else
                   f"down {m[1]},{m[2]}" if k == "down" else
                   f"{k} {m[1]},{m[2]}" + (f",{m[3]}" if k == "at" else "") if k in ("rclick", "lclick", "hover", "at")
                   else f"cell {m[1]},{m[2]}" if k == "cell" else f"kitopt {m[1]}")
    return " > ".join(out) or "(as it starts)"


def parse(text):
    """`show`, read back."""
    out = []
    for w in [w.strip() for w in text.split(" > ") if w.strip() and w.strip() != "(as it starts)"]:
        head, _, rest = w.partition(" ")
        if head == "opt" and rest.isdigit():
            out.append(("opt", int(rest)))
        elif head == "entry" and rest.isdigit():
            out.append(("menu", int(rest)))
        elif head == "kitopt" and rest.isdigit():
            out.append(("kitopt", int(rest)))
        elif head == "wheel":
            out.append(("wheel", int(rest)))
        elif head == "click":
            out.append(("click", *[int(v) for v in rest.split(",")]))
        elif head in ("rclick", "lclick", "hover"):
            out.append((head, *[int(v) for v in rest.split(",")]))
        elif head == "at":
            x, y, k = rest.split(",", 2)
            out.append(("at", int(x), int(y), k))
        elif head == "down":
            n, k = rest.split(",", 1)
            out.append(("down", int(n), k))
        elif head == "cell":
            k, a = rest.split(",", 1)
            out.append(("cell", int(k), a))
        else:
            out.append(("key", w))
    return tuple(out)


# ---------------------------------------------------------------------------- the situations
def _play(app, g):
    ps = PlayState(app, g)
    app.states = [ps]
    return ps


def real(theatre, nation, role, seed, **setup):
    """A battle as the game makes one, on one field (a field is quick to put back as it was)."""
    return lambda: Game(theatre, nation, role, seed=seed,
                        setup=dict(dict(battlefield="standard", seamless=False), **setup))


def crowd(role="squad_leader", rank=None, w=64, h=48, **kw):
    """A field with one of everything on it to point at: your section, a man down, a medic, theirs in view
    and one with his hands up, a tank of each side, a wreck, kit on the grass, a house, posts, an objective."""
    def build():
        g = S.field(w, h, role=role, rank=rank, seed=3, at=(20, 20), **kw)
        p = g.player
        sq = p.squad
        S.man(g, 21, 20, squad=sq)
        S.man(g, 20, 21, squad=sq, role="medic")
        S.man(g, 19, 21, squad=sq, role="lmg_gunner")
        S.wounded(g, 19, 20, squad=sq, down=True)
        S.radio(S.man(g, 21, 21, squad=sq, role="radioman"))
        S.section(g, 24, 25, 3)
        S.enemies(g, 34, 20, 3)
        S.enemy(g, 21, 19).state = "surrendered"
        S.wounded(g, 20, 19, nation=S.enemy_nation(g), down=True)
        S.vehicle(g, 24, 16)
        S.vehicle(g, 36, 26, "pz4", side=S.other_side(p.side))
        S.vehicle(g, 15, 15, "m3_ht").dead = True
        for k, xy in enumerate(((20, 22), (22, 20), (18, 18))):
            for iid in ("bandage", "mk2", "ration", "m1_garand")[k:k + 2]:
                g.map.add_item(xy[0], xy[1], S.Item(iid))
        S.house(g, 40, 30, cellar=True)
        for kind, x in (("depot", 8), ("aid", 14), ("hq", 28)):
            S.post(g, kind, x, 34)
        S.objective(g, 44, 20)
        S.objective(g, 12, 8, "The crossroads", owner=p.side)
        g.update_orders(force=True)
        return g
    return build


def _with(build, change):
    """A situation, and then something done to it."""
    def made():
        g = build()
        change(g)
        return g
    return made


def _hurt(g, out=False):
    p = g.player
    p.body.wounds.append(S.Wound("l_leg", 2.0, "gunshot"))
    p.body.wounds.append(S.Wound("torso", 1.0, "shrapnel"))
    p.body.hp["l_leg"] = 0
    p.stance = 2
    if out:
        p.body.unconscious = 40


def _seat(g):
    p = g.player
    v = next(v for v in g.vehicles if v.side == p.side and not v.dead)
    g.pop_actor_at(p)
    p.vehicle, p.x, p.y = v, v.x, v.y
    v.crew_actors.append(p)
    v.player_crewed, v.player_station = True, "commander"


# (what each kind of question carries: comrades.py and staffwork.py, where they are asked)
ASKS = dict(
    share=("offer_ration", "", "offers a ration", dict(tool="ration")),
    spare=("c_request", "Can you spare something to eat?", "asks for something to eat", dict(what="ration", auto=True)),
    stag=("c_stag", "", "will take your watch", {}),
    wont=("c_wont", "", "Miller won't move: a word?", dict(man="mate", name="Miller", auto=True)),
    advise=("c_advise", "They have our heads down. Every rifle firing at them before anybody moves?",
            "advises: win the fire fight", dict(auto=True)),
    fire=("c_signals", "The guns are free. Fire on the infantry, 300 yards east?", "guns on the infantry?",
          dict(x=34, y=20, auto=True)),
    pullback=("c_request", "2 Section: 3 men left of 9. Request permission to pull back.",
              "2 Section asks to pull back", dict(sq="other", auto=None)),
    party=("c_request", "Thompson can't walk. Two men to carry him back?", "carry Thompson back?",
           dict(task="casevac", auto=True)),
    newman=("c_newman", "A word from you would steady him.", "a word with Miller?", dict(man="mate", auto=True)),
    charge=("c_request", "Pvt. Miller ran today, in front of the others. Do you want him charged?", "charge Miller?",
            dict(man="mate", auto=False)),
    check=("c_signals", "Battalion wants your situation.", "Battalion wants your state",
           dict(auto=True, by_radio="Battalion")),
    errand=("c_runner", "Nothing from 2 Section. Shall I go and get their state?", "runner to 2 Section?",
            dict(sq="other", auto=True)),
    letters=("c_request", "2 letters to the families. They should come from you.", "2 letters to the families?",
             dict(n=2, auto=True)),
    resupply=("c_signals", "The quartermaster has 1 of your sections short of ammunition. Send 2 Section back to "
              "the dump to fill up?", "2 Section to the dump?", dict(sq="other", auto=True)),
    visit=("c_request", "Three of ours are at the aid post. Will you go and see them?", "visit the wounded?", {}),
)


def _ask(kind):
    """Somebody waiting on your answer (comrades.ask): Space nods, E opens the box."""
    def change(g):
        from fow import comrades as C
        p = g.player
        mate = next(a for a in p.squad.members if a is not p and a.alive and not a.downed)
        other = next(sq for sq in g.squads if sq.side == p.side and sq is not p.squad and sq.members)
        key, text, short, data = ASKS[kind]
        data = {k: (mate.id if v == "mate" else other.id if v == "other" else v) for k, v in data.items()}
        C.state(g)["clock"].clear()
        assert C.ask(g, mate, kind, key, text, short, 400, 1, 0, **data) is not None, kind
    return change


def _duty(g):
    """Orders from your sergeant outstanding (duty.py), so the orders book has something in it."""
    p = g.player
    sup = g.duty.watcher(g) or next(a for a in g.actors if a.side == p.side and a is not p)
    hurt = next(a for a in g.actors if a.side == p.side and a.downed and a.alive)
    for kind, target in (("help", hurt.id), ("dig", None), ("down", None)):
        g.duty.give(g, kind, sup, target)


def _medevac(g):
    _hurt(g)
    S.radio(g.player)
    g.__dict__["_sweep_medevac"] = True


def _play_medevac(app, g):
    ps = _play(app, g)
    if g.__dict__.pop("_sweep_medevac", None):
        from fow import medevac
        medevac.call(ps)                  # (the litter team is on its way when the sweep begins)
    return ps


def _auto(app, g):
    ps = _play(app, g)
    from fow.succession import autopilot_on, set_autopilot
    if not autopilot_on(g):
        set_autopilot(g, True)
    return ps


def _asleep(app, g):
    ps = _play(app, g)
    from fow import sleep
    if g.player.ai.get("sleeping") is None:
        sleep.begin(g, g.player)
        ps.__dict__["sleeping_auto"] = True
    return ps


def _prisoner(app, g):
    ps = _play(app, g)
    ps.check_over()                       # (behind the wire: the camp's own screen comes up over the ground)
    return ps


def _dead(app, g):
    from fow.ui import GameOverState
    p = g.player
    if p.alive:
        p.body.dead = True
        g.game_over = True
        g.death_text = g.death_text or "Killed in action by a rifle bullet."
    app.states = [GameOverState(app, g)]


def _memorial(app, g):
    from fow.ui import MainMenuState, MemorialState
    if not g.game_over:
        p = g.player
        g.death_text = f"{p.rank_full} {p.name}, {p.unit}. Killed in action near {g.sector.name}."
        for _ in range(3):                # (a roll with names on it: the sweep's home starts with none)
            g.write_memorial()
        g.game_over = True
    app.states = [MainMenuState(app), MemorialState(app)]


def _briefing(app, g):
    from fow.ui import BriefingState
    app.states = [BriefingState(app, g)]


def title(app, g):
    from fow.ui import MainMenuState
    app.states = [MainMenuState(app)]


def _creator(app, g):
    from fow.ui import CreatorState, MainMenuState
    app.states = [MainMenuState(app), CreatorState(app)]


def _options(app, g):
    from fow.ui import MainMenuState, OptionsState
    app.states = [MainMenuState(app), OptionsState(app)]


def _upstairs(g):
    S.put(g, g.player, 45, 33, 1)


SITUATIONS = {}


def situation(name, build, prep=_play, first=None):
    """first: the keys that are this situation's own (the rest of the battle view is swept elsewhere)."""
    SITUATIONS[name] = (build, prep, [("key", k) for k in first] if first else None)


# who you are
situation("rifleman", real("bocage44", "usa", "rifleman", 5))
situation("squad leader", real("kursk43", "germany", "squad_leader", 3))
situation("officer", real("bocage44", "usa", "officer", 7))
situation("company", real("kursk43", "ussr", "company_commander", 4))
situation("colonel", real("bocage44", "uk", "regiment_commander", 6))
situation("general", real("kursk43", "ussr", "army_commander", 2))
situation("field marshal", real("kursk43", "germany", "army_group_commander", 9))
situation("medic", real("bocage44", "usa", "medic", 8))
situation("engineer", real("kursk43", "ussr", "engineer", 5))
situation("tank crew", real("kursk43", "germany", "tank_crew", 4))
situation("gunner", real("bocage44", "usa", "artilleryman", 4))
# where you are
situation("moving world", lambda: Game("bocage44", "usa", "squad_leader", seed=5,
                                       setup=dict(battlefield="standard", reality_radius=96)))
situation("landing", real("omaha44", "usa", "rifleman", 5))
situation("agent", real("bocage44", "uk", "agent", 3, scenario="agent"))
situation("partisan", real("kursk43", "ussr", "partisan", 1, scenario="partisans"))
situation("camp", real("bocage44", "usa", "rifleman", 2, scenario="camp"))
situation("prisoner", real("bocage44", "usa", "rifleman", 2, scenario="pow"), _prisoner)
situation("pow guard", real("bocage44", "usa", "rifleman", 2, scenario="pow_guard"))
situation("drill", real("bocage44", "usa", "rifleman", 2, scenario="drill", drill="basic", service="army"))
situation("ship", lambda: Game("guadalcanal42", "usa", "sailor", seed=4,
                               setup=dict(service="navy", scenario="sea:carrier", battlefield="standard")))
situation("admiral", lambda: Game("guadalcanal42", "japan", "admiral", seed=4,
                                  setup=dict(service="navy", scenario="sea:carrier", battlefield="standard")))
situation("bomber", lambda: Game("bocage44", "uk", "bomber_pilot", seed=4,
                                 setup=dict(service="air", scenario="air:strategic", battlefield="standard")))
situation("fighter", lambda: Game("guadalcanal42", "usa", "fighter_pilot", seed=4,
                                  setup=dict(service="air", scenario="random", battlefield="standard")))
# a field with one of everything on it
situation("crowd", crowd())
situation("crowd rifleman", crowd("rifleman"))
situation("crowd officer", crowd("officer", 9))
situation("crowd colonel", crowd("regiment_commander", 13, 120, 90))
situation("tank seat", _with(crowd("tank_crew"), _seat))
situation("down", _with(crowd("rifleman"), _hurt))
situation("out cold", _with(crowd("rifleman"), lambda g: _hurt(g, True)))
situation("upstairs", _with(crowd("rifleman"), _upstairs))
situation("cellar", _with(crowd("rifleman"), lambda g: S.put(g, g.player, 45, 33, -1)))
situation("night", crowd(hour=1), first=["x", "f", "V", "M", "m", "@", ".", "Tab"])
situation("duty", _with(crowd("rifleman"), _duty), first=["T", "Return", "Backspace", "@", ".", "E", "F7"])
situation("medevac", _with(crowd("rifleman"), _medevac), _play_medevac, first=[".", "Z", "T", "@", "R", "Y", "B"])
situation("autopilot", crowd(), _auto)
situation("asleep", crowd("rifleman", hour=23), _asleep)
for _kind in ASKS:
    situation("ask " + _kind, _with(crowd("officer", 9), _ask(_kind)), first=["Space", "E", ".", "@"])
# the screens before and after the war
situation("title", lambda: None, title)
situation("creator", lambda: None, _creator)
situation("options", lambda: None, _options)
situation("briefing", real("kursk43", "ussr", "squad_leader", 6), _briefing)
situation("dead", real("bocage44", "usa", "rifleman", 5), _dead)
situation("memorial", real("kursk43", "germany", "rifleman", 5), _memorial)
# the cut-down sweep the tests run: an officer with a sergeant waiting on his answer and one of everything round
# him, the keys that open the screens and the boxes; and the title's menus.  (Not the war map: it takes a second
# or two to draw afresh, and the whole sweep has it.)
situation("quick", _with(crowd("officer", 9), _ask("party")),
          first=["E", "x", "C", "i", "@", "O", "Space", "V", "M", "T", "f", "Esc", "F1", "F8", "/"])
QUICK = ["quick", "title"]
QUICK_CUT = dict(depth=3, budget=6, thin=10)


def one(name, mode, depth, budget, seconds=None, sweep=None, out=print, thin=None):
    """One situation in one mode: what it reached and what broke, as plain data."""
    own = sweep is None
    sweep = sweep or Sweep(out=out)
    sweep.run(name, mode, depth, budget, seconds, thin)
    res = dict(reached=dict(sweep.reached), names=dict(sweep.names), inputs=sweep.inputs, frames=sweep.frames,
               restores=sweep.restores,
               dead=dict(sweep.dead), crashes=[dict(rec, key=list(k)) for k, rec in sweep.crashes.items()],
               lines=list(sweep.lines))
    if own:
        sweep.close()
    return res


def merge(results):
    tot = dict(reached=Counter(), names=Counter(), inputs=0, frames=0, restores=0, dead={}, crashes={}, lines=[])
    for r in results:
        tot["reached"].update(r["reached"])
        tot["names"].update(r.get("names", {}))
        for k in ("inputs", "frames", "restores"):
            tot[k] += r[k]
        tot["lines"] += r["lines"]
        for k, where in r["dead"].items():
            tot["dead"].setdefault(k, where)
        for rec in r["crashes"]:
            had = tot["crashes"].setdefault(tuple(rec["key"]), dict(rec, n=0))
            had["n"] += rec["n"]
    return tot


def report(tot, secs, out=print):
    r = tot["reached"]
    out(f"\n{sum(r.values())} states reached ({', '.join(f'{n} {k}' for k, n in r.most_common())}); "
        f"{tot['inputs']} inputs, {tot['frames']} frames, {tot['restores']} games put back, {secs:.0f} s")
    by = {}
    for name, n in tot["names"].items():
        kind, _, which = name.partition(": ")
        if which:
            by.setdefault(kind, []).append(f"{which} {n}")
    for kind in ("screen", "list", "mode", "box"):
        if by.get(kind):
            out(f"  {kind}: " + ", ".join(sorted(by[kind])))
    for k, where in tot["dead"].items():
        out(f"DEAD KEY {k}: the window never passed it on to the screen  ({where})")
    for (_exc, f, line), rec in tot["crashes"].items():
        out(f"\nCRASH x{rec['n']} in {f}:{line} on {rec['phase']}: {rec['error']}\n  --replay '{rec['where']}'")
        out("  " + "\n  ".join(rec["tb"].strip().splitlines()[-9:]))
    if not tot["crashes"] and not tot["dead"]:
        out("nothing broke")


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("situations", nargs="?", help="comma list (default: all)")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--mode", choices=list(MODES))
    ap.add_argument("--depth", type=int, default=5, help="keys deep from the start (5)")
    ap.add_argument("--budget", type=int, default=300, help="screens opened and worked through per situation (300)")
    ap.add_argument("--seconds", type=float, default=240, help="and no longer than about this on any one (240)")
    ap.add_argument("--jobs", type=int, default=max(1, min(8, (os.cpu_count() or 2) - 2)))
    ap.add_argument("--quick", action="store_true", help="the cut-down sweep the tests run")
    ap.add_argument("--replay", metavar="'SITUATION|MODE|KEYS'")
    ap.add_argument("--json", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if a.list:
        print("\n".join(SITUATIONS))
        return 0
    if a.replay:
        name, mode, keys = a.replay.split("|", 2)
        sweep = Sweep()
        sweep.name, sweep.mode, sweep.prep = name, mode, SITUATIONS[name][1]
        sweep.settings0 = dict(sweep.app.settings, **MODES[mode])
        sweep._settings()
        sweep.game, sweep.digest0, sweep.blob = SITUATIONS[name][0](), None, None
        try:
            sweep.reset(parse(keys))
            sweep.draw(parse(keys), 3)
            print("nothing broke:", sweep._sig())
        except Broke:
            print(next(iter(sweep.crashes.values()))["tb"])
        return bool(sweep.crashes)
    names = a.situations.split(",") if a.situations else (QUICK if a.quick else [n for n in SITUATIONS if n != "quick"])
    unknown = [n for n in names if n not in SITUATIONS]
    if unknown:
        print("no such situation:", ", ".join(unknown), "(--list)")
        return 2
    thin = None
    if a.quick:
        a.depth, a.budget, thin, a.jobs = QUICK_CUT["depth"], QUICK_CUT["budget"], QUICK_CUT["thin"], 1
    jobs = [(n, m) for n in names for m in ([a.mode] if a.mode else list(MODES))]
    t0 = time.perf_counter()
    if a.json:                                             # (one of the jobs below, in a process of its own)
        res = one(jobs[0][0], jobs[0][1], a.depth, a.budget, a.seconds, out=lambda *_: None)
        print("\n" + json.dumps(res))
        return 0
    if a.jobs <= 1 or len(jobs) == 1:
        sweep = Sweep()
        results = [one(n, m, a.depth, a.budget, a.seconds, sweep, thin=thin) for n, m in jobs][-1:]
        sweep.close()
    else:
        import subprocess
        from concurrent.futures import ThreadPoolExecutor

        def job(nm):
            env = dict(os.environ, FOW_HOME=tempfile.mkdtemp(prefix="fow_home_"))
            cmd = [sys.executable, os.path.abspath(__file__), nm[0], "--mode", nm[1], "--json", "--depth",
                   str(a.depth), "--budget", str(a.budget)] + (["--seconds", str(a.seconds)] if a.seconds else [])
            done = subprocess.run(cmd, env=env, capture_output=True, text=True)
            try:
                res = json.loads(done.stdout.strip().splitlines()[-1])
            except (ValueError, IndexError):
                res = dict(reached={}, names={}, inputs=0, frames=0, restores=0, dead={}, lines=[], crashes=[dict(
                    key=["sweep", nm[0], 0], n=1, where=f"{nm[0]}|{nm[1]}|", phase="the sweep itself",
                    error="the sweep stopped", tb=done.stderr[-3000:])])
            for line in res["lines"]:
                print(line, flush=True)
            return res
        with ThreadPoolExecutor(a.jobs) as pool:
            results = list(pool.map(job, jobs))
    tot = merge(results)
    report(tot, time.perf_counter() - t0)
    return bool(tot["crashes"] or tot["dead"])


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
