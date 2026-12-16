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
    murmur    a crowd talking, too far off to make out a word, made of
              filtered noise that comes and goes in syllables.
    beeps     runs of quick computer beeps, like the consoles in a
              science fiction film, for the labs, the spaceship and the
              factory.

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


def car(
    synth: Synth, seed: int, wet: bool, low: float = 55, high: float = 85
) -> np.ndarray:
    """
    A car driving past: an engine whose pitch drops as it passes, tyre
    noise, and a pan from one side to the other.

    Args:
        synth: The Synth.
        seed: Picks the car, its speed and its direction.
        wet: True for a wet road, with tyres hissing on water.
        low: The lowest engine pitch, in hertz.
        high: The highest engine pitch, in hertz.

    Returns:
        The stereo wave.
    """

    rng = np.random.default_rng(seed)
    length = rng.uniform(3.0, 4.5)
    t = synth.time(length)
    pitch = rng.uniform(low, high) * (1.08 - 0.16 * t / length)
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


# ==================================================================
# More building blocks, for the newer ambiences
# ==================================================================


def place_pan(wave: np.ndarray, pan: float) -> np.ndarray:
    """
    Turn a mono sound into stereo, placed at one spot.

    Args:
        wave: The mono wave.
        pan: -1 for left to 1 for right.

    Returns:
        The stereo wave.
    """

    angle = (pan + 1.0) * np.pi / 4
    return np.column_stack((wave * np.cos(angle), wave * np.sin(angle)))


def murmur(synth: Synth, d: float, seed: int, voices: int = 8) -> np.ndarray:
    """
    A crowd talking, too far off to make out a word. Each voice is noise
    filtered to its own range of speech, coming and going in syllables
    and phrases, placed somewhere around the player.

    Args:
        synth: The Synth.
        d: Seconds long.
        seed: Picks the voices.
        voices: How many people are talking.

    Returns:
        The stereo wave, peaking at 1.
    """

    rng = np.random.default_rng(seed)
    out = np.zeros((synth.length(d), 2))
    for number in range(voices):
        centre = rng.uniform(350, 1300)
        voice = synth.bandpass(
            synth.noise(d, seed + 10 + number), centre * 0.6, centre * 1.8, order=2
        )
        syllables = wobble(synth, d, seed + 50 + number, rng.uniform(3, 6)) ** 2
        phrases = wobble(synth, d, seed + 90 + number, 0.3)
        out += place_pan(norm(voice * syllables * phrases), rng.uniform(-0.8, 0.8))
    return norm(synth.lowpass(out, 3000))


def crickets(synth: Synth, d: float, seed: int, count: int = 4) -> np.ndarray:
    """
    Crickets in the grass: each one a high trill, chirping in little
    pulses at its own pace and its own spot.

    Args:
        synth: The Synth.
        d: Seconds long.
        seed: Picks the crickets.
        count: How many crickets.

    Returns:
        The stereo wave, peaking at 1.
    """

    rng = np.random.default_rng(seed)
    t = synth.time(d)
    out = np.zeros((len(t), 2))
    for _ in range(count):
        pitch = rng.uniform(3800, 5200)
        trill = (np.sin(2 * np.pi * rng.uniform(25, 40) * t) > 0).astype(float)
        every = rng.uniform(0.6, 1.2)
        chirp = ((t + rng.uniform(0, every)) % every) < rng.uniform(0.08, 0.16)
        voice = np.sin(2 * np.pi * pitch * t) * synth.lowpass(trill * chirp, 400)
        out += place_pan(voice * rng.uniform(0.4, 1.0), rng.uniform(-0.9, 0.9))
    return norm(out)


def beep(synth: Synth, pitch: float, length: float, square: bool = False) -> np.ndarray:
    """
    One flat computer beep with soft edges, so it never clicks.

    Args:
        synth: The Synth.
        pitch: Its pitch, in hertz.
        length: Seconds long.
        square: True for a buzzier, retro beep with odd harmonics.

    Returns:
        The wave.
    """

    harmonics = [0.0, 0.33, 0.0, 0.2] if square else []
    t = synth.time(length)
    edges = np.clip(t / 0.003, 0, 1) * np.clip((length - t) / 0.006, 0, 1)
    return synth.tone(pitch, length, harmonics=harmonics) * edges


def beeps(
    synth: Synth,
    seed: int,
    low: float,
    high: float,
    count: tuple[int, int] = (4, 10),
    square: bool = False,
) -> np.ndarray:
    """
    A run of quick computer beeps on notes of a scale, like a console in
    a science fiction film thinking out loud.

    Args:
        synth: The Synth.
        seed: Picks the tune.
        low: The lowest note, in hertz.
        high: The highest note, in hertz.
        count: The fewest and most beeps, the most not included.
        square: True for buzzier, retro beeps.

    Returns:
        The mono wave, peaking at 1.
    """

    rng = np.random.default_rng(seed)
    ratios = np.array([1, 9 / 8, 5 / 4, 3 / 2, 5 / 3, 2, 9 / 4, 5 / 2, 3])
    notes = low * ratios[low * ratios <= high]
    beeps_wanted = int(rng.integers(*count))
    parts = []
    for _ in range(beeps_wanted):
        length = float(rng.choice([0.04, 0.06, 0.06, 0.09, 0.12]))
        gap = float(rng.choice([0.0, 0.02, 0.03, 0.05]))
        parts.append((float(rng.choice(notes)), length, gap))
    total = sum(length + gap for _, length, gap in parts) + 0.02
    wave = np.zeros(synth.length(total))
    at = 0.0
    for pitch, length, gap in parts:
        wave += synth.place(beep(synth, pitch, length, square), at, total)
        at += length + gap
    return norm(wave)


def beep_bed(
    synth: Synth, d: float, seed: int, per_second: float, low: float, high: float
) -> np.ndarray:
    """
    Faint runs of beeps scattered through a bed, from machines all
    around the room.

    Args:
        synth: The Synth.
        d: Seconds long.
        seed: Where they land.
        per_second: How many runs a second.
        low: The lowest note, in hertz.
        high: The highest note, in hertz.

    Returns:
        The stereo wave, peaking at 1.
    """

    rng = np.random.default_rng(seed)
    out = np.zeros((synth.length(d), 2))
    for number in range(max(1, int(per_second * d))):
        run = beeps(synth, seed + 100 + number, low, high, (2, 6))
        run = synth.place(run * rng.uniform(0.3, 1.0), rng.uniform(0, d - 1), d)
        out += place_pan(run, rng.uniform(-0.8, 0.8))
    return norm(out)


def hum(synth: Synth, d: float, pitch: float, harmonics: list[float]) -> np.ndarray:
    """
    A steady electrical or mechanical hum, the same in both ears.

    Args:
        synth: The Synth.
        d: Seconds long.
        pitch: Its pitch, in hertz.
        harmonics: How loud each harmonic above it is.

    Returns:
        The stereo wave, peaking at 1.
    """

    return synth.centre(norm(synth.tone(pitch, d, harmonics=harmonics)))


def fans(synth: Synth, d: float, seed: int, count: int) -> np.ndarray:
    """
    Computer fans and air vents: soft whooshes, each a little different
    in pitch and drifting in level, spread around the room.

    Args:
        synth: The Synth.
        d: Seconds long.
        seed: Picks the fans.
        count: How many fans.

    Returns:
        The stereo wave, peaking at 1.
    """

    rng = np.random.default_rng(seed)
    out = np.zeros((synth.length(d), 2))
    for number in range(count):
        low = rng.uniform(150, 400)
        whoosh = hiss(synth, d, seed + number, low, low * rng.uniform(5, 9))
        whoosh *= wobble(synth, d, seed + 40 + number, 0.2, 0.8, 1.0)
        whir = synth.tone(rng.uniform(90, 240), d, harmonics=[0.3]) * 0.05
        out += place_pan(whoosh + whir, rng.uniform(-0.7, 0.7))
    return norm(out)


def pulses(
    synth: Synth, d: float, every: float, make: Callable[[int], np.ndarray]
) -> np.ndarray:
    """
    A sound repeated on a steady beat, like a machine or a train's
    wheels. Beds loop every 16 seconds, so every should divide 16
    evenly, or the beat stumbles at the seam.

    Args:
        synth: The Synth.
        d: Seconds long.
        every: Seconds between beats.
        make: Takes the beat's number and returns its mono wave.

    Returns:
        The mono wave, peaking at 1.
    """

    out = np.zeros(synth.length(d))
    for number, start in enumerate(np.arange(0.0, d, every)):
        out += synth.place(make(number), start, d)
    return norm(out)


def thump(synth: Synth, seed: int, pitch: float, length: float) -> np.ndarray:
    """
    A heavy, dull thump: a low tone falling fast, plus a puff of noise.

    Args:
        synth: The Synth.
        seed: The noise seed.
        pitch: Its starting pitch, in hertz.
        length: Seconds long.

    Returns:
        The wave, peaking at 1.
    """

    body = synth.sweep(pitch, pitch * 0.5, length, curve=3)
    body *= synth.envelope(length, 14, attack=0.002)
    puff = synth.lowpass(synth.noise(length, seed), 500)
    puff *= synth.envelope(length, 30, attack=0.001)
    return norm(body + 0.4 * puff)


# ==================================================================
# Newer outdoor beds
# ==================================================================


def park_bed(synth: Synth, seed: int) -> np.ndarray:
    """A public park: a breeze in the trees, a splashing fountain off to
    one side, and the city's hum far beyond the trees."""

    def make(d: float) -> np.ndarray:
        breeze = wobble(synth, d, seed, 0.2, 0.2, 0.7)
        leaves = wide(synth, lambda s: hiss(synth, d, s, 1200, 6000) * breeze, seed)
        splash = hiss(synth, d, seed + 1, 600, 7000)
        splash += 0.6 * bubbles(synth, d, seed + 2, 25, 400, 1400)
        fountain = place_pan(norm(splash), 0.5)
        city = synth.centre(
            norm(synth.lowpass(traffic_layers(synth, d, seed + 3)[:, 0], 350))
        )
        return 0.35 * leaves + 0.3 * fountain + 0.3 * city

    return bed(synth, make, 0.3)


def busy_street_bed(synth: Synth, seed: int) -> np.ndarray:
    """A busy street: heavy traffic close by, engines idling, and a crowd
    on the pavement."""

    def make(d: float) -> np.ndarray:
        idle = synth.lowpass(np.sign(synth.tone(38, d)) * 0.5, 200)
        idle = synth.centre(norm(idle) * wobble(synth, d, seed + 4, 0.15, 0.3, 1.0))
        return (
            traffic_layers(synth, d, seed)
            + 0.5 * traffic_layers(synth, d, seed + 7)
            + 0.25 * idle
            + 0.25 * murmur(synth, d, seed + 2, 6)
        )

    return bed(synth, make, 0.45)


def woods_bed(synth: Synth, seed: int) -> np.ndarray:
    """The woods: deep, dark and still, a slow wind high in the old trees
    and almost nothing else."""

    def make(d: float) -> np.ndarray:
        sway = wobble(synth, d, seed, 0.1, 0.1, 0.9) ** 1.5
        canopy = wide(synth, lambda s: hiss(synth, d, s, 400, 2500) * sway, seed)
        air = synth.centre(rumble(synth, d, seed + 1, 120))
        return 0.4 * canopy + 0.35 * air + 0.05 * crickets(synth, d, seed + 2, 2)

    return bed(synth, make, 0.25)


def field_bed(synth: Synth, seed: int) -> np.ndarray:
    """An open field: wind sweeping across wide grass, crickets all
    around, and nothing to echo off."""

    def make(d: float) -> np.ndarray:
        sweep = wobble(synth, d, seed, 0.15, 0.2, 1.0)
        grass = wide(synth, lambda s: hiss(synth, d, s, 1500, 7000) * sweep, seed)
        wind = wide(
            synth, lambda s: norm(synth.lowpass(synth.noise(d, s), 500)), seed + 1
        )
        return 0.3 * grass + 0.3 * wind + 0.22 * crickets(synth, d, seed + 2, 6)

    return bed(synth, make, 0.3)


def station_bed(synth: Synth, seed: int) -> np.ndarray:
    """A transit station: a crowd echoing under a high roof, engines
    idling at the bays, and the hum of the lights."""

    def make(d: float) -> np.ndarray:
        crowd = synth.room_reverb(murmur(synth, d, seed, 10), seed, 1.8, 0.5, mix=0.5)
        crowd = norm(crowd[: synth.length(d)])
        engines = synth.centre(rumble(synth, d, seed + 1, 140))
        return 0.55 * crowd + 0.35 * engines + 0.04 * hum(synth, d, 120, [0.4])

    return bed(synth, make, 0.35)


# ==================================================================
# Newer indoor beds
# ==================================================================


def programming_lab_bed(synth: Synth, seed: int) -> np.ndarray:
    """A programming lab: a row of computers' fans, the air conditioning,
    and machines beeping softly to themselves."""

    def make(d: float) -> np.ndarray:
        return (
            room_tone(synth, d, seed, 220, 0.05)
            + 0.5 * fans(synth, d, seed + 1, 5)
            + 0.05 * hum(synth, d, 60, [0.5, 0.25])
            + 0.08 * beep_bed(synth, d, seed + 2, 0.25, 1800, 4200)
        )

    return bed(synth, make, 0.16)


def gym_bed(synth: Synth, seed: int) -> np.ndarray:
    """A gymnasium: a huge, hard room with a booming ventilation system
    and far-off voices bouncing off the walls."""

    def make(d: float) -> np.ndarray:
        voices = synth.room_reverb(murmur(synth, d, seed, 4), seed, 1.8, 0.5, mix=0.7)
        voices = norm(voices[: synth.length(d)])
        return (
            room_tone(synth, d, seed + 1, 110, 0.15)
            + 0.06 * hum(synth, d, 55, [0.5])
            + 0.25 * voices
        )

    return bed(synth, make, 0.22)


def stadium_bed(synth: Synth, seed: int) -> np.ndarray:
    """An indoor stadium: thousands of people talking and stirring under
    the dome, rising and falling like waves."""

    def make(d: float) -> np.ndarray:
        swell = wobble(synth, d, seed, 0.15, 0.5, 1.0)
        roar = wide(synth, lambda s: hiss(synth, d, s, 300, 3500) * swell, seed)
        crowd = murmur(synth, d, seed + 1, 14)
        return (
            0.45 * roar
            + 0.6 * crowd
            + 0.2 * synth.centre(rumble(synth, d, seed + 2, 150))
        )

    return bed(synth, make, 0.4)


def shop_bed(synth: Synth, seed: int) -> np.ndarray:
    """A shop: freezers humming along the aisles, the air conditioning,
    and a few shoppers talking quietly."""

    def make(d: float) -> np.ndarray:
        freezers = fridge(synth, d, seed) + 0.5 * hum(synth, d, 180, [0.3])
        return (
            room_tone(synth, d, seed + 1, 200, 0.08)
            + 0.3 * freezers
            + 0.2 * murmur(synth, d, seed + 2, 4)
        )

    return bed(synth, make, 0.2)


# ==================================================================
# Special beds: inside vehicles and unusual places
# ==================================================================


def car_bed(synth: Synth, seed: int) -> np.ndarray:
    """Inside a car: the engine's drone through the floor, tyres on the
    road, and wind rushing past the windows."""

    def make(d: float) -> np.ndarray:
        rev = wobble(synth, d, seed, 0.1, 0.95, 1.05)
        pitch = 34 * rev
        engine = np.sin(2 * np.pi * np.cumsum(pitch) / synth.sample_rate)
        engine = synth.lowpass(np.sign(engine) * np.abs(engine) ** 0.6, 250)
        road = wide(synth, lambda s: rumble(synth, d, s, 500), seed + 1, width=0.4)
        wind = wide(synth, lambda s: hiss(synth, d, s, 800, 3000), seed + 2)
        return 0.4 * synth.centre(norm(engine)) + 0.6 * road + 0.12 * wind

    return bed(synth, make, 0.35)


def train_bed(synth: Synth, seed: int) -> np.ndarray:
    """Inside a train: a deep rumble, the wheels clacking over the rail
    joints, clack-clack, clack-clack, and the carriage swaying."""

    def clacks(number: int) -> np.ndarray:
        """One pair of wheels, then the next, over a rail joint."""
        one = synth.bandpass(synth.noise(0.08, seed + number), 300, 2200)
        one = norm(one * synth.envelope(0.08, 60, attack=0.001))
        one += 0.6 * thump(synth, seed + number, 90, 0.08)
        return synth.place(one, 0.0, 0.4) + 0.8 * synth.place(one, 0.22, 0.4)

    def make(d: float) -> np.ndarray:
        rumble_low = wide(synth, lambda s: rumble(synth, d, s, 300), seed, width=0.4)
        wheels = synth.centre(synth.lowpass(pulses(synth, d, 1.6, clacks), 2500))
        sway = wobble(synth, d, seed + 3, 0.2, 0.7, 1.0)[:, None]
        return (0.6 * rumble_low + 0.35 * wheels) * sway

    return bed(synth, make, 0.35)


def airplane_bed(synth: Synth, seed: int) -> np.ndarray:
    """Inside an airplane: the jet engines' steady roar, a thin whine,
    and air hissing from the vents above."""

    def make(d: float) -> np.ndarray:
        roar = wide(synth, lambda s: norm(synth.lowpass(synth.noise(d, s), 700)), seed)
        deep = synth.centre(rumble(synth, d, seed + 1, 200))
        whine = hum(synth, d, 420, [0.2])
        vents = wide(synth, lambda s: hiss(synth, d, s, 2500, 8000), seed + 2)
        return 0.6 * roar + 0.4 * deep + 0.03 * whine + 0.06 * vents

    return bed(synth, make, 0.4)


def spaceship_bed(synth: Synth, seed: int) -> np.ndarray:
    """A spaceship: a deep reactor hum that slowly beats, air recyclers
    breathing, and consoles chirping all around the bridge."""

    def make(d: float) -> np.ndarray:
        reactor = norm(synth.tone(45, d, [0.5, 0.2]) + synth.tone(45.5, d, [0.4]))
        breath = wobble(synth, d, seed, 0.25, 0.3, 1.0)
        air = wide(synth, lambda s: hiss(synth, d, s, 400, 2500) * breath, seed + 1)
        return (
            0.35 * synth.centre(reactor)
            + 0.25 * air
            + 0.1 * beep_bed(synth, d, seed + 2, 0.4, 900, 3200)
        )

    return bed(synth, make, 0.3)


def science_lab_bed(synth: Synth, seed: int) -> np.ndarray:
    """A science laboratory: a fume hood's steady rush, a fridge for
    samples, something bubbling, and instruments beeping."""

    def make(d: float) -> np.ndarray:
        hood = wide(synth, lambda s: hiss(synth, d, s, 300, 4000), seed, width=0.4)
        bubbling = place_pan(bubbles(synth, d, seed + 1, 8, 250, 700), -0.4)
        return (
            room_tone(synth, d, seed + 2, 250, 0.05)
            + 0.4 * hood
            + 0.2 * fridge(synth, d, seed + 3)
            + 0.15 * bubbling
            + 0.07 * beep_bed(synth, d, seed + 4, 0.2, 1500, 3000)
        )

    return bed(synth, make, 0.18)


def factory_bed(synth: Synth, seed: int) -> np.ndarray:
    """A factory: machines droning, a press stamping down every two
    seconds, and a conveyor belt rattling along."""

    def stamp(number: int) -> np.ndarray:
        """The press coming down: a heavy thump and a metal clank."""
        clank = synth.bell(320, 0.5, decay=10, brightness=0.6)
        return norm(thump(synth, seed + number, 70, 0.5) + 0.3 * clank)

    def make(d: float) -> np.ndarray:
        drone = hum(synth, d, 50, [0.6, 0.4, 0.2])
        press = synth.centre(pulses(synth, d, 2.0, stamp))
        rattle = wide(synth, lambda s: drops(synth, d, s, 60, 800, 3000), seed + 1)
        air = wide(synth, lambda s: rumble(synth, d, s, 400), seed + 2)
        return 0.15 * drone + 0.45 * press + 0.2 * rattle + 0.4 * air

    return bed(synth, make, 0.4)


# ==================================================================
# Newer events
# ==================================================================


def computer_beeps(synth: Synth, seed: int) -> np.ndarray:
    """A computer chattering in quick, high beeps."""
    return synth.finish(beeps(synth, seed, 1600, 4000), 0.14)


def console_chirp(synth: Synth, seed: int) -> np.ndarray:
    """A starship console: buzzy retro beeps, then a rising chirp."""
    run = beeps(synth, seed, 700, 2100, (3, 7), square=True)
    chirp = synth.sweep(900, 2400, 0.12) * synth.swell(0.12)
    wave = np.concatenate([run, np.zeros(synth.length(0.03)), chirp])
    return synth.finish(synth.lowpass(wave, 6000), 0.15)


def ready_beeps(synth: Synth, seed: int) -> np.ndarray:
    """A lab instrument saying it's done: two or three even beeps."""
    rng = np.random.default_rng(seed)
    pitch = float(rng.choice([1500, 1800, 2200]))
    count = int(rng.integers(2, 4))
    total = count * 0.22
    wave = np.zeros(synth.length(total))
    for number in range(count):
        wave += synth.place(beep(synth, pitch, 0.12), number * 0.22, total)
    return synth.finish(wave, 0.13)


def warning_beeps(synth: Synth, seed: int) -> np.ndarray:
    """A machine's warning, or a forklift backing up: slow, buzzy beeps."""
    rng = np.random.default_rng(seed)
    pitch = rng.uniform(950, 1100)
    count = int(rng.integers(3, 7))
    total = count * 0.5
    wave = np.zeros(synth.length(total))
    for number in range(count):
        wave += synth.place(beep(synth, pitch, 0.25, square=True), number * 0.5, total)
    return synth.finish(synth.lowpass(wave, 5000), 0.18)


def build_chime(synth: Synth, seed: int) -> np.ndarray:
    """A build finishing: two soft rising notes."""
    rng = np.random.default_rng(seed)
    low = float(rng.choice([660, 784, 880]))
    total = 0.7
    wave = synth.place(synth.bell(low, 0.5, decay=8, brightness=0.1), 0.0, total)
    wave += synth.place(
        synth.bell(low * 1.5, 0.5, decay=8, brightness=0.1), 0.14, total
    )
    return synth.finish(wave, 0.14)


def songbird(synth: Synth, seed: int) -> np.ndarray:
    """A meadow bird's song: a few long, sliding, flute-like notes."""
    rng = np.random.default_rng(seed)
    count = int(rng.integers(3, 6))
    total = count * 0.22 + 0.1
    wave = np.zeros(synth.length(total))
    pitch = rng.uniform(2600, 3400)
    for number in range(count):
        length = rng.uniform(0.12, 0.2)
        end = pitch * rng.uniform(0.7, 1.2)
        note = synth.sweep(pitch, end, length) * synth.swell(length)
        wave += synth.place(note, number * 0.22, total)
        pitch = end
    return synth.finish(wave, 0.26)


def owl(synth: Synth, seed: int) -> np.ndarray:
    """An owl, far off in the trees: hoo, hoo-hoo."""
    rng = np.random.default_rng(seed)
    pitch = rng.uniform(340, 420)
    total = 1.4
    wave = np.zeros(synth.length(total))
    for at, length in ((0.0, 0.35), (0.6, 0.18), (0.85, 0.4)):
        note = synth.sweep(pitch * 1.04, pitch * 0.96, length) * synth.swell(length)
        wave += synth.place(note, at, total)
    return synth.finish(synth.lowpass(wave, 1200), 0.22)


def woodpecker(synth: Synth, seed: int) -> np.ndarray:
    """A woodpecker drumming on a hollow trunk."""
    rng = np.random.default_rng(seed)
    count = int(rng.integers(10, 18))
    every = rng.uniform(0.045, 0.06)
    total = count * every + 0.1
    wave = np.zeros(synth.length(total))
    pitch = rng.uniform(900, 1400)
    for number in range(count):
        knock = synth.bell(pitch, 0.05, decay=90, brightness=0.3)
        fade = 1.0 - 0.5 * number / count
        wave += synth.place(knock * fade, number * every, total)
    return synth.finish(wave, 0.2)


def twig_snap(synth: Synth, seed: int) -> np.ndarray:
    """A twig snapping somewhere nearby."""
    crack = synth.highpass(synth.noise(0.04, seed), 1500)
    crack *= synth.envelope(0.04, 120, attack=0.0005)
    tail = synth.bandpass(synth.noise(0.12, seed + 1), 600, 3000)
    tail *= synth.envelope(0.12, 50, attack=0.001)
    return synth.finish(
        synth.place(crack, 0, 0.15) + 0.4 * synth.place(tail, 0.01, 0.15), 0.2
    )


def dog_bark(synth: Synth, seed: int) -> np.ndarray:
    """A dog barking a couple of times, across the park."""
    rng = np.random.default_rng(seed)
    count = int(rng.integers(1, 4))
    total = count * 0.35 + 0.1
    wave = np.zeros(synth.length(total))
    for number in range(count):
        length = 0.16
        pitch = rng.uniform(420, 600)
        voice = synth.sweep(pitch, pitch * 0.7, length)
        voice = np.sign(voice) * np.abs(voice) ** 0.4
        voice += 0.5 * synth.noise(length, seed + number)
        voice = synth.bandpass(voice, 300, 2500) * synth.envelope(length, 14, 0.008)
        wave += synth.place(voice, number * rng.uniform(0.28, 0.35), total)
    return synth.finish(synth.lowpass(wave, 2000), 0.2)


def bike_bell(synth: Synth, seed: int) -> np.ndarray:
    """A bicycle bell: ring ring."""
    rng = np.random.default_rng(seed)
    pitch = rng.uniform(2200, 2700)
    total = 0.8
    wave = np.zeros(synth.length(total))
    for at in (0.0, 0.16):
        wave += synth.place(synth.bell(pitch, 0.6, decay=7, brightness=0.6), at, total)
    return synth.finish(wave, 0.18)


def motorbike(synth: Synth, seed: int) -> np.ndarray:
    """A motorbike buzzing past."""
    return car(synth, seed, wet=False, low=110, high=160)


def crosswalk(synth: Synth, seed: int) -> np.ndarray:
    """A crosswalk's accessible signal: rapid ticks while it's safe to
    cross."""
    total = 4.0
    tick = synth.bandpass(synth.noise(0.012, seed), 900, 3000)
    tick = tick * synth.envelope(0.012, 250, attack=0.0005)
    wave = np.zeros(synth.length(total))
    for at in np.arange(0.0, total - 0.05, 0.11):
        wave += synth.place(tick, at, total)
    return synth.finish(wave, 0.16)


def distant_plane(synth: Synth, seed: int) -> np.ndarray:
    """A plane passing high overhead, a long soft roar."""
    length = 9.0
    roar = rumble(synth, length, seed, 450) * synth.swell(length)
    return synth.finish(synth.centre(roar), 0.22)


def pa_chime(synth: Synth, seed: int) -> np.ndarray:
    """A public address chime before an announcement: three falling
    notes ringing round a big hall."""
    total = 1.6
    wave = np.zeros(synth.length(total))
    for number, pitch in enumerate((784, 659, 523)):
        note = synth.bell(pitch, 0.9, decay=4, brightness=0.15)
        wave += synth.place(note, number * 0.35, total)
    hall = synth.room_reverb(wave, seed, 2.0, 0.5, predelay=0.03, mix=0.4)
    return synth.finish(hall, 0.2)


def train_arrives(synth: Synth, seed: int) -> np.ndarray:
    """A train pulling into the station, brakes squealing as it slows."""
    rng = np.random.default_rng(seed)
    length = 7.0
    t = synth.time(length)
    body = rumble(synth, length, seed, 250) * synth.swell(length)
    squeal_pitch = rng.uniform(2200, 3000) * (1 + 0.01 * np.sin(2 * np.pi * 6 * t))
    squeal = np.sin(2 * np.pi * np.cumsum(squeal_pitch) / synth.sample_rate)
    squeal *= np.clip((t - 3.5) / 1.5, 0, 1) * np.clip((length - t) / 1.0, 0, 1)
    side = 1.0 if rng.random() < 0.5 else -1.0
    wave = pan_across(norm(body) + 0.12 * squeal, -0.8 * side, 0.3 * side)
    return synth.finish(wave, 0.4)


def door_beeps(synth: Synth, seed: int) -> np.ndarray:
    """Doors about to close: quick, even beeps."""
    total = 1.2
    wave = np.zeros(synth.length(total))
    for number in range(4):
        wave += synth.place(beep(synth, 1050, 0.15), number * 0.3, total)
    return synth.finish(wave, 0.15)


def ball_bounce(synth: Synth, seed: int) -> np.ndarray:
    """A basketball being dribbled down the court."""
    rng = np.random.default_rng(seed)
    count = int(rng.integers(4, 9))
    every = rng.uniform(0.4, 0.5)
    total = count * every + 0.2
    wave = np.zeros(synth.length(total))
    for number in range(count):
        bounce = thump(synth, seed + number, rng.uniform(150, 180), 0.15)
        bounce += 0.3 * synth.bell(
            rng.uniform(380, 420), 0.15, decay=40, brightness=0.2
        )
        wave += synth.place(bounce, number * every, total)
    side = rng.uniform(-1, 1)
    return synth.finish(pan_across(norm(wave), side, -side * 0.5), 0.3)


def sneaker_squeak(synth: Synth, seed: int) -> np.ndarray:
    """Sneakers squeaking on a polished court."""
    rng = np.random.default_rng(seed)
    total = 0.5
    wave = np.zeros(synth.length(total))
    for number in range(int(rng.integers(1, 4))):
        length = rng.uniform(0.06, 0.12)
        low = rng.uniform(1200, 1800)
        squeak = synth.sweep(low, low * rng.uniform(1.2, 1.6), length)
        squeak *= 0.6 + 0.4 * np.sign(np.sin(2 * np.pi * 70 * synth.time(length)))
        squeak = synth.bandpass(squeak, 900, 5000) * synth.swell(length)
        wave += synth.place(squeak, number * rng.uniform(0.1, 0.15), total)
    return synth.finish(wave, 0.2)


def whistle(synth: Synth, seed: int) -> np.ndarray:
    """A coach's whistle: one sharp, trilling blast."""
    rng = np.random.default_rng(seed)
    length = rng.uniform(0.4, 0.8)
    t = synth.time(length)
    trill = 0.7 + 0.3 * np.sin(2 * np.pi * 32 * t)
    tone = synth.tone(rng.uniform(2700, 3000), length, [0.15]) * trill
    tone += 0.15 * hiss(synth, length, seed, 2000, 6000)
    return synth.finish(tone * synth.envelope(length, 1, attack=0.01), 0.25)


def cheer(synth: Synth, seed: int) -> np.ndarray:
    """The crowd cheering, swelling up and dying back down."""
    length = 5.0
    roar = synth.bandpass(synth.noise(length, seed), 300, 4000)
    roar = norm(roar) + 0.5 * murmur(synth, length, seed + 1, 12)[:, 0]
    envelope = np.clip(synth.time(length) / 0.6, 0, 1) * synth.envelope(length, 0.6, 0)
    return synth.finish(synth.centre(roar * envelope), 0.45)


def air_horn(synth: Synth, seed: int) -> np.ndarray:
    """An air horn blaring in the stands."""
    rng = np.random.default_rng(seed)
    length = rng.uniform(0.8, 1.4)
    tone = synth.tone(rng.uniform(280, 320), length, [0.8, 0.6, 0.5, 0.4, 0.3])
    tone = synth.lowpass(tone, 3000) * synth.envelope(length, 0.5, attack=0.02)
    return synth.finish(tone, 0.25)


def scanner_beep(synth: Synth, seed: int) -> np.ndarray:
    """A checkout scanner beeping as things are rung up."""
    rng = np.random.default_rng(seed)
    count = int(rng.integers(1, 4))
    total = count * rng.uniform(0.5, 0.9)
    wave = np.zeros(synth.length(total + 0.2))
    for number in range(count):
        wave += synth.place(beep(synth, 1800, 0.1), number * total / count, total + 0.2)
    return synth.finish(wave, 0.12)


def door_chime(synth: Synth, seed: int) -> np.ndarray:
    """The shop door's chime: ding-dong."""
    total = 1.4
    wave = synth.place(synth.bell(880, 0.9, decay=5, brightness=0.2), 0.0, total)
    wave += synth.place(synth.bell(698, 0.9, decay=5, brightness=0.2), 0.35, total)
    return synth.finish(wave, 0.18)


def cart_rattle(synth: Synth, seed: int) -> np.ndarray:
    """A shopping cart rattling past."""
    length = 2.0
    rattle = drops(synth, length, seed, 120, 900, 4000) * synth.swell(length)
    wheels = rumble(synth, length, seed + 1, 300) * synth.swell(length)
    rng = np.random.default_rng(seed)
    side = 1.0 if rng.random() < 0.5 else -1.0
    return synth.finish(pan_across(norm(rattle + 0.5 * wheels), -side, side), 0.2)


def turn_signal(synth: Synth, seed: int) -> np.ndarray:
    """The car's turn signal: tick, tock, tick, tock."""
    return synth.finish(ticks(synth, 3.0, 0.375, 1800, 90), 0.15)


def road_bump(synth: Synth, seed: int) -> np.ndarray:
    """The car going over a bump in the road."""
    total = 0.5
    one = thump(synth, seed, 60, 0.25)
    wave = synth.place(one, 0.0, total) + 0.7 * synth.place(one, 0.18, total)
    return synth.finish(synth.centre(wave), 0.3)


def truck_passes(synth: Synth, seed: int) -> np.ndarray:
    """A truck passing outside, muffled by the car's windows."""
    wave = car(synth, seed, wet=False, low=40, high=55)
    return synth.finish(synth.lowpass(wave, 500), 0.3)


def train_horn(synth: Synth, seed: int) -> np.ndarray:
    """The train's horn, from far up front."""
    length = 1.6
    chord = synth.tone(311, length, [0.5, 0.3]) + synth.tone(370, length, [0.5, 0.3])
    chord = synth.lowpass(chord, 1200) * synth.envelope(length, 0.8, attack=0.05)
    return synth.finish(chord, 0.18)


def cabin_chime(synth: Synth, seed: int) -> np.ndarray:
    """A cabin chime: one soft, high bong."""
    return synth.finish(synth.bell(988, 1.2, decay=3, brightness=0.1), 0.16)


def call_bell(synth: Synth, seed: int) -> np.ndarray:
    """A passenger's call bell: a single bright ding."""
    return synth.finish(synth.bell(1480, 0.8, decay=5, brightness=0.2), 0.12)


def door_whoosh(synth: Synth, seed: int) -> np.ndarray:
    """A sliding door hissing open on a spaceship."""
    length = 0.7
    t = synth.time(length)
    rush = synth.bandpass(synth.noise(length, seed), 500, 4000)
    rush *= np.sin(np.pi * np.clip(t / length, 0, 1)) ** 0.5 * np.exp(-3 * t)
    seal = synth.highpass(synth.noise(0.15, seed + 1), 3000)
    seal *= synth.envelope(0.15, 20, attack=0.005)
    return synth.finish(norm(rush) + 0.3 * synth.place(seal, 0.0, length), 0.22)


def glass_clink(synth: Synth, seed: int) -> np.ndarray:
    """Glassware clinking on a lab bench."""
    rng = np.random.default_rng(seed)
    total = 0.6
    wave = np.zeros(synth.length(total))
    for number in range(int(rng.integers(1, 3))):
        ring = synth.bell(rng.uniform(2800, 3800), 0.4, decay=14, brightness=0.4)
        wave += synth.place(ring, number * 0.15, total)
    return synth.finish(wave, 0.12)


def centrifuge(synth: Synth, seed: int) -> np.ndarray:
    """A centrifuge winding down, its whine falling away."""
    length = 3.0
    whine = synth.sweep(1400, 200, length, curve=1.5) * synth.envelope(
        length, 0.8, 0.01
    )
    rush = hiss(synth, length, seed, 300, 2000) * synth.envelope(length, 1.2, 0.01)
    return synth.finish(0.6 * whine + 0.3 * rush, 0.15)


def steam_hiss(synth: Synth, seed: int) -> np.ndarray:
    """A valve letting off a burst of steam."""
    rng = np.random.default_rng(seed)
    length = rng.uniform(0.8, 1.5)
    wave = synth.highpass(synth.noise(length, seed), 2000)
    return synth.finish(wave * synth.envelope(length, 2, attack=0.03), 0.2)


def clang(synth: Synth, seed: int) -> np.ndarray:
    """A heavy metal part dropped on the floor."""
    rng = np.random.default_rng(seed)
    ring = synth.bell(rng.uniform(250, 450), 1.0, decay=6, brightness=0.7)
    return synth.finish(ring + 0.5 * thump(synth, seed, 90, 1.0), 0.25)
