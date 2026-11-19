# FOG OF WAR: notes for agents

A WWII roguelike on python-tcod. About 83,000 lines of Python in `fow/`, so read the module, not the package.

- **Where things are:** the module map at the end of `docs/ARCHITECTURE.md` (one line per module). Content is
  data in `fow/data/` (items, vehicles, nations, theatres); item pictures are painters in `fow/icons.py`.
- **The ground has no squares.** `terrain.py` answers for any world coordinate; `mapgen.Gen` makes a piece
  from those answers, so a piece must come out the same however the ground is cut (`tests/test_world_without_boxes.py`
  checks it tile for tile). A new layer reads the world (`self.noise`, `self.rand`, `self.cid`/`c.land`), never
  `self.rng` or the sheet's edges; only what stands wholly inside one sheet (a landmark, a depot) may use them.
  The line between the sides is `game.front()` (`front.py`), not an edge of anything. An order's effect is
  settled in `maneuver.py` and drawn by `planview.py`: change both together, so what is shown stays what happens.
  The war map is `sitmap.py` (what the player's map has been told, never the truth).
- **People look like themselves:** `looks.of(a)` is a person's face and build (seeded from who he is, never from
  `game.rng`); `faces.py` paints the portrait from it, `figures.py` the map figure. A new state a face should
  show goes in `looks.state`. Who is a woman is `women.py` (a roll by nation, post, unit and year from
  `data/women.py`, never a name); everyone's body is `a.physique` (`physique.py`: height, mass, strength), and
  what a body can carry, drag or hold steady comes from it, not from sex.
- **Biggest files** (read them in ranges, and grep first): `play.py` (in-battle input and UI), `game.py` (turn
  loop, sound, saves), `ui.py` (app shell, menus), `ai.py` (squad, soldier and vehicle AI), `mapgen.py`.
- **Headless:** `SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy`, and always `FOW_HOME=<scratch dir>` so a run
  never touches the real save in `~/.fogofwar`. `docs/DEVELOPMENT.md` has a runnable snippet and `FakeApp`.
- **Tests:** `.venv/bin/python -m pytest -q tests` (parallel by default, about 40 seconds; `-n0` for serial
  debugging, `--deselect tests/test_smoke.py::test_every_theatre_starts_and_runs` skips the slowest one).
  After interface or AI changes also run `tools/fuzz.py bocage44,kursk43 1 300`; after interface changes,
  `tools/sweep_screens.py` too (every key, menu entry and screen it can reach from forty-odd situations, each
  drawn in sprites and in text, keys sent through `App.dispatch`; it prints a `--replay` line for anything that
  breaks, and `tests/test_screens_open.py` runs its `--quick` cut). A test builds the situation
  it is about with `tests/scene.py` (`field()`, `tank()`, `wounded()`, `post()`...), never "seed N happens to
  have one"; keep tests few and about behaviour, not prose or tuning numbers.
- **New content:** drills live in `doctrine.py` (nation/rank/skill gated, mods read by `ai.py`); camps in `camp.py`;
  politics in `politics.py`; quotes in `quotes.py`; autopilot trades and survival in `jobs.py` (the player only,
  called from `ai.soldier_act`), every man's food, water, dressings and sleep in `needs.py` (one loop for NPCs and
  the autopilot player; `sustain.tick` flags who is asked), sleep and rest in `sleep.py` (a section's routine
  and its sentries are `garrison.py`), and vehicle
  repair seeking in `maintenance._seek_repair`; trade duties in `trade.py`, section memory in `bonds.py`, the
  enemy commander in `opponent.py`, the rear in `rear_cycle.py`, and the diary in `diary.py`; command reception
  in `friction.py`, reputation in `renown.py`, the lull in `consolidate.py`, the manual in `manual.py`, fronts in
  `weather_director.py`, packs in `packs.py`, assault landings in `landing.py` (the plans are `LANDINGS` in
  `data/theatres.py`; `game.landing` is None everywhere else); unprompted cooperation in `comrades.py` (event-driven: called with
  the man concerned, never a scan) and what rank brings in `staffwork.py`. How good a man is at anything is `skills.effective(a, ability)`
  (aptitude, training, rank, times his condition today); how well a decision gets made is `judgement.py`
  (the AI asks it before deciding; it never decides for the player); learning is `skills.learn(game, a, deed)`. Storeys are separate plans in `floors.py` (`soldier_at` is the
  ground store only; `soldier_at_z` and `actor_at/set_actor_at/pop_actor_at` carry upper floors). Difficulty is
  `difficulty.py`; run slots are `runs.py`/`runcode.py`; the after-action record is `reportcard.py`; the first
  hour is `enlist.py`; map marks and the map sheet are `marks.py`/`mapui.py` (marks live on `game.map_marks`
  in world coordinates). Saves are versioned (`Game._migrate_save`, `.bak` fallback): bump
  `SAVE_VERSION` when adding a field an old save needs. Re-run
  `tools/longplay.py 2000` after AI or simulation changes.
- **Speed:** `tools/benchmark_world.py --save ~/.fogofwar/save.pkl --turns 150 [--profile out.prof]` copies a
  save and times real world turns; `FOW_CODE_ROOT=<old checkout>` gives a baseline. The moving world
  (`streaming.py`) reframes between turns; anything that forces a reframe every turn is the usual cause of a
  long game slowing down.
- **Style:** comments are sparse, plain and in the game's voice; parenthesised asides explain why. Match the
  surrounding code. Keep the simulation's random-draw order unless a change means to alter behaviour.
