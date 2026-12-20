"""Tests for game info: License, ContentNote, the run check and About."""

import pytest

import soundstage_games
from soundstage_games import (
    App,
    ContentNote,
    CustomLicense,
    License,
    MainMenu,
    MissingContentNotesError,
    Screen,
)
from soundstage_games.metadata import (
    check_content_notes,
    check_license,
    describe_notes,
)


class QuitsAtOnce(Screen):
    def update(self, seconds):
        self.app.quit()


def make_app(**kwargs):
    game = App("Night Runner", headless=True, **kwargs)
    return game


@pytest.fixture
def app():
    game = make_app(
        artist="Example Studio",
        copyright="2026 Example Studio",
        license=License.MIT,
        content_notes=[ContentNote.SCARY_SOUNDS, ContentNote.BEING_CHASED],
    )
    game.start()
    yield game
    game.shutdown()


# ---------- License ----------


def test_a_license_has_its_spdx_code():
    assert License.MIT.code == "MIT"
    assert License.GPL_3_ONLY.code == "GPL-3.0-only"
    assert License.APACHE_2.code == "Apache-2.0"


def test_proprietary_uses_the_spdx_licenseref_prefix():
    assert License.PROPRIETARY.code == "LicenseRef-Proprietary"


def test_a_license_speaks_its_friendly_name():
    assert str(License.MIT) == "MIT License"
    assert str(License.CC0) == "Creative Commons Zero 1.0"


def test_every_license_has_a_unique_code_and_name():
    codes = [license.code for license in License]
    names = [license.spoken for license in License]
    assert len(set(codes)) == len(codes)
    assert len(set(names)) == len(names)


def test_check_license_accepts_a_license_or_none():
    assert check_license(License.ISC) is License.ISC
    assert check_license(None) is None


def test_check_license_rejects_text_and_says_how_to_fix_it():
    with pytest.raises(TypeError, match="License.MIT"):
        check_license("MIT")


def test_app_rejects_a_text_license():
    with pytest.raises(TypeError):
        make_app(license="MIT")


# ---------- ContentNote ----------


def test_a_content_note_speaks_in_words():
    assert str(ContentNote.BEING_CHASED) == "being chased"


def test_every_content_note_has_unique_words():
    words = [note.value for note in ContentNote]
    assert len(set(words)) == len(words)


def test_notes_never_look_like_a_formal_rating():
    for note in ContentNote:
        for rating in ("ESRB", "PEGI", "Rated", "18+", "Mature"):
            assert rating not in note.value


def test_check_content_notes_keeps_the_order_given():
    notes = [ContentNote.STRONG_LANGUAGE, ContentNote.SCARY_SOUNDS]
    assert check_content_notes(notes) == tuple(notes)


def test_check_content_notes_drops_repeats():
    notes = [ContentNote.SCARY_SOUNDS, ContentNote.SCARY_SOUNDS]
    assert check_content_notes(notes) == (ContentNote.SCARY_SOUNDS,)


def test_one_note_on_its_own_is_fine():
    assert check_content_notes(ContentNote.GAMBLING_THEMES) == (
        ContentNote.GAMBLING_THEMES,
    )


def test_none_on_purpose_is_an_empty_tuple():
    assert check_content_notes(ContentNote.NONE) == ()
    assert check_content_notes([ContentNote.NONE]) == ()


def test_left_out_stays_none():
    assert check_content_notes(None) is None


def test_an_empty_list_points_to_none_on_purpose():
    with pytest.raises(ValueError, match="ContentNote.NONE"):
        check_content_notes([])


def test_none_cant_be_mixed_with_other_notes():
    with pytest.raises(ValueError):
        check_content_notes([ContentNote.NONE, ContentNote.SCARY_SOUNDS])


def test_text_notes_are_rejected():
    with pytest.raises(TypeError):
        check_content_notes("scary sounds")
    with pytest.raises(TypeError):
        check_content_notes(["scary sounds"])


def test_notes_can_come_from_any_iterable():
    notes = (note for note in [ContentNote.BEING_CHASED])
    assert check_content_notes(notes) == (ContentNote.BEING_CHASED,)


def test_describe_notes_lists_them_in_one_sentence():
    notes = (ContentNote.BEING_CHASED, ContentNote.SAD_THEMES)
    assert describe_notes(notes) == (
        "Content notes: being chased; sad or upsetting themes."
    )


def test_describe_notes_says_none():
    assert describe_notes(()) == "Content notes: none."


def test_describe_notes_adds_the_detail_sentence():
    text = describe_notes((ContentNote.BEING_CHASED,), " A ghost follows you. ")
    assert text == "Content notes: being chased. A ghost follows you."


def test_describe_notes_is_empty_when_left_out():
    assert describe_notes(None) == ""


# ---------- App ----------


def test_app_keeps_its_game_info(app):
    assert app.license is License.MIT
    assert app.content_notes == (ContentNote.SCARY_SOUNDS, ContentNote.BEING_CHASED)
    assert app.allow_recording


def test_app_checks_notes_as_soon_as_its_made():
    with pytest.raises(TypeError):
        make_app(content_notes=["scary"])


def test_run_without_content_notes_raises():
    game = make_app()
    with pytest.raises(MissingContentNotesError) as caught:
        game.run(QuitsAtOnce("Hi"))
    message = str(caught.value)
    assert "Night Runner" in message
    assert "content_notes=ContentNote.NONE" in message


def test_run_without_content_notes_never_opens_the_game():
    game = make_app()
    with pytest.raises(MissingContentNotesError):
        game.run(QuitsAtOnce("Hi"))
    assert game.speaker.history == []
    assert game.mixer is None or game.mixer.history == []


@pytest.mark.filterwarnings("ignore:.*not a MainMenu")
def test_run_with_none_on_purpose_starts():
    game = make_app(content_notes=ContentNote.NONE)
    game.run(QuitsAtOnce("Hi"))
    assert game.speaker.history == ["Hi"]


def test_headless_apps_dont_need_notes_without_run():
    game = make_app()
    game.start()
    game.shutdown()


# ---------- about_text ----------


def test_about_text_says_everything(app):
    assert app.about_text() == (
        "Night Runner. By Example Studio. Copyright 2026 Example Studio. "
        "Game license: MIT License. "
        "Content notes: scary sounds, like screams; being chased. "
        "Made with Soundstage Games, an open-source MIT-licensed game "
        "framework for audio games for the blind."
    )


def test_about_text_leaves_out_what_isnt_given():
    game = make_app(content_notes=ContentNote.NONE)
    assert game.about_text() == (
        "Night Runner. Content notes: none. Made with Soundstage Games, "
        "an open-source MIT-licensed game framework for audio games for "
        "the blind."
    )


def test_about_text_includes_the_detail_sentence():
    game = make_app(
        content_notes=ContentNote.SCARY_SOUNDS,
        content_detail="Thunder cracks now and then.",
    )
    assert "screams. Thunder cracks now and then." in game.about_text()


def test_about_text_says_when_recording_isnt_allowed():
    game = make_app(content_notes=ContentNote.NONE, allow_recording=False)
    assert not game.allow_recording
    assert "This game doesn't allow recording." in game.about_text()


def test_about_text_uses_the_proprietary_name():
    game = make_app(license=License.PROPRIETARY)
    assert "Game license: Proprietary license." in game.about_text()


# ---------- the About item ----------


def test_the_main_menu_has_an_about_item_before_settings(app):
    menu = MainMenu()
    menu.add_item("Start game")
    assert [item.name for item in menu.items] == [
        "Start game",
        "About",
        "Settings",
        "Quit",
    ]


def test_about_speaks_the_game_info(app):
    menu = MainMenu()
    menu.add_item("Start game")
    app.push(menu)
    app.press("down")
    assert menu.focused.name == "About"
    app.press("enter")
    assert app.speaker.last == app.about_text()
    assert app.top is menu


def test_about_has_a_hint(app):
    menu = MainMenu()
    assert "license" in menu.about_item.hint


def test_the_new_names_are_exported():
    names = ("License", "CustomLicense", "ContentNote", "MissingContentNotesError")
    for name in names:
        assert name in soundstage_games.__all__


# ---------- CustomLicense ----------


EUPL = CustomLicense("EUPL-1.2", "European Union Public Licence 1.2")


def test_a_custom_license_keeps_its_code_and_name():
    assert EUPL.code == "EUPL-1.2"
    assert str(EUPL) == "European Union Public Licence 1.2"


def test_check_license_accepts_a_custom_license():
    assert check_license(EUPL) is EUPL


def test_a_custom_license_cant_be_blank():
    with pytest.raises(ValueError):
        CustomLicense("", "Something")
    with pytest.raises(ValueError):
        CustomLicense("LicenseRef-Mine", "   ")


def test_a_custom_license_must_be_text():
    with pytest.raises(TypeError):
        CustomLicense(None, "Something")


def test_a_custom_license_cant_be_changed():
    with pytest.raises(AttributeError):
        EUPL.code = "MIT"


def test_the_error_mentions_custom_license():
    with pytest.raises(TypeError, match="CustomLicense"):
        check_license("EUPL-1.2")


def test_about_text_speaks_a_custom_license():
    game = make_app(license=EUPL, content_notes=ContentNote.NONE)
    assert game.license is EUPL
    assert "Game license: European Union Public Licence 1.2." in game.about_text()


# ---------- the newer notes ----------


def test_the_newer_notes_speak_in_words():
    assert "seizures" in str(ContentNote.FLASHING_LIGHTS)
    assert "advertisements" in str(ContentNote.ADVERTISEMENTS)
    assert "real money" in str(ContentNote.IN_GAME_PURCHASES)


def test_every_note_name_is_in_capitals():
    for note in ContentNote:
        assert note.name == note.name.upper()


def test_check_content_notes_rejects_a_number():
    with pytest.raises(TypeError):
        check_content_notes(3)
