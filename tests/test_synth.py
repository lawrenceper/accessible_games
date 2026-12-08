"""Tests for the Synth's building blocks."""

import numpy as np
import pytest

from soundstage_games import Synth


@pytest.fixture
def synth():
    return Synth()


def loudness(wave):
    """Root mean square: the average loudness of a wave."""
    return float(np.sqrt(np.mean(np.square(wave))))


def test_sample_rate_sets_the_length(synth):
    assert len(synth.time(1.0)) == 44100
    assert len(Synth(22050).time(1.0)) == 22050
    assert len(synth.time(0.0)) == 1


def test_same_seed_gives_identical_noise(synth):
    assert np.array_equal(synth.noise(0.2, seed=7), synth.noise(0.2, seed=7))
    assert np.array_equal(
        Synth().noise(0.2, seed=7), Synth().noise(0.2, seed=7)
    )


def test_different_seeds_give_different_noise(synth):
    assert not np.array_equal(synth.noise(0.2, seed=7), synth.noise(0.2, seed=8))


def test_a_whole_noisy_recipe_repeats_exactly(synth):
    def gust(s):
        wave = s.bandpass(s.noise(0.5, seed=42), 300, 2000) * s.swell(0.5)
        wave = s.reverb(wave, seed=43, size=0.2)
        return s.finish(wave, 0.6)

    assert np.array_equal(gust(Synth()), gust(Synth()))


def test_noise_stays_between_minus_one_and_one(synth):
    wave = synth.noise(1.0, seed=1)
    assert wave.min() >= -1.0 and wave.max() <= 1.0


def test_tone_has_the_right_pitch(synth):
    # A 100 hertz sine crosses upward through zero 100 times a second.
    wave = synth.tone(100, 1.0)
    upward = np.sum((wave[:-1] < 0) & (wave[1:] >= 0))
    assert upward in (99, 100)


def test_harmonics_make_a_tone_louder(synth):
    plain = synth.tone(440, 0.1)
    rich = synth.tone(440, 0.1, harmonics=[0.5, 0.25])
    assert loudness(rich) > loudness(plain)


def test_harmonics_past_the_top_pitch_are_skipped():
    # At 8,000 samples a second nothing above 4,000 hertz can exist,
    # so a 3,000 hertz tone's octave at 6,000 is left out.
    s = Synth(8000)
    assert np.allclose(s.tone(3000, 0.1, harmonics=[1.0]), s.tone(3000, 0.1))


def test_lowpass_removes_high_pitches(synth):
    high = synth.tone(8000, 0.5)
    low = synth.tone(200, 0.5)
    assert loudness(synth.lowpass(high, 1000)[2000:]) < 0.01
    assert loudness(synth.lowpass(low, 1000)[2000:]) > 0.6


def test_highpass_removes_low_pitches(synth):
    low = synth.tone(100, 0.5)
    assert loudness(synth.highpass(low, 2000)[2000:]) < 0.01


def test_bandpass_keeps_only_the_middle(synth):
    middle = synth.tone(1000, 0.5)
    high = synth.tone(9000, 0.5)
    assert loudness(synth.bandpass(middle, 500, 2000)[2000:]) > 0.6
    assert loudness(synth.bandpass(high, 500, 2000)[2000:]) < 0.01


def test_filters_work_on_stereo(synth):
    wave = synth.stereo(synth.noise(0.1, 1), synth.noise(0.1, 2))
    assert synth.lowpass(wave, 500).shape == wave.shape


def test_a_cutoff_too_high_for_the_sample_rate_is_nudged_down():
    s = Synth(22050)
    wave = s.highpass(s.noise(0.1, 1), 15000)
    assert len(wave) == s.length(0.1)


def test_envelope_rises_then_fades(synth):
    env = synth.envelope(0.5, decay=20, attack=0.01)
    assert env[0] == 0.0
    peak = int(np.argmax(env))
    assert peak == pytest.approx(441, abs=2)
    assert env[-1] < 0.001


def test_swell_starts_and_ends_silent(synth):
    env = synth.swell(0.5)
    assert env[0] == 0.0
    assert env[-1] == pytest.approx(0.0, abs=1e-12)
    assert env[len(env) // 2] == pytest.approx(1.0, abs=0.001)


def test_sweep_rises_in_pitch(synth):
    wave = synth.sweep(200, 2000, 1.0)
    first, last = wave[:4410], wave[-4410:]

    def crossings(part):
        return np.sum((part[:-1] < 0) & (part[1:] >= 0))

    assert crossings(last) > crossings(first) * 4


def test_bell_fades_away(synth):
    wave = synth.bell(880, 1.0, decay=8)
    assert loudness(wave[:4410]) > loudness(wave[-4410:]) * 20


def test_stereo_and_centre(synth):
    left, right = synth.tone(300, 0.1), synth.tone(500, 0.2)
    both = synth.stereo(left, right)
    assert both.shape == (len(left), 2)
    middle = synth.centre(left)
    assert np.array_equal(middle[:, 0], middle[:, 1])
    assert synth.centre(both) is both


def test_spread_width(synth):
    def hiss(seed):
        return synth.noise(0.1, seed)

    wide = synth.spread(hiss, seed=3, width=1.0)
    narrow = synth.spread(hiss, seed=3, width=0.0)
    assert not np.array_equal(wide[:, 0], wide[:, 1])
    assert np.array_equal(narrow[:, 0], narrow[:, 1])
    assert np.array_equal(wide, synth.spread(hiss, seed=3, width=1.0))


def test_place_puts_a_wave_at_an_offset(synth):
    blip = np.ones(100)
    out = synth.place(blip, 0.01, 0.1)
    assert len(out) == 4410
    assert out[440] == 0.0 and out[441] == 1.0 and out[541] == 0.0


def test_place_cuts_off_what_runs_past_the_end(synth):
    out = synth.place(np.ones(1000), 0.09, 0.1)
    assert len(out) == 4410
    assert out[-1] == 1.0


def test_place_works_on_stereo(synth):
    out = synth.place(np.ones((10, 2)), 0.0, 0.01)
    assert out.shape == (441, 2)


def test_loop_seam_is_smooth(synth):
    looped = synth.loop(lambda d: synth.lowpass(synth.noise(d, 9), 400), 1.0)
    assert len(looped) == 44100
    # Playing the loop twice in a row, the jump across the seam should
    # be no bigger than the jumps everywhere else.
    seam = abs(looped[0] - looped[-1])
    biggest = np.max(np.abs(np.diff(looped)))
    assert seam <= biggest


def test_reverb_adds_a_tail(synth):
    dry = synth.envelope(0.1, decay=60) * synth.noise(0.1, 1)
    wet = synth.reverb(dry, seed=2, size=0.3)
    assert len(wet) == synth.length(0.1) + synth.length(0.3) - 1
    assert loudness(wet[synth.length(0.15) :]) > 0


def test_reverb_works_on_stereo(synth):
    wave = synth.stereo(synth.noise(0.1, 1), synth.noise(0.1, 2))
    wet = synth.reverb(wave, seed=3, size=0.2)
    assert wet.shape[1] == 2


def test_finish_sets_the_peak_and_fades_the_ends(synth):
    wave = synth.finish(synth.tone(440, 0.2) * 3, volume=0.4)
    assert wave.dtype == np.float32
    assert np.max(np.abs(wave)) == pytest.approx(0.4, abs=0.001)
    assert wave[0] == 0.0 and wave[-1] == 0.0


def test_finish_leaves_silence_alone(synth):
    wave = synth.finish(np.zeros(100))
    assert not np.any(wave)


def test_finish_works_on_stereo(synth):
    wave = synth.finish(synth.centre(synth.tone(440, 0.1)), 0.5)
    assert wave.shape[1] == 2
    assert np.all(wave[0] == 0.0)
