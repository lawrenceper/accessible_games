"""Tests for the settings draft: list, slider and true or false settings, and
the Settings holder that saves and loads them as JSON."""

import json

import pytest

from soundstage_games.settings import (
    BoolSetting,
    ListSetting,
    Setting,
    Settings,
    SliderSetting,
    slider_stops,
)

# Setting itself


def test_setting_cant_be_made_directly():
    # Setting is abstract, so only its subclasses can be made.
    with pytest.raises(TypeError):
        Setting("volume", 5)


# ListSetting


def test_list_setting_starts_on_the_first_option():
    voice = ListSetting("voice", ["Alex", "Samantha", "Fred"])
    assert voice.value == "Alex"
    assert voice.default == "Alex"


def test_list_setting_can_start_on_a_chosen_option():
    voice = ListSetting("voice", ["Alex", "Samantha", "Fred"], default="Fred")
    assert voice.value == "Fred"


def test_list_setting_needs_an_option():
    with pytest.raises(ValueError, match="voice needs at least one option"):
        ListSetting("voice", [])


def test_list_setting_moves_forward_and_back():
    voice = ListSetting("voice", ["Alex", "Samantha", "Fred"])
    voice.increase()
    assert voice.value == "Samantha"
    voice.decrease()
    assert voice.value == "Alex"


def test_list_setting_stops_at_the_ends_instead_of_wrapping():
    voice = ListSetting("voice", ["Alex", "Samantha"])
    voice.decrease()
    assert voice.value == "Alex"
    voice.increase()
    voice.increase()
    assert voice.value == "Samantha"


def test_list_setting_accepts_a_known_option():
    voice = ListSetting("voice", ["Alex", "Samantha", "Fred"])
    voice.set_value("Fred")
    assert voice.value == "Fred"


def test_list_setting_falls_back_to_default_for_an_unknown_option():
    voice = ListSetting("voice", ["Alex", "Samantha"], default="Samantha")
    voice.set_value("Zarvox")
    assert voice.value == "Samantha"


def test_list_setting_resets_to_default():
    voice = ListSetting("voice", ["Alex", "Samantha"])
    voice.increase()
    voice.reset()
    assert voice.value == "Alex"


def test_list_setting_copies_its_options():
    options = ["Alex", "Samantha"]
    voice = ListSetting("voice", options)
    options.append("Fred")
    assert voice.options == ["Alex", "Samantha"]


# SliderSetting


def test_slider_starts_at_its_minimum():
    volume = SliderSetting("volume", 0, 100, 10)
    assert volume.value == 0


def test_slider_can_start_on_a_chosen_value():
    volume = SliderSetting("volume", 0, 100, 10, default=70)
    assert volume.value == 70


def test_slider_needs_whole_number_bounds_and_step():
    with pytest.raises(TypeError, match="must be ints"):
        SliderSetting("volume", 0.0, 1.0, 0.1)


def test_slider_needs_minimum_below_maximum():
    with pytest.raises(ValueError, match="bad range or step"):
        SliderSetting("volume", 100, 0, 10)


def test_slider_needs_a_positive_step():
    with pytest.raises(ValueError, match="bad range or step"):
        SliderSetting("volume", 0, 100, 0)


def test_slider_steps_up_and_down():
    volume = SliderSetting("volume", 0, 100, 10, default=50)
    volume.increase()
    assert volume.value == 60
    volume.decrease()
    volume.decrease()
    assert volume.value == 40


def test_slider_stops_at_its_ends():
    volume = SliderSetting("volume", 0, 100, 10, default=90)
    volume.increase()
    volume.increase()
    assert volume.value == 100
    volume.reset()
    for _ in range(20):
        volume.decrease()
    assert volume.value == 0


def test_slider_can_reach_a_maximum_off_the_step_grid():
    # 0, 30, 60, 90 are on the grid, and 100 is the maximum.
    speed = SliderSetting("speed", 0, 100, 30, default=90)
    speed.increase()
    assert speed.value == 100


def test_slider_steps_down_from_an_off_grid_maximum_to_the_last_stop():
    speed = SliderSetting("speed", 0, 100, 30, default=100)
    speed.decrease()
    assert speed.value == 90


def test_slider_stops_end_on_the_maximum():
    assert slider_stops(0, 100, 30) == [0, 30, 60, 90, 100]
    assert slider_stops(0, 100, 10)[-2:] == [90, 100]


def test_slider_stops_with_decimal_steps_dont_drift():
    stops = slider_stops(0.5, 2.0, 0.1)
    assert len(stops) == 16
    assert stops[2] == 0.7
    assert stops[-1] == 2.0


def test_slider_stops_need_a_real_range():
    with pytest.raises(ValueError):
        slider_stops(1, 1, 1)
    with pytest.raises(ValueError):
        slider_stops(0, 1, 0)


def test_slider_scaled_value():
    volume = SliderSetting("volume", 0, 100, 10, default=70, scale=100)
    assert volume.scaled == pytest.approx(0.7)


def test_slider_scale_defaults_to_one():
    rate = SliderSetting("rate", 100, 300, 10, default=200)
    assert rate.scaled == 200


def test_slider_snaps_loaded_values_to_a_step():
    volume = SliderSetting("volume", 0, 100, 10)
    volume.set_value(42)
    assert volume.value == 40
    volume.set_value(48)
    assert volume.value == 50


def test_slider_falls_back_to_default_for_out_of_range_values():
    volume = SliderSetting("volume", 0, 100, 10, default=70)
    volume.set_value(250)
    assert volume.value == 70
    volume.set_value(-5)
    assert volume.value == 70


@pytest.mark.parametrize("bad", ["50", 50.0, True, None])
def test_slider_falls_back_to_default_for_values_that_arent_whole_numbers(bad):
    # True counts as an int in Python, so the slider rules it out on purpose.
    volume = SliderSetting("volume", 0, 100, 10, default=70)
    volume.set_value(bad)
    assert volume.value == 70


# BoolSetting


def test_bool_setting_is_off_by_default():
    hints = BoolSetting("hints")
    assert hints.value is False


def test_bool_setting_toggles():
    hints = BoolSetting("hints", default=True)
    hints.toggle()
    assert hints.value is False
    hints.toggle()
    assert hints.value is True


@pytest.mark.parametrize("bad", [1, 0, "true", None])
def test_bool_setting_only_accepts_true_or_false(bad):
    hints = BoolSetting("hints", default=True)
    hints.set_value(bad)
    assert hints.value is True


# Settings holder


def make_settings():
    return Settings(
        [
            ListSetting("voice", ["Alex", "Samantha", "Fred"]),
            SliderSetting("volume", 0, 100, 10, default=70),
            BoolSetting("hints", default=True),
        ]
    )


def test_settings_cursor_starts_on_the_first_setting():
    settings = make_settings()
    assert settings.current.name == "voice"


def test_settings_cursor_moves_and_wraps_both_ways():
    settings = make_settings()
    settings.increase()
    assert settings.current.name == "volume"
    settings.increase()
    settings.increase()
    assert settings.current.name == "voice"
    settings.decrease()
    assert settings.current.name == "hints"


def test_settings_to_dict():
    settings = make_settings()
    assert settings.to_dict() == {"voice": "Alex", "volume": 70, "hints": True}


def test_settings_save_writes_readable_json(tmp_path):
    path = tmp_path / "settings.json"
    make_settings().save(path)
    assert json.loads(path.read_text()) == {
        "voice": "Alex",
        "volume": 70,
        "hints": True,
    }


def test_settings_save_and_load_round_trip(tmp_path):
    path = tmp_path / "settings.json"
    saved = make_settings()
    saved.settings[0].increase()
    saved.settings[1].decrease()
    saved.settings[2].toggle()
    saved.save(path)

    loaded = make_settings()
    loaded.load(path)
    assert loaded.to_dict() == {"voice": "Samantha", "volume": 60, "hints": False}


def test_settings_load_does_nothing_when_the_file_is_missing(tmp_path):
    settings = make_settings()
    settings.load(tmp_path / "nowhere.json")
    assert settings.to_dict() == {"voice": "Alex", "volume": 70, "hints": True}


def test_settings_load_does_nothing_when_the_json_is_broken(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{this is not json")
    settings = make_settings()
    settings.load(path)
    assert settings.to_dict() == {"voice": "Alex", "volume": 70, "hints": True}


def test_settings_load_keeps_values_missing_from_the_file(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"volume": 30}))
    settings = make_settings()
    settings.load(path)
    assert settings.to_dict() == {"voice": "Alex", "volume": 30, "hints": True}


def test_settings_load_ignores_unknown_names(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"volume": 30, "old_setting": "gone"}))
    settings = make_settings()
    settings.load(path)
    assert settings.to_dict() == {"voice": "Alex", "volume": 30, "hints": True}


def test_settings_load_uses_defaults_for_bad_values(tmp_path):
    # A hand-edited or old file shouldn't break anything.
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"voice": "Zarvox", "volume": 999, "hints": "yes"}))
    settings = make_settings()
    settings.settings[2].toggle()
    settings.load(path)
    assert settings.to_dict() == {"voice": "Alex", "volume": 70, "hints": True}
