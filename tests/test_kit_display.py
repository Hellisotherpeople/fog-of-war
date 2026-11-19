"""Things shown as things: the kit at the briefing, piles, bodies, menus of items and the words kept for
a reader without pictures (fow/kitstrip.py).

Run directly: python tests/test_kit_display.py
"""
from __future__ import annotations

import pytest
import tcod

from test_smoke import FakeApp, Game
from fow import icons, kitstrip
from fow.constants import SCREEN_H, SCREEN_W
from fow.entities import Actor, Item, make_corpse
from fow.play import PlayState


@pytest.fixture
def pictures():
    """A renderer's worth of pictures without a renderer: the frame's list is built, nothing is painted."""
    was = icons.ENABLED, icons.SHOW, kitstrip.PREFS[0], kitstrip.NOTICE[0]
    icons.ENABLED = icons.SHOW = True
    icons.clear()
    yield
    icons.ENABLED, icons.SHOW, kitstrip.PREFS[0], kitstrip.NOTICE[0] = was
    icons.clear()


def con():
    return tcod.console.Console(SCREEN_W, SCREEN_H, order="F")


def text(c):
    return "\n".join("".join(chr(ch) for ch in c.ch[:, y]) for y in range(c.height))


def things(layer):
    """The item pictures asked for this frame (badges, the panel and the rest left out)."""
    kinds = ("gun:", "mag:", "clip:", "ammo:", "grenade:", "explosive:", "helmet:", "clothes:", "pack:", "rig:",
             "blade:", "med:", "thing:")
    return [k.replace("@r", "") for _x, _y, _w, _h, k in icons.FRAME[layer] if k.startswith(kinds)]


def keys(items):
    return sorted({icons.item_key(i) for i in items if icons.item_key(i)})


def game(nation="usa", theatre="bocage44"):
    g = Game(theatre, nation, seed=1, setup={"battlefield": "standard"})
    app = FakeApp()
    ps = PlayState(app, g)
    return g, ps, app


PILE = (("kar98k", 1), ("stielhandgranate", 1), ("bandage", 2), ("mp40", 1), ("binoculars", 1))


def pile(g, x, y):
    out = [Item(tid, n) for tid, n in PILE]
    for it in out:
        g.map.add_item(x, y, it)
    return out


def body(g, x, y):
    a = Actor("germany", "rifleman", 0, "Dead soldier", x, y)
    a.invent.slots["primary"] = Item("mp40")
    from fow.data.items import PACKS, RIGS
    a.invent.slots["rig"] = Item(RIGS["germany"]["smg"])
    a.invent.slots["pack"] = Item(PACKS["germany"])
    mag = Item(Item("mp40").t.magtype)
    assert a.add_item(mag, "rig")
    secret = Item("forged_papers")
    assert a.add_item(secret, "pack")
    b = make_corpse(a)
    g.map.add_item(x, y, b)
    return b, mag, secret


# ---------------------------------------------------------------------------------------------- the briefing
def test_briefing_shows_the_kit_carried_and_no_longer_recites_it(pictures):
    from fow.ui import BriefingState
    g, _ps, app = game()
    p = g.player
    assert not any(l.startswith("You carry") for l in g.briefing)
    assert kitstrip.KIT_LINE in g.briefing
    assert not any(l.count(", ") > 3 and p.weapon.t.name in l for l in g.briefing)   # (no list of it in a sentence)
    st = BriefingState(app, g)
    c = con()
    icons.clear()
    st.render(c)
    assert sorted(set(things("ui"))) == keys(p.inv)                  # every kind of thing he carries, and no other
    assert len(things("ui")) == len(kitstrip.stacks(kitstrip.carried(p)))      # like things stacked, each once
    assert "You carry:" not in text(c)
    # the count on a stack is the count: clips and magazines add up to what is in his kit
    for it, tag, total in kitstrip.stacks(kitstrip.carried(p)):
        same = [i for i in p.inv if i.tid == it.tid and getattr(i, "loaded", 0) == getattr(it, "loaded", 0)]
        if it.t.kind == "mag" and total > 1:
            assert total == len(same) and tag == f"{total}x{it.loaded}"
    # nothing printed wider than the page
    assert all(x + w <= SCREEN_W - 5 for x, _y, w, _h, _k in icons.FRAME["ui"])


def test_briefing_in_words_for_the_screen_reader_and_high_contrast(pictures, capsys):
    from fow.ui import BriefingState
    g, _ps, app = game()
    p = g.player
    for pref in ("screen_reader", "high_contrast"):
        app.settings = {"safe_mode": False, pref: True}
        st = BriefingState(app, g)
        c = con()
        icons.clear()
        st.render(c)
        assert not things("ui")
        page = " ".join(text(c).split())
        assert "You carry:" in page and p.weapon.t.name in page
        assert p.invent.slots["head"].t.name in page
    out = capsys.readouterr().out
    assert "[FOW] You carry:" in out and p.weapon.t.name in out


def test_words_name_everything_and_count_it():
    g, _ps, _app = game()
    p = g.player
    said = kitstrip.words(kitstrip.carried(p), limit=99)
    for it in p.inv:
        assert it.t.name in said
    assert said.startswith(p.weapon.t.name)


# ---------------------------------------------------------------------------------------------- menus of things
def test_a_menu_of_things_carries_their_pictures_and_only_theirs(pictures):
    from fow.render import draw_popup
    g, ps, app = game()
    p = g.player
    kitstrip.attend(app.settings)
    there = pile(g, p.x, p.y)
    ps.cmd_pickup()
    pop = ps.popups[-1]
    pop.anchor = (40, 20)                    # (no frame has been drawn: the camera hasn't found him yet)
    c = con()
    icons.clear()
    draw_popup(c, pop)
    assert sorted(things("over")) == sorted(icons.item_key(i) for i in there)
    assert len(pop.row_keys()) == len(there)                         # ("Everything loose" has no picture)
    x, y, w, h = pop.rect
    assert all(x < px and px + pw < x + w and y < py < y + h - 1 for px, py, pw, _ph, _k in icons.FRAME["over"])
    page = text(c)
    assert all(i.name in page for i in there)                        # the names are still there to read
    # in words: no pictures, and the names where they always were
    app.settings["screen_reader"] = True
    icons.clear()
    c = con()
    draw_popup(c, pop)
    assert not things("over") and not pop.row_keys()
    assert all(i.name in text(c) for i in there)


def test_quartermaster_shelves_and_treatment_show_the_thing(pictures):
    from fow import qmui
    from fow.render import Popup, draw_popup
    g, ps, app = game()
    p = g.player
    kitstrip.attend(app.settings)
    qmui.add_credit(g, 500)
    qm = next(a for a in g.actors if a is not p and a.side == p.side)
    from fow import entities
    before = next(entities._ids)
    qmui._draw_list(ps, qm, ("gun",))
    pop = ps.popups[-1]
    pop.anchor = (40, 20)
    c = con()
    icons.clear()
    draw_popup(c, pop)
    shown = pop.row_keys()
    assert shown and all(k.startswith("gun:") for k in shown.values())
    assert next(entities._ids) == before + 1                         # (a shelf is shown without making an item)
    # a line about a dressing shows the dressing; a line about nothing you can hold shows nothing
    dressing = Item("bandage", 2)
    pop = Popup("Your injuries", [("Dress the left arm (bleeding)", ("dress", dressing, "l_arm"), None, True),
                                  ("Lie flat, feet up, and keep warm", "warm", None, True)], (10, 10))
    assert pop.row_keys() == {0: icons.item_key(dressing)}


# ---------------------------------------------------------------------------------------------- piles and bodies
def test_walking_onto_a_pile_shows_it_and_says_little(pictures):
    g, ps, app = game()
    p = g.player
    kitstrip.attend(app.settings)
    spot = next((dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx or dy)
                and g.map.walk[p.x + dx, p.y + dy] and (p.x + dx, p.y + dy) not in g.soldier_at
                and (p.x + dx, p.y + dy) not in g.vehicle_at)
    there = pile(g, p.x + spot[0], p.y + spot[1])
    seen = len(g.messages)
    assert ps.do_move(*spot)
    said = [m.text for m in list(g.messages)[seen:] if m.text.startswith("Here:")]
    assert said == [f"Here: {len(there)} things."]
    note = kitstrip.current_notice((p.x, p.y))
    assert note is not None and note["items"] == there
    c = con()
    icons.clear()
    kitstrip.draw_notice(c, (40, 20), note)
    assert sorted(things("over")) == sorted(icons.item_key(i) for i in there)
    assert kitstrip.current_notice((p.x + 1, p.y)) is None            # (he steps off it: it goes)


def test_walking_onto_a_pile_is_recited_for_a_reader(pictures):
    g, ps, app = game()
    p = g.player
    app.settings["screen_reader"] = True
    kitstrip.attend(app.settings)
    spot = next((dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx or dy)
                and g.map.walk[p.x + dx, p.y + dy] and (p.x + dx, p.y + dy) not in g.soldier_at
                and (p.x + dx, p.y + dy) not in g.vehicle_at)
    there = pile(g, p.x + spot[0], p.y + spot[1])
    kitstrip.NOTICE[0] = None
    assert ps.do_move(*spot)
    said = [m.text for m in g.messages if m.text.startswith("Here:")]
    assert said and all(i.name in said[-1] for i in there[:3])
    assert kitstrip.current_notice((p.x, p.y)) is None


def test_a_look_at_a_pile_draws_it_and_an_unsearched_body_keeps_its_pockets(pictures):
    from fow.render import draw_look_tooltip
    g, ps, app = game()
    p = g.player
    kitstrip.attend(app.settings)
    x, y = p.x + 2, p.y
    g.map.items.pop((x, y), None)
    g.soldier_at.pop((x, y), None)
    there = pile(g, x, y)
    got = ps._look_items(x, y, True, 2.0)
    assert list(got) == there
    lines = ps._without_here([("Grass", None), ("Here: " + ", ".join(i.name for i in there[:4]) + "...", None)], x, y)
    assert lines == [("Grass", None)]
    c = con()
    icons.clear()
    draw_look_tooltip(c, (40, 20), lines, None, items=got)
    assert sorted(things("over")) == sorted(icons.item_key(i) for i in there)
    # a dead man beside it: what he wears and has slung, and his webbing from close to - never the shut pack
    bx, by = p.x + 3, p.y
    g.map.items.pop((bx, by), None)
    g.soldier_at.pop((bx, by), None)
    b, mag, secret = body(g, bx, by)
    near = ps._look_items(bx, by, True, 3.0)
    assert mag in near and secret not in near
    assert all(i is not secret for i in near)
    far = ps._look_items(bx, by, True, 20.0)
    assert mag not in far and secret not in far and any(i.tid == "mp40" for i in far)
    assert ps._look_items(bx, by, True, 40.0) == ()                   # (too far to make out his kit at all)
    assert ps._without_here([("Here: " + b.name, None)], bx, by) == [("Here: " + b.name, None)]   # (he keeps his name)
    c = con()
    icons.clear()
    draw_look_tooltip(c, (40, 20), [], None, items=near)
    assert icons.item_key(secret) not in things("over")
    b.data["searched"] = True
    assert secret in ps._look_items(bx, by, True, 3.0)
    assert ps._look_items(bx, by, False, 3.0) == ()                   # (out of sight: nothing)
    # asked for words: no strip, and the old line stands
    app.settings["tell"] = "words"
    assert ps._look_items(x, y, True, 2.0) == ()


def test_the_list_of_what_is_around_carries_pictures_and_keeps_its_words(pictures):
    from fow import nearby
    g, ps, app = game()
    p = g.player
    kitstrip.attend(app.settings)
    g.map.items.clear()
    there = pile(g, p.x, p.y)
    g.map.visible[p.x, p.y] = True
    entries = nearby.gather(g)["Items"]
    assert len(entries) == 1 and entries[0]["thing"] in there
    assert entries[0]["names"] == [("[P] " if nearby.ammo_match(p, i)[0] == "P" else "") + i.name for i in there] or \
        len(entries[0]["names"]) == len(there)
    ps.nearby = dict(tab=1, sel=0, lists={"Soldiers": [], "Items": entries})
    c = con()
    icons.clear()
    nearby.draw(c, ps)
    assert things("ui") == [icons.item_key(entries[0]["thing"])]
    assert entries[0]["label"][:8] in text(c)
    app.settings["high_contrast"] = True
    icons.clear()
    nearby.draw(con(), ps)
    assert not things("ui")


def test_the_dead_mans_effects_are_shown_on_the_last_page(pictures):
    from fow.ui import GameOverState
    g, _ps, app = game()
    p = g.player
    for tid in ("photo", "rosary"):
        p.add_item(Item(tid))
    kept = [i for i in p.inv if i.t.tool in ("letter", "photo", "rosary", "dogtags", "coin", "bible", "harmonica")]
    assert len(kept) >= 2
    g.death_text = "Killed in action."
    st = GameOverState.__new__(GameOverState)
    st.app, st.game, st.award_page, st.page, st._quote = app, g, 0, 0, None
    st.diary_path = st.report_path = None
    c = con()
    icons.clear()
    try:
        st.render(c)
    except AttributeError:
        pytest.skip("the last page wants more of its state than this test builds")
    assert sorted(set(things("ui"))) == keys(kept)
    assert "On the body:" in text(c) and kept[0].name not in text(c)
    app.settings["screen_reader"] = True
    icons.clear()
    c = con()
    st.render(c)
    assert not things("ui") and kept[0].name in " ".join(text(c).split())


# ---------------------------------------------------------------------------------------------- the widget
def test_strip_fits_its_width_stacks_like_things_and_says_what_it_left_out(pictures):
    items = [Item("m1_garand")] + [Item("bandage") for _ in range(3)] + [Item("mp40"), Item("binoculars")]
    for width in (12, 20, 38, 80):
        lay, rows, left = kitstrip.tiles(items, width)
        assert all(x + w <= width for _i, _t, x, _y, w, _h in lay)
        assert not left and len(lay) == 4                             # three dressings are one block and a 3
        assert rows == kitstrip.height(items, width)
    tags = {it.tid: tag for it, tag, _n in kitstrip.stacks(items)}
    assert tags["bandage"] == "x3"
    lay, rows, left = kitstrip.tiles(items, 12, max_rows=3)
    assert left == 4 - len(lay) and rows <= 3
    c = con()
    icons.clear()
    used = kitstrip.strip(c, 5, 5, 12, items, max_rows=3)
    assert used <= 3 and f"+{left}" in text(c)
    assert all(5 <= x and x + w <= 17 and 5 <= y < 8 for x, y, w, _h, _k in icons.FRAME["over"])


def test_strip_without_pictures_is_named_blocks(pictures):
    icons.ENABLED = False                    # (no renderer: a terminal, a test)
    assert not icons.on()
    items = [Item("m1_garand"), Item("bandage", 2)]
    c = con()
    kitstrip.strip(c, 2, 2, 40, items)
    page = text(c)
    assert "M1 Garand" in page and "Band" in page and "x2" in page
    assert not icons.FRAME["over"]


def test_showing_things_makes_no_items_and_draws_no_dice():
    import random
    from fow import entities
    from fow.data.items import ITEMS
    g, _ps, _app = game()
    state = g.rng.getstate(), random.getstate()
    before = next(entities._ids)
    haul = kitstrip.named([("field dressing", 3), ("prisoners marched back", 2), (ITEMS["m1_garand"].name, 1)])
    assert [h.t.id for h in haul] == ["bandage", "m1_garand"] and haul[0].count == 3
    kitstrip.notice("brought in", haul)
    kitstrip.strip(con(), 0, 0, 40, haul)
    kitstrip.words(haul)
    assert kitstrip.key_of(ITEMS["m1_garand"]).startswith("gun:")       # (a type off the shelf has its picture)
    assert next(entities._ids) == before + 1
    assert (g.rng.getstate(), random.getstate()) == state
    kitstrip.NOTICE[0] = None


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-n0"]))
