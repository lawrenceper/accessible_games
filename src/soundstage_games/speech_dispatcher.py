"""
SpeechDispatcherSpeaker: talks to Linux's speech-dispatcher over its
socket, speaking its SSIP text protocol.

speech-dispatcher is the same speech system the Orca screen reader
uses. It's used on Linux because pyttsx3's Linux driver can't run in
external loop mode. Games never use it directly: default_speaker() in
speech.py picks it.
"""

import contextlib
import os
import shutil
import socket
import subprocess
import time
from collections.abc import Callable

from .speech import DEFAULT_PITCH, DEFAULT_RATE, DEFAULT_VOLUME, Speaker
from .voices import SYSTEM_VOICE, Voice, computer_language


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

    Rate, volume, voice and pitch: a fresh connection uses speech-dispatcher's
    own voice, rate and volume, so settings at those defaults send
    nothing. Others are sent with SET self, which changes only the
    game's own speech. Putting one back to the default hangs up and
    connects again, since SSIP can't say "go back to the default". Rate
    and volume map straight onto SSIP's -100 to 100. Pitch is in
    semitones, and SSIP_PER_SEMITONE of SSIP's pitch makes about a
    semitone in eSpeak NG (other voices may differ). Voices come from
    every output module (like RHVoice and eSpeak NG), each id written
    "module/voice name". Listing them uses a second, short connection,
    so the game's own settings aren't disturbed.
    """

    CLIENT_NAME = "soundstage"
    REPLY_TIMEOUT = 1.0

    # How much of SSIP's -100 to 100 pitch makes about a semitone.
    SSIP_PER_SEMITONE = 11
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
        # The SET commands this connection has been sent, by setting.
        self._applied: dict[str, tuple[str, ...]] = {}
        self._voice_list: list[Voice] | None = None
        self._system_language = ""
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
            self._applied = {}
            self._send_voice_settings()
        except OSError as error:
            self._fail(error)

    def _reopen(self) -> None:
        """Stop our speech, hang up and connect again, back at the defaults."""
        with contextlib.suppress(OSError):
            self._command("CANCEL self")
            self._command("QUIT")
        self._close()
        self._open()

    # ---------- rate, volume, voice and pitch ----------

    @property
    def supports_pitch(self) -> bool:
        """Always True: SSIP has a pitch setting."""
        return True

    def _apply_voice_settings(self) -> None:
        """Send the settings that changed, connecting again if one went
        back to speech-dispatcher's default."""
        if self._sock is None:
            return
        if any(name not in self._wanted_settings() for name in self._applied):
            self._reopen()
            return
        try:
            self._send_voice_settings()
        except OSError as error:
            self._fail(error)

    def _wanted_settings(self) -> dict[str, tuple[str, ...]]:
        """
        The SET commands for every setting that isn't at its default.

        Returns:
            Each setting's commands, by the setting's name.
        """

        wanted: dict[str, tuple[str, ...]] = {}
        if self.rate != DEFAULT_RATE:
            wanted["rate"] = (f"SET self RATE {(self.rate - DEFAULT_RATE) * 2}",)
        if self.volume != DEFAULT_VOLUME:
            wanted["volume"] = (f"SET self VOLUME {self.volume * 2 - 100}",)
        if self.pitch != DEFAULT_PITCH:
            pitch = max(-100, min(100, self.pitch * self.SSIP_PER_SEMITONE))
            wanted["pitch"] = (f"SET self PITCH {pitch}",)
        module, _, name = self.voice.partition("/")
        if self.voice != SYSTEM_VOICE and name:
            wanted["voice"] = (
                f"SET self OUTPUT_MODULE {module}",
                f"SET self SYNTHESIS_VOICE {name}",
            )
        return wanted

    def _send_voice_settings(self) -> None:
        """
        Send the SET commands this connection hasn't had yet. A command
        speech-dispatcher turns down, like an unknown voice, is ignored.
        """

        for name, lines in self._wanted_settings().items():
            if self._applied.get(name) == lines:
                continue
            for line in lines:
                self._command(line, expect="")
            self._applied[name] = lines

    def voices(self) -> list[Voice]:
        """
        List every output module's voices, asking only the first time.

        Returns:
            Every voice, with ids like "espeak-ng/English (America)".
            Empty if speech-dispatcher can't be reached.
        """

        if self._voice_list is not None:
            return self._voice_list
        main = self._sock, self._buffer
        voices: list[Voice] = []
        try:
            self._sock = self._connect(self._socket_path)
            self._sock.settimeout(self.REPLY_TIMEOUT)
            self._buffer = b""
            self._system_language = _reply_value(self._command("GET LANGUAGE"))
            modules = [line[4:] for line in self._command("LIST OUTPUT_MODULES")[:-1]]
            for module in modules:
                self._command(f"SET self OUTPUT_MODULE {module}", expect="")
                reply = self._command("LIST SYNTHESIS_VOICES", expect="")
                voices += _parse_voices(module, reply[:-1])
            self._command("QUIT", expect="")
            # Only a complete list is kept, so a failure tries again.
            self._voice_list = voices
        except OSError as error:
            print(f"Couldn't list speech-dispatcher's voices ({error}).")
        finally:
            if self._sock is not None and self._sock is not main[0]:
                with contextlib.suppress(OSError):
                    self._sock.close()
            self._sock, self._buffer = main
        return voices

    @property
    def system_language(self) -> str:
        """speech-dispatcher's own language, like "en-US"."""
        self.voices()
        return self._system_language or computer_language()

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
                data = self._sock.recv(65536)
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

        # Walks the buffer by position instead of splitting off copies,
        # since a voice list can be thousands of lines long.
        lines = []
        start = 0
        while (end := self._buffer.find(b"\r\n", start)) != -1:
            line = self._buffer[start:end].decode("utf-8", "replace")
            lines.append(line)
            start = end + 2
            if line[3:4] == " ":
                self._buffer = self._buffer[start:]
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


def _reply_value(reply: list[str]) -> str:
    """
    Read the value out of an SSIP GET reply, like "en-US" from
    ["251-en-US", "251 OK GET RETURNED"].

    Args:
        reply: The reply's lines.

    Returns:
        The value, or "" if the reply had none.
    """

    return reply[0][4:] if len(reply) > 1 else ""


def _parse_voices(module: str, lines: list[str]) -> list[Voice]:
    """
    Turn one output module's LIST SYNTHESIS_VOICES lines into voices.
    Each line looks like "249-English (America)+Annie\\ten-us\\tAnnie":
    the voice's name, its language and its variant ("none" if it has
    none).

    Args:
        module: The output module, like "espeak-ng".
        lines: The reply's lines, without the last "249 OK" line.

    Returns:
        The voices, with ids like "espeak-ng/English (America)+Annie".
    """

    voices = []
    for line in lines:
        parts = line[4:].split("\t")
        name = parts[0]
        if not name:
            continue
        language = parts[1] if len(parts) > 1 else ""
        variant = parts[2] if len(parts) > 2 else "none"
        spoken = variant if variant not in ("", "none") else name
        # eSpeak names its voices after their language, like "English
        # (Caribbean)", which names languages Soundstage doesn't know.
        language_name = name.split("+")[0] if module.startswith("espeak") else ""
        voices.append(Voice(f"{module}/{name}", spoken, language, language_name))
    return voices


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
