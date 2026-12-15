"""Tests for the Mixer, run headless on SDL's dummy audio driver."""

import math
import wave

import numpy as np
import pygame
import pytest

from soundstage_games import App
from soundstage_games.mixer import (
    BUSES,
    DEFAULT_GLIDE,
    HISTORY_LIMIT,
    Glide,
    Mixer,
    pan_volumes,
    resample,
    to_stereo_int16,
)


@pytest.fixture
def app():
    game = App("Mixer Test", headless=True)
    game.start()
    yield game
    game.shutdown()


@pytest.fixture
def mixer(app):
    return app.mixer


def long_tone(app, seconds=2.0):
    return app.synth.finish(app.synth.tone(440, seconds), 0.5)


def sound_array(mixer, name):
    return pygame.sndarray.array(mixer._sounds[name][0])


# ---------- panning ----------


def test_centre_pan_keeps_equal_power():
    left, right = pan_volumes(0.0)
    assert left == pytest.approx(right)
    assert left**2 + right**2 == pytest.approx(1.0)


def test_hard_pans():
    assert pan_volumes(-1.0) == pytest.approx((1.0, 0.0))
    assert pan_volumes(1.0) == pytest.approx((0.0, 1.0))


def test_pan_and_volume_are_clamped():
    assert pan_volumes(5.0, 3.0) == pytest.approx((0.0, 1.0))
    assert pan_volumes(0.0, -1.0) == (0.0, 0.0)


def test_total_power_is_even_across_the_pan():
    for pan in np.linspace(-1, 1, 21):
        left, right = pan_volumes(pan, 0.5)
        assert math.hypot(left, right) == pytest.approx(0.5)


# ---------- converting arrays ----------


def test_mono_float_becomes_stereo_int16():
    pcm = to_stereo_int16(np.array([0.0, 0.5, -1.0]), 44100, 44100)
    assert pcm.dtype == np.int16
    assert pcm.shape == (3, 2)
    assert list(pcm[:, 0]) == [0, 16384, -32768]
    assert np.array_equal(pcm[:, 0], pcm[:, 1])


def test_int16_passes_through():
    original = np.array([[100, -200], [3000, -4000]], dtype=np.int16)
    assert np.array_equal(to_stereo_int16(original, 44100, 44100), original)


def test_one_column_counts_as_mono():
    pcm = to_stereo_int16(np.array([[0.5], [0.25]]), 44100, 44100)
    assert pcm.shape == (2, 2)


def test_floats_past_full_volume_are_clipped():
    pcm = to_stereo_int16(np.array([2.0, -2.0]), 44100, 44100)
    assert list(pcm[:, 0]) == [32767, -32768]


def test_three_channels_are_refused():
    with pytest.raises(ValueError):
        to_stereo_int16(np.zeros((10, 3)), 44100, 44100)


def test_resampling_keeps_the_length_in_seconds():
    one_second = np.zeros((22050, 2))
    assert len(resample(one_second, 22050, 44100)) == 44100
    assert len(resample(np.zeros((48000, 2)), 48000, 44100)) == 44100


def test_resampling_keeps_the_pitch():
    rate = 22050
    t = np.arange(rate) / rate
    up = resample(np.sin(2 * np.pi * 300 * t), rate, 44100)
    middle = up[4410:-4410]
    crossings = np.sum((middle[:-1] < 0) & (middle[1:] >= 0))
    assert crossings == pytest.approx(300 * 0.8, abs=2)


# ---------- loading and playing ----------


def test_app_starts_the_mixer_at_its_sample_rate(mixer):
    assert mixer.enabled
    assert pygame.mixer.get_init() == (44100, -16, 2)


def test_app_synth_matches_the_mixer():
    game = App("Rate Test", headless=True, sample_rate=22050)
    try:
        game.start()
        assert game.synth.sample_rate == 22050
        assert pygame.mixer.get_init()[0] == 22050
    finally:
        game.shutdown()


def test_play_logs_the_name(app, mixer):
    mixer.load("blip", long_tone(app, 0.05))
    mixer.play("blip", bus="ui")
    assert mixer.history == ["blip"]
    assert mixer.last == "blip"


def test_history_is_capped(app, mixer):
    mixer.load("blip", long_tone(app, 0.01))
    for _ in range(HISTORY_LIMIT + 10):
        mixer.play("blip")
    assert len(mixer.history) == HISTORY_LIMIT


def test_playing_an_unknown_sound_is_an_error(mixer):
    with pytest.raises(KeyError):
        mixer.play("nothing")


def test_unknown_bus_is_an_error(app, mixer):
    mixer.load("blip", long_tone(app, 0.05))
    with pytest.raises(ValueError):
        mixer.play("blip", bus="speech")
    with pytest.raises(ValueError):
        mixer.set_bus_volume("speech", 0.5)


def test_sounds_loaded_before_start_are_ready_after():
    game = App("Early Load", headless=True)
    try:
        game.mixer.load("early", game.synth.tone(440, 0.5))
        game.start()
        assert game.mixer.play("early").is_playing
    finally:
        game.shutdown()


def test_handle_plays_and_stops(app, mixer):
    mixer.load("tone", long_tone(app))
    handle = mixer.play("tone")
    assert handle.is_playing
    handle.stop()
    assert not handle.is_playing


def test_handle_volume_and_pan_set_the_levels(app, mixer):
    mixer.load("tone", long_tone(app))
    handle = mixer.play("tone", volume=0.5, pan=-1.0)
    assert handle.levels == pytest.approx((0.5, 0.0))
    handle.pan = 1.0
    handle.volume = 0.8
    assert handle.pan == 1.0 and handle.volume == 0.8
    app.step(DEFAULT_GLIDE)
    assert handle.levels == pytest.approx((0.0, 0.8))
    handle.pan = 7.0
    assert handle.pan == 1.0


def test_bus_volume_changes_playing_sounds(app, mixer):
    mixer.load("tone", long_tone(app))
    music = mixer.play("tone", bus="music")
    effect = mixer.play("tone", bus="effects")
    mixer.set_bus_volume("music", 0.25)
    assert mixer.bus_volume("music") == 0.25
    app.step(DEFAULT_GLIDE)
    assert music.levels[0] == pytest.approx(0.25 * 0.7071, abs=0.001)
    assert effect.levels[0] == pytest.approx(0.7071, abs=0.001)


# ---------- glides ----------


def test_glide_arrives_on_time():
    glide = Glide(0.0)
    glide.set(1.0, 0.1)
    glide.step(0.05)
    assert glide.value == pytest.approx(0.5)
    assert glide.moving
    glide.step(0.05)
    assert glide.value == 1.0
    assert not glide.moving


def test_glide_does_not_overshoot():
    glide = Glide(1.0)
    glide.set(0.0, 0.1)
    glide.step(5.0)
    assert glide.value == 0.0


def test_glide_restarts_from_where_it_is():
    glide = Glide(0.0)
    glide.set(1.0, 0.1)
    glide.step(0.05)
    glide.set(0.0, 0.1)
    glide.step(0.05)
    assert glide.value == pytest.approx(0.25)
    glide.step(0.05)
    assert glide.value == 0.0


def test_glide_of_zero_jumps():
    glide = Glide(0.0)
    glide.set(0.7, 0)
    assert glide.value == 0.7


def test_pan_slides_instead_of_jumping(app, mixer):
    mixer.load("tone", long_tone(app))
    handle = mixer.play("tone", pan=-1.0)
    handle.pan = 1.0
    assert handle.pan == 1.0
    assert handle.levels == pytest.approx((1.0, 0.0))
    app.step(DEFAULT_GLIDE / 2)
    assert handle.levels == pytest.approx(pan_volumes(0.0))
    app.step(DEFAULT_GLIDE / 2)
    assert handle.levels == pytest.approx((0.0, 1.0))


def test_volume_slides_instead_of_jumping(app, mixer):
    mixer.load("tone", long_tone(app))
    handle = mixer.play("tone", volume=1.0)
    handle.volume = 0.0
    app.step(DEFAULT_GLIDE / 2)
    assert handle.levels == pytest.approx(pan_volumes(0.0, 0.5))
    app.step(DEFAULT_GLIDE)
    assert handle.levels == pytest.approx((0.0, 0.0))


def test_handle_can_ask_for_its_own_glide(app, mixer):
    mixer.load("tone", long_tone(app))
    handle = mixer.play("tone", pan=-1.0)
    handle.set_pan(1.0, glide=0)
    assert handle.levels == pytest.approx((0.0, 1.0))
    handle.set_volume(0.0, glide=1.0)
    app.step(0.5)
    assert handle.levels == pytest.approx((0.0, 0.5))


def test_bus_volume_slides(app, mixer):
    mixer.load("tone", long_tone(app))
    handle = mixer.play("tone", bus="ambience", pan=1.0)
    mixer.set_bus_volume("ambience", 0.0)
    assert mixer.bus_volume("ambience") == 0.0
    assert handle.levels == pytest.approx((0.0, 1.0))
    app.step(DEFAULT_GLIDE / 2)
    assert handle.levels == pytest.approx((0.0, 0.5))
    app.step(DEFAULT_GLIDE / 2)
    assert handle.levels == pytest.approx((0.0, 0.0))


def test_bus_glide_of_zero_jumps(app, mixer):
    mixer.load("tone", long_tone(app))
    handle = mixer.play("tone", bus="music", pan=1.0)
    mixer.set_bus_volume("music", 0.5, glide=0)
    assert handle.levels == pytest.approx((0.0, 0.5))


def test_new_sound_starts_at_its_levels(app, mixer):
    mixer.load("tone", long_tone(app))
    handle = mixer.play("tone", volume=0.4, pan=1.0)
    assert handle.levels == pytest.approx((0.0, 0.4))


def test_every_bus_exists(mixer):
    # Footsteps start at their setting's default, 70 percent.
    for bus in BUSES:
        assert mixer.bus_volume(bus) == (0.7 if bus == "footsteps" else 1.0)


def test_looping_sound_keeps_playing(app, mixer):
    mixer.load("short", long_tone(app, 0.05))
    handle = mixer.play("short", loop=True)
    pygame.time.wait(200)
    assert handle.loop
    assert handle.is_playing
    handle.stop()


def test_stop_all(app, mixer):
    mixer.load("tone", long_tone(app))
    handles = [mixer.play("tone") for _ in range(3)]
    mixer.stop_all()
    assert not any(h.is_playing for h in handles)


def test_fade_out_stops_later(app, mixer):
    mixer.load("tone", long_tone(app))
    handle = mixer.play("tone")
    handle.stop(fade_out=0.05)
    pygame.time.wait(300)
    assert not handle.is_playing


def test_reused_channel_does_not_fool_an_old_handle(app, mixer):
    mixer.load("one", long_tone(app))
    mixer.load("two", long_tone(app))
    first = mixer.play("one")
    channel = first._channel
    channel.play(mixer._sounds["two"][0])
    assert not first.is_playing


def test_array_sounds_are_resampled(app, mixer):
    half_second_at_22k = np.zeros(11025, dtype=np.float32)
    mixer.load("slow", half_second_at_22k, sample_rate=22050)
    assert len(sound_array(mixer, "slow")) == 22050


def test_wav_files_load_and_play(app, mixer, tmp_path):
    path = tmp_path / "click.wav"
    with wave.open(str(path), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(22050)
        file.writeframes((np.ones(2205) * 1000).astype(np.int16).tobytes())
    mixer.load("click", path)
    assert len(sound_array(mixer, "click")) == 4410
    assert mixer.play("click").is_playing


def test_variants_share_one_name(app, mixer):
    quiet = np.zeros(4410)
    loud = np.ones(4410) * 0.5
    mixer.load("step", [quiet, loud])
    assert mixer.variant_count("step") == 2
    handle = mixer.play("step", variant=1)
    assert handle.is_playing
    assert handle.name == "step"
    assert mixer.history[-1] == "step"
    assert sound_array(mixer, "step").max() == 0
    assert pygame.sndarray.array(mixer._sounds["step"][1]).max() > 0


def test_plain_sounds_have_one_variant(app, mixer):
    mixer.load("tone", long_tone(app))
    assert mixer.variant_count("tone") == 1


def test_missing_variant_is_an_error(app, mixer):
    mixer.load("tone", long_tone(app))
    with pytest.raises(IndexError):
        mixer.play("tone", variant=1)


def test_empty_variant_list_is_an_error(mixer):
    with pytest.raises(ValueError):
        mixer.load("nothing", [])


def test_without_a_sound_device_play_is_quiet_but_logged():
    mixer = Mixer()
    mixer.load("blip", np.zeros(100))
    handle = mixer.play("blip")
    assert not handle.is_playing
    handle.volume = 0.5
    handle.pan = 0.3
    mixer.update(DEFAULT_GLIDE)
    handle.stop()
    assert mixer.history == ["blip"]


def test_stop_buses_stops_only_those_buses(app, mixer):
    mixer.load("hum", long_tone(app))
    effect = mixer.play("hum", bus="effects", loop=True)
    music = mixer.play("hum", bus="music", loop=True)
    menu = mixer.play("hum", bus="ui", loop=True)
    mixer.stop_buses(("effects", "music"))
    assert not effect.is_playing
    assert not music.is_playing
    assert menu.is_playing
    menu.stop()
