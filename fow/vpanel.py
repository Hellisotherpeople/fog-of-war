"""The crew's view of their own vehicle: what works, who is hurt, what is aboard, what is burning.

Three users: the side panel (panel: two rows of parts coloured by state, under the picture of the
vehicle), the damage report in the vehicle menu (report: one line a part, the crew by seat, the
ammunition, the fuel, the fire, and the last things the crew said), and the picture itself (key: the
vehicle from above and from the side with every part tinted - icons "vstatus").

Everything here is what the men inside know.  None of it is shown for a vehicle you are not in.
"""
from __future__ import annotations

from . import vdamage as VD
from . import vlayout as L

GOOD, WORN, GONE, NA = (120, 200, 120), (235, 180, 80), (240, 85, 60), (90, 90, 90)
COLOUR = {VD.OK: GOOD, VD.DAMAGED: WORN, VD.OUT: GONE}
ABBR = (("tracks", "TRK"), ("engine", "ENG"), ("transmission", "GBX"), ("radiator", "RAD"), ("fuel", "FUEL"),
        ("gun", "GUN"), ("turret", "RING"), ("traverse", "TRV"), ("sight", "SGT"), ("optics", "PER"),
        ("radio", "WT"), ("ammo", "AMMO"))
STATE_WORD = {VD.OK: "working", VD.DAMAGED: "damaged", VD.OUT: "knocked out"}
FIRE_WORD = {"engine": "the engine", "fuel": "the fuel", "ammo": "the ammunition racks", "crew": "the fighting compartment",
             "deck": "the engine deck"}
MEND = {"crew": "crew can mend", "fitters": "fitters", "workshop": "workshop", "never": "past mending"}


def strip(v) -> list:
    """[(abbreviation, part, state)] for every part it has, in the order the panel shows them."""
    out = [(ab, part, v.parts[part]) for part, ab in ABBR if part in v.parts]
    for i in range(len(v.vt.mgs or ())):
        k = f"mg{i}"
        if k in v.parts:
            out.append((f"MG{i + 1}", k, v.parts[k]))
    return out


def crew_states(v) -> list:
    """[(seat, 'you' | 'fit' | 'wounded' | 'empty')] by seat."""
    from . import crew as C
    men = C.manned(v)
    seat = C.player_seat(v)
    wounded = VD.peek(v).get("wounded") or ()
    out = []
    for st in C.stations(v.vt):
        out.append((st, "you" if st == seat else "empty" if st not in men else "wounded" if st in wounded else "fit"))
    return out


def key(v, camo="") -> str:
    """The picture: icons 'vstatus'."""
    from .sprites import vehicle_class
    lay = L.layout(v.vt)
    parts = ",".join(f"{p}:{s}" for _a, p, s in strip(v))
    seats = ",".join(f"{s}:{w}" for s, w in crew_states(v))
    d = VD.peek(v)
    fire = d.get("fire") or {}
    from . import anim                               # (full animation: the fire in the picture flickers)
    flags = ",".join(f for f, on in (("off", d.get("turret_off")), ("open", not v.buttoned),
                                     ("stuck", bool(d.get("hatch_stuck"))),
                                     ("flick", bool(fire) and anim.MODE == "full" and int(anim.now() * 5) % 2)) if on)
    return (f"vstatus|{vehicle_class(v.vt)}|{camo}|{lay['kind']}:{lay['drive']}:{lay['racks']}:{lay['fuel']}"
            f"|{parts}|{seats}|{fire.get('stage', 0)}:{fire.get('where', '')}|{flags}")


def panel(con, x, y, wdt, v, bg) -> int:
    """The parts, coloured by state, in rows that fit the side panel; the fire; the fuel.  Returns the next row."""
    cx = x
    for ab, _part, st in strip(v):
        if cx + len(ab) > x + wdt:
            y += 1
            cx = x
        con.print(cx, y, ab, fg=COLOUR[st], bg=bg)
        cx += len(ab) + 1
    y += 1
    stage = VD.fire_stage(v)
    f = VD.peek(v).get("fire")
    if stage:
        where = FIRE_WORD.get(f.get("where"), "") if isinstance(f, dict) else ""
        con.print(x, y, ("ON FIRE: " + where if stage == 1 else "BURNING - GET OUT")[:wdt], fg=(255, 110, 60), bg=bg)
        y += 1
    if "fuel" in v.parts and not v.vt.static:
        fuel = v.ai.get("fuel", 100)
        leak = v.parts["fuel"] < VD.OK and fuel > 0
        refuel = bool(v.ai.get("refueling"))
        rearm = bool(v.ai.get("rearming"))
        tag = " refuelling" if refuel else " leaking" if leak else ""
        if rearm:
            tag += " rearming"
        con.print(x, y, f"fuel {int(fuel)}%{tag}"[:wdt],
                  fg=GOOD if refuel else GONE if fuel <= 0 else WORN if leak or fuel < 25 else (150, 150, 140), bg=bg)
        y += 1
    from .maintenance import riders_capacity
    rcap = riders_capacity(v)
    if rcap > 0 and not v.vt.static:
        rn = len(v.passengers)
        kind_w = "passengers" if v.vt.seats else "hull riders"
        hint = " (Y: hop on)" if rn < rcap else " (full)"
        con.print(x, y, f"{kind_w} {rn}/{rcap}{hint}"[:wdt],
                  fg=(175, 200, 160) if rn else (130, 135, 130), bg=bg)
        y += 1
    return y


def report(game, v, width=70) -> list:
    """The damage report: [(text, colour)] for a popup."""
    from . import crew as C
    out = []
    d = VD.peek(v)
    stage = VD.fire_stage(v)
    f = d.get("fire")
    if stage:
        where = FIRE_WORD.get(f.get("where"), "her") if isinstance(f, dict) else "her"
        if stage == 1:
            left = d.get("ext", 2)
            out.append((f"FIRE in {where}. Extinguishers left: {left}.", (255, 140, 70)))
        else:
            out.append((f"The fire has hold of her. The ammunition will go. GET OUT.", (255, 90, 60)))
    lay = L.layout(v.vt)
    # the vehicle, front to the right, as its crew would sketch it
    for row in sketch(v):
        out.append((row, (150, 160, 150)))
    out.append(("", None))
    fine = [ab for ab, _p, st in strip(v) if st == VD.OK]
    for ab, part, st in strip(v):
        if st != VD.OK:
            out.append((f"{ab:5s}{VD.broken_word(v, part)}  ({MEND[VD.repairable(v, part)]})"[:width], COLOUR[st]))
    if fine:
        out.append((("Working: " + " ".join(fine))[:width], GOOD))
    out.append(("", None))
    for st, how in crew_states(v):
        col = {"you": (240, 220, 120), "fit": GOOD, "wounded": WORN, "empty": GONE}[how]
        word = {"you": "you", "fit": "at his post", "wounded": "wounded, at his post", "empty": "seat empty"}[how]
        hatch = L.hatch_of(v.vt, st)
        stuck = hatch in (d.get("hatch_stuck") or ())
        out.append((f"{C.name(v.vt, st):16s} {word}" + (f"   ({hatch} hatch{' JAMMED' if stuck else ''})" if hatch else ""),
                    col))
    if d.get("dead"):
        out.append((f"{d['dead']} of the crew dead.", GONE))
    out.append(("", None))
    if v.vt.ap or v.vt.he:
        racks = {"sponson": "dry racks in the sponsons", "floor": "bins under the floor",
                 "turret": "racks in the turret"}[lay["racks"]] if not lay["wet"] else "wet racks under the floor"
        out.append((f"Ammunition: {v.ap} AP, {v.he} HE of {v.vt.ap} and {v.vt.he}, in {racks}.",
                    COLOUR[v.parts.get("ammo", VD.OK)]))
    if v.vt.mgs:
        out.append((f"Machine-gun belts: {v.mg_ammo // 250} ({v.mg_ammo} rounds).", (170, 170, 160)))
    if "fuel" in v.parts and not v.vt.static:
        fuel = v.ai.get("fuel", 100)
        out.append((f"Fuel: {int(fuel)}% ({'diesel' if lay['diesel'] else 'petrol'})" +
                    (", running out of a holed tank" if v.parts["fuel"] < VD.OK and fuel > 0 else "") + ".",
                    COLOUR[v.parts["fuel"]]))
    holes = VD.hit_words(v)
    if holes:
        out.append((holes[0].upper() + holes[1:] + ".", (200, 170, 150)))
    if d.get("mended"):
        out.append(("Repaired: " + ", ".join(VD.part_name(v, p) for p in d["mended"]) + ".", (160, 190, 160)))
    log = d.get("log") or ()
    if log:
        out.append(("", None))
        for _t, line in log[-4:]:
            out.append((line[:width], (190, 185, 170)))
    return out


def sketch(v) -> list:
    """Four rows of text: the vehicle from above, front to the right, each part's letters where the part is,
    lower-case if damaged and struck through with dashes if knocked out.  (The colours are the panel's and the
    picture's; this is what a terminal and a screen reader get.)"""
    lay = L.layout(v.vt)

    def tag(part, ab):
        if part not in v.parts:
            return " " * len(ab)
        s = v.parts[part]
        return ab if s == VD.OK else ab.lower() if s == VD.DAMAGED else "x" * len(ab)

    men = {s: {"you": "@", "fit": "o", "wounded": "w", "empty": "."}[w] for s, w in crew_states(v)}
    g = lambda s: men.get(s, " ")
    trk = tag("tracks", "=" * 30) if "tracks" in v.parts else " " * 30
    if v.parts.get("tracks", VD.OK) == VD.DAMAGED:
        trk = "=-" * 15
    kind = lay["kind"]
    if kind in ("tank", "armcar"):
        rear = f"{tag('engine', 'ENG')} {tag('radiator', 'RAD')} " + (f"{tag('transmission', 'GBX')} " if lay["drive"] == "rear" else "")
        fuel = tag("fuel", "FUEL")
        mid1 = f"({g('commander')} {g('gunner')} {tag('gun', 'GUN')}{tag('sight', '+')}"
        mid2 = f"({g('loader')}{g('loader2')} {tag('turret', 'RING')} {tag('traverse', 'TRV')}"
        front = (f"{tag('transmission', 'GBX')} " if lay["drive"] == "front" else "")
        r1 = f" {rear:13s}{mid1:14s}) {g('driver')} {front}"
        r2 = f" {fuel:5s}{tag('ammo', 'AMMO'):8s}{mid2:14s}) {g('mg1')} {tag('radio', 'WT')}"
    elif kind == "gun":
        r1 = f" {g('commander')}  {g('loader')} {tag('ammo', 'AMMO')}   | {tag('gun', 'GUN')}========"
        r2 = f"    {g('gunner')} {tag('sight', 'SGT')}    |"
        trk = "(carriage and shield)"
    elif kind == "boat":
        r1 = f" {tag('engine', 'ENG')} {g('driver')}  [ the well ]  |ramp"
        r2 = f" {tag('fuel', 'FUEL')} {g('mg0')}{g('mg1')}               |"
        trk = "~" * 30
    else:
        r1 = f" {tag('fuel', 'FUEL')} [ load ] {g('gunner')}{g('mg0')}  {g('driver')} {tag('engine', 'ENG')} {tag('radiator', 'RAD')}"
        r2 = f"      [      ]      {tag('transmission', 'GBX')} {tag('radio', 'WT')}"
    return [trk, r1, r2, trk]
