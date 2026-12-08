"""
The Mixer: plays sounds, with buses and stereo panning.

The Mixer is part of the Engine layer, like app.py, so it's allowed to
touch pygame. Games never use pygame's mixer themselves: they load
sounds into the Mixer by name and play them by name.

A sound can come from a WAV file, or from a NumPy array (usually made
with the Synth). Arrays can be mono or stereo, floats between -1 and 1
or 16-bit integers, at any sample rate. The Mixer converts every one
into the format pygame's mixer runs at, resampling if the rate differs.

    app.mixer.load("door", "sounds/door.wav")
    app.mixer.load("blip", synth.finish(blip, 0.3))
    handle = app.mixer.play("blip", bus="ui", pan=-0.5)

play() returns a Handle that can stop the sound, change its volume or
pan while it plays, and say whether it's still playing.

Buses are volume groups: ui, effects, ambience and music. Turning a bus
down turns down every sound on it, so a player can quiet the music
without losing important cues.

Every play is logged by name in history, so headless tests can check
which sounds played, the same way speaker.history holds what was said.
If the computer has no working sound device, the Mixer goes quiet
instead of crashing, and still keeps its history.
"""

import math
from math import gcd
from pathlib import Path

import numpy as np
import pygame
from scipy import signal

DEFAULT_SAMPLE_RATE = 44100
BUSES = ("ui", "effects", "ambience", "music")
CHANNELS = 32
HISTORY_LIMIT = 200


def pan_volumes(pan, volume=1.0):
    """
    Equal-power panning: turn a pan and a volume into (left, right).

    pan is -1 for hard left, 0 for centre and 1 for hard right. Picture
    a quarter turn of a dial, from pointing at the left ear to pointing
    at the right. The left volume is how much the dial still points
    left (a cosine) and the right volume how much it points right (a
    sine). At centre both are about 0.707 rather than 0.5, because two
    speakers at 0.707 add up to the same total loudness as one at full,
    so a sound moving across your head stays even instead of dipping
    in the middle.
    """

    pan = max(-1.0, min(1.0, pan))
    volume = max(0.0, min(1.0, volume))
    angle = (pan + 1.0) * math.pi / 4.0
    return volume * math.cos(angle), volume * math.sin(angle)


def to_stereo_int16(wave, source_rate, target_rate):
    """
    Turn any array the Mixer accepts into 16-bit stereo at target_rate.

    16-bit integers count from -32768 to 32767 instead of -1 to 1, so
    floats are scaled up by 32768 and integers come back unchanged.
    """

    wave = np.asarray(wave)
    if wave.dtype == np.int16:
        wave = wave.astype(np.float64) / 32768.0
    else:
        wave = wave.astype(np.float64)

    if wave.ndim == 1:
        wave = np.column_stack((wave, wave))
    elif wave.ndim != 2 or wave.shape[1] not in (1, 2):
        raise ValueError("a sound array must be mono or stereo")
    elif wave.shape[1] == 1:
        wave = np.column_stack((wave[:, 0], wave[:, 0]))

    if source_rate != target_rate:
        wave = resample(wave, source_rate, target_rate)

    pcm = np.clip(np.round(wave * 32768.0), -32768, 32767)
    return np.ascontiguousarray(pcm.astype(np.int16))


def resample(wave, source_rate, target_rate):
    """
    Change a wave's sample rate without changing its pitch or length.

    Going from 22,050 to 44,100 means making two samples out of every
    one. SciPy does it by slipping blank samples between the real ones,
    then smoothing with a low-pass filter so the blanks fill in with
    the in-between values, a bit like a smooth hand tracing through
    dots. Going down, it smooths first so no pitch too high for the new
    rate sneaks through as a whistle, then keeps only some samples.
    Odd pairs like 48,000 to 44,100 are done as 147 up, then 160 down.
    """

    common = gcd(int(source_rate), int(target_rate))
    up, down = int(target_rate) // common, int(source_rate) // common
    return signal.resample_poly(wave, up, down, axis=0)


class Handle:
    """
    One playing sound. Keep it to move, quiet or stop the sound later.
    A handle for a sound that couldn't play (no sound device, or every
    channel busy) still works, it just never plays.
    """

    def __init__(self, mixer, name, bus, volume, pan, loop, channel, sound):
        self._mixer = mixer
        self.name = name
        self.bus = bus
        self.loop = loop
        self._volume = volume
        self._pan = pan
        self._channel = channel
        self._sound = sound
        # The (left, right) volumes last sent to the channel.
        self.levels = (0.0, 0.0)
        self._apply()

    @property
    def is_playing(self):
        # pygame reuses channels, so a channel that's busy might be
        # playing some other sound by now. Check it's still ours.
        if self._channel is None:
            return False
        try:
            return (
                self._channel.get_busy() and self._channel.get_sound() is self._sound
            )
        except pygame.error:
            return False

    @property
    def volume(self):
        return self._volume

    @volume.setter
    def volume(self, value):
        self._volume = max(0.0, min(1.0, value))
        self._apply()

    @property
    def pan(self):
        return self._pan

    @pan.setter
    def pan(self, value):
        self._pan = max(-1.0, min(1.0, value))
        self._apply()

    def stop(self, fade_out=0.0):
        """Stop the sound, right away or fading out over fade_out seconds."""
        if not self.is_playing:
            return
        try:
            if fade_out > 0:
                self._channel.fadeout(int(fade_out * 1000))
            else:
                self._channel.stop()
        except pygame.error:
            pass

    def _apply(self):
        """Send this sound's volume, bus volume and pan to its channel."""
        loudness = self._volume * self._mixer.bus_volume(self.bus)
        self.levels = pan_volumes(self._pan, loudness)
        if not self.is_playing:
            return
        try:
            self._channel.set_volume(*self.levels)
        except pygame.error:
            pass


class Mixer:
    def __init__(self, sample_rate=DEFAULT_SAMPLE_RATE, channels=CHANNELS):
        self.sample_rate = int(sample_rate)
        self.channels = channels
        self.enabled = False
        self.history = []
        self._sources = {}
        self._sounds = {}
        self._bus_volumes = dict.fromkeys(BUSES, 1.0)
        self._handles = []

    # ---------- starting and stopping ----------

    def start(self):
        """
        Start pygame's mixer at our sample rate, in 16-bit stereo, and
        prepare every sound loaded so far. The App calls this.
        """

        try:
            # allowedchanges=0 makes SDL give us exactly this format,
            # converting for the sound card itself if it has to.
            pygame.mixer.init(
                self.sample_rate, -16, 2, 512, allowedchanges=0
            )
            pygame.mixer.set_num_channels(self.channels)
        except pygame.error as error:
            print(f"Soundstage: no sound, the mixer couldn't start ({error})")
            return

        self.enabled = True
        for name, (source, rate) in self._sources.items():
            self._prepare(name, source, rate)

    def shutdown(self):
        """Stop every sound and close pygame's mixer. Safe to repeat."""
        if self.enabled:
            pygame.mixer.quit()
        self.enabled = False
        self._sounds.clear()
        self._handles.clear()

    # ---------- loading ----------

    def load(self, name, source, sample_rate=None):
        """
        Give a sound a name. source is a WAV file path, or a NumPy array
        plus its sample_rate (the Mixer's own rate if left out, which is
        right for anything made with app.synth).
        """

        if sample_rate is None:
            sample_rate = self.sample_rate
        self._sources[name] = (source, sample_rate)
        if self.enabled:
            self._prepare(name, source, sample_rate)

    def has(self, name):
        return name in self._sources

    def _prepare(self, name, source, sample_rate):
        if isinstance(source, (str, Path)):
            # pygame reads the WAV and converts it to the mixer's format.
            self._sounds[name] = pygame.mixer.Sound(str(source))
        else:
            pcm = to_stereo_int16(source, sample_rate, self.sample_rate)
            self._sounds[name] = pygame.sndarray.make_sound(pcm)

    # ---------- buses ----------

    def bus_volume(self, bus):
        return self._bus_volumes[bus]

    def set_bus_volume(self, bus, volume):
        """Turn a whole bus up or down, including sounds already playing."""
        if bus not in self._bus_volumes:
            raise ValueError(f"unknown bus {bus!r}, use one of {BUSES}")
        self._bus_volumes[bus] = max(0.0, min(1.0, volume))
        for handle in self._playing_handles():
            if handle.bus == bus:
                handle._apply()

    # ---------- playing ----------

    def play(self, name, bus="effects", volume=1.0, pan=0.0, loop=False,
             fade_in=0.0):
        """
        Play a loaded sound and return its Handle.

        volume is 0 to 1, pan is -1 (left) to 1 (right), loop=True keeps
        it going until stopped, and fade_in is in seconds.
        """

        if name not in self._sources:
            raise KeyError(f"no sound named {name!r} has been loaded")
        if bus not in self._bus_volumes:
            raise ValueError(f"unknown bus {bus!r}, use one of {BUSES}")

        self.history.append(name)
        del self.history[:-HISTORY_LIMIT]

        sound = self._sounds.get(name)
        channel = None
        if self.enabled and sound is not None:
            try:
                channel = sound.play(
                    loops=-1 if loop else 0, fade_ms=int(fade_in * 1000)
                )
            except pygame.error:
                channel = None

        handle = Handle(self, name, bus, volume, pan, loop, channel, sound)
        self._handles = self._playing_handles()
        if handle.is_playing:
            self._handles.append(handle)
        return handle

    def stop_all(self):
        if self.enabled:
            pygame.mixer.stop()
        self._handles.clear()

    @property
    def last(self):
        """The name of the most recently played sound, or None."""
        return self.history[-1] if self.history else None

    def _playing_handles(self):
        return [h for h in self._handles if h.is_playing]
