"""A man's face, painted from his looks (looks.py): the picture you get when you look at him.

The key carries the face as a short code and how he is today, and that is all this needs: a skull of his
width and jaw, his eyes where his are, his nose and mouth, lit from the upper left so it has form at ninety
pixels; then his hair as the army cut it, what grows on his chin, his helmet or cap over it, and the day's
blood, dirt and weariness on top.  Nothing here is kept: the same key paints the same face.

Everything is in the head's own units - 0 down to 1 is the picture's height, x is measured from the middle
of the face - on the canvas icons.py hands over, three times the size it is shown.
"""
from __future__ import annotations

import math
import random
import zlib

ZOOM = 1.1                                                            # (the head fills the frame: collar, not chest)
HAT_COLOUR = {"m1": (86, 92, 60), "brodie": (104, 100, 68), "stahlhelm": (86, 90, 80), "ssh40": (74, 90, 62),
              "type90": (122, 112, 72), "adrian": (92, 100, 108), "it": (102, 104, 84), "tank": (58, 50, 42)}
ADRIAN = {"france": (92, 100, 108), "poland": (92, 96, 70), "romania": (96, 98, 76)}
STAHL = {"finland": (92, 98, 90), "china": (88, 96, 92), "hungary": (98, 98, 74)}
BAND = {"ussr": (150, 44, 52), "germany": (52, 70, 58), "japan": (168, 44, 40), "italy": (70, 72, 60)}
STAND = ("ussr", "japan", "china")                                   # a collar that stands and closes
OPEN = ("usa", "italy", "australia", "newzealand")                    # one worn open over a shirt
BERET = ("uk", "canada", "newzealand", "india", "australia", "france", "poland")
PEAKED_CAP = ("germany", "japan", "china", "finland")                 # a cloth field cap with a peak
BACK = {"friend": (36, 48, 40), "enemy": (52, 36, 33), "own": (52, 47, 30)}
WHITE = (236, 234, 226, 255)
CROSS = (176, 40, 34, 255)
LINEN = (228, 224, 210)


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _lerp(a, b, t):
    return a + (b - a) * t


def _curve(pts, closed=False, n=6):
    """A smooth line through the points (Catmull-Rom)."""
    m = len(pts)
    out = []
    for i in range(m if closed else m - 1):
        if closed:
            p0, p1, p2, p3 = pts[(i - 1) % m], pts[i], pts[(i + 1) % m], pts[(i + 2) % m]
        else:
            p0, p1, p2, p3 = pts[max(0, i - 1)], pts[i], pts[i + 1], pts[min(m - 1, i + 2)]
        for k in range(n):
            u = k / n
            u2, u3 = u * u, u * u * u
            out.append(tuple(0.5 * (2 * p1[j] + (p2[j] - p0[j]) * u + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * u2 +
                                    (3 * p1[j] - p0[j] - 3 * p2[j] + p3[j]) * u3) for j in (0, 1)))
    if not closed:
        out.append(tuple(pts[-1]))
    return out


def _both(right):
    """A shape drawn down its right side from the top, made whole: up the left side again."""
    return list(right) + [(-x, y) for x, y in reversed(right) if abs(x) > 1e-9]


def _arch(right, n=6):
    """An open curve over the top, from the left end of a right-hand half to its right end."""
    return _curve([(-x, y) for x, y in reversed(right)] + list(right[1:]), n=n)


class _Art:
    """The canvas in the head's units, with soft sheets for light and shade."""

    def __init__(self, c, zoom):
        from PIL import Image, ImageDraw
        self.Image, self.Draw = Image, ImageDraw
        self.img = c.img
        self.size = c.img.size
        self.s = c.s * zoom
        self.x0 = c.ox + c.width * c.s / 2
        self.y0 = c.oy
        self.half = c.width / 2 / zoom
        self.box = (c.ox, c.oy, c.ox + c.width * c.s, c.oy + c.s)
        self.d = ImageDraw.Draw(self.img)
        self.ov = None
        self.od = None

    def px(self, pts):
        s, x0, y0 = self.s, self.x0, self.y0
        return [(x0 + x * s, y0 + y * s) for x, y in pts]

    def w(self, width):
        return max(1, int(round(width * self.s)))

    # ---- straight on to the picture (or on to the sheet given)
    def poly(self, pts, fill, d=None):
        (d or self.d).polygon(self.px(pts), fill=fill)

    def ell(self, cx, cy, rx, ry, fill, d=None):
        (a, b), (e, f) = self.px([(cx - rx, cy - ry), (cx + rx, cy + ry)])
        (d or self.d).ellipse((a, b, e, f), fill=fill)

    def line(self, pts, fill, width, d=None):
        d = d or self.d
        p = self.px(pts)
        w = self.w(width)
        d.line(p, fill=fill, width=w, joint="curve")
        if w > 2:
            r = w / 2 - 0.5
            for x, y in (p[0], p[-1]):
                d.ellipse((x - r, y - r, x + r, y + r), fill=fill)

    # ---- see-through ink: drawn on a clear sheet, laid over when the group is done
    def ink(self):
        if self.ov is None:
            self.ov = self.Image.new("RGBA", self.size, (0, 0, 0, 0))
            self.od = self.Draw.Draw(self.ov)
        return self.od

    def dry(self, clip=None):
        if self.ov is not None:
            if clip is not None:
                from PIL import ImageChops
                self.ov.putalpha(ImageChops.multiply(self.ov.getchannel("A"), clip))
            self.img.alpha_composite(self.ov)
            self.ov = self.od = None

    # ---- soft light and shade: a grey sheet of how much, blurred, and a colour put through it
    def sheet(self):
        im = self.Image.new("L", self.size, 0)
        return im, self.Draw.Draw(im)

    def glaze(self, sheet, colour, clip=None, blur=0.016, grain=None):
        from PIL import ImageChops, ImageFilter
        if blur:
            sheet = sheet.filter(ImageFilter.GaussianBlur(max(1.0, blur * self.s)))
        if clip is not None:
            sheet = ImageChops.multiply(sheet, clip)
        if grain is not None:
            sheet = ImageChops.multiply(sheet, grain)
        self.img.paste(tuple(colour) + (255,), (0, 0), sheet)

    def grit(self, rnd, lo=110):
        """A sheet of grain: what makes a shadow on the jaw into stubble, and a smear into dirt."""
        import numpy as np
        g = np.random.default_rng(rnd.randrange(1 << 30)).integers(lo, 256, (self.size[1], self.size[0]), dtype=np.uint8)
        return self.Image.fromarray(g, "L")


def paint(c, arg):
    """arg: code|nation|headgear|flags|side.  flags, comma: dead down blood bandage headband burn soot pale
    eyes medic tired pain fear dirt1 dirt2 stub1 stub2 stub3.  side: friend, enemy, own."""
    from PIL import Image, ImageDraw
    from . import looks
    from .icons import UNIFORM
    code, nat, hat, flags, side = (arg.split("|") + [""] * 5)[:5]
    t = looks.decode(code)
    f = set(x for x in flags.split(",") if x)
    q = lambda k: t[k] / 9.0
    fem = t["sex"] == 1
    age = t["age"]
    dead, shut = "dead" in f, bool(f & {"down", "eyes"})
    rnd = random.Random(zlib.crc32(code.encode()))
    A = _Art(c, ZOOM)
    half = A.half

    # ---------------------------------------------------------------- colours
    skin = looks.skin(t["origin"], t["tone"], t["ruddy"])
    if dead:
        skin = _mix(skin, (150, 150, 146), 0.62)
    elif "pale" in f:
        skin = _mix(skin, (190, 198, 204), 0.42)
    dark = (int(skin[0] * 0.5), int(skin[1] * 0.38), int(skin[2] * 0.34))
    lite = _mix(skin, (255, 246, 230), 0.55)
    edge = (int(skin[0] * 0.36), int(skin[1] * 0.27), int(skin[2] * 0.25))
    hairc = looks.hair_colour(t["hair"], t["grey"])
    hair_d = _mix(hairc, (0, 0, 0), 0.4)
    hair_l = _mix(hairc, (255, 240, 214), 0.3)
    cloth = UNIFORM.get(nat, (86, 84, 76))
    cloth_d = _mix(cloth, (0, 0, 0), 0.32)
    cloth_l = _mix(cloth, (255, 250, 230), 0.14)
    back = BACK.get(side, (38, 38, 36))

    # ---------------------------------------------------------------- the skull
    build = t["build"]
    fw = _lerp(0.174, 0.208, q("width")) * (0.95 if fem else 1.0)
    fw *= 1 + (t["flesh"] - 4) * 0.006 + (0.02 if build == 4 else -0.012 if build == 3 else 0.0)
    cran = fw * _lerp(1.0, 0.94, q("cheek"))
    jw = fw * (_lerp(0.7, 0.85, q("jaw")) if fem else _lerp(0.72, 0.93, q("jaw")))
    jw += (t["flesh"] - 4) * 0.003 + (0.006 if age >= 4 else 0.0)
    cw = fw * (_lerp(0.25, 0.38, q("chin_w")) if fem else _lerp(0.34, 0.52, q("chin_w")))
    y_top, y_eye = 0.135, 0.435
    y_nose = y_eye + _lerp(0.1, 0.13, q("nose_l")) * (0.96 if fem else 1.0)
    y_mouth = y_nose + _lerp(0.052, 0.072, q("length"))
    y_chin = y_mouth + _lerp(0.094, 0.134, q("chin_l")) * (0.9 if fem else 1.0)
    yj = y_mouth + (0.004 if fem else 0.022)
    full = (t["flesh"] - 4) * 0.0035
    dome = [(0.0, y_top), (cran * 0.5, y_top + 0.012), (cran * 0.86, y_top + 0.056), (cran, y_top + 0.14),
            (cran, y_eye - 0.06)]
    right = dome + [(fw, y_eye + 0.04), (_lerp(fw, jw, 0.5) + full, _lerp(y_eye + 0.04, yj, 0.55)), (jw + full, yj),
                    (_lerp(jw, cw, 0.54) + full * 0.6, _lerp(yj, y_chin, 0.62)), (cw * 0.62, y_chin - 0.007),
                    (0.0, y_chin)]
    head = _curve(_both(right), closed=True, n=6)
    nk = jw * (0.58 if fem else 0.72) + (0.014 if build == 4 else -0.008 if build == 3 else 0.0)
    slope = {4: -0.016, 3: 0.016, 1: 0.008}.get(build, 0.0) + (0.016 if fem else 0.0)
    eo = _lerp(0.0, 0.014, q("ear_out"))
    ear_y0, ear_y1 = y_eye - 0.03, y_nose + 0.002
    ear_ry = (ear_y1 - ear_y0) / 2 * _lerp(0.86, 1.1, q("ear"))

    def ears(d, fill, inner=None):
        for sx in (-1, 1):
            x = sx * (fw + 0.001 + eo * 0.6)
            A.ell(x, (ear_y0 + ear_y1) / 2, 0.012 + eo * 0.7, ear_ry, fill, d)
            if inner is not None:
                A.ell(x + sx * 0.002, (ear_y0 + ear_y1) / 2 - 0.004, 0.005 + eo * 0.4, ear_ry * 0.6, inner, d)

    neck = [(-nk, yj - 0.03), (-nk * 1.1, 0.86), (0.0, 0.93), (nk * 1.1, 0.86), (nk, yj - 0.03)]
    flesh, fd = A.sheet()                                    # where there is skin: shade stays inside it
    A.poly(head, 255, fd)
    A.poly(neck, 255, fd)
    ears(fd, 255)

    # ---------------------------------------------------------------- behind him
    A.d.rectangle(A.box, fill=back + (255,))
    glow, gd = A.sheet()
    A.ell(-0.06, 0.36, 0.3, 0.36, 64, gd)
    A.glaze(glow, _mix(back, (255, 250, 235), 0.5), blur=0.08)
    cut = looks.CUTS[t["cut"]] if t["cut"] < len(looks.CUTS) else "short"
    long_hair = fem and cut in ("bob", "rolls", "back", "braids")
    if long_hair and cut != "braids":
        # a woman's hair behind her head and neck: to the jaw, or pinned up at the nape - off the collar
        out = fw + {"bob": 0.058, "rolls": 0.04}.get(cut, 0.03)
        low = y_mouth + {"bob": 0.05, "rolls": 0.004}.get(cut, -0.02)
        back_ = [(0.0, y_top - 0.028), (cran * 0.75, y_top - 0.01), (out * 0.98, y_eye - 0.1), (out + 0.006, y_eye + 0.03),
                 (out, low - 0.05), (out - 0.02, low), (fw * 0.6, low + 0.012), (0.0, low - 0.01)]
        A.poly(_curve(_both(back_), closed=True), hair_d + (255,))

    # ---------------------------------------------------------------- shoulders and collar
    A.poly(neck, skin + (255,))
    ears(None, _mix(skin, dark, 0.2) + (255,), _mix(skin, dark, 0.55) + (255,))
    sh_y = 0.865 + slope
    cy = 0.79                                            # where the collar meets the neck
    A.poly([(-half - 0.02, 1.0), (-half - 0.02, sh_y + 0.03), (-nk * 2.1, sh_y - 0.03), (-nk * 1.14, cy + 0.006),
            (-nk * 0.5, cy + 0.08), (0.0, cy + 0.14), (nk * 0.5, cy + 0.08), (nk * 1.14, cy + 0.006),
            (nk * 2.1, sh_y - 0.03), (half + 0.02, sh_y + 0.03), (half + 0.02, 1.0)], cloth + (255,))
    shade, sd = A.sheet()
    A.poly([(0.04, cy + 0.03), (half, cy + 0.03), (half, 1.0), (0.1, 1.0)], 84, sd)
    A.glaze(shade, cloth_d, blur=0.03)
    if nat in STAND:
        band = [(-nk * 1.14, cy - 0.012), (nk * 1.14, cy - 0.012), (nk * 1.22, cy + 0.06), (0.0, cy + 0.082),
                (-nk * 1.22, cy + 0.06)]
        A.poly(band, cloth_l + (255,))
        A.line([(0.0, cy - 0.002), (0.0, cy + 0.082)], cloth_d + (255,), 0.007)
        tab = {"ussr": (150, 40, 50), "japan": (170, 40, 36)}.get(nat)
        if tab:
            for sx in (-1, 1):
                A.poly([(sx * nk * 0.24, cy + 0.016), (sx * nk * 0.98, cy + 0.004), (sx * nk * 1.04, cy + 0.046),
                        (sx * nk * 0.26, cy + 0.062)], tab + (255,))
        A.line(band + band[:1], cloth_d + (255,), 0.006)
    else:
        op = nat in OPEN
        for sx in (-1, 1):
            leaf = [(sx * nk * 1.12, cy), (sx * nk * (0.36 if op else 0.1), cy + (0.058 if op else 0.046)),
                    (sx * nk * (0.92 if op else 0.74), cy + (0.15 if op else 0.124)), (sx * nk * 1.78, cy + 0.07)]
            A.poly(leaf, ((62, 78, 66) if nat == "germany" else cloth_l) + (255,))
            if nat == "germany":                         # (the Litzen on a dark green collar)
                A.line([(sx * nk * 0.66, cy + 0.052), (sx * nk * 1.2, cy + 0.07)], (190, 190, 180, 255), 0.011)
            A.line(leaf + leaf[:1], cloth_d + (255,), 0.006)
        if op:
            A.poly([(-nk * 0.5, cy + 0.08), (0.0, cy + 0.15), (nk * 0.5, cy + 0.08), (0.0, cy + 0.11)],
                   (150, 146, 120, 255))
    if "medic" in f:                                     # the brassard
        x = -half + 0.004
        A.poly([(x, 0.83), (x + 0.09, 0.822), (x + 0.09, 0.9), (x, 0.91)], WHITE)
        A.poly([(x + 0.034, 0.834), (x + 0.056, 0.832), (x + 0.056, 0.892), (x + 0.034, 0.894)], CROSS)
        A.poly([(x + 0.012, 0.852), (x + 0.078, 0.848), (x + 0.078, 0.872), (x + 0.012, 0.876)], CROSS)
    if "bandage" in f and "headband" not in f:
        # a dressing somewhere on him: the white of it over his shoulder
        A.poly([(nk * 1.3, cy + 0.012), (nk * 1.3 + 0.07, cy + 0.03), (half + 0.02, cy + 0.1), (half + 0.02, 1.0),
                (half - 0.16, 1.0)], LINEN + (255,))
        A.line([(nk * 1.3, cy + 0.012), (half - 0.16, 1.0)], _mix(LINEN, (0, 0, 0), 0.25) + (255,), 0.005)
        A.line([(nk * 1.3 + 0.04, cy + 0.03), (half - 0.07, 1.0)], _mix(LINEN, (0, 0, 0), 0.12) + (255,), 0.004)
        A.ell(half - 0.1, cy + 0.085, 0.028, 0.016, (170, 40, 36, 255))
    if cut == "braids" and long_hair:
        for sx in (-1, 1):
            xa, xb = sx * (fw + 0.008), sx * (fw * 0.84)
            A.poly([(sx * (cran - 0.01), y_top + 0.1), (sx * (fw + 0.03), y_eye - 0.03), (xa + sx * 0.022, y_nose - 0.02),
                    (xa - sx * 0.022, y_nose - 0.02)], hair_d + (255,))
            A.poly([(xa - 0.022, y_nose - 0.02), (xa + 0.022, y_nose - 0.02), (xb + 0.016, 0.93), (xb - 0.016, 0.93)],
                   hairc + (255,))
            for k in range(7):
                u = (k + 0.5) / 7
                x, y = _lerp(xa, xb, u), _lerp(y_nose - 0.02, 0.93, u)
                A.line([(x - 0.018, y - 0.011), (x, y + 0.011), (x + 0.018, y - 0.011)], hair_d + (255,), 0.006)

    # ---------------------------------------------------------------- the head, and the light on it
    A.poly(head, skin + (255,))
    lean = max(0.0, (4 - t["flesh"]) / 4.0) + (0.25 if build == 3 else 0.0)
    eh0 = _lerp(0.014, 0.022, q("eye_h")) * (1.08 if fem else 1.0) * (0.86 if t["lid"] == 2 else 1.0)
    ew = _lerp(0.038, 0.05, q("eye_w")) * (1.05 if fem else 1.0)
    gap = _lerp(0.082, 0.1, q("eye_gap")) * fw / 0.19
    eh = eh0 * (0.7 if "tired" in f else 1.0) * (0.55 if "pain" in f else 1.28 if "fear" in f else 1.0)
    if dead:
        eh = eh0 * 0.4
    nw = _lerp(0.034, 0.052, q("nose_w")) * (0.88 if fem else 1.0)
    tipr = _lerp(0.016, 0.026, q("tip"))
    brd = q("bridge")
    ytip = y_nose - 0.018
    kx = (0.009 if t["part"] else -0.009) if t["broken"] else 0.0
    mw = _lerp(0.056, 0.08, q("mouth_w")) * (0.92 if fem else 1.0)
    lipu = _lerp(0.005, 0.012, q("lip")) * (1.25 if fem else 1.0)
    lipl = _lerp(0.01, 0.02, q("lip")) * (1.15 if fem else 1.0)
    ym = y_mouth
    hatted = hat not in ("bare", "")
    yr = y_eye - 0.094                                       # where a helmet's rim sits: just over the brows
    man = 0 if fem else 1

    sh, sd = A.sheet()
    A.line(head + head[:1], 44, 0.016, sd)                   # (the head turns away at its edges)
    # the side away from the light
    A.poly([(fw * 0.5, y_top), (cran * 1.1, y_top + 0.08), (fw * 1.1, y_eye + 0.04), (jw * 1.1, yj), (cw, y_chin + 0.01),
            (cw * 0.1, y_chin + 0.01), (jw * 0.6, yj - 0.01), (fw * 0.72, y_eye + 0.07), (fw * 0.66, y_eye - 0.07)], 100, sd)
    for sx in (-1, 1):
        deep = (86, 58, 36)[t["lid"]] + man * 16 + (34 if "tired" in f else 0) + age * 5 + (14 if hatted else 0)
        A.ell(sx * gap, y_eye - eh0 * 0.7, ew * 1.3, eh0 * 1.9 + 0.012, deep, sd)
        A.ell(sx * (gap - ew * 0.95), y_eye - 0.004, 0.017, 0.022, 50 + int(brd * 40), sd)
        A.ell(sx * fw * 0.7, y_nose + 0.012, fw * 0.2, 0.05, int(16 + man * 10 + lean * 60 + age * 7), sd)
        A.line([(sx * (jw + full) * 0.96, yj - 0.03), (sx * _lerp(jw, cw, 0.62), _lerp(yj, y_chin, 0.66) - 0.006)],
               20 + man * 22, 0.012, sd)                     # along the jaw
        if age >= 4:                                         # the jowl
            A.ell(sx * jw * 0.86, yj + 0.022, 0.03, 0.022, 40 + age * 8, sd)
    A.ell(0.004, y_nose + 0.007, nw * 0.95, 0.009, 130, sd)  # under the nose
    A.ell(0.0, ym - lipu - 0.014, 0.007, 0.012, 46, sd)      # the groove of the lip
    A.ell(0.0, ym + lipl + 0.013, mw * 0.62, 0.009, 104, sd)  # under the lower lip
    for sx in (-1, 1):
        A.ell(sx * mw * 1.02, ym + 0.002, 0.008, 0.008, 70, sd)
    if hatted and hat != "turban":                           # the brow, in the helmet's shadow
        deep = 0.07 if hat in ("brodie", "peaked") else 0.05
        A.poly([(-fw * 1.2, yr - 0.02), (fw * 1.2, yr - 0.02), (fw * 1.2, yr + deep), (-fw * 1.2, yr + deep * 0.8)], 120, sd)
    A.glaze(sh, dark, flesh)
    fold, od = A.sheet()                                     # the far side of the nose, and its wing
    A.poly([(0.004 + kx, y_eye - 0.03), (0.024 + kx, y_eye + 0.0), (nw * 0.86, ytip - 0.014), (nw * 0.4, ytip - 0.012),
            (0.008 + kx * 0.5, y_eye + 0.04)], int(60 + brd * 90), od)
    A.ell(nw * 0.92, ytip + 0.003, 0.012, 0.014, 100, od)
    A.ell(-nw * 0.95, ytip + 0.004, 0.008, 0.012, 46, od)
    # ... and what the years, a bad night and pain draw on a face
    for sx in (-1, 1):
        if age >= 2 or "tired" in f or "pain" in f:          # from the nose to the corner of the mouth
            A.line(_curve([(sx * nw * 1.1, ytip + 0.002), (sx * (mw * 0.9 + 0.016), ym - 0.02), (sx * (mw + 0.016), ym + 0.014)]),
                   min(255, int(age * 44 + (60 if "pain" in f or "tired" in f else 0))), 0.007, od)
        if "tired" in f or age >= 2:                         # under the eyes
            A.line(_curve([(sx * (gap - ew * 0.85), y_eye + eh0 + 0.009), (sx * gap, y_eye + eh0 + 0.021),
                           (sx * (gap + ew * 0.8), y_eye + eh0 + 0.009)]), 230 if "tired" in f else 30 + age * 34, 0.009, od)
        if age >= 4:                                         # down from the corners of the mouth
            A.line([(sx * (mw + 0.01), ym + 0.02), (sx * (mw + 0.016), ym + 0.05)], 30 + age * 24, 0.007, od)
    A.glaze(fold, dark, flesh, blur=0.005)
    under, ud = A.sheet()                                    # the neck, in the jaw's
    A.poly([(-nk * 1.4, yj - 0.05), (nk * 1.4, yj - 0.05), (nk * 1.4, y_chin + 0.08), (0.02, y_chin + 0.11),
            (-nk * 1.4, y_chin + 0.06)], 215, ud)
    A.poly(head, 0, ud)
    A.glaze(under, dark, flesh, blur=0.01)
    li, ld = A.sheet()
    A.ell(-fw * 0.22, y_top + 0.1, fw * 0.5, 0.05, 70, ld)
    A.ell(-fw * 0.56, y_eye + 0.068, fw * 0.27, 0.03, int(60 + q("cheek") * 50), ld)
    A.ell(-0.006, y_chin - 0.036, cw * 0.7 + 0.01, 0.018, 56, ld)
    A.line([(-0.005 + kx, y_eye - 0.005), (-0.004 + kx * 1.6, _lerp(y_eye, ytip, 0.45)), (-0.004, ytip - 0.014)],
           int(70 + brd * 70), 0.012, ld)
    A.ell(-0.005, ytip - 0.003, tipr * 0.55, tipr * 0.45, 130, ld)
    A.ell(-0.004, ym - lipu - 0.004, mw * 0.3, 0.004, 40, ld)
    A.glaze(li, lite, flesh, blur=0.012)
    red, rd = A.sheet()
    cold = "pale" in f and not dead
    warm = 0 if dead else t["ruddy"] * 13 + (10 if fem else 0) + (0 if age < 5 else 8)
    for sx in (-1, 1):
        A.ell(sx * fw * 0.58, y_nose - 0.012, fw * 0.27, 0.042, warm, rd)
        A.ell(sx * (fw + 0.01), (ear_y0 + ear_y1) / 2, 0.02, 0.03, warm + 16, rd)
    A.ell(0.0, ytip, tipr, tipr * 0.9, int(warm * 0.8) + (70 if cold else 0), rd)
    A.glaze(red, (126, 150, 190) if dead else (206, 92, 78), flesh, blur=0.02)

    # ---------------------------------------------------------------- beard and dirt, into the skin
    stub = 3 if "stub3" in f else 2 if "stub2" in f else 1 if "stub1" in f else 0
    beard = looks.BEARDS[t["beard"]] if t["beard"] < len(looks.BEARDS) else "none"
    if beard != "beard" and not fem and age:
        st, sd = A.sheet()
        A.poly([(-fw * 1.15, y_eye + 0.035), (-fw * 0.82, y_nose - 0.012), (-fw * 0.56, y_nose + 0.036),
                (-nw * 1.25, y_nose + 0.014), (0.0, y_nose + 0.009), (nw * 1.25, y_nose + 0.014), (fw * 0.56, y_nose + 0.036),
                (fw * 0.82, y_nose - 0.012), (fw * 1.15, y_eye + 0.035), (fw * 1.15, y_chin + 0.035),
                (-fw * 1.15, y_chin + 0.035)], (30, 76, 124, 176)[stub], sd)
        weight = (1.0, 0.92, 0.78, 0.62, 0.5, 0.4, 0.66)[t["hair"] % 7] * (0.8 if t["grey"] >= 2 else 1.0)
        st = st.point(lambda v: int(v * weight))
        A.glaze(st, _mix(hairc, (52, 58, 66), 0.45), flesh, blur=0.012, grain=A.grit(rnd) if stub >= 2 else None)
    grime = 2 if "dirt2" in f else 1 if "dirt1" in f else 0
    if grime:
        # the line's dirt: a greyness all over, and where a hand has wiped it
        gr, gd = A.sheet()
        A.poly(head, 26 * grime, gd)
        A.poly(neck, 60 * grime, gd)
        spots = [(-fw * 0.7, y_nose + 0.03), (fw * 0.62, yj - 0.02), (fw * 0.3, y_top + 0.11), (-fw * 0.5, y_top + 0.14),
                 (0.02, y_chin - 0.03), (-fw * 0.66, y_eye + 0.05)]
        for x, y in spots[:2 + grime * 2]:
            for _ in range(5):
                A.ell(x + rnd.uniform(-0.03, 0.03), y + rnd.uniform(-0.025, 0.025), rnd.uniform(0.012, 0.03),
                      rnd.uniform(0.008, 0.02), 50 + 34 * grime, gd)
        A.glaze(gr, (88, 78, 62), flesh, blur=0.008, grain=A.grit(rnd, 90))
    if "soot" in f:
        so, sd = A.sheet()
        for x, y, rx, ry in ((-fw * 0.5, y_eye + 0.07, 0.06, 0.04), (fw * 0.45, y_nose + 0.02, 0.06, 0.045),
                             (0.02, y_top + 0.13, 0.08, 0.035), (-0.03, y_chin - 0.02, 0.045, 0.03)):
            A.ell(x, y, rx, ry, 170, sd)
        A.glaze(so, (44, 42, 40), flesh, blur=0.012, grain=A.grit(rnd, 150))
    if "burn" in f:
        bu, bd = A.sheet()
        for _ in range(16):
            A.ell(fw * 0.5 + rnd.uniform(-0.05, 0.05), y_nose + rnd.uniform(-0.07, 0.07), rnd.uniform(0.012, 0.032),
                  rnd.uniform(0.01, 0.026), rnd.randrange(110, 215), bd)
        A.glaze(bu, (140, 52, 42), flesh, blur=0.006, grain=A.grit(rnd, 150))

    # ---------------------------------------------------------------- the lines of his age, and his marks
    d = A.ink()
    if age >= 3 or "pain" in f:
        a_ = 60 + age * 22
        for k in range(min(3, age - 1) if age >= 3 else 0):  # across the forehead
            y = y_top + 0.09 + k * 0.02
            A.line(_curve([(-fw * 0.5, y + 0.003), (-fw * 0.15, y - 0.002), (fw * 0.2, y + 0.002), (fw * 0.5, y)]),
                   edge + (a_,), 0.004, d)
        for sx in (-1, 1) if age >= 4 else ():               # at the corners of the eyes
            for dy in (-0.008, 0.004):
                A.line([(sx * (gap + ew * 1.12), y_eye + dy * 0.4), (sx * (gap + ew * 1.45), y_eye + dy * 1.6)],
                       edge + (a_,), 0.004, d)
        if "pain" in f or (age >= 3 and t["brow_a"] >= 5):   # between the brows
            for sx in (-1, 1):
                A.line([(sx * 0.012, y_eye - eh0 - 0.045), (sx * 0.008, y_eye - eh0 - 0.018)], edge + (150,), 0.005, d)
    if t["freckles"] and not dead:
        fc = _mix(skin, (150, 92, 52), 0.55) + (150,)
        for _ in range(34):
            x, y = rnd.uniform(-fw * 0.78, fw * 0.78), rnd.uniform(y_eye + 0.03, y_nose + 0.02)
            A.ell(x, y, 0.0035, 0.0035, fc, d)
    if t["mole"]:
        x, y = ((-fw * 0.55, y_nose + 0.01), (fw * 0.5, y_nose - 0.02), (mw * 0.9, ym - 0.03), (-cw * 0.7, y_chin - 0.04))[
            (t["mole"] - 1) % 4]
        A.ell(x, y, 0.0055, 0.005, _mix(dark, (40, 26, 20), 0.5) + (230,), d)
    A.dry(flesh)

    # ---------------------------------------------------------------- hair
    grey_side = _mix(hairc, (176, 174, 168), 0.3) if t["grey"] == 1 else hairc      # (it goes at the temples first)
    yhl = y_top + _lerp(0.07, 0.102, q("hairline")) + t["recede"] * 0.016
    ps = 1 if t["part"] else -1
    mid = (0.0, y_eye - 0.05)

    def swell(pts, by):
        out = []
        for x, y in pts:
            dx, dy = x - mid[0], y - mid[1]
            n = math.hypot(dx, dy) or 1.0
            out.append((x + dx / n * by, y + dy / n * by))
        return out

    locks, kd = A.sheet()                                    # where there is hair: its sheen stays inside it
    if not long_hair and cut != "bald":
        vol = {"crop": 0.006, "short": 0.02, "brushed": 0.022, "wavy": 0.03}.get(cut, 0.02)
        top = _arch(swell(dome, vol), n=5)
        if cut == "wavy":
            top = [(x + 0.005 * math.sin(i * 1.9), y + 0.005 * math.cos(i * 1.4)) for i, (x, y) in enumerate(top)]
        elif cut == "short":                                 # (higher on the side it is brushed over to)
            top = [(x, y - 0.008 * max(0.0, -ps * x / cran)) for x, y in top]
        tc = _lerp(0.72, 0.56, t["recede"] / 3.0)             # (how far the temples have gone back)
        peak = (ps * cran * 0.3, yhl) if cut == "short" else (0.0, yhl + (0.006 if t["recede"] else 0.0))
        hl = [(cran * 1.0, y_eye - 0.05), (cran * 0.84, y_eye - 0.088), (cran * 0.88, yhl + 0.062),
              (cran * tc, yhl + 0.022 - t["recede"] * 0.012), (cran * 0.36, yhl + 0.004)]
        line_ = _curve(hl + [peak] + [(-x, y) for x, y in reversed(hl)], n=5)
        d = A.ink()
        alpha = 150 if cut == "crop" else 255
        side_a = {"crop": 130, "short": 205}.get(cut, 240)
        A.poly(top + line_, hairc + (alpha,), d)
        A.poly(top + line_, 255, kd)
        for sx in (-1, 1):                                   # the sides, clipped close, down in front of the ear
            A.poly([(sx * cran * 1.005, y_top + 0.13), (sx * cran * 0.88, yhl + 0.06), (sx * cran * 0.85, y_eye - 0.086),
                    (sx * fw * 0.93, y_eye - 0.014), (sx * fw * 1.0, y_eye - 0.008), (sx * cran * 1.005, y_eye - 0.05)],
                   grey_side + (side_a,), d)
        if cut == "short":                                   # the parting
            A.line([(ps * cran * 0.3, yhl + 0.002), (ps * cran * 0.42, y_top - 0.004)], _mix(skin, hairc, 0.45) + (255,),
                   0.006, d)
        A.dry()
        if cut != "crop":
            li, ld = A.sheet()
            A.line(_curve([(-cran * 0.8, y_top + 0.05), (-cran * 0.3, y_top + 0.004), (cran * 0.3, y_top + 0.012)]), 150, 0.02, ld)
            A.glaze(li, hair_l, locks, blur=0.012)
            d = A.ink()
            for k in range(5):
                u = (k + 0.5) / 5
                if cut == "short":
                    xe = _lerp(ps * cran * 0.2, -ps * cran * 0.86, u)
                    pts = [(ps * cran * 0.36, y_top + 0.01 + u * 0.02), ((ps * cran * 0.3 + xe) / 2, y_top + 0.004 + u * 0.02),
                           (xe, yhl + 0.012 + u * 0.03)]
                elif cut == "brushed":
                    xe = _lerp(-cran * 0.78, cran * 0.78, u)
                    pts = [(xe, yhl + 0.008 + abs(u - 0.5) * 0.04), (xe * 0.94, y_top + 0.03), (xe * 0.86, y_top + 0.0)]
                else:
                    xe = _lerp(-cran * 0.8, cran * 0.8, u)
                    pts = [(xe - 0.016, yhl + 0.014 + abs(u - 0.5) * 0.04), (xe + 0.014, y_top + 0.045), (xe - 0.01, y_top + 0.01)]
                A.line(_curve(pts), hair_d + (90,), 0.005, d)
            A.dry(locks)
    elif cut == "bald":
        d = A.ink()
        for sx in (-1, 1):
            A.poly([(sx * cran * 1.012, y_eye - 0.06), (sx * cran * 1.012, y_top + 0.12), (sx * cran * 0.88, y_top + 0.135),
                    (sx * cran * 0.9, y_eye - 0.07), (sx * fw * 0.93, y_eye - 0.014), (sx * fw * 1.0, y_eye - 0.008)],
                   grey_side + (225,), d)
        A.dry()
    if long_hair:
        d = A.ink()
        top = _arch(swell(dome, 0.024 if cut != "back" else 0.012), n=5)
        px_ = ps * cran * 0.34
        if cut == "rolls" and not hatted:
            # rolled up off the forehead, either side of the parting
            for sx in (-1, 1):
                x = sx * cran * 0.5 + px_ * 0.3
                A.ell(x, y_top + 0.03, cran * 0.56, 0.06, hairc + (255,), d)
                A.ell(x, y_top + 0.03, cran * 0.56, 0.06, 255, kd)
                A.line(_curve([(x - cran * 0.3, y_top + 0.07), (x, y_top + 0.04), (x + cran * 0.3, y_top + 0.07)]),
                       _mix(hairc, hair_d, 0.6) + (255,), 0.007, d)
        line_ = _curve([(cran * 1.0, y_eye - 0.06), (cran * 0.86, yhl + 0.05), (cran * 0.6, yhl + 0.014), (px_, yhl - 0.008),
                        (-cran * 0.6, yhl + 0.014), (-cran * 0.86, yhl + 0.05), (-cran * 1.0, y_eye - 0.06)], n=5)
        A.poly(top + line_, hairc + (255,), d)
        A.poly(top + line_, 255, kd)
        A.line([(px_, yhl - 0.002), (px_ * 1.1, y_top + 0.0)], _mix(skin, hairc, 0.45) + (255,), 0.005, d)
        if cut == "bob":
            # falling over the temples and the ears to the jaw
            for sx in (-1, 1):
                out = fw + 0.056
                low = y_mouth + 0.05
                panel = _curve([(sx * cran * 0.9, yhl + 0.03), (sx * (fw * 1.0), y_eye - 0.03), (sx * fw * 0.985, y_eye + 0.06),
                                (sx * (jw + 0.035), low - 0.03), (sx * (fw + 0.03), low + 0.004), (sx * out, low - 0.04),
                                (sx * (out + 0.006), y_eye + 0.02), (sx * (cran + 0.03), y_eye - 0.11)], closed=True)
                A.poly(panel, hairc + (255,), d)
                A.poly(panel, 255, kd)
                for k in range(2):
                    xx = sx * (fw + 0.014 + k * 0.02)
                    A.line(_curve([(xx - sx * 0.01, y_eye - 0.06), (xx + sx * 0.004, y_eye + 0.05), (xx - sx * 0.006, low - 0.02)]),
                           _mix(hairc, hair_d, 0.5) + (255,), 0.006, d)
        else:
            for sx in (-1, 1):                               # drawn back over the tops of the ears
                A.poly([(sx * cran * 1.02, y_eye - 0.11), (sx * cran * 0.86, y_eye - 0.09), (sx * fw * 0.93, y_eye - 0.005),
                        (sx * (fw + 0.024), y_eye + 0.0), (sx * (fw + 0.03), y_eye - 0.06)], hairc + (255,), d)
        A.dry()
        li, ld = A.sheet()
        A.line(_curve([(-cran * 0.85, y_top + 0.06), (-cran * 0.3, y_top + 0.0), (cran * 0.4, y_top + 0.01)]), 150, 0.022, ld)
        for sx in (-1, 1):
            A.ell(sx * (fw + 0.03), y_eye + 0.03, 0.012, 0.05, 90, ld)
        A.glaze(li, hair_l, locks, blur=0.012)

    # ---------------------------------------------------------------- brows and eyes
    browc = _mix(looks.hair_colour(t["hair"], max(0, t["grey"] - 1)), edge, 0.3 if t["hair"] < 3 else 0.55)
    bt = _lerp(0.015, 0.028, q("brow")) * (0.5 if fem else 1.0) * (1.0 + (age - 2) * 0.03)
    ang = _lerp(-0.008, 0.012, q("brow_a")) + (0.012 if "pain" in f else -0.012 if "fear" in f else 0.0)
    arch = _lerp(0.0, 0.012, q("brow_arch")) * (1.0 if fem else 0.7) + (0.004 if fem else 0.0)
    yb = y_eye - eh0 - _lerp(0.018, 0.032, q("brow_h")) - bt * 0.3 + (0.007 if "pain" in f else -0.007 if "fear" in f else 0.0)
    yb += -0.004 if fem else 0.004
    d = A.ink()
    for sx in (-1, 1):
        lift = (t["asym"] - 2) * 0.002 * sx
        xi, xm, xo = sx * (gap - ew * 1.15 - (0.006 if "pain" in f else 0.0)), sx * (gap + ew * 0.25), sx * (gap + ew * 1.32)
        yi, ymid, yo = yb + ang + lift, yb - arch + lift, yb + 0.005 - ang * 0.3 + lift
        upper = _curve([(xi, yi - bt * 0.5), (xm, ymid - bt * 0.55), (xo, yo - bt * 0.08)])
        under_ = _curve([(xo, yo + bt * 0.08), (xm, ymid + bt * 0.42), (xi, yi + bt * 0.5)])
        A.poly(upper + under_, browc + (240,), d)
        if t["scar"] == 3 and sx == 1:                       # a scar through it
            A.line([(xm - 0.006, ymid - bt - 0.02), (xm + 0.008, ymid + bt + 0.012)], _mix(skin, (240, 200, 190), 0.6) + (255,),
                   0.007, d)
    A.dry()
    eyes, ed = A.sheet()
    lids = []
    tilt = _lerp(-0.003, 0.008, q("eye_tilt"))
    for sx in (-1, 1):
        inner, outer = (sx * (gap - ew), y_eye + tilt), (sx * (gap + ew), y_eye - tilt)
        if shut:
            lids.append((sx, _curve([inner, (sx * gap, y_eye + eh0 * 0.5), outer]), None, inner, outer))
            continue
        if t["lid"] == 2:
            up = _curve([inner, (sx * (gap - ew * 0.25), y_eye - eh * 0.88), (sx * (gap + ew * 0.4), y_eye - eh * 0.94), outer])
        else:
            up = _curve([inner, (sx * (gap - ew * 0.36), y_eye - eh * 0.94), (sx * (gap + ew * 0.3), y_eye - eh), outer])
        low = _curve([outer, (sx * (gap + ew * 0.25), y_eye + eh * 0.72), (sx * (gap - ew * 0.3), y_eye + eh * 0.64), inner])
        A.poly(up + low, 255, ed)
        lids.append((sx, up, low, inner, outer))
    if not shut:
        ball = Image.new("RGBA", A.size, (0, 0, 0, 0))
        bd = ImageDraw.Draw(ball)
        white = (226, 206, 198) if "tired" in f else (196, 196, 190) if dead else (230, 226, 216)
        iris = looks.EYES[t["eye_col"] % len(looks.EYES)]
        if dead:
            iris = _mix(iris, (120, 120, 118), 0.6)
        bd.rectangle((0, 0) + A.size, fill=white + (255,))
        ir = ew * 0.46
        for sx in (-1, 1):
            x, y = sx * gap, y_eye - eh * 0.1
            A.ell(x, y, ir, ir, _mix(iris, (0, 0, 0), 0.45) + (255,), bd)
            A.ell(x, y, ir * 0.82, ir * 0.82, iris + (255,), bd)
            A.ell(x, y, ir * 0.42, ir * 0.42, (16, 14, 14, 255), bd)
            if not dead:
                A.ell(x - ir * 0.36, y - ir * 0.36, ir * 0.24, ir * 0.24, (250, 250, 244, 255), bd)
        ball.putalpha(eyes)
        A.img.alpha_composite(ball)
    d = A.ink()
    lash = (36, 28, 24) if t["hair"] < 4 else (70, 52, 38)
    for sx, up, low, inner, outer in lids:
        if low is None:                                      # shut: the one line of the lashes
            A.line(up, lash + (235,), 0.008, d)
            continue
        A.line(up, lash + (245,), 0.0085 if fem else 0.0075, d)
        A.line(low, edge + (130,), 0.004, d)
        if t["lid"] != 2:                                    # the fold of the lid
            off = eh0 * (0.8 if t["lid"] == 0 else 1.0) + 0.004
            A.line(_curve([(inner[0] + sx * ew * 0.25, inner[1] - off * 0.75), (sx * gap, y_eye - eh - off),
                           (outer[0] - sx * ew * 0.12, outer[1] - off * 0.7)]), edge + (150 if t["lid"] == 0 else 105,), 0.004, d)
        if "tired" in f:
            A.line(_curve([(sx * (gap - ew * 0.7), y_eye + eh + 0.012), (sx * gap, y_eye + eh + 0.022),
                           (sx * (gap + ew * 0.7), y_eye + eh + 0.011)]), edge + (120,), 0.004, d)

    # ---------------------------------------------------------------- nose and mouth
    for sx in (-1, 1):
        A.line(_curve([(sx * nw * 0.5, ytip + 0.014), (sx * nw, ytip + 0.008), (sx * nw * 0.97, ytip - 0.01),
                       (sx * nw * 0.66, ytip - 0.02)]), edge + (200 if sx > 0 else 150,), 0.005, d)
        A.ell(sx * nw * 0.47 + 0.002, y_nose - 0.004, nw * 0.3, 0.0058, _mix(edge, (20, 12, 10), 0.5) + (230,), d)
    A.line(_curve([(-nw * 0.5, y_nose - 0.001), (0.002, y_nose + 0.005), (nw * 0.5, y_nose - 0.001)]), edge + (130,), 0.004, d)
    if t["broken"]:
        A.line([(kx * 0.2, y_eye + 0.03), (kx * 1.4, _lerp(y_eye, ytip, 0.45)), (kx * 0.4, _lerp(y_eye, ytip, 0.7))],
               edge + (140,), 0.005, d)
    cs = _lerp(0.006, -0.005, q("mouth_set")) + (0.005 if "pain" in f else 0.0)
    if "pain" in f:
        lipu, lipl = lipu * 0.7, lipl * 0.75
    agape = 0.012 if dead or "fear" in f else 0.006 if "down" in f else 0.0
    lipc = _mix(skin, (170, 90, 84), 0.44 if fem else 0.15)
    if cold or dead:
        lipc = _mix(lipc, (118, 112, 146), 0.55)
    seam = [(-mw, ym + cs), (-mw * 0.5, ym + 0.001), (-mw * 0.16, ym - 0.0025), (0.0, ym + 0.0015), (mw * 0.16, ym - 0.0025),
            (mw * 0.5, ym + 0.001), (mw, ym + cs)]
    top_ = [(mw * 0.92, ym + cs - 0.002), (mw * 0.45, ym - lipu * 0.8), (mw * 0.14, ym - lipu * 1.05), (0.0, ym - lipu * 0.78),
            (-mw * 0.14, ym - lipu * 1.05), (-mw * 0.45, ym - lipu * 0.8), (-mw * 0.92, ym + cs - 0.002)]
    bot = [(mw * 0.86, ym + cs + 0.002 + agape * 0.3), (mw * 0.45, ym + lipl * 0.85 + agape), (0.0, ym + lipl + agape),
           (-mw * 0.45, ym + lipl * 0.85 + agape), (-mw * 0.86, ym + cs + 0.002 + agape * 0.3)]
    if agape:
        A.poly(_curve(seam) + _curve([(mw * 0.8, ym + cs + agape * 0.4), (0.0, ym + agape * 1.1), (-mw * 0.8, ym + cs + agape * 0.4)]),
               (40, 20, 20, 255), d)
    A.poly(_curve(seam) + _curve(top_), _mix(lipc, edge, 0.22) + (235,), d)
    low_seam = [(x, y + agape * (1.0 - abs(x) / mw)) for x, y in seam]
    A.poly(_curve(low_seam) + _curve(bot), lipc + (235,), d)
    A.ell(-mw * 0.12, ym + lipl * 0.52 + agape, mw * 0.3, lipl * 0.22, _mix(lipc, (255, 236, 226), 0.5) + (120,), d)
    A.line(_curve(seam), _mix(edge, (30, 14, 12), 0.4) + (240,), 0.0055, d)
    for sx in (-1, 1):                                       # the corners, tucked in
        A.line([(sx * mw * 0.94, ym + cs - 0.001), (sx * (mw + 0.006), ym + cs + (0.004 if cs > 0 else -0.002))],
               edge + (190,), 0.005, d)
    scar_c = _mix(skin, (244, 204, 196), 0.62)
    if t["scar"] in (1, 2):
        sx = -1 if t["scar"] == 1 else 1
        pts = _curve([(sx * fw * 0.42, y_eye + 0.05), (sx * fw * 0.6, y_nose - 0.01), (sx * fw * 0.68, y_nose + 0.04)])
        A.line(pts, edge + (150,), 0.009, d)
        A.line(pts, scar_c + (255,), 0.005, d)
    elif t["scar"] == 4:
        pts = [(-cw * 0.9, y_chin - 0.05), (-cw * 0.2, y_chin - 0.028)]
        A.line(pts, edge + (150,), 0.009, d)
        A.line(pts, scar_c + (255,), 0.005, d)
    A.dry()

    # ---------------------------------------------------------------- what grows on his lip and chin
    if beard != "none" and not fem:
        d = A.ink()
        wd = _mix(hairc, (0, 0, 0), 0.35)
        if beard == "beard":
            edge_r = [(fw + 0.004, y_eye + 0.03), (_lerp(fw, jw, 0.5) + full + 0.01, _lerp(y_eye + 0.04, yj, 0.55)),
                      (jw + full + 0.012, yj + 0.004), (_lerp(jw, cw, 0.62) + 0.014, _lerp(yj, y_chin, 0.66) + 0.018),
                      (cw * 0.7, y_chin + 0.03), (0.0, y_chin + 0.036)]
            inner_r = [(mw * 0.5, ym + lipl + 0.012), (mw * 1.12, ym + 0.004), (nw * 1.5, y_nose + 0.02),
                       (fw * 0.6, y_nose + 0.03), (fw * 0.84, y_nose - 0.02), (fw * 0.93, y_eye + 0.03)]
            for sx in (-1, 1):
                A.poly(_curve([(sx * x, y) for x, y in edge_r]) + [(0.0, ym + lipl + 0.02)] +
                       _curve([(sx * x, y) for x, y in inner_r]), hairc + (255,), d)
            A.dry()
            d = A.ink()                                      # (its hairs laid over it, not cut out of it)
            for k in range(9):
                u = (k + 0.5) / 9
                x = _lerp(-jw, jw, u)
                A.line(_curve([(x * 0.9, y_nose + 0.055 + abs(u - 0.5) * 0.02), (x, _lerp(yj, y_chin, 0.6)),
                               (x * 0.8, y_chin + 0.024 - abs(u - 0.5) * 0.05)]), (hair_l if k % 2 else wd) + (60,), 0.006, d)
            A.dry()
            d = A.ink()
        if beard == "trim":                                  # kept to the lip, as King's Regulations liked it
            reach = mw * 0.98
            ms = [(-reach, ym + cs - 0.003), (-mw * 0.55, ym - lipu * 0.9 - 0.014), (-0.014, ym - lipu - 0.018),
                  (0.0, ym - lipu - 0.014), (0.014, ym - lipu - 0.018), (mw * 0.55, ym - lipu * 0.9 - 0.014),
                  (reach, ym + cs - 0.003)]
            mb = [(reach * 0.94, ym + cs), (mw * 0.5, ym - lipu * 0.7), (0.0, ym - lipu * 0.9), (-mw * 0.5, ym - lipu * 0.7),
                  (-reach * 0.94, ym + cs)]
        else:                                                # a full one, to the corners of the mouth and past them
            reach = mw * 1.16
            ms = [(-reach, ym + cs + 0.008), (-mw * 0.62, ym - lipu - 0.02), (-nw * 0.7, y_nose + 0.009), (0.0, y_nose + 0.012),
                  (nw * 0.7, y_nose + 0.009), (mw * 0.62, ym - lipu - 0.02), (reach, ym + cs + 0.008)]
            mb = [(reach * 0.9, ym + cs + 0.013), (mw * 0.5, ym - lipu * 0.15), (0.0, ym - lipu * 0.5), (-mw * 0.5, ym - lipu * 0.15),
                  (-reach * 0.9, ym + cs + 0.013)]
        A.poly(_curve(ms) + _curve(mb), hairc + (250,), d)
        A.dry()
        A.line(_curve(mb), wd + (130,), 0.004, A.ink())
        A.dry()

    # ---------------------------------------------------------------- spectacles
    if t["glasses"] and not shut and not dead:
        d = A.ink()
        rim = (60, 52, 40, 255)
        rr = ew * 1.32
        for sx in (-1, 1):
            x, y = sx * gap, y_eye + 0.004
            (a, b), (e, g_) = A.px([(x - rr, y - rr * 0.92), (x + rr, y + rr * 0.92)])
            d.ellipse((a, b, e, g_), fill=(220, 230, 236, 26), outline=rim, width=A.w(0.007))
            A.line([(sx * (gap + rr), y - 0.004), (sx * (fw + 0.006), y - 0.012)], rim, 0.006, d)
            A.line([(x - rr * 0.5, y - rr * 0.5), (x - rr * 0.1, y - rr * 0.72)], (250, 250, 250, 110), 0.006, d)
        A.line(_curve([(-gap + rr, y_eye), (0.0, y_eye - 0.008), (gap - rr, y_eye)]), rim, 0.006, d)
        A.dry()

    # ---------------------------------------------------------------- blood and dressings
    if "headband" in f and not hatted:
        d = A.ink()
        y = y_eye - 0.165
        A.poly([(-cran * 1.03, y + 0.008), (cran * 1.03, y - 0.012), (cran * 1.03, y + 0.05), (-cran * 1.03, y + 0.07)],
               LINEN + (250,), d)
        A.line([(-cran * 1.03, y + 0.038), (cran * 1.03, y + 0.02)], _mix(LINEN, (0, 0, 0), 0.2) + (255,), 0.004, d)
        A.ell(-fw * 0.45, y + 0.036, 0.032, 0.02, (176, 40, 36, 215), d)
        A.dry()
    if "blood" in f:
        d = A.ink()
        bl = (146, 20, 20)
        run = _curve([(fw * 0.8, yr - 0.02), (fw * 0.84, y_eye - 0.01), (fw * 0.76, y_nose - 0.03), (fw * 0.72, yj - 0.02)])
        A.line(run[:len(run) // 2 + 1], bl + (235,), 0.017, d)
        A.line(run[len(run) // 2:], bl + (235,), 0.011, d)
        A.ell(fw * 0.72, yj - 0.016, 0.009, 0.013, bl + (235,), d)
        A.line(_curve([(fw * 0.66, yr + 0.0), (fw * 0.62, y_eye - 0.05), (fw * 0.66, y_eye - 0.03)]), bl + (225,), 0.008, d)
        for _ in range(5):
            A.ell(-fw * 0.6 + rnd.uniform(-0.03, 0.03), y_eye - 0.07 + rnd.uniform(-0.012, 0.012), rnd.uniform(0.006, 0.016),
                  rnd.uniform(0.004, 0.008), bl + (200,), d)
        if dead or "down" in f:
            A.line(_curve([(mw * 0.5, ym + 0.004), (mw * 0.8, ym + 0.03), (mw * 0.74, y_chin)]), bl + (220,), 0.008, d)
        A.dry()

    # ---------------------------------------------------------------- what he wears on his head
    if hatted:
        _hat(A, hat, nat, cran, fw, jw, cw, y_top, yr, y_chin, yj, y_eye, "medic" in f)
        if "headband" in f and hat != "turban":              # (the dressing shows under the rim)
            d = A.ink()
            A.poly([(-fw * 1.02, yr + 0.014), (fw * 1.02, yr + 0.002), (fw * 1.02, yr + 0.038), (-fw * 1.02, yr + 0.052)],
                   LINEN + (250,), d)
            A.ell(-fw * 0.45, yr + 0.032, 0.03, 0.014, (176, 40, 36, 215), d)
            A.dry()

    # ---------------------------------------------------------------- the frame
    box = Image.new("L", A.size, 0)
    ImageDraw.Draw(box).rectangle(A.box, fill=255)
    A.img.putalpha(box)
    ImageDraw.Draw(A.img).rectangle(A.box, outline=(20, 20, 18, 255), width=max(1, int(0.014 * c.s)))


def _hat(A, hat, nat, cran, fw, jw, cw, y_top, yr, y_chin, yj, y_eye, medic):
    """Helmet or cap, over everything: its shape, the light on its crown, the strap under his chin."""
    from PIL import Image, ImageDraw
    hw = cran + 0.034
    yd = y_top - 0.07                                        # the top of a helmet's dome
    col = HAT_COLOUR.get(hat, (90, 92, 70))
    if hat == "adrian":
        col = ADRIAN.get(nat, col)
    elif hat == "stahlhelm":
        col = STAHL.get(nat, col)
    strap = None
    shapes = []                                              # (points, colour), bottom first
    marks = []                                               # drawn over them, after the shading
    if hat in ("m1", "ssh40", "it", "type90"):
        k = {"m1": 1.0, "ssh40": 1.0, "it": 0.99, "type90": 0.95}[hat]
        drop = {"m1": 0.034, "ssh40": 0.04, "it": 0.032, "type90": 0.02}[hat]
        flare = {"m1": 1.05, "ssh40": 1.08, "it": 1.06, "type90": 1.02}[hat]
        top = yd + (0.012 if hat == "type90" else -0.004 if hat == "ssh40" else 0.0)
        r = [(0.0, top), (hw * k * 0.5, top + 0.012), (hw * k * 0.86, top + 0.06), (hw * k, yr - 0.045),
             (hw * k * flare, yr + drop)]
        brim = _curve([(hw * k * flare, yr + drop), (hw * k * 0.62, yr + 0.006), (0.0, yr - 0.004),
                       (-hw * k * 0.62, yr + 0.006), (-hw * k * flare, yr + drop)], n=5)
        shapes.append((_arch(r) + brim, col))
        marks.append(("line", brim, _mix(col, (0, 0, 0), 0.45), 0.009))
        if hat == "m1":                                      # the liner's strap, up over the peak
            marks.append(("line", _curve([(-hw * 0.8, yr - 0.022), (0.0, yr - 0.03), (hw * 0.8, yr - 0.022)]), (92, 64, 40), 0.008))
        elif hat == "type90":
            marks.append(("star", (0.0, yr - 0.062, 0.02), (214, 182, 70), 0))
            strap = (150, 138, 96)
        elif hat == "ssh40":
            strap = (120, 112, 78)
        else:
            strap = (84, 80, 66)
    elif hat == "brodie":
        by = yr - 0.012
        r = [(0.0, yd + 0.05), (cran * 0.6, yd + 0.062), (cran * 1.0, yd + 0.1), (cran * 1.1, by - 0.03)]
        out = cran + 0.115
        shapes.append((_curve([(-out, by - 0.012), (-out * 0.6, by - 0.04), (0.0, by - 0.046), (out * 0.6, by - 0.04),
                               (out, by - 0.012), (out * 0.66, by + 0.016), (0.0, by + 0.028), (-out * 0.66, by + 0.016)],
                              closed=True, n=5), _mix(col, (0, 0, 0), 0.34)))        # the brim's underside
        shapes.append((_curve([(-out, by - 0.016), (-out * 0.6, by - 0.044), (0.0, by - 0.05), (out * 0.6, by - 0.044),
                               (out, by - 0.016), (out * 0.66, by + 0.004), (0.0, by + 0.012), (-out * 0.66, by + 0.004)],
                              closed=True, n=5), _mix(col, (0, 0, 0), 0.08)))
        shapes.append((_arch(r) + [(cran * 1.1, by - 0.03), (0.0, by - 0.018), (-cran * 1.1, by - 0.03)], col))
        strap = (150, 138, 100)
    elif hat == "stahlhelm":
        r = [(0.0, yd + 0.002), (hw * 0.55, yd + 0.012), (hw * 0.9, yd + 0.058), (hw * 1.0, yr - 0.04), (hw * 1.04, yr + 0.02),
             (hw + 0.05, yr + 0.094)]
        under = [(hw + 0.05, yr + 0.094), (fw * 0.99, yr + 0.085), (fw * 0.93, yr + 0.016), (fw * 0.5, yr + 0.002), (0.0, yr - 0.002),
                 (-fw * 0.5, yr + 0.002), (-fw * 0.93, yr + 0.016), (-fw * 0.99, yr + 0.085), (-hw - 0.05, yr + 0.094)]
        shapes.append((_arch(r) + under, col))
        marks.append(("line", under, _mix(col, (0, 0, 0), 0.5), 0.008))
        for sx in (-1, 1):
            marks.append(("dot", (sx * hw * 0.82, yr - 0.05, 0.008), _mix(col, (0, 0, 0), 0.5), 0))
        strap = (56, 46, 38)
    elif hat == "adrian":
        k = 0.97
        r = [(0.0, yd + 0.01), (hw * k * 0.5, yd + 0.02), (hw * k * 0.86, yd + 0.064), (hw * k, yr - 0.03)]
        out = hw * 1.16
        shapes.append((_arch(r) + [(hw * k, yr - 0.03), (-hw * k, yr - 0.03)], col))
        shapes.append((_curve([(-out, yr + 0.004), (-hw * 0.9, yr - 0.034), (0.0, yr - 0.04), (hw * 0.9, yr - 0.034), (out, yr + 0.004),
                               (hw * 0.6, yr + 0.012), (0.0, yr + 0.026), (-hw * 0.6, yr + 0.012)], closed=True, n=5),
                       _mix(col, (0, 0, 0), 0.16)))
        shapes.append(([(-0.012, yd + 0.07), (-0.01, yd - 0.004), (0.01, yd - 0.004), (0.012, yd + 0.07)],
                       _mix(col, (255, 255, 255), 0.14)))                             # the comb
        marks.append(("dot", (0.0, yr - 0.066, 0.017), _mix(col, (200, 180, 110), 0.5), 0))
        strap = (86, 64, 44)
    elif hat == "tank":
        col = (58, 50, 42) if nat != "usa" else (112, 92, 60)
        r = [(0.0, y_top - 0.03), (cran * 0.62, y_top - 0.014), (cran + 0.022, y_top + 0.07), (cran + 0.03, y_eye - 0.05),
             (fw + 0.034, y_eye + 0.07), (fw + 0.012, y_eye + 0.13)]
        under = [(fw + 0.012, y_eye + 0.13), (fw * 0.97, y_eye + 0.1), (fw * 0.95, yr + 0.02), (0.0, yr + 0.004),
                 (-fw * 0.95, yr + 0.02), (-fw * 0.97, y_eye + 0.1), (-fw - 0.012, y_eye + 0.13)]
        shapes.append((_arch(r) + under, col))
        for x in (-cran * 0.45, 0.0, cran * 0.45):           # the padded ribs over the crown
            marks.append(("line", _curve([(x * 1.05, yr - 0.016), (x, y_top - 0.01), (x * 0.9, y_top - 0.024)]),
                          _mix(col, (255, 240, 220), 0.1), 0.024))
        marks.append(("line", [(-fw * 0.95, yr + 0.008), (fw * 0.95, yr + 0.008)], _mix(col, (0, 0, 0), 0.4), 0.014))
    elif hat == "turban":
        col = (152, 134, 92)
        r = [(0.0, y_top - 0.078), (cran * 0.7, y_top - 0.06), (cran + 0.05, y_top + 0.03), (cran + 0.052, yr - 0.01),
             (fw + 0.012, yr + 0.05)]
        under = [(fw + 0.012, yr + 0.05), (fw * 0.9, yr + 0.03), (cran * 0.5, yr - 0.012), (0.0, yr - 0.05), (-cran * 0.5, yr - 0.012),
                 (-fw * 0.9, yr + 0.03), (-fw - 0.012, yr + 0.05)]
        shapes.append((_arch(r) + under, col))
        shapes.append(([(-0.034, yr - 0.016), (0.0, yr - 0.05), (0.034, yr - 0.016), (0.0, yr - 0.03)], (150, 44, 40)))
        for k in range(5):                                   # the folds, laid one over another up from the peak
            u = (k + 1) / 6
            for sx in (-1, 1):
                marks.append(("line", _curve([(sx * 0.004, yr - 0.052 - u * 0.02), (sx * cran * (0.3 + u * 0.5), y_top - 0.02 + u * 0.03),
                                              (sx * (cran + 0.03), y_top + 0.02 + u * 0.085)]), _mix(col, (0, 0, 0), 0.3), 0.005))
    elif hat == "peaked":
        col = {"ussr": (118, 112, 78), "germany": (98, 102, 90), "japan": (132, 120, 76), "usa": (106, 96, 66)}.get(
            nat, _mix(col, (120, 108, 76), 0.6))
        shapes.append((_curve([(-cran * 1.0, yr - 0.046), (-cran * 1.24, yr - 0.11), (-cran * 0.86, y_top - 0.082),
                               (0.0, y_top - 0.098), (cran * 0.86, y_top - 0.082), (cran * 1.24, yr - 0.11),
                               (cran * 1.0, yr - 0.046)], n=6), col))
        shapes.append(([(-cran * 1.02, yr - 0.052), (cran * 1.02, yr - 0.052), (cran * 1.0, yr - 0.006), (-cran * 1.0, yr - 0.006)],
                       BAND.get(nat, _mix(col, (0, 0, 0), 0.3))))
        shapes.append((_curve([(-cran * 0.96, yr - 0.012), (-cran * 0.78, yr + 0.02), (0.0, yr + 0.036), (cran * 0.78, yr + 0.02),
                               (cran * 0.96, yr - 0.012)], n=5), (26, 24, 24)))
        marks.append(("line", _curve([(-cran * 0.7, yr + 0.008), (0.0, yr + 0.022), (cran * 0.5, yr + 0.012)]), (120, 120, 116), 0.004))
        marks.append(("star" if nat in ("ussr", "japan", "china") else "dot", (0.0, yr - 0.03, 0.018),
                      (196, 40, 40) if nat == "ussr" else (206, 176, 80), 0))
    elif nat in BERET:                                       # a soft cap: here the beret, pulled down to one side
        col = {"france": (44, 50, 70), "poland": (60, 62, 60)}.get(nat, (112, 98, 66))
        shapes.append((_curve([(-cran * 1.02, yr - 0.008), (-cran * 1.4, yr - 0.02), (-cran * 1.36, yr - 0.07),
                               (-cran * 0.8, y_top - 0.03), (0.0, y_top - 0.04), (cran * 0.86, y_top - 0.012),
                               (cran * 1.04, yr - 0.04), (cran * 1.02, yr - 0.008)], n=6), col))
        shapes.append(([(-cran * 1.02, yr - 0.022), (cran * 1.02, yr - 0.022), (cran * 1.02, yr - 0.004), (-cran * 1.02, yr - 0.004)],
                       _mix(col, (0, 0, 0), 0.4)))
        marks.append(("dot", (cran * 0.42, yr - 0.045, 0.015), (190, 170, 100), 0))
    elif nat in PEAKED_CAP:                                  # ... here a cloth field cap with a peak
        col = {"germany": (98, 102, 90), "japan": (138, 124, 76), "china": (98, 108, 116)}.get(nat, (104, 104, 92))
        shapes.append((_curve([(-cran * 1.03, yr - 0.006), (-cran * 1.03, yr - 0.07), (-cran * 0.72, y_top - 0.045),
                               (0.0, y_top - 0.05), (cran * 0.72, y_top - 0.045), (cran * 1.03, yr - 0.07),
                               (cran * 1.03, yr - 0.006)], n=6), col))
        shapes.append((_curve([(-cran * 0.9, yr - 0.012), (-cran * 0.72, yr + 0.016), (0.0, yr + 0.028), (cran * 0.72, yr + 0.016),
                               (cran * 0.9, yr - 0.012)], n=5), _mix(col, (0, 0, 0), 0.34)))
        marks.append(("line", [(-cran * 1.03, yr - 0.04), (cran * 1.03, yr - 0.04)], _mix(col, (0, 0, 0), 0.3), 0.005))
        marks.append(("star", (0.0, yr - 0.058, 0.016), (214, 182, 70), 0) if nat in ("japan", "china") else
                     ("dot", (0.0, yr - 0.06, 0.01), (200, 200, 190), 0))
    else:                                                    # ... and here a side cap: the pilotka, the garrison cap
        col = {"ussr": (130, 122, 84), "usa": (112, 104, 70), "italy": (112, 114, 92)}.get(nat, (120, 110, 78))
        shapes.append((_curve([(-cran * 1.03, yr - 0.004), (-cran * 1.0, yr - 0.052), (-cran * 0.5, y_top - 0.034),
                               (0.0, y_top - 0.046), (cran * 0.5, y_top - 0.034), (cran * 1.0, yr - 0.052),
                               (cran * 1.03, yr - 0.004)], n=6), col))
        shapes.append((_curve([(-cran * 1.03, yr - 0.004), (-cran * 1.0, yr - 0.04), (0.0, yr - 0.058), (cran * 1.0, yr - 0.04),
                               (cran * 1.03, yr - 0.004)], n=5), _mix(col, (0, 0, 0), 0.16)))
        marks.append(("line", [(0.0, y_top - 0.044), (0.0, yr - 0.056)], _mix(col, (0, 0, 0), 0.35), 0.005))
        if nat == "ussr":
            marks.append(("star", (0.0, yr - 0.03, 0.017), (196, 40, 40), 0))
    if strap is not None:                                    # under the chin, along the line of the jaw
        d = A.ink()
        for sx in (-1, 1):
            A.line(_curve([(sx * fw * 0.93, yr + 0.03), (sx * fw * 0.9, y_eye + 0.06), (sx * jw * 0.88, yj - 0.01),
                           (sx * cw * 0.96, y_chin - 0.016)]), _mix(strap, (0, 0, 0), 0.5) + (255,), 0.014, d)
            A.line(_curve([(sx * fw * 0.93, yr + 0.03), (sx * fw * 0.9, y_eye + 0.06), (sx * jw * 0.88, yj - 0.01),
                           (sx * cw * 0.96, y_chin - 0.016)]), strap + (255,), 0.009, d)
        A.dry()
    mask = Image.new("L", A.size, 0)
    md = ImageDraw.Draw(mask)
    for pts, colour in shapes:
        A.poly(pts, tuple(colour) + (255,))
        A.poly(pts, 255, md)
    # the light on it, and the side away from the light
    sh, sd = A.sheet()
    A.poly([(cran * 0.35, y_top - 0.14), (cran + 0.2, y_top - 0.14), (cran + 0.2, yr + 0.12), (cran * 0.7, yr + 0.12)], 120, sd)
    A.poly([(-cran - 0.2, yr - 0.03), (cran + 0.2, yr - 0.03), (cran + 0.2, yr + 0.12), (-cran - 0.2, yr + 0.12)], 70, sd)
    A.glaze(sh, _mix(col, (0, 0, 0), 0.62), mask, blur=0.03)
    li, ld = A.sheet()
    A.ell(-cran * 0.42, y_top - 0.02, cran * 0.5, 0.045, 120, ld)
    A.glaze(li, _mix(col, (255, 250, 232), 0.5), mask, blur=0.024)
    for pts, colour in shapes:
        A.line(list(pts) + [pts[0]], _mix(colour, (0, 0, 0), 0.55) + (255,), 0.006)
    for kind, geo, colour, width in marks:
        if kind == "line":
            A.line(geo, tuple(colour) + (255,), width)
        elif kind == "dot":
            A.ell(geo[0], geo[1], geo[2], geo[2], tuple(colour) + (255,))
        elif isinstance(geo, tuple) and len(geo) >= 3:
            x, y, r = geo[0], geo[1], geo[2]
            if isinstance(x, (int, float)) and isinstance(y, (int, float)) and isinstance(r, (int, float)):
                pts = []
                for i in range(10):
                    a = -math.pi / 2 + i * math.pi / 5
                    rr = r if i % 2 == 0 else r * 0.42
                    pts.append((x + math.cos(a) * rr, y + math.sin(a) * rr))
                A.poly(pts, tuple(colour) + (255,))
    if medic and hat in ("m1", "brodie", "stahlhelm", "ssh40", "adrian", "type90", "it"):
        A.ell(0.0, yr - 0.08, 0.038, 0.038, WHITE)
        A.poly([(-0.01, yr - 0.108), (0.01, yr - 0.108), (0.01, yr - 0.052), (-0.01, yr - 0.052)], CROSS)
        A.poly([(-0.028, yr - 0.09), (0.028, yr - 0.09), (0.028, yr - 0.07), (-0.028, yr - 0.07)], CROSS)
