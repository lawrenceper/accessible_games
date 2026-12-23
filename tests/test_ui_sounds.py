"""Tests for the built-in interface sounds."""

import sys
from pathlib import Path

import numpy as np
import pytest

from soundstage_games import App, Number, Synth
from soundstage_games.ui_sounds import register_ui_sounds

# Every interface sound the design doc lists, by its registered name.
EXPECTED = [
    "ui.app.ready",
    "ui.menu.move",
    "ui.menu.wrap",
    "ui.menu.select",
    "ui.menu.open",
    "ui.menu.back",
    "ui.dialog.open",
    "ui.dialog.close",
    "ui.focus.move",
    "ui.button.press",
    "ui.checkbox.checked",
    "ui.checkbox.unchecked",
    "ui.slider.tick",
    "ui.combo.change",
    "ui.text.type",
    "ui.text.space",
    "ui.text.password",
    "ui.text.backspace",
    "ui.console.submit",
    "ui.reader.start",
    "ui.reader.stop",
    "ui.edge",
    "ui.error",
    "ui.nothing",
]


@pytest.fixture
def app():
    game = App("UI Sounds Test", headless=True)
    yield game
    game.shutdown()


VOLUME_SAMPLES = [
    "ui.volume.effects",
    "ui.volume.footsteps",
    "ui.volume.ambience",
    "ui.volume.music",
]


def ui_entries(app):
    """Every ui sound on the ui bus, leaving out the volume sample bells."""
    return [
        e
        for e in app.sounds.entries()
        if e.name.startswith("ui.") and e.name not in VOLUME_SAMPLES
    ]


def test_volume_samples_play_on_their_own_bus_without_a_caption(app):
    for name in VOLUME_SAMPLES:
        entry = app.sounds.entry(name)
        assert entry.builtin
        assert entry.bus == name.split(".")[-1]
        assert entry.caption == ""
        assert entry.description.endswith(".")


def test_volume_samples_arent_in_the_sound_tutorial(app):
    from soundstage_games import SoundTutorial

    app.start()
    tutorial = SoundTutorial()
    app.push(tutorial)
    names = [entry.name for entry in tutorial.chosen_entries()]
    assert not set(VOLUME_SAMPLES) & set(names)


def test_every_ui_sound_is_registered(app):
    assert [e.name for e in ui_entries(app)] == EXPECTED


def test_ui_sounds_are_built_ins_on_the_ui_bus_with_words(app):
    for entry in ui_entries(app):
        assert entry.builtin, entry.name
        assert entry.bus == "ui", entry.name
        assert entry.caption, entry.name
        assert entry.description.endswith("."), entry.name


@pytest.mark.parametrize("name", EXPECTED)
def test_each_sound_is_short_soft_and_clean(app, name):
    entry = app.sounds.entry(name)
    for seed in range(entry.seed, entry.seed + entry.variants):
        wave = entry.source(app.synth, seed)
        assert wave.dtype == np.float32
        assert np.all(np.isfinite(wave))
        assert 0.01 < len(wave) / app.synth.sample_rate <= 0.35, name
        assert 0.3 <= np.max(np.abs(wave)) <= 0.75, name
        # The tiny fades at both ends mean no click on or off.
        assert abs(wave[0]) < 0.01 and abs(wave[-1]) < 0.01, name


@pytest.mark.parametrize("name", EXPECTED)
def test_each_sound_is_the_same_every_time(app, name):
    recipe = app.sounds.entry(name).source
    assert np.array_equal(recipe(Synth(), 3), recipe(Synth(), 3))


def test_typing_variants_differ(app):
    recipe = app.sounds.entry("ui.text.type").source
    assert not np.array_equal(recipe(app.synth, 0), recipe(app.synth, 1))


def brightness(wave, sample_rate):
    """The average pitch of a wave's energy, its "centre of brightness"."""
    spectrum = np.abs(np.fft.rfft(wave))
    freqs = np.fft.rfftfreq(len(wave), 1 / sample_rate)
    return np.sum(freqs * spectrum) / np.sum(spectrum)


def test_space_is_lower_than_typing(app):
    rate = app.synth.sample_rate
    letter = app.sounds.entry("ui.text.type").source(app.synth, 0)
    space = app.sounds.entry("ui.text.space").source(app.synth, 0)
    assert brightness(space, rate) < brightness(letter, rate)


def test_nothing_is_louder_and_higher_than_the_wall(app):
    rate = app.synth.sample_rate
    nothing = app.sounds.entry("ui.nothing").source(app.synth, 0)
    wall = app.sounds.entry("ui.edge").source(app.synth, 0)
    assert np.max(np.abs(nothing)) >= np.max(np.abs(wall)) * 0.75
    assert brightness(nothing, rate) > 2 * brightness(wall, rate)


def test_every_ui_sound_plays(app):
    app.start()
    for name in EXPECTED:
        assert app.sounds.play(name).is_playing, name


def test_a_game_can_replace_a_ui_sound(app):
    def spooky(synth, seed):
        return synth.finish(synth.tone(110, 0.2), 0.3)

    app.sounds.register("ui.menu.move", spooky, caption="Spooky move", bus="ui")
    register_ui_sounds(app.sounds)
    assert app.sounds.entry("ui.menu.move").caption == "Spooky move"


def test_ui_sounds_demo_walks_the_list(app):
    sys.path.insert(0, str(Path(__file__).parent.parent / "examples"))
    try:
        from ui_sounds_demo import UISoundsScreen
    finally:
        sys.path.pop(0)

    app.start()
    app.push(UISoundsScreen())
    count = Number(len(EXPECTED) + len(VOLUME_SAMPLES))
    assert f"{count} sounds" in app.speaker.history[-1]
    app.press("down")
    assert app.speaker.last.startswith(f"Menu move, ui.menu.move, two of {count}")
    app.press("enter")
    assert app.mixer.last == "ui.menu.move"
    app.press("d")
    assert "tick" in app.speaker.last
    app.press("end")
    assert app.speaker.last.startswith("ui.volume.music")
    app.press("down")
    assert f"{count} of {count}" in app.speaker.last
    app.press("home")
    assert app.speaker.last.startswith("Game ready")


def test_ui_sounds_demo_names_a_bell_without_a_caption(app):
    sys.path.insert(0, str(Path(__file__).parent.parent / "examples"))
    try:
        from ui_sounds_demo import UISoundsScreen
    finally:
        sys.path.pop(0)

    app.start()
    app.push(UISoundsScreen())
    app.press("end")
    assert app.speaker.last.startswith("ui.volume.music, twenty-eight of")
