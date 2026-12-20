"""Tests for SettingsDialog, Soundstage's own settings and how the App
loads, applies and saves settings, all headless."""

import json
import sys

import pytest

from soundstage_games import (
    App,
    BoolSetting,
    Checkbox,
    ComboBox,
    GameArea,
    ListSetting,
    MainMenu,
    Menu,
    SettingsDialog,
    Slider,
    SliderSetting,
)
from soundstage_games.app import folder_name

PRIMARY = {"command": True} if sys.platform == "darwin" else {"control": True}


def game_settings(changes=None):
    def changed(setting):
        if changes is not None:
            changes.append((setting.name, setting.value))

    return [
        ListSetting(
            "Difficulty",
            ["easy", "normal", "hard"],
            default="normal",
            labels=["Easy", "Normal", "Hard"],
            hint="How tough the cave is.",
            on_change=changed,
        ),
        SliderSetting("Enemy speed", 1, 10, 1, default=5, on_change=changed),
        BoolSetting("Auto run", group="Controls", on_change=changed),
    ]


@pytest.fixture
def folder(tmp_path):
    return tmp_path / "soundstage"


def make_app(folder=None, **kwargs):
    game = App("Cave Run", headless=True, settings_folder=folder, **kwargs)
    game.start()
    return game


@pytest.fixture
def app(folder):
    game = make_app(folder, settings=game_settings())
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


# ---------- opening ----------


def test_the_settings_key_opens_the_dialog(app):
    dialog = open_dialog(app)
    assert isinstance(dialog, SettingsDialog)
    assert app.speaker.last.startswith("Settings dialog. Cave Run group. Difficulty")


def test_the_settings_key_does_nothing_twice(app):
    dialog = open_dialog(app)
    app.press("comma", **PRIMARY)
    assert app.top is dialog
    assert len(app.screens) == 2
    assert app.mixer.history[-1] == "ui.nothing"


def test_plain_comma_doesnt_open_settings(app):
    app.press("comma")
    assert not isinstance(app.top, SettingsDialog)


def test_open_settings_opens_it_too(app):
    app.open_settings()
    assert isinstance(app.top, SettingsDialog)


def test_main_menu_settings_item_opens_the_dialog(folder):
    game = make_app(folder)
    menu = MainMenu()
    game.push(menu)
    game.press("down")
    assert menu.focused.name == "Settings"
    game.press("enter")
    assert isinstance(game.top, SettingsDialog)
    game.shutdown()


def test_pause_menu_settings_item_opens_the_dialog(app):
    area = GameArea("Cave")
    app.push(area)
    app.press("escape")
    app.press("down")
    assert app.top.focused.name == "Settings"
    app.press("enter")
    assert isinstance(app.top, SettingsDialog)


def test_settings_key_pauses_a_game(app):
    area = GameArea("Cave")
    app.push(area)
    app.press("comma", **PRIMARY)
    assert area.paused
    app.press("escape")
    assert app.top is area
    assert not area.paused


# ---------- building ----------


def test_each_setting_gets_the_right_control(app):
    dialog = open_dialog(app)
    kinds = {control.name: type(control) for control in dialog.controls}
    assert kinds["Difficulty"] is ComboBox
    assert kinds["Enemy speed"] is Slider
    assert kinds["Auto run"] is Checkbox
    assert kinds["Music volume"] is Slider
    assert kinds["Mono assist"] is ComboBox
    assert kinds["Caption view"] is Checkbox


def test_groups_come_game_first_then_soundstage(app):
    dialog = open_dialog(app)
    groups = [group.name for group in dialog.children if group.role == "group"]
    assert groups == [
        "Cave Run",
        "Controls",
        "Speech",
        "Audio",
        "Menus and dialogs",
        "Captions",
    ]


def test_ok_and_cancel_stay_last(app):
    dialog = open_dialog(app)
    assert [c.name for c in dialog.controls[-2:]] == ["OK", "Cancel"]


def test_controls_start_on_the_current_values(app):
    app.settings.get("Enemy speed").set_value(8)
    dialog = open_dialog(app)
    names = {control.name: control for control in dialog.controls}
    assert names["Enemy speed"].value == 8
    assert names["Difficulty"].descriptive_value == "Normal"
    assert names["Effects volume"].value == 100


def test_the_setting_hint_comes_before_how_to_use_it(app):
    dialog = open_dialog(app)
    difficulty = dialog.controls[0]
    assert difficulty.hint == "How tough the cave is. Use Up and Down Arrow to choose."


def test_a_game_with_no_settings_has_only_soundstage_groups(folder):
    game = make_app(folder)
    game.push(Menu("Main"))
    dialog = open_dialog(game)
    assert dialog.children[0].name == "Speech"
    game.shutdown()


# ---------- live changes ----------


def test_changing_a_control_changes_the_setting_right_away(app):
    open_dialog(app)
    app.press("down")
    assert app.settings["Difficulty"] == "hard"


def test_a_combo_box_speaks_the_label(app):
    open_dialog(app)
    app.press("down")
    assert "Hard" in app.speaker.last


def test_a_volume_slider_turns_its_bus_down_right_away(app):
    open_dialog(app)
    tab_to(app, "Music volume")
    app.press("left")
    assert app.soundstage_settings["Music volume"] == 90
    assert app.mixer.bus_volume("music") == pytest.approx(0.9)


def test_mono_assist_changes_the_mixer(app):
    open_dialog(app)
    tab_to(app, "Mono assist")
    app.press("down")
    assert app.mixer.mono_mode == "even"


def test_caption_view_shows_the_captions(app):
    open_dialog(app)
    tab_to(app, "Caption view")
    app.press("space")
    assert app.captions.visible


def test_sound_captions_can_be_turned_off(app):
    open_dialog(app)
    tab_to(app, "Sound captions")
    app.press("space")
    assert not app.captions.sound_captions


def test_game_on_change_hears_live_changes(folder):
    changes = []
    game = make_app(folder, settings=game_settings(changes))
    game.push(Menu("Main"))
    open_dialog(game)
    game.press("down")
    assert changes == [("Difficulty", "hard")]
    game.shutdown()


# ---------- OK and Cancel ----------


def test_ok_saves_both_files(app, folder):
    open_dialog(app)
    app.press("down")
    tab_to(app, "Music volume")
    app.press("left")
    tab_to(app, "OK")
    app.press("enter")
    game_file = folder / "games" / "cave-run" / "settings.json"
    assert json.loads(game_file.read_text())["Difficulty"] == "hard"
    shared = json.loads((folder / "settings.json").read_text())
    assert shared["Music volume"] == 90


def test_ok_says_settings_saved(app):
    open_dialog(app)
    app.press("enter")
    assert app.speaker.last.startswith("Settings saved")


def test_ok_warns_when_saving_fails(app, folder):
    folder.mkdir(parents=True)
    # A file where the games folder should be makes saving fail.
    (folder / "games").write_text("in the way")
    open_dialog(app)
    app.press("enter")
    assert app.speaker.last.startswith("Settings couldn't be saved")


def test_cancel_undoes_every_change(app, folder):
    open_dialog(app)
    app.press("down")
    tab_to(app, "Music volume")
    app.press("left")
    tab_to(app, "Cancel")
    app.press("enter")
    assert app.settings["Difficulty"] == "normal"
    assert app.soundstage_settings["Music volume"] == 100
    assert app.mixer.bus_volume("music") == pytest.approx(1.0)
    assert not (folder / "settings.json").exists()


def test_escape_undoes_changes_too(app):
    open_dialog(app)
    tab_to(app, "Mono assist")
    app.press("down")
    app.press("escape")
    assert app.mixer.mono_mode == "off"
    assert app.soundstage_settings["Mono assist"] == "off"
    assert app.speaker.last.startswith("Dialog closed")


def test_cancel_tells_the_game_about_the_undo(folder):
    changes = []
    game = make_app(folder, settings=game_settings(changes))
    game.push(Menu("Main"))
    open_dialog(game)
    game.press("down")
    game.press("escape")
    assert changes == [("Difficulty", "hard"), ("Difficulty", "normal")]
    game.shutdown()


# ---------- loading at startup ----------


def test_saved_settings_load_next_time(folder):
    game = make_app(folder, settings=game_settings())
    game.settings.get("Auto run").set_value(True)
    game.soundstage_settings.get("Ambience volume").set_value(40)
    game.settings.save()
    game.soundstage_settings.save()
    game.shutdown()

    again = make_app(folder, settings=game_settings())
    assert again.settings["Auto run"] is True
    assert again.mixer.bus_volume("ambience") == pytest.approx(0.4)
    again.shutdown()


def test_loaded_mono_assist_is_put_to_work(folder):
    folder.mkdir(parents=True)
    (folder / "settings.json").write_text(json.dumps({"Mono assist": "depth"}))
    game = make_app(folder)
    assert game.mixer.mono_mode == "depth"
    game.shutdown()


def test_a_broken_settings_file_keeps_the_defaults(folder):
    folder.mkdir(parents=True)
    (folder / "settings.json").write_text("{not json")
    game = make_app(folder)
    assert game.soundstage_settings["Music volume"] == 100
    game.shutdown()


def test_the_captions_argument_overrides_the_setting(folder):
    game = make_app(folder, captions=True)
    assert game.captions.visible
    assert game.soundstage_settings["Caption view"] is True
    game.shutdown()


def test_the_mono_variable_overrides_the_setting(folder, monkeypatch):
    monkeypatch.setenv("SOUNDSTAGE_MONO_ASSIST", "even")
    game = make_app(folder)
    assert game.mixer.mono_mode == "even"
    game.shutdown()


def test_headless_without_a_folder_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    game = make_app(settings=game_settings())
    assert game.settings.path is None
    assert game.soundstage_settings.path is None
    game.push(Menu("Main"))
    open_dialog(game)
    game.press("enter")
    assert game.speaker.last.startswith("Settings saved")
    assert list(tmp_path.iterdir()) == []
    game.shutdown()


@pytest.mark.parametrize(
    ("title", "expected"),
    [("Cave Run", "cave-run"), ("Cave Run!", "cave-run"), ("!!!", "game")],
)
def test_folder_names_come_from_the_title(title, expected):
    assert folder_name(title) == expected


# ---------- hints and the wrap sound ----------


def hinted_menu(app):
    menu = Menu("Hints")
    menu.add_item("First", hint="Press Enter to start")
    menu.add_item("Second")
    app.push(menu)
    return menu


def test_hints_wait_for_the_hint_delay(app):
    app.soundstage_settings.get("Hint delay").set_value(2)
    hinted_menu(app)
    app.step(1.5)
    assert "Press Enter to start" not in app.speaker.history
    app.step(0.6)
    assert app.speaker.last == "Press Enter to start"


def test_hints_can_be_turned_off(app):
    app.soundstage_settings.get("Control hints").set_value(False)
    hinted_menu(app)
    app.step(3)
    assert "Press Enter to start" not in app.speaker.history


def test_turning_the_wrap_sound_off_plays_the_move_sound(app):
    app.soundstage_settings.get("Wrap sound").set_value(False)
    hinted_menu(app)
    app.press("up")
    assert app.mixer.history[-1] == "ui.menu.move"


def test_the_wrap_sound_is_on_by_default(app):
    hinted_menu(app)
    app.press("up")
    assert app.mixer.history[-1] == "ui.menu.wrap"


def test_the_hint_delay_combo_box_speaks_seconds(app):
    open_dialog(app)
    tab_to(app, "Hint delay")
    assert "Zero point eight seconds" in app.speaker.last


def test_game_on_change_isnt_called_while_loading(folder):
    folder.mkdir(parents=True)
    game_folder = folder / "games" / "cave-run"
    game_folder.mkdir(parents=True)
    (game_folder / "settings.json").write_text(json.dumps({"Difficulty": "hard"}))
    changes = []
    game = make_app(folder, settings=game_settings(changes))
    assert game.settings["Difficulty"] == "hard"
    assert changes == []
    game.shutdown()


# ---------- the volume bell while a game is paused ----------


def open_over_a_game(app):
    area = GameArea("Cave")
    app.push(area)
    open_dialog(app)
    return area


@pytest.mark.parametrize(
    ("name", "bus"),
    [
        ("Effects volume", "effects"),
        ("Ambience volume", "ambience"),
        ("Music volume", "music"),
    ],
)
def test_a_volume_change_rings_a_bell_on_its_bus_while_paused(app, name, bus):
    open_over_a_game(app)
    tab_to(app, name)
    app.press("left")
    assert f"ui.volume.{bus}" in app.mixer.history
    assert app.sounds.entry(f"ui.volume.{bus}").bus == bus


def test_the_bell_plays_even_though_the_bus_is_paused(app):
    open_over_a_game(app)
    tab_to(app, "Music volume")
    app.press("left")
    assert app.sounds.play("ui.volume.music").is_playing


def test_the_bell_rings_from_the_main_menu_too(app):
    open_dialog(app)
    tab_to(app, "Music volume")
    app.press("left")
    assert "ui.volume.music" in app.mixer.history


def test_no_bell_when_a_volume_changes_outside_the_dialog(app):
    app.soundstage_settings.get("Music volume").set_value(50)
    assert "ui.volume.music" not in app.mixer.history


def test_interface_volume_never_rings_a_bell(app):
    open_over_a_game(app)
    tab_to(app, "Interface volume")
    app.press("left")
    assert not [s for s in app.mixer.history if s.startswith("ui.volume.")]


def test_cancel_over_a_game_doesnt_ring_extra_bells(app):
    open_over_a_game(app)
    tab_to(app, "Music volume")
    app.press("left")
    bells = app.mixer.history.count("ui.volume.music")
    app.press("escape")
    # The dialog closes before Cancel puts the volume back, so the game's
    # own sounds are playing again and no bell is needed.
    assert app.mixer.history.count("ui.volume.music") == bells
    assert app.soundstage_settings["Music volume"] == 100


def test_game_paused_follows_the_game(app):
    assert not app.game_paused
    area = open_over_a_game(app)
    assert app.game_paused
    app.press("escape")
    assert app.top is area
    assert not app.game_paused
