"""Tests for mono mode, the mixdown half of mono assist."""

import numpy as np
import pygame
import pytest

from soundstage_games import App
from soundstage_games.mixer import HALF_POWER, MONO_FADE, fold
from soundstage_games.positional import Listener


@pytest.fixture
def app():
    game = App("Mono Test", headless=True)
    game.start()
    yield game
    game.shutdown()


@pytest.fixture
def mixer(app):
    return app.mixer


def long_tone(app, seconds=2.0):
    return app.synth.finish(app.synth.tone(440, seconds), 0.5)


def wide_noise(app, seconds=2.0):
    synth = app.synth
    left = synth.noise(seconds, seed=1)
    right = synth.noise(seconds, seed=2)
    return synth.finish(np.column_stack((left, right)), 0.5)


def channels(sound):
    pcm = pygame.sndarray.array(sound)
    return pcm[:, 0], pcm[:, 1]


# ---------- levels ----------


def test_off_by_default_in_the_mixer(mixer):
    assert mixer.mono_mode == "off"


@pytest.mark.parametrize("pan", [-1.0, -0.4, 0.0, 0.7, 1.0])
def test_even_mode_is_even_wherever_it_is_panned(app, mixer, pan):
    mixer.load("tone", long_tone(app))
    mixer.set_mono("even", fade=0)
    handle = mixer.play("tone", volume=0.8, pan=pan)
    left, right = handle.levels
    assert left == pytest.approx(right)
    assert left == pytest.approx(0.8 * HALF_POWER)


def test_depth_mode_is_quieter_at_the_sides(app, mixer):
    mixer.load("tone", long_tone(app))
    mixer.set_mono("depth", fade=0)
    side = mixer.play("tone", pan=1.0)
    middle = mixer.play("tone", pan=0.0)
    assert side.levels == pytest.approx((0.5, 0.5))
    assert middle.levels == pytest.approx((HALF_POWER, HALF_POWER))


def test_switching_modes_changes_playing_sounds(app, mixer):
    mixer.load("tone", long_tone(app))
    handle = mixer.play("tone", pan=-1.0)
    assert handle.levels == pytest.approx((1.0, 0.0))
    mixer.set_mono("even", fade=0)
    assert handle.levels == pytest.approx((HALF_POWER, HALF_POWER))
    mixer.set_mono("off", fade=0)
    assert handle.levels == pytest.approx((1.0, 0.0))


def test_switching_fades_instead_of_jumping(app, mixer):
    mixer.load("tone", long_tone(app))
    handle = mixer.play("tone", pan=-1.0)
    mixer.set_mono("even")
    assert handle.levels == pytest.approx((1.0, 0.0))
    app.step(MONO_FADE / 2)
    left, right = handle.levels
    assert HALF_POWER < left < 1.0
    assert 0.0 < right < HALF_POWER
    app.step(MONO_FADE / 2)
    assert handle.levels == pytest.approx((HALF_POWER, HALF_POWER))


def test_fading_between_even_and_depth(app, mixer):
    mixer.load("tone", long_tone(app))
    mixer.set_mono("even", fade=0)
    handle = mixer.play("tone", pan=1.0)
    mixer.set_mono("depth")
    app.step(MONO_FADE / 2)
    left, right = handle.levels
    assert left == pytest.approx(right)
    assert 0.5 < left < HALF_POWER
    app.step(MONO_FADE / 2)
    assert handle.levels == pytest.approx((0.5, 0.5))


def test_unknown_mode_is_an_error(mixer):
    with pytest.raises(ValueError):
        mixer.set_mono("loud")


def test_bus_volume_still_counts_in_mono(app, mixer):
    mixer.load("tone", long_tone(app))
    mixer.set_mono("even", fade=0)
    mixer.set_bus_volume("effects", 0.5, glide=0)
    handle = mixer.play("tone", pan=1.0)
    assert handle.levels == pytest.approx((0.5 * HALF_POWER, 0.5 * HALF_POWER))


# ---------- folding wide sounds ----------


def test_fold_leaves_sounds_that_are_already_mono():
    pcm = np.zeros((100, 2), dtype=np.int16)
    pcm[:, 0] = pcm[:, 1] = np.arange(100)
    assert fold(pcm) is None


def test_fold_makes_both_ears_the_same_and_keeps_the_peak():
    pcm = np.zeros((100, 2), dtype=np.int16)
    pcm[10, 0] = 20000
    folded = fold(pcm)
    assert np.array_equal(folded[:, 0], folded[:, 1])
    assert np.max(np.abs(folded)) == pytest.approx(20000, abs=1)


def test_wide_sounds_play_folded_in_mono(app, mixer):
    mixer.load("wind", wide_noise(app))
    mixer.set_mono("even")
    handle = mixer.play("wind")
    left, right = channels(handle._sound)
    assert np.array_equal(left, right)


def test_wide_sounds_stay_wide_in_stereo(app, mixer):
    mixer.load("wind", wide_noise(app))
    handle = mixer.play("wind")
    left, right = channels(handle._sound)
    assert not np.array_equal(left, right)


def test_mono_sounds_get_no_folded_copy(app, mixer):
    mixer.load("tone", long_tone(app))
    assert mixer._folded[("tone", False)] == [None]
    mixer.set_mono("even")
    handle = mixer.play("tone")
    assert handle._sound is mixer._sounds["tone"][0]


def test_muffled_copies_are_folded_too(app, mixer):
    mixer.load("wind", wide_noise(app), muffle=True)
    mixer.set_mono("even")
    handle = mixer.play("wind", muffled=True)
    left, right = channels(handle._sound)
    assert np.array_equal(left, right)


def test_looping_wide_sounds_crossfade_to_the_other_copy(app, mixer):
    mixer.load("wind", wide_noise(app))
    handle = mixer.play("wind", loop=True)
    stereo, old_channel = handle._sound, handle._channel
    mixer.set_mono("even")
    assert handle.is_playing
    assert handle._sound is not stereo
    assert handle._channel is not old_channel
    assert old_channel.get_sound() is stereo
    left, right = channels(handle._sound)
    assert np.array_equal(left, right)
    mixer.set_mono("off")
    assert handle.is_playing
    assert handle._sound is stereo
    handle.stop()


def test_switching_at_once_swaps_on_the_same_channel(app, mixer):
    mixer.load("wind", wide_noise(app))
    handle = mixer.play("wind", loop=True)
    channel = handle._channel
    mixer.set_mono("even", fade=0)
    assert handle.is_playing
    assert handle._channel is channel
    handle.stop()


def test_even_and_depth_share_the_folded_copy(app, mixer):
    mixer.load("wind", wide_noise(app))
    handle = mixer.play("wind", loop=True)
    mixer.set_mono("even")
    folded = handle._sound
    mixer.set_mono("depth")
    assert handle._sound is folded
    handle.stop()


def test_short_wide_sounds_finish_as_they_started(app, mixer):
    mixer.load("wind", wide_noise(app))
    handle = mixer.play("wind")
    stereo = handle._sound
    mixer.set_mono("even")
    assert handle._sound is stereo


def test_variants_fold_one_by_one(app, mixer):
    mixer.load("mixed", [long_tone(app), wide_noise(app)])
    folded = mixer._folded[("mixed", False)]
    assert folded[0] is None
    assert folded[1] is not None


# ---------- turning it on ----------


def test_app_can_start_in_a_mono_mode():
    game = App("Mono Test", headless=True, mono_assist="depth")
    assert game.mixer.mono_mode == "depth"


def test_off_by_default(monkeypatch):
    monkeypatch.delenv("SOUNDSTAGE_MONO_ASSIST", raising=False)
    assert App("Mono Test", headless=True).mixer.mono_mode == "off"


@pytest.mark.parametrize("value", ["even", "depth", "Depth"])
def test_the_environment_variable_picks_the_mode(monkeypatch, value):
    monkeypatch.setenv("SOUNDSTAGE_MONO_ASSIST", value)
    assert App("Mono Test", headless=True).mixer.mono_mode == value.lower()


def test_an_unknown_environment_value_is_off(monkeypatch):
    monkeypatch.setenv("SOUNDSTAGE_MONO_ASSIST", "1")
    assert App("Mono Test", headless=True).mixer.mono_mode == "off"


def test_starting_in_mono_does_not_fade_in():
    game = App("Mono Test", headless=True, mono_assist="even")
    game.start()
    game.mixer.load("tone", game.synth.finish(game.synth.tone(440, 1.0), 0.5))
    handle = game.mixer.play("tone", pan=1.0)
    assert handle.levels == pytest.approx((HALF_POWER, HALF_POWER))
    game.shutdown()


def test_positional_sounds_are_mono_too(app, mixer):
    app.sounds.register("wind", lambda synth, seed: wide_noise(app), bus="effects")
    mixer.set_mono("even", fade=0)
    sound = app.sounds.play_at("wind", Listener(), 5, 0)
    left, right = sound.bright.levels
    assert left == pytest.approx(right)
