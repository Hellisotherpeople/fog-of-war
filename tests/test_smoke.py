"""Smoke tests: every battle starts and runs, every service starts, saves load, the war at sea goes on.

    python -m pytest tests            (pip install pytest)
    python tests/test_smoke.py        (no pytest needed)

The first of them are "does the whole thing hold together" runs of the real game, headless.  The rest
are the behaviours that have no file of their own yet, each on ground the test lays itself (scene.py).
FOW_DEBUG=1 makes an exception inside any soldier's AI fail the test instead of being swallowed.
"""
from __future__ import annotations

import math
import os
import sys
import tempfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("FOW_HOME", tempfile.mkdtemp(prefix="fow_home_"))   # never the player's saves or memorial
os.environ["FOW_DEBUG"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fow.settings as FS  # noqa: E402
FS.SETTINGS_PATH = os.path.join(tempfile.mkdtemp(prefix="fow_test_"), "settings.json")

from fow.data.theatres import THEATRES  # noqa: E402
from fow.data.items import ITEMS  # noqa: E402
from fow.game import Game  # noqa: E402


from scene import FakeApp  # noqa: E402,F401
from scene import (enemies, enemy, field, house, man, objective, play, post, put, radio, section,  # noqa: E402
                   tank, turns, until, vehicle, wounded)


# ============================================================================ the whole thing, generated
def test_every_theatre_starts_and_runs():
    for th, t in THEATRES.items():
        for side in ("allies", "axis"):
            nat = t["sides"][side][0][0]
            g = Game(th, nat, seed=11, setup={"battlefield": "standard"})
            turns(g, 15)
            assert g.player is not None and g.actors, (th, nat)


def test_services_start():
    cases = [("guadalcanal42", "usa", "fighter_pilot", "air", "random"),
             ("bocage44", "uk", "bomber_pilot", "air", "air:strategic"),
             ("guadalcanal42", "japan", "admiral", "navy", "sea:carrier"),
             ("omaha44", "usa", "sailor", "navy", "random"),
             ("okinawa45", "usa", "sub_commander", "navy", "random"),
             ("crete41", "germany", "bombardier", "air", "random")]
    for th, nat, role, sv, sc in cases:
        g = Game(th, nat, role=role, seed=4, setup=dict(service=sv, scenario=sc, battlefield="standard"))
        turns(g, 20)
        assert g.player.role == role, (th, role, g.player.role)


def test_save_and_load_aboard():
    d = tempfile.mkdtemp(prefix="fow_save_")
    for role, sc, sv, th in (("sailor", "sea:carrier", "navy", "okinawa45"),
                             ("bombardier", "air:strategic", "air", "bocage44")):
        g = Game(th, "usa", role=role, seed=7, setup={"battlefield": "standard", "service": sv, "scenario": sc})
        turns(g, 30)
        path = os.path.join(d, role + ".pkl")
        g.save(path)
        g2 = Game.load(path)
        turns(g2, 30)
        assert g2.domain == "aboard" and g2.aboard["kind"] == ("ship" if sv == "navy" else "plane")


def _carrier(seed=7, scenario="sea:carrier", **setup):
    return Game("okinawa45", "usa", role="sailor", seed=seed,
                setup=dict({"battlefield": "standard", "service": "navy", "scenario": scenario}, **setup))


def test_ship_is_full_size():
    g = _carrier(ship="essex")
    assert {"hangar", "flight"} <= set(g.aboard["decks"])
    assert g.aboard["frame"].L * 2 >= 250             # two metres a tile, an Essex 270 m: nothing aboard is a toy


def test_carrier_battle_goes_somewhere():
    """With nobody conning her, the captain must take her into the fight - not steam off for ever."""
    from fow import aboard as AB, shipboard as SB
    g = _carrier()
    play(g)
    ss, me = g.skysea, AB.ship_of(g)
    hp0 = {s.id: s.hp for s in ss.ships if s.side != me.side}
    scratched = False
    for _ in range(4 * 360):                       # four hours in 10-second steps
        SB.fast_step(g, 10)
        g.aboard["task"] = None
        # (hit at any time: a damaged ship may be patched up, or sunk and gone, by the end)
        scratched = scratched or any(s.hp < hp0.get(s.id, 0) for s in ss.ships if s.side != me.side) or \
            any(sid not in {s.id for s in ss.ships} for sid in hp0)
        if ss.over or not me.alive:
            break
    theirs = [s for s in ss.ships if s.side != me.side]
    assert scratched, "four hours and not a scratch on the enemy"
    if theirs:                                     # (none left: sunk, every one)
        near = min(math.hypot(s.x - me.x, s.y - me.y) for s in theirs)
        assert near < 400, f"the carrier wandered {near:.0f} tiles from the enemy"


def test_fast_forward_stops_for_the_watch():
    from fow import shipboard as SB
    g = _carrier(seed=3, scenario="sea:convoy")
    play(g)
    t0 = g.turn
    assert any(SB.fast_step(g, 30) for _ in range(2000)) and g.turn > t0


def test_navy_goes_back_to_base_and_sails_again():
    """Out of fuel after a win: back to base, anchor, refit, ashore on liberty and back, then new orders."""
    from fow import aboard as AB, naval as NV, shipboard as SB
    g = _carrier(seed=3, scenario="sea:surface")
    ps = play(g)
    ss, me = g.skysea, AB.ship_of(g)
    for sh in ss.ships:
        if sh.side != me.side:
            sh.hp, sh.sunk = -1, True
    me.fuel = 25.0
    for _ in range(200):
        SB.fast_step(g, 30)
        g.aboard["task"] = None
        if g.aboard.get("condition") == "port":
            break
    assert g.aboard["condition"] == "port", ss.mission
    for _ in range(40):
        if NV.can_go_ashore(g)[0]:
            break
        SB.fast_step(g, 600)
    NV.go_ashore(ps)
    assert g.domain == "land" and g.ship_ashore is not None
    NV.return_aboard(ps)
    assert g.domain == "aboard" and g.aboard["condition"] == "port"
    for _ in range(600):
        SB.fast_step(g, 300)
        g.aboard["task"] = None
        if g.aboard.get("condition") != "port" and g.skysea.mission.get("kind") != "rtb":
            break
    assert g.skysea.mission["kind"] != "rtb" and AB.ship_of(g).fuel >= 99


def _rear(g, kind):
    """A sector of ours with that installation in it: one the war map has, or failing that the first of our
    sectors behind the line with it added (its ground is only generated when you get there)."""
    side, st = g.player.side, g.strategic
    for s in st.sectors():
        if s.control == side and s.installs(side, kind):
            return s
    s = next(s for s in st.sectors() if s.control == side and s.playable and not st.is_front(s, side))
    s.installations.append([kind, side, True])
    s.saved = None
    return s


def test_base_staff_and_orders():
    """A headquarters has an adjutant who gives real orders, a clerk who pays you; staff stay at their posts."""
    from fow import base as BASE
    from fow.skysea_exit import to_land
    g = Game("bocage44", "usa", "rifleman", seed=5, setup={"battlefield": "standard", "seamless": False})
    ps = play(g)
    s = _rear(g, "hq")
    g.map = None
    to_land(g, s)
    assert {"adjutant", "clerk", "mp"} <= {a.role for a in BASE.staff_here(g)}
    adj = next(a for a in BASE.staff_here(g) if a.role == "adjutant")
    g.player.rank = 0                               # (a private is sent on no patrols: the guard is on his board)
    offers = BASE.offer_orders(g, adj)
    BASE.give_order(ps, adj, next(o for o in offers if o["kind"] == "guard"))
    assert g.base_order["kind"] == "guard" and ps._order_plan() is not None
    g.map = None                                    # staff come back on a revisit
    to_land(g, s)
    assert {"adjutant", "clerk", "mp"} <= {a.role for a in BASE.staff_here(g)}


def test_supply_run():
    """The motor sergeant's supply run: a truck of your own, driven to the tanks in the next sector."""
    from fow import base as BASE
    from fow import maintenance as MT
    from fow.skysea_exit import to_land
    g = Game("kursk43", "ussr", "rifleman", seed=5, setup={"battlefield": "standard", "seamless": False})
    ps = play(g)
    p = g.player
    g.map = None
    to_land(g, _rear(g, "motor_pool"))
    who = next(a for a in BASE.staff_here(g) if a.role == "motor_sergeant")
    BASE._motor_choice(ps, who, "supply_run", [])
    o = g.base_order
    assert o and o["kind"] == "supply_run"
    t = BASE._supply_truck(g, o)
    assert t is not None and t.ai["cargo"] == MT.TRUCK_CARGO
    plan = ps._order_plan()
    plan[1]()                                       # Enter: walk to the truck and get in
    for _ in range(400):
        if not ps.travel_path:
            break
        ps.anim = ps.anim_next = 0
        g.effects = []
        ps.tick()
    assert p.vehicle is t
    for _ in range(abs(o["sector"][0] - g.sector.x) + abs(o["sector"][1] - g.sector.y)):
        g.travel(BASE._next_edge(g, o["sector"]))
    assert (g.sector.x, g.sector.y) == tuple(o["sector"]) and p.vehicle is t
    BASE.update(g)
    assert o.get("primed")


def test_rear_roads_and_supply():
    """Behind the line the roads are busy; cut one and what comes up it is short, and so is every front
    that has no other road."""
    from fow import rear as RR
    from fow.combat import destroy_vehicle
    from fow.skysea_exit import to_land
    g = Game("kursk43", "ussr", "rifleman", seed=3, setup={"battlefield": "standard"})
    st = g.strategic
    p = g.player
    st.compute_supply()
    # interdiction on the war map: the busiest road in our rear, cut
    lanes = [(v, k) for k, v in st.traffic.items() if k[0] == p.side and
             not st.is_front(st.at(k[1], k[2]), p.side) and st.at(k[1], k[2]).playable]
    assert lanes
    v, k = max(lanes)
    s = st.at(k[1], k[2])
    fed = st.fed_by(p.side, s)
    assert fed
    here = st.supply_of(p.side, s)
    before = {f.name: st.supply_of(p.side, f) for f in fed}
    st.interdict(p.side, s, 1.0, "a test")
    assert st.cut_of(p.side, s) > 0.9
    cut = st.supply_of(p.side, s)
    after = {f.name: st.supply_of(p.side, f) for f in fed}
    assert cut <= max(0.0, here - 0.5)
    assert all(after[n] <= before[n] + 1e-6 for n in before)        # (the ones with another road lose least)
    assert all(after[f.name] <= max(0.0, before[f.name] - 0.5) for f in st.fed_by(p.side, s) if f.name in before)
    for _ in range(12):                                      # the engineers mend it, in a few hours
        st.interdiction = {kk: vv * 0.94 for kk, vv in st.interdiction.items()}
    st.interdiction = {kk: vv * 0.3 for kk, vv in st.interdiction.items()}
    st.compute_supply()
    assert cut < st.supply_of(p.side, s) < here
    assert all(st.supply_of(p.side, f) >= after[f.name] - 1e-6 for f in fed)
    st.interdiction = {}
    st.compute_supply()
    assert st.supply_of(p.side, s) == here
    # and on the ground: convoys come and go, and a burnt-out lorry is a cut
    g.map = None
    to_land(g, s)
    assert RR.lanes(g, p.side) is not None

    def trucks():
        return [v for v in g.vehicles if v.ai.get("convoy") and not v.dead and v.side == p.side]
    until(g, trucks, 4000)                                   # (this is the busiest road our side has)
    truck = trucks()[0]
    assert RR.describe(truck) and g.rear["convoys"]
    cut0 = st.cut_of(p.side, s)
    destroy_vehicle(g, truck, None, "a test")
    assert st.cut_of(p.side, s) > cut0


def test_a_generated_airfield_has_full_size_aircraft_and_keeps_them_when_you_leave():
    """... and the hills and the floors with them."""
    import numpy as np
    from fow import parked as PK
    from fow.skysea_exit import to_land
    g = Game("bocage44", "usa", role="rifleman", seed=3, setup={"battlefield": "standard"})
    p = g.player
    s0 = _rear(g, "motor_pool")
    s0.installations = [["airfield", p.side, True]]
    s0.saved = None
    g.map = None
    to_land(g, s0)
    m = g.map
    recs = m.__dict__.get("parked") or []
    assert len(recs) >= 3
    assert all(r["w"] * r["h"] >= 20 for r in recs)
    assert not any(r["model"] in PK.CARRIER_OK for r in recs)           # (no carrier types ashore in France)
    elev = m.elev.copy()
    storeys = dict(m.__dict__.get("storeys") or {})
    g._save_map()
    m2 = g._load_map(s0)
    assert m2.__dict__.get("parked") == recs
    assert np.allclose(m2.elev, elev) and dict(m2.__dict__.get("storeys") or {}) == storeys


def test_parked_aircraft_are_full_size():
    """Aircraft on the ground are as big as they were (a B-17 sixteen tiles across), each tile the part it is;
    they're named when you look, and they burn."""
    import random
    from fow import parked as PK, tiles as T
    from fow import shipyard as SY
    from fow.combat import damage_tile
    from fow.skysea import Ship
    assert PK.box("bf109", 0) == (5, 5) and PK.box("b17", 0)[0] >= 15 and PK.box("f6f", 1, True) == (5, 3)
    S, L, grid = PK.grid("he111")
    flat = [c for row in grid for c in row]
    assert flat.count("ac_engine") >= 4 and flat.count("ac_body") >= L - 1 and flat.count("ac_wing") >= 6
    # one standing on a field
    g = field()
    m = g.map
    assert PK.fits(m, "p47", 20, 20, 0)
    rec = PK.place(m, "p47", 20, 20, 0, "usa")
    assert not PK.fits(m, "p47", 22, 22, 0)                 # (no room for another on top of it)
    parts = PK.cells(rec["model"], rec["x"], rec["y"], rec["facing"], rec["folded"])
    assert all(T.DEFS[int(m.t[x, y])].key == k for x, y, k in parts)
    bx, by = next((x, y) for x, y, k in parts if k == "ac_body")
    assert PK.at(m, bx, by) is rec and "P-47" in PK.describe(m, bx, by) and not T.WALK[m.t[bx, by]]
    wings = [(x, y) for x, y, k in parts if k == "ac_wing"]
    assert wings and all(T.WALK[m.t[xy]] and T.COST[m.t[xy]] > 150 for xy in wings)     # (under a wing, stooping)
    # it burns: a fuselage destroyed goes up and leaves a wreck
    damage_tile(g, bx, by, 10000)
    assert T.DEFS[int(m.t[bx, by])].key == "ac_wreck" and g.pending_explosions
    # a carrier's flight deck: the air group spotted aft, wings folded
    ship = Ship("essex", "allies", "usa", 0, 0, 0, rng=random.Random(1))
    decks, _order, _fr = SY.build(ship, random.Random(2))
    fl = decks["flight"].map.__dict__.get("parked") or []
    assert len(fl) >= 12 and all(r["folded"] or r["model"] == "sbd" for r in fl)
    assert any(r["model"] in ("sbd", "sb2c") for r in fl) and any(r["model"] == "tbf" for r in fl)


# ============================================================================ data: no map at all
def test_everyone_is_armed():
    """Every role in every army goes armed - except medics and chaplains, where their army sent them unarmed."""
    import random
    from fow.data.nations import NATIONS
    from fow.data.roles import ROLES, build_kit
    rng = random.Random(3)
    for nat in NATIONS:
        for role in ROLES:
            for year, pac in ((1942.5, False), (1944.6, True)):
                k = build_kit(rng, nat, year, role, pacific=pac)
                arms = [k["wield"]] if k["wield"] else []
                arms += [i for i, _ in k["items"] if ITEMS[i].kind in ("gun", "melee")]
                if role not in ("medic", "chaplain"):
                    assert arms, (nat, role, year)
                if role == "medic" and not arms:
                    assert any(i == "brassard" for i, _ in k["items"]), (nat, role, "unarmed and no armband")


# ============================================================================ the guns and the aircraft
def _battery(g, bid="us_105", side=None, away=(0, -3)):
    """The only battery on the war map: `bid`, in the sector `away` from this one (its guns are a number, not
    vehicles on this field), unless `away` is None and it stands here."""
    from fow.data.vehicles import BATTERIES
    f = g.support.fires
    f.batteries.clear()
    side = side or g.player.side
    sec = (g.sector.x + away[0], g.sector.y + away[1]) if away else (g.sector.x, g.sector.y)
    return f._add_battery(g, side, g.side_nation(side), BATTERIES[bid], sec)


def test_a_call_for_fire_is_fired_by_a_real_battery_from_its_own_rounds():
    g = field(role="officer")
    p = g.player
    radio(p)
    b = _battery(g)
    rounds = b.ammo
    assert g.support.request_fire(p.side, 40, 30, caller=p)
    assert b.mission["player"] and b.mission["caller"] == p.id
    until(g, lambda: g.shells, 300)                   # (on its way: nothing else on this field fires shells)
    assert b.fired > 0 and b.ammo == rounds - b.fired
    assert all(s["side"] == p.side and math.hypot(s["x"] - 40, s["y"] - 30) < 60 for s in g.shells)


def test_no_guns_free_in_range_or_with_rounds_means_no_fire():
    g = field(role="officer")
    p = g.player
    radio(p)
    b = _battery(g)
    assert g.support.fires.ready(g, p.side, pos=(40, 30)) == [b]
    b.mission = dict(target=("sector", b.sec, None), rounds=4, start=g.turn + 10 ** 6)     # busy with somebody else's
    assert not g.support.request_fire(p.side, 40, 30, caller=p)
    b.mission = None
    b.ammo = 0
    assert not g.support.request_fire(p.side, 40, 30, caller=p)
    b.ammo = 40
    b.sec = (g.sector.x, g.sector.y - 400)              # far beyond any gun's reach
    assert not g.support.request_fire(p.side, 40, 30, caller=p)
    assert b.mission is None and b.fired == 0


def test_aircraft_come_from_a_squadron_which_has_only_so_many():
    from fow.fires import Squadron
    g = field()
    p = g.player
    f = g.support.fires
    q = Squadron(f._id(), p.side, "usa", "p47", (g.sector.x, g.sector.y - 10), 2, "a test squadron (P-47)")
    f.squadrons[:] = [q]
    assert g.support.launch_sortie(p.side, target=(40, 30), quiet=True)
    up = [ac for ac in g.support.aircraft if ac.squadron == q.id]
    assert up and q.ready(g.turn) == 2 - len(up)
    f.plane_lost(g, q)
    assert q.planes == 1 and q.lost == 1
    q.out = q.planes                                    # the rest are up: nothing to send
    assert not g.support.launch_sortie(p.side, target=(40, 30), quiet=True)


def test_gunline_scenario_puts_you_on_a_gun_of_a_real_battery():
    g = Game("alamein42", "uk", seed=6, setup={"battlefield": "standard", "scenario": "gunline", "seamless": False})
    p = g.player
    b = g.support.fires.player_battery(g)
    assert p.role == "artilleryman" and p.vehicle is not None
    assert b is not None and p.vehicle.id in b.vids and b.sec == (g.sector.x, g.sector.y)


def test_armour_scenario_starts_you_at_the_hatch_at_first_light():
    """Whichever tank it is: the commander's seat, or the gunner's where two men are the whole crew."""
    from fow import senses as S
    from fow.vdamage import hatch_user
    g = Game("kursk43", "ussr", role="tank_crew", seed=3,
             setup={"battlefield": "standard", "scenario": "armour", "seamless": False})
    v = g.player.vehicle
    assert v is not None and v.player_station == hatch_user(v)
    assert S.daylight(g) > 0.8 and not g.is_dark


def _gun_line(g, n=2):
    """A battery of ours standing on this field: `n` 105s in a row, the player laying the first."""
    b = _battery(g, away=None)
    guns = [vehicle(g, 10, 10 + 6 * i, "m2a1_how", crewed_by_player=i == 0) for i in range(n)]
    for v in guns:
        v.ai["battery"] = b.id
    b.vids, b.pos = [v.id for v in guns], (10, 10)
    guns[0].player_station = "gunner"
    return b, guns


def test_an_artilleryman_on_his_gun_fires_his_share_of_the_mission_with_enter():
    g = field(100, 48, role="artilleryman")
    ps = play(g)
    f = g.support.fires
    b, guns = _gun_line(g)
    assert f.player_battery(g) is b
    f.start(g, b, ("map", (g.sector.x, g.sector.y), (80, 20)), None, 6, delay=5, silent=True)
    m = b.mission
    share = m["player_total"]
    assert 0 < share < 6                               # (the other gun has the rest)
    until(g, lambda: f.player_mission(g) is not None, 20)
    assert "FIRE MISSION" in g.player_orders
    mine, real = [], g.schedule_shell
    g.schedule_shell = lambda x, y, *a, **kw: (mine.append((x, y)) if a[5] is g.player else None, real(x, y, *a, **kw))
    for _ in range(share):
        guns[0].reload = 0
        ps._order_plan()[1]()
    assert m["player_fired"] == share and m["player_left"] == 0 and f.player_mission(g) is None
    assert len(mine) == share and all(math.hypot(x - 80, y - 20) < 40 for x, y in mine)


def test_a_mortarman_fires_his_share_of_the_platoons_mission():
    g = field(100, 48, role="mortarman")
    ps = play(g)
    p = g.player
    f = g.support.fires
    b = _battery(g, "us_81", away=None)
    b.squad_id, b.pos = p.squad.id, p.pos
    assert p.weapon.t.cat == "mortar" and f.player_battery(g) is b
    f.start(g, b, ("map", (g.sector.x, g.sector.y), (10 + int(p.weapon.t.min_rng) + 20, 10)), None, 8, delay=0,
            silent=True)
    until(g, lambda: f.player_mission(g) is not None, 5)
    assert "FIRE MISSION" in f.order_text(g)
    ps._order_plan()[1]()
    assert b.mission["player_fired"] == 1


def test_counter_battery_comes_from_real_guns():
    """Counter-battery fire on a gun line is fired by real enemy batteries, from their own rounds - and with
    none able to, none comes."""
    from fow.data.vehicles import BATTERIES
    g = field(100, 48, role="artilleryman")
    f = g.support.fires
    mine, _guns = _gun_line(g)
    theirs = f._add_battery(g, "axis", "germany", BATTERIES["de_105"], (g.sector.x, g.sector.y + 3))
    rounds = theirs.ammo
    observer = enemy(g, 90, 40, role="radioman")
    radio(observer)
    report = dict(due=g.turn, observed=g.turn, side="axis", x=mine.pos[0], y=mine.pos[1],
                  mortar=False, error=6., source="forward observer", observers=[observer.id])
    g._counter_battery = [report]
    until(g, lambda: theirs.ammo < rounds, 300)
    assert theirs.fired > 0 and f.km(g, theirs, mine.sec, mine.pos) <= f.reach_km(g, theirs)
    f._end(g, theirs, "done")
    theirs.ammo = 0
    g.shells = []
    g._counter_battery = [dict(report, due=g.turn, observed=g.turn)]
    turns(g, 60)
    assert not any(s.get("side") == "axis" for s in g.shells)


# ============================================================================ tanks, trucks and their crews
def test_a_crew_puts_its_own_track_back_but_not_under_fire():
    from fow import maintenance as MT
    g = field()
    v = tank(g, 20, 20)
    v.tracks = False
    assert "track" in MT.repairs(v)
    v.ai["hit_turn"] = g.turn                         # being shot at: nobody climbs out
    MT._repair(g, v)
    assert not v.ai.get("maint") and not v.tracks
    v.ai["hit_turn"] = -9999
    slices = math.ceil(MT.TRACK_WORK / (v.crew * MT.STEP))        # the crew alone, in man-seconds
    for _ in range(slices - 1):
        MT._repair(g, v)
    assert not v.tracks
    MT._repair(g, v)
    assert v.tracks


def test_a_tank_fills_its_racks_from_the_truck_beside_it():
    from fow import maintenance as MT
    g = field()
    v = tank(g, 20, 20)
    v.ap = v.he = 0
    for _ in range(40):
        MT._rearm(g, v)
    assert v.ap + v.he == 0                           # nothing near to take them from
    truck = vehicle(g, 24, 20, "gmc")
    truck.ai["cargo"] = MT.TRUCK_CARGO
    for _ in range(40):
        MT._rearm(g, v)
    assert v.ap + v.he > 0 and truck.ai["cargo"] == MT.TRUCK_CARGO - (v.ap + v.he)


def test_a_truck_called_up_from_the_rear_brings_shells_to_the_tank():
    from fow import maintenance as MT
    from fow.sustain import stores
    g = field()
    v = tank(g, 30, 24)
    v.ap = v.he = 0
    dump = stores(g.sector, v.side)
    g.strategic.supply = dict(getattr(g.strategic, "supply", None) or {})
    g.strategic.supply[(v.side, g.sector.x, g.sector.y)] = 1.0      # (the road back is open)

    def trucks():
        return [t for t in g.vehicles if t.ai.get("supply_run")]
    dump.update(ammo=0.0, parts=0.0, materials=0.0)
    MT.call_truck(g, v.side, target=(v.x, v.y), why="a test")
    assert not trucks()                                 # an empty dump sends nothing
    dump["ammo"] = 100.0
    MT.call_truck(g, v.side, target=(v.x, v.y), why="a test")
    MT.call_truck(g, v.side, target=(v.x, v.y), why="a test")     # (asked twice: still the one truck)
    truck, = trucks()
    assert truck.squad.kind == "supply" and truck.ai["cargo"] == MT.TRUCK_CARGO and dump["ammo"] == 60.0
    until(g, lambda: v.ap + v.he > 0, 600)
    assert v.near(truck.x, truck.y) <= 8 and truck.ai["cargo"] == MT.TRUCK_CARGO - (v.ap + v.he)


def test_infantry_ride_on_a_tanks_hull_and_jump_down():
    from fow.entities import riding
    g = field()
    ps = play(g)
    p = g.player
    v = tank(g, 12, 10)
    assert not v.vt.seats
    ps._enter_vehicle(v)
    assert p.vehicle is v and riding(p) and p in v.passengers and not v.player_crewed
    ps._vehicle_choice(v, ("exit", None))
    assert p.vehicle is None and not p.ai.get("rider") and p not in v.passengers


def test_an_order_to_carry_shells_is_done_by_handing_the_crate_up_with_enter():
    from fow import maintenance as MT
    from fow.entities import Item
    g = field()
    ps = play(g)
    p = g.player
    sergeant = man(g, 9, 10, rank=3)
    v = tank(g, 12, 10)
    v.ap = v.he = 0
    g.duty.give(g, "shells", sergeant, (v.x, v.y), vid=v.id, base=0)
    order = g.duty._tasks()[-1]["uid"]
    crate = Item("shell_crate")
    crate.data = dict(rounds=MT.CRATE_ROUNDS)
    p.invent.hands = crate
    ps._order_plan()[1]()
    assert v.ai["handed_by_player"] == MT.CRATE_ROUNDS and p.invent.hands is None
    assert v.ap + v.he >= MT.CRATE_ROUNDS            # (and more, if the truck she called has come up meanwhile)
    g.duty.update(g)
    # (that order is done: he may well want more, but that is a new one)
    assert all(t["uid"] != order for t in g.duty._tasks()) and g.duty.done == 1 and g.duty.failed == 0


def test_a_thrown_track_stops_the_hull_not_the_gun_and_a_jammed_turret_fires_only_where_it_points():
    from fow import vdamage as VD
    from fow.combat import vehicle_fire_main
    g = field()
    v = tank(g, 20, 20)
    target = tank(g, 34, 20, "pz4", side="axis")      # due east of her
    v.parts["tracks"] = VD.OUT
    assert not v.mobile and not g.turn_vehicle(v, v.facing + 2)
    assert vehicle_fire_main(g, v, target.x, target.y, target, "ap")
    v.parts["tracks"] = VD.OK
    v.parts["turret"] = VD.OUT
    v.reload = 0
    v.turret = 4                                        # jammed pointing west
    assert not vehicle_fire_main(g, v, target.x, target.y, target, "ap")
    v.turret = 0
    assert vehicle_fire_main(g, v, target.x, target.y, target, "ap")


def test_machine_guns_pick_what_they_can_hurt():
    """A vehicle's machine gun fires at men and at what its rounds go through - not at a buttoned-up tank."""
    from fow import ai as AI
    g = field()
    mine = tank(g, 20, 20, "pz4", side="axis")
    assert (ITEMS[mine.vt.mgs[0]].pen or 0) < 25      # (a rifle-calibre gun)
    heavy = tank(g, 32, 20, "kv1")
    heavy.buttoned = True
    assert AI.mg_can_hurt(mine, [0], heavy) == 0        # sparks off the plate
    assert AI.mg_can_hurt(mine, [0], vehicle(g, 20, 30, "gmc")) == 2
    assert AI.mg_can_hurt(mine, [0], man(g, 26, 26)) == 2
    heavy.buttoned = False
    assert AI.mg_can_hurt(mine, [0], heavy) == 1        # a head out of the hatch


def test_a_tank_commander_with_his_head_out_sees_over_the_maize():
    import numpy as np
    from fow.vdamage import hatch_user
    g = field(160, 60, theatre="kursk43", nation="ussr", role="tank_crew", at=(20, 30))
    g.map.fill(24, 0, 160, 60, "corn")
    g.map.refresh()
    v = vehicle(g, 20, 30, "t34_76", crewed_by_player=True)
    v.player_station = hatch_user(v)

    def view():
        g.player_fov()
        xs, ys = np.nonzero(g.map.visible)
        return float(np.hypot(xs - v.x, ys - v.y).max()), len(xs)
    v.buttoned = False
    far, seen = view()
    v.buttoned = True
    far_shut, seen_shut = view()
    assert far > 45 and far > far_shut + 10 and seen > seen_shut, (far, far_shut, seen, seen_shut)


def _clock(g, hour, minute=0):
    g.clock = (hour * 3600 + minute * 60 - g.start_dt.hour * 3600 - g.start_dt.minute * 60) % 86400
    g._daylight_cache = g._moon_cache = None
    g.update_view_range()
    return g.view_range_cache


def test_the_sun_rises_when_it_really_rose_and_twilight_has_no_cliff():
    """Kursk, 5 July 1943: sunrise about 04:20 Moscow time."""
    from fow import senses as S
    g = field(theatre="kursk43", nation="ussr")
    _clock(g, 2, 30)
    assert S.daylight(g) < 0.2 and g.is_dark
    _clock(g, 4, 30)
    assert S.daylight(g) > 0.8 and not g.is_dark
    day = [_clock(g, 0, m) for m in range(0, 24 * 60, 5)]
    morning = day[2 * 12:6 * 12]
    assert all(b >= a - 0.01 for a, b in zip(morning, morning[1:])) and morning[-1] > 3 * morning[0]
    assert max(abs(b - a) for a, b in zip(day, day[1:] + day[:1])) < 8     # nowhere a jump to a few yards


def test_help_screen():
    """The help: every section draws; "Right now" knows where you are; / finds keys anywhere."""
    import tcod
    from fow import crew as C
    from fow.constants import SCREEN_H, SCREEN_W
    from fow.play import Key
    from fow.ui import HelpState
    g = field(theatre="kursk43", nation="ussr", role="tank_crew")
    v = vehicle(g, 10, 10, "t34_76", crewed_by_player=True)
    ps = play(g)
    h = HelpState(ps.app, play=ps)
    assert h.sections[0][0] == "Right now"
    seat = C.name(v.vt, v.player_station).lower()
    assert any(seat in str(r) for r in h.sections[0][1])
    con = tcod.console.Console(SCREEN_W, SCREEN_H, order="F")
    for i in range(len(h.sections)):
        h.sel = i
        h.render(con)
        assert h._lines
    h.on_key(Key(char="/"))
    for c in "hatch":
        h.on_key(Key(char=c))
    assert any(r[0] == "h" and r[1] == "Vehicles" for r in h._rows())
    h.render(con)


# ============================================================================ the lie of the land, and floors
def _ridge(g, x, height=12.0, half=11):
    """A ridge running north to south across the field, its crest along column `x`."""
    import numpy as np
    e = np.zeros(g.map.t.shape, np.float32)
    for dx in range(-half, half + 1):
        e[x + dx, :] = height * (1 - abs(dx) / (half + 1))
    g.map.elev = e                                    # (a new array: the map remembers whether the old one was flat)


def test_a_crest_hides_the_far_side_and_the_high_ground_sees_both():
    import tcod
    from fow import relief as R
    from fow import senses as S
    g = field()
    p, m = g.player, g.map
    west, east, top = man(g, 16, 20), enemy(g, 46, 20), man(g, 31, 30)
    put(g, p, 16, 24)
    g.player_fov()
    assert S._sight_line(g, west, east) and m.visible[46, 24]          # flat: plain view
    _ridge(g, 31)
    assert not R.crest_clear(m, tcod.los.bresenham(west.pos, east.pos), 1.6, 1.6)
    assert not S._sight_line(g, west, east) and not S._sight_line(g, east, west)
    assert S._sight_line(g, top, west) and S._sight_line(g, top, east)
    g.player_fov()
    assert m.visible[31, 24] and not m.visible[46, 24]


def test_uphill_is_slow_going():
    from fow import relief as R
    g = field()
    assert R.climb(g.map, 25, 20, 26, 20) == 1.0
    _ridge(g, 31)
    assert R.climb(g.map, 25, 20, 26, 20) > 1.3 and R.climb(g.map, 26, 20, 25, 20) < 1.0


def test_generated_mountains_have_height():
    g = Game("cassino44", "uk", "rifleman", seed=4, setup={"battlefield": "standard", "seamless": False})
    assert g.map.elev.max() - g.map.elev.min() > 15


def test_a_named_height_stands_up_out_of_the_generated_ground():
    """What the map calls a hill is one: the same ground with the name on it is higher there."""
    import numpy as np
    from fow import relief as R
    from fow.gamemap import Objective
    from fow.mapgen import Gen
    gen = Gen(dict(w=180, h=120, biome="farmland", climate="summer", seed=2, attacker_edge="N", defender_side="axis",
                   fort=1, lang="fr", theatre="x", roads=["N", "S"], installations=[]))
    m = gen.run()
    dry = np.ones(m.t.shape, bool)
    for deep, _level in gen.wet:
        dry &= np.asarray(deep) == 0                    # (water lies level in its hollow, whatever it is called)
    xs, ys = np.nonzero(dry)
    k = int(np.argmin(np.hypot(xs - m.w // 2, ys - m.h // 2)))
    spot = Objective("the crossroads", int(xs[k]), int(ys[k]), 6)
    m.objectives.append(spot)
    R.make(gen)
    plain = float(m.elev[spot.x, spot.y])
    spot.name = "Hill 112"
    R.make(gen)
    assert m.elev[spot.x, spot.y] >= plain + 10


def test_stairs_give_height_and_a_cellar_keeps_the_shells_off():
    from fow import actions as A
    from fow import relief as R
    from fow.combat import explode
    g = field()
    p = g.player
    h = house(g, 20, 20, cellar=True)
    put(g, p, *h.stairs)
    assert A.climb(g, p, 1) and p.z == 1 and R.eye_height(p) > 4
    assert A.climb(g, p, -1) and p.z == 0
    put(g, p, *h.trapdoor)
    assert A.climb(g, p, -1) and p.z == -1
    assert any(A.move(g, p, dx, dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))   # the cellar has floor
    tx, ty = h.trapdoor
    put(g, p, tx, ty, -1)
    above = man(g, tx - 4, ty)                          # in the room over his head, as far from the burst the other way
    explode(g, tx - 2, ty, 250, 4, attacker=None, source="a test shell")

    def lost(a):
        return sum(a.body.max.values()) - sum(a.body.hp.values())
    assert lost(above) > 0 and lost(p) < lost(above) / 3
    assert A.climb(g, p, 1) and p.z == 0                # (the trapdoor still there to come up by)


# ============================================================================ a section and its errands
def _your_section(g, n=4):
    """You lead it: `n` riflemen of yours in a row to your east."""
    p = g.player
    return [man(g, p.x + 1 + i, p.y, squad=p.squad) for i in range(n)]


def _dead(g, a):
    a.body.dead = True
    g.kill(a, None)
    return a


def test_a_targeted_order_offers_the_objective_first_then_the_enemy_and_enter_takes_the_first():
    import tcod.event as E
    from fow.cmdui import proposals
    from fow.play import Key
    g = field(role="squad_leader")
    ps = play(g)
    p = g.player
    sq = p.squad
    _your_section(g)
    ob = objective(g, 40, 30)
    them = enemies(g, 40, 10)
    for e in them.members:
        g.brains[p.side].report(e, g.turn)              # (seen, and reported)
    props = proposals(g, "flank", [sq], p.pos)
    assert props[0][1] == (ob.x, ob.y)
    lead = them.leader
    assert any(math.hypot(x - lead.x, y - lead.y) < 8 for _label, (x, y), _col in props[1:])
    ps.cmd_orders()
    pop = ps.popups[-1]
    pop.sel = next(i for i, o in enumerate(pop.options) if o[1] == "flank")
    ps.popup_select()
    assert ps.popups[-1].options[-1][1] == "pick"       # (or anywhere else on the map)
    ps.on_key(Key(sym=E.KeySym.RETURN))
    assert sq.order.kind == "flank" and tuple(sq.order.target) == (ob.x, ob.y)


def test_a_section_sent_to_scavenge_brings_back_the_dressings_of_the_dead():
    from fow import tasks as TK
    from fow.entities import Item
    g = field(role="squad_leader")
    p = g.player
    sq = p.squad
    _your_section(g)
    assert TK.available(g, sq, p.pos)["medical"][0] == 0
    for i in range(3):
        e = enemy(g, 18 + 3 * i, 16)
        for it in [it for it in e.inv if it.t.kind == "medical"]:
            e.remove_item(it)
        assert e.add_item(Item("bandage", 2)) is not None
        _dead(g, e)
    assert TK.available(g, sq, p.pos)["medical"][0] == 3
    TK.assign(g, sq, "medical", by=p)
    job = sq.task
    until(g, lambda: sq.__dict__.get("task") is None, TK.DURATION + 20)
    # (what they gathered, not what's in their pouches after: they patch each other up as they go)
    assert job["found"][ITEMS["bandage"].name] == 6
    assert TK.available(g, sq, p.pos)["medical"][0] == 0


def test_a_section_sent_for_the_wounded_carries_a_man_to_the_aid_post():
    from fow import tasks as TK
    g = field(role="squad_leader")
    p = g.player
    sq = p.squad
    _your_section(g)
    post(g, "aid", 40, 30)
    w = wounded(g, 20, 14, part="l_leg", bleed=0.0, down=True, squad=sq)
    assert TK.available(g, sq, p.pos)["casevac"][0] == 1
    TK.assign(g, sq, "casevac", by=p)
    job = sq.task
    until(g, lambda: w.ai.get("carried_by") is not None, 200)
    assert job["carried"] == {w.id}                     # (the errand's doing, not a passing mate's)
    until(g, lambda: w.ai.get("at_aid") is not None, 600)
    assert abs(w.x - 40) <= 2 and abs(w.y - 30) <= 2


def test_a_section_sent_for_prisoners_searches_the_man_and_marches_him_off():
    from fow import tasks as TK
    g = field(role="squad_leader")
    p = g.player
    sq = p.squad
    men = _your_section(g)
    pw = enemy(g, 20, 16)
    pw.state = "surrendered"
    assert TK.available(g, sq, p.pos)["prisoners"][0] == 1
    TK.assign(g, sq, "prisoners", by=p)
    until(g, lambda: pw.ai.get("searched"), 300)
    until(g, lambda: any(a.ai.get("escort_prisoner") == pw.id for a in men), 60)
    assert pw.ai["captor"] in {a.id for a in men} and pw.ai.get("credit") == p.id


def test_medevac():
    """Badly hit, with a radio: stretcher-bearers come on foot, carry you back, and weeks later you're back at
    the front, whole."""
    from fow import medevac as MV
    g = field()
    ps = play(g)
    p = g.player
    post(g, "aid", 40, 30)
    p.body.hp["l_leg"] = 3
    assert MV.can_call(g) == (False, "no radio: your own, your tank's, or a radioman beside you")
    radio(p)
    p.body.hp["l_leg"] = p.body.max["l_leg"]
    assert not MV.can_call(g)[0]                      # not hurt
    p.body.hp["l_leg"] = 3
    ok, why = MV.can_call(g)
    assert ok, why
    day0 = g.now()
    MV.call(ps)
    bearers = MV._bearers(g, g.medevac)
    assert len(bearers) == MV.TEAM and all(max(abs(b.x - 40), abs(b.y - 30)) <= 8 for b in bearers)
    until(g, lambda: p.ai.get("carried_by") is not None, 400)
    until(g, lambda: g.medevac is None, 4000)
    assert (g.now() - day0).days >= 7
    assert all(p.body.hp[k] == p.body.max[k] for k in p.body.hp) and p in g.actors


# ============================================================================ hand to hand
def _foe(g, aware=True):
    """A German at your elbow, east of you: facing you and ready, or (not `aware`) looking the other way."""
    p = g.player
    e = enemy(g, p.x + 1, p.y)
    e.ai["aware"] = {p.id: (1.0, g.turn)} if aware else {}
    e.face = -1 if aware else 1
    return e


def test_a_rifle_butt_wounds_a_man_somewhere_real():
    from fow import melee as ML
    g = field()
    p = g.player
    e = _foe(g)
    whole = dict(e.body.hp)
    for _ in range(40):
        if e.downed or not e.alive:
            break
        g.turn += 1
        e.ai["aware"] = {p.id: (1.0, g.turn)}
        ML.attack(g, p, e, "butt")
    hurt = [k for k in whole if e.body.hp[k] < whole[k]]
    assert hurt and (e.downed or not e.alive)


def test_two_men_locked_together_cannot_bring_a_rifle_round():
    from fow import actions as A
    from fow import melee as ML
    g = field()
    p = g.player
    e = _foe(g)
    assert p.weapon.t.cat != "pistol" and "grab" in ML.moves_for(g, p, e)
    for _ in range(160):
        g.turn += 1
        e.ai["aware"] = {p.id: (1.0, g.turn)}
        ML.attack(g, p, e, "grab")
        if ML.grappling(g, p) is e:
            break
    assert ML.grappling(g, p) is e and ML.grappling(g, e) is p
    assert A.fire(g, p, e.x, e.y, e) is None
    assert "grab" not in ML.moves_for(g, p, e) and "throw" in ML.moves_for(g, p, e)


def test_a_man_looking_the_other_way_can_be_taken_silently():
    from fow import melee as ML
    g = field()
    p = g.player
    ready = _foe(g)
    assert not ML.surprised(g, ready, p) and ML.moves_for(g, p, ready)[0] not in ("silent", "strangle")
    g.remove_actor(ready)
    e = _foe(g, aware=False)
    assert ML.surprised(g, e, p) and ML.moves_for(g, p, e)[0] in ("silent", "strangle")
    assert ML.odds(g, p, e, "strangle") > 0.9
    ML.attack(g, p, e)
    assert not e.alive or e.body.unconscious > 0 or ML.grappling(g, p) is e


def test_right_click_on_the_man_beside_you_offers_the_moves():
    from fow import melee as ML
    g = field()
    ps = play(g)
    e = _foe(g)
    ps.context_menu(e.x, e.y, 10, 10)
    offered = [o[1][1] for o in ps.popups[-1].options if isinstance(o[1], tuple) and o[1][0] == "melee"]
    assert offered == ML.moves_for(g, g.player, e)


# ============================================================================ men: skills, kit, talk
def test_training_puts_a_floor_under_what_a_mans_job_needs():
    """Every man's skills are a roll - any private might be a fine shot - but snipers stalk and shoot and
    medics close wounds."""
    import statistics
    from fow import skills as SK
    from fow.spawn import make_soldier
    g = field()
    rifles = [make_soldier(g, "usa", "rifleman") for _ in range(60)]
    snipers = [make_soldier(g, "usa", "sniper") for _ in range(20)]
    medics = [make_soldier(g, "usa", "medic") for _ in range(20)]
    for a in rifles + snipers + medics:
        assert set(a.skills) == set(SK.SKILLS) and all(0 <= v <= 10 for v in a.skills.values())
    assert min(a.skills["marksmanship"] for a in snipers) >= 5.0
    assert min(a.skills["stealth"] for a in snipers) >= 4.5
    assert min(a.skills["first_aid"] for a in medics) >= 4.0
    # the roll: riflemen differ, and some untrained man is a natural at something
    st = [a.skills["stealth"] for a in rifles]
    assert statistics.pstdev(st) > 0.8 and max(st) > 4.0


def test_the_record_has_a_skills_page():
    import tcod
    from fow.constants import SCREEN_H, SCREEN_W
    from fow.ui import StatusState
    g = field()
    ss = StatusState(play(g).app, g)
    ss.page = 1
    con = tcod.console.Console(SCREEN_W, SCREEN_H, order="F")
    ss.render(con)
    text = "".join(chr(c) for row in con.ch.T for c in row if 32 <= c < 0x10000)
    assert "SKILLS" in text


def test_item_flavor():
    """Every rifle has a maker and a serial, tags carry the man's name, letters come from home, a paper
    carries the real news of its date, and each army carries its own things."""
    import datetime
    import random
    from fow import flavor as FL
    from fow.data.roles import _personal
    from fow.entities import Item
    g = field()
    a = man(g, 14, 10)
    assert "serial" in a.weapon.data["flavor"]
    tags = next(i for i in a.inv if i.t.tool == "dogtags")
    assert a.name.upper() in tags.data["flavor"]
    let = Item("letter")
    FL.stamp(g, let, a)
    assert let.data["text"]
    paper = Item("stars_and_stripes")
    FL.stamp(g, paper, a)
    assert g.now().date() >= datetime.date(1944, 6, 6)                    # (this battle is after the landings)
    assert any(place in paper.data["text"] for place in ("FRANCE", "PARIS", "ROME"))
    r = random.Random(2)
    jp = {_personal(r, "japan", 1944, ("charm", "flag")) for _ in range(30)}
    assert jp & {"senninbari", "omamori", "yosegaki"}
    assert all(ITEMS[i].freq == 0 for i in ("welrod", "pervitin", "senninbari"))   # never in the ordinary loot pools


def test_use_things_where_they_lie():
    """A dressing on the ground is used without picking it up first."""
    from fow.combat import hit_actor
    from fow.entities import Item
    g = field()
    ps = play(g)
    p = g.player
    for i in list(p.inv):
        if i.t.kind == "medical":
            p.remove_item(i)
    g.map.add_item(p.x + 1, p.y, Item("bandage"))
    hit_actor(g, p, 30, "gunshot", None, "a test", part="l_arm")
    assert p.body.bleed_rate() > 0
    ps.cmd_apply()
    pop = ps.popups[-1]
    pop.sel = next(i for i, o in enumerate(pop.options) if isinstance(o[1], tuple) and o[1][0] == "near" and
                   o[1][1].tid == "bandage")
    ps.popup_select()
    assert p.body.bleed_rate() == 0
    assert not g.map.items_at(p.x + 1, p.y)             # (used up, off the ground)


def test_nearby_list():
    """V: the men and the things in view, each on its own list; Tab changes list, Esc puts it away."""
    import tcod.event as E
    from fow.entities import Item
    from fow.play import Key
    g = field()
    ps = play(g)
    mate = man(g, 14, 10)
    g.map.add_item(12, 12, Item("bandage"))
    ps.on_key(Key(char="V"))
    assert ps.mode == "nearby"
    lists = ps.nearby["lists"]
    assert [(e["x"], e["y"]) for e in lists["Soldiers"]] == [mate.pos]
    assert [(e["x"], e["y"]) for e in lists["Items"]] == [(12, 12)]
    tab = ps.nearby["tab"]
    ps.on_key(Key(sym=E.KeySym.TAB))
    assert ps.nearby["tab"] != tab
    ps.on_key(Key(sym=E.KeySym.ESCAPE))
    assert ps.mode == "normal"


def _talk_to(ps, who, subject):
    from fow import talk as TK
    ps.popups = []
    TK.open_talk(ps, who)
    pop = ps.popups[-1]
    pop.sel = next(i for i, o in enumerate(pop.options) if o[1] == subject)
    ps.popup_select()


def test_a_man_can_be_asked_about_home_and_is_the_same_man_every_time():
    from fow import people as PP
    g = field()
    ps = play(g)
    mate = man(g, 11, 10, squad=g.player.squad)
    life = PP.life(mate)
    assert life["town"] and PP.life(mate) is life
    said = len(g.messages)
    _talk_to(ps, mate, "home")
    assert any(life["town"] in m.text for m in list(g.messages)[said:])
    _talk_to(ps, mate, "state")                         # (how he is: said, whatever it is)
    assert len(g.messages) > said + 1


def test_a_man_will_trade_what_he_can_spare_for_what_he_values():
    from fow import people as PP
    from fow.entities import Item
    g = field()
    mate = man(g, 11, 10, squad=g.player.squad)
    PP.life(mate)["smoker"] = True
    smokes = Item("cigarettes")
    ration, watch = mate.add_item(Item("k_ration")), mate.add_item(Item("watch"))
    assert PP.deal(g, mate, ration, smokes)             # a smoker's price: a ration for a pack, gladly
    assert not PP.deal(g, mate, mate.weapon, smokes, 100)     # never the rifle in his hands, or his tags
    assert not PP.tradeable(mate, next(i for i in mate.inv if i.t.tool == "dogtags"))
    # his watch is another matter: it depends who is asking (a friend is given what a stranger is refused)
    offer, price = PP.worth(g, mate, smokes), PP.worth(g, mate, watch, giving=True)
    liking = 250 * (price / offer - 1)                  # (where the pack is exactly worth the watch to him)
    assert PP.deal(g, mate, watch, smokes, liking + 10) and not PP.deal(g, mate, watch, smokes, liking - 10)
    PP.life(mate)["smoker"] = False
    assert PP.worth(g, mate, smokes) < offer


def test_the_wounded_cry_out_in_their_own_language_and_a_mate_shouts_the_name():
    from fow import people as PP
    from fow import social as SO
    from fow import speechdir
    from fow.combat import hit_actor
    from fow.data.chatter import C, UNIVERSAL
    from fow.data.phrases import lang
    g = field()
    sq = section(g, 20, 20, 2)
    hurt, mate = sq.members
    hurt.ai["buddy"] = mate.id
    mate.ai["buddy"] = hurt.id
    assert PP.buddy(g, hurt) is mate
    hit_actor(g, hurt, 30, "gunshot", None, "a test", part="l_leg")
    assert hurt.shout and hurt.shout[0]
    assert PP.call_name(hurt) in mate.shout[0]
    e = enemy(g, 40, 20)
    assert SO.say(g, e, "hit_bad", "scream", gap=0)
    german = (C["hit_bad"].get(lang(e.nation)) or UNIVERSAL["hit_bad"]) + list(speechdir.pool(e.nation, "hit_bad")[0])
    assert e.shout[0] in german                          # (in his own language)
    english = C["hit_bad"].get(lang("usa")) or []
    assert e.shout[0] not in english


def _fail_a_duty(g, sergeant):
    """Told to dig, and the time runs out with nothing dug."""
    d = g.duty
    d.give(g, "dig", sergeant)
    t = d._tasks()[-1]
    t["deadline"] = g.turn - 1
    t["nagged"] = True
    d._check_task(g, t)


def test_the_orders_book_holds_several_orders_with_who_gave_them_and_what_follows():
    import tcod
    from fow.constants import SCREEN_H, SCREEN_W
    from fow.orders import book
    from fow.play import Key
    g = field()
    ps = play(g)
    p = g.player
    sergeant = man(g, 12, 10, rank=3)
    g.duty.give(g, "dig", sergeant)
    g.duty.give(g, "scout", sergeant, (p.x + 10, p.y), leg="out")
    g.update_orders(force=True)
    duties = [o for o in book(g) if o["key"].startswith("duty:")]
    assert len(duties) == 2 and all(sergeant.last_name in o["who"] and o["reward"] and o["penalty"] for o in duties)
    ps.on_key(Key(char="T"))
    screen = ps.app.states[-1]
    assert type(screen).__name__ == "OrdersState"
    screen.render(tcod.console.Console(SCREEN_W, SCREEN_H, order="F"))
    screen.on_key(Key(sym=tcod.event.KeySym.ESCAPE))
    assert ps.app.states[-1] is ps


def test_a_failed_order_is_extra_duty_at_the_next_base_and_three_are_a_fine_that_taking_ground_does_not_wipe():
    from fow import base as BASE
    from fow.entities import Item
    g = field()
    p = g.player
    sergeant = man(g, 12, 10, rank=3)
    p.invent.slots["melee"] = Item("shovel")            # (he had the means)
    g.seen_enemies = lambda within=35: False            # (and no enemy near for an excuse)
    _fail_a_duty(g, sergeant)
    assert g.duty.strikes == 1 and BASE._state(g).get("fatigues", 0) > 0 and not BASE._state(g).get("fine_days")
    _fail_a_duty(g, sergeant)
    _fail_a_duty(g, sergeant)
    assert g.duty.strikes == 3 and BASE._state(g).get("fine_days")
    objective(g, p.x, p.y)
    g.command.on_objective(g, 0, p.side)
    assert g.command.career["objectives"] == 1
    assert g.duty.strikes == 3 and BASE._state(g).get("fine_days")


def test_notable_units():
    """Serve in a famous division: its real regiments on your papers, its real commander above you."""
    import random
    from fow.data.nations import unit_designation
    from fow.data.notable import NOTABLE, division
    from fow.hierarchy import Hierarchy
    for k, d in NOTABLE.items():
        assert d["theatres"] and all(t in THEATRES for t in d["theatres"]), k
        assert any(n == d["nation"] for t in d["theatres"] for side in THEATRES[t]["sides"].values()
                   for n, _w in side), k
    g = Game("omaha44", "usa", role="rifleman", seed=3, setup={"battlefield": "standard", "unit": "notable:us_1id"})
    p = g.player
    assert p.unit.endswith("1st Infantry Division") and any(r in p.unit for r in NOTABLE["us_1id"]["regiments"])
    chain = " ".join(w for _post, w in Hierarchy().chain_lines(g, p))
    assert "Huebner" in chain
    rng = random.Random(1)
    for _ in range(20):
        u = unit_designation(rng, "ussr", ["13th Guards Rifle Division"])
        assert any(r in u for r in NOTABLE["su_13gd"]["regiments"])
    assert division(NOTABLE["de_gd"], "france40") == "Infanterie-Regiment Großdeutschland"


# ============================================================================ agents
def test_an_agent_starts_with_a_career_and_a_cover_that_fits_his_kit():
    """In plain clothes: a name, the papers for it, nothing that says soldier.  Dropped in uniform: none of that."""
    import tcod
    from fow import agents as AG
    from fow.constants import SCREEN_H, SCREEN_W
    from fow.ui import StatusState
    for seed in (1, 2, 3, 4):
        g = Game("bocage44", "uk", role="agent", seed=seed,
                 setup={"battlefield": "standard", "scenario": "agent", "seamless": False})
        p = g.player
        cv = AG.cover(g)
        assert cv["career"] in AG.CAREERS and g.mission["kind"] == "agent" and g.mission["career"] == cv["career"]
        if AG.CAREERS[cv["career"]].get("uniform"):
            assert cv["name"] is None and cv["papers"] == [] and not p.ai.get("disguise")
        else:
            assert cv["name"] and p.ai.get("disguise")
            assert not any(i.t.tool == "dogtags" for i in p.inv)
            assert all(any(i.tid == x for i in p.inv) for x in cv["papers"])
            assert any(i.t.tool == "papers" for i in p.inv)
        ss = StatusState(FakeApp(), g)
        ss.page = ss.PAGES.index("cover")
        ss.render(tcod.console.Console(SCREEN_W, SCREEN_H, order="F"))


def _agent(**kw):
    """An agent alone on the field with his set."""
    from fow.entities import Item
    g = field(nation="uk", role="agent", **kw)
    g.player.invent.hands = Item("paraset")
    return g


def test_a_timed_charge_hides_its_fuse_so_nobody_runs_from_it():
    from fow import actions as A
    from fow.entities import Item
    g = field()
    p = g.player
    p.invent.slots["pack"] = Item("backpack")
    plain = p.add_item(Item("pe_808"))
    A.place_charge(g, p, plain, p.x + 1, p.y)
    assert not g.explosives[-1].get("hidden") and g.explosive_danger(p.x, p.y, 4) is not None
    g.explosives.clear()
    assert p.add_item(Item("time_pencil")) is not None
    A.place_charge(g, p, p.add_item(Item("pe_808")), p.x + 1, p.y)
    e = g.explosives[-1]
    assert e["fuse"] > 300 and e.get("hidden") and g.explosive_danger(p.x, p.y, 4) is None


def test_a_drop_comes_from_a_real_squadron_and_only_onto_lights():
    from fow import agents as AG
    from fow.entities import Item

    def night(torch):
        """The aircraft's run over the field, you beside it with a torch or without: the drop, what lies on
        the ground after, and the squadron that flew it."""
        g = field(nation="uk", role="agent", hour=1)
        p = g.player
        put(g, p, 32, 24)
        for i in [i for i in p.inv if i.t.tool in ("torch", "sphone")]:
            p.remove_item(i)
        if torch:
            p.invent.hands = Item("signal_torch")
        d = AG.schedule_drop(g, (30, 24), g.turn + 70)
        until(g, lambda: d["state"] not in ("waiting", "flying"), 600)
        stores = [it for its in g.map.items.values() for it in its if (it.data or {}).get("drop") == d["id"]]
        return d, stores, next(q for q in g.support.fires.squadrons if q.id == d["squadron"])
    d, stores, q = night(torch=False)
    assert d["state"] == "no_lights" and not stores
    assert q.at.role == "transport" and q.sorties == 1      # (it came, all the same)
    d, stores, q = night(torch=True)
    assert d["state"] == "dropped" and len(stores) == d["n_items"] > 0 and q.sorties == 1


def test_a_report_goes_out_over_the_wireless_and_too_long_on_the_air_brings_the_detector_car():
    from fow import agents as AG
    g = _agent()
    ps = play(g)
    st = AG._state(g)
    AG.radio_choice(ps, "report")
    assert st["tx"]["left"] == AG.TX_TIME["report"]
    until(g, lambda: st["sent"] == 1, AG.TX_TIME["report"] + 5)
    assert st["tx"] is None and st["hunt"] is None and 0 < st["df"] < AG.DF_ALARM
    st["df"] = AG.DF_ALARM - 5                          # (they nearly have the bearing)
    AG.radio_choice(ps, "report")
    until(g, lambda: st["hunt"] is not None, 20)
    hunters = next(q for q in g.squads if q.id == st["hunt"]["squad"])
    assert hunters.side != g.player.side and tuple(hunters.order.target) == g.player.pos
    assert any(v.ai.get("df_van") for v in hunters.vehicles)


def test_no_set_no_message():
    from fow import agents as AG
    g = _agent()
    ps = play(g)
    g.player.invent.hands = None
    assert not AG.has_wireless(g.player)
    AG.radio_choice(ps, "report")
    assert AG._state(g)["tx"] is None


# ============================================================================ dying, and carrying on
def _lethal(g, a):
    from fow.combat import hit_actor
    hit_actor(g, a, 999, "gunshot", None, "a test", part="head")


def test_succession_the_war_goes_on_as_someone_else_until_the_lives_run_out():
    g = field()
    ps = play(g, succession="on", succession_rule="squad", succession_side="own", succession_lives=0)
    first = g.player
    mates = [man(g, 11 + i, 10, squad=first.squad) for i in range(3)]
    stranger = man(g, 10, 12)                           # nearer than some of them, but not of the section
    _lethal(g, first)
    second = g.player
    assert not first.alive and not first.is_player and second.is_player and second is mates[0]
    assert not g.game_over and len(g.lives) == 1
    # asked to choose: the game waits on a list, and takes the one picked
    ps.app.settings["succession"] = "choose"
    _lethal(g, second)
    assert g.succession_pending and not g.game_over
    ps.anim = ps.anim_next = 0
    ps.tick()
    assert ps.popups
    ps.popup_select()
    third = g.player
    assert third.alive and third in mates[1:] + [stranger] and len(g.lives) == 2
    ps.app.settings["succession_lives"] = 2
    _lethal(g, third)
    assert g.game_over                                  # (out of lives)


# ============================================================================ waiting
def _steady_frames():
    """A frame clock that ticks a millisecond a look: how many turns fit in a frame is then the code's doing,
    not the machine's."""
    import itertools
    from unittest.mock import patch
    ticks = itertools.count()
    return patch("fow.play.time.perf_counter", new=lambda: next(ticks) * .001)


def _frames(ps, limit=400):
    """Frames of the interface until the wait is over: how many it took."""
    n = 0
    while ps.auto_wait > 0 and n < limit:
        ps.anim = ps.anim_next = 0
        ps.tick()
        n += 1
    return n


def test_the_wait_menu_goes_by_the_watch_or_by_feel():
    from fow.entities import Item
    g = field()
    ps = play(g)
    p = g.player
    for i in [i for i in p.inv if i.t.tool == "watch"]:
        p.remove_item(i)

    def offered():
        ps.popups = []
        ps.cmd_wait()
        return [o[1] for o in ps.popups[-1].options]
    by_feel = offered()
    assert ("time", 1200) in by_feel and ("time", 900) not in by_feel
    assert p.add_item(Item("watch")) is not None
    by_watch = offered()
    assert ("time", 900) in by_watch and ("time", 1200) not in by_watch
    assert {"event", "dark", "orders"} <= {v[0] for v in by_watch if isinstance(v, tuple)}     # (it is noon)


def test_a_wait_simulates_every_second_many_to_a_frame_and_ends_on_time():
    g = field()
    ps = play(g)
    with _steady_frames():
        t0 = g.turn
        ps.begin_wait("time", 300)
        frames = _frames(ps)
        assert g.turn - t0 == 300 and ps.wait is None and frames < 100
        t0 = g.turn
        ps.cmd_rest()                                   # z: a minute
        _frames(ps)
        assert g.turn - t0 == 60


def test_new_orders_end_a_wait():
    g = field()
    ps = play(g)
    sergeant = man(g, 12, 10, rank=3)
    g.duty.next_task = 10 ** 9                          # (he thinks of nothing for you himself)
    with _steady_frames():
        t0 = g.turn
        ps.begin_wait("event", 3600)
        for _ in range(3):
            ps.tick()
        waited = g.turn - t0
        assert ps.auto_wait > 0 and waited > 100        # (nothing happening: it goes on)
        g.duty.give(g, "dig", sergeant)
        _frames(ps, 40)
        assert ps.auto_wait == 0 and g.turn - t0 <= waited + 5


def test_aboard_a_quiet_ship_z_lets_the_hours_go_by():
    from fow import shipboard as SB
    from fow.play import Key
    g = _carrier(seed=3, scenario="sea:convoy")
    ps = play(g)
    assert SB.quiet(g)
    ps.on_key(Key(char="Z"))
    pop = ps.popups[-1]
    pop.sel = next(i for i, o in enumerate(pop.options) if o[1] == "ship")
    ps.popup_select()
    assert ps.ff_until >= g.turn + 3600


# ============================================================================ finding the way, and seeing
def test_walk_through_unseen_ground():
    """Click on ground you haven't seen, behind the hedges: the walk tries it, goes round what it finds in
    the way, and gets there."""
    g = field(80, 48)
    ps = play(g)
    p, m = g.player, g.map
    m.fill(20, 0, 21, 48, "hedge")                      # a hedge across the field, its gap in plain view
    m.set(20, 30, "grass")
    m.fill(40, 0, 41, 48, "wall_stone")                 # and behind it a wall he cannot know of, its gate far south
    m.set(40, 44, "grass")
    m.refresh()
    m.explored[:] = False
    g.player_fov()
    target = (60, 10)
    assert m.explored[20, 30] and not m.explored[40, 44] and not m.explored[target] and ps.start_travel(*target)
    for _ in range(5):                                  # (a walk stopped by what it finds is taken up again)
        for _ in range(600):
            if not ps.travel_path:
                break
            ps.anim = ps.anim_next = ps.auto_wait = 0
            ps.mark_interrupt()
            ps.tick()
        if max(abs(p.x - target[0]), abs(p.y - target[1])) <= 1 or not ps.start_travel(*target):
            break
    assert max(abs(p.x - target[0]), abs(p.y - target[1])) <= 1 and m.explored[40, 44]


def test_sight_lines_compiled_match():
    """The compiled look-round (numba) sees exactly what the one-line-at-a-time path sees."""
    import numpy as np
    from fow import fastpath as FP
    from fow import senses as S
    from fow.relief import body_height, elevation, eye_height, flat
    if not FP.lines_ready():
        return                                    # (no numba: only the one path exists)
    rng = np.random.default_rng(5)
    g = field(120, 80)
    m = g.map
    for key, n in (("wall_stone", 40), ("hedge", 60), ("corn", 500), ("tree", 60)):
        for x, y in zip(rng.integers(0, m.w, n), rng.integers(0, m.h, n)):
            m.set(int(x), int(y), key)
    m.refresh()
    xs, ys = np.meshgrid(np.arange(m.w), np.arange(m.h), indexing="ij")
    m.elev = (6 * np.sin(xs / 9.0) * np.cos(ys / 7.0) + 6).astype(np.float32)        # rolling ground
    m.update_see(force=True)
    spots = [(int(x), int(y)) for x, y in zip(*np.nonzero(m.walk)) if (x, y) != g.player.pos]
    spots = [spots[i] for i in rng.permutation(len(spots))[:100]]
    ours = [man(g, x, y) for x, y in spots[:50]]
    theirs = [enemy(g, x, y) for x, y in spots[50:]]
    for i, a in enumerate(ours + theirs):
        a.stance = i % 3                              # standing, crouching, lying
    assert not flat(m)
    n = seen = bad = 0
    # (one way only: asked both ways, the one-line path answers the second from what it kept of the first,
    # though a man's eye and his body are not quite the same height)
    for a in ours:
        es = [e for e in theirs if math.hypot(e.x - a.x, e.y - a.y) < 70]
        ok = FP.sight_lines(m.see, m.high(), elevation(m), True, a.x, a.y, eye_height(a), S._high(a),
                            np.array([e.x for e in es], np.int64), np.array([e.y for e in es], np.int64),
                            np.array([body_height(e) for e in es], np.float64),
                            np.array([S._high(e) for e in es], np.bool_))
        for e, v in zip(es, ok):
            n += 1
            seen += bool(v)
            bad += bool(v) != bool(S._sight_line(g, a, e))
    assert n > 1500 and n // 10 < seen < n - n // 10 and bad == 0, (n, seen, bad)


# ============================================================================ section and tank tactics
def test_being_shot_at_is_contact():
    from fow import ai as AI
    from fow.combat import suppress_line
    g = field()
    sq = section(g, 20, 20)
    a = sq.members[1]
    sq.last_contact = -999
    suppress_line(g, a.x + 30, a.y, a.x, a.y, 40, "axis")
    assert a.ai["fired_on"][:2] == (a.x + 30, a.y)
    AI.squad_update(g, sq)
    assert sq.last_contact == g.turn and sq.__dict__.get("fired_from")


def test_a_leader_who_knows_his_trade_puts_the_section_on_the_machine_gun():
    from fow import ai as AI
    from fow.skills import refresh
    g = field()
    sq = section(g, 20, 20)
    rifle = enemy(g, 36, 20)                            # nearer
    mg = enemy(g, 44, 20, role="lmg_gunner")
    assert mg.weapon.t.cat in ("lmg", "hmg")
    for a in sq.members:
        a.visible, a.vis_turn = [rifle, mg], g.turn
    sq.leader.skills["leadership"] = 9.0                # (a poor one names no target)
    refresh(sq.leader)
    sq.rep.pop("mind", None)
    AI.designate(g, sq)
    assert sq.focus[0] == mg.id
    assert AI.choose_target(g, sq.members[1], [rifle, mg]) is mg


def test_a_tank_far_ahead_of_its_infantry_waits_for_them():
    from fow import ai as AI
    from fow import judgement
    g = field(100, 48)
    section(g, 10, 20)                                  # the riflemen, twenty tiles behind
    v = tank(g, 30, 20)
    judgement.side_mind(g, v.side)["q"] = 8.0           # (a commander who knows it: a poor one sends them on alone)
    assert AI.waits_for_infantry(g, v, (70, 20))
    v.ai.pop("inf_wait", None)
    assert not AI.waits_for_infantry(g, v, (10, 20))    # (going back toward them: no waiting)
    v.ai.pop("inf_wait", None)
    v.ai["hit_turn"] = g.turn                           # (and under fire she does not sit still for anyone)
    assert not AI.waits_for_infantry(g, v, (70, 20))


# ============================================================================ pictures, tiles and landmarks
def test_interface_pictures():
    """Every picture the interface can ask for paints (the renderer hides a painter's error as a blank)."""
    from fow import icons as I
    from fow.data.nations import NATIONS
    from fow.entities import Item
    from fow.strategic import BIOME_GLYPH
    n = 0
    for tid in ITEMS:
        try:
            it = Item(tid)
        except Exception:
            continue
        k = I.item_key(it)
        if k is None:
            continue
        for w, h in ((20, 4), (4, 2), (5, 2)):
            a = I.paint(I.oriented(k, w, h), w * 10, h * 19)
            assert a is not None and a.shape == (h * 19, w * 10, 4), (tid, k)
            n += 1
    keys = ["doll|head:96c88c:,torso:e6c850:b2:1,l_arm:f06e3c:B:1,r_arm:96c88c::0,l_leg:f04632:T:2,r_leg:96c88c::0",
            "stance|0|0", "stance|1|40", "stance|2|80", "stance|swim|0", "stance|veh|0", "rounds|4|8|8", "rounds|0|0|30",
            "rounds|120|180|250", "watch|06:15", "sky|0.3|overcast|0.1", "sky|0.05|clear|0.8", "sky|0.8|snow|0.5",
            "sky|0.7|fog|0.5", "pointer|135|compass", "pointer|300|hand", "man|ok", "man|dead", "man|down",
            "sight|0|40|40|0|1.0", "sight|2|0|85|1|0.2", "badge:dim|8/8", "badge:warn|LIVE!", "~gun:rifle",
            "vehicle|tank|green|driver:on,gunner:you,commander:off"]
    keys += [f"emblem|{nat}" for nat in NATIONS] + [f"recruit|{nat}|rifleman" for nat in NATIONS]
    keys += [f"recruit|usa|{r}" for r in I.ROLE_ARMS] + ["recruit||rifleman"]
    keys += [f"terrain|{b}|{c}|{sk}|3,4" for b in BIOME_GLYPH for c in ("ours", "theirs", "none", "unknown")
             for sk in (0, 1)]
    keys += [f"log:x|{c}" for c in ("sound", "radio", "shout", "hurt", "hit", "death", "good", "warn", "think",
                                     "combat")]
    keys += [f"how:x|{h}" for h in ("shouted", "by runner", "on the radio", "written orders", "briefing",
                                     "the fire direction centre's numbers")]
    keys += [f"sense:x|{s_}" for s_ in ("cold", "hot", "mild", "breath", "load", "nerves")]
    for k in keys:
        a = I.paint(k, 90, 57)
        assert a is not None and a[..., 3].max() > 0, k
        n += 1
    assert n > 1000


def test_every_tile_paints_and_a_tree_stands_out_of_the_ground():
    from fow import sprites as S, tiles as T
    for tid in range(T.NUM):
        assert S.paint_terrain(tid, tid % 4).shape == (64, 64, 4)

    def rim(key):                                       # the dark edge of a thing you can't walk through
        a = S.paint_terrain(T.ID[key], 0).astype(int)
        return int(((a[..., :3].sum(axis=2) < 70) & (a[..., 3] > 200)).sum())
    assert rim("tree") > 3 * max(1, rim("jungle")) and rim("palm") > rim("bamboo")


def test_the_going_says_what_stops_you_and_what_slows_you_and_x_tints_the_lot():
    import tcod
    from fow import going
    from fow.render import Camera, draw_map
    g = field()
    ps = play(g)
    m = g.map
    for x, key in ((20, "tree"), (22, "jungle"), (24, "cliff")):
        m.set(x, 10, key)
    m.refresh()
    m.visible[:] = m.explored[:] = True
    assert going.words(g, 16, 10) is None               # open grass: nothing to say
    assert going.words(g, 20, 10)[1] == going.words(g, 24, 10)[1] == going.BLOCKED
    assert going.words(g, 22, 10)[1] in (going.SLOW, going.STRUGGLE)
    ps.app.show_numbers = True
    assert any("×" in ln for ln, _c in ps.describe_tile(22, 10)[0])      # (how many times as long)
    _col, a = going.tint(g, slice(0, m.w), slice(0, m.h))
    assert (a[~m.walk] >= 0.5).all() and a[m.walk & (m.cost_foot <= 100)].max() == 0 and a[22, 10] > 0
    ps.cmd_going()
    assert ps.going_on()
    draw_map(tcod.console.Console(80, 50, order="F"), g, Camera(), 0, going=True)
    ps.cmd_going()
    assert not ps.going_on()


def test_every_country_generates_its_own_landmarks_to_fight_over():
    """Windmills, stations, châteaux, forts, shrines, lighthouses: each map gets a few, and they're objectives."""
    import random
    from fow import floors, landmarks as L, tiles as T
    from fow.mapgen import Gen
    want = {("farmland", "summer", "fr"): ("the windmill", "the station", "the halt", "the château", "the cemetery",
                                           "the water tower", "the brickworks", "the radar station",
                                           "the landing strip", "the railway line", "the railway cutting"),
            ("desert", "desert", "ar"): ("the fort", "the marabout", "the landing ground", "the oasis", "the tomb"),
            ("jungle", "tropical", "mel"): ("the coconut plantation", "the plantation", "the mission", "the airstrip"),
            ("hills", "tropical", "ja"): ("the shrine",),
            ("steppe", "summer", "ru"): ("the grain elevator", "the kolkhoz", "the collective farm", "the windmill")}
    for (b, cl, lang), names in want.items():
        found = 0
        for seed in range(1, 5):
            spec = dict(w=180, h=120, biome=b, climate=cl, seed=seed, attacker_edge="N", defender_side="axis",
                        fort=1, lang=lang, east=lang == "ru", theatre="x", roads=["N", "S"], installations=[])
            gen = Gen(spec)
            mp = gen.run()
            found += any(any(n in q for n in names) for q, *_ in gen.poi)
            assert mp.objectives
        assert found >= 3, (b, lang)
    # a lighthouse on the bluff above a beach; towers you climb have open tops
    spec = dict(w=180, h=120, biome="bocage", climate="summer", seed=3, attacker_edge="S", defender_side="axis",
                fort=1, lang="fr", sea_edge="N", inland="bocage", roads=["S"], installations=[])
    gen = Gen(spec)
    gen.base_ground()
    gen.beach("N")
    gen.rng = random.Random(1)
    assert L.lighthouse(gen) and any(bb[4] == "lighthouse" for bb in gen.m.buildings)
    assert {"lighthouse", "tower", "keep"} <= floors.OPEN_TOP
    assert T.ID["oil_tank"] in T.EXPLODE and not T.WALK[T.ID["boxcar"]] and T.WALK[T.ID["platform"]]


if __name__ == "__main__":
    import time
    tests = [(k, v) for k, v in dict(globals()).items() if k.startswith("test_") and callable(v)]
    bad = 0
    for name, fn in tests:
        t0 = time.perf_counter()
        try:
            fn()
            print(f"ok    {name}  ({time.perf_counter() - t0:.1f}s)")
        except Exception:
            import traceback
            bad += 1
            print(f"FAIL  {name}")
            traceback.print_exc()
    sys.exit(1 if bad else 0)
