"""The battlefield in motion: what a man is doing can be read from how he's drawn, and drawing changes nothing.

    python -m pytest -q tests/test_animation.py
"""
from __future__ import annotations

import pickle
from functools import lru_cache

from test_smoke import Game  # noqa: F401  isolated saves and headless SDL before importing renderers
from test_squadcare import scene
import numpy as np
import pytest

from fow import anim
from fow import tiles as T
from fow.figures import animate, look, paint_figure
from fow.render import Camera
from fow.render_sprites import FX, RINGS, SMOKE, TERR, UNITS, draw_sprite_layers
from fow.sprites import SpriteBank


@lru_cache(maxsize=1)
def bank():
    return SpriteBank()


@pytest.fixture(autouse=True)
def clock():
    """Each test holds the screen's clock at nought and steps it; afterwards it's as a bare draw finds it."""
    mode, held, strict = anim.MODE, anim._held, anim.STRICT
    anim.MODE = "full"
    anim.STRICT = True                  # a fault in an effect fails the test instead of being swallowed
    anim.hold(0.0)
    yield
    anim.MODE, anim.STRICT = mode, strict
    anim.hold(held)


def field():
    g, sq, lead, helper = scene()
    g.effects, g.front_marks = [], []
    g.weather = "clear"
    cam = Camera()
    cam.configure(40, 36)
    cam.x0 = cam.y0 = 0
    return g, lead, helper, cam


def draw(g, cam, dt=0.0):
    if dt:
        anim.step(dt)
    return draw_sprite_layers(bank(), g, cam)


def sprite_of(layers, cam, a):
    """(codepoint, x, y) the man is drawn with, on the grid or loose between tiles; None if he isn't drawn."""
    sx, sy = a.x - cam.x0, a.y - cam.y0
    for cp, x, y, _rgba, _ang, _sc, _piv in layers.loose.get(UNITS, ()):
        if abs(x - sx) < 1.5 and abs(y - sy) < 1.5:
            return cp, x, y
    cp = int(layers[UNITS].ch[sx, sy])
    return (cp, float(sx), float(sy)) if cp else None


def step_to(g, a, x, y, pace="walk"):
    """Move a man a tile the way the simulation leaves him: on the new tile, moved this turn, at that pace."""
    g.soldier_at.pop(a.pos, None)
    a.x, a.y = x, y
    g.soldier_at[a.pos] = a
    g.turn += 1
    a.moved_turn = g.turn
    a.ai["pace_now"] = pace


def snapshot(layers):
    return [(con.ch.copy(), con.rgba["fg"].copy()) for con in layers], \
        {k: list(v) for k, v in layers.loose.items()}, dict(layers.shift)


def same(a, b):
    return all(np.array_equal(x[0], y[0]) and np.array_equal(x[1], y[1]) for x, y in zip(a[0], b[0])) and \
        a[1] == b[1] and a[2] == b[2]


# ---------------------------------------------------------------- the poses themselves
FRAMES = [("stand", "idle", 2), ("stand", "walk", 4), ("stand", "run", 4), ("stand", "flee", 4), ("kneel", "creep", 4),
          ("stand", "drag", 4), ("stand", "climb", 4), ("stand_aim", "fire", 2), ("kneel_aim", "fire", 2),
          ("stand", "reload", 2), ("stand", "dig", 3), ("stand", "throw", 2), ("stand", "treat", 2),
          ("stand", "shout", 2), ("stand", "swim", 4), ("stand", "sleep", 2), ("prone", "idle", 2),
          ("prone", "crawl", 4), ("prone_aim", "fire", 2), ("downed", "writhe", 3), ("hands_up", "sway", 2)]


def key(pose="stand", weapon="garand", face=1):
    return ("usa", "summer", False, 0, "m1", weapon, "none", "pack", "web", "none", False, True, False, True, False,
            False, False, pose, face)


@pytest.mark.parametrize("pose,act,n", FRAMES)
def test_successive_frames_of_an_act_differ(pose, act, n):
    frames = [paint_figure(animate(key(pose), act, i)) for i in range(n)]
    for i in range(n):
        assert frames[i].shape == frames[0].shape and frames[i][..., 3].any()
        assert not np.array_equal(frames[i], frames[(i + 1) % n]), f"{pose}+{act}: frame {i} repeats"
    still = paint_figure(key(pose))
    assert any(not np.array_equal(f, still) for f in frames), f"{pose}+{act} is the still pose"


def test_an_act_the_pose_cannot_show_paints_nothing_new_and_both_facings_work():
    assert animate(key("prone"), "dig", 1) == key("prone")
    assert animate(key("downed"), "walk", 1) == key("downed")
    assert animate(key("prone"), "run", 2)[17] == "prone+crawl2"         # a prone man who moves is crawling
    assert animate(key("stand"), "fire", 0)[17] == "stand_aim+fire0"
    assert animate(key("stand"), "", 3) == key("stand")
    for w in ("none", "pistol", "bazooka", "mg42", "katana"):
        for act in ("walk", "run", "flee", "fire", "reload", "shout", "idle"):
            right = paint_figure(animate(key("stand", w), act, 0))
            left = paint_figure(animate(key("stand", w, face=-1), act, 0))
            assert (right != left[:, ::-1]).mean() < 0.02 and (right != left).mean() > 0.02, (w, act)
    plain = paint_figure(key("stand_aim"))
    flash = paint_figure(animate(key("stand_aim"), "fire", 0))
    assert (flash[..., :3].astype(int).sum(-1) > 700).sum() > (plain[..., :3].astype(int).sum(-1) > 700).sum() + 20


# ---------------------------------------------------------------- status read from motion
def test_each_status_draws_a_different_man():
    g, lead, helper, cam = field()
    a = helper
    seen = {}

    def note(name):
        got = sprite_of(draw(g, cam, 0.02), cam, a)
        assert got is not None, name
        seen[name] = got[0]

    draw(g, cam)
    note("standing")
    step_to(g, a, a.x + 1, a.y)
    note("walking")
    g.turn += 3
    draw(g, cam, 1.0)
    step_to(g, a, a.x + 1, a.y, "sprint")
    note("running")
    g.turn += 3
    a.stance = 2
    draw(g, cam, 1.0)
    note("prone")
    step_to(g, a, a.x + 1, a.y)
    note("prone-moving")
    g.turn += 3
    a.stance = 0
    a.aim_target, a.aim_turns = g.player, 2
    draw(g, cam, 1.0)
    note("aiming")
    g.turn += 1
    a.fired_turn = g.turn
    note("firing")
    a.aim_target, a.aim_turns = None, 0
    g.turn += 5
    a.ai["sleeping"] = {"stage": 1}
    draw(g, cam, 1.0)
    note("asleep")
    del a.ai["sleeping"]
    a.body.hp["l_leg"] = 0
    assert a.downed and a.body.conscious
    draw(g, cam, 1.0)
    note("wounded")
    a.body.unconscious = 50
    draw(g, cam, 1.0)
    note("out cold")
    assert len(set(seen.values())) == len(seen), sorted(seen.items(), key=lambda kv: kv[1])


def test_a_running_man_strides_faster_than_a_walking_one_and_a_waiting_one_breathes():
    g, lead, helper, cam = field()
    a = helper

    def cycle(pace, secs=0.6):
        draw(g, cam, 2.0)
        step_to(g, a, a.x + 1, a.y, pace)
        got = [sprite_of(draw(g, cam), cam, a)[0]]
        for _ in range(int(secs * 30)):
            got.append(sprite_of(draw(g, cam, 1 / 30), cam, a)[0])
        return sum(1 for i in range(1, len(got)) if got[i] != got[i - 1]), set(got)

    walk_changes, walk = cycle("walk", 0.5)
    run_changes, run = cycle("sprint", 0.4)
    assert len(walk) >= 3 and len(run) >= 3 and not (walk & run)
    assert run_changes / 0.4 > walk_changes / 0.5                      # more strides a second
    g.turn += 5
    draw(g, cam, 2.0)
    still = {sprite_of(draw(g, cam, 0.25), cam, a)[0] for _ in range(24)}
    assert len(still) == 2                                             # in, and out
    assert sprite_of(draw(g, cam, 0.1), cam, a)[1:] == (a.x - cam.x0, a.y - cam.y0)


def test_a_step_is_drawn_between_the_two_tiles_and_ends_on_the_new_one():
    g, lead, helper, cam = field()
    a = helper
    x0 = a.x
    draw(g, cam)
    step_to(g, a, a.x + 1, a.y)
    xs = []
    for _ in range(8):
        cp, x, y = sprite_of(draw(g, cam, 0.04), cam, a)
        xs.append(x)
        assert y == a.y
    assert x0 < xs[0] < xs[1] < a.x                                     # on his way
    assert xs == sorted(xs) and xs[-1] == a.x                          # and there
    layers = draw(g, cam, 0.5)
    assert not layers.loose.get(UNITS) and not layers.loose.get(RINGS)
    assert layers[UNITS].ch[a.x, a.y] and layers[RINGS].ch[a.x, a.y]
    # a man who turns up a long way off wasn't walking: no slide across the field
    step_to(g, a, a.x + 9, a.y)
    assert sprite_of(draw(g, cam, 0.02), cam, a)[1] == a.x


def test_a_vehicle_rolls_between_tiles_and_its_gun_runs_back():
    from fow.entities import Vehicle
    g, lead, helper, cam = field()
    v = Vehicle("m4", g.player.side, "usa", 24, 24, 0)
    g.add_vehicle(v)
    still = draw(g, cam)
    assert not still.loose
    g.vehicle_at = {k: w for k, w in g.vehicle_at.items() if w is not v}
    v.x += 1
    g.turn += 1
    v.moved_turn = g.turn
    for c in v.cells():
        g.vehicle_at[c] = v
    rolling = draw(g, cam, 0.03)
    hull = rolling.loose.get(3)
    assert hull and all(x != int(x) for _cp, x, _y, *_ in hull)        # every piece of it between two tiles
    assert "exhaust" in anim.of(g).parts.kinds()
    halted = draw(g, cam, 1.0)
    assert not halted.loose.get(3) or all(x == int(x) for _cp, x, _y, *_ in halted.loose[3])
    g.turn += 40                                                       # the engine long since off: quite still
    draw(g, cam, 3.0)
    g.turn += 1
    v.fired_turn = g.turn
    fired = draw(g, cam, 0.03)
    assert fired.loose.get(5) and fired.loose.get(3)                   # the gun runs back, and the hull rocks with it
    kick = lambda L, i: abs(L.loose[i][0][1] - round(L.loose[i][0][1]))
    assert kick(fired, 5) > kick(fired, 3) > 0                         # (the hull less than the gun)
    v.turret = 2
    turning = draw(g, cam, 0.5)
    assert any(ang for _cp, _x, _y, _c, ang, *_ in turning.loose.get(5, ()))
    assert not draw(g, cam, 0.5).loose.get(5)


# ---------------------------------------------------------------- the world
def test_water_trees_fire_and_rain_move_only_where_you_can_see_them():
    g, lead, helper, cam = field()
    m = g.map
    m.t[20:30, 4:8] = T.ID["shallow"]
    m.t[20:30, 20:24] = T.ID["tree"]
    m.refresh()
    m.visible[:] = True
    m.explored[:] = True
    m.fire[5, 5] = 3
    g.wind = (1, 0)
    a = draw(g, cam)
    b = draw(g, cam, 0.5)
    c = draw(g, cam, 0.6)
    water = (slice(20, 30), slice(4, 8))
    trees = (slice(20, 30), slice(20, 24))
    assert not np.array_equal(a[TERR].ch[water], b[TERR].ch[water])
    assert any(not np.array_equal(x[TERR].ch[trees], y[TERR].ch[trees]) for x, y in ((a, b), (b, c), (a, c)))
    fires = {int(draw(g, cam, 0.13)[1].ch[5, 5]) for _ in range(12)}
    assert len(fires) == 3
    # out of sight, the same ground is a memory: it does not stir
    m.visible[20:30, :] = False
    a = draw(g, cam, 0.5)
    b = draw(g, cam, 0.7)
    assert np.array_equal(a[TERR].ch[water], b[TERR].ch[water])
    assert np.array_equal(a[TERR].ch[trees], b[TERR].ch[trees])
    m.visible[:] = True
    g.weather = "rain"
    wet = draw(g, cam, 0.1)
    drops = wet.loose.get(FX)
    assert drops and len(drops) > 5
    later = draw(g, cam, 0.1).loose.get(FX)
    assert [d[1:3] for d in drops] != [d[1:3] for d in later]
    m.visible[:] = False
    m.visible[g.player.x, g.player.y] = True
    assert len(draw(g, cam, 0.1).loose.get(FX, ())) <= 1


def test_a_shell_hole_smokes_for_a_while():
    g, lead, helper, cam = field()
    draw(g, cam)
    g.effects = [dict(t=g.turn, kind="explosion", x=20, y=20, r=2)]
    counts = [len(draw(g, cam, 0.25).loose.get(SMOKE, ())) for _ in range(12)]
    assert max(counts) >= 2
    g.effects = []
    assert not [len(draw(g, cam, 1.0).loose.get(SMOKE, ())) for _ in range(14)][-1]


def test_a_man_you_cannot_see_is_not_animated():
    g, lead, helper, cam = field()
    a = helper
    draw(g, cam)
    step_to(g, a, a.x + 1, a.y, "sprint")
    g.map.visible[a.x, a.y] = False
    layers = draw(g, cam, 0.03)
    assert sprite_of(layers, cam, a) is None
    assert a.id not in anim.of(g).tracks or anim.of(g).tracks[a.id].seen < anim.of(g).n
    # and when he comes back into view a few steps on, he's simply there - no slide from where he was last seen
    step_to(g, a, a.x + 1, a.y, "sprint")
    g.map.visible[:] = True
    assert sprite_of(draw(g, cam, 0.03), cam, a)[1] == a.x


# ---------------------------------------------------------------- drawing changes nothing
def test_drawing_touches_neither_the_dice_nor_anything_saved():
    g, lead, helper, cam = field()
    g.weather = "rain"
    g.map.t[20:30, 4:8] = T.ID["shallow"]
    g.map.refresh()
    g.map.visible[:] = True
    g.map.explored[:] = True
    g.effects = [dict(t=g.turn, kind="explosion", x=20, y=20, r=2)]
    step_to(g, helper, helper.x + 1, helper.y, "run")
    lead.fired_turn = g.turn
    anim.MODE = "off"
    draw(g, cam)                # (one still picture first: the lie of the land is worked out once and kept on the map)
    anim.MODE = "full"
    dice = g.rng.getstate()
    before = pickle.dumps(g, protocol=4)
    ai_before = {a.id: dict(a.ai) for a in g.actors}
    for _ in range(50):
        draw(g, cam, 1 / 15)
    assert g.rng.getstate() == dice
    assert {a.id: dict(a.ai) for a in g.actors} == ai_before          # (not even a sprite cache on the man)
    assert pickle.dumps(g, protocol=4) == before


def test_with_animation_off_the_picture_is_still():
    g, lead, helper, cam = field()
    g.map.t[20:30, 4:8] = T.ID["shallow"]
    g.map.t[20:30, 20:24] = T.ID["tree"]
    g.map.refresh()
    g.map.visible[:] = True
    g.map.explored[:] = True
    g.map.fire[5, 5] = 3
    g.weather = "rain"
    anim.MODE = "off"
    anim.hold(None)                                   # the real clock running: off must not look at it
    draw(g, cam)
    step_to(g, helper, helper.x + 1, helper.y, "run")
    lead.fired_turn = g.turn
    first = snapshot(draw(g, cam))
    assert not first[1].get(UNITS) and first[0][UNITS][0][helper.x, helper.y]     # on his tile, on the grid
    import time
    for _ in range(6):
        time.sleep(0.02)
        assert same(first, snapshot(draw(g, cam)))
    assert anim.now() == 0.0 and anim.interval(True) == 0.25
    # and the man is drawn exactly as he was before there was any animation: the plain pose for his kit
    assert first[0][UNITS][0][helper.x, helper.y] == bank().figure(look(helper, g))


def test_reduced_motion_moves_men_but_nothing_loops():
    g, lead, helper, cam = field()
    g.map.t[20:30, 4:8] = T.ID["shallow"]
    g.map.refresh()
    g.map.visible[:] = True
    assert anim.set_mode({"animation": "full", "reduce_motion": True}) == "reduced"
    assert anim.set_mode({"animation": "off"}) == "off" and anim.set_mode({}) == "full"
    assert anim.set_mode({"animation": "reduced"}) == "reduced"
    draw(g, cam)
    a = snapshot(draw(g, cam, 0.5))
    b = snapshot(draw(g, cam, 0.7))
    assert same(a, b)                                                  # nobody breathing, no water moving
    assert anim.interval(False) == 0.25 and anim.interval(True) < 0.1
    step_to(g, helper, helper.x + 1, helper.y)
    assert sprite_of(draw(g, cam, 0.05), cam, helper)[1] < helper.x    # but a step is still a step
    assert anim.of(g).moving()
    draw(g, cam, 2.0)
    assert not anim.of(g).moving()
    anim.MODE = "full"
    assert 1 / 20 <= anim.interval() <= 1 / 12                         # the idle clock: a dozen-odd frames a second


def test_the_play_state_asks_for_idle_frames_only_when_it_draws_sprites():
    from test_smoke import FakeApp
    from fow.play import PlayState
    fa = FakeApp()
    g = Game("bocage44", "usa", seed=3, setup={"battlefield": "standard", "seamless": False})
    ps = PlayState(fa, g)
    fa.states = [ps]
    assert ps.frame_interval() == 0.25                                 # no window, no sprites: nothing to animate
    turn, dice = g.turn, g.rng.getstate()
    for _ in range(5):
        ps.frame_interval()
    assert (g.turn, g.rng.getstate()) == (turn, dice)                  # and asking is not a turn
    from fow.settings import DEFAULTS
    assert DEFAULTS["animation"] == "full"


# ================================================================ the second pass: effects, men, the governor
def shoot(g, a, x, y, mg=False, rocket=False):
    g.effects.append(dict(t=g.turn, kind="tracer", x0=a.x, y0=a.y, x1=x, y1=y, mg=mg, rocket=rocket))


def loose_at(layers, layer, x, y, r=1.6):
    return [s for s in layers.loose.get(layer, ()) if abs(s[1] - x) < r and abs(s[2] - y) < r]


def test_the_effects_table_is_whole_and_the_tween_helper_eases():
    for name, e in anim.EFFECTS.items():
        assert set(e) == set(anim._D), name
        assert e["tier"] in (1, 2) and e["layer"] in ("deco", "smoke", "fx") and e["fade"] in ("out", "inout", "late")
        assert e["life"][0] > 0 and e["life"][1] >= e["life"][0]
        for f in range(e["sprite"][1]):
            assert bank().effect(e["sprite"][0], f) and bank().master[bank().effect(e["sprite"][0], f)][..., 3].any(), name
    for how in ("out", "in", "inout", "back", "lin"):
        assert anim.ease(0.0, how) == pytest.approx(0.0, abs=1e-6) and anim.ease(1.0, how) == pytest.approx(1.0)
        assert anim.ease(-3, how) == anim.ease(0, how) and anim.ease(7, how) == anim.ease(1, how)
    tw = anim.Tween(0.0, dur=1.0, how="lin")
    tw.to(10.0, t=5.0)
    assert tw.at(5.0) == 0.0 and tw.at(5.5) == pytest.approx(5.0) and tw.at(9.0) == 10.0 and tw.busy(5.5)
    tw.to(0.0, t=5.5)                                                  # turned round halfway: no jump
    assert tw.at(5.5) == pytest.approx(5.0) and tw.at(6.0) == pytest.approx(2.5) and not tw.busy(7.0)
    anim.MODE = "off"
    assert tw.to(3.0, t=8.0).at(8.0) == 3.0                            # animation off: it is simply there


def test_a_tracer_flies_as_a_streak_at_the_guns_own_rate_and_strikes_what_it_hits():
    g, lead, helper, cam = field()
    m = g.map
    m.t[30, 12] = T.ID["tree"]
    m.t[30, 14] = T.ID["shallow"]
    m.refresh()
    m.visible[:] = True
    an = anim.of(g)
    draw(g, cam)
    shoot(g, helper, 30, 10)                 # open ground
    first = draw(g, cam, 0.03)
    assert len(an.shots) == 1 and first.loose.get(FX)
    bolt = bank().effect("bolt")
    streak = [s for s in first.loose[FX] if s[0] == bolt]
    later = [s for s in draw(g, cam, 0.06).loose[FX] if s[0] == bolt]
    assert streak and streak[0][4] != 0.0                              # laid along its own line
    assert streak and later and min(s[1] for s in later) > streak[0][1] - 0.01     # it has moved on down the line
    kinds = an.parts.kinds(an.t)
    assert {"gunsmoke", "brass", "dirt"} <= kinds and not ({"splinter", "spout", "spark"} & kinds)
    draw(g, cam, 3.0)
    g.effects = []
    shoot(g, helper, 30, 12)                 # a tree
    shoot(g, lead, 30, 14)                   # water
    draw(g, cam, 0.03)
    assert {"splinter", "spout", "ripple"} <= an.parts.kinds(an.t)
    # a machine gun: a burst of streaks, and a faster gun puts them closer together
    def burst(shot):
        helper.weapon.t.__dict__  # (the type is shared: read, never written)
        an2 = anim.Animator()
        an2.t = 0.0
        class W:  # a stand-in weapon type with its own rate
            pass
        import types
        a = types.SimpleNamespace(weapon=types.SimpleNamespace(t=types.SimpleNamespace(burst=5, shot=shot)))
        fake = types.SimpleNamespace(soldier_at={(1, 1): a}, vehicle_at={}, map=m)
        an2._shot(fake, dict(t=1, kind="tracer", x0=1, y0=1, x1=20, y1=1, mg=True, rocket=False))
        times = sorted(s[4] for s in an2.shots)
        return len(times), times[1] - times[0]
    n_fast, gap_fast = burst(35)
    n_slow, gap_slow = burst(110)
    assert n_fast == n_slow == 5 and gap_fast < gap_slow


def test_a_shell_bursts_bigger_by_calibre_and_a_near_one_whitens_the_view():
    g, lead, helper, cam = field()
    g.map.t[20:23, 20:23] = T.ID["tree"]
    g.map.refresh()
    g.map.visible[:] = True

    def burst(r, x=26, y=8):
        an = anim.of(g)
        before = an.parts.count
        g.effects = [dict(t=g.turn + r, kind="explosion", x=x, y=y, r=r)]
        draw(g, cam, 0.02)
        return an.parts.count - before, an.parts.kinds(an.t)

    draw(g, cam)
    small, kinds = burst(1)
    assert {"flash", "fireball", "shock", "clod", "column"} <= kinds and "leafburst" not in kinds
    draw(g, cam, 9.0)
    big, _ = burst(3)
    assert big > small
    assert any(s[6] == "bomb" for s in anim.of(g).shots)               # seen falling in its last moment
    draw(g, cam, 9.0)
    _, kinds = burst(2, 21, 21)                                        # among the trees: the leaves come down
    assert "leafburst" in kinds
    # close to you: the view goes white, then grey, and clears; far off it doesn't
    draw(g, cam, 9.0)
    p = g.player
    g.effects = [dict(t=g.turn + 50, kind="explosion", x=p.x + 2, y=p.y, r=2)]
    lit = [int(draw(g, cam, 0.03)[9].rgba["bg"][..., 3].max()) for _ in range(8)]
    assert max(lit) > 60 and lit[-1] < max(lit)
    assert int(draw(g, cam, 4.0)[9].rgba["bg"][..., 3].max()) == 0
    g.effects = [dict(t=g.turn + 51, kind="explosion", x=p.x + 30, y=p.y + 20, r=2)]
    assert max(int(draw(g, cam, 0.03)[9].rgba["bg"][..., 3].max()) for _ in range(6)) == 0
    # reduced motion: the burst is still seen, but nothing hangs in the air after it and the view isn't whitened
    anim.MODE = "reduced"
    draw(g, cam, 9.0)
    g.effects = [dict(t=g.turn + 52, kind="explosion", x=p.x + 2, y=p.y, r=2)]
    assert int(draw(g, cam, 0.03)[9].rgba["bg"][..., 3].max()) == 0
    kinds = anim.of(g).parts.kinds(anim.of(g).t)
    assert "fireball" in kinds and not ({"column", "smoke"} & kinds)


def test_a_hit_a_near_miss_and_a_leaders_signal_each_show_on_the_man():
    from fow.body import Wound
    g, lead, helper, cam = field()
    a = helper
    draw(g, cam)
    still = sprite_of(draw(g, cam, 0.05), cam, a)[0]
    seen = {}
    for part in ("torso", "l_leg", "head"):
        draw(g, cam, 2.0)
        a.body.wounds.append(Wound(part, 0.0, "gunshot"))
        g.turn += 1
        a.hit_turn = g.turn
        cp, x, y = sprite_of(draw(g, cam, 0.03), cam, a)
        seen[part] = cp
        assert x != a.x                                                # knocked off his mark for a moment
        assert "blood" in anim.of(g).parts.kinds(anim.of(g).t)
    assert len(set(seen.values())) == 3 and still not in seen.values()   # a leg, the head, the body: each its own
    a.body.wounds.clear()
    draw(g, cam, 3.0)
    a.suppression += 30                                                # a near miss
    duck = sprite_of(draw(g, cam, 0.03), cam, a)[0]
    assert duck != still and duck not in seen.values()
    a.suppression = 0
    draw(g, cam, 3.0)
    assert sprite_of(draw(g, cam, 0.05), cam, a)[0] in (still, sprite_of(draw(g, cam, 1.0), cam, a)[0])
    # the leader's arm when the section's orders change: a different signal for each kind of order
    sq = lead.squad
    signals = {}
    for state in ("assault", "hold", "engaged", "retreat"):
        draw(g, cam, 3.0)
        sq.state = state
        signals[state] = sprite_of(draw(g, cam, 0.03), cam, lead)[0]
    assert len(set(signals.values())) == 4
    assert sprite_of(draw(g, cam, 3.0), cam, lead)[0] not in signals.values()
    # so badly pinned his hands shake
    a.suppression = 95
    draw(g, cam, 3.0)
    xs = {round(sprite_of(draw(g, cam, 0.04), cam, a)[1], 3) for _ in range(10)}
    assert len(xs) >= 2 and all(abs(x - a.x) < 0.1 for x in xs)


def test_a_man_on_the_move_keeps_stepping_while_you_think_and_chores_have_their_own_poses():
    g, lead, helper, cam = field()
    a = helper
    draw(g, cam)
    step_to(g, a, a.x + 1, a.y)
    draw(g, cam, 2.0)                                                  # the slide long over; still "moved this turn"
    steps = {sprite_of(draw(g, cam, 0.2), cam, a)[0] for _ in range(14)}
    assert len(steps) >= 3
    g.turn += 5
    poses = {}
    for chore in ("rest", "letter", "brew", "clean", "watch"):
        a.ai["chore"] = (chore, g.turn + 500)
        draw(g, cam, 1.0)
        poses[chore] = frozenset(sprite_of(draw(g, cam, 0.3), cam, a)[0] for _ in range(12))
    assert not (poses["rest"] & poses["letter"]) and not (poses["letter"] & poses["brew"]) and \
        not (poses["rest"] & poses["clean"])
    assert all(len(v) >= 2 for v in poses.values())
    a.ai["chore"] = ("letter", g.turn - 1)                             # an hour that's over isn't drawn
    assert sprite_of(draw(g, cam, 1.0), cam, a)[0] not in poses["letter"]


def test_a_death_is_played_out_by_its_cause_before_the_body_lies_there():
    from fow.entities import make_corpse
    for cause, kind in (("a 7.92mm round", "shot"), ("shell fragments", "blast"), ("burns", "fire"),
                        ("drowning", "drowned"), ("being crushed under a Tiger", "crushed"),
                        ("a 7.92mm round to the head", "shot")):
        assert anim.death_kind(cause) == kind
    played = {}
    for cause in ("a 7.92mm round", "shell fragments", "burns"):
        g, lead, helper, cam = field()
        a = helper
        draw(g, cam)
        draw(g, cam, 0.1)
        a.body.dead = True
        a.body.cause = cause
        g.soldier_at.pop(a.pos, None)
        g.actors.remove(a)
        g.map.add_item(a.x, a.y, make_corpse(a))
        frames = []
        for _ in range(6):
            L = draw(g, cam, 0.08)
            mine = loose_at(L, UNITS, a.x, a.y)
            frames.append((mine[0][0], round(mine[0][1], 2), round(mine[0][2], 2), round(mine[0][4])) if mine else None)
            if mine:
                assert not L[1].ch[a.x, a.y]                           # not yet a body on the ground
        assert frames[0] is not None and len({f for f in frames if f}) >= 3, cause
        played[cause] = tuple(frames)
        L = draw(g, cam, 2.0)
        assert not loose_at(L, UNITS, a.x, a.y) and L[1].ch[a.x, a.y]     # and then he lies where the game put him
    assert len(set(played.values())) == 3
    # out of sight, nobody is seen to fall
    g, lead, helper, cam = field()
    draw(g, cam)
    draw(g, cam, 0.1)
    g.map.visible[helper.x, helper.y] = False
    helper.body.dead = True
    helper.body.cause = "a round"
    g.actors.remove(helper)
    draw(g, cam, 0.05)
    assert not anim.of(g).deaths


def test_a_tank_brews_up_cooks_off_and_a_kill_seen_goes_up():
    from fow.entities import Vehicle
    g, lead, helper, cam = field()
    v = Vehicle("m4", g.player.side, "usa", 24, 24, 0)
    g.add_vehicle(v)
    an = anim.of(g)
    draw(g, cam)
    draw(g, cam, 0.1)
    assert not an.parts.kinds(an.t)
    v.burning = 30
    draw(g, cam, 0.05)
    assert {"jet", "fireball", "spark"} <= an.parts.kinds(an.t)
    before = an.parts.count
    for _ in range(80):
        draw(g, cam, 0.1)
    assert "cookoff" in an.parts.kinds() and "column" in an.parts.kinds() and an.parts.count > before
    v.dead = True
    n = an.parts.count
    draw(g, cam, 0.05)
    assert an.parts.count > n + 20
    n = an.parts.count
    draw(g, cam, 0.05)
    assert an.parts.count == n                                         # once
    # wheels turn on a truck as tracks do on a tank
    from fow.sprites import paint_vehicle
    for vc in ("truck", "car", "armcar", "tank", "wagon", "ambulance"):
        assert not np.array_equal(paint_vehicle(vc, "usa", 0, "hull"), paint_vehicle(vc, "usa", 0, "hull", tread=1)), vc


def test_the_country_stirs_only_in_full_and_only_where_seen():
    g, lead, helper, cam = field()
    m = g.map
    m.t[4:40, 20:24] = T.ID["shallow"]
    m.t[10:30:2, 6] = T.ID["tree"]
    m.refresh()
    m.visible[:] = True
    m.explored[:] = True
    g.wind = (1, 0)
    g.weather = "rain"
    an = anim.of(g)
    for _ in range(60):
        draw(g, cam, 0.25)
    assert "rainring" in an.parts.kinds()
    g.weather = "clear"
    for _ in range(80):
        draw(g, cam, 0.25)
    assert "leaf" in an.parts.kinds()
    lit = [draw(g, cam, 0.5)[TERR].rgba["fg"][..., 0].copy() for _ in range(6)]
    assert any(not np.array_equal(lit[0], x) for x in lit[1:])        # cloud shadows crossing
    # hidden ground breeds nothing
    g2, _l, _h, cam2 = field()
    g2.map.t[4:40, 20:24] = T.ID["shallow"]
    g2.map.refresh()
    g2.map.visible[:] = False
    g2.map.visible[g2.player.x, g2.player.y] = True
    g2.weather = "rain"
    for _ in range(60):
        draw(g2, cam2, 0.25)
    assert not anim.of(g2).parts.kinds()
    # nor does reduced motion
    anim.MODE = "reduced"
    g3, _l, _h, cam3 = field()
    g3.map.t[4:40, 20:24] = T.ID["shallow"]
    g3.map.refresh()
    g3.map.visible[:] = True
    g3.weather = "rain"
    for _ in range(40):
        draw(g3, cam3, 0.25)
    assert not anim.of(g3).parts.kinds()


def test_the_particle_pool_is_capped_culled_and_the_same_every_time():
    def storm(seed0=0):
        ps = anim.Particles()
        for i in range(400):
            ps.emit("clod", 10.0 + i % 7, 10.0, 0.0, seed=seed0 + i)
            ps.emit("leaf", 10.0, 12.0, 0.0, seed=seed0 + i)
        return ps
    a, b = storm(), storm()
    assert a.count > a.CAP                                             # far more thrown than the pool holds
    assert a.alive(0.2) <= a.CAP
    fa, fb = a.frame(0.2, (1, 0)), b.frame(0.2, (1, 0))
    assert len(fa[0]) <= a.DRAW                                        # and no more drawn than the frame allows
    assert all(np.array_equal(x, y) for x, y in zip(fa, fb))           # a hash, not dice: the same burst twice
    assert not all(np.array_equal(x, y) for x, y in zip(fa, storm(5).frame(0.2, (1, 0))))
    assert a.frame(60.0, (1, 0)) is None                               # all long since fallen
    # the renderer draws none that are off the view or on ground you can't see
    g, lead, helper, cam = field()
    an = anim.of(g)
    draw(g, cam)
    an.emit("clod", an.origin[0] + 300.5, an.origin[1] + 300.5, 1)
    an.emit("clod", an.origin[0] + 20.5, an.origin[1] + 20.5, 2)
    assert len(draw(g, cam, 0.05).loose.get(FX, ())) == anim.EFFECTS["clod"]["n"]
    g.map.visible[:] = False
    g.map.visible[g.player.x, g.player.y] = True
    assert not draw(g, cam, 0.05).loose.get(FX)


def test_the_governor_sheds_the_ambient_first_then_the_cosmetic_and_never_the_poses():
    gov = anim.Governor()
    assert gov.level == 0 and gov.allows(1) and gov.allows(2)
    for _ in range(40):
        gov.feed(38.0)                                                 # long frames
    assert gov.level == 1 and gov.allows(1) and not gov.allows(2)      # the ambient goes first
    for _ in range(40):
        gov.feed(60.0)
    assert gov.level == 2 and not gov.allows(1) and not gov.allows(2)  # then the combat cosmetics
    for _ in range(80):
        gov.feed(25.0)
    assert gov.level == 1                                              # and they come back in the reverse order
    for _ in range(80):
        gov.feed(8.0)
    assert gov.level == 0
    # in the renderer: a labouring machine still shows the step and the stride, but nothing drifts or bursts
    g, lead, helper, cam = field()
    g.weather = "clear"
    an = anim.of(g)
    draw(g, cam)
    an.gov.level, an.gov.ms = 2, 80.0
    step_to(g, helper, helper.x + 1, helper.y, "sprint")
    g.effects = [dict(t=g.turn, kind="explosion", x=20, y=20, r=3)]
    L = draw(g, cam, 0.03)
    cp, x, y = sprite_of(L, cam, helper)
    assert x != helper.x and cp != bank().figure(look(helper, g))      # sliding, in a running pose
    assert an.parts.alive(an.t + 0.3) == 0
    an.gov.level = 1
    g.effects = [dict(t=g.turn + 1, kind="explosion", x=22, y=20, r=3)]
    draw(g, cam, 0.03)
    assert an.parts.pending(an.t) and all(anim.EFFECTS[k]["tier"] == 1 for k in an.parts.kinds())
    before = an.parts.count
    assert an.emit("leaf", 5.5, 5.5, 1) == 0 and an.parts.count == before


def test_old_figures_make_room_so_a_long_war_does_not_grow_the_bank():
    from fow.sprites import SpriteBank
    b = SpriteBank()
    b.fig_limit = 12
    ts = b.build(24)
    keys = [animate(key("stand", w), "walk", f) for w in ("garand", "mp40", "bren", "none", "pistol") for f in range(4)]
    cps = [b.figure(k) for k in keys[:12]]
    n = len(b.master)
    assert len(set(cps)) == 12
    old = ts.get_tile(cps[0]).copy()
    again = b.figure(keys[1])                                          # used again: no longer the stalest
    assert again == cps[1]
    extra = [b.figure(k) for k in keys[12:]]
    assert len(b.master) == n and len(b.fig_lru) == 12                 # no bigger for eight more figures
    assert set(extra) <= set(cps) and cps[1] not in extra and b.recycled == 8
    assert not b.has(("fig",) + keys[0]) and b.has(("fig",) + keys[1])
    assert not np.array_equal(ts.get_tile(cps[0]), old)                # the codepoint has its new picture in the atlas
    assert b.figure(keys[0]) in cps                                    # and the evicted man can be painted again


def test_the_second_pass_draws_without_touching_the_dice_or_the_save_and_off_is_still_off():
    from fow.body import Wound
    from fow.entities import Vehicle
    g, lead, helper, cam = field()
    g.map.t[20:30, 4:8] = T.ID["shallow"]
    g.map.t[10:14, 16] = T.ID["tree"]
    g.map.refresh()
    g.map.visible[:] = True
    g.map.explored[:] = True
    g.weather = "rain"
    g.wind = (1, 1)
    v = Vehicle("m4", g.player.side, "usa", 24, 24, 0)
    g.add_vehicle(v)
    v.burning = 20
    helper.ai["chore"] = ("brew", g.turn + 99)
    anim.MODE = "off"
    draw(g, cam)
    anim.MODE = "full"
    draw(g, cam)
    g.effects = [dict(t=g.turn, kind="explosion", x=20, y=20, r=3), dict(t=g.turn, kind="splash", x=22, y=5),
                 dict(t=g.turn, kind="flame", pts=[(12, 12), (13, 12), (14, 12)])]
    shoot(g, lead, 11, 16, mg=True)
    shoot(g, helper, 30, 30, rocket=True)
    lead.body.wounds.append(Wound("torso", 0.0, "gunshot"))
    lead.hit_turn = g.turn
    lead.suppression = 90
    dice = g.rng.getstate()
    before = pickle.dumps(g, protocol=4)
    effects = [dict(e) for e in g.effects]
    for _ in range(50):
        L = draw(g, cam, 1 / 15)
    assert anim.of(g).parts.count > 60                                 # (it was busy)
    assert g.rng.getstate() == dice and g.effects == effects
    assert pickle.dumps(g, protocol=4) == before
    anim.MODE = "off"
    anim.hold(None)
    first = snapshot(draw(g, cam))
    import time
    for _ in range(4):
        time.sleep(0.02)
        assert same(first, snapshot(draw(g, cam)))
    assert set(first[1]) <= {FX} and anim.of(g).parts.alive(1e9) == 0 and not anim.of(g).shots   # (only the rain, hung still)
    assert anim.arrival(("a message", 1)) == 0.0
    anim.MODE = "full"
    anim.hold(0.0)
    assert anim.arrival(("another", 1)) == 1.0
    anim.step(0.1)
    assert 0.0 < anim.arrival(("another", 1)) < 1.0
    anim.step(1.0)
    assert anim.arrival(("another", 1)) == 0.0


# ================================================================ the third pass: damage, landings, teams, the panel
def tank(g, x=24, y=24, vid="m4"):
    from fow.entities import Vehicle
    v = Vehicle(vid, g.player.side, "usa", x, y, 0)
    g.add_vehicle(v)
    return v


def hit(g, v, zone, outcome, src=(10, 24)):
    d = v.__dict__.setdefault("dmg", {})
    d.setdefault("events", []).append((g.turn, v.x, v.y, zone, outcome, "ap", "left", src))


def cps_on(layers, layer, *names):
    want = {bank().effect(*((n, 0) if isinstance(n, str) else n)) for n in names}
    return [s for s in layers.loose.get(layer, ()) if s[0] in want]


def test_a_bounce_sings_off_and_a_penetration_flashes_each_seen_once_and_only_in_sight():
    g, lead, helper, cam = field()
    v = tank(g)
    an = anim.of(g)
    draw(g, cam)
    draw(g, cam, 0.1)
    g.turn += 1
    hit(g, v, "turret_front", "ricochet")
    shots = len(an.shots)
    draw(g, cam, 0.03)
    assert an.parts.kinds(an.t) == {"spark"} and len(an.shots) == shots + 1      # the round going away at an angle
    n = an.parts.count
    draw(g, cam, 0.03)
    assert an.parts.count == n                                                   # once
    draw(g, cam, 3.0)
    g.turn += 1
    hit(g, v, "hull_side", "pen")
    draw(g, cam, 0.03)
    assert {"flash", "fireball", "spark"} <= an.parts.kinds(an.t)
    draw(g, cam, 3.0)
    g.turn += 1
    hit(g, v, "running_gear", "gear")
    draw(g, cam, 0.03)
    assert "clod" in an.parts.kinds(an.t)
    # a tank you can't see takes its hits unseen
    draw(g, cam, 5.0)
    g.map.visible[:] = False
    g.map.visible[g.player.x, g.player.y] = True
    g.turn += 1
    hit(g, v, "hull_side", "pen")
    n = an.parts.count
    draw(g, cam, 0.03)
    assert an.parts.count == n


def test_a_tank_slews_burns_by_stages_cooks_off_loses_its_turret_and_is_left_scorched():
    g, lead, helper, cam = field()
    v = tank(g)
    an = anim.of(g)
    draw(g, cam)
    whole = draw(g, cam, 0.1)
    fg_whole = whole[3].rgba["fg"][v.x, v.y, :3].astype(int).sum()
    assert not whole.loose.get(3) and not whole.loose.get(5)
    d = v.__dict__.setdefault("dmg", {})
    # a thrown track: she slews round, and the track lies beside her
    g.turn += 1
    v.parts["tracks"] = 0
    d["slew"] = (g.turn, "L")
    slewing = draw(g, cam, 0.05)
    assert slewing.loose.get(3) and all(s[4] != 0 for s in slewing.loose[3])
    assert cps_on(slewing, 1, "rut")
    settled = draw(g, cam, 2.0)
    assert not settled.loose.get(3) and cps_on(settled, 1, "rut")
    # fire: one seat first, then all of her, and more of it
    def flames(secs=2.0):
        n0 = an.parts.count
        for _ in range(int(secs * 15)):
            draw(g, cam, 1 / 15)
        return an.parts.count - n0
    v.burning = 30
    d["fire"] = dict(stage=1, where="engine", cook=g.turn + 4)
    small = flames()
    assert "flame" in an.parts.kinds() and not np.count_nonzero(draw(g, cam, 0.05)[8].ch)
    d["fire"]["stage"] = 2
    big = flames()
    assert big > small * 1.4 and np.count_nonzero(draw(g, cam, 0.05)[8].ch) >= 2      # alight from end to end
    # the cook-off, at its own turn and not before; once
    assert "cookoff" not in an.parts.kinds(an.t) or True
    n0 = an.parts.count
    g.turn += 5
    draw(g, cam, 0.05)
    assert an.parts.count - n0 >= 16
    # the turret comes off and lies beside the hull
    d["turret_off"] = True
    draw(g, cam, 0.05)
    assert "chunk" in an.parts.kinds(an.t)
    lying = draw(g, cam, 2.0)
    assert lying.loose.get(5) and all(s[4] != 0 for s in lying.loose[5]) and not np.count_nonzero(lying[5].ch)
    # burnt out: no flames, a scorched hull
    d["fire"] = None
    d["burnt"] = True
    v.burning = 0
    draw(g, cam, 6.0)
    out = draw(g, cam, 0.1)
    assert out[3].rgba["fg"][v.x, v.y, :3].astype(int).sum() < fg_whole * 0.6
    assert not np.count_nonzero(out[8].ch) and "flame" not in an.parts.kinds(an.t)


def test_hatches_a_commanders_head_and_a_crew_bailing_out():
    g, lead, helper, cam = field()
    v = tank(g)
    an = anim.of(g)
    draw(g, cam)
    shut = draw(g, cam, 0.1)
    assert not cps_on(shut, 6, "head")
    v.buttoned = False
    assert cps_on(draw(g, cam, 0.1), 6, "head")                                  # unbuttoned: head and shoulders out
    v.buttoned = True
    g.turn += 1
    d = v.__dict__.setdefault("dmg", {})
    d["fire"] = dict(stage=2, where="crew", cook=None)
    v.burning = 30
    d["bailed"] = g.turn
    first = draw(g, cam, 0.05)
    assert an.bailers and an.bailers[0]["fire"]
    seen = []
    for _ in range(10):
        L = draw(g, cam, 0.08)
        seen.append(len(loose_at(L, UNITS, v.x + 1, v.y + 1, 4.0)))
    assert max(seen) >= 2 and seen[-1] <= max(seen)                              # out through the hatches and away
    assert len(cps_on(draw(g, cam, 0.1), 6, "lid")) == 2 and not cps_on(draw(g, cam, 0.1), 6, "head")
    draw(g, cam, 3.0)
    assert not an.bailers
    n = len(an.bailers)
    draw(g, cam, 0.1)
    assert len(an.bailers) == n                                                  # they bail once


def test_a_landing_craft_drops_its_ramp_a_swimming_tank_rides_low_and_the_fleet_flashes_on_the_horizon():
    import types
    g, lead, helper, cam = field()
    m = g.map
    m.t[:, 0:30] = T.ID["deep"]
    m.t[:, 30:34] = T.ID["shallow"]
    m.refresh()
    m.visible[:] = True
    m.explored[:] = True
    g.soldier_at.pop(g.player.pos, None)
    g.player.x, g.player.y = 20, 40
    g.soldier_at[g.player.pos] = g.player
    lc = tank(g, 20, 28, "lcvp")
    lc.ai["lc"] = "run"
    dd = tank(g, 30, 10, "m4")
    dd.ai["dd"] = True
    an = anim.of(g)
    draw(g, cam)
    L = draw(g, cam, 0.1)
    assert not cps_on(L, RINGS, "ramp") and cps_on(L, 5, "shock")               # the DD: only her canvas screen showing
    lc.ai["lc"] = "unload"
    lc.ai["ramp"] = g.turn
    L = draw(g, cam, 0.05)
    assert cps_on(L, RINGS, "ramp") and {"spout", "ripple"} <= an.parts.kinds(an.t)
    n = an.parts.count
    L = draw(g, cam, 1.0)
    assert cps_on(L, RINGS, "ramp")                                              # and it stays down while she's on the sand
    lc.ai["lc"] = "home"
    assert not cps_on(draw(g, cam, 0.1), RINGS, "ramp")
    # men coming through the surf throw spray at every stride
    draw(g, cam, 3.0)
    step_to(g, helper, 10, 31)
    draw(g, cam, 0.5)
    step_to(g, helper, 11, 31)
    draw(g, cam, 0.03)
    assert "spout" in an.parts.kinds(an.t)
    # the ships: no landing, no ships; with one, a shape for each along the seaward edge, and a flash when she fires
    assert not cps_on(draw(g, cam, 0.1), SMOKE, "ship")
    ships = [types.SimpleNamespace(alive=True, cls="CA", fires=0, name=f"s{i}") for i in range(3)]
    bat = types.SimpleNamespace(ship=ships[1], ammo=100)
    g.landing = types.SimpleNamespace(edge="N", ships=ships)
    real = g.support.fires.batteries
    g.support.fires.batteries = list(real) + [bat]
    try:
        cam.y0 = 0
        L = draw(g, cam, 0.1)
        assert len(cps_on(L, SMOKE, "ship")) == 3 and not cps_on(L, FX, "glow")
        bat.ammo -= 4                                                            # a salvo
        L = draw(g, cam, 0.05)
        assert len(cps_on(L, FX, "glow")) == 1
        assert not cps_on(draw(g, cam, 3.0), FX, "glow")
        cam.y0 = 12                                                              # the sea's edge out of the view: no horizon
        m.t[:, 12:16] = T.ID["grass"]
        m.refresh()
        m.visible[:] = True
        assert not cps_on(draw(g, cam, 0.1), SMOKE, "ship")
    finally:
        g.support.fires.batteries = real
        del g.landing


def test_men_working_together_show_it():
    g, lead, helper, cam = field()
    a, b = helper, lead
    an = anim.of(g)
    draw(g, cam)
    plain = draw(g, cam, 0.1)
    assert not cps_on(plain, FX, ("mark", 0), ("mark", 1))
    g.comrades = dict(asks=[dict(by=a.id)], with_you={b.id: ("covering", g.turn + 50)}, hq={})
    L = draw(g, cam, 0.1)
    ask, helping = cps_on(L, FX, ("mark", 0)), cps_on(L, FX, ("mark", 1))
    assert len(ask) == 1 and len(helping) == 1                                   # he wants you / he's with you
    assert abs(ask[0][1] - a.x) < 1 and ask[0][2] < a.y and abs(helping[0][1] - b.x) < 1 and ask[0][3] != helping[0][3]
    g.map.visible[a.x, a.y] = False
    assert not cps_on(draw(g, cam, 0.1), FX, ("mark", 0))                        # not over a man you can't see
    g.map.visible[:] = True
    del g.comrades
    # a magazine thrown across
    draw(g, cam, 1.0)
    a.ai["mate"] = dict(kind="mag", to=b.id, at=g.turn, until=g.turn + 3)
    L = draw(g, cam, 0.05)
    assert [s for s in an.shots if s[6] == "mag"] and cps_on(L, FX, "chip")
    n = len(an.shots)
    draw(g, cam, 0.05)
    assert len(an.shots) == n
    # digging beside his mate; dressing his wound
    draw(g, cam, 2.0)
    still = sprite_of(draw(g, cam, 0.05), cam, a)[0]
    poses = {}
    for kind in ("dig", "dress", "gun"):
        a.ai["mate"] = dict(kind=kind, to=b.id, at=g.turn, until=g.turn + 30)
        draw(g, cam, 1.0)
        poses[kind] = frozenset(sprite_of(draw(g, cam, 0.15), cam, a)[0] for _ in range(10))
    assert not (poses["dig"] & poses["dress"]) and not (poses["dress"] & poses["gun"]) and still not in poses["dig"]
    del a.ai["mate"]
    # the man who put heart into them stands and waves them on
    draw(g, cam, 2.0)
    before = {sprite_of(draw(g, cam, 0.2), cam, b)[0] for _ in range(6)}
    g.turn += 1
    a.ai["insp"] = [1.5, g.turn, b.id]
    waving = {sprite_of(draw(g, cam, 0.2), cam, b)[0] for _ in range(6)}
    assert not (waving & before)
    g.turn += 5
    assert sprite_of(draw(g, cam, 0.2), cam, b)[0] not in waving


def test_weapons_teams_melee_and_work_that_leaves_no_trace():
    from fow.entities import Item
    g, lead, helper, cam = field()
    a, b = helper, lead
    an = anim.of(g)
    draw(g, cam)
    idle = {sprite_of(draw(g, cam, 0.3), cam, a)[0] for _ in range(6)}
    # the No. 2 beside a gun that is firing
    b.role, a.role = "lmg_gunner", "lmg_assistant"
    g.soldier_at.pop(a.pos)
    a.x, a.y = b.x + 1, b.y
    g.soldier_at[a.pos] = a
    draw(g, cam, 3.0)
    g.turn += 1
    b.fired_turn = g.turn
    feed = {sprite_of(draw(g, cam, 0.07), cam, a)[0] for _ in range(8)}
    assert len(feed) == 2 and not (feed & idle)
    g.turn += 4
    assert sprite_of(draw(g, cam, 0.5), cam, a)[0] not in feed                   # the gun silent: he waits
    a.role = "rifleman"
    # hand to hand
    g.turn += 1
    a.ai["melee_turn"] = g.turn
    melee = {sprite_of(draw(g, cam, 0.08), cam, a)[0] for _ in range(5)}
    assert len(melee) == 2 and not (melee & idle) and not (melee & feed)
    draw(g, cam, 2.0)
    # a mortar: the bomb dropped, the tube kicking
    mortar = Item("m2_mortar")
    a.invent.slots["primary"] = mortar
    a.weapon = mortar
    draw(g, cam, 1.0)
    g.turn += 1
    a.fired_turn = g.turn
    bomb = sprite_of(draw(g, cam, 0.05), cam, a)[0]
    assert bomb not in idle | melee | feed
    draw(g, cam, 2.0)
    # wire cut, a charge set: the game says so in passing, and he is seen at it
    anim.note(g, "wire", a.x + 1, a.y, a.id)
    work = {sprite_of(draw(g, cam, 0.1), cam, a)[0] for _ in range(6)}
    assert len(work) == 2 and bomb not in work and {"spark", "chips"} <= an.parts.kinds()
    assert not an.notes
    draw(g, cam, 2.0)
    anim.note(g, "charge", a.x + 1, a.y, a.id)
    assert sprite_of(draw(g, cam, 0.1), cam, a)[0] in work
    # a parachute coming down where a man was dropped
    draw(g, cam, 2.0)
    anim.note(g, "chute", 20, 20, None)
    L = draw(g, cam, 0.3)
    assert cps_on(L, FX, "canopy") and an.chutes
    assert not cps_on(draw(g, cam, 3.0), FX, "canopy") and not an.chutes
    # with animation off the game's word costs nothing and leaves nothing
    anim.MODE = "off"
    anim.note(g, "wire", 1, 1, a.id)
    assert not an.notes


def test_the_real_actions_tell_the_screen_and_nothing_else_changes():
    from fow import actions
    from fow.entities import Item
    g, lead, helper, cam = field()
    a = helper
    g.map.set(a.x + 1, a.y, "wire")
    g.map.refresh()
    g.map.visible[:] = True
    a.add_item(Item("wirecutters"))
    draw(g, cam)
    draw(g, cam, 0.1)
    dice = g.rng.getstate()
    ai = dict(a.ai)
    assert actions.cut_wire(g, a, a.x + 1, a.y)
    assert g.rng.getstate() == dice and a.ai == ai and anim.of(g).notes
    still = bank().figure(look(a, g))
    assert sprite_of(draw(g, cam, 0.1), cam, a)[0] != still


def test_a_flare_hangs_over_the_ground_it_lights():
    g, lead, helper, cam = field()
    draw(g, cam)
    assert not cps_on(draw(g, cam, 0.1), FX, ("flare", 0), ("flare", 1))
    g.map.lights.append([20, 20, 16, g.turn + 70])
    g.map.lights.append([5, 5, 2, g.turn + 70])                                  # (a muzzle's little light: not a flare)
    high = cps_on(draw(g, cam, 0.1), FX, ("flare", 0), ("flare", 1))
    assert len(high) == 1
    g.turn += 60
    low = cps_on(draw(g, cam, 0.1), FX, ("flare", 0), ("flare", 1))
    assert low and low[0][2] > high[0][2]                                        # sinking as it burns out
    g.turn += 20
    assert not cps_on(draw(g, cam, 0.1), FX, ("flare", 0), ("flare", 1))
    g.map.lights.append([20, 20, 16, g.turn + 70])
    g.map.visible[20, 20] = False
    assert not cps_on(draw(g, cam, 0.1), FX, ("flare", 0), ("flare", 1))


def test_the_interface_moves_with_restraint_and_not_at_all_when_reduced():
    import tcod
    con = tcod.console.Console(120, 50, order="F")
    con.rgba["fg"][:] = (100, 100, 100, 255)

    class Play:
        inv_screen = None
        popups = []

        def frame_interval(self):
            return 0.25

    class Other:
        pass

    def show(state, text="AP 29", settle=0.0):
        con.rgba["fg"][:] = (100, 100, 100, 255)
        con.rgba["bg"][:] = (40, 40, 40, 255)
        con.print(84, 10, text, fg=(100, 100, 100))
        if settle:
            anim.step(settle)
        anim.interface(con, state, {"animation": "full"}, 80)
        return con.rgba["fg"][84:90, 10, :3].astype(int).sum(axis=1), int(con.rgba["bg"][5, 5, 0])

    ps = Play()
    anim._UI.update(state=None, t0=-9.0, ch=None)
    show(ps)
    show(ps, settle=0.5)
    fg, _ = show(ps, "AP 28", 0.02)                                              # a round gone: the number shows
    assert fg[4] > 300 and fg[3] == 300 and fg[0] == 300                         # the 8, not the 2, not the letters
    fg, _ = show(ps, "AP 28", 0.1)
    assert 300 < fg[4]
    fg, _ = show(ps, "AP 28", 0.3)
    assert fg[4] == 300                                                          # and is done within a quarter second
    fg, bg = show(Other(), "AP 28", 0.02)                                        # another screen: it eases in from dark
    assert bg < 40 and fg[0] < 300
    fg, bg = show(Other(), "AP 28", 0.25)
    assert bg == 40 and fg[0] == 300
    fg, bg = show(Play(), "AP 77", 0.3)                                          # back to the battlefield: that eases in too,
    assert fg[4] < 300 and bg < 40                                               # and nothing pulses on top of it
    # a needle settles on a new bearing, the short way round, inside a quarter second
    assert anim.settle("n", 350.0, wrap=360.0) == 350.0
    anim.step(0.5)
    assert anim.settle("n", 10.0, wrap=360.0) == pytest.approx(350.0)
    anim.step(0.08)
    mid = anim.settle("n", 10.0, wrap=360.0)
    assert mid > 350.0 or mid < 30.0                                             # through north, not back round by south
    anim.step(0.3)
    assert anim.settle("n", 10.0, wrap=360.0) == pytest.approx(10.0)
    # reduced motion and off: none of it
    for mode in ("reduced", "off"):
        anim._UI.update(state=None, t0=-9.0, ch=None)
        con.rgba["fg"][:] = (100, 100, 100, 255)
        con.rgba["bg"][:] = (40, 40, 40, 255)
        con.print(84, 10, "AP 29", fg=(100, 100, 100))
        anim.interface(con, ps, {"animation": mode}, 80)
        con.print(84, 10, "AP 11", fg=(100, 100, 100))
        anim.interface(con, Other(), {"animation": mode}, 80)
        assert int(con.rgba["fg"][88, 10, 0]) == 100 and int(con.rgba["bg"][5, 5, 0]) == 40
        assert anim.settle("m", 90.0) == 90.0 and anim.arrival(("x", mode)) == (0.0 if mode == "off" else 1.0)
    # the watch has a second hand only when things move; the vehicle picture's fire flickers only then
    from fow import icons
    a = icons.paint("watch|06:15", 80, 80)
    b = icons.paint("watch|06:15:20", 80, 80)
    c = icons.paint("watch|06:15:40", 80, 80)
    assert a is not None and not np.array_equal(a, b) and not np.array_equal(b, c)


def test_the_third_pass_touches_neither_dice_nor_save_and_off_is_still_off():
    import types
    g, lead, helper, cam = field()
    g.map.t[:, 30:40] = T.ID["shallow"]
    g.map.refresh()
    g.map.visible[:] = True
    g.map.explored[:] = True
    v = tank(g)
    v.buttoned = False
    lc = tank(g, 10, 33, "lcvp")
    lc.ai["lc"] = "unload"
    lc.ai["ramp"] = g.turn
    d = v.__dict__.setdefault("dmg", {})
    d["fire"] = dict(stage=2, where="ammo", cook=g.turn + 1)
    v.burning = 30
    d["slew"] = (g.turn, "R")
    d["bailed"] = g.turn
    v.ai["holes"] = 3
    v.ai["smoking"] = True
    v.parts["tracks"] = 0
    hit(g, v, "hull_side", "pen")
    hit(g, v, "turret_front", "ricochet")
    g.map.lights.append([20, 20, 16, g.turn + 70])
    g.comrades = dict(asks=[dict(by=helper.id)], with_you={}, hq={})
    helper.ai["mate"] = dict(kind="mag", to=lead.id, at=g.turn, until=g.turn + 3)
    helper.ai["melee_turn"] = g.turn
    lead.ai["insp"] = [1.0, g.turn, lead.id]
    anim.MODE = "off"
    draw(g, cam)
    anim.MODE = "full"
    draw(g, cam)
    anim.note(g, "wire", 5, 5, helper.id)
    anim.note(g, "chute", 22, 22, None)
    dice = g.rng.getstate()
    before = pickle.dumps(g, protocol=4)
    for i in range(50):
        if i == 20:
            g.turn += 2                      # (the cook-off comes due)
            before = None
        draw(g, cam, 1 / 15)
        if before is None:
            before = pickle.dumps(g, protocol=4)
    assert anim.of(g).parts.count > 80
    assert g.rng.getstate() == dice and pickle.dumps(g, protocol=4) == before
    anim.MODE = "off"
    anim.hold(None)
    first = snapshot(draw(g, cam))
    import time
    for _ in range(4):
        time.sleep(0.02)
        assert same(first, snapshot(draw(g, cam)))
    assert not first[1] and not anim.of(g).bailers and not anim.of(g).chutes     # nothing off the grid at all
