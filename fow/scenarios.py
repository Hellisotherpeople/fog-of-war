"""Battle types: what kind of war you've been dropped into.

Most men spent the war in a line with other men.  Some spent it in a tank in the
middle of a thousand others; some crawled through no-man's land at night to count
the enemy's sentries; some parachuted into occupied country with a forged identity
card and a pistol they prayed they'd never draw; some lived in the forest and
ambushed trucks.  A battle type decides where you start, who's with you, what the
enemy has - and what you're there to do.
"""
from __future__ import annotations

import math

from collections import Counter

from .constants import SIDES, other_side

SCENARIOS = {
    "front": dict(name="Front-line battle", role=None, w=40,
                  desc="The war as most men knew it: your squad, your company, a piece of ground the other side "
                       "wants. Attack or defend as the situation falls."),
    "assault": dict(name="The big push", role=None, w=8,
                    desc="You go over in the first wave against a prepared line: wire, bunkers, mines, machine "
                         "guns. The guns fire first. Then it's you."),
    "defence": dict(name="Hold the line", role=None, w=8,
                    desc="Dug in, and they're coming - in strength, after a bombardment, again and again. Hold."),
    "armour": dict(name="Tank battle", role="tank_crew", w=7,
                   desc="Steel on steel across open ground. Dozens of tanks, tank destroyers and half-tracks on "
                        "both sides; infantry crouching in their shadow."),
    "patrol": dict(name="Night patrol", role="squad_leader", w=5,
                   desc="Four or five of you, blackened faces, into the enemy's lines in the dark. Find out what's "
                        "there and bring the knowledge home. Shooting means you've failed."),
    "raid": dict(name="Commando raid", role="engineer", w=4,
                 desc="A small team far behind the line. There's a depot or a battery to destroy. Then get out."),
    "agent": dict(name="Behind the lines", role="agent", w=3,
                  desc="Alone, in civilian clothes, with forged papers. Their headquarters holds the plans for the "
                       "next offensive. Steal them and get them home - across the front."),
    "partisans": dict(name="Partisan ambush", role="partisan", w=3,
                      desc="The forest is yours at night. A convoy is coming down the road. Hit it and vanish."),
    "encircled": dict(name="Encircled", role=None, w=3,
                      desc="Cut off. The enemy's on three sides and closing. Break out to your own lines."),
    "rearguard": dict(name="Rearguard", role=None, w=3,
                      desc="The army is pulling back. Someone has to hold here long enough for it to get away."),
    "gunline": dict(name="The gun line", role="artilleryman", w=3,
                    desc="A battery of guns behind the front. The fire missions come down the wire and you lay "
                         "and fire at targets you'll never see - until the enemy's sound-rangers find you, or "
                         "the front comes to you."),
    "sniper": dict(name="Sniper's hunt", role="sniper", w=3,
                   desc="You and a spotter. Their officers, their machine gunners - and their sniper, who is "
                        "hunting you."),
    "evader": dict(name="Shot down", role="pilot", w=2,
                   desc="Your aircraft is burning in a field behind you. You're alive, deep in enemy country. "
                        "Get home."),
    "village_fight": dict(name="Street fighting", role=None, w=4,
                          desc="A village worth holding, and the enemy in it. House by house, wall by wall, "
                               "with the streets swept by machine guns."),
    "crossing": dict(name="River crossing", role="engineer", w=4,
                     desc="The water's in front and they're dug in behind it. Get across the bridge, or find the "
                          "ford, and hold the far bank."),
    "counterattack": dict(name="Counter-attack", role=None, w=3,
                          desc="You take the ground - and then they come back for it, in numbers, while you're "
                               "still getting your wind."),
    "ambush": dict(name="Road ambush", role="squad_leader", w=3,
                   desc="A column is coming down the road. Wait until it's in the killing ground, then break it "
                        "and get away."),
    "tank_hunt": dict(name="Tank hunting", role="at_soldier", w=3,
                      desc="A handful of men, a couple of launchers and the things themselves. Kill tanks."),
    "mine_sweep": dict(name="Mine clearance", role="engineer", w=2,
                       desc="A lane has to be cleared through their minefield before anyone else can move."),
    "drill": dict(name="Training range", role=None, w=0,
                  desc="A corner of the rear with an instructor, sandbags and a few dummies. Movement, looking, "
                       "cover, the weapon, fire and the dressing - or the trial for the job you picked."),
    "pow_guard": dict(name="Camp guard", role=None, w=1,
                      desc="Behind the line, a prisoner-of-war camp. Roll calls, work parties, ration trouble "
                           "and men at the wire. The war is a noise over the hill."),
    "camp": dict(name="Camp", role=None, w=1,
                 desc="A concentration camp in the Reich. Appell, Arbeitskommando, selections. The war is a "
                      "noise over the hill, and the wire is not for prisoners to cross."),
    "enlist": dict(name="Join up", role="rifleman", w=0,
                   desc="A first hour with the section: your kit at the depot, five rounds on the zeroing range, "
                        "report to the sergeant, then your first patrol - and whatever it walks into. No prior "
                        "knowledge assumed."),
    "pow": dict(name="Prisoner of war", role=None, w=1,
                desc="The war goes on without you, beyond the wire. Survive. Escape, if you can."),
}


def eligible(sid, theatre, side) -> bool:
    th = theatre
    if sid.startswith(("air:", "sea:")):
        return True                         # checked for real (aircraft, ships, sea) when the game starts
    if sid == "armour":
        return th["armor"].get(side, 0) >= 0.2 and th["armor"].get(other_side(side), 0) >= 0.15
    if sid == "partisans":
        from .threat import PARTISANS
        return side == "allies" and th.get("id") in PARTISANS
    if sid in ("raid", "agent", "evader", "patrol"):
        return True
    return True


def pick(rng, theatre, side) -> str:
    ids = [k for k in SCENARIOS if SCENARIOS[k]["w"] and eligible(k, theatre, side)]
    return rng.choices(ids, [SCENARIOS[k]["w"] for k in ids])[0]


def partisan_nation(theatre):
    from .threat import PARTISANS
    return PARTISANS.get(theatre.get("id", ""))


# ====================================================================== choosing the ground

def _front_pair(game, side):
    """(one of our front sectors, the enemy sector next to it)."""
    st = game.strategic
    rng = game.rng
    fronts = [s for s in st.sectors() if s.playable and s.control == side and st.is_front(s, side)]
    rng.shuffle(fronts)
    for s in fronts:
        nb = [n for n in st.neighbors(s) if n.control == other_side(side) and n.playable]
        if nb:
            return s, rng.choice(nb)
    return None, None


# the scenarios whose order is to take ground from the enemy
ATTACKS = ("assault", "crossing", "village_fight", "mine_sweep", "patrol", "counterattack", "armour")


def _lodgement(game, side):
    """(the sector behind, their lodgement) where no enemy ground touches ours at all.

    The invasion fleet is still off the beach, or the front has not formed: an attack ordered then is the
    counter-attack on their foothold (Gela on 10 July 1943, the Livorno Division coming down on the
    beachhead).  So the forward sector they can reach is theirs when the day begins - the troops in it and a
    third of those in the boats behind are ashore and holding it - and we come at it from the sector behind.
    (Without this the attacker started on his own ground with every objective already his, and the order was
    carried out before he had taken a step.)"""
    st = game.strategic
    rng = game.rng
    enemy = other_side(side)
    cands = []
    for s in st.sectors():
        if not s.playable or s.control != side:
            continue
        near = [n for n in st.neighbors(s) if n.control == enemy]        # (the sea counts: that is where they are)
        back = [n for n in st.neighbors(s) if n.playable and n.control == side]
        if back and (near or sum(s.units[enemy].values())):
            cands.append((s, near, back))
    if not cands:
        return None, None
    s, near, back = max(cands, key=lambda c: (sum(c[0].units[enemy].values()),
                                              sum(sum(n.units[enemy].values()) for n in c[1]), -c[0].x, -c[0].y))
    for n in near:
        s.units[enemy].update(st._detach(n.units[enemy], 0.35))
    if sum(s.units[enemy].values()) < 5:
        s.units[enemy].update({"inf": rng.randint(3, 5), "mg": 1, "hq": 1})
    s.control = enemy
    s.contested = True
    st._fd = None                                    # (the front has moved: distances to it are stale)
    return max(back, key=lambda n: (sum(n.units[side].values()), -n.x, -n.y)), s


def _deep(game, side, depth):
    """An enemy sector `depth` steps behind their front, straight back from one of ours."""
    from .strategic import DIRS, OPP
    st = game.strategic
    enemy = other_side(side)
    ours, theirs = _front_pair(game, side)
    if theirs is None:
        return None
    back = st.att_from if enemy == st.attacker else OPP[st.att_from]
    dx, dy = DIRS[back]
    best = theirs
    for k in range(1, depth + 1):
        c = st.at(theirs.x + dx * k, theirs.y + dy * k, create=True)
        if c is None or not c.playable:
            break
        if c.control == enemy:
            best = c
    return best


def _gun_line(game, side):
    """Our artillery position nearest the fighting (there's always one: if the map hasn't one, the division's
    guns are just behind the front)."""
    st = game.strategic
    arty = [s for s in st.sectors() if s.playable and s.control == side and s.installs(side, "artillery")]
    if not arty:
        ours, _theirs = _front_pair(game, side)
        if ours is None:
            return None
        back = [n for n in st.neighbors(ours) if n.control == side and n.playable and not st.is_front(n, side)] or [ours]
        s = game.rng.choice(back)
        s.installations.append(["artillery", side, True])
        arty = [s]
    s = min(arty, key=lambda c: st._front_distance(c, side))
    for sd in SIDES:
        if sd != side:
            s.units[sd] = Counter()                      # nobody's shooting at the guns - yet
    s.units[side]["inf"] = max(1, s.units[side].get("inf", 0))
    return s


def choose_start(game, sid, side):
    """The sector the battle is fought in, and adjustments to the forces there. None: the default logic."""
    st = game.strategic
    rng = game.rng
    enemy = other_side(side)
    if sid in ("front", "pow") or sid.startswith(("air:", "sea:")):
        return None
    if sid == "gunline":
        return _gun_line(game, side)
    ours, theirs = _front_pair(game, side)
    if ours is None and sid in ATTACKS:
        ours, theirs = _lodgement(game, side)
    if ours is None:
        return None
    if sid == "assault":
        s = theirs
        s.units[side].update(st._detach(ours.units[side], 0.7))
        s.units[side]["inf"] += rng.randint(4, 8)
        s.units[side]["eng"] += 2
        s.fort = min(3, s.fort + 1)
        return s
    if sid == "defence":
        s = ours
        s.units[enemy].update(st._detach(theirs.units[enemy], 0.6))
        s.units[enemy]["inf"] += rng.randint(6, 10)
        s.units[enemy]["mg"] += 2
        s.fort = min(3, s.fort + 1)
        s.contested = True
        return s
    if sid == "armour":
        s = theirs if rng.random() < 0.5 else ours
        for sd in SIDES:
            u = s.units[sd]
            arm = game.theatre["armor"].get(sd, 0.3)
            u["tank"] += int(rng.randint(5, 9) * (0.5 + arm))
            u["td"] += rng.randint(1, 3)
            u["ht"] += rng.randint(2, 4)
            u["inf"] += rng.randint(3, 5)
            u["atgun"] += rng.randint(0, 2) if sd != side else 0
        return s
    if sid == "patrol":
        s = theirs
        s.units[side] = Counter()
        return s
    if sid in ("raid", "agent", "evader"):
        depth = {"raid": rng.randint(1, 3), "agent": rng.randint(3, 6), "evader": rng.randint(2, 5)}[sid]
        s = _deep(game, side, depth)
        if s is None:
            return None
        s.units[side] = Counter()
        s.units[enemy] = Counter({"inf": rng.randint(2, 5), "hq": 1, "mg": 1})
        if sid == "raid" and not s.installs(enemy):
            s.installations.append([rng.choice(["depot", "artillery"]), enemy, True])
        if sid == "agent" and not s.installs(enemy, "hq"):
            s.installations.append(["hq", enemy, True])
        return s
    if sid == "partisans":
        s = _deep(game, side, rng.randint(2, 4))
        if s is None:
            return None
        s.units[side] = Counter()
        s.units[enemy] = Counter({"inf": rng.randint(1, 3)})
        return s
    if sid in ("encircled", "rearguard"):
        s = ours
        s.units[enemy].update(st._detach(theirs.units[enemy], 0.7))
        s.units[enemy]["inf"] += rng.randint(8, 12)
        if game.theatre["armor"].get(enemy, 0) > 0.25:
            s.units[enemy]["tank"] += rng.randint(2, 5)
        s.units[side]["inf"] = max(3, int(s.units[side].get("inf", 4) * 0.6))
        return s
    if sid == "sniper":
        return ours
    if sid == "village_fight":
        pairs = []
        for s in st.sectors():
            if not s.playable or s.control != side or not st.is_front(s, side):
                continue
            for n in st.neighbors(s):
                if n.playable and n.control == enemy:
                    pairs.append((s, n))
        if not pairs:
            return None
        pairs.sort(key=lambda p: p[1].biome not in ("village", "town", "city_ruins", "factory"))
        ours, theirs = pairs[0]
        theirs.units[side].update(st._detach(ours.units[side], 0.6))
        theirs.units[enemy].update(Counter({"inf": rng.randint(4, 8), "mg": 2}))
        return theirs
    if sid == "crossing":
        pairs = []
        for s in st.sectors():
            if not s.playable or s.control != side or not st.is_front(s, side):
                continue
            for n in st.neighbors(s):
                if n.playable and n.control == enemy:
                    pairs.append((s, n))
        if not pairs:
            return None
        pairs.sort(key=lambda p: not bool(p[1].river))
        ours, theirs = pairs[0]
        if not theirs.river:
            theirs.river = rng.choice(("h", "v"))
        theirs.fort = min(3, theirs.fort + 1)
        theirs.units[side].update(st._detach(ours.units[side], 0.7))
        theirs.units[side]["eng"] += 2
        theirs.units[enemy].update(Counter({"inf": rng.randint(3, 6), "mg": 1}))
        return theirs
    if sid == "counterattack":
        s = theirs if rng.random() < 0.5 else ours
        s.units[side].update(st._detach(ours.units[side], 0.6))
        s.units[enemy].update(st._detach(theirs.units[enemy], 0.5))
        s.units[enemy]["inf"] += rng.randint(5, 9)
        if game.theatre["armor"].get(enemy, 0) > 0.2:
            s.units[enemy]["tank"] += rng.randint(1, 3)
        return s
    if sid == "ambush":
        s = ours
        s.units[side] = Counter()
        return s
    if sid == "tank_hunt":
        s = ours
        s.units[side] = Counter()
        s.units[enemy]["tank"] += rng.randint(2, 4)
        s.units[enemy]["inf"] += rng.randint(1, 3)
        return s
    if sid == "mine_sweep":
        s = theirs
        s.fort = min(3, s.fort + 2)
        s.units[side] = Counter()
        s.units[side]["eng"] += 2
        s.units[enemy] = Counter({"inf": rng.randint(2, 5), "mg": 1})
        return s
    return None


# ====================================================================== after the player exists

def setup_player(game, sid, notes):
    """Shape the start: who's with you, where you are, what you carry, what you're for."""
    from .ai import Order
    from .spawn import edge_band_point, make_soldier, make_squad, place
    rng = game.rng
    p = game.player
    side = p.side
    enemy = other_side(side)
    m = game.map
    home = game.home_edge(side) or _edge_toward_friends(game, side)
    game.mission = None
    if sid.startswith(("air:", "sea:")):
        return _launch_service(game, sid, notes)

    def strip_friends(keep):
        """Everyone of ours not in `keep` leaves the map - and stays off it (no reinforcements are coming:
        you're behind their lines)."""
        pv = p.vehicle
        if pv is not None:
            # out of whatever the start put him in (a landing craft far out to sea, say)
            if p in pv.passengers:
                pv.passengers.remove(p)
            if p in pv.crew_actors:
                pv.crew_actors.remove(p)
            p.vehicle = None
        for sq in list(game.squads):
            if sq.side != side or sq in keep:
                continue
            for a in list(sq.members):
                if a is not p:
                    game.remove_actor(a)
            for v in list(sq.vehicles):
                game.lift_vehicle(v)
                v.dead = True
                v.x = -99
            # (his own squad keeps him: a lone evader or agent is still a squad of one, not a gone one)
            sq.members = [p] if sq is p.squad else []
            sq.vehicles = []
            sq.gone = not sq.members
        game.vehicles = [v for v in game.vehicles if not (v.dead and v.x == -99)]
        game.waves = [w for w in game.waves if w["side"] != side]
        game.sector.units[side] = Counter()

    def small_team(kind, n_extra, x, y, name):
        sq = p.squad
        for a in list(sq.members):
            if a is not p:
                sq.members.remove(a)
                game.remove_actor(a)
        extra = make_squad(game, side, p.nation, kind, x, y, name=name)
        for a in extra.members[:n_extra]:
            a.squad = sq
            a.unit = p.unit
            sq.members.append(a)
        for a in extra.members[n_extra:]:
            game.remove_actor(a)
        extra.members = []
        extra.gone = True
        sq.leader = p
        sq.player_led = True
        sq.order = Order("follow", issued=game.turn, src="player")
        strip_friends([sq])
        game.remove_actor(p)
        place(game, p, x, y, 3)
        for a in sq.members:
            if a is not p:
                game.remove_actor(a)
                place(game, a, p.x, p.y, 4)
        return sq

    if sid in ("pow_guard", "camp"):
        from . import camp
        for sq in list(game.squads):
            if sq.side == enemy:
                for a in list(sq.members):
                    game.remove_actor(a)
                for v in list(sq.vehicles):
                    game.lift_vehicle(v)
                    v.dead = True
                sq.members, sq.vehicles, sq.gone = [], [], True
        for a in list(game.actors):
            if a.side == enemy and a is not p:
                game.remove_actor(a)
        game.waves = []
        game.sector.units[enemy] = Counter()
        camp.build(game, "camp" if sid == "camp" else "pow")
        camp.populate(game, 18 if sid == "camp" else 12)
        notes.append("You are on the camp staff. The officer of the day's rounds come as they come.")
        return
    if sid == "drill":
        from . import tiles as T
        from .drill import Drill
        # the range is a fixed piece of ground: no moving world to drift the marker and the dummies away from it
        game.setup["seamless"] = False
        from .entities import Item
        strip_friends([p.squad] if p.squad is not None else [])
        for sq in list(game.squads):
            if sq.side == enemy:
                for a in list(sq.members):
                    game.remove_actor(a)
                for v in list(sq.vehicles):
                    game.lift_vehicle(v)
                    v.dead = True
                sq.members, sq.vehicles, sq.gone = [], [], True
        for a in list(game.actors):
            if a.side == enemy and a is not p:
                game.remove_actor(a)
        game.waves = []
        game.sector.units[enemy] = Counter()
        m.objectives = []                       # a range, not an objective: no flags and order arrows
        # a clear patch of the rear, a line of sandbags, and the dummies ahead
        cx = cy = None
        for _ in range(200):
            cx, cy = rng.randint(20, m.w - 20), rng.randint(15, m.h - 15)
            if all(m.walk[cx + dx, cy + dy] and m.water[cx + dx, cy + dy] < 1
                   for dx, dy in ((0, 0), (0, 3), (8, 1), (8, 6))):
                break
        game.remove_actor(p)
        place(game, p, cx, cy, 10)
        p.x, p.y = cx, cy
        p.weapon = None
        p.stance = 0
        for x in range(cx - 3, cx + 4):
            if m.walk[x, cy + 2]:
                m.t[x, cy + 2] = T.ID["sandbags"]
        # the learner starts on the firing line, behind the bags, with the instructor at his shoulder
        m.t[cx, cy + 2] = T.ID["sandbags"]
        game.remove_actor(p)
        if not place(game, p, cx, cy + 2, 4):
            game.add_actor(p)
        game.soldier_at.pop((int(p.x), int(p.y)), None)
        p.x, p.y = cx, cy + 2
        game.soldier_at[(cx, cy + 2)] = p
        mk = None
        for d in range(8, 20):
            for dx, dy in ((d, 2), (d, -2), (2, d)):
                if m.in_bounds(cx + dx, cy + dy) and m.walk[cx + dx, cy + dy] and m.water[cx + dx, cy + dy] < 1:
                    mk = (cx + dx, cy + dy)
                    break
            if mk:
                break
        mk = mk or (min(m.w - 2, cx + 8), cy)
        # a trodden lane out to the marker and the thing itself, so it can be seen and walked to
        ground = int(m.t[cx, cy])
        for x in range(cx + 1, mk[0] + 1):
            for y in range(min(cy, mk[1]) - 1, max(cy, mk[1]) + 2):
                if m.in_bounds(x, y) and not T.FLOOR[m.t[x, y]] and T.WALK[m.t[x, y]] \
                        and m.t[x, y] != T.ID["sandbags"]:
                    m.t[x, y] = ground
        for x in range(cx - 1, cx + 2):
            for y in range(min(cy, mk[1]) - 1, max(cy, mk[1]) + 2):
                if m.in_bounds(x, y) and not T.FLOOR[m.t[x, y]] and T.WALK[m.t[x, y]] \
                        and m.t[x, y] != T.ID["sandbags"]:
                    m.t[x, y] = ground
        m.t[mk] = T.ID["range_marker"]
        m.walk[mk] = True
        m.see[mk] = True
        for n, d in enumerate((12, 18, 26)):
            target = make_soldier(game, game.side_nation(enemy), "rifleman", rank=1)
            target.ai["drill_target"] = True
            if not place(game, target, cx + d, cy + (-3 + n * 3), 6):
                continue
            for i in target.inv:
                if i.t.kind == "gun":
                    target.weapon = i
        ins = make_soldier(game, p.nation, "squad_leader", rank=min(6, p.rank + 3))
        ins.ai["drill_instructor"] = True
        ins.unit = "the training detail"
        place(game, ins, cx - 2, cy + 1, 4)
        if p.squad is not None:
            ins.squad = p.squad
            p.squad.members.append(ins)
            p.squad.player_led = True
            p.squad.order = Order("follow", issued=game.turn, src="player")
        for _ in range(2):
            p.invent.add(Item("bandage"), prefer="pockets")
        game.drill = Drill(game, game.setup.get("drill", "basic"), mk, ins)
        notes.append("This is a range, not the front. The dummies don't shoot back.")
        return
    if sid == "patrol":
        x, y = edge_band_point(game, home, rng, depth=(1, 3))
        small_team("recon", 4, x, y, "patrol")
        _set_night(game)
        need = rng.randint(3, 5)
        game.mission = dict(kind="patrol", need=need, base=len(game.brains[side].contacts), stage="observe",
                            text=f"Locate {need} enemy positions, then get back to our lines ({_edge_word(home)}).",
                            home=home)
        notes.append("Faces blackened, equipment taped so it won't rattle. The password is in your head.")
    elif sid == "raid":
        rec = _enemy_installation(game, enemy)
        x, y = edge_band_point(game, _far_edge(game, rec), rng, depth=(1, 3))
        small_team("commando", 5, x, y, "raiding party")
        for a in p.squad.members:
            a.add_item(_satchel(game, a.nation)) if a is not p else None
        p.add_item(_satchel(game, p.nation))
        _set_night(game)
        base = _explosive_count(m, rec)
        game.mission = dict(kind="raid", rec=rec, base=base, stage="destroy", home=home,
                            text=f"Destroy the enemy {rec['kind'] if rec else 'depot'} "
                                 f"({_where(game, rec)}), then get out.")
        from . import demolition
        plan = demolition.assign(game, game.mission)
        game.mission['text'] = demolition.instruction(plan) + ' Then return to the rally post.'
        if not plan or not plan['need']:
            game.mission.update(stage='failed', text='The briefed installations are already out of action; no demolition target remains.')
        notes.append("Charges primed, fuses in your breast pocket. No prisoners - they'd slow you down, and they'd "
                     "do the same to you.")
    elif sid == "agent":
        from .agents import setup as agent_setup
        agent_setup(game, notes, strip_friends)
    elif sid == "evader":
        strip_friends([])
        if p.squad is not None:
            p.squad.members = [p]
            p.squad.leader = p
            p.squad.player_led = True
        # he came down where he came down - but a man who lands in the enemy's lap doesn't get to be an evader:
        # of a few spots, the one furthest from anyone of theirs (they saw him come down; they're coming)
        foes = [(a.x, a.y) for a in game.actors if a.side != p.side and a.alive]
        best, bd = None, -1.0
        for _ in range(40):
            cx, cy = rng.randint(20, m.w - 20), rng.randint(15, m.h - 15)
            if not m.walk[cx, cy] or m.water[cx, cy] >= 1:
                continue
            d = min((math.hypot(fx - cx, fy - cy) for fx, fy in foes), default=99.0)
            d += m.conceal[cx, cy] / 20.0
            if d > bd:
                best, bd = (cx, cy), d
            if d >= 40:
                break
        x, y = best or (rng.randint(20, m.w - 20), rng.randint(15, m.h - 15))
        game.remove_actor(p)
        place(game, p, x, y, 8)
        from .combat import ignite
        wx, wy = x + rng.randint(-8, 8), y + rng.randint(-6, 6)
        if m.in_bounds(wx, wy):
            ignite(game, wx, wy, 4)
        game.noise = 70.0                               # they saw you come down
        game.mission = dict(kind="evader", stage="evade", home=home,
                            text="Evade capture. Get back to friendly lines - across the front.")
        notes.append("Your parachute is tangled in a hedge. Bury it. They'll be looking for you already.")
    elif sid == "partisans":
        spots = [(xx, yy) for xx, yy in ((rng.randint(10, m.w - 10), rng.randint(10, m.h - 10)) for _ in range(80))
                 if m.walk[xx, yy] and m.conceal[xx, yy] >= 35]
        x, y = spots[0] if spots else (m.w // 2, m.h // 2)
        small_team("partisan", 6, x, y, "partisan detachment")
        from .agents import band_mission
        if not band_mission(game, notes):
            _set_night(game) if rng.random() < 0.5 else None
            game.mission = dict(kind="partisans", stage="wait", convoy_turn=game.turn + rng.randint(120, 300),
                                need=2, killed=0, home=home, text="Ambush the convoy on the road. Destroy two "
                                                                 "vehicles, then melt away into the woods.")
            notes.append("The road runs past the wood. Scouts say trucks come through most days.")
    elif sid in ("encircled", "rearguard"):
        if sid == "encircled":
            _encircled_pocket(game, home)
        for sq in game.squads:
            if sq.side == side:
                for a in sq.members:
                    if a is not p and rng.random() < 0.3:
                        a.body.damage(rng, rng.choice(("l_leg", "r_arm", "torso")), rng.uniform(8, 22), "fragment")
        game.home_edge(enemy)
        for e in [x for x in ("N", "S", "E", "W") if x != home][:2]:
            game.schedule_wave(enemy, Counter({"inf": rng.randint(3, 5), "mg": 1}), e, delay=rng.randint(200, 600))
        if sid == "encircled":
            game.mission = dict(kind="breakout", stage="break", home=home,
                                text="Get your group out of the pocket and account for the survivors at the "
                                     "marked friendly rally post. Bring the wounded.")
            notes.append("The last radio message said the corridor is closing. Nobody is coming for you.")
        else:
            game.mission = dict(kind="rearguard", stage="hold", until=game.turn + rng.randint(1200, 2100), home=home,
                                text="Hold this ground until the withdrawal is complete. Then fall back.")
            notes.append("Hold the assigned ground for the ordered interval, then bring your group back to "
                         "the rally post. Leaving the position early does not count as holding it.")
    elif sid == "sniper":
        sq = p.squad
        spot = make_soldier(game, p.nation, "rifleman")
        from .data.women import women_only
        if women_only(p.__dict__.get("unit_type")):
            from .spawn import apply_special
            apply_special(game, spot, p.unit_type)          # (the school's graduates went out in pairs: hers is one)
        from .entities import Item
        spot.add_item(Item("binoculars"))
        spot.squad = sq
        spot.unit = p.unit
        sq.members.append(spot)
        place(game, spot, p.x, p.y, 2)
        game.mission = dict(kind="sniper", stage="hunt", need=rng.randint(3, 5), base=p.kills,
                            text="Kill their leaders: officers, NCOs, machine gunners. Don't be seen doing it.")
        notes.append("Your spotter has the binoculars and the patience. You have the rifle.")
    elif sid == "village_fight":
        game.mission = dict(kind="take", stage="take",
                            text="Clear the village. Every house, every yard - and hold what you take.")
        notes.append("The streets are swept. Work through the walls and gardens, not down the middle.")
    elif sid == "crossing":
        game.mission = dict(kind="take", stage="take",
                            text="Get across the water, take the bridge or the ford, and hold the far bank.")
        notes.append("The bridge is the quick way and the mined way. The engineers have the gear for both.")
    elif sid == "counterattack":
        for i in range(2):
            late = 900 + i * rng.randint(500, 900)
            game.schedule_wave(enemy, Counter({"inf": rng.randint(2, 5), "mg": 1}), game.home_edge(enemy),
                               delay=late)
        # (holding it is the second half of the order: until their last wave has come on and had its try.
        # Where the ground was ours already there was nothing to take, and the job was done in three seconds.)
        game.mission = dict(kind="take", stage="take", arc="hold_then", hold_for=late + 300,
                            text="Take the ground, then hold it when they come back. They will come back.")
        notes.append("The ground is the point. A counter-attack is coming; dig while you can.")
    elif sid == "ambush":
        small_team("rifle", 6, *edge_band_point(game, home, rng, depth=(1, 3)), "ambush party")
        if rng.random() < 0.5:
            _set_night(game)
        game.mission = dict(kind="partisans", stage="wait", convoy_turn=game.turn + rng.randint(90, 240),
                            need=2, killed=0, home=home,
                            text="Ambush the column on the road. Destroy two vehicles, then break contact.")
        notes.append("Camouflage, arcs of fire, and a way out. The road is the bait.")
    elif sid == "tank_hunt":
        squad = game.player.squad
        if squad is not None:
            for a in list(squad.members):
                if a is not p:
                    squad.members.remove(a)
                    game.remove_actor(a)
        small_team("at", 3, *edge_band_point(game, home, rng, depth=(1, 4)), "tank hunting team")
        for a in (list(p.squad.members) if p.squad else [p]):
            if a is p or a.role == "at_soldier":
                for _ in range(2):
                    it = _satchel(game, p.nation)
                    if it is not None and a.add_item(it) is None:
                        break
        game.mission = dict(kind="take", stage="take", capture_required=False,
                            text="Find and kill their armour. The infantry without tanks will fold.")
        notes.append("Hull-down is a tank's friend and yours is a ditch. Get above and behind.")
    elif sid == "mine_sweep":
        squad = game.player.squad
        if squad is not None:
            for a in list(squad.members):
                if a is not p and a.role not in ("engineer", "seabee"):
                    squad.members.remove(a)
                    game.remove_actor(a)
        small_team("engineer", 4, *edge_band_point(game, home, rng, depth=(1, 3)), "clearing party")
        game.mission = dict(kind="take", stage="take",
                            text="Clear a lane through the minefield and get the party across it.")
        notes.append("Probe, mark, and keep your spacing. The lane is for everyone behind you.")
    elif sid == "enlist":
        small_team("rifle", 6, *edge_band_point(game, home, rng, depth=(2, 5)), "the section")
        from . import enlist
        enlist.setup(game, notes)
    elif sid == "assault":
        game.mission = dict(kind="take", stage="take",
                            text="Take every objective on this field. The whole army is watching this attack.")
    elif sid == "defence":
        for i in range(3):
            game.schedule_wave(enemy, Counter({"inf": rng.randint(3, 6), "mg": 1,
                                               "tank": 1 if game.theatre["armor"].get(enemy, 0) > 0.3 else 0}),
                               game.home_edge(enemy), delay=600 + i * rng.randint(500, 900))
        game.mission = dict(kind="hold", stage="hold", until=game.turn + rng.randint(2400, 3600),
                            text="Hold every objective until relieved. They will come again and again.")
    elif sid == "armour":
        game.mission = dict(kind="take", stage="take", text="Destroy their armour and take the field.")
    if game.mission:
        # a battle is rarely one task.  Now and then the briefing has a second act: hold what you took, or
        # break off if the section is being ground down.
        if game.mission["kind"] in ("take", "hold") and sid in ("front", "assault", "defence", "armour"):
            game.mission["arc"] = rng.choice(("hold_then", "withdraw_branch", "hold_then", "none"))
        game.mission["sid"] = sid
        game.mission["start"] = game.turn
        game.mission["_start_sector"] = game.sector
        authority = 13 if game.mission["kind"] == "agent" else \
            12 if sid in ("rearguard", "defence", "assault", "armour", "crossing", "counterattack",
                          "village_fight", "mine_sweep") else 10
        ms: dict[str, object] | None = game.__dict__.get("mission")
        if ms is not None:
            if "authority" not in ms:
                ms["authority"] = min(18, max(authority, p.rank + 1))
            from .mission_evidence import prepare
            prepare(game, ms)
            if sid == "tank_hunt" and not ms["armour_targets"]:
                ms.update(stage="failed", text="No enemy armour has been found on this ground; the hunt is off.")


def _encircled_pocket(game, home):
    """Start inside an actual pocket, with a physical blocking force on the route to friendly lines."""
    from .ai import Order
    from .spawn import place, make_squad, pick_nation
    from .strategic import DIRS
    p, m = game.player, game.map
    sq = p.squad
    if sq is None:
        return
    cx, cy = m.w // 2, m.h // 2
    # Place the existing group, retaining its members, kit and vehicles.
    for a in list(sq.members):
        if a.vehicle is None:
            game.remove_actor(a)
            place(game, a, cx, cy, 10)
    for v in sq.vehicles:
        game.lift_vehicle(v)
        old = v.pos
        for dx in range(-12, 13):
            for dy in range(-12, 13):
                room = game._vehicle_room(v, cx + dx, cy + dy, v.facing)
                if room is not None and not room[1] and not room[2]:
                    v.x, v.y = cx + dx, cy + dy
                    break
            if v.pos != old:
                break
        game.place_vehicle(v)
        for a in v.crew_actors + v.passengers:
            a.x, a.y = v.pos
    sq.order = Order("follow", issued=game.turn, src="player") if sq.leader is p else Order(
        "move", target=(cx, cy), issued=game.turn)
    dx, dy = DIRS[home]
    enemy = other_side(p.side)
    nation = pick_nation(game, enemy)
    for ox, oy in ((dx, dy), (-dy, dx), (dy, -dx)):
        x, y = cx + ox * 35, cy + oy * 35
        blocking = make_squad(game, enemy, nation, "rifle", x, y, name="blocking detachment")
        if blocking:
            blocking.mission_cordon = True
            blocking.order = Order("defend", target=(x, y), radius=8, issued=game.turn)


def _start_later(game, seconds):
    """The battle opens that much later in the day.  The hour moves; the clock (time on the ground, in the
    record and the run list) still starts at nought."""
    import datetime as dt
    game.start_dt += dt.timedelta(seconds=seconds)
    game.__dict__.pop("_daylight_cache", None)        # (both keyed on the clock, which hasn't moved)
    game.__dict__.pop("_moon_cache", None)


def _set_night(game):
    h = game.hour_float()
    if 5.0 <= h <= 21.0:
        _start_later(game, int(((23.5 - h) % 24) * 3600))
        game.update_view_range()


def _edge_toward_friends(game, side):
    st = game.strategic
    s = game.sector
    for e, (dx, dy) in (("N", (0, -1)), ("S", (0, 1)), ("E", (1, 0)), ("W", (-1, 0))):
        n = st.at(s.x + dx, s.y + dy)
        if n is not None and n.control == side:
            return e
    return "S"


def _edge_word(e):
    return {"N": "north", "S": "south", "E": "east", "W": "west"}.get(e, "back")


def _enemy_installation(game, enemy, kind=None):
    recs = [r for r in (getattr(game.map, "gen_positions", None) or []) if r.get("side") == enemy and r.get("rect")
            and not r.get('destroyed')
            and (kind is None or r.get("kind") == kind) and r.get("kind") in ("depot", "artillery", "hq", "aa",
                                                                              "motor_pool", "airfield")]
    return game.rng.choice(recs) if recs else None


def _far_edge(game, rec):
    m = game.map
    if rec is None:
        return "S"
    x, y = rec["x"], rec["y"]
    d = {"W": x, "E": m.w - x, "N": y, "S": m.h - y}
    return max(d, key=lambda k: d[k])


def _where(game, rec):
    if rec is None:
        return "somewhere on this map"
    p = game.player
    from .senses import direction_word
    return f"to the {direction_word(rec['x'] - p.x, rec['y'] - p.y)}"


def _satchel(game, nation):
    from .data.items import ITEMS
    from .entities import Item
    for tid in ("satchel", "geballte"):
        if tid in ITEMS:
            return Item(tid)
    return Item("satchel")


def _explosive_count(m, rec):
    from . import tiles as T
    if rec is None:
        return 0
    x0, y0, sw, sh = rec["rect"]
    n = 0
    for x in range(max(0, x0), min(m.w, x0 + sw)):
        for y in range(max(0, y0), min(m.h, y0 + sh)):
            if T.EXPLODE.get(int(m.t[x, y])) if isinstance(T.EXPLODE, dict) else T.EXPLODE[int(m.t[x, y])]:
                n += 1
    return n


# ====================================================================== is the job done?

def update(game):
    """Every few seconds: progress on the mission."""
    ms = game.__dict__.get("mission")
    if not ms or ms.get("stage") in ("done", "failed", "cancelled"):
        return
    from .orders import governing
    current = governing(game)
    if current is not None and current["key"] != "mission":
        return                       # a newer, authorized order temporarily takes precedence
    p = game.player
    if p is None or not p.alive:
        return
    k = ms["kind"]
    side = p.side
    from . import mission_evidence as evidence
    evidence.prepare(game, ms)

    def done(text, merit=6):
        evidence.complete(game, ms, text, merit)

    ms.setdefault("briefed", ms.get("text"))            # (the order as it was first given: reportcard.py)
    if "_start_sector" not in ms:
        ms["_start_sector"] = game.sector
    here = game.sector is ms["_start_sector"]          # objectives and targets are on the mission's own map
    friendly_ground = evidence.receiver(game, ms) is not None if ms.get("stage") in (
        "return", "exfil", "home", "withdraw", "out") or k in ("breakout", "evader") else False
    if k == "patrol":
        seen = evidence.observe(game, ms)
        if ms["stage"] == "observe" and seen >= ms["need"]:
            ms["stage"] = "return"
            ms["text"] = f"You've seen enough. Get back to our lines ({_edge_word(ms['home'])}) and report."
            game.msg("You've seen what you came to see. Now get home alive.", "good")
            game.update_orders(force=True)
        elif ms["stage"] == "return" and friendly_ground:
            ms["reported_positions"] = dict(ms["observations"])
            done(f"At the rally post, you report {len(ms['observations'])} enemy positions your patrol observed.", 8)
    elif k == "raid":
        if ms["stage"] == "destroy":
            from . import demolition
            if demolition.achieved(game, ms):
                demolition.disable_hq(game, ms)
                ms["stage"] = "exfil"
                ms["text"] = f"It's done. Get out - {_edge_word(ms['home'])}, back toward our lines."
                game.msg("The briefed target has been put out of action. Return to the rally post.", "good")
                game.update_orders(force=True)
        elif ms["stage"] == "exfil" and friendly_ground:
            done("You reach the rally post and report the destruction of the raid's target.", 10)
    elif k == "agent" and ms.get("task") not in (None, "steal_plans"):
        from .agents import update as agent_update
        agent_update(game, ms, done, friendly_ground, here)
    elif k == "agent":
        has = any(getattr(i, "iid", None) == ms["doc"] for i in p.inv)
        if ms["stage"] == "steal" and has:
            ms["stage"] = "home"
            ms["text"] = "You have the plans. Now get them to our side of the front - and to an intelligence officer."
            game.msg("The operation orders. Maps, timings, units. Men will live because of these - if you get "
                     "them home.", "good")
            game.update_orders(force=True)
        elif ms["stage"] == "home" and ms.get("documents_delivered"):
            done("The captured operation orders have been handed to friendly staff for intelligence review.", 14)
            from .logistics import _enemy_plan
            plan = _enemy_plan(game, side)
            if plan:
                game.msg(f"Intelligence: the plans {plan}", "radio")
    elif k == "evader":
        if friendly_ground:
            done("You reach the friendly post and identify yourself to its staff. Your escape is reported.", 2)
    elif k == "partisans":
        if ms["stage"] == "wait" and game.turn >= ms["convoy_turn"]:
            _spawn_convoy(game, ms)
            ms["stage"] = "ambush"
            game.msg("Engines on the road - the convoy is coming.", "warn")
        elif ms["stage"] == "ambush":
            targets = [evidence.entity(game, vid, vehicles=True) for vid in ms.get("convoy", [])]
            dead = sum(1 for v in targets if v is not None and v.dead)
            if dead >= ms["need"]:
                ms["stage"] = "vanish"
                ms["until"] = game.turn + 240
                ms["withdraw_world"] = evidence.world_pos(game, p)
                ms["text"] = "Enough. Melt away into the woods before their reaction force arrives."
                game.msg("Trucks burning on the road. Now go, before they come.", "good")
                game.update_orders(force=True)
        elif ms["stage"] == "vanish":
            enemy_near = any(a.side != side and a.active and max(abs(a.x - p.x), abs(a.y - p.y)) < 20
                             for a in game.actors)
            if not enemy_near and evidence.clear_of_target(game, ms, 40) and game.map.conceal[p.x, p.y] >= 25:
                done("Your convoy targets are destroyed. You break contact and reach cover away from the ambush.", 8)
    elif k == "breakout":
        if friendly_ground:
            arrived, dead, missing = evidence.team_at_rally(game, ms)
            ms["accounted"] = dict(arrived=arrived, dead=dead, missing=missing)
            if missing:
                text = f"At the rally post: {len(arrived)} arrived, {len(dead)} killed, {len(missing)} still missing. " \
                       "Your group's withdrawal is not complete. Regroup or recover the missing men."
                if ms["text"] != text:
                    ms["text"] = text
                    game.msg(text, "warn")
                    game.update_orders(force=True)
            else:
                done(f"The rally post accounts for your group: {len(arrived)} reached friendly lines; "
                     f"{len(dead)} were killed. " + ("You are the only survivor." if len(arrived) == 1 else
                     "The surviving group has been recovered."), 2 if len(arrived) == 1 else 6)
    elif k == "rearguard":
        if ms["stage"] == "hold" and evidence.holding(game, ms, mission_objectives(game) if here else []):
            ms["stage"] = "withdraw"
            ms["text"] = "Your ordered holding interval is complete. Bring the group back to the rally post."
            game.msg(ms["text"], "good")
            game.update_orders(force=True)
        elif ms["stage"] == "withdraw" and friendly_ground:
            arrived, dead, missing = evidence.team_at_rally(game, ms)
            if not missing:
                done(f"After holding the assigned ground, {len(arrived)} of your group reach the rally post; "
                     f"{len(dead)} were killed.", 6)
    elif k == "sniper":
        if len(ms["confirmed_targets"]) >= ms["need"]:
            done(f"You have put {len(ms['confirmed_targets'])} enemy leaders or weapon specialists out of action.", 8)
    elif k == "enlist":
        from . import enlist
        enlist.tick(game, ms, done)
    elif k == "hold":
        objs = mission_objectives(game)
        if evidence.holding(game, ms, objs if here else []):
            if ms.get("arc") == "hold_then" and ms["stage"] == "hold":
                ms["stage"] = "counter"
                ms["until"] = game.turn + game.rng.randint(180, 420)
                ms["text"] = ("They're not done. Hold the ground while they come back at you - "
                              f"{ms['until'] - game.turn}s.")
                game.msg("Movement on their side: they're forming up to retake this. Hold on.", "warn")
                game.update_orders(force=True)
            elif ms["stage"] != "counter" or game.turn >= ms["until"]:     # (the second act runs its time too)
                done("Your ordered holding interval is complete. The assigned objectives remain in friendly hands.", 6)
    elif k == "take":
        objs = mission_objectives(game)
        armour = [evidence.entity(game, vid, vehicles=True) for vid in ms.get("armour_targets", [])]
        defeated = all(v is not None and (v.dead or v.abandoned or v.side == side) for v in armour)
        mine = [a for a in game.actors if a.side == side and a.active]
        worn = len(mine) <= max(2, (game.initial_strength.get(side, len(mine)) or len(mine)) * 0.45)
        won = defeated and ((bool(armour) and not ms.get("capture_required", True)) or (bool(objs) and all(o.owner == side for o in objs)))
        # (not yet won: with no armour briefed 'defeated' is true from the start, and the branch never came)
        if ms.get("arc") == "withdraw_branch" and ms["stage"] == "take" and worn and here and not won:
            ms["stage"] = "withdraw"
            ms["arc_home"] = game.home_edge(side)
            ms["text"] = "Too few of you left to hold it. Break contact and get back to our line."
            game.msg(ms["text"], "warn")
            game.update_orders(force=True)
        elif ms["stage"] == "withdraw":
            if friendly_ground:
                done("The objectives could not be held. What is left of the force is back on friendly ground.", 3)
        elif here and won:
            if ms.get("arc") == "hold_then" and ms["stage"] != "hold":
                ms["stage"] = "hold"
                ms["until"] = game.turn + (ms.get("hold_for") or game.rng.randint(180, 360))
                ms["text"] = "The ground is yours. Now hold it - they will come back for it."
                game.msg("Take a breather and get your head down. This is where they'll counter-attack.", "warn")
                game.update_orders(force=True)
            elif ms["stage"] != "hold" or game.turn >= ms["until"]:
                # (holding is entered once and runs out: it used to start again at every look, and never end)
                done("The briefed objectives are held by friendly forces." +
                     (" The identified enemy armour has been put out of action." if armour else ""),
                     6 if ms["capture_required"] or armour else 0)
        elif ms["stage"] == "hold" and here:
            ms["stage"] = "take"
            ms["text"] = "They have it back. Take the ground again."
            game.msg(ms["text"], "warn")
            game.update_orders(force=True)


def _spawn_convoy(game, ms):
    """Trucks and an escort, down the road from one edge toward the other."""
    from .ai import Order
    from .spawn import make_vehicle_squad, pick_nation
    rng = game.rng
    m = game.map
    enemy = other_side(game.player.side)
    nat = pick_nation(game, enemy)
    getattr(m, "roads", None) or []
    e0, e1 = rng.choice([("W", "E"), ("E", "W"), ("N", "S"), ("S", "N")])
    from .spawn import arrival_point
    ids = []
    for cls in ("truck", "truck", "ht" if game.theatre["armor"].get(enemy, 0) > 0.2 else "truck"):
        x, y = arrival_point(game, e0, rng, depth=(1, 2))
        sq = make_vehicle_squad(game, enemy, nat, cls, x, y, 1, edge=e0)
        if sq is None:
            continue
        tx, ty = arrival_point(game, e1, rng, depth=(0, 1))
        sq.order = Order("move", target=(tx, ty), issued=game.turn)
        sq.no_count = True
        info = dict(kind="ammunition" if cls == "truck" else "armour", side=enemy, to=e1, n=len(sq.vehicles),
                    lost=0, cargo="supplies", dest="the front", start=game.turn, sq=sq.id)
        sq.__dict__["convoy"] = info              # (a column on the road keeps to it: the commander leaves it be)
        for v in sq.vehicles:
            v.ai["convoy"] = info                 # (burn it, and their front goes short: rear.py)
        ids += [v.id for v in sq.vehicles]
    ms["convoy"] = ids


def mission_line(game) -> str | None:
    ms = game.__dict__.get("mission")
    if not ms:
        return None
    if ms.get("stage") in ("done", "failed", "cancelled"):
        return None
    return ms.get("text")


def mission_objectives(game):
    """The objectives actually briefed, independent of the moving map's extent."""
    ms = game.__dict__.get('mission') or {}
    landscape = game.__dict__.get('landscape')
    if landscape is None or landscape.frame is not game.map:
        return game.map.objectives
    start = ms.get('_start_sector',game.sector)
    canonical = landscape.preload(game,(start.x,start.y))
    targets = ms.setdefault('briefed_objectives', [ob.__dict__.get('_world_pos',
        (start.x*landscape.w+ob.x,start.y*landscape.h+ob.y)) for ob in canonical.objectives])
    return [ob for ob in canonical.objectives if ob.__dict__.get('_world_pos',
        (start.x*landscape.w+ob.x,start.y*landscape.h+ob.y)) in targets]


def mission_point(game):
    """A briefed destination for the current stage, never an unrelated squad objective.

    Search missions point to the briefed area, never a hidden man's live position.
    """
    ms = game.__dict__.get("mission") or {}
    if not mission_line(game) or game.map is None:
        return None
    p, m = game.player, game.map
    from .orders import exit_point
    kind, stage = ms.get("kind"), ms.get("stage")
    going_home = stage in ("return", "exfil", "home", "withdraw", "away", "out") or kind in ("evader", "breakout")
    if going_home:
        if kind == "agent" and stage == "away":
            return None                  # break contact and relocate; an edge is not an extraction
        if kind == "agent" and stage == "home" and ms.get("doc"):
            from .contacts import entry
            delivery = entry(game)
            if delivery:
                return delivery["point"]
        from .mission_evidence import rally_point
        return rally_point(game, ms)
    if stage in ('plant', 'destroy') and (kind == 'raid' or ms.get('task') == 'sabotage'):
        from .demolition import point
        target = point(game, ms)
        if target is not None:
            # (the briefing's words are the order; the arrow names the place)
            return target[0], target[1], "The nearest briefed target"
    start = ms.get("_start_sector", game.sector)
    if game.sector is not start:
        from .base import _next_edge
        edge = _next_edge(game, (start.x, start.y))
        if edge:
            x, y = exit_point(game, edge)
            return x, y, "Return to the mission sector"
        return None
    if kind == "enlist":
        if stage == "issue":
            pts = [xy for xy, its in m.items.items() if its and max(abs(xy[0] - p.x), abs(xy[1] - p.y)) <= 20]
            if pts:
                pt = min(pts, key=lambda xy: abs(xy[0] - p.x) + abs(xy[1] - p.y))
                return int(pt[0]), int(pt[1]), "Draw your kit from the stores table"
            return None
        if stage == "range" and ms.get("board"):
            bx, by = ms["board"]
            return int(bx), int(by), "Zero your rifle at the board"
        if stage == "report":
            nco = next((a for a in game.actors if a.id == ms.get("nco") and a.alive), None)
            if nco is not None:
                return int(nco.x), int(nco.y), f"Report to {nco.rank_short} {nco.last_name}"
        if stage in ("patrol", "contact") and ms.get("patrol"):
            px, py = ms["patrol"]
            return int(px), int(py), "Hold the hedge line" if stage == "contact" else "Patrol along the hedge"
        return None
    if kind in ("take", "hold", "rearguard"):
        objs = [o for o in mission_objectives(game) if kind != "take" or o.owner != p.side]
        if not objs:
            return None
        # A leader may choose which of the briefed objectives to tackle; he cannot change the mission.
        sq = p.squad
        if sq is not None and not sq.player_led and sq.leader is not None and sq.leader is not p:
            # A man in the ranks goes where his section goes: its objective, its flank, its reserve
            # position. (The arrow used to send him alone at the nearest enemy ground while the section
            # held, and his sergeant then called him back.)
            from .orders import squad_words
            w = squad_words(game, sq)
            if w["point"] is not None and sq.order.kind not in ("retreat", "resupply"):
                return w["point"]
        i = sq.order.obj if sq is not None else None
        chosen = m.objectives[i] if i is not None and 0 <= i < len(m.objectives) else None
        ob = chosen if (chosen is not None and chosen in objs) else min(objs, key=lambda o: abs(o.x - p.x) + abs(o.y - p.y))
        landscape = game.__dict__.get('landscape')
        world = ob.__dict__.get('_world_pos')
        point = (world[0]-landscape.origin[0],world[1]-landscape.origin[1]) if landscape and world else ob.pos
        return *point, f"{'Take' if kind == 'take' else 'Hold'} {ob.name}"
    rec = ms.get("rec")
    if rec and kind in ("raid", "agent") and stage in ("destroy", "steal", "plant"):
        x, y, w, h = rec["rect"]
        return x + w // 2, y + h // 2, "Briefed mission target"
    if stage == "plant" and "tx" in ms:
        return ms["tx"], ms["ty"], "Sabotage target"
    if stage in ("dz", "collect") and ms.get("dz"):
        return *ms["dz"][:2], "Collect the dropped stores" if stage == "collect" else "Drop zone"
    if kind == "agent" and stage in ("find", "kill", "photo", "send"):
        from .leads import point
        return point(game, ms)
    return None


# ====================================================================== the air force and the navy

STATION = {"fighter_pilot": "pilot", "bomber_pilot": "pilot", "pilot": "pilot", "bombardier": "bombardier",
           "air_gunner": "tail gunner", "sailor": "aa gun", "petty_officer": "main battery", "deck_officer": "bridge",
           "ship_captain": "bridge", "sub_commander": "bridge", "admiral": "bridge"}
AIR_FOR_ROLE = {"fighter_pilot": ["sweep", "intercept", "escort", "recon", "attack"],
                "bomber_pilot": ["strategic", "dive", "torpedo", "attack", "resupply"], "bombardier": ["strategic"],
                "air_gunner": ["strategic", "dive", "torpedo"]}
SEA_FOR_ROLE = {"sub_commander": ["sub"], "admiral": ["carrier", "surface"], "ship_captain": ["surface", "convoy",
                                                                                              "bombard", "carrier"],
                "sailor": ["surface", "convoy", "carrier", "bombard"], "petty_officer": ["surface", "convoy", "bombard"],
                "deck_officer": ["surface", "convoy", "bombard", "carrier"]}


def pick_service_mission(game, service, role):
    from .skysea_missions import eligible_air, eligible_sea
    rng = game.rng
    from .berths import missions_for_choice
    fits = missions_for_choice(game, service)       # the ship or aircraft he asked for decides what he's sent on
    if service == "air":
        kinds = [k for k in AIR_FOR_ROLE.get(role, ["sweep", "intercept", "escort", "strategic"]) if eligible_air(game, k)]
        if fits is not None:
            kinds = [k for k in kinds if k in fits] or [k for k in fits if eligible_air(game, k)]
        return ("air:" + rng.choice(kinds)) if kinds else None
    kinds = [k for k in SEA_FOR_ROLE.get(role, ["surface", "convoy"]) if eligible_sea(game, k)]
    if fits is not None:
        kinds = [k for k in kinds if k in fits] or [k for k in fits if eligible_sea(game, k)]
    return ("sea:" + rng.choice(kinds)) if kinds else None


def _launch_service(game, sid, notes):
    from .skysea_missions import AIR_MISSIONS, SEA_MISSIONS, eligible_air, eligible_sea, launch_air, put_to_sea
    p = game.player
    kind = sid[4:]
    station = STATION.get(p.role, "pilot" if sid.startswith("air:") else "bridge")
    if sid.startswith("air:"):
        if not eligible_air(game, kind):
            alt = pick_service_mission(game, "air", p.role)
            if alt is None:
                notes.append("There are no aircraft here for you. You wait on the ground.")
                return
            kind = alt[4:]
        from .data.special import SPECIAL
        at_id = SPECIAL.get(p.__dict__.get("unit_type"), {}).get("aircraft")
        from .data.vehicles import AIRCRAFT
        if at_id not in AIRCRAFT:
            at_id = None
        from . import berths
        asked = berths.chosen_aircraft(game) if at_id is None else None
        seat = None
        if asked is not None:
            # the aircraft he asked for in the creator - on a mission she flies - and the seat, if he named one
            at_id = asked.id
            if kind not in berths.air_missions(asked, p.nation, game.year):
                alt = pick_service_mission(game, "air", p.role)
                if alt is not None:
                    kind = alt[4:]
                    game.scenario = alt
        if at_id is not None and game.setup.get("station") in berths.seats(AIRCRAFT[at_id]):
            seat = station = game.setup["station"]
        ss = launch_air(game, kind, at_id=at_id, station=station)
        if ss is not None and seat is not None:
            ss.station = seat                  # (navigator, co-pilot, radio: seats in the fuselage, not in the fight)
        if p.__dict__.get("unit_type") == "night_witches" and not game.is_night():
            h = game.hour_float()
            _start_later(game, int(((23.0 - h) % 24) * 3600))
        if ss is None:
            notes.append("There is nothing here for you to fly.")
            return
        if seat is None and station not in [c["station"] for c in ss.player_plane.crew]:
            ss.station = next((c["station"] for c in ss.player_plane.crew if c.get("turret")), "pilot")
        notes.append(f"You're airborne in a {ss.player_plane.name} ({ss.station}). {AIR_MISSIONS[kind]}")
        # a crew of several: you're one of them, in the fuselage (aboard.py); a fighter pilot flies alone
        from . import aboard as AB
        if AB.multi_crew(ss.player_plane):
            AB.board_plane(game, ss.player_plane)
    else:
        if not eligible_sea(game, kind):
            alt = pick_service_mission(game, "navy", p.role)
            if alt is None:
                notes.append("No ship of your navy is anywhere near. You wait on the beach.")
                return
            kind = alt[4:]
        sid_ship = None
        from .data.ships import available
        from . import berths
        asked = berths.chosen_ship(game)
        post = None
        if asked is not None:
            # the ship he asked for in the creator, on a mission she is sent on, at the post he named
            sid_ship = asked["id"]
            if kind not in berths.ship_missions(asked["cls"]):
                alt = pick_service_mission(game, "navy", p.role)
                if alt is not None:
                    kind = alt[4:]
                    game.scenario = alt
            if game.setup.get("station") in [k[0] for k in berths.ship_posts(sid_ship, p.nation)]:
                post = game.setup["station"]
        want = berths.ROLE_HULLS.get(p.role) if asked is None else None
        if want:
            opts = available(p.nation, game.year, want)
            if opts:
                sid_ship = game.rng.choice(opts)["id"]
        ss = put_to_sea(game, kind, sid=sid_ship, station=station)
        if ss is None:
            notes.append("There's no sea here to put to.")
            return
        ss.player_ship.ai["auto_fire"] = True
        notes.append(f"You're aboard {ss.player_ship.name} ({ss.player_ship.st['name']}). {SEA_MISSIONS[kind]}")
        # you're a man on her deck, not the ship itself: go aboard (aboard.py)
        from . import aboard as AB
        AB.board_ship(game, ss.player_ship, post)
        ss.station = "deck"
        from . import shipboard as SB
        notes.append(SB.station_words(game))
    game.mission = None


# ============================================================================ the approach and the way back
def _nearest_enemy_objective(game):
    p = game.player
    m = game.map
    best, bd = None, None
    for o in m.objectives:
        if o.owner == p.side:
            continue
        d = max(abs(o.x - p.x), abs(o.y - p.y))
        if bd is None or d < bd:
            best, bd = o, d
    if best is not None:
        return best.x, best.y
    return m.w // 2, m.h // 2


def approaches(game, n=3) -> list:
    """Two or three ways up: behind cover, along the dead ground, by the lane.  Real ground only."""
    import math
    from .senses import direction_word
    p = game.player
    m = game.map
    tx, ty = _nearest_enemy_objective(game)
    dx, dy = tx - p.x, ty - p.y
    d = max(1.0, math.hypot(dx, dy))
    ux, uy = dx / d, dy / d
    cands = []
    for step in (10, 16, 22, 28):
        for side in (0, -1, 1):
            x = int(round(p.x + ux * step - uy * side * 7))
            y = int(round(p.y + uy * step + ux * side * 7))
            if not m.in_bounds(x, y) or not m.walk[x, y] or m.water[x, y] >= 1:
                continue
            if (x, y) in game.soldier_at or (x, y) in game.vehicle_at:
                continue
            cover = m.pos_cover[x, y]
            conce = m.conceal[x, y]
            tile = m.tile(x, y)
            label = ("dead ground" if conce >= 50 else tile.name.lower() if cover >= 30
                     else "open" if side == 0 else f"{direction_word(x - p.x, y - p.y)} side")
            cands.append((cover * 0.7 + conce * 0.5 + (6 if side else 0), (x, y), label))
    cands.sort(key=lambda c: -c[0])
    out = []
    for score, pos, label in cands:
        if any(max(abs(pos[0] - q[1][0]), abs(pos[1] - q[1][1])) < 6 for q in out):
            continue
        where = direction_word(pos[0] - p.x, pos[1] - p.y)
        if where not in label.upper():
            label = f"{label} ({where})"           # two pieces of dead ground still read differently
        out.append((label, pos))
        if len(out) >= n:
            break
    return out


def take_approach(game, i):
    """Move the player and the men with him to the chosen way in - before a shot is fired."""
    p = game.player
    opts = game.__dict__.get("approaches") or approaches(game)
    if not (0 <= i < len(opts)):
        return False
    x, y = opts[i][1]
    m = game.map
    if not m.in_bounds(x, y) or not m.walk[x, y]:
        return False
    m.visible[x, y] = True
    if hasattr(m, "update_see"):
        m.update_see()
    from .spawn import place
    game.remove_actor(p)
    place(game, p, x, y, 2)
    p.x, p.y = x, y
    if p.squad is not None:
        for j, a in enumerate(p.squad.members):
            if a is p or not a.active or a.downed:
                continue
            ax = x + ((j % 3) - 1)
            ay = y + 1 + (j // 3) % 2
            if m.in_bounds(ax, ay) and m.walk[ax, ay] and (ax, ay) not in game.soldier_at:
                game.remove_actor(a)
                place(game, a, ax, ay, 1)
    game.player_fov()
    game.approach_taken = (opts[i][0], (x, y))
    return True


def briefing_help(game) -> list:
    """What a section is told before it stands to: where the aid is, which way is back, and the ways up."""
    p = game.player
    if game.scenario == "drill" or p.squad is None:
        return []
    from .medical import aid_posts
    from .senses import direction_word
    out = []
    posts = aid_posts(game, p.side)
    if posts:
        x, y, _r = min(posts, key=lambda r: max(abs(r[0] - p.x), abs(r[1] - p.y)))
        out.append(f"The aid post is {direction_word(x - p.x, y - p.y)}, about "
                   f"{int(max(abs(x - p.x), abs(y - p.y)) * 2.2 / 10) * 10 or 10} yards. B puts a dressing on; "
                   f"Y shouts for a medic.")
    else:
        out.append("No aid post is marked here. B puts a dressing on; Y shouts for a medic.")
    home = game.home_edge(p.side)
    if home:
        out.append(f"Home is {_edge_word(home)}. If it goes wrong, fall back that way and rally.")
    opts = approaches(game)
    game.approaches = opts
    if opts:
        out.append("Ways up, before a shot is fired:")
        for i, (label, _pos) in enumerate(opts):
            out.append(f"  {i + 1}. the {label}")
        out.append("Choose one now, or Enter to start where you stand.")
    return out
