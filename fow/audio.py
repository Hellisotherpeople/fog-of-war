"""Positional sound: synthesised, or recorded where a sound pack has the recording.

Every sound is generated with numpy at startup; a recorded pack (soundpack.py,
assets/sounds) is laid over it and anything it lacks is still synthesised.  Game
events are queued by Game.emit_sound() into game.audio_events; each frame
Audio.update() turns them into voices with distance attenuation, stereo panning,
muffling for distant sounds / deafness / being inside a tank, and small time
offsets so a batch of turns plays out as a firefight rather than one bang.

Everything is summed by mixer.Mixer into one SDL stream from its own thread.
"""
from __future__ import annotations

import math
import random
import time

import numpy as np

SR = 44100


# ====================================================================== synthesis helpers

def _t(dur):
    return np.arange(int(SR * dur), dtype=np.float32) / SR


def _noise(n, rng):
    return rng.standard_normal(n).astype(np.float32)


def _filter(x, lo=None, hi=None, circular=False):
    """Band-limit with an FFT mask (smooth roll-off).

    An FFT filter is circular: the ringing before a sharp onset wraps round to the end of the clip, and
    every gunshot would tick once more as it finished.  So a one-shot is padded first and the wrap dropped;
    only a loop, whose end really does run into its start, is filtered round."""
    n = len(x)
    if n == 0:
        return x
    m = n if circular else n + min(int(SR * .1), max(256, n))
    X = np.fft.rfft(x, m)
    f = np.fft.rfftfreq(m, 1 / SR)
    mask = np.ones_like(f)
    if hi is not None:
        mask *= 1 / (1 + (f / hi) ** 4)
    if lo is not None:
        mask *= 1 / (1 + (lo / np.maximum(f, 1)) ** 4)
    return np.fft.irfft(X * mask, m)[:n].astype(np.float32)


def voice_weight(info) -> float:
    """How much a spoken line matters to the ear: your own voice and orders first, idle talk last."""
    if info.get("own"):
        return 3.0
    style = info.get("emotion") or info.get("style") or "talk"
    if info.get("voc"):
        return 1.3 if info["voc"] in ("scream", "shriek", "yell") else 0.7
    if info.get("style") == "radio":
        return 1.6
    return {"urgent": 2.0, "scream": 1.6, "panic": 1.5, "pain": 1.4, "shout": 1.5, "yell": 1.5, "hoarse": 1.4,
            "talk": 1.0, "calm": 1.0, "weary": 0.9, "mutter": 0.8, "whisper": 0.9}.get(style, 1.0)


def voice_duck(playing: int, screaming: int, scream: bool) -> float:
    """The gain of one more voice on top of those already sounding (0: not played).

    Voices used to stack at full level: three shouts together peaked near three times full scale, the
    limiter pulled the whole mix down to a third, and the battle pumped with every word.  Each voice on
    top of another comes in lower, so the voices together stay about where one was."""
    if scream and screaming >= 2:
        return 0.0
    g = 1.0 / (1.0 + 0.55 * playing)
    if scream and screaming:
        g *= 0.55
    return g


def voice_gain(amp: float) -> float:
    """What a voice is played at, from what physics says reaches you (speech.voice_level).

    Left to the inverse square a remark from the next man came out twenty decibels under a shout, down in
    the wind and the hedge birds: there was a bubble to read and nothing to hear.  The range is squeezed
    to six-tenths of itself in decibels, the top where it was: a shout beside you is no louder, talk a few
    paces off is plainly a voice, and far is still fainter than near."""
    return min(0.9, 1.6 * max(0.0, amp) ** 0.6)


def _env(n, attack=0.001, decay=0.1):
    t = np.arange(n, dtype=np.float32) / SR
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    return a * np.exp(-t / max(decay, 1e-4))


def _reverb(x, taps=((0.07, 0.35), (0.16, 0.22), (0.31, 0.14), (0.55, 0.08)), rng=None):
    extra = int(SR * (taps[-1][0] + 0.1))
    out = np.concatenate([x, np.zeros(extra, np.float32)])
    for delay, gain in taps:
        d = int(SR * delay)
        out[d:d + len(x)] += _filter(x, hi=2500) * gain
    return out


def _norm(x, peak=0.9):
    m = np.max(np.abs(x)) if len(x) else 0
    return (x / m * peak).astype(np.float32) if m > 0 else x


def _wrap_add(loop, x, at):
    """Lay a sound into a loop at `at`, the part that runs past the end carried round to the start."""
    n = len(loop)
    at %= n
    x = x[:n]
    k = min(len(x), n - at)
    loop[at:at + k] += x[:k]
    if k < len(x):
        loop[:len(x) - k] += x[k:]


def _shot(rng, crack=1.0, body_hi=2200, body_decay=0.06, boom_hz=90, boom=0.6, dur=0.5):
    n = int(SR * dur)
    x = np.zeros(n, np.float32)
    c = _filter(_noise(int(SR * 0.004), rng), lo=2500) * crack
    x[:len(c)] += c * _env(len(c), 0.0002, 0.002)
    b = _filter(_noise(n, rng), hi=body_hi) * _env(n, 0.0005, body_decay)
    x += b * 1.2
    t = _t(dur)
    x += np.sin(2 * np.pi * boom_hz * t * (1 - t * 0.5)) * _env(n, 0.001, body_decay * 2.2) * boom
    return x


# ====================================================================== the sound bank

class Bank:
    def __init__(self, seed=7):
        rng = np.random.default_rng(seed)
        self.rng = rng
        self.s: dict[str, list[np.ndarray]] = {}
        add = self._add
        for v in range(3):
            add("rifle", _reverb(_shot(rng, 1.0, 2400, 0.05, 95, 0.7)))
            add("pistol", _reverb(_shot(rng, 0.8, 3200, 0.03, 140, 0.35, 0.35)))
            add("shotgun", _reverb(_shot(rng, 0.9, 1800, 0.08, 80, 0.9)))
            add("atrifle", _reverb(_shot(rng, 1.0, 1500, 0.1, 60, 1.0, 0.8)))
            add("cannon", _reverb(self._explosion(rng, 0.9, crack=True)))
            add("expl_small", _reverb(self._explosion(rng, 0.6)))
            add("expl_med", _reverb(self._explosion(rng, 1.2)))
            add("expl_big", _reverb(self._explosion(rng, 2.2), taps=((0.12, 0.4), (0.3, 0.3), (0.6, 0.2), (1.0, 0.1))))
        add("mortar", self._mortar(rng))
        add("rocket", self._rocket(rng))
        add("whistle", self._shell_whistle(rng))
        add("siren", self._siren())
        add("ricochet", self._ricochet(rng))
        add("ricochet", self._ricochet(rng, 2600))
        add("whizz", self._whizz(rng))
        add("whizz", self._whizz(rng, 1.3))
        add("ping", self._ping())
        add("clang", self._clang(rng))
        add("click", self._click(rng))
        add("reload", self._reload(rng))
        add("thud", self._thud(rng))
        add("engine", self._engine(rng, 38))
        add("truck", self._engine(rng, 70, tracks=False))
        add("aircraft", self._aircraft(rng))
        add("flamer", self._flamer(rng))
        add("glass", self._glass(rng))
        add("whistle_officer", self._officer_whistle())
        add("radio", self._radio(rng))
        add("step", self._step(rng))
        add("splash", self._splash(rng))
        add("crash", _reverb(self._explosion(rng, 0.5) * 0.7))
        add("pop", self._pop(rng))
        add("hiss", self._hiss(rng))
        add("ui", self._ui_click())
        add("rustle", self._rustle(rng))
        add("thunder", _reverb(_filter(_noise(SR * 4, rng), hi=240) *
                               _env(SR * 4, attack=.18, decay=1.1)))
        add("sonar", self._sonar())
        add("depth_charge", self._depth_charge(rng))
        add("klaxon", self._klaxon())
        add("flak", _reverb(self._explosion(rng, 0.45, crack=True)))
        add("stuka", self._stuka(rng))
        add("torpedo", self._torpedo(rng))
        add("naval_gun", _reverb(self._explosion(rng, 1.7, crack=True), taps=((0.15, 0.45), (0.4, 0.3), (0.9, 0.18))))
        add("telephone", self._telephone())
        # far / muffled versions for anything loud
        for k in list(self.s):
            if k in ("rifle", "pistol", "shotgun", "atrifle", "cannon", "expl_small", "expl_med", "expl_big",
                     "mortar", "engine", "truck", "aircraft", "flamer", "rocket", "depth_charge", "flak", "stuka",
                     "naval_gun", "crash"):
                self.s[k + "_far"] = [_norm(_reverb(_filter(x, hi=650), taps=((0.2, 0.4), (0.45, 0.25), (0.8, 0.15))), 0.6)
                                      for x in self.s[k]]
        # loops
        self.loops = {"battle": self._battle_loop(rng), "wind": self._wind_loop(rng), "rain": self._rain_loop(rng),
                      "tinnitus": self._tinnitus(), "hedge": self._hedge_loop(rng), "field": self._field_loop(rng),
                      "town": self._town_loop(rng), "jungle": self._jungle_loop(rng), "sea": self._sea_loop(rng),
                      "night": self._night_loop(rng)}
        self._bursts: dict = {}

    def _add(self, k, x):
        self.s.setdefault(k, []).append(_norm(x))

    def get(self, k):
        v = self.s.get(k)
        if not v:
            return None
        return v[random.randrange(len(v))]

    def burst(self, kind, rps, n):
        """A burst of automatic fire at the weapon's real cyclic rate."""
        key = (kind, int(rps), int(n))
        b = self._bursts.get(key)
        if b is not None:
            return b
        base = self.s["rifle" if kind == "mg" else "pistol"]
        interval = 1.0 / max(1.0, rps)
        L = int(SR * (interval * n + 0.9))
        out = np.zeros(L, np.float32)
        for i in range(n):
            s = base[i % len(base)]
            start = int(SR * (i * interval + random.uniform(0, interval * 0.1)))
            seg = s[: min(len(s), L - start)] * (0.8 + 0.2 * random.random())
            out[start:start + len(seg)] += seg
        b = _norm(out, 0.95)
        self._bursts[key] = b
        self._bursts[key + ("far",)] = _norm(_filter(b, hi=650), 0.6)
        return b

    def burst_far(self, kind, rps, n):
        self.burst(kind, rps, n)
        return self._bursts[(kind, int(rps), int(n), "far")]

    # ---- individual sounds
    def _explosion(self, rng, size, crack=False):
        dur = 0.8 + size * 0.8
        n = int(SR * dur)
        brown = np.cumsum(_noise(n, rng))
        brown -= np.linspace(0, brown[-1], n)
        brown = _filter(brown / (np.max(np.abs(brown)) + 1e-6), hi=180 + 120 / size)
        x = brown * _env(n, 0.004, 0.25 * size + 0.1) * 1.6
        x += _filter(_noise(n, rng), hi=1400) * _env(n, 0.001, 0.08 + 0.05 * size) * 0.9
        # debris patter
        for _ in range(int(8 * size)):
            p = int(rng.uniform(0.15, dur * 0.8) * SR)
            k = int(SR * 0.01)
            if p + k < n:
                x[p:p + k] += _filter(_noise(k, rng), lo=800, hi=3000) * 0.08
        if crack:
            c = _filter(_noise(int(SR * 0.006), rng), lo=1800)
            x[:len(c)] += c * 1.5
        return x

    def _mortar(self, rng):
        n = int(SR * 0.4)
        t = _t(0.4)
        x = np.sin(2 * np.pi * 120 * t) * _env(n, 0.002, 0.08)
        x += _filter(_noise(n, rng), hi=600) * _env(n, 0.001, 0.05) * 0.8
        return _reverb(x)

    def _rocket(self, rng):
        n = int(SR * 0.9)
        t = _t(0.9)
        x = _filter(_noise(n, rng), lo=400, hi=3500) * np.minimum(1, t * 8) * np.exp(-t * 2.5)
        return x

    def _shell_whistle(self, rng):
        dur = 1.3
        t = _t(dur)
        f = 1700 - 1150 * (t / dur) ** 1.4
        ph = 2 * np.pi * np.cumsum(f) / SR
        x = np.sin(ph + 0.3 * np.sin(2 * np.pi * 7 * t)) * (0.25 + 0.75 * (t / dur) ** 2)
        x += _filter(_noise(len(t), rng), lo=500, hi=2000) * 0.15 * (t / dur)
        return x

    def _siren(self):
        dur = 3.0
        t = _t(dur)
        f = 420 + 520 * (t / dur) ** 0.8
        ph = 2 * np.pi * np.cumsum(f) / SR
        x = (np.sin(ph) + 0.4 * np.sin(2 * ph) + 0.2 * np.sin(3 * ph)) * np.minimum(1, t * 2)
        return x * np.minimum(1, (dur - t) * 2.5)         # (and winds down, rather than stopping dead)

    def _ricochet(self, rng, f0=3400):
        dur = 0.45
        t = _t(dur)
        f = f0 - (f0 * 0.6) * t / dur
        ph = 2 * np.pi * np.cumsum(f) / SR
        x = np.sin(ph) * np.exp(-t * 6)
        x[: int(SR * 0.003)] += _noise(int(SR * 0.003), rng) * 0.8
        return x

    def _whizz(self, rng, speed=1.0):
        n = int(SR * 0.12 / speed)
        x = _filter(_noise(n, rng), lo=2500) * _env(n, 0.005, 0.03)
        x[: int(SR * 0.002)] += 1.0
        return x

    def _ping(self):
        t = _t(0.7)
        return (np.sin(2 * np.pi * 3850 * t) + 0.6 * np.sin(2 * np.pi * 5230 * t) +
                0.3 * np.sin(2 * np.pi * 7100 * t)) * np.exp(-t * 7)

    def _clang(self, rng):
        t = _t(0.8)
        x = sum(np.sin(2 * np.pi * f * t) * a for f, a in ((310, 1), (820, 0.7), (1370, 0.5), (2230, 0.3)))
        x = x * np.exp(-t * 5)
        x[: int(SR * 0.01)] += _noise(int(SR * 0.01), rng) * 2
        return _reverb(x)

    def _click(self, rng):
        n = int(SR * 0.05)
        x = np.zeros(n, np.float32)
        k = int(SR * 0.004)
        x[:k] = _filter(_noise(k, rng), lo=2000) * np.linspace(1, 0, k)
        return x

    def _reload(self, rng):
        n = int(SR * 0.6)
        x = np.zeros(n, np.float32)
        for at in (0.0, 0.28, 0.4):
            p = int(SR * at)
            k = int(SR * 0.012)
            x[p:p + k] += _filter(_noise(k, rng), lo=1200, hi=6000) * np.linspace(1, 0, k)
        return x

    def _thud(self, rng):
        t = _t(0.3)
        return np.sin(2 * np.pi * 70 * t) * np.exp(-t * 18) + _filter(_noise(len(t), rng), hi=400) * np.exp(-t * 25) * 0.5

    def _engine(self, rng, hz, tracks=True):
        dur = 2.0
        t = _t(dur)
        x = np.zeros(len(t), np.float32)
        for k, a in ((1, 1.0), (2, 0.6), (3, 0.35), (5, 0.2)):
            x += np.sin(2 * np.pi * hz * k * t + 0.5 * np.sin(2 * np.pi * 3 * t)) * a
        x = x * (0.7 + 0.3 * np.sin(2 * np.pi * 6 * t)) * 0.4
        x += _filter(_noise(len(t), rng), hi=300) * 0.6
        if tracks:
            for i in range(int(dur * 9)):
                p = int(SR * (i / 9 + rng.uniform(0, 0.02)))
                k = int(SR * 0.015)
                if p + k < len(x):
                    x[p:p + k] += _filter(_noise(k, rng), lo=700, hi=4000) * 0.35
        fade = np.minimum(1, np.minimum(t * 4, (dur - t) * 4))
        return x * fade

    def _aircraft(self, rng):
        dur = 4.0
        t = _t(dur)
        f = 110 * (1.08 - 0.16 * t / dur)                       # doppler drop
        ph = 2 * np.pi * np.cumsum(f) / SR
        x = sum(np.sin(ph * k) / k for k in range(1, 8))
        env = np.exp(-((t - dur * 0.45) ** 2) / (2 * (dur * 0.22) ** 2))
        x = x * env + _filter(_noise(len(t), rng), hi=900) * env * 0.4
        return x

    def _flamer(self, rng):
        dur = 1.2
        t = _t(dur)
        x = _filter(_noise(len(t), rng), hi=1200) * np.minimum(1, t * 10) * np.minimum(1, (dur - t) * 5)
        for _ in range(30):
            p = int(rng.uniform(0, dur - 0.02) * SR)
            k = int(SR * 0.004)
            x[p:p + k] += _noise(k, rng) * 0.6
        return x

    def _glass(self, rng):
        """A pane going: one broad crack of noise, then a few bright splinters - not a run of bell notes."""
        dur = 0.5
        t = _t(dur)
        x = _filter(_noise(len(t), rng), lo=1800, hi=9000) * np.exp(-t * 28) * 0.8
        crack = _filter(_noise(len(t), rng), lo=300, hi=2500) * np.exp(-t * 70) * 0.5
        x += crack
        for _ in range(7):
            p = int(rng.uniform(0, dur * 0.55) * SR)
            seg = _t(0.045)
            f = rng.uniform(2400, 5200)
            seg = np.sin(2 * np.pi * f * seg) * np.exp(-seg * 110)
            x[p:p + len(seg)] += seg[: max(0, len(x) - p)] * rng.uniform(0.25, 0.6)
        return x

    def _officer_whistle(self):
        t = _t(0.7)
        f = 3000 + 180 * np.sign(np.sin(2 * np.pi * 22 * t))
        ph = 2 * np.pi * np.cumsum(f) / SR
        return np.sin(ph) * np.minimum(1, np.minimum(t * 30, (0.7 - t) * 10))

    def _radio(self, rng):
        t = _t(0.6)
        x = _filter(_noise(len(t), rng), lo=400, hi=2800) * 0.5 * (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 9 * t)))
        x[: int(SR * 0.08)] += np.sin(2 * np.pi * 1000 * t[: int(SR * 0.08)]) * 0.6
        return x

    def _step(self, rng):
        n = int(SR * 0.08)
        return _filter(_noise(n, rng), hi=500) * _env(n, 0.002, 0.02)

    def _splash(self, rng):
        n = int(SR * 0.5)
        x = _filter(_noise(n, rng), lo=300, hi=3000) * _env(n, 0.003, 0.12)
        return x

    def _pop(self, rng):
        n = int(SR * 0.2)
        return _filter(_noise(n, rng), hi=1500) * _env(n, 0.001, 0.03)

    def _hiss(self, rng):
        n = int(SR * 1.5)
        return _filter(_noise(n, rng), lo=2000) * _env(n, 0.05, 0.8) * 0.5

    def _ui_click(self):
        t = _t(0.04)
        return np.sin(2 * np.pi * 1800 * t) * np.exp(-t * 120)

    def _rustle(self, rng):
        n = int(SR * 0.25)
        return _filter(_noise(n, rng), lo=1500, hi=6000) * _env(n, 0.03, 0.08) * 0.5

    def _battle_loop(self, rng):
        dur = 8.0
        n = int(SR * dur)
        brown = np.cumsum(_noise(n, rng))
        brown -= np.linspace(0, brown[-1], n)
        x = _filter(brown / (np.max(np.abs(brown)) + 1e-6), hi=120, circular=True) * 0.5
        for _ in range(7):
            b = _filter(self._explosion(rng, rng.uniform(0.8, 2.0)), hi=250) * rng.uniform(0.2, 0.5)
            _wrap_add(x, b, int(rng.uniform(0, dur) * SR))
        for _ in range(5):
            b = _filter(self.s["rifle"][0], hi=500) * rng.uniform(0.05, 0.12)
            for k in range(rng.integers(3, 10)):
                _wrap_add(x, b, int((rng.uniform(0, dur) + k * 0.1) * SR))
        return _norm(x, 0.5)

    def _wind_loop(self, rng):
        dur = 6.0
        t = _t(dur)
        x = _filter(_noise(len(t), rng), lo=150, hi=900, circular=True) * (0.6 + 0.4 * np.sin(2 * np.pi * t / dur * 2))
        return _norm(x, 0.4)

    def _chirp(self, rng, x, hz, dur=0.05, gain=0.2, dry=0.0):
        """A note that falls away, part noise when it's dry: a bird's whistle, or a grasshopper's tick.

        A bare sine decays like a struck bell; grass and hedges want the edge off it."""
        n = int(SR * dur)
        t = _t(dur)
        x = x.copy()
        p = rng.integers(0, max(1, len(x) - n))
        tone = np.sin(2 * np.pi * hz * (1.0 - 0.18 * dry) * t)
        if dry:
            tone = (1.0 - dry) * tone + dry * _norm(_filter(_noise(n, rng), lo=hz * 0.7, hi=hz * 1.7))
        x[p:p + n] += tone * np.exp(-t * (30 + 50 * dry)) * gain
        return x

    def _hedge_loop(self, rng):
        dur = 7.0
        n = int(SR * dur)
        x = _filter(_noise(n, rng), lo=400, hi=2400, circular=True) * 0.06
        for _ in range(14):
            x = self._chirp(rng, x, rng.uniform(2200, 4400), gain=rng.uniform(0.02, 0.06), dry=0.35)
        return _norm(x, 0.3)

    def _field_loop(self, rng):
        dur = 6.0
        x = _filter(_noise(int(SR * dur), rng), lo=900, hi=3400, circular=True) * 0.035
        for _ in range(10):                       # grasshoppers: low, dry, and in double ticks
            f = rng.uniform(2200, 3300)
            x = self._chirp(rng, x, f, dur=0.035, gain=0.02, dry=0.85)
            x = self._chirp(rng, x, f * 0.94, dur=0.03, gain=0.016, dry=0.85)
        return _norm(x, 0.22)

    def _town_loop(self, rng):
        dur = 8.0
        n = int(SR * dur)
        x = _filter(_noise(n, rng), lo=80, hi=600, circular=True) * 0.05
        for _ in range(4):                        # a door, a cart, a tin sheet in the wind
            p = rng.integers(0, n - 2000)
            x[p:p + 2000] += _filter(_noise(2000, rng), lo=300, hi=1800) * \
                np.exp(-np.arange(2000) / 500) * 0.05
        return _norm(x, 0.25)

    def _jungle_loop(self, rng):
        dur = 7.0
        n = int(SR * dur)
        x = _filter(_noise(n, rng), lo=1200, hi=5000, circular=True) * 0.06
        for _ in range(20):
            x = self._chirp(rng, x, rng.uniform(3000, 6000), dur=rng.uniform(0.02, 0.08), gain=0.05)
        return _norm(x, 0.3)

    def _sea_loop(self, rng):
        dur = 9.0
        t = _t(dur)
        x = _filter(_noise(len(t), rng), lo=30, hi=900, circular=True) * (0.5 + 0.5 *
              np.sin(2 * np.pi * t / 4.5) ** 2)
        return _norm(x, 0.35)

    def _night_loop(self, rng):
        dur = 6.0
        x = _filter(_noise(int(SR * dur), rng), lo=3200, hi=5200, circular=True) * 0.04
        for _ in range(22):
            x = self._chirp(rng, x, rng.uniform(3800, 4600), dur=0.04, gain=0.045)
        return _norm(x, 0.25)

    def _rain_loop(self, rng):
        dur = 4.0
        n = int(SR * dur)
        x = _filter(_noise(n, rng), lo=1500, hi=9000, circular=True) * 0.3
        for _ in range(400):
            p = rng.integers(0, n - 200)
            x[p:p + 200] += _filter(_noise(200, rng), lo=2000) * np.exp(-np.arange(200) / 30) * 0.3
        return _norm(x, 0.35)

    def _sonar(self):
        """The ASDIC ping, and its ring dying away through the hull."""
        dur = 2.6
        t = _t(dur)
        x = np.sin(2 * np.pi * 1520 * t) * np.minimum(1, t / .004) * np.exp(-t * 2.2)
        x *= np.where(t < .32, 1.0, .55)
        return x + np.sin(2 * np.pi * 1520 * 1.003 * t) * np.exp(-t * 1.5) * .25 * (t > .05)

    def _depth_charge(self, rng):
        """Deep, felt more than heard: the sea itself thumps, then rumbles back."""
        dur = 3.2
        n = int(SR * dur)
        brown = np.cumsum(_noise(n, rng))
        brown -= np.linspace(0, brown[-1], n)
        x = _filter(brown / (np.max(np.abs(brown)) + 1e-6), hi=140) * _env(n, .01, .9) * 2
        t = _t(dur)
        x += np.sin(2 * np.pi * 38 * t * (1 - t * .1)) * _env(n, .005, .6) * .8
        x += _filter(_noise(n, rng), lo=200, hi=900) * _env(n, .002, .05) * .3
        return x

    def _klaxon(self):
        """The diving alarm: three harsh blasts."""
        dur = 2.4
        t = _t(dur)
        f = 330 + 90 * np.minimum(1, (t % .8) / .25)
        ph = 2 * np.pi * np.cumsum(f) / SR
        saw = (ph / (2 * np.pi)) % 1.0 * 2 - 1
        gate = ((t % .8) < .62).astype(np.float32)
        gate = np.convolve(gate, np.ones(220) / 220, mode="same")          # (each blast starts and stops cleanly)
        return _filter(np.tanh(saw * 3) * gate, hi=3500)

    def _stuka(self, rng):
        """The Jericho trumpet: the siren winding up as the dive steepens, the engine screaming under it."""
        dur = 4.5
        t = _t(dur)
        f = 260 + 900 * (t / dur) ** 1.6
        ph = 2 * np.pi * np.cumsum(f) / SR
        x = (np.sin(ph) + .45 * np.sin(2 * ph) + .2 * np.sin(3 * ph)) * np.minimum(1, t / .6)
        x += _filter(_noise(len(t), rng), lo=200, hi=2400) * .35 * (t / dur)
        return x * np.minimum(1, (dur - t) * 3)

    def _torpedo(self, rng):
        """A torpedo's screws, heard through the water: a thin high whine coming and going."""
        dur = 3.5
        t = _t(dur)
        env = np.exp(-((t - dur * .5) ** 2) / (2 * (dur * .22) ** 2))
        f = 2300 * (1.04 - .08 * t / dur)
        ph = 2 * np.pi * np.cumsum(f) / SR
        return (np.sin(ph) * .5 + _filter(_noise(len(t), rng), lo=1500, hi=5000) * .6) * env

    def _telephone(self):
        """A field telephone's magneto bell."""
        t = _t(1.1)
        bell = np.sin(2 * np.pi * 1180 * t) + .6 * np.sin(2 * np.pi * 1630 * t)
        return bell * (np.sin(2 * np.pi * 18 * t) > 0) * np.minimum(1, (1.1 - t) * 8)

    def _tinnitus(self):
        t = _t(2.0)
        return (np.sin(2 * np.pi * 4600 * t) * 0.5).astype(np.float32)


# ====================================================================== the player

GUN_SOUND = {"pistol": "pistol", "smg": "smg", "assault": "smg", "rifle": "rifle", "carbine": "rifle",
             "sniper": "rifle", "lmg": "mg", "hmg": "mg", "at_rifle": "atrifle", "shotgun": "shotgun"}
ROF = {"mg42": 20, "mg42_tripod": 20, "mg34": 14, "mg34_tripod": 14, "bar": 9, "bren": 8, "m1919": 8,
       "vickers": 8, "maxim1910": 10, "maxim_m32": 10, "dp28": 10, "type92": 7, "type96": 9, "type99_lmg": 13,
       "type11": 8, "breda30": 7, "breda37": 7, "fm2429": 8, "wz28": 9, "ckm_wz30": 9, "zb26": 9,
       "lahti_saloranta": 8, "solothurn31m": 11, "schwarzlose": 7, "type24_maxim": 10, "ppsh": 15,
       "ppd40": 14, "pps43": 11, "mp40": 9, "mp38": 9, "sten": 9, "thompson_m1a1": 12, "thompson_1928": 13,
       "m3_grease": 7, "owen": 11, "suomi": 14, "mab38": 10, "kiraly": 12, "orita": 10, "type100": 8,
       "mas38": 10, "stg44": 9, "fg42": 12, "c96": 14, "m2hb": 9, "besa": 10, "dt": 10, "dshk": 10,
       "breda38": 8, "type91": 8, "type97_tmg": 9, "reibel": 12, "ckm_wz30_t": 9, "schwarzlose_t": 7,
       "zb53_t": 9, "besa_hvy": 7}


class Audio:
    LOOPS = ("battle", "wind", "rain", "tinnitus", "hedge", "field", "town", "jungle", "sea", "night")

    def __init__(self, settings):
        import tcod.sdl.audio as A
        from .mixer import Mixer
        self.settings = settings
        self.enabled = bool(settings.get("sound", True))
        self.device = A.get_default_playback().open(format=np.float32, channels=2, frequency=SR)
        self.stream = self.device.new_stream(format=np.float32, channels=2, frequency=SR)
        self.mixer = Mixer(self.stream)
        self.synth_bank = Bank()
        self.bank = self._pack_bank(settings.get("sound_pack", "cinema"))
        self.recent = []            # timestamps of recent gunfire (intensity)
        self.last_engine = 0.0
        self.last_update = time.time()
        self.voice_bank = None
        self.voice_wait = []        # voice lines still being rendered: (give_up_at, event)
        self.voice_until = []       # when the voices now playing finish
        self._warmed = set()
        self._loop_levels: dict[str, float] = {}
        from .music import MusicDirector
        self.music = MusicDirector(self)
        self.apply_volume()

    # ---------------------------------------------------------------- control
    def apply_volume(self):
        v = float(self.settings.get("volume", 0.8)) if self.enabled else 0.0
        self.mixer.set_master(v)

    def set_enabled(self, on):
        self.enabled = on
        if not on:
            self.mixer.stop_all()
            self._loop_sent.clear()            # (stop_all silenced the loops: send their levels again on return)
        self.apply_volume()

    def busy(self):
        return bool(self.voice_wait)

    def _pack_bank(self, name):
        """The sounds to play: a recorded pack over the synthesised bank, or the synthesised bank alone."""
        if name and name != "synth":
            try:
                from .soundpack import PackBank, packs
                if name in packs():
                    return PackBank(name, self.synth_bank)
            except Exception:
                pass                   # (no soundfile, or a pack that won't read: synthesised it is)
        return self.synth_bank

    def set_pack(self, name):
        """Switch packs; the recordings load on a thread and take over when they're ready."""
        import threading
        gen = self.__dict__.get("_pack_gen", 0) + 1
        self._pack_gen = gen

        def load():
            bank = self._pack_bank(name)
            if self.__dict__.get("_pack_gen", 0) != gen:
                return
            self.bank = bank
            self._loop_levels = {}             # (the loops come from the new bank; a fresh dict, not one being read)
        threading.Thread(target=load, daemon=True).start()

    def music_update(self, ctx, nation=None):
        try:
            self.music.update(ctx, nation, self._intensity())
        except Exception:
            pass                       # (a track that won't decode is silence, not a crash)

    def voices_on(self):
        return self.enabled and bool(self.settings.get("voices", True))

    def _bank(self):
        if self.voice_bank is None:
            from .voice import VoiceBank
            self.voice_bank = VoiceBank(self.settings.get("voice_engine", "neural"))
        else:
            self.voice_bank.set_engine(self.settings.get("voice_engine", "neural"))
        return self.voice_bank

    def close(self):
        try:
            self.mixer.close()
            self.stream.close()
            self.device.close()
        except Exception:
            pass

    # ---------------------------------------------------------------- playback
    WEAPONS = {"gunfire", "cannon", "explosion", "mortar", "rocket", "shell", "whizz", "ricochet", "penetration",
               "flamer", "thud", "splash", "aircraft", "flak", "stuka", "depth_charge", "torpedo", "naval_gun",
               "bazooka"}

    def mix(self, cat):
        """A channel of the mixer (see the Options screen)."""
        from .settings import DEFAULTS
        key = f"vol_{cat}"
        try:
            return max(0.0, min(1.5, float(self.settings.get(key, DEFAULTS.get(key, 1.0)))))
        except (TypeError, ValueError):
            return 1.0

    def play(self, mono, gain_l, gain_r, delay=0.0, cat="effects"):
        if not self.enabled or mono is None:
            return
        m = self.mix(cat)
        if m <= 0.001:
            return
        self.mixer.play(mono, gain_l * m, gain_r * m, delay, cat)

    def ui(self, name="ui"):
        s = self.bank.get(name)
        if s is not None:
            self.play(s, 0.35, 0.35, cat="ui")

    # ---------------------------------------------------------------- game integration
    def update(self, game):
        if not self.enabled:
            if game is not None and getattr(game, "audio_events", None):
                game.audio_events = []
            return
        if game is None:
            self._loops(None, 0.0)
            return
        events = getattr(game, "audio_events", None)
        p = game.player
        if events and p is not None:
            game.audio_events = []
            voices = [e for e in events if e[0] == "voice"]
            others = [e for e in events if e[0] != "voice"]
            if others:
                self._events(game, p, others)
            if voices and not self.voices_on():
                voices = [e for e in voices if e[7].get("voc")]      # (no spoken lines: a cough is still a cough)
            if voices and self.enabled:
                self._voice_events(game, p, voices)
        if p is not None and self.voices_on():
            self._warm(game)
        if p is not None and self.enabled:
            self._retry_voices(game, p)
        self._loops(game, self._intensity())

    def _intensity(self):
        now = time.time()
        self.recent = [t for t in self.recent if now - t < 20]
        return min(1.0, len(self.recent) / 40.0)

    def _events(self, game, p, events):
        lx, ly = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
        deaf = p.body.deaf > 0 or not p.body.conscious
        inside = p.vehicle is not None
        vol_scale = 0.18 if deaf else (0.6 if inside else 1.0)
        turns = [e[6] for e in events]
        t0 = min(turns)
        span = max(turns) - t0
        spacing = min(0.14, 0.9 / (span + 1))
        cands = []
        for kind, weapon, x, y, loud, power, turn, extra in events:
            d = math.hypot(x - lx, y - ly)
            level = loud - 20 * math.log10(max(1.0, d))
            amp = 10 ** ((level - 70) / 20.0) * vol_scale
            if amp < 0.012:
                continue
            far = d > 28 or deaf or inside
            pan = max(-1.0, min(1.0, (x - lx) / max(6.0, d)))
            gl = math.cos((pan + 1) * math.pi / 4)
            gr = math.sin((pan + 1) * math.pi / 4)
            delay = (turn - t0) * spacing + random.uniform(0, 0.05) + min(0.3, d / 340.0 * 2)
            cands.append((amp, kind, weapon, power, far, gl, gr, delay, d, extra))
        cands.sort(key=lambda c: -c[0])
        engine_played = False
        for amp, kind, weapon, power, far, gl, gr, delay, d, extra in cands[:20]:
            amp = min(1.1, amp)
            snd = self._pick(kind, weapon, power, far, extra)
            if snd is None:
                continue
            if kind in ("engine",):
                if engine_played or time.time() - self.last_engine < 1.6:
                    continue
                engine_played = True
                self.last_engine = time.time()
            if kind in ("gunfire", "explosion", "cannon", "naval_gun", "depth_charge"):
                self.recent.append(time.time())
            cat = "voices" if kind == "death" else ("weapons" if kind in self.WEAPONS else "effects")
            self.play(snd, gl * amp, gr * amp, delay, cat=cat)

    # ---------------------------------------------------------------- voices
    def _warm(self, game):
        """Render the armies' stock lines in the background, before anyone needs them."""
        bank = self._bank()
        avail = bank.available() if callable(getattr(bank, "available", None)) else getattr(bank, "available", True)
        if not avail:
            return                               # (no speech engine: nothing to warm - and no babble to render)
        from .data import ranks as R
        from .data.nations import NATIONS
        from .data.phrases import all_lines
        nations = {game.player_nation} | {a.nation for a in game.actors[:200]}
        order = ("contact", "attack", "grenade", "medic", "pain", "reload", "mg", "tank", "sniper", "retreat",
                 "surrender")
        from . import translate
        for nat in sorted(nations, key=lambda n: n != game.player_nation):
            ours = translate.translating(nat, NATIONS[nat].get("side"))
            key = (id(game), nat, self.settings.get("voice_engine", "neural"), ours)
            if key in self._warmed:
                continue
            self._warmed.add(key)
            sh = NATIONS[nat]["shouts"]
            lines = [x for k in order for x in sh.get(k, [])]
            lines += [x.replace("{rank}", "") for x in R.ACK.get(nat, [])] + all_lines(nat)
            from .speechdir import warm_lines
            lines += [x for x in warm_lines(nat) if x not in lines]      # (the director's calls: heard first, in a fight)
            pain = set(sh.get("pain", []))
            if ours:              # (your side speaks English: warm the English, in their voices)
                pain = {translate.english(nat, x) or x for x in pain}
                lines = [translate.english(nat, x) or x for x in lines]
            for spk in bank.voice_set(nat):
                for ln in lines:
                    bank.request(spk, ln, "scream" if ln in pain else "shout", warm=True, english=ours)

    def _voice_events(self, game, p, events):
        from .speech import voice_level, event_position, unvoiced
        # Choose audible lines before limiting concurrency: far-away actors cannot crowd out nearby speech.
        # What matters is heard first: your own voice, an order, a shout close by - before idle talk far off.
        candidates = [(voice_level(p, *event_position(game, ev), ev[4], ev[7])[1], i, ev)
                      for i, ev in enumerate(events)]
        heard = sorted((c for c in candidates if c[0] >= .015),
                       key=lambda c: (-c[0] * voice_weight(c[2][7]), -c[1]))
        now = time.time()
        # (six new voices a frame - and your own, and an order, whatever the crowd)
        taken = heard[:6] + [c for c in heard[6:] if voice_weight(c[2][7]) >= 2.0]
        for _gain, _i, ev in taken:
            # (how long a line is worth waiting for - the synthesiser, or a gap in the shouting: the radio
            # longest, then what matters, and idle talk least)
            patience = 2.5 if ev[7].get("style") == "radio" else 2.0 if voice_weight(ev[7]) >= 1.2 else 1.2
            self.voice_wait.append((now + patience, ev))
        admitted = {id(c[2]) for c in taken}
        lost = [c[2] for c in candidates if id(c[2]) not in admitted]
        if len(self.voice_wait) > 18:
            # (too much waiting: the least important goes, not simply the oldest)
            ranked = sorted(self.voice_wait, key=lambda w: -voice_weight(w[1][7]))[:18]
            lost += [w[1] for w in self.voice_wait if w not in ranked]
            self.voice_wait = [w for w in self.voice_wait if w in ranked]
        for ev in lost:
            unvoiced(game, ev[7], ev[6])          # (its bubble says so: pale, and soon gone)
        self._retry_voices(game, p)

    def _retry_voices(self, game, p):
        if not self.voice_wait:
            return
        now = time.time()
        from .speech import voice_level, playing, event_position, unvoiced
        bank = self._bank()
        keep = []
        lx, ly = (p.vehicle.x, p.vehicle.y) if p.vehicle is not None else (p.x, p.y)
        deaf = p.body.deaf > 0 or not p.body.conscious
        self.voice_until = [t for t in self.voice_until if t > now]
        self.scream_until = [t for t in self.__dict__.get("scream_until", ()) if t > now]
        for give_up, ev in sorted(self.voice_wait, key=lambda w: -voice_weight(w[1][7])):
            kind, weapon, x, y, loud, power, turn, info = ev
            x, y = event_position(game, ev)
            own = info.get("own")
            style = info.get("style", "shout")
            d, amp = voice_level(p, x, y, loud, info)
            if amp < 0.015:
                unvoiced(game, info, turn)
                continue                  # too far to hear a word
            spk = bank.speaker(info["nation"], info["sid"], info.get("female", False), info.get("role", ""))
            voc = info.get("voc")
            if voc:
                clip = bank.vocal(spk, voc, info.get("voc_n", 0))        # (a cough, a scream: no words to render)
            else:
                clip = bank.request(spk, info["text"], style, emotion=info.get("emotion"),
                                    english=info.get("english", False), idle=voice_weight(info) < 1.2)
            scream = voc in ("scream", "shriek", "yell") or info.get("emotion") in ("scream", "pain") or \
                style == "scream"
            order = voice_weight(info) >= 2.0         # (an order is heard over the others, as your own voice is)
            duck = voice_duck(len(self.voice_until), len(self.scream_until), scream)
            # everyone shouting at once: you catch the nearest three (and an order on top of them, to a point);
            # one scream at a time is striking, and the third on top of it is noise
            crowded = not own and (len(self.voice_until) >= (5 if order else 3) or duck <= 0)
            if clip is None or crowded:
                if now < give_up:
                    keep.append((give_up, ev))    # (the synthesiser may finish, a voice may stop: it waits its turn)
                else:
                    unvoiced(game, info, turn)    # (stale by now: not played late, and the bubble shows it)
                continue
            if d > 22 or deaf or (p.vehicle is not None and not own and style != "radio"):
                clip = _filter(clip, hi=1100 if not deaf else 500)
            if own or style == "radio":
                gl = gr = 0.707
            else:
                pan = max(-1.0, min(1.0, (x - lx) / max(6.0, d)))
                gl = math.cos((pan + 1) * math.pi / 4)
                gr = math.sin((pan + 1) * math.pi / 4)
            # (your own voice and the set are at fixed levels already; the rest are brought up out of the hedge)
            amp = (min(0.9, amp * 1.6) if own or style == "radio" else voice_gain(amp)) * \
                (max(duck, 0.6) if own else max(duck, 0.5) if order else duck)
            self.play(clip, gl * amp, gr * amp, min(0.25, d / 340.0 * 2), cat="voices")
            playing(game, info, turn, len(clip) / SR + min(0.25, d / 340.0 * 2), ev)
            self.voice_until.append(now + len(clip) / SR)
            if scream:
                self.scream_until.append(now + len(clip) / SR)
        self.voice_wait = keep

    def _pick(self, kind, weapon, power, far, extra):
        b = self.bank
        suffix = "_far" if far else ""
        if kind == "gunfire":
            from .data.items import ITEMS
            t = ITEMS.get(weapon) if weapon else None
            gun = getattr(b, "gun", None)
            if gun is not None:
                # a recorded pack: the weapon's own recording (or its family's), burst at its own rate
                n = int(extra or (t.burst if t is not None else 1)) if t is not None and \
                    GUN_SOUND.get(t.cat) in ("mg", "smg") else 1
                snd = gun(weapon, t, far, n)
                if snd is not None:
                    return snd
            cat = GUN_SOUND.get(t.cat, "rifle") if t is not None else "rifle"
            if cat in ("mg", "smg"):
                n = int(extra or (t.burst if t is not None else 5))
                if n > 1:
                    rps = ROF.get(weapon, 10 if cat == "mg" else 10)
                    return b.burst_far(cat, rps, n) if far else b.burst(cat, rps, n)
                cat = "rifle" if cat == "mg" else "pistol"
            snd = b.get(cat + suffix)
            return snd if snd is not None else b.get(cat)
        if kind in ("explosion", "crash"):
            if kind == "crash":
                snd = b.get("crash" + suffix)
                return snd if snd is not None else b.get("expl_small" + suffix)
            if extra == "flak":
                return b.get("flak" + suffix)
            if power >= 400:
                return b.get("expl_big" + suffix)
            if power >= 130:
                return b.get("expl_med" + suffix)
            return b.get("expl_small" + suffix)
        if kind == "death":
            # Theatrical death scream (e.g. Wilhelm scream) only when the active sound pack supplies it
            rec = getattr(b, "rec", None)
            if not rec or not (rec.get("death_scream") or rec.get("wilhelm")):
                return None
            now_s = time.time()
            if now_s - self.__dict__.get("_last_death_scream", 0.0) < 7.0:
                return None
            chance = 0.60 if extra in ("blast", "fall", "fire") else 0.24
            if random.random() > chance:
                return None
            self._last_death_scream = now_s
            return b.get("death_scream" + suffix)
        if kind == "cannon":
            return b.get("cannon" + suffix)
        simple = {"mortar": "mortar" + suffix, "rocket": "rocket" + suffix, "flamer": "flamer" + suffix,
                  "rifle": "rifle" + suffix, "pop": "pop", "digging": "thud", "melee": "thud", "music": "rustle",
                  "ping": "ping", "click": "click", "reload": "reload", "glass": "glass",
                  "ricochet": "ricochet", "penetration": "clang", "whistle": "whistle_officer",
                  "footsteps": "step", "engine": ("engine" if extra != "wheels" else "truck") + suffix,
                  "flare": "pop", "smoke": "hiss", "whizz": "whizz", "shell": "whistle", "siren": "siren",
                  "aircraft": "aircraft" + suffix, "thud": "thud", "splash": "splash", "radio": "radio",
                  "ramp": "clang", "wire": "click", "door": "click", "thunder": "thunder",
                  "sonar": "sonar", "depth_charge": "depth_charge" + suffix, "klaxon": "klaxon",
                  "flak": "flak" + suffix, "stuka": "stuka" + suffix, "torpedo": "torpedo",
                  "naval_gun": "naval_gun" + suffix, "telephone": "telephone", "bazooka": "rocket" + suffix}
        name = simple.get(kind)
        return b.get(name) if name else None

    def _loops(self, game, intensity):
        amb = self.settings.get("ambience", True) and game is not None
        want = {k: 0.0 for k in self.LOOPS}
        if amb:
            # the distant war: a murmur when it's quiet, a roar when it isn't - and louder with a battle next door
            near = 0.0
            st = getattr(game, "strategic", None)
            if st is not None and getattr(st, "attacks", None) and getattr(game, "sector", None) is not None:
                try:
                    near = 0.15 * len(st.attacks_near(game.sector))
                except Exception:
                    near = 0.0
            want["battle"] = 0.05 + 0.3 * intensity + min(0.2, near)
            from .weather import precipitation, state, exposure
            outside = exposure(game, game.player) if game.player is not None else 1
            want["rain"] = precipitation(game) * (.55 if game.weather in ("rain", "storm") else .08) * \
                max(.3, outside)
            want["wind"] = (.025 + state(game)["wind"] * .018) * outside
            amb_mix = self.mix("ambience")
            for k in ("battle", "wind", "rain"):
                want[k] *= amb_mix
            p = game.player
            # the ground you're on has its own quiet: a hedge alive with birds, a street, surf, the canopy
            bed = None
            if p is not None and getattr(game, "domain", "land") != "land":
                bed = "sea"
            elif p is not None and game.map is not None:
                m = game.map
                if m.biome in ("jungle", "volcanic") or m.climate == "tropical":
                    bed = "jungle"
                elif m.building_at(p.x, p.y) is not None or m.biome in ("town", "city", "city_ruins", "village",
                                                                        "factory"):
                    bed = "town"
                else:
                    k = m.tile(p.x, p.y).key
                    bed = "hedge" if k in ("hedge", "hedgerow", "bush", "tall_grass", "wheat", "corn",
                                           "sunflower", "orchard", "vineyard", "sugarcane", "forest") else "field"
                if game.is_night() and not getattr(p, "vehicle", None):
                    want["night"] = 0.12 * self.mix("ambience")
                    want["battle"] *= 0.75
            if bed:
                quiet = 0.16 * (1.0 - 0.55 * intensity)          # ducked under gunfire
                want[bed] = quiet * self.mix("ambience")
            if p is not None and p.body.deaf > 0:
                want["tinnitus"] = min(0.5, p.body.deaf / 60.0) * self.mix("effects")
                want["battle"] *= 0.3
                want["wind"] *= 0.3
                want["rain"] *= 0.3
                for k in ("hedge", "field", "town", "jungle", "sea", "night"):
                    want[k] *= 0.3
        # the mixer glides each loop to its new level (the weather, a blast that leaves your ears ringing)
        for k in self.LOOPS:
            g = want[k] if want[k] > 0.001 else 0.0
            if self._loop_sent.get(k) != round(g, 4):
                self._loop_sent[k] = round(g, 4)
                loop = self.bank.loops.get(k)
                if loop is not None:
                    self.mixer.loop(k, loop, g, 1.0)

    @property
    def _loop_sent(self):
        return self.__dict__.setdefault("_loop_levels", {})
