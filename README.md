<p align="center">
  <img src="docs/media/title.png" alt="FOG OF WAR - a Second World War roguelike" width="760">
</p>

<p align="center">
  <b>A Second World War roguelike. You are one soldier, and the whole war is simulated around you.</b><br>
  Turn based or optional real time (one turn is one second) · procedurally generated and endless · sprites or ASCII ·
  synthesised sound (or your own recorded pack and music) · deliberately unfair
</p>

<p align="center">
  <img src="docs/media/battle.gif" alt="An infantry fight in the Normandy bocage" width="880">
</p>

You spawn as a rifleman in the Normandy hedgerows, a flamethrower operator at Kursk, a seaman on
an AA mount on a carrier off Okinawa, the bomb aimer of a B-17, a Soviet sniper in Stalingrad,
or a five-star general with a whole front under you. The battle goes on whether you're ready or
not: squads fight with their own Dijkstra-map AI, orders travel by voice, runner and radio, the
front moves at every strategic tick, and the numbers on the general's map are men you could walk
over and count. It's in the spirit of *Cataclysm: Dark Days Ahead*, built on
[python-tcod](https://github.com/libtcod/python-tcod).

## Install

You need **Python 3.10 or newer** ([python.org](https://www.python.org/downloads/); macOS and most
Linux distributions already have it). Then:

**macOS / Linux**

```sh
git clone https://github.com/Hellisotherpeople/fog-of-war.git
cd fog-of-war
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

**Windows** (PowerShell or cmd)

```bat
git clone https://github.com/Hellisotherpeople/fog-of-war.git
cd fog-of-war
py -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python main.py
```

That's all: four packages (`tcod`, `numpy`, `pillow`, `soundfile`), no other assets to download.
Every sound is synthesised. The game can also play a recorded sound pack (**Esc > Options > Sound
pack**: *cinema*, falling back to *synth* for anything the pack lacks) and period music: drop a pack built
by `tools/build_sounds.py` into `assets/sounds/<pack>/`, and recordings with a `music.json` into
`assets/music/`. Soldiers'
shouts and radio traffic are spoken through your system's speech engine if it has one: built in on
macOS, and on Linux or Windows install [espeak-ng](https://github.com/espeak-ng/espeak-ng)
(`sudo apt install espeak-ng`). Without it the game is the same, just quieter.
**Esc > Options > Translate speech to English** is on by default for your own side: its words are shown in
English beside the original and spoken in English, in that army's own voice (a German platoon sounds like the
Germans of an old war film). Enemy speech stays foreign unless you know the language - intelligence work,
the languages skill, or luck. `all` translates everyone; `off` keeps every army foreign.
Speech also appears as readable bubbles over visible soldiers, even with sound off, and stays
long enough to read while turns advance. Extra captions along the battlefield edge are off by
default; enable **Esc > Options > UI speech captions** for crew, radio, unseen speakers, and
bubbles that cannot fit. Unseen voices do not reveal soldiers' identities or exact positions.

**Natural voices (optional).** For voices that sound like people rather than a speech engine,
install [Piper](https://github.com/rhasspy/piper), a small neural voice that runs on your own
machine:

```sh
.venv/bin/pip install -r requirements-voices.txt      # Windows: .venv\Scripts\pip ...
```

The game fetches one voice per language the first time a battle needs it (60-80 MB each, into
`~/.fogofwar/piper`). The American and British voices come with hundreds of speakers, so every
soldier sounds like himself. The system voice speaks until a voice arrives, and always for
Japanese and Chinese. Esc > Options > Voice engine switches back to the system voice.

**Faster (optional).** The soldiers' route-finding and their lines of sight run several times
quicker with [numba](https://numba.pydata.org/) installed; big battles feel it most:

```sh
.venv/bin/pip install -r requirements-fast.txt        # Windows: .venv\Scripts\pip ...
```

The game is the same either way, turn for turn; set `FOW_NO_NUMBA=1` to switch Numba off.

**Rust and GPU acceleration (optional).** Keep the Python/tcod game and install its native
compute package with `.venv/bin/python -m pip install ./native` after installing
[Rust](https://rustup.rs/). This accelerates navigation, sight checks, fused movement scoring and
smoke, with a bounded CPU worker pool and optional Metal (Apple Silicon), Vulkan or DirectX 12
(Nvidia) compute. GPU auto mode measures whether offloading helps; all routes retain exact CPU
fallbacks. [Build instructions, controls and validation](docs/NATIVE.md).

Saves, settings and the memorial to the fallen live in `~/.fogofwar/`.

## Your first minutes

Pick **Drill first** if this is new: a safe range, an instructor, and twenty minutes that keep you
alive later. Otherwise **Quick start** throws you in and the war picks everything for you, or **New game** to choose side,
battle, nation, service, role, rank and kit. **Vehicle** and **Position** guarantee an exact ground
vehicle and crew seat: for example, an M4 Sherman driver, gunner or commander. Selecting a vehicle
matches your nation and side to an operating army; a Tiger II selects Germany / Axis. For a foreign
crew, opt into **Vehicle use → Captured equipment** and choose your nation and model.

Press **/** to find a command during play, or search choices in menus. It also finds items in your
kit and visible loot, known locations on the map, nearby entries, orders, formations, settings,
and text in logs and records. Type to filter, use arrows, then Enter; Esc clears the search first.

Then:

- **Look at the panel on the right.** Your body, your weapon, and your **orders**. Press **Enter**
  and you'll carry them out: walk to the objective, take the ammunition to the gunner, go to your
  battle station.
- `T` explains which orders govern and which local instructions support them. Your scenario briefing
  takes priority unless equal or higher authority issues new orders; conflicting errands are deferred.
- **F6** enables optional real time. Everyone shares the same clock and action costs. Options lets you
  slow the pace equally for everyone; menus pause, aiming does not.
- Move with the arrow keys, numpad or `hjklyubn`; left-click to walk somewhere. `c` crouch, `p`
  go prone. **Get down behind something that stops bullets.**
- **M** is the map in your hand: ground you've walked, and a pencil. `1`-`5` mark a danger, a rally
  point, a firing position, a cache or a casualty; `0` rubs one out. Your section falls back on a
  marked rally without being told and stretcher-bearers go to marked casualties first.
- `f` to aim and fire (`a` aims longer), `r` reload, `t` throw, `B` bandage, `Y` shout for a medic.
  `F9` is Follow me: one key, no menu, they come on your heels. `F10` is Cover me while you cross;
  `F11` breaks contact and pulls the section back on cover. `F8` lays the order trace over the
  ground. Every key can be rebound in Options > Rebind keys.
- `i` your kit, `g` pick up, `x` look (or just hover the mouse), `V` everything around you in a list,
  `m` the map, `@` your health.
- `e` gets you into a vehicle beside you (or up onto a tank's hull to ride), and out again. If you
  command a vehicle and someone fills your seat when you step out, press `e` beside it or right-click
  it to pull rank and take a seat, order crew or riders out, or order nearby men to mount up and ride
  (you can also right-click a subordinate near a vehicle to send them aboard). Inside a tank, `e`
  switches seats, opens or shuts your hatch, pops smoke dischargers (`t` also pops smoke), and issues
  mount/dismount orders. Right-click anything for what you can do with it.
- Behind the line, walk into the men at their posts to talk: the adjutant has orders for you.
- `C` includes acting appointments, command transfers, standing missions and engineer construction.
  `T` automatically lists HQ debriefs, captured-intelligence hand-ins, workshop destinations and
  higher-HQ conferences. Selecting a specialist in `X` adds a saved visit to `T`, with a direction arrow
  and Enter action. `F7`, or **Go to objective**, follows routine orders through real actions and
  world turns, stopping for danger or decisions. `Q` opens field promotion and support choices.
  Reviewed service, decorations and advancement earn support allocations: requisition authority,
  finite vehicle supplies, or an available support unit. Promotion can arrive by radio, superior
  or physical runner. Choose senior enlisted command, a national warrant/specialist branch,
  or an explicit commission through to five-star command; keeping your specialist job is a choice.
  Officers receive dated map reports through radios, nearby vehicle crews or physical runners;
  a broken connection or lost messenger leaves older intelligence in their hands.
  [Command and realism notes](docs/COMMAND_REALISM.md) explain the systems and historical approximations.
- A line under your orders gives the keys for whatever's beside you. `?` or F1 opens the help at
  **Right now**: the keys for where you are, in bold, with every other key a section or a `/` search
  away ([the full list](docs/CONTROLS.md)). Esc for the menu (save and quit). F2 switches sprites and
  ASCII, F3 sound.

You will die. The memorial remembers, and the after-action report shows what led to it, what to do
next time, and - on Tab - what it may come to for the men and the ground you leave behind.

## A look around

<table>
<tr>
<td width="50%"><img src="docs/media/tanks.gif" alt="Kursk"><br>
<b>Kursk, July 1943.</b> Armour and infantry fighting over a village crossroads. Every vehicle has
real armour per facing and a crew doing their own seat's job.</td>
<td width="50%"><img src="docs/media/ascii.gif" alt="Stalingrad in ASCII"><br>
<b>The same game in ASCII:</b> street fighting in Stalingrad. F2 switches between the two at any
time.</td>
</tr>
</table>

<p align="center"><img src="docs/media/carrier.gif" alt="A carrier's flight deck under air attack" width="880"></p>

**One man on a carrier.** You aren't the ship: you're a seaman on a 270-metre Essex-class
carrier with 2,600 men aboard, every deck built at real size. Here, general quarters, and a
Japanese strike of dive bombers, torpedo planes and a kamikaze coming in over the flight deck.
Hits land on the deck they would really hit; below decks you feel them through the hull.

<table>
<tr>
<td width="50%"><img src="docs/media/gq.gif" alt="General quarters on a destroyer"><br>
<b>General quarters.</b> Below in a destroyer's berthing compartment when the alarm goes: Enter
takes you up the ladder and along the deck to your gun. Off watch, <code>Z</code> lets the hours go
by until something needs you.</td>
<td width="50%"><img src="docs/media/bomber.gif" alt="Inside a B-17"><br>
<b>Inside a B-17</b> over the target: the crew at their stations, flak bursting outside, and
fragments coming through the skin into the men at those stations.</td>
</tr>
</table>

<p align="center"><img src="docs/media/general.gif" alt="The general staff, the command tree and the war map" width="880"></p>

**Five stars.** The general staff (`G`): divisions, corps and armies with their historical
commanders where history has them. The command tree (`C`): every formation down to the squads on
the ground, all of which you can order. The war map (`m`): the front, sector by sector, with
attacks you order fought where you can go and watch them.

<table>
<tr>
<td width="50%"><img src="docs/media/gunline.gif" alt="An American howitzer battery on the gun line"><br>
<b>The gun line.</b> A real battery with its own guns and its own rounds. Fire missions come down with
the charge, azimuth and elevation; the observer reports what they did. Then the enemy's
sound-rangers find you, and the counter-battery fire comes back from their guns.</td>
<td width="50%"><img src="docs/media/help.gif" alt="The help screen"><br>
<b>Help that knows where you are.</b> F1 opens at "Right now": the keys for your seat, your orders
and whatever's beside you, in bold. Every other key is a section or a search away.</td>
</tr>
</table>

<table>
<tr>
<td width="50%"><img src="docs/media/kit.gif" alt="The kit screen and health"><br>
<b>Kit and body.</b> A Tarkov-style grid for webbing, pack and pockets; searching the dead; and a
body with no hit points: wounds, blood, pain, breath, cold and heat - and dirt, infection, fractures,
shock, soaked dressings and tourniquets that cost a limb if left too long.</td>
<td width="50%"><img src="docs/media/creator.gif" alt="The character creator"><br>
<b>The creator.</b> Side, battle, nation, service, battle type, role, rank up to five stars,
name, traits, weapon and kit. Leave any of it to chance.</td>
</tr>
</table>

## What's in it

- **26 battles, 1939-1945**, from the Bzura to Berlin, Guadalcanal to Kohima, playable on either
  side; **16 nations**, each with its own rank ladder, names, decorations, doctrine and language.
- **Period kit, filtered by nation and date**: over 170 small arms that jam, overheat and ping (530+
  items in all); AT weapons, flamethrowers, mortars, mines; 153 vehicles and guns; 74 aircraft; 60
  classes of ship from PT boats to fleet carriers.
- **A seamless, endless land world.** A circular tactical simulation follows the player across
  generation cells without sector transfers. Soldiers, vehicles, wounded, destroyed terrain and
  artillery retain their identity and world positions. Choose a simulation radius up to 640 tiles;
  the wider war continues strategically. [World, travel and performance notes](docs/LIVING_WORLD.md).
- **Everything breaks**: craters, rubble, collapsing bridges, spreading fire, smoke, cooking-off
  ammunition.
- **The lie of the land**: every sector has real relief (balkas on the steppe, the hills the maps
  named, a volcano on Iwo Jima), so crests hide men and high ground sees over the hedges. Buildings
  have floors: snipers in church towers, machine guns at upstairs windows, cellars against the
  shelling. No two are the same shape: longhouses and lean-tos, L, T and U plans, courtyards,
  chamfered corners, terraced rows and back alleys; roughly one field in six holds a rare set piece
  (an overrun airstrip, a flooded crossing, a field hospital, a burnt wood).
- **Places worth fighting over**: every sector has its landmarks, by country - a windmill on its rise,
  a railway halt with goods wagons on the siding, a château behind its park wall, the village cemetery,
  a brickworks chimney, a quarry, a slag heap, the grain elevator and the kolkhoz on the steppe, a
  coconut plantation and a mission church in the Solomons, a shrine behind its torii on Okinawa, a
  pagoda, a desert fort and a marabout's tomb, a castle on its hill, a lighthouse above the beach, a
  Würzburg radar station, a landing ground, an oasis, a sawmill, a tank farm that goes up in flames.
  Calvaries stand at the crossroads, the memorial to the last war in the square. Between them lie the
  country's own furniture: rail sidings and junctions, canals and lock gates, sunken lanes, kilns and
  charcoal burns, sheepfolds and hop gardens, terraces and floodwater, supply points, aid posts and
  prisoner cages. They're real terrain and they're the objectives.
- **Ground you can read**: what you can't walk through stands up out of the ground with a dark rim and
  a shadow (trees, palms, hedgerows, walls, wagons); undergrowth, crops and rubble lie flat. The look
  says the going ("Very slow going (x2.6 the time) - you can't see into it"), and `X → Read the ground` tints the ground:
  red for no way through, amber for slow.
- **Command at every level.** Orders travel by voice, hand signal, radio, relay or runner, and
  arrive late or not at all. When your leader falls, the next man takes over, and sometimes that's
  you. Promotion, battlefield commissions, and each nation's medals.
- **Battle drills by army and training.** A German leader with the skill is taught Schwerpunkt and
  the Stosstrupp, a Soviet one maskirovka and echeloned assault, a British one bite and hold; the
  player and the AI both use them. Unavailable drills stay listed with what opens them up: practice,
  rank, the right unit, the right ground.
- **The war above the war map.** At general rank the theatre direction is yours: priority of supply
  and air, armour to your front, press or stand fast, relieve a commander - and the standing option
  to tell the head of state the plan is wrong, with the political bill that follows.
- **The roads behind the line** are full of convoys, columns and ambulances, and cutting them starves
  the front they feed, on the war map and in its battles. Orders come several at a time, each with
  who gave it, when it's due, and the reward and punishment your army really used. Autopilot that does
  your actual trade (a medic to the wounded and back to the aid post, a fitter to the broken track, a
  damaged tank to the shop), and an optional succession mode: die, and carry on as someone else on the
  same battlefield.
- **Every trade has its orders and its record.** Medics are sent to carry casualties out, sappers to the wire,
  fitters to broken vehicles, signallers with messages; the section's steady hand to a shaken man. Doing the
  trade counts toward promotion. Sections remember their dead, replacements arrive green and are looked at,
  and a beaten unit is relieved and made up rather than left to melt.
- **Orders arrive through people.** A trusted leader with rope finds a better line and says so; a frightened
  one may balk until insisted on; bad channels put the reference wrong. You learn who to trust.
- **A name, for as long as the world lasts.** What you do makes a reputation: the section talks, then names
  you; the enemy lists you, hunts you, and gives your front a wider berth. Prisoners have heard of you.
- **The lull after a fight**: wounded, pouches, tags, the enemy dead searched, a sentry out - real chores that
  a fresh contact cuts short. The field manual (`K`) adds pages as the ground teaches them.
- **Buildings have floors.** Every storey is a separate plan with its own walls, windows and stairwell. You can
  see over hedges from upstairs and down into the street; windows and parapets are cover; shells and bursts of
  fire open holes and a man over one falls. City maps stack the houses four floors deep, with cellars, tram
  lines, wire and barricades. The panel names your floor and the tiles say what you stand on.
- **Difficulty is a setting, not a mood.** Recruit to Realistic move enemy training and eyes, enemy resolve
  and your bleeding; Custom exposes the numbers. Ironman is one life and one file. Advanced settings are behind
  a warning and go all the way down to simulation radius and save internals.
- **Each run has a name, a slot and a record.** Your runs on the menu; Save a copy; an after-action report
  written beside the diary, compared with your earlier runs, and a run code to fight the same ground again.
- **A first hour that assumes nothing**: kit at the stores, five rounds on the zero board, the sergeant, then
  a patrol into a real fight. Promotions come faster in a hard fight, because witnessed kills and taken
  ground are reported as they happen.
- **Squad orders queue** (Shift+O), pin with their distance, and cancel with Backspace. Missions sometimes have
  a second act - hold what you took, or break off if the section is ground down.
- **Ambience by ground and hour**: birds in the hedge, tin and doors in the streets, surf, the canopy, and a
  hush at night. Packs now add items, vehicles, roles and missions, with an in-game Content screen and a
  checker tool.
- **Weather with warning**, stand-to at first and last light, high contrast, reduced motion, a screen-reader
  feed, longer message pauses and content packs ([schema](docs/PACKS.md)). Saves are versioned and kept with a
  spare copy.
- **The enemy has a commander with a temperament and a memory.** He patrols quiet ground, shoots in his
  assaults, counter-attacks what he loses and relieves what he breaks - with real troops and real shells.
- **A diary and a camera.** The run is written down as it happens and copied out at the end; photographs
  taken with a camera are described as the man would remember them.
- **Bravery and its opposite move the men who see it.** A man who stands up and kills at ten yards, or
  goes out under the gun for a mate, steadies the section - and the player's own acts count. A man who
  throws his rifle down and runs takes the edge off everyone near him; an officer with his hands up
  reaches half the line, delays the orders in the air, and is worth more than a private.
- **Prisoners are worth more than a name and number.** Search them, then take them to one side: a
  cigarette, a mug of something hot, his mates out of earshot, and - when he is stubborn - a little
  pressure. A frightened private gives a section; a frightened officer gives a marked map or the hour
  of the counter-attack. If you are taken, the other side does the same to you, and what you say buys
  soup and warmth.
- **Talk to anyone, and listen to the war**: every soldier has a home, a family and an opinion of you;
  ask him how he's holding up, what he's seen, for a smoke or a trade; get a prisoner to talk. In a fight
  the wounded scream in their own language and their buddies shout their names; in a lull men share
  cigarettes, trade, pray and hum songs from home. Serve in the division of your choice - the Big Red
  One, the Desert Rats, Rodimtsev's Guards, Großdeutschland - with its real regiments and commanders.
- **An interface you can read at a glance**: the panel draws your body with its wounds and dressings,
  your stance behind real cover, the rounds you know are in the magazine, the sky and your watch. The
  kit screen draws every item, aiming shows a sight picture, and the war map is an inked map sheet.
  All the words stay beside the pictures.
- **Squads fight by the manual**: section leaders call targets, the machine gun first; being shot at is
  contact whether or not anyone's seen the shooter; teams fire and move in rushes from cover to
  cover; smoke goes down in front of a machine gun; defenders hold their fire until the attack is
  close; tanks keep pace with their infantry and turn their front armour toward the gun that can
  kill them.
- **Behind the wire**: guard a prisoner-of-war camp or a German concentration camp. Roll calls,
  work parties, parcels, selections, and the choices a guard actually had. Prisoner escapes, civilian
  deaths, shelled towns and shot prisoners go on an honest ledger, and the SS book rates them
  differently from the line.
- **Kinds of war**: front-line battles, the big push, holding the line, tank battles, street fighting,
  river crossings, counter-attacks, road ambushes, tank hunting, mine clearance, night patrols,
  commando raids, agents behind the lines (SOE, OSS, Jedburghs, the Cichociemni, partisan organisers,
  Abwehr and Greif) with covers, silenced weapons, suitcase radios, detector cars and night supply
  drops from real special-duties squadrons, resistance bands, encirclement, the
  rearguard, captivity and escape; at sea, surface actions, carrier battles, convoys and submarine
  patrols; in the air, fighter sweeps, interceptions and bomber raids.
- **Basic training on a real range**: the main menu's **Drill** puts an instructor and three dummies
  in the rear and teaches movement, looking, cover, the weapon, fire, reloading, a dressing and the map,
  then gives each role its own trial with the kit you chose. It is a whole battle type, not a slideshow.
- **Waiting without mashing keys**: `Z` waits until something happens, for a set time, till dawn or
  till new orders. **Pass time regardless of events...** continues for up to a day despite combat,
  wounds or orders. Every second is simulated for everyone, with drawing batched for speed.
  Any key cancels; death or succession ends the wait. `N` sleeps for real: depth, beds and blankets,
  sentries and relief, sleep debt, grogginess, and the firing, footsteps, cold and shaking that wake you.
- **Weather with consequences**: storms, blizzards, wind, rain and snow change visibility, sound,
  exposure, shooting, flying and sailing. Mud, flooded trenches and drifts persist after the sky clears;
  rain, wind and thunder are audible, with shelter and waterproof kit making a difference.
- **The home front on both sides**: more intact inhabited country deeper behind the lines, with
  workshops, hospitals, power stations, food stores and railway yards. Civilians flee the fighting,
  need relief and can be escorted to care. Capture preserves undamaged civilian facilities.
- **Finite supply and counterintelligence**: stores feed repairs, medicine, ammunition draws and fuel;
  road routes, convoys and transport sorties replenish them. Security troops investigate sightings and
  wireless bearings, check movement papers and hunt saboteurs. Twelve more aircraft, eight more ships,
  eleven terrain types and thirteen items support these systems. See [the expanded systems](docs/SYSTEMS_EXPANSION.md).
- **Honest time.** Aiming takes time, recoil throws off the next shot, captured weapons are clumsy
  until you learn them, breath and fatigue and load govern your speed.
- **The same rules for everyone.** Pace, breath, cold, heat, stealth and wounds apply to every
  soldier on both sides. Snipers in ghillie suits, lying still in the right grass, may never be seen.
- **Bases behind the line**, run by real people at real posts: the adjutant with your next orders
  (dispatches, patrols, rejoining the line, guard duty), the clerk with your pay and your mail,
  the armourer, the cook, the chaplain, the MPs, the port director with the boat back to your ship.
- **The navy between battles**: win, and she's sent on to the next job, or back to base to refuel,
  rearm and repair while you go ashore on liberty. Be back aboard by 0500.
- **Fire support that exists.** Every shell and aircraft belongs to a real unit: named batteries at
  the artillery positions, a mortar platoon with each battalion, warships off the beach, squadrons at
  their airfields. Calls go to one that can reach and has rounds, or the answer is no. Find their
  guns, silence them, or serve one yourself on the gun line.
- **Tanks that need looking after**: thrown tracks the crew spend half an hour hammering back on,
  engines and guns that need fitters, racks that run dry. Ammunition trucks come up from the rear
  when it's quiet; infantry lend a hand, ride on the engine decks, and get sent to carry shells.
  The motor sergeant will give you a truck and the tanks to take it to.
- **Vehicles made of parts, not hit points**: a broken track stops a tank moving but not shooting, a
  jammed turret means swinging the hull to aim, smashed sights mean open sights, a crewman hit leaves
  his seat empty until another climbs across. Crests, berms and low cover give real mechanical
  hull-down protection (deflecting lower-hull hits and shifting exposed fire onto the turret), and
  smoke dischargers (`t` or `e`) screen your withdrawal. Hover over one to see its state (the enemy's:
  only what shows). What you see from a tank depends on your seat and whether your head's out of the
  hatch.
- **The real sun and moon**: every battle has its place and its clock, so a dawn attack starts in the
  half-light it really started in, and the D-Day drop goes in under a full moon.
- **Everything around you in a list** (`V`, as in Cataclysm), and **everyone armed as their army
  armed them**, down to the medic who goes unarmed and trusts the red cross.
  Compatible ammunition and magazines are marked green **[P]** for your primary, blue **[S]** for your
  secondary or holstered weapon, and violet **[P/S]** for both.
- **Quotes with provenance.** The title and the death screen carry real lines from the war, matched
  to how you lived and died - Patton on the Garand, McAuliffe at Bastogne, the man on the ramp. Each
  is attributed with a factual line on who he was. The death screen also guesses what it may come to
  for the men and the ground you leave.
- **Diegetic.** Menus open from your soldier. Without a watch you don't know the time; without a
  map or compass, sounds are vague and objectives are wherever your sergeant points.
- **Everything is generated**: the battlefields, the sprites (painted by code, soldiers drawn from
  what they're actually carrying), and every sound.

## Documentation

- [**The manual**](docs/GAMEPLAY.md): everything the game does.
- [**Controls**](docs/CONTROLS.md): every key and click, screen by screen.
- [**Survivability proposals**](docs/SURVIVABILITY_DESIGN.md): longer lives through preparation and squad support.
- [**How it's built**](docs/ARCHITECTURE.md): the simulation, the AI, the war at sea, the renderer.
- [**Working on it**](docs/DEVELOPMENT.md): running headless, tests, the fuzzer, making these GIFs,
  adding weapons, ships and battles.

## Credits

Built on [python-tcod](https://github.com/libtcod/python-tcod) and SDL. The AI follows RogueBasin's
[The Incredible Power of Dijkstra Maps](https://www.roguebasin.com/index.php/The_Incredible_Power_of_Dijkstra_Maps).
Inspired by *Cataclysm: Dark Days Ahead*. Fonts: DejaVu Sans Mono and libtcod's bitmap sheets (see
[`assets/CREDITS.md`](assets/CREDITS.md)).
