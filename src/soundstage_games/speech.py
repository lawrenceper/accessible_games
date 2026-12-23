"""
Speech: everything the framework says out loud goes through a Speaker.

A Speaker is the framework's voice. Games and screens call speak() and
never care which backend is underneath, so new backends (a screen
reader, the macOS say command) can be added later without changing any
game code.

There are four Speakers so far:

    Pyttsx3Speaker           talks out loud with pyttsx3, using its
                             external loop mode, pumped once per frame
                             by the Engine. Used on macOS and Windows.
    SpeechDispatcherSpeaker  talks to Linux's speech-dispatcher over its
                             socket, the same speech system the Orca
                             screen reader uses. Used on Linux, because
                             pyttsx3's Linux driver can't run in
                             external loop mode and blocks while it
                             talks.
    PrismSpeaker             talks through Prism, which reaches speech
                             engines and screen readers on every
                             platform. On trial: set SOUNDSTAGE_SPEECH
                             to "prism".
    RecordingSpeaker         makes no sound at all. It just writes down
                             what it was asked to say, like a court
                             stenographer, so tests can check exactly
                             what a player would hear.

ScreenReaderSwitch wraps the game's Speaker and, while the Use screen
reader setting is on, hands each line to the player's screen reader
instead.

Pyttsx3Speaker lives in pyttsx3_speaker.py, SpeechDispatcherSpeaker in
speech_dispatcher.py and PrismSpeaker in prism_speaker.py, so this file only holds what every Speaker
shares. default_speaker() picks the right one for the computer the game
runs on.

Every Speaker keeps a history of spoken lines, even while muted. The
caption view and tests both read from it.

Every Speaker also keeps a line of waiting messages, so game events can
be queued with a key (a newer message about the same thing replaces a
waiting one), a priority (LOW, NORMAL, HIGH or URGENT: higher goes
first, and cuts off lower speech that's talking), replace (cut off
speech with the same key) and a max age (drop it if it waited too
long). The line hands the backend one message at a time.

Every Speaker can also change its rate, volume and voice (set_rate,
set_volume and set_voice), which the Speech settings use, and list the
voices it has (voices). Rate and volume are percentages: fifty percent
rate and a hundred percent volume are the computer's own. Speakers
whose supports_pitch is True can also change pitch (set_pitch), in
semitones from the voice's own pitch, from LOWEST_PITCH to
HIGHEST_PITCH. Others ignore it, and the settings dialog hides Pitch.
"""

import itertools
import os
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass

from .voices import SYSTEM_VOICE, Voice, computer_language

# The environment variable that tries Prism's speech engine: "prism".
SPEECH_VARIABLE = "SOUNDSTAGE_SPEECH"

# What Test screen reader says when there's no screen reader to test.
NO_SCREEN_READER = "No screen reader is running."

# How many spoken lines to remember. Plenty for the caption view and
# tests, without growing forever during a long game.
HISTORY_LIMIT = 200


# How urgent a message is. Waiting messages are spoken highest first,
# and a message with a higher priority than the sentence being spoken
# cuts it off.
LOW = 0
NORMAL = 1
HIGH = 2
URGENT = 3

# Mono assist callouts sit in a band above all of those: a callout about
# a priority 3 thing is spoken at CALLOUT + 3. So every callout goes
# before game speech, and a priority 5 callout cuts off a priority 2
# one, but never the other way round.
CALLOUT = 10

# The computer's own rate and volume, as the Speech settings say them.
DEFAULT_RATE = 50
DEFAULT_VOLUME = 100

# Pitch, in semitones from the voice's own. Measured by ear and by
# recording, both the Mac's voices and eSpeak NG stop going lower about
# four semitones down and stop going higher about nine up.
DEFAULT_PITCH = 0
LOWEST_PITCH = -4
HIGHEST_PITCH = 8

# What a message can say: text (or anything that turns into text, like a
# Number), or a function that returns it at the moment of speaking.
SpeechText = object | Callable[[], object]


@dataclass
class Message:
    """
    One message waiting to be spoken, or being spoken now.

    Args:
        text: What to say, or a function that returns it.
        key: What it's about, like "speed", or None.
        priority: How urgent it is, like NORMAL.
        created: When it was asked for, in seconds.
        max_age: Seconds it may wait before it's dropped, or None.
        order: A counter, so older messages go first within a priority.
        own_voice: Whether to say it in the game's own voice even while
            the screen reader is in use.
    """

    text: SpeechText
    key: str | None
    priority: int
    created: float
    max_age: float | None
    order: int
    own_voice: bool = False

    def is_stale(self, now: float) -> bool:
        """
        Check whether this message waited too long to be worth saying.

        Args:
            now: The time now, in seconds.

        Returns:
            True if it has a max_age and waited longer than that.
        """

        return self.max_age is not None and now - self.created > self.max_age


class Speaker:
    """
    The base class every speech backend builds on.

    It handles the parts that are the same for every backend: skipping
    empty text, muting, interrupting, keeping the history, and the line
    of waiting messages, with keys, priorities and max ages. A backend
    only fills in the small methods at the bottom.

    The line works like a polite meeting host: only one message is
    handed to the backend at a time, and the next waits until the
    backend says the last one finished. Meanwhile the host can tidy the
    line, dropping a waiting message when a fresher one about the same
    thing arrives, letting urgent news go first, and throwing out news
    that went stale. update() checks the line once a frame.
    """

    def __init__(self) -> None:
        """Start unmuted, with an empty history, line and listeners."""
        self.history: list[str] = []
        self.muted = False
        # Functions told about every line, even while muted. The App
        # adds the caption view here.
        self.listeners: list[Callable[[str], None]] = []
        self.waiting: list[Message] = []
        # The message being spoken now, or None.
        self.current: Message | None = None
        self._clock: Callable[[], float] = time.monotonic
        self._order = itertools.count()
        # The Speech settings, as percentages and a voice id.
        self.rate = DEFAULT_RATE
        self.volume = DEFAULT_VOLUME
        self.voice = SYSTEM_VOICE
        self.pitch = DEFAULT_PITCH

    def speak(
        self,
        text: SpeechText,
        interrupt: bool = True,
        key: str | None = None,
        priority: int = NORMAL,
        replace: bool = False,
        max_age: float | None = None,
        own_voice: bool = False,
    ) -> None:
        """
        Say some text.

        interrupt=True (the default) stops whatever is talking, forgets
        everything waiting, and says this right away, which is what
        focus changes want. False puts it in line after the current
        speech, which suits game events, and that's when the other
        arguments matter.

        Args:
            text: What to say. Anything that isn't text, like a Number,
                is turned into text first. A function is called at the
                moment of speaking, so a number is always up to date.
                Empty text is skipped.
            interrupt: Whether to stop current speech and the line first.
            key: What the message is about, like "speed". A new message
                replaces any waiting one with the same key.
            priority: How urgent it is: LOW, NORMAL, HIGH or URGENT. It
                goes ahead of lower ones waiting, and cuts off the
                sentence being spoken if that one is lower.
            replace: Whether to cut off the sentence being spoken when
                it has the same key, since this is fresher news.
            max_age: Seconds it may wait before it's dropped as stale,
                or None to wait as long as it takes.
            own_voice: Whether to say it in the game's own voice even
                while the Use screen reader setting is on, like the help
                window's continuous reading, which needs to know when
                each sentence ends.
        """

        if not callable(text):
            text = str(text).strip()
            if not text:
                return

        if interrupt:
            self.silence()
        else:
            if key is not None:
                self.waiting = [m for m in self.waiting if m.key != key]
            if self._should_cut_off(key, priority, replace):
                self._stop()
                self.current = None

        self.waiting.append(
            Message(
                text,
                key,
                priority,
                self._clock(),
                max_age,
                next(self._order),
                own_voice,
            )
        )
        self._feed()

    def silence(self) -> None:
        """Stop talking right now and forget everything waiting."""
        self.waiting.clear()
        self.current = None
        self._stop()

    def skip(self) -> None:
        """
        Stop the sentence being spoken, like pressing Control in a
        screen reader. Waiting game speech is forgotten too, but waiting
        mono assist callouts stay, so the next one is spoken on the next
        frame. With nothing speaking, it does nothing.
        """
        self.waiting = [m for m in self.waiting if m.priority >= CALLOUT]
        self.current = None
        self._stop()

    def clear_waiting(self) -> None:
        """
        Forget every waiting message, but let the current sentence
        finish, like when bigger news is about to make the rest stale.
        """
        self.waiting.clear()

    def set_muted(self, muted: bool) -> None:
        """
        Turn speech off or on. Muting also silences current speech.

        Args:
            muted: True to turn speech off.
        """
        self.muted = muted
        if muted:
            self.silence()

    def update(self) -> None:
        """
        Let the backend do its work, then start the next waiting message
        if speech has finished. The App calls this once a frame.
        """

        self.pump()
        self._feed()

    @property
    def busy(self) -> bool:
        """True while speech is going or messages are still waiting."""
        return self.is_speaking or bool(self.waiting)

    @property
    def last(self) -> str | None:
        """The most recent line spoken, or None."""
        return self.history[-1] if self.history else None

    # ---------- rate, volume, voice and pitch ----------

    def set_rate(self, percent: int) -> None:
        """
        Change how fast speech talks, from the next sentence on.

        Args:
            percent: From 0 to 100. Fifty is the computer's own rate.
        """

        self.rate = percent
        self._apply_voice_settings()

    def set_volume(self, percent: int) -> None:
        """
        Change how loud speech is, from the next sentence on.

        Args:
            percent: From 0 to 100. A hundred is the computer's own.
        """

        self.volume = percent
        self._apply_voice_settings()

    def set_voice(self, voice_id: str) -> None:
        """
        Change which voice talks, from the next sentence on.

        Args:
            voice_id: One of voices()'s ids, or SYSTEM_VOICE for the
                computer's own. A voice the computer doesn't have plays
                as the computer's own.
        """

        self.voice = voice_id
        self._apply_voice_settings()

    def set_pitch(self, semitones: int) -> None:
        """
        Change how high or low speech is, from the next sentence on. A
        Speaker that can't change pitch ignores it.

        Args:
            semitones: From LOWEST_PITCH to HIGHEST_PITCH. Zero is the
                voice's own pitch.
        """

        self.pitch = max(LOWEST_PITCH, min(HIGHEST_PITCH, semitones))
        self._apply_voice_settings()

    @property
    def supports_pitch(self) -> bool:
        """True if this Speaker can change pitch. Backends fill this in."""
        return False

    @property
    def supports_voice_settings(self) -> bool:
        """True if this Speaker can change rate, volume and voice. A
        screen reader speaks with the player's own, so it can't."""
        return True

    def set_screen_reader(self, on: bool) -> None:
        """
        Talk through the player's screen reader, or stop. Only a
        ScreenReaderSwitch can, so other Speakers ignore it.

        Args:
            on: True to use the screen reader.
        """

    def test_screen_reader(self, text: str) -> None:
        """
        Say text through the player's screen reader, even while Use
        screen reader is off, so they can hear it works first. Only a
        ScreenReaderSwitch can reach one, so others say none is running.

        Args:
            text: What to say.
        """

        self.speak(NO_SCREEN_READER)

    def test_own_voice(self, text: str) -> None:
        """
        Say text with the game's own voice, even while the screen reader
        talks, so the Speech settings can be heard.

        Args:
            text: What to say.
        """

        self.speak(text)

    def voices(self) -> list[Voice]:
        """
        List the voices this Speaker can use. Backends fill this in.

        Returns:
            Every voice, in any order. The base Speaker has none.
        """

        return []

    @property
    def system_language(self) -> str:
        """The language the computer's own voice speaks, like "en-US"."""
        return computer_language()

    # ---------- the line ----------

    def _should_cut_off(self, key: str | None, priority: int, replace: bool) -> bool:
        """
        Check whether a new message should cut off the one being spoken.

        Args:
            key: The new message's key.
            priority: The new message's priority.
            replace: Whether it replaces speech with the same key.

        Returns:
            True if the current sentence should stop.
        """

        if self.current is None or not self.is_speaking:
            return False
        if priority > self.current.priority:
            return True
        return replace and key is not None and key == self.current.key

    def _next_message(self) -> Message | None:
        """
        Take the next message to speak out of the line, highest priority
        first and oldest first within a priority, dropping stale ones.

        Returns:
            The message, or None if nothing is waiting.
        """

        now = self._clock()
        self.waiting = [m for m in self.waiting if not m.is_stale(now)]
        if not self.waiting:
            return None
        best = max(self.waiting, key=lambda m: (m.priority, -m.order))
        self.waiting.remove(best)
        return best

    def _feed(self) -> None:
        """Hand the backend the next message, if it has finished talking."""
        if self.is_speaking:
            return
        self.current = None
        # A message whose text turns out empty is skipped, so keep going
        # until one is really said or the line is empty.
        while (message := self._next_message()) is not None:
            text = self._resolve(message)
            if not text:
                continue
            self.history.append(text)
            del self.history[:-HISTORY_LIMIT]
            for listener in self.listeners:
                listener(text)
            if self.muted:
                continue
            self.current = message
            self._choose_voice(message)
            self._say(text)
            if self.is_speaking:
                return
            # A backend that finished at once (or can't talk) leaves
            # nothing to wait for, so carry on down the line.
            self.current = None

    def _resolve(self, message: Message) -> str:
        """
        Get a message's text, calling it first if it's a function.

        Args:
            message: The message.

        Returns:
            Its text, stripped, or "" if it was empty or the function
            failed.
        """

        text = message.text
        if callable(text):
            try:
                text = text()
            except Exception as error:  # noqa: BLE001 - speech must never crash a game
                print(f"Speech text failed: {error}")
                return ""
        return str(text).strip() if text is not None else ""

    # ---------- for backends to fill in ----------

    def _choose_voice(self, message: Message) -> None:
        """
        Pick which voice says a message, just before it's spoken. Only
        ScreenReaderSwitch has a choice, so this does nothing.

        Args:
            message: The message about to be spoken.
        """

    def _say(self, text: str) -> None:
        """
        Start saying text. Backends fill this in.

        Args:
            text: What to say, already stripped and not empty.
        """

    def _stop(self) -> None:
        """Stop talking right now. Backends fill this in."""

    def _apply_voice_settings(self) -> None:
        """Put rate, volume, voice and pitch to work. Backends fill this in."""

    def pump(self) -> None:
        """Let the backend do its work. update() calls it once a frame."""

    @property
    def is_speaking(self) -> bool:
        """True while the backend is still talking. Backends fill this in."""
        return False

    def shutdown(self) -> None:
        """Called once when the game closes."""


class RecordingSpeaker(Speaker):
    """
    A silent Speaker for tests and headless mode.

    Everything it's asked to say lands in history, and it counts how
    many times it was silenced, so tests can check interrupts too.

    It never really talks, so is_speaking is False unless a test sets
    speaking to True to pretend speech is still going. Silencing sets
    it back to False, like stopping real speech would.

    Set hold_speech to True to pretend every line takes a while: each
    one leaves speaking True until the test calls finish(), so tests can
    check what waits in line and what cuts in.

    Tests can hand it voices to pretend the computer has, and say
    whether it pretends it can change pitch. It remembers the rate,
    volume, voice and pitch it was given, and voice_history lists each
    voice it switched to.
    """

    def __init__(
        self,
        voices: list[Voice] | None = None,
        system_language: str = "en-US",
        supports_pitch: bool = True,
    ) -> None:
        """
        Start with an empty history, no silences counted, and quiet.

        Args:
            voices: The voices to pretend the computer has, or None for
                none.
            system_language: The language to pretend the computer's own
                voice speaks.
            supports_pitch: Whether to pretend it can change pitch.
        """

        super().__init__()
        self.silence_count = 0
        self.speaking = False
        self.hold_speech = False
        self.voice_history: list[str] = []
        self._voices = list(voices or [])
        self._system_language = system_language
        self._supports_pitch = supports_pitch

    @property
    def supports_pitch(self) -> bool:
        """Whether it pretends it can change pitch."""
        return self._supports_pitch

    def voices(self) -> list[Voice]:
        """
        List the pretend voices.

        Returns:
            The voices it was made with.
        """

        return list(self._voices)

    @property
    def system_language(self) -> str:
        """The language it pretends the computer's own voice speaks."""
        return self._system_language

    def _apply_voice_settings(self) -> None:
        """Note each new voice in voice_history."""
        if not self.voice_history or self.voice_history[-1] != self.voice:
            self.voice_history.append(self.voice)

    def finish(self) -> None:
        """Pretend the current line just finished, and start the next."""
        self.speaking = False
        self.update()

    def _say(self, text: str) -> None:
        """
        Pretend to start talking, if hold_speech is on.

        Args:
            text: What to say.
        """
        if self.hold_speech:
            self.speaking = True

    @property
    def is_speaking(self) -> bool:
        """True only while a test pretends speech is going."""
        return self.speaking

    def _stop(self) -> None:
        """Count the silence instead of stopping anything."""
        self.silence_count += 1
        self.speaking = False


class ScreenReaderSwitch(Speaker):
    """
    Talks through a speech engine, or through the player's screen
    reader while the Use screen reader setting is on.

    Like a railway switch, it sends each line down one of two tracks.
    It keeps the line of waiting messages itself, and hands one sentence
    at a time to whichever Speaker is live, using that Speaker's own
    small backend methods. The Speech settings always go to the engine,
    which keeps the game's own voice ready even while the screen reader
    talks, so the settings dialog keeps showing them.

    The screen reader is only reached the first time it's switched on
    or tested, and again after none was running.

    The two test buttons borrow the other track for one sentence: the
    borrowed Speaker stays live until it finishes or is stopped.
    """

    def __init__(
        self,
        engine: Speaker,
        find_screen_reader: Callable[[], Speaker | None],
    ) -> None:
        """
        Start talking through the engine.

        Args:
            engine: The Speaker for the game's own voice.
            find_screen_reader: A function that returns a Speaker for
                the running screen reader, or None if there isn't one.
        """

        # Set before the base class starts, because it calls _stop().
        self.engine = engine
        self.screen_reader: Speaker | None = None
        self.using_screen_reader = False
        self._find_screen_reader = find_screen_reader
        # The Speaker borrowed for a test sentence, or None.
        self._borrowed: Speaker | None = None
        super().__init__()

    @property
    def live(self) -> Speaker:
        """The Speaker talking now: the screen reader or the engine."""
        if self._borrowed is not None:
            return self._borrowed
        if self.using_screen_reader and self.screen_reader is not None:
            return self.screen_reader
        return self.engine

    def set_screen_reader(self, on: bool) -> None:
        """
        Switch to the screen reader or back to the engine, cutting off
        whatever is being said.

        Args:
            on: True to use the screen reader.
        """

        if on == self.using_screen_reader:
            return
        self._stop()
        if on:
            self._reach_screen_reader()
        self.using_screen_reader = on and self.screen_reader is not None

    def _reach_screen_reader(self) -> None:
        """Look for the screen reader, unless it's already been found."""
        if self.screen_reader is None:
            self.screen_reader = self._find_screen_reader()

    def test_screen_reader(self, text: str) -> None:
        """
        Say text through the screen reader, whichever track is live, or
        say that none is running.

        Args:
            text: What to say.
        """

        self._reach_screen_reader()
        if self.screen_reader is None:
            self.speak(NO_SCREEN_READER)
        else:
            self._say_with(self.screen_reader, text)

    def test_own_voice(self, text: str) -> None:
        """
        Say text with the engine, whichever track is live.

        Args:
            text: What to say.
        """

        self._say_with(self.engine, text)

    def _say_with(self, speaker: Speaker, text: str) -> None:
        """
        Cut off current speech and say one sentence through a Speaker.

        Args:
            speaker: The engine or the screen reader.
            text: What to say.
        """

        self.silence()
        self._borrowed = speaker
        self.speak(text, interrupt=False)

    @property
    def supports_pitch(self) -> bool:
        """True if the engine can change pitch."""
        return self.engine.supports_pitch

    @property
    def supports_voice_settings(self) -> bool:
        """True if the engine can change rate, volume and voice."""
        return self.engine.supports_voice_settings

    def voices(self) -> list[Voice]:
        """
        List the engine's voices.

        Returns:
            The engine's voices.
        """

        return self.engine.voices()

    @property
    def system_language(self) -> str:
        """The language the engine's own voice speaks."""
        return self.engine.system_language

    def _say(self, text: str) -> None:
        """
        Hand text to the live Speaker.

        Args:
            text: What to say.
        """

        self.live._say(text)

    def _choose_voice(self, message: Message) -> None:
        """
        Borrow the engine for a message that asks for the game's own
        voice, while the screen reader is in use. It's given back once
        the sentence finishes, like the Test system voice button.

        Args:
            message: The message about to be spoken.
        """

        if message.own_voice and self.live is not self.engine:
            self._borrowed = self.engine

    def _stop(self) -> None:
        """Stop the live Speaker, and give back a borrowed one."""
        self.live._stop()
        self._borrowed = None

    def _apply_voice_settings(self) -> None:
        """Hand the rate, volume, voice and pitch to the engine."""
        self.engine.rate = self.rate
        self.engine.volume = self.volume
        self.engine.voice = self.voice
        self.engine.pitch = self.pitch
        self.engine._apply_voice_settings()

    def pump(self) -> None:
        """Let the live Speaker do its work, giving back a borrowed one
        once its sentence is done."""
        self.live.pump()
        if self._borrowed is not None and not self._borrowed.is_speaking:
            self._borrowed = None

    @property
    def is_speaking(self) -> bool:
        """True while the live Speaker is talking."""
        return self.live.is_speaking

    def shutdown(self) -> None:
        """Shut down the engine and the screen reader."""
        self.engine.shutdown()
        if self.screen_reader is not None:
            self.screen_reader.shutdown()


def default_speaker() -> Speaker:
    """
    The best Speaker for this computer: speech-dispatcher on Linux, and
    pyttsx3 everywhere else. (pyttsx3's Linux driver can't run in
    external loop mode, so it isn't an option there.) Setting
    SOUNDSTAGE_SPEECH to "prism" tries Prism's speech engine instead,
    falling back to those if Prism can't start.

    Returns:
        The new Speaker.
    """

    # Imported here, because the backends import Speaker from this file.
    choice = os.environ.get(SPEECH_VARIABLE, "").strip().lower()
    if choice == "prism":
        from . import prism_speaker

        speaker = prism_speaker.PrismSpeaker()
        if speaker.backend_name:
            print(f"Speaking through Prism's {speaker.backend_name}.")
            return speaker
    if sys.platform.startswith("linux"):
        from . import speech_dispatcher

        return speech_dispatcher.SpeechDispatcherSpeaker()
    from . import pyttsx3_speaker

    return pyttsx3_speaker.Pyttsx3Speaker()
