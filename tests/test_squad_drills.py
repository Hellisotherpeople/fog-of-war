"""Cover me and break contact are one key, no menu - and they reach the section."""
from scene import field, man, play


def _led():
    """You with three men of your own on open ground, and the interface round it; (game, you, play)."""
    g = field()
    p = g.player
    for i in range(3):
        man(g, p.x + 1 + i, p.y + 1, squad=p.squad)
    return g, p, play(g)


def test_cover_me_holds_the_section_and_puts_them_on_watch():
    g, p, ps = _led()
    ps.cmd_cover_me()
    sq = p.squad
    assert sq.order.drill == "cover_me" and sq.order.kind == "hold"
    assert all(m.ai.get("cover_for", 0) > g.turn for m in sq.members if m is not p)


def test_withdraw_breaks_contact_toward_a_cover_point():
    g, p, ps = _led()
    back = (p.x, p.y + 8)
    ps._withdrawal_point = lambda: back
    ps.cmd_withdraw_with_me()
    assert p.squad.order.drill == "break_contact" and p.squad.order.kind == "retreat"
    assert ps.travel_path and tuple(ps.travel_path[-1]) == back


def test_the_situation_line_names_the_direction_and_what_was_exposed():
    from fow.senses import direction_word
    g = field()
    p = g.player
    line = g._situation_line(p, None, (p.x + 8, p.y))
    assert direction_word(8, 0) in line and "open" in line
    g.map.set(p.x + 1, p.y, "wall_stone", refresh=True)         # (the same shot, with a wall in its way)
    assert "cover" in g._situation_line(p, None, (p.x + 8, p.y))


def test_not_leading_says_so():
    g, p, ps = _led()
    sq = p.squad
    sq.player_led = False
    order, said = sq.order, len(g.messages)
    ps.cmd_cover_me()
    assert len(g.messages) == said + 1                          # (one line, and no shout)
    assert sq.order is order and not any("cover_for" in m.ai for m in sq.members)
