"""The assault landing: a timetable of waves, boats that shuttle, real ships' guns, and one battle for the
army, the navy and the air (fow/landing.py)."""
import hashlib
import pickle
from collections import Counter
from unittest.mock import patch

import numpy as np
import pytest

from test_smoke import Game
from fow import landing as LD
from fow import tiles as T
from fow.constants import other_side
from fow.streaming import ensure


def land(theatre="omaha44", nation="usa", seed=1, **setup):
    g = Game(theatre, nation, seed=seed, setup=dict(battlefield="standard", reality_radius=240, **setup))
    ensure(g)
    from fow.succession import set_autopilot
    set_autopilot(g, True)
    return g, g.landing


def run(g, turns, until=None):
    """World turns with the game's own way on when the player is killed (he is in the first wave)."""
    from fow.succession import candidates, choose, set_autopilot
    for _ in range(turns):
        if not g.player.alive:
            cands = candidates(g, g.player, "squad", "own") or candidates(g, g.player, "any", "any")
            if not cands:
                break
            choose(g, cands[0])
            set_autopilot(g, True)
        g.world_turn()
        if until is not None and until():
            return True
    return until is None


def events(L, kind):
    return [e for e in L.log if e["kind"] == kind]


def force(L):
    return Counter(events(L, "open")[0]["force"])


# ---------------------------------------------------------------- the table

@pytest.mark.parametrize("theatre", ["omaha44", "iwojima45", "sicily43"])
def test_the_landing_table_is_many_waves_of_the_force_that_is_afloat(theatre):
    g, L = land(theatre)
    rows = [s for s in L.serials if s["at"] is not None]
    assert len(rows) >= 7, [s["name"] for s in rows]
    assert [s["at"] for s in rows] == sorted(s["at"] for s in rows)
    # every unit of the force is in a wave (or the floating reserve): what the staff screen shows is what lands
    planned = sum((s["units"] for s in rows), Counter()) + L.reserve
    assert +planned == force(L)
    launched = sum((s["units"] for s in rows if s["state"] != "afloat"), Counter())
    assert +(L.afloat + launched) == force(L)
    sea = g.strategic.at(*L.sea)
    assert +Counter(sea.units[L.side]) == +L.afloat
    # the order of a real landing: assault infantry, the engineers with them, then the support weapons, the
    # command group with the naval liaison, and the aid station and the dump after the fighting men
    idx = {k: next((i for i, s in enumerate(rows) if f(s)), None) for k, f in dict(
        inf=lambda s: s["units"].get("inf"), eng=lambda s: s["gaps"], mortar=lambda s: s["units"].get("mortar"),
        sfcp=lambda s: s["sfcp"], medical=lambda s: s["extra"] == "medical",
        supply=lambda s: s["extra"] == "supply").items()}
    assert None not in idx.values(), idx
    assert idx["inf"] <= idx["eng"] <= idx["inf"] + 1
    assert idx["eng"] <= idx["mortar"] and idx["inf"] < idx["sfcp"]
    assert idx["medical"] > idx["mortar"] and idx["supply"] > idx["mortar"]
    last_inf = max(i for i, s in enumerate(rows) if s["units"].get("inf"))
    assert last_inf > idx["sfcp"]                      # follow-up battalions after the command party
    # a finite pool of boats, by the craft the plan names
    assert L.craft and all(p["total"] >= 1 and p["free"] <= p["total"] for p in L.craft.values())
    if theatre == "iwojima45":
        assert rows[0]["craft"] == "lvt" and "lvt" in L.craft
        from fow.fires import CarrierSquadron
        mine = [q for q in g.support.fires.squadrons if q.side == L.side]
        assert mine and all(isinstance(q, CarrierSquadron) and q.ship in L.ships for q in mine)
    if theatre == "sicily43":
        assert L.plan["prep"] is None


def test_armour_and_vehicles_are_in_the_table_in_tank_craft():
    g, L = land("omaha44", seed=1)
    assert force(L)["tank"] >= 2                       # some swim, some come in a tank landing craft
    rows = [s for s in L.serials if s["units"].get("tank")]
    assert {s["craft"] for s in rows} == {"dd", "lct"}
    assert sum(s["units"]["tank"] for s in rows) == force(L)["tank"]
    later = [s for s in L.serials if any(s["units"].get(k) for k in ("ht", "atgun", "td"))]
    assert later and all(s["craft"] in ("lct", "lcm") for s in later)
    first_inf = next(s for s in L.serials if s["units"].get("inf"))
    assert all(s["at"] > first_inf["at"] for s in later)       # the guns and half-tracks come after the infantry


def test_tanks_are_put_ashore_by_a_landing_craft_and_drive_off_the_beach():
    for seed in (2, 3, 4):
        g, L = land("omaha44", seed=seed)
        if not any(s["craft"] == "lct" and s["units"].get("tank") for s in L.serials):
            continue
        assert run(g, 420, until=lambda: bool(events(L, "rolloff")))
        ev = events(L, "rolloff")[0]
        assert ev["unit"] == "tank"
        tank = next(v for v in g.vehicles if v.ai.get("landed") is not None and v.side == L.side)
        assert tank.vt.vtype in ("tank", "ltank", "td", "spg") and not tank.dead
        la0, d0 = LD.ld(g, L, tank.x, tank.y)
        lane = LD.lane_at(L, la0)
        assert lane["d_deep"] <= d0 < lane["d_top"]    # she came down the ramp into the surf, not onto the bluff
        boat = next(v for s in L.serials for v in s["boats"] if v.vt.id == "lct6")
        assert boat.ai.get("ramp") and not boat.ai.get("cargo")
        assert boat.vt.size == (11, 3) and len(boat.cells()) > 20      # a tank landing craft, not a Higgins boat
        # (the question is whether she can get off the sand, not whether the defence lets her: stand it down)
        for v in g.vehicles:
            if v.side != L.side:
                v.crew, v.abandoned = 0, True

        from fow.vdamage import can_move

        def off():
            la, d = LD.ld(g, L, tank.x, tank.y)
            return tank.dead or not can_move(tank) or d >= d0 + 14
        run(g, 700, until=off)
        if tank.dead or not can_move(tank):
            continue                                   # (a Teller mine among the obstacles: try another morning)
        la, d = LD.ld(g, L, tank.x, tank.y)
        assert d >= d0 + 14, (d0, d, lane)
        return
    raise AssertionError("no tank got off the beach on any of three mornings")


def test_swimming_tanks_founder_in_a_sea():
    g, L = land("omaha44", seed=1)
    s = next(s for s in L.serials if s["craft"] == "dd")
    n = s["units"]["tank"]
    with patch.object(g.rng, "random", return_value=0.0):      # (every roll is the worst)
        LD._swim(g, L, s)
    assert s["founder"] == n and s["vehicles"] == 0 and L.lost["tank"] == n
    assert events(L, "dd")[0]["foundered"] == n


# ---------------------------------------------------------------- the beach decides

def test_a_wave_is_held_when_the_beach_is_a_killing_ground_and_diverted_to_where_men_got_ashore():
    g, L = land("omaha44", seed=1)
    s = next(s for s in L.serials if s["state"] == "afloat" and s["craft"] == "lcvp" and s["units"].get("inf"))
    t = g.turn
    L.touched = t
    for lane in L.lanes:
        lane["dead"] = [t] * 6
        lane["inland"] = 0
    due = s["due"]
    LD._muster(g, L, s)
    assert s["state"] == "afloat" and s["held"] == 1 and s["due"] > t and s["due"] != due
    assert events(L, "hold")[-1]["serial"] == s["n"]
    later = [o for o in L.serials if o["n"] > s["n"] and o["state"] == "afloat"]
    assert all(o["due"] >= s["due"] for o in later)    # nothing overtakes it at the line of departure
    # one lane is open: men are over the top there and the engineers have blown a gap
    good = L.lanes[4]
    good["dead"], good["inland"], good["cleared"] = [], 6, t
    LD._muster(g, L, s)
    assert s["state"] == "forming" and s["lanes"] == [4] and s["diverted"]
    assert events(L, "divert")[-1]["to"] == [good["name"]]


def test_vehicles_are_not_sent_onto_a_beach_with_no_room():
    g, L = land("omaha44", seed=1)
    s = next(s for s in L.serials if s["state"] == "afloat" and s["craft"] == "lcvp" and s["units"].get("inf"))
    s["craft"], s["units"] = "lct", Counter(tank=2)    # (a wave of tank landing craft)
    L.afloat["tank"] += 2
    L.touched = g.turn
    for lane in L.lanes:
        lane["sand"] = 30
    LD._muster(g, L, s)
    assert s["state"] == "afloat" and s["held"] == 1
    assert "no room" in events(L, "hold")[-1]["why"]


def test_boats_shuttle_and_a_boat_lost_is_not_there_for_the_next_wave(monkeypatch):
    g, L = land("omaha44", seed=1)
    first = next(s for s in L.serials if s["craft"] == "lcvp")
    pool = L.craft["lcvp"]
    total = pool["total"]
    assert pool["free"] == total - first["launched"]
    monkeypatch.setattr(LD, "TURNAROUND", 5)
    assert run(g, 600, until=lambda: first["state"] == "ashore" and len(events(L, "home")) >= 2)
    assert first["touched"] >= 1 and first["men"] > 0
    run(g, 80, until=lambda: all(v.ai.get("home") or v.ai.get("counted") or v.dead for v in first["boats"]))
    run(g, 12)
    home = [e for e in events(L, "home") if e["craft"] == "lcvp"]
    assert home                                        # they went out again...
    assert pool["free"] == pool["total"]               # ... and are free for another load
    # now the beach takes its toll: all but one of the boats are lost
    pool["total"] = pool["free"] = 1
    monkeypatch.setattr(LD, "TURNAROUND", 10 ** 6)     # (and the one that goes in does not get back in time)
    nxt = [s for s in L.serials if s["craft"] == "lcvp" and s["state"] == "afloat"]
    wave, after = nxt[0], nxt[1]
    planned = sum(wave["units"].values())
    after_before = sum(after["units"].values())
    assert planned >= 3
    wave["due"] = g.turn + 60
    run(g, 520, until=lambda: wave["state"] in ("inbound", "ashore") and not wave["queue"])
    assert wave["launched"] == 1                       # one boat, one load
    assert events(L, "short") and events(L, "short")[-1]["serial"] == wave["n"]
    assert sum(after["units"].values()) == after_before + planned - 1      # the rest wait for the next wave


def test_a_boat_destroyed_on_the_run_in_is_counted_out_of_the_pool():
    from fow.combat import destroy_vehicle
    g, L = land("omaha44", seed=1)
    first = next(s for s in L.serials if s["craft"] == "lcvp")
    pool = L.craft["lcvp"]
    total = pool["total"]
    boat = first["boats"][0]
    destroy_vehicle(g, boat, None, "a shell")
    run(g, 8)
    assert pool["lost"] == 1 and pool["total"] == total - 1 and first["lost"] == 1
    assert events(L, "boat_lost")[0]["craft"] == "lcvp"


def test_the_engineers_blow_a_gap_and_the_lane_is_open():
    g, L = land("omaha44", seed=1)
    lane = next(l for l in L.lanes if l["obstacles"])
    hog = T.ID["hedgehog"]

    def hogs():
        n = 0
        for la in range(lane["lat"] - 14, lane["lat"] + 15):
            for d in range(lane["d_deep"] - 3, lane["d_dry"] + 20):
                x, y = LD.xy(g, L, la, d)
                n += g.map.in_bounds(x, y) and g.map.t[x, y] == hog
        return n
    assert hogs() > 0 and lane["cleared"] is None
    LD._blow_gap(g, L, lane)
    assert hogs() == 0 and lane["cleared"] == g.turn
    assert LD._lane_score(lane, g.turn) > LD._lane_score(next(l for l in L.lanes if l["cleared"] is None), g.turn)


# ---------------------------------------------------------------- the ships' guns

def test_the_bombardment_is_real_ships_lifts_at_touchdown_and_a_sunk_ship_fires_no_more():
    from fow.data.ships import SHIPS
    from fow.skysea import Ship
    g, L = land("omaha44", seed=1)
    fires = g.support.fires
    nb = [b for b in fires.batteries if b.kind == "naval"]
    assert len(nb) == 7
    for b in nb:
        assert isinstance(b.ship, Ship) and b.ship in L.ships and b.ship.st is SHIPS[b.ship.sid]
        assert b.guns == b.ship.st["main"][1] and b.ammo == b.ship.ai["shells"] > 0
        assert LD.ship_km(g, L, b.ship) > 1.0          # on her station offshore
    texas = next(b for b in nb if b.name.startswith("USS Texas"))
    assert texas.ship.sid == "newyork" and texas.guns == 10 and texas.bt.cal == "14-inch"
    assert not any(q.cls in ("ap", "lst") for q in (b.ship for b in nb))        # transports have no fire plan
    seen = set()

    def shells():
        seen.update(s["source"] for s in g.shells)
        return any("14-inch" in s for s in seen) and any("5-inch" in s for s in seen)
    assert run(g, 150, until=shells), seen
    assert any(b.mission is not None and b.mission.get("prep") for b in nb) or L.landed["prep_rounds"] > 0
    assert texas.fired > 0
    # she is sunk: her guns are gone with her
    texas.ship.sunk = True
    assert texas.lost and texas.guns == 0
    run(g, 5)
    fired = texas.fired
    assert texas.mission is None
    run(g, 60)
    assert texas.fired == fired
    assert texas not in fires.ready(g, L.side)
    # the first ramp goes down: the fire lifts off the beach
    assert run(g, 400, until=lambda: L.touched is not None)
    assert L.lifted == L.touched
    rounds = L.landed["prep_rounds"]
    for b in nb:
        if b.mission is not None and b.mission.get("prep"):
            _kind, sec, pos = b.mission["target"]
            la, d = LD.ld(g, L, *fires.map_point(g, sec, pos))
            assert d >= min(l["d_top"] for l in L.lanes) + 40      # inland of the sand, not on it
    run(g, 120)
    assert L.landed["prep_rounds"] == rounds           # and no more is laid on it


def test_on_call_naval_fire_needs_the_shore_fire_control_party_and_a_radio():
    from fow.command import has_radio
    g, L = land("omaha44", seed=1)
    assert run(g, 420, until=lambda: L.touched is not None and any(
        a.side == L.side and a.alive and a.vehicle is None and not a.is_player and not a.downed
        and g.map.water[a.x, a.y] == 0 for a in g.actors))
    fires = g.support.fires
    nb = [b for b in fires.batteries if b.kind == "naval"]
    man = next(a for a in g.actors if a.side == L.side and a.alive and a.vehicle is None and not a.is_player
               and not a.downed and g.map.water[a.x, a.y] == 0)
    for a in g.near(man.x, man.y, 6, man.side):        # nobody near him has a set
        for it in [it for it in a.inv if it.t.get("tool") in ("radio", "handradio")]:
            a.remove_item(it)
    assert not has_radio(man)
    lane = L.lanes[0]
    tx, ty = LD.xy(g, L, lane["lat"], lane["d_top"] + 70)
    assert not LD._friends_near(g, L.side, tx, ty, LD.DANGER_CLOSE)

    def call():
        for b in nb:
            b.mission = None
        return fires.call(g, L.side, tx, ty, caller=man, kinds=("naval",), silent=True)
    assert call() is None                              # no radio
    assert LD.give_radio(man) and has_radio(man)
    assert call() is None                              # a radio, but he is not on the ships' net
    man.ai["sfcp"] = True
    b = call()
    assert b is not None and b.kind == "naval" and b.ship in L.ships
    assert b.mission["naval_call"] and b.mission["start"] >= g.turn + 50       # it takes time to reach the guns
    assert events(L, "call")[-1]["ship"] == b.name
    # a man beside the liaison can ask through him; a man out of earshot cannot
    other = next(a for a in g.actors if a.side == L.side and a.alive and a is not man and not a.is_player
                 and a.vehicle is None)
    g.remove_from_map(other)
    other.x, other.y = man.x + 1, man.y
    g.place_on_map(other)
    assert LD.liaison(g, L, other) is man
    # a company officer with his own set reaches him over the battalion net, once he is known to be ashore
    far = next(a for a in g.actors if a.side == L.side and a.alive and not a.is_player and a is not man
               and a is not other and max(abs(a.x - man.x), abs(a.y - man.y)) > 12)
    assert LD.give_radio(far)
    assert LD.liaison(g, L, far) is None
    L.sfcp = man.id
    assert LD.liaison(g, L, far) is man
    # the liaison's set is knocked out: nothing
    for it in [it for it in man.inv if it.t.get("tool") in ("radio", "handradio")]:
        man.remove_item(it)
    assert call() is None
    # and the ships will not fire into their own men
    assert LD.give_radio(man)
    for b in nb:
        b.mission = None
    heavy = [fires.call(g, L.side, man.x, man.y + 4, caller=man, kinds=("naval",), silent=True) for _ in range(6)]
    assert all(b is None or b.ship.cls not in ("bb", "ca") for b in heavy)
    assert any(e.get("why") == "danger close" for e in events(L, "refused"))


def test_a_planned_concentration_gets_no_ships_until_the_liaison_is_ashore():
    g, L = land("omaha44", seed=1)
    lane = L.lanes[0]
    tx, ty = LD.xy(g, L, lane["lat"], lane["d_top"] + 70)
    assert LD.barrage_kinds(g, L.side, ("gun", "naval"), tx, ty) == ("gun",)
    man = next(a for a in g.actors if a.side == L.side and a.alive and not a.is_player)
    L.sfcp = man.id
    assert "naval" in LD.barrage_kinds(g, L.side, ("gun", "naval"), tx, ty)
    assert LD.barrage_kinds(g, other_side(L.side), ("gun", "naval"), tx, ty) == ("gun", "naval")


def test_coast_guns_hit_the_ships_and_the_ships_answer():
    g, L = land("omaha44", seed=1)
    fires = g.support.fires
    guns = [b for b in fires.batteries if b.side != L.side and b.kind == "gun"]
    assert guns
    ammo = sum(b.ammo for b in guns)
    hp = sum(s.hp for s in L.ships)
    with patch.object(g.rng, "random", return_value=0.0):      # every round a hit
        LD.coast_guns(g, L, chance=1.0)
    assert sum(b.ammo for b in guns) < ammo            # their own rounds, from their own limbers
    assert sum(s.hp for s in L.ships) < hp
    assert events(L, "coast") and events(L, "coast")[0]["hits"] > 0
    cb = events(L, "counter_battery")
    assert cb and any(b.mission is not None and b.mission.get("cb_target") for b in fires.batteries if b.kind == "naval")
    # a destroyer hit hard enough hauls off, and is no longer a battery
    dd = next(s for s in L.ships if s.cls == "dd" and s.alive and not s.ai.get("withdrawn"))
    beach = g.strategic.at(*L.sec)
    afloat = g.strategic.fleet_ships(L.side, beach, ("dd",))
    arty = g.strategic._support_mult(L.side, "arty", beach)
    LD.ship_hit(g, L, dd, 2000, "a 150mm shell from the shore")
    assert dd.sunk or dd.ai.get("withdrawn")
    bat = next(b for b in fires.batteries if getattr(b, "ship", None) is dd)
    assert bat.lost and bat.guns == 0
    # the war map counts her out too: one fewer ship, less fire support for the sector
    assert g.strategic.fleet_ships(L.side, beach, ("dd",)) == afloat - 1
    for s in L.ships:
        if s.st["main"]:
            s.sunk = True
    assert g.strategic._support_mult(L.side, "arty", beach) < arty


def test_a_transport_sunk_takes_her_share_of_the_force_and_of_the_supply():
    g, L = land("omaha44", seed=1)
    st = g.strategic
    beach = st.at(*L.sec)
    assert st.supply_of(L.side, beach) == pytest.approx(0.2)     # what was carried, until a dump is ashore
    L.dump = (L.lanes[0]["lat"], L.lanes[0]["d_dry"] + 5)
    LD._beachhead(g, L)
    full = st.supply_of(L.side, beach)
    assert full > 0.9
    afloat = sum(L.afloat.values())
    ap = next(s for s in L.ships if s.cls == "ap")
    ap.sunk = True
    LD.strategic_tick(g)
    assert sum(L.afloat.values()) < afloat and sum(L.lost.values()) == afloat - sum(L.afloat.values())
    assert events(L, "ship_lost")[0]["how"] == "sunk"
    assert st.supply_of(L.side, beach) < full
    assert +Counter(st.at(*L.sea).units[L.side]) == +L.afloat


# ---------------------------------------------------------------- one war

def navy(seed=3):
    g = Game("omaha44", "usa", seed=seed, setup=dict(battlefield="standard", service="navy", scenario="sea:bombard"))
    return g, g.landing, g.skysea


def test_a_navy_career_off_the_beach_serves_in_a_ship_of_the_landing_and_her_salvo_lands_on_that_beach():
    from fow.skysea_exit import to_land
    g, L, ss = navy()
    me = ss.player_ship
    names = [f[0] for f in L.plan["fleet"]]
    assert me in L.ships and me.name in names          # a ship that was really there, not a chance-met one
    assert all(s in ss.ships for s in L.ships)         # and the rest of the force is on the same water
    bat = next(b for b in g.support.fires.batteries if getattr(b, "ship", None) is me)
    assert bat.kind == "naval"                         # the battery the shore calls is this ship
    assert tuple(ss.mission["shore"][3]) == L.sec
    assert not [s for s in ss.ships if s.side != me.side]
    assert "The landing table" in "\n".join(g.briefing)
    beach = g.strategic.at(*L.sec)
    enemy = other_side(L.side)
    before = sum(beach.units[enemy].values())
    me.main_ready = 0
    scars = len(L.scars)
    ok, words = ss.shore_salvo(me, ss.mission)
    assert ok and "salvo" in words.lower()
    assert len(L.scars) > scars and events(L, "salvo")[-1]["ship"] == me.name
    for _ in range(40):
        me.main_ready = 0
        ss.shore_salvo(me, ss.mission)
    assert sum(beach.units[enemy].values()) <= before
    # the landing table runs on the war map while he is at sea
    for _ in range(1300):
        g.world_turn()
    waves = [e for e in events(L, "wave") if e.get("coarse")]
    assert len(waves) >= 2 and sum(sum(e["landed"].values()) for e in waves) > 0
    # he goes ashore: the beach is the one that battle made
    marks = list(L.scars)
    assert marks
    g.domain, g.skysea = "land", None
    to_land(g, beach)
    assert (g.sector.x, g.sector.y) == L.sec
    assert events(L, "materialize")[-1]["marks"] > 0 and not L.scars
    craters = np.isin(g.map.t, [T.ID["crater"], T.ID["crater_big"]])
    hit = sum(bool(craters[LD.xy(g, L, la, d)]) for la, d, _big in marks if g.map.in_bounds(*LD.xy(g, L, la, d)))
    assert hit >= len(marks) // 4                      # where the shells fell (not in the sea, not through a roof)


def test_a_sunk_bombardment_ship_is_lost_to_the_sea_war_and_the_land_war_alike():
    g, L, ss = navy()
    dd = next(s for s in L.ships if s.cls == "dd" and s is not ss.player_ship)
    bat = next(b for b in g.support.fires.batteries if getattr(b, "ship", None) is dd)
    ss._sink(dd)
    assert bat.lost and bat not in g.support.fires.ready(g, L.side, L.sec, None)
    LD.strategic_tick(g)
    assert events(L, "ship_lost")[-1]["ship"] == dd.name


def test_close_support_is_a_real_squadrons_aircraft_and_the_maps_flak_can_shoot_it_down():
    from fow.data.vehicles import AIRCRAFT, VEHICLES
    from fow.entities import Vehicle
    g, L = land("omaha44", seed=1)
    sup = g.support
    fires = sup.fires
    lane = L.lanes[2]
    tx, ty = LD.xy(g, L, lane["lat"], lane["d_top"] + 30)
    assert sup.launch_sortie(L.side, target=(tx, ty), quiet=True)
    ac = sup.aircraft[-1]
    q = next(q for q in fires.squadrons if q.id == ac.squadron)
    assert q.side == L.side and ac.at is AIRCRAFT[q.atype] and q.out >= 1
    planes, lost = q.planes, q.lost
    # the map's own anti-aircraft gun, under its path
    vid = next(k for k, v in VEHICLES.items() if v.vtype == "aagun" and "germany" in v.nations and v.aa)
    from fow.spawn import vehicle_spot
    spot = vehicle_spot(g, tx, ty, VEHICLES[vid], 10, 0)
    gun = Vehicle(vid, other_side(L.side), "germany", spot[0], spot[1], 0)
    g.add_vehicle(gun)
    assert gun.active
    ac.x, ac.y = float(gun.x), float(gun.y)
    with patch.object(g.rng, "random", return_value=0.0):
        for _ in range(12):
            sup.aa_fire(ac)
            if ac.dead:
                break
    assert ac.dead
    sup.update_aircraft()
    assert q.planes == planes - 1 and q.lost == lost + 1       # a finite squadron: one fewer


def test_air_superiority_turns_a_raid_back_or_sends_it_at_the_ships():
    g, L = land("sicily43", seed=1)
    fires = g.support.fires
    enemy = other_side(L.side)
    raid = next(q for q in fires.squadrons if q.side == enemy)
    planes = raid.planes
    g.is_night = lambda: False                         # (the landing is at night; the raids came at first light)
    with patch.object(g.rng, "random", return_value=0.0):
        assert LD.sortie_gate(g, enemy) is False
    assert raid.planes == planes - 1 and events(L, "intercept")
    # no fighters up: it comes through, and some of it goes for the ships
    for q in fires.squadrons:
        if q.side == L.side:
            q.planes = 0
    raid.ready_at = 0
    seq = iter([0.4, 0.9, 0.0, 0.9, 0.0, 0.9, 0.0] + [0.9] * 40)
    hp = sum(s.hp for s in L.ships)
    with patch.object(g.rng, "random", side_effect=lambda: next(seq)):
        assert LD.sortie_gate(g, enemy) is False
    assert events(L, "air_raid")[-1]["hits"] >= 1 and sum(s.hp for s in L.ships) < hp
    assert LD.sortie_gate(g, L.side) is True


def test_an_air_career_flies_close_support_over_the_landing_beach_against_its_own_defences():
    g = Game("omaha44", "usa", seed=3, setup=dict(battlefield="standard", service="air", scenario="air:attack"))
    L, ss = g.landing, g.skysea
    assert tuple(ss.mission["target_sector"]) == L.sec
    assert ss.ground and all(tuple(t["sector"]) == L.sec for t in ss.ground)
    flak = [f for f in ss.flak if f.get("landing")]
    assert len(flak) == 1 and flak[0]["side"] == other_side(L.side)
    assert "The landing table" in "\n".join(g.briefing)
    # a strongpoint bombed out is a loss to the men who hold the beach, and a hole in it afterwards
    beach = g.strategic.at(*L.sec)
    enemy = other_side(L.side)
    before = sum(beach.units[enemy].values())
    for t in ss.ground:
        ss._ground_dead(t, ss.player_plane)
    assert sum(beach.units[enemy].values()) < before
    assert len(events(L, "air_kill")) == len(ss.ground) and L.scars


# ---------------------------------------------------------------- what the player is told

def test_the_briefing_gives_the_table_and_the_fire_plan_and_the_orders_line_keeps_the_clock():
    from fow.entities import Item
    g, L = land("omaha44", seed=1)
    text = "\n".join(g.briefing)
    assert "The landing table. Omaha Beach, H-hour 06:34." in text
    assert "<- your wave" in text and "The fire plan. USS Texas" in text
    assert "naval shore fire control party, which lands at H+50" in text
    assert "Your beach is " in text and "Supply." in text
    mine = LD.player_serial(g, L)
    assert mine is not None and mine["units"].get("inf")
    if g.player.has_tool("watch") is None:
        g.player.add_item(Item("watch"))
    g.update_orders(force=True)
    lane = LD.player_lane(g, L)
    assert lane["name"] in g.player_orders and "H-hour in" in g.player_orders and "next wave" in g.player_orders
    watch = g.player.has_tool("watch")
    g.player.remove_item(watch)
    g.update_orders(force=True)
    assert "H-hour in" not in g.player_orders          # no watch, no clock


def test_the_defender_is_told_what_his_look_outs_can_see_and_never_the_table():
    g, L = land("omaha44", "germany", seed=1)
    text = "\n".join(g.briefing)
    assert "What the look-outs report" in text and "battleship" in text
    assert "The landing table" not in text and "H-hour" not in text
    assert run(g, 330, until=lambda: any(m.text.startswith("Look-out:") for m in g.messages))
    g.update_orders(force=True)
    assert "[Look-outs:" in g.player_orders and "landing craft coming in" in g.player_orders


# ---------------------------------------------------------------- nothing else changes

def _state(g):
    return hashlib.sha1(repr(g.rng.getstate()).encode()).hexdigest()


@pytest.mark.parametrize("theatre,nation", [("bocage44", "usa"), ("kursk43", "ussr"), ("crete41", "germany"),
                                             ("guadalcanal42", "usa")])
def test_a_theatre_with_no_landing_is_built_with_the_same_random_draws(theatre, nation, monkeypatch):
    def build():
        # (the same counters each time: entity ids stagger AI duties, and so the draws)
        import itertools
        from fow import entities
        from fow.ai import Squad
        from fow.skysea import Plane, Ship
        monkeypatch.setattr(entities, "_ids", itertools.count(1))
        for cls in (Squad, Plane, Ship):
            monkeypatch.setattr(cls, "_next", 1)
        return Game(theatre, nation, seed=2, setup={"battlefield": "standard"})
    g = build()
    assert g.__dict__.get("landing") is None
    ref = (_state(g), len(g.actors), len(g.vehicles))
    # the same game with the landing's data taken out and its code forbidden: nothing of it was used
    from fow.data import ships, vehicles

    def forbidden(*a, **k):
        raise AssertionError("landing code ran in a theatre with no landing")
    for name in ("open_assault", "tick", "strategic_tick", "craft_act", "screen_call", "after_call",
                 "barrage_kinds", "sortie_gate", "briefing", "orders_line"):
        monkeypatch.setattr(LD, name, forbidden)
    for k in ("lcm3", "lct6"):
        monkeypatch.delitem(vehicles.VEHICLES, k)
    for k in ("newyork", "wyoming", "nevada", "tennessee", "newmexico", "brooklyn", "apa"):
        monkeypatch.delitem(ships.SHIPS, k)
    g2 = build()
    assert (_state(g2), len(g2.actors), len(g2.vehicles)) == ref


def test_a_landing_survives_a_save():
    g, L = land("omaha44", seed=1)
    run(g, 40)
    g2 = pickle.loads(pickle.dumps(g))
    L2 = g2.landing
    assert [s["state"] for s in L2.serials] == [s["state"] for s in L.serials]
    bat = next(b for b in g2.support.fires.batteries if b.kind == "naval")
    assert bat.ship in L2.ships and bat.ammo == bat.ship.ai["shells"]
    for _ in range(30):
        g2.world_turn()
