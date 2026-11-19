"""Vehicle damage: plates and angles, what a round meets inside, fire and cook-off, the crew, what each
side is told, the AI's use of it, old saves.

    python -m pytest tests/test_vehicle_damage.py
"""
from __future__ import annotations

import pickle
import random

import pytest

from scene import field, play, vehicle
from fow import combat, crew as CR, vdamage as VD, vlayout as L, vpanel
from fow.constants import OCTANT_VEC
from fow.data.vehicles import MOUNTS, VEHICLES
from fow.entities import Vehicle

CX, CY = 34, 28


@pytest.fixture()
def g():
    return field(96, 64, at=(3, 3))      # (room for three tanks abreast and a gun forty tiles off any of them)


def tank(g, vid="m4", side="axis", facing=0, x=CX, y=CY):
    return vehicle(g, x, y, vid, side=side, facing=facing)


def scrap(g, v):
    """Take her off the field, and whoever got out of her."""
    g.lift_vehicle(v)
    if v in g.vehicles:
        g.vehicles.remove(v)
    for a in [a for a in g.actors if a is not g.player]:
        g.remove_actor(a)
    g.squads[:] = [g.player.squad]


def from_octant(v, rel, dist=20):
    dx, dy = OCTANT_VEC[(v.facing + rel) % 8]
    return v.x + dx * dist, v.y + dy * dist


def shoot(g, vid, rel, pen, n=150, kind="ap", dist=20, cal=75, **kw):
    """n fresh vehicles, one hit each: the outcomes, and the stories."""
    tally, stories = {}, []
    for _ in range(n):
        v = tank(g, vid)
        ox, oy = from_octant(v, rel, dist)
        s = combat.hit_vehicle(g, v, pen, 285, ox, oy, None, "a test gun", kind=kind, cal=cal, **kw)
        tally[s["outcome"]] = tally.get(s["outcome"], 0) + 1
        stories.append((s, v))
        scrap(g, v)
    return tally, stories


def got_in(tally):
    return tally.get("pen", 0) + tally.get("boom", 0)


# ---------------------------------------------------------------- plates and angles
def test_the_plate_is_worth_more_the_further_off_square_it_is_met():
    vt = VEHICLES["tiger"]
    square = L.effective(vt, "hull_side", 0)
    assert square == L.plate(vt, "hull_side") == vt.armor[1]
    assert L.effective(vt, "hull_side", 45) == pytest.approx(square / 0.7071, rel=1e-3)
    assert L.effective(vt, "hull_side", 60) > 1.9 * square
    # a Panther's glacis and its turret front are not the same wall, nor a Panzer IV's hull and turret
    assert L.plate(VEHICLES["panther"], "hull_upper") > L.plate(VEHICLES["panther"], "turret_front")
    assert L.plate(VEHICLES["pz4"], "turret_front") < L.plate(VEHICLES["pz4"], "hull_upper")
    # anything not listed is worked out from the four figures of its data
    vt = VEHICLES["m3_stuart"]
    assert L.plate(vt, "hull_upper") == vt.armor[0] and L.plate(vt, "hull_side") == vt.armor[1]
    assert L.plate(vt, "hull_rear") == vt.armor[2] and L.plate(vt, "turret_top") == vt.armor[3]


def test_where_it_strikes_follows_from_where_it_came_from(g):
    v = tank(g, "pz4")
    rng = random.Random(1)
    for rel, walls in ((0, {"hull_upper", "hull_lower", "turret_front", "mantlet", "running_gear"}),
                       (2, {"hull_side", "hull_side_lower", "turret_side", "running_gear"}),
                       (4, {"hull_rear", "turret_rear", "running_gear"})):
        ox, oy = from_octant(v, rel)
        zones = {L.strike(v, ox, oy, rng)[0] for _ in range(300)}
        assert zones <= walls and len(zones) >= 3, (rel, zones)
    # from the corner: both walls, each met at 45 degrees
    ox, oy = from_octant(v, 1)
    hits = [L.strike(v, ox, oy, rng) for _ in range(300)]
    assert {"hull_upper", "hull_side"} <= {h[0] for h in hits}
    assert all(abs(h[1] - 45) < 1 for h in hits if h[0] in ("hull_upper", "hull_side"))
    # the turret is struck by its own facing, not the hull's
    v.turret = (v.facing + 2) % 8
    ox, oy = from_octant(v, 0)
    zones = {L.strike(v, ox, oy, rng)[0] for _ in range(400)}
    assert "turret_side" in zones and "turret_front" not in zones


def test_the_same_plate_met_at_an_angle_lets_in_far_less_than_met_square(g):
    square, _ = shoot(g, "tiger", 2, 95, aim="hull")           # (about nine in ten of 150 get in square on,
    angled, _ = shoot(g, "tiger", 1, 95, aim="hull")           # about one in eight from the corner)
    assert got_in(square) > got_in(angled) * 2 + 10


def test_a_flank_shot_penetrates_where_a_frontal_one_bounces(g):
    pen = MOUNTS["75mm_m3"].ap_pen * 0.9                       # a Sherman's gun against a Tiger
    front, _ = shoot(g, "tiger", 0, pen)
    assert got_in(front) == 0 and front.get("bounce", 0) > 80  # never, and mostly it just rings off
    pen17 = MOUNTS["17pdr"].ap_pen * 0.9
    assert got_in(shoot(g, "tiger", 0, pen17)[0]) > 100        # the gun that was built for it (most of 150)
    rear, _ = shoot(g, "panther", 4, pen)
    front, _ = shoot(g, "panther", 0, pen)
    assert got_in(rear) > 100 and got_in(front) < 20           # (some 140 of 150 from behind, three or four in front)


def test_a_shallow_angle_ricochets(g):
    seen = set()
    for _ in range(200):                                            # (about one in eight skids off)
        v = tank(g, "m4")
        dx, dy = OCTANT_VEC[v.facing]
        px, py = -dy, dx
        ox, oy = v.x + dx * 40 + px * 12, v.y + dy * 40 + py * 12   # nearly end on, a little to one side
        s = VD.resolve(g, v, 300, 0, ox, oy, None, "a test gun", cal=37)
        seen.add((s["zone"], s["outcome"]))
        scrap(g, v)
    assert ("hull_side", "ricochet") in seen or ("turret_side", "ricochet") in seen


# ---------------------------------------------------------------- what each part's loss costs
def test_each_parts_loss_has_its_effect(g):
    v = tank(g, "pz4", side="allies")
    assert VD.can_move(v) and VD.traverse(v) == "power" and v.hp == v.vt.hp
    base = v.move_cost(100)
    v.parts["engine"] = VD.DAMAGED
    assert v.move_cost(100) > base and VD.can_move(v)
    assert any(VD.stalls(g, v) for _ in range(200))          # running rough, it stalls now and then
    v.parts["engine"] = VD.OUT
    assert not VD.can_move(v) and VD.traverse(v) == "hand"   # no power: the turret is cranked
    v.parts["engine"] = VD.OK
    v.parts["traverse"] = VD.OUT
    assert VD.traverse(v) == "hand" and VD.turret_turns(v)
    v.parts["traverse"] = VD.OK
    v.parts["turret"] = VD.OUT
    assert VD.traverse(v) == "jammed" and not VD.turret_turns(v)
    v.parts["turret"] = VD.OK
    for part in ("tracks", "transmission"):
        v.parts[part] = VD.OUT
        assert not VD.can_move(v) and v.gun_ok
        v.parts[part] = VD.OK
    clean = VD.gun_disp(v)
    v.parts["sight"] = VD.OUT
    assert VD.gun_disp(v) > clean
    v.parts["sight"] = VD.OK
    v.parts["optics"] = VD.OUT
    assert VD.optics_mult(v) < 1.0 and VD.gun_disp(v) == clean       # periscopes are for seeing, not laying
    v.parts["optics"] = VD.OK
    v.parts["gun"] = VD.DAMAGED
    assert VD.gun_disp(v) > clean and VD.reload_mult(v) > 1.0
    assert any(VD.fire_strain(g, v) for _ in range(300)) and not v.gun_ok     # unsafe to fire
    v.parts["gun"] = VD.OK
    from fow.command import vehicle_has_radio
    had = vehicle_has_radio(g, v)
    v.parts["radio"] = VD.OUT
    assert had and not vehicle_has_radio(g, v)
    v.parts["radio"] = VD.OK
    # a holed tank loses its fuel; a holed radiator cooks the engine if she is driven on
    v.ai["fuel"] = 50
    v.parts["fuel"] = VD.OUT
    VD.rec(v)
    for _ in range(10):
        VD.tick(g)
    assert v.ai["fuel"] < 50
    v.parts["fuel"] = VD.OK
    v.parts["radiator"] = VD.OUT
    for _ in range(40):
        v.moved_turn = g.turn
        VD.tick(g)
    assert v.parts["engine"] == VD.OUT and not VD.can_move(v)
    # the one figure follows the parts, and mending is by name
    assert v.hp < v.vt.hp
    VD.repair(v, "engine")
    VD.repair(v, "radiator")
    assert v.hp == v.vt.hp and VD.peek(v)["mended"] == ["engine", "radiator"]
    # a wounded man works slower at his own job
    VD.rec(v)["wounded"] = ["loader", "driver"]
    assert VD.reload_mult(v) > 1.0 and VD.move_mult(v) > 1.0


def test_a_thrown_track_slews_the_hull(g):
    v = tank(g, "m4")
    v.moved_turn = g.turn
    f = v.facing
    VD.break_part(g, v, "tracks", VD.OUT, side="L")
    assert v.facing == (f + 1) % 8 and not VD.can_move(v) and VD.peek(v)["slew"] == (g.turn, "L")
    assert VD.visible_damage(v)                                    # (and it shows from outside)


def test_repairs_cover_every_part(g):
    from fow import maintenance as M
    v = tank(g, "pz4", side="allies")
    for part in list(v.parts):
        v.parts[part] = VD.DAMAGED
        jobs = M.repairs(v)
        assert jobs, part
        for j in jobs:
            assert j in M.JOBS
            M._mend(v, j)
        assert v.parts[part] == VD.OK, part
    assert VD.repairable(v, "tracks") == "crew" and VD.repairable(v, "engine") == "fitters"
    assert VD.repairable(v, "transmission") == "workshop"
    VD.rec(v)["burnt"] = True
    assert VD.repairable(v, "engine") == "never"


# ---------------------------------------------------------------- inside: the path, the crew
def test_the_man_in_the_path_is_the_one_hit(g, monkeypatch):
    # through the hull front on the driver's side it is the driver (or the hull gunner beyond him) - never
    # the men in the turret first
    hurt = {}
    with monkeypatch.context() as forced:
        forced.setattr(L, "strike", lambda *a, **k: ("hull_upper", 0.0, "L", 0.0))     # the left half of the hull front
        for _ in range(300):
            v = tank(g, "pz4")
            assert L.path(v, "hull_upper", "L", 0.0)[0][0] == "driver"
            s = VD.resolve(g, v, 400, 285, *from_octant(v, 0), None, "a test gun", cal=37)
            first = next((h for h in s["hit"] if h in VD.SEATS), None)
            if first:
                hurt[first] = hurt.get(first, 0) + 1
            scrap(g, v)
    # (a round with that much left goes on into the fighting compartment when it misses him: about half the
    # time it is the driver, one time in six some man in the turret)
    assert hurt["driver"] > hurt.get("gunner", 0) + hurt.get("loader", 0) + hurt.get("commander", 0)
    assert hurt["driver"] > hurt.get("mg1", 0)
    # through the turret side it is the man on that side: the gunner on the left of a German turret,
    # on the right of an American one
    assert L.path(tank(g, "pz4"), "turret_side", "L", 0.5)[0][0] == "gunner"
    assert L.path(tank(g, "m4", x=CX + 8), "turret_side", "L", 0.5)[0][0] == "loader"
    # through the engine deck nobody
    assert not [t for t, _ in L.path(tank(g, "m4", x=CX + 16), "hull_rear", "L", 1.0)[:4] if t in VD.SEATS]


def test_a_killed_man_empties_his_seat_and_a_wounded_one_stays(g):
    v = tank(g, "m4")
    VD.crew_hit(g, v, "loader", None, "test", False, severity="wounded")
    assert v.crew == 5 and "loader" in CR.manned(v) and VD.peek(v)["wounded"] == ["loader"]
    VD.crew_hit(g, v, "driver", None, "test", False)
    assert v.crew == 4 and "driver" not in CR.manned(v) and VD.peek(v)["dead"] == 1
    g.turn += 100
    VD.tick(g)
    assert "driver" in CR.manned(v)                      # someone has climbed across to the sticks
    # a soldier in a seat is hit as himself
    p = g.player
    v2 = tank(g, "m4", side=p.side, x=CX + 10)
    p.vehicle = v2
    v2.crew_actors.append(p)
    v2.player_crewed, v2.player_station = True, "gunner"
    assert VD.man_in(v2, "gunner") is p and VD.man_in(v2, "driver") is None
    before = sum(p.body.hp.values())
    for _ in range(6):                                   # (now and then his helmet takes the splinter)
        VD.crew_hit(g, v2, "gunner", None, "test", False, severity="wounded")
        if sum(p.body.hp.values()) < before:
            break
    assert sum(p.body.hp.values()) < before and v2.crew == 5 and "gunner" not in VD.rec(v2).get("wounded", [])


def test_a_rack_hit_can_cook_off_later_and_the_crew_gets_out_first(g):
    outcomes = {"burnt": 0, "blown": 0, "escaped": 0, "crew": 0, "delay": []}
    for i in range(60):
        v = tank(g, "m4")
        got = []
        g.bail_out = lambda vv, n, cat, got=got: got.append((n, cat)) or setattr(vv, "crew", 0)
        VD.ignite(g, v, "ammo", stage=2)                 # propellant alight in dry racks
        f = VD.peek(v)["fire"]
        assert f["stage"] == 2 and f["cook"] is not None and f["cook"] > g.turn
        t0 = g.turn
        assert VD.burn(g, v) and v.abandoned and not v.dead      # the crew goes at once...
        outcomes["escaped"] += got[0][0]
        outcomes["crew"] += 5
        while not v.dead:
            g.turn += 1
            VD.burn(g, v)
            assert g.turn - t0 < 200
        outcomes["delay"].append(g.turn - t0)                    # ... and she goes later
        outcomes["blown" if VD.peek(v).get("turret_off") else "burnt"] += 1
        assert VD.peek(v)["burnt"] and VD.repairable(v, "engine") == "never"
        g.turn = t0
        del g.__dict__["bail_out"]
        scrap(g, v)
    assert min(outcomes["delay"]) > 1 and outcomes["burnt"] > outcomes["blown"] > 0     # (about one in five lifts the turret)
    assert 0.5 < outcomes["escaped"] / outcomes["crew"] < 1.0   # most get out; the last through one hatch may not


def test_wet_stowage_burns_less_and_a_small_fire_can_be_fought(g, monkeypatch):
    def burned(vid, n=400):
        k = 0
        for _ in range(n):
            v = tank(g, vid)
            v.parts["ammo"] = VD.OK
            VD.break_part(g, v, "ammo", VD.DAMAGED)
            k += VD.fire_stage(v) > 0 or v.dead
            scrap(g, v)
        return k
    dry, wet = burned("m4"), burned("m4a3e8")
    assert dry > 2 * wet and dry > 150                   # (some 280 of 400 against some 90)
    v = tank(g, "m4", side="allies")
    VD.ignite(g, v, "engine")
    assert VD.fire_stage(v) == 1 and v.burning
    monkeypatch.setattr(g.rng, "random", lambda: 0.99)   # the dice held high: no squirt of it puts the fire out,
    tries = 0
    while VD.peek(v).get("ext", 1) > 0:
        assert not VD.fight_fire(g, v, "driver") and tries < 10
        tries += 1
    assert tries and VD.fire_stage(v) == 1               # and then the bottle is empty
    monkeypatch.setattr(g.rng, "random", lambda: 0.0)    # held low: an empty one still does nothing,
    assert not VD.fight_fire(g, v, "driver")
    v2 = tank(g, "m4", side="allies", x=CX + 10)         # and a full one has it out at the first try
    VD.ignite(g, v2, "engine")
    assert VD.fight_fire(g, v2, "driver") and VD.fire_stage(v2) == 0 and not v2.burning
    monkeypatch.setattr(g.rng, "random", lambda: 0.5)    # (and in the middle: it neither spreads nor dies this turn)
    v2.burning = 30                                      # a bottle on the engine deck, set by other code
    VD.burn(g, v2)
    assert VD.peek(v2)["fire"]["where"] == "deck"


def test_one_hatch_for_the_turret_is_a_queue(g):
    assert L.layout(VEHICLES["t34_76"])["turret_hatches"] == 1 and L.layout(VEHICLES["panther"])["turret_hatches"] == 2
    assert L.hatch_of(VEHICLES["pz4"], "driver") == "hull" and L.hatch_of(VEHICLES["pz4"], "loader") == "turret"
    assert L.hatch_of(VEHICLES["m10"], "loader") is None          # an open top: over the side

    def out(vid, n=600):
        k = 0
        for _ in range(n):
            v = tank(g, vid)
            v.ai["gunnery"] = 5.5
            VD.rec(v)["fire"] = {"stage": 2, "where": "ammo", "since": g.turn, "cook": g.turn + 50}
            k += VD.escapers(g, v)
            scrap(g, v)
        return k / (n * VEHICLES[vid].crew)
    assert out("panther") > out("m4") + 0.03                      # the early Sherman's loader went out last


# ---------------------------------------------------------------- ammunition
def test_a_hollow_charge_does_not_care_about_range_and_a_solid_shot_does(g, monkeypatch):
    from fow.data.items import ITEMS
    from fow.entities import Item
    zook = next(i for i in ITEMS.values() if getattr(i, "cat", "") == "at_launcher" and "usa" in i.nations)
    p = g.player
    w = Item(zook.id)
    struck = []
    real = combat.hit_vehicle
    monkeypatch.setattr(combat, "hit_vehicle", lambda game, v, pen, *a, **k:
                        (k.get("kind") in ("heat", "ap") and struck.append((pen, k["kind"]))) or real(game, v, pen, *a, **k))
    monkeypatch.setattr(combat, "dispersion", lambda *a, **k: 0.0)     # (every rocket flies true: the aim isn't the subject)

    def rockets(dist, n=40):
        del struck[:]
        for _ in range(n):
            v = tank(g, "pz3", x=p.x + dist, y=p.y)
            w.loaded = 1
            combat.fire_launcher(g, p, w, v.x, v.y, v)
            scrap(g, v)
        assert len(struck) == n and all(kind == "heat" for _pen, kind in struck)
        return sum(pen for pen, _kind in struck) / n

    far = rockets(int(zook.rng) - 2)                     # (the long shots first: a hulk close to would stop them)
    near = rockets(max(4, zook.min_rng + 1))
    assert abs(near - far) < zook.pen * 0.05

    # a tank gun's shot does fall off: the same gun, close to and a long way off
    def shot(dist, y):
        del struck[:]
        for _ in range(20):
            gun = tank(g, "pz4", side="axis", x=10, y=y)
            gun.ai["gunnery"] = 9
            target = tank(g, "m4", side="allies", x=10 + dist, y=y, facing=4)
            combat.vehicle_fire_main(g, gun, target.x, target.y, ammo="ap")
            scrap(g, gun)
            scrap(g, target)
        assert len(struck) > 10 and all(kind == "ap" for _pen, kind in struck)
        return sum(pen for pen, _kind in struck) / len(struck)

    assert shot(70, 20) < shot(8, 44) * 0.9              # (each on a lane of its own: a hulk stops a round)


def test_side_skirts_spoil_a_hollow_charge(g):
    # the Panzer IV's skirts set it off short: fewer get in than against the bare hull of a Panzer III
    assert L.skirted(VEHICLES["pz4"], "hull_side") and not L.skirted(VEHICLES["pz3"], "hull_side")
    pen = 46.0
    bare = got_in(shoot(g, "pz3", 2, pen, n=250, kind="heat", aim="hull")[0])
    skirted = got_in(shoot(g, "pz4", 2, pen, n=250, kind="heat", aim="hull")[0])
    assert bare > skirted + 60                           # (some 215 of 250 against some 105)


def test_small_arms_cannot_hurt_a_buttoned_tank_but_can_hit_a_head_in_the_hatch(g):
    v = tank(g, "pz4")
    v.buttoned = True
    ox, oy = from_octant(v, 2, 10)
    for _ in range(600):
        combat.hit_vehicle(g, v, 9, 30, ox, oy, None, "rifle fire", kind="bullet")
    assert v.crew == 5 and not v.abandoned and v.ai.get("holes", 0) == 0 and v.struct == 0
    assert all(v.parts[p] == VD.OK for p in ("engine", "gun", "tracks", "transmission", "ammo", "fuel", "turret"))
    assert v.parts["optics"] < VD.OK or v.parts["radio"] < VD.OK        # a periscope head, the aerial
    v.buttoned = False
    for _ in range(200):
        combat.hit_vehicle(g, v, 9, 30, ox, oy, None, "rifle fire", kind="bullet")
        if v.crew < 5:
            break
    assert v.crew == 4 and "commander" in v.ai["seat_out"]
    # thin plate is another matter
    h = tank(g, "m3_ht", x=CX + 12)
    for _ in range(300):
        combat.hit_vehicle(g, h, 12, 40, h.x, h.y - 10, None, "machine-gun fire", kind="bullet")
        if h.dead or h.abandoned:
            break
    assert h.struct > 0 or h.crew < h.vt.crew or h.abandoned


def test_high_explosive_breaks_what_is_outside(g):
    broke = set()
    for _ in range(300):
        v = tank(g, "tiger")
        ox, oy = from_octant(v, 2, 3)
        s = combat.hit_vehicle(g, v, 0, 60, ox, oy, None, "a 105 mm shell", kind="he", he_power=280)
        assert s["outcome"] == "blast" and v.ai.get("holes", 0) == 0
        broke |= {p for p, st in v.parts.items() if st < VD.OK}
        scrap(g, v)
    assert "tracks" in broke and broke <= {"tracks", "optics", "radio", "radiator"}
    # a mine takes the track; under a thin belly it comes up through the floor
    t = tank(g, "tiger")           # (a Panther's belly is holed about one time in six: not a thing to assert on one roll)
    combat.hit_vehicle(g, t, 60, 150, t.x, t.y, None, "a mine", kind="ap", face=3)
    assert t.parts["tracks"] == VD.OUT and t.ai.get("holes", 0) == 0
    c = tank(g, "sdkfz222", x=CX + 10)
    combat.hit_vehicle(g, c, 60, 150, c.x, c.y, None, "a mine", kind="ap", face=3)
    assert c.parts["tracks"] == VD.OUT and (c.ai.get("holes", 0) == 1 or c.dead)


def test_guns_trucks_and_landing_craft_use_the_same_rules(g):
    assert L.kind_of(VEHICLES["pak40_gun"]) == "gun" and L.kind_of(VEHICLES["gmc"]) == "soft"
    assert L.kind_of(VEHICLES["lcvp"]) == "boat" and L.kind_of(VEHICLES["sdkfz222"]) == "armcar"
    # a gun's shield covers its crew from the front only
    gun = tank(g, "pak40_gun")
    rng = random.Random(2)
    front = {L.strike(gun, *from_octant(gun, 0), rng)[0] for _ in range(200)}
    flank = {L.strike(gun, *from_octant(gun, 2), rng)[0] for _ in range(200)}
    assert "shield" in front and "shield" not in flank and "crew" in flank
    # a shot through the shield does not wreck the gun; enough into the carriage does
    kos = sum(1 for s, v in shoot(g, "pak40_gun", 0, 70, n=100)[1] if v.dead)
    assert kos < 60
    # a lorry's engine is in front of its driver
    assert L.path(tank(g, "gmc", x=CX + 10), "bonnet", "L", 0.1)[1][0] == "engine"
    # a landing craft has no tracks to lose, and the men in the well are in the path
    lc = tank(g, "lcvp", x=CX, y=CY + 12)
    assert "tracks" not in lc.parts and L.path(lc, "ramp", "L", 0.0)[0][0] == "passengers"
    for _ in range(40):
        if lc.dead:
            break
        combat.hit_vehicle(g, lc, 60, 200, *from_octant(lc, 0), None, "a test gun", kind="ap")


# ---------------------------------------------------------------- what the AI makes of it
def test_the_ai_picks_an_aim_point_it_can_hurt(g):
    tiger = tank(g, "tiger")
    front = from_octant(tiger, 0)
    side = from_octant(tiger, 2)
    pen = MOUNTS["75mm_m3"].ap_pen * 0.95
    assert VD.aim_point(tiger, *front, pen, 60) is None             # nothing to be done from there at range
    assert VD.aim_point(tiger, *front, pen, 20) == "tracks"         # close in: stop it moving
    assert VD.aim_point(tiger, *side, 150, 20) == "centre"
    pz4 = tank(g, "pz4", x=CX + 12)
    assert VD.aim_point(pz4, *from_octant(pz4, 0), 60, 20) == "turret"      # 50 mm of turret, 80 of hull
    assert VD.can_hurt(tiger, *front, pen, 20) and not VD.can_hurt(tiger, *front, pen, 80)
    # and the aim moves the strike
    rng = random.Random(3)
    gear = sum(L.strike(tiger, *side, rng, aim="tracks")[0] == "running_gear" for _ in range(400))
    plain = sum(L.strike(tiger, *side, rng)[0] == "running_gear" for _ in range(400))
    assert gear > 2 * plain


def test_the_ai_stops_firing_at_a_dead_tank(g):
    from fow import ai as AI
    sh = tank(g, "tiger", side="allies", facing=0, x=20, y=28)
    tgt = tank(g, "m4", side="axis", facing=4, x=40, y=28)
    assert AI.vehicle_choose_target(g, sh, [tgt])[0] is tgt
    # its crew seen bailing out: left alone
    combat.abandon_vehicle(g, tgt)
    assert VD.peek(tgt)["bailed"] == g.turn and VD.looks_dead(tgt)
    assert AI.vehicle_choose_target(g, sh, [tgt])[0] is None
    # one that has only stopped - the crew dead inside, no hatch opened - gets a round or two more
    quiet = tank(g, "m4", side="axis", facing=4, x=40, y=34)
    for seat in list(CR.manned(quiet)):
        VD.crew_hit(g, quiet, seat, sh, "test", False)
    assert quiet.abandoned and quiet.crew == 0 and VD.peek(quiet).get("silent") and not VD.looks_dead(quiet)
    assert "hatches open, crew gone" not in VD.visible_damage(quiet)
    assert AI.vehicle_choose_target(g, sh, [quiet])[0] is quiet
    for _ in range(2):
        combat.hit_vehicle(g, quiet, 10, 100, sh.x, sh.y, sh, "88", kind="ap")
    assert AI.vehicle_choose_target(g, sh, [quiet])[0] is None
    # a tank burning hard is nobody's target; a wreck never
    burning = tank(g, "m4", side="axis", facing=4, x=40, y=22)
    burning.abandoned = True
    VD.rec(burning).update(silent=g.turn, fire={"stage": 2, "where": "ammo", "since": g.turn, "cook": g.turn + 30})
    assert not VD.worth_a_round(g, sh, burning)
    combat.destroy_vehicle(g, burning, sh, "88")
    assert not VD.worth_a_round(g, sh, burning)


def test_an_immobilised_tank_with_a_gun_fights_on_and_one_without_is_left(g):
    v = tank(g, "pz4")
    v.parts["tracks"] = VD.OUT
    VD.rec(v)
    for _ in range(60):
        VD.tick(g)
    assert not v.abandoned and v.crew == 5                 # a pillbox
    v.parts["gun"] = VD.OUT
    v.parts["mg0"] = v.parts["mg1"] = VD.OUT
    for _ in range(60):
        VD.tick(g)
    assert v.abandoned and VD.peek(v)["bailed"]


# ---------------------------------------------------------------- what each side is told
def test_the_panel_shows_every_part_by_its_state(g):
    v = tank(g, "pz4", side=g.player.side)
    p = g.player
    p.vehicle = v
    v.crew_actors.append(p)
    v.player_crewed, v.player_station = True, "commander"
    v.parts.update(tracks=VD.OUT, engine=VD.DAMAGED)
    VD.rec(v)["wounded"] = ["loader"]
    strip = vpanel.strip(v)
    assert {part: st for _ab, part, st in strip} == v.parts
    import tcod.console
    con = tcod.console.Console(40, 12, order="F")
    vpanel.panel(con, 0, 0, 30, v, (0, 0, 0))
    row = "".join(chr(c) for c in con.ch[:30, 0])
    at = {part: row.find(ab) for ab, part, _st in strip}             # (each part's letters, in its state's colour)
    assert min(at["tracks"], at["engine"], at["transmission"]) >= 0
    assert tuple(con.fg[at["tracks"], 0]) == vpanel.GONE and tuple(con.fg[at["engine"], 0]) == vpanel.WORN
    assert tuple(con.fg[at["transmission"], 0]) == vpanel.GOOD
    assert dict(vpanel.crew_states(v))["loader"] == "wounded" and dict(vpanel.crew_states(v))["commander"] == "you"
    before = [t for t, _ in vpanel.report(g, v)]
    track_off = VD.broken_word(v, "tracks")
    assert any(track_off in t for t in before) and any(VD.broken_word(v, "engine") in t for t in before)
    assert any(CR.name(v.vt, "loader") in t and "wounded" in t for t in before)
    key = vpanel.key(v)
    assert "tracks:0" in key and "engine:1" in key and "loader:wounded" in key
    from fow import icons
    assert icons.paint(key, 200, 60) is not None
    # what was mended since is on the report, and no longer down as broken
    VD.repair(v, "tracks")
    after = [t for t, _ in vpanel.report(g, v)]
    assert not any(track_off in t for t in after)
    assert any(VD.part_name(v, "tracks") in t for t in after if t not in before)


def test_the_crew_is_told_in_their_own_voices_and_the_shooter_only_what_shows(g, monkeypatch):
    p = g.player
    mine = tank(g, "m4", side=p.side, x=p.x + 6, y=p.y + 6)
    p.vehicle = mine
    mine.crew_actors.append(p)
    mine.player_crewed, mine.player_station = True, "commander"
    n = len(g.messages)
    VD.break_part(g, mine, "tracks", VD.OUT, side="L")
    VD.break_part(g, mine, "traverse", VD.OUT)
    said = [m.text for m in list(g.messages)[n:]]
    # (in the crew's own words: one of the army's lines for it, not the same sentence every time)
    from fow import speechdir

    def one_of(seat, key):
        who = CR.name(mine.vt, seat)
        return next((t for t in said if t.startswith(who) and any(line in t for line in speechdir.pool(mine.nation, key)[0])),
                    None)

    assert one_of("driver", "v_track_out_l") and one_of("gunner", "v_traverse")
    assert [line for _t, line in VD.peek(mine)["log"]][:1] == [one_of("driver", "v_track_out_l")]
    # ---- the shooter: something to see for a bounce, something else for a penetration, and no part named
    p.vehicle = None
    mine.player_crewed = False
    foe = tank(g, "pz4", side="axis", x=p.x + 8, y=p.y)
    g.messages.clear()
    foe.ai["gunnery"] = 9.9                                   # (a crew that sits tight, so there is something to look at)
    monkeypatch.setattr(L, "strike", lambda *a, **k: ("hull_side", 0.0, "L", 0.9))
    VD.resolve(g, foe, 10, 100, p.x, p.y, p, "a test gun")
    bounce = [m.text for m in g.messages]
    g.messages.clear()
    VD.resolve(g, foe, 400, 100, p.x, p.y, p, "a test gun")
    through = [m.text for m in g.messages]
    assert foe.ai.get("holes") or foe.dead
    assert bounce and through and not set(bounce) & set(through)
    for secret in VD.damage_list(foe) + ["engine dead", "transmission", "radiator", "fuel tank", "racks", "penetrat",
                                         "hit points", "%"]:      # (what her own crew would call it)
        assert not any(secret in t for t in bounce + through), (secret, bounce, through)


def test_the_look_box_shows_an_enemy_only_from_outside(g):
    ps = play(g)
    foe = tank(g, "pz4", side="axis")
    foe.parts.update(engine=VD.OUT, transmission=VD.OUT, radio=VD.OUT, traverse=VD.OUT, sight=VD.OUT, ammo=VD.DAMAGED)
    VD.rec(foe)["wounded"] = ["gunner"]
    foe.crew = 3
    def look(v, friend=False, d=20):
        return " ".join(t for t, _ in ps._vehicle_state_lines(v, friend, d))

    text = look(foe)
    for secret in VD.damage_list(foe) + ["engine", "transmission", "radio", "traverse", "sight", "ammunition", "crew 3",
                                         "wounded", "abandoned", "hp"]:
        assert secret not in text, (secret, text)
    whole = look(tank(g, "pz4", side="axis", y=CY + 12))
    assert text == whole                                 # she reads exactly as one that has not been touched
    # stopped, its crew dead inside: still nothing to say it is finished
    foe.crew, foe.abandoned = 0, True
    VD.rec(foe)["silent"] = g.turn
    assert look(foe) == whole
    # what does show: a track off, holes, flame, open hatches
    foe.parts["tracks"] = VD.OUT
    foe.ai["holes"] = 2
    VD.rec(foe)["fire"] = {"stage": 2, "where": "ammo", "since": g.turn, "cook": g.turn + 40}
    foe.burning = 30
    VD.rec(foe)["bailed"] = g.turn
    shows, from_afar = VD.visible_damage(foe), VD.far_damage(foe)
    assert len(shows) >= 4 and all(w in look(foe) for w in shows)
    # ... and from far off without glasses, only the fire
    far = look(foe, d=200)
    assert from_afar and all(w in far for w in from_afar) and not any(w in far for w in shows if w not in from_afar)
    # our own, within shouting distance, tells everything
    own = tank(g, "m4", side=g.player.side, x=CX + 10)
    own.parts["engine"] = VD.OUT
    assert VD.broken_word(own, "engine") in look(own, True, 5)


def test_a_wreck_keeps_what_was_done_to_it_and_the_record_credits_it(g, monkeypatch):
    from fow import reportcard
    p = g.player
    v = tank(g, "m4", side="axis")
    v.ai["gunnery"] = 1.0
    g.bail_out = lambda vv, n, cat: setattr(vv, "crew", 0)
    monkeypatch.setattr(L, "strike", lambda *a, **k: ("hull_side", 0.0, "L", 0.5))
    for _ in range(40):
        if v.abandoned or v.dead:
            break
        VD.resolve(g, v, 400, 100, v.x, v.y - 20, p, "a bazooka", kind="heat")
    assert v.abandoned or v.dead
    assert g.stats["vehicles_killed"] == 1 and VD.peek(v)["killer"]["by"] == "you"
    where = L.ZONE_WORD["hull_side"]
    words = "; ".join(VD.wreck_words(v))
    assert where in words and "a bazooka" in words              # where it was holed, and with what
    if not v.dead:
        VD.rec(v)["fire"] = {"stage": 2, "where": "ammo", "since": g.turn, "cook": g.turn}
        v.burning = 5
        VD.burn(g, v)
    assert v.dead and g.stats["vehicles_killed"] == 1           # burning out afterwards is not a second kill
    assert VD.peek(v)["burnt"]
    lines = VD.loss_lines(g)
    assert len(lines) == 1 and v.vt.name in lines[0] and "you" in lines[0] and where in lines[0]
    assert any(v.vt.name in t for t, _ in reportcard.lines(g))


def test_the_animation_state_is_all_in_one_place(g):
    v = tank(g, "pz4")
    st = VD.anim_state(v, g.turn)
    assert st["fire_stage"] == 0 and st["events"] == [] and st["hatches"] in ("shut", "commander")
    combat.hit_vehicle(g, v, 10, 100, *from_octant(v, 0), None, "a test gun", kind="ap")
    st = VD.anim_state(v, g.turn)
    t, x, y, zone, outcome, kind, side, origin = st["events"][-1]
    assert (t, x, y) == (g.turn, v.x, v.y) and outcome in ("bounce", "ricochet", "gear", "spall") and kind == "ap"
    assert origin == from_octant(v, 0) and side in ("L", "R") and zone in L.ZONES
    assert VD.anim_state(v, g.turn + 60)["events"] == []            # only the last few seconds
    VD.ignite(g, v, "engine")
    VD.rec(v)["turret_off"] = True
    st = VD.anim_state(v)
    assert st["fire_stage"] == 1 and st["fire_where"] == "engine" and st["turret_off"] and st["parts"] is v.parts


# ---------------------------------------------------------------- saves
def test_an_old_saves_vehicle_loads_sane(g, monkeypatch):
    v = tank(g, "pz4")
    st = dict(v.__dict__)
    for k in ("struct", "dmg", "_cells", "_size", "_manned"):
        st.pop(k, None)
    # as it was written before: hp a number of its own, and the parts of the day
    st["hp"] = v.vt.hp * 0.5
    st["parts"] = {k: s for k, s in v.parts.items() if k not in ("sight", "traverse", "radiator")}
    st["parts"]["optics"] = VD.DAMAGED
    st["parts"]["turret"] = VD.OUT
    old = Vehicle.__new__(Vehicle)
    old.__setstate__(pickle.loads(pickle.dumps(st)))
    assert set(old.parts) == set(VD.parts_for(old.vt))
    assert old.parts["sight"] == VD.DAMAGED and old.parts["traverse"] == VD.OUT and old.parts["radiator"] == VD.OK
    assert old.hp == pytest.approx(v.vt.hp * 0.5) and 0 < old.struct < 1
    assert old.dmg is None and VD.fire_stage(old) == 0 and VD.anim_state(old)["events"] == []
    # older still: plain flags
    st2 = dict(st)
    del st2["parts"]
    st2.update(engine=False, tracks=True, gun_ok=True, hp=0)
    older = Vehicle.__new__(Vehicle)
    older.__setstate__(st2)
    assert not older.engine and older.gun_ok and older.struct == 1.0 and older.hp == 0
    # and a vehicle of today goes round a pickle whole
    VD.ignite(g, v, "fuel")
    VD.crew_hit(g, v, "loader", None, "test", False, severity="wounded")
    again = pickle.loads(pickle.dumps(v))
    assert again.dmg == v.dmg and again.parts == v.parts and again.hp == v.hp
    # an old burning vehicle (a bare countdown) is picked up as a fire
    older.dead = False
    older.struct = 0.0
    older.burning = 12
    older.x, older.y = v.x + 8, v.y
    g.add_vehicle(older)
    monkeypatch.setattr(g.rng, "random", lambda: 0.5)    # (the dice held: it neither spreads nor dies this turn)
    VD.burn(g, older)
    assert VD.fire_stage(older) >= 1


def test_a_tank_does_not_fire_through_its_own_or_through_a_hulk(g):
    sh = tank(g, "tiger", side="allies", facing=0, x=14, y=28)
    tgt = tank(g, "m4", side="axis", facing=4, x=44, y=28)
    assert not VD.hull_in_lane(g, sh, tgt.x, tgt.y, tgt)
    friend = tank(g, "pz4", side="allies", facing=0, x=28, y=28)
    assert VD.hull_in_lane(g, sh, tgt.x, tgt.y, tgt)
    scrap(g, friend)
    hulk = tank(g, "t34_76", side="axis", facing=4, x=30, y=28)
    assert not VD.hull_in_lane(g, sh, tgt.x, tgt.y, tgt)          # a live enemy in front of another is fair game
    hulk.abandoned = True
    assert VD.hull_in_lane(g, sh, tgt.x, tgt.y, tgt)              # a hulk would only soak the round up
