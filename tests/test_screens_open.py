"""Screens a player can reach open and draw: the ones that once did not."""
import tcod

from fow.constants import SCREEN_H, SCREEN_W
from scene import FakeApp, field, man, play


def console():
    return tcod.console.Console(SCREEN_W, SCREEN_H, order="F")


def test_a_box_handed_plain_sentences_is_still_drawn():
    # (a comrade's request is wrapped text, not words-and-colour pairs: Talk on it used to stop the game)
    from fow.render import Popup, draw_popup
    pop = Popup("Cpl. Miller", [("Two men, go.", "yes", None, True), ("He stays.", "no", None, True)], (10, 10),
                lines=["Permission to ask something. Thompson can't walk. Two", "men to carry him back?",
                       ("It costs political credit.", "info")], width=60)       # (... or a kind where the colour goes)
    assert all(len(ln) == 2 for ln in pop.lines)
    draw_popup(console(), pop)


def test_talking_to_whoever_is_beside_you_draws_every_box_it_opens():
    import tcod.event as E
    from fow.play import Key
    g = field(role="squad_leader", seed=3)
    p = g.player
    mate = man(g, p.x + 1, p.y)
    ps = play(g)
    con = console()
    ps.on_key(Key(char="E"))
    for _ in range(4):                                  # the first box, then whatever the first answers open
        ps.render(con)
        if not ps.popups:
            break
        ps.on_key(Key(sym=E.KeySym.RETURN))
    assert mate.alive


def test_every_entry_on_the_title_menu_that_opens_a_screen_opens_it():
    from fow.ui import MainMenuState
    app = FakeApp()
    menu = MainMenuState(app)
    app.states = [menu]
    con = console()
    menu.render(con)
    for value in ("help", "memorial", "options"):
        assert value in [o[1] for o in menu.options]
        app.states = [menu]
        menu.choose(value)
        assert app.states[-1] is not menu
        app.states[-1].render(con)


def test_the_briefing_can_be_read_over_the_map_and_gone_back_to():
    import tcod.event as E
    from fow.play import Key
    from fow.ui import BriefingState, OvermapState
    from scene import Game
    app = FakeApp()
    app.settings = dict(app.settings)
    g = Game("bocage44", "usa", "rifleman", seed=2, setup=dict(battlefield="standard"))
    brief = BriefingState(app, g)
    app.states = [brief]
    con = console()
    brief.render(con)
    brief.on_key(Key(char="m"))
    assert isinstance(app.states[-1], OvermapState)
    app.states[-1].render(con)
    app.states[-1].on_key(Key(sym=E.KeySym.ESCAPE))
    assert app.states[-1] is brief


def test_the_floor_you_are_on_is_drawn_upstairs_and_in_the_cellar():
    # (in text, the storey's plan was laid over the ground with its rows and columns the wrong way round: a
    # view wider than it is tall - any view - stopped the game the moment you climbed the stairs)
    from scene import house, put
    g = field()
    hs = house(g, 20, 20, cellar=True)
    ps = play(g)
    con = console()
    for z in (1, -1):
        put(g, g.player, *hs.inside, z)
        ps.render(con)
        x, y = ps.cam.to_text(*hs.inside)
        assert chr(con.ch[x, y]) == "@"                  # you, where the room is - not somewhere across the map


def test_a_cut_down_sweep_of_the_screens_finds_nothing_broken(tmp_path):
    # tools/sweep_screens.py --quick: an officer with a sergeant waiting on his answer, the keys that open the
    # boxes and the screens and every entry of each, and the title's menus, drawn in sprites and in text - through
    # the window's own key handling, so a key the window never passes on is found too.  (In a process of its own:
    # it has a window, and what a window switches on is not for the next test to find.)
    import os
    import subprocess
    import sys
    tool = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "sweep_screens.py")
    done = subprocess.run([sys.executable, tool, "--quick"], capture_output=True, text=True,
                          env=dict(os.environ, FOW_HOME=str(tmp_path)))
    assert done.returncode == 0 and "nothing broke" in done.stdout, done.stdout[-3000:] + done.stderr[-2000:]
