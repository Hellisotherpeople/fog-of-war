"""Items, soldiers and vehicles."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .ai import Squad
    from .body import Body
    from .data.defs import GunMount
    from .inventory import Inventory
    from .physique import Physique

import itertools

from .body import Body
from .constants import BASE_SPEED, SIDE_COLOR
from .data.items import ITEMS
from .data.nations import NATIONS, rank_name
from .data.roles import ROLES
from .data.vehicles import MOUNTS, VEHICLES
from . import speechdir as _SD
from . import translate

_ids = itertools.count(1)
_MISS = object()

# where an item can be carried, and how long it takes to get it out (moves)
LOCATIONS = ("hands", "sling", "belt", "pockets", "pack", "worn", "carried")
from .inventory import ACCESS as ACCESS_COST, _VER as INV_VERSION  # noqa: E402,F401  (actions imports it from here)
LOC_NAME = {"hands": "in your hands", "primary": "slung", "secondary": "on your back", "holster": "in the holster",
            "melee": "on your belt", "rig": "in your webbing", "pockets": "in your pockets", "pack": "in your pack",
            "head": "worn", "body": "worn", "carried": "in your hands", "ground": "on the ground"}


class Item:
    __slots__ = ("tid", "count", "loaded", "jammed", "heat", "uses", "mode", "data", "where",
                 "iid", "known_rounds", "grid", "gpos", "rot", "mag_item", "t")
    data: dict[str, Any] | None

    def __init__(self, tid: str, count: int = 1, full: bool = True):
        self.iid = next(_ids)
        self.tid = tid
        t = self.t = ITEMS[tid]
        self.count = count
        self.loaded = 0
        self.mag_item = None
        self.grid = None
        self.gpos = None
        self.rot = False
        if t.kind == "gun":
            if t.cat == "at_disposable":
                self.loaded = 1
            elif t.get("magtype"):
                # magazine-fed: a full magazine is seated
                m = Item(t.magtype, full=full)
                self.mag_item = m
                self.loaded = m.loaded
            else:
                self.loaded = t.mag if full else 0
        elif t.kind in ("mag", "clip"):
            self.loaded = t.mag if full else 0
        self.jammed = False
        self.heat = 0.0
        self.uses = t.uses
        self.mode = len(t.modes) - 1 if t.kind == "gun" else 0
        self.data = None
        self.where = "ground"
        self.known_rounds = True

    def __getstate__(self):
        return {k: getattr(self, k) for k in self.__slots__ if k != "t"}

    def __setstate__(self, st):
        for k, v in st.items():
            setattr(self, k, v)
        self.t = ITEMS[self.tid]

    def dims(self, rot=None):
        from .inventory import item_size
        w, h = item_size(self.t)
        if rot is None:
            rot = self.rot
        return (h, w) if rot else (w, h)

    @property
    def weight(self) -> float:
        t = self.t
        if t.kind == "ammo":
            return t.weight * self.count
        if t.kind == "mag":
            return t.weight + self.loaded * t.get("round_weight", 0.02)
        if t.kind == "clip":
            return self.count * (t.weight + t.mag * t.get("round_weight", 0.02))
        if t.kind == "container" and self.data and self.data.get("grids"):
            return t.weight + sum(i.weight for g in self.data["grids"] for i in g.items)
        if t.kind == "corpse":
            return t.weight
        return t.weight * self.count

    @property
    def volume(self) -> float:
        w, h = self.dims(False)
        return w * h * 0.5

    @property
    def name(self) -> str:
        name = self._base_name
        if self.t.kind != "corpse" and self.condition < .999:
            label = "broken" if not self.functional else "badly damaged" if self.condition < .35 else \
                    "damaged" if self.condition < .7 else "worn"
            return f"{name} ({label})"
        return name

    @property
    def condition(self) -> float:
        return max(0., min(1., (self.data or {}).get("condition", 1.)))

    @condition.setter
    def condition(self, value):
        if self.data is None:
            self.data = {}
        old = self.data.get("condition", 1.)
        new = max(0., min(1., float(value)))
        self.data["condition"] = new
        if new != old:
            g = getattr(self, "grid", None)
            if g is not None:
                g._ver = getattr(g, "_ver", 0) + 1
            if (old > 0) != (new > 0) or self.t.get("grids"):
                INV_VERSION[0] += 1              # (functional flip or container capacity change)

    @property
    def functional(self) -> bool:
        # Clamping a positive value to 1 cannot change this predicate. Avoid
        # repeated min/max/property calls in every radio and equipment check.
        return (self.data or {}).get('condition', 1.) > 0

    @property
    def _base_name(self) -> str:
        t = self.t
        if t.kind == "corpse" and self.data:
            return f"corpse of {self.data.get('name', 'a soldier')}"
        if t.kind == "ammo":
            return f"{self.count} x {t.name}"
        if t.kind == "mag":
            return t.name
        if t.kind == "clip" and self.count > 1:
            return f"{self.count} x {t.name}"
        if self.count > 1:
            return f"{self.count} x {t.name}"
        if t.kind == "tool" and t.uses > 1 and self.uses < t.uses:
            return f"{t.name} ({self.uses} left)"
        return t.name

    def short(self) -> str:
        return self.t.get("short") or self.t.name

    @property
    def mode_name(self) -> str:
        t = self.t
        if t.kind != "gun":
            return ""
        return t.modes[self.mode % len(t.modes)]

    def rounds_text(self) -> str:
        """What you know about the rounds in a magazine (Tarkov-style: you have to check)."""
        t = self.t
        if t.kind not in ("mag", "gun"):
            return ""
        cap = t.mag
        if self.known_rounds:
            return f"{self.loaded}/{cap}"
        r = self.loaded / max(1, cap)
        if self.loaded == 0:
            return "empty"
        return "full" if r > 0.85 else "most" if r > 0.55 else "about half" if r > 0.3 else "low"

    def ammo_estimate(self) -> str:
        """Diegetic magazine state."""
        t = self.t
        if t.kind != "gun":
            return ""
        if not self.functional:
            return "BROKEN"
        if t.cat in ("at_disposable",):
            return "ready" if self.loaded else "spent"
        if t.cat == "mortar":
            return ""
        if self.jammed:
            return "JAMMED"
        if t.get("magtype") and self.mag_item is None:
            return "no magazine"
        if t.mag <= 1:
            return "loaded" if self.loaded else "empty"
        if self.known_rounds:
            return f"{self.loaded}/{t.mag}"
        r = self.loaded / t.mag
        if self.loaded == 0:
            return "empty"
        if r > 0.85:
            return "full"
        if r > 0.55:
            return "most"
        if r > 0.3:
            return "about half"
        if r > 0.12:
            return "low"
        return "nearly empty"


def lose_count(it):
    """Somebody else's magazine or gun (off the ground, off the dead): you don't know what's in it until you
    check (c in the kit screen, r on a full gun)."""
    t = it.t
    if t.kind in ("gun", "mag") and (t.mag or 0) > 1:
        it.known_rounds = False
        if t.kind == "gun" and it.mag_item is not None:
            it.mag_item.known_rounds = False


def visible_body_items(body, distance=0):
    """Worn/slung kit and obvious webbing; closed bags and pockets require a search."""
    data = body.data or {}
    inv = data.get("inv")
    if inv is None or distance > 24:
        return []
    out = [(it, slot) for slot, it in inv.slots.items() if it is not None]
    if inv.hands is not None:
        out.append((inv.hands, "carried"))
    if distance <= 8:
        for grid, loc in inv.grids():
            if loc == "rig" or data.get("searched"):
                out.extend((it, loc) for it in grid.items)
    return out


def things_at(m, x, y) -> list:
    """Everything lying at (x, y): loose on the ground, and on the dead there (in their kit).
    [(item, holder)]: holder None for the ground, else the dead man's Inventory."""
    out = []
    for it in m.items_at(x, y):
        if it.t.kind == "corpse":
            inv = (it.data or {}).get("inv")
            if inv is not None:
                out += [(i, inv) for i in inv.items()]
        else:
            out.append((it, None))
    return out


def take_thing(m, x, y, it, holder):
    if holder is None:
        m.remove_item(x, y, it)
    else:
        holder.remove(it)


def return_thing(m, x, y, it, holder):
    """Back where it came from (or beside the body, if his kit won't take it back)."""
    if holder is None or holder.add(it) is None:
        m.add_item(x, y, it)
        it.where = "ground"


def make_corpse(actor) -> Item:
    c = Item("corpse")
    c.data = dict(name=actor.full_name, nation=actor.nation, side=actor.side,
                  cause=actor.body.cause, role=actor.role, id=actor.id, inv=actor.invent, female=actor.female)
    return c


class Actor:
    """A soldier."""
    __slots__ = ("__dict__", "id", "nation", "side", "role", "rank", "name", "x", "y", "stance", "z",
                 "body", "invent", "weapon", "skill", "bravery", "morale", "suppression", "moves", "squad",
                 "vehicle", "is_player", "state", "kills", "xp", "aim_target", "aim_turns", "recoil",
                 "moved_turn", "fired_turn", "entangled", "carrying", "ai", "deployed", "hit_turn",
                 "dig_progress", "fatigue", "stamina", "face", "downed_state", "stats")
    _stream_dormant = False
    peek: tuple[int, int] | None = None
    # Explicit slot & dynamic field types
    body: Body
    invent: Inventory
    weapon: Item | None
    squad: Squad | None
    vehicle: Vehicle | None
    carrying: Actor | None
    skills: dict[str, float]
    exp: dict[str, Any]
    gift: dict[str, Any]
    service: str
    physique: Physique
    unit_type: str | None
    _killed: bool
    spoken: tuple[Any, ...] | None

    def __getstate__(self):
        st = self.__dict__.copy()
        for k in self.__slots__:
            if k != "__dict__" and hasattr(self, k):
                st[k] = getattr(self, k)
        return st

    def __setstate__(self, st):
        for k in self.__slots__:
            if k != "__dict__" and k in st:
                setattr(self, k, st.pop(k))
        self.__dict__.update(st)
        if not hasattr(self, "z"):
            self.z = 0                      # (a save from before the storeys: everyone was on the ground)

    def __init__(self, nation: str, role: str, rank: int, name: str, x: int = 0, y: int = 0):
        self.id = next(_ids)
        self.nation = nation
        self.side = NATIONS[nation]["side"]
        self.role = role
        self.rank = rank
        self.name = name
        self.x = x
        self.y = y
        self.stance = 0                 # 0 standing, 1 crouching, 2 prone
        self.z = 0                      # the floor he's on: 1, 2... upstairs (a tower), -1 in a cellar
        self.body = Body()
        from .inventory import Inventory
        self.invent = Inventory()
        self.weapon: Item | None = None
        self.skill = 5.0
        self.bravery = 50.0
        self.morale = 60.0
        self.suppression = 0.0
        self.moves = 0
        self.squad = None
        self.vehicle = None
        self.is_player = False
        self.state = "ok"               # ok, surrendered, fled, captured
        self.kills = 0
        self.xp = 0
        self.aim_target = None
        self.aim_turns = 0              # aim level on aim_target (0 snap .. 4 dead steady)
        self.recoil = 0.0               # degrees of muzzle still coming down from the last shots
        self.moved_turn = -99
        self.fired_turn = -99
        self.hit_turn = -99
        self.deployed = False
        self.entangled = 0
        self.shout = None               # (text, until_turn)
        self.traits: set[str] = set()
        self.ai: dict = {}
        self.known: dict = {}           # enemy id -> (x, y, turn, kind)
        self.visible: list = []         # cached visible enemies
        self.vis_turn = -99
        self.unit = ""
        self.dig_progress = 0
        self.last_sound = None
        self.carrying = None            # wounded comrade being dragged
        self.stats = dict(shots=0, hits=0, distance=0, grenades=0, bandaged=0)
        self.orders_text = ""
        self.female = False             # (set where a person is made - women.py - never read off the name)
        self.stamina = 100.0            # breath: spent moving (crawling, heavy loads), regained at rest
        self.fatigue = 0.0              # the long account: hours of exertion; caps breath until you rest
        self.pace = "walk"              # walk / run / sprint (the player's choice; the AI picks its own)

    # ------------------------------------------------------------ he or she (for the text that speaks of one person)
    @property
    def he(self) -> str:
        return "she" if self.female else "he"

    @property
    def He(self) -> str:
        return "She" if self.female else "He"

    @property
    def his(self) -> str:
        return "her" if self.female else "his"

    @property
    def His(self) -> str:
        return "Her" if self.female else "His"

    @property
    def him(self) -> str:
        return "her" if self.female else "him"

    @property
    def himself(self) -> str:
        return "herself" if self.female else "himself"

    @property
    def man(self) -> str:
        return "woman" if self.female else "man"

    @property
    def physique(self) -> dict:
        """Height, weight and strength (physique.py): drawn the first time it's asked, then kept."""
        ph = self.__dict__.get("physique")
        if ph is None:
            from .physique import draw
            ph = self.__dict__["physique"] = draw(self)
        return ph

    @physique.setter
    def physique(self, ph):
        self.__dict__["physique"] = ph

    @property
    def command_grade(self):
        from .data.rank_profiles import current
        r = current(self)
        return r.command_grade if r else self.rank

    # ------------------------------------------------------------ naming
    @property
    def rank_short(self) -> str:
        from .data.rank_profiles import current
        r = current(self)
        return r.short if r else rank_name(self.nation, self.rank, True, self.__dict__.get("service", "army"))

    @property
    def rank_full(self) -> str:
        from .data.rank_profiles import current
        r = current(self)
        return r.title if r else rank_name(self.nation, self.rank, False, self.__dict__.get("service", "army"))

    @property
    def full_name(self) -> str:
        if self.ai.get("civilian") or self.ai.get("auxiliary"):
            return self.name
        return f"{self.rank_short} {self.name}"

    @property
    def role_name(self) -> str:
        return self.ai.get("title") or ROLES.get(self.role, {}).get("name", self.role)

    @property
    def last_name(self) -> str:
        return self.name.split()[-1]

    def describe_short(self) -> str:
        return f"{NATIONS[self.nation]['adj']} {self.role_name.lower()}"

    # ------------------------------------------------------------ state
    @property
    def alive(self) -> bool:
        return not self.body.dead

    @property
    def active(self) -> bool:
        """Alive, conscious, not surrendered - can act."""
        b = self.body                                 # (body.alive and body.conscious, without the calls:
        return not self._stream_dormant and not b.dead and b.unconscious <= 0 and self.state == "ok"    # this is asked millions of times)

    @property
    def downed(self) -> bool:
        b = self.body
        if b.dead or b.unconscious > 0 or b.blood < 3400 or b.shock >= 100 or b.pain - b.morphine >= 120:
            return True
        hp = b.hp
        return hp["l_leg"] <= 0 or hp["r_leg"] <= 0

    @property
    def pos(self):
        return (self.x, self.y)

    @property
    def color(self):
        if self.ai.get("civilian"):
            return (220, 200, 155)
        return SIDE_COLOR[self.side]

    # ------------------------------------------------------------ inventory
    @property
    def inv(self) -> list:
        return self.invent.items()

    @property
    def helmet(self):
        return self.invent.slots["head"]

    @helmet.setter
    def helmet(self, item):
        self.invent.slots["head"] = item
        if item is not None:
            item.where = "head"

    def loc(self, item) -> str:
        return self.invent.location(item)

    def access_cost(self, item) -> int:
        from .inventory import ACCESS
        return ACCESS.get(self.loc(item), 100)

    def carried_weight(self) -> float:
        return self.invent.weight()

    def add_item(self, item: Item, where: str | None = None) -> Item | None:
        loc = self.invent.add(item, prefer=where)
        if loc is None:
            return None
        if loc != "merged":
            item.where = loc
        return item

    def remove_item(self, item: Item, count: int | None = None) -> Item:
        if count is not None and count < item.count:
            item.count -= count
            new = Item(item.tid, count)
            new.loaded = item.loaded
            new.known_rounds = item.known_rounds
            new.uses = item.uses
            item.uses = item.t.uses  # the remaining unopened packets are full
            from copy import deepcopy
            new.data = deepcopy(item.data)
            return new
        self.invent.remove(item)
        if self.weapon is item:
            self.weapon = None
        item.where = "ground"
        return item

    def consume_use(self, item: Item) -> bool:
        """Use one dose, opening the next packet only when this one is exhausted."""
        if item.uses <= 0 or not self.invent.contains(item):
            return False
        item.uses -= 1
        if item.uses <= 0:
            if item.count > 1:
                item.count -= 1
                item.uses = item.t.uses
            else:
                self.remove_item(item)
        return True

    def find(self, pred) -> Item | None:
        for i in self.inv:
            if pred(i):
                return i
        return None

    def ammo_for(self, gun: Item | None) -> Item | None:
        from .ammo import best_source
        return best_source(self, gun)

    def ammo_count(self, gun: Item | None) -> int:
        from .ammo import spare_rounds
        return spare_rounds(self, gun)

    def grenades(self, kinds=None) -> list[Item]:
        return [i for i in self.inv if i.functional and i.t.kind == "grenade" and (kinds is None or i.t.gtype in kinds)
                and not (i.data and i.data.get("dud"))]

    def has_tool(self, tool: str) -> Item | None:
        """The first such tool carried, in reach order - without building the whole kit list each time."""
        inv = self.invent
        sig = (inv._sig(), INV_VERSION[0])
        cache = inv.__dict__.get("_tool_cache")
        if cache is not None and cache[0] == sig:
            hit = cache[1].get(tool, _MISS)
            if hit is not _MISS and (hit is None or hit.functional):
                return hit
        else:
            cache = (sig, {})
            inv.__dict__["_tool_cache"] = cache
        shovel = tool == "shovel"
        found = None
        for i in inv.slots.values():
            if i is not None and (i.t.tool == tool or (shovel and i.tid == "shovel")) and i.functional:
                found = i
                break
        if found is None:
            for g, _loc in inv.grids():
                for i in g.items:
                    if (i.t.tool == tool or (shovel and i.tid == "shovel")) and i.functional:
                        found = i
                        break
                if found is not None:
                    break
        if found is None and inv.hands is not None and \
                (inv.hands.t.tool == tool or (shovel and inv.hands.tid == "shovel")) and inv.hands.functional:
            found = inv.hands
        cache[1][tool] = found
        return found

    def wield(self, item: Item | None) -> bool:
        """Take an item into your hands.  It lives in a weapon slot (or your hands)."""
        self.deployed = False
        self.aim_turns = 0
        if item is None:
            self.weapon = None
            return True
        inv = self.invent
        loc = inv.location(item)
        if loc in ("primary", "secondary", "holster", "melee", "carried"):
            self.weapon = item
            return True
        if loc != "ground":
            inv.remove(item)
        slot = inv.best_slot(item)
        if slot in ("primary", "secondary", "holster", "melee"):
            inv.slots[slot] = item
            item.where = slot
        elif inv.hands is None:
            inv.hands = item
            item.where = "carried"
        else:
            # hands full: put what's there away first
            old = inv.hands
            inv.hands = None
            if inv.add(old) is None:
                inv.hands = old
                if loc != "ground":
                    inv.add(item)
                return False
            inv.hands = item
            item.where = "carried"
        self.weapon = item
        return True

    def medical(self, med: str) -> Item | None:
        best = None
        for i in self.inv:
            if i.functional and i.t.kind == "medical" and (i.t.med == med or (med == "bandage" and i.t.med == "kit")):
                if best is None or (best.t.med == "kit" and i.t.med != "kit"):
                    best = i
        return best

    # ------------------------------------------------------------ physical
    def encumbrance(self, turn: int | None = None) -> float:
        w = self.carried_weight() if turn is None else self.weight_now(turn)
        cap = self.physique["carry"]                  # (26 kg for an average man: his legs, his frame)
        if w <= cap:
            return 1.0
        return max(0.35, 1.0 - (w - cap) * 0.02)

    def speed(self, turn: int | None = None) -> int:
        b0 = self.body
        bd = b0.__dict__
        key = None
        if turn is not None:
            ws = b0.wounds
            wkey = tuple((w.part, w.fracture, b0.splinted_at(w.part)) for w in ws) if ws else ()
            st_k = self.stamina if self.stamina < 30.0 else 30.0
            ft_k = self.fatigue if self.fatigue > 60.0 else 60.0
            t0 = bd.get("temp")
            t_k = 0 if (t0 is None or 34.5 <= t0 <= 39.5) else (2 if t0 < 33.0 else 1 if t0 < 34.5 else 3)
            pm = b0.pain - b0.morphine
            pm_k = pm if pm > 40.0 else 0.0
            bl_k = b0.blood if b0.blood < 4000.0 else 4000.0
            sh = bd.get("shock", 0.0)
            sh_k = sh if sh > 60.0 else 0.0
            key = (turn // 10, st_k, ft_k, b0.hp["l_leg"], b0.hp["r_leg"], pm_k, bl_k, sh_k, wkey, t_k,
                   bool(self.ai.get("splinted")))
            c = self.__dict__.get("_spd")
            if c is not None and c[0] == key:
                return c[1]
        breath = 0.6 + 0.4 * min(1.0, self.stamina / 30.0)
        cold = 1.0
        t = self.body.__dict__.get("temp")
        if t is not None:                             # (the heat and the cold, inline: this is the hot path)
            if t < 34.5:
                cold -= 0.15
            if t < 33.0:
                cold -= 0.2
            if t > 39.5:
                cold -= 0.15
        tired = 1.0 - max(0.0, self.fatigue - 60) / 200.0
        b = self.body
        injury = 1.0
        for leg in ("l_leg", "r_leg"):
            injury -= (1 - b.hp[leg] / b.max[leg]) * 0.25
        injury -= max(0.0, b.pain - b.morphine - 40) / 300
        if b.blood < 4000:
            injury -= (4000 - b.blood) / 4000
        for w in b.wounds:                            # (the rest of body.speed_mult: the panel shows that figure)
            if w.fracture and not b.splinted_at(w.part):
                injury -= 0.2 if w.part in ("l_leg", "r_leg") else 0.08
        injury -= max(0.0, b.__dict__.get("shock", 0.0) - 60) / 300
        injury = max(0.2, injury)
        if self.ai.get("splinted") and injury < 1:
            injury = min(1., injury * 1.12)
        out = int(BASE_SPEED * injury * self.encumbrance(turn) * breath * cold * tired)
        if key is not None:
            self.__dict__["_spd"] = (key, out)
        return out

    def weight_now(self, turn: int) -> float:
        """Carried weight, recomputed every few seconds (it doesn't change often)."""
        c = self.ai.get("_wt")
        if c is not None and c[0] == turn // 10:
            return c[1]
        w = self.carried_weight()
        self.ai["_wt"] = (turn // 10, w)
        return w

    def breath_word(self) -> str | None:
        st = self.stamina
        if st < 8:
            return "Exhausted"
        if st < 20:
            return "Winded"
        if st < 40:
            return "Breathing hard"
        return None

    def say(self, text: str, turn: int, duration: int = 3, voice: str | None = None, tone: str | None = None):
        """A speech bubble - and, for the sound system, the line as it's actually spoken."""
        english = False
        voc = write = None
        if self.female and text:
            from .women import spoken
            text, voice = spoken(self, text), spoken(self, voice)      # (Ranen! - Ranena!)
        game = _SD.CURRENT
        if game is not None and text:
            # (the speech director: who else is talking, how loud he says it - or that he keeps it to himself)
            staged = _SD.stage(game, self, text, turn, duration, voice, tone)
            if staged is None:
                return
            text, duration, voice, tone, voc, write = staged
        if text and voc is None and translate.active_for(self):
            text, voice, english = translate.line(self, text, voice)      # (Options: your side speaks English)
        # (how it is written - a stammer, a drawn-out shout - is the bubble's; the voice has the plain line)
        self.shout = (write(text) if write is not None and text else text, turn + duration)
        if text:
            self.spoken = (voice if voice is not None else text, turn,
                           tone or ("shout" if text.rstrip().endswith("!") else "talk"), english, voc)



def riding(a) -> bool:
    """On the outside of a vehicle - a tank's engine deck, with no seat inside - rather than in it."""
    v = a.vehicle
    return v is not None and not v.vt.seats and a in v.passengers


class Vehicle:
    _stream_dormant = False
    z = 0
    peek: tuple[int, int] | None = None
    squad: Squad | None
    player_station: str | None
    mount: GunMount | None

    def __init__(self, vid: str, side: str, nation: str, x: int, y: int, facing: int = 0):
        self.id = next(_ids)
        self.vid = vid
        self.vt = VEHICLES[vid]
        vt = self.vt
        self.side = side
        self.nation = nation
        self.x = x
        self.y = y
        self.facing = facing
        self.base_facing = facing       # an emplaced gun's carriage doesn't turn with the barrel
        self.turret = facing
        from .vdamage import parts_for
        self.parts = parts_for(vt)      # tracks, engine, gun, turret ring, sights... (vdamage.py)
        self.struct = 0.0               # how much of the hull itself is shot away, 0 to 1
        self.crew = vt.crew
        self.passengers: list[Actor] = []
        self.ap = vt.ap
        self.he = vt.he
        self.mg_ammo = 1500 * len(vt.mgs) if vt.mgs else 0
        self.player_station = None      # your seat, when you're one of the crew
        self.reload = 0
        self.moves = 0
        self.burning = 0
        self.dead = False
        self.abandoned = False
        self.squad = None
        self.ai: dict = {}
        self.player_crewed = False
        self.smoke = vt.smoke
        self.stuck = 0
        self.fired_turn = -99
        self.moved_turn = -99
        self.known: dict = {}
        self.visible: list = []
        self.vis_turn = -99
        self.crew_actors: list[Actor] = []
        self.name = vt.name
        self.ammo_choice = "ap"
        self.buttoned = True
        self.state = "ok"
        self.kills = 0

    @property
    def pos(self):
        return (self.x, self.y)

    # ------------------------------------------------------------ its parts (see vdamage.py)
    dmg = None                          # the fire, the wounded, the holes in it: made when something happens

    @property
    def hp(self) -> float:
        """One figure for how fit it is, worked out from the hull and the parts (vdamage.health)."""
        from .vdamage import health
        return self.vt.hp * health(self)

    @hp.setter
    def hp(self, val):
        from .vdamage import set_health
        set_health(self, val / self.vt.hp)

    @property
    def engine(self) -> bool:
        return self.parts.get("engine", 2) > 0

    @engine.setter
    def engine(self, ok):
        if "engine" in self.parts:
            self.parts["engine"] = 2 if ok else 0

    @property
    def tracks(self) -> bool:
        return self.parts.get("tracks", 2) > 0 and self.parts.get("transmission", 2) > 0

    @tracks.setter
    def tracks(self, ok):
        if "tracks" in self.parts:
            self.parts["tracks"] = 2 if ok else 0

    @property
    def gun_ok(self) -> bool:
        return self.parts.get("gun", 0) > 0

    @gun_ok.setter
    def gun_ok(self, ok):
        if "gun" in self.parts:
            self.parts["gun"] = 2 if ok else 0

    def __setstate__(self, st):
        # saves from before vehicles had parts: engine / tracks / gun_ok were plain flags
        eng, trk, gun = st.pop("engine", True), st.pop("tracks", True), st.pop("gun_ok", True)
        old_hp = st.pop("hp", None)     # (saves from when hp was a number of its own)
        for k, d in (("buttoned", True), ("kills", 0), ("state", "ok"), ("ammo_choice", "ap"), ("stuck", 0),
                     ("known", {}), ("visible", []), ("vis_turn", -99), ("crew_actors", [])):
            if k not in st:
                st[k] = d.copy() if isinstance(d, (dict, list)) else d
        self.__dict__.update(st)
        if "parts" not in st:
            from .vdamage import parts_for
            self.parts = parts_for(self.vt)
            self.engine, self.tracks, self.gun_ok = eng, trk, gun
        if "struct" not in st:
            from .vdamage import upgrade_parts
            upgrade_parts(self)
            self.struct = 0.0
            if old_hp is not None:
                self.hp = max(0.0, min(self.vt.hp, old_hp))

    # ------------------------------------------------------------ the ground it covers
    @property
    def size(self):
        s = self.__dict__.get("_size")
        if s is None:
            from .footprint import vehicle_size
            s = self._size = vehicle_size(self.vt)
        return s

    @property
    def body_facing(self) -> int:
        if self.vt.static:
            return self.__dict__.get("base_facing", self.facing)
        return self.facing

    def _cells_tuple(self, x=None, y=None, facing=None) -> tuple:
        L, W = self.size
        x = self.x if x is None else x
        y = self.y if y is None else y
        f = self.body_facing if facing is None else facing
        key = (L, W, x, y, f)
        c = self.__dict__.get("_cells_cache")
        if c is not None and c[0] == key:
            return c[1]
        from .footprint import offsets
        pts = tuple((x + dx, y + dy) for dx, dy in offsets(L, W, f))
        self.__dict__["_cells_cache"] = (key, pts)
        return pts

    def cells(self, x=None, y=None, facing=None) -> list:
        return list(self._cells_tuple(x, y, facing))

    def near(self, x, y) -> int:
        """Chebyshev distance from a tile to the nearest part of the vehicle."""
        return min(max(abs(cx - x), abs(cy - y)) for cx, cy in self._cells_tuple())

    @property
    def mount(self):
        return MOUNTS.get(self.vt.main) if self.vt.main else None

    @property
    def alive(self) -> bool:
        return not self.dead

    @property
    def active(self) -> bool:
        return not self._stream_dormant and not self.dead and not self.abandoned and self.crew > 0

    @property
    def static(self) -> bool:
        return self.vt.static

    @property
    def mobile(self) -> bool:
        return self.active and self.engine and self.tracks and not self.static

    def speed(self) -> int:
        # vt.speed is moves per tile; convert to moves gained per turn (100 base)
        return 100

    def move_cost(self, tile_vcost: int) -> int:
        vt = self.vt
        base = vt.speed
        mult = tile_vcost / 100.0
        if vt.vtype in ("car", "truck", "armcar") and tile_vcost > 100:
            mult *= 1.4
        from .vdamage import move_mult
        return max(20, int(base * mult * move_mult(self)))

    def describe_short(self) -> str:
        return f"{NATIONS[self.nation]['adj']} {self.name}"

    def status_text(self) -> str:
        if self.dead:
            return "destroyed"
        if self.abandoned:
            return "abandoned"
        bits = []
        if not self.static and self.ai.get("fuel", 100) <= 0:
            bits.append("out of fuel")
        elif self.ai.get("fuel", 100) < 20:
            bits.append("low fuel")
        if self.burning:
            bits.append("burning")
        from .vdamage import damage_list
        bits += damage_list(self)
        r = self.hp / self.vt.hp
        if r < 0.35:
            bits.append("badly damaged")
        elif r < 0.75:
            bits.append("damaged")
        return ", ".join(bits) or "operational"
