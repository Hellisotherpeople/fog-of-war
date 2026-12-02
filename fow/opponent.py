"""The man on the other side of the hill.

A battle has a mind over it, and it belongs to a person.  Each side's commander is drawn at the start from
his army's school: how hard he pushes, how much he prepares, whether he likes the dark, what he does with a
beaten company.  He keeps a memory of the ground lost and the patrols sent, and he acts on it: a standing
patrol when the line goes quiet, a preparation shoot before an assault, a counter-attack into ground just
taken, relief for a battalion that has come apart.

None of it is a cheat.  The patrols are real squads with real orders, the shells come off the same support
establishment, the replacements come up the same road.  What the player hears of it is what his own signals
can hear: the enemy net is a voice, not a map.
"""
from __future__ import annotations

import math
import random

from .ai import Order
from .constants import other_side

# the schools, roughly: (push, preparation, night work, relief of the broken, patience)
SCHOOLS = {
    "germany": (0.65, 0.7, 0.7, 0.7, 0.55),
    "ussr": (0.8, 0.6, 0.6, 0.3, 0.3),
    "japan": (0.85, 0.35, 0.85, 0.2, 0.25),
    "usa": (0.45, 0.8, 0.35, 0.7, 0.7),
    "uk": (0.4, 0.8, 0.5, 0.65, 0.8),
    "canada": (0.5, 0.7, 0.4, 0.65, 0.65),
    "australia": (0.6, 0.55, 0.55, 0.6, 0.5),
    "newzealand": (0.55, 0.6, 0.5, 0.6, 0.6),
    "india": (0.5, 0.55, 0.4, 0.5, 0.6),
    "italy": (0.35, 0.55, 0.35, 0.45, 0.3),
    "france": (0.4, 0.6, 0.35, 0.55, 0.5),
    "poland": (0.55, 0.5, 0.6, 0.45, 0.4),
    "finland": (0.6, 0.5, 0.8, 0.5, 0.7),
    "hungary": (0.45, 0.45, 0.4, 0.4, 0.35),
    "romania": (0.4, 0.45, 0.35, 0.3, 0.3),
    "china": (0.4, 0.35, 0.7, 0.3, 0.5),
}
SCHOOL_WORD = {
    "germany": ("a methodical staff officer who rehearses everything and moves by night when he must", "method"),
    "ussr": ("a driver who will spend men like shells and is not moved by the bill", "mass"),
    "japan": ("a night fighter who wants the bayonet and will not call off an attack", "banzai"),
    "usa": ("a careful, well-supported commander who prepares the ground before he moves on it", "fire"),
    "uk": ("a deliberate, dry man who plans by the book and does not hurry", "set_piece"),
    "canada": ("a stubborn assault commander who leans hard on artillery and will not yield taken ground", "fire"),
    "australia": ("an aggressive patrolman who likes the flanks and hates sitting in a trench", "flank"),
    "newzealand": ("a steady, night-minded soldier who probes quietly before putting his weight in", "night"),
    "india": ("a disciplined regular who holds a ridge cleanly and counter-attacks by company", "steady"),
    "italy": ("a cautious officer short of transport and guns who waits for support that is slow to come", "cautious"),
    "france": ("an artillery-trained officer who trusts fixed lines and prepared fire plans", "set_piece"),
    "poland": ("a sharp, proud tactician who hits hard on the counter-stroke before the line settles", "counter"),
    "finland": ("a forest fighter who works the flanks in the dark and lets the cold do half the work", "motti"),
    "hungary": ("a regular officer trying to hold too much frontage with thin reserves", "thin"),
    "romania": ("a careful commander who digs deep and asks headquarters for guns before moving", "cautious"),
    "china": ("a patient, night-working commander who trades ground to draw a column thin", "attrition"),
}


def intel(game, side) -> dict:
    """What the opposing side's intelligence has actually pieced together about `side`'s commander."""
    st = state(game, side)
    return st.setdefault("intel", dict(clues=[], school=False, flaw=False, tempo=False,
                                       changes=0, last_turn=-1))


def learn(game, side, kind: str, clue: str, source: str = "signals") -> bool:
    """Record a confirmed intelligence clue about `side`'s commander without leaking unseen truth."""
    st = state(game, side)
    d = intel(game, side)
    if kind == "school":
        d["school"] = True
    elif kind == "flaw" and st.get("flaw"):
        d["flaw"] = True
    elif kind == "tempo":
        d["tempo"] = True
    elif kind == "change":
        d["changes"] = d.get("changes", 0) + 1
        d["flaw"] = False
    entry = f"{clue} ({source})"
    if entry not in d["clues"]:
        d["clues"].append(entry)
        d["clues"] = d["clues"][-8:]
        d["last_turn"] = game.turn
        return True
    return False


def dossier_lines(game, side=None) -> list[tuple[str, tuple[int, int, int] | None]]:
    """Readable intelligence summary on the enemy commander for the war map / command screens."""
    if side is None:
        p = getattr(game, "player", None)
        if p is None:
            return []
        side = other_side(p.side)
    st = state(game, side)
    d = intel(game, side)
    out = [("OPPOSING COMMANDER (INTEL)", (225, 195, 130))]
    if not d["clues"] and not d["school"] and not d["tempo"]:
        out.append(("Nothing confirmed yet. Listen to their radio net or question prisoners.", (145, 140, 125)))
        return out
    if d["school"]:
        school_txt = SCHOOL_WORD.get(st.get("nation"), ("a competent, ordinary commander", "ordinary"))[0]
        out.append((f"Profile: {school_txt}.", (215, 205, 175)))
    if d["tempo"]:
        bits = []
        if st.get("push", 0.5) >= 0.68:
            bits.append("pushes hard")
        elif st.get("push", 0.5) <= 0.38:
            bits.append("cautious")
        if st.get("prep", 0.5) >= 0.65:
            bits.append("heavy prep fire")
        if st.get("night", 0.5) >= 0.65:
            bits.append("active at night")
        if st.get("relief", 0.5) >= 0.6:
            bits.append("rotates tired units")
        if bits:
            out.append(("Habits: " + ", ".join(bits) + ".", (200, 195, 165)))
    if d["flaw"] and st.get("flaw"):
        out.append((f"Assessment: {FLAW_WORD[st['flaw']]}.", (235, 175, 125)))
    if d.get("changes"):
        out.append((f"Command changes observed: {d['changes']}.", (220, 180, 140)))
    for c in d["clues"][-3:]:
        out.append((f"  - {c}", (175, 170, 150)))
    return out


def state(game, side):
    vs = game.__dict__.setdefault("opponents", {})
    st = vs.get(side)
    if st is None:
        nat = game.side_nation(side)
        rng = random.Random(f"{side}:{nat}:{game.seed}:commander")     # (a persona, not the battle's die)
        base = SCHOOLS.get(nat, (0.5, 0.5, 0.4, 0.5, 0.5))
        jitter = lambda v: max(0.0, min(1.0, v + rng.uniform(-0.12, 0.12)))
        st = vs[side] = dict(nation=nat, push=jitter(base[0]), prep=jitter(base[1]), night=jitter(base[2]),
                             relief=jitter(base[3]), patience=jitter(base[4]), probes=0, losses=[],
                             probe_turn=-999, relief_turn=-999, fire_turn=-999, net_turn=-999, told=False)
        st["word"] = SCHOOL_WORD.get(nat, ("a competent, ordinary commander", "ordinary"))[0]
    if "ability" not in st:
        _draw(game, side, st)                      # (and a save from before commanders differed in ability)
    return st


FLAWS = ("overpromoted", "appointee", "coward", "drunk", "martinet", "glory")
FLAW_WORD = {
    "overpromoted": "a good battalion commander who was given a regiment",
    "appointee": "a man with friends at headquarters and no feel for a battle",
    "coward": "a commander who has not been forward of his own headquarters",
    "drunk": "a commander his staff cover for after dinner",
    "martinet": "a parade-ground soldier who fights by the timetable",
    "glory": "a man who wants his name in the communiqué and will pay for it in other men",
}


def _draw(game, side, st, n=0):
    """How good he is at it, 0-1.  Most are competent; one in ten should never have had the command, and
    one in twelve is the real thing.  The same roll for both sides; the preset then weighs the enemy's."""
    rng = random.Random(f"{side}:{st.get('nation')}:{game.seed}:ability:{n}")
    u = rng.random()
    st["flaw"] = None
    if u < 0.10:
        st["ability"] = rng.uniform(0.08, 0.26)
        st["flaw"] = rng.choice(FLAWS)
    elif u > 0.92:
        st["ability"] = rng.uniform(0.82, 0.96)
    else:
        st["ability"] = max(0.3, min(0.8, rng.gauss(0.56, 0.11)))
    if side != getattr(game, "player_side", None):
        from . import difficulty
        st["ability"] = max(0.05, min(0.98, st["ability"] * difficulty.get(game, "enemy_skill")))
    st.setdefault("record", dict(won=0, lost=0))
    st.pop("_mind", None)
    if st["flaw"]:
        st["word"] = FLAW_WORD[st["flaw"]]
    elif st["ability"] > 0.8:
        st["word"] = "a commander who reads a battle and is usually a move ahead of it"
    elif n:
        st["word"] = "a new man, sent up to put it right"


def note(game, side, what):
    """An attack thrown back, ground lost, ground taken: it goes on the commander's account - and a man who
    keeps failing is relieved by the people above him, as his own sergeants are by him."""
    st = state(game, side)
    rec = st.setdefault("record", dict(won=0, lost=0))
    rec["won" if what == "win" else "lost"] += 1
    p = game.player
    cmd = getattr(game, "command", None)
    if p is not None and side == p.side and cmd is not None and cmd.is_top_commander(game):
        return                                     # (the player's own battle: politics.py is who relieves him)
    if rec["lost"] - rec["won"] >= 4 and game.turn - st.get("sacked_turn", -99999) > 1800:
        from .judgement import side_commander
        if side_commander(game, side) is not None:
            return                                 # (he's on the field: his fate is the battle's, or yours)
        st["sacked_turn"] = game.turn
        st["sacked"] = st.get("sacked", 0) + 1
        st["record"] = dict(won=0, lost=0)
        _draw(game, side, st, st["sacked"])
        if p is not None and p.alive and side == p.side:
            game.msg("Word comes down: the old man has been relieved. There's a new commander at the "
                     "headquarters tonight.", "radio")
        else:
            net(game, side, "all stations: change of command. Wait for orders.", important=True)
            learn(game, side, "change", "Headquarters relieved their sector commander; new voice on the net", "signals")
            from . import diary
            diary.entry(game, "intel", "Signals caught a change of command on the enemy net tonight.")


def net(game, side, text, important=False):
    """What the player's own signals can hear of that side's voice."""
    p = game.player
    if p is None or not p.alive:
        return
    st = state(game, side)
    if not important and game.turn - st["net_turn"] < 90:
        return
    st["net_turn"] = game.turn
    from .command import has_radio
    heard = any(a.side == p.side and a.active and not a.downed and has_radio(a)
                for a in game.near(p.x, p.y, 8))
    if heard and state(game, side).get("told_enemy", True):
        if side != p.side:
            game.msg(f"Enemy net: {text}", "radio")
            low = text.lower()
            if "fire plan" in low:
                learn(game, side, "tempo", "Pre-registered fire plan ordered before moving", "signals")
            elif "patrol" in low:
                learn(game, side, "tempo", "Frequent standing patrols out to feel the line", "signals")
            elif "relieved" in low:
                learn(game, side, "tempo", "Rotates and makes up battered sections promptly", "signals")
            elif "change of command" in low:
                learn(game, side, "change", "Sector commander replaced", "signals")
        else:
            game.msg(f"Command net: {text}", "radio")


def _rear(game, side):
    e = game.home_edge(side)
    return e


def _weak_squad(game, side, squads):
    cands = [q for q in squads if q.members and q.order.kind in ("hold", "idle") and q.kind not in
             ("hq", "staff", "rear", "aid", "supply", "tank") and not q.player_led]
    if not cands:
        return None
    return min(cands, key=lambda q: (q.strength(), q.id))


def _enemy_objective(game, side):
    """Ground of the other side worth walking at, nearest first: their weak point or an unknown one."""
    from .intelligence import objective_owner
    objs = game.map.objectives
    enemy = other_side(side)
    if not objs:
        return None
    scored = []
    for i, ob in enumerate(objs):
        owner = objective_owner(game, side, i)
        if owner == side:
            continue
        scored.append((0 if owner == enemy else 1, i))
    scored.sort()
    return objs[scored[0][1]] if scored else None


def probe(game, side, squads):
    """A standing patrol, sent to find out what the quiet means."""
    st = state(game, side)
    if game.turn - st["probe_turn"] < 240 + int((1 - st["push"]) * 500):
        return
    if game.is_night() and st["night"] < 0.35:
        return
    sq = _weak_squad(game, side, squads)
    ob = _enemy_objective(game, side)
    if sq is None or ob is None or sq.anchor() is None:
        return
    if sq.rep.get("intent", {}).get("mission") == "reserve":
        return
    if game.turn - sq.last_contact < 120 or sq.order.kind in ("attack", "assault"):
        return
    st["probe_turn"] = game.turn
    st["probes"] += 1
    sq.rep["probe"] = game.turn + 300
    o = Order("move", target=(ob.x, ob.y), radius=max(4, ob.radius // 2), issued=game.turn)
    o.mod = {"probe": True}
    sq.order = o
    sq.arrived = False
    net(game, side, f"patrol out toward {ob.name.casefold()}; report by radio.")


def prepare(game, side, squads, owners):
    """A shoot before the assault - if this commander is the sort, and the guns are in range."""
    st = state(game, side)
    if game.turn - st["fire_turn"] < 420 or st["prep"] < 0.55:
        return
    from .intelligence import objective_owner
    objs = game.map.objectives
    enemy = other_side(side)
    aims = [o for i, o in enumerate(objs) if objective_owner(game, side, i) == enemy and not o.contested]
    if not aims:
        return
    at = min(aims, key=lambda o: min((q.anchor() is not None and
                                      math.hypot(q.anchor()[0] - o.x, q.anchor()[1] - o.y) or 999)
                                     for q in squads) if squads else 999)
    from .judgement import fire_plan
    at = fire_plan(game, side, aims, at)           # (on the place the assault is going - if he's thought of it)
    if at is None:
        st["fire_turn"] = game.turn                # the shoot that was never laid on
        return
    support = getattr(game, "support", None)
    if support is None:
        return
    took = support.barrage(side, at.x, at.y, at.radius, 8, delay=30, kinds=("gun", "rocket", "naval"))
    if took:
        st["fire_turn"] = game.turn
        net(game, side, f"fire plan on {at.name.casefold()}; report when the shoot lifts.", important=True)


def relieve(game, side, squads):
    """A company that has come apart is pulled out and made up from the replacement draft."""
    st = state(game, side)
    if game.turn - st["relief_turn"] < 600 or st["relief"] < 0.35:
        return
    # (a company of the line: an aid post down to its surgeon isn't "a company that has come apart")
    broken = [q for q in squads if q.members and q.anchor() is not None and not q.player_led and
              q.kind not in ("hq", "staff", "rear", "aid", "supply") and not q.__dict__.get("no_count") and
              q.order.kind not in ("retreat", "resupply") and q.last_contact >= 0 and
              q.strength() < max(2, q.__dict__.get("initial", 9) * 0.35)]
    if not broken:
        return
    sq = min(broken, key=lambda q: q.strength())
    st["relief_turn"] = game.turn
    from .bonds import replacements
    n = replacements(game, sq)
    if not n:
        return
    e = _rear(game, side)
    if e is not None:
        from .spawn import edge_band_point
        rear_pt = edge_band_point(game, e, game.rng, depth=(6, 16))
        sq.order = Order("move", target=rear_pt, radius=8, issued=game.turn)
        sq.arrived = False
    sq.rep["relieved"] = game.turn + 360
    sq.morale = min(100.0, sq.morale + 12)
    net(game, side, f"{sq.name.casefold()} relieved and made up to strength; {n} replacements up.",
        important=True)


def counter_need(game, side) -> float:
    """How much superiority a defender wants before counter-attacking into lost ground."""
    st = state(game, side)
    need = 1.05 if st["push"] > 0.7 else 1.5 if st["push"] < 0.3 else 1.25
    from .judgement import counter_odds
    return counter_odds(game, side, need)          # (a man who can't judge it throws it away, or never moves)


def tick(game, side, squads, owners):
    """One pass of the commander's mind.  Called from commander_update; cheap."""
    if game.map is None or not squads or game.turn < 60:
        return
    st = state(game, side)
    if not st["told"]:
        st["told"] = True
        net(game, side, "net check.", important=False)
    st["losses"] = [(t, w) for t, w in st["losses"] if game.turn - t < 3600]
    probe(game, side, squads)
    prepare(game, side, squads, owners)
    relieve(game, side, squads)
