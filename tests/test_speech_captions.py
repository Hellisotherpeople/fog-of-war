"""Spoken dialogue remains readable without tying the interface to the simulation clock - and a bubble you
can read is a line you can hear, unless it is visibly marked as unvoiced."""
import pickle
from contextlib import contextmanager
from unittest.mock import Mock, patch

import numpy as np
import tcod

from scene import command_field, soldier
from scene import FakeApp
from fow import speech
from fow.audio import Audio, SR
from fow.constants import SCREEN_H, SCREEN_W, VIEW_H, VIEW_W
from fow.entities import Vehicle
from fow.play import PlayState
from fow.render import Camera


def console_text(con):
    return "\n".join("".join(chr(c) for c in row) for row in con.ch.T)


def deviceless(clip=None):
    """The real voice policy with no device, subprocess, model download or cloud dependency."""
    audio = Audio.__new__(Audio)
    audio.settings, audio.enabled = {}, True
    audio.voice_wait, audio.voice_until = [], []
    bank = Mock()
    bank.request.return_value = bank.vocal.return_value = clip
    audio._bank = Mock(return_value=bank)
    audio.play = Mock()
    return audio, bank


@contextmanager
def clock(now):
    """One wall clock for the screen and the speakers."""
    with patch("fow.audio.time.time", return_value=now), patch("fow.speech.time.monotonic", return_value=now):
        yield


def voices(g):
    return [e for e in g.audio_events if e[0] == "voice"]


def test_speech_is_readable_after_many_turns_with_sound_disabled_and_then_expires():
    g = command_field()
    a = soldier(g, 12, 10)
    app = FakeApp()
    app.settings.update(sound=False, voices=False)
    ps = PlayState(app, g)
    g.map.visible[:] = True
    con = tcod.console.Console(SCREEN_W, SCREEN_H, order="F")
    a.say("Keep your head down!", g.turn)
    g._collect_speech()
    g.turn += 20                         # moving/reloading can simulate this before the next frame
    with patch("fow.speech.time.monotonic", return_value=100):
        ps.render(con)
    assert "Keep your head down!" in console_text(con)
    with patch("fow.speech.time.monotonic", return_value=102):
        ps.render(con)
    assert "Keep your head down!" in console_text(con)
    with patch("fow.speech.time.monotonic", return_value=120):
        ps.render(con)
    assert "Keep your head down!" not in console_text(con)
    assert "_speech_captions" not in pickle.loads(pickle.dumps(g)).__dict__


def test_a_slow_voice_keeps_its_text_for_the_clip_and_one_that_never_comes_is_marked():
    g = command_field()
    late, never = soldier(g, 12, 10), soldier(g, 12, 16)
    g.map.visible[:] = True
    g.audio_events.clear()
    late.say("Watch the road!", g.turn)
    never.say("Mind the wire!", g.turn)
    g._collect_speech()
    con = tcod.console.Console(SCREEN_W, SCREEN_H, order="F")
    audio, bank = deviceless()
    rendered = {}
    bank.request.side_effect = lambda spk, text, *a, **k: rendered.get(text)
    with clock(100):
        speech.draw(con, g, Camera())
        audio._voice_events(g, g.player, voices(g))
    assert not audio.play.called and len(audio.voice_wait) == 2       # both still with the synthesiser
    rendered["Watch the road!"] = np.zeros(SR * 8, dtype=np.float32)  # a slow first synthesis, and a long clip
    with clock(101.5):
        audio._retry_voices(g, g.player)
    assert audio.play.call_count == 1 and len(audio.voice_wait) == 1
    with clock(103):                                                  # the other has kept everyone waiting too long
        audio._retry_voices(g, g.player)
        con.clear()
        speech.draw(con, g, Camera())
    heard, lost = g._speech_captions
    assert not audio.voice_wait and audio.play.call_count == 1
    assert heard.voiced and lost.voiced is False and lost.style == "unvoiced" and lost.hold <= speech.UNHEARD
    assert "Watch the road!" in console_text(con) and "Mind the wire!" in console_text(con)
    con.clear()
    with clock(108):                                                  # long past both reading times
        speech.draw(con, g, Camera())
    assert "Watch the road!" in console_text(con) and "Mind the wire!" not in console_text(con)


def test_when_eight_men_speak_at_once_every_bubble_is_heard_or_visibly_unvoiced():
    g = command_field()
    men = [soldier(g, 11 + i, 10 + i % 2) for i in range(8)]
    g.map.visible[:] = True
    g.audio_events.clear()
    for i, man in enumerate(men):
        man.say(f"Man {i} here!", g.turn, tone="urgent" if i == 7 else None)   # (the farthest gives an order)
    g._collect_speech()
    captions = list(g._speech_captions)
    assert len(captions) == len(voices(g)) == 8
    audio, _bank = deviceless(np.zeros(int(SR * .8), dtype=np.float32))        # every clip ready at once
    with clock(200):
        audio._voice_events(g, g.player, voices(g))
    at_once, most = audio.play.call_count, len(audio.voice_until)
    assert at_once == 3 and captions[7].voiced                # three at a time, and the order is one of them
    with clock(200.1):                                        # another order, with three voices in the air
        g.turn += 1
        g.audio_events.clear()
        men[0].say("On me!", g.turn, tone="urgent")
        g._collect_speech()
        captions.append(g._speech_captions[-1])
        audio._voice_events(g, g.player, voices(g))
    assert audio.play.call_count == at_once + 1               # heard over them, as your own voice would be
    for tick in range(2, 40):
        with clock(200 + tick * .1):
            audio._retry_voices(g, g.player)
            most = max(most, len(audio.voice_until))
    assert not audio.voice_wait and most <= 4
    assert all(c.voiced is not None for c in captions)        # heard, or marked: never an ordinary silent bubble
    assert sum(bool(c.voiced) for c in captions) > at_once + 1    # those that waited their turn were heard late
    quiet = [c for c in captions if c.voiced is False]
    assert quiet and all(c.style == "unvoiced" and c.hold <= speech.UNHEARD for c in quiet)


def test_fast_time_leaves_no_ordinary_bubble_without_a_voice():
    g = command_field()
    ps = PlayState(FakeApp(), g)
    watched, skipped, last = soldier(g, 12, 10), soldier(g, 12, 16), soldier(g, 20, 12)
    g.map.visible[:] = True
    g.audio_events.clear()
    watched.say("Keep your head down!", g.turn)
    g._collect_speech()
    speech.draw(tcod.console.Console(SCREEN_W, SCREEN_H, order="F"), g, Camera())
    g.audio_events.clear()                         # a second you watched: on the screen, its voice with the speakers
    g.turn += 1
    skipped.say("Mind the wire!", g.turn)
    g._collect_speech()
    ps._skip_replay()                              # a second that went by between frames
    g.turn += 1
    last.say("Hold up here!", g.turn)
    g._collect_speech()                            # the second the frame ends on
    assert {c.key[0] for c in g._speech_captions} == {watched.id, last.id}
    assert {e[7]["sid"] for e in voices(g)} == {last.id}


def test_hidden_and_distant_speakers_do_not_reveal_identity_or_position():
    g = command_field()
    hidden = soldier(g, 13, 10, nation="germany")
    far = soldier(g, 60, 50, nation="germany")
    g.map.visible[:] = False
    hidden.say("Halt!", g.turn)
    far.say("Faraway secret", g.turn, tone="talk")
    g._collect_speech()
    con = tcod.console.Console(SCREEN_W, SCREEN_H, order="F")
    speech.draw(con, g, Camera())
    assert not console_text(con).strip()  # unseen speech has no UI caption by default
    g.__dict__["_prefs"] = {"speech_captions": True}
    speech.draw(con, g, Camera())
    text = console_text(con)
    assert 'Nearby voice: "Halt!"' in text
    assert hidden.name not in text and "Faraway secret" not in text
    assert all(c.actor is None for c in g._speech_captions)
    assert not np.any(con.ch[:VIEW_W, :VIEW_H-5] != ord(" "))


def test_vehicle_crew_and_radio_have_visible_captions():
    g = command_field()
    app = FakeApp()
    PlayState(app, g)
    crew = soldier(g, 10, 10)
    v = Vehicle("m4", g.player.side, "usa", 10, 10)
    g.player.vehicle = crew.vehicle = v
    crew.say("Driver, stop!", g.turn)
    g._collect_speech()
    g.msg("HQ: 'Hold your position.'", "radio")
    con = tcod.console.Console(SCREEN_W, SCREEN_H, order="F")
    speech.draw(con, g, Camera())
    assert not console_text(con).strip()
    app.settings["speech_captions"] = True
    speech.draw(con, g, Camera())
    text = console_text(con)
    assert "Driver, stop!" in text and 'Radio: "Hold your position."' in text
    app.settings["speech_captions"] = False
    con.clear()
    speech.draw(con, g, Camera())
    assert not console_text(con).strip()


def test_effects_queue_cannot_silence_audible_speech_in_a_busy_battle():
    g = command_field()
    a = soldier(g,12,10)
    g.audio_events.clear()
    for _ in range(400):
        g.audio('gunfire',50,50)
    a.say('Keep moving!',g.turn)
    g._collect_speech()
    assert len(g.audio_events) == 400
    assert any(ev[0] == 'voice' and ev[7]['text'] == 'Keep moving!' for ev in g.audio_events)


def test_long_bubbles_wrap_at_zoomed_map_edges_without_overwriting_panels():
    g = command_field()
    a = soldier(g, 12, 10)
    b = soldier(g, 13, 10)
    g.map.visible[:] = True
    a.say("Stay under cover. The enemy machine gun is watching the road beyond that broken wall.", g.turn)
    b.say("I will cover you!", g.turn)
    g._collect_speech()
    cam = Camera()
    cam.configure(48, 22, 2, 2)
    cam.x0, cam.y0 = 12, 10
    con = tcod.console.Console(SCREEN_W, SCREEN_H, order="F")
    speech.draw(con, g, cam)
    text = console_text(con)
    assert "I will cover you!" in text  # the bubble that fits stays attached to its speaker
    assert "Stay under cover." not in text  # overflow must not become a UI caption by default
    con.clear()
    g.__dict__["_prefs"] = {"speech_captions": True}
    speech.draw(con, g, cam)
    text = console_text(con)
    assert "Stay under cover." in text and "broken wall." in text and "I will cover you!" in text
    assert np.all(con.ch[VIEW_W:, :] == ord(" "))
    assert np.all(con.ch[:, VIEW_H:] == ord(" "))


def test_words_with_no_voice_stay_readable_and_are_marked_unvoiced():
    g = command_field()
    a = soldier(g, 12, 10)
    g.map.visible[:] = True
    g.audio_events.clear()
    a.say("The bridge is mined.", g.turn, voice="", tone="talk")
    g._collect_speech()
    con = tcod.console.Console(SCREEN_W, SCREEN_H, order="F")
    speech.draw(con, g, Camera())
    caption = g._speech_captions[-1]
    assert "The bridge is mined." in console_text(con) and not voices(g)
    assert caption.voiced is False and caption.style == "unvoiced" and caption.hold >= 3.5   # pale, but left to be read
    g.__dict__["_prefs"] = {"voices": False}       # with the voices off every bubble is silent: none is singled out
    a.say("The road is clear.", g.turn, voice="", tone="talk")
    g._collect_speech()
    assert g._speech_captions[-1].voiced is None


def test_many_distant_voices_cannot_displace_an_audible_nearby_line():
    g = command_field()
    a = soldier(g,12,10)
    g.audio_events.clear()
    a.say("Stay with me!",g.turn)
    g._collect_speech()
    near = g.audio_events[-1]
    far = [("voice",None,1000+i,1000,50,0,g.turn,dict(text="Distant",nation="germany",sid=500+i))
           for i in range(30)]
    audio = Audio.__new__(Audio)
    audio.voice_wait = []
    audio._retry_voices = Mock()
    audio._voice_events(g,g.player,[near]+far)
    assert [ev[7]['text'] for _,ev in audio.voice_wait] == ["Stay with me!"]


def test_pending_voice_keeps_its_world_position_across_boundary_and_back():
    from test_streaming import world, reframe
    g,ps,landscape = world()
    g.audio_events.clear()
    g.audio('voice',g.player.x+2,g.player.y,66,extra=dict(text='Over here!',sid=123,nation='usa'))
    queued = g.audio_events[-1]       # the audio worker may already hold this tuple
    original = queued[7]['speech_world']
    for step in (30,-30):
        reframe(g,landscape,step,0)
        point = speech.event_position(g,queued)
        assert landscape.world_pos(*point) == original
        assert landscape.world_pos(*g.audio_events[-1][2:4]) == original
    assert speech.voice_level(g.player,*point,66,queued[7])[1] >= .015


def test_live_tts_line_is_promoted_ahead_of_background_warming(tmp_path):
    from fow.voice import VoiceBank, Speaker
    with patch('fow.voice.VoiceBank.WORKERS',0), patch('fow.voice.CACHE_DIR',str(tmp_path)), \
         patch('fow.voice.find_synth',return_value=Mock(name='test')), patch('fow.neural_voice.available',return_value=False):
        bank = VoiceBank(engine='system')
    speaker = Speaker('test',0,1.,False,'en_US')
    bank.request(speaker,'Watch the road!','shout',warm=True)
    bank.request(speaker,'Watch the road!','shout')
    assert bank.jobs.get_nowait()[0] == 0    # formerly remained behind every queued background line
