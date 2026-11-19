"""The enemy commander's mind, section memory, the diary, trade orders and the rear."""
from __future__ import annotations

import os
import types

from scene import field, join, man, objective, play, post, put, section, tank, wounded

from fow import bonds, diary, jobs, opponent, rear_cycle, trade, vdamage
from fow.ai import Order
from fow.constants import other_side
from fow.entities import Item
from fow.inventory import Inventory
from fow.spawn import make_soldier
from fow.sustain import stores


def test_commander_school_and_a_probe():
    g = field(nation="germany")
    side = g.player.side
    st = opponent.state(g, side)
    assert 0 <= st["push"] <= 1 and st["word"]
    assert opponent.counter_need(g, side) >= 1.0            # (nobody counter-attacks at worse than evens)
    sq = section(g, 20, 20)
    sq.last_contact = g.turn - 500
    ob = objective(g, 50, 30, owner=other_side(side))
    opponent.probe(g, side, [sq])
    assert sq.rep.get("probe") and sq.order.kind == "move" and sq.order.target == (ob.x, ob.y)
    first = st["probes"]
    assert first == 1
    sq.order = Order("hold", target=sq.anchor(), issued=g.turn)
    opponent.probe(g, side, [sq])
    assert st["probes"] == first and sq.order.kind == "hold"          # cooldown


def test_a_section_remembers_and_a_replacement_is_green():
    g = field()
    p = g.player
    sq = p.squad
    dead = man(g, p.x + 1, p.y, squad=sq)
    bonds.remember(g, sq, dead)
    assert sq.rep["memory"]["lost"] and sq.rep["memory"]["graves"]
    a = make_soldier(g, p.nation, "rifleman")
    before = a.skill
    bonds.new_man(g, a, sq)
    assert a.ai.get("new_to_section") and a.skill < before
    bonds.settle(g, a)
    assert a.ai.get("new_to_section") is None and a.id not in sq.rep["memory"]["new"]


def test_replacements_join_the_squad():
    g = field()
    sq = g.player.squad
    assert bonds.replacements(g, sq, 2) == 2
    new = [m for m in sq.members if m is not g.player]
    assert len(new) == 2 and all(m in g.actors and m.ai.get("new_to_section") for m in new)


def test_diary_records_and_copies_out():
    g = field()
    diary.start(g)
    diary.entry(g, "note", "A quiet hour. Someone is singing.")
    diary.photo(g, "for the book")
    assert any(e["kind"] == "photo" for e in g.__dict__["diary"])
    path = diary.export(g)
    assert path and os.path.exists(path)
    assert "quiet hour" in open(path, encoding="utf-8").read()


def test_camera_takes_a_photo():
    g = field()
    ps = play(g)
    cam = Item("camera")
    g.player.invent.slots["pack"] = Item("backpack")       # (room for it, whatever he was issued)
    assert g.player.add_item(cam) is not None
    before = len(g.__dict__.get("diary", []))
    ps._personal_use(cam)
    assert len(g.__dict__.get("diary", [])) == before + 1
    assert cam.uses == cam.t.uses - 1


def test_the_sergeant_gives_the_medics_trade_as_an_order():
    g = field(role="medic")
    p = g.player
    sgt = man(g, p.x - 3, p.y, rank=p.rank + 3)
    join(g, p, sgt.squad)
    hurt = wounded(g, p.x + 2, p.y, part="l_leg", bleed=0.1, down=True)       # (stable, and he can't walk)
    assert (trade.find(g, "medic", sgt) or ("",))[0] != "evac"               # nowhere to take him yet
    post(g, "aid", p.x + 10, p.y)
    td = trade.find(g, "medic", sgt)
    assert td and td[0] == "evac" and td[1] == hurt.id
    g.duty.give(g, td[0], sgt, td[1], **td[2])
    assert g.duty.task and g.duty.task["kind"] == "evac" and g.duty.task["by"] == sgt.id


def test_an_engineer_is_sent_to_the_wire():
    g = field(role="engineer")
    p = g.player
    p.invent.slots["pack"] = Item("backpack")
    assert p.invent.add(Item("wirecutters"), prefer="pack")
    wire = (p.x + 5, p.y)
    g.map.set(*wire, "wire", refresh=True)
    td = trade.find(g, "engineer", p)
    assert td and td[0] == "wire" and tuple(td[1]) == wire
    task = dict(kind="wire", target=wire, issued=g.turn, by=1)
    put(g, p, wire[0] - 1, wire[1])
    assert not trade.check(g, task)                         # standing at it, and it is still there
    g.map.set(*wire, "grass", refresh=True)
    assert trade.check(g, task)


def test_a_fitter_is_sent_to_a_broken_vehicle():
    g = field(role="motor_sergeant")
    p = g.player
    v = tank(g, p.x + 6, p.y)
    assert trade.find(g, "motor_sergeant", p) is None       # (nothing wrong with her)
    v.parts["tracks"] = vdamage.OUT
    td = trade.find(g, "motor_sergeant", p)
    assert td and td[0] == "recover" and td[2].get("vid") == v.id


def test_trade_credit_is_kept():
    g = field(role="medic")
    m0 = g.command.merit
    trade.credit(g, "evac")
    assert g.command.merit > m0 and trade.summary(g)


def test_the_kitchen_feeds_the_line():
    g = field()
    p = g.player
    cook = man(g, p.x + 1, p.y, role="cook")
    p.ai["needs"] = dict(hunger=90., thirst=90., infection=0.)
    food = stores(g.sector_for(p), p.side)
    food["food"] = 10
    rear_cycle.feed(g)
    assert p.ai["needs"]["hunger"] == 90                    # (a cook with no kitchen dishes nothing up)
    post(g, "depot", cook.x, cook.y)
    rear_cycle.feed(g)
    assert p.ai["needs"]["hunger"] < 90 and p.ai["needs"]["thirst"] < 90
    assert food["food"] < 10                                # and the rations came off the stores


def test_a_fought_out_section_is_relieved():
    g = field()
    fought = section(g, 30, 20, 2, order="defend")
    fresh = section(g, 30, 30, 6)
    held, back = fought.order.target, fresh.anchor()
    fought.initial = fresh.initial = 12
    fought.last_contact = g.turn - 1200
    fresh.last_contact = g.turn - 500
    fresh.morale = 80
    rear_cycle.rotate(g)
    assert fought.rep.get("relieved") and fresh.rep.get("relieved")
    assert fresh.order.kind == "defend" and fresh.order.target == held     # the fresh men take the ground over
    assert fought.order.kind == "move" and fought.order.target == back     # and the others walk back


def test_drill_lane_lays_out_the_trade_kit():
    from fow.drill import Drill
    g = field(role="engineer")
    p = g.player

    def kit():
        return p.has_tool("wirecutters") is not None or p.find(lambda i: i.t.kind == "explosive") is not None
    p.invent = Inventory()                                  # (whatever he was issued: the range hands it out)
    assert not kit()
    d = Drill(g, "role", (p.x + 4, p.y))
    stages = d.__dict__["role_stage"]
    assert stages
    d._stage(types.SimpleNamespace(game=g), next(iter(stages)))
    assert kit()


def test_autopilot_narration_says_why():
    g = field(role="medic")
    why = jobs.NARRATE["triage"]
    g.__dict__["_prefs"] = {"autopilot_narrate": False}
    jobs.card(g, "triage", "Going to a casualty", (1, 1))
    assert why not in list(g.messages)[-1].text
    jobs.clear(g)
    g.__dict__["_prefs"] = {"autopilot_narrate": True}
    jobs.card(g, "triage", "Going to a casualty", (1, 1))
    assert why in list(g.messages)[-1].text
