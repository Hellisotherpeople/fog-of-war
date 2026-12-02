"""Template classes for data-driven content (items, vehicles, aircraft, artillery)."""
from __future__ import annotations

from typing import Any


class Template:
    """A bag of attributes with class-level defaults.

    Templates are immutable by convention and looked up by id so that game
    state only stores ids (keeps saves small and pickle friendly).
    """
    _defaults: dict[str, Any] = {}
    id: str
    name: str

    def __init__(self, id: str, name: str, **kw: Any):
        self.id = id
        self.name = name
        for k, v in self._defaults.items():
            setattr(self, k, v() if callable(v) and not isinstance(v, type) else v)
        for k, v in kw.items():
            setattr(self, k, v)
        yrs = getattr(self, "years", None)
        if isinstance(yrs, tuple) and len(yrs) == 2 and isinstance(yrs[1], int) and yrs[1] < 1950:
            self.years = (yrs[0], yrs[1] + 0.999)

    def get(self, key: str, default: Any = None) -> Any:
        return getattr(self, key, default)

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.id}>"


class ItemType(Template):
    kind: str
    weight: float
    volume: float
    glyph: str
    color: tuple[int, int, int]
    desc: str
    nations: tuple[str, ...]
    years: tuple[float, float]
    freq: float
    cat: str
    cal: str | None
    mag: int
    dmg: int
    disp: float
    rng: int
    modes: tuple[str, ...]
    burst: int
    shot_cost: int
    burst_cost: int
    reload_cost: int
    jam: float
    heat: int
    pen: int
    hands: int
    deploy: bool
    scope: bool
    pellets: int
    sound: str
    loud: int
    feed: str
    bayonet: int
    blast: int
    blast_r: int
    frags: int
    frag_dmg: int
    min_rng: int
    backblast: bool
    gtype: str
    fuse: int
    dud: float
    throw: int
    smoke: int
    fire: int
    charge: str
    launch: bool
    cost: int
    stack: int
    med: str
    power: float
    tool: str
    slot: str
    prot_bullet: float
    prot_frag: float
    warmth: int
    uses: int
    # Optional specialized fields set on some items (containers, mags, uniforms)
    camo: dict[str, Any]
    compat: list[str]
    fold: tuple[int, int]
    grids: tuple[Any, ...]
    magtype: str
    round_weight: float
    size: tuple[int, int]
    stack_max: int
    stripper: str
    waterproof: bool

    _defaults = dict(
        kind="misc", weight=0.2, volume=0.2, glyph="?", color=(200, 200, 200), desc="",
        # availability
        nations=(), years=(1900.0, 1950.0), freq=10, cat="",
        # firearms
        cal=None, mag=0, dmg=0, disp=1.0, rng=30, modes=("single",), burst=1,
        shot_cost=100, burst_cost=100, reload_cost=200, jam=0.002, heat=0, pen=0,
        hands=2, deploy=False, scope=False, pellets=1, sound="gunshot", loud=70,
        feed="mag", bayonet=0,
        # launchers / explosives / grenades
        blast=0, blast_r=0, frags=0, frag_dmg=0, min_rng=0, backblast=False,
        gtype="", fuse=0, dud=0.0, throw=0, smoke=0, fire=0, charge="", launch=False,
        # melee
        cost=100,
        # stacking
        stack=1,
        # medical / tool / armor
        med="", power=0, tool="", slot="", prot_bullet=0.0, prot_frag=0.0, warmth=0,
        # consumables
        uses=1,
    )

    @property
    def is_gun(self) -> bool:
        return self.kind == "gun"

    @property
    def stackable(self) -> bool:
        return self.kind in ("ammo",) or self.stack > 1


class VehicleType(Template):
    vtype: str
    nations: tuple[str, ...]
    years: tuple[float, float]
    armor: tuple[int, int, int, int]
    hp: int
    speed: int
    offroad: float
    crush: int
    crew: int
    seats: int
    main: str | None
    mgs: tuple[Any, ...]
    ap: int
    he: int
    open_top: bool
    water: str
    glyph: str
    freq: int
    static: bool
    aa: bool
    desc: str
    turret: bool
    sound: str
    smoke: int
    # Optional fields set on some vehicles
    fuel_use: float
    loaders: int
    size: tuple[int, int]
    supply_load: int

    _defaults = dict(
        vtype="tank", nations=(), years=(1900.0, 1950.0), armor=(10, 10, 10, 5), hp=100,
        speed=100, offroad=1.5, crush=0, crew=4, seats=0, main=None, mgs=(), ap=0, he=0,
        open_top=False, water="land", glyph="T", freq=10, static=False, aa=False,
        desc="", turret=True, sound="engine", smoke=0,
    )


class GunMount(Template):
    """A vehicle / emplacement main gun."""
    cal_mm: int
    ap_pen: int
    ap_dmg: int
    he_power: int
    he_radius: int
    he_frags: int
    rng: int
    disp: float
    reload_cost: int
    flame: bool
    sound: str
    aa: bool

    _defaults = dict(
        cal_mm=75, ap_pen=80, ap_dmg=260, he_power=140, he_radius=3, he_frags=40,
        rng=90, disp=0.35, reload_cost=500, flame=False, sound="cannon", aa=False,
    )


class AircraftType(Template):
    role: str
    nations: tuple[str, ...]
    years: tuple[float, float]
    speed: int
    hp: int
    guns: tuple[Any, ...]
    bombs: tuple[Any, ...]
    rockets: tuple[Any, ...]
    glyph: str
    sound: str
    siren: bool
    night: bool
    freq: int
    cannon_pen: int
    # Optional fields on transport/recon aircraft
    cargo: int
    patrol: bool
    radar: bool

    _defaults = dict(
        role="fighter", nations=(), years=(1900.0, 1950.0), speed=6, hp=60,
        guns=((10, 45, 10),), bombs=(), rockets=(), glyph="^", sound="aircraft engines",
        siren=False, night=False, freq=10, cannon_pen=0,
    )


class BatteryType(Template):
    nations: tuple[str, ...]
    years: tuple[float, float]
    power: int
    radius: int
    frags: int
    salvo: int
    spread: int
    delay: int
    rocket: bool
    sound: str
    freq: int
    naval: bool
    cal: str

    _defaults = dict(
        nations=(), years=(1900.0, 1950.0), power=200, radius=4, frags=60, salvo=8,
        spread=6, delay=40, rocket=False, sound="the shriek of incoming shells",
        freq=10, naval=False, cal="105mm",
    )
