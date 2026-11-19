"""Who is a woman.

Decided once, when a person is made, by a roll against where women served (data/women.py: the army, the
job, the post or unit, the year) - never read off a name.  The roll is the person's own (seeded like
people.life), so making an army takes nothing from the battle's dice.  A woman gets a woman's name with
it, and her surname agrees where the language makes it (Ivanova, Kowalska).

enlist() is the roll (spawn.make_soldier calls it before anything else is drawn of her); make_woman and
make_man are for the few who are told (a women's regiment, an NKVD detachment, the creator's choice).
civilian() is the same for the people who live there.  Also here: English written of a man as it reads of
her (about), the forms a woman's own words take in Russian and Polish (spoken, plain), and whose voice
answers on the radio (on_the_net).
"""
from __future__ import annotations

import random
import re
import zlib

from .data import women as W
from .data.nations import NATIONS, feminine_surname, random_name


def _rng(a, tag) -> random.Random:
    return random.Random(zlib.crc32(f"{a.id}:{a.name}:{a.nation}:{tag}".encode()))


def surname(nation: str, last: str, female: bool = True) -> str:
    """A surname as a woman bears it: Ivanov, Ivanova; Kowalski, Kowalska."""
    if not female:
        return last
    if nation == "ussr":
        return feminine_surname(last)
    if nation == "poland" and last.endswith(("ski", "cki", "dzki")):
        return last[:-1] + "a"
    return last


def name(rng, nation: str, last: str | None = None) -> str:
    """A woman's name (with this surname, if she has one already)."""
    first = rng.choice(W.FIRST.get(nation) or W.FIRST["usa"])
    return f"{first} {surname(nation, last or rng.choice(NATIONS[nation]['last']))}"


def _forget(a) -> None:
    """What was worked out of her before she was who she is."""
    d = a.__dict__
    for k in ("physique", "life", "_spd"):
        d.pop(k, None)


def make_woman(a, rng=None) -> None:
    """She is one, and named as one.  (A name the player typed is the player's: `keep_name` on her.)"""
    if a.female:
        return
    a.female = True
    if not a.__dict__.get("keep_name"):
        a.name = name(rng or _rng(a, "name"), a.nation, a.last_name)
    _forget(a)


def make_man(a, rng=None) -> None:
    if not a.female:
        return
    a.female = False
    if not a.__dict__.get("keep_name"):
        a.name = random_name(rng or _rng(a, "name"), a.nation)
    for k in ("school", "title", "auxiliary"):
        a.ai.pop(k, None)
    _forget(a)


def enlist(a, year: float, post: str | None = None, woman: bool | None = None) -> bool:
    """A new soldier: is this one a woman?  By where women served, that year, in that job or at that post
    (or as told: `woman` True or False, for the one person whose sex was chosen and not rolled)."""
    if woman is None:
        s = W.share(a.nation, a.role, year, post)
        woman = s > 0 and (s >= 1 or _rng(a, "sex").random() < s)
    if woman:
        make_woman(a)
    return a.female


def schooled(a, year: float) -> None:
    """A Red Army woman with a sniper's rifle, once the Central Women's Sniper Training School was passing out
    classes, is one of its graduates: the school's floors under her skills (skills.UNIT_SKILLS), for the
    selection and the course.  Before it, she learned where the men did."""
    if not (a.female and a.role == "sniper" and a.nation == "ussr" and year >= W.SCHOOL):
        return
    from .skills import UNIT_SKILLS
    rng = _rng(a, "school")
    s = a.skills
    for k, floor in UNIT_SKILLS["women_snipers"].items():
        s[k] = round(min(10.0, max(s.get(k, 0.0), floor + rng.uniform(-0.4, 0.6))), 1)
    a.ai["school"] = "women_snipers"


def posted(a, unit: str) -> None:
    """Sent to a special unit after she was made: all women in some, none at all in others."""
    if W.women_only(unit):
        make_woman(a)
    elif unit in W.MEN_ONLY:
        make_man(a)


def nurse(a) -> None:
    """A woman at an aid station or a hospital of an army that had no women orderlies: a nursing sister."""
    if not (a.female and a.role == "medic" and a.nation in W.NURSE):
        return
    from .data import ranks as R
    a.ai["title"], officer = W.NURSE[a.nation]
    if officer:
        a.rank = R.LT2                     # (a sister ranked with the subalterns, whatever she was paid)
    else:
        a.rank = 0
        a.ai["auxiliary"] = True           # (no soldier, and no rank to call her by: Actor.full_name)
    w = a.weapon
    if w is not None and w.t.kind == "gun":
        a.remove_item(w)                   # (and carried no rifle)


def undercover(a, cover: str) -> None:
    """An agent in civilian clothes behind the other side's lines: a woman as often as her service sent one,
    under a name of the country she is passing in."""
    s = W.AGENTS.get(a.nation, 0.0)
    if s > 0 and _rng(a, "sex").random() < s:
        a.female = True
        a.name = name(_rng(a, "name"), cover, a.last_name)
        _forget(a)


def civilian(rng, nation: str, job: str | None = None, his: str | None = None) -> tuple:
    """(female, name) for someone who lives here: half of them women, and more of the nurses.
    his: the man's name already drawn for this one, kept if a man it is."""
    female = rng.random() < W.CIVILIAN_JOBS.get(job, W.CIVILIAN)
    return female, (name(rng, nation) if female else his or random_name(rng, nation))


# ---------------------------------------------------------------- the one who chose
def _unit(game):
    from .data.special import SPECIAL
    unit = (getattr(game, "setup", None) or {}).get("unit")
    return unit if isinstance(unit, str) and unit in SPECIAL else None


def asked(game, nation: str, role: str):
    """What the creator asked for, where it could be had: True a woman, False a man, None for the army's own
    dice.  (A women's regiment is an answer in itself.)"""
    su = getattr(game, "setup", None) or {}
    unit = _unit(game)
    if unit and W.women_only(unit):
        from .data.special import eligible
        if eligible(unit, nation, game.year, getattr(game, "theatre_id", None), su.get("service") or "army"):
            return True
        unit = None
    want = su.get("sex")
    if want == "woman":
        return W.open_to_women(nation, role, game.year, unit)
    if want == "man":
        return False
    return None


def refused(game, p) -> str | None:
    """A line for the briefing when the player asked to be a woman where no woman served."""
    if (getattr(game, "setup", None) or {}).get("sex") == "woman" and not p.female:
        return (f"(No woman served as {p.role_name.lower()} with the {NATIONS[p.nation]['army']} there and then: "
                f"you go as a man.)")
    return None


def roles_open(nation: str, year: float, roles) -> dict:
    """Which of these jobs a woman could have held in that army that year, and how many of each were women."""
    return {r: W.share(nation, r, year) for r in roles if W.open_to_women(nation, r, year)}


# ---------------------------------------------------------------- what is written of her
_HE = re.compile(r"\b(himself|Himself|he|He|him|Him|his|His)\b")
_SHE = {"himself": "herself", "Himself": "Herself", "he": "she", "He": "She", "him": "her", "Him": "Her",
        "his": "her", "His": "Her"}


def about(a, text):
    """An English sentence written of one man, as it reads of this person: he and his become she and her.
    (For the lines that were written before anyone asked - a new line should use a.he, a.his, a.him.)"""
    if not text or not getattr(a, "female", False):
        return text
    return _HE.sub(lambda m: _SHE[m.group(1)], text)


def her(text):
    """The English of a line that is about one person and nobody else, said of a woman."""
    return _HE.sub(lambda m: _SHE[m.group(1)], text) if text else text


# ---------------------------------------------------------------- what is said of her
def _tables():
    """The line tables enter the woman's forms as they load (data.women.enter): see that they have."""
    from .data import chatter, lines, phrases  # noqa: F401
    return W


def of_her(of, lg: str, line):
    """A line from the tables as it is said of this person: 'After him!' - 'After her!', 'On ranen!' -
    'Ona ranena!'.  Only the lines written both ways change (data/women.py: OF_HER).  of: the person, or
    True where the caller has only been told that she is one."""
    if not line or not (of is True or getattr(of, "female", False)):
        return line
    return _tables().of_her(lg, line)


def gloss(lg: str, line, en, woman=True):
    """The English beside a table line, when the line was said of a woman."""
    if not woman or not en:
        return en
    w = _tables()
    hit = w.HER_EN.get(lg, {}).get(line)
    if hit is None:
        hit = w.OF_HER.get("en", {}).get(en)
    if hit is None and line in w.OF_HER.get(lg, {}):
        hit = her(en)
    return hit if hit is not None else en


# ---------------------------------------------------------------- her own words
_HERS: dict = {}
_BLANK = re.compile(r"\{(\w+)\}")


def _hers(lg: str):
    """(line -> the line as a woman says it, the same for lines with blanks in them: pattern -> form)."""
    hit = _HERS.get(lg)
    if hit is None:
        table = _tables().SPOKEN.get(lg, {})
        forms = []
        for line, form in table.items():
            if "{" in line:
                pat = re.escape(line)
                for nm in dict.fromkeys(_BLANK.findall(line)):
                    pat = pat.replace(re.escape("{" + nm + "}"), f"(?P<{nm}>.+?)", 1)
                    pat = pat.replace(re.escape("{" + nm + "}"), f"(?P={nm})")
                try:
                    forms.append((re.compile(pat + r"\Z"), form))
                except re.error:
                    pass
        hit = _HERS[lg] = (table, forms)
    return hit


def spoken(a, text):
    """The line as a woman says it, where her language marks the speaker (Ranen! - Ranena!)."""
    if not text or not getattr(a, "female", False):
        return text
    from .data.phrases import lang
    table, forms = _hers(lang(a.nation))
    hit = table.get(text)
    if hit is None:
        for pat, form in forms:
            m = pat.match(text)
            if m:
                try:
                    return form.format(**m.groupdict())
                except (KeyError, IndexError, ValueError):
                    break
    return hit if hit is not None else text


_PLAIN: dict = {}


def plain(lg: str, text):
    """The same line as the phrase tables have it (for looking up what it means)."""
    back = _PLAIN.get(lg)
    if back is None:
        w = _tables()
        back = {f: m for m, f in w.OF_HER.get(lg, {}).items()}
        for m, f in w.SPOKEN.get(lg, {}).items():
            back.setdefault(f, back.get(m, m))         # (said by a woman, of a woman: back to his of him)
        _PLAIN[lg] = back
    return back.get(text, text)


# ---------------------------------------------------------------- the voice on the radio
def on_the_net(game, who: str, text: str = "") -> bool:
    """Is the voice at the other end a woman's?  A women's regiment answering for itself; else the share of
    women among that army's signallers that year (the same voice every time for the same station)."""
    p = game.player
    if p is None:
        return False
    if W.womens_regiment(text):
        return True
    s = W.share(p.nation, "radioman", game.year, "net")
    if s <= 0:
        return False
    seed = f"{getattr(game, 'seed', 0)}:{p.nation}:{who}"
    return random.Random(zlib.crc32(seed.encode())).random() < s
