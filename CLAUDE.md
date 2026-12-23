# Soundstage Games

A Python framework for building self-voicing, accessible audio games, built on pygame-ce, pyttsx3, speech-dispatcher, NumPy and SciPy. It will be published on PyPI as soundstage-games and imported as soundstage_games. MIT licensed.

Soundstage Games is designed for people who are completely blind and use a screen reader. Every feature has to work by ear and keyboard alone, and has to describe anything visual in words.

Design/soundstage-games-design.md is the source of truth for how things should work and why. Features designed later have their own file in Design/ (like Design/mono_assist.md). Read the relevant section before building anything new.

## Rules for this file

This file is public on GitHub. It holds only what a contributor needs: rules, commands, and what each file does. Keep it short.

Keeping it up to date means editing it to match the code as it is now. Change or delete lines that are out of date. Never append a log, dates, test results, or who approved what. History belongs in git.

Never put personal details in this file or any other tracked file, commit message or issue. That includes names, hostnames, SSH commands, usernames, home folder paths and machine details. Those go in CLAUDE.local.md, which is gitignored.

Only edit this file or anything in Design/ when asked, or when a rule, command or file in this map changes. Suggest the edit first.

## Rules for framework and game code

Games never import pygame. Only the Engine layer (app.py, keys.py, mixer.py and captions.py) touches pygame. If a game would need pygame, that's a gap in the framework to fill.

Speech goes through a Speaker, never straight to pyttsx3 or speech-dispatcher. speak(text) interrupts by default, and interrupt=False queues. Control calls speaker.skip(), which stops the current sentence and drops waiting speech but keeps waiting mono assist callouts.

Keys reach screens as KeyEvents with plain names like "up", "enter", "page down", "f1", letters and digits, never pygame codes.

Games register sounds with app.sounds.register and play them by name. They never call mixer.load.

Games name things for mono assist with area.track(name, x, y, priority) or play_at(..., callout=name, priority=...), priority 1 to 5. They never speak callouts themselves.

Games move the player between places with area.set_zone(name), using a built-in ambience. Footsteps made with area.footsteps() and no surface follow the zone's ground; passing a surface keeps the game's own.

Indoors, effects, footsteps and ambience events echo by themselves. Games register long loops and cues that must stay crisp with reverb=False.

Every game passes its game info to App: title, artist, copyright, a License (or CustomLicense) and its content notes, with content_notes=ContentNote.NONE when there's nothing to declare. App.run raises MissingContentNotesError without them, so tests that call app.run pass content notes too.

Every number the framework or a game speaks goes through Number, so it's spoken in words, like f"{Number(3)} of {Number(7)}".

Speech errors must never crash a game. The broad exception catches in speech.py, pyttsx3_speaker.py and speech_dispatcher.py are on purpose and marked with noqa comments.

Keep code simple and readable over clever.

Every feature gets headless tests via Pytest, and at least 20 or more tests per feature. Tests are in tests/ and are run with uv run pytest. App(..., headless=True) uses SDL's dummy drivers and a RecordingSpeaker. app.press("down") taps a key, and app.hold and app.release hold one. app.speaker.history holds what a player would hear, and app.mixer.history lists every sound played by name.

Every module, class, function and method in src, examples and tools gets a docstring and full type hints, including -> None. Docstrings open with a plain sentence, then Google style Args:, Returns: and Raises: sections, each only when it applies:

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

Use from __future__ import annotations when a hint names a class defined later or imported only under TYPE_CHECKING. Use Any only when a value really can be anything. Tests are exempt from the docstring rule.

## Commands

```bash
uv sync
uv run pytest
uv run ruff check src tests examples tools
uv run ruff check src examples tools --select D1,ANN --ignore ANN401
uv run python examples/menu_demo.py
```

Every examples/*.py file runs the same way. The project runs on Python 3.14 locally and supports 3.11 and newer. The version number lives only in pyproject.toml.

## Committing

Lint first, commit the real changes, then run ruff format and commit any formatting changes separately as "Format code with Ruff". Every commit message includes an AI disclosure line. that says this format:

AI disclosure:
Claude Code helped fix a bug with the audio engine. It was tested by ear by the contributor.

AI disclosure:
Claude Code helped implement dialog boxes. It was tested by the contributor using a dialog demo.

AI disclosure:
Claude Code helped fix a settings, bug, but it has not been tested by the contributor.

AI disclosure:
Claude Code wrote the code for this feature. The contributor designed and architected it by talking it through and answering Claude's questions. It was tested by the contributor using the walk demo.

Use the last form when the contributor drove the design.

Never commit .DS_Store or any gitignored file.

## File map

Everything below is in src/soundstage_games/.

app.py: App, which owns pygame, the window, the 60 frames a second loop, game info (license, content_notes, allow_recording and about_text), speech, the mixer, sounds, captions, settings (settings, soundstage_settings, open_settings), timers (after, Timers), the clipboard (copy_text, paste_text) and the screen stack (push, pop, pop_through). It also has headless mode and press, hold and release for tests.

keys.py: KeyEvent, translate (pygame keys to framework names, with any other key that types a character named by that character, like "/") and KeyRepeat.

screens.py: Screen, the base for everything on the stack, with where_am_i() for F2, and joined().

speech.py: Speaker, with the keyed and prioritized queue (LOW, NORMAL, HIGH, URGENT, and CALLOUT plus 1 to 5 for mono assist callouts), skip(), own_voice (a message that borrows the system voice even while Use screen reader is on), listeners, set_rate, set_volume, set_voice, set_pitch and voices(). Also RecordingSpeaker (tests), ScreenReaderSwitch (which App wraps around the default Speaker, sending live speech to the player's screen reader while Use screen reader is on, and lending either voice to the two test buttons) and default_speaker(), which picks a backend (SOUNDSTAGE_SPEECH=prism tries Prism's speech engine).

pyttsx3_speaker.py: Pyttsx3Speaker (macOS and Windows). It sends rate, volume and voice just before each sentence, because pyttsx3's stop() drops queued changes.

prism_speaker.py: PrismSpeaker, which talks through Prism (the prismatoid package) to a speech engine or a screen reader, and running_screen_reader().

speech_dispatcher.py: SpeechDispatcherSpeaker (Linux, speaking SSIP over a socket), which lists voices on a second connection and reconnects to put a setting back to its default.

voices.py: Voice and VoiceCatalog, which sort and name voices and languages for the Speech settings (the computer's own language first, then other English, then the rest).

accessible_object.py: AccessibleObject and the object tree, plus MenuItem, Submenu, Menu and FocusHints.

controls.py: Control, Group, Button, Checkbox, ComboBox (with set_options), Slider (with an optional unit) and TextBox (which also does password fields).

dialog.py: Dialog, with built-in OK and Cancel buttons that stay last.

reader.py: Block, Line, TextReader and HelpReader, the reading window for help, rules and stories. It reads one sentence at a time, moves by paragraph and heading, and reads everything with Space in the system voice. HelpReader.from_file opens a Markdown file.

help.py: HelpDocument, which parses a Markdown file into headings and paragraphs.

main_menu.py: MainMenu, the menu games start on, with built-in Learn game sounds, About, Settings and Quit kept last. App.run warns when a game starts on anything else.

metadata.py: game info: License (an SPDX code and a spoken name for each), CustomLicense, ContentNote, MissingContentNotesError, check_license, check_content_notes and describe_notes.

game_area.py: GameArea (with track, play_at, area.mono, set_zone, area.ambience and F2) and its PauseMenu.

synth.py: Synth, the sound building blocks, including room_reverb.

reverb.py: the convolution reverb behind Synth.room_reverb, ported from convoluted reverb (MIT): synthetic impulse responses with damping, early reflections, a separate tail for each ear and pre-delay.

reverb_loader.py: ReverbLoader (app.sounds.reverb) and Room. It makes echo-only copies of sounds for the room the player is in, on a background thread, caches them in the cache folder's reverb folder, and hands them to the Mixer a few a frame. Until an echo is ready the sound plays dry.

mixer.py: Mixer, Handle, Glide, buses (ui, effects, footsteps, ambience, music), panning, muffled copies, the mono mixdown (MONO_MODES), and echoes: play_echo plays a sound's echo on its own channel, leaning ECHO_LEAN toward the sound, at the reverb volume, folded onto the loop with wrap_loop when the sound loops.

mono_assist.py: MonoAssist and NamedSource: direction zones, time to contact, callouts with the one second cooldown, into-view chimes, the front sonar and F2's readout.

mono_sounds.py: the built-in mono.sonar ping and mono.chime.1 to 5.

sounds.py: SoundRegistry (app.sounds), which registers and plays sounds by name, including play_at. Built-in sounds are cached in one file per group, and one per ambience.

cache.py: SoundCache, which saves rendered recipes as .npz files in ~/.soundstage/cache, and the code fingerprints that keep them fresh (module_code, compiled_text), which read compiled code in built apps that ship without source.

positional.py: Listener, place() and PositionalSound.

ui_sounds.py: the built-in ui.* interface sounds, plus the ui.volume.* samples (a bell, or a footstep for footsteps), which play on the bus a volume slider changes while the settings dialog is open.

footstep_sounds.py and footsteps.py: the 15 built-in footstep surfaces, on the footsteps bus and made louder to match its 70 percent default, and the Footsteps class, which can follow a zone's ground with patches of other surfaces.

ambience.py: the 31 built-in ambiences (AMBIENCES) in three categories (OUTDOOR, INDOOR, SPECIAL), each a bed, random events, a FootstepMix of Patches and, for indoor and special places, a Room, plus register_ambiences and the AmbiencePlayer that plays a GameArea's zone and tells the reverb loader its room.

ambience_sounds.py: the recipes for every ambience bed and event.

sound_tutorial.py: SoundTutorial, the automatic "Learn game sounds" menu, which adds the mono assist sounds last while mono assist is on.

captions.py: Captions, the optional on-screen caption view.

settings.py: Setting, ListSetting, SliderSetting, BoolSetting, Settings (one JSON file plus a backup that restores broken settings, looked up by name) and slider_stops. Games pass their settings to App(settings=[...]) and read them with app.settings["Name"].

soundstage_settings.py: Soundstage's own shared settings (Use screen reader, Speech rate, Speech volume, Pitch and Voice, volumes including footsteps, mono assist and its warning time, Reverb and Reverb volume, wrap sound, hints, captions), in app.soundstage_settings. App._apply_setting makes each change heard.

settings_dialog.py: SettingsDialog, the one settings dialog, with the game's settings first and Soundstage's after. Changes are live, OK saves and Cancel undoes. The Speech group has Test screen reader and Test system voice buttons. App.open_settings and primary plus comma open it.

number.py: Number. typed.py: Typed.

examples/ has one playable demo per feature. tools/ has check_speech_driver.py (used by CI) and speech_event_demo.py.

## Things that are easy to break

Linux uses speech-dispatcher because pyttsx3's espeak driver can't run in external loop mode. Avoid subprocess for speech, because PyInstaller-built apps get a tiny PATH.

On macOS, App waits for each frame inside the NSRunLoop instead of sleeping, so VoiceOver doesn't freeze. App paints the window once before taking focus, because Wayland won't focus a window that has never drawn.

pygame can't filter a sound while it plays, so positional sounds play a bright and a muffled copy and crossfade between them.

Sounds are made in App.start. Playing a registered sound before then raises a RuntimeError.

The cache fingerprint covers a recipe's own file, synth.py and reverb.py. If you change a helper in another file, delete the cache folder. In a built app, a recipe in the starting script only counts its own code, so keep recipes in a module of their own. Cached echoes are named after the dry sound itself, so they never go stale, but old ones are never cleaned up.

ui bus sounds are never captioned, and screens that override announce must accept prefix.

## Not built yet

Console, F1 and F3, the Recorder, and output device and microphone selection. See the roadmap in the design doc.

## Continuous testing

.github/workflows/tests.yml runs on every push. It runs ruff check and ruff format --check, then the tests on Windows, macOS and Ubuntu with Python 3.11 and 3.14, then tools/check_speech_driver.py. Check runs with gh run list and gh run view.
