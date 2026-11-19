"""Command friction, renown, the lull, the manual, packs, fronts, saves and accessibility."""
from __future__ import annotations

from scene import field, man, section, wounded

from fow import consolidate, friction, manual, packs, renown, sleep, weather, weather_director
from fow.ai import Order


def test_a_good_trusted_leader_finds_a_better_way():
    def better_ways(leadership, opinion, n=200):
        g = field(nation="germany", role="squad_leader")
        sq = section(g, 20, 10)
        ld = sq.leader
        ld.skills["leadership"], ld.ai["op"], sq.morale = leadership, opinion, 70
        for m in sq.members:                        # (pouches empty: an assault as ordered would be thrown away)
            for i in list(m.inv):
                if i.t.kind in ("mag", "ammo", "clip"):
                    i.loaded = 0
                    i.count = 0
        found = 0
        for _ in range(n):
            job = dict(kind="attack", channel="voice",
                       order=Order("attack", target=(40, 10), issued=g.turn, src="player"))
            assert friction.receive(g, sq, job)
            if job.get("improvised"):
                found += 1
                assert job["order"].mod.get("fire", 0) > 0 and job.get("friction")     # and he says so
        return found / n
    good, poor = better_ways(9.0, 80), better_ways(1.0, -80)
    assert good > 0.5 and good > poor + 0.15, (good, poor)


def test_renown_rises_and_makes_you_a_target():
    g = field()
    p = g.player
    s0, t0 = renown.state(g)["score"], renown.threat(g, p)
    for _ in range(10):
        renown.event(g, "kill")
    assert renown.state(g)["score"] > s0 and renown.threat(g, p) > t0


def test_the_lull_sets_chores_and_ends():
    g = field()
    p = g.player
    sq = p.squad
    mates = [man(g, p.x + i, p.y, squad=sq) for i in (1, 2, 3)]
    mates[0].morale = 100                           # (the steadiest man)
    consolidate.begin(g, sq)
    assert sq.rep.get("consolidate")
    chores = {m.id: m.ai["after"][0] for m in sq.members}
    assert chores[mates[0].id] == "watch" and list(chores.values()).count("watch") == 1
    assert set(chores.values()) == {"watch", "ammo"}        # nobody hurt, nobody dead: they top up
    consolidate.end(g, sq)
    assert sq.rep.get("consolidate") is None and sq.rep.get("consolidated") is not None
    assert not any(m.ai.get("after") for m in sq.members)
    # A man down on the ground they hold comes before the pouches.
    wounded(g, p.x + 2, p.y + 2, part="l_leg", down=True)
    consolidate.begin(g, sq)
    assert {m.ai["after"][0] for m in sq.members} == {"watch", "dress"}


def test_manual_page_unlocks_on_the_trigger():
    g = field()
    assert "armour" not in manual.unlocked(g)
    manual.unlock(g, "vehicle")
    assert "armour" in manual.unlocked(g)
    manual.unlock(g, "vehicle")
    assert manual.unlocked(g).count("armour") == 1


def test_a_pack_adds_a_theatre_and_a_quote(tmp_path, monkeypatch):
    monkeypatch.setattr(packs, "SHIPPED", tmp_path)
    monkeypatch.setattr(packs, "USER", tmp_path)
    import json
    (tmp_path / "p.json").write_text(json.dumps({
        "name": "T",
        "theatres": {"packland45": {"name": "Packland", "battle": "A field", "date": [1945, 1, 1, 6, 0],
                                    "climate": "winter",
                                    "sides": {"allies": [["usa", 1]], "axis": [["germany", 1]]}}},
        "quotes": [[["general"], "A quote.", "Someone", "A bio."]],
    }), encoding="utf-8")
    errs = packs.load_all(force=True)
    assert not errs
    from fow.data.theatres import THEATRES
    from fow.quotes import Q
    assert "packland45" in THEATRES and Q[-1][0][0] == "general"
    THEATRES.pop("packland45", None)               # (later tests iterate every theatre)


def test_storm_warning_and_stand_to():
    g = field(hour=weather_director.STAND_HOURS[0])
    p = g.player
    mate = man(g, p.x + 1, p.y, squad=p.squad)
    w = weather.state(g)
    g.weather = w["kind"] = "clear"
    w["coming"] = "storm"
    g.turn = (g.turn // 60 + 1) * 60                # (the director looks up once a minute)
    w["next"] = g.turn + 300
    assert sleep.begin(g, p) and sleep.begin(g, mate)
    weather_director.tick(g)
    assert any(m.text in weather_director.WARN["storm"] for m in g.messages)
    assert not sleep.asleep(p) and not sleep.asleep(mate)           # first light: everybody up
    assert mate.ai["stand_to"] > g.turn
    assert sleep.begin(g, mate)
    weather_director.tick(g)
    assert sleep.asleep(mate)                       # (once for that dawn, not every minute of it)


def test_high_contrast_and_screen_reader_do_not_crash(capsys):
    import tcod
    from fow.contrast import apply
    con = tcod.console.Console(20, 5, order="F")
    con.print(1, 1, "hello", fg=(120, 90, 70), bg=(20, 20, 10))
    apply(con)
    assert int(con.rgb["fg"][1, 1, 0]) >= 120
    from fow import screenreader
    g = field()
    screenreader.status(g)
    assert g.player.name in capsys.readouterr().out          # (who he is, read out)
