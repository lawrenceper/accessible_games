"""Tests for the GameArea and its pause menu, all headless."""

import pytest

from soundstage_games import App, GameArea, Menu, SoundTutorial


@pytest.fixture
def app():
    game = App("Test Game", headless=True)
    game.sounds.register(
        "drip",
        lambda synth, seed: synth.tone(600, 2.0) * 0.3,
        caption="Water drips",
        description="A drip somewhere in the cave.",
    )
    game.start()
    yield game
    game.shutdown()


@pytest.fixture
def keys():
    return []


@pytest.fixture
def area(app, keys):
    main = Menu("Main")
    main.add_item("Start", lambda item: None)
    app.push(main)
    game = GameArea(
        "Cave",
        on_key=lambda event: keys.append(event.key),
        on_key_up=lambda key: keys.append(f"{key} up"),
    )
    app.push(game)
    return game


def test_opening_says_the_title(app, area):
    assert app.speaker.last == "Cave"


def test_keys_go_to_the_game(app, area, keys):
    app.press("up")
    app.press("space")
    assert keys == ["up", "up up", "space", "space up"]


def test_is_held_follows_the_keyboard(app, area):
    app.hold("left")
    assert area.is_held("left")
    app.release("left")
    assert not area.is_held("left")


def test_held_keys_repeat_to_the_game(app, area, keys):
    app.hold("right")
    app.step(1.3)
    app.release("right")
    assert keys.count("right") >= 2


def test_update_runs_every_frame(app):
    ticks = []
    app.push(GameArea("Clock", on_update=ticks.append))
    app.step(0.5)
    app.step(0.25)
    assert ticks == [0.5, 0.25]


def test_escape_opens_the_pause_menu(app, area):
    app.press("escape")
    assert app.top.title == "Pause"
    assert app.speaker.last == "Pause menu. Resume. Menu item. One of three"


def test_the_game_stops_updating_while_paused(app):
    ticks = []
    game = GameArea("Clock", on_update=ticks.append)
    app.push(game)
    app.press("escape")
    app.step(1.0)
    assert ticks == []
    assert game.paused


def test_resume_carries_on_and_says_the_title(app, area):
    app.press("escape")
    app.press("enter")
    assert app.top is area
    assert not area.paused
    assert app.speaker.last == "Cave"


def test_escape_twice_quits_to_the_main_menu(app, area):
    app.press("escape")
    app.press("escape")
    assert app.top.title == "Main"
    assert app.speaker.last == "Start. Menu item. One of one"


def test_quit_item_leaves_the_game(app, area):
    app.press("escape")
    app.press("end")
    assert app.speaker.last.startswith("Quit to main menu")
    app.press("enter")
    assert app.top.title == "Main"


def test_a_game_on_its_own_says_quit_game(app):
    app.screens.clear()
    app.push(GameArea("Solo"))
    app.press("escape")
    app.press("end")
    assert app.speaker.last.startswith("Quit game")


def test_left_arrow_does_not_resume_from_the_pause_menu(app, area):
    app.press("escape")
    app.press("left")
    assert app.top.title == "Pause"


def test_game_pause_items_come_between_resume_and_settings(app, area):
    saved = []
    area.add_pause_item("Save game", lambda item: saved.append(True))
    app.press("escape")
    names = [item.name for item in app.top.items]
    assert names == ["Resume", "Save game", "Settings", "Quit to main menu"]
    app.press("down")
    app.press("enter")
    assert saved == [True]


def test_pause_items_survive_pausing_twice(app, area):
    area.add_pause_item("Save game")
    app.press("escape")
    app.press("enter")
    app.press("escape")
    assert [item.name for item in app.top.items][1] == "Save game"


def test_escape_exit_leaves_at_once(app):
    main = Menu("Main")
    main.add_item("Start")
    app.push(main)
    app.push(GameArea("Quick", escape="exit"))
    app.press("escape")
    assert app.top is main


def test_escape_game_goes_to_the_game(app, keys):
    app.push(
        GameArea("Mine", on_key=lambda event: keys.append(event.key), escape="game")
    )
    app.press("escape")
    assert keys == ["escape"]
    assert app.top.title == "Mine"


def test_an_unknown_escape_choice_is_refused():
    with pytest.raises(ValueError):
        GameArea("Oops", escape="sometimes")


def test_game_timers_wait_while_paused(app, area):
    rang = []
    area.after(0.5, lambda: rang.append(True))
    app.press("escape")
    app.step(2.0)
    assert rang == []
    app.press("enter")
    app.step(0.6)
    assert rang == [True]


def test_game_sounds_pause_with_the_game(app, area):
    sound = area.play_at("drip", 0, 3, loop=True)
    app.press("escape")
    assert sound.bright.paused
    app.press("enter")
    assert not sound.bright.paused
    sound.stop()


def test_quitting_stops_the_games_sounds_and_footsteps(app, area):
    sound = area.play_at("drip", 0, 3, loop=True)
    steps = area.footsteps("grass")
    steps.walk()
    app.press("escape")
    app.press("escape")
    assert not sound.is_playing
    assert not steps.moving


def test_quitting_stops_sounds_the_game_played_on_its_own(app, area):
    engine = app.sounds.play("drip", loop=True)
    app.press("escape")
    assert engine.paused
    app.press("escape")
    assert not engine.is_playing


def test_choosing_quit_stops_sounds_the_game_played_on_its_own(app, area):
    engine = app.sounds.play("drip", loop=True)
    app.press("escape")
    app.press("end")
    app.press("enter")
    assert app.top.title == "Main"
    assert not engine.is_playing


def test_resume_carries_on_sounds_the_game_played_on_its_own(app, area):
    engine = app.sounds.play("drip", loop=True)
    app.press("escape")
    app.press("enter")
    assert engine.is_playing
    assert not engine.paused
    engine.stop()


def test_a_ui_sound_is_never_paused_or_stopped_by_the_game(app, area):
    chime = app.sounds.play("ui.menu.move", loop=True)
    app.press("escape")
    app.press("escape")
    assert chime.is_playing
    assert not chime.paused
    chime.stop()


def test_positional_sounds_follow_the_listener(app, area):
    sound = area.play_at("drip", 0, 5, loop=True)
    area.listener.turn(90)
    app.step(0.3)
    assert sound.bright.pan == pytest.approx(-1)
    sound.stop()


def test_footsteps_keep_time_and_pause_with_the_game(app, area):
    steps = area.footsteps("wood")
    steps.walk(0.5)
    app.step(0.01)
    assert app.mixer.history.count("footstep.walk.wood") == 1
    app.press("escape")
    app.step(2.0)
    assert app.mixer.history.count("footstep.walk.wood") == 1


# ---------- the sound tutorial ----------


def test_sound_tutorial_lists_captions_and_plays_on_enter(app):
    tutorial = SoundTutorial()
    app.push(tutorial)
    assert (
        app.speaker.last == "Learn game sounds menu. Water drips. Menu item. One of one"
    )
    app.mixer.history.clear()
    app.press("enter")
    assert app.mixer.history == ["drip"]


def test_sound_tutorial_hint_is_the_description(app):
    app.push(SoundTutorial())
    app.step(1.0)
    assert app.speaker.last == "A drip somewhere in the cave."


def test_sound_tutorial_can_include_interface_sounds(app):
    app.push(SoundTutorial(include_interface=True))
    names = [item.sound_name for item in app.top.items]
    assert "drip" in names and "ui.menu.move" in names


def test_sound_tutorial_lists_footsteps_the_game_uses(app):
    area = GameArea("Field")
    app.push(area)
    area.footsteps("snow")
    app.push(SoundTutorial())
    captions = [item.name for item in app.top.items]
    assert "Walking on snow" in captions


# ---------- keys and pausing ----------


def test_a_key_released_while_paused_comes_up_on_resume(app, area, keys):
    app.hold("up")
    app.press("escape")
    app.release("up")
    assert "up up" not in keys
    app.press("enter")
    assert keys[-1] == "up up"


def test_a_key_still_held_after_resume_does_not_come_up(app, area, keys):
    app.hold("up")
    app.press("escape")
    app.press("enter")
    assert "up up" not in keys
    app.release("up")
    assert keys[-1] == "up up"


def test_the_resume_enter_never_reaches_the_game(app, area, keys):
    app.press("escape")
    app.press("enter")
    assert keys == []


def test_escape_that_pauses_never_comes_up_to_the_game(app, area, keys):
    app.hold("escape")
    app.press("enter")
    app.release("escape")
    assert keys == []
