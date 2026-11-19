"""Autopilot (A): what is handed over stays handed over and comes back whole; he does what he is told and
what his section is doing instead of marching at the objective alone; and the interface never waits on a
key that cannot come.  The autopilot audit's regressions, driven through the real PlayState where it matters.
(His trade on autopilot - the medic, the fitter, eating and sleeping - is test_jobs.py.)"""
import tcod.event as E

from scene import Game, enemies, field, join, man, play, post, put, section, tank, until, wounded
from fow import actions as A
from fow import ai as AI
from fow import garrison, jobs, sleep, succession
from fow.ai import Order
from fow.entities import Item
from fow.play import Key


def _ground(role="rifleman"):
    """A field where nothing happens that the test did not start: it is ours already (so no victory, and
    no promotion after it, walks in), and nobody over him thinks of an errand of his own."""
    g = field(role=role)
    g.sector.control = g.player.side
    g.duty.next_task = 1 << 60
    return g


def _ranks(role="rifleman"):
    """That ground, and him in the ranks of a sergeant's section of three, a few steps off; (game, sergeant)."""
    g = _ground(role)
    sq = section(g, 12, 13, 3)
    join(g, g.player, sq)
    return g, sq.leader


def _leading():
    """That ground, and him a sergeant with three men of his own."""
    g = _ground("squad_leader")
    p = g.player
    for i in range(3):
        man(g, p.x + 1 + i, p.y + 2, squad=p.squad)
    return g


def _aboard(g):
    """A tank of his own beside him with one seat empty, and he climbs into it; returns her."""
    p = g.player
    v = tank(g, p.x + 2, p.y)
    v.crew -= 1
    join(g, p, v.squad)
    assert A.enter_vehicle(g, p, v) and p in v.crew_actors and v.player_crewed
    return v


def _frame(ps):
    """One frame of the app loop (ui.App.run): it must want the tick, and gets it."""
    assert ps.wants_tick(), [m.text for m in list(ps.game.messages)[-3:]]
    ps.anim = ps.anim_next = 0
    ps.tick()


def _frames(ps, n):
    for _ in range(n):
        _frame(ps)


def _said(g, text):
    return any(text in m.text for m in g.messages)


def _order(monkeypatch, key, x, y, label="the office"):
    """The orders book with one order in it, governing and active, that names a place."""
    from fow import orders as O
    order = {"key": key, "text": "See him", "point": (x, y, label), "active": True, "governing": True, "issued": 1}
    monkeypatch.setattr(O, "active", lambda game: order)
    monkeypatch.setattr(O, "navigation", lambda game: (x, y, label))
    monkeypatch.setattr(O, "execution_signature", lambda game: (key, 1, label))
    return order


def _near(a, x, y):
    return max(abs(a.x - x), abs(a.y - y))


# ---------------------------------------------------------------------------------------- handing over, and back
def test_a_leader_gets_his_section_and_his_own_order_back_however_often_he_lets_go():
    g = _leading()
    ps = play(g)
    p = g.player
    sq = p.squad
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
    g, sergeant = _ranks()
    p = g.player
    sq = p.squad
    succession.set_autopilot(g, True)
    sq.leader = p
    g.command.on_leader_change(g, sq, sergeant, p)                  # (the sergeant falls: it's his now)
    assert sq.player_led and sq.order.kind == "follow"              # ... which left the section following a man
    AI.soldier_act(g, p)                                            # who was following them
    assert not sq.player_led and sq.order.kind != "follow"
    succession.set_autopilot(g, False)
    assert sq.player_led and sq.order.kind == "follow" and sq.order.src == "player"


def test_a_vehicle_seat_is_the_crews_on_autopilot_and_yours_again_after():
    from fow import crew as C
    g = _ground("tank_crew")
    p = g.player
    v = _aboard(g)
    seat = v.player_station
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
    g = _ground("medic")
    p = g.player
    succession.set_autopilot(g, True)
    p.ai.update(to_aid=g.turn, at_aid=g.turn, aid_since=g.turn, chore=("watch", g.turn + 99), helping=7, patient=3)
    succession.set_autopilot(g, False, "Something happened.")
    assert not any(k in p.ai for k in ("to_aid", "at_aid", "aid_since", "chore", "helping", "patient"))
    assert _said(g, "Something happened.")


def test_old_saves_with_either_shape_of_the_flag_still_take_him_back():
    g = _leading()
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


def test_a_save_made_on_autopilot_loads_on_autopilot_and_gives_the_section_back(tmp_path):
    g = _leading()
    p = g.player
    sq = p.squad
    mine = sq.order = Order("defend", target=(p.x + 4, p.y), radius=6, issued=g.turn, src="player")
    succession.set_autopilot(g, True)
    for _ in range(3):
        g.world_turn()
    path = str(tmp_path / "auto.pkl")
    g.save(path)
    g2 = Game.load(path)
    p2 = g2.player
    assert g2.autopilot and not p2.squad.player_led and isinstance(g2.autopilot, dict)
    for _ in range(3):
        g2.world_turn()                              # (and the needs loop, the card and the caches survive it)
    succession.set_autopilot(g2, False)
    assert p2.squad.player_led and p2.squad.order.kind == mine.kind and p2.squad.order.src == "player"


def test_dying_on_autopilot_leaves_no_job_on_the_next_mans_panel():
    g, sergeant = _ranks()
    succession.set_autopilot(g, True)
    jobs.card(g, "march", "With the section")
    succession.take_over(g, sergeant, "")
    assert g.player is sergeant and not g.autopilot and g.__dict__.get("player_job") is None


# ---------------------------------------------------------------------------------------- what he does
def test_a_private_goes_with_his_section_and_not_at_the_objective_alone():
    g, _ = _ranks()
    p = g.player
    sq = p.squad
    sq.order = Order("attack", target=(p.x + 40, p.y), radius=6, issued=g.turn)
    sq.state = "advance"
    succession.set_autopilot(g, True)
    here = p.pos
    assert jobs.act(g, p, [], sq, sq.state, 999) is None and p.pos == here      # (the squad AI moves him)
    assert g.player_job["kind"] in ("march", "hold")


def test_a_leader_on_his_training_leads_and_does_not_go_looking_for_orders():
    g = _leading()
    p = g.player
    man(g, p.x + 8, p.y, rank=p.rank + 4)            # (an officer in plain view, and nothing to ask him)
    succession.set_autopilot(g, True)
    here = p.pos
    for _ in range(5):
        jobs.act(g, p, [], p.squad, p.squad.state, 999)
        assert g.player_job["kind"] in ("lead", "hold", "lull"), g.player_job
    assert p.pos == here


def test_an_order_with_a_place_is_walked_when_it_is_quiet_and_not_into_the_enemy(monkeypatch):
    g, _ = _ranks()
    p = g.player
    _order(monkeypatch, "base", p.x + 12, p.y)
    succession.set_autopilot(g, True)
    assert jobs.act(g, p, [], p.squad, "hold", 999) and g.player_job["kind"] == "orders"    # quiet: he goes
    here = p.pos
    assert jobs.act(g, p, [object()], p.squad, "hold", 10) is None and p.pos == here        # they're close: he doesn't
    assert g.player_job["kind"] == "fight"


def test_a_superiors_order_is_carried_out_not_just_walked_to():
    g, sergeant = _ranks()
    p = g.player
    sq = p.squad
    d = g.duty
    succession.set_autopilot(g, True)
    # "Get down!"
    p.stance = 0
    d.give(g, "down", sergeant)
    jobs.act(g, p, [], sq, "hold", 999)
    assert p.stance == 2 and g.player_job["kind"] == "task"
    d._check_task(g, d._tasks()[0])
    assert not d._tasks() and d.done == 1 and d.failed == 0
    # "See to him!": to the man, and the dressing on
    mate = wounded(g, p.x + 5, p.y, part="l_leg", squad=sq)
    p.add_item(Item("bandage", 3))
    d.give(g, "help", sergeant, mate.id)
    patched = d.good.get("patched", 0)
    for _ in range(20):
        if mate.body.bleed_rate() < 0.1:
            break
        assert jobs.act(g, p, [], sq, "hold", 999)
    assert mate.body.bleed_rate() < 0.1 and _near(p, mate.x, mate.y) <= 1 and d.good.get("patched", 0) > patched
    d._check_task(g, d._tasks()[0])
    assert not d._tasks() and d.done == 2 and d.failed == 0


def test_a_message_is_run_all_the_way_to_the_man():
    g, sergeant = _ranks()
    p = g.player
    d = g.duty
    other = man(g, p.x + 30, p.y + 20)                # (another section's man, the far side of the field)
    succession.set_autopilot(g, True)
    d.give(g, "runner", sergeant, other.id)
    uid = d._tasks()[0]["uid"]
    until(g, lambda: not any(t["uid"] == uid for t in d._tasks()), 160, step=g.world_turn)
    assert d.done == 1 and d.failed == 0 and _near(p, other.x, other.y) <= 2


def test_under_fire_a_task_that_can_wait_waits_and_the_fight_does_not():
    g, sergeant = _ranks()
    p = g.player
    sq = p.squad
    succession.set_autopilot(g, True)
    g.duty.give(g, "runner", sergeant, man(g, p.x + 20, p.y).id)
    p.suppression = 20
    here = p.pos
    assert jobs._task(g, p, [], sq, 999) is None and p.pos == here      # (the deadline is paused for it too)
    p.suppression = 0
    assert jobs._task(g, p, [], sq, 999) and g.player_job["kind"] == "task" and p.pos != here


def test_a_broken_section_does_not_stop_him_doing_what_he_is_told():
    g, sergeant = _ranks()
    p = g.player
    sq = p.squad
    d = g.duty
    succession.set_autopilot(g, True)
    sq.state = "rout"                                # (the section has had enough; he hasn't)
    sq.last_contact = -999
    p.morale = 60
    mate = wounded(g, p.x + 1, p.y, part="l_leg", squad=sq)
    p.add_item(Item("bandage", 3))
    d.give(g, "help", sergeant, mate.id)
    for _ in range(12):
        if mate.body.bleed_rate() < 0.1:
            break
        p.moves = 100
        AI.soldier_act(g, p)
        sq.state = "rout"
    assert mate.body.bleed_rate() < 0.1
    d._check_task(g, d._tasks()[0])
    assert not d._tasks() and d.failed == 0 and d.done == 1


def test_a_walking_wounded_man_told_to_see_to_somebody_does_it_before_he_goes_to_the_rear():
    g, sergeant = _ranks()
    p = g.player
    post(g, "aid", 50, 40)
    mate = wounded(g, p.x + 1, p.y, part="r_leg", squad=p.squad)
    p.add_item(Item("bandage", 3))
    succession.set_autopilot(g, True)
    p.ai["to_aid"] = g.turn
    g.duty.give(g, "help", sergeant, mate.id)
    assert jobs.act(g, p, [], p.squad, "hold", 999) and g.player_job["kind"] == "task"


def test_the_order_you_picked_in_the_book_is_worked_before_a_sergeants_shout(monkeypatch):
    g, sergeant = _ranks()
    p = g.player
    sq = p.squad
    g.duty.give(g, "runner", sergeant, man(g, p.x + 20, p.y + 10).id)
    _order(monkeypatch, "field", p.x + 12, p.y, "the crossroads")
    succession.set_autopilot(g, True)
    assert jobs.act(g, p, [], sq, "hold", 999) and g.player_job["kind"] == "task"      # not picked: the task first
    g.order_focus = "field"
    assert jobs.act(g, p, [], sq, "hold", 999) and g.player_job["kind"] == "orders"    # picked: that one first


def test_on_his_training_he_is_one_of_the_section_at_rest_and_is_shaken_when_it_moves():
    g, _ = _ranks()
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
    assert g.player_job["kind"] == "hold" and garrison.CHORE_WORD["watch"] in g.player_job["text"]
    # asleep, and the section is ordered on: he is shaken with the rest
    p.ai.pop("chore")
    p.ai["sleeping"] = dict(since=g.turn, stage=0, entered=g.turn, quality=.5, debt=0.)
    sq.state, sq.order.kind = "advance", "attack"
    g.turn = 30 * (g.turn // 30 + 1)
    garrison.tick(g)
    assert not sleep.asleep(p)


# ---------------------------------------------------------------------------------------- the walking wounded
def test_no_way_back_to_the_aid_station_does_not_leave_him_standing_in_a_field():
    g, _ = _ranks()
    p = g.player
    post(g, "aid", 50, 40)
    p.body.hp["l_arm"] = p.body.max["l_arm"] * 0.3   # (bad enough to be sent back for)
    succession.set_autopilot(g, True)
    g._medical_tick()
    assert "to_aid" in p.ai
    assert jobs.act(g, p, [], p.squad, "hold", 999) is None      # (the walking is ai.wounded_act's, as for any man)
    assert g.player_job["kind"] == "aid"
    g.turn += 95                                     # ... and he has got no nearer
    jobs.act(g, p, [], p.squad, "hold", 999)
    assert "to_aid" not in p.ai and p.ai["aid_wait"] > g.turn
    assert g.player_job["kind"] != "aid" and _said(g, "aid station")
    g._medical_tick()                                # (and the medical tick doesn't send him straight off again)
    assert "to_aid" not in p.ai


def test_a_wounded_medic_goes_back_instead_of_freezing():
    from fow import medical as MED
    g = _ground("medic")
    p = g.player
    post(g, "aid", p.x + 20, p.y + 10)
    succession.set_autopilot(g, True)
    for _ in range(60):
        if MED.at_aid_post(g, p):
            break
        p.ai.setdefault("to_aid", g.turn)
        p.moves = 100
        AI.soldier_act(g, p)
    assert MED.at_aid_post(g, p)


# ---------------------------------------------------------------------------------------- the interface
def test_the_world_turns_every_frame_while_he_is_on_his_training():
    g, _ = _ranks()
    enemies(g, 50, 14, 4, order="attack")            # (and a fight on: nothing in it may stall the clock)
    ps = play(g)
    ps.on_key(Key(char="A"))
    t0 = g.turn
    for _ in range(60):
        if g.game_over or ps.app.states[-1] is not ps:
            break
        _frame(ps)
    assert g.game_over or ps.app.states[-1] is not ps or g.turn - t0 == 60
    if g.autopilot:
        assert g.__dict__.get("player_job"), "nothing on the panel"


def test_personnel_orders_take_him_off_autopilot_and_say_why(monkeypatch):
    g = _ground()
    ps = play(g)
    ps.on_key(Key(char="A"))
    assert g.autopilot
    import fow.career as career
    monkeypatch.setattr(career, "present", lambda play: True)
    t = g.turn
    ps.tick()
    assert not g.autopilot and g.turn == t
    assert _said(g, "Personnel orders")


def test_a_on_the_real_time_clock_is_not_swallowed_while_he_is_busy():
    g = _ground()
    ps = play(g, realtime=True, realtime_pace="normal")
    p = g.player
    p.moves = -80                                    # (mid-action: every other key waits its turn)
    ps.on_key(Key(char="A"))
    assert g.autopilot
    p.moves = -80
    ps.on_key(Key(char="A"))
    assert not g.autopilot


def test_a_prisoner_is_given_back_to_you_on_either_clock():
    for realtime in (False, True):
        g = _ground()
        ps = play(g, realtime=realtime, realtime_pace="normal")
        ps.on_key(Key(char="A"))
        assert g.autopilot
        g.player.state = "surrendered"
        ps.tick()
        assert not g.autopilot, realtime
        assert _said(g, "prisoner")
        ps.on_key(Key(char="A"))                     # and it can't be switched on again
        assert not g.autopilot


def test_taking_him_back_is_never_refused_whatever_state_he_is_in():
    for state in ("surrendered", "out cold"):
        g = _ground()
        ps = play(g)
        ps.on_key(Key(char="A"))
        if state == "out cold":
            g.player.body.unconscious = 30
            assert not g.player.body.conscious
        else:
            g.player.state = state
        ps.on_key(Key(char="A"))
        assert not g.autopilot, state


def test_no_autopilot_on_the_range_and_it_says_so():
    class Range:
        def key(self, play, key):
            pass

        def skip(self, play):
            pass
    g = _ground()
    ps = play(g)
    g.drill = Range()
    ps.on_key(Key(char="A"))
    assert not g.__dict__.get("autopilot") and _said(g, "On the range")
    g.drill = None
    ps.on_key(Key(char="A"))
    assert g.autopilot
    g.messages.clear()
    g.drill = Range()                                # (sent to the range while on it: handed back, with the reason)
    ps.tick()
    assert not g.autopilot and _said(g, "On the range")


# ---------------------------------------------------------------------------------------- the order in the book
# Whatever the orders book has active is carried out, not just walked toward.  First the owner's case: a
# tank crewman whose machine is damaged, with "take the vehicle to the motor pool" the selected order.
def _tank(monkeypatch, damage, pool=None, **parts_done):
    """That ground, his tank damaged, the repair order in the book and selected; (game, play, tank).
    (No fitters' truck comes up in these: whether one can goes by the war behind the field.)"""
    from fow import maintenance as MT, orders as O, service as SV
    monkeypatch.setattr(MT, "call_truck", lambda *a, **k: None)
    g = _ground("tank_crew")
    p = g.player
    v = _aboard(g)
    ps = play(g)
    for part, st in damage.items():
        v.parts[part] = st
    if pool is not None:
        post(g, "motor_pool", *pool, half=3)
    if parts_done:
        v.ai["maint"] = dict(parts_done)             # (most of the half hour already put in)
    SV.tick(g)
    assert p.ai["service_order"]["kind"] == "repair" and O.focus(g, "service")
    assert O.active(g)["key"] == "service"
    return g, ps, v


def _run(ps, done, limit):
    """Frames of the interface until `done()`; fails if `limit` of them pass first."""
    until(ps.game, done, limit, step=lambda: _frame(ps))


def test_repair_order_inside_the_tank_a_thrown_track_is_put_back_and_the_order_closes(monkeypatch):
    from fow import maintenance as MT, vdamage as VD
    g, ps, v = _tank(monkeypatch, {"tracks": VD.OUT}, track=MT.TRACK_WORK - 500)
    p = g.player
    ps.on_key(Key(char="A"))
    _frames(ps, 6)
    assert g.player_job["kind"] == "fix" and MT.REPAIR_WORD["track"] in g.player_job["text"], g.player_job
    _run(ps, lambda: not p.ai.get("service_order"), 400)
    assert not MT.repairs(v) and p.vehicle is v and g.autopilot
    assert g.__dict__.get("order_focus") is None and _said(g, "repair order is closed")
    _frames(ps, 3)
    assert g.player_job["kind"] == "crew"


def test_repair_order_beside_the_tank_he_puts_his_hands_to_it_and_climbs_back_in(monkeypatch):
    from fow import maintenance as MT, vdamage as VD
    g, ps, v = _tank(monkeypatch, {"tracks": VD.OUT}, track=MT.TRACK_WORK - 600)
    p = g.player
    assert A.exit_vehicle(g, p)
    ps.on_key(Key(char="A"))
    _frames(ps, 4)
    assert p.ai.get("helping") == v.id and p in MT.helpers(g, v)
    assert g.player_job["kind"] == "fix" and g.player_job["target"] == (v.x, v.y)
    _run(ps, lambda: v.parts["tracks"] == VD.OK and p.vehicle is v, 500)
    assert not v.player_crewed and g.autopilot      # (back in his seat, and still on his training)


def test_repair_order_far_from_the_tank_he_goes_back_to_her(monkeypatch):
    from fow import maintenance as MT, vdamage as VD
    g, ps, v = _tank(monkeypatch, {"tracks": VD.OUT}, track=MT.TRACK_WORK - 600)
    p = g.player
    assert A.exit_vehicle(g, p)
    put(g, p, v.x + 14, v.y + 6)
    ps.on_key(Key(char="A"))
    _run(ps, lambda: v.near(p.x, p.y) <= 1 or p.vehicle is v, 120)
    _run(ps, lambda: not MT.repairs(v) and p.vehicle is v, 500)


def test_repair_order_that_wants_a_workshop_takes_the_tank_there_and_she_is_mended(monkeypatch):
    from fow import maintenance as MT, vdamage as VD
    g, ps, v = _tank(monkeypatch, {"engine": VD.DAMAGED}, pool=(45, 30), engine=MT.ENGINE_WORK - 400)
    p = g.player
    ps.on_key(Key(char="A"))
    _frames(ps, 12)
    assert v.ai.get("to_repair") == (45, 30) and v.squad.order.kind == "move", (g.player_job, v.squad.order.kind)
    assert g.player_job["kind"] == "fix"
    _run(ps, lambda: MT.at_motor_pool(g, v), 300)
    _run(ps, lambda: not p.ai.get("service_order"), 400)
    assert not MT.repairs(v) and _said(g, "repair order is closed")


def test_repair_order_with_the_engine_out_sends_for_the_fitters_and_says_so(monkeypatch):
    from fow import maintenance as MT, vdamage as VD
    g, ps, v = _tank(monkeypatch, {"engine": VD.OUT})
    sent = []
    monkeypatch.setattr(MT, "call_truck", lambda game, side, target=None, why=None: sent.append(target))
    assert not v.mobile
    ps.on_key(Key(char="A"))
    _frames(ps, 12)
    assert sent and sent[0] == (v.x, v.y)
    assert g.player_job["kind"] == "fix" and "fitters" in g.player_job["text"], g.player_job
    # ... and when they come up (a motor sergeant beside the hull, and parts to hand) the work goes on
    man(g, v.x + 2, v.y + 2, role="motor_sergeant")
    post(g, "motor_pool", v.x, v.y)
    v.ai["maint"] = {"engine": MT.ENGINE_WORK - 300}
    _run(ps, lambda: "engine" not in MT.repairs(v), 300)


def test_repair_order_under_fire_nobody_climbs_out_and_the_panel_says_why(monkeypatch):
    from fow import maintenance as MT, vdamage as VD
    g, ps, v = _tank(monkeypatch, {"tracks": VD.OUT}, track=100.0)
    ps.on_key(Key(char="A"))
    v.ai["hit_turn"] = g.turn + 40                   # (rounds still striking the hull)
    _frames(ps, 12)
    assert not MT.quiet(g, v) and v.ai["maint"]["track"] == 100.0
    assert g.player_job["kind"] == "fix" and "shot at" in g.player_job["text"] and g.player.vehicle is v


def test_the_last_man_gets_out_of_a_tank_the_crew_has_given_up():
    g = _ground("tank_crew")
    p = g.player
    v = _aboard(g)
    succession.set_autopilot(g, True)
    v.crew = 0
    v.abandoned = True                               # (vdamage.crew_hit, with the seats counted empty)
    AI.soldier_act(g, p)
    assert p.vehicle is None and g.soldier_at.get((p.x, p.y)) is p
    assert g.player_job is None or g.player_job["kind"] != "crew"


def test_a_fitters_recover_task_progresses_and_completes_with_credit(monkeypatch):
    from fow import maintenance as MT, vdamage as VD
    monkeypatch.setattr(MT, "call_truck", lambda *a, **k: None)     # (he is the fitter: nobody else comes)
    g = _ground("motor_sergeant")
    p = g.player
    v = tank(g, p.x + 8, p.y + 4)
    v.parts["engine"] = VD.DAMAGED
    officer = man(g, p.x - 2, p.y, rank=p.rank + 3)
    g.duty.give(g, "recover", officer, (v.x, v.y), vid=v.id, job="engine")
    succession.set_autopilot(g, True)
    work = lambda: (v.ai.get("maint") or {}).get("engine", 0)                   # noqa: E731
    until(g, lambda: v.near(p.x, p.y) <= 1 and p.ai.get("helping") == v.id and work() > 0, 60, step=g.world_turn)
    w0 = work()
    for _ in range(60):
        g.world_turn()
    assert work() > w0 + 200                         # the engine really is being stripped: man-seconds go in
    v.ai["maint"]["engine"] = MT.ENGINE_WORK - 200   # (the half hour later)
    v.ai["field_parts"] = 1                          # (and the part has come up)
    done = g.duty.done
    until(g, lambda: "engine" not in MT.repairs(v) and g.duty.done > done, 80, step=g.world_turn)
    assert g.duty.done == done + 1 and g.duty.failed == 0 and g.__dict__.get("trade", {}).get("recover") == 1


# one for each other kind of order the book can hold
def test_order_kind_fire_mission_he_serves_his_tube_until_his_rounds_are_fired():
    from fow.data.vehicles import BATTERIES
    g, _ = _ranks("mortarman")
    p = g.player
    p.squad.kind = "mortar"
    f = g.support.fires
    here = (g.sector.x, g.sector.y)
    f._add_battery(g, p.side, p.nation, BATTERIES["us_81"], here)   # (the platoon whose tubes these are)
    f.link_mortars(g, spawn=False)
    b = f.player_battery(g)
    assert b is not None
    f.start(g, b, ("map", here, (p.x + 40, p.y + 20)), delay=0)
    mission = f.player_mission(g)[1]
    share = mission["player_left"]
    succession.set_autopilot(g, True)
    until(g, lambda: f.player_mission(g) is None, 600, step=g.world_turn)
    assert mission.get("player_fired") == share > 0, mission                    # every round of his share fired
    assert g.player_job["kind"] == "fire"


def test_order_kind_guard_he_goes_to_his_post_and_stands_it_until_relieved():
    from fow import orders as O
    g = _ground()
    p = g.player
    gate = (p.x + 12, p.y + 6)
    here = (g.sector.x, g.sector.y)
    g.base_order = dict(kind="guard", sector=here, post=gate, secs=120, start=None, away=0, stage="out",
                        issued=g.turn, deadline=g.turn + 3000, text="Guard the gate.", authority=10,
                        by=dict(name="Capt. Able", role="adjutant", sector=here, base="headquarters", rank=10),
                        reward=dict(merit=1, rep=1))
    assert O.active(g)["key"] == "base"
    succession.set_autopilot(g, True)
    until(g, lambda: g.base_order is None or g.base_order.get("stage") == "done" or not g.autopilot, 400,
          step=g.world_turn)
    assert g.autopilot and g.base_order is not None and g.base_order["stage"] == "done", (g.base_order, g.player_job)
    assert _near(p, *gate) <= 2 and g.duty.strikes == 0


def test_an_order_that_ends_in_a_conversation_is_walked_to_and_then_handed_back(monkeypatch):
    g = _leading()
    p = g.player
    tx, ty = p.x + 10, p.y
    _order(monkeypatch, "personnel", tx, ty, "HQ")
    succession.set_autopilot(g, True)
    for _ in range(80):
        if not g.autopilot:
            break
        assert jobs.act(g, p, [], p.squad, "hold", 999), "stopped short of the place without handing him back"
    assert not g.autopilot and _near(p, tx, ty) <= 2
    # switched on again without seeing to it: he doesn't walk a circle between HQ and the section, or
    # hand himself straight back
    succession.set_autopilot(g, True)
    here = p.pos
    for _ in range(5):
        jobs.act(g, p, [], p.squad, "hold", 999)
    assert g.autopilot and g.player_job["kind"] != "orders" and _near(p, *here) <= 5


def test_order_kinds_that_end_in_a_talk_are_walked_to_and_handed_back(monkeypatch):
    """Intelligence, a service visit, the conference, the adjutant's errands, liberty and the warrant (and
    personnel, above): he walks there; what is said there is yours."""
    g = _ground()
    p = g.player
    start, (tx, ty) = p.pos, (p.x + 10, p.y + 3)
    man(g, tx, ty, role="port_officer")              # (the man liberty and the warrant are put right with)
    for key in ("intelligence", "contact:supply", "service", "base", "liberty", "awol"):
        put(g, p, *start)
        _order(monkeypatch, key, tx, ty)
        succession.set_autopilot(g, True)
        for _ in range(80):
            if not g.autopilot:
                break
            assert jobs.act(g, p, [], p.squad, "hold", 999), (key, g.player_job)
        assert not g.autopilot and _near(p, tx, ty) <= 2, key


def test_order_kinds_with_a_place_are_gone_to_and_held(monkeypatch):
    """mission and field orders: to the place, and there he stays (scenarios.py judges the rest)."""
    g = _ground()
    p = g.player
    start, (tx, ty) = p.pos, (p.x + 12, p.y + 4)
    for key in ("mission", "field"):
        put(g, p, *start)
        succession.set_autopilot(g, False)
        _order(monkeypatch, key, tx, ty, "the crossroads")
        succession.set_autopilot(g, True)
        for _ in range(60):
            if _near(p, tx, ty) <= 2:
                break
            p.moves = 100
            AI.soldier_act(g, p)
        assert _near(p, tx, ty) <= 2, key
        here = p.pos
        for _ in range(10):
            p.moves = 100
            AI.soldier_act(g, p)
        assert g.autopilot and _near(p, *here) <= 1, key
