"""Tests for the Speaker classes."""

from soundstage_games.speech import HISTORY_LIMIT, Pyttsx3Speaker, RecordingSpeaker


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


def test_queued_speech_extends_the_estimate():
    speaker, engine, _ = make_speaker()
    speaker.speak("One two three four five six")
    first_deadline = speaker._deadline
    speaker.speak("Seven eight", interrupt=False)
    assert speaker._deadline > first_deadline
    assert engine.said() == ["One two three four five six", "Seven eight"]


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
