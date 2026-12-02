"""Application shell: window, event loop, menus and full-screen views."""
from __future__ import annotations

import math
import os
import random
import textwrap
import time
import traceback
from typing import Protocol, TypedDict

import tcod
import tcod.event as E


class UIState(Protocol):
    def render(self, con: tcod.console.Console) -> object: ...
    def on_key(self, key: object) -> object: ...

from .constants import (ALLIES, AXIS, COMPASS, SCREEN_H, SCREEN_W, SIDE_COLOR, SUBTITLE, TITLE, UI_BG,
                        UI_DIM, UI_FRAME, UI_HI, UI_SEL_BG, UI_TEXT, VIEW_W, other_side)
from .data.nations import NATIONS
from .data.roles import PLAYER_ROLE_WEIGHTS, ROLES
from .data.theatres import THEATRES, theatre_year
from .play import Key, PlayState
from .render import draw_center_box
from .search import Search, advance

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")

SPECIAL_KEYS = {
    E.KeySym.UP, E.KeySym.DOWN, E.KeySym.LEFT, E.KeySym.RIGHT, E.KeySym.RETURN, E.KeySym.KP_ENTER,
    E.KeySym.ESCAPE, E.KeySym.TAB, E.KeySym.BACKSPACE, E.KeySym.HOME, E.KeySym.END, E.KeySym.PAGEUP,
    E.KeySym.PAGEDOWN, E.KeySym.SPACE, E.KeySym.DELETE, E.KeySym.F1, E.KeySym.F2, E.KeySym.F3,
    E.KeySym.F12, E.KeySym.F5, E.KeySym.F6, E.KeySym.KP_1, E.KeySym.KP_2, E.KeySym.KP_3, E.KeySym.KP_4, E.KeySym.KP_5,
    E.KeySym.KP_6, E.KeySym.KP_7, E.KeySym.KP_8, E.KeySym.KP_9, E.KeySym.KP_PERIOD, E.KeySym.KP_0,
    E.KeySym.F7, E.KeySym.F8, E.KeySym.F9, E.KeySym.F10, E.KeySym.F11,      # (the battle view's own: play.on_key)
}
KEYPAD_DIGITS = {E.KeySym.KP_0, E.KeySym.KP_1, E.KeySym.KP_2, E.KeySym.KP_3, E.KeySym.KP_4, E.KeySym.KP_5,
                 E.KeySym.KP_6, E.KeySym.KP_7, E.KeySym.KP_8, E.KeySym.KP_9}

TITLE_ART = [
    "███████  ██████   ██████       ██████  ███████     ██     ██  █████  ██████  ",
    "██      ██    ██ ██           ██    ██ ██          ██     ██ ██   ██ ██   ██ ",
    "█████   ██    ██ ██   ███     ██    ██ █████       ██  █  ██ ███████ ██████  ",
    "██      ██    ██ ██    ██     ██    ██ ██          ██ ███ ██ ██   ██ ██   ██ ",
    "██       ██████   ██████       ██████  ██           ███ ███  ██   ██ ██   ██ ",
]

# The title backdrop: a few small scenes, drawn from arithmetic and a frame number.  Nothing here touches
# the game - no map, no turn, no simulation - so the menu stays instant on any machine.
SCENE_W = 100
SCENES = ("night patrol", "dawn barrage", "the road in the rain", "snow", "the sea", "a ruined street")


def _scene(name: str, f: float, seed: int):
    import random as _r
    r = _r.Random(seed)
    w = SCENE_W
    sky = (60, 60, 70)
    g = [[(" ", sky) for _ in range(w)] for _ in range(5)]

    def put(x, y, ch, col):
        if 0 <= x < w and 0 <= y < len(g):
            g[y][x] = (ch, col)

    if name == "night patrol":
        for _ in range(28):                                     # stars, some of them blinking
            x, y = r.randrange(w), r.randrange(3)
            put(x, y, "·" if (f + x) % 17 else "✦", (120, 120, 140))
        put(84, 0, "☾", (225, 215, 170))
        for x in range(w):                                      # the hedge line
            put(x, 4, "♣", (34, 62, 36) if (x + seed) % 5 else (48, 80, 46))
        for k in range(4):                                      # a patrol, walking
            x = int((f * 7 + k * 13 + seed) % (w + 12)) - 6
            put(x, 3, "@", (205, 195, 155))
            put(x + 1, 3, "†", (150, 145, 120))
        if int(f) % 13 == 0:
            put(int(f * 7 + 40) % w, 1, "✳", (255, 240, 180))
    elif name == "dawn barrage":
        for y in range(3):
            for x in range(w):
                put(x, y, " ", (0, 0, 0))
        for x in range(w):                                      # the horizon, and the flashes on it
            put(x, 4, "▁", (80, 70, 60))
        for k in range(6):
            x = (k * 19 + seed) % w
            put(x, 3, "≡" if (int(f) + k) % 7 else "▲", (70, 64, 58))
            if (int(f) + k) % 6 < 2:
                put(x, 2, "✳", (255, 190, 110))
        for k in range(5):                                      # smoke columns, drifting
            x = (k * 23 + int(f * 0.6) + seed) % w
            for y in (0, 1, 2):
                put(x + (y % 2), y, "░", (78, 74, 70))
        put(int(f * 0.6 + 18) % w, 0, "☀", (250, 190, 120))
    elif name == "the road in the rain":
        for x in range(w):
            for y in range(5):
                if (x * 7 + y * 13 + seed) % 5 == 0:
                    put(x, y, "╱", (100, 120, 150))
        for x in range(w):
            put(x, 4, "═", (68, 66, 62))
        for k in range(3):
            x = (k * 31 + seed) % w
            put(x, 3, "▬", (90, 92, 96))
            put(x + 1, 3, "▬", (90, 92, 96))
            put(x + 2, 2, "▄", (78, 80, 84))
        for k in range(5):
            put((k * 29 + int(f * 3)) % w, 4, "≈", (90, 110, 135))
    elif name == "snow":
        for _ in range(30):
            x = r.randrange(w)
            y = (r.randrange(5) + int(f)) % 5
            put(x, y, "*" if (x + seed) % 9 else "❄", (215, 220, 230))
        for x in range(w):
            put(x, 4, "▁", (180, 185, 195))
        for k in range(4):
            x = (k * 27 + seed) % w
            put(x, 3, "♣", (70, 76, 78))
            put(x + 1, 3, "♣", (80, 86, 88))
        put(46, 3, "▄", (70, 72, 76))                           # a wreck, half drifted in
        put(47, 3, "▄", (78, 80, 84))
        put(48, 3, "▄", (70, 72, 76))
    elif name == "the sea":
        for y in range(5):
            for x in range(w):
                put(x, y, "~" if (x + y * 3 + int(f * 2)) % 7 else "≈", (54 + y * 10, 84 + y * 12, 120 + y * 10))
        for x in range(w):
            put(x, 4, "▂", (46, 70, 100))
        x = int(f * 3 + seed) % (w + 40) - 20                    # a destroyer on the horizon
        for dx, ch in enumerate("▄▄▄▄▄▄▄"):
            put(x + dx, 2, ch, (110, 112, 110))
        put(x + 3, 1, "▄", (128, 130, 126))
        put(x + 3, 0, "│", (128, 130, 126))
        for k in range(3):
            put((k * 37 + int(f * 5) + seed) % w, (k + 1) % 3, "ᵛ", (200, 205, 210))
    else:                                                       # a ruined street
        for _ in range(4):
            x = r.randrange(w)
            h = r.randrange(2, 5)
            for y in range(5 - h, 5):
                put(x, y, "█", (74, 68, 62))
                if (x + y + seed) % 4 == 0:
                    put(x, y, "▒", (52, 48, 44))
            put(x, 5 - h, "▄", (86, 80, 72))
        for x in range(w):
            put(x, 4, "▂", (58, 54, 50))
        for k in range(4):                                      # smoke, and ash falling
            x = (k * 25 + int(f * 1.5) + seed) % w
            for y in range(2, 5):
                put(x + (y % 2), y, "░", (80, 76, 72))
        for _ in range(8):
            x, y = (r.randrange(w) + int(f)) % w, r.randrange(5)
            put(x, y, "·", (120, 116, 110))
        if int(f) % 4 < 2:
            put(int(f * 11 + 20) % w, 1, "-", (255, 210, 120))  # a tracer, going somewhere
    return ["".join(ch for ch, _c in row) for row in g], [[c for _ch, c in row] for row in g]


class MenuState:
    """A vertical list of choices with a description pane."""

    def __init__(self, app, title, options, on_select, subtitle="", on_back=None, width=44, searchable=True):
        self.app = app
        self.title = title
        self.options = options        # (label, value, description, color)
        self.on_select = on_select
        self.subtitle = subtitle
        self.on_back = on_back
        self.sel = 0
        self.width = width
        self.item_rows = {}
        self.search = Search(searchable)

    def _indices(self):
        return [i for i, (label, value, desc, col) in enumerate(self.options)
                if self.search.matches(f"{label} {desc or ''}") or value == "__done__"]

    def _selection(self):
        indices = self._indices()
        if indices and self.sel not in indices:
            self.sel = indices[0]
        return indices

    def render(self, con):
        con.clear()
        x0 = 4
        con.print(x0, 2, self.title, fg=UI_HI)
        if self.subtitle:
            for i, line in enumerate(textwrap.wrap(self.subtitle, SCREEN_W - 8)):
                con.print(x0, 3 + i, line, fg=UI_DIM)
        y = 6
        self.item_rows = {}
        indices = self._selection()
        position = indices.index(self.sel) if indices else 0
        top = max(0, position - (SCREEN_H - 12))
        for shown, i in enumerate(indices[top:], start=top):
            label, value, desc, col = self.options[i]
            if y >= SCREEN_H - 3:
                break
            sel = i == self.sel
            letter = "abcdefghijklmnopqrstuvwxyz"[shown] if shown < 26 else " "
            bg = UI_SEL_BG if sel else None
            con.print(x0, y, " " * self.width, bg=bg)
            con.print(x0, y, f"{letter}) ", fg=UI_DIM, bg=bg)
            con.print(x0 + 3, y, label[: self.width - 4], fg=col or (UI_HI if sel else UI_TEXT), bg=bg)
            self.item_rows[y] = i
            y += 1
        # description pane
        if not indices:
            con.print(x0, y, "No matches. Backspace to edit; Esc to clear.", fg=UI_DIM)
        desc = self.options[self.sel][2] if indices else ""
        dx = x0 + self.width + 3
        dw = SCREEN_W - dx - 3
        con.draw_frame(dx - 1, 5, dw + 2, SCREEN_H - 9, clear=False, fg=(70, 65, 45))
        yy = 6
        for para in (desc or "").split("\n"):
            for line in textwrap.wrap(para, dw - 1) or [""]:
                if yy >= SCREEN_H - 5:
                    break
                con.print(dx, yy, line, fg=UI_TEXT)
                yy += 1
        footer = self.search.prompt() + f"  ({len(indices)} results)" if self.search.typing or self.search.query else \
            "↑↓/letter choose  Enter confirm  / search  Esc back  Mouse works too"
        con.print(x0, SCREEN_H - 2, footer[:SCREEN_W - 8], fg=UI_HI if self.search.typing else UI_DIM)

    def on_key(self, key: Key):
        event = self.search.key(key)
        indices = self._selection()
        if event in ("changed", "handled"):
            return
        if key.sym in (E.KeySym.UP, E.KeySym.KP_8):
            self.sel = advance(indices, self.sel, -1)
        elif key.sym in (E.KeySym.DOWN, E.KeySym.KP_2):
            self.sel = advance(indices, self.sel, 1)
        elif key.sym in (E.KeySym.RETURN, E.KeySym.KP_ENTER, E.KeySym.SPACE):
            if indices:
                self.on_select(self.options[self.sel][1])
        elif key.sym == E.KeySym.ESCAPE:
            if self.on_back:
                self.on_back()
            else:
                self.app.pop()
        elif key.char and key.char in "abcdefghijklmnopqrstuvwxyz":
            i = "abcdefghijklmnopqrstuvwxyz".index(key.char)
            if i < len(indices):
                self.sel = indices[i]
                self.on_select(self.options[self.sel][1])

    def on_mouse_motion(self, tx, ty):
        if ty in self.item_rows and self.item_rows[ty] in self._indices() and 4 <= tx < 4 + self.width:
            self.sel = self.item_rows[ty]

    def on_click(self, tx, ty, button):
        if ty in self.item_rows and self.item_rows[ty] in self._indices() and 4 <= tx < 4 + self.width and button == 1:
            self.sel = self.item_rows[ty]
            self.on_select(self.options[self.sel][1])

    def on_wheel(self, dy):
        self.sel = advance(self._selection(), self.sel, -dy)


class MainMenuState(MenuState):
    def __init__(self, app):
        first = not app.settings.get("seen_intro", False)
        opts = [("Quick start (everything random)", "quick",
                 "Thrown into a random battle of the war, on a random side, in a random role. "
                 "The war does not care whether you are ready.", None),
                ("Drill first - learn on the range", "drill",
                 "START HERE. A safe range behind the line with an instructor: movement, cover, fire, a dressing, "
                 "smoke and the kit. Nothing there shoots back. The front can wait twenty minutes.",
                 UI_HI if first else None),
                ("Join up - your first hour with a section", "enlist",
                 "Draw kit, zero a rifle, report to the sergeant and walk your first patrol. A quiet start that "
                 "becomes a real fight. No prior knowledge assumed.", UI_HI if first else None),
                ("New game", "new", "The character and battle creator: side, battle, nation, battle type (front line, "
                                    "tank battle, night patrol, commando raid, agent behind the lines, partisans...), "
                                    "role, rank up to five stars, name, traits, weapon and kit. Leave any of it to chance.",
                 None)]
        from .game import SAVE_DIR
        from . import runs as _runs
        _live = _runs.listing()
        if os.path.exists(os.path.join(SAVE_DIR, "save.pkl")) or any(r.get("alive") and not r.get("dead")
                                                                     for r in _live):
            opts.insert(0, ("Continue", "continue", "Return to your war.", UI_HI))
        if len(_live) > 1:
            opts.insert(1 if opts and opts[0][1] == "continue" else 0,
                        ("Your runs...", "runs", "Every run saved on this machine, newest first.", None))
        if not first:
            opts.insert(2, ("Drill (learn on the range)", "drill",
                            "A safe range behind the line with an instructor: movement, cover, fire, smoke and a "
                            "dressing. Nothing there shoots back.", None))
        opts += [("How to play", "help", "Keys, mouse and a few hard-won lessons.", None),
                 ("Options", "options", "The sound mixer, display, safe mode, battlefield size, autosave.", None),
                 ("Memorial", "memorial", "The fallen.", None),
                 ("Quit", "quit", "Go home.", None)]
        super().__init__(app, "", opts, self.choose, searchable=False)
        if first:
            self.sel = next((i for i, o in enumerate(opts) if o[1] == "enlist"), 0)
        self._scene_i = random.randrange(len(SCENES))
        self._scene_seed = random.randrange(9999)
        self._scene_t = time.monotonic()
        self._quote_t = time.monotonic()
        from . import quotes, soundpack
        self._quote = quotes.pick(None, context=False)
        self._audio_hint = ("" if soundpack.packs()
                            else "Audio: synthesised (Options > Sound & voice setup)")

    def wants_tick(self):
        return True                                     # the backdrop moves; nothing else is simulated

    def _rotate(self):
        now = time.monotonic()
        if now - self._scene_t > 26:
            self._scene_t = now
            self._scene_i = (self._scene_i + 1 + random.randrange(2)) % len(SCENES)
            self._scene_seed = random.randrange(9999)
        if now - self._quote_t > 20:
            from . import quotes
            self._quote_t = now
            self._quote = quotes.pick(None, context=False)

    def render(self, con):
        con.clear()
        self._rotate()
        f = time.monotonic() * 2.0
        name = SCENES[self._scene_i]
        for i, line in enumerate(TITLE_ART):
            con.print((SCREEN_W - len(line)) // 2, 2 + i, line, fg=(200, 170, 90))
        con.print((SCREEN_W - len(SUBTITLE)) // 2, 7, SUBTITLE, fg=UI_DIM)
        # the backdrop: a small scene, moving, costing arithmetic only
        lines, cols = _scene(name, f, self._scene_seed)
        x0 = (SCREEN_W - SCENE_W) // 2
        for i, (line, row) in enumerate(zip(lines, cols)):
            for j, ch in enumerate(line):
                if ch != " ":
                    con.print(x0 + j, 9 + i, ch, fg=row[j])
        cap = f" {name} "
        con.print(SCREEN_W - len(cap) - 10, 8, cap, fg=(90, 85, 70))
        # menu: a plain left column, one row each - every choice visible, every time
        y = 15
        self.item_rows = {}
        mx = 6
        for i, (label, value, desc, col) in enumerate(self.options):
            if y >= SCREEN_H - 7:
                break
            sel = i == self.sel
            con.print(mx, y, " " * 52, bg=UI_SEL_BG if sel else None)
            con.print(mx + 2, y, f"{'abcdefghijklmnopqrstuvwxyz'[i] if i < 26 else ' '})  {label}",
                      fg=col or (UI_HI if sel else UI_TEXT),
                      bg=UI_SEL_BG if sel else None)
            self.item_rows[y] = i
            y += 1
        desc = self.options[self.sel][2]
        for i, line in enumerate(textwrap.wrap(desc, 50)[:4]):
            con.print(mx + 4, y + 1 + i, line, fg=UI_DIM)
        # the quote, in its own box on the right, so no menu can ever run into it
        from . import quotes
        qx, qw = 64, SCREEN_W - 68
        con.draw_frame(qx - 1, 14, qw + 2, 27, clear=False, fg=(62, 58, 46))
        con.print(qx, 14, " FROM THE WAR ", fg=(110, 100, 78))
        quotes.render(con, qx, 16, qw, self._quote, max_rows=23)
        con.print(2, SCREEN_H - 2, "A turn-based war simulator in the spirit of Cataclysm: DDA. Built on libtcod.",
                  fg=(80, 75, 60))
        if getattr(self, "_audio_hint", ""):
            hint = self._audio_hint
            con.print(SCREEN_W - len(hint) - 2, SCREEN_H - 2, hint, fg=(105, 98, 76))

    def on_mouse_motion(self, tx, ty):
        if ty in self.item_rows:
            self.sel = self.item_rows[ty]

    def on_click(self, tx, ty, button):
        if ty in self.item_rows and button == 1:
            self.sel = self.item_rows[ty]
            self.choose(self.options[self.sel][1])

    def on_key(self, key):
        if key.sym == E.KeySym.ESCAPE:
            self.app.quit()
            return
        super().on_key(key)

    def choose(self, v):
        app = self.app
        if v == "quit":
            app.quit()
        elif v == "help":
            app.push(HelpState(app, play=getattr(self, "play", None)))     # (from the title there is no battle yet)
        elif v == "memorial":
            app.push(MemorialState(app))
        elif v == "options":
            app.push(OptionsState(app))
        elif v == "continue":
            from .game import Game
            from .game import RetiredSave
            try:
                g = Game.load()
            except RetiredSave as e:
                app.push(TextState(app, "From an earlier war", [str(e)]))
                return
            except Exception as e:
                app.push(TextState(app, "Could not load", [f"The save could not be read: {e}"]))
                return
            app.push(PlayState(app, g))
        elif v == "runs":
            app.push(RunsState(app))
        elif v == "quick":
            rng = random.Random()
            th = rng.choice(list(THEATRES))
            side = rng.choice((ALLIES, AXIS))
            nations = THEATRES[th]["sides"][side]
            nat = rng.choices([n for n, _ in nations], [w for _, w in nations])[0]
            r = rng.random()
            service = "air" if r < 0.08 else "navy" if r < 0.13 else "army"
            app.start_game(th, nat, None, dict(scenario="random", service=service))
        elif v == "drill":
            app.push(DrillMenuState(app))
        elif v == "enlist":
            app.start_game("bocage44", "usa", "rifleman",
                           dict(scenario="enlist", service="army", battlefield="standard", difficulty="recruit"))
        elif v == "new":
            app.push(CreatorState(app))


class RunsState(MenuState):
    """The wars saved on this machine.  Enter carries on; D deletes after a second press."""

    def __init__(self, app):
        self._confirm = None
        super().__init__(app, "YOUR RUNS", [], self.choose,
                         subtitle="Newest first. A dead run can be read but not carried on.", width=78)
        self._rebuild()

    def _rebuild(self):
        from . import runs
        self.options = []
        for r in runs.listing()[:40]:
            label = runs.describe(r)
            if self._confirm == r["id"]:
                label += "   - press D again to delete"
            self.options.append((label, r["id"], "", UI_HI if r.get("alive") and not r.get("dead") else None))
        if not self.options:
            self.options.append(("No runs saved.", None, "", None))
        self.options.append(("Back", "__back__", "", None))
        self.sel = min(self.sel, len(self.options) - 1)

    def choose(self, run_id):
        app = self.app
        if run_id == "__back__" or run_id is None:
            return app.pop()
        from . import runs
        from .game import Game
        from .game import RetiredSave
        try:
            g = Game.load(runs.slot_path(run_id))
        except RetiredSave as e:
            return app.push(TextState(app, "From an earlier war", [str(e)]))
        except Exception as e:
            return app.push(TextState(app, "Could not load", [f"The run could not be read: {e}"]))
        app.push(PlayState(app, g))

    def on_key(self, key):
        if key.char in ("d", "D") and self.options[self.sel][1] not in (None, "__back__"):
            rid = self.options[self.sel][1]
            if self._confirm == rid:
                from . import runs
                runs.forget(rid)
                self._confirm = None
            else:
                self._confirm = rid
            self._rebuild()
            return
        return super().on_key(key)


DRILL_NATIONS = [("American", "usa"), ("British", "uk"), ("German", "germany"), ("Soviet", "ussr")]
DRILL_ROLES = [("Rifleman", "rifleman"), ("Sniper", "sniper"), ("Medic", "medic"),
               ("Light machine gunner", "lmg_gunner"), ("Engineer", "engineer"), ("Officer", "officer")]


class DrillMenuState(MenuState):
    """The range: the basic drills, or the trial of a job."""

    def __init__(self, app):
        opts = [("Basic training", "basic", "Movement, looking, cover, the weapon, fire, a reload, a dressing, "
                                             "the kit and the map. Ten minutes, and no one shooting at you.", None),
                ("Your role's trial", "role", "The same range from inside the job you pick: a sniper's long shot, "
                                              "a medic's casualty, a gunner's bursts. Uses that role's kit.", None)]
        super().__init__(app, "THE RANGE", opts, self.choose,
                         subtitle="A corner of the rear. The instructor has done this before; the dummies have not.",
                         width=40)

    def choose(self, mode):
        if mode not in ("basic", "role"):
            return
        self.app.push(MenuState(
            self.app, "YOUR ARMY", [(n, v, "", None) for n, v in DRILL_NATIONS],
            lambda nat: self._pick_role(nat, mode), width=40))

    def _pick_role(self, nat, mode):
        if mode == "basic":
            return self._start(nat, "rifleman", "basic")
        self.app.push(MenuState(
            self.app, "YOUR JOB", [(n, v, "", None) for n, v in DRILL_ROLES],
            lambda role: self._start(nat, role, "role"), width=40))

    def _start(self, nat, role, mode):
        self.app.start_game("bocage44", nat, role,
                            dict(scenario="drill", drill=mode, service="army", battlefield="standard",
                                 seamless=False))


# ====================================================================== the character & scenario creator

KIT_CHOICES = [("binoculars", 1), ("map", 1), ("staff_map", 1), ("compass", 1), ("watch", 1), ("flaregun", 1),
               ("medkit", 1), ("morphine", 3), ("bandage", 4), ("plasma", 1), ("satchel", 2), ("wirecutters", 1),
               ("shovel", 1), ("canteen", 1), ("ration", 2), ("cigarettes", 3), ("mine_detector", 1),
               ("forged_papers", 1), ("civvies", 1), ("scr536", 1), ("flask", 1)]


class ChoiceMenu(MenuState):
    """Pick one value for a creator field."""

    def __init__(self, app, title, options, on_pick, subtitle=""):
        super().__init__(app, title, options, self._pick, subtitle=subtitle, width=56)
        self.on_pick = on_pick

    def _pick(self, v):
        self.app.pop()
        self.on_pick(v)


def search_choices(app, title, options, on_pick):
    menu = ChoiceMenu(app, title, options, on_pick)
    menu.search.typing = True
    app.push(menu)
    return menu


class ToggleMenu(MenuState):
    """Tick things on and off (traits, extra kit); Enter on 'Done' to finish."""

    def __init__(self, app, title, items, chosen, on_done, subtitle=""):
        self.items = items                    # (label, value, desc)
        self.chosen = set(chosen)
        self.on_done = on_done
        super().__init__(app, title, [], self._toggle, subtitle=subtitle, width=56)
        self._rebuild()

    def _rebuild(self):
        opts = [(("[x] " if v in self.chosen else "[ ] ") + lab, v, d, UI_HI if v in self.chosen else None)
                for lab, v, d in self.items]
        opts.append(("Done", "__done__", "Finished.", (220, 200, 120)))
        self.options = opts

    def _toggle(self, v):
        if v == "__done__":
            self.app.pop()
            self.on_done(self.chosen)
            return
        self.chosen ^= {v}
        self._rebuild()


class CreatorChoice(TypedDict, total=False):
    side: str
    theatre: str
    nation: str
    service: str
    scenario: str
    ship: str | None
    ship_name: str | None
    aircraft: str | None
    role: str
    unit: str | None
    vehicle: str | None
    station: str | None
    captured_vehicle: bool
    rank: int | None
    sex: str | None
    name: str
    traits: list[str] | None
    weapon: str | None
    kit: dict[str, int]
    fair: bool
    difficulty: str
    ironman: bool
    seed: str
    code: str
    face: int | dict[str, int] | None


class CreatorState:
    """Every choice in one place: who you are, where, when, what kind of fight, and with what."""

    ROWS = [("side", "Side"), ("theatre", "Battle"), ("nation", "Nation"), ("service", "Service"),
            ("scenario", "Battle type"),
            ("role", "Role"), ("vehicle", "Vehicle"), ("station", "Position"), ("captured_vehicle", "Vehicle use"),
            ("unit", "Unit"), ("rank", "Rank"), ("sex", "Man or woman"), ("name", "Name"), ("traits", "Traits"),
            ("weapon", "Weapon"),
            ("kit", "Extra kit"), ("fair", "Opening"),
            ("difficulty", "Difficulty"), ("ironman", "Ironman"),
            ("seed", "Seed"), ("code", "Run code"), ("start", "")]
    # a sailor chooses his ship and an airman his aircraft where a soldier chooses a vehicle (fow/berths.py)
    SERVICE_ROWS = {"navy": [("ship", "Ship"), ("ship_name", "Her name"), ("scenario", "Mission"), ("role", "Role"),
                             ("station", "Station")],
                    "air": [("aircraft", "Aircraft"), ("scenario", "Mission"), ("role", "Role"), ("station", "Seat")]}

    def __init__(self, app):
        self.app = app
        self._memo = {}
        self.v: CreatorChoice = dict(side="random", theatre="random", nation="random", service="army", scenario="random",
                                     ship=None, ship_name=None, aircraft=None,
                                     role="default", unit=None, vehicle=None, station=None, captured_vehicle=False,
                                     rank=None, sex=None, name="", traits=None, weapon=None, kit={}, fair=False,
                                     difficulty=app.settings.get("difficulty", "veteran"),
                                     ironman=bool(app.settings.get("ironman")), seed="", code="")
        self.sel = 0
        self.rows = {}
        self.notice = ""
        self.v["face"] = random.randrange(1 << 30)            # (the face he'll have: looks.py; F draws another)
        self._set_rows()

    # -------------------------------------------------------- the lists
    def _side(self):
        return self.v["side"] if self.v["side"] != "random" else None

    def _theatre(self):
        return self.v["theatre"] if self.v["theatre"] != "random" else None

    def _nation(self):
        return self.v["nation"] if self.v["nation"] != "random" else None

    def _set_rows(self):
        """The lines of the form for this service, keeping the cursor on the line it was on."""
        key = self.ROWS[self.sel][0]
        base = type(self).ROWS
        mid = self.SERVICE_ROWS.get(self.v["service"])
        rows = base if mid is None else base[:4] + mid + base[9:]
        if len(self.options("sex")) < 3 and self.v["sex"] != "woman":
            rows = [r for r in rows if r[0] != "sex"]     # (asked only where a woman could have served)
        self.ROWS = rows
        self.sel = next((i for i, r in enumerate(self.ROWS) if r[0] == key), 3)

    def _her_places(self):
        """[(nation, year, roles)]: the armies, years and jobs the choices so far leave open - for asking
        whether a woman could have been there (data/women.py)."""
        from .data.roles import COMMAND_ROLE_LIST, SERVICE_ROLES
        v = self.v
        sv = v.get("service", "army")
        if v["role"] not in ("default", "random"):
            roles = [v["role"]]
        elif sv in SERVICE_ROLES:
            roles = list(SERVICE_ROLES[sv])
        else:
            from .data.roles import SPECIAL_ROLE_LIST
            roles = list(PLAYER_ROLE_WEIGHTS) + SPECIAL_ROLE_LIST + ["agent", "partisan", "surgeon"]
        roles = [r for r in roles if r not in COMMAND_ROLE_LIST]
        out = []
        for n in ([self._nation()] if self._nation() else [o[1] for o in self.options("nation")[1:]]):
            ths = [THEATRES[self._theatre()]] if self._theatre() else list(THEATRES.values())
            for th in ths:
                if any(x == n for x, _w in th["sides"][NATIONS[n]["side"]]):
                    out.append((n, theatre_year(th), roles))
        return out

    def _unit_id(self):
        from .data.special import SPECIAL
        u = self.v.get("unit")
        return u if isinstance(u, str) and u in SPECIAL else None

    def _goto(self, key):
        self.sel = next((i for i, r in enumerate(self.ROWS) if r[0] == key), self.sel)

    def _where(self):
        """{nation: [theatre, ...]}: the navies (or air forces) and battles the choices so far leave open."""
        nats = [self._nation()] if self._nation() else [o[1] for o in self.options("nation")[1:]]
        out = {}
        for n in nats:
            ths = [THEATRES[self._theatre()]] if self._theatre() else list(THEATRES.values())
            ths = [t for t in ths if any(x == n for x, _w in t["sides"][NATIONS[n]["side"]])]
            if ths:
                out[n] = ths
        return out

    def _berth_rows(self, key):
        """(rows, notes) for the Ship, Aircraft, Mission, Station and name screens of a navy or air career."""
        v = self.v
        memo = (key,) + tuple(v[k] for k in ("side", "theatre", "nation", "service", "scenario", "role", "ship",
                                             "aircraft"))
        if memo not in self._memo:
            self._memo[memo] = self._berth_rows_now(key)
        return self._memo[memo]

    def _berth_rows_now(self, key):
        from . import berths
        from . import berthui as BU
        v = self.v
        navy = v["service"] == "navy"
        kind = v["scenario"][4:] if str(v["scenario"]).startswith(("sea:", "air:")) else None
        fixed, one = bool(self._nation()), bool(self._theatre())
        if key == "ship":
            return BU.ship_rows(self._where(), fixed, kind, v["role"], one)
        if key == "aircraft":
            return BU.aircraft_rows(self._where(), fixed, kind, v["role"], one)
        if key == "scenario":
            return BU.mission_rows(v["service"], self._where(), v["role"], v.get("ship"), v.get("aircraft")), []
        if key == "ship_name":
            ship_id = v.get("ship")
            if not ship_id:
                return [BU.row("Choose a ship first", None, paras=["A name belongs to a ship of a particular class."])], []
            from .data.ships import SHIPS
            st = SHIPS[ship_id]
            return [BU.row("As the navy names her", None, paras=["One of the names her class carries, by lot."])] + [
                BU.row(nm, nm, st["name"], paras=[f"You join {nm}, a {st['name']}."])
                for nm in berths.ship_names(self._nation(), st["cls"])], []
        if navy:
            if not v.get("ship"):
                return [BU.row("Choose a ship first", None, paras=["A station is a place in a particular ship."])], []
            return BU.post_rows(v["ship"], self._nation(), v["role"]), []
        if not v.get("aircraft"):
            return [BU.row("Choose an aircraft first", None, paras=["A seat is a place in a particular aircraft."])], []
        return BU.seat_rows(v["aircraft"], v["role"]), []

    def _summary(self):
        """What he has signed on for, in a line or two (navy and air: the ship or aircraft, and the station)."""
        v = self.v
        if v["service"] not in self.SERVICE_ROWS:
            return ""
        return "\n\n".join(f"{label}: {self._value_label(key)}" for key, label in
                           [("service", "Service")] + self.SERVICE_ROWS[v["service"]])

    def options(self, key):
        from .scenarios import SCENARIOS, eligible
        v = self.v
        if v.get("service") in self.SERVICE_ROWS and key in ("ship", "ship_name", "aircraft", "station", "scenario"):
            # (what cannot be had is on the screen, greyed, with the reason; it is not a value to cycle to)
            return [(r["label"], r["value"], r["paras"][0] if r["paras"] else "")
                    for r in self._berth_rows(key)[0] if not r["why"]]
        if key == "difficulty":
            from .difficulty import LABELS
            return [(LABELS[k], k, "Set for this run.") for k in ("recruit", "veteran", "realistic", "custom")]
        if key == "seed":
            return []
        if key == "code":
            return []
        if key == "sex":
            if "sex" not in self._memo:
                from .data import women as W
                unit = self._unit_id()
                if W.women_only(unit):
                    out = [("A woman", "woman", "It was a women's unit, from its commander to its armourers.")]
                else:
                    out = [("As the army's rolls have it", None,
                            "Nearly always a man. Where women served - the Red Army's medical orderlies, snipers "
                            "and signallers above all - now and then a woman."),
                           ("A man", "man", "")]
                    if any(W.open_to_women(n, r, y, unit) for n, y, roles in self._her_places() for r in roles):
                        out.append(("A woman", "woman",
                                    "Where women served, in a job they held. Leave the role to the army and it "
                                    "will be one of those; ask for one no woman held there and you go as a man.\n\n"
                                    "It changes the body you are given - on average shorter, lighter and less "
                                    "strong, each person her own - and nothing else: not your aim, not your nerve."))
                self._memo["sex"] = out
            return self._memo["sex"]
        if key == "side":
            return [("Leave it to chance", "random", "Conscription doesn't ask either.")] + \
                [("The Allies", ALLIES, "The United Nations at war."), ("The Axis", AXIS, "Germany and her allies.")]
        if key == "theatre":
            out = [("Leave it to chance", "random", "Somewhere, sometime, in the war.")]
            for tid, th in sorted(THEATRES.items(), key=lambda kv: kv[1]["date"]):
                out.append((f"{th['date'][0]}  {th['battle']}", tid, f"{th['name']}: {th['battle']}\n\n{th['desc']}"))
            return out
        if key == "nation":
            out = [("Leave it to chance (weighted by who fought there)", "random", "")]
            th = THEATRES.get(self._theatre()) if self._theatre() else None
            sides = [self._side()] if self._side() else [ALLIES, AXIS]
            seen = set()
            for sd in sides:
                pool = th["sides"][sd] if th else [(n, 1) for n in NATIONS if NATIONS[n]["side"] == sd]
                for n, w in pool:
                    if n not in seen:
                        seen.add(n)
                        out.append((NATIONS[n]["name"], n, NATIONS[n]["army"]))
            return out
        if key == "service":
            return [("Army (and marines)", "army", "The war on the ground."),
                    ("Air force (or naval aviation)", "air", "Fighters, bombers, dive and torpedo bombers: dogfights, "
                     "interceptions, escorts, ground attack, strategic bombing, reconnaissance."),
                    ("Navy", "navy", "Destroyers to battleships, carriers and submarines: surface actions, carrier "
                     "battles, convoys, submarine patrols, shore bombardment.")]
        if key == "vehicle":
            out = [("As assigned for the role", None, "Tank crew are guaranteed a tank. Choose a model here to "
                    "guarantee that exact vehicle; then choose your position. A vehicle assignment uses a ground "
                    "battle opening. Normal issue matches your army and side to the vehicle. "
                    "Enable captured equipment under Vehicle use to keep a foreign army.")]
            if v.get("service", "army") != "army":
                return [("Ground vehicles require Army service", None, "Aircraft and ships use their service roles.")]
            from .vehicle_start import available, seats, assignments
            th = THEATRES.get(self._theatre())
            for vt in available(th):
                if not assignments(vt.id, captured=v["captured_vehicle"]):
                    continue
                captured = v["captured_vehicle"] and self._nation() and self._nation() not in vt.nations
                out.append((vt.name + (" (captured)" if captured else ""), vt.id,
                            f"{vt.vtype.title()}. Crew: {vt.crew}; passengers: {vt.seats}. "
                            f"Available from {vt.years[0]:g}.\n\nOperating armies: " +
                            ", ".join(NATIONS[n]["name"] for n in vt.nations) +
                            (".\n\nCaptured equipment allowed; your army stays as chosen." if v["captured_vehicle"] else
                             ".\n\nSelecting this model matches Nation and Side to an operating army.") +
                            "\n\nPositions: " + ", ".join(n for n, _ in seats(vt.id))))
            return out
        if key == "captured_vehicle":
            return [("Normal issue (match the vehicle's army)", False,
                     "Vehicle selection chooses an operating army and the matching side. "
                     "A compatible army you have already selected is preserved."),
                    ("Captured equipment (keep my chosen army)", True,
                     "Explicitly allow foreign vehicles, such as an American crew in a German tank. "
                     "Choose your nation and then the vehicle. This is a custom captured-equipment start.")]
        if key == "station":
            if not v.get("vehicle"):
                return [("Choose a vehicle first", None, "Select an exact model to choose an actual crew position.")]
            from .vehicle_start import seats
            return [("As assigned (commander where available)", None, "")] + [
                (name, seat, "You start in this position. Press e during play to swap seats or leave the vehicle.")
                for name, seat in seats(v["vehicle"])]
        if key == "scenario" and v.get("service") in ("air", "navy"):
            from .skysea_missions import AIR_MISSIONS, SEA_MISSIONS
            pool = AIR_MISSIONS if v["service"] == "air" else SEA_MISSIONS
            pre = "air:" if v["service"] == "air" else "sea:"
            return [("Leave it to chance (by your role)", "random", "")] + \
                [(t.split(":")[0], pre + k, t) for k, t in pool.items()]
        if key == "scenario":
            out = [("Leave it to chance", "random", "The war picks.")]
            th = THEATRES.get(self._theatre()) if self._theatre() else None
            for sid, sc in SCENARIOS.items():
                ok = th is None or self._side() is None or eligible(sid, th, self._side())
                out.append((str(sc["name"]) + ("" if ok else "  (not possible here)"), sid, sc["desc"]))
            return out
        if key == "role":
            out = [("As the army (or the battle type) assigns", "default", ""),
                   ("Random", "random", "")]
            from .data.roles import COMMAND_ROLE_LIST
            from .data.roles import ROLE_GRADES
            from .data.ranks import rank_title
            n = self._nation() or "usa"
            from .data.roles import SERVICE_ROLES
            sv = v.get("service", "army")
            if sv in SERVICE_ROLES:
                order = list(SERVICE_ROLES[sv])
            else:
                from .data.roles import SPECIAL_ROLE_LIST
                order = list(PLAYER_ROLE_WEIGHTS) + SPECIAL_ROLE_LIST + [
                    "platoon_sergeant", "first_sergeant", "sergeant_major", "agent",
                    "pilot", "partisan", "quartermaster", "intel", "surgeon"] + COMMAND_ROLE_LIST
            for r in order:
                lo, hi = ROLE_GRADES.get(r, (0, 18))
                rk = rank_title(n, lo, False, sv) + ("" if lo == hi else f" to {rank_title(n, hi, False, sv)}")
                out.append((ROLES[r]["name"], r, f"{ROLES[r]['desc']}\n\nRanks: {rk}."))
            return out
        if key == "unit":
            from .data.special import SPECIAL, eligible
            th = THEATRES.get(self._theatre()) if self._theatre() else None
            year = th["date"][0] + (th["date"][1] - 1) / 12 if th else None
            out = [("As the army decides (now and then, something special)", None, "Most men served in ordinary "
                    "line units. A few found themselves in something else."),
                   ("An ordinary line unit", "regular", "")]
            nats = [self._nation()] if self._nation() else [n for n in NATIONS]
            # the divisions (brigades, regiments) that fought this battle - or, with none chosen, any battle
            from .data.notable import NOTABLE, label
            for key, d in NOTABLE.items():
                if d["nation"] not in nats or (th is not None and th["id"] not in d["theatres"]):
                    continue
                if self._side() and NATIONS[d["nation"]]["side"] != self._side():
                    continue
                where = ", ".join(THEATRES[t]["battle"] for t in d["theatres"] if t in THEATRES)
                out.append((label(d) + ("" if self._nation() else f" ({NATIONS[d['nation']]['adj']})"),
                            f"notable:{key}", f"{d['desc']}\n\nFought at: {where}." +
                            ("\n\nVeterans: they'd been at it a long time before this." if d.get("veteran") else "")))
            for sid, d in SPECIAL.items():
                ok = any(eligible(sid, n, year if year else d["years"][0], th["id"] if th else (d["theatres"] or [None])[0],
                                  v.get("service", "army")) for n in nats)
                if ok:
                    out.append((d["name"], sid, d["desc"] + ("\n\nRare." if d.get("ai", 0) < 0.01 else "")))
            return out
        if key == "rank":
            from .data.ranks import stars
            from .data.roles import ROLE_GRADES
            n = self._nation() or "usa"
            out = [("As the role implies", None, "The usual rank for the job.")]
            role = v["role"]
            if role in ("default", "random"):
                return out + [("(choose a role first)", None, "Ranks depend on the job: a squad leader is a "
                                                              "corporal or sergeant, a platoon officer a lieutenant.")]
            lo, hi = ROLE_GRADES.get(role, (0, 18))
            sv = v.get("service", "army")
            th = THEATRES.get(self._theatre())
            year = theatre_year(th) if th else 1944
            from .data.rank_profiles import available
            for rank in available(n, sv, year):
                if not lo <= rank.grade <= hi:
                    continue
                st = stars(rank.grade)
                out.append((rank.title + (f"  {'★' * len(st)}" if st else "") + f"  ({rank.category})",
                            rank.key, rank.appointment or R_COMMAND.get(rank.command_grade, "")))
            return out
        if key == "weapon":
            from .data.items import ITEMS
            from .data.nations import equip_sources
            th = THEATRES.get(self._theatre()) if self._theatre() else None
            year = th["date"][0] + (th["date"][1] - 1) / 12 if th else 1944
            n = self._nation()
            srcs = equip_sources(n, year) if n else []
            out = [("As issued for the role", None, "")]
            guns = [t for t in ITEMS.values() if t.kind == "gun" and t.get("years", (1900, 1950))[0] <= year <
                    t.get("years", (1900, 1950))[1]]
            guns.sort(key=lambda t: (0 if not srcs or any(s in (t.get("nations") or ()) for s in srcs) else 1,
                                     t.cat, t.name))
            for t in guns:
                own = not srcs or any(s in (t.get("nations") or ()) for s in srcs)
                out.append((t.name + ("" if own else "  (captured)"), t.id, getattr(t, "desc", "") or t.cat))
            return out
        return []

    def _value_label(self, key):
        if key == "start":
            return ">>> START <<<"
        v = self.v[key]
        if key == "name":
            return v or "(random)"
        if key == "traits":
            from .spawn import TRAITS
            return "random" if v is None else (", ".join(TRAITS[t] for t in sorted(v)) or "none")
        if key == "kit":
            from .data.items import ITEMS
            return ", ".join(ITEMS[t].name for t in v) or "nothing extra"
        if key == "fair":
            return "a fair start" if v else "whatever the war deals (wounded, jammed, lost...)"
        if key == "difficulty":
            from .difficulty import title as _dt
            return _dt(v)
        if key == "ironman":
            return "on - one life, no fallback" if v else "off"
        if key == "seed":
            return v or "(chance)"
        if key == "code":
            return v or "(type a code to replay a battlefield)"
        if key == "start":
            return ">>> START <<<"
        for lab, val, _ in self.options(key):
            if val == v:
                return lab
        return str(v)

    # -------------------------------------------------------- drawing
    def render(self, con):
        con.clear()
        x0 = 4
        con.print(x0, 2, "Character and battle", fg=UI_HI)
        con.print(x0, 3, "Choose anything - or leave it to chance. Enter picks from a list, arrows cycle, type a name.",
                  fg=UI_DIM)
        y = 6 - 2 * max(0, len(self.ROWS) - 21)        # (one line more than the screen has: the form starts higher)
        self.rows = {}
        for i, (key, label) in enumerate(self.ROWS):
            sel = i == self.sel
            bg = UI_SEL_BG if sel else None
            con.print(x0, y, " " * 70, bg=bg)
            if key == "start":
                con.print(x0 + 20, y, self._value_label(key), fg=(240, 210, 120), bg=bg)
            else:
                con.print(x0, y, f"{label:<12}", fg=UI_DIM, bg=bg)
                con.print(x0 + 13, y, self._value_label(key)[:56], fg=UI_HI if sel else UI_TEXT, bg=bg)
            self.rows[y] = i
            y += 2
        # description of what's under the cursor
        key = self.ROWS[self.sel][0]
        desc = ""
        if key in ("theatre", "scenario", "role", "nation", "weapon", "unit", "service", "vehicle", "station",
                   "captured_vehicle", "ship", "ship_name", "aircraft", "sex"):
            for lab, val, d in self.options(key):
                if val == self.v[key]:
                    desc = d
        if key == "start":
            desc = self._summary()
        dx = x0 + 74
        dw = SCREEN_W - dx - 3
        con.draw_frame(dx - 1, 5, dw + 2, SCREEN_H - 9, clear=False, fg=(70, 65, 45))
        yy = 6
        from . import icons
        bottom = SCREEN_H - 5 - (15 if icons.on() else 0)
        for para in (desc or "").split("\n"):
            for line in textwrap.wrap(para, dw - 1) or [""]:
                if yy >= bottom:
                    break
                con.print(dx, yy, line, fg=UI_TEXT)
                yy += 1
        if icons.on():
            # the man you're making, as far as he's been chosen: his army's cloth and helmet, his job's weapon
            nat = self._nation() or ""
            role = self.v["role"] if self.v["role"] not in ("default", "random") else "rifleman"
            from . import looks
            face = looks.chosen(self.v, nat, role) if nat else ""
            icons.pic(dx + 2, SCREEN_H - 20, 9, 15, f"recruit|{nat}|{role}" + (f"|{face.split('|')[1]}" if face else ""))
            if face:                                          # his face, as it will be in the field
                icons.pic(dx + 12, SCREEN_H - 13, 9, 7, face)
                con.print(dx + 22, SCREEN_H - 8, "F  another face"[: dw - 23], fg=UI_DIM)
            if nat:
                icons.pic(dx + 12, SCREEN_H - 19, 5, 3, f"emblem|{nat}")
                con.print(dx + 12, SCREEN_H - 15, NATIONS[nat]["army"][: dw - 13], fg=UI_DIM)
            rinfo = ROLES.get(role) if role else None
            con.print(dx + 12, SCREEN_H - 14, (str(rinfo.get("name", "")) if isinstance(rinfo, dict) else "")[: dw - 13],
                      fg=UI_TEXT)
        if self.notice:
            con.print(x0, SCREEN_H - 3, self.notice[:SCREEN_W - 8], fg=UI_HI)
        con.print(x0, SCREEN_H - 2, "↑↓ choose a line  ←→ cycle  Enter pick  / find  Esc back", fg=UI_DIM)

    # -------------------------------------------------------- input
    def _cycle(self, key, d):
        if key == "fair":
            self.v["fair"] = not self.v["fair"]
            return
        opts = self.options(key)
        if not opts:
            return
        vals = [o[1] for o in opts]
        vmap: dict[str, object] = dict(self.v)
        cur_v = vmap.get(key)
        i = vals.index(cur_v) if cur_v in vals else 0
        self.v.__setitem__(key, vals[(i + d) % len(vals)])
        self._fixup(key)

    def _fixup(self, key):
        """Keep the choices consistent: a nation from the chosen side and battle, a rank that fits the job."""
        self.notice = ""
        self._memo.clear()
        if key == "service":
            self.v["scenario"] = "random"
            self.v["role"] = "default"
            self.v["rank"] = None
            self.v.update(ship=None, ship_name=None, aircraft=None, station=None)
            self._set_rows()
        if key in ("side", "theatre"):
            n = self._nation()
            vals = [o[1] for o in self.options("nation")]
            if n and n not in vals:
                self.v["nation"] = "random"
        if key == "nation" and self._nation():
            sd = NATIONS[self._nation()]["side"]
            if self._side() != sd:
                self.v["side"] = sd
        uval = self.v.get("unit")
        if key == "unit" and isinstance(uval, str) and uval.startswith("notable:"):
            # a division means its army, and one of the battles it fought
            from .data.notable import NOTABLE
            d = NOTABLE.get(uval.split(":", 1)[1])
            if d is not None:
                self.v["nation"] = d["nation"]
                self.v["side"] = NATIONS[d["nation"]]["side"]
                if self._theatre() not in d["theatres"]:
                    self.v["theatre"] = next((t for t in d["theatres"] if t in THEATRES), self.v["theatre"])
        if key == "unit":
            self._special_fix()
        if key in ("theatre", "service", "unit") and self.v.get("vehicle") not in [o[1] for o in self.options("vehicle")]:
            self.v["vehicle"] = None
        if self.v.get("vehicle"):
            from .vehicle_start import assignments, default_nation
            vid = self.v["vehicle"]
            captured = self.v["captured_vehicle"]
            if not captured and key in ("vehicle", "captured_vehicle"):
                choices = assignments(vid, theatre=self._theatre())
                if not choices:
                    choices = assignments(vid)
                    self.v["theatre"] = "random"
                nat = default_nation(vid, choices, self._nation())
                if nat:
                    self.v["nation"], self.v["side"] = nat, NATIONS[nat]["side"]
                    if self.v["unit"] not in [o[1] for o in self.options("unit")]:
                        self.v["unit"] = None
                    self.notice = f"Vehicle assignment: {NATIONS[nat]['name']} / {NATIONS[nat]['side'].title()}."
            elif not assignments(vid, self._theatre(), self._nation(), self._side(), captured):
                self.v["vehicle"] = None
                self.notice = "Vehicle cleared: no compatible assignment. Enable captured equipment to use a foreign model."
        self._berth_fix(key)
        if self.v.get("station") not in [o[1] for o in self.options("station")]:
            self.v["station"] = None
        if self.v["rank"] is not None and self.v["rank"] not in [o[1] for o in self.options("rank")]:
            self.v["rank"] = None
        her = [o[1] for o in self.options("sex")]
        if self.v["sex"] not in her:
            self.v["sex"] = her[0]                    # (a women's regiment; or a job no woman held there)
        self._set_rows()

    def _berth_fix(self, key):
        """A ship or aircraft that the other choices still allow, a mission she is sent on, a trade for the seat."""
        v = self.v
        if v["service"] not in self.SERVICE_ROWS:
            return
        from . import berths
        navy = v["service"] == "navy"
        mine = "ship" if navy else "aircraft"
        if key == "station" and v["station"] and v["role"] == "default":
            from .data.vehicles import AIRCRAFT
            ac_id = v.get("aircraft")
            role = berths.role_for_post(v["station"]) if navy else (
                berths.seat_trade(AIRCRAFT[ac_id], v["station"]) if ac_id else None)
            if role:
                v["role"] = role
                self._memo.clear()
                self.notice = f"Role set for the {'station' if navy else 'seat'}: {ROLES[role]['name']}."
        if v[mine] and key != mine and v[mine] not in [o[1] for o in self.options(mine)]:
            why = next((r["why"] for r in self._berth_rows(mine)[0] if r["value"] == v[mine]), None)
            v[mine] = None
            self._memo.clear()
            self.notice = f"{'Ship' if navy else 'Aircraft'} cleared: " + \
                (why or ("name your nation to keep one." if not self._nation() else "not in service there."))
        if key == mine and v["scenario"] not in [o[1] for o in self.options("scenario")]:
            v["scenario"] = "random"
            self._memo.clear()
            self.notice = "Mission cleared: she is not sent on it."
        if navy and v["ship_name"] not in [o[1] for o in self.options("ship_name")]:
            v["ship_name"] = None

    def _open_berth(self, key):
        from .berthui import PostingMenu
        rows, notes = self._berth_rows(key)
        navy = self.v["service"] == "navy"
        n, th = self._nation(), self._theatre()
        sub = (NATIONS[n]["name"] if n else "Any nation of your side") + ", " + \
            (f"{THEATRES[th]['battle']}, {THEATRES[th]['date'][0]}" if th else "any battle") + "."
        title = {"ship": "Your ship", "aircraft": "Your aircraft", "scenario": "Your mission", "ship_name": "Her name",
                 "station": "Your station aboard" if navy else "Your seat"}[key]

        def pick(val, key=key):
            if key in ("ship", "aircraft") and val and ":" in val:
                # a ship means her navy
                nat, val = val.split(":", 1)
                self.v["nation"], self.v["side"] = nat, NATIONS[nat]["side"]
                self._memo.clear()
                if self.v["unit"] not in [o[1] for o in self.options("unit")]:
                    self.v["unit"] = None
            self.v[key] = val
            self._fixup(key)
            if key in ("ship", "aircraft") and val:
                self._goto("station")
                self._open_berth("station")
        menu = PostingMenu(self.app, title, rows, pick, subtitle=sub, notes=notes)
        menu.sel = next((i for i, r in enumerate(rows) if r["value"] == self.v[key]), 0)
        self.app.push(menu)

    def _apply_code(self):
        from .runcode import parse
        d = parse(self.v["code"])
        if not d:
            self.notice = "Run code not read yet." if self.v["code"] else ""
            return
        self.v["seed"] = str(d["seed"])
        if d.get("theatre") in THEATRES:
            self.v["theatre"] = d["theatre"]
        if d.get("nation") in NATIONS:
            self.v["nation"] = d["nation"]
            self.v["side"] = NATIONS[d["nation"]]["side"]
        if d.get("role"):
            self.v["role"] = d["role"]
        s = d.get("setup") or {}
        if s.get("service") in self.SERVICE_ROWS:
            # a sailor's or an airman's code carries his ship or aircraft and his station
            self.v["service"] = str(s["service"])
            self.v["ship"] = s.get("ship")
            self.v["ship_name"] = s.get("ship_name")
            self.v["aircraft"] = s.get("aircraft")
            self.v["station"] = s.get("station")
            self._set_rows()
        self._memo.clear()
        for k in ("scenario", "difficulty", "fair", "face"):
            if s.get(k) is not None:
                self.v[k] = s[k]
        if s.get("sex") in ("woman", "man"):
            self.v["sex"] = s["sex"]
            self._set_rows()
        self.notice = f"Run code read. Seed {d['seed']}."

    def _special_fix(self):
        """A special unit means its army, and a battle it fought in."""
        u = self.v.get("unit")
        if not isinstance(u, str) or u in ("regular", "random", "default") or u.startswith("notable:"):
            return
        from .data.special import SPECIAL
        d = SPECIAL.get(u)
        if d is None:
            return
        if self._nation() not in d["nations"]:
            self.v["nation"] = d["nations"][0]
            self.v["side"] = NATIONS[d["nations"][0]]["side"]
        th_list = d.get("theatres")
        if th_list and self._theatre() not in th_list:
            self.v["theatre"] = next((t for t in th_list if t in THEATRES), self.v["theatre"])

    def _open(self, key):
        app = self.app
        if key == "start":
            return self.start()
        if key == "fair":
            self.v["fair"] = not self.v["fair"]
            return
        if key == "ironman":
            self.v["ironman"] = not self.v["ironman"]
            return
        if key in ("name", "seed", "code"):
            return
        if key == "traits":
            from .spawn import TRAITS
            items = [(TRAITS[t], t, "") for t in TRAITS]
            return app.push(ToggleMenu(app, "Traits", items, self.v["traits"] or [],
                                       lambda ch: self.v.__setitem__("traits", sorted(ch))))
        if key == "kit":
            from .data.items import ITEMS
            items = [(f"{ITEMS[t].name}" + (f" x{n}" if n > 1 else ""), t, getattr(ITEMS[t], "desc", ""))
                     for t, n in KIT_CHOICES if t in ITEMS]
            return app.push(ToggleMenu(app, "Extra kit", items, list(self.v["kit"]),
                                       lambda ch: self.v.__setitem__("kit", {t: dict(KIT_CHOICES)[t] for t in ch})))
        if self.v["service"] in self.SERVICE_ROWS and key in ("ship", "ship_name", "aircraft", "station", "scenario"):
            return self._open_berth(key)
        label = dict(self.ROWS)[key]

        def pick(v, key=key):
            self.v[key] = v
            self._fixup(key)
            if key == "service" and v in self.SERVICE_ROWS:
                # the next thing a sailor or an airman is asked: which ship, which aircraft
                first = self.SERVICE_ROWS[v][0][0]
                self._goto(first)
                self._open_berth(first)
        app.push(ChoiceMenu(app, label, [(lab, val, d, None) for lab, val, d in self.options(key)], pick))

    def on_key(self, key):
        k = self.ROWS[self.sel][0]
        if key.char == "/":
            def pick(field):
                self.sel = next(i for i, row in enumerate(self.ROWS) if row[0] == field)
                self._open(field)
            return search_choices(self.app, "Find a setup choice", [
                (label + ": " + self._value_label(field), field, "", None)
                for field, label in self.ROWS if field != "start"], pick)
        if key.char in ("f", "F") and k not in ("name", "seed", "code"):
            self.v["face"] = random.randrange(1 << 30)
            return
        if key.sym in (E.KeySym.UP, E.KeySym.KP_8):
            self.sel = (self.sel - 1) % len(self.ROWS)
        elif key.sym in (E.KeySym.DOWN, E.KeySym.KP_2, E.KeySym.TAB):
            self.sel = (self.sel + 1) % len(self.ROWS)
        elif key.sym in (E.KeySym.LEFT, E.KeySym.KP_4):
            self._cycle(k, -1)
        elif key.sym in (E.KeySym.RIGHT, E.KeySym.KP_6):
            self._cycle(k, 1)
        elif key.sym in (E.KeySym.RETURN, E.KeySym.KP_ENTER):
            self._open(k)
        elif key.sym == E.KeySym.ESCAPE:
            self.app.pop()
        elif key.sym == E.KeySym.BACKSPACE and k == "name":
            self.v["name"] = self.v["name"][:-1]
        elif key.sym == E.KeySym.BACKSPACE and k == "seed":
            self.v["seed"] = self.v["seed"][:-1]
        elif key.sym == E.KeySym.BACKSPACE and k == "code":
            self.v["code"] = self.v["code"][:-1]
            self._apply_code()
        elif key.sym == E.KeySym.SPACE and k == "name":
            if self.v["name"] and len(self.v["name"]) < 30:
                self.v["name"] += " "
        elif key.sym == E.KeySym.SPACE:
            self._open(k)
        elif key.char and k == "name":
            if len(self.v["name"]) < 30:
                self.v["name"] += key.char
        elif key.char and k == "seed":
            if key.char.isdigit() and len(self.v["seed"]) < 10:
                self.v["seed"] += key.char
        elif key.char and k == "code":
            if key.char.upper() in "0123456789ABCDEFGHJKMNPQRSTVWXYZ-" and len(self.v["code"]) < 90:
                self.v["code"] += key.char.upper()
                self._apply_code()
        elif key.char == " " and k != "name":
            self._open(k)

    def on_mouse_motion(self, tx, ty):
        if ty in self.rows:
            self.sel = self.rows[ty]

    def on_click(self, tx, ty, button):
        if ty in self.rows and button == 1:
            self.sel = self.rows[ty]
            self._open(self.ROWS[self.sel][0])

    # -------------------------------------------------------- go
    def start(self):
        rng = random.Random()
        v = self.v
        side = self._side() or (NATIONS[self._nation()]["side"] if self._nation() else rng.choice((ALLIES, AXIS)))
        nat = self._nation()
        th = self._theatre()
        if v.get("vehicle"):
            from .vehicle_start import assignments, default_nation
            choices = assignments(v["vehicle"], th, nat, self._side(), v["captured_vehicle"])
            if not choices:
                self.notice = "No compatible vehicle assignment. Change army, battle, or Vehicle use."
                return
            if nat is None and not v["captured_vehicle"]:
                nat = default_nation(v["vehicle"], choices)
                choices = [c for c in choices if c[1] == nat]
            th, nat, _ = rng.choices(choices, [c[2] for c in choices])[0]
            side = NATIONS[nat]["side"]
        elif th is None:
            # a random battle - but one this nation fought, on this side
            fought = [t for t, d in THEATRES.items() if nat is None or any(n == nat for n, _ in d["sides"][side])]
            berth = v["service"] in self.SERVICE_ROWS and (v["ship"] or v["aircraft"])
            if berth and nat:
                # ...and one his ship or aircraft was at (the list he chose from was drawn from these)
                from . import berths
                fought = [t for t in fought if berths.at_battle(v["service"], berth, nat, THEATRES[t])] or fought
            if v["sex"] == "woman":
                # ...and one where a woman could have been
                fought = [t for t in fought if any(self._her_roles(n, t) for n, _w in THEATRES[t]["sides"][side]
                                                   if nat in (None, n))] or fought
            th = rng.choice(fought or list(THEATRES))
        if nat is None or nat not in [n for n, _ in THEATRES[th]["sides"][side]]:
            pool = THEATRES[th]["sides"][side]
            if v["sex"] == "woman":
                pool = [(n, w) for n, w in pool if self._her_roles(n, th)] or pool
            nat = rng.choices([n for n, _ in pool], [w for _, w in pool])[0]
        from .data.roles import SERVICE_ROLES
        hers = self._her_roles(nat, th) if v["sex"] == "woman" and not self._unit_id() else {}
        if v["role"] == "default":
            role = None
            if hers and v["service"] == "army" and v["scenario"] == "random" and not v.get("vehicle"):
                # the army's choice, among the jobs it gave women (and as often as it gave them)
                role = rng.choices(list(hers), [PLAYER_ROLE_WEIGHTS.get(r, 1) * s for r, s in hers.items()])[0]
        elif v["role"] == "random":
            sv = v["service"]
            role = rng.choice(list(hers) or (SERVICE_ROLES[sv] if sv in SERVICE_ROLES else list(PLAYER_ROLE_WEIGHTS)))
        else:
            role = v["role"]
        if role is None and v["service"] == "air" and v["aircraft"]:
            # a trade that has a seat in the aircraft he chose
            from . import berths
            from .data.vehicles import AIRCRAFT
            at = AIRCRAFT[v["aircraft"]]
            role = rng.choice(sorted({berths.seat_trade(at, st) for st in berths.seats(at)}))
        setup = dict(scenario=v["scenario"], service=v["service"], rank=v["rank"], name=v["name"] or None,
                     traits=v["traits"], unit=v["unit"], vehicle=v["vehicle"], station=v["station"],
                     captured_vehicle=v["captured_vehicle"],
                     weapon=v["weapon"], kit=dict(v["kit"]), fair=v["fair"], role_random=v["role"] == "random",
                     difficulty=v["difficulty"], ironman=bool(v["ironman"]),
                     seed=int(v["seed"]) if v["seed"].isdigit() else None,
                     run_code=v["code"] or None)
        if v["service"] in self.SERVICE_ROWS:
            setup.update(ship=v["ship"], ship_name=v["ship_name"], aircraft=v["aircraft"])
        setup["face"] = v["face"]
        if v["sex"]:
            setup["sex"] = v["sex"]
        self.app.start_game(th, nat, role, setup)

    def _her_roles(self, nat, th) -> dict:
        """The jobs of this service a woman held in that army at that battle (and the share of them she was)."""
        from .data.roles import SERVICE_ROLES, SPECIAL_ROLE_LIST
        from .women import roles_open
        sv = self.v["service"]
        roles = SERVICE_ROLES[sv] if sv in SERVICE_ROLES else list(PLAYER_ROLE_WEIGHTS) + SPECIAL_ROLE_LIST + ["agent", "partisan", "surgeon"]
        return roles_open(nat, theatre_year(THEATRES[th]), roles)


R_COMMAND = {0: "The lowest of the low.", 1: "A private who's lasted.", 2: "Leads a fire team.", 3: "Leads a squad.",
             4: "A senior squad leader.", 5: "Second in command of a platoon.",
             6: "The company's senior NCO.", 7: "The battalion's senior NCO.",
             8: "Leads a platoon.", 9: "Leads a platoon (and wishes it were a company).",
             10: "Commands a company.", 11: "A battalion's second in command, or on the staff.",
             12: "Commands a battalion.",
             13: "Commands a regiment.", 14: "Commands a brigade.", 15: "Commands a division.", 16: "Commands a corps.",
             17: "Commands an army.", 18: "Commands an army group - or a whole front."}


def _intro_scene(game):
    """The picture for this briefing's ground: weather first, then the hour, then the country."""
    th = game.theatre
    climate = (game.map.climate if game.map is not None else th.get("climate")) or "temperate"
    if game.__dict__.get("domain") == "sea" or th.get("sea"):
        return "the sea"
    if climate in ("winter", "arctic"):
        return "snow"
    if game.weather in ("rain", "storm"):
        return "the road in the rain"
    hour = th.get("date", (1944, 6, 6, 6, 0))[3]
    if climate in ("desert",):
        return "dawn barrage"
    if game.map is not None and game.map.biome in ("town", "city_ruins", "factory", "village"):
        return "a ruined street"
    if hour < 8:
        return "dawn barrage"
    if hour >= 21 or hour < 5:
        return "night patrol"
    return "dawn barrage"


class BriefingState:
    KIT_ROWS = 10                       # the most the laid-out kit may take of the page

    def __init__(self, app, game):
        self.app = app
        self.game = game
        from . import kitstrip
        kitstrip.attend(getattr(app, "settings", None))
        if (getattr(app, "settings", None) or {}).get("screen_reader") and game.player is not None:
            from . import screenreader
            screenreader.say("You carry: " + kitstrip.words(kitstrip.carried(game.player)) + ".")
        self._seed = random.randrange(9999)
        self._t = time.monotonic()
        # the briefing is written before the moving world places the player: take the ways up from where he is
        if game.scenario not in ("pow",) and not game.scenario.startswith(("air:", "sea:")):
            from .scenarios import approaches
            game.approaches = approaches(game)

    def wants_tick(self):
        return True

    def render(self, con):
        con.clear()
        f = (time.monotonic() - self._t) * 2.0
        th = self.game.theatre
        name = _intro_scene(self.game)
        lines_, cols_ = _scene(name, f, self._seed)
        x0 = (SCREEN_W - SCENE_W) // 2
        for i, (line, row) in enumerate(zip(lines_, cols_)):
            for j, ch in enumerate(line):
                if ch != " ":
                    con.print(x0 + j, 1 + i, ch, fg=row[j])
        head = f" {th['name']} - {th['date'][2]} {th['date'][1]}.{th['date'][0]}, {th['date'][3]:02d}:00 "
        con.print(SCREEN_W - len(head) - 2, 6, head, fg=(190, 175, 130))
        from . import kitstrip
        lines = []
        kit_at = kit_end = None
        kit = kitstrip.carried(self.game.player)
        for l in self.game.briefing:
            if not l:
                lines.append(("", None))
                continue
            if kit_end is not None and len(lines) == kit_end:
                lines.append(("", None))             # (a line's air between the kit and what's said next)
            if l == kitstrip.KIT_LINE and kit:
                if kitstrip.plain(self.app.settings):
                    l = "You carry: " + kitstrip.words(kit) + "."      # (in words, for a reader with no pictures)
                else:
                    # the kit itself, laid out as it is in the kit screen: one line to say so, then the blocks
                    lines.append((l, UI_DIM))
                    kit_at = len(lines)
                    lines += [("", None)] * kitstrip.height(kit, SCREEN_W - 16, big=True, max_rows=self.KIT_ROWS)
                    kit_end = len(lines)
                    continue
            for i, w in enumerate(textwrap.wrap(l, SCREEN_W - 16)):
                col = UI_HI if l is self.game.briefing[0] else UI_TEXT
                lines.append((w, col))
        opts = self.game.__dict__.get("approaches") or []
        land = not self.game.scenario.startswith(("air:", "sea:")) and self.game.scenario != "pow"
        foot = ("1-3: choose a way up   " if opts else "") + ("m: the map   " if land else "") + \
            "Enter: begin   ?: how to play"
        draw_center_box(con, "Briefing", lines, width=SCREEN_W - 10, height=SCREEN_H - 10, top=7, footer=foot)
        if kit_at is not None and kit_at < SCREEN_H - 14:
            kitstrip.strip(con, 7, 9 + kit_at, SCREEN_W - 16, kit, big=True, layer="ui",
                           max_rows=min(self.KIT_ROWS, SCREEN_H - 14 - kit_at))
        if opts and not any("Way up: " in l for l, _c in lines):
            chosen = self.game.__dict__.get("approach_taken")
            if chosen:
                con.print(6, SCREEN_H - 4, f"Approach: the {chosen[0]}.".ljust(50), fg=UI_HI)

    def on_key(self, key):
        if key.char == "m" and self.game.scenario != "pow" and not self.game.scenario.startswith(("air:", "sea:")) \
                and self.game.sector is not None:
            # the briefing is given over the map: the line, who stands where, the plan as it was drawn
            return self.app.push(OvermapState(self.app, self.game))
        if key.sym in (E.KeySym.RETURN, E.KeySym.KP_ENTER, E.KeySym.SPACE, E.KeySym.ESCAPE):
            self.app.replace(PlayState(self.app, self.game))
        elif key.char in ("1", "2", "3"):
            from .scenarios import take_approach
            i = int(key.char) - 1
            if take_approach(self.game, i):
                ch = self.game.__dict__.get("approach_taken")
                if ch:
                    self.game.msg(f"You take the way up: the {ch[0]}.", "info")
        elif key.char == "?":
            self.app.push(HelpState(self.app))

    def on_click(self, tx, ty, b):
        self.app.replace(PlayState(self.app, self.game))


def p_dead(game) -> bool:
    return game.player is not None and not game.player.alive


class GameOverState:
    KEPT = "\x00kept"                   # a line of the first page that is drawn, not written: what was on him

    def __init__(self, app, game):
        self.app = app
        self.game = game
        self.award_page = 0
        self.page = 0
        self._quote = None
        from .game import Game
        Game.delete_save()
        from . import diary, reportcard, runs
        self.diary_path = diary.export(game)
        self.chronicle_path = diary.export_chronicle(game)
        self.report_path = reportcard.export(game)
        self._compare = False
        if getattr(game, "run_id", None):
            try:
                runs.note(game.run_id, game, dead=bool(p_dead(game)))
            except Exception:
                pass

    def render(self, con):
        con.clear()
        g = self.game
        p = g.player
        if self.page == 1:
            return self._render_aftermath(con, g)
        if self.page == 2:
            return self._render_diary(con, g)
        if self.page == 3:
            return self._render_report(con, g)
        if self.page == 4:
            return self._render_route(con, g)
        lines = []
        for w in textwrap.wrap(g.death_text or g.victory_text or "The war goes on without you.", 49):
            lines.append((w, (230, 200, 160)))
        lines.append(("", None))
        lines.append((f"{g.theatre['name']}: {g.theatre['battle']}", UI_DIM))
        mins = g.clock // 60
        lines.append((f"You lasted {mins // 60}h {mins % 60:02d}m.", UI_TEXT))
        lines.append((f"Enemy killed by your hand: {g.stats['kills']}.   Vehicles destroyed: {g.stats['vehicles_killed']}.", UI_TEXT))
        lines.append((f"Times wounded: {g.stats['wounds']}.   Shots fired: {p.stats['shots']}, hits: {p.stats['hits']}.", UI_TEXT))
        lines.append((f"Places fought over: {len(g.sector_log)}.   Objectives taken with your squad: {g.stats['objectives']}.", UI_TEXT))
        from . import trade as _trade
        tr = _trade.summary(g)
        if tr:
            lines.append(("Trade: " + ", ".join(tr) + ".", (200, 205, 175)))
        if g.stats["desertions"]:
            lines.append(("You left your post under fire.", (220, 120, 80)))
        lines.append(("", None))
        from . import kitstrip
        kept = [i for i in p.inv if i.t.tool in ("letter", "photo", "rosary", "dogtags", "coin", "bible", "harmonica")]
        keep = [i.name for i in kept]
        if keep and kitstrip.plain(self.app.settings):
            lines.append(("On the body: " + ", ".join(keep) + ".", UI_DIM))
        elif keep:
            lines.append(("On the body:", UI_DIM))
            lines.append((self.KEPT, None))        # (the things themselves, drawn where this line falls)
        lines.append(("", None))
        lines.append(("Your name has been added to the memorial.", UI_DIM))
        from .awards import records, draw_card
        awards = records(g.command, p.nation)
        pages = max(1, (len(awards) + 2) // 3)
        self.award_page = min(self.award_page, pages - 1)
        con.draw_frame(1, 1, SCREEN_W - 2, SCREEN_H - 2, fg=UI_FRAME, bg=UI_BG, clear=True)
        title = "IN MEMORIAM" if "Killed" in (g.death_text or "") else "AFTER ACTION REPORT"
        con.print(4, 2, title, fg=UI_HI, bg=UI_BG)
        con.print(4, 4, f"{p.rank_full} {p.name}"[:50], fg=(230, 216, 177), bg=UI_BG)
        y = 6
        for line, col in lines:
            if line == self.KEPT:
                if y < SCREEN_H - 8:
                    y += kitstrip.strip(con, 4, y, 49, kept, layer="ui", max_rows=SCREEN_H - 5 - y)
                continue
            for wrapped in textwrap.wrap(line, 49) or [""]:
                if y >= SCREEN_H - 5:
                    break
                con.print(4, y, wrapped, fg=col or UI_TEXT, bg=UI_BG)
                y += 1
        timeline = getattr(g, "death_timeline", None) or []
        if timeline and y < SCREEN_H - 9:
            y += 1
            con.print(4, y, "WHAT LED TO IT", fg=(200, 175, 130), bg=UI_BG)
            y += 1
            from .afteraction import render as draw_timeline, remark
            y = draw_timeline(con, 4, y, 49, timeline, max_y=SCREEN_H - 9) + 1
            advice = getattr(g, "death_advice", ()) or ()
            if advice and y < SCREEN_H - 6:
                con.print(4, y, "NEXT TIME", fg=(170, 205, 165), bg=UI_BG)
                y += 1
                from . import textfit as _tf
                for tip in advice:
                    for w in _tf.clip(tip, 49, max(1, SCREEN_H - 5 - y)):
                        if y >= SCREEN_H - 4:
                            break
                        con.print(4, y, _tf.fit(w, 49), fg=(195, 210, 185), bg=UI_BG)
                        y += 1
            if y < SCREEN_H - 5:
                y += 1
                from . import textfit as _tf
                for w in _tf.clip(remark(g), 49, max(1, SCREEN_H - 6 - y)):
                    con.print(4, y, _tf.fit(w, 49), fg=(150, 145, 125), bg=UI_BG)
                    y += 1
            if y < SCREEN_H - 9:
                y += 1
                from . import quotes
                if self._quote is None:
                    self._quote = quotes.pick(g)
                quotes.render(con, 4, y, 49, self._quote, max_rows=6)
        con.print(58, 4, f"DECORATIONS & CITATIONS   {len(awards)} awarded", fg=(235, 209, 139), bg=UI_BG)
        if not awards:
            con.print(60, 8, "No decorations awarded.", fg=UI_DIM, bg=UI_BG)
        for i, award in enumerate(awards[self.award_page * 3:self.award_page * 3 + 3]):
            draw_card(con, award, 58, 6 + i * 13, SCREEN_W - 61)
        con.print(4, SCREEN_H - 3, "Enter / Esc: main menu   Tab: consequences, diary, report   M: the ground   "
                  + ("R: fight this ground again   " if getattr(g, "run_code", None) else "")
                  + "H: earlier runs", fg=UI_DIM, bg=UI_BG)
        if pages > 1:
            con.print(59, SCREEN_H - 3, f"Left / Right: awards   {self.award_page + 1}/{pages}", fg=UI_HI, bg=UI_BG)

    def _render_aftermath(self, con, g):
        from .legacy import project
        con.draw_frame(4, 2, SCREEN_W - 8, SCREEN_H - 7, fg=UI_FRAME, bg=UI_BG, clear=True)
        con.print(6, 3, "WHAT IT MAY COME TO", fg=(205, 185, 135), bg=UI_BG)
        con.print(6, 4, "None of this is certain. It is what the record makes likely.", fg=UI_DIM, bg=UI_BG)
        y = 6
        cols = {"good": (190, 215, 170), "bad": (230, 170, 140), "mixed": (215, 200, 160), "flat": (185, 182, 165)}
        from . import textfit as _tf
        for text, tone in project(g):
            for w in _tf.clip(text, SCREEN_W - 16, max(1, SCREEN_H - 8 - y)):
                if y >= SCREEN_H - 8:
                    break
                con.print(6, y, _tf.fit(w, SCREEN_W - 16), fg=cols.get(tone, UI_TEXT), bg=UI_BG)
                y += 1
            y += 1
            if y >= SCREEN_H - 8:
                break
        from .rumination import numbers, why
        nums = numbers(g)
        if nums and y < SCREEN_H - 7:
            con.print(6, y, "BY THE NUMBERS", fg=(200, 185, 150), bg=UI_BG)
            y += 1
            for line in nums:
                for w in _tf.clip(line, SCREEN_W - 16, max(1, SCREEN_H - 5 - y)):
                    if y >= SCREEN_H - 5:
                        break
                    con.print(6, y, _tf.fit(w, SCREEN_W - 16), fg=(205, 195, 170), bg=UI_BG)
                    y += 1
        if y < SCREEN_H - 5:
            y += 1
            for w in _tf.clip(why(g), SCREEN_W - 16, max(1, SCREEN_H - 4 - y)):
                con.print(6, y, _tf.fit(w, SCREEN_W - 16), fg=(225, 205, 155), bg=UI_BG)
                y += 1
        con.print(6, SCREEN_H - 3, "Tab: back to the report   M: the ground   Enter / Esc: main menu",
                  fg=UI_DIM, bg=UI_BG)

    def _render_diary(self, con, g):
        con.draw_frame(4, 2, SCREEN_W - 8, SCREEN_H - 7, fg=UI_FRAME, bg=UI_BG, clear=True)
        con.print(6, 3, f"THE DIARY OF {g.player.name.upper()}", fg=(215, 200, 160), bg=UI_BG)
        y = 4
        from . import textfit as _tf
        entries = list(g.__dict__.get("diary", []))[-18:]
        for e in entries:
            if y >= SCREEN_H - 6:
                break
            con.print(6, y, f"{e['stamp']}  {e['where']}"[:SCREEN_W - 14], fg=(175, 160, 135), bg=UI_BG)
            y += 1
            for w in _tf.clip(e["text"], SCREEN_W - 16, max(1, SCREEN_H - 7 - y)):
                if y >= SCREEN_H - 7:
                    break
                con.print(8, y, _tf.fit(w, SCREEN_W - 16), fg=(212, 205, 184), bg=UI_BG)
                y += 1
            y += 1
        if self.diary_path:
            con.print(6, SCREEN_H - 3, f"Copied out to {self.diary_path}"[:SCREEN_W - 12], fg=UI_DIM, bg=UI_BG)
        con.print(6, SCREEN_H - 3 if not self.diary_path else SCREEN_H - 4,
                  "Tab: report / what it may come to   M: the ground   Enter / Esc: main menu",
                  fg=UI_DIM, bg=UI_BG)

    def _render_report(self, con, g):
        con.draw_frame(4, 2, SCREEN_W - 8, SCREEN_H - 7, fg=UI_FRAME, bg=UI_BG, clear=True)
        con.print(6, 3, "AFTER ACTION REPORT", fg=(205, 185, 135), bg=UI_BG)
        con.print(6, 4, "Kept with the diary and in the reports folder.", fg=UI_DIM, bg=UI_BG)
        y = 6
        from . import textfit as _tf
        if self._compare:
            from . import reportcard
            for line in reportcard.compare(g):
                for w in _tf.clip(line, SCREEN_W - 16, max(1, SCREEN_H - 7 - y)):
                    if y >= SCREEN_H - 7:
                        break
                    con.print(6, y, _tf.fit(w, SCREEN_W - 16), fg=(205, 195, 170), bg=UI_BG)
                    y += 1
        else:
            from . import reportcard
            cols = {"dim": (155, 150, 130), "good": (150, 225, 150), "bad": (235, 120, 100), "": UI_TEXT}
            for text, tone in reportcard.lines(g):
                for w in _tf.clip(text, SCREEN_W - 16, max(1, SCREEN_H - 7 - y)):
                    if y >= SCREEN_H - 7:
                        break
                    con.print(6, y, _tf.fit(w, SCREEN_W - 16), fg=cols.get(tone, UI_TEXT), bg=UI_BG)
                    y += 1
        if self.report_path:
            out_note = f"Report: {self.report_path}" + (f"   Chronicle: {self.chronicle_path}" if getattr(self, "chronicle_path", None) else "")
            con.print(6, SCREEN_H - 4, out_note[:SCREEN_W - 12], fg=UI_DIM, bg=UI_BG)
        con.print(6, SCREEN_H - 3, "Tab: route map / summary   H: earlier runs   M: the ground   "
                  "Enter / Esc: main menu", fg=UI_DIM, bg=UI_BG)

    def _render_route(self, con, g):
        """Plot the soldier's sampled route, grease-pencil marks, and key events on a field sheet."""
        con.draw_frame(4, 2, SCREEN_W - 8, SCREEN_H - 7, fg=UI_FRAME, bg=UI_BG, clear=True)
        con.print(6, 3, "GROUND COVERED — ROUTE & MARKS", fg=(215, 200, 160), bg=UI_BG)
        from . import diary
        trail: list[tuple[int, int, int, str]] = list(g.__dict__.get("run_trail") or ())
        pos = diary._world_xy(g)
        if pos is not None and (not trail or (trail[-1][0], trail[-1][1]) != pos):
            trail.append((pos[0], pos[1], int(g.turn), g.sector.name if g.sector else "the field"))
        marks = list(g.__dict__.get("map_marks") or ())
        events = [e for e in g.__dict__.get("diary", ()) if "wx" in e and "wy" in e]
        pts = [(t[0], t[1]) for t in trail] + [(m["wx"], m["wy"]) for m in marks if "wx" in m and "wy" in m]
        pts += [(e["wx"], e["wy"]) for e in events]
        bx, by, bw, bh = 7, 5, SCREEN_W - 14, SCREEN_H - 13
        con.draw_frame(bx - 1, by - 1, bw + 2, bh + 2, fg=(85, 78, 60), bg=(18, 17, 14), clear=True)
        if not pts:
            con.print(bx + 2, by + 2, "No route recorded on land for this run.", fg=UI_DIM, bg=(18, 17, 14))
        else:
            xs = [q[0] for q in pts]
            ys = [q[1] for q in pts]
            minx, maxx = min(xs) - 6, max(xs) + 6
            miny, maxy = min(ys) - 6, max(ys) + 6
            span_x = max(20, maxx - minx)
            span_y = max(14, maxy - miny)

            def to_cell(wx, wy):
                cx = bx + int(round((wx - minx) / span_x * (bw - 3))) + 1
                cy = by + int(round((wy - miny) / span_y * (bh - 3))) + 1
                return max(bx, min(bx + bw - 1, cx)), max(by, min(by + bh - 1, cy))

            for i in range(len(trail) - 1):
                c0 = to_cell(trail[i][0], trail[i][1])
                c1 = to_cell(trail[i + 1][0], trail[i + 1][1])
                for px, py in tcod.los.bresenham(c0, c1):
                    con.print(int(px), int(py), "·", fg=(120, 175, 220), bg=(18, 17, 14))
            from .marks import KINDS as _MK
            for mk in marks:
                if "wx" in mk and "wy" in mk:
                    cx, cy = to_cell(mk["wx"], mk["wy"])
                    ch = _MK.get(mk.get("kind"), ("?",))[0]
                    con.print(cx, cy, ch, fg=(225, 170, 95), bg=(18, 17, 14))
            for e in events:
                cx, cy = to_cell(e["wx"], e["wy"])
                k = e.get("kind")
                if k == "loss":
                    con.print(cx, cy, "†", fg=(210, 95, 95), bg=(18, 17, 14))
                elif k == "ground":
                    con.print(cx, cy, "■", fg=(135, 210, 130), bg=(18, 17, 14))
                elif k == "death":
                    con.print(cx, cy, "X", fg=(245, 70, 70), bg=(18, 17, 14))
            if trail:
                sx0, sy0 = to_cell(trail[0][0], trail[0][1])
                con.print(sx0, sy0, "S", fg=(140, 235, 140), bg=(18, 17, 14))
                sx1, sy1 = to_cell(trail[-1][0], trail[-1][1])
                con.print(sx1, sy1, "X" if not g.player.alive else "@",
                          fg=(245, 80, 80) if not g.player.alive else (245, 230, 130), bg=(18, 17, 14))
        con.print(6, SCREEN_H - 6, "S start  · route  ■ ground taken  † comrade lost  X end   (N ↑)",
                  fg=(185, 180, 155), bg=UI_BG)
        if getattr(self, "chronicle_path", None):
            con.print(6, SCREEN_H - 4, f"Illustrated chronicle exported to {self.chronicle_path}"[:SCREEN_W - 12],
                      fg=(195, 205, 165), bg=UI_BG)
        con.print(6, SCREEN_H - 3, "Tab: back to summary   M: the ground   Enter / Esc: main menu",
                  fg=UI_DIM, bg=UI_BG)

    def _replay(self):
        g = self.game
        d = {}
        from .runcode import parse
        got = parse(g.run_code or "")
        if got:
            d = dict(got)
        self.app.start_game(d.get("theatre") or g.theatre_id, d.get("nation") or g.player_nation,
                            d.get("role"), dict(d.get("setup") or {}, run_code=g.run_code))

    def on_key(self, key):
        if key.char in ("m", "M"):
            from .mapui import MapState
            from .game import Game
            play = PlayState(self.app, self.game)      # for reading the ground, not for walking it
            Game.delete_save()
            return self.app.push(MapState(self.app, self.game, play, live=False))
        if key.char in ("r", "R") and getattr(self.game, "run_code", None):
            return self._replay()
        if key.char in ("h", "H"):
            self._compare = not self._compare
            self.page = 3
            return
        if key.sym == E.KeySym.TAB:
            self.page = (self.page + 1) % 5
            return
        if self.page in (1, 2, 3, 4) and key.sym in (E.KeySym.RETURN, E.KeySym.KP_ENTER, E.KeySym.ESCAPE):
            self.app.reset_to_menu()
            return
        if self.page == 0 and key.sym in (E.KeySym.RIGHT, E.KeySym.DOWN, E.KeySym.PAGEDOWN):
            from .awards import records
            pages = max(1, (len(records(self.game.command, self.game.player.nation)) + 2) // 3)
            self.award_page = (self.award_page + 1) % pages
        elif self.page == 0 and key.sym in (E.KeySym.LEFT, E.KeySym.UP, E.KeySym.PAGEUP):
            self.award_page = max(0, self.award_page - 1)
        elif key.sym in (E.KeySym.RETURN, E.KeySym.KP_ENTER, E.KeySym.ESCAPE, E.KeySym.SPACE):
            self.app.reset_to_menu()

    def on_click(self, tx, ty, b):
        if b == 3 or (ty >= SCREEN_H - 4 and tx < 55):
            self.app.reset_to_menu()
        elif b == 1 and ty >= SCREEN_H - 4:
            self.on_key(Key(sym=E.KeySym.RIGHT))


class TextState:
    def __init__(self, app, title, lines):
        self.app = app
        self.title = title
        self.lines = lines
        self.scroll = 0
        self.search = Search()

    def matching_lines(self):
        return [line for line in self.lines if self.search.matches(line[0] if isinstance(line, tuple) else line)]

    def render(self, con):
        con.clear()
        out = []
        for l in self.matching_lines():
            if isinstance(l, tuple):
                out.append(l)
            else:
                for w in textwrap.wrap(l, SCREEN_W - 12) or [""]:
                    out.append((w, UI_TEXT))
        self.scroll = min(self.scroll, max(0, len(out) - (SCREEN_H - 6)))
        vis = out[self.scroll:self.scroll + SCREEN_H - 6] or [("No matches.", UI_DIM)]
        footer = self.search.prompt() if self.search.typing or self.search.query else "Esc close  ↑↓ scroll  / search"
        draw_center_box(con, self.title, vis, width=SCREEN_W - 6, footer=footer, top=1)

    def on_key(self, key):
        event = self.search.key(key)
        if event:
            if event == "changed":
                self.scroll = 0
            return
        if key.sym in (E.KeySym.ESCAPE, E.KeySym.RETURN, E.KeySym.KP_ENTER) or key.char in ("q", "?"):
            self.app.pop()
        elif key.sym in (E.KeySym.DOWN, E.KeySym.KP_2, E.KeySym.PAGEDOWN):
            self.scroll += 1 if key.sym != E.KeySym.PAGEDOWN else 20
        elif key.sym in (E.KeySym.UP, E.KeySym.KP_8, E.KeySym.PAGEUP):
            self.scroll = max(0, self.scroll - (1 if key.sym != E.KeySym.PAGEUP else 20))

    def on_wheel(self, dy):
        self.scroll = max(0, self.scroll - dy)

    def on_click(self, tx, ty, b):
        self.app.pop()


class OrdersState:
    """The orders book: every order you hold, written up as you'd keep it in a field notebook - who gave it, how
    it reached you, when, by when, what's in it for you and what happens if you don't.  Enter makes one the order
    you get on with (and Enter on the map then does it)."""
    PAPER = (58, 52, 38)
    INK = (225, 210, 170)
    FAINT = (160, 145, 110)
    LEFT = 34

    def __init__(self, app, play):
        from .orders import book
        self.app = app
        self.play = play
        self.orders = book(play.game)
        self.sel = 0
        self.scroll = 0

    def render(self, con):
        from .orders import _clock, _left
        con.clear()
        g = self.play.game
        W, H = con.width, con.height
        con.draw_rect(1, 1, W - 2, H - 2, ord(" "), bg=self.PAPER)
        watch = g.player.has_tool("watch") is not None
        con.print(3, 2, f"ORDERS - {g.now().strftime('%H:%M, %d %B %Y' if watch else '%d %B %Y')}", fg=self.INK,
                  bg=self.PAPER)
        con.print(3, 3, "Higher orders govern. Enter: follow. g: locate on map. / find. Esc: close.", fg=self.FAINT, bg=self.PAPER)
        if not self.orders:
            con.print(3, 6, "Nothing. For once, nobody wants anything of you.", fg=self.INK, bg=self.PAPER)
            return
        self.sel = self.sel % len(self.orders)
        rows = max(1, (H - 9) // 2)
        if self.sel < self.scroll:
            self.scroll = self.sel
        elif self.sel >= self.scroll + rows:
            self.scroll = self.sel - rows + 1
        _ETAG = {"medical": "MED", "hq": "HQ", "battalion": "BN", "company": "COY",
                 "platoon": "PLT", "squad": "SQD", "personal": "DUTY"}
        _ECOL = {"medical": (255, 115, 95), "hq": (245, 210, 120), "battalion": (235, 200, 125),
                 "company": (165, 210, 240), "platoon": (175, 215, 235), "squad": (180, 220, 150),
                 "personal": (225, 210, 170)}
        y = 5
        for k in range(self.scroll, min(len(self.orders), self.scroll + rows)):
            o = self.orders[k]
            ec = o.get("echelon", "")
            tag = _ETAG.get(ec, "")
            who = o["who"].split(",")[0]
            due = "paused" if o["deferred"] and o["due"] is not None else _left(g, o["due"]) if o["due"] is not None else ""
            mark = "*" if o["governing"] else ">" if o["active"] else "~" if o["deferred"] else "-"
            fg = self.FAINT if o["deferred"] else _ECOL.get(ec, (180, 220, 150) if o["governing"] else self.INK)
            bg = (95, 82, 55) if k == self.sel else self.PAPER
            head = f"{mark} [{tag}] {who}" if tag else f"{mark} {who}"
            con.print(3, y, head[:self.LEFT - 4], fg=fg, bg=bg)
            if due:
                con.print(self.LEFT - len(due) - 1, y, due, fg=self.FAINT, bg=bg)
            y += 2
        if self.scroll > 0:
            con.print(self.LEFT - 3, 4, "▲", fg=self.INK, bg=self.PAPER)
        if self.scroll + rows < len(self.orders):
            con.print(self.LEFT - 3, H - 3, "▼", fg=self.INK, bg=self.PAPER)
        o = self.orders[self.sel]
        x = self.LEFT + 2
        wdt = W - x - 4
        y = 5
        con.draw_rect(self.LEFT, 5, 1, H - 8, ord("│"), fg=self.FAINT, bg=self.PAPER)
        from . import icons
        if icons.on():
            # how it reached you, and whose army it comes from (a picture at the top right of the page)
            icons.pic(W - 14, 5, 7, 3, f"how:x|{o['how']}")
            icons.pic(W - 6, 5, 3, 2, f"emblem|{g.player.nation}")

        def put(label, text, col=None):
            nonlocal y
            if not text or y >= H - 3:
                return
            con.print(x, y, label, fg=self.FAINT, bg=self.PAPER)
            for line in textwrap.wrap(str(text), max(12, wdt - 12)) or [""]:
                if y >= H - 3:
                    break
                con.print(x + 12, y, line, fg=col or self.INK, bg=self.PAPER)
                y += 1
            y += 1
        wdt = wdt - (15 if icons.on() else 0)
        ec_name = {"medical": "Medical (urgent)", "hq": "Headquarters", "battalion": "Battalion",
                   "company": "Company", "platoon": "Platoon", "squad": "Squad / Section",
                   "personal": "Personal duty"}.get(o.get("echelon", ""), "")
        put("Level", ec_name, _ECOL.get(o.get("echelon", "")))
        put("From", o["who"])
        put("How", o["how"])
        put("Authority", o["authority_name"])
        put("Priority", o["status"] + (" / Enter follows this" if o["active"] else ""))
        pt = o.get("point")
        if pt is not None and g.player is not None:
            from .senses import direction_word
            from .play import yards
            px, py = (g.player.vehicle.x, g.player.vehicle.y) if g.player.vehicle is not None else (g.player.x, g.player.y)
            dx_, dy_ = pt[0] - px, pt[1] - py
            put("Where", f"{direction_word(dx_, dy_)}, {yards(math.hypot(dx_, dy_))} (g: centre map)", (235, 220, 145))
        put("Why", o["reason"])
        put("Given", _clock(g, o["issued"]) if o.get("issued") is not None and o["issued"] <= g.turn else "")
        if o["due"] is not None:
            clk = _clock(g, o["due"])
            put("By", "Paused while higher orders apply" if o["deferred"] else
                f"{clk} ({_left(g, o['due'])})" if clk else _left(g, o["due"]),
                (250, 200, 120) if o["due"] - g.turn < 120 else None)
        put("Order", o["text"], (255, 165, 140) if o.get("echelon") == "medical" else (240, 230, 190))
        put("The plan", o.get("detail"))                      # (the company's whole plan: orders.squad_words)
        put("If done", o["reward"], (180, 220, 150))
        put("If not", "No penalty while deferred. Once active: " + o["penalty"] if o["deferred"] else o["penalty"],
            (240, 160, 130))
        con.print(3, H - 2, "* governing   > following   ~ deferred   |   g: locate objective   Enter: follow",
                  fg=self.FAINT, bg=self.PAPER)

    def on_key(self, key):
        from .orders import focus
        if key.char == "/":
            return search_choices(self.app, "Find an order",
                                  [(o["text"], i, f"{o['who']} — {o.get('reward', '')}", None)
                                   for i, o in enumerate(self.orders)], lambda i: setattr(self, "sel", i))
        if key.sym == E.KeySym.ESCAPE or key.char in ("T", "q"):
            self.app.pop()
        elif key.sym in (E.KeySym.DOWN, E.KeySym.KP_2) or key.char == "j":
            self.sel = (self.sel + 1) % max(1, len(self.orders))
        elif key.sym in (E.KeySym.UP, E.KeySym.KP_8) or key.char == "k":
            self.sel = (self.sel - 1) % max(1, len(self.orders))
        elif key.char == "g" and self.orders:
            o = self.orders[self.sel % len(self.orders)]
            pt = o.get("point")
            if pt is not None and self.play is not None and self.play.game.map.in_bounds(pt[0], pt[1]):
                self.app.pop()
                self.play.enter_mode("look", (int(pt[0]), int(pt[1])))
                self.play.cam.focus(self.play.game, int(pt[0]), int(pt[1]))
                self.play.view_center = (int(pt[0]) + 0.5, int(pt[1]) + 0.5)
                self.play._cam_locked = True
            else:
                self.play.game.msg("That order has no specific point on this ground.", "info")
        elif key.sym in (E.KeySym.RETURN, E.KeySym.KP_ENTER) and self.orders:
            o = self.orders[self.sel % len(self.orders)]
            accepted = focus(self.play.game, o["key"])
            self.play.game.msg(f"You'll see to it: {o['text']}" if accepted else
                               "That order is deferred. Your higher orders still govern the arrow and Enter.", "info")
            self.play.game.update_orders(force=True)
            self.app.pop()

    def on_click(self, tx, ty, b):
        if ty >= 5 and tx < self.LEFT:
            k = self.scroll + (ty - 5) // 2
            if 0 <= k < len(self.orders):
                self.sel = k
                return
        self.app.pop()


class HelpState:
    """How to play: the sections down the left, the keys (bold, on keycaps) and what they do on the right.
    Opened from play it starts at "Right now" - the keys for where you are this moment.  / searches everything."""
    LEFT = 24                    # the section list
    KEYW = 21                    # the keycap column

    def __init__(self, app, section=None, play=None):
        from .helpdata import SECTIONS
        self.app = app
        self.play = play
        now = None
        if play is not None:
            try:
                now = play.help_now()
            except Exception:
                now = None
        self.sections = ([("Right now", now)] if now else []) + list(SECTIONS)
        self.sel = 0
        if section:
            want = section.lower()
            alias = {"aboard": "aboard ship", "chart": "chart & cockpit", "looking": "looking around",
                     "kit": "your kit", "information": "looking around", "the chart": "chart & cockpit"}
            want = alias.get(want, want)
            for i, (t, _r) in enumerate(self.sections):
                if t.lower().startswith(want):
                    self.sel = i
                    break
        self.scroll = 0
        self.query = ""
        self.typing = False
        self._lines = []
        self._list_rows = {}

    # ---------------------------------------------------------------- what's on the right
    def _rows(self):
        from .helpdata import search
        if self.query.strip():
            now = self.sections[0][1] if self.sections and self.sections[0][0] == "Right now" else None
            return search(self.query, now) or [("t", f"Nothing mentions '{self.query}'.")]
        return self.sections[self.sel][1]

    @staticmethod
    def _merged(rows):
        from .helpdata import merged
        return merged(rows)

    def _inline(self, x, text, fg):
        """A line with {key} marks in it: the keys in bold, the rest plain."""
        import re
        from .fonts import bold
        segs = []
        pos = 0
        cx = x
        for mt in re.finditer(r"\{([^}]*)\}", text):
            if mt.start() > pos:
                seg = text[pos:mt.start()]
                segs.append((cx, seg, fg, None))
                cx += len(seg)
            from . import keybinds
            k = keybinds.label(self.app.settings, mt.group(1))
            segs.append((cx, bold(k), (255, 232, 150), None))
            cx += len(k)
            pos = mt.end()
        if pos < len(text):
            segs.append((cx, text[pos:], fg, None))
        return segs

    @staticmethod
    def _wrap(text, width):
        """Word-wrap, keeping a {key} mark (even {move keys}) whole and counting it as the key alone."""
        import re
        words = re.findall(r"\{[^}]*\}\S*|\S+", text)
        lines, cur, n = [], [], 0
        for w_ in words:
            wl = len(w_.replace("{", "").replace("}", ""))
            if cur and n + 1 + wl > width:
                lines.append(" ".join(cur))
                cur, n = [], 0
            cur.append(w_)
            n += wl + (1 if len(cur) > 1 else 0)
        if cur:
            lines.append(" ".join(cur))
        return lines or [""]

    def _layout(self, width):
        """The rows as screen lines: each a list of (x, text, fg, bg)."""
        from .fonts import bold
        out = []
        kw = self.KEYW
        dw = max(20, width - kw - 1)
        cap_fg, cap_bg = (255, 232, 150), (58, 60, 74)
        prev = None
        for r in self._merged(self._rows()):
            kind = r[0]
            if kind == "h":
                if out:
                    out.append([])
                out.append([(0, bold(r[1].upper()), UI_HI, None)])
                prev = kind
                continue
            if prev is not None and (kind == "t") != (prev == "t") and prev != "h" and out and out[-1]:
                out.append([])                        # a breath between a list of keys and a paragraph
            prev = kind
            if kind == "t":
                for ln in self._wrap(r[1], width):
                    out.append(self._inline(0, ln, (190, 185, 165)))
                continue
            if kind == "l":
                desc = self._wrap(r[2], dw)
                for i, d in enumerate(desc):
                    segs = [(0, bold(r[1]), (205, 200, 170), None)] if i == 0 else []
                    out.append(segs + self._inline(kw + 1, d, UI_TEXT))
                continue
            keys = [k for k in r[1].split("|") if k] if r[1] else []
            if keys and hasattr(self.app, "settings"):
                from . import keybinds
                keys = [keybinds.label(self.app.settings, k) if len(k) == 1 else k for k in keys]
            desc = self._wrap(r[2], dw)
            # keycaps, wrapping inside their column
            cap_lines = [[]]
            x = 0
            for k in keys:
                w = len(k) + 2
                if x and x + w > kw:
                    cap_lines.append([])
                    x = 0
                cap_lines[-1].append((x, bold(f" {k} "), cap_fg, cap_bg))
                x += w + 1
            n = max(len(cap_lines), len(desc))
            for i in range(n):
                segs = list(cap_lines[i]) if i < len(cap_lines) else []
                if i < len(desc):
                    segs += self._inline(kw + 1, desc[i], UI_TEXT)
                out.append(segs)
        return out

    # ---------------------------------------------------------------- drawing
    def render(self, con):
        from .fonts import bold
        con.clear()
        x0, y0 = 1, 0
        w, h = SCREEN_W - 2, SCREEN_H
        con.draw_frame(x0, y0, w, h, clear=True, fg=UI_FRAME, bg=UI_BG)
        con.print(x0 + 2, y0, f" {bold('HOW TO PLAY')} ", fg=UI_HI, bg=UI_BG)
        # the search box
        sb = f" / search: {self.query}{'_' if self.typing else ''} " if (self.typing or self.query) else \
            " / to search every key "
        con.print(x0 + w - len(sb) - 2, y0, sb, fg=(255, 232, 150) if self.typing or self.query else UI_DIM,
                  bg=(40, 42, 52) if self.typing else UI_BG)
        # sections
        lx, ly = x0 + 2, y0 + 2
        self._list_rows = {}
        for i, (t, _r) in enumerate(self.sections):
            y = ly + i
            if y >= y0 + h - 4:
                break
            on = i == self.sel and not self.query.strip()
            label = f"{'►' if on else ' '} {t}"
            con.print(lx, y, label.ljust(self.LEFT - 2), fg=(255, 240, 190) if on else
                      ((170, 210, 160) if t == "Right now" else UI_TEXT), bg=(52, 50, 38) if on else UI_BG)
            self._list_rows[y] = i
        foot = ["↑↓  section", "PgUp PgDn  scroll", "/  search", "Esc  close"]
        for j, f_ in enumerate(foot):
            con.print(lx, y0 + h - 2 - len(foot) + j, f_, fg=UI_DIM, bg=UI_BG)
        for y in range(y0 + 1, y0 + h - 1):
            con.print(x0 + self.LEFT + 1, y, "│", fg=UI_FRAME, bg=UI_BG)
        # the section
        rx = x0 + self.LEFT + 3
        rw = w - self.LEFT - 6
        title = f"Search: {self.query}" if self.query.strip() else self.sections[self.sel][0]
        con.print(rx, y0 + 2, bold(title.upper()), fg=UI_HI, bg=UI_BG)
        lines = self._layout(rw)
        self._lines = lines
        top = y0 + 4
        rows = h - 6
        self.scroll = max(0, min(self.scroll, max(0, len(lines) - rows)))
        for i, segs in enumerate(lines[self.scroll:self.scroll + rows]):
            for dx, text, fg, bg in segs:
                con.print(rx + dx, top + i, text, fg=fg, bg=bg if bg is not None else UI_BG)
        if self.scroll > 0:
            con.print(rx + rw - 8, y0 + 3, "▲ more", fg=UI_DIM, bg=UI_BG)
        if self.scroll + rows < len(lines):
            con.print(rx + rw - 8, y0 + h - 2, "▼ more", fg=UI_DIM, bg=UI_BG)

    # ---------------------------------------------------------------- keys and the mouse
    def _page(self):
        return max(1, SCREEN_H - 8)

    def on_key(self, key):
        n = len(self.sections)
        if self.typing:
            if key.sym == E.KeySym.ESCAPE:
                self.typing = False
                self.query = ""
            elif key.sym in (E.KeySym.RETURN, E.KeySym.KP_ENTER):
                self.typing = False
            elif key.sym == E.KeySym.BACKSPACE:
                self.query = self.query[:-1]
            elif key.sym == E.KeySym.SPACE:
                self.query += " "
            elif key.char and key.char.isprintable():
                self.query += key.char
            self.scroll = 0
            return
        c = key.char
        if key.sym == E.KeySym.ESCAPE or c in ("q", "?") or key.sym == E.KeySym.F1:
            if self.query and key.sym == E.KeySym.ESCAPE:
                self.query = ""
                return
            self.app.pop()
            return
        if c == "/":
            self.typing = True
            self.query = ""
            return
        if key.sym in (E.KeySym.UP, E.KeySym.KP_8):
            self.sel = (self.sel - 1) % n
            self.scroll = 0
            self.query = ""
        elif key.sym in (E.KeySym.DOWN, E.KeySym.KP_2):
            self.sel = (self.sel + 1) % n
            self.scroll = 0
            self.query = ""
        elif key.sym == E.KeySym.TAB:
            self.sel = (self.sel + (-1 if getattr(key, "shift", False) else 1)) % n
            self.scroll = 0
            self.query = ""
        elif key.sym in (E.KeySym.PAGEDOWN, E.KeySym.KP_3):
            self.scroll += self._page()
        elif key.sym in (E.KeySym.PAGEUP, E.KeySym.KP_9):
            self.scroll = max(0, self.scroll - self._page())
        elif key.sym == E.KeySym.HOME:
            self.sel, self.scroll = 0, 0
        elif key.sym == E.KeySym.END:
            self.sel, self.scroll = n - 1, 0
        elif c and c.isalpha():
            # a letter: the next section beginning with it
            for k in range(1, n + 1):
                j = (self.sel + k) % n
                if self.sections[j][0].lower().startswith(c.lower()):
                    self.sel, self.scroll, self.query = j, 0, ""
                    break

    def on_wheel(self, dy, *a, **kw):
        self.scroll = max(0, self.scroll - dy * 3)

    def on_click(self, tx, ty, b):
        if tx < 1 + self.LEFT and ty in self._list_rows:
            self.sel = self._list_rows[ty]
            self.scroll = 0
            self.query = ""
        elif b == 3:
            self.app.pop()


class MemorialState:
    """The roll of the fallen: every name the player has lost, newest first, with the battle and the man."""

    def __init__(self, app):
        from .game import SAVE_DIR
        self.app = app
        self.scroll = 0
        self.records = []
        path = os.path.join(SAVE_DIR, "memorial.txt")
        try:
            with open(path, encoding="utf-8") as f:
                raw = f.read()
        except OSError:
            raw = ""
        for block in raw.split("=" * 70):
            rows = [r.strip() for r in block.splitlines() if r.strip()]
            if not rows:
                continue
            name = rows[0]
            where = next((r for r in rows[1:] if ":" in r), "")
            rest = next((r for r in rows[1:] if r.startswith("Role:")), "")
            self.records.append((name, where, rest))
        self.records.reverse()

    def render(self, con):
        con.clear()
        out = []
        if not self.records:
            out = [("No names yet. The roll is kept in the orderly room.", UI_DIM),
                   ("", None),
                   ("You will add some. Nobody gets out of this one.", (170, 170, 150))]
        else:
            out.append((f"{len(self.records)} name{'s' if len(self.records) != 1 else ''} on the roll.", UI_HI))
            out.append(("", None))
            for name, where, rest in self.records:
                out.append((" " + name, (230, 215, 175)))
                if where:
                    out.append(("   " + where, (170, 160, 130)))
                if rest:
                    for line in textwrap.wrap("   " + rest, SCREEN_W - 12):
                        out.append((line, UI_DIM))
                out.append(("   ─", (90, 85, 70)))
        self.scroll = min(self.scroll, max(0, len(out) - (SCREEN_H - 6)))
        vis = out[self.scroll:self.scroll + SCREEN_H - 6]
        draw_center_box(con, "THE ROLL OF THE FALLEN", vis, width=SCREEN_W - 6, footer="Esc close  ↑↓ scroll", top=1)

    def on_key(self, key):
        if key.sym in (E.KeySym.ESCAPE, E.KeySym.RETURN, E.KeySym.KP_ENTER) or key.char == "q":
            self.app.pop()
        elif key.sym in (E.KeySym.DOWN, E.KeySym.KP_2):
            self.scroll += 1
        elif key.sym in (E.KeySym.UP, E.KeySym.KP_8):
            self.scroll = max(0, self.scroll - 1)
        elif key.sym == E.KeySym.PAGEDOWN:
            self.scroll += 20
        elif key.sym == E.KeySym.PAGEUP:
            self.scroll = max(0, self.scroll - 20)

    def on_wheel(self, dy):
        self.scroll = max(0, self.scroll - dy)

    def on_click(self, tx, ty, b):
        self.app.pop()


class LogState(TextState):
    def __init__(self, app, game):
        from .constants import MSG_COLORS
        lines = []
        self.entries = []
        self.cats = []                              # (the kind of news on each line's first row, for its sign)
        for m in list(game.messages):
            t = m.text + (f" (x{m.count})" if m.count > 1 else "")
            self.entries.append((t, MSG_COLORS.get(m.cat, UI_TEXT)))
            for k, w in enumerate(textwrap.wrap(t, SCREEN_W - 15)):
                lines.append(("   " + w, MSG_COLORS.get(m.cat, UI_TEXT)))
                self.cats.append(m.cat if k == 0 else None)
        super().__init__(app, "What happened", lines)
        self.scroll = max(0, len(lines) - (SCREEN_H - 6))

    def matching_lines(self):
        if not self.search.query:
            return self.lines
        return [("   " + line, color) for text, color in self.entries if self.search.matches(text)
                for line in textwrap.wrap(text, SCREEN_W - 15)]

    def render(self, con):
        super().render(con)
        from . import icons
        if not icons.on() or self.search.query:
            return
        for i, cat in enumerate(self.cats[self.scroll:self.scroll + SCREEN_H - 6]):
            if cat is not None and cat not in ("info", "system"):
                icons.pic(5, 3 + i, 2, 1, f"log:x|{cat}")


class ManualState(TextState):
    """The field manual, only the pages earned so far."""

    def __init__(self, app, game):
        from . import manual
        lines = []
        for key in manual.unlocked(game):
            p = manual.PAGES[key]
            lines.append((p["title"].upper(), (230, 215, 170)))
            for row in p["art"]:
                lines.append(("   " + row, (150, 160, 130)))
            for row in p["lines"]:
                for w in textwrap.wrap(row, SCREEN_W - 15):
                    lines.append(("   " + w, UI_TEXT))
            lines.append((f"   DO: {p['do']}    DON'T: {p['dont']}", (190, 210, 170)))
            lines.append(("", None))
        super().__init__(app, "Field manual", lines)


class DiaryState(TextState):
    """The pocket book: the run, as it happened, in the player's own hand."""

    def __init__(self, app, game):
        lines = []
        for e in game.__dict__.get("diary", []):
            lines.append((f"{e['stamp']}  {e['where']}", (180, 165, 135)))
            for w in textwrap.wrap(e["text"], SCREEN_W - 15):
                lines.append(("   " + w, (215, 208, 185) if e["kind"] != "death" else (235, 180, 150)))
            lines.append(("", None))
        if not lines:
            lines = [("Nothing yet. Get through something worth writing down.", UI_DIM)]
        super().__init__(app, "The diary", lines)
        self.scroll = max(0, len(lines) - (SCREEN_H - 6))


def chain_text(game, a):
    """A soldier's chain of command, squad to head of state, as you know it."""
    from .hierarchy import Hierarchy
    h = game.__dict__.get("hierarchy")
    if h is None:
        h = game.hierarchy = Hierarchy()
    out = []
    for post, who in h.chain_lines(game, a):
        col = (240, 220, 140) if who == "you" else UI_DIM if who in ("commander unknown", "no leader",
                                                                     "no commander") else UI_TEXT
        out.append((f"  {post:<52} {who}", col))
    return out


class ChainState(TextState):
    def __init__(self, app, game, a):
        mine = a.side == game.player.side
        lines = [(f"{a.rank_full} {a.name}", UI_HI), (a.unit or "", UI_DIM), ("", None)]
        lines += chain_text(game, a)
        if not mine:
            lines += [("", None), ("What intelligence knows of their commanders. Bring in papers and prisoners.",
                                   UI_DIM)]
        super().__init__(app, "Chain of command", lines)


class StatusState:
    """Yourself, in detail: the body part by part, blood, pain, heat and cold, breath, load and nerves -
    and (Tab) your service record."""

    DOLL = ["    .-.    ", "   ( H )   ", "    '-'    ", "  .-TTT-.  ", " L| TTT |R ", " L| TTT |R ",
            "  '-TTT-'  ", "   l| |r   ", "   l| |r   ", "   l| |r   "]

    def __init__(self, app, game):
        self.app = app
        self.game = game
        self.page = 0
        self.record = CharState(app, game)

    @property
    def search(self):
        return self.record.search

    @property
    def PAGES(self):
        from .agents import cover
        return ("health", "skills", "record") + (("cover",) if cover(self.game) else ())

    def render(self, con):
        name = self.PAGES[self.page % len(self.PAGES)]
        if name == "record":
            self.record.render(con)
            if not (self.search.typing or self.search.query or self.record.scroll):
                from . import icons, looks
                icons.pic(SCREEN_W - 13, 3, 7, 5, looks.portrait(self.game, self.game.player, "own"))
            if not (self.search.typing or self.search.query):
                con.print(2, SCREEN_H - 2, "Tab: next page   Shift+Tab: back   / search record   Esc: close", fg=UI_DIM)
            return
        if name == "skills":
            return self._render_skills(con)
        if name == "cover":
            return self._render_cover(con)
        con.clear()
        g = self.game
        p = g.player
        b = p.body
        nums = self.app.show_numbers
        from .body import BLOOD_MAX, PART_NAME, PARTS
        con.print(2, 1, f"{p.rank_full} {p.name}", fg=UI_HI)
        con.print(2, 2, "HEALTH   (Tab: skills, then service record)", fg=UI_DIM)
        # the body, part by part
        y = 4
        con.print(2, y, "The body", fg=UI_HI)
        y += 1
        partcol = {}
        for part in PARTS:
            word, col = b.part_status(part)
            partcol[part] = col
            r = max(0.0, b.hp[part] / b.max[part])
            bar = "█" * int(round(r * 12)) + "·" * (12 - int(round(r * 12)))
            bleed = b.part_bleeding(part)
            con.print(4, y, f"{PART_NAME[part]:<10}", fg=UI_TEXT)
            con.print(15, y, bar, fg=col)
            con.print(28, y, word + (f" ({b.hp[part]}/{b.max[part]})" if nums else ""), fg=col)
            if bleed:
                con.print(50, y, bleed, fg=(255, 80, 80) if "bleed" in bleed or "gush" in bleed else (200, 190, 150))
            y += 1
        # the doll, coloured
        from . import icons
        if icons.on():
            bits = []
            for part in PARTS:
                bl = b.part_bleeding(part)
                code = {"bleeding": "b1", "bleeding badly": "b2", "gushing blood": "b3", "bandaged": "B",
                        "tourniquet": "T"}.get(bl, "")
                nw = sum(1 for wd in b.wounds if wd.part == part)
                bits.append(f"{part}:{icons.hexcol(partcol[part])}:{code}:{nw}")
            icons.pic(64, 3, 14, 20, "doll|" + ",".join(bits))
            from . import looks
            icons.pic(67, 24, 9, 7, looks.portrait(g, p, "own"))  # (and your face: what the others see)
        else:
            keymap = {"H": "head", "T": "torso", "L": "l_arm", "R": "r_arm", "l": "l_leg", "r": "r_leg"}
            for i, row in enumerate(self.DOLL):
                for j, ch in enumerate(row):
                    if ch in keymap:
                        con.print(66 + j, 4 + i, "█", fg=partcol[keymap[ch]])
                    elif ch != " ":
                        con.print(66 + j, 4 + i, ch, fg=(120, 120, 110))
        y += 1
        wounds = [w for w in b.wounds]
        con.print(2, y, f"Wounds ({len(wounds)})" if wounds else "No open wounds.", fg=UI_HI if wounds else UI_DIM)
        y += 1
        shock = b.__dict__.get("shock", 0.0)
        if shock > 5:
            con.print(4, y, "In shock" + (" - going grey" if shock > 100 else " - cold and shaking" if shock > 60
                                          else " - a little") + (f" ({int(shock)})" if nums else ""),
                      fg=(190, 205, 230))
            y += 1
        for w in wounds[:7]:
            state = "tourniquet on" if w.tourniquet else "dressed" if w.bandaged else \
                ("arterial, spurting" if w.arterial else "bleeding hard" if w.bleed >= 3 else
                 "bleeding" if w.bleed > 0.2 else "oozing")
            if w.fracture:
                state += ", bone broken" if not b.splinted_at(w.part) else ", splinted"
            if getattr(w, "infection", 0) > 40:
                state += ", infected" if getattr(w, "infection", 0) < 75 else ", suppurating"
            if getattr(w, "necrosis", False):
                state += ", blackening"
            con.print(4, y, f"{w.kind} wound, {PART_NAME.get(w.part, w.part)}: {state}"
                      + (f" ({w.bleed:.1f} ml/s)" if nums and not (w.bandaged or w.tourniquet) else ""),
                      fg=(240, 120, 100) if "bleed" in state or "arterial" in state else
                      (230, 170, 100) if "infect" in state else UI_TEXT)
            y += 1
        from . import medical as MED
        con.print(4, y, f"Triage: {MED.TRIAGE[MED.triage(b)]}.", fg=UI_DIM)
        y += 1
        from .medical import needs_surgery
        try:
            if needs_surgery(b):
                con.print(4, y, "You need a surgeon.", fg=(240, 150, 90))
                y += 1
        except Exception:
            pass
        y += 1
        # blood, pain, drugs
        frac = b.blood / BLOOD_MAX
        bw = "full" if frac > 0.92 else "lost some blood" if frac > 0.8 else "lost a lot of blood" if frac > 0.66 else \
            "bled nearly white" if frac > 0.55 else "dying of blood loss"
        con.print(2, y, "Blood: " + bw + (f" ({int(b.blood)} ml)" if nums else ""),
                  fg=(150, 210, 150) if frac > 0.9 else (240, 170, 90) if frac > 0.7 else (255, 80, 70))
        y += 1
        pain = b.effective_pain()
        pw = "none" if pain < 5 else "aching" if pain < 20 else "hurting" if pain < 50 else "terrible" if pain < 100 \
            else "blinding"
        con.print(2, y, f"Pain: {pw}" + (f" ({int(pain)})" if nums else "")
                  + ("   morphine in you" if b.morphine > 0.5 else "") + ("   drunk" if b.alcohol > 1.5 else
                                                                         "   a drink in you" if b.alcohol > 0.4 else ""),
                  fg=(150, 210, 150) if pain < 20 else (240, 170, 90) if pain < 90 else (255, 80, 70))
        y += 1
        extras = []
        if b.deaf > 0:
            extras.append("deafened - ears ringing")
        if b.stunned > 0:
            extras.append("stunned")
        if b.unconscious > 0:
            extras.append("drifting in and out")
        if extras:
            con.print(2, y, ", ".join(extras), fg=(230, 180, 100))
            y += 1
        # right column: heat, breath, load, nerves
        x = 84
        yy = 4
        from . import thermal
        tw, tc = thermal.words(p)
        icons.pic(x - 3, yy, 2, 1, "sense:x|" + ("cold" if "old" in tw or "reez" in tw or "hiver" in tw else
                                                  "hot" if "ot" in tw or "eat" in tw else "mild"))
        con.print(x, yy, "Heat and cold", fg=UI_HI)
        yy += 1
        con.print(x + 2, yy, tw + (f" ({getattr(b, 'temp', 37.0):.1f}°C core)" if nums else ""), fg=tc)
        yy += 1
        air = thermal.ambient(g)
        feel = thermal.feels_like(g, p)
        aw = "bitter" if air < -15 else "freezing" if air < 0 else "cold" if air < 8 else "cool" if air < 15 else \
            "mild" if air < 24 else "warm" if air < 30 else "hot" if air < 37 else "scorching"
        con.print(x + 2, yy, f"The air: {aw}" + (f" ({int(air)}°C, feels {int(feel)}°C where you are)" if nums else ""),
                  fg=UI_TEXT)
        yy += 1
        wet = getattr(b, "wet", 0.0)
        con.print(x + 2, yy, "Soaked through" if wet > 70 else "Wet" if wet > 30 else "Damp" if wet > 5 else "Dry",
                  fg=(150, 190, 240) if wet > 30 else UI_TEXT)
        yy += 1
        ins = thermal.insulation(p)
        con.print(x + 2, yy, "Clothes: " + ("thin" if ins < 1.2 else "a uniform" if ins < 1.8 else "warm" if ins < 3
                                            else "very warm") + (f" ({ins:.1f})" if nums else ""), fg=UI_TEXT)
        yy += 1
        if getattr(b, "frost", 0) > 20:
            con.print(x + 2, yy, "Frostbite: " + ("numb fingers and toes" if b.frost < 60 else "black toes"),
                      fg=(170, 190, 255))
            yy += 1
        yy += 1
        icons.pic(x - 3, yy, 2, 1, "sense:x|breath")
        con.print(x, yy, "Breath and legs", fg=UI_HI)
        yy += 1
        st = getattr(p, "stamina", 100.0)
        bw2 = p.breath_word() or "Breathing easily"
        con.print(x + 2, yy, bw2 + (f" ({int(st)})" if nums else ""), fg=UI_TEXT if st > 40 else (240, 170, 90))
        yy += 1
        spd = p.speed(g.turn)
        con.print(x + 2, yy, f"Speed {spd}", fg=UI_TEXT)
        yy += 1
        for label, v in (("wounds", b.speed_mult()), ("load", p.encumbrance(g.turn)),
                         ("breath", 0.6 + 0.4 * min(1.0, st / 30.0)), ("cold/heat", thermal.speed_mult(p))):
            if v < 0.99:
                con.print(x + 4, yy, f"- {label}: x{v:.2f}", fg=UI_DIM)
                yy += 1
        yy += 1
        icons.pic(x - 3, yy, 2, 1, "sense:x|load")
        con.print(x, yy, "Load", fg=UI_HI)
        yy += 1
        wkg = p.carried_weight()
        from . import physique
        cap = physique.carry(p)                       # (what this body bears before it tells: its legs, its frame)
        con.print(x + 2, yy, f"{wkg:.1f} kg carried" + ("  - too much" if wkg > cap else ""),
                  fg=(240, 170, 90) if wkg > cap else UI_TEXT)
        yy += 1
        con.print(x + 2, yy, physique.describe(p)[:SCREEN_W - x - 3], fg=UI_DIM)
        yy += 1
        con.print(x + 2, yy, f"{cap:.0f} kg before it slows you", fg=UI_DIM)
        yy += 2
        icons.pic(x - 3, yy, 2, 1, "sense:x|nerves")
        con.print(x, yy, "Nerves", fg=UI_HI)
        yy += 1
        mw = "steady" if p.morale > 70 else "holding" if p.morale > 45 else "shaken" if p.morale > 25 else "at breaking point"
        con.print(x + 2, yy, f"Morale: {mw}" + (f" ({int(p.morale)})" if nums else ""), fg=UI_TEXT)
        yy += 1
        sw = "none" if p.suppression < 10 else "under fire" if p.suppression < 40 else "heavy fire" if p.suppression < 70 \
            else "pinned"
        con.print(x + 2, yy, f"Suppression: {sw}", fg=UI_TEXT)
        yy += 1
        from .spawn import TRAITS
        if p.traits:
            yy += 1
            con.print(x, yy, "Traits: " + ", ".join(TRAITS.get(t, t) for t in sorted(p.traits))[:SCREEN_W - x - 10],
                      fg=UI_DIM)
        feel_lines = b.feel()
        yy = max(y, yy) + 2
        for t, col in feel_lines[:3]:
            con.print(2, yy, t, fg=col)
            yy += 1
        con.print(2, SCREEN_H - 2, "Tab: skills   / search record   Esc: close" +
                  ("" if nums else "   (numbers can be turned on in Options)"), fg=UI_DIM)

    def _render_skills(self, con):
        """What you can do: each skill in words (and a bar), what your training guaranteed, your traits."""
        from .fonts import bold
        from .skills import ROLE_SKILLS, SKILLS, UNIT_SKILLS, level, word
        from .spawn import TRAITS
        con.clear()
        g = self.game
        p = g.player
        nums = self.app.show_numbers
        con.print(2, 1, f"{p.rank_full} {p.name}", fg=UI_HI)
        con.print(2, 2, "SKILLS   (Tab: service record   Shift+Tab: health)", fg=UI_DIM)
        drilled = set(ROLE_SKILLS.get(p.role, {})) | set(UNIT_SKILLS.get(p.__dict__.get("unit_type") or "", {}))
        y = 4
        for k, (name, desc) in SKILLS.items():
            v = level(p, k)
            n = int(round(v))
            col = (140, 140, 130) if v < 2.5 else UI_TEXT if v < 5.5 else (190, 220, 150) if v < 7.5 else (255, 225, 130)
            con.print(4, y, bold(name), fg=col)
            con.print(28, y, "█" * n + "·" * (10 - n), fg=col)
            con.print(40, y, word(v) + (f" ({v:.1f})" if nums else ""), fg=col)
            if k in drilled:
                con.print(58, y, "drilled in training", fg=(170, 200, 150))
            from .skills import moved as _moved
            mv = _moved(p, k, g.turn)
            if mv:                                # (what the war has taught him lately, and what did it)
                con.print(58 if k not in drilled else 79, y, f"↑ lately: {mv[1]}", fg=(255, 225, 130))
            con.print(6, y + 1, desc, fg=UI_DIM)
            y += 3
        traits = [TRAITS.get(t, t) for t in sorted(p.traits)]
        con.print(2, y, "Traits: " + (", ".join(traits) if traits else "none to speak of"), fg=UI_TEXT)
        con.print(2, y + 1, "Skills come on slowly with use: shooting at real targets, creeping past the enemy, "
                            "closing wounds, laying the guns...", fg=UI_DIM)
        con.print(2, SCREEN_H - 2, "Tab: service record   Shift+Tab: health   Esc: close", fg=UI_DIM)

    def _render_cover(self, con):
        """An agent's page: the career, the circuit, the legend and its papers, the mission."""
        from .agents import cover_lines
        import textwrap
        con.clear()
        p = self.game.player
        con.print(2, 1, f"{p.rank_full} {p.name}", fg=UI_HI)
        con.print(2, 2, "COVER   (Tab: health   Shift+Tab: service record)", fg=UI_DIM)
        y = 4
        for i, line in enumerate(cover_lines(self.game)):
            for w in textwrap.wrap(line, SCREEN_W - 8):
                con.print(4, y, w, fg=UI_TEXT if i else UI_HI)
                y += 1
            y += 1
        con.print(2, SCREEN_H - 2, "Tab: health   Shift+Tab: service record   Esc: close", fg=UI_DIM)

    def on_key(self, key):
        if self.search.typing or key.sym == E.KeySym.ESCAPE and self.search.query:
            return self.record.on_key(key)
        if key.char == "/":
            self.page = self.PAGES.index("record")
            return self.record.on_key(key)
        if key.sym == E.KeySym.TAB or key.sym in (E.KeySym.LEFT, E.KeySym.RIGHT):
            back = getattr(key, "shift", False) or key.sym == E.KeySym.LEFT
            self.page = (self.page + (-1 if back else 1)) % len(self.PAGES)
        elif self.PAGES[self.page % len(self.PAGES)] == "record" and key.sym not in (E.KeySym.ESCAPE,) and \
                key.char not in ("@", "q"):
            self.record.on_key(key)
        elif key.sym == E.KeySym.ESCAPE or key.char in ("@", "q"):
            self.app.pop()

    def on_wheel(self, dy):
        if self.PAGES[self.page % len(self.PAGES)] == "record" and hasattr(self.record, "on_wheel"):
            self.record.on_wheel(dy)


class CharState(TextState):
    def __init__(self, app, game):
        from .spawn import TRAITS
        p = game.player
        n = NATIONS[p.nation]
        cmd = game.command
        lines = [(f"{p.rank_full} {p.name}", UI_HI),
                 (f"{n['adj']} {n['army']}", UI_TEXT),
                 (p.unit, UI_DIM),
                 (f"{p.role_name}", UI_TEXT),
                 ("", None)]
        if cmd.billet is not None or cmd.billet_squad is not None:
            lines.append((f"Command: {cmd.billet_title(game)}", (220, 200, 140)))
            lines.append((f"  {len(cmd.chain_squads(game))} units answer to you on this field.", UI_DIM))
        if cmd.medals:
            lines.append(("Decorations: " + ", ".join(cmd.medals), (240, 210, 110)))
            from .awards import records
            for award in records(cmd, p.nation):
                lines.append((f"  {award['name']}: {award['why']}.", (200, 199, 166)))
        for entry in (cmd.__dict__.get("record") or [])[-8:]:
            lines.append(("  " + entry, (220, 190, 150) if "report" in entry or "penal" in entry else (190, 210, 160)))
        if cmd.promotions:
            from .data.ranks import rank_title
            history = cmd.__dict__.get('personnel', {}).get('rank_history', [])
            if history:
                lines.append(("Promotions: " + "; ".join(f"{r['title']} ({r['at']})" for r in history), UI_TEXT))
            else:
                lines.append(("Promotions: " + "; ".join(f"{rank_title(p.nation, gr, False, p.service)} ({when})"
                                                         for when, gr in cmd.promotions), UI_TEXT))
        from .recognition import status
        lines.append((status(game), UI_DIM))
        from .debrief import requests
        from .recognition import state as personnel_state
        personnel = personnel_state(game)
        lines.append((f"Support allocations: {requests(game)}. Q: promotion and support choices.", UI_TEXT))
        if personnel.get("career_post"):
            lines.append(("Appointment: " + personnel["career_post"], UI_DIM))
        duty = getattr(game, "duty", None)
        if duty is not None:
            from .duty import standing_word
            lines.append((standing_word(duty.rep), (200, 190, 150)))
            bits = []
            gd = duty.good
            if gd.get("patched"):
                bits.append(f"patched up {gd['patched']} comrades")
            if gd.get("rescue"):
                bits.append(f"carried {gd['rescue']} out")
            if gd.get("prisoner"):
                bits.append(f"took {gd['prisoner']} prisoners ({gd.get('delivered', 0)} brought in)")
            if duty.done:
                bits.append(f"{duty.done} orders carried out")
            if duty.failed:
                bits.append(f"{duty.failed} ignored")
            if bits:
                lines.append(("You have " + ", ".join(bits) + ".", UI_DIM))
            if duty.murders or duty.pow_shot:
                lines.append((f"Witnessed friendly killings on report: {duty.murders}; prisoners shot: {duty.pow_shot}.",
                              (220, 90, 80)))
            if game.renegade or duty.arrest or duty.disgraced:
                from .conduct import status
                lines.append((status(game), (220, 190, 100)))
            civilian_killings = duty.__dict__.get('conduct', {}).get('civilian_killings', 0)
            if civilian_killings:
                lines.append((f'Witnessed civilian killings on report: {civilian_killings}.', (220, 90, 80)))
        lines.append(("", None))
        lines.append(("Your chain of command (as far as you know):", UI_HI))
        lines += chain_text(game, p)
        lines.append(("", None))
        lines += [("Traits: " + (", ".join(TRAITS[t] for t in sorted(p.traits)) or "none to speak of"), UI_TEXT),
                  ("", None),
                  (f"Kills: {p.kills}   Shots fired: {p.stats['shots']}   Hits: {p.stats['hits']}", UI_TEXT),
                  (f"Grenades thrown: {p.stats['grenades']}   Wounds dressed: {p.stats['bandaged']}", UI_TEXT),
                  (f"Distance covered: {int(p.stats['distance'] * 2.2)} yards", UI_TEXT),
                  (f"Time in action: {game.clock // 60} minutes", UI_TEXT),
                  ("", None),
                  ("Where you've been:", UI_HI)]
        lines += [(f"  {l}", UI_DIM) for l in game.sector_log[-10:]]
        super().__init__(app, "Yourself", lines)


def _bar(v, n=10):
    k = int(round(max(0.0, min(1.0, v)) * n))
    return "█" * k + "░" * (n - k) + f" {int(round(v * 100)):3d}%"


def _voice_engine_desc() -> str:
    from . import neural_voice as NV
    base = ("natural: Piper, a neural voice that runs on your own machine - it fetches one voice per language "
            "(60-80 MB each, into ~/.fogofwar/piper) the first time a battle needs it, and the system voice speaks "
            "until it's here, and for Japanese and Chinese.  system: macOS say or espeak - instant, robotic.")
    if not NV.available():
        base += "  (Piper isn't installed: pip install -r requirements-voices.txt - until then it's the system voice.)"
    return base


def _assets_note(kind) -> str:
    """Why the recorded sounds or the music can't be heard, if they can't."""
    try:
        import soundfile  # noqa: F401
    except Exception:
        return "  (soundfile isn't installed: pip install -r requirements.txt.)"
    if kind == "sounds":
        from .soundpack import packs
        return "" if packs() else "  (No recorded pack in assets/sounds: everything is synthesised.)"
    from .music import library
    return "" if library() else "  (No recordings in assets/music: there's no music to play.)"


_STARTED = __import__("time").time()


def _build() -> str:
    """The code's own version: the git commit it was started from (or 'unknown')."""
    try:
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        head = open(os.path.join(here, ".git", "HEAD")).read().strip()
        if head.startswith("ref:"):
            head = open(os.path.join(here, ".git", head.split()[1])).read().strip()
        return head[:8]
    except OSError:
        return "unknown"


class KeybindState:
    """Move a key.  Enter on a row, then press the key; Esc cancels.  A key already in use is swapped."""

    def __init__(self, app):
        self.app = app
        self.sel = 1
        self.waiting = None
        self.rows = {}
        from . import keybinds
        self.lines = []
        for g in keybinds.GROUPS:
            self.lines.append((None, keybinds.GROUP_NAME[g]))
            for a, (_d, lab, grp) in keybinds.BINDS.items():
                if grp == g:
                    self.lines.append((a, lab))

    def _act(self):
        return self.lines[self.sel][0]

    def _move(self, d):
        n = len(self.lines)
        for _ in range(n):
            self.sel = (self.sel + d) % n
            if self.lines[self.sel][0] is not None:
                return

    def on_key(self, key):
        from . import keybinds
        if self.waiting is not None:
            if key.sym == E.KeySym.ESCAPE:
                self.waiting = None
                return
            ch = key.char
            if ch:
                keybinds.bind(self.app.settings, self.waiting, ch)
                self.app.settings.save()
                self.waiting = None
            return
        if key.sym == E.KeySym.ESCAPE:
            self.app.pop()
        elif key.sym in (E.KeySym.UP, E.KeySym.KP_8):
            self._move(-1)
        elif key.sym in (E.KeySym.DOWN, E.KeySym.KP_2):
            self._move(1)
        elif key.char == "r":
            keybinds.reset(self.app.settings)
            self.app.settings.save()
        elif key.sym in (E.KeySym.RETURN, E.KeySym.KP_ENTER):
            if self._act() == "follow_me" or self._act() == "trace":
                self.waiting = None
            else:
                self.waiting = self._act()

    def render(self, con):
        from . import keybinds
        w, h = 62, min(SCREEN_H - 2, 24)
        x, y = (SCREEN_W - w) // 2, 2
        con.draw_frame(x, y, w, h, clear=True, fg=UI_FRAME, bg=UI_BG)
        con.print(x + 2, y, self.waiting and " Press a key... " or " Keys ", fg=UI_HI, bg=UI_BG)
        self.rows = {}
        top = max(0, min(self.sel - (h - 6) // 2, len(self.lines) - (h - 5)))
        yy = y + 2
        for i, (a, lab) in enumerate(self.lines[top:], start=top):
            if yy >= y + h - 4:
                break
            self.rows[yy] = i
            if a is None:
                con.print(x + 2, yy, lab.upper(), fg=(190, 170, 130), bg=UI_BG)
            else:
                k = keybinds.key_for(self.app.settings, a)
                col = (250, 240, 190) if i == self.sel else UI_TEXT
                if self.waiting == a:
                    con.print(x + 2, yy, "▸" + lab[:34], fg=(255, 240, 160), bg=(60, 52, 30))
                    con.print(x + w - 9, yy, "press...", fg=(255, 240, 160), bg=(60, 52, 30))
                else:
                    con.print(x + 2, yy, ("▸" if i == self.sel else " ") + lab[:34], fg=col, bg=UI_BG)
                    con.print(x + w - 8, yy, f"{k:^7}", fg=(20, 20, 15), bg=(215, 205, 165))
            yy += 1
        con.print(x + 2, y + h - 3, "Enter: rebind   r: defaults   Esc: back", fg=UI_DIM, bg=UI_BG)
        if self.waiting:
            con.print(x + 2, y + h - 2, "F8 and F9 are fixed function keys.", fg=UI_DIM, bg=UI_BG)

    def on_click(self, tx, ty, b):
        if ty in self.rows and self.lines[self.rows[ty]][0] is not None:
            self.sel = self.rows[ty]
            a = self._act()
            if a in ("follow_me", "trace"):
                self.waiting = None
            else:
                self.waiting = a


class ContentState(MenuState):
    """Installed content packs: see what there is, turn one off, read what broke."""

    def __init__(self, app):
        super().__init__(app, "CONTENT PACKS", [], self.choose, width=86,
                         subtitle="Off takes effect at the next start. A pack that will not parse is listed here "
                                  "with its error.")
        self._rebuild()

    def _rebuild(self):
        from . import packs
        off = packs.disabled()
        opts: list[tuple[str, str | None, str, tuple[int, int, int] | None]] = []
        for root in (packs.SHIPPED, packs.USER):
            try:
                files = sorted(root.glob("*.json"))
            except OSError:
                files = []
            for p in files:
                on = p.name not in off and p.stem not in off
                opts.append((f"[{'x' if on else ' '}] {p.name}" + ("  (yours)" if root is packs.USER else ""),
                             p.name, "", UI_HI if on else UI_DIM))
        if not opts:
            opts.append(("No packs installed.", None, "", None))
        for e in packs.ERRORS[:8]:
            opts.append((("error: " + e)[:80], None, "", (230, 140, 110)))
        opts.append(("Back", "__back__", "", None))
        self.options = opts
        self.sel = min(self.sel, len(opts) - 1)

    def choose(self, name):
        if name == "__back__":
            return self.app.pop()
        if name is None:
            return
        from . import packs
        off = packs.disabled()
        if name in off:
            off.remove(name)
        else:
            off.add(name)
        packs.set_disabled(off)
        self._rebuild()


class AudioSetupState(MenuState):
    """Sound pack, music and neural voice readiness check and quick setup."""

    def __init__(self, app):
        self.app = app
        self._note = ""
        super().__init__(app, "Sound & voice setup", [], self.choose, searchable=False)
        self._rebuild()

    def _summary_lines(self) -> list[tuple[str, tuple[int, int, int]]]:
        from . import music, neural_voice, soundpack
        packs = soundpack.packs()
        lib = music.library()
        st = self.app.settings
        out = [
            (f"Sound effects: {', '.join(packs)} (pack ready)" if packs
             else "Sound effects: synthesised (run tools/build_sounds.py to install recorded packs)",
             (175, 225, 165) if packs else (215, 195, 145)),
            (f"Period music: {len(lib)} track(s) installed" if lib
             else "Period music: none installed (place public-domain recordings in assets/music/music.json)",
             (175, 225, 165) if lib else UI_DIM),
        ]
        if neural_voice.available():
            core = ("en_US", "en_GB", "de_DE", "ru_RU")
            ready = [loc for loc in core if any(neural_voice.have(k) for k in neural_voice.MODELS.get(loc, ([], []))[0])]
            out.append((f"Neural voices (Piper): installed ({len(ready)}/{len(core)} core locales downloaded: "
                        + (", ".join(ready) if ready else "none yet") + ")",
                        (175, 225, 165) if ready else (225, 200, 140)))
        else:
            out.append(("Neural voices (Piper): not installed (pip install -r requirements-voices.txt); using OS speech",
                        (215, 195, 145)))
        out.append((f"Active: sound {'on' if st.get('sound', True) else 'off'} · pack {st.get('sound_pack', 'cinema')} · "
                    f"voice {st.get('voice_engine', 'neural')}", UI_DIM))
        if self._note:
            out.append((self._note, (235, 215, 150)))
        return out

    def _rebuild(self):
        from . import neural_voice
        st = self.app.settings
        opts = [
            ("Test sound & voice", "test", "Play a short sample through the active mixer and voice engine.", UI_HI),
            (f"Voice engine: {st.get('voice_engine', 'neural')}", "voice_engine",
             "Switch between Piper neural voices and the instant OS speech engine.", None),
            (f"Sound pack: {st.get('sound_pack', 'cinema')}", "sound_pack",
             "Switch between recorded packs (when installed) and all-synthesised sound.", None),
            ("Download core Piper voices (en_US, en_GB, de_DE, ru_RU)", "dl_voices",
             "Fetch the four main wartime voice models in the background (~250 MB total)."
             if neural_voice.available() else "Install piper-tts first: pip install -r requirements-voices.txt",
             (180, 220, 170) if neural_voice.available() else UI_DIM),
            ("Back", "__back__", "", None),
        ]
        self.options = opts
        self.sel = min(self.sel, len(opts) - 1)

    def render(self, con):
        super().render(con)
        y = 5
        for txt, col in self._summary_lines():
            con.print(6, y, txt[:SCREEN_W - 12], fg=col, bg=UI_BG)
            y += 1

    def choose(self, action):
        if action == "__back__":
            return self.app.pop()
        if action is None:
            return
        st = self.app.settings
        if action == "test":
            if self.app.audio is not None:
                try:
                    self.app.audio.ui("click")
                    self._note = "Played test click through active mixer."
                except Exception:
                    self._note = "Audio output unavailable in this environment."
            else:
                self._note = "Audio device not running (headless or disabled)."
        elif action == "voice_engine":
            st["voice_engine"] = "system" if st.get("voice_engine", "neural") == "neural" else "neural"
            st.save()
            self._note = f"Voice engine set to {st['voice_engine']}."
        elif action == "sound_pack":
            from . import soundpack
            avail = list(dict.fromkeys(["cinema", "warfilm"] + soundpack.packs() + ["synth"]))
            cur = st.get("sound_pack", "cinema")
            st["sound_pack"] = avail[(avail.index(cur) + 1) % len(avail)] if cur in avail else "warfilm"
            st.save()
            if self.app.audio is not None:
                try:
                    self.app.audio.set_pack(st["sound_pack"])
                except Exception:
                    pass
            self._note = f"Sound pack set to {st['sound_pack']}."
        elif action == "dl_voices":
            from . import neural_voice
            if not neural_voice.available():
                self._note = "Install Piper first: pip install -r requirements-voices.txt"
            else:
                try:
                    dl = getattr(self.app, "_voice_dl", None) or neural_voice.Downloader()
                    self.app._voice_dl = dl
                    for loc in ("en_US", "en_GB", "de_DE", "ru_RU"):
                        dl.want(loc)
                    self._note = "Queued core neural voices for background download."
                except Exception:
                    self._note = "Could not start background voice download."
        self._rebuild()


class OptionsState:
    """Every setting in one place, grouped, each with a word on what it does.  ←/→ change a value,
    Enter toggles or cycles it, Esc goes back."""

    def __init__(self, app, play=None):
        self.app = app
        self.play = play
        self.sel = 1
        self.rows = {}
        self.items = []
        self._build()

    # (label, key, kind, description, extra)
    def _spec(self):
        app = self.app
        sizes = ("standard", "large", "huge", "massive")
        adv: list[tuple[str, str | None, str, str, object]] = [("CONTENT", None, "head", "", None),
               ("Content packs...", "content", "action",
                "The packs installed here: theatres, items, vehicles, roles, missions, quotes and speech. Turning "
                "one off takes effect next start. The folder and the schema are in docs/PACKS.md.", None),
               ("ADVANCED", None, "head", "", None),
               ("Unlock experimental settings", "unlocked", "toggle",
                "Show every setting, including the simulation and save internals. These are real knobs, not "
                "guarantees: a large radius, a strange troop density, god mode or a hand-edited save can slow a "
                "machine to a crawl, starve a save, or break a run. Nothing here touches a run already in "
                "progress unless it says so. Turning this on asks once.", None)]
        if app.settings.get("unlocked"):
            adv += [
                ("Force density (new games)", "battlefield", "cycle",
                 "standard: normal force density; large: twice the troops per generation cell; huge: three times; "
                 "massive: five times, for a corps-sized field. Terrain cells grow with these settings. New game.",
                 sizes),
                ("Simulation radius (new games)", "reality_radius", "cycle",
                 "Full tactical simulation follows you in every direction. Every active tile and man costs CPU and "
                 "memory. 96 is a phone-sized window, 2000 a whole battlefield. The world continues beyond the "
                 "circle either way.", (96, 120, 180, 240, 360, 480, 640, 800, 1200, 1600, 2000)),
                ("Troop multiplier (new games)", "sim_scale", "cycle",
                 "An extra multiplier on the force density above, without changing the map size. 1 is the "
                 "battlefield's own density. Above 2 the spawning alone takes seconds.", (0.5, 1, 1.5, 2, 3, 5)),
                ("World margin kept ready (tiles)", "stream_margin", "cycle",
                 "How much of the world beyond the active radius is kept generated. More is smoother and heavier.",
                 (16, 32, 64, 96, 128, 192, 256)),
                ("Autosave interval (minutes)", "autosave_minutes", "cycle",
                 "0 turns autosave off. A short interval is safer and hitches more.", (0, 1, 2, 5, 10, 20, 30)),
                ("Save compression", "save_compression", "cycle",
                 "gzip level: 0 is the fastest write and the biggest file; 9 the smallest and slowest. A long war "
                 "is a large pickle.", (0, 1, 3, 6, 9)),
                ("Digging and building speed", "build_speed", "cycle",
                 "Multiplier on every field work, yours and the AI's. 1 is honest shovel work; 10 is a toy.",
                 (0.5, 1, 2, 4, 8, 20)),
                ("God mode", "god_mode", "toggle",
                 "Your soldier cannot die. Wounds, bleeding and suppression still happen. Death screens and the "
                 "memorial are skipped; succession is moot.", None),
                ("Reveal the ground", "reveal_map", "toggle",
                 "Mark all terrain explored as you go, without revealing enemy units. A development convenience; it "
                 "also hides how much the ground is meant to be learned.", None),
                ("Frame time", "show_fps", "toggle", "A small frame-time readout in the corner.", None),
                ("Message volume", "log_level", "cycle",
                 "quiet: only what matters. normal: the war's talk. loud: also the simulation's own lines (a "
                 "debugging firehose).", ("quiet", "normal", "loud")),
            ]
        return adv + [
            ("SOUND", None, "head", "", None),
            ("Sound & voice setup...", "audio_setup", "action",
             "Check installed sound packs, period music and Piper neural voices, test audio, or fetch core voices.", None),
            ("Sound", "sound", "toggle", "All sound on or off (F3).", None),
            ("Master volume", "volume", "slider", "Everything together.", None),
            ("Sound pack", "sound_pack", "cycle",
             "cinema: recorded weapons and war sounds (when installed). warfilm: classic WWII cinema acoustics "
             "(Wilhelm scream, Das Boot sonar & klaxon, Stalingrad MG42 & blizzard, Band of Brothers Garand ping "
             "& shell screams; drop personal .wav/.ogg overrides into ~/.fogofwar/sounds/warfilm/). synth: pure synth."
             + _assets_note("sounds"),
             tuple(dict.fromkeys(["cinema", "warfilm"] + __import__("fow.soundpack", fromlist=["packs"]).packs() + ["synth"]))),
            ("Music", "music", "cycle",
             "all: the menus, your army's music at the briefing, and now and then in a quiet hour (never in a "
             "fight - it fades the moment the shooting starts). menus: only off the battlefield. off: none. "
             "Period recordings, all public domain (assets/music/CREDITS.md)." + _assets_note("music"),
             ("all", "title", "off")),
            ("Music volume", "vol_music", "slider", "The music, on top of the master volume.", None),
            ("Weapons and explosions", "vol_weapons", "slider",
             "Rifles, machine guns, shells, grenades, ricochets - near and far.", None),
            ("Battle ambience, wind and rain", "vol_ambience", "slider",
             "The distant war (louder with a battle next door), the wind and the rain. Turn it down if it drowns "
             "out the fighting you're actually in.", None),
            ("Voices", "vol_voices", "slider", "Shouts, orders and the radio, in each army's language.", None),
            ("Spoken voices", "voices", "toggle", "Voices at all: off saves the time it takes to render them.", None),
            ("Translate speech to English", "translate", "cycle",
             "own: your own side is translated beside the original and spoken in English, in its own voice."
             "Enemy speech stays foreign unless you know the language (languages training, an intelligence "
             "role, or luck). all: translate everyone. off: everyone in his own language.",
             ("own", "all", "off")),
            ("Voice engine", "voice_engine", "cycle", _voice_engine_desc(), ("neural", "system")),
            ("Battle voices", "battle_voices", "cycle",
             "The screams of the wounded and the sounds that aren't words: panting, coughing in smoke, a sob, "
             "a cheer. full: as a fight sounds. fewer: one scream at a time, and half the rest. off: none of "
             "them (the spoken lines stay).", ("full", "fewer", "off")),
            ("Footsteps, engines and the rest", "vol_effects", "slider",
             "Footsteps, engines and tracks, doors, digging, the ringing in your ears after a blast.", None),
            ("Interface", "vol_ui", "slider", "The rustle of your kit and the clicks of the menus.", None),
            ("Sounds written in the log", "sound_log", "cycle",
             "all: every sound you hear is written down.  near: only what's close.  off: none (you still hear "
             "them, and the guesses still appear on the map).", ("all", "near", "off")),
            ("DISPLAY", None, "head", "", None),
            ("Graphics", "display_mode", "cycle",
             "sprites: painted figures and vehicles. counters: die-cut WWII wargame chits with NATO unit "
             "symbology on a map-sheet board. ASCII: classic text symbols. (F2 cycles.)",
             ("sprites", "counters", "ascii")),
            ("UI speech captions", "speech_captions", "toggle",
             "Show speech along the battlefield edge when its speaker is unseen, in a vehicle, or has no room "
             "for a bubble. Soldier speech bubbles stay on. Off by default.", None),
            ("Font", "font", "cycle", "DejaVu Sans Mono or the classic bitmap font (F4).", ("ttf", "bitmap")),
            ("Animations", "anim_speed", "cycle", "How long shots and blasts stay on screen: slow ones play "
             "second by second in the order they happened.", ("fast", "normal", "slow", "very slow")),
            ("Animation", "animation", "cycle", "full: men stride, run and crawl from tile to tile, fires flicker, "
             "water moves and trees lean with the wind. reduced: movement and poses, but nothing stirs while you "
             "think. off: one still picture a turn.", ("full", "reduced", "off")),
            ("Screen shake", "shake", "toggle", "The view jolts when shells land close.", None),
            ("Bright shot effects", "bright_shots", "toggle", "Muzzle stars, longer tracer streaks and impact crosses, so it is easier to read who is firing at what. Off keeps the plainer effect.", None),
            ("Widescreen battlefield", "widescreen_view", "toggle", "Expand the battlefield view to fill wide windows instead of letterboxing at 120x50.", None),
            ("Tactical cues", "tactical_cues", "toggle", "Diegetic incoming-fire edge arcs, vehicle hull/turret bearing ticks with hull-down readout, and lower-floor ghosting when upstairs.", None),
            ("Centre on me when I move", "auto_center", "toggle", "The view glides back to you when you move.", None),
            ("Scroll at the screen edge", "edge_scroll", "toggle", "The mouse at the edge of the battlefield "
             "scrolls it.", None),
            ("Minimap open at the start", "minimap", "toggle", "F5 shows or hides it in play.", None),
            ("Order trace at the start", "command_view", "toggle", "F8 lays every unit's orders and beaten ground over the map, and lifts it again.", None),
            ("Colour-blind-safe colours", "colorsafe", "toggle", "Move reds and greens apart toward amber and blue. Applies to the interface text.", None),
            ("High contrast", "high_contrast", "toggle", "White text on near-black ground throughout, for sunlight or low vision.", None),
            ("Reduce motion", "reduce_motion", "toggle", "Shorter shot and blast effects, no red flash, no screen shake.", None),
            ("Screen reader", "screen_reader", "toggle", "Narrate messages, your state and screen changes to the terminal for a screen reader.", None),
            ("Message pause", "message_pause", "slider2", "How long a message stays before it fades. Longer is easier to read.", (0.5, 3.0)),
            ("Hit chances as numbers", "show_numbers", "toggle", "Percentages instead of words when aiming.", None),
            ("Pictures in the interface", "pictures", "toggle", "Your kit, your body, your watch and the sky, the "
             "map sheet: drawn as well as named. Off: words only, as in a terminal.", None),
            ("What a look shows", "tell", "cycle", "both: the thing itself first, and the words about it once "
             "you've rested on it a moment. pictures: the picture and a name, no prose. words: the text at once, "
             "as a terminal game. Marks, keys and warning lines still show in every mode.", ("both", "pictures", "words")),
            ("CONTROLS", None, "head", "", None),
            ("Rebind keys...", "keys", "action", "Move the keys for anything on the battlefield. The help and the "
             "hints print the key you set.", None),
            ("PLAY", None, "head", "", None),
            ("Preload for speed", "preload", "cycle", "startup: build the sprite sizes and fonts a normal game uses in "
             "the background at start. everything: also every zoom size and picture - hundreds of megabytes, and "
             "the smoothest. off: build as they are needed.", ("off", "startup", "everything")),
            ("Real time", "realtime", "toggle", "F6: the world moves while you stand still. Everyone shares one "
             "clock and normal action costs. Menus and an unfocused window pause; aiming does not. "
             "z/Z still deliberately pass time quickly.", None),
            ("Real-time pace", "realtime_pace", "cycle", "normal: one game second per real second. deliberate: "
             "one per two seconds (default). slow: one per four. This changes the pace for everyone equally; "
             "health, accuracy and movement costs stay the same.", ("normal", "deliberate", "slow")),
            ("Key hints", "hints", "toggle", "A line under your orders with the keys for what's beside you: a "
             "vehicle, a door, a wounded man, someone to talk to, your seat in a tank. F1 or ? for all the keys.",
             None),
            ("Safe mode", "safe_mode", "toggle", "With the enemy in sight or rounds coming in, a step stops with a "
             "warning; step again to go anyway. (! in play; ' ignores what you can see.)", None),
            ("Target sort order", "target_sort", "cycle",
             "How f and Tab rank enemies: most dangerous (MGs, shooters, close threats), nearest, best shot "
             "(highest hit chance), wounded/pinned, leaders & specialists, or vehicles & guns first. (s cycles while aiming.)",
             ("threat", "closest", "easiest", "wounded", "officers", "vehicles")),
            ("Clear line of fire first", "target_los_first", "toggle",
             "Always put targets you have a clean shot at ahead of enemies behind walls, hedges or crests.", None),
            ("Downed targets last", "target_ignore_downed", "toggle",
             "Put active fighters ahead of already-downed enemies when f or Tab picks a target.", None),
            ("Autopilot narrates", "autopilot_narrate", "toggle", "On autopilot, a line under the job saying what "
             "he's doing it for and what he's watching - the way a good corporal would talk a new man through it.",
             None),
            ("Quiet time goes quickly", "fast_quiet", "toggle", "Walking somewhere, or on autopilot, with no "
             "enemy in sight: the seconds run as fast as your machine can simulate them, the view drawn a few times "
             "a second. Every second is still simulated, for everyone. (Waiting with z or Z always goes quickly.)",
             None),
            ("Read the ground", "going", "toggle", "Tint the battlefield by the going: red where there's no way "
             "through (for you on foot, or the vehicle you're in), amber where it's slow - the deeper the amber, "
             "the slower. X → Read the ground in play.", None),
            ("Autosave", "autosave", "toggle", "Save every few minutes of real time, as well as when you quit. "
             "There's still only one life - unless succession is on.", None),
            ("DIFFICULTY (new games)", None, "head", "", None),
            ("Difficulty", "difficulty", "cycle",
             "The number of the war: your enemy's training and eyes, how fast you bleed, whether the game "
             "coaches you. Custom exposes each number below. Set when a run begins.", ("recruit", "veteran",
                                                                                     "realistic", "custom")),
            ("Ironman", "ironman", "toggle",
             "One life, one rolling save, no fallback copy and no succession. Death ends the run for good. Set "
             "when a run begins.", None),
        ] + ([
            ("Enemy training", "enemy_skill", "slider2", "Multiplier on the enemy's skills. 1.0 is as written.",
             (0.25, 2.5)),
            ("Enemy eyes", "enemy_spot", "slider2", "Multiplier on how far the enemy sees and how hard he looks.",
             (0.25, 2.5)),
            ("Enemy resolve", "enemy_morale", "slider2", "Multiplier on enemy morale: how long he stays in it.",
             (0.25, 2.5)),
            ("Your bleeding", "player_bleed", "slider2", "Multiplier on your own blood loss. 1.0 is as written.",
             (0.25, 2.5)),
        ] if app.settings.get("difficulty") == "custom" else []) + [
            ("WHEN YOU DIE", None, "head", "", None),
            ("Succession", "succession", "cycle", "off: death is the end.  on: the battle goes on and you're someone "
             "else, chosen by the rule below - the same field, the same men, the dead where they fell.  choose: a "
             "list of who could carry on, and you pick.", ("off", "on", "choose")),
            ("Who carries on", "succession_rule", "cycle", "squad: a man of your squad (then your unit, then anyone "
             "near).  unit: your company or battery.  nearest: whoever's nearest.  role: the nearest man in your job. "
             " rank: the most senior man near.  random: anyone on the field.  killer: the man who killed you.",
             ("squad", "unit", "nearest", "role", "rank", "random", "killer")),
            ("Which side", "succession_side", "cycle", "own: always your own side (the killer rule still crosses "
             "over).  any: nearest and random may be a man of either side.", ("own", "any")),
            ("Lives", "succession_lives", "cycle", "How many deaths before it really is the end (0: none - the war "
             "goes on as long as anyone's alive).", (0, 3, 5, 10, 25)),
            ("Back", "__back__", "action", "", None),
        ]

    def _value(self, key, kind):
        app = self.app
        st = app.settings
        from .settings import DEFAULTS
        if key == "show_numbers":
            return bool(app.show_numbers)
        if key in ("enemy_skill", "enemy_spot", "enemy_morale", "player_bleed"):
            return float((st.get("difficulty_custom") or {}).get(key, 1.0))
        return st.get(key, DEFAULTS.get(key))

    def _build(self):
        self.items = self._spec()

    def _label(self, it):
        lab, key, kind, desc, extra = it
        if kind == "head":
            return lab
        v = self._value(key, kind)
        if kind == "toggle":
            if key == "sprites":
                return f"{lab}: {'sprites' if v else 'ASCII'}"
            if key == "unlocked" and self.__dict__.get("_unlock_armed") and not v:
                return f"{lab}: press again to accept the warning"
            return f"{lab}: {'on' if v else 'off'}"
        if kind == "slider":
            return f"{lab:34} {_bar(float(v if v is not None else 1.0))}"
        if kind == "slider2":
            lo, hi = extra
            f = (float(v or 1.0) - lo) / (hi - lo)
            return f"{lab:34} {'█' * int(round(f * 10)) + '░' * (10 - int(round(f * 10)))} {float(v or 1.0):.1f}x"
        if kind == "cycle":
            shown = {"ttf": "DejaVu Sans Mono", "bitmap": "classic bitmap", "neural": "natural (Piper)",
                     "system": "system (instant, robotic)", "cinema": "cinema (recorded)",
                     "warfilm": "warfilm (WWII cinema & Wilhelm)", "synth": "synthesised",
                     "counters": "counters (wargame chits)", "ascii": "ASCII"}.get(v, v)
            if key == "music":
                shown = {"all": "menus and quiet hours", "title": "menus only", "off": "off"}.get(v, v)
            if key == "target_sort":
                shown = {"threat": "most dangerous", "closest": "nearest", "easiest": "best shot (hit chance)",
                         "wounded": "wounded / pinned", "officers": "leaders & specialists",
                         "vehicles": "vehicles & guns first"}.get(v, v)
            if key == "difficulty":
                from .difficulty import title as _dtitle
                shown = _dtitle(v)
            if key == "autosave_minutes" and not v:
                shown = "off"
            return f"{lab}: {shown}"
        return lab

    def render(self, con):
        if self.play is not None:
            self.play.render(con)
            con = self.play.top_console(con)
        w = 74
        h = min(SCREEN_H - 2, len(self.items) + 8)
        x = (VIEW_W - w) // 2 if self.play is not None and VIEW_W > w else (SCREEN_W - w) // 2
        y = max(0, (SCREEN_H - h) // 2)
        con.draw_frame(x, y, w, h, clear=True, fg=UI_FRAME, bg=UI_BG)
        con.print(x + 2, y, " Options ", fg=UI_HI, bg=UI_BG)
        self.rows = {}
        yy = y + 1
        top = max(0, min(self.sel - (h - 7) // 2, len(self.items) - (h - 6)))
        for i, it in enumerate(self.items[top:], start=top):
            if yy >= y + h - 5:
                break
            lab = self._label(it)
            if it[2] == "head":
                con.print(x + 2, yy, lab, fg=(200, 180, 120), bg=UI_BG)
            else:
                sel = i == self.sel
                con.print(x + 2, yy, " " * (w - 4), bg=UI_SEL_BG if sel else UI_BG)
                con.print(x + 4, yy, lab[: w - 6], fg=UI_HI if sel else UI_TEXT, bg=UI_SEL_BG if sel else UI_BG)
                self.rows[yy] = i
            yy += 1
        desc = self.items[self.sel][3]
        for j, line in enumerate(textwrap.wrap(desc, w - 6)[:3]):
            con.print(x + 3, y + h - 5 + j, line, fg=UI_DIM, bg=UI_BG)
        con.print(x + 3, y + h - 2, "↑↓ choose  ←→ change  Enter toggle  / find  Esc back"[: w - 6], fg=UI_DIM, bg=UI_BG)
        if self.play is not None and getattr(self.play, "overlay", None) is not None:
            self.play._finish_overlay()

    @property
    def layers(self):
        return self.play.layers if self.play is not None else None

    @property
    def overlay(self):
        return self.play.overlay if self.play is not None else None

    def _move(self, d):
        n = len(self.items)
        for _ in range(n):
            self.sel = (self.sel + d) % n
            if self.items[self.sel][2] != "head":
                return

    def on_key(self, key):
        if key.char == "/":
            return search_choices(self.app, "Find a setting",
                                  [(self._label(it), i, it[3], None) for i, it in enumerate(self.items)
                                   if it[2] != "head"], lambda i: setattr(self, "sel", i))
        if key.sym == E.KeySym.ESCAPE:
            self.app.pop()
        elif key.sym in (E.KeySym.UP, E.KeySym.KP_8):
            self._move(-1)
        elif key.sym in (E.KeySym.DOWN, E.KeySym.KP_2):
            self._move(1)
        elif key.sym in (E.KeySym.LEFT, E.KeySym.KP_4):
            self.change(-1)
        elif key.sym in (E.KeySym.RIGHT, E.KeySym.KP_6):
            self.change(1)
        elif key.sym in (E.KeySym.RETURN, E.KeySym.KP_ENTER, E.KeySym.SPACE):
            self.change(1, enter=True)

    def on_mouse_motion(self, tx, ty):
        if ty in self.rows:
            self.sel = self.rows[ty]

    def on_click(self, tx, ty, b):
        if ty in self.rows:
            self.sel = self.rows[ty]
            self.change(-1 if b == 3 else 1, enter=True)

    def change(self, d, enter=False):
        app = self.app
        st = app.settings
        lab, key, kind, desc, extra = self.items[self.sel]
        if kind == "action":
            if key == "__back__":
                app.pop()
            elif key == "content":
                app.push(ContentState(app))
            elif key == "audio_setup":
                app.push(AudioSetupState(app))
            elif key == "keys":
                app.push(KeybindState(app))
            return
        if kind == "toggle":
            if key == "realtime" and self.play is not None:
                self.play.cmd_realtime()
            elif key == "sound":
                app.toggle_sound()
            elif key == "sprites":
                app.toggle_sprites()
            elif key == "show_numbers":
                app.show_numbers = not app.show_numbers
            elif key == "unlocked" and not st.get("unlocked"):
                # (the warning is the point: a second press means you meant it)
                if not self.__dict__.get("_unlock_armed"):
                    self._unlock_armed = True
                    return
                self._unlock_armed = False
                st["unlocked"] = True
                self._build()
            elif key == "unlocked":
                st["unlocked"] = False
                self._unlock_armed = False
                self._build()
            else:
                from .settings import DEFAULTS
                st[key] = not st.get(key, DEFAULTS.get(key))
                if key == "minimap" and self.play is not None:
                    self.play.minimap = st[key]
                if key == "command_view" and self.play is not None:
                    self.play.command_view = st[key]
                if key == "widescreen_view" and app.gfx is not None:
                    app.gfx.check_resize(force=True)
        elif kind == "slider":
            v = float(st.get(key, 0.8))
            st[key] = round(max(0.0, min(1.0, v + 0.1 * d)), 2)
            if key == "volume" and app.audio is not None:
                app.audio.apply_volume()
            if app.audio is not None and key == "vol_ui":
                try:
                    app.audio.ui("rustle")          # hear what you've set
                except Exception:
                    pass
        elif kind == "slider2":
            lo, hi = extra
            if key in ("enemy_skill", "enemy_spot", "enemy_morale", "player_bleed"):
                cur = st.setdefault("difficulty_custom", {})
                v = float(cur.get(key, 1.0))
                cur[key] = round(max(lo, min(hi, v + 0.05 * d)), 2)
                v = cur[key]
            else:
                v = float(st.get(key, 1.0))
                st[key] = round(max(lo, min(hi, v + 0.1 * d)), 1)
            if app.gfx is not None:
                app.gfx.check_resize(force=True)
        elif kind == "cycle":
            opts = list(extra)
            cur = st.get(key, opts[0])
            i = opts.index(cur) if cur in opts else 0
            st[key] = opts[(i + (d if not enter else 1)) % len(opts)]
            if key == "font" and app.gfx is not None:
                app.gfx.check_resize(force=True)
            if key == "display_mode":
                val = st[key]
                st["sprites"] = (val != "ascii")
                if app.gfx is not None:
                    try:
                        app.gfx.set_display_mode(val)
                    except Exception:
                        st["display_mode"] = "ascii"
                        st["sprites"] = False
                st.save()
            elif key == "sound_pack" and app.audio is not None:
                app.audio.set_pack(st[key])
            if key == "preload" and st[key] != "off":
                from .preload import start as _preload
                _preload(st)
        try:
            st.save()
        except Exception:
            pass


class EscMenuState:
    def __init__(self, app, play):
        self.app = app
        self.play = play
        self.sel = 0
        self.opts = []
        self._build()

    def _build(self):
        app = self.app
        st = app.settings
        self.opts = [("Resume", "resume"), ("The diary", "diary"), ("Field manual", "manual"),
                     ("Save and quit to menu", "save"),
                     ("Save a copy of this run", "copy"),
                     ("Ironman: " + ("on - one life, one file" if getattr(self.play.game, "ironman", False)
                                     else "off"), "ironman"),
                     ("How to play", "help"),
                     ("Options: sound mixer, display, safe mode...", "options"),
                     ("Graphics: " + {"sprites": "sprites", "counters": "counters", "ascii": "ASCII"}.get(
                         st.get("display_mode", "sprites" if st.get("sprites") else "ascii"), "sprites") + "   (F2)", "sprites"),
                     ("Sound: " + ("on" if st.get("sound") else "off") + "   (F3)", "sound"),
                     ("Take your own life" if not getattr(self, "_confirm_end", False) else
                      "Take your own life - are you sure? (choose again)", "abandon")]
        self.rows = {}

    @property
    def layers(self):
        return self.play.layers

    @property
    def overlay(self):
        return self.play.overlay

    def render(self, con):
        self.play.render(con)
        top = self.play.top_console(con)
        self._draw_box(top)
        if top is not con:
            self.play._finish_overlay()

    def _draw_box(self, con):
        w = 50
        h = len(self.opts) * 2 + 3
        x = (SCREEN_W - w) // 2
        y = (SCREEN_H - h) // 2
        con.draw_frame(x, y, w, h, clear=True, fg=UI_FRAME, bg=UI_BG)
        con.print(x + 2, y, " Menu ", fg=UI_HI, bg=UI_BG)
        self.rows = {}
        for i, (label, v) in enumerate(self.opts):
            yy = y + 2 + i * 2
            sel = i == self.sel
            con.print(x + 2, yy, " " * (w - 4), bg=UI_SEL_BG if sel else UI_BG)
            con.print(x + 3, yy, label, fg=UI_HI if sel else UI_TEXT, bg=UI_SEL_BG if sel else UI_BG)
            self.rows[yy] = i

    def on_key(self, key):
        if key.sym == E.KeySym.ESCAPE:
            self.app.pop()
        elif key.sym in (E.KeySym.UP, E.KeySym.KP_8):
            self.sel = (self.sel - 1) % len(self.opts)
        elif key.sym in (E.KeySym.DOWN, E.KeySym.KP_2):
            self.sel = (self.sel + 1) % len(self.opts)
        elif key.sym in (E.KeySym.RETURN, E.KeySym.KP_ENTER, E.KeySym.SPACE):
            self.choose(self.opts[self.sel][1])

    def on_mouse_motion(self, tx, ty):
        if ty in self.rows:
            self.sel = self.rows[ty]

    def on_click(self, tx, ty, b):
        if ty in self.rows:
            self.sel = self.rows[ty]
            self.choose(self.opts[self.sel][1])

    def choose(self, v):
        app = self.app
        if v == "resume":
            app.pop()
        elif v == "diary":
            app.push(DiaryState(app, self.play.game))
        elif v == "manual":
            app.push(ManualState(app, self.play.game))
        elif v == "save":
            try:
                self.play.game.save()
            except Exception as e:
                app.pop()
                self.play.game.msg(f"Save failed: {e}", "warn")
                return
            app.reset_to_menu()
        elif v == "copy":
            g = self.play.game
            try:
                g.save_as(f"{g.player.name} copy")
                g.msg("A copy of the run is saved under Your runs.", "good")
            except Exception as e:
                g.msg(f"Could not save a copy: {e}", "warn")
            app.pop()
        elif v == "ironman":
            g = self.play.game
            if g.ironman:
                g.msg("Ironman is fixed for a run; start a new one to change it.", "info")
            else:
                g.ironman = True
                g.msg("Ironman from here: one rolling file from now on. Death ends the run.", "warn")
            app.pop()
        elif v == "help":
            app.push(HelpState(app))
        elif v == "keys":
            app.push(KeybindState(app))
        elif v == "options":
            app.push(OptionsState(app, self.play))
        elif v == "numbers":
            app.show_numbers = not app.show_numbers
            self._build()
        elif v == "sprites":
            app.toggle_sprites()
            self._build()
        elif v == "voices":
            app.settings["voices"] = not app.settings.get("voices", True)
            app.settings.save()
            self._build()
        elif v in ("center", "edge", "shake", "safe", "bright_shots", "colorsafe"):
            k = {"center": "auto_center", "edge": "edge_scroll", "shake": "shake", "safe": "safe_mode",
                 "bright_shots": "bright_shots", "colorsafe": "colorsafe"}[v]
            app.settings[k] = not app.settings.get(k, v != "edge")
            app.settings.save()
            self._build()
        elif v == "anim":
            from .settings import ANIM_SPEEDS
            cur = app.settings.get("anim_speed", "fast")
            app.settings["anim_speed"] = ANIM_SPEEDS[(ANIM_SPEEDS.index(cur) + 1) % len(ANIM_SPEEDS)] \
                if cur in ANIM_SPEEDS else "normal"
            app.settings.save()
            self._build()
        elif v == "sound":
            app.toggle_sound()
            self._build()
        elif v == "font":
            app.toggle_font()
            self._build()
        elif v == "abandon":
            if not getattr(self, "_confirm_end", False):
                self._confirm_end = True
                self._build()
                return
            from .game import Game
            g = self.play.game
            p = g.player
            p.body.dead = True
            p.body.cause = f"{p.his} own hand"
            g.game_over = True
            g.death_text = (f"{p.rank_full} {p.name}, {p.unit}. Took {p.his} own life near {g.sector.name}, "
                            f"{g.datetime_str(exact=True)}.")
            g.msg("It's over.", "death")
            g.write_memorial()
            Game.delete_save()
            app.pop()
            self.play.check_over()


class POWState:
    """Days in the camp, while the war goes on."""

    def __init__(self, app, game, play):
        self.app = app
        self.game = game
        self.play = play
        self.log: list[tuple[str, tuple[int, int, int] | None]] = [
            ("You arrive at the " + game.pow["camp"] + (f" near {game.pow['sector_name']}"
                                                        if game.pow.get("sector_name") else "") + ".", UI_HI)]
        self.done = None

    def render(self, con):
        con.clear()
        g = self.game
        pw = g.pow
        if pw is None:
            return
        con.print(3, 1, f"PRISONER OF WAR - {pw['camp'].upper()}", fg=UI_HI)
        p = g.player
        con.print(3, 3, f"{p.rank_full} {p.name}   Day {pw['day']} of captivity   {g.datetime_str()}", fg=UI_TEXT)
        food = pw["food"]
        fw = "well fed" if food > 70 else "hungry" if food > 40 else "starving" if food > 15 else "wasting away"
        health = "sick" if pw["sick"] > 0 else "weak" if pw["weak"] > 6 else "holding up"
        con.print(3, 4, f"You are {fw} and {health}.", fg=(220, 190, 140) if food < 40 or pw["sick"] else UI_TEXT)
        rows = []
        for text, col in self.log[-(SCREEN_H - 12):]:
            for line in textwrap.wrap(text, SCREEN_W - 8):
                rows.append((line, col))
        for i, (line, col) in enumerate(rows[-(SCREEN_H - 11):]):
            con.print(4, 6 + i, line, fg=col or UI_DIM)
        foot = "Enter: another day   w: a week   i: interrogation   e: try to escape   Esc: menu"
        if self.done:
            foot = "Enter to continue."
        con.print(3, SCREEN_H - 2, foot, fg=UI_DIM)

    def _days(self, n):
        from .pow import camp_day
        g = self.game
        for _ in range(n):
            ev = camp_day(g)
            for e in ev:
                if e.startswith("__dead__"):
                    cause = e.split(":", 1)[1]
                    p = g.player
                    g.game_over = True
                    g.death_text = (f"{p.rank_full} {p.name}, {p.unit}. Died of {cause} in the {g.pow['camp']}, "
                                    f"{g.datetime_str(exact=True)}, after {g.pow['day']} days in captivity.")
                    g.write_memorial()
                    self.log.append((f"Day {g.pow['day']}: you die of {cause}.", (230, 90, 80)))
                    self.done = "dead"
                    return
                if e == "__liberated__":
                    self.log.append(("Tanks at the wire - ours. The guards are gone. You're free.", (160, 230, 150)))
                    self.done = "liberated"
                    return
                self.log.append((f"Day {g.pow['day']}: {e}", None))

    def on_key(self, key):
        g = self.game
        if self.done:
            if key.sym in (E.KeySym.RETURN, E.KeySym.KP_ENTER, E.KeySym.SPACE):
                return self._finish()
            return
        if key.sym == E.KeySym.ESCAPE:
            self.app.push(EscMenuState(self.app, self.play))
            return
        if key.sym in (E.KeySym.RETURN, E.KeySym.KP_ENTER, E.KeySym.SPACE):
            self._days(1)
        elif key.char == "w":
            self._days(7)
        elif key.char == "i":
            self._interrogation()
        elif key.char == "e":
            from .pow import try_escape
            r = try_escape(g)
            if r == "escaped":
                self.log.append(("Under the wire at night, three days in a ditch, then friendly voices.", (160, 230, 150)))
                self.done = "escaped"
            elif r == "shot":
                p = g.player
                g.game_over = True
                g.death_text = (f"{p.rank_full} {p.name}, {p.unit}. Shot while escaping from the {g.pow['camp']}, "
                                f"{g.datetime_str(exact=True)}.")
                g.write_memorial()
                self.log.append(("A searchlight. A shout. The machine gun in the tower.", (230, 90, 80)))
                self.done = "dead"
            else:
                self.log.append(("Caught at the wire. Two weeks in the cooler on bread and water.", (230, 170, 90)))
                self._days(14)

    def _interrogation(self):
        """Taken to the intelligence hut: what a prisoner chooses to say, and what it buys him."""
        g = self.game
        pw = g.pow
        if pw is None:
            return
        from .skills import level
        opts = [("Name, rank and number. Nothing else.", "name", None, True),
                ("Tell him what he can already see from his own wire.", "local", None, True),
                ("Give him your old unit's positions.", "unit", (220, 210, 170), True),
                ("Give him the lot... and hope it's worth a parcel.", "all", (240, 200, 130), True),
                ("Mislead him.", "lie", (220, 190, 160), True)]
        lines = [("The intelligence officer has a map, a pencil and all afternoon. "
                  + ("You can follow some of what he says." if level(g.player, "languages") > 5 else
                     "His words are only shapes to you."), UI_DIM)]
        menu_opts = [(label, key, None, col) for label, key, col, _ok in opts]
        sub = lines[0][0]
        self.app.push(MenuState(self.app, "Interrogation", menu_opts,
                                lambda v: (self._answered(v), self.app.pop()), subtitle=sub, width=66))

    def _answered(self, v):
        g = self.game
        pw = g.pow
        if pw is None or v is None:
            return
        p = g.player
        if v == "name":
            txt, food = "You give your name, rank and number. He writes it, and that is that.", 0
        elif v == "local":
            txt, food = "You point to the road and the church you can both see. He is not impressed, but he notes it.", 2
        elif v == "unit":
            txt, food = "You give your old unit's line. He is pleased, and you get a mug of soup and ten minutes by the stove.", 5
        elif v == "all":
            txt, food = "You give the lot: the brigade, the guns, the scheme. He buys you a cigarette - and a second bowl.", 9
            pw["cooperated"] = pw.get("cooperated", 0) + 1
        else:
            from .skills import level
            lie = level(p, "languages") < 5 or g.rng.random() < 0.5
            txt = ("You invent a brigade that does not exist. He writes it all down." if lie else
                   "You mix true and false until even you are not sure. He writes it all down.")
            food = 3
        pw["food"] = min(100.0, pw["food"] + food)
        pw["interrogated"] = g.turn
        self.log.append((f"Day {pw['day']}: {txt}", (200, 200, 175)))

    def _finish(self):
        from .pow import return_to_war
        g = self.game
        if self.done == "dead":
            self.app.pop()
            self.play.check_over()
            return
        if return_to_war(g, self.done):
            g.msg("You're back with your own side - thin, filthy, and alive. The quartermaster will find you a rifle.",
                  "good")
            self.app.pop()
            return
        # nowhere of ours to get to: back behind the wire (the camp goes on)
        self.done = None
        self.log.append(("There's no way through to our lines. You lie up, and they find you. Back behind the wire.",
                         (230, 170, 90)))
        if g.pow is not None:
            g.pow["stage"] = "camp"

    def on_click(self, tx, ty, b):
        self.on_key(Key(sym=E.KeySym.RETURN))


class OvermapState:
    ZOOMS = (18, 36, 72)            # world tiles to a text cell: near, the usual, the whole front

    def __init__(self, app, game):
        self.app = app
        self.game = game
        s = game.sector
        self.cx, self.cy = s.x, s.y
        mp = game.player.has_tool("map")
        self.has_map = mp is not None
        # a map sheet covers so much ground; a staff map (and a general's staff) a great deal more
        self.map_range = 0 if mp is None else 14 if (getattr(mp, "tid", "") == "staff_map" or game.player.rank >= 11) else 7
        from .sitmap import player_world
        self.wx, self.wy = player_world(game)        # the pencil's point, in world tiles
        self.view = None            # the sheet's top-left corner, in world tiles
        self.zoom = 1               # z: closer, wider (ZOOMS)
        self.compact = False        # (kept for callers that set it: the wide view)
        self._sheet = None
        self.radio = game.player_near_radio(game.player.side)
        self.reach = game.command.strategic_reach(game)
        self.mode = None            # None / "attack" / "move": choosing where to
        self.src = None
        self.note = ""
        from .intelligence import headquarters, copy_map
        self.at_hq = bool(headquarters(game))
        if self.at_hq:
            copy_map(game)

    def _orders(self):
        return self.game.command.strategic_orders

    def render(self, con):
        con.clear()
        g = self.game
        st = g.strategic
        p = g.player
        ox, oy = 2, 3
        title = f"{g.theatre['name']} - {g.theatre['battle']}"
        if self.reach:
            title = "WAR MAP - " + title
        con.print(2, 1, title, fg=UI_HI)
        from .intelligence import map_sector, report_age, map_report
        if self.has_map:
            con.print(2, 2, "HQ situation map - received reports" if self.at_hq else
                      "Carried map sheet - dated reports. Visit HQ for an update.", fg=UI_DIM)
        if not self.has_map:
            con.print(2, 2, "You have no map. You know only the ground you've walked.", fg=(220, 160, 100))
        vw, vh = self._view_size()
        self._draw_sheet(con, ox, oy, vw, vh)
        # info pane
        s = map_sector(g, st.at(self.cx, self.cy, create=self._knows(self.cx, self.cy)))
        ix = ox + vw + 2
        iw = SCREEN_W - ix - 2
        from .strategic import BIOME_NAME, UNIT_NAME, power
        from .world import COUNTRY
        lines = []
        known = s is not None and (s.visited or self._knows(s.x, s.y))
        from .sitmap import player_world
        pwx, pwy = player_world(g)
        dx, dy = self.wx - pwx, self.wy - pwy
        km = math.hypot(dx, dy) * 0.002               # (a tile is two metres)
        where = "where you are" if math.hypot(dx, dy) < 60 else \
            f"{km:.0f} km {COMPASS.get((int(math.copysign(1, dx)) if abs(dx) * 2 >= abs(dy) and dx else 0, int(math.copysign(1, dy)) if abs(dy) * 2 >= abs(dx) and dy else 0), '')} of you"
        if known:
            lines.append((s.name, UI_HI))
            lines.append((BIOME_NAME.get(s.biome, s.biome).capitalize()
                          + (f", {COUNTRY[s.lang]}" if getattr(s, "lang", None) in COUNTRY and s.biome != "sea" else ""),
                          UI_TEXT))
            lines.append((where, UI_DIM))
            lines.append((report_age(g, s), UI_HI))
            if s.biome != "sea":
                ctl = "Allied" if s.control == ALLIES else "Axis" if s.control == AXIS else "unreported"
                lines.append((f"Held by: {ctl}", SIDE_COLOR.get(s.control, UI_TEXT)))
                if self.has_map:
                    u = s.units[p.side]
                    # the order of battle is an officer's business (or a radio's); a private has rumour
                    briefed = self.reach or self.radio or p.rank >= 8 or (s.x, s.y) == (g.sector.x, g.sector.y)
                    parts = [f"{n} {UNIT_NAME.get(k, k)}" for k, n in u.items() if n > 0]
                    if briefed:
                        lines.append(("Our forces:" + ("" if parts else " none"), SIDE_COLOR[p.side]))
                        for part in parts[:6]:
                            lines.append((f"  {part}", UI_DIM))
                    else:
                        pa = power(u)
                        lines.append(("Our forces: " + ("none that you know of" if not pa else "some of ours, they say"
                                                        if pa < 10 else "a lot of ours, they say"), SIDE_COLOR[p.side]))
                    rep = map_report(g, s)
                    enemy_seen = bool(rep and rep.get("enemy_known"))
                    if enemy_seen:
                        lines += self._enemy_estimate(s)
                    else:
                        lines.append(("Enemy strength: unknown", UI_DIM))
                    inst = [(k, side) for k, side, ok in s.installations if ok and (side == p.side or s.visited or enemy_seen)]
                    if inst:
                        lines.append(("Installations:", UI_TEXT))
                        for k, side in inst:
                            lines.append((f"  {'our' if side == p.side else 'enemy'} {k.replace('_', ' ')}",
                                          (140, 210, 150) if side == p.side else (235, 130, 110)))
                    if s.fort:
                        lines.append((f"Fortified ({s.fort}/3)", (230, 150, 120)))
                    from . import marks as _MK
                    marked = _MK.in_sector(g, s.x, s.y)
                    if marked:
                        lines.append(("Your marks:", UI_TEXT))
                        for mk in marked[:4]:
                            lines.append((f"  {_MK.KINDS[mk['kind']][1]} "
                                          f"({mk['wx'] % g.map_w}, {mk['wy'] % g.map_h})",
                                          _MK.color(mk, g.turn)))
        else:
            lines.append(("Unknown ground", UI_DIM))
            lines.append((where, UI_DIM))
            if not self.has_map:
                lines.append(("Without a map you know only the ground you've walked.", UI_DIM))
            else:
                lines.append(("Off the edge of your map sheet.", UI_DIM))
        cmd_lines = []
        if self.reach and s is not None:
            mine = [o for o in self._orders() if tuple(o["src"]) == (s.x, s.y)]
            for o in mine:
                what = {"attack": "attack", "move": "move up to", "hold": "dig in", "arty": "artillery priority",
                        "air": "air priority"}[o["kind"]]
                dst = st.at(*o["dst"]).name if o.get("dst") else ""
                cmd_lines.append((f"Orders: {what} {dst}".strip(), (240, 210, 120)))
            ok, why = self.game.command.can_order_sector(self.game, s)
            if self.mode:
                cmd_lines.append(("Pick the " + ("enemy-held ground to attack" if self.mode == "attack" else
                                                 "ground to move to") + ", Enter confirm, Esc cancel.",
                                  (250, 200, 140)))
            elif ok:
                for t in ("o: staff  a: attack  r: reserve", "d: dig in  p: arty" + ("  f: air" if p.rank >= 15 else "") + "  x: cancel"):
                    cmd_lines.append((t, (200, 190, 150)))
            elif s.control == p.side:
                cmd_lines.append((why, UI_DIM))
            if self.note:
                cmd_lines.append((self.note, (250, 220, 150)))
        from . import opponent as _opp
        dossier = _opp.dossier_lines(g)
        if dossier:
            lines.append(("", None))
            lines.extend(dossier[:4])
        leg = ["blue ours, red theirs: wash/front", "X foot, O armour, strokes=strength",
               "green/red icons: depots/HQs/arty", "arrows: red attack, blue move, org fire", "faint: stale report"]
        leg_y = SCREEN_H - 8
        cmd_y = leg_y - len(cmd_lines) - (1 if cmd_lines else 0)
        yy = 3
        for t, col in lines:
            for w in textwrap.wrap(t, iw) or [""]:
                if yy >= cmd_y - 1:
                    break
                con.print(ix, yy, w, fg=col or UI_TEXT)
                yy += 1
        cy_ = cmd_y
        for t, col in cmd_lines:
            for w in textwrap.wrap(t, iw) or [""]:
                if cy_ >= leg_y:
                    break
                con.print(ix, cy_, w, fg=col or UI_TEXT)
                cy_ += 1
        for i, l in enumerate(leg):
            con.print(ix, leg_y + i, l[:iw], fg=UI_DIM)
        foot = "Arrows (shift: faster) move the pencil, z nearer or wider, Home back to you, / find a place, Esc close."
        if self.reach:
            foot = ("Orders go out with the next situation report (about every ten minutes). "
                    "Arrows inspect, / find, Esc close.")
        con.print(2, SCREEN_H - 2, foot, fg=UI_DIM)
        if self.radio or self.reach or (self.has_map and p.rank >= 8):
            reports = g.player.ai.get("map_reports", {})
            ov = {side: sum(r["control"] == side for r in reports.values()) for side in ("allies", "axis")}
            con.print(2, SCREEN_H - 3, f"On this sheet: Allied units reported in {ov['allies']} places, Axis in {ov['axis']}.",
                      fg=UI_TEXT)

    def _enemy_estimate(self, s):
        """What intelligence says about the enemy here: never the true, current count."""
        import random as _r
        from .strategic import UNIT_NAME, power
        g = self.game
        enemy = other_side(g.player.side)
        u = s.units[enemy]
        col = SIDE_COLOR[enemy]
        from .intelligence import map_report
        report = map_report(g, s) or {}
        rng = _r.Random(hash((s.x, s.y, report.get("turn", 0), enemy)))
        near = abs(s.x - g.sector.x) + abs(s.y - g.sector.y) <= 1
        if near:
            # patrols and observers next door: rounded, and often wrong
            out = [("Enemy forces (estimated):", col)]
            for k, n in u.items():
                if n <= 0:
                    continue
                est = max(1, int(n))
                word = f"~{est}" if est > 2 else ("a few" if est > 1 else "some")
                out.append((f"  {word} {UNIT_NAME.get(k, k)}", UI_DIM))
            if len(out) == 1:
                out.append(("  nothing seen", UI_DIM))
            return out[:7]
        pw = power(u)
        word = "none reported" if pw < 0.5 else "weak" if pw < 6 else "moderate" if pw < 15 else \
            "strong" if pw < 30 else "very strong"
        out = [(f"Enemy strength: {word} (intelligence estimate)", col)]
        if (u.get("tank", 0) + u.get("td", 0)) and rng.random() < 0.8:
            out.append(("  armour reported", UI_DIM))
        return out

    def _confirm(self):
        g = self.game
        st = g.strategic
        dst = st.at(self.cx, self.cy)
        src = self.src
        cmd = g.command
        mode = self.mode
        self.mode = None
        if src is None or dst is None:
            return
        if abs(dst.x - src.x) + abs(dst.y - src.y) != 1:
            self.note = "Only the ground next to it."
        elif mode == "attack":
            if dst.control == g.player_side or not dst.playable:
                self.note = "The enemy doesn't hold that."
            else:
                cmd.add_strategic_order(g, "attack", (src.x, src.y), (dst.x, dst.y))
                self.note = f"{src.name} will attack {dst.name}."
                g.msg(f"You order the attack from {src.name} on {dst.name}.", "radio")
        elif mode == "move":
            if dst.control != g.player_side or not dst.playable:
                self.note = "Reserves only move through our own ground."
            elif src is g.sector:
                self.note = "The troops here are in the fight: command them on the ground (C)."
            else:
                cmd.add_strategic_order(g, "move", (src.x, src.y), (dst.x, dst.y))
                self.note = f"Half of {src.name}'s forces will move to {dst.name}."
                g.msg(f"You order forces from {src.name} up to {dst.name}.", "radio")
        self._goto(src.x, src.y)

    def _goto(self, cx, cy):
        """Put the pencil on a cell's own place (its village or crossroads)."""
        self.wx, self.wy = self.game.world().cell(cx, cy).hub
        self.cx, self.cy = cx, cy

    def _point(self):
        """The cell the pencil is on."""
        c = self.game.world().cell_at(self.wx, self.wy)
        self.cx, self.cy = c.cx, c.cy

    def on_key(self, key):
        g = self.game
        st = g.strategic
        c = key.char
        if c == "/":
            def pick(xy):
                self._goto(*xy)
                self.view = None
            return search_choices(self.app, "Find a location on your map",
                                  [(f"{s.name} ({s.x}, {s.y})", (s.x, s.y), s.biome, None)
                                   for s in st.cells.values() if self._knows(s.x, s.y)], pick)
        if self.mode and key.sym in (E.KeySym.RETURN, E.KeySym.KP_ENTER):
            return self._confirm()
        if self.mode and key.sym == E.KeySym.ESCAPE:
            self.mode = None
            if self.src is not None:
                self._goto(self.src.x, self.src.y)
            return
        if self.reach and not self.mode and c in ("a", "r", "d", "p", "f", "x"):
            s = st.at(self.cx, self.cy)
            if s is None:
                self.note = "You know nothing of that ground."
                return
            ok, why = g.command.can_order_sector(g, s)
            if not ok:
                self.note = why
                return
            cmd = g.command
            if c == "a":
                self.mode, self.src = "attack", s
                self.note = ""
            elif c == "r":
                self.mode, self.src = "move", s
                self.note = ""
            elif c == "d":
                cmd.add_strategic_order(g, "hold", (s.x, s.y))
                self.note = f"{s.name} will dig in and hold."
            elif c == "p":
                cmd.strategic_orders = [o for o in cmd.strategic_orders if o["kind"] != "arty"]
                cmd.add_strategic_order(g, "arty", (s.x, s.y))
                self.note = f"The guns will fire for {s.name} first."
            elif c == "f":
                if g.player.rank < 15:
                    self.note = "Air priority is decided above your level."
                    return
                cmd.strategic_orders = [o for o in cmd.strategic_orders if o["kind"] != "air"]
                cmd.add_strategic_order(g, "air", (s.x, s.y))
                self.note = f"The air forces will support {s.name}."
            elif c == "x":
                cmd.strategic_orders = [o for o in cmd.strategic_orders if tuple(o["src"]) != (s.x, s.y)]
                self.note = "Orders cancelled."
            return
        mv = key.move() if key.sym != E.KeySym.HOME else None     # (Home is "back to you" here, not north-west)
        if mv:
            k = (10 if key.is_run() else 2) * self.ZOOMS[self.zoom]
            self.wx += mv[0] * k
            self.wy += mv[1] * k
            self._point()
        elif key.sym == E.KeySym.HOME or c == "@":
            from .sitmap import player_world
            self.wx, self.wy = player_world(g)
            self._point()
        elif c == "o" and self.reach:
            from .opsui import OperationsState
            play = next((st for st in reversed(self.app.states) if isinstance(st, PlayState)), None)
            self.app.push(OperationsState(self.app, g, play))
        elif c == "z":
            self.zoom = (self.zoom + 1) % len(self.ZOOMS)
            self.view = None
        elif key.sym in (E.KeySym.ESCAPE, E.KeySym.RETURN) or c in ("m", "q"):
            self.app.pop()

    def _knows(self, x, y) -> bool:
        """On your map sheet (or ground you've walked)."""
        c = self.game.strategic.cells.get((x, y))
        if c is not None and c.visited:
            return True
        h = self.game.sector
        return self.has_map and max(abs(x - h.x), abs(y - h.y)) <= self.map_range

    def _view_size(self):
        return SCREEN_W - 42, SCREEN_H - 7

    def _aspect(self) -> float:
        """How much taller than wide a text cell is (the sheet is sampled square on the ground)."""
        ts = getattr(self.app, "tileset", None)
        if ts is None:
            return 1.6
        try:
            return ts.tile_height / float(ts.tile_width)
        except Exception:
            return 1.6

    def _draw_sheet(self, con, ox, oy, vw, vh):
        """The situation map (sitmap.py): one sheet of the country with the war pencilled on it."""
        import numpy as np
        from . import icons, sitmap
        from .anim import now
        g = self.game
        if self.compact:
            self.zoom, self.compact = len(self.ZOOMS) - 1, False
        tpc = self.ZOOMS[self.zoom]
        ar = self._aspect()
        tiles_w, tiles_h = vw * tpc, vh * tpc * ar
        # the sheet moves by a third of itself when the pencil nears its edge (so it is seldom redrawn)
        if self.view is None:
            self.view = (self.wx - tiles_w / 2, self.wy - tiles_h / 2)
        vx, vy = self.view
        if not (vx + tiles_w * 0.12 <= self.wx <= vx + tiles_w * 0.88):
            vx = self.wx - tiles_w / 2
        if not (vy + tiles_h * 0.12 <= self.wy <= vy + tiles_h * 0.88):
            vy = self.wy - tiles_h / 2
        snap = tpc * 4
        self.view = vx, vy = math.floor(vx / snap) * snap, math.floor(vy / snap) * snap
        orders = [o for o in self._orders()]
        reports = g.player.ai.get("map_reports", {})
        rsig = hash(tuple(sorted((k, v.get("turn", 0) if isinstance(v, dict) else 0) for k, v in reports.items())))
        msig = len(g.__dict__.get("map_marks") or ())
        psig = len(g.__dict__.get("places_taken") or ())
        px, py = (g.player.x // 4, g.player.y // 4) if g.player is not None else (0, 0)
        osig = hash(tuple((o["kind"], tuple(o["src"]), tuple(o["dst"]) if o.get("dst") else None) for o in orders))
        token = "%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%s" % (
            vx, vy, self.zoom, self.cx, self.cy, g.strategic.ticks, g.turn // 120, osig, rsig,
            g.strategic.__dict__.get("rev", 0), msig, psig, int(bool(self.has_map)), px, py, g.seed,
            self.mode or "-")
        sh = self._sheet if self._sheet is not None and self._sheet.token == token else None
        if sh is None:
            sh = sitmap.sheet(g, vx, vy, tiles_w, vw * 5, max(8, int(round(vh * 5 * ar))), self._knows, self.has_map,
                              selected=(self.cx, self.cy), orders=orders)
            sh.token = token
            self._sheet = sh
            sitmap.keep(token, sh)

        def cell(wx, wy):
            return ox + int((wx - vx) / tpc), oy + int((wy - vy) / (tpc * ar))

        def inside(x, y):
            return ox <= x < ox + vw and oy <= y < oy + vh
        if not icons.on():
            # no pictures: the same sheet, a character at a time
            img = sh.img
            bx, by = img.shape[0] // vw, img.shape[1] // vh
            block = img[:vw * bx, :vh * by].reshape(vw, bx, vh, by, 3).mean(axis=(1, 3)).astype(np.uint8)
            con.rgb["bg"][ox:ox + vw, oy:oy + vh] = block
            con.rgb["ch"][ox:ox + vw, oy:oy + vh] = ord(" ")
            _IGLYPH = {"hq": "H", "artillery": "A", "aid": "+", "hospital": "+", "airfield": "✈", "fortress": "F"}
            for it in sh.items:
                if it[0] == "unit":
                    x, y = cell(it[1], it[2])
                    if inside(x, y):
                        con.print(x, y, "O" if it[4] == "armour" else "X", fg=SIDE_COLOR[g.player.side if it[3]
                                  else other_side(g.player.side)], bg=(236, 228, 204))
                elif it[0] == "inst":
                    x, y = cell(it[1], it[2])
                    if inside(x, y):
                        own_i = it[4] if len(it) > 4 else True
                        con.print(x, y, _IGLYPH.get(it[3], "D"),
                                  fg=(40, 140, 75) if own_i else (200, 60, 55), bg=(236, 228, 204))
                elif it[0] == "mark":
                    x, y = cell(it[1], it[2])
                    if inside(x, y):
                        con.print(x, y, "!", fg=(240, 190, 60))
                elif it[0] == "you":
                    x, y = cell(it[1], it[2])
                    if inside(x, y):
                        con.print(x, y, "@", fg=(40, 36, 30), bg=(250, 240, 150))
        # the names of the places, in the map's own hand
        taken = set()
        for it in sorted((it for it in sh.items if it[0] == "name"), key=lambda it: -it[4]):
            if it[4] < self.zoom:                      # (the wider the sheet, the fewer places it names)
                continue
            x, y = cell(it[1], it[2])
            nm = it[3][:16]
            x0 = x - len(nm) // 2
            spot = {(xx, y + 1) for xx in range(x0 - 1, x0 + len(nm) + 1)}
            if inside(x0, y + 1) and inside(x0 + len(nm), y + 1) and not (spot & taken):
                taken |= spot | {(xx, y) for xx, _ in spot} | {(xx, y + 2) for xx, _ in spot}
                con.print(x0, y + 1, nm, fg=(52, 46, 38), bg=(232, 224, 198))
        if icons.on():
            sitmap.register()
            icons.under(con, ox, oy, vw, vh, "sitmap|" + token)
        # the orders on the move: chevrons that march along each arrow
        phase = int(now() * 3)
        for it in sh.items:
            if it[0] == "arrow":
                path = sitmap.arrow_path(it[1], it[2], 9)
                for n, (ax, ay) in enumerate(path):
                    if (n - phase) % 3 == 0:
                        x, y = cell(ax, ay)
                        if inside(x, y):
                            con.print(x, y, "•", fg=(255, 236, 170))
        # an order being chosen: its arrow, from the unit that gets it to the ground under the pencil
        if self.mode and self.src is not None and (self.src.x, self.src.y) != (self.cx, self.cy):
            wd = g.world()
            col = (255, 150, 110) if self.mode == "attack" else (150, 195, 255)
            path = sitmap.arrow_path(wd.cell(self.src.x, self.src.y).hub, wd.cell(self.cx, self.cy).hub, 16)
            for n, (ax, ay) in enumerate(path):
                x, y = cell(ax, ay)
                if inside(x, y):
                    con.print(x, y, "•" if (n - phase) % 4 else "●", fg=col)
        # the pencil
        x, y = cell(self.wx, self.wy)
        if inside(x, y):
            col = (250, 150, 110) if self.mode == "attack" else (140, 190, 250) if self.mode == "move" else (255, 240, 140)
            con.print(x, y, "┼", fg=col)

    def on_click(self, tx, ty, b):
        if b == 3:
            if self.mode:
                self.mode = None
                self.src = None
            else:
                self.app.pop()
            return
        vw, vh = self._view_size()
        if 2 <= tx < 2 + vw and 3 <= ty < 3 + vh and self.view is not None:
            tpc = self.ZOOMS[self.zoom]
            self.wx = self.view[0] + (tx - 2 + 0.5) * tpc
            self.wy = self.view[1] + (ty - 3 + 0.5) * tpc * self._aspect()
            self._point()
            if self.mode and b == 1:
                self._confirm()

    def on_wheel(self, dy):
        self.zoom = max(0, min(len(self.ZOOMS) - 1, self.zoom + (-1 if dy > 0 else 1)))


class GeneratingState:
    def __init__(self, app, theatre, nation, role, setup=None):
        self.app = app
        self.args = (theatre, nation, role)
        self.setup = setup
        self.done = False
        self._seed = random.randrange(9999)

    def render(self, con):
        con.clear()
        th = THEATRES[self.args[0]]
        climate = th.get("climate", "temperate")
        hour = th["date"][3]
        name = "the sea" if th.get("sea") else "snow" if climate == "winter" else \
            "the road in the rain" if climate in ("rain", "storm") else \
            "a ruined street" if climate in ("town", "city_ruins") else \
            "night patrol" if hour >= 21 or hour < 5 else "dawn barrage"
        lines_, cols_ = _scene(name, 0.0, self._seed)
        x0 = (SCREEN_W - SCENE_W) // 2
        for i, (line, row) in enumerate(zip(lines_, cols_)):
            for j, ch in enumerate(line):
                if ch != " ":
                    con.print(x0 + j, 14 + i, ch, fg=row[j])
        msg = f"{th['name']}, {th['date'][0]}. Moving up to the line..."
        con.print((SCREEN_W - len(msg)) // 2, 22, msg, fg=UI_TEXT)
        dots = "." * (1 + int(time.monotonic() * 2) % 3)
        con.print((SCREEN_W - len(dots)) // 2, 24, dots, fg=(180, 160, 110))

    def wants_tick(self):
        return True

    def tick(self):
        if self.done:
            return
        self.done = True
        from .game import Game
        try:
            g = Game(*self.args, setup=self.setup)
        except Exception:
            tb = traceback.format_exc()
            self.app.replace(TextState(self.app, "Something broke", tb.splitlines()))
            return
        setup = self.setup
        if setup is not None and setup.get("face") is not None and g.player is not None:
            from . import looks
            looks.wear(g.player, setup["face"], setup.get("name") or "")
        from . import runcode, runs
        g.run_code = runcode.make(g.seed, self.args[0], self.args[1], self.args[2], setup)
        if g.run_id:
            runs.note(g.run_id, g, code=g.run_code, started=True)
        self.app.replace(BriefingState(self.app, g))

    def on_key(self, key):
        pass


# ====================================================================== the app

class App:
    def __init__(self, font=None):
        from .settings import Settings
        from .packs import load_all as _load_packs, ERRORS as _pack_errors
        _load_packs()
        self.pack_errors = list(_pack_errors)
        self.settings = Settings()
        if font:
            self.settings["font"] = "bitmap"
        self.console = tcod.console.Console(SCREEN_W, SCREEN_H, order="F")
        self.console.__dict__["_ui_console"] = True
        self._battle_console = None
        self.states: list[UIState] = [MainMenuState(self)]
        self.running = True
        self.focused = True
        self.context = None
        self.gfx = None
        self.audio = None
        self._last_kp_period = 0.0
        self._last_kp_digit = 0.0
        # offscreen rendering (tests/screenshots) still needs a tileset
        from . import fonts
        self.tileset = fonts.make_tileset(self.settings["font"], 10, 20) if self.settings["font"] == "ttf" \
            else fonts.bitmap_tileset()
        from .preload import start as _preload
        self._preload_thread = _preload(self.settings)

    @property
    def show_numbers(self):
        return self.settings.get("show_numbers", False)

    @show_numbers.setter
    def show_numbers(self, v):
        self.settings["show_numbers"] = bool(v)
        self.settings.save()

    def push(self, st):
        self.states.append(st)
        if self.settings.get("screen_reader"):
            from . import screenreader
            name = type(st).__name__.replace("State", "")
            title = getattr(st, "title", None) or name
            screenreader.screen(str(title))

    def pop(self):
        if self.states:
            self.states.pop()
        if not self.states:
            self.running = False
        elif self.states:
            rst = getattr(self.states[-1], "reset_realtime_clock", None)
            if callable(rst):
                rst()

    def replace(self, st):
        if self.states:
            self.states.pop()
        self.states.append(st)

    def reset_to_menu(self):
        self.states = [MainMenuState(self)]

    def quit(self):
        self.running = False

    def start_game(self, theatre, nation, role, setup=None):
        setup = dict(setup or {})
        setup.setdefault("battlefield", self.settings.get("battlefield", "large"))
        setup.setdefault("reality_radius", self.settings.get("reality_radius", 240))
        setup.setdefault("sim_scale", self.settings.get("sim_scale", 1))
        setup.setdefault("stream_margin", self.settings.get("stream_margin", 64))
        setup.setdefault("difficulty", self.settings.get("difficulty", "veteran"))
        setup.setdefault("difficulty_custom", dict(self.settings.get("difficulty_custom") or {}))
        setup.setdefault("ironman", bool(self.settings.get("ironman")))
        from . import runs as _runs
        setup.setdefault("run_id", _runs.new_id())
        if setup.get("run_code"):
            from .runcode import parse as _parse_code
            parsed = _parse_code(setup["run_code"]) or {}
            for k, v in parsed.items():
                setup.setdefault(k, v)
            setup.pop("run_code", None)
        if not self.settings.get("seen_intro", False):
            self.settings["seen_intro"] = True
            self.settings.save()
        self.push(GeneratingState(self, theatre, nation, role, setup))

    def current_game(self):
        for st in reversed(self.states):
            if isinstance(st, PlayState):
                return st.game
        return None

    # ---------------------------------------------------------------- toggles
    def toggle_sprites(self):
        if self.gfx is None:
            return
        order = ("sprites", "counters", "ascii")
        cur = self.gfx.display_mode()
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else "sprites"
        try:
            self.gfx.set_display_mode(nxt)
        except Exception:
            self.settings["display_mode"] = "ascii"
            self.settings["sprites"] = False
            nxt = "ascii"
        g = self.current_game()
        if g is not None:
            lbl = {"sprites": "sprites", "counters": "counters (wargame chits)", "ascii": "ASCII"}[nxt]
            g.msg(f"Graphics: {lbl} (F2)", "system")

    def toggle_sound(self):
        on = self.settings.toggle("sound")
        if self.audio is not None:
            self.audio.set_enabled(on)
        g = self.current_game()
        if g is not None:
            g.msg(f"Sound {'on' if on else 'off'} (F3)", "system")

    def toggle_font(self):
        self.settings["font"] = "bitmap" if self.settings["font"] == "ttf" else "ttf"
        self.settings.save()
        if self.gfx is not None:
            self.gfx.check_resize(force=True)

    # ---------------------------------------------------------------- main loop
    def _window_size(self):
        w, h = 1440, 900
        try:
            import tcod.sdl.video as V
            get_displays = getattr(V, "get_displays", None)
            disp = get_displays()[0] if callable(get_displays) else None
            bounds = (getattr(disp, "usable_bounds", None) or getattr(disp, "bounds", None)) if disp is not None else None
            if bounds:
                bw, bh = bounds[2], bounds[3]
                w = min(1600, int(bw * 0.92))
                h = min(1000, int(bh * 0.9))
        except Exception:
            pass
        return w, h

    def _console_for(self, st):
        if (self.gfx is not None and isinstance(st, PlayState)
                and self.settings.get("widescreen_view", True)):
            self.gfx.check_resize()
            cols, rows = self.gfx.cols, self.gfx.rows
            if (cols, rows) != (SCREEN_W, SCREEN_H):
                bc = self._battle_console
                if bc is None or bc.width != cols or bc.height != rows:
                    bc = tcod.console.Console(cols, rows, order="F")
                    bc.__dict__["_ui_console"] = True
                    self._battle_console = bc
                return bc
        return self.console

    def run(self):
        w, h = self._window_size()
        flags = tcod.context.SDL_WINDOW_RESIZABLE
        hidpi = getattr(tcod.context, "SDL_WINDOW_ALLOW_HIGHDPI", 0)
        with tcod.context.new(width=w, height=h, tileset=self.tileset, title=f"{TITLE} - {SUBTITLE}",
                              vsync=True, sdl_window_flags=flags | hidpi) as ctx:
            self.context = ctx
            try:
                if ctx.sdl_window is not None:
                    ctx.sdl_window.start_text_input()
            except Exception:
                pass
            from .gfx import Graphics
            self.gfx = Graphics(ctx, self.settings)
            try:
                from .audio import Audio
                self.audio = Audio(self.settings)
            except Exception:
                self.audio = None
            while self.running and self.states:
                st = self.states[-1]
                con = self._console_for(st)
                try:
                    st.render(con)
                    from . import anim as _anim
                    from .constants import PANEL_W as _PANEL_W
                    _anim.interface(con, st, self.settings, max(40, con.width - _PANEL_W))
                    layers = getattr(st, "layers", None)
                    overlay = getattr(st, "overlay", None)
                    if self.settings.get("colorsafe"):
                        from .colorsafe import apply as _colorsafe
                        _colorsafe(con)
                        if overlay is not None:
                            _colorsafe(overlay)
                        if layers:
                            for lay in layers:
                                if hasattr(lay, "fg") and getattr(lay, "rgba", None) is None:
                                    _colorsafe(lay)
                    if self.settings.get("high_contrast"):
                        from .contrast import apply as _contrast
                        _contrast(con)
                        if overlay is not None:
                            _contrast(overlay)
                        if layers:
                            for lay in layers:
                                if hasattr(lay, "rgb") and getattr(lay, "rgba", None) is None:
                                    _contrast(lay)
                except Exception:
                    tb = traceback.format_exc()
                    con.clear()
                    for i, line in enumerate(tb.splitlines()[-40:]):
                        con.print(0, i, line[:con.width], fg=(255, 120, 120))
                    layers = overlay = None
                    self._log_error(tb)
                self.gfx.present(con, layers, overlay, getattr(st, "map_offset", None))
                g = self.current_game()
                from . import translate
                translate.ACTIVE_SIDE = g.player.side if g is not None and g.player is not None else None
                translate.ACTIVE_MODE = self.settings.get("translate", "own")
                translate.PLAYER = g.player if g is not None else None
                if self.audio is not None:
                    try:
                        self.audio.update(g)
                        self.audio.music_update(*self._music_context())
                    except Exception:
                        self._log_error(traceback.format_exc())
                wt = getattr(st, "wants_tick", None)
                ticking = bool(callable(wt) and wt())
                pending_audio = self.audio is not None and self.audio.busy()
                timeout = 0.015 if ticking else (0.03 if pending_audio else 0.25)
                fi = getattr(st, "frame_interval", None)
                if timeout > 0.1 and self.focused and callable(fi):
                    fv = fi()
                    if isinstance(fv, (int, float)):
                        timeout = min(timeout, float(fv))      # the battlefield stirs while you think (anim.py)
                for event in E.wait(timeout):
                    self.dispatch(event)
                    if not self.running:
                        break
                if self.states:
                    top_st = self.states[-1]
                    t_fn = getattr(top_st, "tick", None)
                    tw_fn = getattr(top_st, "wants_tick", None)
                    if callable(t_fn) and callable(tw_fn) and tw_fn():
                        try:
                            t_fn()
                        except Exception:
                            tb = traceback.format_exc()
                            self._log_error(tb)
                            g = self.current_game()
                            if g is not None:
                                g.msg("An error occurred (see ~/.fogofwar/error.log). The war goes on.", "system")
                            top = self.states[-1]
                            sa = getattr(top, "stop_auto", None)
                            if callable(sa):
                                sa()
                            if os.environ.get("FOW_DEBUG"):
                                raise
            if self.audio is not None:
                self.audio.close()
        g = self.current_game()
        if g is not None and not g.game_over:
            try:
                g.save()
            except Exception:
                pass

    def _music_context(self):
        """What the music should be doing: the screen that's up, and whose army it's about."""
        for st in reversed(self.states):
            name = type(st).__name__
            g = getattr(st, "game", None)
            nation = getattr(g, "player_nation", None) or getattr(getattr(g, "player", None), "nation", None)
            if name == "GameOverState":
                return "death", nation
            if name == "MemorialState":
                return "memorial", None
            if isinstance(st, PlayState):
                return "play", nation
            if name == "BriefingState":
                return "briefing", nation
            if isinstance(st, GeneratingState):
                return "briefing", st.args[1]
        return "title", None

    def _log_error(self, tb):
        """error.log in the save folder: when, which build, and the traceback - the same error over and over (a
        sound that fails every frame) is written once a minute, not hundreds of times."""
        try:
            import time as _t
            from .game import SAVE_DIR
            key = tb.strip().splitlines()[-1] if tb.strip() else ""
            seen = self.__dict__.setdefault("_errors_seen", {})
            now = _t.time()
            if now - seen.get(key, 0) < 60:
                return
            seen[key] = now
            os.makedirs(SAVE_DIR, exist_ok=True)
            with open(os.path.join(SAVE_DIR, "error.log"), "a") as f:
                f.write(f"--- {_t.strftime('%Y-%m-%d %H:%M:%S')}  (build {_build()}, started "
                        f"{_t.strftime('%H:%M', _t.localtime(_STARTED))})\n{tb}\n")
        except OSError:
            pass

    def _cell(self, event):
        x, y = event.position
        if self.gfx is not None:
            return self.gfx.pixel_to_cell(x, y)
        return float(x), float(y)

    def dispatch(self, event):
        if not self.states:
            return
        st = self.states[-1]
        if isinstance(event, E.WindowEvent) and event.type in ("WindowFocusLost", "WindowFocusGained", "WindowMinimized", "WindowRestored"):
            self.focused = event.type in ("WindowFocusGained", "WindowRestored")
            for state in self.states:
                rst = getattr(state, "reset_realtime_clock", None)
                if callable(rst):
                    rst()
            return
        if isinstance(event, E.Quit):
            g = self.current_game()
            if g is not None and not g.game_over:
                try:
                    g.save()
                except Exception:
                    pass
            self.running = False
            return
        try:
            if isinstance(event, E.KeyDown):
                if event.sym == E.KeySym.F2:
                    return self.toggle_sprites()
                if event.sym == E.KeySym.F3:
                    return self.toggle_sound()
                if event.sym == E.KeySym.F4:
                    return self.toggle_font()
                if event.sym == E.KeySym.KP_PERIOD:
                    self._last_kp_period = time.time()
                if event.sym in KEYPAD_DIGITS:
                    self._last_kp_digit = time.time()
                if event.sym in SPECIAL_KEYS:
                    shift = bool(event.mod & E.Modifier.SHIFT)
                    k = Key(sym=event.sym, shift=shift)
                    k.ctrl = bool(event.mod & (E.Modifier.CTRL | E.Modifier.GUI | E.Modifier.ALT))
                    st.on_key(k)
                elif (event.mod & E.Modifier.CTRL) and ord("a") <= int(event.sym) <= ord("z"):
                    shift = bool(event.mod & E.Modifier.SHIFT)
                    ch = chr(int(event.sym)).upper() if shift else chr(int(event.sym))
                    k = Key(char=ch, shift=shift)
                    k.ctrl = True
                    st.on_key(k)
            elif isinstance(event, E.TextInput):
                from .search import typing_in
                for ch in event.text:
                    if not self.states:
                        break
                    st = self.states[-1]
                    if ch == " ":
                        continue
                    if ch.isdigit() and not typing_in(st) and time.time() - self._last_kp_digit < 0.2:
                        continue    # (the number pad's digit was a step already; the top row's are keys: a
                        #             mark on the map, a seed, a way up at the briefing)
                    if ch == "." and time.time() - self._last_kp_period < 0.2:
                        continue
                    if isinstance(st, PlayState) and not st.popups and st.inv_screen is None and \
                            not typing_in(st) and hasattr(self, "settings"):
                        from . import keybinds
                        ch = keybinds.remap(self.settings, ch)
                    st.on_key(Key(char=ch))
            elif isinstance(event, E.MouseMotion):
                mm = getattr(st, "on_mouse_motion", None)
                if callable(mm):
                    x, y = self._cell(event)
                    if not isinstance(st, PlayState):
                        x, y = math.floor(x), math.floor(y)
                    mm(x, y)
            elif isinstance(event, E.MouseButtonDown):
                oc = getattr(st, "on_click", None)
                if callable(oc):
                    x, y = self._cell(event)
                    if x >= 0 and y >= 0:
                        if not isinstance(st, PlayState):
                            x, y = math.floor(x), math.floor(y)
                        oc(x, y, int(event.button))
            elif isinstance(event, E.MouseButtonUp):
                orel = getattr(st, "on_release", None)
                if callable(orel):
                    x, y = self._cell(event)
                    orel(x, y, int(event.button))
            elif isinstance(event, E.MouseWheel):
                ow = getattr(st, "on_wheel", None)
                if callable(ow):
                    if isinstance(st, PlayState):
                        mods = E.get_modifier_state() if hasattr(E, "get_modifier_state") else 0
                        ow(int(event.y), dx=int(event.x), shift=bool(mods & E.Modifier.SHIFT))
                    else:
                        ow(int(event.y))
        except Exception:
            tb = traceback.format_exc()
            g = self.current_game()
            if g is not None:
                g.msg("An error occurred (see ~/.fogofwar/error.log). The war goes on.", "system")
            self._log_error(tb)
            if os.environ.get("FOW_DEBUG"):
                raise
