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


def test_round2_combat_authority_ui_and_native_indexed():
    from fow import actions as A, combat, native, native_movement, tiles as T, vdamage as VD
    from fow.gamemap import Mine
    from fow.play import PlayState
    from fow.settings import Settings
    from fow.ui import OrdersState

    class _FakeApp:
        def __init__(self):
            self.settings = Settings()
            self.show_numbers = True
            self.audio = None
            self.gfx = None
            self.states = []

        def push(self, st):
            self.states.append(st)

        def pop(self):
            if self.states:
                self.states.pop()

    g = field(64, 48)
    p = g.player
    # 1. Rank-0 private cannot hijack squad command via F9
    p.rank = 0
    sq = p.squad
    if sq is not None:
        sgt = man(g, p.x + 1, p.y, squad=sq, rank=4)
        sq.leader = sgt
        sq.player_led = False
        ps = PlayState(_FakeApp(), g)
        ps.cmd_follow_me()
        assert not sq.player_led and sq.leader is sgt

    # 2. _order_plan_cache never shadows PlayState._order_plan method
    ps = PlayState(_FakeApp(), g)
    ps.order_plan({"kind": "move", "squads": [p.squad]}, (p.x + 5, p.y))
    assert callable(ps._order_plan)

    # 3. Mechanical hull-down protection & player tank smoke dischargers
    v = tank(g, 20, 20, vid="tiger")
    g.map.set(21, 20, "sandbags")
    g.map.refresh_at(21, 20)
    assert VD.is_hull_down(g, v, 30, 20)
    before_sm = v.smoke
    assert A.pop_vehicle_smoke(g, v) is True and v.smoke == before_sm - 1

    # 4. Direct-fire HE hits frontal armor aspect instead of roof (face=3)
    calls = []
    orig_hit = combat.hit_vehicle
    try:
        def _spy(*args, **kwargs):
            calls.append(kwargs.get("face"))
            return orig_hit(*args, **kwargs)
        combat.hit_vehicle = _spy
        combat.explode(g, v.x, v.y, 120, 2, attacker=None, source="75mm HE",
                       direct_vehicle=v, ox=v.x + 10, oy=v.y)
        assert calls and calls[0] is None
    finally:
        combat.hit_vehicle = orig_hit

    # 5. Native step_scores_indexed matches mine orientation (North mine penalizes (0, -1), not (-1, 0))
    if native.core is not None and hasattr(native.core, "step_scores_indexed"):
        g2 = field(32, 32)
        p2 = g2.player
        p2.x, p2.y = 15, 15
        g2.map.mines[(15, 14)] = Mine("ap", p2.side)
        g2.map.mines[(15, 14)].known.add(p2.side)
        g2.actor_array()
        handled, step = native_movement.choose(
            g2, p2, [], None, 0.0, None, 4, 0.0, False, None, None, 200.0, 100.0, False)
        assert handled and step != (0, -1)

    # 6. OrdersState renders cleanly with echelon badges and scrolling
    con = tcod.console.Console(120, 50, order="F")
    ost = OrdersState(_FakeApp(), ps)
    ost.render(con)


def test_round3_triage_hulldown_crew_audio_orders_and_interlocks():
    from fow import actions as A, ai, audio, bonds, jobs, maneuver, medical as MED, vdamage as VD
    from fow.body import Wound
    from fow.play import PlayState
    from fow.settings import Settings
    from fow.ui import Key, OrdersState

    class _FakeApp:
        def __init__(self):
            self.settings = Settings()
            self.show_numbers = True
            self.audio = None
            self.gfx = None
            self.states = []

        def push(self, st):
            self.states.append(st)

        def pop(self):
            if self.states:
                self.states.pop()

    # 1. Medical triage treats immediate arterial bleeder before minimal scratch; surgery clears amputated necrosis
    g = field(64, 48)
    doc = man(g, 20, 20, role="medic")
    minor = wounded(g, 21, 20)
    minor.body.wounds[0].bleed = 0.4
    minor.body.wounds[0].arterial = False
    minor.body.blood = 4400
    crit = wounded(g, 22, 20)
    crit.body.wounds[0].bleed = 5.5
    crit.body.wounds[0].arterial = True
    crit.body.blood = 2400
    assert MED.triage(crit.body) == 0 and MED.triage(minor.body) == 2
    ai.medic_act(g, doc, [])
    assert doc.ai.get("patient") == crit.id

    # Autopilot _medical_care uses MED.first_aid (never nonexistent MED.treat)
    p = g.player
    p.x, p.y = 20, 21
    g.set_actor_at(p)
    p.body.wounds.append(Wound("l_arm", 1.5, "bullet"))
    p.body.hp["l_arm"] = 10
    doc2 = man(g, 20, 22, role="medic")
    doc2.ai.pop("patient", None)
    assert jobs._medical_care(g, p, [], 30) is not None

    # Amputated limb with necrosis does not loop needs_surgery forever (and un-amputated necrosis works without .amputated)
    amp = wounded(g, 25, 20)
    amp.body.hp["l_leg"] = 0
    amp.body.wounds = [Wound("l_leg", 2.0, "bullet")]
    amp.body.wounds[0].necrosis = True
    assert MED.needs_surgery(amp.body)
    amp.body.amputated = {"l_leg"}
    amp.body.wounds[0].bleed = 0.0
    assert not MED.needs_surgery(amp.body)

    # 2. Hull-down frontal turret redirection hits turret_front, never turret_side
    v = tank(g, 30, 30, vid="tiger")
    v.facing = 2  # East
    v.turret = 2
    g.map.set(31, 30, "sandbags")
    g.map.refresh_at(31, 30)
    orig_strike = VD.L.strike
    orig_rand = g.rng.random
    try:
        VD.L.strike = lambda *a, **kw: ("hull_upper", 0.0, "L", 0.5)
        g.rng.random = lambda: 0.9  # bypass 60% bank bounce so turret redirection runs
        story = VD.resolve(g, v, 100, 50, 45, 30, None, "75mm AP", kind="ap")
        assert story["zone"] == "turret_front"
    finally:
        VD.L.strike = orig_strike
        g.rng.random = orig_rand

    # 3. Non-tank_crew reinforcement with crew_for properly enters partially manned vehicle as crew
    v2 = tank(g, 36, 30, vid="tiger")
    v2.crew = 2
    repl = man(g, 36, 31, role="at_soldier")
    repl.ai["crew_for"] = v2.id
    assert A.enter_vehicle(g, repl, v2) is not None
    assert repl in v2.crew_actors and v2.crew == 3

    # 4. OrdersState 'g' locate focuses camera cleanly without cam.center AttributeError
    ps = PlayState(_FakeApp(), g)
    ost = OrdersState(ps.app, ps)
    ost.orders = [{"key": "obj0", "text": "Hold the ridge", "who": "HQ", "point": (32, 32)}]
    ost.sel = 0
    ost.on_key(Key(char="g"))
    assert ps.mode == "look" and ps.cursor == (32, 32)

    # 5. Audio._pick resolves previously dropped combat SFX & is_night() called properly
    au = audio.Audio(Settings())
    if au.bank is not None:
        for k in ("rifle", "pop", "digging", "melee", "crash"):
            assert au._pick(k, None, 0, False, None) is not None

    # 6. Maneuver preview & infiltration kind are in sync
    assert maneuver.shows("ambush") and maneuver.shows("feuerueberfall")
    assert maneuver.base_kind("infiltration") == "flank"

    # 7. bonds.new_man does not penalize veterans' opinion of the player
    vet = man(g, 10, 10, squad=p.squad)
    vet.ai["op"] = 25.0
    rookie = man(g, 11, 10, squad=p.squad)
    bonds.new_man(g, rookie, p.squad)
    assert vet.ai["op"] == 25.0

    # 8. Self-redressing without a spare bandage does not rip off existing bandage
    p2 = g.player
    for it in list(p2.inv):
        if it.t.kind == "medical":
            p2.remove_item(it)
    w_band = Wound("r_arm", 1.0, "bullet")
    w_band.bandaged = True
    p2.body.wounds = [w_band]
    ps._self_treat_do(("redress", "r_arm"))
    assert w_band.bandaged is True


def test_round4_skysea_strategic_needs_body_maneuver_kitstrip_and_going():
    """Verify Round 4 fixes across vehicle routes, broken canteens, tourniquet priority, heatstroke,
    kitstrip Sample stacking, going atditch blocking, politics relief/defy, and afteraction timeline."""
    from fow import afteraction, body as B, going, kitstrip, maneuver, needs, politics, skysea, skysea_missions, weather_director
    from fow.body import Wound
    from fow.entities import Item
    from fow.data.ranks import GENERAL
    from tests.scene import enemy, field, man, tank

    g = field()
    p = g.player

    # 1. Vehicle-only squad maneuver.route() passes crush to vehicle_map without TypeError
    v = tank(g, 25, 25, vid="m4")
    v.squad.members.clear()
    res = maneuver.route(g, v.squad, (35, 25))
    assert res is None or len(res["route"]) >= 2

    # 2. Broken canteen (condition=0, uses>0) does not trap needs.act() in an infinite drink loop
    a = man(g, 15, 15, squad=p.squad)
    for it in list(a.inv):
        if it.t.tool in ("canteen", "ration"):
            a.remove_item(it)
    broken = Item("canteen")
    broken.condition = 0.0
    broken.uses = 4
    a.add_item(broken)
    needs.of(a)["thirst"] = 80.0
    t_before = needs.of(a)["thirst"]
    cost = needs.act(g, a, [], a.squad)
    assert cost is None or needs.of(a)["thirst"] < t_before

    # 3. Body.tourniquet() prioritizes arterial bleed and returns the wound on the tourniqueted limb
    b = B.Body()
    w_minor = Wound("l_arm", 3.0, "bullet")
    w_art = Wound("r_leg", 1.5, "bullet")
    w_art.arterial = True
    b.wounds = [w_minor, w_art]
    picked = b.tourniquet(10)
    assert picked is w_art and w_art.tourniquet and not w_minor.tourniquet

    # 4. Environmental heat in Body.update() is not canceled by fever cooling when no fever occurred
    b2 = B.Body()
    b2.temp = 38.5
    b2.pain = 5.0
    b2.update(g.rng, 10)
    assert b2.temp == 38.5

    # 5. kitstrip.stacks() handles Sample magazines without AttributeError
    from fow.data.items import ITEMS
    s1 = kitstrip.Sample(ITEMS["mag_9mm_32_smg"])
    s2 = kitstrip.Sample(ITEMS["mag_9mm_32_smg"])
    stacked = kitstrip.stacks([s1, s2])
    assert len(stacked) == 1 and stacked[0][1].startswith("2x")

    # 6. going.words() blocks anti-tank ditches for vehicles
    g.map.set(28, 25, "atditch")
    g.map.refresh_at(28, 25)
    p.vehicle = v
    try:
        w = going.words(g, 28, 25)
        assert w is not None and w[1] == going.BLOCKED
    finally:
        p.vehicle = None

    # 7. afteraction.report() uses ago=0 for final death line and does not treat unseen killer's own visible list as player sight
    g.__dict__["trace"] = [dict(t=4200, x=p.x, y=p.y, stance=0, cover=0, sup=0, bleed=0.0, wounds=0,
                                mag=5, seen=0, aid=10, held=None, treating=False, moving=False)]
    killer = enemy(g, p.x + 20, p.y)
    killer.visible = [p]
    g.map.visible[killer.x, killer.y] = False
    rep = afteraction.report(g, killer)
    assert rep[-1][0] == 0
    assert any("not in your sight" in line for _, line, _ in rep)

    # 8. politics.defy() reduces patience so sacking is reachable, and politics starts lazily at GENERAL
    p.rank = GENERAL
    g.__dict__.pop("politics", None)
    politics.tick(g)
    if g.__dict__.get("politics") is not None:
        pat0 = g.politics["patience"]
        g.politics["credit"] = 50.0
        politics.defy(g)
        assert g.politics["patience"] < pat0

    # 9. weather_director front reset compares against st["front"], not newly rolled w["next"]
    from fow import weather
    st = weather_director.state(g)
    w = weather.state(g)
    st["front"] = 600
    w["next"] = 4000
    g.turn = 600
    weather_director.tick(g)
    assert st["front"] is None

    # 10. SkySea formation rotation places line-astern escort behind a flagship heading East (90 deg)
    ss = skysea.SkySea(g, g.sector.x, g.sector.y)
    flag = skysea.Ship("fletcher", "allies", "usa", 100.0, 100.0, 90.0)
    esc = skysea.Ship("fletcher", "allies", "usa", 100.0, 100.0, 90.0)
    esc.ai = dict(role="line", leader=flag.id, offset=(0, 4))
    ss.ships = [flag, esc]
    ss._ship_ai(esc)
    # Heading 90 (East) -> astern is West (270 deg), not East (90 deg)
    assert 200.0 <= esc.order_hdg <= 340.0

    # 11. Commander vehicle displacement, dismount, and order_mount
    from fow import actions as A
    v3 = tank(g, 40, 25, vid="m4")
    v3.crew = v3.vt.crew
    intruder = man(g, 40, 26, role="tank_crew", squad=v3.squad)
    g.remove_from_map(intruder)
    intruder.vehicle = v3
    v3.crew_actors.append(intruder)
    p.x, p.y = 40, 27
    g.set_actor_at(p)
    v3.ai["player_tank"] = True
    # Pulling rank displaces the intruder and puts the player in a crew seat
    assert A.enter_vehicle(g, p, v3, force_crew=True) is not None
    assert p.vehicle is v3 and v3.player_crewed and intruder.vehicle is None
    # Ordering nearby subordinates to mount up boards them onto the hull
    rider = man(g, 41, 25, squad=p.squad)
    boarded, coming = A.order_mount(g, p, v3, as_crew=False)
    assert boarded >= 1 and rider in v3.passengers
    # Ordering riders off dismounts them cleanly
    assert A.dismount_vehicle(g, v3, crew=False, riders=True, keep=p) >= 1
    assert rider not in v3.passengers and rider.vehicle is None
    A.exit_vehicle(g, p)





