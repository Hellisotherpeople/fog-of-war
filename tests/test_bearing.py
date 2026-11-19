"""A bearing held still: arrows and words must not flicker on a boundary."""
import math

from fow.senses import OCTANTS, direction_word, octant, steady_octant


def test_octant_is_clockwise_from_east():
    assert OCTANTS[octant(1, 0)] == (1, 0)
    assert OCTANTS[octant(1, 1)] == (1, 1)
    assert OCTANTS[octant(0, 1)] == (0, 1)
    assert OCTANTS[octant(-1, -1)] == (-1, -1)


def test_a_bearing_holds_across_a_corner():
    # just east of south-east, then shuffling either side of the boundary
    held = steady_octant(None, 10, 10)
    for dx, dy in ((9, 11), (11, 9), (8, 12), (12, 8), (10, 10)):
        held = steady_octant(held, dx, dy)
        assert held == octant(10, 10)


def test_a_bearing_changes_once_it_is_clearly_elsewhere():
    held = steady_octant(None, 10, 10)          # south-east
    for dx, dy in ((10, 1), (10, -10)):
        held = steady_octant(held, dx, dy)
    assert held == octant(10, -10)              # north-east


def test_direction_word_takes_the_held_bearing():
    assert direction_word(1, -1) != direction_word(1, -1, octant(0, 1))
    assert direction_word(0, 1, octant(0, 1)) == direction_word(0, 1)


def test_hold_is_a_deadband_not_a_lock():
    held = steady_octant(None, 1, 1)
    # 35 degrees off the south-east centre: past the boundary (22.5) and the hold, so it turns
    a = math.radians(10)
    assert steady_octant(held, math.cos(a) * 10, math.sin(a) * 10) != held


def _corner(target=None, last=None):
    from types import SimpleNamespace
    from fow.play import PlayState
    st = SimpleNamespace(game=SimpleNamespace(
        map=SimpleNamespace(w=100, h=80), player=SimpleNamespace(x=0, y=0),
        order_pointer=(lambda: target)))
    if last:
        st.__dict__["_edge_was"] = last
    return st, PlayState.edge_of


def test_edge_on_a_corner_follows_the_destination():
    st, edge_of = _corner(target=(50, 5, "there"))
    assert edge_of(st, -1, -1, -1, -1) == "W"
    st, edge_of = _corner(target=(5, 50, "there"))
    assert edge_of(st, -1, -1, -1, -1) == "N"


def test_edge_on_an_exact_diagonal_holds_the_last_crossing():
    st, edge_of = _corner(last="N")
    assert edge_of(st, -1, -1, -1, -1) == "N"
    st, edge_of = _corner(last="W")
    assert edge_of(st, -1, -1, -1, -1) == "W"


def test_edge_without_orders_uses_the_step():
    st, edge_of = _corner()
    assert edge_of(st, -1, -1, -1, -1) == "W"      # a tie: either, but never both
