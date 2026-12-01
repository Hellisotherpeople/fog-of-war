"""Rank: who comes to you, what they bring, and what you now answer for.

The same cooperation as comrades.py, seen from the man in charge.  Nobody is conjured: the people round a
leader are the men already in his section or his headquarters, given the jobs armies gave them.

- One of the lads: your mates and the section leader (comrades.py); nothing here but the day it changes.
- An NCO with a section: his second (the senior man after him) brings the state of the section - the men
  on their feet, the hurt, who is short of ammunition, who is done in, all counted from the men themselves;
  asks leave to send a party for ammunition or to carry a casualty back; tells him the new man is shaking,
  or that somebody will not go forward; posts the sentries when he hasn't, and says so.
- An officer: the same from the whole command (returns), and a headquarters about him (appoint): a runner
  at his elbow who goes to a platoon that has gone quiet and comes back with its state, an orderly who
  brings him something to eat and digs his hole, the radio operator with the guns' offer of fire and
  battalion wanting his situation, the senior NCO who advises a new officer and acts when he doesn't; and
  the paper that goes with it: letters to the families, the man who ran, a platoon asking leave to pull back.

What they bring waits in a tray and comes in one visit when there is a moment (call), urgent things at
once; what you leave unanswered the second sees to by his own lights, and tells you after.  Leaving it has
a cost as well: the superior who asks how your men are holding expects an answer.
"""
from __future__ import annotations

from . import comrades as C
from . import people as PP

STATE_EVERY = 240          # seconds between routine states of the section
CALL_GAP = 90              # between visits when nothing is pressing


def _squads(game, p) -> list:
    """The sections that answer to him."""
    out = []
    try:
        out = [s for s in game.command.chain_squads(game) if not s.gone]
    except Exception:
        pass
    sq = p.squad
    if sq is not None and sq not in out and sq.leader is p:
        out.insert(0, sq)
    return out


def _worst(game, men):
    """The man in the worst way, and what is wrong with him (as his sergeant would put it)."""
    best = None
    for m in men:
        b = m.body
        n = m.ai.get("needs") or {}
        for score, why in ((90 if any(not (w.bandaged or w.tourniquet) for w in b.wounds) else 0, "needs the medic"),
                           (m.ai.get("sleep_debt", 0), f"is asleep on {m.his} feet"),
                           (m.fatigue, "is done in"),
                           (n.get("hunger", 0), "hasn't eaten"),
                           (n.get("thirst", 0), "has no water"),
                           (100 - m.morale * 3, f"is near the end of {m.his} rope")):
            if score >= 70 and (best is None or score > best[0]):
                best = (score, m, why)
    return (best[1], best[2]) if best else (None, None)


def returns(game, p, by=None) -> dict:
    """The state of his command, counted from the men themselves: nothing here is an estimate."""
    from .command import low_on_ammo
    from .squadcare import low_ammo
    squads = _squads(game, p)
    up = hurt = dead = short = short_men = 0
    men = []
    for sq in squads:
        for m in sq.members:
            if m is p or not m.alive or m.state != "ok":
                continue
            if m.active and not m.downed and m.ai.get("to_aid") is None and m.ai.get("at_aid") is None:
                up += 1
                if m is not by:
                    men.append(m)                  # (the man reporting doesn't name himself)
                if low_ammo(m):
                    short_men += 1
            else:
                hurt += 1
        mem = sq.rep.get("memory")
        if mem:
            dead += len(mem.get("lost") or ())
        if low_on_ammo(sq):
            short += 1
    worst, why = _worst(game, men[:40])
    return dict(squads=len(squads), up=up, hurt=hurt, dead=dead, short=short, short_men=short_men,
                worst=worst, why=why)


def state_text(game, p, tr, by=None) -> str:
    r = returns(game, p, by)
    if tr <= 1:
        s = f"{r['up']} of us on our feet" + (f", {r['hurt']} hurt" if r["hurt"] else "") + ". "
        s += f"{r['short_men']} short of ammunition. " if r["short_men"] else "Ammunition will do. "
    else:
        s = f"{r['up']} effectives" + (f", {r['hurt']} wounded" if r["hurt"] else "") + \
            (f", {r['dead']} dead" if r["dead"] else "") + ". "
        s += (f"{r['short']} of {r['squads']} sections short of ammunition. " if r["short"]
              else "Ammunition is holding. ")
    if r["worst"] is not None:
        s += f"{r['worst'].last_name} {r['why']}."
    return s.strip()


# ============================================================================ the people round him
def appoint(game, p, tr) -> dict:
    """Who does what at his elbow: looked at again every minute, and when one of them is gone."""
    st = C.state(game)
    hq = st["hq"]
    t = game.turn
    if hq.get("for") == p.id and t - hq.get("at", -999) < 60 and hq.get("tier") == tr:
        return hq
    old = dict(hq) if hq.get("for") == p.id else {}
    hq.clear()
    hq.update({"for": p.id, "at": t, "tier": tr})
    sq = p.squad
    if sq is None:
        return hq
    men = [m for m in sq.members if m is not p and m.alive and m.state == "ok" and m.vehicle is None and
           not m.ai.get("to_aid") and not m.downed]
    ncos = [m for m in men if m.rank >= 2 or m.role in ("squad_leader", "platoon_sergeant", "first_sergeant",
                                                         "sergeant_major")]
    if not ncos and tr >= 2:
        for s in _squads(game, p):
            ld = s.leader
            if ld is not None and ld is not p and ld.active and not ld.downed and ld.vehicle is None and \
                    C.cheb(ld, p) <= 40:
                ncos.append(ld)
    if not ncos and men and tr == 1:
        ncos = [m for m in men if m.role not in ("medic",)] or men      # (the old hand, when nobody has a stripe)
    if ncos:
        hq["second"] = max(ncos, key=lambda m: (m.rank, m.kills, -m.id)).id
    if tr >= 2:
        radio = next((m for m in men if m.role == "radioman"), None)
        if radio is not None:
            hq["radio"] = radio.id
        medic = next((m for m in men if m.role == "medic"), None)
        if medic is not None:
            hq["medic"] = medic.id
        rifles = sorted((m for m in men if m.role in ("rifleman", "smg_gunner") and m.id != hq.get("second")),
                        key=lambda m: (m.rank, m.id))
        if rifles:
            hq["runner"] = rifles[0].id
            hq["orderly"] = (rifles[1] if len(rifles) > 1 and tr >= 3 else rifles[0]).id
    # the day they are told off for it
    new = [(r, i) for r, i in hq.items() if r in ("runner", "radio", "orderly") and old.get(r) != i]
    if new and tr >= 2 and C.allow(game, 1, "appointed", 600):
        bits = []
        seen = set()
        for r, i in new:
            m = C.who(game, i)
            if m is None or (i in seen and r == "orderly"):
                continue
            seen.add(i)
            bits.append(f"{m.rank_short} {m.last_name} " + {"runner": "is your runner", "radio": "has the set",
                                                              "orderly": "sees to your kit"}[r])
        if bits:
            game.msg("Your headquarters: " + "; ".join(bits) + ". They keep by you.", "info")
    return hq


def role_of(game, a):
    """'runner', 'orderly', 'radio', 'second', 'medic' if a is one of your people - for the map and the
    animation."""
    hq = (game.__dict__.get("comrades") or {}).get("hq") or {}
    for r in ("runner", "radio", "orderly", "second", "medic"):
        if hq.get(r) == a.id:
            return r
    return None


def _man(game, hq, role):
    i = hq.get(role)
    m = C.who(game, i) if i is not None else None
    return m if m is not None and m.alive and m.state == "ok" else None


def _job_elbow(game, a, b, job, vis, near_enemy):
    """Back to the commander's elbow."""
    if C.cheb(a, b) <= 2:
        return C._drop(game, a)
    from .ai import path_step
    return path_step(game, a, b.x, b.y, margin=14) or C._drop(game, a)


def _job_errand(game, a, b, job, vis, near_enemy):
    """The runner: to the section that has gone quiet, and back with its state."""
    from .ai import fix_stance, path_step
    if job.get("stage") != "back":
        sq = next((s for s in game.squads if s.id == job["sq"]), None)
        from .command import contact_point
        pt = contact_point(sq) if sq is not None and not sq.gone else None
        if pt is None:
            job["stage"], job["found"] = "back", None
        elif max(abs(a.x - pt[0]), abs(a.y - pt[1])) <= 3:
            job["stage"] = "back"
            from .command import low_on_ammo, status_word, strength
            men, veh = strength(sq)
            job["found"] = (C._cap(status_word(sq)), men, low_on_ammo(sq), sq.short or sq.name)
            return 200                              # (he gets his breath and the sergeant's answer)
        else:
            fix_stance(game, a, 0 if not vis else 1)
            return path_step(game, a, pt[0], pt[1], margin=20) or C._drop(game, a)
    if C.cheb(a, b) > 2:
        return path_step(game, a, b.x, b.y, margin=20) or C._drop(game, a)
    a.ai.pop("mate", None)
    f = job.get("found")
    if f is None:
        text = "Couldn't find them. They've moved, or they're gone."
    else:
        text = f"{f[3]}: {f[0]}. {f[1]} men." + (" Low on ammunition." if f[2] else "")
    post(game, a, text, 1, kind="runner")
    return 100


def _job_hole(game, a, b, job, vis, near_enemy):
    """The orderly digs the commander a hole beside where he has stopped."""
    from . import actions as A
    from .ai import path_step
    if vis or a.has_tool("shovel") is None or C.cheb(a, b) > 6:
        return C._drop(game, a)
    if C.cheb(a, b) > 1 and not job.get("on"):
        return path_step(game, a, b.x, b.y) or C._drop(game, a)
    job["on"] = True
    before = game.map.tile(a.x, a.y).key
    c = A.dig(game, a, "scrape")
    if not c:
        return C._drop(game, a)
    if game.map.tile(a.x, a.y).key != before:
        a.ai.pop("mate", None)
        post(game, a, "There's a scrape dug for you here.", 2, kind="orderly")
    return c


C.JOBS.update(elbow=_job_elbow, errand=_job_errand, hole=_job_hole)


# ============================================================================ the tray, and the visit
def post(game, src, text, pri=2, key=None, gap=0, kind="staff", opener=None) -> bool:
    """Something for the commander when there is a moment: it waits in the tray."""
    st = C.state(game)
    t = game.turn
    if key is not None:
        if t - st["clock"].get("tray:" + key, -99999) < gap:
            return False
        st["clock"]["tray:" + key] = t
    st["tray"].append(dict(by=src.id if src is not None else None,
                           name=f"{src.rank_short} {src.last_name}" if src is not None else "", text=text,
                           pri=pri, t=t, kind=kind, opener=opener))
    del st["tray"][:-8]
    return True


def call(game, p, fight, hq) -> bool:
    """One visit: a man comes with what he has for the commander - up to three things, the pressing first -
    or whoever is at his elbow brings it for him."""
    st = C.state(game)
    tray = st["tray"]
    t = game.turn
    if tray and t - tray[0]["t"] > 900:
        tray[:] = [i for i in tray if t - i["t"] <= 900]
    if not tray:
        return False
    best = min(i["pri"] for i in tray)
    if fight and best > 1:
        return False
    if t - st["clock"].get("call", -99999) < (20 if best <= 1 else CALL_GAP):
        return False
    items = sorted(tray, key=lambda i: (i["pri"], i["t"]))
    items = [i for i in items if i["by"] == items[0]["by"]][:1 if fight else 3]      # (one man, his own business)
    src = C.who(game, items[0]["by"]) if items[0]["by"] is not None else None
    speaker = src if src is not None and src.alive and C.hears(game, src, 10) and C.fit(src) else None
    role = None
    if speaker is None:
        for r in ("radio", "runner", "second", "orderly", "medic"):
            m = _man(game, hq, r)
            if m is not None and C.fit(m) and C.hears(game, m, 10):
                speaker, role = m, r
                break
    if speaker is None or not C.allow(game, min(best, 2), "call", 0):
        return False
    st["clock"]["call"] = t
    key = items[0].get("opener") or ("c_signals" if role == "radio" else "c_report")
    en = C.speak(game, speaker, key, "talk") or ""
    for n, i in enumerate(items):
        tray.remove(i)
        text = i["text"] if i["by"] in (None, speaker.id) else f"From {i['name']}: {i['text']}"
        if n == 0:
            C._tell(game, speaker, (en + " " + text).strip(), "shout")
        else:
            game.msg(f"  ... {text}", "shout")
    C.note(game, items[0]["kind"], speaker, p)
    speaker.ai["talking"] = t + 4
    return True


def casualty(game, p, dead, by=None) -> None:
    """A man of his is dead: the second tells him, with what is left (by: the sergeant of another of his
    sections, near enough to shout it)."""
    sq = dead.squad
    st = C.state(game)
    hq = st.get("hq") or {}
    second = by or (_man(game, hq, "second") if hq.get("for") == p.id else None)
    if second is None or second is dead or sq is None:
        return
    left = sum(1 for m in sq.members if m is not dead and m is not p and m.active and not m.downed)
    unit = f"{sq.short or sq.name}: " if by is not None else ""
    post(game, second, f"{unit}{dead.last_name} is dead. {left} of us left on our feet.", 1, "cas", 30, "report")


def out_of(game, p, m) -> None:
    """One of his men has nothing left for his weapon and nobody near him has any."""
    st = C.state(game)
    hq = st.get("hq") or {}
    second = _man(game, hq, "second") if hq.get("for") == p.id else None
    if second is None or m.weapon is None:
        return
    who = "I'm" if second is m else f"{m.last_name} is"
    post(game, second, f"{who} out of ammunition for the {m.weapon.t.name}. Nobody near has any that fits.", 1,
         "out", 90, "report")


# ============================================================================ the day it changes
def _rank_change(game, st, p, tr) -> None:
    old = st.get("rank")
    st["rank"] = (p.rank, tr, p.id)
    if old is None or p.rank <= old[0] or (len(old) > 2 and old[2] != p.id):
        return                                     # (no change; or you are somebody else now: succession.py)
    sq = p.squad
    officer = tr >= 2 and old[1] < 2
    said = 0
    for m in (sq.members if sq is not None else ()):
        if m is p or not C.fit(m) or C.cheb(m, p) > 10:
            continue
        e = C.esteem(game, m, p)
        if officer:
            # a new distance: whatever he was to them, he is an officer now
            PP.like(game, m, (8.0 - e) * 0.25, "you were commissioned from the ranks")
        if said >= 2:
            continue
        key = "c_commission" if officer else "c_stripes_proud" if e >= 15 else "c_stripes_cool" if e < 5 else None
        if key and C.words(game, m, key, "rank", 1, gap=0, her=p.female):
            PP.like(game, m, 2.0 if e >= 15 else -1.0)
            C.note(game, "rank", m, p)
            said += 1
    game.msg("The men look at you differently today." if not officer else
             "They stand a little straighter when you come up, and stop talking. You are not one of them now.",
             "info")
    st["partner"] = None
    st["hq"] = {}


# ============================================================================ every ten seconds, for the man in charge
def tick(game, p, fight) -> None:
    st = C.state(game)
    t = game.turn
    tr = C.tier(game, p)
    _rank_change(game, st, p, tr)
    sq = p.squad
    if sq is None or tr == 0 or (sq.leader is not p and not (tr >= 2 and game.command.billet is not None)) or \
            game.__dict__.get("domain", "land") != "land":
        return
    hq = appoint(game, p, tr)
    second = _man(game, hq, "second")
    clock = st["clock"]
    if fight:
        clock["fought"] = t
    # ---- his people keep by him
    if tr >= 2:
        for r in ("radio", "runner"):
            m = _man(game, hq, r)
            if m is not None and C.free(m) and 4 < C.cheb(m, p) <= 40 and p.moved_turn < t - 2:
                C.give_job(game, m, p, "elbow", 0, 40)
    if fight:
        runner = _man(game, hq, "runner") if tr >= 2 else None
        if runner is not None and C.free(runner) and "mate" not in runner.ai and C.cheb(runner, p) <= 12 and \
                t - clock.get("guard", -9999) > 240 and C.willing(game, runner, p, 0.1)[0]:
            clock["guard"] = t
            C.give_job(game, runner, p, "pair", 0, 240)        # (in a fight the runner is his commander's shadow)
            C.note(game, "pair", runner, p)
            C.with_you(game, runner, "at your elbow", 60)
        _in_fight(game, st, p, tr, hq, second, sq)
    else:
        _in_quiet(game, st, p, tr, hq, second, sq)
    call(game, p, fight, hq)


def _in_fight(game, st, p, tr, hq, second, sq) -> None:
    t = game.turn
    clock = st["clock"]
    # ---- a man who will not go forward
    if sq.state in ("assault", "bound", "advance", "flank", "engaged") and t - clock.get("wont", -9999) > 120:
        for m in sq.members:
            if m is not p and m.active and not m.downed and m.morale < 18 and m.suppression > 50 and \
                    C.cheb(m, p) <= 12:
                who = second if second is not None and second is not m and C.fit(second) else None
                if who is None:
                    break
                clock["wont"] = t
                C.ask(game, who, "wont", "c_wont", "", f"{m.last_name} won't move: a word?", 25, 1, 120,
                      man=m.id, name=PP.call_name(m), her=m.female, auto=True)
                break
    # ---- the sergeant, to an officer who is letting them be shot to pieces
    if tr >= 1 and second is not None and C.fit(second) and t - clock.get("advise", -9999) > 180:
        men = [m for m in sq.members if m is not p and m.active and not m.downed]
        pinned = sum(1 for m in men if m.suppression > 50)
        if men and pinned >= max(2, len(men) // 2) and sq.order.kind not in ("suppress", "retreat"):
            clock["advise"] = t
            if tr >= 2:
                C.ask(game, second, "advise", "c_advise", "They have our heads down. Every rifle firing "
                      "at them before anybody moves?", "advises: win the fire fight", 20, 1, 180, auto=True)
            else:
                _suppress(game, sq, p)                    # (his corporal keeps them firing without asking)
                C.note(game, "fixed", second, p)
                C.words(game, second, "nco_fire", "fixed", 1, gap=60)
    # ---- the guns are free, and there is something worth them
    if tr >= 2 and t - clock.get("fire", -9999) > 240 and game.support.missions.get(p.side, 0) >= 1:
        radio = _man(game, hq, "radio")
        cs = game.brains[p.side].nearest_contacts(p.x, p.y, 3, max_age=20)
        c = next((c for c in cs if 14 <= max(abs(c.x - p.x), abs(c.y - p.y)) <= 70 and
                  not any(o.alive for o in game.near(c.x, c.y, 8, p.side))), None)
        if radio is not None and C.fit(radio) and c is not None:
            clock["fire"] = t
            from .command import KIND_WORD, direction_word
            d = max(abs(c.x - p.x), abs(c.y - p.y))
            what = KIND_WORD.get(c.kind, "enemy")
            for art in ("an ", "a "):
                if what.startswith(art):
                    what = what[len(art):]
                    break
            C.ask(game, radio, "fire", "c_signals",
                  f"The guns are free. Fire on the {what}, {int(d * 2.2 / 50 + 0.5) * 50} yards "
                  f"{direction_word(c.x - p.x, c.y - p.y)}?", f"guns on the {what}?", 30, 1, 240,
                  x=c.x, y=c.y, auto=True)
    # ---- a section that has had enough asks leave to come back
    if tr >= 2 and t - clock.get("pullback", -9999) > 200:
        for s in _squads(game, p):
            if s is sq or s.gone or s.state not in ("engaged", "hold", "bound", "assault") or not s.initial:
                continue
            ld = s.leader
            if ld is None or not ld.active or ld.is_player:
                continue
            men = sum(1 for m in s.members if m.active and not m.downed)
            if men <= 0.6 * s.initial and s.morale < 35 and men >= 2:
                near = C.hears(game, ld, 12)
                who = ld if near else _man(game, hq, "radio") if game.command._can_report(game, s) == "radio" \
                    else None
                if who is None:
                    continue
                clock["pullback"] = t
                C.ask(game, who, "pullback", "c_request" if near else "c_signals",
                      f"{s.short or s.name}: {men} men left of {s.initial}. Request permission to pull back.",
                      f"{s.short or s.name} asks to pull back", 30, 1, 200, sq=s.id, auto=None)
                break


def _suppress(game, sq, p) -> None:
    """Every rifle firing at what they know of: the fire fight first."""
    t = game.turn
    for m in sq.members:
        if m is not p and m.active and not m.downed and m.weapon is not None and m.weapon.loaded > 0:
            m.ai["cover_for"] = t + 15
            m.suppression = max(0.0, m.suppression - 6)


def _in_quiet(game, st, p, tr, hq, second, sq) -> None:
    t = game.turn
    clock = st["clock"]
    lull = t - clock.get("fought", -9999)
    if lull < 15:
        return
    if second is not None and C.fit(second):
        # ---- the state of the section / the command: after a fight, and every few minutes
        due = (lull < 90 and clock.get("tray:state", -9999) < clock.get("fought", -9999)) or \
            t - clock.get("tray:state", -9999) >= STATE_EVERY
        if due:
            post(game, second, state_text(game, p, tr, second), 2, "state", 0, "report")
        # ---- sentries, when he hasn't seen to it
        if sq.player_led and lull > 60 and sq.state in ("hold", "idle") and \
                sq.order.kind in ("defend", "hold", "dig", "ambush") and not sq.rep.get("construction") and \
                t - (sq.rep.get("routine") or (-9999,))[0] > 300 and len(sq.members) > 3:
            from .garrison import assign
            assign(game, sq)
            names = [m.last_name for m in sq.members if (m.ai.get("chore") or ("",))[0] == "watch"]
            if names:
                post(game, second, " and ".join(names[:2]) + " are on sentry. The rest are resting.", 2,
                     "sentries", 300, "fixed", "c_sentries")
        # ---- a party for ammunition; a casualty to carry back
        if t - clock.get("party", -9999) > 300 and sq.__dict__.get("task") is None and lull > 30:
            r = returns(game, p) if tr <= 1 else None
            anc = sq.anchor()
            downed = next((m for m in sq.members if m is not p and m.alive and m.downed and
                           m.ai.get("carried_by") is None and m.ai.get("at_aid") is None), None)
            if anc is not None and (downed is not None or (r is not None and r["short_men"] >= 2)):
                from .tasks import available
                clock["party"] = t
                av = available(game, sq, anc)
                if downed is not None and av.get("casevac", (0,))[0]:
                    C.ask(game, second, "party", "c_request",
                          f"{downed.last_name} can't walk. Two men to carry {downed.him} back?", "carry "
                          f"{downed.last_name} back?", 40, 1, 300, task="casevac", auto=True)
                elif r is not None and r["short_men"] >= 2 and av.get("ammo", (0,))[0]:
                    C.ask(game, second, "party", "c_request",
                          f"{r['short_men']} of us are short and there are {av['ammo'][0]} dead within reach. "
                          f"Send two men to scrounge ammunition?", "ammunition party?", 40, 2, 300,
                          task="ammo", auto=True)
        # ---- the new man
        if t - clock.get("newman", -9999) > 400:
            m = next((m for m in sq.members if m is not p and m.active and m.ai.get("new_to_section") is not None
                      and m.morale < 40 and m is not second), None)
            if m is not None:
                clock["newman"] = t
                C.ask(game, second, "newman", "c_newman", f"A word from you would steady {m.him}.",
                      f"a word with {m.last_name}?", 40, 2, 400, man=m.id, her=m.female, auto=True)
        # ---- the man who ran
        if t - clock.get("charge", -9999) > 300 and lull > 60:
            mine = {s.id for s in _squads(game, p)}
            for hid, kind, when, sid in st["stories"]:
                key = ("charge", hid)
                if kind != "break" or sid not in mine or st["told"].get(key) or t - when > 3600:
                    continue
                m = C.who(game, hid)
                if m is None or not m.active or m.is_player or m is second:
                    continue
                st["told"][key] = 1
                clock["charge"] = t
                C.ask(game, second, "charge", "c_request", f"{m.rank_short} {m.last_name} ran today, in front "
                      f"of the others. Do you want {m.him} charged?", f"charge {m.last_name}?", 45, 2, 300,
                      man=m.id, auto=False)
                break
    # ---- the superior who wants to know how you are doing
    if t - clock.get("check", -9999) > 600 and lull > 45:
        clock["check"] = t
        sup = next((s for s in game.duty.superiors(game) if C.fit(s) and C.hears(game, s, 12)), None)
        radio = _man(game, hq, "radio") if tr >= 2 else None
        if sup is not None:
            C.ask(game, sup, "check", "c_checks", "", "wants your state", 40, 2, 600, auto=True)
        elif radio is not None and C.fit(radio):
            up = "Battalion" if tr <= 3 else "Regiment"
            C.ask(game, radio, "check", "c_signals", f"{up} wants your situation.", f"{up} wants your state",
                  40, 2, 600, auto=True, by_radio=up)
    if tr < 2:
        return
    # ---- an officer's people
    orderly = _man(game, hq, "orderly")
    if orderly is not None and C.free(orderly) and lull > 45:
        from . import needs as N
        n = N.of(p)
        for need, tool, what in (("hunger", "ration", "a ration"), ("thirst", "canteen", f"{orderly.his} canteen")):
            if n[need] >= N.WANT and t - clock.get("orderly", -9999) > 300 and N._spare(orderly, tool) is not None:
                clock["orderly"] = t
                C.ask(game, orderly, "share", "c_orderly", "", f"brings you {what}", 40, 2, 300, tool=tool)
                break
        else:
            if lull > 120 and sq.order.kind in ("defend", "hold", "dig") and p.moved_turn < t - 60 and \
                    orderly.has_tool("shovel") is not None and t - clock.get("hole", -9999) > 1800 and \
                    game.map.tile(p.x, p.y).key not in ("foxhole", "trench", "trench_snow", "scrape"):
                clock["hole"] = t
                C.give_job(game, orderly, p, "hole", 0, 1500)
                C.note(game, "dig", orderly, p)
                C.with_you(game, orderly, "digging your hole", 600)
    runner = _man(game, hq, "runner")
    if runner is not None and C.free(runner) and (runner is not orderly or t - clock.get("orderly", -9999) > 60):
        if t - clock.get("errand", -9999) > 420 and lull > 30 and C.hears(game, runner, 6):
            cmd = game.command
            for s in _squads(game, p):
                if s is sq or s.gone or s.player_led:
                    continue
                try:
                    silent = cmd._can_report(game, s) is None
                except Exception:
                    silent = False
                if silent and t - s.rep.get("runner_sent", -9999) > 900:
                    s.rep["runner_sent"] = t
                    clock["errand"] = t
                    C.ask(game, runner, "errand", "c_runner", f"Nothing from {s.short or s.name}. Shall I go "
                          f"and get their state?", f"runner to {s.short or s.name}?", 30, 2, 420, sq=s.id,
                          auto=True)
                    break
    # ---- the letters
    if tr >= 2 and second is not None and lull > 180 and t - clock.get("letters", -9999) > 1800:
        dead = sum(len((s.rep.get("memory") or {}).get("lost") or ()) for s in _squads(game, p))
        owed = dead - st.get("letters", 0)
        if owed > 0:
            clock["letters"] = t
            C.ask(game, second, "letters", "c_request",
                  f"{owed} letter{'s' if owed != 1 else ''} to the families. They should come from you.",
                  f"{owed} letter{'s' if owed != 1 else ''} to the families?", 60, 2, 1800, n=dead, auto=True)
    # ---- his medical orderly with the casualty state
    medic = _man(game, hq, "medic")
    if medic is not None and C.fit(medic) and lull > 30 and t - clock.get("tray:medic", -9999) > 300:
        from .squadcare import care_need
        hurt = [m for s in _squads(game, p)[:12] for m in s.members if m is not p and m.alive and m.state == "ok"
                and (m.downed or m.body.wounds)]
        if hurt:
            bad = sum(1 for m in hurt if care_need(m)[0] >= 3)
            post(game, medic, f"{len(hurt)} hit" + (f", {bad} of them badly" if bad else ", none badly") +
                 (f". {max(hurt, key=care_need).last_name} is the worst." if bad else "."), 2, "medic", 300,
                 "report")
    # ---- the rear's part of it, through the set: the quartermaster, the aid post
    radio = _man(game, hq, "radio")
    if tr >= 3 and radio is not None and C.fit(radio) and lull > 60:
        if t - clock.get("qm", -9999) > 600:
            clock["qm"] = t
            from .command import low_on_ammo
            short = [s for s in _squads(game, p) if s is not sq and not s.gone and not s.player_led and
                     low_on_ammo(s) and s.state in ("hold", "idle") and s.order.kind != "resupply"]
            if short:
                C.ask(game, radio, "resupply", "c_signals",
                      f"The quartermaster has {len(short)} of your sections short of ammunition. Send "
                      f"{short[0].short or short[0].name} back to the dump to fill up?",
                      f"{short[0].short or short[0].name} to the dump?", 45, 2, 600, sq=short[0].id, auto=True)
        if medic is not None and C.fit(medic) and t - clock.get("visit", -9999) > 1800 and not st.get("visit"):
            hurt = returns(game, p)["hurt"]
            if hurt >= 2:
                clock["visit"] = t
                C.ask(game, medic, "visit", "c_request", f"{hurt} of ours are lying wounded. They would be "
                      f"glad to see you.", f"visit the {hurt} wounded?", 45, 2, 1800, auto=True)
    v = st.get("visit")
    if v:
        if t > v["until"]:
            st["visit"] = None
        else:
            seen = [m for m in game.near(p.x, p.y, 4, p.side) if m is not p and m.alive and m.state == "ok" and
                    (m.downed or m.ai.get("at_aid") is not None) and m.id not in v["seen"]]
            for m in seen[:4]:
                v["seen"].append(m.id)
                m.morale = min(100.0, m.morale + 10)
                C.warm(game, m, p, 4, f"you came to see {m.him} when {m.he} was hit")
                if m.squad is not None:
                    m.squad.morale = min(100.0, m.squad.morale + 1)
            if seen:
                game.msg(f"You stop by {seen[0].rank_short} {seen[0].last_name}"
                         + (f" and {len(seen) - 1} more" if len(seen) > 1 else "") +
                         ". There isn't much to say. It matters that you came.", "good")
    # ---- what intelligence has (company and up)
    if tr >= 3 and t - clock.get("tray:intel", -9999) > 900:
        brain = game.brains[p.side]
        cs = [c for c in brain.contacts.values() if t - getattr(c, "turn", t) < 600]
        if cs:
            guns = sum(1 for c in cs if c.kind in ("mg", "hmg", "gun", "at", "atgun", "bunker", "mortar",
                                                   "tank", "vehicle"))
            post(game, None, f"Intelligence has {len(cs)} enemy positions marked in the last ten minutes, "
                             f"{guns} of them guns or armour.", 3, "intel", 900, "staff")


# ============================================================================ the answers
def _ans_wont(game, q, a, yes, how):
    p = game.player
    m = C.who(game, q["data"]["man"])
    if m is None or not m.active:
        return
    if yes:
        from .skills import level, use
        m.morale = min(100.0, m.morale + 8 + 1.5 * level(p, "leadership"))
        m.suppression = max(0.0, m.suppression - 15)
        use(game, p, "leadership", 0.2)
        PP.like(game, m, 3, f"you got {m.him} moving when {m.he} couldn't")
        game.msg(f"You get a hand on {m.last_name}'s shoulder and tell {m.him} where to go. {m.He} goes.", "good")
    elif yes is None and a is not None and C.fit(a):
        m.morale = min(100.0, m.morale + 6)
        post(game, a, f"I got {m.last_name} moving. It wanted doing.", 2, kind="fixed", opener="c_done_it")
    # (no: he is left where he is)


def _ans_advise(game, q, a, yes, how):
    p = game.player
    sq = p.squad
    if sq is None:
        return
    if yes:
        _suppress(game, sq, p)
        if a is not None:
            PP.like(game, a, 1.5, f"you took {a.his} advice")
        game.msg("You give the word. Every rifle in the section opens up.", "good")
    elif yes is None and a is not None and C.fit(a) and C.esteem(game, a, p) > -20:
        _suppress(game, sq, p)
        post(game, a, "I had them win the fire fight. Somebody had to say it.", 1, kind="fixed",
             opener="c_done_it")
    elif yes is False and a is not None:
        PP.like(game, a, -2, f"you wouldn't hear {a.him}")


def _ans_fire(game, q, a, yes, how):
    if not yes:
        return
    p = game.player
    d = q["data"]
    if game.support.request_fire(p.side, d["x"], d["y"], caller=p):
        game.stats["fire_missions"] = game.stats.get("fire_missions", 0) + 1
        game.msg("The radio operator passes the grid. 'Shot, over.'", "radio")
    else:
        game.msg("The guns have taken another task. Nothing comes.", "warn")


def _ans_pullback(game, q, a, yes, how):
    p = game.player
    s = next((x for x in game.squads if x.id == q["data"]["sq"]), None)
    if s is None or s.gone:
        return
    if yes:
        sent, fails = game.command.issue(game, [s], "retreat", say=False)
        game.msg(f"You let {s.short or s.name} come back." if sent else
                 f"Your word doesn't reach {s.short or s.name}.", "info")
        for m in s.members:
            if m.active:
                C.warm(game, m, p, 1.5, "you let them come back when they were finished")
    elif yes is False:
        s.morale = max(0.0, s.morale - 4)
        for m in s.members:
            if m.active:
                C.warm(game, m, p, -1.5, "you kept them there")
        game.msg(f"{s.short or s.name} stays where it is. That was your decision.", "warn")
    # (no answer: their own sergeant decides, as he would have)


def _ans_party(game, q, a, yes, how):
    p = game.player
    sq = p.squad
    if sq is None or sq.__dict__.get("task") is not None:
        return
    kind = q["data"]["task"]
    if yes or (yes is None and a is not None and C.fit(a) and C.esteem(game, a, p) > -10):
        from .tasks import assign
        assign(game, sq, kind, by=p if yes else a)
        if yes:
            game.msg("You tell off two men for it.", "info")
        else:
            post(game, a, "I sent two men for ammunition." if kind == "ammo" else
                 "I sent two men back with the casualty.", 2, kind="fixed", opener="c_done_it")
    elif yes is False and kind == "casevac":
        for m in sq.members:
            if m is not p and m.active:
                C.warm(game, m, p, -2, "you left a man lying")


def _ans_newman(game, q, a, yes, how):
    p = game.player
    m = C.who(game, q["data"]["man"])
    if m is None or not m.active:
        return
    if yes:
        from .skills import level, use
        m.morale = min(100.0, m.morale + 8 + level(p, "leadership"))
        use(game, p, "leadership", 0.15)
        PP.like(game, m, 4, f"you had a word with {m.him} when {m.he} was new")
        game.msg(f"You sit down by {m.last_name} for a minute. {m.He} stops shaking.", "good")
    elif yes is None and a is not None and C.fit(a):
        m.morale = min(100.0, m.morale + 5)
        post(game, a, f"I had a word with {m.last_name}. {m.He}'ll do.", 3, kind="fixed", opener="c_done_it")


def _ans_charge(game, q, a, yes, how):
    p = game.player
    m = C.who(game, q["data"]["man"])
    if m is None or not m.alive:
        return
    sq = m.squad
    if yes:
        m.morale = max(0.0, m.morale - 10)
        PP.like(game, m, -15, f"you had {m.him} charged")
        for o in (sq.members if sq is not None else ()):
            if o is not m and o is not p and o.active:
                o.morale = min(100.0, o.morale + 2)
        game.duty.rep = min(100.0, game.duty.rep + 1)
        game.msg(f"{m.rank_short} {m.last_name} goes on a charge. The others watch {m.him} go, and say nothing.",
                 "info")
    elif yes is False:
        m.morale = min(100.0, m.morale + 6)
        PP.like(game, m, 5, f"you gave {m.him} another chance")
        game.msg(f"No charge. The sergeant will speak to {m.last_name}; {m.he} gets another chance.", "info")


def _ans_check(game, q, a, yes, how):
    p = game.player
    if yes:
        text = state_text(game, p, C.tier(game, p))
        game.msg(f"You give your state: '{text}'", "shout")
        game.duty.rep = min(100.0, game.duty.rep + 0.5)
    else:
        game.duty.rep = max(-100.0, game.duty.rep - (1.0 if yes is False else 0.5))
        if yes is None:
            game.msg(f"{q['data'].get('by_radio') or q['name']} gets no answer from you. It is noted.", "warn")


def _ans_errand(game, q, a, yes, how):
    p = game.player
    if yes and a is not None and C.free(a):
        C.give_job(game, a, p, "errand", 0, 500, sq=q["data"]["sq"])
        C.with_you(game, a, "runner out", 300)


def _ans_letters(game, q, a, yes, how):
    st = C.state(game)
    p = game.player
    st["letters"] = q["data"]["n"]
    squads = _squads(game, p)
    if yes:
        for s in squads:
            s.morale = min(100.0, s.morale + 1.5)
        game.duty.rep = min(100.0, game.duty.rep + 1)
        game.msg("You write them yourself, by a shaded torch. It takes a long time to find the words.", "info")
    elif yes is None and a is not None and C.fit(a):
        post(game, a, "The letters have gone, over my name. They should have had yours.", 3, kind="fixed",
             opener="c_done_it")
    elif yes is False:
        for s in squads:
            s.morale = max(0.0, s.morale - 1.0)


def _ans_resupply(game, q, a, yes, how):
    p = game.player
    s = next((x for x in game.squads if x.id == q["data"]["sq"]), None)
    if s is None or s.gone:
        return
    second = _man(game, C.state(game)["hq"], "second")
    if yes or (yes is None and second is not None and C.fit(second) and C.esteem(game, second, p) > -10):
        sent, fails = game.command.issue(game, [s], "resupply", say=False)
        if yes:
            game.msg(f"{s.short or s.name} is told to go back and fill up." if sent else
                     f"{s.short or s.name}: {fails[0][1] if fails else 'no way to reach them'}.", "info")
        elif sent:
            post(game, second, f"I sent {s.short or s.name} back for ammunition.", 2, kind="fixed",
                 opener="c_done_it")


def _ans_visit(game, q, a, yes, how):
    st = C.state(game)
    p = game.player
    if yes:
        st["visit"] = dict(until=game.turn + 1800, seen=[])
        game.msg("You will go round the wounded when you can. (Go to them: within a few yards is enough.)",
                 "info")
    elif yes is False:
        for s in _squads(game, p)[:6]:
            s.morale = max(0.0, s.morale - 0.5)


C.ANSWER.update(resupply=_ans_resupply, visit=_ans_visit, wont=_ans_wont, advise=_ans_advise, fire=_ans_fire,
                pullback=_ans_pullback, party=_ans_party, newman=_ans_newman, charge=_ans_charge, check=_ans_check,
                errand=_ans_errand, letters=_ans_letters)
