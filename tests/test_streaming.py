"""The moving tactical frame preserves world state, paths and destinations."""
import pickle
import random
import zlib
from collections import Counter
from unittest.mock import patch
import numpy as np
import pytest
import tcod

from scene import Game, enemy, field, man, play, section
from fow import tiles, service, senses, streaming
from fow.body import Wound
from fow.entities import Item
from fow.gamemap import Objective
from fow.constants import SCREEN_W, SCREEN_H

_BUILT = {}


def generated(theatre='bocage44', nation='usa', role='rifleman', seed=42, **setup):
    """A generated battle on the moving frame, with you a rifleman on foot in it unless told otherwise.

    Generating one is most of a second and most of these tests want the same battle, so each is made
    once and every caller is handed his own copy of it, as a save loaded.  Nothing here says what the
    battle holds: a test searches the world it is given, and places what it needs that may not be there.
    """
    setup = dict(dict(battlefield='standard', reality_radius=120), **setup)
    key = (theatre, nation, role, seed, tuple(sorted(setup.items())))
    if key not in _BUILT:
        g = Game(theatre, nation, role, seed=seed, setup=setup)
        assert streaming.ensure(g) is not None
        _BUILT[key] = zlib.compress(pickle.dumps(g, pickle.HIGHEST_PROTOCOL), 1)    # (forty megabytes, kept as five)
    g = pickle.loads(zlib.decompress(_BUILT[key]))
    g._reset_counters()                          # (as a load does: nothing made from here on shares an id)
    return g


def world(seed=42, radius=120, theatre='bocage44', **kw):
    """That battle, its interface and its landscape."""
    kw.setdefault('nation', 'ussr' if theatre == 'stalingrad42' else 'usa')
    g = generated(theatre, seed=seed, reality_radius=radius, **kw)
    return g, play(g), g.landscape


def reframe(g, st, dx=30, dy=0):
    g.remove_from_map(g.player)
    g.player.x += dx
    g.player.y += dy
    return st.refresh(g,force=True)


def comrade(g, r=8, **kw):
    """A man of yours on open ground close by: put there, so no test has to hope for one."""
    from fow.spawn import free_tile_near
    return man(g, *free_tile_near(g, g.player.x, g.player.y, r), **kw)


def open_ground(g, x, y, r):
    """Grass with nobody on it for `r` tiles round (x, y): what a test is about to walk or drive over."""
    g.map.fill(x-r, y-r, x+r+1, y+r+1, 'grass')
    g.map.refresh()
    for a in [a for a in g.actors if a.vehicle is None and a is not g.player and max(abs(a.x-x), abs(a.y-y)) <= r]:
        g.remove_actor(a)
    mine = g.player.vehicle
    for v in [v for v in g.vehicles if v is not mine and max(abs(v.x-x), abs(v.y-y)) <= r+8]:
        g.lift_vehicle(v)
        g.vehicles.remove(v)


def last_tile_east(g, st):
    """The last tile of your sector due east of you, asked of the landscape a tile at a time
    (nothing here knows how big a sector is, or where its edges lie)."""
    x, y = g.player.pos
    while st.sector_at(g, x+1, y) is g.sector:
        x += 1
    return x, y


def sector_east(g, st, beyond=5):
    """The key of a playable sector well off the frame to the east, as the war map has it."""
    for d in range(beyond, beyond+8):
        key = (g.sector.x+d, g.sector.y)
        if key not in st.tactical_keys and g.strategic.at(*key, create=True).playable:
            return key
    raise AssertionError('no playable sector off the frame to the east')


def ours(g, key, *posts):
    """That sector held by your side with those posts on the war map's list, and your own map sheet saying
    so (a post in ground your map shows as the enemy's is no destination, whatever the war map knows)."""
    from fow import intelligence
    sec = g.strategic.at(*key, create=True)
    sec.control = g.player.side
    sec.installations.extend([kind, g.player.side, True] for kind in posts)
    # (written on the sheet outright: a report merged in loses to one already there from the same minute)
    g.player.ai.setdefault('map_reports', {})[tuple(key)] = intelligence._snapshot(
        g.strategic, sec, g.player.side, g.turn)
    return sec


def test_radio_hunt_survives_a_detachment_leaving_the_detailed_circle():
    from types import SimpleNamespace as NS
    from fow import agents
    man = NS(active=False, body=NS(dead=False, unconscious=0), state='ok', _stream_dormant=True)
    van = NS(dead=False, x=9000, y=-7000, _stream_dormant=True)
    squad = NS(id=17, members=[man], vehicles=[van])
    hunt = {'squad':17, 'pos':(50,50), 'turn':10}
    def local_visibility(*args):
        pytest.fail('Dormant world coordinates must not be used as local visibility coordinates')
    g = NS(agent={'hunt':hunt, 'df':1100}, turn=20, squads=[],
           landscape=NS(squads={17:squad}), can_see=local_visibility)
    agents._hunt_tick(g)
    assert g.agent['hunt'] is hunt and g.agent['df'] == 1100
    man.body.dead = True
    agents._hunt_tick(g)
    assert g.agent['hunt'] is None and g.agent['df'] == 0


@pytest.mark.parametrize('pos,dormant,visible', [
    ((10, 10), False, True), ((10, 10), True, False),
    ((30, 10), False, False), ((-1, 10), False, False),
    ((10, 20), False, False), ((10, -1), False, False),
])
def test_player_visibility_uses_only_actors_in_the_current_frame(pos, dormant, visible):
    from types import SimpleNamespace as NS
    from fow.gamemap import GameMap
    m = GameMap(30, 20)
    m.visible[:] = True
    p = NS(side='allies')
    a = NS(side=p.side, x=pos[0], y=pos[1], vehicle=None, _stream_dormant=dormant)
    assert senses.player_can_see_actor(NS(player=p, map=m), a) is visible


def test_reframe_preserves_people_wounds_ammo_terrain_orders_and_ordnance():
    g,ps,st = world()
    p = g.player
    a = comrade(g)
    original = st.world_pos(*a.pos)
    a.body.wounds.append(Wound('l_arm',1.,'gunshot'))
    a.ai['dig_at'] = a.pos
    a.known[123] = (*a.pos,g.turn,None)
    ammo = a.weapon.loaded
    px,py = p.pos
    marked = st.world_pos(px,py)
    g.map.set(px,py,'crater',refresh=True)
    marker = Item('bandage')
    g.map.add_item(px,py,marker)
    g.pending_explosions = [[px,py,50,2,0,5]]
    g.schedule_shell(px,py,5,50,2,0,0,p,'test shell')
    g.effects.append(dict(kind='tracer',x0=px,y0=py,x1=px+1,y1=py+1,t=g.turn))
    sq = a.squad
    sq.order.target = a.pos
    g.map.weather_ground = dict(wet=.8,snow=0.,changed={(px,py):(tiles.ID['grass'],tiles.ID['crater'])})
    reframe(g,st)
    assert st.world_pos(*a.pos) == original and st.actors[a.id] is a
    assert a.body.bleed_rate() == 1 and a.weapon.loaded == ammo
    assert st.world_pos(*a.ai['dig_at']) == original
    assert st.world_pos(*a.known[123][:2]) == original
    assert st.world_pos(*sq.order.target) == original
    local = marked[0]-st.origin[0], marked[1]-st.origin[1]
    assert g.map.tile(*local).key == 'crater' and marker in g.map.items[local]
    assert st.world_pos(*g.pending_explosions[0][:2]) == marked
    assert st.world_pos(g.shells[0]['x'],g.shells[0]['y']) == marked
    assert st.world_pos(g.effects[-1]['x0'],g.effects[-1]['y0']) == marked
    assert local in g.map.weather_ground['changed']
    with patch('fow.game.explode') as blast:
        for _ in range(6):
            g.turn += 1
            g._tick_shells()
        assert blast.call_count == 1 and blast.call_args.args[1:3] == local


def test_live_area_is_radial_and_negative_world_coordinates_are_unbounded():
    g,ps,st = world()
    p = g.player
    # A chunk boundary cannot contain the active actors; nearby men share one frame.
    assert len(g.actors) > 1
    assert all(np.hypot(a.x-p.x, a.y-p.y) <= st.radius
               for a in g.actors if a.vehicle is None and a.ai.get('carried_by') is None)
    start = g.sector
    far = (-1000, -700)                          # (west and north of anything the war map began with)
    reframe(g, st, far[0]-st.origin[0]-p.x, far[1]-st.origin[1]-p.y)
    assert st.world_pos(*p.pos) == far
    assert g.sector is st.sector_at(g, *p.pos) and g.sector.x < 0 and g.sector.y < 0
    assert (g.sector.x, g.sector.y) in st.tactical_keys and (start.x, start.y) not in st.tactical_keys
    assert len(st.tactical_keys) < len(st.maps)
    assert isinstance(st.maps[(start.x, start.y)], bytes)        # the ground left behind is put away, not lost


def plant(g, st, x, y, name='Point 213'):
    """An objective of the test's own at that tile of the frame, kept by the ground it stands on as a
    generated one is (so it is still there when the window has moved)."""
    ob = Objective(name, x, y)
    ob._world_pos = st.world_pos(x, y)
    home = st.sector_at(g, x, y)
    st.preload(g, (home.x, home.y)).objectives.append(ob)
    g.map.objectives.append(ob)
    return ob


def an_objective(g, st):
    """The objective nearest you on the frame; one of your own where generation put none in reach."""
    if not g.map.objectives:
        plant(g, st, *g.player.pos)
    return min(g.map.objectives, key=lambda ob: abs(ob.x-g.player.x)+abs(ob.y-g.player.y))


def test_reframe_does_not_resurrect_replaced_objective_orders_or_move_impact_history():
    from fow.ai import Order, order_target
    g, ps, st = world()
    sq = g.player.squad
    ob = an_objective(g, st)
    sq.order = Order('attack', obj=g.map.objectives.index(ob))
    g.impacts = [(*g.player.pos, g.turn)]
    impact_world = st.world_pos(*g.player.pos)
    reframe(g, st, dx=1)
    assert sq.order.obj is not None and g.map.objectives[sq.order.obj] is ob
    target = (g.player.x+4, g.player.y+5)
    target_world = st.world_pos(*target)
    sq.order = Order('move', target=target, src='player')
    reframe(g, st, dx=1)
    assert sq.order.obj is None and sq.order.world_objective is None
    assert st.world_pos(*order_target(g, sq)) == target_world
    assert st.world_pos(*g.impacts[0][:2]) == impact_world
    assert g.impacts[0][2] == g.turn
    # The association is stored with the order and survives normal save/load.
    sq.order = Order('defend', obj=g.map.objectives.index(ob))
    reframe(g, st, dx=1)
    from copy import deepcopy
    # A dormant order can retain the pre-compression instance of this objective.
    sq.order.world_objective = deepcopy(ob)
    sq.order.obj = None
    reframe(g, st, dx=1)
    assert sq.order.world_objective is g.map.objectives[sq.order.obj]
    loaded = pickle.loads(pickle.dumps(g))
    assert loaded.player.squad.order.world_objective is loaded.map.objectives[loaded.player.squad.order.obj]


def test_crossing_is_ordinary_movement_with_time_and_same_player_squad():
    from fow import actions
    g,ps,st = world()
    p,sec = g.player,g.sector
    x,y = last_tile_east(g,st)
    reframe(g,st,x-p.x,y-p.y)
    assert g.sector is sec
    here = st.world_pos(*p.pos)
    sq,clock = p.squad,g.clock
    open_ground(g,p.x,p.y,4)
    with patch.object(g,'travel',side_effect=AssertionError('sector teleport')):
        cost = actions.move(g,p,1,0)
        assert cost and cost > 0
        ps.act(cost)
    assert g.sector is g.strategic.at(sec.x+1,sec.y)
    assert st.world_pos(*p.pos) == (here[0]+1,here[1])
    assert p.squad is sq and g.clock > clock


def test_preloaded_post_is_fixed_when_reached_and_loss_is_explicit():
    g,ps,st = world()
    key = sector_east(g,st,4)
    sec = ours(g,key,'motor_pool')
    m = st.preload(g,key)
    # (what the war map lists for a sector, its ground is built with: that is generation's own promise)
    rec = next(r for r in m.gen_positions if r['kind']=='motor_pool' and r['side']==g.player.side)
    dest = service.post_destination(g,sec,rec)
    assert dest['point'] is not None and dest['world']
    ticket = dict(destination=dest)
    target = dest['world']
    reframe(g,st,target[0]-st.origin[0]-g.player.x,target[1]-st.origin[1]-g.player.y)
    assert service.assigned_destination(g,ticket,('motor_pool',)) is dest
    assert st.world_pos(*dest['point']) == target
    live = next(r for r in g.map.gen_positions if st.world_pos(r['x'],r['y']) == target)
    live['destroyed'] = True
    assert service.assigned_destination(g,ticket,('motor_pool',)) is None
    assert ticket['destination'] is dest and ticket['destination_lost']


def section_off_the_frame(g, st, key):
    """A section standing in that far sector whose order names an objective of its ground.  Generation
    usually gives one; failing that, the first section it put there is ordered onto an objective set
    down where its leader stands."""
    from fow.ai import Order
    cm = st.preload(g, key)
    there = [sq for sq in st.squads.values() if st.squad_key(sq) == key and sq.members]
    sq = next((sq for sq in there if sq.order.world_objective is not None), None)
    if sq is None:
        sq = there[0]
        ob = Objective('Point 213', 0, 0)
        ob._world_pos = sq.members[0].pos        # (a man off the frame is kept in world coordinates)
        cm.objectives.append(ob)
        sq.order = Order('attack')
        sq.order.world_objective = ob
    return sq


@pytest.mark.parametrize('role', ['army_group_commander', 'tank_crew'])
def test_arrival_preserves_preloaded_objectives_after_compression_and_save(tmp_path, role):
    setup = dict(vehicle='m4') if role == 'tank_crew' else {}
    g = generated(role=role, seed=5, **setup)
    st = g.landscape
    key = sector_east(g, st, 7)
    sector = g.strategic.at(*key)
    if role == 'tank_crew':
        ours(g, key, 'motor_pool')
    cm = st.preload(g, key)
    if role == 'tank_crew':
        workshop = next(r for r in cm.gen_positions if r['kind'] == 'motor_pool'
                        and r['side'] == g.player.side)
        g.player.vehicle.hp -= 10
        service.tick(g)
        ticket = g.player.ai['service_order']
        ticket['destination'] = service.post_destination(g, sector, workshop)
        workshop_world = ticket['destination']['world']
        assert service.entry(g)['point'] is not None
    sq = section_off_the_frame(g, st, key)
    target = sq.order.world_objective._world_pos
    sid = sq.id
    st.refresh(g, force=True)
    assert isinstance(st.maps[key], bytes)
    path = str(tmp_path / 'arrival.pkl')
    g.save(path)
    g = Game.load(path)
    st, p = g.landscape, g.player
    sq = st.squads[sid]
    cm = st.preload(g, key)
    assert sq.order.world_objective not in cm.objectives
    wx, wy = next(a.pos for a in sq.members if a.alive)
    g.remove_from_map(p)
    p.x, p.y = wx - st.origin[0], wy - st.origin[1]
    if p.vehicle is not None:
        v = p.vehicle
        g.lift_vehicle(v)
        v.x, v.y = p.pos
        for a in list(v.crew_actors) + list(v.passengers):
            a.x, a.y = p.pos
    st.refresh(g, force=True)
    assert sq in g.squads and sq.order.obj is not None
    assert sq.order.world_objective is g.map.objectives[sq.order.obj]
    assert st.world_pos(*sq.order.world_objective.pos) == target
    assert all(g.map.in_bounds(*a.pos) for a in g.actors)
    assert all(a.pos == pos for pos, a in g.soldier_at.items())
    if role == 'tank_crew':
        assert g.player.ai['service_order']['destination']['world'] == workshop_world
        assert st.world_pos(*service.entry(g)['point'][:2]) == workshop_world
    ps = play(g)
    for _ in range(3):
        g.world_turn()
    assert all(not senses.player_can_see_actor(g, a) for a in p.squad.members
               if a.__dict__.get('_stream_dormant'))
    ps.render(tcod.console.Console(SCREEN_W, SCREEN_H, order='F'))


def test_removed_actor_stays_removed_and_save_restores_identity(tmp_path):
    g,ps,st = world()
    a = comrade(g)
    aid = a.id
    reframe(g,st,1)                              # (the landscape has him on its roll now)
    assert st.actors[aid] is a
    g.remove_actor(a)
    reframe(g,st)
    assert aid not in st.actors and a not in g.actors
    path = str(tmp_path/'world.sav')
    g.save(path)
    loaded = Game.load(path)
    assert loaded.landscape.frame is loaded.map
    assert loaded.landscape.actors[loaded.player.id] is loaded.player
    loaded.world_turn()


def test_buildings_and_rendering_survive_multiple_frames():
    g,ps,st = world(theatre='stalingrad42')
    console = tcod.console.Console(SCREEN_W,SCREEN_H,order='F')
    stairs = tiles.ID['stairs']
    seen = 0
    for _ in range(3):
        if not (g.map.t == stairs).any():        # (no staircase on this frame: one in the first house on it)
            x,y,w,h = next(b for b in g.map.buildings if g.map.in_bounds(b[0]+b[2]//2,b[1]+b[3]//2))
            g.map.set(x+w//2,y+h//2,'stairs',refresh=True)
        for x,y in np.argwhere(g.map.t == stairs):
            assert g.map.building_at(int(x),int(y)) is not None
            seen += 1
        ps.render(console)
        reframe(g,st,24,5)
        g.player_fov()
        for _ in range(5):
            g.world_turn()
    assert seen >= 3


def test_coarse_simulation_does_not_attrit_the_live_copy():
    g,ps,st = world()
    units = st.sector_units(g)
    for key,counts in units.items():
        if key in g.strategic.materialized:
            g.strategic.at(*key).units = counts
    # (every army starved for the tick: each sector that is counters withers, and so there is attrition to look at)
    with patch.object(g.strategic,'supply_of',return_value=0.), \
            patch.object(g.strategic,'_attrit',wraps=g.strategic._attrit) as attrit:
        g.strategic.tick(g.sector,g.local_units())
    assert attrit.called
    active_counters = {id(u) for key in st.tactical_keys for u in g.strategic.at(*key).units.values()}
    assert all(id(call.args[0]) not in active_counters for call in attrit.call_args_list)


def crowd(g, n=40, seed=7):
    """`n` men of each army scattered over a field, each a section of one."""
    rng = random.Random(seed)
    spots = rng.sample([(x,y) for x in range(2,g.map.w-2) for y in range(2,g.map.h-2) if (x,y) != g.player.pos], 2*n)
    return [man(g,x,y) for x,y in spots[:n]], [enemy(g,x,y) for x,y in spots[n:]]


def test_near_spatial_index_matches_exhaustive_queries_after_moves():
    g = field(120,90,at=(60,45))
    ours,theirs = crowd(g)
    g.actor_array()
    for a in g.actors[::7]:
        a.x = (a.x+17) % g.map.w
        g.note_move(a)
    for r in (1,3,7,25,48,70):
        x,y = g.player.pos
        expected = [a for a in g.actors if a.alive and a.vehicle is None and abs(a.x-x)<=r and abs(a.y-y)<=r]
        assert g.near(x,y,r) == expected
    assert len(g.near(*g.player.pos,70)) > len(g.near(*g.player.pos,7)) > 1


def test_dormant_squad_members_do_not_become_casualties_or_trigger_succession():
    from fow.ai import squad_update
    g = field()
    sq = section(g,20,20)
    leader = sq.leader
    strength = sq.strength()
    leader._stream_dormant = True
    assert not leader.active and sq.strength() == strength
    with patch.object(g.command,'on_leader_change') as succession:
        squad_update(g,sq)
        assert sq.leader is leader and not succession.called
    leader.body.dead = True
    squad_update(g,sq)
    assert sq.leader is not leader and sq.strength() < strength


def test_fire_mission_retains_world_target_across_frames():
    from fow.data.vehicles import BATTERIES
    from fow.support import available
    g,ps,st = world()
    fires,p = g.support.fires,g.player
    # (a battery of your own in your own sector, whatever artillery the war map did or didn't begin with)
    bt = next(b for b in available(BATTERIES,p.nation,g.year) if not b.naval and not b.rocket
              and 'mortar' not in b.cal and 'mortar' not in b.name)
    b = fires._add_battery(g,p.side,p.nation,bt,(g.sector.x,g.sector.y))
    target = (g.player.x+20,g.player.y+5)
    world_target = st.world_pos(*target)
    fires.start(g,b,('map',(g.sector.x,g.sector.y),target),rounds=2,delay=0,silent=True)
    canonical = b.mission['target']
    before = fires.km(g,b,canonical[1],canonical[2])
    reframe(g,st)
    assert b.mission['target'] == canonical
    kind,sec,pos = fires._concrete(g,b,b.mission)
    assert kind == 'map' and st.world_pos(*pos) == world_target
    assert fires.km(g,b,canonical[1],canonical[2]) == before
    with patch.object(g,'schedule_shell') as shell:
        fires._fire_round(g,b,0,b.mission)
        assert shell.called
        actual = st.world_pos(*shell.call_args.args[:2])
        assert abs(actual[0]-world_target[0]) < 100


def test_land_scene_survives_ship_return_and_hospital_reassignment():
    from fow.gamemap import GameMap
    from fow.skysea_exit import to_land
    from fow.medevac import _back_to_duty
    g,ps,st = world()
    p,sector = g.player,g.sector
    friend = comrade(g)
    position = st.world_pos(*friend.pos)
    friend.body.wounds.append(Wound('l_arm',.2,'gunshot'))
    g._save_map()
    g.map = GameMap(30,20)
    g.actors,g.vehicles,g.squads = [p],[],[]
    g.aboard = {'kind':'ship'}
    to_land(g,sector,frac=(.5,.5))
    assert st.frame is g.map and g.player is p
    assert st.actors[friend.id] is friend
    assert (st.world_pos(*friend.pos) if friend.id in st.active_actors else friend.pos) == position
    assert friend.body.bleed_rate() == .2
    assert st.sector_at(g,*p.pos) is sector
    g.world_turn()
    _back_to_duty(g,1)
    assert st.frame is g.map and st.actors[p.id] is p and p in g.actors
    assert st.sector_at(g,*p.pos) is g.sector
    g.world_turn()


def test_coarse_transfer_moves_original_people_without_duplicate_arrivals():
    g,ps,st = world()
    source = sector_east(g,st,7)
    dest = sector_east(g,st,source[0]-g.sector.x+1)
    side = g.player.side
    src = g.strategic.at(*source,create=True)
    dst = g.strategic.at(*dest,create=True)
    for sector in (src,dst):
        sector.control = side
        sector.units = {s:Counter() for s in sector.units}
    src.units[side] = Counter(inf=1)
    st.preload(g,source)
    # (one rifle unit on the war map is one section on its ground: what generation is for)
    there = [sq for sq in st.squads.values() if st.squad_key(sq) == source and not getattr(sq,'no_count',False)]
    assert there
    sq = there[0]
    identities = list(sq.members)
    dst.units[side] = Counter(inf=1)
    moved = st.transfer(g,source,dest,side,Counter(inf=1))
    assert moved == Counter(inf=1)
    assert st.squad_key(sq) == dest and sq.members == identities
    groups = [q for q in st.squads.values() if st.squad_key(q) == dest and not getattr(q,'no_count',False)]
    assert groups == [sq]


def test_enemy_spatial_candidates_match_full_scan_including_moving_targets():
    g = field(120,90,at=(60,45))
    ours,theirs = crowd(g)
    for a in g.actors[::13]:
        for radius in (12,45,110):
            pos,ents = g.enemy_array(a.side)
            distances = np.sqrt(((pos-(a.x,a.y))**2).sum(axis=1))
            expected = np.nonzero(distances <= radius)[0]
            expected = expected[np.argsort(distances[expected])][:40]
            got = np.asarray(list(g.enemy_candidates(a, radius)), dtype=np.intp)
            if not len(expected):
                assert not len(got)
                continue
            # (equal-distance ties may come back in a different order; the distances, and every
            # candidate strictly nearer than the fortieth, must be the same)
            assert np.allclose(distances[got], distances[expected])
            assert set(got[distances[got] < distances[expected][-1]]) == \
                set(expected[distances[expected] < distances[expected][-1]])
    far = max(theirs,key=lambda a: abs(a.x-g.player.x)+abs(a.y-g.player.y))
    _,ents = g.enemy_array(g.player.side)
    assert ents.index(far) not in g.enemy_candidates(g.player,5)
    far.x,far.y = g.player.x+1,g.player.y
    g.note_move(far)
    _,ents = g.enemy_array(g.player.side)
    assert ents.index(far) in g.enemy_candidates(g.player,5)


def test_vehicle_crosses_boundary_through_driving_with_crew_intact():
    g,ps,st = world(seed=3,theatre='kursk43',nation='ussr',role='tank_crew',scenario='armour')
    p = g.player
    v,crew = p.vehicle,list(p.vehicle.crew_actors)
    v.player_station = 'driver'                  # (whichever seat the draw gave him, he takes the sticks)
    old = g.sector
    x,y = last_tile_east(g,st)
    g.lift_vehicle(v)
    v.x,v.y = x,y
    for a in [p]+crew+list(v.passengers):
        a.x,a.y = v.x,v.y
    st.refresh(g,force=True)
    assert g.sector is old
    open_ground(g,p.x,p.y,14)
    before = g.clock
    with patch.object(g,'travel',side_effect=AssertionError('vehicle teleport')):
        for _ in range(12):
            ps.drive(1,0)
            if g.sector is not old:
                break
    assert g.sector is g.strategic.at(old.x+1,old.y) and g.clock > before
    assert p.vehicle is v and v.crew_actors == crew
    assert all(a.vehicle is v for a in crew)


def test_distant_incoming_shell_activates_people_before_impact():
    from fow.spawn import free_tile_near
    g,ps,st = world()
    p = g.player
    # a man on the frame's ground but outside the simulated circle: off the active roll at the next frame
    a = man(g,*free_tile_near(g,p.x+st.radius+20,p.y,12))
    st.refresh(g,force=True)
    assert a.id not in st.active_actors and a not in g.actors and st.actors[a.id] is a
    world_pos = a.pos
    local = (a.x-st.origin[0],a.y-st.origin[1])
    assert g.map.in_bounds(*local)
    g.schedule_shell(*local,4,30,2,0,0,g.player,'distant impact')
    g.world_turn()
    assert a.id in st.active_actors and st.actors[a.id] is a
    assert st.world_pos(*a.pos) == world_pos or a.moves < 100


def test_staff_visit_marks_a_real_route_without_skipping_time():
    g,ps,st = world()
    before = (g.turn,g.clock,st.world_pos(*g.player.pos))
    there = next(n for n in g.strategic.neighbors(g.sector) if n.playable)
    destination = (there.x,there.y)
    with patch.object(g,'_skip_time',side_effect=AssertionError('time skip')):
        g.go_forward(destination)
    assert (g.turn,g.clock,st.world_pos(*g.player.pos)) == before
    assert g.field_order['journey'] == destination
    assert g.field_order['edge'] is not None


def test_briefed_mission_does_not_expand_with_the_loaded_world():
    from fow import scenarios
    g = Game('bocage44','usa','rifleman',seed=42,setup={'scenario':'assault','reality_radius':120})
    original = list(g.map.objectives)
    assert original and g.mission['kind'] == 'take'      # (an assault is briefed on the ground it starts on)
    play(g)                                              # (the interface puts the battle on the moving frame)
    st = g.landscape
    x,y = last_tile_east(g,st)
    beyond = plant(g,st,x+6,y)                           # ground to take that is on the frame and not in the briefing
    assert st.sector_at(g,*beyond.pos) is not g.sector and beyond in g.map.objectives
    assert len(scenarios.mission_objectives(g)) == len(original)
    assert set(g.mission['briefed_objectives']) == {o._world_pos for o in original}
    reframe(g,st,24,0)
    assert {o._world_pos for o in scenarios.mission_objectives(g)} == set(g.mission['briefed_objectives'])
    for ob in scenarios.mission_objectives(g):
        ob.owner = g.player.side
    assert scenarios.mission_point(g) is None


def test_pending_orders_and_lean_direction_survive_frame_change():
    from fow.ai import Order
    g,ps,st = world()
    p = g.player
    p.peek = (1,0)
    p.aim_target = p.pos
    target = st.world_pos(*p.pos)
    order = Order('move',target=p.pos)
    g.command.pending.append(dict(order=order,due=g.turn+100))
    reframe(g,st)
    assert st.world_pos(*order.target) == target
    assert st.world_pos(*p.aim_target) == target
    assert p.peek == (1,0) and g.peek_at[(p.x+1,p.y)] is p
