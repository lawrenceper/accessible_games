"""Tests for the convolution reverb ported from convoluted reverb."""

import numpy as np
import pytest

from soundstage_games import reverb as rv
from soundstage_games.cache import recipe_fingerprint
from soundstage_games.synth import Synth

RATE = 44100


def rng(seed=0):
    return np.random.default_rng(seed)


# ---------- mel scale and bands ----------


def test_mel_round_trip():
    hz = np.array([100.0, 1000.0, 8000.0])
    assert np.allclose(rv.mel_to_hz(rv.hz_to_mel(hz)), hz)


def test_mel_frequencies_span_the_range():
    freqs = rv.mel_frequencies(10, 100, 10000)
    assert len(freqs) == 10
    assert freqs[0] == pytest.approx(100)
    assert freqs[-1] == pytest.approx(10000)
    assert np.all(np.diff(freqs) > 0)


@pytest.mark.parametrize("shape", [(4096,), (4096, 2)])
def test_bands_add_back_up_exactly(shape):
    data = rng().normal(size=shape)
    bands = list(rv.band_split(data, RATE, [300, 2000, 6000]))
    assert len(bands) == 4
    assert np.allclose(sum(bands), data)


def test_a_band_edge_past_nyquist_is_refused():
    with pytest.raises(ValueError):
        list(rv.band_split(np.zeros(1000), RATE, [30000]))


# ---------- the parts of a room ----------


def test_peak_normalize():
    assert np.max(np.abs(rv.peak_normalize(np.array([0.2, -0.5])))) == 1.0
    assert np.array_equal(rv.peak_normalize(np.zeros(3)), np.zeros(3))


def test_gaussian_noise():
    assert len(rv.make_noise(rng(), 500, RATE, "gaussian")) == 500


def test_velvet_noise_is_sparse_clicks():
    noise = rv.make_noise(rng(), RATE, RATE, "velvet")
    assert set(np.unique(noise)) <= {-1.0, 0.0, 1.0}
    assert 1500 < np.count_nonzero(noise) <= 2100


def test_unknown_noise_is_refused():
    with pytest.raises(ValueError):
        rv.make_noise(rng(), 10, RATE, "pink")


def test_the_decay_is_sixty_decibels_down_at_rt60():
    envelope = rv.decay_envelope(RATE + 1, RATE, 1.0)
    assert envelope[0] == 1.0
    assert envelope[RATE] == pytest.approx(0.001, rel=1e-3)


def test_no_damping_is_one_plain_fade():
    noise = rng().normal(size=RATE // 2)
    plain = noise * rv.decay_envelope(len(noise), RATE, 0.5)
    assert np.allclose(rv.damped_tail(noise, RATE, 0.5, 0.0), plain)


def test_damping_makes_the_highs_fade_faster():
    noise = rng().normal(size=RATE)
    tail = rv.damped_tail(noise, RATE, 1.0, 0.8)
    late = tail[RATE // 2 :]
    low = Synth().lowpass(late, 500)
    high = Synth().highpass(late, 5000)
    plain_late = (noise * rv.decay_envelope(RATE, RATE, 1.0))[RATE // 2 :]
    plain_high = Synth().highpass(plain_late, 5000)
    assert np.std(high) < 0.5 * np.std(plain_high)
    assert np.std(low) > np.std(high)


def test_equal_power_panning():
    left, right = rv.equal_power_gains(np.array([-1.0, 0.0, 1.0]))
    assert np.allclose(left**2 + right**2, 1)
    assert left[1] == pytest.approx(np.sqrt(0.5))
    assert (left[0], right[0]) == pytest.approx((1, 0))


def test_widening_makes_stereo():
    mono = rng().normal(size=8192)
    stereo = rv.widen(mono, RATE, 1.0, rng())
    assert stereo.shape == (8192, 2)
    assert not np.allclose(stereo[:, 0], stereo[:, 1])


def test_no_width_stays_centred():
    mono = rng().normal(size=8192)
    stereo = rv.widen(mono, RATE, 0.0, rng())
    assert np.allclose(stereo[:, 0], stereo[:, 1])


def test_early_reflections_land_early():
    taps, last = rv.early_reflections(rng(), RATE, RATE, 1.0, 1.0)
    assert taps.shape == (RATE, 2)
    assert np.max(np.abs(taps)) == pytest.approx(1)
    assert last <= int(rv.EARLY_END * RATE)
    assert np.count_nonzero(np.any(taps != 0, axis=1)) <= rv.EARLY_COUNT


# ---------- the impulse response ----------


def test_an_impulse_response_is_stereo_and_peaks_at_one():
    ir = rv.impulse_response(RATE, 0.5, seed=3)
    assert ir.shape == (RATE // 2, 2)
    assert np.max(np.abs(ir)) == pytest.approx(1)


def test_predelay_starts_with_silence():
    ir = rv.impulse_response(RATE, 0.3, predelay=0.02, seed=3)
    assert np.all(ir[: int(0.02 * RATE)] == 0)


def test_the_same_room_is_built_once_and_shared():
    first = rv.impulse_response(RATE, 0.4, seed=5)
    assert rv.impulse_response(RATE, 0.4, seed=5) is first
    assert not first.flags.writeable


def test_different_seeds_make_different_rooms():
    a = rv.impulse_response(RATE, 0.4, seed=1)
    b = rv.impulse_response(RATE, 0.4, seed=2)
    assert not np.allclose(a, b)


def test_bad_rooms_are_refused():
    with pytest.raises(ValueError):
        rv.impulse_response(RATE, 0.0)
    with pytest.raises(ValueError):
        rv.impulse_response(RATE, 0.5, predelay=-1)


# ---------- convolving ----------


def test_convolving_is_all_wet_by_default():
    dry = np.zeros(1000)
    dry[0] = 1
    ir = rv.impulse_response(RATE, 0.2, seed=1)
    wet = rv.convolve(dry, ir)
    assert wet.shape == (1000 + len(ir) - 1, 2)
    assert np.max(np.abs(wet)) == pytest.approx(1)


def test_mix_zero_is_just_the_dry_sound():
    dry = rng().normal(size=500)
    ir = rv.impulse_response(RATE, 0.2, seed=1)
    out = rv.convolve(dry, ir, mix=0.0)
    assert np.allclose(out[:500, 0], rv.peak_normalize(dry))
    assert np.allclose(out[500:], 0)


def test_a_bad_mix_is_refused():
    ir = rv.impulse_response(RATE, 0.2, seed=1)
    with pytest.raises(ValueError):
        rv.convolve(np.zeros(10), ir, mix=1.5)


def test_only_mono_or_stereo():
    with pytest.raises(ValueError):
        rv.to_stereo(np.zeros((10, 3)))


# ---------- in the Synth and the rooms ----------


def test_synth_room_reverb_adds_a_stereo_tail():
    synth = Synth()
    knock = synth.tone(300, 0.1) * synth.envelope(0.1, 40)
    wet = synth.room_reverb(knock, seed=2, rt60=1.0, mix=0.4)
    assert wet.ndim == 2
    assert len(wet) == len(knock) + synth.length(1.0) - 1
    assert np.max(np.abs(wet)) == pytest.approx(1)


def test_the_cache_fingerprint_covers_the_reverb():
    fingerprint = recipe_fingerprint(Synth.room_reverb)
    assert "def impulse_response" in fingerprint


def correlation(stereo):
    centred = stereo - stereo.mean(axis=0)
    left, right = centred[:, 0], centred[:, 1]
    return float((left * right).sum() / np.sqrt((left**2).sum() * (right**2).sum()))


def test_full_width_gives_each_ear_its_own_echo():
    ir = rv.impulse_response(RATE, 1.5, width=1.0, early=0, seed=3)
    assert abs(correlation(ir)) < 0.15


def test_no_width_gives_both_ears_the_same_echo():
    ir = rv.impulse_response(RATE, 1.5, width=0.0, early=0, seed=3)
    assert correlation(ir) == pytest.approx(1.0)


def test_width_sets_how_alike_the_ears_are():
    ir = rv.impulse_response(RATE, 1.5, width=0.6, early=0, seed=3)
    assert correlation(ir) == pytest.approx(0.4, abs=0.12)


def test_decorrelate_keeps_the_loudness():
    noise = np.random.default_rng(1)
    left, right = noise.normal(size=20000), noise.normal(size=20000)
    stereo = rv.decorrelate(left, right, 0.5)
    assert np.mean(stereo**2) == pytest.approx(np.mean(left**2), rel=0.05)


def test_a_room_echo_on_a_footstep_is_really_stereo():
    from soundstage_games.footstep_sounds import wood
    from soundstage_games.reverb_loader import Room, echo

    synth = Synth()
    dry = wood(synth, 0)
    wet = echo(synth, dry, Room(2.0, damping=0.4, predelay=0.03, mix=0.35))
    assert correlation(wet[len(dry) :]) < 0.6
