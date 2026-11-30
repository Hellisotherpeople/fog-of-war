"""A quiet teacher: one in-voice line the first time something is about to kill the player.

Not a tutorial popup.  The man beside you says it, or the message log does in the game's voice.  Each
lesson fires once per battle, and only when the condition is actually true, so it teaches the thing
the player is just about to learn the hard way.  Off with the key hints option.
"""
from __future__ import annotations

SAID = ("first_cover", "get_down", "reload", "bleed", "open_ground", "aid", "dry",
        "comrade_wait", "pencil", "drill", "shell_dig")


def _say(game, key, text, voice=None):
    said = game.__dict__.setdefault("coach_said", set())
    if key in said:
        return False
    if not (game.__dict__.get("_prefs") or {}).get("hints", True):
        return False
    from .difficulty import assist
    if not assist(game, "hints", True):
        return False
    said.add(key)
    if voice is not None and voice.active and not voice.is_player:
        voice.say(text, game.turn, 5, tone="talk")
        game.msg(f"{voice.last_name}: '{text}'", "info")
    else:
        game.msg(text, "info")
    return True


def tick(game):
    p = game.player
    if p is None or not p.alive or game.__dict__.get("drill") is not None:
        return
    if game.__dict__.get("domain", "land") != "land":
        return
    m = game.map
    if m is None:
        return
    near = [a for a in game.near(p.x, p.y, 7, p.side) if a is not p and a.active and not a.downed]
    mate = min(near, key=lambda a: max(abs(a.x - p.x), abs(a.y - p.y))) if near else None
    cover = float(m.pos_cover[p.x, p.y])
    exposed = cover < 30
    # stand-up-under-fire
    if p.suppression > 25 and p.stance == 0 and exposed:
        _say(game, "get_down", "Get down, you idiot! On your belly! (c crouch, p prone)", mate)
        return
    # empty magazine in the open
    w = p.weapon
    if w is not None and w.t.kind == "gun" and w.loaded <= 0 and exposed:
        _say(game, "dry", "You're dry! Reload behind something, not out here. (r to reload)", mate)
        return
    # first time on the ground
    if game.turn < 8 and cover < 25:
        _say(game, "first_cover", "Don't stand about. Find a ditch, a wall, anything - and get in it.", mate)
        return
    # bleeding without a dressing
    if p.body.wounds and p.body.bleed_rate() > 0.8 and not p.__dict__.get("coach_bleed", 0) > game.turn:
        p.coach_bleed = game.turn + 40
        _say(game, "bleed", "You're bleeding. B - a dressing, now, while you can still use your hands.")
        return
    # wounded mate beside you who needs a dressing
    downed = [a for a in game.near(p.x, p.y, 6, p.side)
              if a is not p and a.alive and a.body.wounds and (a.downed or a.body.bleed_rate() > 0.6)
              and a.body.bleed_rate() > 0.4]
    if downed:
        _say(game, "aid", f"{downed[0].last_name} is hit and bleeding! Get a dressing on {downed[0].him}. (B beside {downed[0].him})", mate)
        return
    # a comrade is waiting on your answer
    from . import comrades as _cm
    q = _cm.top(game)
    if q is not None and game.turn - q.get("born", game.turn) >= 3:
        _say(game, "comrade_wait", f"{q['name']} is waiting on your word. (Space to agree, E to answer)")
        return
    # walking into the open with plenty in sight
    vis_list = list(p.visible or ())
    seen = len([e for e in vis_list if getattr(e, "vt", None) is None and getattr(e, "alive", True)])
    if seen >= 3 and exposed and p.moved_turn >= game.turn - 1:
        _say(game, "open_ground", "Too many eyes on this ground. Bound to cover; don't walk it.")
        return
    # shells falling close while you have a spade and poor cover
    impacts = game.__dict__.get("impacts") or ()
    if exposed and p.vehicle is None and p.has_tool("shovel"):
        for imp in impacts[-8:]:
            ix, iy, it = (imp[0], imp[1], imp[2]) if isinstance(imp, (tuple, list)) and len(imp) >= 3 else (
                imp.get("x", -999), imp.get("y", -999), imp.get("turn", -999)) if isinstance(imp, dict) else (-999, -999, -999)
            if game.turn - it <= 8 and max(abs(ix - p.x), abs(iy - p.y)) <= 14:
                _say(game, "shell_dig", "Shells coming in. Scrape a hole while you can. (D to dig)", mate)
                return
    # leading a section under fire: quick drills
    sq = getattr(p, "squad", None)
    if sq is not None and sq.leader is p and (p.suppression > 15 or seen > 0):
        live_mates = sum(1 for a in sq.members if a is not p and a.active and not a.downed)
        if live_mates >= 2:
            _say(game, "drill", "Give the section a word: F9 follow, F10 cover, F11 break contact, or O for orders.")
            return
    # spotted heavy threat with a map and no marks yet
    if p.has_tool("map") is not None and not (game.__dict__.get("map_marks") or ()):
        heavy = any(getattr(e, "vt", None) is not None or
                    (getattr(e, "weapon", None) is not None and getattr(e.weapon.t, "cat", "") in ("lmg", "hmg", "at_launcher", "mortar"))
                    for e in vis_list if getattr(e, "alive", True))
        if heavy:
            _say(game, "pencil", "Mark that position on your sheet before it shifts. (M for the map, or x then 1 to pencil a danger)", mate)
            return
    # quiet lull with a low magazine
    if w is not None and w.t.kind == "gun" and w.t.mag > 1 and 0 < w.loaded <= max(1, w.t.mag // 4):
        if p.suppression < 5 and seen == 0:
            _say(game, "reload", "Top off while it's quiet. (r to reload)", mate)
            return
