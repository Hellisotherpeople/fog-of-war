"""Briefing locations must never move or multiply persistent installations."""
from copy import deepcopy
import hashlib
import pickle
import zlib

from types import SimpleNamespace

from scene import Game, post
from test_streaming import reframe, world
from fow import mission_evidence, streaming
from fow.constants import other_side
from fow.gamemap import GameMap


def sites(m):
    return [(r['kind'], r['x'], r['y'], r.get('rect'), r.get('destroyed'))
            for r in m.gen_positions]


def test_mission_target_never_mutates_its_canonical_site():
    g = Game('tunisia43', 'usa', 'rifleman', seed=73,
             setup={'battlefield': 'standard', 'reality_radius': 120})
    m, p = g.map, g.player
    # (a post of the test's own beside whatever the generator built: the briefing keeps this very dict)
    rec = post(g, 'depot', min(m.w-8, p.x+6), p.y, side=other_side(p.side))
    key = (g.sector.x, g.sector.y)
    target = mission_evidence.world_pos(g, SimpleNamespace(x=rec['x'], y=rec['y'], pos=(rec['x'], rec['y'])))
    expected = deepcopy(sites(m))
    # Agent theft/sabotage and commando raids both originally retain this same dict.
    g.mission = dict(kind='agent', task='sabotage', rec=rec)
    st = streaming.ensure(g)
    for dx in (0, 24, 24, -24, -24, 24, -24):
        if dx:
            reframe(g, st, dx=dx)
        brief = g.mission['rec']
        assert st.world_pos(brief['x'], brief['y']) == target
        assert sites(st.preload(g, key)) == expected
        st.checkpoint(g)
        assert sites(st.preload(g, key)) == expected


def test_load_repairs_displaced_copies_without_changing_target_or_valid_sites(tmp_path):
    g, ps, st = world()
    key = (g.sector.x, g.sector.y)
    cm = st.preload(g, key)
    if not cm.gen_positions:                 # (generation built nothing in this sector: a site of the test's own)
        cm.gen_positions.append(dict(kind='depot', side=g.player.side, x=5, y=5, rect=(3, 3, 5, 5)))
        st.refresh(g, force=True)
    rec = cm.gen_positions[0]
    expected = deepcopy(sites(cm))
    live_expected = deepcopy(sites(g.map))
    bad = deepcopy(rec)
    streaming.records(bad, 10**4, 10**4)     # (far outside the ground it belongs to)
    # Simulate an old mission's alias and thousands of its displaced exports.
    cm.gen_positions.extend(deepcopy(bad) for _ in range(2048))
    cm.gen_positions.append(bad)
    g.mission = dict(kind='agent', task='sabotage', rec=bad)
    target = deepcopy(bad)
    shifted = deepcopy(bad)
    streaming.records(shifted, *st.local(*key, 0, 0))
    shifted['_world_sector'] = key
    g.map.gen_positions.extend(deepcopy(shifted) for _ in range(2048))
    path = str(tmp_path / 'legacy.pkl')
    g.save(path)
    digest = hashlib.sha256((tmp_path / 'legacy.pkl').read_bytes()).digest()
    loaded = Game.load(path)
    land = loaded.landscape
    assert sites(land.maps[key]) == expected
    assert sites(loaded.map) == live_expected
    assert loaded.mission['rec'] == target
    assert hashlib.sha256((tmp_path / 'legacy.pkl').read_bytes()).digest() == digest
    # The repair is idempotent, and later exports don't repopulate the duplicates.
    land.repair_records(loaded)
    land.checkpoint(loaded)
    assert sites(land.maps[key]) == expected
    loaded.save(str(tmp_path / 'repaired.pkl'))
    again = Game.load(str(tmp_path / 'repaired.pkl'))
    assert sites(again.map) == live_expected
    assert sites(again.landscape.maps[key]) == expected
    assert again.mission['rec'] == target


def test_compressed_legacy_cells_are_repaired_when_preloaded():
    m = GameMap(30, 20)
    # Rectangles may cross cell boundaries; their anchor is the ownership key.
    intact = dict(kind='aid', x=2, y=3, rect=(-2, -1, 8, 8))
    destroyed = dict(kind='hq', x=20, y=15, destroyed=True)
    m.gen_positions = [intact, destroyed, dict(kind='hq', x=32, y=3)]
    st = streaming.Landscape.__new__(streaming.Landscape)
    st.maps = {(0, 0): zlib.compress(pickle.dumps(m))}
    loaded = st.preload(None, (0, 0))
    assert loaded.gen_positions == [intact, destroyed]
    assert st.preload(None, (0, 0)) is loaded
