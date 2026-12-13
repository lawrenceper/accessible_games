"""Tests for the caption view, all headless."""

import pygame
import pytest

from soundstage_games import App, Footsteps, Menu
from soundstage_games.captions import (
    CAPTION_LIMIT,
    HEADER_COLOUR,
    SOUND_COLOUR,
    SPEECH_COLOUR,
    Caption,
    Captions,
    wrap,
)


def make_app(**options):
    game = App("Test Game", headless=True, **options)
    game.sounds.register(
        "drip", lambda synth, seed: synth.tone(600, 0.3), caption="Water drips"
    )
    game.sounds.register("hum", lambda synth, seed: synth.tone(200, 0.3))
    return game


@pytest.fixture
def app():
    game = make_app(captions=True)
    game.start()
    yield game
    game.shutdown()


def colours_on_screen():
    surface = pygame.display.get_surface()
    width, height = surface.get_size()
    return {
        tuple(surface.get_at((x, y)))[:3]
        for x in range(0, width, 2)
        for y in range(0, height, 2)
    }


def test_spoken_lines_become_captions(app):
    app.speaker.speak("Hello there")
    assert app.captions.lines[-1] == Caption("Hello there")


def test_muted_speech_is_still_captioned(app):
    app.speaker.set_muted(True)
    app.speaker.speak("Quiet now")
    assert app.captions.lines[-1].text == "Quiet now"


def test_a_sound_with_a_caption_shows_in_brackets(app):
    app.sounds.play("drip")
    assert app.captions.lines[-1].shown == "[Water drips]"


def test_sounds_without_captions_or_on_the_ui_bus_are_left_out(app):
    app.sounds.play("hum")
    app.sounds.play("ui.menu.move")
    assert not any(line.sound for line in app.captions.lines)


def test_play_can_skip_the_caption(app):
    app.sounds.play("drip", caption=False)
    assert app.captions.lines == []


def test_positional_sounds_are_captioned(app):
    from soundstage_games import Listener

    app.sounds.play_at("drip", Listener(), 0, 3)
    assert app.captions.lines[-1].shown == "[Water drips]"


def test_sound_captions_can_be_turned_off(app):
    app.captions.sound_captions = False
    app.sounds.play("drip")
    app.speaker.speak("Still here")
    assert [line.text for line in app.captions.lines] == ["Still here"]


def test_footsteps_caption_only_when_something_changes(app):
    steps = Footsteps(app.sounds, "grass")
    steps.walk(0.5)
    for _ in range(4):
        steps.update(0.5)
    steps.run(0.3)
    for _ in range(3):
        steps.update(0.3)
    steps.set_surface("wood")
    steps.update(0.3)
    steps.stop()
    steps.walk(0.5)
    steps.update(0.01)
    steps.land()
    assert [line.text for line in app.captions.lines] == [
        "Walking on grass",
        "Running on grass",
        "Running on wood",
        "Walking on wood",
        "Landing on wood",
    ]


def test_old_captions_are_dropped_past_the_limit():
    captions = Captions()
    for number in range(CAPTION_LIMIT + 5):
        captions.add_speech(f"line {number}")
    assert len(captions.lines) == CAPTION_LIMIT
    assert captions.lines[0].text == "line 5"


def test_the_header_names_the_screen_and_focused_item(app):
    menu = Menu("Options")
    menu.add_item("Volume")
    menu.add_item("Speed")
    app.push(menu)
    app.press("down")
    assert app.caption_header() == "Options: Speed"


def test_captions_are_off_by_default(monkeypatch):
    monkeypatch.delenv("SOUNDSTAGE_CAPTIONS", raising=False)
    assert not make_app().captions.visible


def test_the_environment_variable_turns_captions_on(monkeypatch):
    monkeypatch.setenv("SOUNDSTAGE_CAPTIONS", "1")
    assert make_app().captions.visible


def test_captions_are_collected_while_hidden():
    game = make_app(captions=False)
    game.start()
    try:
        game.speaker.speak("Behind the curtain")
        assert game.captions.lines[-1].text == "Behind the curtain"
    finally:
        game.shutdown()


# ---------- drawing ----------


def test_a_hidden_view_leaves_the_window_black():
    game = make_app(captions=False)
    game.start()
    try:
        game.speaker.speak("Nobody can see this")
        game.step(0.01)
        assert colours_on_screen() == {(0, 0, 0)}
    finally:
        game.shutdown()


def test_the_window_shows_speech_sounds_and_the_header(app):
    menu = Menu("Main")
    menu.add_item("Start")
    app.push(menu)
    app.sounds.play("drip")
    app.step(0.01)
    colours = colours_on_screen()
    assert SPEECH_COLOUR in colours
    assert SOUND_COLOUR in colours
    assert HEADER_COLOUR in colours


def test_hiding_the_view_blanks_the_window(app):
    app.speaker.speak("Now you see me")
    app.step(0.01)
    app.captions.hide()
    app.step(0.01)
    assert colours_on_screen() == {(0, 0, 0)}


def test_the_window_is_only_drawn_again_when_something_changes(app, monkeypatch):
    app.step(0.01)
    paints = []
    real_paint = app._paint
    monkeypatch.setattr(app, "_paint", lambda: paints.append(1) or real_paint())
    for _ in range(10):
        app.step(0.01)
    assert paints == []
    app.speaker.speak("Something new")
    app.step(0.01)
    app.step(0.01)
    assert paints == [1]


def test_long_lines_wrap_between_words():
    pygame.font.init()
    font = pygame.font.Font(None, 40)
    text = "a very long sentence that cannot possibly fit on one narrow row"
    rows = wrap(text, font, 200)
    assert len(rows) > 1
    assert " ".join(rows) == text
    assert all(font.size(row)[0] <= 200 for row in rows if " " in row)
