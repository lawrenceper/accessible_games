"""
The built-in footsteps: fifteen ground surfaces, each with walking,
running and landing sounds, all made with the Synth.

Every sound is named footstep.{kind}.{surface}, like
"footstep.walk.wood", "footstep.run.snow" or "footstep.land.metal".
kind is walk, run or land (a jump landing, both feet at once).

The first seven come from the earlier running game: gravel (the running
game's original path), rocks, wood, metal, tile, grass and concrete.
The other eight are new: sand, snow, mud, water, carpet, leaves, dirt
and ice.

Footsteps are built from a few ideas, the same way real ones work:

    A thud: the body's weight landing, a low pitch that falls fast,
    like a drum head settling.

    The surface's own voice on top: noise filtered to the surface's
    range (a scuff, a swish), short pitched rings for hard things like
    metal, tile and ice (modal synthesis), or clouds of tiny noise
    bursts for loose things like gravel, snow and leaves (granular
    synthesis).

    A walking step is a heel and then a lighter toe as the foot rolls
    forward. A running step is one quick, punchy strike on the ball of
    the foot. A landing is two thuds close together, both feet.

Every variant gets its own random generator, seeded from the surface,
the kind and the variant number, so its pitch, timing and loudness are
scattered with no pattern for the ear to learn, and the same variant
always sounds exactly the same.

Games don't call these recipes directly. register_footsteps in
footsteps.py registers the surfaces a game needs.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
from scipy import signal

from .synth import Synth

# The three kinds of step, in the order their seeds are numbered. A
# recipe gets seeds 0 to 999 for walking, 1000 to 1999 for running and
# 2000 to 2999 for landing, so one recipe makes all three.
KINDS = ("walk", "run", "land")
SEEDS_PER_KIND = 1000

# How loud each kind peaks, so no surface jumps out of the mix. The
# footsteps bus starts at 70 percent (the Footsteps volume setting), so
# steps are made louder by the same amount: at the default they sound
# exactly as they did before the setting, and at 100 percent a landing
# peaks at full volume without distorting.
FOOTSTEPS_DEFAULT_VOLUME = 0.7
PEAKS = {
    kind: peak / FOOTSTEPS_DEFAULT_VOLUME
    for kind, peak in {"walk": 0.55, "run": 0.6, "land": 0.7}.items()
}

# A recipe for one surface: takes the Synth and a seed, returns a wave.
StepRecipe = Callable[[Synth, int], np.ndarray]


# ==================================================================
# Shared helpers
# ==================================================================


def kind_and_variant(seed: int) -> tuple[str, int]:
    """
    Split a footstep seed into its kind and variant number.

    Args:
        seed: The seed the registry passed in.

    Returns:
        (kind, variant), like ("run", 3) for seed 1003.
    """

    return KINDS[seed // SEEDS_PER_KIND % len(KINDS)], seed % SEEDS_PER_KIND


def step_rng(surface: str, kind: str, variant: int) -> np.random.Generator:
    """
    A random generator for one surface, kind and variant. Seeded, so
    the game sounds the same every run, but no two variants share any
    noise or pattern.

    Args:
        surface: The surface's name.
        kind: walk, run or land.
        variant: The variant number.

    Returns:
        The generator.
    """

    surface_id = sum(ord(c) * (i + 1) for i, c in enumerate(surface))
    return np.random.default_rng([7919, surface_id, KINDS.index(kind), variant])


def scatter(rng: np.random.Generator, spread: float = 0.035) -> float:
    """
    A pitch factor scattered randomly around 1, about 3.5 percent either
    way by default, a little over half a semitone.

    Args:
        rng: The step's random generator.
        spread: How far it can stray, as a fraction.

    Returns:
        The pitch factor.
    """

    return float(np.exp(rng.uniform(-spread, spread)))


def new_seed(rng: np.random.Generator) -> int:
    """
    A fresh noise seed drawn from a step's own generator.

    Args:
        rng: The step's random generator.

    Returns:
        A seed for synth.noise.
    """

    return int(rng.integers(1, 2**31))


def shape(kind: str) -> tuple[float, float]:
    """
    The pitch factor and length for a kind of step. Running steps are
    higher and shorter, landings lower and longer.

    Args:
        kind: walk, run or land.

    Returns:
        (pitch factor, length in seconds).
    """

    return {"walk": (1.0, 0.26), "run": (1.25, 0.18), "land": (0.8, 0.5)}[kind]


def thud(
    synth: Synth, start_hz: float, end_hz: float, decay: float, length: float = 0.15
) -> np.ndarray:
    """
    The weight of a body landing: a low pitch falling fast.

    Args:
        synth: The Synth.
        start_hz: The pitch it starts at.
        end_hz: The pitch it falls to.
        decay: How fast it dies away.
        length: How long it lasts, in seconds.

    Returns:
        The wave.
    """

    return synth.sweep(start_hz, end_hz, length, curve=2.0) * synth.envelope(
        length, decay
    )


def burst(
    synth: Synth,
    seed: int,
    length: float,
    band: tuple[float, float],
    decay: float,
    attack: float = 0.002,
    order: int = 4,
) -> np.ndarray:
    """
    A short burst of noise filtered to a band: a scuff, a slap, a swish.

    Args:
        synth: The Synth.
        seed: The noise seed.
        length: How long it lasts, in seconds.
        band: The (low, high) frequencies it keeps, in hertz.
        decay: How fast it dies away.
        attack: How long it takes to rise, in seconds.
        order: How steep the filter's edges are.

    Returns:
        The wave.
    """

    noise = synth.filter(synth.noise(length, seed), "bandpass", band, order)
    return noise * synth.envelope(length, decay, attack)


def modes(
    synth: Synth,
    length: float,
    freqs: np.ndarray,
    amps: np.ndarray,
    decays: np.ndarray,
) -> np.ndarray:
    """
    Modal synthesis: a struck object rings at a set of pitches (its
    modes), each fading at its own rate. Pitches that aren't whole
    number multiples of each other are what make metal, glass and ice
    sound like themselves instead of like a musical note.

    Args:
        synth: The Synth.
        length: How long it lasts, in seconds.
        freqs: The pitches, in hertz.
        amps: How loud each pitch starts.
        decays: How fast each pitch dies away.

    Returns:
        The wave.
    """

    t = synth.time(length)
    out = np.zeros_like(t)
    for freq, amp, decay in zip(freqs, amps, decays, strict=True):
        if freq < synth.sample_rate * 0.45:
            out += amp * np.sin(2 * np.pi * freq * t) * np.exp(-decay * t)
    return out


def grains(
    synth: Synth,
    rng: np.random.Generator,
    times: np.ndarray,
    amps: np.ndarray,
    length: float,
    band: tuple[float, float],
    grain_decay: float,
) -> np.ndarray:
    """
    Granular synthesis: lots of tiny noise bursts (grains), one at each
    of times, all coloured by one band of frequencies. It's how loose
    things sound under a foot: hundreds of little contacts, too short
    and too many to hear one by one.

    Args:
        synth: The Synth.
        rng: The step's random generator.
        times: When each grain lands, in seconds.
        amps: How loud each grain is.
        length: How long the whole sound lasts, in seconds.
        band: The (low, high) frequencies the grains keep, in hertz.
        grain_decay: How fast each grain dies away. Higher is tinier.

    Returns:
        The wave.
    """

    n = synth.length(length)
    pulses = np.zeros(n)
    index = (np.asarray(times) * synth.sample_rate).astype(int)
    keep = (index >= 0) & (index < n)
    np.add.at(pulses, index[keep], np.asarray(amps)[keep])
    # Spread each pulse into a quick fade, then carve noise with it.
    fade = np.exp(-grain_decay * synth.time(6.0 / grain_decay))
    envelope = signal.fftconvolve(pulses, fade)[:n]
    noise = synth.filter(synth.noise(length, new_seed(rng)), "bandpass", band, 2)
    return noise * envelope


def crunch_times(
    rng: np.random.Generator, start: float, count: int, spread: float, length: float
) -> np.ndarray:
    """
    When the grains in one crunch land: bunched up right as the foot
    presses down, then thinning out as things settle.

    Args:
        rng: The step's random generator.
        start: When the crunch starts, in seconds.
        count: How many grains.
        spread: Roughly how long it takes to settle, in seconds.
        length: The whole sound's length, so no grain lands past it.

    Returns:
        The grain times.
    """

    times = start + rng.gamma(1.4, spread / 1.4, count)
    return times[times < length - 0.005]


def crunch(
    rng: np.random.Generator,
    parts: list[tuple[float, int, float, float]],
    length: float,
) -> tuple[np.ndarray, np.ndarray]:
    """
    The grain times and loudnesses for one or more crunches, with a few
    loud grains among many quiet ones, like real gravel or snow.

    Args:
        rng: The step's random generator.
        parts: A (start, grain count, spread, loudness) for each crunch.
        length: The whole sound's length.

    Returns:
        (times, amps) for grains().
    """

    times, amps = [], []
    for start, count, spread, loud in parts:
        when = crunch_times(rng, start, count, spread, length)
        times.append(when)
        amps.append(loud * rng.uniform(0.15, 1.0, len(when)) ** 2.5)
    return np.concatenate(times), np.concatenate(amps)


def heel_toe(
    synth: Synth,
    rng: np.random.Generator,
    make: Callable[[float, float], np.ndarray],
    kind: str,
    length: float,
    pitch: float,
) -> np.ndarray:
    """
    Put the strikes of a step together: a walking step is a heel then a
    lighter toe, a running step one strike, and a landing two strikes
    close together, one for each foot.

    Args:
        synth: The Synth.
        rng: The step's random generator.
        make: A function taking (pitch, loudness) that makes one strike.
        kind: walk, run or land.
        length: The whole sound's length, in seconds.
        pitch: The step's pitch factor.

    Returns:
        The wave.
    """

    wave = synth.place(make(pitch, 1.0), 0.0, length)
    if kind == "walk":
        toe_at = rng.uniform(0.085, 0.12)
        toe = make(pitch * 1.04, 0.45 * rng.uniform(0.8, 1.15))
        wave += synth.place(toe, toe_at, length)
    elif kind == "land":
        wave += synth.place(make(pitch * 0.96, 0.7), 0.035, length)
    return wave


# ==================================================================
# From the running game
# ==================================================================


def gravel(synth: Synth, seed: int) -> np.ndarray:
    """
    A gravel path, the running game's original footstep: a low heel
    thud, the sole scuffing the path, then a lighter toe tap. Running
    is one punchy forefoot strike with gravel crunch on top, and a
    landing is a cushioned double thud with crunch underneath.

    Args:
        synth: The Synth.
        seed: Which kind and variant (see kind_and_variant).

    Returns:
        The wave.
    """

    kind, variant = kind_and_variant(seed)
    rng = step_rng("gravel", kind, variant)
    pitch = scatter(rng)
    noise = new_seed(rng)

    if kind == "walk":
        length = 0.24
        toe_at = 0.09 * rng.uniform(0.9, 1.12)
        heel = thud(synth, 125 * pitch, 55 * pitch, 36, 0.13)
        scuff = burst(synth, noise, 0.11, (250, 1900), 38, 0.004)
        toe = burst(synth, noise + 50, 0.07, (450, 3000), 65)
        wave = (
            synth.place(heel, 0.0, length) * 0.9
            + synth.place(scuff, 0.006, length) * 0.5
            + synth.place(toe, toe_at, length) * 0.32 * rng.uniform(0.75, 1.2)
        )
    elif kind == "run":
        length = 0.14
        strike = thud(synth, 175 * pitch, 80 * pitch, 55, 0.08)
        grit = burst(synth, noise, 0.09, (800, 5000), 55, 0.001)
        rush = synth.highpass(synth.noise(0.14, noise + 50), 2000) * synth.swell(0.14)
        wave = (
            synth.place(strike, 0.0, length) * 0.8
            + synth.place(grit, 0.0, length) * 0.6
            + synth.place(rush, 0.0, length) * 0.08
        )
    else:
        length = 0.3
        land = synth.sweep(120 * pitch, 45 * pitch, 0.18, 2.0) * synth.envelope(
            0.18, 22
        )
        grit = burst(synth, noise, 0.15, (500, 4000), 30)
        wave = (
            synth.place(land, 0.0, length)
            + synth.place(land, 0.035, length) * 0.6
            + synth.place(grit, 0.0, length) * 0.45
        )
    return synth.finish(wave, PEAKS[kind])


def rocks(synth: Synth, seed: int) -> np.ndarray:
    """
    Loose rocks: a soft, muffled sole thud in a crunch of stones
    grinding and settling. The crunch is three layers of grains: dull
    knocks of stone on stone, a mid crunch, and a quiet high grit. It's
    all noise with no tones, so nothing rings, which would make the
    stones sound like plastic toy bricks.

    Args:
        synth: The Synth.
        seed: Which kind and variant (see kind_and_variant).

    Returns:
        The wave.
    """

    kind, variant = kind_and_variant(seed)
    pitch, length = shape(kind)
    rng = step_rng("rocks", kind, variant)
    pitch *= scatter(rng)
    length += 0.06  # stones keep settling a moment after the foot

    if kind == "walk":
        toe_at = rng.uniform(0.09, 0.12)
        parts = [(0.0, 70, 0.05, 1.0), (toe_at, 45, 0.045, 0.6)]
    elif kind == "run":
        parts = [(0.0, 80, 0.04, 1.0)]
    else:
        parts = [(0.0, 110, 0.07, 1.0), (0.035, 90, 0.11, 0.8)]
    times, amps = crunch(rng, parts, length)

    # Only the biggest contacts are heard as stone knocks.
    big = amps > np.quantile(amps, 0.7)
    knocks = grains(
        synth, rng, times[big], amps[big], length, (300 * pitch, 1100 * pitch), 420
    )
    middle = grains(synth, rng, times, amps, length, (900 * pitch, 3000 * pitch), 650)
    grit = grains(
        synth, rng, times, amps, length, (2800 * pitch, min(8000, 6500 * pitch)), 1100
    )

    # The sole itself: a dull, low press into the stones, no boom.
    press = synth.lowpass(synth.noise(0.12, new_seed(rng)), 380 * pitch)
    press *= synth.envelope(0.12, 38, 0.004)
    sole = thud(synth, 95 * pitch, 45 * pitch, 32, 0.12) * 0.6 + press * 1.4

    wave = synth.place(sole, 0.0, length) * 0.75
    if kind == "land":
        wave += synth.place(sole, 0.03, length) * 0.55
    wave += knocks * 1.3 + middle * 1.0 + grit * 0.28
    return synth.finish(synth.lowpass(wave, 7500), PEAKS[kind])


def wood(synth: Synth, seed: int) -> np.ndarray:
    """
    A wooden boardwalk: hollow, tonal knocks, with a faint creak of the
    boards on a walking step.

    Args:
        synth: The Synth.
        seed: Which kind and variant (see kind_and_variant).

    Returns:
        The wave.
    """

    kind, variant = kind_and_variant(seed)
    pitch, length = shape(kind)
    rng = step_rng("wood", kind, variant)
    pitch *= scatter(rng)
    decay = {"walk": 22, "run": 34, "land": 14}[kind]
    t = synth.time(length)

    def knock(noise: int, freq: float) -> np.ndarray:
        """One knock on the boards: two hollow pitches and a tap."""
        body = np.sin(2 * np.pi * freq * t) + 0.55 * np.sin(2 * np.pi * freq * 1.63 * t)
        body *= synth.envelope(length, decay)
        tap = burst(synth, noise, length, (400, 2000), 70)
        return body + tap * 0.4

    wave = knock(new_seed(rng), 190 * pitch)
    if kind == "walk":
        toe_at = 0.1 * rng.uniform(0.88, 1.12)
        toe = knock(new_seed(rng), 230 * pitch)
        wave += synth.place(toe, toe_at, length) * 0.45 * rng.uniform(0.75, 1.2)
        creak = synth.bandpass(synth.noise(0.1, new_seed(rng)), 800, 1200)
        wave += synth.place(creak * synth.swell(0.1), 0.05, length) * 0.12
    elif kind == "land":
        wave += synth.place(knock(new_seed(rng), 170 * pitch), 0.035, length) * 0.6
    return synth.finish(wave, PEAKS[kind])


# The steel walkway's own voice: the pitches it rings at, picked once
# so every step is clearly the same piece of metal. Spread unevenly,
# which is what reads as metal to the ear.
PLATE_MODES = np.sort(
    np.exp(np.random.default_rng(4242).uniform(np.log(260), np.log(6500), 18))
)


def metal_strike(
    synth: Synth, rng: np.random.Generator, pitch: float, amp: float, length: float
) -> np.ndarray:
    """
    One foot hitting a steel walkway. Each strike hits the plate in a
    slightly different spot, so the same pitches ring in a different
    balance. They're short, so it clangs instead of chiming.

    Args:
        synth: The Synth.
        rng: The step's random generator.
        pitch: The pitch factor.
        amp: How loud.
        length: How long, in seconds.

    Returns:
        The wave.
    """

    t = synth.time(length)
    freqs = PLATE_MODES * pitch * rng.uniform(0.985, 1.015, len(PLATE_MODES))
    amps = (freqs / 400.0) ** -0.45 * rng.uniform(0.2, 1.0, len(freqs))
    decays = (16 + freqs / 90.0) * rng.uniform(0.8, 1.3, len(freqs))
    ring = modes(synth, length, freqs, amps, decays) * np.clip(t / 0.0008, 0, 1)
    # The hard edge of the impact: a split-second bright noise burst.
    hit = burst(synth, new_seed(rng), length, (1200, 9000), 320, 0.0003)
    # Hollow space under the walkway: a short low boom.
    boom_hz = 110 * pitch * rng.uniform(0.92, 1.08)
    boom = np.sin(2 * np.pi * boom_hz * t) * synth.envelope(length, 26, 0.002)
    body = thud(synth, 150 * pitch, 65 * pitch, 42, length)
    return (ring * 0.32 + hit * 0.55 + boom * 0.3 + body * 0.55) * amp


def metal_rattle(
    synth: Synth,
    rng: np.random.Generator,
    pitch: float,
    count: int,
    start: float,
    spread: float,
    length: float,
) -> np.ndarray:
    """
    The grate shifting in its frame after the hit: a few tiny metal
    ticks at random moments. It's the clue that says walkway, not bell.

    Args:
        synth: The Synth.
        rng: The step's random generator.
        pitch: The pitch factor.
        count: How many ticks.
        start: When the first could come, in seconds.
        spread: Over how long they come, in seconds.
        length: The whole sound's length.

    Returns:
        The wave.
    """

    out = np.zeros(synth.length(length))
    high = PLATE_MODES[PLATE_MODES > 1800]
    for _ in range(count):
        picks = rng.choice(high, 3, replace=False) * pitch
        tick = modes(
            synth, 0.035, picks, rng.uniform(0.4, 1.0, 3), rng.uniform(180, 320, 3)
        )
        tick += (
            0.6
            * synth.highpass(synth.noise(0.035, new_seed(rng)), 3000)
            * (synth.envelope(0.035, 400))
        )
        when = start + rng.uniform(0, spread)
        out += synth.place(tick, when, length) * rng.uniform(0.08, 0.22)
    return out


def metal(synth: Synth, seed: int) -> np.ndarray:
    """
    A steel grate walkway: a short, dense clang, a low boom from the
    space underneath, and the grate rattling in its frame.

    Args:
        synth: The Synth.
        seed: Which kind and variant (see kind_and_variant).

    Returns:
        The wave.
    """

    kind, variant = kind_and_variant(seed)
    rng = step_rng("metal", kind, variant)
    pitch = shape(kind)[0] ** 0.5 * scatter(rng, 0.025)
    length = {"walk": 0.45, "run": 0.34, "land": 0.65}[kind]

    wave = metal_strike(synth, rng, pitch, 1.0, length)
    if kind == "walk":
        toe_at = rng.uniform(0.085, 0.115)
        wave += synth.place(
            metal_strike(synth, rng, pitch * 1.03, 0.4, length), toe_at, length
        )
        wave += metal_rattle(
            synth, rng, pitch, int(rng.integers(2, 5)), 0.02, 0.15, length
        )
    elif kind == "run":
        wave += metal_rattle(
            synth, rng, pitch, int(rng.integers(3, 6)), 0.012, 0.09, length
        )
    else:
        wave += synth.place(
            metal_strike(synth, rng, pitch * 0.97, 0.75, length), 0.035, length
        )
        wave += metal_rattle(
            synth, rng, pitch, int(rng.integers(6, 9)), 0.02, 0.22, length
        )
    return synth.finish(synth.lowpass(wave, 9000), PEAKS[kind] * 0.9)


def tile_click(
    synth: Synth, rng: np.random.Generator, pitch: float, amp: float, length: float
) -> np.ndarray:
    """
    A hard sole on glazed tile over a concrete slab: a split-second
    snap, a glassy sparkle too short to hear as a note, and a tight
    knock from the solid floor underneath.

    Args:
        synth: The Synth.
        rng: The step's random generator.
        pitch: The pitch factor.
        amp: How loud.
        length: How long, in seconds.

    Returns:
        The wave.
    """

    t = synth.time(length)
    snap = synth.highpass(synth.noise(length, new_seed(rng)), 1800)
    snap *= synth.envelope(length, 480, 0.0002)
    count = 7
    freqs = rng.uniform(2600, 7800, count) * pitch
    sparkle = modes(
        synth,
        length,
        freqs,
        rng.uniform(0.15, 0.45, count),
        rng.uniform(110, 230, count),
    )
    sparkle *= np.clip(t / 0.0004, 0, 1)
    knock = thud(synth, 300 * pitch, 150 * pitch, 75, length)
    body = burst(synth, new_seed(rng), length, (500, 2200), 140, 0.0005)
    return (snap * 0.9 + sparkle * 0.5 + knock * 0.55 + body * 0.35) * amp


def tile(synth: Synth, seed: int) -> np.ndarray:
    """
    A tiled hallway: hard clicks, a quick glassy sparkle, and the slap
    back of a room with hard walls, which is a big part of why tile
    sounds like tile.

    Args:
        synth: The Synth.
        seed: Which kind and variant (see kind_and_variant).

    Returns:
        The wave.
    """

    kind, variant = kind_and_variant(seed)
    rng = step_rng("tile", kind, variant)
    pitch = shape(kind)[0] ** 0.5 * scatter(rng, 0.03)
    length = {"walk": 0.36, "run": 0.28, "land": 0.5}[kind]

    wave = tile_click(synth, rng, pitch, 1.0, length)
    if kind == "walk":
        toe_at = rng.uniform(0.085, 0.12)
        wave += synth.place(
            tile_click(synth, rng, pitch * 1.05, 0.45, length), toe_at, length
        )
        scuff = synth.bandpass(synth.noise(0.06, new_seed(rng)), 2500, 7000)
        wave += synth.place(scuff * synth.swell(0.06), toe_at - 0.03, length) * 0.06
    elif kind == "run":
        # Forefoot strike, then the rest of the foot slapping flat.
        wave += synth.place(
            tile_click(synth, rng, pitch * 0.95, 0.3, length), 0.022, length
        )
    else:
        wave += synth.place(
            tile_click(synth, rng, pitch * 0.97, 0.7, length), 0.035, length
        )
        wave += synth.place(thud(synth, 150, 70, 35, 0.2), 0.0, length) * 0.5
    wave = synth.reverb(wave, new_seed(rng), size=0.16, decay=30.0, mix=0.16)
    return synth.finish(wave, PEAKS[kind])


def grass(synth: Synth, seed: int) -> np.ndarray:
    """
    Grass: soft swishes of blades brushing the foot, with almost no
    thud.

    Args:
        synth: The Synth.
        seed: Which kind and variant (see kind_and_variant).

    Returns:
        The wave.
    """

    kind, variant = kind_and_variant(seed)
    pitch, length = shape(kind)
    rng = step_rng("grass", kind, variant)
    pitch *= scatter(rng, 0.05)
    low, high = 1400 * pitch, min(9000, 7000 * pitch)
    decay = {"walk": 16, "run": 24, "land": 9}[kind]
    swish = burst(synth, new_seed(rng), length, (low, high), decay, 0.02)
    # Blades of grass brushing: a fast, uneven flutter in the swish.
    flutter = synth.lowpass(rng.uniform(0.3, 1.0, synth.length(length)), 60)
    wave = swish * flutter
    wave += synth.place(thud(synth, 90 * pitch, 45 * pitch, 30), 0.0, length) * 0.35
    if kind == "walk":
        second = burst(synth, new_seed(rng), 0.12, (2000, 7000), 30, 0.015)
        wave += synth.place(second, 0.1, length) * 0.4
    return synth.finish(wave, PEAKS[kind] * 0.85)


def concrete(synth: Synth, seed: int) -> np.ndarray:
    """
    Concrete: a flat, dry slap with a gritty scrape.

    Args:
        synth: The Synth.
        seed: Which kind and variant (see kind_and_variant).

    Returns:
        The wave.
    """

    kind, variant = kind_and_variant(seed)
    pitch, length = shape(kind)
    rng = step_rng("concrete", kind, variant)
    pitch *= scatter(rng)
    decay = {"walk": 70, "run": 95, "land": 50}[kind]
    slap = burst(synth, new_seed(rng), 0.07, (300, 5000), decay, 0.0008)
    wave = synth.place(slap, 0.0, length) * 0.8
    wave += synth.place(thud(synth, 140 * pitch, 60 * pitch, 45), 0.0, length) * 0.8
    if kind == "walk":
        scrape = burst(synth, new_seed(rng), 0.12, (1000, 4000), 25, 0.01)
        wave += synth.place(scrape, 0.03, length) * 0.25
    elif kind == "land":
        wave += synth.place(thud(synth, 110, 45, 22, 0.2), 0.035, length) * 0.6
    return synth.finish(wave, PEAKS[kind])


# ==================================================================
# New surfaces
# ==================================================================


def sand(synth: Synth, seed: int) -> np.ndarray:
    """
    Dry sand: a soft, sunk-in thud with a fine hiss of grains sliding
    away around the foot. No sharp edge at all, since sand gives way.

    Args:
        synth: The Synth.
        seed: Which kind and variant (see kind_and_variant).

    Returns:
        The wave.
    """

    kind, variant = kind_and_variant(seed)
    pitch, length = shape(kind)
    rng = step_rng("sand", kind, variant)
    pitch *= scatter(rng, 0.04)
    length += 0.05  # the sand keeps trickling a moment

    def press(tone: float, loud: float) -> np.ndarray:
        """The foot sinking in: a muffled low thud and a soft push."""
        sink = thud(synth, 85 * tone, 40 * tone, 26, 0.16)
        push = synth.lowpass(synth.noise(0.16, new_seed(rng)), 450 * tone)
        push *= synth.envelope(0.16, 24, 0.012)
        return (sink * 0.7 + push * 1.2) * loud

    wave = heel_toe(synth, rng, press, kind, length, pitch)
    # Fine grains sliding: many tiny, quiet grains, high and soft.
    count = {"walk": 260, "run": 200, "land": 380}[kind]
    times, amps = crunch(rng, [(0.005, count, 0.08, 1.0)], length)
    hiss = grains(synth, rng, times, amps**0.6, length, (1800 * pitch, 7000), 900)
    wave += hiss * 0.5
    return synth.finish(synth.lowpass(wave, 8000), PEAKS[kind] * 0.85)


def squeak(
    synth: Synth,
    rng: np.random.Generator,
    start: float,
    duration: float,
    pitch: float,
    length: float,
) -> np.ndarray:
    """
    The squeak of snow packing down. Snow squeaks because the crystals
    grab and slip against each other over and over, very fast, like a
    finger rubbing a wet glass. That's a steady train of tiny clicks,
    so close together they blur into a creaky tone, which speeds up as
    the foot presses harder and slows as it settles. The clicks swell in
    and out with the pressure instead of starting with a hit.

    Args:
        synth: The Synth.
        rng: The step's random generator.
        start: When the squeak starts, in seconds.
        duration: How long the foot keeps pressing, in seconds.
        pitch: The step's pitch factor.
        length: The whole sound's length.

    Returns:
        The wave.
    """

    times, amps = [], []
    at = 0.0
    while at < duration:
        progress = at / duration
        # Faster as the pressure builds, slower as it settles.
        rate = (150 + 120 * np.sin(np.pi * progress)) * pitch
        times.append(start + at)
        amps.append(np.sin(np.pi * progress) ** 1.5 * rng.uniform(0.6, 1.0))
        at += rng.uniform(0.75, 1.25) / rate
    band = (900 * pitch, 2800 * pitch)
    return grains(synth, rng, np.array(times), np.array(amps), length, band, 1400)


def snow(synth: Synth, seed: int) -> np.ndarray:
    """
    Packed snow: a soft, slow squeak as the snow compresses under the
    foot, over a muffled, fluffy press and a cushioned thud. Unlike
    gravel and rocks, there are no hard knocks or high grit, and the
    sound swells in instead of starting with a hit.

    Args:
        synth: The Synth.
        seed: Which kind and variant (see kind_and_variant).

    Returns:
        The wave.
    """

    kind, variant = kind_and_variant(seed)
    pitch, length = shape(kind)
    rng = step_rng("snow", kind, variant)
    pitch *= scatter(rng, 0.04)
    length += 0.1

    # (start, how long the foot presses, loudness) for each squeak.
    if kind == "walk":
        toe_at = rng.uniform(0.12, 0.15)
        presses = [(0.0, rng.uniform(0.15, 0.19), 1.0), (toe_at, 0.11, 0.55)]
    elif kind == "run":
        presses = [(0.0, rng.uniform(0.09, 0.12), 1.0)]
    else:
        presses = [(0.0, 0.24, 1.0), (0.04, 0.22, 0.8)]

    wave = np.zeros(synth.length(length))
    for start, duration, loud in presses:
        wave += squeak(synth, rng, start, duration, pitch, length) * loud
        # The fluffy press: soft, dull noise swelling with the squeak.
        fluff = synth.lowpass(synth.noise(duration, new_seed(rng)), 1200 * pitch)
        wave += synth.place(fluff * synth.swell(duration), start, length) * 0.35 * loud
    cushion = thud(synth, 85 * pitch, 42 * pitch, 26, 0.16)
    wave += synth.place(cushion, 0.0, length) * 0.15
    return synth.finish(synth.lowpass(wave, 6000), PEAKS[kind] * 0.9)


def wet_slide(
    synth: Synth,
    rng: np.random.Generator,
    centres: list[float],
    step: float,
    length: float,
) -> np.ndarray:
    """
    A wet, mouth-like sound whose resonance slides from one pitch to
    another, the "schlup" of mud. It's noise through a row of narrow
    bands, one for each centre, each swelling in a little after the one
    before, so the ear hears one resonance gliding along the row. Going
    down sounds like a foot squelching in, going up like it sucking out.

    Args:
        synth: The Synth.
        rng: The step's random generator.
        centres: The band centres in hertz, in the order they sound.
        step: Seconds between one band and the next.
        length: The whole sound's length.

    Returns:
        The wave.
    """

    out = np.zeros(synth.length(length))
    swell = step * 3
    for number, centre in enumerate(centres):
        band = synth.filter(
            synth.noise(swell, new_seed(rng)),
            "bandpass",
            (centre / 1.25, centre * 1.25),
            order=2,
        )
        out += synth.place(band * synth.swell(swell), number * step, length)
    return out


def mud(synth: Synth, seed: int) -> np.ndarray:
    """
    Thick, wet mud. There are no pitched bubbles, which made the first
    version sound like something boiling.

    Walking is slow: a heavy, soft press with a wet squelch as the foot
    sinks in, its resonance sliding down, then a long suck as the foot
    pulls back out, sliding up.

    Running is quick and sharp, so it can't be mistaken for walking: a
    hard, wet slap as the foot hits the mud, flecks of mud spattering
    around it, and a short, fast yank as the foot tears back out.

    Args:
        synth: The Synth.
        seed: Which kind and variant (see kind_and_variant).

    Returns:
        The wave.
    """

    kind, variant = kind_and_variant(seed)
    pitch, length = shape(kind)
    rng = step_rng("mud", kind, variant)
    pitch *= scatter(rng, 0.05)

    if kind == "run":
        return mud_run(synth, rng, pitch)

    length += 0.25

    def squelch(tone: float, loud: float) -> np.ndarray:
        """The foot sinking in slowly: a dull press and a falling squelch."""
        centres = [c * tone for c in (950, 760, 600, 470, 370, 300)]
        wet = wet_slide(synth, rng, centres, 0.03, 0.3)
        press = thud(synth, 75 * tone, 35 * tone, 16, 0.3)
        return (wet * 1.0 + press * 0.55) * loud

    wave = heel_toe(synth, rng, squelch, kind, length, pitch)
    if kind == "walk":
        # Pulling the foot back out: a long, rising suck.
        out_at = rng.uniform(0.21, 0.25)
        centres = [c * pitch for c in (250, 310, 390, 480, 590, 720)]
        suck = wet_slide(synth, rng, centres, 0.035, length)
        wave += synth.place(suck, out_at, length) * 2.2
    return synth.finish(synth.lowpass(wave, 3500), PEAKS[kind] * 0.9)


def mud_run(synth: Synth, rng: np.random.Generator, pitch: float) -> np.ndarray:
    """
    A running step in mud: a hard, wet slap, spatter, and a quick yank
    out. Everything happens in about a quarter of a second.

    Args:
        synth: The Synth.
        rng: The step's random generator.
        pitch: The step's pitch factor.

    Returns:
        The wave.
    """

    length = 0.3
    # The slap: the foot smacking the wet surface, with a sharp edge.
    slap = burst(synth, new_seed(rng), 0.08, (350 * pitch, 2400 * pitch), 48, 0.001)
    hit = thud(synth, 110 * pitch, 50 * pitch, 32, 0.12)
    wet = wet_slide(synth, rng, [c * pitch for c in (900, 650, 450)], 0.012, 0.1)
    wave = synth.place(slap, 0.0, length) * 1.0
    wave += synth.place(hit, 0.0, length) * 0.6
    wave += synth.place(wet, 0.0, length) * 0.8

    # Spatter: little flecks of mud landing around the foot.
    for _ in range(int(rng.integers(5, 9))):
        size = rng.uniform(0.006, 0.018)
        fleck = burst(synth, new_seed(rng), size, (900, 3500), 260, 0.0005)
        wave += synth.place(fleck, rng.uniform(0.02, 0.13), length) * rng.uniform(
            0.15, 0.4
        )

    # The yank: a short, fast suck as the foot tears out.
    centres = [c * pitch for c in (300, 420, 580, 780)]
    yank = wet_slide(synth, rng, centres, 0.014, 0.1)
    wave += synth.place(yank, rng.uniform(0.11, 0.14), length) * 1.6
    return synth.finish(synth.lowpass(wave, 4500), PEAKS["run"] * 0.9)


def water(synth: Synth, seed: int) -> np.ndarray:
    """
    Wading through shallow water: the leg pushing through it makes a
    soft, low slosh that swells in, and the water bubbles and gurgles
    most while the leg is moving, so the bubbles bunch up with the
    slosh instead of coming at random. The foot on the bottom is only a
    faint thud, since the water is louder than the step. Running and
    landing add a bright splash of spray.

    Args:
        synth: The Synth.
        seed: Which kind and variant (see kind_and_variant).

    Returns:
        The wave.
    """

    kind, variant = kind_and_variant(seed)
    rng = step_rng("water", kind, variant)
    pitch = scatter(rng, 0.05)
    length = {"walk": 0.6, "run": 0.45, "land": 0.75}[kind]

    # The slosh: water pushed aside by the leg, swelling in, then away.
    attack = {"walk": 0.08, "run": 0.035, "land": 0.02}[kind]
    decay = {"walk": 7, "run": 10, "land": 6}[kind]
    low, high = (220 * pitch, 1300 * pitch) if kind == "walk" else (300, 2200)
    slosh = burst(synth, new_seed(rng), length, (low, high), decay, attack, order=2)
    wave = slosh * 0.8

    # Bubbles, bunched around the slosh's loudest moment. Each is a
    # quick sine that rises in pitch as it dies, the way a real bubble
    # rings as it pops. Bigger bubbles are lower.
    count = {"walk": 26, "run": 22, "land": 40}[kind]
    when = attack * 0.5 + rng.gamma(1.5, 1 / decay / 1.5, count)
    for at in when[when < length - 0.06]:
        size = rng.uniform(0.015, 0.045)
        freq = rng.uniform(380, 1500) * pitch
        bubble = synth.sweep(freq, freq * rng.uniform(1.2, 1.6), size, curve=0.7)
        bubble *= synth.envelope(size, 95, 0.002)
        wave += synth.place(bubble, at, length) * rng.uniform(0.04, 0.14)

    # The foot meeting the bottom: faint, under the water.
    wave += (
        synth.place(thud(synth, 80 * pitch, 40 * pitch, 28, 0.15), 0.0, length) * 0.2
    )
    if kind != "walk":
        spray = burst(synth, new_seed(rng), length, (1500, 6500), 18, 0.004)
        wave += spray * (0.3 if kind == "run" else 0.45)
    return synth.finish(wave, PEAKS[kind] * 0.85)


def carpet(synth: Synth, seed: int) -> np.ndarray:
    """
    Carpet: a soft, padded thump with a faint fabric brush and no hard
    edge or high end, so it's the quietest, dullest surface.

    Args:
        synth: The Synth.
        seed: Which kind and variant (see kind_and_variant).

    Returns:
        The wave.
    """

    kind, variant = kind_and_variant(seed)
    pitch, length = shape(kind)
    rng = step_rng("carpet", kind, variant)
    pitch *= scatter(rng)

    def pad(tone: float, loud: float) -> np.ndarray:
        """One padded thump and the fibres brushing."""
        body = thud(synth, 105 * tone, 50 * tone, 40, 0.12)
        brush = burst(
            synth, new_seed(rng), 0.09, (300 * tone, 1600 * tone), 40, 0.008, 2
        )
        return (body + synth.place(brush, 0.0, 0.12) * 0.5) * loud

    wave = heel_toe(synth, rng, pad, kind, length, pitch)
    return synth.finish(synth.lowpass(wave, 2500), PEAKS[kind] * 0.75)


def leaves(synth: Synth, seed: int) -> np.ndarray:
    """
    Dry fallen leaves: a crackly, papery crunch of sparse, bright grains
    with a rustling swish, over a soft forest-floor thud.

    Args:
        synth: The Synth.
        seed: Which kind and variant (see kind_and_variant).

    Returns:
        The wave.
    """

    kind, variant = kind_and_variant(seed)
    pitch, length = shape(kind)
    rng = step_rng("leaves", kind, variant)
    pitch *= scatter(rng, 0.05)
    length += 0.08

    if kind == "walk":
        toe_at = rng.uniform(0.09, 0.13)
        parts = [(0.0, 55, 0.07, 1.0), (toe_at, 40, 0.06, 0.7)]
    elif kind == "run":
        parts = [(0.0, 60, 0.05, 1.0)]
    else:
        parts = [(0.0, 90, 0.09, 1.0), (0.035, 70, 0.1, 0.8)]
    times, amps = crunch(rng, parts, length)

    # Crackles: few, bright, very short grains, the papery snaps.
    crackle = grains(synth, rng, times, amps, length, (2200 * pitch, 8500), 1500)
    crumple = grains(synth, rng, times, amps, length, (900 * pitch, 2600 * pitch), 700)
    rustle = burst(synth, new_seed(rng), length, (1500 * pitch, 6000), 10, 0.03)
    floor = thud(synth, 95 * pitch, 45 * pitch, 32, 0.13)
    wave = synth.place(floor, 0.0, length) * 0.4
    wave += crackle * 1.2 + crumple * 0.6 + rustle * 0.12
    return synth.finish(wave, PEAKS[kind] * 0.85)


def dirt(synth: Synth, seed: int) -> np.ndarray:
    """
    A packed dirt path: a dull, earthy thud and a short, dark scuff with
    a little grit, softer and lower than concrete.

    Args:
        synth: The Synth.
        seed: Which kind and variant (see kind_and_variant).

    Returns:
        The wave.
    """

    kind, variant = kind_and_variant(seed)
    pitch, length = shape(kind)
    rng = step_rng("dirt", kind, variant)
    pitch *= scatter(rng)

    def step(tone: float, loud: float) -> np.ndarray:
        """One earthy step: a dull thud and a dark scuff."""
        body = thud(synth, 115 * tone, 50 * tone, 38, 0.13)
        scuff = burst(synth, new_seed(rng), 0.1, (200 * tone, 1500 * tone), 42, 0.004)
        return (body * 0.9 + synth.place(scuff, 0.0, 0.13) * 0.6) * loud

    wave = heel_toe(synth, rng, step, kind, length, pitch)
    times, amps = crunch(rng, [(0.003, 25, 0.04, 1.0)], length)
    wave += (
        grains(synth, rng, times, amps, length, (1000 * pitch, 3200 * pitch), 700) * 0.4
    )
    return synth.finish(synth.lowpass(wave, 4000), PEAKS[kind])


def ice(synth: Synth, seed: int) -> np.ndarray:
    """
    Ice: a hard, glassy click with a high, cold ring, a hollow tock from
    the frozen sheet, and the hiss of a sole slipping a little. A
    landing makes the ice crack.

    Args:
        synth: The Synth.
        seed: Which kind and variant (see kind_and_variant).

    Returns:
        The wave.
    """

    kind, variant = kind_and_variant(seed)
    rng = step_rng("ice", kind, variant)
    pitch = shape(kind)[0] ** 0.5 * scatter(rng, 0.03)
    length = {"walk": 0.38, "run": 0.3, "land": 0.6}[kind]
    t = synth.time(length)

    def click(tone: float, loud: float) -> np.ndarray:
        """One hard click on the ice, with its cold, glassy ring."""
        snap = synth.highpass(synth.noise(length, new_seed(rng)), 2500)
        snap *= synth.envelope(length, 600, 0.0002)
        count = 5
        freqs = rng.uniform(3500, 9500, count) * tone
        ring = modes(
            synth,
            length,
            freqs,
            rng.uniform(0.2, 0.5, count),
            rng.uniform(45, 90, count),
        )
        ring *= np.clip(t / 0.0004, 0, 1)
        tock = thud(synth, 420 * tone, 230 * tone, 70, length)
        return (snap * 0.8 + ring * 0.35 + tock * 0.45) * loud

    wave = heel_toe(synth, rng, click, kind, length, pitch)
    # The sole slipping: a thin, quick hiss right after contact.
    slip = synth.bandpass(synth.noise(0.08, new_seed(rng)), 4000, 9500)
    wave += synth.place(slip * synth.swell(0.08), 0.01, length) * 0.08
    if kind == "land":
        # A crack running through the ice: a fast rattle of high grains.
        times, amps = crunch(rng, [(0.05, 45, 0.06, 1.0)], length)
        wave += grains(synth, rng, times, amps, length, (1800, 6000), 1300) * 0.6
    return synth.finish(wave, PEAKS[kind] * 0.9)


# Every surface, its recipe, and a sentence for the sound tutorial.
SURFACES: dict[str, tuple[StepRecipe, str]] = {
    "gravel": (gravel, "A gravel path, crunching underfoot."),
    "rocks": (rocks, "Loose rocks and stones grinding and settling."),
    "wood": (wood, "Hollow wooden boards, like a boardwalk or a deck."),
    "metal": (metal, "A steel grate walkway that clangs and rattles."),
    "tile": (tile, "Hard tile in a room with hard walls."),
    "grass": (grass, "Soft grass swishing against your feet."),
    "concrete": (concrete, "Flat, dry concrete with a gritty scrape."),
    "sand": (sand, "Dry sand that gives way softly underfoot."),
    "snow": (snow, "Packed snow, squeaking and crunching."),
    "mud": (mud, "Thick, wet mud that squelches and sucks at your feet."),
    "water": (water, "Shallow water, splashing with every step."),
    "carpet": (carpet, "Soft carpet, padded and quiet."),
    "leaves": (leaves, "Dry fallen leaves, crackling and rustling."),
    "dirt": (dirt, "A packed dirt path, dull and earthy."),
    "ice": (ice, "Hard, slippery ice with a cold, glassy click."),
}
