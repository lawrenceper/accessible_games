"""Tests for Group inside a Dialog, all headless."""

import pygame
import pytest

from soundstage_games import (
    App,
    Button,
    Checkbox,
    Dialog,
    Group,
    Menu,
    Slider,
    TextBox,
)
from soundstage_games.controls import focusable, groups_of
from soundstage_games.keys import translate


@pytest.fixture
def app():
    game = App("Test Game", headless=True)
    game.start()
    yield game
    game.shutdown()


@pytest.fixture
def main(app):
    menu = Menu("Main")
    menu.add_item("Play")
    app.push(menu)
    return menu


def make_settings():
    """A dialog: Name, an Audio group (Music, Volume), a Video group
    (Captions), then OK and Cancel."""
    dialog = Dialog("Settings")
    dialog.add(TextBox("Name"))
    audio = dialog.add(Group("Audio"))
    audio.add(Checkbox("Music"))
    audio.add(Slider("Volume", 0, 100, 10, value=50))
    video = dialog.add(Group("Video"))
    video.add(Checkbox("Captions"))
    return dialog


@pytest.fixture
def settings(app, main):
    dialog = make_settings()
    app.push(dialog)
    return dialog


def names(controls):
    return [control.name for control in controls]


# ---------- building ----------


def test_a_group_has_the_group_role():
    assert Group("Audio").role == "group"


def test_groups_only_hold_controls_and_groups():
    with pytest.raises(TypeError):
        Group("Audio").add(Menu("Nope"))


def test_dialog_controls_look_inside_groups():
    dialog = make_settings()
    assert names(dialog.controls) == [
        "Name",
        "Music",
        "Volume",
        "Captions",
        "OK",
        "Cancel",
    ]


def test_ok_and_cancel_stay_last_after_groups():
    dialog = make_settings()
    dialog.add(Button("Test", closes=False))
    assert names(dialog.controls)[-3:] == ["Test", "OK", "Cancel"]


def test_controls_added_to_a_group_later_join_the_tab_order():
    dialog = make_settings()
    audio = dialog.children[1]
    audio.add(Checkbox("Sound effects"))
    assert names(dialog.controls)[1:4] == ["Music", "Volume", "Sound effects"]


def test_groups_can_hold_groups():
    outer = Group("Sound")
    inner = outer.add(Group("Music"))
    track = inner.add(Checkbox("Shuffle"))
    assert focusable(outer) == [track]
    assert groups_of(track) == [outer, inner]


def test_an_empty_group_is_skipped():
    dialog = Dialog("Box")
    dialog.add(Group("Nothing yet"))
    assert names(dialog.controls) == ["OK", "Cancel"]


def test_positions_count_within_the_group():
    audio = make_settings().children[1]
    music = audio.children[0]
    assert music.descriptive_position == "one of two"


# ---------- speaking ----------


def test_tabbing_into_a_group_says_its_name(app, settings):
    app.press("tab")
    assert app.speaker.last == (
        "Audio group. Music. Checkbox. Unchecked. One of two"
    )


def test_moving_within_a_group_doesnt_repeat_its_name(app, settings):
    app.press("tab")
    app.press("tab")
    assert app.speaker.last == "Volume. Slider. Fifty percent. Two of two"


def test_moving_to_another_group_says_the_new_name(app, settings):
    for _ in range(3):
        app.press("tab")
    assert app.speaker.last == (
        "Video group. Captions. Checkbox. Unchecked. One of one"
    )


def test_leaving_groups_says_no_group_name(app, settings):
    for _ in range(4):
        app.press("tab")
    assert app.speaker.last == "OK. Button. Four of five"


def test_shift_tab_back_into_a_group_says_its_name(app, settings):
    for _ in range(4):
        app.press("tab")
    app.press("tab", shift=True)
    assert app.speaker.last.startswith("Video group. Captions")


def test_opening_on_a_grouped_control_says_the_group(app, main):
    dialog = Dialog("Sound")
    audio = dialog.add(Group("Audio"))
    audio.add(Checkbox("Music"))
    app.push(dialog)
    assert app.speaker.last == (
        "Sound dialog. Audio group. Music. Checkbox. Unchecked. One of one"
    )


def test_entering_nested_groups_says_both_outermost_first(app, main):
    dialog = Dialog("Box")
    dialog.add(Checkbox("First"))
    outer = dialog.add(Group("Sound"))
    inner = outer.add(Group("Music"))
    inner.add(Checkbox("Shuffle"))
    app.push(dialog)
    app.press("tab")
    assert app.speaker.last.startswith("Sound group. Music group. Shuffle")


def test_holding_tab_says_the_group_where_it_lands(app, settings):
    app.hold("tab")
    app.step(1.0)
    app.step(0.25)
    app.release("tab")
    # The press says Music in Audio, then two quiet repeats pass Volume
    # and land on Captions, in a new group.
    assert app.speaker.last.startswith("Video group. Captions")


def test_coming_back_to_the_dialog_doesnt_repeat_the_group(app, settings):
    app.press("tab")
    covering = Menu("Over")
    covering.add_item("Thing")
    app.push(covering)
    app.pop()
    assert app.speaker.last == "Music. Checkbox. Unchecked. One of two"


# ---------- values and keys ----------


def test_values_include_grouped_controls(app, settings):
    assert settings.values == {
        "Name": "",
        "Music": False,
        "Volume": 50,
        "Captions": False,
    }


def test_grouped_controls_get_their_keys(app, settings):
    app.press("tab")
    app.press("space")
    assert settings.values["Music"] is True


def test_focus_finds_a_grouped_control(app, settings):
    captions = settings.controls[3]
    settings.focus(captions)
    assert settings.focused is captions


# ---------- key names ----------


def test_keys_that_type_a_character_are_named_by_it():
    event = translate(pygame.K_SLASH, 0, "/")
    assert event.key == "/"
    assert event.text == "/"


def test_key_up_for_a_character_key_has_the_same_name():
    assert translate(pygame.K_SLASH).key == "/"


def test_named_keys_keep_their_names():
    assert translate(pygame.K_COMMA, 0, ",").key == "comma"
