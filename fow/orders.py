"""The orders book: everything you've been told to do, at once.

Orders reach a soldier from several men at a time, by different routes: a sergeant shouting across a field,
the platoon sergeant grabbing his arm, a runner from company with a scrap of paper, the battalion net on the
radio, the adjutant's written orders, the fire direction centre's numbers.  Each has a man behind it who'll
know whether it was done, a time it must be done by, and what follows either way.

Rewards and punishments are the ones each army really used, and they really happen:
- praise and trust (duty.rep), a line in your record (command.merit), a commendation, a pass to the rear,
  the quartermaster's credit, promotion when the record's good enough, a recommendation for a medal;
- a dressing-down (or, in the Japanese army, a beating); extra duties - fatigues, KP, latrines - served at
  the next base (base.py: they come before anything else there); a fine, docked from your pay; confinement
  to camp (no pass); a charge before the company commander; reduction in rank; for the Red Army, the Special
  Department's attention and, at the end of it, a penal company.

book(game) lists them; the panel shows the first few; T opens the book (ui.OrdersState), where you can
choose a compatible local instruction. The governing order, navigation and Enter share one priority rule.
"""
from __future__ import annotations

import math

from .women import about as _of

# what failure costs, by army, as it escalates: (a first failure, on report (three), the last straw (five))
SANCTION = {
    "usa": ("a chewing-out, and extra duty - KP or the latrines", "company punishment under the 104th Article "
            "of War: fined, and restricted to the area", "reduced in grade"),
    "uk": ("a rocket from the sergeant, and fatigues", "put on a charge: before the company commander - "
           "confined to barracks and a stoppage of pay", "stripped of your stripe"),
    "canada": ("a rocket, and fatigues", "on a charge: CB and a stoppage of pay", "stripped of your stripe"),
    "australia": ("a blast from the sergeant, and fatigues", "on a charge: CB and a fine", "busted"),
    "germany": ("a dressing-down in front of the section, and extra duty", "Arrest - geschärfter Arrest, and "
                "no leave", "reduced in rank"),
    "ussr": ("a dressing-down before the section; the politruk hears of it", "a reprimand in your record, and "
             "the Special Department takes an interest", "reduced in rank - and the penal company next"),
    "japan": ("a beating from the NCO", "confinement and a mark in your record that goes home to your family",
              "reduced in rank"),
    "italy": ("a dressing-down, and extra duty", "consegna: confined, and pay stopped", "reduced in rank"),
    "france": ("a dressing-down, and fatigues", "salle de police: confined, pay stopped", "reduced in rank"),
    "poland": ("a dressing-down, and fatigues", "arrest, and pay stopped", "reduced in rank"),
}
PRAISE = {"usa": "he'll remember it", "uk": "he'll remember it", "germany": "he'll note it",
          "ussr": "a word to the company commander", "japan": "it reflects well on you"}


def sanction(nation, level, rank=None) -> str:
    """What the army does to a man at this level of trouble (a private can't be reduced: filthy jobs and the
    point, instead; a Soviet private goes to the penal company)."""
    if level >= 2 and rank is not None and rank <= 0:
        return ("the penal company" if nation == "ussr" else
                "every filthy job going, and the point on every patrol for the rest of the war")
    return SANCTION.get(nation, SANCTION["uk"])[max(0, min(2, level))]


def _watch(game) -> bool:
    p = game.player
    return p is not None and p.has_tool("watch") is not None


def _clock(game, turn):
    """The time of day - with a watch; without one, nothing to say."""
    if turn is None or not _watch(game):
        return ""
    t = game.now() + __import__("datetime").timedelta(seconds=turn - game.turn)
    return t.strftime("%H:%M")


def _left(game, turn):
    """How long till then: to the minute with a watch, by feel without."""
    if turn is None:
        return ""
    return left_words(game, turn - game.turn)


def left_words(game, d) -> str:
    if d <= 0:
        return "overdue"
    if _watch(game):
        if d < 90:
            return f"{d} s"
        if d < 3600:
            return f"{d // 60} min"
        return f"{d // 3600} h {d % 3600 // 60} min"
    return ("any moment" if d < 120 else "a few minutes" if d < 600 else "within the half hour" if d < 2100 else
            "within the hour" if d < 4500 else "a couple of hours" if d < 3 * 3600 else "hours yet")


# ============================================================================ the section's order, in words
# (what the leader's manoeuvre of the moment is called when it isn't simply going at the objective)
NOW_WORDS = {"flank": "round their flank", "suppress": "covering fire", "resupply": "draw ammunition first",
             "ambush": "hold your fire until they're close", "dig": "dig in", "assault": "go in",
             "regroup": "close up on the leader", "rally": "rally on the leader"}


def place_at(game, pos, slack=3):
    """The named ground at a spot (the objective whose circle it's in), or None."""
    if pos is None or game.map is None:
        return None
    best = None
    for ob in game.map.objectives:
        d = math.hypot(ob.x - pos[0], ob.y - pos[1])
        if d <= ob.radius + slack and (best is None or d < best[0]):
            best = (d, ob)
    return best[1] if best is not None else None


def known_enemy_objective(game):
    """The nearest ground the player's side believes isn't ours: what a commander with no plan goes for.
    (What the side has been told, not the truth: ground taken out of everyone's sight isn't known yet.)"""
    p, m = game.player, game.map
    if p is None or m is None:
        return None
    from .plan import ob_sector, sector_key
    here = sector_key(game, p.x, p.y)
    objs = [o for o in m.objectives if believed_owner(game, o) != p.side]
    local = [o for o in objs if ob_sector(game, o) == here]
    objs = local or objs
    return min(objs, key=lambda o: abs(o.x - p.x) + abs(o.y - p.y)) if objs else None


def believed_owner(game, ob):
    """Who the player has down as holding this ground: what he can see for himself, what he was last
    told (game.on_objective_taken), and failing those his side's reports."""
    p = game.player
    m = game.map
    if p is not None and m.in_bounds(ob.x, ob.y) and m.visible[ob.x, ob.y] and \
            math.hypot(ob.x - p.x, ob.y - p.y) <= ob.radius + 12:
        return ob.owner
    if "player_knows" in ob.__dict__:
        return ob.__dict__["player_knows"]
    rep = ob.__dict__.get("reported_owners") or {}
    return rep[p.side] if p is not None and rep.get(p.side) is not None else ob.owner if game.turn < 30 else None


def objective_stake(game, ob):
    """Why the player would hear of this objective changing hands: "here" (his section's objective, his
    sector's fight, or in sight), a sector's name (heard over a radio or as a commander), or None."""
    p = game.player
    if p is None or game.map is None:
        return None
    from .plan import ob_sector, sector_key
    sq = p.squad
    if sq is not None:
        o = sq.order
        it = sq.rep.get("intent") or {}
        objs = game.map.objectives
        if (o.obj is not None and 0 <= o.obj < len(objs) and objs[o.obj] is ob) or \
                (it.get("target") is not None and tuple(it["target"]) == ob.pos):
            return "here"
        if sq.rep.get("plan_key") is not None and tuple(sq.rep["plan_key"]) == ob_sector(game, ob):
            return "here"
    key = ob_sector(game, ob)
    if key == sector_key(game, p.x, p.y):
        return "here"
    d = math.hypot(ob.x - p.x, ob.y - p.y)
    if d <= ob.radius + 30 or (game.map.in_bounds(ob.x, ob.y) and game.map.visible[ob.x, ob.y]):
        return "here"
    if game.command.billet is not None or p.has_tool("radio") or p.has_tool("handradio"):
        sec = game.strategic.at(*key) if game.strategic is not None else None
        return sec.name if sec is not None else "the next sector"
    return None


LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
HELD_COL = {"ours": (140, 200, 255), "theirs": (255, 140, 120), None: (230, 220, 120)}


def legend(game) -> list:
    """The objectives as the map sheet, the minimap and the pencil marks on the view all letter them:
    [dict(letter, ob, held ("ours"/"theirs"/None for not known), mine (your orders name it), here (in
    your own sector))]. Your sector's ground comes first and keeps its letters while you're in it; the
    neighbours' follows, nearest first. One letter each: the window on the moving world holds several
    sectors' ground, and they used to be A to H over and over on one sheet, 1 to 54 on another."""
    p, m = game.player, game.map
    if p is None or m is None or not m.objectives:
        return []
    px, py = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
    c = game.__dict__.get("_legend")
    key = (game.turn, px, py, id(m), len(m.objectives))
    if c is not None and c[0] == key:
        return c[1]
    from .plan import ob_sector, sector_key
    here = sector_key(game, px, py)
    mine = ordered_objective(game)
    local = [o for o in m.objectives if ob_sector(game, o) == here]
    local.sort(key=lambda o: (o.__dict__.get("_world_pos") or o.pos)[::-1])     # (north to south, then west to east)
    rest = sorted((o for o in m.objectives if ob_sector(game, o) != here),
                  key=lambda o: max(abs(o.x - px), abs(o.y - py)))
    out = []
    for k, o in enumerate(local + rest):
        who = believed_owner(game, o)
        out.append(dict(letter=LETTERS[k] if k < len(LETTERS) else "+", ob=o,
                        held="ours" if who == p.side else None if who is None else "theirs",
                        mine=o is mine, here=k < len(local)))
    game.__dict__["_legend"] = (key, out)
    return out


def ordered_objective(game):
    """The objective the player's orders are about: the one the arrow names, or (held in reserve, round
    a flank, back at the dump) the one his company's plan is going for."""
    nav = navigation(game)
    ob = place_at(game, nav[:2], 0) if nav is not None else None
    if ob is None:
        from .plan import main_objective
        ob = main_objective(game)
    return ob


def ground_line(game):
    """Standing on an objective: what's happening to it, as a man there can tell. (Taking ground was
    invisible until the shout that it was ours.)"""
    p, m = game.player, game.map
    if p is None or m is None or not p.alive or p.state != "ok":
        return None
    for ob in m.objectives:
        if (ob.x - p.x) ** 2 + (ob.y - p.y) ** 2 > ob.radius * ob.radius:
            continue
        name = ob.name[:1].upper() + ob.name[1:]
        if ob.contested:
            return f"{name}: fought over - they're still in here."
        if ob.owner == p.side:
            return f"{name}: ours."
        if getattr(ob, "capturing_side", None) == p.side:
            left = max(1, 20 - int(ob.hold_time))
            return f"{name}: clear of them. Ours in " + (f"{left} s." if _watch(game) else "a moment.")
        return f"{name}: theirs."
    return None


def squad_words(game, sq) -> dict:
    """The section's order as its leader would give it to one of his men.

    goal is the standing task (what the section was sent to do); now is the manoeuvre of the moment on
    the way to it (round a flank, back for ammunition, halted to reorganise).  Only a new goal is a new
    order: the rest is how the sergeant is going about it, and changes the panel without being announced.
    """
    from .ai import order_target
    m = game.map
    p = game.player
    o = sq.order
    it = sq.rep.get("intent") or {}
    objs = m.objectives
    ordered = objs[o.obj] if o.obj is not None and 0 <= o.obj < len(objs) else None
    target = order_target(game, sq)
    mission = it.get("mission") if it and it.get("target") is not None else None
    goal_ob = None
    if mission is not None:
        goal_ob = next((b for b in objs if b.pos == tuple(it["target"])), None)
    if goal_ob is None and ordered is not None:
        goal_ob = ordered
        mission = {"attack": "seize", "assault": "seize", "defend": "defend"}.get(o.kind, mission)
    lead = sq.leader
    lname = f"{lead.rank_short} {lead.last_name}" if lead is not None else "the leader"
    goal, now = None, None
    point, label = target, None
    issued = it.get("issued", o.issued) if mission is not None else o.issued
    role_line = True
    if o.kind == "retreat" or sq.rep.get("withdrawing", 0) > game.turn:
        goal, label, issued, role_line = "We're pulling out. Fall back.", "Fall back", o.issued, False
    elif o.kind == "move" and sq.rep.get("relieved", 0) > game.turn:
        goal, label, issued, role_line = "Relieved. Fall back and rest.", "Fall back and rest", o.issued, False
    elif o.kind in ("follow", "regroup"):
        goal, label, issued = f"Stay on {lname}.", f"Stay on {lname}", o.issued
    elif mission == "reserve":
        goal, label = "In reserve. Wait here for the word.", "Wait in reserve"
        if place_at(game, target, 0) is not None and o.kind == "defend" and target != tuple(it["target"]):
            now = f"up to {place_at(game, target, 0).name} in support"
            label = f"Support at {place_at(game, target, 0).name}"
    elif goal_ob is not None:
        name = goal_ob.name
        ours = goal_ob.owner == sq.side and (it.get("completed") or o.kind == "defend" or
                                             believed_owner(game, goal_ob) == sq.side)
        if mission == "screen":
            goal, label = f"Outpost at {name}: report, delay, fall back.", f"Outpost at {name}"
        elif mission == "seize" and not ours:
            goal, label = f"Take {name}.", f"Take {name}"
        else:
            goal, label = f"Hold {name}.", f"Hold {name}"
        if it.get("halted"):
            now, label = "hold here while the section reorganises", "Hold here"
        elif o.drill and ordered is goal_ob:
            from .doctrine import DRILLS
            head, _, gloss = DRILLS[o.drill]["label"].partition(":")
            # ("Stosstrupp: storm party" is said as the gloss; "Deep echelon: first and second" as its name)
            now = (gloss.strip() if gloss and " " not in head else head).lower()
        elif ordered is not goal_ob and not (target is not None and place_at(game, target, 0) is goal_ob):
            now = NOW_WORDS.get(o.kind) or ("hold here for now" if o.kind in ("defend", "hold") else
                                            "move up" if o.kind == "move" else None)
            label = (now or label)
            label = label[:1].upper() + label[1:]
    else:
        near = place_at(game, target, 0)
        where = near.name if near is not None else None
        goal = {"attack": f"Take {where or 'their position'}.", "assault": f"Assault {where or 'their position'}.",
                "defend": f"Hold {where or 'this ground'}.", "move": f"Move up to {where}." if where else "Move up.",
                "hold": "Hold here and keep your eyes open.", "dig": "Dig in here.",
                "suppress": f"Covering fire on {where or 'their position'}.",
                "flank": f"Round the flank of {where or 'their position'}.",
                "ambush": "Ambush: hold your fire until they're close.", "resupply": "Draw ammunition.",
                "mount": "Mount up.", "dismount": "Dismount.", "rally": f"Rally on {lname}."}.get(o.kind)
        if goal is None:
            goal = o.describe(game) + "."
        label = goal.split(":")[0].rstrip(".")
    text = goal + (f" Now: {now}." if now else "")
    detail = None
    from .plan import for_squad, brief, role_sentence
    pl, role = for_squad(game, sq)
    if pl is not None and role is not None and pl.get("main") is not None and plan_current(game, pl):
        detail = brief(game, pl, sq)
        if role_line and mission != "reserve":
            text += " " + role_sentence(game, pl, sq)
    # as he says it: the place pointed out, the way a sergeant gives it to a man who has no map
    where = ""
    if point is not None and p is not None:
        d = math.hypot(point[0] - p.x, point[1] - p.y)
        if d >= 8:
            from .senses import direction_word
            yd = int(round(d * 2.2 / 50.0) * 50) or 50
            where = f" That way: {direction_word(point[0] - p.x, point[1] - p.y)}, {yd} yards."
    say = f"{lname}: '{goal}{where}'"
    if point is not None:
        point = (int(point[0]), int(point[1]), label or goal.rstrip("."))
    return dict(goal=goal, now=now, text=text, detail=detail, say=say, point=point, issued=issued, label=label)


def plan_current(game, pl) -> bool:
    """Whether a plan's ground is still on the map it was made for (a plan made before the window moved
    names objectives by keys that are gone: it's remade at the commander's next round)."""
    from .plan import _index
    return pl.get("main") in _index(game)


def book(game) -> list:
    """Received instructions, with authority, governing/active status and reasons; governing order first."""
    from .duty import REWARD
    p = game.player
    out = []
    if p is None:
        return out
    nat = p.nation
    duty = getattr(game, "duty", None)
    if duty is not None and (game.renegade or duty.arrest or duty.disgraced):
        from .conduct import status
        out.append(dict(key='conduct', who='Your comrades', how='their reaction to your actions',
                        text=status(game), issued=None, due=None, point=None, authority=0,
                        reward='cooperation restored, followed by an HQ debrief',
                        penalty='further deliberate attacks renew hostility', urgent=True))
    strikes = duty.strikes if duty is not None else 0
    next_level = 0 if strikes < 2 else 1 if strikes < 4 else 2
    # the mission (a briefing: raids, patrols, agents, the navy's and the air force's jobs)
    from .scenarios import mission_line, mission_point
    ml = mission_line(game)
    ms = game.__dict__.get("mission") or {}
    if ml:
        point = mission_point(game)
        if point and ms.get("kind") == "agent" and ms.get("stage") in ("find", "kill", "photo", "send"):
            from .senses import direction_word
            dx, dy = point[0] - p.x, point[1] - p.y
            distance = int(round(math.hypot(dx, dy) * 2.2 / 10) * 10)
            ml += f" Lead: {point[2]}; {direction_word(dx, dy)}, about {distance} yards."
        who = {"agent": "operations headquarters, your briefing officer", "raid": "the raid commander's briefing",
               "patrol": "the company commander's briefing"}.get(ms.get("kind"),
                   "battalion's briefing" if ms.get("authority", mission_authority(ms)) >= 12 else "company's briefing")
        out.append(dict(key="mission", who=who, how="briefing", text=ml, issued=ms.get("start"), due=None,
                        reward="verified mission service; decorations require separately witnessed deeds",
                        penalty="the mission fails - and the men who sent you will know why", urgent=False,
                        point=point, authority=ms.get("authority", mission_authority(ms))))
    from .service import entry as service_entry
    service = service_entry(game)
    if service:
        out.append(service)
    from .debrief import entry as debrief_entry
    personnel = debrief_entry(game)
    if personnel:
        out.append(personnel)
    from .contacts import entry as intelligence_entry
    intelligence = intelligence_entry(game)
    if intelligence:
        out.append(intelligence)
    from .contacts import entries as contact_entries
    out.extend(contact_entries(game))
    # the men who command you, in the field
    if duty is not None:
        for t in duty._tasks():
            r = REWARD.get(t["kind"], 2)
            how = "shouted" if t["kind"] in ("down", "help", "fire", "come", "gun", "ammo") else "told you"
            returning = (t["kind"] == "scout" and t.get("leg") == "back") or \
                (t["kind"] == "fetch" and p.ai.get("resupplied_turn", -1) >= t["issued"])
            text = f"Report back to {t['by_name']} with what you brought back." if returning else duty.told(game, t)
            out.append(dict(key=f"duty:{t.get('uid')}", uid=t.get("uid"),
                            who=f"{t['by_name']}" + (f", {t['by_role'].lower()}" if t.get("by_role") else ""),
                            how=how, text=text + (" (Deadline paused: " + t['compliance'] + ".)" if t.get('compliance') else ""),
                            issued=t["issued"], due=t["deadline"],
                            reward=_of(duty._actor(game, t["by"]), ("his trust" if r < 3 else "his trust, and a line in your record") +
                                       f" ({PRAISE.get(nat, 'he will remember it')})"),
                            penalty=f"a strike against you: {sanction(t.get('by_nation', nat), next_level, p.rank)}",
                            urgent=t["kind"] in ("down", "help", "fire", "come"), point=duty.task_point(game, t),
                            authority=t.get("authority", issuer_rank(game, t)), task=t))
    # a fire mission for your gun or tube
    if game.support is not None and game.map is not None:
        f = game.support.fires
        pm = f.player_mission(game)
        if pm is not None:
            b, m = pm
            out.append(dict(key="fire", who="the section chief" if b.kind != "mortar" else "the platoon sergeant",
                            how="the fire direction centre's numbers", text=f.order_text(game), issued=m.get("start"),
                            due=m.get("deadline"), reward="your standing with the battery, and a line in your record",
                            penalty="he fires your rounds himself - and you're on report", urgent=True, point=None,
                            authority=9))
    # the adjutant's written orders
    from . import base as BASE
    bo = game.__dict__.get("base_order")
    if bo:
        rw = bo.get("reward") or {}
        bits = []
        if rw.get("credit"):
            bits.append(f"{rw['credit']} credit with the quartermaster")
        if rw.get("merit", 0) >= 3:
            bits.append("a line in your record")
        elif rw.get("merit"):
            bits.append("a note in your record")
        if rw.get("rep"):
            bits.append("the adjutant's good opinion")
        out.append(dict(key="base", who=f"{bo['by']['name']}, {bo['by'].get('role', 'adjutant')}"
                                        f"{', ' + bo['by']['base'] if bo['by'].get('base') else ''}",
                        how="written orders" if bo["kind"] != "guard" else "detailed at the guardroom",
                        text=BASE.order_line(game), issued=bo.get("issued"), due=bo.get("deadline"),
                        reward=", ".join(bits) or "the adjutant's good opinion",
                        penalty=f"a strike against you: {sanction(nat, next_level, p.rank)}", urgent=False,
                        point=BASE.order_point(game), authority=bo.get("authority", bo["by"].get("rank", 10))))
    # a sailor ashore
    if game.__dict__.get("ship_ashore"):
        ctx = game.ship_ashore
        out.append(dict(key="liberty", who=f"the officer of the deck, {ctx['ship_name']}", how="liberty card",
                        text="Back aboard by 0500 - the port director has the boat.", issued=ctx.get("left"),
                        due=ctx.get("back_by"), reward="another liberty, next time in port",
                        penalty="adrift: captain's mast in the morning; miss her sailing and you're a deserter",
                        urgent=False, point=None))
    elif game.__dict__.get("awol"):
        out.append(dict(key="awol", who="the military police", how="a warrant", issued=None, due=None,
                        text="You're absent without leave. Report yourself to the adjutant or the port director.",
                        reward="a stoppage of pay, not the stockade", penalty="arrest: the stockade, then company "
                        "punishment", urgent=True, point=None))
    # your unit's orders, as your leader gives them — plus company & platoon objectives in the chain
    sq = p.squad
    if sq is not None and not sq.player_led and sq.leader is not None and not sq.leader.is_player and \
            game.sector is not None:
        w = squad_words(game, sq)
        if w["text"]:
            out.append(dict(key="squad", echelon="squad",
                            who=f"{sq.leader.full_name}, your {sq.leader.role_name.lower()}",
                            how=_route(game, sq.leader), text=w["text"], gist=w["goal"], detail=w["detail"],
                            say=w["say"], issued=w["issued"], due=None,
                            reward="the section's opinion of you; merit for ground taken",
                            penalty="leave the fight without authority and it's desertion", urgent=False,
                            point=w["point"], authority=sq.leader.rank))
    # Multi-echelon operational picture: platoon & company objectives alongside the section's immediate task
    if sq is not None and game.sector is not None and game.map is not None:
        from . import plan as _plan
        f = getattr(sq, "formation", None)
        plt = f if (f is not None and f.echelon == "platoon") else None
        coy = (plt.parent if plt is not None else f)
        while coy is not None and coy.echelon not in ("company", "battalion"):
            coy = coy.parent
        pl, role = _plan.for_squad(game, sq)
        if plt is not None and plt.commander is not p:
            p_objs = []
            for s2 in plt.squads:
                if s2.gone or s2.order.obj is None or not 0 <= s2.order.obj < len(game.map.objectives):
                    continue
                ob2 = game.map.objectives[s2.order.obj]
                if ob2 not in p_objs:
                    p_objs.append(ob2)
            if p_objs:
                ob0 = p_objs[0]
                verb = "Hold" if believed_owner(game, ob0) == p.side else "Take"
                p_txt = f"{plt.short}: {verb.lower()} {ob0.name}" + (
                    f" and support {p_objs[1].name}" if len(p_objs) > 1 else "") + "."
                out.append(dict(key="echelon:platoon", echelon="platoon",
                                who=f"{plt.short} ({plt.commander_label()})",
                                how="platoon orders", text=p_txt, gist=p_txt, issued=None, due=None,
                                reward="platoon cohesion and ground taken", penalty="-", urgent=False,
                                point=(ob0.x, ob0.y, f"{verb} {ob0.name}"), authority=7))
        if pl is not None and pl.get("main") is not None and plan_current(game, pl):
            mi = _plan._index(game).get(pl["main"])
            mob = game.map.objectives[mi] if mi is not None and 0 <= mi < len(game.map.objectives) else None
            if mob is not None:
                coy_name = coy.short if coy is not None else "Company"
                c_txt = f"{coy_name} plan: {_plan.brief(game, pl, sq)}"
                out.append(dict(key="echelon:company", echelon="company",
                                who=f"{coy_name} ({coy.commander_label()})" if coy is not None else "Company HQ",
                                how="company operation order", text=c_txt, gist=f"Company main effort: {mob.name}",
                                issued=None, due=None, reward="sector control and campaign advance", penalty="-",
                                urgent=False, point=(mob.x, mob.y, f"Company effort: {mob.name}"), authority=10))
    cmd = game.command
    if cmd.billet is not None or (sq is not None and sq.player_led):
        from . import plan as _plan
        text = point = detail = None
        pl = _plan.for_player(game, whole=True)
        if pl is not None:
            text, point, detail = pl
        else:
            # no plan has come down: the nearest ground your own side knows the enemy to hold
            ob = known_enemy_objective(game)
            if ob is not None:
                text, point = f"Take {ob.name}.", (ob.x, ob.y, f"Take {ob.name}")
        if text:
            out.append(dict(key="command", echelon="battalion" if cmd.billet is not None else "company",
                            who="battalion" if cmd.billet is not None else "company",
                            how="the battalion net" if p.has_tool("radio") else "a runner",
                            text=text, detail=detail, gist=text.split(". ")[0],
                            issued=None, due=None, reward="a reported contribution to the operation",
                            penalty="relieved of your command if it goes badly enough", urgent=False,
                            point=point, authority=12 if cmd.billet is not None else 10))
    field = game.__dict__.get("field_order")
    if field and field.get('journey'):
        if tuple(field['journey']) == (game.sector.x,game.sector.y):
            game.__dict__.pop('field_order',None)
            game.msg('You have reached the sector selected for your staff visit.', 'good')
            field = None
        else:
            from .base import _next_edge
            field['edge'] = _next_edge(game,field['journey'])
            field['sector'] = (game.sector.x,game.sector.y)
    if field and field.get("sector") == (game.sector.x, game.sector.y):
        edge = field.get("edge")
        pt = exit_point(game, edge) if edge else field.get("point")
        out.append(dict(key="field", echelon="hq", who=field["who"], how="headquarters orders", text=field["text"],
                        issued=field["issued"], due=None, reward="carry out headquarters' instructions", penalty="-",
                        urgent=True, point=pt, authority=field["authority"], reason=field["reason"]))
    # medical evacuation / urgent medical care when badly wounded
    from .medevac import order_line, needs_medical_attention, critical_wounds, care_target
    mv = order_line(game)
    if mv:
        out.insert(0, dict(key="medevac", echelon="medical", who="the battalion aid post", how="the radio",
                           text=mv, issued=game.turn, due=None, reward="evacuation and a hospital bed",
                           penalty="bleed out on the field", urgent=True, point=None, authority=15))
    elif needs_medical_attention(game):
        pt = care_target(game)
        crit = critical_wounds(game)
        where = pt[2] if pt is not None else "get a dressing on and find a medic"
        out.insert(0, dict(key="medical", echelon="medical",
                           who="your own body (medical emergency)" if crit else "medical discipline",
                           how="wounds", text=f"Badly wounded: {where}.",
                           gist="Seek medical attention", issued=game.turn if crit else None, due=None,
                           reward="live to fight another day", penalty="bleed out or collapse from shock",
                           urgent=True, point=pt, authority=15 if crit else 6))
    return _prioritize(game, out)


def mission_authority(ms):
    """Common rank grades; old saves retain the authority implied by their briefing."""
    return 13 if ms.get("kind") == "agent" else 12 if ms.get("kind") in ("take", "hold", "rearguard") else 10


def issuer_rank(game, task):
    if "by_rank" in task:
        return task["by_rank"]
    who = next((a for a in game.actors if a.id == task.get("by")), None)
    return who.rank if who is not None else 3


def _supports(game, order, primary):
    """Local execution of a mission is allowed; a different destination is not a new mission."""
    if order['key'] in ('conduct', 'medical', 'medevac', 'echelon:platoon', 'echelon:company'):
        return True  # ceasing friendly fire, saving your life, and higher-echelon context always stand alongside duty
    if order["key"] in ("personnel", "intelligence") or order["key"].startswith("contact:"):
        from .debrief import release_allowed
        return release_allowed(game)
    if order["key"] == "service" and game.player.ai.get("service_order", {}).get("kind") == "repair":
        # A senior commander can release his own vehicle to the workshops in a quiet sector.
        return game.player.rank >= primary["authority"] and game.turn - game.player.fired_turn > 120
    t = order.get("task")
    if t:
        if t["kind"] == "down":
            return True
        pt = order.get("point")
        if t["kind"] in ("help", "ammo") and pt:
            return max(abs(pt[0] - game.player.x), abs(pt[1] - game.player.y)) <= 3
    if primary["key"] != "mission":
        return False
    ms = game.__dict__.get("mission") or {}
    k = ms.get("kind")
    if ms.get("stage") in ("return", "exfil", "home", "withdraw", "away", "out"):
        return False
    if order["key"] in ("squad", "command"):
        sq = game.player.squad
        if k not in ("take", "hold", "rearguard") or not order["point"]:
            return False
        if order["key"] == "squad":
            # The section is how a man in the ranks carries out the briefing: its objective, its flank,
            # its reserve position all support it (scenarios.mission_point sends him there). Only its
            # running away doesn't.
            return sq.order.kind != "retreat" and sq.rep.get("withdrawing", 0) <= game.turn
        return any(max(abs(ob.x - order["point"][0]), abs(ob.y - order["point"][1])) <= ob.radius
                   for ob in game.map.objectives if k != "take" or ob.owner != game.player.side)
    if t:
        if t["kind"] == "dig" and k in ("hold", "rearguard"):
            pt = primary.get("point")
            return pt is not None and max(abs(pt[0] - game.player.x), abs(pt[1] - game.player.y)) <= 8
    return False


def _prioritize(game, out):
    if not out:
        return out
    from .data.ranks import COMMAND_LEVEL
    for o in out:
        o.setdefault("authority", 8 if o["key"] in ("medevac", "medical", "liberty", "awol") else 3)
        o.setdefault("echelon", "medical" if o["key"] in ("medevac", "medical") else
                     "squad" if o["key"] == "squad" else
                     "company" if o["key"] in ("command", "mission") else "personal")
        o["authority_name"] = ("medical emergency" if o["key"] in ("medevac", "medical") else
                               "unit discipline" if o['key'] == 'conduct' else
                               "service visit" if o["key"].startswith("contact:") else
                               "reporting procedure" if o["key"] in ("personnel", "intelligence") else
                               o["echelon"] if o["key"].startswith("echelon:") else
                               COMMAND_LEVEL.get(o["authority"], "section"))
    med_urgent = next((o for o in out if o["key"] in ("medevac", "medical") and o["authority"] >= 15), None)
    mission = next((o for o in out if o["key"] == "mission"), None)
    directives = [o for o in out if o["key"] in ("mission", "base", "field")]
    primary = med_urgent or mission
    if primary is None and directives:
        primary = max(directives, key=lambda o: (o["authority"], o["issued"] or 0))
    if primary is not None and primary is not med_urgent:
        # Only an actual received order can supersede the briefing, never the generic side AI's target.
        for o in sorted(out, key=lambda o: o["issued"] or 0):
            if o["key"] in ("squad", "command", "medevac", "medical", "liberty", "awol",
                            "echelon:platoon", "echelon:company"):
                continue
            if o["authority"] >= primary["authority"] and (o["issued"] or 0) > (primary["issued"] or 0):
                primary = o
    elif primary is None:
        tasks = [o for o in out if o["key"] not in ("squad", "command", "echelon:platoon", "echelon:company")]
        fallback = [o for o in out if not o["key"].startswith("echelon:")] or out
        primary = min(tasks or fallback, key=lambda o: (-o["authority"], not o["urgent"], o["due"] or 10 ** 12))
    protected = bool(directives)
    for o in out:
        o["governing"] = o is primary
        o["deferred"] = protected and o is not primary and not _supports(game, o, primary)
        o["status"] = "Governing" if o is primary else "Deferred" if o["deferred"] else "Supporting"
        if o["deferred"]:
            o["reason"] = f"{primary['who']} has priority. This order cannot redirect you." + \
                (" Its deadline is paused." if o["due"] is not None else "")
        elif o is primary and mission is not None and o is not mission:
            o["reason"] = o.get("reason") or "Newer orders from an equal or higher authority take precedence."
        elif o is primary:
            o["reason"] = o.get("reason") or "This order governs the arrow and Enter. Local directions must support it."
        else:
            o["reason"] = "A local instruction you can follow without replacing the governing order."
    chosen = next((o for o in out if o["key"] == game.__dict__.get("order_focus") and not o["deferred"]), primary)
    for o in out:
        o["active"] = o is chosen
    out.sort(key=lambda o: (not o["governing"], o["deferred"], not o["active"], not o["urgent"],
                            o["due"] or 10 ** 12))
    return out


def queue_order(sq, kind, target=None, radius=4) -> None:
    q = sq.rep.setdefault("queue", [])
    q.append(dict(kind=kind, target=target, radius=radius))
    if len(q) > 6:
        del q[0]


def next_queued(game, sq) -> bool:
    """The section has finished an order: give it the next one it was told to queue."""
    q = sq.rep.get("queue")
    if not q or game.turn - sq.last_contact < 5:
        return False
    nxt = q.pop(0)
    from .ai import Order
    sq.order = Order(nxt["kind"], target=nxt.get("target"), radius=nxt.get("radius", 4), issued=game.turn,
                     src="player")
    sq.arrived = False
    sq.positions = {}
    sq.rep.pop("queued_called", None)
    if nxt["kind"] == "flank" and nxt.get("target") is not None:
        sq.flank_target = nxt["target"]
        sq.state = "flank"
        from . import maneuver
        maneuver.bind(game, sq, nxt["target"])
    return True


def cancel_current(sq) -> None:
    from .ai import Order
    sq.rep.pop("queue", None)
    sq.order = Order("hold", target=(sq.leader.x, sq.leader.y) if sq.leader else None, radius=6,
                     issued=0, src="player")


def governing(game):
    return next((o for o in book(game) if o["governing"]), None)


def active(game):
    return next((o for o in book(game) if o["active"]), None)


def summary(game, entries=None):
    entries = book(game) if entries is None else entries
    primary = next((o for o in entries if o["governing"]), None)
    if primary is None:
        return None
    text = f"ORDERS ({primary['authority_name']}): {primary['text']}"
    chosen = next((o for o in entries if o["active"]), None)
    if chosen is not None and chosen["key"] != primary["key"]:
        text += f" Local action: {chosen['text']}"
    return text


def panel_text(game, entries=None):
    """The same order for the side panel, which is narrow and already headed 'Orders': the words only."""
    entries = book(game) if entries is None else entries
    primary = next((o for o in entries if o["governing"]), None)
    if primary is None:
        return None
    text = primary["text"]
    chosen = next((o for o in entries if o["active"]), None)
    if chosen is not None and chosen["key"] != primary["key"]:
        text += f" Local action: {chosen['text']}"
    return text


def announcement(game, entries=None):
    """(what's said when the governing order changes, the part of it whose change makes it a new order).

    A section's order is announced in its leader's voice, and only when the task itself changes: his
    manoeuvres on the way to it show in the panel without the whole order being read out again.
    """
    entries = book(game) if entries is None else entries
    primary = next((o for o in entries if o["governing"]), None)
    if primary is None:
        return None, None
    chosen = next((o for o in entries if o["active"]), None)
    local = f" Local action: {chosen['text']}" if chosen is not None and chosen["key"] != primary["key"] else ""
    task = (primary["key"], primary.get("gist") or primary["text"], local)
    if primary["key"].startswith("duty:") and not local:
        return False, task             # (the man shouted it at you himself a moment ago: duty.give)
    said = primary.get("say") or f"ORDERS ({primary['authority_name']}): {primary['text']}"
    return said + local, task


# the first word of a destination's label that is already an instruction ("Take the church"): Enter says
# it as it stands; anything else is a place, and Enter says "move to" it
_VERBS = ("take", "hold", "report", "return", "search", "collect", "stay", "fall", "draw", "round", "wait",
          "covering", "support", "outpost", "move", "go", "dig", "close", "rally", "relieved", "assault")


def instruction(label) -> str:
    """What Enter will do about a destination, from its label (names keep their capitals)."""
    label = (label or "").strip().rstrip(".")
    if not label:
        return "move toward your objective"
    low = label[:1].lower() + label[1:]
    if low.split(" ")[0].lower() in _VERBS:
        return low
    if low.startswith("the "):
        return "move to " + low
    return "move to the " + low


def navigation(game):
    o = active(game)
    if o is None or o["point"] is None:
        return None
    pt = o["point"]
    label = pt[2] if len(pt) > 2 else (o.get("gist") or o["text"]).split("!")[0].split(".")[0]
    return int(pt[0]), int(pt[1]), label


def execution_signature(game):
    """The instruction a walk started under; moving men and clocks are not new orders."""
    o = active(game)
    if o is None:
        return None
    key = o["key"]
    detail = o["text"]
    if key in ("squad", "command"):
        # (the task and where it sends you: the sergeant's change of manoeuvre moves the point, and that
        # stops a walk; a reworded plan doesn't)
        point = o["point"]
        detail = (o.get("gist"), point[2] if point is not None and len(point) > 2 else None)
    elif key == "base":
        bo = game.base_order
        detail = (bo.get("kind"), bo.get("stage"), bo.get("sector"))
    elif key == "mission":
        point = o["point"]
        detail = ((game.__dict__.get("mission") or {}).get("stage"),
                  point[2] if point is not None and len(point) > 2 else None)
    elif key == "service":
        dest = game.player.ai.get("service_order", {}).get("destination") or {}
        detail = (detail, dest.get("sector"), dest.get('world', dest.get("point")))
    elif key.startswith('contact:'):
        dest = game.player.ai.get('contact_orders', {}).get(key.split(':')[1], {}).get('destination') or {}
        detail = (detail, dest.get('sector'), dest.get('person') or dest.get('world', dest.get('point')))
    return key, o["issued"], detail


def exit_point(game, edge):
    """Keep a sector's chosen exit fixed while approaching it, including in a vehicle."""
    import random
    p, m = game.player, game.map
    landscape = game.__dict__.get('landscape')
    if landscape is not None and landscape.frame is m:
        key = (game.sector.x, game.sector.y, edge)
        exits = landscape.__dict__.setdefault('exits', {})
        if key in exits:
            x, y = exits[key]
            lx, ly = x-landscape.origin[0], y-landscape.origin[1]
            if m.in_bounds(lx, ly) and m.walk[lx, ly]:
                return lx, ly
        result = landscape.exit_point(game, edge)
        exits[key] = landscape.world_pos(*result)
        return result
    key = (game.sector.x, game.sector.y, edge, p.vehicle.vid if p.vehicle is not None else None)
    exits = m.__dict__.setdefault('order_exits', {})
    saved = exits.get(key)
    if saved:
        x, y = saved['point']
        # Occupants, including our own tank, do not invalidate the destination.
        # Only a terrain change which blocks the marked spot warrants a new exit.
        if saved['version'] == m.walk_version or m.in_bounds(x, y) and m.walk[x, y] and m.water[x, y] < 2:
            saved['version'] = m.walk_version
            return x, y
    point = game._edge_exit_point(edge, p.pos, 6, rng=random.Random(p.x * 73856093 ^ p.y * 19349663))
    exits[key] = dict(point=point, version=m.walk_version)
    return point


def authorized_departure(game, edge):
    chosen = active(game)
    if chosen and chosen['key'].startswith('contact:') and not chosen['deferred']:
        from .base import _next_edge
        dest = game.player.ai.get('contact_orders', {}).get(chosen['key'].split(':')[1], {}).get('destination')
        return bool(dest and edge == _next_edge(game, dest['sector']))
    if chosen and chosen["key"] in ("personnel", "intelligence") and not chosen["deferred"]:
        from .recognition import state
        from .base import _next_edge
        dest = (state(game).get("report_order", {}) if chosen["key"] == "personnel" else
                game.player.ai.get("intelligence_order", {})).get("destination")
        return bool(dest and edge == _next_edge(game, dest["sector"]))
    primary = governing(game)
    if primary is None:
        return False
    if primary["key"] == "service":
        ticket = game.player.ai.get("service_order", {})
        dest = ticket.get("destination")
        from .base import _next_edge
        return bool(dest and edge == _next_edge(game, dest["sector"]))
    if primary["key"] == "field":
        return edge == game.field_order.get("edge")
    if primary["key"] == "base":
        from .base import _next_edge, _done
        bo = game.base_order
        target = bo["by"]["sector"] if _done(game, bo) else bo.get("sector")
        return target is not None and edge == _next_edge(game, tuple(target))
    if primary["key"] == "mission":
        ms = game.mission
        if ms.get("stage") in ("return", "exfil", "home", "withdraw", "away", "out") or \
                ms.get("kind") in ("evader", "breakout"):
            if ms.get('rally_destination'):
                from .base import _next_edge
                return edge == _next_edge(game, ms['rally_destination']['sector'])
            return edge == (ms.get("home") or game.home_edge(game.player.side))
        if game.sector is not ms.get("_start_sector", game.sector):
            from .base import _next_edge
            start = ms["_start_sector"]
            return edge == _next_edge(game, (start.x, start.y))
        return ms.get("kind") in ("agent", "raid", "patrol", "sniper", "partisans")
    return False


def deferred(game, key):
    return any(o["key"] == key and o["deferred"] for o in book(game))


def pause_deadline(game, task, blocked):
    """Pause deadlines while higher orders prevent compliance, including the last paused interval."""
    last = task.get("_priority_checked", game.turn)
    if blocked or task.get("_priority_paused"):
        elapsed = max(0, game.turn - last)
        task["deadline"] += elapsed
        if task.get("kind") == "guard" and task.get("start") is not None:
            task["start"] += elapsed  # higher duty does not count as time served on the guard post
    task["_priority_checked"] = game.turn
    task["_priority_paused"] = blocked


def compliance_pause(game, task, blocked=False, *, working=False, point=None, excuse=None):
    """A deadline measures neglect, not time spent obeying or surviving an interruption."""
    p = game.player
    reason = "higher-priority orders" if blocked else None
    safety = None
    if not p.body.conscious or p.downed:
        safety = "incapacitated"
    elif excuse:
        safety = excuse
    elif p.suppression > 8 or game.turn - p.hit_turn < 30:
        safety = "taking cover under fire"
    else:
        cache = game.__dict__.get("_duty_threat")
        if cache is None or cache[0] != game.turn:
            cache = game._duty_threat = (game.turn, bool(game.seen_enemies(within=35)))
        if cache[1]:
            safety = "enemy contact"
    if safety:
        task["resume_after"] = game.turn + 120
    elif game.turn < task.get("resume_after", -1):
        safety = "returning to the task after danger"
    advancing = False
    if point is not None:
        distance = math.hypot(p.x-point[0], p.y-point[1])
        best = distance if blocked or safety else task.get("closest", distance)
        advancing = distance < best - .2
        task["closest"] = min(best, distance)
    reason = reason or safety or ("work in progress" if working else "moving to the task" if advancing else None)
    if reason:
        task["compliance"] = reason
        task["nagged"] = False
    else:
        task.pop("compliance", None)
    pause_deadline(game, task, bool(reason))
    if reason:
        # Old saves or a late check can already have an expired deadline. Current compliance
        # must never produce a reprimand merely because the original allowance was impossible.
        task["deadline"] = max(task["deadline"], game.turn + 120)
    return bool(blocked or safety)


def recall(game, authority, who, reason):
    """An explicit battlefield recall, with the authority and circumstances preserved in the book."""
    primary = governing(game)
    if primary and (authority < primary["authority"] or game.turn <= (primary["issued"] or 0)):
        game.msg(f"{who} orders a withdrawal, but your higher mission orders still stand.", "radio")
        return False
    edge = game.home_edge(game.player.side)
    game.field_order = dict(authority=authority, who=who, reason=reason, issued=game.turn, edge=edge,
                            sector=(game.sector.x, game.sector.y), text=f"Withdraw toward friendly lines. {reason}")
    ms = game.__dict__.get("mission")
    if ms and primary and primary["key"] == "mission":
        ms["stage"] = "cancelled"
        ms["cancelled_by"] = who
        ms["cancel_reason"] = reason
    game.order_focus = None
    game.update_orders(force=True)
    return True


def _route(game, who) -> str:
    p = game.player
    d = max(abs(who.x - p.x), abs(who.y - p.y))
    if d <= game.command.voice_range(game):
        return "shouted" if d > 4 else "told you"
    return "by runner" if not p.has_tool("radio") and not p.has_tool("handradio") else "on the radio"


def lines(game, n=3) -> list:
    """The first few, short, for the panel: (text, urgent)."""
    out = []
    for o in book(game)[:n]:
        who = o["who"].split(",")[0]
        due = _left(game, o["due"]) if o["due"] is not None else ""
        t = o["text"] or ""
        out.append((f"{who}: {t}" + (f" ({due})" if due else ""), o["urgent"]))
    return out


def focus(game, key):
    """Select an executable order, without silently overriding higher authority."""
    o = next((o for o in book(game) if o["key"] == key), None)
    if o is None or o["deferred"]:
        return False
    duty = getattr(game, "duty", None)
    if key.startswith("duty:") and duty is not None:
        duty.focus = int(key.split(":")[1])
    game.__dict__["order_focus"] = key
    return True


# ============================================================================ the consequences, carried out
def punish(game, level, who):
    """A failure's consequence (duty._escalate calls this at each level): what the army did, done."""
    from . import base as BASE
    p = game.player
    nat = p.nation
    st = BASE._state(game)
    words = sanction(nat, level)
    if level == 0:
        if nat == "japan":
            p.morale = max(0, p.morale - 8)
        st["fatigues"] = st.get("fatigues", 0) + 2                   # served at the next base
    elif level == 1:
        st["fine_days"] = st.get("fine_days", 0) + 7
        st["leave"] = max(st.get("leave", -10 ** 9), game.turn + 7 * 86400)    # no pass for a fortnight
        st["fatigues"] = st.get("fatigues", 0) + 4
        game.command.merit -= 3
        rec = game.command.__dict__.setdefault("record", [])
        rec.append(f"{game.datetime_str()}: on report ({who}) - {words}.")
    return words


def reward_record(game, text):
    """A commendation in your record (the service record shows it)."""
    rec = game.command.__dict__.setdefault("record", [])
    rec.append(f"{game.datetime_str()}: {text}")
