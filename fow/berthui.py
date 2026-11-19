"""The creator's Ship, Aircraft, Mission and Station screens: a grouped list, what can't be had and why,
and on the right the thing itself - her plan, her figures, her posts - all read from fow/berths.py.
"""
from __future__ import annotations

from . import textfit
from .constants import SCREEN_H, SCREEN_W, UI_DIM, UI_HI, UI_SEL_BG, UI_TEXT
from .ui import MenuState

GREY = (95, 90, 75)
GREY_SEL = (150, 142, 118)
WHY = (225, 150, 110)
STEEL = (150, 165, 180)
LIST_W = 50


def row(label, value, group="", why=None, head=None, plan=(), figures=(), paras=(), find=""):
    """One line of a posting list.  `why` set means it is shown, explained, and cannot be taken."""
    return dict(label=label, value=value, group=group, why=why, head=head or label, plan=list(plan),
                figures=list(figures), paras=[p for p in paras if p], find=find)


class PostingMenu(MenuState):
    def __init__(self, app, title, rows, on_pick, subtitle="", notes=()):
        self.rows = rows
        self.on_pick = on_pick
        self.notes = [n for n in notes if n]
        self.note = ""
        opts = [(r["label"], r["value"],
                 " ".join([r["group"], r["why"] or "", r["find"]] + [f"{a} {b}" for a, b in r["figures"]] + r["paras"]),
                 GREY if r["why"] else None) for r in rows]
        super().__init__(app, title, opts, self._choose, subtitle=subtitle, width=LIST_W)
        self._said = None
        if self.app.settings.get("screen_reader"):
            from . import screenreader
            for note in self.notes:
                screenreader.say(note)
        self._say()

    def _indices(self):
        # a name in the list beats a mention in the small print: "yamato" finds the Yamato, not her sisters' names
        named = [i for i, r in enumerate(self.rows) if self.search.matches(f"{r['label']} {r['group']} {r['find']}")]
        return named or super()._indices()

    # -------------------------------------------------------- what a blind player hears
    def words(self, r) -> str:
        bits = [r["head"]] + ([r["group"]] if r["group"] else [])
        if r["why"]:
            bits.append("Not available. " + r["why"])
        bits += [f"{a} {b}" for a, b in r["figures"]] + r["paras"]
        return ". ".join(b.rstrip(".") for b in bits if b) + "."

    def _say(self):
        if not self.app.settings.get("screen_reader") or not self.options or self._said == self.sel:
            return
        self._said = self.sel
        from . import screenreader
        screenreader.say(self.words(self.rows[self.sel]))

    def _choose(self, value):
        r = self.rows[self.sel]
        if r["why"]:
            self.note = r["why"]
            if self.app.settings.get("screen_reader"):
                from . import screenreader
                screenreader.say("Not available. " + r["why"])
            return
        self.app.pop()
        self.on_pick(value)

    def on_key(self, key):
        self.note = ""
        super().on_key(key)
        self._say()

    def on_mouse_motion(self, tx, ty):
        super().on_mouse_motion(tx, ty)
        self._say()

    def on_wheel(self, dy):
        super().on_wheel(dy)
        self._say()

    # -------------------------------------------------------- drawing
    def render(self, con):
        con.clear()
        x0 = 4
        con.print(x0, 2, self.title, fg=UI_HI)
        y = 3
        if self.subtitle:
            con.print(x0, y, textfit.fit(self.subtitle, SCREEN_W - 8), fg=UI_DIM)
            y += 1
        for n in self.notes[:2]:
            con.print(x0, y, textfit.fit(n, SCREEN_W - 8), fg=UI_HI)
            y += 1
        top_y = y + 1
        indices = self._selection()
        # the list as it will be drawn: a heading wherever the group changes
        lines, group = [], None
        for shown, i in enumerate(indices):
            g = self.rows[i]["group"]
            if g != group:
                group = g
                if g:
                    lines.append(("head", g, shown))
            lines.append(("item", i, shown))
        room = SCREEN_H - 4 - top_y
        at = next((k for k, l in enumerate(lines) if l[0] == "item" and l[1] == self.sel), 0)
        first = max(0, min(at - room // 2, len(lines) - room))
        if first and lines[first][0] == "item" and lines[first - 1][0] == "head":
            first -= 1
        self.item_rows = {}
        y = top_y
        for kind, what, shown in lines[first:first + room]:
            if kind == "head":
                con.print(x0, y, f"─ {textfit.fit(what, LIST_W - 4)} ".ljust(LIST_W, "─"), fg=UI_DIM)
            else:
                r = self.rows[what]
                sel = what == self.sel
                bg = UI_SEL_BG if sel else None
                con.print(x0, y, " " * LIST_W, bg=bg)
                letter = "abcdefghijklmnopqrstuvwxyz"[shown] if shown < 26 else " "
                con.print(x0, y, f"{letter}) ", fg=UI_DIM, bg=bg)
                con.print(x0 + 3, y, textfit.fit(r["label"], LIST_W - 4),
                          fg=(GREY_SEL if sel else GREY) if r["why"] else UI_HI if sel else UI_TEXT, bg=bg)
                self.item_rows[y] = what
            y += 1
        if not indices:
            con.print(x0, top_y, "No matches. Backspace to edit; Esc to clear.", fg=UI_DIM)
        elif first + room < len(lines):
            con.print(x0 + LIST_W - 8, SCREEN_H - 4, "more ↓", fg=UI_DIM)
        dx = x0 + LIST_W + 3
        dw = SCREEN_W - dx - 3
        con.draw_frame(dx - 1, top_y - 1, dw + 2, SCREEN_H - 3 - top_y, clear=False, fg=(70, 65, 45))
        if indices:
            self._detail(con, self.rows[self.sel], dx, top_y, dw, SCREEN_H - 5)
        if self.note:
            con.print(x0, SCREEN_H - 3, textfit.fit(self.note, SCREEN_W - 8), fg=WHY)
        footer = self.search.prompt() + f"  ({len(indices)} results)" if self.search.typing or self.search.query else \
            "↑↓/letter choose  Enter confirm  / search  Esc back  Mouse works too"
        con.print(x0, SCREEN_H - 2, footer[:SCREEN_W - 8], fg=UI_HI if self.search.typing else UI_DIM)

    def _detail(self, con, r, x, y, w, bottom):
        con.print(x, y, textfit.fit(r["head"], w), fg=UI_HI)
        y += 1
        if r["why"]:
            y = textfit.draw(con, x, y, w, [(r["why"], WHY)], 3)
        y += 1
        off = max(0, (w - max((len(l) for l in r["plan"]), default=0)) // 2)
        for line in r["plan"]:
            if y >= bottom:
                return
            con.print(x + off, y, line[:w - off], fg=STEEL)
            y += 1
        if r["plan"]:
            y += 1
        for lab, val in r["figures"]:
            if y >= bottom:
                return
            con.print(x, y, f"{lab:<14}", fg=UI_DIM)
            rows = textfit.clip(val, w - 15, 3)
            for t in rows:
                if y >= bottom:
                    return
                con.print(x + 15, y, t, fg=UI_TEXT)
                y += 1
        y += 1 if r["figures"] else 0
        for para in r["paras"]:
            rows = textfit.clip(para, w, max(1, bottom - y))
            if y + min(2, len(rows)) > bottom:
                return
            for t in rows:
                if y >= bottom:
                    return
                con.print(x, y, t, fg=UI_TEXT)
                y += 1
            y += 1


# ====================================================================== the lists the creator shows
def _battles(ths):
    return ", ".join(dict.fromkeys(t["battle"] for t in ths))


def _role_name(role):
    from .data.roles import ROLES
    return ROLES[role]["name"].lower() if role in ROLES else None


def ship_rows(where, fixed, kind=None, role=None, one_battle=True):
    """(rows, notes) for the Ship screen.  `where` is {nation: [theatre, ...]}: the navies and battles still
    open to the player; `fixed` is whether he has named his nation; `kind` a sea mission already chosen."""
    from . import berths as B
    from .data.nations import NATIONS
    from .data.theatres import theatre_year
    from .skysea_missions import SEA_MISSIONS
    role = role if role not in ("default", "random") else None
    rows = [row("Let the navy decide", None, paras=[
        "The navy posts you: a ship for the mission and for your rate. The more senior you are, the bigger "
        "the ship."])]
    notes, hidden, dry, none = [], 0, [], []
    order = {c: i for i, (c, _t) in enumerate(B.SHIP_GROUPS)}
    names = dict(B.SHIP_GROUPS)
    out = []
    for n, ths in where.items():
        wet = [t for t in ths if B.sea_reach(t) != "no"]
        if ths and not wet:
            dry.append(n)
        seen = {}
        for t in wet or ths:
            yr = theatre_year(t)
            for st in B.ships(n, yr):
                seen.setdefault(st["id"], (st, yr, []))[2].append(t)
        if not seen:
            none.append(n)
        for sid, (st, yr, at) in seen.items():
            why = None if wet else f"No open water within reach of {_battles(ths)}: a sailor there serves ashore."
            why = why or B.ship_why_not(st, None, role)
            ms = B.ship_missions(st["cls"])
            if kind and kind not in ms:
                hidden += 1
                continue
            posts = B.ship_posts(sid, n)
            mine = [B.post_name(k) for k, _n, _d in posts if not B.post_why_not(role, k)]
            nm = B.ship_names(n, st["cls"])
            ports = B.ports(at[0].get("id"), NATIONS[n]["side"]) if one_battle else []
            paras = [("Sails on: " + ", ".join(B.title(SEA_MISSIONS[k]).lower() for k in ms) + ".") if ms else "",
                     "Posts: " + ", ".join(f"{B.post_name(k).lower()} {c}" for k, c, _d in posts) + ".",
                     (f"{B.a(_role_name(role)).capitalize()} may stand: " + (", ".join(m.lower() for m in mine) or "none of them") + ".")
                     if role else "",
                     ("She will be one of: " + ", ".join(nm) + ".") if nm else
                     "No names on file for her class: she sails under her type and number.",
                     ("Works from " + B._and(ports) + ".") if ports else "",
                     st.get("desc") or "",
                     "" if one_battle else "In service at: " + _battles(at) + "."]
            out.append((order.get(st["cls"], 99), n, row(
                st["name"] + ("" if fixed else f"  ({NATIONS[n]['adj']})"), sid if fixed else f"{n}:{sid}",
                names.get(st["cls"], "Other ships"), why, st["name"], B.ship_plan(st["cls"], 50),
                B.ship_figures(st, n, yr), paras, find=NATIONS[n]["name"] + " " + B.CLASS_NAME.get(st["cls"], ""))))
    rows += [r for _o, _n, r in sorted(out, key=lambda x: (x[0], x[1]))]
    if kind:
        notes.append(f"Mission chosen: {B.title(SEA_MISSIONS[kind])}. Only ships sent on it are listed"
                     + (f" ({hidden} more are not)." if hidden else "."))
    if dry and len(dry) == len(where):
        notes.append("No open water within reach of this battle: the navy serves ashore here. Choose a battle on a coast.")
    elif one_battle and any(B.sea_reach(t) == "some" for ths in where.values() for t in ths):
        notes.append("The sea is near only part of this front: you may find yourself ashore.")
    if none and fixed:
        notes.append(f"No ship of the {NATIONS[none[0]]['adj']} navy is on file for this date.")
    return rows, notes


def aircraft_rows(where, fixed, kind=None, role=None, one_battle=True):
    from . import berths as B
    from .data.nations import NATIONS
    from .data.theatres import theatre_year
    from .skysea_missions import AIR_MISSIONS
    role = role if role not in ("default", "random") else None
    rows = [row("Let the squadron decide", None, paras=[
        "The air force posts you: a type for the mission, drawn by how many of them were flying."])]
    notes, none, out = [], [], []
    order = {c: i for i, (c, _t) in enumerate(B.AIR_GROUPS)}
    names = dict(B.AIR_GROUPS)
    for n, ths in where.items():
        seen = {}
        for t in ths:
            yr = theatre_year(t)
            for a in B.aircraft(n, yr):
                seen.setdefault(a.id, (a, yr, []))[2].append(t)
        if not seen:
            none.append(n)
        for aid, (a, yr, at) in seen.items():
            why = B.aircraft_why_not(a, n, yr, kind, role)
            ms = B.air_missions(a, n, yr)
            st = B.seats(a)
            mine = [s for s in st if not B.seat_why_not(role, a, s)]
            who = B.units_flying(aid)
            paras = [("Flies: " + ", ".join(B.title(AIR_MISSIONS[k]).lower() for k in ms) + ".") if ms else "",
                     "Crew: " + ", ".join(st) + "." if len(st) > 1 else "Crew: the pilot, alone.",
                     (f"Your seat as {B.a(_role_name(role))}: " + (", ".join(mine) or "none") + ".") if role else "",
                     "Flies from the nearest friendly airfield behind the line.",
                     ("Flown by the " + B._and(who) + ".") if who else "",
                     "" if one_battle else "In service at: " + _battles(at) + "."]
            out.append((order.get(a.role, 99), n, row(
                a.name + ("" if fixed else f"  ({NATIONS[n]['adj']})"), aid if fixed else f"{n}:{aid}",
                names.get(a.role, "Other aircraft"), why, a.name, B.aircraft_plan(aid), B.aircraft_figures(a, n), paras,
                find=NATIONS[n]["name"] + " " + B.AIR_WORD.get(a.role, ""))))
    rows += [r for _o, _n, r in sorted(out, key=lambda x: (x[0], x[1]))]
    if kind:
        notes.append(f"Mission chosen: {B.title(AIR_MISSIONS[kind])}. Types that cannot fly it are greyed, with the reason.")
    if none and fixed:
        notes.append(f"No {NATIONS[none[0]]['adj']} aircraft is on file for this date.")
    return rows, notes


def mission_rows(service, where, role=None, ship=None, plane=None):
    """Rows for the Mission screen: what the chosen ship or aircraft is sent on, and what this service can do here."""
    from . import berths as B
    from .data.ships import CLASS_NAME, SHIPS, available
    from .data.theatres import theatre_year
    from .data.vehicles import AIRCRAFT
    from .skysea_missions import AIR_MISSIONS, AIR_ROLE_TYPES, SEA_MISSIONS, SEA_WANT, _planes_of
    rows = [row("Leave it to chance (by your role)", "random", paras=[
        "The service sends you where it needs you" + (", on work your ship is given." if ship else
                                                      ", on work your aircraft does." if plane else ".")])]
    pairs = [(n, theatre_year(t)) for n, ths in where.items() for t in ths]
    if service == "navy":
        st = SHIPS.get(ship)
        for k, text in SEA_MISSIONS.items():
            want = B._or([CLASS_NAME.get(c, c) for c in SEA_WANT[k]])
            why = None
            if st is not None and k not in B.ship_missions(st["cls"]):
                why = f"Not for {B.a(st['name'])}: it is work for {B.a(want)}."
            elif st is None and pairs and not any(available(n, yr, SEA_WANT[k]) for n, yr in pairs):
                why = f"No {want} in service here."
            rows.append(row(B.title(text), "sea:" + k, "At sea", why, paras=[text, f"Sent on it: {B.a(want)}."]))
        return rows
    at = AIRCRAFT.get(plane)
    for k, text in AIR_MISSIONS.items():
        need = B._or([B.AIR_WORD.get(r, r) for r in AIR_ROLE_TYPES[k]])
        why = None
        if at is not None and not any(k in B.air_missions(at, n, yr) for n, yr in pairs or [(None, None)]):
            why = f"Not flown by the {at.name}: it needs {B.a(need)}."
        elif at is None and k == "kamikaze" and not any(n == "japan" and yr >= 1944.8 for n, yr in pairs):
            why = "Flown by Japan alone, from late 1944."
        elif at is None and pairs and not any(_planes_of(n, yr, AIR_ROLE_TYPES[k]) for n, yr in pairs):
            why = f"No {need} in service here."
        rows.append(row(B.title(text), "air:" + k, "In the air", why, paras=[text, f"Flown by: {B.a(need)}."]))
    return rows


def post_rows(sid, nation, role=None):
    """Rows for the Station screen aboard a ship."""
    from . import berths as B
    from .data.ships import SHIPS
    from .shipyard import DECK_NAME
    role = role if role not in ("default", "random") else None
    st = SHIPS[sid]
    rows = [row("As the ship assigns", None, paras=[
        "A battle station and a watch by your rate: officers to the bridge, ratings to the guns, the lookouts "
        "and the repair parties."])]
    for kind, n, decks in B.ship_posts(sid, nation):
        junior = B.role_for_post(kind)
        rows.append(row(B.post_name(kind), kind, st["name"], B.post_why_not(role, kind), figures=[
            ("Men", str(n)), ("Where", B._and([DECK_NAME.get(d, d) for d in decks]))], paras=[
            "Your battle station, and where your watch is stood. You start here.",
            "" if role or junior is None else f"Choosing it makes you {B.a(_role_name(junior))} unless you pick a Role."]))
    return rows


def seat_rows(aid, role=None):
    """Rows for the Seat screen in an aircraft."""
    from . import berths as B
    from .data.vehicles import AIRCRAFT
    from .skysea import flight
    role = role if role not in ("default", "random") else None
    at = AIRCRAFT[aid]
    turrets = {t[0] for t in flight(at)["turrets"]}
    rows = [row("As the crew list has it", None, paras=[
        "The seat your trade sits in: a pilot at the controls, a bomb aimer in the nose, a gunner at a gun."])]
    for seat in B.seats(at):
        trade = B.seat_trade(at, seat)
        what = "You fly her." if seat == "pilot" else "You aim the bombs." if seat == "bombardier" else \
            "A gun position." if seat in turrets else "A seat in the fuselage: no gun and no controls of your own."
        rows.append(row(seat.capitalize(), seat, at.name, B.seat_why_not(role, at, seat), paras=[
            what + " You start in it.",
            "" if role else f"Choosing it makes you {B.a(_role_name(trade))} unless you pick a Role."]))
    return rows
