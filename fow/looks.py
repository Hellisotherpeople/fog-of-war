"""What a man looks like: the face in the look panel and the figure on the map are painted from this.

of(a) is made the first time anyone looks at him - seeded by the man, as his life is (people.py), so it is
the same face every time and costs the battle's dice nothing - and kept on him: a few dozen small numbers
that go into the save with him.  Where his people came from is read off his name and his unit where the
army's own lists say so (a Kazakh in the Red Army, a Gurkha, a Maori of the 28th Battalion, a tirailleur);
the rest is drawn for his nation.

What the years and the war have done to it is not kept but asked when he is painted: his age (people.life),
how the army has cut his hair and whether it lets him keep a moustache, three days' beard, the dirt of the
line, how tired or frightened he is (state()).  face(a) packs the face as shown into a short code, which is
the picture's key and all the painter needs (faces.py); figure(a) is the little of it that shows at the size
of a man on the map.
"""
from __future__ import annotations

import random
import zlib

VERSION = 1

HAIR = ((30, 26, 24), (58, 42, 32), (92, 66, 44), (128, 96, 62), (158, 126, 80), (194, 164, 108), (150, 78, 42))
HAIR_NAME = ("black", "dark brown", "brown", "light brown", "dark blond", "blond", "red")
EYES = ((58, 40, 28), (96, 66, 40), (122, 104, 60), (96, 122, 88), (124, 136, 142), (96, 134, 170))
EYE_NAME = ("dark brown", "brown", "hazel", "green", "grey", "blue")

# where a man's people came from, as far as it shows: the range his skin falls in (fair, dark), how common
# each colour of hair and eyes is there, how often the upper lid has no fold, how high the bridge of the nose
# sits and how heavy a beard grows.  The shape of a face is drawn the same way everywhere.
from typing import TypedDict


class OriginSpec(TypedDict):
    skin: tuple[tuple[int, int, int], tuple[int, int, int]]
    hair: tuple[int, ...]
    eyes: tuple[int, ...]
    fold: float
    bridge: float
    growth: float


ORIGINS: dict[str, OriginSpec] = {
    "north": dict(skin=((240, 208, 184), (212, 170, 138)), hair=(3, 26, 30, 18, 12, 8, 3),
                  eyes=(8, 22, 14, 8, 16, 32), fold=0.03, bridge=5.0, growth=1.5),
    "nordic": dict(skin=((244, 214, 192), (220, 180, 150)), hair=(1, 10, 20, 22, 25, 20, 2),
                   eyes=(2, 10, 10, 8, 25, 45), fold=0.04, bridge=5.0, growth=1.3),
    "slav": dict(skin=((240, 206, 180), (208, 166, 134)), hair=(4, 28, 30, 18, 12, 6, 2),
                 eyes=(8, 25, 14, 8, 20, 25), fold=0.07, bridge=4.6, growth=1.5),
    "med": dict(skin=((232, 194, 162), (188, 144, 108)), hair=(38, 42, 16, 3, 1, 0, 0),
                eyes=(35, 40, 14, 5, 3, 3), fold=0.02, bridge=5.4, growth=2.0),
    "caucasus": dict(skin=((232, 196, 164), (190, 148, 112)), hair=(55, 38, 7, 0, 0, 0, 0),
                     eyes=(40, 40, 10, 5, 2, 3), fold=0.02, bridge=5.8, growth=2.3),
    "steppe": dict(skin=((230, 194, 154), (190, 148, 106)), hair=(85, 15, 0, 0, 0, 0, 0),
                   eyes=(70, 28, 2, 0, 0, 0), fold=0.6, bridge=3.4, growth=0.8),
    "south_asia": dict(skin=((204, 156, 116), (134, 92, 64)), hair=(88, 12, 0, 0, 0, 0, 0),
                       eyes=(75, 25, 0, 0, 0, 0), fold=0.02, bridge=5.2, growth=2.2),
    "nepal": dict(skin=((218, 174, 130), (170, 126, 88)), hair=(90, 10, 0, 0, 0, 0, 0),
                  eyes=(75, 25, 0, 0, 0, 0), fold=0.55, bridge=3.4, growth=0.7),
    "east_asia": dict(skin=((238, 204, 164), (200, 160, 120)), hair=(90, 10, 0, 0, 0, 0, 0),
                      eyes=(72, 28, 0, 0, 0, 0), fold=0.62, bridge=3.4, growth=0.6),
    "maori": dict(skin=((204, 158, 116), (150, 106, 74)), hair=(85, 15, 0, 0, 0, 0, 0),
                  eyes=(75, 25, 0, 0, 0, 0), fold=0.05, bridge=4.4, growth=1.4),
    "navajo": dict(skin=((208, 162, 120), (160, 114, 80)), hair=(92, 8, 0, 0, 0, 0, 0),
                   eyes=(80, 20, 0, 0, 0, 0), fold=0.3, bridge=4.8, growth=0.6),
    "maghreb": dict(skin=((220, 178, 140), (164, 120, 86)), hair=(70, 28, 2, 0, 0, 0, 0),
                    eyes=(55, 38, 5, 2, 0, 0), fold=0.02, bridge=5.4, growth=2.0),
    "west_africa": dict(skin=((152, 106, 76), (88, 60, 46)), hair=(100, 0, 0, 0, 0, 0, 0),
                        eyes=(85, 15, 0, 0, 0, 0), fold=0.02, bridge=4.2, growth=1.2),
}
ORIGIN_KEYS = tuple(ORIGINS)

# whose sons an army was, by and large
NATION_ORIGINS = {
    "usa": (("north", 72), ("med", 18), ("slav", 10)), "uk": (("north", 1),), "canada": (("north", 9), ("med", 1)),
    "australia": (("north", 1),), "newzealand": (("north", 1),), "india": (("south_asia", 1),),
    "ussr": (("slav", 9), ("north", 1)), "france": (("north", 1), ("med", 1)), "poland": (("slav", 1),),
    "china": (("east_asia", 1),), "japan": (("east_asia", 1),), "germany": (("north", 85), ("nordic", 15)),
    "italy": (("med", 9), ("north", 1)), "finland": (("nordic", 1),), "hungary": (("slav", 6), ("med", 4)),
    "romania": (("med", 7), ("slav", 3)),
}
# ... and the names in the armies' own lists that say otherwise
NAME_ORIGIN = {}
for _o, _names in (
        ("steppe", "Timur Rustam Nurmagambetov"),                                   # Soviet Central Asia
        ("caucasus", "Aliyev Gelashvili Kantaria"),                                 # ... and the Caucasus
        ("nepal", "Thapa Gurung Rai Limbu Pun Lama Magar Bahadur Lalbahadur Bhanbhagta Tul Ganju Harka"),
        ("maori", "Tamati Wiremu Hemi Rangi Ngarimu Moana Te Rata Parata Rewi Tamihana Paora"),
        ("maghreb", "Ahmed Abdelkader Benali"),                                     # France's Army of Africa
        ("west_africa", "Mamadou Moussa Diallo Traoré"),                            # ... and her tirailleurs
        ("med", "Russo Rossi Guarnere Salvatore Tony Vincent Hernandez Garcia"),    # Americans from the south
        ("slav", "Kowalski Novak")):
    for _n in _names.split():
        NAME_ORIGIN[_n] = _o
UNIT_ORIGIN = {"gurkha": "nepal", "code_talker": "navajo"}
SIKH = {"Singh"}                       # (keeps his hair and beard: the Khalsa's, and the Indian Army let him)

HEIGHT = {"usa": 173, "uk": 170, "canada": 172, "australia": 172, "newzealand": 172, "india": 166, "ussr": 168,
          "france": 168, "poland": 168, "china": 164, "germany": 172, "italy": 166, "japan": 161, "finland": 171,
          "hungary": 168, "romania": 167}

# how the army cut it (men), and how a woman in uniform wore hers: off the collar
CUTS = ("crop", "short", "brushed", "wavy", "bob", "rolls", "back", "braids", "bald")
MEN_CUT = {
    "ussr": (("crop", 70), ("short", 25), ("brushed", 5)), "japan": (("crop", 90), ("short", 10)),
    "china": (("crop", 80), ("short", 20)), "germany": (("short", 60), ("brushed", 25), ("crop", 15)),
    "usa": (("short", 52), ("crop", 26), ("wavy", 12), ("brushed", 10)),
    "italy": (("short", 45), ("brushed", 25), ("wavy", 25), ("crop", 5)),
    "france": (("short", 50), ("brushed", 22), ("wavy", 22), ("crop", 6)),
    "romania": (("short", 50), ("brushed", 20), ("wavy", 20), ("crop", 10)),
    "india": (("short", 60), ("crop", 30), ("wavy", 10)),
    "finland": (("short", 60), ("brushed", 20), ("crop", 20)),
}
MEN_CUT_DEFAULT = (("short", 65), ("brushed", 20), ("wavy", 10), ("crop", 5))       # (short back and sides)
OFFICER_CUT = (("short", 60), ("brushed", 40))
WOMEN_CUT = {"ussr": (("bob", 35), ("back", 35), ("braids", 30))}
WOMEN_CUT_DEFAULT = (("rolls", 40), ("bob", 35), ("back", 25))

# what grew on a soldier's lip, out of a hundred men: (a trimmed moustache, a full one, a beard).  Most armies
# shaved their men; the Indian Army prized a moustache, and a Frenchman or a Hungarian often kept his.
BEARDS = ("none", "trim", "full", "beard")
WHISKERS = {"uk": (10, 3, 0), "canada": (8, 2, 0), "australia": (8, 2, 0), "newzealand": (8, 2, 0),
            "india": (30, 28, 4), "ussr": (7, 4, 0), "germany": (3, 0, 0), "usa": (4, 0, 0), "france": (12, 5, 0),
            "italy": (9, 3, 0), "poland": (9, 5, 0), "romania": (10, 6, 0), "hungary": (10, 8, 0),
            "japan": (4, 1, 0), "china": (3, 0, 0), "finland": (4, 1, 0)}
OFFICERS = ("officer", "intel", "politruk", "surgeon", "chaplain", "quartermaster")

# the order the face's numbers go into its code (one character each, 0-9 then a-z)
CODE = ("sex", "age", "origin", "tone", "ruddy", "width", "length", "cheek", "jaw", "chin_w", "chin_l", "flesh",
        "brow", "brow_a", "brow_arch", "brow_h", "eye_w", "eye_h", "eye_tilt", "eye_gap", "lid", "eye_col",
        "nose_l", "nose_w", "bridge", "tip", "mouth_w", "lip", "mouth_set", "ear", "ear_out", "hair", "grey",
        "cut", "part", "recede", "hairline", "beard", "glasses", "scar", "broken", "freckles", "mole", "asym",
        "build")
_DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"

# the tones a figure on the map can have, and the colours his hair can be at that size
FIG_SKINS = ((236, 198, 168), (222, 180, 144), (206, 162, 124), (188, 144, 106), (168, 124, 88), (146, 102, 70),
             (124, 84, 58), (100, 68, 50))
FIG_HAIR = ((34, 30, 28), (86, 62, 42), (176, 146, 96), (150, 150, 146))        # dark, brown, fair, grey
# (taller, broader) for the five builds a figure can have: ordinary, short, tall, spare, thickset
FIG_BUILD = ((1.0, 1.0), (0.95, 0.98), (1.04, 1.0), (1.0, 0.93), (0.99, 1.08))


def _pick(rng, weighted):
    return rng.choices([k for k, _ in weighted], [w for _, w in weighted])[0]


def _lvl(rng, mean=4.5, sd=2.1):
    """One feature, 0 to 9: most men near the middle, a few at either end."""
    return max(0, min(9, int(round(rng.gauss(mean, sd)))))


def _origin(rng, nation, name, unit_type):
    pick = _pick(rng, NATION_ORIGINS.get(nation, (("north", 1),)))       # (drawn whether it's used or not)
    if unit_type in UNIT_ORIGIN:
        return UNIT_ORIGIN[unit_type]
    words = name.split()
    for w in reversed(words):                                            # (the family name says most)
        o = NAME_ORIGIN.get(w) or (NAME_ORIGIN.get(w[:-1]) if w.endswith("a") else None)
        if o is not None and (nation == "usa" or o not in ("med", "slav")):      # (those two are America's hints)
            return o
    return pick


def roll(seed, nation, name="", unit_type="") -> dict:
    """A face from a number: what he was born with, and the marks he has picked up."""
    rng = random.Random(seed)
    origin = _origin(rng, nation, name, unit_type)
    o = ORIGINS[origin]
    hair = rng.choices(range(len(HAIR)), o["hair"])[0]
    fair = origin in ("north", "nordic", "slav")
    rec = dict(
        v=VERSION, seed=seed, origin=origin,
        tone=_lvl(rng, 4.0, 2.3), ruddy=max(0, min(4, int(round(rng.gauss(1.8 if fair else 1.2, 1.1))))),
        width=_lvl(rng), length=_lvl(rng), cheek=_lvl(rng), jaw=_lvl(rng), chin_w=_lvl(rng), chin_l=_lvl(rng),
        flesh=_lvl(rng, 4.0, 2.0),
        brow=_lvl(rng, 4.5 + (0.8 if origin in ("caucasus", "med", "south_asia") else 0)), brow_a=_lvl(rng),
        brow_arch=_lvl(rng), brow_h=_lvl(rng),
        eye_w=_lvl(rng), eye_h=_lvl(rng), eye_tilt=_lvl(rng), eye_gap=_lvl(rng),
        lid=2 if rng.random() < o["fold"] else rng.choice((0, 1, 1)),
        eye_col=rng.choices(range(len(EYES)), o["eyes"])[0],
        nose_l=_lvl(rng), nose_w=_lvl(rng), bridge=_lvl(rng, o["bridge"], 1.9), tip=_lvl(rng),
        mouth_w=_lvl(rng), lip=_lvl(rng), mouth_set=_lvl(rng), ear=_lvl(rng), ear_out=_lvl(rng, 3.5),
        hair=hair, cut=rng.randrange(100), part=rng.randrange(2), recede=rng.randrange(100),
        grey=rng.randrange(100), beard=rng.randrange(100),
        growth=max(0, min(3, int(round(rng.gauss(o["growth"], 0.8))))), shaved=rng.randrange(10),
        glasses=int(rng.random() < 0.055), scar=rng.choice((1, 2, 3, 4)) if rng.random() < 0.07 else 0,
        broken=int(rng.random() < 0.05),
        freckles=int(rng.random() < (0.5 if hair == 6 else 0.12 if fair and hair >= 3 else 0.02)),
        mole=rng.choice((1, 2, 3, 4)) if rng.random() < 0.1 else 0, asym=rng.randrange(5),
        hairline=_lvl(rng),
    )
    h = rng.gauss(HEIGHT.get(nation, 170), 6.3)
    rec["height"] = int(round(max(150, min(198, h))))
    rec["mass"] = int(round(max(17.5, min(31.0, rng.gauss(22.2, 2.3))) * (rec["height"] / 100) ** 2))
    return rec


def _seed(a) -> int:
    return zlib.crc32(f"looks:{a.id}:{a.name}:{a.nation}".encode())


def of(a) -> dict:
    """His looks (made once, kept on him)."""
    rec = a.__dict__.get("looks")
    if rec is not None and rec.get("v") == VERSION:
        return rec
    if rec is not None and "seed" in rec:                    # (painted by an older version: the same man again)
        rec = roll(rec["seed"], a.nation, rec.get("name", a.name), getattr(a, "unit_type", "") or "")
    else:
        rec = roll(_seed(a), a.nation, a.name, getattr(a, "unit_type", "") or "")
    a.looks = rec
    return rec


def wear(a, seed, name=None) -> dict:
    """Give him the face chosen for him (the creator's): the one drawn from this number, for this name."""
    rec = roll(int(seed), a.nation, a.name if name is None else name, getattr(a, "unit_type", "") or "")
    if name is not None:
        rec["name"] = name
    a.looks = rec
    a.__dict__.pop("_looks_fig", None)
    return rec


# ============================================================================ what the years and the army do
def _age(a) -> int:
    try:
        from .people import life
        return int(life(a)["age"])
    except Exception:
        return 24


def _band(age) -> int:
    return 0 if age <= 20 else 1 if age <= 25 else 2 if age <= 31 else 3 if age <= 38 else 4 if age <= 46 else 5


def _sikh(rec, nation, name) -> bool:
    return nation == "india" and rec["origin"] == "south_asia" and rec["beard"] < 65 and bool(SIKH & set(name.split()))


def _phys(a, key):
    ph = getattr(a, "physique", None)
    if ph is None:
        return None
    v = ph.get(key) if isinstance(ph, dict) else getattr(ph, key, None)
    return float(v) if isinstance(v, (int, float)) and v > 0 else None


def build(a) -> tuple:
    """(height in cm, weight in kg): his physique where the game keeps one, else what his looks drew."""
    rec = of(a)
    fem = bool(getattr(a, "female", False))
    h = _phys(a, "height") or rec["height"] * (0.93 if fem else 1.0)
    m = _phys(a, "mass") or rec["mass"] * (0.8 if fem else 1.0)
    return h, m


def _frame(a) -> int:
    """Which of the five builds: 0 ordinary, 1 short, 2 tall, 3 spare, 4 thickset."""
    h, m = build(a)
    fem = bool(getattr(a, "female", False))
    # (tall for a soldier, and tall for his own army: half of each, so a Japanese section isn't all one size)
    zh = (h - (171 + HEIGHT.get(a.nation, 170)) / 2 + (11 if fem else 0)) / 7.0
    zw = (m / (h / 100) ** 2 - (21.3 if fem else 22.2)) / 2.3
    if max(abs(zh), abs(zw)) < 0.85:
        return 0
    if abs(zh) >= abs(zw):
        return 2 if zh > 0 else 1
    return 4 if zw > 0 else 3


def shown(a, nation=None, role=None, female=None, age=None) -> dict:
    """The face as it is today: what he was born with, and what his age, his sex and his army make of it."""
    rec = of(a) if not isinstance(a, dict) else a
    actor = None if isinstance(a, dict) else a
    nation = nation if nation is not None else (actor.nation if actor is not None else rec.get("nation", "usa"))
    role = role if role is not None else getattr(actor, "role", "")
    fem = bool(getattr(actor, "female", False)) if female is None else bool(female)
    age = age if age is not None else (_age(actor) if actor is not None else 24)
    band = _band(age)
    out = {k: rec[k] for k in CODE if k in rec}
    out["sex"] = int(fem)
    out["age"] = band
    out["origin"] = ORIGIN_KEYS.index(rec["origin"])
    sikh = _sikh(rec, nation, rec["name"] if "name" in rec else getattr(actor, "name", "") or "")
    # the hair: what the army leaves of it, and what the years do
    officer = role in OFFICERS or getattr(actor, "rank", 0) >= 8
    if fem:
        table = WOMEN_CUT.get(nation, WOMEN_CUT_DEFAULT)
    elif officer and nation not in ("japan", "china"):
        table = OFFICER_CUT
    else:
        table = MEN_CUT.get(nation, MEN_CUT_DEFAULT)
    n, cut = rec["cut"], table[-1][0]
    for name, w in table:
        if n < w:
            cut = name
            break
        n -= w
    if rec["origin"] == "west_africa" and not fem:
        cut = "crop"
    thin = 0 if fem or sikh else max(0, min(3, (band - 1) * (rec["recede"] + 15) // 85))
    if thin >= 3 and rec["recede"] > 85:
        cut = "bald"
    out["cut"] = CUTS.index(cut)
    out["recede"] = thin
    out["grey"] = max(0, min(3, int((age - 30 - (99 - rec["grey"]) * 0.22) // 6)))      # (some grey at thirty)
    # the lip and the chin
    trim, full, beard = WHISKERS.get(nation, (5, 1, 0))
    if band >= 3 or officer:
        trim, full = trim * 2, full * 2
    if band == 0:
        trim, full = trim // 3, 0
    if rec["origin"] == "caucasus":
        trim, full = trim + 20, full + 15
    if role == "partisan":
        trim, full, beard = trim + 12, full + 12, beard + 22
    b = rec["beard"]
    kind = 3 if b < beard else 2 if b < beard + full else 1 if b < beard + full + trim else 0
    if sikh:
        kind = 3
    out["beard"] = 0 if fem else kind
    if actor is not None:
        out["build"] = _frame(actor)
    else:
        zw = (rec["mass"] / (rec["height"] / 100) ** 2 - 22.2) / 2.3
        out["build"] = 4 if zw > 0.85 else 3 if zw < -0.85 else 0
    return out


def encode(traits) -> str:
    return "".join(_DIGITS[max(0, min(35, int(traits.get(k, 0))))] for k in CODE)


def decode(code) -> dict:
    out = {k: 0 for k in CODE}
    for k, ch in zip(CODE, code):
        out[k] = _DIGITS.find(ch) if ch in _DIGITS else 0
    return out


def face(a) -> str:
    """The face as shown, packed: the same code for the same face, and all the painter needs."""
    return encode(shown(a))


def skin(origin, tone, ruddy=2) -> tuple:
    """The colour of his skin: somewhere in his people's range, a little pinker or sallower."""
    o = ORIGINS[ORIGIN_KEYS[origin] if isinstance(origin, int) else origin]
    lo, hi = o["skin"]
    t = tone / 9.0
    r, g, b = (lo[i] + (hi[i] - lo[i]) * t for i in range(3))
    k = (ruddy - 2) * 3.0
    return (int(max(0, min(255, r + k))), int(max(0, min(255, g - k * 0.6))), int(max(0, min(255, b - k))))


def hair_colour(hair, grey=0) -> tuple:
    c = HAIR[hair % len(HAIR)]
    t = (0.0, 0.3, 0.62, 0.9)[max(0, min(3, grey))]
    return tuple(int(c[i] + ((168, 166, 160)[i] - c[i]) * t) for i in range(3))


# ============================================================================ today: beard, dirt, how he is
def _hours(game, a, rec) -> float:
    """How long he has been in the line: this battle's hours, and - for an old hand - the days before it."""
    h = getattr(game, "clock", 0) / 3600.0 if game is not None else 0.0
    traits = getattr(a, "traits", ())
    return h + (36.0 if "veteran" in traits else 0.0 if "green" in traits else rec["shaved"] * 2.0)


def stubble(game, a) -> int:
    """0 shaved this morning .. 3 a week's growth."""
    if getattr(a, "female", False):
        return 0
    rec = of(a)
    h = _hours(game, a, rec) + rec["shaved"] * 2.5
    last = a.ai.get("shaved") if isinstance(getattr(a, "ai", None), dict) else None
    if last is not None and game is not None:
        h = (game.clock - last) / 3600.0
    days = h / 24.0 * (0.5, 0.8, 1.1, 1.5)[rec["growth"]]
    return 0 if days < 0.75 else 1 if days < 1.9 else 2 if days < 4.0 else 3


def state(game, a) -> list:
    """What shows on him now, as the painter's flags: dead, down, blood, bandage (headband: round his head),
    burn, soot, pale, eyes (shut), medic - and tired, pain, fear, dirt1/dirt2, stub1..stub3."""
    b = a.body
    f = []
    worst = min(b.hp[k] / max(1, b.max[k]) for k in b.hp)
    if b.dead:
        f.append("dead")
    elif a.downed:
        f.append("down")
    if worst < 0.75:
        f.append("blood")
    if any(b.part_bleeding(k) in ("bandaged", "tourniquet") for k in b.hp):
        f.append("bandage")
        if b.part_bleeding("head") == "bandaged":
            f.append("headband")
    if b.burning:
        f += ["burn", "soot"]
    if getattr(b, "temp", 37.0) < 35.8 or b.__dict__.get("shock", 0.0) > 60:
        f.append("pale")
    ai = a.ai if isinstance(getattr(a, "ai", None), dict) else {}
    if ai.get("sleeping") is not None:
        f.append("eyes")
    if a.has_tool("brassard"):
        f.append("medic")
    if not b.dead:
        if getattr(a, "fatigue", 0.0) > 65 or ai.get("sleep_debt", 0.0) > 60:
            f.append("tired")
        if b.effective_pain() > 60:
            f.append("pain")
        elif getattr(a, "suppression", 0.0) > 60 or a.state == "fled" or getattr(a, "morale", 60.0) < 18:
            f.append("fear")
    rec = of(a)
    h = _hours(game, a, rec)
    if h >= 12:
        f.append("dirt2" if h >= 40 else "dirt1")
    s = stubble(game, a)
    if s:
        f.append(f"stub{s}")
    return f


def headgear(a) -> str:
    """What is on his head, in the painter's words (icons.HELMET), or 'bare'."""
    from .icons import HELMET
    try:
        head = a.invent.slots.get("head")
    except Exception:
        return "bare"
    if head is None:
        rec = of(a)
        return "turban" if not getattr(a, "female", False) and _sikh(rec, a.nation, rec["name"] if "name" in rec else a.name) else "bare"
    return HELMET.get(head.tid, "cap" if "cap" in head.tid or "beret" in head.tid else "m1")


def fallen(game, corpse):
    """The man a body was (the dead stay on the game's roll), or None."""
    who = (corpse.data or {}).get("id")
    if who is None:
        return None
    return next((a for a in game.actors if a.id == who and not a.alive), None)


def portrait(game, a, side="", flags=None) -> str:
    """The key of his picture (icons.pic): his face, what he wears on his head, and how he is."""
    flags = state(game, a) if flags is None else flags
    cloth = "civilian" if a.ai.get("civilian") else a.nation                     # (no uniform on a farmer)
    return f"face|{face(a)}|{cloth}|{headgear(a)}|{','.join(flags)}|{side}"


def chosen(v, nation, role="rifleman") -> str:
    """The creator's man as far as he's been chosen (ui.CreatorState.v): the key of the face he will have."""
    name = (v.get("name") or "").strip()
    fem = v.get("female")
    if fem is None:
        fem = v.get("sex") in ("female", "woman", "f")        # (the creator's own row: a name decides nothing)
    unit = v.get("unit") if v.get("unit") in UNIT_ORIGIN else ""
    return preview(v["face"], nation, name, fem, role, 28 if role in OFFICERS else 22, unit=unit)


def preview(seed, nation, name="", female=False, role="rifleman", age=22, hat=None, unit="") -> str:
    """The key of a face not yet anyone's (the creator): what this number would draw for this name."""
    from .icons import NATION_HELMET
    rec = roll(int(seed), nation, name, unit)
    rec["name"] = name
    if hat is None:
        hat = "tank" if role == "tank_crew" else "peaked" if role in ("officer", "intel", "politruk", "surgeon") else \
            "cap" if role in ("agent", "partisan") else NATION_HELMET.get(nation, "m1")
    return f"face|{encode(shown(rec, nation, role, female, age))}|{nation}|{hat}||own"


# ============================================================================ the figure on the map
def figure(a, bare=False) -> int:
    """What of him shows at the size of a man on the map, as one small number: the tone of his skin, his build,
    and - bareheaded, or a woman's under her cap - his hair.  A handful of each, so a company shares sprites."""
    fem = bool(getattr(a, "female", False))
    got = a.__dict__.get("_looks_fig")
    if got is None or got[0] != fem:
        rec = of(a)
        s = skin(rec["origin"], rec["tone"], rec["ruddy"])
        tone = min(range(len(FIG_SKINS)), key=lambda i: sum((FIG_SKINS[i][k] - s[k]) ** 2 for k in range(3)))
        hair = 0 if rec["hair"] <= 1 else 1 if rec["hair"] in (2, 3, 6) else 2
        got = a.__dict__["_looks_fig"] = (fem, tone + 8 * _frame(a) + (200 if fem else 0), 40 * (1 + hair))
    return got[1] + (got[2] if bare or fem else 0)


def typical_skin(nation) -> tuple:
    """The skin of nobody in particular in this army (the crew nobody named, a figure before it is anyone)."""
    return skin(NATION_ORIGINS.get(nation, (("north", 1),))[0][0], 4)


def typical(nation) -> int:
    """... and the figure's number for him."""
    s = typical_skin(nation)
    return min(range(len(FIG_SKINS)), key=lambda i: sum((FIG_SKINS[i][k] - s[k]) ** 2 for k in range(3)))


def figure_parts(code) -> tuple:
    """(skin, (taller, broader), hair colour or None, long hair) for a figure's number."""
    code = int(code)
    fem, code = divmod(code, 200)
    hair, code = divmod(code, 40)
    frame, tone = divmod(code, 8)
    return (FIG_SKINS[tone % len(FIG_SKINS)], FIG_BUILD[frame % len(FIG_BUILD)],
            FIG_HAIR[hair - 1] if hair else None, bool(fem))
