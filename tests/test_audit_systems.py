"""Regressions from the systems audit: the lull, the garrison routine, sleep, relief, errands and tasks.

    python tests/test_audit_systems.py
"""
from __future__ import annotations

from unittest.mock import patch

from test_smoke import Game
from test_squadcare import scene, kit, index, hurt
from fow import ai as AI, consolidate as CO, garrison as GA, rear_cycle as RC, sleep as SL, squadcare as SC
from fow import tasks as TK
from fow.ammo import spare_rounds
from fow.entities import Actor, Item, make_corpse


def more(g, sq, n, x0=6, y0=14, ammo=2):
    out = []
    for i in range(n):
        a = Actor('usa', 'rifleman', 0, f'Private N{i}', x0 + i, y0)
        kit(a, ammo=ammo)
        a.squad = sq
        sq.members.append(a)
        g.actors.append(a)
        out.append(a)
    index(g)
    return out


def lull(g, sq):
    rec = dict(since=g.turn, until=g.turn + CO.LENGTH, sq=sq.id)
    CO.state(g)[sq.id] = rec
    sq.rep["consolidate"] = rec
    return rec


def body(g, x, y, side, nation='usa', items=()):
    dead = Actor(nation, 'rifleman', 0, 'Private Gone', x, y)
    dead.side = side
    kit(dead)
    for it in items:
        assert dead.add_item(it) is not None
    dead.body.dead = True
    g.map.add_item(x, y, make_corpse(dead))
    return dead


def away(g):
    g.player.x, g.player.y = 40, 40
    index(g)


def test_lull_takes_a_tag_off_a_body_on_the_ground():
    # The dead are corpses on the map, not actors: the tags chore looked for them among the living.
    g, sq, lead, helper = scene()
    away(g)
    body(g, 10, 12, lead.side, items=[Item('dogtags')])
    CO.begin(g, sq)
    assert helper.ai["after"][0] == "tags"
    for _ in range(12):
        helper.moves = 100
        CO.act(g, helper, [], sq)
        g.turn += 1
        index(g)
        if helper.ai["after"][0] != "tags":
            break
    assert any(i.t.tool == "dogtags" for i in helper.inv)
    assert helper.ai["after"][0] == "ammo"


def test_lull_ammo_chore_does_not_stand_over_a_man_it_cannot_supply():
    g, sq, lead, helper = scene()
    away(g)
    lead.invent.slots['primary'] = lead.weapon = Item('m1_garand')       # short, and nothing of the helper's fits
    lull(g, sq)
    helper.ai["after"] = ("ammo", g.turn + 300)
    before = spare_rounds(helper, helper.weapon)
    assert CO.act(g, helper, [], sq) is None
    assert spare_rounds(helper, helper.weapon) == before


def test_player_order_ends_the_lull_and_stale_chores_are_dropped():
    g, sq, lead, helper = scene()
    lull(g, sq)
    helper.ai["after"] = ("watch", g.turn + 300)
    assert CO.act(g, helper, [], sq) == 100
    g.turn += 5
    sq.order = AI.Order("assault", target=(30, 12), issued=g.turn, src="player")
    assert CO.act(g, helper, [], sq) is None
    assert helper.ai.get("after") is None and CO.state(g).get(sq.id) is None
    # a man carrying a chore from a lull his section isn't in
    helper.ai["after"] = ("watch", g.turn + 300)
    assert CO.act(g, helper, [], sq) is None and helper.ai.get("after") is None


def test_sentry_with_an_enemy_in_sight_is_not_held_by_his_chore():
    g, sq, lead, helper = scene()
    for kind in ("watch", "rest", "range"):
        helper.ai["chore"] = (kind, g.turn + 120)
        assert GA.act(g, helper, sq, [object()]) is None


def test_garrison_only_tops_up_a_mate_who_is_short():
    g, sq, lead, helper = scene()
    third = more(g, sq, 1, ammo=4)[0]
    assert not GA._spare(g, helper, third)             # both have full pouches: nothing to pass
    for it in [i for i in third.inv if i.t.kind == "mag"][1:]:
        third.remove_item(it)
    assert GA._spare(g, helper, third)


def test_sleepers_are_woken_for_sentry_and_for_orders():
    g, sq, lead, helper = scene()
    men = more(g, sq, 3)
    g.clock = 2 * 3600
    g._daylight_cache = g._moon_cache = None
    away(g)
    sq.last_contact = -999
    for m in sq.members:
        assert SL.begin(g, m)
    GA.assign(g, sq)
    sentries = [m for m in sq.members if m.ai.get("chore", ("",))[0] == "watch"]
    assert sentries and not any(SL.asleep(m) for m in sentries)
    for m in sq.members:
        SL.begin(g, m)
    sq.order = AI.Order("attack", target=(30, 12), issued=g.turn)
    sq.state = "advance"
    g.turn = 300
    GA.tick(g)
    assert not any(SL.asleep(m) for m in sq.members)
    assert men


def test_enemy_soldier_can_sleep_with_his_own_side_about():
    g, sq, lead, helper = scene()
    foe = Actor('germany', 'rifleman', 0, 'Schmidt', 16, 12)
    foe.side = 'axis' if g.player.side == 'allies' else 'allies'
    kit(foe)
    g.actors.append(foe)
    index(g)
    with patch.object(g, 'seen_enemies', return_value=[foe]):
        assert SL.can(g, foe)[0]                       # (what you can see of his side is not his enemy)
        assert not SL.can(g, g.player)[0]


def test_relief_needs_another_section_and_the_rest_runs_out():
    g, sq, lead, helper = scene()
    more(g, sq, 3)
    sq.initial, sq.morale, sq.last_contact = 12, 60, g.turn - 1000
    order = sq.order
    RC.rotate(g)
    assert sq.order is order and "relieved_by" not in sq.rep      # five tired men don't relieve themselves
    fresh = AI.Squad(lead.side, 'usa', 'rifle', 'Fresh section')
    fresh.order = AI.Order('hold', target=(20, 30))
    fresh.initial, fresh.last_contact = 8, g.turn - 1000
    more(g, fresh, 8, x0=20, y0=30)
    fresh.leader = fresh.members[0]
    g.squads.append(fresh)
    RC.rotate(g)
    assert sq.rep.get("relieved_by") == fresh.id
    assert sq.order.kind == "move" and max(abs(sq.order.target[0] - 23), abs(sq.order.target[1] - 30)) <= 4
    assert RC._resting(g, sq) and RC._resting(g, fresh)
    g.turn += RC.ROTATE_REST + 1
    assert not RC._resting(g, sq) and not RC._resting(g, fresh)


def test_sleeping_man_is_not_sent_on_an_errand():
    g, sq, lead, helper = scene(dressings=3)
    hurt(g.player, 2.0)
    helper.ai["sleeping"] = dict(since=g.turn, stage=0, entered=g.turn, quality=.5, debt=0.)
    assert not SC.available(helper, sq)
    SC.dispatch(g, sq)
    assert helper.ai.get("support_job") is None


def test_prisoner_who_cannot_walk_is_not_given_an_escort():
    g, sq, lead, helper = scene()
    pw = Actor('germany', 'rifleman', 0, 'Gefreiter Braun', 8, 13)
    pw.side = 'axis' if g.player.side == 'allies' else 'allies'
    pw.state = 'surrendered'
    pw.body.hp['l_leg'] = 0
    g.actors.append(pw)
    index(g)
    assert TK.available(g, sq, lead.pos)["prisoners"][0] == 0
    TK.assign(g, sq, "prisoners", by=g.player)
    for _ in range(4):
        if sq.__dict__.get("task") is None:
            break
        TK.act(g, helper, [], sq)
    assert helper.ai.get("escort_prisoner") is None and pw.ai.get("captor") is None


def test_task_wakes_the_section():
    g, sq, lead, helper = scene()
    helper.ai["sleeping"] = dict(since=g.turn, stage=0, entered=g.turn, quality=.5, debt=0.)
    TK.assign(g, sq, "ammo", by=g.player)
    assert not SL.asleep(helper)


def test_order_of_battle_builds_when_the_field_is_not_one_of_your_sectors():
    g = Game('bocage44', 'usa', seed=3, setup={'battlefield': 'standard', 'rank': 13})
    ob = g.__dict__.get("oob")
    assert ob is not None and ob.root is not None
    import fow.oob as OB
    with patch.object(ob, 'local_battalion', return_value=None), patch.object(OB, 'update'):
        g.command.organise(g)                           # (was an UnboundLocalError: `del st`)
    assert g.command.billet is not None


def test_renown_says_each_stage_once_and_keeps_it():
    from fow import renown as RN
    g, sq, lead, helper = scene()
    said = []
    with patch.object(g, 'msg', side_effect=lambda text, *a, **k: said.append(text)):
        for _ in range(20):
            RN.event(g, "kill")
    st = RN.state(g)
    assert st["stage"] == RN.stage(g) == "named" and st["nick"]
    assert said.count(RN.WORDS["noticed"]) == 1                 # (it used to come round again after "named")


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
