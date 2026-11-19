"""A sailor chooses his ship and an airman his aircraft, and the game that starts honours it."""
import hashlib

import pytest
import tcod
import tcod.event as E

from scene import FakeApp, Game, play, turns
from fow import berths, runcode
from fow.constants import SCREEN_W, SCREEN_H
from fow.data.ships import SHIPS
from fow.data.theatres import THEATRES, theatre_year
from fow.play import Key
from fow.ui import CreatorState

ENTER, DOWN, ESC = Key(sym=E.KeySym.RETURN), Key(sym=E.KeySym.DOWN), Key(sym=E.KeySym.ESCAPE)
NAVIES = [("guadalcanal42", "usa"), ("sicily43", "uk"), ("okinawa45", "japan"), ("bocage44", "germany")]
AIR_FORCES = [("france40", "uk"), ("kursk43", "ussr"), ("guadalcanal42", "japan"), ("bocage44", "usa")]


def creator(**choices):
    app = FakeApp()
    app.started = []
    app.start_game = lambda th, nat, role, setup: app.started.append((th, nat, role, setup))
    c = CreatorState(app)
    app.push(c)
    for k, val in choices.items():
        c.v[k] = val
        c._fixup(k)
    return app, c


def goto(c, key):
    c.sel = next(i for i, r in enumerate(c.ROWS) if r[0] == key)


def label(c, key, value):
    """What the form calls that choice."""
    return next(o[0] for o in c.options(key) if o[1] == value)


def pick(app, value):
    menu = app.states[-1]
    menu.sel = next(i for i, r in enumerate(menu.rows) if r["value"] == value)
    menu.on_key(ENTER)


def console_text(state):
    con = tcod.console.Console(SCREEN_W, SCREEN_H, order="F")
    state.render(con)
    return ["".join(chr(c) for c in con.ch[:, y]) for y in range(SCREEN_H)]


def begin(app, seed=3):
    th, nat, role, setup = app.started[-1]
    return Game(th, nat, role, seed=seed, setup=dict(setup, battlefield="standard"))


# ---------------------------------------------------------------------------------------------- what is offered, sails
@pytest.mark.parametrize("theatre,nation", NAVIES)
def test_every_ship_offered_can_be_joined_at_the_chosen_station(theatre, nation):
    app, c = creator(theatre=theatre, nation=nation, service="navy")
    ships = [o[1] for o in c.options("ship")]
    assert ships[0] is None and len(ships) > 2
    year = theatre_year(THEATRES[theatre])
    assert set(ships[1:]) <= {s["id"] for s in berths.ships(nation, year)}
    seen = set()
    for i, sid in enumerate(ships[1:]):
        c.v.update(ship=sid, role="default", station=None, scenario="random")
        c._fixup("ship")
        posts = [o[1] for o in c.options("station")][1:]
        assert posts, sid
        post = posts[i % len(posts)]
        seen.add(post)
        c.v["station"] = post
        c._fixup("station")
        assert c.v["role"] != "default"                     # the station named a rate
        c.start()
        assert app.started[-1][3]["ship"] == sid and app.started[-1][3]["station"] == post
        g = begin(app)
        ab = g.aboard
        assert g.domain == "aboard" and g.skysea.player_ship.sid == sid, (sid, g.scenario, g.domain)
        assert g.scenario[4:] in berths.ship_missions(g.skysea.player_ship.cls)
        deck, x, y, kind = ab["battle_station"]
        assert kind == post and ab["watch_station"] == ab["battle_station"] and ab["deck"] == deck
        assert max(abs(g.player.x - x), abs(g.player.y - y)) <= 3
        turns(g, 1)
        assert g.player.alive and g.skysea.player_ship.sid == sid and g.aboard["battle_station"][3] == post
    assert len(seen) >= 4


@pytest.mark.parametrize("theatre,nation", AIR_FORCES)
def test_every_aircraft_offered_can_be_flown_from_the_chosen_seat(theatre, nation):
    app, c = creator(theatre=theatre, nation=nation, service="air")
    types = [o[1] for o in c.options("aircraft")]
    assert types[0] is None and len(types) > 2
    for i, aid in enumerate(types[1:]):
        c.v.update(aircraft=aid, role="default", station=None, scenario="random")
        c._fixup("aircraft")
        seats = [o[1] for o in c.options("station")][1:]
        assert seats == berths.seats(berths.AIRCRAFT[aid])
        seat = seats[i % len(seats)]
        c.v["station"] = seat
        c._fixup("station")
        c.start()
        g = begin(app)
        ss = g.skysea
        assert ss is not None and ss.player_plane.at_id == aid, (aid, g.scenario, g.domain)
        assert g.scenario[4:] in berths.air_missions(ss.player_plane and berths.AIRCRAFT[aid], nation, g.year)
        if len(seats) > 1:
            assert g.domain == "aboard" and g.player.ai["station"] == seat
            x, y = g.aboard["meta"]["stations"][seat]
            assert max(abs(g.player.x - x), abs(g.player.y - y)) <= 2
        else:
            assert g.domain == "air" and ss.station == "pilot"
        turns(g, 1)
        assert g.skysea.player_plane.at_id == aid


def test_aircraft_alone_gives_a_trade_with_a_seat_in_her():
    app, c = creator(theatre="france40", nation="uk", service="air")
    c.v["aircraft"] = "spitfire"
    c._fixup("aircraft")
    c.start()
    assert app.started[-1][2] == "fighter_pilot"
    g = begin(app)
    assert g.skysea.player_plane.at_id == "spitfire" and g.skysea.station == "pilot"


def test_a_named_ship_is_the_ship_you_join():
    app, c = creator(theatre="okinawa45", nation="usa", service="navy")
    c.v["ship"] = "essex"
    c._fixup("ship")
    names = [o[1] for o in c.options("ship_name")]
    assert names[0] is None and "USS Enterprise" in names
    c.v["ship_name"] = "USS Enterprise"
    c._fixup("ship_name")
    c.start()
    g = begin(app)
    assert g.skysea.player_ship.name == "USS Enterprise" and g.skysea.player_ship.sid == "essex"
    assert any("USS Enterprise" in line for line in g.briefing)
    from fow import aboard
    assert "USS Enterprise" in aboard.status_line(g)


# ---------------------------------------------------------------------------------------------- nothing chosen, nothing changed
def _dice(g):
    return hashlib.sha1(repr(g.rng.getstate()).encode()).hexdigest()[:16]


def _fresh_ids():
    """Each start from the same counters (ids stagger duties and break ties: see conftest.py)."""
    import itertools
    from fow import entities
    from fow.ai import Squad
    from fow.skysea import Plane, Ship
    entities._ids = itertools.count(1)
    Squad._next = Plane._next = Ship._next = 1


def snap(theatre, nation, service, scenario, role, seed, **extra):
    """What a start gives, and the dice as they lay when the service first had a say (`pre`) and at the end."""
    from fow import scenarios as SC
    _fresh_ids()
    pre = []
    keep = SC.pick_service_mission, SC._launch_service

    def first(fn):
        def inner(game, *a):
            if not pre:
                pre.append(_dice(game))
            return fn(game, *a)
        return inner
    SC.pick_service_mission, SC._launch_service = first(keep[0]), first(keep[1])
    try:
        g = Game(theatre, nation, role, seed=seed, setup=dict(service=service, scenario=scenario,
                                                              battlefield="standard", **extra))
    finally:
        SC.pick_service_mission, SC._launch_service = keep
    ss, ab, p = g.skysea, g.__dict__.get("aboard") or {}, g.player
    d = dict(pre=pre[0], scenario=g.scenario, role=p.role, pos=[p.x, p.y], rng=_dice(g))
    if ss is not None and ss.player_ship is not None:
        d.update(ship=ss.player_ship.sid, ship_name=ss.player_ship.name, battle=list(ab["battle_station"]),
                 watch=list(ab["watch_station"]))
    if ss is not None and ss.player_plane is not None:
        d["aircraft"] = ss.player_plane.at_id
        if p.ai.get("station"):
            d["seat"] = p.ai["station"]
    return d


# (a navy and an air force, each once left wholly to chance and once with the mission and the trade named)
CASES = [("guadalcanal42", "japan", "navy", "random", None, 1), ("bocage44", "germany", "navy", "sea:sub", "sub_commander", 2),
         ("france40", "germany", "air", "random", None, 1), ("bocage44", "usa", "air", "air:strategic", "bombardier", 1)]


@pytest.mark.parametrize("case", CASES, ids=lambda c: "-".join(str(x) for x in c))
def test_let_the_service_decide_is_the_same_as_saying_nothing(case):
    """Leaving the choice to the service, said out loud, starts exactly the game that saying nothing does:
    the same ship, the same station and the same dice afterwards."""
    plain = snap(*case)
    assert snap(*case, ship=None, ship_name=None, aircraft=None, station=None) == plain


def test_quick_start_is_still_one_keypress_past_the_service():
    app, c = creator(theatre="guadalcanal42", nation="usa")
    goto(c, "service")
    c.on_key(ENTER)
    pick_service = app.states[-1]
    pick_service.sel = next(i for i, o in enumerate(pick_service.options) if o[1] == "navy")
    pick_service.on_key(ENTER)
    ship_screen = app.states[-1]
    assert ship_screen is not pick_service and ship_screen.rows[0]["value"] is None and ship_screen.sel == 0
    assert c.ROWS[c.sel][0] == "ship"
    ship_screen.on_key(ENTER)                               # "Let the navy decide"
    assert app.states[-1] is c and c.v["ship"] is None and c.v["station"] is None
    c.start()
    setup = app.started[-1][3]
    assert setup["ship"] is None and setup["station"] is None and setup["service"] == "navy"


# ---------------------------------------------------------------------------------------------- one choice narrows another
def test_a_mission_filters_the_ships_and_a_ship_filters_the_missions():
    app, c = creator(theatre="okinawa45", nation="usa", service="navy")
    everything = [o[1] for o in c.options("ship")]
    mission = label(c, "scenario", "sea:carrier")
    c.v["scenario"] = "sea:carrier"
    c._fixup("scenario")
    rows, notes = c._berth_rows("ship")
    assert {SHIPS[r["value"]]["cls"] for r in rows[1:]} == {"cv", "cve"} and len(rows) < len(everything)
    assert any(mission in n for n in notes)                 # (and the screen says which mission did the narrowing)
    goto(c, "ship")
    c.on_key(ENTER)
    assert any(mission in line for line in console_text(app.states[-1]))
    app.states[-1].on_key(ESC)
    # the other way: a submarine offers the submarine patrol and explains the rest
    c.v["scenario"] = "random"
    c._fixup("scenario")
    c.v["ship"] = "gato"
    c._fixup("ship")
    assert [o[1] for o in c.options("scenario")] == ["random", "sea:sub"]
    goto(c, "scenario")
    c.on_key(ENTER)
    menu = app.states[-1]
    refused = next(r for r in menu.rows if r["value"] == "sea:carrier")
    assert SHIPS["gato"]["name"] in refused["why"]
    pick(app, "sea:carrier")                                # greyed: it stays on the screen and says why
    assert app.states[-1] is menu and menu.note and c.v["scenario"] == "random"
    pick(app, "sea:sub")
    assert c.v["scenario"] == "sea:sub" and c.v["ship"] == "gato"
    # a ship chosen while a mission she isn't sent on stands: the mission gives way, and says so
    c.v["scenario"] = "sea:sub"
    c.v["ship"] = "fletcher"
    c.notice = ""
    c._fixup("ship")
    assert c.v["scenario"] == "random" and c.notice


def test_an_aircraft_that_cannot_fly_the_mission_is_greyed_with_the_reason():
    app, c = creator(theatre="guadalcanal42", nation="japan", service="air")
    c.v["scenario"] = "air:torpedo"
    c._fixup("scenario")
    rows, notes = c._berth_rows("aircraft")
    by = {r["value"]: r for r in rows}
    assert by["b5n"]["why"] is None and by["zero"]["why"]
    assert [o[1] for o in c.options("aircraft")] == [None, "b5n"]
    goto(c, "aircraft")
    c.on_key(ENTER)
    menu = app.states[-1]
    pick(app, "zero")
    assert app.states[-1] is menu and menu.note and c.v["aircraft"] is None
    pick(app, "b5n")
    seats = app.states[-1]                                  # then the seat, asked outright
    assert c.v["aircraft"] == "b5n" and seats is not menu and "rear gunner" in [r["value"] for r in seats.rows]
    pick(app, "rear gunner")
    assert c.v["station"] == "rear gunner" and c.v["role"] == "air_gunner" and app.states[-1] is c
    assert [o[1] for o in c.options("scenario")] == ["random", "air:torpedo"]


def test_a_trade_narrows_ships_and_seats():
    app, c = creator(theatre="bocage44", nation="germany", service="navy", role="sub_commander")
    assert {SHIPS[s]["cls"] for s in [o[1] for o in c.options("ship")][1:]} == {"ss"}
    assert next(r["why"] for r in c._berth_rows("ship")[0] if r["value"] == "bismarck")      # (greyed, with the reason)
    app, c = creator(theatre="bocage44", nation="usa", service="air", role="air_gunner")
    assert "p51" not in [o[1] for o in c.options("aircraft")]
    c.v["aircraft"] = "b17"
    c._fixup("aircraft")
    seats = [o[1] for o in c.options("station")]
    assert "tail gunner" in seats and "pilot" not in seats and "bombardier" not in seats
    # changing your trade afterwards gives up a berth it can't hold
    app, c = creator(theatre="bocage44", nation="germany", service="navy")
    c.v["ship"] = "bismarck"
    c._fixup("ship")
    c.v["role"] = "sub_commander"
    c.notice = ""
    c._fixup("role")
    assert c.v["ship"] is None and c.notice


def test_no_sea_and_no_ships_are_said_plainly():
    app, c = creator(theatre="kursk43", nation="ussr", service="navy")
    rows, notes = c._berth_rows("ship")
    assert [o[1] for o in c.options("ship")] == [None]
    assert len(rows) > 1 and all(r["why"] for r in rows[1:]) and len({r["why"] for r in rows[1:]}) == 1
    assert notes                                            # every ship greyed for the one reason, and a line saying so
    g = Game("kursk43", "ussr", "sailor", seed=2, setup=dict(service="navy", scenario="random", battlefield="standard",
                                                             seamless=False))
    assert g.domain == "land"                               # (which is what the old start did there, unannounced)
    app, c = creator(theatre="changsha41", nation="china", service="navy")
    rows, notes = c._berth_rows("ship")
    assert len(rows) == 1 and notes


def test_a_ship_names_her_navy_and_a_battle_she_was_at():
    app, c = creator(service="navy")
    goto(c, "ship")
    c.on_key(ENTER)
    menu = app.states[-1]
    for ch in "/yamato":
        menu.on_key(Key(char=ch))
    assert [menu.rows[i]["head"] for i in menu._indices()] == [SHIPS["yamato"]["name"]]
    menu.on_key(ENTER)
    assert c.v["ship"] == "yamato" and c.v["nation"] == "japan" and c.v["side"] == "axis"
    app.states[-1].on_key(ENTER)                            # the station: as the ship assigns
    for _ in range(6):
        c.start()
        th, nat, role, setup = app.started[-1]
        assert nat == "japan" and berths.at_battle("navy", "yamato", "japan", THEATRES[th])


# ---------------------------------------------------------------------------------------------- the screens themselves
@pytest.mark.parametrize("service,theatre,nation,key", [("navy", "okinawa45", "usa", "ship"),
                                                        ("air", "bocage44", "usa", "aircraft")])
def test_every_row_fits_its_column(service, theatre, nation, key):
    app, c = creator(theatre=theatre, nation=nation, service=service)
    goto(c, key)
    c.on_key(ENTER)
    menu = app.states[-1]
    for i, r in enumerate(menu.rows):
        menu.sel = i
        lines = console_text(menu)
        frame = [line for line in lines if "│" in line]
        assert frame and all(line.rstrip().endswith(("│", "┐", "┘")) and line.count("│") == 2 for line in frame), r["head"]
        assert not lines[SCREEN_H - 1].strip()
        if i:
            body = "\n".join(lines)
            assert r["head"] in body and r["figures"][0][1] in body
    # the station screen of each, too
    for o in c.options(key)[1:]:
        c.v[key] = o[1]
        c._fixup(key)
        c._open_berth("station")
        lines = console_text(app.states[-1])
        assert all(line.rstrip().endswith(("│", "┐", "┘")) for line in lines if "│" in line)
        app.pop()


def test_mouse_search_and_the_screen_reader_get_the_same_list(capsys):
    app, c = creator(theatre="okinawa45", nation="usa", service="navy")
    app.settings["screen_reader"] = True
    goto(c, "ship")
    c.on_key(ENTER)
    menu = app.states[-1]
    for ch in "/iowa":
        menu.on_key(Key(char=ch))
    console_text(menu)
    y = next(y for y, i in menu.item_rows.items() if menu.rows[i]["value"] == "iowa")
    menu.on_mouse_motion(8, y)
    heard = capsys.readouterr().out
    iowa = next(r for r in menu.rows if r["value"] == "iowa")
    assert iowa["head"] in heard and all(figure in heard for _name, figure in iowa["figures"][:2])
    menu.on_click(8, y, 1)
    station = app.states[-1]
    assert c.v["ship"] == "iowa" and station is not menu and station is not c
    console_text(station)
    y = next(y for y, i in station.item_rows.items() if station.rows[i]["value"] == "gun")
    station.on_mouse_motion(8, y)
    station.on_click(8, y, 1)
    assert c.v["station"] == "gun" and app.states[-1] is c
    heard = capsys.readouterr().out
    assert next(r for r in station.rows if r["value"] == "gun")["head"] in heard
    # what cannot be had is spoken with its reason
    c.v.update(role="ship_captain")
    c._fixup("role")
    c._open_berth("station")
    station = app.states[-1]
    station.sel = next(i for i, r in enumerate(station.rows) if r["value"] == "engine")
    station.on_key(ENTER)
    assert app.states[-1] is station
    assert station.rows[station.sel]["why"] in capsys.readouterr().out
    assert any(iowa["head"] in line for line in console_text(c))


def test_the_form_names_ship_and_station_before_the_start():
    app, c = creator(theatre="okinawa45", nation="usa", service="navy")
    c.v["ship"] = "fletcher"
    c._fixup("ship")
    c.v["station"] = "torpedo"
    c._fixup("station")
    goto(c, "start")
    text = "\n".join(console_text(c))
    assert SHIPS["fletcher"]["name"] in text and label(c, "station", "torpedo") in text
    assert "Vehicle" not in text                            # a sailor is not asked about tanks
    app, c = creator(theatre="okinawa45", nation="usa")
    assert [r[0] for r in c.ROWS] == [r[0] for r in CreatorState.ROWS]       # the army's form is as it was


def test_asking_the_way_aboard_is_not_a_crash():
    """X (where is the aid post, the dump...) on a deck or in a fuselage, where the army has no posts."""
    for theatre, role, setup in (("okinawa45", "sailor", dict(service="navy", ship="fletcher", station="gun")),
                                 ("bocage44", "air_gunner", dict(service="air", aircraft="b17"))):
        g = Game(theatre, "usa", role, seed=4, setup=dict(setup, scenario="random", battlefield="standard"))
        ps = play(g)
        assert g.domain == "aboard"
        ps.on_key(Key(char="X"))


# ---------------------------------------------------------------------------------------------- codes and slots
def test_the_run_code_carries_the_ship_and_the_station(tmp_path, monkeypatch):
    app, c = creator(theatre="sicily43", nation="uk", service="navy")
    c.v["ship"] = "kgv"
    c._fixup("ship")
    c.v["ship_name"] = "HMS Warspite"
    c.v["station"] = "lookout"
    c._fixup("station")
    c.start()
    th, nat, role, setup = app.started[-1]
    code = runcode.make(11, th, nat, role, setup)
    d = runcode.parse(code)
    assert (d["theatre"], d["nation"], d["role"]) == (th, nat, role)
    assert {k: d["setup"][k] for k in ("ship", "ship_name", "station", "service")} == \
        dict(ship="kgv", ship_name="HMS Warspite", station="lookout", service="navy")
    g = Game(d["theatre"], d["nation"], d["role"], seed=d["seed"], setup=dict(d["setup"], battlefield="standard"))
    assert g.skysea.player_ship.sid == "kgv" and g.skysea.player_ship.name == "HMS Warspite"
    assert g.aboard["battle_station"][3] == "lookout"
    # typed into another creator, the code fills in the same berth
    app2, c2 = creator()
    c2.v["code"] = code
    c2._apply_code()
    assert c2.v["service"] == "navy" and c2.v["ship"] == "kgv" and c2.v["station"] == "lookout"
    assert c2.v["ship_name"] == "HMS Warspite" and ("ship", "Ship") in c2.ROWS
    # an airman's
    code = runcode.make(5, "bocage44", "usa", "air_gunner", dict(service="air", scenario="air:strategic",
                                                                aircraft="b17", station="ball turret"))
    d = runcode.parse(code)
    g = Game(d["theatre"], d["nation"], d["role"], seed=d["seed"], setup=dict(d["setup"], battlefield="standard"))
    assert g.skysea.player_plane.at_id == "b17" and g.player.ai["station"] == "ball turret"
    from fow import aboard
    fortress = berths.AIRCRAFT["b17"].name
    assert fortress in aboard.status_line(g) and "ball turret" in aboard.status_line(g)
    # and the list of runs says where he is
    from fow import runs
    monkeypatch.setattr(runs, "INDEX", str(tmp_path / "runs.json"), raising=False)
    berth = runs._berth(g)
    assert fortress in berth and "ball turret" in berth
    assert berth in runs.describe(dict(name="A", rank="Sgt.", role="Air gunner", berth=berth))
    # an army code is no longer than it was: the new keys ride only with a navy or air career
    app3, c3 = creator(theatre="bocage44", nation="usa")
    c3.start()
    assert not {"ship", "ship_name", "aircraft"} & set(app3.started[-1][3])

