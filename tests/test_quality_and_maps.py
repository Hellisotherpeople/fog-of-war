"""Quality is read off the gun, and captured maps are worth something."""
from __future__ import annotations

from scene import field, man, play, post

from fow import quality
from fow import tasks
from fow.ai import switch_weapon
from fow.constants import other_side
from fow.data.items import ITEMS
from fow.entities import Item
from fow.intelligence import study


def test_quality_orders_the_arsenal_sensibly():
    assert quality.tier(ITEMS["mg42"]) > quality.tier(ITEMS["m1903"])
    assert quality.tier(ITEMS["m1903"]) > quality.tier(ITEMS["m1911"])
    assert quality.better(ITEMS["mg42"], ITEMS["m1903"]) == 1
    assert quality.better(ITEMS["m1903"], ITEMS["mg42"]) == -1
    assert quality.better(ITEMS["m1911"], ITEMS["m1911"]) == 0
    said = [quality.words(ITEMS[tid]) for tid in ("mg42", "m1903", "m1911")]
    assert all(said) and len(set(said)) == 3        # (each grade has its own word for it)


def test_ai_takes_the_better_gun():
    g = field()
    a = man(g, 14, 10)
    for i in list(a.inv):                           # (his issue: a pistol and nothing else)
        a.remove_item(i)
    pistol, rifle = Item("m1911"), Item("m1903")
    assert a.add_item(pistol) is not None and a.add_item(rifle) is not None
    pistol.loaded, rifle.loaded = pistol.t.mag, rifle.t.mag
    a.weapon = pistol
    switch_weapon(g, a)
    assert a.weapon is rifle
    assert tasks._wanted("weapons", Item("m1903"), a) is False    # already has one
    assert tasks._wanted("weapons", Item("m1911"), a) is False    # worse
    assert tasks._wanted("weapons", Item("mg42"), a) is True      # much better, and loaded
    a.weapon = None
    assert tasks._wanted("weapons", Item("m1911"), a) is True


def test_captured_map_marks_their_defences():
    g = field()
    p = g.player
    theirs = other_side(p.side)
    nest = post(g, "mg_nest", 40, 20, side=theirs)
    post(g, "depot", 20, 30)                        # (one of ours: not on their map)
    it = Item("marked_map")
    it.data = {"side": theirs, "unit": "a German company", "written": g.turn, "positions": []}
    learned = study(g, p, it)
    assert learned
    notes = p.ai["map_intel"]
    assert [n["kind"] for n in notes] == ["mg_nest"]
    assert max(abs(notes[0]["x"] - nest["x"]), abs(notes[0]["y"] - nest["y"])) <= 1      # (a hurried pencil)
    assert any(c.kind == "mg" and max(abs(c.x - nest["x"]), abs(c.y - nest["y"])) <= 1
               for c in g.brains[p.side].contacts.values())
    assert it.data.get("studied") == g.turn
    again = study(g, p, it)
    assert again != learned and len(again) == 1 and len(p.ai["map_intel"]) == 1          # read once, learned once


def test_captured_map_is_a_map_and_shows_in_the_look_box():
    from fow import icons
    assert Item("marked_map").t.tool == "map"
    assert icons.item_key(Item("m1_garand"))
    ps = play(field())
    it = Item("m1_garand")
    lines = ps.examine_lines(it)
    assert (quality.words(it.t), quality.color(it.t)) in lines              # how well made, in its own colour
    assert not any(l[0].startswith("  ") and len(l[0]) > 40 for l in lines)  # no ASCII art rows
