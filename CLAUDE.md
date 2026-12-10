# Soundstage Games

A Python framework for building self-voicing, accessible audio games. Published on PyPI later as soundstage-games, imported as soundstage_games. MIT licensed. The full plan lives in soundstage-games-design.md, which is the source of truth for decisions. Read the relevant section of it before building anything new, and update this file whenever something gets built or a plan changes.

Lawrence is completely blind and uses a screen reader. Every feature has to work by ear and keyboard alone, and describe anything visual in words.

## Rules for framework and game code

Games never import pygame. Only the Engine layer (app.py, keys.py and mixer.py) touches pygame. If a game would need pygame, that's a gap in the framework to fill.

Speech goes through a Speaker, never straight to pyttsx3 or speech-dispatcher. speak(text) interrupts by default, and interrupt=False queues.

Keys reach screens as KeyEvents with plain names like "up", "enter", "page down", "f1", letters and digits, never pygame codes.

Every feature gets headless tests: App(..., headless=True) uses SDL's dummy driver and a RecordingSpeaker, app.press("down") simulates keys, and app.speaker.history holds what a player would hear, and app.mixer.history lists every sound played by name.

Speech errors must never crash a game. Broad exception catches in speech.py are on purpose and marked with noqa comments.

Keep code simple and readable over clever. Lawrence reads and maintains it.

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

The project runs on Python 3.14 locally but supports 3.11 and newer, for the Raspberry Pi. The version number lives only in pyproject.toml; the package reads it from installed metadata.

## Committing

Always ask Lawrence before committing, because a hook auto-pushes every commit to GitHub. Use the pre-commit-lint-and-review skill: lint, commit his real changes, then run ruff format and commit any formatting changes separately as "Format code with Ruff". Every commit message includes an AI disclosure line. Never commit .DS_Store.

## What's built so far (updated December 10, 2026)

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

App now takes sample_rate, owns app.mixer, app.synth (matching rates) and app.sounds, starts the mixer and makes every registered sound in start() and shuts down in shutdown(). run() plays a short rising two-note ready chime (ui.app.ready, made by ready_chime in app.py and registered as a built-in) on the ui bus before pushing the first screen, on every platform, so players know the game has loaded. Headless mode uses SDL's dummy audio driver, so the real Mixer runs in tests.

examples/sound_demo.py registers every sound as a recipe and plays the running game's menu blips, a bell, a falling whistle, a knock with reverb, a gravel footstep with 8 never-repeating variants on the 8 key, and a looping wind that the arrows pan and the ambience bus turns up and down.

tools/speech_event_demo.py is the standalone pyttsx3 event tester from the phase one learning item. Speech interrupts cleanly on macOS.

## What's next

Still open from phase one: the caption view, F1 help, F2 where am I, F3 mute, the settings key (primary plus comma), settings.json in ~/.soundstage, and possibly key repeat for held arrows (not decided yet). Several of these lean on later phases.

Lawrence liked the 0.1 second glide by ear on macOS. Phase two continues with built-in ui sounds starting from the running game's menu blips and tuned by Lawrence's ear. Lawrence still needs to listen to examples/sound_demo.py on the Pi, and to the new footstep variants.

## Continuous testing on GitHub

.github/workflows/tests.yml runs on every push: a lint job (ruff check and ruff format --check), then the tests on Windows, macOS and Ubuntu with Python 3.11 and 3.14, plus tools/check_speech_driver.py, which silently starts pyttsx3 and its external loop on Windows and macOS (it only reports on Linux, since CI has no speech-dispatcher). Lawrence has no Windows computer, so this is the main Windows check. Check runs with gh run list and gh run view. Hearing speech on Windows would need a Windows virtual machine, which is a later step.

## Testing on Lawrence's own machines

Lawrence has a Raspberry Pi for real Linux testing, including speech-dispatcher. How to connect to it and where the project lives there are in ssh_info.md at the repository root. That file is gitignored, so it only exists on Lawrence's Mac. Read it before any Pi testing. If it's missing, ask Lawrence instead of guessing. Never copy hostnames, connection names or other details from it into this file, commits, issues or anything else that gets published.

## Reference code

Lawrence's own earlier games are safe to read and borrow from:

/Users/lawrence/Documents/Programming/Python/accessible-running-game has synth.py (the Synth's building blocks come from here), sounds.py (equal-power panning and no-repeat variants), and speech.py.

/Users/lawrence/Documents/Programming/Python/accessible_survival_game has audio_engine.py, sound_bank.py, sound_design.py, speech.py, and recorder.py, which phase nine ports.
