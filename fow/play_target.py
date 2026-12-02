"""Targeting, throwing, looking, peeking, placing and firing modes for PlayState."""
from __future__ import annotations

import math
import time

from typing import TYPE_CHECKING, Callable, TypedDict

import tcod.event as E

from . import actions as A
from . import tiles as T
from .combat import estimate_hit
from .constants import UI_DIM
from .render import Popup
from .senses import player_can_see_actor

if TYPE_CHECKING:
    from .ai import Squad
    from .entities import Actor, Item, Vehicle
    from .game import Game
    from .render import Camera
    from .ui import App


class PendingMode(TypedDict, total=False):
    item: Item
    cb: Callable[[tuple[int, int]], object]
    mg: bool
    kind: str
    side: int
    props: list[tuple[int, int]]
    prop_i: int
    squads: list[Squad]
    label: str
    targets: list[Actor | Vehicle]
    idx: int


TARGET_SORT_MODES = ("threat", "closest", "easiest", "wounded", "officers", "vehicles")
TARGET_SORT_LABEL = {
    "threat": "most dangerous",
    "closest": "nearest",
    "easiest": "best shot",
    "wounded": "wounded",
    "officers": "leaders/spec",
    "vehicles": "vehicles",
}


class PlayTargetMixin:
    """Cursor and targeting modes extracted from PlayState."""
    if TYPE_CHECKING:
        app: App
        game: Game
        cam: Camera
        mode: str
        cursor: tuple[int, int] | None
        pending: PendingMode | None
        look_t: float
        popups: list[Popup]
        cook: int
        view_z: int | None
        def act(self, cost: int | None) -> bool: ...
        def view_z_now(self) -> int: ...
        def shift_view_z(self, dz: int, announce: bool = True) -> None: ...
        def reset_view_z(self) -> None: ...
        def start_travel(self, tx: int, ty: int, then: object = None, stop_short: int = 0, allow_unsafe: bool = False) -> bool: ...
        def push_popup(self, pop: Popup) -> None: ...
        def open_popup(self, pop: Popup, callback: Callable[..., object], cancel: Callable[..., object] | None = None) -> None: ...
        def _screen_anchor(self) -> tuple[int, int]: ...
        def stop_auto(self, msg: str | None = None) -> None: ...
        def park_view(self) -> None: ...
        def recenter(self) -> None: ...
        def pan(self, dx_tiles: float, dy_tiles: float) -> None: ...
        def zoom(self, steps: int, at_mouse: bool = True) -> None: ...
        def cycle_mode(self) -> None: ...
        def cmd_help(self) -> None: ...
        def cmd_reload(self) -> object: ...
        def _view_size(self, con: object = None) -> tuple[int, int]: ...
        def _view_tiles(self, gfx: object) -> tuple[int, int]: ...
        def _fire_mission_round(self) -> object: ...
        def _crew_fire(self, v: Vehicle, x: int, y: int, mg: bool) -> object: ...
        def order_plan(self, pend: object = None, cursor: tuple[int, int] | None = None) -> dict[str, object] | None: ...
        def _order_plan_key(self, key: object) -> bool: ...
        def _order_plan_step(self, cursor: tuple[int, int]) -> None: ...
        def _order_plan_commit(self, cursor: tuple[int, int]) -> None: ...
        def _order_plan_back(self) -> None: ...
        def describe_tile(self, x: int, y: int) -> str: ...
        def _nearby_key(self, key: object) -> None: ...
        def _open_orders_menu(self) -> None: ...
        def _open_command_menu(self) -> None: ...
        def _mark_spot(self, pos: tuple[int, int], kind: str) -> None: ...
        def _order_point_cb(self, cursor: tuple[int, int]) -> None: ...
        def _vehicle_fire_warn(self, v: Vehicle, tx: int, ty: int) -> None: ...

    def enter_mode(self, mode, cursor, pending=None):
        self.mode = mode
        self.cursor = cursor
        self.pending = pending or {}
        self.look_t = time.monotonic()

    def _cycle_target_sort(self):
        st = getattr(self.app, "settings", None)
        cur = (st.get("target_sort", "threat") if st is not None else "threat")
        if cur not in TARGET_SORT_MODES:
            cur = "threat"
        nxt = TARGET_SORT_MODES[(TARGET_SORT_MODES.index(cur) + 1) % len(TARGET_SORT_MODES)]
        if st is not None:
            st["target_sort"] = nxt
            st.save()
        self.target_list = self.visible_targets()
        self.target_idx = 0
        if self.target_list:
            t = self.target_list[0]
            self.cursor = (t.x, t.y)
        self.game.msg(f"Target sort: {TARGET_SORT_LABEL[nxt]}.", "info")

    def mode_key(self, key):
        from . import marks as MK
        g = self.game
        if key.sym == E.KeySym.F1 or key.char == "?":
            return self.cmd_help()                  # (the mode stays: help opens on the section for it)
        if self.mode == "nearby":
            return self._nearby_key(key)
        mv = key.move()
        if getattr(key, "ctrl", False) and mv:
            gfx = getattr(self.app, "gfx", None)
            wv, hv = self._view_tiles(gfx) if gfx is not None else self._view_size()
            return self.pan(mv[0] * wv * 0.25, mv[1] * hv * 0.25)
        if key.sym == E.KeySym.F5:
            self.minimap = not self.minimap
            return
        if key.char in ("+", "="):
            return self.zoom(1)
        if key.char == "-":
            return self.zoom(-1)
        if self.mode in ("look", "target", "throw") and key.char in ("]", "[", "<", ">"):
            dz = 1 if key.char in ("]", "<") else -1
            self.shift_view_z(dz, announce=False)
            self.look_t = time.monotonic()
            return
        if key.sym == E.KeySym.HOME:
            self.recenter()
            if self.cursor is not None:
                p = g.player
                self.cursor = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
            return
        if key.sym == E.KeySym.ESCAPE:
            if self.mode == "look":
                self.park_view()          # the view stays where you were looking (Home to come back)
            self.view_z = None
            self.mode = "normal"
            self.cursor = None
            self.pending = None
            return
        if self.mode == "look" and key.char in ("0",) + tuple(MK.KEY):
            if self.cursor is None:
                return
            x, y = self.cursor
            if key.char == "0":
                n = MK.clear_at(g, x, y)
                g.msg(f"You rub out {n} mark{'s' if n != 1 else ''}." if n else "Nothing marked there.", "info")
            else:
                MK.announce(g, x, y, MK.KEY[key.char], g.player)
            return
        if self.mode in ("place", "peek") and mv:
            p = g.player
            self.cursor = (p.x + mv[0], p.y + mv[1])
            return self.mode_confirm()
        if mv:
            if self.cursor is None:
                return
            step = 5 if key.is_run() else 1
            cx, cy = self.cursor
            self.cursor = (max(0, min(g.map.w - 1, cx + mv[0] * step)), max(0, min(g.map.h - 1, cy + mv[1] * step)))
            self.look_t = time.monotonic()
            return
        if key.sym == E.KeySym.TAB and self.mode == "target":
            self.cycle_target(-1 if key.shift else 1)
            return
        if key.char == "s" and self.mode == "target":
            self._cycle_target_sort()
            return
        pend_now = self.pending
        if key.char == "s" and self.mode == "order_target" and pend_now is not None and pend_now.get("kind"):
            pl = self.order_plan()
            if pl is not None and pl.get("kind") == "flank" and pl.get("other"):
                side_v = pl.get("side")
                if isinstance(side_v, int):
                    pend_now["side"] = -side_v       # the other way round
            return
        if key.sym == E.KeySym.TAB and self.mode == "order_target" and pend_now is not None and pend_now.get("props"):
            # step the cursor through the proposed places (the objectives, the enemy positions you know of)
            props = pend_now["props"]
            i = pend_now.get("prop_i", -1) + (-1 if key.shift else 1)
            pend_now["prop_i"] = i % len(props)
            pt = props[i % len(props)]
            self.cursor = (int(pt[0]), int(pt[1]))
            return
        if key.sym in (E.KeySym.RETURN, E.KeySym.KP_ENTER) or key.char in ("f", "t") and self.mode in ("target", "throw") \
                or key.char in ("*", "w") and self.mode == "overwatch_target" \
                or key.char == "." and self.mode != "look":
            return self.mode_confirm()
        if key.char == "w" and self.mode == "target":
            from . import overwatch as _OW
            cur = self.cursor
            pend = self.pending or {}
            self.mode, self.cursor, self.pending = "normal", None, None
            if cur is not None and _OW.set_watch(g, g.player, cur[0], cur[1],
                                                 z=self.view_z_now() if hasattr(self, "view_z_now") else g.player.z,
                                                 mg=bool(pend.get("mg"))):
                return self.act(100)
            return
        if key.char == "S" and self.mode == "target":
            cur = self.cursor
            pend = self.pending or {}
            self.mode, self.cursor, self.pending = "normal", None, None
            if cur is not None:
                return self.suppress_fire_at(cur[0], cur[1], pend)
            return
        if key.char == "a" and self.mode == "target":
            return self.aim()
        if key.char == "A" and self.mode == "target":
            return self.aim(then_fire=True)
        if key.char == "F" and self.mode == "target":
            self.cycle_mode()
            return
        if key.char == "%" and self.mode == "target":
            self.app.show_numbers = not self.app.show_numbers
            return
        if key.char == "c" and self.mode == "throw":
            it = (self.pending or {}).get("item")
            if it is not None and (it.t.get("launch") or it.t.kind != "grenade"):
                g.msg("You can't cook that — just aim and release.", "info")
                return
            self.cook = (self.cook + 1) % 4
            g.msg(f"You'll hold it {self.cook} second{'s' if self.cook != 1 else ''} before throwing." if self.cook
                  else "You'll throw it straight away.", "info")
            return
        if key.char in ("x", ";") and self.mode == "look":
            self.park_view()
            self.view_z = None
            self.mode = "normal"
            self.cursor = None

    def mode_confirm(self):
        g = self.game
        mode = self.mode
        cursor = self.cursor
        pend = self.pending or {}
        self.mode = "normal"
        self.cursor = None
        self.pending = None
        if cursor is None:
            return
        if mode == "target":
            return self.fire_at(*cursor, pend)
        if mode == "throw":
            it = pend.get("item")
            if it is not None and it in g.player.inv:
                cook = self.cook
                self.cook = 0
                return self.act(A.throw(g, g.player, it, cursor[0], cursor[1], cook))
        if mode == "peek":
            p = g.player
            dx, dy = cursor[0] - p.x, cursor[1] - p.y
            c = A.peek(g, p, dx, dy) if max(abs(dx), abs(dy)) == 1 else None
            if c is None:
                g.msg("There's nothing to lean out into that way - it's solid.", "info")
                return
            from .senses import direction_word
            m = g.map
            what = "out of the window" if T.WINDOW[m.t[cursor[0], cursor[1]]] else \
                "over the top" if not m.walk[cursor[0], cursor[1]] else f"round to the {direction_word(dx, dy)}"
            g.msg(f"You lean {what}, keeping most of yourself behind cover. (q or moving: back in)", "info")
            return self.act(c)
        if mode == "place":
            it = pend.get("item")
            p = g.player
            if it is not None and it in p.inv and max(abs(cursor[0] - p.x), abs(cursor[1] - p.y)) == 1:
                return self.act(A.place_charge(g, p, it, cursor[0], cursor[1]))
            g.msg("You can only place a charge right next to you.", "info")
            return
        if mode == "order_target":
            cb = pend.get("cb")
            from . import maneuver as _mv
            shown = self.order_plan(pend, cursor)
            if shown is not None:
                # the plan stays pencilled on the ground while it is carried out
                ls = g.__dict__.get("landscape")
                self._plan_given = dict(plan=shown, origin=ls.origin if ls is not None and ls.frame is g.map else (0, 0),
                                        until=g.turn + 240)
            if _mv.base_kind(pend.get("kind")) == "flank":
                pl = shown
                for sq in pend.get("squads") or ():
                    # (the way round the player was shown is the way the order asks for)
                    sq.__dict__.setdefault("rep", {})["flank_side"] = pl["side"] if pl else pend.get("side")
            if cb:
                cb(cursor)
        if mode == "radio_target":
            cb = pend.get("cb")
            if cb:
                cb(cursor)
        if mode == "flare_target":
            return self.act(A.fire_flare(g, g.player, cursor[0], cursor[1]))
        if mode == "overwatch_target":
            from . import overwatch as _OW
            if _OW.set_watch(g, g.player, cursor[0], cursor[1],
                             z=self.view_z_now() if hasattr(self, "view_z_now") else g.player.z,
                             mg=bool(pend.get("mg"))):
                return self.act(100)
            return
        if mode == "look":
            # Enter while looking: walk there (finding a way through what you haven't seen)
            self.mode = "normal"
            self.cursor = None
            return self.start_travel(cursor[0], cursor[1])

    def visible_targets(self):
        g = self.game
        p = g.player
        m = g.map
        from .senses import los_clear
        st = getattr(self.app, "settings", None) or {}
        mode = st.get("target_sort", "threat")
        if mode not in TARGET_SORT_MODES:
            mode = "threat"
        los_first = bool(st.get("target_los_first", True))
        downed_last = bool(st.get("target_ignore_downed", True))
        ox, oy = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
        pz = 0 if p.vehicle is not None else p.z
        high = p.vehicle is not None
        ts: list[Actor | Vehicle] = [a for a in g.actors if a.side != p.side and not a.ai.get("civilian") and a.alive and a.state == "ok" and a.vehicle is None
                                     and player_can_see_actor(g, a)]
        ts.extend(v for v in g.vehicles if v.side != p.side and not v.dead
                  and any(m.in_bounds(cx, cy) and m.visible[cx, cy] for cx, cy in v.cells()))
        pw = p.weapon if p.vehicle is None else None
        can_at = p.vehicle is not None or (pw is not None and pw.t.cat in ("at_launcher", "at_disposable", "at_rifle"))
        fired_on = p.ai.get("fired_on")
        fo_pos = (fired_on[0], fired_on[1]) if (fired_on and g.turn - fired_on[2] <= 20) else None

        def _threat_score(e, d2):
            d = math.sqrt(d2)
            is_v = getattr(e, "vt", None) is not None
            if is_v:
                sc = 40.0 + (28.0 if e.vt.main else 12.0) + (20.0 if can_at else -25.0)
                if getattr(e, "abandoned", False):
                    sc -= 50.0
                return sc - d * 0.45
            sc = 25.0
            w = getattr(e, "weapon", None)
            cat = w.t.cat if (w is not None and w.t.kind == "gun") else ""
            if cat in ("hmg", "lmg"):
                sc += 34.0
            elif cat in ("sniper", "at_launcher", "at_disposable", "flamethrower"):
                sc += 30.0
            elif cat == "smg":
                sc += 22.0 if d < 16 else 10.0
            elif cat in ("rifle", "assault", "carbine"):
                sc += 14.0
            elif cat == "pistol":
                sc += 6.0
            else:
                sc -= 10.0
            if fo_pos is not None and math.hypot(e.x - fo_pos[0], e.y - fo_pos[1]) <= 4.0:
                sc += 28.0                                  # shooting at us right now
            if getattr(e, "fired_turn", -999) >= g.turn - 4:
                sc += 12.0
            if getattr(e, "suppression", 0) > 65:
                sc -= 10.0
            return sc - d * 0.65

        def _officer_score(e, d2):
            if getattr(e, "vt", None) is not None:
                return 5.0 - math.sqrt(d2) * 0.1
            role = getattr(e, "role", "")
            pri = {"officer": 90, "nco": 72, "radioman": 68, "sniper": 65,
                   "hmg_gunner": 62, "lmg_gunner": 58, "at_soldier": 55,
                   "flamethrower": 54, "mortarman": 50, "medic": 35}.get(role, 20)
            if getattr(e, "squad", None) is not None and e.squad.leader is e:
                pri += 15
            return pri - math.sqrt(d2) * 0.4

        def _wounded_score(e, d2):
            if getattr(e, "vt", None) is not None:
                hp_frac = max(0.0, min(1.0, e.hp / max(1.0, float(e.vt.hp))))
                return (1.0 - hp_frac) * 100.0 - math.sqrt(d2) * 0.3
            b = e.body
            worst = min(b.hp[k] / max(1.0, b.max[k]) for k in b.hp)
            hurt = (1.0 - worst) * 85.0 + min(40.0, b.bleed_rate() * 40.0) + getattr(e, "suppression", 0) * 0.25
            return hurt - math.sqrt(d2) * 0.3

        def _easiest_score(e, d2):
            if p.vehicle is None and pw is not None and pw.t.kind == "gun":
                if getattr(e, "vt", None) is not None:
                    return (0.65 if can_at else 0.08) - math.sqrt(d2) * 0.005
                try:
                    return estimate_hit(g, p, pw, e)
                except Exception:
                    pass
            return 1.0 / (1.0 + math.sqrt(d2))

        def _sort_key(e):
            is_v = getattr(e, "vt", None) is not None
            d2 = (e.x - ox) ** 2 + (e.y - oy) ** 2
            downed = 1 if (downed_last and getattr(e, "downed", False)) else 0
            if los_first:
                clear = 0 if los_clear(g, ox, oy, e.x, e.y, high=high or is_v,
                                       z0=pz, z1=0 if is_v else getattr(e, "z", 0)) else 1
            else:
                clear = 0
            if mode == "closest":
                return (downed, clear, d2)
            if mode == "threat":
                return (downed, clear, -_threat_score(e, d2), d2)
            if mode == "easiest":
                return (downed, clear, -_easiest_score(e, d2), d2)
            if mode == "wounded":
                return (downed, clear, -_wounded_score(e, d2), d2)
            if mode == "officers":
                return (downed, clear, -_officer_score(e, d2), d2)
            if mode == "vehicles":
                return (downed, clear, 0 if is_v else 1, -_threat_score(e, d2), d2)
            return (downed, clear, d2)

        ts.sort(key=_sort_key)
        return ts

    def captive_blocks(self, what="that"):
        """A prisoner under guard doesn't get to pick up a rifle; out of his sight, it's an escape."""
        g = self.game
        p = g.player
        if p.state != "captive":
            return False
        pw = g.__dict__.get("pow") or {}
        guard = next((a for a in g.actors if a.id == pw.get("guard") and a.active), None)
        if guard is not None and max(abs(guard.x - p.x), abs(guard.y - p.y)) <= 10 and \
                g.map.visible[guard.x, guard.y]:
            g.msg("The guard's rifle is on you. Not now.", "warn")
            return True
        # nobody watching: this is the escape
        p.state = "ok"
        g.pow = None
        g.msg("You're armed again - and a prisoner no longer, if you can get away with it.", "warn")
        return False

    def begin_target(self, mg=False):
        g = self.game
        p = g.player
        if self.captive_blocks():
            return
        if p.vehicle is not None and p.vehicle.vt.aa and p.vehicle.player_crewed:
            from . import aboard as AB
            tg = AB.aa_targets(g, p.vehicle)
            if tg:
                opts = []
                for ac, d in tg[:8]:
                    how = {"dive": "diving", "strafe": "strafing", "bomb": "bombing", "torpedo": "torpedo run",
                           "kamikaze": "COMING STRAIGHT IN"}.get(getattr(ac, "kind", ac.mode), ac.mode)
                    opts.append((f"{ac.at.name} - {how}, {int(d * 2)} m", ac, (250, 170, 120), True))
                self.open_popup(Popup("Fire at", opts, self._screen_anchor()),
                                lambda ac: self.act(AB.fire_aa(g, p, p.vehicle, ac)) if ac is not None else None)
                return
        if not mg and g.support is not None and g.support.fires.player_mission(g) is not None and \
                not self.visible_targets():
            return self._fire_mission_round()          # nothing to shoot at here: f fires the mission
        if p.vehicle is not None:
            v = p.vehicle
            if not v.player_crewed:
                g.msg("You can't fire from here.", "info")
                return
            from . import crew as C
            ok, why = C.can(v, "mg" if mg else "main")
            if not ok:
                g.msg(why + " (e to change seats)", "info")
                return
        else:
            w = p.weapon
            if w is None or w.t.kind != "gun":
                g.msg("You have nothing to shoot with. (w to wield something)", "info")
                return
            if w.jammed:
                g.msg(f"Your {w.t.name} is jammed! (r to clear it)", "warn")
                return
            if w.loaded <= 0 and w.t.cat not in ("mortar",):
                if p.ammo_for(w) is not None:
                    return self.cmd_reload()
                g.msg(f"Your {w.t.name} is empty and you have nothing to load it with.", "warn")
                return
        self.target_list = self.visible_targets()
        self.target_idx = 0
        if self.target_list:
            t = self.target_list[0]
            cur = (t.x, t.y)
        else:
            ox, oy = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
            # Snap to nearest recent last-seen ghost within reach so players can immediately suppress it
            from . import tactical_preview as _TP
            max_r = (p.vehicle.mount.rng if (p.vehicle is not None and p.vehicle.mount is not None) else
                     (p.weapon.t.rng * 1.5 if (p.weapon is not None and p.weapon.t.kind == "gun") else 40))
            ghosts = [gh for gh in _TP.last_seen_ghosts(g) if math.hypot(gh["x"] - ox, gh["y"] - oy) <= max_r]
            if ghosts:
                ghosts.sort(key=lambda gh: (gh["age"] // 15, (gh["x"] - ox) ** 2 + (gh["y"] - oy) ** 2))
                cur = (ghosts[0]["x"], ghosts[0]["y"])
                g.msg(f"No enemy in sight — cursor on last-seen {ghosts[0]['label']} ({ghosts[0]['age']}s ago). S: suppress.", "info")
            else:
                cur = (ox, oy)
        self.enter_mode("target", cur, {"mg": mg})

    def cycle_target(self, d):
        fresh = self.visible_targets()
        if not fresh:
            # No live targets: cycle recent last-seen enemy ghosts
            g = self.game
            p = g.player
            ox, oy = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
            from . import tactical_preview as _TP
            ghosts = _TP.last_seen_ghosts(g)
            if not ghosts:
                self.target_list = []
                return
            ghosts.sort(key=lambda gh: ((gh["x"] - ox) ** 2 + (gh["y"] - oy) ** 2, gh["age"]))
            pts = [(gh["x"], gh["y"]) for gh in ghosts]
            if self.cursor in pts:
                idx = (pts.index(self.cursor) + d) % len(pts)
            else:
                idx = 0 if d >= 0 else len(pts) - 1
            self.cursor = pts[idx]
            return
        cur = self.target_list[self.target_idx] if self.target_list and 0 <= self.target_idx < len(self.target_list) else None
        self.target_list = fresh
        if cur in fresh:
            self.target_idx = (fresh.index(cur) + d) % len(fresh)
        else:
            self.target_idx = 0 if d >= 0 else len(fresh) - 1
        t = self.target_list[self.target_idx]
        self.cursor = (t.x, t.y)

    def _aim_lines(self, w, tgt, x, y):
        """How good your aim is on him, what another moment would buy, and what it costs."""
        from .combat import AIM_WORD, aim_level, aim_time, max_aim
        g = self.game
        p = g.player
        out = []
        lvl = aim_level(p, x, y)
        mx = max_aim(p, w.t)
        spd = max(1, p.speed())
        shot = (w.t.burst_cost if w.mode_name == "auto" else w.t.shot_cost) / spd
        if lvl < mx:
            keep = (p.aim_target, p.aim_turns)
            p.aim_target, p.aim_turns = (x, y), lvl + 1
            nxt = estimate_hit(g, p, w, tgt)
            p.aim_target, p.aim_turns = (x, y), mx
            best = estimate_hit(g, p, w, tgt)
            p.aim_target, p.aim_turns = keep
            t1 = aim_time(p, w.t, game=g, tx=x, ty=y) / spd
            num = self.app.show_numbers
            out.append((f"{AIM_WORD[lvl].capitalize()} - f fires ({shot:.1f}s)", (200, 210, 170)))
            out.append((f"a: {AIM_WORD[lvl + 1]}" + (f" ~{int(nxt * 100)}%" if num else "") + f" (+{t1:.1f}s)",
                        UI_DIM))
            if mx > lvl + 1:
                out.append((f"A: {AIM_WORD[mx]}, then fire" + (f" ~{int(best * 100)}%" if num else "")
                            + f" ({t1 * (mx - lvl) + shot:.1f}s)", UI_DIM))
        else:
            out.append((f"{AIM_WORD[lvl].capitalize()} - the best you'll get. f fires ({shot:.1f}s)", (170, 230, 150)))
        if p.recoil > 0.35:
            out.append(("The muzzle's still coming down from the last shot.", (230, 170, 90)))
        return out

    def aim(self, then_fire=False):
        """Take another moment over the sights (or all you need, then fire)."""
        from .combat import aim_level, aim_time, max_aim
        g = self.game
        p = g.player
        if self.cursor is None:
            return
        w = p.weapon
        if p.vehicle is not None or w is None or w.t.kind != "gun":
            return
        cur = self.cursor
        mx = max_aim(p, w.t)
        tgt = self._target_at(cur)
        while True:
            lvl = aim_level(p, *cur)
            if lvl >= mx:
                if not then_fire:
                    g.msg("You have the best aim you'll get.", "info")
                break
            p.aim_target, p.aim_turns = cur, lvl + 1
            hp0 = sum(p.body.hp.values())
            sup0 = p.suppression
            self.act(aim_time(p, w.t, game=g, tx=cur[0], ty=cur[1]))
            if not p.alive or not p.body.conscious:
                return
            self.mode, self.cursor = "target", cur
            if tgt is not None and getattr(tgt, "vt", None) is None:
                if not tgt.alive or (tgt.x, tgt.y) != cur:
                    if tgt.alive and max(abs(tgt.x - cur[0]), abs(tgt.y - cur[1])) <= 1:
                        cur = (tgt.x, tgt.y)           # follow him the step he took
                        self.cursor = cur
                    else:
                        g.msg(f"{tgt.He}'s gone from your sights.", "warn")
                        return
            if sum(p.body.hp.values()) < hp0 or p.suppression > sup0 + 25:
                g.msg("You flinch - the sight picture's gone.", "warn")
                return
            if not then_fire:
                g.msg({1: f"You bring the sights onto {getattr(tgt, 'him', 'him')}.", 2: "You settle your breathing and take careful aim.",
                       3: "You let half a breath out and hold it.", 4: "The crosshairs sit dead still."}
                      .get(p.aim_turns, "You aim."), "info")
                return
        if then_fire:
            pend = self.pending or {}
            self.mode, self.cursor, self.pending = "normal", None, None
            return self.fire_at(cur[0], cur[1], pend)

    def _target_at(self, pos):
        g = self.game
        p = g.player
        x, y = pos
        vz = self.view_z_now() if hasattr(self, "view_z_now") else p.z
        if vz != p.z:
            av = g.actor_at(x, y, vz)
            if av is not None and av is not p and av.alive and player_can_see_actor(g, av):
                return av
        a = g.actor_at(x, y, p.z)
        if a is not None and a is not p and a.alive:
            return a
        # Check visible actors on other storeys (prefer hostile if someone is upstairs)
        up = [o for (ox, oy, oz), o in (getattr(g, "soldier_at_z", None) or {}).items()
              if (ox, oy) == (x, y) and oz not in (p.z, vz) and o.alive and player_can_see_actor(g, o)]
        if up:
            hostile = [o for o in up if o.side != p.side]
            return hostile[0] if hostile else up[0]
        if p.z != 0 and vz != 0:
            a0 = g.soldier_at.get((x, y))
            if a0 is not None and a0.alive and player_can_see_actor(g, a0):
                return a0
        return g.vehicle_at.get((x, y))

    def fire_at(self, x, y, pend):
        g = self.game
        p = g.player
        p.ai.pop("overwatch", None)
        if p.vehicle is not None:
            v = p.vehicle
            if (x, y) in v.cells():
                return
            return self._crew_fire(v, x, y, bool(pend.get("mg")))
        w = p.weapon
        if w is None or (x, y) == (p.x, p.y):
            return
        tgt = self._target_at((x, y))
        if tgt is not None and getattr(tgt, "side", None) == p.side and not getattr(tgt, "dead", False):
            g.msg("That's one of ours!", "warn")
            return
        if w.t.cat == "mortar":
            d = math.hypot(x - p.x, y - p.y)
            if d < w.t.min_rng:
                g.msg("Too close for the mortar - you'd drop it on yourself.", "warn")
                return
            if d > w.t.rng:
                g.msg("Out of the mortar's range.", "warn")
                return
            if p.ammo_for(w) is None:
                g.msg("No bombs left.", "warn")
                return
        cost = A.fire(g, p, x, y, tgt)
        if cost:
            if w.t.cat in ("lmg", "hmg") and p.stance != 2 and not p.deployed:
                g.msg("Firing the gun from the hip, you spray rounds everywhere.", "info")
            return self.act(cost)

    def suppress_fire_at(self, x, y, pend):
        """S while aiming: pour deliberate suppressing fire onto a tile (enemy, cover, smoke or ghost)."""
        g = self.game
        p = g.player
        p.ai.pop("overwatch", None)
        if p.vehicle is not None:
            v = p.vehicle
            if (x, y) in v.cells():
                return
            mg = bool(pend.get("mg"))
            if not mg and v.mg_ammo > 0 and v.vt.mgs:
                from . import crew as C
                if C.can(v, "mg")[0]:
                    mg = True
            self._crew_fire(v, x, y, mg)
            from .combat import suppress_zone
            suppress_zone(g, v.x, v.y, x, y, 22.0 if mg else 28.0, v.side, exclude=v, radius=2, z=0)
            return
        if (x, y) == (p.x, p.y):
            return
        tgt = self._target_at((x, y))
        if tgt is not None and getattr(tgt, "side", None) == p.side and not getattr(tgt, "dead", False):
            g.msg("That's one of ours!", "warn")
            return
        cost = A.suppress_fire(g, p, x, y)
        if cost:
            place = g.map.describe(x, y) if g.map.in_bounds(x, y) else "that spot"
            g.msg(f"You put suppressing fire into the {place}.", "info")
            return self.act(cost)
