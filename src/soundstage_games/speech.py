"""
Speech: everything the framework says out loud goes through a Speaker.

A Speaker is the framework's voice. Games and screens call speak() and
never care which backend is underneath, so new backends (a screen
reader, the macOS say command) can be added later without changing any
game code.

There are two Speakers so far:

    Pyttsx3Speaker    talks out loud with pyttsx3, using its external
                      loop mode, pumped once per frame by the Engine.
    RecordingSpeaker  makes no sound at all. It just writes down what
                      it was asked to say, like a court stenographer,
                      so tests can check exactly what a player would
                      hear.

Every Speaker keeps a history of spoken lines, even while muted. The
caption view and tests both read from it.
"""

import contextlib
import sys
import time

# How many spoken lines to remember. Plenty for the caption view and
# tests, without growing forever during a long game.
HISTORY_LIMIT = 200


class Speaker:
    """
    The base class every speech backend builds on.

    It handles the parts that are the same for every backend: skipping
    empty text, muting, interrupting, and keeping the history. A
    backend only fills in the four small methods at the bottom.
    """

    def __init__(self):
        self.history = []
        self.muted = False

    def speak(self, text, interrupt=True):
        """
        Say some text.

        interrupt=True (the default) stops whatever is talking and says
        this right away, which is what focus changes want. False queues
        it after the current speech, which suits game events.
        """

        text = str(text).strip()
        if not text:
            return

        self.history.append(text)
        del self.history[:-HISTORY_LIMIT]

        if self.muted:
            return
        if interrupt:
            self.silence()
        self._say(text)

    def silence(self):
        """Stop talking right now and forget anything queued."""
        self._stop()

    def set_muted(self, muted):
        """Turn speech off or on. Muting also silences current speech."""
        self.muted = muted
        if muted:
            self.silence()

    @property
    def last(self):
        """The most recent line spoken, or None."""
        return self.history[-1] if self.history else None

    # ---------- for backends to fill in ----------

    def _say(self, text):
        pass

    def _stop(self):
        pass

    def pump(self):
        """Called once per frame by the Engine."""

    @property
    def is_speaking(self):
        return False

    def shutdown(self):
        """Called once when the game closes."""


class RecordingSpeaker(Speaker):
    """
    A silent Speaker for tests and headless mode.

    Everything it's asked to say lands in history, and it counts how
    many times it was silenced, so tests can check interrupts too.
    """

    def __init__(self):
        super().__init__()
        self.silence_count = 0

    def _stop(self):
        self.silence_count += 1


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
    """

    # The estimate is stretched by this much and padded by this many
    # seconds, so it only kicks in when isBusy really is stuck.
    ESTIMATE_STRETCH = 1.5
    ESTIMATE_PADDING = 1.0

    def __init__(self, driver_name=None, engine=None, clock=time.monotonic):
        """
        driver_name picks a pyttsx3 driver, like "nsss" or "sapi5".
        None uses the computer's default. engine and clock exist so
        tests can pass in fakes.
        """

        super().__init__()
        self._clock = clock
        self._speaking = False
        self._seen_busy = False
        self._deadline = 0.0
        self._warned = False

        self._engine = engine
        if self._engine is None:
            try:
                import pyttsx3

                self._engine = pyttsx3.init(driver_name)
            except Exception as error:  # noqa: BLE001 - any failure means no speech
                print(f"Speech unavailable ({error}). Printing instead.")
                return

        try:
            self._engine.startLoop(False)
        except Exception as error:  # noqa: BLE001 - any failure means no speech
            print(f"Speech loop failed to start ({error}). Printing instead.")
            self._engine = None

    @property
    def is_speaking(self):
        return self._speaking

    def pump(self):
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

    def shutdown(self):
        engine, self._engine = self._engine, None
        if engine is None:
            return
        for method in ("stop", "endLoop"):
            with contextlib.suppress(Exception):
                getattr(engine, method)()

    # ---------- backend parts ----------

    def _say(self, text):
        if self._engine is None:
            print(f"[speech] {text}")
            return

        # Queued speech starts after whatever is already planned.
        start = max(self._clock(), self._deadline) if self._speaking else self._clock()
        self._deadline = start + self._estimate_seconds(text)
        self._speaking = True
        self._call("say", text)

    def _stop(self):
        self._speaking = False
        self._seen_busy = False
        self._deadline = self._clock()
        if self._engine is not None:
            self._call("stop")

    def _estimate_seconds(self, text):
        rate = self._call("getProperty", "rate") or 200
        words = max(1, len(text.split()))
        return words / rate * 60 * self.ESTIMATE_STRETCH + self.ESTIMATE_PADDING

    def _call(self, method, *args):
        """
        Call an engine method, swallowing errors so broken speech never
        crashes the game. The first error is printed; later ones aren't,
        so a broken driver doesn't flood the terminal every frame.
        """

        try:
            return getattr(self._engine, method)(*args)
        except Exception as error:  # noqa: BLE001 - speech must never crash a game
            if not self._warned:
                print(f"Speech error in {method}: {error}")
                self._warned = True
            return None


def _pump_macos_run_loop():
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
