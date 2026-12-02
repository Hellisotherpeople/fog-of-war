"""Right-click battlefield context menus for PlayState."""
from __future__ import annotations

from typing import TYPE_CHECKING, Callable

from . import actions as A
from . import tiles as T
from .entities import riding
from .render import Popup
from .senses import player_can_see_actor

if TYPE_CHECKING:
    from .entities import Actor, Item, Vehicle
    from .game import Game
    from .play_target import PendingMode
    from .render import Camera
    from .ui import App


class PlayMenusMixin:
    """Right-click battlefield context menus for PlayState."""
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
        def mode_confirm(self) -> object: ...
        def begin_target(self, mg: bool = False) -> object: ...
        def push_popup(self, pop: Popup) -> None: ...
        def open_popup(self, pop: Popup, callback: Callable[..., object], cancel: Callable[..., object] | None = None) -> None: ...
        def _screen_anchor(self) -> tuple[int, int]: ...
        def stop_auto(self, msg: str | None = None) -> None: ...
        def view_z_now(self) -> int: ...
        def start_travel(self, tx: int, ty: int, then: object = None, stop_short: int = 0, allow_unsafe: bool = False) -> bool: ...
        def _enter_vehicle(self, v: Vehicle, *, force_crew: bool = False, ride_only: bool = False) -> object: ...
        def _why_not_enter(self, v: Vehicle) -> str: ...
        def _vehicle_choice(self, v: Vehicle, ch: str | tuple[str, object]) -> object: ...
        def _can_command_vehicle(self, v: Vehicle) -> bool: ...
        def _vehicle_command_action(self, v: Vehicle, what: str, actor: Actor | None = None) -> object: ...
        def _can_radio(self) -> bool: ...
        def _fire_mission(self, pos: tuple[int, int]) -> object: ...
        def _order_move(self, pos: tuple[int, int]) -> object: ...
        def _order_smoke(self, pos: tuple[int, int]) -> object: ...
        def _order_attack(self, *args: object, **kwargs: object) -> None: ...
        def _wounded_near(self) -> list[Actor]: ...
        def _prisoner(self, who: Actor, what: str) -> object: ...
        def _give(self, who: Actor, what: object) -> object: ...
        def _patch_menu(self, who: Actor) -> object: ...
        def _item_color(self, it: Item) -> tuple[int, int, int]: ...
        def _to_the_fleet(self) -> object: ...
        def _yell_hop_on(self, v: Vehicle, actor: Actor | None = None) -> object: ...
        def _talk_to(self, a: Actor) -> None: ...
        def cmd_vehicle_menu(self) -> None: ...
        def cmd_pickup(self) -> None: ...
        def cmd_bandage(self) -> None: ...
        def cmd_dig(self) -> None: ...
        def cmd_climb(self, dz: int) -> None: ...

    def _menu_actor_at(self, mx, my):
        g = self.game
        p = g.player
        who = g.actor_at(mx, my, p.z)
        if who is not None and who is not p:
            return who
        if p.z != 0:
            a0 = g.soldier_at.get((mx, my))
            if a0 is not None and a0 is not p and player_can_see_actor(g, a0):
                return a0
        return next((o for (ox, oy, oz), o in (getattr(g, "soldier_at_z", None) or {}).items()
                     if (ox, oy) == (mx, my) and oz != p.z and o is not p and o.alive and player_can_see_actor(g, o)),
                    None)

    def context_menu(self, mx, my, sx, sy):
        g = self.game
        p = g.player
        m = g.map
        opts = [("Look", "look", None, True)]
        who = self._menu_actor_at(mx, my)
        if who is not None and who is not p and who in self._wounded_near():
            opts.insert(0, (f"Patch up {g.name_of(who)}", "patch", (240, 200, 120), True))
        adj = who is not None and who is not p and who.z == p.z and max(abs(mx - p.x), abs(my - p.y)) <= 1
        if adj and who.side == p.side and who.active:
            from .ammo import hand_over_possible
            w = who.weapon
            if w is not None and w.t.kind == "gun" and w.t.cal and hand_over_possible(p, w):
                opts.append((f"Give {who.him} ammunition for {who.his} {w.t.name}", "give_ammo", (200, 220, 150), True))
            if p.medical("bandage") is not None:
                opts.append((f"Give {who.him} a field dressing", "give_dressing", None, True))
            if p.grenades():
                opts.append((f"Give {who.him} a grenade", "give_grenade", None, True))
            if p.find(lambda i: i.t.tool == "cigarettes") is not None:
                opts.append((f"Offer {who.him} a cigarette", "give_smoke", None, True))
        if adj and who.side == p.side and who.active and who.role in ("adjutant", "clerk", "mp", "armourer", "cook",
                                                                        "chaplain", "politruk", "motor_sergeant",
                                                                        "ops_officer",
                                                                        "port_officer", "surgeon"):
            opts.insert(0, (f"Talk to the {who.role_name.lower()}", "talk", (220, 200, 140), True))
        if adj and who.side == p.side and who.active and who.role == "quartermaster":
            opts.insert(0, ("Trade with the quartermaster", "qm", (220, 200, 140), True))
        if adj and who.side == p.side and who.active and who.role == "intel":
            opts.insert(0, ("Report to the intelligence officer", "intel", (220, 200, 140), True))
        if adj and who.side != p.side and who.state == "surrendered" and who.ai.get("captor") != p.id:
            opts.insert(0, (f"Take {who.him} prisoner", "take_prisoner", (200, 220, 150), True))
        if adj and who.side != p.side and who.state == "surrendered" and who.ai.get("captor") == p.id:
            opts.insert(0, ("Your prisoner...", "prisoner", (200, 220, 150), True))
        if adj and who.side != p.side and not who.ai.get("civilian") and who.state == "ok" and who.downed and who.body.conscious:
            opts.insert(0, (f"Take the wounded {who.man} prisoner", "take_wounded", (200, 220, 150), True))
        if adj and who.side != p.side and not who.ai.get("civilian") and who.state == "ok" and p.vehicle is None and player_can_see_actor(g, who):
            # hand to hand: each move and the odds as you'd judge them (melee.py)
            from . import melee as ML
            from .women import about
            for k, mv in enumerate(ML.moves_for(g, p, who)):
                opts.insert(k, (f"{about(who, ML.MOVES[mv]['name'])} ({ML.odds_word(ML.odds(g, p, who, mv))})",
                                ("melee", mv), (240, 150, 120), True))
        if adj and who.side != p.side and who.state == "surrendered" and who.body.worst_wound() is not None and \
                (p.medical("bandage") is not None or p.medical("tourniquet") is not None):
            opts.append((f"Patch {who.him} up ({who.he}'s a prisoner)", "patch_enemy", None, True))
        if who is not None and who is not p and max(abs(mx - p.x), abs(my - p.y)) <= 2 and who.alive and \
                (who.side == p.side or who.ai.get("civilian") or who.state == "surrendered" or who.downed) and player_can_see_actor(g, who):
            opts.insert(0, (f"Talk to {who.him}" + (" (E)" if adj else ""), "chat", (220, 210, 170), True))
        if who is not None and who is not p and (who.side == p.side or who.state == "surrendered") and \
                player_can_see_actor(g, who):
            opts.append((f"{who.His} chain of command", "chain", None, True))
            if who.side == p.side and who.active and not who.downed and who.vehicle is None and who.z == 0:
                ok_man = (who.squad is p.squad and p.squad is not None and (p.squad.player_led or p.squad.leader is p)) or \
                         (who.squad is not None and g.command.authority(g, who.squad)[0]) or (p.rank > who.rank)
                if ok_man:
                    from .maintenance import riders_capacity
                    vnear = [v for v in g.vehicles if not v.dead and v.side == p.side and v.near(who.x, who.y) <= 12
                             and (v.crew < v.vt.crew or len(v.passengers) < riders_capacity(v))]
                    if vnear:
                        vtgt = min(vnear, key=lambda v: v.near(who.x, who.y))
                        if vtgt.crew < vtgt.vt.crew:
                            opts.append((f"Order {who.last_name} to crew the {vtgt.vt.name}", ("mount_actor_crew", who.id, vtgt.id),
                                         (220, 210, 150), True))
                        if len(vtgt.passengers) < riders_capacity(vtgt):
                            opts.append((f"Order {who.last_name} onto the {vtgt.vt.name}", ("mount_actor_ride", who.id, vtgt.id),
                                         (220, 210, 150), True))
                elif p.vehicle is not None and not p.vehicle.dead and p.vehicle.side == p.side and not p.vehicle.vt.static:
                    from .maintenance import riders_capacity
                    if len(p.vehicle.passengers) < riders_capacity(p.vehicle) and p.vehicle.near(who.x, who.y) <= 16:
                        opts.append((f"Yell 'Hop on!' to {who.last_name}", ("invite_actor_ride", who.id, p.vehicle.id),
                                     (185, 235, 165), True))
            if who.side == p.side and who.active and who.squad is not None and who.squad is not p.squad:
                ok_cmd, _ = g.command.authority(g, who.squad)
                if ok_cmd:
                    if who.squad.id in g.command.attached:
                        opts.append((f"Release {who.squad.short} from your command", "release_sq", (190, 185, 165), True))
                    elif not g.command.in_chain(g, who.squad):
                        opts.append((f"Place {who.squad.short} under your command", "attach_sq", (245, 225, 140), True))
        if max(abs(mx - p.x), abs(my - p.y)) == 1 and p.vehicle is None and m.in_bounds(mx, my) and m.see[mx, my]:
            opts.append(("Lean out this way (peek)", "peek", None, True))
        if m.in_bounds(mx, my) and m.water[mx, my] >= 1 and max(abs(mx - p.x), abs(my - p.y)) <= 3 and \
                g.sector.sea_edge is not None:
            opts.append(("Signal a boat to take you out to the fleet", "fleet", (140, 190, 255), True))
        if m.in_bounds(mx, my) and (mx, my) != (p.x, p.y) and (not m.explored[mx, my] or (
                (m.walk[mx, my] or T.DOOR[m.t[mx, my]]) and m.water[mx, my] < 2 and (mx, my) not in g.vehicle_at)):
            opts.append(("Go there" + ("" if m.explored[mx, my] else " (find a way)"), "go", None, True))
        if (p.weapon is not None and p.weapon.t.kind == "gun" and p.vehicle is None) or \
                (p.vehicle is not None and p.vehicle.player_crewed):
            opts.append(("Aim at it", "aim_at", None, True))
            opts.append(("Fire at it", "fire", None, True))
        if any(i.t.kind == "grenade" for i in p.inv):
            opts.append(("Throw a grenade there", "throw", None, True))
        if self._can_radio():
            opts.append(("Call artillery on it", "arty", (240, 170, 90), True))
        fg = p.has_tool("flaregun")
        if fg is not None:
            opts.append(("Fire a flare over it" + ("" if fg.uses > 0 else " (no cartridges left)"), "flare", None,
                         fg.uses > 0))
        if p.squad is not None and p.squad.player_led:
            opts.append(("Order the squad there", "order_move", None, True))
            opts.append(("Order an assault on it", "order_attack", None, True))
            opts.append(("Order suppressing fire on it", "order_suppress", None, True))
            opts.append(("Order a flank on it", "order_flank", None, True))
            opts.append(("Order smoke popped there", "order_smoke", (185, 215, 225), True))
        # a vehicle: getting in (or onto it), out of it, and keeping it going
        veh = g.vehicle_at.get((mx, my))
        if veh is not None and not veh.dead:
            from . import maintenance as MT
            if p.vehicle is veh:
                opts.insert(0, ("Jump down off it" if riding(p) else f"Get out of the {veh.vt.name}",
                                "veh_exit", (200, 220, 150), True))
            elif p.vehicle is None and p.z == 0 and veh.near(p.x, p.y) <= 1 and (veh.side == p.side or veh.abandoned or veh.crew == 0):
                why = self._why_not_enter(veh)
                cmd_ok = self._can_command_vehicle(veh)
                if veh.side == p.side and veh.crew >= veh.vt.crew and cmd_ok:
                    opts.insert(0, (f"Take a crew seat (order a man out of the {veh.vt.name})",
                                    "veh_force_crew", (200, 230, 150), True))
                    if len(veh.passengers) < MT.riders_capacity(veh):
                        opts.insert(1, (f"Climb onto the {veh.vt.name}'s hull and ride" if not veh.vt.seats else
                                        f"Ride as a passenger in the {veh.vt.name}", "veh_ride", (200, 220, 150), True))
                else:
                    inside = veh.vt.seats or p.role == "tank_crew" or veh.crew < veh.vt.crew or veh.abandoned
                    label = f"Get in the {veh.vt.name}" if inside else f"Climb onto the {veh.vt.name}'s hull and ride"
                    opts.insert(0, (label + (f" ({why})" if why else ""), "veh_enter", (200, 220, 150), why is None))
                if veh.side == p.side:
                    jobs = MT.repairs(veh)
                    if jobs:
                        opts.insert(1, (f"Help fix {MT.REPAIR_WORD[jobs[0]]}", "veh_help", (220, 200, 140), True))
                    carrying = (p.invent.hands is not None and p.invent.hands.tid == "shell_crate") or \
                        any(i.tid == "shell_crate" for i in p.inv)
                    if MT.shells_short(veh) > 0 and carrying:
                        opts.insert(1, ("Hand up the shells", "veh_shells", (220, 200, 140), True))
                    if MT.is_supply_truck(veh):
                        opts.insert(1, (f"Take a crate of shells ({veh.ai.get('cargo', 0)} rounds on the truck)",
                                        "veh_crate", (220, 200, 140), p.invent.hands is None))
            if veh.side == p.side and self._can_command_vehicle(veh) and \
                    veh.near(p.x, p.y) <= max(12, int(g.command.voice_range(g))):
                if len(veh.passengers) < MT.riders_capacity(veh):
                    opts.append((f"Order nearby men onto the {veh.vt.name}", "veh_mount_riders", (220, 210, 150), True))
                if veh.crew < veh.vt.crew:
                    opts.append((f"Order a nearby soldier to crew the {veh.vt.name}", "veh_mount_crew", (220, 210, 150), True))
                if any(a is not p for a in veh.passengers):
                    opts.append((f"Order riders off the {veh.vt.name}", "veh_dismount_riders", (220, 195, 140), True))
                if veh.crew > (1 if (p.vehicle is veh and veh.player_crewed) else 0):
                    opts.append((f"Order crew out of the {veh.vt.name}", "veh_dismount_crew", (240, 195, 130), True))
        # our own men and machines: nothing on the list to shoot them with (you still can - aim with f)
        mine = (veh is not None and not veh.dead and veh.side == p.side) or \
            (who is not None and who is not p and who.side == p.side and who.state == "ok")
        if mine or veh is not None:
            opts = [o for o in opts if not (o[1] == "peek" or mine and o[1] in ("aim_at", "fire", "throw", "arty", "flare"))]
        self.open_popup(Popup("", opts, (sx, sy)), lambda v: self._context(v, mx, my))

    def _context(self, v, x, y):
        g = self.game
        if isinstance(v, tuple) and v[0] == "melee":
            who = self._menu_actor_at(x, y)
            if who is not None and who.alive and who.z == g.player.z and max(abs(x - g.player.x), abs(y - g.player.y)) <= 1:
                return self.act(A.melee(g, g.player, who, v[1]))
            return
        if v == "fleet":
            return self._to_the_fleet()
        if isinstance(v, tuple) and v[0] == "invite_actor_ride":
            who = next((a for a in g.actors if a.id == v[1] and a.alive), None)
            veh = next((vh for vh in g.vehicles if vh.id == v[2] and not vh.dead), None)
            if who is not None and veh is not None:
                return self._yell_hop_on(veh, actor=who)
            return
        if isinstance(v, tuple) and v[0] in ("mount_actor_crew", "mount_actor_ride"):
            who = next((a for a in g.actors if a.id == v[1] and a.alive), None)
            veh = next((vh for vh in g.vehicles if vh.id == v[2] and not vh.dead), None)
            if who is not None and veh is not None:
                return self._vehicle_command_action(veh, "mount_crew" if v[0] == "mount_actor_crew" else "mount_riders",
                                                    actor=who)
            return
        if v in ("veh_enter", "veh_force_crew", "veh_ride", "veh_exit", "veh_help", "veh_shells", "veh_crate",
                 "veh_mount_riders", "veh_mount_crew", "veh_dismount_riders", "veh_dismount_crew"):
            from . import maintenance as MT
            veh = g.vehicle_at.get((x, y)) or g.player.vehicle
            if veh is None:
                return
            if v == "veh_enter":
                return self._enter_vehicle(veh)
            if v == "veh_force_crew":
                return self._enter_vehicle(veh, force_crew=True)
            if v == "veh_ride":
                return self._enter_vehicle(veh, ride_only=True)
            if v == "veh_exit":
                return self._vehicle_choice(veh, ("exit", None))
            if v in ("veh_mount_riders", "veh_mount_crew", "veh_dismount_riders", "veh_dismount_crew"):
                return self._vehicle_command_action(veh, v[4:])
            if v == "veh_help":
                return MT.help_with(self, veh)
            if v == "veh_shells":
                return MT.hand_up(self, veh)
            return MT.take_crate(self, veh)
        if v == "chain":
            who = self._menu_actor_at(x, y)
            if who is not None:
                from .ui import ChainState
                self.app.push(ChainState(self.app, g, who))
            return
        if v in ("attach_sq", "release_sq"):
            who = self._menu_actor_at(x, y)
            if who is not None and who.squad is not None:
                sq = who.squad
                if v == "attach_sq":
                    g.command.attached.add(sq.id)
                    g.player.say(f"{sq.short}, you're under my command now!", g.turn, 4)
                    g.msg(f"{sq.name} placed directly under your command.", "good")
                else:
                    g.command.attached.discard(sq.id)
                    g.msg(f"{sq.name} released back to its own chain of command.", "info")
                self.act(50)
            return
        if v == "talk":
            who = self._menu_actor_at(x, y)
            if who is not None:
                from .base import talk
                talk(self, who)
            return
        if v == "chat":
            who = self._menu_actor_at(x, y)
            if who is not None:
                from .talk import open_talk
                open_talk(self, who)
            return
        if v in ("qm", "intel"):
            who = self._menu_actor_at(x, y)
            if who is not None:
                from .qmui import open_intel, open_quartermaster
                return open_quartermaster(self, who) if v == "qm" else open_intel(self, who)
        if v in ("prisoner", "take_wounded", "patch_enemy"):
            who = self._menu_actor_at(x, y)
            if who is not None:
                return self._prisoner(who, v)
        if v in ("give_ammo", "give_dressing", "give_grenade", "give_smoke", "take_prisoner"):
            who = self._menu_actor_at(x, y)
            if who is not None:
                return self._give(who, v)
        if v == "patch":
            who = self._menu_actor_at(x, y)
            if who is not None:
                self._patch_menu(who)
        elif v == "peek":
            self.enter_mode("peek", (x, y))
            self.mode_confirm()
        elif v == "look":
            self.enter_mode("look", (x, y))
        elif v == "go":
            self.start_travel(x, y)
        elif v == "aim_at":
            self.begin_target()
            if self.mode == "target":
                self.cursor = (x, y)
        elif v == "fire":
            self.begin_target()
            if self.mode == "target":
                self.cursor = (x, y)
                self.mode_confirm()
        elif v == "throw":
            gr = [i for i in g.player.inv if i.t.kind == "grenade"]
            if len(gr) == 1:
                self.cook = 0
                self.enter_mode("throw", (x, y), {"item": gr[0]})
            elif len(gr) > 1:
                opts = [(i.name, i, self._item_color(i), True) for i in gr]
                self.open_popup(Popup("Throw which?", opts, self._screen_anchor()),
                                lambda it: (setattr(self, "cook", 0),
                                            self.enter_mode("throw", (x, y), {"item": it})) if it is not None else None)
        elif v == "arty":
            self._fire_mission((x, y))
        elif v == "flare":
            c = A.fire_flare(g, g.player, x, y)
            if c is None:
                g.msg("Click. The flare pistol's empty.", "info")
            self.act(c)
        elif v == "order_move":
            self._order_move((x, y))
        elif v == "order_attack":
            self._order_attack((x, y))
        elif v == "order_suppress":
            if g.player.squad is not None:
                sent, fails = g.command.issue(g, [g.player.squad], "suppress", (x, y))
                if not sent and fails:
                    g.msg(fails[0][1], "warn")
                else:
                    self.act(50)
        elif v == "order_flank":
            if g.player.squad is not None:
                sent, fails = g.command.issue(g, [g.player.squad], "flank", (x, y))
                if not sent and fails:
                    g.msg(fails[0][1], "warn")
                else:
                    self.act(50)
        elif v == "order_smoke":
            self._order_smoke((x, y))
