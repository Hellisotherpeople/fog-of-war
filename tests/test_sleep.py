"""Sleep is a real state: depth, quality, debt, and the things that wake a man."""
from __future__ import annotations

import tcod

from scene import NEVER, enemy, field, play, until

from fow import jobs, pace, sleep
from fow.play import Key


def test_n_lies_down_the_world_runs_and_n_gets_up():
    g = field()
    ps = play(g, fast_quiet=True)
    p = g.player
    p.fatigue = 80
    t0, f0 = g.turn, p.fatigue
    ps.on_key(Key(char="N"))
    assert sleep.asleep(p)

    def frame():
        ps.anim = ps.anim_next = 0
        ps.tick()
    until(g, lambda: g.turn > t0 + 60, 200, step=frame)         # (the war goes on, a second at a time)
    assert sleep.asleep(p) and p.fatigue < f0
    ps.on_key(Key(char="N"))
    assert not sleep.asleep(p)


def test_moving_wakes_you_and_moves():
    g = field()
    ps = play(g)
    p = g.player
    assert sleep.begin(g, p)
    ps.on_key(Key(sym=tcod.event.KeySym.UP))
    assert not sleep.asleep(p) and p.pos == (10, 9)


def test_an_enemy_close_wakes_you():
    g = field()
    p = g.player
    assert sleep.begin(g, p)
    g.world_turn()
    assert sleep.asleep(p)                          # (an empty field: nothing to wake for)
    e = enemy(g, p.x + 4, p.y)
    for i in list(e.inv):                           # (unarmed: it is his boots that do it, not his rifle)
        e.remove_item(i)
    e.weapon = None
    until(g, lambda: not sleep.asleep(p), 3, step=g.world_turn)
    assert p.hit_turn == NEVER and p.suppression == 0


def test_fire_close_wakes_you():
    g = field()
    p = g.player
    assert sleep.begin(g, p)
    p.suppression = 60
    g.world_turn()
    assert not sleep.asleep(p)


def test_a_bed_is_better_than_wet_grass():
    g = field()
    p = g.player
    p.stance = 2
    q_grass = sleep.quality(g, p)
    g.weather = "rain"
    q_wet = sleep.quality(g, p)
    g.map.set(p.x, p.y, "bed", refresh=True)
    assert sleep.quality(g, p) > q_grass > q_wet


def test_sleep_debt_slows_you_and_ruins_your_aim():
    g = field()
    p = g.player
    p.ai["sleep_debt"] = 0
    s0, a0 = pace.speed_mult(p), pace.aim_penalty(g, p)
    p.ai["sleep_debt"] = 95
    assert pace.speed_mult(p) < s0 and pace.aim_penalty(g, p) > a0


def test_autopilot_gets_his_head_down_at_night():
    def beds_down(hour):
        g = field(hour=hour)
        p = g.player
        p.fatigue = 70                              # (tired, not falling over)
        g.map.pos_cover[p.x, p.y] = 60
        sq = p.squad
        sq.state, sq.last_contact = "hold", NEVER   # (the section at rest: nobody beds down in an advance)
        c = jobs._survival(g, p, [], 999)
        return bool(c) and sleep.asleep(p) and g.__dict__["player_job"]["kind"] == "sleep"
    assert beds_down(1)
    assert not beds_down(13)
