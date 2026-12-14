"""Tests for TextBox, including password mode and the clipboard, all headless."""

import sys

import pytest

from soundstage_games import App, Dialog, Menu, TextBox
from soundstage_games.controls import spoken_character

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


def type_text(app, text):
    for character in text:
        key = "space" if character == " " else character.lower()
        app.press(key, text=character, shift=character.isupper())


@pytest.fixture
def main(app):
    menu = Menu("Main")
    menu.add_item("Play")
    app.push(menu)
    return menu


def open_box(app, box, saved=None):
    """Push a dialog holding box, and return the dialog."""
    dialog = Dialog(
        "Box", on_ok=lambda values: saved.append(values) if saved is not None else None
    )
    dialog.add(box)
    app.push(dialog)
    app.mixer.history.clear()
    return dialog


@pytest.fixture
def box(app, main):
    text_box = TextBox("Name")
    open_box(app, text_box)
    return text_box


@pytest.fixture
def secret(app, main):
    text_box = TextBox("Password", password=True)
    open_box(app, text_box)
    return text_box


# ---------- speaking ----------


def test_an_empty_box_says_blank(app, main):
    open_box(app, TextBox("Name"))
    assert app.speaker.history[-1].endswith("Name. Edit box. Blank. One of three")


def test_a_box_with_text_says_it(app, main):
    open_box(app, TextBox("Name", text="Sam"))
    assert "Name. Edit box. Sam. One of three" in app.speaker.history[-1]


def test_a_password_box_says_how_many_characters(app, main):
    open_box(app, TextBox("Password", text="hunter2", password=True))
    assert "Password. Password edit box. Seven characters" in app.speaker.history[-1]
    assert "hunter2" not in " ".join(app.speaker.history)


def test_one_password_character_is_singular():
    assert TextBox("Pin", text="7", password=True).descriptive_value == (
        "one character"
    )


def test_punctuation_gets_spoken_names():
    assert spoken_character(" ") == "space"
    assert spoken_character("?") == "question mark"
    assert spoken_character("a") == "a"


# ---------- typing ----------


def test_typing_adds_and_echoes_characters(app, box):
    type_text(app, "Hi")
    assert box.text == "Hi"
    assert app.speaker.history[-2:] == ["H", "i"]
    assert sounds(app) == ["ui.text.type", "ui.text.type"]


def test_space_plays_its_own_sound_and_says_space(app, box):
    type_text(app, "a b")
    assert box.text == "a b"
    assert sounds(app)[1] == "ui.text.space"
    assert "space" in app.speaker.history


def test_word_echo_says_each_word_as_it_ends(app, main):
    box = TextBox("Message", echo_words=True)
    open_box(app, box)
    type_text(app, "hello there.")
    assert "hello" in app.speaker.history
    assert app.speaker.last == "there"


def test_typing_in_the_middle_inserts_at_the_cursor(app, box):
    type_text(app, "ac")
    app.press("left")
    type_text(app, "b")
    assert box.text == "abc"
    assert box.cursor == 2


def test_typing_stops_at_max_length(app, main):
    box = TextBox("Code", max_length=3)
    open_box(app, box)
    type_text(app, "abcd")
    assert box.text == "abc"
    assert sounds(app)[-1] == "ui.edge"


def test_control_letters_dont_type(app, box):
    app.press("b", text="b", control=True)
    assert box.text == ""


def test_on_change_hears_every_change(app, main):
    changes = []
    box = TextBox("Name", on_change=lambda b: changes.append(b.text))
    open_box(app, box)
    type_text(app, "ab")
    app.press("backspace")
    assert changes == ["a", "ab", "a"]


# ---------- deleting ----------


def test_backspace_deletes_and_says_the_character(app, box):
    type_text(app, "cat")
    app.mixer.history.clear()
    app.press("backspace")
    assert box.text == "ca"
    assert app.speaker.last == "t"
    assert sounds(app) == ["ui.text.backspace"]


def test_backspace_at_the_start_bonks(app, box):
    app.press("backspace")
    assert sounds(app) == ["ui.edge"]


def test_delete_removes_the_character_at_the_cursor(app, box):
    type_text(app, "cat")
    app.press("home")
    app.press("delete")
    assert box.text == "at"
    assert app.speaker.last == "c"


def test_delete_at_the_end_bonks(app, box):
    type_text(app, "a")
    app.mixer.history.clear()
    app.press("delete")
    assert sounds(app) == ["ui.edge"]


# ---------- moving ----------


def test_arrows_say_the_character_under_the_cursor(app, box):
    type_text(app, "dog")
    app.press("left")
    assert app.speaker.last == "g"
    app.press("right")
    assert app.speaker.last == "Blank"


def test_home_and_end(app, box):
    type_text(app, "dog")
    app.press("home")
    assert box.cursor == 0
    assert app.speaker.last == "d"
    app.press("end")
    assert box.cursor == 3


def test_primary_left_and_right_jump_to_the_ends(app, box):
    type_text(app, "dog")
    app.press("left", **PRIMARY)
    assert box.cursor == 0
    app.press("right", **PRIMARY)
    assert box.cursor == 3


def test_left_at_the_start_bonks(app, box):
    app.press("left")
    assert sounds(app) == ["ui.edge"]


def test_up_and_down_read_everything(app, box):
    type_text(app, "hello")
    app.press("up")
    assert app.speaker.last == "Hello"
    app.press("down")
    assert app.speaker.last == "Hello"


# ---------- passwords ----------


def test_password_typing_taps_and_never_speaks(app, secret):
    before = len(app.speaker.history)
    type_text(app, "abc")
    assert secret.text == "abc"
    assert sounds(app) == ["ui.text.password"] * 3
    assert len(app.speaker.history) == before


def test_password_backspace_never_names_the_character(app, secret):
    type_text(app, "abc")
    before = len(app.speaker.history)
    app.press("backspace")
    assert len(app.speaker.history) == before
    assert sounds(app)[-1] == "ui.text.backspace"


def test_password_arrows_tap(app, secret):
    type_text(app, "abc")
    app.mixer.history.clear()
    app.press("left")
    assert sounds(app) == ["ui.text.password"]


def test_reading_a_password_counts_characters(app, secret):
    type_text(app, "secret12")
    app.press("up")
    assert app.speaker.last == "Eight characters"


def test_passwords_never_copy(app, secret):
    type_text(app, "abc")
    app.press("a", **PRIMARY)
    app.mixer.history.clear()
    app.press("c", **PRIMARY)
    assert sounds(app) == ["ui.nothing"]
    assert app.paste_text() == ""


# ---------- selecting and the clipboard ----------


def test_select_all_says_the_text(app, box):
    type_text(app, "hi")
    app.press("a", **PRIMARY)
    assert app.speaker.last == "hi, selected"
    assert box.all_selected


def test_typing_replaces_a_selection(app, box):
    type_text(app, "old")
    app.press("a", **PRIMARY)
    type_text(app, "n")
    assert box.text == "n"


def test_backspace_clears_a_selection(app, box):
    type_text(app, "old")
    app.press("a", **PRIMARY)
    app.press("backspace")
    assert box.text == ""
    assert app.speaker.last == "Blank"


def test_moving_drops_the_selection(app, box):
    type_text(app, "old")
    app.press("a", **PRIMARY)
    app.press("left")
    assert not box.all_selected


def test_copy_and_paste(app, box):
    type_text(app, "hi")
    app.press("a", **PRIMARY)
    app.press("c", **PRIMARY)
    assert app.speaker.last == "Copied"
    app.press("end")
    app.press("v", **PRIMARY)
    assert box.text == "hihi"
    assert app.speaker.last == "hi"


def test_copy_without_a_selection_does_nothing(app, box):
    type_text(app, "hi")
    app.mixer.history.clear()
    app.press("c", **PRIMARY)
    assert sounds(app) == ["ui.nothing"]


def test_cut_empties_the_box(app, box):
    type_text(app, "hi")
    app.press("a", **PRIMARY)
    app.press("x", **PRIMARY)
    assert box.text == ""
    assert app.paste_text() == "hi"


def test_paste_keeps_only_the_first_line(app, box):
    app.copy_text("one\ntwo")
    app.press("v", **PRIMARY)
    assert box.text == "one"


def test_paste_stops_at_max_length(app, main):
    box = TextBox("Code", max_length=4)
    open_box(app, box)
    app.copy_text("abcdefg")
    app.press("v", **PRIMARY)
    assert box.text == "abcd"


def test_paste_into_a_password_says_pasted(app, secret):
    app.copy_text("hunter2")
    app.press("v", **PRIMARY)
    assert secret.text == "hunter2"
    assert app.speaker.last == "Pasted"


def test_pasting_nothing_does_nothing(app, box):
    app.press("v", **PRIMARY)
    assert sounds(app) == ["ui.nothing"]


# ---------- in a dialog ----------


def test_enter_presses_ok_with_the_text(app, main):
    saved = []
    box = TextBox("Name")
    open_box(app, box, saved)
    type_text(app, "Sam")
    app.press("enter")
    assert saved == [{"Name": "Sam"}]


def test_tab_still_moves_focus(app, box):
    app.press("tab")
    assert app.top.focused.name == "OK"


def test_bad_lengths_are_refused():
    with pytest.raises(ValueError):
        TextBox("Code", max_length=0)
    with pytest.raises(ValueError):
        TextBox("Code", text="abcdef", max_length=3)
