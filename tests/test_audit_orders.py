"""Orders and objectives, from the war deciding what a unit does to the player seeing it and acting on it.

Each test is a defect that was found by playing the real game headless with every turn's orders, arrow,
panel and objective owners logged, and is pinned here.  (The plan itself is test_company_plan.py; whose
order governs, and the arrow and Enter under a briefing, are test_orders_time_awards.py.)
"""
from __future__ import annotations

from unittest.mock import patch

import tcod

from scene import FakeApp, Game, command_field, enemy, join, man, move, objective, play, turns
from test_company_plan import field, leading, report, run
from test_orders_time_awards import briefed, depot

from fow import ai, commander, intelligence, intent, orders, plan
from fow.constants import SCREEN_W, SCREEN_H, VIEW_W, other_side


def ranks(order="attack"):
    """The player a private in a sergeant's section, sent to take the church thirty yards off; the mill,
    nearer him, is theirs as well."""
    g = command_field()
    p = g.player
    p.rank = 1
    them = other_side(p.side)
    church, mill = objective(g, 40, 30, "the church", owner=them), objective(g, 20, 45, "the mill", owner=them)
    g.attacker = p.side
    lead = man(g, 12, 12, rank=4)
    sq = join(g, p, lead.squad)
    sq.order = ai.Order(order, obj=0, radius=6, issued=g.turn - 100)
    sq.rep["intent"] = dict(mission="seize", target=church.pos, freedom="free", risk="normal", source="ai",
                            issued=g.turn - 100, strength=2, next=g.turn + 15, completed=False)
    return g, sq, lead, church, mill


def window(role="rifleman", **setup):
    """A real battle on the moving world, the only ground with more than one sector on it; (game, landscape)."""
    from fow.streaming import ensure
    g = Game("bocage44", "usa", role, seed=9, setup=dict(dict(battlefield="standard", scenario="front"), **setup))
    return g, ensure(g)


def places(g, land):
    """Two named places of the test's own on that ground: where the player stands, and the furthest spot
    of another sector's ground that he can't see; (near, far)."""
    p, m = g.player, g.map
    here = plan.sector_key(g, p.x, p.y)
    spots = [(x, y) for x in range(8, m.w - 8, 8) for y in range(8, m.h - 8, 8)
             if plan.sector_key(g, x, y) != here and not m.visible[x, y]]
    assert spots, "the window holds no ground but the player's own sector"
    far = max(spots, key=lambda q: abs(q[0] - p.x) + abs(q[1] - p.y))
    out = []
    for name, (x, y) in (("the crossroads", p.pos), ("the far mill", far)):
        ob = objective(g, x, y, name)
        ob.__dict__["_world_pos"] = tuple(land.world_pos(x, y))
        out.append(ob)
    g.__dict__.pop("_legend", None)
    return out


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


def squad_entry(g):
    return next(o for o in orders.book(g) if o["key"] == "squad")


# ------------------------------------------------------------------ the section's order, as a man is told it
def test_a_manoeuvre_is_not_a_new_order_and_nothing_is_a_marked_position():
    g, sq, lead, church, mill = ranks()
    task = squad_entry(g)["text"]
    assert church.name in task and orders.navigation(g)[:2] == church.pos
    g.update_orders(force=True)
    heard = said(g)
    # the sergeant works round a flank, goes back for ammunition, halts to reorganise: same task
    for kind in ("flank", "resupply", "suppress"):
        g.command.apply(g, sq, ai.Order(kind, target=(30, 20), radius=5, issued=g.turn))
        e = squad_entry(g)
        assert e["gist"] == task and e["text"] == f"{task} Now: {orders.NOW_WORDS[kind]}."
        assert e["issued"] == g.turn - 100                 # (and a wait "for orders" isn't broken by it)
        assert orders.navigation(g)[:2] == (30, 20)        # Enter and the arrow go where the section goes
        g.update_orders(force=True)
    sq.rep["intent"]["halted"] = True
    g.command.apply(g, sq, ai.Order("defend", target=(14, 14), radius=5, issued=g.turn))
    e = squad_entry(g)
    assert e["gist"] == task and e["text"] != task
    g.update_orders(force=True)
    assert not heard, heard                                # the whole order used to be read out at every step
    assert not any("marked position" in (o["text"] or "") for o in orders.book(g))
    # a new task is said, once, in his voice, with the way pointed out
    sq.rep["intent"] = dict(sq.rep["intent"], target=mill.pos, halted=False, issued=g.turn)
    g.command.apply(g, sq, ai.Order("attack", obj=1, radius=6, issued=g.turn))
    g.update_orders(force=True)
    g.update_orders(force=True)
    assert len(heard) == 1 and heard[0].startswith(f"{lead.rank_short} {lead.last_name}: ")
    assert mill.name in heard[0] and "yards" in heard[0]


def test_taken_ground_is_held_not_taken_again_in_the_orders():
    g, sq, lead, church, mill = ranks()
    take = squad_entry(g)["text"]
    church.owner = g.player.side
    g.on_objective_taken(0, g.player.side, other_side(g.player.side))
    hold = squad_entry(g)["text"]
    assert hold != take and church.name in hold and hold.startswith("Hold")
    assert orders.navigation(g)[2] == hold.rstrip(".")


def test_enter_says_what_it_will_do_and_keeps_names():
    assert orders.instruction("Take bunker B-23") == "take bunker B-23"         # (was "take bunker b-23")
    assert orders.instruction("The nearest briefed target") == "move to the nearest briefed target"
    assert orders.instruction("Briefed mission target") == "move to the briefed mission target"
    assert orders.instruction("Round their flank") == "round their flank"
    g, sq, lead, church, mill = ranks()
    ps = play(g)
    assert ps.order_hint() == "Enter: take the church"
    g.command.apply(g, sq, ai.Order("flank", target=(30, 20), radius=5, issued=g.turn))
    assert ps.order_hint() == "Enter: round their flank"


def test_the_panel_gives_the_task_and_the_part_not_a_cut_off_plan():
    g, side, sqs, obs = field()
    p = run(g, side)
    sq = next(sq for sq in sqs if p["roles"][sq.id] == "main")
    join(g, g.player, sq)                                  # (a man in the ranks of the main effort)
    g.player.rank = 1
    e = orders.governing(g)
    assert e["key"] == "squad" and e["text"] != e["gist"] and e["detail"]      # his task, and his platoon's part in it
    rows = panel(play(g))
    i = next(idx for idx, r in enumerate(rows) if r.startswith("Orders"))
    body = " ".join(rows[i + 1:i + 6])
    assert e["text"] in body, (e["text"], body)            # all of it fits: nothing cut off mid-plan
    assert e["detail"] not in body and "ORDERS (" not in body
    assert all(len(r) <= SCREEN_W - VIEW_W for r in rows)


# ------------------------------------------------------------------ the company plan
def test_the_opening_plan_is_the_one_carried_out_and_has_platoons():
    g = Game("bocage44", "germany", "rifleman", seed=3,
             setup={"scenario": "front", "battlefield": "standard", "reality_radius": 96})
    side = g.player.side
    here = plan.sector_key(g, g.player.x, g.player.y)
    p0 = g.plans[(side, here)]
    made = p0["made"]
    assert any(len(gr["ids"]) > 1 for gr in p0["groups"].values())      # platoons, not a part for every section
    before = orders.governing(g)["text"]
    play(g)                                                # the moving window takes the field over
    assert orders.governing(g)["text"] == before          # (it used to read "...: the objective" here)
    turns(g, 25)
    p1 = g.plans[(side, here)]
    assert p1 is p0 and p1["made"] == made                 # not thrown away at the first commander's round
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
    g, sq, lead, church, mill = ranks()
    it = sq.rep["intent"]
    it["strength"] = 10                                    # most of them gone
    it["next"] = 0
    intent.update(g, sq)
    assert it.get("halted") and sq.order.kind == "defend"
    intent.defaults(g, sq)                                 # the commander's round
    assert sq.rep["intent"] is it and it["halted"]         # (the halt used to be taken for a new task and wiped)


def test_the_sides_task_does_not_go_on_ordering_a_squad_the_player_leads():
    g, sq, lead, church, mill = ranks()
    p = g.player
    p.rank = 5
    sq.leader, sq.player_led = p, True
    sq.order = ai.Order("follow", issued=g.turn, src="player")
    sq.rep["intent"]["strength"] = 10
    sq.rep["intent"]["next"] = 0
    intent.update(g, sq)
    assert sq.order.kind == "follow" and sq.order.src == "player" and "intent" not in sq.rep


def test_the_target_list_takes_its_next_objective_from_your_orders():
    from fow.cmdui import proposals
    g, side, sqs, obs = field()
    p0 = g.player
    sq = leading(g, sqs[0], "follow")
    for ob in obs:
        report(g, side, ob, other_side(side))
    run(g, side)
    named = orders.ordered_objective(g)                    # (in reserve: the one the company is going for)
    first = proposals(g, "attack", [sq], p0.pos)[0]
    assert named is not None and first[1] == named.pos
    assert named is not min(obs, key=lambda o: abs(o.x - p0.x) + abs(o.y - p0.y))    # (was: the nearest)


def test_an_objective_taken_round_a_flank_still_counts_for_the_section():
    g, sq, lead, church, mill = ranks()
    g.command.apply(g, sq, ai.Order("flank", target=(30, 20), radius=5, issued=g.turn))   # (no objective index)
    n = g.stats["objectives"]
    church.owner = g.player.side
    g.on_objective_taken(0, g.player.side, other_side(g.player.side))
    assert g.stats["objectives"] == n + 1                  # (was not counted: the order named a spot)


# ------------------------------------------------------------------ objectives: who knows what
def test_news_of_ground_is_for_the_men_whose_fight_it_is():
    g, land = window(reality_radius=96)
    p = g.player
    for tool in ("radio", "handradio"):
        for it in [i for i in p.inv if i.t.tool == tool]:
            p.remove_item(it)
    g.command.billet = None
    near, far = places(g, land)
    obs = g.map.objectives
    heard = said(g)
    far.owner = p.side
    g.on_objective_taken(obs.index(far), p.side, other_side(p.side))
    assert not [t for t in heard if far.name in t], heard                      # another sector's mill
    near.owner = other_side(p.side)
    g.on_objective_taken(obs.index(near), other_side(p.side), p.side)
    assert [t for t in heard if near.name in t]
    assert orders.believed_owner(g, near) == other_side(p.side)


def test_one_letter_for_each_objective_on_every_sheet():
    from fow.cmdui import proposals
    from fow.entities import Item
    from fow.mapui import MapState
    g, land = window(reality_radius=96)
    p = g.player
    if p.has_tool("map") is None:
        p.add_item(Item("map"))
    near, far = places(g, land)
    leg = orders.legend(g)
    assert len(leg) == len(g.map.objectives)
    letters = [e["letter"] for e in leg if e["letter"] != "+"]
    assert len(set(letters)) == len(letters) == min(26, len(leg))           # (were A to H, over and over)
    assert [e["here"] for e in leg] == sorted((e["here"] for e in leg), reverse=True)   # your sector first
    here = {e["ob"]: e["here"] for e in leg}
    assert here[near] and not here[far]
    ms = MapState(FakeApp(), g, None)
    assert [(a, o) for a, o, _w, _m in ms._objectives()] == [(e["letter"], e["ob"]) for e in leg]
    # who holds it is what the player's side knows, not the truth
    g.turn = 500
    far.__dict__["reported_owners"] = {p.side: other_side(p.side)}
    far.owner = p.side                                      # taken out of sight, unreported
    g.__dict__.pop("_legend", None)
    assert next(e for e in orders.legend(g) if e["ob"] is far)["held"] == "theirs"
    rows = [r for r in proposals(g, "move", [p.squad], p.pos) if r[1] == far.pos]
    assert not rows or "(ours)" not in rows[0][0]


def test_standing_on_an_objective_says_what_is_happening_to_it():
    g, sq, lead, church, mill = ranks()
    p = g.player
    assert orders.ground_line(g) is None
    move(g, p, (40, 31))
    lines = [orders.ground_line(g)]                         # theirs
    commander.update_objectives(g, 5)
    assert church.capturing_side == p.side
    lines.append(orders.ground_line(g))                     # clear of them, and nearly ours
    foe = enemy(g, 41, 30)
    commander.update_objectives(g, 5)
    assert church.contested
    lines.append(orders.ground_line(g))                     # fought over
    g.remove_actor(foe)
    for _ in range(5):
        commander.update_objectives(g, 5)
    assert church.owner == p.side
    lines.append(orders.ground_line(g))                     # ours
    assert len(set(lines)) == 4 and all(ln.lower().startswith(church.name) for ln in lines), lines


# ------------------------------------------------------------------ a superior's errands
def test_no_recall_for_a_man_who_is_where_the_section_was_sent():
    g, sq, lead, church, mill = ranks()
    p = g.player
    d = g.duty
    move(g, p, (36, 28))                                   # on the objective; the sergeant is still back there
    assert d._on_the_job(g, sq, lead)
    move(g, p, (4, 52))                                    # off on his own, further from it than the sergeant
    assert not d._on_the_job(g, sq, lead)


def test_a_dead_mans_order_lapses_without_a_strike():
    g, sq, lead, church, mill = ranks()
    d = g.duty
    d.give(g, "come", lead, lead.id)
    t = d._tasks()[0]
    lead.body.dead = True
    g.turn = t["deadline"] + 500
    strikes, failed, rep = d.strikes, d.failed, d.rep
    d._check_task(g, t)
    assert not d._tasks() and (d.strikes, d.failed, d.rep) == (strikes, failed, rep)


def test_a_prisoners_errands_lapse_and_a_crewman_is_not_on_the_clock():
    g, sq, lead, church, mill = ranks()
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
    assert d._tasks() == [t] and t["compliance"] and t["deadline"] > g.turn
    p.state = "captured"
    d.update(g)
    assert not d._tasks()


def test_a_shouted_errand_is_not_read_out_again_as_new_orders():
    from fow.duty import TASK_TEXT
    g, sq, lead, church, mill = ranks()
    g.update_orders(force=True)
    heard = said(g)
    g.duty.give(g, "come", lead, lead.id)                  # (gives it, shouts it, and refreshes the orders)
    assert sum(TASK_TEXT["come"] in x for x in heard) == 1, heard


# ------------------------------------------------------------------ the briefing and the section agree
def test_in_the_ranks_the_missions_arrow_goes_where_the_section_goes():
    g, sq, lead, church, mill = ranks()
    p = g.player
    briefed(g, "take", "take")
    assert orders.governing(g)["key"] == "mission"
    assert orders.navigation(g) == orders.squad_words(g, sq)["point"]
    assert orders.navigation(g)[:2] == church.pos          # (was the nearest enemy objective, alone: the mill)
    assert min((church, mill), key=lambda o: abs(o.x - p.x) + abs(o.y - p.y)) is mill
    assert squad_entry(g)["status"] == "Supporting"        # (was "Deferred: cannot redirect you")


def test_the_briefing_gives_the_order_and_the_plan():
    g = Game("bocage44", "usa", "rifleman", seed=5, setup={"scenario": "front", "battlefield": "standard"})
    mine = [ln for ln in g.briefing if ln.startswith("Your orders. ")]
    assert len(mine) == 1 and len(mine[0]) > 20 and "ORDERS (" not in mine[0]
    gov = orders.governing(g)
    assert (gov.get("gist") or gov["text"]).split(".")[0] in mine[0]
    g = Game("bocage44", "usa", "rifleman", seed=5, setup={"scenario": "raid", "battlefield": "standard"})
    assert any(ln == "Your orders. " + g.mission["text"] for ln in g.briefing)


def test_a_commanders_orders_are_his_units_plan_wherever_he_stands():
    g, land = window("company_commander")
    p = g.player
    before = orders.governing(g)
    assert before["key"] == "command" and before["point"] is not None
    where = land.world_pos(*before["point"][:2])
    here = plan.sector_key(g, p.x, p.y)
    wx = land.world_pos(p.x, p.y)[0] % land.w              # he walks his line over the boundary into the next
    east = g.strategic.at(here[0] + 1, here[1])            # sector (east if there is one, or else west)
    g.remove_from_map(p)
    p.x += land.w - wx + 4 if east is not None and east.playable else -wx - 4
    land.refresh(g, force=True)
    assert plan.sector_key(g, p.x, p.y) != here
    after = orders.governing(g)
    assert after["gist"] == before["gist"]                 # (was: take whatever is nearest to where he stands)
    assert land.world_pos(*after["point"][:2]) == where    # and the same ground, after the window moved


def test_the_record_says_what_was_asked_and_how_it_came_out():
    from fow import mission_evidence, reportcard, scenarios
    g = command_field()
    ms, _ = depot(g, 60, 40)
    asked = ms["text"]
    scenarios.update(g)
    ms.update(stage="exfil", text="It's done. Get out - north, back toward our lines.")
    rows = [t for t, _tone in reportcard.lines(g)]
    i = next(i for i, r in enumerate(rows) if asked in r)   # as it was briefed (was the last stage's words)
    assert ms["text"] not in rows[i] and ms["text"] in rows[i + 1]             # and where it stood, after it
    mission_evidence.complete(g, ms, "You reach the rally post and report the destruction of the raid's target.")
    rows = [t for t, _tone in reportcard.lines(g)]
    assert asked in rows[i] and ms["outcome"] in rows[i + 1]
