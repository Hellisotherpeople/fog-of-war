"""The speech director: more to say, said once, by the right man, at the right pitch - and never the simulation's dice."""
import pickle
import random

import numpy as np
import pytest

from scene import command_field, soldier
from fow import speechdir as SD
from fow import translate
from fow.data.lines import VOC, WORDLESS, X
from fow.data.phrases import lang


@pytest.fixture
def g():
    game = command_field()
    SD.attend(game)
    yield game
    SD.CURRENT = None


class Sure(random.Random):
    """Dice that always come up low: every chance is taken."""

    def random(self):
        return 0.0


def always(game):
    d = SD.of(game)
    d.dice = lambda turn: Sure(1)
    return d


def shown(a, turn):
    """What he has just been seen to say (None if nothing was said aloud this turn)."""
    sp = a.__dict__.get("spoken")
    return a.shout[0] if sp is not None and sp[1] == turn and a.shout else None


def tone_of(a):
    return a.spoken[2]


def private(game, x, y, **kw):
    a = soldier(game, x, y, role="rifleman", rank=1, **kw)
    a.traits.discard("green")
    a.traits.discard("veteran")
    a.skill = 5.0
    a.kills = 1
    a.squad.leader = None                # (a private: soldier() makes every man his own section leader)
    return a


# ---------------------------------------------------------------- more to say, and not twice
def test_a_man_does_not_repeat_himself_while_he_has_something_else_to_say(g):
    a = private(g, 13, 10)
    said = []
    for _ in range(7):
        g.turn += 20
        assert SD.speak(g, a, "rumour")
        said.append(shown(a, g.turn))
    assert len(set(said)) == len(said)                       # seven rumours, none twice
    assert len(SD.pool("usa", "rumour")[0]) >= 8


def test_a_line_that_arrives_already_chosen_is_swapped_if_he_just_said_it(g):
    a = private(g, 13, 10)
    a.say("Contact front!", g.turn)
    g.turn += 30
    a.say("Contact front!", g.turn)                          # (a caller with its own dice drew the same again)
    assert shown(a, g.turn) and shown(a, g.turn) != "Contact front!"


def test_the_big_keys_have_several_times_what_they_had():
    for nation in ("usa", "uk", "germany", "ussr", "japan"):
        for key in ("s_contact", "bleeding", "hit_bad", "under_fire", "got_him", "s_medic", "medic_coming"):
            old = len(SD._legacy(nation, key))
            new = len(SD.pool(nation, key)[0]) + sum(len(SD.pool(nation, f"{key}.{v}")[0])
                                                     for v in SD.variants(nation, key))
            assert new >= 2 * old + 2, (nation, key, old, new)
    for nation in ("italy", "france", "poland", "finland", "hungary", "romania", "china"):
        assert len(SD.pool(nation, "s_contact")[0]) >= 2 * len(SD._legacy(nation, "s_contact")), nation


# ---------------------------------------------------------------- the neighbourhood
def test_ten_men_do_not_all_shout_contact_at_once(g):
    men = [private(g, 12 + i % 4, 9 + i // 4) for i in range(10)]
    for a in men:
        a.squad.last_contact = g.turn
        a.say("Contact front!", g.turn)
    heard = [shown(a, g.turn) for a in men if shown(a, g.turn)]
    assert heard[0] == "Contact front!"                      # the first man shouts it
    assert 1 <= len(heard) <= 3                              # the neighbourhood's budget holds
    assert len(set(heard)) == len(heard)                     # and whoever speaks next says something else
    assert all(x in SD.pool("usa", "s_contact.second")[0] for x in heard[1:])


def test_orders_and_your_own_voice_are_never_crowded_out(g):
    men = [private(g, 12 + i % 4, 9 + i // 4) for i in range(8)]
    for a in men:
        a.say("Contact front!", g.turn)
    lead = men[-1]
    lead.say("Hold here! Stay down!", g.turn)                # an order, into a crowded moment
    assert shown(lead, g.turn) == "Hold here! Stay down!"
    g.player.say("Contact front!", g.turn)
    assert shown(g.player, g.turn)                           # you are always heard (in words nobody just used)


# ---------------------------------------------------------------- call and response
def test_reloading_gets_covering(g):
    always(g)
    a, b = private(g, 13, 10), private(g, 14, 10)
    a.squad.last_contact = b.squad.last_contact = g.turn
    a.say(SD.pick(g, a, "s_reload", "Reloading!"), g.turn)
    assert shown(a, g.turn)
    g.turn += 1
    SD.tick(g)
    covering = SD.pool("usa", "covering")[0]
    assert shown(b, g.turn) in covering


def test_an_order_gets_its_answer_in_character(g):
    always(g)
    lead = private(g, 13, 10)
    man = private(g, 14, 10)
    sq = lead.squad
    sq.leader = lead
    sq.members.append(man)
    man.squad = sq
    man.life = dict(__import__("fow.people", fromlist=["life"]).life(man), temper="cynical")
    man.morale = 30
    lead.say(SD.pick(g, lead, "o_move", "Move out!"), g.turn)
    g.turn += 2
    SD.tick(g)
    assert shown(man, g.turn) in SD.pool("usa", "ack.grumble")[0]


# ---------------------------------------------------------------- the line fits the man and the moment
def test_context_picks_the_context_line(g):
    d = always(g)
    a = private(g, 13, 10)
    mg = soldier(g, 30, 10, nation="germany", role="lmg_gunner")
    assert mg.weapon is not None and "mg" in (mg.weapon.t.cat or "")
    a.ai["fired_on"] = (mg.x, mg.y, g.turn)
    assert SD.fits(d, g, a, "mg") and not SD.fits(d, g, a, "sniper")
    text, key = SD.choose(d, g, a, "under_fire")
    assert key == "under_fire.mg" and text in SD.pool("usa", "under_fire.mg")[0]
    # where it came from goes into the blank
    text, key = SD.choose(d, g, a, "s_mg", "dir")
    assert key == "s_mg.dir" and "to the east" in text


def test_a_nickname_waits_for_its_enemy(g):
    d = SD.of(g)
    a = private(g, 13, 10)
    for i in range(6):
        soldier(g, 40 + i, 30, nation="japan", role="rifleman")
    assert SD._foe(d, g, a) == "japan"
    lines = set()
    for _ in range(60):
        g.turn += 400
        lines.add(SD.choose(d, g, a, "s_contact")[0])
    assert len(lines) > 8
    assert not any("Kraut" in x or "Jerr" in x for x in lines)
    assert any("Jap" in x for x in lines)


def test_an_old_sergeant_does_not_talk_like_a_replacement(g):
    d = always(g)
    old, new = private(g, 13, 10), private(g, 13, 12)
    old.traits.add("veteran")
    new.traits.add("green")
    assert SD.choose(d, g, old, "got_him")[1] in ("got_him.vet", "got_him.joker")
    assert SD.choose(d, g, new, "got_him")[1] in ("got_him.green", "got_him.joker")


def test_a_thread_comes_back_in_order(g):
    d = SD.of(g)
    a = private(g, 13, 10)
    b = private(g, 14, 10)
    b.squad = a.squad
    a.squad.members.append(b)
    m = d.man(a, g.turn)
    m.thread = ["th_boot", 0, g.turn]
    boot = SD.pool("usa", "th_boot")[0]
    told = []
    for _ in range(400):
        g.turn += 97
        a.squad.last_contact = -9999
        d.squads.pop(a.squad.id, None)
        SD._idle(d, g, a, [a, b], a.squad, g.turn, d.dice(g.turn), g.player)
        if shown(a, g.turn) in boot and shown(a, g.turn) not in told:
            told.append(shown(a, g.turn))
        if len(told) == 5:
            break
    assert told == list(boot)                                # the boot, getting worse, over the hours


# ---------------------------------------------------------------- how loud
def test_intensity_follows_the_man_and_the_moment(g, monkeypatch):
    always(g)
    a = private(g, 13, 10)
    sq = a.squad
    # a quiet night, nobody has fired: a hiss
    dark = [True]
    monkeypatch.setattr(type(g), "is_dark", property(lambda self: dark[0]))
    sq.last_contact = g.turn - 500
    a.say("Contact front!", g.turn)
    assert tone_of(a) == "whisper" and "!" not in shown(a, g.turn)
    # daylight, in contact: a shout
    dark[0] = False
    g.turn += 400
    sq.last_contact = g.turn
    a.say("Contact front!", g.turn)
    assert tone_of(a) == "shout"
    # an NCO's order: a bark
    g.turn += 400
    from fow.data.phrases import P
    a.say(P["o_hold"]["en"][0], g.turn)
    assert tone_of(a) == "urgent"
    g.turn += 400
    a.say("Nobody wrote this line down!", g.turn)             # words from outside the tables are left as they are
    assert tone_of(a) == "shout"
    # pinned and breaking: panic
    g.turn += 400
    a.suppression, a.morale = 80, 15
    a.say(SD.pick(g, a, "under_fire", "Where's it coming from?!"), g.turn)
    assert tone_of(a) == "panic"
    # the last rush: the army's war cry, screamed
    a.suppression, a.morale = 0, 70
    g.turn += 400
    sq.state = "assault"
    a.say("Go! Go!", g.turn)
    assert tone_of(a) == "scream" and SD.LAST == "s_attack.charge"


def test_a_call_nobody_answers_comes_again_louder_and_drawn_out(g):
    a = private(g, 13, 10)
    a.say("Medic!", g.turn)
    first = tone_of(a)
    g.turn += 30
    a.say("Medic!", g.turn)
    assert first == "shout" and tone_of(a) == "scream"
    assert SD.LAST == "s_medic.again"
    assert shown(a, g.turn) != a.spoken[0]                   # written drawn out; the voice has the plain line
    assert SD.elongate("Medic!") == "Meeediiic!"
    assert SD.stammer("Contact!").startswith("C-c-") and SD.stammer("I'm hit!") == "I- I- I'm hit!"
    assert SD.cut_off("Covering fire!") == "Covering-"


def test_a_frightened_new_man_stammers_or_goes_mute_and_a_veteran_says_little(g):
    new = private(g, 13, 10)
    new.traits.add("green")
    new.suppression, new.morale = 70, 20
    old = private(g, 30, 10)
    old.traits.add("veteran")
    out = {"mute": 0, "stammer": 0, "plain": 0}
    quiet = 0
    for i in range(200):
        g.turn += 400
        new.say(SD.pick(g, new, "under_fire", "Where's it coming from?!"), g.turn)
        s = shown(new, g.turn)
        out["mute" if s is None else "stammer" if s != new.spoken[0] else "plain"] += 1
        old.say(SD.pick(g, old, "under_fire", "Where's it coming from?!"), g.turn)
        quiet += shown(old, g.turn) is None
    assert out["mute"] > 30 and out["stammer"] > 50 and out["plain"] > 10
    assert 50 < quiet < 120


# ---------------------------------------------------------------- screams, and what isn't words
def hurt(a):
    a.body.pain = 95
    return a


def test_the_scream_cap_holds_and_the_setting_thins_them(g):
    for mode, cap in (("full", 2), ("fewer", 1), ("off", 0)):
        g._prefs = {"battle_voices": mode}
        g.__dict__.pop("_speechdir", None)
        g.turn += 500
        men = [hurt(private(g, 4 + i * 5 % 40, 4 + (i * 5 // 40) * 9)) for i in range(12)]   # spread over the field
        for a in men:
            a.say("AAAAAAGH!", g.turn, tone="scream")
        screams = [a for a in men if shown(a, g.turn) and tone_of(a) == "scream"]
        assert len(screams) <= cap, mode
        if mode == "full":
            assert len(screams) == 2
        if mode == "off":
            assert not any(a.__dict__.get("spoken") and a.spoken[1] == g.turn and a.spoken[4] for a in men)
            assert not SD.vocal(g, men[0], "cough")
        for a in men:
            g.actors.remove(a)
        g._arr_turn = -1


def test_a_wounded_mans_cries_decay(g):
    a = hurt(private(g, 13, 10))
    said = []
    for i in range(40):
        g.turn += 9
        a.say(SD.pick(g, a, "bleeding", "I'm bleeding out! Somebody stop it!"), g.turn, tone="scream")
        said.append((shown(a, g.turn), tone_of(a) if shown(a, g.turn) else None))
    early = sum(1 for s, _ in said[:8] if s)
    late = sum(1 for s, _ in said[-16:] if s)
    assert early >= 5 and late <= 7 and late < early
    assert not any(t == "scream" for s, t in said[10:] if s)          # he does not scream for six minutes
    assert any(t == "mutter" for s, t in said[10:] if s)              # he sinks to a moan
    # morphine quiets him further
    b = hurt(private(g, 40, 40))
    b.body.morphine = 40
    n = 0
    for i in range(40):
        g.turn += 9
        b.say(SD.pick(g, b, "bleeding", "I'm bleeding out! Somebody stop it!"), g.turn, tone="scream")
        n += shown(b, g.turn) is not None
    assert n < sum(1 for s, _ in said if s)


def test_wordless_sounds_are_voiced_not_read_and_never_twice_running(g):
    a = private(g, 13, 10)
    seen = []
    for _ in range(6):
        g.turn += 40
        assert SD.vocal(g, a, "cough")
        assert a.spoken[0] == "" and a.spoken[4] == "cough"   # nothing for the synthesiser to read out
        seen.append(shown(a, g.turn))
    assert all(x in VOC["cough"] for x in seen)
    assert all(x != y for x, y in zip(seen, seen[1:]))
    g.audio_events.clear()
    g._collect_speech()
    ev = g.audio_events[-1]
    assert ev[0] == "voice" and ev[7]["voc"] == "cough" and ev[7]["text"] == ""
    # the first tables' wordless cries are screamed, not spelled
    g.turn += 40
    a.say("AAAAAAGH!", g.turn, tone="scream")
    assert a.spoken[4] in ("scream", "shriek") and WORDLESS["AAAAAAGH!"] == "scream"


def test_the_vocal_synthesiser_makes_every_sound_and_varies_it():
    from fow.voice import SR, vocalise
    for kind in VOC:
        a, b = vocalise(kind, 1), vocalise(kind, 2)
        assert len(a) > SR // 10 and np.isfinite(a).all() and 0 < np.abs(a).max() <= 1, kind
        assert len(a) != len(b) or not np.allclose(a, b), kind       # never the same sound twice
    scream, talk = vocalise("scream", 3), vocalise("moan", 3)
    assert np.abs(scream).max() > 2 * np.abs(talk).max()


def test_a_scream_is_not_the_talking_voice_played_louder():
    from fow.voice import SR, process
    t = np.arange(SR) / SR
    x = (np.sin(2 * np.pi * 140 * t) * (1 + 0.3 * np.sin(2 * np.pi * 3 * t))).astype(np.float32)
    talk = process(x, "talk", np.random.default_rng(1))
    scream = process(x, "scream", np.random.default_rng(1))

    def centroid(y):
        spec = np.abs(np.fft.rfft(y))
        return float((spec * np.fft.rfftfreq(len(y), 1 / SR)).sum() / spec.sum())

    assert centroid(scream) > 1.25 * centroid(talk)                  # strain and brightness, not just level
    assert len(scream) != len(talk)


def test_every_man_has_a_voice_of_his_own_and_keeps_it():
    from fow.voice import character
    grains = {character(i) for i in range(200)}
    assert len(grains) > 60
    assert character(17) == character(17)
    assert sum(1 for i in range(200) if character(i)[0] > 0) in range(50, 110)      # some gravel, not everyone


# ---------------------------------------------------------------- the audio queue
def test_stacked_screams_do_not_pump_the_limiter():
    from fow.audio import voice_duck
    from fow.mixer import BLOCK, Mixer, SR
    from fow.voice import vocalise
    clips = [vocalise("scream", i) for i in range(4)]
    bed = (np.sin(2 * np.pi * 90 * np.arange(SR * 3) / SR) * 0.25).astype(np.float32)   # the battle underneath

    def lowest(gains):
        m = Mixer(start=False)
        m.master = m.master_target = 1.0
        m.play(bed, 1, 1)
        for c, gain in zip(clips, gains):
            m.play(c, 0.9 * gain, 0.9 * gain)
        low = 1.0
        for _ in range(SR * 2 // BLOCK):
            m.render(BLOCK)
            low = min(low, m._lim)
        return low

    before = lowest([1, 1, 1])                                # three voices at full level, as it was
    gains, playing, screaming = [], 0, 0
    for _ in range(4):
        gain = voice_duck(playing, screaming, True)
        if gain > 0:
            gains.append(gain)
            playing += 1
            screaming += 1
    assert len(gains) == 2                                    # the third scream on top is not played at all
    after = lowest(gains)
    assert before < 0.45 and after > 0.62
    assert voice_duck(0, 0, False) == 1.0 and voice_duck(2, 0, False) < voice_duck(1, 0, False)


def idle_bank():
    """A voice bank with a synthesiser by name only and no workers: what is asked for just queues."""
    import queue
    import threading
    from fow.voice import Synth, VoiceBank
    bank = VoiceBank.__new__(VoiceBank)
    bank.synth, bank.neural, bank.engine = Synth(), None, "system"
    bank.synth.name = "test"
    bank.jobs, bank._seq, bank.lock = queue.PriorityQueue(), 0, threading.Lock()
    bank.ready, bank.failed, bank.queued, bank.urgent, bank.rendering = {}, set(), set(), set(), set()
    bank.clips, bank.live, bank.vocq = {}, 0, set()
    return bank


def test_orders_are_heard_before_idle_talk_and_idle_talk_is_dropped_when_behind():
    from fow.audio import voice_weight
    from fow.voice import Speaker
    order = dict(style="shout", emotion="urgent")
    talk = dict(style="talk", emotion="talk")
    assert voice_weight(dict(own=True)) > voice_weight(order) > voice_weight(talk) > \
        voice_weight(dict(voc="cough", style="talk"))
    bank = idle_bank()
    spk = Speaker("v", 0, 1.0, False, "en_US")
    for i in range(bank.MAX_LIVE):
        assert bank.request(spk, f"Remark {i}.", "talk", idle=True) is None
    assert bank.live == bank.MAX_LIVE
    n = bank.jobs.qsize()
    bank.request(spk, "One more remark.", "talk", idle=True)
    assert bank.jobs.qsize() == n                             # behind: idle talk is let go, not queued
    bank.request(spk, "Fall back!", "shout")
    assert bank.jobs.qsize() == n + 1
    assert bank.jobs.get()[2][2] == "Fall back!"              # and the order is rendered first
    assert bank.jobs.get()[2][2] == f"Remark {bank.MAX_LIVE - 1}."     # then the newest talk; stale lines sink


def test_a_line_the_synthesiser_cannot_say_is_still_heard():
    from fow.voice import Speaker
    bank = idle_bank()
    spk = Speaker("v", 0, 1.0, False, "en_US")
    assert bank.request(spk, "Fall back!", "shout") is None           # asked for: the game doesn't wait
    rk = bank.jobs.get()[2][0]
    bank.queued.discard(rk)
    bank.failed.add(rk)                                               # the render came to nothing
    clip = bank.request(spk, "Fall back!", "shout")
    assert clip is not None and len(clip) > 2000 and np.isfinite(clip).all() and bank.jobs.empty()
    assert bank.request(spk, "Fall back!", "shout", warm=True) is None        # (and no gibberish made to warm a cache)
    # words in a script the synthesiser was never given: their rhythm, rather than a silent bubble
    assert bank.request(Speaker("v", 0, 1.0, False, "zh_CN"), "Kuài pǎo, kuài!", "shout") is not None
    assert bank.request(Speaker("v", 0, 1.0, False, "zh_CN"), "...", "talk") is None and bank.jobs.empty()


def test_talk_a_few_paces_off_is_a_voice_and_distance_still_tells():
    from types import SimpleNamespace as NS
    from fow.audio import voice_gain
    from fow.speech import voice_level
    you = NS(vehicle=None, pos=(0, 0), body=NS(deaf=0, conscious=True))

    def played(loud, tiles):
        return voice_gain(voice_level(you, tiles, 0, loud, {})[1])

    shout, talk = 66, 50                                              # (game._SPEECH_LOUD: decibels at one tile)
    assert played(shout, 1) == pytest.approx(0.9)                     # the top of the range is where it was
    assert played(talk, 3) > played(shout, 1) * 10 ** (-15 / 20)      # three tiles off: within 15 dB of a shout beside you
    for loud in (shout, talk):
        levels = [played(loud, d) for d in (1, 2, 3, 6, 12, 24)]
        assert levels == sorted(levels, reverse=True) and levels[0] > levels[-1] * 2      # far is fainter than near


def test_the_bubble_shows_how_it_was_said(g):
    a = private(g, 11, 10)
    g.map.visible[:] = True
    looks = {}
    for tone in ("whisper", "talk", "shout", "scream"):
        g.turn += 50
        g.__dict__.pop("_speech_captions", None)
        a.say(f"Line for {tone}.", g.turn, tone=tone)
        g._collect_speech()
        cap = g._speech_captions[-1]
        looks[tone] = (cap.style, cap.color)
        assert cap.text == a.shout[0]                         # the caption is what the bubble says
    assert len({v[1] for v in looks.values()}) == 4           # four ways of saying it, four looks
    assert looks["scream"][1][0] > looks["scream"][1][2] + 60  # red
    g.turn += 50
    SD.vocal(g, a, "pant")
    g._collect_speech()
    assert g._speech_captions[-1].style == "voc"


# ---------------------------------------------------------------- not the simulation's business
def test_the_director_never_touches_the_games_dice(g):
    men = [private(g, 11 + i % 6, 8 + i // 6) for i in range(18)]
    for a in men[:6]:
        hurt(a)
    state = g.rng.getstate()
    def state_of():
        return [(a.morale, a.suppression, dict(a.ai), a.__dict__.get("life"), a.stamina) for a in men] + \
            [dict(g.__dict__.get("renown") or {})]

    morale = state_of()
    keys = ("s_contact", "under_fire", "bleeding", "hit_bad", "got_him", "s_reload", "moving", "rain", "rumour",
            "o_move", "s_medic", "shelling", "joke")
    n = 0
    for i in range(140):
        g.turn += 2
        for a in men[i % 3::3]:
            key = keys[(i + a.id) % len(keys)]
            a.say(SD.pick(g, a, key, "Contact front!"), g.turn)
            n += 1
        SD.vocal(g, men[i % 18], "cough")
        SD.speak(g, men[(i + 5) % 18], "home")
        SD.tick(g)
        n += 2
    assert n > 1000
    assert g.rng.getstate() == state
    assert morale == state_of()                              # nor the men: it only looks


def test_the_first_tables_draw_is_what_it_was(g):
    """phrase() and shout() still make the simulation's draw: the director only changes which words."""
    from fow.data.phrases import P, phrase
    from fow.data.nations import NATIONS
    a = private(g, 13, 10)
    for key, table in (("o_move", P["o_move"]["en"]), ("contact", NATIONS["usa"]["shouts"]["contact"])):
        g.rng.seed(5)
        want = random.Random(5)
        want.choice(table)
        phrase(g.rng, "usa", key) if key == "o_move" else g.shout(a, key)
        assert g.rng.getstate() == want.getstate()


def test_memory_is_bounded_and_survives_a_save(g):
    d = SD.of(g)
    a = private(g, 13, 10)
    for i in range(40):
        g.turn += 20
        SD.speak(g, a, "rumour")
    said = [s[0] for s in d.men[a.id].said]
    assert len(said) <= 8 and len(d.men[a.id].bags) <= 10
    for i in range(3000):                                     # a long war: thousands of men pass by
        d.man(type("M", (), {"id": 100000 + i})(), g.turn + i)
        d.cell(i * 16, 0, g.turn + i)
    assert len(d.men) <= SD.MAX_MEN and len(d.cells) <= SD.MAX_CELLS
    d.men.clear()
    for i in range(6):
        g.turn += 20
        SD.speak(g, a, "rumour")
    said = [s[0] for s in d.men[a.id].said]
    g2 = pickle.loads(pickle.dumps(g))
    d2 = SD.of(g2)
    a2 = next(o for o in g2.actors if o.id == a.id)
    assert [s[0] for s in d2.men[a2.id].said] == said         # he remembers what he said
    g2.turn += 20
    assert SD.speak(g2, a2, "rumour") and shown(a2, g2.turn) not in said
    # and the same dice after loading: the same next line as the game that was never saved
    SD.attend(g)
    g.turn += 20
    SD.speak(g, a, "rumour")
    assert shown(a, g.turn) == shown(a2, g2.turn)
    # an old save has no director: it is simply made
    g2.__dict__.pop("_speechdir")
    g3 = pickle.loads(pickle.dumps(g2))
    assert SD.of(g3).men == {}
    SD.CURRENT = None


def test_switched_off_it_is_the_first_tables(g, monkeypatch):
    monkeypatch.setattr(SD, "ENABLED", False)
    a = private(g, 13, 10)
    for _ in range(3):
        a.say(SD.pick(g, a, "s_contact", "Contact front!"), g.turn)
        assert shown(a, g.turn) == "Contact front!"


# ---------------------------------------------------------------- every line has its English
def test_every_new_line_has_its_english_and_fits_a_bubble():
    nations = {"de": "germany", "ru": "ussr", "ja": "japan", "zh": "china", "it": "italy", "fr": "france",
               "pl": "poland", "fi": "finland", "hu": "hungary", "ro": "romania"}
    total = 0
    for who, table in X.items():
        for key, lines in table.items():
            for line in lines:
                total += 1
                # (a bubble's width; what is said about a leader is read in the conversation panel)
                assert len(line) <= (96 if key.startswith(("about_leader_", "repute_")) else 64), (who, key, line)
                if who in nations:
                    assert lang(nations[who]) == who
                    assert translate._tables(who).get(line), (who, key, line)
    assert total > 6000
    assert translate.english("germany", SD.pool("germany", "s_mg.dir")[0][0].format(dir="im Norden")).count("north")
    # Chinese is spoken from hanzi: every new line has them
    from fow.data.lines import ZH_MORE
    assert all(line in ZH_MORE for lines in X["zh"].values() for line in lines)


def test_own_side_speaks_english_with_the_new_lines(g):
    translate.ACTIVE_SIDE, translate.ACTIVE_MODE, translate.PLAYER = "axis", "own", None
    try:
        a = soldier(g, 13, 10, nation="germany", role="rifleman", rank=1)
        text = SD.pool("germany", "jam")[0][0]
        a.say(text, g.turn)
        assert a.shout[0].startswith(text + " / ") and a.spoken[3]       # shown beside its English, spoken in English
    finally:
        translate.ACTIVE_SIDE, translate.ACTIVE_MODE = None, "own"


def test_an_answer_does_not_call_for_another(g):
    always(g)
    lead = private(g, 13, 10)
    sq = lead.squad
    sq.leader = lead
    men = [private(g, 12 + i, 11) for i in range(4)]
    for m in men:
        m.squad = sq
        sq.members.append(m)
    SD.speak(g, lead, "after_fight", tone="urgent")          # "Sound off!"
    answers = 0
    for _ in range(40):
        g.turn += 1
        SD.tick(g)
        answers += sum(1 for m in men if shown(m, g.turn))
    d = SD.of(g)
    assert 1 <= answers <= 3 and not d.queue                 # three men answer; nobody answers the answers


def test_words_from_outside_the_tables_are_not_said_again_in_the_same_breath(g):
    a = private(g, 13, 10)
    a.say("Williams, dress Hayes's wounds!", g.turn)
    assert shown(a, g.turn)
    g.turn += 10
    a.say("Williams, dress Hayes's wounds!", g.turn)
    assert shown(a, g.turn) is None
    g.turn += 60
    a.say("Williams, dress Hayes's wounds!", g.turn)
    assert shown(a, g.turn)
    g.turn += 5
    g.player.say("Williams, dress Hayes's wounds!", g.turn)
    g.turn += 5
    g.player.say("Williams, dress Hayes's wounds!", g.turn)  # you may repeat yourself as often as you like
    assert shown(g.player, g.turn)


def test_a_cough_reaches_the_speakers_from_the_synthesiser_not_the_speech_engine(g):
    from unittest.mock import Mock, patch
    from fow.audio import SR, Audio
    a = private(g, 11, 10)
    g.map.visible[:] = True
    g.audio_events.clear()
    assert SD.vocal(g, a, "cough")
    g._collect_speech()
    audio = Audio.__new__(Audio)                              # no device
    audio.voice_wait = [(999, g.audio_events[-1])]
    audio.voice_until = []
    bank = Mock()
    bank.vocal.return_value = np.zeros(SR, np.float32)
    audio._bank = Mock(return_value=bank)
    audio.play = Mock()
    with patch("fow.audio.time.time", return_value=101):
        audio._retry_voices(g, g.player)
    assert audio.play.called and bank.vocal.called and not bank.request.called
    assert bank.vocal.call_args[0][1] == "cough"
    # a real bank makes it off the game's thread and hands it over when it is ready
    import queue
    import threading
    from fow.voice import Speaker, VoiceBank
    vb = VoiceBank.__new__(VoiceBank)
    vb.jobs, vb._seq, vb.lock, vb.clips, vb.vocq = queue.PriorityQueue(), 0, threading.Lock(), {}, set()
    spk = Speaker(None, 0, 1.0, False, "en_US")
    assert vb.vocal(spk, "cough", 3) is None and vb.jobs.qsize() == 1      # asked for; the game doesn't wait
    threading.Thread(target=vb._work, daemon=True).start()
    for _ in range(200):
        if vb.vocal(spk, "cough", 3) is not None:
            break
        __import__("time").sleep(0.01)
    clip = vb.vocal(spk, "cough", 3)
    assert clip is not None and len(clip) > SR // 10 and vb.jobs.qsize() == 0


def test_an_army_the_first_tables_left_silent_is_heard_and_the_simulation_does_not_notice(g):
    from fow import social
    from fow.data.chatter import C
    a = soldier(g, 13, 10, nation="finland", role="rifleman", rank=1)
    assert not C["bleeding"].get("fi")                       # nothing in the first tables
    state = g.rng.getstate()
    before = dict(a.ai)
    assert social.say(g, a, "bleeding", "scream", gap=0) is False       # for the simulation: he said nothing
    assert shown(a, g.turn) in SD.pool("finland", "bleeding")[0]        # but you heard him, in Finnish
    assert g.rng.getstate() == state and dict(a.ai) == before


# ---------------------------------------------------------------- the systems that came later
MAJORS = ("usa", "uk", "germany", "ussr", "japan")


def later_keys():
    from fow.data import lines, lines_comrades
    from fow.data.phrases import P
    leader = list(lines.SIM_KEYS) + sorted(k for k in P if k.startswith(lines.DIRECT))
    crew = sorted(k for k in set(lines.CODE.values()) if k.startswith("v_")) + ["tank_bail", "tank_fire"]
    landing = sorted(k for k in set(lines.CODE.values()) if k.startswith("land_"))
    comrades = sorted(lines_comrades.LINES["en"]) + ["c_advise"]
    return dict(leader=leader, crew=crew, landing=landing, comrades=comrades)


def test_every_key_of_the_later_systems_has_three_lines_in_each_major_army():
    from fow.data.phrases import P
    groups = later_keys()
    assert len(groups["leader"]) == 22 and len(groups["crew"]) == 40 and len(groups["landing"]) == 4 and \
        len(groups["comrades"]) == 42
    thin = [(nation, key, len(SD.pool(nation, key)[0])) for keys in groups.values() for key in keys
            for nation in MAJORS if len(SD.pool(nation, key)[0]) < 3]
    assert not thin, thin[:12]
    # what a man says of his leader is read straight from the first table, by language: three there too
    for key in groups["leader"]:
        if key.startswith(("about_leader_", "repute_")):
            for nation in MAJORS:
                assert len(P[key].get(lang(nation)) or ()) >= 3, (nation, key)
    # and nobody else is left with only English for them
    for nation in ("italy", "france", "poland", "finland", "hungary", "romania", "china"):
        for keys in groups.values():
            for key in keys:
                lines = SD.pool(nation, key)[0]
                assert len(lines) >= 2 and all(translate._tables(lang(nation)).get(x) for x in lines), (nation, key)


def test_the_keys_the_simulation_draws_from_keep_their_draw(g):
    """judgement and friction draw from P[key] with the game's dice: the list is the one they had as a fallback."""
    from fow import friction, judgement
    from fow.data import lines
    from fow.data.phrases import P
    for kind, (key, english) in judgement.ERR_LINES.items():
        assert P[key] == {"en": english} == {"en": lines.SIM_KEYS[key]}
    assert P[judgement.DOUBT[0]]["en"] == judgement.DOUBT[1] and P[judgement.TRUST[0]]["en"] == judgement.TRUST[1]
    assert P["o_halfhearted"]["en"] == friction.HALF
    # the draw is the same; the words are his own army's
    a = soldier(g, 13, 10, nation="germany", role="rifleman", rank=3)
    g.rng.seed(9)
    want = random.Random(9)
    want.choice(judgement.ERR_LINES["frontal"][1])
    judgement.say(g, a, *judgement.ERR_LINES["frontal"])
    assert g.rng.getstate() == want.getstate()
    assert shown(a, g.turn) in SD.pool("germany", "lead_frontal")[0] and tone_of(a) == "urgent"
    assert not set(SD.pool("germany", "lead_frontal")[0]) & set(judgement.ERR_LINES["frontal"][1])
    g.turn += 30
    judgement.say(g, a, *judgement.DOUBT)
    assert shown(a, g.turn) in SD.pool("germany", "men_doubt")[0] and tone_of(a) == "mutter"


def test_a_man_speaks_of_his_leader_in_his_own_language(g):
    from fow import people
    lead = soldier(g, 13, 10, nation="germany", role="rifleman", rank=4)
    man = soldier(g, 14, 10, nation="germany", role="rifleman", rank=1)
    sq = lead.squad
    man.squad = sq
    sq.members.append(man)
    sq.rep["regard"] = 60
    man.life = dict(people.life(man), temper="quiet")
    words = people.leader_words(g, man)
    de = [x.format(n=lead.last_name) for x in SD.pool("germany", "about_leader_fine")[0]]
    assert words in de and lead.last_name in words
    assert translate.english("germany", words) and lead.last_name in translate.english("germany", words)


def test_a_tank_crew_and_a_coxswain_speak_their_own_language_in_the_log(g):
    from fow.data import lines
    state = g.rng.getstate()
    english = "Turret's jammed!"
    said = {SD.said_in(g, "usa", "allies", english) for _ in range(12)}
    assert len(said) >= 3 and said <= set(SD.pool("usa", "v_turret_out")[0])
    german = {SD.said_in(g, "germany", "axis", english) for _ in range(12)}
    assert len(german) >= 3 and german <= set(SD.pool("germany", "v_turret_out")[0])
    translate.ACTIVE_SIDE, translate.ACTIVE_MODE, translate.PLAYER = "axis", "own", None
    try:
        both = SD.said_in(g, "germany", "axis", english)
        native, _, en = both.partition(" / ")
        assert native in german and en == lines.TR["de"][native]         # beside its English, your side translated
    finally:
        translate.ACTIVE_SIDE, translate.ACTIVE_MODE = None, "own"
    look = SD.said_in(g, "japan", "axis", "{n} {what} in line, coming in on {where}!", n=12, what="landing craft",
                      where="Dog Green")
    assert "12" in look and "Dog Green" in look and "{" not in look
    assert SD.said_in(g, "usa", "allies", "Nobody wrote this one down.") == "Nobody wrote this one down."
    assert g.rng.getstate() == state
    # every line the code has in English has its key, and vdamage still says those lines
    import inspect
    from fow import landing, vdamage
    src = inspect.getsource(vdamage) + inspect.getsource(landing)
    for text in lines.CODE:
        probe = "in line" if "{" in text else text.split("!")[0].split(", ")[0].split(" - ")[0]
        assert probe in src, text


def test_what_getting_better_feels_like_is_not_the_same_sentence_every_time(g):
    from fow import skills
    from fow.data.lines import NARRATION
    for k, first in skills.FEEL.items():
        assert NARRATION["feel_" + k][0] == first and len(NARRATION["feel_" + k]) >= 4
    state = g.rng.getstate()
    told = [SD.narrate(g, "feel_marksmanship", skills.FEEL["marksmanship"]) for _ in range(4)]
    assert sorted(told) == sorted(NARRATION["feel_marksmanship"])            # all four before any comes round again
    assert SD.narrate(g, "feel_nothing", "As it was.") == "As it was."
    assert g.rng.getstate() == state


def test_a_hungry_man_asks_and_his_mate_holds_it_out(g):
    a, o, lead = private(g, 13, 10), private(g, 14, 10), private(g, 13, 11)
    state = g.rng.getstate()
    before = (dict(a.ai), dict(o.ai))
    SD.asked(g, a, o, "hunger")
    assert shown(a, g.turn) in SD.pool("usa", "n_ask_food")[0]
    g.turn += 1
    SD.tick(g)
    assert shown(o, g.turn) in SD.pool("usa", "c_food")[0]
    g.turn += 200
    SD.shared(g, o, a)
    assert shown(o, g.turn) in SD.pool("usa", "n_share")[0]
    g.turn += 200
    a.squad.leader = lead
    lead.squad = a.squad
    a.squad.members.append(lead)
    SD.bedtime(g, a, a.squad)
    assert shown(lead, g.turn) in SD.pool("usa", "n_sleep")[0]
    assert g.rng.getstate() == state and before == (dict(a.ai), dict(o.ai))
