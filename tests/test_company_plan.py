"""The company plan: a main effort, a supporting attack and a reserve; outposts, a main line and a
counterattack; bounds and a limit of advance; and holding the ground deciding the sector."""
from unittest.mock import patch

from scene import command_field, enemies, enemy, join, move, objective, section
from fow import commander, opponent, plan
from fow.ai import Order
from fow.brain import Contact
from fow.constants import other_side
from fow.gamemap import Objective
from fow.orders import book, navigation, place_at


def field(n_squads=5, side_attacks=True, nation="usa"):
    """A clear field, the attack coming from the north, three objectives one behind another, and a
    company of sections along the north edge (the player's command group stands apart from it)."""
    g = command_field()
    g.squads = [sq for sq in g.squads if sq is not g.player.squad]
    g.player.squad.player_led = False
    g.att_edge = "N"
    obs = [objective(g, 20, 20, "the orchard", radius=5), objective(g, 44, 24, "the church", radius=5),
           objective(g, 32, 50, "Hill 112", radius=6)]
    for ob in obs:
        plan.classify(g.map, ob)
    sqs = [section(g, 12 + i * 8, 4 + (i % 2) * 2, 4, nation=nation) for i in range(n_squads)]
    side = sqs[0].side
    g.attacker = side if side_attacks else other_side(side)
    sound_staffs(g)
    return g, side, sqs, obs


def sound_staffs(g):
    """Both sides' battles run as the drill has it.  (judgement.py makes a poor commander hoard his reserve
    or go head on at the wrong place, and which commander a battle drew goes by its seed.)"""
    for side in (g.player.side, other_side(g.player.side)):
        opponent.state(g, side)["_mind"] = (1 << 60, dict(q=8.0, flaw=None, player=True))


def report(g, side, ob, owner):
    """Word of who holds it reaches the side's headquarters."""
    ob.owner = owner
    ob.__dict__.setdefault("reported_owners", {})[side] = owner


def run(g, side):
    """The commander's round; returns the plan it leaves for the sector."""
    with patch("fow.command.low_on_ammo", return_value=False):
        commander.commander_update(g, side)
    return g.plans[(side, plan.sector_key(g, 30, 30))]


def leading(g, sq, order="hold"):
    """The player takes the section over, standing by its sergeant, with an order of his own to it."""
    p = g.player
    move(g, p, (sq.leader.x, sq.leader.y + 1))
    sq.leader = p
    join(g, p, sq)
    sq.order = Order(order, target=p.pos, issued=g.turn, src="player")
    return sq


def test_objectives_are_ground_with_a_value():
    g, side, sqs, obs = field()
    assert [(o.kind, o.value) for o in obs] == [("point", 1), ("village", 2), ("height", 3)]
    farm = Objective("the collective farm", 1, 1)
    assert plan.classify(g.map, farm) == ("village", 2)      # ("col" is a hill word, but not here)


def test_attack_has_a_main_effort_a_supporting_attack_and_a_reserve_in_bounds():
    g, side, sqs, obs = field()
    orchard, church, hill = obs
    p = run(g, side)
    assert p["posture"] == "attack" and p["scheme"] == "deliberate"
    roles = [p["roles"][sq.id] for sq in sqs]
    assert roles.count("reserve") == 1 and roles.count("fix") == 1 and roles.count("main") == 3
    # the first bound is the two nearer objectives; the hill behind them is the limit of advance
    assert len(p["phases"]) == 2 and p["limit"] == plan.ob_key(hill)
    assert p["main"] == plan.ob_key(church)                 # the church matters more than the orchard
    assert p["fix"] == plan.ob_key(orchard)
    for sq in sqs:
        role = p["roles"][sq.id]
        if role == "main":
            assert sq.order.kind == "attack" and sq.order.obj == 1
            assert sq.rep["intent"]["mission"] == "seize"
        elif role == "fix":
            assert sq.order.kind == "attack" and sq.order.obj == 0 and sq.rep["intent"]["risk"] == "cautious"
        else:
            assert sq.order.kind == "defend" and sq.order.obj is None
            assert sq.rep["intent"]["mission"] == "reserve"
    # as it is given out: every objective by name, the main effort first, and which way it goes in
    text = plan.brief(g, p)
    assert text.index(church.name) < text.index(orchard.name) < text.index(hill.name) and "south" in text


def test_orders_stand_while_the_plan_goes_on():
    g, side, sqs, obs = field()
    run(g, side)
    issued = [sq.order.issued for sq in sqs]
    g.turn += 20
    run(g, side)
    assert [sq.order.issued for sq in sqs] == issued


def test_bound_won_the_reserve_passes_through_and_the_rest_hold():
    g, side, sqs, obs = field()
    p = run(g, side)
    reserve = [sq for sq in sqs if p["roles"][sq.id] == "reserve"]
    report(g, side, obs[0], side)
    report(g, side, obs[1], side)
    g.turn += 20
    said = len(p["log"])
    p = run(g, side)
    assert p["phase"] == 1 and p["main"] == plan.ob_key(obs[2]) and p["committed"]
    assert all(p["roles"][sq.id] == "main" and sq.order.kind == "attack" and sq.order.obj == 2 for sq in reserve)
    holders = [sq for sq in sqs if sq not in reserve]
    assert all(p["roles"][sq.id] == "hold" and sq.order.kind == "defend" for sq in holders)
    assert any(obs[2].name in t for _, t in p["log"][said:])                   # (and the plan's log says where)
    report(g, side, obs[2], side)
    g.turn += 20
    p = run(g, side)
    assert p["posture"] == "defend" and p["scheme"] == "consolidate"


def test_a_stalled_main_effort_brings_in_the_reserve():
    g, side, sqs, obs = field()
    p = run(g, side)
    assert "reserve" in p["roles"].values() and not p["committed"]
    for sq in sqs:
        if p["roles"][sq.id] == "main":
            sq.rep["intent"]["halted"] = True
    g.turn += 20
    said = len(p["log"])
    p = run(g, side)
    assert p["committed"] and "reserve" not in p["roles"].values() and len(p["log"]) > said


def test_outnumbered_attack_is_limited_to_what_matters():
    g, side, sqs, obs = field(n_squads=3)
    for ob in obs:
        for e in enemies(g, ob.x, ob.y, 6).members:
            g.brains[side].contacts[e.id] = Contact(e.id, e.x, e.y, g.turn, "inf", ref=e)
    p = run(g, side)
    assert p["scheme"] == "limited" and len(p["phases"]) == 1
    assert p["limit"] == p["main"]


def test_defence_has_an_outpost_a_main_line_and_a_reserve_that_counterattacks():
    g, side, sqs, obs = field(side_attacks=False)
    for ob in obs:
        report(g, side, ob, side)
    p = run(g, side)
    assert p["posture"] == "defend" and p["scheme"] == "defence in depth"
    roles = sorted(p["roles"][sq.id] for sq in sqs)
    assert roles == ["line", "line", "line", "outpost", "reserve"]
    # forward is toward the north, where they come from: the orchard is the outpost
    assert p["outpost"] == plan.ob_key(obs[0]) and p["main"] == plan.ob_key(obs[2])
    out = next(sq for sq in sqs if p["roles"][sq.id] == "outpost")
    assert out.rep["intent"]["mission"] == "screen" and out.order.obj == 0
    assert "north" in plan.brief(g, p)
    # the church is lost: the reserve goes straight back in
    report(g, side, obs[1], other_side(side))
    g.turn += 20
    p = run(g, side)
    res = next(sq for sq in sqs if p["roles"][sq.id] == "counter")
    assert res.order.kind == "attack" and res.order.obj == 1 and p["counter"] == plan.ob_key(obs[1])


def test_holding_the_ground_makes_a_beaten_enemy_give_up_the_sector():
    g, side, sqs, obs = field()
    for ob in obs:
        report(g, side, ob, side)
    e = enemy(g, 60, 52)
    e.squad.initial = 8                                    # what's left of a section
    run(g, side)
    assert e.squad.order.kind != "retreat"
    g.turn += plan.COLLAPSE_HOLD + 20
    run(g, side)
    assert e.squad.order.kind == "retreat"


def test_unbeaten_enemy_does_not_give_up():
    g, side, sqs, obs = field()
    for ob in obs:
        report(g, side, ob, side)
    e = enemy(g, 60, 52)
    run(g, side)
    g.turn += plan.COLLAPSE_HOLD + 20
    run(g, side)
    assert e.squad.order.kind != "retreat"


def test_the_player_is_told_his_part_but_gives_his_own_orders():
    g, side, sqs, obs = field()
    p = run(g, side)
    sq = leading(g, next(sq for sq in sqs if p["roles"][sq.id] == "main"))
    mine = sq.order
    g.turn += 20
    p = run(g, side)
    assert p["roles"][sq.id] == "main" and sq.order is mine
    text, pt = plan.for_player(g)
    entry = next(o for o in book(g) if o["key"] == "command")
    assert entry["text"] == text and entry["detail"]        # his part first; the whole plan is in the book (T)
    # ... and the arrow goes to a named place: the objective his part of it is about
    nav = navigation(g)
    assert nav[2] == pt[2] and place_at(g, nav[:2], 0) in obs


def test_soviet_attack_concentrates_and_has_no_supporting_attack():
    g, side, sqs, obs = field(nation="ussr")
    p = run(g, side)
    assert p["scheme"] == "concentrated" and p["fix"] is None
    assert "fix" not in p["roles"].values()


def test_a_meeting_engagement_goes_for_the_key_ground_and_the_withdrawn_stay_withdrawn():
    g, side, sqs, obs = field()
    g.attacker = None
    g.sector.control = None
    p = run(g, side)
    assert p["posture"] == "meeting" and p["main"] == plan.ob_key(obs[2])     # the hill
    mains = [sq for sq in sqs if p["roles"][sq.id] == "main"]
    assert mains and all(sq.order.kind == "attack" and sq.order.obj == 2 for sq in mains)
    plan.withdraw(g, side, plan.sector_key(g, 30, 30), sqs)
    g.turn += 20
    with patch("fow.command.low_on_ammo", return_value=False):
        commander.commander_update(g, side)                 # (no plan is made for ground given up)
    assert all(sq.order.kind == "retreat" for sq in sqs)
