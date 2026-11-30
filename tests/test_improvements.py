"""Behaviour tests for viewport/tactical cues, enlist/coach, landings/history, opponent intel,
end-of-run chronicle, audio setup, O(1) stacked actors, and native Rust parity."""
from __future__ import annotations

import os
import tempfile

import numpy as np
import tcod

from scene import enemy, field, man, tank, wounded


def test_widescreen_console_and_tactical_cues_render():
    from fow.constants import LOG_H, PANEL_W
    from fow.play import PlayState
    from fow.render import Camera, _view, draw_log, draw_panel, draw_tactical_cues
    from fow.settings import Settings

    g = field(64, 48)
    g.__dict__["_prefs"] = Settings()
    p = g.player
    p.ai["fired_on"] = (60, 40, g.turn)

    con = tcod.console.Console(160, 56, order="F")
    con._ui_console = True
    assert _view(con) == (160 - PANEL_W, 56 - LOG_H)

    cam = Camera()
    cam.configure(160 - PANEL_W, 56 - LOG_H)
    draw_tactical_cues(con, g, cam)
    draw_panel(con, g)
    draw_log(con, g)

    # Vehicle hull/turret cue & hull-down indicator
    v = tank(g, 14, 10)
    p.vehicle = v
    draw_tactical_cues(con, g, cam)

    # PlayState delegates cleanly to extracted mixins
    assert hasattr(PlayState, "mode_key")
    assert hasattr(PlayState, "context_menu")
    assert hasattr(PlayState, "cmd_follow_me")
    assert hasattr(PlayState, "cmd_radio")


def test_enlist_spreads_stores_and_coach_fires_new_hints():
    from fow import coach, comrades, enlist
    from fow.entities import Item

    g = field(64, 48)
    notes = []
    enlist.setup(g, notes)
    item_tiles = [(xy, items) for xy, items in g.map.items.items() if items]
    assert len(item_tiles) >= 3, "issued stores should spread across table tiles instead of stacking on one tile"

    # Wire up coach hints: wounded mate -> aid, waiting comrade -> comrade_wait, low mag -> reload
    g2 = field(64, 48)
    g2.turn = 20
    g2.__dict__["_prefs"] = {"hints": True}
    g2.map.pos_cover[g2.player.x, g2.player.y] = 50
    w = wounded(g2, g2.player.x + 2, g2.player.y)
    w.body.wounds[0].bleed = 1.5
    coach.tick(g2)
    assert "aid" in g2.__dict__.get("coach_said", set())

    g3 = field(64, 48)
    g3.turn = 25
    g3.__dict__["_prefs"] = {"hints": True}
    g3.map.pos_cover[g3.player.x, g3.player.y] = 50
    mate = man(g3, g3.player.x + 1, g3.player.y)
    comrades.ask(g3, mate, "ship_coffee", None, "Coffee?", "coffee", ttl=40, pri=2, gap=1)
    g3.turn += 5
    coach.tick(g3)
    assert "comrade_wait" in g3.__dict__.get("coach_said", set())


def test_landings_and_history_cover_all_theatres():
    from fow.data.history import SITES
    from fow.data.ships import SHIPS
    from fow.data.theatres import LANDINGS, THEATRES
    from fow.data.vehicles import AIRCRAFT

    for tid in ("omaha44", "iwojima45", "sicily43", "okinawa45", "guadalcanal42"):
        assert tid in LANDINGS
        plan = LANDINGS[tid]
        for _name, cls, _dist in plan["fleet"]:
            assert cls in SHIPS, f"{tid} references unknown ship class {cls}"
        prep = plan["air"].get("prep")
        if prep is not None:
            assert prep[0] in AIRCRAFT, f"{tid} references unknown aircraft {prep[0]}"

    valid_kinds = {"burnt_village", "ravine", "great_ruin", "ruin_marker", "cemetery_marker", "marker_village"}
    missing = [tid for tid in THEATRES if tid not in SITES or not SITES[tid]]
    assert not missing, f"theatres missing historical sites: {missing}"
    for tid, sites in SITES.items():
        for site in sites:
            assert site["kind"] in valid_kinds
            assert site["name"] and site["note"]


def test_opponent_schools_and_intelligence_dossier():
    from fow import opponent

    assert set(opponent.SCHOOLS).issubset(set(opponent.SCHOOL_WORD))

    g = field(64, 48)
    enemy_side = "axis" if g.player.side == "allies" else "allies"
    empty_lines = opponent.dossier_lines(g, enemy_side)
    assert any("Nothing confirmed" in line for line, _ in empty_lines)

    opponent.learn(g, enemy_side, "school", "Identified opposing unit", "prisoner")
    opponent.learn(g, enemy_side, "tempo", "Pre-registered fire plan ordered", "signals")
    filled = opponent.dossier_lines(g, enemy_side)
    joined = "\n".join(line for line, _ in filled)
    assert "Profile:" in joined
    assert "Pre-registered fire plan" in joined


def test_chronicle_html_export_and_gameover_route_and_audio_setup():
    from fow import diary, marks
    from fow.settings import Settings
    from fow.ui import AudioSetupState, GameOverState

    g = field(64, 48)
    diary.start(g)
    g.player.x, g.player.y = 22, 18
    g.turn = 40
    diary.breadcrumb(g)
    marks.place(g, 24, 18, "danger", g.player)
    diary.entry(g, "ground", "Crossroads <taken> & held.")

    out_dir = tempfile.mkdtemp(prefix="fow_chron_")
    old = os.environ.get("FOW_HOME")
    os.environ["FOW_HOME"] = out_dir
    try:
        path = diary.export_chronicle(g)
        assert path is not None and os.path.exists(path)
        text = open(path, encoding="utf-8").read()
        assert "<svg" in text
        assert "Crossroads &lt;taken&gt; &amp; held." in text

        class _FakeApp:
            def __init__(self):
                self.settings = Settings()
                self.audio = None
                self.gfx = None
                self.states = []

            def push(self, st):
                self.states.append(st)

            def pop(self):
                if self.states:
                    self.states.pop()

        app = _FakeApp()
        con = tcod.console.Console(120, 50, order="F")
        go = GameOverState(app, g)
        go.page = 4
        go.render(con)
        assert go.chronicle_path is not None and os.path.exists(go.chronicle_path)

        aset = AudioSetupState(app)
        aset.render(con)
    finally:
        if old is None:
            os.environ.pop("FOW_HOME", None)
        else:
            os.environ["FOW_HOME"] = old


def test_stacked_actors_o1_and_native_kernels_parity():
    from fow import native, tiles as T

    g = field(64, 48)
    a = man(g, 15, 15)
    b = man(g, 16, 15)
    # Place b onto a's tile and then move b away: a must be restored in soldier_at
    g.pop_actor_at(b)
    b.x, b.y = 15, 15
    g.set_actor_at(b)
    assert g.actor_at(15, 15) is b
    g.pop_actor_at(b)
    assert g.actor_at(15, 15) is a

    if native.core is not None and hasattr(native.core, "env_scan"):
        fire = np.zeros((32, 32), dtype=np.int16)
        smoke = np.zeros((32, 32), dtype=np.float32)
        assert native.core.env_scan(fire, smoke) == (False, False)
        fire[4, 5] = 3
        smoke[9, 10] = 0.5
        assert native.core.env_scan(fire, smoke) == (True, True)

        rng = np.random.default_rng(7)
        t = rng.integers(0, T.NUM, size=(32, 32), dtype=np.int32)
        for _ in range(50):
            x0, y0, x1, y1 = [int(v) for v in rng.integers(0, 32, size=4)]
            pts = tcod.los.bresenham((x0, y0), (x1, y1))[1:-1]
            py_att = float(min(30, T.SOUND[t[pts[:, 0], pts[:, 1]]].sum() * 0.5)) if len(pts) else 0.0
            rs_att = native.core.sound_attenuation(t, T.SOUND, x0, y0, x1, y1)
            assert abs(py_att - rs_att) < 1e-9

        pos = np.array([[5, 5], [10, 10], [8, 8]], dtype=np.float32)
        sides = np.array([0, 1, 0], dtype=np.int8)
        idx = native.core.SpatialIndex(pos, sides, np.zeros(3, dtype=np.int8))
        assert idx.nearest_of_side(0, 7.0, 7.0)[0] == 2
        assert idx.nearest_of_side(1, 7.0, 7.0)[0] == 1
        idx.set_vehicles([(6, 5)])
        occ, mates = idx.context_cached(5.0, 5.0, 0, 0, True)
        assert occ[7] == -1  # (dx=+1, dy=0) -> (6, 5) occupied by vehicle
        seg = idx.segment_near(0.0, 0.0, 12.0, 12.0, 2.2, 0.02)
        assert [k for k, _ in seg] == [0, 1, 2]
        assert idx.friend_in_cone(0.0, 0.0, 10.0, 10.0, 0, -1, 0.04, 12.0, False) is True
        assert idx.friend_in_cone(0.0, 0.0, 10.0, 0.0, 0, -1, 0.04, 12.0, False) is False


def test_multistorey_medical_orders_crew_reinforce_and_ammo_dump():
    from fow import ai, ammo, crew, doctrine, enlist, floors, loot, medical, medevac, orders, scenarios
    from fow.entities import Item

    # 1. Upper walls block LOS, cellars do not fall upward, and seated empty mag refills from loose rounds
    g = field(64, 48)
    p = g.player
    p.z = -1
    floors.fall(g, p)
    assert p.z == -1, "cellar occupant must never fall upward"
    p.z = 0

    gun = Item("m1_carbine")
    gun.loaded = 0
    gun.mag_item.loaded = 0
    p.invent.slots["primary"] = gun
    p.weapon = gun
    for it in list(p.inv):
        if it.t.kind == "mag":
            p.remove_item(it)
    p.add_item(Item(ammo.ammo_id(gun.t.cal), 15))
    assert ammo.needs_refill(p, gun)
    assert ammo.reload(g, p, gun) is not None and gun.loaded == 15

    # 2. Badly wounded player gets an urgent medical objective that is never deferred
    p.body.blood = 2400
    assert medevac.needs_medical_attention(g) and medevac.critical_wounds(g)
    bk = orders.book(g)
    med = next((o for o in bk if o["key"] == "medical"), None)
    assert med is not None and med["governing"] and not med["deferred"]

    # 3. Vehicle smoke dischargers & retreat on target=None & break_contact rally point
    v = tank(g, 20, 20, vid="tiger")
    assert v.smoke > 0
    before_sm = v.smoke
    assert ai._pop_vehicle_smoke(g, v) is True and v.smoke == before_sm - 1
    sq = v.squad
    if sq is None:
        sq = ai.Squad(v.side, v.nation, "tank", "1st Tank")
        sq.vehicles.append(v)
        v.squad = sq
        g.squads.append(sq)
    o_bc = doctrine.make(g, "break_contact", None, sq)
    assert o_bc.target is not None

    # 4. Automatic seamless crew reinforcements for an undermanned tank
    v.crew = max(1, v.vt.crew - 2)
    v.ai["crew_draft"] = -999
    before_n = len(g.actors)
    crew.reinforce_tick(g)
    assert any(a.ai.get("crew_for") == v.id for a in g.actors) or len(g.actors) > before_n

    # 5. Physical lootable ammo dump holds large real stocks for its owning side
    g.map.set(25, 25, "ammo_stack")
    g.map.refresh()
    added = loot.stock_ammo_dump(g, 25, 25)
    assert added >= 10
    assert len(g.map.items_at(25, 25)) >= 10

    # 6. Enlist mission_point resolves stores and places them on walkable ground
    g_en = field(64, 48)
    enlist.setup(g_en, [])
    pt = scenarios.mission_point(g_en)
    assert pt is not None and g_en.map.walk[pt[0], pt[1]]

