"""The ground is one country, the front is a line on it, and an order is the plan that was shown."""
import numpy as np
import pytest

from fow import maneuver, terrain
from fow.game import Game
from fow.mapgen import Gen


def _world(climate, kinds, cw=180, ch=120, seed=77, river=None):
    def source(cx, cy):
        d = dict(biome=kinds[terrain.ihash(seed, cx, cy, 1) % len(kinds)], seed=terrain.ihash(seed, cx, cy, 2),
                 climate=climate)
        if river is not None and cx == river:
            d["river"] = "v"
        return d
    return terrain.World(cw, ch, seed, source)


def _piece(wd, x0, y0, w, h, climate):
    g = Gen(dict(world=wd, origin=(x0, y0), w=w, h=h, seed=1, climate=climate, biome="farmland"))
    g.ground()
    g._features()
    return g.m.t.copy()


@pytest.mark.parametrize("climate,kinds", [
    ("summer", ("farmland", "bocage", "forest", "village", "marsh", "hills")),
    ("winter", ("steppe", "forest", "farmland", "village")),
    ("tropical", ("jungle", "hills", "village")),
    ("desert", ("desert", "hills", "mountain")),
])
def test_the_ground_is_the_same_however_it_is_cut_up(climate, kinds):
    # fields, woods, roads, a river and the villages that lie across the cuts: tile for tile
    wd = _world(climate, kinds, river=1)
    whole = _piece(wd, -40, -30, 440, 300, climate)
    for cw, ch in ((180, 120), (97, 131)):
        parts = np.zeros_like(whole)
        for x in range(0, 440, cw):
            for y in range(0, 300, ch):
                w, h = min(cw, 440 - x), min(ch, 300 - y)
                parts[x:x + w, y:y + h] = _piece(wd, -40 + x, -30 + y, w, h, climate)
        assert (parts == whole).all()


def test_no_house_lies_across_the_edge_of_the_piece_it_is_kept_in():
    wd = _world("summer", ("village", "farmland", "bocage"))
    for cx in range(3):
        for cy in range(2):
            g = Gen(dict(world=wd, origin=(cx * 180, cy * 120), w=180, h=120, seed=3, climate="summer", biome="village"))
            m = g.run()
            assert m.buildings, "a village country with no houses"
            for x, y, bw, bh, _style in m.buildings:
                assert 1 <= x and 1 <= y and x + bw < m.w - 1 and y + bh < m.h - 1


def test_the_front_is_a_line_and_both_sides_know_which_way_the_enemy_lies():
    g = Game("bocage44", "usa", seed=3, setup={"battlefield": "standard"})
    fr, wd, st = g.front(), g.world(), g.strategic
    held = [c for c in st.sectors() if c.playable and c.control]
    a = next(c for c in held if any(n.playable and n.control and n.control != c.control for n in st.neighbors(c)))
    b = next(n for n in st.neighbors(a) if n.playable and n.control and n.control != a.control)
    ax, ay = a.x * wd.cw + wd.cw // 2, a.y * wd.ch + wd.ch // 2
    bx, by = b.x * wd.cw + wd.cw // 2, b.y * wd.ch + wd.ch // 2
    xs, ys = np.linspace(ax, bx, 60), np.linspace(ay, by, 60)
    d = fr.depth(xs, ys)
    assert (d[0] > 0) != (d[-1] > 0)                               # two sides, one either end
    assert np.count_nonzero(np.diff(np.sign(d))) == 1              # and one line between them
    side, depth, (ux, uy) = fr.at(ax, ay)
    assert side == a.control and depth > 0
    assert ux * (bx - ax) + uy * (by - ay) > 0                     # the enemy lies toward the other cell


def test_a_flank_goes_round_by_the_hand_it_was_shown_on():
    g = Game("bocage44", "usa", role="squad_leader", seed=5, setup={"battlefield": "standard"})
    for _ in range(12):
        g.player.moves = 0
        g.world_turn()
    sq = g.player.squad
    ax, ay = sq.anchor()
    shown = 0
    for dx, dy in ((26, 0), (-26, 0), (0, 26), (0, -26), (20, 20), (-20, -20)):
        tx, ty = ax + dx, ay + dy
        if not g.map.in_bounds(tx, ty):
            continue
        for side in (-1, 1):
            p = maneuver.flank(g, sq, (tx, ty), side)
            if p is None or p["side"] != side:
                continue                                           # (no way round by that hand on this ground)
            shown += 1
            ex, ey = p["end"]
            # which hand of a man looking from where the section stands at the target the position is on
            hand = (ex - tx) * (ay - ty) - (ey - ty) * (ax - tx)
            assert hand * side > 0
            assert set(p["go"]).isdisjoint(p["base"]) and p["go"]
            bound = maneuver.bind(g, sq, (tx, ty), side)
            assert bound["side"] == side and sq.rep["flank"]["side"] == side
            assert all(maneuver.goes_round(sq, a) == (a.id in p["go"]) for a in sq.active_members())
    assert shown, "nowhere on this ground could be flanked from either hand"


def test_the_situation_map_shows_only_what_the_map_has_been_told():
    from fow import sitmap
    g = Game("kursk43", "ussr", seed=2, setup={"battlefield": "standard"})
    px, py = sitmap.player_world(g)
    here = (g.sector.x, g.sector.y)

    def knows(cx, cy):
        return max(abs(cx - here[0]), abs(cy - here[1])) <= 2
    sh = sitmap.sheet(g, px - 1200, py - 800, 2400, 120, 80, knows, True, selected=here)
    off = ~sh.known
    assert off.any() and sh.known.any()
    assert (sh.img[off] == np.array(sitmap.TABLE, np.uint8)).all()      # off the sheet: bare table, no war
    assert any(it[0] == "you" for it in sh.items)
    for it in sh.items:
        if it[0] == "unit":                                        # every counter is of a unit the sheet covers
            assert knows(*it[8])


def test_a_campaign_from_the_old_map_is_refused_plainly_and_left_as_it_was(tmp_path, monkeypatch):
    import os
    import fow.game as G
    from fow.game import RetiredSave, WORLD_SAVE
    g = Game("bocage44", "usa", seed=2, setup={"battlefield": "standard"})
    path = str(tmp_path / "war.pkl")
    g.save(path)
    assert Game.load(path).save_version >= WORLD_SAVE              # this war loads
    old = str(tmp_path / "old.pkl")
    monkeypatch.setattr(G, "SAVE_VERSION", WORLD_SAVE - 1)         # (as the game stamped it before the redraw)
    g.save(old)
    size = os.path.getsize(old)
    with pytest.raises(RetiredSave) as e:
        Game.load(old)
    assert "new campaign" in str(e.value)
    assert os.path.getsize(old) == size                            # refused, not rewritten or removed


def test_a_place_taken_beyond_the_line_pulls_the_line_out_to_it_and_nowhere_else():
    from fow.spawn import map_origin
    g = Game("bocage44", "usa", seed=3, setup={"battlefield": "standard"})
    ox, oy = map_origin(g)
    side = g.player.side
    sign = 1 if side == "allies" else -1

    def own_depth(fr, x, y):
        return sign * float(fr.depth(np.array([float(x + ox)]), np.array([float(y + oy)]))[0])
    fr = g.front()
    beyond = [o for o in g.map.objectives if -100 < own_depth(fr, o.x, o.y) < 0]
    if not beyond:
        pytest.skip("no objective lies just beyond the line on this ground")
    o = beyond[0]
    o.owner = side
    g.on_objective_taken(g.map.objectives.index(o), side, "axis" if side == "allies" else "allies")
    after = g.front()
    assert own_depth(after, o.x, o.y) > 0                          # the place is behind our line now
    far = (o.x + 400, o.y + 400)
    assert own_depth(after, *far) == pytest.approx(own_depth(fr, *far))   # and the line far off has not moved
