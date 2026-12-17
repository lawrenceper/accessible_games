"""Tests for the Speaker classes."""

import os

from soundstage_games import pyttsx3_speaker, speech, speech_dispatcher
from soundstage_games.pyttsx3_speaker import Pyttsx3Speaker
from soundstage_games.speech import HISTORY_LIMIT, RecordingSpeaker
from soundstage_games.speech_dispatcher import SpeechDispatcherSpeaker


class FakeClock:
    """A clock tests can move forward by hand."""

    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


class FakeEngine:
    """Stands in for a pyttsx3 engine and remembers what it was told."""

    def __init__(self, rate=200):
        self.calls = []
        self.busy = False
        self.rate = rate

    def startLoop(self, use_driver_loop):
        self.calls.append(("startLoop", use_driver_loop))

    def say(self, text):
        self.calls.append(("say", text))

    def stop(self):
        self.calls.append(("stop",))

    def iterate(self):
        pass

    def isBusy(self):
        return self.busy

    def getProperty(self, name):
        return self.rate if name == "rate" else None

    def endLoop(self):
        self.calls.append(("endLoop",))

    def said(self):
        return [call[1] for call in self.calls if call[0] == "say"]


def make_speaker():
    engine = FakeEngine()
    clock = FakeClock()
    return Pyttsx3Speaker(engine=engine, clock=clock), engine, clock


# ---------- the shared Speaker behaviour, via RecordingSpeaker ----------


def test_speak_records_history_in_order():
    speaker = RecordingSpeaker()
    speaker.speak("Main menu")
    speaker.speak("Play")
    assert speaker.history == ["Main menu", "Play"]
    assert speaker.last == "Play"


def test_empty_text_is_skipped():
    speaker = RecordingSpeaker()
    speaker.speak("   ")
    speaker.speak("")
    assert speaker.history == []
    assert speaker.last is None


def test_interrupt_silences_first_but_queue_does_not():
    speaker = RecordingSpeaker()
    speaker.speak("One")
    speaker.speak("Two", interrupt=False)
    assert speaker.silence_count == 1


def test_muted_speech_still_goes_into_history():
    speaker = RecordingSpeaker()
    speaker.set_muted(True)
    speaker.speak("Hidden but captioned")
    assert speaker.history == ["Hidden but captioned"]


def test_history_is_capped():
    speaker = RecordingSpeaker()
    for number in range(HISTORY_LIMIT + 5):
        speaker.speak(str(number))
    assert len(speaker.history) == HISTORY_LIMIT
    assert speaker.last == str(HISTORY_LIMIT + 4)


# ---------- Pyttsx3Speaker, with a fake engine ----------


def test_starts_external_loop_without_driver_loop():
    _, engine, _ = make_speaker()
    assert engine.calls[0] == ("startLoop", False)


def test_interrupt_stops_engine_before_speaking():
    speaker, engine, _ = make_speaker()
    speaker.speak("Hello")
    assert engine.calls[-2:] == [("stop",), ("say", "Hello")]


def test_muted_speaker_says_nothing_out_loud():
    speaker, engine, _ = make_speaker()
    speaker.set_muted(True)
    speaker.speak("Shh")
    assert engine.said() == []


def test_finishes_when_is_busy_goes_back_to_idle():
    speaker, engine, _ = make_speaker()
    speaker.speak("Hello there")
    assert speaker.is_speaking

    engine.busy = True
    speaker.pump()
    assert speaker.is_speaking

    engine.busy = False
    speaker.pump()
    assert not speaker.is_speaking


def test_not_done_before_is_busy_ever_turns_on():
    # Some drivers take a frame or two before isBusy turns on, so an
    # idle reading right after speaking must not count as finished.
    speaker, _, _ = make_speaker()
    speaker.speak("Hello there")
    speaker.pump()
    assert speaker.is_speaking


def test_estimate_rescues_a_stuck_is_busy():
    speaker, engine, clock = make_speaker()
    speaker.speak("Two words")
    engine.busy = True
    speaker.pump()

    clock.now += 60
    speaker.pump()
    assert not speaker.is_speaking


def test_silence_stops_speaking_right_away():
    speaker, engine, _ = make_speaker()
    speaker.speak("Hello")
    speaker.silence()
    assert not speaker.is_speaking
    assert engine.calls[-1] == ("stop",)


def test_queued_speech_waits_for_pyttsx3_to_finish():
    speaker, engine, _ = make_speaker()
    speaker.speak("One two three four five six")
    speaker.speak("Seven eight", interrupt=False)
    assert engine.said() == ["One two three four five six"]
    engine.busy = True
    speaker.update()
    assert engine.said() == ["One two three four five six"]
    engine.busy = False
    speaker.update()
    assert engine.said() == ["One two three four five six", "Seven eight"]


def test_queued_speech_goes_on_when_the_estimate_runs_out():
    speaker, engine, clock = make_speaker()
    speaker.speak("Hello")
    speaker.speak("Again", interrupt=False)
    clock.now += 60
    speaker.update()
    assert engine.said() == ["Hello", "Again"]


def test_engine_errors_never_crash():
    class BrokenEngine(FakeEngine):
        def say(self, text):
            raise RuntimeError("driver exploded")

    speaker = Pyttsx3Speaker(engine=BrokenEngine(), clock=FakeClock())
    speaker.speak("Still fine")
    speaker.pump()
    assert speaker.last == "Still fine"


def test_shutdown_ends_the_loop():
    speaker, engine, _ = make_speaker()
    speaker.shutdown()
    assert engine.calls[-1] == ("endLoop",)


# ---------- SpeechDispatcherSpeaker, with a fake speech-dispatcher ----------


class FakeDispatcher:
    """
    Pretends to be speech-dispatcher's socket. It understands just
    enough SSIP to answer commands, receive SPEAK text, and send events.
    """

    def __init__(self):
        self.inbox = b""
        self.outbox = b""
        self.commands = []
        self.messages = []  # (id, text) for everything spoken
        self.receiving = False
        self.lines = []
        self.next_id = 1
        self.hung_up = False

    # what the speaker calls

    def settimeout(self, seconds):
        pass

    def sendall(self, data):
        self.inbox += data
        while b"\r\n" in self.inbox:
            raw, self.inbox = self.inbox.split(b"\r\n", 1)
            self._line(raw.decode("utf-8"))

    def recv(self, size):
        if self.hung_up:
            return b""
        if not self.outbox:
            raise BlockingIOError
        data, self.outbox = self.outbox[:size], self.outbox[size:]
        return data

    def close(self):
        pass

    # what tests call

    def end(self, message_id):
        self._reply(f"702-{message_id}", "702-1", "702 END")

    def spoken(self):
        return [text for _, text in self.messages]

    # inside the fake

    def _line(self, line):
        if self.receiving:
            if line == ".":
                self.receiving = False
                message_id = self.next_id
                self.next_id += 1
                self.messages.append((message_id, "\n".join(self.lines)))
                self._reply(f"225-{message_id}", "225 OK MESSAGE QUEUED")
            else:
                self.lines.append(line[1:] if line.startswith("..") else line)
            return

        self.commands.append(line)
        if line == "SPEAK":
            self.receiving = True
            self.lines = []
            self._reply("230 OK RECEIVING DATA")
        elif line.startswith("CANCEL"):
            self._reply("210 OK CANCELED")
        elif line == "QUIT":
            self._reply("231 HAPPY HACKING")
        else:
            self._reply("208 OK")

    def _reply(self, *lines):
        self.outbox += "".join(line + "\r\n" for line in lines).encode("utf-8")


def make_dispatcher():
    server = FakeDispatcher()
    clock = FakeClock()
    speaker = SpeechDispatcherSpeaker(
        socket_path="fake.sock", connect=lambda path: server, clock=clock
    )
    return speaker, server, clock


def test_dispatcher_introduces_itself_and_asks_for_events():
    _, server, _ = make_dispatcher()
    assert server.commands[0].startswith("SET self CLIENT_NAME ")
    assert server.commands[0].endswith(":soundstage:main")
    assert "SET self NOTIFICATION end on" in server.commands
    assert "SET self NOTIFICATION cancel on" in server.commands


def test_dispatcher_speaks_at_orcas_priority():
    # At the default "text" priority, speech waits until Orca is done.
    _, server, _ = make_dispatcher()
    assert "SET self PRIORITY message" in server.commands


def test_dispatcher_quiets_orca_once_when_the_game_starts():
    speaker, server, _ = make_dispatcher()
    assert server.commands.count("CANCEL all") == 1
    speaker.speak("Hello")
    speaker.speak("Again")
    assert server.commands.count("CANCEL all") == 1


def test_dispatcher_cancels_then_speaks():
    speaker, server, _ = make_dispatcher()
    speaker.speak("Hello")
    assert server.commands[-2:] == ["CANCEL self", "SPEAK"]
    assert server.spoken() == ["Hello"]


def test_dispatcher_queues_without_cancelling():
    speaker, server, _ = make_dispatcher()
    speaker.speak("One")
    speaker.speak("Two", interrupt=False)
    assert server.spoken() == ["One"]
    server.end(1)
    speaker.update()
    assert server.commands.count("CANCEL self") == 1
    assert server.spoken() == ["One", "Two"]


def test_dispatcher_knows_when_speech_ends():
    speaker, server, _ = make_dispatcher()
    speaker.speak("Hello there")
    speaker.pump()
    assert speaker.is_speaking

    server.end(1)
    speaker.pump()
    assert not speaker.is_speaking


def test_dispatcher_waits_for_every_queued_message():
    speaker, server, _ = make_dispatcher()
    speaker.speak("One")
    speaker.speak("Two", interrupt=False)
    server.end(1)
    speaker.update()
    assert speaker.is_speaking
    assert server.spoken() == ["One", "Two"]
    server.end(2)
    speaker.update()
    assert not speaker.is_speaking


def test_dispatcher_handles_events_arriving_mid_command():
    speaker, server, _ = make_dispatcher()
    speaker.speak("One")
    server.end(1)  # arrives before the reply to the next command
    speaker.speak("Two")
    assert server.spoken() == ["One", "Two"]
    assert speaker._active == {"2"}


def test_dispatcher_silence_ends_speaking_right_away():
    speaker, server, _ = make_dispatcher()
    speaker.speak("Hello")
    speaker.silence()
    assert not speaker.is_speaking
    assert server.commands[-1] == "CANCEL self"


def test_dispatcher_safety_net_when_end_never_arrives():
    speaker, _, clock = make_dispatcher()
    speaker.speak("three little words")
    clock.now += 60
    assert not speaker.is_speaking


def test_dispatcher_escapes_lines_starting_with_a_dot():
    speaker, server, _ = make_dispatcher()
    speaker.speak("first line\n.hidden dot\nlast line")
    assert server.spoken() == ["first line\n.hidden dot\nlast line"]


def test_dispatcher_missing_prints_instead_of_crashing(capsys):
    def no_dispatcher(path):
        raise FileNotFoundError("no socket")

    speaker = SpeechDispatcherSpeaker(
        socket_path="fake.sock", connect=no_dispatcher, clock=FakeClock()
    )
    speaker.speak("Still fine")
    speaker.pump()
    assert "[speech] Still fine" in capsys.readouterr().out
    assert speaker.last == "Still fine"


def test_dispatcher_reconnects_after_hanging_up():
    servers = []

    def connect(path):
        servers.append(FakeDispatcher())
        return servers[-1]

    clock = FakeClock()
    speaker = SpeechDispatcherSpeaker(socket_path="x", connect=connect, clock=clock)
    servers[0].hung_up = True
    speaker.pump()

    clock.now += SpeechDispatcherSpeaker.RECONNECT_WAIT
    speaker.speak("Back again")
    assert len(servers) == 2
    assert servers[1].spoken() == ["Back again"]
    # Only the game's first connection cuts Orca off.
    assert "CANCEL all" in servers[0].commands
    assert "CANCEL all" not in servers[1].commands
    assert "SET self PRIORITY message" in servers[1].commands


def test_dispatcher_shutdown_cancels_and_hangs_up():
    speaker, server, _ = make_dispatcher()
    speaker.shutdown()
    assert server.commands[-2:] == ["CANCEL self", "QUIT"]


def test_socket_path_follows_speechd_address(monkeypatch):
    monkeypatch.setenv("SPEECHD_ADDRESS", "unix_socket:/tmp/custom.sock")
    assert speech_dispatcher.speechd_socket_path() == "/tmp/custom.sock"


def test_socket_path_uses_runtime_folder(monkeypatch):
    monkeypatch.delenv("SPEECHD_ADDRESS", raising=False)
    monkeypatch.setenv("XDG_RUNTIME_DIR", "/run/user/1000")
    # os.path.join, so the expected path uses this computer's slashes.
    expected = os.path.join("/run/user/1000", "speech-dispatcher", "speechd.sock")
    assert speech_dispatcher.speechd_socket_path() == expected


def test_default_speaker_uses_dispatcher_on_linux(monkeypatch):
    monkeypatch.setattr(speech.sys, "platform", "linux")
    monkeypatch.setattr(
        speech_dispatcher, "SpeechDispatcherSpeaker", lambda: "dispatcher"
    )
    assert speech.default_speaker() == "dispatcher"


def test_default_speaker_uses_pyttsx3_elsewhere(monkeypatch):
    monkeypatch.setattr(speech.sys, "platform", "darwin")
    monkeypatch.setattr(pyttsx3_speaker, "Pyttsx3Speaker", lambda: "pyttsx3")
    assert speech.default_speaker() == "pyttsx3"
