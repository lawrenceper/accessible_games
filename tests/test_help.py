"""Tests for help.py, the Markdown parser behind HelpReader.from_file."""

import pytest

from soundstage_games.help import HelpDocument, count_number_signs


def write(tmp_path, text, name="help.md"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def parse(tmp_path, text):
    return HelpDocument(write(tmp_path, text)).content


# count_number_signs


def test_plain_line_has_no_heading():
    assert count_number_signs("Just words") == ("Just words", 0)


@pytest.mark.parametrize("level", range(1, 7))
def test_heading_levels(level):
    assert count_number_signs("#" * level + " Controls") == ("Controls", level)


def test_tab_after_number_sign_is_a_heading():
    assert count_number_signs("#\tControls") == ("Controls", 1)


def test_seven_number_signs_is_a_paragraph():
    assert count_number_signs("####### Seven") == ("Seven", 0)


def test_spaces_only_line_is_blank():
    assert count_number_signs("   ") == ("", 0)


def test_bare_number_sign_is_blank():
    assert count_number_signs("#") == ("", 0)


def test_number_signs_and_spaces_are_blank():
    assert count_number_signs("##  ") == ("", 0)


def test_number_sign_at_the_end_is_not_a_heading():
    assert count_number_signs("Player #1") == ("Player #1", 0)


def test_heading_text_is_stripped():
    assert count_number_signs("##   Spaced out   ") == ("Spaced out", 2)


def test_blank_line_stays_blank():
    assert count_number_signs("") == ("", 0)


def test_number_sign_in_the_middle_is_not_a_heading():
    assert count_number_signs("Press # to pause") == ("Press # to pause", 0)


def test_number_sign_without_a_space_is_not_a_heading():
    assert count_number_signs("#5 is great") == ("#5 is great", 0)


# Opening files


def test_missing_file_raises(tmp_path):
    with pytest.raises(ValueError):
        HelpDocument(tmp_path / "nowhere.md")


def test_folder_raises(tmp_path):
    folder = tmp_path / "folder.md"
    folder.mkdir()
    with pytest.raises(ValueError):
        HelpDocument(folder)


def test_wrong_suffix_raises(tmp_path):
    with pytest.raises(ValueError):
        HelpDocument(write(tmp_path, "# Hi", name="help.txt"))


def test_error_names_the_path(tmp_path):
    path = tmp_path / "nowhere.md"
    with pytest.raises(ValueError, match="nowhere.md"):
        HelpDocument(path)


def test_upper_case_suffix_is_fine(tmp_path):
    document = HelpDocument(write(tmp_path, "# Hi", name="HELP.MD"))
    assert document.content == [("Hi", 1)]


def test_keeps_its_path(tmp_path):
    path = write(tmp_path, "Hello.")
    assert HelpDocument(path).path == path


# Paragraphs and headings


def test_empty_file_has_no_content(tmp_path):
    assert parse(tmp_path, "") == []


def test_only_blank_lines_has_no_content(tmp_path):
    assert parse(tmp_path, "\n\n\n") == []


def test_one_line_paragraph(tmp_path):
    assert parse(tmp_path, "Hello there.") == [("Hello there.", 0)]


def test_wrapped_lines_join_into_one_paragraph(tmp_path):
    text = "Steer the beam\nwith the arrow keys."
    assert parse(tmp_path, text) == [("Steer the beam with the arrow keys.", 0)]


def test_blank_line_splits_paragraphs(tmp_path):
    assert parse(tmp_path, "One.\n\nTwo.") == [("One.", 0), ("Two.", 0)]


def test_many_blank_lines_split_only_once(tmp_path):
    assert parse(tmp_path, "One.\n\n\n\nTwo.") == [("One.", 0), ("Two.", 0)]


def test_whitespace_only_line_splits_paragraphs(tmp_path):
    assert parse(tmp_path, "One.\n   \nTwo.") == [("One.", 0), ("Two.", 0)]


def test_heading_ends_a_paragraph(tmp_path):
    text = "Intro.\n## Controls\nArrows move."
    assert parse(tmp_path, text) == [
        ("Intro.", 0),
        ("Controls", 2),
        ("Arrows move.", 0),
    ]


def test_headings_back_to_back(tmp_path):
    assert parse(tmp_path, "# One\n## Two") == [("One", 1), ("Two", 2)]


def test_last_paragraph_without_newline_is_kept(tmp_path):
    assert parse(tmp_path, "# Title\nThe end.") == [("Title", 1), ("The end.", 0)]


def test_indented_line_is_trimmed(tmp_path):
    assert parse(tmp_path, "   Indented.") == [("Indented.", 0)]


def test_windows_line_endings(tmp_path):
    text = "# Title\r\nOne\r\ntwo.\r\n\r\nThree."
    assert parse(tmp_path, text) == [("Title", 1), ("One two.", 0), ("Three.", 0)]


def test_unicode_text(tmp_path):
    assert parse(tmp_path, "# Café\nNaïve résumé.") == [
        ("Café", 1),
        ("Naïve résumé.", 0),
    ]


def test_whole_document(tmp_path):
    text = (
        "# How to play\n"
        "\n"
        "Guide ships past\n"
        "the rocks.\n"
        "\n"
        "## Controls\n"
        "Left and Right turn the beam.\n"
        "\n"
        "### Hints\n"
        "Listen for bells.\n"
    )
    assert parse(tmp_path, text) == [
        ("How to play", 1),
        ("Guide ships past the rocks.", 0),
        ("Controls", 2),
        ("Left and Right turn the beam.", 0),
        ("Hints", 3),
        ("Listen for bells.", 0),
    ]


def test_demo_help_file_parses():
    from pathlib import Path

    path = Path(__file__).parent.parent / "examples" / "help_demo.md"
    content = HelpDocument(path).content
    assert content[0] == ("How to play", 1)
    assert any(heading == 2 for _, heading in content)
