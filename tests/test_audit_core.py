"""Regressions from the core audit: storeys and the position stores, death and removal, the body, saves."""
from __future__ import annotations

from fow import actions as A
from fow import combat as C
from fow import floors as F
from fow import melee as M
from fow import senses as S
from fow import tiles as T
from fow.game import Game


def make(theatre="bocage44", nation="usa", seed=4, **setup):
    return Game(theatre, nation, seed=seed, setup=dict({"battlefield": "standard", "seamless": False}, **setup))


def put(g, a, x, y, z=0):
    g.pop_actor_at(a)
    a.x, a.y, a.z = x, y, z
    g.set_actor_at(a)


def men(g):
    p = g.player
    foe = next(a for a in g.actors if a.side != p.side and a.vehicle is None)
    mates = [a for a in g.actors if a.side == p.side and a is not p and a.vehicle is None]
    return p, foe, mates


def upper_room(g, n=3):
    """A building with a first floor, and n cells in a row that are floor upstairs and walkable below."""
    m = g.map
    for b in m.buildings:
        rect = tuple(b[:4])
        if F.plan(m, rect, 1) is None:
            continue
        x0, y0, bw, bh = rect
        for x in range(x0 + 1, x0 + bw - n):
            for y in range(y0 + 1, y0 + bh - 1):
                if all(F.floor_under(m, x + k, y, 1) and m.walk[x + k, y] for k in range(n)):
                    return rect, (x, y)
    raise AssertionError("no two-storey building on this map")


# ---------------------------------------------------------------- shooting at the upper windows
def test_a_man_at_an_upper_window_can_be_shot():
    g = make()
    p, foe, _ = men(g)
    m = g.map
    lane = None
    for b in m.buildings:
        rect = tuple(b[:4])
        if F.plan(m, rect, 1) is None:
            continue
        x0, y0, bw, bh = rect
        for x in range(x0, x0 + bw):
            for y in range(y0, y0 + bh):
                d = F.tile_at(m, x, y, 1)
                if d is None or not d.key.startswith("upper_window"):
                    continue
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    cells = [(x + dx * k, y + dy * k) for k in range(1, 7)]
                    if all(m.in_bounds(*c) and m.walk[c] and T.COVER[m.t[c]] == 0 and c not in g.soldier_at
                           and c not in g.vehicle_at for c in cells):
                        lane = ((x, y), cells[-1])
        if lane:
            break
    assert lane, "no upper window with a clear street in front of it"
    (wx, wy), (sx, sy) = lane
    put(g, foe, wx, wy, 1)
    put(g, p, sx, sy, 0)
    assert g.soldier_at.get((wx, wy)) is not foe            # he is in the upper store, not the ground one
    w = p.weapon
    for _ in range(120):
        if not foe.alive or foe.body.wounds:
            break
        w.loaded, w.jammed, w.heat, p.recoil = w.t.mag, False, 0, 0.0
        p.aim_turns, p.aim_target = 3, (wx, wy)
        C.fire_weapon(g, p, w, wx, wy, foe, mode="semi")
        g.turn += 3
    assert not foe.alive or foe.body.wounds


def test_the_cellar_is_still_out_of_the_line_of_fire():
    g = make()
    p, foe, _ = men(g)
    foe.z = -1
    g.soldier_at_z[(foe.x, foe.y, -1)] = foe
    assert (foe.x, foe.y) not in C._men_above(g)


# ---------------------------------------------------------------- hand to hand upstairs
def test_a_shove_upstairs_leaves_the_man_below_where_he_was():
    g = make()
    p, foe, mates = men(g)
    _rect, (x, y) = upper_room(g)
    put(g, p, x, y, 1)
    put(g, foe, x + 1, y, 1)
    put(g, mates[0], x + 1, y, 0)
    for _ in range(40):
        if foe.x != x + 1:
            break
        M._attack(g, p, foe, "shove")
    assert foe.pos == (x + 2, y) and foe.z == 1
    assert g.actor_at(x + 1, y, 0) is mates[0]              # the ground store was not touched
    assert g.actor_at(x + 2, y, 1) is foe and g.soldier_at.get((x + 2, y)) is not foe
    assert g.actor_at(x + 1, y, 1) is None                  # and no stale entry where he stood


def test_a_broken_hold_gives_him_his_breath_back():
    g = make()
    p, foe, _ = men(g)
    p.ai["grapple"], foe.ai["grapple"], foe.ai["choked"] = foe.id, p.id, 2
    M._release(p, foe)
    assert "choked" not in foe.ai


# ---------------------------------------------------------------- floors
def test_a_fall_onto_an_occupied_tile_moves_one_step_aside():
    g = make()
    p, foe, mates = men(g)
    m = g.map
    _rect, (x, y) = upper_room(g, 1)
    put(g, mates[0], x, y, 0)
    put(g, foe, x, y, 1)
    foe.body.hp = {k: 9999 for k in foe.body.hp}
    # the cells the old nested loops used to wander through
    for c in ((x, y + 1), (x, y - 1), (x + 2, y), (x + 3, y + 1)):
        if m.in_bounds(*c):
            m.walk[c] = False
    F.fall(g, foe)
    assert foe.z == 0 and max(abs(foe.x - x), abs(foe.y - y)) <= 1
    assert g.actor_at(foe.x, foe.y, 0) is foe and g.actor_at(x, y, 0) is mates[0]


def test_a_walled_in_man_does_not_jump_to_the_stairs():
    g = make()
    p, foe, _ = men(g)
    m = g.map
    rect, st, spot = None, None, None
    for b in m.buildings:
        r = tuple(b[:4])
        if F.plan(m, r, 1) is None or F._stairs_in(m, r) is None:
            continue
        s = F._stairs_in(m, r)
        x0, y0, bw, bh = r
        spot = next(((x, y) for x in range(x0 + 1, x0 + bw - 1) for y in range(y0 + 1, y0 + bh - 1)
                     if F.floor_under(m, x, y, 1) and max(abs(x - s[0]), abs(y - s[1])) >= 4), None)
        if spot is not None:
            rect, st = r, s
            break
    assert spot is not None
    arr = F.plan(m, rect, 1)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            if dx or dy:
                arr[spot[0] + dx - rect[0], spot[1] + dy - rect[1]] = T.ID["upper_wall"]
    put(g, foe, spot[0], spot[1], 1)
    assert F.step_path(g, foe, st[0], st[1]) is None
    assert foe.pos == spot


def test_the_floors_come_back_with_the_sector():
    g = make()
    before = {rect: sorted(levels) for rect, levels in F.plans(g.map).items()}
    assert before
    g._save_map()
    m2 = g._load_map(g.sector)
    assert {rect: sorted(levels) for rect, levels in F.plans(m2).items()} == before
    # a sector saved before the plans were kept gets its floors laid out again
    del g.sector.saved["storey_plan"]
    assert F.plans(g._load_map(g.sector))


# ---------------------------------------------------------------- sight
def test_a_ground_floor_man_does_not_see_through_the_ceiling():
    g = make()
    p, foe, mates = men(g)
    m = g.map
    found = None
    for b in m.buildings:
        r = tuple(b[:4])
        st = F._stairs_in(m, r) if F.plan(m, r, 1) is not None else None
        if st is None or b[4] in F.OPEN_TOP and m.storeys.get(r, 1) <= 2:
            continue
        x0, y0, bw, bh = r
        cs = [(x, y) for x in range(x0 + 1, x0 + bw - 1) for y in range(y0 + 1, y0 + bh - 1)
              if m.walk[x, y] and F.floor_under(m, x, y, 1) and max(abs(x - st[0]), abs(y - st[1])) > 3]
        found = next(((c1, c2) for c1 in cs for c2 in cs
                      if 3 <= max(abs(c1[0] - c2[0]), abs(c1[1] - c2[1])) <= 6 and S.los_clear(g, *c1, *c2)), None)
        if found:
            break
    assert found, "no room with a clear line and a floor above it"
    (vx, vy), (tx, ty) = found
    put(g, mates[0], vx, vy, 0)
    put(g, foe, tx, ty, 1)
    foe.stance = 0
    foe.fired_turn = g.turn                                  # (a muzzle flash: nobody misses it, if he can be seen)
    g._arr_turn, g._enemy_arr = -1, {}
    assert not S.can_detect(g, mates[0], foe)
    mates[0].vis_turn = -1
    assert foe not in S.update_actor_vision(g, mates[0])     # the batched path agrees with can_detect


def test_the_gunner_can_see_his_own_tank():
    g = make("kursk43", "ussr", seed=3, scenario="armour")
    p = g.player
    v = p.vehicle
    assert v is not None
    for seat in ("commander", "gunner", "driver"):
        v.player_station = seat
        g.player_fov()
        assert g.map.visible[v.x, v.y], seat


# ---------------------------------------------------------------- death and removal
def test_god_mode_survives_a_second_death():
    g = make()
    p = g.player
    g._prefs = {"god_mode": True}
    for _ in range(3):
        C.hit_actor(g, p, 5000, "gunshot", None, "a test", part="head")
        assert p.alive and not g.game_over


def test_a_man_who_leaves_the_map_lets_go_and_is_let_go():
    g = make()
    p, _foe, mates = men(g)
    m = g.map
    carrier, patient = mates[0], mates[1]
    x, y = next((x, y) for x in range(5, m.w - 10) for y in range(5, m.h - 5)
                if all(m.walk[x + k, y] and (x + k, y) not in g.soldier_at and (x + k, y) not in g.vehicle_at
                       and m.water[x + k, y] == 0 and (x + k, y) not in m.mines for k in range(6)))
    put(g, patient, x, y)
    put(g, carrier, x + 1, y)
    assert A.pick_up(g, carrier, patient)
    A.peek(g, patient, 0, 1)
    g.exit_map(patient, "withdrew")
    assert carrier.carrying is None and "carried_by" not in patient.ai
    assert patient not in g.peek_at.values()
    for _ in range(4):
        carrier.entangled = 0
        A.move(g, carrier, 1, 0, allow_swap=False)
    assert patient not in g.soldier_at.values()              # no ghost left on the ground he was dragged from


def test_a_man_in_a_crew_seat_gets_out_of_the_wreck_or_dies_in_it():
    g = make("kursk43", "ussr", seed=3)
    p, _foe, mates = men(g)
    for catastrophic in (False, True):
        v = next(v for v in g.vehicles if v.side == p.side and not v.static and not v.dead and v.vt.crew >= 3
                 and p.vehicle is not v and g.free_around(v) is not None)
        a = next(a for a in mates if a.alive and a.vehicle is None)
        a.role = "tank_crew"
        v.crew -= 1
        spot = g.free_around(v)
        put(g, a, *spot)
        assert A.enter_vehicle(g, a, v) and a in v.crew_actors
        g.rng.seed(1)
        C.destroy_vehicle(g, v, None, "a test", catastrophic=catastrophic)
        assert a.vehicle is None and a not in v.crew_actors
        if a.alive:
            assert not catastrophic and g.soldier_at.get(a.pos) is a
        else:
            assert a not in g.actors


# ---------------------------------------------------------------- the body
def test_an_old_fracture_does_not_hurt_again_with_every_scratch():
    import random
    from fow.body import Body, Wound
    b = Body()
    w = Wound("l_arm", 1.0, "gunshot")
    w.fracture = True
    b.wounds.append(w)
    b.pain = 0.0
    b.damage(random.Random(1), "torso", 1.0, "blunt")        # too slight to leave a wound of its own
    assert len(b.wounds) == 1
    assert b.pain < 2


def test_speed_and_the_panel_agree_about_wounds():
    from fow.body import Wound
    g = make()
    p = g.player
    assert p.body.speed_mult() == 1.0
    fit = p.speed()
    brk = Wound("l_leg", 0.5, "blunt")
    brk.fracture = True
    p.body.wounds.append(brk)
    p.body.shock = 90.0
    mult = p.body.speed_mult()                               # (what the condition panel shows for "wounds")
    assert mult < 0.75
    assert abs(p.speed() - fit * mult) <= 1.5                # and what his legs actually do


def test_recoil_survives_a_save():
    import os
    import tempfile
    g = make()
    p = g.player
    p.recoil = 2.5
    path = os.path.join(tempfile.mkdtemp(), "audit.pkl")
    g.save(path)
    g2 = Game.load(path)
    assert g2.player.recoil == 2.5


def test_nobody_boards_a_vehicle_from_upstairs_or_with_a_man_on_his_back():
    g = make("kursk43", "ussr", seed=3)
    p, _foe, mates = men(g)
    v = next(v for v in g.vehicles if v.side == p.side and not v.static and not v.dead and p.vehicle is not v
             and g.free_around(v) is not None)
    a = next(a for a in mates if a.alive and a.vehicle is None)
    put(g, a, *g.free_around(v), z=1)
    assert A.enter_vehicle(g, a, v) is None and a.vehicle is None
    put(g, a, a.x, a.y, 0)
    a.carrying = mates[-1]
    assert A.enter_vehicle(g, a, v) is None
    a.carrying = None
    assert A.enter_vehicle(g, a, v)


def test_companions_cross_into_the_next_sector_on_the_ground():
    g = make()
    p = g.player
    mate = next(a for a in p.squad.members if a is not p and a.active)
    put(g, mate, p.x + 1, p.y, 1)
    assert any(g.can_travel(e) and g.travel(e) for e in "NSEW")
    assert mate in g.actors and mate.z == 0
    assert g.soldier_at.get(mate.pos) is mate and mate not in g.soldier_at_z.values()


def test_nearly_drowning_is_not_what_kills_him_later():
    g = make()
    p, foe, _ = men(g)
    foe.body.hp = {k: 500 for k in foe.body.hp}
    foe.carried_weight = lambda: 40.0
    foe.body.drown = 6
    g.swimming(foe)
    assert foe.alive and not foe.body.cause
    foe.body.hp["head"] = 1
    C.hit_actor(g, foe, 80, "gunshot", p, "M1 rifle", part="head")
    assert not foe.alive and "drowning" not in foe.body.cause


def test_a_kill_by_your_own_tank_is_counted():
    g = make("kursk43", "ussr", seed=3, scenario="armour")
    p, foe, _ = men(g)
    v = p.vehicle
    assert v is not None
    before, mine = g.stats["kills"], v.kills
    C.hit_actor(g, foe, 5000, "gunshot", v, "a 76mm shell", part="torso")
    assert not foe.alive
    assert g.stats["kills"] == before + 1 and v.kills == mine + 1


def test_a_save_with_a_damaged_stream_falls_back_to_the_copy():
    import os
    import tempfile
    g = make()
    path = os.path.join(tempfile.mkdtemp(), "audit.pkl")
    g.save(path)
    g.save(path)                                              # (the second save leaves the first as .bak)
    assert os.path.exists(path + ".bak")
    raw = bytearray(open(path, "rb").read())
    for i in range(40, 104):
        raw[i] ^= 0xFF
    with open(path, "wb") as f:
        f.write(raw)
    g2 = Game.load(path)
    assert g2.__dict__.get("_recovered") and g2.player.name == g.player.name


def test_an_actor_from_before_the_storeys_loads_on_the_ground():
    import pickle
    g = make()
    a = next(a for a in g.actors if a is not g.player)
    st = a.__getstate__()
    st.pop("z")
    b = a.__class__.__new__(a.__class__)
    b.__setstate__(pickle.loads(pickle.dumps(st)))
    assert b.z == 0
