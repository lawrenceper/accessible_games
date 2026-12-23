"""Tests for the Use screen reader setting and ScreenReaderSwitch, with
RecordingSpeakers standing in for the engine and the screen reader, all
headless."""

import sys

import pytest
from test_prism_speaker import FakeBackend, FakeContext

from soundstage_games import App, Menu, prism_speaker
from soundstage_games import app as app_module
from soundstage_games.prism_speaker import PrismSpeaker
from soundstage_games.settings_dialog import (
    SCREEN_READER_SAMPLE,
    TEST_SCREEN_READER,
    TEST_VOICE,
    VOICE_SAMPLE,
)
from soundstage_games.soundstage_settings import (
    PITCH,
    SPEECH_RATE,
    SPEECH_VOLUME,
    USE_SCREEN_READER,
    VOICE,
)
from soundstage_games.speech import (
    NO_SCREEN_READER,
    RecordingSpeaker,
    ScreenReaderSwitch,
)

PRIMARY = {"command": True} if sys.platform == "darwin" else {"control": True}


def make_switch(reader_available=True):
    engine = RecordingSpeaker(supports_pitch=True)
    reader = RecordingSpeaker(supports_pitch=False)
    calls = []

    def find():
        calls.append(1)
        return reader if reader_available else None

    switch = ScreenReaderSwitch(engine, find)
    return switch, engine, reader, calls


# ---------- the switch on its own ----------


def test_it_starts_on_the_engine():
    switch, engine, _, calls = make_switch()
    assert switch.live is engine
    assert not switch.using_screen_reader
    assert calls == []


def test_switching_on_reaches_the_screen_reader():
    switch, _, reader, calls = make_switch()
    switch.set_screen_reader(True)
    assert switch.live is reader
    assert switch.using_screen_reader
    assert calls == [1]


def test_switching_off_goes_back_to_the_engine():
    switch, engine, _, _ = make_switch()
    switch.set_screen_reader(True)
    switch.set_screen_reader(False)
    assert switch.live is engine


def test_the_screen_reader_is_only_found_once():
    switch, _, _, calls = make_switch()
    switch.set_screen_reader(True)
    switch.set_screen_reader(False)
    switch.set_screen_reader(True)
    assert calls == [1]


def test_with_no_screen_reader_the_engine_keeps_talking():
    switch, engine, _, _ = make_switch(reader_available=False)
    switch.set_screen_reader(True)
    assert switch.live is engine
    assert not switch.using_screen_reader


def test_it_looks_again_after_finding_none():
    switch, _, _, calls = make_switch(reader_available=False)
    switch.set_screen_reader(True)
    switch.set_screen_reader(False)
    switch.set_screen_reader(True)
    assert calls == [1, 1]


def test_switching_to_the_same_track_does_nothing():
    switch, engine, _, _ = make_switch()
    before = engine.silence_count
    switch.set_screen_reader(False)
    assert engine.silence_count == before


def test_switching_cuts_off_the_current_speech():
    switch, engine, _, _ = make_switch()
    engine.hold_speech = True
    switch.speak("A long sentence")
    assert switch.is_speaking
    switch.set_screen_reader(True)
    assert not engine.speaking
    assert not switch.is_speaking


def test_lines_go_to_the_live_speaker():
    switch, engine, reader, _ = make_switch()
    switch.set_screen_reader(True)
    reader.hold_speech = True
    switch.speak("Hello")
    assert reader.speaking
    assert not engine.speaking
    assert switch.history == ["Hello"]


def test_the_switch_keeps_the_waiting_line():
    switch, _, reader, _ = make_switch()
    switch.set_screen_reader(True)
    reader.hold_speech = True
    switch.speak("One", interrupt=False)
    switch.speak("Two", interrupt=False)
    assert [m.text for m in switch.waiting] == ["Two"]
    reader.speaking = False
    switch.update()
    assert switch.history == ["One", "Two"]


def test_control_stops_the_screen_reader():
    switch, _, reader, _ = make_switch()
    switch.set_screen_reader(True)
    before = reader.silence_count
    switch.skip()
    assert reader.silence_count == before + 1


def test_settings_go_to_the_engine_even_with_the_screen_reader_on():
    switch, engine, reader, _ = make_switch()
    switch.set_screen_reader(True)
    switch.set_rate(80)
    switch.set_volume(40)
    switch.set_pitch(3)
    switch.set_voice("Daniel")
    assert (engine.rate, engine.volume, engine.pitch, engine.voice) == (
        80,
        40,
        3,
        "Daniel",
    )
    assert reader.rate == 50
    assert engine.voice_history[-1] == "Daniel"


def test_it_reports_the_engines_abilities_and_voices():
    switch, engine, _, _ = make_switch()
    switch.set_screen_reader(True)
    assert switch.supports_pitch
    assert switch.supports_voice_settings
    assert switch.voices() == engine.voices()
    assert switch.system_language == engine.system_language


def test_shutdown_shuts_down_both(monkeypatch):
    switch, engine, reader, _ = make_switch()
    switch.set_screen_reader(True)
    closed = []
    monkeypatch.setattr(engine, "shutdown", lambda: closed.append("engine"))
    monkeypatch.setattr(reader, "shutdown", lambda: closed.append("reader"))
    switch.shutdown()
    assert closed == ["engine", "reader"]


def test_plain_speakers_ignore_the_screen_reader_setting():
    speaker = RecordingSpeaker()
    speaker.set_screen_reader(True)
    speaker.speak("Still me")
    assert speaker.history == ["Still me"]


# ---------- reaching the screen reader through Prism ----------


def test_running_screen_reader_returns_a_screen_reader(monkeypatch):
    context = FakeContext(FakeBackend("NVDA", screen_reader=True))
    monkeypatch.setattr(
        prism_speaker,
        "PrismSpeaker",
        lambda screen_reader: PrismSpeaker(screen_reader, context=context),
    )
    found = prism_speaker.running_screen_reader()
    assert found is not None and found.backend_name == "NVDA"
    assert found.is_screen_reader


def test_running_screen_reader_turns_down_a_speech_engine(monkeypatch, capsys):
    # With no screen reader running, Prism's best is a speech engine.
    context = FakeContext(FakeBackend("SAPI"))
    monkeypatch.setattr(
        prism_speaker,
        "PrismSpeaker",
        lambda screen_reader: PrismSpeaker(screen_reader, context=context),
    )
    assert prism_speaker.running_screen_reader() is None
    assert "No screen reader is running" in capsys.readouterr().out


def test_a_speech_engine_is_not_a_screen_reader():
    speaker = PrismSpeaker(context=FakeContext(FakeBackend("AVSpeech")))
    assert not speaker.is_screen_reader


# ---------- the setting in the App ----------


@pytest.fixture
def switch_app(tmp_path):
    engine = RecordingSpeaker()
    reader = RecordingSpeaker()
    switch = ScreenReaderSwitch(engine, lambda: reader)
    game = App("Cave Run", headless=True, settings_folder=tmp_path, speaker=switch)
    game.start()
    game.push(Menu("Main"))
    yield game, switch, reader
    game.shutdown()


def test_the_setting_starts_off(switch_app):
    game, switch, _ = switch_app
    assert game.soundstage_settings[USE_SCREEN_READER] is False
    assert not switch.using_screen_reader


def test_turning_the_setting_on_switches_live_speech(switch_app):
    game, switch, reader = switch_app
    game.soundstage_settings.get(USE_SCREEN_READER).set_value(True)
    assert switch.live is reader
    game.soundstage_settings.get(USE_SCREEN_READER).set_value(False)
    assert switch.live is switch.engine


def test_the_checkbox_is_first_in_the_speech_group(switch_app):
    game, _, _ = switch_app
    game.press("comma", **PRIMARY)
    speech = game.top.children[0]
    assert speech.children[0].name == USE_SCREEN_READER


def test_the_voice_settings_stay_with_the_screen_reader_on(switch_app):
    game, _, _ = switch_app
    game.soundstage_settings.get(USE_SCREEN_READER).set_value(True)
    game.press("comma", **PRIMARY)
    names = [c.name for group in game.top.children for c in group.children]
    for name in (SPEECH_RATE, SPEECH_VOLUME, VOICE, PITCH):
        assert name in names


def test_a_saved_setting_switches_at_startup(tmp_path):
    first = App("Cave Run", headless=True, settings_folder=tmp_path)
    first.start()
    first.soundstage_settings.get(USE_SCREEN_READER).set_value(True)
    first.soundstage_settings.save()
    first.shutdown()
    reader = RecordingSpeaker()
    switch = ScreenReaderSwitch(RecordingSpeaker(), lambda: reader)
    second = App("Cave Run", headless=True, settings_folder=tmp_path, speaker=switch)
    second.start()
    try:
        assert switch.live is reader
    finally:
        second.shutdown()


def test_the_default_speaker_is_wrapped_in_a_switch(tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "default_speaker", RecordingSpeaker)
    game = App("Cave Run", headless=True, settings_folder=tmp_path)
    game._speaker = None
    try:
        assert isinstance(game.speaker, ScreenReaderSwitch)
    finally:
        game.shutdown()


# ---------- the two test buttons, on the switch ----------


def test_testing_the_screen_reader_works_while_the_setting_is_off():
    switch, engine, reader, _ = make_switch()
    reader.hold_speech = True
    switch.test_screen_reader("Sample")
    assert reader.speaking
    assert not engine.speaking
    assert not switch.using_screen_reader


def test_testing_finds_the_screen_reader():
    switch, _, reader, calls = make_switch()
    switch.test_screen_reader("Sample")
    assert calls == [1]
    assert switch.screen_reader is reader


def test_testing_with_no_screen_reader_says_so():
    switch, engine, _, _ = make_switch(reader_available=False)
    engine.hold_speech = True
    switch.test_screen_reader("Sample")
    assert switch.last == NO_SCREEN_READER
    assert engine.speaking


def test_after_the_test_speech_goes_back_to_the_engine():
    switch, engine, reader, _ = make_switch()
    reader.hold_speech = True
    switch.test_screen_reader("Sample")
    reader.speaking = False
    switch.update()
    assert switch.live is engine


def test_game_speech_waits_for_the_test_sentence():
    switch, engine, reader, _ = make_switch()
    reader.hold_speech = True
    engine.hold_speech = True
    switch.test_screen_reader("Sample")
    switch.speak("Next", interrupt=False)
    assert not engine.speaking
    reader.speaking = False
    switch.update()
    assert engine.speaking
    assert switch.history[-1] == "Next"


def test_interrupting_stops_the_test_sentence_and_goes_back():
    switch, engine, reader, _ = make_switch()
    reader.hold_speech = True
    switch.test_screen_reader("Sample")
    switch.speak("Focus moved")
    assert not reader.speaking
    assert switch.live is engine


def test_the_test_cuts_off_what_the_engine_was_saying():
    switch, engine, _, _ = make_switch()
    engine.hold_speech = True
    switch.speak("Long sentence")
    switch.test_screen_reader("Sample")
    assert not engine.speaking


def test_testing_the_own_voice_uses_the_engine_with_the_reader_on():
    switch, engine, reader, _ = make_switch()
    switch.set_screen_reader(True)
    engine.hold_speech = True
    switch.test_own_voice("Sample")
    assert engine.speaking
    assert not reader.speaking
    engine.speaking = False
    switch.update()
    assert switch.live is reader


def test_test_sentences_are_in_the_history():
    switch, _, _, _ = make_switch()
    switch.test_own_voice("Own")
    switch.test_screen_reader("Reader")
    assert switch.history == ["Own", "Reader"]


def test_plain_speakers_say_no_screen_reader_is_running():
    speaker = RecordingSpeaker()
    speaker.test_screen_reader("Sample")
    assert speaker.last == NO_SCREEN_READER


def test_plain_speakers_test_their_own_voice():
    speaker = RecordingSpeaker()
    speaker.test_own_voice("Sample")
    assert speaker.last == "Sample"


# ---------- the two test buttons, in the dialog ----------


def tab_to(game, name):
    for _ in range(len(game.top.controls)):
        if game.top.focused.name == name:
            return game.top.focused
        game.press("tab")
    raise AssertionError(f"no control called {name}")


def test_test_screen_reader_comes_right_after_the_checkbox(switch_app):
    game, _, _ = switch_app
    game.press("comma", **PRIMARY)
    names = [c.name for c in game.top.children[0].children]
    assert names[:2] == [USE_SCREEN_READER, TEST_SCREEN_READER]
    assert names[-1] == TEST_VOICE == "Test system voice"


def test_pressing_test_screen_reader_speaks_through_it(switch_app):
    game, switch, reader = switch_app
    game.press("comma", **PRIMARY)
    dialog = game.top
    tab_to(game, TEST_SCREEN_READER)
    reader.hold_speech = True
    game.press("space")
    assert reader.speaking
    assert game.speaker.last == SCREEN_READER_SAMPLE
    assert not switch.using_screen_reader
    assert game.top is dialog


def test_pressing_test_system_voice_uses_the_engine(switch_app):
    game, switch, reader = switch_app
    game.soundstage_settings.get(USE_SCREEN_READER).set_value(True)
    game.press("comma", **PRIMARY)
    tab_to(game, TEST_VOICE)
    switch.engine.hold_speech = True
    game.press("enter")
    assert switch.engine.speaking
    assert not reader.speaking
    assert game.speaker.last == VOICE_SAMPLE


def test_test_screen_reader_without_one_says_so(tmp_path):
    game = App("Cave Run", headless=True, settings_folder=tmp_path)
    game.start()
    game.push(Menu("Main"))
    try:
        game.press("comma", **PRIMARY)
        tab_to(game, TEST_SCREEN_READER)
        game.press("space")
        assert game.speaker.last == NO_SCREEN_READER
    finally:
        game.shutdown()


# ---------- own_voice: the game's own voice in screen reader mode ----------


def screen_reader_on():
    switch, engine, reader, _ = make_switch()
    switch.set_screen_reader(True)
    engine.hold_speech = True
    reader.hold_speech = True
    return switch, engine, reader


def test_own_voice_uses_the_engine_with_the_reader_on():
    switch, engine, reader = screen_reader_on()
    switch.speak("Read along", own_voice=True)
    assert engine.speaking
    assert not reader.speaking


def test_own_voice_goes_back_to_the_reader_when_done():
    switch, engine, _ = screen_reader_on()
    switch.speak("Read along", own_voice=True)
    engine.speaking = False
    switch.update()
    assert not switch._borrowed


def test_own_voice_lines_in_a_row_all_use_the_engine():
    switch, engine, reader = screen_reader_on()
    switch.speak("One", own_voice=True)
    switch.speak("Two", interrupt=False, own_voice=True)
    engine.speaking = False
    switch.update()
    assert switch.history[-1] == "Two"
    assert engine.speaking
    assert not reader.speaking


def test_plain_speech_after_own_voice_uses_the_reader():
    switch, engine, reader = screen_reader_on()
    switch.speak("One", own_voice=True)
    switch.speak("Plain", interrupt=False)
    engine.speaking = False
    switch.update()
    assert reader.speaking


def test_interrupting_own_voice_stops_the_engine():
    switch, engine, reader = screen_reader_on()
    switch.speak("Read along", own_voice=True)
    switch.speak("Focus moved")
    assert not engine.speaking
    assert reader.speaking
    assert switch.live is reader


def test_control_stops_own_voice():
    switch, engine, reader = screen_reader_on()
    switch.speak("Read along", own_voice=True)
    switch.skip()
    assert not engine.speaking
    assert switch.live is reader


def test_own_voice_with_the_reader_off_just_uses_the_engine():
    switch, engine, _, _ = make_switch()
    engine.hold_speech = True
    switch.speak("Hi", own_voice=True)
    assert engine.speaking
    assert switch._borrowed is None


def test_plain_speakers_accept_own_voice():
    speaker = RecordingSpeaker()
    speaker.speak("Hi", own_voice=True)
    assert speaker.history == ["Hi"]


def test_help_reading_uses_the_engine_in_screen_reader_mode(switch_app):
    from soundstage_games import Block, HelpReader

    game, switch, reader = switch_app
    game.soundstage_settings.get(USE_SCREEN_READER).set_value(True)
    window = HelpReader("Help", [Block("One. Two. Three.")])
    game.push(window)
    switch.engine.hold_speech = True
    reader.hold_speech = True
    game.press("space")
    assert switch.engine.speaking
    assert not reader.speaking
    switch.engine.speaking = False
    switch.update()
    assert window.reader.position == 1
    assert switch.engine.speaking


def test_help_arrows_still_use_the_screen_reader(switch_app):
    from soundstage_games import Block, HelpReader

    game, switch, reader = switch_app
    game.soundstage_settings.get(USE_SCREEN_READER).set_value(True)
    game.push(HelpReader("Help", [Block("One. Two.")]))
    reader.hold_speech = True
    game.press("down")
    assert reader.speaking
    assert switch.history[-1] == "Two."
