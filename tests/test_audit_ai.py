"""Men who could not get out of a cellar, a section jammed behind itself, a tank stopped at a corner,
and specialists who fired through a hold-fire: the AI audit's regressions."""
import os
import sys
import tempfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("FOW_HOME", tempfile.mkdtemp(prefix="fow_home_"))

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fow import actions as A  # noqa: E402
from fow import ai as AI  # noqa: E402
from fow import floors as F  # noqa: E402
from fow import tiles as T  # noqa: E402
from fow.constants import BIG  # noqa: E402
from fow.entities import Vehicle  # noqa: E402
from fow.game import Game  # noqa: E402


def _game(seed=3):
    return Game("bocage44", "usa", "rifleman", seed=seed, setup={"battlefield": "standard", "seamless": False})


def _cellar(g):
    """A house with a trapdoor and a cellar: (rect, trapdoor, another cellar tile)."""
    m = g.map
    for rect, storeys in F.plans(m).items():
        door = F.trapdoor_in(m, rect)
        if -1 not in storeys or door is None:
            continue
        x0, y0, bw, bh = rect
        for x in range(x0, x0 + bw):
            for y in range(y0, y0 + bh):
                if (x, y) != door and F.walkable(m, x, y, -1) and m.walk[x, y] and \
                        max(abs(x - door[0]), abs(y - door[1])) >= 2:
                    return rect, door, (x, y)
    raise AssertionError("no house with a cellar on this field")


def _put(g, a, x, y, z):
    g.pop_actor_at(a)
    o = g.actor_at(x, y, z)
    if o is not None and o is not a:
        g.pop_actor_at(o)
        o.x, o.y = g.player.x, g.player.y        # (out of the way: the test only needs the tile)
    a.x, a.y, a.z = x, y, z
    a.suppression = 0
    a.ai.pop("shelled", None)
    g.set_actor_at(a)


def _man(g):
    return next(a for a in g.actors if a.side == g.player.side and not a.is_player and a.active and
                not a.downed and a.vehicle is None and a.squad is not None and a.squad.leader is not a)


def test_a_man_in_the_cellar_walks_to_the_trapdoor_and_comes_up():
    g = _game()
    _rect, door, spot = _cellar(g)
    a = _man(g)
    _put(g, a, spot[0], spot[1], -1)
    if g.soldier_at.get(door) is not None:
        g.pop_actor_at(g.soldier_at[door])
    for _ in range(60):
        if a.z == 0:
            break
        F.ai_act(g, a, None, a.squad)
    assert a.z == 0 and (a.x, a.y) == door
    assert g.soldier_at.get(door) is a


def test_a_cellar_whose_trapdoor_was_blown_in_still_lets_men_out():
    g = _game()
    rect, door, spot = _cellar(g)
    a = _man(g)
    _put(g, a, spot[0], spot[1], -1)
    g.map.set(door[0], door[1], T.DEFS[T.INTO[T.ID["trapdoor"]]].key)
    g.map.refresh()
    assert F.trapdoor_in(g.map, rect) is None
    for _ in range(60):
        if a.z == 0:
            break
        F.ai_act(g, a, None, a.squad)
    assert a.z == 0 and g.soldier_at.get((a.x, a.y)) is a


def test_nobody_climbs_onto_a_tile_somebody_is_standing_on():
    g = _game()
    _rect, door, _spot = _cellar(g)
    below, above = _man(g), None
    above = next(a for a in g.actors if a.side == below.side and a is not below and not a.is_player and
                 a.active and a.vehicle is None)
    _put(g, below, door[0], door[1], -1)
    _put(g, above, door[0], door[1], 0)
    assert A.climb(g, below, 1) is None
    assert below.z == -1 and g.actor_at(door[0], door[1], -1) is below and g.soldier_at[door] is above
    assert A.climb(g, above, -1) is None
    assert above.z == 0 and g.soldier_at[door] is above


def test_a_section_leader_goes_through_his_own_men():
    g = _game()
    sq = next(s for s in g.squads if s.side == g.player.side and s.leader is not None and not s.leader.is_player
              and len(s.active_members()) >= 3 and all(not mm.is_player for mm in s.members))
    lead = sq.leader
    mate = next(mm for mm in sq.active_members() if mm is not lead)
    other = next(mm for mm in sq.active_members() if mm is not lead and mm is not mate)
    spot = next((lead.x + dx, lead.y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                if (dx or dy) and g.map.walk[lead.x + dx, lead.y + dy] and
                (lead.x + dx, lead.y + dy) not in g.vehicle_at)
    _put(g, mate, spot[0], spot[1], 0)
    for mm in (lead, mate, other):
        mm.ai["swapped"] = g.turn                # (they have all just changed places with someone)
    was = lead.pos
    assert A.move(g, lead, spot[0] - lead.x, spot[1] - lead.y)
    assert lead.pos == spot and mate.pos == was
    # ... but two riflemen still don't shuffle back and forth
    assert A.move(g, mate, lead.x - mate.x, lead.y - mate.y) is None


def test_progress_is_ground_covered_not_the_maps_figure():
    g = _game()
    sq = next(s for s in g.squads if s.order.kind in ("attack", "move") and s.leader is not None
              and not s.leader.is_player and not s.player_led and s.kind == "rifle")
    lead = sq.leader
    lead.ai["prog"] = (1, g.turn - 100, (sq.order.kind, sq.order.obj, sq.order.target, sq.order.issued))
    AI.move_with_squad(g, lead, sq, "advance")
    prog = lead.ai["prog"]
    assert len(prog) == 5 and prog[1] == g.turn      # (an old three-field record is measured afresh)
    x, y = lead.x, lead.y
    for _ in range(3):
        AI.move_with_squad(g, lead, sq, "advance")
    if max(abs(lead.x - x), abs(lead.y - y)) < 4:
        assert lead.ai["prog"][1] == prog[1]         # (standing about isn't progress, whatever the map says)


def test_positions_go_to_the_nearest_man():
    g = _game()
    sq = next(s for s in g.squads if s.order.kind == "defend" and len(s.active_members()) >= 5
              and not s.player_led)
    AI.assign_positions(g, sq)
    by_id = {mm.id: mm for mm in sq.members}
    rifles = [(by_id[i], p) for i, p in sq.positions.items()
              if not (by_id[i].weapon and by_id[i].weapon.t.cat in ("lmg", "hmg"))]
    assert len(rifles) >= 3
    # the first spot handed to a rifleman went to the rifleman nearest it
    spots = list(sq.positions.values())
    first = next(p for p in spots if any(q == p for _mm, q in rifles))
    owner = next(mm for mm, q in rifles if q == first)
    d = lambda mm: (mm.x - first[0]) ** 2 + (mm.y - first[1]) ** 2   # noqa: E731
    assert d(owner) == min(d(mm) for mm, _q in rifles)


def test_a_refused_tile_is_routed_round():
    g = _game()
    brain = g.brains[g.player.side]
    brain.update(force=True)
    cost = brain.vehicle_cost(2, False)
    xs, ys = (cost > 0).nonzero()
    start, goal = (int(xs[0]), int(ys[0])), (int(xs[-1]), int(ys[-1]))
    plain = brain.vehicle_map(goal[0], goal[1], 2, False)
    block = next((start[0] + dx, start[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                 if (dx or dy) and g.map.in_bounds(start[0] + dx, start[1] + dy)
                 and plain[start[0] + dx, start[1] + dy] < BIG // 2)
    alt = brain.vehicle_detour(goal[0], goal[1], 2, False, False, {block: g.turn})
    assert alt[block] >= BIG // 2 and plain[block] < BIG // 2
    assert brain.vehicle_detour(goal[0], goal[1], 2, False, False, {block: g.turn}) is alt     # (kept, not redrawn)
    assert brain.vehicle_detour(goal[0], goal[1], 2, False, False, {}) is plain


def test_a_sherman_backs_off_a_tigers_front_and_the_tiger_does_not():
    g = _game()
    sherman = Vehicle("m4", "allies", "usa", 40, 40, 0)
    tiger = Vehicle("tiger", "axis", "germany", 60, 40, 4)
    assert AI.outgunned(g, sherman, [tiger]) is tiger
    assert AI.outgunned(g, tiger, [sherman]) is None
    tiger.dead = True
    assert AI.outgunned(g, sherman, [tiger]) is None


def test_the_tank_gunner_uses_high_explosive_on_a_gun():
    g = _game()
    sherman = Vehicle("m4", "allies", "usa", 40, 40, 0)
    gun = next(vid for vid, vt in __import__("fow.data.vehicles", fromlist=["VEHICLES"]).VEHICLES.items()
               if vt.vtype == "atgun")
    pak = Vehicle(gun, "axis", "germany", 60, 40, 4)
    assert AI.vehicle_choose_target(g, sherman, [pak]) == (pak, "he")
    sherman.he = 0
    tgt, ammo = AI.vehicle_choose_target(g, sherman, [pak])
    assert ammo != "he"


def test_hold_fire_binds_the_flamethrower_and_the_mortar():
    g = _game()
    a = _man(g)
    sq = a.squad
    sq.order.roe = "hold"
    a.hit_turn = -999
    for mm in sq.members:
        mm.hit_turn = -999
    enemy = next(e for e in g.actors if e.side != a.side and e.active and e.vehicle is None)
    ex, ey = enemy.x, enemy.y
    try:
        enemy.x, enemy.y = a.x + 6, a.y           # (in a flamethrower's reach, outside self-defence range)
        assert AI.roe_allows(g, a, enemy) is False

        class W:                                  # a stand-in flamethrower: only what flamer_act reads
            loaded = 5

            class t:
                rng = 8
                kind = "gun"
                cat = "flamer"

        real = a.weapon
        import unittest.mock as mock
        with mock.patch.object(type(a), "weapon", new_callable=mock.PropertyMock, return_value=W):
            assert AI.flamer_act(g, a, [enemy], sq) is None
        assert a.weapon is real
        assert AI.mortar_act(g, a, [enemy], sq) is None or a.ammo_for(a.weapon) is None
    finally:
        enemy.x, enemy.y = ex, ey


# ------------------------------------------------------------------ the drills do what their cards say
def _section(g):
    return next(s for s in g.squads if s.side == g.player.side and s.kind == "rifle" and s.leader is not None
                and not s.leader.is_player and len(s.active_members()) >= 5
                and all(not mm.is_player for mm in s.members))


def test_every_drill_modifier_is_read_by_something():
    import glob
    import re
    from fow.doctrine import DRILLS
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fow")
    read = set()
    for f in glob.glob(os.path.join(root, "*.py")):
        if f.endswith("doctrine.py"):
            continue
        read |= set(re.findall(r'mod\.get\("([a-z_]+)"', open(f).read()))
    read |= {"roe"}                                # (doctrine.make turns it into the order's own field)
    read |= {"ring"}                               # (command.issue gives each unit its flank: doctrine.ring_points)
    defined = set().union(*[set(d.get("mods", {})) for d in DRILLS.values()])
    assert not defined - read, f"drill modifiers nothing implements: {sorted(defined - read)}"


def test_a_probe_comes_back_when_it_has_drawn_fire():
    from fow import doctrine
    g = _game()
    sq = _section(g)
    start = sq.anchor()
    g.turn += 10
    sq.order = doctrine.make(g, "probe", (start[0] + 20, start[1]), sq)
    sq.order.issued = g.turn - 10
    AI.squad_update(g, sq)
    assert sq.order.kind == "attack" and sq.rep["probe_from"][1] == start     # nothing met: it goes on
    lead = sq.leader
    lead.ai["fired_on"] = (lead.x + 15, lead.y, g.turn)
    AI.squad_update(g, sq)
    assert sq.order.kind == "rally" and tuple(sq.order.target) == tuple(start)
    assert sq.state in ("retreat", "hold")


def test_auftragstaktik_hands_the_leader_a_mission():
    from fow import doctrine
    g = _game()
    sq = _section(g)
    anc = sq.anchor()
    sq.order = doctrine.make(g, "auftragstaktik", (anc[0] + 15, anc[1]), sq)
    sq.rep.pop("intent", None)
    AI.squad_update(g, sq)
    it = sq.rep["intent"]
    assert it["mission"] == "seize" and it["freedom"] == "free" and tuple(it["target"]) == (anc[0] + 15, anc[1])


def test_break_contact_falls_back_on_the_point_not_the_map_edge():
    from fow import doctrine
    g = _game()
    sq = _section(g)
    g.brains[sq.side].update(force=True)
    a = next(mm for mm in sq.active_members() if mm is not sq.leader)
    m = g.map
    point = next((a.x + dx, a.y + dy) for dx, dy in ((8, 0), (-8, 0), (0, 8), (0, -8), (6, 6), (-6, -6))
                 if m.in_bounds(a.x + dx, a.y + dy) and m.walk[a.x + dx, a.y + dy])
    sq.order = doctrine.make(g, "break_contact", point, sq)
    sq.state = "retreat"
    sq.rph = [a.id % 2, g.turn]                    # (his half is the one moving)
    d0 = max(abs(a.x - point[0]), abs(a.y - point[1]))
    for _ in range(6):
        AI.retreat_act(g, a, [])
    assert a.active                                # (still on the field)
    assert max(abs(a.x - point[0]), abs(a.y - point[1])) < d0


def test_fire_and_movement_bounds_and_a_storm_party_goes_in():
    from fow import doctrine
    from fow.brain import Contact
    g = _game()
    sq = _section(g)
    anc = sq.anchor()
    brain = g.brains[sq.side]
    brain.contacts.clear()
    for k in range(3):
        brain.contacts[-900 - k] = Contact(-900 - k, anc[0] + 10 + k, anc[1], g.turn, "mg" if k == 0 else "inf")
    sq.order = doctrine.make(g, "fire_and_movement", (anc[0] + 30, anc[1]), sq)
    assert {AI.decide_engagement(g, sq) for _ in range(40)} <= {"bound", "assault"}
    sq.order = doctrine.make(g, "stoss", (anc[0] + 30, anc[1]), sq)
    assert {AI.decide_engagement(g, sq) for _ in range(10)} == {"assault"}


def test_the_commonwealth_leader_can_reach_for_bite_and_hold():
    from fow import doctrine, skills
    g = _game()
    sq = _section(g)
    sq.nation = "uk"
    real_level, real_random = skills.level, g.rng.random
    try:
        skills.level = lambda a, k: 6.0
        g.rng.random = lambda: 0.4
        assert doctrine.ai_choice(g, sq, "attack") == "bite_and_hold"
        g.rng.random = lambda: 0.1
        assert doctrine.ai_choice(g, sq, "attack") == "fire_and_movement"
        g.rng.random = lambda: 0.9
        assert doctrine.ai_choice(g, sq, "attack") is None
    finally:
        skills.level, g.rng.random = real_level, real_random


def test_a_way_round_a_long_hedge_is_found():
    """Four tiles off as the crow flies, with a hedge between that runs further than the first look reaches."""
    g = _game()
    m = g.map
    a = _man(g)
    bx, by = next((x, y) for x in range(12, m.w - 12) for y in range(22, m.h - 22)
                  if m.building_at(x, y) is None and m.building_at(x + 4, y) is None)
    for x in range(bx - 3, bx + 8):
        for y in range(by - 20, by + 21):
            m.set(x, y, "grass")
            o = g.soldier_at.get((x, y))
            if o is not None and o is not a:
                g.pop_actor_at(o)
                o.x, o.y = g.player.x, g.player.y
    for y in range(by - 15, by + 16):
        m.set(bx + 2, y, "wall_brick")
    m.refresh()
    g.brains[a.side].update(force=True)
    _put(g, a, bx, by, 0)
    a.ai.pop("path", None)
    assert AI.path_step(g, a, bx + 4, by, margin=10)
    assert a.pos != (bx, by)


def test_the_plans_orders_carry_the_armys_drills_without_touching_the_dice():
    from fow import doctrine, plan, skills
    g = _game()
    sq = _section(g)
    sq.nation = "germany"
    real = skills.level
    try:
        skills.level = lambda a, k: 7.0
        state = g.rng.getstate()
        seen = set()
        for turn in range(40):
            g.turn += 1
            sq.rep.pop("intent", None)
            plan._order(g, sq, "attack", 0)
            seen.add(sq.order.drill)
            assert sq.order.kind == "attack" and sq.order.obj == 0 and sq.order.src == "ai"
        assert g.rng.getstate() == state               # (the plan's roll is its own)
        assert "schwerpunkt" in seen and None in seen
        # a fire ambush chosen for the defence stays an ambush until it is sprung
        sq.last_contact = g.turn
        o = doctrine.ai_order(g, sq, "defend", 0, 6, roll=0.05)
        assert o.drill == "feuerueberfall" and o.kind == "ambush" and o.roe == "hold" and o.obj == 0
    finally:
        skills.level = real


def test_an_officers_own_banzai_waits_until_they_have_met_the_enemy():
    from fow import doctrine
    g = _game()
    sq = _section(g)
    sq.nation = "japan"
    g.turn += 200
    sq.last_contact = g.turn - 150
    for mm in sq.members:
        mm.visible = []
        mm.ai.pop("fired_on", None)
    o = doctrine.make(g, "banzai", None, sq)
    o.kind, o.obj, o.src = "attack", 0, "ai"
    sq.order = o
    sq.state = "advance"
    AI.squad_update(g, sq)
    assert sq.state != "banzai"
    sq.order.src = "player"                            # yours goes when you say so
    AI.squad_update(g, sq)
    assert sq.state == "banzai"


def test_a_man_with_a_charge_runs_at_the_tank_instead_of_raising():
    from fow.data.items import ITEMS
    from fow.entities import Item
    g = _game()
    a = _man(g)
    g.brains[a.side].update(force=True)
    tid = next(k for k, t in ITEMS.items() if t.kind == "grenade" and t.gtype in ("at", "molotov"))
    assert a.add_item(Item(tid)) is not None
    m = g.map
    spot = next((a.x + dx, a.y + dy) for dx, dy in ((8, 0), (-8, 0), (0, 8), (0, -8), (7, 7), (-7, -7), (7, -7), (-7, 7))
                if m.in_bounds(a.x + dx, a.y + dy) and m.walk[a.x + dx, a.y + dy])
    tiger = Vehicle("tiger", "axis" if a.side == "allies" else "allies", "germany", spot[0], spot[1], 0)
    a.suppression = 0
    a.ai.pop("assault_t", None)
    if a.squad is not None:
        a.squad.order.roe = "free"
    d0 = AI.dist(a, tiger)
    c = AI.assault_tank(g, a, [tiger])              # (it used to hand best_step a bare point and blow up)
    assert c is None or c > 0
    assert AI.assault_munition(g, a) is not None and AI.dist(a, tiger) <= d0


def test_a_man_missing_from_the_roster_snapshot_can_still_pick_a_step():
    g = _game()
    a = _man(g)
    brain = g.brains[a.side]
    brain.update(force=True)
    g.actor_array()
    g.__dict__.setdefault("_arr_index", {}).pop(a.id, None)
    AI.best_step(g, a, [(brain.home, 1.0)])         # (an unsigned slot of -1 was an OverflowError)


def test_an_escort_does_not_wait_for_ever_on_a_prisoner_who_cannot_come():
    g = _game()
    a = _man(g)
    g.brains[a.side].update(force=True)
    pw = next(e for e in g.actors if e.side != a.side and e.active and e.vehicle is None)
    pw.state = "surrendered"
    a.ai["escort_prisoner"] = pw.id
    a.ai["escort_wait"] = g.turn - 500
    assert AI.prisoner_escort_act(g, a) is None and "escort_prisoner" not in a.ai
    a.ai["escort_prisoner"] = pw.id
    pw.body.hp["l_leg"] = pw.body.hp["r_leg"] = 0
    if pw.downed:
        assert AI.prisoner_escort_act(g, a) is None and "escort_prisoner" not in a.ai
        assert pw.ai.get("pw_order") == "stay"


def test_a_storey_tile_belongs_to_the_house_whose_floor_it_is():
    """Two houses whose boxes overlap: the one drawn last used to own every tile of the overlap, and the
    upstairs of the other read as air."""
    import numpy as np
    g = _game()
    m = g.map
    a_rect, b_rect = (40, 40, 8, 8), (46, 40, 8, 8)            # (two columns shared)
    m.buildings = [a_rect + ("house",), b_rect + ("house",)]
    m.storeys = {a_rect: 3, b_rect: 2}
    fl = T.ID["floor_stone_up"] if "floor_stone_up" in T.ID else T.ID["floor_stone"]
    pa = {1: np.full((8, 8), fl, np.uint16), 2: np.full((8, 8), fl, np.uint16)}
    pb = {1: np.zeros((8, 8), np.uint16)}
    pb[1][2:, :] = fl                                          # (its own floor starts past the shared wall)
    m.storey_plan = {a_rect: pa, b_rect: pb}
    m.__dict__.pop("_bidx", None)
    assert F.tile_at(m, 46, 44, 1) is not None                 # A's floor, inside B's box
    assert F.tile_at(m, 47, 44, 2) is not None                 # A's second floor, where B has none
    assert F.tile_at(m, 50, 44, 1) is not None                 # B's own floor
    assert F.tile_at(m, 50, 44, 2) is None                     # and nothing above it
    assert m.building_at(46, 44, 1)[0] == a_rect and m.building_at(50, 44, 1)[0] == b_rect
    m.buildings.reverse()                                      # (the frame moved: the order they were listed in changed)
    m.__dict__.pop("_bidx", None)
    assert F.tile_at(m, 46, 44, 1) is not None and F.tile_at(m, 47, 44, 2) is not None


def test_a_man_walks_round_a_parked_vehicle_instead_of_into_it():
    g = _game()
    m = g.map
    a = _man(g)
    bx, by = next((x, y) for x in range(14, m.w - 14) for y in range(14, m.h - 14)
                  if m.building_at(x, y) is None and m.building_at(x + 6, y) is None)
    for x in range(bx - 4, bx + 11):
        for y in range(by - 6, by + 7):
            m.set(x, y, "grass")
            o = g.soldier_at.get((x, y))
            if o is not None and o is not a:
                g.pop_actor_at(o)
                o.x, o.y = g.player.x, g.player.y
    m.refresh()
    for v in list(g.vehicles):
        g.lift_vehicle(v)
    g.vehicles[:] = []
    truck = Vehicle("m4", "allies", "usa", bx + 3, by, 2)       # (broadside across his way)
    g.add_vehicle(truck)
    g.place_vehicle(truck)
    assert g.vehicle_at
    g.brains[a.side].update(force=True)
    _put(g, a, bx, by, 0)
    a.ai.pop("path", None)
    for _ in range(40):
        if max(abs(a.x - (bx + 6)), abs(a.y - by)) <= 1:
            break
        AI.path_step(g, a, bx + 6, by)
    assert max(abs(a.x - (bx + 6)), abs(a.y - by)) <= 1
    assert (a.x, a.y) not in g.vehicle_at


def test_the_dig_menu_opens_and_draws():
    """Its options carried a sentence where the popup wants a colour, and drawing it raised."""
    import tcod
    from test_smoke import FakeApp
    from fow.constants import SCREEN_H, SCREEN_W
    from fow.play import PlayState
    g = _game()
    p = g.player
    if p.vehicle is not None:
        A.exit_vehicle(g, p)
    fa = FakeApp()
    ps = PlayState(fa, g)
    fa.states = [ps]
    ps.cmd_dig()
    assert ps.popups and all(o[2] is None or not isinstance(o[2], str) for o in ps.popups[-1].options)
    ps.render(tcod.console.Console(SCREEN_W, SCREEN_H, order="F"))


def test_an_order_whose_objective_number_has_gone_does_not_stop_the_commander():
    from fow.commander import commander_update
    g = _game()
    sq = _section(g)
    sq.order = AI.Order("defend", obj=len(g.map.objectives) + 7, radius=6, issued=g.turn)
    commander_update(g, sq.side)
    assert sq.order.obj is None or 0 <= sq.order.obj < len(g.map.objectives)
