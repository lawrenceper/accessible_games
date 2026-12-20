"""
A convolution reverb made only from synthetic noise, so rooms, halls
and caves can be built out of math like every other Soundstage sound.

Ported from convoluted reverb by Allegretto Tech, MIT licensed:
https://github.com/Allegretto-Tech/convoluted_reverb

How it works, by ear: clap in a room and what you hear after the clap
is the room's answer, its impulse response. This module builds that
answer from noise:

    a dense tail that fades 60 decibels over rt60 seconds, the usual
    way rooms are measured, with the highs fading faster than the lows
    (damping), the way soft furnishings and air soak up treble,

    a few early reflections, single taps between 10 and 80
    milliseconds, standing in for the first bounces off nearby walls,

    a stereo spread, made by giving each ear its own tail from its own
    noise, since the two ears hear different echoes in a real room,
    then sharing some of each tail between them to set the width,

    and an optional pre-delay, silence before the room answers, which
    makes big spaces feel big.

Convolving a sound with that response is like playing it in the room.
Synth.room_reverb wraps all of this in one call.
"""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache

import numpy as np
from scipy import fft, signal

# 60 dB of decay is a factor of 1000 in amplitude, and ln(1000) is about
# 6.9, so a time constant of rt60 / 6.9 makes the tail 60 dB quieter at
# rt60.
LN_1000 = np.log(1000.0)

FADE_IN_SECONDS = 0.010  # 10 milliseconds
VELVET_DENSITY = 2000  # impulses per second for velvet noise
DAMPING_BANDS = 8  # bands used for frequency-dependent decay
SHORTEST_DAMPED_RT60 = 0.1  # the highest band never decays faster than 10%
WIDENING_BANDS = 40  # bands spread across the stereo field
WIDENING_LOW_CUT = 200.0  # Hz; everything below stays centred
EARLY_START = 0.010  # seconds; first possible early reflection
EARLY_END = 0.080  # seconds; last possible early reflection
EARLY_COUNT = 10  # number of early reflections


# ---------- mel scale and band splitting ----------


def hz_to_mel(hz: float | np.ndarray) -> np.ndarray:
    """
    Convert frequencies in hertz to the mel scale (the HTK formula), which
    spaces pitches the way the ear hears them.

    Args:
        hz: One frequency or many.

    Returns:
        The mel values.
    """

    return 2595.0 * np.log10(1.0 + np.asarray(hz, dtype=np.float64) / 700.0)


def mel_to_hz(mel: float | np.ndarray) -> np.ndarray:
    """
    Convert mel values back to frequencies in hertz.

    Args:
        mel: One mel value or many.

    Returns:
        The frequencies.
    """

    return 700.0 * (10.0 ** (np.asarray(mel, dtype=np.float64) / 2595.0) - 1.0)


def mel_frequencies(count: int, fmin: float, fmax: float) -> np.ndarray:
    """
    count frequencies from fmin to fmax, evenly spaced on the mel scale.

    Args:
        count: How many.
        fmin: The lowest, in hertz.
        fmax: The highest, in hertz.

    Returns:
        The frequencies.
    """

    return mel_to_hz(np.linspace(hz_to_mel(fmin), hz_to_mel(fmax), count))


def band_split(
    data: np.ndarray, sample_rate: int, edges: np.ndarray, order: int = 4
) -> Iterator[np.ndarray]:
    """
    Split a sound into len(edges) + 1 bands, lowest first.

    Each band is a zero-phase low-pass of what remains of the sound, and
    that band is then taken away from the remainder. Because of the
    subtraction the bands always add back up to the input exactly, so
    there's no comb filtering where neighbouring bands overlap. The last
    band is whatever is left over.

    Args:
        data: The sound, (frames,) or (frames, channels).
        sample_rate: Samples a second.
        edges: The band edges, in hertz.
        order: How steep each split is.

    Yields:
        Each band, lowest first.

    Raises:
        ValueError: For an edge at or past half the sample rate.
    """

    nyquist = sample_rate / 2.0
    remainder = np.array(data, dtype=np.float64)
    for edge in sorted(edges):
        if not 0 < edge < nyquist:
            raise ValueError(f"band edge {edge} must be between 0 and {nyquist} Hz")
        sos = signal.butter(order, edge, btype="lowpass", fs=sample_rate, output="sos")
        band = signal.sosfiltfilt(sos, remainder, axis=0)
        remainder -= band
        yield band
    yield remainder


# ---------- building the impulse response ----------


def peak_normalize(audio: np.ndarray) -> np.ndarray:
    """
    Scale audio so its loudest sample is exactly 1.

    Args:
        audio: The audio.

    Returns:
        The scaled audio.
    """

    peak = np.max(np.abs(audio)) if audio.size else 0.0
    return audio / peak if peak > 0 else audio


def make_noise(
    rng: np.random.Generator, samples: int, sample_rate: int, kind: str
) -> np.ndarray:
    """
    Gaussian white noise, or sparse velvet noise made of +1 and -1 clicks.

    Args:
        rng: The random numbers.
        samples: How many samples.
        sample_rate: Samples a second.
        kind: "gaussian" or "velvet".

    Returns:
        The noise.

    Raises:
        ValueError: For an unknown kind.
    """

    if kind == "gaussian":
        return rng.normal(0.0, 1.0, samples)
    if kind == "velvet":
        # Split time into a grid and drop one click into each cell, at a
        # random spot inside that cell, with a random sign.
        grid = max(1, round(sample_rate / VELVET_DENSITY))
        starts = np.arange(0, samples, grid)
        offsets = rng.integers(0, grid, len(starts))
        positions = np.minimum(starts + offsets, samples - 1)
        noise = np.zeros(samples)
        noise[positions] = rng.choice([-1.0, 1.0], len(positions))
        return noise
    raise ValueError(f"unknown noise kind: {kind}")


def decay_envelope(samples: int, sample_rate: int, rt60: float) -> np.ndarray:
    """
    An exponential fade that's 60 dB down after rt60 seconds.

    Args:
        samples: How many samples.
        sample_rate: Samples a second.
        rt60: Seconds to fade 60 dB.

    Returns:
        The envelope.
    """

    time = np.arange(samples) / sample_rate
    return np.exp(-time * LN_1000 / rt60)


def damped_tail(
    noise: np.ndarray, sample_rate: int, duration: float, damping: float
) -> np.ndarray:
    """
    Shape noise into a fading tail where the highs fade faster than the
    lows.

    The noise is split into mel-spaced bands. The lowest band fades over
    the full duration, and each higher band fades sooner, down to
    (1 - damping) of the duration for the top band. With damping at 0
    every band shares one envelope, and because the bands add back up
    exactly, that's the same as one plain fade.

    Args:
        noise: The noise to shape.
        sample_rate: Samples a second.
        duration: The lowest band's rt60, in seconds.
        damping: From 0 (no damping) to 1.

    Returns:
        The tail.
    """

    samples = len(noise)
    nyquist = sample_rate / 2.0

    # Too short to filter, or nothing to damp: one envelope for all.
    if damping <= 0 or samples < 512:
        return noise * decay_envelope(samples, sample_rate, duration)

    edges = mel_frequencies(DAMPING_BANDS + 1, 100.0, nyquist * 0.9)[1:-1]
    shortest = max(1.0 - damping, SHORTEST_DAMPED_RT60)
    band_rt60s = duration * np.linspace(1.0, shortest, DAMPING_BANDS)

    tail = np.zeros(samples)
    for band, rt60 in zip(band_split(noise, sample_rate, edges), band_rt60s):
        tail += band * decay_envelope(samples, sample_rate, rt60)
    return tail


def equal_power_gains(pan: float | np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """
    Turn pan values from -1 (left) to 1 (right) into left and right gains.

    Args:
        pan: One pan or many.

    Returns:
        The (left, right) gains.
    """

    angle = (np.asarray(pan) + 1.0) * np.pi / 4.0
    return np.cos(angle), np.sin(angle)


def widen(
    mono: np.ndarray, sample_rate: int, width: float, rng: np.random.Generator
) -> np.ndarray:
    """
    Spread a mono sound across the stereo field, band by band.

    Everything above the low cut is split into mel-spaced bands, and each
    band gets its own pan from an evenly spaced, shuffled list, so no two
    bands share a spot. The pan glides smoothly between neighbouring
    band centres so the FFT doesn't ring, and the bass below the low cut
    stays in the centre.

    Args:
        mono: The mono sound.
        sample_rate: Samples a second.
        width: From 0 (mono) to 1 (full width).
        rng: The random numbers that shuffle the pans.

    Returns:
        The stereo sound.
    """

    samples = len(mono)
    nyquist = sample_rate / 2.0
    low_cut = min(WIDENING_LOW_CUT, nyquist / 2.0)

    edges = mel_frequencies(WIDENING_BANDS + 1, low_cut, nyquist)
    centers = (edges[:-1] + edges[1:]) / 2.0
    pans = np.linspace(-width, width, WIDENING_BANDS)
    rng.shuffle(pans)

    frequencies = fft.rfftfreq(samples, d=1.0 / sample_rate)
    anchor_mels = hz_to_mel(np.concatenate(([low_cut], centers)))
    anchor_pans = np.concatenate(([0.0], pans))
    pan_curve = np.interp(hz_to_mel(frequencies), anchor_mels, anchor_pans)
    pan_curve[frequencies < low_cut] = 0.0

    left_gain, right_gain = equal_power_gains(pan_curve)
    spectrum = fft.rfft(mono)
    left = fft.irfft(spectrum * left_gain, n=samples)
    right = fft.irfft(spectrum * right_gain, n=samples)
    return np.column_stack([left, right])


def decorrelate(left: np.ndarray, right: np.ndarray, width: float) -> np.ndarray:
    """
    Blend two independent echo tails into a stereo pair, as wide as
    width asks.

    A real room sends each ear its own wash of reflections, so the two
    ears hear different echoes, and that difference is what makes a
    room sound wide and all around. width 0 gives both ears the same
    tail (mono), and 1 gives each ear its own (as wide as it gets).
    In between, both ears share some of each tail: their likeness (the
    correlation) is 1 minus width.

    Args:
        left: One tail.
        right: Another tail, made from different noise.
        width: From 0 (mono) to 1 (fully separate).

    Returns:
        The stereo tail.
    """

    angle = np.arccos(1.0 - min(max(width, 0.0), 1.0)) / 2.0
    shared, own = np.cos(angle), np.sin(angle)
    return np.column_stack([shared * left + own * right, shared * left - own * right])


def early_reflections(
    rng: np.random.Generator,
    samples: int,
    sample_rate: int,
    duration: float,
    width: float,
) -> tuple[np.ndarray, int]:
    """
    A sparse set of single-sample taps standing in for the first wall
    bounces.

    Each tap lands at a random time between EARLY_START and EARLY_END
    (squeezed for short durations), gets quieter the later it arrives,
    and is panned to its own random spot.

    Args:
        rng: The random numbers.
        samples: How many samples.
        sample_rate: Samples a second.
        duration: The rt60, in seconds.
        width: How far to the sides taps can be, from 0 to 1.

    Returns:
        A stereo array of length samples, with the loudest tap at 1, and
        the sample the last tap lands on.
    """

    end = min(EARLY_END, duration * 0.3)
    start = min(EARLY_START, end / 2.0)
    times = np.sort(rng.uniform(start, end, EARLY_COUNT))
    positions = np.minimum((times * sample_rate).astype(int), samples - 1)

    gains = decay_envelope(samples, sample_rate, duration)[positions]
    gains *= rng.choice([-1.0, 1.0], EARLY_COUNT)
    left_gain, right_gain = equal_power_gains(rng.uniform(-width, width, EARLY_COUNT))

    taps = np.zeros((samples, 2))
    np.add.at(taps[:, 0], positions, gains * left_gain)
    np.add.at(taps[:, 1], positions, gains * right_gain)
    return peak_normalize(taps), int(positions[-1])


@lru_cache(maxsize=32)
def impulse_response(
    sample_rate: int,
    duration: float,
    damping: float = 0.5,
    width: float = 1.0,
    early: float = 0.5,
    predelay: float = 0.0,
    noise_kind: str = "gaussian",
    seed: int | None = None,
) -> np.ndarray:
    """
    Build a stereo synthetic impulse response, peaking at 1. The same
    arguments give back the same response without building it again,
    so many sounds in one room share it. Don't change the array it
    returns.

    Args:
        sample_rate: Samples a second.
        duration: The rt60: seconds for the tail to fade 60 dB.
        damping: How much faster the highs fade, from 0 to 1.
        width: Stereo spread, from 0 (mono) to 1 (full width).
        early: How loud the early reflections are; 0 turns them off.
        predelay: Seconds of silence before the room answers.
        noise_kind: "gaussian" or "velvet".
        seed: Picks the noise, for a repeatable room.

    Returns:
        The response, (frames, 2).

    Raises:
        ValueError: For a duration too short for one sample, or a
            negative pre-delay.
    """

    samples = int(sample_rate * duration)
    if samples <= 0:
        raise ValueError("Duration must produce at least one sample.")
    if predelay < 0:
        raise ValueError("Pre-delay can't be negative.")

    rng = np.random.default_rng(seed)

    # Each ear gets its own tail from its own noise, so the two ears hear
    # different echoes, the way they do in a real room.
    tails = [
        peak_normalize(
            damped_tail(
                make_noise(rng, samples, sample_rate, noise_kind),
                sample_rate,
                duration,
                damping,
            )
        )
        for _ in range(2)
    ]

    # Fade the tail in so it doesn't start with a click. With early
    # reflections on, the fade stretches until the last reflection, so
    # the dense tail swells up underneath them instead of starting with
    # a seam.
    fade_samples = int(sample_rate * FADE_IN_SECONDS)
    reflections = None
    if early > 0:
        reflections, last_tap = early_reflections(
            rng, samples, sample_rate, duration, width
        )
        fade_samples = max(fade_samples, last_tap)
    fade_samples = min(fade_samples, samples)
    for tail in tails:
        tail[:fade_samples] *= np.linspace(0.0, 1.0, fade_samples)

    ir = decorrelate(tails[0], tails[1], width)
    if reflections is not None:
        ir += reflections * early

    predelay_samples = int(sample_rate * predelay)
    ir = np.concatenate([np.zeros((predelay_samples, 2)), ir])
    ir = peak_normalize(ir)
    ir.setflags(write=False)
    return ir


def to_stereo(audio: np.ndarray) -> np.ndarray:
    """
    Return audio as (frames, 2), copying mono into both channels.

    Args:
        audio: Mono or stereo audio.

    Returns:
        The stereo audio.

    Raises:
        ValueError: For anything that isn't mono or stereo.
    """

    if audio.ndim == 1:
        return np.column_stack([audio, audio])
    if audio.ndim == 2 and audio.shape[1] == 2:
        return audio
    raise ValueError("Audio must be mono or stereo.")


def convolve(dry: np.ndarray, ir: np.ndarray, mix: float | None = None) -> np.ndarray:
    """
    Convolve audio with a stereo impulse response.

    By default the output is 100 percent wet and peaks at 1. Pass mix
    (0 to 1) to blend in the dry sound: 0 is all dry, 1 is all wet.

    Args:
        dry: The sound, mono or stereo.
        ir: The stereo impulse response.
        mix: How wet, from 0 to 1, or None for all wet.

    Returns:
        The stereo result, longer than dry by the response's length.

    Raises:
        ValueError: For a mix outside 0 to 1.
    """

    dry = to_stereo(dry)
    wet = peak_normalize(signal.fftconvolve(dry, ir, mode="full", axes=0))

    if mix is None:
        return wet
    if not 0.0 <= mix <= 1.0:
        raise ValueError("Mix must be between 0 and 1.")

    # The wet sound is longer because of the tail, so pad the dry to match.
    padded_dry = np.zeros_like(wet)
    padded_dry[: len(dry)] = peak_normalize(dry)
    return peak_normalize((1.0 - mix) * padded_dry + mix * wet)
