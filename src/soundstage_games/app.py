"""
The App: the Engine that runs every Soundstage game.

The App owns pygame. It opens the window, runs the main loop, turns
pygame's key presses into framework KeyEvents, hands them to the screen
on top of the stack, pumps speech once per frame, and shuts everything
down cleanly. Nothing above this layer ever touches pygame.

A whole game's startup can be this short:

    app = App("Dice Game", artist="Soundstage Games", license="MIT")
    app.run(MainMenu())

Headless mode, for tests: App(..., headless=True) uses SDL's dummy
video driver and a silent RecordingSpeaker. Tests can then call
press("down") to simulate keys and read app.speaker.history to check
exactly what a player would hear, with no window and no sound.
SDL's dummy audio driver stands in for a sound card, so app.mixer still
works, and app.mixer.history lists every sound played by name.

The App also owns the Mixer, a Synth that matches its sample rate, and
the sound registry, so games register sounds with app.sounds.register
(usually as recipes that use the Synth) and play them with
app.sounds.play. The registry makes every sound when the game starts.
"""

from __future__ import annotations

import os
import re
import sys
import time
import warnings
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pygame

from .cache import SoundCache
from .captions import Captions
from .footsteps import register_footsteps
from .keys import KeyEvent, KeyRepeat, translate
from .main_menu import MainMenu
from .metadata import (
    ContentNote,
    CustomLicense,
    License,
    MissingContentNotesError,
    check_content_notes,
    check_license,
    describe_notes,
)
from .mixer import CHANNELS, DEFAULT_GLIDE, DEFAULT_SAMPLE_RATE, MONO_MODES, Mixer
from .mono_sounds import register_mono_sounds
from .screens import joined
from .settings import Setting, Settings
from .settings_dialog import SettingsDialog
from .sounds import SoundRegistry
from .soundstage_settings import (
    CAPTION_VIEW,
    CONTROL_HINTS,
    HINT_DELAY,
    MONO_ASSIST,
    PITCH,
    REVERB,
    REVERB_VOLUME,
    SOUND_CAPTIONS,
    SPEECH_RATE,
    SPEECH_VOLUME,
    USE_SCREEN_READER,
    VOICE,
    VOLUME_BUSES,
    WRAP_SOUND,
    soundstage_settings,
)
from .speech import RecordingSpeaker, ScreenReaderSwitch, default_speaker
from .synth import Synth
from .ui_sounds import VOLUME_SAMPLE_BUSES, register_ui_sounds
from .voices import VoiceCatalog

if TYPE_CHECKING:
    from .screens import Screen
    from .speech import Speaker

WINDOW_SIZE = (800, 600)


def find_screen_reader() -> Speaker | None:
    """
    Reach the player's running screen reader, for the Use screen reader
    setting.

    Returns:
        A Speaker for the screen reader, or None if none is running.
    """

    # Imported here, so Prism only starts when it's asked for.
    from .prism_speaker import running_screen_reader

    return running_screen_reader()


# Setting this environment variable to 1 turns the caption view on for
# any game, without changing its code, like for a sighted helper.
CAPTIONS_VARIABLE = "SOUNDSTAGE_CAPTIONS"

# Setting this environment variable to even or depth turns on mono
# assist's mono mixdown in that mode for any game, for this run only,
# whatever the settings say.
MONO_ASSIST_VARIABLE = "SOUNDSTAGE_MONO_ASSIST"

# The hidden folder in the player's home folder holding Soundstage's
# settings.json, each game's settings and the sound cache.
SOUNDSTAGE_FOLDER = Path.home() / ".soundstage"


def folder_name(title: str) -> str:
    """
    Turn a game's title into a folder name, like "cave-run" for
    "Cave Run!".

    Args:
        title: The game's title.

    Returns:
        Lowercase letters and digits joined by dashes, or "game" if
        the title has none.
    """

    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "game"


# Played the moment a game has loaded, on every platform, so the player
# knows it's running even before the first words are spoken.
READY_SOUND = "ui.app.ready"


def macos_run_loop() -> Any:
    """
    Find the main thread's macOS run loop.

    Returns:
        The NSRunLoop, or None anywhere else (or if PyObjC, which
        pyttsx3 brings along on macOS, is missing).
    """

    if sys.platform != "darwin":
        return None
    try:
        from Foundation import NSRunLoop
    except ImportError:
        return None
    return NSRunLoop.currentRunLoop()


def wait_in_run_loop(run_loop: Any, deadline: float) -> None:
    """
    Wait until deadline (a time.monotonic() time) inside the macOS run
    loop, instead of truly sleeping.

    VoiceOver finds out about an app by asking it a long string of
    quick questions, one after another: which window, what title, what
    has focus. The app answers them from its run loop. If the game
    sleeps between frames, each question waits for the next frame, and
    a hundred of them add up to a second or two of VoiceOver freezing
    when you Command Tab in. Waiting in the run loop is like dozing
    next to the phone instead of napping with earplugs: it wakes the
    moment VoiceOver asks, answers, and goes back to waiting.

    If the run loop has nothing to listen to, it returns straight away
    instead of waiting, so then this just sleeps.

    Args:
        run_loop: The NSRunLoop from macos_run_loop().
        deadline: When to stop waiting, as a time.monotonic() time.
    """

    from Foundation import NSDate, NSDefaultRunLoopMode

    while (left := deadline - time.monotonic()) > 0:
        listened = run_loop.runMode_beforeDate_(
            NSDefaultRunLoopMode, NSDate.dateWithTimeIntervalSinceNow_(left)
        )
        if not listened:
            time.sleep(left)


class Timer:
    """
    A note to do something later, made by App.after.

    It's like a kitchen timer: set it for some seconds, and when it
    runs out, it calls its function. The App winds every timer down a
    little each frame. cancel() stops it ringing, which is how a hint
    gets skipped when the player has already arrowed away.

    A timer made with after_speech=True doesn't start counting until
    the game has stopped talking. If speech starts again before it
    rings, it winds back to the start and waits again, so menu hints
    always get a real pause after the item is read.
    """

    def __init__(
        self, seconds: float, callback: Callable[[], None], after_speech: bool = False
    ) -> None:
        """
        Set a timer. Use App.after instead of making one directly.

        Args:
            seconds: How long until it rings.
            callback: The function to call, taking nothing.
            after_speech: Whether to wait for speech to finish before
                counting down.
        """

        self.seconds = seconds
        self.seconds_left = seconds
        self.after_speech = after_speech
        self.callback = callback
        self.cancelled = False
        self.finished = False

    @property
    def waiting(self) -> bool:
        """True until the timer has rung or been cancelled."""
        return not (self.cancelled or self.finished)

    def cancel(self) -> None:
        """Stop the timer from ever calling its function. Safe to call twice."""
        self.cancelled = True


class Timers:
    """
    A group of Timers that wind down together.

    The App keeps one for app.after, which always runs. A GameArea keeps
    its own, which only runs while the game isn't paused, so a game's
    timers stop when the pause menu opens.
    """

    def __init__(self) -> None:
        """Start with no timers."""
        self._timers: list[Timer] = []

    def __len__(self) -> int:
        """How many timers are still waiting."""
        return sum(1 for timer in self._timers if timer.waiting)

    def add(
        self, seconds: float, callback: Callable[[], None], after_speech: bool = False
    ) -> Timer:
        """
        Set a new timer in this group.

        Args:
            seconds: How long until it rings.
            callback: The function to call, taking nothing.
            after_speech: True to start counting only once speech has
                finished, starting over whenever speech starts again.

        Returns:
            The new Timer, which can be cancelled.
        """

        timer = Timer(seconds, callback, after_speech)
        self._timers.append(timer)
        return timer

    def update(self, seconds: float, is_speaking: Callable[[], bool]) -> None:
        """
        Wind every waiting timer down by seconds, and call the ones that
        run out. A timer made by another timer's function starts
        counting on the next update.

        Args:
            seconds: How much time has passed.
            is_speaking: A function that says whether speech is still
                going, for timers made with after_speech=True.
        """

        for timer in list(self._timers):
            if not timer.waiting:
                continue
            if timer.after_speech and is_speaking():
                # Still talking, so the countdown hasn't started yet.
                timer.seconds_left = timer.seconds
                continue
            timer.seconds_left -= seconds
            if timer.seconds_left <= 0:
                timer.finished = True
                timer.callback()
        self._timers = [timer for timer in self._timers if timer.waiting]

    def cancel_all(self) -> None:
        """Cancel every waiting timer in the group."""
        for timer in self._timers:
            timer.cancel()
        self._timers.clear()


# The last sentence of every game's About item.
ABOUT_SOUNDSTAGE = (
    "Made with Soundstage Games, an open-source MIT-licensed game "
    "framework for audio games for the blind."
)


class App:
    """
    The Engine: owns pygame, the window, the main loop, speech, sound,
    the screen stack and timers. Every game makes one App.
    """

    def __init__(
        self,
        title: str,
        artist: str = "",
        copyright: str = "",
        license: License | CustomLicense | None = None,
        content_notes: ContentNote | list[ContentNote] | None = None,
        content_detail: str = "",
        allow_recording: bool = True,
        speaker: Speaker | None = None,
        headless: bool = False,
        fps: int = 60,
        sample_rate: int = DEFAULT_SAMPLE_RATE,
        cache_folder: str | Path | None = None,
        footsteps: bool | None = None,
        channels: int = CHANNELS,
        captions: bool | None = None,
        mono_assist: str | None = None,
        settings: list[Setting] | None = None,
        settings_folder: str | Path | None = None,
    ) -> None:
        """
        title, artist, copyright and license describe the game, which
        has its own license separate from the framework's (see
        metadata.py). content_notes tell parents what's in the game, and
        every game must declare them, with ContentNote.NONE if there's
        nothing to declare. Leaving them out raises
        MissingContentNotesError when the game runs. Headless tests that
        never call run don't need them.

        speaker can be any Speaker. If left out, it's default_speaker(),
        or a RecordingSpeaker in headless mode.

        sample_rate is how many samples a second the Mixer and Synth use.

        cache_folder is where made sounds are kept so the next start is
        quick, ~/.soundstage/cache if left out. Headless games don't use
        a cache unless given a folder, so tests never touch the real one.

        footsteps says whether every built-in footstep surface is made at
        startup, so switching surfaces never pauses mid-game. Left as
        None, real games get them all and headless games (tests) get
        none, since making them takes over a second without a cache. A
        surface that isn't registered is still registered the moment
        Footsteps uses it.

        settings are the game's own settings (see settings.py). They're
        loaded from the game's settings file now, shown in the settings
        dialog, and read with app.settings["Name"]. Soundstage's own
        settings, shared by every game, are in app.soundstage_settings
        (see soundstage_settings.py), and are loaded and put to work now.

        settings_folder is where settings files live: Soundstage's in
        settings.json, and the game's in games/{title}/settings.json,
        with the title in lowercase words joined by dashes. Left as
        None, it's ~/.soundstage, except headless games (tests) don't
        read or write settings files unless given a folder.

        captions says whether the window shows the caption view (see
        captions.py). Left as None, it follows the Caption view setting,
        unless the SOUNDSTAGE_CAPTIONS environment variable is 1, which
        turns it on. Captions are collected either way, in app.captions.

        mono_assist is mono assist's mode: "off" for stereo, or "even" or
        "depth" for sound that's the same in both ears (see MONO_MODES
        in mixer.py and Design/mono_assist.md; the spoken callouts, sonar
        and chimes come later). Left as None, it follows the Mono assist
        setting, unless the SOUNDSTAGE_MONO_ASSIST environment variable
        is even or depth. Either way, it's changed for this run, and
        saved only if the player presses OK in the settings dialog.

        Args:
            title: The game's name, also the window title.
            artist: Who made the game.
            copyright: The game's copyright line.
            license: The game's License, like License.MIT, a
                CustomLicense, or None.
            content_notes: One ContentNote, a list of them,
                ContentNote.NONE, or None if not declared.
            content_detail: One optional sentence of detail about the
                content notes.
            allow_recording: False if the game doesn't allow recording.
            speaker: The Speaker to use, or None for the default.
            headless: True to run with no window, sound card or voice,
                for tests.
            fps: Frames a second.
            sample_rate: Samples a second for sound.
            cache_folder: Where to keep made sounds, or None for the
                default.
            footsteps: Whether to make every footstep surface at startup,
                or None for yes unless headless.
            channels: How many sounds can play at once. Positional
                sounds use two each.
            captions: Whether to show the caption view, or None to
                follow the SOUNDSTAGE_CAPTIONS environment variable.
            mono_assist: "off", "even" or "depth", or None to follow
                the setting or the SOUNDSTAGE_MONO_ASSIST environment
                variable.
            settings: The game's own settings, or None for none.
            settings_folder: Where settings files live, or None for the
                default.

        Raises:
            TypeError: If license or a content note is the wrong type.
            ValueError: If content_notes is empty or mixes in NONE.
        """

        self.title = title
        self.artist = artist
        self.copyright = copyright
        self.license = check_license(license)
        # None means the game left them out, and an empty tuple means
        # it said ContentNote.NONE.
        self.content_notes = check_content_notes(content_notes)
        self.content_detail = content_detail
        self.allow_recording = allow_recording
        self.headless = headless
        # Used by copy_text and paste_text in headless mode, or if the
        # real clipboard fails.
        self._clipboard = ""
        self.fps = fps

        self.captions = Captions()
        # What the window last showed, so it's only drawn again when
        # something changed.
        self._painted: tuple[bool, str, int] | None = None

        if speaker is None:
            speaker = RecordingSpeaker() if headless else None
        self._speaker = speaker
        if speaker is not None:
            speaker.listeners.append(self.captions.add_speech)
        self._voice_catalog: VoiceCatalog | None = None
        self.mixer = Mixer(sample_rate, channels)
        self.synth = Synth(sample_rate)
        cache = None
        if cache_folder is not None or not headless:
            cache = SoundCache(cache_folder)
        self.sounds = SoundRegistry(self.mixer, self.synth, cache, game_name=title)
        self.sounds.on_caption = self.captions.add_sound
        self._load_settings(settings or [], settings_folder, captions, mono_assist)
        register_ui_sounds(self.sounds)
        register_mono_sounds(self.sounds)
        if footsteps is None:
            footsteps = not headless
        if footsteps:
            register_footsteps(self.sounds)

        self.screens: list[Screen] = []
        self.timers = Timers()
        self.key_repeat = KeyRepeat()
        # Every key that's down right now, by name, for GameArea.is_held.
        self.held_keys: set[str] = set()
        self.running = False
        self._started = False
        self._clock: pygame.time.Clock | None = None
        self._run_loop: Any = None
        self._last_frame = 0.0

    # ---------- settings ----------

    def _load_settings(
        self,
        game_settings: list[Setting],
        folder: str | Path | None,
        captions: bool | None,
        mono_assist: str | None,
    ) -> None:
        """
        Load Soundstage's and the game's settings, let the captions and
        mono_assist arguments and environment variables override them for
        this run, and put Soundstage's settings to work.

        Args:
            game_settings: The game's own settings.
            folder: Where settings files live, or None for the default.
            captions: The captions argument to App.
            mono_assist: The mono_assist argument to App.
        """

        if folder is None and not self.headless:
            folder = SOUNDSTAGE_FOLDER
        shared_path = game_path = None
        if folder is not None:
            shared_path = Path(folder) / "settings.json"
            game_path = (
                Path(folder) / "games" / folder_name(self.title) / "settings.json"
            )
        self.soundstage_settings = soundstage_settings(shared_path)
        self.soundstage_settings.load()
        self.settings = Settings(game_settings, game_path)
        self.settings.load()
        # Said before the first screen, so the player knows why some
        # settings changed instead of finding out by accident.
        self.settings_warning = joined(
            self.soundstage_settings.problem("Soundstage"),
            self.settings.problem(self.title),
        )

        if captions is None and os.environ.get(CAPTIONS_VARIABLE, "") == "1":
            captions = True
        if captions is not None:
            self.soundstage_settings.get(CAPTION_VIEW).set_value(captions)
        if mono_assist is None:
            mono_assist = os.environ.get(MONO_ASSIST_VARIABLE, "").strip().lower()
        if mono_assist in MONO_MODES:
            self.soundstage_settings.get(MONO_ASSIST).set_value(mono_assist)

        for setting in self.soundstage_settings:
            self._apply_setting(setting, at_once=True)
            setting.on_change = self._apply_setting

    def _apply_setting(self, setting: Setting, at_once: bool = False) -> None:
        """
        Make one of Soundstage's settings heard: turn a bus up or down,
        change mono assist or which sounds echo indoors, show or hide
        captions, or change the speech rate, volume or voice. While the
        settings dialog is open, a volume change also plays a sample on
        that bus (a bell, or a footstep for footsteps) to show how loud
        it is now, whether it was opened from a menu or over a paused
        game, whose own sounds are paused. Settings the
        framework reads when it needs them, like Hint delay, need
        nothing here.

        Args:
            setting: The setting that changed.
            at_once: True to jump instead of gliding or fading, at
                startup.
        """

        name = setting.name
        if name in VOLUME_BUSES:
            bus = VOLUME_BUSES[name]
            glide = 0 if at_once else DEFAULT_GLIDE
            self.mixer.set_bus_volume(bus, setting.scaled, glide)
            if (
                not at_once
                and bus in VOLUME_SAMPLE_BUSES
                and isinstance(self.top, SettingsDialog)
            ):
                self.sounds.play(f"ui.volume.{bus}")
        elif name == MONO_ASSIST:
            if at_once:
                self.mixer.set_mono(setting.value, fade=0)
            else:
                self.mixer.set_mono(setting.value)
        elif name == CAPTION_VIEW:
            if setting.value:
                self.captions.show()
            else:
                self.captions.hide()
        elif name == SOUND_CAPTIONS:
            self.captions.sound_captions = setting.value
        elif name == REVERB:
            self.sounds.reverb.set_mode(setting.value)
        elif name == REVERB_VOLUME:
            self.mixer.set_reverb_volume(
                setting.scaled, 0 if at_once else DEFAULT_GLIDE
            )
        elif (
            name in (SPEECH_RATE, SPEECH_VOLUME, VOICE, PITCH, USE_SCREEN_READER)
            and self._speaker is not None
        ):
            # Speech that hasn't started yet gets these when it does.
            self._apply_speech_settings(self._speaker)

    def _apply_speech_settings(self, speaker: Speaker) -> None:
        """
        Hand a Speaker the Speech rate, Speech volume, Voice and Pitch
        settings, and switch it to or from the screen reader.

        Args:
            speaker: The game's Speaker.
        """

        speaker.set_rate(self.soundstage_settings[SPEECH_RATE])
        speaker.set_volume(self.soundstage_settings[SPEECH_VOLUME])
        speaker.set_voice(self.soundstage_settings[VOICE])
        speaker.set_pitch(self.soundstage_settings[PITCH])
        speaker.set_screen_reader(self.soundstage_settings[USE_SCREEN_READER])

    @property
    def voice_catalog(self) -> VoiceCatalog:
        """The computer's voices, sorted into languages, found the first
        time they're needed, since listing them can take a moment."""
        if self._voice_catalog is None:
            speaker = self.speaker
            self._voice_catalog = VoiceCatalog(
                speaker.voices(), speaker.system_language
            )
        return self._voice_catalog

    @property
    def game_paused(self) -> bool:
        """True while a game on the stack is paused, like when its pause
        menu or the settings dialog is open on top of it."""
        return any(getattr(screen, "paused", False) for screen in self.screens)

    @property
    def hint_delay(self) -> float | None:
        """
        Seconds a control hint waits after its item is read, from the
        Hint delay setting, or None when the player turned hints off.
        """

        if not self.soundstage_settings[CONTROL_HINTS]:
            return None
        return float(self.soundstage_settings[HINT_DELAY])

    def move_sound(self, wrapped: bool, sound: str) -> str:
        """
        Pick the sound for moving focus: ui.menu.wrap when it wrapped
        past an end and the Wrap sound setting is on, or else the
        screen's usual move sound.

        Args:
            wrapped: Whether the move wrapped past an end.
            sound: The usual move sound, like "ui.menu.move".

        Returns:
            The registered sound's name.
        """

        if wrapped and self.soundstage_settings[WRAP_SOUND]:
            return "ui.menu.wrap"
        return sound

    def open_settings(self) -> None:
        """
        Open the settings dialog on top of whatever is showing. A game
        underneath pauses its sounds while it's open, the same as for
        its pause menu. Does nothing if it's already open.
        """

        if isinstance(self.top, SettingsDialog):
            self.sounds.play("ui.nothing")
            return
        self.push(
            SettingsDialog(
                self.title,
                self.settings,
                self.soundstage_settings,
                self.voice_catalog,
                hidden=self._hidden_settings(),
            )
        )

    def _hidden_settings(self) -> tuple[str, ...]:
        """
        Work out which Speech settings the game's Speaker can't change,
        so the settings dialog leaves them out.

        Returns:
            The names of the settings to hide.
        """

        if not self.speaker.supports_voice_settings:
            return (SPEECH_RATE, SPEECH_VOLUME, VOICE, PITCH)
        if not self.speaker.supports_pitch:
            return (PITCH,)
        return ()

    # ---------- the screen stack ----------

    @property
    def top(self) -> Screen | None:
        """The screen on top of the stack, or None if it's empty."""
        return self.screens[-1] if self.screens else None

    def push(self, screen: Screen) -> None:
        """
        Put a screen on top and announce it.

        Args:
            screen: The screen to push.
        """
        covered = self.top
        screen.app = self
        self.screens.append(screen)
        if covered is not None:
            covered.on_covered()
        screen.on_pushed()
        if self.settings_warning:
            warning, self.settings_warning = self.settings_warning, ""
            screen.announce(warning)
        else:
            screen.announce()

    def pop(self, prefix: str = "", announce: bool = True) -> Screen | None:
        """
        Take the top screen off and re-announce the one underneath.
        Popping the last screen ends the game.

        prefix, if given, is said first in the same breath as the
        re-announcement, like "Menu closed. Options. Menu item. 2 of 3",
        so the new announcement doesn't cut it off.

        Args:
            prefix: Something to say first, or empty text for nothing.
            announce: Whether to re-announce the screen underneath. A
                Dialog's button turns it off, so whatever the button
                opens next speaks instead.

        Returns:
            The screen that came off, or None if the stack was empty.
        """

        if not self.screens:
            return None
        return self.pop_through(self.top, prefix, announce)

    def pop_through(
        self, screen: Screen, prefix: str = "", announce: bool = True
    ) -> Screen | None:
        """
        Take screens off the top until screen itself has come off, then
        re-announce whatever is on top, just once. Quitting a game from
        its pause menu uses this to close both the pause menu and the
        game in one go. Popping the last screen ends the game.

        Args:
            screen: The screen to close, along with everything above it.
            prefix: Something to say first, or empty text for nothing.
            announce: Whether to re-announce whatever ends up on top.

        Returns:
            The screen that came off, or None if it wasn't on the stack.
        """

        if screen not in self.screens:
            return None
        while self.screens:
            popped = self.screens.pop()
            popped.on_popped()
            if popped is screen:
                break

        if self.top is None:
            self.quit()
            return screen
        self.top.on_uncovered()
        if announce and prefix:
            self.top.announce(prefix)
        elif announce:
            self.top.announce()
        return screen

    # ---------- timers ----------

    def after(
        self, seconds: float, callback: Callable[[], None], after_speech: bool = False
    ) -> Timer:
        """
        Call callback (a function that takes nothing) once, seconds from
        now, unless it's cancelled first. Returns the Timer, so the
        caller can cancel() it.

        Time only moves when frames run, so in tests, app.step(seconds)
        moves timers along too.

        Args:
            seconds: How long to wait.
            callback: The function to call, taking nothing.
            after_speech: True to start counting only once speech has
                finished, starting over whenever speech starts again.

        Returns:
            The new Timer.
        """

        return self.timers.add(seconds, callback, after_speech)

    def update_timers(self, seconds: float) -> None:
        """
        Wind every waiting timer down by seconds, and call the ones that
        run out. step() does this each frame. A timer made by another
        timer's function starts counting on the next frame.

        Args:
            seconds: How much time has passed.
        """

        self.timers.update(seconds, self.is_speaking)

    def is_speaking(self) -> bool:
        """
        Check whether speech is still going.

        Returns:
            True while the Speaker is talking or has messages waiting.
        """
        return self.speaker.busy

    # ---------- speech ----------

    @property
    def speaker(self) -> Speaker:
        """The game's Speaker, started the first time it's needed."""
        # Speech starts lazily, after the window exists, because on
        # macOS it's happiest starting once pygame is up.
        if self._speaker is None:
            self._speaker = ScreenReaderSwitch(default_speaker(), find_screen_reader)
            self._speaker.listeners.append(self.captions.add_speech)
            self._apply_speech_settings(self._speaker)
        return self._speaker

    # ---------- keys ----------

    def press(self, key: str, text: str = "", **modifiers: bool) -> None:
        """
        Simulate a quick key press and release, as if the player tapped
        it. Mostly for tests, like app.press("down") or
        app.press("s", control=True).

        Args:
            key: The key's name, like "down".
            text: The character it types, if any.
            **modifiers: Modifier flags like shift=True or control=True.
        """

        self.hold(key, text, **modifiers)
        self.release(key)

    def hold(self, key: str, text: str = "", **modifiers: bool) -> None:
        """
        Simulate a key going down and staying down, for testing key
        repeat. Run frames with step(seconds) to let it repeat, then
        call release(key).

        Args:
            key: The key's name.
            text: The character it types, if any.
            **modifiers: Modifier flags like shift=True.
        """

        self.handle_key(KeyEvent(key, text, **modifiers))

    def release(self, key: str) -> None:
        """
        Simulate a key coming back up.

        Args:
            key: The key's name.
        """
        self.handle_key_up(key)

    def handle_key(self, event: KeyEvent) -> None:
        """
        Send a KeyEvent through the framework.

        Control on its own stops speech from anywhere, like a real
        screen reader, though waiting mono assist callouts are still
        spoken (see Speaker.skip). F2 asks the top screen where the
        player is. Command plus Comma on macOS, or Control plus Comma
        elsewhere, opens the settings dialog from anywhere.
        Everything else goes to the top screen. A fresh
        press (not a repeat) also becomes the key that repeats if held.

        Args:
            event: The key press.
        """

        if not event.repeat:
            self.key_repeat.press(event)
            self.held_keys.add(event.key)
        if event.key == "control":
            self.speaker.skip()
            return
        if event.key == "f2" and not event.repeat and self.top is not None:
            self.top.where_am_i()
            return
        if event.key == "comma" and event.primary and not event.repeat:
            self.open_settings()
            return
        if self.top is not None:
            self.top.handle_key(event)

    def handle_key_up(self, key: str) -> None:
        """
        A key came up. The top screen hears about every key coming up
        through key_up, which a GameArea passes on to the game. If it
        was the held, repeating key, it stops, and the top screen also
        hears about it through key_released, so a menu can speak the
        item the player landed on.

        Args:
            key: The name of the key that came up.
        """

        self.held_keys.discard(key)
        repeating = self.key_repeat.release(key)
        if self.top is None:
            return
        self.top.key_up(key)
        if repeating:
            self.top.key_released(key)

    # ---------- running ----------

    def start(self) -> None:
        """
        Start the sound, make every sound, then open the window. run()
        calls this for you.
        """
        if self._started:
            return

        if self.headless:
            os.environ["SDL_VIDEODRIVER"] = "dummy"
            os.environ["SDL_AUDIODRIVER"] = "dummy"

        # The slow work comes first, before there's a window. A window
        # that's open but busy can't answer the desktop, so the screen
        # reader would have to wait to focus it.
        self.mixer.start()
        self.sounds.load_all()

        pygame.display.init()
        pygame.display.set_mode(WINDOW_SIZE)
        pygame.display.set_caption(self.title)
        self._paint()
        # Let the desktop's first messages to the new window through
        # right away, so it can be shown and focused.
        pygame.event.pump()
        self._clock = pygame.time.Clock()
        self._run_loop = macos_run_loop()
        self._last_frame = time.monotonic()
        self._started = True
        self.running = True

    def _paint(self) -> None:
        """
        Draw the window and hand that picture to the desktop: plain
        black, or the caption view if it's on. A window has to show at
        least one picture to really count as open. On Wayland, the Pi's
        desktop, a window that never has isn't shown at all, so it
        can't take keyboard focus and the screen reader can't land on
        it. It's drawn once at the start, again whenever the desktop
        asks, and again when the captions change, never every frame.
        """

        surface = pygame.display.get_surface()
        if surface is not None:
            self._painted = self._caption_state()
            self.captions.draw(surface, self.caption_header())
            pygame.display.flip()

    def caption_header(self) -> str:
        """
        The caption view's header: the top screen's title and the
        focused item, like "Options: Volume".

        Returns:
            The header, or an empty string with no screen.
        """

        top = self.top
        if top is None:
            return ""
        if top.focus_name:
            return f"{top.title}: {top.focus_name}"
        return top.title

    def _caption_state(self) -> tuple[bool, str, int]:
        """
        Everything the window shows, to tell when it needs drawing again.

        Returns:
            (whether captions show, the header, the caption change count),
            with the last two blank while hidden.
        """

        if not self.captions.visible:
            return (False, "", 0)
        return (True, self.caption_header(), self.captions.changes)

    def step(self, seconds: float) -> None:
        """
        Run one frame: read pygame events, repeat a held key, pump
        speech, slide any volume or pan glides along, ring any timers that are due, and update
        the top screen. Tests can call
        this directly to move time forward.

        Args:
            seconds: How long this frame lasted.
        """

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.quit()
            elif event.type in (pygame.WINDOWEXPOSED, pygame.VIDEOEXPOSE):
                # The desktop lost the window's picture, for example
                # after it was covered, and wants it painted again.
                self._paint()
            elif event.type == pygame.KEYDOWN:
                key_event = translate(event.key, event.mod, event.unicode)
                if key_event is not None:
                    self.handle_key(key_event)
            elif event.type == pygame.KEYUP:
                key_event = translate(event.key, event.mod)
                if key_event is not None:
                    self.handle_key_up(key_event.key)
            elif event.type == pygame.WINDOWFOCUSLOST:
                # The key-up would go to another app, so stop repeating
                # now instead of scrolling forever.
                self.key_repeat.stop()
                self.held_keys.clear()

        for repeat in self.key_repeat.update(seconds):
            self.handle_key(repeat)

        self.speaker.update()
        self.mixer.update(seconds)
        # Echoing copies made in the background start playing as soon as
        # they're handed over (see reverb_loader.py).
        self.sounds.reverb.update()
        self.update_timers(seconds)
        if self.top is not None:
            self.top.update(seconds)
        if self._started and self._caption_state() != self._painted:
            self._paint()

    def run(self, first_screen: Screen | None = None) -> None:
        """
        Start the game and keep it going until it quits. The ready chime
        plays first, then the first screen, if given, is pushed and
        announced right away. Starting on anything but a MainMenu prints
        a warning, since players expect every game to start on one.

        Args:
            first_screen: The screen to start on, or None.

        Raises:
            MissingContentNotesError: If the game didn't declare its
                content notes.
        """

        if self.content_notes is None:
            raise MissingContentNotesError(self.title)
        if first_screen is not None and not isinstance(first_screen, MainMenu):
            warnings.warn(
                f"{self.title} starts on a {type(first_screen).__name__}, not a "
                "MainMenu. Starting on a MainMenu is recommended, so players "
                "find Learn game sounds and Quit in the same place in every game.",
                stacklevel=2,
            )
        self.start()
        try:
            self.sounds.play(READY_SOUND)
            if first_screen is not None:
                self.push(first_screen)
            while self.running:
                seconds = self._wait_for_next_frame()
                self.step(seconds)
        finally:
            self.shutdown()

    def about_text(self) -> str:
        """
        Describe the game in words, for the main menu's About item.

        Returns:
            Something like "Night Runner. By Example Studio. Copyright
            2026 Example Studio. Game license: MIT License. Content
            notes: being chased." followed by ABOUT_SOUNDSTAGE.
        """

        parts = [f"{self.title}."]
        if self.artist.strip():
            parts.append(f"By {self.artist.strip()}.")
        if self.copyright.strip():
            parts.append(f"Copyright {self.copyright.strip()}.")
        if self.license is not None:
            # "Game license" makes clear it's the game's, not the player's.
            parts.append(f"Game license: {self.license}.")
        notes = describe_notes(self.content_notes, self.content_detail)
        if notes:
            parts.append(notes)
        if not self.allow_recording:
            parts.append("This game doesn't allow recording.")
        parts.append(ABOUT_SOUNDSTAGE)
        return " ".join(parts)

    def _wait_for_next_frame(self) -> float:
        """
        Wait until the next frame is due, and return how many seconds
        have passed since the last one. macOS waits in its run loop so
        VoiceOver never has to wait (see wait_in_run_loop). Everywhere
        else, pygame's clock does the waiting.

        Returns:
            Seconds since the last frame.
        """

        if self._run_loop is None:
            return self._clock.tick(self.fps) / 1000
        wait_in_run_loop(self._run_loop, self._last_frame + 1 / self.fps)
        now = time.monotonic()
        seconds = now - self._last_frame
        self._last_frame = now
        return seconds

    # ---------- the clipboard ----------

    def copy_text(self, text: str) -> None:
        """
        Put text on the clipboard, so the player can paste it in other
        apps too. Headless Apps keep a clipboard of their own instead.

        Args:
            text: The text to copy.
        """

        self._clipboard = text
        if self.headless:
            return
        try:
            pygame.scrap.put_text(text)
        except Exception as error:  # noqa: BLE001 - a clipboard must never crash a game
            print(f"Soundstage Games: couldn't copy to the clipboard ({error})")

    def paste_text(self) -> str:
        """
        Get the text on the clipboard. Headless Apps use their own.

        Returns:
            The clipboard's text, or empty text if there is none.
        """

        if self.headless:
            return self._clipboard
        try:
            return pygame.scrap.get_text() or ""
        except Exception as error:  # noqa: BLE001 - a clipboard must never crash a game
            print(f"Soundstage Games: couldn't read the clipboard ({error})")
            return self._clipboard

    def quit(self) -> None:
        """Ask the main loop to stop after this frame."""
        self.running = False

    def shutdown(self) -> None:
        """Stop speech and sound and close pygame. Safe to call more than once."""
        self.sounds.reverb.shutdown()
        self.mixer.shutdown()
        if self._speaker is not None:
            self._speaker.shutdown()
        if self._started:
            pygame.quit()
            self._started = False
        self.running = False
