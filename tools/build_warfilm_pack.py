#!/usr/bin/env python3
"""Generate the 'warfilm' WWII cinema sound pack (assets/sounds/warfilm/).

Inspired by classic WWII cinema acoustics — Stalingrad (1993), Das Boot (1981),
Band of Brothers, Saving Private Ryan, Fury, Dunkirk, and the iconic Wilhelm
scream — synthesized from scratch via physical/formant/modal DSP and encoded as
Ogg Vorbis so the pack works out of the box with zero copyrighted samples.

Players can also drop personal .ogg or .wav overrides into
~/.fogofwar/sounds/warfilm/ and PackBank will load them automatically.
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
import soundfile as sf

SR = 44100
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "assets", "sounds", "warfilm")


# ---------------------------------------------------------------- DSP primitives
def _fft_filter(x: np.ndarray, lo: float = 0.0, hi: float = 0.0, order: int = 4) -> np.ndarray:
    n = len(x)
    nfft = 1 << int(np.ceil(np.log2(max(256, n + 2048))))
    X = np.fft.rfft(x.astype(np.float64), nfft)
    f = np.fft.rfftfreq(nfft, 1.0 / SR)
    resp = np.ones_like(f)
    if lo > 0:
        resp *= 1.0 / (1.0 + (lo / np.maximum(f, 1.0)) ** order)
    if hi > 0:
        resp *= 1.0 / (1.0 + (f / hi) ** order)
    X *= resp
    return np.fft.irfft(X, nfft)[:n].astype(np.float32)


def _band(x: np.ndarray, center: float, q: float = 4.0) -> np.ndarray:
    n = len(x)
    nfft = 1 << int(np.ceil(np.log2(max(256, n + 1024))))
    X = np.fft.rfft(x.astype(np.float64), nfft)
    f = np.fft.rfftfreq(nfft, 1.0 / SR)
    bw = max(20.0, center / max(0.5, q))
    resp = 1.0 / (1.0 + ((f - center) / (bw * 0.5)) ** 2)
    return np.fft.irfft(X * resp, nfft)[:n].astype(np.float32)


def _sat(x: np.ndarray, drive: float = 1.6) -> np.ndarray:
    return (np.tanh(x * drive) / np.tanh(drive)).astype(np.float32)


def _norm(x: np.ndarray, peak: float = 0.90) -> np.ndarray:
    m = float(np.max(np.abs(x))) if len(x) else 0.0
    if m < 1e-7:
        return x.astype(np.float32)
    return (x * (peak / m)).astype(np.float32)


def _fade(x: np.ndarray, fin: float = 0.002, fout: float = 0.035) -> np.ndarray:
    x = x.astype(np.float32, copy=True)
    a = min(len(x) // 4, int(SR * fin))
    b = min(len(x) // 3, int(SR * fout))
    if a > 0:
        x[:a] *= np.linspace(0.0, 1.0, a, dtype=np.float32)
    if b > 0:
        x[-b:] *= np.linspace(1.0, 0.0, b, dtype=np.float32) ** 1.6
    return x


def _reverb(x: np.ndarray, taps: list[tuple[float, float]], hi: float = 2800.0) -> np.ndarray:
    extra = int(SR * (max((t for t, _ in taps), default=0.2) + 0.15))
    out = np.zeros(len(x) + extra, dtype=np.float32)
    out[:len(x)] = x
    wet = _fft_filter(x, lo=110.0, hi=hi, order=2)
    for dt, g in taps:
        off = int(SR * dt)
        out[off:off + len(wet)] += wet * g
    return out


def _cinema_tail(x: np.ndarray, decay: float = 0.45, room: str = "outdoor") -> np.ndarray:
    if room == "ruins":
        # Stalingrad concrete ruins slapback + frozen canyon roll
        taps = [(0.042, 0.34), (0.095, 0.28), (0.175, 0.24), (0.31, 0.19),
                (0.52, 0.14), (0.78, 0.09), (1.12, 0.05)]
        return _reverb(x, [(t, g * decay) for t, g in taps], hi=2400.0)
    if room == "hull":
        # Das Boot steel U-boat compartment metallic echo
        taps = [(0.014, 0.48), (0.031, 0.38), (0.058, 0.28), (0.097, 0.21),
                (0.155, 0.15), (0.24, 0.10), (0.37, 0.06)]
        return _reverb(x, [(t, g * decay) for t, g in taps], hi=3600.0)
    # Classic wide outdoor war-film valley echo
    taps = [(0.06, 0.28), (0.14, 0.22), (0.27, 0.17), (0.45, 0.12), (0.72, 0.08), (1.05, 0.04)]
    return _reverb(x, [(t, g * decay) for t, g in taps], hi=2100.0)


def _loop_xfade(x: np.ndarray, xfade: float = 1.6) -> np.ndarray:
    n = int(SR * xfade)
    if len(x) < 3 * n:
        return x
    head, body, tail = x[:n], x[n:-n], x[-n:]
    t = np.linspace(0.0, np.pi / 2.0, n, dtype=np.float32)
    mixed = tail * np.cos(t) + head * np.sin(t)
    return np.concatenate([mixed, body]).astype(np.float32)


def _write_ogg(name: str, x: np.ndarray, quality: float = 0.65) -> str:
    path = os.path.join(OUT_DIR, name)
    x = np.clip(x.astype(np.float32), -0.99, 0.99)
    with sf.SoundFile(path, "w", SR, 1, format="OGG", subtype="VORBIS", compression_level=1.0 - quality) as f:
        f.write(x)
    return name


# ---------------------------------------------------------------- Wilhelm-style scream
def make_wilhelm(rng: np.random.Generator, variant: int = 0) -> np.ndarray:
    """Formant-synthesized classic cinema death scream (Wilhelm contour + 1950s optical bandpass)."""
    dur = [1.08, 1.16, 0.96][variant % 3]
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float64)
    u = t / dur

    if variant == 0:
        # Classic "AAaa-EEE-aaah!" swooping contour
        knots = [0.0, 0.07, 0.18, 0.30, 0.44, 0.62, 0.80, 1.0]
        f0_k = [420, 560, 740, 980, 860, 620, 480, 390]
        f1_k = [760, 860, 940, 1020, 900, 780, 680, 580]
        f2_k = [1420, 1750, 2150, 2380, 2050, 1550, 1320, 1180]
        env_k = [0.0, 0.78, 0.96, 1.0, 0.88, 0.72, 0.38, 0.0]
    elif variant == 1:
        # Higher dramatic movie-fall shriek
        knots = [0.0, 0.06, 0.16, 0.28, 0.45, 0.68, 0.85, 1.0]
        f0_k = [490, 660, 890, 1120, 940, 670, 510, 410]
        f1_k = [820, 920, 1040, 1100, 950, 800, 690, 600]
        f2_k = [1550, 1950, 2350, 2550, 2180, 1620, 1380, 1200]
        env_k = [0.0, 0.85, 0.98, 1.0, 0.82, 0.64, 0.32, 0.0]
    else:
        # Gritty Eastern Front battlefield cry
        knots = [0.0, 0.05, 0.15, 0.32, 0.52, 0.76, 1.0]
        f0_k = [340, 520, 710, 640, 510, 380, 310]
        f1_k = [700, 820, 900, 840, 740, 640, 550]
        f2_k = [1320, 1650, 1950, 1720, 1450, 1220, 1100]
        env_k = [0.0, 0.92, 1.0, 0.86, 0.68, 0.35, 0.0]

    f0 = np.interp(u, knots, f0_k)
    # Expressive vocal vibrato + slight frantic pitch jitter
    vib = 1.0 + 0.028 * np.sin(2 * np.pi * 6.8 * t) + 0.012 * np.sin(2 * np.pi * 19.3 * t)
    f0 = f0 * vib
    phase = 2.0 * np.pi * np.cumsum(f0) / SR

    # Glottal pulse wave (rich harmonics + strained sub-harmonic roughness + breath aspiration)
    glottal = np.zeros(n, dtype=np.float64)
    for k in range(1, 14):
        glottal += np.sin(k * phase) / (k ** 0.85)
    glottal += 0.22 * np.sin(0.5 * phase)                           # vocal fry / strain
    breath = _fft_filter(rng.standard_normal(n), lo=1200, hi=4200, order=2)
    src = glottal + breath * 0.42

    # Time-varying 3-formant vocal tract resonance via short overlapping frames
    f1 = np.interp(u, knots, f1_k)
    f2 = np.interp(u, knots, f2_k)
    env = np.interp(u, knots, env_k)
    out = np.zeros(n, dtype=np.float64)
    hop = 512
    win = np.hanning(hop * 2)
    for i in range(0, n - hop * 2, hop):
        mid = i + hop
        seg = src[i:i + hop * 2] * win
        F = np.fft.rfft(seg)
        freqs = np.fft.rfftfreq(hop * 2, 1.0 / SR)
        fc1, fc2, fc3 = f1[mid], f2[mid], 2850.0
        # Three vocal formants (sharp resonant peaks)
        H = (1.3 / (1.0 + ((freqs - fc1) / 110.0) ** 2)
             + 1.05 / (1.0 + ((freqs - fc2) / 170.0) ** 2)
             + 0.55 / (1.0 + ((freqs - fc3) / 260.0) ** 2))
        out[i:i + hop * 2] += np.fft.irfft(F * H, hop * 2)

    out *= env
    # 1950s optical cinema soundtrack character: tight bandpass + warm saturation + outdoor slap
    y = _fft_filter(out.astype(np.float32), lo=310.0, hi=4300.0, order=4)
    y = _sat(y, 1.9)
    y = _cinema_tail(y, decay=0.32, room="outdoor")
    return _fade(_norm(y, 0.88), fin=0.004, fout=0.06)


# ---------------------------------------------------------------- Das Boot naval / U-boat
def make_sonar(rng: np.random.Generator, variant: int = 0) -> np.ndarray:
    """Das Boot ASDIC sonar ping: piercing pure crystal tone echoing through deep steel hull."""
    dur = 2.3
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float64)
    freq = 1415.0 if variant == 0 else 1375.0
    # Crisp 0.14s ping burst + long metallic ocean ringout + dual echoes
    ping = np.sin(2 * np.pi * freq * t) + 0.14 * np.sin(2 * np.pi * (freq * 2.003) * t)
    env = np.exp(-t * 3.8) * (1.0 - np.exp(-t * 280.0))
    # Subtle underwater Doppler shimmer & secondary hull reflection
    shimmer = 1.0 + 0.08 * np.sin(2 * np.pi * 6.5 * t)
    y = (ping * env * shimmer).astype(np.float32)
    y = _reverb(y, [(0.022, 0.35), (0.065, 0.25), (0.38, 0.32), (0.79, 0.18), (1.22, 0.09)], hi=3200.0)
    # Faint deep-water hydrophone bed
    water = _fft_filter(rng.standard_normal(len(y)), lo=120, hi=900, order=2) * 0.035 * np.exp(-np.linspace(0, 2.2, len(y)))
    return _fade(_norm(y + water, 0.86), fin=0.002, fout=0.12)


def make_dive_klaxon(rng: np.random.Generator, variant: int = 0) -> np.ndarray:
    """Das Boot 'ALAAARM!' twin-reed U-boat dive klaxon echoing inside a steel pressure hull."""
    dur = 1.75
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float64)
    base = 338.0 if variant == 0 else 318.0
    f2 = base * 1.258
    # Three urgent klaxon blasts
    env = np.zeros(n, dtype=np.float64)
    for s0, s1 in ((0.02, 0.44), (0.56, 0.98), (1.10, 1.56)):
        a, b = int(s0 * SR), int(s1 * SR)
        env[a:b] = 1.0
        r = min(600, (b - a) // 4)
        env[a:a + r] = np.linspace(0, 1, r)
        env[b - r:b] = np.linspace(1, 0, r)
    # Harsh nasal brass reed harmonics
    horn = np.zeros(n, dtype=np.float64)
    for k in range(1, 9):
        amp = (1.0 / k) * (1.25 if k % 2 == 1 else 0.7)
        horn += amp * (np.sin(2 * np.pi * base * k * t) + 0.85 * np.sin(2 * np.pi * f2 * k * t))
    y = _sat(_fft_filter((horn * env).astype(np.float32), lo=240, hi=3200, order=3), 2.1)
    y = _cinema_tail(y, decay=0.65, room="hull")
    return _fade(_norm(y, 0.88), fin=0.003, fout=0.09)


def make_depth_charge(rng: np.random.Generator, variant: int = 0) -> np.ndarray:
    """Das Boot close depth-charge detonation: metallic water-shock crack + sub-bass + hull groans."""
    dur = 2.6
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float64)
    # 1. Sharp metallic hull shockwave slap (high-speed water conduction)
    crack = _fft_filter(rng.standard_normal(n), lo=600, hi=5500, order=2) * np.exp(-t * 38.0)
    # 2. Crushing sub-bass underwater pressure boom arriving 30ms later
    t_sub = np.maximum(0.0, t - 0.028)
    boom_freq = (72.0 if variant == 0 else 62.0) * np.exp(-t_sub * 1.9) + 26.0
    sub = np.sin(2 * np.pi * np.cumsum(boom_freq) / SR) * np.exp(-t_sub * 2.1) * (t >= 0.028)
    rumble = _fft_filter(rng.standard_normal(n), lo=28, hi=190, order=3) * np.exp(-t_sub * 1.7) * (t >= 0.028)
    # 3. Groaning steel hull plates & popping rivet ping
    groan_f = 115.0 + 25.0 * np.sin(2 * np.pi * 1.4 * t)
    groan = _band(np.sin(2 * np.pi * groan_f * t) + 0.6 * np.sin(2 * np.pi * groan_f * 2.31 * t), 240, 3.0)
    groan *= np.clip((t - 0.35) * 2.2, 0, 1) * np.exp(-np.maximum(0, t - 0.45) * 1.4) * 0.32
    # Rivet pings
    pings = np.zeros(n, dtype=np.float32)
    for dt_p, fp in ((0.42, 2180.0), (0.78, 1790.0), (1.15, 2540.0)):
        idx = int(dt_p * SR)
        m = min(n - idx, int(0.18 * SR))
        tp = np.linspace(0, m / SR, m)
        pings[idx:idx + m] += (np.sin(2 * np.pi * fp * tp) * np.exp(-tp * 26.0) * 0.22).astype(np.float32)

    y = _sat(crack * 0.85 + sub * 1.15 + rumble * 1.1 + groan + pings, 1.55)
    y = _cinema_tail(y, decay=0.55, room="hull")
    return _fade(_norm(y, 0.94), fin=0.001, fout=0.14)


def make_torpedo(rng: np.random.Generator) -> np.ndarray:
    """Compressed-air torpedo tube launch + churning twin-propeller underwater run."""
    dur = 1.65
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float64)
    # Pneumatic tube thump + air burst
    thump = np.sin(2 * np.pi * (95 * np.exp(-t * 14) + 38) * t) * np.exp(-t * 10.0)
    hiss = _fft_filter(rng.standard_normal(n), lo=550, hi=4200, order=2) * np.exp(-t * 6.5) * 0.65
    # Rhythmic spinning screw cavitation
    mod = 0.55 + 0.45 * np.sin(2 * np.pi * 24.0 * t)
    prop = _fft_filter(rng.standard_normal(n), lo=180, hi=1400, order=2) * mod * np.clip(t * 4, 0, 1) * np.exp(-t * 1.4) * 0.55
    whine = np.sin(2 * np.pi * (280 + 90 * np.exp(-t * 2)) * t) * np.clip(t * 3, 0, 1) * np.exp(-t * 1.6) * 0.18
    return _fade(_norm(thump + hiss + prop + whine, 0.88), fin=0.002, fout=0.10)


# ---------------------------------------------------------------- Weapons & Cinema Guns
def _single_shot(rng: np.random.Generator, body_hz: float, crack_hz: float, sub_hz: float,
                 decay: float, punch: float = 1.0, room: str = "outdoor", mech_delay: float = 0.0) -> np.ndarray:
    dur = 0.48
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float64)
    # Supersonic muzzle crack (instant 8ms impulse)
    crack = _fft_filter(rng.standard_normal(n), lo=crack_hz * 0.55, hi=min(14000.0, crack_hz * 2.8), order=2) * np.exp(-t * 62.0)
    # Mid-range barrel bark
    bark = _fft_filter(rng.standard_normal(n), lo=body_hz * 0.45, hi=body_hz * 2.4, order=2) * np.exp(-t * decay)
    # Sub-bass chest punch
    sub = np.sin(2 * np.pi * (sub_hz * np.exp(-t * 24) + sub_hz * 0.45) * t) * np.exp(-t * (decay * 0.65))
    y = crack * 1.05 + bark * 0.95 + sub * (0.72 * punch)
    if mech_delay > 0:
        idx = int(mech_delay * SR)
        m = min(n - idx, int(0.045 * SR))
        if m > 0:
            tm = np.linspace(0, m / SR, m)
            clack = _fft_filter(rng.standard_normal(m), lo=1800, hi=6800, order=2) * np.exp(-tm * 85.0)
            y[idx:idx + m] += clack * 0.35
    y = _sat(y.astype(np.float32), 1.85)
    y = _cinema_tail(y, decay=0.45, room=room)
    return _fade(_norm(y, 0.92), fin=0.001, fout=0.045)


def make_auto_burst(rng: np.random.Generator, rpm: float, n_shots: int,
                    body_hz: float, crack_hz: float, sub_hz: float, decay: float,
                    punch: float = 0.95, room: str = "outdoor") -> tuple[np.ndarray, list[int]]:
    """Build a crisp automatic weapon burst with exact shot onsets for PackBank._build."""
    gap = 60.0 / rpm
    onsets = []
    # Short dry per-round transient, then cinema reverb on the whole burst so tails glue naturally
    shot_len = int(SR * min(0.28, max(0.08, gap * 2.2)))
    total = int(SR * (n_shots * gap + 0.55))
    buf = np.zeros(total, dtype=np.float32)
    t_s = np.linspace(0.0, shot_len / SR, shot_len, dtype=np.float64)
    for k in range(n_shots):
        jitter = rng.uniform(-0.0018, 0.0018) if k > 0 else 0.0
        at = max(0, int(SR * (0.008 + k * gap + jitter)))
        onsets.append(at)
        var = rng.uniform(0.92, 1.08)
        crack = _fft_filter(rng.standard_normal(shot_len), lo=crack_hz * 0.55, hi=min(14000, crack_hz * 2.8), order=2) * np.exp(-t_s * 68.0)
        bark = _fft_filter(rng.standard_normal(shot_len), lo=body_hz * 0.45, hi=body_hz * 2.3, order=2) * np.exp(-t_s * decay)
        sub = np.sin(2 * np.pi * (sub_hz * var * np.exp(-t_s * 26) + sub_hz * 0.42) * t_s) * np.exp(-t_s * (decay * 0.7))
        # Metallic bolt clatter right behind the blast (classic MG42 / MP40 cinema detail)
        bolt = _band(rng.standard_normal(shot_len), 3100 * var, 5.0) * np.exp(-np.maximum(0, t_s - 0.012) * 110.0) * (t_s >= 0.012)
        s = _sat((crack * 1.05 + bark * 0.9 + sub * (0.68 * punch) + bolt * 0.32).astype(np.float32), 1.8)
        end = min(total, at + shot_len)
        buf[at:end] += s[:end - at]
    out = _cinema_tail(buf, decay=0.46, room=room)
    return _fade(_norm(out, 0.92), fin=0.001, fout=0.06), onsets


def make_garand_ping(rng: np.random.Generator) -> np.ndarray:
    """Band of Brothers / Saving Private Ryan iconic M1 Garand en-bloc clip PING!"""
    dur = 0.78
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float64)
    # Sharp steel ejection click + iconic resonant high-Q metallic chime modes
    click = _fft_filter(rng.standard_normal(n), lo=2800, hi=10500, order=2) * np.exp(-t * 170.0) * 0.55
    modes = [(2485.0, 1.00, 4.8), (4935.0, 0.46, 6.5), (7360.0, 0.22, 9.5), (3710.0, 0.16, 8.2)]
    ring = np.zeros(n, dtype=np.float64)
    for f, a, d in modes:
        ring += a * np.sin(2 * np.pi * f * t + rng.uniform(0, 2 * np.pi)) * np.exp(-t * d)
    # Subtle tiny bounce clink on stone/earth at 0.34s
    y = click + ring * (1.0 - np.exp(-t * 500.0))
    y = _cinema_tail(y.astype(np.float32), decay=0.18, room="outdoor")
    return _fade(_norm(y, 0.85), fin=0.001, fout=0.04)


# ---------------------------------------------------------------- Artillery, Shells, Blasts, Stuka
def make_cannon(rng: np.random.Generator, naval: bool = False) -> np.ndarray:
    """Stalingrad 88mm/Pak40 whip-crack cannon or battleship 15-inch broadside."""
    dur = 2.4 if naval else 1.55
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float64)
    crack = _fft_filter(rng.standard_normal(n), lo=900, hi=9500, order=2) * np.exp(-t * (28 if naval else 48))
    mid = _fft_filter(rng.standard_normal(n), lo=120, hi=1600, order=2) * np.exp(-t * (4.2 if naval else 8.5))
    sub_f = (68 if naval else 105) * np.exp(-t * (2.6 if naval else 6.0)) + (24 if naval else 34)
    sub = np.sin(2 * np.pi * np.cumsum(sub_f) / SR) * np.exp(-t * (2.0 if naval else 4.2))
    # Metallic breech recoil ring
    breech = _band(np.sin(2 * np.pi * 640 * t) + 0.5 * np.sin(2 * np.pi * 1190 * t), 780, 3.0) * np.exp(-t * 16.0) * 0.28
    y = _sat((crack * 1.0 + mid * 1.1 + sub * 1.25 + breech).astype(np.float32), 1.9)
    y = _cinema_tail(y, decay=0.65 if naval else 0.52, room="ruins" if not naval else "outdoor")
    return _fade(_norm(y, 0.94), fin=0.001, fout=0.12)


def make_explosion(rng: np.random.Generator, size: str = "med", variant: int = 0) -> np.ndarray:
    """Heavy war-film detonation: crack + chest sub-bass + raining shrapnel/dirt debris."""
    dur = {"small": 1.15, "med": 1.85, "big": 2.75}[size]
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float64)
    dec_sub = {"small": 6.0, "med": 3.2, "big": 1.8}[size]
    dec_mid = {"small": 9.5, "med": 5.0, "big": 2.9}[size]
    f0 = {"small": 135.0, "med": 92.0, "big": 64.0}[size] * (1.0 if variant == 0 else 0.91)
    crack = _fft_filter(rng.standard_normal(n), lo=1000, hi=9500, order=2) * np.exp(-t * 42.0)
    mid = _fft_filter(rng.standard_normal(n), lo=140, hi=2200, order=2) * np.exp(-t * dec_mid)
    sub = np.sin(2 * np.pi * np.cumsum(f0 * np.exp(-t * 4.5) + 25.0) / SR) * np.exp(-t * dec_sub)
    rumble = _fft_filter(rng.standard_normal(n), lo=28, hi=240, order=2) * np.exp(-t * (dec_sub * 0.8))
    # Falling debris / shrapnel clods raining down after the blast
    debris = np.zeros(n, dtype=np.float32)
    n_clods = {"small": 8, "med": 18, "big": 30}[size]
    for _ in range(n_clods):
        at = int(SR * rng.uniform(0.18, dur * 0.78))
        ml = min(n - at, int(SR * rng.uniform(0.015, 0.045)))
        if ml > 10:
            cl = _fft_filter(rng.standard_normal(ml), lo=rng.uniform(400, 1800), hi=rng.uniform(2800, 6500), order=2)
            cl *= np.exp(-np.linspace(0, 6, ml)) * rng.uniform(0.06, 0.22)
            debris[at:at + ml] += cl
    y = _sat((crack * 0.95 + mid * 1.05 + sub * 1.2 + rumble * 1.1 + debris).astype(np.float32), 1.8)
    y = _cinema_tail(y, decay={"small": 0.40, "med": 0.55, "big": 0.72}[size], room="ruins" if variant else "outdoor")
    return _fade(_norm(y, 0.95), fin=0.001, fout=0.14)


def make_shell_incoming(rng: np.random.Generator, variant: int = 0) -> np.ndarray:
    """Stalingrad / Band of Brothers howling freight-train incoming artillery shriek."""
    dur = 1.35 if variant == 0 else 1.55
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float64)
    u = t / dur
    f_hi = 1750.0 if variant == 0 else 1420.0
    f_lo = 390.0 if variant == 0 else 320.0
    # Accelerating Doppler drop into impact
    freq = f_hi - (f_hi - f_lo) * (u ** 1.45)
    ph = 2 * np.pi * np.cumsum(freq) / SR
    tone = (np.sin(ph) + 0.35 * np.sin(2 * ph) + 0.15 * np.sin(3 * ph))
    # Tearing supersonic air turbulence
    wind = _fft_filter(rng.standard_normal(n), lo=450, hi=3200, order=2)
    env = (u ** 1.6) * (1.0 - np.exp(-t * 14.0))
    y = (tone * 0.55 + wind * 0.65) * env
    return _fade(_norm(_sat(y.astype(np.float32), 1.4), 0.86), fin=0.02, fout=0.03)


def make_stuka(rng: np.random.Generator) -> np.ndarray:
    """Dunkirk / classic WWII film Ju-87 Stuka Jericho Trumpet screaming dive siren."""
    dur = 2.6
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float64)
    u = t / dur
    # Siren winds up steeply as dive accelerates, then drops off in Doppler pull-out
    f_siren = np.interp(u, [0.0, 0.35, 0.72, 0.86, 1.0], [480.0, 920.0, 1520.0, 1180.0, 620.0])
    ph = 2 * np.pi * np.cumsum(f_siren) / SR
    siren = np.sin(ph) + 0.42 * np.sin(2 * ph) + 0.18 * np.sin(3 * ph)
    # Roaring DB 601 V12 engine underneath
    f_eng = np.interp(u, [0.0, 0.72, 1.0], [115.0, 195.0, 140.0])
    ep = 2 * np.pi * np.cumsum(f_eng) / SR
    eng = np.sin(ep) + 0.65 * np.sin(2 * ep) + 0.45 * np.sin(3 * ep)
    eng = _fft_filter(eng.astype(np.float32), lo=80, hi=950, order=2)
    env = np.sin(np.pi * u) ** 0.7
    y = _sat((siren * 0.78 + eng * 0.48) * env, 1.5)
    y = _cinema_tail(y, decay=0.45, room="outdoor")
    return _fade(_norm(y, 0.88), fin=0.05, fout=0.14)


def make_ricochet(rng: np.random.Generator, variant: int = 0) -> np.ndarray:
    """Classic war-movie metallic PZEEEW-WEEEOOW! ricochet whine."""
    dur = [0.48, 0.56, 0.42][variant % 3]
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float64)
    u = t / dur
    curves = [
        ([0.0, 0.12, 0.38, 0.70, 1.0], [3400, 2200, 1250, 1680, 620]),
        ([0.0, 0.18, 0.50, 1.0], [2850, 1450, 2100, 740]),
        ([0.0, 0.10, 0.45, 1.0], [4100, 2600, 1150, 520]),
    ]
    ks, fs = curves[variant % 3]
    freq = np.interp(u, ks, fs) * (1.0 + 0.04 * np.sin(2 * np.pi * 42.0 * t))
    ph = 2 * np.pi * np.cumsum(freq) / SR
    spark = _fft_filter(rng.standard_normal(n), lo=2500, hi=10000, order=2) * np.exp(-t * 140.0) * 0.65
    whine = (np.sin(ph) + 0.32 * np.sin(2 * ph)) * np.exp(-t * 5.2)
    y = _cinema_tail((spark + whine).astype(np.float32), decay=0.25, room="outdoor")
    return _fade(_norm(y, 0.84), fin=0.001, fout=0.04)


def make_bullet_by(rng: np.random.Generator, variant: int = 0) -> np.ndarray:
    """Saving Private Ryan / Band of Brothers supersonic bullet whip-crack past the ear."""
    dur = 0.24
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float64)
    # Sharp shockwave N-wave snap + brief descending Doppler air-whip
    snap = _fft_filter(rng.standard_normal(n), lo=1800, hi=11500, order=2) * np.exp(-t * 130.0)
    f = (2400 if variant == 0 else 1950) * np.exp(-t * 14.0) + 260
    whip = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 24.0) * 0.55
    air = _fft_filter(rng.standard_normal(n), lo=600, hi=4500, order=2) * np.exp(-t * 28.0) * 0.4
    return _fade(_norm(_sat((snap + whip + air).astype(np.float32), 1.7), 0.88), fin=0.001, fout=0.025)


def make_metal_impact(rng: np.random.Generator, variant: int = 0) -> np.ndarray:
    """Fury / Stalingrad heavy tank armor CLANG-GONG!"""
    dur = 0.85
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float64)
    strike = _fft_filter(rng.standard_normal(n), lo=900, hi=8500, order=2) * np.exp(-t * 90.0)
    # Inharmonic heavy rolled-steel armor plate modes
    base = 420.0 if variant == 0 else 355.0
    ratios = [(1.0, 1.0, 4.5), (1.58, 0.72, 6.0), (2.29, 0.55, 8.2), (3.14, 0.35, 11.0), (4.62, 0.22, 14.0)]
    gong = np.zeros(n, dtype=np.float64)
    for r, a, d in ratios:
        gong += a * np.sin(2 * np.pi * base * r * t) * np.exp(-t * d)
    y = _sat((strike * 0.9 + gong * 0.85).astype(np.float32), 1.6)
    return _fade(_norm(y, 0.90), fin=0.001, fout=0.06)


def make_rocket(rng: np.random.Generator) -> np.ndarray:
    """Katyusha / Nebelwerfer / Bazooka screaming rocket launch."""
    dur = 1.45
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float64)
    whoosh = _fft_filter(rng.standard_normal(n), lo=220, hi=4800, order=2) * (1 - np.exp(-t * 25)) * np.exp(-t * 1.9)
    # Nebelwerfer / Katyusha eerie rising metallic rail howl
    f = 420 + 440 * (1 - np.exp(-t * 3.0))
    howl = (np.sin(2 * np.pi * np.cumsum(f) / SR) + 0.4 * np.sin(4 * np.pi * np.cumsum(f) / SR)) * np.exp(-t * 2.2) * 0.45
    y = _cinema_tail(_sat((whoosh + howl).astype(np.float32), 1.5), decay=0.42, room="outdoor")
    return _fade(_norm(y, 0.90), fin=0.005, fout=0.10)


def make_mortar(rng: np.random.Generator) -> np.ndarray:
    """Hollow metallic mortar tube THOOMP!"""
    dur = 0.65
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float64)
    tube = (np.sin(2 * np.pi * 165 * t) + 0.45 * np.sin(2 * np.pi * 338 * t) + 0.2 * np.sin(2 * np.pi * 512 * t)) * np.exp(-t * 12.0)
    puff = _fft_filter(rng.standard_normal(n), lo=180, hi=2200, order=2) * np.exp(-t * 18.0) * 0.75
    return _fade(_norm(_cinema_tail(_sat((tube + puff).astype(np.float32), 1.5), decay=0.32), 0.90), fin=0.001, fout=0.05)


def make_flak(rng: np.random.Generator) -> np.ndarray:
    """Sharp 88mm flak airburst CRACK-BOOM!"""
    dur = 1.15
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float64)
    c1 = _fft_filter(rng.standard_normal(n), lo=1100, hi=9000, order=2) * np.exp(-t * 55.0)
    c2 = _fft_filter(rng.standard_normal(n), lo=160, hi=1800, order=2) * np.exp(-np.maximum(0, t - 0.03) * 7.0) * (t >= 0.03)
    return _fade(_norm(_cinema_tail(_sat((c1 + c2).astype(np.float32), 1.8), decay=0.45), 0.92), fin=0.001, fout=0.08)


def make_flamethrower(rng: np.random.Generator) -> np.ndarray:
    """Pressurized napalm ignition FWOOSH-ROAR!"""
    dur = 1.3
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float64)
    ign = _fft_filter(rng.standard_normal(n), lo=350, hi=4500, order=2) * np.exp(-t * 14.0) * 0.9
    roar = _fft_filter(rng.standard_normal(n), lo=110, hi=1600, order=2) * (1 - np.exp(-t * 18)) * np.exp(-t * 1.9)
    lfo = 0.78 + 0.22 * np.sin(2 * np.pi * 11.0 * t)
    return _fade(_norm(_sat((ign + roar * lfo).astype(np.float32), 1.6), 0.88), fin=0.005, fout=0.10)


def make_air_raid_siren() -> np.ndarray:
    """Blitz / Berlin haunting rising-and-falling dual-rotor air-raid siren."""
    dur = 3.2
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float64)
    u = t / dur
    f = 340.0 + 380.0 * (np.sin(np.pi * u) ** 1.2)
    ph1 = 2 * np.pi * np.cumsum(f) / SR
    ph2 = 2 * np.pi * np.cumsum(f * 1.19) / SR
    s = np.sin(ph1) + 0.45 * np.sin(2 * ph1) + 0.65 * np.sin(ph2) + 0.25 * np.sin(2 * ph2)
    y = _cinema_tail(_sat(s.astype(np.float32), 1.4), decay=0.55, room="ruins")
    return _fade(_norm(y, 0.82), fin=0.12, fout=0.25)


def make_misc(rng: np.random.Generator) -> dict[str, list[np.ndarray]]:
    """Officer whistle, bolt cycle, radio static, field telephone, footsteps, glass, splash, thunder, engines, flyby."""
    out: dict[str, list[np.ndarray]] = {}

    # Officer pea-whistle trill
    dur = 0.72
    t = np.linspace(0, dur, int(SR * dur))
    trill = 2780.0 + 185.0 * np.sin(2 * np.pi * 34.0 * t)
    ph = 2 * np.pi * np.cumsum(trill) / SR
    w = (np.sin(ph) + 0.22 * np.sin(2 * ph)) * (0.75 + 0.25 * np.sin(2 * np.pi * 34 * t))
    out["officer_whistle"] = [_fade(_norm(_cinema_tail(w.astype(np.float32), 0.25), 0.80), 0.015, 0.05)]

    # Crisp Kar98k / rifle bolt cycle (click-clack-snick!)
    dur = 0.48
    n = int(SR * dur)
    y = np.zeros(n, dtype=np.float32)
    for dt, f1, f2, g in ((0.02, 2200, 6200, 0.8), (0.14, 1500, 4800, 0.9), (0.31, 2500, 7400, 1.0)):
        idx = int(dt * SR)
        m = min(n - idx, int(0.055 * SR))
        tm = np.linspace(0, m / SR, m)
        c = _fft_filter(rng.standard_normal(m), lo=f1, hi=f2, order=2) * np.exp(-tm * 75)
        ring = np.sin(2 * np.pi * (f1 * 0.9) * tm) * np.exp(-tm * 95) * 0.35
        y[idx:idx + m] += (c + ring) * g
    out["bolt_cycle"] = [_fade(_norm(y, 0.82), 0.002, 0.03)]

    # Vintage vacuum-tube radio squelch + static burst
    dur = 0.55
    n = int(SR * dur)
    t = np.linspace(0, dur, n)
    st = _fft_filter(rng.standard_normal(n), lo=450, hi=3100, order=3) * (0.55 + 0.45 * np.sin(2 * np.pi * 60 * t))
    beep = np.sin(2 * np.pi * 1020 * t) * np.exp(-t * 28) * 0.45
    out["radio_static"] = [_fade(_norm(_sat((st + beep).astype(np.float32), 1.6), 0.72), 0.005, 0.05)]

    # Crank field telephone ring
    dur = 0.95
    n = int(SR * dur)
    t = np.linspace(0, dur, n)
    bell = (np.sin(2 * np.pi * 1820 * t) + 0.7 * np.sin(2 * np.pi * 2440 * t)) * (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 18 * t)))
    gate = ((t < 0.38) | (t > 0.52)).astype(np.float64)
    out["field_telephone"] = [_fade(_norm((bell * gate).astype(np.float32), 0.78), 0.005, 0.04)]

    # Heavy body fall / thud
    dur = 0.34
    n = int(SR * dur)
    t = np.linspace(0, dur, n)
    th = np.sin(2 * np.pi * (88 * np.exp(-t * 16) + 36) * t) * np.exp(-t * 15)
    gr = _fft_filter(rng.standard_normal(n), lo=80, hi=750, order=2) * np.exp(-t * 22) * 0.6
    out["body_fall"] = [_fade(_norm((th + gr).astype(np.float32), 0.84), 0.001, 0.03)]

    # Shattering glass (window smash!)
    dur = 0.62
    n = int(SR * dur)
    y = np.zeros(n, dtype=np.float32)
    for _ in range(28):
        at = int(SR * rng.uniform(0.0, 0.36))
        ml = min(n - at, int(SR * rng.uniform(0.03, 0.14)))
        tm = np.linspace(0, ml / SR, ml)
        f = rng.uniform(2600, 8800)
        y[at:at + ml] += (np.sin(2 * np.pi * f * tm) * np.exp(-tm * rng.uniform(18, 45)) * rng.uniform(0.15, 0.45)).astype(np.float32)
    y += _fft_filter(rng.standard_normal(n), lo=2200, hi=10000, order=2) * np.exp(-np.linspace(0, 14, n)) * 0.5
    out["glass_break"] = [_fade(_norm(y, 0.82), 0.001, 0.04)]

    # Heavy combat boot crunch (gravel / frozen snow)
    dur = 0.22
    n = int(SR * dur)
    t = np.linspace(0, dur, n)
    cr = _fft_filter(rng.standard_normal(n), lo=300, hi=4200, order=2) * np.exp(-t * 26)
    lo = np.sin(2 * np.pi * 85 * t) * np.exp(-t * 32) * 0.45
    out["footsteps"] = [_fade(_norm((cr + lo).astype(np.float32), 0.72), 0.002, 0.02)]

    # Water splash
    dur = 0.65
    n = int(SR * dur)
    t = np.linspace(0, dur, n)
    sp = _fft_filter(rng.standard_normal(n), lo=350, hi=5200, order=2) * (1 - np.exp(-t * 45)) * np.exp(-t * 5.2)
    out["splash"] = [_fade(_norm(sp, 0.80), 0.003, 0.06)]

    # Rolling cinema thunder
    dur = 2.6
    n = int(SR * dur)
    t = np.linspace(0, dur, n)
    cr = _fft_filter(rng.standard_normal(n), lo=220, hi=2600, order=2) * np.exp(-t * 9.0) * 0.65
    rm = _fft_filter(rng.standard_normal(n), lo=28, hi=210, order=2) * (0.6 + 0.4 * np.sin(2 * np.pi * 2.1 * t)) * np.exp(-t * 1.1)
    out["thunder"] = [_fade(_norm(_cinema_tail((cr + rm).astype(np.float32), 0.5), 0.88), 0.005, 0.22)]

    # Tank Maybach/V12 engine + track clatter
    dur = 1.1
    n = int(SR * dur)
    t = np.linspace(0, dur, n)
    eng = np.sin(2 * np.pi * 54 * t) + 0.7 * np.sin(2 * np.pi * 108 * t) + 0.45 * np.sin(2 * np.pi * 162 * t)
    cl = _fft_filter(rng.standard_normal(n), lo=600, hi=2600, order=2) * (0.5 + 0.5 * np.sin(2 * np.pi * 14 * t)) * 0.22
    out["tank_engine"] = [_fade(_norm(_sat((eng * 0.6 + cl).astype(np.float32), 1.5), 0.78), 0.04, 0.08)]

    # Supply truck diesel rumble
    dur = 0.95
    n = int(SR * dur)
    t = np.linspace(0, dur, n)
    tr = np.sin(2 * np.pi * 76 * t) + 0.55 * np.sin(2 * np.pi * 152 * t) + 0.3 * _fft_filter(rng.standard_normal(n), lo=120, hi=700, order=2)
    out["truck"] = [_fade(_norm(_sat(tr.astype(np.float32), 1.4), 0.74), 0.04, 0.08)]

    # Prop aircraft Doppler flyby
    dur = 2.2
    n = int(SR * dur)
    t = np.linspace(0, dur, n)
    u = t / dur
    f_ac = np.interp(u, [0.0, 0.45, 0.55, 1.0], [185.0, 175.0, 125.0, 108.0])
    ph = 2 * np.pi * np.cumsum(f_ac) / SR
    ac = (np.sin(ph) + 0.7 * np.sin(2 * ph) + 0.45 * np.sin(3 * ph)) * (np.sin(np.pi * u) ** 1.1)
    air = _fft_filter(rng.standard_normal(n), lo=180, hi=1400, order=2) * (np.sin(np.pi * u) ** 1.4) * 0.4
    out["aircraft_flyby"] = [_fade(_norm(_sat((ac + air).astype(np.float32), 1.4), 0.84), 0.08, 0.15)]

    return out


# ---------------------------------------------------------------- Seamless cinema ambient loops
def make_amb_wind(rng: np.random.Generator) -> np.ndarray:
    """Stalingrad howling steppe wind through ruined concrete."""
    dur = 12.0
    n = int(SR * dur)
    t = np.linspace(0, dur, n)
    base = _fft_filter(rng.standard_normal(n), lo=60, hi=550, order=2)
    gust = 0.55 + 0.45 * np.sin(2 * np.pi * t / 4.0) * np.cos(2 * np.pi * t / 6.0 + 0.7)
    # Eerie howling whistle resonant over ruins
    howl1 = _band(rng.standard_normal(n), 410.0, 12.0) * (0.4 + 0.6 * np.sin(2 * np.pi * t / 3.0) ** 2)
    howl2 = _band(rng.standard_normal(n), 670.0, 14.0) * (0.3 + 0.7 * np.cos(2 * np.pi * t / 4.0 + 1.1) ** 2)
    y = base * gust * 0.85 + howl1 * 0.45 + howl2 * 0.30
    return _norm(_loop_xfade(y.astype(np.float32), 1.5), 0.55)


def make_amb_rain(rng: np.random.Generator) -> np.ndarray:
    """Saving Private Ryan / Fury atmospheric battlefield rain."""
    dur = 10.0
    n = int(SR * dur)
    bed = _fft_filter(rng.standard_normal(n), lo=450, hi=6800, order=2) * 0.75
    low = _fft_filter(rng.standard_normal(n), lo=120, hi=700, order=2) * 0.35
    # Occasional louder drops on steel helmet / tin
    drops = np.zeros(n, dtype=np.float32)
    for _ in range(140):
        at = int(rng.integers(0, n - 400))
        ml = 320
        tm = np.linspace(0, ml / SR, ml)
        drops[at:at + ml] += (_fft_filter(rng.standard_normal(ml), lo=1800, hi=6500, order=2) * np.exp(-tm * 65) * 0.25)
    return _norm(_loop_xfade((bed + low + drops).astype(np.float32), 1.2), 0.52)


def make_amb_distant_battle(rng: np.random.Generator) -> np.ndarray:
    """Band of Brothers / Stalingrad rolling horizon artillery & faint distant MG42 rips."""
    dur = 16.0
    n = int(SR * dur)
    y = _fft_filter(rng.standard_normal(n), lo=32, hi=220, order=2) * 0.35
    # Distant heavy artillery thuds along the horizon
    for _ in range(14):
        at = int(SR * rng.uniform(0.4, dur - 2.0))
        ml = int(SR * 1.4)
        tm = np.linspace(0, ml / SR, ml)
        th = _fft_filter(rng.standard_normal(ml), lo=35, hi=240, order=3) * np.exp(-tm * rng.uniform(2.2, 4.0))
        y[at:at + ml] += th * rng.uniform(0.35, 0.85)
    # Faint far-off MG42 ripping bursts
    for _ in range(5):
        at = int(SR * rng.uniform(1.0, dur - 2.2))
        for k in range(rng.integers(5, 11)):
            p = at + int(k * 0.052 * SR)
            ml = int(0.06 * SR)
            if p + ml < n:
                tm = np.linspace(0, ml / SR, ml)
                y[p:p + ml] += _fft_filter(rng.standard_normal(ml), lo=260, hi=950, order=2) * np.exp(-tm * 55) * 0.28
    return _norm(_loop_xfade(y.astype(np.float32), 1.8), 0.62)


# ---------------------------------------------------------------- Build pack
def build_pack() -> str:
    os.makedirs(OUT_DIR, exist_ok=True)
    rng = np.random.default_rng(19430202)          # Stalingrad surrender date seed: reproducible
    spec: dict = {
        "name": "warfilm",
        "title": "War Film",
        "description": "Classic WWII cinema acoustics: Wilhelm scream, Das Boot sonar & dive klaxon, "
                       "Stalingrad MG42 & blizzard, Band of Brothers Garand ping & shell screams.",
        "slots": {},
    }

    def add(slot: str, clip: np.ndarray, onsets: list[int] | None = None, gain: float = 1.0):
        idx = len(spec["slots"].get(slot, [])) + 1
        fname = _write_ogg(f"{slot}_{idx}.ogg", clip)
        entry: dict = {"file": fname}
        if onsets:
            entry["onsets"] = onsets
        if abs(gain - 1.0) > 1e-3:
            entry["gain"] = gain
        spec["slots"].setdefault(slot, []).append(entry)

    # 1. Wilhelm-style cinema death screams
    for v in range(3):
        add("death_scream", make_wilhelm(rng, v), gain=0.92)

    # 2. Das Boot naval & submarine pack
    for v in range(2):
        add("sonar_ping", make_sonar(rng, v))
        add("dive_klaxon", make_dive_klaxon(rng, v))
        add("depth_charge", make_depth_charge(rng, v))
    add("torpedo", make_torpedo(rng))
    add("naval_gun", make_cannon(rng, naval=True))

    # 3. Stalingrad / Band of Brothers / Saving Private Ryan automatic weapons (with exact onsets!)
    autos = {
        "mg42":     (1200, 9, 680, 2600, 125, 36, 0.95, "ruins"),
        "mg34":     (900,  7, 620, 2300, 120, 34, 0.95, "ruins"),
        "mg30cal":  (550,  6, 540, 2000, 115, 28, 1.00, "outdoor"),
        "hmg50":    (480,  5, 340, 1550, 82,  20, 1.25, "outdoor"),
        "bar":      (550,  5, 480, 1950, 108, 25, 1.05, "outdoor"),
        "bren":     (500,  5, 520, 2050, 112, 27, 0.98, "outdoor"),
        "dp28":     (550,  6, 510, 1900, 110, 27, 1.00, "ruins"),
        "lmg":      (600,  6, 540, 2100, 115, 29, 1.00, "outdoor"),
        "thompson": (700,  6, 440, 1750, 138, 36, 0.85, "outdoor"),
        "mp40":     (520,  6, 520, 1950, 152, 42, 0.78, "ruins"),
        "ppsh":     (980,  8, 620, 2250, 160, 46, 0.78, "ruins"),
        "stg44":    (560,  6, 490, 2000, 118, 30, 0.95, "ruins"),
        "sten":     (540,  5, 560, 2100, 162, 44, 0.72, "outdoor"),
        "smg":      (650,  6, 500, 1950, 150, 40, 0.80, "outdoor"),
    }
    for slot, (rpm, ns, bh, ch, sh, dec, p, rm) in autos.items():
        clip, ons = make_auto_burst(rng, rpm, ns, bh, ch, sh, dec, p, rm)
        add(slot, clip, onsets=ons)

    # 4. Iconic WWII rifles, pistols, shotguns, AT rifles
    singles = {
        "garand":      (480, 2350, 104, 19, 1.15, "outdoor", 0.045),
        "kar98k":      (440, 2450, 98,  17, 1.20, "ruins",   0.0),
        "mosin":       (430, 2300, 95,  17, 1.22, "ruins",   0.0),
        "enfield":     (470, 2380, 102, 18, 1.15, "outdoor", 0.0),
        "springfield": (450, 2400, 100, 18, 1.18, "outdoor", 0.0),
        "carbine":     (620, 2400, 138, 28, 0.82, "outdoor", 0.03),
        "rifle_bolt":  (450, 2400, 100, 18, 1.18, "outdoor", 0.0),
        "rifle_semi":  (490, 2350, 106, 20, 1.10, "outdoor", 0.04),
        "m1911":       (420, 1850, 130, 28, 0.92, "outdoor", 0.03),
        "luger":       (580, 2200, 158, 34, 0.76, "ruins",   0.025),
        "p38":         (560, 2150, 154, 34, 0.78, "ruins",   0.025),
        "pistol":      (520, 2050, 145, 32, 0.82, "outdoor", 0.025),
        "shotgun":     (290, 1650, 74,  13, 1.35, "outdoor", 0.0),
        "at_rifle":    (310, 2100, 72,  14, 1.38, "ruins",   0.0),
    }
    for slot, (bh, ch, sh, dec, p, rm, md) in singles.items():
        add(slot, _single_shot(rng, bh, ch, sh, dec, p, rm, md))

    add("garand_ping", make_garand_ping(rng))

    # 5. Artillery, blasts, incoming shells, Stuka, ricochets, armor clangs
    add("tank_cannon", make_cannon(rng, naval=False))
    add("artillery_fire", make_cannon(rng, naval=False))
    for size in ("small", "med", "big"):
        for v in range(2):
            add(f"expl_{size}", make_explosion(rng, size, v))
    for v in range(2):
        add("shell_incoming", make_shell_incoming(rng, v))
        add("bullet_by", make_bullet_by(rng, v))
        add("metal_impact", make_metal_impact(rng, v))
    for v in range(3):
        add("ricochet", make_ricochet(rng, v))
    add("stuka_siren", make_stuka(rng))
    add("rocket_launch", make_rocket(rng))
    add("mortar_fire", make_mortar(rng))
    add("flak", make_flak(rng))
    add("flamethrower", make_flamethrower(rng))
    add("air_raid_siren", make_air_raid_siren())

    # 6. Foley, vehicles, aircraft
    for slot, clips in make_misc(rng).items():
        for clip in clips:
            add(slot, clip)

    # 7. Seamless battlefield atmosphere loops
    add("amb_wind", make_amb_wind(rng))
    add("amb_rain", make_amb_rain(rng))
    add("amb_distant_battle", make_amb_distant_battle(rng))

    with open(os.path.join(OUT_DIR, "pack.json"), "w", encoding="utf-8") as f:
        json.dump(spec, f, indent=1)
    with open(os.path.join(OUT_DIR, "CREDITS.md"), "w", encoding="utf-8") as f:
        f.write(
            "# War Film Sound Pack (`warfilm`)\n\n"
            "Original DSP-synthesised WWII cinema sound pack built by `tools/build_warfilm_pack.py`.\n"
            "Inspired by *Stalingrad* (1993), *Das Boot* (1981), *Band of Brothers*, *Saving Private Ryan*,\n"
            "*Fury*, *Dunkirk*, and the classic Wilhelm scream — zero copyrighted samples.\n\n"
            "To overlay personal `.ogg` or `.wav` recordings (such as your own movie clips or screams),\n"
            "place them in `~/.fogofwar/sounds/warfilm/` with matching slot names (e.g. `death_scream.wav`,\n"
            "`sonar_ping.ogg`, `mg42.wav`) or a `pack.json` manifest.\n"
        )
    return OUT_DIR


if __name__ == "__main__":
    out = build_pack()
    files = sorted(f for f in os.listdir(out) if f.endswith(".ogg"))
    total_kb = sum(os.path.getsize(os.path.join(out, f)) for f in files) / 1024
    print(f"Built {out}: {len(files)} OGG files ({total_kb:.1f} KB)")
