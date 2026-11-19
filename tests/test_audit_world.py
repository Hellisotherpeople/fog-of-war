"""The world beyond the section: the moving window, the war map, the rear, missions and staff numbers.

Each test is a defect that was found by running the real game headless and is pinned here.

    python -m pytest -q tests/test_audit_world.py
"""
from __future__ import annotations

import math
import os
import random
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_smoke import Game  # establishes isolated saves and dummy SDL drivers

from fow import tiles as T
from fow.streaming import ensure


def world(theatre="bocage44", nation="usa", scenario="front", seed=9, **setup):
    g = Game(theatre, nation, seed=seed, setup=dict(battlefield="standard", scenario=scenario, **setup))
    return g, ensure(g)


def stride(g, land, dx, dy=0):
    """The player some way off, and the window rebuilt round him."""
    g.remove_from_map(g.player)
    g.player.x += dx
    g.player.y += dy
    land.refresh(g, force=True)


def inside_circle(g, land, e):
    return math.dist(e.pos, g.player.pos) <= land.radius


class Screen:
    """As much of the play state as a menu needs."""

    def __init__(self, game):
        self.game = game
        self.popup = self.choose = None
        self.acted = 0

    def _screen_anchor(self):
        return (10, 10)

    def open_popup(self, popup, choose, cancel=None):
        self.popup, self.choose = popup, choose

    def act(self, cost):
        self.acted += cost


# ------------------------------------------------------------------ missions and scenarios
def test_a_man_alone_behind_the_lines_is_still_a_squad():
    for theatre, nation, scenario in (("hurtgen44", "usa", "evader"), ("omaha44", "usa", "agent")):
        g = Game(theatre, nation, seed=3, setup=dict(battlefield="standard", scenario=scenario))
        p = g.player
        assert p.squad is not None and p in p.squad.members
        assert not p.squad.gone, scenario
        assert not any(sq.gone and (sq.members or sq.vehicles) for sq in g.squads)


def test_ambush_convoy_drives_through_the_simulated_circle():
    from fow import scenarios
    g, land = world(scenario="ambush", seed=1)
    ms = g.mission
    assert ms["kind"] == "partisans"
    scenarios._spawn_convoy(g, ms)
    column = [v for v in g.vehicles if v.id in ms["convoy"]]
    assert column
    for v in column:
        # on the buffer's edge it stood frozen outside the circle, and the ambush never had a target
        assert inside_circle(g, land, v)
        assert v.squad.__dict__.get("convoy")          # (the side commander leaves a column on its road)
        assert v.squad.order.kind == "move" and inside_circle(g, land, type("P", (), {"pos": v.squad.order.target}))
    land.refresh(g, force=True)
    assert all(v in g.vehicles for v in column)


def test_night_actions_start_at_night_with_no_time_served():
    from fow import reportcard
    g = Game("bocage44", "usa", seed=5, setup=dict(battlefield="standard", scenario="raid"))
    assert g.is_night()
    assert g.clock == 0
    assert reportcard.lines(g)[2][0] == "Time on the ground: 0h 00m"


def test_partial_pack_mission_does_not_break_the_draw():
    from fow import packs, scenarios
    from fow.data.theatres import THEATRES
    try:
        packs.apply({"missions": {"audit_partial": {"name": "Partial"}}}, "audit")
        rec = scenarios.SCENARIOS["audit_partial"]
        assert rec["w"] == 0 and rec["role"] is None and rec["desc"] == ""
        assert scenarios.pick(random.Random(1), THEATRES["bocage44"], "allies") in scenarios.SCENARIOS
    finally:
        scenarios.SCENARIOS.pop("audit_partial", None)


# ------------------------------------------------------------------ what comes onto the map
def test_raiders_come_on_inside_the_circle_and_are_sent_home_after_a_boundary():
    from fow import threat
    g, land = world(seed=4)
    p = g.player
    before = {sq.id for sq in g.squads}
    threat.fire(g, "raid", p.side, "axis" if p.side == "allies" else "allies", "N", None)
    new = [sq for sq in g.squads if sq.id not in before]
    assert len(new) == 1 and new[0].members
    assert all(inside_circle(g, land, a) for a in new[0].members)
    land.refresh(g, force=True)
    assert new[0] in g.squads
    state = threat._state(g)
    assert state["retire"]
    state["sector"] = (99, 99)                      # as if the player had walked over a boundary
    assert threat._state(g)["retire"] == state["retire"]


def test_detector_squad_is_listed_once():
    from fow import agents
    g, land = world("kursk43", "germany", "agent", seed=2)
    agents._send_detector(g, g.player.pos)
    hunt = g.agent["hunt"]
    assert hunt is not None
    assert sum(1 for sq in g.squads if sq.id == hunt["squad"]) == 1
    sq = next(sq for sq in g.squads if sq.id == hunt["squad"])
    assert all(inside_circle(g, land, a) for a in sq.members)


def test_landing_wave_keeps_the_armour_it_puts_off():
    g, land = world("omaha44", "usa", seed=2)
    here = (g.sector.x, g.sector.y)
    land.reserves.setdefault(here, []).append(dict(side="allies", units=Counter({"inf": 1, "tank": 2}),
                                                    edge=g.home_edge("allies") or "N", turn=g.turn, landing=True))

    def armour():
        waiting = sum(w["units"].get("tank", 0) + w["units"].get("td", 0)
                      for ws in land.reserves.values() for w in ws if w["side"] == "allies")
        landed = sum(1 for v in land.vehicles.values() if v.side == "allies" and v.vt.vtype in ("tank", "td", "spg"))
        return waiting + landed

    before = armour()
    land.tick_waves(g)
    assert armour() >= before


# ------------------------------------------------------------------ the staff's numbers
def test_staff_strength_reserve_and_commit_agree_with_the_ground():
    from fow import intelligence
    from fow.operations import live_strength
    g, land = world(rank=16)
    st, side, p = g.strategic, g.player.side, g.player
    here = (g.sector.x, g.sector.y)
    ops = g.ops
    ops.organise(g)
    # 'counted, not estimated' means this sector's men, not everyone the window holds
    men = sum(1 for a in g.actors if a.side == side and a.alive and a.state == "ok"
              and land.sector_at(g, a.x, a.y) is g.sector)
    crews = sum(v.crew for v in g.vehicles if v.side == side and not v.dead and land.sector_at(g, v.x, v.y) is g.sector)
    from fow.operations import strength
    coming = sum(strength(w["units"], g.side_nation(side))["men"] for w in land.reserves.get(here, ())
                 if w["side"] == side)
    assert live_strength(g, side)["men"] == men + crews + coming
    assert men < sum(1 for a in g.actors if a.side == side and a.alive and a.state == "ok")

    did = next(d for d, rec in ops.divs.items()
               if any(k in st.materialized and k != here for k in rec["sectors"]))
    loaded = [k for k in ops.divs[did]["sectors"] if k in st.materialized]
    on_ground = {k: Counter(land.sector_units(g)[k][side]) for k in loaded}
    counters = {k: Counter(st.at(*k).units[side]) for k in loaded}
    orig = intelligence.headquarters
    intelligence.headquarters = lambda game, actor=None: {"x": 0, "y": 0}
    try:
        ops.order(g, did, "reserve")
        # men who are people on the loaded ground are not also sent to the reserve as counters
        assert {k: Counter(st.at(*k).units[side]) for k in loaded} == counters
        assert {k: Counter(land.sector_units(g)[k][side]) for k in loaded} == on_ground

        target = next(k for k in loaded if k != here)
        ops.reserve = Counter({"inf": 3, "tank": 1})
        intelligence.merge_map(p, {target: intelligence._snapshot(st, st.at(*target), side, g.turn)})
        ops.commit(g, target, 1.0)
        due = ops.arriving[0][0]
        st.ticks = due
        ops.after_tick(g)
    finally:
        intelligence.headquarters = orig
    assert not ops.arriving
    assert any(w["side"] == side and w["units"] == Counter({"inf": 3, "tank": 1})
               for w in land.reserves.get(target, ()))          # they march in; they are not overwritten


def test_armour_directive_reaches_your_sector_and_an_empty_relief_list_opens():
    from fow import politics
    g, land = world(rank=18)
    assert g.__dict__.get("politics") is not None
    side, here = g.player.side, (g.sector.x, g.sector.y)
    ps = Screen(g)
    g.politics["credit"] = 100
    waiting = sum(w["units"].get("tank", 0) for w in land.reserves.get(here, ()) if w["side"] == side)
    politics._pick(ps, "armour")
    assert g.politics["credit"] == 70
    assert sum(w["units"].get("tank", 0) for w in land.reserves.get(here, ()) if w["side"] == side) == waiting + 1
    g.command.roots = {}
    politics.relieve(ps)                              # (the one-line list used to be a malformed option)
    assert ps.popup is not None and len(ps.popup.options) == 1


def test_mortar_platoon_outside_the_circle_is_not_written_off():
    for seed in range(1, 6):
        g, land = world("stalingrad42", "ussr", seed=seed)
        f = g.support.fires
        here = (g.sector.x, g.sector.y)
        b = next((b for b in f.batteries if b.kind == "mortar" and b.sec == here and not b.lost
                  and any(q.id == b.squad_id for q in g.squads)), None)
        if b is not None:
            break
    assert b is not None
    sq = next(q for q in g.squads if q.id == b.squad_id)
    assert any(a.active for a in sq.members)
    # as the window leaves them: off the active lists, still in the world
    g.squads.remove(sq)
    for a in sq.members:
        a._stream_dormant = True
    f.strategic_tick(g)
    assert not b.lost
    assert not any("overrun" in n and b.name in n for n in g.strategic.news)


# ------------------------------------------------------------------ positions that must move with the window
def test_staff_packet_positions_shift_once_however_many_officers_hold_them():
    from fow import dispatches
    from fow.brain import Contact
    g, land = world()
    p = g.player
    near = lambda a: math.dist(a.pos, p.pos)
    officers = sorted((a for a in g.actors if a.side == p.side and dispatches.recipient(a) and a is not p),
                      key=near)[:4]
    assert len(officers) >= 2
    foe = min((a for a in g.actors if a.side != p.side and a.alive), key=near)
    g.brains[p.side].contacts[foe.id] = Contact(foe.id, foe.x, foe.y, g.turn, "inf")
    orig = dispatches.channel
    dispatches.channel = lambda game, a: "personal radio"
    try:
        for a in officers:
            a.ai.pop("staff_pending", None)
            a.ai.pop("staff_contacts", None)
            a.ai["staff_next"] = 0
        dispatches.tick(g)
    finally:
        dispatches.channel = orig
    held = [a for a in officers if a.ai.get("staff_pending")]
    assert len(held) >= 2
    stride(g, land, 30)
    held = [a for a in held if a in g.actors]        # (a man the window has left keeps world coordinates)
    assert len(held) >= 2 and foe in g.actors
    for a in held:
        r = a.ai["staff_pending"]["data"]["contacts"][foe.id]
        assert (r["x"], r["y"]) == foe.pos


def test_captured_papers_mark_positions_on_the_map_as_it_lies_now():
    from fow.intelligence import paper_positions
    g, land = world()
    p = g.player
    men = {a.id: a for a in g.actors}

    def worst():
        errors = [math.dist((x, y), men[i].pos)
                  for a in g.actors if a.side != p.side
                  for it in a.inv if (it.data or {}).get("positions")
                  for i, x, y in paper_positions(g, it.data) if i in men and men[i] in g.actors]
        assert errors
        return max(errors)

    assert worst() == 0                 # nobody has moved yet: the pencil marks are where the men stand
    stride(g, land, 40)
    assert worst() == 0


def test_camp_wire_and_its_people_move_with_the_window():
    g = Game("bocage44", "usa", seed=4, setup=dict(battlefield="standard", scenario="pow_guard"))
    land = ensure(g)

    def inside(a):
        x0, y0, w, h = g.camp["rect"]
        return x0 <= a.x <= x0 + w and y0 <= a.y <= y0 + h

    prisoners = [a for a in g.actors if a.ai.get("camp_prisoner")]
    assert prisoners and all(inside(a) for a in prisoners)
    x0, y0, _w, _h = g.camp["rect"]
    assert g.map.t[x0, y0] == T.ID["wire"]
    guard = next(a for a in g.actors if a.ai.get("camp_guard"))
    guard.ai["camp_post"] = (guard.x, guard.y)
    stride(g, land, 30)
    x1, y1, _w, _h = g.camp["rect"]
    assert (x1, y1) == (x0 - 30, y0)
    assert g.map.t[x1, y1] == T.ID["wire"]
    assert guard.ai["camp_post"] == guard.pos
    assert all(inside(a) for a in prisoners if a in g.actors)


def test_a_post_photographed_once_stays_one_frame_after_the_window_moves():
    from fow import agents
    from fow.entities import Item
    g, land = world()
    p = g.player
    enemy = "axis" if p.side == "allies" else "allies"
    camera = Item("minox")                            # (in his hand: his pouches may be full)
    p.has_tool = lambda tool: camera if tool == "camera" else None
    ms = g.mission = dict(kind="agent", task="photograph", stage="photo", need=3, shot=[])
    ps = Screen(g)

    def post():
        g.map.gen_positions.append(dict(kind="depot", side=enemy, x=p.x, y=p.y, rect=(p.x - 1, p.y - 1, 3, 3)))
        g.map.visible[p.x, p.y] = True

    post()
    agents.photograph(ps)
    assert len(ms["shot"]) == 1
    world_spot = land.world_pos(*p.pos)
    stride(g, land, 30)
    g.player.x, g.player.y = world_spot[0] - land.origin[0], world_spot[1] - land.origin[1]
    post()                                           # the same building, where the new window puts it
    agents.photograph(ps)
    assert len(ms["shot"]) == 1


# ------------------------------------------------------------------ the rear
def test_rear_roads_keep_their_books_across_a_sector_boundary():
    from fow import rear
    g, land = world(seed=3)
    p, st = g.player, g.strategic
    state = rear._state(g)
    state["posts"] = True
    state["convoys"][777] = dict(side=p.side)
    first = state["sector"]
    state_id = id(state)
    g.sector = st.at(first[0] + 1, first[1], create=True)
    moved = rear._state(g)
    assert id(moved) == state_id and 777 in moved["convoys"] and not moved["posts"]
    g.sector = st.at(*first)
    assert rear._state(g)["posts"]                    # no second set of posts on the way back

    # a convoy starts and ends inside the simulated circle, and is counted in when it gets there
    for edge in "NSEW":
        x, y = rear._road_point(g, edge)
        assert math.dist((x, y), p.pos) <= land.radius
    out = rear._road_point(g, "S")
    info = dict(to="S", out=land.world_pos(*out))
    assert rear._gap(g, info, out[0], out[1] - 3) == 3
    stride(g, land, 30)
    assert rear._gap(g, info, out[0] - 30, out[1] - 3) == 3


def test_blown_depot_is_remembered_by_its_place_in_the_world():
    from fow import rear
    g, land = world(seed=3)
    p, m = g.player, g.map
    side = p.side
    key = (g.sector.x, g.sector.y)
    x0, y0 = p.x + 6, p.y + 6
    ground = int(m.t[p.x, p.y])
    m.t[x0:x0 + 4, y0:y0 + 4] = T.ID["ammo_stack"]
    m.gen_positions.append(dict(kind="depot", side=side, x=x0 + 2, y=y0 + 2, rect=(x0, y0, 4, 4),
                                _world_sector=key))
    g.turn = 300
    rear._depots(g)
    assert not m.gen_positions[-1].get("destroyed")
    stride(g, land, 30)                              # the raider runs for it before the charges go
    m = g.map
    rec = next(r for r in m.gen_positions if r.get("kind") == "depot" and r["rect"][:2] == (x0 - 30, y0))
    m.t[x0 - 30:x0 - 26, y0:y0 + 4] = ground
    rear._depots(g)
    assert rec.get("destroyed")
    assert g.strategic.cut_of(side, g.strategic.at(*key)) > 0


def test_replacements_for_ground_left_behind_come_from_their_own_rear():
    from fow.strategic import OPP
    g, land = world(seed=3)
    st = g.strategic
    defender = "axis" if g.theatre["attacker"] == "allies" else "allies"
    key = next(k for k in sorted(st.materialized) if k != (g.sector.x, g.sector.y) and st.at(*k).playable)
    st.materialized.discard(key)                     # as when the player has walked away from it
    try:
        for side in (defender, g.theatre["attacker"]):
            st.at(*key).units[side] = Counter(land.sector_units(g)[key][side]) + Counter({"inf": 2})
        before = len(land.reserves.get(key, ()))
        land.reconcile(g)
        new = {w["side"]: w["edge"] for w in land.reserves[key][before:]}
    finally:
        st.materialized.add(key)
    assert new[g.theatre["attacker"]] == g.theatre["attacker_from"]
    assert new[defender] == OPP[g.theatre["attacker_from"]]


def test_an_assault_from_loaded_ground_does_not_march_in_a_copy_of_the_men_next_door():
    from fow import threat
    g, land = world(seed=4)
    st, p = g.strategic, g.player
    enemy = "axis" if p.side == "allies" else "allies"
    edge, nb = threat._enemy_edge(g, enemy)
    assert nb is not None and st.tactical(nb)
    before = Counter(nb.units[enemy])
    threat.fire(g, "assault", p.side, enemy, edge, nb)
    assert Counter(nb.units[enemy]) == before
    wave = [w for w in land.reserves[(g.sector.x, g.sector.y)] if w["side"] == enemy][-1]
    assert 0 < sum(wave["units"].values()) <= 9            # the small force from their rear, as for a weak neighbour


def test_replacements_who_drive_off_the_road_arrive_next_door():
    from fow import rear
    g, land = world(seed=3)
    p, st = g.player, g.strategic
    side = p.side
    here = (g.sector.x, g.sector.y)
    dest = next(n for n in st.neighbors(g.sector) if n.playable)
    e = st.neighbor_dir(g.sector, dest)
    dest.control = side
    assert st.tactical(dest)
    from fow.spawn import make_squad
    sq = make_squad(g, side, p.nation, "rifle", p.x + 3, p.y + 3, name="replacements")
    info = dict(kind="march", side=side, to=e, sq=sq.id, start=g.turn, n=len(sq.members), lost=0, **{"from": here})
    xs, ys = [a.x for a in sq.members], [a.y for a in sq.members]
    end = {"N": (xs[0], max(ys)), "S": (xs[0], min(ys)), "W": (max(xs), ys[0]), "E": (min(xs), ys[0])}[e]
    info["out"] = land.world_pos(*end)                        # every man of them is at the end of the road
    sq.__dict__["convoy"] = info
    rear._state(g)["convoys"][sq.id] = info
    before = len(land.reserves.get((dest.x, dest.y), ()))
    rear._arrivals(g)
    assert sq.gone and not sq.members
    new = land.reserves[(dest.x, dest.y)][before:]
    assert [(w["side"], dict(w["units"])) for w in new] == [(side, {"inf": 1})]


def test_take_then_hold_is_entered_once_and_runs_out():
    from fow import scenarios
    g, land = world(scenario="assault", seed=2)
    ms, p = g.mission, g.player
    assert ms["kind"] == "take"
    ms["arc"] = "hold_then"
    for o in scenarios.mission_objectives(g):
        o.owner = p.side
    scenarios.update(g)
    assert ms["stage"] == "hold"
    until = ms["until"]
    said = len(g.messages)
    g.turn += 60
    scenarios.update(g)
    assert ms["stage"] == "hold" and ms["until"] == until       # not begun again at every look
    assert not any("Take a breather" in m.text for m in list(g.messages)[said:])
    lost = scenarios.mission_objectives(g)[0]
    lost.owner = "axis" if p.side == "allies" else "allies"
    scenarios.update(g)
    assert ms["stage"] == "take"
    lost.owner = p.side
    scenarios.update(g)
    assert ms["stage"] == "hold"
    g.turn = ms["until"] + 1
    scenarios.update(g)
    assert ms["stage"] == "done"


def test_tank_hunt_and_counter_attack_are_not_won_by_standing_on_our_own_ground():
    from fow import scenarios
    g, land = world(scenario="tank_hunt", seed=2)
    ms, p = g.mission, g.player
    if ms["stage"] != "failed":                       # (an army with no armour here calls the hunt off)
        assert ms["armour_targets"]
        assert all(o.owner == p.side for o in scenarios.mission_objectives(g))
        scenarios.update(g)
        assert ms["stage"] == "take"
        for vid in ms["armour_targets"]:
            land.vehicles[vid].dead = True
        scenarios.update(g)
        assert ms["stage"] == "done" and "armour" in ms["outcome"]

    g, land = world("uranus42", "ussr", "counterattack", seed=3)
    ms, p = g.mission, g.player
    for o in scenarios.mission_objectives(g):
        o.owner = p.side
    scenarios.update(g)
    assert ms["stage"] == "hold" and ms["until"] - g.turn >= 1200      # through their last wave
    g.turn = ms["until"] + 1
    scenarios.update(g)
    assert ms["stage"] == "done"


def test_the_counter_attack_after_a_hold_runs_its_time():
    from fow import scenarios
    g, land = world(scenario="defence", seed=2)
    ms, p = g.mission, g.player
    assert ms["kind"] == "hold"
    ms["arc"] = "hold_then"
    objs = scenarios.mission_objectives(g)
    for o in objs:
        o.owner = p.side
    g.remove_from_map(p)
    p.x, p.y = objs[0].x, objs[0].y                   # on the assigned ground
    ms.update(held_seconds=ms["hold_required"], was_holding=True, hold_checked=g.turn)
    scenarios.update(g)
    assert ms["stage"] == "counter"
    g.turn += 5
    scenarios.update(g)
    assert ms["stage"] == "counter"                   # (it was signed off at the very next look)
    g.turn = ms["until"] + 1
    scenarios.update(g)
    assert ms["stage"] == "done"
