"""
Pyttsx3Speaker: talks out loud with pyttsx3 on macOS and Windows.

It uses pyttsx3's external loop mode, pumped once per frame by the
Engine, so speech and pygame share one thread. Games never use it
directly: default_speaker() in speech.py picks it.
"""

import contextlib
import sys
import time
from collections.abc import Callable
from typing import Any

from .speech import DEFAULT_PITCH, DEFAULT_RATE, DEFAULT_VOLUME, Speaker
from .voices import SYSTEM_VOICE, Voice, computer_language


class Pyttsx3Speaker(Speaker):
    """
    Talks out loud with pyttsx3.

    pyttsx3's runAndWait blocks, so this uses external loop mode
    instead: startLoop(False) once, then pump() every frame from the
    main thread. That keeps speech and pygame on the same thread.

    Knowing when speech has finished: every frame, after pumping, this
    checks the engine's isBusy. When it goes from busy back to idle,
    speech is done. Some drivers leave isBusy stuck, or never set it,
    so there's also a generous estimate from the word count and speech
    rate. Whichever answer comes first wins.

    If pyttsx3 can't start at all, it prints what it would have said,
    so the game keeps running instead of crashing.

    Rate, volume and voice: pyttsx3's stop() throws away every command
    waiting in its queue, property changes included, and every
    interrupt calls stop(). So changes are only noted when they're made,
    and handed to pyttsx3 just before the next sentence. Rate doubles
    every 25 percent above fifty and halves every 25 percent below, so
    a hundred percent is four times the computer's rate. Each voice has
    its own top speed, so the fastest stops may sound the same.

    Pitch, on macOS only: pyttsx3's Mac driver says pitch isn't
    supported, but Apple's speech synthesizer underneath it can change
    its "pitch base", so this reaches past pyttsx3 and sets that
    directly, the way the Accessible Running Game always has. Apple's
    pitch base isn't in semitones: going up, a semitone is about
    MAC_UNITS_UP of it, and going down about MAC_UNITS_DOWN. Switching
    voices puts the pitch back to the new voice's own, so the pitch is
    set again after every voice change, in pyttsx3's own queue, so it
    always lands after the voice. On Windows, pitch isn't supported.
    """

    # The estimate is stretched by this much and padded by this many
    # seconds, so it only kicks in when isBusy really is stuck.
    ESTIMATE_STRETCH = 1.5
    ESTIMATE_PADDING = 1.0

    # How many rate percent double the speed.
    RATE_DOUBLING = 25

    # How much of Apple's pitch base makes a semitone, measured by
    # recording Alex, Samantha and Daniel.
    MAC_UNITS_UP = 1.4
    MAC_UNITS_DOWN = 0.8

    def __init__(
        self,
        driver_name: str | None = None,
        engine: Any = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """
        driver_name picks a pyttsx3 driver, like "nsss" or "sapi5".
        None uses the computer's default. engine and clock exist so
        tests can pass in fakes.

        Args:
            driver_name: The pyttsx3 driver, or None for the default.
            engine: A pyttsx3 engine to use, or None to start one.
            clock: A function that returns the time in seconds.
        """

        super().__init__()
        self._clock = clock
        self._speaking = False
        self._seen_busy = False
        self._deadline = 0.0
        self._warned = False
        # True when rate, volume or voice changed since the last sentence.
        self._settings_changed = False
        self._voice_list: list[Voice] | None = None
        self._spoken_voice = SYSTEM_VOICE
        # The computer's own voice, rate and volume, read from pyttsx3
        # once it starts.
        self._system_voice_id: str | None = None
        self._system_rate = 200.0
        self._system_volume = 1.0
        # Apple's speech synthesizer, when there is one to set pitch on,
        # and its voice's own pitch base, read after each voice change.
        self._mac_synth: Any = None
        self._mac_base: float | None = None
        self._spoken_pitch = DEFAULT_PITCH

        self._engine = engine
        if self._engine is None:
            try:
                import pyttsx3

                self._engine = pyttsx3.init(driver_name)
            except Exception as error:  # noqa: BLE001 - any failure means no speech
                print(f"Speech unavailable ({error}). Printing instead.")
                return

        self._system_voice_id = self._call("getProperty", "voice")
        self._system_rate = self._call("getProperty", "rate") or self._system_rate
        volume = self._call("getProperty", "volume")
        if volume is not None:
            self._system_volume = volume

        self._mac_synth = _find_mac_synth(self._engine)

        try:
            self._engine.startLoop(False)
        except Exception as error:  # noqa: BLE001 - any failure means no speech
            print(f"Speech loop failed to start ({error}). Printing instead.")
            self._engine = None

    @property
    def supports_pitch(self) -> bool:
        """True on macOS, where Apple's speech synthesizer was found."""
        return self._mac_synth is not None

    @property
    def is_speaking(self) -> bool:
        """True while pyttsx3 is still talking, as best it can tell."""
        return self._speaking

    def pump(self) -> None:
        """Let pyttsx3 do its work and check whether speech has finished."""
        if self._engine is None:
            return

        if sys.platform == "darwin":
            _pump_macos_run_loop()
        self._call("iterate")

        if not self._speaking:
            return

        busy = bool(self._call("isBusy"))
        if busy:
            self._seen_busy = True
        if (self._seen_busy and not busy) or self._clock() > self._deadline:
            self._speaking = False
            self._seen_busy = False

    def shutdown(self) -> None:
        """Stop pyttsx3 and end its loop."""
        engine, self._engine = self._engine, None
        if engine is None:
            return
        for method in ("stop", "endLoop"):
            with contextlib.suppress(Exception):
                getattr(engine, method)()

    # ---------- backend parts ----------

    def _say(self, text: str) -> None:
        """
        Hand text to pyttsx3, or print it if speech isn't working.

        Args:
            text: What to say.
        """

        if self._engine is None:
            print(f"[speech] {text}")
            return

        if self._settings_changed:
            self._send_voice_settings()

        # Queued speech starts after whatever is already planned.
        start = max(self._clock(), self._deadline) if self._speaking else self._clock()
        self._deadline = start + self._estimate_seconds(text)
        self._speaking = True
        self._call("say", text)

    def _apply_voice_settings(self) -> None:
        """Note that rate, volume or voice changed, for the next sentence."""
        self._settings_changed = True

    def _send_voice_settings(self) -> None:
        """Hand pyttsx3 the voice (if it changed), then rate and volume,
        then the pitch, if it or the voice changed."""
        self._settings_changed = False
        voice_changed = self.voice != self._spoken_voice
        if voice_changed:
            known = self.voice == SYSTEM_VOICE or any(
                voice.id == self.voice for voice in self.voices()
            )
            voice_id = self.voice if known else SYSTEM_VOICE
            if voice_id == SYSTEM_VOICE:
                voice_id = self._system_voice_id
            if voice_id is not None:
                self._call("setProperty", "voice", voice_id)
            self._spoken_voice = self.voice
        speed = 2 ** ((self.rate - DEFAULT_RATE) / self.RATE_DOUBLING)
        self._call("setProperty", "rate", self._system_rate * speed)
        loudness = self.volume / DEFAULT_VOLUME
        self._call("setProperty", "volume", self._system_volume * loudness)
        if self._mac_synth is not None and (
            voice_changed or self.pitch != self._spoken_pitch
        ):
            if voice_changed:
                self._mac_base = None
            self._spoken_pitch = self.pitch
            # In pyttsx3's queue, so it lands after the voice change.
            with contextlib.suppress(Exception):
                self._engine.proxy._push(self._set_mac_pitch, ())

    def _set_mac_pitch(self) -> None:
        """
        Set Apple's pitch base to the pitch setting, reading the voice's
        own pitch base first if the voice just changed.
        """

        try:
            key = _pitch_base_key()
            if self._mac_base is None:
                value = self._mac_synth.objectForProperty_error_(key, None)
                if isinstance(value, tuple):
                    value = value[0]
                self._mac_base = float(value)
            units = self.MAC_UNITS_UP if self.pitch > 0 else self.MAC_UNITS_DOWN
            self._mac_synth.setObject_forProperty_error_(
                self._mac_base + self.pitch * units, key, None
            )
        except Exception as error:  # noqa: BLE001 - speech must never crash a game
            self._call_failed("pitch", error)

    def voices(self) -> list[Voice]:
        """
        List pyttsx3's voices, asking it only the first time.

        Returns:
            Every voice, with the language it speaks.
        """

        if self._voice_list is None:
            found = self._call("getProperty", "voices") if self._engine else None
            self._voice_list = []
            for voice in found or []:
                languages = getattr(voice, "languages", None) or [""]
                language = languages[0]
                if isinstance(language, bytes):
                    language = language.decode("utf-8", "replace")
                self._voice_list.append(
                    Voice(str(voice.id), str(voice.name or voice.id), str(language))
                )
        return self._voice_list

    @property
    def system_language(self) -> str:
        """The language the computer's own voice speaks, like "en-US"."""
        for voice in self.voices():
            if voice.id == self._system_voice_id and voice.language:
                return voice.language
        return computer_language()

    def _stop(self) -> None:
        """Tell pyttsx3 to stop talking."""
        self._speaking = False
        self._seen_busy = False
        self._deadline = self._clock()
        if self._engine is not None:
            self._call("stop")

    def _estimate_seconds(self, text: str) -> float:
        """
        A generous guess at how long text takes to say, as a backup for
        isBusy.

        Args:
            text: What's being said.

        Returns:
            Seconds, stretched and padded on purpose.
        """

        rate = self._call("getProperty", "rate") or 200
        words = max(1, len(text.split()))
        return words / rate * 60 * self.ESTIMATE_STRETCH + self.ESTIMATE_PADDING

    def _call(self, method: str, *args: Any) -> Any:
        """
        Call an engine method, swallowing errors so broken speech never
        crashes the game. The first error is printed; later ones aren't,
        so a broken driver doesn't flood the terminal every frame.

        Args:
            method: The engine method's name, like "say".
            *args: What to pass it.

        Returns:
            What the method returned, or None if it failed.
        """

        try:
            return getattr(self._engine, method)(*args)
        except Exception as error:  # noqa: BLE001 - speech must never crash a game
            self._call_failed(method, error)
            return None

    def _call_failed(self, method: str, error: Exception) -> None:
        """
        Print a speech error, but only the first one.

        Args:
            method: What failed, like "say".
            error: The error.
        """

        if not self._warned:
            print(f"Speech error in {method}: {error}")
            self._warned = True


def _pitch_base_key() -> Any:
    """
    Get the name Apple's speech synthesizer gives its pitch base.

    Returns:
        AppKit's NSSpeechPitchBaseProperty.

    Raises:
        ImportError: If this isn't a Mac.
    """

    from AppKit import NSSpeechPitchBaseProperty

    return NSSpeechPitchBaseProperty


def _find_mac_synth(engine: Any) -> Any:
    """
    Find Apple's speech synthesizer inside a pyttsx3 engine, if it's
    using the Mac driver and the pitch base can be read.

    Args:
        engine: The pyttsx3 engine.

    Returns:
        The NSSpeechSynthesizer, or None on Windows, with another
        driver, or if pyttsx3's insides have changed.
    """

    try:
        synth = engine.proxy._driver._tts
        synth.objectForProperty_error_(_pitch_base_key(), None)
        engine.proxy._push  # noqa: B018 - make sure the queue is there too
    except Exception:  # noqa: BLE001 - no Mac synthesizer means no pitch
        return None
    return synth


def _pump_macos_run_loop() -> None:
    """
    Give the macOS run loop a tiny, non-blocking turn, so the Mac voice
    can report that it finished a sentence promptly. Borrowed from the
    Accessible Running Game.
    """

    with contextlib.suppress(Exception):
        from Foundation import NSDate, NSDefaultRunLoopMode, NSRunLoop

        NSRunLoop.currentRunLoop().runMode_beforeDate_(
            NSDefaultRunLoopMode, NSDate.dateWithTimeIntervalSinceNow_(0)
        )
