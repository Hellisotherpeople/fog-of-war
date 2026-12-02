"""Comrades: what men do for each other without being told.

An army drills one thing into a man before anything else: look after the man beside you.  This is that drill,
for every soldier on the field, and you are one of the men it applies to.

In a fight (each from something that has just happened, never from a search of the field):
- a man who sees what his mate hasn't shouts it, and where (spotted);
- a mate who is hit is fired for, dragged into cover and stayed with, and smoked off if he is trying to get
  back (hit);
- a man who runs dry is thrown a magazine by whoever has one that fits (dry); while he reloads or clears a
  stoppage the next man takes his arc (hands_full); when he moves under fire somebody covers him and says so
  (moving); his mate keeps on his shoulder (pair_up); a gun whose gunner is down is picked up (gunner_down).
In a quiet hour (quiet_hour, from social.py's quiet life): a ration or a canteen held out, a dressing looked
at, a turn with the spade, the watch taken so a done-in man can sleep, ammunition evened out, a new man
shown how things are done, the story of what somebody did, the rumour.

What a man does unprompted has reasons (willing): what he thinks of the other (esteem: people.opinion when
it is you, the buddy pairs and the section's regard for its leader between the others), his own nerve,
state and danger, how new he is, his army's habits, and what he has lately seen the other man do
(witnessed, from heroism.py: valour raises nerve and willingness in those who saw it, by how much they
already thought of him, and fades in a few minutes; a man seen to run loses help exactly when he needs it).
The drilled things - a warning, covering fire, a dressing, a magazine - a man does even for somebody he
dislikes, grudgingly and late.  Favours he keeps for those he likes.

What reaches you goes through one director (allow): so many things a minute by your rank, urgent ones once,
trivial ones only in a lull.  An offer or a request (ask) waits a little for your nod (Space), your answer
(E) or nothing at all, and is remembered either way.  staffwork.py builds the rank on top of this: the men
who come to an NCO, and the headquarters that works for an officer.

Nothing here is magic and nothing scans the field: every entry is called with the man it concerns, looks
only at who is within a few yards of him, and moves the numbers the rest of the game already uses (morale,
suppression, opinion, real kit).  FOW_COMRADES=0 turns the layer off (for measuring).
"""
from __future__ import annotations

import os

from . import people as PP

ENABLED = os.environ.get("FOW_COMRADES", "1") != "0"

REACH = 7                 # tiles: the men beside him
HALF_LIFE = 90.0          # seconds for what he saw to lose half its hold
INSPIRE_MAX = 2.0
OPINION = {"kill_close": 0.5, "hold": 0.5}     # what a deed does for a man's name, against the rest (1.0)
GOOD = (170, 205, 160)
WANT = (235, 215, 140)

# which column of the tally a thing belongs in (tools: the before/after table)
CAT = {"warn": "warn", "cover": "help", "arc": "help", "fire": "help", "mag": "help", "drag": "help",
       "stay": "help", "smoke": "help", "pair": "help", "dress": "help", "dig": "help", "stag": "help",
       "ammo": "help", "carry": "help", "food": "give", "water": "give", "smoke_share": "give", "gift": "give",
       "tip": "correct", "advise": "correct", "fixed": "correct", "story": "speak", "rumour": "speak",
       "word": "speak", "greet": "speak", "rank": "speak", "thanks": "speak", "letter": "speak",
       "rally": "follow", "example": "follow", "report": "report", "staff": "report", "request": "ask",
       "decision": "ask", "check": "ask", "gun": "help", "orderly": "give", "runner": "help", "signals": "report"}
# what each army's training and habit adds to a man's readiness to look after his neighbour
HABIT = {"japan": 8, "finland": 8, "germany": 6, "australia": 6, "newzealand": 6, "uk": 5, "canada": 5, "india": 5,
         "poland": 5, "usa": 4, "ussr": 2, "france": 2, "china": 0, "hungary": -1, "italy": -2, "romania": -3}
BUSY = ("support_job", "litter", "runner", "escort", "escort_prisoner", "patient", "to_aid", "at_aid", "surgery",
        "helping_v", "personnel_dispatch", "situation_dispatch", "mate")
ANSWER: dict = {}          # ask kind -> fn(game, q, asker, yes, how)
ASK_KIND = {"share": "food", "stag": "stag", "visit": "decision", "resupply": "decision", "advise": "advise",
            "check": "check", "fire": "runner",
            "errand": "runner", "pullback": "decision", "letters": "decision", "charge": "decision",
            "ship_coffee": "food", "ship_help": "aid"}
JOBS: dict = {}            # job kind -> fn(game, a, b, job, vis, near_enemy)


# ============================================================================ state
def state(game) -> dict:
    st = game.__dict__.get("comrades")
    if st is None:
        st = game.__dict__["comrades"] = dict(tally={}, tally_npc={}, asks=[], seq=0, spent=[], tray=[],
                                              with_you={}, clock={}, stories=[], told={}, hq={}, rank=None,
                                              partner=None, hinted=0)
    return st


def note(game, kind, a, b) -> None:
    """It happened: for the count (yours in one column, the other men's in another)."""
    st = state(game)
    t = st["tally" if b is not None and b.is_player else "tally_npc"]
    k = CAT.get(kind, kind)
    t[k] = t.get(k, 0) + 1


def cheb(a, b) -> int:
    return max(abs(a.x - b.x), abs(a.y - b.y))


def who(game, aid):
    """The man with this number, if he is alive and on his feet somewhere (the turn's own index: no search)."""
    if aid is None:
        return None
    _pos, acts = game.actor_array()
    i = game._arr_index.get(aid)
    return acts[i] if i is not None else None


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def fit(a) -> bool:
    """On his feet and his own man."""
    return a.active and not a.downed and a.vehicle is None and not a.ai.get("civilian") and \
        a.ai.get("sleeping") is None


def free(a) -> bool:
    """Fit, and not already on somebody's errand."""
    if not fit(a) or a.is_player or a.carrying is not None:
        return False
    ai = a.ai
    for k in BUSY:
        v = ai.get(k)
        if v and not (k == "mate" and v["kind"] in ("pair", "elbow")):    # (keeping close can wait)
            return False
    return True


def tier(game, a) -> int:
    """0 one of the lads, 1 an NCO, 2 a platoon officer, 3 a company commander, 4 battalion and up."""
    try:
        g = a.command_grade
    except Exception:
        g = a.rank
    sq = a.squad
    if g >= 11:
        return 4
    if g >= 10:
        return 3
    if g >= 8:
        return 2
    if g >= 2 or (sq is not None and sq.leader is a and len(sq.members) > 1):
        return 1
    return 0


def eyes_on(game, b) -> int:
    """How many men at once will drop what they are at for b: one for a private, two for the NCO who leads
    them, three for their officer, four for the colonel.  (Men watch their leader: it is him they wait on.)"""
    tr = tier(game, b)
    return 1 + (tr >= 1) + (tr >= 2) + (tr >= 4)


def in_contact(game, b) -> bool:
    sq = b.squad
    return (sq is not None and game.turn - sq.last_contact < 12) or b.suppression > 15 or \
        game.turn - b.hit_turn < 10


# ============================================================================ what one man thinks of another
def esteem(game, a, b) -> float:
    """What a thinks of b, -100..100.  Of you: people.opinion.  Of another man: his mate, his section, what the
    section makes of its leader - and whatever he has seen him do (warm)."""
    if b.is_player:
        return PP.opinion(game, a)
    v = (a.ai.get("est") or {}).get(b.id)
    if v is not None:
        return v
    v = 0.0
    sq = a.squad
    if sq is not None and sq is b.squad:
        v = 10.0
        if a.ai.get("buddy") == b.id:
            v += 28.0
        if sq.leader is b and not a.is_player:
            v = 5.0 + 0.5 * PP.regard(game, a)
    elif a.side != b.side:
        v = -35.0
    if b.ai.get("new_to_section") is not None:
        v -= 6.0
    return v


def warm(game, a, b, delta, why=None) -> None:
    """a thinks better (or worse) of b for something b did."""
    if a is b or a.is_player:
        return
    if b.is_player:
        PP.like(game, a, delta, why)
        return
    est = a.ai.setdefault("est", {})
    est[b.id] = max(-100.0, min(100.0, esteem(game, a, b) + delta))
    if len(est) > 6:
        del est[next(iter(est))]


def inspiration(game, a, by=None) -> float:
    """What he saw a while ago and is still carrying: above 0 a brave thing, below it somebody quitting.
    Halves every minute and a half.  by: only what this man did."""
    rec = a.ai.get("insp")
    if rec is None:
        return 0.0
    v = rec[0] * 0.5 ** ((game.turn - rec[1]) / HALF_LIFE)
    if abs(v) < 0.05:
        a.ai.pop("insp", None)
        return 0.0
    if by is not None and rec[2] != by.id:
        return 0.0
    return v


def partner(game, b):
    """The man who looks out for b first: his buddy (people.buddy); for you, the mate in your section who
    thinks most of you (looked at again every few minutes, or when he is gone)."""
    if not b.is_player:
        return PP.buddy(game, b)
    st = state(game)
    rec = st.get("partner")
    sq = b.squad
    if rec is not None and game.turn - rec[1] < 240:
        o = who(game, rec[0])
        if o is not None and o.alive and o.squad is sq and o.state == "ok" and not o.ai.get("to_aid"):
            return o
    if sq is None:
        return None
    best = None
    for o in sq.members:
        if o is b or not o.alive or o.state != "ok" or o.vehicle is not None or o.ai.get("to_aid"):
            continue
        v = esteem(game, o, b) + (10 if o.ai.get("buddy") is None else 0) - 2 * min(10, cheb(o, b)) - \
            (15 if o is sq.leader else 0) - (20 if o.role in ("medic", "radioman") else 0)
        if best is None or v > best[0]:
            best = (v, o)
    st["partner"] = (best[1].id, game.turn) if best else None
    return best[1] if best else None


def _nerve(a) -> float:
    try:
        from .skills import effective
        return effective(a, "nerve")
    except Exception:
        return 5.0


def willing(game, a, b, risk=0.0, drilled=True):
    """Will a do it for b, and how soon?  (yes or no, seconds before he gets to it, whether he grudges it.)

    drilled: the things an army trains into a man (a warning, covering fire, a dressing, ammunition) - done
    for anybody on his side, late for a man he dislikes.  Favours (his own food, a tip, the watch) are for
    those he likes.  risk 0..1: how much of himself it puts in the way."""
    if a is b or not fit(a) or a.side != b.side or a.state != "ok":
        return False, 0, False
    if b.is_player and getattr(game, "renegade", False):
        return False, 0, False
    if a.suppression > 80 or a.morale < 12:
        return False, 0, False                      # (a man with his face in the dirt helps nobody)
    e = esteem(game, a, b)
    s = 50.0 + 0.5 * e + HABIT.get(a.nation, 0)
    if a.ai.get("buddy") == b.id or (b.is_player and (state(game).get("partner") or (None,))[0] == a.id):
        s += 12.0
    s += 3.0 * (_nerve(a) - 5.0)
    insp = inspiration(game, a)
    if insp:
        rec = a.ai.get("insp")
        s += insp * (12.0 if rec is not None and rec[2] == b.id else 5.0)
    s -= 0.3 * a.suppression + 0.5 * max(0.0, 40.0 - a.morale) + 30.0 * risk
    if a.ai.get("new_to_section") is not None:
        s -= 10.0                                   # (a new man doesn't yet know what is wanted of him)
    if a.body.bleed_rate() > 0.5:
        s -= 25.0
    owed = (a.ai.get("owe") or {}).get(b.id, 0)
    s += 4.0 * max(-3, min(3, owed))                # (help given is returned; help refused is remembered)
    grudge = e < -10
    if drilled:
        if s < 8.0:
            return False, 0, grudge
        return True, int(max(0.0, min(30.0, (58.0 - s) * 0.5))), grudge
    if s < 52.0:
        return False, 0, grudge
    return True, int(max(0.0, min(20.0, (70.0 - s) * 0.4))), False


def credit(game, helper, helped, n=1, why=None) -> None:
    """helper did something for helped: the helped man owes him, and thinks the better of him."""
    owe = helped.ai.setdefault("owe", {})
    owe[helper.id] = max(-5, min(5, owe.get(helper.id, 0) + n))
    if len(owe) > 6:
        del owe[next(iter(owe))]
    if not helped.is_player:
        warm(game, helped, helper, 2.0 * n, why)


def did_for(game, kind, who=None) -> None:
    """You did something for a man (duty.good_deed: patched, rescue, ammo): he owes you, and those who saw
    it think the better of you."""
    if not ENABLED or who is None or game.player is None:
        return
    p = game.player
    n = {"rescue": 3, "patched": 2, "ammo": 1}.get(kind, 1)
    credit(game, p, who, n)
    if who.alive and who.body.conscious and kind in ("patched", "ammo", "rescue", "shared") and \
            words(game, who, "c_owe", "thanks", 2, gap=45, her=p.female):
        note(game, "thanks", who, p)
    if kind == "rescue":
        witnessed(game, p, "rescue", who)


def lend_hand(game, a, vis=None, near_enemy=999):
    """For the autopilot (jobs.py): your man looks about him and does what any of them would - a magazine to
    a dry mate, a dressing on a bleeder beside him.  The cost in moves, or None."""
    if not ENABLED or not fit(a):
        return None
    from .ammo import hand_over, hand_over_possible
    for o in game.near(a.x, a.y, 2, a.side):
        if o is a or not o.active or o.vehicle is not None or o.z != a.z:
            continue
        w = o.weapon
        if w is not None and w.t.kind == "gun" and w.loaded <= 0 and o.ammo_for(w) is None and \
                hand_over_possible(a, w) and cheb(a, o) <= 1:
            if hand_over(game, a, o, w, 1):
                credit(game, a, o, 1)
                note(game, "mag", a, o)
                return 100
    return None


# ============================================================================ words
def speak(game, a, key, tone="talk", dur=3, **fmt):
    """He says a line of `key` in his own language (the speech director's choice and dice).  Returns the
    English of it, or None if he has nothing to say."""
    if not a.alive or a.is_player or not a.body.conscious:
        return None
    from . import speechdir
    from .data.phrases import lang
    lg = lang(a.nation)
    en_fmt = dict(fmt)
    if isinstance(fmt.get("dir"), int):
        from .data.lines import DIRS
        en_fmt["dir"] = DIRS["en"][fmt["dir"] % 8]
        fmt["dir"] = DIRS.get(lg, DIRS["en"])[fmt["dir"] % 8]
    try:
        d = speechdir.of(game)
        text, k = speechdir.choose(d, game, a, key, None, fmt)
    except Exception:
        if os.environ.get("FOW_DEBUG"):
            raise
        return None
    if not text:
        return None
    d.fresh = (text, k)
    a.ai["said"] = game.turn
    a.say(text, game.turn, dur, tone=tone)
    if lg == "en":
        return text
    # the English of the line he chose, with the same blanks filled (the pair is in the line tables)
    from . import women
    from .data.lines import TR
    tr = TR.get(lg) or {}
    for line in speechdir.pool(a.nation, k)[0]:
        en = tr.get(line)
        if en is None:
            continue
        try:
            if women.of_her(bool(fmt.get("her")), lg, line).format(**fmt) == text:
                return women.gloss(lg, line, en, fmt.get("her")).format(**en_fmt)   # (said of a woman: 'After her!')
        except (KeyError, IndexError, ValueError):
            continue
    from .translate import english
    return women.gloss("en", "", english(a.nation, text), fmt.get("her")) or text


def _tell(game, a, text, cat="shout") -> None:
    """His words in your log (in English: the story is told in it)."""
    game.msg(f"{a.rank_short} {a.last_name}: '{text}'", cat)


def _narrate(game, text, cat="good") -> None:
    game.msg(text, cat)


CAP = (2, 3, 4, 5, 5)       # things said to you in a quiet minute, by tier


def allow(game, pri, key=None, gap=0) -> bool:
    """The director: may this reach you now?  pri 0 urgent (it interrupts, but only once), 1 matters,
    2 routine, 3 trivial (a lull, and nothing else just said).  key/gap: not the same thing twice inside gap."""
    st = state(game)
    t = game.turn
    p = game.player
    if p is None or not p.alive:
        return False
    if key is not None and t - st["clock"].get(key, -99999) < gap:
        return False
    spent = st["spent"] = [x for x in st["spent"] if t - x < 60]
    fight = in_contact(game, p)
    if pri <= 0:
        ok = sum(1 for x in spent if t - x < 10) < 2
    elif fight:
        ok = pri == 1 and len(spent) < 3
    else:
        ok = len(spent) < CAP[tier(game, p)] and (pri < 3 or not spent or t - spent[-1] >= 15)
    if ok:
        spent.append(t)
        if key is not None:
            st["clock"][key] = t
    return ok


def hears(game, a, r=10) -> bool:
    p = game.player
    return p is not None and p.alive and p.body.conscious and a.z == p.z and cheb(a, p) <= r


def words(game, a, key, kind, pri=2, cat="shout", tone="talk", gap=20, extra=None, **fmt) -> bool:
    """He says it to you: the bubble in his language, the line in your log.  False if this isn't the moment
    (the director), or you are out of earshot."""
    if not hears(game, a) or not allow(game, pri, kind, gap):
        return False
    en = speak(game, a, key, tone, **fmt) or ""
    text = (en + (" " + extra if extra else "")).strip()
    if text:
        _tell(game, a, text, cat)
    return True


def with_you(game, a, verb, secs) -> None:
    """For the panel and the marker: who is doing something for you now."""
    wy = state(game)["with_you"]
    wy[a.id] = (verb, game.turn + secs, f"{a.last_name}")
    if len(wy) > 6:
        del wy[next(iter(wy))]


def helpers(game) -> list:
    wy = state(game)["with_you"]
    t = game.turn
    for k in [k for k, v in wy.items() if v[1] < t]:
        del wy[k]
    return [(k, v[0], v[2]) for k, v in wy.items()]


# ============================================================================ offers and requests
def ask(game, a, kind, key, text, short, ttl=45, pri=2, gap=90, **data):
    """a wants an answer from you: an offer, a request, a decision.  It waits ttl seconds for a nod (Space),
    an answer (E) or nothing; ANSWER[kind] is told which.  None if this isn't the moment."""
    st = state(game)
    if len(st["asks"]) >= 3 or any(q["kind"] == kind for q in st["asks"]):
        return None
    if not hears(game, a, 12) or not allow(game, pri, "ask:" + kind, gap):
        return None
    st["seq"] += 1
    en = speak(game, a, key, "talk", **{k: data[k] for k in ("name", "her") if data.get(k)}) if key else None
    line = ((en + " ") if en else "") + text
    q = dict(id=st["seq"], by=a.id, name=f"{a.rank_short} {a.last_name}", kind=kind, text=line, short=short,
             born=game.turn, until=game.turn + ttl, pri=pri, data=data)
    st["asks"].append(q)
    note(game, ASK_KIND.get(kind, "request"), a, game.player)
    _tell(game, a, line, "warn" if pri <= 1 else "shout")     # (what can't wait stops a march or a rest, once)
    if st.get("hinted", 0) < 2 and not game.__dict__.get("autopilot"):
        st["hinted"] = st.get("hinted", 0) + 1
        game.msg(f"(Space: a nod - yes.  E: answer {a.him}.  Or let it pass.)", "info")
    a.ai["talking"] = game.turn + min(ttl, 8)      # (he waits on you a moment)
    return q


def top(game):
    asks = state(game)["asks"]
    return min(asks, key=lambda q: (q["pri"], q["born"])) if asks else None


def answer(game, q, yes, how="you") -> bool:
    """yes True / False / None (it lapsed).  how: you, auto (your man on autopilot), timeout."""
    st = state(game)
    if q not in st["asks"]:
        return False
    st["asks"].remove(q)
    a = who(game, q["by"])
    fn = ANSWER.get(q["kind"])
    if fn is not None:
        fn(game, q, a, yes, how)
    if a is not None:
        a.ai.pop("talking", None)
    return True


def nod(ps) -> bool:
    """Space: yes to whoever is waiting on you."""
    g = ps.game
    q = top(g)
    if q is None:
        return False
    answer(g, q, True)
    return True


def answer_key(ps) -> bool:
    """E, when somebody is waiting on you: yes, no, later - or talk to someone else."""
    g = ps.game
    q = top(g)
    if q is None:
        return False
    from .render import Popup
    opts = [("Yes", True, GOOD, True), ("No", False, (240, 170, 110), True), ("Not now", "later", None, True),
            ("Talk to someone", "talk", None, True)]
    import textwrap

    def chosen(v):
        if v == "talk":
            from .talk import talk_key
            return talk_key(ps)
        if v == "later":
            return None
        answer(g, q, v)

    ps.open_popup(Popup(q["name"], opts, ps._screen_anchor(), lines=textwrap.wrap(q["text"], 56), width=60),
                  chosen)
    return True


def panel_lines(game, width=40) -> list:
    """(text, colour) for the side panel, wrapped to it: who wants you, who is with you."""
    if not ENABLED or game.__dict__.get("comrades") is None:
        return []
    import textwrap
    out = []
    q = top(game)
    if q is not None:
        for line in textwrap.wrap(f"{q['name'].split()[-1]}: {q['short']}", width)[:2]:
            out.append((line, WANT))
        out.append(("[Space] yes  [E] answer"[:width], WANT))
    hs = helpers(game)
    if hs:
        for line in textwrap.wrap("With you: " + ", ".join(f"{n} ({v})" for _i, v, n in hs[:3]), width)[:2]:
            out.append((line, GOOD))
    return out


def cue(game, a):
    """For the map and the animation: 'ask' if he is waiting on you, 'help' if he is doing something for you."""
    st = game.__dict__.get("comrades")
    if not st:
        return None
    if any(q["by"] == a.id for q in st["asks"]):
        return "ask"
    v = st["with_you"].get(a.id)
    return "help" if v is not None and v[1] >= game.turn else None


def cue_bg(game, a, bg=None):
    c = cue(game, a)
    return (92, 78, 20) if c == "ask" else (26, 70, 40) if c == "help" else bg


# ============================================================================ jobs: a few seconds of a man's time
def give_job(game, a, b, kind, delay=0, secs=40, **data) -> None:
    a.ai["mate"] = dict(kind=kind, to=b.id, at=game.turn + delay, until=game.turn + delay + secs, **data)


def _drop(game, a):
    job = a.ai.pop("mate", None)
    if job is not None and job["kind"] in ("drag",) and a.carrying is not None:
        from . import actions as A
        A.put_down(game, a)
    return None


def act(game, a, vis, sq, near_enemy=999):
    """From ai.soldier_act, for a man with something on for a mate.  The cost in moves, or None to go on with
    his own business."""
    job = a.ai.get("mate")
    if job is None:
        return None
    t = game.turn
    b = who(game, job["to"])
    if b is None or not b.alive or b.state != "ok" or t > job["until"] or not fit(a) or a.z != b.z or \
            a.suppression > 85 or a.morale < 10 or b.vehicle is not None:
        return _drop(game, a)
    if t < job["at"]:
        return None                    # (not yet: he finishes what he's at - a man who doesn't care for you is slow)
    fn = JOBS.get(job["kind"])
    if fn is None:
        return _drop(game, a)
    return fn(game, a, b, job, vis, near_enemy)


def _is_dry(b) -> bool:
    w = b.weapon
    return w is not None and w.t.kind == "gun" and bool(w.t.cal) and w.loaded <= 0 and b.ammo_for(w) is None and \
        w.t.cat not in ("mortar", "at_disposable", "flamer")


def _job_mag(game, a, b, job, vis, near_enemy):
    from .ammo import hand_over, hand_over_possible
    w = b.weapon
    if w is None or not _is_dry(b) or not hand_over_possible(a, w):
        return _drop(game, a)
    d = cheb(a, b)
    if d <= 6:
        from .senses import los_clear
        if d <= 1 or los_clear(game, a.x, a.y, b.x, b.y):
            n = hand_over(game, a, b, w, 1 if d > 1 else 2)
            a.ai.pop("mate", None)
            if not n:
                return None
            credit(game, a, b, 2, f"threw {b.him} a magazine when {b.he} was dry")
            note(game, "mag", a, b)
            speak(game, a, "c_grudge" if job.get("grudge") else "c_mag", "shout")
            if b.is_player:
                _narrate(game, f"{a.rank_short} {a.last_name} " + ("throws" if d > 1 else "hands") +
                         f" you ammunition for your {w.t.name}." + (f" {a.He} takes {a.his} time about it."
                                                                     if job.get("grudge") else ""))
            return 100
    from .ai import path_step
    return path_step(game, a, b.x, b.y) or _drop(game, a)


def _cover_step(game, a):
    from .ai import best_step, do_step
    brain = game.brains[a.side]
    if brain.safety is None:
        return None
    return do_step(game, a, best_step(game, a, [(brain.safety, 1.0)], crowd=False))


def _job_drag(game, a, b, job, vis, near_enemy):
    """To him, a hand in his webbing, back to something solid, a dressing on - and stay."""
    from . import actions as A
    from .ai import fix_stance, path_step
    t = game.turn
    if a.carrying is b:
        m = game.map
        done = float(m.pos_cover[a.x, a.y]) >= 40 or t - job.get("got", t) >= 10
        c = None if done else _cover_step(game, a)
        if c:
            job["moved"] = job.get("moved", 0) + 1
            return c
        A.put_down(game, a)
        job.update(kind="stay", until=t + 60)
        speak(game, a, "c_stay", "talk", her=b.female)
        if b.is_player:
            _narrate(game, f"{a.rank_short} {a.last_name} " + ("gets you behind something and stays with you."
                                                                if job.get("moved") else "stays with you."))
            with_you(game, a, "with you", 60)
        note(game, "stay", a, b)
        return 100
    cb = b.ai.get("carried_by")
    if (cb is not None and cb != a.id) or not (b.downed or b.body.bleed_rate() > 0.8):
        return _drop(game, a)
    if cheb(a, b) > 1:
        fix_stance(game, a, 1)
        return path_step(game, a, b.x, b.y) or _drop(game, a)
    if float(game.map.pos_cover[b.x, b.y]) >= 40 or not b.downed:
        job.update(kind="stay", until=t + 60)          # (he is behind something already: see to him here)
        return None
    c = A.pick_up(game, a, b)
    if not c:
        return _drop(game, a)
    job["got"] = t
    speak(game, a, "c_drag", "shout")
    credit(game, a, b, 3, f"pulled {b.him} into cover when {b.he} was hit")
    note(game, "drag", a, b)
    if b.is_player:
        with_you(game, a, "pulling you in", 20)
    return c


def _job_stay(game, a, b, job, vis, near_enemy):
    """Beside a hurt man: the dressing if he has one, then his rifle between the man and the war."""
    from . import actions as A
    from .ai import fix_stance, path_step
    if not (b.downed or b.body.bleed_rate() > 0.3):
        return _drop(game, a)
    if cheb(a, b) > 1:
        return path_step(game, a, b.x, b.y) or _drop(game, a)
    if b.body.bleed_rate() >= 0.5 and (a.medical("bandage") is not None or a.medical("tourniquet") is not None):
        c = A.treat(game, a, b)
        if c:
            return c
    if not job.get("calm"):
        job["calm"] = True
        b.morale = min(100.0, b.morale + 6)
    if vis:
        return None                                   # (somebody to shoot at: he does, from beside him)
    return fix_stance(game, a, 1) or 100


def _job_dress(game, a, b, job, vis, near_enemy):
    from . import actions as A
    from .ai import path_step
    if vis or not any(not (w.bandaged or w.tourniquet) for w in b.body.wounds) or \
            a.medical("bandage") is None:
        return _drop(game, a)
    if cheb(a, b) > 1:
        return path_step(game, a, b.x, b.y) or _drop(game, a)
    a.ai.pop("mate", None)
    c = A.treat(game, a, b)
    if c:
        credit(game, a, b, 2, f"dressed {b.his} wound")
        note(game, "dress", a, b)
    return c


def _job_dig(game, a, b, job, vis, near_enemy):
    """A turn with the spade on the other man's hole."""
    from . import actions as A
    from .ai import path_step
    if vis or b.ai.get("dig_work_until", -9) < game.turn - 4 or a.has_tool("shovel") is None:
        return _drop(game, a)
    if cheb(a, b) > 1:
        return path_step(game, a, b.x, b.y) or _drop(game, a)
    b.dig_progress += A.digging_rate(game, a)
    if not job.get("said"):
        job["said"] = True
        credit(game, a, b, 1, f"dug with {b.him}")
        note(game, "dig", a, b)
        if b.is_player:
            with_you(game, a, "digging", job["until"] - game.turn)
    return 100


def _job_pair(game, a, b, job, vis, near_enemy):
    """On his mate's shoulder while the fight lasts: he closes up when the other man moves on."""
    sq = b.squad
    if sq is None or game.turn - sq.last_contact > 20:
        return _drop(game, a)
    if vis or cheb(a, b) <= 3 or b.moved_turn < game.turn - 3:
        return None
    from .ai import path_step
    return path_step(game, a, b.x, b.y)


def _job_gun(game, a, b, job, vis, near_enemy):
    """The gun whose gunner is down: to it, and into action."""
    from . import actions as A
    from .ai import path_step
    from .entities import things_at
    x, y = job["spot"]
    if cheb_xy(a, x, y) > 0:
        return path_step(game, a, x, y) or _drop(game, a)
    a.ai.pop("mate", None)
    for it, _h in things_at(game.map, x, y):
        if it.t.kind == "gun" and it.t.cat in ("lmg", "hmg") and it.functional:
            c = A.pickup(game, a, it, x, y)
            if c:
                if a.invent.contains(it):
                    A.wield(game, a, it)
                speak(game, a, "c_gun", "shout")
                note(game, "gun", a, None)
                return c
    return None


def cheb_xy(a, x, y) -> int:
    return max(abs(a.x - x), abs(a.y - y))


JOBS.update(mag=_job_mag, drag=_job_drag, stay=_job_stay, dress=_job_dress, dig=_job_dig, pair=_job_pair,
            gun=_job_gun)


# ============================================================================ in a fight
def _mates(game, b, r=REACH):
    """The men beside b who could do something for him, his own mate first."""
    out = [o for o in game.near(b.x, b.y, r, b.side) if o is not b and not o.is_player and o.z == b.z and fit(o)]
    pid = b.ai.get("buddy") if not b.is_player else (state(game).get("partner") or (None,))[0]
    out.sort(key=lambda o: (o.id != pid, cheb(o, b)))
    return out


def _octant(dx, dy) -> int:
    import math
    return int(round(math.atan2(dx, -dy) / (math.pi / 4))) % 8


def spotted(game, a) -> bool:
    """a can see the enemy: is there a mate beside him who can't, and ought to know?  He shouts it and where,
    and the other man knows it too."""
    if not ENABLED or not a.visible or game.turn - a.ai.get("warned", -99) < 20 or not fit(a) or a.is_player:
        return False
    t = game.turn
    seen = None
    for o in game.near(a.x, a.y, REACH, a.side):
        if o is a or not o.active or o.vehicle is not None or o.z != a.z or t - o.ai.get("warn_t", -99) < 15:
            continue
        for e in a.visible[:4]:
            if not getattr(e, "alive", True) or cheb(o, e) > 30:
                continue
            if t - (o.ai.get("warned_of") or {}).get(e.id, -999) < 90:
                continue                            # (he has been told about that one)
            if o.is_player:
                if seen is None:
                    seen = game.seen_enemies(60)
                if e in seen:
                    continue
            elif e in o.visible or t - (o.known.get(e.id) or (0, 0, -999))[2] < 20:
                continue
            ok, _d, _g = willing(game, a, o)
            if not ok:
                break
            from .brain import contact_kind
            kind = "tank" if getattr(e, "vt", None) is not None else contact_kind(e)
            key = {"tank": "c_warn_tank", "sniper": "c_warn_sniper", "mg": "c_warn_mg", "hmg": "c_warn_mg"}.get(
                kind, "c_warn")
            a.ai["warned"] = o.ai["warn_t"] = t
            wo = o.ai.setdefault("warned_of", {})
            wo[e.id] = t
            if len(wo) > 6:
                del wo[next(iter(wo))]
            d = _octant(e.x - o.x, e.y - o.y)
            if o.is_player:
                if not words(game, a, key, "warn", 0, "warn", "shout", 12, dir=d):
                    speak(game, a, key, "shout", dir=d)
                o.ai["fired_on"] = (e.x, e.y, t)        # (your man on autopilot turns to it like anyone)
            else:
                speak(game, a, key, "shout", dir=d)
                o.known[e.id] = (e.x, e.y, t, e)
                if not o.visible:
                    o.ai["fired_on"] = (e.x, e.y, t)    # (he turns to it: ai.return_fire)
            note(game, "warn", a, o)
            return True
    return False


def hit(game, b, attacker, res) -> None:
    """b has just been hit.  The men beside him: somebody fires on whoever did it; if he is down in the open
    somebody goes for him; if he is trying to get back, smoke."""
    if not ENABLED or not b.alive or b.state != "ok" or b.vehicle is not None or b.ai.get("civilian"):
        return
    t = game.turn
    if t - b.ai.get("hit_help", -99) < 12:
        return
    b.ai["hit_help"] = t
    src = None
    if attacker is not None and hasattr(attacker, "x") and getattr(attacker, "side", b.side) != b.side:
        src = (attacker.x, attacker.y)
    bad = b.downed or res.get("dmg", 0) > 22 or b.body.bleed_rate() > 1.5
    fired = dragged = 0
    most = 1 + eyes_on(game, b)
    exposed = float(game.map.pos_cover[b.x, b.y]) < 40
    for o in _mates(game, b, 9):
        if fired >= most and (dragged or not bad):
            break
        ok, delay, grudge = willing(game, o, b, 0.2)
        if not ok:
            continue
        if bad and not dragged and free(o) and not b.ai.get("carried_by") and o.role not in ("medic", "surgeon") \
                and cheb(o, b) <= 8 and (o.suppression < 60 or inspiration(game, o) > 0.5):
            ok2, delay2, _g = willing(game, o, b, 0.6 if exposed else 0.3)
            if ok2:
                o.ai.pop("help_buddy", None)             # (this is the same errand, done properly)
                give_job(game, o, b, "drag" if b.downed and exposed else "stay", delay2, 70, grudge=grudge)
                dragged = 1
                if b.is_player:
                    with_you(game, o, "coming for you", delay2 + 20)
                continue
        if src is not None and fired < most and not o.visible and o.weapon is not None and o.weapon.loaded > 0 and \
                game.turn - (o.ai.get("fired_on") or (0, 0, -99))[2] > 4:
            o.ai["fired_on"] = (src[0], src[1], t + min(delay, 6))
            fired += 1
            note(game, "fire", o, b)
            if b.is_player:
                with_you(game, o, "firing for you", 8)
    # smoke between him and them, if he is hit and has ground to cross
    sq = b.squad
    if src is not None and bad and exposed and sq is not None and t - sq.rep.get("smoked", -999) > 90 and \
            cheb_xy(b, *src) > 8:
        for o in _mates(game, b, 9):
            sm = next((g for g in o.grenades() if g.t.gtype == "smoke"), None)
            if sm is None or not free(o) or not willing(game, o, b, 0.1)[0]:
                continue
            dx, dy = src[0] - b.x, src[1] - b.y
            n = max(abs(dx), abs(dy))
            o.ai["throw_smoke"] = (b.x + round(dx * 4 / n), b.y + round(dy * 4 / n), t)
            sq.rep["smoked"] = t
            speak(game, o, "c_smoke", "shout")
            note(game, "smoke", o, b)
            if b.is_player:
                with_you(game, o, "smoke", 10)
            break


def dry(game, b) -> bool:
    """b's weapon is empty and he has nothing for it: whoever beside him carries his calibre throws him some -
    at once if he thinks anything of him, when he gets round to it if he doesn't, never if he can't stand him."""
    if not ENABLED or game.turn - b.ai.get("dry_t", -99) < 20 or not _is_dry(b):
        return False
    b.ai["dry_t"] = game.turn
    from .ammo import hand_over_possible
    w = b.weapon
    for o in _mates(game, b):
        if not free(o) or not hand_over_possible(o, w):
            continue
        if esteem(game, o, b) < -40:
            if hears(game, o, 6) and b.is_player and allow(game, 2, "shirk", 120):
                speak(game, o, "c_shirk", "mutter", her=b.female)
                _narrate(game, f"{o.rank_short} {o.last_name} has what you need and looks the other way.", "warn")
            continue
        ok, delay, grudge = willing(game, o, b, 0.15)
        if not ok:
            continue
        give_job(game, o, b, "mag", delay, 45, grudge=grudge)
        if b.is_player:
            with_you(game, o, "ammunition", delay + 15)
        return True
    p = game.player
    if p is not None and not b.is_player and b.squad is not None and b.squad.leader is p:
        from . import staffwork
        staffwork.out_of(game, p, b)               # (nobody beside him has his calibre: his leader is told)
    return False


def hands_full(game, b) -> bool:
    """b is reloading or clearing a stoppage with the enemy about: the next man takes his arc."""
    if not ENABLED or game.turn - b.ai.get("arc_t", -99) < 15:
        return False
    n, most = 0, eyes_on(game, b)
    for o in _mates(game, b, 5):
        w = o.weapon
        if w is None or w.t.kind != "gun" or w.loaded <= 0 or o.ai.get("cover_for", 0) > game.turn:
            continue
        ok, delay, _g = willing(game, o, b)
        if not ok or delay > 6:
            continue
        b.ai["arc_t"] = game.turn
        o.ai["cover_for"] = game.turn + 8
        note(game, "arc", o, b)
        if b.is_player:
            with_you(game, o, "your arc", 8)
        if n == 0 and not (b.is_player and words(game, o, "c_arc", "arc", 1, "shout", "shout", 25)):
            speak(game, o, "c_arc", "shout")
        n += 1
        if n >= most:
            break
    return n > 0


def moving(game, b) -> bool:
    """b is moving with the enemy about: a mate covers him, and calls it."""
    if not ENABLED:
        return False
    bearing(game, b)
    if game.turn - b.ai.get("go_t", -99) < 25:
        return False
    n, most = 0, eyes_on(game, b)
    for o in _mates(game, b, 6):
        w = o.weapon
        if w is None or w.t.kind != "gun" or w.loaded <= 0 or o.moved_turn >= game.turn - 1 or \
                o.ai.get("cover_for", 0) > game.turn:
            continue
        ok, delay, _g = willing(game, o, b)
        if not ok or delay > 8:
            continue
        b.ai["go_t"] = game.turn
        o.ai["cover_for"] = game.turn + 6
        note(game, "cover", o, b)
        if b.is_player:
            with_you(game, o, "covering", 6)
        if n == 0 and not (b.is_player and words(game, o, "c_go", "cover", 1, "shout", "shout", 30, her=b.female)):
            speak(game, o, "c_go", "shout", her=b.female)
        n += 1
        if n >= most:
            break
    return n > 0


def bearing(game, b) -> int:
    """A leader on his feet and moving with the enemy about is seen by his men: those who have their heads
    down get them up a little (by what they think of him), and a man or two follows.  Not for privates."""
    tr = tier(game, b)
    if tr < 1 or b.stance == 2 or game.turn - b.ai.get("bear_t", -99) < 30:
        return 0
    b.ai["bear_t"] = game.turn
    lead_w = 1.0 + min(1.0, max(0, b.rank - 1) / 8.0)
    n = 0
    for o in game.near(b.x, b.y, 8 + 2 * tr, b.side):
        if o is b or o.is_player or not o.active or o.vehicle is not None or o.z != b.z or o.suppression < 25 or o.rank > b.rank:
            continue
        w = max(0.3, min(1.6, 0.8 + esteem(game, o, b) / 80.0)) * lead_w
        o.suppression = max(0.0, o.suppression - 3.0 * w)
        o.morale = min(100.0, o.morale + 1.0 * w)
        if n < 3 and w > 1.0 and o.suppression < 60:
            sq = o.squad
            if o.stance == 2 and sq is not None and sq.state in ("assault", "bound", "advance", "flank", "follow"):
                from . import actions as A
                A.set_stance(game, o, 1)               # (up, because he is)
            elif o.weapon is not None and o.weapon.loaded > 0 and not o.visible:
                o.ai["cover_for"] = max(o.ai.get("cover_for", 0), game.turn + 6)
            else:
                continue
            note(game, "example", o, b)
            n += 1
    return n


def pair_up(game, b) -> bool:
    """A fight has started: b's mate gets on his shoulder and stays there."""
    if not ENABLED:
        return False
    o = partner(game, b)
    if o is None or not free(o) or o.z != b.z or cheb(o, b) > 12 or o.role in ("lmg_gunner", "hmg_gunner", "medic", "mortarman"):
        return False
    ok, delay, _g = willing(game, o, b, 0.1)
    if not ok or delay > 10:
        return False
    give_job(game, o, b, "pair", delay, 240)
    note(game, "pair", o, b)
    if b.is_player:
        with_you(game, o, "on your shoulder", 60)
        if not words(game, o, "c_pair", "pair", 1, "shout", "shout", 120, her=b.female):
            speak(game, o, "c_pair", "shout", her=b.female)
    else:
        speak(game, o, "c_pair", "shout", her=b.female)
    return True


def gunner_down(game, dead) -> None:
    """The section's gun is lying beside a dead man: the nearest rifleman who is up to it takes it over."""
    if not ENABLED or dead.squad is None:
        return
    w = dead.weapon
    if w is None or w.t.kind != "gun" or w.t.cat not in ("lmg", "hmg"):
        return
    if dead.z != 0:
        return
    for o in sorted((m for m in dead.squad.members if m is not dead and free(m) and m.z == dead.z and cheb(m, dead) <= 10 and
                     m.role in ("rifleman", "lmg_assistant", "hmg_assistant", "smg_gunner")),
                    key=lambda m: (m.role not in ("lmg_assistant", "hmg_assistant"), cheb(m, dead))):
        if o.suppression > 60 and inspiration(game, o) <= 0:
            continue
        give_job(game, o, o, "gun", 2, 60, spot=(dead.x, dead.y))
        return


# ============================================================================ valour, and its opposite
def witnessed(game, actor, kind, target=None, friends=None, scale=1.0) -> None:
    """Men saw actor do it (heroism.brave / cowardly call this with the men in sight).  What each makes of it
    depends on what he already thought of the man and who the man is to him: his own leader counts for most.
    It raises nerve (morale up, suppression off, and for a few minutes a readier hand: inspiration) - no more.
    kind: a heroism kind, or 'break' / 'left' / 'hoard' for the things that cost a man his mates."""
    if not ENABLED or actor is None or not actor.alive:
        return
    bad = kind in ("break", "left", "hoard", "bully")
    t = game.turn
    if friends is None:
        friends = [o for o in game.near(actor.x, actor.y, 14, actor.side)
                   if o is not actor and o.active and o.z == actor.z]
    from .data.ranks import LT2
    lead_w = 1.0 + min(1.0, max(0, actor.rank - 1) / 8.0)        # (an officer seen under fire steadies more)
    told = followed = 0
    for f in friends:
        if f is actor or f.is_player or f.vehicle is not None:
            continue
        e = esteem(game, f, actor)
        w = max(0.3, min(1.6, 0.8 + e / 80.0))
        sq = f.squad
        if sq is not None and (sq.leader is actor or (actor.rank >= LT2 and actor.rank > f.rank)):
            w *= lead_w
        gain = OPINION.get(kind, 1.0) * max(0.2, 1.0 - max(0.0, e) / 70.0)   # (he can only think so well of a man)
        if bad:
            # the man who thought most of him takes it hardest
            lvl = -0.8 * scale * max(0.5, min(1.6, 0.8 + e / 80.0)) * (lead_w if actor.rank >= 2 else 1.0)
            warm(game, f, actor, -5.0 * scale * (lead_w if actor.rank >= 2 else 1.0),
                 {"break": "saw you run", "left": "saw you leave a man lying",
                  "hoard": "you kept it for yourself"}.get(kind))
        else:
            lvl = min(INSPIRE_MAX, 0.9 * scale * w)
            # (heroism.brave has already moved morale and suppression for everyone in sight: this is the
            # share that depends on the man)
            f.morale = min(100.0, f.morale + 3.0 * scale * max(0.0, w - 0.8))
            f.suppression = max(0.0, f.suppression - 4.0 * scale * max(0.0, w - 0.8))
            warm(game, f, actor, 3.0 * scale * w * gain,
                 {"rescue": "saw you go out for a man under fire", "charge": "saw you lead them in",
                  "kill_close": "saw you stand and fight", "stand": "saw you stand when others ran",
                  "hold": "saw you hold"}.get(kind, "saw what you did"))
            if lvl > 0.9 and f.stance == 2 and f.suppression < 75 and sq is not None and \
                    sq.state in ("assault", "bound", "advance", "flank") and told < 2:
                from . import actions as A
                A.set_stance(game, f, 1)               # (he gets up: the man in front of him did)
                speak(game, f, "c_rally", "shout", her=actor.female)
                note(game, "rally", f, actor)
                told += 1
            elif lvl > 0.7 and followed < 3 and not f.visible and f.weapon is not None and \
                    f.weapon.t.kind == "gun" and f.weapon.loaded > 0 and f.ai.get("cover_for", 0) <= t and \
                    sq is not None and t - sq.last_contact < 12:
                f.ai["cover_for"] = t + 8              # (and he fires: ai.suppress_known, at what they know of)
                note(game, "example", f, actor)
                followed += 1
        cur = inspiration(game, f)
        f.ai["insp"] = [max(-INSPIRE_MAX, min(INSPIRE_MAX, cur * 0.5 + lvl)), t, actor.id]
    sq = actor.squad
    if sq is not None and friends:
        sq.add_morale((-3.0 if bad else 2.5) * scale * lead_w)
    st = state(game)
    st["stories"].append((actor.id, kind, t, sq.id if sq is not None else 0))
    del st["stories"][:-8]


def tell_story(game, a, listeners) -> bool:
    """A quiet hour: a tells the men beside him what he saw somebody do.  It travels: those who hear it think
    the better (or the worse) of the man, a little, and it goes on from them."""
    st = state(game)
    t = game.turn
    for i, (hid, kind, when, sid) in enumerate(st["stories"]):
        if t - when > 5400:
            continue
        hero = who(game, hid)
        if hero is None or hero is a or not hero.alive or hero.side != a.side:
            continue
        key = (hid, a.squad.id if a.squad is not None else 0)
        if st["told"].get(key, 0) >= 2:
            continue
        bad = kind in ("break", "left", "hoard", "bully")
        nick = None
        if hero.is_player and not bad:
            from . import renown
            nick = renown.title(game)
        heard = False
        for o in listeners:
            if o is hero or o is a:
                continue
            if o.is_player:
                heard = words(game, a, "c_shame" if bad else "c_story", "story", 3, gap=240, her=hero.female)
            else:
                warm(game, o, hero, -1.5 if bad else 1.5, "heard you ran" if bad else "heard what you did")
        if hero.is_player and hears(game, a, 8) and allow(game, 3, "story_you", 300):
            en = speak(game, a, "c_shame" if bad else ("c_story_nick" if nick else "c_story"), "talk", nick=nick,
                       her=hero.female)
            if en:
                _narrate(game, f"{a.rank_short} {a.last_name} is telling them about you: '{en}'",
                         "warn" if bad else "good")
                note(game, "story", a, hero)
                heard = True
        elif not heard:
            speak(game, a, "c_shame" if bad else "c_story", "talk", her=hero.female)
        st["told"][key] = st["told"].get(key, 0) + 1
        if len(st["told"]) > 60:
            del st["told"][next(iter(st["told"]))]
        if not hero.is_player:
            note(game, "story", a, None)
        return True
    return False


# ============================================================================ a quiet hour
def quiet_hour(game, sq, men) -> bool:
    """From social.py, for a section with nothing happening: one man looks at the man beside him and sees
    what he needs.  True if something came of it."""
    if not ENABLED or not men:
        return False
    rng = game.rng
    a = rng.choice(men)
    if not free(a) or a.ai.get("chore") and a.ai["chore"][0] == "watch":
        return False
    p = game.player
    near = [o for o in game.near(a.x, a.y, 5, a.side) if o is not a and o.z == a.z and o.alive and
            o.state == "ok" and o.vehicle is None and not o.ai.get("civilian")]
    if not near:
        return False
    pid = a.ai.get("buddy")
    you = p if p in near and p.body.conscious else None
    if you is not None and (state(game).get("partner") or (None,))[0] == a.id:
        b = you
    else:
        b = next((o for o in near if o.id == pid), None) or rng.choice(near)
    from . import needs as N
    nb = N.of(b)
    t = game.turn
    asleep = b.ai.get("sleeping") is not None
    # ---- his wound
    if not asleep and a.medical("bandage") is not None and any(not (w.bandaged or w.tourniquet) for w in b.body.wounds):
        if willing(game, a, b)[0]:
            give_job(game, a, b, "dress", 0, 40)
            if b.is_player:
                words(game, a, "c_wound", "dress", 1, gap=60)
                with_you(game, a, "your wound", 30)
            else:
                speak(game, a, "c_wound")
            return True
    # ---- the hole he is digging
    if b.ai.get("dig_work_until", -9) >= t - 2 and a.has_tool("shovel") is not None and a.fatigue < 70:
        if willing(game, a, b, drilled=False)[0] or (sq.leader is a) or tier(game, b) >= 2:
            give_job(game, a, b, "dig", 0, 120)
            if b.is_player:
                words(game, a, "c_dig", "dig", 2, gap=120)
            else:
                speak(game, a, "c_dig")
            return True
    if asleep:
        return False
    # ---- ammunition evened out
    from .garrison import _spare as spare_ammo
    if b.weapon is not None and spare_ammo(game, a, b) and willing(game, a, b)[0]:
        from .ammo import hand_over
        if cheb(a, b) <= 2 and hand_over(game, a, b, b.weapon, 1):
            credit(game, a, b, 1, f"shared {a.his} ammunition")
            note(game, "ammo", a, b)
            if b.is_player:
                _narrate(game, f"{a.rank_short} {a.last_name} counts {a.his} clips, and passes one across to you.")
            return True
    # ---- food and water: a second ration, a canteen that isn't nearly dry
    for need, tool, key, kind in (("hunger", "ration", "c_food", "food"), ("thirst", "canteen", "c_water", "water")):
        if nb[need] < N.WANT:
            continue
        if tool == "ration" and b.find(lambda i: i.t.tool == "ration") is not None:
            continue
        if tool == "canteen" and b.find(lambda i: i.t.tool == "canteen" and i.uses > 0) is not None:
            continue
        it = N._spare(a, tool)
        if it is None or not willing(game, a, b, drilled=False)[0]:
            continue
        if b.is_player:
            what = "a ration" if tool == "ration" else f"{a.his} canteen"
            if ask(game, a, "share", key, "", f"offers {what}", 40, 2, 60, tool=tool) is not None:
                return True
            continue
        share(game, a, b, tool)
        speak(game, a, key)
        return True
    # ---- and the other way about: he is short, and you have it
    if b.is_player and not game.__dict__.get("renegade") and t - state(game)["clock"].get("ask:spare", -9999) > 240:
        want = wants_from(game, a, b)
        if want is not None and esteem(game, a, b) > -25:
            if ask(game, a, "spare", "c_request", f"Can you spare {want[1]}?", f"asks for {want[1]}", 40, 2, 240,
                   what=want[0], auto=True) is not None:
                return True
    # ---- a word for you where it counts
    if b.is_player and game.duty.rep < 0 and (esteem(game, a, b) > 30 or inspiration(game, a, b) > 0.4) and \
            a is not sq.leader and t - state(game)["clock"].get("word", -9999) > 900:
        if words(game, a, "c_word", "word", 2, gap=900, her=b.female):
            game.duty.rep = min(0.0, game.duty.rep + 2.0)
            note(game, "word", a, b)
            return True
    # ---- a cigarette
    if b.is_player and PP.life(b)["smoker"] and esteem(game, a, b) > 10 and \
            b.find(lambda i: i.t.tool == "cigarettes" and i.uses > 0) is None and \
            a.find(lambda i: i.t.tool == "cigarettes" and i.uses > 1) is not None and \
            t - state(game)["clock"].get("ask:share", -9999) > 300:
        if ask(game, a, "share", "offer_smoke", "", "offers a cigarette", 30, 3, 300, tool="cigarettes") is not None:
            return True
    # ---- the watch, for a man who is done in
    if b.is_player and (b.ai.get("sleep_debt", 0) > 60 or b.fatigue > 70) and not game.is_dark and \
            willing(game, a, b, drilled=False)[0]:
        if ask(game, a, "stag", "c_stag", "", "will take your watch", 40, 2, 600) is not None:
            return True
    # ---- a new man shown how things are done
    if b.ai.get("new_to_section") is not None or (b.is_player and green(game, b)):
        if a.ai.get("new_to_section") is None and (a.rank >= b.rank or a.kills > b.kills) and \
                willing(game, a, b, drilled=False)[0] and t - b.ai.get("tip_t", -9999) > 300:
            b.ai["tip_t"] = t
            if b.is_player:
                if not words(game, a, "c_tip", "tip", 3, gap=240):
                    return False
            else:
                speak(game, a, "c_tip")
            teach(game, a, b)
            note(game, "tip", a, b)
            return True
    # ---- what somebody did; the rumour
    if rng.random() < 0.5 and tell_story(game, a, near):
        return True
    if b.is_player and rng.random() < 0.35 and esteem(game, a, b) > 5 and allow(game, 3, "rumour", 420) and \
            hears(game, a, 4):
        from .talk import _leader_words, _rumour
        ld = a.squad.leader if a.squad is not None else None
        if ld is not None and ld is not a and not ld.is_player and esteem(game, a, b) > 25 and rng.random() < 0.4:
            text = _leader_words(game, a)
        else:
            text = _rumour(game, a)
        _tell(game, a, text)
        a.say("...", t, 3, voice="")
        note(game, "rumour", a, b)
        return True
    return False


def wants_from(game, a, b):
    """What a is short of that b could spare: ('ammo' | 'ration' | 'canteen', the words for it), or None."""
    from . import needs as N
    from .ammo import hand_over_possible, spare_rounds
    from .squadcare import low_ammo
    w = a.weapon
    if w is not None and low_ammo(a) and b.weapon is not None and hand_over_possible(b, w) and \
            spare_rounds(b, b.weapon) >= 3 * max(1, b.weapon.t.mag):
        return "ammo", "a clip" if w.t.mag <= 10 else "a magazine"
    n = N.of(a)
    if n["hunger"] >= N.WANT and a.find(lambda i: i.t.tool == "ration") is None and N._spare(b, "ration") is not None:
        return "ration", "something to eat"
    if n["thirst"] >= N.WANT and a.find(lambda i: i.t.tool == "canteen" and i.uses > 0) is None and \
            N._spare(b, "canteen") is not None:
        return "canteen", "a drink of water"
    return None


def _ans_spare(game, q, a, yes, how):
    """He asked you for something.  Given, it is remembered; refused, that is remembered too."""
    p = game.player
    if a is None or not a.alive:
        return
    what = q["data"]["what"]
    if yes and cheb(a, p) <= 6:
        ok = False
        if what == "ammo":
            from .ammo import hand_over
            ok = bool(a.weapon is not None and hand_over(game, p, a, a.weapon, 1))   # (duty.good_deed: did_for)
        else:
            ok = share(game, p, a, what)
            if ok:
                game.duty.good_deed(game, "shared", a)
        if ok:
            _narrate(game, f"You pass {q['name']} " + {"ammo": "ammunition", "ration": "a ration",
                                                         "canteen": "your canteen"}[what] + ".")
            PP.like(game, a, 4, f"you gave {a.him} what you had when {a.he} was short")
    elif yes is False:
        owe = a.ai.setdefault("owe", {})
        owe[p.id] = max(-5, owe.get(p.id, 0) - 1)
        PP.like(game, a, -3, "you kept it for yourself")
        speak(game, a, "c_suit")


def lost_man(game, dead) -> None:
    """A man of a section is dead: what the rest make of the man who led them there (yours, when it is you:
    the other leaders answer to judgement.verdict).  Less, if they have just seen him share the danger."""
    sq = dead.squad
    p = game.player
    if not ENABLED or sq is None or p is None or not p.alive or dead is p or sq.side != p.side:
        return
    from . import staffwork
    if sq.leader is not p:
        ld = sq.leader
        if ld is not None and ld is not dead and tier(game, p) >= 2 and hears(game, ld, 14) and fit(ld) and \
                game.command.in_chain(game, sq):
            staffwork.casualty(game, p, dead, ld)      # (his sergeant, close enough to shout it)
        return
    st = state(game)
    staffwork.casualty(game, p, dead)
    if game.turn - st["clock"].get("lost", -9999) < 60:
        return
    st["clock"]["lost"] = game.turn
    for m in sq.members:
        if m is not p and m is not dead and m.active and cheb(m, dead) <= 20:
            warm(game, m, p, -0.5 if inspiration(game, m, p) > 0.3 else -2.0, "men died under you")


def green(game, b) -> bool:
    """New to all this: a replacement, or you in your first hour as a private."""
    return b.ai.get("new_to_section") is not None or (b.rank <= 1 and b.kills == 0 and game.turn < 3600)


def teach(game, a, b) -> None:
    """The old hand's tip does a new man a little real good, and the next new man is his to show."""
    b.morale = min(100.0, b.morale + 2)
    try:
        from .skills import use
        use(game, b, "stealth", 0.03)
        use(game, b, "observation", 0.03)
    except Exception:
        pass
    credit(game, a, b, 1, f"showed {b.him} the ropes")
    b.ai["shown"] = game.turn


def share(game, a, b, tool) -> bool:
    """A real ration or a real pull at a real canteen, from a to b."""
    from . import needs as N
    if tool == "cigarettes":
        it = a.find(lambda i: i.t.tool == "cigarettes" and i.uses > 0)
        if it is None:
            return False
        a.consume_use(it)                          # (one out of his packet: lit and handed over)
        b.morale = min(100.0, b.morale + 5)
        if game.is_dark:
            game.map.lights.append((b.x, b.y, 1, game.turn + 8))
        credit(game, a, b, 1, f"gave {b.him} a smoke")
        note(game, "smoke_share", a, b)
        return True
    it = N._spare(a, tool)
    if it is None:
        return False
    if tool == "ration":
        got = a.remove_item(it, 1)
        if b.add_item(got) is None:
            game.map.add_item(b.x, b.y, got)
    else:
        a.consume_use(it)
        N.of(b)["thirst"] *= 0.4
        b.stamina = min(100.0, b.stamina + 5)
    credit(game, a, b, 1, f"shared what {a.he} had")
    note(game, "food" if tool == "ration" else "water", a, b)
    b.morale = min(100.0, b.morale + 2)
    return True


def _ans_share(game, q, a, yes, how):
    p = game.player
    if a is None or not a.alive:
        return
    if yes and a.z == p.z and cheb(a, p) <= 6 and share(game, a, p, q["data"]["tool"]):
        _narrate(game, f"{q['name']} " + {"ration": f"digs a ration out of {a.his} pack for you.",
                                           "cigarettes": "lights one and hands it to you."}.get(
            q["data"]["tool"], f"passes you {a.his} canteen."))
        PP.like(game, a, 1.5, f"you took what {a.he} offered")
    elif yes is False:
        speak(game, a, "c_suit")
        PP.like(game, a, -0.5)
    # (it lapsed: he shrugs and puts it away - no harm done)


def _ans_stag(game, q, a, yes, how):
    p = game.player
    if a is None or not fit(a):
        return
    if yes:
        a.ai["chore"] = ("watch", game.turn + 1800)
        state(game)["stag"] = (a.id, game.turn + 1800, 0)
        credit(game, a, p, 2)
        note(game, "stag", a, p)
        with_you(game, a, "your watch", 600)
        _narrate(game, f"{q['name']} takes your watch. Get your head down while you can. (N)")
    elif yes is False:
        speak(game, a, "c_suit")


def _stag_over(game, st, p, stag) -> None:
    """His two hours are up.  A man who is still done in is let sleep, once; otherwise it is your turn."""
    st["stag"] = None
    a = who(game, stag[0])
    if a is None or not fit(a) or p.ai.get("sleeping") is None or a.z != p.z or cheb(a, p) > 8:
        return
    if stag[2] == 0 and p.ai.get("sleep_debt", 0) > 50 and esteem(game, a, p) > 15:
        st["stag"] = (a.id, game.turn + 1800, 1)
        a.ai["chore"] = ("watch", game.turn + 1800)
        credit(game, a, p, 2)
        note(game, "stag", a, p)
        return                                    # (he looks at you, and takes the next one as well)
    from . import sleep
    sleep.wake(game, p, "stag")
    if words(game, a, "c_wake", "wake", 1, gap=0):
        note(game, "word", a, p)


def _ans_ship_coffee(game, q, a, yes, how):
    p = game.player
    if not yes:
        if a is not None and a.alive:
            _narrate(game, f"{a.rank_short} {a.last_name} shrugs and drinks it {a.himself}.", "info")
        return
    p.fatigue = max(0.0, p.fatigue - 18.0)
    p.morale = min(100.0, p.morale + 5.0)
    p.body.temp = min(37.0, getattr(p.body, "temp", 37.0) + 0.6)
    if a is not None and a.alive:
        warm(game, a, p, 1.5, "shared coffee")
        _narrate(game, f"Hot coffee from {a.rank_short} {a.last_name}. Takes the chill out of the watch.", "good")


def _ans_ship_help(game, q, a, yes, how):
    p = game.player
    if not yes or a is None or not a.alive:
        return
    what = q.get("data", {}).get("what", "bandage")
    from .entities import Item
    if what == "bandage":
        if p.add_item(Item("bandage", 1)):
            _narrate(game, f"{a.rank_short} {a.last_name} presses a fresh battle dressing into your hand.", "good")
    elif what == "steady":
        p.suppression = max(0.0, p.suppression - 25.0)
        p.morale = min(100.0, p.morale + 6.0)
        _narrate(game, f"{a.rank_short} {a.last_name} grips your shoulder. 'Steady now - keep her fighting.'", "good")


ANSWER.update(share=_ans_share, stag=_ans_stag, spare=_ans_spare,
              ship_coffee=_ans_ship_coffee, ship_help=_ans_ship_help)


# ============================================================================ every two seconds (from social.tick)
def tick(game) -> None:
    """You, and what is waiting on you.  (The other men's share comes from the things that happen to them.)"""
    if not ENABLED:
        return
    p = game.player
    st = game.__dict__.get("comrades")
    if p is None or not p.alive or game.map is None:
        return
    t = game.turn
    if st is None:
        st = state(game)
    # ---- what is waiting on you
    if st["asks"]:
        auto = game.__dict__.get("autopilot")
        for q in list(st["asks"]):
            a = who(game, q["by"])
            if a is None or not a.alive or t > q["until"] or cheb(a, p) > 14:
                answer(game, q, None, "timeout")
            elif auto and t - q["born"] >= 4:
                answer(game, q, q["data"].get("auto", True), "auto")   # (your man, left to himself, nods)
    if p.state != "ok" or p.vehicle is not None or not p.body.conscious:
        return
    stag = st.get("stag")
    if stag is not None and t >= stag[1]:
        _stag_over(game, st, p, stag)
    sq = p.squad
    fight = in_contact(game, p)
    if fight:
        w = p.weapon
        if w is not None and w.t.kind == "gun":
            if _is_dry(p):
                dry(game, p)
            elif w.jammed or (w.loaded <= 0 and p.ammo_for(w) is not None):
                hands_full(game, p)
        if p.moved_turn >= t - 1 and p.stance != 2:
            moving(game, p)
        if sq is not None and t - st["clock"].get("paired", -9999) > 240 and t - sq.last_contact < 6:
            st["clock"]["paired"] = t
            pair_up(game, p)
    if t % 10 == 0:
        from . import staffwork
        staffwork.tick(game, p, fight)
