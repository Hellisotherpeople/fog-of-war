"""Situation reports and passing intelligence: telling people what they don't know yet.

Information is half the fight.  A scout, sniper, flanker or forward rifleman often spots an enemy
tank, machine gun, moving squad or downed mate that the rest of the section, nearby tanks or HQ
cannot see.  Reporting in (Y -> Give situation report, or E -> Pass on what you've seen) shares
your live and recently remembered sightings directly with listening comrades, officers, tanks and
radiomen — updating the side's contacts, steadying morale, alerting medics, and earning respect,
skill practice and duty credit proportional to the fresh intelligence you bring.
"""
from __future__ import annotations

import math

from .senses import direction_word, player_can_see_actor, vehicle_visible

REPORT_MEMORY = 180      # turns you remember a sighting clearly enough to report accurately
ASK_DURATION = 90        # how long a superior's "Report!" call stays active
REWARD_COOLDOWN = 60     # minimum turns between merit/reputation awards for routine reports


def record_sightings(game) -> None:
    """Remember enemies, vehicles and downed mates the player currently sees (zero game.rng draws)."""
    p = game.player
    m = game.map
    if p is None or m is None or not p.alive or not p.body.conscious:
        return
    if game.__dict__.get("domain", "land") != "land":
        return
    t = game.turn
    log = p.ai.setdefault("recon_log", {})
    # Prune old sightings
    if len(log) > 64 or t % 15 == 0:
        cutoff = t - REPORT_MEMORY
        for k in [k for k, rec in log.items() if rec["turn"] < cutoff]:
            del log[k]
    # Live visible hostile actors
    seen_actors = set()
    for a in game.actors:
        if a.side != p.side and not a.ai.get("civilian") and a.alive and a.state == "ok" and a.vehicle is None:
            if player_can_see_actor(game, a):
                seen_actors.add(a.id)
                wcat = a.weapon.t.cat if (a.weapon is not None and a.weapon.t.kind == "gun") else ""
                log[("a", a.id)] = dict(kind="actor", id=a.id, x=a.x, y=a.y, z=a.z,
                                        role=a.role, role_name=a.role_name, nation=a.nation,
                                        wcat=wcat, turn=t)
        elif a is not p and a.side == p.side and a.alive and a.vehicle is None and (a.downed or a.body.bleed_rate() > 0.35):
            if player_can_see_actor(game, a):
                log[("w", a.id)] = dict(kind="wounded", id=a.id, x=a.x, y=a.y, z=a.z,
                                        name=f"{a.rank_short} {a.last_name}", turn=t)
    # Live visible hostile vehicles
    seen_vehs = set()
    for v in game.vehicles:
        if v.side != p.side and not v.dead and vehicle_visible(game, v):
            seen_vehs.add(v.id)
            log[("v", v.id)] = dict(kind="vehicle", id=v.id, x=v.x, y=v.y, z=0,
                                    vtype=v.vt.vtype, vname=v.vt.name, nation=v.nation, turn=t)
    # Honest fog-of-war ghost clearing: if you currently see the remembered tile and nobody hostile is there
    # (or you see the corpse/wreck right there), clear the map ghost while keeping the sighting for sitreps.
    pz = 0 if p.vehicle is not None else getattr(p, "z", 0)
    for k, rec in log.items():
        if rec.get("ghost_cleared") or rec["turn"] >= t:
            continue
        kind = rec.get("kind")
        if kind not in ("actor", "vehicle"):
            continue
        gx, gy, gz = int(rec["x"]), int(rec["y"]), int(rec.get("z", 0))
        if not m.in_bounds(gx, gy) or not m.visible[gx, gy]:
            continue
        if kind == "actor" and gz == pz:
            cur = game.actor_at(gx, gy, gz)
            if cur is None or cur.side == p.side or not cur.alive or cur.state != "ok":
                rec["ghost_cleared"] = True
        elif kind == "vehicle" and pz >= 0:
            cur_v = game.vehicle_at.get((gx, gy))
            if cur_v is None or cur_v.side == p.side or cur_v.dead:
                rec["ghost_cleared"] = True


def active_request(game) -> dict | None:
    """An active 'Report!' / 'Sitrep!' request from a nearby leader, or None."""
    req = game.__dict__.get("report_asked")
    if not isinstance(req, dict):
        return None
    if game.turn > req.get("until", -1):
        game.__dict__.pop("report_asked", None)
        return None
    who = next((a for a in game.actors if a.id == req.get("by") and a.alive and a.body.conscious), None)
    if who is None:
        game.__dict__.pop("report_asked", None)
        return None
    return req


def maybe_ask_report(game) -> None:
    """Nearby officers/NCOs occasionally ask you for a sitrep when you're forward or have fresh eyes."""
    p = game.player
    if p is None or not p.alive or not p.body.conscious or game.map is None:
        return
    if game.__dict__.get("domain", "land") != "land" or game.__dict__.get("drill") is not None:
        return
    if game.turn < 30 or game.turn % 25 != 0:
        return
    if active_request(game) is not None:
        return
    last_ask = game.__dict__.get("_report_last_ask", -999)
    last_rep = p.ai.get("last_report_turn", -999)
    if game.turn - last_ask < 140 or game.turn - last_rep < 80:
        return
    # Look for a nearby superior (officer, NCO, squad leader) within voice/radio reach
    asker = None
    best_d = 999.0
    for a in game.actors:
        if a is p or not a.active or a.side != p.side or a.ai.get("civilian") or a.downed:
            continue
        is_leader = (a.rank > p.rank) or (p.squad is not None and p.squad.leader is a) or a.role in ("officer", "nco", "squad_leader")
        if not is_leader:
            continue
        if (a.z < 0) != (p.z < 0):
            continue
        d = math.hypot(a.x - p.x, a.y - p.y)
        if d <= 14.0 and d < best_d:
            best_d = d
            asker = a
    if asker is None:
        return
    info = gather_news(game)
    has_news = bool(info["new_vehicles"] or info["new_enemies"] or info["new_wounded"])
    recent_fight = (p.fired_turn >= game.turn - 45) or (p.ai.get("fired_on") is not None and game.turn - p.ai["fired_on"][2] <= 45)
    if not has_news and not recent_fight:
        return
    # Deterministic trigger without disturbing game.rng
    if (game.turn // 25 + asker.id + p.id) % (2 if has_news else 4) != 0:
        return
    lines = (
        "What have you got up there? Report!",
        "Sitrep! What's moving in front of you?",
        "Sound off — what do you see out there?",
        "Give me a report! Any movement ahead?",
    )
    line = lines[(game.turn + asker.id) % len(lines)]
    asker.say(line, game.turn, 4)
    game.msg(f"{asker.rank_short} {asker.last_name}: '{line}'  (Y: give situation report)", "radio")
    game.__dict__["report_asked"] = dict(by=asker.id, name=f"{asker.rank_short} {asker.last_name}",
                                         turn=game.turn, until=game.turn + ASK_DURATION)
    game.__dict__["_report_last_ask"] = game.turn


def listeners(game, target_person=None) -> tuple[list, bool]:
    """(friendly listeners who will hear your report, via_radio)."""
    p = game.player
    if p is None or not p.alive:
        return [], False
    has_radio = p.has_tool("radio") is not None or (
        p.vehicle is not None and getattr(p.vehicle, "parts", {}).get("radio", 0) > 0
    )
    heard = []
    seen_ids = set()
    if target_person is not None and target_person.alive and target_person.side == p.side:
        heard.append(target_person)
        seen_ids.add(target_person.id)
    for a in game.actors:
        if a is p or a.id in seen_ids or not a.alive or not a.body.conscious or a.side != p.side or a.ai.get("civilian"):
            continue
        if (a.z < 0) != (p.z < 0) and abs(a.z - p.z) > 1:
            continue
        d = math.hypot(a.x - p.x, a.y - p.y)
        if d <= 16.0:
            heard.append(a)
            seen_ids.add(a.id)
            if d <= 6.0 and (a.role == "radioman" or a.has_tool("radio") is not None):
                has_radio = True
    return heard, has_radio


def gather_news(game) -> dict:
    """Compare what the player knows against what the side Brain & listeners already know."""
    p = game.player
    t = game.turn
    record_sightings(game)
    log = p.ai.get("recon_log") or {}
    reported = p.ai.get("reported_ids") or {}
    brain = game.brains.get(p.side) if getattr(game, "brains", None) else None
    contacts = brain.contacts if brain is not None else {}

    def _is_fresh_for_brain(x, y, key_id, eid):
        # Already reported this exact entity recently from roughly the same spot?
        prev = reported.get(key_id)
        if prev is not None and t - prev[2] < 45 and math.hypot(x - prev[0], y - prev[1]) <= 5:
            return False
        # Does the side Brain already have a recent accurate contact for this entity (or right here)?
        c_own = contacts.get(eid)
        if c_own is not None and not getattr(c_own, "sound", False) and t - c_own.turn <= 18 and math.hypot(c_own.x - x, c_own.y - y) <= 4:
            return False
        for c in contacts.values():
            if not getattr(c, "sound", False) and t - c.turn <= 18 and math.hypot(c.x - x, c.y - y) <= 3:
                return False
        return True

    all_enemies = []
    new_enemies = []
    all_vehicles = []
    new_vehicles = []
    new_wounded = []

    live_actors = {a.id: a for a in game.actors if a.alive}
    live_vehs = {v.id: v for v in game.vehicles if not v.dead}

    for k, rec in log.items():
        if t - rec["turn"] > REPORT_MEMORY:
            continue
        if rec["kind"] == "actor":
            a = live_actors.get(rec["id"])
            if a is None or a.state != "ok":
                continue
            all_enemies.append(rec)
            if _is_fresh_for_brain(rec["x"], rec["y"], k, rec["id"]):
                new_enemies.append(rec)
        elif rec["kind"] == "vehicle":
            v = live_vehs.get(rec["id"])
            if v is None:
                continue
            all_vehicles.append(rec)
            if _is_fresh_for_brain(rec["x"], rec["y"], k, rec["id"]):
                new_vehicles.append(rec)
        elif rec["kind"] == "wounded":
            a = live_actors.get(rec["id"])
            if a is None or (not a.downed and a.body.bleed_rate() <= 0.25):
                continue
            prev = reported.get(k)
            if prev is None or t - prev[2] >= 60:
                new_wounded.append(rec)

    return dict(
        all_enemies=all_enemies,
        new_enemies=new_enemies,
        all_vehicles=all_vehicles,
        new_vehicles=new_vehicles,
        new_wounded=new_wounded,
    )


def _format_report_speech(game, info: dict) -> str:
    """Compose a natural, accurate soldier's report from what you actually know."""
    p = game.player
    px, py = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
    parts = []
    vehs = info["new_vehicles"] or info["all_vehicles"]
    enms = info["new_enemies"] or info["all_enemies"]

    if vehs:
        v0 = min(vehs, key=lambda r: (r["x"] - px) ** 2 + (r["y"] - py) ** 2)
        d = int(round(math.hypot(v0["x"] - px, v0["y"] - py) * 2.2 / 10.0) * 10) or 20
        dw = direction_word(v0["x"] - px, v0["y"] - py)
        if len(vehs) == 1:
            parts.append(f"Enemy {v0['vname']}, about {d} yards {dw}!")
        else:
            parts.append(f"{len(vehs)} enemy vehicles — nearest a {v0['vname']}, {d} yards {dw}!")
    if enms:
        e0 = min(enms, key=lambda r: (r["x"] - px) ** 2 + (r["y"] - py) ** 2)
        d = int(round(math.hypot(e0["x"] - px, e0["y"] - py) * 2.2 / 10.0) * 10) or 20
        dw = direction_word(e0["x"] - px, e0["y"] - py)
        heavies = [r for r in enms if r.get("wcat") in ("hmg", "lmg", "sniper", "at_launcher")]
        if heavies:
            parts.append(f"{len(enms)} enemy infantry with heavy weapons, {d} yards {dw}!")
        elif len(enms) == 1:
            parts.append(f"Enemy soldier spotted, {d} yards {dw}.")
        else:
            parts.append(f"About {len(enms)} enemy infantry, {d} yards {dw}!")
    if info["new_wounded"]:
        w0 = info["new_wounded"][0]
        dw = direction_word(w0["x"] - px, w0["y"] - py)
        parts.append(f"{w0['name']} is hit to the {dw} — needs a medic!")
    if not parts:
        fo = p.ai.get("fired_on")
        if fo and game.turn - fo[2] <= 25:
            dw = direction_word(fo[0] - px, fo[1] - py)
            parts.append(f"Taking fire from the {dw}, haven't got eyes on them yet!")
        else:
            parts.append("All clear on my front — nothing moving.")

    # Personal status tail
    status = []
    if p.body.bleed_rate() > 0.2:
        status.append("I'm hit")
    if p.weapon is not None and p.weapon.t.kind == "gun":
        from .ammo import spare_rounds
        if p.weapon.loaded + spare_rounds(p, p.weapon) <= max(4, p.weapon.t.mag // 2):
            status.append("running low on rounds")
    if p.suppression > 55:
        status.append("pinned down")
    if status:
        parts.append(", ".join(status).capitalize() + ".")
    return " ".join(parts)


def give_report(game, target_person=None) -> tuple[bool, int]:
    """Deliver a situation report to nearby comrades/officers (and via radio if available).
    Returns (did_report, action_cost)."""
    p = game.player
    t = game.turn
    heard, via_radio = listeners(game, target_person)
    req = active_request(game)
    if not heard and not via_radio:
        game.msg("Nobody friendly is within earshot, and you have no radio to report on.", "info")
        return False, 0

    info = gather_news(game)
    speech = _format_report_speech(game, info)
    p.say(speech, t, 5)
    how = "over the radio" if (via_radio and not heard) else ("and over the net" if via_radio else "")
    game.msg(f"You report{' ' + how if how else ''}: '{speech}'", "radio" if via_radio else "shout")
    if heard:
        game.emit_sound(p.x, p.y, 48, "shout", speech, p.side, p)

    # 1. Push fresh & live intelligence straight into the side's Brain and friendly units
    brain = game.brains.get(p.side) if getattr(game, "brains", None) else None
    reported = p.ai.setdefault("reported_ids", {})
    pushed_vehs = len(info["new_vehicles"])
    pushed_enms = len(info["new_enemies"])
    pushed_wounded = len(info["new_wounded"])

    if brain is not None:
        from .brain import Contact, contact_kind
        live_a = {a.id: a for a in game.actors if a.alive}
        live_v = {v.id: v for v in game.vehicles if not v.dead}
        for rec in info["all_vehicles"] + info["all_enemies"]:
            pt = (rec["x"], rec["y"])
            if game.map.in_bounds(*pt):
                obj = live_v.get(rec["id"]) if rec["kind"] == "vehicle" else live_a.get(rec["id"])
                if obj is not None:
                    brain.contacts[obj.id] = Contact(obj.id, rec["x"], rec["y"], t, contact_kind(obj), obj)
                if rec["kind"] == "vehicle":
                    reported[("v", rec["id"])] = (rec["x"], rec["y"], t)
                else:
                    reported[("a", rec["id"])] = (rec["x"], rec["y"], t)
        if pushed_vehs or pushed_enms:
            brain.urgent = True

    # Alert listening squads (or all squads on the net if via_radio) so AI immediately orients!
    focus_pt = None
    if info["new_vehicles"]:
        focus_pt = (info["new_vehicles"][0]["x"], info["new_vehicles"][0]["y"])
    elif info["new_enemies"]:
        focus_pt = (info["new_enemies"][0]["x"], info["new_enemies"][0]["y"])

    alerted_squads = set()
    for a in heard:
        if a.squad is not None:
            alerted_squads.add(a.squad)
    if via_radio and (pushed_vehs or pushed_enms):
        for sq in game.squads:
            if sq.side == p.side and not sq.gone and (sq.members or sq.vehicles):
                alerted_squads.add(sq)

    for sq in alerted_squads:
        sq.rep["intel_turn"] = t
        if focus_pt is not None:
            for m in sq.members:
                if m is not p and m.active and m.ai.get("fired_on") is None:
                    m.ai["fired_on"] = (focus_pt[0], focus_pt[1], t)
            for v in sq.vehicles:
                if not v.dead and not v.abandoned and v.ai.get("hit_turn", -999) < t - 20:
                    v.ai["spotted_threat"] = (focus_pt[0], focus_pt[1], t)

    # Alert nearby friendly medics about reported wounded
    if pushed_wounded:
        for rec in info["new_wounded"]:
            reported[("w", rec["id"])] = (rec["x"], rec["y"], t)
        w0 = info["new_wounded"][0]
        for a in game.actors:
            if a.side == p.side and a.active and a.role in ("medic", "surgeon") and not a.downed:
                if math.hypot(a.x - w0["x"], a.y - w0["y"]) <= 45:
                    a.ai["medic_alert"] = (w0["x"], w0["y"], t)

    # 2. Tangible tactical, social & career benefits proportional to NEW intel / answering a call
    answered_call = req is not None
    if answered_call:
        game.__dict__.pop("report_asked", None)

    intel_value = pushed_vehs * 3 + pushed_enms + pushed_wounded
    can_reward = (t - p.ai.get("last_report_reward", -999)) >= REWARD_COOLDOWN or intel_value >= 3 or answered_call
    benefits = []

    if intel_value > 0 or answered_call:
        # Morale & suppression steady for listeners
        morale_gain = min(8.0, 3.0 + intel_value * 1.2 + (2.0 if answered_call else 0.0))
        sup_drop = min(16.0, 6.0 + intel_value * 2.0)
        for a in heard:
            a.morale = min(100.0, a.morale + morale_gain)
            a.suppression = max(0.0, a.suppression - sup_drop)
        if heard:
            benefits.append(f"steadied {len(heard)} comrade{'s' if len(heard) != 1 else ''}")

        # Opinion boost from listening comrades / leaders
        from . import people
        op_gain = min(6.0, 2.0 + intel_value * 0.9 + (2.0 if answered_call else 0.0))
        for a in heard[:6]:
            people.like(game, a, op_gain)

        if can_reward:
            p.ai["last_report_reward"] = t
            from . import skills
            skills.use(game, p, "radio" if via_radio else "leadership", 0.35 + min(0.65, intel_value * 0.15))
            if intel_value > 0:
                skills.use(game, p, "observation", 0.25 + min(0.5, intel_value * 0.12))
            if intel_value >= 2 or answered_call:
                rep_add = 2 if (pushed_vehs >= 1 or intel_value >= 4) else 1
                if getattr(game, "duty", None) is not None:
                    game.duty.rep = min(100, game.duty.rep + rep_add)
                if getattr(game, "command", None) is not None:
                    game.command.merit = getattr(game.command, "merit", 0) + rep_add
                benefits.append(f"+{rep_add} recognition")

    # 3. Acknowledgement from the senior listener
    ack_who = target_person if (target_person in heard) else (
        max(heard, key=lambda a: (a.rank, a.role in ("officer", "nco", "squad_leader"))) if heard else None
    )
    if ack_who is not None:
        if pushed_vehs:
            reply = "Good eyes — passing that armour up the line now!"
        elif pushed_enms >= 2:
            reply = "Copy that! Everyone, shift on their bearing!"
        elif pushed_enms == 1 or pushed_wounded:
            reply = "Noted — good report, keep watching your front."
        elif answered_call:
            reply = "Good. Keep me posted if anything moves."
        else:
            reply = "Heard you — already have that marked."
        ack_who.say(reply, t, 3)
        game.msg(f"{ack_who.rank_short} {ack_who.last_name}: '{reply}'", "good" if (intel_value or answered_call) else "info")
    elif via_radio:
        if pushed_vehs or pushed_enms:
            game.msg("Radio: 'Roger, good contact report — plotting it for the company now.'", "good")
        else:
            game.msg("Radio: 'Roger, sitrep logged. Stand by.'", "radio")

    if intel_value > 0:
        bits = []
        if pushed_vehs:
            bits.append(f"{pushed_vehs} enemy vehicle{'s' if pushed_vehs != 1 else ''}")
        if pushed_enms:
            bits.append(f"{pushed_enms} enemy soldier{'s' if pushed_enms != 1 else ''}")
        if pushed_wounded:
            bits.append(f"{pushed_wounded} casualty location{'s' if pushed_wounded != 1 else ''}")
        net_s = "the company net" if via_radio else f"{len(alerted_squads) or 1} nearby section{'s' if len(alerted_squads) != 1 else ''}"
        tail = (f" ({', '.join(benefits)})" if benefits else "")
        game.msg(f"Intel passed to {net_s}: {', '.join(bits)}.{tail}", "good")
    elif benefits:
        game.msg(f"Report acknowledged ({', '.join(benefits)}).", "good")

    p.ai["last_report_turn"] = t
    return True, 60
