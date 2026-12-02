"""Medicine: from a mate's field dressing to the surgeon's table.

Three levels of skill:

  buddy aid   everyone: dressings, tourniquets, sulfa - done roughly.  The untrained
              can overdose a man on morphine and can't run an IV.
  corpsman    medics: pressure-pack chest and head wounds, safe morphine, plasma,
              treat shock, stitch small wounds (some flesh back), triage, and get
              casualties out - dragged, or carried to the aid station.
  surgeon     at an aid station: operations that take ten minutes to an hour -
              wounds closed, blood transfused, ruined limbs saved or taken off.
              Afterwards men heal on the cots over hours and walk back to the line.

The AI does all of this too: medics triage and evacuate, surgeons and orderlies
work the aid station, the walking wounded make their own way back.
"""
from __future__ import annotations

from typing import Any


from .body import BLOOD_MAX, PART_NAME, PARTS

UNTRAINED, TRAINED, MEDIC, SURGEON = 0, 1, 2, 3


def skill(a) -> int:
    """What he can do for a wound: his first-aid skill (skills.py) - a surgeon's table needs the surgeon's
    training and an aid post as well."""
    if a.role == "surgeon":
        return SURGEON
    from .skills import level
    fa = level(a, "first_aid")
    if a.role == "medic" or fa >= 6.0:
        return MEDIC
    if fa >= 3.0 or a.rank >= 3 or "veteran" in a.traits:
        return TRAINED
    return UNTRAINED


def skill_name(s: int) -> str:
    return ("buddy aid", "first aid", "corpsman", "surgeon")[s]


def _parts(b):
    """The body's parts, less any already amputated (a stump isn't a wound)."""
    gone = getattr(b, "amputated", None)
    return [p for p in PARTS if p not in gone] if gone else PARTS


def missing_hp(b) -> int:
    return sum(b.max[p] - b.hp[p] for p in _parts(b))


def needs_care(b) -> float:
    """How badly a body needs a medic (0 = not at all)."""
    if not b.wounds and b.blood >= 4200 and not b.__dict__.get("shock", 0.0):
        return 0.0
    return b.bleed_rate() * 12 + max(0.0, b.effective_pain() - 70) / 3 + max(0.0, 4200 - b.blood) / 60 + \
        (25 if b.unconscious > 0 else 0) + b.infection() * 0.3 + b.__dict__.get("shock", 0.0) * 0.25


TRIAGE = ("immediate", "delayed", "minimal", "expectant")


def triage(b) -> int:
    """0 immediate, 1 delayed, 2 minimal, 3 expectant (the colour of the tag)."""
    if b.dead:
        return 3
    if b.bleed_rate() >= 4 or any(w.arterial and not w.tourniquet for w in b.wounds) or \
            b.__dict__.get("shock", 0) >= 100 or b.blood < 2700:
        return 0
    if b.blood < 3600 or b.__dict__.get("shock", 0) >= 60 or any(w.arterial and w.tourniquet
                                                                for w in b.wounds):
        return 1
    if missing_hp(b) > 20 or b.infection() > 45:
        return 1
    if b.wounds:
        return 2
    return 2


def should_evacuate(b) -> bool:
    """Bad enough to leave the line for: a ruined limb, a chest or head wound, or half a limb gone."""
    parts = _parts(b)
    amp = getattr(b, "amputated", ())
    if b.sepsis or any(getattr(w, "necrosis", False) and w.part not in amp for w in b.wounds):
        return True
    if any(b.hp[p] <= 0 for p in parts):
        return True
    if any(b.hp[p] < b.max[p] * 0.45 for p in parts):
        return True
    return any(w.part in ("torso", "head") and (w.bleed > 0.2 or not w.bandaged) for w in b.wounds) and \
        b.hp["torso"] < b.max["torso"] * 0.7


def needs_surgery(b) -> bool:
    """Wounds a dressing won't fix: chest and head wounds, ruined limbs, lost flesh, gangrene."""
    amp = getattr(b, "amputated", ())
    if b.sepsis or any(getattr(w, "necrosis", False) and w.part not in amp for w in b.wounds):
        return True
    if any(b.hp[p] <= 0 for p in _parts(b)):
        return True
    if missing_hp(b) > 25:
        return True
    return any(w.part in ("torso", "head") and w.bleed > 0.2 for w in b.wounds)


# ====================================================================== first aid

def first_aid(game, medic, patient, item=None) -> int | None:
    """The best thing this man can do for that one, right now.  Returns time taken, or None."""
    from .skills import use
    bleeding = patient.body.bleed_rate()
    cost = _first_aid(game, medic, patient, item)
    if cost:
        use(game, medic, "first_aid", 2.0)
        if medic is not patient and bleeding >= 1.0 and patient.body.bleed_rate() < bleeding * 0.5:
            from .skills import learn
            learn(game, medic, "saved", min(2.0, 0.5 + bleeding / 4.0))     # (a bleed stopped: that one teaches)
    return cost


def _first_aid(game, medic, patient, item=None):
    from . import actions as A
    s = skill(medic)
    b = patient.body
    if s < MEDIC:
        return A.treat(game, medic, patient, item)
    self_aid = medic is patient
    who = "yourself" if (self_aid and medic.is_player) else ("you" if patient.is_player else game.name_of(patient))
    kit = medic.medical("kit")
    # 1. bleeding: pack it properly
    w = b.worst_wound()
    dressing = medic.medical("pressure") or medic.medical("bandage")
    if w is not None:
        limb = w.part not in ("head", "torso")
        if limb and (w.arterial or w.bleed > 6) and w.tourniquet is False:
            if medic.medical("tourniquet"):
                return A.treat(game, medic, patient, medic.medical("tourniquet"))
            if w.arterial and medic.medical("pressure"):
                return A.treat(game, medic, patient, medic.medical("pressure"))
        if w.burn and medic.medical("burn"):
            dressing = medic.medical("burn")
    if w is not None and dressing is not None:
        n = 0
        while b.worst_wound() is not None and n < (4 if kit else 2):
            ww = b.worst_wound()
            ww.bandaged = True
            ww.dress_turn = game.turn
            ww.pressure = ww.arterial and dressing.t.med == "pressure"
            ww.bleed *= 0.02 if ww.part in ("torso", "head") else 0.0
            ww.dirt *= max(0.0, 1.0 - 0.5 * dressing.condition)
            n += 1
            if kit is not None:
                kit.uses -= 1
                if kit.uses <= 0:
                    medic.remove_item(kit)
                    kit = None
                    dressing = medic.medical("pressure") or medic.medical("bandage")
                    if dressing is None:
                        break
            else:
                A._consume(medic, dressing)
                dressing = medic.medical("pressure") or medic.medical("bandage")
                if dressing is None:
                    break
        medic.stats["bandaged"] += n
        game.msg_for(medic, patient, f"pack{'s' if not medic.is_player else ''} {'the wounds' if n > 1 else 'the wound'} "
                                     f"on {who} and bind{'s' if not medic.is_player else ''} {'them' if n > 1 else 'it'} tight",
                     "good")
        return 220 + 120 * n
    # 2. shock and blood loss: plasma
    if b.blood < 3800 and medic.medical("plasma"):
        it = medic.medical("plasma")
        b.heal_blood(it.t.power)
        if b.unconscious > 0 and patient.ai.get("surgery") is None:      # (a man on the table stays under: it is
            b.unconscious = max(0, b.unconscious // 3)                   # the anaesthetic, not the shock)
        A._consume(medic, it)
        game.msg_for(medic, patient, f"hang{'s' if not medic.is_player else ''} a bottle of plasma for {who}", "good")
        return 500
    # 3. pain: a safe dose
    if b.effective_pain() > 70 and b.morphine < 90 and medic.medical("morphine"):
        it = medic.medical("morphine")
        b.morphine += min(it.t.power, 120 - b.morphine)
        A._consume(medic, it)
        game.msg_for(medic, patient, f"give{'s' if not medic.is_player else ''} {who} a measured shot of morphine", "good")
        return 100
    # 4. knocked out: bring him round (never wake a man on the operating table)
    if b.unconscious > 0 and b.blood > 3200 and patient.ai.get("surgery") is None:
        b.unconscious = max(0, b.unconscious - 60)
        game.msg_for(medic, patient, f"slap{'s' if not medic.is_player else ''} {who} awake and talk{'s' if not medic.is_player else ''} {patient.him if not patient.is_player else 'you'} round",
                     "info")
        return 150
    # 4b. broken limbs and dirt
    broken = [w for w in b.wounds if w.fracture and not b.splinted_at(w.part)]
    if broken and medic.find(lambda i: i.t.tool == "splint"):
        it = medic.find(lambda i: i.t.tool == "splint")
        part = max(broken, key=lambda w: w.bleed).part
        b.splint(part, game.turn, it.condition)
        if it.t.uses:
            A._consume(medic, it)
        game.msg_for(medic, patient, f"splint{'s' if not medic.is_player else ''} the broken "
                                     f"{'leg' if 'leg' in part else 'arm'}", "good")
        return 450
    if b.infection() > 30:
        if medic.medical("penicillin"):
            it = medic.medical("penicillin")
            b.antisepsis(1.5, game.turn)
            nd = patient.ai.get("needs")
            if isinstance(nd, dict):
                nd["infection"] = max(0.0, nd.get("infection", 0.0) * 0.25)
            patient.ai["antiseptic_until"] = max(patient.ai.get("antiseptic_until", 0), game.turn + 21600)
            A._consume(medic, it)
            game.msg_for(medic, patient, f"give{'s' if not medic.is_player else ''} {who} penicillin", "good")
            return 260
        if medic.medical("sulfa"):
            it = medic.medical("sulfa")
            b.antisepsis(0.7, game.turn)
            nd = patient.ai.get("needs")
            if isinstance(nd, dict):
                nd["infection"] = max(0.0, nd.get("infection", 0.0) * 0.5)
            patient.ai["antiseptic_until"] = max(patient.ai.get("antiseptic_until", 0), game.turn + 10800)
            A._consume(medic, it)
            game.msg_for(medic, patient, f"clean{'s' if not medic.is_player else ''} and dust{'s' if not medic.is_player else ''} "
                                         f"the wound with sulfa", "good")
            return 220
    # 4c. shock: flat, warm, fluids
    if b.__dict__.get("shock", 0) > 60 and b.blood > 2500 and not b.warm:
        b.set_warm(900)
        game.msg_for(medic, patient, f"lay{'s' if not medic.is_player else ''} {who} flat, feet up, "
                                     f"and wrap{'s' if not medic.is_player else ''} {patient.him if not patient.is_player else 'yourself'} up",
                     "good")
        return 300
    # 5. stitch what can be stitched
    worst = min((p for p in PARTS if 0 < b.hp[p] < int(b.max[p] * 0.7)), key=lambda p: b.hp[p] / b.max[p], default=None)
    if worst is not None and (kit is not None or medic.medical("bandage")):
        gain = min(int(b.max[worst] * 0.2), int(b.max[worst] * 0.7) - b.hp[worst])
        if gain > 0:
            b.hp[worst] += gain
            b.pain = max(0.0, b.pain - gain * 0.5)
            if kit is not None:
                kit.uses -= 1
                if kit.uses <= 0:
                    medic.remove_item(kit)
            else:
                A._consume(medic, medic.medical("bandage"))
            game.msg_for(medic, patient, f"clean{'s' if not medic.is_player else ''} and stitch{'es' if not medic.is_player else ''} "
                                         f"the wound in {who if patient.is_player or self_aid else patient.his} {PART_NAME[worst]}",
                         "good")
            return 400 + gain * 25
    return None


def can_help(game, medic, patient) -> bool:
    b = patient.body
    s = skill(medic)
    w = b.worst_wound()
    if w is not None:
        if medic.medical("bandage") or (s < MEDIC and medic.medical("sulfa")):
            return True
        if w.burn and medic.medical("burn"):
            return True
        if w.arterial and (medic.medical("pressure") or
                           (w.part not in ("head", "torso") and medic.medical("tourniquet"))):
            return True
        candidates = [w] if s >= MEDIC else b.wounds
        if medic.medical("tourniquet") and any(w.part not in ("head", "torso") and
                not w.bandaged and not w.tourniquet and (w.arterial or w.bleed > 6) for w in candidates):
            return True
    if s >= MEDIC:
        if b.blood < 3800 and medic.medical("plasma"):
            return True
        if b.effective_pain() > 70 and b.morphine < 90 and medic.medical("morphine"):
            return True
        if b.unconscious > 0 and b.blood > 3200 and patient.ai.get("surgery") is None:
            return True
        if any(w.fracture and not b.splinted_at(w.part) for w in b.wounds) and \
                medic.find(lambda i: i.t.tool == "splint"):
            return True
        if b.infection() > 30 and (medic.medical("penicillin") or medic.medical("sulfa")):
            return True
        if b.__dict__.get("shock", 0) > 60 and b.blood > 2500 and not b.warm:
            return True
        if any(0 < b.hp[p] < int(b.max[p] * 0.7) for p in PARTS) and (medic.medical("kit") or medic.medical("bandage")):
            return True
    else:
        if b.effective_pain() > 70 and medic.medical("morphine"):
            return True
        if b.blood < 3800 and medic.medical("plasma"):
            return True
        if any(w.fracture and not b.splinted_at(w.part) for w in b.wounds) and \
                medic.find(lambda i: i.t.tool == "splint"):
            return True
    return False


# ====================================================================== the aid station

def aid_posts(game, side):
    """(x, y, rect) of this side's aid stations on the map."""
    m = game.map
    recs = getattr(m, "gen_positions", None) or []
    cache = game.__dict__.get("_aid_posts")
    key = (game.turn, len(recs))
    if not isinstance(cache, dict) or cache.get("_key") != key:
        cache: dict[str, Any] = {"_key": key}
        game.__dict__["_aid_posts"] = cache
    if side in cache:
        return cache[side]
    out = []
    for rec in recs:
        if not rec.get("destroyed") and (rec.get("kind") == "hospital" or
                                         rec.get("kind") == "aid" and rec.get("side") == side):
            out.append((rec["x"], rec["y"], rec["rect"]))
    cache[side] = out
    return out


def nearest_aid(game, a):
    posts = aid_posts(game, a.side)
    if not posts:
        return None
    return min(posts, key=lambda p: max(abs(p[0] - a.x), abs(p[1] - a.y)))


def at_aid_post(game, a) -> bool:
    if getattr(a, "z", 0) != 0:
        return False
    for x, y, (rx, ry, rw, rh) in aid_posts(game, a.side):
        if rx <= a.x < rx + rw and ry <= a.y < ry + rh:
            return True
    return False


def cot_near(game, x, y, radius=10):
    """A free cot (or failing that a free floor tile) at the aid station."""
    from . import tiles as T
    m = game.map
    best = None
    bd = 1e9
    bed = T.ID.get("bed")
    for dx in range(-radius, radius + 1):
        for dy in range(-radius, radius + 1):
            xx, yy = x + dx, y + dy
            if not m.in_bounds(xx, yy) or (xx, yy) in game.soldier_at or (xx, yy) in game.vehicle_at:
                continue
            if not m.walk[xx, yy]:
                continue
            d = abs(dx) + abs(dy) - (20 if m.t[xx, yy] == bed else 0)
            if d < bd:
                bd, best = d, (xx, yy)
    return best


def surgery_time(b) -> int:
    """Ten minutes to an hour on the table."""
    ruined = sum(1 for p in _parts(b) if b.hp[p] <= 0)
    return int(600 + missing_hp(b) * 22 + ruined * 900 + sum(w.bleed for w in b.wounds) * 40)


def begin_surgery(game, surgeon, patient) -> int | None:
    """Put the patient under.  The operation runs as a job on the surgeon."""
    if patient.ai.get("surgery") is not None:
        return None
    from .sustain import take
    if not take(game.sector_for(surgeon), surgeon.side, "medical", 4):
        if patient.is_player or surgeon.is_player:
            game.msg("The surgeon needs dressings, plasma and anaesthetic. The medical stores are exhausted.", "warn")
        return None
    t = surgery_time(patient.body)
    patient.ai["surgery"] = dict(by=surgeon.id, start=game.turn, end=game.turn + t)
    surgeon.ai["operating"] = patient.id
    patient.body.unconscious = max(patient.body.unconscious, t + 30)       # under anaesthetic
    patient.body.morphine = max(patient.body.morphine, 40)
    if game.can_see(patient.x, patient.y) or patient.is_player or surgeon.is_player:
        game.msg_for(surgeon, patient, f"begin{'s' if not surgeon.is_player else ''} to operate on "
                                       f"{'you' if patient.is_player else game.name_of(patient)} "
                                       f"(about {max(10, t // 60)} minutes)", "info")
    return t


def finish_surgery(game, surgeon, patient):
    """What the knife could do."""
    from .body import TOURNIQUET_LOST
    rng = game.rng
    b = patient.body
    b.amputated = set(getattr(b, "amputated", ())) | set(patient.ai.get("amputated", ()))
    patient.ai.pop("surgery", None)
    if surgeon is not None:
        surgeon.ai.pop("operating", None)
    if not patient.alive:
        return "dead"
    s = skill(surgeon) if surgeon is not None else MEDIC
    severity = missing_hp(b) / max(1, sum(b.max.values())) + (0.4 if b.blood < 3000 else 0) + \
        (0.25 if b.sepsis else 0.0) + b.infection() / 300
    p_die = max(0.01, 0.25 * severity - (0.08 if s >= SURGEON else 0))
    if rng.random() < p_die:
        b.dead = True
        b.cause = "wounds, on the operating table"
        game.kill(patient, None)
        game.msg(f"The surgeon straightens up and shakes {getattr(surgeon, 'his', 'his')} head.", "death") if (patient.is_player or
                                                                                 game.can_see(patient.x, patient.y)) else None
        return "died"
    for w in b.wounds:
        w.bleed = 0.0
        w.bandaged = True
    # infection is drained and washed out; gangrene and strangled limbs decide themselves
    for w in b.wounds:
        w.infection *= 0.35
        w.dirt = 0.0
    b.sepsis = False
    b.shock = max(0.0, b.__dict__.get("shock", 0) - 40)
    dead_limb = {w.part for w in b.wounds if w.part not in ("head", "torso") and
                 (w.necrosis or (w.tourniquet and game.turn - getattr(w, "tourniquet_turn", 0) > TOURNIQUET_LOST))}
    b.wounds = [w for w in b.wounds if w.tourniquet or w.part in dead_limb]
    for p in dead_limb:
        if b.hp[p] > 0:
            b.hp[p] = 0
    lost = []
    for p in _parts(b):
        if b.hp[p] <= 0 and p not in ("head", "torso"):
            if p in dead_limb:
                lost.append(p)
            elif rng.random() < (0.45 if s >= SURGEON else 0.2):
                b.hp[p] = int(b.max[p] * 0.3)                   # saved
            else:
                lost.append(p)                                  # amputated
                b.max[p] = max(1, b.max[p])
        elif b.hp[p] < b.max[p] * 0.5:
            b.hp[p] = int(b.max[p] * 0.5)
    b.wounds = []
    for lp in lost:
        b.__dict__.get("splint_turn", {}).pop(lp, None)
    patient.ai["amputated"] = sorted(set(getattr(b, "amputated", ())) | set(lost))
    b.amputated = set(patient.ai["amputated"])                   # (a stump is healed, not a wound to operate on)
    if b.blood < 4200:
        b.heal_blood(4200 - b.blood)                            # transfusion
    b.pain = min(b.pain, 60)
    b.morphine = max(b.morphine, 60)
    b.unconscious = 40
    patient.ai["recovering"] = game.turn
    if patient.is_player:
        game.msg("You come to on a cot, stitched and bandaged. " +
                 (f"Your {', '.join(PART_NAME[p] for p in lost)} is gone." if lost else
                  "The doctor says you'll live."), "good" if not lost else "warn")
    return "amputated" if lost else "saved"


def recover(game, a, turns):
    """Mending over time: fast on a cot after surgery, slow at the aid station, very slow in the line."""
    b = a.body
    if b.dead:
        return
    if a.ai.get("surgery") is not None:
        return
    from .sustain import take
    attended = at_aid_post(game, a)
    supplied = attended and take(game.sector_for(a), a.side, "medical", .02 * turns / 30)
    if supplied and b.bleed_rate() > 0.0:
        # At a supplied aid post, orderlies re-dress and staunch residual oozing so patients actually mend
        for w in b.wounds:
            if w.bleed > 0.0:
                w.bleed = max(0.0, w.bleed - 0.5)
                w.bandaged = True
    if b.bleed_rate() > 0.05:
        return
    if missing_hp(b) == 0 and b.blood >= BLOOD_MAX and not b.wounds and not b.sepsis and \
            not b.__dict__.get("splint_turn") and a.ai.get("recovering") is None:
        return
    amputated = set(a.ai.get("amputated", []))
    resting = game.turn - a.moved_turn > 30 and a.suppression < 5
    care = (1.0 / 120 if a.ai.get("recovering") is not None else 1.0 / 240) if supplied else \
        1.0 / 2000 if resting else 1.0 / 6000
    needs = a.ai.get("needs", {})
    care *= max(.15, 1 - needs.get("infection", 0) / 110) * \
        (.4 if max(needs.get("hunger", 0), needs.get("thirst", 0)) > 60 else 1)
    gain = turns * care
    for p in PARTS:
        if p in amputated or b.hp[p] <= 0:
            continue
        if b.hp[p] < b.max[p]:
            frac = a.ai.get("_heal_" + p, 0.0) + gain * (b.max[p] / 40)
            whole = int(frac)
            a.ai["_heal_" + p] = frac - whole
            b.hp[p] = min(b.max[p], b.hp[p] + whole)
    if supplied:
        for w in b.wounds:
            w.infection = max(0.0, getattr(w, "infection", 0.0) - turns * 0.04)
            if w.fracture and not b.splinted_at(w.part):
                b.__dict__.setdefault("splint_turn", {})[w.part] = game.turn + 360
        if b.sepsis and b.infection() < 45:
            b.sepsis = False
        for part, until in list(b.__dict__.get("splint_turn", {}).items()):
            if game.turn > until and any(w.part == part and w.fracture for w in b.wounds):
                for w in b.wounds:
                    if w.part == part:
                        w.fracture = False
                b.splint_turn.pop(part, None)
                b.pain = max(0.0, b.pain - 8)
        if b.blood < BLOOD_MAX:
            b.heal_blood(turns * 1.2)
    if a.ai.get("recovering") is not None and missing_hp(b) <= sum(b.max.values()) * 0.1:
        a.ai.pop("recovering", None)


def fit_for_duty(a) -> bool:
    b = a.body
    amputated = set(a.ai.get("amputated", []))
    if amputated & {"l_leg", "r_leg"} or len(amputated & {"l_arm", "r_arm"}) >= 1:
        return False
    return b.bleed_rate() < 0.05 and not b.downed() and all(b.hp[p] >= b.max[p] * 0.6 for p in PARTS)
