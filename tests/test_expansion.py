"""Weather, the home front, counterintelligence and finite supplies, using real game state."""
from __future__ import annotations

import os
import random
import tempfile
from unittest.mock import patch

from scene import Game, enemy, field, objective, play, post, until, vehicle

from fow import tiles as T
from fow.constants import other_side
from fow.entities import Actor, Item
from fow.game import EDGE_VEC
from fow import weather as W, sustain as S


def steppe(**kw):
    """A bare field at Kursk with you a Soviet rifleman on it."""
    return field(theatre="kursk43", nation="ussr", **kw)


def rear(g, side):
    st = g.strategic
    for delta in (-24, 24):
        xy = (st.w // 2, st.h // 2 + delta) if st.att_from in ("N", "S") else \
            (st.w // 2 + delta, st.h // 2)
        s = st.at(*xy, create=True)
        if s.playable and s.control == side:
            return s
    raise AssertionError("No inland rear sector on this side")


def civilian(g, x, y, side=None):
    """A resident the way the home front makes one: an affiliation, never a combat target."""
    a = Actor(g.player.nation, "civilian", 0, "Anna Petrova", x, y)
    a.side = side or g.player.side
    a.ai.update(civilian=True, home=(x, y), occupation="resident")
    a.invent.slots["body"] = Item("civvies")
    g.add_actor(a)
    g.sector.__dict__.setdefault("civilians", []).append(a)
    return a


def storm(g):
    g.weather = "storm"
    W.state(g)["intensity"] = 1.


def test_weather_changes_ground_and_survives_saves():
    g = steppe()
    storm(g)
    W.ground_tick(g, 1800)
    assert g.map.weather_ground["wet"] == 1
    assert (g.map.t == T.ID["waterlogged"]).any()
    pos = next(iter(g.map.weather_ground["changed"]))
    g.map.set(*pos, "crater")               # a shell hole must never revert to the old grass
    assert T.COST[T.ID["waterlogged"]] > T.COST[T.ID["grass"]]
    g.weather = "clear"
    W.ground_tick(g, 30)
    assert g.map.weather_ground["wet"] > .9 and g.map.t[pos] == T.ID["crater"]
    g._save_map()
    restored = g._load_map(g.sector)
    assert restored.weather_ground == g.map.weather_ground
    g.map = restored
    W.ground_tick(g, 15000)
    assert not g.map.weather_ground["changed"]
    assert g.map.t[pos] == T.ID["crater"]
    assert (g.map.walk == T.WALK[g.map.t]).all()
    g.weather = "blizzard"
    W.ground_tick(g, 3600)
    assert (g.map.t == T.ID["snow_drift"]).any()
    assert W.flight_factor(g) == 0 and W.visibility(g) < .2


def test_rain_soaks_a_man_in_the_open_less_under_a_cape_and_not_under_a_roof():
    from fow.thermal import update
    g = steppe()
    p = g.player
    storm(g)
    p.body.temp, p.body.wet, p.body.frost = 37., 0., 0.
    assert not W.sheltered(g, p)
    update(g, p, 60)
    wet = p.body.wet
    assert wet > 0
    p.body.wet = 0
    p.invent.slots["body"] = Item("rain_cape")
    update(g, p, 60)
    assert 0 < p.body.wet < wet
    g.map.set(p.x, p.y, "floor_wood", refresh=True)
    p.body.wet = 30
    update(g, p, 60)
    assert p.body.wet < 30 and W.sheltered(g, p)


def test_weather_audio_is_real_sound():
    import numpy as np
    from fow.audio import Bank
    bank = Bank()
    for samples in (bank.s["thunder"][0], bank.loops["rain"], bank.loops["wind"]):
        assert np.isfinite(samples).all() and np.max(np.abs(samples)) > 0


def test_nearby_ammo_uses_real_feed_and_weapon_slots():
    from fow.nearby import ammo_match, gather, AMMO_PRIMARY, AMMO_SECONDARY, AMMO_BOTH
    from fow.data.items import ITEMS, ammo_id
    g = steppe()
    p = g.player
    p.invent.slots.update(primary=Item("thompson_m1a1"), secondary=None, holster=Item("m1911"))
    primary = Item(ITEMS["thompson_m1a1"].magtype, full=False)
    secondary = Item(ITEMS["m1911"].magtype)
    wrong = Item(ITEMS["mp40"].magtype)
    assert ammo_match(p, primary) == ("P", AMMO_PRIMARY)
    assert ammo_match(p, secondary) == ("S", AMMO_SECONDARY)
    assert not ammo_match(p, wrong)[0]
    assert ammo_match(p, Item(ammo_id(ITEMS["m1911"].cal))) == ("P/S", AMMO_BOTH)
    g.map.items[p.pos] = [Item("ration"), primary, secondary, wrong]
    entry = next(e for e in gather(g)["Items"] if (e["x"], e["y"]) == p.pos)
    assert entry["color"] == AMMO_BOTH and entry["label"].startswith("[P]")
    assert any(n.startswith("[S]") for n in entry["names"])


def test_forced_wait_ignores_events_but_cancels_and_stops_at_death():
    from fow.play import Key
    g = steppe()
    ps = play(g)
    ps.cmd_wait()
    assert any(o[1] == "forced" for o in ps.popups[-1].options)
    ps.popups.clear()
    p = g.player
    p.body.unconscious = 500
    p.suppression = 80
    start = g.turn
    ps.begin_wait("forced", 120)
    g.msg("Incoming fire and new orders!", "warn")
    assert ps._wait_stop() is None
    for _ in range(1000):
        if not ps.auto_wait:
            break
        ps.anim = ps.anim_next = 0
        ps.tick()
    assert g.turn == start + 120 and ps.wait is None, (g.turn, start, ps.wait)
    ps.begin_wait("forced", 3600)
    ps.on_key(Key(char="x"))
    assert ps.auto_wait == 0
    ps.begin_wait("forced", 3600)
    g.game_over = True
    ps._wait_tick()
    assert ps.auto_wait == 0 and ps.wait is None


def test_homefront_both_sides_civilians_capture_and_damage():
    """(The generated rear is the subject here: what stands in it is looked for, never assumed.)"""
    from fow.skysea_exit import to_land
    from fow.homefront import FACILITIES, tick
    g = Game("kursk43", "ussr", "rifleman", seed=37, setup={"battlefield": "standard"})
    rears = {side: rear(g, side) for side in ("allies", "axis")}
    for side, s in rears.items():
        assert s.homefront["depth"] >= 16 and s.homefront["damage"] < .04
        assert len([k for k, _, ok in s.installations if k in FACILITIES and ok]) >= 3
        to_land(g, s)
        facilities = [r for r in g.map.gen_positions if r.get("homefront")]
        assert facilities, (side, s.installations)
        assert all(g.map.t[pos] == r["target_tile"] for r in facilities for pos in r["targets"])
        civilians = [a for a in g.actors if a.ai.get("civilian")]
        assert civilians
        assert all(a not in g.enemies_of(other_side(side)) for a in civilians)
        victim = civilians[0]
        kills = g.player.kills
        g.kill(victim, g.player)
        assert g.player.kills == kills and s.homefront["casualties"] == 1
        g._save_map()
        g.map = None
        to_land(g, s)
        assert victim not in g.actors
        works = [r for r in g.map.gen_positions if r.get("homefront") and r["kind"] != "hospital"]
        assert works, "three kinds of works stand here, so one of them is not the hospital"
        rec = works[0]
        for xy in rec["targets"]:
            g.map.set(*xy, "rubble")
        tick(g)
        assert rec["destroyed"]
        assert not any(k == rec["kind"] and sd == side and ok for k, sd, ok in s.installations)
        intact = [i[0] for i in s.installations if i[0] in FACILITIES and i[2]]
        stock = S.stores(s, side)
        old_ammo = stock["ammo"]
        captured = S.stores(s, other_side(side))["ammo"]
        g._save_map()
        g.strategic._capture(s, other_side(side))
        assert all([kind, other_side(side), True] in s.installations for kind in intact)
        assert stock["ammo"] == 0
        assert S.stores(s, other_side(side))["ammo"] == min(500, captured + old_ammo / 2)
        loaded = g._load_map(s)
        assert all(r["side"] == other_side(side) for r in loaded.gen_positions
                   if r.get("homefront") and not r.get("destroyed"))


def test_security_needs_evidence_and_can_detain_an_infiltrator():
    from fow import counterintel as CI
    g = steppe()
    p, side = g.player, g.player.side
    assert not CI.investigate(g, side)
    CI.report(g, side, p.pos, 35, "wireless bearing")
    assert CI.investigate(g, side)
    st = CI.state(g, side)
    assert st["searches"] == 1 and st["patrols"]
    assert st["reports"][-1]["pos"] != p.pos                # (a bearing gives an area, not the man)
    # A stale bearing cannot dispatch another search.
    st["reports"][-1]["at"] = g.turn - 3601
    assert not CI.investigate(g, side)
    citizen = civilian(g, p.x + 1, p.y)
    assert not CI.examine(g, p, citizen) and citizen.state == "ok"
    # A rear installation attracts a real saboteur, with a position and cover identity.
    g.map.gen_positions.append(dict(kind="factory", side=side, x=20, y=20, targets=[(20, 20)]))
    with patch.object(g.strategic, "is_front", return_value=False):       # (nobody slips into the firing line)
        CI.infiltrate(g, side)
    spy = next(a for a in g.actors if a.ai.get("covert"))
    assert spy in g.sector.civilians and spy not in g.enemies_of(side)
    with patch.object(g.rng, "random", return_value=0):
        assert CI.examine(g, p, spy)
    assert spy.state == "surrendered" and not spy.ai.get("covert")
    assert citizen.ai["civilian"] and citizen.state == "ok"
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "security.pkl")
        g.save(path)
        restored = Game.load(path)
        assert CI.state(restored, side)["heat"] == st["heat"]
        assert any(a.state == "surrendered" and a.role == "agent" for a in restored.actors)


def test_civilians_do_not_block_capture_and_can_cross_sectors_with_you():
    from fow.commander import update_objectives
    g = steppe()            # (not the moving world: this is the old step from one sector into the next)
    p = g.player
    resident = civilian(g, p.x + 1, p.y, side=other_side(p.side))
    ps = play(g)
    hp = dict(resident.body.hp)
    ps.do_move(1, 0)
    assert resident.body.hp == hp and resident.alive
    o = objective(g, p.x, p.y, "town square", radius=8)
    update_objectives(g, 20)
    assert o.owner == p.side and not o.contested
    g.sector.control = other_side(p.side)
    g._battle_check()
    assert g.sector.control == p.side
    resident.ai.update(following=True, needs=dict(hunger=72., thirst=50., infection=10.))
    previous = g.sector
    ways = {edge: g.strategic.at(previous.x + dx, previous.y + dy, create=True) for edge, (dx, dy) in EDGE_VEC.items()}
    edge = next(e for e, s in ways.items() if s is not None and s.playable)     # (whichever side has land on it)
    assert g.travel(edge)
    assert g.sector is ways[edge]
    assert resident in g.actors and resident in g.sector.civilians and resident not in previous.civilians
    assert resident.ai["civilian"] and resident.ai["following"] and resident.ai["needs"]["hunger"] >= 72
    assert resident.squad is None


def test_supplies_limit_resupply_healing_repairs_and_fuel():
    from fow.actions import resupply
    from fow.medical import recover
    from fow.maintenance import _repair, JOBS
    from fow import vdamage
    from fow.ammo import sources
    g = steppe()
    p = g.player
    stock = S.stores(g.sector, p.side)
    for it in sources(p, p.weapon):
        p.invent.remove(it)
    stock["ammo"] = .17
    guns = [i for i in p.inv if i.t.kind == "gun" and i.t.cal]   # (resupply fills every gun he has)
    before = sum(p.ammo_count(g_) for g_ in guns)
    g.map.add_item(p.x, p.y, Item("ammo_crate"))
    resupply(g, p)
    added = sum(p.ammo_count(g_) for g_ in guns) - before
    assert 0 < added <= 17 and abs(stock["ammo"] - (.17 - added / 100)) < 1e-6
    stock["ammo"] = 0
    assert resupply(g, p) is None
    # Same wound and rest, with and without a stocked hospital.
    post(g, "hospital", p.x, p.y, half=3)
    p.body.hp["torso"] = p.body.max["torso"] - 20
    p.body.wounds.clear()
    p.body.blood = 4000
    hp0 = p.body.hp["torso"]
    stock["medical"] = 0
    recover(g, p, 300)
    without = p.body.hp["torso"] - hp0
    assert p.body.blood == 4000
    stock["medical"] = 10
    recover(g, p, 300)
    assert p.body.hp["torso"] - hp0 > without and p.body.blood > 4000
    assert stock["medical"] < 10
    # A dry tank goes nowhere until somebody pours a can into it.
    v = vehicle(g, p.x + 2, p.y, "t34_76")
    v.ai["fuel"] = 0
    assert not vdamage.can_move(v) and g.try_move_vehicle(v, 1, 0) is None

    class Use:
        game = g

        def act(self, cost):
            self.cost = cost
    use = Use()
    can = Item("fuel_can")
    p.invent.slots["pack"] = Item("backpack")       # (room for it, whatever he was issued)
    assert p.add_item(can) is not None
    S.use(use, can)
    assert v.ai["fuel"] > 0 and vdamage.can_move(v) and use.cost > 0
    # And the workshop mends nothing without the parts.
    post(g, "motor_pool", v.x, v.y, half=3)
    v.parts["tracks"] = 1
    v.parts["engine"] = vdamage.OUT
    v.ai["maint"] = {"engine": JOBS["engine"][1]}
    stock["parts"] = 0
    _repair(g, v)
    assert not vdamage.can_move(v)
    stock["parts"] = 1
    _repair(g, v)
    assert vdamage.can_move(v) and stock["parts"] < 1


def test_encircled_depot_consumes_its_reserves_without_imports():
    g = steppe()
    st = g.strategic
    side = g.player.side
    s = st.at(st.w // 2, st.h // 2, create=True)
    s.control = side
    s.installations = [["depot", side, True]]
    for n in st.neighbors(s, create=True):
        n.control = other_side(side)
    st.focus = (s.x, s.y)
    st.compute_supply()
    stock = S.stores(s, side)
    stock.update({k: 10. for k in S.RESOURCES})
    S.strategic_tick(st)
    assert all(0 <= value < 10 for value in stock.values())


def test_papers_checks_cannot_see_through_walls():
    g = steppe()
    p = g.player
    enemy(g, p.x + 2, p.y, role="mp", name="Guard")
    p.ai.update(disguise=True, suspicion=0.)
    p.invent.slots["body"] = Item("civvies")
    p.weapon = None
    for y in range(g.map.h):
        g.map.set(p.x + 1, y, "wall_stone")
    g.map.refresh()
    for _ in range(20):
        g._disguise_tick()
    assert p.ai["disguise"] and p.ai["suspicion"] == 0
    g.map.set(p.x + 1, p.y, "grass", refresh=True)
    g._disguise_tick()
    assert p.ai["suspicion"] > 0


def test_air_and_sea_deliver_real_finite_stores():
    from fow.skysea import Plane, Ship, SkySea
    from fow.airlogistics import load, drop_supplies
    from fow.sealogistics import tick
    g = steppe()
    side = g.player.side
    W.state(g).update(intensity=1., wind=0., sea=0.)
    base = g.sector
    base.control = side
    dest = g.strategic.at(base.x + 1, base.y, create=True)
    dest.control = side
    ss = SkySea(g, base.x, base.y)
    plane = Plane("c47", side, "usa", 10, 10, 0, 300, kmh=200)
    stock = S.stores(base, side)
    stock.update(food=20., medical=20., ammo=20.)
    there = S.stores(dest, side)
    there.update(food=0., medical=0., ammo=0.)
    cargo = load(g, base, plane)
    assert cargo > 0 and stock["food"] == stock["medical"] == stock["ammo"] == 20 - cargo / 3
    ss.mission = dict(kind="resupply", target_sector=(dest.x, dest.y), target_pt=(10, 10))
    plane.alt = 900
    assert not drop_supplies(ss, plane)                     # (too high: nothing leaves the aircraft)
    plane.alt = 300
    assert drop_supplies(ss, plane)
    assert there["medical"] == cargo / 3                    # (no wind, on the mark: all of it arrives)
    assert not drop_supplies(ss, plane) and ss.mission["delivered"] == cargo
    oiler = Ship("cimarron", "allies", "usa", 0, 0, 0)
    escort = Ship("cannon", "allies", "usa", 1, 0, 0)
    repair = Ship("vestal", "allies", "usa", 0, 1, 0)
    ss.ships = [oiler, escort, repair]
    for s in ss.ships:
        s.kn = 0
    escort.fuel = 10
    escort.hp -= 10
    tick(ss)
    oil, parts = oiler.st["cargo"]["fuel"], repair.st["cargo"]["parts"]
    took = escort.fuel - 10
    assert took > 0 and oiler.ai["cargo"]["fuel"] == oil - took          # (what she took, the oiler lost)
    assert escort.hp > escort.st["hp"] - 10 and repair.ai["cargo"]["parts"] < parts
    W.state(g)["sea"] = 5
    tick(ss)
    assert escort.fuel == 10 + took                         # too rough to come alongside
    W.state(g)["sea"] = 0
    oiler.ai["cargo"]["fuel"] = 0
    tick(ss)
    assert escort.fuel == 10 + took                         # and a dry oiler gives nothing


def test_new_aircraft_and_ships_have_playable_layouts():
    from fow.data.vehicles import AIRCRAFT
    from fow.data.ships import SHIPS
    from fow.parked import DIMS, CARRIER_OK
    from fow.skysea import Plane, Ship, _latest, CARRIER_AIR
    from fow.shipyard import build
    for ident in ("a20", "a26", "b26", "p61", "c47", "c46", "pby", "beaufort", "barracuda", "b6n", "d4y", "ju188"):
        at = AIRCRAFT[ident]
        plane = Plane(ident, "allies", at.nations[0], 0, 0, 0, 1000)
        assert len(plane.hp["engine"]) == DIMS[ident][2]
    assert {"b6n", "d4y", "barracuda"} <= CARRIER_OK
    assert _latest("japan", 1944, CARRIER_AIR["japan"][1]) == "d4y"
    for ident in ("cannon", "evarts", "independence", "sangamon", "cimarron", "vestal", "river_frigate", "matsu"):
        ship = Ship(ident, "allies", SHIPS[ident]["nations"][0], 0, 0, 0)
        decks, order, frame = build(ship, random.Random(3))
        assert frame.L >= 40 and len(order) >= 3 and all(d.map.walk.any() for d in decks.values())


def test_transport_pilot_can_drop_and_aborted_load_returns_to_stock():
    from fow.skysea_missions import launch_air, check, _base_sector
    from fow.skysea import bearing
    g = field()
    W.state(g).update(intensity=1., wind=0., sea=0.)
    base = _base_sector(g, g.player.side)
    base_stock = S.stores(base, g.player.side)
    base_stock.update(ammo=100., food=100., medical=100.)
    ss = launch_air(g, "resupply", at_id="c46", base=base)
    assert ss is not None and ss.player_plane.ai["cargo"] > 0
    plane = ss.player_plane
    tx, ty = ss.mission["target_pt"]
    plane.x, plane.y, plane.alt, plane.kmh = tx, ty + 12, 350, 330
    plane.hdg = bearing(plane.x, plane.y, tx, ty)
    ss.station = "deck"
    until(g, lambda: ss.mission.get("delivered"), 120, step=lambda: ss._fly(plane))     # (the run in, from twelve tiles)
    assert ss.mission["delivered"] > 0 and plane.ai["cargo"] == 0
    # A lost dropping zone sends the aircraft home with its actual remaining cargo.
    base_stock.update(ammo=100., food=100., medical=100.)
    ss = launch_air(g, "resupply", at_id="c47", base=base)
    plane = ss.player_plane
    target = g.strategic.at(*ss.mission["target_sector"])
    target.control = other_side(g.player.side)
    merit = g.command.merit
    check(ss)
    assert ss.mission["stage"] == "home" and ss.mission["aborted"]
    plane.x, plane.y = ss.mission["base_pt"]
    plane.state = "landed"
    check(ss)
    assert plane.ai["cargo"] == 0 and base_stock["medical"] == 100
    assert ss.over == ("landed", (base.x, base.y)) and g.command.merit == merit
    base_stock["medical"] = 0
    assert launch_air(g, "resupply", at_id="c47", base=base) is None
