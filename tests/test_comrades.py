"""Comrades: what men do for each other unprompted, what valour does to those who see it, and what rank brings."""
import os

import pytest
import tcod.event as E

from scene import command_field, enemy, man, play, put
from fow import comrades as C
from fow import people as PP
from fow import speechdir as SD
from fow import staffwork as SW
from fow.entities import Item


@pytest.fixture
def g():
    game = command_field()
    SD.attend(game)
    game.rng.seed(7)
    p = game.player
    p.rank = 0                                   # (one of the lads, unless a test says otherwise)
    p.squad.kind = "rifle"
    yield game
    SD.CURRENT = None


def mate(game, x, y, role="rifleman", rank=1, nation="usa", opinion=20.0):
    """A man of your own section, on his feet, who thinks `opinion` of you."""
    a = man(game, x, y, nation=nation, role=role, rank=rank, squad=game.player.squad)
    a.morale = 70.0
    a.ai["op"] = opinion
    a.ai.setdefault("needs", dict(hunger=0., thirst=0., infection=0.))
    return a


def section(game, n=2, x=20, y=20, nation="usa"):
    """A section of NPCs of their own (the first leads)."""
    men = [man(game, x, y, nation=nation)]
    men += [man(game, x + i, y, nation=nation, squad=men[0].squad) for i in range(1, n)]
    for m in men:
        m.morale = 70.0
    return men


def empty(a):
    """Not a round left for his weapon."""
    w = a.weapon
    w.loaded = 0
    while a.ammo_for(w) is not None:
        a.remove_item(a.ammo_for(w))
    return w


def run_job(game, a, turns=40):
    for _ in range(turns):
        if a.ai.get("mate") is None:
            break
        game.turn += 1
        game._arr_turn = -1
        C.act(game, a, [], a.squad)


def log(game, n=6):
    return [m.text for m in list(game.messages)[-n:]]


# ---------------------------------------------------------------- in a fight
def test_a_mate_warns_you_of_what_you_have_not_seen(g):
    a = mate(g, 11, 10)
    e = enemy(g, 30, 10)
    a.visible = [e]
    g.map.visible[e.x, e.y] = False                              # (he has seen him: you haven't)
    assert e not in g.seen_enemies(60)
    assert C.spotted(g, a)
    last = list(g.messages)[-1]
    assert last.cat == "warn" and a.last_name in last.text and "east" in last.text      # who, and where
    assert C.state(g)["tally"]["warn"] == 1
    assert not C.spotted(g, a)                                 # (said once: he doesn't keep on about it)


def test_a_mate_warns_another_man_and_he_knows_it_too(g):
    a, b = section(g, 2)
    e = enemy(g, 40, 20)
    a.visible = [e]
    assert C.spotted(g, a)
    assert b.known[e.id][:2] == (e.x, e.y)
    assert C.state(g)["tally_npc"]["warn"] == 1 and not C.state(g)["tally"]


def test_a_man_who_runs_dry_is_thrown_a_magazine_by_a_mate_who_likes_him(g):
    p = g.player
    a = mate(g, 13, 10, opinion=40)
    a.weapon = p.weapon.__class__(p.weapon.tid)                # (the same rifle: his clips fit yours)
    from fow.ammo import give_loads, hand_over_possible
    give_loads(a, p.weapon, 4)
    w = empty(p)
    assert hand_over_possible(a, w)
    assert C.dry(g, p)
    job = a.ai["mate"]
    assert job["kind"] == "mag" and job["at"] - g.turn <= 3    # at once
    run_job(g, a)
    assert p.ammo_for(w) is not None                            # a real magazine, out of his pouches into yours
    assert C.state(g)["tally"]["help"] == 1
    assert p.ai["owe"][a.id] > 0                                # and you owe him one


def test_a_mate_who_dislikes_you_is_late_and_one_who_hates_you_does_not_come(g):
    p = g.player
    from fow.ammo import give_loads
    cool = mate(g, 13, 10, opinion=40)
    soon = C.willing(g, cool, p, 0.15)[1]                       # (how long he'd be about it if he liked you)
    cool.ai["op"] = -30
    give_loads(cool, p.weapon, 4)
    empty(p)
    assert C.dry(g, p)
    late = cool.ai["mate"]["at"] - g.turn
    assert late > soon and cool.ai["mate"]["grudge"]            # he does his duty by you: grudgingly, and late
    cool.ai.pop("mate")
    cool.ai["op"] = -70
    g.turn += 30
    assert not C.dry(g, p)                                      # this one looks the other way
    assert "mate" not in cool.ai


def test_a_hit_man_is_pulled_into_cover_and_stayed_with(g):
    a, b = section(g, 2, x=20, y=20)
    e = enemy(g, 45, 20)
    b.body.hp["l_leg"] = 0                                      # down, in the open
    assert b.downed and g.map.pos_cover[b.x, b.y] < 40
    C.hit(g, b, e, {"dmg": 30})
    job = a.ai["mate"]
    assert job["kind"] == "drag"
    carried = False
    for _ in range(40):
        g.turn += 1
        g._arr_turn = -1
        C.act(g, a, [], a.squad)
        carried = carried or b.ai.get("carried_by") == a.id
        if a.ai.get("mate", {}).get("kind") == "stay":
            break
    assert carried and b.ai.get("carried_by") is None           # picked up, and set down again
    assert a.ai["mate"]["kind"] == "stay" and C.cheb(a, b) <= 1
    assert C.state(g)["tally_npc"]["help"] >= 2                 # (the same functions as for you)


def test_the_men_beside_a_hit_man_fire_on_whoever_did_it(g):
    p = g.player
    a = mate(g, 12, 10)
    e = enemy(g, 40, 10)
    C.hit(g, p, e, {"dmg": 8})
    assert a.ai["fired_on"][:2] == (e.x, e.y)                   # (ai.return_fire takes it from here)
    assert C.helpers(g)[0][0] == a.id


def test_a_mate_takes_your_arc_while_you_clear_a_stoppage(g):
    p = g.player
    a = mate(g, 11, 10)
    p.weapon.jammed = True
    p.squad.last_contact = g.turn
    C.tick(g)
    assert a.ai["cover_for"] > g.turn
    assert C.cue(g, a) == "help"


# ---------------------------------------------------------------- valour, and its opposite
def test_a_brave_act_raises_the_nerve_and_the_opinion_of_those_who_saw_it(g):
    from fow.heroism import brave
    p = g.player
    fan = mate(g, 12, 10, opinion=50)
    cool = mate(g, 12, 11, opinion=-20)
    for m in (fan, cool):
        m.morale, m.suppression = 40.0, 40.0
    brave(g, p, "rescue")
    assert fan.morale > 40 and fan.suppression < 40 and cool.morale > 40
    assert PP.opinion(g, fan) > 50 and PP.opinion(g, cool) > -20
    assert C.inspiration(g, fan) > C.inspiration(g, cool) > 0   # who saw it, and what he already thought of you
    assert fan.morale > cool.morale
    assert fan.ai["mem"] and cool.ai["mem"]                     # and it is remembered
    before = C.willing(g, cool, p)[1]
    cool.ai.pop("insp")
    assert C.willing(g, cool, p)[1] > before                    # and while it lasts he is quicker to help you


def test_a_cowardly_act_costs_you_help(g, monkeypatch):
    from fow.heroism import cowardly
    p = g.player
    a = mate(g, 12, 10, opinion=12)
    monkeypatch.setattr(C, "_nerve", lambda man: 5.0)       # (an ordinary man's nerve: the test is about opinion)
    before = C.willing(g, a, p, drilled=False)
    delay = C.willing(g, a, p)[1]
    cowardly(g, p)
    assert PP.opinion(g, a) < 12 and C.inspiration(g, a) < 0 and a.ai["mem"]
    assert C.willing(g, a, p)[1] > delay                        # later with the drilled things
    assert before[0] and not C.willing(g, a, p, drilled=False)[0]   # and no favours


def test_inspiration_decays_and_is_not_magic(g):
    p = g.player
    a = mate(g, 12, 10, opinion=60)
    hp = dict(a.body.hp)
    for _ in range(12):
        C.witnessed(g, p, "charge", None, [a], 1.3)
    assert C.inspiration(g, a) <= C.INSPIRE_MAX                 # a dozen charges don't make a superman
    assert a.morale <= 100 and a.body.hp == hp                  # nerve, not armour
    g.turn += 90
    assert 0 < C.inspiration(g, a) < C.INSPIRE_MAX              # it wears off
    g.turn += 900
    assert C.inspiration(g, a) == 0 and "insp" not in a.ai      # and in a quarter of an hour it is gone
    a.morale, a.suppression = 5.0, 95.0
    C.witnessed(g, p, "rescue", None, [a], 1.6)
    assert not C.willing(g, a, p, risk=0.6)[0]                  # a broken man is still broken
    assert not C.fit(a) or a.suppression > 80


def test_an_officer_under_fire_steadies_more_than_a_private(g):
    a, b = section(g, 2)
    lt = man(g, 21, 21, role="officer", rank=9)
    pv = man(g, 22, 21, rank=0)
    C.witnessed(g, pv, "stand", None, [a], 1.0)
    C.witnessed(g, lt, "stand", None, [b], 1.0)
    assert C.inspiration(g, b) > C.inspiration(g, a)


def test_the_story_goes_round(g):
    p = g.player
    saw = mate(g, 12, 10, opinion=30)
    other = section(g, 2, x=13, y=12)
    C.witnessed(g, p, "rescue", None, [saw], 1.6)
    before = [PP.opinion(g, m) for m in other]
    assert C.tell_story(g, saw, other)
    assert all(PP.opinion(g, m) > b for m, b in zip(other, before))


# ---------------------------------------------------------------- a quiet hour, and between the men themselves
def test_npcs_do_these_things_for_each_other_by_the_same_functions(g):
    a, b = section(g, 2)
    from fow.ammo import give_loads
    b.weapon = Item(a.weapon.tid)
    give_loads(b, a.weapon, 4)
    w = empty(a)
    assert C.dry(g, a)                                           # the same call as for you
    run_job(g, b)
    assert a.ammo_for(w) is not None
    assert C.esteem(g, a, b) > 10                                # he thinks the better of him for it
    t = C.state(g)
    assert t["tally_npc"]["help"] == 1 and not t["tally"]


def test_a_ration_is_offered_and_changes_hands_between_two_men(g):
    a, b = section(g, 2)
    for m in (a, b):
        for i in list(m.inv):
            if i.t.tool == "ration":
                m.remove_item(i)
    assert not C.share(g, a, b, "ration")                        # (nothing to give)
    a.add_item(Item("ration", 2))
    thought = C.esteem(g, b, a)
    assert C.share(g, a, b, "ration")
    assert rations(a) == 1 and rations(b) == 1                   # a real one, out of his pack into the other's
    assert C.state(g)["tally_npc"]["give"] == 1 and C.esteem(g, b, a) > thought


# ---------------------------------------------------------------- offers and answers, through the real keys
def _offer(g, a):
    for i in list(a.inv):
        if i.t.tool == "ration":
            a.remove_item(i)
    a.add_item(Item("ration", 3))
    for i in list(g.player.inv):
        if i.t.tool == "ration":
            g.player.remove_item(i)
    C.state(g)["clock"].clear()
    C.state(g)["spent"].clear()
    q = C.ask(g, a, "share", "c_food", "", "offers a ration", 40, 2, 0, tool="ration")
    assert q is not None
    return q


def rations(a):
    return sum(i.count for i in a.inv if i.t.tool == "ration")


def test_an_offer_is_accepted_declined_and_timed_out_through_the_real_keys(g):
    from fow.play import Key
    p = g.player
    a = mate(g, 11, 10, opinion=20)
    ps = play(g)
    # a nod
    _offer(g, a)
    assert C.cue(g, a) == "ask" and C.panel_lines(g)[0][0].startswith(a.last_name)
    ps.on_key(Key(sym=E.KeySym.SPACE))
    assert rations(p) == 1 and rations(a) == 2 and not C.state(g)["asks"]
    assert C.state(g)["tally"]["give"] >= 1
    op = PP.opinion(g, a)
    # E, then No
    g.turn += 100
    _offer(g, a)
    ps.on_key(Key(char="E"))
    assert ps.popups and ps.popups[-1].title.endswith(a.last_name)
    ps.on_key(Key(char="b"))
    assert not ps.popups and rations(p) == 0 and not C.state(g)["asks"]
    assert PP.opinion(g, a) < op                                 # he remembers that too
    op = PP.opinion(g, a)
    # nothing at all: it lapses, and no harm done
    g.turn += 100
    _offer(g, a)
    for _ in range(25):
        g.turn += 2
        g._arr_turn = -1
        C.tick(g)
    assert not C.state(g)["asks"] and rations(p) == 0 and PP.opinion(g, a) == op
    # and with nobody waiting, Space does nothing and E talks as it always did
    ps.on_key(Key(sym=E.KeySym.SPACE))
    ps.on_key(Key(char="E"))
    assert not ps.popups or "Yes" not in [o[0] for o in ps.popups[-1].options]


def test_a_mate_asks_you_for_what_he_is_short_of_and_remembers_the_answer(g):
    p = g.player
    a = mate(g, 11, 10, opinion=10)
    from fow import needs as N
    N.of(a)["hunger"] = 70.0
    for i in list(a.inv):
        if i.t.tool == "ration":
            a.remove_item(i)
    for i in list(p.inv):
        if i.t.tool == "ration":
            p.remove_item(i)
    p.add_item(Item("ration", 3))
    assert C.wants_from(g, a, p)[0] == "ration"
    q = C.ask(g, a, "spare", "c_request", "Can you spare something to eat?", "asks for food", 40, 2, 0, what="ration")
    slow = C.willing(g, a, p)[1]
    C.answer(g, q, True)
    assert rations(a) == 1 and rations(p) == 2
    assert a.ai["owe"][p.id] > 0 and PP.opinion(g, a) > 10      # he owes you, and it shows when you need him
    assert C.willing(g, a, p)[1] <= slow
    # refused: remembered too
    b = mate(g, 11, 11, opinion=10)
    C.state(g)["spent"].clear()
    q = C.ask(g, b, "spare", "c_request", "Can you spare something to eat?", "asks for food", 40, 2, 0, what="ration")
    C.answer(g, q, False)
    assert rations(b) == 0 or rations(p) == 2
    assert b.ai["owe"][p.id] < 0 and PP.opinion(g, b) < 10 and b.ai["mem"]
    assert C.willing(g, b, p)[1] > C.willing(g, a, p)[1]


# ---------------------------------------------------------------- rank
def headquarters(g, rank=10):
    """You as a captain with a company headquarters about you, and a platoon out of earshot."""
    p = g.player
    p.rank = rank
    p.role = "company_commander"
    p.squad.kind = "hq"
    radio = mate(g, 11, 10, role="radioman", rank=1)
    medic = mate(g, 11, 11, role="medic", rank=1)
    runner = mate(g, 10, 11, role="rifleman", rank=0)
    batman = mate(g, 9, 11, role="rifleman", rank=1)
    far = section(g, 5, x=50, y=40)
    g.command.attached.add(far[0].squad.id)
    return radio, medic, runner, batman, far


def test_an_officer_has_a_runner_an_orderly_and_a_radioman_who_come_to_him_and_act(g):
    p = g.player
    radio, medic, runner, batman, far = headquarters(g)
    hq = SW.appoint(g, p, C.tier(g, p))
    assert (hq["radio"], hq["runner"], hq["orderly"], hq["medic"]) == (radio.id, runner.id, batman.id, medic.id)
    assert SW.role_of(g, runner) == "runner" and SW.role_of(g, far[0]) == "second"   # (the senior NCO he has)
    # the runner has strayed: he comes back to your elbow
    put(g, runner, 20, 10)
    SW.tick(g, p, False)
    assert runner.ai["mate"]["kind"] == "elbow"
    for q in [q for q in C.state(g)["asks"] if q["kind"] == "check"]:
        C.answer(g, q, True)                                     # (battalion wanted his state: it has it)
    C.state(g)["spent"].clear()
    run_job(g, runner, 30)
    assert C.cheb(runner, p) <= 2
    # the orderly sees you haven't eaten, and brings it
    from fow import needs as N
    N.of(p)["hunger"] = 70.0
    for i in list(p.inv):
        if i.t.tool == "ration":
            p.remove_item(i)
    batman.add_item(Item("ration", 3))
    batman.ai.pop("mate", None)                                 # (if he had a spade he was digging your hole)
    C.state(g)["clock"]["fought"] = g.turn - 200
    C.state(g)["clock"]["check"] = g.turn                       # (battalion has just had his state)
    g.turn += 10
    SW.tick(g, p, False)
    q = C.top(g)
    assert q is not None and q["by"] == batman.id and q["kind"] == "share"
    C.answer(g, q, True)
    assert rations(p) == 1
    # the runner goes to the platoon nobody has heard from, and comes back with its real state
    sq = far[0].squad
    g.turn += 100
    C.state(g)["spent"].clear()
    g._arr_turn = -1
    SW.tick(g, p, False)
    q = next(q for q in C.state(g)["asks"] if q["kind"] == "errand")
    assert q["by"] == runner.id and (sq.short or sq.name) in q["text"]
    C.answer(g, q, True)
    assert runner.ai["mate"]["kind"] == "errand"
    far[1].body.hp["l_leg"] = 0                                  # (one of them is down by the time he gets there)
    run_job(g, runner, 400)
    assert "mate" not in runner.ai and C.cheb(runner, p) <= 2
    item = next(i for i in C.state(g)["tray"] if i["kind"] == "runner")
    assert "4" in item["text"] and (sq.short or sq.name) in item["text"]      # (five went out there: four stand)


def test_staff_reports_carry_real_numbers(g):
    p = g.player
    radio, medic, runner, batman, far = headquarters(g)
    r = SW.returns(g, p)
    assert (r["up"], r["hurt"], r["squads"]) == (9, 0, 2)
    far[1].body.hp["l_leg"] = 0
    far[2].body.hp["r_leg"] = 0
    for m in far:
        empty(m)
    r = SW.returns(g, p)
    assert (r["up"], r["hurt"], r["short"]) == (7, 2, 1)
    text = SW.state_text(g, p, C.tier(g, p))
    assert "7" in text and "2" in text and "1 of 2" in text      # the words carry the same figures
    # and that is what is said to you, by one of your people at your elbow
    C.state(g)["clock"]["fought"] = g.turn - 200
    g.turn += 400
    SW.tick(g, p, False)
    assert any(text in t for t in log(g, 4)) and C.state(g)["tally"]["report"] == 1


def test_the_budget_holds_for_a_company_commander(g):
    p = g.player
    radio, medic, runner, batman, far = headquarters(g)
    told = []
    real = C._tell
    C._tell = lambda game, a, text, cat="shout": (told.append(game.turn), real(game, a, text, cat))
    try:
        C.state(g)["clock"]["fought"] = g.turn - 500
        for step in range(60):                                   # ten quiet minutes with everybody wanting him
            g.turn += 10
            g._arr_turn = -1
            for i in range(6):
                SW.post(g, radio, f"Report {step}.{i}: nothing to report.", 2)
                C.words(g, batman, "c_tip", "tip", 3, gap=0)
                C.words(g, medic, "c_report", "report", 2, gap=0)
            C.ask(g, runner, "errand", "c_runner", "Shall I go?", "runner?", 30, 2, 0, sq=far[0].squad.id)
            SW.tick(g, p, False)
            C.tick(g)
    finally:
        C._tell = real
    cap = C.CAP[C.tier(g, p)]
    for t in told:
        assert sum(1 for x in told if t - 60 < x <= t) <= cap, (t, told)
    assert len(told) >= 20                                       # (he is kept busy; he is not buried)
    assert len(C.state(g)["tray"]) <= 8 and len(C.state(g)["asks"]) <= 3
    # in a fight only what matters gets through, and the urgent once
    p.squad.last_contact = g.turn
    C.state(g)["spent"].clear()
    assert not C.words(g, batman, "c_tip", "tip2", 3, gap=0)
    assert C.words(g, radio, "c_warn", "warn", 0, "warn", dir=2)
    assert C.words(g, radio, "c_warn", "warn_b", 0, "warn", dir=2)
    assert not C.words(g, radio, "c_warn", "warn_c", 0, "warn", dir=2)


def test_an_nco_is_brought_the_state_of_his_section_and_what_he_neglects_is_seen_to(g):
    p = g.player
    p.rank = 3
    cpl = mate(g, 11, 10, rank=2)
    men = [mate(g, 12 + i, 10, rank=0) for i in range(3)]
    assert C.tier(g, p) == 1 and C.tier(g, men[0]) == 0
    C.state(g)["clock"]["fought"] = g.turn - 100
    g.turn += 10
    state = SW.state_text(g, p, 1)
    assert "4" in state                                          # (the corporal and three men: you are not counted)
    SW.tick(g, p, False)
    assert any(state in t and cpl.last_name in t for t in log(g, 3))
    # a new man is shaking: his corporal says so; left unanswered, the corporal sees to it and tells you after
    new = men[2]
    new.ai["new_to_section"] = dict(sq=p.squad.id, since=g.turn, why="replacement")
    new.morale = 25.0
    g.turn += 60
    C.state(g)["spent"].clear()
    SW.tick(g, p, False)
    q = next(q for q in C.state(g)["asks"] if q["kind"] == "newman")
    assert q["by"] == cpl.id
    C.answer(g, q, None, "timeout")
    seen_to = new.morale
    assert seen_to > 25.0
    assert any(new.last_name in i["text"] for i in C.state(g)["tray"])
    # the same thing answered: your own word does more, by your own leadership, and he remembers it
    new.morale = 25.0
    q = C.ask(g, cpl, "newman", "c_newman", "A word from you would steady him.", "a word?", 40, 2, 0, man=new.id)
    C.answer(g, q, True)
    assert new.morale > seen_to and new.ai["mem"]


def test_the_day_you_get_your_stripes_the_men_treat_you_differently(g):
    p = g.player
    proud = mate(g, 11, 10, opinion=40)
    sour = mate(g, 11, 11, opinion=0)
    p.squad.leader = proud                                       # (somebody else's section, so far)
    SW.tick(g, p, False)                                         # (a private: nothing to see)
    assert C.state(g)["rank"][:2] == (0, 0) and not C.state(g)["tally"]
    p.rank = 3
    g.turn += 10
    SW.tick(g, p, False)
    assert PP.opinion(g, proud) > 40 and PP.opinion(g, sour) < 0
    assert C.state(g)["tally"]["speak"] == 2
    # commissioned from the ranks: a new distance, whatever they were to you
    p.rank = 8
    g.turn += 100
    C.state(g)["spent"].clear()
    was = PP.opinion(g, proud)
    SW.tick(g, p, False)
    assert 8 < PP.opinion(g, proud) < was


def test_more_comes_to_you_the_higher_you_stand(g):
    assert C.CAP[0] < C.CAP[1] < C.CAP[2] < C.CAP[3]
    p = g.player
    assert [C.tier(g, p) for p.rank in (0, 3, 9, 10, 12)] == [0, 1, 2, 3, 4]


# ---------------------------------------------------------------- saves
def test_a_save_round_trips_and_an_old_save_needs_nothing(g, tmp_path):
    from fow.game import Game
    p = g.player
    a = mate(g, 11, 10, opinion=20)
    _offer(g, a)
    C.give_job(g, a, p, "pair", 0, 100)
    C.witnessed(g, p, "rescue", None, [a], 1.6)
    C.note(g, "warn", a, p)
    path = os.path.join(tmp_path, "save.pkl")
    g.save(path)
    g2 = Game.load(path)
    st = g2.comrades
    assert st["asks"][0]["kind"] == "share" and st["tally"]["warn"] == 1 and st["stories"]
    a2 = next(o for o in g2.actors if o.id == a.id)
    assert a2.ai["mate"]["kind"] == "pair" and C.inspiration(g2, a2) > 0
    SD.attend(g2)
    C.answer(g2, st["asks"][0], True)
    assert rations(g2.player) == 1
    # a save from before any of this: no state, no per-man fields
    del g2.__dict__["comrades"]
    for o in g2.actors:
        for k in ("mate", "insp", "est", "owe"):
            o.ai.pop(k, None)
    C.tick(g2)
    assert C.panel_lines(g2) == [] or isinstance(C.panel_lines(g2), list)
    assert C.willing(g2, a2, g2.player)[0]
    assert C.cue(g2, a2) is None


def test_a_rifleman_takes_over_the_gun_when_the_gunner_is_killed(g):
    men = section(g, 3)
    gunner = men[1]
    gun = Item("bar" if "bar" in __import__("fow.data.items", fromlist=["ITEMS"]).ITEMS else "bren")
    gunner.add_item(gun)
    gunner.wield(gun)
    assert gun.t.cat == "lmg"
    e = enemy(g, 45, 20)
    gunner.body.hp["head"] = 0
    g.kill(gunner, e)
    taker = next(m for m in men if m.ai.get("mate", {}).get("kind") == "gun")
    for _ in range(30):
        if taker.ai.get("mate") is None:
            break
        g.turn += 1
        g._arr_turn = -1
        C.act(g, taker, [], taker.squad)
    assert taker.weapon is gun                                   # the section's gun is back in action


def test_the_panel_and_the_map_show_who_wants_you_and_who_is_with_you(g):
    import tcod.console
    from fow.constants import SCREEN_H, SCREEN_W
    p = g.player
    a = mate(g, 11, 10, opinion=20)
    b = mate(g, 10, 11, opinion=20)
    a.name, b.name = "Tom Hale", "Sam Kay"                      # (short enough that the panel doesn't wrap them)
    ps = play(g)
    _offer(g, a)
    C.with_you(g, b, "covering", 10)
    wants, keys, with_you = [t for t, _c in C.panel_lines(g)]
    assert a.last_name in wants and "offers a ration" in wants   # who is waiting on you, in the offer's own words
    assert "Space" in keys                                       # and the key that answers him
    assert b.last_name in with_you and "covering" in with_you    # who is with you, and at what
    assert C.cue_bg(g, a) != C.cue_bg(g, b) and C.cue_bg(g, p) is None
    con = tcod.console.Console(SCREEN_W, SCREEN_H, order="F")
    ps.render(con)                                               # (drawn without complaint)
    text = "".join(chr(c) for c in con.rgb["ch"].T.flatten())
    assert all(word in text for word in (a.last_name, "offers a ration", "Space", b.last_name, "covering"))
    g.turn += 30
    assert len(C.panel_lines(g)) == 2                            # the covering is over; the offer still waits


def test_a_mate_takes_your_watch_lets_you_sleep_on_once_and_then_wakes_you(g):
    p = g.player
    a = mate(g, 11, 10, opinion=40)
    p.ai["sleep_debt"] = 80.0
    q = C.ask(g, a, "stag", "c_stag", "", "will take your watch", 40, 2, 0)
    C.answer(g, q, True)
    assert a.ai["chore"][0] == "watch"
    p.ai["sleeping"] = dict(stage=1, since=g.turn)
    g.turn += 1802
    g._arr_turn = -1
    C.tick(g)
    assert p.ai.get("sleeping") is not None and C.state(g)["stag"][2] == 1     # still done in: he takes the next
    p.ai["sleep_debt"] = 20.0
    g.turn += 1802
    g._arr_turn = -1
    C.tick(g)
    assert p.ai.get("sleeping") is None and C.state(g)["stag"] is None        # now it's your turn


def test_a_leader_on_his_feet_under_fire_gets_heads_up_and_a_private_does_not(g):
    p = g.player
    men = [mate(g, 11 + i, 10, opinion=30) for i in range(3)]
    for m in men:
        m.suppression = 50.0
    p.squad.last_contact = g.turn
    p.squad.leader = men[0]
    assert C.bearing(g, p) == 0 and all(m.suppression == 50.0 for m in men)      # one of the lads: nobody looks
    p.squad.leader = p
    p.rank = 9
    g.turn += 40
    assert C.eyes_on(g, p) == 3 and C.bearing(g, p) >= 1
    assert all(40 < m.suppression < 50 for m in men)            # steadier: not fearless
    assert C.state(g)["tally"]["follow"] >= 1
    assert C.bearing(g, p) == 0                                 # (once: it is not a tap to hold open)
