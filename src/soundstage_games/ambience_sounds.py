"""
The built-in ambiences' sounds, every one made with the Synth.

Each ambience has a bed, a long stereo loop that never stops while the
player is in its zone, like a river's rush or a room's quiet air. On
top of the bed, short events play now and then at random times and
places, like a bird, a passing car or thunder. Mixing a short loop with
random events means the ear never learns the loop.

A few building blocks run through the beds:

    wobble    a level that wanders slowly up and down, for gusts of
              wind, swelling traffic and a river's surges.
    rumble    brown noise: white noise added up over time, so it
              drifts low and deep, like distant traffic or a big room.
    drops     tiny clicks scattered at random, for rain.
    bubbles   short rising blips, for running water.

ambience.py says which bed and events make up each ambience, and how
its footsteps sound.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
from scipy import signal

from .synth import Synth

# How long each bed loops for, and how much of its end fades into its
# start so the seam can't be heard.
BED_SECONDS = 16.0
SEAM = 1.0

# A recipe: takes the Synth and a seed, returns a wave.
Recipe = Callable[[Synth, int], np.ndarray]


# ==================================================================
# Building blocks
# ==================================================================


def norm(wave: np.ndarray) -> np.ndarray:
    """
    Scale a wave so its loudest moment is 1, so layers can be mixed by
    plain numbers.

    Args:
        wave: The wave.

    Returns:
        The scaled wave.
    """

    peak = np.max(np.abs(wave)) if wave.size else 0.0
    return wave / peak if peak > 0 else wave


def wobble(
    synth: Synth,
    duration: float,
    seed: int,
    rate: float,
    low: float = 0.0,
    high: float = 1.0,
) -> np.ndarray:
    """
    A level that wanders smoothly between low and high, picking a new
    target about rate times a second.

    Args:
        synth: The Synth.
        duration: Seconds long.
        seed: Picks the wandering.
        rate: New targets a second. 0.1 is slow swells, 2 is restless.
        low: The quietest it gets.
        high: The loudest it gets.

    Returns:
        The level, one number per sample.
    """

    rng = np.random.default_rng(seed)
    points = int(duration * rate) + 3
    marks = rng.uniform(low, high, points)
    times = np.linspace(0.0, duration, points)
    curve = np.interp(synth.time(duration), times, marks)
    # Round off the corners of the straight lines between targets.
    half = max(1, synth.length(0.4 / rate))
    kernel = np.hanning(2 * half + 1)
    kernel /= kernel.sum()
    padded = np.pad(curve, half, mode="edge")
    return signal.fftconvolve(padded, kernel, mode="valid")


def rumble(synth: Synth, duration: float, seed: int, cutoff: float) -> np.ndarray:
    """
    Deep brown noise, like distant traffic or the air in a big room.

    Args:
        synth: The Synth.
        duration: Seconds long.
        seed: The noise seed.
        cutoff: The highest pitch kept, in hertz.

    Returns:
        The wave, peaking at 1.
    """

    brown = np.cumsum(synth.noise(duration, seed))
    # Adding up noise drifts far from zero, so take the drift away.
    brown = synth.highpass(brown, 25, order=2)
    return norm(synth.lowpass(brown, cutoff))


def hiss(
    synth: Synth, duration: float, seed: int, low: float, high: float
) -> np.ndarray:
    """
    Noise kept between two pitches, peaking at 1.

    Args:
        synth: The Synth.
        duration: Seconds long.
        seed: The noise seed.
        low: The lowest pitch kept, in hertz.
        high: The highest pitch kept, in hertz.

    Returns:
        The wave.
    """

    return norm(synth.bandpass(synth.noise(duration, seed), low, high))


def drops(
    synth: Synth,
    duration: float,
    seed: int,
    per_second: float,
    low: float,
    high: float,
) -> np.ndarray:
    """
    Raindrops: tiny clicks scattered at random, each a different
    loudness.

    Args:
        synth: The Synth.
        duration: Seconds long.
        seed: Where the drops land.
        per_second: How many drops a second.
        low: The lowest pitch of a drop, in hertz.
        high: The highest pitch of a drop, in hertz.

    Returns:
        The wave, peaking at 1.
    """

    rng = np.random.default_rng(seed)
    n = synth.length(duration)
    taps = np.zeros(n)
    count = int(per_second * duration)
    taps[rng.integers(0, n, count)] = rng.uniform(0.1, 1.0, count) ** 2
    click = synth.bandpass(synth.noise(0.02, seed + 1), low, high, order=2)
    click *= synth.envelope(0.02, decay=300, attack=0.0005)
    return norm(signal.fftconvolve(taps, click)[:n])


def bubbles(
    synth: Synth,
    duration: float,
    seed: int,
    per_second: float,
    low: float,
    high: float,
) -> np.ndarray:
    """
    Running water's bubbles: short blips that rise in pitch as they
    fade, scattered at random.

    Args:
        synth: The Synth.
        duration: Seconds long.
        seed: Where the bubbles land.
        per_second: How many bubbles a second.
        low: The lowest starting pitch, in hertz.
        high: The highest starting pitch, in hertz.

    Returns:
        The wave, peaking at 1.
    """

    rng = np.random.default_rng(seed)
    n = synth.length(duration)
    out = np.zeros(n)
    for _ in range(int(per_second * duration)):
        length = rng.uniform(0.015, 0.05)
        t = synth.time(length)
        pitch = rng.uniform(low, high) * (1.0 + 1.4 * t / length)
        blip = np.sin(2 * np.pi * np.cumsum(pitch) / synth.sample_rate)
        blip *= np.exp(-t * rng.uniform(50, 130)) * np.clip(t / 0.002, 0, 1)
        start = int(rng.integers(0, max(1, n - len(blip))))
        out[start : start + len(blip)] += blip * rng.uniform(0.2, 1.0)
    return norm(out)


def ticks(
    synth: Synth, duration: float, every: float, pitch: float, decay: float
) -> np.ndarray:
    """
    A clock's tick-tock: a short knock every few seconds, alternating a
    little higher and a little lower.

    Args:
        synth: The Synth.
        duration: Seconds long.
        every: Seconds between ticks.
        pitch: The tick's pitch, in hertz.
        decay: How fast each tick dies away.

    Returns:
        The wave, peaking at 1.
    """

    out = np.zeros(synth.length(duration))
    for number, start in enumerate(np.arange(0.0, duration, every)):
        tone = pitch if number % 2 == 0 else pitch * 0.84
        knock = synth.tone(tone, 0.08, harmonics=[0.5, 0.3])
        knock *= synth.envelope(0.08, decay, attack=0.0005)
        out += synth.place(knock, start, duration)
    return norm(out)


def wide(
    synth: Synth, make: Callable[[int], np.ndarray], seed: int, width: float = 0.8
) -> np.ndarray:
    """
    A stereo version of a noisy mono layer, each ear a little different,
    so it surrounds the player.

    Args:
        synth: The Synth.
        make: Takes a seed and returns a mono wave.
        seed: The first seed.
        width: 0 for the same in both ears, 1 for fully separate.

    Returns:
        The stereo wave.
    """

    return synth.spread(make, seed, width)


def bed(synth: Synth, make: Callable[[float], np.ndarray], level: float) -> np.ndarray:
    """
    Finish a bed: loop it without a seam and set its loudness.

    Args:
        synth: The Synth.
        make: Takes a duration and returns a stereo wave that long.
        level: How loud it peaks.

    Returns:
        The finished loop.
    """

    return synth.finish(synth.loop(make, BED_SECONDS, SEAM), level)


def pan_across(wave: np.ndarray, start: float, end: float) -> np.ndarray:
    """
    Turn a mono sound into stereo that moves from one side to the other,
    like a car driving past.

    Args:
        wave: The mono wave.
        start: The pan it starts at, -1 for left to 1 for right.
        end: The pan it ends at.

    Returns:
        The stereo wave.
    """

    pan = np.linspace(start, end, len(wave))
    angle = (pan + 1.0) * np.pi / 4
    return np.column_stack((wave * np.cos(angle), wave * np.sin(angle)))


# ==================================================================
# Outdoor beds
# ==================================================================


def river_bed(synth: Synth, seed: int) -> np.ndarray:
    """A river: a rushing middle, a deep current and lots of bubbles."""

    def make(d: float) -> np.ndarray:
        surge = wobble(synth, d, seed, 0.4, 0.65, 1.0)
        rush = wide(synth, lambda s: hiss(synth, d, s, 250, 2600) * surge, seed)
        deep = synth.centre(rumble(synth, d, seed + 1, 300))
        fizz = wide(synth, lambda s: bubbles(synth, d, s, 40, 300, 1100), seed + 2)
        return 0.55 * rush + 0.35 * deep + 0.45 * fizz

    return bed(synth, make, 0.45)


def snow_bed(synth: Synth, seed: int) -> np.ndarray:
    """Snowy weather: a soft, muffled wind and the faint hush of falling
    snow."""

    def make(d: float) -> np.ndarray:
        gusts = wobble(synth, d, seed, 0.15, 0.25, 1.0)
        wind = wide(
            synth, lambda s: norm(synth.lowpass(synth.noise(d, s), 550)) * gusts, seed
        )
        hush = wide(synth, lambda s: hiss(synth, d, s, 3000, 8000), seed + 1)
        return 0.8 * wind + 0.06 * hush

    return bed(synth, make, 0.3)


def forest_bed(synth: Synth, seed: int) -> np.ndarray:
    """A forest: a breeze rustling the leaves over a low, still air."""

    def make(d: float) -> np.ndarray:
        breeze = wobble(synth, d, seed, 0.25, 0.15, 0.8)
        leaves = wide(synth, lambda s: hiss(synth, d, s, 900, 5500) * breeze, seed)
        air = synth.centre(rumble(synth, d, seed + 1, 180))
        return 0.5 * leaves + 0.2 * air

    return bed(synth, make, 0.3)


def mountain_bed(synth: Synth, seed: int) -> np.ndarray:
    """A mountain: thin, whistling high wind over a deep roar."""

    def make(d: float) -> np.ndarray:
        gusts = wobble(synth, d, seed, 0.3, 0.1, 1.0) ** 1.5
        whistle = wide(
            synth, lambda s: hiss(synth, d, s, 850, 1500) * gusts, seed, width=0.6
        )
        roar = wide(
            synth, lambda s: norm(synth.lowpass(synth.noise(d, s), 400)), seed + 1
        )
        return 0.45 * whistle + 0.5 * roar * (0.5 + 0.5 * gusts[:, None] ** 0.5)

    return bed(synth, make, 0.4)


def rain_layers(synth: Synth, d: float, seed: int, heavy: float) -> np.ndarray:
    """
    Rain, used by every rainy bed: a hiss, a dense patter and fatter
    drops landing nearby.

    Args:
        synth: The Synth.
        d: Seconds long.
        seed: The noise seed.
        heavy: 1 for steady rain, more for a downpour.

    Returns:
        The stereo wave, not finished.
    """

    sheet = wide(synth, lambda s: hiss(synth, d, s, 1500, 9000), seed)
    patter = wide(
        synth, lambda s: drops(synth, d, s, 260 * heavy, 2500, 8000), seed + 1
    )
    fat = wide(synth, lambda s: drops(synth, d, s, 30 * heavy, 300, 1400), seed + 2)
    return 0.4 * sheet + 0.35 * patter + 0.3 * fat


def rain_bed(synth: Synth, seed: int) -> np.ndarray:
    """Rainy weather: steady rain all around."""

    def make(d: float) -> np.ndarray:
        low = synth.centre(rumble(synth, d, seed + 9, 200))
        return rain_layers(synth, d, seed, 1.0) + 0.12 * low

    return bed(synth, make, 0.45)


def traffic_layers(synth: Synth, d: float, seed: int) -> np.ndarray:
    """
    A city's distant traffic, swelling and easing, with a faint hum of
    the city underneath. No voices.

    Args:
        synth: The Synth.
        d: Seconds long.
        seed: The noise seed.

    Returns:
        The stereo wave, not finished.
    """

    swell = wobble(synth, d, seed, 0.12, 0.4, 1.0)
    road = wide(synth, lambda s: hiss(synth, d, s, 250, 1400) * swell, seed)
    deep = synth.centre(rumble(synth, d, seed + 1, 160))
    hum = synth.centre(norm(synth.tone(110, d, harmonics=[0.4, 0.2])))
    return 0.45 * road + 0.45 * deep + 0.04 * hum


def city_bed(synth: Synth, seed: int) -> np.ndarray:
    """A city: distant traffic and the city's low hum."""
    return bed(synth, lambda d: traffic_layers(synth, d, seed), 0.4)


def rainy_city_bed(synth: Synth, seed: int) -> np.ndarray:
    """A rainy city: traffic, quieter, under steady rain and wet roads."""

    def make(d: float) -> np.ndarray:
        swish = wide(synth, lambda s: hiss(synth, d, s, 3000, 7000), seed + 20)
        swish = swish * wobble(synth, d, seed + 21, 0.2, 0.1, 0.6)[:, None]
        return (
            0.6 * traffic_layers(synth, d, seed)
            + rain_layers(synth, d, seed + 10, 0.8)
            + 0.15 * swish
        )

    return bed(synth, make, 0.45)


def storm_bed(synth: Synth, seed: int) -> np.ndarray:
    """Thunder with rain: a downpour with a restless low rumble."""

    def make(d: float) -> np.ndarray:
        churn = wobble(synth, d, seed + 5, 0.2, 0.2, 1.0)
        low = synth.centre(rumble(synth, d, seed + 9, 120) * churn)
        return rain_layers(synth, d, seed, 1.6) + 0.3 * low

    return bed(synth, make, 0.5)


def wind_bed(synth: Synth, seed: int) -> np.ndarray:
    """Windy weather: strong gusts that swell and die away, whistling
    at their peaks."""

    def make(d: float) -> np.ndarray:
        gusts = wobble(synth, d, seed, 0.35, 0.05, 1.0) ** 1.4
        body = wide(
            synth,
            lambda s: norm(synth.lowpass(synth.noise(d, s), 900)) * gusts,
            seed,
        )
        whistle = wide(
            synth, lambda s: hiss(synth, d, s, 1200, 2200) * gusts**2, seed + 1
        )
        return 0.7 * body + 0.3 * whistle

    return bed(synth, make, 0.45)


# ==================================================================
# Indoor beds
# ==================================================================


def room_tone(
    synth: Synth, d: float, seed: int, depth: float, air: float
) -> np.ndarray:
    """
    The quiet sound of a room: low air and a little hiss. Bigger rooms
    sound deeper.

    Args:
        synth: The Synth.
        d: Seconds long.
        seed: The noise seed.
        depth: The highest pitch of the low air, in hertz. Lower is a
            bigger room.
        air: How much hiss, from 0 to 1.

    Returns:
        The stereo wave, not finished.
    """

    low = wide(synth, lambda s: rumble(synth, d, s, depth), seed, width=0.5)
    hush = wide(synth, lambda s: hiss(synth, d, s, 400, 3000), seed + 1)
    return 0.8 * low + air * hush


def fridge(synth: Synth, d: float, seed: int) -> np.ndarray:
    """
    A fridge humming in another room, its level drifting a little.

    Args:
        synth: The Synth.
        d: Seconds long.
        seed: Picks the drift.

    Returns:
        The stereo wave, peaking at 1.
    """

    hum = norm(synth.tone(120, d, harmonics=[0.6, 0.3, 0.15]))
    hum *= wobble(synth, d, seed, 0.3, 0.8, 1.0)
    return synth.centre(norm(synth.lowpass(hum, 600)))


def big_room_bed(synth: Synth, seed: int) -> np.ndarray:
    """A big room: deep, airy and echoing, with a ventilation hum."""

    def make(d: float) -> np.ndarray:
        vent = synth.centre(norm(synth.tone(60, d, harmonics=[0.5])))
        return room_tone(synth, d, seed, 120, 0.15) + 0.05 * vent

    return bed(synth, make, 0.22)


def medium_room_bed(synth: Synth, seed: int) -> np.ndarray:
    """A medium room: quiet air with a little life in it."""
    return bed(synth, lambda d: room_tone(synth, d, seed, 220, 0.1), 0.15)


def small_room_bed(synth: Synth, seed: int) -> np.ndarray:
    """A small room: close and nearly silent."""
    return bed(synth, lambda d: room_tone(synth, d, seed, 400, 0.05), 0.1)


def apartment_bed(synth: Synth, seed: int) -> np.ndarray:
    """An apartment: a fridge hum and muffled traffic through the
    windows."""

    def make(d: float) -> np.ndarray:
        outside = synth.lowpass(traffic_layers(synth, d, seed + 3), 400)
        return (
            room_tone(synth, d, seed, 250, 0.05)
            + 0.25 * fridge(synth, d, seed)
            + 0.9 * norm(outside)
        )

    return bed(synth, make, 0.22)


def house_bed(synth: Synth, seed: int) -> np.ndarray:
    """A house: a ticking clock and a soft fridge hum."""

    def make(d: float) -> np.ndarray:
        clock = synth.centre(ticks(synth, d, 1.0, 2400, 60))
        return (
            room_tone(synth, d, seed, 250, 0.05)
            + 0.15 * fridge(synth, d, seed)
            + 0.2 * clock
        )

    return bed(synth, make, 0.2)


def mansion_bed(synth: Synth, seed: int) -> np.ndarray:
    """A mansion: a big hall's deep air, a grandfather clock's slow
    echoing tock, and wind at the tall windows."""

    def make(d: float) -> np.ndarray:
        clock = synth.room_reverb(
            ticks(synth, d, 1.0, 900, 25), seed, 2.2, 0.4, predelay=0.03, mix=0.5
        )
        clock = norm(clock[: synth.length(d)])
        draught = wide(synth, lambda s: hiss(synth, d, s, 600, 1600), seed + 2)
        draught = draught * wobble(synth, d, seed + 3, 0.2, 0.0, 0.5)[:, None]
        return room_tone(synth, d, seed, 110, 0.1) + 0.25 * clock + 0.15 * draught

    return bed(synth, make, 0.25)


def studio_bed(synth: Synth, seed: int) -> np.ndarray:
    """A DIY recording studio: a computer fan, a faint electrical hum
    and a well-treated, dead-quiet room."""

    def make(d: float) -> np.ndarray:
        fan = wide(synth, lambda s: hiss(synth, d, s, 200, 2500), seed, width=0.3)
        whir = synth.centre(norm(synth.tone(140, d, harmonics=[0.3, 0.1])))
        mains = synth.centre(norm(synth.tone(60, d, harmonics=[0.5, 0.25])))
        return 0.5 * fan + 0.08 * whir + 0.05 * mains

    return bed(synth, make, 0.12)


# ==================================================================
# Events: short sounds that play now and then
# ==================================================================


def bird(synth: Synth, seed: int) -> np.ndarray:
    """A small bird: two to five quick chirps."""
    rng = np.random.default_rng(seed)
    count = int(rng.integers(2, 6))
    total = count * 0.13 + 0.1
    wave = np.zeros(synth.length(total))
    base = rng.uniform(2500, 4200)
    for number in range(count):
        length = rng.uniform(0.04, 0.09)
        up = rng.random() < 0.5
        start_hz, end_hz = (base, base * 1.4) if up else (base * 1.4, base)
        chirp = synth.sweep(start_hz, end_hz, length) * synth.swell(length)
        wave += synth.place(chirp, number * 0.13, total)
    return synth.finish(wave, 0.3)


def raptor(synth: Synth, seed: int) -> np.ndarray:
    """A bird of prey's far-off, falling cry."""
    rng = np.random.default_rng(seed)
    length = 0.7
    t = synth.time(length)
    pitch = rng.uniform(2000, 2500) * (1 - 0.3 * t / length)
    pitch *= 1 + 0.02 * np.sin(2 * np.pi * 9 * t)
    cry = np.sin(2 * np.pi * np.cumsum(pitch) / synth.sample_rate)
    cry *= synth.swell(length)
    echo = synth.room_reverb(cry, seed, 1.5, 0.3, early=0.2, predelay=0.05, mix=0.4)
    return synth.finish(echo, 0.22)


def rockfall(synth: Synth, seed: int) -> np.ndarray:
    """Little stones tumbling down a slope, far away."""
    rng = np.random.default_rng(seed)
    total = 1.4
    wave = np.zeros(synth.length(total))
    at = 0.0
    while at < total - 0.1:
        knock = synth.bandpass(synth.noise(0.04, int(rng.integers(1 << 30))), 700, 3500)
        knock *= synth.envelope(0.04, 120)
        wave += synth.place(knock * rng.uniform(0.3, 1.0), at, total)
        at += rng.uniform(0.03, 0.18)
    return synth.finish(synth.room_reverb(wave, seed, 1.2, 0.4, mix=0.4), 0.25)


def snow_flump(synth: Synth, seed: int) -> np.ndarray:
    """Snow sliding off a branch and landing with a soft flump."""
    length = 0.5
    wave = synth.lowpass(synth.noise(length, seed), 350) * synth.swell(length)
    return synth.finish(wave, 0.3)


def creak(synth: Synth, seed: int, low: float, high: float) -> np.ndarray:
    """
    A creak: a slowly bending pitch, rough like rubbing wood.

    Args:
        synth: The Synth.
        seed: Picks the bend.
        low: The lowest pitch, in hertz.
        high: The highest pitch, in hertz.

    Returns:
        The wave, peaking at 1.
    """

    rng = np.random.default_rng(seed)
    length = rng.uniform(0.4, 0.8)
    t = synth.time(length)
    start, end = rng.uniform(low, high, 2)
    rough = 0.5 + 0.5 * np.sign(np.sin(2 * np.pi * rng.uniform(25, 45) * t))
    tone = synth.sweep(start, end, length) * synth.swell(length) * rough
    return norm(synth.bandpass(tone, low * 0.8, high * 3))


def branch_creak(synth: Synth, seed: int) -> np.ndarray:
    """A tree branch creaking in the wind."""
    return synth.finish(creak(synth, seed, 180, 380), 0.2)


def floor_creak(synth: Synth, seed: int) -> np.ndarray:
    """A floorboard creaking somewhere in the house."""
    return synth.finish(creak(synth, seed, 300, 650), 0.18)


def gust(synth: Synth, seed: int) -> np.ndarray:
    """A gust of wind rushing past from one side to the other."""
    rng = np.random.default_rng(seed)
    length = 2.5
    wave = synth.lowpass(synth.noise(length, seed), 1300) * synth.swell(length)
    side = 1.0 if rng.random() < 0.5 else -1.0
    return synth.finish(pan_across(norm(wave), -0.8 * side, 0.8 * side), 0.4)


def car(synth: Synth, seed: int, wet: bool) -> np.ndarray:
    """
    A car driving past: an engine whose pitch drops as it passes, tyre
    noise, and a pan from one side to the other.

    Args:
        synth: The Synth.
        seed: Picks the car, its speed and its direction.
        wet: True for a wet road, with tyres hissing on water.

    Returns:
        The stereo wave.
    """

    rng = np.random.default_rng(seed)
    length = rng.uniform(3.0, 4.5)
    t = synth.time(length)
    pitch = rng.uniform(55, 85) * (1.08 - 0.16 * t / length)
    engine = np.sin(2 * np.pi * np.cumsum(pitch) / synth.sample_rate)
    engine = np.sign(engine) * np.abs(engine) ** 0.5  # a buzzier engine
    engine = synth.lowpass(engine, 900)
    tyres = hiss(synth, length, seed + 1, 300, 2000)
    if wet:
        tyres = 0.5 * tyres + hiss(synth, length, seed + 2, 2500, 8000)
    passing = synth.swell(length) ** 2
    wave = (0.6 * norm(engine) + 0.5 * norm(tyres)) * passing
    side = 1.0 if rng.random() < 0.5 else -1.0
    return synth.finish(pan_across(wave, -side, side), 0.45)


def dry_car(synth: Synth, seed: int) -> np.ndarray:
    """A car driving past on a dry road."""
    return car(synth, seed, wet=False)


def wet_car(synth: Synth, seed: int) -> np.ndarray:
    """A car driving past on a wet road."""
    return car(synth, seed, wet=True)


def horn(synth: Synth, seed: int) -> np.ndarray:
    """A car horn a few streets away."""
    rng = np.random.default_rng(seed)
    length = rng.uniform(0.25, 0.5)
    tone = synth.tone(410, length, harmonics=[0.6, 0.4, 0.3])
    tone += synth.tone(515, length, harmonics=[0.6, 0.4, 0.3])
    tone = synth.lowpass(tone, 1800) * synth.envelope(length, 1, attack=0.01)
    street = synth.room_reverb(tone, seed, 1.0, 0.5, early=0.6, mix=0.45)
    return synth.finish(street, 0.18)


def air_brakes(synth: Synth, seed: int) -> np.ndarray:
    """A bus or truck letting out its air brakes."""
    length = 0.7
    wave = synth.highpass(synth.noise(length, seed), 2500)
    wave *= synth.envelope(length, 5, attack=0.01)
    return synth.finish(wave, 0.2)


def thunder(synth: Synth, seed: int) -> np.ndarray:
    """Thunder: a crack, then a long rolling rumble."""
    rng = np.random.default_rng(seed)
    length = rng.uniform(4.0, 6.0)
    rolls = wobble(synth, length, seed, 2.5, 0.2, 1.0)
    body = rumble(synth, length, seed + 1, 140) * rolls
    body *= synth.envelope(length, 0.9, attack=rng.uniform(0.05, 0.4))
    crack = synth.highpass(synth.noise(0.3, seed + 2), 1500)
    crack *= synth.envelope(0.3, 14, attack=0.002)
    wave = norm(body) + rng.uniform(0.1, 0.5) * synth.place(crack, 0.0, length)
    return synth.finish(synth.centre(wave), 0.75)


def far_thunder(synth: Synth, seed: int) -> np.ndarray:
    """Thunder far away: no crack, just a low roll."""
    length = 4.0
    wave = rumble(synth, length, seed, 90) * synth.envelope(length, 1.0, attack=0.5)
    return synth.finish(wave, 0.4)


def door(synth: Synth, seed: int) -> np.ndarray:
    """A door closing in another room, muffled by the walls."""
    thud = synth.lowpass(synth.noise(0.25, seed), 220) + 0.5 * synth.tone(70, 0.25)
    thud *= synth.envelope(0.25, 18, attack=0.002)
    return synth.finish(thud, 0.3)


def far_door(synth: Synth, seed: int) -> np.ndarray:
    """A heavy door shutting far down an echoing hall."""
    thud = synth.lowpass(synth.noise(0.3, seed), 300) + 0.5 * synth.tone(60, 0.3)
    thud *= synth.envelope(0.3, 14, attack=0.002)
    hall = synth.room_reverb(thud, seed, 2.5, 0.4, predelay=0.04, mix=0.7)
    return synth.finish(hall, 0.3)


def clank(synth: Synth, seed: int) -> np.ndarray:
    """Something metal set down at the far end of a big room."""
    rng = np.random.default_rng(seed)
    ring = synth.bell(rng.uniform(600, 1100), 0.4, decay=12, brightness=0.5)
    return synth.finish(synth.room_reverb(ring, seed, 1.6, 0.5, mix=0.6), 0.2)


def pipes(synth: Synth, seed: int) -> np.ndarray:
    """Water pipes knocking in the walls."""
    rng = np.random.default_rng(seed)
    count = int(rng.integers(2, 5))
    total = count * 0.2 + 0.3
    wave = np.zeros(synth.length(total))
    for number in range(count):
        knock = synth.bell(rng.uniform(280, 340), 0.25, decay=25, brightness=0.6)
        wave += synth.place(knock, number * rng.uniform(0.12, 0.2), total)
    return synth.finish(synth.lowpass(wave, 1500), 0.18)


def mouse_click(synth: Synth, seed: int) -> np.ndarray:
    """A computer mouse clicking twice."""
    total = 0.25
    wave = np.zeros(synth.length(total))
    for at in (0.0, 0.12):
        click = synth.bandpass(synth.noise(0.015, seed), 2000, 7000)
        wave += synth.place(click * synth.envelope(0.015, 300, 0.0005), at, total)
    return synth.finish(wave, 0.2)


def typing(synth: Synth, seed: int) -> np.ndarray:
    """A short burst of typing on a keyboard."""
    rng = np.random.default_rng(seed)
    count = int(rng.integers(6, 16))
    total = count * 0.16 + 0.1
    wave = np.zeros(synth.length(total))
    at = 0.0
    for _ in range(count):
        key = synth.bandpass(synth.noise(0.03, int(rng.integers(1 << 30))), 1200, 6000)
        key *= synth.envelope(0.03, 150, 0.0005) * rng.uniform(0.5, 1.0)
        wave += synth.place(key, at, total)
        at += rng.uniform(0.07, 0.16)
    return synth.finish(wave, 0.18)


def guitar_pluck(synth: Synth, seed: int) -> np.ndarray:
    """
    Someone idly plucking a guitar string, made with the Karplus-Strong
    trick: a burst of noise fed round a short delay that softens it a
    little each time round, which rings like a string.
    """

    rng = np.random.default_rng(seed)
    pitch = float(rng.choice([82.4, 110.0, 146.8, 196.0, 246.9, 329.6]))
    delay = int(synth.sample_rate / pitch)
    length = 2.0
    burst = np.zeros(synth.length(length))
    burst[:delay] = rng.uniform(-1, 1, delay)
    feedback = np.zeros(delay + 2)
    feedback[0] = 1.0
    feedback[delay] = feedback[delay + 1] = -0.497
    string = signal.lfilter([1.0], feedback, burst)
    return synth.finish(synth.lowpass(string, 3000), 0.22)


def chair_creak(synth: Synth, seed: int) -> np.ndarray:
    """An office chair creaking as someone leans back."""
    return synth.finish(creak(synth, seed, 500, 900), 0.15)
