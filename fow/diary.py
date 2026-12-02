"""The little book in the pocket.

A soldier writes down what he can't say.  The diary keeps the run: the first shot, the ground taken, the men
lost beside him, the citations, the promises made to the dying, the camps and the bad mornings.  It starts
with which battle and who he was, and it ends on the death screen, where it is the only continuous account
of the short life just played.

Entries are the game's own voice and the run's real record, not a scoreboard.  Photographs are taken with a
camera and described as the man would describe them: the light, the ground, the faces he can see.
"""
from __future__ import annotations

import html
import os
import textwrap


def _book(game) -> list:
    return game.__dict__.setdefault("diary", [])


def _world_xy(game) -> tuple[int, int] | None:
    p = getattr(game, "player", None)
    if p is None or game.map is None:
        return None
    px, py = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
    land = game.__dict__.get("landscape")
    if land is not None:
        wx, wy = land.world_pos(px, py)
        return int(wx), int(wy)
    return int(px), int(py)


def breadcrumb(game) -> None:
    """Sample the player's world position for the end-of-run route map and chronicle."""
    if game.map is None or game.__dict__.get("domain", "land") != "land":
        return
    pos = _world_xy(game)
    if pos is None:
        return
    trail = game.__dict__.setdefault("run_trail", [])
    if trail:
        lx, ly = trail[-1][0], trail[-1][1]
        if max(abs(pos[0] - lx), abs(pos[1] - ly)) < 10:
            return
    sec = game.sector.name if game.sector is not None else "the field"
    trail.append((pos[0], pos[1], int(game.turn), sec))
    if len(trail) > 400:
        # thin older points by keeping every other older point so start-to-end shape stays intact
        trail[:] = trail[:200:2] + trail[200:]


def entry(game, kind: str, text: str) -> None:
    """Add a line, with the date, place, and world position."""
    if game.map is None:
        return
    try:
        stamp = game.now().strftime("%d %b %H:%M")
    except Exception:
        stamp = "the field"
    sec = game.sector.name if game.sector is not None else "the field"
    pos = _world_xy(game)
    rec = dict(kind=kind, at=game.turn, stamp=stamp, where=sec, text=text)
    if pos is not None:
        rec["wx"], rec["wy"] = pos
    _book(game).append(rec)
    if len(_book(game)) > 300:
        del _book(game)[0]


def start(game) -> None:
    p = game.player
    _book(game).clear()
    game.__dict__["run_trail"] = []
    breadcrumb(game)
    entry(game, "start", f"{game.theatre['battle']}. I am {p.rank_full} {p.name}, {p.role_name.lower()}, "
                         f"{game.side_nation(p.side)} army. I don't know how long this lasts. I'll write it down.")


def photo(game, why="") -> str:
    """A photograph: what is in front of the man, as he would remember it."""
    p = game.player
    from .weather import description
    m = game.map
    near = [a for a in game.actors if a.alive and a is not p and a.side == p.side and
            max(abs(a.x - p.x), abs(a.y - p.y)) <= 4 and a.vehicle is None]
    faces = [a.last_name for a in near[:3]]
    ground = m.tile(p.x, p.y).name if m.in_bounds(p.x, p.y) else "the ground"
    light = "in the dark" if game.is_night() else "in daylight"
    bits = [f"Photograph {light}, {description(game).lower()}", f"the {ground}"]
    if faces:
        bits.append("faces: " + ", ".join(faces))
    if why:
        bits.append(why)
    text = "; ".join(bits) + "."
    entry(game, "photo", text)
    return text


def won(game, name: str) -> None:
    entry(game, "award", f"{name}.")


def lost(game, a) -> None:
    from .people import call_name
    entry(game, "loss", f"{a.rank_short} {call_name(a)} was killed beside me. {a.last_name}'s people are in "
                        f"{a.life['town'] if a.__dict__.get('life') else 'some town I never saw'}.")


def promise(game, text: str) -> None:
    entry(game, "promise", text)


def _svg_route(game) -> str:
    """Build a self-contained inline SVG campaign route map from trail, marks, and diary events."""
    trail: list[tuple[int, int, int, str]] = list(game.__dict__.get("run_trail") or ())
    pos = _world_xy(game)
    if pos is not None and (not trail or (trail[-1][0], trail[-1][1]) != pos):
        trail.append((pos[0], pos[1], int(game.turn), game.sector.name if game.sector else "the field"))
    marks = list(game.__dict__.get("map_marks") or ())
    events = [e for e in _book(game) if "wx" in e and "wy" in e]
    pts = [(t[0], t[1]) for t in trail] + [(m["wx"], m["wy"]) for m in marks if "wx" in m and "wy" in m]
    pts += [(e["wx"], e["wy"]) for e in events]
    if not pts:
        return ""
    xs = [q[0] for q in pts]
    ys = [q[1] for q in pts]
    minx, maxx = min(xs), max(xs)
    miny, maxy = min(ys), max(ys)
    span_x = max(40, maxx - minx)
    span_y = max(30, maxy - miny)
    pad = max(8, int(max(span_x, span_y) * 0.14))
    minx -= pad
    maxx += pad
    miny -= pad
    maxy += pad
    W, H = 760, 360
    scale = min((W - 40) / max(1, maxx - minx), (H - 44) / max(1, maxy - miny))
    ox = (W - (maxx - minx) * scale) / 2
    oy = (H - (maxy - miny) * scale) / 2

    def sx(wx):
        return ox + (wx - minx) * scale

    def sy(wy):
        return oy + (wy - miny) * scale

    out = [f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" class="route-map">',
           f'<rect x="0" y="0" width="{W}" height="{H}" rx="4" fill="#f3ecd8" stroke="#8a7b5c" stroke-width="1.5"/>']
    # subtle grid
    step = 50 if max(span_x, span_y) < 300 else 100
    gx = (minx // step) * step
    while gx <= maxx:
        x = sx(gx)
        if 12 < x < W - 12:
            out.append(f'<line x1="{x:.1f}" y1="12" x2="{x:.1f}" y2="{H - 12}" stroke="#dfd5bc" stroke-width="1"/>')
        gx += step
    gy = (miny // step) * step
    while gy <= maxy:
        y = sy(gy)
        if 12 < y < H - 12:
            out.append(f'<line x1="12" y1="{y:.1f}" x2="{W - 12}" y2="{y:.1f}" stroke="#dfd5bc" stroke-width="1"/>')
        gy += step
    # route polyline
    if len(trail) >= 2:
        poly = " ".join(f"{sx(t[0]):.1f},{sy(t[1]):.1f}" for t in trail)
        out.append(f'<polyline points="{poly}" fill="none" stroke="#365978" stroke-width="2.4" stroke-dasharray="6,3"/>')
    # grease-pencil marks
    mk_col = {"danger": "#b83a2c", "rally": "#2b6b3e", "cover": "#386b8f", "cache": "#9c7221", "casualty": "#7a2c2c"}
    for m in marks[:60]:
        if "wx" not in m or "wy" not in m:
            continue
        x, y = sx(m["wx"]), sy(m["wy"])
        c = mk_col.get(m.get("kind"), "#666")
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="none" stroke="{c}" stroke-width="1.6"/>')
    # key events
    for e in events:
        k = e.get("kind")
        if k not in ("first", "loss", "ground", "award", "death"):
            continue
        x, y = sx(e["wx"]), sy(e["wy"])
        if k == "death":
            out.append(f'<path d="M{x-6:.1f},{y-6:.1f} L{x+6:.1f},{y+6:.1f} M{x+6:.1f},{y-6:.1f} L{x-6:.1f},{y+6:.1f}" stroke="#a61e1e" stroke-width="2.6"/>')
        elif k == "loss":
            out.append(f'<path d="M{x:.1f},{y-5:.1f} V{y+5:.1f} M{x-3.5:.1f},{y-1.5:.1f} H{x+3.5:.1f}" stroke="#6c2a2a" stroke-width="1.8"/>')
        elif k == "ground":
            out.append(f'<rect x="{x-4:.1f}" y="{y-4:.1f}" width="8" height="8" fill="#467346" stroke="#1e351e" stroke-width="1"/>')
        else:
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.2" fill="#b47d1e"/>')
    if trail:
        x0, y0 = sx(trail[0][0]), sy(trail[0][1])
        out.append(f'<circle cx="{x0:.1f}" cy="{y0:.1f}" r="5" fill="#2c5e3a" stroke="#f3ecd8" stroke-width="1.5"/>')
        x1, y1 = sx(trail[-1][0]), sy(trail[-1][1])
        dead = getattr(game.player, "alive", True) is False
        out.append(f'<circle cx="{x1:.1f}" cy="{y1:.1f}" r="5" fill="{"#a61e1e" if dead else "#264e70"}" stroke="#f3ecd8" stroke-width="1.5"/>')
    # compass & scale bar (1 tile = 2m)
    bar_m = 100 if max(span_x, span_y) * 2 < 800 else 200 if max(span_x, span_y) * 2 < 2000 else 500
    bar_px = (bar_m / 2.0) * scale
    out.append(f'<text x="{W - 28}" y="28" font-family="serif" font-size="13" font-weight="bold" fill="#524634">N ↑</text>')
    out.append(f'<line x1="20" y1="{H - 18}" x2="{20 + min(200, bar_px):.1f}" y2="{H - 18}" stroke="#524634" stroke-width="2"/>')
    out.append(f'<text x="20" y="{H - 23}" font-family="monospace" font-size="11" fill="#524634">{bar_m} m</text>')
    out.append("</svg>")
    return "\n".join(out)


def export_chronicle(game) -> str | None:
    """Export a self-contained illustrated HTML campaign chronicle beside the text diary."""
    p = getattr(game, "player", None)
    if p is None:
        return None
    home = os.environ.get("FOW_HOME") or os.path.expanduser("~/.fogofwar")
    try:
        d = os.path.join(home, "diaries")
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, game.now().strftime("%Y%m%d-%H%M") + f"-{p.last_name.lower()}-chronicle.html")
        esc = html.escape
        svg = _svg_route(game)
        from . import reportcard
        rep = reportcard.lines(game)
        try:
            from .awards import records
            awards = records(game.command, p.nation)
        except Exception:
            awards = []
        aw_html = []
        for a in awards:
            nm = esc(str(a.get("name", "")))
            cit = esc(str(a.get("citation") or a.get("why") or ""))
            aw_html.append(f'<div class="award"><strong>{nm}</strong><p>{cit}</p></div>')
        rep_html = "".join(f'<p class="rep-{esc(tone or "std")}">{esc(txt)}</p>' for txt, tone in rep if txt)
        ent_html = "".join(
            f'<div class="entry"><span class="stamp">{esc(e.get("stamp", ""))} — {esc(e.get("where", ""))}</span>'
            f'<p>{esc(e.get("text", ""))}</p></div>'
            for e in _book(game)
        )
        status = "Killed in Action" if not p.alive else "Survived"
        body = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{esc(p.rank_full)} {esc(p.name)} — Fog of War Chronicle</title>
<style>
body{{background:#e9e1cc;color:#2a241b;font-family:Georgia,serif;max-width:840px;margin:2rem auto;padding:0 1.2rem;line-height:1.55}}
.sheet{{background:#f7f2e3;border:1px solid #9d8d6c;padding:2rem;box-shadow:0 4px 20px rgba(0,0,0,.12)}}
h1{{margin:0 0 .2rem;font-size:1.75rem;letter-spacing:.03em}}
h2{{border-bottom:1px solid #bba986;padding-bottom:.25rem;margin-top:1.8rem;font-size:1.1rem;text-transform:uppercase;letter-spacing:.08em;color:#554834}}
.meta{{color:#5a4d3a;font-size:.95rem;margin-bottom:1.2rem}}
.route-map{{width:100%;height:auto;display:block;margin:.8rem 0}}
.legend{{font-size:.82rem;color:#5c503c;margin-bottom:1rem}}
.entry{{margin:.7rem 0;padding-left:.8rem;border-left:2px solid #c2b28f}}
.stamp{{display:block;font-family:monospace;font-size:.82rem;color:#6c5c43}}
.award{{background:#efe7d1;border-left:4px solid #9c7221;padding:.5rem .9rem;margin:.6rem 0}}
.rep-dim{{color:#645742}}
.rep-good{{color:#2d5a34}}
.rep-bad{{color:#8e2a23}}
</style></head><body><div class="sheet">
<h1>{esc(p.rank_full)} {esc(p.name)}</h1>
<div class="meta">{esc(game.theatre.get('name', ''))}: {esc(game.theatre.get('battle', ''))} · {esc(p.role_name)} · {esc(status)}</div>
{('<h2>Ground Covered</h2>' + svg + '<div class="legend">Green dot: start · Dashed blue: route · Circles: grease-pencil marks · Squares: ground taken · Crosses: fallen comrades / end</div>') if svg else ''}
{('<h2>Decorations &amp; Citations</h2>' + ''.join(aw_html)) if aw_html else ''}
<h2>After Action Record</h2>{rep_html}
<h2>Pocket Diary</h2>{ent_html or '<p>No entries recorded.</p>'}
</div></body></html>"""
        with open(path, "w", encoding="utf-8") as f:
            f.write(body)
        return path
    except OSError:
        return None


def export(game) -> str | None:
    """Write the diary out beside the saves at the end; a run leaves something behind."""
    p = game.player
    home = os.environ.get("FOW_HOME") or os.path.expanduser("~/.fogofwar")
    try:
        d = os.path.join(home, "diaries")
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, game.now().strftime("%Y%m%d-%H%M") + f"-{p.last_name.lower()}.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"FOG OF WAR - the diary of {p.rank_full} {p.name}\n")
            f.write(f"{game.theatre['name']}: {game.theatre['battle']}\n\n")
            for e in _book(game):
                f.write(f"{e['stamp']} - {e['where']}\n{textwrap.fill(e['text'], 88)}\n\n")
        return path
    except OSError:
        return None
