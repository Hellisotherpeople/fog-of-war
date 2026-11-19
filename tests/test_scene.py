"""The ground the other tests stand on (tests/scene.py): it owes nothing to the generator, and it stays empty."""
from __future__ import annotations

import pytest

from scene import command_field, enemy, field, man, turns


def who(a):
    return (a.id, a.name, a.rank, a.unit, round(a.skill, 3), round(a.bravery, 3), sorted(a.traits),
            a.weapon.tid if a.weapon else None, sorted(i.tid for i in a.inv), sorted(a.skills.items()))


def test_a_field_is_the_same_whatever_was_generated_under_it():
    # (a bigger battlefield and another scenario: other ground, other men, another count of dice thrown)
    seen = []
    for setup in ({}, {"battlefield": "large"}, {"scenario": "raid"}):
        g = field(**setup)
        mate, foe = man(g, 12, 10), enemy(g, 30, 10)
        seen.append((who(g.player), who(mate), who(foe), g.player.squad.id, g.rng.random(), g.turn, g.hour_float(),
                     g.weather, len(g.actors), len(g.squads), g.map.t.tobytes()))
    assert seen[0] == seen[1] == seen[2]


@pytest.mark.parametrize("make, theatre, nation", [(field, "bocage44", "usa"), (field, "kursk43", "germany"),
                                                   (command_field, "iwojima45", "japan")])
def test_nobody_comes_onto_a_cleared_field(make, theatre, nation):
    g = make(theatre=theatre, nation=nation)
    p = g.player
    turns(g, 1300)                                  # (past two of the war's ten-minute ticks)
    assert g.actors == [p] and not g.vehicles and g.squads == [p.squad]
    assert p.alive and not p.body.wounds
    assert not g.duty.superiors(g)                  # (and no ghost of the generated company gives him errands)
