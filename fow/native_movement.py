"""One native neighborhood query; Python owns actors, mutations and random draws."""
import numpy as np
from . import native, tiles as T
from .constants import BIG

NEIGHBOURS = ((-1, -1), (0, -1), (1, -1), (-1, 0), (0, 0), (1, 0), (-1, 1), (0, 1), (1, 1))
_OFFSETS = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 0), (0, 1), (1, -1), (1, 0), (1, 1))
_NO_MINES = (False,) * 9
_INF = float("inf")


def field(value):
    if isinstance(value, np.ndarray) and value.dtype == np.int32 and value.ndim == 2:
        return value
    return getattr(value, '_field', None)


def choose(game, a, maps, exp, exposure_w, cohesion, spread, stay_bias,
           avoid_fire, mates, keep_range, swap_cost, unit, crowd=True):
    core = native.core
    if core is None:
        return False, None
    fn_idx = getattr(core, "step_scores_indexed", None)
    fn_plain = getattr(core, "step_scores", None)
    if fn_plain is None:
        return False, None
    live = []
    for mp, weight in maps:
        if mp is None or not weight:
            continue
        compiled = field(mp)
        if compiled is None:
            return False, None
        live.append((compiled, weight))
    keep = None
    if keep_range is not None and keep_range[0] is not None:
        compiled = field(keep_range[0])
        if compiled is None:
            return False, None
        keep = (compiled, keep_range[1], keep_range[2])
    gd = game.__dict__
    gm = game.map
    known = gm.mines
    ax, ay, side = a.x, a.y, a.side
    if known:
        mines_get = known.get
        mines = [((mn := mines_get((ax + dx, ay + dy))) is not None and side in mn.known) for dx, dy in _OFFSETS]
    else:
        mines = None
    if gd.get("_arr_turn") != game.turn:
        game.actor_array()
    index = gd.get("_native_near")
    slot = gd.get("_arr_index", {}).get(a.id, -1)
    # (a man the roster snapshot doesn't hold yet - out of a vehicle this second - asks the plain way: the
    # native index takes an unsigned slot, and -1 was an OverflowError that froze him where he stood)
    if index is not None and slot >= 0 and fn_idx is not None:
        va = game.vehicle_at
        vver = (id(index), gd.get("_veh_at_ver", 0), len(va))
        if gd.get("_native_veh_sync") != vver:
            index.set_vehicles(list(va))
            gd["_native_veh_sync"] = vver
        scores = fn_idx(index, 0 if side == "allies" else 1, slot, bool(crowd),
                        gm.t, gm.fire, T.WALK, T.DOOR, T.WATER,
                        ax, ay, mines, live, exp, exposure_w, cohesion, spread, stay_bias,
                        avoid_fire, keep, swap_cost, unit, BIG)
    else:
        sa, va = game.soldier_at, game.vehicle_at
        if index is not None and slot >= 0 and hasattr(index, "context_cached"):
            vver = (id(index), gd.get("_veh_at_ver", 0), len(va))
            if gd.get("_native_veh_sync") != vver:
                index.set_vehicles(list(va))
                gd["_native_veh_sync"] = vver
            occupancy, mates = index.context_cached(ax, ay, 0 if side == "allies" else 1, slot, bool(crowd))
        elif index is not None and hasattr(index, "context") and slot >= 0:
            occupancy, mates = index.context(ax, ay, 0 if side == "allies" else 1, list(va), slot)
            if not crowd:
                mates = []
        else:
            sa_get = sa.get
            vehicles = bool(va)
            occupancy = []
            for dx, dy in _OFFSETS:
                point = (ax + dx, ay + dy)
                other = sa_get(point)
                occupancy.append(-1 if (vehicles and point in va) or (other is not None and
                                 (other.side != side or other.is_player or other.downed))
                                 else 1 if other is not None else 0)
            mates = [(o.x, o.y) for o in game.near(ax, ay, 2, side) if o is not a] if crowd else None
        scores = fn_plain(gm.t, gm.fire, T.WALK, T.DOOR, T.WATER,
            ax, ay, occupancy, mines if mines is not None else _NO_MINES, live, exp, exposure_w, cohesion, spread, stay_bias,
            avoid_fire, mates or [], keep, swap_cost, unit, BIG)
    best, best_score = None, None
    random = game.rng.random
    if scores and isinstance(scores[0], tuple):       # (an extension from before the flat score vector)
        for dx, dy, score in scores:
            score += random() * .5
            if best_score is None or score < best_score:
                best, best_score = (dx, dy), score
    else:
        for i, score in enumerate(scores):
            if score == _INF:
                continue
            score += random() * .5
            if best_score is None or score < best_score:
                best, best_score = _OFFSETS[i], score
    return True, None if best == (0, 0) else best
