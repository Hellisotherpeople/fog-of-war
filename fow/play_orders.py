"""Squad orders, quick drills, autopilot, succession and radio menus for PlayState."""
from __future__ import annotations

import math

from typing import TYPE_CHECKING, Callable

from .ai import Order
from .constants import UI_DIM
from .render import Popup

if TYPE_CHECKING:
    from .game import Game
    from .play_target import PendingMode
    from .render import Camera
    from .ui import App


class PlayOrdersMixin:
    """Squad order, drill, autopilot and radio fire-support methods extracted from PlayState."""
    if TYPE_CHECKING:
        app: App
        game: Game
        cam: Camera
        mode: str
        cursor: tuple[int, int] | None
        pending: PendingMode | None
        popups: list[Popup]
        def act(self, cost: int | None) -> bool: ...
        def enter_mode(self, mode: str, cursor: tuple[int, int], pending: PendingMode | None = None) -> None: ...
        def push_popup(self, pop: Popup) -> None: ...
        def open_popup(self, pop: Popup, callback: Callable[..., object], cancel: Callable[..., object] | None = None) -> None: ...
        def _screen_anchor(self) -> tuple[int, int]: ...
        def stop_auto(self, msg: str | None = None) -> None: ...
        def recenter(self) -> None: ...
        def check_over(self) -> bool: ...
        def view_z_now(self) -> int: ...
        def start_travel(self, tx: int, ty: int, then: object = None, stop_short: int = 0, allow_unsafe: bool = False) -> bool: ...
        def _order_target(self, kind: str, *args: object, **kwargs: object) -> None: ...
        def _order_smoke_at(self, pos: tuple[int, int]) -> None: ...
        def _start_order_plan(self, *args: object, **kwargs: object) -> None: ...

    def cmd_follow_me(self):
        """F9: the one order every leader gives.  Your own section first, or the nearest unit you can reach."""
        g = self.game
        p = g.player
        sq = p.squad
        if sq is None or sq.gone:
            # alone: the nearest section that will take it from you
            near = [s for s in g.squads if s.side == p.side and not s.gone
                    and max(abs((s.anchor() or (999, 999))[0] - p.x), abs((s.anchor() or (999, 999))[1] - p.y)) <= 6
                    and g.command.authority(g, s)[0]]
            if not near:
                return g.msg("There's nobody at hand to follow you.", "info")
            sq = min(near, key=lambda s: max(abs(s.anchor()[0] - p.x), abs(s.anchor()[1] - p.y)))
        ok, why = g.command.authority(g, sq)
        if not ok:
            return g.msg(why, "warn")
        if sq is p.squad and sq.leader is p:
            sq.player_led = True
        sent, fails = g.command.issue(g, [sq], "follow", drill="follow_me")
        if not sent:
            g.msg(fails[0][1] if fails else "Nobody hears you.", "warn")
            return
        self._following_order = None
        self.act(60)

    def cmd_cover_me(self):
        """F10: the section holds and shoots at what it knows while you cross.  One key, no menu."""
        g = self.game
        p = g.player
        sq = p.squad
        if sq is None or sq.gone or not sq.player_led:
            return g.msg("You're not leading a section. (O for orders, or F9 to take one on.)", "info")
        sent, fails = g.command.issue(g, [sq], "hold", drill="cover_me")
        if not sent:
            return g.msg(fails[0][1] if fails else "Nobody hears you.", "warn")
        p.say("Cover me - I'm crossing!", g.turn, 3, tone="scream")
        g.msg("You shout: 'Cover me - I'm crossing!'", "shout")
        g.emit_sound(p.x, p.y, 55, "scream", "Cover me", p.side, p)
        for m in sq.members:
            if m is not p and m.active and not m.downed:
                m.ai["cover_for"] = g.turn + 90
                m.suppression = max(0, m.suppression - 8)
        self.act(40)

    def _withdrawal_point(self):
        """A piece of cover behind the section, away from what's shooting.  None if there isn't one."""
        g = self.game
        p = g.player
        m = g.map
        sq = p.squad
        fo = p.ai.get("fired_on") or (sq.__dict__.get("fired_from") if sq is not None else None)
        threat = None
        if fo is not None and g.turn - fo[2] <= 30:
            threat = (fo[0], fo[1])
        else:
            seen = [a for a in g.actors if a.side != p.side and a.alive and m.in_bounds(a.x, a.y) and m.visible[a.x, a.y]]
            if seen:
                a = min(seen, key=lambda a: max(abs(a.x - p.x), abs(a.y - p.y)))
                threat = (a.x, a.y)
        if threat is not None:
            ux, uy = p.x - threat[0], p.y - threat[1]
        else:
            ux, uy = {"N": (0, 1), "S": (0, -1), "W": (1, 0), "E": (-1, 0)}.get(g.home_edge(p.side), (0, 1))
        d = max(1.0, math.hypot(ux, uy))
        ux, uy = ux / d, uy / d
        best = None
        for r in range(6, 15):
            for side in (0, -1, 1, -2, 2):
                x = int(round(p.x + ux * r - uy * side * r * 0.35))
                y = int(round(p.y + uy * r + ux * side * r * 0.35))
                if not m.in_bounds(x, y) or not m.walk[x, y] or m.water[x, y] >= 1:
                    continue
                if (x, y) in g.soldier_at or (x, y) in g.vehicle_at:
                    continue
                if not m.explored[x, y] and not m.visible[x, y]:
                    continue
                score = m.cover[x, y] + m.conceal[x, y] * 0.25 - r * 0.6
                if best is None or score > best[0]:
                    best = (score, x, y)
        return None if best is None else (best[1], best[2])

    def cmd_withdraw_with_me(self):
        """F11: break contact by bounds, smoke between the enemy and you, rally behind cover."""
        g = self.game
        p = g.player
        sq = p.squad
        if sq is None or sq.gone or not sq.player_led:
            return g.msg("You're not leading a section. (O for orders, or F9 to take one on.)", "info")
        point = self._withdrawal_point()
        if point is None:
            return g.msg("There's no cover behind to pull the section back on.", "info")
        from . import marks as MK
        MK.place(g, point[0], point[1], "rally", p)
        sent, fails = g.command.issue(g, [sq], "retreat", point, drill="break_contact")
        if not sent:
            return g.msg(fails[0][1] if fails else "Nobody hears you.", "warn")
        p.say("Break contact - back there! Move!", g.turn, 3, tone="scream")
        g.msg("You shout: 'Break contact - back to cover! With me!'", "shout")
        g.emit_sound(p.x, p.y, 55, "scream", "Break contact", p.side, p)
        self.start_travel(point[0], point[1])
        self.act(40)

    def cmd_command(self):
        from .cmdui import open_command
        open_command(self)

    def cmd_cancel_order(self):
        g = self.game
        p = g.player
        sq = p.squad
        if sq is None or not sq.player_led or sq.order.kind in ("hold", "follow"):
            g.msg("No order to cancel.", "info")
            return
        from .orders import cancel_current
        cancel_current(sq)
        q = len(sq.rep.get("queue") or [])
        g.msg("Order cancelled - hold where you are." + (f" ({q} queued order(s) dropped)" if q else ""), "info")
        self.act(60)

    def cmd_orders(self, queue=False):
        g = self.game
        p = g.player
        sq = p.squad
        self._queue_mode = bool(queue)
        if queue and (sq is None or not sq.player_led):
            g.msg("You're not leading anyone to queue orders for.", "info")
            return
        if sq is None or not sq.player_led:
            from .cmdui import command_units
            chain, others = command_units(g)
            if chain or others:
                return self.cmd_command()
            g.msg("You're not in command of anyone. (C shows who you could order.)", "info")
            return
        roe = sq.order.roe
        opts = [("Follow me!", "follow", None, True),
                ("Cover me while I cross (F10)", "cover", (245, 225, 140), True),
                ("Break contact - get us out (F11)", "withdraw", (150, 220, 140), True),
                ("Hold here - take cover!", "hold", None, True),
                ("Advance to...", "move", None, True), ("Assault...", "attack", (240, 170, 90), True),
                ("Flank...", "flank", None, True), ("Suppress...", "suppress", None, True),
                ("Pop smoke...", "smoke", (185, 215, 225), True),
                ("Dig in", "dig", None, True), ("Ambush - down, and hold your fire", "ambush", None, True),
                ("Rally on... (fall back in pairs, by bounds)", "rally", (150, 220, 140), True),
                ("Fall back!", "retreat", None, True),
                ("Fire at will" + (" (now)" if roe == "free" else ""), "roe_free", (180, 200, 230), True),
                ("Return fire only" + (" (now)" if roe == "return" else ""), "roe_return", (180, 200, 230), True),
                ("Hold your fire" + (" (now)" if roe == "hold" else ""), "roe_hold", (180, 200, 230), True)]
        from . import marks as MK
        fall = MK.nearest(g, p.x, p.y, "rally", 90, p.side)
        if fall is not None:
            i = next(i for i, o in enumerate(opts) if o[1] == "rally")
            opts.insert(i + 1, (f"Rally on the marker ({fall[0] * 2} m)", ("rally_at", (fall[1], fall[2])),
                                (150, 220, 140), True))
        opts.append(("Tasks... (scavenge, the wounded, prisoners, a hand for the tanks)", "tasks", (220, 200, 140),
                     True))
        from .cmdui import command_units
        chain, others = command_units(g)
        if [x for x in chain if x is not sq] or others:
            opts.append(("Command other units... (C)", "command", (200, 180, 120), True))
        if not queue and sq is not None and sq.player_led:
            # (O is typed with Shift, so "Shift+O" was never a second key: the queue is asked for here)
            opts.append(("And after that... (give the order that follows this one)", "then", (200, 180, 120), True))
        self.open_popup(Popup("Orders - what follows the present one" if queue else "Orders", opts,
                              self._screen_anchor()), self._order)

    def _order(self, what):
        g = self.game
        p = g.player
        sq = p.squad
        if what == "then":
            return self.cmd_orders(queue=True)
        if sq is None:
            return
        if self.__dict__.get("_queue_mode") and isinstance(what, tuple) and what[0] == "rally_at":
            from .orders import queue_order
            queue_order(sq, "rally", what[1], 4)
            g.msg(f"You point out the marker: 'Rally there, after this.' ({len(sq.rep['queue'])} queued)", "shout")
            self._queue_mode = False
            return self.act(30)
        if self.__dict__.get("_queue_mode") and what in ("move", "attack", "flank", "suppress", "rally"):
            from .cmdui import choose_target
            from .orders import queue_order

            def put(pos):
                queue_order(sq, what, pos, 4)
                p.say("Next, over there!", g.turn)
                g.msg(f"You point it out: '{what.title()}, there - after this.' ({len(sq.rep['queue'])} queued)",
                      "shout")
                self._queue_mode = False
                self.act(30)
            return choose_target(self, what, [sq], put, (p.x, p.y), what)
        if self.__dict__.get("_queue_mode") and what in ("hold", "dig", "follow", "retreat", "ambush"):
            from .orders import queue_order
            queue_order(sq, what, None, 4)
            g.msg(f"Queued follow-up order: '{what.title()}' ({len(sq.rep['queue'])} queued)", "shout")
            self._queue_mode = False
            return self.act(30)
        self._queue_mode = False
        if isinstance(what, tuple) and what[0] == "rally_at":
            return self._order_rally(what[1])
        if what == "cover":
            return self.cmd_cover_me()
        if what == "withdraw":
            return self.cmd_withdraw_with_me()
        if what == "follow":
            sq.order = Order("follow", issued=g.turn, src="player")
            sq.arrived = False
            sq.player_led = True
            sq.leader = p
            text = "On me! Follow me!"
        elif what == "hold":
            sq.order = Order("hold", target=(p.x, p.y), radius=6, issued=g.turn, src="player")
            sq.arrived = True
            sq.positions = {}
            sq.player_led = True
            text = "Hold here! Get into cover!"
        elif what == "dig":
            sq.order = Order("dig", target=(p.x, p.y), radius=6, issued=g.turn, src="player")
            sq.arrived = True
            sq.positions = {}
            sq.player_led = True
            text = "Dig in, boys. We're staying."
        elif what == "retreat":
            sq.order = Order("retreat", issued=g.turn, src="player")
            text = "Fall back! Fall back!"
        elif what == "rally":
            from .cmdui import choose_target
            from . import marks as MK
            start = (p.x, p.y)
            fall = MK.nearest(g, p.x, p.y, "rally", 90, p.side)
            if fall is not None:
                start = (fall[1], fall[2])
            return choose_target(self, "rally", [sq], self._order_rally, start, "rally")
        elif what == "tasks":
            from . import tasks as TK
            self.open_popup(Popup("Tasks for the squad", TK.menu_options(g, sq, (p.x, p.y)), self._screen_anchor(),
                                  width=78, lines=[("Men go when there's no enemy close, and stop to fight when "
                                                    "there is.", UI_DIM)]),
                            lambda k: self._task(k))
            return
        elif what in ("move", "attack"):
            from .cmdui import choose_target
            cb = self._order_move if what == "move" else self._order_attack
            return choose_target(self, what, [sq], cb, (p.x, p.y), "squad")
        elif what == "command":
            return self.cmd_command()
        elif what in ("flank", "suppress"):
            from .cmdui import _send, choose_target
            return choose_target(self, what, [sq], lambda pos: _send(self, [sq], what, pos), (p.x, p.y), what)
        elif what == "smoke":
            from .cmdui import choose_target
            return choose_target(self, "smoke", [sq], self._order_smoke, (p.x, p.y), "smoke")
        elif what == "ambush":
            g.command.issue(g, [sq], "ambush", None, say=False)
            text = "Get down. Nobody fires till I do."
        elif what.startswith("roe_"):
            r = what[4:]
            sq.order.roe = r
            text = {"free": "Fire at will!", "return": "Only fire if they fire on us!",
                    "hold": "Hold your fire! Nobody shoots!"}[r]
        else:
            return
        p.say(text, g.turn, voice=self._native_order(what))
        g.msg(f"You shout: '{text}'", "shout")
        g.emit_sound(p.x, p.y, 55, "shout", text, p.side, p)
        self.act(50)

    def _task(self, kind):
        """A job for your own squad: they hear you, and get on with it."""
        from . import tasks as TK
        g = self.game
        p = g.player
        sq = p.squad
        if kind == "stop":
            TK.finish(g, sq, "stopped")
            text = "Leave that! Back to your places!"
        else:
            TK.assign(g, sq, kind, by=p)
            text = {"ammo": "Go round the dead - get their ammunition!", "medical": "Get their dressings and morphine!",
                    "weapons": "Grab any grenades you can find!", "papers": "Search their dead - bring me any papers!",
                    "casevac": "Get the wounded back to the aid post!",
                    "prisoners": "Search that lot and march them back!",
                    "repair": "Rifles down, lads - give the tankers a hand!"}[kind]
        p.say(text, g.turn)
        g.msg(f"You shout: '{text}'", "shout")
        g.emit_sound(p.x, p.y, 55, "shout", text, p.side, p)
        self.act(50)

    def _native_order(self, what):
        """What a non-English-speaking leader actually shouts for this order (None: the text as shown)."""
        from .data.phrases import ORDER_PHRASE, lang, phrase
        p = self.game.player
        if lang(p.nation) == "en":
            return None
        if what in ("attack", "assault"):
            return self.game.shout(p, "attack")
        key = ORDER_PHRASE.get(what)
        return phrase(self.game.rng, p.nation, key) if key else ""

    def _order_move(self, pos):
        g = self.game
        p = g.player
        sq = p.squad
        if sq is None or sq.gone:
            return g.msg("You have no section to order.", "info")
        ok, why = g.command.authority(g, sq)
        if not ok:
            return g.msg(why, "warn")
        sq.order = Order("move", target=pos, radius=4, issued=g.turn, src="player")
        sq.arrived = False
        if sq.leader is p:
            sq.player_led = True
        text = "Move up! Go, go!"
        p.say(text, g.turn, voice=self._native_order("move"))
        g.msg(f"You point and shout: '{text}'", "shout")
        g.emit_sound(p.x, p.y, 55, "shout", text, p.side, p)
        self._squad_follow_order(sq)
        self.act(50)

    def _order_rally(self, pos):
        g = self.game
        p = g.player
        sq = p.squad
        if sq is None or sq.gone:
            return g.msg("You have no section to rally.", "info")
        ok, why = g.command.authority(g, sq)
        if not ok:
            return g.msg(why, "warn")
        from . import marks as MK
        MK.place(g, *pos, "rally", p)          # the point is written down as well as shouted
        sq.order = Order("rally", target=pos, radius=4, issued=g.turn, src="player")
        sq.arrived = False
        if sq.leader is p:
            sq.player_led = True
        sq.__dict__.pop("rally", None)
        text = "Rally on me! Back by bounds, in pairs!"
        p.say(text, g.turn, voice=self._native_order("retreat"))
        g.msg(f"You point it out and shout: '{text}'", "shout")
        g.emit_sound(p.x, p.y, 55, "shout", text, p.side, p)
        self.act(50)

    def _order_attack(self, pos):
        g = self.game
        p = g.player
        sq = p.squad
        if sq is None or sq.gone:
            g.msg("You have no squad to order.", "info")
            return
        ok, why = g.command.authority(g, sq)
        if not ok:
            g.msg(why, "warn")
            return
        sq.order = Order("attack", target=pos, radius=4, issued=g.turn, src="player")
        sq.arrived = False
        sq.state = "assault"
        sq.state_turn = g.turn
        text = g.shout(p, "attack")
        p.say(text, g.turn)
        g.msg(f"You shout: '{text}'", "shout")
        if p.has_tool("whistle"):
            g.emit_sound(p.x, p.y, 60, "whistle", "a whistle blast", p.side, p)
        else:
            g.emit_sound(p.x, p.y, 40, "shout", "a shouted attack order", p.side, p)
        self._squad_follow_order(sq)
        self.act(50)

    def _order_smoke(self, pos):
        """Order the nearest squadmate carrying a smoke grenade to screen the chosen spot."""
        g = self.game
        p = g.player
        sq = p.squad
        if sq is None or sq.gone:
            return g.msg("You have no section to order.", "info")
        ok, why = g.command.authority(g, sq)
        if not ok:
            return g.msg(why, "warn")
        tx, ty = int(pos[0]), int(pos[1])
        cands = [m for m in sq.members if m is not p and m.active and not m.downed and m.vehicle is None
                 and m.suppression < 85 and any(gr.t.gtype == "smoke" for gr in m.grenades())]
        if not cands:
            own_sm = any(gr.t.gtype == "smoke" for gr in p.grenades())
            g.msg("Only you have smoke left — press t to throw it." if own_sm else
                  "Nobody in the section has a smoke grenade left.", "info")
            return
        vr = max(14, int(g.command.voice_range(g)))
        in_earshot = [m for m in cands if math.hypot(m.x - p.x, m.y - p.y) <= vr]
        if not in_earshot:
            g.msg("None of your men carrying smoke are within earshot.", "warn")
            return
        mate = min(in_earshot, key=lambda m: math.hypot(m.x - tx, m.y - ty))
        mate.ai["throw_smoke"] = (tx, ty, g.turn)
        text = "Pop smoke over there!"
        p.say(text, g.turn)
        g.msg(f"You shout: '{text}' — {mate.rank_short} {mate.last_name} reaches for a smoke grenade.", "shout")
        mate.say("Smoke out!", g.turn, 3)
        g.emit_sound(p.x, p.y, 45, "shout", text, p.side, p)
        self.act(35)

    def _squad_follow_order(self, sq):
        # the squad executes the order itself; you stay in command
        sq.player_led = True

    # ---------------------------------------------------------------- radio
    def _can_radio(self):
        g = self.game
        p = g.player
        if p.has_tool("radio"):
            return True
        v = p.vehicle
        from .vdamage import has_radio
        if v is not None and has_radio(g, v):
            return True                          # the vehicle's own set (most had one; early Soviet tanks mostly didn't)
        if (p.role in ("officer", "squad_leader") or p.rank >= 8) and p.squad is not None:
            for a in p.squad.members:
                if a is not p and a.active and a.has_tool("radio") and abs(a.x - p.x) + abs(a.y - p.y) <= 3:
                    return True
        return False

    def cmd_autopilot(self):
        """A: hand your soldier to his training - the same AI as every man on the field - and back."""
        from .succession import autopilot_on, set_autopilot
        g = self.game
        if g.game_over:
            return
        if autopilot_on(g):
            self.stop_auto()
            return set_autopilot(g, False)            # (taking him back is never refused)
        why = self._autopilot_must_stop()
        if why:
            g.msg(why, "info")
            return
        self.stop_auto()
        self.__dict__["sleeping_auto"] = False
        set_autopilot(g, True)

    def _autopilot_must_stop(self):
        """Why his training can't have him just now (None: it can).  Said when A is refused, and when
        autopilot is taken off him."""
        g = self.game
        p = g.player
        if not p.alive:
            return "There's nobody left to carry on."
        if g.__dict__.get("domain", "land") != "land":
            if g.__dict__.get("domain") == "aboard" and (g.__dict__.get("aboard") or {}).get("kind") == "ship":
                return None
            return ("In the air, your station is your own: Enter gets on with it, Z lets the flight go by.")
        if p.state != "ok" or getattr(g, "pow", None) is not None:
            return "A prisoner has no drill to follow: what happens now is yours to decide."
        if g.__dict__.get("drill") is not None:
            return "On the range the instructor wants to see you do it yourself. (F10 skips the drill.)"
        return None

    def _autopilot_stop(self, why=None):
        from .succession import autopilot_on, set_autopilot
        if autopilot_on(self.game):
            self.stop_auto()
            set_autopilot(self.game, False, why)

    def _succession_menu(self):
        """You died, and chose to choose: who carries on."""
        from . import succession as SU
        g = self.game
        cands = SU.pending(g)
        if not cands:
            g.__dict__.pop("succession_pending", None)
            g.game_over = True
            self.check_over()
            return
        dead = g.player
        opts = []
        for a in cands[:12]:
            d = int(math.hypot(a.x - dead.x, a.y - dead.y) * 2.2)
            side = "" if a.side == dead.side else " (the other side)"
            same = ", your squad" if a.squad is dead.squad else ""
            opts.append((f"{a.rank_short} {a.name}, {a.role_name.lower()}{same} - {d} yd{side}", a, None, True))
        self.open_popup(Popup("Who carries on?", opts, self._screen_anchor(),
                              lines=[(f"{dead.rank_full} {dead.name} is dead. The war goes on.", UI_DIM)]),
                        lambda a: (SU.choose(g, a), self.recenter()))

    def cmd_talk(self):
        """E: talk to whoever's beside you (talk.py) - first to the man who is waiting on your answer."""
        from .comrades import answer_key
        if answer_key(self):
            return
        from .talk import talk_key
        talk_key(self)

    def cmd_orders_book(self):
        """T: every order you hold - who, how, by when, and what follows either way."""
        from .ui import OrdersState
        self.game.update_orders(force=True)
        self.app.push(OrdersState(self.app, self))

    def cmd_radio(self):
        g = self.game
        p = g.player
        if g.__dict__.get("drill") is not None:
            g.stats["drill_radio"] = g.stats.get("drill_radio", 0) + 1
        from . import agents as AG
        if AG.has_wireless(p) and not self._can_radio():
            return AG.open_wireless(self)            # an agent's set talks to London, not to the guns
        if not self._can_radio():
            from .medevac import _radio_near, can_call
            if _radio_near(g, p):
                # not yours to call the guns on - but a wounded man can ask the radioman for the stretchers
                ok, why = can_call(g)
                self.open_popup(Popup("The radioman's set", [(
                    "Ask him to call for stretcher-bearers" + (f" ({why})" if not ok else ""), "medevac",
                    (240, 170, 170), ok)], self._screen_anchor()), self._radio)
                return
            g.msg("You have no radio, and no radioman at your side.", "info")
            return
        opts = [("Fire mission (HE)", "he", None, True), ("Smoke screen", "smoke", None, True)]
        if (p.role == "officer" or p.rank >= 12) and g.support.air_level.get(p.side, 0) > 0.3:
            opts.append(("Request air support", "air", None, True))
        if p.vehicle is not None or p.role in ("tank_crew", "officer") or p.rank >= 8:
            cd = g.__dict__.get("_truck_call", -9999)
            opts.append(("Request an ammunition truck (and fitters)", "truck", None, g.turn - cd > 1200))
            fcd = g.__dict__.get("_fuel_truck_call", -9999)
            opts.append(("Request a fuel truck (bowser)", "fuel_truck", None, g.turn - fcd > 1200))
        from .medevac import can_call
        ok, why = can_call(g)
        opts.append(("Request medical evacuation - stretcher-bearers" + (f" ({why})" if not ok else ""), "medevac",
                     (240, 170, 170), ok))
        if self.__dict__.get("last_fire"):
            opts.append(("Repeat the last fire mission", "repeat", (240, 200, 140), True))
        opts.append(("Ask for a situation report", "sitrep", None, True))
        if AG.has_wireless(p):
            opts.append(("The wireless set: Morse to base (reports, drops)", "wireless", (220, 200, 140), True))
        self.open_popup(Popup("Radio", opts, self._screen_anchor(),
                              lines=[(g.support.fires.summary(g, p.side), UI_DIM)]),
                        self._radio)

    def _radio(self, what):
        g = self.game
        p = g.player
        if what == "he":
            self.enter_mode("radio_target", (p.x, p.y), {"cb": self._fire_mission})
        elif what == "smoke":
            self.enter_mode("radio_target", (p.x, p.y), {"cb": self._smoke_mission})
        elif what == "air":
            self.enter_mode("radio_target", (p.x, p.y), {"cb": self._air_mission})
        elif what == "truck":
            from .maintenance import call_truck
            near = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
            g.msg(f"You: 'Request ammunition and fitters at grid {near[0]:03d}{near[1]:03d}, over.'", "radio")
            r = call_truck(g, p.side, target=near, why="asked")
            if r and r.startswith("An ammunition"):
                g.__dict__["_truck_call"] = g.turn
            elif r:
                g.msg(f"Radio: '{r}'", "radio")
            self.act(200)
        elif what == "fuel_truck":
            from .maintenance import call_fuel_truck
            near = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
            g.msg(f"You: 'Request fuel bowser at grid {near[0]:03d}{near[1]:03d}, over.'", "radio")
            r = call_fuel_truck(g, p.side, target=near, why="asked")
            if r and r.startswith("A fuel"):
                g.__dict__["_fuel_truck_call"] = g.turn
            elif r:
                g.msg(f"Radio: '{r}'", "radio")
            self.act(200)
        elif what == "medevac":
            from .medevac import call
            call(self)
        elif what == "wireless":
            from . import agents as AG
            AG.open_wireless(self)
        elif what == "repeat":
            x, y = self.last_fire
            self._fire_mission((x, y))
        elif what == "sitrep":
            st = g.strategic.overview()
            mine = st["allies" if p.side == "allies" else "axis"]
            theirs = st["axis" if p.side == "allies" else "allies"]
            # (this sector's ground, as headquarters has it down: its reports, not the truth of it)
            from .orders import legend
            from .intelligence import objective_owner
            idx = {id(o): i for i, o in enumerate(g.map.objectives)}
            words = []
            for e in legend(g):
                if e["here"]:
                    who = objective_owner(g, p.side, idx[id(e["ob"])])
                    words.append(f"{e['ob'].name} ({'ours' if who == p.side else 'no word' if who is None else 'theirs'})")
            g.msg(f"Radio: 'We hold {mine} sectors, the enemy {theirs}. Objectives here: "
                  + (", ".join(words) or "none marked") + ".'", "radio")
            self.act(200)

    def _fire_mission(self, pos):
        g = self.game
        p = g.player
        x, y = pos
        if not g.map.explored[x, y]:
            g.msg("You can't call fire on ground you haven't seen.", "warn")
            return
        danger = math.hypot(x - p.x, y - p.y) < 12
        g.msg(f"You: 'Fire mission, over. Grid {x:03d}{y:03d}. Infantry in the open.{' DANGER CLOSE!' if danger else ''}'", "radio")
        ok = g.support.request_fire(p.side, x, y, caller=p)
        if ok:
            g.stats["fire_missions"] += 1
            self.last_fire = (x, y)
            g.msg("Watch the fall. R on the radio repeats it there if it's worth repeating.", "info")
        self.act(300)

    def _smoke_mission(self, pos):
        g = self.game
        p = g.player
        x, y = pos
        g.msg(f"You: 'Fire mission, over. Grid {x:03d}{y:03d}. Smoke - I say again, smoke.'", "radio")
        if g.support.request_fire(p.side, x, y, caller=p, smoke=True):
            g.msg("Radio: 'Smoke on the way.'", "radio")
        self.act(300)

    def _air_mission(self, pos):
        g = self.game
        p = g.player
        g.msg("You: 'Request air on the marked position, over.'", "radio")
        if g.support.launch_sortie(p.side, target=pos):
            g.msg("Radio: 'Wilco. Mark with smoke.'", "radio")
        self.act(300)
