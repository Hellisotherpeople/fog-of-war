"""Women where they served (women.py, data/women.py), and every person a body of their own (physique.py)."""
import os
import random
import re
import statistics
import sys
import tempfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("FOW_HOME", tempfile.mkdtemp(prefix="fow_home_"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from fow import physique, women  # noqa: E402
from fow.combat import dispersion, recoil_per_round  # noqa: E402
from fow.constants import ALLIES  # noqa: E402
from fow.data import women as W  # noqa: E402
from fow.data.nations import NATIONS  # noqa: E402
from fow.data.special import SPECIAL  # noqa: E402
from fow.entities import Actor  # noqa: E402
from fow.game import Game  # noqa: E402
from fow.spawn import apply_special, make_soldier, make_squad  # noqa: E402

HE = re.compile(r"\b(he|his|him|himself)\b", re.I)


@pytest.fixture(scope="module")
def kursk():
    return Game("kursk43", "ussr", seed=11, setup={"battlefield": "standard", "seamless": False})


@pytest.fixture(scope="module")
def bocage():
    return Game("bocage44", "usa", seed=7, setup={"battlefield": "standard", "seamless": False})


def _at(game, year):
    """The same battle in another year (the share of women in a job is by the year)."""
    class Then:
        def __enter__(self):
            self.was, game.year = game.year, year

        def __exit__(self, *exc):
            game.year = self.was
    return Then()


def test_women_are_in_the_red_armys_line_and_in_nobody_elses(kursk, bocage):
    # the jobs the Red Army gave women have a real share of them; a rifle section's riflemen are men
    medics = [make_soldier(kursk, "ussr", "medic") for _ in range(300)]
    rifles = [make_soldier(kursk, "ussr", "rifleman") for _ in range(300)]
    assert 0.25 < sum(a.female for a in medics) / len(medics) < 0.55
    assert not any(a.female for a in rifles)
    # no other army of these battles put a woman in a section, a gun pit or a tank
    for nat in ("usa", "uk", "germany", "japan"):
        for role in ("medic", "sniper", "radioman", "rifleman", "tank_crew"):
            assert not any(make_soldier(bocage, nat, role).female for _ in range(40)), (nat, role)
    # the blocking detachments and the penal companies took none, whoever was in the squad before
    for unit in ("nkvd", "penal"):
        for _ in range(12):
            sq = make_squad(kursk, ALLIES, "ussr", "rifle", 20, 20, place_members=False)
            for m in sq.members + [make_soldier(kursk, "ussr", "medic") for _ in range(6)]:
                apply_special(kursk, m, unit)
                assert not m.female and m.name.split()[0] in NATIONS["ussr"]["first"], (unit, m.name)


def test_the_women_snipers_come_with_the_school_and_are_good_because_of_it(kursk):
    # a handful before the school, then a few in a hundred: two thousand graduates among the Red Army's
    # hundreds of thousands of snipers were never one in eight (a section of them is the special unit)
    early, mid, late = (W.share("ussr", "sniper", y) for y in (1942.8, 1943.8, 1944.5))
    assert 0 < early < mid < late <= 0.03 and SPECIAL["women_snipers"]["years"][0] == W.SCHOOL
    with _at(kursk, 1942.8):
        before = [make_soldier(kursk, "ussr", "sniper") for _ in range(400)]
        many = [make_soldier(kursk, "ussr", "sniper", woman=True) for _ in range(25)]
    with _at(kursk, 1944.5):
        after = [make_soldier(kursk, "ussr", "sniper") for _ in range(400)]
        grads = [make_soldier(kursk, "ussr", "sniper", woman=True) for _ in range(25)]
    assert sum(a.female for a in before) <= sum(a.female for a in after) + 6 and sum(a.female for a in after) < 24
    # a graduate has the school's floors under her; the few before it learned where the men did, and it
    # shows: whatever the school gave, it was not being a woman
    marks = lambda people: statistics.mean(a.skills["marksmanship"] for a in people)     # noqa: E731
    men = [a for a in after if not a.female]
    assert all(a.female and a.ai.get("school") for a in grads) and not any(a.ai.get("school") for a in before + many + men)
    assert marks(grads) > marks(men) + 0.15
    assert abs(marks(many) - marks([a for a in before if not a.female])) < 0.5


def test_a_strong_person_carries_more_than_a_weak_one_whatever_the_sex():
    def people(female, n=600, **kw):
        out = []
        for i in range(n):
            a = Actor("ussr", "rifleman", 1, f"Test {i}")
            a.female = female
            a.traits.update(kw.get("traits", ()))
            out.append(a)
        return out
    men, wom = people(False), people(True)
    ms, ws = [a.physique["strength"] for a in men], [a.physique["strength"] for a in wom]
    # the averages are what the record says, and the two spreads overlap
    assert 0.9 < statistics.mean(ms) < 1.1 and 0.55 < statistics.mean(ws) / statistics.mean(ms) < 0.75
    assert max(ws) > min(ms) + 0.1
    assert 150 < statistics.mean(a.physique["height"] for a in wom) < 163 < \
        statistics.mean(a.physique["height"] for a in men) < 175
    # the load follows the body, not the sex: the strongest woman here out-carries the weakest man
    she = max(wom, key=lambda a: a.physique["carry"])
    he = min(men, key=lambda a: a.physique["carry"])
    assert physique.carry(she) > physique.carry(he) and physique.sprint_limit(she) > physique.sprint_limit(he)
    she.carried_weight = he.carried_weight = lambda: 24.5
    assert she.encumbrance() > he.encumbrance()
    # and a strong back is a body's too: the trait moves the same draw, and with it the load
    strong = people(False, traits=("strong",))
    assert statistics.mean(physique.carry(a) for a in strong) > statistics.mean(physique.carry(a) for a in men) + 1
    # the same person is the same body every time, and it is a plain record on them
    a = men[0]
    assert a.physique is a.physique and physique.draw(a) == a.physique
    assert {"height", "mass", "strength"} <= set(a.physique) and "physique" in a.__dict__


def test_the_aim_knows_nothing_of_who_is_behind_the_rifle(kursk):
    a = make_soldier(kursk, "ussr", "sniper")
    a.x, a.y = 30, 30
    w = a.weapon
    shots = {}
    for female in (False, True):
        a.female = female
        physique.settle(a)
        a.__dict__.pop("_eff", None)
        shots[female] = (dispersion(kursk, a, w, 60, 30), a.body.max.copy(), a.morale, dict(a.skills))
    assert shots[False] == shots[True]
    # what a body does change is how far the muzzle climbs between shots - by its strength, either sex
    small, big = dict(a.physique, upper=0.6, mass=50.0), dict(a.physique, upper=1.3, mass=75.0)
    for female in (False, True):
        a.female = female
        a.physique = small
        weak = recoil_per_round(a, w.t)
        a.physique = big
        assert recoil_per_round(a, w.t) < weak


def test_the_people_who_live_there_are_half_of_them_women_with_womens_names():
    rng = random.Random(5)
    for nat in NATIONS:
        folk = [women.civilian(rng, nat, rng.choice(("resident", "shopkeeper", "farm worker", "railway worker")))
                for _ in range(400)]
        share = sum(f for f, _ in folk) / len(folk)
        assert 0.35 < share < 0.6, (nat, share)
        for female, name in folk:
            hers = any(name.startswith(f + " ") for f in W.FIRST[nat])
            his = any(name.startswith(f + " ") for f in NATIONS[nat]["first"])
            assert hers == female and his != female, (nat, name)
        assert not set(W.FIRST[nat]) & set(NATIONS[nat]["first"])
    nurses = [women.civilian(rng, "france", "nurse")[0] for _ in range(300)]
    assert sum(nurses) > 240


def test_what_is_said_of_a_woman_says_she(kursk):
    from fow import people, prisoners
    a = next(m for m in (make_soldier(kursk, "ussr", "medic") for _ in range(60)) if m.female)
    lf = people.life(a)
    assert lf["partner"] in ("",) + tuple(W.MEN["ussr"])          # a husband or a young man, not a wife
    said = [prisoners.search(kursk, kursk.player, a)[1], prisoners.search(kursk, kursk.player, a)[1],
            women.about(a, "He lets go of his rifle. He's yours - search him."),
            f"{a.He} keeps {a.his} head down and looks after {a.himself}; you leave {a.him} to it."]
    a.kills = 9
    said.append(people.repute(kursk, a))
    for text in said:
        assert text and not HE.search(text), text
    # and of a man, he: the same lines are untouched
    b = make_soldier(kursk, "ussr", "rifleman")
    assert women.about(b, "He lets go of his rifle.") == "He lets go of his rifle." and b.he == "he"
    # her own words, where her language marks the speaker; and they still mean what his mean
    from fow.translate import english
    assert women.spoken(a, "Ranen!") != "Ranen!" and women.spoken(b, "Ranen!") == "Ranen!"
    assert english("ussr", women.spoken(a, "Ranen!")) == english("ussr", "Ranen!")


def test_the_creator_offers_a_woman_only_where_one_served():
    from fow.ui import CreatorState

    class App:
        settings = {}
        started = None

        def start_game(self, th, nat, role, setup):
            self.started = (th, nat, role, setup)

    def choices(**kw):
        c = CreatorState(App())
        c.v.update(kw)
        c._fixup("nation")
        return c, [o[1] for o in c.options("sex")]

    assert "woman" not in choices(side="axis", theatre="kursk43", nation="germany")[1]
    assert "woman" not in choices(side="allies", theatre="kursk43", nation="ussr", role="rifleman")[1]
    assert "woman" not in choices(side="allies", theatre="kursk43", nation="ussr", role="medic", unit="nkvd")[1]
    assert choices(side="allies", theatre="kursk43", nation="ussr", unit="women_snipers")[1] == ["woman"]
    c, opts = choices(side="allies", theatre="kursk43", nation="ussr")
    assert "woman" in opts and "sex" in [r[0] for r in c.ROWS]
    c.v["sex"] = "woman"
    for seed in range(2):
        c.start()
        th, nat, role, setup = c.app.started
        assert W.open_to_women(nat, role, 1943.5)            # the army's choice is a job it gave women
        p = Game(th, nat, role=role, seed=seed, setup=dict(setup, battlefield="standard", seamless=False)).player
        assert p.female and p.name.split()[0] in W.FIRST["ussr"]
    # a typed name is only a name: it makes nobody a woman, and unmakes nobody
    p = Game("bocage44", "usa", role="rifleman", seed=3,
             setup=dict(name="Lyudmila Pavlichenko", battlefield="standard", seamless=False)).player
    assert p.name == "Lyudmila Pavlichenko" and not p.female
    p = Game("kursk43", "ussr", role="medic", seed=3,
             setup=dict(name="Ivan Ivanov", sex="woman", battlefield="standard", seamless=False)).player
    assert p.name == "Ivan Ivanov" and p.female


def test_the_tables_name_units_and_jobs_that_exist():
    from fow.data.roles import ROLES
    from fow.skills import UNIT_SKILLS
    # (a floor under a unit nobody is in is no floor: every one is a unit a man can be sent to)
    assert {"brandenburger", "chindit", "women_snipers", "soe", "folgore"} <= set(UNIT_SKILLS) <= set(SPECIAL)
    assert W.MEN_ONLY <= set(SPECIAL) and all(W.women_only(u) for u in ("night_witches", "women_snipers"))
    for table in (W.LINE, *({n: {r: s for jobs in posts.values() for r, s in jobs.items() if r != "*"}}
                            for n, posts in W.POSTS.items())):
        for nat, jobs in table.items():
            assert nat in NATIONS and set(jobs) <= set(ROLES), (nat, set(jobs) - set(ROLES))
    # the three regiments, by their numbers and their dates
    assert W.regiment("po2", 1942.6, 0.0).startswith("588th") and W.regiment("po2", 1943.5, 0.0).startswith("46th")
    assert W.regiment("po2", 1942.0, 0.0) is None and W.regiment("po2", 1943.5, 0.99) is None
    assert W.regiment("pe2", 1944.0, 0.0).startswith("125th") and W.regiment("il2", 1944.0, 0.0) is None


# ---------------------------------------------------------------- what is said of her, and what she says
def _said_of(kursk, nation, key, her, n=30):
    """The English of what a soldier of that army says of somebody under `key` (comrades.speak), n times."""
    from fow import comrades, speechdir
    speechdir.attend(kursk)
    p, was = kursk.player, kursk.turn
    a = make_soldier(kursk, nation, "rifleman")
    a.x, a.y = p.x + 1, p.y
    out = set()
    try:
        for _ in range(n):
            kursk.turn += 400                               # (long enough that he will say it again)
            out.add(comrades.speak(kursk, a, key, "talk", her=her, name="Petrova", nick="Lynx"))
    finally:
        kursk.turn, speechdir.CURRENT = was, None
    return out - {None}


def test_a_line_about_one_person_is_said_of_a_woman_as_of_a_woman(kursk):
    from fow import people
    from fow.data.chatter import C
    from fow.data.lines import X
    from fow.data.phrases import P, lang, phrase
    from fow.translate import english
    # the tables themselves hold no marks: a line is what it always was, and its woman's form is put by
    lines = [x for t in X.values() for lst in t.values() for x in lst] + \
        [x for t in (P, C) for by in t.values() for lst in by.values() for x in lst]
    assert not any("|" in x or "<" in x for x in lines)
    assert all(sum(len(d) for d in t.values()) > 150 for t in (W.OF_HER, W.HER_EN, W.SPOKEN))
    for table in (W.OF_HER, W.SPOKEN):
        for lg, forms in table.items():
            for his, hers in forms.items():
                assert his != hers and "|" not in hers and "{" not in hers.replace("{name}", "").replace(
                    "{nick}", "").replace("{n}", "").replace("{sweet}", ""), (lg, his, hers)
    # of a man the line as it stands, of a woman hers - in any army's mouth, and in the English beside it
    for nation in ("usa", "ussr", "germany", "poland", "finland", "japan"):
        for key in ("c_rally", "c_shame", "c_shirk", "c_wont"):
            his, hers = _said_of(kursk, nation, key, False), _said_of(kursk, nation, key, True)
            assert his and hers, (nation, key)
            assert any(HE.search(x) for x in his), (nation, key, his)
            assert not any(HE.search(x) for x in hers), (nation, key, hers)
    she = make_soldier(kursk, "ussr", "medic", woman=True)
    he = make_soldier(kursk, "ussr", "rifleman")
    for teller in (he, make_soldier(kursk, "usa", "rifleman"), make_soldier(kursk, "france", "partisan")):
        for table, key in ((people.ABOUT_LEADER, "about_leader_fine"), (people.ABOUT_LEADER, "about_leader_drunk"),
                           (people.REPUTE, "repute_leader"), (people.REPUTE, "repute_dud")):
            hers, his = (people._line(teller, table, key, of=who, n="He") for who in (she, he))
            lg, raw = lang(teller.nation), women.plain(lang(teller.nation), hers.replace("He", "{n}"))
            en = hers.replace("He", "", 1) if lg == "en" else women.gloss(lg, raw, english(teller.nation, raw))
            assert en and not HE.search(en.replace("{n}", "")), (key, hers, en)      # (He is the leader's name)
            assert his == people._line(teller, table, key, n="He")          # (and a man's is untouched)
    for key in ("t_help", "t_evac", "t_rally", "murder"):
        for nation in ("usa", "ussr", "poland"):
            his, hers = phrase(random.Random(3), nation, key), phrase(random.Random(3), nation, key, her=True)
            assert his != hers and hers == women.of_her(she, lang(nation), his), (nation, key)
            assert not HE.search(english(nation, hers) or hers), (nation, hers)
    # a line with no mark in it is nobody's but its own
    for nation, line in (("usa", "Contact front!"), ("ussr", "Granata!"), ("germany", "Handgranate!")):
        assert women.of_her(she, lang(nation), line) == line and women.spoken(she, line) == line
    assert W.share("ussr", "medic", 1943.5, W.AFLOAT) == 0 < W.share("ussr", "medic", 1943.5)


def test_a_woman_says_it_her_own_way_and_has_somebody_at_home(kursk):
    from fow import flavor, people, speechdir
    from fow.entities import Item
    from fow.translate import english
    she = make_soldier(kursk, "ussr", "medic", woman=True)
    he = make_soldier(kursk, "ussr", "medic", woman=False)
    # the past tense and the short adjective are hers, in every line that has them; and mean what his mean
    for nation, lg in (("ussr", "ru"), ("poland", "pl"), ("france", "fr"), ("italy", "it")):
        a = Actor(nation, "medic", 1, "Test One")
        a.female = True
        b = Actor(nation, "medic", 1, "Test Two")
        assert len(W.SPOKEN[lg]) >= 10
        for his, hers in W.SPOKEN[lg].items():
            assert women.spoken(a, his) == hers and women.spoken(b, his) == his and women.plain(lg, hers) != hers
            if english(nation, his):
                assert english(nation, hers, True), (lg, hers)
    she.say("Zhivoy! Tol'ko zadelo!", kursk.turn)
    he.say("Zhivoy! Tol'ko zadelo!", kursk.turn)
    assert she.shout[0].startswith("Zhivaya!") and he.shout[0].startswith("Zhivoy!")
    # a line with a blank in it, filled, is still hers
    assert women.spoken(she, "Ivanov lezhit i ne vstayot. Ya proboval.").endswith("Ya probovala.")
    # somebody at home: a husband or a young man, his letters and his picture, said the way she would say it
    while not people.life(she)["partner"]:
        she = make_soldier(kursk, "ussr", "medic", woman=True)
    man = people.life(she)["partner"]
    assert man in W.MEN["ussr"] and speechdir.field(speechdir.of(kursk), kursk, she, "sweet", {}) == man
    speechdir.CURRENT = None
    assert women.spoken(she, f"Eto moya {man}.") == f"Eto moy {man}." and english("ussr", f"Eto moy {man}.", True)
    nurse = Actor("usa", "medic", 1, "Mary Test")
    nurse.female = True
    assert women.spoken(nurse, "That's my Bill. Ain't she something?") == "That's my Bill. Ain't he something?"
    assert "husband" in english("ussr", women.spoken(she, "Otpishite... zhene... adres v knizhke..."), True)
    for _ in range(12):
        photo = Item("photo")
        flavor.stamp(kursk, photo, she)
        assert "young woman" not in photo.data["text"] and "girl" not in photo.data["text"].split(".")[0]
