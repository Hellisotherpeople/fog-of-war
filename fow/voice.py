"""Soldiers' voices.

Speech bubbles and radio traffic are spoken aloud, in each army's own language,
by the platform's speech synthesiser (macOS `say`, or espeak-ng / espeak on
Linux).  Lines are rendered on a background thread, cached on disk, then treated
like every other battlefield sound: strained and echoing when shouted, placed in
stereo, muffled by distance and deafness, or squeezed through a radio set with
static and a squelch.  With no synthesiser, soldiers still shout - in
formant-synthesised gibberish that has the rhythm of the line.

Romanised Russian, Japanese and Chinese are turned back into native script so the
synthesiser pronounces them properly.
"""
from __future__ import annotations

import hashlib
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import unicodedata
import wave

import numpy as np

SR = 44100
CACHE_DIR = os.path.join(os.environ.get("FOW_HOME", os.path.join(os.path.expanduser("~"), ".fogofwar")), "voices")

LOCALE = {"usa": "en_US", "uk": "en_GB", "canada": "en_US", "australia": "en_AU", "newzealand": "en_GB",
          "india": "en_IN", "ussr": "ru_RU", "france": "fr_FR", "poland": "pl_PL", "china": "zh_CN",
          "germany": "de_DE", "italy": "it_IT", "japan": "ja_JP", "finland": "fi_FI", "hungary": "hu_HU",
          "romania": "ro_RO"}
FEMALE_VOICES = {"Samantha", "Kathy", "Karen", "Moira", "Tessa", "Veena", "Tara", "Anna", "Milena", "Kyoko",
                 "Alice", "Amélie", "Amelie", "Zosia", "Satu", "Tünde", "Ioana", "Tingting", "Meijia", "Sinji",
                 "Flo", "Sandy", "Shelley", "Grandma", "Paulina", "Monica", "Marie", "Sara", "Nora", "Ellen",
                 "Yuna", "Zuzana", "Mariska", "Laura", "Carmit", "Damayanti", "Lekha", "Joana", "Luciana",
                 "Melina", "Lesya", "Linh", "Kanya", "Yelda", "Mónica", "Paola", "Federica", "Emma", "Serena",
                 "Kate", "Fiona", "Victoria", "Allison", "Ava", "Susan", "Zoe"}
NOVELTY = {"Albert", "Bad News", "Bahh", "Bells", "Boing", "Bubbles", "Cellos", "Wobble", "Good News", "Jester",
           "Organ", "Superstar", "Trinoids", "Whisper", "Zarvox", "Junior", "Deranged", "Hysterical", "Pipe Organ",
           "Princess"}
# a man's voice from a female-only language: drop the pitch into a baritone
MALE_PBAS = 22


# ====================================================================== native script

_RU = [("shch", "щ"), ("zh", "ж"), ("kh", "х"), ("tch", "ч"), ("ch", "ч"), ("sh", "ш"), ("tz", "ц"), ("ts", "ц"),
       ("yo", "ё"), ("yu", "ю"), ("ya", "я"), ("ye", "е"), ("a", "а"), ("b", "б"),
       ("v", "в"), ("w", "в"), ("g", "г"), ("d", "д"), ("e", "е"), ("z", "з"), ("i", "и"), ("j", "й"), ("k", "к"),
       ("l", "л"), ("m", "м"), ("n", "н"), ("o", "о"), ("p", "п"), ("r", "р"), ("s", "с"), ("t", "т"), ("u", "у"),
       ("f", "ф"), ("h", "х"), ("c", "к"), ("q", "к"), ("x", "кс"), ("'", "ь")]
_RU_VOWELS = set("aeiouy")


def ru_cyrillic(text: str) -> str:
    """Latin-transliterated Russian back to Cyrillic ('Za Rodinu!' -> 'За Родину!')."""
    out = []
    i = 0
    low = text.lower()
    while i < len(text):
        ch = low[i]
        if ch == "y":
            nxt = low[i + 1] if i + 1 < len(low) else ""
            prev = low[i - 1] if i > 0 else ""
            if nxt in ("o", "u", "a", "e"):
                pass                    # handled as yo/yu/ya/ye below
            elif prev in _RU_VOWELS:
                out.append(_case("й", text[i]))
                i += 1
                continue
            elif prev.isalpha():
                out.append(_case("ы", text[i]))
                i += 1
                continue
            else:
                out.append(_case("й", text[i]))
                i += 1
                continue
        for lat, cyr in _RU:
            if low.startswith(lat, i):
                out.append(_case(cyr, text[i]))
                i += len(lat)
                break
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def _case(cyr, orig):
    return cyr[0].upper() + cyr[1:] if orig.isupper() else cyr


_KANA = {
    "kya": "きゃ", "kyu": "きゅ", "kyo": "きょ", "sha": "しゃ", "shu": "しゅ", "sho": "しょ", "cha": "ちゃ",
    "chu": "ちゅ", "cho": "ちょ", "nya": "にゃ", "nyu": "にゅ", "nyo": "にょ", "hya": "ひゃ", "hyu": "ひゅ",
    "hyo": "ひょ", "mya": "みゃ", "myu": "みゅ", "myo": "みょ", "rya": "りゃ", "ryu": "りゅ", "ryo": "りょ",
    "gya": "ぎゃ", "gyu": "ぎゅ", "gyo": "ぎょ", "ja": "じゃ", "ju": "じゅ", "jo": "じょ", "bya": "びゃ",
    "byu": "びゅ", "byo": "びょ", "pya": "ぴゃ", "pyu": "ぴゅ", "pyo": "ぴょ", "shi": "し", "chi": "ち",
    "tsu": "つ", "ka": "か", "ki": "き", "ku": "く", "ke": "け", "ko": "こ", "sa": "さ", "su": "す", "se": "せ",
    "so": "そ", "ta": "た", "te": "て", "to": "と", "na": "な", "ni": "に", "nu": "ぬ", "ne": "ね", "no": "の",
    "ha": "は", "hi": "ひ", "fu": "ふ", "he": "へ", "ho": "ほ", "ma": "ま", "mi": "み", "mu": "む", "me": "め",
    "mo": "も", "ya": "や", "yu": "ゆ", "yo": "よ", "ra": "ら", "ri": "り", "ru": "る", "re": "れ", "ro": "ろ",
    "wa": "わ", "wo": "を", "ga": "が", "gi": "ぎ", "gu": "ぐ", "ge": "げ", "go": "ご", "za": "ざ", "ji": "じ",
    "zu": "ず", "ze": "ぜ", "zo": "ぞ", "da": "だ", "de": "で", "do": "ど", "ba": "ば", "bi": "び", "bu": "ぶ",
    "be": "べ", "bo": "ぼ", "pa": "ぱ", "pi": "ぴ", "pu": "ぷ", "pe": "ぺ", "po": "ぽ", "a": "あ", "i": "い",
    "u": "う", "e": "え", "o": "お",
}
_LONG = {"ā": "aa", "ī": "ii", "ū": "uu", "ē": "ei", "ō": "ou", "â": "aa", "ô": "ou", "û": "uu"}


def ja_kana(text: str) -> str:
    """Hepburn romaji to hiragana ('Tennōheika banzai!' -> 'てんのうへいか ばんざい!')."""
    s = "".join(_LONG.get(c, c) for c in text.lower()).replace("-", "")
    out = []
    i = 0
    while i < len(s):
        c = s[i]
        if not c.isalpha():
            out.append({"'": "", "!": "！", "?": "？", ",": "、", ".": "。"}.get(c, c))
            i += 1
            continue
        # doubled consonant: small tsu
        if i + 1 < len(s) and c == s[i + 1] and c not in "aeioun":
            out.append("っ")
            i += 1
            continue
        if c == "n" and (i + 1 >= len(s) or s[i + 1] not in "aeiouy"):
            out.append("ん")
            i += 1
            continue
        for L in (3, 2, 1):
            chunk = s[i:i + L]
            if chunk in _KANA:
                out.append(_KANA[chunk])
                i += L
                break
        else:
            i += 1                       # a stray letter (an exclamation's trailing 'h'): unspoken
    return "".join(out)


ZH = {"Chōng a!": "冲啊！", "Shā!": "杀！", "Shǒuliúdàn!": "手榴弹！", "Wèishēngbīng!": "卫生兵！",
      "Jiù mìng!": "救命！", "Huàn dànjiā!": "换弹夹！", "Rìběn guǐzi!": "日本鬼子！", "Chèntuì!": "撤退！",
      "Bié kāi qiāng!": "别开枪！", "Tǎnkè!": "坦克！", "Jūjī shǒu!": "狙击手！", "Jīqiāng!": "机枪！",
      "Āiyō!": "哎哟！", "Aaa!": "啊！", "Shì!": "是！", "Míngbai!": "明白！", "Zūnmìng!": "遵命！",
      "Tīng wǒ zhǐhuī!": "听我指挥！", "Gēn wǒ lái!": "跟我来！", "Kāi huǒ!": "开火！", "Dǎ!": "打！",
      "Bèi fāxiàn le, kāi huǒ!": "被发现了，开火！", "Cóng cèyì bāochāo!": "从侧翼包抄！", "Rào guòqù!": "绕过去！",
      "Dōu bǔjǐ hǎo le ma? Zǒu!": "都补给好了吗？走！", "Tǐng zhù!": "挺住！", "Méi shì de.": "没事的。",
      "Wǒ lái le!": "我来了！", "Pàobīng zhīyuán!": "炮兵支援！", "Dànyào!": "弹药！", "Shì! Mǎshàng qù!": "是！马上去！",
      "Xiànzài nǐ zuì zīshēn. Zhège bān guī nǐ le.": "现在你最资深。这个班归你了。",
      "Páizhǎng xīshēng le!": "排长牺牲了！", "Liánzhǎng xīshēng le!": "连长牺牲了！", "Shǒu zhù! Duǒ hǎo!": "守住！躲好！",
      "Wā zhànhào!": "挖战壕！", "Qiánjìn! Kuài!": "前进！快！", "Zhǐ néng huánjī!": "只能还击！",
      "Zìyóu kāi huǒ!": "自由开火！", "Pā xià! Méi mìnglìng bù xǔ kāi qiāng!": "趴下！没命令不许开枪！",
      "Huǒlì yāzhì!": "火力压制！", "Jíhé!": "集合！", "Shàng chē!": "上车！", "Xià chē!": "下车！",
      "Qù lǐng dànyào!": "去领弹药！", "Huìbào!": "汇报！", "Forward!": "前进！", "Enemy!": "敌人！"}


def _zh_extra():
    from .data.phrases import ZH_EXTRA
    from .data.banter import ZH_BANTER
    from .data.lines import ZH_MORE
    ZH.update(ZH_EXTRA)
    ZH.update(ZH_BANTER)
    ZH.update(ZH_MORE)


def native(text: str, locale: str) -> str | None:
    """The line as the synthesiser should read it, or None if it can't be said in this language."""
    lg = locale[:2]
    if lg == "ru":
        return ru_cyrillic(text)
    if lg == "ja":
        return ja_kana(text)
    if lg == "zh":
        if "给他包扎！" not in ZH.values():
            _zh_extra()
        return ZH.get(text.strip())
    return text


# ====================================================================== synthesisers

class Synth:
    name = "none"

    def voices(self, locale):
        return [], []

    def render(self, voice, text, rate, pbas, path) -> bool:
        return False


class MacSay(Synth):
    name = "say"

    def __init__(self):
        self.table = {}
        try:
            out = subprocess.run(["say", "-v", "?"], capture_output=True, text=True, timeout=10).stdout
        except Exception:
            out = ""
        for line in out.splitlines():
            m = re.match(r"^(.+?)\s+([a-z]{2,3}_[A-Z0-9]{2,3})\s+#", line)
            if not m:
                continue
            name, loc = m.group(1).strip(), m.group(2)
            base = name.split(" (")[0]
            if base in NOVELTY:
                continue
            self.table.setdefault(loc, []).append(name)

    def voices(self, locale):
        cands = self.table.get(locale) or []
        if not cands:
            lg = locale[:2]
            for loc, names in self.table.items():
                if loc.startswith(lg):
                    cands = cands + names
        male = [n for n in cands if n.split(" (")[0] not in FEMALE_VOICES]
        female = [n for n in cands if n.split(" (")[0] in FEMALE_VOICES]
        # the plainer voices first; the Eloquence family reads like a person at a distance
        order = {"Reed": 0, "Daniel": 0, "Thomas": 0, "Rishi": 0, "Eddy": 1, "Fred": 1, "Jacques": 1,
                 "Aman": 1, "Ralph": 2, "Rocko": 2, "Grandpa": 5}
        male.sort(key=lambda n: order.get(n.split(" (")[0], 3))
        return male, female

    def render(self, voice, text, rate, pbas, path) -> bool:
        body = (f"[[pbas {pbas}]] " if pbas else "") + text
        try:
            r = subprocess.run(["say", "-v", voice, "-r", str(rate), "-o", path, "--file-format=WAVE",
                                "--data-format=LEI16@22050", body], capture_output=True, timeout=20)
            return r.returncode == 0 and os.path.exists(path) and os.path.getsize(path) > 1000
        except Exception:
            return False


class Espeak(Synth):
    name = "espeak"

    def __init__(self, exe):
        self.exe = exe

    def voices(self, locale):
        lg = locale[:2]
        return [f"{lg}+m3", f"{lg}+m1"], [f"{lg}+f2"]

    def render(self, voice, text, rate, pbas, path) -> bool:
        pitch = 35 if pbas else 50
        try:
            r = subprocess.run([self.exe, "-v", voice, "-s", str(int(rate * 0.8)), "-p", str(pitch), "-w", path, text],
                               capture_output=True, timeout=20)
            return r.returncode == 0 and os.path.exists(path)
        except Exception:
            return False


def find_synth() -> Synth:
    if shutil.which("say"):
        s = MacSay()
        if s.table:
            return s
    for exe in ("espeak-ng", "espeak"):
        p = shutil.which(exe)
        if p:
            return Espeak(p)
    return Synth()


# ====================================================================== sound processing

def _load_wav(path):
    with wave.open(path) as w:
        sr = w.getframerate()
        n = w.getnframes()
        raw = w.readframes(n)
        sw = w.getsampwidth()
        ch = w.getnchannels()
    if sw == 2:
        x = np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0
    elif sw == 1:
        x = (np.frombuffer(raw, np.uint8).astype(np.float32) - 128) / 128.0
    else:
        x = np.frombuffer(raw, np.int32).astype(np.float32) / 2 ** 31
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return x, sr


def _resample(x, sr_in, sr_out, pitch=1.0):
    """Resample (and shift pitch by playing faster or slower)."""
    if len(x) == 0:
        return x
    ratio = sr_in * pitch / sr_out
    n = int(len(x) / ratio)
    idx = np.arange(n, dtype=np.float64) * ratio
    return np.interp(idx, np.arange(len(x)), x).astype(np.float32)


def _trim(x, thresh=0.01):
    nz = np.where(np.abs(x) > thresh)[0]
    if len(nz) == 0:
        return x[:0]
    return x[max(0, nz[0] - 200): nz[-1] + 800]


def _band(x, lo=None, hi=None):
    from .audio import _filter
    return _filter(x, lo, hi)


def process(x, style, rng):
    """Shape a clean synthesised line into a shout, a mutter, a scream or a radio voice."""
    if len(x) == 0:
        return x
    x = x / max(1e-4, float(np.max(np.abs(x))))
    if style == "radio":
        x = _band(x, 380, 2600)
        x = np.tanh(x * 5.0) * 0.6
        hiss = rng.standard_normal(len(x)).astype(np.float32) * 0.05
        x = x + _band(hiss, 800, 5000)
        # key-up squelch and the carrier dropping at the end
        sq_n = int(SR * 0.09)
        sq = _band(rng.standard_normal(sq_n).astype(np.float32), 1000, 6000) * 0.35 * np.linspace(1, 0, sq_n)
        tail_n = int(SR * 0.16)
        tail = _band(rng.standard_normal(tail_n).astype(np.float32), 700, 5000) * 0.3 * np.linspace(1, 0, tail_n) ** 2
        click = np.zeros(int(SR * 0.004), np.float32)
        click[0] = 0.8
        x = np.concatenate([click, sq * 0.6, x, tail]).astype(np.float32)
        return x * 0.8
    if style in ("shout", "scream"):
        if style == "scream":
            # a scream isn't the talking voice turned up: the pitch climbs as the breath goes, the throat
            # tears (a rasp under the note), and the weight of the voice moves up out of the chest
            n = len(x)
            warp = np.cumsum(np.linspace(1.0, 1.12, n))
            x = np.interp(warp[warp < n - 1], np.arange(n), x).astype(np.float32)
            x = strain(x, 0.3, float(rng.uniform(58, 82)), rng)
            x = _band(x, 260, 6500) + 0.35 * _band(x, 1800, 5200)
        else:
            x = _band(x, 170, 6000)
        drive = 2.2 if style == "shout" else 3.5
        x = np.tanh(x * drive) / np.tanh(drive)
        # the flat slap of a shout off walls and ground
        d = int(SR * 0.055)
        out = np.zeros(len(x) + d * 3, np.float32)
        out[:len(x)] += x
        out[d:d + len(x)] += _band(x, 200, 2500) * 0.22
        out[d * 3:d * 3 + len(x)] += _band(x, 200, 1600) * 0.09
        return out * 0.85
    # talking: a little room, nothing more
    return _band(x, 120, 7000) * 0.7


def strain(x, depth, rate, rng):
    """A rasp under the note: the voice breaking up at `rate` Hz, with breath in the gaps."""
    if len(x) == 0 or depth <= 0:
        return x
    t = np.arange(len(x), dtype=np.float32) / SR
    wob = 1.0 + 0.08 * np.sin(2 * np.pi * 3.1 * t + rng.uniform(0, 6.28))
    am = 1.0 - depth * (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * rate * wob * t)))
    y = x * am.astype(np.float32)
    env = np.abs(x)
    y += rng.standard_normal(len(x)).astype(np.float32) * env * depth * 0.35
    return y.astype(np.float32)


# ---------------------------------------------------------------- what isn't words
_FORMANTS = {"a": (800, 1250), "e": (500, 1900), "i": (320, 2300), "o": (520, 950), "u": (350, 800),
             "m": (260, 700)}


def _env(n, attack, release):
    """Up over `attack` seconds, down over `release`."""
    t = np.arange(n, dtype=np.float32) / SR
    dur = n / SR
    return (np.minimum(1.0, t / max(1e-3, attack)) * np.minimum(1.0, (dur - t) / max(1e-3, release))).astype(np.float32)


def _note(f0, vowel, rng, breath=0.0, rough=0.0, tremor=0.0):
    """A held sound of the throat: f0 is the pitch, sample by sample."""
    n = len(f0)
    if n < 8:
        return np.zeros(n, np.float32)
    t = np.arange(n, dtype=np.float32) / SR
    f = f0 * (1 + tremor * np.sin(2 * np.pi * rng.uniform(5.5, 8.0) * t + rng.uniform(0, 6.28)))
    f = f * (1 + 0.012 * np.cumsum(rng.standard_normal(n)).astype(np.float32) / np.sqrt(np.arange(1, n + 1)))
    ph = np.cumsum(2 * np.pi * f / SR)
    glott = (np.mod(ph, 2 * np.pi) / np.pi - 1.0).astype(np.float32)
    f1, f2 = _FORMANTS[vowel]
    s = _band(glott, f1 * 0.6, f1 * 1.5) + 0.5 * _band(glott, f2 * 0.7, f2 * 1.3)
    s = s / max(1e-4, float(np.max(np.abs(s))))
    if rough:
        s = strain(s, rough, float(np.mean(f0)) / 2.0, rng)
    if breath:
        s = s * (1 - breath * 0.5) + _band(rng.standard_normal(n).astype(np.float32), 700, 4500) * breath * 0.5
    return s.astype(np.float32)


def _air(dur, lo, hi, rng, attack=0.04, release=0.08):
    """Breath: in or out."""
    n = max(8, int(SR * dur))
    return _band(rng.standard_normal(n).astype(np.float32), lo, hi) * _env(n, attack, release)


def _glide(a, b, dur, bend=1.0):
    n = max(8, int(SR * dur))
    return (a + (b - a) * np.linspace(0, 1, n, dtype=np.float32) ** bend).astype(np.float32)


def _gap(dur):
    return np.zeros(max(0, int(SR * dur)), np.float32)


def vocalise(kind, seed=0, pitch=1.0, female=False):
    """The sounds of a fight that aren't words: a scream, a groan, a man panting, coughing, sobbing, laughing
    too long afterwards.  Synthesised (a throat and a breath), never the same twice: the seed moves the length,
    the pitch and the shape."""
    rng = np.random.default_rng(seed % (2 ** 32))
    f0 = (205.0 if female else 122.0) * pitch * float(rng.uniform(0.93, 1.08))
    u = rng.uniform
    parts = []
    gain = 0.8
    if kind in ("scream", "shriek"):
        dur = u(0.7, 1.5) if kind == "scream" else u(0.45, 0.9)
        top = f0 * (u(2.5, 3.1) if kind == "scream" else u(3.3, 3.9))
        n = int(SR * dur)
        k = int(n * u(0.2, 0.4))
        f = np.concatenate([_glide(top * 0.72, top, k / SR, 0.6), _glide(top, top * u(0.62, 0.8), (n - k) / SR, 1.6)])
        x = _note(f, "a" if kind == "scream" else "e", rng, 0.12, u(0.25, 0.45), 0.02)
        x = np.tanh(x * 3.2) * _env(len(x), 0.03, u(0.12, 0.3))
        parts = [x]
        if kind == "scream" and u(0, 1) < 0.4:              # (and again, shorter, on what breath is left)
            f = _glide(top * 0.9, top * 0.6, u(0.3, 0.5), 1.4)
            y = _note(f, "a", rng, 0.15, 0.4, 0.02)
            parts += [_air(0.16, 900, 4200, rng) * 0.35, np.tanh(y * 3.0) * _env(len(y), 0.03, 0.15) * 0.8]
        gain = 0.95
    elif kind == "yell":
        dur = u(0.9, 1.7)
        top = f0 * u(1.9, 2.3)
        x = _note(_glide(top * 0.8, top, dur, 0.5), "a" if u(0, 1) < 0.6 else "o", rng, 0.08, u(0.12, 0.25), 0.012)
        ramp = np.linspace(0.55, 1.0, len(x), dtype=np.float32)
        parts = [np.tanh(x * 2.4) * ramp * _env(len(x), 0.06, 0.12)]
        gain = 0.9
    elif kind == "groan":
        dur = u(0.45, 1.0)
        x = _note(_glide(f0 * u(0.95, 1.1), f0 * u(0.68, 0.8), dur, 1.3), "o" if u(0, 1) < 0.5 else "u", rng,
                  0.2, u(0.25, 0.4), 0.01)
        parts = [x * _env(len(x), 0.05, dur * 0.5)]
        gain = 0.6
    elif kind == "moan":
        for i in range(int(rng.integers(1, 3))):
            dur = u(0.6, 1.2)
            x = _note(_glide(f0 * u(0.98, 1.08), f0 * u(0.8, 0.9), dur), "u", rng, 0.3, 0.1, 0.015)
            parts += [x * _env(len(x), 0.15, dur * 0.55), _gap(u(0.15, 0.35))]
        gain = 0.42
    elif kind == "whimper":
        for i in range(int(rng.integers(2, 5))):
            dur = u(0.16, 0.3)
            x = _note(_glide(f0 * u(1.7, 2.0), f0 * u(1.4, 1.6), dur), "m", rng, 0.25, 0.0, 0.05)
            parts += [x * _env(len(x), 0.04, 0.1), _gap(u(0.1, 0.22))]
        gain = 0.3
    elif kind == "gasp":
        parts = [_air(u(0.16, 0.28), 700, 4200, rng, attack=0.12, release=0.03)]
        if u(0, 1) < 0.5:
            x = _note(_glide(f0 * 1.5, f0 * 1.3, 0.07), "a", rng, 0.3)
            parts.append(x * _env(len(x), 0.01, 0.05) * 0.5)
        gain = 0.45
    elif kind == "grunt":
        dur = u(0.11, 0.22)
        x = _note(_glide(f0 * u(0.95, 1.15), f0 * u(0.7, 0.8), dur), "u" if u(0, 1) < 0.5 else "a", rng, 0.1, 0.25)
        parts = [x * _env(len(x), 0.008, dur * 0.6), _air(0.08, 500, 2500, rng) * 0.3]
        gain = 0.6
    elif kind == "pant":
        for i in range(int(rng.integers(3, 6))):
            parts += [_air(u(0.18, 0.26), 400, 2600, rng, 0.03, 0.12), _gap(u(0.04, 0.09)),
                      _air(u(0.13, 0.19), 900, 4200, rng, 0.08, 0.03) * 0.6, _gap(u(0.03, 0.08))]
        gain = 0.4
    elif kind == "cough":
        for i in range(int(rng.integers(2, 5))):
            burst = _air(u(0.05, 0.09), 250, 3600, rng, 0.004, 0.05)
            x = _note(_glide(f0 * u(1.0, 1.25), f0 * 0.8, u(0.05, 0.09)), "a", rng, 0.3, 0.3)
            parts += [burst, x * _env(len(x), 0.005, 0.05) * 0.6, _gap(u(0.1, 0.24))]
        gain = 0.6
    elif kind == "retch":
        for i in range(int(rng.integers(1, 3))):
            dur = u(0.25, 0.42)
            x = _note(_glide(f0 * 0.8, f0 * 0.6, dur), "o", rng, 0.25, 0.6)
            parts += [x * _env(len(x), 0.03, 0.12), _air(0.12, 200, 1400, rng) * 0.5, _gap(u(0.15, 0.3))]
        gain = 0.5
    elif kind == "sob":
        for i in range(int(rng.integers(3, 6))):
            dur = u(0.12, 0.2)
            x = _note(_glide(f0 * u(1.4, 1.7), f0 * u(1.1, 1.25), dur), "u" if i % 2 else "a", rng, 0.3, 0.1, 0.06)
            parts += [_air(u(0.07, 0.12), 900, 4000, rng, 0.05, 0.02) * 0.5, x * _env(len(x), 0.02, 0.08),
                      _gap(u(0.06, 0.2))]
        gain = 0.38
    elif kind == "laugh":
        n = int(rng.integers(5, 10))
        for i in range(n):
            up = 1.5 + 0.5 * np.sin(np.pi * i / n) + (0.25 if u(0, 1) < 0.2 else 0)    # (it cracks upward now and then)
            dur = u(0.07, 0.11)
            x = _note(_glide(f0 * up, f0 * up * 0.9, dur), "a", rng, 0.25, 0.1, 0.03)
            parts += [_air(0.03, 800, 4000, rng, 0.01, 0.01) * 0.5, x * _env(len(x), 0.01, 0.05),
                      _gap(u(0.04, 0.09) * (1 + i / n))]
        gain = 0.5
    elif kind == "rattle":
        dur = u(0.9, 1.4)
        n = int(SR * dur)
        t = np.arange(n, dtype=np.float32) / SR
        x = _band(rng.standard_normal(n).astype(np.float32), 150, 1300)
        bub = 0.5 + 0.5 * np.sign(np.sin(2 * np.pi * u(17, 26) * t * (1 + 0.2 * np.sin(2 * np.pi * 1.3 * t))))
        y = _note(_glide(f0 * 0.62, f0 * 0.5, dur), "u", rng, 0.4, 0.5) * 0.35
        parts = [(x * bub.astype(np.float32) + y[:n]) * _env(n, 0.1, dur * 0.7)]
        gain = 0.32
    elif kind in ("hum", "whistle"):
        steps = (0, 2, 4, 7, 9, 7, 4, 2, 0, -3)
        k = int(rng.integers(0, 5))
        for i in range(int(rng.integers(4, 7))):
            semi = steps[(k + i) % len(steps)]
            dur = u(0.24, 0.42)
            if kind == "hum":
                x = _note(np.full(int(SR * dur), f0 * 2 ** (semi / 12), np.float32), "m", rng, 0.05, 0.0, 0.01)
            else:
                t = np.arange(int(SR * dur), dtype=np.float32) / SR
                x = np.sin(2 * np.pi * 1400 * 2 ** (semi / 12) * t * (1 + 0.004 * np.sin(2 * np.pi * 5.5 * t)))
                x = (x + _band(rng.standard_normal(len(t)).astype(np.float32), 1200, 3000) * 0.1).astype(np.float32)
            parts += [x * _env(len(x), 0.05, 0.1), _gap(u(0.02, 0.06))]
        gain = 0.26
    else:
        return vocalise("groan", seed, pitch, female)
    x = np.concatenate([p.astype(np.float32) for p in parts])
    peak = float(np.max(np.abs(x))) if len(x) else 0.0
    return (x / max(1e-4, peak) * gain).astype(np.float32)


def babble(text, rng, pitch=1.0, female=False):
    """No synthesiser: formant-synthesised shouting with the rhythm of the line."""
    vowels = [c for c in unicodedata.normalize("NFKD", text.lower()) if c in "aeiouy"]
    n = max(1, min(14, len(vowels)))
    f0 = (185.0 if female else 118.0) * pitch
    formants = {"a": (800, 1250), "e": (500, 1900), "i": (320, 2300), "o": (520, 950), "u": (350, 800),
                "y": (330, 2000)}
    out = []
    for k in range(n):
        v = vowels[k] if k < len(vowels) else "a"
        dur = rng.uniform(0.09, 0.16) * (1.8 if k == n - 1 else 1.0)
        m = int(SR * dur)
        t = np.arange(m) / SR
        f = f0 * (1.15 - 0.25 * k / n) * (1 + 0.02 * np.sin(2 * np.pi * 5 * t))
        ph = np.cumsum(2 * np.pi * f / SR)
        glott = (np.mod(ph, 2 * np.pi) / np.pi - 1.0).astype(np.float32)
        f1, f2 = formants[v]
        s = _band(glott, f1 * 0.6, f1 * 1.5) + 0.5 * _band(glott, f2 * 0.7, f2 * 1.3)
        env = np.minimum(1, t / 0.015) * np.minimum(1, (dur - t) / 0.03)
        cons = _band(rng.standard_normal(int(SR * 0.025)).astype(np.float32), 2500, 7000) * 0.3
        out += [cons, (s * env).astype(np.float32)]
    return np.concatenate(out).astype(np.float32)


# ====================================================================== the voice bank

class Speaker:
    __slots__ = ("voice", "pbas", "pitch", "female", "locale", "rough", "tilt")

    def __init__(self, voice, pbas, pitch, female, locale, rough=0.0, tilt=0.0):
        self.voice = voice
        self.pbas = pbas
        self.pitch = pitch
        self.female = female
        self.locale = locale
        self.rough = rough           # gravel in the voice (0 for most men)
        self.tilt = tilt             # darker (-) or brighter (+) than the model's voice


def character(sid):
    """The grain of one man's voice, the same every time he speaks: (gravel, brightness)."""
    h = int(hashlib.md5(f"grain:{sid}".encode()).hexdigest()[:8], 16)
    rough = 0.0 if h % 5 < 3 else 0.12 + (h >> 4) % 100 / 100 * 0.2
    tilt = ((h >> 12) % 200 - 100) / 100 * 0.45
    return round(rough, 2), round(tilt, 2)


def grain(x, rough, tilt, seed=0):
    """One man's voice out of the model's: a little gravel, a darker or a brighter mouth."""
    if len(x) < 64:
        return x
    if tilt:
        x = x + _band(x, 1500, None) * tilt * (1.2 if tilt > 0 else 0.55)
    if rough:
        x = strain(x, rough, 34.0 + seed % 13, np.random.default_rng(seed))
    return (x / max(1.0, float(np.max(np.abs(x))))).astype(np.float32)


class VoiceBank:
    """Renders lines in the background; hands back processed clips once they're ready."""

    MAX_CLIPS = 260
    MAX_READY = 600
    WORKERS = 3

    def __init__(self, engine="neural"):
        self.synth = find_synth()                  # the system synthesiser: instant, always there, robotic
        from . import neural_voice as NV
        self.neural = NV.Piper() if NV.available() else None
        self.engine = engine                       # "neural" (Piper, where it has the language) or "system"
        self._neural_checked = {}
        self.jobs: queue.PriorityQueue = queue.PriorityQueue()
        self._seq = 0
        self.ready: dict = {}          # render key -> mono float32 at SR (clean, unprocessed)
        self.failed: set = set()
        self.queued: set = set()
        self.urgent: set = set()      # live lines promoted ahead of background warming
        self.live = 0                 # live lines waiting on the synthesiser (bounded: see request)
        self.vocq: set = set()        # wordless sounds being made
        self.rendering: set = set()
        self.clips: dict = {}          # (render key, pitch, style) -> processed clip
        self.lock = threading.Lock()
        self.rng = np.random.default_rng(11)
        self._pools = {}
        os.makedirs(CACHE_DIR, exist_ok=True)
        self.threads = [threading.Thread(target=self._work, daemon=True) for _ in range(self.WORKERS)]
        for t in self.threads:
            t.start()

    @property
    def available(self):
        return self.synth.name != "none" or self.neural is not None

    def set_engine(self, engine):
        if engine != self.engine:
            self.engine = engine
            self._neural_checked = {}

    def _neural_voices(self, loc, female):
        """Piper's voices for a language, if it's the chosen engine and the model's here (a missing model is
        fetched in the background; the system voice speaks meanwhile).  Rechecked every half-minute."""
        if self.engine != "neural" or self.neural is None:
            return []
        import time as _t
        key = (loc, female)
        c = self._neural_checked.get(key)
        if c is not None and _t.time() - c[0] < (120 if c[1] else 30):
            return c[1]
        try:
            vs = self.neural.voices(loc, female)
        except Exception:
            vs = []
        self._neural_checked[key] = (_t.time(), vs)
        return vs

    # ---------------------------------------------------------------- speakers
    def speaker(self, nation, sid, female=False, role=""):
        loc = LOCALE.get(nation, "en_US")
        nv = self._neural_voices(loc, female)
        if nv:
            # a voice of his own from the many-speaker model; a little pitch either way besides
            h = int(hashlib.md5(str(sid).encode()).hexdigest()[:8], 16)
            pitch = 0.96 + (h % 1000) / 1000 * 0.08
            if role == "volkssturm":
                pitch *= 0.95
            return Speaker(nv[h % len(nv)], 0, pitch, female, loc, *character(sid))
        pool = self._pools.get(loc)
        if pool is None:
            male, fem = self.synth.voices(loc)
            pool = self._pools[loc] = (male, fem)
        male, fem = pool
        h = int(hashlib.md5(str(sid).encode()).hexdigest()[:8], 16)
        pitch = 0.93 + (h % 1000) / 1000 * 0.15
        if female:
            if fem:
                return Speaker(fem[h % min(2, len(fem))], 0, pitch, True, loc, *character(sid))
            if male:
                return Speaker(male[0], 70, pitch, True, loc, *character(sid))
        else:
            if role == "volkssturm":
                old = [v for v in male if v.startswith("Grandpa")]
                if old:
                    return Speaker(old[0], 0, pitch * 0.97, False, loc, *character(sid))
            usable = [v for v in male if not v.startswith("Grandpa")] or male
            if usable:
                return Speaker(usable[h % min(2, len(usable))], 0, pitch, False, loc, *character(sid))
            if fem:
                return Speaker(fem[0], MALE_PBAS + h % 6, pitch, False, loc, *character(sid))
        return Speaker(None, 0, pitch, female, loc, *character(sid))

    def voice_set(self, nation):
        """One speaker for each distinct voice this army's men can have (for warming the cache) - a few of them,
        with a many-voiced neural model (the rest are rendered as they're first heard, in a fraction of a second)."""
        seen = {}
        for sid in range(40):
            for fem in (False,):
                s = self.speaker(nation, sid, fem)
                if s is not None:
                    seen.setdefault((s.voice, s.pbas), s)
        out = [v for v in seen.values() if v is not None]
        return out[:3] if out and (out[0].voice or "").startswith("piper:") else out

    # ---------------------------------------------------------------- rendering
    def _key(self, spk, text, rate, accent=None):
        eng = "piper" if (spk.voice or "").startswith("piper:") else self.synth.name
        tail = f"|en>{accent}" if accent else ""
        return hashlib.sha1(f"{eng}|{spk.voice}|{spk.pbas}|{rate}|{text}{tail}".encode()).hexdigest()[:20]

    MAX_LIVE = 24                    # live lines the synthesiser may owe: beyond it, idle talk isn't asked for

    def vocal(self, spk, kind, n=0):
        """A sound that isn't a word (voice.vocalise): made off the game's thread, then kept."""
        key = ("voc", kind, n % 6, round(spk.pitch, 2), spk.female)
        clip = self.clips.get(key)
        if clip is not None:
            return clip
        with self.lock:
            if key not in self.vocq:
                self.vocq.add(key)
                self._seq += 1
                self.jobs.put((0, -self._seq, (key, None, kind, 0, 0, "__voc")))
        return None

    def request(self, spk, line, style="shout", warm=False, emotion=None, english=False, idle=False):
        """Ask for a line.  Returns a processed clip if it's ready, else queues it and returns None.

        idle: talk that can be missed.  When the synthesiser is behind, it isn't queued at all: an order
        or a shout near you is never waiting behind somebody's remark about the rain."""
        from .prosody import STYLES, shape
        delivery = emotion or style
        acoustic = "radio" if style == "radio" else "scream" if delivery in ("scream", "pain") else \
            "shout" if delivery in ("shout", "panic", "urgent", "yell", "hoarse") else "talk"

        def gibberish():
            """The rhythm of the line without its words: no synthesiser, or one that couldn't say it."""
            if not any(c.isalpha() for c in line):
                return None                         # (a pause, a row of dots: nothing to mouth)
            key = ("babble", line, round(spk.pitch, 2), spk.female, style, delivery)
            clip = self.clips.get(key)
            if clip is None:
                rng = np.random.default_rng(abs(hash(key)) % (2 ** 32))
                clip = shape(process(babble(line, rng, spk.pitch, spk.female), acoustic, rng), delivery, SR)
                self._store(key, clip)
            return clip

        if spk.voice is None:
            return gibberish()
        # English from a man whose language isn't (Options: your side speaks English): his own voice reads it
        accent = spk.locale[:2] if english and not spk.locale.startswith("en") else None
        text = line if accent else native(line, spk.locale)
        if not text:
            return None if warm else gibberish()    # (words the synthesiser has no script for: the rhythm of them)
        rate = STYLES.get(delivery, STYLES["talk"]).rate
        rk = self._key(spk, text, rate, accent)
        ck = ("expressive-v2", rk, round(spk.pitch, 2), style, delivery, spk.rough, spk.tilt)
        clip = self.clips.get(ck)
        if clip is not None:
            return clip
        with self.lock:
            raw = self.ready.get(rk)
            lost = raw is None and rk in self.failed
            if raw is None and not lost:
                if rk not in self.queued or not warm and rk not in self.urgent:
                    if not warm and idle and self.live >= self.MAX_LIVE:
                        return None                 # (behind already: this one is let go rather than queued)
                    self.queued.add(rk)
                    if not warm:
                        self.urgent.add(rk)
                        self.live += 1
                    self._seq += 1
                    # live lines newest first: one that has gone stale waiting sinks, and is rendered for the
                    # cache when there's nothing better to do; warming comes after everything live
                    order = (2, self._seq) if warm else (1 if idle else 0, -self._seq)
                    self.jobs.put((*order, (rk, spk.voice, text, rate, spk.pbas, accent)))
                return None
        if lost or raw is None:
            return None if warm else gibberish()    # (the render failed: he is heard all the same, if not understood)
        x, sr = raw
        seed = int(hashlib.sha1(str(ck).encode()).hexdigest()[:8], 16)
        clean = grain(_resample(x, sr, SR, spk.pitch), spk.rough, spk.tilt, seed)
        if delivery == "hoarse":
            clean = strain(clean, 0.3, 41.0, np.random.default_rng(seed))
        clip = shape(process(clean, acoustic, np.random.default_rng(seed)), delivery, SR, seed)
        self._store(ck, clip)
        return clip

    def warm(self, spk, lines, style="shout"):
        for ln in lines:
            self.request(spk, ln, style, warm=True)

    def pending(self):
        return self.jobs.qsize()

    def _store(self, key, clip):
        if len(self.clips) > self.MAX_CLIPS:
            for k in list(self.clips)[: self.MAX_CLIPS // 4]:
                del self.clips[k]
        self.clips[key] = clip

    def _work(self):
        while True:
            _, _, (rk, voice, text, rate, pbas, accent) = self.jobs.get()
            if accent == "__voc":
                try:
                    _v, kind, n, pitch, female = rk
                    seed = int(hashlib.sha1(str(rk).encode()).hexdigest()[:8], 16)
                    self._store(rk, vocalise(kind, seed, pitch, female))
                except Exception:
                    pass
                with self.lock:
                    self.vocq.discard(rk)
                continue
            with self.lock:
                if rk not in self.queued or rk in self.rendering:
                    continue                 # a promoted live request already completed this warm job
                self.rendering.add(rk)
            try:
                self._job(rk, voice, text, rate, pbas, accent)
            except Exception:
                # (a full disk or a vanished cache folder mustn't kill the worker - and with it every voice)
                with self.lock:
                    self.queued.discard(rk)
                    if rk in self.urgent:
                        self.urgent.discard(rk)
                        self.live = max(0, self.live - 1)
                    self.failed.add(rk)
            finally:
                with self.lock:
                    self.rendering.discard(rk)

    def _job(self, rk, voice, text, rate, pbas, accent=None):
        path = os.path.join(CACHE_DIR, rk + ".wav")
        ok = os.path.exists(path) and os.path.getsize(path) > 1000
        if not ok:
            os.makedirs(CACHE_DIR, exist_ok=True)
            fd, tmp = tempfile.mkstemp(suffix=".wav", dir=CACHE_DIR)
            os.close(fd)
            eng = self.neural if (voice or "").startswith("piper:") and self.neural is not None else self.synth
            ok = eng.render(voice, text, rate, pbas, tmp, accent) if accent and eng is self.neural else \
                eng.render(voice, text, rate, pbas, tmp)
            if ok:
                os.replace(tmp, path)
            else:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
        raw = None
        if ok:
            try:
                x, sr = _load_wav(path)
                x = _trim(x)
                raw = (x, sr) if len(x) else None
            except Exception:
                raw = None
        with self.lock:
            self.queued.discard(rk)
            if rk in self.urgent:
                self.urgent.discard(rk)
                self.live = max(0, self.live - 1)
            if raw is not None:
                if len(self.ready) > self.MAX_READY:
                    for k in list(self.ready)[: self.MAX_READY // 4]:
                        del self.ready[k]       # still on disk: comes back on the next request
                self.ready[rk] = raw
            else:
                self.failed.add(rk)

