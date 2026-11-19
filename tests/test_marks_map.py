"""Grease-pencil marks and the battlefield map sheet: what is written, where it comes back, and who reads it."""
from __future__ import annotations

import tcod
import tcod.event as E

from scene import FakeApp, Game, enemy, field, man, play, radio, unradio
from fow import ai
from fow import marks as MK
from fow.constants import SCREEN_H, SCREEN_W
from fow.play import Key
from fow.mapui import MapState

KEY = {kind: key for key, kind in MK.KEY.items()}        # the digit that pencils each kind of mark


def make(mates=0):
    """You a section leader in the middle of the field (room to fall back in), with `mates` men beside you."""
    g = field(role="squad_leader", at=(32, 24))
    for i in range(mates):
        man(g, 33 + i, 24, squad=g.player.squad)
    return g


def text_of(state):
    con = tcod.console.Console(SCREEN_W, SCREEN_H, order="F")
    state.render(con)
    return "\n".join("".join(chr(c) for c in con.ch[:, y]) for y in range(SCREEN_H))


def test_marks_round_trip_and_are_capped():
    g = make()
    p = g.player
    MK.place(g, p.x + 2, p.y, "danger", p)
    found = MK.at(g, p.x + 2, p.y)
    assert found and found[0]["kind"] == "danger"
    assert MK.clear_at(g, p.x + 2, p.y) == 1
    assert not MK.at(g, p.x + 2, p.y)
    for i in range(MK.MAX + 12):
        MK.place(g, (p.x + i * 7) % g.map.w, (p.y + i * 11) % g.map.h, "cover", p)
    assert len(g.map_marks) <= MK.MAX
    assert len(g.map_marks) > MK.MAX - 6


def test_same_kind_nearby_is_one_mark():
    g = make()
    p = g.player
    MK.place(g, p.x, p.y, "rally", p)
    MK.place(g, p.x + 1, p.y, "rally", p)
    assert len(g.map_marks) == 1
    assert MK.at(g, p.x + 1, p.y)
    MK.place(g, p.x + 1, p.y, "danger", p)                 # (another kind is another mark)
    assert len(g.map_marks) == 2


def test_first_mark_opens_the_manual_page():
    g = make()
    p = g.player
    assert "map" not in g.__dict__.get("manual", [])
    MK.place(g, p.x + 1, p.y, "rally")       # no by: the player
    assert "map" in g.__dict__.get("manual", [])


def test_unexplored_ground_cannot_be_marked():
    g = make()
    p = g.player
    g.map.explored[:] = False
    assert MK.place(g, p.x, p.y, "danger", p) is None and not g.__dict__.get("map_marks")


def test_marks_survive_save_and_load(tmp_path):
    g = make()
    p = g.player
    MK.place(g, p.x + 3, p.y, "casualty", p)
    path = str(tmp_path / "s.pkl")
    g.save(path)
    g2 = Game.load(path)
    assert MK.at(g2, p.x + 3, p.y)
    assert MK.nearest(g2, p.x, p.y, "casualty", 20) is not None


def test_map_screen_marks_and_clears_and_walks():
    g = make()
    p = g.player
    ps = play(g)
    app = ps.app
    ps.cmd_map()
    st = app.states[-1]
    assert isinstance(st, MapState) and st.live
    assert text_of(st).strip()                              # (the sheet draws)
    st.on_key(Key(char=KEY["rally"]))
    assert [m["kind"] for m in g.map_marks] == ["rally"]
    st.on_key(Key(char="0"))
    assert not g.map_marks
    st.on_key(Key(char=KEY["danger"]))
    st.on_key(Key(char="e"))
    assert g.map_marks[-1]["note"]                          # a word beside the mark
    before = (st.cx, st.cy)
    st.on_key(Key(sym=E.KeySym.RIGHT))
    assert (st.cx, st.cy) == (before[0] + 1, before[1])
    unradio(p)
    st.on_key(Key(char="f"))
    assert app.states[-1] is st                             # no set: no fire mission, and the sheet stays up
    radio(p)
    st.on_key(Key(char="f"))
    assert app.states == [ps] and ps.mode == "radio_target"


def test_enemy_seen_is_remembered_then_fades():
    g = make()
    p = g.player
    foe = enemy(g, p.x + 6, p.y)
    p.visible = [foe]
    MK.remember_enemies(g)
    g.remove_actor(foe)                                     # (gone to ground: the sheet still has him)
    p.visible = []
    assert [(x, y) for x, y, _rec, _col in MK.sightings(g)] == [(foe.x, foe.y)]
    assert MK.look_lines(g, foe.x, foe.y) and not MK.look_lines(g, foe.x + 1, foe.y)
    g.turn += MK.REMEMBER + 1
    assert not MK.sightings(g) and not MK.look_lines(g, foe.x, foe.y)


def test_rally_order_writes_a_marker_and_sets_the_order():
    g = make(mates=2)
    ps = play(g)
    p = g.player
    sq = p.squad
    ps._order_rally((p.x + 6, p.y))
    assert sq.order.kind == "rally" and sq.order.target == (p.x + 6, p.y)
    assert [m["kind"] for m in MK.at(g, p.x + 6, p.y)] == ["rally"]


def test_order_menu_offers_the_nearest_rally_marker():
    g = make(mates=2)
    ps = play(g)
    p = g.player
    sq = p.squad
    ps.cmd_orders()
    assert not any(o[1][0] == "rally_at" for o in ps.popups[-1].options if isinstance(o[1], tuple))
    ps.popups.clear()
    MK.place(g, p.x - 8, p.y, "rally", p)
    ps.cmd_orders()
    vals = [o[1] for o in ps.popups[-1].options]
    assert ("rally_at", (p.x - 8, p.y)) in vals
    ps._order(("rally_at", (p.x - 8, p.y)))
    assert sq.order.kind == "rally" and sq.order.target == (p.x - 8, p.y)


def test_death_report_opens_the_ground_without_walking():
    from fow.ui import GameOverState
    g = make()
    p = g.player
    p.body.dead = True
    app = FakeApp()
    over = GameOverState(app, g)
    app.push(over)
    over.on_key(Key(char="M"))
    st = app.states[-1]
    assert isinstance(st, MapState) and not st.live
    st.on_key(Key(sym=E.KeySym.RETURN))
    assert app.states[-1] is over and p.pos == (32, 24)


def test_rally_order_puts_the_section_into_retreat():
    g = make(mates=2)
    ps = play(g)
    p = g.player
    sq = p.squad
    ai.squad_update(g, sq)
    assert sq.state != "retreat"
    ps._order_rally((p.x - 12, p.y))
    sq.arrived = False
    ai.squad_update(g, sq)
    assert sq.state == "retreat"


def test_rally_bounds_by_halves():
    g = make(mates=2)
    p = g.player
    sq = p.squad
    sq.order = ai.Order("rally", target=(p.x - 10, p.y), issued=g.turn)
    one, two = sq.members[1:]
    two.id = one.id + 1                                     # (the halves are the odd numbers and the even)
    one_pos, two_pos = one.pos, two.pos
    ai.retreat_act(g, one, [])
    ai.retreat_act(g, two, [])
    # one team moves on the first bound, the other holds as overwatch
    assert one.pos != one_pos and two.pos == two_pos
    g.turn += 5                                             # ... and then they change over
    one_pos = one.pos
    ai.retreat_act(g, two, [])
    ai.retreat_act(g, one, [])
    assert two.pos != two_pos and one.pos == one_pos


def test_run_through_rally_places_men_on_the_mark():
    g = make(mates=2)
    p = g.player
    sq = p.squad
    MK.place(g, p.x - 12, p.y, "rally", p)
    sq.state = "retreat"
    sq.order.kind = "hold"
    ai.rally(g, sq)
    assert sq.rally["at"] == (p.x - 12, p.y)
