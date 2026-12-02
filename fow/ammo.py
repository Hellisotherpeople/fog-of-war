"""Magazines, clips, belts and loose rounds: reloading, counting, refilling."""
from __future__ import annotations

from .data.items import ITEMS, ammo_id


def feed(gun) -> str:
    t = gun.t
    if t.get("magtype"):
        return "mag"
    if t.get("stripper"):
        return "stripper"
    return t.feed


def compatible(item, gun) -> bool:
    t = item.t
    gt = gun.t
    if t.kind in ("mag", "clip"):
        return gun.tid in t.compat or (t.kind == "mag" and gt.get("magtype") == item.tid) or \
            (t.kind == "clip" and gt.get("stripper") == item.tid)
    if t.kind == "ammo":
        return t.cal == gt.cal
    return False


def sources(actor, gun):
    """All carried items that can feed this gun, quickest to reach first."""
    if gun is None or gun.t.kind != "gun" or not gun.t.cal:
        return []
    out = []
    for g, loc in actor.invent.grids():
        for it in g.items:
            if it.functional and compatible(it, gun):
                out.append((loc, it))
    order = {"rig": 0, "pockets": 1, "pack": 2}
    out.sort(key=lambda e: (order.get(e[0], 3), -(e[1].loaded if e[1].t.kind == "mag" else 0)))
    return [it for _, it in out]


def best_source(actor, gun):
    f = feed(gun) if gun is not None else None
    for it in sources(actor, gun):
        t = it.t
        if f == "mag" and t.kind == "mag" and it.loaded > 0:
            return it
        if f == "stripper" and t.kind in ("clip", "ammo"):
            return it
        if f in ("tube", "single", "clip", "tank") and t.kind == "ammo":
            return it
        if f == "mag" and t.kind == "ammo" and gun.t.kind == "gun" and gun.t.cat in ("at_launcher", "mortar", "flamer"):
            return it
    if f == "mag" and gun is not None and gun.mag_item is not None and gun.mag_item.functional and \
            gun.loaded < gun.mag_item.t.mag:
        for it in sources(actor, gun):
            if it.t.kind == "ammo" and it.count > 0:
                return it
    return None


def spare_rounds(actor, gun) -> int:
    if gun is None or gun.t.kind != "gun" or not gun.t.cal:
        return 0
    gt = gun.t
    gtid = gun.tid
    gcal = gt.cal
    gmag = gt.get("magtype")
    gstrip = gt.get("stripper")
    n = 0
    inv = actor.invent
    sl = inv.slots
    for g in inv.pockets:
        for it in g.items:
            t = it.t
            k = t.kind
            if k == "mag":
                if it.loaded > 0 and it.functional and (gtid in t.compat or gmag == it.tid):
                    n += it.loaded
            elif k == "clip":
                if it.count > 0 and it.functional and (gtid in t.compat or gstrip == it.tid):
                    n += it.count * t.mag
            elif k == "ammo":
                if t.cal == gcal and it.count > 0 and it.functional:
                    n += it.count
    for key in ("rig", "body", "pack"):
        c = sl[key]
        if c is not None and c.data:
            gs = c.data.get("grids")
            if gs:
                for g in gs:
                    for it in g.items:
                        t = it.t
                        k = t.kind
                        if k == "mag":
                            if it.loaded > 0 and it.functional and (gtid in t.compat or gmag == it.tid):
                                n += it.loaded
                        elif k == "clip":
                            if it.count > 0 and it.functional and (gtid in t.compat or gstrip == it.tid):
                                n += it.count * t.mag
                        elif k == "ammo":
                            if t.cal == gcal and it.count > 0 and it.functional:
                                n += it.count
    return n


def spare_description(actor, gun) -> str:
    """How you'd describe your spare ammunition after a glance at your pouches."""
    if gun is None or gun.t.kind != "gun" or not gun.t.cal or gun.t.cat in ("at_disposable",):
        return ""
    f = feed(gun)
    srcs = sources(actor, gun)
    mags = [s for s in srcs if s.t.kind == "mag" and s.loaded > 0]
    clips = sum(s.count for s in srcs if s.t.kind == "clip")
    loose = sum(s.count for s in srcs if s.t.kind == "ammo")
    parts = []
    if f == "mag":
        full = sum(1 for m in mags if m.loaded >= m.t.mag)
        part = len(mags) - full
        if gun.t.feed == "clip":
            word = "clip"
        elif gun.t.feed == "belt":
            word = "belt"
        else:
            word = "mag"
        if full:
            parts.append(f"{full} {word}{'s' if full != 1 else ''}")
        if part:
            parts.append(f"{part} part-used")
    if clips:
        parts.append(f"{clips} stripper clip{'s' if clips != 1 else ''}")
    if loose:
        parts.append("a handful of loose rounds" if loose < 15 else f"~{int(round(loose / 10.0) * 10)} loose rounds")
    return ", ".join(parts) if parts else "no spare ammunition"


def reload(game, actor, gun=None, speed=False) -> int | None:
    """Reload the gun.  Returns moves spent, or None if impossible."""
    gun = gun or actor.weapon
    if gun is None or not gun.functional or gun.t.kind != "gun":
        return None
    t = gun.t
    if t.cat == "at_disposable":
        return None
    if t.cat == "flamer":
        c = _reload_loose(game, actor, gun)
        return max(c, 220) if c is not None else None
    f = feed(gun)
    inv = actor.invent
    if f == "mag":
        new = None
        if t.cat == "at_launcher" or t.cat == "mortar":
            return _reload_loose(game, actor, gun)
        for it in sources(actor, gun):
            if it.t.kind == "mag" and it.loaded > 0 and (gun.mag_item is None or not gun.mag_item.functional or it.loaded > gun.loaded):
                new = it
                break
        if new is None:
            # No loaded spare magazine: if the seated magazine is empty or partial and we have loose rounds, top it up.
            m = gun.mag_item
            if m is not None and m.functional and gun.loaded < m.t.mag and loose_rounds(actor, t.cal) > 0:
                m.loaded = gun.loaded
                n_fill = fill_magazine(actor, m)
                if n_fill > 0:
                    gun.loaded = m.loaded
                    gun.known_rounds = True
                    game.emit_sound(actor.x, actor.y, 15, "reload", "rounds thumbing into a magazine", actor.side, actor)
                    return min(900, t.reload_cost + n_fill * 45)
            return None
        loc = actor.loc(new)
        grid, gpos, rot = new.grid, new.gpos, new.rot
        cost = t.reload_cost + actor.access_cost(new) // 2
        inv.remove(new)
        old = gun.mag_item
        if old is not None:
            old.loaded = gun.loaded
            old.known_rounds = gun.known_rounds
            if t.feed == "clip" and old.loaded == 0:
                old = None             # the empty en-bloc clip was ejected
            elif speed or grid is None or not grid.fits(old, gpos[0], gpos[1], rot):
                if speed:
                    game.map.add_item(actor.x, actor.y, old)
                    old = None
                elif inv.add(old) is None:
                    game.map.add_item(actor.x, actor.y, old)
                else:
                    cost += 40
            else:
                grid.place(old, gpos[0], gpos[1], rot)
                cost += 60
        gun.mag_item = new
        gun.loaded = new.loaded
        gun.known_rounds = new.known_rounds
        if speed:
            cost = int(cost * 0.7)
        game.emit_sound(actor.x, actor.y, 18, "reload", "the clatter of a reload", actor.side, actor)
        return cost
    if f == "stripper":
        need = t.mag - gun.loaded
        if need <= 0:
            return None
        cost = 0
        for it in sources(actor, gun):
            if need <= 0:
                break
            if it.t.kind == "clip":
                while it.count > 0 and need > 0:
                    n = it.t.mag
                    use = min(n, need)
                    mix_rounds(gun, it, use)
                    gun.loaded += use
                    need -= use
                    if use < n:
                        # The unused cartridges retain the clip's condition. Keep
                        # them on the ground if the pockets cannot hold them all.
                        leftover = _loose(gun, n - use, quality=it.condition)
                        if actor.add_item(leftover) is None:
                            game.map.add_item(actor.x, actor.y, leftover)
                    it.count -= 1
                    cost += 70
                if it.count <= 0:
                    inv.remove(it)
        if need > 0:
            c = _reload_loose(game, actor, gun)
            cost += c or 0
        if cost == 0:
            return None
        gun.known_rounds = True
        game.emit_sound(actor.x, actor.y, 16, "reload", "the clatter of a reload", actor.side, actor)
        return cost + actor.access_cost(gun) // 4
    return _reload_loose(game, actor, gun)


def _loose(gun, n, quality=None):
    from .entities import Item
    rounds = Item(ammo_id(gun.t.cal), n)
    if quality is None:
        quality = (gun.data or {}).get("rounds_condition", 1.)
    if quality < 1:
        rounds.condition = quality
    return rounds


def _reload_loose(game, actor, gun) -> int | None:
    t = gun.t
    need = t.mag - gun.loaded
    if need <= 0:
        return None
    cost = 0
    for it in sources(actor, gun):
        if need <= 0:
            break
        if it.t.kind != "ammo":
            continue
        take = min(need, it.count)
        mix_rounds(gun, it, take)
        it.count -= take
        need -= take
        gun.loaded += take
        cost += take * (45 if t.mag > 1 else t.reload_cost)
        if it.count <= 0:
            actor.invent.remove(it)
    if cost == 0:
        return None
    gun.known_rounds = True
    game.emit_sound(actor.x, actor.y, 15, "reload", "rounds being loaded", actor.side, actor)
    return min(cost, 900)


def unload(actor, gun):
    """Pull the magazine (or the loose rounds) out of a gun into your kit."""
    if gun.mag_item is not None:
        m = gun.mag_item
        m.loaded = gun.loaded
        m.known_rounds = gun.known_rounds
        gun.mag_item = None
        gun.loaded = 0
        if actor.add_item(m) is None:
            return m          # caller drops it
        return None
    if gun.loaded > 0 and gun.t.cal:
        rounds = _loose(gun, gun.loaded)
        gun.loaded = 0
        if actor.add_item(rounds) is None:
            return rounds
    return None


def fill_magazine(actor, mag, max_rounds=None) -> int:
    """Thumb loose rounds into a magazine.  Returns rounds loaded (time: ~0.5s each)."""
    t = mag.t
    if not mag.functional:
        return 0
    need = t.mag - mag.loaded
    if max_rounds is not None:
        need = min(need, max_rounds)
    loaded = 0
    for g, _ in actor.invent.grids():
        for it in list(g.items):
            if need <= 0:
                break
            if it.functional and it.t.kind == "ammo" and it.t.cal == t.cal:
                take = min(need, it.count)
                mix_rounds(mag, it, take, existing=mag.loaded + loaded)
                it.count -= take
                need -= take
                loaded += take
                if it.count <= 0:
                    g.remove(it)
    mag.loaded += loaded
    if loaded:
        mag.known_rounds = True
    return loaded


def mix_rounds(holder, source, count, existing=None):
    """Keep ammunition quality when rounds change containers."""
    existing = holder.loaded if existing is None else existing
    quality = source.condition if source.t.kind in ("ammo", "clip") else (source.data or {}).get("rounds_condition", 1.)
    old = (holder.data or {}).get("rounds_condition", 1.)
    if quality < 1 or old < 1:
        holder.data = dict(holder.data or {}, rounds_condition=(old * existing + quality * count) / max(1, existing + count))


def loose_rounds(actor, cal) -> int:
    return sum(it.count for g, _loc in actor.invent.grids() for it in g.items
               if it.functional and it.t.kind == "ammo" and it.t.cal == cal)


def needs_refill(actor, gun) -> bool:
    """Out of loaded magazines but carrying loose rounds that fit them."""
    if gun is None or feed(gun) != "mag":
        return False
    mags = [s for s in sources(actor, gun) if s.t.kind == "mag"]
    if any(m.loaded > 0 for m in mags):
        return False
    seated = gun.mag_item if gun.mag_item is not None and gun.mag_item.functional and gun.loaded < gun.mag_item.t.mag else None
    return (bool(mags) or seated is not None) and loose_rounds(actor, gun.t.cal) > 0


def _spare_for(giver, gun):
    """What the giver can part with for someone else's gun: never his own last magazine."""
    own = giver.weapon
    items = [it for it in sources(giver, gun) if (it.loaded > 0 if it.t.kind == "mag" else it.count > 0)]
    if own is not None and own.t.kind == "gun" and own is not gun and any(compatible(it, own) for it in items):
        keep = 2           # same calibre as his own weapon: he keeps a couple
        mine = [it for it in items if compatible(it, own)]
        items = [it for it in items if it not in mine[:keep]]
    return items


def hand_over_possible(giver, gun) -> bool:
    return bool(_spare_for(giver, gun))


def hand_over(game, giver, receiver, gun, max_items=2) -> int:
    """Pass magazines, clips or loose rounds that fit the receiver's gun.  Returns items passed."""
    n = 0
    for it in _spare_for(giver, gun)[:max_items]:
        giver.invent.remove(it)
        if receiver.add_item(it) is None:
            game.map.add_item(receiver.x, receiver.y, it)
        n += 1
    duty = getattr(game, "duty", None)
    if n and duty is not None and giver.is_player and receiver.side == giver.side:
        duty.good_deed(game, "ammo", receiver)
    return n


def give_loads(actor, gun, loads: int, create_pack: bool = True) -> int:
    """`loads` magazines' (or clips', or belts') worth of ammunition for a gun. Returns rounds issued."""
    return give_ammo(actor, gun, int(loads) * max(1, gun.t.mag or 1), create_pack=create_pack)


def give_ammo(actor, gun, rounds: int, create_pack: bool = True) -> int:
    """Issue ammunition for a gun as it would be carried: magazines, clips, or loose. Returns rounds issued."""
    from .entities import Item
    t = gun.t
    f = feed(gun)
    issued = 0
    if f == "mag" and t.cat not in ("at_launcher", "mortar", "flamer"):
        per = t.mag
        n = rounds // per
        for _ in range(n):
            m = Item(t.magtype)
            if actor.add_item(m) is None:
                if create_pack and actor.invent.slots["pack"] is None:
                    from .data.items import PACKS
                    actor.invent.slots["pack"] = Item(PACKS.get(actor.nation, "backpack"))
                    if actor.add_item(m) is not None:
                        issued += per
                        continue
                break
            issued += per
        rest = rounds - n * per
        if rest > 0:
            m = Item(t.magtype, full=False)
            m.loaded = rest
            if actor.add_item(m) is not None:
                issued += rest
        return issued
    if f == "stripper":
        from .inventory import stack_max
        s = ITEMS[t.stripper]
        n = rounds // s.mag
        mx = stack_max(s)
        left = n
        while left > 0:
            k = min(mx, left)
            if actor.add_item(Item(t.stripper, k)) is None:
                break
            issued += k * s.mag
            left -= k
        rest = rounds - n * s.mag
        if rest:
            it = Item(ammo_id(t.cal), rest)
            if actor.add_item(it) is not None:
                issued += rest
        return issued
    if t.cal:
        it = Item(ammo_id(t.cal), rounds)
        before = it.count
        if actor.add_item(it) is not None:
            issued += before
        elif it.count < before:
            issued += before - it.count
    return issued
