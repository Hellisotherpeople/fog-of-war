"""What the audit left for a decision, decided: each test pins the call that was made.

    python -m pytest -q tests/test_audit_leftovers.py
"""
from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_smoke import Game  # establishes isolated saves and dummy SDL drivers

from fow import floors as F
from fow import tiles as T
from fow.constants import other_side
from fow.streaming import ensure


def world(theatre="bocage44", nation="usa", scenario="front", seed=9, **setup):
    g = Game(theatre, nation, seed=seed, setup=dict(battlefield="standard", scenario=scenario, **setup))
    return g, ensure(g)


def field(theatre="bocage44", nation="usa", seed=4, **setup):
    return Game(theatre, nation, seed=seed, setup=dict({"battlefield": "standard", "seamless": False}, **setup))


def run(g, turns):
    for _ in range(turns):
        g.player.moves = 0
        g.world_turn()


def put(g, a, x, y, z=0):
    g.pop_actor_at(a)
    a.x, a.y, a.z = x, y, z
    g.set_actor_at(a)


# ------------------------------------------------------------------ 1. the men behind the wire
def test_camp_prisoners_are_prisoners_and_nobody_shoots_them():
    g, land = world(scenario="pow_guard", seed=1)
    held = [a for a in g.actors if a.ai.get("camp_prisoner")]
    assert len(held) >= 8
    # hands up, disarmed: not a target, not a contact, not a man who holds ground or counts as strength
    assert all(a.state == "surrendered" and not a.active and a.weapon is None for a in held)
    enemy = other_side(g.player.side)
    assert all(a.squad is None for a in held)                # (no squad: no strength on anybody's staff map)
    start = [a.pos for a in held]
    run(g, 150)
    assert all(a.alive for a in held), "eleven of twelve were shot by their own guards' side"
    assert not any(a.id in g.brains[g.player.side].contacts for a in held)
    camp = (g.camp["x"], g.camp["y"])
    assert all(o.owner != enemy for o in g.map.objectives if math.dist((o.x, o.y), camp) <= 40)
    assert any(a.pos != s for a, s in zip(held, start))      # (and they still mill about inside the wire)
    x0, y0, w, h = g.camp["rect"]
    assert all(x0 <= a.x <= x0 + w and y0 <= a.y <= y0 + h for a in held)


# ------------------------------------------------------------------ 2. an attack has something to take
def test_an_attack_ordered_before_the_front_forms_is_a_counter_attack_on_their_lodgement():
    for sid in ("assault", "crossing", "village_fight", "mine_sweep"):
        g = Game("sicily43", "italy", seed=1, setup=dict(battlefield="standard", scenario=sid))
        p = g.player
        assert g.mission["kind"] == "take"
        theirs = [o for o in g.map.objectives if o.owner == other_side(p.side)]
        assert theirs, f"{sid}: every objective was the attacker's own before he had moved"
        assert g.sector.control == other_side(p.side)
    # (and the counter-attack walks down to the beach: only the side that came by sea is in boats)
    g = Game("sicily43", "italy", seed=1, setup=dict(battlefield="standard", scenario="assault"))
    assert g.attacker == g.player.side and g.att_edge != g.sector.sea_edge
    assert not any(v.side == g.player.side and v.vid == "lcvp" for v in g.vehicles)


# ------------------------------------------------------------------ 3-5. upstairs
def men(g):
    p = g.player
    foe = next(a for a in g.actors if a.side != p.side and a.vehicle is None)
    mates = [a for a in g.actors if a.side == p.side and a is not p and a.vehicle is None]
    return p, foe, mates


def sill(g, keys=("upper_window", "upper_window_broken"), street=0):
    """An upper window, the floor cell inside it, and (if asked) a clear street outside: (window, floor, street cells)."""
    m = g.map
    for b in m.buildings:
        rect = tuple(b[:4])
        if F.plan(m, rect, 1) is None:
            continue
        x0, y0, bw, bh = rect
        for x in range(x0, x0 + bw):
            for y in range(y0, y0 + bh):
                d = F.tile_at(m, x, y, 1)
                if d is None or d.key not in keys:
                    continue
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    inner = F.tile_at(m, x - dx, y - dy, 1)
                    if inner is None or not inner.walk or inner.key.startswith(("floor_hole", "stairwell")):
                        continue
                    cells = [(x + dx * k, y + dy * k) for k in range(1, street + 1)]
                    if all(m.in_bounds(*c) and m.walk[c] and T.COVER[m.t[c]] == 0 and m.building_at(*c) is None
                           and c not in g.soldier_at and c not in g.vehicle_at for c in cells):
                        return (x, y), (x - dx, y - dy), cells
    raise AssertionError("no upper window like that on this map")


def test_a_man_upstairs_can_step_up_to_the_window_and_stays_in_the_room():
    from fow import actions as A
    g = field()
    p, foe, _ = men(g)
    (wx, wy), (fx, fy), _ = sill(g)
    assert not T.WALK[F.tile_at(g.map, wx, wy, 1).id]          # (no boot goes through it on the ground)
    assert F.walkable(g.map, wx, wy, 1) and F.floor_under(g.map, wx, wy, 1)
    for a in (p, foe):                                       # the same rule for the player and everyone else
        put(g, a, fx, fy, 1)
        for _ in range(30):                                  # (he used to fall out of it one time in eight)
            assert A.move(g, a, wx - fx, wy - fy)
            assert a.pos == (wx, wy) and a.z == 1 and g.actor_at(wx, wy, 1) is a
            assert A.move(g, a, fx - wx, fy - wy) and a.pos == (fx, fy) and a.z == 1
        put(g, a, 2, 2, 0)
    assert F.step_path(g, put(g, p, fx, fy, 1) or p, wx, wy) and p.pos == (wx, wy)
    assert not hasattr(F, "move_z")
    # and out over the sill is his own decision
    g.pop_actor_at(g.soldier_at.get((wx, wy)) or p)
    put(g, p, wx, wy, 1)
    assert A.climb(g, p, -1) and p.z == 0 and p.pos == (wx, wy)


def test_flame_and_rockets_reach_the_upper_window():
    from fow import combat as C
    from fow.entities import Item
    g = field()
    p, foe, mates = men(g)
    (wx, wy), _, cells = sill(g, street=6)
    put(g, foe, wx, wy, 1)
    sx, sy = cells[3]
    put(g, p, sx, sy, 0)
    w = Item("m2_flamer")
    hp = sum(foe.body.hp.values())
    for _ in range(6):                                       # (the jet wanders a little)
        w.loaded = 5
        C.fire_flamer(g, p, w, wx, wy)
    assert foe.body.burning or not foe.alive or sum(foe.body.hp.values()) < hp, "the man at the upper window was immune"
    # a rocket at him bursts on his storey
    g2 = field()
    p, foe, mates = men(g2)
    (wx, wy), _, cells = sill(g2, street=6)
    put(g2, foe, wx, wy, 1)
    put(g2, p, *cells[5], 0)
    w = Item("bazooka")
    seen = []
    real = C._explode
    C._explode = lambda game, x, y, *a, **k: seen.append((x, y, k.get("z")))
    try:
        for _ in range(8):
            w.loaded = 1
            C.fire_launcher(g2, p, w, wx, wy, foe)
    finally:
        C._explode = real
    assert (wx, wy, 1) in seen


def test_a_rocket_from_the_back_of_his_own_carrier_clears_it():
    from fow import combat as C
    from fow.entities import Item
    g = field()
    p, foe, _ = men(g)
    v = next((v for v in g.vehicles if not v.dead and len(v.cells()) > 1), None) or next(v for v in g.vehicles if not v.dead)
    cells = list(v.cells())
    g.pop_actor_at(p)
    p.x, p.y = cells[0]
    p.vehicle = v
    far = max(cells, key=lambda c: math.dist(c, p.pos))
    tx, ty = p.x + (far[0] - p.x) * 6 or p.x + 6, p.y + (far[1] - p.y) * 6
    w = Item("bazooka")
    hit = []
    real = C.hit_vehicle
    C.hit_vehicle = lambda game, veh, *a, **k: hit.append(veh)
    try:
        for _ in range(6):
            w.loaded = 1
            C.fire_launcher(g, p, w, tx, ty)
    finally:
        C.hit_vehicle = real
    assert v not in hit


def test_a_floor_between_two_men_is_a_floor():
    from fow import melee as M
    from fow import senses as S
    g = field()
    p, foe, mates = men(g)
    m = g.map
    # an inside cell upstairs, well away from the stairs, with a man on the ground right under it
    spot = None
    for b in m.buildings:
        rect = tuple(b[:4])
        if F.plan(m, rect, 1) is None:
            continue
        st = F._stairs_in(m, rect)
        x0, y0, bw, bh = rect
        for x in range(x0 + 1, x0 + bw - 1):
            for y in range(y0 + 1, y0 + bh - 1):
                if F.floor_under(m, x, y, 1) and m.walk[x, y] and (st is None or math.dist((x, y), st) > 3) and \
                        F.tile_at(m, x, y, 1).key != "stairwell" and not T.WINDOW[m.t[x, y]]:
                    spot = (x, y)
    assert spot
    x, y = spot
    put(g, foe, x, y, 1)
    put(g, p, x, y, 0)
    assert not S.can_detect(g, p, foe) and not S.can_detect(g, foe, p)      # (arm's length, and a ceiling)
    g.player_fov()
    assert not S.player_can_see_actor(g, foe)
    hp = dict(foe.body.hp)
    for _ in range(10):
        M._attack(g, p, foe)
    assert foe.body.hp == hp and not foe.body.wounds
    # a clinch does not hold through the floor either
    p.ai["grapple"], foe.ai["grapple"] = foe.id, p.id
    assert M.grappling(g, p) is None and "grapple" not in p.ai


def test_a_man_who_falls_onto_an_occupied_upper_floor_does_not_write_the_other_out():
    g = field()
    p, foe, mates = men(g)
    m = g.map
    for b in m.buildings:
        rect = tuple(b[:4])
        if F.plan(m, rect, 2) is None:
            continue
        x0, y0, bw, bh = rect
        cells = [(x, y) for x in range(x0 + 1, x0 + bw - 1) for y in range(y0 + 1, y0 + bh - 1)
                 if F.floor_under(m, x, y, 1) and F.tile_at(m, x, y, 2) is not None]
        if cells:
            break
    else:
        raise AssertionError("no three-storey house on this map")
    x, y = cells[0]
    put(g, foe, x, y, 1)
    put(g, p, x, y, 2)
    F.fall(g, p)
    assert g.actor_at(foe.x, foe.y, 1) is foe and foe.pos == (x, y)
    assert g.actor_at(p.x, p.y, p.z) is p and (p.pos, p.z) != (foe.pos, foe.z)


# ------------------------------------------------------------------ 6-8. the war beyond the circle
def inside_circle(g, land, pos):
    return math.dist(pos, g.player.pos) <= land.radius


def stride(g, land, dx, dy=0):
    """The player some way off, and the window rebuilt round him."""
    g.remove_from_map(g.player)
    g.player.x += dx
    g.player.y += dy
    land.refresh(g, force=True)


def test_mortars_are_where_the_order_of_battle_puts_them():
    g, land = world(seed=9)
    spare = lambda: [sq for sq in land.squads.values() if sq.kind == "mortar" and getattr(sq, "no_count", False)]
    assert len(spare()) <= 2                    # (the platoon of the sector the game began in, a side)
    for _ in range(3):
        stride(g, land, 150)                    # new ground is made as he goes: it brings no platoon of its own
    assert len(spare()) <= 2
    assert [sq for sq in land.squads.values() if sq.kind == "mortar"]


def test_the_observer_reports_what_the_guns_really_did():
    from collections import Counter
    g, land = world(seed=9)
    st, fires = g.strategic, g.support.fires
    side = g.player.side
    enemy = other_side(side)
    b = next(b for b in fires.batteries if b.side == side)
    seen = 0
    for key, units in land.sector_units(g).items():
        if key not in st.materialized or not sum(units[enemy].values()):
            continue
        before = Counter(units[enemy])
        report = fires._sector_effect(g, b, dict(target=("sector", key, None), weight=300.0))
        after = Counter(land.sector_units(g)[key][enemy])        # (what the next tick will count there)
        lost = before - after
        assert (report == "no observed effect") == (not lost), (key, report, lost)
        if lost:
            seen += 1
            assert Counter(st.at(*key).units[enemy]) == after    # the counter and the men agree
            assert ("infantry section" in report) == bool(lost["inf"])
    assert seen


def test_help_from_the_rear_starts_inside_the_simulated_circle():
    from fow import counterintel, medevac
    g, land = world(seed=9, reality_radius=120)
    p = g.player
    for r in list(getattr(g.map, "gen_positions", []) or []):
        if r.get("kind") == "aid":
            r["destroyed"] = True                 # no aid post: the bearers come up from the rear
    src, where = medevac._source(g, p.side)
    assert where == "the rear" and inside_circle(g, land, src)
    spot = []
    real = counterintel.checkpoint
    counterintel.checkpoint = lambda game, side, pos: spot.append(pos) or real(game, side, pos)
    try:
        counterintel.state(g, p.side)["reports"].append(dict(at=g.turn, pos=p.pos, weight=30, what="a stranger"))
        counterintel.investigate(g, p.side)
    finally:
        counterintel.checkpoint = real
    assert spot and inside_circle(g, land, spot[0])


def test_an_attack_into_the_next_sector_walks_there():
    from fow.game import EDGE_VEC
    g, land = world(seed=9)
    p = g.player
    side = p.side
    here = (g.sector.x, g.sector.y)
    for edge, (dx, dy) in EDGE_VEC.items():
        dst = (here[0] + dx, here[1] + dy)
        if g.strategic.at(*dst) is not None and dst in land.maps:
            break
    before = {sq.id: sq.order for sq in g.squads}
    g._sally(side, dst, edge)
    sent = [sq for sq in g.squads if sq.order is not before.get(sq.id)]
    assert sent
    x0, y0 = dst[0] * land.w - land.origin[0], dst[1] * land.h - land.origin[1]
    for sq in sent:
        assert land.squad_key(sq) == here and not sq.__dict__.get("sally")
        assert sq.order.kind == "attack"
        tx, ty = sq.order.target
        assert x0 <= tx < x0 + land.w and y0 <= ty < y0 + land.h     # into the next sector, not to a map edge
    run(g, 6)
    g._sally_tick()
    assert all(a.state != "departed" for sq in sent for a in sq.members)


# ------------------------------------------------------------------ 9-12. small truths
def test_a_captured_paper_is_read_on_the_map_as_it_lies_now():
    from fow import logistics
    from fow.entities import Item
    from fow.intelligence import map_origin
    g, land = world(seed=9)
    p = g.player
    enemy = other_side(p.side)
    it = Item("notebook")
    it.data = dict(side=enemy, unit="an enemy company", written=g.turn, map_origin=map_origin(g),
                   positions=[(987654, p.x + 10, p.y)])
    stride(g, land, 150)                                      # the window moves; the pencil marks do not
    logistics.turn_in_papers(g, p, it)
    c = g.brains[p.side].contacts[987654]
    assert (c.x, c.y) == (p.x - 150 + 10, p.y)


def test_the_warning_is_of_the_weather_that_is_coming():
    from fow import weather, weather_director
    g = field()
    w = weather.state(g)
    for now, nxt, warned in (("clear", "storm", True), ("storm", "clear", False), ("rain", "rain", False)):
        g.weather = w["kind"] = now
        w["coming"] = nxt
        g.turn = (g.turn // 60 + 1) * 60
        w["next"], w["last"] = g.turn + 300, g.turn
        weather_director.state(g)["front"] = None
        g.messages.clear()
        weather_director.tick(g)
        said = [m.text for m in g.messages if m.text in weather_director.WARN.get(nxt, ())]
        assert bool(said) == warned, (now, nxt, [m.text for m in g.messages])
        g.turn = w["next"]
        weather.tick(g)
        assert g.weather == nxt                               # and what was forecast is what arrives
    # asked early or not at all, the weather's own sequence of draws is the same
    a, b = field(seed=11), field(seed=11)
    seq = []
    for g2, look in ((a, True), (b, False)):
        w = weather.state(g2)
        out = []
        for _ in range(6):
            if look:
                weather.coming(g2)
            g2.turn = w["next"]
            weather.tick(g2)
            out.append((g2.weather, w["next"], round(w["intensity"], 6), g2.wind))
        seq.append(out)
    assert seq[0] == seq[1]


def test_a_step_over_a_sector_line_buys_no_quiet():
    from fow import threat
    g, land = world(seed=9)
    t = threat._state(g)
    t["last"] = g.turn - 200
    key = t["sector"]
    for _ in range(4):
        stride(g, land, 60)
        if (g.sector.x, g.sector.y) != key:
            break
    assert (g.sector.x, g.sector.y) != key
    assert threat._state(g)["last"] == g.turn - 200


def test_a_run_code_reads_however_it_was_typed():
    from fow import runcode
    code = runcode.make(5, "bocage44", "usa", None, dict(scenario="assault", battlefield="standard"))
    want = runcode.parse(code)
    assert want and want["seed"] == 5
    body = code[4:]
    for typed in (code.lower(), "FOW " + body, "fow " + body.lower().replace("-", " "), "FOW" + body.replace("-", ""),
                  "  fow-" + body + "  ", code.replace("0", "O").replace("1", "l")):
        assert runcode.parse(typed) == want, typed
        assert runcode.looks_like(typed)
    assert runcode.parse(code[:-1] + ("A" if code[-1] != "A" else "B")) is None      # (a typo is still a typo)


# ------------------------------------------------------------------ 13. the works
def test_sappers_do_not_wait_at_an_empty_dump_for_ever():
    from test_command_realism import scene, soldier
    from fow import fieldworks as W
    from fow.sustain import stores
    for automatic in (True, False):
        g = scene()
        a = soldier(g, 20, 20)
        sq = a.squad
        before = sq.order
        g.map.gen_positions = [dict(kind="depot", side=a.side, x=20, y=20)]
        stores(g.sector, a.side)["materials"] = 0
        assert W.assign(g, sq, "sandbags", (26, 20), automatic=automatic)[0]
        p = W.projects(g)[0]
        for _ in range(W.STALL // 60 + 3):
            W.act(g, a, [])
            g.turn += 60
        if automatic:
            # the staff's own idea: given up, and the squad is a squad again
            assert p["status"] == "cancelled" and "construction" not in sq.rep and sq.order is before
            assert W.act(g, a, []) is None
        else:
            # the player's order: they wait, and say why
            assert p["status"] == "waiting for material stores" and sq.rep.get("construction") == p["id"]
            assert W.act(g, a, []) == 100


def test_a_dead_work_party_is_struck_off():
    from test_command_realism import scene, soldier
    from fow import fieldworks as W
    from fow.sustain import stores
    g = scene()
    a = soldier(g, 20, 20)
    mate = soldier(g, 21, 20, role="rifleman")
    sq = a.squad
    mate.squad.members = []
    mate.squad = sq
    sq.members.append(mate)
    before = sq.order
    g.map.gen_positions = [dict(kind="depot", side=a.side, x=20, y=20)]
    stores(g.sector, a.side)["materials"] = 2
    assert W.assign(g, sq, "wall", (26, 20))[0]
    a.body.dead = True                                       # the one engineer
    g.turn = (g.turn // 120 + 1) * 120
    W.tick(g)
    assert W.projects(g)[0]["status"] == "cancelled"
    assert "construction" not in sq.rep and sq.order is before


# ------------------------------------------------------------------ 14. the workshop and the truck
def a_tank(g):
    v = next(v for v in g.vehicles if v.side == g.player.side and not v.dead and v.vt.vtype == "tank")
    v.ai.pop("to_repair", None)
    v.player_crewed = False
    v.squad.last_contact = -9999
    v.fired_turn = -9999
    v.visible = []
    return v


def test_an_order_given_after_she_set_off_for_the_workshop_stands():
    from fow import maintenance, vdamage
    from fow.ai import Order
    g = Game("bocage44", "usa", "rifleman", seed=4, setup={"battlefield": "standard"})
    v = a_tank(g)
    v.parts["gun"] = vdamage.OUT
    pool = (min(g.map.w - 3, v.x + 30), min(g.map.h - 3, v.y + 2))
    g.map.gen_positions.append(dict(kind="motor_pool", side=v.side, x=pool[0], y=pool[1],
                                    rect=(pool[0] - 3, pool[1] - 3, 7, 7)))
    maintenance._seek_repair(g, v)
    assert v.ai.get("to_repair") == pool and v.squad.order.target == pool
    g.turn += 30
    mine = v.squad.order = Order("move", target=(v.x - 20, v.y), radius=4, issued=g.turn, src="player")
    for _ in range(5):
        g.turn += 5
        maintenance._seek_repair(g, v)
    assert v.squad.order is mine and v.ai.get("to_repair") is None


def test_a_tank_whose_truck_is_gone_stops_waiting_for_it():
    from fow import maintenance
    g = Game("bocage44", "usa", "rifleman", seed=4, setup={"battlefield": "standard"})
    v = a_tank(g)
    for t in g.vehicles:
        t.ai.pop("cargo", None)
        t.ai.pop("belt_cargo", None)
    truck = next(t for t in g.vehicles if t.side == v.side and t is not v and not t.dead)
    real = maintenance.is_supply_truck
    maintenance.is_supply_truck = lambda t: t is truck and not t.dead
    try:
        truck.x, truck.y = v.x + 40, v.y
        v.ap = v.he = 0
        assert maintenance.low_on_ammo(v)
        maintenance._seek_supply(g, v)
        assert v.squad.order.kind == "resupply" and v.ai.get("to_truck") == truck.id
        truck.dead = True
        maintenance._seek_supply(g, v)
        assert v.squad.order.kind == "hold" and v.ai.get("to_truck") is None
    finally:
        maintenance.is_supply_truck = real


# ------------------------------------------------------------------ 15-16. relief, the lull, sleep, the table
def test_a_relief_is_made_in_a_lull_not_under_fire():
    from test_audit_systems import scene, more
    from fow import ai as AI, rear_cycle as RC
    g, sq, lead, helper = scene()
    more(g, sq, 3)
    fresh = AI.Squad(lead.side, 'usa', 'rifle', 'Fresh section')
    fresh.order = AI.Order('hold', target=(20, 30))
    fresh.initial, fresh.last_contact = 8, g.turn - 1000
    more(g, fresh, 8, x0=20, y0=30)
    fresh.leader = fresh.members[0]
    g.squads.append(fresh)
    sq.initial, sq.morale = 12, 60
    sq.last_contact = g.turn - (RC.ROTATE_LULL - 60)          # shot at fourteen minutes ago: they hold
    RC.rotate(g)
    assert "relieved_by" not in sq.rep
    sq.last_contact = g.turn - (RC.ROTATE_LULL + 60)          # quiet a quarter of an hour: now
    RC.rotate(g)
    assert sq.rep.get("relieved_by") == fresh.id


def test_one_man_down_far_away_does_not_set_every_lull_to_dressing_him():
    from test_audit_systems import scene, more
    from test_squadcare import hurt
    from fow import consolidate as CO
    from fow.entities import Actor
    g, sq, lead, helper = scene()
    more(g, sq, 2)
    far = Actor('usa', 'rifleman', 0, 'Private Far', lead.x + CO.RADIUS + 12, lead.y)
    far.body.hp["l_leg"] = 0
    g.actors.append(far)
    assert far.downed and far.side == sq.side
    CO.begin(g, sq)
    assert not any(m.ai.get("after", ("",))[0] == "dress" for m in sq.members)
    CO.end(g, sq)
    g.turn += 5000
    sq.rep.pop("consolidated", None)
    far.x = lead.x + 5                                          # (on their own ground he is theirs to see to)
    CO.begin(g, sq)
    assert any(m.ai.get("after", ("",))[0] == "dress" for m in sq.members)


def test_a_prisoner_or_a_man_shot_down_wakes_nobody():
    from test_audit_systems import scene
    from fow import sleep as SL
    from fow.entities import Actor
    g, sq, lead, helper = scene()
    foe = Actor('germany', 'rifleman', 0, 'Schmidt', helper.x + 4, helper.y)
    foe.side = 'axis' if g.player.side == 'allies' else 'allies'
    g.actors.append(foe)
    g.soldier_at = {a.pos: a for a in g.actors if a.alive}
    g._arr_turn = -1

    def sleeps():
        helper.ai["sleeping"] = dict(stage=1, since=g.turn, entered=g.turn, quality=0.5)
        helper.suppression, helper.hit_turn = 0, -999
        g._arr_turn = -1
        SL.act(g, helper)
        return helper.ai.get("sleeping") is not None

    assert not sleeps()                                         # a man on his feet at four paces
    foe.state = "surrendered"
    assert sleeps()
    foe.state = "ok"
    foe.body.hp["l_leg"] = foe.body.hp["r_leg"] = 0
    assert foe.downed and sleeps()


def test_plasma_does_not_bring_a_man_round_on_the_table():
    from test_audit_systems import scene
    from fow import medical as MED
    from fow.entities import Item
    g, sq, lead, helper = scene()
    lead.role = "medic"
    assert lead.add_item(Item("plasma")) is not None and lead.add_item(Item("plasma")) is not None
    b = helper.body
    b.blood = 3000
    helper.ai["surgery"] = dict(by=lead.id, start=g.turn, end=g.turn + 900)
    b.unconscious = 930
    MED._first_aid(g, lead, helper)
    assert b.unconscious == 930 and b.blood > 3000
    helper.ai.pop("surgery")
    b.blood = 3000
    MED._first_aid(g, lead, helper)
    assert b.unconscious == 310                                 # (shock is another matter: the plasma does that)


# ------------------------------------------------------------------ 17. barrels and saves
def test_a_barrel_cools_in_the_pack_as_well_as_in_the_hands():
    import pickle
    from fow import combat as C
    from fow.entities import Item
    g = field()
    p = g.player
    w = Item("bar")
    assert w.t.heat > 0
    if p.weapon is not None:
        p.remove_item(p.weapon)
    assert p.add_item(w) is not None and p.wield(w)
    for _ in range(4):
        w.loaded, w.jammed = max(1, w.t.mag), False
        C.fire_weapon(g, p, w, p.x + 8, p.y, None)
    hot = w.heat
    assert hot > 0 and sum(1 for x in g.hot_guns if x is w) == 1
    p.weapon = None                                           # slung: nobody is holding it
    g = pickle.loads(pickle.dumps(g))                         # (and the list survives a save)
    w = g.hot_guns[0]
    run(g, 3)
    assert 0 <= w.heat < hot
    run(g, int(hot / 1.5) + 2)
    assert w.heat == 0 and all(x is not w for x in g.hot_guns)
    # a save from before the list: the hot ones are found once
    del g.__dict__["hot_guns"]
    w.heat = 30.0
    g.player.add_item(w) if w not in g.player.inv else None
    g._migrate_save()
    assert any(x is w for x in g.hot_guns)


def test_the_save_is_whole_before_it_is_forced_to_disk():
    import gzip
    import os
    import pickle
    import tempfile
    g = field()
    path = os.path.join(tempfile.mkdtemp(), "whole.pkl")
    seen = []
    real = os.fsync

    def fsync(fd):
        with gzip.open(path + ".tmp", "rb") as f:             # (a missing trailer reads as a truncated stream)
            seen.append(isinstance(pickle.load(f), Game))
        return real(fd)

    os.fsync = fsync
    try:
        g.save(path)
    finally:
        os.fsync = real
    assert seen == [True]
    assert Game.load(path).player.name == g.player.name


def test_any_kind_of_damage_falls_back_to_the_copy():
    import gzip
    import os
    import pickle
    import tempfile
    g = field()
    path = os.path.join(tempfile.mkdtemp(), "audit.pkl")
    g.save(path)
    g.save(path)
    assert os.path.exists(path + ".bak")
    for junk in (b"cfow.no_such_module\nNothing\n.",          # a class that isn't there
                 pickle.dumps({"not": "a game"}),              # a pickle of something else
                 b"\x80\x05h\x07."):                           # a memo slot that was never written
        with gzip.open(path, "wb") as f:
            f.write(junk)
        g2 = Game.load(path)
        assert g2.__dict__.get("_recovered") and g2.player.name == g.player.name
    os.remove(path + ".bak")
    with gzip.open(path, "wb") as f:
        f.write(b"cfow.no_such_module\nNothing\n.")
    try:
        Game.load(path)
    except Exception:
        pass
    else:
        raise AssertionError("a damaged save with no copy behind it loaded")


# ------------------------------------------------------------------ 18. the column of prisoners
def test_a_column_of_prisoners_gets_down_the_road():
    from fow import rear
    g = Game("bocage44", "usa", seed=1, setup=dict(battlefield="standard", scenario="pow_guard", seamless=False))
    side = g.player.side
    kinds = dict(rear.KINDS)
    try:
        for k in rear.KINDS:
            rear.KINDS[k] = 1 if k == "prisoners" else 0
        sq = rear._launch(g, side, "N", "S")
    finally:
        rear.KINDS.update(kinds)
    info = sq.convoy
    rear._state(g)["next"] = {s: 10 ** 9 for s in ("allies", "axis")}      # (one column on the road, to watch)
    held = [a for a in g.actors if a.id in set(info["pw_ids"])]
    assert len(held) >= 4 and all(a.state == "surrendered" for a in held)
    start = [a.pos for a in held]
    run(g, 300)
    far = [math.dist(a.pos, s) for a, s in zip(held, start) if a.state == "surrendered" and a.alive]
    gone = [a for a in held if a.state == "departed"]
    # (boxed in by its own prisoners at the start line, the escort made twenty tiles in twenty minutes)
    assert gone or (far and sorted(far)[len(far) // 2] > 40), (far, len(gone))
    run(g, 500)
    assert all(a.state == "departed" or not a.alive or a not in g.actors or
               math.dist(a.pos, s) > 60 for a, s in zip(held, start))


# ------------------------------------------------------------------ 19. a leader who has put his hands up
def test_a_surrendered_leader_leads_nobody():
    import importlib.util
    from fow import ai as AI
    spec = importlib.util.spec_from_file_location(
        "longplay", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "longplay.py"))
    longplay = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(longplay)
    g = field()
    g.turn = 5
    p = g.player
    sq = next(q for q in g.squads if q.side != p.side and not q.vehicles and q.leader is not None and
              len([m for m in q.members if m.active]) >= 2)
    lead = sq.leader
    for m in list(sq.members):
        if m is not lead and m is not sq.members[-1 if sq.members[-1] is not lead else 0]:
            g.remove_actor(m)
            sq.members.remove(m)
    other = next(m for m in sq.members if m is not lead)
    other.body.unconscious = 5                               # stunned, when the sergeant gives up
    lead.state = "surrendered"
    AI.squad_update(g, sq)
    assert lead not in sq.members and sq.leader is None
    other.body.unconscious = 0                               # he comes round before anyone looks again
    assert other.active
    assert longplay.check(g, g.turn) is None
    AI.squad_update(g, sq)
    assert sq.leader is other
