"""Autopilot is the trade, not just the rifle: medics go to the wounded, fitters go to the broken tank."""
from __future__ import annotations

from scene import field, join, man, post, tank, until, wounded

from fow import jobs, maintenance, succession, vdamage
from fow.entities import Item


def job(g):
    return g.__dict__.get("player_job") or {}


def test_medic_goes_to_the_wounded_and_puts_the_job_on_the_card():
    g = field(role="medic")
    p = g.player
    p.add_item(Item("bandage", 6))
    hurt = wounded(g, p.x + 12, p.y, part="l_leg", bleed=2.0, down=True)
    succession.set_autopilot(g, True)
    until(g, lambda: max(abs(hurt.x - p.x), abs(hurt.y - p.y)) <= 1, 200, step=g.world_turn)
    assert job(g).get("kind") in ("triage", "treat", "evac", "sweep"), job(g)
    until(g, lambda: hurt.body.bleed_rate() == 0, 60, step=g.world_turn)       # (the wound is dressed)


def test_job_card_never_runs_past_the_panel():
    import tcod
    from fow.constants import SCREEN_H, SCREEN_W, VIEW_W
    from fow.render import draw_panel
    g = field(role="medic")
    g.__dict__["autopilot"] = True
    jobs.card(g, "triage", "Carrying a badly wounded man of the platoon's second section back to the "
                           "battalion aid post through the orchard")
    con = tcod.console.Console(SCREEN_W, SCREEN_H, order="F")
    draw_panel(con, g)
    for row in range(SCREEN_H):
        assert chr(con.ch[SCREEN_W - 1, row]) == " ", row
        assert chr(con.ch[VIEW_W, row]) in " │", row


def test_damaged_tank_drives_to_the_motor_pool_and_stops():
    g = field()
    v = tank(g, 20, 20)
    v.parts["gun"] = vdamage.OUT
    pool = post(g, "motor_pool", 50, 22, half=3)
    maintenance._seek_repair(g, v)
    assert v.ai.get("to_repair") == (pool["x"], pool["y"])
    assert v.squad.order.kind == "move" and v.squad.order.target == (pool["x"], pool["y"])
    g.lift_vehicle(v)
    v.x, v.y = pool["x"], pool["y"]
    g.place_vehicle(v)
    maintenance._seek_repair(g, v)
    assert v.squad.order.kind == "hold"


def test_motor_sergeant_walks_to_the_broken_track():
    g = field(role="motor_sergeant")
    p = g.player
    v = tank(g, p.x + 6, p.y)
    v.parts["tracks"] = vdamage.OUT
    assert jobs._fitter(g, p, ())
    assert job(g).get("kind") == "fix" and job(g).get("target") == (v.x, v.y)


def test_autopilot_eats_drinks_and_rests():
    g = field()
    p = g.player
    for tid in ("ration", "canteen"):        # (a belt of one-cell pouches holds no canteen: a pack, then)
        if p.add_item(Item(tid)) is None:
            assert p.add_item(Item("backpack")) is not None and p.add_item(Item(tid)) is not None
    p.ai["needs"] = dict(hunger=90., thirst=90., infection=0.)
    assert jobs._survival(g, p, [], 999) and job(g)["kind"] == "drink"
    assert jobs._survival(g, p, [], 999) and job(g)["kind"] == "eat"
    for i in list(p.inv):
        if i.t.tool == "blanket":
            p.remove_item(i)
    p.fatigue = f0 = 95
    assert jobs._survival(g, p, [], 999) and job(g)["kind"] == "rest" and p.fatigue < f0


def test_autopilot_tops_up_from_a_stack():
    g = field()
    p = g.player
    for i in p.inv:
        if i.t.kind in ("mag", "ammo", "clip"):
            i.loaded = 0
            i.count = 0
    g.map.set(p.x + 1, p.y, "ammo_stack", refresh=True)
    assert jobs._survival(g, p, [], 999) and job(g).get("kind") == "ammo"


def test_autopilot_reports_for_orders_when_idle():
    g = field()
    p = g.player
    join(g, p, man(g, p.x + 3, p.y, rank=p.rank + 3).squad)       # (a sergeant over him)
    g.player_orders = None
    g.duty.tasks.clear()
    succession.set_autopilot(g, True)
    c = jobs.act(g, p, [], p.squad, "hold", 999)
    assert job(g).get("kind") in ("report", "march", "fight", "orders", "hold", "lead")
    assert c or job(g).get("kind")


def test_autopilot_walks_a_travel_order_before_its_trade(monkeypatch):
    g = field(role="medic")
    p = g.player
    tx, ty = p.x + 12, p.y
    from fow import orders as O
    order = {"key": "base", "text": "Report to the adjutant", "point": (tx, ty, "the adjutant"),
             "active": True, "governing": True}
    monkeypatch.setattr(O, "active", lambda game: order)
    monkeypatch.setattr(O, "navigation", lambda game: (tx, ty, "the adjutant"))
    monkeypatch.setattr(jobs, "_survival", lambda *a: None)
    succession.set_autopilot(g, True)
    c = jobs.act(g, p, [], p.squad, "hold", 8)          # an enemy close by: the order still comes first
    assert job(g).get("kind") == "orders" and job(g).get("target") == (tx, ty)
    assert c


def test_taking_back_control_clears_the_card():
    g = field(role="medic")
    succession.set_autopilot(g, True)
    jobs.card(g, "triage", "Going to a casualty")
    succession.set_autopilot(g, False)
    assert g.__dict__.get("player_job") is None
