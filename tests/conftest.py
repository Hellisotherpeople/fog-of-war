"""Keep seeded simulation tests independent of collection order and earlier games."""
import itertools

import pytest


@pytest.fixture(autouse=True)
def isolated_entity_ids(monkeypatch):
    # IDs choose bounding teams and stagger AI duties. Leaking counters from a previous
    # test changes the next test's battle even when its random seed is unchanged.
    # Multiple games inside one test still share counters, as they do in the application.
    from fow import entities
    from fow.ai import Squad
    from fow.skysea import Plane, Ship

    monkeypatch.setattr(entities, '_ids', itertools.count(1))
    for cls in (Squad, Plane, Ship):
        monkeypatch.setattr(cls, '_next', 1)


@pytest.fixture(autouse=True)
def nothing_left_on_screen_or_in_the_air(monkeypatch):
    # What one game leaves in the process for the next to find. Every world turn names its game as
    # the one "whose men are speaking": the next test's man would be asked about by the last test's
    # director, which remembers what a man with his number said a moment ago and thins the line.
    # And the box of things shown over your head ("Your men brought in...") is the screen's, not a
    # game's: it would be drawn across the next test's map until its seconds ran out.
    from fow import kitstrip, speechdir

    monkeypatch.setattr(speechdir, 'CURRENT', None)
    monkeypatch.setattr(speechdir, 'LAST', None)
    monkeypatch.setattr(kitstrip, 'NOTICE', [None])
    monkeypatch.setattr(kitstrip, 'PREFS', [None])
