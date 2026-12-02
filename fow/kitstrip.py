"""A set of things, shown as things: the kit screen's blocks, wherever the game used to list names.

One way to draw it, used by the kit screen itself (`block`), the briefing, the look box, the lists and
the little notice over your head (`strip`), and any menu line that is about an item (`row_pic`).  Like
blocks are stacked with a count on them; the count is the count.  Nothing here touches the game: no item
is made (a type off a shelf is shown as a `Sample`), nothing is moved, no die is rolled.

The words are still to be had - `words(items)` - and `plain()` says when to use them instead: the screen
reader, high contrast, pictures turned off, or looks told in words.
"""
from __future__ import annotations

import textwrap
import time

from . import icons
from .constants import UI_BG, UI_DIM, UI_HI
from .textfit import fit

CW, CH = 4, 2          # text cells per grid cell (the kit screen's)
ROW_W = 5              # the picture a menu line carries (a rifle wants the length)
KIND_COL = {"gun": (70, 80, 55), "mag": (115, 100, 55), "clip": (120, 105, 60), "ammo": (110, 95, 50),
            "grenade": (65, 85, 55), "explosive": (120, 80, 40), "medical": (150, 145, 135),
            "tool": (80, 80, 85), "melee": (90, 85, 80), "armor": (75, 85, 65), "container": (100, 90, 65),
            "corpse": (90, 30, 30)}
SHORT = {"bandage": "Band", "morphine": "Morph", "tourniquet": "Tqt", "sulfa": "Sulfa", "medkit": "Medic bag",
         "plasma": "Plasma", "canteen": "Water", "ration": "Food", "cigarettes": "Cigs", "flask": "Flask",
         "letter": "Letter", "photo": "Photo", "dogtags": "Tags", "rosary": "Rosary", "lucky_coin": "Coin",
         "cards": "Cards", "bible": "Bible", "harmonica": "Harp", "watch": "Watch", "compass": "Comp",
         "map": "Map", "orders": "Orders", "whistle": "Whstl", "binoculars": "Binos", "wirecutters": "Cutters",
         "flaregun": "Flare", "shovel": "Shovel", "bayonet": "Bayo", "radio": "Radio", "radio_scr300": "Radio"}
KIT_LINE = "Your kit, as you carry it (i to go through it):"   # the briefing lays the kit out under this line
PREFS = [None]         # the player's settings, once a screen has handed them over (attend)
_BY_NAME: dict = {}
NOTICE = [None]        # the set of things shown over your head just now: dict(title, items, at, until)


def attend(settings) -> None:
    """Whose options decide between pictures and words (the app's settings; a test's dict)."""
    PREFS[0] = settings


def plain(prefs=None) -> bool:
    """Say it in words: he can't see pictures, or has asked not to."""
    s = prefs if prefs is not None else PREFS[0]
    if icons.ENABLED and not icons.SHOW:
        return True
    if not s:
        return False
    return bool(s.get("screen_reader") or s.get("high_contrast") or s.get("tell") == "words"
                or s.get("pictures", True) is False)


class Sample:
    """One of a kind, off a shelf or out of a report: a type shown as a thing.  (Not an Item: making one
    would draw on the simulation's ids.)"""
    __slots__ = ("t", "tid", "count", "condition", "data")

    def __init__(self, t, count=1):
        self.t = t
        self.tid = t.id
        self.count = count
        self.condition = 1.0
        self.data = None

    def dims(self, rot=False):
        from .inventory import item_size
        w, h = item_size(self.t)
        return (h, w) if rot else (w, h)

    @property
    def name(self) -> str:
        return f"{self.count} x {self.t.name}" if self.count > 1 else self.t.name


def _is_item(v) -> bool:
    from .entities import Item
    return isinstance(v, (Item, Sample))


def as_item(v):
    """The thing a menu line is about: an item, a type on a shelf, or the first of either in a tuple."""
    if v is None or isinstance(v, (str, int, float)):
        return None
    if _is_item(v):
        return v
    if isinstance(v, (tuple, list)):
        for e in v:
            if _is_item(e):
                return e
        return None
    from .data.defs import ItemType
    return Sample(v) if isinstance(v, ItemType) else None


def key_of(v) -> str | None:
    """Its picture, or None (a body, a word, a place)."""
    it = as_item(v)
    if it is None or it.t.kind == "corpse":
        return None
    try:
        return icons.item_key(it)
    except Exception:
        return None


def carried(a) -> list:
    """Everything a man has on him, what's in his hands first."""
    w = a.weapon
    return ([w] if w is not None else []) + [i for i in a.inv if i is not w]


def named(counts) -> list:
    """Things known only by name and number (a report, a tally) as samples to show: [(name, n)] in,
    one Sample a kind out; names that aren't kit (prisoners, the wounded) are left to the words."""
    from .data.items import ITEMS
    by = _BY_NAME or _BY_NAME.update({t.name: t for t in ITEMS.values()}) or _BY_NAME
    return [Sample(by[name], n) for name, n in counts if name in by and n > 0]


def label_for(it) -> str:
    t = it.t
    if it.tid in SHORT:
        return SHORT[it.tid]
    if t.kind == "clip":
        return f"Clip {t.cal}"
    if t.kind == "mag":
        return {"clip": "Clip", "belt": "Belt"}.get(it.tid.split("_")[0], "Mag")
    if t.kind == "grenade":
        return {"smoke": "Smoke", "wp": "WP", "at": "AT gren", "molotov": "Molotov",
                "gammon": "Gammon", "stick": "Stick"}.get(t.gtype, "Gren")
    if t.kind == "ammo":
        return t.cal
    n = t.get("short") or t.name
    for a, b in (("-round ", "rd "), ("magazine", "mag"), ("stripper clip", "clip"), (" grenade", ""),
                 ("fragmentation", "frag"), ("field dressing", "dressing"), ("syrette", ""), ("en-bloc ", ""),
                 ("(drum)", "drum"), ("(box)", "box")):
        n = n.replace(a, b)
    if "(" in n:
        n = n.split("(")[0].strip()
    return n


def tag_for(it) -> str:
    """What's written on the block: rounds as he knows them, or how many."""
    t = it.t
    tag = ""
    real = not isinstance(it, Sample)
    if real and t.kind == "mag":
        tag = it.rounds_text()
    elif real and t.kind == "gun" and t.mag > 1:
        tag = it.ammo_estimate()
    elif it.count > 1:
        tag = f"x{it.count}"
    if it.data and it.data.get("live") is not None:
        tag = "LIVE!"
    return tag


def block(con, it, x, y, w, h, sel=False, layer="over", tag=None, label=True):
    """One thing on its patch of cloth: the picture (or, with none, its short name), and its tag."""
    from . import quality
    base = KIND_COL.get(it.t.kind, (80, 80, 80))
    key = key_of(it) if icons.on() else None
    if key is not None:
        base = tuple(int(c * 0.55) for c in base)       # (a pouch, a pocket: the thing itself on it)
    bg = tuple(min(255, int(c * 1.5) + (18 if key else 0)) for c in base) if sel else base
    con.draw_rect(x, y, w, h, ord(" "), bg=bg)
    if label:
        lab = label_for(it)
        lab_col = (240, 235, 215) if key is None else bg
        if it.t.kind == "gun" and key is None:
            lab_col = quality.color(it.t)
        lines = textwrap.wrap(lab, max(1, w)) or [lab]
        for k, line in enumerate(lines[: max(1, h - (1 if h > 1 else 0))]):
            con.print(x, y + k, line[:w], fg=lab_col, bg=bg)
    if key is not None:
        icons.pic(x, y, w, h, icons.oriented(key, w, h), layer)
    if tag is None:
        tag = tag_for(it)
    if tag:
        # (under a picture the words are there for a reader of the console, in the cloth's own colour: the badge
        # is what shows)
        con.print(x + max(0, w - len(tag)), y + h - 1, tag[:w], fg=(255, 230, 140) if key is None else bg, bg=bg)
        if key is not None:
            icons.badge(x + max(0, w - len(tag)), y + h - 1, tag[:w], layer, "warn" if tag == "LIVE!" else "dim")


# ============================================================================ a set of things
def stacks(items) -> list:
    """[(item, tag)] with like things stacked: nine clips are one clip and a nine."""
    out = []
    seen = {}
    for it in items:
        if it is None or it.t.kind == "corpse":
            continue
        t = it.t
        real = not isinstance(it, Sample)
        live = bool(it.data and it.data.get("live") is not None)
        if real and (t.kind == "gun" or live or (it.data and it.data.get("grids")) or
                     (t.kind == "mag" and not it.known_rounds) or
                     (t.kind == "tool" and t.uses > 1 and it.uses < t.uses)):
            k = ("one", id(it))
        else:
            k = (it.tid, getattr(it, "loaded", 0) if t.kind in ("mag", "clip") else 0, int(it.condition * 10))
        if k in seen:
            seen[k][1] += 1
            seen[k][2] += it.count
        else:
            seen[k] = [it, 1, it.count]
            out.append(seen[k])
    res = []
    for row in out:
        it = row[0]
        n = row[1]
        total = row[2]
        assert not isinstance(it, int)
        if n == 1:
            res.append((it, tag_for(it), total))
        elif it.t.kind == "mag":
            res.append((it, f"{n}x{getattr(it, 'loaded', it.t.mag)}", n))      # (three magazines of thirty)
        else:
            res.append((it, f"x{total}", total))
    return res


def words(items, limit=14) -> str:
    """The same set in words, for a reader that has no pictures: 'M1 Garand, 9 x clip, ...'."""
    bits = []
    for it, _tag, total in stacks(items):
        if it.t.kind == "mag":
            bits.append(f"{total} x {it.name}" if total > 1 else it.name)
        elif total > it.count:
            bits.append(f"{total} x {it.t.name}")
        else:
            bits.append(it.name)
    more = len(bits) - limit
    return ", ".join(bits[:limit]) + (f" and {more} more" if more > 0 else "")


def _size(it, big):
    """Grid cells a thing takes in a strip: laid on its side, and no taller than the strip."""
    w, h = it.dims(False)
    if h > w:
        w, h = h, w
    cap = 2 if big else 1
    if h > cap:
        if it.t.kind not in ("gun", "melee"):            # (a rifle stays a rifle's length)
            w = max(1, int(round(w * cap / h)))
        h = cap
    return w, h


LABEL_W = 9            # a small thing's name may run this wide under it (the next thing stands off)


def _label(it, w):
    w = max(w, LABEL_W)
    lab = label_for(it)
    if len(lab) <= w:
        return lab
    first = lab.split()[0]
    return first if len(first) <= w else fit(lab, w)


def tiles(items, width, big=False, max_rows=None):
    """Lay a set out in shelves.  ([(item, tag, x, y, w, h)], rows used, things left out) - x, y from the
    strip's corner, w and h in text cells; the name goes on the row under each."""
    pics = icons.on()
    lab = 1 if pics else 0                               # (with no picture the name is on the block itself)
    out = []
    x = y = rowh = 0
    row = []
    left = 0
    st = stacks(items)

    def close():
        for i in row:
            it, tag, tx, _ty, tw, th = out[i]
            out[i] = (it, tag, tx, y + rowh - th, tw, th)

    for n, (it, tag, _total) in enumerate(st):
        w, h = _size(it, big)
        tw, th = min(max(CW, width), w * CW), h * CH
        slot = max(tw, len(_label(it, tw))) if pics else tw      # (room for its name under it)
        if x and x + slot > width:
            close()
            y += rowh + lab + (0 if pics else 1)
            x, rowh, row = 0, 0, []
        if max_rows is not None and y + max(rowh, th) + lab > max_rows:
            left = len(st) - n
            break
        row.append(len(out))
        out.append((it, tag, x, y, tw, th))
        x += slot + 1
        rowh = max(rowh, th)
    close()
    return out, max((ty + th + lab for _i, _t, _x, ty, _w, th in out), default=0), left


def height(items, width, big=False, max_rows=None) -> int:
    return tiles(items, width, big, max_rows)[1]


def strip(con, x, y, width, items, *, big=False, layer="over", bg=UI_BG, max_rows=None, centre=False) -> int:
    """Draw a set of things from (x, y), no wider than `width`.  Returns the rows it took."""
    from . import quality
    lay, rows, left = tiles(items, width, big, max_rows)
    if not lay:
        return 0
    pics = icons.on()
    dx = 0
    if centre:
        dx = max(0, (width - max(tx + tw for _i, _t, tx, _y, tw, _h in lay)) // 2)
    for it, tag, tx, ty, tw, th in lay:
        block(con, it, x + dx + tx, y + ty, tw, th, layer=layer, tag=tag, label=not pics)
        if pics:
            con.print(x + dx + tx, y + ty + th, fit(_label(it, tw), max(1, width - tx)),
                      fg=quality.color(it.t) if it.t.kind == "gun" else UI_DIM, bg=bg)
    if left:
        it, tag, tx, ty, tw, th = lay[-1]
        more = f"+{left}"
        mx = x + dx + tx + tw + 1
        if mx + len(more) <= x + width:
            con.print(mx, y + ty + th - 1, more, fg=UI_HI, bg=bg)
        else:
            con.print(x + dx + tx + max(0, tw - len(more)), y + ty + th - (0 if pics else 1), more[:tw], fg=UI_HI,
                      bg=bg)
    return rows


def row_pic(x, y, thing, layer="over", w=ROW_W) -> bool:
    """The picture a list line carries, in `w` cells before its words."""
    key = key_of(thing) if icons.on() else None
    if key is None:
        return False
    icons.pic(x, y, w, 1, icons.oriented(key, w, 1), layer)
    return True


# ============================================================================ the notice over your head
def notice(title, items, at=None, secs=5.0) -> None:
    """Show these things by the player for a few seconds (what lies here, what the section brought in)."""
    items = [i for i in items if i is not None and i.t.kind != "corpse"]
    NOTICE[0] = dict(title=title, items=items, at=at, until=time.monotonic() + secs) if items else None


def current_notice(pos=None):
    """The notice still standing (it goes when its time is up, or when he steps off what it was about)."""
    n = NOTICE[0]
    if n is None:
        return None
    if time.monotonic() > n["until"] or (n["at"] is not None and pos is not None and tuple(pos) != tuple(n["at"])):
        NOTICE[0] = None
        return None
    return n


def draw_notice(con, anchor, n, width=38):
    """A small box of things beside the anchor.  Returns its rectangle."""
    ax, ay = anchor
    bg = (16, 15, 12)
    inner = min(width, max(len(n["title"]) + 2, max((tx + tw for _i, _t, tx, _y, tw, _h in
                                                        tiles(n["items"], width, max_rows=9)[0]), default=0)))
    lay, rows, _left = tiles(n["items"], inner, max_rows=9)
    w, h = inner + 2, rows + 2
    from .render import _view
    vw, vh = _view(con)
    x = ax + 2 if ax + 2 + w < vw else ax - 2 - w
    y = ay - h - 1 if ay - h - 1 >= 0 else ay + 2
    from .anim import arrival                        # (it slides up into place, in a fifth of a second)
    y += int(round(arrival(("kit notice", id(n)), 0.2) * 2))
    y = max(0, min(vh - h, y))
    x = max(0, x)
    con.draw_frame(x, y, w, h, clear=True, fg=(110, 100, 70), bg=bg)
    icons.erase(x, y, w, h)
    con.print(x + 1, y, fit(f" {n['title']} ", w - 2), fg=UI_HI, bg=bg)
    strip(con, x + 1, y + 1, inner, n["items"], bg=bg, max_rows=9)
    return x, y, w, h
