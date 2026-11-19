"""Difficulty, run codes and runs, storeys, queues, events, packs, reports, advanced settings."""
from __future__ import annotations

import os

from scene import Game, field, house, put, until

from fow import actions, difficulty, floors, orders, packs, reportcard, runs
from fow.entities import Item
from fow.inventory import Inventory


def test_difficulty_scales_the_enemy_and_your_bleeding():
    hard, easy = field(difficulty="realistic"), field(difficulty="recruit")
    assert difficulty.get(hard, "enemy_skill") > 1.0 > difficulty.get(easy, "enemy_skill")

    def bleeds(g):
        b = g.player.body
        b.wounds.clear()
        b.damage(g.rng, "l_arm", 12, "cut")
        b.wounds[0].bleed = 1.0
        return b.bleed_rate()
    assert bleeds(hard) > bleeds(easy) > 0


def test_runs_index_and_latest(tmp_path, monkeypatch):
    from fow import game as G
    monkeypatch.setattr(G, "SAVE_DIR", str(tmp_path))
    monkeypatch.setattr(runs, "SAVE_DIR", str(tmp_path))
    monkeypatch.setattr(runs, "INDEX", os.path.join(str(tmp_path), "runs.json"))
    g = field()
    g.run_id = runs.new_id()
    path = g.save()
    assert os.path.exists(path) and os.path.dirname(path) == str(tmp_path)
    runs.note(g.run_id, g, name="Test Run")
    assert runs.latest_alive() == g.run_id
    assert Game.load(path).player.name == g.player.name
    runs.forget(g.run_id)
    assert runs.latest_alive() is None and not os.path.exists(path)


def test_storeys_are_separate_and_a_hole_drops_you():
    g = field()
    hs = house(g, 20, 20, storeys=3)
    arr = floors.plan(g.map, hs.rect, 1)
    assert arr is not None and arr.any()
    p = g.player
    x, y = hs.room[len(hs.room) // 2]
    put(g, p, x, y, 1)
    assert g.actor_at(x, y, 1) is p and g.soldier_at.get((x, y)) is None     # upstairs is not the ground's store
    assert floors.hole(g, x, y, 1) == 1
    floors.fall(g, p)
    assert p.z == 0 and g.actor_at(x, y, 0) is p
    assert (x, y, 1) not in g.soldier_at_z


def test_queued_orders_are_kept_and_honoured():
    g = field(role="squad_leader")
    sq = g.player.squad
    there = (sq.leader.x + 5, sq.leader.y)
    orders.queue_order(sq, "move", there)
    assert sq.rep["queue"] and sq.order.kind == "hold"      # (kept, not yet given)
    sq.last_contact = g.turn
    assert not orders.next_queued(g, sq)                    # nothing new is started in the middle of a fight
    sq.last_contact = g.turn - 999
    assert orders.next_queued(g, sq)
    assert sq.order.kind == "move" and sq.order.target == there and not sq.rep["queue"]


def test_promotion_need_is_cheap_at_the_bottom_and_credit_moves_it():
    from fow import career, recognition
    from fow.data import ranks as R
    g = field()
    need = g.command.promotion_need
    assert need(R.PRIVATE) < need(R.SERGEANT) < need(R.LT2) < need(R.COLONEL)
    s = recognition.state(g)
    career.consider(g)
    assert s.get("pending") is None                         # (nothing to his name yet)
    s["credited"] = 100.0
    career.consider(g)
    assert s["pending"] is not None and s["pending"]["to"] > g.player.rank


def test_fieldworks_scrape_and_loophole():
    g = field()
    hs = house(g, 30, 20)
    p = g.player
    p.invent = Inventory()                          # (a rifleman's rig is full: a case for the tools, then)
    p.invent.slots["pack"] = Item("suitcase")
    for tid in ("shovel", "sandbags"):
        assert p.add_item(Item(tid)) is not None
    assert actions.dig(g, p, "loop") is None        # no window to build up in the middle of a field
    until(g, lambda: g.map.tile(p.x, p.y).key == "scrape", 4000, step=lambda: actions.dig(g, p, "scrape"))
    assert actions.dig(g, p, "scrape") is None      # and one is enough
    put(g, p, *hs.window, 1)
    assert actions.dig(g, p, "loop")
    assert floors.tile_at(g.map, *hs.window, 1).key == "loophole"


def test_pack_items_missions_and_roles(tmp_path, monkeypatch):
    monkeypatch.setattr(packs, "SHIPPED", tmp_path)
    monkeypatch.setattr(packs, "USER", tmp_path)
    import json
    (tmp_path / "q.json").write_text(json.dumps({
        "name": "Q",
        "items": {"pack_pistol": {"name": "Pack pistol", "kind": "gun", "cal": "9mm", "mag": 8, "dmg": 22}},
        "missions": {"pack_mission": {"name": "Pack mission", "w": 1, "desc": "A test."}},
        "roles": {"pack_role": {"name": "Pack role", "desc": "A test role."}},
    }), encoding="utf-8")
    errs = packs.load_all(force=True)
    assert not errs
    from fow.data.items import ITEMS
    from fow.scenarios import SCENARIOS
    from fow.data.roles import ROLES
    assert ITEMS["pack_pistol"].name == "Pack pistol"
    assert "pack_mission" in SCENARIOS and "pack_role" in ROLES
    ITEMS.pop("pack_pistol")
    SCENARIOS.pop("pack_mission")
    ROLES.pop("pack_role")


def test_report_card_lines_and_export(tmp_path, monkeypatch):
    from fow import marks as MK
    monkeypatch.setattr(reportcard, "REPORTS", str(tmp_path))
    g = field()
    word = MK.KINDS["danger"][1]
    before = reportcard.lines(g)
    assert before and not any(word in text for text, _tone in before)
    MK.place(g, g.player.x + 1, g.player.y, "danger")
    after = reportcard.lines(g)
    assert any(word in text for text, _tone in after)           # (what he pencilled on the map is in the record)
    path = reportcard.export(g)
    assert path and os.path.exists(path) and os.path.dirname(path) == str(tmp_path)
    written = open(path, encoding="utf-8").read()
    assert all(text in written for text, _tone in after if text)


def test_unlocked_settings_expose_advanced_rows():
    from types import SimpleNamespace
    from fow.ui import OptionsState
    app = SimpleNamespace(settings={"unlocked": False, "difficulty": "veteran"}, show_numbers=False,
                          audio=None, gfx=None)
    st = OptionsState(app)
    keys = [it[1] for it in st.items]
    assert "unlocked" in keys and "god_mode" not in keys
    app.settings["unlocked"] = True
    st._build()
    keys = [it[1] for it in st.items]
    assert "god_mode" in keys and "reality_radius" in keys
