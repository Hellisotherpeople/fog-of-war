"""What moves on the screen between turns: the battlefield's own clock, and who was where a moment ago.

Nothing here is the simulation.  The clock is wall time (not turns), the variation between one man and the
next is a hash of his id (not `game.rng`), and everything remembered lives in an `Animator` kept beside the
game, never on it: no saved field is read for writing and no random number is drawn.  Only what the player
can see is ever handed to it, so the fog of war holds - a remembered tile stays as still as a photograph.

Options > Animation: full (everything), reduced (men and vehicles move between tiles and take the pose of
what they're doing, but nothing loops while you think), off (the screen as it was: one picture a turn).
"""
from __future__ import annotations

import math
import os
import time
import weakref

import numpy as np

FPS = 15                         # the idle frame rate: enough for a walk cycle, cheap enough to leave running
MODES = ("full", "reduced", "off")
MODE = "off"                     # still, until a PlayState reads the setting: a bare draw is one picture
_T0 = time.monotonic()
_held = None                     # tests and the GIF maker hold the clock and step it themselves

SLIDE = {"sneak": 0.34, "walk": 0.24, "run": 0.15, "sprint": 0.11, "crawl": 0.42, "drive": 0.18}
STRIDE_HZ = {"walk": 6.5, "creep": 4.5, "run": 11.0, "flee": 12.0, "crawl": 4.0, "drag": 4.0, "swim": 3.0,
             "climb": 7.0}
MARCH_HZ = {"walk": 2.6, "creep": 1.8, "run": 4.2, "flee": 4.6, "crawl": 1.6, "drag": 1.6, "swim": 1.6}
STRICT = bool(os.environ.get("FOW_DEBUG"))      # a fault in a cosmetic effect stops the game only when debugging

# ---------------------------------------------------------------- the effects, in one table
# Everything that flies, drifts, bursts or hangs in the air is a particle of one of these kinds.  Distances are
# tiles, times seconds.  sprite: a painted effect (sprites.paint_effect) and how many frames it has; n: how many
# at once; life, speed: (least, most); dir: 'radial', 'up' or 'none'; lift: a kick upward at birth; g: gravity
# pulling it back; rise: steady climb (negative is up the screen); wind: how much the wind carries it; wob: flutter;
# size: (born, dying) in tiles; rgb -> rgb2 over its life; a: opacity; fade: 'out', 'inout' or 'late';
# layer: 'smoke' (over the men), 'fx' (over everything) or 'deco' (on the ground); tier: 1 combat, 2 ambient -
# the governor sheds 2 first, then 1; spread: scatter of the birthplace.
_D = dict(sprite=("puff", 2), n=1, life=(1.0, 1.0), speed=(0.0, 0.0), dir="none", lift=(0.0, 0.0), g=0.0, rise=0.0,
          wind=0.0, wob=0.0, size=(0.5, 1.0), rgb=(255, 255, 255), rgb2=None, a=200, fade="out", layer="smoke",
          tier=1, spread=0.0, frames=1)
EFFECTS = {
    # ---- smoke and dust
    "smoke": dict(life=(1.6, 2.2), rise=-0.35, wind=0.5, size=(0.45, 1.35), rgb=(72, 70, 68), a=150),
    "column": dict(life=(2.8, 3.8), rise=-0.8, wind=0.7, size=(0.55, 1.75), rgb=(46, 44, 44), rgb2=(96, 94, 92), a=175,
                   fade="inout", spread=0.2),
    "exhaust": dict(life=(0.8, 1.0), rise=-0.25, wind=0.5, size=(0.35, 1.0), rgb=(40, 40, 44), a=170),
    "dust": dict(life=(1.3, 1.7), rise=-0.12, wind=0.8, size=(0.5, 1.4), rgb=(198, 172, 124), a=140, spread=0.3),
    "snowspray": dict(life=(0.6, 0.9), rise=-0.3, wind=0.6, size=(0.3, 0.9), rgb=(238, 242, 250), a=150, spread=0.3),
    "mud": dict(sprite=("clod", 1), n=3, life=(0.35, 0.6), speed=(0.6, 1.8), dir="radial", lift=(1.5, 3.0), g=11.0,
                size=(0.2, 0.16), rgb=(70, 56, 40), a=235, layer="fx", spread=0.25),
    "gunsmoke": dict(life=(1.1, 1.6), rise=-0.18, wind=0.9, size=(0.22, 0.8), rgb=(214, 212, 206), a=95),
    "steam": dict(life=(0.8, 1.2), rise=-0.6, wind=0.5, size=(0.15, 0.6), rgb=(232, 234, 238), a=110),
    "breath": dict(life=(0.6, 0.8), rise=-0.25, wind=0.5, size=(0.12, 0.38), rgb=(236, 240, 246), a=85, tier=2),
    "blastdust": dict(n=6, life=(0.6, 0.9), speed=(1.2, 2.6), dir="radial", size=(0.4, 1.1), rgb=(176, 160, 128), a=120),
    "ceiling": dict(n=1, life=(0.7, 1.1), rise=1.3, size=(0.12, 0.3), rgb=(206, 196, 176), a=150, layer="fx"),
    # ---- a bullet arriving
    "dirt": dict(n=2, life=(0.3, 0.45), speed=(0.2, 0.8), dir="up", size=(0.18, 0.55), rgb=(122, 102, 72), a=175,
                 layer="fx", spread=0.15),
    "clodlet": dict(sprite=("clod", 1), n=2, life=(0.3, 0.5), speed=(0.5, 1.6), dir="radial", lift=(1.5, 3.0), g=12.0,
                    size=(0.13, 0.1), rgb=(78, 62, 44), a=240, layer="fx"),
    "spout": dict(sprite=("drop", 1), n=4, life=(0.3, 0.5), speed=(0.2, 0.9), dir="radial", lift=(2.0, 4.0), g=13.0,
                  size=(0.16, 0.1), rgb=(222, 236, 250), a=230, layer="fx"),
    "ripple": dict(sprite=("shock", 1), life=(0.6, 0.8), size=(0.15, 0.85), rgb=(224, 236, 250), a=120, layer="deco"),
    "splinter": dict(sprite=("chip", 1), n=4, life=(0.3, 0.55), speed=(1.0, 3.0), dir="radial", lift=(1.0, 2.5), g=10.0,
                     size=(0.17, 0.12), rgb=(168, 126, 78), a=240, layer="fx"),
    "chips": dict(sprite=("chip", 1), n=4, life=(0.3, 0.5), speed=(1.0, 2.8), dir="radial", lift=(1.0, 2.2), g=11.0,
                  size=(0.15, 0.1), rgb=(198, 194, 184), a=240, layer="fx"),
    "spark": dict(sprite=("spark", 1), n=6, life=(0.14, 0.34), speed=(2.5, 7.0), dir="radial", lift=(0.5, 2.0), g=7.0,
                  size=(0.3, 0.14), rgb=(255, 240, 170), rgb2=(255, 120, 40), a=255, layer="fx"),
    "brass": dict(sprite=("chip", 1), life=(0.3, 0.42), speed=(0.6, 1.2), dir="radial", lift=(2.2, 3.2), g=14.0,
                  size=(0.1, 0.1), rgb=(226, 186, 84), a=255, layer="fx"),
    "blood": dict(n=3, life=(0.25, 0.4), speed=(0.5, 1.8), dir="radial", size=(0.14, 0.4), rgb=(150, 12, 12), a=210,
                  layer="fx"),
    "pool": dict(life=(5.0, 6.0), size=(0.2, 0.95), rgb=(120, 8, 8), a=190, fade="late", layer="deco"),
    # ---- a shell arriving
    "flash": dict(sprite=("glow", 1), life=(0.09, 0.09), size=(1.0, 2.4), rgb=(255, 252, 224), a=255, layer="fx"),
    "fireball": dict(sprite=("glow", 1), n=4, life=(0.28, 0.46), speed=(0.4, 1.8), dir="radial", size=(0.7, 1.5),
                     rgb=(255, 200, 80), rgb2=(120, 48, 20), a=235, layer="fx"),
    "shock": dict(sprite=("shock", 1), life=(0.3, 0.3), size=(0.4, 3.0), rgb=(255, 255, 255), a=170, layer="fx"),
    "clod": dict(sprite=("clod", 1), n=8, life=(0.5, 0.95), speed=(1.2, 4.2), dir="radial", lift=(2.5, 6.0), g=12.0,
                 size=(0.22, 0.17), rgb=(72, 56, 40), a=255, layer="fx"),
    "leafburst": dict(sprite=("leaf", 1), n=9, life=(0.9, 1.7), speed=(0.8, 3.0), dir="radial", lift=(1.0, 3.0), g=4.0,
                      wind=0.8, wob=0.25, size=(0.2, 0.16), rgb=(96, 132, 52), a=240, layer="fx"),
    "cookoff": dict(sprite=("spark", 1), n=9, life=(0.35, 0.8), speed=(3.0, 9.0), dir="radial", lift=(2.0, 5.0), g=9.0,
                    size=(0.34, 0.14), rgb=(255, 244, 190), rgb2=(255, 110, 30), a=255, layer="fx"),
    "jet": dict(sprite=("glow", 1), n=3, life=(0.35, 0.6), rise=-2.6, size=(0.6, 1.4), rgb=(255, 214, 110),
                rgb2=(200, 70, 20), a=240, layer="fx", spread=0.2),
    "chunk": dict(sprite=("clod", 1), life=(0.95, 0.95), lift=(6.0, 6.0), g=13.0, size=(1.0, 0.9), rgb=(44, 46, 42),
                  a=255, layer="fx"),
    "ember": dict(sprite=("spark", 1), life=(0.9, 1.8), rise=-0.9, wind=1.2, wob=0.2, size=(0.14, 0.08),
                  rgb=(255, 200, 90), rgb2=(220, 70, 20), a=240, layer="fx", spread=0.35),
    "flame": dict(sprite=("fire", 3), life=(0.25, 0.4), rise=-0.5, size=(0.55, 0.8), rgb=(255, 255, 255), a=235,
                  layer="fx", spread=0.15, frames=3),
    # ---- the weather and the country (ambient: the first thing shed when frames run long)
    "leaf": dict(sprite=("leaf", 1), life=(2.0, 3.6), wind=0.0, wob=0.35, g=0.5, size=(0.17, 0.15), rgb=(120, 136, 58),
                 a=225, layer="fx", tier=2),
    "paper": dict(sprite=("chip", 1), life=(2.0, 3.2), wob=0.4, g=0.3, size=(0.16, 0.16), rgb=(226, 222, 206), a=220,
                  layer="fx", tier=2),
    "ash": dict(sprite=("leaf", 1), life=(1.6, 2.8), rise=-0.3, wind=1.0, wob=0.3, size=(0.1, 0.08), rgb=(60, 58, 56),
                a=200, layer="fx", tier=2),
    "drift": dict(sprite=("dust", 1), life=(1.2, 1.8), size=(0.9, 1.1), rgb=(244, 247, 252), a=95, fade="inout",
                  layer="deco", tier=2),
    "devil": dict(life=(0.9, 1.3), rise=-0.9, size=(0.35, 1.0), rgb=(204, 178, 128), a=120, tier=2),
    "mist": dict(life=(6.0, 9.0), wind=0.06, size=(2.2, 3.2), rgb=(226, 230, 234), a=42, fade="inout", tier=2),
    "fog": dict(life=(7.0, 10.0), wind=0.08, size=(3.0, 4.2), rgb=(214, 218, 222), a=50, fade="inout", tier=2),
    "rainring": dict(sprite=("shock", 1), life=(0.28, 0.4), size=(0.1, 0.42), rgb=(214, 228, 244), a=120,
                     layer="deco", tier=2),
    "fishring": dict(sprite=("shock", 1), life=(1.2, 1.6), size=(0.1, 0.7), rgb=(214, 230, 246), a=90, layer="deco",
                     tier=2),
    "bird": dict(sprite=("bird", 2), n=4, life=(2.2, 3.2), speed=(2.2, 3.8), dir="up", wob=0.15, size=(0.4, 0.3),
                 rgb=(28, 28, 32), a=235, layer="fx", tier=2, spread=0.3, frames=2),
    "fly": dict(sprite=("spark", 1), n=2, life=(0.8, 1.4), wob=0.35, size=(0.07, 0.07), rgb=(20, 20, 20), a=200,
                layer="fx", tier=2, spread=0.3),
    "crow": dict(sprite=("bird", 2), life=(5.0, 8.0), wob=0.12, size=(0.3, 0.3), rgb=(18, 18, 22), a=240, fade="inout",
                 layer="fx", tier=2, spread=0.5, frames=2),
    "sheep": dict(sprite=("puff", 2), n=2, life=(7.0, 9.0), wob=0.1, size=(0.36, 0.36), rgb=(232, 228, 214), a=235,
                  fade="inout", layer="deco", tier=2, spread=0.35),
    "print": dict(sprite=("print", 1), life=(7.0, 9.0), size=(0.7, 0.7), rgb=(60, 62, 70), a=85, fade="late",
                  layer="deco", tier=2),
    "rut": dict(sprite=("rut", 1), life=(9.0, 12.0), size=(1.0, 1.0), rgb=(58, 54, 52), a=95, fade="late",
                layer="deco", tier=2),
    "spoil": dict(sprite=("clod", 1), n=2, life=(0.35, 0.55), speed=(0.6, 1.4), dir="radial", lift=(2.0, 3.4), g=12.0,
                  size=(0.15, 0.12), rgb=(92, 72, 48), a=245, layer="fx"),
}
KINDS = list(EFFECTS)
for _k in KINDS:
    EFFECTS[_k] = {**_D, **EFFECTS[_k]}
_KI = {k: i for i, k in enumerate(KINDS)}
_LAYER = {"deco": 1, "smoke": 7, "fx": 8}
_FADE = {"out": 0, "inout": 1, "late": 2}


def _col(key, width=1):
    return np.array([EFFECTS[k][key] if width == 1 else EFFECTS[k][key][:width] for k in KINDS], np.float32)


K_G, K_RISE, K_WIND, K_WOB, K_A = _col("g"), _col("rise"), _col("wind"), _col("wob"), _col("a")
K_SIZE = _col("size", 2)
K_RGB = _col("rgb", 3)
K_RGB2 = np.array([EFFECTS[k]["rgb2"] or EFFECTS[k]["rgb"] for k in KINDS], np.float32)
K_FADE = np.array([_FADE[EFFECTS[k]["fade"]] for k in KINDS], np.int8)
K_LAYER = np.array([_LAYER[EFFECTS[k]["layer"]] for k in KINDS], np.int8)
K_TIER = np.array([EFFECTS[k]["tier"] for k in KINDS], np.int8)
K_FRAMES = np.array([EFFECTS[k]["frames"] for k in KINDS], np.int8)


def ease(k: float, how: str = "out") -> float:
    """0..1 in, 0..1 out: 'out' starts fast and settles, 'in' gathers speed, 'inout' both, 'back' overshoots a
    little and comes back (a needle settling), 'lin' straight."""
    k = 0.0 if k < 0.0 else 1.0 if k > 1.0 else k
    if how == "out":
        return 1.0 - (1.0 - k) * (1.0 - k)
    if how == "in":
        return k * k
    if how == "inout":
        return k * k * (3.0 - 2.0 * k)
    if how == "back":
        c = 1.70158
        k -= 1.0
        return 1.0 + (c + 1.0) * k * k * k + c * k * k
    return k


class Tween:
    """A value on its way somewhere: set a new goal and read it each frame; it eases over, never jumps."""
    __slots__ = ("a", "b", "t0", "dur", "how")

    def __init__(self, value=0.0, dur=0.25, how="out"):
        self.a = self.b = value
        self.t0 = -9.0
        self.dur = dur
        self.how = how

    def to(self, goal, t=None):
        t = now() if t is None else t
        if goal != self.b:
            self.a = self.at(t)
            self.b = goal
            self.t0 = t
        return self

    def at(self, t=None):
        if MODE == "off":
            return self.b
        t = now() if t is None else t
        return self.a + (self.b - self.a) * ease((t - self.t0) / self.dur if self.dur > 0 else 1.0, self.how)

    def busy(self, t=None):
        return (now() if t is None else t) - self.t0 < self.dur


class Governor:
    """Keeps the frame rate: when frames run long it sheds the ambient effects (level 1), then the cosmetic
    combat effects (level 2).  What a man is doing - his pose, his step - is never shed."""
    SHED = (30.0, 46.0)              # a smoothed frame this long (ms) sheds tier 2, then tier 1
    BACK = (21.0, 34.0)              # and it must come back under this to have them again

    def __init__(self):
        self.ms = 0.0
        self.level = 0

    def feed(self, ms: float) -> int:
        self.ms = ms if self.ms <= 0 else self.ms * 0.85 + ms * 0.15
        if self.level < 2 and self.ms > self.SHED[self.level]:
            self.level += 1
        elif self.level > 0 and self.ms < self.BACK[self.level - 1]:
            self.level -= 1
        return self.level

    def allows(self, tier: int) -> bool:
        return tier <= 2 - self.level


class Particles:
    """A fixed pool.  A particle is born with a place, a velocity and a lifetime and is never touched again:
    where it is now is worked out from its age, so a frame costs one pass over the pool and nothing is
    integrated.  Its scatter comes from a hash of the seed it was born with - the same blast throws the same
    clods every time, and the game's dice are never rolled."""
    CAP = 900                        # particles alive at once (a new one takes the oldest one's place)
    DRAW = 200                       # and drawn in one frame

    def __init__(self):
        n = self.CAP
        self.x = np.zeros(n, np.float32)
        self.y = np.zeros(n, np.float32)
        self.vx = np.zeros(n, np.float32)
        self.vy = np.zeros(n, np.float32)
        self.born = np.full(n, -1e9, np.float64)
        self.life = np.ones(n, np.float32)
        self.scale = np.ones(n, np.float32)
        self.kind = np.zeros(n, np.int16)
        self.phase = np.zeros(n, np.float32)
        self.i = 0
        self.count = 0               # emitted since the start (tests)

    def clear(self):
        self.born[:] = -1e9

    def emit(self, name, wx, wy, t, seed=0, n=None, scale=1.0, vx=0.0, vy=0.0, delay=0.0, gov=None):
        e = EFFECTS[name]
        if MODE == "off" or (gov is not None and not gov.allows(e["tier"])):
            return 0
        n = e["n"] if n is None else n
        if MODE == "reduced":                    # reduced motion: the quick things only, and fewer of them -
            if e["life"][1] > 1.0 or e["tier"] > 1:        # nothing that hangs about or drifts
                return 0
            n = (n + 1) // 2
        k = _KI[name]
        seed = int(seed) * 7919 + k * 104729
        for j in range(n):
            i = self.i
            self.i = (i + 1) % self.CAP
            r1, r2, r3, r4 = jig(seed + j, 1), jig(seed + j, 2), jig(seed + j, 3), jig(seed + j, 4)
            sp = e["speed"][0] + (e["speed"][1] - e["speed"][0]) * r1
            if e["dir"] == "radial":
                ang = r2 * math.tau
            elif e["dir"] == "up":
                ang = -math.pi / 2 + (r2 - 0.5) * 1.3
            else:
                ang, sp = 0.0, 0.0
            self.x[i] = wx + (r3 - 0.5) * 2 * e["spread"]
            self.y[i] = wy + (r4 - 0.5) * 2 * e["spread"]
            self.vx[i] = vx + math.cos(ang) * sp
            self.vy[i] = vy + math.sin(ang) * sp * (0.6 if e["dir"] == "radial" else 1.0) - \
                (e["lift"][0] + (e["lift"][1] - e["lift"][0]) * r3)
            self.born[i] = t + delay + (0.04 * j if e["tier"] == 1 and n > 3 and e["dir"] == "none" else 0.0)
            self.life[i] = e["life"][0] + (e["life"][1] - e["life"][0]) * r4
            self.scale[i] = scale
            self.kind[i] = k
            self.phase[i] = r1 * 6.283
        self.count += n
        return n

    def alive(self, t) -> int:
        age = t - self.born
        return int(((age >= 0) & (age < self.life)).sum())

    def pending(self, t) -> bool:
        return bool((t - self.born < self.life).any())

    def kinds(self, t=None):
        """Names of the kinds in the air (or still to come) - for tests."""
        m = (t - self.born < self.life) if t is not None else self.born > -1e8
        return {KINDS[k] for k in np.unique(self.kind[m])}

    def frame(self, t, wind, level=0):
        """Everything in the air at time t: (index, x, y, size, alpha, rgb, layer, frame) arrays, world tiles."""
        age = (t - self.born).astype(np.float32)
        live = (age >= 0) & (age < self.life)
        if level:
            live &= K_TIER[self.kind] <= 2 - level
        idx = np.nonzero(live)[0]
        if not len(idx):
            return None
        if len(idx) > self.DRAW:                       # too many: the combat ones first, then the newest
            order = np.lexsort((-self.born[idx], K_TIER[self.kind[idx]]))
            idx = idx[order[:self.DRAW]]
        age = age[idx]
        kd = self.kind[idx]
        k = age / self.life[idx]
        wob = K_WOB[kd]
        x = self.x[idx] + self.vx[idx] * age + K_WIND[kd] * wind[0] * 0.5 * age * age + \
            wob * np.sin(age * 5.0 + self.phase[idx])
        y = self.y[idx] + (self.vy[idx] + K_RISE[kd]) * age + 0.5 * K_G[kd] * age * age + \
            K_WIND[kd] * wind[1] * 0.25 * age * age
        size = (K_SIZE[kd, 0] + (K_SIZE[kd, 1] - K_SIZE[kd, 0]) * k) * self.scale[idx]
        fade = K_FADE[kd]
        f = np.where(fade == 0, (1.0 - k) ** 0.8 * np.minimum(1.0, k * 6 + 0.25),
                     np.where(fade == 1, np.sin(k * math.pi), np.minimum(1.0, (1.0 - k) * 5.0)))
        alpha = K_A[kd] * f
        rgb = K_RGB[kd] + (K_RGB2[kd] - K_RGB[kd]) * k[:, None]
        fr = (age * 9.0 + self.phase[idx]).astype(np.int32) % np.maximum(K_FRAMES[kd], 1)
        return kd, x, y, size, alpha, rgb, K_LAYER[kd], fr




def set_mode(settings) -> str:
    """Read Options > Animation (and Reduce motion, which caps it) once a frame."""
    global MODE
    st = settings or {}
    m = st.get("animation", "full")
    if m not in MODES:
        m = "full"
    if st.get("reduce_motion") and m == "full":
        m = "reduced"
    MODE = m
    return m


def now() -> float:
    if MODE == "off":
        return 0.0
    if _held is not None:
        return _held
    return time.monotonic() - _T0


def hold(t=0.0):
    """Stop the clock at t (seconds); step() moves it on.  hold(None) lets it run again."""
    global _held
    _held = t


def step(dt=1.0 / FPS) -> float:
    global _held
    _held = (now() if _held is None else _held) + dt
    return _held


def interval(busy=False) -> float:
    """How long the window may sleep between frames while nobody's pressing anything."""
    if MODE == "full" or (MODE == "reduced" and busy):
        return 1.0 / FPS
    return 0.25


def jig(i: int, salt: int = 0) -> float:
    """A steady number in [0, 1) for this id: one man's breathing isn't in step with the next man's."""
    h = (int(i) * 2654435761 + salt * 40503 + 12345) & 0xFFFFFFFF
    h ^= h >> 15
    h = (h * 2246822519) & 0xFFFFFFFF
    h ^= h >> 13
    return (h & 0xFFFF) / 65536.0


class Track:
    """One man or vehicle as the screen last drew him."""
    __slots__ = ("ent", "wx", "wy", "z", "seen", "fx", "fy", "t0", "dur", "moved_at", "gait", "fired_seen", "fired_at",
                 "loaded", "reload_at", "thrown", "throw_at", "climb_at", "turret", "turn_from", "turn_at",
                 "look", "puff_at", "fresh", "supp", "duck_at", "hit_seen", "hit_at", "hit_kind", "sq_state",
                 "signal_at", "signal", "breath_n", "burning", "cook_n", "gone", "work_at", "mate_at", "ev_seen",
                 "cooked", "toff", "slew_seen", "slew_at", "slew_dir", "lc", "ramp_at", "bailed", "melee_seen",
                 "melee_at")

    def __init__(self, ent=None):
        self.ent = ent
        self.wx = self.wy = 0
        self.z = 0
        self.seen = -9
        self.fx = self.fy = 0.0          # where the slide started, in tiles from where he is now
        self.t0 = -9.0
        self.dur = 0.2
        self.moved_at = -9.0
        self.gait = "walk"
        self.fired_seen = None
        self.fired_at = -9.0
        self.loaded = None
        self.reload_at = -9.0
        self.thrown = None
        self.throw_at = -9.0
        self.climb_at = -9.0
        self.turret = None
        self.turn_from = 0
        self.turn_at = -9.0
        self.look = None
        self.puff_at = -9.0
        self.fresh = True
        self.supp = None
        self.duck_at = -9.0
        self.hit_seen = None
        self.hit_at = -9.0
        self.hit_kind = 0
        self.sq_state = None
        self.signal_at = -9.0
        self.signal = 0
        self.breath_n = None
        self.burning = None
        self.cook_n = None
        self.gone = False
        self.work_at = -9.0
        self.mate_at = None
        self.ev_seen = None
        self.cooked = False
        self.toff = None
        self.slew_seen = None
        self.slew_at = -9.0
        self.slew_dir = 0
        self.lc = None
        self.ramp_at = -9.0
        self.bailed = None
        self.melee_seen = None
        self.melee_at = -9.0


SIGNALS = {"assault": 0, "bound": 0, "flank": 0, "banzai": 0, "advance": 0, "move": 0,      # forward
           "hold": 1, "idle": 1, "halt": 1,                                                 # halt
           "engaged": 2, "contact": 2, "ambush": 2,                                         # down
           "retreat": 3, "rout": 3, "rally": 3, "regroup": 3}                               # on me
CHORE_ACT = {"clean": "reload", "ammo": "reload", "rest": "sit", "letter": "sit", "brew": "sit", "dig": "dig"}
CHORE_FRAME = {"rest": 0, "letter": 2, "brew": 4}


def death_kind(cause: str) -> str:
    """How a man died, as the screen tells it: shot, blast, fire, crushed or drowned."""
    c = (cause or "").lower()
    if "drown" in c:
        return "drowned"
    if "crush" in c:
        return "crushed"
    if "burn" in c:
        return "fire"
    if "round" in c or "bayonet" in c or "knife" in c:
        return "shot"
    if "fragment" in c or "shell" in c or "grenade" in c or "mine" in c or "bomb" in c or "destruction" in c or \
            "blast" in c or "mortar" in c:
        return "blast"
    return "shot"


class Animator:
    def __init__(self):
        self.tracks: dict[int, Track] = {}
        self.n = 0                       # frames drawn
        self.t = 0.0
        self.origin = (0, 0)
        self.parts = Particles()
        self.gov = Governor()
        self.smoulder: dict = {}         # (wx, wy) -> [until, next puff]
        self.shots: list = []            # tracers in flight: [wx0, wy0, wx1, wy1, leaves at, flight, kind]
        self.deaths: list = []           # men falling: dict(wx, wy, born, look, kind, face)
        self.fx_seen: set = set()
        self.fx_list = None
        self.planes: dict = {}           # aircraft overhead: id -> [where, since when, how far a turn, last frame]
        self.notes: list = []            # things the game told us in passing (note()): wire cut, a charge set, a drop
        self.bailers: list = []          # crews getting out: dict(wx, wy, born, n, nation, fire)
        self.chutes: list = []           # parachutes coming down: [wx, wy, born]
        self.guns: dict = {}             # the ships' batteries: id -> [rounds left when last looked, last flash]
        self.inspirers = (None, frozenset())
        self.jolt = (-9.0, 0.0)          # when a shell last landed close to you, and how close
        self.bucket = None               # the last quarter-second the country was stirred in
        self.frame_at = None

    # ------------------------------------------------------------ a frame
    def begin(self, game):
        """Start a frame: the time, and where this map sits in the world (the moving world reframes under us)."""
        global _CURRENT
        _CURRENT = weakref.ref(self)
        self.n += 1
        self.t = now()
        self.frame_at = time.perf_counter()
        try:
            from .marks import world_of
            self.origin = world_of(game, 0, 0)
        except Exception:
            self.origin = (0, 0)
        if self.n % 90 == 0:             # forget whoever hasn't been seen for a while
            old = self.n - 30
            self.tracks = {k: v for k, v in self.tracks.items() if v.seen >= old}
        t = self.t
        if MODE == "off":
            self.parts.clear()
            self.smoulder = {}
            self.shots = []
            self.deaths = []
        else:
            if self.shots:
                self.shots = [s for s in self.shots if t < s[4] + s[5]]
            if self.deaths:
                self.deaths = [d for d in self.deaths if t - d["born"] < d["dur"]]
            if self.bailers:
                self.bailers = [d for d in self.bailers if t - d["born"] < 1.1]
            if self.chutes:
                self.chutes = [c for c in self.chutes if t - c[2] < 1.6]
            if self.notes:
                self._take_notes()
        return self.t

    def done(self):
        """The frame is on the screen: tell the governor how long it took."""
        if self.frame_at is not None:
            self.gov.feed((time.perf_counter() - self.frame_at) * 1000.0)
            self.frame_at = None

    @property
    def level(self) -> int:
        return self.gov.level if MODE == "full" else 0

    def moving(self) -> bool:
        """Is anything still in mid-step?  (Reduced motion sleeps unless it is.)"""
        t = now()
        return bool(self.shots) or bool(self.deaths) or bool(self.bailers) or bool(self.chutes) or \
            self.parts.pending(t) or \
            any(t - tr.t0 < tr.dur + 0.5 or t - tr.fired_at < 0.4 or t - tr.hit_at < 0.5
                for tr in self.tracks.values() if tr.seen >= self.n - 1)

    def _take_notes(self):
        """What the game mentioned in passing since the last frame (note()): seen now, once."""
        notes, self.notes = self.notes, []
        ox, oy = self.origin
        for kind, x, y, who in notes:
            tr = self.tracks.get(who) if who is not None else None
            if kind in ("wire", "charge"):
                if tr is not None:
                    tr.work_at = self.t                        # he's down on a knee at it for a moment
                if kind == "wire":
                    self.emit("spark", ox + x + 0.5, oy + y + 0.5, x * 31 + y, n=2)
                    self.emit("chips", ox + x + 0.5, oy + y + 0.5, x * 31 + y, n=2)
            elif kind == "chute":
                self.chutes.append([ox + x, oy + y, self.t + 0.12 * (len(self.chutes) % 6)])
                if len(self.chutes) > 40:
                    del self.chutes[:-40]

    def emit(self, name, wx, wy, seed=0, **kw):
        return self.parts.emit(name, wx, wy, self.t, seed, gov=self.gov if MODE == "full" else None, **kw)

    def puff(self, wx, wy, kind, life=1.0, vx=0.0, vy=-0.35):
        """(the first pass's name for it: one puff of smoke, exhaust or dust)"""
        self.emit(kind if kind in EFFECTS else "smoke", wx, wy, int(wx * 31 + wy * 17 + self.n), vx=vx, vy=0.0)

    def track(self, e, pace="walk") -> Track:
        """Note where a visible man or vehicle is; if he's a step from where we last drew him, start the slide."""
        tr = self.tracks.get(e.id)
        wx, wy = self.origin[0] + e.x, self.origin[1] + e.y
        z = getattr(e, "z", 0)
        t = self.t
        if tr is None:
            tr = self.tracks[e.id] = Track(e)
            fresh = True
        else:
            fresh = tr.seen < self.n - 1          # out of sight in between: no sliding in from where he was
        tr.fresh = fresh
        if not fresh and MODE != "off" and (wx != tr.wx or wy != tr.wy):
            dx, dy = tr.wx - wx, tr.wy - wy
            if abs(dx) <= 2 and abs(dy) <= 2:
                if t - tr.t0 < tr.dur:            # still on the last step: carry on from where he's got to
                    k = 1.0 - (t - tr.t0) / tr.dur
                    dx += tr.fx * k
                    dy += tr.fy * k
                    dx = max(-2.5, min(2.5, dx))
                    dy = max(-2.5, min(2.5, dy))
                tr.fx, tr.fy = float(dx), float(dy)
                tr.dur = SLIDE.get(pace, 0.24)
                tr.t0 = t - tr.dur * 0.2          # (already under way: the first frame isn't spent standing)
            else:
                tr.t0 = -9.0
            tr.moved_at = t
        if not fresh and z != tr.z and MODE != "off":
            tr.climb_at = t
            tr.fx, tr.fy = 0.0, 0.5 if z > tr.z else -0.5      # up the stairs: he rises into place
            tr.t0 = t
            tr.dur = 0.4
        tr.wx, tr.wy, tr.z = wx, wy, z
        fired = getattr(e, "fired_turn", -99)
        if tr.fired_seen is not None and fired != tr.fired_seen and not fresh and MODE != "off":
            tr.fired_at = t
        tr.fired_seen = fired
        tr.seen = self.n
        return tr

    def offset(self, tr) -> tuple[float, float]:
        """How far (in tiles) to draw him from his tile right now."""
        k = (self.t - tr.t0) / tr.dur if tr.dur > 0 else 1.0
        if k >= 1.0 or k < 0.0:
            return 0.0, 0.0
        k = 1.0 - k
        return tr.fx * k, tr.fy * k

    # ------------------------------------------------------------ soldiers
    def look(self, a, game, tr):
        """His kit as a sprite key, worked out once a turn (kept here, not on the man: nothing drawn is saved)."""
        c = tr.look
        now_ = (a.stance, getattr(a, "face", 1), a.downed, a.state)
        if c is None or c[0] != game.turn or c[2] != now_:
            from .figures import look
            c = tr.look = (game.turn, look(a, game), now_)
        return c[1]

    def soldier(self, a, game, tr) -> tuple[str, int]:
        """What he's doing, as (act, frame) for figures.animate - '' when he's just standing as painted."""
        if MODE == "off":
            return "", 0
        full = MODE == "full"
        t = self.t
        ph = jig(a.id)
        b = a.body
        fresh = tr.fresh
        # a hit, the moment it lands: where it took him decides how he goes (leg, head, or the body)
        hit = a.hit_turn
        if tr.hit_seen is not None and hit != tr.hit_seen and not fresh:
            tr.hit_at = t
            part = b.wounds[-1].part if b.wounds else "torso"
            tr.hit_kind = 1 if "leg" in part else 2 if part == "head" else 0
        tr.hit_seen = hit
        # a near miss: the fear jumps, and so does he
        sup = a.suppression
        if tr.supp is not None and sup - tr.supp >= 12 and not fresh:
            tr.duck_at = t
        tr.supp = sup
        if a.state == "surrendered":
            return ("sway", int(t * 1.1 + ph * 2) % 2) if full else ("", 0)
        if a.downed:
            if not b.conscious:
                return "", 0                                   # out cold: quite still
            if t - tr.moved_at < tr.dur + 0.4:
                return "writhe", int((t - tr.moved_at) * 5.0) % 3      # dragging himself along
            if not full:
                return "", 0
            return "writhe", int(t * 2.6 + ph * 3) % 3
        if a.ai.get("sleeping") is not None:
            return "sleep", (int(t * 0.7 + ph * 2) % 2 if full else 0)
        if t - tr.hit_at < 0.38:
            return "hit", tr.hit_kind
        # the things that happen in an instant, seen as they happen
        w = a.weapon
        loaded = (id(w), w.loaded) if w is not None else None
        if tr.loaded is not None and loaded is not None and loaded[0] == tr.loaded[0] and loaded[1] > tr.loaded[1]:
            tr.reload_at = t
        tr.loaded = loaded
        thrown = a.stats.get("grenades", 0)
        if tr.thrown is not None and thrown > tr.thrown:
            tr.throw_at = t
        tr.thrown = thrown
        # a leader's arm: the section's orders have just changed
        sq = a.squad
        if sq is not None and sq.leader is a:
            st = getattr(sq, "state", None)
            if tr.sq_state is not None and st != tr.sq_state and not fresh and st in SIGNALS:
                tr.signal_at, tr.signal = t, SIGNALS[st]
            tr.sq_state = st
        mel = a.ai.get("melee_turn")
        if mel is not None and mel != tr.melee_seen:
            if tr.melee_seen is not None or mel >= game.turn - 1:
                tr.melee_at = t
            tr.melee_seen = mel
        if t - tr.melee_at < 0.5 and a.stance != 2:
            return "melee", int((t - tr.melee_at) * 6.0) % 2               # hand to hand: the butt, then the point
        if t - tr.fired_at < 0.26 and w is not None:
            if w.t.kind == "gun" and w.t.cat == "mortar" and a.stance != 2:
                return "mortar", 1                                         # the bomb gone down the tube
            return "fire", 0 if t - tr.fired_at < 0.12 else 1
        if t - tr.work_at < 0.8 and a.stance != 2:
            return "work", int((t - tr.work_at) * 5.0) % 2                 # cutting wire, setting a charge
        if t - tr.throw_at < 0.5:
            return "throw", 0 if t - tr.throw_at < 0.2 else 1
        m = game.map
        deep = False
        try:
            from . import tiles as T
            deep = T.WATER[m.t[a.x, a.y]] >= 2 and not a.z
        except Exception:
            pass
        striding = t - tr.moved_at < tr.dur + 0.3
        if striding or a.moved_turn >= game.turn - 1:
            pace = a.ai.get("pace_now", "walk")
            if deep:
                gait = "swim"
            elif t - tr.climb_at < 0.5:
                gait = "climb"
            elif a.stance == 2:
                gait = "crawl"
            elif a.carrying is not None:
                gait = "drag"
            elif pace in ("run", "sprint"):
                rout = (sq is not None and getattr(sq, "state", "") == "rout") or a.state == "fled" or \
                    (a.morale < 10 and a.suppression > 50)
                gait = "flee" if rout else "run"
            elif a.stance == 1 or pace == "sneak":
                gait = "creep"
            else:
                gait = "walk"
            tr.gait = gait
            if striding and full:
                return gait, int((t - tr.moved_at) * STRIDE_HZ.get(gait, 6.0) + 0.5) % 4
            if full:                                           # on the move this turn: he keeps stepping, gently,
                return gait, int(t * MARCH_HZ.get(gait, 2.4) + ph * 4) % 4      # while you think
            return gait, 0
        if deep:
            return "swim", (int(t * 1.6 + ph * 2) % 2) * 2 if full else 0
        if t - tr.duck_at < 0.42 and a.stance != 2:
            return "duck", 0
        if t - tr.reload_at < 0.9:
            if w is not None and w.t.kind == "gun" and w.t.cat == "mortar" and a.stance != 2:
                return "mortar", 0                                         # the next bomb held over the muzzle
            return "reload", int((t - tr.reload_at) * 4.5) % 2
        if a.role in ("lmg_assistant", "hmg_assistant") and a.stance != 2:
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
                g_ = game.soldier_at.get((a.x + dx, a.y + dy))
                if g_ is not None and g_.fired_turn >= game.turn - 1 and g_.role in ("lmg_gunner", "hmg_gunner"):
                    return "feed", int(t * 7.0) % 2                        # the No. 2, feeding the belt
        job = a.ai.get("mate")
        if job is not None and job.get("at", 0) <= game.turn <= job.get("until", -1):
            k_ = job.get("kind")
            if k_ in ("dig", "hole"):
                return "dig", (int(t * 3.4 + ph * 3) % 3 if full else 1)   # digging beside his mate
            if k_ == "dress":
                return "treat", (int(t * 1.7 + ph * 4) % 4 if full else 0)
            if k_ == "gun":
                return "feed", (int(t * 3.0) % 2 if full else 0)
        if a.id in self.inspirers[1] and a.stance != 2:
            return "signal", (int(t * 4.0) % 2 if full else 0)             # up, and waving them on
        if t - tr.signal_at < 0.9 and a.stance != 2:
            return "signal", tr.signal * 2 + int((t - tr.signal_at) * 5.0) % 2
        if a.ai.get("dig_work_until", -1) >= game.turn:
            return "dig", (int(t * 3.6 + ph * 3) % 3 if full else 1)
        if a.ai.get("treating", 0) > game.turn:
            return "treat", (int(t * 1.7 + ph * 4) % 4 if full else 0)
        if a.fired_turn >= game.turn - 2 or (a.aim_turns > 0 and a.aim_target is not None):
            return "", 0                                       # aiming: dead steady
        sh = a.shout
        if sh and sh[1] > game.turn and a.stance != 2:
            return "shout", (int(t * 3.4 + ph * 2) % 2 if full else 0)
        chore = a.ai.get("chore")
        if chore and chore[1] >= game.turn and chore[0] in CHORE_ACT and a.stance != 2:
            act = CHORE_ACT[chore[0]]                          # the quiet hours: cleaning a rifle, a letter, a brew
            if act == "sit":
                return "sit", CHORE_FRAME[chore[0]] + (int(t * 0.8 + ph * 2) % 2 if full else 0)
            if act == "dig":
                return "dig", (int(t * 3.0 + ph * 3) % 3 if full else 1)
            return "reload", (int(t * 1.3 + ph * 2) % 2 if full else 0)
        if not full:
            return "", 0
        if chore and chore[0] == "watch" and chore[1] >= game.turn:
            return ("shift", 0) if int(t * 0.22 + ph * 5) % 5 == 0 else ("idle", int(t * 0.6 + ph * 2) % 2)
        return "idle", int(t * (0.55 + 0.2 * ph) + ph * 2) % 2

    # ------------------------------------------------------------ what the game says happened, seen once
    def observe(self, game):
        """Read the turn's shots and blasts (game.effects) once each and set off what they look like: streaks
        in flight, a strike where each lands, the burst of a shell.  Reading only - the list isn't touched."""
        if MODE == "off":
            return
        eff = game.effects
        key = (id(eff), len(eff))
        if key != self.fx_list:
            self.fx_list = key
            if len(self.fx_seen) > 4000:
                self.fx_seen.clear()
            for e in eff:
                k = e.get("kind")
                sig = (k, e.get("t"), e.get("x", e.get("x0")), e.get("y", e.get("y0")), e.get("x1"), e.get("y1"),
                       tuple(e["pts"][0]) if e.get("pts") else None)
                if sig in self.fx_seen:
                    continue
                self.fx_seen.add(sig)
                try:
                    if k == "tracer":
                        self._shot(game, e)
                    elif k == "explosion":
                        self._blast(game, e)
                    elif k == "splash":
                        self.emit("spout", self.origin[0] + e["x"] + 0.5, self.origin[1] + e["y"] + 0.5, e["x"] * 7 + e["y"])
                        self.emit("ripple", self.origin[0] + e["x"] + 0.5, self.origin[1] + e["y"] + 0.5, e["x"])
                    elif k == "flame":
                        for j, (x, y) in enumerate(e["pts"][::2][:6]):
                            self.emit("ember", self.origin[0] + x + 0.5, self.origin[1] + y + 0.5, x * 13 + y + j,
                                      delay=0.03 * j)
                            self.emit("smoke", self.origin[0] + x + 0.5, self.origin[1] + y + 0.3, x + y * 5,
                                      delay=0.2 + 0.05 * j)
                except Exception:
                    if STRICT:
                        raise
        if MODE != "full":
            return
        t = self.t
        for k, rec in list(self.smoulder.items()):               # a shell hole smokes for a while
            if t > rec[0]:
                del self.smoulder[k]
            elif t >= rec[1]:
                rec[1] = t + 0.9
                self.emit("smoke", k[0] + 0.5, k[1] + 0.4, int(t * 7) + k[0])

    blasts = observe                                             # (the first pass's name)

    def _shot(self, game, e):
        from . import tiles as T
        m = game.map
        ox, oy = self.origin
        x0, y0, x1, y1 = e["x0"], e["y0"], e["x1"], e["y1"]
        t = self.t
        dist = math.hypot(x1 - x0, y1 - y0)
        rocket = bool(e.get("rocket"))
        shooter = game.soldier_at.get((x0, y0))
        gun = game.vehicle_at.get((x0, y0)) if shooter is None else None
        n, gap = 1, 0.09
        if e.get("mg"):
            # each gun has its own voice: the burst and the beat come from the weapon in his hands
            wt = shooter.weapon.t if shooter is not None and shooter.weapon is not None else None
            n = max(2, min(6, int(getattr(wt, "burst", 4) or 4)))
            gap = max(0.035, min(0.15, (getattr(wt, "shot_cost", None) or getattr(wt, "shot", None) or 60) / 100.0 * 0.11))
        speed = 26.0 if rocket else 70.0
        flight = max(0.07, min(0.45, dist / speed))
        seed = x0 * 31 + y0 * 17 + x1 * 7 + y1 + int(e.get("t", 0)) * 3
        for j in range(n):
            jx, jy = ((jig(seed + j, 5) - 0.5) * 0.7, (jig(seed + j, 6) - 0.5) * 0.7) if j else (0.0, 0.0)
            self.shots.append([ox + x0 + 0.5, oy + y0 + 0.5, ox + x1 + 0.5 + jx, oy + y1 + 0.5 + jy, t + j * gap, flight,
                               "rocket" if rocket else "mg" if e.get("mg") else "shot"])
        if len(self.shots) > 120:
            del self.shots[:-120]
        # at the muzzle: smoke that hangs, brass, and for a big gun the blast along the ground
        ux, uy = ((x1 - x0) / dist, (y1 - y0) / dist) if dist else (1.0, 0.0)
        mx, my = ox + x0 + 0.5 + ux * 0.6, oy + y0 + 0.5 + uy * 0.6
        self.emit("gunsmoke", mx, my, seed)
        if shooter is not None and not rocket:
            for j in range(min(n, 3)):
                self.emit("brass", ox + x0 + 0.5, oy + y0 + 0.4, seed + j, delay=j * gap)
        if gun is not None and not e.get("mg"):
            self.emit("blastdust", mx, my, seed)
            self.emit("flash", mx, my, seed, scale=0.7)
        if rocket:
            for j in range(4):
                k = (j + 1) / 5
                self.emit("gunsmoke", ox + x0 + 0.5 + (x1 - x0) * k, oy + y0 + 0.5 + (y1 - y0) * k, seed + j,
                          delay=flight * k)
        # a shot near a tree puts the birds up
        if m.in_bounds(x0, y0) and jig(seed, 9) < 0.3:
            tree = T.ID.get("tree")
            box = m.t[max(0, x0 - 3):x0 + 4, max(0, y0 - 3):y0 + 4]
            hit = np.argwhere(box == tree)
            if len(hit):
                bx, by = hit[int(jig(seed, 10) * len(hit)) % len(hit)]
                self.emit("bird", ox + max(0, x0 - 3) + bx + 0.5, oy + max(0, y0 - 3) + by + 0.3, seed)
        # where it lands
        if rocket or not m.in_bounds(x1, y1):
            return
        for j in range(min(n, 3)):
            jx, jy = ((jig(seed + j, 5) - 0.5) * 0.7, (jig(seed + j, 6) - 0.5) * 0.7) if j else (0.0, 0.0)
            self.strike(game, x1, y1, seed + j, flight + j * gap, jx, jy)

    def strike(self, game, x, y, seed=0, delay=0.0, jx=0.0, jy=0.0):
        """A bullet arriving at (x, y): what it throws up depends on what it hit."""
        from . import tiles as T
        m = game.map
        wx, wy = self.origin[0] + x + 0.5 + jx, self.origin[1] + y + 0.5 + jy
        tid = int(m.t[x, y])
        key = T.DEFS[tid].key
        if (x, y) in game.vehicle_at:
            self.emit("spark", wx, wy, seed, delay=delay)                  # off the plate
        elif T.WATER[tid]:
            self.emit("spout", wx, wy, seed, delay=delay)
            self.emit("ripple", wx, wy, seed, delay=delay)
        elif key in ("tree", "palm", "bamboo", "hedge", "jungle", "bush") or "wood" in key or "fence" in key or \
                "door" in key or "plank" in key:
            self.emit("splinter", wx, wy, seed, delay=delay)
        elif not T.WALK[tid]:
            self.emit("chips", wx, wy, seed, delay=delay)                  # masonry
            self.emit("dirt", wx, wy, seed, n=1, delay=delay)
            if jig(seed, 11) < 0.35:
                self.emit("spark", wx, wy, seed, n=2, delay=delay)         # and now and then it sings off
        else:
            self.emit("dirt", wx, wy, seed, delay=delay)
            self.emit("clodlet", wx, wy, seed, delay=delay)

    def _blast(self, game, e):
        """A shell: seen falling in its last moment, then flash, fireball, the ring going out, clods thrown and
        falling back, and a column that stands and leans with the wind.  The bigger the shell, the bigger all of it."""
        from . import tiles as T
        m = game.map
        x, y, r = e["x"], e["y"], int(e.get("r", 1) or 0)
        if r < 1:
            self.emit("flash", self.origin[0] + x + 0.5, self.origin[1] + y + 0.5, x + y, scale=0.5)
            return
        wx, wy = self.origin[0] + x + 0.5, self.origin[1] + y + 0.5
        seed = x * 131 + y * 17 + int(e.get("t", 0))
        sc = 0.55 + 0.33 * r
        d = 0.0
        if r >= 2:                                                       # big enough to have come from the sky
            d = 0.11
            self.shots.append([wx + 1.4, wy - 5.0, wx, wy, self.t, d, "bomb"])
        tid = int(m.t[x, y]) if m.in_bounds(x, y) else 0
        wet = bool(T.WATER[tid]) if m.in_bounds(x, y) else False
        self.emit("flash", wx, wy, seed, scale=sc, delay=d)
        self.emit("shock", wx, wy, seed, scale=sc, delay=d + 0.02)
        if wet:
            self.emit("spout", wx, wy, seed, n=8 + 4 * r, scale=1.0 + 0.5 * r, delay=d)
            self.emit("ripple", wx, wy, seed, scale=1.5 + r, delay=d + 0.1)
        else:
            self.emit("fireball", wx, wy, seed, n=2 + 2 * r, scale=sc, delay=d)
            self.emit("clod", wx, wy, seed, n=5 + 3 * r, scale=0.8 + 0.15 * r, delay=d + 0.03)
            self.emit("spark", wx, wy, seed, n=3 + r, delay=d)
            for j in range(min(3, r)):
                self.emit("column", wx, wy - 0.2, seed + j, scale=0.7 + 0.2 * r, delay=d + 0.15 + 0.35 * j)
            if MODE == "full":
                k = (self.origin[0] + x, self.origin[1] + y)
                if k not in self.smoulder:
                    self.smoulder[k] = [self.t + 5.0 + 3.0 * jig(seed), self.t + 0.9]
                if len(self.smoulder) > 48:
                    for q in sorted(self.smoulder, key=lambda q: self.smoulder[q][0])[:-48]:
                        del self.smoulder[q]
        # a burst among trees brings the leaves down
        if m.in_bounds(x, y):
            box = m.t[max(0, x - r):x + r + 1, max(0, y - r):y + r + 1]
            if (box == T.ID.get("tree")).any() or (box == T.ID.get("palm", -1)).any():
                self.emit("leafburst", wx, wy - 0.3, seed, n=6 + 3 * r, delay=d)
                self.emit("splinter", wx, wy, seed, n=4 + r, delay=d)
        # how close was that to you?
        p = game.player
        if p is None:
            return
        px, py = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
        near = math.hypot(px - x, py - y)
        if near <= r + 7:
            power = min(1.0, (r + 1.0) / (near + 1.5))
            if power > self.jolt[1] or self.t - self.jolt[0] > 0.6:
                self.jolt = (self.t + d, power)
            if m.in_bounds(px, py) and T.FLOOR[m.t[px, py]] and MODE == "full":
                for j in range(8):                                       # under a roof: the plaster comes down
                    ax, ay = px + int((jig(seed + j, 12) - 0.5) * 7), py + int((jig(seed + j, 13) - 0.5) * 5)
                    if m.in_bounds(ax, ay) and T.FLOOR[m.t[ax, ay]]:
                        self.emit("ceiling", self.origin[0] + ax + 0.5, self.origin[1] + ay + 0.1, seed + j,
                                  delay=d + 0.05 * j)

    def fallen(self, game, visible):
        """Men we were drawing a moment ago who are dead now: each goes down in his own way, once."""
        if MODE == "off":
            return
        last = self.n - 1
        for tr in self.tracks.values():
            if tr.seen != last or tr.gone:
                continue
            a = tr.ent
            b = getattr(a, "body", None)
            if a is None or b is None or a.alive:
                continue
            tr.gone = True
            if not visible(a.x, a.y) or tr.look is None:
                continue
            kind = death_kind(b.cause)
            wx, wy = tr.wx + 0.5, tr.wy + 0.5
            seed = a.id
            self.deaths.append(dict(wx=tr.wx, wy=tr.wy, born=self.t, look=tr.look[1], kind=kind,
                                    face=1 if getattr(a, "face", 1) >= 0 else -1, seed=seed, head="head" in (b.cause or ""),
                                    dur={"shot": 0.55, "blast": 0.7, "fire": 1.1, "crushed": 0.3, "drowned": 1.2}[kind]))
            if kind == "shot":
                self.emit("blood", wx, wy - 0.2, seed)
            elif kind == "blast":
                self.emit("blood", wx, wy - 0.2, seed, n=4)
                self.emit("dirt", wx, wy, seed)
            elif kind == "fire":
                for j in range(6):
                    self.emit("flame", wx, wy - 0.2, seed + j, delay=j * 0.16)
                    self.emit("smoke", wx, wy - 0.4, seed + j, delay=0.1 + j * 0.16)
            elif kind == "crushed":
                self.emit("dust", wx, wy, seed)
            elif kind == "drowned":
                for j in range(3):
                    self.emit("ripple", wx, wy, seed + j, delay=0.3 * j)
            if kind not in ("drowned", "fire"):
                self.emit("pool", wx, wy + 0.15, seed, delay=0.5)        # and the blood spreads under him

    def dying_at(self):
        """World tiles where a man is still falling (his body isn't drawn lying there yet)."""
        return {(d["wx"], d["wy"]) for d in self.deaths}


def note(game, kind, x, y, who=None):
    """A word from the game to the screen: something happened here that leaves no trace to read afterwards
    (a strand of wire cut, a charge pressed home, a man hitting the ground under a parachute).  Kept beside
    the game on the animator, never on it; with animation off - every headless run - it is one comparison."""
    if MODE == "off":
        return
    an = of(game)
    if len(an.notes) < 200:
        an.notes.append((kind, int(x), int(y), who))


_ARRIVED: dict = {}


def arrival(key, dur=0.28) -> float:
    """1.0 the moment the screen first sees this thing (a message, a changed value), easing to 0 over dur:
    for whatever should slide or pulse in rather than just appear.  Always 0 with animation off."""
    if MODE == "off":
        return 0.0
    t = now()
    t0 = _ARRIVED.get(key)
    if t0 is None:
        if len(_ARRIVED) > 600:
            for k in list(_ARRIVED)[:300]:
                del _ARRIVED[k]
        t0 = _ARRIVED[key] = t
    k = (t - t0) / dur
    return 0.0 if k >= 1.0 or k < 0.0 else 1.0 - ease(k, "out")


_SETTLE: dict = {}


def settle(key, goal, dur=0.24, how="back", wrap=None) -> float:
    """A needle coming to rest: ask each frame for the value on its way to goal; it swings past a little and
    settles (how='back'), within dur.  wrap=360 turns the short way round.  Full animation only."""
    if MODE != "full":
        _SETTLE.pop(key, None)
        return goal
    tw = _SETTLE.get(key)
    if tw is None:
        if len(_SETTLE) > 200:
            _SETTLE.clear()
        tw = _SETTLE[key] = Tween(goal, dur, how)
        return goal
    if goal != tw.b:
        cur = tw.at()
        if wrap:
            cur = goal + ((cur - goal + wrap / 2) % wrap) - wrap / 2      # the short way round
        tw.a, tw.b, tw.t0 = cur, goal, now()
    v = tw.at()
    return v % wrap if wrap else v


from typing import TypedDict


class _UIAnimState(TypedDict):
    state: type | None
    t0: float
    ch: np.ndarray | None
    at: np.ndarray | None


_UI: _UIAnimState = {"state": None, "t0": -9.0, "ch": None, "at": None}


def interface(con, state, settings=None, panel_x=None) -> None:
    """The interface moving, with restraint (full animation only, every motion done within a quarter second):
    a screen that has just come up eases in from dark, and a number in the side panel that has just changed
    - rounds in the magazine, the time, a part's state - shows bright once."""
    if settings is not None:
        set_mode(settings)
    if MODE != "full":
        _UI["state"] = type(state)
        _UI["ch"] = None
        return
    t = now()
    if type(state) is not _UI["state"]:
        if _UI["state"] is not None:
            _UI["t0"] = t
        _UI["state"] = type(state)
        _UI["ch"] = None
    k = (t - _UI["t0"]) / 0.2
    if 0.0 <= k < 1.0:
        f = 0.35 + 0.65 * ease(k, "out")
        con.rgba["fg"][..., :3] = (con.rgba["fg"][..., :3] * f).astype(np.uint8)
        con.rgba["bg"][..., :3] = (con.rgba["bg"][..., :3] * f).astype(np.uint8)
        return
    if panel_x is None or not hasattr(state, "frame_interval") or getattr(state, "inv_screen", None) is not None \
            or getattr(state, "popups", None):
        _UI["ch"] = None
        return
    ch = con.ch[panel_x:, :]
    prev = _UI["ch"]
    if prev is None or prev.shape != ch.shape:
        _UI["ch"] = ch.copy()
        _UI["at"] = np.full(ch.shape, -9.0, np.float32)
        return
    digits = (ch >= 48) & (ch <= 57)
    changed = (ch != prev) & digits
    n = int(changed.sum())
    at_arr = _UI["at"]
    if at_arr is None:
        return
    if 0 < n <= 40 and int((ch != prev).sum()) <= 120:       # (more than that is a different page, not a value)
        at_arr[changed] = t
    _UI["ch"] = ch.copy()
    age = (t - at_arr) / 0.25
    hot = (age >= 0) & (age < 1.0) & digits
    if hot.any():
        fg = con.rgba["fg"][panel_x:, :, :3]
        lift = (1.0 - age[hot])[:, None]
        fg[hot] = np.clip(fg[hot] + (np.array([255, 244, 170], np.float32) - fg[hot]) * lift, 0, 255).astype(np.uint8)


_CURRENT = None


def frame_done():
    """Called when a frame has reached the screen (gfx.present)."""
    an = _CURRENT() if _CURRENT is not None else None
    if an is not None:
        an.done()


_BY_GAME = weakref.WeakKeyDictionary()
_LOOSE = {}


def of(game) -> Animator:
    """The animator kept beside this game (never on it: it isn't saved, and a loaded game starts still)."""
    try:
        an = _BY_GAME.get(game)
        if an is None:
            an = _BY_GAME[game] = Animator()
        return an
    except TypeError:
        an = _LOOSE.get(id(game))
        if an is None:
            _LOOSE.clear()
            an = _LOOSE[id(game)] = Animator()
        return an


def gust(t, wx, wy, wind, storm=0.0):
    """How hard the wind leans on a thing at (wx, wy) just now: -1..1, in waves that cross the field downwind."""
    vx, vy = wind
    sp = 1.0 + storm
    return math.sin(t * 1.9 * sp - (wx * (vx or 0.35) + wy * (vy or 0.2)) * 0.55) * \
        (0.6 + 0.4 * math.sin(t * 0.37 + wx * 0.13 - wy * 0.07))
