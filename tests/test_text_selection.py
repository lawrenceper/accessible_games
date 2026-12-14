"""Tests for moving by word and selecting with Shift in a TextBox, all headless."""

import sys

import pytest

from soundstage_games import App, Dialog, Menu, TextBox
from soundstage_games.keys import KeyEvent

# The main shortcut modifier: Command on macOS, Control elsewhere.
PRIMARY = {"command": True} if sys.platform == "darwin" else {"control": True}
# The move-by-word modifier: Option on macOS, Control elsewhere.
WORD = {"alt": True} if sys.platform == "darwin" else {"control": True}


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


def open_box(app, box):
    dialog = Dialog("Box")
    dialog.add(box)
    app.push(dialog)
    app.mixer.history.clear()
    return box


@pytest.fixture
def box(app, main):
    return open_box(app, TextBox("Message", text="the quick fox"))


def sounds(app):
    return list(app.mixer.history)


# ---------- the word modifier ----------


def test_word_is_option_on_mac_and_control_elsewhere():
    event = KeyEvent("right", **WORD)
    assert event.word
    assert not KeyEvent("right").word


# ---------- moving by word ----------


def test_word_left_goes_to_the_start_of_the_last_word(app, box):
    app.press("left", **WORD)
    assert box.cursor == 10
    assert app.speaker.last == "fox"


def test_word_left_again_goes_to_the_word_before(app, box):
    app.press("left", **WORD)
    app.press("left", **WORD)
    assert box.cursor == 4
    assert app.speaker.last == "quick"


def test_word_left_from_the_middle_of_a_word_goes_to_its_start(app, box):
    box.cursor = 6
    app.press("left", **WORD)
    assert box.cursor == 4


def test_word_right_goes_to_the_next_word(app, box):
    app.press("home")
    app.press("right", **WORD)
    assert box.cursor == 4
    assert app.speaker.last == "quick"


def test_word_right_past_the_last_word_says_blank(app, box):
    box.cursor = 10
    app.press("right", **WORD)
    assert box.cursor == 13
    assert app.speaker.last == "Blank"


def test_word_right_at_the_end_bonks(app, box):
    app.press("right", **WORD)
    assert sounds(app) == ["ui.edge"]
    assert box.cursor == 13


def test_word_left_at_the_start_bonks(app, box):
    app.press("home")
    app.mixer.history.clear()
    app.press("left", **WORD)
    assert sounds(app) == ["ui.edge"]


def test_word_moves_skip_several_spaces(app, main):
    box = open_box(app, TextBox("Gap", text="a   b"))
    app.press("home")
    app.press("right", **WORD)
    assert box.cursor == 4
    assert app.speaker.last == "b"


def test_word_moves_in_a_password_tap(app, main):
    box = open_box(app, TextBox("Code", text="ab cd", password=True))
    before = len(app.speaker.history)
    app.press("left", **WORD)
    assert box.cursor == 3
    assert sounds(app) == ["ui.text.password"]
    assert len(app.speaker.history) == before


def test_option_letters_still_type_on_a_mac(app, main):
    box = open_box(app, TextBox("Name"))
    app.press("e", text="é", alt=True)
    assert box.text == "é"


# ---------- selecting by character ----------


def test_shift_left_selects_a_character(app, box):
    app.press("left", shift=True)
    assert box.selected_text == "x"
    assert app.speaker.last == "x, selected"


def test_shift_left_twice_selects_two(app, box):
    app.press("left", shift=True)
    app.press("left", shift=True)
    assert box.selected_text == "ox"
    assert app.speaker.last == "o, selected"


def test_shift_right_back_unselects(app, box):
    app.press("left", shift=True)
    app.press("left", shift=True)
    app.press("right", shift=True)
    assert box.selected_text == "x"
    assert app.speaker.last == "o, unselected"


def test_selected_spaces_are_named(app, main):
    box = open_box(app, TextBox("Name", text="a b"))
    app.press("left", shift=True)
    app.press("left", shift=True)
    assert box.selected_text == " b"
    assert app.speaker.last == "space, selected"


def test_shift_right_at_the_end_bonks(app, box):
    app.press("right", shift=True)
    assert sounds(app) == ["ui.edge"]
    assert box.selection is None


def test_swinging_past_the_start_says_the_new_selection(app, box):
    box.cursor = 5
    app.press("right", shift=True)
    app.press("home", shift=True)
    assert box.selected_text == "the q"
    assert app.speaker.last == "the q, selected"


# ---------- selecting by word and to the ends ----------


def test_shift_word_left_selects_a_word(app, box):
    app.press("left", shift=True, **WORD)
    assert box.selected_text == "fox"
    assert app.speaker.last == "fox, selected"


def test_shift_word_right_selects_the_word_and_its_space(app, box):
    app.press("home")
    app.press("right", shift=True, **WORD)
    assert box.selected_text == "the "


def test_shift_home_selects_to_the_start(app, box):
    app.press("home", shift=True)
    assert box.all_selected
    assert app.speaker.last == "the quick fox, selected"


def test_shift_end_selects_to_the_end(app, box):
    box.cursor = 4
    app.press("end", shift=True)
    assert box.selected_text == "quick fox"


@pytest.mark.skipif(sys.platform != "darwin", reason="Command Left is macOS only")
def test_shift_command_left_selects_to_the_start(app, box):
    app.press("left", shift=True, command=True)
    assert box.all_selected


def test_shift_up_and_down_select_to_the_ends(app, box):
    box.cursor = 4
    app.press("up", shift=True)
    assert box.selected_text == "the "
    app.press("down", shift=True)
    assert box.selected_text == "quick fox"


def test_a_password_selection_says_how_many(app, main):
    box = open_box(app, TextBox("Code", text="hunter2", password=True))
    app.press("left", shift=True)
    app.press("left", shift=True)
    assert box.selected_text == "r2"
    assert app.speaker.last == "one character, selected"
    assert "hunter2" not in " ".join(app.speaker.history)


# ---------- dropping a selection ----------


def test_left_drops_a_selection_at_its_start(app, box):
    app.press("left", shift=True, **WORD)
    app.press("left")
    assert box.selection is None
    assert box.cursor == 10
    assert app.speaker.last == "f"


def test_right_drops_a_selection_at_its_end(app, box):
    app.press("home", shift=True)
    app.press("right")
    assert box.selection is None
    assert box.cursor == 13


def test_up_drops_the_selection_and_reads_everything(app, box):
    app.press("left", shift=True)
    app.press("up")
    assert box.selection is None
    assert app.speaker.last == "The quick fox"


# ---------- editing a selection ----------


def test_typing_replaces_the_selection(app, box):
    app.press("left", shift=True, **WORD)
    app.press("c", text="c")
    assert box.text == "the quick c"


def test_backspace_deletes_the_selection_and_says_it(app, box):
    app.press("left", shift=True, **WORD)
    app.press("backspace")
    assert box.text == "the quick "
    assert app.speaker.last == "fox"
    assert box.cursor == 10


def test_delete_deletes_the_selection_too(app, box):
    app.press("home")
    app.press("right", shift=True, **WORD)
    app.press("delete")
    assert box.text == "quick fox"


def test_copy_copies_just_the_selection(app, box):
    app.press("left", shift=True, **WORD)
    app.press("c", **PRIMARY)
    assert app.paste_text() == "fox"
    assert app.speaker.last == "Copied"


def test_cut_removes_just_the_selection(app, box):
    app.press("home")
    app.press("right", shift=True, **WORD)
    app.press("x", **PRIMARY)
    assert box.text == "quick fox"
    assert app.paste_text() == "the "


def test_paste_replaces_the_selection(app, box):
    app.copy_text("cat")
    app.press("left", shift=True, **WORD)
    app.press("v", **PRIMARY)
    assert box.text == "the quick cat"


def test_a_selection_counts_as_room_in_a_full_box(app, main):
    box = open_box(app, TextBox("Code", text="abc", max_length=3))
    app.press("left", shift=True)
    app.press("d", text="d")
    assert box.text == "abd"


def test_on_change_hears_a_deleted_selection(app, main):
    changes = []
    box = open_box(
        app, TextBox("Name", text="hi", on_change=lambda b: changes.append(b.text))
    )
    app.press("left", shift=True)
    app.press("backspace")
    assert changes == ["h"]
    assert box.text == "h"


# ---------- deleting by word ----------


def test_word_backspace_deletes_the_last_word(app, box):
    app.press("backspace", **WORD)
    assert box.text == "the quick "
    assert box.cursor == 10
    assert app.speaker.last == "fox"
    assert sounds(app) == ["ui.text.backspace"]


def test_word_backspace_twice_takes_the_space_too(app, box):
    app.press("backspace", **WORD)
    app.press("backspace", **WORD)
    assert box.text == "the "
    assert app.speaker.last == "quick"


def test_word_backspace_from_the_middle_of_a_word(app, box):
    box.cursor = 6
    app.press("backspace", **WORD)
    assert box.text == "the ick fox"
    assert app.speaker.last == "qu"


def test_word_backspace_at_the_start_bonks(app, box):
    app.press("home")
    app.mixer.history.clear()
    app.press("backspace", **WORD)
    assert sounds(app) == ["ui.edge"]
    assert box.text == "the quick fox"


def test_word_delete_deletes_the_next_word_and_its_space(app, box):
    app.press("home")
    app.press("delete", **WORD)
    assert box.text == "quick fox"
    assert box.cursor == 0
    assert app.speaker.last == "the"


def test_word_delete_at_the_end_bonks(app, box):
    app.press("delete", **WORD)
    assert sounds(app) == ["ui.edge"]


def test_word_backspace_deletes_a_selection_instead(app, box):
    app.press("left", shift=True)
    app.press("backspace", **WORD)
    assert box.text == "the quick fo"


def test_word_backspace_down_to_nothing_says_the_word(app, main):
    box = open_box(app, TextBox("Name", text="Sam"))
    app.press("backspace", **WORD)
    assert box.text == ""
    assert app.speaker.last == "Sam"


def test_word_backspace_in_a_password_never_speaks(app, main):
    box = open_box(app, TextBox("Code", text="ab cd", password=True))
    before = len(app.speaker.history)
    app.press("backspace", **WORD)
    assert box.text == "ab "
    assert len(app.speaker.history) == before
    assert sounds(app) == ["ui.text.backspace"]


def test_word_backspace_tells_on_change_once(app, main):
    changes = []
    open_box(
        app,
        TextBox("Name", text="hi there", on_change=lambda b: changes.append(b.text)),
    )
    app.press("backspace", **WORD)
    assert changes == ["hi "]
