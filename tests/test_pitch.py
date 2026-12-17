"""Tests for speech pitch: the Speaker's pitch, both real Speakers'
handling of it, the Pitch setting and its place in the settings dialog,
all headless."""

import sys

import pytest
from test_speech import FakeClock
from test_speech_settings import VOICES, VoiceEngine, make_dispatcher

from soundstage_games import App, Menu, Slider
from soundstage_games import pyttsx3_speaker as pyttsx3_module
from soundstage_games.pyttsx3_speaker import Pyttsx3Speaker
from soundstage_games.settings import SliderSetting
from soundstage_games.settings_dialog import TEST_VOICE, VOICE_LANGUAGE
from soundstage_games.soundstage_settings import (
    PITCH,
    SPEECH_RATE,
    SPEECH_VOLUME,
    VOICE,
    pitch_label,
    soundstage_settings,
)
from soundstage_games.speech import (
    DEFAULT_PITCH,
    HIGHEST_PITCH,
    LOWEST_PITCH,
    RecordingSpeaker,
    Speaker,
)

PRIMARY = {"command": True} if sys.platform == "darwin" else {"control": True}


# ---------- the Speaker ----------


def test_pitch_starts_at_the_voices_own():
    assert Speaker().pitch == DEFAULT_PITCH == 0


def test_the_base_speaker_cant_change_pitch():
    assert Speaker().supports_pitch is False


def test_set_pitch_remembers_the_semitones():
    speaker = RecordingSpeaker()
    speaker.set_pitch(3)
    assert speaker.pitch == 3


def test_set_pitch_stays_in_range():
    speaker = RecordingSpeaker()
    speaker.set_pitch(50)
    assert speaker.pitch == HIGHEST_PITCH
    speaker.set_pitch(-50)
    assert speaker.pitch == LOWEST_PITCH


def test_the_range_is_four_down_and_eight_up():
    assert (LOWEST_PITCH, HIGHEST_PITCH) == (-4, 8)


def test_the_recording_speaker_can_pretend_either_way():
    assert RecordingSpeaker().supports_pitch is True
    assert RecordingSpeaker(supports_pitch=False).supports_pitch is False


# ---------- pitch in words ----------


def test_zero_is_normal():
    assert pitch_label(0) == "Normal"


def test_one_semitone_is_singular():
    assert pitch_label(1) == "one semitone higher"
    assert pitch_label(-1) == "one semitone lower"


def test_more_semitones_are_plural():
    assert pitch_label(8) == "eight semitones higher"
    assert pitch_label(-4) == "four semitones lower"


# ---------- Pyttsx3Speaker on macOS ----------


class FakeSynth:
    """Stands in for Apple's NSSpeechSynthesizer's pitch base."""

    def __init__(self, calls, base=44.0):
        self.calls = calls
        self.base = base
        self.value = base

    def objectForProperty_error_(self, key, error):
        assert key == "pitchBase"
        return (self.value, None)

    def setObject_forProperty_error_(self, value, key, error):
        assert key == "pitchBase"
        self.calls.append(("pitch", value))
        self.value = value


class FakeProxy:
    """pyttsx3's command queue, running each command at once."""

    def __init__(self, synth):
        self._driver = type("Driver", (), {"_tts": synth})()

    def _push(self, method, args, name=None):
        method(*args)


class MacEngine(VoiceEngine):
    """A fake pyttsx3 engine using the Mac driver, where switching
    voices puts the pitch back to the voice's own, like Apple's does."""

    def __init__(self):
        super().__init__()
        self.synth = FakeSynth(self.calls)
        self.proxy = FakeProxy(self.synth)

    def setProperty(self, name, value):
        super().setProperty(name, value)
        if name == "voice":
            self.synth.value = self.synth.base


@pytest.fixture
def mac(monkeypatch):
    monkeypatch.setattr(pyttsx3_module, "_pitch_base_key", lambda: "pitchBase")
    engine = MacEngine()
    return Pyttsx3Speaker(engine=engine, clock=FakeClock()), engine


def pitches(engine):
    return [call[1] for call in engine.calls if call[0] == "pitch"]


def test_pyttsx3_supports_pitch_with_the_mac_synthesizer(mac):
    speaker, _ = mac
    assert speaker.supports_pitch is True


def test_pyttsx3_has_no_pitch_without_the_mac_synthesizer():
    speaker = Pyttsx3Speaker(engine=VoiceEngine(), clock=FakeClock())
    assert speaker.supports_pitch is False


def test_pyttsx3_ignores_pitch_without_the_mac_synthesizer():
    engine = VoiceEngine()
    speaker = Pyttsx3Speaker(engine=engine, clock=FakeClock())
    speaker.set_pitch(3)
    speaker.speak("Hi")
    assert engine.calls[-1] == ("say", "Hi")


def test_pyttsx3_sends_no_pitch_at_normal(mac):
    speaker, engine = mac
    speaker.speak("Hi")
    assert pitches(engine) == []


def test_pyttsx3_waits_for_the_next_sentence_to_change_pitch(mac):
    speaker, engine = mac
    speaker.set_pitch(2)
    assert pitches(engine) == []
    speaker.speak("Hi")
    assert pitches(engine) == [pytest.approx(44 + 2 * Pyttsx3Speaker.MAC_UNITS_UP)]


def test_pyttsx3_goes_down_in_smaller_steps(mac):
    speaker, engine = mac
    speaker.set_pitch(-4)
    speaker.speak("Hi")
    assert pitches(engine) == [pytest.approx(44 - 4 * Pyttsx3Speaker.MAC_UNITS_DOWN)]
    assert Pyttsx3Speaker.MAC_UNITS_DOWN < Pyttsx3Speaker.MAC_UNITS_UP


def test_pyttsx3_steps_from_the_voices_own_pitch_not_the_last_one(mac):
    speaker, engine = mac
    speaker.set_pitch(2)
    speaker.speak("One")
    speaker.set_pitch(1)
    speaker.speak("Two")
    assert pitches(engine)[-1] == pytest.approx(44 + Pyttsx3Speaker.MAC_UNITS_UP)


def test_pyttsx3_back_to_normal_puts_the_voices_own_pitch_back(mac):
    speaker, engine = mac
    speaker.set_pitch(3)
    speaker.speak("One")
    speaker.set_pitch(0)
    speaker.speak("Two")
    assert pitches(engine)[-1] == pytest.approx(44)


def test_pyttsx3_sets_pitch_again_after_a_voice_change(mac):
    speaker, engine = mac
    speaker.set_pitch(2)
    speaker.speak("One")
    speaker.set_voice("daniel")
    speaker.speak("Two")
    voice = engine.calls.index(("set", "voice", "daniel"))
    later = [c for c in engine.calls[voice:] if c[0] == "pitch"]
    assert later == [("pitch", pytest.approx(44 + 2 * Pyttsx3Speaker.MAC_UNITS_UP))]
    assert engine.synth.value == pytest.approx(44 + 2 * Pyttsx3Speaker.MAC_UNITS_UP)


def test_pyttsx3_reads_the_new_voices_own_pitch(mac):
    speaker, engine = mac
    speaker.set_pitch(1)
    speaker.speak("One")
    engine.synth.base = 50.0
    speaker.set_voice("daniel")
    speaker.speak("Two")
    assert pitches(engine)[-1] == pytest.approx(50 + Pyttsx3Speaker.MAC_UNITS_UP)


def test_pyttsx3_pitch_lands_before_the_sentence(mac):
    speaker, engine = mac
    speaker.set_pitch(2)
    speaker.speak("Hi")
    names = [call[0] for call in engine.calls]
    assert names.index("pitch") < names.index("say")


def test_pyttsx3_only_sends_pitch_when_it_changes(mac):
    speaker, engine = mac
    speaker.set_pitch(2)
    speaker.speak("One")
    speaker.set_rate(60)
    speaker.speak("Two")
    assert len(pitches(engine)) == 1


def test_a_broken_synthesizer_never_stops_speech(mac):
    speaker, engine = mac

    def broken(*args):
        raise RuntimeError("gone")

    engine.synth.setObject_forProperty_error_ = broken
    speaker.set_pitch(2)
    speaker.speak("Still talking")
    assert engine.calls[-1] == ("say", "Still talking")


# ---------- SpeechDispatcherSpeaker ----------


def test_dispatcher_supports_pitch():
    speaker, _ = make_dispatcher()
    assert speaker.supports_pitch is True


def test_dispatcher_sends_no_pitch_at_normal():
    _, servers = make_dispatcher()
    assert not [c for c in servers[0].commands if "PITCH" in c]


def test_dispatcher_maps_semitones_onto_ssip():
    speaker, servers = make_dispatcher()
    speaker.set_pitch(2)
    assert "SET self PITCH 22" in servers[0].commands
    speaker.set_pitch(-4)
    assert "SET self PITCH -44" in servers[0].commands


def test_dispatcher_highest_pitch_stays_inside_ssips_range():
    speaker, servers = make_dispatcher()
    speaker.set_pitch(HIGHEST_PITCH)
    sent = [c for c in servers[0].commands if "PITCH" in c][-1]
    assert -100 <= int(sent.split()[-1]) <= 100


def test_dispatcher_reconnects_to_put_pitch_back_to_normal():
    speaker, servers = make_dispatcher()
    speaker.set_pitch(3)
    speaker.set_rate(75)
    speaker.set_pitch(0)
    assert len(servers) == 2
    new = servers[1].commands
    assert "SET self RATE 50" in new
    assert not [c for c in new if "PITCH" in c]


# ---------- the Pitch setting ----------


def test_the_pitch_setting_is_a_slider_from_four_down_to_eight_up():
    setting = soundstage_settings().get(PITCH)
    assert isinstance(setting, SliderSetting)
    assert (setting.minimum, setting.maximum, setting.step) == (-4, 8, 1)
    assert setting.value == 0


def test_the_pitch_setting_is_saved_and_loaded(tmp_path):
    path = tmp_path / "settings.json"
    settings = soundstage_settings(path)
    settings.get(PITCH).set_value(-2)
    settings.save()
    loaded = soundstage_settings(path)
    loaded.load()
    assert loaded[PITCH] == -2


def test_a_slider_with_describe_speaks_its_words():
    slider = Slider("Pitch", -4, 8, 1, value=0, describe=pitch_label)
    assert slider.descriptive_value == "Normal"
    slider.set_value(-1)
    assert slider.descriptive_value == "one semitone lower"


# ---------- the settings dialog ----------


def make_app(tmp_path, supports_pitch=True):
    speaker = RecordingSpeaker(
        voices=VOICES, system_language="en-US", supports_pitch=supports_pitch
    )
    game = App("Cave Run", headless=True, settings_folder=tmp_path, speaker=speaker)
    game.start()
    game.push(Menu("Main"))
    return game


@pytest.fixture
def app(tmp_path):
    game = make_app(tmp_path)
    yield game
    game.shutdown()


def open_dialog(app):
    app.press("comma", **PRIMARY)
    return app.top


def tab_to(app, name):
    for _ in range(len(app.top.controls)):
        if app.top.focused.name == name:
            return app.top.focused
        app.press("tab")
    raise AssertionError(f"no control called {name}")


def test_pitch_comes_before_the_voice_so_test_voice_stays_last(app):
    speech = open_dialog(app).children[0]
    assert [c.name for c in speech.children] == [
        "Use screen reader",
        "Test screen reader",
        SPEECH_RATE,
        SPEECH_VOLUME,
        PITCH,
        VOICE_LANGUAGE,
        VOICE,
        TEST_VOICE,
    ]


def test_pitch_is_hidden_when_speech_cant_change_it(tmp_path):
    game = make_app(tmp_path, supports_pitch=False)
    try:
        speech = open_dialog(game).children[0]
        assert PITCH not in [c.name for c in speech.children]
    finally:
        game.shutdown()


def test_moving_pitch_says_it_in_words_and_changes_the_speaker(app):
    open_dialog(app)
    tab_to(app, PITCH)
    app.press("right")
    assert app.speaker.history[-1] == "One semitone higher"
    assert app.speaker.pitch == 1
    app.press("left")
    app.press("left")
    assert app.speaker.history[-1] == "One semitone lower"
    assert app.speaker.pitch == -1


def test_pitch_stops_four_semitones_down(app):
    open_dialog(app)
    tab_to(app, PITCH)
    for _ in range(6):
        app.press("left")
    assert app.soundstage_settings[PITCH] == -4
    assert "Four semitones lower" in app.speaker.history


def test_cancel_puts_the_pitch_back(app):
    open_dialog(app)
    tab_to(app, PITCH)
    app.press("right")
    app.press("escape")
    assert app.soundstage_settings[PITCH] == 0
    assert app.speaker.pitch == 0


def test_a_saved_pitch_is_used_at_startup(tmp_path):
    first = make_app(tmp_path)
    first.soundstage_settings.get(PITCH).set_value(5)
    first.soundstage_settings.save()
    first.shutdown()
    second = make_app(tmp_path)
    try:
        assert second.speaker.pitch == 5
    finally:
        second.shutdown()
