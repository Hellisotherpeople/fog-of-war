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
    with _at(kursk, 1942.8):
        before = [make_soldier(kursk, "ussr", "sniper") for _ in range(400)]
    with _at(kursk, 1944.5):
        after = [make_soldier(kursk, "ussr", "sniper") for _ in range(400)]
    early, late = sum(a.female for a in before) / 400, sum(a.female for a in after) / 400
    assert early < 0.06 < late < 0.25                    # a handful, then a real share
    # a graduate has the school's floors under her; the few before it learned where the men did, and it
    # shows: whatever the school gave, it was not being a woman
    marks = lambda people: statistics.mean(a.skills["marksmanship"] for a in people)     # noqa: E731
    grads = [a for a in after if a.female]
    men = [a for a in after if not a.female]
    assert all(a.ai.get("school") for a in grads) and not any(a.ai.get("school") for a in before + men)
    assert marks(grads) > marks(men) + 0.15
    many = []
    with _at(kursk, 1942.8):
        while len(many) < 25:
            a = make_soldier(kursk, "ussr", "sniper")
            if a.female:
                many.append(a)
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
    # (a floor under a unit nobody is in is no floor: these three were, or would have been, misnamed)
    assert {"brandenburger", "chindit", "women_snipers"} <= set(UNIT_SKILLS) & set(SPECIAL)
    assert W.MEN_ONLY <= set(SPECIAL) and all(W.women_only(u) for u in ("night_witches", "women_snipers"))
    for table in (W.LINE, *({n: {r: s for jobs in posts.values() for r, s in jobs.items() if r != "*"}}
                            for n, posts in W.POSTS.items())):
        for nat, jobs in table.items():
            assert nat in NATIONS and set(jobs) <= set(ROLES), (nat, set(jobs) - set(ROLES))
    # the three regiments, by their numbers and their dates
    assert W.regiment("po2", 1942.6, 0.0).startswith("588th") and W.regiment("po2", 1943.5, 0.0).startswith("46th")
    assert W.regiment("po2", 1942.0, 0.0) is None and W.regiment("po2", 1943.5, 0.99) is None
    assert W.regiment("pe2", 1944.0, 0.0).startswith("125th") and W.regiment("il2", 1944.0, 0.0) is None
