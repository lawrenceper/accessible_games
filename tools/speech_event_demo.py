"""
Speech event tester for Soundstage Games, phase one.

A tiny pygame-ce window that speaks every key you press, so you can hear
how pyttsx3's events behave on this computer.

Keys:
    Any key      speaks "you pressed the E key" (and cuts off old speech)
    Control      silences speech
    F5           speaks a report of the last few finished events
    Escape       quits

Run it:
    python tools/speech_event_demo.py            uses this computer's default driver
    python tools/speech_event_demo.py avspeech   picks a driver by name (macOS
                                                 also has nsss and espeak)
"""

import sys
import time
from typing import Any

import pygame
import pyttsx3


class Speaker:
    """
    A small version of the framework's Speaker: pyttsx3 in external
    loop mode, with event tracking and a word-count fallback.
    """

    # Extra seconds added to every estimate, for the pause at the start
    # and end of each sentence.
    ESTIMATE_PADDING = 0.3

    def __init__(self, driver_name: str | None = None) -> None:
        """
        Start pyttsx3 in external loop mode and listen for its events.

        Args:
            driver_name: The pyttsx3 driver, or None for the default.
        """

        # debug=True makes pyttsx3 print errors raised inside our
        # callbacks. Without it, they vanish silently.
        self.engine = pyttsx3.init(driver_name, debug=True)

        self.engine.connect("started-utterance", self._on_started)
        self.engine.connect("finished-utterance", self._on_finished)
        self.engine.connect("error", self._on_error)

        self.current_name: str | None = None  # what the events say is talking
        self.pending = 0  # sentences said but not finished yet
        self.events_working = False  # becomes True after the first finish
        self.estimated_end = 0.0  # when the word-count guess says we're done
        self.finished_log: list[
            tuple[str, bool]
        ] = []  # (name, completed) pairs, newest last

        self.engine.startLoop(False)  # False: we pump it ourselves

    # ---------- talking ----------

    def say(self, text: str, name: str = "speech", interrupt: bool = True) -> None:
        """
        Say some text.

        Args:
            text: What to say.
            name: A label pyttsx3 hands back in its events.
            interrupt: Whether to stop current speech first.
        """

        now = time.monotonic()
        if interrupt:
            self.silence()
            start = now
        else:
            # Queued speech starts after whatever is already planned.
            start = max(now, self.estimated_end)

        # Count it BEFORE calling say: if the engine is idle, some drivers
        # start (and can even finish) the sentence inside say() itself.
        self.pending += 1
        self.engine.say(text, name)
        self.estimated_end = start + self._estimate_seconds(text)

    def silence(self) -> None:
        """Stop talking and forget anything queued."""
        self.engine.stop()
        # Some drivers never send finished-utterance after a stop, so
        # don't wait for one before forgetting the current sentence.
        self.current_name = None
        self.pending = 0
        self.estimated_end = time.monotonic()

    def pump(self) -> None:
        """Call once per frame. Most callbacks run during this call."""
        self.engine.iterate()

    def is_talking(self) -> bool:
        """
        Check whether speech is still going, by events if they work and
        by the word-count guess if they don't.

        Returns:
            True while talking.
        """

        if self.events_working:
            return self.pending > 0
        return time.monotonic() < self.estimated_end

    def shutdown(self) -> None:
        """End pyttsx3's loop."""
        self.engine.endLoop()

    # ---------- helpers ----------

    def _estimate_seconds(self, text: str) -> float:
        """
        Guess how long text takes to say from its word count.

        Args:
            text: What's being said.

        Returns:
            Seconds.
        """

        words_per_minute = self.engine.getProperty("rate") or 200
        words = max(1, len(text.split()))
        return words / words_per_minute * 60 + self.ESTIMATE_PADDING

    # ---------- callbacks (keep these tiny) ----------
    # The parameter names must match exactly, because pyttsx3 passes
    # them as keyword arguments: name=, completed=, exception=.

    def _on_started(self, name: str) -> None:
        """
        pyttsx3 started a sentence.

        Args:
            name: The sentence's label.
        """

        self.current_name = name

    def _on_finished(self, name: str, completed: bool) -> None:
        """
        pyttsx3 finished a sentence, or cut it off.

        Args:
            name: The sentence's label.
            completed: True if it was said all the way through.
        """

        self.current_name = None
        self.pending = max(0, self.pending - 1)
        self.events_working = True
        self.finished_log.append((name, completed))
        del self.finished_log[:-10]  # keep only the last 10

    def _on_error(self, name: str, exception: Any) -> None:
        """
        pyttsx3 hit an error while speaking.

        Args:
            name: The sentence's label.
            exception: The error.
        """

        self.current_name = None
        self.pending = max(0, self.pending - 1)
        print(f"Speech error in {name}: {exception}")


def report(speaker: Speaker) -> str:
    """
    Describe the last few finished events.

    Args:
        speaker: The Speaker to report on.

    Returns:
        A sentence to speak.
    """

    if not speaker.finished_log:
        return "No finished events yet. This driver may not send them."

    parts = []
    for name, completed in speaker.finished_log[-3:]:
        how = "finished" if completed else "cut off"
        parts.append(f"{name} {how}")
    return "Last events: " + ", ".join(parts) + "."


def main() -> None:
    """Open the window and speak every key until Escape."""
    driver_name = sys.argv[1] if len(sys.argv) > 1 else None

    pygame.init()
    pygame.display.set_mode((400, 200))
    pygame.display.set_caption("Speech event tester")
    clock = pygame.time.Clock()

    speaker = Speaker(driver_name)
    speaker.say("Speech event tester ready. Press any key.", name="welcome")

    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key in (pygame.K_LCTRL, pygame.K_RCTRL):
                    speaker.silence()
                elif event.key == pygame.K_F5:
                    speaker.say(report(speaker), name="report")
                else:
                    key_name = pygame.key.name(event.key).upper()
                    speaker.say(f"You pressed the {key_name} key", name=key_name)

        speaker.pump()
        clock.tick(60)

    speaker.shutdown()
    pygame.quit()


if __name__ == "__main__":
    main()
