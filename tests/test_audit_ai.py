"""Men who could not get out of a cellar, a section jammed behind itself, a tank stopped at a corner,
and specialists who fired through a hold-fire: the AI audit's regressions."""
import os

from scene import enemy, field, house, man, objective, play, put, section, until, vehicle

from fow import actions as A
from fow import ai as AI
from fow import floors as F
from fow import tiles as T
from fow.constants import BIG
from fow.entities import Item, Vehicle


def a_section(g, n=5, **kw):
    """A rifle section of yours in the middle of the field, led by its own sergeant: (squad, a rifleman of it)."""
    sq = section(g, 30, 20, n, **kw)
    g.brains[sq.side].update(force=True)
    return sq, sq.members[1]


# ------------------------------------------------------------------ the cellar
def test_a_man_in_the_cellar_walks_to_the_trapdoor_and_comes_up():
    g = field()
    hs = house(g, 20, 20, cellar=True)
    a = man(g, 12, 12)
    put(g, a, 22, 24, -1)                         # (the far corner of the cellar from the trapdoor)
    until(g, lambda: a.z == 0, 60, step=lambda: F.ai_act(g, a, None, a.squad))
    assert a.pos == hs.trapdoor and g.soldier_at.get(hs.trapdoor) is a
    assert not g.soldier_at_z


def test_a_cellar_whose_trapdoor_was_blown_in_still_lets_men_out():
    g = field()
    hs = house(g, 20, 20, cellar=True)
    a = man(g, 12, 12)
    put(g, a, 22, 24, -1)
    g.map.set(*hs.trapdoor, T.DEFS[T.INTO[T.ID["trapdoor"]]].key)
    g.map.refresh()
    assert F.trapdoor_in(g.map, hs.rect) is None
    until(g, lambda: a.z == 0, 60, step=lambda: F.ai_act(g, a, None, a.squad))
    assert g.soldier_at.get(a.pos) is a and not g.soldier_at_z


def test_nobody_climbs_onto_a_tile_somebody_is_standing_on():
    g = field()
    hs = house(g, 20, 20, cellar=True)
    door = hs.trapdoor
    below, above = man(g, 12, 12), man(g, 13, 12)
    put(g, below, *door, -1)
    put(g, above, *door, 0)
    assert A.climb(g, below, 1) is None
    assert below.z == -1 and g.actor_at(*door, -1) is below and g.soldier_at[door] is above
    assert A.climb(g, above, -1) is None
    assert above.z == 0 and g.soldier_at[door] is above
    put(g, above, 12, 12)                         # (and with the way clear he comes up)
    assert A.climb(g, below, 1) and below.z == 0


# ------------------------------------------------------------------ getting about
def test_a_section_leader_goes_through_his_own_men():
    g = field()
    sq, mate = a_section(g, 3)
    lead = sq.leader
    for mm in sq.members:
        mm.ai["swapped"] = g.turn                # (they have all just changed places with someone)
    was, spot = lead.pos, mate.pos
    assert A.move(g, lead, spot[0] - was[0], spot[1] - was[1])
    assert lead.pos == spot and mate.pos == was
    # ... but two riflemen still don't shuffle back and forth
    other = sq.members[2]
    assert A.move(g, other, lead.x - other.x, lead.y - other.y) is None
    assert lead.pos == spot


def test_progress_is_ground_covered_not_the_maps_figure():
    g = field()
    sq, _ = a_section(g, 4, order="attack")
    sq.order.target = (55, 20)
    lead = sq.leader
    advance = lambda: AI.move_with_squad(g, lead, sq, "advance")      # noqa: E731
    lead.ai["prog"] = (1, g.turn - 100, (sq.order.kind, sq.order.obj, sq.order.target, sq.order.issued))
    advance()
    since = lead.ai["prog"][1]
    assert len(lead.ai["prog"]) == 5 and since == g.turn      # (an old three-field record is measured afresh)
    g.turn += 10
    for _ in range(3):
        advance()
    assert lead.ai["prog"][1] == since             # (three steps: the map's figure has changed, he has got nowhere much)
    put(g, lead, lead.x + 4, lead.y)
    advance()
    assert lead.ai["prog"][1] == g.turn            # four tiles of ground is getting somewhere


def test_positions_go_to_the_nearest_man():
    g = field()
    sq, _ = a_section(g, 5, order="defend")
    for k, mm in enumerate(sq.members):           # (strung out across the field, not standing in a row)
        put(g, mm, 22 + 4 * k, 14 + 3 * (k % 2) * k)
    AI.assign_positions(g, sq)
    assert len(set(sq.positions.values())) == 5
    # each spot, in the order they were handed out, went to the nearest man still without one
    rest = {mm.id: mm for mm in sq.members}
    for mid, spot in sq.positions.items():
        d = lambda mm: (mm.x - spot[0]) ** 2 + (mm.y - spot[1]) ** 2   # noqa: E731
        assert d(rest[mid]) == min(d(mm) for mm in rest.values())
        del rest[mid]


def test_a_refused_tile_is_routed_round():
    g = field()
    brain = g.brains[g.player.side]
    start, goal, block = (10, 20), (50, 20), (11, 20)
    plain = brain.vehicle_map(goal[0], goal[1], 2, False)
    assert plain[start] < BIG // 2 and plain[block] < BIG // 2
    alt = brain.vehicle_detour(goal[0], goal[1], 2, False, False, {block: g.turn})
    assert alt[block] >= BIG // 2 and alt[start] < BIG // 2
    assert brain.vehicle_detour(goal[0], goal[1], 2, False, False, {block: g.turn}) is alt     # (kept, not redrawn)
    assert brain.vehicle_detour(goal[0], goal[1], 2, False, False, {}) is plain


def test_a_way_round_a_long_hedge_is_found():
    """Four tiles off as the crow flies, with a wall between that runs further than the first look reaches."""
    g = field()
    for y in range(9, 40):
        g.map.set(22, y, "wall_brick")
    g.map.refresh()
    a = man(g, 20, 24)
    g.brains[a.side].update(force=True)
    until(g, lambda: a.pos == (24, 24), 80, step=lambda: AI.path_step(g, a, 24, 24, margin=10))


def test_a_man_walks_round_a_parked_vehicle_instead_of_into_it():
    g = field()
    tank = vehicle(g, 23, 20, facing=2)           # (broadside across his way)
    assert {(23, 19), (23, 20), (23, 21)} <= set(tank.cells())
    a = man(g, 20, 20)
    g.brains[a.side].update(force=True)
    near = lambda: max(abs(a.x - 26), abs(a.y - 20)) <= 1      # noqa: E731
    until(g, near, 40, step=lambda: AI.path_step(g, a, 26, 20))
    assert a.pos not in g.vehicle_at


def test_a_man_missing_from_the_roster_snapshot_can_still_pick_a_step():
    g = field()
    a = man(g, 30, 20)
    brain = g.brains[a.side]
    brain.update(force=True)
    g.actor_array()
    assert g._arr_index.pop(a.id, None) is not None
    AI.best_step(g, a, [(brain.home, 1.0)])         # (an unsigned slot of -1 was an OverflowError)


# ------------------------------------------------------------------ tanks
def test_a_sherman_backs_off_a_tigers_front_and_the_tiger_does_not():
    g = field()
    sherman = Vehicle("m4", "allies", "usa", 20, 20, 0)
    tiger = Vehicle("tiger", "axis", "germany", 40, 20, 4)
    assert AI.outgunned(g, sherman, [tiger]) is tiger
    assert AI.outgunned(g, tiger, [sherman]) is None
    tiger.dead = True
    assert AI.outgunned(g, sherman, [tiger]) is None


def test_the_tank_gunner_uses_high_explosive_on_a_gun():
    from fow.data.vehicles import VEHICLES
    g = field()
    sherman = Vehicle("m4", "allies", "usa", 20, 20, 0)
    gun = next(vid for vid, vt in VEHICLES.items() if vt.vtype == "atgun" and "germany" in vt.nations)
    pak = Vehicle(gun, "axis", "germany", 40, 20, 4)
    assert AI.vehicle_choose_target(g, sherman, [pak]) == (pak, "he")
    sherman.he = 0
    tgt, ammo = AI.vehicle_choose_target(g, sherman, [pak])
    assert ammo != "he"


def test_a_man_with_a_charge_runs_at_the_tank_instead_of_raising():
    from fow.data.items import ITEMS
    g = field()
    _sq, a = a_section(g)
    tid = next(k for k, t in ITEMS.items() if t.kind == "grenade" and t.gtype in ("at", "molotov"))
    assert a.add_item(Item(tid)) is not None
    tiger = Vehicle("tiger", "axis", "germany", a.x, a.y + 8, 0)
    d0 = AI.dist(a, tiger)
    assert AI.assault_tank(g, a, [tiger])           # (it used to hand best_step a bare point and blow up)
    assert AI.dist(a, tiger) < d0
    assert AI.assault_munition(g, a) is not None    # (and he has not thrown it from out there)


# ------------------------------------------------------------------ fire control
def test_hold_fire_binds_the_flamethrower_and_the_mortar():
    g = field()
    sq, _ = a_section(g, 2)
    flamer = man(g, 30, 22, role="flamethrower", squad=sq)
    tube = man(g, 30, 24, role="mortarman", squad=sq)
    assert flamer.weapon.t.cat == "flamer" and tube.weapon.t.cat == "mortar" and tube.ammo_for(tube.weapon)
    near = enemy(g, 36, 22)                         # in the flamethrower's reach, outside self-defence range
    far = enemy(g, 30, 24 + tube.weapon.t.min_rng + 4)
    sq.order.roe = "hold"
    assert AI.roe_allows(g, flamer, near) is False
    assert AI.flamer_act(g, flamer, [near], sq) is None
    assert AI.mortar_act(g, tube, [far], sq) is None
    assert flamer.fired_turn != g.turn and tube.fired_turn != g.turn
    sq.order.roe = "free"                           # (and told they may, both do)
    assert AI.flamer_act(g, flamer, [near], sq) and flamer.fired_turn == g.turn
    assert AI.mortar_act(g, tube, [far], sq) and tube.fired_turn == g.turn


def test_an_escort_does_not_wait_for_ever_on_a_prisoner_who_cannot_come():
    g = field()
    a = man(g, 30, 20)
    g.brains[a.side].update(force=True)
    pw = enemy(g, 40, 20)
    pw.state = "surrendered"
    a.ai["escort_prisoner"] = pw.id
    assert AI.prisoner_escort_act(g, a) and a.ai["escort_prisoner"] == pw.id      # (he gives him a moment)
    a.ai["escort_wait"] = g.turn - 500
    assert AI.prisoner_escort_act(g, a) is None and "escort_prisoner" not in a.ai
    a.ai["escort_prisoner"] = pw.id
    pw.body.hp["l_leg"] = pw.body.hp["r_leg"] = 0
    assert pw.downed
    assert AI.prisoner_escort_act(g, a) is None and "escort_prisoner" not in a.ai
    assert pw.ai.get("pw_order") == "stay"


# ------------------------------------------------------------------ the drills do what their cards say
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
    g = field()
    sq, _ = a_section(g)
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
    g = field()
    sq, _ = a_section(g)
    anc = sq.anchor()
    sq.order = doctrine.make(g, "auftragstaktik", (anc[0] + 15, anc[1]), sq)
    AI.squad_update(g, sq)
    it = sq.rep["intent"]
    assert it["mission"] == "seize" and it["freedom"] == "free" and tuple(it["target"]) == (anc[0] + 15, anc[1])


def test_break_contact_falls_back_on_the_point_not_the_map_edge():
    from fow import doctrine
    g = field()
    sq, a = a_section(g)
    home = g.brains[sq.side].home
    point = (a.x, a.y + 8) if home[a.x, a.y + 8] > home[a.x, a.y] else (a.x, a.y - 8)     # (away from the rear)
    sq.order = doctrine.make(g, "break_contact", point, sq)
    sq.state = "retreat"
    sq.rph = [a.id % 2, g.turn]                    # (his half is the one moving)
    for _ in range(6):
        AI.retreat_act(g, a, [])
    assert a.active                                # (still on the field)
    assert max(abs(a.x - point[0]), abs(a.y - point[1])) <= 3


def test_fire_and_movement_bounds_and_a_storm_party_goes_in():
    from fow import doctrine
    from fow.brain import Contact
    g = field()
    sq, _ = a_section(g)
    anc = sq.anchor()
    brain = g.brains[sq.side]
    for k in range(3):
        brain.contacts[-900 - k] = Contact(-900 - k, anc[0] + 10 + k, anc[1], g.turn, "mg" if k == 0 else "inf")
    # (a sergeant who has read it right: what the section then does is the drill's doing, not a blunder's)
    sq.rep["mind"] = dict(q=6.0, err=None, fire=True, smoke=False, until=g.turn + 600, leader=sq.leader.id,
                          player=False)
    sq.order = AI.Order("attack", target=(anc[0] + 30, anc[1]), issued=g.turn)
    assert {AI.decide_engagement(g, sq) for _ in range(40)} == {"engaged"}       # no drill: a base of fire first
    sq.rep.pop("fight", None)
    sq.order = doctrine.make(g, "fire_and_movement", (anc[0] + 30, anc[1]), sq)
    assert {AI.decide_engagement(g, sq) for _ in range(40)} <= {"bound", "assault"}
    sq.order = doctrine.make(g, "stoss", (anc[0] + 30, anc[1]), sq)
    assert {AI.decide_engagement(g, sq) for _ in range(10)} == {"assault"}


def test_the_commonwealth_leader_can_reach_for_bite_and_hold(monkeypatch):
    from fow import doctrine, skills
    g = field()
    sq, _ = a_section(g)
    monkeypatch.setattr(skills, "level", lambda a, k: 6.0)
    reach = lambda: {doctrine.ai_choice(g, sq, "attack", roll=k / 50) for k in range(50)}      # noqa: E731
    assert reach() == {"fire_and_movement", None}
    sq.nation = "uk"
    assert reach() == {"fire_and_movement", "bite_and_hold", None}


def test_the_plans_orders_carry_the_armys_drills_without_touching_the_dice(monkeypatch):
    from fow import doctrine, plan, skills
    g = field()
    objective(g, 50, 20)
    sq, _ = a_section(g)
    sq.nation = "germany"
    monkeypatch.setattr(skills, "level", lambda a, k: 7.0)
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


def test_an_officers_own_banzai_waits_until_they_have_met_the_enemy():
    from fow import doctrine
    g = field()
    sq, _ = a_section(g)
    sq.nation = "japan"
    sq.last_contact = g.turn - 150
    o = doctrine.make(g, "banzai", None, sq)
    o.kind, o.obj, o.src = "attack", None, "ai"
    o.target = (50, 20)
    sq.order = o
    sq.state = "advance"
    AI.squad_update(g, sq)
    assert sq.state != "banzai"
    sq.order.src = "player"                            # yours goes when you say so
    AI.squad_update(g, sq)
    assert sq.state == "banzai"


def test_an_order_whose_objective_number_has_gone_does_not_stop_the_commander():
    from fow.commander import commander_update
    g = field()
    objective(g, 50, 20)
    sq, _ = a_section(g)
    sq.order = AI.Order("defend", obj=8, radius=6, issued=g.turn)
    commander_update(g, sq.side)
    assert sq.order.obj in (None, 0)


# ------------------------------------------------------------------ houses and menus
def test_a_storey_tile_belongs_to_the_house_whose_floor_it_is():
    """Two houses whose boxes overlap: the one drawn last used to own every tile of the overlap, and the
    upstairs of the other read as air."""
    import numpy as np
    g = field()
    m = g.map
    a_rect, b_rect = (20, 20, 8, 8), (26, 20, 8, 8)            # (two columns shared)
    m.buildings = [a_rect + ("house",), b_rect + ("house",)]
    m.storeys = {a_rect: 3, b_rect: 2}
    fl = T.ID["floor_stone_up"]
    pa = {1: np.full((8, 8), fl, np.uint16), 2: np.full((8, 8), fl, np.uint16)}
    pb = {1: np.zeros((8, 8), np.uint16)}
    pb[1][2:, :] = fl                                          # (its own floor starts past the shared wall)
    m.storey_plan = {a_rect: pa, b_rect: pb}
    assert F.tile_at(m, 26, 24, 1) is not None                 # A's floor, inside B's box
    assert F.tile_at(m, 27, 24, 2) is not None                 # A's second floor, where B has none
    assert F.tile_at(m, 30, 24, 1) is not None                 # B's own floor
    assert F.tile_at(m, 30, 24, 2) is None                     # and nothing above it
    assert m.building_at(26, 24, 1)[0] == a_rect and m.building_at(30, 24, 1)[0] == b_rect
    m.buildings.reverse()                                      # (the frame moved: they are listed the other way round)
    m.__dict__.pop("_bidx", None)
    assert F.tile_at(m, 26, 24, 1) is not None and F.tile_at(m, 27, 24, 2) is not None


def test_the_dig_menu_opens_and_draws():
    """Its options carried a sentence where the popup wants a colour, and drawing it raised."""
    import tcod
    from fow.constants import SCREEN_H, SCREEN_W
    g = field()
    ps = play(g)
    ps.cmd_dig()
    assert ps.popups and all(o[2] is None or not isinstance(o[2], str) for o in ps.popups[-1].options)
    ps.render(tcod.console.Console(SCREEN_W, SCREEN_H, order="F"))
