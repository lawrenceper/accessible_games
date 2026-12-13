"""Tests for MenuItem and Menu, all headless."""

import sys

import pytest

from soundstage_games import App, Menu, MenuItem, Screen, Submenu

# The main shortcut modifier: Command on macOS, Control elsewhere.
PRIMARY = {"command": True} if sys.platform == "darwin" else {"control": True}


@pytest.fixture
def app():
    game = App("Test Game", headless=True)
    game.start()
    yield game
    game.shutdown()


@pytest.fixture
def chosen():
    """A list that menu items append their names to when activated."""
    return []


def make_main(chosen):
    options = Menu("Options")
    options.add_item("Volume", lambda item: chosen.append(item.name))
    options.add_item("Speed", lambda item: chosen.append(item.name))

    main = Menu("Main")
    main.add_item("Start game", lambda item: chosen.append(item.name))
    main.add_submenu("Options", options)
    main.add_item("Quit", lambda item: chosen.append(item.name))
    return main


def sounds(app):
    return list(app.mixer.history)


@pytest.fixture
def main(app, chosen):
    menu = make_main(chosen)
    app.push(menu)
    app.mixer.history.clear()
    return menu


# ---------- building ----------


def test_items_are_menu_items_with_positions(main):
    assert all(isinstance(item, MenuItem) for item in main.items)
    assert main.items[0].spoken_description == "Start game. Menu item. One of three"


def test_a_submenu_item_says_submenu(main):
    item = main.items[1]
    assert isinstance(item, Submenu)
    assert item.menu.title == "Options"
    assert item.spoken_description == "Options. Submenu. Two of three"


def test_a_menu_is_an_accessible_menu(main):
    assert main.role == "menu"
    assert main.name == "Main"


# ---------- opening ----------


def test_opening_says_the_title_menu_and_the_first_item(app, main):
    assert app.speaker.history[-1] == "Main menu. Start game. Menu item. One of three"


def test_an_empty_menu_says_so(app):
    app.push(Menu("Nothing"))
    assert app.speaker.last == "Nothing menu. Empty"
    app.press("down")
    assert app.speaker.last == "Nothing menu. Empty"


# ---------- moving ----------


def test_down_and_up_move_and_speak_with_position(app, main):
    app.press("down")
    assert app.speaker.last == "Options. Submenu. Two of three"
    app.press("up")
    assert app.speaker.last == "Start game. Menu item. One of three"
    assert sounds(app) == ["ui.menu.move", "ui.menu.move"]


def test_down_on_the_last_item_wraps_to_the_first(app, main):
    app.press("end")
    app.mixer.history.clear()
    app.press("down")
    assert app.speaker.last == "Start game. Menu item. One of three"
    assert sounds(app) == ["ui.menu.wrap"]


def test_up_on_the_first_item_wraps_to_the_last(app, main):
    app.press("up")
    assert app.speaker.last == "Quit. Menu item. Three of three"
    assert sounds(app) == ["ui.menu.wrap"]


def test_home_and_end_jump_to_the_ends(app, main):
    app.press("end")
    assert main.index == 2
    app.press("home")
    assert main.index == 0
    assert app.speaker.last == "Start game. Menu item. One of three"


def test_primary_left_and_right_jump_to_the_ends(app, main):
    app.press("right", **PRIMARY)
    assert main.index == 2
    assert app.top is main
    app.press("left", **PRIMARY)
    assert main.index == 0


def test_a_letter_jumps_to_the_next_matching_item(app, main):
    app.press("q")
    assert app.speaker.last == "Quit. Menu item. Three of three"
    assert sounds(app) == ["ui.menu.move"]


def test_a_letter_cycles_through_matches_and_wraps(app):
    menu = Menu("Letters")
    for name in ("Apple", "Banana", "Avocado"):
        menu.add_item(name)
    app.push(menu)
    app.mixer.history.clear()
    app.press("a")
    assert menu.focused.name == "Avocado"
    app.press("a")
    assert menu.focused.name == "Apple"
    assert sounds(app) == ["ui.menu.move", "ui.menu.wrap"]


def test_a_letter_with_no_match_plays_nothing_sound(app, main):
    before = app.speaker.last
    app.press("z")
    assert main.index == 0
    assert app.speaker.last == before
    assert sounds(app) == ["ui.nothing"]


def test_a_letter_with_control_held_doesnt_jump(app, main):
    app.press("q", control=True)
    assert main.index == 0


def test_a_modifier_on_its_own_does_nothing(app, main):
    app.press("shift")
    assert main.index == 0
    assert sounds(app) == []


# ---------- activating ----------


def test_enter_activates_the_item_quietly(app, main, chosen):
    before = len(app.speaker.history)
    app.press("enter")
    assert chosen == ["Start game"]
    assert sounds(app) == ["ui.menu.select"]
    assert len(app.speaker.history) == before


def test_an_item_with_no_function_still_plays_select(app):
    menu = Menu("Plain")
    menu.add_item("Nothing yet")
    app.push(menu)
    app.mixer.history.clear()
    app.press("enter")
    assert sounds(app) == ["ui.menu.select"]


def test_right_on_a_plain_item_does_nothing(app, main, chosen):
    app.press("right")
    assert chosen == []
    assert app.top is main


# ---------- submenus ----------


@pytest.mark.parametrize("key", ["enter", "right"])
def test_enter_or_right_opens_a_submenu(app, main, key):
    app.press("down")
    app.mixer.history.clear()
    app.press(key)
    assert app.top.title == "Options"
    assert app.speaker.last == "Options menu. Volume. Menu item. One of two"
    assert sounds(app) == ["ui.menu.open"]


def test_escape_closes_a_submenu_saying_menu_closed(app, main):
    app.press("down")
    app.press("enter")
    app.mixer.history.clear()
    app.press("escape")
    assert app.top is main
    assert app.speaker.last == "Menu closed. Options. Submenu. Two of three"
    assert sounds(app) == ["ui.menu.back"]


def test_left_closes_a_submenu_saying_menu_closed(app, main):
    app.press("down")
    app.press("enter")
    app.mixer.history.clear()
    app.press("left")
    assert app.top is main
    assert app.speaker.last == "Menu closed. Options. Submenu. Two of three"
    assert sounds(app) == ["ui.menu.back"]


def test_a_submenu_starts_at_the_top_each_time(app, main):
    app.press("down")
    app.press("enter")
    app.press("down")
    app.press("escape")
    app.press("enter")
    assert app.top.focused.name == "Volume"


def test_items_in_a_submenu_activate(app, main, chosen):
    app.press("down")
    app.press("right")
    app.press("down")
    app.press("enter")
    assert chosen == ["Speed"]


def test_escape_and_left_on_the_main_menu_do_nothing(app, main):
    app.running = True
    before = list(app.speaker.history)
    app.press("escape")
    app.press("left")
    assert app.top is main
    assert app.running
    assert app.speaker.history == before
    assert sounds(app) == []


def test_coming_back_from_a_game_screen_says_the_item(app, main):
    main.items[0].on_activate = lambda item: app.push(Screen("Game"))
    app.press("enter")
    assert app.speaker.last == "Game"
    app.press("escape")
    assert app.speaker.last == "Start game. Menu item. One of three"


# ---------- hints ----------


@pytest.fixture
def hinted(app):
    menu = Menu("Hints")
    menu.add_item("First", hint="Press Enter to start")
    menu.add_item("Second", hint="Press Enter to stop", hint_wait_time=0.5)
    menu.add_item("Third")
    app.push(menu)
    return menu


def test_a_hint_comes_after_its_wait_and_queues(app, hinted):
    app.step(0.5)
    assert app.speaker.last == "Hints menu. First. Menu item. One of three"
    app.step(0.4)
    assert app.speaker.last == "Press Enter to start"


def test_moving_away_cancels_the_hint(app, hinted):
    app.step(0.5)
    app.press("down")
    app.step(0.4)
    assert "Press Enter to start" not in app.speaker.history
    app.step(0.2)
    assert app.speaker.last == "Press Enter to stop"


def test_fast_arrowing_never_hears_hints(app, hinted):
    for _ in range(6):
        app.press("down")
        app.step(0.1)
    assert not any("Press Enter" in line for line in app.speaker.history)
    # Six downs in a 3 item menu lands back on First, whose hint comes once.
    app.step(5.0)
    hints = [line for line in app.speaker.history if "Press Enter" in line]
    assert hints == ["Press Enter to start"]


def test_an_item_with_no_hint_says_nothing_extra(app, hinted):
    app.press("end")
    before = list(app.speaker.history)
    app.step(5.0)
    assert app.speaker.history == before


def test_any_key_cancels_the_hint(app, hinted):
    app.press("z")
    app.step(5.0)
    assert "Press Enter to start" not in app.speaker.history


def test_opening_a_submenu_cancels_the_parent_hint(app):
    sub = Menu("Sub")
    sub.add_item("Inside")
    menu = Menu("Top")
    menu.add_submenu("Open me", sub, hint="Opens a submenu")
    app.push(menu)
    app.press("enter")
    app.step(5.0)
    assert "Opens a submenu" not in app.speaker.history


def test_a_hint_waits_for_speech_to_finish_first(app, hinted):
    app.speaker.speaking = True
    app.step(5.0)
    assert "Press Enter to start" not in app.speaker.history
    # Speech ends, and only then does the 0.8 second countdown start.
    app.speaker.speaking = False
    app.step(0.5)
    assert "Press Enter to start" not in app.speaker.history
    app.step(0.4)
    assert app.speaker.last == "Press Enter to start"


def test_speech_starting_again_restarts_the_hint_countdown(app, hinted):
    app.step(0.5)
    app.speaker.speaking = True
    app.step(1.0)
    app.speaker.speaking = False
    app.step(0.5)
    assert "Press Enter to start" not in app.speaker.history
    app.step(0.4)
    assert app.speaker.last == "Press Enter to start"


# ---------- key repeat ----------


@pytest.fixture
def long_menu(app):
    menu = Menu("Long")
    for number in range(1, 6):
        menu.add_item(f"Item {number}", hint=f"Hint {number}")
    app.push(menu)
    app.mixer.history.clear()
    return menu


def test_holding_down_moves_with_sounds_but_no_speech(app, long_menu):
    app.hold("down")
    assert app.speaker.last == "Item 2. Menu item. Two of five"
    spoken = len(app.speaker.history)
    app.step(1.0)
    app.step(0.25)
    app.step(0.25)
    assert long_menu.index == 4
    assert len(app.speaker.history) == spoken
    assert sounds(app) == ["ui.menu.move"] * 4


def test_holding_past_the_end_plays_the_wrap_sound(app, long_menu):
    app.press("end")
    app.mixer.history.clear()
    app.hold("down")
    app.step(1.0)
    assert long_menu.index == 1
    assert sounds(app) == ["ui.menu.wrap", "ui.menu.move"]


def test_letting_go_speaks_the_item_landed_on(app, long_menu):
    app.hold("down")
    app.step(1.0)
    app.step(0.25)
    app.release("down")
    assert app.speaker.last == "Item 4. Menu item. Four of five"


def test_letting_go_without_repeats_says_nothing_extra(app, long_menu):
    app.hold("down")
    app.step(0.5)
    spoken = len(app.speaker.history)
    app.release("down")
    assert len(app.speaker.history) == spoken


def test_no_hints_while_holding_but_one_after_letting_go(app, long_menu):
    app.hold("down")
    app.step(1.0)
    app.step(0.25)
    app.step(0.25)
    assert not any(line.startswith("Hint") for line in app.speaker.history)
    app.release("down")
    app.step(1.0)
    assert app.speaker.last == "Hint 5"


def test_holding_a_letter_cycles_quietly(app):
    menu = Menu("Letters")
    for name in ("Apple", "Banana", "Avocado"):
        menu.add_item(name)
    app.push(menu)
    app.hold("a")
    spoken = len(app.speaker.history)
    app.step(1.0)
    assert menu.focused.name == "Apple"
    assert len(app.speaker.history) == spoken
    app.release("a")
    assert app.speaker.last == "Apple. Menu item. One of three"


def test_holding_enter_only_activates_once(app, main, chosen):
    app.hold("enter")
    app.step(3.0)
    assert chosen == ["Start game"]


def test_holding_escape_only_closes_one_menu(app, main):
    app.press("down")
    app.press("enter")
    app.hold("escape")
    app.step(3.0)
    assert app.top is main


def test_joined_never_doubles_up_periods():
    from soundstage_games.screens import joined

    assert joined("Menu closed", "Main") == "Menu closed. Main"
    assert joined("Use the arrows, then Enter.", "Main menu") == (
        "Use the arrows, then Enter. Main menu"
    )
    assert joined("Ready?", "", "Go") == "Ready? Go"
