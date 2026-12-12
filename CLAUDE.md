# Soundstage Games

A Python framework for building self-voicing, accessible audio games. Published on PyPI later as soundstage-games, imported as soundstage_games. MIT licensed. The full plan lives in soundstage-games-design.md, which is the source of truth for decisions. Read the relevant section of it before building anything new, and update this file whenever something gets built or a plan changes.

Lawrence is completely blind and uses a screen reader. Every feature has to work by ear and keyboard alone, and describe anything visual in words.

## Rules for framework and game code

Games never import pygame. Only the Engine layer (app.py, keys.py and mixer.py) touches pygame. If a game would need pygame, that's a gap in the framework to fill.

Speech goes through a Speaker, never straight to pyttsx3 or speech-dispatcher. speak(text) interrupts by default, and interrupt=False queues.

Keys reach screens as KeyEvents with plain names like "up", "enter", "page down", "f1", letters and digits, never pygame codes.

Every feature gets headless tests: App(..., headless=True) uses SDL's dummy driver and a RecordingSpeaker, app.press("down") simulates keys, and app.speaker.history holds what a player would hear, and app.mixer.history lists every sound played by name.

Every number the framework or a game speaks goes through Number (src/soundstage_games/number.py), so it's spoken in words, like f"{Number(3)} of {Number(7)}" for "three of seven", never as raw digits.

Speech errors must never crash a game. Broad exception catches in speech.py are on purpose and marked with noqa comments.

Keep code simple and readable over clever. Lawrence reads and maintains it.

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

The project runs on Python 3.14 locally but supports 3.11 and newer, for the Raspberry Pi. The version number lives only in pyproject.toml; the package reads it from installed metadata.

## Committing

Always ask Lawrence before committing, because a hook auto-pushes every commit to GitHub. Use the pre-commit-lint-and-review skill: lint, commit his real changes, then run ruff format and commit any formatting changes separately as "Format code with Ruff". Every commit message includes an AI disclosure line. Never commit .DS_Store.

## What's built so far (updated December 12, 2026)

Phase one core is done:

src/soundstage_games/speech.py has the Speaker base (speak, silence, set_muted, history capped at 200, last), Pyttsx3Speaker (external loop mode, isBusy polling each frame with a word-count estimate as backup, macOS run loop pump, prints instead of crashing if pyttsx3 fails), SpeechDispatcherSpeaker (Linux: talks SSIP to speech-dispatcher over its Unix socket with one connection, cancels with CANCEL self, knows when speech ends from real end and cancel events, reconnects if dropped, no subprocess except a one-time speech-dispatcher --spawn if it isn't running, speaks at SSIP priority message like Orca because the default text priority waits until Orca stops talking, and sends CANCEL all once on the first connection so Orca goes quiet when a game launches), RecordingSpeaker (silent, counts silences, for tests), and default_speaker(), which picks speech-dispatcher on Linux and pyttsx3 elsewhere. Avoid subprocess for speech where possible, because PyInstaller-built apps get a tiny PATH and can't find programs like Homebrew's. pyttsx3 2.99's Linux espeak driver can't run in external loop mode and blocks while speaking, which is why Linux doesn't use it.

src/soundstage_games/keys.py has KeyEvent (key, text, shift, control, alt, command, plus primary, which is Command on macOS and Control elsewhere) and translate(), which turns pygame keys into framework names and ignores unknown keys. Left and right Control both become "control".

src/soundstage_games/app.py has App, which takes the game's title, artist, copyright and license, owns pygame, runs the loop at 60 frames a second, pumps speech, and silences speech on either Control key. It also has headless mode and press(). Speech uses default_speaker() unless a game passes its own.

src/soundstage_games/screens.py has Screen: pushing speaks its title through announce(), only the top screen gets keys, Escape pops back, popping re-announces the screen underneath, and popping the last screen quits.

examples/stack_demo.py is a tiny game with rooms, using no pygame. Lawrence tested it out loud on macOS and speech and interrupts work well.

Phase two so far (December 8, 2026), with NumPy and SciPy now dependencies:

src/soundstage_games/synth.py has Synth, which knows its sample rate (44,100 by default) and holds the running game's building blocks as methods: length and time, seeded noise, tone with optional harmonics, Butterworth filter plus lowpass, highpass and bandpass (cutoffs too high for the sample rate are nudged under half of it instead of crashing), envelope (attack then exponential decay), swell, sweep with a curve, bell (sine plus a 2.76 times overtone), stereo, centre, spread with a width, place (a wave at a time offset in silence), loop (crossfades extra tail into the start for click-free loops), reverb (convolution with a fading noise burst, which makes the result longer by the tail), and finish (normalize to a peak, 4 millisecond fades, float32). The same seed always gives identical output, and tests check it.

src/soundstage_games/mixer.py has Mixer, Handle, pan_volumes (equal-power panning from the running game), to_stereo_int16 and resample (SciPy's resample_poly). Mixer.load takes a name and either a WAV path (pygame converts it) or a NumPy array, mono or stereo, float or int16, at any sample rate, resampled to the mixer's. Sounds loaded before the mixer starts are prepared when it does. play(name, bus, volume, pan, loop, fade_in) returns a Handle with stop(fade_out), volume, pan, loop, levels (the left and right volumes last sent) and is_playing, which checks the channel still holds its own sound since pygame reuses channels. Buses are ui, effects, ambience and music, and set_bus_volume changes playing sounds too. Volume, pan and bus volume changes glide instead of jumping (Lawrence heard the jumps): a small Glide class slides each value to its target in a set time, 0.1 seconds by default (DEFAULT_GLIDE), and App.step calls mixer.update(seconds) every frame to move them along. handle.pan and handle.volume report the target, handle.levels what's playing now. set_pan, set_volume and set_bus_volume take a glide time, and 0 jumps. pygame.mixer starts in 16-bit stereo with allowedchanges=0, so the rate is exactly what was asked. Every play is logged in history (capped at 200) even with no sound device, in which case the Mixer prints a note and stays quiet instead of crashing. pygame's Channel.get_volume doesn't report stereo levels, which is why Handle keeps its own levels for tests.

Mixer.load also takes a list of sources, which become variants of one name, and play takes variant= (counting from 0). history logs the plain name whichever variant plays.

src/soundstage_games/sounds.py has SoundRegistry, which the App owns as app.sounds. Games call app.sounds.register(name, source, caption, description, bus, volume, variants, seed) and app.sounds.play(name, pan, volume, loop, fade_in), never mixer.load. A source is a recipe (a function taking the Synth and a seed and returning a wave), a WAV path, an array, or a list of paths and arrays as variants. A recipe with variants=n is made with seeds seed through seed plus n minus 1. Play picks a random variant, skipping the last two heard (AVOID_RECENT), or fewer when there are fewer variants. Play volume multiplies the registered volume. Registering a name again replaces it, except that builtin=True never replaces a game's own sound, so game overrides always win. Sounds are made in App.start (load_all), or right away if registered after. Playing a registered sound before the game starts raises a RuntimeError that explains sounds are made at start.

src/soundstage_games/cache.py has SoundCache, which keeps rendered recipe waves in .npz files in ~/.soundstage/cache (App takes cache_folder to change it; headless Apps use no cache unless given a folder, so tests never touch the real one). Files split as builtin-<first part of the name>.npz for built-ins (builtin-ui.npz, later builtin-footstep.npz, as Lawrence wanted footsteps in their own file) and game-<title>.npz for each game, with themes to come as their own files. Each wave's key hashes the recipe's fingerprint (its name, the whole source file it's in, and synth.py's source, or its compiled code in built apps without source), the seed and the sample rate. A helper in another file of the game isn't covered, so delete the cache folder after changing one. Saving drops waves nobody asked for (except for sounds registered late, which keep the rest), skips the write when nothing changed, and swaps in a finished temporary file so a quit mid-save can't break it. Unreadable or unsaveable caches print a note and never crash. Only recipes are cached; files and arrays aren't. On the Pi (December 10, 2026), all tests passed, and making the sound demo's sounds took 0.062 seconds cold and 0.020 cached, but most startup time is importing the framework (about 0.9 seconds, mostly SciPy and NumPy) and starting the mixer (about 0.3 seconds on the dummy driver). Loading SciPy only when a sound must be made is a possible later speedup. entry(name) and entries() give captions and descriptions for the future caption view and sound tutorial.

App now takes sample_rate, owns app.mixer, app.synth (matching rates) and app.sounds, starts the mixer and makes every registered sound in start() and shuts down in shutdown(). run() plays a short rising two-note ready chime (ui.app.ready, from ui_sounds.py) on the ui bus before pushing the first screen, on every platform, so players know the game has loaded. Headless mode uses SDL's dummy audio driver, so the real Mixer runs in tests. App.start does the slow work first (mixer start and making every sound) and only then opens the window, paints it black once with display.flip and pumps events, because Lawrence noticed Orca took a while to focus the window on the Pi (December 10, 2026). The Pi's desktop is Wayland, where a window that has never shown a picture isn't really shown and can't take focus, and a window that's open but busy can't answer the desktop. The window repaints on WINDOWEXPOSED or VIDEOEXPOSE events, but not every frame, to save the Pi's processor. On macOS, VoiceOver also froze for a second or two when Command Tabbing into the game, because pygame's clock sleeps between frames and VoiceOver's long string of questions each waited for the next frame. So on macOS App.run waits for each frame inside the main NSRunLoop (macos_run_loop and wait_in_run_loop in app.py), which wakes the moment VoiceOver asks something; it falls back to time.sleep if the run loop has nothing to listen to, like in headless tests. Other systems still use pygame's clock. Lawrence tried four versions by ear on December 10, 2026, and only the run loop wait fixed it; repainting every frame and leaving out pyttsx3 didn't. Lawrence tested the focus fix on the Pi on December 11, 2026.

src/soundstage_games/ui_sounds.py has the built-in interface sounds, all Synth recipes registered by register_ui_sounds as built-ins on the ui bus with captions and descriptions, which App.__init__ calls: ui.app.ready, ui.menu.move, ui.menu.wrap, ui.menu.select, ui.menu.open (submenu), ui.menu.back, ui.dialog.open, ui.dialog.close, ui.focus.move (Tab between controls), ui.button.press, ui.checkbox.checked, ui.checkbox.unchecked, ui.slider.tick, ui.combo.change, ui.text.type (6 variants), ui.text.space (3, a little lower, like a real space bar), ui.text.password (4, a soft pitched keypad tap), ui.text.backspace (3 variants), ui.console.submit, ui.edge (the running game's wooden bonk), ui.error and ui.nothing. The menu four are the running game's blips. Rising means forward or yes, falling means back or no, clicks mean keys and buttons, a low wooden bonk means a wall, and ui.nothing is a louder mid-range sinking bloop so it never sounds like the wall. click() starts after 5 milliseconds of silence because finish() fades in the first 4, which would soften a click's snap. The slider tick has one pitch for now; pitch following the value is decided when the Slider is built in phase five. Lawrence's first listen (December 10, 2026): he liked the typing clicks (like a smartphone's), asked for a lower space click, a louder nothing sound unlike the wall, a Tab click, and a password click. On his second listen he found most of them a little quiet under his screen reader, so ui_sounds.py has LOUDNESS = 1.7, which lifts every ui sound together (about 4.6 decibels) through its own finish() helper while keeping their balance; the loudest peaks at 0.68. The rest are still first drafts. Decided for phase five: TextBox plays ui.text.space for spaces, and password fields never speak star: typing and arrowing over characters play ui.text.password, Backspace plays its sound without naming the character, and reading the field says how many characters it holds (see the TextBox section of the design doc); Tab and Shift Tab play ui.focus.move.

examples/ui_sounds_demo.py lists every ui sound: up and down say each caption, Enter or Space plays it, D reads its description, Home and End jump.

examples/sound_demo.py registers every sound as a recipe and plays the running game's menu blips, a bell, a falling whistle, a knock with reverb, a gravel footstep with 8 never-repeating variants on the 8 key, and a looping wind that the arrows pan and the ambience bus turns up and down.

Groundwork for later phases (December 11, 2026): src/soundstage_games/typed.py has Typed, a descriptor that only accepts one type and raises a TypeError naming the attribute and the type it got. Phase three's AccessibleObject will use it so names and descriptions are always strings. examples/typed_demo.py shows it catching mistakes, and tests/test_typed.py tests it. src/soundstage_games/accessible_object.py is Lawrence's AccessibleObject draft, now with the object tree (December 11, 2026): parent, children (a tuple, changed only through add_child and remove_child, which move a child from an old parent and refuse loops), ancestors for F2, and descriptive_position worked out from the parent as "3 of 7" instead of passed in. spoken_description joins name, role, value and position with periods and uppercases only each part's first letter, because screen readers don't pause before a lowercase sentence. tests/test_accessible_object.py tests it. The frame timing test in tests/test_app.py prints its timings and warns instead of failing, since GitHub's shared machines are sometimes slow. src/soundstage_games/settings.py is Lawrence's first draft of settings (a Setting base class with list, slider and true or false settings, and a Settings holder that saves and loads JSON), not wired into App yet. tests/test_settings.py tests it (December 11, 2026). One known issue is marked as an expected failure there: a slider whose range isn't a multiple of its step can never reach its maximum, because _snap rounds it back down, and Lawrence hasn't decided the fix yet.

Phase three started (December 11, 2026). App has timers: app.after(seconds, callback) returns a Timer with cancel() and waiting, and App.step calls update_timers(seconds) each frame, right after mixer.update. Tests move them with app.step or app.update_timers. App.pop(prefix) and Screen.announce(prefix) say something first in the same breath, like "Menu closed. Options. Menu item. 2 of 3", so the re-announcement doesn't cut it off; screens.joined() joins non-empty parts with periods. Screens that override announce should accept prefix (the older examples don't yet, which only matters if a menu closes onto them).

MenuItem, Submenu and Menu live in accessible_object.py (tests/test_menu.py). MenuItem(name, on_activate, hint, plus any AccessibleObject trait) has role "menu item", and on_activate is called with the item. Submenu(name, menu, hint) is a MenuItem with role "submenu" that opens menu, spoken like "Options. Submenu. 2 of 3", because Lawrence found it clearer by ear (December 11, 2026); Menu.add_submenu makes one. Menu is both a Screen and an AccessibleObject (role "menu"); its items are its children, added with add_item, add_submenu or add_child. Opening says "{title} menu" plus the first item, and every opening starts at the top. Up and Down move and wrap (ui.menu.move, ui.menu.wrap), Home and End or primary plus Left and Right jump to the ends, a letter or digit with no Control, Command or Alt jumps to the next matching item and wraps (ui.nothing if none), Enter plays ui.menu.select and calls on_activate quietly, Enter or Right Arrow on a Submenu plays ui.menu.open and pushes it, Escape and Left Arrow both close a submenu with ui.menu.back and "Menu closed" (Lawrence decided December 12, 2026). The bottom menu ignores Escape and Left, so a game can't be quit by accident. Coming back to a menu says only the focused item. Hints wait for speech to finish, then count down hint_wait_time seconds, then speak queued (interrupt=False), only if the menu is still on top and the item still focused; any key but a lone modifier cancels the waiting hint. This uses app.after(seconds, callback, after_speech=True), whose countdown only starts once speaker.is_speaking is False and starts over if speech begins again. RecordingSpeaker has a speaking flag tests set to pretend speech is still going. examples/menu_demo.py is a playable main menu with Start Game, an Options submenu, About and Quit.

Key repeat is built (December 11, 2026). keys.py has KeyRepeat (REPEAT_DELAY 1 second, REPEAT_INTERVAL 0.25, then FAST_REPEAT_INTERVAL 0.125 after FAST_REPEAT_AFTER 5 seconds of repeating), and KeyEvent has repeat, True for repeats. Only the last key pressed repeats, and lone modifiers never do. The App feeds it KEYDOWN and KEYUP, sends due repeats each frame in step, stops it on WINDOWFOCUSLOST, and calls the top screen's key_released(key) when the held key comes up. app.press is now a tap (down then up); app.hold(key) and app.release(key) test holding. Screen's Escape ignores repeats. Menus repeat only Up, Down and letters, playing the move or wrap sound each time without speaking or hinting, and speak the landed item (then its hint) in key_released. Holding Enter or Escape in a menu only acts once.

src/soundstage_games/number.py has Number, Lawrence's class (December 11, 2026; ChatGPT wrote the first version, and Claude added rounding and math operators). str(Number(x)) gives words: "forty-two", "one thousand, two hundred thirty-four", "two point five", "negative zero point seven five". A Number keeps its exact value for math and comparisons and rounds only when spoken, to places decimal places (2 by default, 0 to MAX_PLACES, which is 10) with halves going up, so Number(3.14159, places=4) says "three point one four one six" and tiny negatives say "zero", never "negative zero". Math answers keep the left side's places. Values must be under one decillion, and reject True, False, infinity and NaN. Numbers add, subtract, multiply, divide and compare with each other and with plain numbers. It's exported from the package, and menu positions now speak as "Options. Submenu. Two of three". The examples' spoken numbers use it too. tests/test_number.py tests it.

tools/speech_event_demo.py is the standalone pyttsx3 event tester from the phase one learning item. Speech interrupts cleanly on macOS.

## What's next

Still open from phase one: the caption view, F1 help, F2 where am I, F3 mute, the settings key (primary plus comma), and settings.json in ~/.soundstage. Several of these lean on later phases.

Lawrence liked the 0.1 second glide by ear on macOS. Phase two's last step is tuning the built-in ui sounds by Lawrence's ear with examples/ui_sounds_demo.py, on macOS and the Pi. Phase three is done: Lawrence tried examples/menu_demo.py, asked for Submenu and key repeat, and liked holding arrows by ear (December 12, 2026). He should still hear the new speech-waiting hints. Phase four (GameArea, positional audio, footsteps, the sound tutorial, porting the runner) is next. Lawrence still needs to listen to examples/sound_demo.py on the Pi, and to the new footstep variants.

## Continuous testing on GitHub

.github/workflows/tests.yml runs on every push: a lint job (ruff check and ruff format --check), then the tests on Windows, macOS and Ubuntu with Python 3.11 and 3.14, plus tools/check_speech_driver.py, which silently starts pyttsx3 and its external loop on Windows and macOS (it only reports on Linux, since CI has no speech-dispatcher). Lawrence has no Windows computer, so this is the main Windows check. Check runs with gh run list and gh run view. Hearing speech on Windows would need a Windows virtual machine, which is a later step.

## Testing on Lawrence's own machines

Lawrence has a Raspberry Pi for real Linux testing, including speech-dispatcher. How to connect to it and where the project lives there are in ssh_info.md at the repository root. That file is gitignored, so it only exists on Lawrence's Mac. Read it before any Pi testing. If it's missing, ask Lawrence instead of guessing. Never copy hostnames, connection names or other details from it into this file, commits, issues or anything else that gets published.

## Reference code

Lawrence's own earlier games are safe to read and borrow from:

/Users/lawrence/Documents/Programming/Python/accessible-running-game has synth.py (the Synth's building blocks come from here), sounds.py (equal-power panning and no-repeat variants), and speech.py.

/Users/lawrence/Documents/Programming/Python/accessible_survival_game has audio_engine.py, sound_bank.py, sound_design.py, speech.py, and recorder.py, which phase nine ports.
