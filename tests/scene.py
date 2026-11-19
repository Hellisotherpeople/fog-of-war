"""Ground a test owns: nothing on it but what the test puts there.

The generator may lay whatever country it likes, and a seed's country changes whenever the generator
does.  A test about behaviour builds its own situation instead: a bare field, then the men, the tank,
the casualty and the depot exactly where the test needs them.

    from scene import field, man, enemy, tank, wounded, post, put, turns, until

    g = field()                         # 64 by 48 of grass at noon, you a rifleman at (10, 10), nobody else
    v = tank(g, 14, 10)                 # an M4 of your side with its own section
    e = enemy(g, 30, 10)                # a German rifleman in plain view

Nothing here looks anything up on a generated map, so none of it moves when the map does.  Importing
this module is also what makes a test file headless and keeps it out of the player's own saves.
"""
from __future__ import annotations

import itertools
import os
import random
import sys
import tempfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("FOW_HOME", tempfile.mkdtemp(prefix="fow_home_"))   # never the player's saves or memorial
os.environ["FOW_DEBUG"] = "1"            # an exception in one soldier's AI fails the test instead of being skipped
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fow.settings as FS  # noqa: E402
if not FS.SETTINGS_PATH.startswith(tempfile.gettempdir()):
    FS.SETTINGS_PATH = os.path.join(tempfile.mkdtemp(prefix="fow_test_"), "settings.json")

import numpy as np  # noqa: E402

from fow.ai import Order, Squad  # noqa: E402
from fow.body import Wound  # noqa: E402
from fow.brain import SideBrain  # noqa: E402
from fow.constants import other_side  # noqa: E402
from fow.data.nations import NATIONS  # noqa: E402
from fow.data.vehicles import VEHICLES  # noqa: E402
from fow.entities import Item, Vehicle  # noqa: E402
from fow.game import Game  # noqa: E402
from fow.gamemap import GameMap, Objective  # noqa: E402
from fow.spawn import make_soldier  # noqa: E402

NEVER = -9999


class FakeApp:
    """Just enough of the application for a PlayState to live in."""

    def __init__(self):
        self.settings = {"safe_mode": False}
        self.states = []
        self.show_numbers = False
        self.audio = None
        self.gfx = None

    def push(self, s):
        self.states.append(s)

    def pop(self):
        self.states.pop()

    def replace(self, s):
        self.states[-1:] = [s]


def play(g, **settings):
    """The real in-battle interface round `g` in a stand-in app (no autosave, no fast-forward): the PlayState."""
    from fow.play import PlayState
    app = FakeApp()
    app.focused = True
    app.settings.update(dict(autosave=False, fast_quiet=False), **settings)
    ps = PlayState(app, g)
    app.states = [ps]
    return ps


# ---------------------------------------------------------------------------- the ground
def field(w=64, h=48, *, theatre="bocage44", nation="usa", role="rifleman", rank=None, at=(10, 10),
          ground="grass", seed=1, hour=12, **setup) -> Game:
    """A quiet, flat, empty field in full view at `hour`, the player alone on it at `at` with his own section.

    The battle behind it is real (theatre, year, nations, sector, brains), but nothing the generator
    placed is left: not a tile, a man, a vehicle, an installation or a mission.  The dice are reseeded
    after the clearing, so a test's draws don't depend on how many the generator made.
    """
    g = Game(theatre, nation, role, seed=seed, setup=dict({"battlefield": "standard", "seamless": False}, **setup))
    clear(g, w, h, at=at, ground=ground, hour=hour, seed=seed)
    if rank is not None:
        g.player.rank = rank
    return g


def command_field(**kw) -> Game:
    """The same ground at full battlefield size with you a regimental commander and your command group:
    what the staff, orders and works tests stand on."""
    g = field(180, 120, role="regiment_commander", rank=13, **dict(dict(seed=25), **kw))
    sq = g.player.squad
    sq.kind, sq.name = "hq", "Command group"
    return g


def clear(g, w=64, h=48, *, at=(10, 10), ground="grass", hour=12, seed=1):
    """Replace whatever was generated with `w` by `h` of `ground`: see `field`."""
    old = g.map
    m = GameMap(w, h, 1, defer_refresh=True)
    m.fill(0, 0, w, h, ground)
    m.elev = np.zeros((w, h), np.float32)
    m.gen_positions, m.works = [], []
    for name in ("biome", "climate", "name", "edges"):
        if old is not None:
            setattr(m, name, getattr(old, name))
    m.refresh()
    m.visible[:] = True
    m.explored[:] = True
    g.map, g.map_w, g.map_h = m, w, h
    p = g.player
    _reissue(g, p, seed)
    p.x, p.y, p.z = at[0], at[1], 0
    p.vehicle, p.carrying = None, None
    p.body.wounds.clear()
    p.suppression, p.fired_turn, p.hit_turn, p.moved_turn = 0.0, NEVER, NEVER, NEVER
    p.visible = []
    g.actors, g.vehicles, g.squads, g.companions = [p], [], [], []
    g.soldier_at, g.soldier_at_z, g.vehicle_at = {p.pos: p}, {}, {}
    sq = Squad(p.side, p.nation, "rifle", "Your section")
    sq.members, sq.leader, sq.player_led, sq.initial = [p], p, True, 1
    sq.order = Order("hold", target=p.pos)
    p.squad = sq
    g.squads.append(sq)
    cmd = g.command
    cmd.organise(g)                     # (the order of battle again, from who is here: no platoon of ghosts over him)
    cmd.billet, cmd.billet_squad = None, sq
    cmd.personnel = dict(claims=[], credited=0., spent=0., last_promotion=0, pending=None, awards=[], last_review=1000)
    g.sector.installations = []
    g.sector.control = p.side           # (your side's ground: nothing is won or lost by standing on it)
    g.mission, g.field_order = None, None
    g.landing = None                    # (no assault waves come in over a beach that isn't there)
    g.effects, g.sound_marks, g.explosives, g.pending_explosions, g.shells, g.waves = [], [], [], [], [], []
    g.smoke_sources = []
    edges = {s: b.home_edge for s, b in g.brains.items()}
    g.brains = {s: SideBrain(g, s) for s in g.brains}                       # (they knew the old ground)
    for s, b in g.brains.items():
        b.home_edge = edges[s]
    g.support.next_sortie = {k: 10 ** 9 for k in g.support.next_sortie}     # (no aircraft wander in)
    g.schedule_wave = g._sally = _nobody_comes                               # (and no reinforcements march on)
    g.threat = dict(sector=(g.sector.x, g.sector.y), since=0, last=10 ** 9, events=[], retire=[], warned=None)
    g.rear = dict(sector=(g.sector.x, g.sector.y), next={s: 10 ** 9 for s in g.brains}, posts=True,
                  convoys={}, depots={})                                     # (nor a supply column drive through)
    g.weather = "clear"
    g.turn, g.clock = 1000, (hour * 3600 - g.start_dt.hour * 3600 - g.start_dt.minute * 60) % 86400
    g._arr_turn, g._enemy_arr = -1, {}
    g._daylight_cache = g._moon_cache = None
    g.lit = None
    g.update_view_range()
    for b in g.brains.values():
        b.update(force=True)
    cease_fire(g)
    g.rng.seed(seed)
    return g


def _reissue(g, p, seed):
    """The player drawn again as a soldier of his role from dice of his own, and the roll numbered from one.

    Generation made him before anything was cleared, out of the battle's dice: his grade, training, nerve,
    traits, name, unit and how full his pouches are all followed from how many numbers the generator had
    drawn by then, and his number (which seeds a man's gifts and staggers the AI's duties) from how many
    men and vehicles it had made.  None of that may reach a test."""
    from fow import entities
    from fow.data.nations import unit_designation
    from fow.skysea import Plane, Ship
    entities._ids = itertools.count(1)
    Squad._next = Plane._next = Ship._next = 1
    dice, g.rng = g.rng, random.Random(seed * 7919 + 17)
    try:
        fresh = make_soldier(g, p.nation, p.role)
        fresh.unit = unit_designation(g.rng, p.nation, g.theatre.get("divisions", {}).get(p.nation))
    finally:
        g.rng = dice
    bleed = p.body.__dict__.get("_diff_bleed")
    for name in ("id", "rank", "name", "female", "body", "invent", "weapon", "skill", "bravery", "morale",
                 "traits", "skills", "gift", "unit", "stamina", "fatigue", "xp", "kills", "stats"):
        setattr(p, name, getattr(fresh, name))
    if bleed is not None:
        p.body.__dict__["_diff_bleed"] = bleed
    p.ai.pop("needs", None)                       # (how hungry he woke: drawn again when first asked)


def _nobody_comes(*args, **kwargs):
    return None


def house(g, x, y, w=11, h=7, *, storeys=2, cellar=False):
    """A brick house, whole, its corner at (x, y), recorded the way the generator records one (`m.buildings`,
    `m.storeys`, and the plans `floors.build` lays above and below the ground plan).  Build it before
    standing anybody on that ground.

    One room: the door in the middle of the south wall, a window in the middle of the east wall and of the
    west, the stairs in the north-west corner and, with `cellar`, a trapdoor in the north-east one (no
    cellar without it).  Every storey above repeats the ground plan: walls, a window over each window, a
    stairwell over the stairs.  Returned, with every cell an (x, y) that holds on each storey:

        rect      (x, y, w, h)
        door, stairs, trapdoor (None without a cellar)
        window    the east window: a sill a man can stand at upstairs, no way through on the ground
        inside    the floor cell behind that window
        street    the open ground outside it going east, nearest first
        room      the floor cells clear of the stairs and the trapdoor, west to east along each row
    """
    import random
    from types import SimpleNamespace
    from fow import floors
    m = g.map
    rect = (x, y, w, h)
    assert w >= 7 and h >= 5 and x >= 1 and y >= 1 and x + w < m.w - 1 and y + h < m.h - 1, rect
    m.fill(x, y, x + w, y + h, "wall_brick")
    m.fill(x + 1, y + 1, x + w - 1, y + h - 1, "floor_wood")
    mid = y + h // 2
    door, stairs, window = (x + w // 2, y + h - 1), (x + 1, y + 1), (x + w - 1, mid)
    trapdoor = (x + w - 2, y + 1) if cellar else None
    m.set(*door, "door")
    m.set(*window, "window")
    m.set(x, mid, "window")
    m.set(*stairs, "stairs")
    if cellar:
        m.set(*trapdoor, "trapdoor")
    m.buildings.append(rect + ("house",))
    m.__dict__.setdefault("storeys", {})[rect] = storeys
    floors.build(m, rect, "house", 0.0, random.Random(0), storeys=storeys)     # (its own dice: not the game's)
    if not cellar:
        floors.plans(m).get(rect, {}).pop(-1, None)
    m.refresh()
    for b in g.brains.values():
        b.update(force=True)                                                    # (the routes know the walls)
    return SimpleNamespace(
        rect=rect, door=door, stairs=stairs, trapdoor=trapdoor, window=window, inside=(x + w - 2, mid),
        street=[(sx, mid) for sx in range(x + w, m.w - 1)],
        room=[(cx, cy) for cy in range(y + 1, y + h - 1) for cx in range(x + 1, x + w - 1)
              if (cx, cy) not in (stairs, trapdoor)])


def cease_fire(g):
    """Call off every fire mission still running (`clear` does, so a field starts without one).  The battle
    a field is cut from may open with batteries registered on the player's own sector, at wherever the
    generator had put the enemy, and a mission whose aiming point lies inside the field (always possible on
    a field bigger than the default, and on the default one whenever the generator moves things) drops real
    shells on it as the turns go by."""
    for b in g.support.fires.batteries:
        b.mission = None


# ---------------------------------------------------------------------------- the men
def man(g, x, y, *, nation=None, role="rifleman", rank=1, squad=None, name=None):
    """A fit, fully kitted soldier at (x, y), steady and unhurt.  `squad` joins him to that section (pass
    `g.player.squad` for one of yours); without it he is a section of one, holding where he stands."""
    nation = nation or g.player.nation
    a = make_soldier(g, nation, role, rank)
    a.x, a.y, a.z = x, y, 0
    if name:
        a.name = name
    a.fired_turn = a.moved_turn = a.hit_turn = NEVER
    a.suppression = 0.0
    a.body.wounds.clear()
    if squad is None:
        squad = Squad(a.side, nation, "engineer" if role == "engineer" else "rifle")
        squad.leader, squad.morale = a, 80
        squad.order = Order("hold", target=a.pos)
        g.squads.append(squad)
    squad.members.append(a)
    squad.initial = max(squad.initial, len(squad.members))
    a.squad = squad
    g.add_actor(a)
    return a


def soldier(g, x=14, y=10, nation="usa", role="engineer", rank=3):
    """The staff tests' usual man: a sergeant of engineers four tiles east of you, unless told otherwise."""
    return man(g, x, y, nation=nation, role=role, rank=rank)


def join(g, a, squad):
    """Move him (the player too) into `squad`; the section he leaves is struck off if that empties it."""
    old = a.squad
    if old is not None and old is not squad:
        old.members.remove(a)
        if old.leader is a:
            old.leader = old.members[0] if old.members else None
        if not old.members and not old.vehicles and old in g.squads:
            g.squads.remove(old)
    if a not in squad.members:
        squad.members.append(a)
    squad.initial = max(squad.initial, len(squad.members))
    a.squad = squad
    if a.is_player:
        squad.player_led = squad.leader is a
        if g.command.billet_squad is old:
            g.command.billet_squad = squad
    return squad


def section(g, x, y, n=4, *, nation=None, order="hold"):
    """`n` riflemen in a row from (x, y) eastward, one section, the first of them a sergeant leading it."""
    lead = man(g, x, y, nation=nation, rank=3)
    for i in range(1, n):
        man(g, x + i, y, nation=nation, squad=lead.squad)
    lead.squad.order = Order(order, target=(x, y))
    return lead.squad


def enemy_nation(g) -> str:
    return next(n for n, *_ in g.theatre["sides"][other_side(g.player.side)])


def enemy(g, x, y, **kw):
    """One of theirs (see `man`)."""
    return man(g, x, y, nation=kw.pop("nation", None) or enemy_nation(g), **kw)


def enemies(g, x, y, n=4, **kw):
    """A section of theirs (see `section`)."""
    return section(g, x, y, n, nation=kw.pop("nation", None) or enemy_nation(g), **kw)


def wounded(g, x, y, *, part="l_arm", bleed=1.0, down=False, **kw):
    """A man of yours hit and bleeding at (x, y); `down` takes the leg from under him as well."""
    a = man(g, x, y, **kw)
    a.body.wounds.append(Wound(part, bleed, "gunshot"))
    if down:
        a.body.hp["l_leg"] = 0
    return a


def radio(a):
    """A pack set on his back."""
    a.invent.slots["pack"] = Item("backpack")
    item = Item("radio")
    assert a.add_item(item) is not None
    return item


def unradio(a):
    for i in list(a.inv):
        if i.t.tool in ("radio", "handradio"):
            a.remove_item(i)


# ---------------------------------------------------------------------------- vehicles and posts
def vehicle(g, x, y, vid="m4", *, side=None, facing=0, crewed_by_player=False):
    """A vehicle (an M4 unless told otherwise) with its own section, standing idle at (x, y).
    Yours unless `side` says otherwise; its nation is the vehicle's own."""
    side = side or g.player.side
    nation = next((n for n in VEHICLES[vid].nations if NATIONS[n]["side"] == side), VEHICLES[vid].nations[0])
    v = Vehicle(vid, side, nation, x, y, facing)
    sq = Squad(side, nation, "tank", f"{v.vt.name} section")
    sq.vehicles, sq.initial = [v], 4
    sq.order = Order("hold", target=(x, y))
    sq.last_contact = NEVER
    v.squad = sq
    v.fired_turn = v.moved_turn = NEVER
    g.add_vehicle(v)
    g.squads.append(sq)
    if crewed_by_player:
        p = g.player
        g.pop_actor_at(p)
        p.vehicle, p.x, p.y = v, x, y
        v.crew_actors.append(p)                     # (one of her crew, not a rider)
        v.player_crewed, v.player_station = True, "driver"
    return v


tank = vehicle


def drive(g, v, x, y):
    """Stand a vehicle somewhere else, with its footprint kept true."""
    g.lift_vehicle(v)
    v.x, v.y = x, y
    g.place_vehicle(v)


def post(g, kind, x, y, *, side=None, half=2, intact=True):
    """An installation the way the generator records one: a `gen_positions` entry with its rectangle,
    and the sector's own note that it stands.  Returns the record."""
    side = side or g.player.side
    rec = dict(kind=kind, side=side, x=x, y=y, rect=(x - half, y - half, 2 * half + 1, 2 * half + 1))
    g.map.gen_positions.append(rec)
    g.sector.installations.append([kind, side, intact])
    return rec


def objective(g, x, y, name="Hill 112", *, radius=6, owner=None):
    """A named point to take or hold (a cleared field has none until a test puts one there)."""
    ob = Objective(name, x, y, radius)
    ob.owner = owner
    g.map.objectives.append(ob)
    return ob


# ---------------------------------------------------------------------------- moving and time
def put(g, a, x, y, z=0):
    """Stand him somewhere else, with the position stores kept true."""
    g.pop_actor_at(a)
    a.x, a.y, a.z = x, y, z
    g.set_actor_at(a)
    g._arr_turn = -1


def move(g, a, pos):
    """`put`, taking the place as one pair."""
    put(g, a, *pos)


def turns(g, n):
    """`n` turns of the world with the player standing still."""
    for _ in range(n):
        g.player.moves = 0
        g.world_turn()


def until(g, done, limit=300, step=None):
    """Turn the world until `done()`; fail, saying so, if `limit` turns pass first.  Returns the turns taken.
    (`step` replaces the plain turn: `g.world_turn` to let an autopilot player act, or a frame of the interface.)"""
    for i in range(limit):
        if done():
            return i
        if step is not None:
            step()
        else:
            g.player.moves = 0
            g.world_turn()
    assert done(), f"still not so after {limit} turns"
    return limit
