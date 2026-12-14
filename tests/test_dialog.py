"""Tests for Dialog and its controls: Button, Checkbox, ComboBox and Slider,
all headless."""

import sys

import pytest

from soundstage_games import (
    App,
    Button,
    Checkbox,
    ComboBox,
    Dialog,
    Menu,
    Slider,
)

# The main shortcut modifier: Command on macOS, Control elsewhere.
PRIMARY = {"command": True} if sys.platform == "darwin" else {"control": True}


@pytest.fixture
def app():
    game = App("Test Game", headless=True)
    game.start()
    yield game
    game.shutdown()


def sounds(app):
    return list(app.mixer.history)


@pytest.fixture
def pressed():
    """A list that buttons append (name, values) to when pressed."""
    return []


@pytest.fixture
def main(app):
    menu = Menu("Main")
    menu.add_item("Play")
    app.push(menu)
    return menu


@pytest.fixture
def dialog(app, main, pressed):
    box = Dialog(
        "Options",
        message="Set things up.",
        on_ok=lambda values: pressed.append(("OK", values)),
        on_cancel=lambda values: pressed.append(("Cancel", values)),
    )
    box.add(Checkbox("Music", checked=True))
    box.add(ComboBox("Difficulty", ["Easy", "Normal", "Hard"], selected=1))
    box.add(Slider("Volume", 0, 100, 10, value=70))
    app.push(box)
    app.mixer.history.clear()
    return box


# ---------- opening and moving ----------


def test_opening_plays_a_sound_and_says_title_message_and_first_control(app, main):
    box = Dialog("Options", message="Set things up.")
    box.add(Checkbox("Music"))
    app.mixer.history.clear()
    app.push(box)
    assert sounds(app) == ["ui.dialog.open"]
    assert app.speaker.last == (
        "Options dialog. Set things up. Music. Checkbox. Unchecked. One of three"
    )


def test_tab_moves_forward_and_wraps(app, dialog):
    app.press("tab")
    assert app.speaker.last == "Difficulty. Combo box. Normal. Two of five"
    for _ in range(4):
        app.press("tab")
    assert dialog.focused.name == "Music"
    assert sounds(app) == ["ui.focus.move"] * 4 + ["ui.menu.wrap"]


def test_shift_tab_moves_back_and_wraps(app, dialog):
    app.press("tab", shift=True)
    assert app.speaker.last == "Cancel. Button. Five of five"
    assert sounds(app) == ["ui.menu.wrap"]


def test_holding_tab_speaks_only_where_it_lands(app, dialog):
    app.hold("tab")
    spoken = len(app.speaker.history)
    app.step(1.0)
    app.step(0.25)
    assert len(app.speaker.history) == spoken
    # The press and two repeats: Difficulty, Volume, then OK.
    assert dialog.focused.name == "OK"
    app.release("tab")
    assert app.speaker.last == "OK. Button. Four of five"


def test_a_control_hint_comes_after_a_pause(app, dialog):
    app.step(0.5)
    app.step(0.5)
    assert app.speaker.last == "Press Space to check or uncheck."


def test_tabbing_away_cancels_the_hint(app, dialog):
    app.press("tab")
    app.step(5.0)
    assert "Press Space to check or uncheck." not in app.speaker.history


def test_focus_name_is_the_focused_control(app, dialog):
    app.press("tab")
    assert dialog.focus_name == "Difficulty"


def test_only_controls_can_be_added(app):
    with pytest.raises(TypeError):
        Dialog("Bad").add(Menu("Not a control"))


# ---------- checkbox ----------


def test_space_toggles_a_checkbox(app, dialog):
    app.press("space")
    assert app.speaker.last == "Unchecked"
    assert sounds(app) == ["ui.checkbox.unchecked"]
    app.press("space")
    assert app.speaker.last == "Checked"
    assert dialog.values["Music"] is True


def test_checkbox_on_change_gets_the_checkbox(app, main):
    changes = []
    box = Dialog("Box")
    box.add(Checkbox("Music", on_change=lambda c: changes.append(c.value)))
    app.push(box)
    app.press("space")
    assert changes == [True]


# ---------- combo box ----------


def test_combo_box_moves_and_speaks_the_choice(app, dialog):
    app.press("tab")
    app.mixer.history.clear()
    app.press("down")
    assert app.speaker.last == "Hard"
    assert dialog.values["Difficulty"] == "Hard"
    app.press("down")
    assert app.speaker.last == "Easy"
    assert sounds(app) == ["ui.combo.change", "ui.menu.wrap"]


def test_combo_box_home_end_and_letters(app, dialog):
    app.press("tab")
    app.press("end")
    assert app.speaker.last == "Hard"
    app.press("home")
    assert app.speaker.last == "Easy"
    app.press("n")
    assert app.speaker.last == "Normal"
    app.mixer.history.clear()
    app.press("z")
    assert sounds(app) == ["ui.nothing"]


def test_holding_down_on_a_combo_box_speaks_on_release(app, main):
    box = Dialog("Box")
    combo = box.add(ComboBox("Letter", list("ABCDEFG")))
    app.push(box)
    app.hold("down")
    spoken = len(app.speaker.history)
    app.step(1.0)
    app.step(0.25)
    # The press and two repeats: B, C, then D.
    assert combo.value == "D"
    assert len(app.speaker.history) == spoken
    app.release("down")
    assert app.speaker.last == "D"


def test_combo_box_needs_options(app):
    with pytest.raises(ValueError):
        ComboBox("Empty", [])
    with pytest.raises(ValueError):
        ComboBox("Bad", ["a"], selected=3)


# ---------- slider ----------


@pytest.fixture
def slider(app, dialog):
    app.press("tab")
    app.press("tab")
    app.mixer.history.clear()
    return dialog.focused


def test_slider_reads_as_a_percentage(slider):
    assert slider.descriptive_value == "seventy percent"


def test_slider_can_add_its_real_value():
    rate = Slider("Rate", 0.5, 2.0, 0.25, value=1.25, show_value=True)
    assert rate.descriptive_value == "fifty percent, one point two five"


def test_arrows_move_one_step(app, slider):
    app.press("right")
    assert app.speaker.last == "Eighty percent"
    app.press("up")
    app.press("left")
    app.press("down")
    assert slider.value == 70
    assert sounds(app) == ["ui.slider.tick"] * 4


def test_page_keys_move_five_steps(app, slider):
    app.press("page down")
    assert slider.value == 20
    app.press("page up")
    assert slider.value == 70


def test_primary_up_and_down_move_five_steps(app, slider):
    app.press("down", **PRIMARY)
    assert slider.value == 20


def test_home_and_end_jump_to_the_ends(app, slider):
    app.press("end")
    assert app.speaker.last == "One hundred percent"
    app.press("home")
    assert app.speaker.last == "Zero percent"
    app.press("right", **PRIMARY)
    assert slider.value == 100
    app.press("left", **PRIMARY)
    assert slider.value == 0


def test_moving_past_the_end_bonks_and_says_the_value(app, slider):
    app.press("end")
    app.mixer.history.clear()
    app.press("right")
    assert sounds(app) == ["ui.edge"]
    assert app.speaker.last == "One hundred percent"


def test_big_steps_stop_at_the_end(app, slider):
    app.press("page up")
    assert slider.value == 100


def test_the_maximum_is_reachable_off_the_step_grid(app, main):
    box = Dialog("Box")
    speed = box.add(Slider("Speed", 0, 100, 30, value=90))
    app.push(box)
    app.press("right")
    assert speed.value == 100
    app.press("left")
    assert speed.value == 90


def test_the_tick_pitch_follows_the_value(app, slider):
    pitches = app.sounds.variant_count("ui.slider.tick")
    slider.set_value(0)
    assert slider.pitch == 0
    slider.set_value(100)
    assert slider.pitch == pitches - 1
    slider.set_value(50)
    assert slider.pitch == (pitches - 1) // 2


def test_holding_an_arrow_ticks_quietly_and_speaks_on_release(app, slider):
    app.hold("right")
    spoken = len(app.speaker.history)
    app.step(1.0)
    app.step(0.25)
    assert slider.value == 100
    assert len(app.speaker.history) == spoken
    assert sounds(app) == ["ui.slider.tick"] * 3
    app.release("right")
    assert app.speaker.last == "One hundred percent"


def test_slider_on_change_gets_the_slider(app, main):
    changes = []
    box = Dialog("Box")
    box.add(Slider("Volume", 0, 10, 1, on_change=lambda s: changes.append(s.value)))
    app.push(box)
    app.press("right")
    assert changes == [1]


def test_slider_with_decimal_steps(app, main):
    box = Dialog("Box")
    rate = box.add(Slider("Rate", 0.5, 2.0, 0.1, value=1.0))
    app.push(box)
    app.press("right")
    assert rate.value == 1.1


# ---------- buttons ----------


def test_buttons_get_every_value_by_name(app, dialog, pressed):
    for _ in range(3):
        app.press("tab")
    app.press("enter")
    assert pressed == [("OK", {"Music": True, "Difficulty": "Normal", "Volume": 70})]


def test_a_closing_button_closes_quietly_then_announces_underneath(
    app, dialog, main, pressed
):
    for _ in range(3):
        app.press("tab")
    app.mixer.history.clear()
    app.press("space")
    assert app.top is main
    assert sounds(app) == ["ui.dialog.close"]
    assert app.speaker.last == "Play. Menu item. One of one"
    assert "Dialog closed" not in " ".join(app.speaker.history)


def test_a_button_that_opens_a_screen_lets_it_speak(app, main):
    game = Menu("Game")
    game.add_item("Roll")
    box = Dialog("Start")
    box.add(Button("Go", lambda values: app.push(game)))
    app.push(box)
    app.press("enter")
    assert app.top is game
    assert app.speaker.last == "Game menu. Roll. Menu item. One of one"
    assert "Play. Menu item. One of one" not in app.speaker.history[-2:]


def test_a_button_can_keep_the_dialog_open(app, main, pressed):
    box = Dialog("Voice")
    box.add(Button("Test voice", lambda v: pressed.append("test"), closes=False))
    app.push(box)
    app.mixer.history.clear()
    app.press("enter")
    assert app.top is box
    assert pressed == ["test"]
    assert sounds(app) == ["ui.button.press"]


def test_enter_on_a_checkbox_presses_the_default_button(app, dialog, pressed):
    app.press("enter")
    assert pressed[0][0] == "OK"


def test_enter_with_no_default_button_does_nothing(app, main):
    box = Dialog("Box", ok=False, cancel=False)
    box.add(Checkbox("Music"))
    app.push(box)
    app.mixer.history.clear()
    app.press("enter")
    assert app.top is box
    assert sounds(app) == ["ui.nothing"]


# ---------- escape ----------


def test_escape_says_dialog_closed_and_presses_cancel(app, dialog, main, pressed):
    app.press("escape")
    assert app.top is main
    assert app.speaker.last == "Dialog closed. Play. Menu item. One of one"
    assert pressed[0][0] == "Cancel"
    assert "ui.dialog.close" in sounds(app)


def test_escape_without_a_cancel_button_just_closes(app, main):
    box = Dialog("Box", ok=False, cancel=False)
    box.add(Checkbox("Music"))
    app.push(box)
    app.press("escape")
    assert app.top is main


def test_a_bottom_dialog_ignores_escape(app):
    box = Dialog("Only")
    box.add(Checkbox("Music"))
    app.push(box)
    app.press("escape")
    assert app.top is box


def test_text_a_button_returns_is_said_with_the_screen_underneath(app, main):
    box = Dialog("Box")
    box.add(Button("Save", lambda values: "Settings saved"))
    app.push(box)
    app.press("enter")
    assert app.speaker.last == "Settings saved. Play. Menu item. One of one"


def test_text_the_cancel_button_returns_comes_after_dialog_closed(app, main):
    box = Dialog("Box")
    box.add(Button("Cancel", lambda values: "Nothing changed", cancel=True))
    app.push(box)
    app.press("escape")
    assert app.speaker.last == (
        "Dialog closed. Nothing changed. Play. Menu item. One of one"
    )


def test_pressing_the_cancel_button_says_dialog_closed_like_escape(app, dialog, main):
    app.press("tab", shift=True)
    app.press("enter")
    assert app.top is main
    assert app.speaker.last == "Dialog closed. Play. Menu item. One of one"


def test_a_cancel_button_that_keeps_the_dialog_open_stays_quiet(app, main):
    box = Dialog("Box")
    box.add(Button("Reset", lambda values: None, closes=False, cancel=True))
    app.push(box)
    app.press("enter")
    assert app.top is box
    assert "Dialog closed" not in app.speaker.last


# ---------- the built-in OK and Cancel buttons ----------


def test_a_new_dialog_has_ok_and_cancel(app):
    box = Dialog("Box")
    assert [control.name for control in box.controls] == ["OK", "Cancel"]
    assert box.ok_button.default
    assert box.cancel_button.cancel


def test_ok_and_cancel_stay_last_in_tab_order(app):
    box = Dialog("Box")
    box.add(Checkbox("Music"))
    box.add(Slider("Volume", 0, 10, 1))
    box.add(Button("Test", closes=False))
    names = [control.name for control in box.controls]
    assert names == ["Music", "Volume", "Test", "OK", "Cancel"]


def test_ok_and_cancel_speak_their_positions(app, main):
    box = Dialog("Box")
    box.add(Checkbox("Music"))
    app.push(box)
    app.press("tab")
    assert app.speaker.last == "OK. Button. Two of three"
    app.press("tab")
    assert app.speaker.last == "Cancel. Button. Three of three"


def test_leaving_out_both_buttons_leaves_the_dialog_empty(app):
    box = Dialog("Box", ok=False, cancel=False)
    assert box.controls == ()
    assert box.ok_button is None
    assert box.cancel_button is None


def test_a_dialog_with_only_its_buttons_opens_on_ok(app, main):
    box = Dialog("Sure", message="Start a new game?")
    app.push(box)
    assert app.speaker.last == ("Sure dialog. Start a new game? OK. Button. One of two")


def test_enter_on_a_control_presses_ok(app, main):
    saved = []
    box = Dialog("Box", on_ok=lambda values: saved.append(values))
    box.add(Checkbox("Music", checked=True))
    app.push(box)
    app.press("enter")
    assert saved == [{"Music": True}]
    assert app.top is main


def test_ok_returns_text_said_with_the_screen_underneath(app, main):
    box = Dialog("Box", on_ok=lambda values: "Settings saved")
    box.add(Checkbox("Music"))
    app.push(box)
    app.press("enter")
    assert app.speaker.last == "Settings saved. Play. Menu item. One of one"


def test_ok_with_no_function_just_closes(app, main):
    box = Dialog("Box")
    box.add(Checkbox("Music"))
    app.push(box)
    app.press("enter")
    assert app.top is main
    assert app.speaker.last == "Play. Menu item. One of one"


def test_the_built_in_cancel_says_dialog_closed(app, main):
    cancelled = []
    box = Dialog("Box", on_cancel=lambda values: cancelled.append(values))
    box.add(Checkbox("Music"))
    app.push(box)
    app.press("tab", shift=True)
    app.press("space")
    assert cancelled == [{"Music": False}]
    assert app.speaker.last == "Dialog closed. Play. Menu item. One of one"


def test_escape_calls_the_built_in_cancel(app, main):
    cancelled = []
    box = Dialog("Box", on_cancel=lambda values: cancelled.append("yes"))
    app.push(box)
    app.press("escape")
    assert cancelled == ["yes"]
    assert app.top is main


def test_ok_and_cancel_are_not_in_the_values(app):
    box = Dialog("Box")
    box.add(Checkbox("Music"))
    assert box.values == {"Music": False}



def test_a_yes_or_no_dialog_can_leave_out_ok(app, main):
    answers = []
    box = Dialog("Quit", message="Are you sure?", ok=False)
    box.add(Button("Yes", lambda values: answers.append("yes"), default=True))
    app.push(box)
    assert [control.name for control in box.controls] == ["Yes", "Cancel"]
    assert box.ok_button is None
    assert app.speaker.last == (
        "Quit dialog. Are you sure? Yes. Button. One of two"
    )


def test_the_games_own_default_button_beats_the_built_in_ok(app, main):
    rolled = []
    box = Dialog("Dice")
    box.add(Checkbox("Lucky"))
    box.add(Button("Roll", lambda values: rolled.append(values), default=True))
    app.push(box)
    app.press("enter")
    assert rolled == [{"Lucky": False}]


def test_the_games_own_cancel_button_beats_the_built_in_cancel(app, main):
    said = []
    box = Dialog("Box")
    box.add(Button("Never mind", lambda values: said.append("mine"), cancel=True))
    app.push(box)
    app.press("escape")
    assert said == ["mine"]


def test_a_dialog_can_leave_out_cancel(app, main):
    box = Dialog("Notice", message="Saved.", cancel=False)
    assert [control.name for control in box.controls] == ["OK"]
    app.push(box)
    app.press("escape")
    assert app.top is main
