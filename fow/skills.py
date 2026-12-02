"""Skills: what a man can actually do.

Every soldier has a dozen skills from 0 (never done it) to 10 (as good as anyone gets).  They start
as a roll around his general training - so any man might turn out a fine shot or a natural at
creeping about - and then his job and his unit put a floor under the ones they drilled into him: a
sniper can stalk and shoot, an agent can pass unseen and speak the language, a medic can close a
wound, an engineer knows explosives, a commando can do most of it.  They improve, slowly, with use.

The numbers matter where the skill is used: marksmanship in the aim, gunnery on the guns and the
mortars, stealth in how easily he's noticed, observation in how quickly he notices, melee hand to
hand, first aid over a wound, demolitions with a charge, driving at the wheel, radio when calling
fire, leadership in the men round him, fitness in his wind, languages when he has to pass for a
local or tell the enemy to put his hands up.

Competence is one model, and it lives here.  What a man can do comes from four things: what he was born
with (endow: a roll with real tails, so now and then a private is a natural and an officer is hopeless),
what he was taught (his army, his unit, his job: the floors above), how long he has been at it (his rank
stands for his service, and practice adds to it), and what he is given to do it with (kit comes with the
job: spawn.py and command.py issue it).  Those make his abilities.  What he can do *today* is that times
his condition: no sleep, no food, no water, cold, heat, fever, pain, lost blood, drink, fear and fire
coming in all take their share (condition).  effective(a, ability) is the answer every system asks for;
it is cached on the man and worked out once a turn at most.
"""
from __future__ import annotations

import math
import random
import zlib
from typing import Literal, TypedDict, cast


class GiftDict(TypedDict):
    talent: float
    eye: float
    head: float
    nerve: float
    kind: str | None
    flaw: str | None
    train: float

SkillKey = Literal[
    "construction", "marksmanship", "gunnery", "stealth", "observation",
    "melee", "first_aid", "demolitions", "driving", "radio",
    "leadership", "fitness", "languages",
]
AbilityKey = Literal[
    "shooting", "gunnery", "handling", "melee", "fitness", "driving",
    "demolitions", "stealth", "awareness", "fieldcraft", "aid",
    "radio", "tactics", "judgement", "nerve",
]
DeedKey = Literal[
    "hit", "kill", "close_kill", "tank", "fight", "unhit", "objective",
    "held", "ambush", "saved", "carried", "prisoner", "order", "drive",
    "repair", "fire_mission", "spotted", "patrol", "routed", "wounded",
    "lost_men",
]
_SKILL_ALIAS: dict[str, SkillKey] = {"observe": "observation", "fieldcraft": "stealth"}

SKILLS: dict[SkillKey, tuple[str, str]] = {
    "construction": ("Field engineering", "Digging, surveying, building cover and organizing work parties."),
    "marksmanship": ("Marksmanship", "Rifles, pistols and machine guns: how steady the aim, how fast it's built."),
    "gunnery": ("Gunnery", "Tank and field guns, mortars: laying, ranging, the next round on target."),
    "stealth": ("Stealth", "Moving and lying unseen: fieldcraft, silence, the patience to stay still."),
    "observation": ("Observation", "Seeing the man in the hedge before he sees you."),
    "melee": ("Hand to hand", "Bayonet, knife, rifle butt and fists: the fight at arm's length."),
    "first_aid": ("First aid", "Dressings, tourniquets, morphine - and, with training, much more."),
    "demolitions": ("Demolitions", "Charges, mines and booby traps: setting them fast, and living to do it again."),
    "driving": ("Driving", "Anything with an engine, over any ground."),
    "radio": ("Radio and fire calls", "Using the set, reading the map, calling the guns onto the right field."),
    "leadership": ("Leadership", "Men steadier for having you there, orders carried out faster."),
    "fitness": ("Fitness", "Wind, strength, load: how far and how fast before you're done."),
    "languages": ("Languages", "Passing for a local; telling the enemy to surrender in words he knows."),
}
WORDS = [(1.0, "untrained"), (2.5, "a beginner"), (4.0, "adequate"), (5.5, "competent"), (7.0, "skilled"),
         (8.5, "expert"), (10.1, "a master")]

# what each job's training puts a floor under (and how high)
ROLE_SKILLS = {
    "rifleman": {"marksmanship": 4, "fitness": 4},
    "smg_gunner": {"marksmanship": 3.5, "melee": 4, "fitness": 4},
    "lmg_gunner": {"marksmanship": 5, "fitness": 5},
    "lmg_assistant": {"marksmanship": 3.5, "fitness": 5},
    "hmg_gunner": {"gunnery": 5, "marksmanship": 4},
    "hmg_assistant": {"gunnery": 3.5, "fitness": 5},
    "squad_leader": {"leadership": 5, "marksmanship": 4.5, "radio": 3, "observation": 4},
    "platoon_sergeant": {"leadership": 6, "marksmanship": 5, "observation": 5, "radio": 4},
    "first_sergeant": {"leadership": 6.5, "radio": 4},
    "sergeant_major": {"leadership": 7, "radio": 4},
    "officer": {"leadership": 5.5, "radio": 5.5, "observation": 4},
    "company_commander": {"leadership": 6, "radio": 6},
    "sniper": {"marksmanship": 7.5, "stealth": 7, "observation": 7, "fitness": 5},
    "commando": {"stealth": 6.5, "melee": 7, "demolitions": 6, "marksmanship": 6, "fitness": 7.5, "observation": 5.5},
    "scout": {"stealth": 7.5, "observation": 7.5, "marksmanship": 6, "fitness": 7, "melee": 5.5},
    "paratrooper": {"marksmanship": 6, "fitness": 7.5, "melee": 6, "stealth": 5.5, "demolitions": 4.5},
    "saboteur": {"stealth": 7.5, "demolitions": 8, "languages": 6.5, "melee": 6, "radio": 5.5, "observation": 6},
    "engineer": {"demolitions": 7, "fitness": 4.5, "construction": 6},
    "seabee": {"construction": 7, "demolitions": 5, "fitness": 5},
    "flamethrower": {"demolitions": 4, "fitness": 5},
    "medic": {"first_aid": 6.5, "fitness": 4},
    "surgeon": {"first_aid": 9.5},
    "radioman": {"radio": 7},
    "mortarman": {"gunnery": 6},
    "artilleryman": {"gunnery": 6, "fitness": 4},
    "at_soldier": {"marksmanship": 4.5, "stealth": 4},
    "tank_crew": {"gunnery": 6, "driving": 6, "radio": 4},
    "agent": {"stealth": 7.5, "languages": 8, "radio": 6, "observation": 6, "melee": 5.5},
    "partisan": {"stealth": 6, "observation": 5, "demolitions": 4, "fitness": 5},
    "pilot": {"observation": 5, "radio": 4},
    "fighter_pilot": {"observation": 6, "radio": 4, "gunnery": 5},
    "bomber_pilot": {"observation": 5, "radio": 5},
    "bombardier": {"gunnery": 6},
    "air_gunner": {"gunnery": 5.5, "observation": 5},
    "sailor": {"fitness": 5},
    "petty_officer": {"leadership": 5, "gunnery": 4},
    "deck_officer": {"leadership": 5, "radio": 5},
    "ship_captain": {"leadership": 7, "radio": 5},
    "motor_sergeant": {"driving": 7},
    "armourer": {"marksmanship": 5},
    "mp": {"melee": 5, "observation": 5},
    "intel": {"languages": 6, "observation": 5, "radio": 5},
    "politruk": {"leadership": 5},
}
# the special units: most of it, and hard (the keys are data/special.py's ids: a floor under a unit nobody
# is in is no floor)
UNIT_SKILLS = {
    "sas": {"stealth": 7, "melee": 6.5, "demolitions": 6.5, "marksmanship": 6.5, "fitness": 7.5, "radio": 5},
    "commando": {"stealth": 6.5, "melee": 7, "demolitions": 6, "marksmanship": 6, "fitness": 7.5},
    "rangers": {"stealth": 5.5, "melee": 6, "demolitions": 5, "marksmanship": 6, "fitness": 8},
    "brandenburger": {"stealth": 7, "languages": 7, "melee": 6, "demolitions": 5.5, "fitness": 6.5},
    "oss": {"stealth": 7, "languages": 6.5, "radio": 7, "demolitions": 6, "melee": 5.5},
    # (the Jedburgh teams' school: SOE's, whose people the teams were found from)
    "soe": {"stealth": 7, "languages": 7, "radio": 7.5, "demolitions": 6.5, "leadership": 6},
    "lrdg": {"stealth": 6, "driving": 8, "observation": 7, "radio": 6, "fitness": 6.5},
    "chindit": {"stealth": 6, "fitness": 8, "demolitions": 5, "first_aid": 4},
    "raiders": {"stealth": 6, "melee": 6.5, "fitness": 7.5, "marksmanship": 6},
    "night_witches": {"observation": 6},
    # picked volunteers and six months and more at the Central Women's School, where a front-line sniper
    # had a few weeks behind the lines: what the selection and the course gave, and nothing else did
    "women_snipers": {"marksmanship": 8, "stealth": 7.5, "observation": 7.5, "fitness": 5.5},
    "fallschirmjager": {"marksmanship": 5.5, "fitness": 7, "melee": 5},
    # ... and the other armies' paratroops
    "folgore": {"marksmanship": 5.5, "fitness": 7, "melee": 5},
    "teishin": {"marksmanship": 5.5, "fitness": 7, "melee": 5},
}
TRAIT_SKILLS = {"crack_shot": {"marksmanship": 2.0}, "shaky": {"marksmanship": -2.0}, "brawler": {"melee": 2.0},
                "camouflaged": {"stealth": 2.0}, "strong": {"fitness": 2.0}, "clumsy": {"stealth": -2.0},
                "veteran": {"marksmanship": 1.0, "observation": 1.0, "stealth": 0.8, "first_aid": 0.8, "melee": 0.5},
                "green": {"marksmanship": -1.0, "observation": -1.0, "stealth": -1.0}}


def word(v: float) -> str:
    for top, w in WORDS:
        if v < top:
            return w
    return WORDS[-1][1]


def roll(rng, a):
    """A new man's skills: a roll around his general training for each, then his job's and his unit's floors
    (reached with a little spread of their own), then his traits."""
    base = getattr(a, "skill", 5.0)
    s = {}
    for k in SKILLS:
        s[k] = rng.gauss(base * 0.55, 1.6)
    for t in getattr(a, "traits", ()) or ():
        for k, d in TRAIT_SKILLS.get(t, {}).items():
            s[k] += d
    for table in (ROLE_SKILLS.get(a.role, {}), UNIT_SKILLS.get(a.__dict__.get("unit_type") or "", {})):
        for k, floor in table.items():
            # a floor is a floor: his training puts him at it, give or take a little - never far under
            s[k] = max(s[k], floor + max(-0.6, min(0.8, rng.gauss(0, 0.8))))
    # a native speaker's languages are the enemy's - here: the tongues he'd need behind the lines
    for k in s:
        s[k] = round(max(0.0, min(10.0, s[k])), 1)
    a.skills = s
    return s


def level(a, k: SkillKey) -> float:
    """His skill (a save from before skills: worked out from his training)."""
    s = a.__dict__.get("skills") if hasattr(a, "__dict__") else None
    if s is None:
        base = getattr(a, "skill", 5.0)
        floor = ROLE_SKILLS.get(getattr(a, "role", ""), {}).get(k, 0)
        return max(base * 0.6, floor)
    return s.get(k, 3.0)


# ================================================================ learning: what the war teaches the men it spares
# A soldier's steepest lessons are his first days in action; then it flattens.  So every gain closes a share
# of the gap between what he is and the best he could ever be (his ceiling, set by what he was born with),
# and the share is counted in units: a round at a real target is a little, a hit more, a kill, a fight come
# through, an objective taken with few losses much more.  The same deed done over and over in one stretch
# counts for less each time, and a skill can only take in so much in ten minutes: nothing is learned by
# standing at a hedge emptying a rifle.  A tired, hungry, cold or hurt man learns slower; one with a good
# leader beside him faster.  The same sums for every soldier of both armies.
RATE = 0.012                  # the share of the gap one unit closes (a good fight is some fifteen units)
SPAN = 600                    # ten minutes: the stretch over which repetition counts for less
BUDGET = 30.0                 # units a skill takes in at full value in one stretch; past that, a sixth
DEEDS = {
    # deed: ((skill, units), ...)
    "hit": (("marksmanship", 1.0),),
    "kill": (("marksmanship", 3.0), ("observation", 1.0)),
    "close_kill": (("melee", 4.0), ("fitness", 1.0)),
    "tank": (("gunnery", 5.0), ("demolitions", 4.0), ("marksmanship", 2.0)),
    "fight": (("marksmanship", 7.0), ("observation", 7.0), ("stealth", 7.0), ("fitness", 2.0), ("melee", 1.5)),
    "unhit": (("stealth", 5.0), ("observation", 3.0)),
    "objective": (("leadership", 12.0), ("observation", 3.0), ("radio", 2.0)),
    "held": (("leadership", 8.0), ("observation", 3.0), ("construction", 2.0)),
    "ambush": (("leadership", 6.0), ("stealth", 5.0)),
    "saved": (("first_aid", 6.0),),
    "carried": (("first_aid", 3.0), ("fitness", 3.0)),
    "prisoner": (("languages", 3.0), ("leadership", 2.0)),
    "order": (("leadership", 2.0), ("radio", 1.0)),
    "drive": (("driving", 4.0),),
    "repair": (("construction", 4.0), ("driving", 1.0)),
    "fire_mission": (("radio", 5.0), ("gunnery", 4.0)),
    "spotted": (("observation", 2.5),),
    "patrol": (("stealth", 6.0), ("observation", 6.0), ("leadership", 2.0)),
    # failure teaches a little, and takes something out of a man
    "routed": (("stealth", 1.5),),
    "wounded": (("stealth", 2.0), ("observation", 1.5)),
    "lost_men": (("leadership", 3.0),),
}
KNOCKS = {"routed": 0.5, "wounded": 0.6, "lost_men": 0.3}        # what a failure costs his nerve
STRAIN = {"fight": 8.0, "wounded": 6.0, "routed": 5.0, "lost_men": 3.0}     # and what it all adds to the account
DEED_WORD = {
    "hit": "shooting at men who shoot back", "kill": "the men you have hit", "close_kill": "the fight at arm's length",
    "tank": "the tank you stopped", "fight": "a fight come through", "unhit": "coming through it without a scratch",
    "objective": "an objective taken", "held": "a position held", "ambush": "an ambush sprung",
    "saved": "a man you kept alive", "carried": "a man you carried out", "prisoner": "a prisoner taken",
    "order": "orders carried out", "drive": "driving through bad ground", "repair": "a repair done in the field",
    "fire_mission": "a fire mission that landed", "spotted": "seeing them first", "patrol": "a patrol brought back",
    "routed": "running, and living", "wounded": "being hit", "lost_men": "the men you lost", "practice": "practice",
}
FEEL = {
    "marksmanship": "Your hands have stopped shaking on the bolt.",
    "observation": "You have started to see them before they move.",
    "stealth": "You find the low ground now without looking for it.",
    "leadership": "They look at you first when it starts. You have noticed it.",
    "melee": "You are not afraid of the bayonet the way you were.",
    "first_aid": "Your fingers know the knots of a field dressing now.",
    "gunnery": "The gun does what you mean it to.",
    "driving": "You feel the ground through the wheel now.",
    "radio": "The net makes sense to you: who is talking, and where.",
    "fitness": "The pack is the same weight. You carry it further.",
    "demolitions": "You set a charge without counting your fingers afterwards.",
    "construction": "You dig like a man who has been shelled.",
    "languages": "You catch more of what they shout than you did.",
}


def _exp(a) -> dict:
    """What the war has done to him so far: his fights, what he has taken in lately, what moved and why."""
    e = a.__dict__.get("exp")
    if e is None:
        e = a.__dict__["exp"] = dict(fights=0, span={}, deeds={}, moved={}, cap={}, strain=0.0, strain_t=0,
                                     knocks=0.0, log={})
    return e


def ceiling(a, k: SkillKey) -> float:
    """The best he could ever be at this: what he was born with decides it, so the gifted go further (and
    faster, the gap being wider) and the tails stay tails.  Never less than a little above where he started."""
    e = _exp(a)
    c = e["cap"].get(k)
    if c is not None:
        return c
    g = gift(a)
    c = 6.6 + 1.0 * g.get("talent", 0.0)
    if k in ("marksmanship", "gunnery"):
        c += 0.8 * g.get("eye", 0.0)
    elif k in ("leadership", "observation", "radio"):
        c += 0.9 * g.get("head", 0.0)
    kind = g.get("kind")
    if kind == "natural" and k in ("marksmanship", "observation", "stealth"):
        c = 10.0
    elif kind == "leader" and k == "leadership":
        c = 10.0
    elif kind == "hopeless" and k == "leadership":
        c = min(c, 4.2)                            # (he gets a little better at it.  Not enough.)
    elif kind == "dud" and k in ("marksmanship", "observation"):
        c = min(c, 4.5)
    if a.is_player:
        c = max(c, 8.0)                            # (the player's man is always worth teaching)
    c = e["cap"][k] = round(max(4.0, min(10.0, max(c, level(a, k) + 1.2))), 2)
    return c


def learn_mult(a) -> float:
    """How fast he is taking it in today: a clear head, and a leader worth learning from."""
    if not hasattr(a, "body"):
        return 1.0
    m = _state(a)[2]
    sq = a.squad
    if sq is not None:
        ld = sq.leader
        if ld is not None and ld is not a and ld.active:
            m *= 0.8 + 0.04 * effective(ld, "tactics")
    return m


def use(game, a, k: SkillKey, amount: float = 1.0, why: str | None = None) -> float:
    """He has done it, or done it well: `amount` units of the lesson, toward his ceiling.  The first units in
    any ten minutes count in full, the rest hardly at all.  Returns what he gained.  The player hears when
    it tells."""
    k = _SKILL_ALIAS.get(k, k)
    if k not in SKILLS:
        return 0.0
    s = a.__dict__.get("skills")
    if s is None or amount <= 0:
        return 0.0
    old = s.get(k, 3.0)
    cap = ceiling(a, k)
    if old >= cap:
        return 0.0
    e = a.__dict__["exp"]
    t = game.turn
    sp = e["span"].get(k)
    if sp is None or not 0 <= t - sp[0] <= SPAN:
        sp = e["span"][k] = [t, 0.0]
    full = min(amount, max(0.0, BUDGET - sp[1]))
    sp[1] += amount
    units = (full + (amount - full) / 6.0) * learn_mult(a)
    gain = RATE * units * (cap - old)
    if gain <= 0:
        return 0.0
    new = min(cap, old + gain)
    s[k] = new
    mv = e["moved"].get(k)
    if mv is None or t - mv[0] > 3600:
        mv = e["moved"][k] = [t, why or "practice", 0.0, 0.0]
    mv[0] = t
    mv[2] += gain
    if why and gain >= mv[3]:
        mv[1], mv[3] = why, gain                   # (what moved it most, for the skills page and the record)
    if a.is_player and word(new) != word(old):
        game.msg(f"Your {SKILLS[k][0].lower()} has come on: you're {word(new)} now.", "good")
    return gain


def learn(game, a, deed: DeedKey, weight: float = 1.0) -> float:
    """Something he did came off (or didn't): what it teaches him.  weight is how hard it was - the range,
    the man he hit, the losses it cost.  The nth of the same deed in ten minutes is worth 1/sqrt(n), and
    past the twelfth next to nothing: a man learns from a fight, not from a tally."""
    spec = DEEDS.get(deed)
    if spec is None or not hasattr(a, "body") or a.__dict__.get("skills") is None or not a.alive:
        return 0.0
    e = _exp(a)
    t = game.turn
    d = e["deeds"].get(deed)
    if d is None or not 0 <= t - d[0] <= SPAN:
        d = e["deeds"][deed] = [t, 0]
    d[1] += 1
    w = max(0.0, weight) / math.sqrt(d[1]) * (1.0 if d[1] <= 12 else 0.08)
    total = 0.0
    for k, units in spec:
        total += use(game, a, cast(SkillKey, k), units * w, deed)
    e["log"][deed] = e["log"].get(deed, 0) + 1
    if deed in STRAIN:
        _strain(e, t, STRAIN[deed])
    if deed in KNOCKS:
        e["knocks"] = min(3.0, e["knocks"] + KNOCKS[deed])
    if deed == "fight":
        e["fights"] += 1
        e["knocks"] *= 0.7                          # (he came through another: the last fright fades)
    a.__dict__.pop("_eff", None)
    return total


def _strain(e, t, add=0.0) -> float:
    """The account that only rest pays off: every fight goes on it, and a quiet hour takes fourteen off."""
    v = max(0.0, e["strain"] - max(0, t - e["strain_t"]) * 0.004) + add
    e["strain"], e["strain_t"] = min(140.0, v), t
    return e["strain"]


def seasoning(a) -> float:
    """What experience has done to his nerve, in points: the steadiness of a man who has come through a few
    fights (most of it from the first three), less the frights that haven't faded, less combat exhaustion -
    the old hand who has seen too much, without a rest, and has started to shake."""
    e = a.__dict__.get("exp")
    if e is None:
        return 0.0
    now = a.body.__dict__.get("now", 0)
    strain = max(0.0, e["strain"] - max(0, now - e["strain_t"]) * 0.004)
    return 1.3 * (1.0 - math.exp(-e["fights"] / 3.0)) - e["knocks"] * 0.5 - min(3.0, max(0.0, strain - 50.0) / 25.0)


def killed(game, killer, victim) -> None:
    """A man he hit is dead: worth more at range, more if it was the gun or the officer, and something else
    again with a bayonet."""
    if not hasattr(killer, "body") or killer.side == victim.side:
        return
    d = max(abs(killer.x - victim.x), abs(killer.y - victim.y))
    if d <= 1:
        learn(game, killer, "close_kill", 1.0)
        return
    w = victim.weapon
    hard = w is not None and w.t.kind == "gun" and w.t.cat in ("lmg", "hmg", "sniper")
    learn(game, killer, "kill", 0.7 + min(1.0, d / 40.0) + (0.6 if hard or victim.rank >= 8 else 0.0))


def laid_up(a, days) -> None:
    """Weeks on his back: wind and the edge of the hands go a little; what he knows he keeps."""
    s = a.__dict__.get("skills")
    if s is None or days <= 3:
        return
    back = min(1.0, days / 60.0)
    for k, v in (("fitness", 1.2), ("marksmanship", 0.4), ("melee", 0.5), ("stealth", 0.3)):
        s[k] = round(max(0.0, s.get(k, 3.0) - v * back), 2)
    e = _exp(a)
    e["strain"], e["knocks"] = 0.0, e["knocks"] * 0.5      # (and it is a rest, of a kind)


def moved(a, k: SkillKey, turn: int, within: int = 3600) -> tuple[float, str] | None:
    """(how much, what did it) if this skill has come on lately - for the skills page."""
    e = a.__dict__.get("exp")
    mv = e["moved"].get(k) if e else None
    if mv is None or turn - mv[0] > within or mv[2] < 0.05:
        return None
    return mv[2], DEED_WORD.get(mv[1], mv[1])


def lessons(a, since: int | None = None) -> list[tuple[str, float, str]]:
    """What he has got better at and why, most first: [(skill name, how much, why)] - for the record."""
    e = a.__dict__.get("exp")
    if not e:
        return []
    out: list[tuple[str, float, str]] = []
    for raw_k, mv in e["moved"].items():
        k = _SKILL_ALIAS.get(raw_k, raw_k)
        if k in SKILLS and mv[2] >= 0.1 and (since is None or mv[0] >= since):
            out.append((SKILLS[k][0], mv[2], DEED_WORD.get(mv[1], mv[1])))
    return sorted(out, key=lambda r: -r[1])


def after_fight(game, a, start) -> None:
    """The quiet after it: the player is told, in his own head and his pocket diary, what it has made of him."""
    e = a.__dict__.get("exp")
    if e is None or not a.is_player:
        return
    best = None
    for k, mv in e["moved"].items():
        if mv[0] >= start and mv[2] >= 0.12 and (best is None or mv[2] > best[1]) and k in FEEL:
            best = (k, mv[2])
    if best is None or game.turn - e.get("told", -9999) < 300:
        return
    e["told"] = game.turn
    from . import speechdir
    felt = speechdir.narrate(game, "feel_" + best[0], FEEL[best[0]])      # (several ways of saying it)
    game.msg(felt, "good")
    try:
        from . import diary
        diary.entry(game, "learned", felt)
    except Exception:
        pass


# ---------------------------------------------------------------- what they do (small helpers the systems use)
def stealth_mult(a) -> float:
    """On the chance of being noticed: 1.4 for a clumsy novice, about 1 for a trained man, 0.5 for a master
    (and a man dead on his feet is a clumsy one)."""
    return max(0.45, 1.5 - effective(a, "stealth") * 0.105)


def observe_mult(a) -> float:
    """On how quickly he notices things: 0.6 untrained, 1.0 competent, 1.45 for a master (awake and fed)."""
    return 0.5 + effective(a, "awareness") * 0.1


def fitness_mult(a) -> float:
    """On how fast he tires: 1.2 unfit, 1.0 competent, 0.75 for the fittest."""
    return max(0.72, 1.25 - level(a, "fitness") * 0.05)


# ================================================================ competence: who he is, and how he is today
# an ability is a blend of the skills above; the channel says what wears it down (the hands or the head)
ABILITIES = {
    "shooting": ("body", (("marksmanship", 1.0),)),
    "gunnery": ("body", (("gunnery", 1.0),)),
    "handling": ("body", (("marksmanship", 0.55), ("fitness", 0.15), ("_training", 0.30))),
    "melee": ("body", (("melee", 0.8), ("fitness", 0.2))),
    "fitness": ("body", (("fitness", 1.0),)),
    "driving": ("body", (("driving", 1.0),)),
    "demolitions": ("body", (("demolitions", 1.0),)),
    "stealth": ("body", (("stealth", 1.0),)),
    "awareness": ("mind", (("observation", 1.0),)),
    "fieldcraft": ("mind", (("stealth", 0.5), ("observation", 0.5))),
    "aid": ("mind", (("first_aid", 1.0),)),
    "radio": ("mind", (("radio", 1.0),)),
    "tactics": ("mind", (("leadership", 0.75), ("observation", 0.15), ("radio", 0.10))),
    "judgement": ("mind", (("_training", 0.45), ("observation", 0.30), ("leadership", 0.25))),
    "nerve": ("nerve", ()),
}
SKILL_CHANNEL = {"marksmanship": "body", "gunnery": "body", "melee": "body", "fitness": "body", "driving": "body",
                 "demolitions": "body", "stealth": "body", "construction": "body", "observation": "mind",
                 "first_aid": "mind", "radio": "mind", "leadership": "mind", "languages": "mind"}

# what each thing costs a man at its worst, as a share of what his hands can do, of what his head can do,
# and of his aim (the aim column leaves out what combat.dispersion already counts: pain, lost blood, cold,
# fire coming in, a heaving chest).  They multiply: a cold, hungry, sleepless man is all three.
#                 hands  head   aim     from .. to
WEAR = {
    "sleep":     (0.25, 0.40, 0.15),   # sleep debt 30 .. 100
    "groggy":    (0.10, 0.20, 0.00),   # just woken
    "hunger":    (0.15, 0.20, 0.12),   # 40 .. 100
    "thirst":    (0.20, 0.28, 0.15),   # 40 .. 100
    "cold":      (0.35, 0.30, 0.00),   # 36.0 .. 33.0 C
    "heat":      (0.25, 0.30, 0.15),   # 38.5 .. 40.5 C
    "fever":     (0.30, 0.35, 0.28),   # infection 25 .. 100 (sepsis: all of it and more)
    "pain":      (0.25, 0.25, 0.00),   # 20 .. 100, less the morphine
    "blood":     (0.40, 0.35, 0.00),   # 4500 .. 2500 ml
    "shock":     (0.30, 0.30, 0.00),   # 40 .. 160
    "drink":     (0.30, 0.40, 0.00),   # alcohol 0 .. 3.5
    "morphine":  (0.10, 0.25, 0.10),   # 15 .. 140 pain-relief points (1 syrette ~ 40-60)
    "fatigue":   (0.20, 0.15, 0.00),   # 50 .. 100
    "fire":      (0.20, 0.35, 0.00),   # suppression 20 .. 100 (a steady man loses less of his head)
    "fear":      (0.10, 0.25, 0.10),   # morale 35 .. 0
    "stunned":   (0.30, 0.40, 0.00),
    "hit":       (0.05, 0.20, 0.05),   # hit in the last half minute: shaken
}
FLOOR = 0.25                           # nobody is worth less than a quarter of himself while he's conscious
NCO_ROLES = ("squad_leader", "platoon_sergeant", "first_sergeant", "sergeant_major", "officer", "company_commander",
             "petty_officer", "deck_officer", "ship_captain", "politruk")
# what goes wrong with a man who should never have been given men (and how often, against the others)
FLAWS = (("overpromoted", 3.0), ("appointee", 2.0), ("coward", 2.0), ("drunk", 1.5), ("martinet", 1.5),
         ("glory", 1.5))
RATES = dict(natural=0.012, dud=0.03, hopeless=0.06, born_leader=0.05)


def _span(v, lo, hi) -> float:
    """0 at lo, 1 at hi (either way round)."""
    if hi == lo:
        return 0.0
    x = (v - lo) / (hi - lo)
    return 0.0 if x <= 0 else 1.0 if x >= 1 else x


def is_leader(a) -> bool:
    return getattr(a, "role", "") in NCO_ROLES or getattr(a, "rank", 0) >= 3


def endow(a) -> GiftDict:
    """What he was born with and how long he's been in, once, kept on him as a.gift.

    Seeded from the man himself, not from the battle's dice: making an army must not change what the
    battle then rolls.  Called at his creation (spawn.make_soldier), and the first time anyone asks about a
    man from a save made before this.  The same roll for every soldier of every army.
    """
    d = a.__dict__
    g = d.get("gift")
    if g is not None:
        return g
    s = d.get("skills")
    rng = random.Random(zlib.crc32(f"{a.id}:{a.name}:{a.nation}:gift".encode()))
    talent = rng.gauss(0.0, 1.0)
    if rng.random() < 0.06:
        talent *= 2.2                              # (the tails are real: a few men are far from the middle)
    talent = max(-3.0, min(3.0, talent))
    eye = rng.gauss(0.0, 1.0)                      # the shot's own gift
    head = rng.gauss(0.0, 1.0)                     # the head for it: reading ground and men
    nerve = rng.gauss(0.0, 1.0)
    u_tail, u_flaw, u_a, u_b = rng.random(), rng.random(), rng.random(), rng.random()
    g: GiftDict = {"talent": round(talent, 2), "eye": round(eye, 2), "head": round(head, 2),
                   "nerve": round(nerve, 2), "kind": None, "flaw": None, "train": 0.0}
    d["gift"] = g
    if s is None or a.is_player:
        return g                                   # (a save from before skills; and the player is who he makes himself)
    rank = getattr(a, "rank", 0)
    service = min(6, rank)                         # his stripes stand for his years
    leader = is_leader(a)

    def add(k, v):
        s[k] = round(max(0.0, min(10.0, s.get(k, 3.0) + v)), 1)

    def at_least(k, v):
        s[k] = round(max(s.get(k, 0.0), min(10.0, v)), 1)
    for k, w in (("marksmanship", 0.75), ("observation", 0.75), ("stealth", 0.6), ("melee", 0.6), ("fitness", 0.5),
                 ("gunnery", 0.5), ("first_aid", 0.3)):
        add(k, talent * w)
    add("marksmanship", eye * 0.7 + service * 0.18)
    add("gunnery", eye * 0.4)
    add("observation", head * 0.3 + service * 0.2)
    add("stealth", service * 0.12)
    add("first_aid", service * 0.1)
    add("leadership", head * 1.1 + talent * 0.3 + service * 0.2 + max(0, rank - 8) * 0.15)
    if rank >= 8:
        at_least("marksmanship", 3.8 + u_b)        # (an officer has been through the same ranges as his men)
    # (a.skill, his unit's general standard, is left as rolled: the armies are built on it, and a battle
    # set up from the same seed must come out as it did.  What he adds to it of his own is kept beside it.)
    g["train"] = round(talent * 0.5 + service * 0.15, 2)
    floors = ROLE_SKILLS.get(a.role, {})
    for k, floor in floors.items():
        if floor >= 5:
            at_least(k, floor - 0.8)               # (a trade is a trade: nobody is passed out as a sniper who can't shoot)
    # ---- the extremes
    if not leader and rank <= 2:
        if u_tail < RATES["natural"]:
            # the boy from nowhere who turns out to be the best soldier in the regiment
            g["kind"] = "natural"
            at_least("marksmanship", 8.8 + u_a)
            at_least("observation", 8.0 + u_b)
            at_least("stealth", 7.5 + u_b)
            at_least("fitness", 6.5)
            at_least("melee", 6.0)
            g["train"] = max(g["train"], 8.0 - a.skill)
            a.bravery = max(a.bravery, 88.0)
            g["nerve"] = max(g["nerve"], 2.0)
        elif u_tail > 1 - RATES["dud"] and floors.get("marksmanship", 0) < 5 and not d.get("unit_type"):
            g["kind"] = "dud"                      # and the one who should have been left at the depot
            s["marksmanship"] = round(min(s["marksmanship"], 1.2 + u_a), 1)
            s["observation"] = round(min(s["observation"], 1.5 + u_b), 1)
            g["train"] = min(g["train"], 2.5 - a.skill)
            g["nerve"] = min(g["nerve"], -1.6)
    elif leader:
        if u_tail < RATES["hopeless"]:
            g["kind"] = "hopeless"
            flaws = [f for f in FLAWS if f[0] != "appointee" or rank >= 8]
            x = u_flaw * sum(w for _, w in flaws)
            for f, w in flaws:
                x -= w
                if x <= 0:
                    break
            g["flaw"] = f
            s["leadership"] = round(0.8 + u_a * 1.8, 1)
            s["observation"] = round(min(s["observation"], 2.5 + u_b * 1.5), 1)
            if f == "coward":
                a.bravery = min(a.bravery, 12.0 + u_b * 12)
                g["nerve"] = min(g["nerve"], -2.0)
            elif f in ("glory", "martinet"):
                a.bravery = max(a.bravery, 78.0)
                g["nerve"] = max(g["nerve"], 0.8)
        elif u_tail > 1 - RATES["born_leader"]:
            g["kind"] = "leader"
            at_least("leadership", 8.4 + u_a * 1.3)
            at_least("observation", 6.5 + u_b)
            g["train"] = max(g["train"], 7.0 - a.skill)
            g["nerve"] = max(g["nerve"], 0.8)
    return g


def gift(a) -> GiftDict:
    g = a.__dict__.get("gift")
    return g if g is not None else endow(a)


def refresh(a) -> None:
    """Forget what was worked out (a test or a screen that has just changed him)."""
    a.__dict__.pop("_eff", None)
    a.__dict__.pop("_wear", None)


def _wear(a) -> tuple:
    """(hands, head, aim): what's left of him today, 1.0 a fit man on a quiet morning."""
    b = a.body
    bd = b.__dict__
    ai = a.ai
    w = []
    v = ai.get("sleep_debt", 0.0)
    if v > 30:
        w.append(("sleep", _span(v, 30, 100)))
    if ai.get("groggy_until", 0) > 0:
        w.append(("groggy", 1.0))
    needs = ai.get("needs")
    sick = 0.0
    if needs:
        v = needs.get("hunger", 0.0)
        if v > 40:
            w.append(("hunger", _span(v, 40, 100)))
        v = needs.get("thirst", 0.0)
        if v > 40:
            w.append(("thirst", _span(v, 40, 100)))
        sick = needs.get("infection", 0.0)
    t = bd.get("temp", 37.0)
    if t < 36.0:
        w.append(("cold", _span(t, 36.0, 33.0)))
    elif t > 38.5:
        w.append(("heat", _span(t, 38.5, 40.5)))
    if b.wounds:
        sick = max(sick, b.infection())
    if bd.get("sepsis"):
        sick = max(sick, 100.0)
    if sick > 25:
        w.append(("fever", _span(sick, 25, 100)))
    v = b.pain - b.morphine
    if v > 20:
        w.append(("pain", _span(v, 20, 100)))
    if b.blood < 4500:
        w.append(("blood", _span(b.blood, 4500, 2500)))
    v = bd.get("shock", 0.0)
    if v > 40:
        w.append(("shock", _span(v, 40, 160)))
    v = b.alcohol + (0.9 if (a.__dict__.get("gift") or {}).get("flaw") == "drunk" else 0.0)
    if v > 0:
        w.append(("drink", _span(v, 0, 3.5)))
    if b.morphine > 15.0:
        w.append(("morphine", _span(b.morphine, 15.0, 140.0)))
    if a.fatigue > 50:
        w.append(("fatigue", _span(a.fatigue, 50, 100)))
    if b.stunned:
        w.append(("stunned", 1.0))
    hands = head = aim = 1.0
    for k, x in w:
        c = WEAR[k]
        hands *= 1 - c[0] * x
        head *= 1 - c[1] * x
        aim *= 1 - c[2] * x
    return max(FLOOR, hands), max(FLOOR, head), max(FLOOR, aim), [k for k, x in w if x >= 0.35]


def training(a) -> float:
    """His general standard as a soldier: his unit's (a.skill) and what he has added to it himself."""
    return max(1.0, min(10.0, a.skill + (a.__dict__.get("gift") or {}).get("train", 0.0)))


def _nerve_base(a, g) -> float:
    n = a.bravery * 0.05 + training(a) * 0.25 + 1.2 + g["nerve"] * 0.9
    tr = a.traits
    if "veteran" in tr:
        n += 1.0
    if "green" in tr:
        n -= 1.2
    if "brave" in tr:
        n += 1.0
    if "exp" in a.__dict__:
        n += seasoning(a)                          # (what his fights have made of his nerve, and unmade)
    return max(0.0, min(10.0, n))


def _state(a) -> list:
    """[turn, hands, head, aim, worn, nerve, {ability: value}] - worked out once a turn, when asked."""
    d = a.__dict__
    now = a.body.__dict__.get("now", 0)
    st = d.get("_eff")
    if st is not None and st[0] == now:
        return st
    g = d.get("gift")
    if g is None:
        g = endow(a)
    slow = d.get("_wear")
    if slow is None or not 0 <= now - slow[0] < 8:
        slow = d["_wear"] = (now,) + _wear(a)      # (the slow account: looked at again every few seconds)
    hands, head, aim, worn = slow[1], slow[2], slow[3], slow[4]
    # fire coming in and fear are the quick ones: they go on top of the slow account
    nerve = _nerve_base(a, g)
    keep = 1.25 - nerve * 0.085                    # a steady man keeps more of his head under fire
    sup = a.suppression
    if sup > 20:
        x = _span(sup, 20, 100) * keep
        hands *= 1 - WEAR["fire"][0] * x
        head *= 1 - WEAR["fire"][1] * x
    if a.morale < 35:
        x = _span(a.morale, 35, 0)
        hands *= 1 - WEAR["fear"][0] * x
        head *= 1 - WEAR["fear"][1] * x
        aim *= 1 - WEAR["fear"][2] * x
    if now - a.hit_turn < 30:
        hands *= 1 - WEAR["hit"][0]
        head *= 1 - WEAR["hit"][1] * keep
        aim *= 1 - WEAR["hit"][2]
    st = d["_eff"] = [now, max(FLOOR, hands), max(FLOOR, head), max(FLOOR, aim), worn,
                      max(0.0, nerve * (0.55 + 0.45 * max(FLOOR, head))), {}]
    return st


def condition(a) -> tuple:
    """(hands, head, aim) as shares of himself: what no sleep, no food, cold, fever, pain and fear leave."""
    if not hasattr(a, "body"):
        return 1.0, 1.0, 1.0
    st = _state(a)
    return st[1], st[2], st[3]


def worn(a) -> list:
    """What is telling on him most, as keys of WEAR (for a staff screen, or a test)."""
    return list(_state(a)[4]) if hasattr(a, "body") else []


def effective(a, ability: AbilityKey) -> float:
    """How good he is at this, now: 0 (useless) to 10.  The one question every system asks."""
    if not hasattr(a, "body"):
        sk: SkillKey = cast(SkillKey, ability) if ability in SKILLS else "gunnery"
        return level(a, sk)     # (a vehicle: its crew's gunnery)
    st = _state(a)
    v = st[6].get(ability)
    if v is not None:
        return v
    if ability == "nerve":
        v = st[5]
    else:
        spec = ABILITIES.get(ability)
        if spec is None:
            ch = SKILL_CHANNEL.get(ability, "mind")
            base = level(a, cast(SkillKey, ability)) if ability in SKILLS else 3.0
        else:
            ch, base = spec[0], 0.0
            for k, w in spec[1]:
                base += w * (training(a) if k == "_training" else level(a, cast(SkillKey, k)))
            if ability == "judgement":
                base += 0.6 * (a.__dict__.get("gift") or {}).get("head", 0.0)
        v = max(0.0, min(10.0, base * (st[1] if ch == "body" else st[2])))
    st[6][ability] = v
    return v


def natural(a, ability: AbilityKey) -> float:
    """The same with nothing wrong with him: what he is, not how he is."""
    if not hasattr(a, "body"):
        return effective(a, ability)
    if ability == "nerve":
        return _nerve_base(a, gift(a))
    spec = ABILITIES.get(ability)
    if spec is None:
        return level(a, cast(SkillKey, ability)) if ability in SKILLS else 3.0
    base = sum(w * (training(a) if k == "_training" else level(a, cast(SkillKey, k))) for k, w in spec[1])
    if ability == "judgement":
        base += 0.6 * gift(a).get("head", 0.0)
    return max(0.0, min(10.0, base))


# ---------------------------------------------------------------- what the systems do with it
def aim_mult(a, hmg=False) -> float:
    """On the whole error of a shot: 1.9 for a man who has never fired, 1.0 at 5, 0.64 a marksman, 0.42 for
    the best there is - and worse for whatever is wrong with him that the aim doesn't already count."""
    if not hasattr(a, "body"):
        return 1.0
    st = _state(a)
    return max(0.42, 1.9 - level(a, "gunnery" if hmg else "marksmanship") * 0.18) / st[3]


def aim_time_mult(a, hmg=False) -> float:
    """On the time to build the aim: 1.25 green, 1.0 at 5, 0.65 a master; slower with numb or shaking hands."""
    if not hasattr(a, "body"):
        return 1.0
    st = _state(a)
    return max(0.62, 1.35 - level(a, "gunnery" if hmg else "marksmanship") * 0.07) / max(0.5, st[1] * 0.5 + 0.5)


def recoil_mult(a) -> float:
    """On how far the muzzle climbs: a trained shoulder holds it down."""
    return max(0.55, 1.35 - effective(a, "shooting") * 0.07)


def handling_mult(a) -> float:
    """On the time for a reload, a stoppage, a change of weapon: 1.35 all thumbs, 1.0 at 5, 0.7 drilled."""
    return max(0.68, 1.42 - effective(a, "handling") * 0.085)


def throw_mult(a) -> float:
    """On where a thrown grenade lands."""
    return max(0.7, 1.3 - effective(a, "handling") * 0.06)


def suppress_mult(a) -> float:
    """On what fire coming in does to him: 1.35 a frightened boy, 1.0 at 5, 0.6 a man who has stopped caring."""
    if not hasattr(a, "body"):
        return 1.0
    return max(0.55, 1.5 - effective(a, "nerve") * 0.1)


def steady_mult(a) -> float:
    """On how fast he gets his head back up after it: 0.7 .. 1.45."""
    if not hasattr(a, "body"):
        return 1.0
    return 0.6 + effective(a, "nerve") * 0.085


def now(a, k: SkillKey) -> float:
    """A single skill as he can use it today (level() is what he knows; this is what he can do with it)."""
    if not hasattr(a, "body"):
        return level(a, k)
    st = _state(a)
    return level(a, k) * (st[1] if SKILL_CHANNEL.get(k, "mind") == "body" else st[2])


def judge(a) -> str:
    """An officer's word for a man he has watched: for the record, the staff screen, the report."""
    g = gift(a)
    if is_leader(a):
        v = natural(a, "tactics")
        return "an outstanding leader" if v >= 8 else "a sound leader" if v >= 6 else "adequate" if v >= 4.2 else \
            "weak; needs watching" if v >= 2.8 else "unfit to lead men"
    v = (natural(a, "shooting") + natural(a, "fieldcraft") + natural(a, "nerve")) / 3
    return "the best soldier in the company" if g.get("kind") == "natural" else "a first-class soldier" if v >= 7 \
        else "a good soldier" if v >= 5.5 else "a steady soldier" if v >= 4 else "needs watching" if v >= 2.8 \
        else "a liability in the line"
