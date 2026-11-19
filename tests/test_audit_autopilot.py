"""Autopilot (A): what is handed over stays handed over and comes back whole; he does what he is told and
what his section is doing instead of marching at the objective alone; and the interface never waits on a
key that cannot come.  The autopilot audit's regressions, driven through the real PlayState where it matters."""
import os
import sys
import tempfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("FOW_HOME", tempfile.mkdtemp(prefix="fow_home_"))

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tcod.event as E  # noqa: E402

from test_smoke import FakeApp  # noqa: E402
from fow import actions as A  # noqa: E402
from fow import ai as AI  # noqa: E402
from fow import garrison, jobs, sleep, succession  # noqa: E402
from fow.ai import Order  # noqa: E402
from fow.entities import Item  # noqa: E402
from fow.game import Game  # noqa: E402
from fow.play import Key, PlayState  # noqa: E402


def _game(role="rifleman", seed=3, th="bocage44", nat="usa", quiet=True, **setup):
    setup.setdefault("battlefield", "standard")
    g = Game(th, nat, role, seed=seed, setup=setup)
    if quiet:
        for a in list(g.actors):
            if a.side != g.player.side and a.alive:
                a.body.dead = True
                g.kill(a, None)
        for o in g.vehicles:
            if o.side != g.player.side:
                o.dead = True                        # (their guns and trucks too: nothing left to see)
        g.support.next_sortie = {k: 10 ** 9 for k in g.support.next_sortie}
        g.seen_enemies = lambda within=35: []        # (and nothing arriving later counts as contact either)
    g.player.body.wounds.clear()                   # (some starts have him already hit: not what is tested here)
    return g


def _play(g, realtime=False):
    app = FakeApp()
    app.focused = True
    app.settings["realtime"] = realtime
    app.settings["realtime_pace"] = "normal"
    ps = PlayState(app, g)
    app.states = [ps]
    return ps


def _frames(ps, n):
    """The app loop: a frame ticks if the state wants it (ui.App.run), and not otherwise."""
    stalled = 0
    for _ in range(n):
        if ps.app.states[-1] is not ps or ps.game.game_over:
            break
        if not ps.wants_tick():
            stalled += 1
            continue
        ps.anim = 0
        ps.anim_next = 0
        ps.tick()
    return stalled


def _said(g, text):
    return any(text in m.text for m in g.messages)


def _beside(g, a, who):
    from fow.spawn import place
    m = g.map
    x, y = next((a.x + dx, a.y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                if (dx or dy) and m.walk[a.x + dx, a.y + dy] and g.soldier_at.get((a.x + dx, a.y + dy)) is None)
    g.remove_from_map(who)
    place(g, who, x, y, 0)
    assert max(abs(who.x - a.x), abs(who.y - a.y)) <= 1


# ---------------------------------------------------------------------------------------- handing over, and back
def test_a_leader_gets_his_section_and_his_own_order_back_however_often_he_lets_go():
    g = _game("squad_leader", seed=2)
    ps = _play(g)
    p = g.player
    sq = p.squad
    assert sq.player_led and sq.leader is p
    mine = sq.order = Order("defend", target=(p.x + 4, p.y), radius=6, issued=g.turn, src="player")
    for _ in range(4):
        ps.on_key(Key(char="A"))
        assert g.autopilot and not sq.player_led and sq.order is not mine
        assert getattr(sq.order, "src", "ai") != "player"          # (the chain of command's order, not yours)
        _frames(ps, 3)
        assert g.autopilot and not sq.player_led
        ps.on_key(Key(char="A"))
        assert not g.autopilot and sq.player_led and sq.order is mine
        assert g.__dict__.get("player_job") is None
    ps.on_key(Key(char="A"))
    ps.on_key(Key(sym=E.KeySym.ESCAPE))                             # Esc takes him back too
    assert not g.autopilot and sq.player_led and not ps.app.states[1:]


def test_a_section_that_falls_to_him_while_you_watch_is_led_by_the_chain_until_you_take_over():
    g = _game("rifleman", seed=3)
    p = g.player
    sq = p.squad
    old = sq.leader
    assert old is not p and not sq.player_led
    succession.set_autopilot(g, True)
    sq.leader = p
    g.command.on_leader_change(g, sq, old, p)                       # (the sergeant falls: it's his now)
    assert sq.player_led and sq.order.kind == "follow"              # ... which left eight men following a man
    AI.soldier_act(g, p)                                            # who was following them
    assert not sq.player_led and sq.order.kind != "follow"
    succession.set_autopilot(g, False)
    assert sq.player_led and sq.order.kind == "follow" and sq.order.src == "player"


def test_a_vehicle_seat_is_the_crews_on_autopilot_and_yours_again_after():
    g = _game("tank_crew", seed=2, th="kursk43", nat="germany", scenario="armour")
    p = g.player
    v = p.vehicle
    assert v is not None and v.player_crewed
    seat = v.player_station
    from fow import crew as C
    succession.set_autopilot(g, True)
    assert not v.player_crewed and C.player_seat(v) is None and C.ai_manned(v, "driver")
    AI.soldier_act(g, p)
    assert g.player_job["kind"] == "crew"
    succession.set_autopilot(g, False)
    assert v.player_crewed and v.player_station == seat
    # out and back in on his training: the machine must not stop dead waiting for your hand on the tiller
    succession.set_autopilot(g, True)
    assert A.exit_vehicle(g, p)
    assert A.enter_vehicle(g, p, v) and v.player_crewed
    AI.soldier_act(g, p)
    assert not v.player_crewed
    succession.set_autopilot(g, False)
    assert v.player_crewed and v.player_station in C.stations(v.vt)


def test_taking_him_back_drops_what_his_training_had_him_at():
    g = _game("medic", seed=6)
    p = g.player
    succession.set_autopilot(g, True)
    p.ai.update(to_aid=g.turn, at_aid=g.turn, aid_since=g.turn, chore=("watch", g.turn + 99), helping=7, patient=3)
    jobs.card(g, "triage", "Going to a casualty")
    succession.set_autopilot(g, False, "Something happened.")
    assert g.__dict__.get("player_job") is None
    assert not any(k in p.ai for k in ("to_aid", "at_aid", "aid_since", "chore", "helping", "patient"))
    assert _said(g, "Something happened. You take control again.")


def test_old_saves_with_either_shape_of_the_flag_still_take_him_back():
    g = _game("squad_leader", seed=2)
    p = g.player
    sq = p.squad
    g.autopilot = True                               # (a save from before anything was kept)
    sq.player_led = False
    succession.set_autopilot(g, False)
    assert g.autopilot is False and sq.player_led
    order = Order("defend", target=(p.x, p.y), src="player")
    g.autopilot = {"led": sq.id, "order": order}     # (and one from after)
    sq.player_led = False
    succession.set_autopilot(g, False)
    assert sq.player_led and sq.order is order


# ---------------------------------------------------------------------------------------- what he does
def test_a_private_goes_with_his_section_and_not_at_the_objective_alone():
    g = _game("rifleman", seed=1)
    p = g.player
    sq = p.squad
    sq.order = Order("attack", target=(p.x + 40, p.y), radius=6, issued=g.turn)
    sq.state = "advance"
    succession.set_autopilot(g, True)
    here = p.pos
    assert jobs.act(g, p, [], sq, sq.state, 999) is None and p.pos == here      # (the squad AI moves him)
    assert g.player_job["kind"] in ("march", "hold")
    # nor does a leader on his training wander off to ask somebody for orders: he has a section to lead
    g2 = _game("squad_leader", seed=2)
    p2 = g2.player
    succession.set_autopilot(g2, True)
    for _ in range(5):
        jobs.act(g2, p2, [], p2.squad, p2.squad.state, 999)
        assert g2.player_job["kind"] in ("lead", "hold", "lull"), g2.player_job


def test_an_order_with_a_place_is_walked_when_it_is_quiet_and_not_into_the_enemy(monkeypatch):
    g = _game("rifleman", seed=11)
    p = g.player
    m = g.map
    tx, ty = next((x, y) for r in range(6, 20) for x, y in ((p.x + r, p.y), (p.x, p.y + r))
                  if m.in_bounds(x, y) and m.walk[x, y])
    from fow import orders as O
    order = {"key": "base", "text": "Report to the adjutant", "point": (tx, ty, "the adjutant"),
             "active": True, "governing": True}
    monkeypatch.setattr(O, "active", lambda game: order)
    monkeypatch.setattr(O, "navigation", lambda game: (tx, ty, "the adjutant"))
    succession.set_autopilot(g, True)
    assert jobs.act(g, p, [], p.squad, "hold", 999) and g.player_job["kind"] == "orders"
    here = p.pos
    assert jobs.act(g, p, [object()], p.squad, "hold", 10) is None and p.pos == here
    assert g.player_job["kind"] == "fight"


def test_a_superiors_order_is_carried_out_not_just_walked_to():
    g = _game("rifleman", seed=4)
    p = g.player
    sq = p.squad
    sup = sq.leader
    d = g.duty
    succession.set_autopilot(g, True)
    # "Get down!"
    p.stance = 0
    d.give(g, "down", sup)
    assert d._tasks()
    jobs.act(g, p, [], sq, "hold", 999)
    assert p.stance == 2 and g.player_job["kind"] == "task"
    d._check_task(g, d._tasks()[0])
    assert not d._tasks() and d.done == 1 and d.failed == 0
    # "See to him!": to the man, and the dressing on
    mate = next(o for o in sq.members if o is not p and o is not sup and o.active)
    _beside(g, p, mate)
    mate.body.damage(g.rng, "l_leg", 22)
    assert mate.body.bleed_rate() > 0.1
    for _ in range(3):
        p.add_item(Item("bandage"))
    d.give(g, "help", sup, mate.id)
    patched = d.good.get("patched", 0)
    for _ in range(12):
        if mate.body.bleed_rate() < 0.1:
            break
        assert jobs.act(g, p, [], sq, "hold", 999)
    assert mate.body.bleed_rate() < 0.1 and d.good.get("patched", 0) > patched
    d._check_task(g, d._tasks()[0])
    assert not d._tasks() and d.done == 2 and d.failed == 0


def test_a_message_is_run_all_the_way_to_the_man():
    # (a seed where he starts on his feet: riding a half-track he is carried off before he can run anything)
    g = next(gg for gg in (_game("rifleman", seed=sd) for sd in (5, 6, 7, 8, 9, 10)) if gg.player.vehicle is None)
    p = g.player
    d = g.duty
    sup = p.squad.leader
    other = min((o for o in g.actors if o.side == p.side and o.active and o.squad is not p.squad and
                 o.vehicle is None and 6 < max(abs(o.x - p.x), abs(o.y - p.y)) < 40 and o.z == p.z),
                key=lambda o: max(abs(o.x - p.x), abs(o.y - p.y)))
    other.ai["drill_instructor"] = True                 # (he stands still for it)
    succession.set_autopilot(g, True)
    d.give(g, "runner", sup, other.id)
    uid = d._tasks()[0]["uid"]
    for _ in range(160):
        g.world_turn()
        if not any(t["uid"] == uid for t in d._tasks()):
            break
    assert not any(t["uid"] == uid for t in d._tasks())
    assert d.done >= 1 and d.failed == 0, (d.done, d.failed, max(abs(other.x - p.x), abs(other.y - p.y)))


def test_the_walking_wounded_go_back_like_any_man_and_the_panel_says_so():
    g = _game("squad_leader", seed=2)
    p = g.player
    succession.set_autopilot(g, True)
    p.ai["to_aid"] = g.turn
    assert jobs.act(g, p, [], p.squad, "hold", 999) is None
    assert g.player_job["kind"] == "aid"


def test_on_his_training_he_is_one_of_the_section_at_rest_and_is_shaken_when_it_moves():
    g = _game("rifleman", seed=3)
    p = g.player
    sq = p.squad
    for o in sq.members:
        if o is not p:
            o.ai["to_aid"] = g.turn                  # (only him to find a sentry among)
    garrison.assign(g, sq)
    assert p.ai.get("chore") is None                 # in your own hands he is not the sergeant's to detail
    succession.set_autopilot(g, True)
    garrison.assign(g, sq)
    assert p.ai["chore"][0] == "watch"
    jobs.act(g, p, [], sq, "hold", 999)
    assert g.player_job["kind"] == "hold" and "sentry" in g.player_job["text"]
    # asleep, and the section is ordered on: he is shaken with the rest
    p.ai.pop("chore")
    p.ai["sleeping"] = dict(since=g.turn, stage=0, entered=g.turn, quality=.5, debt=0.)
    sq.state, sq.order.kind = "advance", "attack"
    g.turn = 30 * (g.turn // 30 + 1)
    garrison.tick(g)
    assert not sleep.asleep(p)


# ---------------------------------------------------------------------------------------- the interface
def test_the_world_turns_every_frame_while_he_is_on_his_training():
    g = _game("rifleman", seed=5, th="stalingrad42", nat="germany", quiet=False)
    ps = _play(g)
    ps.app.settings["fast_quiet"] = False            # (a second a frame: the count below is exact)
    ps.on_key(Key(char="A"))
    t0 = g.turn
    stalled = _frames(ps, 60)
    assert stalled == 0
    assert g.game_over or ps.app.states[-1] is not ps or g.turn - t0 == 60
    if g.autopilot:
        assert g.__dict__.get("player_job"), "nothing on the panel"


def test_personnel_orders_take_him_off_autopilot_and_say_why(monkeypatch):
    g = _game("rifleman", seed=3)
    ps = _play(g)
    ps.on_key(Key(char="A"))
    assert g.autopilot
    import fow.career as career
    monkeypatch.setattr(career, "present", lambda play: True)
    t = g.turn
    ps.tick()
    assert not g.autopilot and g.turn == t
    assert _said(g, "Personnel orders have come for you")


def test_a_on_the_real_time_clock_is_not_swallowed_while_he_is_busy():
    g = _game("rifleman", seed=3)
    ps = _play(g, realtime=True)
    p = g.player
    p.moves = -80                                    # (mid-action: every other key waits its turn)
    ps.on_key(Key(char="A"))
    assert g.autopilot
    p.moves = -80
    ps.on_key(Key(char="A"))
    assert not g.autopilot


def test_a_prisoner_is_given_back_to_you_on_either_clock():
    for realtime in (False, True):
        g = _game("rifleman", seed=3)
        ps = _play(g, realtime=realtime)
        ps.on_key(Key(char="A"))
        assert g.autopilot
        g.player.state = "surrendered"
        ps.tick()
        assert not g.autopilot, realtime
        assert _said(g, "A prisoner has no drill to follow")
        ps.on_key(Key(char="A"))                     # and it can't be switched on again
        assert not g.autopilot
    # ... and taking him back is never refused, whatever state he is in
    g = _game("rifleman", seed=3)
    ps = _play(g)
    ps.on_key(Key(char="A"))
    g.player.state = "surrendered"
    ps.on_key(Key(char="A"))
    assert not g.autopilot


def test_out_cold_you_can_still_take_him_back():
    g = _game("rifleman", seed=3)
    ps = _play(g)
    ps.on_key(Key(char="A"))
    g.player.body.unconscious = 30
    assert not g.player.body.conscious
    ps.on_key(Key(char="A"))
    assert not g.autopilot


def test_no_autopilot_on_the_range_and_it_says_so():
    class Range:
        def key(self, play, key):
            pass

        def skip(self, play):
            pass
    g = _game("rifleman", seed=3)
    ps = _play(g)
    g.drill = Range()
    ps.on_key(Key(char="A"))
    assert not g.__dict__.get("autopilot") and _said(g, "On the range")
    g.drill = None
    ps.on_key(Key(char="A"))
    assert g.autopilot
    g.drill = Range()                                # (sent to the range while on it: handed back, with the reason)
    ps.tick()
    assert not g.autopilot and _said(g, "On the range the instructor wants to see you do it yourself. (F10 skips the "
                                     "drill.) You take control again.")


def test_dying_on_autopilot_leaves_no_job_on_the_next_mans_panel():
    g = _game("rifleman", seed=3)
    p = g.player
    succession.set_autopilot(g, True)
    jobs.card(g, "march", "With the section")
    new = next(o for o in g.actors if o.side == p.side and o is not p and o.active and o.vehicle is None)
    succession.take_over(g, new, "")
    assert g.player is new and not g.autopilot and g.__dict__.get("player_job") is None


# ---------------------------------------------------------------------------------------- the second pass
def test_an_order_that_ends_in_a_conversation_is_walked_to_and_then_handed_back(monkeypatch):
    g = _game("squad_leader", seed=2)
    p = g.player
    m = g.map
    tx, ty = next((x, y) for r in range(4, 20) for x, y in ((p.x + r, p.y), (p.x, p.y + r))
                  if m.in_bounds(x, y) and m.walk[x, y])
    from fow import orders as O
    order = {"key": "personnel", "text": "Report to headquarters", "point": (tx, ty, "HQ"), "active": True,
             "governing": True, "issued": 1}
    monkeypatch.setattr(O, "active", lambda game: order)
    monkeypatch.setattr(O, "navigation", lambda game: (tx, ty, "HQ"))
    monkeypatch.setattr(O, "execution_signature", lambda game: ("personnel", 1, "HQ"))
    succession.set_autopilot(g, True)
    for _ in range(80):
        if not g.autopilot:
            break
        c = jobs.act(g, p, [], p.squad, "hold", 999)
        assert c, "stopped short of the place without handing him back"
    assert not g.autopilot and max(abs(p.x - tx), abs(p.y - ty)) <= 2
    assert _said(g, "this is yours to see to")
    # switched on again without seeing to it: he doesn't walk a circle between HQ and the section, or
    # hand himself straight back
    succession.set_autopilot(g, True)
    here = p.pos
    for _ in range(5):
        jobs.act(g, p, [], p.squad, "hold", 999)
    assert g.autopilot and g.player_job["kind"] != "orders" and max(abs(p.x - here[0]), abs(p.y - here[1])) <= 5


def test_no_way_back_to_the_aid_station_does_not_leave_him_standing_in_a_field():
    g = _game("rifleman", seed=3)
    p = g.player
    succession.set_autopilot(g, True)
    p.ai["to_aid"] = g.turn
    from fow import medical as MED
    post = MED.nearest_aid(g, p)
    if post is None:
        return                                       # (no aid post on this field: wounded_act lets go by itself)
    assert jobs.act(g, p, [], p.squad, "hold", 999) is None and g.player_job["kind"] == "aid"
    g.turn += 95                                     # ... and he has got no nearer
    assert "to_aid" in p.ai
    jobs.act(g, p, [], p.squad, "hold", 999)
    assert "to_aid" not in p.ai and p.ai["aid_wait"] > g.turn
    assert g.player_job["kind"] != "aid" and _said(g, "can't find a way back to the aid station")
    g._medical_tick()                                # (and the medical tick doesn't send him straight off again)
    assert "to_aid" not in p.ai


def test_a_wounded_medic_goes_back_instead_of_freezing():
    g = _game("medic", seed=2)
    p = g.player
    from fow import medical as MED
    post = MED.nearest_aid(g, p)
    if post is None or MED.at_aid_post(g, p):
        return
    succession.set_autopilot(g, True)
    p.ai["to_aid"] = g.turn
    d0 = max(abs(p.x - post[0]), abs(p.y - post[1]))
    for _ in range(40):
        p.ai.setdefault("to_aid", g.turn)
        p.moves = 100
        AI.soldier_act(g, p)
        if MED.at_aid_post(g, p):
            break
    post = MED.nearest_aid(g, p)
    assert MED.at_aid_post(g, p) or max(abs(p.x - post[0]), abs(p.y - post[1])) < d0


def test_the_last_man_gets_out_of_a_tank_the_crew_has_given_up():
    g = _game("tank_crew", seed=2, th="kursk43", nat="germany", scenario="armour")
    p = g.player
    v = p.vehicle
    succession.set_autopilot(g, True)
    v.crew = 0
    v.abandoned = True                               # (vdamage.crew_hit, with the seats counted empty)
    AI.soldier_act(g, p)
    assert p.vehicle is None and g.soldier_at.get((p.x, p.y)) is p
    assert g.player_job is None or g.player_job["kind"] != "crew"


def test_under_fire_a_task_that_can_wait_waits_and_the_fight_does_not():
    g = _game("rifleman", seed=4)
    p = g.player
    sq = p.squad
    sup = sq.leader
    d = g.duty
    succession.set_autopilot(g, True)
    other = next(o for o in g.actors if o.side == p.side and o.squad is not sq and o.active and o.vehicle is None)
    d.give(g, "runner", sup, other.id)
    p.suppression = 20
    here = p.pos
    assert jobs._task(g, p, [], sq, 999) is None and p.pos == here      # (the deadline is paused for it too)
    p.suppression = 0
    p.hit_turn = -99
    assert jobs._task(g, p, [], sq, 999) and g.player_job["kind"] == "task"


def test_a_save_made_on_autopilot_loads_on_autopilot_and_gives_the_section_back(tmp_path):
    g = _game("squad_leader", seed=2)
    p = g.player
    sq = p.squad
    mine = sq.order = Order("defend", target=(p.x + 4, p.y), radius=6, issued=g.turn, src="player")
    succession.set_autopilot(g, True)
    for _ in range(3):
        g.world_turn()
    path = str(tmp_path / "auto.pkl")
    g.__dict__.pop("seen_enemies", None)             # (the test's own quiet isn't part of a save)
    g.save(path)
    g2 = Game.load(path)
    p2 = g2.player
    assert g2.autopilot and not p2.squad.player_led and isinstance(g2.autopilot, dict)
    for _ in range(3):
        g2.world_turn()                              # (and the needs loop, the card and the caches survive it)
    succession.set_autopilot(g2, False)
    assert p2.squad.player_led and p2.squad.order.kind == mine.kind and p2.squad.order.src == "player"


def test_a_broken_section_does_not_stop_him_doing_what_he_is_told():
    g = _game("rifleman", seed=4)
    p = g.player
    sq = p.squad
    sup = sq.leader
    d = g.duty
    succession.set_autopilot(g, True)
    sq.state = "rout"                                # (the section has had enough; he hasn't)
    sq.last_contact = -999
    p.morale = 60
    mate = next(o for o in sq.members if o is not p and o is not sup and o.active)
    _beside(g, p, mate)
    mate.body.damage(g.rng, "l_leg", 22)
    for _ in range(3):
        p.add_item(Item("bandage"))
    d.give(g, "help", sup, mate.id)
    for _ in range(12):
        if mate.body.bleed_rate() < 0.1:
            break
        p.moves = 100
        AI.soldier_act(g, p)
        sq.state = "rout"
    assert mate.body.bleed_rate() < 0.1
    d._check_task(g, d._tasks()[0])
    assert not d._tasks() and d.failed == 0 and d.done == 1
    # and a walking-wounded man told to see to somebody does it before he takes himself to the rear
    sq.state = "hold"
    mate.body.damage(g.rng, "r_leg", 22)
    p.ai["to_aid"] = g.turn
    d.give(g, "help", sup, mate.id)
    assert jobs.act(g, p, [], sq, "hold", 999) and g.player_job["kind"] == "task"


# ---------------------------------------------------------------------------------------- the order in the book
# Whatever the orders book has active is carried out, not just walked toward.  First the owner's case: a
# tank crewman whose machine is damaged, with "take the vehicle to the motor pool" the selected order.
def _tank(damage, seed=2, pool=None, **parts_done):
    """A quiet field, his tank damaged, the repair order in the book and selected; (game, play, tank)."""
    from fow import maintenance as MT, orders as O, service as SV, vdamage as VD
    g = _game("tank_crew", seed=seed, th="kursk43", nat="germany", scenario="armour", seamless=False)
    for o in g.vehicles:
        if o.side != g.player.side:
            o.dead = True
    g.mission = None                                 # (no briefing outranking a crewman's own repair order)
    ps = _play(g)
    p = g.player
    v = p.vehicle
    v.hp = v.vt.hp
    for part, st in damage.items():
        v.parts[part] = st
    if pool is not None:
        m = g.map                                    # (a workshop some way off, toward the middle of the ground)
        sx, sy = (1 if v.x < m.w // 2 else -1), (1 if v.y < m.h // 2 else -1)
        px, py = next((x, y) for r in range(pool, pool + 20) for x, y in ((v.x + sx * r, v.y + sy * r // 2),
                                                                         (v.x + sx * r, v.y), (v.x, v.y + sy * r))
                      if m.in_bounds(x, y) and 12 < x < m.w - 12 and 12 < y < m.h - 12 and m.walk[x, y])
        g.map.gen_positions.append(dict(kind="motor_pool", side=p.side, x=px, y=py))
    if parts_done:
        v.ai["maint"] = dict(parts_done)             # (most of the half hour already put in)
    SV.tick(g)
    assert p.ai["service_order"]["kind"] == "repair" and O.focus(g, "service")
    assert O.active(g)["key"] == "service"
    return g, ps, v


def _calm(g, v):
    """Nothing landing on her and nobody shooting: what maintenance.quiet asks (the other side's guns, off the
    map, don't know the test wants a quiet half hour)."""
    v.ai["hit_turn"] = -999
    v.fired_turn = -999
    v.visible = []
    if v.squad is not None:
        v.squad.last_contact = -999
    p = g.player
    p.suppression = 0
    p.hit_turn = -99
    if p.squad is not None:
        p.squad.last_contact = -999


def _run(ps, turns, until, calm=None):
    g = ps.game
    ps.app.settings["fast_quiet"] = False
    t0 = g.turn
    while g.turn - t0 < turns and not g.game_over and ps.app.states[-1] is ps:
        if calm is not None:
            _calm(g, calm)
        if until():
            return True
        assert ps.wants_tick()
        ps.anim = 0
        ps.anim_next = 0
        ps.tick()
    return until()


def test_repair_order_inside_the_tank_a_thrown_track_is_put_back_and_the_order_closes():
    from fow import maintenance as MT, vdamage as VD
    g, ps, v = _tank({"tracks": VD.OUT}, track=MT.TRACK_WORK - 500)
    p = g.player
    ps.on_key(Key(char="A"))
    _run(ps, 6, lambda: False)
    assert g.player_job["kind"] == "fix" and "thrown track" in g.player_job["text"], g.player_job
    assert _run(ps, 400, lambda: not p.ai.get("service_order"), calm=v), (MT.repairs(v), v.ai.get("maint"))
    assert not MT.repairs(v) and p.vehicle is v and g.autopilot
    assert _said(g, "the repair order is closed") and g.__dict__.get("order_focus") is None
    _run(ps, 3, lambda: False)
    assert g.player_job["kind"] == "crew"


def test_repair_order_beside_the_tank_he_puts_his_hands_to_it_and_climbs_back_in():
    from fow import maintenance as MT, vdamage as VD
    g, ps, v = _tank({"tracks": VD.OUT}, track=MT.TRACK_WORK - 600)
    p = g.player
    assert A.exit_vehicle(g, p)
    ps.on_key(Key(char="A"))
    _run(ps, 4, lambda: False, calm=v)
    assert p.ai.get("helping") == v.id and p in MT.helpers(g, v)
    assert g.player_job["kind"] == "fix" and "Working on" in g.player_job["text"]
    # (the track is the job: a stray round through the aerial while they worked is another one)
    assert _run(ps, 500, lambda: v.parts["tracks"] == VD.OK and p.vehicle is v, calm=v), \
        (MT.repairs(v), p.vehicle, g.player_job)
    assert not v.player_crewed and g.autopilot      # (back in his seat, and still on his training)


def test_repair_order_far_from_the_tank_he_goes_back_to_her():
    from fow import maintenance as MT, vdamage as VD
    from fow.spawn import place
    g, ps, v = _tank({"tracks": VD.OUT}, track=MT.TRACK_WORK - 600)
    p = g.player
    assert A.exit_vehicle(g, p)
    g.remove_from_map(p)
    assert place(g, p, v.x + 14, v.y + 6, 6)
    d0 = v.near(p.x, p.y)
    assert d0 > 6
    ps.on_key(Key(char="A"))
    assert _run(ps, 120, lambda: v.near(p.x, p.y) <= 1 or p.vehicle is v, calm=v), (d0, v.near(p.x, p.y), g.player_job)
    assert _run(ps, 500, lambda: not MT.repairs(v) and p.vehicle is v, calm=v)


def test_repair_order_that_wants_a_workshop_takes_the_tank_there_and_she_is_mended():
    from fow import maintenance as MT, vdamage as VD
    g, ps, v = _tank({"engine": VD.DAMAGED}, pool=24, engine=MT.ENGINE_WORK - 400)
    p = g.player
    here = (v.x, v.y)
    ps.on_key(Key(char="A"))
    _run(ps, 12, lambda: False)
    assert "workshop" in g.player_job["text"] and v.squad.order.kind == "move", (g.player_job, v.squad.order.kind)
    assert _run(ps, 500, lambda: MT.at_motor_pool(g, v), calm=v), ((v.x, v.y), here, v.squad.order.kind, v.squad.state)
    assert _run(ps, 400, lambda: not p.ai.get("service_order"), calm=v), (MT.repairs(v), v.ai.get("maint"), g.player_job)
    assert not MT.repairs(v) and _said(g, "the repair order is closed")


def test_repair_order_with_the_engine_out_sends_for_the_fitters_and_says_so():
    from fow import maintenance as MT, vdamage as VD
    g, ps, v = _tank({"engine": VD.OUT})
    assert not v.mobile
    ps.on_key(Key(char="A"))
    _run(ps, 12, lambda: False)
    assert v.ai.get("asked_fitters", -1) >= 0 or v.ai.get("fitters_requested", -1) >= 0
    assert g.player_job["kind"] == "fix" and "fitters" in g.player_job["text"], g.player_job
    # ... and when they come up (a motor sergeant beside the hull) the work goes on, and the panel says that
    from fow.spawn import make_soldier, place
    fitter = make_soldier(g, g.player.nation, "motor_sergeant")
    assert place(g, fitter, v.x + 2, v.y + 2, 4)
    g.map.gen_positions.append(dict(kind="motor_pool", side=g.player.side, x=v.x, y=v.y))   # (and parts to hand)
    v.ai["maint"] = {"engine": MT.ENGINE_WORK - 300}
    assert _run(ps, 300, lambda: "engine" not in MT.repairs(v), calm=v), (v.ai.get("maint"), g.player_job)


def test_repair_order_under_fire_nobody_climbs_out_and_the_panel_says_why():
    from fow import maintenance as MT, vdamage as VD
    g, ps, v = _tank({"tracks": VD.OUT}, track=100.0)
    ps.on_key(Key(char="A"))
    v.ai["hit_turn"] = g.turn + 40                   # (rounds still striking the hull)
    _run(ps, 12, lambda: False)
    assert not MT.quiet(g, v) and v.ai["maint"]["track"] == 100.0
    assert "being shot at" in g.player_job["text"] and g.player.vehicle is v


def test_a_fitters_recover_task_progresses_and_completes_with_credit():
    from fow import maintenance as MT, vdamage as VD
    g = _game("motor_sergeant", seed=2, th="kursk43", nat="germany", seamless=False)
    p = g.player
    v = min((o for o in g.vehicles if o.side == p.side and not o.dead and "engine" in o.parts and o.crew > 0),
            key=lambda o: o.near(p.x, p.y))
    from fow.spawn import place
    g.remove_from_map(p)
    assert place(g, p, v.x + 3, v.y + 3, 5)
    v.parts["engine"] = VD.DAMAGED
    v.ai["hit_turn"] = -999
    v.squad.last_contact = -999
    sup = next(a for a in g.actors if a.side == p.side and a is not p and a.rank > p.rank and a.active and
               a.vehicle is None)
    g.duty.give(g, "recover", sup, (v.x, v.y), vid=v.id, job="engine")
    succession.set_autopilot(g, True)
    for _ in range(60):
        _calm(g, v)
        g.world_turn()
        if v.near(p.x, p.y) <= 1 and p.ai.get("helping") == v.id and (v.ai.get("maint") or {}).get("engine", 0) > 0:
            break
    assert v.near(p.x, p.y) <= 1 and p.ai.get("helping") == v.id
    w0 = v.ai["maint"]["engine"]
    for _ in range(60):
        _calm(g, v)
        g.world_turn()
    assert v.ai["maint"]["engine"] > w0 + 200         # the engine really is being stripped: man-seconds go in
    v.ai["maint"]["engine"] = MT.ENGINE_WORK - 200   # (the half hour later)
    v.ai["field_parts"] = 1                          # (and the part has come up)
    done = g.duty.done
    for _ in range(80):
        _calm(g, v)
        g.world_turn()
        if "engine" not in MT.repairs(v) and g.duty.done > done:
            break
    assert "engine" not in MT.repairs(v)
    assert g.duty.done == done + 1 and g.duty.failed == 0 and g.__dict__.get("trade", {}).get("recover") == 1


# one for each other kind of order the book can hold
def test_order_kind_fire_mission_he_serves_his_tube_until_his_rounds_are_fired():
    g = _game("mortarman", seed=2)
    p = g.player
    f = g.support.fires
    b = f.player_battery(g)
    if b is None:
        return                                       # (no platoon tubes on this field for him to belong to)
    m = g.map
    tx, ty = next((x, y) for r in range(int(p.weapon.t.min_rng) + 6, 60) for x, y in ((p.x + r, p.y), (p.x - r, p.y),
                                                                                    (p.x, p.y + r), (p.x, p.y - r))
                  if m.in_bounds(x, y))
    assert g.support.request_fire(p.side, tx, ty, caller=None) or b.mission is not None
    for _ in range(400):
        g.world_turn()
        if f.player_mission(g) is not None:
            break
    if f.player_mission(g) is None:
        return                                       # (the mission went to other tubes)
    left = f.player_mission(g)[1]["player_left"]
    succession.set_autopilot(g, True)
    for _ in range(600):
        g.world_turn()
        if f.player_mission(g) is None:
            break
    assert f.player_mission(g) is None and left > 0, (left, g.player_job)       # every round of his share fired
    assert g.player_job["kind"] == "fire"


def test_order_kind_guard_he_goes_to_his_post_and_stands_it_until_relieved():
    from fow import base as BASE, orders as O
    g = _game("rifleman", seed=3)
    g.mission = None
    p = g.player
    m = g.map
    post = next((x, y) for r in range(5, 20) for x, y in ((p.x + r, p.y), (p.x, p.y + r), (p.x - r, p.y))
                if m.in_bounds(x, y) and m.walk[x, y])
    here = (g.sector.x, g.sector.y)
    g.base_order = dict(kind="guard", sector=here, post=post, secs=120, start=None, away=0, stage="out",
                        issued=g.turn, deadline=g.turn + 3000, text="Guard the gate.", authority=10,
                        by=dict(name="Capt. Able", role="adjutant", sector=here, base="headquarters", rank=10),
                        reward=dict(merit=1, rep=1))
    assert O.active(g)["key"] == "base"
    succession.set_autopilot(g, True)
    for _ in range(400):
        g.world_turn()
        if g.base_order is None or g.base_order.get("stage") == "done":
            break
        assert g.autopilot, [mm.text for mm in list(g.messages)[-3:]]
    assert g.base_order is not None and g.base_order["stage"] == "done", (g.base_order, p.pos, post, g.player_job)
    assert max(abs(p.x - post[0]), abs(p.y - post[1])) <= 2 and g.duty.strikes == 0


def test_order_kinds_that_end_in_a_talk_are_walked_to_and_handed_back(monkeypatch):
    """personnel, intelligence, a service visit, the conference, the adjutant's errands, liberty and the
    warrant: he walks there; what is said there is yours."""
    from fow import orders as O
    for key in ("personnel", "intelligence", "contact:supply", "service", "base", "liberty", "awol"):
        g = _game("rifleman", seed=11)
        p = g.player
        m = g.map
        tx, ty = next((x, y) for r in range(4, 20) for x, y in ((p.x + r, p.y), (p.x, p.y + r))
                      if m.in_bounds(x, y) and m.walk[x, y])
        order = {"key": key, "text": "See him", "point": (tx, ty, "the office"), "active": True,
                 "governing": True, "issued": 1}
        monkeypatch.setattr(O, "active", lambda game: order)
        monkeypatch.setattr(O, "navigation", lambda game: (tx, ty, "the office"))
        monkeypatch.setattr(O, "execution_signature", lambda game: (order["key"], 1, "the office"))
        if key in ("liberty", "awol"):
            from fow.spawn import make_soldier, place
            who = make_soldier(g, p.nation, "port_officer")
            assert place(g, who, tx, ty, 1)
            tx, ty = who.x, who.y
        succession.set_autopilot(g, True)
        for _ in range(80):
            if not g.autopilot:
                break
            assert jobs.act(g, p, [], p.squad, "hold", 999), (key, g.player_job)
        assert not g.autopilot and max(abs(p.x - tx), abs(p.y - ty)) <= 2, key
        assert _said(g, "yours to"), key


def test_order_kinds_with_a_place_are_gone_to_and_held(monkeypatch):
    """mission and field orders: to the place, and there he stays (scenarios.py judges the rest)."""
    from fow import orders as O
    for key in ("mission", "field"):
        g = _game("rifleman", seed=11)
        p = g.player
        m = g.map
        tx, ty = next((x, y) for r in range(6, 20) for x, y in ((p.x + r, p.y), (p.x, p.y + r))
                      if m.in_bounds(x, y) and m.walk[x, y])
        order = {"key": key, "text": "Hold the crossroads", "point": (tx, ty, "the crossroads"), "active": True,
                 "governing": True, "issued": 1}
        monkeypatch.setattr(O, "active", lambda game: order)
        monkeypatch.setattr(O, "navigation", lambda game: (tx, ty, "the crossroads"))
        succession.set_autopilot(g, True)
        for _ in range(60):
            p.moves = 100
            AI.soldier_act(g, p)
            if max(abs(p.x - tx), abs(p.y - ty)) <= 2:
                break
        assert max(abs(p.x - tx), abs(p.y - ty)) <= 2, key
        here = p.pos
        for _ in range(10):
            p.moves = 100
            AI.soldier_act(g, p)
        assert g.autopilot and max(abs(p.x - here[0]), abs(p.y - here[1])) <= 1, key


def test_the_order_you_picked_in_the_book_is_worked_before_a_sergeants_shout(monkeypatch):
    from fow import orders as O
    g = _game("rifleman", seed=4)
    p = g.player
    sq = p.squad
    m = g.map
    tx, ty = next((x, y) for r in range(8, 20) for x, y in ((p.x + r, p.y), (p.x, p.y + r))
                  if m.in_bounds(x, y) and m.walk[x, y])
    other = next(o for o in g.actors if o.side == p.side and o.squad is not sq and o.active and o.vehicle is None)
    g.duty.give(g, "runner", sq.leader, other.id)
    order = {"key": "field", "text": "Go to the crossroads", "point": (tx, ty, "the crossroads"), "active": True,
             "governing": True, "issued": 1}
    monkeypatch.setattr(O, "active", lambda game: order)
    monkeypatch.setattr(O, "navigation", lambda game: (tx, ty, "the crossroads"))
    succession.set_autopilot(g, True)
    assert jobs.act(g, p, [], sq, "hold", 999) and g.player_job["kind"] == "task"      # not picked: the task first
    g.order_focus = "field"
    assert jobs.act(g, p, [], sq, "hold", 999) and g.player_job["kind"] == "orders"    # picked: that one first
