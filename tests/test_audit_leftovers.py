"""What the audit left for a decision, decided: each test pins the call that was made.

    python -m pytest -q tests/test_audit_leftovers.py
"""
from __future__ import annotations

import math
import os
from types import SimpleNamespace

from scene import (Game, command_field, enemies, enemy, field, house, man, objective, post, put, section, soldier,
                   tank, turns, until, vehicle, wounded)

from fow import actions as A
from fow import combat as C
from fow import floors as F
from fow import tiles as T
from fow.ai import Order
from fow.constants import other_side
from fow.entities import Item
from fow.streaming import ensure


def world(theatre="bocage44", nation="usa", scenario="front", seed=9, **setup):
    """The moving world round a rifleman, with a small circle of it lived (the tests here are about the
    window, not about how much is in it)."""
    g = Game(theatre, nation, "rifleman", seed=seed,
             setup=dict(dict(battlefield="standard", scenario=scenario, reality_radius=120), **setup))
    return g, ensure(g)


def stride(g, land, dx, dy=0):
    """The player some way off, and the window rebuilt round him."""
    g.remove_from_map(g.player)
    g.player.x += dx
    g.player.y += dy
    land.refresh(g, force=True)


def inside_circle(g, land, pos):
    return math.dist(pos, g.player.pos) <= land.radius


# ------------------------------------------------------------------ 1. the men behind the wire
def test_camp_prisoners_are_prisoners_and_nobody_shoots_them():
    from fow import camp, commander
    g = field(90, 70)
    ours, theirs = g.player.side, other_side(g.player.side)
    camp.build(g)
    camp.populate(g, 12)
    held = [a for a in g.actors if a.ai.get("camp_prisoner")]
    assert len(held) == 12 and all(a.side == theirs for a in held)
    # hands up, disarmed: not a target, not a contact, not a man who holds ground or counts as strength
    assert all(a.state == "surrendered" and not a.active and a.weapon is None for a in held)
    assert all(a.squad is None for a in held)                # (no squad: no strength on anybody's staff map)
    x0, y0, w, h = g.camp["rect"]
    cage = objective(g, g.camp["x"], g.camp["y"], "the cage", radius=14, owner=ours)
    section(g, x0 + 4, y0 - 3, 4)                            # rifles of the guards' side at the wire, looking in
    start = [a.pos for a in held]
    turns(g, 40)
    assert all(a.alive and not a.body.wounds for a in held)
    assert not any(e in held for a in g.actors if a.side == ours for e in a.visible)       # (in nobody's sights)
    here = commander._presence(g, cage)
    assert here[theirs] == 0 and here[ours] > 0 and cage.owner == ours and not cage.contested
    assert any(a.pos != s for a, s in zip(held, start))      # (and they still mill about inside the wire)
    assert all(x0 <= a.x <= x0 + w and y0 <= a.y <= y0 + h for a in held)


# ------------------------------------------------------------------ 2. an attack has something to take
def test_an_attack_ordered_before_the_front_forms_is_a_counter_attack_on_their_lodgement():
    for sid in ("assault", "crossing", "village_fight", "mine_sweep"):
        g = Game("sicily43", "italy", "rifleman", seed=1, setup=dict(battlefield="standard", scenario=sid))
        p = g.player
        assert g.mission["kind"] == "take"
        theirs = [o for o in g.map.objectives if o.owner == other_side(p.side)]
        assert theirs, f"{sid}: every objective was the attacker's own before he had moved"
        assert g.sector.control == other_side(p.side)
        if sid == "assault":
            # (and the counter-attack walks down to the beach: only the side that came by sea is in boats)
            assert g.attacker == p.side and g.att_edge != g.sector.sea_edge
            assert not any(v.side == p.side and v.vid == "lcvp" for v in g.vehicles)


# ------------------------------------------------------------------ 3-5. upstairs
def test_a_man_upstairs_can_step_up_to_the_window_and_stays_in_the_room():
    g = field()
    hs = house(g, 20, 20)
    p, foe = g.player, enemy(g, 12, 12)
    (wx, wy), (fx, fy) = hs.window, hs.inside
    assert not T.WALK[F.tile_at(g.map, wx, wy, 1).id]          # (no boot goes through it on the ground)
    assert F.walkable(g.map, wx, wy, 1) and F.floor_under(g.map, wx, wy, 1)
    for a in (p, foe):                                       # the same rule for the player and everyone else
        home = a.pos
        put(g, a, fx, fy, 1)
        for _ in range(30):                                  # (he used to fall out of it one time in eight)
            assert A.move(g, a, wx - fx, wy - fy)
            assert a.pos == (wx, wy) and a.z == 1 and g.actor_at(wx, wy, 1) is a
            assert A.move(g, a, fx - wx, fy - wy) and a.pos == (fx, fy) and a.z == 1
        put(g, a, *home)
    put(g, p, fx, fy, 1)
    assert F.step_path(g, p, wx, wy) and p.pos == (wx, wy) and p.z == 1
    # and out over the sill is his own decision
    assert A.climb(g, p, -1) and p.z == 0 and p.pos == (wx, wy)


def test_flame_and_rockets_reach_the_upper_window(monkeypatch):
    g = field()
    hs = house(g, 20, 20)
    p, foe = g.player, enemy(g, 12, 12)
    wx, wy = hs.window
    put(g, foe, wx, wy, 1)
    # a rocket at him bursts on his storey
    put(g, p, *hs.street[5])
    seen = []
    with monkeypatch.context() as mp:
        mp.setattr(C, "_explode", lambda game, x, y, *a, **k: seen.append((x, y, k.get("z"))))
        w = Item("bazooka")
        for _ in range(8):
            w.loaded = 1
            C.fire_launcher(g, p, w, wx, wy, foe)
    assert (wx, wy, 1) in seen
    # and the flame gets to him
    put(g, p, *hs.street[3])
    w = Item("m2_flamer")
    hp = sum(foe.body.hp.values())
    for _ in range(6):                                       # (the jet wanders a little)
        w.loaded = 5
        C.fire_flamer(g, p, w, wx, wy)
    assert foe.body.burning or not foe.alive or sum(foe.body.hp.values()) < hp, "the man at the upper window was immune"


def test_a_rocket_from_the_back_of_his_own_carrier_clears_it(monkeypatch):
    g = field()
    p = g.player
    v = vehicle(g, 20, 20, "m3_ht")
    cells = sorted(v.cells())
    assert len(cells) > 1
    (x0, y0), (x1, y1) = cells[0], cells[-1]                 # he fires from one end of her over the other
    aim = (x1 + (x1 - x0) * 6, y1 + (y1 - y0) * 6)
    hit = []
    monkeypatch.setattr(C, "hit_vehicle", lambda game, veh, *a, **k: hit.append(veh))

    def rockets():
        del hit[:]
        w = Item("bazooka")
        for _ in range(6):
            w.loaded = 1
            C.fire_launcher(g, p, w, *aim)
        return v in hit

    put(g, p, 2 * x0 - x1, 2 * y0 - y1)                      # standing behind her on the ground: into her tail
    assert rockets()
    g.pop_actor_at(p)
    p.x, p.y, p.vehicle = x0, y0, v
    assert not rockets()


def test_a_floor_between_two_men_is_a_floor():
    from fow import melee as M
    from fow import senses as S
    g = field()
    house(g, 20, 20)
    p, foe = g.player, enemy(g, 12, 12)
    x, y = 26, 23                                            # in the room, well away from the stairs
    put(g, p, x, y, 0)
    put(g, foe, x + 1, y, 0)
    assert S.can_detect(g, p, foe) and S.can_detect(g, foe, p)
    put(g, foe, x, y, 1)                                     # right over his head
    assert not S.can_detect(g, p, foe) and not S.can_detect(g, foe, p)      # (arm's length, and a ceiling)
    g.player_fov()
    assert not S.player_can_see_actor(g, foe)
    hp = dict(foe.body.hp)
    for _ in range(10):
        M._attack(g, p, foe)
    assert foe.body.hp == hp and not foe.body.wounds
    # a clinch does not hold through the floor either
    p.ai["grapple"], foe.ai["grapple"] = foe.id, p.id
    assert M.grappling(g, p) is None and "grapple" not in p.ai


# ------------------------------------------------------------------ 6-8. the war beyond the circle
def test_mortars_are_where_the_order_of_battle_puts_them():
    g, land = world()
    spare = lambda: [sq for sq in land.squads.values() if sq.kind == "mortar" and getattr(sq, "no_count", False)]
    assert len(spare()) <= 2                    # (the platoon of the sector the game began in, a side)
    seen = set(land.maps)
    stride(g, land, 150)                        # new ground is made as he goes: it brings no platoon of its own
    stride(g, land, 150)
    assert set(land.maps) - seen
    assert len(spare()) <= 2
    assert [sq for sq in land.squads.values() if sq.kind == "mortar"]


def test_the_observer_reports_what_the_guns_really_did():
    from collections import Counter
    g, land = world()
    st, fires = g.strategic, g.support.fires
    guns = SimpleNamespace(side=g.player.side)               # (whose rounds they are is all the reckoning asks)
    enemy_side = other_side(g.player.side)
    seen = 0
    for key, units in land.sector_units(g).items():
        if key not in st.materialized or not sum(units[enemy_side].values()):
            continue
        before = Counter(units[enemy_side])
        report = fires._sector_effect(g, guns, dict(target=("sector", key, None), weight=300.0))
        after = Counter(land.sector_units(g)[key][enemy_side])   # (what the next tick will count there)
        lost = before - after
        assert (report == "no observed effect") == (not lost), (key, report, lost)
        if lost:
            seen += 1
            assert Counter(st.at(*key).units[enemy_side]) == after    # the counter and the men agree
            assert ("infantry section" in report) == bool(lost["inf"])
    assert seen, "no enemy anywhere in the lived world lost a section to three hundred rounds"


def test_help_from_the_rear_starts_inside_the_simulated_circle(monkeypatch):
    from fow import counterintel, medevac
    g, land = world()
    p = g.player
    for r in g.map.gen_positions:
        if r.get("kind") == "aid":
            r["destroyed"] = True                 # no aid post: the bearers come up from the rear
    src, where = medevac._source(g, p.side)
    assert where == "the rear" and inside_circle(g, land, src)
    spot = []
    real = counterintel.checkpoint
    monkeypatch.setattr(counterintel, "checkpoint", lambda game, side, pos: spot.append(pos) or real(game, side, pos))
    ci = counterintel.state(g, p.side)
    ci["patrols"].clear()                         # (none out yet: one is sent up)
    ci["reports"].append(dict(at=g.turn, pos=p.pos, weight=30, what="a stranger"))
    assert counterintel.investigate(g, p.side)
    assert spot and inside_circle(g, land, spot[0])


def test_an_attack_into_the_next_sector_walks_there():
    from fow.game import EDGE_VEC
    g, land = world()
    side = g.player.side

    def ready(key):
        """The sections of ours standing in that sector that an attack could be made with."""
        return [sq for sq in g.squads if sq.side == side and sq is not g.player.squad and not sq.vehicles
                and sq.kind != "hq" and not getattr(sq, "no_count", False) and land.squad_key(sq) == key
                and len([a for a in sq.members if a.active and not a.downed]) >= 3]

    found = next(((src, (src[0] + dx, src[1] + dy), e) for src in sorted(land.maps)
                  for e, (dx, dy) in EDGE_VEC.items()
                  if (src[0] + dx, src[1] + dy) in land.maps and len(ready(src)) >= 2), None)
    assert found, "nowhere in the lived world do two of our sections stand beside loaded ground"
    here, dst, edge = found
    before = {sq.id: sq.order for sq in g.squads}
    g._sally(side, dst, edge)
    sent = [sq for sq in g.squads if sq.order is not before.get(sq.id)]
    assert sent
    x0, y0 = dst[0] * land.w - land.origin[0], dst[1] * land.h - land.origin[1]
    for sq in sent:
        assert land.squad_key(sq) == here and not sq.__dict__.get("sally")
        assert sq.order.kind == "attack"
        tx, ty = sq.order.target
        assert x0 <= tx < x0 + land.w and y0 <= ty < y0 + land.h     # into the next sector, not to a map edge
    turns(g, 6)
    g._sally_tick()
    assert all(a.state != "departed" for sq in sent for a in sq.members)


def test_a_step_over_a_sector_line_buys_no_quiet():
    from fow import threat
    g, land = world()
    t = threat._state(g)
    t["last"] = g.turn - 200
    key = t["sector"]
    for _ in range(land.w // 60 + 1):             # (a sector's width of strides: one of them crosses a line)
        stride(g, land, 60)
        if (g.sector.x, g.sector.y) != key:
            break
    assert (g.sector.x, g.sector.y) != key
    assert threat._state(g)["last"] == g.turn - 200 and threat._state(g)["sector"] != key


# ------------------------------------------------------------------ 9-12. small truths
def test_a_captured_paper_is_read_on_the_map_as_it_lies_now():
    from fow import logistics
    from fow.intelligence import map_origin
    g = field()
    p = g.player
    ox, oy = map_origin(g)
    it = Item("notebook")                                     # pencilled when the map's corner lay 150 further west
    it.data = dict(side=other_side(p.side), unit="an enemy company", written=g.turn, map_origin=(ox - 150, oy),
                   positions=[(987654, 180, 20)])
    logistics.turn_in_papers(g, p, it)
    c = g.brains[p.side].contacts[987654]
    assert (c.x, c.y) == (30, 20)                             # the window moved; the pencil marks did not


def test_the_warning_is_of_the_weather_that_is_coming():
    from fow import weather, weather_director
    g = field()
    w = weather.state(g)
    for now, nxt, warned in (("clear", "storm", True), ("storm", "clear", False), ("rain", "rain", False)):
        g.weather = w["kind"] = now
        w["coming"] = nxt
        g.turn = (g.turn // 60 + 1) * 60
        w["next"], w["last"] = g.turn + 300, g.turn
        weather_director.state(g)["front"] = None
        g.messages.clear()
        weather_director.tick(g)
        said = [m.text for m in g.messages if m.text in weather_director.WARN.get(nxt, ())]
        assert bool(said) == warned, (now, nxt, [m.text for m in g.messages])
        g.turn = w["next"]
        weather.tick(g)
        assert g.weather == nxt                               # and what was forecast is what arrives
    # asked early or not at all, the weather's own sequence of draws is the same
    seq = []
    for look in (True, False):
        g2 = field(seed=11)
        w = weather.state(g2)
        out = []
        for _ in range(6):
            if look:
                weather.coming(g2)
            g2.turn = w["next"]
            weather.tick(g2)
            out.append((g2.weather, w["next"], round(w["intensity"], 6), g2.wind))
        seq.append(out)
    assert seq[0] == seq[1] and len({kind for kind, *_ in seq[0]}) > 1


def test_a_run_code_reads_however_it_was_typed():
    from fow import runcode
    code = runcode.make(5, "bocage44", "usa", None, dict(scenario="assault", battlefield="standard"))
    want = runcode.parse(code)
    assert (want["seed"], want["theatre"], want["nation"]) == (5, "bocage44", "usa")
    body = code[4:]
    for typed in (code.lower(), "FOW " + body, "fow " + body.lower().replace("-", " "), "FOW" + body.replace("-", ""),
                  "  fow-" + body + "  ", code.replace("0", "O").replace("1", "l")):
        assert runcode.parse(typed) == want, typed
        assert runcode.looks_like(typed)
    assert runcode.parse(code[:-1] + ("A" if code[-1] != "A" else "B")) is None      # (a typo is still a typo)


# ------------------------------------------------------------------ 13. the works
def test_sappers_do_not_wait_at_an_empty_dump_for_ever():
    from fow import fieldworks as W
    from fow.sustain import stores
    for automatic in (True, False):
        g = command_field()
        a = soldier(g, 20, 20)
        sq = a.squad
        before = sq.order
        post(g, "depot", 20, 20)
        stores(g.sector, a.side)["materials"] = 0
        assert W.assign(g, sq, "sandbags", (26, 20), automatic=automatic)[0]
        p = W.projects(g)[0]
        for _ in range(W.STALL // 60 + 3):
            W.act(g, a, [])
            g.turn += 60
        if automatic:
            # the staff's own idea: given up, and the squad is a squad again
            assert p["status"] == "cancelled" and "construction" not in sq.rep and sq.order is before
            assert W.act(g, a, []) is None
        else:
            # the player's order: they wait, and say why
            assert p["status"].startswith("waiting") and sq.rep.get("construction") == p["id"]
            assert W.act(g, a, []) == 100


def test_a_dead_work_party_is_struck_off():
    from fow import fieldworks as W
    from fow.sustain import stores
    g = command_field()
    a = soldier(g, 20, 20)
    sq = a.squad
    man(g, 21, 20, squad=sq)
    before = sq.order
    post(g, "depot", 20, 20)
    stores(g.sector, a.side)["materials"] = 2
    assert W.assign(g, sq, "wall", (26, 20))[0]
    a.body.dead = True                                       # the one engineer
    g.turn = (g.turn // 120 + 1) * 120
    W.tick(g)
    assert W.projects(g)[0]["status"] == "cancelled"
    assert "construction" not in sq.rep and sq.order is before


# ------------------------------------------------------------------ 14. the workshop and the truck
def test_an_order_given_after_she_set_off_for_the_workshop_stands():
    from fow import maintenance, vdamage
    g = field()
    v = tank(g, 20, 20)
    v.parts["gun"] = vdamage.OUT
    pool = post(g, "motor_pool", 50, 22, half=3)
    shop = (pool["x"], pool["y"])
    maintenance._seek_repair(g, v)
    assert v.ai.get("to_repair") == shop and v.squad.order.target == shop
    g.turn += 30
    mine = v.squad.order = Order("move", target=(5, 20), radius=4, issued=g.turn, src="player")
    for _ in range(5):
        g.turn += 5
        maintenance._seek_repair(g, v)
    assert v.squad.order is mine and v.ai.get("to_repair") is None


def test_a_tank_whose_truck_is_gone_stops_waiting_for_it():
    from fow import maintenance
    g = field()
    v = tank(g, 20, 20)
    truck = vehicle(g, 50, 20, "gmc")
    truck.ai["cargo"] = 40                                   # (shells aboard: a supply truck)
    v.ap = v.he = 0
    assert maintenance.low_on_ammo(v) and maintenance.is_supply_truck(truck)
    maintenance._seek_supply(g, v)
    assert v.squad.order.kind == "resupply" and v.ai.get("to_truck") == truck.id
    assert v.squad.order.target == (truck.x, truck.y)
    truck.dead = True
    maintenance._seek_supply(g, v)
    assert v.squad.order.kind == "hold" and v.ai.get("to_truck") is None


# ------------------------------------------------------------------ 15-16. relief, the lull, sleep, the table
def test_a_relief_is_made_in_a_lull_not_under_fire():
    from fow import rear_cycle as RC
    g = field()
    tired, fresh = section(g, 20, 20, 3), section(g, 20, 30, 8)
    tired.initial = 12                                        # (three left of twelve)
    fresh.last_contact = g.turn - 5000
    tired.last_contact = g.turn - (RC.ROTATE_LULL - 60)       # shot at fourteen minutes ago: they hold
    RC.rotate(g)
    assert "relieved_by" not in tired.rep
    tired.last_contact = g.turn - (RC.ROTATE_LULL + 60)       # quiet a quarter of an hour: now
    RC.rotate(g)
    assert tired.rep.get("relieved_by") == fresh.id


def test_one_man_down_far_away_does_not_set_every_lull_to_dressing_him():
    from fow import consolidate as CO
    g = field()
    sq = section(g, 12, 20, 3)
    far = wounded(g, 12 + CO.RADIUS + 12, 20, down=True)      # (another section's man, a long way off)
    assert far.downed and far.side == sq.side
    dressing = lambda: [m for m in sq.members if m.ai.get("after", ("",))[0] == "dress"]      # noqa: E731
    CO.begin(g, sq)
    assert not dressing()
    CO.end(g, sq)
    put(g, far, 17, 20)                                       # (on their own ground he is theirs to see to)
    CO.begin(g, sq)
    assert dressing()


def test_a_prisoner_or_a_man_shot_down_wakes_nobody():
    from fow import sleep as SL
    g = field()
    sleeper, foe = man(g, 20, 20), enemy(g, 24, 20)

    def sleeps():
        sleeper.ai["sleeping"] = dict(stage=1, since=g.turn, entered=g.turn, quality=0.5)
        g._arr_turn = -1
        SL.act(g, sleeper)
        return SL.asleep(sleeper)

    assert not sleeps()                                         # a man on his feet at four paces
    foe.state = "surrendered"
    assert sleeps()
    foe.state = "ok"
    foe.body.hp["l_leg"] = foe.body.hp["r_leg"] = 0
    assert foe.downed and sleeps()


def test_plasma_does_not_bring_a_man_round_on_the_table():
    from fow import medical as MED
    g = field()
    medic, patient = man(g, 20, 20, role="medic"), man(g, 21, 20)
    b = patient.body
    for on_the_table in (True, False):
        if medic.medical("plasma") is None:
            assert medic.add_item(Item("plasma")) is not None
        b.blood, b.unconscious = 3000, 930
        if on_the_table:
            patient.ai["surgery"] = dict(by=medic.id, start=g.turn, end=g.turn + 900)
        else:
            patient.ai.pop("surgery")
        MED._first_aid(g, medic, patient)
        assert b.blood > 3000
        # (under the knife it is the anaesthetic that has him out; off it, shock, and the plasma mends that)
        assert b.unconscious == 930 if on_the_table else b.unconscious < 930


# ------------------------------------------------------------------ 17. barrels and saves
def test_a_barrel_cools_in_the_pack_as_well_as_in_the_hands():
    import pickle
    g = field()
    p = g.player
    w = Item("bar")
    assert w.t.heat > 0
    if p.weapon is not None:
        p.remove_item(p.weapon)
    assert p.add_item(w) is not None and p.wield(w)
    for _ in range(4):
        w.loaded, w.jammed = max(1, w.t.mag), False
        C.fire_weapon(g, p, w, p.x + 8, p.y, None)
    hot = w.heat
    assert hot > 0 and sum(1 for x in g.hot_guns if x is w) == 1
    p.weapon = None                                           # slung: nobody is holding it
    g = pickle.loads(pickle.dumps(g))                         # (and the list survives a save)
    w = g.hot_guns[0]
    turns(g, 3)
    assert 0 <= w.heat < hot
    until(g, lambda: w.heat == 0, int(hot) + 5)
    assert all(x is not w for x in g.hot_guns)
    # a save from before the list: the hot ones are found once
    del g.__dict__["hot_guns"]
    w.heat = 30.0
    assert w in g.player.inv
    g._migrate_save()
    assert sum(1 for x in g.hot_guns if x is w) == 1


def test_the_save_is_whole_before_it_is_forced_to_disk(tmp_path, monkeypatch):
    import gzip
    import pickle
    g = field()
    path = str(tmp_path / "whole.pkl")
    seen = []
    real = os.fsync

    def fsync(fd):
        with gzip.open(path + ".tmp", "rb") as f:             # (a missing trailer reads as a truncated stream)
            seen.append(isinstance(pickle.load(f), Game))
        return real(fd)

    monkeypatch.setattr(os, "fsync", fsync)
    g.save(path)
    assert seen == [True]
    assert Game.load(path).player.name == g.player.name


def test_any_kind_of_damage_falls_back_to_the_copy(tmp_path):
    import gzip
    import pickle
    g = field()
    path = str(tmp_path / "audit.pkl")
    g.save(path)
    g.save(path)                                              # (the second save leaves the first as .bak)
    assert os.path.exists(path + ".bak")
    whole = open(path, "rb").read()
    torn = bytearray(whole)
    for i in range(40, 104):
        torn[i] ^= 0xFF                                       # a stretch of the stream itself gone bad

    def packed(junk):
        with gzip.open(path, "wb") as f:
            f.write(junk)
        return open(path, "rb").read()

    for raw in (b"not a save",                                # not even the wrapping
                bytes(torn),
                packed(b"cfow.no_such_module\nNothing\n."),   # a class that isn't there
                packed(pickle.dumps({"not": "a game"})),      # a pickle of something else
                packed(b"\x80\x05h\x07.")):                   # a memo slot that was never written
        with open(path, "wb") as f:
            f.write(raw)
        g2 = Game.load(path)
        assert g2.__dict__.get("_recovered") and g2.player.name == g.player.name
    os.remove(path + ".bak")
    packed(b"cfow.no_such_module\nNothing\n.")
    try:
        Game.load(path)
    except Exception:
        pass
    else:
        raise AssertionError("a damaged save with no copy behind it loaded")


# ------------------------------------------------------------------ 18. the column of prisoners
def test_a_column_of_prisoners_gets_down_the_road(monkeypatch):
    from fow import rear
    g = field(40, 64)
    for k in rear.KINDS:
        monkeypatch.setitem(rear.KINDS, k, 1 if k == "prisoners" else 0)
    st = rear._state(g)
    st["posts"], st["next"] = True, {s: 10 ** 9 for s in ("allies", "axis")}      # (one column on the road, to watch)
    sq = rear._launch(g, g.player.side, "N", "S")
    held = [a for a in g.actors if a.id in set(sq.convoy["pw_ids"])]
    assert len(held) >= 4 and all(a.state == "surrendered" for a in held)
    assert all(a.y > 50 for a in held) and sq.order.target[1] < 5        # the length of the field to go
    # (boxed in by its own prisoners at the start line, the escort made twenty tiles in twenty minutes)
    escort = list(sq.members)
    until(g, lambda: not any(a in g.actors for a in held + escort), 400)
    # off the far end with their escort, or over the edge a step ahead of it: none shot, none loose
    assert all(a.alive and a.state in ("departed", "captured") for a in held)
    assert all(a.alive and a.state == "departed" for a in escort)


# ------------------------------------------------------------------ 19. a leader who has put his hands up
def test_a_surrendered_leader_leads_nobody():
    import importlib.util
    from fow import ai as AI
    spec = importlib.util.spec_from_file_location(
        "longplay", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "longplay.py"))
    longplay = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(longplay)
    g = field()
    sq = enemies(g, 30, 20, 2)
    lead, other = sq.members
    other.body.unconscious = 5                               # stunned, when the sergeant gives up
    lead.state = "surrendered"
    AI.squad_update(g, sq)
    assert lead not in sq.members and sq.leader is None
    other.body.unconscious = 0                               # he comes round before anyone looks again
    assert other.active
    assert longplay.check(g, g.turn) is None
    AI.squad_update(g, sq)
    assert sq.leader is other
