"""
The Synth: sound recipes built from plain math.

A Synth knows one sample rate, the number of tiny volume snapshots
per second that make up a sound (44,100 by default, like a CD). Every
method hands back a NumPy array of samples at that rate, so whatever
it makes is ready for the mixer to play.

Mono sounds are one long column of numbers between -1 and 1. Stereo
sounds are two columns side by side, left then right.

The building blocks came from the accessible running game's synth.py.
A quick vocabulary, for anyone tweaking recipes:

    envelope  how loud a sound is over time. "decay" means it starts
              loud and fades away, like a struck bell.
    noise     random samples. Raw noise sounds like static; filtered
              noise sounds like wind, scuffs, crunches, or breath.
    lowpass   keep the low frequencies: dull, muffled, thuddy.
    highpass  keep the high frequencies: thin, crisp, hissy.
    bandpass  keep a middle range: like hearing through a tube.
    sweep     a tone whose pitch slides, like a "boing" or a "whoosh".

Everything that uses noise takes a seed, a number that picks which
random noise you get. The same seed always gives exactly the same
sound, so players can learn to recognise it.

A tiny recipe, a soft menu blip:

    synth = Synth()
    blip = synth.tone(800, 0.06, harmonics=[0.3])
    blip = blip * synth.envelope(0.06, decay=55, attack=0.001)
    blip = synth.finish(blip, volume=0.3)
"""

from collections.abc import Callable, Sequence

import numpy as np
from scipy import signal

from . import reverb

DEFAULT_SAMPLE_RATE = 44100

# How long the click-free fades at each end of a finished sound are.
FADE_SECONDS = 0.004


class Synth:
    """
    The building blocks for making sounds out of math. Every method
    returns a NumPy wave of floats, mostly between -1 and 1.
    """

    def __init__(self, sample_rate: int = DEFAULT_SAMPLE_RATE) -> None:
        """
        Make a Synth.

        Args:
            sample_rate: Samples a second. It should match the Mixer's.
        """

        self.sample_rate = int(sample_rate)

    # ---------- time and raw material ----------

    def length(self, duration: float) -> int:
        """How many samples last this many seconds (always at least one)."""
        return max(1, round(self.sample_rate * duration))

    def time(self, duration: float) -> np.ndarray:
        """
        The moment, in seconds, of every sample in a sound this long:
        0, then 1/44100, then 2/44100, and so on. Most recipes start here.
        """

        return np.arange(self.length(duration)) / self.sample_rate

    def noise(self, duration: float, seed: int) -> np.ndarray:
        """
        White noise: every sample a random number between -1 and 1.
        On its own it's harsh static. Filtered, it becomes wind, rain,
        breath, gravel or a scuff.
        """

        rng = np.random.default_rng(seed)
        return rng.uniform(-1.0, 1.0, self.length(duration))

    def tone(
        self, freq: float, duration: float, harmonics: Sequence[float] = ()
    ) -> np.ndarray:
        """
        A sine wave at freq hertz, the purest possible beep.

        harmonics adds quieter copies at whole-number multiples of the
        pitch, which make a tone richer, like moving from a flute toward
        a clarinet. harmonics=[0.3] adds the octave above at 30 percent;
        harmonics=[0.5, 0.25] adds the octave at half volume and the
        next harmonic up at a quarter.
        """

        t = self.time(duration)
        wave = np.sin(2 * np.pi * freq * t)
        for number, amount in enumerate(harmonics, start=2):
            if freq * number < self.sample_rate / 2:
                wave += amount * np.sin(2 * np.pi * freq * number * t)
        return wave

    # ---------- filters ----------

    def filter(
        self,
        wave: np.ndarray,
        kind: str,
        cutoff: float | tuple[float, float],
        order: int = 4,
    ) -> np.ndarray:
        """
        A Butterworth filter, the smoothest kind: it never adds ringing
        or a hump, it just turns frequencies past the cutoff down.

        kind is "lowpass", "highpass" or "bandpass". For bandpass,
        cutoff is a (low, high) pair in hertz. order is how steep the
        edge is: 2 is a gentle slope, 4 is firm, 8 is like a wall.
        Works on mono and stereo alike.
        """

        sos = signal.butter(
            order,
            self._safe_cutoff(cutoff),
            btype=kind,
            fs=self.sample_rate,
            output="sos",
        )
        return signal.sosfilt(sos, wave, axis=0)

    def lowpass(self, wave: np.ndarray, cutoff: float, order: int = 4) -> np.ndarray:
        """Keep what's below cutoff hertz: duller, darker, thuddier."""
        return self.filter(wave, "lowpass", cutoff, order)

    def highpass(self, wave: np.ndarray, cutoff: float, order: int = 4) -> np.ndarray:
        """Keep what's above cutoff hertz: thinner, crisper, hissier."""
        return self.filter(wave, "highpass", cutoff, order)

    def bandpass(
        self, wave: np.ndarray, low: float, high: float, order: int = 4
    ) -> np.ndarray:
        """Keep only what's between low and high hertz, like a tube."""
        return self.filter(wave, "bandpass", (low, high), order)

    def _safe_cutoff(
        self, cutoff: float | tuple[float, float]
    ) -> float | tuple[float, ...]:
        """
        Keep a cutoff under half the sample rate.

        Args:
            cutoff: One cutoff in hertz, or a (low, high) pair.

        Returns:
            The same cutoff or pair, with anything too high nudged down.
        """

        # A cutoff at or past half the sample rate (the highest pitch a
        # sample rate can hold) makes SciPy refuse, which would happen
        # if a recipe written for 44,100 ran at 22,050. Nudge it just
        # under instead.
        top = self.sample_rate * 0.49
        if np.ndim(cutoff) == 0:
            return min(cutoff, top)
        return tuple(min(c, top) for c in cutoff)

    # ---------- envelopes ----------

    def envelope(
        self, duration: float, decay: float, attack: float = 0.002
    ) -> np.ndarray:
        """
        A quick fade in (the attack, in seconds), then a fade out that
        keeps halving, like a plucked string or a knock.

        decay is how fast it dies away. 5 lingers for about a second,
        30 is a short knock, and 80 is a tiny tick. attack of 0.001 is
        a sharp click at the start; 0.05 softens it into a bump.
        """

        t = self.time(duration)
        rise = np.clip(t / attack, 0.0, 1.0) if attack > 0 else 1.0
        return rise * np.exp(-decay * t)

    def swell(self, duration: float) -> np.ndarray:
        """
        Rises from silence to full and falls back to silence, smoothly,
        like a breath or a gust of wind.
        """

        t = self.time(duration)
        if len(t) < 2:
            return np.ones_like(t)
        return np.sin(np.pi * t / t[-1]) ** 2

    # ---------- pitch movement ----------

    def sweep(
        self, start_hz: float, end_hz: float, duration: float, curve: float = 1.0
    ) -> np.ndarray:
        """
        A sine that glides from start_hz to end_hz: up for a "boing" or
        a rising whistle, down for a falling one.

        curve of 1 glides evenly. Bigger than 1 does most of the glide
        early and then settles, like a drum head after it's struck.
        """

        t = self.time(duration)
        progress = (t / t[-1]) ** (1.0 / curve) if len(t) > 1 else t
        freqs = start_hz + (end_hz - start_hz) * progress
        # Adding up each sample's pitch keeps the wave smooth while the
        # pitch moves, with no jumps or clicks.
        return np.sin(2.0 * np.pi * np.cumsum(freqs) / self.sample_rate)

    def bell(
        self, freq: float, duration: float, decay: float, brightness: float = 0.35
    ) -> np.ndarray:
        """
        A soft bell or chime: a sine plus a quieter overtone 2.76 times
        higher that dies away faster. That slightly-off overtone is what
        makes the ear hear "metal bar" instead of "beep". brightness is
        how loud that overtone is: 0 is a plain beep, 0.6 is clangy.
        """

        tone = self.tone(freq, duration) * self.envelope(duration, decay, 0.003)
        overtone = self.tone(freq * 2.76, duration) * self.envelope(
            duration, decay * 2.2, 0.002
        )
        return tone + brightness * overtone

    # ---------- stereo ----------

    def stereo(self, left: np.ndarray, right: np.ndarray) -> np.ndarray:
        """Two mono waves side by side as one stereo wave."""
        n = min(len(left), len(right))
        return np.column_stack((left[:n], right[:n]))

    def centre(self, wave: np.ndarray) -> np.ndarray:
        """A mono wave as stereo, the same in both ears: dead centre."""
        return self.stereo(wave, wave) if wave.ndim == 1 else wave

    def spread(
        self, make: Callable[[int], np.ndarray], seed: int, width: float = 1.0
    ) -> np.ndarray:
        """
        A wide stereo sound from a noisy recipe. make is a function that
        takes a seed and returns a mono wave. Each ear gets its own
        noise, so the sound feels like it surrounds you.

        width of 1 makes the ears fully separate (as wide as it gets),
        and 0 makes them identical (dead centre). 0.5 is in between.
        """

        shared = make(seed)
        left = (1 - width) * shared + width * make(seed + 5000)
        right = (1 - width) * shared + width * make(seed + 6000)
        return self.stereo(left, right)

    # ---------- arranging ----------

    def place(self, wave: np.ndarray, offset: float, total: float) -> np.ndarray:
        """
        Put a wave at offset seconds inside silence total seconds long.
        Add several placed waves together to build a little sequence,
        like two blips one after the other. Anything that runs past the
        end is cut off.
        """

        out = np.zeros((self.length(total), *np.shape(wave)[1:]))
        start = round(self.sample_rate * offset)
        end = min(len(out), start + len(wave))
        if end > start:
            out[start:end] += wave[: end - start]
        return out

    def loop(
        self, make: Callable[[float], np.ndarray], length: float, overlap: float = 0.4
    ) -> np.ndarray:
        """
        A sound that loops forever without a click at the seam. make is
        a function that takes a duration and returns a wave. It's asked
        for overlap seconds extra, and that extra tail is faded into the
        start, so the end of the loop flows straight into its beginning.
        Longer overlap hides the seam better on busy sounds like wind.
        """

        wave = make(length + overlap)
        n, k = self.length(length), self.length(overlap)
        out = wave[:n].copy()
        ramp = np.linspace(0.0, 1.0, k)
        if wave.ndim == 2:
            ramp = ramp[:, None]
        out[:k] = out[:k] * ramp + wave[n : n + k] * (1.0 - ramp)
        return out

    def reverb(
        self,
        wave: np.ndarray,
        seed: int,
        size: float = 0.16,
        decay: float = 30.0,
        mix: float = 0.16,
    ) -> np.ndarray:
        """
        A simple room: the sound plus a fading tail of reflections.

        size is how long the tail lasts in seconds: 0.1 is a closet,
        0.5 a hall, 2 a cave. decay is how fast the tail fades; lower
        numbers ring longer. mix is how loud the tail is next to the
        dry sound: 0.1 is a hint of room, 0.5 is very echoey.

        The tail rings on past the end, so the result is size seconds
        longer than the wave.
        """

        # The room's "fingerprint": a burst of filtered noise that fades
        # away. Blurring the sound with it (convolution) is like playing
        # the sound in that room.
        impulse = self.bandpass(self.noise(size, seed), 400, 7000)
        impulse *= np.exp(-decay * self.time(size))
        impulse /= np.sqrt(np.sum(impulse**2)) + 1e-12
        if wave.ndim == 2:
            impulse = impulse[:, None]

        tail = signal.fftconvolve(wave, impulse, axes=0)
        dry = np.zeros_like(tail)
        dry[: len(wave)] = wave
        return dry + tail * mix

    def room_reverb(
        self,
        wave: np.ndarray,
        seed: int = 0,
        rt60: float = 0.6,
        damping: float = 0.5,
        width: float = 1.0,
        early: float = 0.5,
        predelay: float = 0.0,
        mix: float = 0.3,
    ) -> np.ndarray:
        """
        A realistic room, hall or cave, from convoluted reverb (see
        reverb.py): a stereo tail where the highs fade faster than the
        lows, with early reflections off nearby walls.

        rt60 is how long the echo takes to fade away (60 decibels), in
        seconds: 0.2 is a small furnished room, 0.6 a living room, 1.5 a
        big hall and 3 a cathedral. damping is how much faster the highs
        fade, from 0 to 1. width spreads the echo from 0 (centre) to 1
        (all around). early is how loud the first wall bounces are, and
        predelay is seconds of silence before the room answers, which
        makes big spaces feel big. mix is how wet, from 0 (dry) to 1
        (all echo).

        The same seed and settings always build the same room, once,
        so many sounds in one room share it. The result is stereo,
        peaks at 1, and is longer than the wave by the echo.
        """

        ir = reverb.impulse_response(
            self.sample_rate,
            rt60,
            damping=damping,
            width=width,
            early=early,
            predelay=predelay,
            seed=seed,
        )
        return reverb.convolve(np.asarray(wave, dtype=np.float64), ir, mix)

    # ---------- finishing ----------

    def finish(self, wave: np.ndarray, volume: float = 0.5) -> np.ndarray:
        """
        Get a wave ready to play. It's scaled so its loudest moment hits
        volume exactly (1.0 is as loud as possible, 0.3 is a gentle
        menu sound), given a tiny fade at both ends so it never clicks
        on or off, and turned into 32-bit floats, which is what the
        mixer wants.
        """

        wave = np.asarray(wave, dtype=np.float64)
        peak = np.max(np.abs(wave)) if wave.size else 0.0
        if peak > 0:
            wave = wave / peak * volume

        fade = min(int(self.sample_rate * FADE_SECONDS), len(wave) // 2)
        if fade > 0:
            ramp = np.linspace(0.0, 1.0, fade)
            if wave.ndim == 2:
                ramp = ramp[:, None]
            wave[:fade] *= ramp
            wave[-fade:] *= ramp[::-1]

        return wave.astype(np.float32)
