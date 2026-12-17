"""
PrismSpeaker: talks through Prism, one library that reaches speech
engines and screen readers on every platform.

Prism (the prismatoid package, imported as prism) picks from Apple's
AVSpeech on macOS, SAPI and OneCore on Windows, speech-dispatcher on
Linux, and screen readers like NVDA, JAWS, VoiceOver and Orca. It's on
trial as the speech engine: set the SOUNDSTAGE_SPEECH environment
variable to "prism" to use it. It always reaches the player's screen
reader when the Use screen reader setting is on, through
running_screen_reader(). Games never use it directly.
"""

from __future__ import annotations

import contextlib
import time
from collections.abc import Callable
from typing import Any

from .speech import DEFAULT_RATE, DEFAULT_VOLUME, Speaker
from .voices import Voice, computer_language


class PrismSpeaker(Speaker):
    """
    Talks through a Prism backend.

    Speech engine or screen reader: by default it takes the
    highest-priority speech engine Prism can start, skipping screen
    readers, so rate, volume, pitch and voice all work and Control can
    always cut speech off. With screen_reader=True it takes Prism's
    best backend, which is the player's screen reader when one is
    running. Screen readers speak with the player's own voice and rate,
    so the Speech settings don't apply (supports_voice_settings is
    False) and can't say when they finish, so a guess from the word
    count is used instead.

    Knowing when speech has finished: Prism's speaking goes True a
    moment after speak(), not straight away, so like Pyttsx3Speaker
    this waits to see it go True and then False, with a generous guess
    from the word count as a backup.

    Settings: Prism's rate, volume and pitch run from 0 to 1, with 0.5
    the engine's own, and its top rate and volume are four times the
    engine's own, which matches Soundstage's rate scale. Volume is
    Prism's 0 to 1 straight from the percentage: measured on AVSpeech,
    OneCore and SAPI, Prism's full volume is exactly as loud as pyttsx3's
    full volume, and its 0.5 is 6 to 12 decibels quieter. Pitch is
    measured on AVSpeech: a
    semitone up is about PITCH_UP_STEP, and a semitone down about
    PITCH_DOWN_STEP, though AVSpeech only goes about two semitones down.
    Other engines may step differently. Voices are named, not numbered,
    since Prism's voice numbers can change.

    Every call into Prism swallows its errors, so broken speech prints
    instead of crashing the game.
    """

    PITCH_UP_STEP = 0.034
    PITCH_DOWN_STEP = 0.125

    # The backup guess at how long a sentence takes, at the engine's own
    # rate, stretched and padded so it only kicks in when speaking is
    # stuck or isn't supported.
    WORDS_PER_MINUTE = 180
    ESTIMATE_STRETCH = 1.5
    ESTIMATE_PADDING = 1.0

    # How many rate percent double the speed, as Prism's rate does.
    RATE_DOUBLING = 25

    def __init__(
        self,
        screen_reader: bool = False,
        context: Any = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """
        Start Prism and pick a backend. If Prism or every backend fails,
        it prints what it would have said instead.

        Args:
            screen_reader: True to use the player's running screen
                reader when there is one, False for a speech engine.
            context: A prism.Context to use, or None to start one. Tests
                pass a fake.
            clock: A function that returns the time in seconds.
        """

        super().__init__()
        self._clock = clock
        self._speaking = False
        self._seen_busy = False
        self._deadline = 0.0
        self._warned = False
        self._backend: Any = None
        self._features: Any = None
        self._default_voice = 0
        self._voice_list: list[Voice] | None = None

        try:
            if context is None:
                import prism

                context = prism.Context()
            self._context = context
            self._backend = (
                context.create_best() if screen_reader else self._best_engine()
            )
        except Exception as error:  # noqa: BLE001 - any failure means no speech
            print(f"Prism speech unavailable ({error}). Printing instead.")
            self._backend = None
            return

        self._features = self._backend.features
        if self.supports_voice_settings:
            self._default_voice = self._call(lambda: self._backend.voice) or 0

    def _best_engine(self) -> Any:
        """
        Start the highest-priority backend that's a speech engine.

        Returns:
            The backend.

        Raises:
            ValueError: If no speech engine starts.
        """

        for index in range(self._context.backends_count):
            try:
                backend = self._context.create(self._context.id_of(index))
            except Exception:  # noqa: BLE001, S112 - try the next one
                continue
            features = backend.features
            if features.supports_speak and not features.is_screen_reader:
                return backend
        raise ValueError("no speech engine could start")

    @property
    def backend_name(self) -> str:
        """Prism's name for the backend, like "AVSpeech", or "" with none."""
        return self._backend.name if self._backend is not None else ""

    @property
    def is_screen_reader(self) -> bool:
        """True if the backend is a screen reader rather than a speech engine."""
        return self._features is not None and bool(self._features.is_screen_reader)

    @property
    def supports_voice_settings(self) -> bool:
        """True for speech engines, False for screen readers."""
        features = self._features
        return (
            features is not None
            and not features.is_screen_reader
            and features.supports_set_rate
        )

    @property
    def supports_pitch(self) -> bool:
        """True for speech engines whose voices can change pitch."""
        return self.supports_voice_settings and bool(self._features.supports_set_pitch)

    @property
    def is_speaking(self) -> bool:
        """True while Prism is still talking, as best it can tell."""
        return self._speaking

    def pump(self) -> None:
        """Check whether the current sentence has finished."""
        if not self._speaking:
            return
        if self._features is not None and self._features.supports_is_speaking:
            busy = bool(self._call(lambda: self._backend.speaking))
            if busy:
                self._seen_busy = True
            elif self._seen_busy:
                self._finished()
                return
        if self._clock() > self._deadline:
            self._finished()

    def shutdown(self) -> None:
        """Stop speaking and let go of the backend."""
        if self._backend is not None:
            with contextlib.suppress(Exception):
                self._backend.stop()
        self._backend = None
        self._features = None

    # ---------- backend parts ----------

    def _say(self, text: str) -> None:
        """
        Hand text to Prism, or print it if speech isn't working.

        Args:
            text: What to say.
        """

        if self._backend is None:
            print(f"[speech] {text}")
            return
        self._speaking = True
        self._seen_busy = False
        self._deadline = self._clock() + self._estimate_seconds(text)
        self._call(lambda: self._backend.speak(text, interrupt=False))

    def _stop(self) -> None:
        """Tell Prism to stop talking and forget anything it queued. Some
        backends complain when nothing is talking, which doesn't matter."""
        self._finished()
        if self._backend is not None:
            with contextlib.suppress(Exception):
                self._backend.stop()

    def _finished(self) -> None:
        """Note that nothing is being spoken."""
        self._speaking = False
        self._seen_busy = False

    def _apply_voice_settings(self) -> None:
        """Hand Prism the rate, volume, voice and pitch, for the next sentence."""
        if not self.supports_voice_settings:
            return
        backend = self._backend

        def set_rate() -> None:
            backend.rate = self.rate / 100

        def set_volume() -> None:
            backend.volume = self.volume / DEFAULT_VOLUME

        def set_voice() -> None:
            backend.voice = self._voice_index(self.voice)

        self._call(set_rate)
        self._call(set_volume)
        self._call(set_voice)
        if self.supports_pitch:

            def set_pitch() -> None:
                backend.pitch = self._prism_pitch(self.pitch)

            self._call(set_pitch)

    def _prism_pitch(self, semitones: int) -> float:
        """
        Turn semitones into Prism's pitch, from 0 to 1.

        Args:
            semitones: The Pitch setting.

        Returns:
            Prism's pitch, where 0.5 is the voice's own.
        """

        step = self.PITCH_UP_STEP if semitones > 0 else self.PITCH_DOWN_STEP
        return max(0.0, min(1.0, 0.5 + semitones * step))

    def _voice_index(self, voice_id: str) -> int:
        """
        Find a voice's number in Prism's list, by its name.

        Args:
            voice_id: A voice name, or the computer's own voice.

        Returns:
            Its number, or the engine's own voice if it isn't there.
        """

        for index, voice in enumerate(self.voices()):
            if voice.id == voice_id:
                return index
        return self._default_voice

    def voices(self) -> list[Voice]:
        """
        List the engine's voices, asking Prism only the first time.

        Returns:
            Every voice, named by its name. Empty for screen readers.
        """

        if self._voice_list is not None:
            return self._voice_list
        self._voice_list = []
        if not self.supports_voice_settings:
            return self._voice_list
        backend = self._backend
        count = self._call(lambda: backend.voices_count) or 0
        for index in range(count):
            name = self._call(lambda index=index: backend.get_voice_name(index))
            language = self._call(lambda index=index: backend.get_voice_language(index))
            if name:
                self._voice_list.append(Voice(name, name, language or ""))
        return self._voice_list

    @property
    def system_language(self) -> str:
        """The language the engine's own voice speaks, like "en-US"."""
        voices = self.voices()
        if (
            0 <= self._default_voice < len(voices)
            and voices[self._default_voice].language
        ):
            return voices[self._default_voice].language
        return computer_language()

    def _estimate_seconds(self, text: str) -> float:
        """
        A generous guess at how long text takes to say, as a backup.

        Args:
            text: What's being said.

        Returns:
            Seconds, stretched and padded on purpose.
        """

        speed = 2 ** ((self.rate - DEFAULT_RATE) / self.RATE_DOUBLING)
        if not self.supports_voice_settings:
            speed = 1.0
        words = max(1, len(text.split()))
        seconds = words / (self.WORDS_PER_MINUTE * speed) * 60
        return seconds * self.ESTIMATE_STRETCH + self.ESTIMATE_PADDING

    def _call(self, action: Callable[[], Any]) -> Any:
        """
        Run a Prism call, swallowing errors so broken speech never
        crashes the game. Only the first error is printed.

        Args:
            action: The call, as a function with no arguments.

        Returns:
            What it returned, or None if it failed.
        """

        try:
            return action()
        except Exception as error:  # noqa: BLE001 - speech must never crash a game
            if not self._warned:
                print(f"Prism speech error: {error}")
                self._warned = True
            return None


def running_screen_reader() -> PrismSpeaker | None:
    """
    Reach the player's running screen reader through Prism.

    Returns:
        A PrismSpeaker talking through the screen reader, or None if
        Prism can't start or no screen reader is running.
    """

    speaker = PrismSpeaker(screen_reader=True)
    if speaker.is_screen_reader:
        print(f"Speaking through {speaker.backend_name}.")
        return speaker
    speaker.shutdown()
    print("No screen reader is running, so the game keeps its own voice.")
    return None
