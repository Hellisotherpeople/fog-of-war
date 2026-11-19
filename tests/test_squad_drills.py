"""Cover me and break contact are one key, no menu - and they reach the section."""
import os
import sys
import tempfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("FOW_HOME", tempfile.mkdtemp(prefix="fow_home_"))

from test_smoke import FakeApp, Game  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fow.play import PlayState  # noqa: E402


def _led(seed=3):
    g = Game("bocage44", "usa", "rifleman", seed=seed, setup={"battlefield": "standard"})
    p = g.player
    p.squad.player_led = True
    p.squad.leader = p
    return g, p, PlayState(FakeApp(), g)


def test_cover_me_holds_the_section_and_puts_them_on_watch():
    g, p, ps = _led()
    ps.cmd_cover_me()
    sq = p.squad
    assert sq.order.drill == "cover_me" and sq.order.kind == "hold"
    assert any(m.ai.get("cover_for", 0) > g.turn for m in sq.members if m is not p)


def test_withdraw_breaks_contact_toward_a_cover_point():
    g, p, ps = _led()
    ps._withdrawal_point = lambda: (p.x, p.y - 5)
    ps.cmd_withdraw_with_me()
    assert p.squad.order.drill == "break_contact" and p.squad.order.kind == "retreat"
    assert ps.travel_path


def test_the_situation_line_names_the_direction_and_what_was_exposed():
    g, p, _ps = _led()
    from fow.senses import direction_word
    line = g._situation_line(p, None, (p.x + 8, p.y))
    assert direction_word(8, 0) in line
    assert "you were" in line and ("cover" in line or "open" in line)


def test_not_leading_says_so(monkeypatch):
    g, p, ps = _led()
    p.squad.player_led = False
    p.squad = None
    ps.cmd_cover_me()
    assert any("not leading" in m.text for m in g.messages)
