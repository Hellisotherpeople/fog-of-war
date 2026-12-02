"""Every body its own: how tall, how heavy, how strong.

Drawn once for each person and kept on them as a.physique, a plain dict:

    height    cm
    mass      kg
    strength  the whole body, 1.0 an average man of the same army that year
    upper     arms, shoulders and back (what a rifle butt, a bayonet and a bucking gun ask for)
    lower     legs and hips (what a load and a march ask for)
    carry     kg carried before the load starts to tell (derived from the others: see carry_of)

The dice are the person's own (seeded like people.life), so making an army takes nothing from the battle's.

The figures are the 1940s': conscripts a head shorter and a stone lighter than their grandsons, by army;
women about seven in a hundred shorter and a sixth lighter than the men of the same country, with about
58% of their strength in the arms and shoulders and 70% in the legs on average - and a spread wide enough
that the two overlap: a tall strong woman carries more than a small man, and the model says so.

What follows from a body is small and all of it is here: the load that slows you (Actor.encumbrance) and
the load you can't sprint under (pace.allowed), the weight behind a blow (melee), how hard a casualty is
to drag (actions.move), and how far a gun climbs between shots (combat.recoil_per_round).  Nothing
follows from the sex itself: not the aim, not the nerve, not the wounds a body can take.
"""
from __future__ import annotations

import math
import random
import zlib
from typing import TypedDict


class Physique(TypedDict):
    height: float
    mass: float
    strength: float
    upper: float
    lower: float
    carry: float

# the men a 1940s army measured at the depot: mean height (cm) and weight (kg)
MEN = {"usa": (173, 68), "canada": (172, 67), "australia": (172, 67), "newzealand": (172, 67), "uk": (171, 65),
       "germany": (172, 67), "finland": (171, 66), "ussr": (168, 63), "poland": (168, 63), "france": (168, 63),
       "hungary": (168, 63), "romania": (167, 62), "italy": (167, 62), "india": (165, 57), "china": (164, 55),
       "japan": (161, 54)}
MAN = (169, 64)
WOMAN_HEIGHT, WOMAN_MASS = 0.93, 0.84         # of the men of her own country
WOMAN_UPPER, WOMAN_LOWER = 0.58, 0.70         # of a man's strength, on average
HEIGHT_SD = (6.5, 6.0)                        # cm: men, women
BUILD_SD = 0.09                               # how far weight strays from what the height would give
STRONG = 1.22                                 # the 'strong back' trait: well up the same curve
CARRY = 26.0                                  # kg an average man carries before it slows him
SPRINT = 32.0 / 26.0                          # and how much more before he can't sprint at all
AVERAGE = dict(height=MAN[0], mass=float(MAN[1]), strength=1.0, upper=1.0, lower=1.0, carry=CARRY)


def carry_of(lower: float, mass: float, ref: float) -> float:
    """What the legs and the frame will bear: half of it anyone's, the rest strength and size."""
    return max(18.0, min(34.0, CARRY * (0.50 + 0.30 * lower + 0.20 * mass / ref)))


def draw(a) -> dict:
    """This person's body (the same every time it's asked of the same person)."""
    rng = random.Random(zlib.crc32(f"{a.id}:{a.name}:{a.nation}:body".encode()))
    female = bool(getattr(a, "female", False))
    h0, m0 = MEN.get(a.nation, MAN)
    ref = m0                                   # (the men of the same army are the measure)
    if female:
        h0, m0 = h0 * WOMAN_HEIGHT, m0 * WOMAN_MASS
    height = max(142.0, min(203.0, rng.gauss(h0, HEIGHT_SD[female])))
    mass = m0 * (height / h0) ** 2 * math.exp(rng.gauss(0.0, BUILD_SD))
    mass = max(38.0, min(115.0, mass))
    size = math.sqrt(mass / m0)                # a bigger frame is a stronger one, but not in proportion
    g, u, lo = rng.gauss(0.0, 1.0), rng.gauss(0.0, 1.0), rng.gauss(0.0, 1.0)
    upper = (WOMAN_UPPER if female else 1.0) * size * math.exp(0.11 * g + 0.08 * u)
    lower = (WOMAN_LOWER if female else 1.0) * size * math.exp(0.10 * g + 0.07 * lo)
    if "strong" in (getattr(a, "traits", None) or ()):
        upper *= STRONG
        lower *= STRONG
    upper, lower = max(0.3, min(1.9, upper)), max(0.3, min(1.9, lower))
    return dict(height=int(round(height)), mass=round(mass, 1), strength=round((upper + lower) / 2, 2),
                upper=round(upper, 2), lower=round(lower, 2), carry=round(carry_of(lower, mass, ref), 1))


def of(a) -> dict:
    """His body (anything that isn't a person - a test's stand-in - is an average man)."""
    ph = getattr(a, "physique", None)
    return ph if ph else AVERAGE


def settle(a) -> dict:
    """Draw it again: the creator has just made him strong, or made him a woman."""
    d = getattr(a, "__dict__", None)
    if d is not None:
        d.pop("physique", None)
        d.pop("_spd", None)
    return of(a)


# ---------------------------------------------------------------- what the systems do with it
def carry(a) -> float:
    """Kilograms before the load slows him."""
    return of(a)["carry"]


def sprint_limit(a) -> float:
    """Kilograms past which nobody sprints."""
    return of(a)["carry"] * SPRINT


def blow(a) -> float:
    """On the weight behind a blow or a grip: nothing for an average man, +0.15 for a strong one."""
    return 0.5 * (of(a)["upper"] - 1.0)


def recoil_mult(a) -> float:
    """On how far the muzzle climbs between shots: shoulders and weight hold a gun down (0.9 a strong man).
    The first shot of any string is nobody's but the eye's and the training's."""
    ph = of(a)
    ref = MEN.get(getattr(a, "nation", ""), MAN)[1]
    return max(0.82, min(1.2, 1.0 - 0.40 * (ph["upper"] - 1.0) - 0.15 * (ph["mass"] / ref - 1.0)))


def haul(a, burden) -> float:
    """On the time and the breath it takes to drag someone: 1.0 an average man dragging another."""
    ph, load = of(a), of(burden)
    ref = MEN.get(getattr(a, "nation", ""), MAN)[1]
    return max(0.8, min(1.5, ((load["mass"] / ref) / max(0.4, ph["strength"])) ** 0.7))


def build(a) -> str:
    """A word for the look of him."""
    ph = of(a)
    s = ph["strength"] / (WOMAN_UPPER + WOMAN_LOWER) * 2 if getattr(a, "female", False) else ph["strength"]
    return "powerfully built" if s > 1.25 else "strongly built" if s > 1.1 else "slight" if s < 0.82 else \
        "wiry" if s < 0.92 else "of ordinary build"


def describe(a) -> str:
    """'172 cm, 66 kg, of ordinary build'"""
    ph = of(a)
    return f"{ph['height']} cm, {ph['mass']:.0f} kg, {build(a)}"
