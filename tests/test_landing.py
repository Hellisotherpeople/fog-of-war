"""The assault landing: a timetable of waves, boats that shuttle, real ships' guns, and one battle for the
army, the navy and the air (fow/landing.py)."""
import hashlib
import pickle
from collections import Counter
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest

from scene import Game, man, put, turns, unradio, until
from test_streaming import generated
from fow import landing as LD
from fow import tiles as T
from fow.ai import Order
from fow.constants import other_side
from fow.data.theatres import LANDINGS
from fow.spawn import free_tile_near


def land(theatre="omaha44", nation="usa", seed=1, **setup):
    """A landing as the game opens it on its own generated beach, the first waves on the water and you
    a rifleman on your training (made once and copied: test_streaming.generated)."""
    g = generated(theatre, nation, seed=seed, **dict(dict(reality_radius=240), **setup))
    from fow.succession import set_autopilot
    set_autopilot(g, True)
    return g, g.landing


def table(theatre, **force):
    """The landing table a theatre's plan makes of a force afloat (it is arithmetic: no beach is needed)."""
    L = LD.Landing("allies", (0, 0), (0, -1), "N", LANDINGS[theatre], 180, 120)
    LD._build_serials(SimpleNamespace(turn=0, troop_scale=1.0), L, Counter(force))
    return L


def wave(g, L, craft, due=20, **units):
    """A wave of the test's own in the table: its load in the ships, a boat in the pool for every boatload,
    due in `due` seconds (None: it stays in the ships until the test musters it)."""
    s = dict(n=max(s["n"] for s in L.serials) + 1, at=None, due=10 ** 9 if due is None else g.turn + due,
             name="the test's wave", craft=craft, units=Counter(units), extra=None, gaps=False, sfcp=False,
             state="afloat", queue=[], boats=[], lanes=[], held=0, launched=0, touched=0, men=0, vehicles=0,
             lost=0, founder=0, diverted=False, go=0)
    L.serials.append(s)
    L.afloat.update(units)
    for q in LD._loads(s):
        if q["kind"] != "dd":
            pool = L.craft.setdefault(q["kind"], dict(total=0, free=0, back=[], lost=0))
            pool["total"] += 1
            pool["free"] += 1
    return s


def dry_sand(g, L, lane=None, d=2):
    """Open ground just above the tide line of a lane (the middle one unless told)."""
    lane = lane or L.lanes[len(L.lanes) // 2]
    return free_tile_near(g, *LD.xy(g, L, lane["lat"], lane["d_dry"] + d), 12)


def strand(g, L, lane, depth=14, half=8):
    """A strip of beach of the test's own on that lane: every dry tile from the shallows to `depth` tiles
    above the tide line is open sand, whatever the generator built there (a sea wall, a garden, a house
    at the water's edge), and the chart says so.  Returns the point at the top of it."""
    m = g.map
    for la in range(lane["lat"] - half, lane["lat"] + half + 1):
        for d in range(lane["d_deep"], lane["d_dry"] + depth + 5):
            x, y = LD.xy(g, L, la, d)
            if m.in_bounds(x, y) and not m.water[x, y]:
                m.set(x, y, "sand")
    m.refresh()
    lane["d_top"] = lane["d_dry"] + depth
    return LD.xy(g, L, lane["lat"], lane["d_top"] + 2)


def ashore(g, L, lane=None, **kw):
    """A man of the landing put down on the dry sand."""
    return man(g, *dry_sand(g, L, lane), nation=g.side_nation(L.side), **kw)


def clear_beach(g, L, monkeypatch):
    """The beach and its sea with nobody on them but you: no man of either army, no boat of the opening
    waves, the rest of the table held in the ships, every gun and both air forces silent, no obstacle or
    mine left in the surf, and a flat calm.  Nothing takes a turn but the wave a test sends in, which forms
    up close inshore instead of two hundred yards out and comes in on the middle lane (where a wave of a
    boat or two is sent): that lane is a `strand` of open sand, and is what is returned.

    You stand on the first lane, well along the beach (a defender stays where his army put him): a
    rifleman within a hundred yards is infantry a landed tank would wait for, and you are not going anywhere.

    For a test about the boats and the table: who dies on the sand, what the swell does to a boat and what
    the generator built at the water's edge are not its business."""
    from fow.succession import set_autopilot
    p, st = g.player, g.landscape
    set_autopilot(g, False)
    monkeypatch.setattr(LD, "MAX_LOD", 30)
    monkeypatch.setattr("fow.weather.sea_state", lambda game: 0.0)
    L.plan = dict(L.plan, swell=0.0, tide=None)
    p.vehicle = None
    p.body.wounds.clear()
    if p.side == L.side:
        p.x, p.y = LD.xy(g, L, L.lanes[0]["lat"], L.lanes[0]["d_dry"] + 2)
    sq = p.squad
    sq.members, sq.leader, sq.vehicles, sq.player_led = [p], p, [], True
    g.actors, g.vehicles, g.squads = [p], [], [sq]
    st.actors, st.vehicles, st.squads = {p.id: p}, {}, {sq.id: sq}
    st.active_actors, st.active_vehicles, st.active_squads = {p.id}, set(), {sq.id}
    st.reserves = {k: [w for w in ws if w.get("afloat")] for k, ws in st.reserves.items()}
    st.refresh(g, force=True)
    if p.side == L.side:
        put(g, p, *(dry_sand(g, L, L.lanes[0]) or p.pos))     # (on his feet on open ground, not in a wall)
    sq.order = Order("hold", target=p.pos)
    g.command.organise(g)
    L.boats = []
    for s in L.serials:
        if s["state"] == "afloat":
            s["due"] = 10 ** 9
        else:
            s.update(state="ashore", queue=[], boats=[])
    for pool in L.craft.values():
        pool.update(free=pool["total"], back=[])
    L.air_done, L.lifted = True, g.turn                # (no bombers, and the ships have ceased fire)
    for b in g.support.fires.batteries:
        if b.side != L.side:
            b.lost = True
    g.support.next_sortie = {k: 10 ** 9 for k in g.support.next_sortie}
    g.threat = dict(sector=(g.sector.x, g.sector.y), since=0, last=10 ** 9, events=[], retire=[], warned=None)
    g.map.mines.clear()
    for lane in L.lanes:
        LD._blow_gap(g, L, lane)
    g.effects, g.sound_marks = [], []
    middle = L.lanes[len(L.lanes) // 2]
    strand(g, L, middle)
    return middle


def events(L, kind):
    return [e for e in L.log if e["kind"] == kind]


def force(L):
    return Counter(events(L, "open")[0]["force"])


# ---------------------------------------------------------------- the table

@pytest.mark.parametrize("theatre", ["omaha44", "iwojima45", "sicily43"])
def test_the_landing_table_puts_a_force_ashore_in_the_order_of_a_real_landing(theatre):
    afloat = dict(inf=14, mg=3, mortar=3, eng=2, hq=2, at=2, sniper=1, tank=4, td=1, ht=2, atgun=2)
    L = table(theatre, **afloat)
    rows = [s for s in L.serials if s["at"] is not None]
    assert len(rows) >= 7, [s["name"] for s in rows]
    assert [s["at"] for s in rows] == sorted(s["at"] for s in rows)
    # every unit of the force is in a wave (or the floating reserve): what the staff screen shows is what lands
    assert +(sum((s["units"] for s in rows), Counter()) + L.reserve) == Counter(afloat)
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
    assert L.craft and all(p["total"] >= 1 and p["free"] == p["total"] for p in L.craft.values())
    assert set(L.craft) == {q["kind"] for s in L.serials for q in LD._loads(s)} - {"dd"}
    # armour and vehicles are in the table, in the craft that carry them
    armour = [s for s in rows if s["units"].get("tank")]
    assert sum(s["units"]["tank"] for s in armour) == afloat["tank"]
    later = [s for s in rows if any(s["units"].get(k) for k in ("ht", "atgun", "td"))]
    assert later and all(s["craft"] in ("lct", "lcm") for s in later)
    assert all(s["at"] > rows[idx["inf"]]["at"] for s in later)   # the guns and half-tracks come after the infantry
    if theatre == "omaha44":
        assert {s["craft"] for s in armour} == {"dd", "lct"}     # some swim, some come in a tank landing craft
    if theatre == "iwojima45":
        assert rows[0]["craft"] == "lvt" and "lvt" in L.craft    # amphibian tractors over the reef


@pytest.mark.parametrize("theatre", ["omaha44", "iwojima45"])
def test_the_force_in_the_table_is_the_force_that_is_afloat(theatre):
    g, L = land(theatre)
    rows = [s for s in L.serials if s["at"] is not None]
    assert rows and force(L)
    assert +(sum((s["units"] for s in rows), Counter()) + L.reserve) == force(L)
    launched = sum((s["units"] for s in rows if s["state"] != "afloat"), Counter())
    assert launched                                    # the game opens with the first waves on the water
    assert +(L.afloat + launched) == force(L)
    sea = g.strategic.at(*L.sea)
    assert +Counter(sea.units[L.side]) == +L.afloat
    assert all(p["free"] <= p["total"] for p in L.craft.values())
    if theatre == "iwojima45":                         # a carrier landing flies its carriers' own air groups
        from fow.fires import CarrierSquadron
        mine = [q for q in g.support.fires.squadrons if q.side == L.side]
        assert mine and all(isinstance(q, CarrierSquadron) and q.ship in L.ships for q in mine)


def test_tanks_are_put_ashore_by_a_landing_craft_and_drive_off_the_beach(monkeypatch):
    from fow.vdamage import can_move
    g, L = land()
    lane = clear_beach(g, L, monkeypatch)
    s = wave(g, L, "lct", tank=1)
    until(g, lambda: events(L, "rolloff"), 200)
    assert events(L, "rolloff")[0]["unit"] == "tank" and s["lanes"] == [lane["i"]]
    boat = s["boats"][0]
    assert boat.ai.get("ramp") and not boat.ai.get("cargo")
    assert boat.vt.id == LD.CRAFT_VID["lct"] and len(boat.cells()) > 20     # a tank landing craft, not a Higgins boat
    tank = next(v for v in g.vehicles if v.ai.get("landed") is not None)
    assert tank.side == L.side and tank.vt.vtype in ("tank", "ltank", "td", "spg") and not tank.dead
    la0, d0 = LD.ld(g, L, tank.x, tank.y)
    assert LD.lane_at(L, la0) is lane
    # she came down the ramp into the surf, not onto the bluff
    assert lane["d_deep"] <= d0 < lane["d_top"], (
        f"off the ramp at depth {d0}, but the chart has the shallows of {lane['name']} from {lane['d_deep']} and "
        f"its tide line at {lane['d_dry']}: is something dry standing in the sea on that lane?")
    # She goes where she is sent, and the side's commander may send her along the shore: the beachmaster's
    # order takes her up the sand.  (No riflemen within a hundred yards, so she does not halt for them.)
    top = LD.xy(g, L, lane["lat"], lane["d_top"] + 2)
    tank.squad.order = Order("move", target=top, radius=3, issued=g.turn, src="staff")
    there = lambda: max(abs(tank.x - top[0]), abs(tank.y - top[1])) <= 3
    until(g, lambda: tank.dead or not can_move(tank) or there(), 200)
    assert not tank.dead and can_move(tank) and there()
    assert LD.ld(g, L, tank.x, tank.y)[1] >= lane["d_top"] - 1 > d0     # above the sand she landed on


def test_swimming_tanks_founder_in_a_sea():
    g, L = land()
    s = wave(g, L, "dd", due=None, tank=3)
    lost = L.lost["tank"]
    with patch.object(g.rng, "random", return_value=0.0):      # (every roll is the worst)
        LD._swim(g, L, s)
    assert s["founder"] == 3 and s["vehicles"] == 0 and L.lost["tank"] == lost + 3
    assert events(L, "dd")[-1]["foundered"] == 3


# ---------------------------------------------------------------- the beach decides

def test_a_wave_is_held_when_the_beach_is_a_killing_ground_and_diverted_to_where_men_got_ashore():
    g, L = land()
    s = wave(g, L, "lcvp", due=None, inf=3)
    later = wave(g, L, "lcvp", due=None, inf=1)
    s["due"] = later["due"] = g.turn + 400
    t = g.turn
    L.touched = t
    for lane in L.lanes:
        lane["dead"] = [t] * 6
        lane["inland"] = 0
    due = s["due"]
    LD._muster(g, L, s)
    assert s["state"] == "afloat" and s["held"] == 1 and s["due"] > t and s["due"] != due
    assert events(L, "hold")[-1]["serial"] == s["n"]
    assert later["due"] >= s["due"]                    # nothing overtakes it at the line of departure
    # one lane is open: men are over the top there and the engineers have blown a gap
    good = L.lanes[-1]
    good["dead"], good["inland"], good["cleared"] = [], 6, t
    LD._muster(g, L, s)
    assert s["state"] == "forming" and s["lanes"] == [good["i"]] and s["diverted"]
    assert events(L, "divert")[-1]["to"] == [good["name"]]


def test_vehicles_are_not_sent_onto_a_beach_with_no_room():
    g, L = land()
    tanks = wave(g, L, "lct", due=None, tank=2)
    rifles = wave(g, L, "lcvp", due=None, inf=2)
    L.touched = g.turn
    for lane in L.lanes:
        lane["sand"] = 30                              # (men lying on every yard of it)
    LD._muster(g, L, tanks)
    assert tanks["state"] == "afloat" and tanks["held"] == 1
    assert events(L, "hold")[-1]["serial"] == tanks["n"]
    LD._muster(g, L, rifles)
    assert rifles["state"] == "forming" and not rifles["held"]       # men on foot can still be put ashore


def test_boats_shuttle_and_a_boat_lost_is_not_there_for_the_next_wave(monkeypatch):
    g, L = land()
    clear_beach(g, L, monkeypatch)
    monkeypatch.setattr(LD, "TURNAROUND", 5)
    L.craft.pop("lcm", None)                           # (tank lighters: a pool that is this test's alone)
    first = wave(g, L, "lcm", inf=2)
    pool = L.craft["lcm"]
    assert pool["total"] == pool["free"] == 2
    until(g, lambda: first["state"] == "ashore", 200)
    assert first["launched"] == first["touched"] == 2 and first["men"] > 0 and pool["free"] == 0
    until(g, lambda: pool["free"] == 2, 300)           # they went out again, and are free for another load
    assert len([e for e in events(L, "home") if e["serial"] == first["n"]]) == 2
    # now the beach takes its toll: all but one of the boats are lost
    monkeypatch.setattr(LD, "TURNAROUND", 10 ** 6)     # (and the one that goes in does not get back in time)
    short = wave(g, L, "lcm", inf=3)
    after = wave(g, L, "lcm", due=None, inf=1)
    pool["total"] = pool["free"] = 1
    until(g, lambda: short["launched"] == 1, 100)
    turns(g, 20)
    assert short["state"] == "forming" and len(short["queue"]) == 2     # the rest wait at the line for a boat...
    short["due"] = g.turn - 300                        # ... and five minutes on, none has come back
    until(g, lambda: not short["queue"], 20)
    assert short["launched"] == 1                      # one boat, one load
    assert events(L, "short")[-1]["serial"] == short["n"]
    assert after["units"] == Counter(inf=3)            # the rest wait for the next wave that uses those boats


def test_a_boat_destroyed_on_the_run_in_is_counted_out_of_the_pool():
    from fow.combat import destroy_vehicle
    g, L = land()
    assert L.boats                                     # the game opens with the first waves on the water
    boat = next(v for v in L.boats if g.player not in v.passengers)
    s = LD._serial(L, boat.ai["serial"])
    pool = L.craft[boat.ai["craft"]]
    total = pool["total"]
    destroy_vehicle(g, boat, None, "a shell")
    LD._boats(g, L)
    assert pool["lost"] == 1 and pool["total"] == total - 1 and s["lost"] == 1
    assert events(L, "boat_lost")[0]["craft"] == boat.ai["craft"] and boat not in L.boats


def test_the_engineers_blow_a_gap_and_the_lane_is_open():
    g, L = land()
    lane = L.lanes[0]
    hog = T.ID["hedgehog"]
    for la in (-6, 0, 6):                              # (obstacles of the test's own in the shallows of the lane)
        g.map.set(*LD.xy(g, L, lane["lat"] + la, lane["d_deep"] + 1), "hedgehog")
    g.map.refresh()
    lane.update(obstacles=lane["obstacles"] + 3, cleared=None)

    def hogs():
        n = 0
        for la in range(lane["lat"] - 14, lane["lat"] + 15):
            for d in range(lane["d_deep"] - 3, lane["d_dry"] + 20):
                x, y = LD.xy(g, L, la, d)
                n += g.map.in_bounds(x, y) and g.map.t[x, y] == hog
        return n
    assert hogs() >= 3
    closed = LD._lane_score(lane, g.turn)
    LD._blow_gap(g, L, lane)
    assert hogs() == 0 and lane["cleared"] == g.turn
    assert LD._lane_score(lane, g.turn) > closed       # the next wave is sent where the gap is


def test_a_lane_is_charted_up_clean_beach_whatever_stands_in_the_water_or_on_the_sand():
    g, L = land()
    m = g.map
    lane = L.lanes[len(L.lanes) // 2]
    strand(g, L, lane)
    line = lane["lat"]
    m.set(*LD.xy(g, L, line, lane["d_deep"] - 6), "wall_stone")      # a wall standing in the deep water, on its line
    for la in (line - 1, line, line + 1):                            # ... and a strip of quay where its sand was
        for d in range(lane["d_dry"], lane["d_dry"] + 4):
            m.set(*LD.xy(g, L, la, d), "paved")
    m.refresh()
    chart = LD.Landing(L.side, L.sec, L.sea, L.edge, L.plan, L.w, L.h)
    LD._survey(g, chart)
    assert all(l["d_deep"] < l["d_dry"] < l["d_top"] for l in chart.lanes)
    new = chart.lanes[lane["i"]]
    assert new["lat"] != line and abs(new["lat"] - line) < LD.LANE_W // 2
    assert T.DEFS[int(m.t[LD.xy(g, L, new["lat"], new["d_dry"])])].key in LD.SAND     # the tide line is on the beach
    assert all(m.water[LD.xy(g, L, new["lat"], d)] == 1 for d in range(new["d_deep"], new["d_dry"]))


# ---------------------------------------------------------------- the ships' guns

def test_the_bombardment_is_real_ships_lifts_at_touchdown_and_a_sunk_ship_fires_no_more(monkeypatch):
    from fow.data.ships import SHIPS
    from fow.skysea import Ship
    g, L = land()
    clear_beach(g, L, monkeypatch)
    L.lifted = None                                    # (the fire plan is running, as it was when the game opened)
    fires = g.support.fires
    nb = [b for b in fires.batteries if b.kind == "naval"]
    for b in nb:
        assert isinstance(b.ship, Ship) and b.ship in L.ships and b.ship.st == SHIPS[b.ship.sid]
        assert b.guns == b.ship.st["main"][1] and b.ammo == b.ship.ai["shells"] > 0
        assert LD.ship_km(g, L, b.ship) > 1.0          # on her station offshore
        assert b.ship.cls not in ("ap", "lst")         # transports have no fire plan
    # (the plan's battleships and destroyers, by name: ships that were there)
    assert {b.ship.name for b in nb} == {name for name, sid, _off in L.plan["fleet"] if SHIPS[sid]["cls"] in ("bb", "dd")}
    heavy = next(b for b in nb if b.ship.cls == "bb")
    light = next(b for b in nb if b.ship.cls == "dd")
    seen = set()

    def shells():
        seen.update(s["source"] for s in g.shells)
        return any(heavy.bt.cal in s for s in seen) and any(light.bt.cal in s for s in seen)
    until(g, shells, 150)
    assert L.landed["prep_rounds"] > 0 and heavy.fired > 0
    # she is sunk: her guns are gone with her
    heavy.ship.sunk = True
    assert heavy.lost and heavy.guns == 0
    turns(g, 5)
    fired = heavy.fired
    assert heavy.mission is None
    turns(g, 30)
    assert heavy.fired == fired
    assert heavy not in fires.ready(g, L.side)
    # the first ramp goes down: the fire lifts off the beach
    assert L.lifted is None
    wave(g, L, "lcvp", inf=1)
    until(g, lambda: L.touched is not None, 200)
    assert L.lifted == L.touched
    rounds = L.landed["prep_rounds"]
    for b in nb:
        if b.mission is not None and b.mission.get("prep"):
            _kind, sec, pos = b.mission["target"]
            la, d = LD.ld(g, L, *fires.map_point(g, sec, pos))
            assert d >= min(l["d_top"] for l in L.lanes) + 40      # inland of the sand, not on it
    turns(g, 40)
    assert L.landed["prep_rounds"] == rounds           # and no more is laid on it


def test_on_call_naval_fire_needs_the_shore_fire_control_party_and_a_radio(monkeypatch):
    from fow.command import has_radio
    g, L = land()
    clear_beach(g, L, monkeypatch)
    fires = g.support.fires
    nb = [b for b in fires.batteries if b.kind == "naval"]
    caller = ashore(g, L)
    unradio(caller)
    lane = L.lanes[0]
    tx, ty = LD.xy(g, L, lane["lat"], lane["d_top"] + 70)
    assert not LD._friends_near(g, L.side, tx, ty, LD.DANGER_CLOSE)

    def call(x=tx, y=ty):
        for b in nb:
            b.mission = None
        return fires.call(g, L.side, x, y, caller=caller, kinds=("naval",), silent=True)
    assert call() is None                              # no radio
    assert LD.give_radio(caller) and has_radio(caller)
    assert call() is None                              # a radio, but he is not on the ships' net
    caller.ai["sfcp"] = True
    b = call()
    assert b is not None and b.kind == "naval" and b.ship in L.ships
    assert b.mission["naval_call"] and b.mission["start"] >= g.turn + 50       # it takes time to reach the guns
    assert events(L, "call")[-1]["ship"] == b.name
    # a man beside the liaison can ask through him; a man out of earshot cannot
    beside = man(g, *free_tile_near(g, caller.x + 1, caller.y, 2), nation=caller.nation)
    assert LD.liaison(g, L, beside) is caller
    # a company officer with his own set reaches him over the battalion net, once he is known to be ashore
    far = man(g, *free_tile_near(g, g.player.x, g.player.y, 4), nation=caller.nation)     # (along the beach, with you)
    assert max(abs(far.x - caller.x), abs(far.y - caller.y)) > 12
    assert LD.give_radio(far)
    assert LD.liaison(g, L, far) is None
    L.sfcp = caller.id
    assert LD.liaison(g, L, far) is caller
    # the liaison's set is knocked out: nothing
    unradio(caller)
    assert call() is None
    # and the ships will not fire into their own men
    assert LD.give_radio(caller)
    heavy = [call(caller.x, caller.y + 4) for _ in range(6)]
    assert all(b is None or b.ship.cls not in ("bb", "ca") for b in heavy)
    assert any(e.get("why") == "danger close" for e in events(L, "refused"))


def test_a_planned_concentration_gets_no_ships_until_the_liaison_is_ashore():
    g, L = land()
    lane = L.lanes[0]
    tx, ty = LD.xy(g, L, lane["lat"], lane["d_top"] + 70)
    assert LD.barrage_kinds(g, L.side, ("gun", "naval"), tx, ty) == ("gun",)
    L.sfcp = ashore(g, L).id                           # (ashore, and nowhere near where the fire is wanted)
    assert "naval" in LD.barrage_kinds(g, L.side, ("gun", "naval"), tx, ty)
    assert LD.barrage_kinds(g, other_side(L.side), ("gun", "naval"), tx, ty) == ("gun", "naval")


def test_coast_guns_hit_the_ships_and_the_ships_answer():
    from fow.data.vehicles import BATTERIES
    from fow.support import available
    g, L = land()
    fires = g.support.fires
    enemy = other_side(L.side)
    # coast artillery of the test's own behind the beach (a battery of each gun their army has), whatever
    # the war map began with
    nat = g.side_nation(enemy)
    for bt in available(BATTERIES, nat, g.year):
        if not bt.naval and not bt.rocket and "mortar" not in bt.cal and "mortar" not in bt.name:
            fires._add_battery(g, enemy, nat, bt, L.sec)
    guns = [b for b in fires.batteries if b.side == enemy and b.kind == "gun"]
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
    g, L = land()
    st = g.strategic
    beach = st.at(*L.sec)
    carried = st.supply_of(L.side, beach)              # what was brought in the boats, until a dump is ashore
    L.dump = (L.lanes[0]["lat"], L.lanes[0]["d_dry"] + 5)
    LD._beachhead(g, L)
    full = st.supply_of(L.side, beach)
    assert full > 2 * carried
    afloat = sum(L.afloat.values())
    ap = next(s for s in L.ships if s.cls == "ap")
    ap.sunk = True
    LD.strategic_tick(g)
    assert sum(L.afloat.values()) < afloat and sum(L.lost.values()) == afloat - sum(L.afloat.values())
    assert events(L, "ship_lost")[0]["how"] == "sunk"
    assert carried < st.supply_of(L.side, beach) < full
    assert +Counter(st.at(*L.sea).units[L.side]) == +L.afloat


# ---------------------------------------------------------------- one war

def navy(seed=3):
    g = Game("omaha44", "usa", seed=seed, setup=dict(battlefield="standard", service="navy", scenario="sea:bombard"))
    return g, g.landing, g.skysea


def briefed(g):
    """Is the landing's own briefing (the table or the look-outs' report) in what the player was told?"""
    told = LD.briefing(g)
    return len(told) > 1 and all(line in g.briefing for line in told)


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
    assert briefed(g)
    beach = g.strategic.at(*L.sec)
    enemy = other_side(L.side)
    before = sum(beach.units[enemy].values())
    me.main_ready = 0
    scars = len(L.scars)
    ok, _words = ss.shore_salvo(me, ss.mission)
    assert ok
    assert len(L.scars) > scars and events(L, "salvo")[-1]["ship"] == me.name
    for _ in range(40):
        me.main_ready = 0
        ss.shore_salvo(me, ss.mission)
    assert sum(beach.units[enemy].values()) <= before
    # the landing table runs on the war map while he is at sea
    waves = lambda: [e for e in events(L, "wave") if e.get("coarse")]
    until(g, lambda: len(waves()) >= 2, 1500, step=g.world_turn)
    assert sum(sum(e["landed"].values()) for e in waves()) > 0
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
    g, L = land()
    sup = g.support
    fires = sup.fires
    lane = L.lanes[len(L.lanes) // 2]
    tx, ty = LD.xy(g, L, lane["lat"], lane["d_top"] + 30)
    assert sup.launch_sortie(L.side, target=(tx, ty), quiet=True)
    ac = sup.aircraft[-1]
    q = next(q for q in fires.squadrons if q.id == ac.squadron)
    assert q.side == L.side and ac.at is AIRCRAFT[q.atype] and q.out >= 1
    planes, lost = q.planes, q.lost
    # the map's own anti-aircraft gun, under its path
    nat = g.side_nation(other_side(L.side))
    vid = next(k for k, v in VEHICLES.items() if v.vtype == "aagun" and nat in v.nations and v.aa)
    g.map.fill(tx - 4, ty - 4, tx + 5, ty + 5, "grass")       # (ground of the test's own for it to stand on)
    g.map.refresh()
    gun = Vehicle(vid, other_side(L.side), nat, tx, ty, 0)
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
    from fow.data.vehicles import AIRCRAFT
    from fow.fires import Squadron
    g, L = land("sicily43")                            # (the landing made by night and by surprise)
    assert L.plan["prep"] is None and L.ships
    fires = g.support.fires
    enemy = other_side(L.side)
    # one raiding squadron of theirs and fighters of ours over the fleet, whatever air the war map began with
    bomber = next(k for k, a in AIRCRAFT.items() if a.role == "bomber" and g.side_nation(enemy) in a.nations)
    fighter = next(k for k, a in AIRCRAFT.items() if a.role == "fighter" and g.side_nation(L.side) in a.nations)
    raid = Squadron(fires._id(), enemy, g.side_nation(enemy), bomber, L.sec, 9, "the raid")
    cover = Squadron(fires._id(), L.side, g.side_nation(L.side), fighter, L.sea, 12, "the cover")
    fires.squadrons = [raid, cover]
    g.is_night = lambda: False                         # (the landing is at night; the raids came at first light)
    with patch.object(g.rng, "random", return_value=0.0):
        assert LD.sortie_gate(g, enemy) is False
    assert raid.planes == 8 and events(L, "intercept")
    # no fighters up: it comes through, and some of it goes for the ships
    cover.planes = 0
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
    assert briefed(g)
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
    g, L = land()
    assert briefed(g)
    text = "\n".join(g.briefing)
    rows = [s for s in L.serials if s["at"] is not None]
    assert L.plan["name"] in text and LD._clock(g, L.h_turn) in text
    assert all(s["name"] in text for s in rows)
    mine = LD.player_serial(g, L)
    assert mine is not None and mine["units"].get("inf")
    marked = [line for line in g.briefing if line.rstrip().endswith("your wave")]
    assert len(marked) == 1 and mine["name"] in marked[0]
    # the fire plan: the ships by name, and when the party that can call them lands
    assert all(s.name.split(" (")[0] in text for s in L.ships if s.st["main"])
    assert LD._h(next(s for s in rows if s["sfcp"])["at"]) in text
    lane = LD.player_lane(g, L)
    assert lane["name"] in text
    p = g.player
    if p.has_tool("watch") is None:
        p.invent.slots["pack"] = Item("backpack")      # (room for it, however full the draw left his pouches)
        assert p.add_item(Item("watch")) is not None
    g.update_orders(force=True)
    nxt = next(s for s in L.serials if s["state"] in ("afloat", "forming") and s["at"] is not None)
    assert lane["name"] in g.player_orders and LD._clock(g, nxt["due"]) in g.player_orders
    while p.has_tool("watch") is not None:
        p.remove_item(p.has_tool("watch"))
    g.update_orders(force=True)
    assert lane["name"] in g.player_orders
    assert LD._clock(g, nxt["due"]) not in g.player_orders       # no watch, no clock


def test_the_defender_is_told_what_his_look_outs_can_see_and_never_the_table(monkeypatch):
    g, L = land("omaha44", "germany")
    assert briefed(g)
    text = "\n".join(g.briefing)
    assert all(LD._cls(s) in text for s in L.ships)    # what stands offshore, by its kind
    assert not any(s["name"] in text for s in L.serials) and LD._clock(g, L.h_turn) not in text
    clear_beach(g, L, monkeypatch)
    assert LD.orders_line(g, "Hold.") == "Hold."       # an empty sea: nothing to report
    s = wave(g, L, "lcvp", inf=2)
    said = len(g.messages)
    until(g, lambda: f"wave{s['n']}" in L.said, 120)
    cry = [m.text for m in list(g.messages)[said:]]
    assert any(L.lanes[s["lanes"][0]]["name"] in t for t in cry)     # the look-out names the beach they make for
    line = LD.orders_line(g, "Hold.")
    assert line.startswith("Hold.") and str(len(s["boats"])) in line[5:]


# ---------------------------------------------------------------- nothing else changes

def _state(g):
    return hashlib.sha1(repr(g.rng.getstate()).encode()).hexdigest()


@pytest.mark.parametrize("theatre,nation", [("bocage44", "usa"), ("guadalcanal42", "usa")])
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
    g, L = land()
    turns(g, 10)
    assert any(v.ai.get("lc") for v in L.boats)        # boats on the water, part way in
    g2 = pickle.loads(pickle.dumps(g))
    L2 = g2.landing
    assert [s["state"] for s in L2.serials] == [s["state"] for s in L.serials]
    assert [v.pos for v in L2.boats] == [v.pos for v in L.boats] and all(v in g2.vehicles for v in L2.boats)
    bat = next(b for b in g2.support.fires.batteries if b.kind == "naval")
    assert bat.ship in L2.ships and bat.ammo == bat.ship.ai["shells"]
    turns(g2, 10)
