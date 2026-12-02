"""Sprite-mode battlefield rendering: builds the stack of layer consoles."""
from __future__ import annotations

import math

from . import anim
from .figures import animate

import numpy as np
import tcod

from . import tiles as T
from .constants import ENEMY_COLOR, FRIEND_COLOR, PLAYER_COLOR
from .render import ITEM_PRIORITY
from .senses import daylight, player_can_see_actor
from .sprites import vehicle_camo, vehicle_class
from . import vdamage as VD

SQUAD_RING = (140, 255, 230)
N_LAYERS = 10   # terrain, decals, rings, hulls, units, top, occupants, smoke, effects, filter
TERR, DECO, RINGS, HULLS, UNITS, TOP, OCC, SMOKE, FX, FILT = range(N_LAYERS)
NEW_SPRITES = 8                  # how many animation frames may be painted for the first time in one frame
SWAY_KEYS = {"tree": 2, "palm": 2, "bush": 1, "jungle": 1, "bamboo": 2, "hedge": 1, "tall_grass": 2, "wheat": 2,
             "corn": 2, "scrub": 1, "grass": 1, "orchard_ground": 1, "marsh": 1}      # how far each leans
RIPPLE_KEYS = ("shallow", "deep", "surf", "river", "sea", "canal", "pond", "ford", "lagoon")
_TABLES = None
_LAYER_POOL: dict[tuple[int, int], list] = {}


def _get_layers(vw: int, vh: int, ui=None):
    """Reuse cached layer consoles on the active PlayState UI (fresh consoles when snapshotting without ui)."""
    if ui is None:
        return Layers([_layer(vw, vh, opaque=True)] + [_layer(vw, vh) for _ in range(N_LAYERS - 1)])
    key = (vw, vh)
    cache = ui.__dict__.get("_layer_pool")
    if cache is not None and cache[0] == key:
        pool = cache[1]
        pool[0].rgba["ch"][:] = 0
        pool[0].rgba["fg"][:] = (255, 255, 255, 255)
        pool[0].rgba["bg"][:] = (0, 0, 0, 255)
        for c in pool[1:]:
            c.rgba["ch"][:] = 0
            c.rgba["fg"][:] = (255, 255, 255, 255)
            c.rgba["bg"][:] = (0, 0, 0, 0)
    else:
        pool = [_layer(vw, vh, opaque=True)] + [_layer(vw, vh) for _ in range(N_LAYERS - 1)]
        ui.__dict__["_layer_pool"] = (key, pool)
    return Layers(pool)


class Layers(list):
    """The stack of layer consoles, and what is drawn off the grid over each of them (a man between two
    tiles, a turret halfway round): loose[layer] is a list of (codepoint, x, y, rgba, angle, scale, pivot)
    with x and y in map cells from the view's corner.  shift[layer] slides a whole layer by part of a cell."""

    def __init__(self, consoles):
        super().__init__(consoles)
        self.loose = {}
        self.shift = {}

    def put(self, layer, cp, x, y, rgba, angle=0.0, scale=1.0, pivot=None):
        self.loose.setdefault(layer, []).append((int(cp), x, y, rgba, angle, scale, pivot))


def _tables():
    """Which tiles ripple and which lean with the wind (and how far), by tile id."""
    global _TABLES
    if _TABLES is None or len(_TABLES[0]) != T.NUM:
        water = np.zeros(T.NUM, bool)
        sway = np.zeros(T.NUM, np.int8)
        for d in T.DEFS:
            i = T.ID[d.key]
            if d.key in RIPPLE_KEYS or (d.key.startswith(RIPPLE_KEYS) and T.WATER[i]):
                water[i] = True
            if d.key in SWAY_KEYS:
                sway[i] = SWAY_KEYS[d.key]
        _TABLES = (water, sway)
    return _TABLES


def _layer(vw, vh, opaque=False):
    c = tcod.console.Console(vw, vh, order="F")
    c.rgba["ch"] = 0
    c.rgba["fg"] = (255, 255, 255, 255)
    c.rgba["bg"] = (0, 0, 0, 255 if opaque else 0)
    return c


def item_kind(it) -> str:
    t = it.t
    if t.kind == "corpse":
        return "corpse"
    if t.kind == "gun":
        return {"pistol": "pistol", "smg": "smg", "lmg": "mg", "hmg": "mg", "at_launcher": "tube",
                "at_disposable": "tube", "mortar": "tube", "flamer": "tube"}.get(t.cat, "rifle")
    if t.kind in ("grenade", "explosive"):
        return "live" if it.data and it.data.get("live") is not None else "grenade"
    if t.kind == "ammo":
        return "ammo"
    if t.kind == "medical":
        return "medical"
    if t.kind == "armor":
        return "helmet"
    if t.tool == "ammo_crate":
        return "crate"
    return "tool"


def draw_sprite_layers(bank, game, cam, frame=0, ui=None):
    m = game.map
    p = game.player
    vw, vh = cam.vw, cam.vh
    x0, y0 = cam.x0, cam.y0
    from .render import beyond_parts, view_window
    sx0, sy0, ox, oy, w, h = view_window(m, cam, vw, vh)
    S = (slice(sx0, sx0 + w), slice(sy0, sy0 + h))       # this map's part of the view...
    D = (slice(ox, ox + w), slice(oy, oy + h))           # ...and where it goes on screen
    L = _get_layers(vw, vh, ui)
    terr, deco, rings, hulls, units, top, occupants_layer, smoke_layer, fx, filt = L
    # the screen's own clock (anim.py): wall time, not turns, and nothing here is written to the game
    an = anim.of(game)
    clk = an.begin(game)
    live = anim.MODE != "off"                # men and vehicles move between tiles and take up poses
    full = anim.MODE == "full"               # and the world stirs while you think
    budget = [NEW_SPRITES]
    wox, woy = an.origin
    wxs = wox + sx0 + np.arange(w)[:, None]          # where each tile of the view is in the world: a gust or a
    wys = woy + sy0 + np.arange(h)[None, :]          # ripple belongs to the ground, not to the screen
    wind = tuple(getattr(game, "wind", (0, 0)) or (0, 0))
    storm = 1.0 if game.weather in ("storm", "blizzard", "sandstorm") else 0.0

    # ---------------------------------------------------------------- the ground next door
    d = daylight(game)
    for dest, bt, bvar, seen, lit, far in beyond_parts(game, cam, vw, vh):
        ch = (0xE000 + bt * 4 + (bvar % 4)).astype(np.uint32)
        ch[~seen] = 0
        terr.rgba["ch"][dest] = ch
        f = np.where(lit, 128, 88) * (1 - np.clip(far / (22 * 2.2), 0, 0.4)) * (0.55 + 0.45 * d)
        terr.rgba["fg"][dest] = np.stack([f * 0.88, f * 0.94, f * 1.12, np.full_like(f, 255)], axis=-1) \
            .clip(0, 255).astype(np.uint8)

    marks = game.__dict__.get("front_marks") or ()
    if marks:
        night = game.is_night()
        for i_, mk in enumerate(marks):
            if cam.on_screen(mk["x"], mk["y"]):
                col = (240, 140, 70, 200) if night else (190, 186, 180, 170)
                roll = 0
                if full:
                    if night:                # gun flashes under the horizon: each battery in its own time
                        beat = int(clk * 7.0 + i_ * 3)
                        lit_ = anim.jig(beat, i_) < 0.22
                        col = (255, 214, 150, 240) if lit_ else (214, 110, 56, 110 + int(50 * anim.jig(beat // 3, i_)))
                    else:                    # by day, smoke standing over it and rolling
                        roll = int(clk * 0.9 + i_) % 4
                        col = (190, 186, 180, 150 + int(30 * math.sin(clk * 0.7 + i_)))
                smoke_layer.rgba["ch"][mk["x"] - x0, mk["y"] - y0] = bank.effect("smoke", roll)
                smoke_layer.rgba["fg"][mk["x"] - x0, mk["y"] - y0] = col

    # ---------------------------------------------------------------- terrain + light
    t = m.seen_t(S[0], S[1]).copy()              # (out of sight: the ground as you last saw it)
    var = m.var[S]
    vis = m.visible[S]
    exp = m.explored[S]
    pz = getattr(p, "z", 0)
    vz = ui.view_z_now() if (ui is not None and hasattr(ui, "view_z_now")) else game.__dict__.get("_view_z")
    vz = pz if vz is None else vz
    in_bldg = None
    if vz != 0:
        pl = m.__dict__.get("storey_plan") or {}
        in_bldg = np.zeros((w, h), bool)
        for (rx0, ry0, bw, bh), by_z in pl.items():
            arr = by_z.get(vz)
            if arr is None:
                continue
            gx0 = max(sx0, rx0)
            gx1 = min(sx0 + w, rx0 + bw)
            gy0 = max(sy0, ry0)
            gy1 = min(sy0 + h, ry0 + bh)
            if gx0 >= gx1 or gy0 >= gy1:
                continue
            sub = arr[gx0 - rx0:gx1 - rx0, gy0 - ry0:gy1 - ry0]
            mask = sub != 0
            if np.any(mask):
                sl = (slice(gx0 - sx0, gx1 - sx0), slice(gy0 - sy0, gy1 - sy0))
                t[sl][mask] = sub[mask]
                in_bldg[sl] |= mask
    terr.rgba["ch"][D] = 0xE000 + t * 4 + (var % 4)
    if full and vis.any():
        water_t, sway_t = _tables()
        tch = terr.rgba["ch"][D]
        ripple = water_t[t] & vis                # water you can see moves; water you remember doesn't
        if ripple.any():
            ph = (wxs * 3 + wys * 5) % 4 + int(clk * 2.2) + ((wxs + wys) % 3 == int(clk * 0.9) % 3)
            tch[ripple] = (0xE000 + t * 4 + ((var + ph) % 4))[ripple].astype(np.uint32)
        lean = sway_t[t]
        leaning = (lean > 0) & vis
        if leaning.any():
            # gusts cross the field downwind; a tree leans further than the grass, and a storm bends both
            vx, vy = wind
            g = np.sin(clk * 1.9 * (1 + storm) - (wxs * (vx or 0.35) + wys * (vy or 0.2)) * 0.55) * \
                (0.6 + 0.4 * np.sin(clk * 0.37 + wxs * 0.13 - wys * 0.07))
            force = 0.85 + 0.35 * (abs(vx) + abs(vy)) + 0.6 * storm
            k = np.rint(np.clip(g * force, -1, 1) * np.minimum(lean, 1 + (force > 1.3))).astype(np.int32)
            if vx < 0:
                k = -k
            leaning &= k != 0
            if leaning.any():
                lut = bank.__dict__.get("_sway_lut")
                if lut is None or lut.shape[0] != T.NUM:
                    lut = bank.__dict__["_sway_lut"] = np.zeros((T.NUM, 4, 5), np.uint32)
                tt, vv, kk = t[leaning].astype(np.int32), (var[leaning] % 4).astype(np.int32), k[leaning] + 2
                got = lut[tt, vv, kk]
                if not got.all():
                    for code in np.unique((tt * 20 + vv * 5 + kk)[got == 0]):
                        a_, b_, c_ = int(code) // 20, int(code) // 5 % 4, int(code) % 5
                        lut[a_, b_, c_] = bank.sway(a_, b_, c_ - 2)
                    got = lut[tt, vv, kk]
                tch[leaning] = got
    base = 0.42 + 0.58 * d
    if game.weather == "fog":
        base *= 0.9
    light = np.full((w, h), base, np.float32)
    from .relief import shade
    sh = shade(m)
    if sh is not None:
        light = np.minimum(light * sh[S], 1.0)  # the lie of the land (relief.py)
    if d < 0.95 and game.lit is not None:
        glow = 0.95
        if full:                                 # lamps and fires don't burn steadily
            glow = 0.93 + 0.035 * np.sin(clk * 7.3 + (wxs // 5) * 1.7 + (wys // 5) * 2.3) + \
                0.02 * np.sin(clk * 13.1 + (wxs // 3) * 0.9 - (wys // 3) * 1.3)
        light = np.where(game.lit[S], np.maximum(light, glow), light)
    if full and d > 0.6 and an.level == 0 and game.weather in ("clear", "cloudy", "overcast", "wind", "windy"):
        # cloud shadows crossing the country, downwind (two steps of shade, so few tiles change in a frame)
        cx_ = (wxs - clk * 0.9 * (wind[0] or 0.6)) * 0.085
        cy_ = (wys - clk * 0.6 * (wind[1] or 0.3)) * 0.07
        cloud = np.sin(cx_ + np.sin(cy_) * 1.6) + 0.6 * np.sin(cy_ * 1.7 + cx_ * 0.4)
        light = np.where(vis, light * np.where(cloud > 1.15, 0.84, np.where(cloud > 0.9, 0.92, 1.0)), light)
    tint = np.zeros((w, h, 3), np.float32)
    tint[...] = 255
    tint *= light[..., None]
    if d < 0.6:
        tint[..., 2] = np.minimum(255, tint[..., 2] * 1.15 + 10)       # moonlight
    counters_mode = bool(ui is not None and hasattr(ui, "counters") and ui.counters())
    mem = exp & ~vis
    tint[mem] = (70, 74, 88)
    if counters_mode:
        # Operational map-sheet look: subtle warm parchment desaturation so cardboard chits pop crisply
        lum = tint.mean(axis=2, keepdims=True)
        tint = tint * 0.62 + lum * np.array([0.40, 0.37, 0.31], np.float32)
    if in_bldg is not None:
        # Dim exterior / other-storey tiles when inside an upper floor or cellar
        tint[~in_bldg] *= 0.48
    terr.rgba["fg"][ox:ox + w, oy:oy + h, :3] = np.clip(tint, 0, 255).astype(np.uint8)
    terr.rgba["ch"][D][~exp] = 0
    light_rgb = np.full((vw, vh, 3), 255, np.float32)
    light_rgb[D] = tint

    def tint_at(sx, sy):
        if 0 <= sx < vw and 0 <= sy < vh:
            return tuple(max(0, min(255, int(v))) for v in light_rgb[sx, sy]) + (255,)
        return (255, 255, 255, 255)

    # ---------------------------------------------------------------- reading the ground (X)
    if ui is not None and getattr(ui, "going_on", lambda: False)():
        from .going import tint
        gcol, ga = tint(game, S[0], S[1])
        ga = np.where(exp, ga, 0.0)
        deco.rgba["bg"][ox:ox + w, oy:oy + h, :3] = gcol.astype(np.uint8)
        deco.rgba["bg"][ox:ox + w, oy:oy + h, 3] = np.clip(ga * 235, 0, 255).astype(np.uint8)

    # ---------------------------------------------------------------- an order being chosen: the danger it runs
    order_plan = ui.order_plan() if ui is not None and getattr(ui, "mode", None) == "order_target" and \
        hasattr(ui, "order_plan") else None
    if order_plan is not None or (ui is not None and getattr(ui, "danger_on", lambda: False)()):
        from . import planview
        hcol, ha = planview.heat(game, p.side, S[0], S[1])
        ha = np.where(exp, ha, 0.0)
        deco.rgba["bg"][ox:ox + w, oy:oy + h, :3] = hcol.astype(np.uint8)
        deco.rgba["bg"][ox:ox + w, oy:oy + h, 3] = np.clip(ha * 235, 0, 255).astype(np.uint8)

    if order_plan is None and ui is not None and getattr(ui, "cover_on", lambda: False)():
        from . import planview
        ccol, ca = planview.cover(game, S[0], S[1])
        ca = np.where(exp, ca, 0.0)                    # (only of ground he has seen)
        deco.rgba["bg"][ox:ox + w, oy:oy + h, :3] = ccol.astype(np.uint8)
        deco.rgba["bg"][ox:ox + w, oy:oy + h, 3] = np.clip(ca * 235, 0, 255).astype(np.uint8)

    # ---------------------------------------------------------------- decals
    ground_ok = ~in_bldg if (vz != 0 and in_bldg is not None) else True
    blood = m.blood[S]
    scorch = m.scorch[S]
    bmask = (blood > 20) & exp & ground_ok
    cp_blood = bank.effect("blood")
    cp_scorch = bank.effect("scorch")
    deco.rgba["ch"][D][scorch.astype(bool) & exp & ground_ok] = cp_scorch
    deco.rgba["ch"][D][bmask] = cp_blood
    alpha = np.clip(blood.astype(np.int32) + 40, 0, 255).astype(np.uint8)
    deco.rgba["fg"][ox:ox + w, oy:oy + h, 3][bmask] = alpha[bmask]
    # fire and smoke (upper floors burn too, so keep fire visible inside buildings when vz >= 0)
    fire = m.fire[S]
    fire_ok = True if vz >= 0 else ground_ok
    fmask_in = (fire > 0) & vis & fire_ok
    fmask = np.zeros((vw, vh), bool)
    fmask[D] = fmask_in
    if fmask_in.any():
        if live:
            # every fire its own flicker (reduced motion: slower)
            flames = np.array([bank.effect("fire", i) for i in range(3)], np.uint32)
            deco.rgba["ch"][D][fmask_in] = flames[(wxs * 3 + wys * 5 + int(clk * (8 if full else 3))) % 3][fmask_in]
        else:
            deco.rgba["ch"][D][fmask_in] = bank.effect("fire", (game.turn + frame) % 3)
    smoke = m.smoke[S]
    smask = (smoke > 0.25) & vis
    if smask.any():
        salpha = np.clip(smoke * 90, 40, 235)
        if full:
            # smoke you can see rolls and thins and thickens, and the whole bank leans downwind and back
            rolls = np.array([bank.effect("smoke", i) for i in range(4)], np.uint32)
            roll = np.where(vis, (wxs + wys * 2 + (clk * 1.4 + (wxs * 7 + wys * 3) % 5 * 0.2).astype(np.int32)) % 4, 0)
            smoke_layer.rgba["ch"][D][smask] = rolls[roll][smask]
            salpha = np.where(vis, salpha * (0.88 + 0.12 * np.sin(clk * 2.1 + wxs * 1.3 + wys * 0.7)), salpha)
            L.shift[SMOKE] = ((wind[0] or 0.4) * 0.16 * math.sin(clk * 0.8), (wind[1] or 0.2) * 0.16 * math.sin(clk * 0.8 + 0.6))
        else:
            smoke_layer.rgba["ch"][D][smask] = bank.effect("smoke", 0)
        smoke_layer.rgba["fg"][ox:ox + w, oy:oy + h, 3][smask] = np.clip(salpha, 40, 235).astype(np.uint8)[smask]
    # items
    if live:
        an.fallen(game, lambda x_, y_: m.in_bounds(x_, y_) and bool(m.visible[x_, y_]))
    dying = an.dying_at() if an.deaths else None
    for (x, y), items in m.items.items():
        if not items or not cam.on_screen(x, y) or not m.visible[x, y]:
            continue
        if vz != 0 and in_bldg is not None:
            ix_, iy_ = x - sx0, y - sy0
            if 0 <= ix_ < w and 0 <= iy_ < h and in_bldg[ix_, iy_]:
                continue                          # ground-floor items don't float onto the upper floor / cellar
        sx, sy = x - x0, y - y0
        if 0 <= sx < vw and 0 <= sy < vh and fmask[sx, sy]:
            continue
        topi = min(items, key=lambda i: ITEM_PRIORITY.get(i.t.kind, 9))
        kind = item_kind(topi)
        if kind == "corpse" and dying and (wox + x, woy + y) in dying:
            continue
        if kind == "live" and ((int(clk * 6) if live else frame // 2) % 2):
            kind = "grenade"
        side_col = None
        if kind == "corpse" and topi.data:
            from .sprites import UNIFORM
            side_col = UNIFORM.get(topi.data.get("nation"), ((110, 105, 80),))[0]
        deco.rgba["ch"][sx, sy] = bank.item(kind, side_col)
        deco.rgba["fg"][sx, sy] = tint_at(sx, sy)
    # known mines
    cp_mine = bank.ring("mine")
    for (x, y), mn in m.mines.items():
        if p.side in mn.known and cam.on_screen(x, y) and m.visible[x, y]:
            if vz != 0 and in_bldg is not None:
                ix_, iy_ = x - sx0, y - sy0
                if 0 <= ix_ < w and 0 <= iy_ < h and in_bldg[ix_, iy_]:
                    continue
            deco.rgba["ch"][x - x0, y - y0] = cp_mine
            deco.rgba["fg"][x - x0, y - y0] = (230, 70, 60, 255)

    # ---------------------------------------------------------------- aircraft parked on the ground (parked.py)
    parked = m.__dict__.get("parked")
    if parked:
        from .parked import ids as ac_ids
        acs = ac_ids()
        body_id = T.ID["ac_body"]
        for rec in parked:
            rx, ry, rw, rh = rec["x"], rec["y"], rec["w"], rec["h"]
            if rx + rw < x0 or rx > x0 + vw or ry + rh < y0 or ry > y0 + vh:
                continue
            box = m.t[max(0, rx):rx + rw, max(0, ry):ry + rh]
            if not (box == body_id).any():
                continue                                  # burnt out: the wreck tiles show what's left
            gcp = 0xE000 + int(rec.get("ground", T.ID["grass"])) * 4
            parts = rec.get("_parts_rel")
            if parts is None:
                from .parked import cells as ac_cells
                parts = rec["_parts_rel"] = {(cx - rx, cy - ry) for cx, cy, _k in ac_cells(rec["model"], rx, ry, rec["facing"],
                                                                                           rec.get("folded", False))}
            for dx, dy, cp in bank.parked_pieces(rec["model"], rec.get("scheme", rec["nation"]), rec["nation"],
                                                 rec["facing"], rec.get("folded", False)):
                wx, wy = rx + dx, ry + dy
                sx, sy = wx - x0, wy - y0
                if not (0 <= sx < vw and 0 <= sy < vh) or not m.in_bounds(wx, wy) or not m.explored[wx, wy]:
                    continue
                tid = int(m.t[wx, wy])
                if tid in acs:
                    terr.rgba["ch"][sx, sy] = gcp + int(m.var[wx, wy]) % 4      # the ground it stands on
                elif (dx, dy) in parts or (not T.WALK[tid] and T.TALL[tid]):
                    continue                              # that part's gone (a shell, a fire), or a tall wall's there
                hulls.rgba["ch"][sx, sy] = cp
                hulls.rgba["fg"][sx, sy] = tint_at(sx, sy)

    winter = m.climate == "winter"
    # ---------------------------------------------------------------- vehicles (as big as they are)
    vw, vh = cam.vw, cam.vh

    def lay(layer, pieces, px, py, off=(0.0, 0.0), angle=0.0, pivot=None, dim=None):
        if off[0] or off[1] or angle:
            # between two tiles (or halfway round): drawn loose, over the layer it belongs to
            for dx, dy, cp in pieces:
                qx, qy = px + dx - x0, py + dy - y0
                if -2 <= qx <= vw and -2 <= qy <= vh:
                    c_ = tint_at(min(max(qx, 0), vw - 1), min(max(qy, 0), vh - 1))
                    if dim:
                        c_ = (int(c_[0] * dim[0]), int(c_[1] * dim[1]), int(c_[2] * dim[2]), 255)
                    L.put(layer, cp, qx + off[0], qy + off[1], c_,
                          angle, 1.0, (pivot[0] - dx, pivot[1] - dy) if pivot else None)
            return
        con = L[layer]
        for dx, dy, cp in pieces:
            qx, qy = px + dx - x0, py + dy - y0
            if 0 <= qx < vw and 0 <= qy < vh:
                con.rgba["ch"][qx, qy] = cp
                c_ = tint_at(qx, qy)
                con.rgba["fg"][qx, qy] = (int(c_[0] * dim[0]), int(c_[1] * dim[1]), int(c_[2] * dim[2]), 255) if dim else c_

    dry = m.climate in ("desert", "steppe", "mediterranean", "summer") and \
        game.weather not in ("rain", "storm", "snow", "blizzard")
    snowy = m.climate in ("winter", "arctic")
    wet = game.weather in ("rain", "storm")
    for v in game.vehicles:
        if v.dead:
            tr = an.tracks.get(v.id)
            if live and tr is not None and tr.seen == an.n - 1 and not tr.gone:
                # we were looking at it when it died: it goes up, and now and then the turret goes with it
                tr.gone = True
                if m.in_bounds(v.x, v.y) and m.visible[v.x, v.y]:
                    bx, by = wox + v.x + 0.5, woy + v.y + 0.5
                    an.emit("flash", bx, by, v.id, scale=1.5)
                    an.emit("fireball", bx, by, v.id, n=7, scale=1.4)
                    an.emit("cookoff", bx, by, v.id, n=14)
                    an.emit("shock", bx, by, v.id, scale=1.3)
                    for j in range(4):
                        an.emit("column", bx, by - 0.2, v.id + j, scale=1.3, delay=0.2 + 0.35 * j)
                    if v.vt.turret and anim.jig(v.id, 21) < 0.45:
                        an.emit("chunk", bx, by, v.id, vx=(anim.jig(v.id, 22) - 0.5) * 3.0)
                        an.emit("jet", bx, by, v.id)
            continue
        cells = v.cells()
        if not any(cam.on_screen(cx, cy) for cx, cy in cells):
            continue
        if p.vehicle is not v and not any(m.in_bounds(cx, cy) and m.visible[cx, cy] for cx, cy in cells):
            continue
        vc = vehicle_class(v.vt)
        camo = vehicle_camo(v.nation, game.year, m.climate)
        if p.vehicle is v:
            rc = PLAYER_COLOR
        elif v.side == p.side:
            rc = FRIEND_COLOR
        else:
            rc = ENEMY_COLOR
        if v.abandoned or v.crew <= 0:
            rc = tuple(int(c * 0.45) for c in rc)
        vlen, vwid = v.size
        hf = v.body_facing if v.static else v.facing
        tf = v.facing if v.static else v.turret
        # ---- how it moves on the screen: rolling between tiles, the engine shaking it, the gun kicking
        tr = an.track(v, "drive")
        off = an.offset(tr) if live else (0.0, 0.0)
        rolling = live and clk - tr.moved_at < tr.dur + 0.12
        manned = v.crew > 0 and not v.abandoned and not v.static
        tread = 0
        swing = 0.0
        kick = (0.0, 0.0)
        if live:
            afloat = m.in_bounds(v.x, v.y) and bool(T.WATER[m.t[v.x, v.y]])
            if rolling and tr.moved_at == clk:                 # it has just moved off: exhaust, and what it throws up
                a_ = hf * math.pi / 4
                ca_, sa_ = math.cos(a_), -math.sin(a_)
                rx, ry = v.x + 0.5 - ca_ * vlen * 0.5, v.y + 0.5 - sa_ * vlen * 0.5
                sd = v.id * 13 + an.n
                if vc not in ("wagon", "lc"):
                    an.emit("exhaust", wox + rx, woy + ry, sd, vx=-ca_ * 0.5, vy=-sa_ * 0.5)
                if afloat:                                     # wading, or a boat: a bow wave and a wake
                    an.emit("spout", wox + v.x + 0.5 + ca_ * vlen * 0.5, woy + v.y + 0.5 + sa_ * vlen * 0.5, sd, n=3)
                    an.emit("ripple", wox + rx, woy + ry, sd, scale=1.6)
                elif snowy:
                    an.emit("snowspray", wox + rx, woy + ry, sd, n=2, vx=-ca_ * 0.8, vy=-sa_ * 0.8)
                    an.emit("rut", wox + v.x - ca_ + 0.5, woy + v.y - sa_ + 0.5, sd)
                elif wet:
                    an.emit("mud", wox + rx, woy + ry, sd, vx=-ca_ * 1.2, vy=-sa_ * 1.2)
                    an.emit("rut", wox + v.x - ca_ + 0.5, woy + v.y - sa_ + 0.5, sd)
                elif dry:
                    an.emit("dust", wox + rx, woy + ry, sd, n=2 if m.climate == "desert" else 1, vx=wind[0] * 0.4)
            if full and afloat and vc in ("lc", "amtrac") and not (off[0] or off[1]):
                off = (0.0, 0.05 * math.sin(clk * 2.2 + anim.jig(v.id) * 6))     # riding the swell
            if full and rolling and int(clk * 10) % 2 and \
                    vc in ("tank", "heavy", "ltank", "tankette", "td", "spg", "open_td", "truck", "car", "armcar",
                           "ambulance", "wagon"):
                tk = ("vbig", vc, camo, vlen, vwid, hf % 8, 0, "hull", v.burning > 0, v.vt.open_top, "tread")
                if bank.has(tk) or budget[0] > 0:
                    budget[0] -= 0 if bank.has(tk) else 4      # (a whole hull to paint: most of a frame's allowance)
                    tread = 1                                  # the links half a link on: the tracks are turning
            if full and manned and not rolling and not (off[0] or off[1]) and v.moved_turn >= game.turn - 30 and \
                    v.parts.get("engine", 2) > 0 and int(clk * 9 + anim.jig(v.id) * 2) % 2:
                off = (0.0, -0.045)                            # halted with the engine running: it trembles
            if tr.turret is not None and tf != tr.turret and not tr.fresh:
                tr.turn_from, tr.turn_at = tr.turret, clk
            if clk - tr.turn_at < 0.24:                        # the turret comes round, it doesn't snap
                dstep = ((tr.turn_from - tf + 4) % 8) - 4
                swing = -dstep * 45.0 * (1.0 - (clk - tr.turn_at) / 0.24)
            if clk - tr.fired_at < 0.28:                       # and the gun runs back when it fires
                k_ = 0.2 * (1.0 - (clk - tr.fired_at) / 0.28)
                kick = (-math.cos(tf * math.pi / 4) * k_, math.sin(tf * math.pi / 4) * k_)
                off = (off[0] + kick[0] * 0.3, off[1] + kick[1] * 0.3)     # and the whole hull rocks back on its springs
            # it has just caught fire: the brew-up, and after that the ammunition going, a round at a time
            modelled = bool(VD.peek(v).get("fire"))            # (the damage model has its own fire: drawn below)
            if tr.burning is not None and v.burning and not tr.burning and not tr.fresh and not modelled:
                bx, by = wox + v.x + 0.5, woy + v.y + 0.5
                an.emit("jet", bx, by, v.id)
                an.emit("fireball", bx, by, v.id, n=4)
                an.emit("spark", bx, by, v.id, n=8)                    # the strike that did it, and the spall behind it
                an.emit("column", bx, by, v.id, n=2, scale=1.2, delay=0.2)
            if v.burning and full and not modelled:
                beat_ = int(clk / 0.6 + anim.jig(v.id) * 5)
                if beat_ != tr.cook_n:
                    tr.cook_n = beat_
                    if anim.jig(beat_, v.id) < 0.3 and (v.ap or v.he):
                        an.emit("cookoff", wox + v.x + 0.5, woy + v.y + 0.4, beat_ + v.id)
                        an.emit("flash", wox + v.x + 0.5, woy + v.y + 0.4, beat_, scale=0.5)
            tr.burning = bool(v.burning)
        tr.turret = tf
        # ---- what the damage model says of her (vdamage.anim_state: read only)
        ds = None
        if live:
            try:
                ds = VD.anim_state(v, game.turn)
            except Exception:
                if anim.STRICT:
                    raise
        from .footprint import rect_center
        cx_, cy_ = rect_center(vlen, vwid, hf)
        ccx, ccy = v.x + cx_ + 0.5, v.y + cy_ + 0.5              # her middle, in tiles
        ca_, sa_ = math.cos(hf * math.pi / 4), -math.sin(hf * math.pi / 4)
        stage = (ds["fire_stage"] if ds else (1 if v.burning else 0))
        burnt = bool(ds and (ds["burnt"] or stage == 3))
        dim = (0.42, 0.40, 0.38) if burnt else None             # burnt out: scorched black, the paint gone
        hull_swing = 0.0
        turret_gone = bool(ds and ds["turret_off"])
        if ds is not None:
            # a thrown track slews her round before she stops
            sl = ds["slew"]
            if sl and sl[0] != tr.slew_seen:
                if tr.slew_seen is not None or sl[0] >= game.turn - 1:
                    tr.slew_at, tr.slew_dir = clk, (1 if sl[1] == "R" else -1)
                tr.slew_seen = sl[0]
            elif not sl and tr.slew_seen is None:
                tr.slew_seen = -1
            if clk - tr.slew_at < 0.55:
                hull_swing = tr.slew_dir * 16.0 * (1.0 - anim.ease((clk - tr.slew_at) / 0.55, "out"))
            # the hits of the last few seconds, each seen once: a bounce sings off, a penetration flashes
            seen_ = tr.ev_seen
            if seen_ is None:
                seen_ = tr.ev_seen = {e_[:6] for e_ in ds["events"] if e_[0] < game.turn - 1}
            for e_ in ds["events"]:
                k_ = e_[:6]
                if k_ in seen_:
                    continue
                seen_.add(k_)
                if len(seen_) > 60:
                    tr.ev_seen = seen_ = {q_[:6] for q_ in ds["events"]}
                _vehicle_hit(an, v, e_, ccx, ccy, ca_, sa_, vlen, vwid, stage, wox, woy)
            # the fire: where it sits, and how far it has got
            if stage in (1, 2) and full:
                seat = {"engine": -0.36, "deck": -0.3, "fuel": -0.16, "ammo": 0.0, "crew": 0.08}.get(ds["fire_where"], -0.2)
                fxp, fyp = ccx + ca_ * vlen * seat, ccy + sa_ * vlen * seat
                if clk - tr.puff_at > (0.3 if stage == 1 else 0.16):
                    tr.puff_at = clk
                    sd = v.id * 7 + an.n
                    an.emit("flame", wox + fxp, woy + fyp, sd, n=stage, scale=0.7 + 0.35 * stage)
                    an.emit("column" if stage == 2 else "smoke", wox + fxp, woy + fyp - 0.2, sd)
            elif burnt and full and clk - tr.puff_at > 0.9:
                tr.puff_at = clk
                an.emit("smoke", wox + ccx, woy + ccy - 0.2, v.id + an.n)       # only smouldering now
            elif ds["smoking"] and not stage and full and clk - tr.puff_at > 0.5:
                tr.puff_at = clk
                an.emit("smoke", wox + ccx - ca_ * vlen * 0.3, woy + ccy - sa_ * vlen * 0.3, v.id + an.n, scale=0.7)
            # the ammunition goes
            ck = ds["cook_at"]
            if ck is not None and game.turn >= ck and not tr.cooked:
                tr.cooked = True
                if not tr.fresh:
                    an.emit("jet", wox + ccx, woy + ccy, v.id, n=4, scale=1.3)
                    an.emit("cookoff", wox + ccx, woy + ccy, v.id, n=16)
                    an.emit("flash", wox + ccx, woy + ccy, v.id, scale=1.2)
                    an.emit("shock", wox + ccx, woy + ccy, v.id)
            elif ck is None:
                tr.cooked = False
            # the turret blown off its ring: up it goes, and there it lies
            if turret_gone and tr.toff is False:
                an.emit("chunk", wox + ccx, woy + ccy, v.id, vx=1.0)
                an.emit("jet", wox + ccx, woy + ccy, v.id + 1, n=4, scale=1.4)
                tr.turn_at = clk                                  # (used below: it lands a moment later)
            tr.toff = turret_gone
            # the crew getting out
            bt = ds["bailed_turn"]
            if bt is not None and bt != tr.bailed:
                if tr.bailed is not None or bt >= game.turn - 1:
                    an.bailers.append(dict(wx=wox + ccx, wy=woy + ccy, born=clk, n=max(2, min(5, v.vt.crew)),
                                           nation=v.nation, fire=stage >= 2, seed=v.id, ax=ca_, ay=sa_))
                tr.bailed = bt
            elif bt is None and tr.bailed is None:
                tr.bailed = -1
        if cam.on_screen(v.x, v.y):
            if off[0] or off[1]:
                L.put(RINGS, bank.ring("bracket"), v.x - x0 + off[0], v.y - y0 + off[1], rc + (200,))
            else:
                rings.rgba["ch"][v.x - x0, v.y - y0] = bank.ring("bracket")
                rings.rgba["fg"][v.x - x0, v.y - y0] = rc + (200,)
        hpiv = (cx_ + 0.5, cy_ + 0.5) if (hull_swing or swing) else None
        if ds is not None and ds["track_off"] and cam.on_screen(v.x, v.y):
            # the track she threw, lying in the dirt beside her
            L.put(DECO, bank.effect("rut"), ccx - x0 - 0.5 - sa_ * (vwid * 0.5 + 0.35) - ca_ * 0.4,
                  ccy - y0 - 0.5 + ca_ * (vwid * 0.5 + 0.35) - sa_ * 0.4, (40, 38, 36, 235), -hf * 45.0, 0.9)
        if counters_mode:
            # Wargame counter mode: show multi-tile footprint brackets + crisp NATO armored/gun chit at center
            for cx, cy in cells:
                if cam.on_screen(cx, cy):
                    rings.rgba["ch"][cx - x0, cy - y0] = bank.ring("bracket")
                    rings.rgba["fg"][cx - x0, cy - y0] = rc + (145,)
            v_border = "player" if p.vehicle is v else ("enemy" if v.side != p.side else "friend")
            v_status = ("burnt" if burnt else "fire" if stage > 0 else "aband" if (v.abandoned or v.crew <= 0) else "")
            v_ech = 3 if vc in ("heavy", "tank") else (2 if vc in ("td", "spg", "open_td", "ltank", "halftrack") else 1)
            tur_dir = tf if (v.static or v.vt.turret) else -1
            cp_v = bank.counter(v.nation, vc, v_border, v_ech, facing=hf, turret=tur_dir, status=v_status)
            tx_c, ty_c = int(round(ccx - 0.5)), int(round(ccy - 0.5))
            if cam.on_screen(tx_c, ty_c):
                if off[0] or off[1]:
                    L.put(TOP, cp_v, tx_c - x0 + off[0], ty_c - y0 + off[1], (255, 255, 255, 255))
                else:
                    top.rgba["ch"][tx_c - x0, ty_c - y0] = cp_v
                    top.rgba["fg"][tx_c - x0, ty_c - y0] = (255, 255, 255, 255)
            continue
        hull_dim = dim if dim is not None else ((0.62, 0.62, 0.66) if (v.abandoned or v.crew <= 0) else None)
        lay(HULLS, bank.vehicle_pieces(vc, camo, vlen, vwid, hf, 0, "hull",
                                       v.burning > 0, v.vt.open_top, tread=tread), v.x, v.y, off, hull_swing, hpiv, hull_dim)
        turreted = v.static or (vc in ("tank", "heavy", "ltank", "armcar", "tankette", "open_td", "aa_halftrack") and v.vt.turret)
        if turreted:
            tp = bank.vehicle_pieces(vc, camo, vlen, vwid, hf, tf, "turret", open_top=v.vt.open_top)
            if turret_gone:
                # beside the hull, askew, where it came down
                k_ = min(1.0, (clk - tr.turn_at) / 0.5) if clk - tr.turn_at < 0.5 else 1.0
                lay(TOP, tp, v.x, v.y, (-sa_ * (vwid * 0.5 + 0.8) + 0.001, ca_ * (vwid * 0.5 + 0.8) - 0.6 * (1.0 - k_)),
                    -55.0 * k_ - 0.01, (cx_ + 0.5, cy_ + 0.5), (0.5, 0.48, 0.46))
            else:
                if full and not swing and manned and not rolling and game.turn - 25 <= v.fired_turn <= game.turn - 2:
                    swing = 5.0 * math.sin(clk * 0.9 + anim.jig(v.id) * 6)      # the gunner hunting for the next one
                    hpiv = (cx_ + 0.5, cy_ + 0.5)
                lay(TOP, tp, v.x, v.y, (off[0] + kick[0], off[1] + kick[1]), swing + hull_swing, hpiv, dim)
        from .vehicle_figures import occupants
        figures = occupants(v, m.climate, game.turn) if (not burnt and not turret_gone and
                  (not (ds and ds["hatches"] == "open") or v.vt.open_top)) else None
        if ds is not None and not turret_gone and cam.on_screen(v.x, v.y):
            hx_, hy_ = ccx - x0 - 0.5 + off[0] - ca_ * 0.12, ccy - y0 - 0.5 + off[1] - sa_ * 0.12
            if ds["hatches"] == "commander" and not burnt:
                # unbuttoned: the commander's head and shoulders out of the cupola
                from .figures import HELMET_COLOR
                L.put(OCC, bank.effect("lid"), hx_ - 0.16, hy_ - 0.1, (60, 62, 58, 255), 0.0, 0.3)
                L.put(OCC, bank.effect("head"), hx_, hy_ + (0.02 * math.sin(clk * 1.3 + v.id) if full else 0.0),
                      HELMET_COLOR.get(v.nation, (84, 92, 58)) + (255,), 0.0, 0.42)
                if figures:
                    figures = tuple(s for s in figures if getattr(s, "pose", None) != "hatch")
            elif ds["hatches"] == "open":
                for j_ in (-1, 1):                               # hatches flung back, nobody in them
                    L.put(OCC, bank.effect("lid"), hx_ + j_ * 0.2, hy_ - 0.16, (34, 34, 32, 255), 0.0, 0.3)
        if ds is not None and ds["holes"] and cam.tx >= 2.0 and cam.on_screen(v.x, v.y):
            for j_ in range(min(5, int(ds["holes"]))):           # close to, the holes in her show
                u_, w_ = (anim.jig(v.id, 30 + j_) - 0.5) * vlen * 0.7, (anim.jig(v.id, 40 + j_) - 0.5) * vwid * 0.6
                L.put(TOP, bank.effect("clod"), ccx - x0 - 0.5 + ca_ * u_ - sa_ * w_ + off[0],
                      ccy - y0 - 0.5 + sa_ * u_ + ca_ * w_ + off[1], (14, 12, 12, 235), 0.0, 0.13)
        for dx, dy, cp in bank.vehicle_crew_pieces(figures) if figures else ():
            wx, wy = v.x + dx, v.y + dy
            qx, qy = wx - x0, wy - y0
            if 0 <= qx < vw and 0 <= qy < vh and m.in_bounds(wx, wy) and \
                    (p.vehicle is v or m.visible[wx, wy]):
                if off[0] or off[1]:
                    L.put(OCC, cp, qx + off[0], qy + off[1], tint_at(qx, qy))
                else:
                    occupants_layer.rgba["ch"][qx, qy] = cp
                    occupants_layer.rgba["fg"][qx, qy] = tint_at(qx, qy)
        # ---- a landing craft: the ramp down on the sand, a broached boat lying across the surf, a swimming tank
        if live and (vc in ("lc", "amtrac") or v.ai.get("dd")):
            _craft(L, bank, an, v, tr, clk, full, ccx, ccy, ca_, sa_, vlen, vwid, x0, y0, wox, woy, cam, m)
        if v.burning and live and ds is None:
            # it burns unevenly, and the smoke goes up and away downwind
            beat = int(clk * (9 if full else 3))
            for k, (cx, cy) in enumerate(cells):
                if (k + beat + (k * 7 + beat) // 3) % 3 != 0 and cam.on_screen(cx, cy):
                    fx.rgba["ch"][cx - x0, cy - y0] = bank.effect("fire", (beat + k) % 3)
            if full and clk - tr.puff_at > 0.28:
                tr.puff_at = clk
                cx, cy = cells[int(anim.jig(v.id, an.n) * len(cells)) % len(cells)]
                an.emit("column", wox + cx + 0.5, woy + cy + 0.2, v.id + an.n)       # a pillar that leans with the wind
        elif v.burning and live and stage == 2:
            beat = int(clk * (9 if full else 3))                 # it has hold of her: all of her is alight
            for k, (cx, cy) in enumerate(cells):
                if (k + beat + (k * 7 + beat) // 3) % 3 != 0 and cam.on_screen(cx, cy):
                    fx.rgba["ch"][cx - x0, cy - y0] = bank.effect("fire", (beat + k) % 3)
        elif v.burning and live and stage == 1 and not full:
            if cam.on_screen(v.x, v.y):
                fx.rgba["ch"][v.x - x0, v.y - y0] = bank.effect("fire", int(clk * 3) % 3)
        elif v.burning and not live and (frame + game.turn) % 2 == 0:
            for k, (cx, cy) in enumerate(cells):
                if k % 2 == (game.turn + frame) % 2 and cam.on_screen(cx, cy):
                    fx.rgba["ch"][cx - x0, cy - y0] = bank.effect("fire", (game.turn + frame + k) % 3)

    # ---------------------------------------------------------------- soldiers
    cue = None
    if live:
        if an.inspirers[0] != game.turn:
            # who has just put heart into the men round him (comrades: a.ai["insp"] = [level, turn, by whom])
            an.inspirers = (game.turn, frozenset(i_[2] for i_ in (a_.ai.get("insp") for a_ in game.actors)
                                                  if i_ and i_[0] > 0 and i_[1] >= game.turn - 2))
        if game.__dict__.get("comrades"):
            try:
                from .comrades import cue
            except Exception:
                cue = None
    vis_actors = [a for a in game.actors if a.alive and a.vehicle is None and cam.on_screen(a.x, a.y)
                  and player_can_see_actor(game, a)]
    vis_actors.sort(key=lambda a: (a is p and getattr(a, "z", 0) == vz, getattr(a, "z", 0) == vz, a is p, getattr(a, "z", 0)))
    for a in vis_actors:
        sx, sy = a.x - x0, a.y - y0
        # what he's doing, from the screen's clock: a step, a stride, a shot, his breathing (anim.py, figures.py)
        tr = an.track(a, "crawl" if a.stance == 2 else a.ai.get("pace_now", "walk"))
        base = an.look(a, game, tr)
        act, fr = an.soldier(a, game, tr)
        key = animate(base, act, fr) if act else base
        if key is not base and not bank.has(("fig",) + key):
            if budget[0] > 0:
                budget[0] -= 1
            else:
                key = base                       # (painted next frame: never a hitch for a new pose)
        if counters_mode:
            role_sym = {
                "lmg_gunner": "mg", "hmg_gunner": "mg", "sniper": "sniper", "at_soldier": "at",
                "medic": "medic", "surgeon": "medic", "mortarman": "mortar", "engineer": "eng",
                "flamethrower": "flamer", "radioman": "radio", "officer": "officer",
                "commando": "eng", "saboteur": "eng", "scout": "sniper", "paratrooper": "inf",
            }.get(a.role, "inf")
            if a.ai.get("civilian"):
                role_sym = "civ"
            elif a.squad is not None and a.squad.leader is a and role_sym == "inf":
                role_sym = "officer" if a.rank >= 8 else "inf"
            a_border = ("player" if a is p else "civ" if a.ai.get("civilian") else
                        "enemy" if a.side != p.side else
                        "leader" if (a.squad is not None and a.squad.leader is a) else
                        "squad" if (p.squad is not None and a.squad is p.squad) else "friend")
            a_ech = 3 if a.rank >= 8 else (2 if (a.rank >= 3 or (a.squad is not None and a.squad.leader is a)) else 1)
            a_stat = ("surr" if a.state == "surrendered" else "fire" if a.body.burning else
                      "down" if a.downed else "pin" if a.suppression >= 65 else
                      "hurt" if a.body.bleed_rate() > 0.15 else "")
            cp = bank.counter(a.nation, role_sym, a_border, a_ech, status=a_stat)
        else:
            cp = bank.figure(key)
        if a is p:
            rc = PLAYER_COLOR
        elif a.ai.get("civilian"):
            rc = (220, 200, 155)
        elif a.side == p.side:
            rc = SQUAD_RING if (p.squad is not None and a.squad is p.squad) else FRIEND_COLOR
        else:
            rc = ENEMY_COLOR
        leader = a.squad is not None and a.squad.leader is a and a.side == p.side
        ring = bank.ring("player" if a is p else "leader" if leader else "ring")
        ofx, ofy = an.offset(tr) if live else (0.0, 0.0)
        jx = jy = 0.0
        if live:
            awx, awy = wox + a.x + 0.5, woy + a.y + 0.5
            if tr.hit_at == clk:                               # the round arriving
                an.emit("blood", awx, awy - 0.25, a.id + an.n)
            if clk - tr.hit_at < 0.3 and a.stance != 2 and not a.downed:
                jx = -(1 if getattr(a, "face", 1) >= 0 else -1) * 0.22 * anim.ease(1.0 - (clk - tr.hit_at) / 0.3, "in")
            if tr.moved_at == clk and (snowy or wet) and not T.FLOOR[m.t[a.x, a.y]] and not T.WATER[m.t[a.x, a.y]]:
                an.emit("print", awx + tr.fx, awy + tr.fy + 0.2, a.id + an.n)       # where he trod
            if act == "dig" and fr == 2 and tr.puff_at != clk and clk - tr.puff_at > 0.2:
                tr.puff_at = clk
                an.emit("spoil", awx + 0.3 * (1 if getattr(a, "face", 1) >= 0 else -1), awy, a.id + an.n)
            if full:
                if a.suppression > 70 and act in ("idle", "", "duck") and not a.downed:
                    jx += 0.035 * (1 if int(clk * 13 + anim.jig(a.id) * 2) % 2 else -1)     # his hands won't keep still
                w_ = a.weapon
                if w_ is not None and w_.heat > 60 and int(clk * 3 + anim.jig(a.id) * 3) != tr.cook_n:
                    tr.cook_n = int(clk * 3 + anim.jig(a.id) * 3)                    # a hot barrel steams
                    an.emit("steam", awx + 0.4 * (1 if getattr(a, "face", 1) >= 0 else -1), awy - 0.1, a.id + an.n)
                if snowy and not a.downed:
                    br = int((clk + anim.jig(a.id) * 3.1) / 3.1)
                    if br != tr.breath_n:
                        tr.breath_n = br
                        an.emit("breath", awx + 0.25 * (1 if getattr(a, "face", 1) >= 0 else -1), awy - 0.3, a.id + br)
                if a.body.burning:
                    an.emit("flame", awx, awy - 0.2, a.id + an.n)
            if tr.moved_at == clk and T.WATER[m.t[a.x, a.y]] == 1:
                an.emit("spout", awx, awy + 0.2, a.id + an.n, n=2, scale=0.8)         # through the surf: spray at every stride
            job = a.ai.get("mate")
            if job is not None and job.get("kind") == "mag" and job.get("at") != tr.mate_at and \
                    job.get("at", 0) <= game.turn <= job.get("until", -1):
                tr.mate_at = job.get("at")                    # a magazine thrown across to his mate
                to = an.tracks.get(job.get("to"))
                if to is not None and to.seen >= an.n - 1 and not tr.fresh:
                    an.shots.append([awx, awy - 0.2, to.wx + 0.5, to.wy + 0.3, clk, 0.5, "mag"])
            if cue is not None and a is not p:
                c_ = cue(game, a)
                if c_:
                    # he wants you (a hand up, amber) or he's doing something for you (green): over his head
                    L.put(FX, bank.effect("mark", 0 if c_ == "ask" else 1), sx + ofx,
                          sy + ofy - 0.72 - (0.06 * math.sin(clk * 5.0 + a.id) if full and c_ == "ask" else 0.0),
                          (250, 206, 90, 240) if c_ == "ask" else (120, 220, 150, 230), 0.0, 0.42)
            if a is not p and a.side == p.side:
                if a.downed or a.body.bleed_rate() > 0.25:
                    pulse = 180 + int(65 * math.sin(clk * 6.0 + a.id))
                    L.put(FX, bank.item("medical", None), sx + ofx, sy + ofy - 0.68, (255, 85, 85, pulse), 0.0, 0.42)
                elif a.role == "medic":
                    L.put(FX, bank.item("medical", None), sx + ofx, sy + ofy - 0.68, (245, 245, 245, 215), 0.0, 0.36)
        ofx, ofy = ofx + jx, ofy + jy
        off_z = getattr(a, "z", 0) != vz
        ftint = (255, 255, 255, 255) if counters_mode else tint_at(sx, sy)
        if off_z:
            ftint = (int(ftint[0] * 0.72), int(ftint[1] * 0.72), int(ftint[2] * 0.72), 185)
        if not counters_mode:
            rings.rgba["ch"][sx, sy] = ring              # (the ring marks the tile he holds; the man is what moves)
            rings.rgba["fg"][sx, sy] = rc + (155 if off_z else 255,)
        if ofx or ofy:
            L.put(UNITS, cp, sx + ofx, sy + ofy, ftint)
        else:
            units.rgba["ch"][sx, sy] = cp
            units.rgba["fg"][sx, sy] = ftint

    # ---------------------------------------------------------------- aircraft (drawn at real wingspan scale)
    from .parked import DIMS as _AC_DIMS
    for ac in game.support.aircraft:
        x, y = int(ac.x), int(ac.y)
        ac_id = getattr(getattr(ac, "at", None), "id", None)
        span_m = _AC_DIMS[ac_id][0] if ac_id in _AC_DIMS else (
            20.0 if getattr(getattr(ac, "at", None), "role", "") in ("bomber", "heavybomber", "transport") else 11.5)
        ac_scale = max(4.2, min(10.5, span_m / 2.0))
        hdg_deg = math.degrees(math.atan2(ac.dy, ac.dx))
        if live:
            # between turns it flies on along its heading, so it crosses the field instead of hopping over it
            rec = an.planes.get(id(ac))
            if rec is None or rec[0] != (ac.x, ac.y):
                step = math.hypot(ac.x - rec[0][0], ac.y - rec[0][1]) if rec is not None else 0.0
                rec = an.planes[id(ac)] = [(ac.x, ac.y), clk, step if step < 14 else 0.0, an.n]
            rec[3] = an.n
            k_ = min(1.0, (clk - rec[1]) / 0.3)
            fxp, fyp = ac.x - ac.dx * rec[2] * (1.0 - k_), ac.y - ac.dy * rec[2] * (1.0 - k_)
            hit = ac.hp < ac.at.hp * 0.6 or ac.dead
            spin = (clk * 300.0 % 360.0) if ac.dead else 0.0                     # shot down: round and round, trailing smoke
            bank_ = 1.0 + (0.05 * math.sin(clk * 2.4 + id(ac) % 7) if full else 0.0)      # a wing dipping
            margin = int(ac_scale) + 2
            if -margin <= fxp - x0 < vw + margin and -margin <= fyp - y0 < vh + margin:
                L.put(TOP, bank.aircraft(ac.nation, 0), fxp - x0 - 0.5, fyp - y0 - 0.5,
                      (255, 255, 255, 255), hdg_deg + spin, ac_scale * bank_)
                if full:
                    L.put(TOP, bank.effect("disc", int(clk * 20) % 3),
                          fxp - x0 - 0.5 + ac.dx * ac_scale * 0.44, fyp - y0 - 0.5 + ac.dy * ac_scale * 0.44,
                          (230, 232, 236, 150), 0.0, max(0.7, ac_scale * 0.24))
                if hit and clk - rec[1] < 0.3 or (hit and full and int(clk * 8) % 2 == 0):
                    an.emit("column", wox + fxp, woy + fyp, int(clk * 8) + id(ac) % 97, scale=0.8)
            if -margin <= fxp + 2 - x0 < vw + margin and -margin <= fyp + 3 - y0 < vh + margin:
                L.put(RINGS, bank.aircraft(ac.nation, 0, shadow=True), fxp - x0 + 1.5, fyp - y0 + 2.5,
                      (255, 255, 255, 255), hdg_deg + spin, ac_scale * 0.92)
            continue
        margin = int(ac_scale) + 2
        if -margin <= x - x0 < vw + margin and -margin <= y - y0 < vh + margin:
            L.put(TOP, bank.aircraft(ac.nation, 0), x - x0, y - y0, (255, 255, 255, 255), hdg_deg, ac_scale)
        shx, shy = x + 2, y + 3
        if -margin <= shx - x0 < vw + margin and -margin <= shy - y0 < vh + margin:
            L.put(RINGS, bank.aircraft(ac.nation, 0, shadow=True), shx - x0, shy - y0,
                  (255, 255, 255, 255), hdg_deg, ac_scale * 0.92)
    if live and len(an.planes) > 24:
        an.planes = {k_: v_ for k_, v_ in an.planes.items() if v_[3] >= an.n - 2}

    # ---------------------------------------------------------------- effects
    _precipitation(L, bank, game, cam, clk, wind)
    if live:
        # what the turn's shots and shells look like, the country stirring, men going down: all of it cosmetic,
        # so a fault in it costs the frame nothing unless we're debugging (anim.STRICT)
        try:
            an.observe(game)
            if full and an.level == 0:
                _ambient(an, game, cam, clk, wind, t, vis, fmask_in, sx0, sy0, snowy)
            _deaths(L, bank, an, cam, m, clk, tint_at)
            _bailers(L, bank, an, cam, m, clk, m.climate)
            _chutes(L, bank, an, cam, m, clk)
            _flares(L, bank, an, game, cam, m, clk, wind, full)
            _fleet(L, bank, an, game, cam, m, clk, full)
            _shots(L, bank, an, cam, m, clk)
            _particles(L, bank, an, cam, m, clk, wind)
        except Exception:
            if anim.STRICT:
                raise
    else:
        # Static on-grid flare markers when animation is off (no loose off-grid sprites)
        for fl in (m.lights or ()):
            if len(fl) >= 4 and fl[3] > game.turn and fl[2] >= 18 and cam.on_screen(int(fl[0]), int(fl[1])):
                fx.rgba["ch"][int(fl[0]) - x0, int(fl[1]) - y0] = bank.effect("flash", 0)
                fx.rgba["fg"][int(fl[0]) - x0, int(fl[1]) - y0] = (255, 250, 215, 240)
    if ui is not None and ui.anim > 0:
        f = 4 - ui.anim
        for e in game.effects:
            k = e["kind"]
            if k == "tracer" and live:
                continue                         # (in flight as streaks: _shots)
            if k == "explosion" and live and e.get("r", 0) >= 1:
                continue                         # (flash, fireball, ring, clods and column: anim._blast)
            if k == "tracer":
                pts = tcod.los.bresenham((e["x0"], e["y0"]), (e["x1"], e["y1"]))
                n = len(pts)
                if n < 2:
                    continue
                head = int(min(n - 1, (f + 1) * max(3, n // 3)))
                tail = max(1, head - (3 if not e["mg"] else 5))
                cp = bank.effect("rocket" if e.get("rocket") else "tracer")
                for i in range(tail, head + 1):
                    x, y = int(pts[i][0]), int(pts[i][1])
                    if cam.on_screen(x, y) and m.in_bounds(x, y) and m.visible[x, y]:
                        fx.rgba["ch"][x - x0, y - y0] = cp
                        if live:                 # bright at the head, fading down the tail
                            fx.rgba["fg"][x - x0, y - y0, 3] = 110 + 145 * (i - tail + 1) // (head - tail + 1)
            elif k == "flash" and f <= 1:
                if cam.on_screen(e["x"], e["y"]) and m.in_bounds(e["x"], e["y"]):
                    fx.rgba["ch"][e["x"] - x0, e["y"] - y0] = bank.effect("flash")
            elif k == "explosion":
                r = e["r"]
                cx, cy = e["x"], e["y"]
                rr = min(r, f + 1) if r else 0
                for dx in range(-rr, rr + 1):
                    for dy in range(-rr, rr + 1):
                        dd = math.hypot(dx, dy)
                        if dd > rr + 0.3:
                            continue
                        x, y = cx + dx, cy + dy
                        if cam.on_screen(x, y) and m.in_bounds(x, y) and m.visible[x, y]:
                            fx.rgba["ch"][x - x0, y - y0] = bank.effect("explosion", min(3, int(dd) + f // 2))
            elif k == "splash":
                if cam.on_screen(e["x"], e["y"]) and m.in_bounds(e["x"], e["y"]):
                    fx.rgba["ch"][e["x"] - x0, e["y"] - y0] = bank.effect("splash")
            elif k == "flame":
                for i, (x, y) in enumerate(e["pts"][: f * 3 + 3]):
                    if cam.on_screen(x, y) and m.in_bounds(x, y) and m.visible[x, y]:
                        fx.rgba["ch"][x - x0, y - y0] = bank.effect("flame")
            elif k == "throw":
                pts = tcod.los.bresenham((e["x0"], e["y0"]), (e["x1"], e["y1"]))
                n = len(pts)
                i = min(n - 1, int((f + 1) * n / 3))
                x, y = int(pts[i][0]), int(pts[i][1])
                if cam.on_screen(x, y) and m.in_bounds(x, y) and m.visible[x, y]:
                    fx.rgba["ch"][x - x0, y - y0] = bank.item("grenade")

    # ---------------------------------------------------------------- the last order, still pencilled on the ground
    given = ui.plan_given() if ui is not None and order_plan is None and hasattr(ui, "plan_given") and \
        getattr(ui, "mode", None) == "normal" else None
    if given is not None:
        from . import planview
        for mx, my, sign, col, al in planview.marks(dict(given, other=None), clk):
            if cam.on_screen(mx, my) and not fx.rgba["ch"][mx - x0, my - y0]:
                fx.rgba["ch"][mx - x0, my - y0] = bank.ring("dot" if sign == "dot" else sign)
                fx.rgba["fg"][mx - x0, my - y0] = col + (al * 2 // 5,)

    # ---------------------------------------------------------------- cursor, target line, destination
    if ui is not None:
        if ui.mode != "normal" and ui.cursor is not None:
            cx, cy = ui.cursor
            if order_plan is not None:
                # the order as it will be carried out (maneuver.py), not a line from where you stand
                from . import planview
                for mx, my, sign, col, al in planview.marks(order_plan, clk):
                    if cam.on_screen(mx, my):
                        fx.rgba["ch"][mx - x0, my - y0] = bank.ring("dot" if sign == "dot" else sign)
                        fx.rgba["fg"][mx - x0, my - y0] = col + (al,)
                        if al >= 230 and sign == "dot" and 0 <= mx - S[0].start < w and 0 <= my - S[1].start < h:
                            # (the way itself, laid on the ground as a ribbon in its colour)
                            deco.rgba["bg"][ox + mx - S[0].start, oy + my - S[1].start] = col + (120,)
            elif ui.mode in ("target", "throw", "radio_target", "order_target", "flare_target", "overwatch_target"):
                pox, poy = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
                eff_rng = None
                if ui.mode == "target":
                    if p.vehicle is not None and p.vehicle.mount is not None:
                        eff_rng = 36 if (ui.pending or {}).get("mg") else p.vehicle.mount.rng
                    elif p.weapon is not None and p.weapon.t.kind == "gun":
                        eff_rng = p.weapon.t.rng
                pts = tcod.los.bresenham((pox, poy), (cx, cy))
                blocked = False
                high_sight = m.high() if (pz > 0 or p.vehicle is not None) else m.see
                own_b = m.building_at(p.x, p.y, pz)[0] if (pz != 0 and p.vehicle is None and m.building_at(p.x, p.y, pz) is not None) else None
                from . import floors as _FL
                for i in range(1, len(pts) - 1):
                    x, y = int(pts[i][0]), int(pts[i][1])
                    if not m.in_bounds(x, y):
                        break
                    if own_b is not None and _FL.inside(own_b, x, y):
                        if not _FL.see_through(m, x, y, pz) or m.smoke[x, y] >= 1.5:
                            blocked = True
                    elif pz < 0 or not high_sight[x, y]:
                        blocked = True
                    ff = False
                    if ui.mode == "target" and not blocked:
                        fo = game.actor_at(x, y, pz) or (game.actor_at(x, y, 0) if pz > 0 else None)
                        fv = game.vehicle_at.get((x, y))
                        if (fo is not None and fo is not p and fo.alive and (fo.side == p.side or fo.ai.get("civilian"))
                                and player_can_see_actor(game, fo)) or \
                                (fv is not None and fv is not p.vehicle and not fv.dead and fv.side == p.side and m.visible[x, y]):
                            ff = True
                    far_r = bool(eff_rng is not None and math.hypot(x - pox, y - poy) > eff_rng)
                    if cam.on_screen(x, y):
                        fx.rgba["ch"][x - x0, y - y0] = bank.ring("bracket" if ff else "dot")
                        fx.rgba["fg"][x - x0, y - y0] = (
                            (255, 80, 60, 240) if ff else (230, 70, 60, 200) if blocked else
                            (130, 225, 240, 175) if ui.mode == "overwatch_target" else
                            (215, 130, 65, 150) if far_r else (240, 230, 120, 170))
                # Wall-aware blast / smoke / flame / backblast / overwatch sector preview
                from . import tactical_preview as _TP
                prev = _TP.cursor_preview(game, ui)
                if prev and prev.get("cells"):
                    _WASH = {
                        "blast": (235, 85, 50, 95),
                        "flame": (250, 145, 40, 105),
                        "smoke": (175, 190, 205, 85),
                        "backblast": (245, 130, 45, 115),
                        "danger": (255, 50, 45, 155),
                        "land": (250, 205, 80, 125),
                        "watch": (110, 210, 235, 62),
                    }
                    for px_, py_, kind in prev["cells"]:
                        if 0 <= px_ - S[0].start < w and 0 <= py_ - S[1].start < h:
                            wc = _WASH.get(kind)
                            if wc is not None:
                                deco.rgba["bg"][ox + px_ - S[0].start, oy + py_ - S[1].start] = wc
                        if cam.on_screen(px_, py_):
                            if kind == "danger":
                                fx.rgba["ch"][px_ - x0, py_ - y0] = bank.ring("bracket")
                                fx.rgba["fg"][px_ - x0, py_ - y0] = (255, 70, 55, 250)
                            elif kind == "land":
                                fx.rgba["ch"][px_ - x0, py_ - y0] = bank.ring("cursor")
                                fx.rgba["fg"][px_ - x0, py_ - y0] = (255, 210, 95, 240)
                            elif kind == "watch" and not fx.rgba["ch"][px_ - x0, py_ - y0]:
                                fx.rgba["ch"][px_ - x0, py_ - y0] = bank.ring("dot")
                                fx.rgba["fg"][px_ - x0, py_ - y0] = (130, 220, 240, 155)
            if cam.on_screen(cx, cy):
                fx.rgba["ch"][cx - x0, cy - y0] = bank.ring("cursor")
                fx.rgba["fg"][cx - x0, cy - y0] = (255, 255, 255, 255)
        if (game.__dict__.get("_prefs") or {}).get("tactical_cues", True) and game.__dict__.get("domain", "land") == "land":
            # Last-seen enemy memory ghosts in Sprite and Wargame Counters modes (fading silhouette ring)
            from . import tactical_preview as _TP
            for gh in _TP.last_seen_ghosts(game):
                gx, gy, gz = gh["x"], gh["y"], gh["z"]
                if gz != vz or not cam.on_screen(gx, gy):
                    continue
                if m.in_bounds(gx, gy) and m.visible[gx, gy]:
                    continue
                qx, qy = gx - x0, gy - y0
                if 0 <= qx < vw and 0 <= qy < vh and not rings.rgba["ch"][qx, qy]:
                    fade = max(0.35, 1.0 - gh["age"] / max(1.0, float(gh["max_age"])))
                    rings.rgba["ch"][qx, qy] = bank.ring("ghost_veh" if gh["kind"] == "vehicle" else "ghost")
                    rings.rgba["fg"][qx, qy] = (230, 105, 85, int(185 * fade))
        if ui.mode == "normal" and (game.__dict__.get("_prefs") or {}).get("tactical_cues", True):
            # Active overwatch lane subtle wash in sprite/counters mode
            from . import overwatch as _OW, tactical_preview as _TP
            ow = _OW.active(p)
            if ow is not None and game.__dict__.get("domain", "land") == "land":
                opx, opy = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
                for wx_, wy_ in _TP.watch_sector_cells(game, opx, opy, ow["x"], ow["y"], ow["rng"], z=pz):
                    if 0 <= wx_ - S[0].start < w and 0 <= wy_ - S[1].start < h:
                        deco.rgba["bg"][ox + wx_ - S[0].start, oy + wy_ - S[1].start] = (105, 205, 230, 48)
        dest = getattr(ui, "travel_dest", None)
        if dest is not None and cam.on_screen(*dest):
            fx.rgba["ch"][dest[0] - x0, dest[1] - y0] = bank.ring("bracket")
            fx.rgba["fg"][dest[0] - x0, dest[1] - y0] = (255, 255, 120, 220)
        hv = getattr(ui, "hover", None)
        if hv is not None and ui.mode == "normal" and cam.on_screen(*hv) and not ui.popups \
                and not getattr(ui, "hover_quiet", False):
            if getattr(ui, "hover_looking", lambda: False)():
                fx.rgba["ch"][hv[0] - x0, hv[1] - y0] = bank.ring("cursor")
                fx.rgba["fg"][hv[0] - x0, hv[1] - y0] = (255, 255, 255, 200)
            fx.rgba["ch"][hv[0] - x0, hv[1] - y0] = fx.rgba["ch"][hv[0] - x0, hv[1] - y0] or bank.ring("bracket")
            if fx.rgba["ch"][hv[0] - x0, hv[1] - y0] == bank.ring("bracket"):
                fx.rgba["fg"][hv[0] - x0, hv[1] - y0] = (255, 255, 255, 110)

    # ---------------------------------------------------------------- condition filter
    apply_filter(filt, game, ui, an if full else None)
    return L


def _vehicle_hit(an, v, e, ccx, ccy, ca, sa, vlen, vwid, stage, wox, woy):
    """One hit from the damage model's record, shown where it struck: (turn, x, y, zone, outcome, kind, side, from)."""
    zone, outcome = e[3], e[4]
    src = e[7] if len(e) > 7 and e[7] else None
    seed = v.id * 31 + int(e[0]) * 7 + (hash(zone) & 255)
    along = {"hull_upper": 0.42, "hull_lower": 0.45, "hull_rear": -0.45, "engine_deck": -0.34, "bonnet": 0.4,
             "ramp": 0.46, "cab": 0.25, "body": -0.2, "shield": 0.3}.get(zone, 0.0)
    across = 0.0
    if zone in ("hull_side", "hull_side_lower", "running_gear", "turret_side"):
        sgn = 1.0 if (anim.jig(seed, 3) < 0.5) else -1.0
        if src is not None:                      # the side that faces whoever fired
            sgn = 1.0 if (-(src[0] + 0.5 - ccx) * sa + (src[1] + 0.5 - ccy) * ca) > 0 else -1.0
        across = sgn * (0.5 if zone != "turret_side" else 0.25)
        along = (anim.jig(seed, 4) - 0.5) * 0.6
    hx, hy = wox + ccx + ca * vlen * along - sa * vwid * across, woy + ccy + sa * vlen * along + ca * vwid * across
    # which way it came from: a bounce goes off the other way, at an angle
    ix, iy = (ccx - src[0] - 0.5, ccy - src[1] - 0.5) if src is not None else (ca, sa)
    d = math.hypot(ix, iy) or 1.0
    ix, iy = ix / d, iy / d
    if outcome in ("bounce", "ricochet"):
        turn_ = (1.0 if anim.jig(seed, 5) < 0.5 else -1.0) * (0.9 if outcome == "ricochet" else 2.2)
        rx, ry = ix * math.cos(turn_) - iy * math.sin(turn_), ix * math.sin(turn_) + iy * math.cos(turn_)
        an.emit("spark", hx, hy, seed, n=3)
        an.shots.append([hx, hy, hx + rx * 6.0, hy + ry * 6.0 - 1.5, an.t, 0.16, "shot"])     # the round, singing away
    elif outcome == "spall":
        an.emit("flash", hx, hy, seed, scale=0.35)
        an.emit("spark", hx, hy, seed, n=4)
    elif outcome == "pen":
        an.emit("flash", hx, hy, seed, scale=0.8)                  # in: the flash at the hole, and what comes out of it
        an.emit("fireball", hx, hy, seed, n=2, scale=0.6)
        an.emit("spark", hx, hy, seed, n=7)
        an.emit("smoke", hx, hy - 0.1, seed, delay=0.15)
    elif outcome == "gear":
        an.emit("clod", hx, hy, seed, n=4, scale=0.8)
        an.emit("spark", hx, hy, seed, n=3)
    elif outcome == "blast":
        an.emit("blastdust", hx, hy, seed)
    elif outcome == "boom":
        an.emit("flash", hx, hy, seed, scale=1.6)
        an.emit("cookoff", hx, hy, seed, n=14)
        an.emit("fireball", hx, hy, seed, n=6, scale=1.3)


def _craft(L, bank, an, v, tr, clk, full, ccx, ccy, ca, sa, vlen, vwid, x0, y0, wox, woy, cam, m):
    """A landing craft or a swimming tank, from what landing.py keeps on her (v.ai: lc, ramp, broached, dd)."""
    st = v.ai
    bowx, bowy = ccx + ca * vlen * 0.5, ccy + sa * vlen * 0.5
    ramp = st.get("ramp")
    if ramp is not None and ramp != tr.lc:
        if tr.lc is not None:
            tr.ramp_at = clk                      # the ramp goes down: a slap of spray either side of it
            for j in (-1, 1):
                an.emit("spout", wox + bowx - sa * 0.5 * j, woy + bowy + ca * 0.5 * j, v.id + j, n=5)
            an.emit("ripple", wox + bowx, woy + bowy, v.id, scale=1.8)
        tr.lc = ramp
    elif ramp is None and tr.lc is None:
        tr.lc = -1
    if ramp is not None and st.get("lc") not in ("run", "hold", "home") and cam.on_screen(int(bowx), int(bowy)):
        k = anim.ease((clk - tr.ramp_at) / 0.3, "out") if clk - tr.ramp_at < 0.3 else 1.0
        L.put(RINGS, bank.effect("ramp"), bowx - x0 - 0.5 + ca * 0.45 * k, bowy - y0 - 0.5 + sa * 0.45 * k,
              (150, 154, 150, 255), 90.0 - math.degrees(math.atan2(-sa, ca)), 0.5 + 0.5 * k)
    if st.get("broached") and full and int(clk * 2 + v.id) % 3 == 0 and clk - tr.puff_at > 0.4:
        tr.puff_at = clk                          # lying across the surf: the sea breaking over her
        an.emit("spout", wox + ccx - sa * vwid * 0.6, woy + ccy + ca * vwid * 0.6, v.id + an.n, n=3)
    if st.get("dd") and m.in_bounds(v.x, v.y) and T.WATER[m.t[v.x, v.y]] >= 2 and cam.on_screen(v.x, v.y):
        # a swimming tank: nothing of her but the canvas screen, a foot of freeboard, and a wake
        L.put(TOP, bank.effect("shock"), ccx - x0 - 0.5, ccy - y0 - 0.5, (176, 160, 118, 235), 0.0, max(vlen, vwid) * 0.8)
        L.put(TOP, bank.effect("puff"), ccx - x0 - 0.5, ccy - y0 - 0.5, (60, 100, 150, 150), 0.0, max(vlen, vwid) * 0.75)


def _bailers(L, bank, an, cam, m, clk, climate):
    """A crew getting out through the hatches and running for it - some of them alight."""
    if not an.bailers:
        return
    wox, woy = an.origin
    for d in an.bailers:
        age = clk - d["born"]
        for i in range(d["n"]):
            t0 = 0.12 * i
            k = (age - t0) / 0.8
            if not 0.0 <= k < 1.0:
                continue
            ang = (i - (d["n"] - 1) / 2) * 0.9 + math.pi / 2 * (1 if i % 2 else -1)
            dx, dy = d["ax"] * math.cos(ang) - d["ay"] * math.sin(ang), d["ax"] * math.sin(ang) + d["ay"] * math.cos(ang)
            x, y = d["wx"] + dx * 1.7 * anim.ease(k, "out") - wox, d["wy"] + dy * 1.7 * anim.ease(k, "out") - woy
            tx, ty = int(math.floor(x)), int(math.floor(y))
            if not (cam.on_screen(tx, ty) and m.in_bounds(tx, ty) and m.visible[tx, ty]):
                continue
            key = (d["nation"], climate, True, (d["seed"] + i) % 3, "tanker" if d["nation"] in ("ussr", "usa") else "cap",
                   "none", "none", "none", "none", "none", False, False, False, False, False, False, False, "stand",
                   1 if dx >= 0 else -1)
            key = animate(key, "flee", int(age * 12 + i) % 4)
            L.put(UNITS, bank.figure(key), x - cam.x0 - 0.5, y - cam.y0 - 0.5 - 0.25 * math.sin(min(1.0, k * 3) * math.pi) * (k < 0.34),
                  (255, 255, 255, int(255 * min(1.0, (1.0 - k) * 4))))
            if d["fire"] and i % 2 == 0 and int(age * 10) != int((age - 1 / 15) * 10):
                an.emit("flame", d["wx"] + dx * 1.7 * anim.ease(k, "out"), d["wy"] + dy * 1.7 * anim.ease(k, "out") - 0.2,
                        d["seed"] + i + int(age * 10), scale=0.6)


def _chutes(L, bank, an, cam, m, clk):
    """Parachutes: the canopy coming down the last few yards, swaying, and collapsing where he landed."""
    if not an.chutes:
        return
    wox, woy = an.origin
    cp = bank.effect("canopy")
    for wx, wy, born in an.chutes:
        k = (clk - born) / 1.4
        x, y = wx - wox, wy - woy
        if not 0.0 <= k < 1.0 or not (cam.on_screen(x, y) and m.in_bounds(x, y) and m.visible[x, y]):
            continue
        fall = 1.0 - anim.ease(min(1.0, k / 0.7), "in")           # 1 high up .. 0 down
        sway = 0.3 * math.sin(clk * 3.0 + wx) * fall
        size = (1.6 + 0.9 * fall) * (1.0 if k < 0.7 else 1.0 - 0.6 * (k - 0.7) / 0.3)
        L.put(FX, cp, x - cam.x0 + sway + 0.5 * fall, y - cam.y0 - 2.2 * fall, (232, 230, 214, int(240 * (1.0 if k < 0.8 else (1.0 - k) * 5))),
              20.0 * math.sin(clk * 2.0 + wy) * fall, size)
        L.put(RINGS, bank.effect("puff"), x - cam.x0 + 0.5 * fall, y - cam.y0 + 0.3, (0, 0, 0, int(70 * (1.0 - fall))), 0.0, 1.2 + fall)


def _particles(L, bank, an, cam, m, clk, wind):
    """Draw the pool: culled to the view and to what you can see, capped, and thinned by the governor."""
    got = an.parts.frame(clk, wind, an.level)
    if got is None:
        return
    kd, x, y, size, alpha, rgb, layer, fr = got
    wox, woy = an.origin
    lx, ly = x - wox, y - woy
    tx, ty = np.floor(lx).astype(np.int32), np.floor(ly).astype(np.int32)
    ok = (tx >= cam.x0) & (tx < cam.x0 + cam.vw) & (ty >= cam.y0) & (ty < cam.y0 + cam.vh) & \
        (tx >= 0) & (ty >= 0) & (tx < m.w) & (ty < m.h)
    ok[ok] = m.visible[tx[ok], ty[ok]]
    cps = bank.__dict__.get("_fx_cps")
    if cps is None:
        cps = bank.__dict__["_fx_cps"] = [[bank.effect(anim.EFFECTS[k]["sprite"][0], f) for f in range(anim.EFFECTS[k]["sprite"][1])]
                                          for k in anim.KINDS]
    x0, y0 = cam.x0 + 0.5, cam.y0 + 0.5
    rgb = rgb.astype(np.int32)
    al = np.clip(alpha, 0, 255).astype(np.int32)
    for i in np.nonzero(ok)[0]:
        c = cps[kd[i]]
        L.put(int(layer[i]), c[fr[i] % len(c)], float(lx[i]) - x0, float(ly[i]) - y0,
              (int(rgb[i, 0]), int(rgb[i, 1]), int(rgb[i, 2]), int(al[i])), 0.0, float(size[i]))


def _shots(L, bank, an, cam, m, clk):
    """Tracers in flight: each a streak along its own line, a burst coming out at the gun's own rate."""
    if not an.shots:
        return
    wox, woy = an.origin
    cps = {"shot": bank.effect("bolt"), "mg": bank.effect("bolt"), "rocket": bank.effect("shell"), "bomb": bank.effect("shell"),
           "mag": bank.effect("chip")}
    cols = {"shot": (255, 236, 150, 255), "mg": (255, 226, 120, 255), "rocket": (255, 190, 90, 255), "bomb": (40, 40, 44, 255),
            "mag": (52, 52, 56, 255)}
    for wx0, wy0, wx1, wy1, t0, flight, kind in an.shots:
        k = (clk - t0) / flight
        if not 0.0 <= k < 1.0:
            continue
        hx, hy = wx0 + (wx1 - wx0) * k - wox, wy0 + (wy1 - wy0) * k - woy
        tx, ty = int(math.floor(hx)), int(math.floor(hy))
        if not (cam.on_screen(tx, ty) and m.in_bounds(tx, ty) and m.visible[tx, ty]):
            continue
        ang = math.degrees(math.atan2(wy1 - wy0, wx1 - wx0))
        if kind == "mag":                        # lobbed, not fired: up and over, turning as it goes
            L.put(FX, cps[kind], hx - cam.x0 - 0.5, hy - cam.y0 - 0.5 - 0.9 * math.sin(k * math.pi), cols[kind], k * 540.0, 0.24)
            continue
        L.put(FX, cps[kind], hx - cam.x0 - 0.5, hy - cam.y0 - 0.5, cols[kind], ang, 1.5 if kind in ("shot", "mg") else 0.8)


def _deaths(L, bank, an, cam, m, clk, tint_at):
    """A man going down, each in the way he was killed, before his body lies where the game put it."""
    if not an.deaths:
        return
    wox, woy = an.origin
    for d in an.deaths:
        x, y = d["wx"] - wox, d["wy"] - woy
        if not (cam.on_screen(x, y) and m.in_bounds(x, y) and m.visible[x, y]):
            continue
        k = (clk - d["born"]) / d["dur"]
        if not 0.0 <= k < 1.0:
            continue
        look, kind, face = d["look"], d["kind"], d["face"]
        stand = look[:17] + ("stand",) + look[18:]
        sx, sy = x - cam.x0, y - cam.y0
        ang, ox, oy, alpha, sc = 0.0, 0.0, 0.0, 255, 1.0
        if kind == "shot":                       # he folds where he stood
            key = animate(stand, "hit", 2 if d.get("head") else 0)
            ang = -face * 85.0 * anim.ease(k, "in")
            oy = 0.22 * anim.ease(k, "in")
        elif kind == "blast":                    # thrown, turning over, and dropped
            key = animate(stand, "hit", 0)
            away = -face * 0.9 * (1.0 - anim.ease(k, "out"))
            ox, oy = away, -1.1 * math.sin(k * math.pi) * 0.6
            ang = -face * 300.0 * anim.ease(k, "out")
        elif kind == "fire":                     # he runs a few steps alight before he goes down
            key = animate(stand, "flee", int(clk * 12) % 4) if k < 0.7 else animate(stand, "hit", 0)
            ox = face * 0.35 * math.sin(k * 9.0) * (1.0 - k)
            ang = -face * 85.0 * anim.ease((k - 0.7) / 0.3, "in") if k >= 0.7 else 0.0
        elif kind == "crushed":
            key = look[:17] + ("downed",) + look[18:]
            sc = 1.0 + 0.15 * (1.0 - k)
        else:                                    # drowned: an arm, the head, and then the water
            key = animate(stand, "swim", int(clk * 5) % 4)
            oy = 0.3 * k
            alpha = int(255 * (1.0 - anim.ease(k, "in")))
        cp = bank.figure(key if bank.has(("fig",) + key) or k > 0 else stand)
        c = tint_at(sx, sy)
        L.put(UNITS, cp, sx + ox, sy + oy, c[:3] + (alpha,), ang, sc)


def _ambient(an, game, cam, clk, wind, t, vis, fire, sx0, sy0, snowy):
    """The country stirring, four times a second: leaves and ash on the wind, snow snaking along the ground,
    rain ringing the puddles, mist on the water at first light, a fish rising, embers off whatever is burning,
    a dust devil.  All of it placed by a hash of the moment - never the game's dice - and only where you can see."""
    b = int(clk * 4.0)
    if b == an.bucket:
        return
    an.bucket = b
    m = game.map
    w, h = t.shape
    wox, woy = an.origin
    weather = game.weather
    windy = bool(wind[0] or wind[1])
    water_t, sway_t = _tables()

    def spot(j):
        ix, iy = int(anim.jig(b, j) * w), int(anim.jig(b, j + 50) * h)
        return ix, iy, wox + sx0 + ix + 0.5, woy + sy0 + iy + 0.5

    for j in range(3):
        ix, iy, wx, wy = spot(j)
        if not vis[ix, iy]:
            continue
        tid = int(t[ix, iy])
        key = T.DEFS[tid].key
        wat = bool(water_t[tid])
        if weather in ("rain", "storm"):
            if wat or not T.DIG[tid]:
                an.emit("rainring", wx, wy, b * 7 + j)                 # rain on water and on hard ground
        elif weather == "fog":
            an.emit("fog", wx, wy, b * 7 + j, vx=(wind[0] or 0.3) * 0.25, vy=wind[1] * 0.15)
        elif wat and j == 0:
            hour = game.now().hour
            if 4 <= hour < 8:
                an.emit("mist", wx, wy, b + j, vx=(wind[0] or 0.2) * 0.15)   # mist on the water at first light
            elif anim.jig(b, 31) < 0.12 and T.WATER[tid] >= 1:
                an.emit("fishring", wx, wy, b)
        if windy and sway_t[tid] >= 2 and key in ("tree", "palm", "bamboo") and not snowy:
            an.emit("leaf", wx, wy - 0.2, b * 3 + j, vx=wind[0] * 2.4, vy=wind[1] * 1.6 + 0.3)
        if snowy and windy and T.WALK[tid] and not T.FLOOR[tid] and not wat:
            an.emit("drift", wx, wy, b * 5 + j, vx=wind[0] * 2.6, vy=wind[1] * 1.6)   # snow snaking along the ground
        if key in ("road", "cobble", "street", "pavement") and windy and anim.jig(b, 40 + j) < 0.05:
            an.emit("paper", wx, wy, b + j, vx=wind[0] * 2.0, vy=wind[1] * 1.4)
        if key == "chimney":
            an.emit("column", wx, wy - 0.4, b + j, scale=0.8)
    if m.climate == "desert" and weather not in ("sandstorm", "rain") and anim.jig(b, 60) < 0.012:
        ix, iy, wx, wy = spot(9)                                         # a dust devil wandering off downwind
        if vis[ix, iy] and T.WALK[int(t[ix, iy])]:
            for j in range(14):
                a_ = j * 0.9
                an.emit("devil", wx + j * 0.12 * (wind[0] or 1) + math.cos(a_) * 0.35, wy + math.sin(a_) * 0.2, b + j,
                        delay=j * 0.09)
    if fire is not None and fire.any():
        burning = np.argwhere(fire)
        for j in range(min(3, len(burning))):
            ix, iy = burning[int(anim.jig(b, 70 + j) * len(burning)) % len(burning)]
            wx, wy = wox + sx0 + ix + 0.5, woy + sy0 + iy + 0.5
            an.emit("ember", wx, wy - 0.1, b * 11 + j, vx=wind[0] * 0.6)
            if j == 0:
                an.emit("column", wx, wy - 0.3, b + j, scale=0.9)        # and its smoke stands over it
            if windy and j == 1:
                an.emit("ash", wx, wy - 0.4, b + j, vx=wind[0] * 1.6, vy=wind[1])
    # the dead draw flies, once the fighting has moved on
    if b % 4 == 0 and weather not in ("rain", "storm", "snow", "blizzard") and not snowy:
        k = 0
        for (x, y), items in m.items.items():
            if k >= 2:
                break
            if cam.on_screen(x, y) and m.visible[x, y] and any(i.t.kind == "corpse" for i in items) and \
                    anim.jig(b, x * 31 + y) < 0.25:
                an.emit("fly", wox + x + 0.5, woy + y + 0.4, b + x)
                if not game.effects and anim.jig(b // 4, x * 7 + y) < 0.3:
                    an.emit("crow", wox + x + 0.5, woy + y + 0.2, b + x)      # and, when it's quiet, the crows
                k += 1
    fold = T.ID.get("sheepfold")
    if fold is not None and b % 8 == 0:
        pens = np.argwhere((t == fold) & vis)
        for j in range(min(2, len(pens))):
            ix, iy = pens[int(anim.jig(b, 90 + j) * len(pens)) % len(pens)]
            an.emit("sheep", wox + sx0 + ix + 0.5, woy + sy0 + iy + 0.5, b + j)



def _flares(L, bank, an, game, cam, m, clk, wind, full):
    """A flare hanging on its parachute over the ground it lights (map.lights: x, y, radius, until), drifting
    downwind and sinking as it burns out, dropping sparks."""
    lights = m.__dict__.get("lights") or ()
    for i, li in enumerate(lights):
        if len(li) < 4 or li[2] < 8 or li[3] <= game.turn:
            continue
        x, y = int(li[0]), int(li[1])
        if not (m.in_bounds(x, y) and m.visible[x, y]):
            continue
        left = min(1.0, (li[3] - game.turn) / 70.0)
        sway = (0.35 * math.sin(clk * 1.1 + i * 2.0) if full else 0.0) + wind[0] * 0.6 * (1.0 - left)
        fx_, fy_ = x + 0.5 + sway, y + 0.5 - 1.2 - 2.2 * left
        if cam.on_screen(int(fx_), int(fy_)) or cam.on_screen(x, y):
            L.put(FX, bank.effect("flare", int(clk * 9) % 2 if full else 0), fx_ - cam.x0 - 0.5, fy_ - cam.y0 - 0.5,
                  (255, 250, 226, 255), 0.0, 1.1 + (0.15 * math.sin(clk * 17.0) if full else 0.0))
            L.put(FX, bank.effect("canopy"), fx_ - cam.x0 - 0.5, fy_ - cam.y0 - 1.0, (210, 208, 196, 150), 0.0, 0.45)
            beat = int(clk * 5)
            if full and beat != an.__dict__.get("_flare_beat"):
                an.emit("ember", an.origin[0] + fx_, an.origin[1] + fy_, beat + i)
                an.emit("gunsmoke", an.origin[0] + fx_, an.origin[1] + fy_ - 0.3, beat + i)
    if full and lights:
        an.__dict__["_flare_beat"] = int(clk * 5)


def _fleet(L, bank, an, game, cam, m, clk, full):
    """The bombarding ships, far out beyond the frame: grey shapes along the seaward edge of what you can see,
    a flash and a ring of smoke from each as her battery fires (the fire missions' own rounds counting down)."""
    land = game.__dict__.get("landing")
    if land is None or not getattr(land, "ships", None):
        return
    from .landing import SEAWARD
    sx, sy = SEAWARD.get(land.edge, (0, 1))
    vw, vh = cam.vw, cam.vh
    # only when the edge of the view on that side is open sea you can see
    ex, ey = (vw - 2 if sx > 0 else 1 if sx < 0 else vw // 2), (vh - 2 if sy > 0 else 1 if sy < 0 else vh // 2)
    wx_, wy_ = cam.x0 + ex, cam.y0 + ey
    if not (m.in_bounds(wx_, wy_) and T.WATER[m.t[wx_, wy_]] >= 2 and m.explored[wx_, wy_]):
        return
    ships = [s_ for s_ in land.ships if getattr(s_, "alive", True)][:8]
    firing = {}
    try:
        for b in game.support.fires.batteries:
            sh = getattr(b, "ship", None)
            if sh is None:
                continue
            rec = an.guns.get(id(b))
            ammo = getattr(b, "ammo", 0)
            if rec is None:
                rec = an.guns[id(b)] = [ammo, -9.0]
            if ammo < rec[0]:
                rec[1] = clk                      # she has just fired
            rec[0] = ammo
            firing[id(sh)] = max(firing.get(id(sh), -9.0), rec[1])
    except Exception:
        if anim.STRICT:
            raise
    n = len(ships)
    for i, sh in enumerate(ships):
        f = (i + 0.5) / n
        px, py = ((ex, 1 + f * (vh - 3)) if sx else (1 + f * (vw - 3), ey))
        bob = 0.04 * math.sin(clk * 0.8 + i) if full else 0.0
        big = 1.5 if getattr(sh, "cls", "") in ("BB", "CA", "battleship", "cruiser") else 1.1
        L.put(SMOKE, bank.effect("ship"), px - 0.5, py - 0.5 + bob, (92, 100, 110, 215), 0.0, big)
        since = clk - firing.get(id(sh), -9.0)
        if 0.0 <= since < 0.16:
            L.put(FX, bank.effect("glow"), px - 0.5 - 0.4 * (sx or 0.4), py - 0.7 + bob, (255, 226, 150, 255), 0.0, 0.9)
        if 0.0 <= since < 1.6 and full:
            L.put(SMOKE, bank.effect("shock"), px - 0.5 - (0.4 + since * 0.5) * (sx or 0.4), py - 0.8 + bob - since * 0.2,
                  (190, 184, 170, int(170 * (1.0 - since / 1.6))), 0.0, 0.4 + since * 0.7)
        if getattr(sh, "fires", 0) and full and int(clk * 2 + i) % 2 == 0:
            L.put(SMOKE, bank.effect("puff"), px - 0.5, py - 1.1 + bob, (50, 48, 48, 150), 0.0, 0.8)


def _precipitation(L, bank, game, cam, clk, wind):
    """Rain coming down slantwise with the wind, snow drifting, a sandstorm streaming across: each drop keeps
    its own place and falls from it (a hash of its number, never the game's dice).  With animation off they
    hang where they are, as in a photograph."""
    kind = game.weather
    if kind not in ("rain", "storm", "snow", "blizzard", "sandstorm"):
        return
    if game.__dict__.get("domain") == "aboard":
        from .weather import sheltered
        if sheltered(game, game.player):
            return
    m = game.map
    vw, vh, x0, y0 = cam.vw, cam.vh, cam.x0, cam.y0
    inten = (game.__dict__.get("weather_state") or {}).get("intensity", .7)
    n = int(vw * vh * .03 * inten)
    wx, wy = wind
    snow = kind in ("snow", "blizzard")
    if snow:
        vx, vy = (wx * 1.0, 2.0) if kind == "snow" else ((wx or 1) * 7.0, 3.2)
        cps = (bank.effect("flake", 0), bank.effect("flake", 1))
    elif kind == "sandstorm":
        vx, vy = (wx or 1) * 11.0, wy * 2.5
        cps = (bank.effect("dust", 0),)
    else:
        vx, vy = wx * (4.0 if kind == "rain" else 7.0), 15.0 if kind == "rain" else 19.0
        cps = (bank.effect("streak", 0 if wx > 0 else 1 if wx < 0 else 2),)
    soldier_at, vehicle_at = game.soldier_at, game.vehicle_at
    for i in range(n):
        sp = 0.75 + 0.5 * anim.jig(i, 3)
        x = (anim.jig(i, 1) * vw + vx * sp * clk - x0) % vw
        y = (anim.jig(i, 2) * vh + vy * sp * clk - y0) % vh
        if snow:
            x = (x + 0.35 * math.sin(clk * 1.3 + i)) % vw
        tx, ty = int(x) + x0, int(y) + y0
        if m.in_bounds(tx, ty) and m.visible[tx, ty] and not T.FLOOR[m.t[tx, ty]] and \
                (tx, ty) not in soldier_at and (tx, ty) not in vehicle_at:
            L.put(FX, cps[i % len(cps)], x - 0.5, y - 0.5, (255, 255, 255, 190), 0.0,
                  (0.45 + 0.3 * anim.jig(i, 4)) if snow else 0.9)


def apply_filter(filt, game, ui, an=None):
    """What your own state does to the view.  an (full animation only) adds what moves: the pulse in your
    ears when you're pinned or bleeding, the white of a shell landing close and the grey ringing after it,
    lightning."""
    p = game.player
    vw, vh = filt.width, filt.height
    a = np.zeros((vw, vh), np.float32)
    col = np.zeros((vw, vh, 3), np.float32)
    sup = p.suppression / 100.0
    if sup > 0.2:
        xs = (np.arange(vw) - vw / 2) / (vw / 2)
        ys = (np.arange(vh) - vh / 2) / (vh / 2)
        r = np.sqrt(xs[:, None] ** 2 + ys[None, :] ** 2)
        inner = 1.05 - sup * 0.8
        a = np.maximum(a, np.clip((r - inner) * 2.2 * sup, 0, 0.85))
    lost = max(0.0, (4600 - p.body.blood) / 2200)
    if lost > 0:
        g = min(0.6, lost * 0.7)
        a2 = np.full((vw, vh), g, np.float32)
        col = col * (a[..., None] / np.maximum(a + a2, 1e-6)[..., None]) + \
            np.array([90, 90, 90], np.float32) * (a2 / np.maximum(a + a2, 1e-6))[..., None]
        a = np.clip(a + a2 * (1 - a), 0, 1)
    if ui is not None and getattr(ui, "flash_red", False):
        a = np.clip(a + 0.3, 0, 1)
        col = col * 0.4 + np.array([150, 0, 0], np.float32) * 0.6
    if an is not None:
        clk = an.t
        if a.max() > 0:
            beat = max(0.0, math.sin(clk * 9.4)) ** 3            # your pulse: about ninety to the minute
            a = a * (0.84 + 0.16 * beat)
        veil, white = 0.0, 0.0
        age = clk - an.jolt[0]
        if 0.0 <= age < 0.12:
            white = 0.5 * an.jolt[1] * (1.0 - age / 0.12)        # a shell landing close: white
        elif 0.12 <= age < 1.9:
            veil = 0.22 * an.jolt[1] * (1.0 - (age - 0.12) / 1.78)      # and then the world gone grey and far off
        if game.weather == "storm" and getattr(game.map, "visible", None) is not None:
            sec = int(clk)
            if anim.jig(sec, 77) < 0.07:
                fl = clk - sec
                if fl < 0.1 or 0.2 <= fl < 0.26:
                    white = max(white, 0.34)                     # lightning: the whole field, for an instant
        for amt, c in ((veil, (150, 150, 150)), (white, (255, 255, 255))):
            if amt > 0:
                col = (col * a[..., None] * (1 - amt) + np.array(c, np.float32) * amt) / np.maximum(a * (1 - amt) + amt, 1e-6)[..., None]
                a = np.clip(a * (1 - amt) + amt, 0, 1)
    if a.max() > 0:
        filt.rgba["bg"][..., :3] = np.clip(col, 0, 255).astype(np.uint8)
        filt.rgba["bg"][..., 3] = np.clip(a * 255, 0, 255).astype(np.uint8)
