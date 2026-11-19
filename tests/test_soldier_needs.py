"""Every man looks after himself: food, water, a dressing and sleep are part of the soldier AI (needs.py),
by the same rules for the other side, your own section, and you when your training has you."""
import os
import sys
import tempfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("FOW_HOME", tempfile.mkdtemp(prefix="fow_home_"))

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fow import ai as AI  # noqa: E402
from fow import jobs, needs, sleep, succession, sustain  # noqa: E402
from fow.entities import Item  # noqa: E402
from fow.game import Game  # noqa: E402


def _game(seed=3, role="rifleman"):
    g = Game("bocage44", "usa", role, seed=seed, setup={"battlefield": "standard", "seamless": False})
    for a in list(g.actors):                       # a quiet field: nobody to shoot at, nothing coming in
        if a.side != g.player.side and a.alive:
            a.body.dead = True
            g.kill(a, None)
    g.support.next_sortie = {k: 10 ** 9 for k in g.support.next_sortie}
    g.player.body.wounds.clear()                   # (some starts have him already hit: not what is tested here)
    return g


def _man(g, leader=False):
    return next(a for a in g.actors if a.side == g.player.side and not a.is_player and a.active and
                not a.downed and a.vehicle is None and a.squad is not None and not a.squad.player_led and
                (a.squad.leader is a) == leader and len(a.squad.members) >= 4)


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


def _rest(g, sq):
    """The section holding and settled: what garrison.tick asks before it sets a routine."""
    sq.state, sq.order.kind, sq.last_contact, sq.arrived = "hold", "hold", -999, True


def _count(a, tool):
    return sum(i.count for i in a.inv if i.t.tool == tool)


def test_a_hungry_thirsty_man_eats_and_drinks_from_his_own_kit_when_it_is_quiet():
    g = _game()
    a = _man(g)
    _strip(a)
    _give(a, "ration")
    _give(a, "canteen")
    a.squad.last_contact = -999
    a.ai["needs"] = dict(hunger=80., thirst=80., infection=0.)
    uses = a.find(lambda i: i.t.tool == "canteen").uses
    assert needs.act(g, a, [], a.squad) == 150
    assert a.find(lambda i: i.t.tool == "canteen").uses == uses - 1 and a.ai["needs"]["thirst"] < 20
    assert needs.act(g, a, [], a.squad) == 400
    assert _count(a, "ration") == 0 and a.ai["needs"]["hunger"] < 20
    t = g.__dict__["needs_tally"]
    assert t["drinks"] == 1 and t["meals"] == 1
    assert needs.act(g, a, [], a.squad) is None and "want" not in a.ai       # (fed: he is not asked again)


def test_nobody_eats_in_contact():
    g = _game()
    a = _man(g)
    _strip(a)
    _give(a, "ration")
    _give(a, "canteen")
    a.ai["needs"] = dict(hunger=90., thirst=90., infection=0.)
    enemy = object()
    a.squad.last_contact = -999
    assert needs.act(g, a, [enemy], a.squad, 30) is None          # somebody in sight
    a.squad.last_contact = g.turn - 10
    assert needs.act(g, a, [], a.squad) is None                   # the section was in it ten seconds ago
    a.squad.last_contact = -999
    a.suppression = 30
    assert needs.act(g, a, [], a.squad) is None                   # rounds coming in
    a.suppression = 0
    a.hit_turn = g.turn - 3
    assert needs.act(g, a, [], a.squad) is None                   # just hit
    assert _count(a, "ration") == 1


def test_the_soldier_ai_asks_only_the_men_who_want_something():
    """The gate: sustain.tick marks them once a minute; nobody else's kit is looked through."""
    g = _game()
    a = _man(g)
    _strip(a)
    a.add_item(Item("canteen"))
    _rest(g, a.squad)
    asked = []
    real = needs.act
    try:
        needs.act = lambda game, who, *rest, **kw: asked.append(who.id) or real(game, who, *rest, **kw)
        for o in g.actors:
            o.ai.pop("want", None)
            o.ai["needs"] = dict(hunger=0., thirst=0., infection=0.)
        for _ in range(6):
            AI.soldier_act(g, a)
        assert not asked
        a.ai["needs"]["thirst"] = 70.
        g.turn = 60 * (g.turn // 60 + 1)
        sustain.tick(g)
        assert a.ai.get("want") and sum(1 for o in g.actors if o.ai.get("want")) == 1
        for _ in range(6):
            g.turn += 1
            AI.soldier_act(g, a)
        assert asked and set(asked) == {a.id}
        assert a.ai["needs"]["thirst"] < 20
    finally:
        needs.act = real


def test_a_sentry_stays_at_his_post_and_a_man_off_duty_walks_back_to_the_dump():
    g = _game()
    a = _man(g)
    sq = a.squad
    _rest(g, sq)
    for o in sq.members:
        _strip(o)                                  # (nobody to ask)
    a.ai["needs"] = dict(hunger=75., thirst=20., infection=0.)
    m = g.map
    spot = next((x, y) for r in range(12, 30) for x, y in ((a.x + r, a.y), (a.x - r, a.y), (a.x, a.y + r),
                                                            (a.x, a.y - r)) if m.in_bounds(x, y) and m.walk[x, y])
    m.gen_positions = [r for r in (getattr(m, "gen_positions", None) or [])
                       if r.get("kind") not in ("depot", "food_depot", "hq")]
    m.gen_positions.append(dict(kind="depot", side=a.side, x=spot[0], y=spot[1]))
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
    g = _game()
    a = _man(g)
    sq = a.squad
    for o in sq.members:
        _strip(o)
    mate = next(o for o in sq.members if o is not a and o.active and not o.is_player)
    from fow.spawn import place
    m = g.map
    x, y = next((a.x + dx, a.y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                if (dx or dy) and m.walk[a.x + dx, a.y + dy] and g.soldier_at.get((a.x + dx, a.y + dy)) is None)
    g.remove_from_map(mate)
    place(g, mate, x, y, 1)
    _give(mate, "ration", 2)
    mate.ai["needs"] = dict(hunger=10., thirst=10., infection=0.)
    a.ai["needs"] = dict(hunger=80., thirst=10., infection=0.)
    sq.last_contact = -999
    assert needs.act(g, a, [], sq) == 200
    assert _count(a, "ration") == 1 and _count(mate, "ration") == 1
    assert needs.act(g, a, [], sq) == 400 and a.ai["needs"]["hunger"] < 20


def test_a_leader_feeds_his_man_before_himself():
    g = _game()
    ld = _man(g, leader=True)
    sq = ld.squad
    for o in sq.members:
        _strip(o)
    man = next(o for o in sq.members if o is not ld and o.active and not o.is_player)
    from fow.spawn import place
    m = g.map
    x, y = next((ld.x + dx, ld.y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                if (dx or dy) and m.walk[ld.x + dx, ld.y + dy] and g.soldier_at.get((ld.x + dx, ld.y + dy)) is None)
    g.remove_from_map(man)
    place(g, man, x, y, 1)
    _give(ld, "ration")
    ld.ai["needs"] = dict(hunger=60., thirst=0., infection=0.)
    man.ai["needs"] = dict(hunger=90., thirst=0., infection=0.)
    sq.last_contact = -999
    assert needs.act(g, ld, [], sq) == 200
    assert _count(ld, "ration") == 0 and _count(man, "ration") == 1


def test_an_exhausted_man_off_duty_sleeps_behind_a_sentry_and_wakes_for_fire():
    g = _game()
    a = _man(g)
    sq = a.squad
    _rest(g, sq)
    g.is_night = lambda: False
    a.fatigue = 90
    g.map.pos_cover[a.x, a.y] = 60
    a.ai["needs"] = dict(hunger=0., thirst=0., infection=0.)
    for o in sq.members:
        o.ai.pop("chore", None)
        if o is not a:
            o.ai["sleeping"] = dict(since=g.turn, stage=0, entered=g.turn, quality=.5, debt=0.)
    assert needs.act(g, a, [], sq) != 100 or not sleep.asleep(a)        # nobody awake: he stays up
    assert not sleep.asleep(a)
    sentry = next(o for o in sq.members if o is not a and o.active)
    sentry.ai.pop("sleeping")
    sentry.ai["chore"] = ("watch", g.turn + 500)
    a.ai.pop("need_next", None)
    a.fatigue = 90
    assert needs.act(g, a, [], sq) == 100 and sleep.asleep(a)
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
    g = _game()
    a = _man(g)
    g.is_night = lambda: False
    a.fatigue = 3
    a.ai["sleep_debt"] = 10.
    a.ai["sleeping"] = dict(since=g.turn - 2000, stage=1, entered=g.turn - 2000, quality=.5, debt=10.)
    sleep.act(g, a)
    assert not sleep.asleep(a)


def test_autopilot_runs_the_same_loop_and_puts_it_on_the_panel():
    g = _game()
    p = g.player
    _give(p, "canteen")
    p.ai["needs"] = dict(hunger=10., thirst=90., infection=0.)
    if p.squad is not None:
        p.squad.last_contact = -999
    succession.set_autopilot(g, True)
    seen = []
    real = needs.act
    try:
        needs.act = lambda game, who, *rest, **kw: seen.append((who, kw.get("tell"))) or real(game, who, *rest, **kw)
        c = jobs.act(g, p, [], p.squad, "hold", 999)
    finally:
        needs.act = real
    assert c == 150 and seen and seen[0][0] is p and seen[0][1] is not None
    assert g.__dict__["player_job"]["kind"] == "drink" and p.ai["needs"]["thirst"] < 20
    assert "needs_tally" not in g.__dict__ or not g.__dict__["needs_tally"].get("drinks")   # (yours aren't counted)
    # and under fire the same loop keeps his hands on his rifle
    p.ai["needs"]["thirst"] = 90.
    p.suppression = 40
    assert jobs._survival(g, p, [], 999) is None


def test_a_canteen_is_filled_at_a_well_and_by_the_cook():
    from fow import tiles as T
    g = _game()
    a = _man(g)
    _strip(a)
    can = _give(a, "canteen")
    can.uses = 1
    a.squad.last_contact = -999
    a.ai["needs"] = dict(hunger=0., thirst=50., infection=0.)
    m = g.map
    x, y = next((a.x + dx, a.y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                if (dx or dy) and g.soldier_at.get((a.x + dx, a.y + dy)) is None)
    m.t[x, y] = T.ID["well"]
    assert needs.act(g, a, [], a.squad) == 200 and can.uses == can.t.uses and a.ai["needs"]["thirst"] < 10
    # and a man with no canteen at all drinks there
    _strip(a)
    a.ai["needs"]["thirst"] = 80.
    a.ai.pop("need_next", None)
    assert needs.act(g, a, [], a.squad) == 200 and a.ai["needs"]["thirst"] < 10


def test_needs_start_somewhere_through_the_day_without_touching_the_dice():
    g = _game(seed=5)
    state = g.rng.getstate()
    vals = [needs.of(a) for a in g.actors if not a.is_player]
    assert g.rng.getstate() == state
    assert any(v["thirst"] > 40 for v in vals) and any(v["thirst"] < 10 for v in vals)
    assert all(0 <= v["hunger"] < 62 and 0 <= v["thirst"] < 60 for v in vals)
    assert needs.of(g.player) == dict(hunger=0., thirst=0., infection=0.) or g.player.ai.get("needs")
