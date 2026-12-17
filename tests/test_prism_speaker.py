"""Tests for PrismSpeaker, Soundstage's Prism speech backend, with a
fake Prism so nothing really talks, plus how default_speaker and the
settings dialog treat it, all headless."""

import sys

import pytest
from test_speech import FakeClock

from soundstage_games import App, Menu
from soundstage_games import speech as speech_module
from soundstage_games.prism_speaker import PrismSpeaker
from soundstage_games.soundstage_settings import (
    PITCH,
    SPEECH_RATE,
    SPEECH_VOLUME,
    VOICE,
)
from soundstage_games.speech import SPEECH_VARIABLE, RecordingSpeaker
from soundstage_games.voices import SYSTEM_VOICE

PRIMARY = {"command": True} if sys.platform == "darwin" else {"control": True}


class Features:
    """A fake BackendFeatures."""

    def __init__(self, screen_reader=False, pitch=True, is_speaking=True):
        self.is_screen_reader = screen_reader
        self.supports_speak = True
        self.supports_set_rate = not screen_reader
        self.supports_set_pitch = pitch and not screen_reader
        self.supports_is_speaking = is_speaking


class FakeBackend:
    """A fake Prism backend that remembers what it was told."""

    VOICES = (("Samantha", "en-US"), ("Daniel", "en-GB"), ("Thomas", "fr-FR"))

    def __init__(self, name="AVSpeech", **features):
        self.name = name
        self.features = Features(**features)
        self.calls = []
        self.speaking = False
        self.rate = 0.5
        self.volume = 0.5
        self.pitch = 0.5
        self.voice = 0
        self.fail = False

    def speak(self, text, interrupt=False):
        if self.fail:
            raise RuntimeError("broken")
        self.calls.append(("speak", text, interrupt))

    def stop(self):
        self.calls.append(("stop",))
        self.speaking = False

    @property
    def voices_count(self):
        if self.features.is_screen_reader:
            raise NotImplementedError
        return len(self.VOICES)

    def get_voice_name(self, index):
        return self.VOICES[index][0]

    def get_voice_language(self, index):
        return self.VOICES[index][1]


class FakeContext:
    """A fake prism.Context holding backends in priority order."""

    def __init__(self, *backends, failing=()):
        self.backends = list(backends)
        self.failing = set(failing)

    @property
    def backends_count(self):
        return len(self.backends)

    def id_of(self, index):
        return index

    def create(self, backend_id):
        if backend_id in self.failing:
            raise ValueError("not available")
        return self.backends[backend_id]

    def create_best(self):
        for index, backend in enumerate(self.backends):
            if index not in self.failing:
                return backend
        raise ValueError("none")


def make(*backends, screen_reader=False, failing=()):
    backends = backends or (FakeBackend(),)
    context = FakeContext(*backends, failing=failing)
    clock = FakeClock()
    speaker = PrismSpeaker(screen_reader=screen_reader, context=context, clock=clock)
    return speaker, speaker._backend, clock


# ---------- picking a backend ----------


def test_it_picks_the_first_speech_engine():
    speaker, _backend, _ = make()
    assert speaker.backend_name == "AVSpeech"


def test_speech_engine_mode_skips_screen_readers():
    reader = FakeBackend("VoiceOver", screen_reader=True)
    engine = FakeBackend("AVSpeech")
    _speaker, backend, _ = make(reader, engine)
    assert backend is engine


def test_it_skips_engines_that_wont_start():
    first, second = FakeBackend("OneCore"), FakeBackend("SAPI")
    speaker, _backend, _ = make(first, second, failing={0})
    assert speaker.backend_name == "SAPI"


def test_screen_reader_mode_takes_prisms_best():
    reader = FakeBackend("NVDA", screen_reader=True)
    speaker, _backend, _ = make(reader, FakeBackend("SAPI"), screen_reader=True)
    assert speaker.backend_name == "NVDA"


def test_with_nothing_available_it_prints_instead(capsys):
    speaker, _backend, _ = make(FakeBackend(), failing={0})
    assert speaker.backend_name == ""
    speaker.speak("Still here")
    assert "[speech] Still here" in capsys.readouterr().out
    assert speaker.history == ["Still here"]


# ---------- speaking and finishing ----------


def test_speak_hands_prism_the_text_without_interrupting():
    speaker, backend, _ = make()
    speaker.speak("Hello", interrupt=False)
    assert ("speak", "Hello", False) in backend.calls
    assert speaker.is_speaking


def test_it_waits_to_see_speaking_go_true_then_false():
    speaker, backend, _ = make()
    speaker.speak("Hello")
    speaker.update()
    assert speaker.is_speaking  # Prism hasn't said it started yet
    backend.speaking = True
    speaker.update()
    assert speaker.is_speaking
    backend.speaking = False
    speaker.update()
    assert not speaker.is_speaking


def test_queued_speech_waits_for_the_first_to_finish():
    speaker, backend, _ = make()
    speaker.speak("One", interrupt=False)
    speaker.speak("Two", interrupt=False)
    assert [c[1] for c in backend.calls if c[0] == "speak"] == ["One"]
    backend.speaking = True
    speaker.update()
    backend.speaking = False
    speaker.update()
    assert [c[1] for c in backend.calls if c[0] == "speak"] == ["One", "Two"]


def test_the_word_count_guess_finishes_stuck_speech():
    speaker, backend, clock = make()
    speaker.speak("Hello there")
    backend.speaking = True
    speaker.update()
    clock.now += 60
    speaker.update()
    assert not speaker.is_speaking


def test_without_is_speaking_the_guess_decides():
    speaker, _backend, clock = make(FakeBackend(is_speaking=False))
    speaker.speak("Hello there")
    speaker.update()
    assert speaker.is_speaking
    clock.now += 60
    speaker.update()
    assert not speaker.is_speaking


def test_interrupting_stops_prism():
    speaker, backend, _ = make()
    speaker.speak("One")
    speaker.speak("Two")
    assert ("stop",) in backend.calls


def test_a_stop_that_complains_is_ignored(capsys):
    speaker, backend, _ = make()

    def grumpy():
        raise RuntimeError("not speaking")

    backend.stop = grumpy
    speaker.silence()
    assert "Prism speech error" not in capsys.readouterr().out


def test_a_broken_speak_never_crashes_the_game(capsys):
    speaker, backend, _ = make()
    backend.fail = True
    speaker.speak("Hello")
    assert "Prism speech error" in capsys.readouterr().out
    assert speaker.history == ["Hello"]


# ---------- settings ----------


def test_speech_engines_support_every_setting():
    speaker, _, _ = make()
    assert speaker.supports_voice_settings and speaker.supports_pitch


def test_screen_readers_support_no_settings():
    speaker, _, _ = make(FakeBackend("NVDA", screen_reader=True), screen_reader=True)
    assert not speaker.supports_voice_settings
    assert not speaker.supports_pitch
    assert speaker.voices() == []


def test_an_engine_with_fixed_pitch_hides_only_pitch():
    speaker, _, _ = make(FakeBackend(pitch=False))
    assert speaker.supports_voice_settings and not speaker.supports_pitch


def test_rate_percent_maps_onto_prisms_rate():
    speaker, backend, _ = make()
    speaker.set_rate(75)
    assert backend.rate == pytest.approx(0.75)
    speaker.set_rate(50)
    assert backend.rate == pytest.approx(0.5)


def test_volume_percent_maps_straight_onto_prisms_volume():
    speaker, backend, _ = make()
    speaker.set_volume(100)
    assert backend.volume == pytest.approx(1.0)
    speaker.set_volume(10)
    assert backend.volume == pytest.approx(0.1)


def test_pitch_maps_semitones_onto_prisms_pitch():
    speaker, backend, _ = make()
    speaker.set_pitch(2)
    assert backend.pitch == pytest.approx(0.5 + 2 * PrismSpeaker.PITCH_UP_STEP)
    speaker.set_pitch(-4)
    assert backend.pitch == pytest.approx(0.0)
    speaker.set_pitch(0)
    assert backend.pitch == pytest.approx(0.5)


def test_pitch_stays_inside_prisms_range():
    speaker, _, _ = make()
    for semitones in range(-4, 9):
        assert 0.0 <= speaker._prism_pitch(semitones) <= 1.0


def test_voices_are_named_with_their_languages():
    speaker, _, _ = make()
    voices = speaker.voices()
    assert [(v.id, v.language) for v in voices] == [
        ("Samantha", "en-US"),
        ("Daniel", "en-GB"),
        ("Thomas", "fr-FR"),
    ]
    assert speaker.system_language == "en-US"


def test_picking_a_voice_by_name_sets_its_number():
    speaker, backend, _ = make()
    speaker.set_voice("Thomas")
    assert backend.voice == 2


def test_the_computers_own_voice_goes_back_to_the_default():
    backend = FakeBackend()
    backend.voice = 1
    speaker, _, _ = make(backend)
    speaker.set_voice("Thomas")
    speaker.set_voice(SYSTEM_VOICE)
    assert backend.voice == 1


def test_screen_readers_are_never_sent_settings():
    reader = FakeBackend("NVDA", screen_reader=True)
    speaker, backend, _ = make(reader, screen_reader=True)
    speaker.set_rate(90)
    assert backend.rate == 0.5


def test_shutdown_stops_and_lets_go():
    speaker, backend, _ = make()
    speaker.shutdown()
    assert ("stop",) in backend.calls
    assert speaker.backend_name == ""


# ---------- default_speaker ----------


def test_the_speech_variable_picks_prism(monkeypatch):
    made = []

    class Spy:
        def __init__(self, screen_reader=False):
            made.append(screen_reader)
            self.backend_name = "AVSpeech"

    monkeypatch.setenv(SPEECH_VARIABLE, " Prism ")
    monkeypatch.setattr("soundstage_games.prism_speaker.PrismSpeaker", Spy)
    assert isinstance(speech_module.default_speaker(), Spy)
    assert made == [False]


def test_a_prism_that_cant_start_falls_back(monkeypatch):
    class Dud:
        def __init__(self, screen_reader=False):
            self.backend_name = ""

    fallback = RecordingSpeaker()
    monkeypatch.setenv(SPEECH_VARIABLE, "prism")
    monkeypatch.setattr("soundstage_games.prism_speaker.PrismSpeaker", Dud)
    monkeypatch.setattr(
        "soundstage_games.pyttsx3_speaker.Pyttsx3Speaker", lambda: fallback
    )
    monkeypatch.setattr(
        "soundstage_games.speech_dispatcher.SpeechDispatcherSpeaker", lambda: fallback
    )
    assert speech_module.default_speaker() is fallback


# ---------- the settings dialog ----------


class ScreenReaderSpeaker(RecordingSpeaker):
    """A RecordingSpeaker pretending to be a screen reader."""

    @property
    def supports_voice_settings(self):
        return False


def test_a_screen_reader_hides_the_speech_settings(tmp_path):
    game = App(
        "Cave Run",
        headless=True,
        settings_folder=tmp_path,
        speaker=ScreenReaderSpeaker(),
    )
    game.start()
    game.push(Menu("Main"))
    try:
        game.press("comma", **PRIMARY)
        names = [c.name for group in game.top.children for c in group.children]
        for hidden in (SPEECH_RATE, SPEECH_VOLUME, VOICE, PITCH):
            assert hidden not in names
    finally:
        game.shutdown()
