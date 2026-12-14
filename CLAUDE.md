# Soundstage Games

A Python framework for building self-voicing, accessible audio games. Published on PyPI later as soundstage-games, imported as soundstage_games. MIT licensed. The full plan lives in Design/soundstage-games-design.md, which is the source of truth for decisions. Read the relevant section of it before building anything new, and update this file whenever something gets built or a plan changes.

Some features were designed after the Main design was written, so they live in their own .md file in Design/ to keep things tidy. Features that are in their own file explain how the feature is supposed to work in detail.

The Soundstage Games framework is designed for individuals who are completely blind and use a screen reader. Every feature has to work by ear and keyboard alone, and describe anything visual in words.

## Keeping this file public-safe

This file is tracked and public on GitHub. It holds only what any contributor needs: rules, commands and how the framework works. Personal notes (who tested what, people's machines, folders and workflows, what's waiting on whom) go in CLAUDE.local.md, which is gitignored and read alongside this file. Never put hostnames, home folder paths or other private details in tracked files, commits or issues.

## Rules for framework and game code

Games never import pygame. Only the Engine layer (app.py, keys.py, mixer.py and captions.py) touches pygame. If a game would need pygame, that's a gap in the framework to fill.

Speech goes through a Speaker, never straight to pyttsx3 or speech-dispatcher. speak(text) interrupts by default, and interrupt=False queues.

Keys reach screens as KeyEvents with plain names like "up", "enter", "page down", "f1", letters and digits, never pygame codes.

Every feature gets headless tests: App(..., headless=True) uses SDL's dummy driver and a RecordingSpeaker, app.press("down") simulates keys, and app.speaker.history holds what a player would hear, and app.mixer.history lists every sound played by name.

Every number the framework or a game speaks goes through Number (src/soundstage_games/number.py), so it's spoken in words, like f"{Number(3)} of {Number(7)}" for "three of seven", never as raw digits.

Speech errors must never crash a game. Broad exception catches in speech.py are on purpose and marked with noqa comments.

Keep code simple and readable over clever.

Every module, class, function and method in src, examples and tools gets a docstring and full type hints (every argument and the return, including -> None). Docstrings open with a plain sentence saying what it does, then list the details in Google style sections, each only when it applies: Args: (one line per argument, name then a colon then what it is), Returns: (what comes back), and Raises: (which errors and when). Example:

```python
def pan_volumes(pan: float, volume: float = 1.0) -> tuple[float, float]:
    """
    Turn a pan and a volume into left and right volumes.

    Args:
        pan: -1 for left, 0 for centre, 1 for right.
        volume: From 0 to 1.

    Returns:
        The (left, right) volumes.
    """
```

Files use from __future__ import annotations when a hint names a class defined later or one imported only under TYPE_CHECKING (to avoid circular imports, like Screen and App). Use Any only when a value really can be anything, like a setting's value. Tests are exempt for now (their names say what they check). This finds anything missing:

```bash
uv run ruff check src examples tools --select D1,ANN --ignore ANN401
```

## Commands

```bash
uv sync
```

```bash
uv run pytest
```

```bash
uv run ruff check src tests examples tools
```

```bash
uv run python examples/stack_demo.py
```

```bash
uv run python examples/sound_demo.py
```

```bash
uv run python examples/ui_sounds_demo.py
```

```bash
uv run python examples/menu_demo.py
```

```bash
uv run python examples/walk_demo.py
```

```bash
uv run python examples/footsteps_demo.py
```

The project runs on Python 3.14 locally but supports 3.11 and newer, for older devices and operating systems, like a Raspberry Pi or an older Windows computer. The version number lives only in pyproject.toml; the package reads it from installed metadata.

## Committing

Lint first, commit the real changes, then run ruff format and commit any formatting changes separately as "Format code with Ruff". Every commit message includes an AI disclosure line. Never commit .DS_Store or CLAUDE.local.md.

## What's built so far (updated December 13, 2026)

Phase one core is done:

src/soundstage_games/speech.py has the Speaker base (speak, silence, set_muted, history capped at 200, last), Pyttsx3Speaker (external loop mode, isBusy polling each frame with a word-count estimate as backup, macOS run loop pump, prints instead of crashing if pyttsx3 fails), SpeechDispatcherSpeaker (Linux: talks SSIP to speech-dispatcher over its Unix socket with one connection, cancels with CANCEL self, knows when speech ends from real end and cancel events, reconnects if dropped, no subprocess except a one-time speech-dispatcher --spawn if it isn't running, speaks at SSIP priority message like Orca because the default text priority waits until Orca stops talking, and sends CANCEL all once on the first connection so Orca goes quiet when a game launches), RecordingSpeaker (silent, counts silences, for tests), and default_speaker(), which picks speech-dispatcher on Linux and pyttsx3 elsewhere. Avoid subprocess for speech where possible, because PyInstaller-built apps get a tiny PATH and can't find programs like Homebrew's. pyttsx3 2.99's Linux espeak driver can't run in external loop mode and blocks while speaking, which is why Linux doesn't use it.

src/soundstage_games/keys.py has KeyEvent (key, text, shift, control, alt, command, plus primary, which is Command on macOS and Control elsewhere) and translate(), which turns pygame keys into framework names and ignores unknown keys. Left and right Control both become "control".

src/soundstage_games/app.py has App, which takes the game's title, artist, copyright and license, owns pygame, runs the loop at 60 frames a second, pumps speech, and silences speech on either Control key. It also has headless mode and press(). Speech uses default_speaker() unless a game passes its own.

src/soundstage_games/screens.py has Screen: pushing speaks its title through announce(), only the top screen gets keys, Escape pops back, popping re-announces the screen underneath, and popping the last screen quits.

examples/stack_demo.py is a tiny game with rooms, using no pygame. It's been tested out loud on macOS, and speech and interrupts work well.

Phase two so far (December 8, 2026), with NumPy and SciPy now dependencies:

src/soundstage_games/synth.py has Synth, which knows its sample rate (44,100 by default) and holds the running game's building blocks as methods: length and time, seeded noise, tone with optional harmonics, Butterworth filter plus lowpass, highpass and bandpass (cutoffs too high for the sample rate are nudged under half of it instead of crashing), envelope (attack then exponential decay), swell, sweep with a curve, bell (sine plus a 2.76 times overtone), stereo, centre, spread with a width, place (a wave at a time offset in silence), loop (crossfades extra tail into the start for click-free loops), reverb (convolution with a fading noise burst, which makes the result longer by the tail), and finish (normalize to a peak, 4 millisecond fades, float32). The same seed always gives identical output, and tests check it.

src/soundstage_games/mixer.py has Mixer, Handle, pan_volumes (equal-power panning from the running game), to_stereo_int16 and resample (SciPy's resample_poly). Mixer.load takes a name and either a WAV path (pygame converts it) or a NumPy array, mono or stereo, float or int16, at any sample rate, resampled to the mixer's. Sounds loaded before the mixer starts are prepared when it does. play(name, bus, volume, pan, loop, fade_in) returns a Handle with stop(fade_out), volume, pan, loop, levels (the left and right volumes last sent) and is_playing, which checks the channel still holds its own sound since pygame reuses channels. Buses are ui, effects, ambience and music, and set_bus_volume changes playing sounds too. Volume, pan and bus volume changes glide instead of jumping, since jumps are audible: a small Glide class slides each value to its target in a set time, 0.1 seconds by default (DEFAULT_GLIDE), and App.step calls mixer.update(seconds) every frame to move them along. handle.pan and handle.volume report the target, handle.levels what's playing now. set_pan, set_volume and set_bus_volume take a glide time, and 0 jumps. pygame.mixer starts in 16-bit stereo with allowedchanges=0, so the rate is exactly what was asked. Every play is logged in history (capped at 200) even with no sound device, in which case the Mixer prints a note and stays quiet instead of crashing. pygame's Channel.get_volume doesn't report stereo levels, which is why Handle keeps its own levels for tests.

Mixer.load also takes a list of sources, which become variants of one name, and play takes variant= (counting from 0). history logs the plain name whichever variant plays.

src/soundstage_games/sounds.py has SoundRegistry, which the App owns as app.sounds. Games call app.sounds.register(name, source, caption, description, bus, volume, variants, seed) and app.sounds.play(name, pan, volume, loop, fade_in), never mixer.load. A source is a recipe (a function taking the Synth and a seed and returning a wave), a WAV path, an array, or a list of paths and arrays as variants. A recipe with variants=n is made with seeds seed through seed plus n minus 1. Play picks a random variant, skipping the last two heard (AVOID_RECENT), or fewer when there are fewer variants. Play volume multiplies the registered volume. Registering a name again replaces it, except that builtin=True never replaces a game's own sound, so game overrides always win. Sounds are made in App.start (load_all), or right away if registered after. Playing a registered sound before the game starts raises a RuntimeError that explains sounds are made at start.

src/soundstage_games/cache.py has SoundCache, which keeps rendered recipe waves in .npz files in ~/.soundstage/cache (App takes cache_folder to change it; headless Apps use no cache unless given a folder, so tests never touch the real one). Files split as builtin-<first part of the name>.npz for built-ins (builtin-ui.npz, builtin-footstep.npz) and game-<title>.npz for each game, with themes to come as their own files. Each wave's key hashes the recipe's fingerprint (its name, the whole source file it's in, and synth.py's source, or its compiled code in built apps without source), the seed and the sample rate. A helper in another file of the game isn't covered, so delete the cache folder after changing one. Saving drops waves nobody asked for (except for sounds registered late, which keep the rest), skips the write when nothing changed, and swaps in a finished temporary file so a quit mid-save can't break it. Unreadable or unsaveable caches print a note and never crash. Only recipes are cached; files and arrays aren't. On a Raspberry Pi (December 10, 2026), all tests passed, and making the sound demo's sounds took 0.062 seconds cold and 0.020 cached, but most startup time is importing the framework (about 0.9 seconds, mostly SciPy and NumPy) and starting the mixer (about 0.3 seconds on the dummy driver). Loading SciPy only when a sound must be made is a possible later speedup. entry(name) and entries() give captions and descriptions for the caption view and sound tutorial.

App now takes sample_rate, owns app.mixer, app.synth (matching rates) and app.sounds, starts the mixer and makes every registered sound in start() and shuts down in shutdown(). run() plays a short rising two-note ready chime (ui.app.ready, from ui_sounds.py) on the ui bus before pushing the first screen, on every platform, so players know the game has loaded. Headless mode uses SDL's dummy audio driver, so the real Mixer runs in tests. App.start does the slow work first (mixer start and making every sound) and only then opens the window, paints it black once with display.flip and pumps events, because Orca took a while to focus the window on the Pi. The Pi's desktop is Wayland, where a window that has never shown a picture isn't really shown and can't take focus, and a window that's open but busy can't answer the desktop. The window repaints on WINDOWEXPOSED or VIDEOEXPOSE events, but not every frame, to save the Pi's processor. On macOS, VoiceOver also froze for a second or two when Command Tabbing into the game, because pygame's clock sleeps between frames and VoiceOver's long string of questions each waited for the next frame. So on macOS App.run waits for each frame inside the main NSRunLoop (macos_run_loop and wait_in_run_loop in app.py), which wakes the moment VoiceOver asks something; it falls back to time.sleep if the run loop has nothing to listen to, like in headless tests. Other systems still use pygame's clock. Of four versions tried by ear, only the run loop wait fixed it; repainting every frame and leaving out pyttsx3 didn't. The focus fix has been tested on the Pi.

src/soundstage_games/ui_sounds.py has the built-in interface sounds, all Synth recipes registered by register_ui_sounds as built-ins on the ui bus with captions and descriptions, which App.__init__ calls: ui.app.ready, ui.menu.move, ui.menu.wrap, ui.menu.select, ui.menu.open (submenu), ui.menu.back, ui.dialog.open, ui.dialog.close, ui.focus.move (Tab between controls), ui.button.press, ui.checkbox.checked, ui.checkbox.unchecked, ui.slider.tick, ui.combo.change, ui.text.type (6 variants), ui.text.space (3, a little lower, like a real space bar), ui.text.password (4, a soft pitched keypad tap), ui.text.backspace (3 variants), ui.console.submit, ui.edge (the running game's wooden bonk), ui.error and ui.nothing. The menu four are the running game's blips. Rising means forward or yes, falling means back or no, clicks mean keys and buttons, a low wooden bonk means a wall, and ui.nothing is a louder mid-range sinking bloop so it never sounds like the wall. click() starts after 5 milliseconds of silence because finish() fades in the first 4, which would soften a click's snap. The slider tick has one pitch for now; pitch following the value is decided when the Slider is built in phase five. The sounds were a little quiet under a screen reader, so ui_sounds.py has LOUDNESS = 1.7, which lifts every ui sound together (about 4.6 decibels) through its own finish() helper while keeping their balance; the loudest peaks at 0.68. Most are still first drafts. Decided for phase five: TextBox plays ui.text.space for spaces, and password fields never speak star: typing and arrowing over characters play ui.text.password, Backspace plays its sound without naming the character, and reading the field says how many characters it holds (see the TextBox section of the design doc); Tab and Shift Tab play ui.focus.move.

examples/ui_sounds_demo.py lists every ui sound: up and down say each caption, Enter or Space plays it, D reads its description, Home and End jump.

examples/sound_demo.py registers every sound as a recipe and plays the running game's menu blips, a bell, a falling whistle, a knock with reverb, a gravel footstep with 8 never-repeating variants on the 8 key, and a looping wind that the arrows pan and the ambience bus turns up and down.

Groundwork for later phases (December 11, 2026): src/soundstage_games/typed.py has Typed, a descriptor that only accepts one type and raises a TypeError naming the attribute and the type it got. AccessibleObject uses it so names and descriptions are always strings. examples/typed_demo.py shows it catching mistakes, and tests/test_typed.py tests it. src/soundstage_games/accessible_object.py has AccessibleObject with the object tree: parent, children (a tuple, changed only through add_child and remove_child, which move a child from an old parent and refuse loops), ancestors for F2, and descriptive_position worked out from the parent as "3 of 7" instead of passed in. spoken_description joins name, role, value and position with periods and uppercases only each part's first letter, because screen readers don't pause before a lowercase sentence. tests/test_accessible_object.py tests it. The frame timing test in tests/test_app.py prints its timings and warns instead of failing, since GitHub's shared machines are sometimes slow. src/soundstage_games/settings.py is a first draft of settings (a Setting base class with list, slider and true or false settings, and a Settings holder that saves and loads JSON), not wired into App yet. tests/test_settings.py tests it. One known issue is marked as an expected failure there: a slider whose range isn't a multiple of its step can never reach its maximum, because _snap rounds it back down, and the fix isn't decided yet.

Phase three started (December 11, 2026). App has timers: app.after(seconds, callback) returns a Timer with cancel() and waiting, and App.step calls update_timers(seconds) each frame, right after mixer.update. Tests move them with app.step or app.update_timers. App.pop(prefix) and Screen.announce(prefix) say something first in the same breath, like "Menu closed. Options. Menu item. 2 of 3", so the re-announcement doesn't cut it off; screens.joined() joins non-empty parts with periods. Screens that override announce should accept prefix (the older examples don't yet, which only matters if a menu closes onto them).

MenuItem, Submenu and Menu live in accessible_object.py (tests/test_menu.py). MenuItem(name, on_activate, hint, plus any AccessibleObject trait) has role "menu item", and on_activate is called with the item. Submenu(name, menu, hint) is a MenuItem with role "submenu" that opens menu, spoken like "Options. Submenu. 2 of 3", because it's clearer by ear; Menu.add_submenu makes one. Menu is both a Screen and an AccessibleObject (role "menu"); its items are its children, added with add_item, add_submenu or add_child. Opening says "{title} menu" plus the first item, and every opening starts at the top. Up and Down move and wrap (ui.menu.move, ui.menu.wrap), Home and End or primary plus Left and Right jump to the ends, a letter or digit with no Control, Command or Alt jumps to the next matching item and wraps (ui.nothing if none), Enter plays ui.menu.select and calls on_activate quietly, Enter or Right Arrow on a Submenu plays ui.menu.open and pushes it, Escape and Left Arrow both close a submenu with ui.menu.back and "Menu closed" (decided December 12, 2026). The bottom menu ignores Escape and Left, so a game can't be quit by accident. Coming back to a menu says only the focused item. Hints wait for speech to finish, then count down hint_wait_time seconds, then speak queued (interrupt=False), only if the menu is still on top and the item still focused; any key but a lone modifier cancels the waiting hint. This uses app.after(seconds, callback, after_speech=True), whose countdown only starts once speaker.is_speaking is False and starts over if speech begins again. RecordingSpeaker has a speaking flag tests set to pretend speech is still going. examples/menu_demo.py is a playable main menu with Start Game, an Options submenu, About and Quit.

Key repeat is built (December 11, 2026). keys.py has KeyRepeat (REPEAT_DELAY 1 second, REPEAT_INTERVAL 0.25, then FAST_REPEAT_INTERVAL 0.125 after FAST_REPEAT_AFTER 5 seconds of repeating), and KeyEvent has repeat, True for repeats. Only the last key pressed repeats, and lone modifiers never do. The App feeds it KEYDOWN and KEYUP, sends due repeats each frame in step, stops it on WINDOWFOCUSLOST, and calls the top screen's key_released(key) when the held key comes up. app.press is now a tap (down then up); app.hold(key) and app.release(key) test holding. Screen's Escape ignores repeats. Menus repeat only Up, Down and letters, playing the move or wrap sound each time without speaking or hinting, and speak the landed item (then its hint) in key_released. Holding Enter or Escape in a menu only acts once.

src/soundstage_games/number.py has Number (December 11, 2026). str(Number(x)) gives words: "forty-two", "one thousand, two hundred thirty-four", "two point five", "negative zero point seven five". A Number keeps its exact value for math and comparisons and rounds only when spoken, to places decimal places (2 by default, 0 to MAX_PLACES, which is 10) with halves going up, so Number(3.14159, places=4) says "three point one four one six" and tiny negatives say "zero", never "negative zero". Math answers keep the left side's places. Values must be under one decillion, and reject True, False, infinity and NaN. Numbers add, subtract, multiply, divide and compare with each other and with plain numbers. It's exported from the package, and menu positions now speak as "Options. Submenu. Two of three". The examples' spoken numbers use it too. tests/test_number.py tests it.

tools/speech_event_demo.py is the standalone pyttsx3 event tester from the phase one learning item. Speech interrupts cleanly on macOS.

Phase four (December 12, 2026):

app.py now has Timers, a group of Timers that wind down together (App keeps app.timers for app.after; a GameArea keeps its own). App tracks app.held_keys (cleared when the window loses focus), and every key coming up reaches the top screen's key_up(key), with key_released still only for the repeating key. Screens get on_covered and on_uncovered (called before announce when they're on top again). App.pop_through(screen, prefix) pops everything down to and including screen, then announces once.

src/soundstage_games/mixer.py: Mixer.load(..., muffle=True) also keeps a muffled copy of each variant (muffle(): a gentle 700 hertz low-pass, MUFFLE_CUTOFF, rescaled to the original's peak, from the running game). play takes muffled= and record= (False leaves it out of history). Handles have pause() and resume(), and Mixer has pause_buses, resume_buses and stop_buses(buses, fade_out), which stops every sound on some buses.

src/soundstage_games/positional.py has Listener (x grows east, y grows north, facing is a compass bearing: 0 north, 90 east; move_to, turn, relative), place() giving a Placement of pan (side over distance), volume (the running game's curve, closeness to the 1.6, with a 0.12 floor that fades out over the last tenth of hearing_distance, which defaults to 20) and behind (0 at the shoulder up to 1 straight behind; volume drops to BEHIND_VOLUME 0.45 straight behind), and PositionalSound, which plays the bright and muffled copies together and crossfades them linearly by behind, gliding as things move. SoundRegistry.play_at(name, listener, x, y, ...) makes one, logged once in history. register() takes positional=, which defaults to True for the effects and ambience buses (POSITIONAL_BUSES), so those get muffled copies; other sounds placed with play_at still pan and fade, just without muffling. SoundRegistry.play also takes muffled= for games that work out positions themselves.

src/soundstage_games/game_area.py has GameArea. Games pass on_key, on_key_up and on_update functions or subclass and fill in those methods. It has is_held(key), play (tracked so it stops when the game closes), play_at, after (game timers that stop while paused), footsteps(surface), add_pause_item, listener and hearing_distance. escape="pause" (default) opens PauseMenu: "Pause menu. Resume. Menu item. One of two", with game items between Resume and Quit; Quit is "Quit to main menu", or "Quit game" when the GameArea is the bottom screen. Escape in the pause menu quits the game (pop_through, back to the main menu), and Left Arrow there does nothing so it can't resume by accident. escape="exit" leaves at once, and escape="game" hands Escape to on_key. The game only hears on_key_up for keys it heard go down (GameArea._keys_down), so the Enter that picks Resume never reaches it, and any key the game was holding that came up while paused is sent to on_key_up the moment it resumes. Anything covering a GameArea pauses it: no update, timers or footsteps, and the effects, ambience and music buses pause (ui keeps playing). Resuming re-announces the game's title. Closing it stops its sounds, footsteps and timers. Still to confirm by ear: Escape twice goes back to the main menu (not out of the whole app), Left Arrow does nothing in the pause menu, and resuming says the game's title again.

src/soundstage_games/footstep_sounds.py has 15 surfaces, each with walk, run and land: gravel, rocks, wood, metal, tile, grass and concrete ported from the running game, plus new sand, snow, mud, water, carpet, leaves, dirt and ice. One recipe per surface makes all three kinds: seeds 0 to 999 walk, 1000 to 1999 run, 2000 to 2999 land. SURFACES maps each name to its recipe and a description. Mud has no pitched bubble pops: it's a wet squelch whose resonance slides down as the foot sinks (wet_slide, noise through a row of narrow bands that swell in one after another) over a soft press, then on walking a rising suck as the foot pulls out, about as loud as the squelch, in about 0.5 seconds. Running in mud is its own recipe (mud_run): a sharp wet slap, flecks of mud spattering, and a quick yank out, in about 0.3 seconds and twice as bright. Water is wading: a low slosh that swells in as the leg pushes through, with dense bubbles bunched around the slosh (when the leg moves, it bubbles most), a faint thud from the bottom, and bright spray only for running and landing. Snow is a squeak (squeak(), a steady train of tiny clicks, like crystals grabbing and slipping, that speeds up and swells as the foot presses and slows as it settles) over a soft, fluffy low-passed press and a very quiet cushion thud, with no hard knocks or high grit, so it swells in instead of starting with a hit and never sounds like rocks. src/soundstage_games/footsteps.py has register_footsteps(sounds, *surfaces) (all if none named; built-ins on the effects bus named footstep.walk.wood and so on, captions like "Walking on wood", 6 variants each) and Footsteps(sounds, surface, on_step, volume) with walk(interval), run(interval), stop, set_surface, land, step and update. Walking from standing steps at once; switching gait keeps the time to the next step but never longer than the new pace. Feet alternate a little left and right (pan 0.15 with a 0.04 wobble, from the running game) with a little random loudness. Footsteps.step takes gait= and volume= for games that time their own steps. Every game gets all 15 surfaces at startup: App takes footsteps=, and None (the default) means all of them for real games and none for headless ones, since tests have no cache and making them all takes about 1.3 seconds cold on a Mac (0.23 cached). A surface used without being registered is registered on the spot, which is how tests get theirs.

src/soundstage_games/sound_tutorial.py has SoundTutorial, a Menu that fills itself each time it opens with one SoundItem per sound (named by caption, hint is the description). Enter plays the sound, stopping the last one, with no select blip. It leaves out ui sounds unless include_interface=True, and names= picks exact sounds.

examples/walk_demo.py is a 21 by 21 field: hold Up to walk (Shift Up runs), Left and Right turn a quarter, Down turns around, C says where you are, F your facing; a looping campfire and stream and an occasional bird are positional, the ground is grass, a wooden bridge and gravel, and the main menu has Learn game sounds. examples/footsteps_demo.py auditions all 15 surfaces: Up and Down pick, W walks, R runs, Space lands, D describes. tests/test_examples.py smoke-tests both headlessly.

App takes channels= for games that want more than the default, and screens.joined never doubles a period when a part already ends in one. The cache key includes each sound's name, because lambdas or closures made in one spot share their code and would otherwise collide.

Not built yet from phase four: mono assist, designed in Design/mono_assist.md. Its open details were settled December 13, 2026 (direction zones with overlap, a fallback distance, re-entering counts as new, sonar ping rate). It's built in layers: the mono mixdown first, then named sources and a tracker in its own module, then the sonar and chime sounds, then wiring into priority speech, F2, captions and settings once those exist.

The mono mixdown is built (December 13, 2026). Mono assist is one setting with three modes (MONO_MODES in mixer.py): "off", "even" and "depth", made for a combo box. Mixer.set_mono(mode, fade) switches at any moment, changing playing sounds too. Panning runs as usual, and only Handle._apply mixes the left and right levels, named for what players hear: "even" (an equal power mixdown) gives both ears the loudness times HALF_POWER (about 0.707) wherever the sound is panned, keeping every sound at full loudness, and "depth" (an averaged mixdown) gives each ear the average of its stereo levels, so hard-panned sounds come out about 3 decibels quieter and players can hear things move. Their hints are in Design/mono_assist.md. Switching fades over MONO_FADE (0.3 seconds): the Mixer keeps a Glide for each mono mode's share of the mix (_mono_shares, stereo gets the rest), stepped in Mixer.update. Sounds that are wide stereo on their own (different left and right channels, like the walk demo's stream) get a folded copy made at load (fold(): the average of both channels rescaled to the original's peak), for each variant and muffled copy, kept in Mixer._folded; Mixer._pick plays it in even or depth. Switching crossfades a looping wide sound to its other copy on a fresh channel (Handle._swap_copy), falling back to starting over on its own channel when no channel is free, it's paused, or the fade is 0; a short one finishes as it started. App(mono_assist=None) follows the SOUNDSTAGE_MONO_ASSIST environment variable (even or depth; anything else is off) until the settings menu has the setting, and starts in that mode without fading. In examples/walk_demo.py, M steps through off, even and depth. tests/test_mono.py tests it.

The caption view is built (December 13, 2026) and headless tested, but not yet checked by a sighted person. src/soundstage_games/captions.py (part of the Engine layer, so it may use pygame) has Caption (text, sound) and Captions (visible, sound_captions, lines capped at CAPTION_LIMIT 50, changes, add_speech, add_sound, show, hide, clear, draw) and wrap(), which breaks lines between words. The App owns app.captions: every Speaker has listeners, told every line even while muted, and the App adds captions.add_speech; SoundRegistry.on_caption gets each played sound's caption from play and play_at (both take caption=False to skip it). The window is black unless captions are on. Then it shows a yellow header with the top screen's title and focus_name (Screen.focus_name is empty; Menu gives the focused item's name), like "Main: Learn game sounds", a yellow line, and the newest lines at the bottom in large white text, with sound captions in pale blue square brackets, like "[Water drips]". The window is drawn again only when what it shows changes, never every frame, to spare the Pi. Footsteps caption only when something changes: setting off, switching gait, or new ground; every landing shows. App(captions=None) follows the SOUNDSTAGE_CAPTIONS environment variable (1 turns it on for any game without changing its code, handy for a sighted helper) until the settings dialog has a caption setting; ui bus sounds are never captioned (UNCAPTIONED_BUSES), since every menu arrow would bury the speech; the window is 800 by 600 so large text fits. tests/test_captions.py checks it, including reading the window's pixels for each colour.

Keyed and prioritized speech is built (December 13, 2026), borrowed from the running game's speech queue. Speaker keeps its own line of waiting messages (speaker.waiting, Message objects) and hands the backend one at a time, starting the next when the backend's is_speaking goes False; speaker.current is the one talking. speak(text, interrupt, key, priority, replace, max_age): interrupt=True (the default) still silences everything, the line included, and speaks now; queued messages with a key replace any waiting one with the same key; priorities are named levels LOW, NORMAL (default), HIGH and URGENT, exported from the package, spoken highest first and oldest first within a priority; one rule for all speech is that a higher priority than the sentence talking cuts it off, and same or lower waits; replace=True cuts off talking speech with the same key; max_age drops a message that waited too long; text can be a function called at the moment of speaking (a failing or empty one is skipped). Mono assist callouts will sit in a band above URGENT, and mono assist keeps its own waiting callouts. History and listeners (captions) get a line when it's actually spoken, or would be while muted, so replaced or stale messages never appear. The App calls speaker.update() each frame (backend pump, then feed the line) instead of pump(), and app.is_speaking uses speaker.busy (talking or anything waiting), so after_speech timers like menu hints wait for the whole line. Screen.speak passes every argument through. RecordingSpeaker has hold_speech (each line keeps speaking True) and finish() for tests. tests/test_speech_queue.py tests it.

## The running game port

The Accessible Running Game (public on GitHub) is being ported onto the framework as phase four's real-world test, on its soundstage-port branch, which uses soundstage-games as an editable path dependency (tool.uv.sources, path ../accessible_game), so framework changes show up there at once. Framework gaps it finds get fixed here with their own tests and commits. All three stages are done: sounds, then speech and menus, then the game loop.

Its SoundBank is built on Mixer, SoundRegistry, SoundCache (game file "Accessible Running Game") and register_footsteps; its recipes are lambdas that ignore the Synth and seed, things that ping are positional, menu sounds go on the ui bus, and "default" ground is the framework's gravel. It no longer imports pygame: its app.py runs on the framework App with speaker=RunnerSpeaker, a Speaker subclass wrapping its own Speech so its queue keys, priorities and voice settings keep working. Its menus are framework Menus (RunnerMenu says an intro when it opens, SoundsMenu plays tutorial entries without the select click and stops GAME_BUSES when it closes, OptionsMenu lets AdjustableItems change with Left and Right). The game is game.RunningArea, a GameArea with escape="game". Pings are placed with SoundRegistry.play_at through SoundBank.play_object_at, except car pickups (dead centre and clear) and the swarm (fully muffled at 0.35 while you're above it). Footsteps go through one framework Footsteps that the game steps itself, one per stride. Known gap: its own Speech.say calls bypass the Speaker, so its in-game lines aren't captioned until it switches to the framework's keyed speech, which is built now.

## What's next

Still open from phase one: F1 help, F2 where am I, F3 mute, the settings key (primary plus comma), and settings.json in ~/.soundstage. Several of these lean on later phases.

Next steps: switch the runner's own Speech queue over to the framework's speak with the same keys and priorities (keeping its voice settings until framework settings land), a GitHub issue asking a sighted helper to check the caption view really appears on screen, then settings, including speech rate, volume, voice and pitch (phases five and six). The runner's soundstage-port branch merges into its main once those land. The ui sounds still need tuning by ear with examples/ui_sounds_demo.py on macOS and the Pi.

## Continuous testing on GitHub

.github/workflows/tests.yml runs on every push: a lint job (ruff check and ruff format --check), then the tests on Windows, macOS and Ubuntu with Python 3.11 and 3.14, plus tools/check_speech_driver.py, which silently starts pyttsx3 and its external loop on Windows and macOS (it only reports on Linux, since CI has no speech-dispatcher). Check runs with gh run list and gh run view. Hearing speech on Windows would need a Windows virtual machine, which is a later step.

## Reference code

The Synth's building blocks, equal-power panning and no-repeat variants come from the Accessible Running Game. An earlier survival game's audio engine, sound design, speech and recorder are reference code for later phases (phase nine ports the recorder). Where these live on a machine is in CLAUDE.local.md.
