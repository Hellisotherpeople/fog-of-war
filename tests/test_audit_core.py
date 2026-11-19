"""Regressions from the core audit: storeys and the position stores, death and removal, the body, saves."""
from __future__ import annotations

from scene import Game, enemy, field, house, man, put, tank

from fow import actions as A
from fow import combat as C
from fow import floors as F
from fow import melee as M
from fow import senses as S
from fow import tiles as T


# ---------------------------------------------------------------- shooting at the upper windows
def test_a_man_at_an_upper_window_can_be_shot():
    g = field()
    hs = house(g, 20, 20)
    p, foe = g.player, enemy(g, 12, 12)
    wx, wy = hs.window
    put(g, foe, wx, wy, 1)
    put(g, p, *hs.street[5])
    assert g.soldier_at.get((wx, wy)) is not foe            # he is in the upper store, not the ground one
    w = p.weapon
    for _ in range(30):                                      # (a few aimed rounds at forty yards do it)
        if not foe.alive or foe.body.wounds:
            break
        w.loaded, w.jammed, w.heat, p.recoil = w.t.mag, False, 0, 0.0
        p.aim_turns, p.aim_target = 3, (wx, wy)
        C.fire_weapon(g, p, w, wx, wy, foe, mode="semi")
        g.turn += 3
    assert not foe.alive or foe.body.wounds


def test_the_cellar_is_still_out_of_the_line_of_fire():
    g = field()
    hs = house(g, 20, 20, cellar=True)
    foe, other = enemy(g, 12, 12), enemy(g, 13, 12)
    put(g, foe, *hs.inside, -1)
    put(g, other, *hs.inside, 1)
    assert C._men_above(g) == {hs.inside: other}


# ---------------------------------------------------------------- hand to hand upstairs
def test_a_shove_upstairs_leaves_the_man_below_where_he_was():
    g = field()
    house(g, 20, 20)
    p, foe, mate = g.player, enemy(g, 12, 12), man(g, 13, 12)
    x, y = 24, 23
    put(g, p, x, y, 1)
    put(g, foe, x + 1, y, 1)
    put(g, mate, x + 1, y, 0)
    for _ in range(40):
        if foe.x != x + 1:
            break
        M._attack(g, p, foe, "shove")
    assert foe.pos == (x + 2, y) and foe.z == 1
    assert g.actor_at(x + 1, y, 0) is mate                  # the ground store was not touched
    assert g.actor_at(x + 2, y, 1) is foe and g.soldier_at.get((x + 2, y)) is not foe
    assert g.actor_at(x + 1, y, 1) is None                  # and no stale entry where he stood


def test_a_broken_hold_gives_him_his_breath_back():
    g = field()
    p, foe = g.player, enemy(g, 11, 10)
    p.ai["grapple"], foe.ai["grapple"], foe.ai["choked"] = foe.id, p.id, 2
    M._release(p, foe)
    assert "choked" not in foe.ai


# ---------------------------------------------------------------- floors
def test_a_fall_onto_an_occupied_tile_moves_one_step_aside():
    g = field()
    house(g, 20, 20, storeys=3)
    m = g.map
    top, middle, bottom = man(g, 12, 12), enemy(g, 13, 12), man(g, 14, 12)
    x, y = 24, 23
    for z, a in enumerate((bottom, middle, top)):            # three men over one another, a floor apiece
        put(g, a, x, y, z)
        a.body.hp = {k: 9999 for k in a.body.hp}
    beside = lambda a: a.pos != (x, y) and max(abs(a.x - x), abs(a.y - y)) <= 1      # noqa: E731
    F.fall(g, top)                                           # onto the man on the floor below
    assert top.z == 1 and beside(top) and g.actor_at(top.x, top.y, 1) is top
    assert g.actor_at(x, y, 1) is middle and middle.pos == (x, y)        # (who is not written out of the store)
    # and onto the man on the ground, past the cells the old nested loops used to wander through
    for c in ((x, y + 1), (x, y - 1), (x + 2, y), (x + 3, y + 1)):
        m.walk[c] = False
    F.fall(g, middle)
    assert middle.z == 0 and beside(middle) and g.actor_at(middle.x, middle.y, 0) is middle
    assert g.actor_at(x, y, 0) is bottom


def test_a_walled_in_man_does_not_jump_to_the_stairs():
    g = field()
    hs = house(g, 20, 20)
    foe = enemy(g, 12, 12)
    spot = (27, 23)
    put(g, foe, *spot, 1)
    assert F.step_path(g, foe, *hs.stairs) and foe.pos != spot      # (an open room: he sets off for them)
    put(g, foe, *spot, 1)
    arr = F.plan(g.map, hs.rect, 1)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            if dx or dy:
                arr[spot[0] + dx - hs.rect[0], spot[1] + dy - hs.rect[1]] = T.ID["upper_wall"]
    assert F.step_path(g, foe, *hs.stairs) is None
    assert foe.pos == spot


def test_the_floors_come_back_with_the_sector():
    g = field()
    hs = house(g, 20, 20, storeys=3, cellar=True)
    F.hole(g, 24, 23, 1)                                      # (and what the guns did to them)
    g._save_map()
    m2 = g._load_map(g.sector)
    assert sorted(F.plans(m2)[hs.rect]) == [-1, 1, 2]
    assert F.tile_at(m2, 24, 23, 1).key == "floor_hole" and F.tile_at(m2, *hs.window, 2).key == "upper_window_broken"
    # a sector saved before the plans were kept gets its floors laid out again
    del g.sector.saved["storey_plan"]
    assert sorted(F.plans(g._load_map(g.sector))[hs.rect]) == [-1, 1, 2]


# ---------------------------------------------------------------- sight
def test_a_ground_floor_man_does_not_see_through_the_ceiling():
    g = field()
    house(g, 20, 20)
    foe, mate = enemy(g, 12, 12), man(g, 13, 12)
    (vx, vy), (tx, ty) = (25, 24), (28, 24)                  # across the room, well clear of the stairs
    put(g, mate, vx, vy, 0)

    def seen(z):
        put(g, foe, tx, ty, z)
        foe.stance = 0
        foe.fired_turn = g.turn                              # (a muzzle flash: nobody misses it, if he can be seen)
        g._enemy_arr = {}
        mate.vis_turn = -1
        batch = foe in S.update_actor_vision(g, mate)        # the batched path agrees with can_detect
        assert batch == bool(S.can_detect(g, mate, foe))
        return batch

    assert seen(0)
    assert not seen(1)


def test_sight_over_a_bank_is_the_same_whoever_asks_first():
    import numpy as np
    from fow.relief import body_height, eye_height

    def both(first):
        g = field()
        m = g.map
        m.elev = np.zeros((m.w, m.h), np.float32)
        m.elev[11, :] = 1.85                                 # a bank just in front of the standing man
        m.__dict__.pop("_flat", None)
        up, down = man(g, 10, 20), enemy(g, 30, 20)
        down.stance = 2

        def sees(a, b):
            return S.los_clear(g, a.x, a.y, b.x, b.y, False, eye_height(a), body_height(b))
        pairs = [(up, down), (down, up)]
        got = {(a is up): sees(a, b) for a, b in (pairs if first == "up" else pairs[::-1])}
        return got[True], got[False]

    # the prone man sees the head over the bank; the standing man cannot see him lying behind it
    assert both("up") == both("down") == (False, True)


def test_the_gunner_can_see_his_own_tank():
    g = field()
    v = tank(g, 20, 20, crewed_by_player=True)
    for seat in ("commander", "gunner", "driver"):
        v.player_station = seat
        g.map.visible[:] = False
        g.player_fov()
        assert g.map.visible[v.x, v.y], seat


# ---------------------------------------------------------------- death and removal
def test_god_mode_survives_a_second_death():
    g = field()
    p = g.player
    g._prefs = {"god_mode": True}
    for _ in range(3):
        C.hit_actor(g, p, 5000, "gunshot", None, "a test", part="head")
        assert p.alive and not g.game_over


def test_a_man_who_leaves_the_map_lets_go_and_is_let_go():
    g = field()
    patient, carrier = man(g, 20, 20), man(g, 21, 20)
    assert A.pick_up(g, carrier, patient)
    A.peek(g, patient, 0, 1)
    g.exit_map(patient, "withdrew")
    assert carrier.carrying is None and "carried_by" not in patient.ai
    assert patient not in g.peek_at.values()
    for _ in range(4):
        A.move(g, carrier, 1, 0, allow_swap=False)
    assert carrier.pos == (25, 20)
    assert patient not in g.soldier_at.values()              # no ghost left on the ground he was dragged from


def test_a_man_in_a_crew_seat_gets_out_of_the_wreck_or_dies_in_it():
    g = field()
    for catastrophic, x in ((False, 20), (True, 40)):
        v = tank(g, x, 20)
        a = man(g, x, 23, role="tank_crew")
        v.crew -= 1                                          # (a seat for him)
        put(g, a, *g.free_around(v))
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
    g = field()
    a = man(g, 20, 10)
    assert a.body.speed_mult() == 1.0
    fit = a.speed()
    brk = Wound("l_leg", 0.5, "blunt")
    brk.fracture = True
    a.body.wounds.append(brk)
    a.body.shock = 90.0
    mult = a.body.speed_mult()                               # (what the condition panel shows for "wounds")
    assert mult < 0.75
    assert abs(a.speed() - fit * mult) <= 1.5                # and what his legs actually do


def test_recoil_survives_a_save(tmp_path):
    g = field()
    g.player.recoil = 2.5
    path = str(tmp_path / "audit.pkl")
    g.save(path)
    assert Game.load(path).player.recoil == 2.5


def test_nobody_boards_a_vehicle_from_upstairs_or_with_a_man_on_his_back():
    g = field()
    v = tank(g, 20, 20)
    a, mate = man(g, 30, 30), man(g, 31, 30)
    put(g, a, *g.free_around(v), z=1)
    assert A.enter_vehicle(g, a, v) is None and a.vehicle is None
    put(g, a, a.x, a.y, 0)
    a.carrying = mate
    assert A.enter_vehicle(g, a, v) is None
    a.carrying = None
    assert A.enter_vehicle(g, a, v) and a.vehicle is v


def test_companions_cross_into_the_next_sector_on_the_ground():
    g = field()
    p = g.player
    mate = man(g, p.x + 1, p.y, squad=p.squad)
    put(g, mate, p.x + 1, p.y, 1)                            # (he was at an upper window when you left)
    assert any(g.can_travel(e) and g.travel(e) for e in "NSEW")
    assert mate in g.actors and mate.z == 0
    assert g.soldier_at.get(mate.pos) is mate and mate not in g.soldier_at_z.values()


def test_nearly_drowning_is_not_what_kills_him_later():
    g = field()
    p, foe = g.player, enemy(g, 20, 10)
    foe.body.hp = {k: 500 for k in foe.body.hp}
    foe.carried_weight = lambda: 40.0
    foe.body.drown = 6
    g.swimming(foe)
    assert foe.alive and not foe.body.cause
    foe.body.hp["head"] = 1
    C.hit_actor(g, foe, 80, "gunshot", p, "M1 rifle", part="head")
    assert not foe.alive and "drowning" not in foe.body.cause


def test_a_kill_by_your_own_tank_is_counted():
    g = field()
    v = tank(g, 20, 20, crewed_by_player=True)
    foe = enemy(g, 30, 20)
    before, mine = g.stats["kills"], v.kills
    C.hit_actor(g, foe, 5000, "gunshot", v, "a 75mm shell", part="torso")
    assert not foe.alive
    assert g.stats["kills"] == before + 1 and v.kills == mine + 1


def test_an_actor_from_before_the_storeys_loads_on_the_ground():
    import pickle
    g = field()
    a = man(g, 20, 10)
    st = a.__getstate__()
    st.pop("z")
    b = a.__class__.__new__(a.__class__)
    b.__setstate__(pickle.loads(pickle.dumps(st)))
    assert b.z == 0
