"""Every man looks after himself: food, water, a dressing and sleep are part of the soldier AI (needs.py),
by the same rules for the other side, your own section, and you when your training has you."""
from scene import NEVER, field, post, section

from fow import ai as AI
from fow import jobs, needs, sleep, succession, sustain
from fow.entities import Item

FED = dict(hunger=0., thirst=0., infection=0.)


def _section(g, n=4):
    """A section of ours that is not yours, holding and settled, every man fed and watered: the leader
    first, then the rest in a row to his east."""
    sq = section(g, 30, 20, n)
    sq.state, sq.arrived, sq.last_contact = "hold", True, NEVER
    for a in sq.members:
        a.ai["needs"] = dict(FED)
    return sq


def _man(g, leader=False):
    """One of that section: its leader, or the man next to him."""
    sq = _section(g)
    return sq.leader if leader else sq.members[1]


def _strip(a, tools=("ration", "canteen")):
    for i in list(a.inv):
        if i.t.tool in tools:
            a.remove_item(i)


def _give(a, tid, n=1):
    """Into his kit, making room if the rig is full (most are: tools/ and the report say why)."""
    it = Item(tid, n)
    for junk in ("cigarettes", "shovel", "grenade", "mag", "clip"):
        if a.add_item(it) is not None:
            return it
        drop = next((i for i in a.inv if i.t.tool == junk or i.t.kind == junk), None)
        if drop is not None:
            a.remove_item(drop)
    if a.add_item(it) is None:                     # (a belt of one-cell pouches holds no canteen: a pack, then)
        assert a.add_item(Item("backpack")) is not None
        assert a.add_item(it) is not None, [(i.tid, i.where) for i in a.inv]
    return it


def _count(a, tool):
    return sum(i.count for i in a.inv if i.t.tool == tool)


def test_a_hungry_thirsty_man_eats_and_drinks_from_his_own_kit_when_it_is_quiet():
    g = field()
    a = _man(g)
    _strip(a)
    _give(a, "ration")
    can = _give(a, "canteen")
    a.ai["needs"] = dict(hunger=80., thirst=80., infection=0.)
    a.ai["want"] = True
    uses = can.uses
    assert needs.act(g, a, [], a.squad)
    assert can.uses == uses - 1 and a.ai["needs"]["thirst"] < needs.WANT
    assert needs.act(g, a, [], a.squad)
    assert _count(a, "ration") == 0 and a.ai["needs"]["hunger"] < needs.WANT
    t = g.__dict__["needs_tally"]
    assert t["drinks"] == 1 and t["meals"] == 1
    assert needs.act(g, a, [], a.squad) is None and "want" not in a.ai       # (fed: he is not asked again)


def test_nobody_eats_in_contact():
    g = field()
    a = _man(g)
    _strip(a)
    _give(a, "ration")
    _give(a, "canteen")
    a.ai["needs"] = dict(hunger=90., thirst=90., infection=0.)
    enemy = object()
    assert needs.act(g, a, [enemy], a.squad, 30) is None          # somebody in sight
    a.squad.last_contact = g.turn - 10
    assert needs.act(g, a, [], a.squad) is None                   # the section was in it ten seconds ago
    a.squad.last_contact = NEVER
    a.suppression = 30
    assert needs.act(g, a, [], a.squad) is None                   # rounds coming in
    a.suppression = 0
    a.hit_turn = g.turn - 3
    assert needs.act(g, a, [], a.squad) is None                   # just hit
    assert _count(a, "ration") == 1
    a.hit_turn = NEVER
    assert needs.act(g, a, [], a.squad)                           # and when it is quiet again, he does


def test_the_soldier_ai_asks_only_the_men_who_want_something(monkeypatch):
    """The gate: sustain.tick marks them once a minute; nobody else's kit is looked through."""
    g = field()
    a = _man(g)
    _strip(a)
    _give(a, "canteen")
    asked = []
    real = needs.act
    monkeypatch.setattr(needs, "act", lambda game, who, *rest, **kw: asked.append(who.id) or
                        real(game, who, *rest, **kw))
    for o in g.actors:
        o.ai.pop("want", None)
        o.ai["needs"] = dict(FED)
    for _ in range(6):
        for o in a.squad.members:
            AI.soldier_act(g, o)
    assert not asked
    a.ai["needs"]["thirst"] = 70.
    g.turn = 60 * (g.turn // 60 + 1)
    sustain.tick(g)
    assert [o for o in g.actors if o.ai.get("want")] == [a]
    for _ in range(6):
        g.turn += 1
        for o in a.squad.members:
            AI.soldier_act(g, o)
    assert asked and set(asked) == {a.id}
    assert a.ai["needs"]["thirst"] < needs.WANT


def test_a_sentry_stays_at_his_post_and_a_man_off_duty_walks_back_to_the_dump():
    g = field()
    a = _man(g)
    sq = a.squad
    for o in sq.members:
        _strip(o)                                  # (nobody to ask)
    a.ai["needs"] = dict(hunger=75., thirst=20., infection=0.)
    spot = (a.x, a.y + 25)                         # (a walk: he is not there in a dozen steps)
    post(g, "depot", *spot)
    a.ai["chore"] = ("watch", g.turn + 500)
    here = (a.x, a.y)
    assert needs.act(g, a, [], sq) is None and (a.x, a.y) == here       # on sentry: he does not leave it
    a.ai.pop("chore")
    a.ai.pop("need_next", None)
    d0 = max(abs(a.x - spot[0]), abs(a.y - spot[1]))
    for _ in range(12):
        a.ai.pop("need_next", None)
        needs.act(g, a, [], sq)
    assert max(abs(a.x - spot[0]), abs(a.y - spot[1])) < d0             # relieved, he goes for it
    # ... but not when the section is on the move
    sq.state, sq.order.kind = "advance", "attack"
    here = (a.x, a.y)
    a.ai.pop("need_next", None)
    a.ai.pop("need_on", None)
    assert needs.act(g, a, [], sq) is None and (a.x, a.y) == here


def test_a_man_with_nothing_asks_the_man_beside_him():
    g = field()
    a = _man(g)
    sq = a.squad
    for o in sq.members:
        _strip(o)
    mate = sq.members[2]                            # (the man at his elbow)
    a.ai["needs"] = dict(hunger=80., thirst=10., infection=0.)
    assert needs.act(g, a, [], sq) is None and _count(a, "ration") == 0     # nobody has any to spare
    a.ai.pop("need_next", None)
    _give(mate, "ration", 2)
    assert needs.act(g, a, [], sq)
    assert _count(a, "ration") == 1 and _count(mate, "ration") == 1
    assert needs.act(g, a, [], sq) and a.ai["needs"]["hunger"] < needs.WANT


def test_a_leader_feeds_his_man_before_himself():
    g = field()
    ld = _man(g, leader=True)
    sq = ld.squad
    for o in sq.members:
        _strip(o)
    man = sq.members[1]
    _give(ld, "ration")
    ld.ai["needs"] = dict(hunger=60., thirst=0., infection=0.)
    man.ai["needs"] = dict(hunger=90., thirst=0., infection=0.)
    assert needs.act(g, ld, [], sq)
    assert _count(ld, "ration") == 0 and _count(man, "ration") == 1
    assert ld.ai["needs"]["hunger"] == 60                              # (and he goes without)


def test_an_exhausted_man_off_duty_sleeps_behind_a_sentry_and_wakes_for_fire():
    g = field()                                     # (noon: it is the falling over that puts him down)
    a = _man(g)
    sq = a.squad
    a.fatigue = 90
    g.map.pos_cover[a.x, a.y] = 60
    for o in sq.members:
        if o is not a:
            o.ai["sleeping"] = dict(since=g.turn, stage=0, entered=g.turn, quality=.5, debt=0.)
    needs.act(g, a, [], sq)
    assert not sleep.asleep(a)                      # nobody awake: he stays up
    sentry = sq.members[2]
    sentry.ai.pop("sleeping")
    sentry.ai["chore"] = ("watch", g.turn + 500)
    a.ai.pop("need_next", None)
    a.fatigue = 90
    assert needs.act(g, a, [], sq) and sleep.asleep(a)
    assert g.__dict__["needs_tally"]["sleeps"] == 1
    # a sentry never beds down, however tired
    sentry.fatigue = 90
    g.map.pos_cover[sentry.x, sentry.y] = 60
    needs.act(g, sentry, [], sq)
    assert not sleep.asleep(sentry)
    # fire wakes him, through the ordinary soldier AI
    a.suppression = 60
    AI.soldier_act(g, a)
    assert not sleep.asleep(a)


def test_a_rested_man_gets_up_in_daylight():
    g = field()
    a = _man(g)
    a.fatigue = 3
    a.ai["sleep_debt"] = 10.
    a.ai["sleeping"] = dict(since=g.turn - 2000, stage=1, entered=g.turn - 2000, quality=.5, debt=10.)
    sleep.act(g, a)
    assert not sleep.asleep(a)


def test_autopilot_runs_the_same_loop_and_puts_it_on_the_panel(monkeypatch):
    g = field()
    p = g.player
    _strip(p)
    _give(p, "canteen")
    p.ai["needs"] = dict(hunger=10., thirst=90., infection=0.)
    p.squad.last_contact = NEVER
    succession.set_autopilot(g, True)
    seen = []
    real = needs.act
    monkeypatch.setattr(needs, "act", lambda game, who, *rest, **kw: seen.append((who, kw.get("tell"))) or
                        real(game, who, *rest, **kw))
    c = jobs.act(g, p, [], p.squad, "hold", 999)
    assert c and seen and seen[0][0] is p and seen[0][1] is not None
    assert g.__dict__["player_job"]["kind"] == "drink" and p.ai["needs"]["thirst"] < needs.WANT
    assert "needs_tally" not in g.__dict__ or not g.__dict__["needs_tally"].get("drinks")   # (yours aren't counted)
    # and under fire the same loop keeps his hands on his rifle
    p.ai["needs"]["thirst"] = 90.
    p.suppression = 40
    assert jobs._survival(g, p, [], 999) is None


def test_a_canteen_is_filled_at_a_well_and_by_the_cook():
    g = field()
    a = _man(g)
    _strip(a)
    can = _give(a, "canteen")
    can.uses = 0
    a.ai["needs"] = dict(hunger=0., thirst=50., infection=0.)
    assert needs.act(g, a, [], a.squad) is None and can.uses == 0       # dry, and nowhere to fill it
    a.ai.pop("need_next", None)
    g.map.set(a.x, a.y + 1, "well", refresh=True)
    assert needs.act(g, a, [], a.squad) and can.uses == can.t.uses and a.ai["needs"]["thirst"] < needs.WANT
    # and a man with no canteen at all drinks there
    _strip(a)
    a.ai["needs"]["thirst"] = 80.
    assert needs.act(g, a, [], a.squad) and a.ai["needs"]["thirst"] < needs.WANT
    # the dump, where the cook is, does as well as a well
    g.map.set(a.x, a.y + 1, "grass", refresh=True)
    post(g, "depot", a.x, a.y + 4)
    g.turn += 60                                    # (the dumps are looked up once a minute)
    can = _give(a, "canteen")
    can.uses = 0
    a.ai["needs"]["thirst"] = 50.
    assert needs.act(g, a, [], a.squad) and can.uses == can.t.uses and a.ai["needs"]["thirst"] < needs.WANT


def test_needs_start_somewhere_through_the_day_without_touching_the_dice():
    g = field()
    men = section(g, 20, 20, 12).members
    state = g.rng.getstate()
    vals = [needs.of(a) for a in men]
    assert g.rng.getstate() == state
    assert any(v["thirst"] > 40 for v in vals) and any(v["thirst"] < 10 for v in vals)
    assert all(0 <= v["hunger"] < 62 and 0 <= v["thirst"] < 60 for v in vals)
    assert needs.of(g.player) == FED                # (you start the way you say you do)
