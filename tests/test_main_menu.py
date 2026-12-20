"""Tests for MainMenu and the App.run warning, all headless."""

import numpy as np
import pytest

from soundstage_games import (
    App,
    ContentNote,
    Dialog,
    MainMenu,
    Menu,
    Screen,
    SoundTutorial,
)


@pytest.fixture
def app():
    game = App("Test Game", headless=True, content_notes=ContentNote.NONE)
    game.start()
    yield game
    game.shutdown()


def names(menu):
    return [item.name for item in menu.items]


def add_game_sound(app):
    app.sounds.register("drip", np.zeros(100, dtype=np.float32), caption="Water drips")


# ---------- built-in items ----------


def test_a_new_main_menu_has_settings_and_quit(app):
    assert names(MainMenu()) == ["About", "Settings", "Quit"]


def test_the_title_defaults_to_main(app):
    menu = MainMenu()
    app.push(menu)
    assert app.speaker.last == "Main menu. About. Menu item. One of three"


def test_a_main_menu_can_have_its_own_title(app):
    app.push(MainMenu("Dice"))
    assert app.speaker.last.startswith("Dice menu")


def test_game_items_go_before_quit(app):
    menu = MainMenu()
    menu.add_item("Start game")
    menu.add_item("High scores")
    assert names(menu) == [
        "Start game",
        "High scores",
        "About",
        "Settings",
        "Quit",
    ]


def test_submenus_go_before_quit_too(app):
    menu = MainMenu()
    menu.add_submenu("Options", Menu("Options"))
    assert names(menu) == ["Options", "About", "Settings", "Quit"]


def test_quit_ends_the_game(app):
    menu = MainMenu()
    app.push(menu)
    app.press("end")
    app.press("enter")
    assert not app.running


def test_positions_count_the_built_in_items(app):
    menu = MainMenu()
    menu.add_item("Start game")
    app.push(menu)
    assert app.speaker.last == "Main menu. Start game. Menu item. One of four"


# ---------- Learn game sounds ----------


def test_no_learn_item_without_game_sounds(app):
    menu = MainMenu()
    menu.add_item("Start game")
    app.push(menu)
    assert names(menu) == ["Start game", "About", "Settings", "Quit"]


def test_learn_item_appears_when_the_game_has_sounds(app):
    add_game_sound(app)
    menu = MainMenu()
    menu.add_item("Start game")
    app.push(menu)
    assert names(menu) == [
        "Start game",
        "Learn game sounds",
        "About",
        "Settings",
        "Quit",
    ]


def test_learn_item_is_a_submenu_to_a_tutorial(app):
    add_game_sound(app)
    menu = MainMenu()
    app.push(menu)
    assert isinstance(menu.learn_item.menu, SoundTutorial)
    assert menu.items[0].role == "submenu"


def test_learn_item_opens_the_tutorial(app):
    add_game_sound(app)
    menu = MainMenu()
    app.push(menu)
    app.press("enter")
    assert app.top is menu.tutorial
    assert "Water drips" in app.speaker.last


def test_learn_sounds_true_always_lists_it(app):
    menu = MainMenu(learn_sounds=True)
    app.push(menu)
    assert names(menu) == ["Learn game sounds", "About", "Settings", "Quit"]


def test_learn_sounds_false_never_lists_it(app):
    add_game_sound(app)
    menu = MainMenu(learn_sounds=False)
    app.push(menu)
    assert names(menu) == ["About", "Settings", "Quit"]


def test_items_added_after_opening_still_go_before_the_built_ins(app):
    add_game_sound(app)
    menu = MainMenu()
    app.push(menu)
    menu.add_item("Continue")
    assert names(menu) == [
        "Continue",
        "Learn game sounds",
        "About",
        "Settings",
        "Quit",
    ]


def test_coming_back_from_the_tutorial_keeps_one_learn_item(app):
    add_game_sound(app)
    menu = MainMenu()
    app.push(menu)
    app.press("enter")
    app.press("escape")
    assert app.top is menu
    assert names(menu).count("Learn game sounds") == 1


# ---------- keys ----------


def test_escape_does_nothing_on_the_main_menu(app):
    menu = MainMenu()
    app.push(menu)
    app.press("escape")
    assert app.top is menu
    assert app.running


def test_the_letter_q_jumps_to_quit(app):
    menu = MainMenu()
    menu.add_item("Start game")
    app.push(menu)
    app.press("q")
    assert menu.focused.name == "Quit"


# ---------- the App.run warning ----------


def run_once(app, screen):
    """Run the app with a screen that quits on its first frame."""
    app.after(0, app.quit)
    app.run(screen)


def test_run_warns_when_the_first_screen_isnt_a_main_menu():
    game = App("Warned", headless=True, content_notes=ContentNote.NONE)
    with pytest.warns(UserWarning, match="MainMenu"):
        run_once(game, Screen("Room"))


def test_run_warns_for_a_dialog_first():
    game = App("Warned", headless=True, content_notes=ContentNote.NONE)
    with pytest.warns(UserWarning, match="starts on a Dialog"):
        run_once(game, Dialog("Setup"))


def test_run_is_quiet_for_a_main_menu(recwarn):
    game = App("Fine", headless=True, content_notes=ContentNote.NONE)
    run_once(game, MainMenu())
    assert not [w for w in recwarn if "MainMenu" in str(w.message)]
