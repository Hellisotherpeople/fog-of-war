"""Where women served: by army, by job or post, and from when.

Nobody's sex is read off a name.  It is a roll against the shares below (women.py makes it, once, when a
person is made), and the shares are the war's own: the Red Army put women in the line as medical orderlies,
snipers, signallers, traffic controllers and anti-aircraft crews, and in three air regiments; the other
armies kept them out of the combat arms and used them behind it - nurses, clerks, signals and flak
auxiliaries, the Finnish Lottas - and the resistance movements of the occupied countries took them as
couriers, medics and fighters.  Anywhere not listed here, the share is nothing.

A share is a list of (from-year, share) steps: the last step whose year has come is the one in force.
They are round figures, set low where the record is thin (the notes say which).
"""
from __future__ import annotations

# the Central Women's Sniper Training School was formed in May 1943 and passed out its first class that
# summer: before it, a woman with a sniper's rifle was one of a handful (Pavlichenko, who learned before the war)
SCHOOL = 1943.5

# ---------------------------------------------------------------- in the line: army -> job -> steps
LINE = {
    "ussr": {
        # sanitary instructors and orderlies: about two in five of them were women
        "medic": ((1941.5, 0.30), (1942.3, 0.40)),
        "surgeon": ((1941.5, 0.40),),                  # (and about two in five of the front's doctors)
        "sniper": ((1941.5, 0.02), (SCHOOL, 0.08), (1944.2, 0.12)),
        # signallers: the mobilisation of women into the signals was ordered in spring 1942
        "radioman": ((1941.5, 0.02), (1942.3, 0.10)),
        "partisan": ((1941.5, 0.10),),
        # one here, one there, and each of them remembered by name: never a unit
        "tank_crew": ((1942.0, 0.003),),
        "lmg_gunner": ((1941.5, 0.003),),
        "hmg_gunner": ((1941.5, 0.005),),
        # (her regiment is what puts a woman in a cockpit - the women's units, REGIMENTS below - not this)
        "bomber_pilot": ((1942.4, 0.01),), "fighter_pilot": ((1942.3, 0.005),),
        "bombardier": ((1942.4, 0.01),), "air_gunner": ((1943.0, 0.01),),
    },
    # the occupied countries' own war: couriers, medics, and some with a rifle
    "france": {"partisan": ((1941.0, 0.12),)},
    "italy": {"partisan": ((1943.7, 0.10),)},
    "poland": {"partisan": ((1939.8, 0.12),)},
}

# ---------------------------------------------------------------- behind it: army -> post -> job -> steps
# the post is an installation's kind (hq, depot, aid, airfield, naval_base), a rear party's name, "aa" for
# an anti-aircraft gun's crew, "hospital" for the hospitals behind the aid posts, "net" for the voice at
# the other end of the radio.  "*" is any job at that post.
POSTS = {
    "ussr": {
        "traffic control post": {"mp": ((1942.5, 0.50),)},        # the girls with the flags at every crossroads
        "linemen": {"radioman": ((1942.3, 0.15),)},
        "hq": {"clerk": ((1941.5, 0.30), (1942.3, 0.50))},
        "naval_base": {"clerk": ((1942.3, 0.40),), "cook": ((1942.3, 0.30),)},
        "depot": {"cook": ((1942.3, 0.30),)},
        "airfield": {"cook": ((1942.3, 0.30),)},
        "aid": {"medic": ((1941.5, 0.60),), "surgeon": ((1941.5, 0.40),)},
        "hospital": {"medic": ((1941.5, 0.80),), "surgeon": ((1941.5, 0.40),)},
        "aa": {"*": ((1942.4, 0.20),)},                           # the air defence forces took 100,000 women in 1942
        "net": {"*": ((1942.3, 0.15),)},
    },
    # the ATS and the QAs: clerks and drivers at the headquarters in rear of the armies, nursing sisters at the
    # clearing stations and hospitals.  (The mixed anti-aircraft batteries were Britain's own defence, not the
    # field army's, and the ferry pilots never flew to a front: neither is on these maps.)
    "uk": {"hq": {"clerk": ((1941.9, 0.10),)}, "hospital": {"medic": ((1939.7, 0.50),)},
           "aid": {"medic": ((1939.7, 0.15),)}},
    "canada": {"hospital": {"medic": ((1939.7, 0.50),)}, "aid": {"medic": ((1939.7, 0.15),)}},
    "australia": {"hospital": {"medic": ((1940.0, 0.50),)}, "aid": {"medic": ((1940.0, 0.15),)}},
    "newzealand": {"hospital": {"medic": ((1940.0, 0.50),)}, "aid": {"medic": ((1940.0, 0.15),)}},
    "india": {"hospital": {"medic": ((1939.7, 0.30),)}},
    # the Army Nurse Corps, and the WACs at the typewriters and switchboards once they went overseas in 1943
    "usa": {"hq": {"clerk": ((1943.0, 0.10),)}, "hospital": {"medic": ((1941.9, 0.50),)},
            "aid": {"medic": ((1941.9, 0.15),)}},
    # the Wehrmacht's helpers: signals and staff auxiliaries at the headquarters, flak auxiliaries on the
    # searchlights and predictors from 1943, Red Cross sisters in the hospitals
    "germany": {"hq": {"clerk": ((1941.0, 0.15),)}, "aa": {"*": ((1943.8, 0.08),)},
                "hospital": {"medic": ((1939.7, 0.50),)}},
    # the Lottas: the canteen, the switchboard, the air-watch post, the dressing station
    "finland": {"hq": {"clerk": ((1939.9, 0.30),), "cook": ((1939.9, 0.40),)},
                "depot": {"cook": ((1939.9, 0.40),)}, "airfield": {"cook": ((1939.9, 0.40),)},
                "hospital": {"medic": ((1939.9, 0.60),)}, "aid": {"medic": ((1939.9, 0.30),)}},
    "poland": {"hospital": {"medic": ((1939.7, 0.50),)}, "aid": {"medic": ((1939.7, 0.20),)},
               "hq": {"clerk": ((1942.0, 0.10),)}},
    "france": {"hospital": {"medic": ((1939.7, 0.50),)}},
    "italy": {"hospital": {"medic": ((1940.5, 0.40),)}},
    "japan": {"hospital": {"medic": ((1937.0, 0.40),)}},
    "china": {"hospital": {"medic": ((1937.0, 0.50),)}, "aid": {"medic": ((1937.0, 0.10),)}},
    "hungary": {"hospital": {"medic": ((1941.5, 0.40),)}},
    "romania": {"hospital": {"medic": ((1941.5, 0.40),)}},
}
# what a woman at a medical post is called where she was a nurse and not an orderly (the Red Army's
# sanitary instructors were soldiers like any other), and whether she ranked as an officer: the American
# and British services' sisters did; the Red Cross sisters and the Lottas were not soldiers at all
NURSE = {"usa": ("Army nurse", True), "uk": ("Nursing sister", True), "canada": ("Nursing sister", True),
         "australia": ("Nursing sister", True), "newzealand": ("Nursing sister", True),
         "india": ("Nursing sister", True), "germany": ("Red Cross sister", False), "finland": ("Lotta", False),
         "france": ("Nurse", False), "poland": ("Nurse", False), "italy": ("Red Cross nurse", False),
         "japan": ("Red Cross nurse", False), "china": ("Nurse", False), "hungary": ("Nurse", False),
         "romania": ("Nurse", False)}

# ---------------------------------------------------------------- units (data/special.py ids)
# a special unit that was all women carries the "female" flag there; these took none
MEN_ONLY = {"nkvd", "penal"}

# ---------------------------------------------------------------- agents (data/agents.py careers)
# who London and Moscow sent: about one in ten of F Section's agents was a woman (a career's own `female`
# share says more where it has one: the couriers)
AGENTS = {"uk": 0.10, "france": 0.10, "usa": 0.03, "poland": 0.01, "ussr": 0.10}

# ---------------------------------------------------------------- civilians
# who was left in the villages: by occupation (anything else is the first figure)
CIVILIAN = 0.5
CIVILIAN_JOBS = {"nurse": 0.9, "railway worker": 0.15, "shopkeeper": 0.5, "farm worker": 0.55, "resident": 0.55,
                 "traveller": 0.4}

# ---------------------------------------------------------------- the three regiments
# Raskova's: aircraft id -> (name, from-year, how often a regiment of that type at an airfield is this one).
# A second name is what it became when it was made Guards.
REGIMENTS = {
    "po2": dict(names=((1942.4, "588th Night Bomber Aviation Regiment"),
                       (1943.09, "46th Guards Night Bomber Aviation Regiment")), share=0.10),
    "pe2": dict(names=((1943.0, "587th Bomber Aviation Regiment"),
                       (1943.67, "125th Guards Bomber Aviation Regiment")), share=0.05),
    "yak9": dict(names=((1942.8, "586th Fighter Aviation Regiment"),), share=0.03),
}

# ---------------------------------------------------------------- names
FIRST = {
    "usa": ["Mary", "Dorothy", "Helen", "Betty", "Margaret", "Ruth", "Virginia", "Doris", "Mildred", "Elizabeth",
            "Evelyn", "Anna", "Alice", "Shirley", "Barbara", "Irene", "Marjorie", "Florence", "Lois", "Martha",
            "Rose", "Edith", "Louise", "Catherine"],
    "uk": ["Joan", "Margaret", "Mary", "Dorothy", "Doris", "Kathleen", "Irene", "Betty", "Eileen", "Marjorie",
           "Edna", "Vera", "Phyllis", "Winifred", "Hilda", "Gladys", "Ivy", "Elsie", "Florence", "Audrey", "Peggy",
           "Barbara", "Joyce", "Muriel"],
    "canada": ["Margaret", "Dorothy", "Helen", "Mary", "Ruth", "Doris", "Marjorie", "Kathleen", "Audrey", "Phyllis",
               "Edith", "Thérèse", "Jeanne", "Yvette", "Cécile", "Simone"],
    "australia": ["Joan", "Betty", "Mavis", "Dulcie", "Thelma", "Beryl", "Edna", "Marjorie", "Nancy", "Gwen",
                  "Sheila", "Hazel", "Daphne", "Joyce", "Merle"],
    "newzealand": ["Joan", "Betty", "Mavis", "Nancy", "Joyce", "Phyllis", "Dorothy", "Ngaire", "Mere", "Hine",
                   "Aroha", "Edna"],
    "india": ["Lakshmi", "Kamala", "Sita", "Parvati", "Radha", "Maya", "Savitri", "Durga", "Gita", "Sarala",
              "Shanti", "Pushpa", "Bimala"],
    "ussr": ["Lyudmila", "Roza", "Nina", "Mariya", "Natalya", "Klavdiya", "Yevdokiya", "Olga", "Tatyana",
             "Valentina", "Irina", "Anna", "Yekaterina", "Aleksandra", "Zoya", "Vera", "Nadezhda", "Lidiya",
             "Antonina", "Raisa", "Polina", "Marina", "Galina", "Tamara", "Yelena", "Zinaida", "Oksana", "Halyna",
             "Sofiya", "Lyubov"],
    "france": ["Marie", "Jeanne", "Odette", "Yvonne", "Simone", "Denise", "Madeleine", "Paulette", "Suzanne",
               "Germaine", "Marguerite", "Louise", "Hélène", "Andrée", "Lucienne", "Renée", "Geneviève", "Yvette"],
    "poland": ["Maria", "Halina", "Irena", "Zofia", "Krystyna", "Danuta", "Wanda", "Janina", "Barbara", "Jadwiga",
               "Helena", "Stanisława", "Teresa", "Hanna", "Elżbieta", "Stefania"],
    "china": ["Mei", "Lan", "Xiuying", "Guiying", "Yulan", "Shuzhen", "Lihua", "Yun", "Juan", "Xia", "Fang",
              "Huifang"],
    "germany": ["Anna", "Gertrud", "Ilse", "Hildegard", "Ursula", "Erika", "Ingeborg", "Elfriede", "Margarete",
                "Charlotte", "Irmgard", "Käthe", "Liselotte", "Hertha", "Lotte", "Gisela", "Waltraud", "Edith",
                "Helga", "Ruth"],
    "italy": ["Maria", "Anna", "Giuseppina", "Rosa", "Teresa", "Lucia", "Carla", "Angela", "Giovanna", "Francesca",
              "Elena", "Irma", "Ada", "Tina", "Luisa", "Bruna"],
    "japan": ["Hanako", "Fumiko", "Yoshiko", "Kazuko", "Kiyoko", "Haruko", "Chiyo", "Tomiko", "Setsuko", "Michiko",
              "Sachiko", "Toshiko", "Masako", "Aiko", "Shizue", "Tsuru"],
    "finland": ["Aino", "Helmi", "Kerttu", "Lyyli", "Toini", "Aili", "Hilja", "Martta", "Elli", "Saimi", "Sylvi",
                "Eila", "Kaarina", "Anna-Liisa"],
    "hungary": ["Erzsébet", "Mária", "Ilona", "Margit", "Julianna", "Anna", "Katalin", "Rozália", "Éva", "Irén",
                "Gizella", "Piroska"],
    "romania": ["Maria", "Elena", "Ana", "Ioana", "Ecaterina", "Floarea", "Elisabeta", "Aurelia", "Viorica",
                "Sofia", "Veronica", "Lucreția"],
}
# who writes to her, whose photograph she carries (people.py: a woman has a husband or a sweetheart)
MEN = {"usa": ["Bill", "Jack", "Tom", "Eddie", "Frank", "Jim", "Charlie", "Walt"],
       "uk": ["Jack", "Arthur", "Bert", "Tom", "Harry", "Stan"],
       "germany": ["Hans", "Karl", "Werner", "Heinz", "Kurt", "Fritz"],
       "ussr": ["Kolya", "Vanya", "Misha", "Sasha", "Petya", "Seryozha"],
       "japan": ["Hiroshi", "Takeshi", "Kenji", "Minoru"], "italy": ["Giovanni", "Mario", "Luigi", "Antonio"],
       "france": ["Pierre", "Marcel", "Henri"], "poland": ["Janek", "Staszek", "Tadek"],
       "finland": ["Eino", "Toivo", "Väinö"]}


# ---------------------------------------------------------------- her own words
# Russian and Polish mark who is speaking in the past tense and the short adjective: what a woman shouts of
# herself is not what a man shouts.  The lines heard most, as she says them (the rest of the phrase tables
# are still the men's: women.spoken changes only these).
SPOKEN = {
    "ru": {
        "Ranen!": "Ranena!", "Chyort! Ranen!": "Chyort! Ranena!", "Tyazhelo ranen!": "Tyazhelo ranena!",
        "Ponyal!": "Ponyala!", "Ponyal, vypolnyayu.": "Ponyala, vypolnyayu.",
        "Poshyol!": "Poshla!", "Ya poshyol! Prikryvay!": "Ya poshla! Prikryvay!",
        "Na schyot tri - poshyol!": "Na schyot tri - poshla!",
        "Snyal ego!": "Snyala ego!", "Popal!": "Popala!",
        "Ya popal! Ya v nego popal!": "Ya popala! Ya v nego popala!",
        "Tovarishch serzhant, ya popal!": "Tovarishch serzhant, ya popala!",
        "Gospodi... ubil.": "Gospodi... ubila.", "Pustoy! Zaryazhayu!": "Pustaya! Zaryazhayu!",
        "Tsel!": "Tsela!", "Zamyorz kak sobaka.": "Zamyorzla kak sobaka.",
        "Syn. Eshchyo ne videl ego.": "Syn. Eshchyo ne videla ego.",
        "Gotov bezhat'. Davayte paket.": "Gotova bezhat'. Davayte paket.",
        "Ya sam upravilsya. Ne serchayte.": "Ya sama upravilas'. Ne serchayte.",
        "Zhit' budesh'. Ya takikh videl.": "Zhit' budesh'. Ya takikh videla.",
        "Katyushi podvezli. Sam videl.": "Katyushi podvezli. Sama videla.",
    },
    "pl": {
        "Dostałem!": "Dostałam!", "Psiakrew, dostałem!": "Psiakrew, dostałam!",
        "Dostałem w brzuch!": "Dostałam w brzuch!", "Ciężko dostałem!": "Ciężko dostałam!",
        "Trafiłem... ja go trafiłem!": "Trafiłam... ja go trafiłam!", "Zmarzłem na kość.": "Zmarzłam na kość.",
    },
}


def step(steps, year: float) -> float:
    """The share in force this year (nothing before the first step)."""
    v = 0.0
    for y, s in steps or ():
        if year >= y:
            v = s
    return v


def women_only(unit) -> bool:
    from .special import SPECIAL
    return bool(unit) and "female" in SPECIAL.get(unit, {}).get("flags", ())


def share(nation: str, role: str, year: float, post: str | None = None) -> float:
    """How many of the people in this job, in this army, at this post or in this unit, that year, were women."""
    if post:
        if women_only(post):
            return 1.0
        if post in MEN_ONLY:
            return 0.0
        jobs = POSTS.get(nation, {}).get(post)
        if jobs is not None:
            return step(jobs.get(role) or jobs.get("*"), year)
    if role == "agent":
        return AGENTS.get(nation, 0.0)
    return step(LINE.get(nation, {}).get(role), year)


def open_to_women(nation: str, role: str | None, year: float, unit: str | None = None) -> bool:
    """Could a woman have held this job, there and then (the creator offers the choice only where she could)?"""
    if unit and unit != "regular":
        if women_only(unit):
            return True
        if unit in MEN_ONLY:
            return False
    return bool(role) and share(nation, role, year) > 0


def regiment(atype: str, year: float, u: float) -> str | None:
    """The women's regiment an airfield's regiment of this type turns out to be, on a throw u in 0..1."""
    r = REGIMENTS.get(atype)
    if r is None or u >= r["share"]:
        return None
    name = None
    for y, nm in r["names"]:
        if year >= y:
            name = nm
    return name


def womens_regiment(text: str) -> bool:
    return any(nm.split(" Aviation")[0] in (text or "") for r in REGIMENTS.values() for _y, nm in r["names"])
