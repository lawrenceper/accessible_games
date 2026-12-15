"""
Speech: everything the framework says out loud goes through a Speaker.

A Speaker is the framework's voice. Games and screens call speak() and
never care which backend is underneath, so new backends (a screen
reader, the macOS say command) can be added later without changing any
game code.

There are three Speakers so far:

    Pyttsx3Speaker           talks out loud with pyttsx3, using its
                             external loop mode, pumped once per frame
                             by the Engine. Used on macOS and Windows.
    SpeechDispatcherSpeaker  talks to Linux's speech-dispatcher over its
                             socket, the same speech system the Orca
                             screen reader uses. Used on Linux, because
                             pyttsx3's Linux driver can't run in
                             external loop mode and blocks while it
                             talks.
    RecordingSpeaker         makes no sound at all. It just writes down
                             what it was asked to say, like a court
                             stenographer, so tests can check exactly
                             what a player would hear.

default_speaker() picks the right one for the computer the game runs on.

Every Speaker keeps a history of spoken lines, even while muted. The
caption view and tests both read from it.

Every Speaker also keeps a line of waiting messages, so game events can
be queued with a key (a newer message about the same thing replaces a
waiting one), a priority (LOW, NORMAL, HIGH or URGENT: higher goes
first, and cuts off lower speech that's talking), replace (cut off
speech with the same key) and a max age (drop it if it waited too
long). The line hands the backend one message at a time.
"""

import contextlib
import itertools
import os
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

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
    """

    text: SpeechText
    key: str | None
    priority: int
    created: float
    max_age: float | None
    order: int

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

    def speak(
        self,
        text: SpeechText,
        interrupt: bool = True,
        key: str | None = None,
        priority: int = NORMAL,
        replace: bool = False,
        max_age: float | None = None,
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
            Message(text, key, priority, self._clock(), max_age, next(self._order))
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

    def _say(self, text: str) -> None:
        """
        Start saying text. Backends fill this in.

        Args:
            text: What to say, already stripped and not empty.
        """

    def _stop(self) -> None:
        """Stop talking right now. Backends fill this in."""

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
    """

    def __init__(self) -> None:
        """Start with an empty history, no silences counted, and quiet."""
        super().__init__()
        self.silence_count = 0
        self.speaking = False
        self.hold_speech = False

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

        # Queued speech starts after whatever is already planned.
        start = max(self._clock(), self._deadline) if self._speaking else self._clock()
        self._deadline = start + self._estimate_seconds(text)
        self._speaking = True
        self._call("say", text)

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
            if not self._warned:
                print(f"Speech error in {method}: {error}")
                self._warned = True
            return None


class SpeechDispatcherSpeaker(Speaker):
    """
    Talks to speech-dispatcher on Linux directly over its socket.

    speech-dispatcher is the speech system the Orca screen reader uses,
    so this follows the player's Orca voice and rate. It listens on a
    socket, which is like a private phone line between programs on the
    same computer, and speaks a simple text protocol called SSIP:

        SPEAK            then the text, then a line with only a dot
        CANCEL self      stop our own speech right away
        CANCEL all       stop everyone's speech, Orca's included
        QUIT             hang up

    Every command gets a reply starting with a three-digit number. 2xx
    means it worked. speech-dispatcher can also send events on its own,
    numbered 7xx; we ask for "end" and "cancel" events, so we know
    exactly when each sentence finishes or gets cut off.

    One connection stays open for the whole game, so messages always
    arrive in order, and nothing outside Python is needed, which keeps
    PyInstaller happy. If the connection fails, speech is printed
    instead, and the next speak() tries to reconnect.

    Priorities: speech-dispatcher makes lower-priority speech wait while
    higher-priority speech is talking. Orca speaks at "message" priority,
    and the default is the lower "text", which made a game stay silent
    until Orca finished. So we speak at "message" too, like Orca. When
    the game first connects, it also sends CANCEL all once, so whatever
    Orca was saying as the game launched stops and the game can speak
    right away. Reconnecting later doesn't cut Orca off again.
    """

    CLIENT_NAME = "soundstage"
    REPLY_TIMEOUT = 1.0
    RECONNECT_WAIT = 5.0

    # A safety net in case an "end" event never arrives: speech counts
    # as finished after a very generous guess from the word count.
    SAFETY_WORDS_PER_MINUTE = 90
    SAFETY_PADDING = 2.0

    def __init__(
        self,
        socket_path: str | None = None,
        connect: Callable[[str], socket.socket] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """
        socket_path defaults to speech-dispatcher's usual place. connect
        and clock exist so tests can pass in fakes; connect takes a path
        and returns a connected socket.

        Args:
            socket_path: Where speech-dispatcher listens, or None for the
                usual place.
            connect: A function that connects to a path, or None for the
                real one.
            clock: A function that returns the time in seconds.
        """

        super().__init__()
        self._clock = clock
        self._connect = connect or _connect_unix_socket
        self._socket_path = socket_path or speechd_socket_path()
        self._sock: socket.socket | None = None
        self._buffer = b""
        self._active: set[str] = set()  # ids of our messages still being spoken
        self._deadline = 0.0
        self._last_attempt: float | None = None
        self._warned = False
        self._first_connection = True
        self._open()

    @property
    def is_speaking(self) -> bool:
        """True while any of our messages hasn't ended or been cancelled."""
        return bool(self._active) and self._clock() < self._deadline

    def pump(self) -> None:
        """Collect any end or cancel events speech-dispatcher sent."""
        if self._sock is None:
            return
        try:
            self._sock.settimeout(0)
            while True:
                data = self._sock.recv(4096)
                if not data:
                    raise ConnectionError("speech-dispatcher hung up")
                self._buffer += data
        except (BlockingIOError, TimeoutError):
            pass
        except OSError as error:
            self._fail(error)
            return
        finally:
            if self._sock is not None:
                self._sock.settimeout(self.REPLY_TIMEOUT)

        while (block := self._take_block()) is not None:
            self._handle_event(block)

    def shutdown(self) -> None:
        """Stop our speech, say goodbye to speech-dispatcher, and hang up."""
        if self._sock is None:
            return
        with contextlib.suppress(OSError):
            self._command("CANCEL self")
            self._command("QUIT")
        self._close()

    # ---------- backend parts ----------

    def _say(self, text: str) -> None:
        """
        Send text to speech-dispatcher, or print it if it isn't reachable.

        Args:
            text: What to say.
        """

        if self._sock is None:
            self._maybe_reconnect()
        if self._sock is None:
            print(f"[speech] {text}")
            return

        try:
            self._command("SPEAK", expect="230")
            reply = self._send_text(text)
        except OSError as error:
            self._fail(error)
            print(f"[speech] {text}")
            return

        message_id = reply[0][4:]
        self._active.add(message_id)
        words = max(1, len(text.split()))
        start = max(self._clock(), self._deadline)
        self._deadline = start + words / self.SAFETY_WORDS_PER_MINUTE * 60
        self._deadline += self.SAFETY_PADDING

    def _stop(self) -> None:
        """Cancel our own speech."""
        self._active.clear()
        self._deadline = self._clock()
        if self._sock is None:
            return
        try:
            self._command("CANCEL self")
        except OSError as error:
            self._fail(error)

    # ---------- the connection ----------

    def _open(self) -> None:
        """Connect and set up the connection, or note the failure."""
        self._last_attempt = self._clock()
        try:
            self._sock = self._connect(self._socket_path)
            self._sock.settimeout(self.REPLY_TIMEOUT)
            self._buffer = b""
            user = os.environ.get("USER", "player").replace(":", "_") or "player"
            self._command(f"SET self CLIENT_NAME {user}:{self.CLIENT_NAME}:main")
            self._command("SET self NOTIFICATION end on")
            self._command("SET self NOTIFICATION cancel on")
            self._command("SET self PRIORITY message")
            if self._first_connection:
                self._command("CANCEL all")
                self._first_connection = False
        except OSError as error:
            self._fail(error)

    def _maybe_reconnect(self) -> None:
        """Try connecting again, if it's been long enough since the last try."""
        waited = self._clock() - self._last_attempt
        if waited >= self.RECONNECT_WAIT:
            self._open()

    def _fail(self, error: Exception) -> None:
        """
        Hang up after an error, printing a note the first time.

        Args:
            error: What went wrong.
        """

        if not self._warned:
            print(f"speech-dispatcher unavailable ({error}). Printing instead.")
            self._warned = True
        self._close()

    def _close(self) -> None:
        """Close the socket and forget any messages in flight."""
        if self._sock is not None:
            with contextlib.suppress(OSError):
                self._sock.close()
        self._sock = None
        self._active.clear()

    # ---------- talking SSIP ----------

    def _command(self, line: str, expect: str = "2") -> list[str]:
        """
        Send one command and return its reply lines.

        Args:
            line: The SSIP command, like "CANCEL self".
            expect: What the reply code must start with.

        Returns:
            The reply's lines.

        Raises:
            ConnectionError: If the reply doesn't start with expect.
        """
        self._sock.sendall(line.encode("utf-8") + b"\r\n")
        return self._read_reply(expect)

    def _send_text(self, text: str) -> list[str]:
        """
        Send the text after SPEAK. Each line ends with \\r\\n, a lone dot
        ends the message, and a line that starts with a dot gets a second
        dot so it isn't mistaken for the end.

        Args:
            text: What to say.

        Returns:
            The reply's lines. The first holds the message id.
        """

        lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        lines = ["." + line if line.startswith(".") else line for line in lines]
        data = "\r\n".join([*lines, "."]) + "\r\n"
        self._sock.sendall(data.encode("utf-8"))
        return self._read_reply("225")

    def _read_reply(self, expect: str) -> list[str]:
        """
        Wait for the reply to our last command. Events that arrive
        first are handled along the way.

        Args:
            expect: What the reply code must start with.

        Returns:
            The reply's lines.

        Raises:
            ConnectionError: If speech-dispatcher hangs up or replies
                with something unexpected.
        """

        while True:
            block = self._take_block()
            if block is None:
                data = self._sock.recv(4096)
                if not data:
                    raise ConnectionError("speech-dispatcher hung up")
                self._buffer += data
                continue
            if block[-1].startswith("7"):
                self._handle_event(block)
                continue
            if not block[-1].startswith(expect):
                raise ConnectionError(f"unexpected reply: {block[-1]}")
            return block

    def _take_block(self) -> list[str] | None:
        """
        Take one complete reply out of the buffer, as a list of lines.
        A reply ends at a line whose fourth character is a space, like
        "225 OK MESSAGE QUEUED". Lines before it use a dash instead.

        Returns:
            The reply's lines, or None if no complete reply has arrived.
        """

        lines = []
        rest = self._buffer
        while b"\r\n" in rest:
            raw, rest = rest.split(b"\r\n", 1)
            line = raw.decode("utf-8", "replace")
            lines.append(line)
            if line[3:4] == " ":
                self._buffer = rest
                return lines
        return None

    def _handle_event(self, block: list[str]) -> None:
        """
        702 means a message ended and 703 means it was cancelled. The
        first line holds the message id, like "702-15".

        Args:
            block: The event's lines.
        """

        code = block[-1][:3]
        if code in ("702", "703"):
            self._active.discard(block[0][4:])


def speechd_socket_path() -> str:
    """
    Where speech-dispatcher listens: the SPEECHD_ADDRESS setting if
    there is one, otherwise its usual spot in the runtime folder.

    Returns:
        The socket's path.
    """

    address = os.environ.get("SPEECHD_ADDRESS", "")
    if address.startswith("unix_socket:"):
        return address.split(":", 1)[1]

    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        return os.path.join(runtime, "speech-dispatcher", "speechd.sock")
    return os.path.expanduser("~/.cache/speech-dispatcher/speechd.sock")


def _connect_unix_socket(path: str) -> socket.socket:
    """
    Connect to speech-dispatcher. If it isn't running yet, start it the
    same way spd-say would, then try once more.

    Args:
        path: The socket's path.

    Returns:
        The connected socket.
    """

    try:
        return _open_unix_socket(path)
    except (FileNotFoundError, ConnectionRefusedError):
        program = shutil.which("speech-dispatcher")
        if program is None:
            raise
        subprocess.run(
            [program, "--spawn"], timeout=5, check=False, capture_output=True
        )
        return _open_unix_socket(path)


def _open_unix_socket(path: str) -> socket.socket:
    """
    Connect to a Unix socket, closing it again if that fails.

    Args:
        path: The socket's path.

    Returns:
        The connected socket.
    """

    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.connect(path)
    except OSError:
        sock.close()
        raise
    return sock


def default_speaker() -> Speaker:
    """
    The best Speaker for this computer: speech-dispatcher on Linux, and
    pyttsx3 everywhere else. (pyttsx3's Linux driver can't run in
    external loop mode, so it isn't an option there.)

    Returns:
        The new Speaker.
    """

    if sys.platform.startswith("linux"):
        return SpeechDispatcherSpeaker()
    return Pyttsx3Speaker()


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
