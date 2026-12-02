"""The speech director: who says what, how loud, and who keeps his mouth shut.

Every line a soldier speaks passes through here on its way to the bubble and the voice (Actor.say), and
the three places lines are chosen (data.phrases.phrase, Game.shout, social.line) ask it which one.  It
remembers, for the men within earshot of you and for the ground they stand on, what was said a moment
ago, and from that:

- a man draws his lines from a shuffled bag and doesn't repeat himself until it's empty; he avoids what
  was just said beside him; the line fits him (an old soldier, a replacement, the section comedian), what
  is shooting at him, who the enemy is, where it came from;
- a neighbourhood has only so much to say in a few seconds: the first man shouts "Contact!", the second
  adds what he sees, the rest get on with it; orders, and anything said by you or to you, always pass;
- how it is said follows from the man and the moment: a whisper on patrol at night, a bark for an order,
  a yell across a field, a scream; frightened new men stammer or go mute, veterans say little, a man who
  has shouted for hours is hoarse, a call nobody answered comes again louder and drawn out;
- one scream is striking and six are noise: screams near you are capped (Options: battle voices), and a
  wounded man's cries thin out and sink to a moan with time, shock and morphine;
- a call gets its answer ("Reloading!" - "Covering!"), an order its "Jawohl" or its grumble, a joke its
  groan, and a man with a letter or a bad boot comes back to it over the hours;
- much of a fight isn't words: panting, coughing in smoke, sobbing, the gasp at a near miss, the cheer
  when they run (data.lines.VOC, voiced by voice.vocalise).

Nothing here is simulation.  The director has its own dice (seeded from the game's seed and the turn), never
touches game.rng, and changes nothing but bubbles and sound: what the simulation's own draw decided - that
he spoke, what it did to his mates - stands whether or not the line is shown.  Its memory is small (the
men near you, the ground near you), rides in the save, and is simply rebuilt if it isn't there.
FOW_SPEECH=0 turns it off: the first tables, as before.
"""
from __future__ import annotations

import os
import random
import re

CURRENT = None                       # the game whose men are speaking (set by the game each turn)
ENABLED = os.environ.get("FOW_SPEECH", "1") != "0"
LAST = None                          # the key of the last line staged (for the measuring tools)

HEAR = 44                            # tiles: beyond this you hear nothing, and the director keeps no memory
CELL = 4                             # a neighbourhood is 16 tiles square (x >> CELL)
SELF_WINDOW = 300                    # a man doesn't say the same thing twice in five minutes if he can help it
ECHO_WINDOW = 10                     # nor what the man beside him said ten seconds ago
MAX_MEN = 400
MAX_CELLS = 160
HOARSE = 26                          # shouts in an hour before the voice goes

ORDERS = {"follow_me", "ambush_fire", "seen_fire", "fire_control", "smoke", "flank", "cover_me", "fire_mission",
          "senior_now", "praise", "rebuke", "ff_rebuke", "arrest", "murder", "pow_shot", "nco_fire", "nco_spread",
          "nco_up", "s_attack", "s_retreat", "resupplied", "feet", "after_fight", "runner", "lt_down", "capt_down",
          "suggest", "balk", "refuse", "ack_rank", "s_surrender", "s_grenade", "pow_taken", "steady",
          "lead_frontal", "lead_freeze", "lead_bolt", "lead_bunch", "o_halfhearted", "men_doubt", "men_trust"}
BARKS = {"follow_me", "ambush_fire", "seen_fire", "fire_control", "smoke", "flank", "cover_me", "fire_mission",
         "nco_fire", "nco_spread", "nco_up", "s_attack", "s_retreat", "rebuke", "ff_rebuke", "arrest", "after_fight",
         "lead_frontal", "lead_bolt", "lead_bunch"}
CRIES = {"hit_light", "hit_bad", "part", "legs", "gut", "chest", "eyes", "bleeding", "dying", "shock", "scream",
         "moan", "s_pain", "moan_weak"}
LONG_CRIES = {"bleeding", "hit_bad", "part", "legs", "scream", "moan", "shock", "dying", "moan_weak", "s_medic"}
CALLS = {"s_contact", "s_mg", "s_sniper", "s_tank", "s_reload", "s_medic", "under_fire", "near_miss", "pinned",
         "moving", "covering", "out_of_ammo", "last_mag", "jam", "got_him", "good_shot", "missed", "shelling",
         "panic", "buddy_down", "buddy_dead", "medic_coming", "comfort", "going_well", "going_badly", "cheer",
         "ack", "share_ammo", "ammo", "medic_comfort", "after_fight.reply", "curse", "pray_fear"}
SPOTS = {"s_contact", "s_mg", "s_sniper", "s_tank"}                  # one man reports it; the next adds to it
TACITURN = {"under_fire", "near_miss", "moving", "covering", "got_him", "missed", "going_well", "going_badly",
            "pinned", "good_shot", "curse", "shelling"}             # what an old soldier mostly doesn't bother to say
LOUD = {"shout", "scream", "panic", "pain", "urgent", "yell", "hoarse"}
AUTO = {"vet", "green", "nco", "joker", "pious", "grim", "nervous", "keen", "homesick", "mg", "mortar", "arty",
        "sniper", "tank", "night", "dir", "named", "tired"}
TEMPER_VAR = {"joker": "joker", "pious": "pious", "grim": "grim", "cynical": "grim", "nervous": "nervous",
              "keen": "keen", "homesick": "homesick"}
# a cry by its wound: (when it is bearable, when it isn't)
WOUND_VOC = {"hit_light": ("grunt", "groan"), "hit_bad": ("groan", "scream"), "part": ("groan", "scream"),
             "legs": ("groan", "shriek"), "gut": ("groan", "scream"), "chest": ("gasp", "groan"),
             "eyes": ("scream", "shriek"), "bleeding": ("groan", "groan"), "scream": ("scream", "shriek"),
             "moan": ("moan", "groan"), "s_pain": ("groan", "scream")}
# a man doesn't harp on one subject: seconds before he comes back to it (when you can hear him)
HARP = {"feet": 420, "pray": 300, "letter_good": 900, "letter_bad": 900, "photo": 900, "offer_smoke": 150,
        "resupplied": 150, "medic_coming": 45, "comfort": 40, "medic_comfort": 40, "nco_spread": 60, "nco_fire": 40,
        "nco_up": 40, "shelling": 20, "under_fire": 25, "s_tank": 60, "s_retreat": 30, "trade_offer": 120,
        "out_of_ammo": 75, "pinned": 45, "jam": 30, "last_mag": 60, "moving": 8, "covering": 8, "panic": 12,
        "got_him": 10, "s_grenade": 4, "steady": 15, "n_sleep": 300, "n_ask_food": 120, "n_ask_water": 120,
        "n_share": 120}
THREADS = ("th_letter", "th_boot", "th_song", "th_grudge", "th_charm")
# a word that only makes sense against one enemy: the line waits for him
_FOE = re.compile(r"(?i)(?<![^\W\d_])(krauts?|jerr(?:y|ies)|fritz\w*|frits\w*|nemts\w*|gans\w*|boches?|szwab\w*|"
                  r"niemc\w*|88|eighty-eight\w*|nebelwerfer|moaning minn\w*|vanyush\w*|tiger\w*|"
                  r"yanks?|yankees?|beihei|bei-gun|amerika\w*|shermans?|"
                  r"iwans?|ivans?|russ\w*|ryss\w*|rus[iș]i\w*|orosz\w*|stalinorgel\w*|ratsch-bumm|katyush\w*|soren\w*|"
                  r"t-34\w*|bolsze\w*|"
                  r"tomm(?:y|ies)|inglesi|eihei|ei-gun|"
                  r"japs?|guǐzi|nambu|woodpecker\w*|samura\w*|yaponts\w*|"
                  r"eyeties?|ital\w+|makaronn\w*|"
                  r"franzos\w*|franzm\w*|poilus?|frances\w*|"
                  r"belofinn\w*|finn\w*|pol(?:e|en|acken))(?![^\W\d_])")
_AMI = re.compile(r"\bAmis?\b")
_FOE_OF = (("kraut", "germany"), ("jerr", "germany"), ("fritz", "germany"), ("frits", "germany"),
           ("nemts", "germany"), ("gans", "germany"), ("boche", "germany"), ("szwab", "germany"), ("niemc", "germany"),
           ("88", "germany"), ("eighty", "germany"), ("nebelw", "germany"), ("moaning", "germany"),
           ("vanyush", "germany"), ("tiger", "germany"),
           ("yank", "usa"), ("beihei", "usa"), ("bei-gun", "usa"), ("amerika", "usa"), ("sherman", "usa"),
           ("iwan", "ussr"), ("ivan", "ussr"), ("russ", "ussr"), ("ryss", "ussr"), ("rusi", "ussr"), ("ruși", "ussr"),
           ("orosz", "ussr"), ("stalinorgel", "ussr"), ("ratsch", "ussr"), ("katyush", "ussr"), ("soren", "ussr"),
           ("t-34", "ussr"), ("bolsze", "ussr"),
           ("tomm", "uk"), ("inglesi", "uk"), ("eihei", "uk"), ("ei-gun", "uk"),
           ("jap", "japan"), ("guǐzi", "japan"), ("nambu", "japan"), ("woodpecker", "japan"), ("samura", "japan"),
           ("yaponts", "japan"),
           ("eyetie", "italy"), ("ital", "italy"), ("makaronn", "italy"),
           ("franzos", "france"), ("franzm", "france"), ("poilu", "france"), ("frances", "france"),
           ("belofinn", "finland"), ("finn", "finland"), ("pol", "poland"))
_FIELD = re.compile(r"\{(\w+)\}")
_VOWELS = "aeiouyäöüáéíóúâêîôûàèìòùãõåæøāēīōūąęóőűăîâ"

_INDEX: dict = {}                    # line -> key, for lines that arrive already chosen
_POOL: dict = {}                     # (nation, key) -> (lines, fields, foes)
_VARS: dict = {}                     # (nation, base) -> the contexts this army has lines for


# ====================================================================================== the tables
def _index():
    """Every fixed line the game knows, back to the key it belongs to."""
    if _INDEX:
        return _INDEX
    from .data import ranks as R
    from .data.banter import BANTER
    from .data.chatter import C, UNIVERSAL
    from .data.lines import PAIRS, WORDLESS, X
    from .data.nations import NATIONS
    from .data.phrases import P
    idx = _INDEX
    for text in WORDLESS:
        idx[text] = "voc"
    for key, lst in UNIVERSAL.items():
        for x in lst:
            idx.setdefault(x, key)
    for d in NATIONS.values():
        for key, lst in d["shouts"].items():
            for x in lst:
                idx.setdefault(x, "s_" + key)
    for table in (C, P):
        for key, by in table.items():
            if key.startswith("x:"):
                continue
            for lst in by.values():
                for x in lst:
                    idx.setdefault(x, key)
    for table in X.values():
        for key, lst in table.items():
            for x in lst:
                idx.setdefault(x, key)
    for pairs in list(BANTER.values()) + list(PAIRS.values()):
        for a, b in pairs:
            idx.setdefault(a, "banter")
            idx.setdefault(b, "banter.reply")
    for n in NATIONS:
        for x in R.ACK.get(n, []):
            idx.setdefault(x, "ack_rank")
        for x in R.REFUSE.get(n, []):
            idx.setdefault(x, "refuse")
    return idx


def _legacy(nation, base):
    """The first tables' lines for a key, in this army's language."""
    from .data.chatter import C, UNIVERSAL
    from .data.nations import NATIONS
    from .data.phrases import P, lang
    if base.startswith("s_"):
        return list(NATIONS[nation]["shouts"].get(base[2:], ()))
    lg = lang(nation)
    out = list(C.get(base, {}).get(lg) or UNIVERSAL.get(base) or ())
    t = P.get(base)
    if t:
        more = t.get(lg)
        if more is None and not C.get("x:" + base, {}).get(lg):
            more = t.get("en")              # (English only where his own language has nothing at all for it)
        out += [x for x in (more or ()) if x not in out]
    return out


def pool(nation, key):
    """(lines, the fields each needs, the enemy each needs) for a key - 'under_fire' or 'under_fire.mg'."""
    hit = _POOL.get((nation, key))
    if hit is not None:
        return hit
    from .data.lines import X
    from .data.phrases import lang
    lines = [] if "." in key else _legacy(nation, key)
    lg = lang(nation)
    for who in ((lg, nation) if lg == "en" else (lg,)):
        for x in X.get(who, {}).get(key, ()):
            if x not in lines:
                lines.append(x)
    foes = []
    own = {"germany": ("tiger", "88", "nebelw"), "usa": ("sherman",), "ussr": ("t-34", "katyush", "stalinorgel"),
           "japan": ("nambu", "samura")}.get(nation, ())
    for x in lines:
        m = None if ".vs_" in key else _FOE.search(x)
        foe = "usa" if lg == "de" and m is None and ".vs_" not in key and _AMI.search(x) else None
        if m:
            w = m.group(1).lower()
            foe = next((n for stem, n in _FOE_OF if w.startswith(stem)), None)
            if foe == nation or any(w.startswith(s) for s in own):
                foe = None                      # (his own army's kit and his own name for himself)
        foes.append(foe)
    hit = _POOL[(nation, key)] = (tuple(lines), tuple(tuple(_FIELD.findall(x)) for x in lines), tuple(foes))
    return hit


def variants(nation, base):
    v = _VARS.get((nation, base))
    if v is None:
        from .data.lines import X
        from .data.phrases import lang
        lg = lang(nation)
        seen = []
        for who in ((lg, nation) if lg == "en" else (lg,)):
            for key in X.get(who, {}):
                if key.startswith(base + ".") and key[len(base) + 1:] not in seen:
                    seen.append(key[len(base) + 1:])
        v = _VARS[(nation, base)] = tuple(seen)
    return v


# ====================================================================================== memory
class Man:
    """What the director remembers of one man: a few lines, a few bags, how hoarse he is."""
    __slots__ = ("t", "said", "bags", "loud", "loud_t", "cries", "cry_t", "call", "sup", "voc", "thread", "flags",
                 "next")

    def __init__(self, t):
        self.t = t
        self.said = []               # (text, turn, key), the last eight
        self.bags = {}               # pool key -> the indices he hasn't used yet
        self.loud = 0.0
        self.loud_t = t
        self.cries = 0
        self.cry_t = -9999
        self.call = None             # (key, turn, times)
        self.sup = 0.0
        self.voc = 0
        self.thread = None           # [key, stage, not before]
        self.flags = 0
        self.next = 0


class Director:
    def __init__(self, seed=0):
        self.seed = int(seed or 0)
        self.rng = random.Random(self.seed)
        self.rt = -1
        self.men: dict = {}
        self.cells: dict = {}        # (cx, cy) -> [window turn, lines, loud, last scream, [(text, turn, key, id)]]
        self.army: dict = {}         # (nation, pool key) -> bag, for men too far away to be remembered
        self.queue: list = []        # (due, actor id, key, variant, tone, fmt): answers on their way
        self.squads: dict = {}       # squad id -> [in a fight since, quiet since, next idle remark, next fight remark, acked]
        self.screams: list = []      # turns of the screams near you
        self.shouts: list = []       # and of everything loud
        self.fresh = None            # (text, key) just chosen by pick(): say() needn't look it up
        self.answering = False       # a queued answer is being spoken
        self.foe: dict = {}          # side -> (turn, the nation it is fighting)
        self.pows: list = []         # ids of prisoners already told to keep their hands up
        self.her = None              # (text, turn) of a line just chosen that is about a woman
        self.stats = {"dropped": 0, "screams_capped": 0, "echoes": 0}

    # (older saves, and anything this version adds later)
    def __setstate__(self, state):
        self.__init__(state.get("seed", 0))
        self.__dict__.update(state)

    def dice(self, turn):
        """His own dice: seeded from the game's seed and the turn, so a loaded game speaks as it would have."""
        if turn != self.rt:
            self.rt = turn
            self.rng.seed(self.seed * 1000003 + turn)
        return self.rng

    def man(self, a, turn):
        m = self.men.get(a.id)
        if m is None:
            if len(self.men) >= MAX_MEN:
                old = sorted(self.men, key=lambda k: self.men[k].t)[:MAX_MEN // 4]
                for k in old:
                    del self.men[k]
            m = self.men[a.id] = Man(turn)
        m.t = turn
        return m

    def cell(self, x, y, turn):
        key = (int(x) >> CELL, int(y) >> CELL)
        c = self.cells.get(key)
        if c is None:
            if len(self.cells) >= MAX_CELLS:
                for k in sorted(self.cells, key=lambda k: self.cells[k][0])[:MAX_CELLS // 2]:
                    del self.cells[k]
            c = self.cells[key] = [turn, 0, 0, -99, []]
        return c


def of(game):
    """This game's director (made on first use; an old save gets a new one)."""
    global CURRENT
    d = game.__dict__.get("_speechdir")
    if d is None:
        d = game.__dict__["_speechdir"] = Director(getattr(game, "seed", 0))
    CURRENT = game
    return d


def attend(game):
    """The game says: these are my men talking now."""
    global CURRENT
    CURRENT = game


def battle_voices(game) -> str:
    """Options: the screams and the wordless sounds - full, fewer, off."""
    v = (game.__dict__.get("_prefs") or {}).get("battle_voices", "full")
    return v if v in ("full", "fewer", "off") else "full"


def _dist(game, a):
    p = game.player
    if p is None:
        return 9999
    px, py = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
    return max(abs(a.x - px), abs(a.y - py))


# ====================================================================================== what fits him
# The director only looks.  people.life(), opinion() and buddy() each write what they work out onto the
# man the first time they're asked - and what they work out depends on when (his rank, the section's
# living, your standing).  Asked early by the director, the simulation would later read a different man.
_LIVES: dict = {}


def _life(a) -> dict:
    """Who he is (people.life), read without leaving it on him."""
    lf = a.__dict__.get("life")
    if lf is not None:
        return lf
    lf = _LIVES.get((a.id, a.name))
    if lf is None:
        from .people import life
        lf = life(a)
        del a.life
        if len(_LIVES) > 600:
            _LIVES.clear()
        _LIVES[(a.id, a.name)] = lf
    return lf


def _opinion(game, a) -> float:
    """What he thinks of you (people.opinion), without fixing it on him."""
    op = a.ai.get("op")
    if op is not None:
        return op
    from .people import opinion
    had = a.__dict__.get("life")
    try:
        op = opinion(game, a)
    finally:
        a.ai.pop("op", None)
        if had is None:
            a.__dict__.pop("life", None)
    return op


def _call_name(a) -> str:
    return _life(a)["nick"] or a.last_name


def _temper(a):
    try:
        return _life(a)["temper"]
    except Exception:
        return ""


def _foe(d, game, a):
    """The nation he is fighting (the commonest on the other side; looked at again every five minutes)."""
    hit = d.foe.get(a.side)
    if hit is not None and game.turn - hit[0] < 300:
        return hit[1]
    count = {}
    for o in game.actors[:400]:
        if o.side != a.side:
            count[o.nation] = count.get(o.nation, 0) + 1
    foe = max(count, key=lambda k: count[k]) if count else None
    d.foe[a.side] = (game.turn, foe)
    return foe


def _source(game, a):
    """Where the fire is coming from, and what is firing: (dx, dy, kind) or None."""
    t = game.turn
    f = a.ai.get("fired_on")
    if f is not None and t - f[2] <= 12:
        kind = None
        try:
            o = game.soldier_at.get((f[0], f[1]))
            w = getattr(o, "weapon", None)
            if w is not None and w.t.kind == "gun":
                cat = w.t.cat or ""
                kind = "mg" if "mg" in cat else "sniper" if cat == "sniper" or getattr(o, "role", "") == "sniper" else None
            elif o is None and game.vehicle_at.get((f[0], f[1])) is not None:
                kind = "tank"
        except Exception:
            kind = None
        return f[0] - a.x, f[1] - a.y, kind
    vis = a.visible
    if vis and a.vis_turn >= t - 3:
        e = vis[0]
        return e.x - a.x, e.y - a.y, "tank" if getattr(e, "vt", None) is not None else None
    return None


def _octant(dx, dy):
    """N, NE, E, SE, S, SW, W, NW (the map's y runs south)."""
    import math
    return int(round(math.atan2(dx, -dy) / (math.pi / 4))) % 8


def fits(d, game, a, var) -> bool:
    """Does this context apply to him now?"""
    if var in ("vet", "nco"):
        sq = a.squad
        lead = sq is not None and sq.leader is a
        if var == "nco":
            return lead or a.rank >= 4
        return "veteran" in a.traits or a.rank >= 3 or a.kills >= 4 or lead
    if var == "green":
        return "green" in a.traits or (a.rank <= 1 and a.kills == 0 and a.skill < 4.5 and "veteran" not in a.traits)
    if var in ("joker", "pious", "grim", "nervous", "keen", "homesick"):
        return TEMPER_VAR.get(_temper(a)) == var
    if var in ("mg", "sniper", "tank"):
        s = _source(game, a)
        return s is not None and s[2] == var
    if var in ("arty", "mortar"):
        return game.turn - a.ai.get("near_shell", -99) <= 4
    if var == "night":
        return bool(game.is_dark)
    if var == "tired":
        return a.stamina < 25 or a.fatigue > 70 or a.ai.get("sleep_debt", 0) > 70
    if var.startswith("vs_"):
        return _foe(d, game, a) == var[3:]
    if var == "dir":
        return _source(game, a) is not None
    if var == "named":
        return _tank_name(a) is not None
    return False


def _tank_name(a):
    for e in a.visible[:6]:
        vt = getattr(e, "vt", None)
        if vt is not None and not getattr(vt, "static", False):
            name = vt.name.split(" (")[0]
            return name if len(name) <= 16 else None
    return None


def field(d, game, a, name, fmt):
    """What goes in a blank, or None if he has nothing to put there."""
    v = fmt.get(name)
    if v is not None:
        return v
    from .data.phrases import lang
    lg = lang(a.nation)
    if name == "dir":
        s = _source(game, a)
        if s is None or (s[0] == 0 and s[1] == 0):
            return None
        from .data.lines import DIRS
        return DIRS.get(lg, DIRS["en"])[_octant(s[0], s[1])]
    if name == "tank":
        return _tank_name(a)
    if name == "part":
        from .data.chatter import PART
        return PART.get(lg, PART["en"]).get(fmt.get("where", "torso"), "leg")
    if name == "name":
        bid = a.ai.get("buddy")                             # (his mate, if the section has been paired off)
        b = next((o for o in a.squad.members if o.id == bid), None) if bid is not None and a.squad else None
        return _call_name(b) if b is not None and b.alive else None
    if name == "town":
        return _life(a)["town"] or None
    if name == "sweet":
        # (whoever is waiting: his girl, her man - the lines are written both ways, and Actor.say takes hers)
        return _life(a)["partner"] or None
    if name == "nick":
        st = game.__dict__.get("renown")                    # (renown.title, without starting the record)
        return st["nick"] if st and st.get("nick") and st.get("score", 0) >= 14 else None
    return None


# ====================================================================================== choosing a line
def _of_her(nation, text):
    """The line as it is said of a woman, where the tables have it both ways (data/women.py)."""
    from .data.phrases import lang
    from .data.women import of_her
    return of_her(lang(nation), text)


def choose(d, game, a, base, var=None, fmt=None, fallback=None, near=None):
    """A line of `base` for this man now: (text, key) - or (fallback, base) if there is nothing better.

    var: a context the caller insists on ('second', 'again', 'charge'); otherwise one that fits him is taken
    six times in ten.  The draw is from his own bag (the army's, if he is too far off to be remembered).
    fmt['her']: the line is about one person, and she is a woman ('After her!')."""
    text, key = _choose(d, game, a, base, var, fmt, fallback, near)
    # (what was just said of a woman, for the English of it: translate.line)
    d.her = (text, game.turn) if text and fmt and fmt.get("her") else None
    return text, key


def _choose(d, game, a, base, var=None, fmt=None, fallback=None, near=None):
    t = game.turn
    rng = d.dice(t)
    nation = a.nation
    fmt = fmt if fmt is not None else {}
    key = base
    if var is not None and pool(nation, base + "." + var)[0]:
        key = base + "." + var
    elif var is None:
        vs = variants(nation, base)
        if vs and rng.random() < 0.6:
            cands = [v for v in vs if (v in AUTO or v.startswith("vs_")) and fits(d, game, a, v)]
            if cands:
                key = base + "." + rng.choice(cands)
    lines, fields, foes = pool(nation, key)
    if not lines and key != base:
        key = base
        lines, fields, foes = pool(nation, key)
    if not lines:
        return fallback, base
    if near is None:
        near = _dist(game, a) <= HEAR
    if near:
        m = d.man(a, t)
        bags = m.bags
        if key not in bags and len(bags) >= 10:
            del bags[next(iter(bags))]
        recent = {s[0] for s in m.said if t - s[1] <= SELF_WINDOW}
        recent.update(s[0] for s in d.cell(a.x, a.y, t)[4] if t - s[1] <= ECHO_WINDOW)
    else:
        bags = d.army
        key_b = (nation, key)
        recent = ()
    bk = key if near else key_b
    bag = bags.get(bk)
    foe = None
    spare = None
    for _try in range(min(8, len(lines) + 1)):
        if not bag:
            bag = bags[bk] = list(range(len(lines)))
            rng.shuffle(bag)
            if recent:                                      # (what he has just said goes to the bottom of the bag)
                bag.sort(key=lambda j: lines[j] not in recent)
        i = bag.pop()
        need = foes[i]
        if need is not None:
            foe = foe or _foe(d, game, a)
            if need != foe:
                continue
        text = _of_her(nation, lines[i]) if fmt.get("her") else lines[i]
        if fields[i]:
            vals = {}
            for f in fields[i]:
                v = field(d, game, a, f, fmt)
                if v is None:
                    vals = None
                    break
                vals[f] = v
            if vals is None:
                continue
            try:
                text = text.format(**vals)
            except (KeyError, IndexError, ValueError):
                continue
        if text in recent:
            spare = spare or text
            bag.insert(0, i)
            continue
        return text, key
    if spare is not None:
        return spare, key
    return fallback, base


def pick(game, a, base, legacy=None, var=None, fmt=None):
    """For the three places that choose lines: the director's choice, or the first tables' own draw."""
    if not ENABLED:
        return legacy
    d = of(game)
    try:
        text, key = choose(d, game, a, base, var, fmt, legacy)
    except Exception:
        if os.environ.get("FOW_DEBUG"):
            raise
        return legacy
    if text:
        d.fresh = (text, key)
    return text


class _Anyone:
    """A speaker phrase() doesn't know: any man of that army, somewhere out of earshot."""
    __slots__ = ("nation", "side", "id", "x", "y")

    def __init__(self, nation):
        from .data.nations import NATIONS
        self.nation = nation
        self.side = NATIONS[nation]["side"]
        self.id = -1
        self.x = self.y = 0


def pick_for_army(nation, base, legacy, her=False):
    """phrase(rng, nation, key) has no man to ask about: the army's own bag, and no context.
    her: the line is about one person, and she is a woman."""
    text = _pick_for_army(nation, base, legacy)
    if her and text:
        text = _of_her(nation, text)
        d = CURRENT.__dict__.get("_speechdir") if CURRENT is not None else None
        if d is not None and CURRENT is not None:
            d.her = (text, CURRENT.turn)
            if d.fresh is not None:
                d.fresh = (text, d.fresh[1])
    return text


def _pick_for_army(nation, base, legacy):
    game = CURRENT
    if not ENABLED or game is None:
        return legacy
    try:
        d = of(game)
        lines, fields, foes = pool(nation, base)
        if len(lines) < 2:
            return legacy
        rng = d.dice(game.turn)
        bk = (nation, base)
        text = legacy
        for _try in range(4):
            bag = d.army.get(bk)
            if not bag:
                bag = d.army[bk] = list(range(len(lines)))
                rng.shuffle(bag)
            i = bag.pop()
            if fields[i]:
                continue
            if foes[i] is not None and foes[i] != _foe(d, game, _Anyone(nation)):
                continue
            text = lines[i]
            break
        d.fresh = (text, base)
        return text
    except Exception:
        if os.environ.get("FOW_DEBUG"):
            raise
        return legacy


# ====================================================================================== how it is written
def elongate(s, n=3):
    """A drawn-out shout, by rule: the first and the last vowel of the longest word held ('Meeediiic!')."""
    words = re.findall(r"[^\W\d_]+", s)
    if not words:
        return s
    w = max(words, key=len) if len(words) <= 2 else next((x for x in words if len(x) >= 4), words[0])
    idx = [i for i, c in enumerate(w) if c.lower() in _VOWELS]
    if not idx:
        return s
    first, last = idx[0], idx[-1]
    out = []
    for i, c in enumerate(w):
        out.append(c * (n if i == first else max(2, n - (0 if last != first else n)) if i == last and last != first
                        else 1))
    return s.replace(w, "".join(out), 1)


def stammer(s):
    """Fear in the mouth: 'C-c-contact!', 'I- I- I'm hit!'"""
    m = re.match(r"(\W*)([^\W\d_]+)(.*)", s, re.S)
    if not m:
        return s
    pre, w, rest = m.groups()
    if w[0].lower() in _VOWELS or len(w) <= 2:
        return f"{pre}{w}- {w}- {w}{rest}"
    k = 1
    while k < len(w) and w[k].lower() not in _VOWELS and k < 2:
        k += 1
    return f"{pre}{w[:k]}-{w[:k].lower()}-{w.lower() if w[0].islower() else w[0].lower() + w[1:]}{rest}"


def broken(s):
    """A sentence that starts twice."""
    m = re.match(r"(\W*)([^\W\d_]+(?:'[^\W\d_]+)?)(\s.*)", s, re.S)
    if not m or len(s) < 12:
        return stammer(s)
    pre, w, rest = m.groups()
    return f"{pre}{w} - {w.lower()}{rest}"


def trail(s):
    return s.rstrip(" .!") + "..."


def hush(s):
    """Said under the breath: no exclamation."""
    return s.replace("!", ".") if len(s) > 3 else s


def cut_off(prev):
    """What he was saying when it hit him."""
    words = prev.rstrip(" .!?").split()
    if not words:
        return ""
    keep = " ".join(words[:max(1, len(words) // 2)])
    if len(words) == 1 and len(keep) > 3:
        keep = keep[:max(2, len(keep) // 2)]
    return keep.rstrip(",;:-") + "-"


def _each(fn):
    """Apply to both halves of 'native / English'."""
    return lambda s: " / ".join(fn(part) for part in s.split(" / "))


# ====================================================================================== staging one line
def stage(game, a, text, turn, duration, voice, tone):
    """A line on its way to the bubble: None if it isn't said aloud after all, else
    (text, duration, voice, tone, vocalisation, how to write it)."""
    if not ENABLED or turn != game.turn:
        return text, duration, voice, tone, None, None
    try:
        return _stage(of(game), game, a, text, turn, duration, voice, tone)
    except Exception:
        if os.environ.get("FOW_DEBUG"):
            raise
        return text, duration, voice, tone, None, None


def _hers(a, text):
    """The line as she says it, if she is one and her language shows it (women.spoken)."""
    if not a.female or not text:
        return text
    from .women import spoken
    return spoken(a, text)


def _plain(a, text):
    """The line as the tables have it: his, of him."""
    from .data.phrases import lang
    from .women import plain
    return plain(lang(a.nation), text)


def _stage(d, game, a, text, turn, duration, voice, tone):
    global LAST
    fresh = d.fresh
    d.fresh = None
    if fresh is not None and fresh[0] == text:
        key = fresh[1]
    else:
        key = _index().get(text)
    her = d.__dict__.get("her")
    her = her is not None and her[1] == turn and (her[0] == text or _plain(a, her[0]) == _plain(a, text))
    if key is None and (a.female or her):       # (a woman's form of a line, or a line said of one: the same line)
        was = _plain(a, text)
        key = fresh[1] if fresh is not None and _plain(a, fresh[0]) == was else _index().get(was)
    LAST = key
    voc = None
    from .data.lines import WORDLESS
    if key == "voc" or text in WORDLESS:
        voc = WORDLESS.get(text)
    dist = _dist(game, a)
    if dist > HEAR:
        return text, duration, voice, tone, voc, None      # nobody you could hear: nothing to arrange
    base = key.split(".")[0] if key else None
    you = a.is_player
    rng = d.dice(turn)
    m = d.man(a, turn)
    c = d.cell(a.x, a.y, turn)
    mode = battle_voices(game)
    sq = a.squad
    fight = sq is not None and turn - sq.last_contact < 12
    cry = base in CRIES or voc in ("scream", "shriek", "groan", "moan", "whimper")
    order = base in ORDERS or base is None and not voc or (base or "").startswith(("o_", "t_", "banter"))
    deco = None

    # ---- a wounded man's cries thin out: time, shock and morphine quiet him
    if cry and not you:
        if turn - m.cry_t > 900:
            m.cries = 0
        m.cries += 1
        m.cry_t = turn
        b = a.body
        n = m.cries
        if base in LONG_CRIES or voc:
            keep = 1.0 if n <= 2 else max(0.12, 1.0 / (1.0 + 0.45 * (n - 2)))
            if b.morphine > 20:
                keep *= 0.5
            if rng.random() > keep:
                d.stats["dropped"] += 1
                return None
            # what comes out of a hurt man is mostly not words: by the wound, and how bad
            kind = WOUND_VOC.get(base)
            if kind and not voc and rng.random() < (0.25 if n == 1 else 0.5) and battle_voices(game) != "off":
                pain = b.effective_pain()
                kind = kind[1] if pain > 80 or b.bleed_rate() > 2.0 else kind[0]
                text, voc, key = _voc_text(d, m, kind), kind, "voc"
                tone = "scream" if kind in ("scream", "shriek") else "pain" if kind == "groan" else "mutter"
            faint = b.blood < 3500 or b.morphine > 20 or n > 7
            if faint and base not in ("dying", "shock"):
                got = choose(d, game, a, "moan_weak", near=True) if rng.random() < 0.6 else (None, None)
                if got[0]:
                    text, key, voc = _hers(a, got[0]), got[1], None
                else:
                    voc = "moan" if rng.random() < 0.7 else "whimper"
                    text, key = _voc_text(d, m, voc), "voc"
                tone = "mutter"
            elif n > 4 and tone == "scream":
                tone = "pain"

    # ---- words from outside the tables (an order made up on the spot) aren't said again in the same breath
    if base is None and not you and not voc and any(s[0] == text and turn - s[1] < 45 for s in m.said):
        d.stats["dropped"] += 1
        return None
    # ---- nor does he harp on it
    if not you and base in HARP:
        gap = HARP[base]
        if any(s[2] == base and turn - s[1] < gap for s in m.said):
            d.stats["dropped"] += 1
            return None

    # ---- the same thing twice: a man doesn't repeat himself, or the man beside him
    if base is not None and not voc and not order and "{" not in text:
        mine = any(s[0] == text and turn - s[1] <= SELF_WINDOW for s in m.said)
        echo = any(s[0] == text and turn - s[1] <= ECHO_WINDOW and s[3] != a.id for s in c[4])
        if mine or echo:
            got = choose(d, game, a, base, near=True, fmt={"her": True} if her else None)
            if got[0] and _hers(a, got[0]) != text:
                text, key = _hers(a, got[0]), got[1]
            elif echo and not you and not cry:
                d.stats["echoes"] += 1
                return None
    # ---- one man reports it; the next adds what he sees, the rest get on with it
    if base in SPOTS and not you:
        called = [s for s in c[4] if s[2] in SPOTS and turn - s[1] <= 8 and s[3] != a.id]
        if called:
            got = choose(d, game, a, "s_contact", "second", near=True) if len(called) == 1 else (None, None)
            if not got[0] or got[1] == "s_contact":
                d.stats["echoes"] += 1
                return None
            text, key = got

    # ---- a call nobody answered comes again, louder
    again = 0
    if base in ("s_medic", "s_contact", "out_of_ammo", "s_reload", "pinned") and not voc:
        if m.call is not None and m.call[0] == base and turn - m.call[1] <= 90:
            again = m.call[2]
        m.call = (base, turn, again + 1)
        if again and base == "s_medic":
            # nobody came.  Twice more with everything he has; after that he hasn't the breath for it
            if again >= 3 and not you:
                if rng.random() > 1.0 / (1.0 + 0.6 * (again - 2)):
                    d.stats["dropped"] += 1
                    return None
                got = choose(d, game, a, "moan_weak", near=True) if again >= 5 else (None, None)
                if got[0]:
                    text, key = got
                tone = "mutter" if again >= 5 else "pain"
                again = 0
            else:
                got = choose(d, game, a, "s_medic", "again", near=True)
                if got[0]:
                    text, key = got

    # ---- how loud: from the man and the moment
    tone0 = tone or ("shout" if text.rstrip().endswith("!") else "talk")
    tone = tone0
    stealth = (not fight and sq is not None and turn - sq.last_contact > 60 and not you and
               (game.is_dark or getattr(sq.order, "kind", "") == "ambush") and base in CALLS | {"s_contact", "banter", "ack"})
    if base == "s_attack" and sq is not None and sq.state in ("assault", "banzai") and not you:
        got = choose(d, game, a, "s_attack", "charge", near=True)
        if got[0] and got[1] != "s_attack":
            text, key = got
        tone = "scream"
        deco = _each(lambda s: elongate(s, 3)) if len(text) <= 14 else None
    elif tone0 in ("talk", "shout") and not cry:
        if stealth:
            tone = "whisper"
            if base == "s_contact":
                got = choose(d, game, a, "s_contact", "whisper", near=True)
                if got[0] and got[1] != "s_contact":
                    text, key = got
            deco = _each(hush)
        elif base in ("curse", "pray_fear", "men_doubt", "men_trust"):
            tone = "mutter"                                 # (not for the section leader's ears)
        elif base == "panic" or (a.suppression > 60 and a.morale < 35 and (tone0 == "shout" or base in CALLS)):
            tone = "panic"
        elif tone0 == "shout" and (base in BARKS or (base or "").startswith(("o_", "t_"))):
            tone = "urgent"                                 # (an order is barked, not yelled)
        elif tone0 == "shout" and fight and sq is not None and sq.leader is not None and sq.leader is not a and \
                max(abs(sq.leader.x - a.x), abs(sq.leader.y - a.y)) > 14:
            tone = "yell"                                   # (across the field to the rest of them)
        elif tone0 == "talk" and (a.stamina < 20 or a.ai.get("sleep_debt", 0) > 80):
            tone = "weary"
    if again and tone in ("shout", "urgent", "yell", "panic"):
        tone = "scream" if again >= 2 or base == "s_medic" else "yell"
        if len(text) <= 30:
            n = min(4, 2 + again)
            deco = _each((lambda s: elongate(s, n).upper()) if again >= 2 and len(text) <= 12
                         else (lambda s: elongate(s, n)))
    # ---- fear in the mouth; and those who keep it shut
    if not you and not order and not cry and base is not None:
        green = fits(d, game, a, "green")
        scared = a.morale < 35 and a.suppression > 40
        if base in TACITURN and not green and fits(d, game, a, "vet") and rng.random() < 0.4:
            d.stats["dropped"] += 1
            return None                                     # an old soldier saves his breath
        if green and scared:
            r = rng.random()
            if r < 0.3:
                d.stats["dropped"] += 1
                return None                                 # struck dumb
            if r < 0.75 and deco is None and not voc:
                deco = _each(stammer if r < 0.55 else broken)
        elif scared and deco is None and not voc and rng.random() < 0.25:
            deco = _each(broken)
    if tone == "weary" and deco is None and not voc and text.endswith("."):
        deco = _each(trail)
    # ---- a hit cuts him off in the middle of a word
    if cry and m.said and not voc or cry and m.said and voc in ("scream", "groan"):
        prev = m.said[-1]
        if turn - prev[1] <= 1 and prev[2] not in CRIES and prev[2] != "voc" and prev[0] != text \
                and any(ch.isalpha() for ch in prev[0]):
            head = cut_off(prev[0].split(" / ")[0])
            if head and deco is None:
                deco = lambda s, head=head: f"{head} {s}"

    # ---- hoarse after hours of it
    if turn - m.loud_t > 120:
        m.loud = max(0.0, m.loud - (turn - m.loud_t) / 120.0)
        m.loud_t = turn
    if tone in LOUD:
        m.loud += 2.0 if tone == "scream" else 1.0
        if m.loud > HOARSE and tone in ("shout", "yell", "urgent"):
            tone = "hoarse"

    # ---- the neighbourhood has only so much to say; and one scream is enough
    if turn - c[0] >= 4:
        c[0], c[1], c[2] = turn, 0, 0
    loud = tone in LOUD
    scream = tone in ("scream", "pain") or voc in ("scream", "shriek")
    if not you and not order:
        if c[1] >= (3 if fight else 2) and not (cry and m.cries == 1):
            d.stats["dropped"] += 1
            return None
        if loud and c[2] >= 2 and not (cry and m.cries == 1):
            d.stats["dropped"] += 1
            return None
    if scream and not you:
        d.screams = [x for x in d.screams if turn - x <= 6]
        cap, span = {"full": (2, 3), "fewer": (1, 6), "off": (0, 6)}[mode]
        live = sum(1 for x in d.screams if turn - x <= span)
        if mode == "off" or live >= cap or turn - c[3] < 2:
            d.stats["screams_capped"] += 1
            if voc:
                return None                                 # (a wordless scream too many: not heard)
            tone = "shout" if order or (cry and m.cries == 1) else "pain" if mode != "off" else "shout"
            if live >= cap + 1 and not order:
                return None
            scream = False
        else:
            d.screams.append(turn)
            c[3] = turn
    if voc and mode == "off" and not you:
        return None
    if loud and not you and not order and dist <= 25:
        d.shouts = [x for x in d.shouts if turn - x <= 2]
        room = 5 if mode == "full" else 3
        # (a man's first cry when he is hit gets through a crowded moment - up to a point)
        if len(d.shouts) >= (room if not (cry and m.cries == 1) else room + 3):
            d.stats["dropped"] += 1
            return None
        d.shouts.append(turn)

    # ---- a wordless sound is never written the same twice running
    if voc:
        if m.said and m.said[-1][0] == text:
            text = _voc_text(d, m, voc, avoid=text)
        m.voc += 1
        voice = ""
    elif a.female:
        text = _hers(a, text)                               # (a line chosen again here is still hers to say)

    c[1] += 1
    c[2] += 1 if loud else 0
    rec = c[4]
    rec.append((text, turn, base or "", a.id))
    if len(rec) > 8:
        del rec[0]
    m.said.append((text, turn, base or ""))
    if len(m.said) > 8:
        del m.said[0]
    LAST = key
    _respond(d, game, a, base, key, turn, rng, dist)
    d.her = (text, turn) if her else None                   # (for the English of it: translate.line is next)
    return text, duration, voice, tone, voc, deco


def _voc_text(d, m, kind, avoid=None):
    from .data.lines import VOC
    lst = VOC.get(kind) or VOC["groan"]
    i = (m.voc + 1) % len(lst)
    if lst[i] == avoid:
        i = (i + 1) % len(lst)
    return lst[i]


# ====================================================================================== call and response
def _mate(game, a, r=5, want=None):
    """A man of his own beside him who could answer."""
    best = None
    for o in game.near(a.x, a.y, r, a.side):
        if o is a or o.is_player or not o.active or o.downed or o.vehicle is not None or o.suppression > 75:
            continue
        if want is not None and not want(o):
            continue
        dd = max(abs(o.x - a.x), abs(o.y - a.y))
        if best is None or dd < best[0]:
            best = (dd, o)
    return best[1] if best else None


def _respond(d, game, a, base, key, turn, rng, dist):
    """What this line calls for from somebody else, a moment later."""
    if base is None or len(d.queue) >= 24 or d.answering:
        return                                              # (an answer doesn't call for another)
    q = None
    if base == "s_reload" and rng.random() < 0.6:
        o = _mate(game, a)
        if o is not None:
            q = (turn + 1, o.id, "covering", None, "shout", None)
    elif base == "got_him" and rng.random() < 0.3:
        o = _mate(game, a)
        if o is not None:
            q = (turn + 2, o.id, "good_shot", None, "shout", None)
    elif base == "joke":
        o = _mate(game, a, 4)
        if o is not None:
            q = (turn + rng.randint(3, 5), o.id, "groan", None, "talk", None)
    elif key == "after_fight":
        n = 0
        for o in game.near(a.x, a.y, 8, a.side):
            if o is not a and not o.is_player and o.active and not o.downed and n < 3:
                d.queue.append((turn + 2 + 2 * n, o.id, "after_fight", "reply", "talk", None))
                n += 1
    elif (base.startswith("o_") or base in ("follow_me", "flank", "fire_control", "feet", "resupplied",
                                           "s_attack", "s_retreat", "nco_up", "nco_fire", "nco_spread")) \
            and not a.is_player:
        sq = a.squad
        if sq is not None and sq.leader is a:
            st = d.squads.setdefault(sq.id, [None, turn, 0, 0, -99])
            if turn - st[4] >= 20 and rng.random() < 0.55:
                st[4] = turn
                o = _mate(game, a, 8, lambda o: o.squad is sq)
                if o is not None:
                    q = (turn + rng.randint(1, 2), o.id, "ack", _ack_mood(game, o, a), None, None)
    elif base == "ack_rank" and not a.is_player and rng.random() < 0.5:
        mood = _ack_mood(game, a, game.player)
        if mood in ("grumble", "tired"):
            q = (turn + 3, a.id, "ack", mood, "mutter", None)      # ("Yes, sir." - and then what he thinks)
    if q is not None:
        d.queue.append(q)


def _ack_mood(game, o, leader):
    """How a man takes an order: by what he thinks of the man who gave it, and what he's like."""
    temper = _temper(o)
    op = 0.0
    if leader is not None and leader.is_player:
        op = _opinion(game, o)
    if op < -10 or temper in ("grim", "cynical") and o.morale < 55:
        return "grumble"
    if o.stamina < 25 or o.ai.get("sleep_debt", 0) > 75:
        return "tired"
    if op > 25 or temper == "keen":
        return "keen"
    if "green" in o.traits:
        return "green"
    if "veteran" in o.traits:
        return "vet"
    return None


def speak(game, a, base, var=None, tone=None, dur=3, fmt=None):
    """The director has a man say something of its own accord.  True if it was said aloud."""
    if not a.alive or a.is_player:
        return False
    d = of(game)
    text, key = choose(d, game, a, base, var, fmt, near=True)
    if not text:
        return False
    d.fresh = (text, key)
    before = a.shout
    a.say(text, game.turn, dur, tone=tone)
    return a.shout is not before


def vocal(game, a, kind, tone="talk", dur=2):
    """A sound that isn't a word."""
    if not a.alive or battle_voices(game) == "off":
        return False
    d = of(game)
    m = d.man(a, game.turn)
    text = _voc_text(d, m, kind)
    d.fresh = (text, "voc")
    before = a.shout
    a.say(text, game.turn, dur, voice="", tone=tone)
    return a.shout is not before


# ====================================================================================== every two seconds
def tick(game):
    """The answers that are due, the sounds of the men near you, and the talk of a quiet hour."""
    global CURRENT
    CURRENT = game
    if not ENABLED:
        return
    p = game.player
    if p is None or game.map is None:
        return
    try:
        _tick(of(game), game, p)
    except Exception:
        if os.environ.get("FOW_DEBUG"):
            raise


def _tick(d, game, p):
    t = game.turn
    rng = d.dice(t)
    if d.queue:
        keep = []
        for q in d.queue:
            if t < q[0]:
                keep.append(q)
                continue
            o = _actor(game, q[1])
            if o is None or not o.active or o.downed or _dist(game, o) > HEAR:
                continue
            d.answering = q[2] != "after_fight" or q[3] is not None
            try:
                if q[2] == "__say":                         # (the other half of an exchange, word for word)
                    d.fresh = (q[3], "banter.reply")
                    o.say(q[3], t, 4, tone=q[4])
                elif q[2] == "__laugh":                     # (afterwards: a little too long, a little too high)
                    vocal(game, o, "laugh", dur=3)
                else:
                    speak(game, o, q[2], q[3], q[4], fmt=q[5])
            finally:
                d.answering = False
        d.queue = keep
    if not p.body.conscious:
        return
    px, py = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
    near = game.near(px, py, 30)
    if not near:
        return
    mode = battle_voices(game)
    smoke = getattr(game.map, "smoke", None)
    fire = getattr(game.map, "fire", None)
    water = getattr(game.map, "water", None)
    squads = {}
    for a in near:
        if a.is_player or a.vehicle is not None or not a.alive:
            continue
        if a.state == "surrendered":
            if a.id not in d.pows and a.body.conscious:
                d.pows.append(a.id)
                del d.pows[:-40]
                o = _mate_of_other_side(game, a)
                if o is not None:
                    speak(game, o, "pow_taken", tone="shout")
            continue
        if a.state != "ok" or not a.body.conscious:
            continue
        sq = a.squad
        if sq is not None and not sq.gone:
            squads[sq.id] = sq
        m = d.men.get(a.id)
        if m is None:
            if a.suppression < 15 and a.stamina > 30:
                continue                                    # nothing happening to him: not worth remembering yet
            m = d.man(a, t)
            m.sup = a.suppression                           # (first sight of him: nothing to compare with yet)
        sup0, m.sup = m.sup, a.suppression
        if t < m.next or a.downed:
            continue
        said = False
        w = a.weapon
        if fire is not None and fire[a.x, a.y] > 0 and mode != "off":
            said = vocal(game, a, "shriek" if rng.random() < 0.4 else "scream", tone="scream")      # burning
            m.next = t + rng.randint(3, 7)
        elif a.ai.get("melee_turn", -99) >= t - 2 and mode != "off":
            # hand to hand: nobody says anything
            said = vocal(game, a, "yell" if rng.random() < 0.35 else "grunt", tone="scream" if a.morale > 50 else "shout")
            m.next = t + rng.randint(3, 6)
        elif water is not None and water[a.x, a.y] >= 3 and rng.random() < 0.4 and mode != "off":
            said = vocal(game, a, "gasp" if rng.random() < 0.5 else "cough")                        # going under
            m.next = t + rng.randint(3, 6)
        # the gasp and the oath at a near miss
        elif a.suppression - sup0 >= 22 and a.hit_turn < t - 2 and t - a.ai.get("near_shell", -99) > 3:
            r = rng.random()
            if r < 0.30:
                said = speak(game, a, "near_miss", tone="shout")
            elif r < 0.45 and mode != "off":
                said = vocal(game, a, "gasp")
            if said:
                m.next = t + rng.randint(10, 24)
        elif w is not None and w.jammed and not m.flags & 1:
            m.flags |= 1
            said = speak(game, a, "jam", tone="shout")
            m.next = t + 12
        elif w is not None and not w.jammed and m.flags & 1:
            m.flags &= ~1
        elif w is not None and w.t.kind == "gun" and a.fired_turn >= t - 1 and not m.flags & 2 and \
                0 < w.loaded <= 2 and rng.random() < 0.5 and a.ammo_for(w) is None:
            m.flags |= 2
            said = speak(game, a, "last_mag", tone="shout")
            m.next = t + 15
        elif a.suppression > 68 and a.stance == 2 and a.moved_turn < t - 6 and rng.random() < 0.05:
            temper = _temper(a)
            if temper == "pious":
                said = speak(game, a, "pray_fear", tone="mutter")
            elif temper in ("hard", "cynical", "grim"):
                said = speak(game, a, "curse", tone="mutter")
            elif a.morale < 22 and mode == "full" and fits(d, game, a, "green"):
                said = vocal(game, a, "sob" if rng.random() < 0.6 else "whimper", tone="mutter", dur=3)
            else:
                said = speak(game, a, "pinned", tone="shout")
            m.next = t + rng.randint(25, 50)
        elif smoke is not None and smoke[a.x, a.y] >= 0.8 and rng.random() < 0.25 and mode != "off":
            said = vocal(game, a, "cough")
            m.next = t + rng.randint(6, 14)
        elif a.stamina < 22 and a.moved_turn >= t - 2 and rng.random() < 0.15 and mode != "off":
            said = vocal(game, a, "pant")
            m.next = t + rng.randint(30, 80)
        elif a.carrying is not None and a.moved_turn >= t - 1 and rng.random() < 0.12 and mode != "off":
            said = vocal(game, a, "grunt")
            m.next = t + rng.randint(10, 20)
        elif a.fired_turn == t - 1 and a.suppression < 40 and rng.random() < 0.02 and a.stats.get("shots", 0) > 3:
            said = speak(game, a, "missed", tone="talk")
            m.next = t + 40
        if w is not None and m.flags & 2 and w.loaded > 4:
            m.flags &= ~2
    for sq in squads.values():
        _squad(d, game, sq, t, rng, p, mode)


def _actor(game, aid):
    if hasattr(game, "actor_by_id"):
        return game.actor_by_id(aid)
    p = game.player
    for o in game.near(p.x, p.y, HEAR + 4):
        if o.id == aid:
            return o
    return None


def _mate_of_other_side(game, a):
    best = None
    for o in game.near(a.x, a.y, 8):
        if o.side == a.side or o.is_player or not o.active or o.downed or o.vehicle is not None:
            continue
        dd = max(abs(o.x - a.x), abs(o.y - a.y))
        if best is None or dd < best[0]:
            best = (dd, o)
    return best[1] if best else None


def _squad(d, game, sq, t, rng, p, mode):
    """One section near you: how its fight is going, the moment it ends, and the hour after."""
    st = d.squads.get(sq.id)
    if st is None:
        if len(d.squads) > 120:
            d.squads.clear()
        st = d.squads[sq.id] = [None, t, t + rng.randint(20, 60), 0, -99]
    fight = t - sq.last_contact < 12
    men = None
    if fight:
        if st[0] is None:
            st[0] = t
            st[3] = t + rng.randint(15, 30)
        st[1] = t
        if t >= st[3]:
            # (the longer and hotter it is, the more is said about it: and less as it dies away)
            heat = sum(1 for m in sq.members if m.alive and m.suppression > 30)
            st[3] = t + rng.randint(14, 28) + max(0, 4 - heat) * 8
            men = _talkers(game, sq)
            if men:
                a = rng.choice(men)
                alive = sum(1 for m in sq.members if m.alive and not m.downed)
                bad = sq.morale < 35 or (sq.initial and alive <= sq.initial * 0.6)
                good = sq.morale > 62 and not bad and sum(m.kills for m in sq.members) > 0
                if bad:
                    speak(game, a, "going_badly", tone="shout")
                elif good and rng.random() < 0.6:
                    speak(game, a, "going_well", tone="shout")
        return
    if st[0] is not None and t - sq.last_contact >= 20:
        # the shooting has stopped
        long = sq.last_contact - st[0] >= 30
        st[0] = None
        st[1] = t
        st[2] = t + rng.randint(12, 30)                     # (men talk straight after; then less and less)
        if long:
            men = _talkers(game, sq)
            lead = sq.leader
            won = sq.morale > 55
            if men and won and rng.random() < 0.5:
                a = rng.choice(men)
                speak(game, a, "cheer", tone="shout")
                jumpy = next((m for m in men if m is not a and _temper(m) in ("nervous", "joker")), None)
                if jumpy is not None and mode == "full" and rng.random() < 0.5:
                    d.queue.append((t + rng.randint(4, 9), jumpy.id, "__laugh", None, None, None))
            elif men and mode == "full" and rng.random() < 0.25:
                green = next((m for m in men if fits(d, game, m, "green")), None)
                if green is not None:
                    vocal(game, green, "retch", dur=3)
            if lead is not None and lead.active and not lead.is_player and not lead.downed and lead.vehicle is None:
                d.queue.append((t + rng.randint(5, 9), lead.id, "after_fight", None, "urgent", None))
        return
    if t < st[2]:
        return
    quiet_for = t - max(st[1] or 0, sq.last_contact)
    # nothing loops on a timer: the gaps are drawn, and they lengthen as the hour goes on
    st[2] = t + rng.randint(30, 70) + min(240, quiet_for // 6)
    from .social import quiet
    if not quiet(game, sq):
        return
    men = _talkers(game, sq)
    if not men:
        return
    a = rng.choice(men)
    if t - a.ai.get("said", -99) < 8 or (a.shout is not None and a.shout[1] > t):
        return
    _idle(d, game, a, men, sq, t, rng, p)


def _talkers(game, sq):
    return [m for m in sq.members if m.active and not m.downed and not m.is_player and m.vehicle is None
            and m.ai.get("sleeping") is None and _dist(game, m) <= 30]


def _idle(d, game, a, men, sq, t, rng, p):
    """A quiet hour: what this man has on his mind."""
    m = d.man(a, t)
    lf = _life(a)
    temper = lf["temper"]
    beside_you = p.side == a.side and max(abs(a.x - p.x), abs(a.y - p.y)) <= 3 and p.vehicle is None
    mates = [o for o in men if o is not a and max(abs(o.x - a.x), abs(o.y - a.y)) <= 4]
    w = []
    if beside_you:
        op = _opinion(game, a)
        w += [("you_bad", 5)] if op < -15 else [("you_good", 5)] if op > 25 else [("greet", 5)]
        if field(d, game, a, "nick", {}) is not None:
            w.append(("you_nick", 5))
        elif op <= 25 and getattr(game.duty, "rep", 0) == 0:
            w.append(("you_new", 2))
    if not mates and not beside_you and rng.random() < 0.75:
        return                                              # (nobody to say it to)
    if a is sq.leader and mates:
        w.append(("feet", 2))
    # the story he keeps coming back to
    if m.thread is None:
        names = [k for k in THREADS if pool(a.nation, k)[0]]
        if names:
            k = names[(a.id * 7 + d.seed) % len(names)]
            if k == "th_letter" and not lf["partner"]:
                k = names[(a.id * 7 + d.seed + 1) % len(names)]
            m.thread = [k, 0, t]
    if m.thread is not None and t >= m.thread[2]:
        w.append(("thread", 9))
    weather = getattr(game, "weather", "clear")
    b = a.body
    if weather in ("rain", "storm"):
        w.append(("rain", 4))
    elif weather in ("snow", "blizzard"):
        w.append(("snow", 4))
    elif weather in ("fog", "mist"):
        w.append(("fog", 4))
    temp = getattr(b, "temp", 37.0)
    if temp < 36.3 or getattr(b, "frost", 0) > 10:
        w.append(("cold", 6))
    elif temp > 37.6:
        w.append(("heat", 5))
    if getattr(b, "wet", 0) > 50 or (a.stance == 2 and weather in ("rain", "storm")):
        w.append(("mud", 3))
    needs = a.ai.get("needs") or {}
    if needs.get("hunger", 0) > 45:
        w.append(("hungry", 6))
    if a.ai.get("sleep_debt", 0) > 55 or a.fatigue > 65:
        w.append(("tired", 6))
    if game.is_dark:
        w.append(("night", 4))
    else:
        try:
            if 4.5 <= game.hour_float() <= 6.5:
                w.append(("dawn", 4))
        except Exception:
            pass
    lost = sq.initial and sum(1 for o in sq.members if o.alive) < sq.initial
    if lost:
        w.append(("the_dead", 3))
    w += [("rumour", 4), ("home", 3), ("food", 3), ("officers", 3 if temper in ("grim", "cynical") else 1),
          ("wait", 2), ("enemy", 2)]
    tv = TEMPER_VAR.get(temper)
    if tv:
        w.append(("idle." + tv, 6))
    if fits(d, game, a, "green"):
        w.append(("idle.green", 4))
    elif fits(d, game, a, "vet"):
        w.append(("idle.vet", 4))
    if mates:
        w.append(("banter", 4))
        if temper == "joker":
            w.append(("joke", 7))
    total = sum(x[1] for x in w)
    r = rng.random() * total
    topic = w[-1][0]
    for name, wt in w:
        r -= wt
        if r < 0:
            topic = name
            break
    tone = "whisper" if game.is_dark else "talk"
    if topic == "thread":
        k, stage_i, _nb = m.thread
        lines, fields, _f = pool(a.nation, k)
        if stage_i < len(lines):
            text = lines[stage_i]
            vals = {}
            for f in fields[stage_i]:
                vals[f] = field(d, game, a, f, {})
            if None not in vals.values():
                d.fresh = (text.format(**vals), k)
                a.say(d.fresh[0], t, 4, tone=tone)
        m.thread[1] += 1
        m.thread[2] = t + rng.randint(240, 900)             # he comes back to it, later
        if m.thread[1] >= len(lines):
            names = [x for x in THREADS if pool(a.nation, x)[0] and x != k]
            m.thread = [rng.choice(names), 0, t + rng.randint(1800, 5400)] if names else None
        return
    if topic == "banter":
        from .data.banter import BANTER
        from .data.lines import PAIRS
        from .data.phrases import lang
        lg = lang(a.nation)
        pairs = list(PAIRS.get(lg, ())) + (list(PAIRS.get(a.nation, ())) if lg == "en" else []) + \
            list(BANTER.get(lg) or ())
        if not pairs:
            return
        bag = m.bags.get("banter")
        if not bag:
            bag = m.bags["banter"] = list(range(len(pairs)))
            rng.shuffle(bag)
        line, reply = pairs[bag.pop() % len(pairs)]
        d.fresh = (line, "banter")
        a.say(line, t, 4, tone=tone)
        o = rng.choice(mates)
        d.queue.append((t + rng.randint(4, 6), o.id, "__say", reply, tone, None))
        return
    if topic == "enemy":
        foe = _foe(d, game, a)
        speak(game, a, "enemy", "vs_" + foe if foe and pool(a.nation, "enemy.vs_" + foe)[0] and rng.random() < 0.7
              else None, tone, 4)
        return
    base, _, var = topic.partition(".")
    speak(game, a, base, var or None, tone if base != "feet" else None, 4,
          {"her": True} if base.startswith("you_") and p.female else None)     # (said to you, and you are a woman)


def banter_pair(game, a, legacy):
    """An exchange for a quiet hour: one this man hasn't opened lately, from the larger set."""
    if not ENABLED:
        return legacy
    try:
        from .data.banter import BANTER
        from .data.lines import PAIRS
        from .data.phrases import lang
        d = of(game)
        lg = lang(a.nation)
        pairs = list(BANTER.get(lg) or ()) + list(PAIRS.get(lg, ())) + (list(PAIRS.get(a.nation, ())) if lg == "en" else [])
        if len(pairs) < 2:
            return legacy
        rng = d.dice(game.turn)
        bk = (a.nation, "banter")
        bag = d.army.get(bk)
        if not bag:
            bag = d.army[bk] = list(range(len(pairs)))
            rng.shuffle(bag)
        return pairs[bag.pop() % len(pairs)]
    except Exception:
        if os.environ.get("FOW_DEBUG"):
            raise
        return legacy


def last_breath(game, a):
    """The sound a man makes dying, if you are near enough to hear it (he has no bubble: he is dead)."""
    if not ENABLED or battle_voices(game) == "off" or _dist(game, a) > 14:
        return
    d = of(game)
    if d.dice(game.turn).random() > 0.4:
        return
    from .data.lines import VOC
    from .speech import remember
    text = VOC["rattle"][(a.id + game.turn) % len(VOC["rattle"])]
    info = dict(text="", caption=text, nation=a.nation, sid=a.id, female=a.female, role=a.role, style="mutter",
                emotion="mutter", own=False, english=False, voc="rattle", voc_n=game.turn + a.id)
    remember(game, a.x, a.y, 40, info, a)
    game.audio("voice", a.x, a.y, 40, extra=info)


WARM = ("s_contact", "s_mg", "s_tank", "s_sniper", "s_grenade", "s_reload", "s_medic", "s_retreat", "s_attack",
        "under_fire", "moving", "covering", "near_miss", "jam", "out_of_ammo", "got_him", "ack")


def warm_lines(nation):
    """The calls of a fight, for the voice cache to render before anyone shouts them (audio._warm)."""
    out = []
    for key in WARM:
        lines, fields, _foes = pool(nation, key)
        out += [x for x, f in zip(lines, fields) if not f and x not in out]
    return out


def unspoken(game, a, key, tone=None, dur=3, fmt=None):
    """A line the first tables lack in his language (a Finn bleeding, a Romanian with an empty rifle): the
    simulation counted him silent and still does; if you are near enough to hear, he says it all the same."""
    if not ENABLED or a.is_player or _dist(game, a) > HEAR:
        return
    try:
        if pool(a.nation, key)[0]:
            speak(game, a, key, None, tone, dur, dict(fmt or {}))
    except Exception:
        if os.environ.get("FOW_DEBUG"):
            raise


# ====================================================================================== words the code has in English
def _army_line(d, game, nation, key, fmt):
    """One of this army's lines for `key` whose blanks `fmt` can fill (the army's bag, the director's dice)."""
    lines, fields, _foes = pool(nation, key)
    ok = [i for i in range(len(lines)) if all(f in fmt for f in fields[i])]
    if not ok:
        return None
    bk = (nation, key)
    bag = d.army.get(bk)
    bag = [i for i in bag if i in ok] if bag else None
    if not bag:
        bag = list(ok)
        d.dice(game.turn).shuffle(bag)
    i = bag.pop()
    d.army[bk] = bag
    return lines[i]


def said_in(game, nation, side, english, **fmt):
    """A line the code writes into the log in English (a tank's crew, a coxswain, a look-out), as a man of
    this army says it: one of his army's lines for the same thing - with its English beside it, where the
    player has his own side translated.  The English as it stands if the tables have nothing."""
    plain = english.format(**fmt) if fmt else english
    if not ENABLED:
        return plain
    try:
        from .data.lines import CODE, TR
        from .data.phrases import lang
        key = CODE.get(english)
        line = _army_line(of(game), game, nation, key, fmt) if key else None
        if not line:
            return plain
        text = line.format(**fmt) if fmt else line
        lg = lang(nation)
        if lg == "en":
            return text
        from . import translate
        en = (TR.get(lg) or {}).get(line)
        if en and translate.translating(nation, side):
            return f"{text} / {en.format(**fmt) if fmt else en}"
        return text
    except Exception:
        if os.environ.get("FOW_DEBUG"):
            raise
        return plain


def narrate(game, key, fallback):
    """Narration to the player that comes round often (what getting better at something feels like): another
    way of putting it each time, none twice until all have been used."""
    if not ENABLED:
        return fallback
    try:
        from .data.lines import NARRATION
        lines = NARRATION.get(key)
        if not lines:
            return fallback
        d = of(game)
        bk = ("narration", key)
        bag = d.army.get(bk)
        if not bag:
            bag = d.army[bk] = list(range(len(lines)))
            d.dice(game.turn).shuffle(bag)
        return lines[bag.pop() % len(lines)]
    except Exception:
        if os.environ.get("FOW_DEBUG"):
            raise
        return fallback


# ====================================================================================== hunger, thirst, sleep
def asked(game, a, o, need):
    """A man goes to a mate for food or water (needs.py): he asks, and the mate holds it out.  Words only."""
    if not ENABLED or _dist(game, o) > HEAR:
        return
    try:
        d = of(game)
        if not a.is_player:
            speak(game, a, "n_ask_food" if need == "hunger" else "n_ask_water", tone="talk")
        if not o.is_player and len(d.queue) < 24:
            d.queue.append((game.turn + 1, o.id, "c_food" if need == "hunger" else "c_water", None, "talk", None))
    except Exception:
        if os.environ.get("FOW_DEBUG"):
            raise


def shared(game, a, o):
    """A leader gives his ration to a hungrier man: a word with it, and the man's thanks."""
    if not ENABLED or _dist(game, a) > HEAR:
        return
    try:
        d = of(game)
        if not a.is_player:
            speak(game, a, "n_share", tone="talk")
        if not o.is_player and len(d.queue) < 24:
            d.queue.append((game.turn + 2, o.id, "thanks", None, "talk", None))
    except Exception:
        if os.environ.get("FOW_DEBUG"):
            raise


def bedtime(game, a, sq):
    """A man dead on his feet lies down: his section leader, or the mate beside him, tells him to."""
    if not ENABLED or a.is_player or sq is None or _dist(game, a) > HEAR:
        return
    try:
        lead = sq.leader
        who = lead if lead is not None and lead is not a and lead.active and not lead.is_player and \
            max(abs(lead.x - a.x), abs(lead.y - a.y)) <= 5 else _mate(game, a, 3)
        if who is not None and who.ai.get("sleeping") is None:
            speak(game, who, "n_sleep", tone="whisper" if game.is_dark else "talk")
    except Exception:
        if os.environ.get("FOW_DEBUG"):
            raise
