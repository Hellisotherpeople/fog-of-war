"""Every man his own face: his for good, drawn without the battle's dice, and cheap on the map."""
from __future__ import annotations

import os
import tempfile

import numpy as np

from fow import figures, icons, looks
from fow.game import Game


def field(theatre="kursk43", nation="ussr", seed=2):
    return Game(theatre, nation, role="rifleman", seed=seed, setup={"battlefield": "standard"})


def test_a_face_is_the_mans_for_good_and_costs_the_battle_nothing():
    g = field()
    dice = g.rng.getstate()
    men = [a for a in g.actors if a.alive]
    faces = {a.id: looks.portrait(g, a, "friend") for a in men}
    for a in men:
        figures.look(a, g)
    assert g.rng.getstate() == dice                          # looking at them all rolled nothing
    # the same man again from nothing but who he is ...
    a = men[7]
    del a.looks
    assert looks.portrait(g, a, "friend") == faces[a.id]
    # ... and after a save, with what was chosen for him kept (the creator's face is a number, not his name)
    looks.wear(g.player, 12345, "")
    faces[g.player.id] = looks.portrait(g, g.player, "friend")
    path = os.path.join(tempfile.mkdtemp(prefix="fow_looks_"), "save.pkl")
    g.save(path)
    g2 = Game.load(path)
    assert {a.id: looks.portrait(g2, a, "friend") for a in g2.actors if a.alive} == faces
    shown, mine = (looks.decode(k.split("|")[1]) for k in (looks.preview(12345, g.player.nation), faces[g.player.id]))
    born = ("origin", "tone", "width", "jaw", "eye_col", "eye_gap", "nose_w", "mouth_w", "hair", "scar")
    assert [shown[k] for k in born] == [mine[k] for k in born]


def test_a_section_does_not_share_one_face():
    g = field("bocage44", "usa", 4)
    p = g.player
    men = sorted((a for a in g.actors if a.alive and a.nation == p.nation), key=lambda a: (a.x - p.x) ** 2 + (a.y - p.y) ** 2)[:10]
    codes = [looks.face(a) for a in men]
    assert len(set(codes)) == 10
    pics = [icons.paint(looks.portrait(g, a, "friend"), 90, 112) for a in men[:4]]
    assert all(pic.shape == (112, 90, 4) for pic in pics)
    assert all(not np.array_equal(pics[0], other) for other in pics[1:])
    assert np.array_equal(pics[0], icons.paint(looks.portrait(g, men[0], "friend"), 90, 112))     # the same man twice
    # what the day does to him is on it: a wound, and a woman is drawn as one
    hurt = men[1]
    hurt.body.hp["head"] = hurt.body.max["head"] * 0.4
    key = looks.portrait(g, hurt, "friend")
    assert "blood" in key.split("|")[4] and not np.array_equal(icons.paint(key, 90, 112), pics[1])
    her = men[2]
    his = looks.shown(her)
    her.female = True
    assert looks.shown(her)["sex"] == 1 and looks.shown(her)["beard"] == 0
    assert looks.CUTS[looks.shown(her)["cut"]] in ("bob", "rolls", "back", "braids") and looks.shown(her)["width"] == his["width"]


def test_a_full_battlefield_still_shares_its_figures():
    from fow.sprites import SpriteBank
    g = field()
    men = [a for a in g.actors if a.alive]
    assert len(men) > 100
    keys = [figures.look(a, g) for a in men]
    numbers = {k[3] for k in keys}
    assert 8 <= len(numbers) <= 48, numbers                  # not one man repeated, and not a sprite a man
    assert len({k[3] for k in keys if k[4] != "bare" and k[3] < 200}) <= 8 * 5      # (tones by builds, under a helmet)
    bank = SpriteBank()
    bank.build(24)
    for k in keys:
        bank.figure(k)
    assert len(bank.fig_lru) == len(set(keys)) <= bank.fig_limit // 4
    # two riflemen side by side are not clones: the same kit, a different man
    plain = ("usa", "summer", False, 0, "m1", "garand", "none", "pack", "web", "none", False, True, False, True, False,
             False, False, "stand", 1)
    thickset = plain[:3] + (4 * 8 + 3,) + plain[4:]
    assert not np.array_equal(figures.paint_figure(plain), figures.paint_figure(thickset))
