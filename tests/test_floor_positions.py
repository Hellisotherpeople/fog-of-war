"""The position store of each storey: who stands where upstairs, kept apart from the ground's."""
from __future__ import annotations

from scene import field, house, man, put, until

from fow import actions as A
from fow import floors as F


def test_an_upper_tile_keeps_whoever_is_still_standing_on_it():
    g = field()
    p = g.player
    a, b = man(g, 20, 10), man(g, 21, 10)
    for who in (a, b):                     # (a frame moved under them: two men on one tile, two floors over you)
        put(g, who, p.x, p.y, 2)
    assert g.actor_at(p.x, p.y, 2) is b    # the last one placed has the slot
    assert g.actor_at(p.x, p.y) is p       # and the ground under them is its own store
    put(g, b, 21, 10)
    assert g.actor_at(p.x, p.y, 2) is a    # the one who stayed is not written out with the one who left
    put(g, a, 20, 10)
    assert g.actor_at(p.x, p.y, 2) is None and not g.soldier_at_z


def test_a_man_holding_at_the_foot_of_the_stairs_goes_up():
    g = field()
    hs = house(g, 20, 20)
    a = man(g, *hs.stairs)                 # (a section of one, holding where it stands)
    until(g, lambda: a.z, 80, step=lambda: F.ai_act(g, a, None, a.squad))      # (about one look in three)
    assert a.z == 1 and a.pos == hs.stairs
    assert g.actor_at(*hs.stairs, 1) is a and g.soldier_at.get(hs.stairs) is None


def test_a_man_carried_upstairs_is_put_down_on_that_storey():
    g = field()
    house(g, 20, 20)
    p = g.player
    patient = man(g, 12, 10)
    put(g, p, 24, 23, 1)
    put(g, patient, 25, 23, 1)
    assert A.pick_up(g, p, patient)
    g.pop_actor_at(patient)                # (a carried man keeps no tile of his own)
    A.put_down(g, p)
    assert patient.ai.get("carried_by") is None
    assert g.actor_at(25, 23, 1) is patient and g.soldier_at.get((25, 23)) is None
