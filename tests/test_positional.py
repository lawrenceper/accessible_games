"""Tests for positional audio: Listener, place, and play_at."""

import numpy as np
import pytest

from soundstage_games import App, Listener
from soundstage_games.positional import BEHIND_VOLUME, place


@pytest.fixture
def app():
    game = App("Test Game", headless=True)
    game.sounds.register("beep", lambda synth, seed: synth.tone(440, 0.5) * 0.5)
    game.sounds.register("chime", lambda synth, seed: synth.tone(880, 0.5), bus="ui")
    game.start()
    yield game
    game.shutdown()


def test_straight_ahead_is_centre_and_clear():
    spot = place(Listener(0, 0, facing=0), 0, 5)
    assert spot.pan == pytest.approx(0)
    assert spot.behind == pytest.approx(0)


def test_east_is_right_when_facing_north():
    spot = place(Listener(0, 0, facing=0), 5, 0)
    assert spot.pan == pytest.approx(1)
    assert spot.behind == pytest.approx(0)


def test_turning_east_puts_north_on_the_left():
    spot = place(Listener(0, 0, facing=90), 0, 5)
    assert spot.pan == pytest.approx(-1)


def test_directly_behind_is_centre_muffled_and_quieter():
    front = place(Listener(0, 0), 0, 5)
    back = place(Listener(0, 0), 0, -5)
    assert back.pan == pytest.approx(0)
    assert back.behind == pytest.approx(1)
    assert back.volume == pytest.approx(front.volume * BEHIND_VOLUME)


def test_behind_grows_smoothly_past_the_shoulder():
    listener = Listener()
    side = place(listener, 5, 0).behind
    diagonal = place(listener, 5, -5).behind
    back = place(listener, 0, -5).behind
    assert side == pytest.approx(0)
    assert 0 < diagonal < back


def test_closer_is_louder_and_past_hearing_is_silent():
    listener = Listener()
    near = place(listener, 0, 2, hearing_distance=20).volume
    far = place(listener, 0, 15, hearing_distance=20).volume
    gone = place(listener, 0, 25, hearing_distance=20).volume
    assert near > far > 0
    assert gone == 0


def test_volume_fades_out_smoothly_at_the_edge():
    listener = Listener()
    just_inside = place(listener, 0, 19.9, hearing_distance=20).volume
    assert 0 < just_inside < 0.05


def test_on_top_of_the_listener_is_full_and_centred():
    spot = place(Listener(3, 4), 3, 4)
    assert (spot.pan, spot.volume, spot.behind) == (0, 1, 0)


def test_turn_wraps_around_the_compass():
    listener = Listener(facing=350)
    listener.turn(20)
    assert listener.facing == pytest.approx(10)
    listener.turn(-30)
    assert listener.facing == pytest.approx(340)


def test_effects_sounds_get_a_muffled_copy_and_ui_sounds_dont(app):
    assert app.mixer.has_muffled("beep")
    assert not app.mixer.has_muffled("chime")


def test_the_muffled_copy_is_darker():
    from soundstage_games.mixer import muffle

    rate = 44100
    t = np.arange(rate // 10) / rate
    bright = np.sin(2 * np.pi * 5000 * t) + np.sin(2 * np.pi * 200 * t)
    pcm = np.column_stack((bright, bright)) * 10000
    dull = muffle(pcm.astype(np.int16), rate).astype(float)[:, 0]
    spectrum = np.abs(np.fft.rfft(dull))
    freqs = np.fft.rfftfreq(len(dull), 1 / rate)
    high = spectrum[np.argmin(np.abs(freqs - 5000))]
    low = spectrum[np.argmin(np.abs(freqs - 200))]
    assert high < low / 20


def test_play_at_behind_plays_mostly_the_muffled_copy(app):
    sound = app.sounds.play_at("beep", Listener(), 0, -3, loop=True)
    bright_left, bright_right = sound.bright.levels
    muffled_left, muffled_right = sound.muffled.levels
    assert bright_left + bright_right == pytest.approx(0, abs=1e-9)
    assert muffled_left + muffled_right > 0
    sound.stop()


def test_play_at_logs_one_play_in_history(app):
    app.sounds.play_at("beep", Listener(), 0, 3)
    assert app.mixer.history == ["beep"]


def test_moving_a_sound_glides_it_across(app):
    listener = Listener()
    sound = app.sounds.play_at("beep", listener, -5, 0, loop=True)
    assert sound.bright.levels[0] > sound.bright.levels[1]
    sound.move_to(5, 0)
    assert sound.bright.pan == pytest.approx(1)
    app.step(0.2)
    assert sound.bright.levels[1] > sound.bright.levels[0]
    sound.stop()


def test_turning_the_listener_moves_the_sound_after_update(app):
    listener = Listener()
    sound = app.sounds.play_at("beep", listener, 0, 5, loop=True)
    listener.turn(90)
    sound.update(glide=0)
    assert sound.placement.pan == pytest.approx(-1)
    sound.stop()


def test_a_non_positional_sound_still_pans_without_muffling(app):
    sound = app.sounds.play_at("chime", Listener(), 0, -3)
    assert sound.muffled is None
    assert sum(sound.bright.levels) > 0
