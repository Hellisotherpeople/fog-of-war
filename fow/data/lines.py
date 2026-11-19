"""More to say: the second, larger set of lines, and the wordless sounds a fight is mostly made of.

The first tables (phrases.P, chatter.C, the nations' shouts, banter.BANTER) stay as they are: the
simulation draws from them with its own dice, and the length of a list is part of that draw.  These lines
live beside them, keyed the same way with a context after the dot ("under_fire.mg", "got_him.vet",
"s_contact.vs_germany"), and only the speech director (fow/speechdir.py) chooses among them, with dice
of its own.  A language file gives each line with its English, so the two can't drift apart:

    lines_de.py    LINES = {"de": {"jam": [("Ladehemmung!", "Stoppage!"), ...]}}
    lines_en.py    LINES = {"en": {...}}, NATION = {"usa": {...}, "uk": {...}}   (English by army)

X[language or nation][key] is the list as spoken.  The native lines are also entered in chatter.C under
"x:<key>" and their English in translations.EN, which is where the translation test and the "your side
speaks English" option look.  Threads (th_*) are five lines in order: one man's story over a day.

A line about one person - a comrade, a leader, the one spoken to - is written both ways where it stands:
"After {him|her}!", ("{On|Ona} nas vsekh polozhit.", "{He|She}'ll get us all killed."); and a line that shows
who is speaking, his way and then hers: "Ya <popal|popala>!".  The tables keep the first of each (so nothing
that reads them changes); the second is put by as the files load (data/women.py) and taken when the caller
says the one spoken of is a woman (fmt her=True, phrase(..., her=True)) or a woman says it (Actor.say).  A
blank goes outside the mark: "{Den|Die} {name}", not "{Den {name}|Die {name}}".
"""
from __future__ import annotations

import importlib

from .women import enter

FILES =("lines_en", "lines_de", "lines_ru", "lines_ja_zh", "lines_it_fr", "lines_pl_fi_hu_ro", "lines_comrades",
         "lines2_en", "lines2_de", "lines2_ru", "lines2_ja_zh", "lines2_it_fr", "lines2_pl_fi_hu_ro")

X: dict = {}            # language (or English-speaking nation) -> key -> [line, ...]
PAIRS: dict = {}        # language (or nation) -> [(line, reply), ...]: more banter
TR: dict = {}           # language -> {native line: English}
ZH_MORE: dict = {}      # pinyin -> hanzi, for the synthesiser

# {dir}: where, the way a man shouts it (N, NE, E, SE, S, SW, W, NW)
DIRS = {
    "en": ["to the north", "to the north-east", "to the east", "to the south-east", "to the south",
           "to the south-west", "to the west", "to the north-west"],
    "de": ["im Norden", "im Nordosten", "im Osten", "im Südosten", "im Süden", "im Südwesten", "im Westen",
           "im Nordwesten"],
    "ru": ["na severe", "na severo-vostoke", "na vostoke", "na yugo-vostoke", "na yuge", "na yugo-zapade",
           "na zapade", "na severo-zapade"],
    "ja": ["kita ni", "hokutō ni", "higashi ni", "nantō ni", "minami ni", "nansei ni", "nishi ni", "hokusei ni"],
    "it": ["a nord", "a nord-est", "a est", "a sud-est", "a sud", "a sud-ovest", "a ovest", "a nord-ovest"],
    "fr": ["au nord", "au nord-est", "à l'est", "au sud-est", "au sud", "au sud-ouest", "à l'ouest",
           "au nord-ouest"],
    "pl": ["na północy", "na północnym wschodzie", "na wschodzie", "na południowym wschodzie", "na południu",
           "na południowym zachodzie", "na zachodzie", "na północnym zachodzie"],
    "fi": ["pohjoisessa", "koillisessa", "idässä", "kaakossa", "etelässä", "lounaassa", "lännessä", "luoteessa"],
    "hu": ["északon", "északkeleten", "keleten", "délkeleten", "délen", "délnyugaton", "nyugaton", "északnyugaton"],
    "ro": ["la nord", "la nord-est", "la est", "la sud-est", "la sud", "la sud-vest", "la vest", "la nord-vest"],
    "zh": ["běibiān", "dōngběibiān", "dōngbiān", "dōngnánbiān", "nánbiān", "xīnánbiān", "xībiān", "xīběibiān"],
}
ZH_DIRS = ["北边", "东北边", "东边", "东南边", "南边", "西南边", "西边", "西北边"]

# What isn't words.  The same in every army: a man coughing in smoke coughs in no language.
# kind -> the ways it is written in a bubble (the sound itself is made in voice.vocalise).
VOC = {
    "scream": ["AAAAAAGH!", "Aaaaah!", "AAAAGH!", "Aaaah! Aaaah!", "Aaaaaaaa-!", "AAH! AAAH!"],
    "shriek": ["Eeeeaagh!", "Aiiieee!", "Yaaaagh!"],
    "groan": ["Nnnngh!", "Hnnnh...", "Uhhh...", "Ohhh...", "Rrrgh...", "Hrrnh...", "Ghhh..."],
    "moan": ["Nnnnh...", "Aah... aah...", "Mmmh...", "Ooh... ooh...", "Nnnnh... aah...", "Hnnn... hnnn...",
             "Ohh... ohh..."],
    "whimper": ["Nnn... nnn...", "Mmh... mmh...", "Hnn... hnn..."],
    "gasp": ["Hhh-!", "Ah-!", "Hff!", "Uh-!"],
    "grunt": ["Hnngh!", "Hup!", "Rrgh!", "Nngh-!", "Hff!"],
    "pant": ["Hah... hah... hah...", "Hhh... hhh... hhh...", "Huh- huh- huh-", "Hff... hff... hff...",
             "Hah- hah- hah-", "Hhuh... hhuh..."],
    "cough": ["Kh-khh! Khh!", "Kaff! Kaff-kaff!", "Hkk- kh- khh!", "Khuh! Khuh-khuh!", "Ehk- ehk!"],
    "retch": ["Hurgh-!", "Hhuurk...", "Ghh- hurk!"],
    "sob": ["Hh- hhuh... hh...", "Nnh... hic... nnh...", "Uh- huh- huh..."],
    "laugh": ["Ha... ha ha... ha ha ha...", "Heh... heh heh heh...", "Hahaha- ha... ha..."],
    "rattle": ["Khhh... hhh...", "Hrrr... kh...", "Ghh... hh..."],
    "yell": ["Aaaaaah!", "Yaaaah!", "Rraaagh!", "Haaaa!"],
    "hum": ["♪ ...", "♪ ♪ ...", "Mm-mm-mmm..."],
    "whistle": ["♪ ~", "~ ♪ ~"],
}
WORDLESS = {text: kind for kind, lst in VOC.items() for text in lst}
# (the first tables' wordless cries, so they are screamed rather than read out)
WORDLESS.update({"Aagh!": "groan", "Ah!": "gasp", "Hnnh!": "grunt", "AAAAGH!": "scream", "Aaaah! Aaaah!": "scream",
                 "Nnnngh!": "groan", "AAAAAAGH!": "scream", "Aaaaah!": "scream", "Nnnnh... aah...": "moan",
                 "Nnnnh...": "moan", "Uhhh...": "groan", "Aah... aah...": "moan", "Aaagh!": "scream",
                 "Aaah!": "scream", "Aaa!": "scream", "Āiyō!": "groan", "Aaargh!": "scream", "Argh!": "groan",
                 "Aaaa!": "scream", "Aaaah!": "scream", "Ugh!": "grunt", "Ааа!": "scream"})


def _take(lg, key, entries):
    """One list from a file: the lines, their English, the hanzi."""
    out = []
    tr = TR.setdefault(lg, {}) if lg != "en" else None
    for e in entries:
        if isinstance(e, str):
            out.append(enter(lg, e)[0])         # ("After {him|her}!": his form here, hers put by - data/women.py)
            continue
        if "|" in e[0] or "|" in e[1]:
            e = enter(lg, e[0], e[1]) + tuple(e[2:])
        out.append(e[0])
        if tr is not None:
            tr.setdefault(e[0], e[1])
        if len(e) > 2:
            ZH_MORE[e[0]] = e[2]
            if "{dir}" in e[0] and e[0].count("{") == 1:        # (a place can be said: the eight of them)
                for d, hz in zip(DIRS["zh"], ZH_DIRS):
                    ZH_MORE[e[0].replace("{dir}", d)] = e[2].replace("{dir}", hz)
    return out


def _load():
    from .chatter import C
    for name in FILES:
        try:
            mod = importlib.import_module(f"{__package__}.{name}")
        except ImportError:
            continue                        # (a language pack that isn't installed: its army keeps the first tables)
        groups = list(getattr(mod, "LINES", {}).items()) + list(getattr(mod, "NATION", {}).items())
        for who, table in groups:
            lg = who if who in DIRS else "en"
            dst = X.setdefault(who, {})
            for key, entries in table.items():
                if key == "banter":
                    pairs = PAIRS.setdefault(who, [])
                    for a, b in entries:
                        la, lb = _take(lg, key, [a, b])
                        pairs.append((la, lb))
                        if lg != "en":
                            C.setdefault("x:banter", {}).setdefault(lg, []).extend((la, lb))
                    continue
                got = _take(lg, key, entries)
                have = dst.setdefault(key, [])
                have.extend(x for x in got if x not in have)
                if lg != "en":
                    reg = C.setdefault("x:" + key, {}).setdefault(lg, [])
                    reg.extend(x for x in got if x not in reg)


_load()


# ====================================================================== keys other modules ask for by name
# judgement.say and friction ask "is this key in P?" and then draw from it with the simulation's dice.  The
# English they had as a fallback is entered here exactly (the same lists, so the same draw); what is heard
# is the director's choice from the lines above, in the speaker's language.
SIM_KEYS = {
    "lead_frontal": ["Up! Straight at them! Follow me!", "Never mind the gun - forward!", "On your feet! We're going in!"],
    "lead_freeze": ["Stay down! Just - stay down!", "Wait. Wait for orders.", "Nobody move!"],
    "lead_bolt": ["Back! Everybody back!", "We can't stay here - get out!", "Pull back! Pull back!"],
    "lead_bunch": ["Close up! Close up on me!", "Keep together! On me!", "Don't spread out - stay with me!"],
    "men_doubt": ["He'll get us all killed.", "Who gave him a section?", "Another one like that and I'm not getting up.",
                  "He doesn't know what he's doing."],
    "men_trust": ["He knows his business.", "Stick with him. He'll see us through.", "Told you he'd get us round it."],
    "o_halfhearted": ["We'll try it. If we must.", "Yes, sir. ...When you say now, you mean now?",
                      "We'll go. Don't expect much."],
}
# people.leader_words and people.repute read P[key][language] themselves (their own dice, the man's own):
# these keys are entered in P whole, every language.
DIRECT = ("about_leader_", "repute_")

# Lines the code writes in English into the log - a tank's crew down the intercom, a coxswain, a
# beachmaster - and the key each is said under (speechdir.said_in gives it in the speaker's language).
CODE = {
    "She's stalled! Starting her again.": "v_stall",
    "She's run back and stayed back - the gun's finished!": "v_gun_runback",
    "Track's gone, left side! We're not going anywhere!": "v_track_out_l",
    "Track's gone, right side! We're not going anywhere!": "v_track_out_r",
    "Track's gone! We're not going anywhere!": "v_track_out",
    "Running gear's hit - she's dragging!": "v_track_hit",
    "Engine's gone!": "v_engine_out",
    "Engine's hit - she's running rough!": "v_engine_hit",
    "Transmission's smashed - she won't move!": "v_trans_out",
    "Gearbox is jammed in low!": "v_trans_hit",
    "Radiator's holed - she'll boil if we drive her!": "v_rad_out",
    "We're losing water!": "v_rad_hit",
    "The gun's knocked out!": "v_gun_out",
    "Gun's damaged - the recoil's all wrong!": "v_gun_hit",
    "Turret's jammed!": "v_turret_out",
    "Ring's fouled - cranking by hand!": "v_turret_hit",
    "Traverse is dead - cranking by hand!": "v_traverse",
    "Sight's smashed - I'm laying over the barrel!": "v_sight_out",
    "Sight's cracked!": "v_sight_hit",
    "Periscopes are gone - I'm blind in here!": "v_optics_out",
    "Periscope's cracked!": "v_optics_hit",
    "Radio's dead!": "v_radio_out",
    "The aerial's gone!": "v_radio_hit",
    "Fuel tank's holed - I can smell petrol!": "v_fuel",
    "Hit in the racks!": "v_ammo",
    "Machine gun's out!": "v_mg_out",
    "We're burning! Get out! Get out!": "v_burning",
    "Fire in the engine!": "v_fire_engine",
    "Fuel's alight!": "v_fire_fuel",
    "The racks are smouldering!": "v_fire_racks",
    "We're alight on the back deck!": "v_fire_deck",
    "Fire!": "v_fire",
    "Fire's out!": "v_fire_out",
    "My hatch is jammed!": "v_hatch_hull",
    "The turret hatch won't shift!": "v_hatch_turret",
    "That's the last of the fuel - it's all run out of her.": "v_fuel_gone",
    "She's seized solid. That's the engine.": "v_seized",
    "She's boiling - the engine's losing power!": "v_boiling",
    "Off my boat! I'm going back for the next wave.": "land_coxswain",
    "Get off the beach! Up to the exit - move!": "land_beachmaster",
    "Negative. That is inside our own troops. Will not fire.": "land_no_fire",
    "{n} {what} in line, coming in on {where}!": "land_lookout",
}

# Narration to the player (English: the story is told in it), several ways each so it isn't the same
# sentence every time.  feel_<skill>: what getting better at something is like (skills.FEEL is the first).
NARRATION = {
    "feel_marksmanship": ["Your hands have stopped shaking on the bolt.", "The foresight settles where you look now.",
                          "You squeeze now. You used to pull.", "You have stopped flinching before the shot."],
    "feel_observation": ["You have started to see them before they move.", "A hedge is not just a hedge to you any more.",
                         "You look at the shadows first now, not the light.",
                         "You notice what is missing: the birds, the cattle, a gap in the wire."],
    "feel_stealth": ["You find the low ground now without looking for it.", "Your kit has stopped rattling. You stopped it.",
                     "You move when the wind does.", "You have learned how long a man can lie still."],
    "feel_leadership": ["They look at you first when it starts. You have noticed it.",
                        "You heard your own voice give the order, and it was steady.",
                        "They ask you now, before they ask each other.",
                        "You count them without thinking, every time you stop."],
    "feel_melee": ["You are not afraid of the bayonet the way you were.", "Up close, you move first now.",
                   "Your hands knew what to do before you did.", "The rifle is a club and a spear as well. You know its length."],
    "feel_first_aid": ["Your fingers know the knots of a field dressing now.", "You find the bleeding by touch.",
                       "You no longer look away from a wound.", "You talk to them while you work. It helps you both."],
    "feel_gunnery": ["The gun does what you mean it to.", "You lay off for the wind without working it out.",
                     "You know the next round's fall before it lands.", "The range comes to you like a word you know."],
    "feel_driving": ["You feel the ground through the wheel now.", "You hear the engine labour before it does.",
                     "You pick the line through the mud a field ahead.", "The gears go in without the noise."],
    "feel_radio": ["The net makes sense to you: who is talking, and where.", "You can pull one voice out of the static.",
                   "Your messages have got shorter, and nobody asks you to repeat them.",
                   "You know each operator by his hand on the key."],
    "feel_fitness": ["The pack is the same weight. You carry it further.", "You get your breath back before the others.",
                     "Your legs have stopped complaining. They have given up.", "The hill is the same hill. You are not the same man."],
    "feel_demolitions": ["You set a charge without counting your fingers afterwards.",
                         "You cut the fuse to the second you want.", "You know by the weight in your hand what it will do.",
                         "You place it where the wall is weakest. You can see where that is now."],
    "feel_construction": ["You dig like a man who has been shelled.", "The spade finds the soft ground first.",
                          "Your hole is deep enough before the others have the turf off.",
                          "You build the parapet where it will be needed, not where it is easy."],
    "feel_languages": ["You catch more of what they shout than you did.", "A word here and there has started to mean something.",
                       "You understood the question before he finished it.", "Their orders are no longer only noise."],
}


def _install():
    from .phrases import P
    X.setdefault("en", {}).setdefault("land_lookout", []).insert(0, "{n} {what} in line, coming in on {where}!")
    for key, english in SIM_KEYS.items():
        P.setdefault(key, {"en": [enter("en", x)[0] for x in english]})
    keys = {k for t in X.values() for k in t if k.startswith(DIRECT)}
    for key in keys:
        by = {lg: list(t[key]) for lg, t in X.items() if lg in DIRS and t.get(key)}
        if by.get("en"):
            P.setdefault(key, by)


_install()

