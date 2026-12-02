"""The Game: owns the world and runs the turn loop."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from numpy.typing import NDArray
    from .brain import SideBrain
    from .data.theatres import TheatreSpec
    from .drill import Drill
    from .duty import Duty
    from .fires import Fires
    from .gamemap import GameMap
    from .skysea import SkySea
    from .strategic import Sector
    from .streaming import Landscape
    from .support import Support

from .constants import cap

import datetime as dt
import math
import re
import os
import pickle
import random
import time
from collections import Counter, deque

import numpy as np

from . import ai as AI
from . import native as _native
from . import tiles as T
from .skills import level as _skill_level
from .ai import Order, Squad
from .brain import SideBrain
from .combat import explode, hit_actor, ignite, settle_recoil
from .judgement import steady as _steady
from .command import CommandState
from .commander import commander_update, update_objectives
from .constants import (ALLIES, AXIS, MAP_H, MAP_W, SIDES, STRATEGIC_TICK, other_side)
from .data.items import ITEMS
from .data.nations import NATIONS
from .data.theatres import THEATRES, theatre_year
from .entities import Actor, Vehicle, make_corpse
from . import translate
from .mapgen import generate
from .senses import (HEAR_THRESHOLD, ONOMATOPOEIA, base_view_range, compute_light, daylight,
                     direction_word, distance_word, player_fov, sound_at)
from .strategic import OPP, Strategic, power
from .support import Support

# saves, the memorial and the error log (FOW_HOME moves them: the tests and tools use a scratch folder)
SAVE_DIR = os.environ.get("FOW_HOME") or os.path.join(os.path.expanduser("~"), ".fogofwar")
SAVE_VERSION = 6          # bump when a load migration is needed; saves since WORLD_SAVE are brought forward
WORLD_SAVE = 6            # the first version on the country as it is now: one ground, no squares (terrain.py)


class RetiredSave(Exception):
    """A campaign from before the country was redrawn: its ground cannot be carried over."""
_NATIVE = {}


def native_lines(nation):
    """Every fixed line this army says in its own language (shouts, acknowledgements, phrases)."""
    s = _NATIVE.get(nation)
    if s is None:
        from .data import ranks as R
        from .data.phrases import all_lines
        s = set(x for v in NATIONS[nation]["shouts"].values() for x in v) | set(all_lines(nation))
        for lst in (R.ACK.get(nation, []), R.REFUSE.get(nation, [])):
            for x in lst:
                s.add(x)
        _NATIVE[nation] = s
    return s


# how far each way of speaking carries (dB at a yard; a shout is 66)
_SPEECH_LOUD = {"whisper": 45, "mutter": 45, "weary": 48, "calm": 50, "pain": 62, "urgent": 64, "hoarse": 62,
                "panic": 68, "yell": 71, "scream": 73}
_VOC_LOUD = {"scream": 73, "shriek": 73, "yell": 71, "groan": 56, "moan": 48, "whimper": 40, "gasp": 44, "grunt": 50,
             "pant": 44, "cough": 54, "retch": 50, "sob": 44, "laugh": 54, "rattle": 40, "hum": 40, "whistle": 46}


def is_native(nation, line):
    import re
    s = native_lines(nation)
    if line in s:
        return True
    from .data.phrases import lang
    from .women import plain
    if plain(lang(nation), line) in s:             # (a woman's form of one of them)
        return True
    for t in s:
        if "{rank}" in t and re.fullmatch(re.escape(t).replace(re.escape("{rank}"), ".+"), line):
            return True
    return False


def an(word: str) -> str:
    return ("an " if word[:1].upper() in "AEIOU" else "a ") + word
EDGE_VEC = {"N": (0, -1), "S": (0, 1), "E": (1, 0), "W": (-1, 0)}
# battlefield sizes (tiles of about two yards) and how many troops a sector holds against the standard one
BATTLEFIELDS = {"standard": (MAP_W, MAP_H, 1.0), "large": (270, 180, 2.0), "huge": (360, 240, 3.0),
                "massive": (480, 320, 5.0)}
DEFAULT_BATTLEFIELD = "large"


class Message:
    __slots__ = ("text", "cat", "turn", "count")

    def __init__(self, text, cat, turn):
        self.text = text
        self.cat = cat
        self.turn = turn
        self.count = 1


class SoundMark:
    __slots__ = ("x", "y", "text", "until", "kind", "color")

    def __init__(self, x, y, text, until, kind, color):
        self.x = x
        self.y = y
        self.text = text
        self.until = until
        self.kind = kind
        self.color = color


class Game:
    # Explicit types for attributes initialized lazily or in enter_sector()
    sector: Sector
    map: GameMap
    player: Actor
    brains: dict[str, SideBrain]
    support: Support
    fires: Fires
    landscape: Landscape | None
    duty: Duty
    drill: Drill | None
    skysea: SkySea | None
    lit: NDArray[np.bool_] | None
    aboard: dict[str, Any] | None
    agent: dict[str, Any] | None
    pow: dict[str, Any] | None
    ship_ashore: dict[str, Any] | None
    renegade: bool
    autopilot: bool
    mission: dict[str, Any] | None
    recon_log: dict[tuple[str, int], dict[str, Any]]
    reported_intel: dict[tuple[str, int], tuple[int, int, int]]
    front_marks: list[dict[str, Any]]
    _cb_warn: list[tuple[int, tuple[int, int], bool]]
    _prefs: dict[str, Any]
    impacts: list[tuple[int, int]]
    death_text: str | None
    death_timeline: list[Any] | None
    victory_text: str | None

    def __init__(self, theatre_id: str, nation: str, role: str | None = None, seed: int | None = None,
                 setup: dict | None = None, **kw):
        from .packs import load_all as _load_packs
        _load_packs()                                   # (content packs first: they may add this theatre)
        if seed is None and (setup or {}).get("seed"):
            try:
                seed = int((setup or {})["seed"])
            except (TypeError, ValueError):
                pass
        self.seed = seed if seed is not None else random.randrange(1 << 30)
        self.rng = random.Random(self.seed)
        self.theatre = THEATRES[theatre_id]
        # the character / scenario creator's choices (anything left out is up to chance or the army)
        self.setup = dict(setup or {})
        from . import difficulty as _diff
        self.difficulty = _diff.make(self.setup.get("difficulty", _diff.DEFAULT),
                                     self.setup.get("difficulty_custom"))
        self.ironman = bool(self.setup.get("ironman"))
        self.run_id = self.setup.get("run_id")
        self.run_code = None
        self.mission = None
        self.theatre_id = theatre_id
        self.year = theatre_year(self.theatre)
        y, mo, d, h, mi = self.theatre["date"]
        self.start_dt = dt.datetime(y, mo, d, h, mi)
        self.clock = 0                    # seconds since start
        self.turn = 0
        self.player_nation = nation
        self.player_side = NATIONS[nation]["side"]
        self.attacker = self.theatre["attacker"]
        self.messages: deque[Message] = deque(maxlen=400)
        self.msg_total = 0
        self.audio_events = []
        self.effects: list[dict] = []
        self.sound_marks: list[SoundMark] = []
        self.shouts_seen: list = []
        self._sound_msgs: dict = {}
        self.pending_explosions: list = []
        self.explosives: list[dict] = []
        self.shells: list[dict] = []
        self.smoke_sources: list[list] = []
        self.waves: list[dict] = []
        self.terrain_dirty = False
        self._dirty_rects: list[tuple[int, int, int, int]] = []
        self.ai_last_whizz = -1
        self.lit: NDArray[np.bool_] | None = None
        self.view_range_cache = 60
        self.player_binoculars = False
        self.stats = Counter()
        self.kills_by: Counter = Counter()
        self.initial_strength = {}
        self.withdrawing = {}
        self.first_battle = True
        self.game_over = False
        self.death_text: str | None = None
        self.death_timeline: Any = None
        self.victory_text: str | None = None
        self.last_whizz_msg = -99
        self.player_orders = ""
        self.orders_turn = -99
        self.weather = self._roll_weather()
        self.weather_turn = 0
        self.wind = (self.rng.choice((-1, 0, 1)), self.rng.choice((-1, 0, 1)))
        # the size of each battlefield, and so how many men a sector holds (see BATTLEFIELDS)
        size = self.setup.get("battlefield") or DEFAULT_BATTLEFIELD
        self.map_w, self.map_h, self.troop_scale = BATTLEFIELDS.get(size, BATTLEFIELDS[DEFAULT_BATTLEFIELD])
        try:
            self.troop_scale *= max(0.25, float(self.setup.get("sim_scale", 1.0) or 1.0))
        except (TypeError, ValueError):
            pass
        self.strategic = Strategic(self.theatre, self.rng, self.year, scale=self.troop_scale)
        self.sector = cast("Sector", None)
        self.map = cast("GameMap", None)
        self.actors: list[Actor] = []
        self.vehicles: list[Vehicle] = []
        self.squads: list[Squad] = []
        self.soldier_at: dict[tuple[int, int], Actor] = {}
        self.soldier_at_z: dict[tuple[int, int, int], Actor] = {}          # (x, y, z) -> actor on an upper floor or in a cellar
        self.vehicle_at: dict[tuple[int, int], Vehicle] = {}
        self.brains = {}
        self.player = cast("Actor", None)
        self.briefing: list[str] = []
        self._arr_turn = -1
        self._arr: tuple[NDArray[np.float32], list[Actor]] | None = None
        self._enemy_arr: dict[str, Any] = {}
        self.support = cast("Support", None)
        self.companions: list[Actor] = []
        self.auto_path: list[tuple[int, int]] | None = None
        self.sector_log: list[str] = []
        self.last_strategic = 0
        self.captured = Counter()
        self.start_real = time.time()
        self.command = CommandState()
        from .duty import Duty
        self.duty = Duty()
        from .hierarchy import Hierarchy
        self.hierarchy = Hierarchy()      # who commands what, all the way up (and what you know of it)
        from .operations import Operations
        self.ops = Operations()           # your divisions and corps, if you command on that scale
        self.domain = "land"              # land / air / sea: where the war is for you right now
        self.skysea = None                # the air and sea world, while you're in it
        self.renegade = False             # your own side has turned on you
        self.pow = None                   # captivity, if you surrendered
        self.no_quarter = Counter()       # sides that have seen their surrendered men shot
        self.noise = 0.0                  # how loud the battle is around you (drowns out shouted orders)
        self._banter_replies = []
        from . import scenarios as SC
        sid = self.setup.get("scenario") or "front"
        service = self.setup.get("service") or "army"
        if self.setup.get("vehicle"):
            if service != "army":
                raise ValueError("A ground vehicle assignment requires Army service.")
            # An explicit vehicle start takes precedence over a random solo/POW opening.
            if sid not in ("front", "assault", "defence", "armour", "encircled", "rearguard", "gunline"):
                sid = "front"
            if role is None:
                role = "tank_crew"
            self.setup["no_special"] = True
        unit = self.setup.get("unit")
        if unit and str(unit).startswith("notable:"):
            # a famous division: it's in this battle (and the men of your company carry its regiments)
            from .data.notable import NOTABLE, division
            nd = NOTABLE.get(unit.split(":", 1)[1])
            if nd is not None:
                div = division(nd, self.theatre.get("id"))
                divs = dict(self.theatre.get("divisions") or {})
                nd_nat = str(nd["nation"])
                have = list(divs.get(nd_nat, []))
                if div not in have:
                    divs[nd_nat] = [div] + have
                    self.theatre = cast("TheatreSpec", {**self.theatre, "divisions": divs})
            unit = None
        if unit and unit != "regular":
            from .data.special import SPECIAL
            d = SPECIAL.get(unit)
            if d is not None:
                if role is None:
                    role = d.get("role")
                scen = d.get("scenario")
                if sid == "random" and scen:
                    sid = scen
                    if sid.startswith("air:"):
                        service = self.setup["service"] = "air"
        if sid == "random" and service == "army":
            sid = SC.pick(self.rng, self.theatre, self.player_side)
        if not SC.eligible(sid, self.theatre, self.player_side):
            sid = "front"
        if sid == "partisans":
            pnat = SC.partisan_nation(self.theatre)
            if pnat:
                self.player_nation = pnat
        if role == "artilleryman" and service == "army" and not (sid or "").startswith(("air:", "sea:")):
            sid = "gunline"                    # a gunner's place is at his gun
        self.scenario = sid
        if service != "army" and role is None:
            from .data.roles import SERVICE_ROLES
            role = self.rng.choice(SERVICE_ROLES[service][:4] if service == "navy" else SERVICE_ROLES[service])
        if role is None and sid in SC.SCENARIOS and SC.SCENARIOS[sid]["role"] and not self.setup.get("role_random"):
            role = str(SC.SCENARIOS[sid]["role"])
        self._start(role)
        from .intelligence import strategic_reports, copy_map
        strategic_reports(self, initial=True)
        copy_map(self)
        from .recognition import state as personnel_state
        personnel_state(self)

    # ================================================================== setup
    def _roll_weather(self):
        w = self.theatre.get("weather", {"clear": 1})
        return self.rng.choices(list(w), list(w.values()))[0]

    def _start(self, role):
        rng = self.rng
        st = self.strategic
        side = self.player_side
        special = self.theatre.get("special", set())
        # choose a starting sector
        cands = []
        for s in st.sectors():
            if not s.playable:
                continue
            if f"paradrop_{side}" in special:
                if s.units[side] and s.control == other_side(side):
                    cands.append(s)
            elif "landing" in special:
                if s.biome == "beach":
                    cands.append(s)
            elif st.is_front(s, side) and s.control == side:
                cands.append(s)
            elif s.control == other_side(side) and st.is_front(s, other_side(side)) and side == self.attacker:
                pass
        if not cands:
            cands = [s for s in st.sectors() if s.playable and s.control == side] or \
                    [s for s in st.sectors() if s.playable]
        start = rng.choice(cands)
        from . import scenarios as SC
        forced = SC.choose_start(self, self.scenario, side)
        if forced is None and not any(k.startswith("paradrop") or k == "landing" for k in special):
            forced = self._headquarters_start(role, side)     # a general's headquarters is behind the line
        if forced is not None:
            start = forced
        # attacker front sectors: the battle is in the enemy sector next door
        if forced is not None:
            pass
        elif "landing" in special and side == self.attacker and start.biome == "beach":
            sea = [n for n in st.neighbors(start) if n.biome == "sea"]
            if sea:
                start.units[side].update(st._detach(sea[0].units[side], 0.35))
                if sum(start.units[side].values()) < 4 * self.troop_scale:
                    start.units[side]["inf"] += st.sc(rng.randint(5, 8))
                    start.units[side]["mg"] += st.sc(1)
                    start.units[side]["eng"] += st.sc(1)
                    start.units[side]["hq"] += 1
        elif not any(k.startswith("paradrop") for k in special):
            enemy_nb = [n for n in st.neighbors(start) if n.control == other_side(side) and n.playable]
            if enemy_nb:
                if side == self.attacker or rng.random() < 0.5:
                    # we attack into the enemy sector
                    target = rng.choice(enemy_nb)
                    target.units[side].update(st._detach(start.units[side], 0.6))
                    start = target
                else:
                    # the enemy attacks us
                    src = rng.choice(enemy_nb)
                    start.units[other_side(side)].update(st._detach(src.units[other_side(side)], 0.6))
        # make sure there is a fight (not at the gun line, or a headquarters: the fight there is miles away)
        for s2 in SIDES:
            if self.scenario == "gunline" or self.__dict__.get("_hq_start"):
                break
            if sum(start.units[s2].values()) == 0:
                start.units[s2]["inf"] += st.sc(rng.randint(3, 6))
                start.units[s2]["mg"] += st.sc(1)
        # attackers concentrate for the assault: give them a fighting chance
        att_side, _ = self._local_attacker(start)
        if att_side is not None:
            dfn = other_side(att_side)
            pa, pd = power(start.units[att_side]), power(start.units[dfn])
            while pa < pd * 1.25:
                start.units[att_side]["inf"] += 1
                if rng.random() < 0.25:
                    start.units[att_side]["mg"] += 1
                if rng.random() < self.theatre["armor"].get(att_side, 0.3) * 0.4:
                    start.units[att_side]["tank"] += 1
                pa = power(start.units[att_side])
        self.enter_sector(start, entry_edge=None)
        from . import vehicle_start
        vehicle_start.prepare(self, role)
        p, notes = __import__("fow.spawn", fromlist=["create_player"]).create_player(self, self.player_nation, role)
        self.player = p
        p.body.__dict__["_diff_bleed"] = self.difficulty.get("player_bleed", 1.0)
        from .data.roles import service_of
        p.service = self.setup.get("service") or service_of(p.role)
        self._apply_setup(p, notes)
        if p.service in ("air", "navy") and not self.scenario.startswith(("air:", "sea:")):
            self.scenario = SC.pick_service_mission(self, p.service, p.role) or "front"
        SC.setup_player(self, self.scenario, notes)
        vehicle_start.assign(self, p, notes)
        self.first_battle = False
        self.initial_strength = {s: self.side_strength(s) for s in SIDES}
        self.command.organise(self)
        from .commander import replan_opening
        replan_opening(self)                 # (the opening plan again, now there are platoons to give parts to)
        notes += self._command_notes()
        if self.scenario == "pow":
            from .pow import start_in_camp
            notes.append(start_in_camp(self))
        if self.scenario in SC.SCENARIOS and self.scenario != "front":
            notes.insert(0, f"[{SC.SCENARIOS[self.scenario]['name']}] {SC.SCENARIOS[self.scenario]['desc']}")
        from .politics import start as _politics_start
        _politics_start(self)
        self.briefing = self._make_briefing(notes)
        from . import diary as _diary
        _diary.start(self)
        self.update_orders(force=True)
        self.player_fov()

    def _headquarters_start(self, role, side):
        """Regiment commanders and up command from a headquarters behind the front - a regiment's a sector or
        so back, a division's two, a corps' or an army's three or more - with the fighting next door and the
        staff screen (G) to go forward and see.  None for everyone else."""
        from .spawn import COMMAND_ROLES
        grade = COMMAND_ROLES.get(role or "", 0)
        if grade < 13:
            return None
        st = self.strategic
        depth = {13: 1, 14: 2, 15: 2, 16: 3, 17: 3, 18: 4}.get(grade, 2)
        own = [s for s in st.sectors() if s.playable and s.control == side]
        if not own:
            return None
        def gap(s):
            return st._front_distance(s, side)
        cands = [s for s in own if s.installs(side, "hq") and gap(s) >= 1]
        near = [s for s in cands if gap(s) <= depth + 1] or cands
        if not near:
            near = [s for s in own if gap(s) >= min(depth, max(gap(o) for o in own))]
        if not near:
            return None
        s = min(near, key=lambda s: (abs(gap(s) - depth), self.rng.random()))
        if not s.installs(side, "hq"):
            s.installations.append(["hq", side, True])
        for sd in SIDES:
            if sd != side:
                s.units[sd] = Counter()                  # no enemy at headquarters
        s.units[side]["hq"] = max(1, s.units[side].get("hq", 0))
        s.units[side]["inf"] = max(2, s.units[side].get("inf", 0))
        self._hq_start = True
        return s

    def _join_notable(self, p, key, notes):
        """You chose a famous division: your papers (and your section's) carry its real regiments; veterans
        know their business."""
        from .data.nations import notable_designation
        from .data.notable import NOTABLE, label
        d = NOTABLE.get(key)
        if d is None or d["nation"] != p.nation:
            return
        text = notable_designation(self.rng, p.nation, d, self.theatre_id)
        if d.get("service"):
            p.__dict__["service"] = d["service"]
        mates = [m for m in (p.squad.members if p.squad is not None else [p])]
        for m in mates:
            if d.get("service"):
                m.__dict__["service"] = d["service"]
            m.unit = text
            if d.get("veteran") and m.is_player is False and self.rng.random() < 0.35:
                m.traits.add("veteran")
            if d.get("veteran"):
                m.morale = min(100, m.morale + 5)
        p.unit = text
        notes.append(f"You serve with the {label(d)}. {d['desc']}")

    def _apply_setup(self, p, notes):
        """The creator's choices: name, rank, traits, weapon, extra kit, and whether the start is kind."""
        su = self.setup
        unit = su.get("unit")
        if unit is None and not su.get("no_special"):
            # now and then the army sends you somewhere unusual
            from .data.special import SPECIAL, for_player
            cands = [k for k in for_player(p.nation, self.year, self.theatre_id, p.__dict__.get("service", "army"))
                     if SPECIAL[k]["role"] == p.role or self.rng.random() < 0.3]
            if cands and self.rng.random() < 0.04:
                unit = self.rng.choice(cands)
                from .data import women as W
                if (p.female and unit in W.MEN_ONLY) or (su.get("sex") == "man" and W.women_only(unit)):
                    unit = None            # (not somewhere she - or he - was ever sent: the dice stand, the posting doesn't)
        if unit and str(unit).startswith("notable:"):
            self._join_notable(p, unit.split(":", 1)[1], notes)
            unit = None
        if unit and unit != "regular":
            from .data.special import SPECIAL, eligible
            if unit in SPECIAL and not eligible(unit, p.nation, self.year, self.theatre_id,
                                                p.__dict__.get("service", "army")):
                notes.append(f"(The {SPECIAL[unit]['name']} took no {NATIONS[p.nation]['adj']} volunteers "
                             f"there and then: you serve with your own army's line.)")
                unit = None
        if unit and unit != "regular":
            from .data.special import SPECIAL
            from .spawn import apply_special
            apply_special(self, p, unit)
            notes.append(f"You serve with the {SPECIAL[unit]['name']}. {SPECIAL[unit]['desc']}")
        from .entities import Item
        from .data.items import ITEMS
        if su.get("name"):
            nm = su["name"].strip()
            if nm:
                p.name = nm                       # (last name and full name follow from it)
                p.keep_name = True                # (and nothing else does: who is a woman is chosen, not read off it)
        if su.get("rank") is not None:
            from .data.rank_profiles import available, assign
            selection = next((r for r in available(p.nation, p.__dict__.get("service", "army"), self.year)
                              if r.key == su["rank"]), None)
            if selection:
                assign(p, selection)
            else:
                p.rank = max(0, min(18, int(su["rank"])))
        if su.get("traits") is not None:
            p.traits = set(su["traits"])
        from . import physique, women
        no = women.refused(self, p)
        if no:
            notes.append(no)
        physique.settle(p)                        # (the body of who he has turned out to be: a strong back, a woman's frame)
        wid = su.get("weapon")
        if wid and wid in ITEMS:
            w = Item(wid)
            p.add_item(w)
            p.wield(w)
            from .ammo import give_loads
            try:
                give_loads(p, w, 4)
            except Exception:
                pass
        for tid, n in (su.get("kit") or {}).items():
            if tid in ITEMS and n:
                it = Item(tid, n)
                if p.add_item(it) is None:
                    # no room: you'd have found a haversack for it
                    if p.invent.slots.get("pack") is None and "backpack" in ITEMS:
                        p.invent.slots["pack"] = Item("backpack")
                        p.invent.slots["pack"].where = "pack"
                    if p.add_item(it) is None:
                        notes.append(f"You couldn't find room for the {it.name}.")
        if su.get("fair"):
            # no unfair start: heal whatever the opening did, clear jams, rejoin the squad
            for k in p.body.hp:
                p.body.hp[k] = p.body.max[k]
            p.body.wounds = [] if hasattr(p.body, "wounds") else p.body.__dict__.get("wounds")
            if p.weapon is not None:
                p.weapon.jammed = False

    def _make_briefing(self, notes):
        p = self.player
        th = self.theatre
        n = NATIONS[p.nation]
        lines = [
            f"{th['name'].upper()}: {th['battle']}",
            f"{self.datetime_str(exact=True)}",
            "",
            th["desc"],
            "",
            f"You are {p.rank_full} {p.name}, {n['adj']} {n['army']}.",
            f"{p.unit}.",
            f"Role: {p.role_name}. {__import__('fow.data.roles', fromlist=['ROLES']).ROLES[p.role]['desc']}",
        ]
        if p.traits:
            from .spawn import TRAITS
            lines.append("You are: " + ", ".join(TRAITS[t] for t in sorted(p.traits)) + ".")
        from . import kitstrip
        lines.append("")
        lines.append(kitstrip.KIT_LINE)      # (the briefing shows the kit itself under this: ui.BriefingState)
        if p.weapon is not None and p.weapon.t.kind == "gun" and p.ammo_count(p.weapon) <= 0:
            lines.append("Your pouches are empty. Draw rounds at the stores before you go up.")
        lines.append("")
        lines.append(f"Sector: {self.sector.name} ({self.sector_desc()}).")
        lines += self._briefing_orders()
        if self.__dict__.get("landing") is not None:
            from .landing import briefing as _landing_briefing
            lines += _landing_briefing(self)      # the landing table, your beach, the fire plan
        if self.scenario not in ("pow",) and not self.scenario.startswith(("air:", "sea:")):
            from . import scenarios as _SC
            lines.append("")
            lines += _SC.briefing_help(self)
        lines += notes
        return lines

    def _briefing_orders(self):
        """What you've been told to do, as it stands in the orders book when the battle opens, and the
        company's plan behind it. (The briefing gave the war, the kit and the way to the aid post, and
        never the order.)"""
        if self.map is None or self.__dict__.get("domain", "land") != "land" or self.scenario in ("pow", "drill"):
            return []
        try:
            from .orders import book, announcement
            entries = book(self)
            said, _task = announcement(self, entries)
        except Exception:
            if os.environ.get("FOW_DEBUG"):
                raise
            return []
        if not said:
            return []
        gov = next(o for o in entries if o["governing"])
        out = ["", "Your orders. " + (said[said.index("): ") + 3:] if said.startswith("ORDERS (") else said)]
        if gov.get("detail"):
            out.append(f"The plan. {gov['detail']}")
        return out

    def _command_notes(self):
        cmd = self.command
        p = self.player
        out = []
        f = cmd.billet
        if f is not None:
            n = len(f.live_squads())
            head = f"You command {f.title() if f.echelon == 'platoon' else f.name}"
            if f.acting:
                head += " - acting: there's no one more senior left"
            out.append(f"{head}. {n} unit{'s' if n != 1 else ''} on this field answer to you. (C: command)")
            if f.echelon not in ("platoon", "company", "battalion"):
                out.append("The rest of your command is spread across the front. The war map (m) is where "
                           "you move it.")
        elif cmd.billet_squad is not None:
            out.append("Your men look to you for orders. (O: orders, C: command)")
        from .data.ranks import LT2
        if p.rank >= LT2 and f is None:
            out.append("As an officer you can take command of any unit whose leader you outrank. (C)")
        return out

    def sector_desc(self):
        from .strategic import BIOME_NAME
        s = self.sector
        return BIOME_NAME.get(s.biome if s.biome != "beach" else "beach", s.biome)

    # ================================================================== sectors
    def enter_sector(self, sector, entry_edge=None, companions=()):
        landscape = self.__dict__.get('landscape')
        if landscape is not None:
            return landscape.enter(self, sector)
        st = self.strategic
        recall = self.__dict__.get("field_order")
        if recall and recall.get("sector") != (sector.x, sector.y):
            self.__dict__.pop("field_order", None)
        self.sector = sector
        sector.visited = True
        st.touch(sector.x, sector.y, 3)          # the world goes on: make the ground around here
        going_in = self._attack_arrives(sector)
        spec, att, att_edge = self.sector_spec(sector)
        self.attacker = att
        self.att_edge = att_edge
        self.def_edge = OPP.get(att_edge) if att_edge else None
        self.actors = []
        self.vehicles = []
        self.squads = []
        self.peek_at = {}
        if self.player is not None:
            self.player.peek = None
        self.soldier_at = {}
        self.soldier_at_z = {}
        self.vehicle_at = {}
        self.explosives = []
        self.shells = []
        self.pending_explosions = []
        self.waves = []
        self.smoke_sources = []
        self.effects = []
        self.sound_marks = []
        if self.support is not None:
            self.support.queue = []
            self.support.clear_air()
        # a litter team on its way to where you were won't find you here
        mv = self.__dict__.get("medevac")
        if mv is not None and mv.get("stage") in ("coming", "carrying"):
            self.__dict__["medevac"] = None
            if self.player is not None:
                self.player.ai.pop("carried_by", None)
            self.msg("(The litter team you called won't find you here. Call again if you need them.)", "info")
        # shells on their way to the last place, and warnings about them, stay there
        self.__dict__.pop("intel_pending", None)
        self.__dict__.pop("_counter_battery", None)
        self.__dict__.pop("_cb_warn", None)
        fresh = sector.saved is None
        prepared = self.__dict__.get('_destination_maps', {}).pop((sector.x, sector.y), None)
        if prepared is not None:
            self.map = prepared
        elif not fresh:
            self.map = self._load_map(sector)
        else:
            # the ground you've been looking at across the edge is the ground you walk into
            hit = self.__dict__.get("_nb_cache", {}).pop((sector.x, sector.y), None)
            self.map = hit[1] if hit is not None and hit[0] == self._spec_key(sector, spec) and \
                not isinstance(hit[1], tuple) else generate(spec)
        self.__dict__.get("_nb_cache", {}).clear()
        self.brains = {s: SideBrain(self, s) for s in SIDES}
        if self.support is None:
            self.support = Support(self)
        self.update_view_range()
        from .spawn import populate
        populate(self, sector, att, att_edge)
        from .homefront import populate as civilians_populate
        civilians_populate(self)
        for security in sector.__dict__.get("security", {}).values():
            security["initialized"] = False
            security["patrols"] = []
        ag = self.__dict__.get("agent")
        if ag:
            ag.update(tx=None, hunt=None, df=0., df_pos=None)
        try:
            f = self.support.fires
            f.populate(self)
            f.link_mortars(self)               # the battalion's mortars here are real squads on the map
        except Exception:
            if os.environ.get("FOW_DEBUG"):
                raise
        if fresh:
            from .loot import scatter
            try:
                scatter(self)
            except Exception:
                if os.environ.get("FOW_DEBUG"):
                    raise
        # companions arrive with the player
        if companions:
            self._place_companions(companions, entry_edge)
        for b in self.brains.values():
            b.update(force=True)
        self.brains[SIDES[1]].last_update -= SideBrain.EVERY // 2      # the two sides think on different turns
        # initial orders
        for s in SIDES:
            commander_update(self, s)
        if going_in and att:
            self._attack_under_way(sector, att, att_edge)
        self.sector_log.append(f"{self.datetime_str()} - entered {sector.name}")
        if getattr(self, "command", None) is not None:
            self.command.on_new_battle(self)

    def _attack_arrives(self, sector):
        """Walking into ground that's being attacked on the war map: the attackers are on their way in,
        from the sector they're attacking out of.  Returns the attack (or None)."""
        st = self.strategic
        at = st.attack_on(sector.x, sector.y) if hasattr(st, "attack_on") else None
        if at is None:
            return None
        side = at["side"]
        if power(sector.units[side]) < 1.0 and at.get("src"):
            src = st.at(*at["src"])
            if src is not None and src is not sector and src.control == side:
                sector.units[side].update(st._detach(src.units[side], 0.5))
        return at if power(sector.units[side]) > 0 and power(sector.units[other_side(side)]) > 0 else None

    def _attack_under_way(self, sector, att, att_edge):
        """You've arrived in the middle of it: the guns are already firing and the first wave is going in."""
        from .constants import COMPASS_WORD
        where = COMPASS_WORD.get(att_edge, "")
        p = self.player
        lvl = self.theatre["arty"].get(att, 0.5)
        objs = self.map.objectives
        if objs and self.rng.random() < 0.35 + lvl * 0.6:
            for o in objs:
                if o.owner != att and self.rng.random() < 0.7:
                    self.support.barrage(att, o.x, o.y, 7, int(14 * lvl) + 5, delay=self.rng.randint(15, 120))
        if att == p.side:
            self.msg(f"The attack on {sector.name} is going in. Our first wave is moving up from the {where}; "
                     f"the rest are coming behind.", "radio")
        else:
            self.msg(f"{sector.name} is under attack from the {where}. The shelling has started - they're coming.",
                     "warn")

    # ------------------------------------------------ attacks out of this battlefield, and next door
    SALLY_KIND = {"rifle": "inf", "assault": "inf", "volkssturm": "inf", "mg": "mg", "mortar": "mortar",
                  "at": "at", "sniper": "sniper", "engineer": "eng"}

    def _sally(self, side, dst_key, edge):
        """A war-map attack out of the sector you're standing in: part of the troops here form up and
        march off the map edge into it - you watch them go (and can follow them)."""
        st = self.strategic
        dst = st.at(*dst_key)
        if dst is None or edge is None:
            return
        sal = self.__dict__.setdefault("sallies", {})
        if self.turn - sal.get(dst_key, -99999) < 1800:
            return                                         # the last lot is still on its way
        p = self.player
        # In the moving world the sector next door is the same ground a little further on.  Nobody marches to
        # a map edge to be turned into a counter there (that ground is counted from its men, and the counter
        # was gone by the next tick while the men stood at the buffer's edge outside the war): the units in the
        # sector the attack starts from are ordered into it, and walk.
        land = self.__dict__.get("landscape")
        land = land if land is not None and land.frame is self.map else None
        src_key = (dst_key[0] - EDGE_VEC[edge][0], dst_key[1] - EDGE_VEC[edge][1])
        cands = []
        for sq in self.squads:
            if sq.side != side or sq.gone or sq is p.squad or sq.player_led or sq.__dict__.get("sally"):
                continue
            if land is not None and land.squad_key(sq) != src_key:
                continue
            if getattr(sq, "no_count", False) or sq.kind in ("hq",) or sq.order.kind == "retreat":
                continue
            if any(v.static for v in sq.vehicles):
                continue                                   # the guns stay in their pits
            men = [a for a in sq.members if a.active and not a.downed and not a.is_player]
            veh = [v for v in sq.vehicles if v.active and v.mobile]
            if len(men) >= 3 or veh:
                cands.append(sq)
        if len(cands) < 2:
            return                                         # a garrison stays
        self.rng.shuffle(cands)
        cands.sort(key=lambda q: -q.strength())
        go = cands[:max(1, len(cands) // 2)]
        sal[dst_key] = self.turn
        from .ai import Order
        for sq in go:
            anc = sq.anchor() or (self.map.w // 2, self.map.h // 2)
            if land is not None:
                sq.order = Order("attack", target=self._sally_target(land, dst_key, side, anc), radius=10,
                                 issued=self.turn, src="player")
                sq.arrived = False
                continue
            tgt = self._edge_exit_point(edge, anc)
            sq.sally = dict(dst=dst_key, edge=edge, turn=self.turn, out=0, tgt=tgt,
                            ht=any(v.vt.vtype == "halftrack" for v in sq.vehicles))
            sq.order = Order("move", target=tgt, radius=2, issued=self.turn, src="player")
            sq.arrived = False
        from .constants import COMPASS_WORD
        n = sum(len([a for a in sq.members if a.active]) for sq in go)
        nv = sum(len([v for v in sq.vehicles if v.active]) for sq in go)
        self.msg(f"Orders come down: {len(go)} of the units here form up and move out to the "
                 f"{COMPASS_WORD.get(edge, edge)} - {n} men" + (f" and {nv} vehicles" if nv else "") +
                 f" - for the attack on {dst.name}.", "radio")

    def _sally_target(self, land, dst_key, side, near):
        """Where an attack into the next sector of the moving world is going: the nearest ground there that
        isn't ours yet, else a little way over the boundary straight ahead."""
        m = self.map
        ox, oy = land.origin
        x0, y0 = dst_key[0] * land.w - ox, dst_key[1] * land.h - oy
        objs = [o for o in m.objectives if o.owner != side and x0 <= o.x < x0 + land.w and y0 <= o.y < y0 + land.h]
        if objs:
            o = min(objs, key=lambda o: (o.x - near[0]) ** 2 + (o.y - near[1]) ** 2)
            return o.x, o.y
        x = max(x0 + 20, min(x0 + land.w - 21, near[0]))
        y = max(y0 + 20, min(y0 + land.h - 21, near[1]))
        x, y = max(2, min(m.w - 3, x)), max(2, min(m.h - 3, y))
        from .spawn import free_tile_near
        return free_tile_near(self, x, y, 10) or (x, y)

    def _edge_exit_point(self, edge, near, radius=10, rng=None):
        landscape = self.__dict__.get('landscape')
        if landscape is not None and landscape.frame is self.map:
            return landscape.exit_point(self, edge)
        from .spawn import free_tile_near
        m = self.map
        x, y = near
        if edge == "N":
            x, y = max(3, min(m.w - 4, x)), 0
        elif edge == "S":
            x, y = max(3, min(m.w - 4, x)), m.h - 1
        elif edge == "W":
            x, y = 0, max(3, min(m.h - 4, y))
        else:
            x, y = m.w - 1, max(3, min(m.h - 4, y))
        pt = free_tile_near(self, x, y, radius, rng=rng) or free_tile_near(self, x, y, 10, rng=rng)
        return pt or (x, y)

    def _edge_gap(self, edge, x, y):
        m = self.map
        return {"N": y, "S": m.h - 1 - y, "W": x, "E": m.w - 1 - x}.get(edge, 99)

    def _sally_tick(self):
        """Men and vehicles who reach the edge are gone into the attack next door."""
        st = self.strategic
        for sq in list(self.squads):
            sal = sq.__dict__.get("sally")
            if not sal:
                continue
            dst = st.at(*sal["dst"])
            e = sal["edge"]
            if sq.order.kind != "move" or tuple(sq.order.target or ()) != tuple(sal["tgt"]):
                sq.sally = None                            # re-tasked on the way (a fight here, new orders)
                continue
            if sq.arrived:
                # at the start line: over the edge, every man of them, not a defensive line short of it
                for a in sq.members:
                    if not a.active or a.vehicle is not None:
                        continue
                    pos = sq.positions.get(a.id)
                    if pos is None or self._edge_gap(e, *pos) > 1:
                        sq.positions[a.id] = self._edge_exit_point(e, (a.x, a.y), 3)
            for a in list(sq.members):
                if a.active and not a.downed and not a.is_player and a.vehicle is None and \
                        self._edge_gap(e, a.x, a.y) <= 2:
                    self.remove_actor(a)
                    a.state = "departed"
                    sq.members.remove(a)
                    sal["out"] += 1
                    self.stats["sent_forward"] = self.stats.get("sent_forward", 0) + 1
            for v in list(sq.vehicles):
                if v.active and self._edge_gap(e, v.x, v.y) <= 5 and not v.player_crewed:
                    rider = self.player if self.player.vehicle is v else None
                    if rider is not None:
                        # you only hitched a ride: at the start line they put you off before they go over
                        from .actions import exit_vehicle
                        if exit_vehicle(self, rider) is None:
                            continue                       # nowhere to set you down: they wait
                        self.msg(f"The {v.vt.name} halts at the start line. \"Off! This is as far as you ride.\" "
                                 f"You climb down and it grinds on over the edge of the map.", "warn")
                    for pa in list(v.passengers):
                        self.remove_actor(pa)
                        pa.state = "departed"
                        if pa in sq.members:
                            sq.members.remove(pa)
                    self.lift_vehicle(v)
                    v.x = v.y = -99
                    if v in self.vehicles:
                        self.vehicles.remove(v)
                    sq.vehicles.remove(v)
                    if dst is not None:
                        k = "ht" if v.vt.vtype == "halftrack" else "td" if v.vt.vtype in ("td", "spg") else "tank"
                        if v.vt.vtype not in ("truck", "car"):
                            dst.units[sq.side][k] += 1
            left = [a for a in sq.members if a.active and not a.downed and a.vehicle is None]
            if not left and not sq.vehicles:
                if dst is not None and not sal["ht"] and sal["out"] >= max(2, sq.initial * 0.3):
                    dst.units[sq.side][self.SALLY_KIND.get(sq.kind, "inf")] += 1
                    st.note_attack(dst, sq.side, self.sector, planned=True)
                sq.sally = None
                sq.gone = not sq.members and not sq.vehicles
            elif self.turn - sal["turn"] > 2400 or sq.order.kind == "retreat" or sq.state == "rout":
                sq.sally = None                            # couldn't get through: they stay and fight here
                from .ai import Order
                sq.order = Order("hold", issued=self.turn)

    def _front_noise(self):
        """An attack going in next door: you hear it, and at night you see the flashes over the edge."""
        st = self.strategic
        near = st.attacks_near(self.sector) if hasattr(st, "attacks_near") else []
        if not near:
            return
        rng = self.rng
        m = self.map
        heard = self.__dict__.setdefault("front_heard", {})
        for n, at in near:
            e = st.neighbor_dir(self.sector, n)
            if e is None:
                continue
            k = (n.x, n.y)
            heat = 0.5 + 0.5 * min(1.0, power(n.units[at["side"]]) / 12.0) if n.units else 0.5
            if rng.random() > 0.35 * heat:
                continue
            # somewhere in the near half of the next sector, roughly across from you
            p = self.player
            ax = int(max(-10, min(m.w + 10, p.x + rng.gauss(0, 30))))
            ay = int(max(-10, min(m.h + 10, p.y + rng.gauss(0, 22))))
            deep = rng.randint(12, 70)
            x, y = {"N": (ax, -deep), "S": (ax, m.h - 1 + deep), "W": (-deep, ay), "E": (m.w - 1 + deep, ay)}[e]
            r = rng.random()
            if r < 0.55:
                self.distant_sound(x, y, rng.randint(62, 80), "gunfire", "rifle and machine-gun fire")
            elif r < 0.85:
                self.distant_sound(x, y, rng.randint(85, 105), "explosion", "the crump of shells",
                                   power=rng.randint(40, 160))
            else:
                self.distant_sound(x, y, rng.randint(78, 95), "cannon", "tank guns")
            # flashes and smoke over the edge, where you can see it
            near = rng.randint(3, 12)
            bx, by = {"N": (x, -near), "S": (x, m.h - 1 + near), "W": (-near, y), "E": (m.w - 1 + near, y)}[e]
            if r >= 0.55 or self.is_night():
                self.effects.append(dict(t=self.turn, kind="flash", x=bx, y=by))
            marks = self.__dict__.setdefault("front_marks", [])
            if r >= 0.55 and len(marks) < 40:
                marks.append(dict(x=bx, y=by, until=self.turn + rng.randint(60, 240)))
            if heard.get(k, -1e9) < self.turn - 1200:
                heard[k] = self.turn
                from .constants import COMPASS_WORD
                who = "our" if at["side"] == self.player_side else "their"
                self.msg(f"Heavy firing to the {COMPASS_WORD.get(e, e)}: {who} attack on {n.name} has gone in.",
                         "sound")
        marks = self.__dict__.get("front_marks")
        if marks:
            self.front_marks = [mk for mk in marks if mk["until"] >= self.turn]

    def distant_sound(self, x, y, loud, kind, desc, power=0):
        """A sound from off the map - the battle next door: heard, and guessed at, never seen."""
        from .senses import direction_word, distance_word
        from .weather import masking
        p = self.player
        if p is None or not p.body.conscious:
            return
        self.audio(kind, x, y, loud, None, power, None)
        lx, ly = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
        d = math.hypot(x - lx, y - ly)
        lvl = loud - 20 * math.log10(max(1.0, d)) - masking(self)
        if p.body.deaf > 0:
            lvl -= 35
        if lvl < HEAR_THRESHOLD:
            return
        err = d * 0.12
        text = self._onomatopoeia(kind, None, power)
        if text:
            self.add_sound_mark(int(x + self.rng.gauss(0, err)), int(y + self.rng.gauss(0, err)), text,
                                3 if kind == "explosion" else 2, kind)
        key = (kind, desc, direction_word(x - lx, y - ly), distance_word(d))
        self._sound_msgs[key] = self._sound_msgs.get(key, 0) + 1

    def go_forward(self, target_key):
        """Record a staff visit for ordinary travel; never advance time or teleport."""
        goal = tuple(target_key)
        target = self.strategic.at(*goal,create=True)
        if not target.playable:
            return "There is no land route to that destination."
        if (self.sector.x,self.sector.y) == goal:
            return "You're there."
        from .base import _next_edge
        edge = _next_edge(self,goal)
        if edge is None:
            return "There is no known route there."
        self.field_order = dict(authority=self.player.rank,who=self.player.full_name,
            reason='Your chosen staff visit.',issued=self.turn,edge=edge,
            sector=(self.sector.x,self.sector.y),journey=goal,
            text=f'Proceed to {target.name}. Travel by the actual roads and ground.')
        self.order_focus = 'field'
        self.update_orders(force=True)
        return f'Route to {target.name} marked. F7 follows it until contact or a decision.'

    def _skip_time(self, n):
        """Time on the road: the war goes on without you watching it."""
        t0 = self.turn
        self.turn += n
        self.clock += n                       # the sun moves too
        for k in range(t0 // STRATEGIC_TICK + 1, self.turn // STRATEGIC_TICK + 1):
            self._strategic_tick()
        for w in self.waves:
            w["turn"] = max(self.turn, w["turn"])

    def world(self):
        """The country as the ground reads it (terrain.py): what the war map says of each place, made yet or not."""
        st = self.strategic
        w, h = self.__dict__.get("map_w", MAP_W), self.__dict__.get("map_h", MAP_H)
        wd = self.__dict__.get("_world")
        if wd is None or wd.tag != (id(st), w, h):
            from . import terrain
            th = self.theatre
            base = dict(climate=th["climate"], east=th["sides"][ALLIES][0][0] == "ussr", theatre=self.theatre_id,
                        special=th.get("special", set()))
            wd = terrain.World(w, h, st.seed, lambda cx, cy: dict(base, **st.country_at(cx, cy)),
                               settled=lambda cx, cy: (cx, cy) in st.cells)
            wd.tag = (id(st), w, h)
            self._world = wd
        return wd

    def front(self):
        """Where the line really runs (front.py), as the war stands this minute."""
        st = self.strategic
        fr = self.__dict__.get("_front")
        tag = (id(st), st.ticks, len(st.cells), st.__dict__.get("rev", 0))
        if fr is None or fr.tag != tag:
            from .front import Front
            fr = Front(self.world(), st.predict_control, self.__dict__.get("places_taken"))
            fr.tag = tag
            self._front = fr
        return fr

    def sector_spec(self, sector):
        """How a sector's battlefield is to be made, as things stand."""
        from .homefront import prepare
        prepare(self.strategic, sector)
        # (the ground runs on past this piece of it: what lies next door is known before this is made)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                self.strategic.at(sector.x + dx, sector.y + dy, create=True)
        hinterland = sector.__dict__.get("homefront", {})
        att, att_edge = self._local_attacker(sector)
        cw, ch = self.__dict__.get("map_w", MAP_W), self.__dict__.get("map_h", MAP_H)
        # whose ground this is and which way the enemy lies, from the line itself (front.py): the works are
        # dug by whoever holds the ground, facing the front, whether or not an attack is on today
        fr = self.front()
        holder, enemy_edge = sector.control, att_edge
        if holder is not None and sector.playable and sector.biome != "beach":
            _, depth, (ux, uy) = fr.at(sector.x * cw + cw // 2, sector.y * ch + ch // 2)
            if depth < 1.6 * max(cw, ch):
                enemy_edge = ("E" if ux > 0 else "W") if abs(ux) > abs(uy) else ("S" if uy > 0 else "N")
        elif att:
            holder = other_side(att)
        spec = dict(w=cw, h=ch,
                    biome=sector.biome if sector.biome != "beach" else "bocage", climate=self.theatre["climate"],
                    seed=sector.seed, attacker_edge=enemy_edge, defender_side=holder if enemy_edge else None,
                    fort=sector.fort if enemy_edge else 0, front=fr if sector.biome != "beach" else None,
                    river=sector.river, sea_edge=sector.sea_edge,
                    inland=sector.inland, intensity=0.4 + 0.4 * self.theatre.get("intensity", 1),
                    name=sector.name, special=self.theatre.get("special", set()),
                    installations=[(k, s) for k, s, ok in sector.installations if ok],
                    east=self.theatre["sides"][ALLIES][0][0] == "ussr",
                    lang=getattr(sector, "lang", None), theatre=self.theatre_id,
                    world=self.world(), origin=(sector.x * self.__dict__.get("map_w", MAP_W),
                                                sector.y * self.__dict__.get("map_h", MAP_H)))
        if sector.biome == "beach":
            spec["biome"] = "beach"
        if hinterland:
            spec["intensity"] *= hinterland["damage"] / .7
            spec["ruin"] = hinterland["damage"] * .25
        return spec, att, att_edge

    @staticmethod
    def _spec_key(sector, spec):
        return (sector.seed, spec["biome"], spec["attacker_edge"], spec["fort"], spec["river"],
                tuple(spec["installations"]))

    def neighbour_terrain(self, sx, sy):
        """The ground in the sector at (sx, sy), as seen across the edge: (t, var) arrays, or 'sea'.
        Made once and kept (and used for real if you walk in)."""
        cache = self.__dict__.setdefault("_nb_cache", {})
        c = self.strategic.at(sx, sy, create=True)
        if c is None or not c.playable:
            return "sea"
        if c.saved is not None:
            hit = cache.get((sx, sy))
            if hit is None or hit[0] != ("saved", id(c.saved)):
                t = self._unpack(c.saved["t"])
                var = c.saved.get("var")
                hit = cache[(sx, sy)] = (("saved", id(c.saved)), (t, var))
            return hit[1]
        spec, att, ae = self.sector_spec(c)
        key = self._spec_key(c, spec)
        hit = cache.get((sx, sy))
        if hit is None or hit[0] != key:
            hit = cache[(sx, sy)] = (key, generate(spec))
        m = hit[1]
        return (m.t, m.var) if not isinstance(m, tuple) else m

    def __getstate__(self):
        d = dict(self.__dict__)
        d.pop("_nb_cache", None)            # regenerated on demand
        d.pop("_world", None)               # the ground's view of the war map: rebuilt from it
        d.pop("_front", None)
        d.pop("_prefs", None)               # the player's settings live in settings.json, not the save
        d.pop("_play", None)                # the current interface state, not simulation
        d.pop("_speech_captions", None)     # screen-time captions are not simulation/save state
        d.pop("_order_hint", None)
        d.pop("_legend", None)              # this turn's objective letters (orders.legend)
        d.pop("_vis_mat", None)             # this turn's distance matrix
        d.pop("_native_near", None)
        d.pop("_native_enemy", None)
        d.pop("_light_cache", None)
        d.pop("_stacked_state", None)
        for k in ("_arr", "_arr_index", "_near_buckets", "_near_cells", "_side_indices",
                  "_enemy_idx", "_enemy_buckets", "_enemy_cells"):
            d.pop(k, None)
        d["_enemy_arr"] = {}
        d["lit"] = None
        d["_arr_turn"] = -1                 # derived indexes rebuild on Python-only installs too
        # the id counters, so nothing made after loading can share an id with something already in the world
        import itertools
        from . import entities
        n = next(entities._ids)
        entities._ids = itertools.count(n)
        d["_counters"] = dict(ids=n, squad=Squad._next)
        return d

    def _local_attacker(self, sector):
        st = self.strategic
        pa = power(sector.units[ALLIES])
        pb = power(sector.units[AXIS])
        if pa > 0 and pb > 0:
            if sector.control == ALLIES:
                att = AXIS
            elif sector.control == AXIS:
                att = ALLIES
            else:
                att = self.theatre["attacker"]
        elif pa > 0 or pb > 0:
            att = None
        else:
            att = None
        if sector.biome == "beach" and sector.sea_edge and (att is None or att == self.theatre["attacker"]):
            return (att or self.theatre["attacker"]), sector.sea_edge
        if sector.biome == "beach" and sector.sea_edge and att is not None:
            return att, OPP[sector.sea_edge]
        if att is None:
            return None, None
        # the attacker comes from the sector the attack is going in from (or any next door they hold)
        best = None
        at = st.attack_on(sector.x, sector.y) if hasattr(st, "attack_on") else None
        if at is not None and at["side"] == att and at.get("src"):
            src = st.at(*at["src"])
            if src is not None:
                best = st.neighbor_dir(sector, src)
        if best is not None:
            return att, best
        for e, (dx, dy) in EDGE_VEC.items():
            n = st.at(sector.x + dx, sector.y + dy)
            if n is not None and n.control == att:
                best = e
                break
        if best is None:
            best = self.theatre["attacker_from"] if att == self.theatre["attacker"] else OPP[self.theatre["attacker_from"]]
        return att, best

    def home_edge(self, side):
        if self.attacker is None:
            # quiet sector: each side's edge toward its own territory
            st = self.strategic
            s = self.sector
            for e, (dx, dy) in EDGE_VEC.items():
                n = st.at(s.x + dx, s.y + dy)
                if n is not None and n.control == side:
                    return e
            return self.theatre["attacker_from"] if side == self.theatre["attacker"] else OPP[self.theatre["attacker_from"]]
        if side == self.attacker:
            return self.att_edge
        return self.def_edge

    @staticmethod
    def _pack(a):
        import zlib
        return ("z", a.dtype.str, a.shape, zlib.compress(np.ascontiguousarray(a).tobytes(), 1))

    @staticmethod
    def _unpack(v):
        if isinstance(v, tuple) and v and v[0] == "z":
            import zlib
            return np.frombuffer(zlib.decompress(v[3]), dtype=np.dtype(v[1])).reshape(v[2]).copy()
        return v

    def _save_map(self):
        landscape = self.__dict__.get('landscape')
        if landscape is not None and landscape.frame is self.map:
            landscape.checkpoint(self)
            return
        m = self.map
        s = self.sector
        pk = self._pack
        recs = [r for r in (getattr(m, "gen_positions", None) or []) if r.get("side") and r.get("spots") is not None]
        s.saved = dict(t=pk(m.t), hp=pk(m.hp), blood=pk(m.blood), scorch=pk(m.scorch),
                       items=m.items, mines=m.mines, objectives=m.objectives, explored=pk(m.explored),
                       mem=pk(m.mem) if m.__dict__.get("mem") is not None else None,
                       cam_bonus=dict(m.__dict__.get("cam_bonus") or {}),
                       name=m.name, biome=m.biome, climate=m.climate, buildings=m.buildings, var=m.var,
                       weather_ground=m.__dict__.get("weather_ground"), positions=recs, parked=list(m.__dict__.get("parked") or []),
                       storeys=dict(m.__dict__.get("storeys") or {}),
                       storey_plan=m.__dict__.get("storey_plan"),     # (the upper floors and cellars, holes and all)
                       elev=pk(m.elev) if m.__dict__.get("elev") is not None else None)

    def _load_map(self, sector):
        from .gamemap import GameMap
        sv = sector.saved
        up = self._unpack
        t = up(sv["t"])
        m = GameMap(t.shape[0], t.shape[1], sector.seed)
        m.t = t
        m.hp = up(sv["hp"])
        m.blood = up(sv["blood"])
        m.scorch = up(sv["scorch"])
        m.items = sv["items"]
        m.mines = sv["mines"]
        m.objectives = sv["objectives"]
        m.explored = up(sv["explored"])
        if sv.get("mem") is not None:
            m.mem = up(sv["mem"])
        if sv.get("cam_bonus"):
            m.cam_bonus = dict(sv["cam_bonus"])
        m.name, m.biome, m.climate = sv["name"], sv["biome"], sv["climate"]
        m.buildings = sv["buildings"]
        m.var = sv["var"]
        # the bases are still there: their records come back (populate() puts the people and vehicles back -
        # neither is saved with the map - but not the crates and dressings, which are)
        m.gen_positions = list(sv.get("positions", []))
        for rec in m.gen_positions:
            if rec.get("homefront"):
                intact = False
                for kind, side, intact in sector.installations:
                    if kind == rec["kind"] and intact:
                        rec["side"] = side
                        break
                else:
                    intact = False
                if not intact:
                    rec["destroyed"] = True
                    for x, y in rec.get("targets", []):
                        if m.t[x, y] == rec.get("target_tile"):
                            m.set(x, y, "rubble")
        # the aircraft on the ground, the lie of the land and the floors of the buildings (saved since 2026-09-28;
        # a sector saved before then comes back flat, as it did)
        if sv.get("parked"):
            m.parked = list(sv["parked"])
        if sv.get("storeys"):
            m.storeys = dict(sv["storeys"])
        if sv.get("storey_plan"):
            m.storey_plan = sv["storey_plan"]
        elif "storey_plan" not in sv:
            # a sector saved before the plans were kept: lay the floors out again, as _migrate_save does
            import random as _random
            from . import floors as _floors
            rr = _random.Random(sector.seed)
            for b in list(m.buildings):
                rect = tuple(b[:4])
                _floors.build(m, rect, b[4] if len(b) > 4 else "house", 0.15, rr,
                              storeys=m.__dict__.get("storeys", {}).get(rect, 1))
        if sv.get("elev") is not None:
            m.elev = up(sv["elev"])
        if sv.get("weather_ground") is not None:
            m.weather_ground = sv["weather_ground"]
        m.loaded = True
        m.refresh()
        return m

    def local_units(self) -> dict:
        landscape = self.__dict__.get('landscape')
        if landscape is not None and landscape.frame is self.map:
            return landscape.sector_units(self).get((self.sector.x,self.sector.y), {s:Counter() for s in SIDES})
        out = {s: Counter() for s in SIDES}
        for sq in self.squads:
            if sq.side not in out:
                continue
            if getattr(sq, "no_count", False):
                continue
            act = [a for a in sq.members if a.alive and a.state == "ok" and not a.is_player]
            if act and not any(v.vt.vtype == "halftrack" for v in sq.vehicles):
                k = {"rifle": "inf", "assault": "inf", "volkssturm": "inf", "mg": "mg", "mortar": "mortar",
                     "at": "at", "hq": "hq", "sniper": "sniper", "engineer": "eng"}.get(sq.kind, "inf")
                if len(act) >= max(2, sq.initial * 0.3):
                    out[sq.side][k] += 1
            for v in sq.vehicles:
                if v.active:
                    k = "atgun" if v.static else ("ht" if v.vt.vtype == "halftrack" else
                                                   "td" if v.vt.vtype in ("td", "spg") else "tank")
                    if v.vt.vtype in ("truck", "car", "lc", "amtrac", "aagun", "fieldgun"):
                        continue
                    out[sq.side][k] += 1
        for w in self.waves:
            out[w["side"]].update(w["units"])
        return out

    def can_travel(self, edge) -> bool:
        st = self.strategic
        s = self.sector
        dx, dy = EDGE_VEC[edge]
        n = st.at(s.x + dx, s.y + dy, create=True)
        return n is not None and n.playable

    def travel(self, edge):
        landscape = self.__dict__.get('landscape')
        if landscape is not None and landscape.frame is self.map:
            self.msg('Follow the marked route across the boundary; F7 can handle routine travel.', 'info')
            return False
        st = self.strategic
        s = self.sector
        dx, dy = EDGE_VEC[edge]
        n = st.at(s.x + dx, s.y + dy, create=True)
        if n is None or not n.playable:
            return False
        p = self.player
        # who comes along: nearby squad mates, your prisoners, the man you're carrying
        civilians = [a for a in self.actors if a.ai.get("civilian") and a.ai.get("following") and
                     a.active and not a.downed and max(abs(a.x - p.x), abs(a.y - p.y)) <= 15]
        comp = []
        if p.squad is not None:
            for a in p.squad.members:
                if a is not p and a.active and not a.downed and a.vehicle is None and \
                        max(abs(a.x - p.x), abs(a.y - p.y)) <= 15:
                    comp.append(a)
        from .prisoners import bring_along
        pows = [a for a in bring_along(self, p) if a not in comp]
        carried = p.carrying
        evacuees = civilians + ([carried] if carried is not None and carried.ai.get("civilian") and
                               carried not in civilians else [])
        if evacuees:
            s.civilians = [a for a in s.__dict__.get("civilians", []) if a not in evacuees]
        if carried is not None:
            from .actions import put_down
            put_down(self, p)
        vehicle = p.vehicle
        riders = []
        if vehicle is not None:
            # the vehicle and everyone in it come along - and stop counting as part of the old sector
            riders = [a for a in list(vehicle.crew_actors) + list(vehicle.passengers) if a is not p and a.alive]
            vsq = vehicle.squad
            if vsq is not None and vehicle in vsq.vehicles:
                vsq.vehicles.remove(vehicle)
            for a in riders:
                if a in comp:
                    comp.remove(a)
                if a.squad is not None and a in a.squad.members:
                    a.squad.members.remove(a)
                if a in self.actors:
                    self.actors.remove(a)
        from .base import left_behind
        left_behind(self, vehicle)
        # store what's left behind (the companions and player are no longer part of it)
        old_sq_ref = p.squad
        if old_sq_ref is not None:
            old_sq_ref.members = [m for m in old_sq_ref.members if m not in comp and m is not p]
        self._save_map()
        units = self.local_units()
        s.units = units
        # contested sector control
        if power(units[ALLIES]) > 0 and power(units[AXIS]) == 0:
            st._capture(s, ALLIES)
        elif power(units[AXIS]) > 0 and power(units[ALLIES]) == 0:
            st._capture(s, AXIS)
        # no time skipped: you step straight across into the next stretch of ground
        # remove companions from the old squad
        old_sq = p.squad
        for a in comp:
            a.x = a.y = -1
        if vehicle is not None:
            vehicle.x = vehicle.y = -1
        for a in [p] + comp + riders + civilians + pows + ([carried] if carried is not None else []):
            a.z = 0                                # (the storey he stood on stays with the house he left)
        self.enter_sector(n, entry_edge=OPP[edge])
        # rebuild the player's squad in the new sector
        sq = Squad(p.side, p.nation, old_sq.kind if old_sq else "rifle", old_sq.name if old_sq else "squad")
        sq.player_led = bool(old_sq and old_sq.player_led)
        sq.order = Order("follow") if sq.player_led else Order("hold")
        members = [p] + comp + riders
        sq.members = members
        sq.initial = len(members)
        old_leader = old_sq.leader if old_sq else None
        sq.leader = old_leader if old_leader in members else (p if sq.player_led else (comp[0] if comp else p))
        for a in members:
            a.squad = sq
        self.squads.append(sq)
        ex, ey = self._edge_entry_point(OPP[edge])
        if vehicle is not None:
            spot, f = self._vehicle_entry(vehicle, OPP[edge], ex, ey)
            if spot is None:
                # no way in for it on this side (a river, a town, a wood): it's left behind, you go on foot
                self.msg(f"There's no way through for the {vehicle.vt.name} here - you leave it at the edge "
                         f"and go on on foot.", "warn")
                vehicle.passengers = []
                vehicle.crew_actors = []
                vehicle.player_crewed = False
                vehicle.player_station = None
                for a in [p] + riders:
                    a.vehicle = None
                    a.x = a.y = -1
                comp += riders                               # (placed round you below, with the others)
                vehicle = None
        if vehicle is not None:
            vehicle.x, vehicle.y = spot
            if f is not None and f != vehicle.facing:
                vehicle.turret = f if not vehicle.vt.turret else (vehicle.turret + f - vehicle.facing) % 8
                vehicle.facing = f
            vehicle.ai.pop("supply_run", None)          # yours now: it goes where you go
            self.add_vehicle(vehicle)
            vehicle.squad = sq
            sq.vehicles.append(vehicle)
            p.x, p.y = vehicle.x, vehicle.y
            self.actors.append(p)
            for a in riders:
                a.x, a.y = vehicle.x, vehicle.y
                if a not in self.actors:
                    self.actors.append(a)
        else:
            from .spawn import place
            place(self, p, ex, ey, 6)
        from .spawn import place
        for a in comp:
            a.ai = {k: v for k, v in a.ai.items() if k in ("needs", "antiseptic_until", "splinted_until",
                                                        "blanket_until", "recovering")}
            place(self, a, p.x, p.y, 5)
        for a in civilians:
            a.x = a.y = -1
            if place(self, a, p.x, p.y, 7):
                a.ai["home"] = a.pos
                n.__dict__.setdefault("civilians", []).append(a)
        # prisoners of yours, still prisoners, still yours
        pw_sq = None
        for a in pows:
            keep = {k: a.ai[k] for k in ("captor", "pw_order", "searched") if k in a.ai}
            a.ai = keep
            a.x = a.y = -1
            place(self, a, p.x, p.y, 6)
            if pw_sq is None:
                pw_sq = Squad(a.side, a.nation, "rifle", "prisoners")
                pw_sq.no_count = True
                pw_sq.order = Order("hold")
                self.squads.append(pw_sq)
            a.squad = pw_sq
            pw_sq.members.append(a)
        if pw_sq is not None:
            pw_sq.leader = pw_sq.members[0]
            pw_sq.initial = len(pw_sq.members)
            self.msg(f"Your prisoner{'s come' if len(pows) > 1 else ' comes'} along with you.", "info")
        if carried is not None and carried.alive:
            carried.ai = {k: carried.ai[k] for k in ("captor", "pw_order", "searched", "civilian", "following",
                         "occupation", "rescued", "needs", "antiseptic_until", "splinted_until", "recovering") if k in carried.ai}
            carried.x = carried.y = -1
            place(self, carried, p.x, p.y, 2)
            if carried.ai.get("civilian"):
                carried.ai["home"] = carried.pos
                n.__dict__.setdefault("civilians", []).append(carried)
            elif carried.squad is None or carried.squad not in self.squads:
                carried.squad = sq
                sq.members.append(carried)
            from .actions import pick_up
            pick_up(self, p, carried)
        self.command.organise(self)
        commander_update(self, p.side)
        for b in self.brains.values():
            b.update(force=True)
        self.update_orders(force=True)
        from .world import COUNTRY
        lang = getattr(n, "lang", None)
        crossed = lang and lang != getattr(s, "lang", lang)
        held = "our" if n.control == p.side else "enemy" if n.control else "nobody's"
        self.msg(f"You cross into {n.name}" + (f" - {COUNTRY.get(lang, 'new country')} now" if crossed else "")
                 + (f" ({held} ground)." if p.has_tool("map") else "."), "info")
        self.player_fov()
        return True

    def _vehicle_entry(self, v, edge, ex, ey):
        """Room for a vehicle coming in over an edge: near where you cross, else anywhere along that edge.
        Returns (pivot, facing) or (None, None)."""
        from .spawn import spot_and_facing
        m = self.map
        pts = [(ex, ey)]
        n = 8
        for i in range(1, n):
            if edge in ("N", "S"):
                pts.append((int(m.w * i / n), ey))
            else:
                pts.append((ex, int(m.h * i / n)))
        pts.sort(key=lambda q: abs(q[0] - ex) + abs(q[1] - ey))
        for x, y in pts:
            spot, f = spot_and_facing(self, x, y, v.vt, 12, v.body_facing)
            if spot is not None:
                return spot, f
        return None, None

    def _edge_entry_point(self, edge):
        m = self.map
        p = self.player
        if edge == "N":
            return (max(2, min(m.w - 3, p.x if p.x > 0 else m.w // 2)), 1)
        if edge == "S":
            return (max(2, min(m.w - 3, p.x if p.x > 0 else m.w // 2)), m.h - 2)
        if edge == "W":
            return (1, max(2, min(m.h - 3, p.y if p.y > 0 else m.h // 2)))
        return (m.w - 2, max(2, min(m.h - 3, p.y if p.y > 0 else m.h // 2)))

    def _place_companions(self, comp, edge):
        pass

    # ================================================================== entity management
    def actor_at(self, x, y, z=0):
        return self.soldier_at.get((x, y)) if not z else self.soldier_at_z.get((x, y, z))

    def _stacked_map(self):
        key = (id(self.soldier_at), id(self.soldier_at_z))
        st = self.__dict__.get("_stacked_state")
        if st is None or st[0] != key:
            st = (key, {})
            self.__dict__["_stacked_state"] = st
        return st[1]

    def set_actor_at(self, a, x=None, y=None, z=None):
        """Put him in the position store for his storey (ground actors alone keep the 2D store)."""
        x = a.x if x is None else x
        y = a.y if y is None else y
        z = a.z if z is None else z
        stk = self._stacked_map()
        k3 = (x, y, z)
        if z:
            cur = self.soldier_at_z.get((x, y, z))
            if cur is not None and cur is not a and cur.alive and cur.vehicle is None:
                lst = stk.setdefault(k3, [])
                if cur not in lst:
                    lst.append(cur)
            self.soldier_at_z[(x, y, z)] = a
        else:
            cur = self.soldier_at.get((x, y))
            if cur is not None and cur is not a and cur.alive and cur.vehicle is None:
                lst = stk.setdefault(k3, [])
                if cur not in lst:
                    lst.append(cur)
            self.soldier_at[(x, y)] = a
        if k3 in stk:
            lst = stk[k3]
            if a in lst:
                lst.remove(a)
                if not lst:
                    del stk[k3]

    def pop_actor_at(self, a, x=None, y=None, z=None):
        x = a.x if x is None else x
        y = a.y if y is None else y
        z = a.z if z is None else z
        stk = self._stacked_map()
        k3 = (x, y, z)
        if z:
            if self.soldier_at_z.get((x, y, z)) is a:
                del self.soldier_at_z[(x, y, z)]
                lst = stk.get(k3)
                if lst:
                    alt = None
                    while lst:
                        o = lst.pop(0)
                        if (o is not a and o.alive and o.vehicle is None
                                and getattr(o, "z", 0) == z and o.x == x and o.y == y
                                and o.ai.get("carried_by") is None):
                            alt = o
                            break
                    if not lst:
                        stk.pop(k3, None)
                    if alt is not None:
                        self.soldier_at_z[(x, y, z)] = alt
            elif k3 in stk and a in stk[k3]:
                stk[k3].remove(a)
                if not stk[k3]:
                    del stk[k3]
        elif self.soldier_at.get((x, y)) is a:
            del self.soldier_at[(x, y)]
            lst = stk.get(k3)
            if lst:
                alt = None
                while lst:
                    o = lst.pop(0)
                    if (o is not a and o.alive and o.vehicle is None
                            and getattr(o, "z", 0) == 0 and o.x == x and o.y == y
                            and o.ai.get("carried_by") is None):
                        alt = o
                        break
                if not lst:
                    stk.pop(k3, None)
                if alt is not None:
                    self.soldier_at[(x, y)] = alt
        elif k3 in stk and a in stk[k3]:
            stk[k3].remove(a)
            if not stk[k3]:
                del stk[k3]

    def add_actor(self, a):
        if a not in self.actors:
            self.actors.append(a)
        if a.vehicle is None:
            self.set_actor_at(a)
        self._arr_turn = -1

    def remove_actor(self, a):
        if a in self.actors:
            self.actors.remove(a)
        self.pop_actor_at(a)
        self._arr_turn = -1
        landscape = self.__dict__.get('landscape')
        if landscape is not None and (landscape.frame is self.map or not a.alive):
            # (a dead man is dead whichever piece of ground was loaded when it happened)
            landscape.actors.pop(a.id, None)
            landscape.active_actors.discard(a.id)

    def remove_from_map(self, a):
        self.pop_actor_at(a)
        self._arr_turn = -1

    def place_on_map(self, a):
        self.set_actor_at(a)
        if a not in self.actors:
            self.actors.append(a)
        self._arr_turn = -1

    def add_vehicle(self, v):
        if v not in self.vehicles:
            self.vehicles.append(v)
        self.place_vehicle(v)

    def place_vehicle(self, v):
        v._cells = v.cells()
        for c in v._cells:
            self.vehicle_at[c] = v
        self.__dict__["_veh_at_ver"] = self.__dict__.get("_veh_at_ver", 0) + 1

    def lift_vehicle(self, v):
        for c in getattr(v, "_cells", None) or [(v.x, v.y)]:
            if self.vehicle_at.get(c) is v:
                del self.vehicle_at[c]
        if (v.x, v.y) in self.vehicle_at and self.vehicle_at[(v.x, v.y)] is v:
            del self.vehicle_at[(v.x, v.y)]
        self.__dict__["_veh_at_ver"] = self.__dict__.get("_veh_at_ver", 0) + 1

    def free_around(self, v, prefer_away_from=None):
        """A free tile beside any part of a vehicle (for getting out of it)."""
        m = self.map
        mine = set(v.cells())
        best = None
        bs = -1e9
        for cx, cy in mine:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    xx, yy = cx + dx, cy + dy
                    if (xx, yy) in mine or not m.in_bounds(xx, yy) or not m.walk[xx, yy] or \
                            (xx, yy) in self.soldier_at or (xx, yy) in self.vehicle_at:
                        continue
                    s = self.rng.random()
                    if prefer_away_from is not None:
                        s += math.hypot(xx - prefer_away_from[0], yy - prefer_away_from[1]) * 0.1
                    s -= m.water[xx, yy] * 2
                    if s > bs:
                        bs, best = s, (xx, yy)
        return best

    def brain_enemy_center(self, side):
        b = self.brains.get(side)
        return b.enemy_center if b else None

    def actor_array(self):
        if self._arr_turn == self.turn and self._arr is not None:
            return self._arr
        acts = [a for a in self.actors if a.alive and a.vehicle is None]
        pos = np.array([(a.x, a.y) for a in acts], np.float32).reshape(-1, 2)
        from . import native
        if native.core is not None and hasattr(native.core, 'SpatialIndex'):
            sides = np.array([0 if a.side == ALLIES else 1 for a in acts], np.int8)
            flags = np.array([(1 if a.is_player else 0) | (2 if a.body.downed() else 0) for a in acts], np.int8)
            zs = np.array([max(-128, min(127, int(getattr(a, "z", 0)))) for a in acts], np.int8)
            try:
                self._native_near = native.core.SpatialIndex(pos, sides, flags, zs)
            except TypeError:
                self._native_near = native.core.SpatialIndex(pos, sides, flags)
        else:
            self._native_near = None
        self._native_enemy = {}
        self._arr = (pos, acts)
        self._arr_index = {a.id: i for i, a in enumerate(acts)}
        buckets = {}
        if self._native_near is None:
            for a in acts:
                buckets.setdefault((a.x//16, a.y//16), {})[a.id] = a
        self._near_buckets = buckets
        self._near_cells = {a.id:(a.x//16, a.y//16) for a in acts} if self._native_near is None else {}
        self._side_indices = {s: np.array([i for i,a in enumerate(acts) if a.side == s], dtype=np.intp) for s in SIDES}
        self._arr_turn = self.turn
        self._enemy_arr = {}
        self._enemy_idx = {}
        self._enemy_buckets = {}
        self._enemy_cells = {}
        return self._arr

    def near(self, x, y, r, side=None):
        """Exact square query; small searches inspect nearby spatial buckets."""
        pos, acts = self.actor_array()
        if not acts:
            return []
        nn = self.__dict__.get('_native_near')
        if nn is not None:
            return [acts[i] for i in nn.near(x, y, r)
                    if side is None or acts[i].side == side]
        if r <= 48:
            buckets = self._near_buckets
            found = [a for bx in range(math.floor((x-r)/16), math.floor((x+r)/16)+1)
                     for by in range(math.floor((y-r)/16), math.floor((y+r)/16)+1)
                     for a in buckets.get((bx,by), {}).values()
                     if abs(a.x-x) <= r and abs(a.y-y) <= r and (side is None or a.side == side)]
            # Preserve actor order: tie-breaking and RNG consumption remain unchanged.
            found.sort(key=lambda a: self._arr_index.get(a.id, 10**9))
            return found
        idx = np.nonzero((np.abs(pos[:, 0] - x) <= r) & (np.abs(pos[:, 1] - y) <= r))[0]
        return [acts[i] for i in idx if side is None or acts[i].side == side]

    def near_people_many(self, queries):
        """Exact roster-ordered queries including vehicle crew, on an immutable position snapshot.

        The native workers only search packed positions. Eligibility and radio/visibility
        checks happen afterwards against the live actors, in the original order.
        """
        from . import native
        actors = self.actors
        if native.core is not None and hasattr(native.core, 'SpatialIndex'):
            pos = np.array([(a.x, a.y) for a in actors], np.float32).reshape(-1, 2)
            index = native.core.SpatialIndex(pos)
            return [[actors[i] for i in ids] for ids in index.near_many(queries)]
        buckets = {}
        for i, a in enumerate(actors):
            buckets.setdefault((math.floor(a.x/16), math.floor(a.y/16)), []).append(i)
        result = []
        for x, y, radius in queries:
            ids = sorted(i for bx in range(math.floor((x-radius)/16), math.floor((x+radius)/16)+1)
                         for by in range(math.floor((y-radius)/16), math.floor((y+radius)/16)+1)
                         for i in buckets.get((bx, by), ())
                         if abs(actors[i].x-x) <= radius and abs(actors[i].y-y) <= radius)
            result.append([actors[i] for i in ids])
        return result

    def note_status(self, a):
        """Sync mid-turn downed/storey status into the cached native SpatialIndex."""
        n_idx = self.__dict__.get('_native_near')
        if n_idx is not None and self._arr is not None and self._arr_turn == self.turn:
            i = self._arr_index.get(a.id)
            if i is not None:
                if hasattr(n_idx, 'set_flag'):
                    n_idx.set_flag(i, (1 if a.is_player else 0) | (2 if a.body.downed() else 0))
                if hasattr(n_idx, 'set_z'):
                    n_idx.set_z(i, max(-128, min(127, int(getattr(a, "z", 0)))))

    def note_move(self, a):
        """Keep the cached position arrays in step with a soldier who just moved."""
        if self._arr is not None and self._arr_turn == self.turn:
            i = self._arr_index.get(a.id)
            if i is not None:
                self._arr[0][i, 0] = a.x
                self._arr[0][i, 1] = a.y
                nn = self.__dict__.get('_native_near')
                if nn is not None:
                    nn.move_to(i, a.x, a.y)
                    if hasattr(nn, 'set_z'):
                        nn.set_z(i, max(-128, min(127, int(getattr(a, "z", 0)))))
                    if hasattr(nn, 'set_flag'):
                        nn.set_flag(i, (1 if a.is_player else 0) | (2 if a.body.downed() else 0))
                else:
                    cell = a.x//16, a.y//16
                    prev = self._near_cells[a.id]
                    if cell != prev:
                        self._near_buckets[prev].pop(a.id, None)
                        self._near_buckets.setdefault(cell, {})[a.id] = a
                        self._near_cells[a.id] = cell
        for side, (pos, ents) in self._enemy_arr.items():
            k = self.__dict__.get("_enemy_idx", {}).get(side, {}).get(id(a))
            if k is not None:
                pos[k, 0] = a.x
                pos[k, 1] = a.y
                if side in self.__dict__.get('_native_enemy', {}):
                    self._native_enemy[side].move_to(k, a.x, a.y)
                else:
                    cell = int(a.x)//32, int(a.y)//32
                    prev = self._enemy_cells[side][k]
                    if cell != prev:
                        self._enemy_buckets[side][prev].discard(k)
                        self._enemy_buckets[side].setdefault(cell, set()).add(k)
                        self._enemy_cells[side][k] = cell

    def enemies_of(self, side):
        pl = self.player
        hidden = pl is not None and pl.ai.get("disguise") and pl.side != side
        out = [a for a in self.actors if a.side != side and a.alive and a.state == "ok" and a.vehicle is None
               and not a.ai.get("civilian") and not (hidden and a is pl)] + \
              [v for v in self.vehicles if v.side != side and not v.dead and (v.active or v.static)]
        p = self.player
        if getattr(self, "renegade", False) and p is not None and p.side == side and p.alive and p.state == "ok" \
                and p.vehicle is None:
            out.append(p)                  # a man who murders his own is fair game
        return out

    def enemy_array(self, side):
        self.actor_array()
        cached = self._enemy_arr.get(side)
        if cached is not None:
            return cached
        ents = self.enemies_of(side)
        pos = np.array([(e.x, e.y) for e in ents], np.float32).reshape(-1, 2)
        self._enemy_arr[side] = (pos, ents)
        from . import native
        if native.core is not None and hasattr(native.core, 'SpatialIndex'):
            self.__dict__.setdefault('_native_enemy', {})[side] = native.core.SpatialIndex(pos)
        self.__dict__.setdefault("_enemy_idx", {})[side] = {id(e): k for k, e in enumerate(ents)}
        buckets, cells = {}, {}
        if side not in self.__dict__.get('_native_enemy', {}):
            for k,e in enumerate(ents):
                cell = int(e.x)//32, int(e.y)//32
                cells[k] = cell
                buckets.setdefault(cell, set()).add(k)
        self._enemy_buckets[side], self._enemy_cells[side] = buckets, cells
        return pos, ents

    def enemy_candidates(self, a, radius):
        """Exact nearby enemy indices, including vehicles, without an all-pairs matrix."""
        pos, ents = self.enemy_array(a.side)
        buckets = self._enemy_buckets[a.side]
        index = self.__dict__.get('_native_enemy', {}).get(a.side)
        if index is not None and hasattr(index, "nearest"):
            return index.nearest(a.x, a.y, radius, 40)
        ids = index.near(a.x, a.y, radius) if index is not None else \
            sorted(k for bx in range(math.floor((a.x-radius)/32), math.floor((a.x+radius)/32)+1)
                   for by in range(math.floor((a.y-radius)/32), math.floor((a.y+radius)/32)+1)
                   for k in buckets.get((bx,by), ()))
        if not ids:
            return np.empty(0, np.intp)
        idx = np.asarray(ids, dtype=np.intp)
        dx = pos[idx, 0] - a.x
        dy = pos[idx, 1] - a.y
        d2 = dx * dx + dy * dy
        within = d2 <= radius * radius
        idx, d2 = idx[within], d2[within]
        # (order by squared distance is the order by distance; the roots are only for the forty kept)
        return idx[np.argsort(d2, kind="stable")][:40]

    def side_strength(self, side):
        return sum(sq.strength() for sq in self.squads if sq.side == side)

    def side_nation(self, side):
        if side == self.player_side:
            return self.player_nation
        return self.theatre["sides"][side][0][0]

    # ================================================================== time
    def now(self) -> dt.datetime:
        return self.start_dt + dt.timedelta(seconds=self.clock)

    def hour_float(self) -> float:
        n = self.now()
        return n.hour + n.minute / 60 + n.second / 3600

    def month(self) -> int:
        return self.now().month

    def advance_clock(self, seconds):
        self.clock += seconds

    def datetime_str(self, exact=False) -> str:
        n = self.now()
        if exact:
            return n.strftime("%d %B %Y, %H:%M")
        return n.strftime("%d %b %Y %H:%M")

    def time_feel(self) -> str:
        """What you can tell about the time without a watch."""
        h = self.hour_float()
        d = daylight(self)
        if d <= 0:
            return "Night" if not (4 <= h < 6) else "Before dawn"
        if d < 1:
            return "Dawn" if h < 12 else "Dusk"
        if h < 10:
            return "Morning"
        if h < 14:
            return "Midday"
        if h < 17:
            return "Afternoon"
        return "Evening"

    def is_night(self) -> bool:
        return daylight(self) < 0.3

    @property
    def is_dark(self) -> bool:
        return daylight(self) < 0.6

    def update_view_range(self):
        self.view_range_cache = base_view_range(self)

    # ================================================================== messages
    def msg(self, text, cat="info", pos=None, heard=False):
        self.msg_total = getattr(self, "msg_total", 0) + 1
        prefs = self.__dict__.get("_prefs") or {}
        if prefs.get("log_level") == "quiet" and cat in ("combat", "sound", "system", "info"):
            return
        if prefs.get("log_level") == "loud":
            print(f"[{cat}] {text}", flush=True)
        if pos is not None and not heard and self.player is not None:
            x, y = pos
            if not (self.map.in_bounds(x, y) and self.map.visible[x, y]):
                return
        if self.messages and self.messages[-1].text == text and self.messages[-1].turn >= self.turn - 3:
            self.messages[-1].count += 1
            self.messages[-1].turn = self.turn
            return
        self.messages.append(Message(text, cat, self.turn))
        prefs = self.__dict__.get("_prefs") or {}
        if prefs.get("screen_reader"):
            from . import screenreader
            screenreader.say(f"{cat}: {text}")
        if cat == "radio":
            self._radio_voice(text)

    def _radio_voice(self, text):
        """Radio traffic you hear is spoken, through the set."""
        import re
        from .data.phrases import lang
        p = self.player
        if p is None:
            return
        m = re.search(r"'(.+)'", text)
        if not m:
            return
        line = m.group(1)
        mine = text.startswith("You")
        who = text.split(":")[0]
        nation = p.nation
        english = lang(nation) != "en" and translate.ACTIVE_SIDE == p.side
        if english and is_native(nation, line):
            en = translate.english(nation, line)
            line, english = (en, True) if en else (line, False)     # (no English for it: said as it is)
        elif lang(nation) != "en" and not english and not is_native(nation, line):
            return            # the report is in the game's language, not his: the set just crackles
        from .women import on_the_net
        info = dict(text=line, nation=nation, sid=("radio", who) if not mine else p.id,
                    female=p.female if mine else on_the_net(self, who, text),      # (the Red Army's signallers)
                    role="", style="talk" if mine else "radio", own=mine,
                    english=english)
        from .speech import remember
        remember(self, p.x, p.y, 62, info, p if mine else None)
        self.audio("voice", p.x, p.y, 62, extra=info)

    def _collect_speech(self):
        """Every line spoken this turn becomes a sound (the audio system decides who hears it)."""
        for a in self.actors:
            sp = a.__dict__.get("spoken")
            if sp is None:
                continue
            a.spoken = None
            line, turn, tone = sp[:3]
            english = len(sp) > 3 and sp[3]
            voc = sp[4] if len(sp) > 4 else None             # (a sound that isn't a word: voice.vocalise makes it)
            if not a.alive or (a.vehicle is not None and a is not self.player and
                                           (self.player is None or self.player.vehicle is not a.vehicle)):
                continue
            from .prosody import style_for
            emotion = style_for(a, tone)
            loud = _SPEECH_LOUD.get(emotion) or (50 if tone == "talk" else 66)
            info = dict(text=line, caption=a.shout[0] if a.shout else line, nation=a.nation,
                        sid=a.id, female=a.female, role=a.role, style=tone, emotion=emotion, own=a.is_player,
                        english=english)
            if voc:
                info["voc"] = voc
                info["voc_n"] = self.turn + a.id                 # (never quite the same sound twice)
                loud = _VOC_LOUD.get(voc, 50)
            if (voc or emotion in ("scream", "pain")) and not a.is_player and not self.can_see(a.x, a.y):
                loud -= 8                                        # (a wall, a hedge, a fold in the ground: thinner)
            from .speech import remember, unvoiced
            remember(self, a.x, a.y, loud, info, a)
            if line or voc:
                self.audio("voice", a.x, a.y, loud, extra=info)
            else:
                unvoiced(self, info, self.turn, brief=False)     # (for the eye alone: pale, and left up to be read)

    def msg_near(self, x, y, text, cat="info"):
        if self.player is not None and math.hypot(x - self.player.x, y - self.player.y) < 25:
            self.msg(text, cat)

    def msg_for(self, actor, patient, verb, cat="info"):
        if actor.is_player:
            self.msg(f"You {verb}.", cat)
        elif patient.is_player:
            self.msg(f"{cap(self.name_of(actor))} {verb}.", cat)
        elif self.can_see(actor.x, actor.y):
            self.msg(f"{cap(self.name_of(actor))} {verb}.", cat)

    def seen_enemies(self, within=60) -> list:
        """The enemy soldiers and vehicles you can see from where you are (the player has no 'visible' list of
        his own: what he sees is the field of view)."""
        p = self.player
        if p is None or self.map is None:
            return []
        from .senses import player_can_see_actor
        out = []
        for a in self.actors:
            if a.side != p.side and a.active and not a.downed and a.state != "surrendered" and \
                    abs(a.x - p.x) <= within and abs(a.y - p.y) <= within and player_can_see_actor(self, a):
                out.append(a)
        for v in self.vehicles:
            if v.side != p.side and not v.dead and not v.abandoned and abs(v.x - p.x) <= within and \
                    abs(v.y - p.y) <= within and self.can_see(v.x, v.y):
                out.append(v)
        return out

    def can_see(self, x, y) -> bool:
        m = self.map
        return self.player is not None and m is not None and m.in_bounds(x, y) and bool(m.visible[x, y])

    def name_of(self, a) -> str:
        if a is None:
            return "someone"
        if getattr(a, "ai", {}).get("civilian"):
            return "a civilian"
        if getattr(a, "vt", None) is not None:
            return self.name_of_vehicle(a)
        if a.is_player:
            return "you"
        p = self.player
        if p is not None and a.side == p.side:
            if a.squad is not None and a.squad is p.squad:
                return f"{a.rank_short} {a.last_name}"
            return f"{an(NATIONS[a.nation]['adj'])} {a.role_name.lower()}"
        return f"{an(NATIONS[a.nation]['adj'])} {a.role_name.lower()}"

    def name_of_vehicle(self, v) -> str:
        p = self.player
        if p is not None and v.side == p.side:
            return f"the friendly {v.vt.name}"
        return f"the {NATIONS[v.nation]['adj']} {v.vt.name}"

    def shout(self, a, key) -> str:
        sh = NATIONS[a.nation]["shouts"].get(key)
        if not sh:
            return "!"
        text = self.rng.choice(sh)          # (the simulation's own draw; the director has more to say, with its own dice)
        from . import speechdir
        return speechdir.pick(self, a, "s_" + key, text) or text

    def _situation_line(self, a, attacker, from_pos):
        """What a man takes in as the hit lands: from where, how he stood, what his mates are doing.

        Sparse, and only what he could actually know - it is there to connect the wound to the decision."""
        from .senses import direction_word
        m = self.map
        state = "standing" if a.stance == 0 else "crouched" if a.stance == 1 else "prone"
        if m is None:
            return f"You were {state} in the open."
        bits = []
        src = from_pos or getattr(attacker, "pos", None)
        if src is not None and (src[0], src[1]) != (a.x, a.y):
            d = int(round(max(abs(src[0] - a.x), abs(src[1] - a.y)) * 2.2 / 10) * 10) or 10
            bits.append(f"it came from the {direction_word(src[0] - a.x, src[1] - a.y)}, about {d} yards")
        cov = m.cover_toward(a.x, a.y, *(src or (a.x, a.y - 1)))
        bits.append(f"you were {state} " + ("behind good cover" if cov >= 50 else
                                             "partly behind cover" if cov >= 20 else "in the open"))
        mates = [o for o in self.near(a.x, a.y, 12, a.side) if o is not a and o.active and not o.downed]
        firing = [o for o in mates if o.fired_turn >= self.turn - 3]
        down = [o for o in self.near(a.x, a.y, 12, a.side) if o is not a and o.downed]
        if firing:
            bits.append(f"{self.name_of(firing[0])} is still returning fire")
        elif down:
            bits.append(f"{self.name_of(down[0])} is down")
        elif mates:
            bits.append(f"{self.name_of(mates[0])} is close by")
        line = "; ".join(bits)
        return line[0].upper() + line[1:] + "."

    def report_hit(self, a, attacker, pname, res, kind, source, from_pos=None):
        p = self.player
        if a.is_player:
            self.audio("thud", a.x, a.y, 70)
            if res.get("dead"):
                return
            verb = {"gunshot": "A round tears into", "fragment": "Shrapnel rips into", "blast": "The blast batters",
                    "burn": "Fire sears", "cut": "A blade slashes", "blunt": "Something smashes into"}.get(kind, "Something hits")
            sev = res["dmg"]
            tail = "!" if sev < 25 else " - it's bad!" if sev < 45 else " - oh God!"
            self.msg(f"{verb} your {pname}{tail}", "hurt")
            if res.get("disabled"):
                self.msg(f"Your {pname} won't work anymore.", "hurt")
            if res.get("knocked_out"):
                self.msg("The world goes white...", "hurt")
            if self.turn - self.__dict__.get("_situation_at", -999) >= 4 or res.get("disabled"):
                self.__dict__["_situation_at"] = self.turn
                self.msg(self._situation_line(a, attacker, from_pos), "info")
            return
        seen = self.can_see(a.x, a.y)
        if attacker is p or (p is not None and p.vehicle is not None and attacker is p.vehicle):
            if res.get("dead"):
                return
            if seen:
                self.msg(f"You hit {self.name_of(a)} in the {pname}!", "hit")
            return
        if seen and not res.get("dead"):
            if a.side == p.side and a.squad is p.squad:
                self.msg(f"{cap(self.name_of(a))} is hit in the {pname}!", "warn")
            elif self.rng.random() < 0.35:
                self.msg(f"{cap(self.name_of(a))} is hit.", "combat")

    # ================================================================== death & wounds
    def on_wounded(self, a, attacker, res):
        from . import social
        social.wounded(self, a, attacker, res)       # the cry, where he's hit - and his buddy's
        if a.is_player:
            self.stats["wounds"] += 1
            self.command.on_wounded(self)
            return
        if a.squad is not None:
            for m in a.squad.members:
                if m.active:
                    m.morale -= 0.8
        a.morale -= 4

    def kill(self, a, killer):
        if a.body.dead is False:
            a.body.dead = True
        if getattr(a, "_killed", False):
            return
        a._killed = True
        if a.ai.get("civilian"):
            from .homefront import casualty
            casualty(self, a, killer)
            self.body_falls(a, killer)
            return
        seen = self.can_see(a.x, a.y) or a.is_player
        from .squadcare import witnessed_kill
        witnessed_kill(self, killer, a)
        if killer is not None and hasattr(killer, "kills") and killer is not a:
            killer.kills += 1
            from .skills import killed as _killed
            _killed(self, killer, a)               # (what it teaches him: skills.learn)
            from .heroism import brave
            # (a tank's kills are counted like a man's - yours, if it is your tank - but only a man is brave)
            if getattr(killer, "vt", None) is None and max(abs(killer.x - a.x), abs(killer.y - a.y)) <= 8 and \
                    (killer.suppression > 10 or killer.body.blood < 4000 or killer.downed is False and
                     killer.body.effective_pain() > 30):
                brave(self, killer, "kill_close")
            if killer is self.player or (self.player is not None and killer is self.player.vehicle):
                self.stats["kills"] += 1
                self.kills_by[a.nation] += 1
                self.command.on_kill(self, a)
                from . import renown as _renown
                if max(abs(a.x - killer.x), abs(a.y - killer.y)) <= 8:
                    _renown.event(self, "close")
                else:
                    _renown.event(self, "kill")
                if self.stats["kills"] == 1:
                    from . import diary
                    _d = int(math.hypot(a.x - self.player.x, a.y - self.player.y) * 2.2 / 10) * 10
                    diary.entry(self, "first", f"First blood: an {a.nation} {a.role_name.lower()} at about "
                                               f"{_d} yards. My hands were steady afterwards, which surprised me.")
        if a.is_player:
            self.player_died(killer)
            if self.game_over or a.is_player:
                return
            # someone else carries on (succession.py): this body is one of the war's dead like any other
        else:
            cause = "fire" if a.body.burning else ("blast" if (getattr(a.body, "wounds", None) and any(
                getattr(w, "kind", "") in ("blast", "shrapnel", "fragment") for w in a.body.wounds)) else "shot")
            self.audio("death", a.x, a.y, 76, extra=cause)
            from . import social
            social.died(self, a, killer)             # his buddy, and the man who shot him
            from . import bonds
            bonds.remember(self, a.squad, a)         # (the section counts its gaps)
            if a.squad is not None and self.player is not None and a.squad is self.player.squad and seen:
                from . import diary
                diary.lost(self, a)
        self.body_falls(a, killer, seen)

    def body_falls(self, a, killer, seen=None):
        """A dead man's body and kit: where they fall, who notices, what it does to the men round him."""
        m = self.map
        if seen is None:
            seen = self.can_see(a.x, a.y)
        if seen and not self.__dict__.get("_quiet_kill"):      # (hand to hand tells it its own way: melee.py)
            if killer is self.player:
                self.msg(f"You kill {self.name_of(a)}.", "hit")
            elif self.player is not None and a.squad is self.player.squad:
                self.msg(f"{a.full_name} is dead.", "death")
            else:
                self.msg(f"{cap(self.name_of(a))} goes down and doesn't move.", "combat")
        # the weapon in his hands falls; everything else stays on the body to be searched
        if a.vehicle is None and m.in_bounds(a.x, a.y) and not (m.walk[a.x, a.y] or T.DOOR[m.t[a.x, a.y]]):
            # he died on something you can't walk onto (a burning wreck): he and his kit fall beside it
            from .spawn import free_tile_near
            spot = free_tile_near(self, a.x, a.y, 3)
            if spot is not None:
                old_z = a.z
                self.pop_actor_at(a, a.x, a.y, old_z)
                a.x, a.y, a.z = spot[0], spot[1], 0
                self.set_actor_at(a)
        if a.vehicle is None and m.in_bounds(a.x, a.y):
            for it in list(a.inv):
                if it.data and it.data.get("live") is not None:
                    a.invent.remove(it)
                    self.drop_live(it, a.x, a.y)
                    m.add_item(a.x, a.y, it)
            w = a.weapon
            if w is not None:
                a.invent.remove(w)
                m.add_item(a.x, a.y, w)
            if a.invent.hands is not None:
                m.add_item(a.x, a.y, a.invent.hands)
                a.invent.hands = None
            m.add_item(a.x, a.y, make_corpse(a))
            m.blood[a.x, a.y] = 255
        a.weapon = None
        # let go of (or be let go by) whoever was carrying
        if a.carrying is not None:
            from .actions import put_down
            put_down(self, a)
        cb = a.ai.get("carried_by")
        if cb is not None:
            for o in self.actors:
                if o.id == cb and o.carrying is a:
                    o.carrying = None
        self.remove_actor(a)
        if a.vehicle is not None:
            v = a.vehicle
            if a in v.passengers:
                v.passengers.remove(a)
            if a in v.crew_actors:
                v.crew_actors.remove(a)
        # morale shock (local neighbourhood instead of scanning every actor in the sector)
        near_all = self.near(a.x, a.y, 20)
        for o in near_all:
            if not o.alive:
                continue
            md = abs(o.x - a.x) + abs(o.y - a.y)
            if o.side == a.side and md < 10:
                o.morale -= 1.5 if o.squad is not a.squad else 4
            elif o.side != a.side and md < 20:
                o.morale += 0.5
        if self.player is not None and a.squad is not None and a.squad is self.player.squad:
            self.player.morale -= 6
        # losing an officer shakes everyone who saw it
        if a.rank >= 8:
            witness = None
            for o in near_all:
                if o.side == a.side and o.active and abs(o.x - a.x) + abs(o.y - a.y) < 14:
                    o.morale -= 6
                    if witness is None and not o.is_player:
                        witness = o
            if witness is not None and self.rng.random() < 0.7:
                from .data.phrases import phrase
                witness.say(phrase(self.rng, witness.nation, "lt_down" if a.rank < 10 else "capt_down"), self.turn, 3)

    def player_died(self, killer):
        p = self.player
        b = p.body
        if (self.__dict__.get("_prefs") or {}).get("god_mode"):
            b.dead = False
            p._killed = False                     # (or the next death would find him already counted, and stick)
            b.unconscious = 0
            for k in b.hp:
                b.hp[k] = max(1, b.hp[k])
            b.blood = max(3500.0, b.blood)
            b.shock = 0.0
            self.game_over = False
            self.msg("God mode: you should be dead. You are not.", "good")
            return
        self.game_over = True
        cause = b.cause or "wounds"
        where = f"{getattr(self.sector, 'name', None) or 'the field'}"
        who = ""
        k = killer if killer is not None else b.killer
        if k is not None and getattr(k, "vt", None) is not None:
            who = f", fired by {an(NATIONS[k.nation]['adj'])} {k.vt.name}"
        elif k is not None and hasattr(k, "nation"):
            hand = b.__dict__.get("melee_death") or any(w in cause for w in (
                "knife", "bayonet", "fists", "butt", "spade", "entrenching", "kukri", "sword", "shin-gunt", "dadao",
                "szabla", "puukko", "Kampfmesser", "smatchet", "garrotte", "cosh", "Ka-Bar", "strangl"))
            verb = "at the hands of" if hand else "fired by"
            who = f", {verb} {an(NATIONS[k.nation]['adj'])} {k.role_name.lower()}"
            if k.side == p.side:
                who += " - one of your own"
        self.death_text = (f"{p.rank_full} {p.name}, {p.unit}. Killed by {cause}{who}, "
                           f"near {where}, {self.datetime_str(exact=True)}.")
        from .afteraction import report as _after_report
        self.death_timeline = _after_report(self, k)
        award = self.command.posthumous(self)
        if award:
            self.death_text += f" Posthumously awarded the {award}."
        self.msg("You die...", "death")
        from . import diary
        diary.entry(self, "death", f"Hit by {cause}{who}. It is {self.datetime_str(exact=True)}. "
                                   f"If this is the last page, someone send it on.")
        self.write_memorial()
        from .succession import on_death
        cfg = self.__dict__.get("_prefs") or {}
        if on_death(self, cfg, k):
            if self.__dict__.get("succession_pending"):
                self.game_over = False            # (the chooser: PlayState shows it)

    def write_memorial(self):
        try:
            os.makedirs(SAVE_DIR, exist_ok=True)
            p = self.player
            with open(os.path.join(SAVE_DIR, "memorial.txt"), "a", encoding="utf-8") as f:
                f.write("=" * 70 + "\n")
                f.write((self.death_text or self.victory_text or "") + "\n")
                f.write(f"  {self.theatre['name']}: {self.theatre['battle']}\n")
                f.write(f"  Role: {p.role_name}. Kills: {self.stats['kills']}. Wounds: {self.stats['wounds']}. "
                        f"Survived {self.clock // 60} minutes of battle across {len(self.sector_log)} sector(s).\n")
                try:
                    from .legacy import project
                    for text, _tone in project(self)[:2]:
                        f.write(f"  After: {text}\n")
                except Exception:
                    pass
                cmd = getattr(self, "command", None)
                if cmd is not None and cmd.medals:
                    f.write(f"  Decorations: {', '.join(cmd.medals)}.\n")
                    from .awards import records
                    for a in records(cmd, p.nation):
                        f.write(f"    {a['name']}{' (posthumous)' if a['posthumous'] else ''}: {a['why']}"
                                f"{'; ' + a['evidence'] if a['evidence'] else ''}. {a['when']}\n")
                if cmd is not None and cmd.promotions:
                    f.write(f"  Promoted {len(cmd.promotions)} time(s) in the field.\n")
        except OSError:
            pass

    def surrender(self, a):
        if a.state != "ok":
            return
        a.state = "surrendered"
        # (whoever stood nearest with a weapon on him took him: that is a thing learned, too)
        taker = min((o for o in self.near(a.x, a.y, 7) if o.side != a.side and o.active and not o.downed),
                    key=lambda o: abs(o.x - a.x) + abs(o.y - a.y), default=None)
        if taker is not None:
            from .skills import learn
            learn(self, taker, "prisoner", 1.0)
        from .heroism import officer_surrenders, cowardly
        if a.command_grade >= 8 or a.rank >= 8:
            officer_surrenders(self, a)
        else:
            cowardly(self, a, "surrender")
        a.say(self.shout(a, "surrender"), self.turn, 5)
        if a.weapon is not None and self.map.in_bounds(a.x, a.y):
            self.map.add_item(a.x, a.y, a.weapon)
            a.remove_item(a.weapon)
        a.stance = 0
        if self.can_see(a.x, a.y):
            self.msg(f"{cap(self.name_of(a))} throws down {a.his} weapon and raises {a.his} hands!", "good")
        self.brains[other_side(a.side)].contacts.pop(a.id, None)
        if self.player is not None and a.side != self.player.side:
            self.duty.on_surrender_near(self, a)

    def exit_map(self, a, how):
        if a.is_player:
            return
        # he lets go of whoever he was carrying, and whoever was carrying him lets go (as when a man dies)
        from .actions import put_down, unpeek
        if a.carrying is not None:
            put_down(self, a)
        cb = a.ai.pop("carried_by", None)
        if cb is not None:
            for o in self.actors:
                if o.id == cb and o.carrying is a:
                    o.carrying = None
        if a.peek:
            unpeek(self, a)
        self.remove_actor(a)
        a.state = "fled" if how != "captured" else "captured"
        if how == "captured":
            self.captured[other_side(a.side)] += 1
            if self.player is not None and a.ai.get("captor") == self.player.id:
                self.duty.on_prisoner_delivered(self, a)
        # survivors go back to the strategic pool
        if how in ("withdrew", "fled"):
            e = self.home_edge(a.side)
            if e:
                dx, dy = EDGE_VEC[e]
                n = self.strategic.at(self.sector.x + dx, self.sector.y + dy)
                if n is not None and a.squad is not None and a.squad.leader is a and \
                        not getattr(a.squad, "no_count", False):   # (litter teams, staff: not a unit of the line)
                    n.units[a.side]["inf"] += 1

    def bail_out(self, v, survivors, catastrophic):
        from .spawn import make_soldier
        rng = self.rng
        # passengers get out (or burn)
        for p in list(v.passengers):
            v.passengers.remove(p)
            p.vehicle = None
            spot = self.free_around(v, self.brain_enemy_center(v.side))
            if spot is None or (catastrophic and rng.random() < 0.6):
                hit_actor(self, p, rng.uniform(40, 120), "burn", None, f"a burning {v.vt.name}")
                if p.alive:
                    p.body.dead = True
                    p.body.cause = f"burns in a burning {v.vt.name}"
                    self.kill(p, None)
                continue
            p.x, p.y = spot
            self.place_on_map(p)
            p.stance = 2
            p.suppression = 80
        # the men who climbed into her seats (not the crew she came with) are men on the map again, or dead
        pl = self.player
        for c in [c for c in v.crew_actors if c is not pl]:
            v.crew_actors.remove(c)
            if c.vehicle is not v or not c.alive:
                continue
            c.vehicle = None
            spot = self.free_around(v, self.brain_enemy_center(v.side)) if survivors > 0 and not catastrophic else None
            if spot is None:
                c.body.dead = True
                c.body.cause = c.body.cause or f"the destruction of {an(v.vt.name)}"
                self.kill(c, None)
                continue
            survivors -= 1
            c.x, c.y = spot
            self.place_on_map(c)
            c.stance = 2
            c.suppression = 80
        # the player inside
        if pl is not None and pl.vehicle is v:
            spot = self.free_around(v, self.brain_enemy_center(v.side))
            if catastrophic or spot is None or rng.random() < 0.15:
                pl.body.cause = f"the destruction of your {v.vt.name}"
                hit_actor(self, pl, rng.uniform(80, 200), "burn", None, f"a burning {v.vt.name}")
                if pl.alive:
                    pl.body.dead = True
                    self.kill(pl, None)
                return
            v.crew_actors = [c for c in v.crew_actors if c is not pl]
            v.player_crewed = False
            v.player_station = None
            pl.vehicle = None
            pl.x, pl.y = spot
            self.place_on_map(pl)
            pl.stance = 2
            self.msg(f"You haul yourself out of the hatch of the stricken {v.vt.name} and drop to the ground!", "warn")
            if rng.random() < 0.5:
                hit_actor(self, pl, rng.uniform(5, 25), "burn", None, "flames")
            survivors = max(0, survivors - 1)
        # AI crew bail out as soldiers
        crew_sq = None
        for i in range(survivors):
            spot = self.free_around(v, self.brain_enemy_center(v.side))
            if spot is None:
                break
            # a gun's crew are gunners; everything else with a crew, tank crewmen (and drivers)
            c = make_soldier(self, v.nation, "artilleryman" if v.vt.vtype == "fieldgun" else "tank_crew",
                             post="aa" if v.vt.vtype == "aagun" else None)
            c.x, c.y = spot
            c.stance = 2
            c.suppression = 70
            if crew_sq is None:
                crew_sq = Squad(v.side, v.nation, "rifle", f"{v.vt.name} crew")
                crew_sq.order = Order("retreat", issued=self.turn)
                self.squads.append(crew_sq)
            c.squad = crew_sq
            crew_sq.members.append(c)
            self.add_actor(c)
            if rng.random() < 0.4:
                c.body.damage(rng, rng.choice(("l_arm", "r_arm", "torso", "l_leg")), rng.uniform(5, 30), "burn")
        if crew_sq:
            crew_sq.leader = crew_sq.members[0]
        v.crew = 0

    def disembark_all(self, v, automatic=False):
        for p in list(v.passengers):
            if automatic and p.is_player and v.ai.get("player_passenger_assignment"):
                if not v.ai.get("dismount_notice"):
                    self.msg("The crew calls for passengers to dismount. Press e to get out when ready.", "info")
                    v.ai["dismount_notice"] = True
                continue
            spot = self.free_around(v, None)
            if spot is None:
                # jump into the water off the side
                m = self.map
                for cx, cy in v.cells():
                    for dx in (-1, 0, 1):
                        for dy in (-1, 0, 1):
                            xx, yy = cx + dx, cy + dy
                            if m.in_bounds(xx, yy) and (xx, yy) not in self.soldier_at and \
                                    (xx, yy) not in self.vehicle_at and (m.walk[xx, yy] or m.water[xx, yy] >= 2):
                                spot = (xx, yy)
                if spot is None:
                    continue
            v.passengers.remove(p)
            p.vehicle = None
            p.ai.pop("rider", None)
            p.x, p.y = spot
            self.place_on_map(p)
            p.stance = 1
            if p.is_player:
                self.msg("You pile out!", "warn")
        if v.squad is not None and v.squad.members:
            sq = v.squad
            if not v.passengers and v in sq.vehicles and v.vt.vtype in ("lc", "truck", "car"):
                sq.vehicles.remove(v)
            if sq.order.kind == "attack" and sq.order.obj is None:
                commander_update(self, sq.side)

    # ================================================================== vehicles
    def _vehicle_room(self, v, x, y, facing):
        """Can the vehicle stand here, facing so?  Returns (cells, things to crush, men to run over) or None."""
        m = self.map
        vt = v.vt
        cells = v.cells(x, y, facing)
        crush = []
        victims = []
        for cx, cy in cells:
            if not m.in_bounds(cx, cy):
                return None
            o = self.vehicle_at.get((cx, cy))
            if o is not None and o is not v:
                return None
            tid = int(m.t[cx, cy])
            d = T.DEFS[tid]
            if vt.water == "water":
                if d.water < 1:
                    return None
            elif d.water >= 2 and vt.water != "amphib":
                return None
            if not d.walk and d.water < 1:
                if d.crush == 0 or d.crush > vt.crush:
                    return None
                crush.append((cx, cy))
            a = self.soldier_at.get((cx, cy))
            if a is not None and a.alive:
                victims.append(a)
        return cells, crush, victims

    def _clear_of(self, a, cells):
        """A free tile next to a soldier that's out of the way of a vehicle's new footprint."""
        m = self.map
        opts = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                xx, yy = a.x + dx, a.y + dy
                if (dx or dy) and (xx, yy) not in cells and m.in_bounds(xx, yy) and m.walk[xx, yy] and \
                        (xx, yy) not in self.soldier_at and (xx, yy) not in self.vehicle_at and m.water[xx, yy] < 2:
                    opts.append((xx, yy))
        return self.rng.choice(opts) if opts else None

    def turn_vehicle(self, v, facing) -> bool:
        """Swing the hull round on the spot, if there's room."""
        from .vdamage import can_move, turret_turns
        facing %= 8
        if facing == v.facing:
            return True
        if v.vt.static:
            v.facing = facing
            if not v.vt.turret:
                v.turret = facing         # (a gun on a carriage: the barrel is the trail's direction)
            return True
        if not can_move(v):
            return False                  # a broken track or a dead engine: it doesn't pivot either
        room = self._vehicle_room(v, v.x, v.y, facing)
        if room is None or room[1] or room[2]:
            return False
        self.lift_vehicle(v)
        if not v.vt.turret:
            v.turret = facing                                  # a gun in the hull points where the hull does
        elif not turret_turns(v):
            v.turret = (v.turret + facing - v.facing) % 8      # a jammed turret swings with the hull
        v.facing = facing
        self.place_vehicle(v)
        return True

    def try_move_vehicle(self, v, dx, dy, reverse=False):
        """Drive one tile.  Returns the time it took, or None if the way is blocked."""
        if v.ai.get("fuel", 100) <= 0 and "wagon" not in v.vid:
            if v.player_crewed and not v.ai.get("dry_reported"):
                self.msg("The engine stops: the fuel tank is dry. Bring a jerrycan or reach a workshop.", "warn")
                v.ai["dry_reported"] = True
            return None
        from .vdamage import stalls
        if stalls(self, v):
            return 150                    # (a damaged engine dies under load: the time it takes to start her again)
        from .gamemap import octant
        m = self.map
        nx, ny = v.x + dx, v.y + dy
        if not m.in_bounds(nx, ny):
            return None
        vt = v.vt
        want = v.facing if (reverse or vt.static) else octant(dx, dy)
        # the heading we want - or, where there isn't room to swing, part of the way round, or none
        cands = [want]
        if want != v.facing:
            diff = (want - v.facing) % 8
            step = 1 if diff <= 4 else -1
            cands += [(v.facing + step) % 8, v.facing]
        room = None
        for f in cands:
            room = self._vehicle_room(v, nx, ny, f)
            if room is not None:
                break
        if room is None:
            if vt.water == "water":
                v.stuck += 1
            return None
        cells, crush, victims = room
        old = set(getattr(v, "_cells", None) or v.cells())
        # men in the way: the enemy may be run down; our own scramble clear (but not the wounded)
        newset = set(cells)
        for o in victims:
            if o.side != v.side and not o.ai.get("civilian"):
                if o.downed or self.rng.random() < 0.3:
                    o.body.cause = f"being crushed under a {vt.name}"
                    hit_actor(self, o, 200, "blunt", v, f"the tracks of a {vt.name}")
                    if o.alive:
                        return 100
                    continue
                return None
            if o.downed or o.is_player or not o.active:
                return None
            spot = self._clear_of(o, newset)
            if spot is None:
                return None
            del self.soldier_at[(o.x, o.y)]
            o.x, o.y = spot
            self.soldier_at[spot] = o
            self.note_move(o)
            if self.rng.random() < 0.05:
                o.say(self.rng.choice(["Watch it!", "Christ!", "Hey!"]) if translate.in_english(o) else "!",
                      self.turn)
        cost = v.move_cost(int(np.mean([T.VCOST[int(m.t[cx, cy])] for cx, cy in cells])))
        # smash through what's in the way
        for cx, cy in crush:
            if (cx, cy) in old:
                continue
            tid = int(m.t[cx, cy])
            d = T.DEFS[tid]
            if d.key == "hedge" and self.rng.random() < 0.25:
                v.stuck += 1
                if self.can_see(v.x, v.y):
                    self.msg(f"{cap(self.name_of_vehicle(v))} rears up on the hedgerow, exposing its belly.", "combat")
                return 300
            m.t[cx, cy] = T.INTO[tid]
            m.hp[cx, cy] = T.HP[m.t[cx, cy]]
            self.mark_terrain_dirty(cx, cy)
            self.emit_sound(cx, cy, 60, "crash", f"a {vt.name} smashing through {d.name}", v.side, v)
            cost += 150
        self.lift_vehicle(v)
        if not v.vt.turret:
            v.turret = f
        elif f != v.facing:
            from .vdamage import turret_turns
            if not turret_turns(v):
                v.turret = (v.turret + f - v.facing) % 8
        v.facing = f
        v.x, v.y = nx, ny
        self.place_vehicle(v)
        v.moved_turn = self.turn
        v.stuck = 0
        for p in v.passengers + v.crew_actors:
            p.x, p.y = nx, ny
        # mines under any new part of it
        for cx, cy in cells:
            if (cx, cy) in old:
                continue
            mn = m.mines.get((cx, cy))
            if mn is not None and (mn.kind == "at" or self.rng.random() < 0.4):
                del m.mines[(cx, cy)]
                from .combat import hit_vehicle
                self.msg("A mine detonates under a vehicle!", "death", (cx, cy))
                explode(self, cx, cy, 120 if mn.kind == "at" else 50, 2, frags=10, source="a mine", self_vehicle=v)
                hit_vehicle(self, v, 60 if mn.kind == "at" else 10, 150, cx, cy, None, "a mine", kind="ap", face=3)
                if mn.kind == "at":
                    v.tracks = False
                break
        if self.rng.random() < 0.3:
            self.emit_sound(nx, ny, 55 if vt.vtype in ("tank", "td", "spg", "ltank") else 45, "engine",
                            f"the clank and rumble of {'tracks' if vt.vtype in ('tank', 'td', 'spg', 'ltank', 'halftrack', 'tankette') else 'an engine'}",
                            v.side, v)
        return cost

    def move_vehicle(self, v, dx, dy, reverse=False) -> int:
        c = self.try_move_vehicle(v, dx, dy, reverse)
        return 100 if c is None else c

    # ================================================================== explosives
    def land_explosive(self, item, x, y, thrower, cook=0, placed_charge=False, hidden=False):
        from .conduct import current
        t = item.t
        m = self.map
        if t.kind == "grenade" and (t.gtype in ("molotov", "gammon", "at") or t.fuse <= 1):
            self._detonate_item(item, x, y, thrower)
            return
        fuse = max(1, t.fuse - cook + self.rng.randint(-1, 1 if t.id not in ("type97", "type99_gr") else 3))
        item.data = dict(item.data or {}, live=fuse)
        m.add_item(x, y, item)
        self.explosives.append(dict(item=item, x=x, y=y, fuse=fuse, thrower=thrower, holder=None,
                                    placed=placed_charge, hidden=hidden, evidence=current(self)))
        if self.player and math.hypot(x - self.player.x, y - self.player.y) < 3 and thrower is not self.player:
            self.msg("A grenade lands right next to you!" if t.kind == "grenade" else "A charge lands beside you!",
                     "death")

    def pick_live(self, item, a):
        for e in self.explosives:
            if e["item"].iid == item.iid:
                e['item'] = item
                e["holder"] = a
                e['placed'] = e['hidden'] = False
                if item.data:
                    item.data.pop('on_vehicle', None)
                if a.is_player:
                    self.msg(f"You snatch up the live {item.t.name}! THROW IT!", "death")

    def drop_live(self, item, x, y):
        for e in self.explosives:
            if e["item"].iid == item.iid:
                e['item'] = item
                # A returned grenade is a new throw. Do not blame the thrower
                # for a different person's later aim, or reuse the original intent.
                from .conduct import current
                evidence = current(self)
                if evidence is not None:
                    e['thrower'] = next((a for a in self.actors if a.id == evidence['source']), e['thrower'])
                e['evidence'] = evidence
                e["holder"] = None
                e["x"], e["y"] = x, y
                e['placed'] = e['hidden'] = False
                if item.data:
                    item.data.pop('on_vehicle', None)

    def explosive_danger(self, x, y, r, z=0):
        best = None
        bd = r + 0.5
        for e in self.explosives:
            if e["holder"] is not None or (e.get("hidden") and e["fuse"] > 2):
                continue                           # (a charge on a time pencil: nobody knows it's there)
            ez = int((e["item"].data or {}).get("z", 0))
            if ez != z:
                continue
            d = math.hypot(e["x"] - x, e["y"] - y)
            if d < bd and e["item"].t.blast_r > 0:
                bd, best = d, (e["x"], e["y"])
        return best

    def _tick_explosives(self):
        keep = []
        for e in self.explosives:
            ground, gx, gy = self.map, e['x'], e['y']
            if e['holder'] is None:
                # A vehicle can carry its charge beyond the original ground
                # cell. Remove that stored item on detonation as well.
                land = self.__dict__.get('landscape')
                if e['fuse'] <= 1 and not ground.in_bounds(gx, gy) and land is not None and land.frame is ground:
                    wx, wy = land.world_pos(gx, gy)
                    key = wx//land.w, wy//land.h
                    if key in land.maps:
                        ground = land.preload(self, key)
                        gx, gy = wx % land.w, wy % land.h
                # A compressed cell restores a new Python item object. Rebind
                # by its persistent ID so detonation removes the actual charge
                # from the ground, preserving its current damage/condition.
                physical = next((it for it in ground.items.get((gx, gy), ())
                                 if it.iid == e['item'].iid), None)
                if physical is not None:
                    e['item'] = physical
            e["fuse"] -= 1
            it = e["item"]
            if e["fuse"] > 0:
                if it.data is not None:
                    it.data["live"] = e["fuse"]
                keep.append(e)
                continue
            h = e["holder"]
            if h is not None:
                if it in h.inv or h.weapon is it:
                    h.remove_item(it)
                x, y = h.x, h.y
                if h.vehicle is not None:
                    x, y = h.vehicle.x, h.vehicle.y
            else:
                x, y = e["x"], e["y"]
                ground.remove_item(gx, gy, it)
                # thrown back by the player, or picked up and thrown by anyone: find it
            from .conduct import attack
            with attack(self, e['thrower'], (x, y), evidence=e.get('evidence'), collateral=True):
                self._detonate_item(it, x, y, e["thrower"], placed=e.get('placed', False) and h is None)
        self.explosives = keep

    def _detonate_item(self, item, x, y, thrower, *, placed=False):
        t = item.t
        m = self.map
        attached = (item.data or {}).get('on_vehicle')
        if attached is not None:
            # The charge stays with a vehicle, including one wrecked before
            # its fuse burns down. Duds, smoke and fire use that location too.
            v = next((v for v in self.vehicles if v.id == attached), None)
            if v is not None:
                x, y = v.pos
        if (item.data or {}).get("dud") or self.rng.random() < max(t.dud or 0, 1 - item.condition):
            item.data = dict(item.data or {}, dud=True)
            item.data.pop("live", None)
            if item not in m.items.get((x, y), ()):      # (an impact fuse: it's already lying there)
                m.add_item(x, y, item)
            if self.can_see(x, y):
                self.msg(f"The {t.name} fizzles. A dud.", "info", (x, y))
            return
        if t.kind == "grenade" and t.gtype == "molotov":
            # the bottle bursts, the petrol flashes off, and the rest of it burns where it ran
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    ignite(self, x + dx, y + dy, 3)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    a = self.actor_at(x + dx, y + dy, int((item.data or {}).get("z", 0)))
                    if a is not None and a.alive:
                        a.body.burning = max(a.body.burning, 4)
                        hit_actor(self, a, self.rng.uniform(10, 30), "burn", thrower, "a Molotov cocktail")
            iz = int((item.data or {}).get("z", 0))
            v = self.vehicle_at.get((x, y)) if iz == 0 else None
            if v is not None and not v.dead:
                vt = v.vt
                # the engine deck (the rear) is where a bottle does its work; a truck burns from anywhere
                from .combat import vehicle_face
                rear = vt.vtype in ("truck", "car", "halftrack", "armcar") or \
                    vehicle_face(v, x, y) in (2, 3) or self.rng.random() < 0.35
                if rear and self.rng.random() < 0.75:
                    v.burning = max(v.burning, 30)
                    self.msg(f"Flames run over the engine deck of {self.name_of_vehicle(v)}!", "combat", v.pos)
                else:
                    self.msg(f"Burning petrol sheets off the {vt.name}.", "combat", v.pos)
            self.emit_sound(x, y, 40, "glass", "a bottle smashing and the whoomp of fuel", None, thrower)
            self.effect_explosion(x, y, 1)
            self.effect_splash(x, y)
            return
        if t.smoke:
            self.smoke_sources.append([x, y, 25, t.smoke / 10.0])
            self.emit_sound(x, y, 25, "smoke", "the hiss of a smoke grenade", None, thrower)
        if t.fire:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if self.rng.random() < 0.6:
                        ignite(self, x + dx, y + dy, t.fire)
        if t.gtype == "wp":
            # phosphorus clings: a man it catches keeps burning, and a truck's paint and canvas go up
            iz = int((item.data or {}).get("z", 0))
            for dx in range(-2, 3):
                for dy in range(-2, 3):
                    a = self.actor_at(x + dx, y + dy, iz)
                    if a is not None and a.alive and self.rng.random() < 0.4:
                        a.body.burning = max(a.body.burning, self.rng.randint(3, 8))
                    v = self.vehicle_at.get((x + dx, y + dy)) if iz == 0 else None
                    if v is not None and not v.dead and self.rng.random() < 0.25:
                        v.burning = max(v.burning, 20)
            if self.can_see(x, y):
                self.msg("The phosphorus spits and clings.", "warn", (x, y))
        if t.blast > 0:
            pen = t.pen
            explode(self, x, y, t.blast, t.blast_r, frags=t.frags, frag_dmg=t.frag_dmg, pen=pen,
                    attacker=thrower, source=f"a {t.name}", crater=t.kind == "explosive",
                    contact=placed and t.kind == 'explosive' and attached is None,
                    z=int((item.data or {}).get("z", 0)))
            if t.kind == "explosive":
                self._cut_rails(x, y)

    def _cut_rails(self, x, y):
        """A charge against the rails: a metre of track twisted up out of the ballast."""
        rail = T.ID.get("rail")
        m = self.map
        cut = False
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                xx, yy = x + dx, y + dy
                if m.in_bounds(xx, yy) and m.t[xx, yy] == rail:
                    m.t[xx, yy] = T.ID["crater"]
                    cut = True
        if cut:
            self.mark_terrain_dirty(x - 1, y - 1, x + 2, y + 2)
            from .agents import rail_blast
            rail_blast(self, x, y)

    def mark_terrain_dirty(self, x0: int, y0: int, x1: int | None = None, y1: int | None = None):
        """Queue a local terrain rectangle for O(1) derived-array refresh at end of turn."""
        if x1 is None:
            x1 = x0 + 1
        if y1 is None:
            y1 = y0 + 1
        x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
        rects = self.__dict__.get("_dirty_rects")
        if rects is None:
            rects = self._dirty_rects = []
        # Coalesce with any nearby/overlapping rect so one blast refreshes one tight window
        for i, (rx0, ry0, rx1, ry1) in enumerate(rects):
            if x0 <= rx1 + 4 and x1 + 4 >= rx0 and y0 <= ry1 + 4 and y1 + 4 >= ry0:
                nx0, ny0, nx1, ny1 = min(rx0, x0), min(ry0, y0), max(rx1, x1), max(ry1, y1)
                if (nx1 - nx0) * (ny1 - ny0) <= 4096:
                    rects[i] = (nx0, ny0, nx1, ny1)
                    return
        rects.append((x0, y0, x1, y1))

    def schedule_shell(self, x, y, flight, power, radius, frags, frag_dmg, attacker, source,
                       whistle=True, sound=None, side=None, fire=0, pen=0, smoke=False):
        from .conduct import current
        self.shells.append(dict(x=x, y=y, t=self.turn + flight, power=power, radius=radius, frags=frags,
                                frag_dmg=frag_dmg, attacker=attacker, source=source, whistle=whistle,
                                sound=sound, side=side, fire=fire, pen=pen, smoke=smoke, evidence=current(self)))
        landscape = self.__dict__.get('landscape')
        if landscape is not None and landscape.frame is self.map and self.player is not None:
            if not self.map.in_bounds(x,y) or landscape.dormant_near(x+landscape.origin[0], y+landscape.origin[1],
                                                                       radius+32):
                landscape.center = None  # activate the impact neighborhood at the next safe frame boundary

    def _tick_shells(self):
        keep = []
        warned = False
        m = self.map
        p = self.player
        for s in self.shells:
            dtt = s["t"] - self.turn
            if dtt == 1 and s["whistle"]:
                # the whistle: everyone near drops flat
                for a in self.actors:
                    if a.alive and a.vehicle is None and abs(a.x - s["x"]) <= s["radius"] + 4 and \
                            abs(a.y - s["y"]) <= s["radius"] + 4 and not a.is_player:
                        if a.stance < 2 and self.rng.random() < 0.8:
                            a.stance = 2
                        a.suppression = min(100, a.suppression + 15)
                if p is not None and math.hypot(s["x"] - p.x, s["y"] - p.y) < 30:
                    self.audio("shell", s["x"], s["y"], 72)
                if p is not None and not warned and math.hypot(s["x"] - p.x, s["y"] - p.y) < 22 and p.body.deaf <= 0:
                    warned = True
                    self.msg(f"INCOMING! You hear {s['sound'] or 'the shriek of an incoming shell'}!", "death")
                    self.add_sound_mark(s["x"], s["y"], "!", 1, "shell")
            if dtt <= 0:
                x, y = s["x"], s["y"]
                if m.in_bounds(x, y):
                    if s.get("smoke"):
                        # a smoke round: a pop, and a white cloud that spreads and drifts on the wind
                        self.effect_explosion(x, y, 0)
                        self.emit_sound(x, y, 70, "explosion", "the dull pop of a smoke shell", None, None)
                        self.smoke_sources.append([x, y, 70, 3.0])
                    else:
                        from .conduct import attack
                        with attack(self, s['attacker'], (x, y), evidence=s.get('evidence'), collateral=True):
                            explode(self, x, y, s["power"], s["radius"], frags=s["frags"], frag_dmg=s["frag_dmg"],
                                    attacker=s["attacker"], source=s["source"], fire=s["fire"], pen=s["pen"])
                continue
            keep.append(s)
        self.shells = keep

    def _tick_pending(self):
        keep = []
        for pe in self.pending_explosions:
            pe[5] -= 1
            if pe[5] > 0:
                keep.append(pe)
                continue
            x, y, pw, r, fire = pe[:5]
            src = "a bouncing S-mine" if len(pe) > 6 and pe[6] == "smine" else "secondary explosions"
            if len(pe) > 6 and pe[6] == "smine":
                explode(self, x, y, pw, r, frags=36, frag_dmg=24, source=src, crater=False, air_burst=True)
            else:
                explode(self, x, y, pw, r, frags=int(pw / 8), frag_dmg=22, source=src, fire=fire)
                if self.can_see(x, y):
                    self.msg("Stored munitions cook off in a chain of blasts!", "warn", (x, y))
        self.pending_explosions = keep

    # ================================================================== sound
    def audio(self, kind, x, y, loud=60, weapon=None, power=0, extra=None):
        """Queue a sound for the audio system (it decides what the player actually hears)."""
        ev = getattr(self, "audio_events", None)
        if ev is None:
            ev = self.audio_events = []
        ls = self.__dict__.get("landscape")
        if kind == "voice" and ls is not None and ls.frame is self.map and isinstance(extra, dict):
            extra = dict(extra, speech_world=ls.world_pos(x, y))
        if kind == "voice" and self.player is not None:
            from .speech import voice_level
            if voice_level(self.player, x, y, loud, extra)[1] < .015:
                return
            if len(ev) >= 400:
                # A busy battle may fill the effects queue before speech is collected this turn.
                # Keep the bounded queue, but reserve a place for an audible spoken line.
                oldest_effect = next((i for i, e in enumerate(ev) if e[0] != "voice"), None)
                if oldest_effect is not None:
                    ev.pop(oldest_effect)
        if len(ev) < 400:
            ev.append((kind, weapon, x, y, loud, power, self.turn, extra))

    def emit_sound(self, x, y, loud, kind, desc, side, source, weapon=None, power=0, extra=None):
        m = self.map
        if not m.in_bounds(x, y):
            return
        if kind == "engine" and source is not None and getattr(source, "vt", None) is not None:
            extra = "wheels" if source.vt.vtype in ("truck", "car", "armcar") else None
        self.audio(kind, x, y, loud, weapon, power, extra)
        p = self.player
        if loud >= 50 and p is not None and kind not in ("shout", "thunder"):
            d = abs(p.x - x) + abs(p.y - y)
            if d < 40:
                self.noise = min(100.0, self.noise + loud / (12.0 + d))
        # AI hearing: each side hears it at its nearest soldier.  Walls only ever muffle, so nobody
        # outside the open-air range needs the full trace.
        from .senses import weather_masking
        max_hear = 10 ** ((loud - HEAR_THRESHOLD - weather_masking(self)) / 20.0) if loud < 90 else 1e9
        pos, acts = self.actor_array()
        n_idx = self.__dict__.get("_native_near")
        use_native_near = n_idx is not None and hasattr(n_idx, "nearest_of_side")
        d2 = None if use_native_near else (((pos[:, 0] - x) ** 2 + (pos[:, 1] - y) ** 2) if len(acts) else None)
        for s in SIDES:
            if side == s:
                continue
            if not len(acts):
                continue
            best = None
            best_d2 = 0.0
            if use_native_near:
                try:
                    hit = n_idx.nearest_of_side(0 if s == ALLIES else 1, float(x), float(y),
                                                float(max_hear) if max_hear < 1e8 else None)
                except TypeError:
                    hit = n_idx.nearest_of_side(0 if s == ALLIES else 1, float(x), float(y))
                if hit is not None:
                    k, best_d2 = hit
                    if acts[k].active:
                        best = acts[k]
                    else:
                        if d2 is None:
                            d2 = (pos[:, 0] - x) ** 2 + (pos[:, 1] - y) ** 2
                        side_idx = self._side_indices[s]
                        live = [i for i in side_idx if d2[i] <= max_hear * max_hear and acts[i].active]
                        if live:
                            k = min(live, key=lambda i: d2[i])
                            best = acts[k]
                            best_d2 = float(d2[k])
            elif d2 is not None:
                side_idx = self._side_indices[s]
                if len(side_idx):
                    k = side_idx[np.argmin(d2[side_idx])]
                    if acts[k].active:
                        best = acts[k]
                        best_d2 = float(d2[k])
                    else:
                        live = [i for i in side_idx if d2[i] <= max_hear * max_hear and acts[i].active]
                        if live:
                            k = min(live, key=lambda i: d2[i])
                            best = acts[k]
                            best_d2 = float(d2[k])
            if best is None:
                continue
            lvl = sound_at(self, x, y, loud, best.x, best.y)
            if lvl < HEAR_THRESHOLD + (30 if best.body.deaf else 0):
                continue
            if source is not None and kind in ("gunfire", "cannon", "rocket", "flamer", "mortar",
                                               "footsteps", "engine", "reload", "digging", "wire",
                                               "whistle", "scream", "door", "crash", "flare"):
                dd = math.sqrt(best_d2)
                err = dd * 0.12
                ex = int(x + self.rng.gauss(0, err))
                ey = int(y + self.rng.gauss(0, err))
                self.brains[s].report(None, self.turn, sound=True, x=max(0, min(m.w - 1, ex)),
                                      y=max(0, min(m.h - 1, ey)))
                # squads nearby perk up
                if best.squad is not None and dd < 40 and kind not in ("footsteps",):
                    best.squad.last_contact = max(best.squad.last_contact, self.turn - 20)
        # the player
        p = self.player
        if p is None or source is p or not p.body.conscious:
            return
        lx, ly = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
        lvl = sound_at(self, x, y, loud, lx, ly)
        if p.body.deaf > 0:
            lvl -= 35
        if lvl < HEAR_THRESHOLD:
            return
        seen = m.visible[x, y] and kind not in ("explosion", "shell")
        if source is not None and hasattr(source, "side") and source.side == p.side and kind in ("footsteps", "reload", "digging"):
            return
        d = math.hypot(x - lx, y - ly)
        if not seen or kind in ("explosion",):
            err = d * 0.12
            mx = int(x + self.rng.gauss(0, err))
            my = int(y + self.rng.gauss(0, err))
            text = self._onomatopoeia(kind, weapon, power)
            if text:
                self.add_sound_mark(mx, my, text, 2 if kind != "explosion" else 3, kind)
            if kind in ("footsteps",) and d > 10:
                return
            key = (kind, desc, direction_word(x - lx, y - ly), distance_word(d))
            self._sound_msgs[key] = self._sound_msgs.get(key, 0) + 1

    def _onomatopoeia(self, kind, weapon, power):
        if kind == "gunfire" and weapon:
            cat = ITEMS[weapon].cat if weapon in ITEMS else ""
            if cat in ("lmg", "hmg"):
                return "brrrt"
            if cat in ("smg", "assault"):
                return "rat-tat"
            return "crack"
        if kind == "explosion":
            return "BOOM" if power >= 150 else "bang"
        return ONOMATOPOEIA.get(kind, "")

    def add_sound_mark(self, x, y, text, ttl, kind):
        col = {"gunfire": (230, 200, 120), "explosion": (255, 120, 60), "shell": (255, 60, 60),
               "footsteps": (150, 150, 170), "engine": (170, 170, 200), "scream": (255, 150, 150),
               "shout": (240, 240, 170)}.get(kind, (200, 200, 220))
        self.sound_marks.append(SoundMark(x, y, text, self.turn + ttl, kind, col))

    SOUND_CAT = {"gunfire": "gunfire", "cannon": "cannon fire", "explosion": "explosions",
                 "mortar": "mortars firing", "rocket": "rockets", "flamer": "a flamethrower",
                 "engine": "engines", "crash": "something heavy smashing through", "scream": "screaming",
                 "whistle": "a whistle", "footsteps": "movement", "reload": "movement",
                 "digging": "digging", "wire": "someone on the wire", "glass": "breaking glass",
                 "ricochet": "ricochets", "penetration": "armour being hit", "ping": "a Garand clip",
                 "melee": "hand-to-hand fighting", "door": "a door", "flare": "a flare pistol",
                 "smoke": "a smoke grenade", "aircraft": "aircraft", "click": "a click", "ramp": "a ramp",
                 "shout": "shouting"}

    def _flush_sound_msgs(self):
        if not self._sound_msgs:
            return
        mode = (self.__dict__.get("_prefs") or {}).get("sound_log", "all")
        if mode != "all":
            # the Options screen: only what's close (or nothing at all) goes in the log
            keep = ("very close", "close by", "nearby") if mode == "near" else ()
            self._sound_msgs = {k: n for k, n in self._sound_msgs.items() if k[3] in keep}
            if not self._sound_msgs:
                return
        p = self.player
        compass = p is not None and (p.has_tool("compass") is not None or p.has_tool("map") is not None)
        if not hasattr(self, "_sound_last"):
            self._sound_last = {}
        # bucket by category, direction and distance
        buckets = {}
        for (kind, desc, dirw, distw), n in self._sound_msgs.items():
            cat = self.SOUND_CAT.get(kind, kind)
            b = buckets.setdefault((cat, dirw, distw), [0, []])
            b[0] += n
            if desc not in b[1]:
                b[1].append(desc)
        out = sorted(buckets.items(), key=lambda kv: (kv[0][2] != "very close", kv[0][2] != "close by", -kv[1][0]))
        shown = 0
        for (cat, dirw, distw), (n, descs) in out:
            key = (cat, dirw, distw)
            last = self._sound_last.get(key)
            new_descs = [d for d in descs if last is None or d not in last[1]]
            if last is not None and self.turn - last[0] < 8 and not new_descs:
                continue
            self._sound_last[key] = (self.turn, set(descs) | (last[1] if last else set()))
            where = f"to the {dirw}" if compass else f"off to the {dirw}"
            if self.__dict__.get("domain") == "aboard":
                # aboard, the bow is to the right of the plan: a sailor's directions
                where = {"E": "ahead", "W": "astern", "N": "to port", "S": "to starboard", "NE": "off the port bow",
                         "SE": "off the starboard bow", "NW": "off the port quarter",
                         "SW": "off the starboard quarter"}.get(dirw, where)
            detail = ""
            if cat in ("gunfire", "cannon fire", "explosions") and descs:
                detail = " (" + ", ".join(descs[:2]) + ")"
            if cat == "movement":
                text = f"You hear movement {distw}" + (f", {where}." if distw not in ("very close",) else "!")
            elif cat == "screaming":
                text = f"Someone is screaming {distw}: '{descs[0]}'" if descs else f"Screams {distw}."
            else:
                heavy = n >= 6 and cat == "gunfire"
                text = f"{'Heavy ' if heavy else ''}{cat[0].upper() + cat[1:] if heavy else 'You hear ' + cat} {where}, {distw}{detail}."
            self.msg(text, "sound")
            shown += 1
            if shown >= 2:
                break
        self._sound_msgs = {}

    def near_miss(self):
        p = self.player
        self.last_near_miss = self.turn
        if p is not None:
            self.audio("whizz", p.x, p.y, 72)
            if self.rng.random() < 0.2:
                self.audio("ricochet", p.x + self.rng.randint(-2, 2), p.y + self.rng.randint(-2, 2), 65)
        if self.turn - self.last_whizz_msg < 3:
            return
        self.last_whizz_msg = self.turn
        self.msg(self.rng.choice(["Bullets snap past your head!", "Rounds crack overhead!",
                                  "Something zips past your ear!", "Dirt kicks up beside you!",
                                  "A bullet whines off something next to you!"]), "warn")

    # ================================================================== effects (render hints)
    def _vis_effect(self, x, y):
        return self.map.in_bounds(x, y) and self.map.visible[x, y]

    def effect_flash(self, x, y):
        if self._vis_effect(x, y):
            self.effects.append(dict(t=self.turn, kind="flash", x=x, y=y))
        if self.is_night():
            self.map.lights.append([x, y, 2, self.turn])

    def effect_tracer(self, x0, y0, x1, y1, mg=False, rocket=False):
        if self._vis_effect(x0, y0) or self._vis_effect(x1, y1):
            self.effects.append(dict(t=self.turn, kind="tracer", x0=x0, y0=y0, x1=x1, y1=y1, mg=mg, rocket=rocket))

    def effect_explosion(self, x, y, r):
        if self._vis_effect(x, y) or r >= 3:
            self.effects.append(dict(t=self.turn, kind="explosion", x=x, y=y, r=r))

    def effect_splash(self, x, y):
        if self._vis_effect(x, y):
            self.effects.append(dict(t=self.turn, kind="splash", x=x, y=y))

    def effect_flame(self, pts):
        if pts and any(self._vis_effect(x, y) for x, y in pts):
            self.effects.append(dict(t=self.turn, kind="flame", pts=pts))

    def effect_throw(self, x0, y0, x1, y1):
        if self._vis_effect(x0, y0) or self._vis_effect(x1, y1):
            self.effects.append(dict(t=self.turn, kind="throw", x0=x0, y0=y0, x1=x1, y1=y1))

    # ================================================================== environment
    def swimming(self, a):
        heavy = a.carried_weight() > 15 and not a.find(lambda i: i.tid == "mae_west")
        if heavy:
            a.body.drown += 1
            if a.is_player:
                if a.body.drown == 1:
                    self.msg("The water closes over your head. Your kit drags you down!", "death")
                elif a.body.drown == 3:
                    self.msg("You're drowning! Drop your heavy gear!", "death")
            if a.body.drown >= 5:
                # (hit_actor names the cause if this is what kills him; a man who gets out died of something else)
                hit_actor(self, a, self.rng.uniform(4, 10), "blunt", None, "drowning", part="torso", silent=True)
            if a.body.drown >= 12 and a.alive:
                a.body.dead = True
                a.body.cause = "drowning"
                self.kill(a, None)
        else:
            a.body.drown = max(0, a.body.drown - 1)

    def _environment(self):
        m = self.map
        rng = self.rng
        f = m.fire
        sm = m.smoke
        rain = self.weather in ("rain", "storm", "snow", "blizzard")
        if _native.core is not None and hasattr(_native.core, "env_scan"):
            has_fire, has_smoke = _native.core.env_scan(f, sm)
        else:
            has_fire, has_smoke = bool((f > 0).any()), bool(sm.max() > 0.01)
        if has_fire:
            fx, fy = np.nonzero(f > 0)
            if len(fx):
                x0, x1 = int(fx.min()), int(fx.max()) + 1
                y0, y1 = int(fy.min()), int(fy.max()) + 1
                if self.turn % 5 == 0:
                    from .equipment import fire_tick
                    fire_tick(self)
                f[fx, fy] -= 1
                ended_idx = f[fx, fy] == 0
                if ended_idx.any():
                    ex, ey = fx[ended_idx], fy[ended_idx]
                    m.t[ex, ey] = T.BURNT[m.t[ex, ey]]
                    m.hp[ex, ey] = T.HP[m.t[ex, ey]]
                    self.mark_terrain_dirty(int(ex.min()), int(ey.min()), int(ex.max()) + 1, int(ey.max()) + 1)
                # spread (bounded to active fire neighbourhood instead of full map)
                sx0, sx1, sy0, sy1 = x0, x1, y0, y1
                if self.turn % 2 == 0:
                    wx, wy = self.wind
                    pad = max(1, abs(wx), abs(wy))
                    sx0, sx1 = max(0, x0 - pad), min(m.w, x1 + pad)
                    sy0, sy1 = max(0, y0 - pad), min(m.h, y1 + pad)
                    fsub = f[sx0:sx1, sy0:sy1]
                    tsub = m.t[sx0:sx1, sy0:sy1]
                    src = (fsub > 0).astype(np.float32)
                    nb = np.zeros_like(src)
                    nb[1:, :] += src[:-1, :]
                    nb[:-1, :] += src[1:, :]
                    nb[:, 1:] += src[:, :-1]
                    nb[:, :-1] += src[:, 1:]
                    if wx or wy:
                        sw, sh = src.shape
                        dx0, dx1 = max(0, wx), min(sw, sw + wx)
                        ox0, ox1 = max(0, -wx), min(sw, sw - wx)
                        dy0, dy1 = max(0, wy), min(sh, sh + wy)
                        oy0, oy1 = max(0, -wy), min(sh, sh - wy)
                        if dx1 > dx0 and dy1 > dy0:
                            nb[dx0:dx1, dy0:dy1] += src[ox0:ox1, oy0:oy1] * 1.5
                    p = nb * (T.FLAM[tsub] / 100.0) * (0.04 if not rain else 0.01)
                    nrng = self.__dict__.get("np_rng")
                    if nrng is None:                   # (seeded: the same battle burns the same way every time)
                        nrng = self.np_rng = np.random.default_rng((getattr(self, "seed", 0) or 0) * 7919 + 11)
                    ign = nrng.random(p.shape) < p
                    ign &= (fsub == 0) & (T.FLAM[tsub] > 0)
                    cnt = int(ign.sum())
                    if cnt:
                        fsub[ign] = nrng.integers(15, 45, size=cnt).astype(np.int16)
                fwin = f[sx0:sx1, sy0:sy1]
                m.smoke[sx0:sx1, sy0:sy1][fwin > 0] += 0.35
                # burning soldiers (only the cells alight, not the whole roster)
                pos, acts = self.actor_array()
                if len(acts):
                    on_fire = np.nonzero(f[pos[:, 0].astype(np.intp), pos[:, 1].astype(np.intp)] > 0)[0]
                    for i in on_fire:
                        a = acts[i]
                        if a.alive and getattr(a, "z", 0) == 0:
                            hit_actor(self, a, rng.uniform(4, 10), "burn", None, "fire", silent=not a.is_player)
                            a.suppression = min(100, a.suppression + 20)
                # burning vehicles
                for v in self.vehicles:
                    if not v.dead and f[v.x, v.y] > 0 and rng.random() < 0.02:
                        v.burning = max(v.burning, 10)
        for a in self.actors:
            if a.alive and a.body.burning and a.vehicle is None:
                a.body.burning -= 1
                hit_actor(self, a, rng.uniform(3, 8), "burn", None, "burning", silent=True)
                if m.in_bounds(a.x, a.y) and T.FLAM[m.t[a.x, a.y]] > 20 and rng.random() < 0.2:
                    ignite(self, a.x, a.y, 1)
        # smoke sources
        keep = []
        for s in self.smoke_sources:
            x, y, ttl, amt = s
            m.smoke[max(0, x - 2):x + 3, max(0, y - 2):y + 3] += amt * 0.5
            s[2] -= 1
            if s[2] > 0:
                keep.append(s)
        self.smoke_sources = keep
        # smoke diffusion and decay
        sm = m.smoke
        if has_smoke or has_fire or self.smoke_sources:
            if has_smoke or sm.max() > 0.01:
                wx, wy = self.wind
                drift = self.turn % 3 == 0 and bool(wx or wy)
                if _native.core is not None:
                    m.smoke = _native.core.diffuse(sm, wx, wy, drift, rain)
                else:
                    nb = np.zeros_like(sm)
                    nb[1:, :] += sm[:-1, :]
                    nb[:-1, :] += sm[1:, :]
                    nb[:, 1:] += sm[:, :-1]
                    nb[:, :-1] += sm[:, 1:]
                    sm = sm * 0.55 + nb * 0.1
                    if drift:
                        dr = np.zeros_like(sm)
                        sx_src = slice(0, sm.shape[0] - wx) if wx > 0 else slice(-wx, sm.shape[0])
                        sx_dst = slice(wx, sm.shape[0]) if wx > 0 else slice(0, sm.shape[0] + wx)
                        sy_src = slice(0, sm.shape[1] - wy) if wy > 0 else slice(-wy, sm.shape[1])
                        sy_dst = slice(wy, sm.shape[1]) if wy > 0 else slice(0, sm.shape[1] + wy)
                        if abs(wx) < sm.shape[0] and abs(wy) < sm.shape[1]:
                            dr[sx_dst, sy_dst] = sm[sx_src, sy_src] * 0.97
                        sm = dr
                    sm *= 0.96 if not rain else 0.9
                    sm[sm < 0.02] = 0
                    m.smoke = sm.astype(np.float32)
        if has_smoke or has_fire or self.smoke_sources or m.smoke_box is not None or "see" not in m.__dict__:
            m.update_see()

    def _weather_tick(self):
        from .weather import tick
        tick(self)

    # ================================================================== waves & strategic
    def schedule_wave(self, side, units, edge, delay=200, landing=False):
        landscape = self.__dict__.get('landscape')
        if landscape is not None and landscape.frame is self.map:
            landscape.reserves.setdefault((self.sector.x, self.sector.y), []).append(
                dict(side=side, units=Counter(units), edge=edge, turn=self.turn+delay, landing=landing))
            return
        self.waves.append(dict(side=side, units=Counter(units), edge=edge, turn=self.turn + delay,
                               landing=landing))

    def _tick_waves(self):
        landscape = self.__dict__.get('landscape')
        if landscape is not None and landscape.frame is self.map:
            return landscape.tick_waves(self)
        from .spawn import spawn_units, split_local
        keep = []
        for w in self.waves:
            if self.turn < w["turn"]:
                keep.append(w)
                continue
            now, later = split_local(w["units"], scale=self.__dict__.get("troop_scale", 1.0))
            # only send in what the map can take
            live = sum(1 for a in self.actors if a.side == w["side"] and a.alive)
            if live > 110 * self.__dict__.get("troop_scale", 1.0):
                w["turn"] = self.turn + 200
                keep.append(w)
                continue
            half = Counter({k: max(1, n // 2) if n else 0 for k, n in now.items()})
            rest = now - half
            spawn_units(self, w["side"], half, w["edge"], w["side"] == self.attacker, [], landing=w.get("landing", False),
                        wave=True)
            for sq in self.squads:
                if getattr(sq, "formation", None) is None:
                    self.command.attach_squad(self, sq)
            later.update(rest)
            commander_update(self, w["side"])
            if w["side"] == self.player_side:
                self.msg("Reinforcements are coming up behind you.", "radio")
            else:
                self.msg("You hear engines and shouting - more of them are coming.", "sound") \
                    if self.rng.random() < 0.6 else None
            if sum(later.values()) > 0:
                keep.append(dict(side=w["side"], units=later, edge=w["edge"],
                                 turn=self.turn + self.rng.randint(200, 420), landing=w.get("landing", False)))
        self.waves = keep

    def _strategic_tick(self):
        st = self.strategic
        cmd = self.command
        ops = self.__dict__.get("ops")
        if ops is not None and cmd.strategic_reach(self) > 0 and self.player.alive:
            ops.organise(self)
            ops.before_tick(self)
        else:
            st.concentration = {}
        st.player_orders = {self.player_side: cmd.strategic_orders}
        if not hasattr(st, "order_news"):
            st.order_news = []
        ls = self.__dict__.get('landscape')
        if self.__dict__.get("domain") in ("aboard", "air", "sea"):
            if ls is not None:
                ls.suspend(self)
            events = st.tick(None, None)        # at sea or in the air: the land war goes on without you in it
            events = [e for e in events if e[0] not in ("reinforce", "sally")]
        else:
            if ls is not None and ls.frame is self.map:
                for key, units in ls.sector_units(self).items():
                    if key in st.materialized:
                        st.at(*key, create=True).units = units
            events = st.tick(self.sector, self.local_units())
        if self.support is not None and self.sector is not None:
            try:
                self.support.fires.strategic_tick(self)    # the guns and squadrons of the war around you
            except Exception:
                if os.environ.get("FOW_DEBUG"):
                    raise
        from .intelligence import strategic_reports
        strategic_reports(self)
        for n in st.order_news:
            self.msg(n, "radio")
        st.order_news = []
        cmd.strategic_orders = [o for o in cmd.strategic_orders if o["kind"] in ("hold", "arty", "air")]
        if ops is not None and cmd.strategic_reach(self) > 0 and self.player.alive:
            ops.after_tick(self)
        if self.player.alive:
            cmd.consider_promotion(self)
        for ev in events:
            if ev[0] == 'world_transfer' and ls is not None:
                moved = ls.transfer(self,ev[1],ev[2],ev[3],ev[4])
                if ev[2] in st.materialized:
                    for incoming in events:
                        if incoming[0] == 'tactical_reinforce' and incoming[1] == ev[2] and incoming[2] == ev[3]:
                            used = incoming[3] & moved
                            incoming[3].subtract(used)
                            moved -= used
                continue
            if ev[0] == 'tactical_reinforce' and ls is not None:
                ls.reserves.setdefault(ev[1], []).append(dict(
                    side=ev[2], units=ev[3], edge=ev[4] or self.home_edge(ev[2]),
                    turn=self.turn+self.rng.randint(10, 90), landing=False))
                continue
            if ev[0] == "sally":
                self._sally(ev[1], ev[2], ev[3])
                continue
            if ev[0] == "reinforce":
                side, units, direction = ev[1], ev[2], ev[3]
                landing = len(ev) > 4 and ev[4] == "landing"
                edge = direction or self.home_edge(side)
                self.schedule_wave(side, units, edge, delay=self.rng.randint(10, 90), landing=landing)
        # news from elsewhere
        for n in st.news[-3:]:
            if self.player_near_radio(self.player_side) or self.rng.random() < 0.3:
                self.msg(f"Word comes down the line: {n}", "radio")
        st.news = []
        if ls is not None:
            ls.reconcile(self)

    def player_near_radio(self, side) -> bool:
        p = self.player
        if p is None:
            return False
        if p.has_tool("radio"):
            return True
        for a in self.actors:
            if a.side == side and a.alive and a.has_tool("radio") and abs(a.x - p.x) + abs(a.y - p.y) <= 4:
                return True
        return False

    def random_point_near_edge(self, edge, depth=0.3):
        m = self.map
        r = self.rng
        if edge is None:
            return r.randint(10, m.w - 10), r.randint(10, m.h - 10)
        d = r.uniform(0.05, depth)
        if edge == "N":
            return r.randint(5, m.w - 5), int(d * m.h)
        if edge == "S":
            return r.randint(5, m.w - 5), int((1 - d) * m.h)
        if edge == "W":
            return int(d * m.w), r.randint(5, m.h - 5)
        return int((1 - d) * m.w), r.randint(5, m.h - 5)

    def on_objective_taken(self, i, side, prev):
        o = self.map.objectives[i]
        p = self.player
        mine = side == p.side
        # the line goes where the ground went (front.py): a place taken is a bulge in it, there and then
        from .spawn import map_origin
        ox, oy = map_origin(self)
        wp = o.__dict__.get("_world_pos") or (o.x + ox, o.y + oy)
        self.__dict__.setdefault("places_taken", {})[(int(wp[0]), int(wp[1]))] = side
        self.strategic.__dict__["rev"] = self.strategic.__dict__.get("rev", 0) + 1
        if prev is None and not mine:
            return
        self.command.on_objective(self, i, side)
        for a in self.actors:
            if a.active:
                a.morale += 5 if a.side == side else -5
        # Whose business it is. A window on the moving world holds several sectors' ground (and several
        # churches): a man hears about his own section's objective, his own sector's fight and what
        # happens within sight of him. The rest reaches him only over a radio or as a commander.
        from .orders import objective_stake
        stake = objective_stake(self, o)
        if stake is None:
            return
        o.__dict__["player_knows"] = side           # (orders.believed_owner: he was told)
        where = "" if stake == "here" else f" ({stake})"
        if mine:
            self.msg(f"{cap(o.name)} is ours!" if not where else f"Radio: {o.name}{where} is taken.",
                     "good" if not where else "radio")
            # (the section's objective, whatever manoeuvre its order of the moment is: taken round a flank,
            # with the order pointing at a spot and no objective index, it used not to be counted at all)
            it = (p.squad.rep.get("intent") or {}) if p.squad is not None else {}
            ours_to_take = p.squad is not None and (
                p.squad.order.obj == i or (it.get("target") is not None and tuple(it["target"]) == o.pos))
            self.stats["objectives"] += 1 if ours_to_take else 0
            if not where:
                from . import diary
                diary.entry(self, "ground", f"{cap(o.name)} taken. We are digging in on it.")
            from . import renown
            if ours_to_take:
                renown.event(self, "objective", text=o.name)
        else:
            self.msg(f"We've lost {o.name}!" if not where else f"Radio: {o.name}{where} is lost.",
                     "warn" if not where else "radio")
            if not where:
                from . import diary
                diary.entry(self, "ground", f"{cap(o.name)} lost.")
        self.update_orders(force=True)

    def on_withdrawal(self, side):
        if side == self.player_side:
            self.msg("Word spreads along the line: we're pulling out. Fall back!", "warn")
            from .orders import recall
            recall(self, 12, "battalion headquarters", "The line can no longer be held; the battalion is pulling out.")
        else:
            self.msg("The enemy is falling back!", "good")

    def _battle_check(self):
        landscape = self.__dict__.get('landscape')
        if landscape is not None and landscape.frame is self.map:
            return landscape.battle_check(self)
        s = self.sector
        present = {side: any(a.side == side and a.active and not a.is_player and not a.ai.get("civilian") for a in self.actors) or
                   any(v.side == side and v.active for v in self.vehicles) or
                   any(w["side"] == side for w in self.waves) for side in SIDES}
        p = self.player
        if p.alive and p.state == "ok":
            present[p.side] = True
        if present[ALLIES] and not present[AXIS] and s.control != ALLIES:
            self.strategic._capture(s, ALLIES)
            self._sector_won(ALLIES)
        elif present[AXIS] and not present[ALLIES] and s.control != AXIS:
            self.strategic._capture(s, AXIS)
            self._sector_won(AXIS)

    def _sector_won(self, side):
        p = self.player
        for rec in getattr(self.map, "gen_positions", []):
            if rec.get("homefront") and not rec.get("destroyed") and \
                    rec.get('_world_sector', (self.sector.x,self.sector.y)) == (self.sector.x,self.sector.y):
                rec["side"] = side
        if side == p.side:
            self.msg(f"{self.sector.name} is clear of the enemy. The ground is ours.", "good")
            self.stats["sectors_won"] += 1
            self.command.on_sector_won(self, side)
        else:
            self.msg(f"{self.sector.name} is in enemy hands. You're behind their lines.", "warn")
        self.update_orders(force=True)

    def sector_for(self, entity):
        landscape = self.__dict__.get('landscape')
        if landscape is not None and landscape.frame is self.map:
            return landscape.sector_at(self, entity.x, entity.y)
        return self.sector

    # ================================================================== orders (diegetic)
    def update_orders(self, force=False):
        p = self.player
        if p is None or (not force and self.turn - self.orders_turn < 30):
            return
        if self.__dict__.get("domain") == "aboard" and self.__dict__.get("skysea") is not None:
            from . import aboard as _AB
            ss = self.skysea
            self.orders_turn = self.turn
            mis = (ss.mission or {}).get("text", "") if ss is not None else ""
            where = {"sailor": "Man your mount (e beside it).", "petty_officer": "See to your gun crew.",
                     "deck_officer": "The bridge: e at the helm or the plot for the conn.",
                     "ship_captain": "The bridge: e at the helm or the plot to command her.",
                     "sub_commander": "The conning tower: e at the periscope to command her.",
                     "admiral": "The flag bridge: e at the plot to signal the force."}.get(p.role, "")
            ab = self.aboard
            if ab is not None and ab.get("kind") == "ship":
                from . import shipboard as _SB
                from .shipyard import DECK_NAME
                from . import naval as _NV
                port = _NV.status_words(self)
                cond = "GENERAL QUARTERS" if ab["condition"] == "GQ" else \
                    (("In-port watch - you're on" if _SB.on_watch(self) else "Off watch - liberty (e at the rail)")
                     if ab["condition"] == "port" else
                     ("Condition III - you're on watch" if _SB.on_watch(self) else "Condition III - off watch"))
                job = _SB.task_line(self)
                self.player_orders = ((f"{job} " if job else "") + (port or "") + f"{cond}. "
                                      f"On {DECK_NAME.get(ab['deck'], ab['deck'])}. "
                                      + _SB.station_words(self) + ("" if port else f" {mis}"))
                if self.__dict__.get("landing") is not None:
                    from .landing import sea_line as _landing_sea
                    self.player_orders += _landing_sea(self)        # (the landing she is firing for)
                return
            self.player_orders = f"{mis} {where} ({_AB.status_line(self) or ''})"
            return
        self.orders_turn = self.turn
        sq = p.squad
        text = ""
        cmd = self.command
        self._squad_order_text = self._command_order_text = None      # (for the orders book: orders.py)
        pb = self.support.fires.player_battery(self) if self.support is not None else None
        gun = next((v for v in (sq.vehicles if sq is not None else ()) if v.ai.get("battery") and not v.dead), None)
        if sq is None:
            text = "No orders. Find your unit."
        elif pb is None and gun is not None and p.vehicle is None and cmd.billet is None:
            text = (f"Off your gun. The {gun.vt.name} is {int(math.hypot(gun.x - p.x, gun.y - p.y) * 2.2)} yards away: "
                    f"e beside it to take the layer's seat again.")
        elif pb is not None and cmd.billet is None:
            what = "tube" if pb.kind == "mortar" else "gun"
            text = (f"On your {what} with {pb.name}: stand by for fire missions. "
                    f"({pb.ammo} rounds left with the {'platoon' if pb.kind == 'mortar' else 'battery'}.)")
        elif cmd.billet is not None:
            text = f"You command {cmd.billet_title(self)}. C for command, m for the front."
            from .plan import for_player
            from .orders import known_enemy_objective
            pl = for_player(self)
            o = known_enemy_objective(self)        # (what our side knows he holds, on this sector's ground)
            if pl is not None and cmd.billet.echelon in ("platoon", "company"):
                text = f"You command {cmd.billet_title(self)}. Battalion: {pl[0]} (C: command)"
                self._command_order_text = pl[0]
            elif o is not None and cmd.billet.echelon in ("platoon", "company"):
                text = f"You command {cmd.billet_title(self)}. Battalion wants {o.name} taken. (C: command)"
                self._command_order_text = f"Take {o.name}."
        elif sq.player_led:
            text = "You lead. Press O to give your men orders."
            from .plan import for_player
            from .orders import known_enemy_objective
            pl = for_player(self)
            o = known_enemy_objective(self)
            if pl is not None:
                text = f"Company: {pl[0]} You lead."
            elif o is not None:
                text = f"Company wants {o.name} taken. You lead."
        else:
            o = sq.order
            leader = sq.leader
            lname = leader.full_name if leader is not None and not leader.is_player else "HQ"
            where = self._pointing(o)
            if o.kind == "attack":
                text = f"{lname}: 'We're taking {o.describe(self)[5:]}{where}. Keep moving!'"
            elif o.kind == "defend":
                text = f"{lname}: 'Dig in. We hold {o.describe(self)[5:]}{where}.'"
            elif o.kind == "retreat":
                text = f"{lname}: 'Fall back! Get out of here!'"
            elif o.kind == "follow":
                text = f"{lname}: 'Stay on me.'"
            else:
                text = f"{lname}: 'Hold here and keep your eyes open.'"
            self._squad_order_text = text.split(": ", 1)[-1].strip("'")
        from . import base as _BASE
        bo = _BASE.order_line(self)
        if bo:
            text = "ORDERS: " + bo
        if self.support is not None and self.map is not None:
            fm = self.support.fires.order_text(self)      # a fire mission for your gun or your mortar
            if fm:
                text = fm
        from .medevac import order_line as _medevac_line
        mv = _medevac_line(self)
        if mv:
            text = mv
        ctx = self.__dict__.get("ship_ashore")
        if ctx:
            left = ctx["back_by"] - self.turn
            from .orders import left_words
            text = (f"Ashore on liberty from {ctx['ship_name']}. Back aboard by 0500 "
                    f"({left_words(self, max(0, left))}): the port director has the boat."
                    if left > 0 else f"You're adrift from {ctx['ship_name']}! Get back aboard - the port director.")
        elif self.__dict__.get("awol"):
            text = "You missed your ship. You're absent without leave: report to the adjutant before the MPs find you."
        duty = getattr(self, "duty", None)
        if duty is not None and duty.task is not None:
            text = duty.task_text(self)
        if getattr(self, "renegade", False):
            text = "Own side hostile. Fight the enemy or rescue comrades to restore trust. T: details."
        if self.sector.control != p.side and not any(a.side == p.side and a.active and not a.is_player for a in self.actors):
            text = f"You're alone behind enemy lines. Get back to friendly territory ({self.home_edge(p.side) or '?'})."
        from .orders import book, summary, announcement
        entries = book(self)
        resolved = summary(self, entries)
        said, task = None, None
        if resolved is not None and not getattr(self, "renegade", False):
            text = resolved
            said, task = announcement(self, entries)
        if text != self.player_orders:
            self.player_orders = text
            it = p.find(lambda i: i.tid == "orders")
            if it is not None:
                it.data = {"text": text}
        if self.__dict__.get("landing") is not None:
            from .landing import orders_line as _landing_line
            self.player_orders = _landing_line(self, text)      # (H-hour, the next wave, your beach)
        # a clock ticking down in the orders isn't a new order, and nor is the sergeant's manoeuvre on the
        # way to the same objective: say it again only when the task itself changes
        gist = task if task is not None else re.sub(r"\d+ h \d+ min|\d+ min", "#", text)
        if isinstance(gist, tuple):
            gist = tuple(re.sub(r"\d+ h \d+ min|\d+ min|\d+ s\b", "#", g) if isinstance(g, str) else g for g in gist)
        if gist != self.__dict__.get("_orders_gist"):
            if (not force or self.turn > 0) and said is not False and (said or text):
                self.msg(said or text, "radio" if "HQ" in text else "shout")
            self._orders_gist = gist

    def _pointing(self, o):
        """The leader points: a direction and a rough distance."""
        from .ai import order_target
        p = self.player
        sq = p.squad
        t = order_target(self, sq) if sq is not None else None
        if t is None:
            return ""
        d = math.hypot(t[0] - p.x, t[1] - p.y)
        if d < 8:
            return " - right here"
        yd = int(round(d * 2.2 / 50.0) * 50) or 50
        return f" - there, {direction_word(t[0] - p.x, t[1] - p.y)}, {yd} yards"

    def order_target_for_player(self):
        from .orders import navigation
        pt = navigation(self)
        return pt[:2] if pt is not None else None

    def order_pointer(self):
        """The same authorized destination used by Enter and the orders book."""
        from .orders import navigation
        p = self.player
        if p is None or p.state != "ok" or self.map is None:
            return None
        pt = navigation(self)
        if pt is None or max(abs(pt[0] - p.x), abs(pt[1] - p.y)) <= 1:
            return None
        return pt

    # ================================================================== turn engine
    def player_fov(self):
        compute_light(self)
        player_fov(self)
        if (self.__dict__.get("_prefs") or {}).get("reveal_map"):
            self.map.explored[:] = True

    def player_done(self, max_turns=600):
        """After the player acts: run the world until the player may act again."""
        n = 0
        p = self.player
        while (self.player.moves <= 0 or not self.player.body.conscious) and not self.game_over and \
                not self.__dict__.get("succession_pending") and n < max_turns:
            self.world_turn()
            n += 1
            if self.player is not p or self.__dict__.get("succession_pending"):
                break
            if not self.player.body.conscious and n % 5 == 0:
                break
        self.player_fov()
        return n

    def world_turn(self):
        from . import speechdir
        speechdir.CURRENT = self            # (whose men are speaking: Actor.say asks the director)
        landscape = self.__dict__.get('landscape')
        if landscape is not None and landscape.frame is self.map:
            landscape.refresh(self)
        mv = self.__dict__.get("medevac")
        if mv is not None and mv.get("stage") == "arrived":
            from .medevac import hospital
            hospital(self)                         # (between turns: the map changes under everyone)
        self.turn += 1
        self.clock += 1
        from .afteraction import sample as _after_sample
        _after_sample(self)
        from .marks import remember_enemies as _remember_enemies
        from . import sitrep as _sitrep
        _sitrep.record_sightings(self)
        _sitrep.maybe_ask_report(self)
        _remember_enemies(self)
        if self.turn % 3 == 0:
            from .coach import tick as _coach_tick
            _coach_tick(self)
        landscape = self.__dict__.get('landscape')
        if landscape is not None and landscape.frame is self.map:
            landscape.background_tick(self)
        rng = self.rng
        m = self.map
        p = self.player
        if self.turn % 30 == 0:
            self.update_view_range()
        if self.is_night() or self.lit is not None:
            compute_light(self)
        self._arr_turn = -1
        # brains
        for i, s in enumerate(SIDES):
            b = self.brains[s]
            if b.due(self.turn):
                b.update(force=True)
        # squads
        if self.turn % 2 == 0:
            alive = []
            for sq in self.squads:
                if AI.squad_update(self, sq):
                    alive.append(sq)
            self.squads = alive
        if self.turn % 5 == 0:
            update_objectives(self, 5)
        if self.turn % 20 == 0:
            for s in SIDES:
                commander_update(self, s)
        # actors
        acts = [a for a in self.actors if not a.body.dead]
        rng.shuffle(acts)
        for a in acts:
            if a.body.dead:
                continue
            if not 0 <= a.morale <= 100:
                a.morale = min(100.0, max(0.0, a.morale))      # (brave or broken, but within the scale)
            cur_p = self.player
            a.moves += a.speed(self.turn) if a is not cur_p else a.speed()
            if a is cur_p and not self.__dict__.get("autopilot") and not a.ai.get("sleeping"):
                # (no banking seconds while you're out cold or idle: a turn's worth, never a fortnight's)
                a.moves = min(a.moves, max(100, a.speed()))
                continue                          # (on autopilot, you're one of them: succession.py)
            guard = 0
            while a.moves > 0 and a.alive and guard < 4:
                guard += 1
                try:
                    cost = AI.soldier_act(self, a)
                except Exception:     # never let one soldier crash the war
                    cost = 100
                    if os.environ.get("FOW_DEBUG"):
                        raise
                a.moves -= max(25, cost or 100)
            if a.moves > 200:
                a.moves = 200
        for v in list(self.vehicles):
            if v.dead:
                continue
            v.moves += 100
            guard = 0
            while v.moves > 0 and not v.dead and guard < 3:
                guard += 1
                try:
                    cost = AI.vehicle_act(self, v)
                except Exception:
                    cost = 100
                    if os.environ.get("FOW_DEBUG"):
                        raise
                v.moves -= max(25, cost or 100)
        self.vehicles = [v for v in self.vehicles if not (v.dead and v.x < 0)]
        # player tactical overwatch (zero cost when not watching)
        if p is not None and p.alive and p.ai.get("overwatch") is not None:
            from . import overwatch as _OW
            _OW.check(self)
        # physiology & nerves
        officers = [a for a in self.actors if a.rank >= 8 and a.active and not a.downed] if self.turn % 2 == 0 else []
        for a in list(self.actors):
            if a.body.dead:
                continue
            if a.recoil:
                settle_recoil(a)
            a.body.now = self.turn
            ev = () if a.body.at_rest() else a.body.update(rng, self.turn)
            if a.body.dead:
                if a.is_player and "died_of_sepsis" in ev:
                    self.msg("The infection finally stops your heart.", "hurt")
                self.kill(a, a.body.killer)
                continue
            if a.is_player:
                for e in ev:
                    if e == "fainted":
                        self.msg("Your vision tunnels to black...", "hurt")
                    elif e == "woke":
                        self.msg("You come to. Everything hurts.", "hurt")
                    elif e == "shock":
                        self.msg("You slip into shock...", "hurt")
                    elif e == "septic":
                        self.msg("The wound has gone septic. You're burning up.", "hurt")
            if a.suppression > 0:
                decay = 3.0 + m.pos_cover[a.x, a.y] / 25 if a.vehicle is None else 5
                a.suppression = max(0.0, a.suppression - decay * _steady(a))    # (old hands get their heads up sooner)
            base = NATIONS[a.nation]["doctrine"]["morale"]
            if a.morale < base:
                a.morale += 0.05 + self._leadership(a, officers)
            st = a.stamina
            ceiling = 100.0 - 0.6 * a.fatigue
            rest = a.moved_turn < self.turn - 1 or a.vehicle is not None
            if st < ceiling:
                regen = (0.7 + (0.4 if a.stance == 2 else 0.0)) if rest else 0.08
                if a.body.effective_pain() > 60:
                    regen *= 0.5
                if getattr(a.body, "temp", 37.0) > 39.0 or getattr(a.body, "temp", 37.0) < 34.5:
                    regen *= 0.5
                a.stamina = min(ceiling, st + regen)
                if a is p:
                    self._breath_msgs(st, a.stamina)
            elif st > ceiling:
                a.stamina = ceiling
            fat = a.fatigue
            if fat > 0 and a.moved_turn < self.turn - 5:
                a.fatigue = max(0.0, fat - (0.006 if a.stance == 2 and a.suppression < 10 else 0.003))
            # the weather, on everyone (you get the messages)
            if a is not p and (self.turn + a.id) % 30 == 0:
                from . import thermal
                thermal.update(self, a)
        # A barrel cools whether or not anyone is holding it.  (Only the weapon in a man's hands used to: a
        # machine gun slung hot, or dropped, was as hot an hour later.)  The hot ones are few, and listed.
        hot = self.__dict__.get("hot_guns")
        if hot:
            keep, seen = [], set()
            for w in hot:
                if id(w) in seen:
                    continue
                seen.add(id(w))
                w.heat = max(0.0, w.heat - 1.5)
                if w.heat > 0:
                    keep.append(w)
            self.hot_guns = keep
        self.noise *= 0.93
        if self.turn % 2 == 0 and self.domain == "land":
            from .sleep import tick as _sleep_tick
            _sleep_tick(self)
        if self.turn % 3 == 0:
            from . import bonds as _bonds
            _bonds.tick(self)
        if self.turn % 20 == 0 and self.domain == "land":
            from . import consolidate as _lull
            _lull.tick(self)
        if self.turn % 30 == 0:
            from . import manual as _manual
            _manual.check(self)
        if getattr(self, "pow", None) is not None:
            from .pow import march_update
            march_update(self)
        self.command.update(self)
        if self.domain == "land":
            from .intelligence import tick as intelligence_tick
            intelligence_tick(self)
            if self.turn % 30 == 0:
                from .fieldworks import tick as works_tick
                from .doctrine import tick as doctrine_tick
                from .garrison import tick as garrison_tick
                from .politics import tick as politics_tick
                from .camp import tick as camp_tick
                from .service import tick as service_tick
                from .recognition import process as personnel_tick
                works_tick(self)
                doctrine_tick(self)
                garrison_tick(self)
                politics_tick(self)
                camp_tick(self)
                service_tick(self)
                personnel_tick(self)
                from .debrief import tick as debrief_tick
                debrief_tick(self)
        if self.turn % 10 == 4:
            self.duty.update(self)
        if self.turn % 5 == 3 and self.__dict__.get("domain", "land") == "land":
            from . import maintenance as _MT
            _MT.tick(self)
            from .floors import tick as _floors_tick
            _floors_tick(self)
        if self.turn % 10 == 6 and self.__dict__.get("domain", "land") == "land":
            from . import base as _BASE
            from . import naval as _NV
            _BASE.update(self)
            _NV.land_tick(self)
        if self.turn % 30 == 0:
            self._medical_tick()
        if self.turn % 60 == 0 and self.__dict__.get("domain", "land") == "land":
            from .homefront import tick as homefront_tick
            from .sustain import tick as supply_tick
            from .rear_cycle import tick as rear_tick
            from .weather_director import tick as front_tick
            homefront_tick(self)
            supply_tick(self)
            rear_tick(self)
            front_tick(self)
        if self.turn % 30 == 7:
            from .counterintel import tick as security_tick
            security_tick(self)
        if self.turn % 40 == 17:
            self._banter_tick()
        if self.turn % 2 == 0 and self.__dict__.get("domain", "land") == "land":
            from . import social as _SOC
            _SOC.tick(self)                           # the noise of a fight, the life of a quiet hour
        if self.turn % 20 == 9:
            self._execution_tick()
            from . import diary as _diary
            _diary.breadcrumb(self)
        if self.turn % 15 == 11:
            self._mistaken_identity_tick()
        if self.turn % 2 == 1:
            from . import prisoners as _PW
            _PW.pending_surrenders(self)
            if self.turn % 60 == 31:
                _PW.treachery_tick(self)
        aboard = self.__dict__.get("domain") == "aboard"
        if aboard:
            from . import aboard as _AB
            _AB.tick(self)
        if self.turn % 60 == 23 and not aboard:
            from . import threat
            threat.update(self)
        if self.turn % 10 == 3 and self.__dict__.get("mission"):
            from . import scenarios as SC
            SC.update(self)
        if self.turn % 5 == 2 and self.player is not None and self.player.ai.get("disguise"):
            self._disguise_tick()
        if self.turn % 30 == 13 and self.player is not None and self.player.alive:
            self._weather_on_you()
        if self.turn % 60 == 41:
            h = self.__dict__.get("hierarchy")
            if h is None:
                from .hierarchy import Hierarchy
                h = self.hierarchy = Hierarchy()
            h.tick(self)
        if self._banter_replies:
            self._banter_reply()
        # environment and ordnance
        self._tick_explosives()
        self._tick_pending()
        self._tick_shells()
        self.support.update()
        if self.turn % 5 == 2 and not aboard and self.map is not None:
            f = self.support.fires
            f.tick(self)
            f.sync(self)
        if self.__dict__.get("medevac") is not None and self.turn % 2 == 0:
            from .medevac import update as _medevac_update
            _medevac_update(self)
        if self.__dict__.get("agent"):
            from .agents import tick as _agents_tick
            _agents_tick(self)
        if self.turn % 10 == 7 and not aboard and self.map is not None:
            from .rear import tick as _rear_tick
            _rear_tick(self)                      # the traffic on the supply roads
        self._environment()
        if self.terrain_dirty:
            m.refresh()
            self.terrain_dirty = False
            self._dirty_rects = []
        elif self.__dict__.get("_dirty_rects"):
            rects = self._dirty_rects
            self._dirty_rects = []
            if len(rects) > 64:
                m.refresh()
            else:
                for rx0, ry0, rx1, ry1 in rects:
                    m.refresh_rect(rx0, ry0, rx1, ry1)
        if not aboard:
            self._tick_waves()
            if self.__dict__.get("landing") is not None:
                from .landing import tick as _landing_tick
                _landing_tick(self)               # the landing table: boats, the ships' fire, the beach
            if self.turn % 3 == 1 and self.__dict__.get("sallies"):
                self._sally_tick()
            if self.turn % 2 == 0 and getattr(self.strategic, "attacks", None):
                self._front_noise()
        if self.turn % STRATEGIC_TICK == 0:
            self._strategic_tick()
        if self.turn % 30 == 0:
            if not aboard:
                self._battle_check()
            self.update_orders()
        self._weather_tick()
        self._collect_speech()
        self._flush_sound_msgs()
        self.sound_marks = [s for s in self.sound_marks if s.until >= self.turn]
        if p is not None and p.alive and p.vehicle is not None and p.vehicle.dead:
            pass

    def medic_bound(self, a) -> bool:
        """On his way to the aid station, legitimately."""
        return a.ai.get("to_aid") is not None or a.body.bleed_rate() > 0.5

    def _banter_tick(self):
        """Nothing happening: men talk."""
        from .data.banter import BANTER
        from .data.phrases import lang
        if not hasattr(self, "_banter_replies"):
            self._banter_replies = []
        rng = self.rng
        p = self.player
        for sq in self.squads:
            if sq.gone or self.turn - sq.last_contact < 300 or self.turn - sq.rep.get("banter", -9999) < 500:
                continue
            if rng.random() > 0.25:
                continue
            men = [m for m in sq.members if m.active and not m.downed and not m.is_player and m.vehicle is None]
            if len(men) < 2:
                continue
            a = rng.choice(men)
            near = [m for m in men if m is not a and max(abs(m.x - a.x), abs(m.y - a.y)) <= 3]
            if not near:
                continue
            b = rng.choice(near)
            lines = BANTER.get(lang(a.nation)) or BANTER["en"]
            line, reply = rng.choice(lines)
            from . import speechdir
            line, reply = speechdir.banter_pair(self, a, (line, reply))     # (one they haven't had lately)
            a.say(line, self.turn, 4, tone="talk")
            self._banter_replies.append((self.turn + rng.randint(4, 7), b.id, reply))
            sq.rep["banter"] = self.turn
            if p is not None and p.side == sq.side and max(abs(a.x - p.x), abs(a.y - p.y)) <= 8 and \
                    rng.random() < 0.3:
                break               # one conversation at a time near you

    def _banter_reply(self):
        keep = []
        for when, bid, text in self._banter_replies:
            if self.turn < when:
                keep.append((when, bid, text))
                continue
            b = next((o for o in self.actors if o.id == bid), None)
            if b is not None and b.active:
                b.say(text, self.turn, 4, tone="talk")
        self._banter_replies = keep

    def _weather_on_you(self):
        from . import thermal
        p = self.player
        before = thermal.words(p)[0]
        ev = thermal.update(self, p)
        now = thermal.words(p)[0]
        if now != before:
            text = {"Cold": "You're getting cold.", "Shivering hard": "You can't stop shivering. Your hands shake.",
                    "Hypothermic - clumsy, confused": "Your hands won't work and your thoughts come slowly. You need "
                    "warmth, now.", "Freezing to death": "You stop feeling cold. That's very bad.",
                    "Overheating": "Sweat pours off you.", "Heat exhaustion": "Your head pounds; the world swims. "
                    "Water, shade.", "Heatstroke": "You've stopped sweating. You're burning up.",
                    "Comfortable": "You're warm enough again." if "Cold" in before or "Shiver" in before or "Hypo" in before
                    else "You've cooled off."}.get(now)
            if text:
                self.msg(text, "hurt" if now not in ("Comfortable",) else "info")
        if getattr(p.body, "frost", 0) > 60 and self.rng.random() < 0.05:
            self.msg("You can't feel your toes any more.", "hurt")
        for e in ev:
            self.msg("You fold up in the cold..." if e == "collapse_cold" else "You collapse in the heat...", "hurt")

    def _disguise_tick(self):
        """Walking among them in civilian clothes: every look is a risk."""
        p = self.player
        body = p.invent.slots.get("body")
        why = None
        from . import agents as AG
        from . import counterintel as CI
        from .senses import los_clear
        observers = [a for a in self.actors if a.side != p.side and a.active and
                     getattr(a, "z", 0) == getattr(p, "z", 0) and
                     max(abs(a.x - p.x), abs(a.y - p.y)) <= 15 and
                     los_clear(self, a.x, a.y, p.x, p.y)]
        if (body is None or body.tid != "civvies") and not p.ai.get("enemy_uniform"):
            why = "Out of your civilian clothes, you're just an enemy soldier to them."
        elif p.fired_turn >= self.turn - 2 and (p.weapon is None or p.weapon.t.loud > 40 or any(
                a.side != p.side and a.active and max(abs(a.x - p.x), abs(a.y - p.y)) <= 8 and p in a.visible
                for a in observers)):
            why = "The shot gives you away."          # (a Welrod's cough goes unheard - unless someone saw)
        elif p.weapon is not None and p.weapon.t.kind == "gun" and p.weapon.t.cat not in ("pistol",) and \
                not p.ai.get("enemy_uniform"):
            why = f"Someone sees the {p.weapon.t.name} in your hands."
        elif AG.transmitting(self) and any(a.side != p.side and a.active and max(abs(a.x - p.x), abs(a.y - p.y)) <= 6
                                           for a in observers):
            why = "They find you at the set, the headphones on, the key still under your hand."
        near = [a for a in observers if a.vehicle is None
                and not a.ai.get("civilian") and max(abs(a.x - p.x), abs(a.y - p.y)) <= 3]
        if why and not observers:
            why = None if "clothes" not in why else why      # nobody there to see
        from . import identity as ID
        pending = self.__dict__.get("identity_check")
        if why:
            ID.blow_cover(self, why)
            return
        if pending:
            if ID.observer(self, pending) is None:
                self.identity_check = None
            elif self.turn - pending["started"] > 90:
                ID.finish(self, False)
            return
        near = [a for a in near if a.ai.get("cleared_identity_until", -1) < self.turn]
        if near:
            sus = p.ai.get("suspicion", 0) + 6 * len(near) + (8 if p.stance > 0 else 0) + \
                (6 if self.is_night() else 0) + 10 * CI.pressure(self)
            p.ai["suspicion"] = sus
            if sus >= 60:
                ID.begin(self, max(near, key=ID.acuity))
        else:
            p.ai["suspicion"] = max(0, p.ai.get("suspicion", 0) - 3)

    def _mistaken_identity_tick(self):
        """An enemy tank with our men in it, a man in an enemy helmet: at a distance, the shape is all anyone sees."""
        from .combat import vehicle_fire_main
        from .data.items import HELMETS
        from .data.nations import NATIONS
        from .senses import can_detect
        rng = self.rng
        p = self.player
        # captured vehicles nobody has marked
        for v in self.vehicles:
            if not v.ai.get("captured") or v.ai.get("marked") or v.dead or v.ai.get("recognised", -1) > self.turn:
                continue
            for o in self.vehicles:
                if o is v or o.side != v.side or not o.active or o.player_crewed or o.mount is None or o.reload > 0:
                    continue
                d = max(abs(o.x - v.x), abs(o.y - v.y))
                if not (12 <= d <= 45) or not can_detect(self, o, v, d) or rng.random() > 0.05:
                    continue
                if vehicle_fire_main(self, o, v.x, v.y, v, "ap"):
                    self.msg(f"A {o.vt.name} fires on the captured {v.vt.name}! "
                             f"'Cease fire, cease fire - that's one of ours!'", "death" if p.vehicle is v else "radio",
                             (o.x, o.y))
                    v.ai["recognised"] = self.turn + 240
                    break
        # you, in their helmet
        h = p.helmet
        if h is None or not p.alive or p.vehicle is not None or p.state != "ok":
            return
        owner = next((n for n, hid in HELMETS.items() if hid == h.tid), None)
        if owner is None or NATIONS.get(owner, {}).get("side") == p.side:
            return
        if any(hid == h.tid for n, hid in HELMETS.items() if NATIONS.get(n, {}).get("side") == p.side):
            return                        # the Chinese and the Germans both wore Stahlhelme
        if p.ai.get("recognised", -1) > self.turn:
            return
        for o in self.actors:
            if o.side != p.side or o.is_player or not o.active or o.squad is p.squad:
                continue
            d = max(abs(o.x - p.x), abs(o.y - p.y))
            if not (15 <= d <= 45) or o.weapon is None or o.weapon.t.kind != "gun" or o.weapon.loaded <= 0:
                continue
            if not can_detect(self, o, p, d) or rng.random() > 0.03:
                continue
            from .actions import fire
            o.say(self.shout(o, "contact"), self.turn, 3)
            fire(self, o, p.x, p.y, p)
            self.msg(f"Your own side is shooting at you - it's the {h.t.name}! Someone yells 'Hold fire!'", "death")
            p.ai["recognised"] = self.turn + 300
            break

    def _execution_tick(self):
        """Some armies, some fronts, some units: prisoners don't reach the rear."""
        from .duty import EXECUTES
        rng = self.rng
        for a in self.actors:
            if a.state != "surrendered" or not a.alive or a.is_player or a.ai.get("camp_prisoner"):
                continue                              # (what happens behind the wire is the camp's own business)
            cap_side = other_side(a.side)
            guards = [o for o in self.actors if o.side == cap_side and o.active and not o.is_player and
                      o.weapon is not None and o.weapon.t.kind == "gun" and o.weapon.loaded > 0 and
                      max(abs(o.x - a.x), abs(o.y - a.y)) <= 4]
            if not guards:
                continue
            g = guards[0]
            rate = EXECUTES.get((g.nation, a.nation), EXECUTES.get((g.nation, "*"), 0.0))
            from .data.special import SPECIAL
            if "executes" in SPECIAL.get(g.__dict__.get("unit_type"), {}).get("flags", ()):
                rate = min(0.9, rate + 0.3)
            if "no_quarter" in self.theatre.get("special", ()):
                rate = max(rate, 0.3)
            rate *= 1 + 0.5 * self.no_quarter.get(cap_side, 0)          # it spreads
            if rng.random() > rate * 0.15:
                continue
            from .actions import fire
            if self.can_see(a.x, a.y):
                self.msg(f"{cap(self.name_of(g))} raises {g.his} rifle at {self.name_of(a)}, who is on {a.his} knees.",
                         "death")
            fire(self, g, a.x, a.y, a)
            if not a.alive or a.body.downed():
                self.no_quarter[a.side] += 1     # word gets round: they'll fight to the end now

    def _medical_tick(self):
        """Operations finish, wounds mend, the walking wounded go back for treatment."""
        from . import medical as MED
        by_id = {a.id: a for a in self.actors}
        for a in list(self.actors):
            if not a.alive:
                continue
            job = a.ai.get("surgery")
            if job is not None:
                sg = by_id.get(job["by"])
                if self.turn >= job["end"]:
                    MED.finish_surgery(self, sg, a)
                elif sg is None or not sg.alive or not sg.active or sg.z != a.z or max(abs(sg.x - a.x), abs(sg.y - a.y)) > 1:
                    MED.finish_surgery(self, None, a)       # the surgeon's gone: someone closes up
                    if sg is not None and sg.is_player:
                        self.msg(f"You leave the table half-done. An orderly closes {a.him} up as best he can.", "warn")
                continue
            MED.recover(self, a, 30)
            if (a.is_player and not self.__dict__.get("autopilot")) or a.role in ("surgeon",) or \
                    a.ai.get("to_aid") is not None or a.vehicle is not None or \
                    a.ai.get("aid_wait", 0) > self.turn:      # (he tried: there was no way back - jobs.py)
                continue
            if MED.should_evacuate(a.body) and not a.downed and a.body.bleed_rate() < 0.3 and \
                    MED.nearest_aid(self, a) is not None:
                sq = a.squad
                if sq is None or self.turn - sq.last_contact > 40:
                    a.ai["to_aid"] = self.turn
                    if a.is_player:
                        self.msg("You're no use to anyone like this. You turn and make for the aid station.",
                                 "info")
                    elif self.rng.random() < 0.3 and sq is not None and sq.leader is not None and sq.leader.active:
                        sq.leader.say("Get yourself back to the aid station." if translate.in_english(sq.leader)
                                      else "", self.turn, tone="talk")

    def _leadership(self, a, officers) -> float:
        """Men steady faster with their leader beside them - and an officer in sight."""
        if self.turn % 2:
            return 0.0
        bonus = 0.0
        sq = a.squad
        if sq is not None:
            ld = sq.leader
            if ld is not None and ld is not a and ld.active and max(abs(ld.x - a.x), abs(ld.y - a.y)) <= 6:
                bonus += (0.03 + 0.01 * ld.rank) * (0.4 + _skill_level(ld, "leadership") * 0.12)   # a leader worth the name
        for o in officers:
            if o is not a and o.side == a.side and max(abs(o.x - a.x), abs(o.y - a.y)) <= 10:
                bonus += 0.05
                break
        return bonus

    def _breath_msgs(self, before, after):
        p = self.player
        if after < 20 and not p.ai.get("winded_msg"):
            p.ai["winded_msg"] = True
            self.msg("Your lungs are burning. You need a breather.", "warn")
        elif after >= 60:
            p.ai["winded_msg"] = False
        from .pace import fatigue_word
        fw, _ = fatigue_word(p)
        if fw != p.ai.get("fatigue_word"):
            if fw and (p.ai.get("fatigue_word") is None or fw != "Tired"):
                self.msg({"Tired": "You're tiring. Your legs are heavy.",
                          "Exhausted": "You're exhausted. You need real rest - hours of it.",
                          "Dead on your feet": "You're dead on your feet. You can barely lift your rifle."}[fw], "warn")
            p.ai["fatigue_word"] = fw

    # ================================================================== save/load
    def _save_path(self) -> str:
        from . import runs
        if self.run_id:
            return runs.slot_path(self.run_id)
        return os.path.join(SAVE_DIR, "save.pkl")

    def save(self, path=None):
        import gzip
        from . import runs
        os.makedirs(SAVE_DIR, exist_ok=True)
        path = path or self._save_path()
        if not self.run_id:
            self.setup["quick_default"] = True
        tmp = path + ".tmp"
        self.save_version = SAVE_VERSION
        lvl = int((self.__dict__.get("_prefs") or {}).get("save_compression", 1) or 0)
        with open(tmp, "wb") as raw:
            # (a long campaign pickles to 150 MB: compression trades that for a pause)
            with gzip.GzipFile(filename="", fileobj=raw, mode="wb", compresslevel=max(0, min(9, lvl))) as f:
                pickle.dump(self, f, protocol=pickle.HIGHEST_PROTOCOL)
            # the gzip trailer (the checksum and the length) is written as it closes: only now is the whole
            # save in the file, and only now is it worth forcing to the disk
            raw.flush()
            os.fsync(raw.fileno())
        if os.path.exists(path) and not self.ironman:
            try:
                os.replace(path, path + ".bak")              # (a broken new save can never be the only copy)
            except OSError:
                pass
        os.replace(tmp, path)
        if self.ironman and os.path.exists(path + ".bak"):
            try:
                os.remove(path + ".bak")                     # (ironman: one rolling copy, atomically replaced)
            except OSError:
                pass
        if self.run_id:
            try:
                runs.note(self.run_id, self)
            except Exception:
                pass
        return path

    def save_as(self, name: str) -> str:
        """A new named save of this run, at a new slot."""
        from . import runs
        old = self.run_id
        self.run_id = runs.new_id()
        self.setup["run_id"] = self.run_id
        try:
            path = self.save()
            runs.note(self.run_id, self, name=(name or "a copy")[:30], copied_from=old)
            return path
        except Exception:
            self.run_id = old
            self.setup["run_id"] = old
            raise

    def _migrate_save(self):
        """Bring an older save of this world forward: missing systems get their empty state."""
        self.__dict__.pop("_play", None)
        self.__dict__.pop("_prefs", None)
        ver = self.__dict__.get("save_version", 1)
        for name, default in (("renown", None), ("manual", []), ("opponents", {}), ("consolidate", {}),
                              ("diary", []), ("trade", {}), ("ironman", False), ("run_id", None),
                              ("run_code", None), ("difficulty", {}), ("soldier_at_z", {}), ("_dirty_rects", [])):
            if name not in self.__dict__:
                self.__dict__[name] = default() if callable(default) else (dict(default) if isinstance(default, dict) else list(default) if isinstance(default, list) else default)
        if not hasattr(self, "save_version"):
            self.save_version = ver
        if "hot_guns" not in self.__dict__:
            # (a save from before the list of cooling barrels: found once, in everyone's hands and packs)
            land = self.__dict__.get("landscape")
            everyone = {id(a): a for a in self.actors}
            if land is not None:
                everyone.update((id(a), a) for a in land.actors.values())
            self.hot_guns = [i for a in everyone.values() for i in a.inv if getattr(i, "heat", 0) > 0]
        # (versions before WORLD_SAVE never get here: `load` turns them away, their ground being another world's)
        self.save_version = SAVE_VERSION

    @staticmethod
    def load(path=None):
        import gzip
        if path is None:
            from . import runs
            rid = runs.latest_alive()
            if rid:
                path = runs.slot_path(rid)
        path = path or os.path.join(SAVE_DIR, "save.pkl")
        try:
            with gzip.open(path, "rb") as f:
                g = pickle.load(f)
            if not isinstance(g, Game):
                raise pickle.UnpicklingError("not a saved game")
        except Exception:
            # (A damaged save fails in whatever way the damage happens to read: a short stream, a bad checksum,
            # a pickle that asks for a class that isn't there, an index off the end of a memo.  Any of them
            # means the same thing - this copy is no good, try the one behind it.)
            bak = path + ".bak"
            if not os.path.exists(bak):
                raise
            with gzip.open(bak, "rb") as f:
                g = pickle.load(f)
            try:
                import shutil
                shutil.copy2(bak, path)
            except OSError:
                pass
            g.__dict__["_recovered"] = True
        if g.__dict__.get("save_version", 1) < WORLD_SAVE:
            # (its ground was made a square at a time, and every place in it is where that ground put it)
            raise RetiredSave("This campaign was fought on the old map, made a square at a time. The country has "
                              "been redrawn as one ground since, and a war on the old one cannot be carried over. "
                              "The save is left as it was; start a new campaign.")
        g._migrate_save()
        g._arr_turn, g._arr, g._enemy_arr = -1, None, {}
        g.__dict__.pop('_vis_mat',None)
        g._reset_counters()
        # rebuild stacked-actor overflow so stacked soldiers are never ghosted when the top man moves
        stk = g._stacked_map()
        for a in g.actors:
            if not a.alive or a.vehicle is not None or a.ai.get("carried_by") is not None:
                continue
            az = getattr(a, "z", 0)
            top = g.actor_at(a.x, a.y, az)
            if top is None:
                g.set_actor_at(a)
            elif top is not a:
                lst = stk.setdefault((a.x, a.y, az), [])
                if a not in lst:
                    lst.append(a)
        if not hasattr(g, "noise"):
            g.noise = 0.0
        if not hasattr(g, "pow"):
            g.pow = None
        if not hasattr(g, "_banter_replies"):
            g._banter_replies = []
        if not hasattr(g, "duty"):
            from .duty import Duty
            g.duty = Duty()
            g.renegade = False
            g.no_quarter = Counter()
        if not hasattr(g, "command"):
            for sq in g.squads:
                for k, v in dict(formation=None, gone=False, short="", callsign="", leader_grade=3,
                                 next_report=0, rep={}).items():
                    if not hasattr(sq, k):
                        setattr(sq, k, v)
            g.command = CommandState()
            g.command.organise(g)
        for a in g.actors:
            if not hasattr(a, "recoil"):                 # (a slot, not a __dict__ entry)
                a.recoil = 0.0
        if "domain" not in g.__dict__:
            g.domain, g.skysea = "land", None
        ss_ = g.__dict__.get("skysea") or (g.__dict__.get("ship_ashore") or {}).get("skysea")
        g_ss = g.__dict__.get("skysea")
        if g_ss is not None and g.__dict__.get("domain") == "aboard" and \
                g_ss.station in ("bridge", "captain", "plot"):
            g_ss.station = "deck"                # (saved at the plot: back on deck, the captain has her)
        if ss_ is not None:
            from .skysea import Plane, Ship
            Plane._next = max([pl.id for pl in ss_.planes] + [0]) + 1
            Ship._next = max([sh.id for sh in ss_.ships] + [0]) + 1
        if "ops" not in g.__dict__:
            from .operations import Operations
            g.ops = Operations()
        if "mission" not in g.__dict__:
            g.mission = None
            g.setup = {}
            g.scenario = "front"
        if "hierarchy" not in g.__dict__:
            from .hierarchy import Hierarchy
            g.hierarchy = Hierarchy()
        from .conduct import migrate
        migrate(g)
        landscape = g.__dict__.get('landscape')
        if landscape is not None:
            landscape.repair_records(g)
        mission = g.__dict__.get('mission')
        if mission and mission.get('stage') in ('plant', 'destroy'):
            from . import demolition
            plan = demolition.prepare(g, mission)
            if plan and plan['need']:
                mission['text'] = demolition.instruction(plan) + (
                    ' Then return to the rally post.' if mission['kind'] == 'raid' else
                    ' Then break contact and get 120 metres clear of the target.')
        return g

    def _reset_counters(self):
        import itertools
        from . import entities
        top = 1
        for a in self.actors:
            top = max(top, a.id)
            for it in a.inv:
                top = max(top, getattr(it, "iid", 0))
        for v in self.vehicles:
            top = max(top, v.id)
        if self.map is not None:
            for pile in getattr(self.map, "items", {}).values():
                for it in pile:
                    top = max(top, getattr(it, "iid", 0))
        land = self.__dict__.get("landscape")
        sq_top = max([sq.id for sq in self.squads] + [0])
        if land is not None:
            for a in getattr(land, "actors", {}).values():
                top = max(top, a.id)
                for it in getattr(a, "inv", ()):
                    top = max(top, getattr(it, "iid", 0))
            for v in getattr(land, "vehicles", {}).values():
                top = max(top, v.id)
            for sq in getattr(land, "squads", {}).values():
                sq_top = max(sq_top, sq.id)
        # the other decks of a ship (and the ship you're ashore from) have men and kit of their own
        abd = self.__dict__.get("aboard") or (self.__dict__.get("ship_ashore") or {}).get("aboard") or {}
        for d in (abd.get("decks") or {}).values():
            for a in getattr(d, "actors", None) or []:
                top = max(top, a.id)
            for v in getattr(d, "vehicles", None) or []:
                top = max(top, v.id)
        saved = self.__dict__.get("_counters") or {}
        entities._ids = itertools.count(max(top + 1, saved.get("ids", 0)))
        Squad._next = max(sq_top, saved.get("squad", 0) - 1) + 1

    @staticmethod
    def delete_save(path=None):
        path = path or os.path.join(SAVE_DIR, "save.pkl")
        try:
            os.remove(path)
        except OSError:
            pass
