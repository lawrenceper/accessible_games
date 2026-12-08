# Soundstage Games

A Python framework for building self-voicing, accessible audio games. Published on PyPI later as soundstage-games, imported as soundstage_games. MIT licensed. The full plan lives in soundstage-games-design.md, which is the source of truth for decisions. Read the relevant section of it before building anything new, and update this file whenever something gets built or a plan changes.

Lawrence is completely blind and uses a screen reader. Every feature has to work by ear and keyboard alone, and describe anything visual in words.

## Rules for framework and game code

Games never import pygame. Only the Engine layer (app.py and keys.py) touches pygame. If a game would need pygame, that's a gap in the framework to fill.

Speech goes through a Speaker, never straight to pyttsx3 or speech-dispatcher. speak(text) interrupts by default, and interrupt=False queues.

Keys reach screens as KeyEvents with plain names like "up", "enter", "page down", "f1", letters and digits, never pygame codes.

Every feature gets headless tests: App(..., headless=True) uses SDL's dummy driver and a RecordingSpeaker, app.press("down") simulates keys, and app.speaker.history holds what a player would hear.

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

The project runs on Python 3.14 locally but supports 3.11 and newer, for the Raspberry Pi. The version number lives only in pyproject.toml; the package reads it from installed metadata.

## Committing

Always ask Lawrence before committing, because a hook auto-pushes every commit to GitHub. Use the pre-commit-lint-and-review skill: lint, commit his real changes, then run ruff format and commit any formatting changes separately as "Format code with Ruff". Every commit message includes an AI disclosure line. Never commit .DS_Store.

## What's built so far (updated December 8, 2026)

Phase one core is done:

src/soundstage_games/speech.py has the Speaker base (speak, silence, set_muted, history capped at 200, last), Pyttsx3Speaker (external loop mode, isBusy polling each frame with a word-count estimate as backup, macOS run loop pump, prints instead of crashing if pyttsx3 fails), SpeechDispatcherSpeaker (Linux: talks SSIP to speech-dispatcher over its Unix socket with one connection, cancels with CANCEL self, knows when speech ends from real end and cancel events, reconnects if dropped, no subprocess except a one-time speech-dispatcher --spawn if it isn't running), RecordingSpeaker (silent, counts silences, for tests), and default_speaker(), which picks speech-dispatcher on Linux and pyttsx3 elsewhere. Avoid subprocess for speech where possible, because PyInstaller-built apps get a tiny PATH and can't find programs like Homebrew's. pyttsx3 2.99's Linux espeak driver can't run in external loop mode and blocks while speaking, which is why Linux doesn't use it.

src/soundstage_games/keys.py has KeyEvent (key, text, shift, control, alt, command, plus primary, which is Command on macOS and Control elsewhere) and translate(), which turns pygame keys into framework names and ignores unknown keys. Left and right Control both become "control".

src/soundstage_games/app.py has App, which takes the game's title, artist, copyright and license, owns pygame, runs the loop at 60 frames a second, pumps speech, and silences speech on either Control key. It also has headless mode and press(). Speech uses default_speaker() unless a game passes its own.

src/soundstage_games/screens.py has Screen: pushing speaks its title through announce(), only the top screen gets keys, Escape pops back, popping re-announces the screen underneath, and popping the last screen quits.

examples/stack_demo.py is a tiny game with rooms, using no pygame. Lawrence tested it out loud on macOS and speech and interrupts work well.

tools/speech_event_demo.py is the standalone pyttsx3 event tester from the phase one learning item. Speech interrupts cleanly on macOS.

## What's next

Still open from phase one: the caption view, F1 help, F2 where am I, F3 mute, the settings key (primary plus comma), settings.json in ~/.soundstage, and possibly key repeat for held arrows (not decided yet). Several of these lean on later phases.

Phase two comes next: the Mixer (WAV and NumPy sources, handles, buses, panning), then the Sound Kit's Synth, sound registry with dotted names and variants, the .npz sound cache, and built-in ui sounds. NumPy and SciPy get added as dependencies then.

## Continuous testing on GitHub

.github/workflows/tests.yml runs on every push: a lint job (ruff check and ruff format --check), then the tests on Windows, macOS and Ubuntu with Python 3.11 and 3.14, plus tools/check_speech_driver.py, which silently starts pyttsx3 and its external loop on Windows and macOS (it only reports on Linux, since CI has no speech-dispatcher). Lawrence has no Windows computer, so this is the main Windows check. Check runs with gh run list and gh run view. Hearing speech on Windows would need a Windows virtual machine, which is a later step.

## Testing on the Raspberry Pi

Lawrence's Pi is reachable with ssh ts_ubuntupi over Tailscale, with key login, so no password is needed. It runs Ubuntu 26.04 on ARM (aarch64) with Python 3.14, uv at ~/.local/bin/uv, and speech-dispatcher. The git clone lives at ~/accessible_game on the Pi: pull there after commits, then run uv sync and uv run pytest. To try uncommitted work, rsync the project into ~/soundstage_trial on the Pi instead, skipping .venv, .git and caches, so the git clone stays clean. Anything that speaks or plays sound on the Pi needs Lawrence listening there to judge it.

## Reference code

Lawrence's own earlier games are safe to read and borrow from:

/Users/lawrence/Documents/Programming/Python/accessible-running-game has synth.py (the Synth's building blocks come from here), sounds.py (equal-power panning and no-repeat variants), and speech.py.

/Users/lawrence/Documents/Programming/Python/accessible_survival_game has audio_engine.py, sound_bank.py, sound_design.py, speech.py, and recorder.py, which phase nine ports.
