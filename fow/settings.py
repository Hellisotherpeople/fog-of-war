"""Persistent user settings (~/.fogofwar/settings.json)."""
from __future__ import annotations

import json
import os

SETTINGS_DIR = os.environ.get("FOW_HOME") or os.path.join(os.path.expanduser("~"), ".fogofwar")
SETTINGS_PATH = os.path.join(SETTINGS_DIR, "settings.json")

DEFAULTS = {
    "sprites": True,          # graphical tiles on the battlefield (F2; kept synced with display_mode)
    "display_mode": "sprites", # sprites / counters / ascii (F2 cycles)
    "sound": True,            # audio (F3)
    "volume": 0.8,
    "ambience": True,
    "voices": True,           # soldiers' shouts and radio traffic, spoken
    "speech_captions": False, # extra UI captions; visible soldiers still have speech bubbles
    "battle_voices": "full",  # the screams and the sounds that aren't words: full / fewer / off (spoken lines stay)
    "voice_engine": "neural", # "neural" (Piper: natural, local; needs piper-tts) or "system" (say / espeak: instant)
    "font": "ttf",            # "ttf" (DejaVu Sans Mono, crisp at any size) or "bitmap"
    "font_scale": 1.0,        # >1 bigger text (fewer columns fit, window grows)
    "zoom": 1.4,              # sprite size relative to a text row (mouse wheel / + -)
    "zoom_ascii": 1.0,        # ASCII map cell size relative to a text cell
    "show_numbers": False,    # hit chances as numbers instead of words
    "pictures": True,         # the kit, the body, the watch... drawn in the interface (icons.py), not only named
    "tell": "both",           # what a look shows, in the words/pictures balance: both / pictures / words
    "tell_dwell": 1.1,        # seconds a look rests before the words come (with "both")
    "anim_speed": "fast",     # fast / normal / slow / very slow: how long shots and blasts stay on screen
    "auto_center": True,      # the view glides back to you whenever you move
    "edge_scroll": False,     # the mouse at the edge of the battlefield scrolls it
    "shake": True,            # the view jolts when shells land close
    "bright_shots": True,
    "widescreen_view": True,  # expand the battlefield map to fill wide windows instead of letterboxing
    "tactical_cues": True,    # diegetic incoming-fire arcs, vehicle hull/turret cues, and lower-floor ghosting
    "colorsafe": False,       # recolour red/green meaning toward amber/blue for colour blindness
    "high_contrast": False,   # lift text to white, crush backgrounds
    "reduce_motion": False,   # shorter effects and no red flash
    "animation": "full",      # full / reduced / off: the battlefield in motion between turns (anim.py)
    "screen_reader": False,   # narrate messages and screen changes to stdout
    "message_pause": 1.0,     # how long messages stay before fading (0.5..3)
    # tracer streaks, muzzle stars and impact crosses: easier to read a firefight
    "safe_mode": True,        # stop and warn before a step while the enemy's in sight or you're under fire
    "target_sort": "threat",  # threat / closest / easiest / wounded / officers / vehicles: how f/Tab sorts targets
    "target_los_first": True, # always rank targets with a clear line of fire ahead of obstructed ones
    "target_ignore_downed": True,  # rank active fighters ahead of already-downed enemies
    "fast_quiet": True,       # walking, autopilot: with no enemy in sight, simulate as fast as the machine can
    "autopilot_narrate": True,  # autopilot says why it's doing each job, like an instructor
    "realtime": False,        # F6: idle time advances on the same clock as actions and everyone else
    "realtime_pace": "deliberate",  # normal 1:1, deliberate 1:2, slow 1:4 (game seconds : wall seconds)
    "going": False,           # X: the ground tinted by the going (red: no way through; amber: slow)
    "danger": False,          # X: the ground tinted by the danger (amber: he may see you; red: under his guns)
    "cover": False,           # X: the ground tinted by what it gives a man (green: cover from fire; pale: only from view)
    "seen_intro": False,      # the menu has pointed a new player at the drill
    "hints": True,            # a line under your orders with the keys for what's beside you
    "keymap": {},             # action -> key overrides (fow/keybinds.py; Options > Rebind keys)
    # the sound mixer (each 0..1, on top of the master volume)
    "vol_weapons": 0.9,       # gunfire, shells, explosions, ricochets
    "vol_ambience": 0.45,     # the distant battle, wind and rain
    "vol_voices": 0.9,        # shouts, orders, the radio
    "vol_effects": 0.8,       # footsteps, engines, doors, digging, the ringing in your ears
    "vol_ui": 0.6,            # clicks and rustles of the interface
    "vol_music": 0.55,        # the music (on top of the master volume)
    "music": "all",           # all: title, briefings and the quiet hours in play; title: menus only; off
    "sound_pack": "cinema",   # cinema: recorded weapons and war sounds (assets/sounds); synth: all synthesised
    "translate": "own",       # all foreign speech shown in English beside the original and spoken in English
    "translate_own": False,   # (old saves) your side only
    "sound_log": "all",       # which sounds are written in the message log: all / near / off
    "battlefield": "large",   # for new games: standard / large / huge (see game.BATTLEFIELDS)
    "reality_radius": 240,    # player-centered tactical radius, in tiles (new games)
    "preload": "off",         # off / startup / everything: warm sprites, fonts and pictures in RAM at start
    "autosave": True,         # save every few minutes of real time as well as on quitting
    "minimap": False,         # the minimap is open when a game starts
    "command_view": False,    # F8: the trace - every order, its area and its fire over the ground
    # when you die (succession.py): off - the end; on - carry on as someone else; choose - pick who
    "succession": "off",
    "succession_rule": "squad",   # squad / unit / nearest / role / rank / random / killer
    "succession_side": "own",     # own / any
    "succession_lives": 0,        # 0: no limit
    # ---- the war's own settings
    "difficulty": "veteran",      # recruit / veteran / realistic / custom (new games)
    "difficulty_custom": {},      # the custom preset's four numbers
    "ironman": False,             # new games: one life, one save, no fallback
    # ---- advanced (behind the unlock warning: these can break a run or a save)
    "unlocked": False,            # show the experimental settings at all
    "autosave_minutes": 5,        # how often the world is written down
    "save_compression": 1,        # gzip level: 0 fastest, 9 smallest
    "stream_margin": 64,          # tiles of world kept ready past the active radius
    "build_speed": 1.0,           # digging and engineer work multiplier
    "god_mode": False,            # you don't die
    "reveal_map": False,          # the ground, explored
    "show_fps": False,            # frame time in the corner
    "log_level": "normal",        # quiet / normal / loud (message volume and debug lines)
    "sim_scale": 1,               # additional troop-density multiplier on top of the battlefield size
}
ANIM_SPEEDS = ("fast", "normal", "slow", "very slow")
ANIM_FRAME = {"fast": 0.035, "normal": 0.07, "slow": 0.16, "very slow": 0.32}


class Settings(dict):
    def __init__(self):
        super().__init__(DEFAULTS)
        try:
            with open(SETTINGS_PATH, encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                data = {}                         # (a settings file that isn't settings: ignore it)
            for k, v in data.items():
                if k in DEFAULTS and type(v) is type(DEFAULTS[k]) or (k in DEFAULTS and isinstance(DEFAULTS[k], float) and isinstance(v, (int, float))):
                    self[k] = v
        except (OSError, ValueError):
            pass

    def save(self):
        try:
            os.makedirs(os.path.dirname(SETTINGS_PATH) or SETTINGS_DIR, exist_ok=True)
            tmp = SETTINGS_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(dict(self), f, indent=2)
            os.replace(tmp, SETTINGS_PATH)       # (all or nothing: a crash mid-write doesn't lose your settings)
        except OSError:
            pass

    def toggle(self, key):
        self[key] = not self[key]
        self.save()
        return self[key]
