"""Wall-aware tactical previews: blast/smoke/flame/artillery footprints, AT backblast cones,
overwatch sectors, directional cover shields, and enemy sightline checks.

Pure read-only queries — never touches game.rng or mutates simulation state.
"""
from __future__ import annotations

import math

import tcod

from . import actions as A
from . import combat as CB
from . import floors as FL
from . import tiles as T
from .senses import los_clear, player_can_see_actor, vehicle_visible


def throw_landing(game, a, item, tx: int, ty: int):
    """Expected deterministic landing tile for a throw from `a` toward `(tx, ty)`.
    Returns (lx, ly, lz, clamped, stopped_by_wall)."""
    m = game.map
    pk = getattr(a, "peek", None)
    ox, oy = (a.x + pk[0], a.y + pk[1]) if pk else (a.x, a.y)
    rng = A.throw_range(a, item)
    d = math.hypot(tx - ox, ty - oy)
    clamped = False
    etx, ety = tx, ty
    if d > rng and d > 0:
        clamped = True
        etx = int(round(ox + (tx - ox) * rng / d))
        ety = int(round(oy + (ty - oy) * rng / d))
    etx = max(0, min(m.w - 1, etx))
    ety = max(0, min(m.h - 1, ety))
    path = tcod.los.bresenham((ox, oy), (etx, ety))
    land = (ox, oy)
    stopped = False
    az = getattr(a, "z", 0)
    for i in range(1, len(path)):
        x, y = int(path[i][0]), int(path[i][1])
        if not m.in_bounds(x, y):
            stopped = True
            break
        if az < 0:
            fd = FL.tile_at(m, x, y, az)
            if fd is None or (not fd.walk and not fd.window):
                stopped = True
                break
            land = (x, y)
            continue
        if az > 0:
            fd = FL.tile_at(m, x, y, az)
            if fd is not None:
                if not fd.walk and not fd.window and fd.key != "parapet":
                    if not fd.see and fd.cover >= 90:
                        stopped = True
                        break
                land = (x, y)
                continue
        d_t = T.DEFS[int(m.t[x, y])]
        if not d_t.walk and not d_t.window:
            if not d_t.see and d_t.cover >= 90:
                stopped = True
                break
            continue
        land = (x, y)
    lz = 0
    if az and m.building_at(a.x, a.y, az) is not None and m.building_at(*land) is not None and \
            m.building_at(*land)[0] == m.building_at(a.x, a.y, az)[0]:
        if FL.tile_at(m, land[0], land[1], az) is not None:
            lz = az
    return land[0], land[1], lz, clamped, stopped


def _blast_cells(m, cx: int, cy: int, radius: int, z: int = 0, wall_aware: bool = True) -> list[tuple[int, int]]:
    out = []
    if radius <= 0:
        if m.in_bounds(cx, cy):
            out.append((cx, cy))
        return out
    r2 = (radius + 0.35) ** 2
    for dx in range(-radius, radius + 1):
        nx = cx + dx
        if nx < 0 or nx >= m.w:
            continue
        for dy in range(-radius, radius + 1):
            ny = cy + dy
            if ny < 0 or ny >= m.h or dx * dx + dy * dy > r2:
                continue
            if wall_aware and (dx or dy) and not CB.blast_clear(m, cx, cy, nx, ny, z):
                continue
            out.append((nx, ny))
    return out


def _friendlies_in_zone(game, cells: set[tuple[int, int]], z: int = 0):
    """Return (self_hit: bool, friendly_names: list[str], danger_cells: set[(x, y)])."""
    p = game.player
    self_hit = False
    names = []
    danger = set()
    if p is None:
        return self_hit, names, danger
    px, py = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
    pz = 0 if p.vehicle is not None else getattr(p, "z", 0)
    if (px, py) in cells and (z == pz or p.vehicle is not None):
        self_hit = True
        danger.add((px, py))
    for x, y in cells:
        a = game.actor_at(x, y, z)
        if a is not None and a is not p and a.alive and (a.side == p.side or a.ai.get("civilian")):
            if player_can_see_actor(game, a):
                danger.add((x, y))
                if len(names) < 3:
                    tag = "civilian" if a.ai.get("civilian") else f"{a.rank_short} {a.last_name}"
                    names.append(tag)
        if z == 0:
            v = game.vehicle_at.get((x, y))
            if v is not None and not v.dead and v.side == p.side and v is not p.vehicle and vehicle_visible(game, v):
                danger.add((x, y))
                if len(names) < 3 and v.vt.name not in names:
                    names.append(v.vt.name)
    return self_hit, names, danger


def _backblast_info(game, p, cx: int, cy: int):
    """Return (backblast_cells, danger_cells, warnings) for a backblast launcher aimed at (cx, cy)."""
    m = game.map
    ox, oy = p.x, p.y
    if (cx, cy) == (ox, oy):
        return [], set(), []
    ang = math.atan2(cy - oy, cx - ox)
    bb_cells = []
    danger = set()
    warns = []
    pz = getattr(p, "z", 0)
    for step in (1, 2):
        bx = int(round(ox - math.cos(ang) * step))
        by = int(round(oy - math.sin(ang) * step))
        if (bx, by) == (ox, oy) or not m.in_bounds(bx, by):
            continue
        if (bx, by) not in bb_cells:
            bb_cells.append((bx, by))
        a = game.actor_at(bx, by, pz)
        if a is not None and a is not p and a.alive and player_can_see_actor(game, a):
            danger.add((bx, by))
            if a.side == p.side or a.ai.get("civilian"):
                who = "civilian" if a.ai.get("civilian") else f"{a.rank_short} {a.last_name}"
                warns.append((f"BACKBLAST: {who} right behind the tube!", (255, 105, 70)))
    enclosed = bool(T.FLOOR[m.t[ox, oy]]) if pz == 0 else False
    if pz != 0:
        fd = FL.tile_at(m, ox, oy, pz)
        enclosed = bool(fd is not None and fd.key not in ("roof_slate", "parapet"))
    if enclosed:
        danger.add((ox, oy))
        warns.append(("BACKBLAST: enclosed room — firing will injure you!", (255, 90, 65)))
    return bb_cells, danger, warns


def watch_sector_cells(game, ox: int, oy: int, tx: int, ty: int, max_range: int,
                       z: int = 0, half_angle_deg: float = 35.0) -> list[tuple[int, int]]:
    """Tiles inside the watched overwatch cone (for on-map preview)."""
    m = game.map
    if (tx, ty) == (ox, oy):
        return []
    ang0 = math.atan2(ty - oy, tx - ox)
    half = math.radians(half_angle_deg)
    rng = max(4, min(int(max_range), 24))
    out = []
    seen = set()
    # sample rays across the cone for fast, clean diegetic arc dots
    steps = 7
    for k in range(steps):
        frac = -1.0 + 2.0 * k / (steps - 1)
        a = ang0 + frac * half
        ca, sa = math.cos(a), math.sin(a)
        for r in range(2, rng + 1, 2):
            x = int(round(ox + ca * r))
            y = int(round(oy + sa * r))
            if not m.in_bounds(x, y):
                break
            if (x, y) in seen:
                continue
            if z == 0 and not m.see[x, y]:
                break
            if m.visible[x, y]:
                seen.add((x, y))
                out.append((x, y))
    return out


def cursor_preview(game, ui) -> dict | None:
    """Compute tactical preview overlay for PlayState's current cursor mode.
    Returns None or dict(cells=[(x,y,kind), ...], warnings=[(text, col), ...], land=(x,y)|None)."""
    if ui is None or ui.cursor is None or game is None or game.map is None or game.player is None:
        return None
    mode = ui.mode
    if mode not in ("throw", "radio_target", "target", "overwatch_target"):
        return None
    p = game.player
    m = game.map
    cx, cy = ui.cursor
    if not m.in_bounds(cx, cy):
        return None
    ox, oy = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
    pz = 0 if p.vehicle is not None else getattr(p, "z", 0)
    cells: list[tuple[int, int, str]] = []
    warnings: list[tuple[str, tuple[int, int, int]]] = []
    land_pt = None

    if mode == "throw":
        it = (ui.pending or {}).get("item")
        if it is None:
            return None
        t = it.t
        lx, ly, lz, clamped, stopped = throw_landing(game, p, it, cx, cy)
        if (lx, ly) != (cx, cy):
            land_pt = (lx, ly)
            cells.append((lx, ly, "land"))
            if stopped:
                warnings.append(("Wall in the way — it will bounce short!", (245, 175, 85)))
            elif clamped:
                warnings.append(("Past your reach — lands short at the marker.", (245, 175, 85)))
        if t.get("launch") and max(abs(lx - ox), abs(ly - oy)) < 4:
            warnings.append(("Too close to arm (rifle grenade needs 4+ tiles).", (245, 155, 80)))
        cook = getattr(ui, "cook", 0) or 0
        if cook > 0 and t.kind == "grenade" and not t.get("launch"):
            fuse = t.get("fuse", 4)
            col = (255, 110, 75) if cook >= fuse - 1 else (235, 210, 125)
            warnings.append((f"Cooking {cook}s (fuse ~{fuse}s)" + (" — short fuse!" if cook >= fuse - 1 else ""), col))
        is_smoke = t.get("smoke", 0) > 0 and t.get("blast_r", 0) == 0
        is_fire = t.get("fire", 0) > 0 and t.get("blast", 0) <= 25
        rad = 3 if is_smoke else max(0, int(t.get("blast_r", 0)))
        if rad > 0:
            zone = _blast_cells(m, lx, ly, rad, z=lz, wall_aware=not is_smoke)
            kind = "smoke" if is_smoke else ("flame" if is_fire else "blast")
            zone_set = set(zone)
            if not is_smoke:
                self_hit, names, danger = _friendlies_in_zone(game, zone_set, z=lz)
                for x, y in zone:
                    cells.append((x, y, "danger" if (x, y) in danger else kind))
                if self_hit:
                    warnings.append(("WARNING: You are inside the blast radius!", (255, 85, 65)))
                if names:
                    warnings.append((f"Friendly in blast: {', '.join(names)}", (255, 120, 75)))
            else:
                for x, y in zone:
                    cells.append((x, y, "smoke"))
        return {"cells": cells, "warnings": warnings, "land": land_pt}

    if mode == "radio_target":
        cb = (ui.pending or {}).get("cb")
        name = getattr(cb, "__name__", "")
        is_smoke = "smoke" in name
        is_air = "air" in name
        rad = 5 if is_smoke else (5 if is_air else 4)
        zone = _blast_cells(m, cx, cy, rad, z=0, wall_aware=False)
        zone_set = set(zone)
        if not is_smoke:
            self_hit, names, danger = _friendlies_in_zone(game, zone_set, z=0)
            for x, y in zone:
                cells.append((x, y, "danger" if (x, y) in danger else "blast"))
            if math.hypot(cx - ox, cy - oy) < 12 or self_hit:
                warnings.append(("DANGER CLOSE — your own position is in the fall of shot!", (255, 85, 65)))
            if names:
                warnings.append((f"DANGER CLOSE — friendlies near target: {', '.join(names)}", (255, 125, 75)))
        else:
            for x, y in zone:
                cells.append((x, y, "smoke"))
        return {"cells": cells, "warnings": warnings, "land": None}

    if mode == "target":
        mg = bool((ui.pending or {}).get("mg"))
        if p.vehicle is not None and not mg and p.vehicle.mount is not None:
            v = p.vehicle
            if v.ammo_choice == "he" and getattr(v.mount, "he_r", 0) > 0:
                rad = int(v.mount.he_r)
                zone = _blast_cells(m, cx, cy, rad, z=0, wall_aware=True)
                self_hit, names, danger = _friendlies_in_zone(game, set(zone), z=0)
                for x, y in zone:
                    cells.append((x, y, "danger" if (x, y) in danger else "blast"))
                if self_hit:
                    warnings.append(("WARNING: HE blast reaches your own hull!", (255, 95, 70)))
                if names:
                    warnings.append((f"Friendly in HE blast: {', '.join(names)}", (255, 125, 75)))
                return {"cells": cells, "warnings": warnings, "land": None}
            return None
        w = p.weapon if p.vehicle is None else None
        if w is None or w.t.kind != "gun":
            return None
        t = w.t
        if t.cat == "flamer":
            dist = min(t.rng, max(1, int(math.hypot(cx - ox, cy - oy))))
            ang = math.atan2(cy - oy, cx - ox)
            jet = []
            for k in range(1, dist + 1):
                x = int(round(ox + math.cos(ang) * k))
                y = int(round(oy + math.sin(ang) * k))
                if not m.in_bounds(x, y):
                    break
                jet.append((x, y))
                if not T.WALK[m.t[x, y]] and not T.SEE[m.t[x, y]]:
                    break
            self_hit, names, danger = _friendlies_in_zone(game, set(jet), z=pz)
            for x, y in jet:
                cells.append((x, y, "danger" if (x, y) in danger else "flame"))
            if names:
                warnings.append((f"Friendly in flame jet: {', '.join(names)}", (255, 110, 65)))
            return {"cells": cells, "warnings": warnings, "land": None}
        if t.get("backblast") or t.cat in ("mortar", "at_launcher", "at_disposable"):
            if t.get("backblast"):
                bb_cells, bb_danger, bb_warns = _backblast_info(game, p, cx, cy)
                for x, y in bb_cells:
                    cells.append((x, y, "danger" if (x, y) in bb_danger else "backblast"))
                warnings.extend(bb_warns)
            rad = int(t.get("blast_r", 0))
            if rad > 0:
                zone = _blast_cells(m, cx, cy, rad, z=pz, wall_aware=(t.cat != "mortar"))
                self_hit, names, danger = _friendlies_in_zone(game, set(zone), z=pz)
                for x, y in zone:
                    cells.append((x, y, "danger" if (x, y) in danger else "blast"))
                if self_hit:
                    warnings.append(("WARNING: Blast reaches your own position!", (255, 85, 65)))
                if names:
                    warnings.append((f"Friendly in blast: {', '.join(names)}", (255, 125, 75)))
            if cells or warnings:
                return {"cells": cells, "warnings": warnings, "land": None}
        return None

    if mode == "overwatch_target":
        rng = 22
        if p.vehicle is not None and p.vehicle.mount is not None:
            rng = min(24, max(12, int(p.vehicle.mount.rng // 3)))
        elif p.weapon is not None and p.weapon.t.kind == "gun":
            rng = min(24, max(8, int(p.weapon.t.rng)))
        for x, y in watch_sector_cells(game, ox, oy, cx, cy, rng, z=pz):
            cells.append((x, y, "watch"))
        return {"cells": cells, "warnings": warnings, "land": None}

    return None


def tile_threat_info(game, x: int, y: int, z: int = 0):
    """Count visible enemies with LOS to (x, y, z) and compute cover quality against them.
    Returns (n_threats, min_cover_pct, best_dirs_text) or None if no enemies are visible."""
    p = game.player
    m = game.map
    if p is None or m is None or not m.in_bounds(x, y):
        return None
    if z == 0 and not m.walk[x, y]:
        return None
    enemies = []
    for a in game.actors:
        if a.side != p.side and a.alive and a.state == "ok" and not a.ai.get("civilian") and a.vehicle is None:
            if max(abs(a.x - x), abs(a.y - y)) <= 55 and player_can_see_actor(game, a):
                enemies.append((a.x, a.y, getattr(a, "z", 0), False))
    for v in game.vehicles:
        if v.side != p.side and not v.dead and not v.abandoned:
            if max(abs(v.x - x), abs(v.y - y)) <= 65 and vehicle_visible(game, v):
                enemies.append((v.x, v.y, 0, True))
    if not enemies:
        return None
    los_enemies = []
    for ex, ey, ez, is_v in enemies:
        if los_clear(game, ex, ey, x, y, high=is_v or z > 0 or ez > 0, z0=ez, z1=z):
            los_enemies.append((ex, ey))
    if not los_enemies:
        return (0, 100, "")
    worst_cov = 100
    for ex, ey in los_enemies:
        if z == 0:
            c = int(max(m.cover_toward(x, y, ex, ey), m.pos_cover[x, y]))
        else:
            fd = FL.tile_at(m, x, y, z)
            c = int(fd.cover if fd is not None else 0)
        if c < worst_cov:
            worst_cov = c
    return (len(los_enemies), worst_cov, "")


def player_cover_sides(game) -> list[tuple[int, int, str]]:
    """Cardinal sides around an on-foot player in combat contact: list of (dx, dy, state)
    where state is 'solid' (>=55% cover), 'partial' (25-54%), or 'exposed' (<25% toward a visible threat)."""
    p = game.player
    m = game.map
    if p is None or m is None or not p.alive or p.vehicle is not None or getattr(p, "z", 0) != 0:
        return []
    # Only show in combat contact (enemies visible nearby or recently fired on) so quiet marches stay clean
    fo = p.ai.get("fired_on")
    under_fire = isinstance(fo, (tuple, list)) and len(fo) >= 3 and game.turn - fo[2] <= 8
    threats = []
    for a in game.actors:
        if a.side != p.side and a.alive and a.state == "ok" and not a.ai.get("civilian") and a.vehicle is None:
            if max(abs(a.x - p.x), abs(a.y - p.y)) <= 45 and player_can_see_actor(game, a):
                threats.append((a.x, a.y))
    for v in game.vehicles:
        if v.side != p.side and not v.dead and not v.abandoned:
            if max(abs(v.x - p.x), abs(v.y - p.y)) <= 55 and vehicle_visible(game, v):
                threats.append((v.x, v.y))
    if not threats and not under_fire:
        return []
    if under_fire and not threats:
        threats.append((fo[0], fo[1]))
    # Which cardinal directions have a threat?
    threat_dirs = set()
    for tx, ty in threats:
        dx, dy = tx - p.x, ty - p.y
        if abs(dx) >= abs(dy) * 0.5 and dx != 0:
            threat_dirs.add((1 if dx > 0 else -1, 0))
        if abs(dy) >= abs(dx) * 0.5 and dy != 0:
            threat_dirs.add((0, 1 if dy > 0 else -1))
    out = []
    pos_cov = int(m.pos_cover[p.x, p.y])
    for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
        cov = max(pos_cov, int(m.cover_toward(p.x, p.y, p.x + dx * 4, p.y + dy * 4)))
        if cov >= 55:
            out.append((dx, dy, "solid"))
        elif cov >= 25:
            out.append((dx, dy, "partial"))
        elif (dx, dy) in threat_dirs:
            out.append((dx, dy, "exposed"))
    return out


GHOST_MEMORY = 50        # turns a last-seen hostile contact ghost remains on the tactical view


def _ghost_label(rec: dict) -> str:
    from .data.nations import NATIONS
    adj = NATIONS.get(rec.get("nation", ""), {}).get("adj", "Enemy")
    if rec.get("kind") == "vehicle":
        return rec.get("vname") or f"{adj} {rec.get('vtype', 'vehicle')}"
    rn = (rec.get("role_name") or rec.get("role") or "soldier").replace("_", " ").lower()
    return f"{adj} {rn}"


def last_seen_ghosts(game, max_age: int = GHOST_MEMORY) -> list[dict]:
    """Recently spotted hostile soldiers & vehicles that have since dropped out of sight (zero RNG)."""
    p = game.player
    m = game.map
    if p is None or m is None or not p.alive or not p.body.conscious:
        return []
    if game.__dict__.get("domain", "land") != "land":
        return []
    log = p.ai.get("recon_log")
    if not log:
        return []
    t = game.turn
    pz = 0 if p.vehicle is not None else getattr(p, "z", 0)
    # Build sets of currently visible hostile IDs so we never draw a stale ghost for someone in sight
    vis_a = {a.id for a in game.actors
             if a.side != p.side and a.alive and a.vehicle is None and player_can_see_actor(game, a)}
    vis_v = {v.id for v in game.vehicles
             if v.side != p.side and not v.dead and vehicle_visible(game, v)}
    out = []
    seen_pos = set()
    # Most recent sightings first so overlapping tiles show the freshest contact
    items = sorted(log.values(), key=lambda r: r.get("turn", -1), reverse=True)
    for rec in items:
        kind = rec.get("kind")
        if kind not in ("actor", "vehicle") or rec.get("ghost_cleared"):
            continue
        age = t - int(rec.get("turn", -999))
        if age <= 0 or age > max_age:
            continue
        eid = rec.get("id")
        if kind == "actor" and eid in vis_a:
            continue
        if kind == "vehicle" and eid in vis_v:
            continue
        gx, gy, gz = int(rec["x"]), int(rec["y"]), int(rec.get("z", 0))
        if not m.in_bounds(gx, gy) or not m.explored[gx, gy]:
            continue
        # If tile is visible right now on the same storey and empty, clear honestly
        if m.visible[gx, gy] and (gz == pz or (kind == "vehicle" and pz >= 0)):
            if kind == "actor":
                cur = game.actor_at(gx, gy, gz)
                if cur is None or cur.side == p.side or not cur.alive or cur.state != "ok":
                    rec["ghost_cleared"] = True
                    continue
            else:
                cur_v = game.vehicle_at.get((gx, gy))
                if cur_v is None or cur_v.side == p.side or cur_v.dead:
                    rec["ghost_cleared"] = True
                    continue
        if (gx, gy, gz) in seen_pos:
            continue
        seen_pos.add((gx, gy, gz))
        out.append({
            "kind": kind,
            "id": eid,
            "x": gx,
            "y": gy,
            "z": gz,
            "age": age,
            "max_age": max_age,
            "label": _ghost_label(rec),
            "wcat": rec.get("wcat", ""),
            "vtype": rec.get("vtype", ""),
        })
    return out


def ghost_at(game, x: int, y: int, z: int = 0, max_age: int = GHOST_MEMORY) -> dict | None:
    """Return the freshest last-seen hostile ghost at (x, y, z), or None."""
    for gh in last_seen_ghosts(game, max_age=max_age):
        if gh["x"] == x and gh["y"] == y and gh["z"] == z:
            return gh
    return None
