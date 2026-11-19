"""More of the war: the added arms, SS formations, historical sites, tableaux and the drill."""
from __future__ import annotations

from scene import Game, field, play

from fow import icons
from fow.data.items import ITEMS
from fow.data.notable import NOTABLE
from fow.entities import Item


def test_late_war_arms_exist_and_draw():
    for tid in ("avt40", "dt29", "mp41r", "stg45", "type2_smg", "mas40", "m1917_enfield"):
        assert tid in ITEMS
        assert icons.item_key(Item(tid))


def test_ss_formations_are_their_own_service():
    for k in ("de_lssah", "de_hj", "de_dasreich", "de_char"):
        assert NOTABLE[k]["service"] == "ss"
    g = field(nation="germany", scenario="front", service="army", unit="notable:de_hj")
    assert g.player.service == "ss"                     # (the formation decides it, whatever was asked for)
    assert NOTABLE["de_hj"]["div"] in g.player.unit


def test_historical_sites_and_tableaux_build():
    from fow import landmarks, tableaux
    from fow.data.history import SITES
    from fow.mapgen import Gen
    gen = Gen(dict(seed=4, w=90, h=70, biome="farmland", climate="summer", theatre="bocage44", lang="fr"))
    site = SITES["bocage44"][0]
    assert landmarks.historical(gen, site)
    assert any(r.get("kind") == "history" and r.get("note") for r in gen.positions)
    assert any(name == site["name"] for name, *_ in gen.poi)
    from fow import tiles as T
    assert any(m == T.ID["marker"] for m in gen.m.t.ravel())
    gen2 = Gen(dict(seed=5, w=90, h=70, biome="factory", climate="summer", theatre="kursk43", lang="ru"))
    tableaux.place(gen2)
    assert gen2.poi or gen2.m.__dict__.get("parked")


def test_drill_runs_its_lessons():
    g = Game("bocage44", "usa", "rifleman", seed=7,
             setup={"battlefield": "standard", "scenario": "drill", "drill": "basic", "service": "army"})
    ps = play(g)
    p, d = g.player, g.drill
    assert g.setup.get("seamless") is False
    assert len([a for a in g.actors if a.ai.get("drill_target")]) == 3
    assert len([a for a in g.actors if a.side != p.side]) == 3
    g.map.pos_cover[p.x, p.y] = 60
    p.stance = 1
    d.update(ps)                       # on the bags, crouched
    p.peek = (1, 0)
    d.update(ps)
    p.x, p.y = d.marker
    d.update(ps)                       # at the marker
    ps.mode = "look"
    d.update(ps)
    p.weapon = Item("m1_garand")
    d.update(ps)
    g.stats["drill_shots"] = 3
    d.update(ps)
    g.stats["drill_reloads"] = 1
    d.update(ps)
    p.stance = 2
    d.update(ps)                       # the crawl step remembers where it started
    p.x += 2
    d.update(ps)
    assert p.body.wounds
    g.stats["drill_bandages"] = 1
    d.update(ps)
    g.stats["drill_buddy"] = 1
    d.update(ps)
    g.stats["drill_smokes"] = 1
    d.update(ps)
    ps.inv_screen = object()
    d.update(ps)
    ps.inv_screen = None
    g.drill_map = True
    d.update(ps)
    target = next(a for a in g.actors if a.ai.get("drill_target"))      # (three of them stand there: counted above)
    p.x, p.y = target.x, target.y
    d.update(ps)
    assert d.done and ps.popups


def test_drill_role_trial_has_its_own_lesson():
    g = Game("bocage44", "usa", "medic", seed=8,
             setup={"battlefield": "standard", "scenario": "drill", "drill": "role", "service": "army"})
    from fow.drill import BASIC, ROLE_TRIALS
    lessons = [text for text, _check in g.drill.steps]
    assert len(lessons) == len(BASIC) + len(ROLE_TRIALS["medic"])
    assert all(text in lessons for text, _check, _stage in ROLE_TRIALS["medic"])
