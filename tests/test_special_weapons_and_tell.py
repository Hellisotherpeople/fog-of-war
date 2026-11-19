"""Special weapons used the way they were, and the picture-first look."""
from __future__ import annotations

import time
from unittest.mock import patch

import pytest
import tcod

from scene import FakeApp, field, man, play, vehicle
from fow import actions as A
from fow import ai
from fow.constants import SCREEN_H, SCREEN_W, other_side
from fow.entities import Item


@pytest.fixture
def pictures(monkeypatch):
    from fow import icons
    monkeypatch.setattr(icons, "ENABLED", True)
    monkeypatch.setattr(icons, "SHOW", True)


def grenade(p):
    """A No. 68 in his pack (a new pack: there is room, whatever he was issued)."""
    it = Item("no68")
    p.invent.slots["pack"] = Item("backpack")
    assert p.add_item(it) is not None
    return it


def fire(g, p, it, x, y):
    """Launched at (x, y) with the dice held: it flies true, and the fuse is a good one."""
    with patch.object(g.rng, "gauss", return_value=0.0), patch.object(g.rng, "random", return_value=0.99):
        return A.throw(g, p, it, x, y)


def test_rifle_grenade_is_launched_from_a_rifle():
    g = field()
    p = g.player
    rifle = Item("m1_garand")
    p.wield(rifle)
    it = grenade(p)
    before = p.ammo_count(rifle)
    assert fire(g, p, it, p.x + 15, p.y)
    assert any(e["kind"] == "tracer" and e.get("rocket") for e in g.effects)
    assert p.ammo_count(rifle) == before            # a grenade cup, not a bullet
    # it went off where it was sent, well out from the muzzle, not at the player's feet
    assert [(e["x"], e["y"]) for e in g.effects if e["kind"] == "explosion"] == [(p.x + 15, p.y)]


def test_rifle_grenade_too_close_does_not_arm():
    g = field()
    p = g.player
    p.wield(Item("m1_garand"))
    it = grenade(p)
    assert fire(g, p, it, p.x + 1, p.y)
    landed = next((i for i in g.map.items_at(p.x + 1, p.y) if i.tid == "no68"), None)
    assert landed is not None and (landed.data or {}).get("dud")
    assert not any(e["kind"] == "explosion" for e in g.effects)


def test_unlaunched_rifle_grenade_falls_short():
    g = field()
    p = g.player
    p.wield(Item("m1_garand"))
    far = A.throw_range(p, Item("no68"))
    p.weapon = None
    near = A.throw_range(p, Item("no68"))
    assert near < far


def test_assault_charge_goes_on_a_tank_alongside():
    g = field()
    p = g.player
    tank = vehicle(g, 30, 20, "pz4", side=other_side(p.side))
    mate = man(g, 30, 19, squad=p.squad)            # (hard against her flank)
    for old in list(mate.inv):
        mate.remove_item(old)
    assert ai.assault_tank(g, mate, [tank]) is None         # bare hands: nothing to put on her
    mate.ai.pop("assault_t", None)
    assert mate.add_item(Item("haft_hl")) is not None
    cost = ai.assault_tank(g, mate, [tank])
    assert cost
    assert any(e["item"].tid == "haft_hl" for e in g.explosives)
    assert (g.explosives[-1]["item"].data or {}).get("on_vehicle") == tank.id


def test_look_gives_a_face_and_holds_the_words_back(pictures):
    g = field()
    ps = play(g, tell="both", tell_dwell=60)        # the words are not due for a minute
    mate = man(g, g.player.x + 2, g.player.y, squad=g.player.squad)
    mate.body.hp["head"] = mate.body.max["head"] * 0.5
    ps.enter_mode("look", (mate.x, mate.y))
    pics = ps._look_pics(mate.x, mate.y, True, 2)
    assert pics and pics[0][0].startswith("face|")
    assert "blood" in pics[0][0]
    lines, title = ps.describe_tile(mate.x, mate.y)
    assert len(lines) > 1
    short, _t = ps.essential(lines, title)
    assert len(short) < len(lines)
    assert not ps.look_words_due(time.monotonic())


def test_pictures_mode_drops_the_prose_words_mode_keeps_it():
    ps = play(field(), tell="pictures")
    assert not ps.look_words_due(time.monotonic() - 10)
    ps.app.settings["tell"] = "words"
    assert ps.look_words_due(time.monotonic())


def test_ground_look_has_a_picture_and_mark_warning_survives(pictures):
    g = field()
    ps = play(g)
    p = g.player
    pics = ps._look_pics(p.x + 1, p.y, True, 0)     # (bare grass beside you)
    assert pics and pics[0][0].startswith("ground|")
    lines = [("Here: Mk 2 fragmentation grenade", (200, 190, 150)), ("Some long prose about grass.", (1, 1, 1))]
    short, _t = ps.essential(lines, None)
    assert short and short[0][0].startswith("Here:")


def test_title_menu_never_runs_into_the_quote():
    from fow.ui import MainMenuState
    app = FakeApp()
    st = MainMenuState(app)
    con = tcod.console.Console(SCREEN_W, SCREEN_H, order="F")
    st.render(con)
    rows = list(st.item_rows)
    assert rows, "the menu is drawn"
    for y in rows:
        # the menu column is 52 wide from x=6; the quote box's left border is at 63 and nothing meets it
        assert "".join(chr(c) for c in con.ch[6:58, y]).strip()
        assert all(chr(c) == " " for c in con.ch[58:63, y])


def test_a_sprite_painted_while_the_preloader_moves_on_reaches_the_live_atlas():
    from fow.sprites import SpriteBank
    b = SpriteBank()
    small = b.build(8)
    live = b.build(14)                       # the game's own size
    before = b.next_cp
    cp = b.soldier("usa", "rifleman", 0)     # painted after both atlases exist
    assert cp == before
    assert small[cp] is not None and live[cp] is not None
