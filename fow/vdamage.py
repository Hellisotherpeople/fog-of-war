"""What a vehicle is made of, what a hit does to it, and what breaking each part costs.

A vehicle isn't a bag of hit points.  It is running gear, an engine, a radiator and a transmission
that move it; a gun, a sight, a turret ring and its traverse that fight it; machine guns; periscopes
it sees by; a radio that ties it to everyone else; fuel and ammunition that can burn it; and the men
in its seats.  Its "hp" is only a figure worked out from all of that (health, below) for whoever
wants one number.

One hit is a small story (resolve): where it struck - which plate, at what angle (vlayout.strike) -
whether it got through, and if it did, what lay along its path inside: this man, that rack, the
gearbox.  Each broken thing takes away its own work and nothing else:

- a thrown track or a smashed transmission: it can't move - but it can still shoot;
- a dead engine: it can't move, and without power the turret is cranked round by hand;
- a holed radiator: the engine runs hot, then rough, then seizes if it is driven on;
- a jammed turret ring: the gun points where it pointed, and the hull has to swing to aim it;
- a shot-away traverse: the turret turns, by hand, slowly;
- a smashed sight: the gunner lays over the barrel; smashed periscopes: buttoned up, half blind;
- a damaged gun fires wild, loads slowly, and may give way when it's fired; a knocked-out one is done;
- a dead radio: orders come by flag and shout, and there's no calling for anything;
- holed fuel tanks leak the fuel away and feed any fire; a hit in the racks may burn, or go up.

Rounds that don't get in still matter: a track broken, a periscope head shot off, the aerial gone,
flakes of the plate's inner face sprayed round the compartment, a hatch jammed, a crew shaken.

Fire takes time.  A small fire (stage 1) can be fought with the extinguisher or may go out; if it
takes hold (stage 2) the crew gets out by the hatches it can reach, and some time later - half a
minute, two minutes - the ammunition cooks off and the tank is a burnt-out hulk, or the turret goes
up in the air.

Each part is 2 (working), 1 (damaged: it works, badly) or 0 (knocked out).  A crewman hit in his
seat leaves it empty until the others shift round to cover it (crew.manned); a wounded one stays at
his work, slower.
"""
from __future__ import annotations

from . import vlayout as L

OK, DAMAGED, OUT = 2, 1, 0

WHEELED = ("truck", "car", "armcar")
ARMOURED = ("tank", "ltank", "tankette", "td", "spg", "armcar", "halftrack", "amtrac")


def parts_for(vt) -> dict:
    p = {}
    boat = vt.vtype == "lc"
    if vt.speed and not vt.static:
        if not boat:
            p["tracks"] = OK
        p["engine"] = OK
        p["transmission"] = OK
        p["fuel"] = OK
        if not boat:
            p["radiator"] = OK
    if vt.main:
        p["gun"] = OK
        p["sight"] = OK
        if vt.turret and not vt.static:
            p["turret"] = OK
            if vt.vtype in ("tank", "td", "spg"):
                p["traverse"] = OK
    if vt.main or (vt.vtype in ARMOURED and not vt.open_top):
        p["optics"] = OK
    for i in range(len(vt.mgs or ())):
        p[f"mg{i}"] = OK
    if vt.vtype in ARMOURED:
        p["radio"] = OK
    if vt.ap or vt.he:
        p["ammo"] = OK
    return p


def upgrade_parts(v):
    """A vehicle from an older save: the parts it has since been given, in the state of the part they were
    split from (a sight as good as the periscopes were, a traverse as good as the ring)."""
    want = parts_for(v.vt)
    have = v.parts
    for k in want:
        if k not in have:
            have[k] = have.get({"sight": "optics", "traverse": "turret", "radiator": "engine"}.get(k), OK)


def state(v, part) -> int:
    return v.parts.get(part, OK)


def rec(v) -> dict:
    """The rest of what has happened to it (made the first time something does): the fire, the wounded,
    the hatches, the holes in it and what made them, what the crew said."""
    d = v.__dict__.get("dmg")
    if d is None:
        d = v.dmg = {}
    return d


def peek(v) -> dict:
    return v.__dict__.get("dmg") or {}


# ============================================================================ one figure, for whoever wants one
_WEIGHT = {"engine": 2.0, "transmission": 2.0, "tracks": 2.0, "gun": 2.0, "turret": 1.5}


def _parts_frac(v) -> float:
    tot = got = 0.0
    for k, s in v.parts.items():
        w = _WEIGHT.get(k, 1.0)
        tot += w
        got += w * s * 0.5
    return got / tot if tot else 1.0


def health(v) -> float:
    """0 (a wreck) to 1 (as issued): how sound the hull is, marked down for what is broken in it.  The truth
    is the parts; this is for the AI's quick look and the old habit of asking for hp."""
    if v.dead:
        return 0.0
    return max(0.0, 1.0 - v.__dict__.get("struct", 0.0)) * (1.0 - 0.45 * (1.0 - _parts_frac(v)))


def set_health(v, frac):
    """Somebody set hp: the hull takes it (the parts are mended one at a time, by name)."""
    k = 1.0 - 0.45 * (1.0 - _parts_frac(v))
    v.struct = min(1.0, max(0.0, 1.0 - frac / k))


# ============================================================================ what each part does
def can_move(v) -> bool:
    return v.ai.get("fuel", 100) > 0 and state(v, "engine") > OUT and state(v, "transmission") > OUT and state(v, "tracks") > OUT


def move_mult(v) -> float:
    """Damaged, not broken: an engine running rough, a gearbox stuck in low, a bent road wheel, a driver
    working the sticks with one arm."""
    m = 1.0
    if state(v, "engine") == DAMAGED:
        m *= 1.6
    if state(v, "transmission") == DAMAGED:
        m *= 1.4
    if state(v, "tracks") == DAMAGED:
        m *= 1.5
    if "driver" in (peek(v).get("wounded") or ()):
        m *= 1.25
    return m


def stalls(game, v) -> bool:
    """A damaged engine, asked to pull: now and then it dies and has to be started again."""
    if state(v, "engine") != DAMAGED or game.rng.random() >= 0.07:
        return False
    if _mine(game, v):
        _crew_say(game, v, "driver", "She's stalled! Starting her again.")
    return True


def turreted(vt) -> bool:
    """A gun that swings in its own turret: tanks, armoured cars, tankettes, open-topped tank destroyers and the
    quad AA mount.  (Trucks and half-tracks leave vt.turret set for a pintle gun that is drawn with the hull.)"""
    return bool(vt.turret) and not vt.static and (vt.main is not None or vt.aa or
                                                  vt.vtype in ("tank", "ltank", "tankette", "armcar"))


def traverse(v) -> str:
    """How the gun is swung: 'power', 'hand' (a dead engine, a damaged ring, the traverse gear shot away) or
    'jammed'.  Turretless guns and gun shields are 'hull'; a machine-gun turret (it has no ring to damage)
    always turns."""
    if "turret" not in v.parts:
        return "power" if turreted(v.vt) else "hull"
    t = state(v, "turret")
    if t == OUT or peek(v).get("turret_off"):
        return "jammed"
    if t == DAMAGED or state(v, "engine") == OUT or state(v, "traverse") < OK:
        return "hand"
    return "power"


HAND_TRAVERSE = 300               # moves to crank the turret an eighth of the way round


def turret_turns(v) -> bool:
    """Does the gun turn independently of the hull?"""
    return traverse(v) in ("power", "hand")


def fumes(v, turn) -> bool:
    """Smoke and cordite fumes in the fighting compartment, for a little while after something comes in."""
    return peek(v).get("fumes", -1) > turn


def gun_disp(v) -> float:
    """Extra spread (degrees) from a damaged gun, a damaged sight, a gunner who is hurt."""
    d = 0.0
    if state(v, "gun") == DAMAGED:
        d += 1.2
    o = state(v, "sight" if "sight" in v.parts else "optics")
    if o == DAMAGED:
        d += 0.8
    elif o == OUT:
        d += 2.5                                   # (laying over the barrel: about half as likely to hit)
    if "gunner" in (peek(v).get("wounded") or ()):
        d += 0.5
    return d


def reload_mult(v) -> float:
    from .crew import is_manned
    loaders = v.vt.get("loaders", 1)
    handling = 1.5 if loaders > 1 and not (is_manned(v, "loader") and is_manned(v, "loader2")) else 1.0
    if "loader" in (peek(v).get("wounded") or ()):
        handling *= 1.4
    return handling * (1.3 if state(v, "gun") == DAMAGED else 1.0)


def optics_mult(v, turn=None) -> float:
    m = {OK: 1.0, DAMAGED: 0.75, OUT: 0.5}[state(v, "optics")]
    f = peek(v).get("fumes")
    if f is not None and (turn is None or f > turn) and v.buttoned:
        m *= 0.6                                   # (smoke inside: eyes streaming at the periscope)
    return m


def mg_ok(v, i) -> bool:
    return state(v, f"mg{i}") > OUT


def has_radio(game, v) -> bool:
    """A set fitted (command.vehicle_has_radio: early Soviet, Japanese and French tanks mostly had none),
    and not shot to pieces."""
    from .command import vehicle_has_radio
    return vehicle_has_radio(game, v)


def fire_strain(game, v) -> bool:
    """A damaged gun, fired: the recoil gear may give way for good.  True if this round finished it."""
    if state(v, "gun") != DAMAGED or game.rng.random() >= 0.05:
        return False
    v.parts["gun"] = OUT
    if _mine(game, v):
        _crew_say(game, v, "gunner", "She's run back and stayed back - the gun's finished!")
    elif game.can_see(v.x, v.y):
        game.msg(f"{game.name_of_vehicle(v).capitalize()}'s gun stays back at full recoil.", "combat", v.pos)
    return True


# ============================================================================ mending
# who can mend it and where: the crew with what is on the tank; fitters with their lorry; a workshop with a
# crane; or nobody (a burnt-out hull is scrap)
REPAIR = {
    "tracks": "crew", "optics": "crew", "sight": "fitters", "mg": "crew", "radio": "fitters", "fuel": "fitters",
    "radiator": "fitters", "engine": "fitters", "traverse": "fitters", "gun": "workshop", "turret": "workshop",
    "transmission": "workshop", "ammo": "crew",
}


def repairable(v, part) -> str:
    """'crew', 'fitters', 'workshop' or 'never'."""
    d = peek(v)
    if v.dead or d.get("burnt") or d.get("turret_off") and part in ("turret", "traverse", "gun", "sight"):
        return "never"
    return REPAIR.get("mg" if part.startswith("mg") else part, "fitters")


def repair(v, part):
    if v.parts.get(part, OK) < OK:
        m = rec(v).setdefault("mended", [])
        if part not in m:
            m.append(part)
    v.parts[part] = OK
    if part == "engine":
        peek(v).pop("heat", None)


# ============================================================================ words
PART_NAME = {"tracks": "tracks", "engine": "engine", "transmission": "transmission", "gun": "main gun",
             "turret": "turret ring", "optics": "sights and periscopes", "radio": "radio", "fuel": "fuel tanks",
             "ammo": "ammunition racks", "radiator": "radiator", "sight": "gun sight", "traverse": "power traverse"}
BROKEN = {
    "tracks": ("running gear damaged", "a track broken - immobilised"),
    "engine": ("engine running rough", "engine dead"),
    "transmission": ("stuck in low gear", "transmission smashed - immobilised"),
    "gun": ("gun damaged - fires wild", "gun knocked out"),
    "turret": ("turret cranked by hand", "turret jammed"),
    "traverse": ("traverse damaged - hand crank", "traverse shot away - hand crank"),
    "optics": ("sights cracked", "sights smashed"),
    "sight": ("gun sight cracked", "gun sight smashed"),
    "radio": ("aerial shot away", "radio dead"),
    "radiator": ("radiator leaking", "radiator holed"),
    "fuel": ("fuel tank holed", "fuel tanks ripped open"),
    "ammo": ("ammunition racks hit", "ammunition racks wrecked"),
}
ORDER = ("tracks", "engine", "transmission", "radiator", "gun", "turret", "traverse", "sight", "optics", "radio",
         "fuel", "ammo")


def part_name(v, part) -> str:
    if part == "tracks":
        return "wheels" if v.vt.vtype in WHEELED else "running gear" if v.vt.vtype == "halftrack" else "tracks"
    if part.startswith("mg"):
        from .data.items import ITEMS
        i = int(part[2:])
        mgs = v.vt.mgs or ()
        nm = ITEMS[mgs[i]].name if i < len(mgs) and mgs[i] in ITEMS else "machine gun"
        from .crew import _mg_station
        where = {"gunner": "coaxial" if v.vt.main else ""}.get(_mg_station(v.vt, i), "bow" if v.vt.main else "hull")
        return f"{where} {nm}".strip()
    return PART_NAME.get(part, part)


def broken_word(v, part) -> str | None:
    s = state(v, part)
    if s == OK:
        return None
    if part.startswith("mg"):
        return f"{part_name(v, part)} out" if s == OUT else f"{part_name(v, part)} damaged"
    words = BROKEN.get(part)
    if words is None:
        return f"{part_name(v, part)} damaged"
    w = words[1 if s == OUT else 0]
    if part == "tracks" and v.vt.vtype in WHEELED:
        w = w.replace("a track broken", "a wheel shot off").replace("running gear", "wheels")
    return w


def damage_list(v) -> list[str]:
    out = [w for p in ORDER if p in v.parts and (w := broken_word(v, p))]
    out += [w for p in sorted(v.parts) if p.startswith("mg") and (w := broken_word(v, p))]
    return out


def fire_stage(v) -> int:
    """0 not burning; 1 a fire that can still be fought; 2 it has hold of her; 3 burnt out."""
    d = peek(v)
    f = d.get("fire")
    if f:
        return f["stage"]
    if d.get("burnt"):
        return 3
    return 1 if v.burning else 0


def visible_damage(v) -> list[str]:
    """What you can see of it from outside: a track lying off, a gun barrel split, smoke, flames, holes,
    open hatches.  Nothing here is what only the crew would know."""
    d = peek(v)
    out = []
    if d.get("turret_off"):
        out.append("turret blown off")
    if state(v, "tracks") == OUT:
        out.append("a wheel shot off" if v.vt.vtype in WHEELED else "a track lying off")
    if state(v, "gun") == OUT and not d.get("turret_off"):
        out.append("gun barrel wrecked")
    st = fire_stage(v)
    if st >= 3:
        out.append("burnt out")
    elif st == 2:
        out.append("burning fiercely")
    elif st == 1:
        out.append("burning")
    elif (state(v, "engine") < OK or state(v, "radiator") < OK) and v.ai.get("smoking", 0) > 0:
        out.append("smoke from the engine deck")
    holes = v.ai.get("holes", 0)
    if holes:
        out.append(f"holed{' ' + str(holes) + ' times' if holes > 1 else ''}")
    if d.get("bailed") or v.abandoned and not _closed(v):
        out.append("hatches open, crew gone")
    return out


def far_damage(v) -> list[str]:
    """... and from too far to count holes: the fire, and a turret that isn't there."""
    return [w for w in visible_damage(v) if w.startswith("burn") or w == "turret blown off"]


def _closed(v) -> bool:
    """Knocked out with nobody seen leaving: from outside it is only a tank that has stopped."""
    return bool(peek(v).get("silent"))


def looks_dead(v) -> bool:
    """Would a man watching it call it finished?  Wrecked, burning hard, its turret off, its crew seen going."""
    d = peek(v)
    return v.dead or fire_stage(v) >= 2 or bool(d.get("turret_off")) or bool(d.get("bailed")) or \
        (v.abandoned and not d.get("silent"))


def hit_words(v) -> str:
    """What the holes in it say: 'penetrated twice through the hull side, once through the turret front'."""
    tally = {}
    for zone, outcome, _k in peek(v).get("hits") or ():
        if outcome == "pen":
            w = L.ZONE_WORD.get(zone, zone)
            tally[w] = tally.get(w, 0) + 1
    if not tally:
        return ""
    times = {1: "once", 2: "twice"}
    bits = [f"{times.get(n, str(n) + ' times')} through the {w}" for w, n in sorted(tally.items(), key=lambda kv: -kv[1])]
    return "penetrated " + ", ".join(bits)


def wreck_words(v) -> list[str]:
    """A knocked-out vehicle, looked over: how it was holed, whether it burned, what was mended since."""
    d = peek(v)
    out = []
    w = hit_words(v)
    if w:
        out.append(w)
    if d.get("turret_off"):
        out.append("its ammunition went up: the turret is off")
    elif d.get("burnt"):
        out.append("burned out")
    elif fire_stage(v):
        out.append("burning")
    k = d.get("killer")
    if k and k.get("source"):
        out.append(f"knocked out by {k['source']}")
    left = d.get("left", 0)
    if left:
        out.append(f"{left} of its crew still inside")
    if d.get("mended"):
        out.append("repaired since: " + ", ".join(part_name(v, p) for p in d["mended"]))
    return out


# ============================================================================ the men in it
SEATS = ("driver", "gunner", "loader", "loader2", "commander", "mg0", "mg1", "mg2", "mg3")


def man_in(v, seat):
    """The soldier in a seat, where he is one (you; a man who climbed in): the others are the crew she came
    with, who are a number until they bail out."""
    if v.player_crewed and v.__dict__.get("player_station") == seat:
        for a in v.crew_actors:
            if a.is_player:
                return a
        return None
    others = [a for a in v.crew_actors if not a.is_player and a.alive and a.vehicle is v]
    if not others:
        return None
    from .crew import manned, stations
    men = manned(v)
    ps = v.__dict__.get("player_station") if v.player_crewed else None
    seats = [s for s in stations(v.vt) if s in men and s != ps]
    if seat in seats:
        i = seats.index(seat)
        if i < len(others):
            return others[i]
    return None


def crew_quality(game, v) -> float:
    """How good the crew she came with is, 0-10 (drawn the first time it matters, as their gunnery is)."""
    q = v.ai.get("gunnery")
    if q is None:
        q = v.ai["gunnery"] = round(game.rng.gauss(5.5, 1.3), 1)
    return q


def crew_skill(game, v, seat, ability="gunnery") -> float:
    """What the man in a seat can do, 0-10: his own skills if he is a soldier (skills.effective), the crew's
    quality if he is one of the crew she came with."""
    a = man_in(v, seat)
    if a is not None:
        try:
            from . import skills
            f = getattr(skills, "effective", None) or getattr(skills, "now", None)
            if f is not None:
                return float(f(a, ability))
        except Exception:
            pass
    return crew_quality(game, v)


def _learn(game, a, skill, amount):
    try:
        from . import skills
        f = getattr(skills, "use", None)
        if f is not None and a is not None and hasattr(a, "body"):
            f(game, a, skill, amount)
    except Exception:
        pass


def _mine(game, v) -> bool:
    p = game.player
    return p is not None and p.vehicle is v


def _crew_say(game, v, seat, text, kind="warn"):
    """A line down the intercom, in the voice of whoever's job it is - if he is there to say it."""
    from .crew import manned, name as seat_name
    from .speechdir import said_in
    text = said_in(game, v.nation, v.side, text)        # (in his own language, and not the same words every time)
    men = manned(v)
    who = seat if seat in men and not (v.player_crewed and v.__dict__.get("player_station") == seat) else None
    if who is None:
        who = next((s for s in ("commander", "gunner", "loader", "driver", "mg1") if s in men and
                    not (v.player_crewed and v.__dict__.get("player_station") == s)), None)
    line = f"{seat_name(v.vt, who)}: '{text}'" if who else text
    log = rec(v).setdefault("log", [])
    log.append((game.turn, line))
    del log[:-12]
    game.msg(line, kind)


def crew_hit(game, v, seat, attacker, source, seen, quiet=False, severity="killed"):
    """A man hit in his seat: you, if it's yours; a soldier, if one sits there; otherwise one of the crew she
    came with - wounded he stays at his work, slower; killed, the seat is empty until the crew shifts."""
    from .combat import hit_actor
    rng = game.rng
    p = game.player
    a = man_in(v, seat)
    if a is not None:
        hit_actor(game, a, rng.uniform(35, 70) if severity == "killed" else rng.uniform(12, 30), "fragment",
                  attacker, source)
        if not a.alive and a in v.crew_actors and not a.is_player:
            v.crew_actors.remove(a)
            v.crew = max(0, v.crew - 1)
            v.__dict__.pop("_manned", None)
            if v.crew <= 0 and not v.player_crewed:
                v.abandoned = True
                rec(v)["silent"] = game.turn
                credit(game, v, attacker, source, "crew killed")
                if v.passengers:
                    game.disembark_all(v)
        return
    from .crew import manned
    if seat not in manned(v) or v.crew <= 0:
        return
    d = rec(v)
    mine = p is not None and p.vehicle is v
    w = d.setdefault("wounded", [])
    if severity != "killed" and seat not in w:
        w.append(seat)
        if mine:
            from .crew import name as seat_name
            game.msg(f"The {seat_name(v.vt, seat).lower()} is hit - he stays at his post.", "warn")
        return
    if seat in w:
        w.remove(seat)
    v.crew -= 1
    d["dead"] = d.get("dead", 0) + 1
    if attacker is not None and hasattr(attacker, "kills"):
        attacker.kills += 1
    so = v.ai.setdefault("seat_out", {})
    so[seat] = game.turn + rng.randint(20, 60)          # dragging him clear, and someone climbing across
    v.__dict__.pop("_manned", None)
    if mine:
        from .crew import name as seat_name
        game.msg(f"The {seat_name(v.vt, seat).lower()} is hit!", "warn")
    elif seen and not quiet and (v.vt.open_top or v.static):
        game.msg(f"A crewman of {game.name_of_vehicle(v)} is hit.", "combat", v.pos)
    if v.crew <= 0 and not v.player_crewed:
        # nobody left to climb out: from outside, a tank that has stopped
        v.abandoned = True
        d["silent"] = game.turn
        credit(game, v, attacker, source, "crew killed")
        if v.passengers:
            game.disembark_all(v)


def random_crew_hit(game, v, attacker, source, seen, quiet=False, severity="killed"):
    """A crewman (or a man riding) hit where they're all in the open: one of the manned seats, at random."""
    from .combat import hit_actor
    from .crew import manned
    rng = game.rng
    if v.passengers and rng.random() < 0.5:
        p = rng.choice(v.passengers)
        hit_actor(game, p, rng.uniform(25, 60), "fragment", attacker, source)
        if not p.alive and p in v.passengers:
            v.passengers.remove(p)
        return
    seats = sorted(manned(v))
    if v.player_crewed and v.player_station and v.player_station not in seats:
        seats.append(v.player_station)
    if not seats:
        return
    crew_hit(game, v, rng.choice(seats), attacker, source, seen, quiet=quiet, severity=severity)


def exposed_hit(game, v, kind, attacker, source, seen) -> bool:
    """A commander with his head out of the hatch, when bullets or splinters are flying round the turret."""
    seat = hatch_user(v)
    if v.buttoned or seat is None:
        return False
    from .crew import manned
    if seat not in manned(v) and not (v.player_crewed and v.player_station == seat):
        return False
    ch = {"bullet": 0.12, "frag": 0.2, "he": 0.3}.get(kind, 0.0)
    if game.rng.random() >= ch:
        return False
    crew_hit(game, v, seat, attacker, source, seen)
    if seen and not _mine(game, v):
        game.msg(f"The man in the hatch of {game.name_of_vehicle(v)} drops out of sight.", "combat", v.pos)
    return True


# ============================================================================ breaking things
SPEAKER = {"tracks": "driver", "engine": "driver", "transmission": "driver", "fuel": "driver", "radiator": "driver",
           "gun": "gunner", "sight": "gunner", "turret": "gunner", "traverse": "gunner", "ammo": "loader",
           "radio": "mg1", "optics": "commander"}


def _crew_shout(part, to, side=None) -> str:
    where = {"L": ", left side", "R": ", right side"}.get(side, "")
    return {
        "tracks": f"Track's gone{where}! We're not going anywhere!" if to == OUT else "Running gear's hit - she's dragging!",
        "engine": "Engine's gone!" if to == OUT else "Engine's hit - she's running rough!",
        "transmission": "Transmission's smashed - she won't move!" if to == OUT else "Gearbox is jammed in low!",
        "radiator": "Radiator's holed - she'll boil if we drive her!" if to == OUT else "We're losing water!",
        "gun": "The gun's knocked out!" if to == OUT else "Gun's damaged - the recoil's all wrong!",
        "turret": "Turret's jammed!" if to == OUT else "Ring's fouled - cranking by hand!",
        "traverse": "Traverse is dead - cranking by hand!",
        "sight": "Sight's smashed - I'm laying over the barrel!" if to == OUT else "Sight's cracked!",
        "optics": "Periscopes are gone - I'm blind in here!" if to == OUT else "Periscope's cracked!",
        "radio": "Radio's dead!" if to == OUT else "The aerial's gone!",
        "fuel": "Fuel tank's holed - I can smell petrol!",
        "ammo": "Hit in the racks!",
    }.get(part, "Machine gun's out!")


def break_part(game, v, part, to, attacker=None, source=None, seen=False, side=None, kind="ap",
               rehit=False) -> str | None:
    """Knock a part down to `to` (never mends it).  Returns 'boom' if the vehicle went up."""
    if part not in v.parts or v.dead:
        return None
    before = v.parts[part]
    to = min(to, before)
    if not rehit and to >= before:
        return None
    slewed = False
    if part == "tracks" and to == OUT and v.moved_turn >= game.turn - 2 and side in ("L", "R") and kind_ok(v) \
            and can_move(v):
        # the good track drives on a moment: the hull swings toward the broken one
        slewed = bool(game.turn_vehicle(v, (v.facing + (1 if side == "L" else -1)) % 8))
    v.parts[part] = to
    name = game.name_of_vehicle(v)
    mine = _mine(game, v)
    if mine:
        _crew_say(game, v, SPEAKER.get(part, "gunner"), _crew_shout(part, to, side))
    if part == "ammo":
        if _rack_hit(game, v, attacker, source, seen, kind) == "boom":
            return "boom"
    elif part == "fuel":
        _fuel_hit(game, v, seen, kind)
    elif part in ("engine", "radiator"):
        v.ai["smoking"] = game.turn
        if seen and not mine and before == OK:
            game.msg(f"Smoke starts from the engine deck of {name}.", "combat", v.pos)
        if part == "engine" and game.rng.random() < (0.1 if L.layout(v.vt)["diesel"] else 0.2):
            ignite(game, v, "engine", seen)
    elif part == "tracks" and to == OUT and not v.vt.static:
        if seen and not mine:
            if v.moved_turn >= game.turn - 2:
                game.msg(f"{name.capitalize()} slews half round and stops, a "
                         f"{'wheel' if v.vt.vtype in WHEELED else 'track'} gone.", "combat", v.pos)
            else:
                game.msg(f"A {'wheel' if v.vt.vtype in WHEELED else 'track'} comes off {name}.", "combat", v.pos)
        if slewed:
            rec(v)["slew"] = (game.turn, side)
    elif part == "gun" and to == OUT and seen and not mine:
        game.msg(f"The gun of {name} is smashed.", "combat", v.pos)
    return None


def kind_ok(v) -> bool:
    return L.kind_of(v.vt) in ("tank", "armcar", "soft")


def _rack_hit(game, v, attacker, source, seen, kind):
    """A round among the ammunition.  Most often some of it is smashed and scattered; propellant may catch
    (a flash fire that has hold at once in dry racks, seldom in wet ones); now and then the lot goes."""
    rng = game.rng
    rounds = v.ap + v.he
    lay = L.layout(v.vt)
    if not rounds:
        return None
    full = max(1, v.vt.ap + v.vt.he)
    load = min(1.0, rounds / full)
    wet = lay["wet"]
    if not wet and rng.random() < 0.035 * load * (1.6 if kind in ("heat", "he") else 1.0):
        blow_up(game, v, attacker, source)
        return "boom"
    lost = int(rounds * rng.uniform(0.1, 0.3))
    for _ in range(lost):
        if v.he > 0 and (v.ap <= 0 or rng.random() < 0.5):
            v.he -= 1
        elif v.ap > 0:
            v.ap -= 1
    r = rng.random()
    flash = (0.12 if wet else 0.5) * (0.5 + 0.5 * load)
    if r < flash:
        ignite(game, v, "ammo", seen, stage=2)
    elif r < flash + (0.1 if wet else 0.2):
        ignite(game, v, "ammo", seen)
    return None


def _fuel_hit(game, v, seen, kind):
    rng = game.rng
    lay = L.layout(v.vt)
    p = 0.12 if lay["diesel"] else 0.32
    if kind in ("heat", "he", "flame"):
        p *= 1.5
    if v.ai.get("fuel", 100) > 0 and rng.random() < p:
        ignite(game, v, "fuel", seen)


# ============================================================================ fire
def ignite(game, v, where, seen=False, stage=1):
    """Something has caught: 'engine', 'fuel', 'ammo', 'crew' (the fighting compartment) or 'deck' (burning
    petrol on the outside).  A fire already going is fed, not restarted."""
    if v.dead:
        return
    d = rec(v)
    f = d.get("fire")
    t = game.turn
    new = f is None
    if new:
        f = d["fire"] = {"stage": 0, "where": where, "since": t, "cook": None}
    cur_stage = int(f["stage"] or 0)
    grew = stage > cur_stage
    if grew:
        f["stage"] = stage
        cur_stage = stage
        if where in ("ammo", "fuel", "crew"):
            f["where"] = where
        if stage >= 2:
            _take_hold(game, v, f)
    v.burning = max(v.burning, 30)
    mine = _mine(game, v)
    if grew:
        if mine:
            if cur_stage >= 2:
                _crew_say(game, v, "commander", "We're burning! Get out! Get out!", "death")
                game.msg("The fighting compartment is full of flame. Bail out (e) - she'll go up.", "death")
            else:
                word = {"engine": "Fire in the engine!", "fuel": "Fuel's alight!", "ammo": "The racks are smouldering!",
                        "deck": "We're alight on the back deck!"}.get(f["where"], "Fire!")
                _crew_say(game, v, "driver" if f["where"] in ("engine", "fuel") else "loader", word, "death")
                game.msg("Fire aboard: fight it with the extinguisher, bail out, or fight on (e).", "warn")
        elif seen:
            name = game.name_of_vehicle(v)
            game.msg(f"Flames burst out of {name}!" if cur_stage >= 2 else
                     f"Smoke pours from {name} - it's on fire!", "combat", v.pos)


def _take_hold(game, v, f):
    """Stage 2: nothing will put it out now.  The clock to the ammunition starts."""
    rng = game.rng
    lay = L.layout(v.vt)
    rounds = v.ap + v.he
    if rounds > 0:
        f["cook"] = game.turn + (rng.randint(60, 180) if lay["wet"] else rng.randint(20, 90))
    else:
        f["cook"] = game.turn + rng.randint(60, 200)       # (nothing to go up: she burns till she's a shell)
    f["stage"] = 2
    game.map.lights.append([v.x, v.y, 4, f["cook"]])


def fight_fire(game, v, who=None) -> bool:
    """The extinguisher on a fire that hasn't taken hold.  True if it is out."""
    d = rec(v)
    f = d.get("fire")
    if not f or f["stage"] >= 2:
        return False
    left = d.get("ext", 2)
    if left <= 0:
        return False
    d["ext"] = left - 1
    skill = crew_skill(game, v, who or "driver", "handling")
    p = 0.35 + 0.04 * skill - (0.15 if f["where"] in ("ammo", "fuel") else 0.0)
    game.emit_sound(v.x, v.y, 30, "smoke", "the hiss of an extinguisher", None, None)
    if game.rng.random() < p:
        _fire_out(game, v)
        return True
    return False


def _fire_out(game, v):
    d = rec(v)
    d.pop("fire", None)
    v.burning = 0
    if _mine(game, v):
        _crew_say(game, v, "driver", "Fire's out!", "good")
    elif game.can_see(v.x, v.y):
        game.msg(f"The fire on {game.name_of_vehicle(v)} dies down.", "combat", v.pos)


def burn(game, v) -> bool:
    """One turn of a vehicle on fire (ai.vehicle_act).  True if that turn finished it or emptied it."""
    d = rec(v)
    f = d.get("fire")
    rng = game.rng
    if f is None:
        if v.burning <= 0:
            return False
        # set alight from outside (a bottle on the deck, a flamethrower, the grass burning under it)
        ignite(game, v, "engine" if v.vt.vtype in L.FRONT_ENGINED else "deck", game.can_see(v.x, v.y))
        f = d.get("fire")
        if f is None:
            return False
    v.burning = max(v.burning, 2)
    t = game.turn
    mine = _mine(game, v)
    if f["stage"] == 1:
        soft = L.kind_of(v.vt) in ("soft", "boat")
        grow = {"deck": 0.012, "engine": 0.02, "fuel": 0.035, "ammo": 0.05, "crew": 0.03}.get(f["where"], 0.02)
        if L.layout(v.vt)["diesel"] and f["where"] in ("engine", "fuel"):
            grow *= 0.6
        if soft:
            grow *= 2.0
        r = rng.random()
        if r < grow:
            ignite(game, v, f["where"], game.can_see(v.x, v.y), stage=2)
        elif r < grow + (0.03 if f["where"] == "deck" else 0.008):
            _fire_out(game, v)
            return False
        elif v.crew > 0 and not v.abandoned and not v.player_crewed and t - f["since"] > 3 and rng.random() < 0.15:
            if d.get("ext", 2) > 0 and not soft:
                if fight_fire(game, v):
                    return False
            elif rng.random() < 0.3:
                from .combat import abandon_vehicle
                abandon_vehicle(game, v)             # nothing left to fight it with
                return True
    if f["stage"] >= 2:
        if v.crew > 0 and not v.abandoned and not v.player_crewed:
            from .combat import abandon_vehicle
            abandon_vehicle(game, v)
            return True
        if mine and v.player_crewed:
            from .combat import hit_actor
            p = game.player
            hit_actor(game, p, rng.uniform(4, 12), "burn", None, f"the fire in the {v.vt.name}")
            if p.alive and (t - f["since"]) % 4 == 0:
                game.msg("You are burning. Get out! (e)", "death")
        if f["cook"] is not None and t >= f["cook"]:
            cook_off(game, v)
            return True
    return False


def cook_off(game, v):
    """The fire reaches the ammunition.  Dry racks with a full load can lift the turret; mostly the rounds
    go off in ones and twos and she burns out."""
    rng = game.rng
    lay = L.layout(v.vt)
    rounds = v.ap + v.he
    full = max(1, v.vt.ap + v.vt.he)
    d = rec(v)
    k = d.get("killer") or {}
    att = None if k else (d.get("last_by") or (None, None))[0]      # (already credited when the crew left her)
    src = k.get("source") or "fire"
    if rounds and not lay["wet"] and rng.random() < 0.04 + 0.16 * min(1.0, rounds / full):
        blow_up(game, v, att, src)
        return
    d["burnt"] = True
    d.pop("fire", None)
    from .combat import destroy_vehicle
    if game.can_see(v.x, v.y):
        game.msg(f"Ammunition cooks off inside {game.name_of_vehicle(v)}: it burns out.", "death", v.pos)
    destroy_vehicle(game, v, att, src)


def blow_up(game, v, attacker, source):
    """The ammunition goes all at once."""
    d = rec(v)
    d["burnt"] = True
    if L.has_turret(v.vt):
        d["turret_off"] = True
    d.pop("fire", None)
    event(game, v, "explosion", "boom", "fire", None)
    if game.can_see(v.x, v.y) or _mine(game, v):
        name = game.name_of_vehicle(v)
        game.msg(f"{name.capitalize()} explodes - the turret lifts off on a column of flame!" if d.get("turret_off")
                 else f"{name.capitalize()} explodes in a sheet of flame as its ammunition goes up!", "death", v.pos)
    from .combat import destroy_vehicle
    destroy_vehicle(game, v, attacker, source, catastrophic=True)


def flame_hit(game, v, where="deck", chance=0.75, seen=True) -> bool:
    """Burning petrol on it: a bottle, a flamethrower.  It does its work on the engine deck (it runs down
    through the louvres) and on anything soft-skinned; on a closed front plate it burns off."""
    soft = L.kind_of(v.vt) in ("soft", "boat") or v.vt.open_top
    if game.rng.random() >= chance * (1.0 if where == "deck" or soft else 0.3):
        return False
    ignite(game, v, "engine" if where == "deck" and not soft else "deck" if not soft else "crew", seen)
    return True


# ============================================================================ getting out
def escapers(game, v, catastrophic=False) -> int:
    """How many of the crew she came with get out, by the hatches each can reach.  Two men to a hatch is a
    queue; a jammed hatch sends its men round by another; a wounded man needs helping; a fire that has
    hold gives the last in the queue no time at all."""
    if catastrophic or v.crew <= 0:
        return 0
    from .crew import manned
    rng = game.rng
    d = rec(v)
    lay = L.layout(v.vt)
    stage = fire_stage(v)
    wounded = d.get("wounded") or ()
    stuck = d.get("hatch_stuck") or ()
    q = crew_quality(game, v)
    seats = [s for s in manned(v) if not (v.player_crewed and v.__dict__.get("player_station") == s)]
    seats = sorted(seats)[:v.crew] or ["gunner"] * v.crew
    while len(seats) < v.crew:
        seats.append(seats[-1])
    queue = {"hull": 0, "turret": 0}
    out = left = 0
    for s in seats:
        h = L.hatch_of(v.vt, s)
        if h is None:
            p = 0.97 if stage < 2 and not v.dead else 0.85
        else:
            n = lay["hull_hatches" if h == "hull" else "turret_hatches"] - (1 if h in stuck else 0)
            if n <= 0:
                h = "turret" if h == "hull" else "hull"            # round through the other compartment
                n = max(1, lay["hull_hatches" if h == "hull" else "turret_hatches"]) * 0.5
            wait = queue[h] // max(1, int(n + 0.5)) if n >= 1 else queue[h] + 1
            queue[h] += 1
            if stage >= 2 or v.dead:
                p = 0.9 - 0.2 * wait
            elif stage == 1:
                p = 0.97 - 0.06 * wait
            else:
                p = 0.99
        if s in wounded:
            p *= 0.6 if stage else 0.8
        p *= 0.82 + 0.03 * q
        if rng.random() < p:
            out += 1
        else:
            left += 1
    if left:
        d["left"] = d.get("left", 0) + left
    return out


def bailed(game, v, n):
    """They are out (combat.abandon_vehicle / destroy_vehicle): hatches open, and what they shout."""
    d = rec(v)
    d["bailed"] = game.turn
    d.pop("silent", None)
    d["hatches"] = "open"
    event(game, v, "hatches", "bail", "", None)
    if n <= 0:
        return
    sq = game.squads[-1] if game.squads else None
    if sq is not None and sq.members and sq.name == f"{v.vt.name} crew":
        from .data.phrases import phrase
        a = sq.members[0]
        try:
            a.say(phrase(game.rng, a.nation, "tank_fire" if fire_stage(v) else "tank_bail"), game.turn)
        except Exception:
            pass


def credit(game, v, attacker, source, how):
    """Who knocked it out, with what, and how: for the wreck and for the after-action record."""
    d = rec(v)
    if d.get("killer") and how not in ("destroyed", "blown up"):
        return
    who = None
    if attacker is not None:
        who = "you" if attacker is game.player or (game.player is not None and attacker is game.player.vehicle) \
            else getattr(getattr(attacker, "vt", None), "name", None) or getattr(attacker, "name", None)
    prev = d.get("killer") or {}
    d["killer"] = {"by": prev.get("by", who), "source": prev.get("source") or source,
                   "how": how if not prev else prev.get("how", how), "turn": prev.get("turn", game.turn)}
    d.pop("last_by", None)
    if prev:
        for e in reversed(game.__dict__.get("vehicle_losses") or ()):
            if e.get("id") == v.id:
                e["end"] = how                         # (abandoned, and then it burned out, or went up)
                e["holes"] = hit_words(v)
                break
        return
    log = game.__dict__.setdefault("vehicle_losses", [])
    log.append({"turn": game.turn, "id": v.id, "vehicle": v.vt.name, "side": v.side, "by": who, "source": source,
                "how": how, "holes": hit_words(v), "own": getattr(attacker, "side", None) == v.side})
    del log[:-200]
    if how != "destroyed" and how != "blown up" and attacker is not None and hasattr(attacker, "kills"):
        # knocked out without being wrecked: it counts for whoever did it, once (combat.destroy_vehicle
        # leaves it alone if it burns out later)
        d["counted"] = True
        attacker.kills += 1
        try:
            from .skills import learn
            learn(game, attacker, "tank", 1.0 + (max(v.vt.armor[:3]) > 60))
        except Exception:
            pass
        if who == "you":
            game.stats["vehicles_killed"] += 1
            game.command.on_kill(game, v)
            from . import renown
            renown.event(game, "vehicle")


def loss_lines(game, limit=8) -> list[str]:
    """The after-action record's lines: what knocked out what, with what, and how it ended."""
    p = game.player
    side = p.side if p is not None else None
    log = list(game.__dict__.get("vehicle_losses") or ())
    log.sort(key=lambda e: (e.get("by") != "you", e.get("side") != side, e["turn"]))
    out = []
    for e in log[:limit]:
        whose = "Our" if e["side"] == side else "Their"
        by = f" by {'its own side: ' if e.get('own') and e['by'] != 'you' else ''}{e['by']}" if e.get("by") else ""
        with_ = f" ({e['source']})" if e.get("source") and e.get("source") != e.get("by") else ""
        end = {"abandoned": "abandoned by its crew", "abandoned in panic": "abandoned by a crew that broke",
               "crew killed": "its crew killed inside", "blown up": "blown up", "destroyed": "destroyed",
               "shot to pieces": "shot to pieces"}.get(e["how"], e["how"])
        if e.get("end") in ("destroyed", "blown up"):
            end += ", then burned out" if e["end"] == "destroyed" else ", then its ammunition went up"
        holes = f"; {e['holes']}" if e.get("holes") else ""
        out.append(f"{whose} {e['vehicle']}: {end}{by}{with_}{holes}.")
    if len(log) > limit:
        out.append(f"... and {len(log) - limit} more vehicles knocked out on the field.")
    return out


def bail_chance(game, v, hit) -> float:
    """After a penetration: the crew's decision to get out.  A round inside was reason enough for many; a
    man hit, the gun gone, no way to move, the smell of smoke each more so.  A good crew sits tighter."""
    stage = fire_stage(v)
    if stage >= 2:
        return 1.0
    c = 0.3
    if stage:
        c += 0.45
    if state(v, "gun") == OUT or (v.vt.main is None and all(state(v, f"mg{i}") == OUT for i in
                                                             range(len(v.vt.mgs or ())))):
        c += 0.25
    if not can_move(v):
        c += 0.15
    c += 0.14 * sum(1 for h in hit if h in SEATS)
    if v.__dict__.get("struct", 0.0) > 0.6:
        c += 0.2
    c *= 1.38 - 0.07 * crew_quality(game, v)
    return max(0.0, min(0.95, c))


# ============================================================================ taking hits
def event(game, v, zone, outcome, kind, origin, side=None):
    """The last few things that happened to it, for whoever draws it: (turn, x, y, zone, outcome, kind,
    side, where it came from)."""
    ev = rec(v).setdefault("events", [])
    ev.append((game.turn, v.x, v.y, zone, outcome, kind, side, origin))
    del ev[:-8]


def anim_state(v, turn=None) -> dict:
    """Everything a picture of it needs, in one place and read-only: per-part state, the fire's stage and
    seat, whether the turret is off, hatches, the slew of a thrown track, and the recent hits."""
    d = peek(v)
    f = d.get("fire")
    ev = d.get("events") or ()
    if turn is not None:
        ev = [e for e in ev if turn - e[0] <= 8]
    return {
        "parts": v.parts,
        "fire_stage": fire_stage(v),
        "fire_where": f["where"] if f else None,
        "cook_at": f["cook"] if f else None,
        "turret_off": bool(d.get("turret_off")),
        "burnt": bool(d.get("burnt")),
        "hatches": "open" if d.get("bailed") else ("stuck" if d.get("hatch_stuck") else
                                                   "commander" if not v.buttoned and hatch_user(v) else "shut"),
        "hatch_stuck": tuple(d.get("hatch_stuck") or ()),
        "bailed_turn": d.get("bailed"),
        "slew": d.get("slew"),
        "smoking": v.ai.get("smoking"),
        "holes": v.ai.get("holes", 0),
        "track_off": state(v, "tracks") == OUT,
        "events": list(ev),
    }


def round_kind(kind, cal, nation=None) -> str:
    """'ap' solid shot, 'aphe' shot with a bursting charge (most German, Soviet and American rounds of 37 mm
    and up), 'heat' a hollow charge, 'he'."""
    if kind == "ap" and cal >= 37 and nation not in ("uk", "canada", "australia", "poland", "france"):
        return "aphe"
    return kind


def _struct(v, amount):
    v.struct = min(1.0, v.__dict__.get("struct", 0.0) + amount)


def is_hull_down(game, v, ox, oy) -> bool:
    """True if terrain cover or a low crest between the shooter and vehicle masks the lower hull."""
    m = game.map
    if m is None or not m.in_bounds(v.x, v.y):
        return False
    if m.pos_cover[v.x, v.y] >= 25:
        return True
    dx, dy = ox - v.x, oy - v.y
    step_x = (1 if dx > 0 else -1 if dx < 0 else 0)
    step_y = (1 if dy > 0 else -1 if dy < 0 else 0)
    if step_x == 0 and step_y == 0:
        return False
    # Check the immediate tile ahead AND the first tile clear of a multi-tile vehicle's own hull.
    own = set(v.cells())
    probe = [(v.x + step_x, v.y + step_y)]
    ax, ay = v.x + step_x, v.y + step_y
    for _ in range(4):
        if (ax, ay) not in own:
            if (ax, ay) != probe[0]:
                probe.append((ax, ay))
            break
        ax += step_x
        ay += step_y
    elev = getattr(m, "elev", None)
    if elev is None:
        elev = getattr(m, "height", None)
    for px, py in probe:
        if not m.in_bounds(px, py):
            continue
        if m.pos_cover[px, py] >= 30 or (m.cover[px, py] >= 30 and not m.tall[px, py]):
            return True
        if elev is not None:
            dh = float(elev[px, py]) - float(elev[v.x, v.y])
            if 0.35 <= dh <= 2.2:
                return True
    return False


def resolve(game, v, pen, dmg, ox, oy, attacker, source, kind="ap", he_power=0, face=None, aim=None, cal=0):
    """One hit, start to finish.  Returns its story: {'zone', 'theta', 'outcome', 'hit': [...]}, outcome being
    'bounce', 'ricochet', 'spall', 'pen', 'gear' (the running gear), 'blast' (HE that didn't get in), 'boom'."""
    if v.dead:
        return None
    rng = game.rng
    vt = v.vt
    seen = game.can_see(v.x, v.y)
    mine = _mine(game, v)
    shooter_is_player = attacker is not None and (attacker is game.player or
                                                  (game.player is not None and attacker is game.player.vehicle))
    tell = seen or shooter_is_player
    if kind in ("bullet", "frag"):
        return _small_arms(game, v, pen, dmg, ox, oy, attacker, source, kind, face, seen, mine, shooter_is_player)
    mined = source == "a mine"
    zone, theta, side, t = L.strike(v, ox, oy, rng, face, aim, low=mined)
    lay = L.layout(vt)
    # Hull-down protection: a berm, wall, or crest blocks lower-hull and running-gear shots or shifts them onto the turret
    if not mined and face != 3 and kind in ("ap", "heat", "he") and lay["kind"] in ("tank", "armcar") and \
            zone in ("hull_lower", "hull_upper", "hull_side", "hull_side_lower", "hull_rear", "running_gear") and \
            is_hull_down(game, v, ox, oy):
        if zone in ("hull_lower", "hull_side_lower", "running_gear") or rng.random() < 0.6:
            if tell:
                game.msg(f"The shot into {game.name_of_vehicle(v)} strikes the bank in front of its hull.",
                         "combat", v.pos)
            return {"zone": zone, "theta": theta, "side": side, "outcome": "bounce", "hit": [], "kind": kind}
        if vt.turret:
            zone = ("turret_front" if zone in ("hull_upper", "hull_lower")
                    else "turret_rear" if zone == "hull_rear"
                    else "turret_side")
    plate = L.plate(vt, zone)
    eff = L.effective(vt, zone, theta) * rng.uniform(0.9, 1.1)
    story = {"zone": zone, "theta": theta, "side": side, "outcome": "bounce", "hit": [], "kind": kind}
    name = game.name_of_vehicle(v)
    zw = L.ZONE_WORD.get(zone, zone)
    zs = L.ZONE_SEEN.get(zone, "hull")
    d = rec(v)
    hits = d.setdefault("hits", [])

    if mined:
        # a mine: the blast takes the track off; under a thin belly it comes up through the floor
        break_part(game, v, "tracks", OUT if pen >= 30 or lay["kind"] != "tank" else DAMAGED, attacker, source,
                   seen, side)
        if v.dead:
            return story
        if pen * 0.25 < eff:
            story["outcome"] = "gear"
            for s, p in (("driver", 0.15), ("mg1", 0.1)):
                if rng.random() < p * (pen / 60):
                    crew_hit(game, v, s, attacker, source, seen, severity="wounded")
            event(game, v, zone, "gear", "mine", (ox, oy), side)
            _after(game, v, story, attacker, source, seen, mine, False)
            return story
        pen = eff * 1.3                                 # it is through: an ordinary penetration from below
    if L.skirted(vt, zone):
        if kind == "heat":
            pen *= 0.65                                 # set off short of the plate: the jet arrives ragged
        elif pen < 45:
            pen *= 0.7                                  # an anti-tank rifle's bullet tumbles
    if kind == "he":
        # HE: blast against the plate.  It gets through thin armour and roofs; otherwise it breaks what is
        # outside - tracks, periscopes, the aerial - and rings the crew's heads
        heft = he_power / 8.0 * (1.5 if face == 3 else 1.0)
        thick = max(plate, 6.0) if zone != "running_gear" else 9999.0
        through = heft >= thick and rng.random() < min(1.0, heft / (thick * 2.5))
        if not through:
            story["outcome"] = "blast"
            _struct(v, he_power * 0.05 / vt.hp)
            exposed_hit(game, v, "he", attacker, source, seen)
            _he_outside(game, v, zone, he_power, attacker, source, seen, side)
            if vt.open_top or (v.static and zone != "shield"):
                for _ in range(rng.randint(0, 2)):
                    random_crew_hit(game, v, attacker, source, seen)
            if mine and he_power > 60 and not v.dead:
                game.msg(f"A shell bursts against the {zw}. The whole hull rings.", "warn")
            event(game, v, zone, "blast", kind, (ox, oy), side)
            _after(game, v, story, attacker, source, seen, mine, False)
            return story
        dmg = max(dmg, he_power * 0.6)
        ratio = 1.3
    else:
        ratio = pen / max(1.0, eff)
        # a round meeting the plate too far off square skids away, unless it is far heavier than the plate
        lim = 72.0 if kind == "heat" else 58.0
        if theta > lim and zone not in ("running_gear", "carriage", "crew") and \
                rng.random() < (theta - lim) / 22.0 * (0.4 if cal and cal > plate * 1.3 else 1.0):
            story["outcome"] = "ricochet"
            ratio = 0.0
    if zone == "running_gear" and kind != "he":
        return _gear_hit(game, v, story, pen, ratio, attacker, source, seen, mine, tell, side, t, dmg, kind, ox, oy,
                         cal)
    if ratio < 1.0:
        # ---- it stays outside
        _struct(v, dmg * 0.05 / vt.hp)
        d["knocks"] = [k for k in d.get("knocks", []) if game.turn - k < 40] + [game.turn]
        near = ratio >= 0.85 and kind in ("ap", "aphe") and story["outcome"] != "ricochet"
        if near:
            story["outcome"] = "spall"
        game.emit_sound(v.x, v.y, 70, "ricochet", "the clang of a ricochet", None, None)
        if mine:
            game.msg({"ricochet": f"A round skids off the {zw} and howls away.",
                      "spall": f"The {zw} holds - but hot flakes of its inner face spray the compartment!",
                      }.get(story["outcome"], f"A hammer blow on the {zw} - it didn't come through."), "warn")
        elif tell:
            game.msg(f"A spark on {name}'s {zs}{' ' + _wall(zone) if _wall(zone) else ''}, and the round whines away.",
                     "combat", v.pos)
        if rng.random() < 0.15 + (0.25 if near else 0):
            v.ai["shaken"] = game.turn + 10
        if near:
            _spall(game, v, story, zone, side, t, attacker, source, seen)
        _outside(game, v, zone, kind, attacker, source, seen, side)
        event(game, v, zone, story["outcome"], kind, (ox, oy), side)
        hits.append((zone, story["outcome"], kind))
        del hits[:-24]
        _after(game, v, story, attacker, source, seen, mine, False)
        return story
    # ---- it is in.  The hull takes a share (enough big holes and it is scrap); what the round meets
    # inside decides the rest
    story["outcome"] = "pen"
    soft = lay["kind"] in ("soft", "gun", "boat")
    # (a shot through a lorry's canvas or a gun's shield leaves it standing; one into the carriage doesn't)
    _struct(v, dmg * 0.35 / vt.hp * ({"carriage": 0.5, "shield": 0.12, "crew": 0.05}.get(zone, 0.6) if soft else 0.3))
    v.ai["holes"] = v.ai.get("holes", 0) + 1
    hits.append((zone, "pen", kind))
    del hits[:-24]
    d["fumes"] = game.turn + 25
    d["last_pen"] = game.turn
    game.emit_sound(v.x, v.y, 75, "penetration", "the crack of a penetrating hit", None, None)
    event(game, v, zone, "pen", kind, (ox, oy), side)
    if mine:
        game.msg(f"The blast tears in through the {zw}!" if kind == "he" else
                 f"A round comes in through the {zw}!", "death")
    # how much is left in it once it is through: more plate than it needed, less to spend inside
    full = kind if kind != "ap" else round_kind(kind, cal, getattr(attacker, "nation", None))
    reach = 1 + (ratio > 1.25) + (ratio > 1.8) + (rng.random() < 0.5)
    if full == "aphe":
        reach += 1                                       # the bursting charge goes off inside
    elif full == "heat":
        reach = 1 + (rng.random() < 0.5)                 # a narrow jet: what it touches, and little else
    elif full == "he":
        reach = 2 + (rng.random() < 0.5)
    kill_p = {"ap": 0.45, "aphe": 0.55, "heat": 0.4, "he": 0.5}.get(full, 0.45)
    out_p = {"ap": 0.6, "aphe": 0.65, "heat": 0.5, "he": 0.5}.get(full, 0.6)
    for thing, p in L.path(v, zone, side, t):
        if reach <= 0:
            break
        if p <= 0 or (thing in story["hit"] and thing != "passengers"):
            continue
        if rng.random() >= p:
            continue
        if _strike_thing(game, v, story, thing, kill_p, out_p, attacker, source, seen, side, full):
            reach -= 1
        if v.dead:
            story["outcome"] = "boom"
            return story
    if mine and not story["hit"]:
        game.msg("It goes through without touching anything that matters.", "warn")
    # hot spall among oil, fuel and cordite
    if not fire_stage(v):
        leak = state(v, "fuel") < OK and not lay["diesel"]
        p_fire = (0.06 if not soft else 0.08) + (0.14 if leak else 0.0) + (0.06 if full in ("heat", "aphe") else 0.0)
        if rng.random() < p_fire:
            ignite(game, v, {"engine": "engine", "fighting": "crew", "turret": "crew"}.get(L.compartment(zone, t), "crew")
                   if not leak else "fuel", seen)
    if tell and not mine and not v.dead:
        showing = fire_stage(v) or any(h in ("tracks",) for h in story["hit"])
        if not showing:
            game.msg(f"A flash on {name}'s {zs}{' ' + _wall(zone) if _wall(zone) else ''}. It gives no other sign.",
                     "hit", v.pos)
    _after(game, v, story, attacker, source, seen, mine, True)
    return story


def _wall(zone) -> str:
    return {"hull_upper": "front", "hull_lower": "front", "turret_front": "front", "mantlet": "front",
            "hull_side": "side", "hull_side_lower": "side", "turret_side": "side", "hull_rear": "rear",
            "turret_rear": "rear", "turret_top": "roof", "hull_top": "roof"}.get(zone, "")


def _candidates(v, face) -> list:
    """Everything a round through a face (0 front, 1 side, 2 rear, 3 top) could meet, with its chance."""
    from .crew import manned
    zones = {0: ("hull_upper", "hull_lower", "turret_front"), 1: ("hull_side", "hull_side_lower", "turret_side"),
             2: ("hull_rear", "turret_rear"), 3: ("turret_top", "hull_top", "engine_deck")}.get(face, ("hull_side",))
    if L.kind_of(v.vt) == "gun":
        zones = ("shield", "carriage", "crew")
    elif L.kind_of(v.vt) in ("soft", "boat"):
        zones = ("bonnet", "cab", "body", "ramp", "hull_rear")
    men = manned(v)
    best = {}
    for z in zones:
        for side in ("L", "R"):
            for t in (0.1, 0.5, 0.9):
                for thing, p in L.path(v, z, side, t):
                    if p <= 0 or thing == "passengers":
                        continue
                    if thing in SEATS:
                        if thing not in men and not (v.player_crewed and v.__dict__.get("player_station") == thing):
                            continue
                        if thing == "loader" and "loader2" in men:
                            best["loader2"] = max(best.get("loader2", 0), p)
                    elif thing not in v.parts:
                        continue
                    best[thing] = max(best.get(thing, 0), p)
    return sorted(best.items(), key=lambda kv: -kv[1])


def _strike_thing(game, v, story, thing, kill_p, out_p, attacker, source, seen, side, kind) -> bool:
    """The round meets a man, a part, or the men riding in the back.  True if it was really there to be hit."""
    rng = game.rng
    if thing == "passengers":
        men = [a for a in v.passengers if a.alive]
        if not men:
            return False
        from .combat import hit_actor
        a = rng.choice(men)
        hit_actor(game, a, rng.uniform(30, 80), "fragment", attacker, source)
        if not a.alive and a in v.passengers:
            v.passengers.remove(a)
        story["hit"].append(thing)
        return True
    if thing in SEATS:
        from .crew import manned
        if thing == "loader" and "loader2" in manned(v) and rng.random() < 0.5:
            thing = "loader2"
        if thing not in manned(v) and not (v.player_crewed and v.__dict__.get("player_station") == thing):
            return False
        story["hit"].append(thing)
        crew_hit(game, v, thing, attacker, source, seen,
                 severity="killed" if rng.random() < kill_p else "wounded")
        return True
    if thing not in v.parts:
        return False
    if v.parts[thing] == OUT and thing not in ("ammo", "fuel"):
        return False                                     # (already scrap: the round goes on)
    story["hit"].append(thing)
    to = OUT if rng.random() < out_p else DAMAGED
    rehit = thing in ("ammo", "fuel") and v.parts[thing] <= to
    break_part(game, v, thing, to, attacker, source, seen, side, kind, rehit=rehit)
    if thing.startswith("mg") and thing[2:].isdigit() and rng.random() < 0.3:
        from .crew import _mg_station
        s = _mg_station(v.vt, int(thing[2:]))
        if s.startswith("mg"):
            crew_hit(game, v, s, attacker, source, seen, severity="wounded")
    return True


def _spall(game, v, story, zone, side, t, attacker, source, seen):
    """It didn't come through, but the inner face of the plate did: the nearest man, the nearest fitting."""
    rng = game.rng
    n = 0
    for thing, p in L.path(v, zone, side, t)[:4]:
        if n >= 1 + (rng.random() < 0.3):
            break
        if thing == "passengers" or rng.random() >= p * 0.6:
            continue
        if thing in SEATS:
            from .crew import manned
            if thing in manned(v) or (v.player_crewed and v.__dict__.get("player_station") == thing):
                story["hit"].append(thing)
                crew_hit(game, v, thing, attacker, source, seen,
                         severity="killed" if rng.random() < 0.12 else "wounded")
                n += 1
        elif thing in v.parts and v.parts[thing] == OK and thing not in ("ammo", "fuel", "engine", "transmission"):
            story["hit"].append(thing)
            break_part(game, v, thing, DAMAGED, attacker, source, seen, side)
            n += 1


def _outside(game, v, zone, kind, attacker, source, seen, side):
    """A shot that stayed out still struck something: the barrel, the ring where turret meets hull, a
    hatch that won't open again, the heads of the men behind the plate."""
    rng = game.rng
    r = rng.random()
    if zone == "mantlet":
        if r < 0.1:
            break_part(game, v, "gun", DAMAGED if rng.random() < 0.6 else OUT, attacker, source, seen, side)
        elif r < 0.2:
            break_part(game, v, "sight", DAMAGED, attacker, source, seen, side)
    elif zone in ("turret_front", "turret_side", "turret_rear"):
        if r < 0.05:
            break_part(game, v, "turret", DAMAGED if rng.random() < 0.6 else OUT, attacker, source, seen, side)
        elif r < 0.08:
            break_part(game, v, "traverse", DAMAGED, attacker, source, seen, side)
        elif r < 0.12:
            _jam_hatch(game, v, "turret")
    elif zone in ("hull_upper", "hull_lower"):
        if r < 0.04:
            _jam_hatch(game, v, "hull")
        elif r < 0.07 and "mg1" in v.parts:
            break_part(game, v, "mg1", OUT, attacker, source, seen, side)
    elif zone in ("hull_side_lower",):
        if r < 0.2:
            break_part(game, v, "tracks", OUT if rng.random() < 0.5 else DAMAGED, attacker, source, seen, side)
    elif zone == "shield":
        if r < 0.12:
            break_part(game, v, "sight", DAMAGED, attacker, source, seen, side)


def _jam_hatch(game, v, which):
    d = rec(v)
    st = d.setdefault("hatch_stuck", [])
    if which in st or L.hatch_of(v.vt, "driver" if which == "hull" else "commander") != which:
        return
    st.append(which)
    if _mine(game, v):
        _crew_say(game, v, "driver" if which == "hull" else "commander",
                  "My hatch is jammed!" if which == "hull" else "The turret hatch won't shift!")


def _he_outside(game, v, zone, he_power, attacker, source, seen, side):
    rng = game.rng
    low = zone in ("running_gear", "hull_side_lower", "hull_lower", "belly")
    if rng.random() < he_power / (700 if low else 1700) and not v.vt.static:
        break_part(game, v, "tracks", OUT if rng.random() < 0.7 else DAMAGED, attacker, source, seen, side)
    if rng.random() < he_power / 2500:
        break_part(game, v, "optics", max(OUT, state(v, "optics") - 1), attacker, source, seen, side)
    if rng.random() < he_power / 4000:
        break_part(game, v, "radio", DAMAGED if state(v, "radio") == OK else OUT, attacker, source, seen, side)
    if zone in ("engine_deck", "hull_rear") and rng.random() < he_power / 2500:
        break_part(game, v, "radiator", DAMAGED, attacker, source, seen, side)
    if he_power >= 250 and rng.random() < he_power / 2500:
        v.ai["shaken"] = game.turn + 20                  # a heavy shell against the plate: nobody inside can think
        _jam_hatch(game, v, "turret" if zone.startswith("turret") else "hull")


def _gear_hit(game, v, story, pen, ratio, attacker, source, seen, mine, tell, side, t, dmg, kind, ox, oy, cal):
    """Into the tracks, the wheels, the sprocket."""
    rng = game.rng
    story["outcome"] = "gear"
    story["hit"].append("tracks")
    if mine:
        game.msg("A crash below - it's hit the running gear!", "warn")
    game.emit_sound(v.x, v.y, 70, "ricochet", "the clang of a hit on the tracks", None, None)
    r = rng.random()
    if (pen >= 18 or kind == "heat") and r < 0.75:
        break_part(game, v, "tracks", OUT if r < 0.4 else DAMAGED, attacker, source, seen, side, kind)
    elif tell and not mine:
        game.msg(f"Sparks among the wheels of {game.name_of_vehicle(v)}.", "combat", v.pos)
    event(game, v, "running_gear", "gear", kind, (ox, oy), side)
    rec(v).setdefault("hits", []).append(("running_gear", "gear", kind))
    # a heavy enough round goes on through the wheels into the lower hull
    if not v.dead and kind != "heat" and rng.random() < 0.3 and \
            pen * 0.8 >= L.effective(v.vt, "hull_side_lower", story["theta"]):
        v.ai["holes"] = v.ai.get("holes", 0) + 1
        _struct(v, dmg * 0.1 / v.vt.hp)
        story["outcome"] = "pen"
        story["zone"] = "hull_side_lower"
        rec(v)["hits"].append(("hull_side_lower", "pen", kind))
        rec(v)["last_pen"] = game.turn
        full = round_kind(kind, cal, getattr(attacker, "nation", None))
        for thing, p in L.path(v, "hull_side_lower", side, t)[1:]:
            if rng.random() < p * 0.7:
                _strike_thing(game, v, story, thing, 0.4, 0.55, attacker, source, seen, side, full)
                break
        if v.dead:
            story["outcome"] = "boom"
            return story
        _after(game, v, story, attacker, source, seen, mine, True)
        return story
    _after(game, v, story, attacker, source, seen, mine, False)
    return story


def _small_arms(game, v, pen, dmg, ox, oy, attacker, source, kind, face, seen, mine, shooter_is_player):
    """Bullets and splinters: the men in an open top or round a gun, a head out of a hatch, thin plate,
    and - against a buttoned tank - a periscope head or the aerial now and then, and nothing else."""
    from .combat import vehicle_face
    rng = game.rng
    vt = v.vt
    story = {"zone": None, "outcome": "bounce", "hit": [], "kind": kind}
    if face is None:
        face = vehicle_face(v, ox, oy)
    armor = vt.armor[face] * rng.uniform(0.85, 1.15)
    name = game.name_of_vehicle(v)
    exposed_crew = (vt.open_top or v.static) and kind in ("bullet", "frag")
    if exposed_crew and face != 0 or (exposed_crew and v.static and rng.random() < 0.25):
        if rng.random() < (0.35 if kind == "bullet" else 0.25) and (v.crew > 0 or v.passengers):
            random_crew_hit(game, v, attacker, source, seen, severity="killed" if rng.random() < 0.6 else "wounded")
            story["outcome"] = "crew"
            _after(game, v, story, attacker, source, seen, mine, False)
            return story
    if exposed_hit(game, v, kind, attacker, source, seen):
        story["outcome"] = "crew"                        # the commander, head out of the hatch
        _after(game, v, story, attacker, source, seen, mine, False)
        return story
    if pen >= armor and (armor < 25 or pen >= 20):
        # through thin plate (or an anti-tank rifle through thicker): small holes, small harm
        story["outcome"] = "pen"
        soft = L.kind_of(vt) in ("soft", "boat")
        _struct(v, dmg * 0.3 / vt.hp * (1.0 if soft or armor < 12 else 0.4))
        if rng.random() < 0.1:
            zone, theta, side, t = L.strike(v, ox, oy, rng, face if face == 3 else None)
            for thing, p in L.path(v, zone, side, t):
                if thing != "passengers" and rng.random() < p:
                    _strike_thing(game, v, story, thing, 0.4, 0.2, attacker, source, seen, side, "bullet")
                    break
            if pen >= 20:
                rec(v).setdefault("hits", []).append((zone, "pen", "bullet"))
                v.ai["holes"] = v.ai.get("holes", 0) + 1
        if seen and rng.random() < 0.3 and not v.dead:
            game.msg(f"Rounds punch through {name}!", "combat", v.pos)
    else:
        r = rng.random()
        if r < (0.03 if kind == "bullet" else 0.05):
            break_part(game, v, "optics", max(OUT, state(v, "optics") - 1), attacker, source, seen)
        elif r < (0.04 if kind == "bullet" else 0.06):
            break_part(game, v, "radio", DAMAGED if state(v, "radio") == OK else OUT, attacker, source, seen)
        if seen and shooter_is_player:
            game.msg(f"Your rounds spark harmlessly off {name}.", "combat", v.pos)
        elif mine:
            d = rec(v)
            if game.turn - d.get("rattle", -99) > 6:
                d["rattle"] = game.turn
                game.msg("Bullets rattle on the armour.", "info")
    _after(game, v, story, attacker, source, seen, mine, False)
    return story


def _after(game, v, story, attacker, source, seen, mine, got_in):
    """Once the round has done its work: is she finished, and what does the crew do."""
    if v.dead:
        return
    if v.__dict__.get("struct", 0.0) >= 1.0:
        from .combat import destroy_vehicle
        credit(game, v, attacker, source, "shot to pieces")
        destroy_vehicle(game, v, attacker, source)
        return
    if attacker is not None:
        d = rec(v)
        if not d.get("killer"):
            d["last_by"] = (attacker, source)
        if v.abandoned and d.get("silent"):
            d["post"] = d.get("post", 0) + 1             # rounds put into a tank that had already stopped
    if v.crew <= 0 or v.abandoned or v.player_crewed:
        return
    rng = game.rng
    if got_in:
        if rng.random() < bail_chance(game, v, story["hit"]):
            from .combat import abandon_vehicle
            credit(game, v, attacker, source, "abandoned")
            abandon_vehicle(game, v)
        return
    # it didn't come in - but a green crew, hit again and again by something it can't answer, may go
    knocks = len(peek(v).get("knocks") or ())
    if knocks >= 3 and story["outcome"] in ("bounce", "spall", "ricochet"):
        q = crew_quality(game, v)
        if rng.random() < max(0.0, 0.03 * min(3, knocks - 2) * (5.0 - q) / 3.0):
            from .combat import abandon_vehicle
            credit(game, v, attacker, source, "abandoned in panic")
            abandon_vehicle(game, v)


# ============================================================================ what a shooter can know
def can_hurt(target, ox, oy, pen, dist=0.0, kind="ap") -> bool:
    """Is there anything on the side it is showing that this round could get through - or, close in, a
    track to break?"""
    return aim_point(target, ox, oy, pen, dist, kind) is not None


def aim_point(target, ox, oy, pen, dist=0.0, kind="ap") -> str | None:
    """Where a gunner who knows his business lays: centre of mass if the hull will let the round in; the
    turret if only the turret will; the running gear, close in, if nothing will (a tank that can't move is
    half beaten); None if there is nothing worth the round."""
    vt = target.vt
    if L.kind_of(vt) not in ("tank", "armcar"):
        return "centre"
    beta = abs(L.bearing(target.body_facing, target.x, target.y, ox, oy))
    wall = "front" if beta < 40 else "rear" if beta > 140 else "side"
    theta = beta if wall == "front" else 180 - beta if wall == "rear" else abs(90 - beta)
    hz = {"front": "hull_upper", "side": "hull_side", "rear": "hull_rear"}[wall]
    hull = L.effective(vt, hz, theta) * (1 / 0.65 if kind == "heat" and L.skirted(vt, hz) else 1.0)
    if pen >= hull:
        return "centre"
    if L.has_turret(vt):
        tb = abs(L.bearing(target.turret, target.x, target.y, ox, oy))
        tz = "turret_front" if tb < 45 else "turret_rear" if tb > 135 else "turret_side"
        tth = tb if tz == "turret_front" else 180 - tb if tz == "turret_rear" else abs(90 - tb)
        if pen >= L.effective(vt, tz, tth):
            return "turret"
    if wall == "front" and pen >= L.effective(vt, "hull_lower", theta):
        return "hull"
    if dist <= 40 and (pen >= 18 or kind == "heat") and not vt.static and state(target, "tracks") > OUT:
        return "tracks"
    return None


def lane_blocker(game, v, tx, ty, target=None):
    """Return the first friendly or abandoned vehicle blocking the shot lane from v to (tx, ty), or None."""
    import tcod.los
    at = game.vehicle_at
    if len(at) <= len(getattr(v, "_cells", ())) + (len(getattr(target, "_cells", ())) if target is not None else 0):
        return None                                    # nothing else on the field to be in the way
    for x, y in tcod.los.bresenham((v.x, v.y), (tx, ty)).tolist()[1:-1]:
        o = at.get((x, y))
        if o is not None and o is not v and o is not target and not o.dead and (o.side == v.side or o.abandoned):
            return o
    return None


def hull_in_lane(game, v, tx, ty, target=None) -> bool:
    """Is there another vehicle between this gun and what it is laid on - one of ours, or a hulk that would
    only soak the round up?  (A tank gun's shot stops at the first hull it meets.)"""
    return lane_blocker(game, v, tx, ty, target) is not None


def worth_a_round(game, shooter, e) -> bool:
    """Should anyone still be shooting at it?  Not at a wreck, a tank on fire, or one its crew was seen to
    leave.  One that has only stopped - no hatch opened, no smoke - gets another round or two to make sure,
    for a minute, and then is let be."""
    if e.dead:
        return False
    if not e.abandoned:
        return True
    d = peek(e)
    s = d.get("silent")
    if s is None or d.get("bailed") or fire_stage(e) or d.get("turret_off"):
        return False
    return d.get("post", 0) < 2 and game.turn - s < 60 and getattr(shooter, "mount", None) is not None


# ============================================================================ hatches
# how readily a nation's tank commanders fought head-out (the Germans, British and Americans as a rule;
# Soviet crews mostly buttoned up - the T-34 had no cupola to speak of until 1943)
HEADS_OUT = {"ussr": 0.3, "japan": 0.5, "italy": 0.6, "france": 0.5, "china": 0.5}


def hatch_user(v) -> str | None:
    """The seat whose hatch matters for seeing out: the commander's (or, in a two-man vehicle, the gunner
    doubling as commander).  None if it's open-topped, a gun, or soft-skinned."""
    vt = v.vt
    if vt.open_top or vt.static or vt.vtype in ("truck", "car", "lc"):
        return None
    from .crew import stations
    st = stations(vt)
    return "commander" if "commander" in st else "gunner" if "gunner" in st else "driver"


def hatch_ai(game, v):
    """The commander's head: out to see when it's quiet (or, for some, even in a fight at a distance);
    down, hatch shut, when he's being shot at, shelled, or there are infantry close."""
    seat = hatch_user(v)
    if seat is None or v.crew <= 0 or v.abandoned:
        return
    if v.player_crewed and v.player_station == seat:
        return                                        # yours to open and shut
    from .crew import is_manned
    if not is_manned(v, seat):
        v.buttoned = True                             # nobody in the seat: nobody's head out of the hatch
        return
    t = game.turn
    close_inf = any(
        getattr(e, "vt", None) is None and (
            abs(e.x - v.x) + abs(e.y - v.y) < 14 or
            (getattr(e, "weapon", None) is not None and e.weapon.t.cat in ("sniper", "lmg", "hmg") and
             abs(e.x - v.x) + abs(e.y - v.y) < 35))
        for e in (v.visible or ()))
    danger = t - v.ai.get("hit_turn", -999) < 60 or t - v.ai.get("near_blast", -999) < 30 or close_inf
    sq = v.squad
    contact = bool(v.visible) or (sq is not None and t - sq.last_contact < 60)
    style = v.ai.get("heads_out")
    if style is None:
        style = v.ai["heads_out"] = game.rng.random() < HEADS_OUT.get(v.nation, 0.85)
    blind_optics = state(v, "optics") == OUT
    want_open = not danger and (not contact or style or blind_optics) and "turret" not in (peek(v).get("hatch_stuck") or ())
    if want_open == v.buttoned:
        v.buttoned = not want_open
        p = game.player
        if p is not None and p.vehicle is v:
            game.msg("The commander pushes his hatch open and stands up to look." if want_open else
                     "The commander drops down and slams his hatch shut.", "info")


def tick(game):
    """Every few seconds: the men who shifted seats have settled; engines stop smoking; fuel runs out of a
    holed tank; an engine without water runs hot; a crew that can neither move nor shoot gives it up."""
    t = game.turn
    for v in game.vehicles:
        if not v.dead:
            hatch_ai(game, v)
        so = v.ai.get("seat_out")
        if so:
            for s, until in list(so.items()):
                if t >= until:
                    del so[s]
                    v.__dict__.pop("_manned", None)
            if not so:
                v.ai.pop("seat_out", None)
        sm = v.ai.get("smoking")
        if sm is not None and t - sm > 600:
            v.ai.pop("smoking", None)
        d = v.__dict__.get("dmg")
        if d is None or v.dead:
            continue
        if d.get("fumes") is not None and t >= d["fumes"]:
            del d["fumes"]
        parts = v.parts
        fs = parts.get("fuel", OK)
        if fs < OK and v.ai.get("fuel", 100) > 0:
            v.ai["fuel"] = max(0.0, v.ai.get("fuel", 100) - (0.15 if fs == DAMAGED else 0.8))
            if v.ai["fuel"] <= 0 and _mine(game, v):
                _crew_say(game, v, "driver", "That's the last of the fuel - it's all run out of her.")
        if parts.get("radiator", OK) < OK and parts.get("engine", OUT) > OUT and v.moved_turn >= t - 6:
            h = d["heat"] = d.get("heat", 0) + (1 if parts["radiator"] == DAMAGED else 3)
            if h >= 90:
                parts["engine"] = OUT
                d.pop("heat", None)
                if _mine(game, v):
                    _crew_say(game, v, "driver", "She's seized solid. That's the engine.")
            elif h >= 40 and parts["engine"] == OK:
                parts["engine"] = DAMAGED
                if _mine(game, v):
                    _crew_say(game, v, "driver", "She's boiling - the engine's losing power!")
        if v.crew > 0 and not v.abandoned and not v.player_crewed and not v.static and not can_move(v):
            # stuck fast: a crew with a gun that works stays and fights it as a pillbox; one with nothing
            # left to fight with gets out when it gets the chance
            armed = (v.vt.main and state(v, "gun") > OUT and ((v.ap + v.he) > 0 or
                     (v.mount is not None and v.mount.flame and v.ai.get("flame_fuel", 80) > 0))) or \
                any(state(v, f"mg{i}") > OUT for i in range(len(v.vt.mgs or ()))) and v.mg_ammo > 0
            if not armed and game.rng.random() < 0.25:
                from .combat import abandon_vehicle
                credit(game, v, *(d.get("last_by") or (None, None)), "abandoned")
                abandon_vehicle(game, v)
