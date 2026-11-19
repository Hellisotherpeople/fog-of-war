"""Battle drills, theatre politics, the after-action trace, camps and rebinding."""
from __future__ import annotations

from unittest.mock import patch

from scene import Game, enemy, field, man, post, put, section, turns

from fow import afteraction, camp, doctrine, politics, quotes
from fow.body import Wound
from fow.entities import Item


def test_drills_follow_nation_and_training():
    g = field(theatre="kursk43", nation="germany", rank=4)
    g.player.skills["leadership"] = 9.0
    sq = section(g, 20, 20)
    sq.leader.skills["leadership"] = 9.0
    taught = [key for _label, key, _ok, _why in doctrine.menu(g, [sq])]
    assert "schwerpunkt" in taught and "maskirovka" not in taught       # (the Red Army's, not theirs)
    assert doctrine.available(g, [sq], "schwerpunkt")[0]
    assert not doctrine.available(g, [sq], "maskirovka")[0]
    o = doctrine.make(g, "schwerpunkt", (g.player.x + 5, g.player.y), sq)
    assert o.drill == "schwerpunkt" and o.mod.get("fire", 0) > 1
    g.player.skills["leadership"] = 1.0
    sq.leader.skills["leadership"] = 1.0
    assert not doctrine.available(g, [sq], "schwerpunkt")[0]


def test_follow_me_is_a_drill_and_marks_the_order():
    g = field()
    sq = g.player.squad
    sent, _ = g.command.issue(g, [sq], "follow", drill="follow_me")
    assert sent
    assert sq.order.drill == "follow_me"


def test_politics_only_for_generals_and_defiance_costs():
    g = field()
    politics.start(g)
    assert not politics.active(g)
    g.player.rank = 18
    politics.start(g)
    assert politics.active(g)
    credit = g.politics["credit"]
    politics.defy(g)
    assert g.politics["credit"] < credit and g.politics["defiance"] == 1


def test_afteraction_reports_the_decision_and_advice():
    g = field()
    p = g.player
    turns(g, 3)
    assert len(g.trace) == 3                        # (a second of him is kept every turn)
    quiet = afteraction.report(g, None)
    nothing_to_say = list(g.death_advice)
    # Behind something; then out of it; then hit in the open.
    g.trace.clear()
    g.map.pos_cover[p.x, p.y] = 60
    afteraction.sample(g)
    g.turn += 5
    put(g, p, p.x + 1, p.y)
    afteraction.sample(g)
    g.turn += 5
    p.body.wounds.append(Wound("l_arm", 0.1, "gunshot"))
    afteraction.sample(g)
    story = afteraction.report(g, None)
    assert len(story) == len(quiet) + 2             # leaving cover, and the hit
    assert [ago for ago, _t, _k in story[:-1]] == [5, 0]            # in the order it happened
    assert all(kind == "fact" for _a, _t, kind in story)
    assert g.death_advice and g.death_advice != nothing_to_say


def test_camp_builds_and_events_change_the_ledger():
    g = Game("bocage44", "germany", "rifleman", seed=4,
             setup={"battlefield": "standard", "scenario": "camp"})
    c = g.__dict__["camp"]
    assert c["prisoners"] >= 10
    camp.resolve(g, "hard")
    assert c["labour"] > 0
    camp.resolve(g, "select")
    assert c["dead"] >= 1
    assert (g.__dict__.get("atrocities") or {}).get("counts")


def test_legacy_projects_from_the_record():
    from fow import legacy
    g = field()
    nothing = legacy.project(g)
    g.stats["civilian_deaths"] = 2
    g.stats["objectives"] = 1
    new = [line for line in legacy.project(g) if line not in nothing]
    assert sorted(tone for _t, tone in new) == ["bad", "good"]         # the dead civilians, and the ground taken
    assert all(len(t) > 20 for t, _ in new)


def test_heroism_steadies_and_officer_surrender_shakes():
    from fow import heroism
    g = field(nation="germany")
    p = g.player
    a = man(g, p.x + 2, p.y, squad=p.squad)
    b = man(g, p.x + 4, p.y, squad=p.squad)
    b.morale, b.suppression = 50, 30
    heroism.brave(g, a, "rescue")
    assert b.morale > 50 and b.suppression < 30
    a.rank = 10
    b.morale = 50
    g.surrender(a)
    assert a.state == "surrendered" and b.morale < 50


def test_interrogation_gives_papers_and_plans():
    from fow import interrogation
    g = field()
    p = g.player
    en = enemy(g, p.x + 1, p.y, rank=10)
    their_gun = post(g, "mg", 30, 20, side=en.side)
    g.surrender(en)
    en.ai["captor"] = p.id
    en.ai["searched"] = True
    p.skills["languages"] = 9
    p.invent.slots["pack"] = Item("backpack")       # (somewhere to put the map)

    class PS:
        game = g

        def act(self, c):
            self.cost = c
    ps = PS()
    with patch.object(g.rng, "random", return_value=0.0):          # (he talks every time he is asked)
        interrogation._do(ps, en, "ask")
        assert "positions" in en.ai["interrogation"]["gave"]
        assert any((c.x, c.y) == (their_gun["x"], their_gun["y"]) for c in g.brains[p.side].contacts.values())
        interrogation._do(ps, en, "ask")
    assert "map" in en.ai["interrogation"]["gave"]
    assert any(i.tid == "marked_map" for i in p.inv) and ps.cost > 0


def test_pow_interrogation_buys_treatment():
    from fow.ui import POWState
    from scene import FakeApp
    g = field()
    g.pow = dict(camp="Stalag VIIA", day=3, food=40, weak=2, sick=0, rations=0.55, death=0.001, parcels=False)
    st = POWState(FakeApp(), g, None)
    st._answered("name")
    assert g.pow["food"] == 40 and not g.pow.get("cooperated")        # name, rank and number buys nothing
    st._answered("all")
    assert g.pow["food"] > 40 and g.pow["cooperated"] == 1


def test_translation_default_friendlies_and_language_for_enemies(monkeypatch):
    from fow import speechdir, translate as tr
    monkeypatch.setattr(speechdir, "ENABLED", False)        # (the director thins a line shouted twice: not the subject)
    g = field()
    p = g.player
    us = man(g, p.x + 1, p.y)
    ger = enemy(g, p.x + 6, p.y, nation="germany")
    tr.ACTIVE_SIDE, tr.ACTIVE_MODE, tr.PLAYER = "usa", "own", p
    p.skills["languages"] = 0.5
    tr._UNDERSTOOD.clear()
    try:
        ger.say("Handgranate!", g.turn)
        assert ger.shout[0] == "Handgranate!"
        us.say("Grenade!", g.turn)
        assert us.shout[0] == "Grenade!"
        tr.ACTIVE_MODE = "all"
        ger.say("Handgranate!", g.turn)
        assert "Handgranate! / Grenade!" == ger.shout[0]
        assert ger.spoken[3] is True
    finally:
        tr.ACTIVE_MODE, tr.ACTIVE_SIDE, tr.PLAYER = "own", None, None


def test_rumination_uses_the_actual_fight():
    from fow import rumination
    g = field()
    g.clock = 300
    assert rumination.numbers(g) == []              # (five quiet minutes: nothing to weigh)
    g.clock = 3600
    g.player.stats["shots"] = 200
    lines = rumination.numbers(g)
    assert lines and "200" in lines[0] and "60" in lines[0]            # his rounds and his hour, not a stock line
    assert rumination.why(g)


def test_quotes_match_the_cause():
    g = field()
    shelled = {text for tags, text, _who, _bio in quotes.Q if "artillery" in tags}
    assert shelled

    class Dial:                                     # (every point of the draw in turn: the share, with no luck in it)
        def __init__(self, at):
            self.random = lambda: at

    def share(cause):
        g.player.body.cause = cause
        return sum(quotes.pick(g, Dial(i / 1000))[0] in shelled for i in range(1000)) / 1000
    text, who, bio = quotes.pick(g)
    assert text and who and bio
    assert share("shell fragments") > 1.5 * share("") > 0


def test_keybind_capture_writes_and_persists():
    from fow.ui import Key, KeybindState
    from fow.settings import Settings

    class App:
        def __init__(self):
            self.settings = Settings()

        def pop(self):
            pass

    app = App()
    ks = KeybindState(app)
    ks.sel = next(i for i, (a, _l) in enumerate(ks.lines) if a == "crouch")
    ks.on_key(Key(sym=13))
    ks.on_key(Key(char="v"))
    assert app.settings["keymap"]["crouch"] == "v"


def test_keybinds_swap_and_remap():
    from fow import keybinds
    st = {}
    keybinds.bind(st, "crouch", "V")
    assert keybinds.remap(st, "V") == "c"
    # V belonged to nearby; it has been swapped to crouch's old key
    assert st["keymap"]["nearby"] == "c"
    keybinds.reset(st)
    assert keybinds.remap(st, "v") == "v"
