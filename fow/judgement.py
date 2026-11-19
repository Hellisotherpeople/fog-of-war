"""Judgement: how well a decision gets made, by the man who has to make it, in the state he's in.

The decisions themselves live where they always did (ai.py for a section, plan.py and commander.py for a
company, opponent.py for the man on the other side of the hill).  This module is what those ask before
they decide: how good is the man deciding (skills.effective: who he is, times how he is today), and has he
got it wrong this time.

A leader in contact makes an appreciation every half minute or so and acts on it until the next one.  A good
one is nearly always sound: he waits for the enemy's heads to go down before he goes in, works round the
machine gun, calls for smoke, names the target that matters, keeps his men spread and on covered ground,
and pulls out of what can't be won.  A poor one is unsound much of the time, and what he does then is one
of the things poor leaders did: straight in across the open, close up on me, sit frozen where the fire
caught him, or run.  The dice fall the same way for both armies, and for the man the player serves under.

The men notice.  A section has an opinion of the man who leads it (people.regard), moved by what he costs
them and what he wins; it weighs on their nerve, a superior hears of it, and a leader who keeps failing is
relieved while one who keeps winning gets his stripe.

None of it touches a decision that is the player's: a section he leads in person takes its orders from
him, and only his men's own execution varies.
"""
from __future__ import annotations

import math
import random

from .data.nations import NATIONS
from .skills import effective, gift

SUPPORT = ("mg", "mortar", "sniper", "hq", "at")
NEUTRAL = dict(q=5.5, err=None, fire=True, smoke=True, until=1 << 60, leader=None, player=True)
# what a leader shouts when he has it wrong (keys for the phrase tables; the English is the fallback)
ERR_LINES = {
    "frontal": ("lead_frontal", ["Up! Straight at them! Follow me!", "Never mind the gun - forward!",
                                 "On your feet! We're going in!"]),
    "freeze": ("lead_freeze", ["Stay down! Just - stay down!", "Wait. Wait for orders.", "Nobody move!"]),
    "bolt": ("lead_bolt", ["Back! Everybody back!", "We can't stay here - get out!", "Pull back! Pull back!"]),
    "bunch": ("lead_bunch", ["Close up! Close up on me!", "Keep together! On me!", "Don't spread out - stay with me!"]),
}
ERR_NOTE = {
    "frontal": "Going straight in.",
    "freeze": "Pinned. No orders from the section leader.",
    "bolt": "Falling back; the section leader has ordered it.",
    "bunch": "Closed up on the section leader.",
}
DOUBT = ("men_doubt", ["He'll get us all killed.", "Who gave him a section?", "Another one like that and I'm "
                       "not getting up.", "He doesn't know what he's doing."])
TRUST = ("men_trust", ["He knows his business.", "Stick with him. He'll see us through.", "Told you he'd get "
                       "us round it."])


def say(game, a, key, fallback, duration=3, rng=None, her=False):
    """A line from the phrase tables when they have one for this, else the plain English.
    her: the line is about one person (the section leader), and she is a woman."""
    from .data.phrases import P, phrase
    from .women import of_her
    rng = rng or game.rng
    text = phrase(rng, a.nation, key, her) if key in P else of_her(bool(her), "en", rng.choice(fallback))
    a.say(text, game.turn, duration)


# ============================================================================ the section leader
def leader(sq):
    ld = sq.leader
    if ld is None or not ld.active or ld.downed or ld.state != "ok":
        return None
    return ld


def quality(game, sq) -> float:
    """How well this section is being led right now, 0-10: its leader's head for it, as he is today.
    With nobody leading, the men do what occurs to them."""
    ld = leader(sq)
    if ld is None:
        return 2.5
    if ld.is_player:
        return 5.5
    return effective(ld, "tactics")


def blunder_chance(q: float) -> float:
    """The chance an appreciation is unsound: two in three for a man who should never have had men,
    one in five for an ordinary sergeant, next to never for a good one."""
    return max(0.02, min(0.7, 0.80 - 0.115 * q))


def _error(ld, u) -> str:
    """Which way he gets it wrong: his own failing, or else his temperament."""
    flaw = gift(ld).get("flaw")
    nerve = effective(ld, "nerve")
    if flaw == "coward":
        table = (("bolt", 0.55), ("freeze", 0.45))
    elif flaw == "glory":
        table = (("frontal", 0.85), ("bunch", 0.15))
    elif flaw == "martinet":
        table = (("frontal", 0.5), ("bunch", 0.5))
    elif flaw == "drunk":
        table = (("frontal", 0.3), ("freeze", 0.3), ("bunch", 0.25), ("bolt", 0.15))
    elif nerve >= 6:
        table = (("frontal", 0.55), ("bunch", 0.25), ("freeze", 0.2))
    elif nerve < 3.5:
        table = (("freeze", 0.5), ("bolt", 0.3), ("bunch", 0.2))
    else:
        table = (("frontal", 0.35), ("freeze", 0.35), ("bunch", 0.3))
    for k, w in table:
        u -= w
        if u <= 0:
            return k
    return table[-1][0]


def mind(game, sq) -> dict:
    """The leader's appreciation of the fight he's in: sound or not, and what he has remembered to do.
    Made afresh every half minute or so, and when the leader changes; kept on the section."""
    ld = sq.leader
    if sq.player_led or ld is None or ld.is_player:
        return NEUTRAL
    t = game.turn
    m = sq.rep.get("mind")
    if m is not None and m["until"] > t and m["leader"] == ld.id:
        return m
    # (his own dice, not the battle's: a section that never meets the enemy must not change what happens
    # to one that does)
    rng = random.Random(game.seed * 1000003 + sq.id * 7919 + ld.id * 104729 + t)
    q = quality(game, sq)
    u = (rng.random(), rng.random(), rng.random(), rng.random(), rng.random())
    err = _error(ld, u[1]) if leader(sq) is not None and u[0] < blunder_chance(q) else None
    old = m.get("err") if m is not None and m["leader"] == ld.id else None
    m = sq.rep["mind"] = dict(q=q, err=err, fire=err != "freeze" and u[2] < 0.15 + 0.11 * q,
                              smoke=err is None and u[3] < 0.1 + 0.11 * q, until=t + 35 + int(u[4] * 20),
                              leader=ld.id, player=False)
    if err is not None and t - sq.last_contact < 10:
        sq.rep["blunders"] = sq.rep.get("blunders", 0) + 1
        sq.rep["initiative_note"] = ERR_NOTE[err]
        if err != old and ld.active:
            key, lines = ERR_LINES[err]
            say(game, ld, key, lines, rng=rng)
    return m


class Seen:
    """One of the enemy as the section leader has him: where, how hard he's being hit, and is it a gun."""
    __slots__ = ("x", "y", "suppression", "gun")

    def __init__(self, x, y, suppression, gun):
        self.x, self.y, self.suppression, self.gun = x, y, suppression, gun


def picture(game, sq) -> list:
    """The enemy the section can see for itself right now (men, not tanks): what its leader decides on.
    His side's map is fed by radio and is a quarter of a minute old; this is his own eyes and his men's -
    and where they see nothing, whatever fresh reports the net has given him."""
    t = game.turn
    pic = sq.__dict__.get("_pic")
    if pic is not None and pic[0] == t:
        return pic[1]
    seen = {}
    for mm in sq.members:
        if not mm.active or mm.vis_turn < t - 3:
            continue
        for e in mm.visible:
            if getattr(e, "vt", None) is None and e.alive and e.state == "ok" and not e.downed and \
                    e.id not in seen:
                w = e.weapon
                seen[e.id] = Seen(e.x, e.y, e.suppression,
                                  w is not None and w.t.kind == "gun" and w.t.cat in ("lmg", "hmg"))
    out = list(seen.values())
    if not out:
        anc = sq.anchor()
        if anc is not None:
            for c in game.brains[sq.side].nearest_contacts(anc[0], anc[1], 8, max_age=10):
                r = c.ref
                out.append(Seen(c.x, c.y, r.suppression if r is not None and getattr(r, "vt", None) is None
                                else 0.0, c.kind in ("mg", "hmg", "bunker", "atgun")))
    sq.__dict__["_pic"] = (t, out)
    return out


def _is_gun(e) -> bool:
    return e.gun


def engagement(game, sq):
    """What the section does about the enemy in front of it: 'engaged', 'bound', 'flank', 'assault',
    'retreat' or 'banzai' - or None when it isn't this leader's to decide (the player's own section)."""
    ld = sq.leader
    if sq.player_led or ld is None or ld.is_player:
        return None
    if sq.kind in SUPPORT:
        return "engaged"
    anc = sq.anchor()
    if anc is None:
        return "engaged"
    doc = NATIONS[sq.nation]["doctrine"]
    m = mind(game, sq)
    q, err = m["q"], m["err"]
    seen = picture(game, sq)
    o = sq.order.kind
    attacking = o in ("attack", "assault", "move")
    rng = game.rng
    t = game.turn
    cas = 1 - sq.strength() / max(1, sq.initial)
    if not seen:
        ff = sq.__dict__.get("fired_from")
        if ff is not None and t - ff[2] <= 6 and attacking:
            if err == "freeze":
                return "engaged"                  # goes to ground where the fire caught him, and stays
            if err == "bolt" and cas > 0.1:
                return "retreat"
            return "bound"                        # fired on from somewhere out there: fire and movement
        return "engaged"
    if doc.get("banzai") and sq.morale < 30 and rng.random() < 0.5:
        return "banzai"
    ours = sq.strength()
    ax, ay = anc
    near = [e for e in seen if abs(e.x - ax) + abs(e.y - ay) < 14]
    theirs = sum(1 for e in seen if abs(e.x - ax) + abs(e.y - ay) < 25)
    sup = sum(e.suppression for e in seen) / len(seen)
    under_fire = any(mm.suppression > 35 or mm.hit_turn >= t - 10 for mm in sq.members if mm.active)
    holding = o in ("defend", "hold", "ambush", "dig")
    if under_fire and o != "retreat" and (err == "bolt" or (err == "bunch" and holding)):
        return "retreat"                          # runs too soon: the first rounds over and he's had enough
    if err == "frontal" and holding and near and sq.state != "rout":
        return "assault"                          # out of his holes and at them: the charge nobody ordered
    if attacking or (o == "defend" and near and ours > theirs * 2):
        mod = getattr(sq.order, "mod", None) or {}
        if mod.get("storm") and theirs:
            return "assault"                      # the storm party goes straight in, along the dead ground
        if err == "frontal":
            return "assault"                      # now, straight at them, whatever they are doing
        if err == "freeze":
            return "engaged"
        if q >= 5.5 and attacking and cas >= 0.25 and sup < 15 and ours <= theirs * 1.5 and o != "assault":
            return "retreat"                      # it can't be done with what's left: he gets them out
        if q >= 4.0 and attacking and not mod.get("bounds"):
            # a base of fire first: nobody moves until the enemy's fire has slackened - or it's plain that
            # it isn't going to (a poor leader has them up and moving into it at once)
            fs = sq.rep.get("fight")
            if fs is None or t - fs[1] > 30:
                fs = (t, t)
            sq.rep["fight"] = (fs[0], t)
            if sup < 6.0 + 2.5 * q and t - fs[0] < 20 + 8 * q:
                return "engaged"
        # the last fifty yards go in when the enemy's heads are down - and a good leader waits for that;
        # a poor one calls it done when a few rounds have gone back
        close = [e for e in near if max(abs(e.x - ax), abs(e.y - ay)) <= 8]
        need = min(48.0, 15.0 + 4.0 * q)
        ready = sup > need or (close and ours >= theirs * 2.0)
        if near and ready and rng.random() < 0.3 + doc["aggression"] * 0.5:
            return "assault"
        if mod.get("bounds"):
            return "bound"                        # the drill is fire and movement: no wandering round a flank
        guns = [e for e in seen if _is_gun(e)]
        if guns and ours >= 4 and rng.random() < (0.35 + (1 - doc["aggression"]) * 0.3) * (0.3 + 0.14 * q):
            g = min(guns, key=lambda e: (e.x - ax) ** 2 + (e.y - ay) ** 2)
            sq.flank_target = (g.x, g.y)
            return "flank"                        # round the gun, not at it
        return "bound"
    return "engaged"


def fire_order(game, sq, target) -> None:
    """The fire control order: 'Three hundred - hedge corner - machine gun - rapid, fire.'  Most riflemen
    could not have said where the fire was coming from or how far off it was; a leader who can gives the
    whole section its range and its mark, and their fire on that target is so much the better for it."""
    ld = sq.leader
    if ld is None or not ld.active:
        return
    q = effective(ld, "tactics")
    sq.rep["fire_order"] = (target.x, target.y, game.turn, max(0.66, 1.0 - 0.04 * q))


def steady(a) -> float:
    """On how fast a man gets his head back up after fire has put it down: his own nerve, and the man
    beside him whose job it is to get him firing again."""
    from .skills import steady_mult
    s = steady_mult(a)
    sq = a.squad
    if sq is not None:
        ld = sq.leader
        if ld is not None and ld is not a and ld.active and max(abs(ld.x - a.x), abs(ld.y - a.y)) <= 6:
            s *= 0.68 + 0.08 * effective(ld, "tactics")
    return s


def controls_fire(game, sq) -> bool:
    """Does the leader name the target that matters?  When he doesn't, every man shoots at whoever is
    nearest him and the gun that is killing them goes on firing."""
    m = mind(game, sq)
    if not m["fire"]:
        sq.__dict__.pop("focus", None)
        return False
    return True


def smoke_targets(game, sq, anc, breaking):
    """The guns a smoke grenade should go down in front of - if this leader thinks of smoke at all."""
    m = mind(game, sq)
    if not m["smoke"]:
        return []
    out = []
    for e in picture(game, sq):
        d = math.hypot(e.x - anc[0], e.y - anc[1])
        if 8 <= d <= 45 and (breaking or _is_gun(e)):
            out.append(e)
    if not out:
        brain = game.brains[sq.side]
        out = [c for c in brain.live_contacts(25, False)
               if (breaking or c.kind in ("mg", "hmg", "atgun", "bunker")) and
               8 <= math.hypot(c.x - anc[0], c.y - anc[1]) <= 45]
    return out


def ambush_range(game, sq) -> int:
    """How close they're let come before the ambush fires: seven yards short of the muzzles for a leader
    who can hold his men, the far side of the field for one who can't."""
    m = mind(game, sq)
    if m["player"]:
        return 7
    return int(7 + max(0.0, 5.0 - m["q"]) * 3.5)


def fire_discipline(game, sq, a):
    """(range, chance): a defender holds his fire while they're beyond this and the shot is worse than
    that.  A good section waits; a poor one, or a jumpy man in any section, opens up and is found."""
    m = mind(game, sq)
    q = m["q"]
    hold = (20, 0.15)
    if not m["player"]:
        if m["err"] == "freeze":
            return 9, 1.0                         # "Hold your fire!" - and he goes on saying it
        if m["err"] is not None or q < 3.0:
            return 999, 0.0                       # nobody is holding them: they fire as they see
    if a is not sq.leader and effective(a, "nerve") < 3.2 and a.id % 3 == game.turn // 40 % 3:
        return 999, 0.0                           # the boy who can't wait
    return hold


def site(game, sq, score):
    """A leader who can't read ground sites his men by guess: the score of every spot is blurred, the more
    the worse he is, and the good hedge is passed over for the bare bank beside it."""
    m = mind(game, sq)
    q = m["q"]
    if m["player"] or q >= 6.0:
        return score
    import numpy as np
    # (his own dice: sections take up their positions while the field is being set, and a battle made from
    # the same seed must start the same)
    rs = np.random.default_rng((game.seed * 1000003 + sq.id * 7919 + game.turn) & 0xffffffff)
    return score + rs.random(score.shape, dtype=np.float32) * ((6.0 - q) * 14.0)


def share_out(game, sq, guns, spots):
    """Who gets the best position.  The machine gun, if the leader knows his trade."""
    m = mind(game, sq)
    if m["player"] or m["q"] >= 4.0 or len(spots) < 2:
        return spots
    spots = list(spots)
    random.Random(game.seed * 31 + sq.id * 7919 + game.turn).shuffle(spots)      # (the gun ends up wherever there was room)
    return spots


def spacing(game, sq) -> float:
    """On how far apart the men keep: a bunched section is one burst's work."""
    m = mind(game, sq)
    if m["player"]:
        return 1.0
    if m["err"] == "bunch":
        return 0.4
    if m["err"] == "frontal":
        return 0.7
    return 0.8 + 0.05 * m["q"]


def care(game, sq) -> float:
    """On how much the section's route keeps to cover: 1 the drill, less for a leader who takes the
    straight line, a little more for one who reads ground."""
    m = mind(game, sq)
    if m["player"]:
        return 1.0
    if m["err"] == "frontal":
        return 0.15
    return 0.55 + 0.09 * m["q"]


def covered_way(game, sq) -> bool:
    """The long way round under cover, or the short way across the open."""
    # (always the covered field: a second field of the whole map for every objective a poor leader is
    # making for costs more than the turn can spare.  His straight line comes from care(): he gives the
    # open ground no weight, and his men cross it.)
    return True


def lead_bonus(game, sq) -> float:
    """What the leader is worth to the section's nerve: the man himself, and what they think of him."""
    ld = sq.leader
    if ld is None or ld.state != "ok" or ld.downed:
        return -10.0
    if ld.is_player or sq.player_led:
        return 8.0
    return 8.0 + (effective(ld, "tactics") - 5.0) * 2.2 + max(-8.0, min(8.0, sq.rep.get("regard", 0.0) / 10.0))


def vigilance(game, sq) -> float:
    """On how hard a section in a position is looking: a good NCO has a sentry out and the rest stood to
    at the right times; a slack one's men are found asleep over their rifles."""
    ld = sq.leader
    if ld is None or sq.player_led or ld.is_player:
        return 1.0
    v = sq.__dict__.get("_vig")
    t = game.turn
    if v is None or v[0] < t:
        q = quality(game, sq)
        v = sq.__dict__["_vig"] = (t + 30, 0.62 + 0.075 * q)
    return v[1]


def remembers(game, sq, what) -> bool:
    """The housekeeping a good NCO never forgets and a poor one often does: ammunition up, a sentry out.
    (Asked once per occasion: the answer holds for ten minutes.)"""
    ld = leader(sq)
    if sq.player_led or (ld is not None and ld.is_player):
        return True
    key = "rem_" + what
    r = sq.rep.get(key)
    t = game.turn
    if r is not None and r[0] > t:
        return r[1]
    q = quality(game, sq)
    ok = random.Random(f"{game.seed}:{sq.id}:{what}:{t // 600}").random() < 0.25 + 0.13 * q
    sq.rep[key] = (t + 600, ok)
    return ok


def astray(game, sq, i) -> None:
    """Given an objective: does he find it?  A leader who can't read a map takes his section to the wrong
    hedge and learns it there, some minutes later."""
    ld = leader(sq)
    if ld is None or ld.is_player or sq.player_led:
        return
    old = sq.rep.get("astray")
    if old is not None and old[0] == i:
        return
    q = quality(game, sq)
    rng = random.Random(sq.id * 7919 + i * 104729 + ld.id)       # (his own dice: the plan's draws stay put)
    if rng.random() >= max(0.0, 0.34 - 0.06 * q):
        sq.rep.pop("astray", None)
        return
    ang = rng.random() * math.tau
    d = rng.randint(9, 16)
    sq.rep["astray"] = (i, int(math.cos(ang) * d), int(math.sin(ang) * d), game.turn + rng.randint(150, 360))


def lost(sq) -> bool:
    """Is this section, at the moment, making for the wrong place?"""
    a = sq.rep.get("astray")
    return a is not None and a[0] == sq.order.obj and bool(a[1] or a[2])


def where(game, sq, pos):
    """Where the section thinks its objective is."""
    lost = sq.rep.get("astray")
    if lost is None or lost[0] != sq.order.obj or not (lost[1] or lost[2]):
        return pos
    if game.turn >= lost[3]:
        sq.rep["astray"] = (lost[0], 0, 0, 1 << 60)
        sq.rep["initiative_note"] = "Wrong ground: the section leader has found his place on the map."
        verdict(game, sq, -6)
        return pos
    m = game.map
    x, y = pos[0] + lost[1], pos[1] + lost[2]
    return (max(1, min(m.w - 2, x)), max(1, min(m.h - 2, y)))


# ============================================================================ every man for himself
def freezes(game, a) -> bool:
    """Many men, under fire for the first time, did not fire at all.  Whether this one does, this second:
    his nerve, the fire coming in, and whether a leader worth the name is beside him."""
    if a.is_player:
        return False
    n = effective(a, "nerve")
    if n >= 6.2:
        return False
    t = game.turn
    hot = a.suppression > 15 or a.hit_turn >= t - 15
    p = (0.55 - 0.085 * n) * (1.0 if hot else 0.3)
    sq = a.squad
    if sq is not None:
        ld = sq.leader
        if ld is not None and ld is not a and ld.active and max(abs(ld.x - a.x), abs(ld.y - a.y)) <= 8:
            p *= 1.35 - 0.1 * effective(ld, "tactics")
        m = sq.rep.get("mind")
        if m is not None and m.get("err") == "freeze" and m["until"] > t:
            p += 0.2                              # nobody is telling them to do anything
    return p > 0 and game.rng.random() < p


def reacting(game, a, sq) -> bool:
    """The seconds between seeing him and doing something about it: none for an old hand, three or four
    for a tired boy."""
    if a.is_player:
        return False
    t = game.turn
    since = a.ai.get("contact_at")
    if since is None or t - since[1] > 45:
        slow = int(max(0.0, 4.2 - 0.35 * effective(a, "awareness") - 0.3 * effective(a, "nerve")) + 0.5)
        since = a.ai["contact_at"] = (t + slow, t)
    else:
        a.ai["contact_at"] = (since[0], t)
    return t < since[0] and a.hit_turn < t - 2


def uses_ground(game, a) -> bool:
    """Does he think to shift to the better fire position a step away, or go on firing from where he
    stands?"""
    if a.is_player:
        return True
    return game.rng.random() < 0.2 + 0.1 * effective(a, "fieldcraft")


def target_sense(a) -> float:
    """How much the target that matters weighs with him against the one that's merely nearest: 1 the
    drill, towards 0 for a man who shoots at whatever he sees first."""
    if a.is_player:
        return 1.0
    return max(0.3, min(1.25, 0.3 + 0.14 * effective(a, "judgement")))


def reload_sense(a) -> float:
    """The share of a magazine left at which he changes it in a lull: half for a careful man, a third the
    drill, and a careless one finds out it's empty when he needs it."""
    if a.is_player:
        return 1 / 3
    j = effective(a, "judgement")
    return 0.5 if j >= 6 else 1 / 3 if j >= 3.2 else 0.0


def ground_sense(a) -> float:
    """On how much a man moving under fire keeps to cover of his own accord."""
    if a.is_player:
        return 1.0
    return 0.45 + 0.11 * effective(a, "fieldcraft")


def goes(game, a, sq) -> float:
    """The chance, each second of an assault, that this man is one of those going forward: his nerve, and
    what he thinks of the man who ordered it."""
    if a.is_player:
        return 0.75
    p = 0.45 + 0.06 * effective(a, "nerve")
    if sq is not None and not sq.player_led:
        r = sq.rep.get("regard", 0.0)
        if r < -25:
            p *= 0.7                              # half-hearted: nobody dies for him
        elif r > 40:
            p *= 1.1
    return max(0.2, min(0.95, p))


# ============================================================================ what the men make of him
def standing(game, sq) -> float:
    """What a section thinks of its leader before he has shown them anything more: they have his measure."""
    ld = leader(sq)
    if ld is None or ld.is_player:
        return 0.0
    from .skills import natural
    return max(-60.0, min(60.0, (natural(ld, "tactics") - 5.0) * 11.0))


def verdict(game, sq, delta, why=None) -> None:
    r = sq.rep.get("regard")
    if r is None:
        r = standing(game, sq)
    sq.rep["regard"] = max(-100.0, min(100.0, r + delta))
    if why:
        rec = sq.rep.setdefault("record", dict(won=0, lost=0, since=game.turn))
        rec[why] = rec.get(why, 0) + 1


def account(game, sq) -> None:
    """What the fight just over has taught the men who came through it (skills.learn) - every section,
    the player's included.  A fight is from the first contact to three quarters of a minute of quiet."""
    from .skills import learn, after_fight
    rep = sq.rep
    t = game.turn
    f = rep.get("fighting")
    hot = t - sq.last_contact < 8
    if f is None:
        if hot:
            rep["fighting"] = dict(start=t, n0=sq.strength(), order=sq.order.kind,
                                   sec=rep.get("objective_secured_turn", -999))
        return
    if hot or t - sq.last_contact < 45:
        return
    del rep["fighting"]
    start = f["start"]
    if t - start < 20:
        return                                    # (a few rounds in the distance isn't a fight)
    n = sq.strength()
    lost = max(0, f["n0"] - n)
    cas = lost / max(1, f["n0"])
    hard = min(1.6, 0.6 + 0.25 * lost + (t - start) / 400.0)
    broke = sq.state in ("rout", "retreat") and sq.order.kind not in ("retreat", "rally")
    took = rep.get("objective_secured_turn", -999) != f["sec"]
    ld = sq.leader
    for a in sq.members:
        if not a.alive or a.state != "ok":
            continue
        fo = a.ai.get("fired_on")
        shot_at = a.hit_turn >= start or (fo is not None and fo[2] >= start)
        if a.fired_turn < start and not shot_at:
            continue                              # he wasn't in it
        learn(game, a, "fight", hard)
        if a.hit_turn >= start:
            learn(game, a, "wounded", 1.0)
        elif shot_at:
            learn(game, a, "unhit", hard)         # under fire and not touched: that is fieldcraft
        if broke:
            learn(game, a, "routed", 1.0)
        elif took:
            learn(game, a, "order", 1.5)
        if a.ai.get("new_to_section") is not None:
            from .bonds import settle
            settle(game, a)                       # (he has been in it with them: he isn't the new man now)
        if a is not ld and not a.is_player and a.rank < 2 and a.kills >= 5 and not a.ai.get("made_up") and \
                a.__dict__.get("exp", {}).get("fights", 0) >= 3:
            a.ai["made_up"] = t                   # the private who keeps doing it gets his stripe
            a.rank += 1
            _tell(game, sq, f"{a.last_name} has been made up to {a.rank_full.lower()}.", "good")
        if a.is_player:
            after_fight(game, a, start)
            if not broke and (took or (a is ld and f["order"] in ("defend", "hold", "ambush"))):
                try:
                    # (a fight won goes on his record with the people who make promotions: recognition.py)
                    from .recognition import claim
                    claim(game, "fights", 0.4 * hard, "the ground taken" if took else "the position held")
                except Exception:
                    pass
    if ld is not None and ld.alive and ld.state == "ok" and ld in sq.members:
        if took:
            learn(game, ld, "objective", max(0.3, 1.5 - 2.5 * cas))
        elif f["order"] in ("defend", "hold", "ambush") and not broke and lost < f["n0"] * 0.5:
            learn(game, ld, "ambush" if f["order"] == "ambush" else "held", hard)
        if lost and (broke or cas >= 0.3):
            learn(game, ld, "lost_men", min(2.0, lost / 2.0))


def watch(game, sq) -> None:
    """Once a squad update: what has he cost them, what has he won them, and what do they say."""
    account(game, sq)
    ld = sq.leader
    if ld is None or sq.player_led or ld.is_player:
        return
    rep = sq.rep
    t = game.turn
    w = rep.get("watch")
    n = sq.strength()
    if w is None or w[0] != ld.id:
        rep["watch"] = [ld.id, n, sq.state, rep.get("objective_secured_turn", -999)]
        rep["regard"] = standing(game, sq)
        rep.pop("mind", None)
        return
    if n < w[1]:
        lost = w[1] - n
        m = rep.get("mind")
        bad = m is not None and m.get("err") is not None and m["until"] > t - 20
        verdict(game, sq, -(7.0 if bad else 1.5) * lost)
        if bad and t - rep.get("doubt_said", -999) > 240:
            p = game.player
            if p is not None and p.alive and max(abs(p.x - ld.x), abs(p.y - ld.y)) <= 20:
                men = [mm for mm in sq.members if mm.active and mm is not ld and not mm.is_player]
                if men:
                    rep["doubt_said"] = t
                    say(game, game.rng.choice(men), *DOUBT, her=ld.female)
    w[1] = n
    st = sq.state
    if st != w[2]:
        if st == "rout":
            verdict(game, sq, -10.0, "lost")
        elif st == "retreat" and sq.order.kind not in ("retreat", "rally"):
            verdict(game, sq, -4.0, "lost")
        w[2] = st
    sec = rep.get("objective_secured_turn", -999)
    if sec != w[3]:
        w[3] = sec
        cas = 1 - n / max(1, sq.initial)
        verdict(game, sq, 14.0 - 20.0 * cas, "won")
        if cas < 0.25 and t - rep.get("trust_said", -999) > 600:
            p = game.player
            if p is not None and p.alive and max(abs(p.x - ld.x), abs(p.y - ld.y)) <= 20:
                men = [mm for mm in sq.members if mm.active and mm is not ld and not mm.is_player]
                if men:
                    rep["trust_said"] = t
                    say(game, game.rng.choice(men), *TRUST, her=ld.female)


def review(game, side, squads) -> None:
    """The company commander's round: the section leader who keeps losing men for nothing is relieved,
    and the one who keeps taking his objectives gets his stripe.  (Once a minute a side, a few squads.)"""
    t = game.turn
    if t % 60:
        return
    for sq in squads:
        ld = leader(sq)
        if ld is None or ld.is_player or sq.player_led or sq.kind in ("hq", "staff", "rear", "aid", "supply"):
            continue
        rec = sq.rep.get("record")
        if rec is None:
            continue
        r = sq.rep.get("regard", 0.0)
        won, lost = rec.get("won", 0), rec.get("lost", 0)
        if lost - won >= 3 and r <= -45 and t - sq.last_contact > 45:
            relieve(game, sq, ld)
        elif won - lost >= 3 and r >= 30 and not ld.ai.get("made_up"):
            promote(game, sq, ld)


def _tell(game, sq, text, tone="info"):
    p = game.player
    if p is None or not p.alive or sq.side != p.side:
        return
    cmd = getattr(game, "command", None)
    if p.squad is sq or (cmd is not None and cmd.in_chain(game, sq)):
        game.msg(text, tone)


def relieve(game, sq, ld) -> bool:
    """Take the section from him and give it to the next man.  He stays in the ranks, without it."""
    men = [mm for mm in sq.members if mm is not ld and mm.active and not mm.downed and not mm.is_player
           and not mm.ai.get("relieved")]
    if not men:
        return False
    from .skills import natural
    new = max(men, key=lambda mm: (mm.command_grade, natural(mm, "tactics")))
    ld.ai["relieved"] = game.turn
    sq.leader = new
    sq.rep["record"] = dict(won=0, lost=0, since=game.turn)
    sq.rep.pop("mind", None)
    sq.rep.pop("watch", None)
    sq.rep["initiative_note"] = f"{ld.rank_short} {ld.last_name} relieved; {new.rank_short} {new.last_name} has the section."
    cmd = getattr(game, "command", None)
    if cmd is not None:
        cmd.on_leader_change(game, sq, ld, new)
    sq.morale = min(100.0, sq.morale + 6)
    _tell(game, sq, f"{ld.rank_short} {ld.last_name} has been relieved. {new.rank_short} {new.last_name} "
                    f"takes {sq.short or sq.name}.", "radio")
    return True


def promote(game, sq, ld) -> None:
    """He keeps taking what he's sent for and bringing his men back: a stripe, and his name goes up."""
    ld.ai["made_up"] = game.turn
    old = ld.rank_short
    cap = 7 if ld.rank < 8 else 12
    if ld.rank < cap:
        ld.rank += 1
    ld.ai["cited"] = game.turn
    sq.rep["record"] = dict(won=0, lost=0, since=game.turn)
    _tell(game, sq, f"{old} {ld.last_name} of {sq.short or sq.name} is mentioned in the battalion's report"
                    + (f" and made up to {ld.rank_full.lower()}." if ld.rank_short != old else "."), "good")


# ============================================================================ the man with the company
def side_commander(game, side):
    """The officer on the field who has this side's battle, if there is one and he's on his feet."""
    cmd = getattr(game, "command", None)
    root = cmd.roots.get(side) if cmd is not None else None
    c = root.commander if root is not None else None
    if c is not None and c.alive and c.state == "ok" and c.active and not c.downed:
        return c
    return None


def side_mind(game, side) -> dict:
    """How good the man running this side's battle is (0-10), and what's wrong with him if anything.
    The officer himself where he is on the field; otherwise the commander beyond the map edge
    (opponent.state: drawn once from his army's school, with the same tails as everyone else)."""
    from .opponent import state
    st = state(game, side)
    t = game.turn
    c = st.get("_mind")
    if c is not None and c[0] > t:
        return c[1]
    p = game.player
    cmd = getattr(game, "command", None)
    if p is not None and side == p.side and cmd is not None and cmd.is_top_commander(game):
        out = dict(q=6.0, flaw=None, player=True)             # the battle is the player's: the staff is sound
    else:
        a = side_commander(game, side)
        if a is not None and not a.is_player:
            out = dict(q=effective(a, "tactics"), flaw=gift(a).get("flaw"), player=False)
        else:
            out = dict(q=st.get("ability", 0.55) * 10.0, flaw=st.get("flaw"), player=False)
    st["_mind"] = (t + 20, out)
    return out


def side_quality(game, side) -> float:
    return side_mind(game, side)["q"]


def _coin(game, side, salt, p) -> bool:
    """A decision of the commander's that mustn't be rolled again every time it's looked at: his own dice,
    the same answer for ten minutes."""
    if p <= 0:
        return False
    return random.Random(f"{game.seed}:{side}:{salt}:{game.turn // 600}").random() < p


def apportion(game, plan, n, n_res, n_fix, fix):
    """How the manoeuvre units are shared between the main effort, the supporting attack and the reserve.
    A good commander's answer is the drill (plan.py).  A poor one keeps nothing back, or attacks
    everywhere at once in penny packets - or sits on half his force and never sends it."""
    m = side_mind(game, plan["side"])
    if m["player"]:
        return n_res, n_fix
    q = m["q"]
    side, key = plan["side"], plan["key"]
    bad = blunder_chance(q) * 1.3
    plan["style"] = None
    if _coin(game, side, f"{key}:pack", bad):
        if m["flaw"] == "coward" or (m["flaw"] is None and _coin(game, side, f"{key}:hoard", 0.3)):
            plan["style"] = "hoard"               # half of it kept back "in hand", and it stays there
            return max(n_res, n // 2), n_fix
        plan["style"] = "packets"                 # everything forward, shared out evenly, nothing in hand
        return 0, ((n // 2) if fix else 0)
    return n_res, n_fix


def pick_main(game, plan, objectives, weight, default):
    """Where the main effort goes.  The drill is the weak point or the ground that matters; a commander
    who can't think goes for the strongest place because it is in front of him, and goes again where he
    has just been thrown back."""
    m = side_mind(game, plan["side"])
    if m["player"] or len(objectives) < 2:
        return default
    q = m["q"]
    side, key = plan["side"], plan["key"]
    failed = plan.get("failed")
    if _coin(game, side, f"{key}:main", blunder_chance(q)):
        plan["style"] = plan.get("style") or "head on"
        return max(objectives, key=weight)        # where he's thickest
    if failed is not None and q >= 5.0:
        from .plan import ob_key
        other = [o for o in objectives if ob_key(o) != failed]
        if other and ob_key(default) == failed:
            return min(other, key=weight)         # not there again: somewhere he's thinner
    return default


def commits(game, plan) -> bool:
    """The main effort is held up: does the reserve go in?  (A man who hoards it lets the attack die.)"""
    m = side_mind(game, plan["side"])
    if m["player"]:
        return True
    if plan.get("style") == "hoard":
        since = plan.setdefault("held_since", game.turn)
        return game.turn - since > 900
    if m["q"] >= 6.5:
        return True
    since = plan.setdefault("held_since", game.turn)
    return game.turn - since > (7.0 - m["q"]) * 45     # a slow mind takes minutes to see it


def held_up(game, plan, squads, main) -> None:
    """The attack has stopped and there's nothing left to put in.  A good commander calls it off and
    thinks again (the next plan goes somewhere else); a poor one sends the same men at the same place."""
    m = side_mind(game, plan["side"])
    if m["player"]:
        return
    t = game.turn
    if t - plan.get("held_turn", -9999) < 300:
        return
    plan["held_turn"] = t
    q = m["q"]
    from .opponent import note
    note(game, plan["side"], "fail")
    if q >= 5.0 and not _coin(game, plan["side"], f"{plan['key']}:again", blunder_chance(q)):
        plan["failed"] = plan["main"]
        plan["review"] = t                        # make the plan again, knowing this
        return
    for sq in main:
        if sq.player_led or getattr(sq.order, "src", "ai") == "player" or sq.strength() < 3:
            continue
        sq.rep.pop("intent", None)                # "Again!" - and they are given the same order
        sq.morale -= 6
        verdict(game, sq, -3.0)
    plan["again"] = plan.get("again", 0) + 1
    plan.setdefault("log", []).append((t, "The attack is to be renewed at once, on the same axis."))


def counter_odds(game, side, need) -> float:
    """The superiority wanted before counter-attacking into lost ground.  A commander who can't judge it
    either throws his reserve at anything, or never moves."""
    m = side_mind(game, side)
    if m["player"]:
        return need
    q = m["q"]
    if q >= 4.5:
        return need
    if m["flaw"] in ("glory", "martinet") or (m["flaw"] != "coward" and _coin(game, side, "counter", 0.5)):
        return 0.45
    return 3.0


def withdrawal(game, side):
    """(share of strength left, odds against) at which the commander gives the field up.  The drill is a
    quarter left at two and a half to one; a good man sees it coming and saves a third; a stubborn or a
    stupid one holds until there is nothing to save; a frightened one goes while he could still fight."""
    m = side_mind(game, side)
    if m["player"]:
        return 0.25, 2.5
    q = m["q"]
    if m["flaw"] == "coward":
        return 0.5, 1.3
    if q >= 6.5:
        return 0.32, 2.2
    if q < 3.5:
        return 0.12, 4.0
    return 0.25, 2.5


def combined_arms(game, v) -> bool:
    """Do this side's tanks wait for their infantry?  A poor commander sends the armour on alone."""
    m = side_mind(game, v.side)
    if m["player"] or m["q"] >= 5.0:
        return True
    return not _coin(game, v.side, "armour", blunder_chance(m["q"]) * 1.4)


def fire_plan(game, side, aims, default):
    """Which objective the preparation shoot goes down on, if any.  The good one puts it where the
    assault is going and when; the poor one forgets it, or shells a place nobody is attacking."""
    m = side_mind(game, side)
    if m["player"] or not aims:
        return default
    q = m["q"]
    from .plan import plans, ob_key
    main = {p["main"] for (s, _k), p in plans(game).items() if s == side and p["posture"] in ("attack", "meeting")}
    if default is not None:
        # (the same stretch of front as the guns were going to be laid on: a shoot far from the troops it is
        # for would drag the whole simulated field out to meet it)
        aims = [o for o in aims if abs(o.x - default.x) + abs(o.y - default.y) <= 60]
    if q >= 5.5:
        want = [o for o in aims if ob_key(o) in main]
        return want[0] if want else default
    if _coin(game, side, "prep", blunder_chance(q)):
        if _coin(game, side, "prep2", 0.5):
            return None                           # no fire plan at all
        other = [o for o in aims if ob_key(o) not in main]
        return other[0] if other else default
    return default


def dither(game, plan) -> bool:
    """Order, counter-order, disorder: a poor commander changes his mind in the middle of it."""
    m = side_mind(game, plan["side"])
    if m["player"] or m["q"] >= 4.0 or plan["posture"] != "attack" or plan.get("fix") is None:
        return False
    t = game.turn
    if t - plan.get("dither_turn", plan["made"]) < 240:
        return False
    plan["dither_turn"] = t
    if game.rng.random() >= blunder_chance(m["q"]) * 0.5:
        return False
    plan["main"], plan["fix"] = plan["fix"], plan["main"]
    for g in plan["groups"].values():
        if g["role"] in ("main", "fix"):
            g["role"] = "fix" if g["role"] == "main" else "main"
            for sid in g["ids"]:
                plan["roles"][sid] = g["role"]
    return True
