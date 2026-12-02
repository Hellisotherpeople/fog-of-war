"""The berth a navy or air career starts in: which ship, which aircraft, which station.

The creator lists from here and the start (scenarios._launch_service) asks the same questions of the
same tables, so a ship or an aircraft that is offered is one the game will put you in.  Nothing here
is new content: the ships are data/ships.py, the hulls shipyard.SPEC, the posts the slots the
shipyard builds, the aircraft data/vehicles.py, the seats aboard.PLANE, the missions skysea_missions.
"""
from __future__ import annotations

import random

from .data.ships import CLASS_NAME, SHIPS, available
from .data.vehicles import AIRCRAFT

# the lists, in the order a navy thinks of them
SHIP_GROUPS = [("cv", "Fleet carriers"), ("cve", "Escort carriers"), ("bb", "Battleships"), ("ca", "Heavy cruisers"),
               ("cl", "Light cruisers"), ("dd", "Destroyers"), ("de", "Escorts"), ("ss", "Submarines"),
               ("pt", "Torpedo boats"), ("ap", "Transports"), ("lst", "Landing ships")]
AIR_GROUPS = [("fighter", "Fighters"), ("fighterbomber", "Fighter-bombers"), ("attacker", "Ground attack"),
              ("divebomber", "Dive bombers"), ("torpedo", "Torpedo bombers"), ("bomber", "Medium bombers"),
              ("heavybomber", "Heavy bombers"), ("nightbomber", "Night bombers"), ("transport", "Transports")]
AIR_WORD = {"fighter": "fighter", "fighterbomber": "fighter-bomber", "attacker": "ground-attack aircraft",
            "divebomber": "dive bomber", "torpedo": "torpedo bomber", "bomber": "medium bomber",
            "heavybomber": "heavy bomber", "nightbomber": "night bomber", "transport": "transport"}
# the hulls a command goes with (the start keeps to these)
ROLE_HULLS = {"sub_commander": ("ss",), "admiral": ("cv", "bb", "ca")}
ROLE_HULL_WHY = {"sub_commander": "A submarine commander's boat is a submarine.",
                 "admiral": "An admiral flies his flag in a carrier, a battleship or a heavy cruiser."}
# the places a man can be posted (berths, messes and the galley are where he goes off watch)
POSTS = ("bridge", "air_ops", "cic", "radio", "lookout", "gun", "torpedo", "depth_charge", "plane_handler",
         "hangar_crew", "dc", "magazine", "engine")
PILOTS = ("fighter_pilot", "bomber_pilot", "pilot")


def title(text: str) -> str:
    """'Carrier battle' from 'Carrier battle: find their carriers...'."""
    return text.split(":")[0]


# ====================================================================== the navy
def ship_missions(cls) -> list[str]:
    """The opening missions a hull of this class is sent on."""
    from .naval import FOLLOW_UP
    from .skysea_missions import SEA_MISSIONS, SEA_WANT
    return [k for k in SEA_MISSIONS if cls in SEA_WANT[k] or k in FOLLOW_UP.get(cls, ())]


def ship_why_not(st, kind=None, role=None) -> str | None:
    """Why this ship cannot be the one, or None if she can."""
    from .skysea_missions import SEA_MISSIONS
    word = CLASS_NAME.get(st["cls"], "ship")
    ms = ship_missions(st["cls"])
    if not ms:
        return f"No opening mission is given to {a(word)}."
    if role in ROLE_HULLS and st["cls"] not in ROLE_HULLS[role]:
        return ROLE_HULL_WHY[role]
    if kind and kind not in ms:
        return f"Not sent on {a(title(SEA_MISSIONS[kind]).lower())}: {a(word)} sails on " + \
            _and([title(SEA_MISSIONS[k]).lower() for k in ms]) + "."
    return None


def ships(nation, year) -> list[dict]:
    """Her navy's ships in service that year, grouped as the lists are."""
    order = [c for c, _ in SHIP_GROUPS]
    return sorted(available(nation, year), key=lambda s: (order.index(s["cls"]) if s["cls"] in order else 99,
                                                           -s["freq"], s["name"]))


def ship_names(nation, cls) -> list[str]:
    from .skysea_missions import SHIP_NAMES
    return list(SHIP_NAMES.get(nation, {}).get(cls, []))


_POSTS = {}


def ship_posts(sid, nation=None) -> list[tuple[str, int, list]]:
    """[(kind, men, decks)] for the posts the shipyard builds into her (the same build you walk about in)."""
    key = (sid, nation)
    if key not in _POSTS:
        from . import shipyard as SY
        from .skysea import Ship
        keep = Ship._next                       # (a look at the plans is not a ship launched)
        try:
            s = Ship(sid, "allies", nation or SHIPS[sid]["nations"][0], 0, 0, 0, rng=random.Random(1))
            dks, order, _fr = SY.build(s, random.Random(1))
        finally:
            Ship._next = keep
        n, on = {}, {}
        for name in order:
            for sl in dks[name].slots:
                n[sl["kind"]] = n.get(sl["kind"], 0) + 1
                if name not in on.setdefault(sl["kind"], []):
                    on[sl["kind"]].append(name)
        _POSTS[key] = [(k, n[k], on[k]) for k in POSTS if k in n]
    return _POSTS[key]


def post_name(kind) -> str:
    from .shipboard import KIND_SQUAD
    return KIND_SQUAD.get(kind, kind.replace("_", " ").title())


def _posts_of(role) -> set:
    from .shipboard import BATTLE_PREF, KIND_ROLE, WATCH_PREF
    out = set(BATTLE_PREF.get(role, ())) | set(WATCH_PREF.get(role, ())) | {k for k, r in KIND_ROLE.items() if r == role}
    if role == "petty_officer":                 # a senior rating has done every job a seaman does
        out |= _posts_of("sailor")
    return out & set(POSTS)


def post_why_not(role, kind) -> str | None:
    if role in (None, "default", "random") or kind in _posts_of(role):
        return None
    from .data.roles import ROLES
    who = [ROLES[r]["name"].lower() for r in navy_roles() if kind in _posts_of(r)]
    return f"Not a post for {a(ROLES[role]['name'].lower())}" + (f": it is manned by {a(_or(who))}." if who else ".")


def navy_roles():
    from .data.roles import SERVICE_ROLES
    return SERVICE_ROLES["navy"]


def role_for_post(kind) -> str | None:
    """The most junior rate that stands this post."""
    return next((r for r in navy_roles() if kind in _posts_of(r)), None)


_REACH = {}


def sea_reach(th) -> str:
    """Is there open water a ship could work in near this battle: 'yes', 'no', or 'some' of the front."""
    if th is None:
        return "yes"
    if th.get("id") not in _REACH:
        _REACH[th.get("id")] = _sea_reach(th)
    return _REACH[th.get("id")]


def at_battle(service, berth, nation, th) -> bool:
    """Was this ship (or aircraft) type his nation's, in service, and within reach of this battle?"""
    from .data.theatres import theatre_year
    yr = theatre_year(th)
    if service == "navy":
        st = SHIPS.get(berth)
        return bool(st) and nation in st["nations"] and st["years"][0] <= yr < st["years"][1] and sea_reach(th) != "no"
    at = AIRCRAFT.get(berth)
    return at is not None and nation in at.nations and at.years[0] <= yr < at.years[1]


def _sea_reach(th) -> str:
    from .world import coast_sea, island_sea
    w, h = th["om_size"]
    tid = th.get("id", "")
    depth = {"N": lambda x, y: y, "S": lambda x, y: h - 1 - y, "W": lambda x, y: x, "E": lambda x, y: w - 1 - x}

    def sea(x, y):
        return any(f[0] == "sea" and depth[f[1]](x, y) < f[2] for f in th.get("features", [])) or \
            island_sea(tid, x, y) or coast_sea(tid, w, h, x, y)

    wet = {(x, y) for x in range(-8, w + 8) for y in range(-8, h + 8) if sea(x, y)}
    if not wet:
        return "no"
    near = sum(1 for x in range(w) for y in range(h)
               if any((x + dx, y + dy) in wet for dx in range(-8, 9) for dy in range(-8, 9)))
    return "yes" if near == w * h else "some" if near else "no"


def ports(theatre_id, side) -> list[str]:
    from .constants import ALLIES
    from .naval import BASES
    b = BASES.get(theatre_id)
    return list(b[0 if side == ALLIES else 1]) if b else []


def ship_figures(st, nation, year) -> list[tuple[str, str]]:
    """(label, value) rows for a ship, every number from her data."""
    from .shipyard import spec
    from .skysea import CARRIER_AIR, _latest
    sp = spec(st["cls"])
    rows = [("Type", CLASS_NAME.get(st["cls"], "ship").capitalize()),
            ("Length", f"{sp['L'] * 2} m, beam {sp.get('hullB', sp['B']) * 2} m"),
            ("Speed", f"{st['speed']} knots" + (f", {st['subspeed']} submerged" if st["subspeed"] else "")),
            ("Company", f"{st['crew']:,} men")]
    for lab, key in (("Main guns", "main"), ("Secondary", "sec")):
        g = st[key]
        if g:
            rows.append((lab, f"{g[1]} x {g[0]} mm, to {g[2] / 10:.0f} km"))
    aa = st["aa"]
    if aa and (aa[0] or aa[1]):
        rows.append(("AA", f"{aa[0]} light" + (f", {aa[1]} heavy" if aa[1] else "")))
    if st["torps"]:
        rows.append(("Torpedoes", f"{st['torps'][0]}, {st['torps'][2]} knots, to {st['torps'][1] / 10:.0f} km"))
    if st["dc"]:
        rows.append(("Depth charges", str(st["dc"])))
    if st["belt"] or st["deck"]:
        rows.append(("Armour", ", ".join(b for b in (f"belt {st['belt']} mm" if st["belt"] else "",
                                                    f"deck {st['deck']} mm" if st["deck"] else "") if b)))
    fit = [w for w, on in (("sonar", st["sonar"]), ("radar", st["radar"] and year >= st["radar"])) if on]
    if fit:
        rows.append(("Fitted", " and ".join(fit)))
    if st["air"]:
        types = CARRIER_AIR.get(nation, CARRIER_AIR["usa"])
        bits = []
        for n, ids, word in zip(st["air"], types, ("fighters", "dive bombers", "torpedo bombers")):
            at = _latest(nation, year, ids)
            if n and at in AIRCRAFT:
                bits.append(f"{n} {AIRCRAFT[at].name}")
            elif n:
                bits.append(f"{n} {word}")
        rows.append(("Air group", ", ".join(bits)))
    return rows


def ship_plan(cls, width) -> list[str]:
    """Her hull from above, bow to the right, to the scale of the biggest hull in the yard."""
    from .shipyard import SPEC, half_beam, spec
    sp = spec(cls)
    L = sp["L"] if isinstance(sp["L"], int) else 10
    B = sp["B"] if isinstance(sp["B"], int) else 4
    k = max(s["L"] for s in SPEC.values() if isinstance(s["L"], int)) / float(max(8, width))        # tiles to a column
    cols = max(3, int(L / k + 0.5))
    half = max(1, int(max(s["B"] for s in SPEC.values() if isinstance(s["B"], int)) / (2 * k) + 0.999))   # half-rows either side
    rows = []
    for r in range(-half, half, 2):
        line = ""
        for c in range(cols):
            hb = half_beam(int((c + 0.5) * L / cols), L, B) / k
            up, dn = _in(r, hb), _in(r + 1, hb)
            line += "█" if up and dn else "▀" if up else "▄" if dn else " "
        rows.append(line.rstrip())
    return [r for r in rows if r.strip()]


def _in(r, hb):
    return abs(r + 0.5) <= max(0.5, hb)


# ====================================================================== the air
def air_missions(at, nation=None, year=None) -> list[str]:
    """The missions this type is sent on."""
    from .skysea_missions import AIR_MISSIONS, AIR_ROLE_TYPES
    out = [k for k in AIR_MISSIONS if at.role in AIR_ROLE_TYPES[k]]
    if "kamikaze" in out and not (nation == "japan" and (year or 0) >= 1944.8):
        out.remove("kamikaze")
    return out


def aircraft(nation, year) -> list:
    order = [r for r, _ in AIR_GROUPS]
    return sorted((a for a in AIRCRAFT.values() if nation in a.nations and a.years[0] <= year < a.years[1]),
                  key=lambda a: (order.index(a.role) if a.role in order else 99, -a.freq, a.name))


def seats(at) -> list[str]:
    """Every place a man sits in her (the fuselage you walk about in, or the one cockpit)."""
    from .aboard import PLANE
    if at.role in PLANE:
        return [name for name, _fr, _side in PLANE[at.role]["stations"]]
    return ["pilot"]


def seat_trade(at, seat) -> str:
    from .aboard import AIRCREW_ROLE, PLANE
    if seat == "pilot" and at.role not in PLANE:
        return "fighter_pilot"
    return AIRCREW_ROLE.get(seat, "air_gunner")


def seat_why_not(role, at, seat) -> str | None:
    if role in (None, "default", "random"):
        return None
    trade = seat_trade(at, seat)
    if trade == role or (trade in PILOTS and role in PILOTS):
        return None
    from .data.roles import ROLES
    return f"{a(ROLES[trade]['name'].lower()).capitalize()}'s seat. You are {a(ROLES[role]['name'].lower())}."


def units_flying(at_id) -> list[str]:
    from .data.special import SPECIAL
    return [d.get("unit") or d["name"] for d in SPECIAL.values() if d.get("aircraft") == at_id]


def aircraft_why_not(at, nation=None, year=None, kind=None, role=None) -> str | None:
    from .skysea_missions import AIR_MISSIONS, AIR_ROLE_TYPES
    ms = air_missions(at, nation, year)
    if not ms:
        who = units_flying(at.id)
        return f"Flown only by the {who[0]}: choose it under Unit." if who else \
            f"No mission is flown by {a(AIR_WORD.get(at.role, at.role))}."
    if kind and kind not in ms:
        need = _or([AIR_WORD.get(r, r) for r in AIR_ROLE_TYPES[kind]])
        return f"Cannot fly {a(title(AIR_MISSIONS[kind]).lower())}: that needs {a(need)}."
    if role not in (None, "default", "random") and all(seat_why_not(role, at, s) for s in seats(at)):
        from .data.roles import ROLES
        return f"No seat in her for {a(ROLES[role]['name'].lower())}."
    return None


def aircraft_figures(at, nation) -> list[tuple[str, str]]:
    from .parked import DIMS
    from .skysea import CARRIER_AIR, flight
    f = flight(at)
    rows = [("Type", AIR_WORD.get(at.role, at.role).capitalize())]
    if at.id in DIMS:
        span, length = DIMS[at.id][:2]
        rows.append(("Span", f"{span:g} m, length {length:g} m"))
    rows += [("Engines", str(f["engines"])), ("Speed", f"{int(f['kmh'])} km/h"),
             ("Ceiling", f"{f['ceiling']:,} m"), ("Turn", f"{f['turn']} degrees a second")]
    if at.guns:
        rows.append(("Fixed guns", ", ".join(f"{n} rounds a pass to {r * 100} m" for _d, r, n in at.guns)))
    if at.bombs:
        rows.append(("Bombs", ", ".join(f"{c} x {pw} kg" for pw, _r, c in at.bombs)))
    if at.role == "torpedo":
        rows.append(("Torpedo", "one"))
    if at.rockets:
        rows.append(("Rockets", str(sum(r[2] for r in at.rockets))))
    if f["turrets"]:
        rows.append(("Turrets", ", ".join(t[0] for t in f["turrets"])))
    if at.night:
        rows.append(("Flies", "by night"))
    if any(at.id in ids for ids in CARRIER_AIR.get(nation, ())):
        rows.append(("Embarked", "in the carriers' air groups too"))
    return rows


def aircraft_plan(at_id) -> list[str]:
    """Her planform, nose up, two columns to a two-metre tile; nothing if her lines aren't on file."""
    from .parked import DIMS, grid
    if at_id not in DIMS:
        return []
    S, L, g = grid(at_id)
    ch = {"ac_body": "██", "ac_engine": "▓▓", "ac_wing": "▒▒", "ac_tail": "▒▒"}
    return ["".join(ch.get(g[i][j], "  ") for j in range(S)).rstrip() for i in range(L)]


# ====================================================================== what the start asks
def chosen_ship(game):
    """The ship type the player asked for, if it is one his navy has in service here."""
    sid = (game.setup or {}).get("ship")
    st = SHIPS.get(sid) if sid else None
    if st is None or game.player_nation not in st["nations"] or not st["years"][0] <= game.year < st["years"][1]:
        return None
    return st


def chosen_aircraft(game):
    aid = (game.setup or {}).get("aircraft")
    at = AIRCRAFT.get(aid) if aid else None
    if at is None or game.player_nation not in at.nations or not at.years[0] <= game.year < at.years[1]:
        return None
    return at


def missions_for_choice(game, service) -> list[str] | None:
    """The missions open to the ship or aircraft he chose; None when he left it to the service."""
    if service == "air":
        at = chosen_aircraft(game)
        return None if at is None else air_missions(at, game.player_nation, game.year)
    st = chosen_ship(game)
    return None if st is None else ship_missions(st["cls"])


def a(word: str) -> str:
    """'a destroyer', 'an escort'."""
    return ("an " if word[:1].lower() in "aeio" else "a ") + word


def _and(xs):
    xs = list(xs)
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def _or(xs):
    xs = list(dict.fromkeys(xs))
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " or " + xs[-1]
