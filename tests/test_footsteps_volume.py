"""Tests for the Footsteps volume setting and the footsteps bus."""

import json
import sys

import numpy as np
import pytest

from soundstage_games import App, Footsteps, GameArea, Menu, SettingsDialog
from soundstage_games.footstep_sounds import (
    FOOTSTEPS_DEFAULT_VOLUME,
    KINDS,
    PEAKS,
    SURFACES,
)
from soundstage_games.footsteps import step_name
from soundstage_games.game_area import GAME_BUSES
from soundstage_games.mixer import BUSES
from soundstage_games.soundstage_settings import (
    EFFECTS_VOLUME,
    FOOTSTEPS_VOLUME,
    VOLUME_BUSES,
    soundstage_settings,
)
from soundstage_games.synth import Synth
from soundstage_games.ui_sounds import VOLUME_SAMPLE_BUSES

PRIMARY = {"command": True} if sys.platform == "darwin" else {"control": True}


@pytest.fixture
def folder(tmp_path):
    return tmp_path / "soundstage"


@pytest.fixture
def app(folder):
    game = App("Walk", headless=True, settings_folder=folder, footsteps=True)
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


# ---------- the setting ----------


def test_the_setting_exists_and_starts_at_seventy():
    settings = soundstage_settings()
    assert settings[FOOTSTEPS_VOLUME] == 70


def test_seventy_percent_is_the_old_loudness():
    assert FOOTSTEPS_DEFAULT_VOLUME == 0.7


def test_the_setting_goes_from_zero_to_a_hundred_in_tens():
    setting = soundstage_settings().get(FOOTSTEPS_VOLUME)
    assert setting.minimum == 0
    assert setting.maximum == 100
    assert setting.step == 10


def test_it_comes_right_after_effects_volume():
    names = [setting.name for setting in soundstage_settings()]
    assert names.index(FOOTSTEPS_VOLUME) == names.index(EFFECTS_VOLUME) + 1


def test_it_is_in_the_audio_group():
    assert soundstage_settings().get(FOOTSTEPS_VOLUME).group == "Audio"


def test_its_hint_says_what_it_is_for():
    hint = soundstage_settings().get(FOOTSTEPS_VOLUME).hint
    assert "footsteps" in hint
    assert "other sounds" in hint


def test_it_turns_the_footsteps_bus():
    assert VOLUME_BUSES[FOOTSTEPS_VOLUME] == "footsteps"


# ---------- the bus ----------


def test_footsteps_is_a_bus():
    assert "footsteps" in BUSES


def test_the_footsteps_bus_pauses_with_the_game():
    assert "footsteps" in GAME_BUSES


def test_the_app_starts_the_bus_at_seventy_percent(app):
    assert app.mixer.bus_volume("footsteps") == pytest.approx(0.7)


def test_every_built_in_step_plays_on_the_footsteps_bus(app):
    for surface in SURFACES:
        for kind in KINDS:
            assert app.sounds.entry(step_name(kind, surface)).bus == "footsteps"


def test_steps_are_not_positional(app):
    assert not app.sounds.entry(step_name("walk", "grass")).positional


def test_a_game_sound_is_left_on_effects(app):
    app.sounds.register("door", lambda synth, seed: synth.tone(440, 0.1))
    assert app.sounds.entry("door").bus == "effects"


def test_a_step_plays_through_the_footsteps_bus(app):
    steps = Footsteps(app.sounds, "grass")
    steps.step()
    assert app.mixer.last == step_name("walk", "grass")


# ---------- loudness ----------


def test_peaks_are_the_old_peaks_made_louder():
    assert PEAKS["walk"] * 0.7 == pytest.approx(0.55)
    assert PEAKS["run"] * 0.7 == pytest.approx(0.6)
    assert PEAKS["land"] * 0.7 == pytest.approx(0.7)


def test_no_step_can_peak_above_full_volume():
    synth = Synth()
    for surface, (recipe, _) in SURFACES.items():
        for number, kind in enumerate(KINDS):
            wave = recipe(synth, number * 1000)
            assert np.max(np.abs(wave)) <= 1.0 + 1e-6, (surface, kind)


def test_at_the_default_a_step_peaks_where_it_used_to(monkeypatch):
    from soundstage_games import footstep_sounds

    synth = Synth()
    louder = np.max(np.abs(SURFACES["gravel"][0](synth, 0)))
    monkeypatch.setattr(
        footstep_sounds, "PEAKS", {"walk": 0.55, "run": 0.6, "land": 0.7}
    )
    old = np.max(np.abs(SURFACES["gravel"][0](synth, 0)))
    assert louder * 0.7 == pytest.approx(old, abs=1e-4)


# ---------- changing it ----------


def test_the_dialog_has_a_slider_for_it(app):
    open_dialog(app)
    assert isinstance(app.top, SettingsDialog)
    assert tab_to(app, FOOTSTEPS_VOLUME).value == 70


def test_left_turns_the_footsteps_down(app):
    open_dialog(app)
    tab_to(app, FOOTSTEPS_VOLUME)
    app.press("left")
    assert app.soundstage_settings[FOOTSTEPS_VOLUME] == 60
    assert app.mixer.bus_volume("footsteps") == pytest.approx(0.6)


def test_right_turns_the_footsteps_up_past_the_old_loudness(app):
    open_dialog(app)
    tab_to(app, FOOTSTEPS_VOLUME)
    app.press("right")
    app.press("right")
    app.press("right")
    assert app.mixer.bus_volume("footsteps") == pytest.approx(1.0)


def test_it_leaves_effects_alone(app):
    open_dialog(app)
    tab_to(app, FOOTSTEPS_VOLUME)
    app.press("left")
    assert app.mixer.bus_volume("effects") == pytest.approx(1.0)


def test_effects_volume_leaves_footsteps_alone(app):
    open_dialog(app)
    tab_to(app, EFFECTS_VOLUME)
    app.press("left")
    assert app.mixer.bus_volume("footsteps") == pytest.approx(0.7)


def test_cancel_puts_it_back(app):
    open_dialog(app)
    tab_to(app, FOOTSTEPS_VOLUME)
    app.press("left")
    app.press("escape")
    assert app.soundstage_settings[FOOTSTEPS_VOLUME] == 70
    assert app.mixer.bus_volume("footsteps") == pytest.approx(0.7)


def test_ok_saves_it(app, folder):
    open_dialog(app)
    tab_to(app, FOOTSTEPS_VOLUME)
    app.press("left")
    app.press("enter")
    saved = json.loads((folder / "settings.json").read_text())
    assert saved[FOOTSTEPS_VOLUME] == 60


def test_a_saved_value_is_used_next_time(folder):
    folder.mkdir(parents=True)
    (folder / "settings.json").write_text(json.dumps({FOOTSTEPS_VOLUME: 30}))
    game = App("Walk", headless=True, settings_folder=folder)
    try:
        assert game.mixer.bus_volume("footsteps") == pytest.approx(0.3)
    finally:
        game.shutdown()


def test_zero_silences_footsteps(app):
    app.soundstage_settings.get(FOOTSTEPS_VOLUME).set_value(0)
    assert app.mixer.bus_volume("footsteps") == 0.0


# ---------- the sample while paused ----------


def test_there_is_a_footstep_sample(app):
    assert "footsteps" in VOLUME_SAMPLE_BUSES
    entry = app.sounds.entry("ui.volume.footsteps")
    assert entry.bus == "footsteps"
    assert "footstep" in entry.description.lower()


def test_changing_it_while_paused_plays_a_footstep(app):
    app.push(GameArea("Cave"))
    open_dialog(app)
    tab_to(app, FOOTSTEPS_VOLUME)
    app.press("left")
    assert "ui.volume.footsteps" in app.mixer.history


def test_changing_it_from_the_main_menu_plays_a_footstep_too(app):
    open_dialog(app)
    tab_to(app, FOOTSTEPS_VOLUME)
    app.press("left")
    assert "ui.volume.footsteps" in app.mixer.history


def test_changing_it_outside_the_dialog_plays_no_sample(app):
    app.soundstage_settings.get(FOOTSTEPS_VOLUME).set_value(40)
    assert "ui.volume.footsteps" not in app.mixer.history


def test_paused_footsteps_carry_on_after_resume(app):
    area = GameArea("Cave")
    app.push(area)
    steps = area.footsteps("grass")
    steps.walk(0.5)
    app.step(0.01)
    handle = app.sounds.play(step_name("walk", "grass"))
    area.pause()
    assert handle.paused
    app.press("enter")
    assert not handle.paused
