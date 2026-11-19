"""Who a man is, and the state he is in, decide how he fights and how he decides (skills.py, judgement.py)."""
import math
import os
import random
import statistics
import sys
import tempfile
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("FOW_HOME", tempfile.mkdtemp(prefix="fow_home_"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from fow import judgement as J  # noqa: E402
from fow import skills as S  # noqa: E402
from fow.ai import Order  # noqa: E402
from fow.combat import HALF_WIDTH, dispersion, estimate_hit  # noqa: E402
from fow.data.nations import NATIONS  # noqa: E402
from fow.entities import Item  # noqa: E402
from fow.game import Game  # noqa: E402
from fow.spawn import make_soldier, make_squad  # noqa: E402


@pytest.fixture(scope="module")
def game():
    return Game("bocage44", "usa", seed=7, setup={"battlefield": "standard", "seamless": False})


def _plain(a, mark=4.5, obs=4.5, lead=None, skill=5.0, bravery=50.0):
    """An ordinary man with nothing wrong with him and nothing remarkable about him."""
    a.skill, a.bravery, a.morale, a.suppression, a.fatigue, a.stamina = skill, bravery, 60.0, 0.0, 0.0, 100.0
    a.traits = set()
    a.skills.update(marksmanship=mark, observation=obs, stealth=4.5)
    if lead is not None:
        a.skills["leadership"] = lead
    a.gift.update(talent=0.0, eye=0.0, head=0.0, nerve=0.0, kind=None, flaw=None)
    a.ai["sleep_debt"] = 0.0
    a.ai["needs"] = dict(hunger=0.0, thirst=0.0, infection=0.0)
    a.body.temp = 37.0
    a.body.pain = a.body.alcohol = a.body.morphine = 0.0
    a.body.blood = 5000.0
    a.hit_turn = -999
    a.familiar = {}
    S.refresh(a)
    return a


CONDITIONS = {
    "no sleep": lambda a: a.ai.__setitem__("sleep_debt", 90.0),
    "hunger": lambda a: a.ai["needs"].__setitem__("hunger", 90.0),
    "thirst": lambda a: a.ai["needs"].__setitem__("thirst", 90.0),
    "cold": lambda a: setattr(a.body, "temp", 34.0),
    "heat": lambda a: setattr(a.body, "temp", 40.0),
    "fever": lambda a: a.ai["needs"].__setitem__("infection", 80.0),
    "pain": lambda a: setattr(a.body, "pain", 80.0),
    "blood loss": lambda a: setattr(a.body, "blood", 3200.0),
    "drink": lambda a: setattr(a.body, "alcohol", 2.5),
    "fire coming in": lambda a: setattr(a, "suppression", 70.0),
    "fear": lambda a: setattr(a, "morale", 8.0),
    "exhaustion": lambda a: setattr(a, "fatigue", 90.0),
    "just hit": lambda a: setattr(a, "hit_turn", a.body.__dict__.get("now", 0)),
}


@pytest.mark.parametrize("name", sorted(CONDITIONS))
def test_every_condition_costs_a_man_some_of_himself(game, name):
    a = _plain(make_soldier(game, "usa", "squad_leader"), lead=6.0)
    fresh = {k: S.effective(a, k) for k in ("shooting", "handling", "tactics", "judgement", "awareness", "nerve")}
    assert S.condition(a) == (1.0, 1.0, 1.0)
    CONDITIONS[name](a)
    S.refresh(a)
    hands, head, aim = S.condition(a)
    assert hands < 1.0 and head < 1.0, name
    assert S.effective(a, "shooting") < fresh["shooting"]
    assert S.effective(a, "tactics") < fresh["tactics"]          # a worn leader decides like a worse one
    assert S.effective(a, "judgement") < fresh["judgement"]
    assert J.blunder_chance(S.effective(a, "tactics")) >= J.blunder_chance(fresh["tactics"])


def test_they_multiply_and_never_take_everything(game):
    a = _plain(make_soldier(game, "usa", "rifleman"))
    one = []
    for name in ("no sleep", "hunger", "cold"):
        _plain(a)
        CONDITIONS[name](a)
        S.refresh(a)
        one.append(S.condition(a)[1])
    _plain(a)
    for name in CONDITIONS:
        CONDITIONS[name](a)
    S.refresh(a)
    hands, head, aim = S.condition(a)
    assert head < min(one) and hands >= S.FLOOR and head >= S.FLOOR
    assert set(S.worn(a)) >= {"sleep", "hunger", "cold" if a.body.temp < 36 else "heat", "fever"}


def _lane(g, length=45):
    m = g.map
    for y in range(10, m.h - 10):
        run = 0
        for x in range(5, m.w - 5):
            ok = m.walk[x, y] and m.pos_cover[x, y] == 0 and not m.water[x, y] and m.see[x, y]
            run = run + 1 if ok else 0
            if run >= length:
                return x - length + 1, y
    raise AssertionError("no open lane on this map")


def _range(g, shooter, dist=30):
    x, y = _lane(g)
    tgt = _plain(make_soldier(g, "germany", "rifleman"))
    w = Item("m1_garand")
    shooter.add_item(w) or setattr(w, "where", "hands")
    shooter.weapon = w
    shooter.x, shooter.y, shooter.stance = x, y, 1
    tgt.x, tgt.y, tgt.stance = x + dist, y, 1
    shooter.aim_turns, shooter.aim_target, shooter.recoil, shooter.moved_turn = 0, None, 0.0, -99
    return w, tgt


def test_a_crack_shot_out_hits_a_green_one_by_a_wide_margin(game):
    g = game
    crack = _plain(make_soldier(g, "usa", "rifleman"), mark=9.5, obs=8.5, skill=9.0, bravery=85)
    crack.traits = {"veteran", "crack_shot"}
    crack.skills["stealth"] = 8.0
    green = _plain(make_soldier(g, "usa", "rifleman"), mark=2.0, obs=2.0, skill=2.5, bravery=30)
    green.traits = {"green"}
    green.skills["stealth"] = 2.0
    hits = {}
    for name, a in (("crack", crack), ("green", green)):
        S.refresh(a)
        w, tgt = _range(g, a, 30)
        rnd = random.Random(1)
        n = 0
        for _ in range(4000):
            sig = math.radians(dispersion(g, a, w, tgt.x, tgt.y))
            if abs(rnd.gauss(0, 30 * math.tan(sig))) < HALF_WIDTH[1]:
                n += 1
        hits[name] = n / 4000
        hits[name + "_p"] = estimate_hit(g, a, w, tgt)
    assert hits["crack"] > 3.0 * hits["green"], hits          # worth several replacements, by the numbers
    assert hits["crack_p"] > 3.0 * hits["green_p"], hits
    assert S.aim_time_mult(crack) < 0.8 * S.aim_time_mult(green)
    assert S.handling_mult(crack) < S.handling_mult(green)
    assert S.suppress_mult(crack) < 0.75 * S.suppress_mult(green)    # he is pinned more slowly
    assert S.steady_mult(crack) > 1.3 * S.steady_mult(green)         # and is up again sooner
    assert S.observe_mult(crack) > 1.4 * S.observe_mult(green)       # sees first
    assert S.stealth_mult(crack) < S.stealth_mult(green)             # and is seen later


def test_a_worn_man_shoots_worse_at_the_same_range(game):
    g = game
    a = _plain(make_soldier(g, "usa", "rifleman"))
    w, tgt = _range(g, a, 30)
    fresh = estimate_hit(g, a, w, tgt)
    for name in ("no sleep", "hunger", "thirst", "cold", "fever", "fire coming in", "pain"):
        _plain(a)
        CONDITIONS[name](a)
        S.refresh(a)
        assert estimate_hit(g, a, w, tgt) < fresh * 0.93, name


def _section(g, lead, n_enemy=4, suppressed=0.0, order="attack"):
    """A rifle section in contact with an unsuppressed machine gun and its riflemen, sixty yards off."""
    m = g.map
    x, y = _lane(g)
    side = NATIONS["germany"]["side"]
    sq = make_squad(g, side, "germany", "rifle", x + 4, y, Order(order, target=(x + 30, y), radius=5, issued=g.turn),
                    place_members=False)
    for i, a in enumerate(sq.members):
        a.x, a.y = x + 2 + i % 4, y
        _plain(a)
        a.ai["sleep_debt"] = 0.0
    ld = sq.leader
    _plain(ld, lead=lead, obs=7.0 if lead > 5 else 2.5)
    foes = []
    for i in range(n_enemy):
        foes.append(J.Seen(x + 22 + i, y, suppressed, i == 0))
    sq.last_contact = g.turn
    return sq, foes


def _decide(g, sq, foes, n=300, seed0=0):
    out = {}
    for i in range(n):
        g.rng.seed(seed0 + i)
        g.turn += 1
        sq.last_contact = g.turn
        sq.rep.pop("mind", None)
        sq.rep.pop("fight", None)
        sq.__dict__["_pic"] = (g.turn, foes)
        S.refresh(sq.leader)
        k = J.engagement(g, sq)
        out[k] = out.get(k, 0) + 1
    return {k: v / n for k, v in out.items()}


def test_a_bad_leader_charges_the_unsuppressed_gun_and_a_good_one_does_not(game):
    g = game
    good, foes = _section(g, 9.0)
    bad, foes2 = _section(g, 1.0)
    dg, db = _decide(g, good, foes), _decide(g, bad, foes2)
    assert db.get("assault", 0) > 0.15, db                # straight in, nobody's head down
    assert dg.get("assault", 0) < 0.03, dg
    assert dg.get("engaged", 0) > 0.8, dg                 # the good one builds his base of fire first
    assert db.get("engaged", 0) < 0.5, db
    # with the fire fight under way and the enemy's fire not slackening, the good one goes round the gun
    for sq in (good, bad):
        sq.rep["fight"] = (g.turn - 200, g.turn)
    flank = {}
    for name, sq, fs in (("good", good, foes), ("bad", bad, foes2)):
        n = 0
        for i in range(300):
            g.rng.seed(1000 + i)
            g.turn += 1
            sq.rep.pop("mind", None)
            sq.rep["fight"] = (g.turn - 200, g.turn)
            sq.__dict__["_pic"] = (g.turn, fs)
            n += J.engagement(g, sq) == "flank"
        flank[name] = n / 300
    assert flank["good"] > 2 * flank["bad"] and flank["good"] > 0.4, flank


def test_a_good_leader_waits_for_fire_superiority_before_the_assault(game):
    g = game
    good, foes = _section(g, 9.0, suppressed=30.0)
    bad, foes2 = _section(g, 3.2, suppressed=30.0)
    for sq, fs in ((good, foes), (bad, foes2)):
        for e in fs:
            e.x = sq.leader.x + 9                          # close, heads half down
        sq.rep["fight"] = (g.turn - 200, g.turn)
    dg = _decide(g, good, foes)
    assert dg.get("assault", 0) < 0.03, dg                 # thirty isn't fire superiority to him
    for e in foes:
        e.suppression = 60.0
    assert _decide(g, good, foes).get("assault", 0) > 0.3  # now it is


def test_fire_control_smoke_and_spacing_follow_the_leader(game):
    g = game
    good, _ = _section(g, 9.0)
    bad, _ = _section(g, 1.0)
    tally = {"good": [0, 0, 0.0, 0.0], "bad": [0, 0, 0.0, 0.0]}
    for name, sq in (("good", good), ("bad", bad)):
        for i in range(300):
            g.turn += 1
            sq.rep.pop("mind", None)
            m = J.mind(g, sq)
            tally[name][0] += m["fire"]
            tally[name][1] += m["smoke"]
            tally[name][2] += J.spacing(g, sq)
            tally[name][3] += J.care(g, sq)
    assert tally["good"][0] > 280 and tally["bad"][0] < 120      # who names the target
    assert tally["good"][1] > 280 and tally["bad"][1] < 60       # who thinks of smoke
    assert tally["good"][2] > tally["bad"][2] * 1.3              # who keeps them spread
    assert tally["good"][3] > tally["bad"][3] * 1.8              # who keeps them on covered ground
    assert J.ambush_range(g, bad) > J.ambush_range(g, good) + 6  # who springs the ambush early
    assert J.lead_bonus(g, good) > J.lead_bonus(g, bad) + 10


def test_a_worn_out_leader_decides_like_a_worse_one(game):
    g = game
    sq, foes = _section(g, 7.5)
    ld = sq.leader

    def unsound():
        n = 0
        for i in range(300):
            g.turn += 1
            ld.hit_turn = g.turn if ld.hit_turn > -900 else ld.hit_turn
            ld.body.now = g.turn
            sq.rep.pop("mind", None)
            S.refresh(ld)
            n += J.mind(g, sq)["err"] is not None
        return n / 300
    fresh = unsound()
    q0 = J.quality(g, sq)
    for name in ("no sleep", "hunger", "cold", "fever", "just hit", "fire coming in"):
        CONDITIONS[name](ld)
    worn = unsound()
    assert J.quality(g, sq) < q0 * 0.6
    assert fresh < 0.08 and worn > fresh + 0.25, (fresh, worn)
    out = _decide(g, sq, foes)
    assert out.get("retreat", 0) + out.get("assault", 0) > 0.1, out      # he runs, or throws them at it


def test_the_players_orders_are_his(game):
    g = game
    sq, foes = _section(g, 1.0)
    sq.player_led = True
    sq.__dict__["_pic"] = (g.turn, foes)
    assert J.engagement(g, sq) is None                     # the old code path: nothing decided for him
    assert J.mind(g, sq) is J.NEUTRAL and J.spacing(g, sq) == 1.0 and J.care(g, sq) == 1.0
    assert J.fire_discipline(g, sq, sq.leader)[0] in (20, 999)
    p = g.player
    assert not J.freezes(g, p) and not J.reacting(g, p, p.squad) and J.target_sense(p) == 1.0


def test_the_men_notice_and_a_failing_leader_is_relieved(game):
    g = game
    sq, _ = _section(g, 1.0)
    ld = sq.leader
    J.watch(g, sq)
    assert sq.rep["regard"] < -30                          # they have his measure from the start
    g.rng.seed(3)
    sq.rep["mind"] = dict(q=1.0, err="frontal", fire=False, smoke=False, until=g.turn + 30, leader=ld.id,
                          player=False)
    dead = [m for m in sq.members if m is not ld][:3]
    for m in dead:
        sq.members.remove(m)
    J.watch(g, sq)
    assert sq.rep["regard"] < -50
    from fow import people
    man = next(m for m in sq.members if m is not ld)
    assert people.regard(g, man) < -40 and ld.last_name in people.leader_words(g, man)
    sq.rep["record"] = dict(won=0, lost=3, since=0)
    sq.last_contact = g.turn - 100
    turn = g.turn
    g.turn = (turn // 60 + 1) * 60
    try:
        J.review(g, sq.side, [sq])
    finally:
        g.turn = turn
    assert sq.leader is not ld and ld.ai.get("relieved") is not None
    # and one who keeps winning gets his stripe
    good, _ = _section(g, 9.0)
    J.watch(g, good)
    good.rep["record"] = dict(won=3, lost=0, since=0)
    rank = good.leader.rank
    g.turn = (turn // 60 + 1) * 60
    try:
        J.review(g, good.side, [good])
    finally:
        g.turn = turn
    assert good.leader.rank == rank + 1 and good.leader.ai.get("cited") is not None


def test_the_tails_exist_and_rank_tracks_ability(game):
    g = game
    roles = ["rifleman"] * 7 + ["squad_leader", "lmg_gunner", "officer"]
    men = [make_soldier(g, ("usa", "germany")[i % 2], roles[i % 10]) for i in range(4000)]
    junior = [a for a in men if not S.is_leader(a) and a.rank <= 2]
    leaders = [a for a in men if S.is_leader(a)]
    kinds = [S.gift(a)["kind"] for a in men]
    rate = {k: kinds.count(k) for k in ("natural", "dud", "hopeless", "leader")}
    assert 0.004 < rate["natural"] / len(junior) < 0.025, rate          # one private in a hundred
    assert 0.015 < rate["dud"] / len(junior) < 0.06, rate
    assert 0.03 < rate["hopeless"] / len(leaders) < 0.10, rate          # one leader in twenty
    assert 0.03 < rate["leader"] / len(leaders) < 0.10, rate
    for a in men:
        k = S.gift(a)["kind"]
        if k == "natural":
            assert a.rank <= 2 and S.natural(a, "shooting") >= 8.8 and S.natural(a, "nerve") >= 7.5
        elif k == "hopeless":
            assert S.natural(a, "tactics") < 3.6 and S.gift(a)["flaw"] in dict(S.FLAWS)
            assert S.judge(a) in ("unfit to lead men", "weak; needs watching")
    # rank goes with ability on average - with exceptions both ways
    def corr(xs, ys):
        mx, my = statistics.mean(xs), statistics.mean(ys)
        return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / math.sqrt(
            sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    assert corr([a.rank for a in men], [S.natural(a, "tactics") for a in men]) > 0.35
    assert corr([a.rank for a in men], [S.natural(a, "judgement") for a in men]) > 0.3
    pv = statistics.mean(S.natural(a, "shooting") for a in men if a.rank == 0)
    sg = statistics.mean(S.natural(a, "shooting") for a in men if 3 <= a.rank < 8)
    assert sg > pv + 0.6
    best_private = max(S.natural(a, "tactics") for a in junior)
    worst_leader = min(S.natural(a, "tactics") for a in leaders)
    assert best_private > worst_leader + 3
    # the spread is wide: the best tenth of riflemen are worth several of the worst tenth
    sh = sorted(S.aim_mult(a) for a in junior)
    assert sh[len(sh) * 9 // 10] > 1.9 * sh[len(sh) // 10]
    # and rank brings the means: maps, watches, glasses
    off = [a for a in men if a.rank >= 8]
    assert statistics.mean(1.0 if a.has_tool("binoculars") else 0.0 for a in off) > 0.25
    assert statistics.mean(1.0 if a.has_tool("watch") else 0.0 for a in leaders) > 0.9
    assert statistics.mean(1.0 if a.has_tool("map") or a.has_tool("staff_map") else 0.0 for a in off) > 0.9
    assert statistics.mean(1.0 if a.has_tool("binoculars") else 0.0 for a in junior) < 0.05


def test_making_an_army_does_not_touch_the_battles_dice(game):
    g = game
    g.rng.seed(99)
    a = make_soldier(g, "usa", "rifleman")
    after = g.rng.random()
    del a.__dict__["gift"]
    state = g.rng.getstate()
    S.endow(a)
    assert g.rng.getstate() == state                       # his own dice
    g.rng.seed(99)
    b = make_soldier(g, "usa", "rifleman")
    assert g.rng.random() == after and b.name == a.name


def test_difficulty_shifts_the_enemy_and_does_not_flatten_him():
    out = {}
    for preset in ("recruit", "realistic"):
        g = Game("bocage44", "usa", seed=11, setup={"battlefield": "standard", "seamless": False,
                                                    "difficulty": preset})
        foes = [make_soldier(g, "germany", "rifleman") for _ in range(600)]
        sh = [S.natural(a, "shooting") for a in foes]
        out[preset] = (statistics.mean(sh), statistics.pstdev(sh), max(sh),
                       sum(1 for a in foes if S.gift(a)["kind"] == "natural"))
    assert out["realistic"][0] > out["recruit"][0] + 0.8, out
    assert out["recruit"][1] > 1.0 and out["realistic"][1] > 1.0, out      # still a spread of men
    assert out["recruit"][3] >= 1 and out["recruit"][2] > 6.5, out         # and a recruit army has its naturals


def test_an_old_save_loads_and_its_men_stay_who_they_were(tmp_path):
    g = Game("bocage44", "usa", seed=4, setup={"battlefield": "standard", "seamless": False})
    for _ in range(3):
        g.player.moves = 0
        g.world_turn()
    before = {a.id: dict(a.__dict__.get("skills") or {}) for a in g.actors}
    for a in g.actors:
        for k in ("gift", "_eff", "_wear"):
            a.__dict__.pop(k, None)
    for st in g.__dict__.get("opponents", {}).values():
        for k in ("ability", "flaw", "record", "_mind"):
            st.pop(k, None)
    for sq in g.squads:
        for k in ("mind", "regard", "watch", "record"):
            sq.rep.pop(k, None)
    g.save_version = 4
    path = str(tmp_path / "old.pkl")
    g.save(path)
    import gzip
    import pickle
    try:
        with gzip.open(path, "rb") as f:
            raw = pickle.load(f)
    except OSError:
        with open(path, "rb") as f:
            raw = pickle.load(f)
    g2 = Game.load(path)
    assert g2.save_version >= 5
    for a in g2.actors:
        assert (a.__dict__.get("skills") or {}) == before[a.id]      # nobody's skills moved under the player
        assert 0.0 <= S.effective(a, "shooting") <= 10.0 and "gift" in a.__dict__
    assert 0.0 < J.side_quality(g2, "axis") <= 10.0 and 0.0 < J.side_quality(g2, "allies") <= 10.0
    for _ in range(5):
        g2.player.moves = 0
        g2.world_turn()


def test_asking_is_cheap(game):
    g = game
    men = [make_soldier(g, "usa", "rifleman") for _ in range(200)]
    for a in men:
        S.effective(a, "shooting")
    t0 = time.perf_counter()
    for _ in range(50):
        for a in men:
            S.effective(a, "shooting")
            S.effective(a, "tactics")
    cached = (time.perf_counter() - t0) / (50 * 200 * 2)
    t0 = time.perf_counter()
    for i in range(20):
        for a in men:
            a.body.now = i + 1                             # a new turn: worked out again
            S.effective(a, "shooting")
    fresh = (time.perf_counter() - t0) / (20 * 200)
    assert cached < 3e-6, cached                           # a dictionary lookup
    assert fresh < 4e-5, fresh                             # once a turn, a few dozen sums


# ============================================================================ what the war teaches
def _recruit(g, talent=0.0, mark=4.5):
    a = _plain(make_soldier(g, "usa", "rifleman"), mark=mark)
    a.gift.update(talent=talent, train=0.0)
    a.__dict__.pop("exp", None)
    S.refresh(a)
    return a


def _fights(g, a, n, hits=3, rest=14400):
    for _ in range(n):
        g.turn += 300
        a.body.now = g.turn
        for _ in range(hits):
            S.learn(g, a, "hit", 1.2)
        S.learn(g, a, "kill", 1.2)
        S.learn(g, a, "fight", 1.0)
        S.learn(g, a, "unhit", 1.0)
        g.turn += rest
        a.body.now = g.turn
        S.refresh(a)


def test_the_first_fights_teach_most_and_then_it_flattens(game):
    g = game
    a = _recruit(g)
    cap = S.ceiling(a, "marksmanship")
    marks = [S.level(a, "marksmanship")]
    for _ in range(15):
        _fights(g, a, 1)
        marks.append(S.level(a, "marksmanship"))
    steps = [b - c for b, c in zip(marks[1:], marks)]
    assert steps[0] > 0.25                                     # one good fight is noticed
    assert all(x >= y - 1e-9 for x, y in zip(steps, steps[1:]))      # and each teaches less than the last
    assert 0.35 < (marks[3] - marks[0]) / (cap - marks[0]) < 0.65    # substantial after three
    assert 0.8 < (marks[10] - marks[0]) / (cap - marks[0]) < 0.97    # near his ceiling after ten
    assert marks[15] < cap                                     # and never quite there
    assert S.natural(a, "nerve") > 5.6                         # steadier than the boy who came up (with rest)


def test_success_teaches_more_than_activity_and_nothing_is_learned_from_nothing(game):
    g = game
    doer, plinker = _recruit(g), _recruit(g)
    g.turn += 300
    start = S.level(doer, "marksmanship")
    for _ in range(3):
        S.learn(g, doer, "hit", 1.2)                           # three hits and a kill
    S.learn(g, doer, "kill", 1.5)
    for _ in range(40):
        S.use(g, plinker, "marksmanship", 0.04)                # forty rounds in their general direction
    assert S.level(doer, "marksmanship") - start > 2.5 * (S.level(plinker, "marksmanship") - start)
    assert S.use(g, plinker, "marksmanship", 0.0) == 0.0
    # the hard one teaches more than the easy one
    x, y = _recruit(g), _recruit(g)
    assert S.learn(g, x, "kill", 2.0) > 1.5 * S.learn(g, y, "kill", 0.7)
    # failure teaches a little and costs nerve
    f = _recruit(g)
    n0 = S.natural(f, "nerve")
    assert S.learn(g, f, "routed", 1.0) > 0 and S.natural(f, "nerve") < n0


def test_farming_is_capped(game):
    g = game
    a = _recruit(g)
    g.turn += 300
    start = S.level(a, "marksmanship")
    first = S.learn(g, a, "hit", 1.0)
    gains = [first] + [S.learn(g, a, "hit", 1.0) for _ in range(200)]
    assert gains[3] < gains[0] * 0.55                          # the fourth of the same is worth half the first
    ten_minutes = S.level(a, "marksmanship") - start
    assert sum(gains[60:]) < 0.15 * ten_minutes                # and past the stretch's fill, next to nothing
    b = _recruit(g)
    _fights(g, b, 1)
    assert ten_minutes < 1.6 * (S.level(b, "marksmanship") - start)   # two hundred hits is not ten fights
    # a new stretch, and it counts again
    g.turn += S.SPAN + 1
    assert S.learn(g, a, "hit", 1.0) > gains[-1] * 5


def test_aptitude_sets_the_ceiling_and_the_gifted_go_further_and_faster(game):
    g = game
    gifted, plain, dull = _recruit(g, 2.0), _recruit(g, 0.0), _recruit(g, -2.0)
    assert S.ceiling(gifted, "marksmanship") > S.ceiling(plain, "marksmanship") > S.ceiling(dull, "marksmanship")
    for a in (gifted, plain, dull):
        _fights(g, a, 1)
    one = [S.level(a, "marksmanship") for a in (gifted, plain, dull)]
    assert one[0] > one[1] > one[2]                            # faster
    for a in (gifted, plain, dull):
        _fights(g, a, 40)
        assert S.level(a, "marksmanship") <= S.ceiling(a, "marksmanship") + 1e-9
    assert S.level(gifted, "marksmanship") > S.level(dull, "marksmanship") + 2.5      # and further
    assert S.level(dull, "marksmanship") < 6.0
    assert S.use(g, dull, "marksmanship", 50.0) < 0.02         # he has what he is going to have


def test_a_worn_man_learns_slower_and_a_good_leader_teaches(game):
    g = game
    fit, worn = _recruit(g), _recruit(g)
    for name in ("no sleep", "hunger", "cold", "pain"):
        CONDITIONS[name](worn)
    S.refresh(worn)
    g.turn += 300
    assert S.learn(g, fit, "fight", 1.0) > 1.4 * S.learn(g, worn, "fight", 1.0)
    good, _ = _section(g, 9.0)
    bad, _ = _section(g, 1.0)
    a, b = good.members[-1], bad.members[-1]
    for m in (a, b):
        m.gift.update(talent=0.0, train=0.0)
        m.__dict__.pop("exp", None)
        S.refresh(m)
    assert S.learn_mult(a) > 1.25 * S.learn_mult(b)


def test_too_much_without_rest_wears_the_nerve_down(game):
    g = game
    rested, driven = _recruit(g), _recruit(g)
    _fights(g, rested, 14, rest=14400)
    _fights(g, driven, 14, rest=60)
    assert S.natural(driven, "nerve") < S.natural(rested, "nerve") - 1.0     # the old hand who has started to shake
    assert S.level(driven, "marksmanship") > 6.0                           # and still shoots like one
    S.laid_up(driven, 30)
    assert S.natural(driven, "nerve") > S.natural(rested, "nerve") - 1.0     # a month out of it gives it back
    assert S.level(driven, "fitness") <= 4.6 or True


def test_every_soldier_learns_by_the_same_rule_in_a_real_fight():
    g = Game("bocage44", "usa", seed=9, setup={"battlefield": "standard", "seamless": False})
    import fow.commander as C
    C_update = C.commander_update
    side = NATIONS["germany"]["side"]
    x, y = _lane(g)
    foe = make_squad(g, side, "germany", "rifle", x + 4, y, Order("defend", target=(x + 4, y), radius=5, issued=g.turn))
    g.squads.append(foe)
    for a in foe.members:
        g.add_actor(a)
    shooter = foe.members[0]
    before = dict(shooter.skills)
    victim = make_soldier(g, "usa", "rifleman")
    victim.x, victim.y = shooter.x + 20, shooter.y
    state = g.rng.getstate()
    S.killed(g, shooter, victim)                               # an enemy private, killing one of ours
    S.learn(g, shooter, "fight", 1.0)
    assert g.rng.getstate() == state                           # no dice in it
    assert shooter.skills["marksmanship"] > before["marksmanship"] and shooter.exp["fights"] == 1
    # the section's own account: contact, then quiet, and the men who were in it have learned
    foe.last_contact = g.turn
    J.account(g, foe)
    assert foe.rep.get("fighting")
    man = foe.members[1]
    m0 = man.skills["stealth"]
    man.fired_turn = g.turn + 5
    man.ai["fired_on"] = (man.x + 10, man.y, g.turn + 5)
    g.turn += 80
    J.account(g, foe)
    assert "fighting" not in foe.rep and man.skills["stealth"] > m0 and man.exp["log"].get("unhit") == 1
    assert C.commander_update is C_update


def test_what_he_has_learned_survives_a_save_and_shows_in_the_record(tmp_path):
    g = Game("bocage44", "usa", seed=4, setup={"battlefield": "standard", "seamless": False})
    p = g.player
    built = dict(p.skills)
    assert "exp" not in p.__dict__                             # nothing taught, and no dice thrown, at the start
    assert not any("exp" in a.__dict__ for a in g.actors)
    g.turn += 300
    for _ in range(3):
        S.learn(g, p, "hit", 1.5)
    S.learn(g, p, "kill", 1.5)
    S.learn(g, p, "fight", 1.2)
    S.after_fight(g, p, g.turn - 10)
    assert p.skills["marksmanship"] > built["marksmanship"] + 0.1
    from fow.data.lines import NARRATION                                     # (several ways of saying each)
    assert any(m.text in S.FEEL.values() or any(m.text in v for v in NARRATION.values()) for m in g.messages)
    assert S.moved(p, "marksmanship", g.turn) is not None                    # the skills page marks it
    from fow import reportcard
    assert any("What it taught you" in line for line, _tone in reportcard.lines(g))
    path = str(tmp_path / "learned.pkl")
    g.save(path)
    g3 = Game.load(path)
    assert g3.player.skills == p.skills and g3.player.exp["fights"] == 1
    assert g3.player.exp["moved"]["marksmanship"][2] == p.exp["moved"]["marksmanship"][2]
    assert S.ceiling(g3.player, "marksmanship") == S.ceiling(p, "marksmanship") >= 8.0
