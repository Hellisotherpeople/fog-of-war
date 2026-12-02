"""Layered rendering on the SDL renderer.

Layers, bottom to top:
  1. the UI console (text: side panel, log)
  2. map layers clipped to the map area - sprites (terrain, decals/items, units,
     effects, filters) or, in ASCII mode, the map drawn as text in a zoomed font
  3. an overlay text console with transparent background (popups, tooltips, bubbles, cursor)

Text is rasterised at exactly the cell size the window allows, so it stays crisp
at any window size and on HiDPI displays.  Zooming changes the size of a map cell;
the map's sprite or font atlas is rebuilt at exactly that size (it takes a few ms),
so the map is crisp at every zoom level while the interface stays the same size.
"""
from __future__ import annotations

import math

import numpy as np
import tcod
import tcod.render
import tcod.sdl.render

from . import fonts
from .constants import LOG_H, PANEL_W, SCREEN_H, SCREEN_W, VIEW_H, VIEW_W

ZOOM_MIN = {"sprites": 0.45, "ascii": 0.5}
ZOOM_MAX = {"sprites": 4.0, "ascii": 3.0}
ZOOM_STEP = 1.15
MAX_COLS = 220
MAX_ROWS = 80


class Graphics:
    def __init__(self, ctx, settings):
        self.ctx = ctx
        self.renderer = ctx.sdl_renderer
        self.settings = settings
        self.out_size = None
        self.cell = (10, 16)
        self.origin = (0, 0)
        self._last_origin = (0, 0)
        self.cols = SCREEN_W
        self.rows = SCREEN_H
        self.text_ts = None
        self.text_atlas = None
        self._renders = {}
        self.sprite_px = 0
        self.sprite_bank = None
        self.sprite_atlas = None
        self.map_cell = (10, 16)        # pixels per map cell on screen
        self.map_font_atlas = None
        self._map_font_key = None
        self._font_key = None
        self._sprite_key = None
        self._pics = {}                 # painted pictures (icons.py), as textures, by (key, width, height)
        self._sprite_ts = None          # the tileset the map is drawn with now
        self._loose = {}                # sprites drawn off the grid (a man between two tiles), as textures by codepoint
        from . import icons
        icons.ENABLED = True
        self.check_resize(force=True)

    # ------------------------------------------------------------ layout
    def check_resize(self, force=False) -> bool:
        out = tuple(self.renderer.output_size)
        wide = bool(self.settings.get("widescreen_view", True))
        if out == self.out_size and wide == self.__dict__.get("_wide_flag") and not force:
            return False
        self.out_size = out
        self._wide_flag = wide
        self._layout()
        return True

    def _layout(self):
        assert self.out_size is not None
        W, H = self.out_size
        cw = max(6, W // SCREEN_W)
        ch = max(10, H // SCREEN_H)
        # keep text proportions pleasant
        ch = min(ch, int(cw * 2.25))
        cw = min(cw, int(ch * 0.62))
        self.cell = (cw, ch)
        if self.settings.get("widescreen_view", True):
            self.cols = max(SCREEN_W, min(MAX_COLS, W // cw))
            self.rows = max(SCREEN_H, min(MAX_ROWS, H // ch))
        else:
            self.cols = SCREEN_W
            self.rows = SCREEN_H
        self.origin = ((W - cw * SCREEN_W) // 2, (H - ch * SCREEN_H) // 2)
        self._last_origin = self.origin
        key = (self.settings["font"], cw, ch)
        if key != self._font_key:
            self._font_key = key
            self.text_ts = fonts.make_tileset(self.settings["font"], cw, ch)
            self.text_atlas = tcod.render.SDLTilesetAtlas(self.renderer, self.text_ts)
            self._renders = {k: v for k, v in self._renders.items() if k[1] != "text"}
        self._sprite_layout()

    def origin_for(self, ui) -> tuple[int, int]:
        W, H = self.out_size or (SCREEN_W * self.cell[0], SCREEN_H * self.cell[1])
        cw, ch = self.cell
        return max(0, (W - cw * ui.width) // 2), max(0, (H - ch * ui.height) // 2)

    def view_dims(self, ui=None) -> tuple[int, int]:
        if ui is not None:
            return max(40, ui.width - PANEL_W), max(20, ui.height - LOG_H)
        if self.settings.get("widescreen_view", True):
            return max(VIEW_W, self.cols - PANEL_W), max(VIEW_H, self.rows - LOG_H)
        return VIEW_W, VIEW_H

    def display_mode(self) -> str:
        dm = self.settings.get("display_mode")
        if dm in ("sprites", "counters", "ascii"):
            # Respect explicit legacy sprites=False if display_mode was never switched
            if dm == "sprites" and not self.settings.get("sprites", True):
                return "ascii"
            return dm
        return "sprites" if self.settings.get("sprites", True) else "ascii"

    def _sprite_layout(self):
        """(Re)build whatever the map is drawn with, at the current zoom."""
        cw, ch = self.cell
        s = max(6, int(round(ch * self.zoom_value("sprites"))))
        self.sprite_px = s
        if self.display_mode() != "ascii":
            if self._sprite_key != s:
                from .preload import cached_bank
                if self.sprite_bank is None:
                    self.sprite_bank = cached_bank()
                ts = self.sprite_bank.build(s)
                self.sprite_atlas = tcod.render.SDLTilesetAtlas(self.renderer, ts)
                self._sprite_ts = ts
                self._loose = {}
                self._sprite_key = s
                self._renders = {k: v for k, v in self._renders.items() if k[1] != "sprite"}
            self.map_cell = (s, s)
        else:
            z = self.zoom_value("ascii")
            mw, mh = max(3, int(round(cw * z))), max(5, int(round(ch * z)))
            key = (self.settings["font"], mw, mh)
            if key != self._map_font_key:
                self._map_font_key = key
                ts = self.text_ts if ((mw, mh) == (cw, ch) and self.text_ts is not None) else fonts.make_tileset(self.settings["font"], mw, mh)
                self.map_font_atlas = tcod.render.SDLTilesetAtlas(self.renderer, ts)
                self._renders = {k: v for k, v in self._renders.items() if k[1] != "mapfont"}
            self.map_cell = (mw, mh)

    def _zoom_key(self, mode=None):
        mode = mode or ("sprites" if self.display_mode() != "ascii" else "ascii")
        return mode, ("zoom" if mode == "sprites" else "zoom_ascii")

    def zoom_value(self, mode=None) -> float:
        mode, key = self._zoom_key(mode)
        return float(self.settings.get(key, 1.4 if mode == "sprites" else 1.0))

    def set_zoom(self, z):
        mode, key = self._zoom_key()
        self.settings[key] = max(ZOOM_MIN[mode], min(ZOOM_MAX[mode], z))
        self.settings.save()
        self._sprite_layout()

    def zoom_step(self, steps: int):
        """Zoom in (positive) or out (negative) a notch.  Returns the new zoom."""
        self.set_zoom(self.zoom_value() * ZOOM_STEP ** steps)
        return self.zoom_value()

    def sprites_on(self) -> bool:
        return self.display_mode() != "ascii" and self.sprite_atlas is not None

    def counters_on(self) -> bool:
        return self.display_mode() == "counters" and self.sprite_atlas is not None

    def set_display_mode(self, mode: str):
        if mode not in ("sprites", "counters", "ascii"):
            mode = "sprites"
        self.settings["display_mode"] = mode
        self.settings["sprites"] = (mode != "ascii")
        self.settings.save()
        if mode != "ascii":
            self._sprite_key = None
        self._sprite_layout()

    def enable_sprites(self, on: bool):
        self.set_display_mode("sprites" if on else "ascii")

    def map_view_size(self, ui=None) -> tuple[int, int]:
        """How many map tiles fit in the map area at the current zoom (a partial cell counts)."""
        cw, ch = self.cell
        mw, mh = self.map_cell
        vw, vh = self.view_dims(ui)
        return max(8, -(-(vw * cw) // mw)), max(6, -(-(vh * ch) // mh))

    def map_scale(self) -> tuple[float, float]:
        """UI text cells per map cell."""
        cw, ch = self.cell
        mw, mh = self.map_cell
        return mw / cw, mh / ch

    def text_to_map_cell(self, tx: float, ty: float) -> tuple[int, int]:
        sx, sy = self.map_scale()
        return math.floor(tx / sx), math.floor(ty / sy)

    def pixel_to_cell(self, x: float, y: float) -> tuple[float, float]:
        try:
            px, py = self.renderer.coordinates_from_window((x, y))
        except Exception:
            px, py = x, y
        ox, oy = self._last_origin
        cw, ch = self.cell
        return (px - ox) / cw, (py - oy) / ch

    # ------------------------------------------------------------ drawing
    def _render(self, name, kind, console):
        key = (name, kind, console.width, console.height)
        r = self._renders.get(key)
        if r is None:
            atlas = {"text": self.text_atlas, "sprite": self.sprite_atlas, "mapfont": self.map_font_atlas}[kind]
            assert atlas is not None
            r = tcod.render.SDLConsoleRender(atlas)
            self._renders[key] = r
        return r.render(console)

    def present(self, ui, layers=None, overlay=None, map_offset=None):
        """Draw the UI, then the map layers (shifted by a sub-cell pixel offset for smooth scrolling)."""
        r = self.renderer
        self.check_resize()
        from . import icons
        icons.SHOW = bool(self.settings.get("pictures", True))
        r.draw_color = (0, 0, 0, 255)
        r.clear()
        ox, oy = self.origin_for(ui)
        self._last_origin = (ox, oy)
        cw, ch = self.cell
        vw_c, vh_c = self.view_dims(ui)
        self._pictures(icons.FRAME["under"], ox, oy)        # (beneath the text: the console's cells there are see-through)
        tex = self._render("ui", "text", ui)
        r.copy(tex, dest=(ox, oy, ui.width * cw, ui.height * ch))
        self._pictures(icons.FRAME["ui"], ox, oy)
        if layers:
            kind = "sprite" if self.sprites_on() else "mapfont"
            mw, mh = self.map_cell
            dx, dy = (int(round(map_offset[0])), int(round(map_offset[1]))) if map_offset else (0, 0)
            clip = (ox, oy, vw_c * cw, vh_c * ch)
            r.clip_rect = clip
            loose = getattr(layers, "loose", None) if kind == "sprite" else None
            shift = getattr(layers, "shift", None) or {}
            for i, con in enumerate(layers):
                if con is None:
                    continue
                if i == 0 or con.ch.any() or con.rgba["bg"][..., 3].any():
                    # (a layer with nothing on it this frame - no vehicles, no smoke, no filter - isn't
                    # rendered or blended at all: most frames that is half the stack)
                    tex = self._render(f"layer{i}", kind, con)
                    sh = shift.get(i)            # (a whole layer leaning a little: smoke in the wind)
                    r.copy(tex, dest=(ox - dx + (int(sh[0] * mw) if sh else 0), oy - dy + (int(sh[1] * mh) if sh else 0),
                                      con.width * mw, con.height * mh))
                if loose and loose.get(i):
                    self._draw_loose(loose[i], ox - dx, oy - dy, mw, mh)
            r.clip_rect = None
        if overlay is not None:
            tex = self._render("overlay", "text", overlay)
            r.copy(tex, dest=(ox, oy, overlay.width * cw, overlay.height * ch))
        self._pictures(icons.FRAME["over"], ox, oy)
        icons.clear()
        from . import anim
        anim.frame_done()                        # (the governor times the frame's work, not the wait for the screen)
        r.present()

    def _draw_loose(self, items, ox, oy, mw, mh):
        """Sprites that aren't on the grid just now: a man halfway between two tiles, a turret halfway round,
        a puff of exhaust.  Each is (codepoint, x, y, rgba, angle, scale, pivot), x and y in map cells."""
        r = self.renderer
        ts = self._sprite_ts
        if ts is None:
            return
        gen = getattr(self.sprite_bank, "recycled", 0)
        if gen != self.__dict__.get("_loose_gen"):
            stale = getattr(self.sprite_bank, "recycled_cps", None)
            if stale:
                for cp_ in list(stale):
                    self._loose.pop(cp_, None)
                stale.clear()
            else:
                self._loose.clear()
            self._loose_gen = gen
        if len(self._loose) > 1500:
            self._loose.clear()
        for cp, x, y, rgba, ang, sc, piv in items:
            tex = self._loose.get(cp)
            if tex is None:
                try:
                    tex = r.upload_texture(np.ascontiguousarray(ts.get_tile(cp)))
                    tex.blend_mode = tcod.sdl.render.BlendMode.BLEND
                except Exception:
                    tex = False
                self._loose[cp] = tex
            if not tex:
                continue
            tex.color_mod = (max(0, min(255, int(rgba[0]))),
                             max(0, min(255, int(rgba[1]))),
                             max(0, min(255, int(rgba[2]))))
            tex.alpha_mod = max(0, min(255, int(rgba[3])))
            w, h = mw * sc, mh * sc
            px = ox + int(round(x * mw - (w - mw) / 2))
            py = oy + int(round(y * mh - (h - mh) / 2))
            if ang:
                r.copy(tex, dest=(px, py, w, h), angle=ang, center=(piv[0] * w, piv[1] * h) if piv else None)
            else:
                r.copy(tex, dest=(px, py, w, h))

    def _pictures(self, lst, ox=None, oy=None):
        """Paint (or fetch) and draw this frame's pictures, each over its rectangle of text cells."""
        if not lst:
            return
        from . import icons
        r = self.renderer
        if ox is None or oy is None:
            ox, oy = self._last_origin
        cw, ch = self.cell
        pics = self._pics
        if len(pics) > 900:
            # the ones not drawn for longest go (every man has his own face now: looking along a company must
            # not throw away the kit pictures with them)
            for old in list(pics)[:300]:
                del pics[old]
        for x, y, w, h, key in lst:
            pw, ph = int(w * cw), int(h * ch)
            k = (key, pw, ph)
            tex = pics.pop(k, None)
            if tex is not None:
                pics[k] = tex                     # (drawn just now: to the back of the queue)
            else:
                try:
                    a = icons.paint(key, pw, ph)
                except Exception:
                    import os
                    if os.environ.get("FOW_DEBUG"):
                        raise
                    a = None                      # (a picture that won't paint is left out, not a crash)
                if a is None:
                    self._pics[k] = False
                    continue
                tex = r.upload_texture(a)
                tex.blend_mode = tcod.sdl.render.BlendMode.BLEND
                self._pics[k] = tex
            if tex:
                r.copy(tex, dest=(ox + int(x * cw), oy + int(y * ch), pw, ph))
