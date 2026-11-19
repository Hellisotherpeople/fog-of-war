"""Orders and objectives, from the war deciding what a unit does to the player seeing it and acting on it.

Each test is a defect that was found by playing the real game headless with every turn's orders, arrow,
panel and objective owners logged, and is pinned here.

    python -m pytest -q tests/test_audit_orders.py
"""
from __future__ import annotations

import os
import sys
from unittest.mock import patch

import tcod

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_smoke import Game, FakeApp  # establishes isolated saves and dummy SDL drivers
from test_command_realism import scene, soldier, move
from test_company_plan import field, report, run

from fow import ai, commander, intelligence, intent, orders, plan
from fow.constants import SCREEN_W, SCREEN_H, VIEW_W, other_side
from fow.gamemap import Objective
from fow.play import PlayState


def section(order="attack"):
    """The player a private in a sergeant's section, sent to take the church thirty yards off."""
    g = scene()
    p = g.player
    p.rank = 1
    church = Objective("the church", 40, 30, radius=6)
    mill = Objective("the mill", 20, 45, radius=6)
    church.owner = mill.owner = other_side(p.side)
    g.map.objectives = [church, mill]
    g.map.__dict__.pop("objective_reports", None)
    g.attacker = p.side
    lead = soldier(g, 12, 12, role="rifleman", rank=4)
    sq = lead.squad
    g.squads = [sq]
    sq.members.append(p)
    p.squad, sq.player_led = sq, False
    sq.initial = 2
    sq.order = ai.Order(order, obj=0, radius=6, issued=g.turn - 100)
    sq.rep["intent"] = dict(mission="seize", target=church.pos, freedom="free", risk="normal", source="ai",
                            issued=g.turn - 100, strength=2, next=g.turn + 15, completed=False)
    return g, sq, lead, church, mill


def said(g):
    out = []
    real = g.msg

    def spy(text, *a, **k):
        out.append(text)
        return real(text, *a, **k)
    g.msg = spy
    return out


def panel(ps):
    con = tcod.console.Console(SCREEN_W, SCREEN_H, order="F")
    ps.render(con)
    return ["".join(chr(c) if c else " " for c in con.ch[VIEW_W:, y]).lstrip("│ ").rstrip() for y in range(SCREEN_H)]


# ------------------------------------------------------------------ the section's order, as a man is told it
def test_a_manoeuvre_is_not_a_new_order_and_nothing_is_a_marked_position():
    g, sq, lead, church, mill = section()
    squad = lambda: next(o for o in orders.book(g) if o["key"] == "squad")   # noqa: E731
    assert squad()["text"] == "Take the church." and orders.navigation(g) == (40, 30, "Take the church")
    g.update_orders(force=True)
    heard = said(g)
    # the sergeant works round a flank, goes back for ammunition, halts to reorganise: same task
    for kind, words in (("flank", "round their flank"), ("resupply", "draw ammunition first"),
                        ("suppress", "covering fire")):
        g.command.apply(g, sq, ai.Order(kind, target=(30, 20), radius=5, issued=g.turn))
        e = squad()
        assert e["text"] == f"Take the church. Now: {words}." and e["gist"] == "Take the church."
        assert e["issued"] == g.turn - 100                 # (and a wait "for orders" isn't broken by it)
        assert orders.navigation(g)[:2] == (30, 20)        # Enter and the arrow go where the section goes
        g.update_orders(force=True)
    sq.rep["intent"]["halted"] = True
    g.command.apply(g, sq, ai.Order("defend", target=(14, 14), radius=5, issued=g.turn))
    assert squad()["text"] == "Take the church. Now: hold here while the section reorganises."
    g.update_orders(force=True)
    assert not heard, heard                                # the whole order used to be read out at every step
    assert not any("marked position" in (o["text"] or "") for o in orders.book(g))
    # a new task is said, once, in his voice, with the way pointed out
    sq.rep["intent"] = dict(sq.rep["intent"], target=mill.pos, halted=False, issued=g.turn)
    g.command.apply(g, sq, ai.Order("attack", obj=1, radius=6, issued=g.turn))
    g.update_orders(force=True)
    g.update_orders(force=True)
    assert len(heard) == 1 and heard[0].startswith(f"{lead.rank_short} {lead.last_name}: 'Take the mill.")
    assert "yards" in heard[0]


def test_taken_ground_is_held_not_taken_again_in_the_orders():
    g, sq, lead, church, mill = section()
    church.owner = g.player.side
    g.on_objective_taken(0, g.player.side, other_side(g.player.side))
    assert next(o for o in orders.book(g) if o["key"] == "squad")["text"] == "Hold the church."
    assert orders.navigation(g)[2] == "Hold the church"


def test_enter_says_what_it_will_do_and_keeps_names():
    assert orders.instruction("Take bunker B-23") == "take bunker B-23"         # (was "take bunker b-23")
    assert orders.instruction("The nearest briefed target") == "move to the nearest briefed target"
    assert orders.instruction("Briefed mission target") == "move to the Briefed mission target".replace("B", "b", 1)
    assert orders.instruction("Round their flank") == "round their flank"
    g, sq, lead, church, mill = section()
    ps = PlayState(FakeApp(), g)
    assert ps.order_hint() == "Enter: take the church"
    g.command.apply(g, sq, ai.Order("flank", target=(30, 20), radius=5, issued=g.turn))
    assert ps.order_hint() == "Enter: round their flank"


def test_the_panel_gives_the_task_and_the_part_not_a_cut_off_plan():
    g = Game("bocage44", "germany", seed=3, setup={"scenario": "front", "battlefield": "standard"})
    ps = PlayState(FakeApp(), g)
    rows = panel(ps)
    i = rows.index("Orders")
    body = " ".join(rows[i + 1:i + 6])
    e = orders.governing(g)
    assert e["key"] == "squad" and len(e["text"]) < 5 * (SCREEN_W - VIEW_W - 3)
    assert e["text"] in body, (e["text"], body)            # all of it fits: nothing cut off mid-plan
    assert "ORDERS (" not in body and "the objective" not in e["text"] and "marked position" not in body
    assert all(len(r) <= SCREEN_W - VIEW_W for r in rows)


# ------------------------------------------------------------------ the company plan
def test_the_opening_plan_is_the_one_carried_out_and_has_platoons():
    g = Game("bocage44", "germany", seed=3, setup={"scenario": "front", "battlefield": "standard"})
    side = g.player.side
    here = plan.sector_key(g, g.player.x, g.player.y)
    p0 = g.plans[(side, here)]
    assert any(len(gr["ids"]) > 1 for gr in p0["groups"].values())      # platoons, not a part for every section
    before = orders.governing(g)["text"]
    PlayState(FakeApp(), g)                                # the moving window takes the field over
    assert orders.governing(g)["text"] == before          # (it used to read "...: the objective" here)
    for _ in range(25):
        g.player.moves = 0
        g.world_turn()
    p1 = g.plans[(side, here)]
    assert p1 is p0 and p1["made"] == p0["made"]            # not thrown away at the first commander's round
    assert plan._index(g).get(p1["main"]) is not None


def test_the_plan_remembers_ground_its_own_sections_reported():
    g, side, sqs, obs = field()
    p = run(g, side)
    key = p["key"]
    orchard = obs[0]
    orchard.owner = side
    orchard.__dict__["changed_turn"] = g.turn
    for a in sqs[0].members:
        move(g, a, (orchard.x + sqs[0].members.index(a), orchard.y))
    owners = {i: intelligence.objective_owner(g, side, i, []) for i in range(len(obs))}
    assert owners[0] is None                                # headquarters has had no word
    assert plan._held_map(g, side, key, sqs, owners)[plan.ob_key(orchard)] is True
    for a in sqs[0].members:                                # the section goes on to the next objective
        move(g, a, (50 + sqs[0].members.index(a), 52))
    assert plan._held_map(g, side, key, sqs, owners)[plan.ob_key(orchard)] is True     # (was None: "retake" it)
    owners[0] = other_side(side)                            # fresher news from headquarters wins
    assert plan._held_map(g, side, key, sqs, owners)[plan.ob_key(orchard)] is False


def test_a_report_is_not_inherited_from_the_landmark_that_had_this_index():
    g, side, sqs, obs = field()
    g.map.objective_reports = {side: {0: other_side(side)}, other_side(side): {}}   # another church's, once
    obs[0].owner = side
    obs[0].__dict__.pop("reported_owners", None)
    assert intelligence.objective_owner(g, side, 0, []) == side     # never changed hands: as briefed
    obs[1].owner = side
    obs[1].__dict__["changed_turn"] = g.turn
    obs[1].__dict__.pop("reported_owners", None)
    assert intelligence.objective_owner(g, side, 1, []) is None     # taken unseen: nobody's told us


def test_a_halted_section_is_not_sent_in_again_every_round():
    g, sq, lead, church, mill = section()
    it = sq.rep["intent"]
    it["strength"] = 10                                    # most of them gone
    it["next"] = 0
    intent.update(g, sq)
    assert it.get("halted") and sq.order.kind == "defend"
    intent.defaults(g, sq)                                 # the commander's round
    assert sq.rep["intent"] is it and it["halted"]         # (the halt used to be taken for a new task and wiped)


def test_the_sides_task_does_not_go_on_ordering_a_squad_the_player_leads():
    g, sq, lead, church, mill = section()
    p = g.player
    p.rank = 5
    sq.leader, sq.player_led = p, True
    sq.order = ai.Order("follow", issued=g.turn, src="player")
    sq.rep["intent"]["strength"] = 10
    sq.rep["intent"]["next"] = 0
    intent.update(g, sq)
    assert sq.order.kind == "follow" and sq.order.src == "player" and "intent" not in sq.rep


def test_a_commander_is_given_the_scheme_first_and_a_named_point():
    g, side, sqs, obs = field()
    p0 = g.player
    sq = sqs[0]
    sq.members.append(p0)
    p0.squad, sq.leader, sq.player_led = sq, p0, True
    p0.x, p0.y = sq.members[0].x, sq.members[0].y + 1
    sq.order = ai.Order("hold", target=p0.pos)
    run(g, side)
    text, pt = plan.for_player(g)
    assert text.startswith("Your section: ") and len(pt) == 3 and pt[2].startswith(("Take ", "Hold ", "Wait "))
    e = next(o for o in orders.book(g) if o["key"] == "command")
    assert e["detail"] and "attack goes in" in e["detail"]          # the whole plan is in the book (T)
    nav = orders.navigation(g)
    assert nav[2] == pt[2] and orders.place_at(g, nav[:2], 0) is not None or pt[2].startswith("Wait")


# ------------------------------------------------------------------ objectives: who knows what
def test_news_of_ground_is_for_the_men_whose_fight_it_is():
    from test_audit_world import world
    g, land = world()
    p = g.player
    for tool in ("radio", "handradio"):
        for it in [i for i in p.inv if i.t.tool == tool]:
            p.remove_item(it)
    g.command.billet = None
    here = plan.sector_key(g, p.x, p.y)
    far = max((o for o in g.map.objectives if plan.ob_sector(g, o) != here and not g.map.visible[o.x, o.y]),
              key=lambda o: abs(o.x - p.x) + abs(o.y - p.y))
    near = next(o for o in g.map.objectives if plan.ob_sector(g, o) == here)
    heard = said(g)
    i = g.map.objectives.index(far)
    far.owner = p.side
    g.on_objective_taken(i, p.side, other_side(p.side))
    assert not [t for t in heard if "is ours" in t or "taken" in t], heard     # another sector's church
    i = g.map.objectives.index(near)
    near.owner = other_side(p.side)
    g.on_objective_taken(i, other_side(p.side), p.side)
    assert f"We've lost {near.name}!" in heard
    assert orders.believed_owner(g, near) == other_side(p.side)


def test_one_letter_for_each_objective_on_every_sheet():
    from test_audit_world import world
    from fow.entities import Item
    from fow.mapui import MapState
    g, land = world()
    p = g.player
    if p.has_tool("map") is None:
        p.add_item(Item("map"))
    leg = orders.legend(g)
    assert len(leg) == len(g.map.objectives) > 8
    letters = [e["letter"] for e in leg if e["letter"] != "+"]
    assert len(set(letters)) == len(letters) == min(26, len(leg))           # (were A to H, over and over)
    assert [e["here"] for e in leg] == sorted((e["here"] for e in leg), reverse=True)   # your sector first
    ms = MapState(FakeApp(), g, None)
    assert [(a, o) for a, o, _w, _m in ms._objectives()] == [(e["letter"], e["ob"]) for e in leg]
    # who holds it is what the player's side knows, not the truth
    ob = next(e["ob"] for e in leg if not e["here"] and not g.map.visible[e["ob"].x, e["ob"].y])
    g.turn = 500
    ob.__dict__["reported_owners"] = {p.side: other_side(p.side)}
    ob.owner = p.side                                       # taken out of sight, unreported
    g.__dict__.pop("_legend", None)
    assert next(e for e in orders.legend(g) if e["ob"] is ob)["held"] == "theirs"
    from fow.cmdui import proposals
    rows = [r for r in proposals(g, "move", [p.squad], p.pos) if r[1] == (ob.x, ob.y)]
    assert not rows or "(ours)" not in rows[0][0]


def test_standing_on_an_objective_says_what_is_happening_to_it():
    g, sq, lead, church, mill = section()
    p = g.player
    assert orders.ground_line(g) is None
    move(g, p, (40, 31))
    assert orders.ground_line(g) == "The church: theirs."
    commander.update_objectives(g, 5)
    assert orders.ground_line(g).startswith("The church: clear of them. Ours in ")
    enemy = soldier(g, 41, 30, nation="germany", role="rifleman")
    commander.update_objectives(g, 5)
    assert church.contested and orders.ground_line(g) == "The church: fought over - they're still in here."
    g.actors.remove(enemy)
    g.soldier_at.pop(enemy.pos, None)
    g._arr_turn = -1
    for _ in range(5):
        commander.update_objectives(g, 5)
    assert church.owner == p.side and orders.ground_line(g) == "The church: ours."


# ------------------------------------------------------------------ a superior's errands
def test_no_recall_for_a_man_who_is_where_the_section_was_sent():
    g, sq, lead, church, mill = section()
    p = g.player
    d = g.duty
    move(g, p, (36, 28))                                   # on the objective; the sergeant is still back there
    assert d._on_the_job(g, sq, lead)
    move(g, p, (4, 52))                                    # off on his own, further from it than the sergeant
    assert not d._on_the_job(g, sq, lead)


def test_a_dead_mans_order_lapses_without_a_strike():
    g, sq, lead, church, mill = section()
    d = g.duty
    d.give(g, "come", lead, lead.id)
    t = d._tasks()[0]
    lead.body.dead = True
    g.turn = t["deadline"] + 500
    strikes, failed = d.strikes, d.failed
    heard = said(g)
    d._check_task(g, t)
    assert not d._tasks() and (d.strikes, d.failed) == (strikes, failed)
    assert not any("He'll remember" in x for x in heard)   # (it was "You didn't do what Sgt. X told you")


def test_a_prisoners_errands_lapse_and_a_crewman_is_not_on_the_clock():
    g, sq, lead, church, mill = section()
    p = g.player
    d = g.duty
    d.give(g, "come", lead, lead.id)
    t = d._tasks()[0]
    move(g, p, (10, 40))

    class Seat:                                            # at his post in a vehicle
        passengers = ()
        x, y = 10, 40
        player_crewed, player_station, ai, id = False, None, {}, -1
    with patch.object(g, "seen_enemies", return_value=[]):
        p.vehicle = Seat()
        g.turn = t["deadline"] + 50
        d._check_task(g, t)
        p.vehicle = None
    assert d._tasks() == [t] and t["compliance"] == "at your post in the vehicle" and t["deadline"] > g.turn
    p.state = "captured"
    d.update(g)
    assert not d._tasks()


# ------------------------------------------------------------------ the briefing and the section agree
def test_in_the_ranks_the_missions_arrow_goes_where_the_section_goes():
    g = Game("stalingrad42", "ussr", role="rifleman", seed=7,
             setup={"scenario": "assault", "battlefield": "standard"})
    PlayState(FakeApp(), g)
    p = g.player
    sq = p.squad
    assert not sq.player_led and g.mission["kind"] == "take"
    e = orders.governing(g)
    assert e["key"] == "mission"
    w = orders.squad_words(g, sq)
    assert orders.navigation(g) == w["point"]              # (was the nearest enemy objective, alone)
    squad = next(o for o in orders.book(g) if o["key"] == "squad")
    assert squad["status"] == "Supporting"                 # (was "Deferred: cannot redirect you")


def test_the_target_list_takes_its_next_objective_from_your_orders():
    from fow.cmdui import proposals
    g, side, sqs, obs = field()
    p0 = g.player
    sq = sqs[0]
    sq.members.append(p0)
    p0.squad, sq.leader, sq.player_led = sq, p0, True
    p0.x, p0.y = sq.members[0].x, sq.members[0].y + 1
    sq.order = ai.Order("follow", issued=g.turn, src="player")
    for ob in obs:
        report(g, side, ob, other_side(side))
    run(g, side)
    named = orders.ordered_objective(g)                    # (in reserve: the one the company is going for)
    first = proposals(g, "attack", [sq], p0.pos)[0]
    assert named is not None and first[1] == named.pos and "the next objective" in first[0]
    assert named is not min(obs, key=lambda o: abs(o.x - p0.x) + abs(o.y - p0.y))    # (was: the nearest)


def test_a_shouted_errand_is_not_read_out_again_as_new_orders():
    g, sq, lead, church, mill = section()
    g.update_orders(force=True)
    heard = said(g)
    g.duty.give(g, "come", lead, lead.id)                  # (gives it, shouts it, and refreshes the orders)
    assert sum("Get back here" in x for x in heard) == 1, heard


def test_the_briefing_gives_the_order_and_the_plan():
    g = Game("bocage44", "usa", seed=5, setup={"scenario": "front", "battlefield": "standard"})
    mine = [ln for ln in g.briefing if ln.startswith("Your orders. ")]
    assert len(mine) == 1 and len(mine[0]) > 20 and "ORDERS (" not in mine[0]
    gov = orders.governing(g)
    assert (gov.get("gist") or gov["text"]).split(".")[0] in mine[0]
    g = Game("bocage44", "usa", seed=5, setup={"scenario": "raid", "battlefield": "standard"})
    assert any(ln == "Your orders. " + g.mission["text"] for ln in g.briefing)


def test_a_commanders_orders_are_his_units_plan_wherever_he_stands():
    from test_audit_world import stride
    from fow.streaming import ensure
    g = Game("bocage44", "usa", role="company_commander", seed=9,
             setup=dict(battlefield="standard", scenario="front"))
    land = ensure(g)
    before = orders.governing(g)
    assert before["key"] == "command" and before["point"] is not None
    where = land.world_pos(*before["point"][:2])
    stride(g, land, 90, 60)                                # he walks his line into the next sector
    after = orders.governing(g)
    assert after["gist"] == before["gist"]                 # (was: take whatever is nearest to where he stands)
    assert land.world_pos(*after["point"][:2]) == where    # and the same ground, after the window moved


def test_an_objective_taken_round_a_flank_still_counts_for_the_section():
    g, sq, lead, church, mill = section()
    g.command.apply(g, sq, ai.Order("flank", target=(30, 20), radius=5, issued=g.turn))   # (no objective index)
    n = g.stats["objectives"]
    church.owner = g.player.side
    g.on_objective_taken(0, g.player.side, other_side(g.player.side))
    assert g.stats["objectives"] == n + 1                  # (was not counted: the order named a spot)


def test_the_record_says_what_was_asked_and_how_it_came_out():
    from fow import reportcard, scenarios, mission_evidence
    g = Game("bocage44", "usa", seed=5, setup={"scenario": "raid", "battlefield": "standard"})
    asked = g.mission["text"]
    scenarios.update(g)
    g.mission["stage"], g.mission["text"] = "exfil", "It's done. Get out - north, back toward our lines."
    rows = [t for t, _tone in reportcard.lines(g)]
    assert f"Asked to: Commando raid. {asked}" in rows     # (was "Asked to: raid. It's done. Get out...")
    assert any(r.startswith("Outcome: not finished. It stood at: It's done.") for r in rows)
    mission_evidence.complete(g, g.mission, "You reach the rally post and report the destruction of the raid's target.")
    rows = [t for t, _tone in reportcard.lines(g)]
    assert "Outcome: You reach the rally post and report the destruction of the raid's target." in rows
