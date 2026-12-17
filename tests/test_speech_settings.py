"""Tests for the speech settings: rate, volume and voice, the voice
catalog, both real Speakers' handling of them, and the Speech group in
the settings dialog, all headless."""

import sys

import pytest
from test_speech import FakeClock, FakeDispatcher

from soundstage_games import App, ComboBox, Menu, Slider
from soundstage_games.pyttsx3_speaker import Pyttsx3Speaker
from soundstage_games.settings_dialog import TEST_VOICE, VOICE_LANGUAGE, VOICE_SAMPLE
from soundstage_games.soundstage_settings import (
    SPEECH_RATE,
    SPEECH_VOLUME,
    VOICE,
    VoiceSetting,
)
from soundstage_games.speech import RecordingSpeaker
from soundstage_games.speech_dispatcher import SpeechDispatcherSpeaker, _parse_voices
from soundstage_games.voices import (
    SYSTEM_VOICE,
    Voice,
    VoiceCatalog,
    language_label,
    normalize_language,
    short_name,
)

PRIMARY = {"command": True} if sys.platform == "darwin" else {"control": True}

VOICES = [
    Voice("samantha", "Samantha", "en_US"),
    Voice("alex", "Alex", "en_US"),
    Voice("daniel", "Daniel", "en_GB"),
    Voice("bubbles", "Bubbles", "en_AU"),
    Voice("karen", "Karen", "en_AU"),
    Voice("thomas", "Thomas", "fr_FR"),
    Voice("amelie", "Amélie", "fr_CA"),
    Voice("anna", "Anna", "de_DE"),
]


def catalog():
    return VoiceCatalog(VOICES, "en-US")


# ---------- language codes and labels ----------


def test_language_codes_are_written_one_way():
    assert normalize_language("en_us") == "en-US"
    assert normalize_language("en-GB") == "en-GB"
    assert normalize_language("en_US.UTF-8") == "en-US"
    assert normalize_language("fr") == "fr"
    assert normalize_language("en-gb-scotland") == "en-GB-scotland"
    assert normalize_language("") == ""


def test_languages_are_said_in_words():
    assert language_label("en-GB") == "English, UK"
    assert language_label("en_US") == "English, US"
    assert language_label("fr-CA") == "French, Canada"
    assert language_label("de") == "German"
    assert language_label("en-029") == "English, Caribbean"


def test_accents_get_their_own_language_from_the_speech_systems_name():
    assert language_label("en-gb-scotland", "English (Scotland)") == "English, Scotland"
    assert language_label("en-gb-x-rp") == "English, UK, x, rp"


def test_unknown_languages_use_the_speech_systems_name():
    assert language_label("xx-YY", "Klingon (Space)") == "Klingon, Space"
    assert language_label("xx") == "xx"
    assert language_label("") == "Unknown language"


def test_macos_language_tags_come_off_voice_names():
    assert short_name(Voice("e", "Eddy (English (UK))", "en_GB")) == "Eddy"
    assert short_name(Voice("a", "Ava (Premium)", "en_US")) == "Ava (Premium)"


# ---------- the catalog ----------


def test_the_computers_language_comes_first_then_english_then_the_rest():
    labels = [catalog().language_label(code) for code in catalog().languages]
    assert labels == [
        "English, US",
        "English, Australia",
        "English, UK",
        "French, Canada",
        "French, France",
        "German, Germany",
    ]


def test_only_the_computers_language_offers_system_default():
    voices = catalog()
    assert voices.choices("en-US") == [SYSTEM_VOICE, "alex", "samantha"]
    assert voices.choices("en-GB") == ["daniel"]


def test_voices_in_a_language_go_from_a_to_z():
    assert catalog().choices("en-AU") == ["bubbles", "karen"]


def test_picking_a_language_skips_novelty_voices():
    assert catalog().pick_for("en-AU") == "karen"


def test_picking_the_computers_language_goes_back_to_system_default():
    assert catalog().pick_for("en-US") == SYSTEM_VOICE


def test_voices_that_sound_the_same_are_numbered():
    voices = VoiceCatalog(
        [Voice("a", "Rishi (English (India))", "en_IN"), Voice("b", "Rishi", "en_IN")],
        "en-US",
    )
    assert [voices.voice_label(v) for v in voices.choices("en-IN")] == [
        "Rishi",
        "Rishi 2",
    ]


def test_a_missing_voice_belongs_to_the_computers_language():
    voices = catalog()
    assert voices.language_of("gone") == "en-US"
    assert voices.language_of("daniel") == "en-GB"
    assert not voices.has("gone")
    assert voices.has(SYSTEM_VOICE)


def test_with_no_voices_only_system_default_is_offered():
    voices = VoiceCatalog([], "en-US")
    assert voices.languages == ["en-US"]
    assert voices.choices("en-US") == [SYSTEM_VOICE]
    assert voices.voice_label(SYSTEM_VOICE) == "System default"


def test_the_voice_setting_takes_any_voice_id():
    setting = VoiceSetting("Voice")
    assert setting.value == SYSTEM_VOICE
    assert setting.load_value("com.apple.voice.Daniel")
    assert not setting.load_value(3)
    assert setting.value == SYSTEM_VOICE


# ---------- Pyttsx3Speaker ----------


class VoiceEngine:
    """A fake pyttsx3 engine with voices and properties."""

    def __init__(self):
        self.properties = {"rate": 200, "volume": 1.0, "voice": "samantha"}
        self.calls = []
        self.voice_list = [
            type("V", (), {"id": v.id, "name": v.name, "languages": [v.language]})
            for v in VOICES
        ]

    def startLoop(self, use_driver_loop):
        pass

    def say(self, text):
        self.calls.append(("say", text))

    def stop(self):
        self.calls.append(("stop",))

    def iterate(self):
        pass

    def isBusy(self):
        return False

    def getProperty(self, name):
        if name == "voices":
            return self.voice_list
        return self.properties.get(name)

    def setProperty(self, name, value):
        self.calls.append(("set", name, value))
        self.properties[name] = value

    def sets(self):
        return [call[1:] for call in self.calls if call[0] == "set"]


def make_pyttsx3():
    engine = VoiceEngine()
    return Pyttsx3Speaker(engine=engine, clock=FakeClock()), engine


def test_pyttsx3_waits_for_the_next_sentence_to_change_settings():
    speaker, engine = make_pyttsx3()
    speaker.set_rate(75)
    assert engine.sets() == []
    speaker.speak("Hello")
    assert ("rate", 400) in engine.sets()
    assert engine.calls[-1] == ("say", "Hello")


def test_pyttsx3_changes_survive_an_interrupting_stop():
    speaker, engine = make_pyttsx3()
    speaker.set_volume(50)
    speaker.speak("Fifty percent")  # interrupts, which calls stop first
    stop = engine.calls.index(("stop",))
    volume = engine.calls.index(("set", "volume", 0.5))
    assert stop < volume < engine.calls.index(("say", "Fifty percent"))


def test_pyttsx3_rate_doubles_every_25_percent():
    speaker, engine = make_pyttsx3()
    for percent, words_per_minute in ((50, 200), (100, 800), (25, 100), (0, 50)):
        speaker.set_rate(percent)
        speaker.speak("x")
        assert engine.properties["rate"] == words_per_minute


def test_pyttsx3_switches_voice_and_back_to_the_computers_own():
    speaker, engine = make_pyttsx3()
    speaker.set_voice("daniel")
    speaker.speak("Hi")
    assert engine.properties["voice"] == "daniel"
    speaker.set_voice(SYSTEM_VOICE)
    speaker.speak("Hi")
    assert engine.properties["voice"] == "samantha"


def test_pyttsx3_plays_a_missing_voice_as_the_computers_own():
    speaker, engine = make_pyttsx3()
    speaker.set_voice("daniel")
    speaker.speak("Hi")
    speaker.set_voice("uninstalled")
    speaker.speak("Hi")
    assert engine.properties["voice"] == "samantha"


def test_pyttsx3_only_sends_the_voice_when_it_changes():
    speaker, engine = make_pyttsx3()
    speaker.set_voice("daniel")
    speaker.speak("One")
    speaker.set_rate(60)
    speaker.speak("Two")
    assert [s for s in engine.sets() if s[0] == "voice"] == [("voice", "daniel")]


def test_pyttsx3_lists_voices_with_their_languages():
    speaker, _ = make_pyttsx3()
    assert Voice("daniel", "Daniel", "en_GB") in speaker.voices()
    assert speaker.system_language == "en_US"


# ---------- SpeechDispatcherSpeaker ----------


class VoiceDispatcher(FakeDispatcher):
    """A fake speech-dispatcher that answers GET and LIST too."""

    def _line(self, line):
        if self.receiving:
            super()._line(line)
            return
        if line == "GET LANGUAGE":
            self.commands.append(line)
            self._reply("251-en-US", "251 OK GET RETURNED")
        elif line == "LIST OUTPUT_MODULES":
            self.commands.append(line)
            self._reply("250-rhvoice", "250-espeak-ng", "250 OK MODULE LIST SENT")
        elif line == "LIST SYNTHESIS_VOICES":
            self.commands.append(line)
            module = [c for c in self.commands if "OUTPUT_MODULE" in c][-1].split()[-1]
            if module == "rhvoice":
                self._reply("249-Alan\ten\tnone", "249 OK VOICE LIST SENT")
            else:
                self._reply(
                    "249-English (Caribbean)\ten-029\tnone",
                    "249-English (Caribbean)+Annie\ten-029\tAnnie",
                    "249 OK VOICE LIST SENT",
                )
        else:
            super()._line(line)


def make_dispatcher():
    servers = []

    def connect(path):
        servers.append(VoiceDispatcher())
        return servers[-1]

    speaker = SpeechDispatcherSpeaker("fake.sock", connect=connect, clock=FakeClock())
    return speaker, servers


def test_dispatcher_sends_nothing_at_the_defaults():
    _, servers = make_dispatcher()
    assert not [c for c in servers[0].commands if "RATE" in c or "VOLUME" in c]


def test_dispatcher_maps_rate_and_volume_onto_ssip():
    speaker, servers = make_dispatcher()
    speaker.set_rate(75)
    speaker.set_volume(10)
    assert "SET self RATE 50" in servers[0].commands
    assert "SET self VOLUME -80" in servers[0].commands


def test_dispatcher_sets_the_module_and_voice():
    speaker, servers = make_dispatcher()
    speaker.set_voice("espeak-ng/English (Caribbean)+Annie")
    assert servers[0].commands[-2:] == [
        "SET self OUTPUT_MODULE espeak-ng",
        "SET self SYNTHESIS_VOICE English (Caribbean)+Annie",
    ]


def test_dispatcher_reconnects_to_go_back_to_a_default():
    speaker, servers = make_dispatcher()
    speaker.set_rate(75)
    speaker.set_volume(50)
    speaker.set_rate(50)
    assert len(servers) == 2
    new = servers[1].commands
    assert "SET self VOLUME 0" in new
    assert not [c for c in new if "RATE" in c]
    assert "CANCEL all" not in new


def test_dispatcher_lists_voices_on_its_own_connection():
    speaker, servers = make_dispatcher()
    voices = speaker.voices()
    assert [v.id for v in voices] == [
        "rhvoice/Alan",
        "espeak-ng/English (Caribbean)",
        "espeak-ng/English (Caribbean)+Annie",
    ]
    assert speaker.system_language == "en-US"
    assert len(servers) == 2
    assert not [c for c in servers[0].commands if "LIST" in c]
    assert speaker._sock is servers[0]


def test_dispatcher_voices_are_named_by_their_variant():
    voices = _parse_voices(
        "espeak-ng", ["249-English (Caribbean)+Annie\ten-029\tAnnie"]
    )
    assert voices[0].name == "Annie"
    assert voices[0].language_name == "English (Caribbean)"
    assert VoiceCatalog(voices).language_label("en-029") == "English, Caribbean"


def test_picking_an_espeak_language_lands_on_its_main_voice():
    voices = _parse_voices(
        "espeak-ng",
        [
            "249-English (Scotland)+Adam\ten-gb-scotland\tAdam",
            "249-English (Scotland)\ten-gb-scotland\tnone",
        ],
    )
    picked = VoiceCatalog(voices, "en-US").pick_for("en-GB-scotland")
    assert picked == "espeak-ng/English (Scotland)"


# ---------- the Speech group in the settings dialog ----------


@pytest.fixture
def app(tmp_path):
    speaker = RecordingSpeaker(voices=VOICES, system_language="en-US")
    game = App("Cave Run", headless=True, settings_folder=tmp_path, speaker=speaker)
    game.start()
    game.push(Menu("Main"))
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


def test_the_speech_group_comes_first_with_its_controls(app):
    dialog = open_dialog(app)
    speech = dialog.children[0]
    assert speech.name == "Speech"
    assert [c.name for c in speech.children] == [
        "Use screen reader",
        "Test screen reader",
        SPEECH_RATE,
        SPEECH_VOLUME,
        "Pitch",
        VOICE_LANGUAGE,
        VOICE,
        TEST_VOICE,
    ]


def test_rate_starts_at_fifty_percent_and_moves_five_a_press(app):
    open_dialog(app)
    rate = tab_to(app, SPEECH_RATE)
    assert isinstance(rate, Slider)
    assert rate.descriptive_value == "fifty percent"
    app.press("right")
    assert app.speaker.rate == 55
    assert app.speaker.last == "Fifty-five percent"


def test_speech_volume_never_goes_below_ten_percent(app):
    open_dialog(app)
    tab_to(app, SPEECH_VOLUME)
    app.press("home")
    assert app.speaker.volume == 10
    assert app.speaker.last == "Ten percent"


def test_the_voice_starts_on_system_default(app):
    open_dialog(app)
    language = tab_to(app, VOICE_LANGUAGE)
    assert language.descriptive_value == "English, US"
    voice = tab_to(app, VOICE)
    assert voice.options == ["System default", "Alex", "Samantha"]


def test_changing_the_language_switches_the_voice_live(app):
    dialog = open_dialog(app)
    tab_to(app, VOICE_LANGUAGE)
    app.press("down")
    assert app.soundstage_settings[VOICE] == "karen"
    assert app.speaker.voice_history[-1] == "karen"
    assert app.speaker.last == "English, Australia"
    voice = next(c for c in dialog.controls if c.name == VOICE)
    assert voice.options == ["Bubbles", "Karen"]
    assert voice.descriptive_value == "Karen"


def test_going_back_to_the_computers_language_picks_system_default(app):
    open_dialog(app)
    tab_to(app, VOICE_LANGUAGE)
    app.press("down")
    app.press("up")
    assert app.soundstage_settings[VOICE] == SYSTEM_VOICE


def test_picking_a_voice_changes_the_setting(app):
    open_dialog(app)
    tab_to(app, VOICE)
    app.press("down")
    assert app.soundstage_settings[VOICE] == "alex"
    assert app.speaker.voice == "alex"


def test_test_voice_reads_the_sample_and_stays_open(app):
    dialog = open_dialog(app)
    tab_to(app, TEST_VOICE)
    app.press("enter")
    assert app.speaker.last == VOICE_SAMPLE
    assert app.top is dialog


def test_cancel_puts_the_voice_back(app):
    open_dialog(app)
    tab_to(app, VOICE_LANGUAGE)
    app.press("down")
    app.press("escape")
    assert app.soundstage_settings[VOICE] == SYSTEM_VOICE
    assert app.speaker.voice == SYSTEM_VOICE


def test_saved_speech_settings_are_used_at_startup(tmp_path):
    first = App("Cave Run", headless=True, settings_folder=tmp_path)
    first.soundstage_settings.get(VOICE).set_value("daniel")
    first.soundstage_settings.get(SPEECH_RATE).set_value(80)
    first.soundstage_settings.save()
    speaker = RecordingSpeaker(voices=VOICES)
    second = App("Cave Run", headless=True, settings_folder=tmp_path, speaker=speaker)
    assert speaker.voice == "daniel"
    assert speaker.rate == 80
    second.start()
    second.push(Menu("Main"))
    open_dialog(second)
    language = tab_to(second, VOICE_LANGUAGE)
    assert language.descriptive_value == "English, UK"
    second.shutdown()


def test_a_saved_voice_thats_gone_shows_system_default(tmp_path):
    first = App("Cave Run", headless=True, settings_folder=tmp_path)
    first.soundstage_settings.get(VOICE).set_value("uninstalled")
    first.soundstage_settings.save()
    speaker = RecordingSpeaker(voices=VOICES)
    game = App("Cave Run", headless=True, settings_folder=tmp_path, speaker=speaker)
    game.start()
    game.push(Menu("Main"))
    open_dialog(game)
    voice = tab_to(game, VOICE)
    assert isinstance(voice, ComboBox)
    assert voice.descriptive_value == "System default"
    game.shutdown()
