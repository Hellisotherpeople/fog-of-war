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


def test_round5_combat_ux_floors_medical_morale_and_native_parity():
    import numpy as np
    from fow import actions as A, ai, combat, crew, doctrine, fires, floors, medical as MED, native, senses, vdamage as VD
    from fow.body import Wound
    from fow.entities import Item
    from fow.play import PlayState
    from fow.settings import Settings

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
    ps = PlayState(_FakeApp(), g)

    # 1. Tank-vs-tank targeting and lane blocker never crash and report blocker name
    pv = tank(g, 20, 20, vid="m4")
    ev = tank(g, 36, 20, vid="tiger", side="axis")
    mid = tank(g, 28, 20, vid="m4")
    assert VD.lane_blocker(g, pv, ev.x, ev.y, ev) is mid
    p.x, p.y = 20, 22
    g.set_actor_at(p)
    assert A.enter_vehicle(g, p, pv, force_crew=True) is not None
    g.map.visible[ev.x, ev.y] = True
    ps.mode = "target"
    ps.pending = {"mg": False}
    lines, title = ps.describe_tile(ev.x, ev.y, targeting=True)
    assert any("LANE BLOCKED" in txt for txt, _ in lines)
    A.exit_vehicle(g, p)
    ps.mode = "normal"

    # 2. Multi-storey _target_at uses player_can_see_actor (no AttributeError)
    up_e = enemy(g, 10, 10)
    g.pop_actor_at(up_e, up_e.x, up_e.y, 0)
    up_e.z = 1
    g.set_actor_at(up_e, 10, 10, 1)
    g.map.visible[10, 10] = True
    ps._target_at((10, 10))

    # 3. Repeat hit on OUT fuel tank never repairs it back to DAMAGED
    v_fuel = tank(g, 14, 30, vid="m4")
    v_fuel.parts["fuel"] = VD.OUT
    VD.break_part(g, v_fuel, "fuel", VD.DAMAGED, rehit=True)
    assert v_fuel.parts["fuel"] == VD.OUT

    # 4. Killing the last named crew_actor abandons the vehicle and awards credit
    v_named = tank(g, 14, 36, vid="m4", side="axis")
    v_named.crew = 1
    v_named.crew_actors = []
    nm = enemy(g, 14, 38)
    g.remove_from_map(nm)
    nm.vehicle = v_named
    v_named.crew_actors.append(nm)
    v_named.ai["seat_out"] = {}
    seat = next(iter(crew.manned(v_named)))
    nm.body.hp["head"] = 1
    VD.crew_hit(g, v_named, seat, p, "test", True, severity="killed")
    if not nm.alive:
        assert v_named.abandoned

    # 5. Squad.add_morale persists across squad_update recomputation
    sq = p.squad
    if sq is not None:
        sq.rep.pop("morale_mod", None)
        ai.squad_update(g, sq)
        base_m = sq.morale
        sq.add_morale(10.0)
        ai.squad_update(g, sq)
        assert sq.morale > base_m + 5.0

    # 6. Medical recover heals infections/clears recovering even at full HP/blood, and finish_surgery clears amputated wounds
    pt = man(g, 25, 25)
    pt.body.hp["l_leg"] = 0
    w_amp = Wound("l_leg", 5.0, "bullet")
    w_amp.tourniquet = True
    w_amp.fracture = True
    pt.body.wounds = [w_amp]
    MED.finish_surgery(g, None, pt)
    assert "l_leg" in pt.body.amputated
    assert not any(w.tourniquet or w.fracture for w in pt.body.wounds)
    pt.ai["recovering"] = g.turn
    for part in pt.body.hp:
        if part != "l_leg":
            pt.body.hp[part] = pt.body.max[part]
    pt.body.blood = 5000.0
    MED.recover(g, pt, 30)
    assert pt.ai.get("recovering") is None

    # 7. fires.start records mission['side'] so observer fire adjustment can run
    if g.fires and g.fires.batteries:
        b = g.fires.batteries[0]
        g.fires.start(g, b, ("map", (g.sector.x, g.sector.y), (20, 20)), rounds=4, silent=True)
        assert b.mission["side"] == b.side
        b.mission = None

    # 8. Rust native smoke drift zero-pads edges (no toroidal wrap) and SpatialIndex ignores upstairs actors on ground floor
    if native.core is not None:
        sm = np.zeros((10, 10), np.float32)
        sm[9, 5] = 5.0
        out = native.core.diffuse(sm, 1, 0, True, False)
        assert float(out[0, 5]) == 0.0
        pos = np.array([[5.0, 5.0], [6.0, 5.0]], np.float32)
        sides = np.array([0, 1], np.int8)
        flags = np.array([0, 0], np.int8)
        zs = np.array([0, 1], np.int8)
        idx = native.core.SpatialIndex(pos, sides, flags, zs)
        occ, _mates = idx.context_cached(5.0, 5.0, 0, 0, False)
        # (6, 5) is offset (1, 0) -> index (1+1)*3 + (0+1) = 7; upstairs enemy at z=1 must NOT block ground floor
        assert occ[7] == 0


def test_round6_zview_cover_target_sort_counters_sitrep_warfilm_and_fixes():
    from fow import ammo, audio, difficulty, floors, footprint, parked, sitrep, skills, soundpack, sprites, vlayout
    from fow.data.items import ITEMS
    from fow.data.vehicles import VEHICLES
    from fow.entities import Item
    from fow.play import Key, PlayState
    from fow.settings import Settings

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
    ps = PlayState(_FakeApp(), g)

    # 1. Z-level looking from the ground ([ / ] / 0 / Esc) on multi-storey buildings
    rect = (12, 12, 6, 6)
    for x in range(12, 18):
        for y in range(12, 18):
            g.map.set(x, y, "wall_brick" if (x in (12, 17) or y in (12, 17)) else "floor_wood")
    g.map.set(14, 12, "window")
    g.map.set(13, 13, "stairs")
    g.map.set(15, 13, "trapdoor")
    g.map.buildings.append(rect)
    g.map.__dict__.setdefault("storeys", {})[rect] = 2
    g.map.refresh()
    floors.build(g.map, rect, "house", 0.0, g.rng, storeys=2)
    assert floors.storey_bounds(g.map) == (-1, 1)
    assert ps.view_z_now() == 0
    ps.on_key(Key(char="]"))
    assert ps.view_z_now() == 1
    ps.on_key(Key(char="["))
    assert ps.view_z_now() == 0
    ps.on_key(Key(char="["))
    assert ps.view_z_now() == -1
    ps.on_key(Key(char="0"))
    assert ps.view_z_now() == 0

    # 2. Automatic situational cover finder chooses directional cover away from enemy
    p.x, p.y = 30, 24
    g.set_actor_at(p)
    foe = enemy(g, 42, 24)
    g.map.set(32, 24, "wall_stone")
    g.map.set(31, 24, "foxhole")
    g.map.refresh()
    g.map.explored[:, :] = True
    g.map.visible[:, :] = True
    res = ps.find_best_cover(radius=10)
    assert res is not None and (res[0], res[1]) != (p.x, p.y) and res[2] > res[3]
    ps.cmd_seek_cover()
    assert ps.travel_path and ps.__dict__.get("_seeking_cover")

    # 3. Configurable target sorting (closest / threat / officers / vehicles)
    ps.stop_auto()
    off = enemy(g, 38, 24, role="officer")
    off.rank = 10
    ev = tank(g, 44, 24, vid="tiger", side="axis")
    g.map.visible[:, :] = True
    ps.app.settings["target_sort"] = "closest"
    assert ps.visible_targets()[0] is off
    ps.app.settings["target_sort"] = "vehicles"
    assert ps.visible_targets()[0] is ev
    ps.app.settings["target_sort"] = "officers"
    assert ps.visible_targets()[0] is off

    # 4. Situation report passes new enemy/vehicle intel to side Brain and rewards player
    mate = man(g, p.x + 2, p.y, role="nco")
    mate.rank = 4
    g.brains[p.side].contacts.clear()
    rep0 = g.duty.rep
    ok, cost = sitrep.give_report(g)
    assert ok and cost > 0
    assert ev.id in g.brains[p.side].contacts and foe.id in g.brains[p.side].contacts
    assert g.duty.rep > rep0

    # 5. War Film sound pack loads all cinema slots including Wilhelm death_scream and MG42 bursts
    assert "warfilm" in soundpack.packs()
    pb = soundpack.PackBank("warfilm", audio.Bank())
    assert pb.get("death_scream") is not None and pb.get("sonar") is not None and pb.get("ping") is not None
    assert pb.gun("mg42", ITEMS["mg42"], False, 8) is not None

    # 6. Wargame counters paint cleanly for infantry and vehicles
    c_inf = sprites.paint_counter("germany", "mg", border="enemy", echelon=2, status="pin")
    c_tnk = sprites.paint_counter("usa", "tank", border="player", echelon=3, facing=0, turret=2)
    assert c_inf.shape == (64, 64, 4) and c_tnk.shape == (64, 64, 4)

    # 7. Scale fixes (vehicle footprints + parked aircraft) & core audit fixes
    assert footprint.vehicle_size(VEHICLES["motorcycle"]) == (1, 1)
    assert footprint.vehicle_size(VEHICLES["carrier"]) == (2, 1)
    assert footprint.vehicle_size(VEHICLES["nebelwerfer"]) == (2, 1)
    assert parked.box("bf109", 0)[0] >= 5 and parked.box("b17", 0)[0] >= 15
    assert vlayout.bearing(0, 10, 10, 10, 5) > 0          # East-facing hit from North = Left (+90 deg)
    g.setup["difficulty"] = "recruit"
    g.__dict__.pop("difficulty", None)
    assert difficulty.assist(g, "lives", 0) == 3
    flamer = Item("m2_flamer")
    p.add_item(Item(ammo.ammo_id(flamer.t.cal), 5))
    assert ammo.best_source(p, flamer) is not None
    p.body.morphine = 40.0
    _, head_mult, _, _ = skills._wear(p)
    assert head_mult > 0.85                               # single syrette does not saturate 100% penalty


def test_round7_tactical_preview_overwatch_inventory_and_reman_squad():
    import tcod.console
    from fow import actions as A, ai, invui, overwatch, render, tactical_preview as TP
    from fow.entities import Item
    from fow.play import Key, PlayState
    from fow.settings import Settings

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
    p.x, p.y = 20, 24
    g.set_actor_at(p)
    ps = PlayState(_FakeApp(), g)
    g.map.explored[:, :] = True
    g.map.visible[:, :] = True

    # 1. Wall-aware blast preview, short-fall clamping, friendly-in-blast, backblast & danger-close
    gren = Item("mk2")
    p.add_item(gren)
    g.map.set(24, 24, "wall_brick")
    g.map.refresh()
    mate = man(g, 22, 24)
    ps.enter_mode("throw", (23, 24), {"item": gren})
    prev = TP.cursor_preview(g, ps)
    assert prev is not None and prev["cells"]
    coords = {(x, y) for x, y, _k in prev["cells"]}
    assert (25, 24) not in coords                         # wall at (24,24) blocks blast behind it
    assert any("Friendly in blast" in w for w, _ in prev["warnings"])
    # Aiming way past throw range clamps landing tile
    ps.cursor = (60, 24)
    prev_far = TP.cursor_preview(g, ps)
    assert prev_far["land"] is not None and prev_far["land"][0] < 60
    # AT launcher backblast warns on comrade behind tube and enclosed room
    baz = Item("bazooka")
    baz.loaded = 1
    p.add_item(baz)
    p.weapon = baz
    g.map.set(p.x, p.y, "floor_wood")
    g.map.refresh()
    behind = man(g, p.x - 1, p.y)
    ps.enter_mode("target", (p.x + 12, p.y), {"mg": False})
    prev_bb = TP.cursor_preview(g, ps)
    assert prev_bb is not None
    assert any("BACKBLAST" in w and behind.last_name in w for w, _ in prev_bb["warnings"])
    assert any("enclosed" in w for w, _ in prev_bb["warnings"])
    g.map.set(p.x, p.y, "grass")
    g.map.refresh()
    # Radio fire mission warns DANGER CLOSE near player/friendlies
    ps.enter_mode("radio_target", (p.x + 3, p.y), {"cb": ps._fire_mission})
    prev_rad = TP.cursor_preview(g, ps)
    assert any("DANGER CLOSE" in w for w, _ in prev_rad["warnings"])

    # 2. Enemy sightline intel and directional cover shields
    ps.mode, ps.cursor, ps.pending = "normal", None, None
    foe = enemy(g, 34, 24)
    g.map.set(21, 24, "sandbags")
    g.map.refresh()
    sides = TP.player_cover_sides(g)
    assert any(dx == 1 and dy == 0 and st in ("solid", "partial") for dx, dy, st in sides)
    # Tile behind brick wall is out of foe's LOS; open tile is in foe's LOS
    g.map.set(30, 24, "wall_brick")
    g.map.set(30, 23, "wall_brick")
    g.map.set(30, 25, "wall_brick")
    g.map.refresh()
    ti_hidden = TP.tile_threat_info(g, 29, 24, 0)
    ti_open = TP.tile_threat_info(g, 32, 24, 0)
    assert ti_hidden is not None and ti_hidden[0] == 0
    assert ti_open is not None and ti_open[0] >= 1

    # 3. Tactical Overwatch: sets via target-mode 'w' or '*', snap-fires when enemy enters lane, clears on move
    g.map.set(30, 24, "grass")
    g.map.set(30, 23, "grass")
    g.map.set(30, 25, "grass")
    g.map.set(24, 24, "grass")
    g.map.refresh()
    rifle = Item("m1_garand")
    rifle.loaded = 8
    p.add_item(rifle)
    p.weapon = rifle
    # Move friendlies out of the line of fire
    g.remove_from_map(mate)
    mate.x, mate.y = 10, 10
    g.set_actor_at(mate)
    g.remove_from_map(behind)
    behind.x, behind.y = 10, 11
    g.set_actor_at(behind)
    # Set overwatch watching east via target mode 'w'
    ps.enter_mode("target", (34, 24), {"mg": False})
    ammo_before = rifle.loaded
    assert overwatch.set_watch(g, p, 34, 24)
    assert overwatch.active(p) is not None
    # Rendering ASCII with active overwatch and cover shields works cleanly
    con = tcod.console.Console(120, 50, order="F")
    ps.mode = "normal"
    ps.render(con)
    # Trigger check: foe is in the east lane with clear LOS -> snap-fires!
    assert overwatch.check(g) is True
    assert rifle.loaded < ammo_before
    assert overwatch.active(p) is None
    assert g.__dict__.get("_overwatch_fired") == g.turn
    # Moving cancels active overwatch
    assert overwatch.set_watch(g, p, 34, 24)
    ps.do_move(0, 1)
    assert overwatch.active(p) is None

    # 4. Inventory ergonomics: 't' tops up partial magazines from loose ammo; 'p' tidies/repacks kit without item loss
    g.remove_actor(foe)
    from fow import ammo
    from fow.data.items import ITEMS
    mag_gun = next(t for t in ITEMS.values() if t.kind == "gun" and t.get("magtype") and t.mag >= 20)
    mag_id = mag_gun.magtype
    ammo_id = ammo.ammo_id(mag_gun.cal)
    m1 = Item(mag_id)
    m1.loaded = 5
    m2 = Item(mag_id)
    m2.loaded = 10
    loose1 = Item(ammo_id, 10)
    loose2 = Item(ammo_id, 10)
    assert p.add_item(m1) is not None
    assert p.add_item(m2) is not None
    assert p.add_item(loose1) is not None
    assert p.add_item(loose2) is not None
    scr = invui.InventoryScreen(ps, [])
    scr.top_up_mags()
    assert m1.loaded + m2.loaded == 35                    # +20 loose rounds packed into the two mags
    items_before = set(id(i) for i in p.invent.items() if i.t.stack <= 1)
    scr.tidy_kit()
    items_after = set(id(i) for i in p.invent.items() if i.t.stack <= 1)
    assert items_before == items_after

    # 5. Remanning an abandoned vehicle whose squad was marked gone revives the squad (no invariant violation)
    v = tank(g, 15, 36, vid="m4")
    vsq = v.squad
    v.crew = 0
    v.abandoned = True
    v.crew_actors.clear()
    vsq.members.clear()
    vsq.vehicles.clear()
    ai.squad_update(g, vsq)
    assert vsq.gone is True
    crewman = man(g, 15, 38, role="tank_crew")
    assert A.enter_vehicle(g, crewman, v, force_crew=True) is not None
    assert vsq.gone is False and v in vsq.vehicles


def test_autopilot_tank_commander_aid_dropoff_treatment_and_return():
    """Wounded tank commander on autopilot (A): driver takes them to the aid station, drops them off,
    returns to the line, commander heals on a cot until fit, then walks back and reclaims their tank."""
    from fow import actions as A, medical as MED, medevac as MV
    from fow.ai import Order
    from fow.body import Wound
    from fow.succession import set_autopilot
    from scene import post

    g = field(64, 48)
    p = g.player
    p.role = "tank_crew"
    p.inv.clear()
    # Friendly aid post at (12, 24) with a medic
    post(g, "aid", 12, 24)
    man(g, 12, 24, role="medic")
    # Player's tank starts at (34, 24), ordered to hold (34, 24)
    v = tank(g, 34, 24, side=p.side)
    v.crew = max(3, v.vt.crew)
    v.squad.order = Order("hold", target=(34, 24), radius=4, issued=0)
    g.pop_actor_at(p)
    p.x, p.y = v.x - 1, v.y
    g.set_actor_at(p)
    assert A.enter_vehicle(g, p, v, force_crew=True) is not None
    v.player_station = "commander"
    assert p.vehicle is v

    # Wound the commander badly enough that medical attention is the governing objective
    p.body.hp["torso"] = int(p.body.max["torso"] * 0.45)
    p.body.wounds.append(Wound("torso", 0.4, "shrapnel"))
    assert MV.needs_medical_attention(g)

    set_autopilot(g, True)
    # 1. Tank drives commander to the aid station and drops them off
    dropped = False
    for _ in range(180):
        g.world_turn()
        if p.vehicle is None and p.ai.get("return_vehicle") == v.id:
            dropped = True
            break
    assert dropped, "Commander should be driven to the aid station and dropped off"
    assert v.near(12, 24) <= 14, "Tank should have driven close to the aid post before dropping off"
    assert v.ai.get("auto_dest") is None, "Tank should clear auto_dest after drop-off so crew returns to the line"

    # 2. Commander enters the aid station and gets treated on a cot
    reached_aid = False
    for _ in range(60):
        g.world_turn()
        if MED.at_aid_post(g, p):
            reached_aid = True
            break
    assert reached_aid, "Dropped-off commander should walk into the aid station"

    # 3. Commander heals at the aid post, gets discharged fit, and walks back to reclaim their tank
    for _ in range(80):
        MED.recover(g, p, 90)
        if MED.fit_for_duty(p) and not MV.needs_medical_attention(g):
            break
    assert MED.fit_for_duty(p) and not MV.needs_medical_attention(g)

    returned = False
    for _ in range(240):
        g.world_turn()
        if p.vehicle is v:
            returned = True
            break
    assert returned, "Recovered commander on autopilot should walk back and reclaim their tank"
    assert p.ai.get("return_vehicle") is None
    set_autopilot(g, False)
    assert v.player_station == "commander"


def test_hop_on_tank_riding_intelligent_decisions_and_dismount():
    """Yelling 'Hop on!' invites non-subordinate friendly infantry, who decide intelligently based on
    heading, orders, suppression, and danger, and hop off cleanly on close contact."""
    from fow import actions as A, ai
    from fow.ai import Order, Squad

    g = field(64, 48)
    p = g.player
    # Tank facing East (2), advancing toward (55, 24); player is just a passenger (does not command anyone!)
    v = tank(g, 20, 24, side=p.side)
    v.facing = 2
    v.squad.order = Order("attack", target=(55, 24), radius=4, issued=0)
    g.pop_actor_at(p)
    p.x, p.y = 19, 24
    g.set_actor_at(p)
    assert A.enter_vehicle(g, p, v, ride_only=True) is not None

    # 1. Non-subordinate rifleman marching East toward (56, 24): should accept!
    sq_fwd = Squad(p.side, p.nation, "rifle", "2nd Section")
    sq_fwd.order = Order("attack", target=(56, 24), radius=4, issued=0)
    g.squads.append(sq_fwd)
    eager = man(g, 22, 24, squad=sq_fwd, role="rifleman")
    eager.fatigue = 35.0
    ok, why = A.evaluate_ride_invite(g, p, v, eager)
    assert ok and why == "yes"

    # 2. Non-subordinate rifleman dug in and holding ground right here: should decline ("holding_ground")!
    sq_hold = Squad(p.side, p.nation, "rifle", "3rd Section")
    sq_hold.order = Order("defend", target=(22, 26), radius=4, issued=0)
    sq_hold.arrived = True
    g.squads.append(sq_hold)
    holder = man(g, 22, 26, squad=sq_hold, role="rifleman")
    ok_h, why_h = A.evaluate_ride_invite(g, p, v, holder)
    assert not ok_h and why_h == "holding_ground"

    # 3. Non-subordinate rifleman heading West (opposite direction): should decline ("wrong_way")!
    sq_west = Squad(p.side, p.nation, "rifle", "4th Section")
    sq_west.order = Order("move", target=(2, 24), radius=4, issued=0)
    g.squads.append(sq_west)
    west = man(g, 18, 25, squad=sq_west, role="rifleman")
    ok_w, why_w = A.evaluate_ride_invite(g, p, v, west)
    assert not ok_w and why_w == "wrong_way"

    # 4. Pinned soldier under heavy suppression: should decline ("too_hot")!
    pinned = man(g, 21, 22, squad=sq_fwd, role="rifleman")
    pinned.suppression = 75.0
    ok_p, why_p = A.evaluate_ride_invite(g, p, v, pinned)
    assert not ok_p and why_p == "too_hot"

    # 5. Calling invite_riders boards eager soldier and leaves the decliners behind
    res = A.invite_riders(g, p, v)
    assert eager in res["accepted"]
    assert all(a not in res["accepted"] for a in (holder, west, pinned))
    if eager.vehicle is not v:
        assert A.enter_vehicle(g, eager, v, ride_only=True) is not None
    assert eager in v.passengers

    # 6. Close enemy contact makes volunteer hull rider jump clear into cover
    en = enemy(g, v.x + 8, v.y)
    ai._volunteer_riders_tick(g, v, [en])
    assert eager.vehicle is None and eager not in v.passengers


def test_auto_fuel_trucks_refuel_tanks_and_return_unused_stores():
    """Auto fuel trucks dispatch independently of ammo trucks, pump fuel into dry tanks (and flame tanks),
    and return unused fuel to sector stores on departure."""
    from fow import maintenance as MT, sustain

    g = field(64, 48)
    p = g.player
    sustain.stores(g.sector, p.side)["fuel"] = 120.0
    sustain.stores(g.sector, p.side)["ammo"] = 120.0

    v = tank(g, 30, 24, side=p.side)
    v.ai["fuel"] = 10.0
    v.ap = 0
    v.he = 0
    assert MT.low_on_fuel(v) and MT.low_on_ammo(v)

    # Both an ammo truck and a fuel truck can be dispatched simultaneously without blocking each other
    r_ammo = MT.call_truck(g, p.side, target=(v.x, v.y), why="test")
    r_fuel = MT.call_fuel_truck(g, p.side, target=(v.x, v.y), why="test")
    assert r_ammo and "ammunition truck" in r_ammo.lower()
    assert r_fuel and "fuel truck" in r_fuel.lower()

    ftruck = next(t for t in g.vehicles if MT.is_fuel_truck(t))
    # Move fuel truck next to the dry tank and pump fuel
    g.lift_vehicle(ftruck)
    ftruck.x, ftruck.y = v.x - 3, v.y
    g.place_vehicle(ftruck)
    fuel_before = v.ai["fuel"]
    cargo_before = ftruck.ai["fuel_cargo"]
    for _ in range(15):
        MT._refuel(g, v)
    assert v.ai["fuel"] > fuel_before + 30.0
    assert ftruck.ai["fuel_cargo"] < cargo_before

    # When the fuel truck leaves the map, leftover fuel is returned to sector stores
    leftover = ftruck.ai["fuel_cargo"]
    pool_before = sustain.stores(g.sector, p.side)["fuel"]
    MT._gone(g, ftruck)
    assert ftruck.dead
    assert sustain.stores(g.sector, p.side)["fuel"] >= pool_before + leftover / 5.0 - 0.01


def test_special_forces_roles_kits_skills_units_and_creator():
    """Special forces roles (commando, scout, paratrooper, saboteur) exist with full kits, skills,
    fieldcraft, special-unit assignments, and character-creator availability."""
    import random
    from fow import skills, stealth
    from fow.data.items import ITEMS
    from fow.data.roles import ROLES, ROLE_GRADES, SPECIAL_ROLE_LIST, build_kit, squad_template
    from fow.data.special import SPECIAL
    from fow.settings import Settings
    from fow.ui import CreatorState

    assert set(SPECIAL_ROLE_LIST) == {"commando", "scout", "paratrooper", "saboteur"}
    rng = random.Random(42)
    for role in SPECIAL_ROLE_LIST:
        assert role in ROLES and role in ROLE_GRADES
        assert role in skills.ROLE_SKILLS
        assert role in stealth.FIELDCRAFT
        for nat in ("usa", "uk", "germany", "ussr"):
            kit = build_kit(rng, nat, 1944.5, role)
            assert kit["wield"] in ITEMS, f"{role} ({nat}) missing valid wielded weapon"
            for iid, _cnt in kit["items"]:
                assert iid in ITEMS, f"{role} ({nat}) referenced unknown item {iid}"

    # Special forces units now map to genuine special forces roles
    assert SPECIAL["sas"]["role"] == "commando"
    assert SPECIAL["commando"]["role"] == "commando"
    assert SPECIAL["rangers"]["role"] == "commando"
    assert SPECIAL["lrdg"]["role"] == "scout"
    assert SPECIAL["sissi"]["role"] == "scout"
    assert SPECIAL["fallschirmjager"]["role"] == "paratrooper"
    assert SPECIAL["brandenburger"]["role"] == "saboteur"

    # Commando & recon squad templates actually field the new roles
    assert "commando" in squad_template(rng, "uk", 1944.5, "commando")
    assert "scout" in squad_template(rng, "uk", 1944.5, "recon")

    # Character creator exposes all special forces roles for selection
    class _App:
        settings = Settings()
        audio = None
        gfx = None
        states = []

    cr = CreatorState(_App())
    role_ids = {opt[1] for opt in cr.options("role")}
    for role in SPECIAL_ROLE_LIST:
        assert role in role_ids, f"Creator missing special forces role {role}"


def test_autopilot_obeys_squad_commander_orders_and_stays_out_of_trouble():
    """Autopilot ('A') prioritizes squad-commander tasks before survival/lull chores, handles
    digging on nearby earth and coming back to the leader, dresses bleeding mates beside you
    before neglect triggers, and stays with the commander instead of straggling into desertion."""
    from fow import ai, jobs, tiles as T
    from fow.body import Wound
    from fow.entities import Item

    g = field(64, 48)
    p = g.player
    sq = p.squad
    assert sq is not None
    # Put an NPC sergeant in command of the player's squad (well inside the map)
    g.pop_actor_at(p, p.x, p.y, p.z)
    p.x, p.y = 30, 24
    g.set_actor_at(p, p.x, p.y, p.z)
    sgt = man(g, p.x + 2, p.y, squad=sq, role="squad_leader")
    sgt.rank = p.rank + 3
    sq.leader = sgt
    sq.player_led = False
    sq.order.target = (sgt.x, sgt.y)
    g.__dict__["autopilot"] = True

    # 1. Even when hungry/thirsty, commander's 'down' order runs first and drops player prone immediately
    p.stance = 0
    p.ai.setdefault("needs", {})["hunger"] = 80.0
    p.ai["needs"]["thirst"] = 80.0
    p.add_item(Item("ration"))
    g.duty.give(g, "down", sgt)
    c = jobs.act(g, p, [], sq, "hold", 999)
    assert c is not None and p.stance == 2
    g.duty.update(g)
    assert not g.duty._tasks() and g.duty.strikes == 0

    # 2. Commander's 'dig' order while standing on non-diggable paved road steps onto adjacent earth and digs
    g.map.t[p.x, p.y] = T.ID["paved"]
    g.map.t[p.x + 1, p.y] = T.ID["grass"]
    g.map.refresh()
    p.stance = 1
    p.add_item(Item("shovel"))
    g.duty.give(g, "dig", sgt, target=(p.x, p.y))
    start_pos = (p.x, p.y)
    for _ in range(3):
        c = jobs.act(g, p, [], sq, "hold", 999)
        if c is None:
            break
    assert (p.x, p.y) != start_pos and T.DIG[g.map.t[p.x, p.y]]
    g.duty._tasks().clear()

    # 3. Drifting far from squad commander makes autopilot hustle back to stay out of desertion trouble
    g.pop_actor_at(p, p.x, p.y, p.z)
    p.x, p.y = sgt.x - 16, sgt.y
    g.set_actor_at(p, p.x, p.y, p.z)
    sq.last_contact = g.turn
    d0 = max(abs(p.x - sgt.x), abs(p.y - sgt.y))
    for _ in range(4):
        c = jobs.act(g, p, [], sq, "hold", 999)
        assert c is not None
    d1 = max(abs(p.x - sgt.x), abs(p.y - sgt.y))
    assert d1 < d0 and g.duty.desert_warn == 0

    # 4. Comrade bleeding heavily right beside player is dressed before duty._neglect triggers
    mate = man(g, p.x + 1, p.y, squad=sq, role="rifleman")
    mate.body.wounds.append(Wound(part="l_arm", kind="bullet", bleed=2.2))
    p.add_item(Item("bandage"))
    bleed0 = mate.body.bleed_rate()
    c = jobs.act(g, p, [], sq, "hold", 999)
    assert c is not None
    assert mate.body.bleed_rate() < bleed0


def test_weapon_bracing_ghosts_suppressive_fire_and_squad_smoke():
    """Cover weapon resting cuts dispersion/recoil/aim time; last-seen contacts render as honest
    fading ghosts that clear on direct sight and snap target cursor; 'S' lays suppressing fire
    that pins enemies behind cover; squad leaders can order 'Pop smoke'."""
    from fow import actions as A, ai, combat, sitrep, sprites, tactical_preview as TP, tiles as T
    from fow.entities import Item
    from fow.play import PlayState
    from fow.settings import Settings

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
    ps = PlayState(_FakeApp(), g)
    g.turn = 20
    p.moved_turn = 10
    p.stance = 1
    rifle = Item("m1_garand")
    rifle.loaded = rifle.t.mag
    p.invent.hands = rifle

    # 1. Weapon resting on adjacent sandbags cuts dispersion, recoil, and aim time
    tx, ty = p.x + 12, p.y
    assert combat.weapon_rested(g, p, tx, ty) == (False, "")
    d_open = combat.dispersion(g, p, rifle, tx, ty)
    t_open = combat.aim_time(p, rifle.t, game=g, tx=tx, ty=ty)
    r_open = combat.recoil_per_round(p, rifle.t, rested=False)

    g.map.t[p.x + 1, p.y] = T.ID["sandbags"]
    g.map.refresh()
    rested, why = combat.weapon_rested(g, p, tx, ty)
    assert rested and why == "sandbags"
    assert combat.dispersion(g, p, rifle, tx, ty) < d_open
    assert combat.aim_time(p, rifle.t, game=g, tx=tx, ty=ty) < t_open
    assert combat.recoil_per_round(p, rifle.t, rested=True) < r_open

    # 2. Last-seen enemy ghost: recorded when seen, shown when out of LOS, snapped by begin_target,
    #    inspected in describe_tile, and cleared honestly when player sees the empty tile again
    en = enemy(g, p.x + 10, p.y)
    g.map.explored[:, :] = True
    g.map.visible[:, :] = True
    sitrep.record_sightings(g)
    assert ("a", en.id) in p.ai.get("recon_log", {})

    # Enemy ducks behind fog of war
    g.turn += 5
    g.map.visible[en.x, en.y] = False
    ghosts = TP.last_seen_ghosts(g)
    assert any(gh["id"] == en.id and (gh["x"], gh["y"]) == (en.x, en.y) for gh in ghosts)
    lines, _ = ps.describe_tile(en.x, en.y, targeting=True)
    assert any("Last seen here" in ln[0] for ln in lines)
    assert any("suppressing fire" in ln[0].lower() for ln in lines)
    ps.begin_target()
    assert ps.mode == "target" and ps.cursor == (en.x, en.y)
    ps.mode, ps.cursor, ps.pending = "normal", None, None

    # Sprite rings for both infantry and vehicle ghosts render cleanly
    assert sprites.paint_ring("ghost").shape == (64, 64, 4)
    assert sprites.paint_ring("ghost_veh").shape == (64, 64, 4)

    # Enemy moves away and player sees the old tile empty -> ghost clears honestly
    old_ex, old_ey = en.x, en.y
    g.pop_actor_at(en, en.x, en.y, en.z)
    en.x, en.y = old_ex + 10, old_ey + 5
    g.set_actor_at(en, en.x, en.y, en.z)
    g.map.visible[old_ex, old_ey] = True
    g.map.visible[en.x, en.y] = False
    g.turn += 1
    sitrep.record_sightings(g)
    assert TP.ghost_at(g, old_ex, old_ey, 0) is None

    # 3. Deliberate suppressing fire pins an enemy ducked behind cover
    en2 = enemy(g, p.x + 9, p.y)
    en2.suppression = 10.0
    g.map.visible[en2.x, en2.y] = True
    cost = A.suppress_fire(g, p, en2.x, en2.y)
    assert cost and cost > 0
    assert en2.suppression > 20.0

    # 4. Squad leader 'Pop smoke' order assigns throw_smoke to nearest mate with a smoke grenade
    sq = p.squad
    sq.leader = p
    sq.player_led = True
    mate = man(g, p.x, p.y + 2, squad=sq, role="rifleman")
    mate.add_item(Item("m18_smoke"))
    ps._order_smoke((p.x + 8, p.y))
    assert mate.ai.get("throw_smoke") is not None
    assert mate.ai["throw_smoke"][:2] == (p.x + 8, p.y)


def test_sprite_64px_death_skills_and_fastpath_regressions():
    """Guard against 64px figure scaling crash, invalid skill keys on death, reload/squad crashes, and fastpath.path2d."""
    import numpy as np
    import tcod
    from fow import anim as AN, comrades, fastpath, skills, sprites as SP, ui as UI
    from tests.scene import enemy, field, man

    g = field()
    p = g.player
    g.player_fov()

    # 1. SpriteBank.build(64) must resize 96x96 figure masters instead of raising ValueError
    an = AN.Animator()
    fk = an.look(p, g, an.track(p, "walk"))
    bank = SP.SpriteBank()
    for sz in (32, 64, 96, 64):
        bank.build(sz)
        bank.figure(fk)

    # 2. comrades.teach & skills.use only record valid SKILLS keys; legacy 'observe'/'fieldcraft' survive death
    mate = man(g, p.x + 1, p.y)
    comrades.teach(g, mate, p)
    moved = p.__dict__.get("exp", {}).get("moved", {})
    assert "fieldcraft" not in moved and "observe" not in moved
    p.exp["moved"]["observe"] = [g.turn, "practice", 0.3, 0.3]
    p.exp["moved"]["fieldcraft"] = [g.turn, "practice", 0.2, 0.2]
    assert all(isinstance(r[0], str) for r in skills.lessons(p))
    foe = enemy(g, p.x + 2, p.y)
    g.kill(p, foe)
    assert g.game_over

    class _FakeApp:
        def __init__(self):
            self.settings = {"pictures": False, "widescreen_view": True, "display_mode": "sprites", "sprites": True}
            self.states = []
        def replace(self, st): self.states = [st]
        def push(self, st): self.states.append(st)
        def pop(self): self.states.pop()

    gos = UI.GameOverState(_FakeApp(), g)
    con = tcod.console.Console(110, 44)
    for pg in range(5):
        gos.page = pg
        gos.render(con)

    # 3. agents._collect_airman works when solo player has p.squad is None
    from fow.agents import _collect_airman
    g2 = field()
    g2.player.squad = None
    airman = man(g2, g2.player.x + 1, g2.player.y)
    _collect_airman(g2, airman)
    assert g2.player.squad is not None and airman in g2.player.squad.members

    # 4. fastpath.path2d returns valid contiguous shortest path and handles unreachable/trivial endpoints
    cost = np.ones((20, 20), np.int32)
    cost[10, :18] = 0
    pts = fastpath.path2d(cost, (2, 2), (17, 2))
    assert pts[0] == (2, 2) and pts[-1] == (17, 2)
    assert all(max(abs(x1 - x0), abs(y1 - y0)) == 1 and cost[x1, y1] > 0 for (x0, y0), (x1, y1) in zip(pts, pts[1:]))
    cost[10, :] = 0
    assert fastpath.path2d(cost, (2, 2), (17, 2)) == []
    assert fastpath.path2d(cost, (2, 2), (2, 2)) == [(2, 2)]









