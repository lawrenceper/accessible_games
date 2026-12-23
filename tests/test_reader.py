"""Tests for the TextReader and HelpReader, all headless."""

import sys

import pytest

from soundstage_games import App, Block, HelpReader, Line, Menu, TextReader
from soundstage_games.reader import lines_from_blocks, split_sentences

PRIMARY = {"command": True} if sys.platform == "darwin" else {"control": True}

DOC = [
    Block("Welcome", 1),
    Block("This is a game. You walk around."),
    Block("Keys", 2),
    Block("Arrows move you. Space jumps!"),
    Block("Scoring", 2),
    Block("Points add up. Or do they?"),
    Block("Credits", 1),
    Block("Made with Soundstage."),
]


@pytest.fixture
def app():
    game = App("Test Game", headless=True)
    game.start()
    yield game
    game.shutdown()


@pytest.fixture
def menu(app):
    main = Menu("Main")
    main.add_item("Play")
    app.push(main)
    return main


@pytest.fixture
def help_window(app, menu):
    window = HelpReader("How to play", DOC)
    app.push(window)
    return window


def heard(app):
    return app.speaker.history[-1]


def edges(app):
    return app.mixer.history.count("ui.edge")


# ---------- splitting ----------


def test_split_sentences_on_full_stops_and_marks():
    assert split_sentences("One. Two? Three!") == ["One.", "Two?", "Three!"]


def test_split_sentences_ignores_line_wrapping():
    assert split_sentences("One long\nsentence here.") == ["One long sentence here."]


def test_split_keeps_quote_with_lowercase_follow_on():
    assert split_sentences('"Run!" she said. Then.') == ['"Run!" she said.', "Then."]


def test_split_keeps_closing_quote_with_its_sentence():
    assert split_sentences('He said "go." Then left.') == [
        'He said "go."',
        "Then left.",
    ]


def test_split_blank_text_gives_nothing():
    assert split_sentences("   \n ") == []


def test_lines_keep_headings_whole_and_number_paragraphs():
    lines = lines_from_blocks([Block("Top. Part", 1), Block("A. B.")])
    assert lines == [Line("Top. Part", 0, 1), Line("A.", 1), Line("B.", 1)]


def test_lines_skip_blank_blocks():
    assert lines_from_blocks([Block(""), Block("  ", 2), Block("Hi.")]) == [
        Line("Hi.", 2)
    ]


def test_heading_spoken_text_first():
    assert Line("Keys", 0, 2).spoken == "Keys, heading level two"


# ---------- opening and closing ----------


def test_opening_says_opened_title_and_first_line(app, help_window):
    assert heard(app) == "Help window opened. How to play. Welcome, heading level one"


def test_escape_closes_and_says_so(app, help_window):
    app.press("escape")
    assert app.top is not help_window
    assert heard(app).startswith("Help window closed. Play")


def test_coming_back_does_not_say_opened_again(app, help_window):
    other = Menu("Other")
    other.add_item("Thing")
    app.push(other)
    app.press("escape")
    assert app.top is help_window
    assert "Help window opened" not in heard(app)
    assert "Welcome" in heard(app)


def test_empty_document_says_blank(app, menu):
    app.push(HelpReader("Nothing", []))
    assert heard(app).endswith("Nothing. Blank")


# ---------- lines ----------


def test_down_reads_next_sentence(app, help_window):
    app.press("down")
    assert heard(app) == "This is a game."
    app.press("down")
    assert heard(app) == "You walk around."


def test_up_at_top_bonks_and_says_top(app, help_window):
    app.press("up")
    assert edges(app) == 1
    assert heard(app) == "Top of document"


def test_down_at_bottom_bonks(app, help_window):
    app.press("end")
    app.press("down")
    assert edges(app) == 1
    assert heard(app) == "Bottom of document"
    assert help_window.reader.position == len(help_window.reader.lines) - 1


def test_home_and_end(app, help_window):
    app.press("end")
    assert heard(app) == "Made with Soundstage."
    app.press("home")
    assert heard(app) == "Welcome, heading level one"


def test_home_at_top_bonks(app, help_window):
    app.press("home")
    assert edges(app) == 1
    assert heard(app) == "Top of document"


def test_command_left_and_right_go_to_start_and_end(app, help_window):
    app.press("right", command=True)
    assert heard(app) == "Made with Soundstage."
    app.press("left", command=True)
    assert heard(app) == "Welcome, heading level one"


# ---------- paragraphs ----------


def test_primary_down_reads_whole_next_paragraph(app, help_window):
    app.press("down", **PRIMARY)
    assert heard(app) == "This is a game. You walk around."
    assert help_window.reader.current.text == "This is a game."


def test_primary_up_goes_to_start_of_this_paragraph_first(app, help_window):
    app.press("down")
    app.press("down")
    app.press("up", **PRIMARY)
    assert help_window.reader.current.text == "This is a game."
    app.press("up", **PRIMARY)
    assert heard(app) == "Welcome, heading level one"


def test_primary_down_on_last_paragraph_bonks(app, help_window):
    app.press("end")
    app.press("down", **PRIMARY)
    assert edges(app) == 1
    assert heard(app) == "Bottom of document"


# ---------- headings ----------


def test_h_jumps_to_next_heading(app, help_window):
    app.press("h")
    assert heard(app) == "Keys, heading level two"
    app.press("h")
    assert heard(app) == "Scoring, heading level two"


def test_shift_h_jumps_back(app, help_window):
    app.press("end")
    app.press("h", shift=True)
    assert heard(app) == "Credits, heading level one"


def test_number_jumps_to_level(app, help_window):
    app.press("1")
    assert heard(app) == "Credits, heading level one"
    app.press("2", shift=True)
    assert heard(app) == "Scoring, heading level two"


def test_no_next_heading_bonks_and_says_so(app, help_window):
    app.press("end")
    app.press("h")
    assert edges(app) == 1
    assert heard(app) == "No next heading"


def test_no_heading_at_level_names_the_level(app, help_window):
    app.press("3")
    assert heard(app) == "No next heading at level three"
    app.press("2", shift=True)
    assert heard(app) == "No previous heading at level two"


def test_seven_is_not_a_heading_key(app, help_window):
    before = list(app.speaker.history)
    app.press("7")
    assert app.speaker.history == before


# ---------- reading everything ----------


def test_space_reads_everything_from_here(app, help_window):
    app.press("h")
    app.press("space")
    rest = [line.spoken for line in help_window.reader.lines[3:]]
    assert app.speaker.history[-len(rest) :] == rest


def test_reader_follows_along_while_reading(app, help_window):
    app.speaker.hold_speech = True
    app.press("space")
    assert help_window.reader.position == 0
    app.speaker.finish()
    app.speaker.finish()
    assert help_window.reader.position == 2
    assert app.speaker.history[-1] == "You walk around."


def fake_clock(window):
    """Give the reader a clock the test moves by hand, starting at 100."""
    now = [100.0]
    window.reader.clock = lambda: now[0]
    return now


def test_space_again_stops_and_stays_put(app, help_window):
    now = fake_clock(help_window)
    app.speaker.hold_speech = True
    app.press("space")
    app.speaker.finish()
    now[0] += 3
    app.press("space")
    assert not app.speaker.busy
    assert help_window.reader.position == 1
    assert help_window.reader.reading is False


def test_control_stops_reading_and_stays_put(app, help_window):
    app.speaker.hold_speech = True
    app.press("space")
    app.speaker.finish()
    app.press("control")
    assert not app.speaker.waiting
    assert help_window.reader.position == 1


def test_arrow_while_reading_stops_and_moves(app, help_window):
    app.speaker.hold_speech = True
    app.press("space")
    app.speaker.finish()
    app.press("down")
    assert help_window.reader.reading is False
    assert heard(app) == "You walk around."
    assert not app.speaker.waiting


def test_space_on_empty_document_bonks(app, menu):
    app.push(HelpReader("Nothing", []))
    app.press("space")
    assert edges(app) == 1


# ---------- where am I and captions ----------


def test_f2_says_title_section_and_line(app, help_window):
    app.press("h")
    app.press("down")
    app.press("f2")
    assert heard(app) == "How to play. Keys. Line five of eleven"


def test_f2_on_empty_document(app, menu):
    app.push(HelpReader("Nothing", []))
    app.press("f2")
    assert heard(app) == "Nothing. Blank"


def test_focus_name_is_current_line(app, help_window):
    app.press("down")
    assert help_window.focus_name == "This is a game."


# ---------- the reader on its own ----------


def test_text_reader_moves_without_a_screen():
    reader = TextReader(lines_from_blocks(DOC))
    assert reader.next_heading(2) == 3
    reader.position = 3
    assert reader.previous_heading() == 0
    assert reader.next_paragraph() == 4
    assert reader.section().text == "Keys"


def test_empty_text_reader_goes_nowhere():
    reader = TextReader([])
    assert reader.current is None
    assert reader.next_line() is None
    assert reader.previous_line() is None
    assert reader.next_paragraph() is None
    assert reader.previous_paragraph() is None
    assert reader.section() is None


def test_end_at_bottom_says_bottom(app, help_window):
    app.press("end")
    app.press("end")
    assert heard(app) == "Bottom of document"


def test_primary_up_at_top_says_top(app, help_window):
    app.press("up", **PRIMARY)
    assert heard(app) == "Top of document"


def test_empty_document_arrows_say_top_and_bottom(app, menu):
    app.push(HelpReader("Nothing", []))
    app.press("down")
    assert heard(app) == "Bottom of document"
    app.press("up")
    assert heard(app) == "Top of document"


# ---------- loading Markdown files through help.py ----------


def write(tmp_path, text, name="help.md"):
    path = tmp_path / name
    path.write_bytes(text.encode("utf-8"))
    return path


def test_from_file_reads_headings_and_paragraphs(app, menu, tmp_path):
    path = write(
        tmp_path, "# Rules\n\nWin the game. Have fun.\n\n## More\n\nThe end.\n"
    )
    app.push(HelpReader.from_file("Rules", path))
    spoken = [line.spoken for line in app.top.reader.lines]
    assert spoken == [
        "Rules, heading level one",
        "Win the game.",
        "Have fun.",
        "More, heading level two",
        "The end.",
    ]


def test_from_file_joins_wrapped_lines_into_sentences(app, menu, tmp_path):
    path = write(tmp_path, "You are a keeper on a\nstormy night. Stay up.\n")
    app.push(HelpReader.from_file("Story", path))
    assert [line.text for line in app.top.reader.lines] == [
        "You are a keeper on a stormy night.",
        "Stay up.",
    ]


def test_from_file_heading_right_after_text(app, menu, tmp_path):
    path = write(tmp_path, "Intro text.\n## Keys\nArrows move.")
    app.push(HelpReader.from_file("Help", path))
    assert [line.spoken for line in app.top.reader.lines] == [
        "Intro text.",
        "Keys, heading level two",
        "Arrows move.",
    ]


def test_from_file_windows_line_endings(app, menu, tmp_path):
    path = write(tmp_path, "# Title\r\n\r\nOne.\r\nTwo.\r\n")
    app.push(HelpReader.from_file("Help", path))
    assert [line.text for line in app.top.reader.lines] == ["Title", "One.", "Two."]


def test_from_file_keeps_accents(app, menu, tmp_path):
    path = write(tmp_path, "Café au lait. Très bien.")
    app.push(HelpReader.from_file("Help", path))
    assert app.top.reader.lines[0].text == "Café au lait."


def test_from_file_accepts_a_string_path(app, menu, tmp_path):
    path = write(tmp_path, "Hello.")
    app.push(HelpReader.from_file("Help", str(path)))
    assert heard(app).endswith("Hello.")


def test_from_file_empty_file_says_blank(app, menu, tmp_path):
    path = write(tmp_path, "")
    app.push(HelpReader.from_file("Help", path))
    assert heard(app).endswith("Help. Blank")


def test_from_file_rejects_other_files(tmp_path):
    path = write(tmp_path, "Hello.", name="help.txt")
    with pytest.raises(ValueError):
        HelpReader.from_file("Help", path)


def test_from_file_rejects_missing_file(tmp_path):
    with pytest.raises(ValueError):
        HelpReader.from_file("Help", tmp_path / "nope.md")


def test_help_demo_reads_its_markdown_file(app, menu):
    from pathlib import Path

    demo = Path(__file__).resolve().parent.parent / "examples" / "help_demo.md"
    app.push(HelpReader.from_file("How to play", demo))
    assert heard(app) == (
        "Help window opened. How to play. How to play, heading level one"
    )
    app.press("3")
    assert heard(app) == "Hints, heading level three"


# ---------- the start sound and the grace time ----------


def test_space_plays_the_start_sound(app, help_window):
    app.press("space")
    assert app.mixer.history[-1] == "ui.reader.start"


def test_space_in_the_grace_time_is_ignored(app, help_window):
    now = fake_clock(help_window)
    app.speaker.hold_speech = True
    app.press("space")
    now[0] += 0.5
    app.press("space")
    assert help_window.reader.reading
    assert app.speaker.busy
    assert "ui.reader.stop" not in app.mixer.history


def test_space_just_before_the_grace_ends_is_ignored(app, help_window):
    now = fake_clock(help_window)
    app.speaker.hold_speech = True
    app.press("space")
    now[0] += 1.99
    app.press("space")
    assert help_window.reader.reading


def test_space_after_the_grace_stops_with_the_stop_sound(app, help_window):
    now = fake_clock(help_window)
    app.speaker.hold_speech = True
    app.press("space")
    now[0] += 2.0
    app.press("space")
    assert not help_window.reader.reading
    assert not app.speaker.busy
    assert app.mixer.history[-1] == "ui.reader.stop"


def test_control_stops_reading_even_in_the_grace_time(app, help_window):
    fake_clock(help_window)
    app.speaker.hold_speech = True
    app.press("space")
    app.press("control")
    assert not app.speaker.busy


def test_arrow_stops_reading_even_in_the_grace_time(app, help_window):
    fake_clock(help_window)
    app.speaker.hold_speech = True
    app.press("space")
    app.press("down")
    assert not help_window.reader.reading
    assert heard(app) == "This is a game."


def test_space_after_reading_finished_starts_again(app, help_window):
    now = fake_clock(help_window)
    app.press("space")
    now[0] += 0.5
    app.press("space")
    assert app.mixer.history.count("ui.reader.start") == 2


def test_grace_starts_over_with_each_new_reading(app, help_window):
    now = fake_clock(help_window)
    app.speaker.hold_speech = True
    app.press("space")
    now[0] += 3
    app.press("space")
    app.press("space")
    now[0] += 1
    app.press("space")
    assert help_window.reader.reading
    assert app.mixer.history.count("ui.reader.start") == 2
