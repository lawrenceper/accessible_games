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

A name can also hold several variants, slightly different takes of the
same sound, by loading a list. play() picks one with variant=, and the
sound registry uses that to keep footsteps from ever repeating.

    app.mixer.load("step", [step_1, step_2, step_3])
    app.mixer.play("step", variant=2)

play() returns a Handle that can stop the sound, change its volume or
pan while it plays, and say whether it's still playing.

Volume and pan changes glide instead of jumping. Setting handle.pan or
turning a bus down only says where the sound is headed, and the App
calls mixer.update() every frame to slide each sound a little closer.
A glide takes DEFAULT_GLIDE seconds unless a game asks for its own
time, and a glide of 0 jumps straight there.

Buses are volume groups: ui, effects, footsteps, ambience and music.
Turning a bus
down turns down every sound on it, so a player can quiet the music
without losing important cues.

A sound loaded with muffle=True also gets a muffled copy of every
variant, made with a low-pass filter. Positional audio plays the two
together and fades between them, so a sound behind the player sounds
dull and a sound in front sounds bright (see positional.py).

Buses can be paused and resumed, which is how a game's sounds go quiet
while its pause menu is open.

Mono mode is the mixdown half of mono assist, for players with
hearing in one ear or a single speaker: every sound comes out the same
in both ears. set_mono picks off, even or depth at any moment, and
playing sounds fade into the new mode instead of jumping. Panning still
runs as usual inside the Mixer, and only the last step, sending left
and right levels to pygame, makes them equal. Sounds that are wide
stereo on their own, with different noise in each ear, also get a
folded copy made when they load, since equal levels alone wouldn't
make them mono.

Indoors, a sound can bring its echo along (see reverb_loader.py). The
echo is its own sound on a second channel, played at the same moment.
The dry sound is panned to its spot as usual, but the echo stays
nearly centred, leaning only ECHO_LEAN of the way toward the sound's
side, because in a real room a sound on the left still echoes off
every wall. The echo follows its sound's volume, pan, pausing and
stopping, and the reverb volume (the player's Reverb volume setting)
turns every echo up or down together.

An echo rings on past the end of its sound, which is right for a sound
played once. A looping sound's echo is folded onto the loop instead
(see wrap_loop), so it's exactly as long and the two loop in step
forever, instead of drifting apart.

Every play is logged by name in history, so headless tests can check
which sounds played, the same way speaker.history holds what was said.
If the computer has no working sound device, the Mixer goes quiet
instead of crashing, and still keeps its history.
"""

from __future__ import annotations

import math
from math import gcd
from pathlib import Path
from wave import open as open_wav

import numpy as np
import pygame
from scipy import signal

DEFAULT_SAMPLE_RATE = 44100
BUSES = ("ui", "effects", "footsteps", "ambience", "music")
# How many sounds can play at once. Indoors, each echoing sound takes
# a second channel for its echo, and a positional one takes three.
CHANNELS = 64
HISTORY_LIMIT = 200
# How long a volume or pan change takes to slide into place, in seconds.
# Long enough to stop jumps and clicks, short enough to feel instant.
DEFAULT_GLIDE = 0.1

# How a sound behind the player is heard: the head shadows the high
# frequencies, so everything above about this many hertz fades away.
# From the running game, where it sounded right by ear.
MUFFLE_CUTOFF = 700

# Mono assist's modes. "off" is stereo. The other two are how mono mode
# shares a sound between the ears, named for what players hear. "even" keeps every sound at full loudness wherever it is, best
# for hearing loss or one small speaker: both ears get the same total
# loudness the sound had in stereo (an equal power mixdown). "depth"
# makes sounds off to the side a little quieter, so players can hear
# things move away from the middle: each ear gets the average of its
# stereo left and right levels (an averaged mixdown, about 3 decibels
# down at hard left or right). "even" comes right after "off" because it's
# where a player turning mono assist on lands first, the safe choice for
# players who could otherwise miss sounds.
MONO_MODES = ("off", "even", "depth")
# How long, in seconds, playing sounds take to fade into a new mono mode.
MONO_FADE = 0.3
# Equal power at the centre: each ear gets about 0.707 of the loudness.
HALF_POWER = math.sqrt(0.5)

# How far an echo leans toward its sound's side: 0 keeps it centred,
# 1 pans it with the sound. A little lean lets the ear still tell which
# side the echo comes from.
ECHO_LEAN = 0.25

# The loudest the reverb volume goes: double the usual echo.
MAX_REVERB_VOLUME = 2.0

# pygame can't turn a channel up past full, so echoes are made this much
# louder than usual and played this much quieter. Then the reverb volume
# can double them without hitting that ceiling.
ECHO_BOOST = MAX_REVERB_VOLUME

# One take of a sound: a WAV path, or a NumPy array.
SoundSource = str | Path | np.ndarray


def pan_volumes(pan: float, volume: float = 1.0) -> tuple[float, float]:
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

    Args:
        pan: -1 for left to 1 for right.
        volume: From 0 to 1.

    Returns:
        The (left, right) volumes.
    """

    pan = max(-1.0, min(1.0, pan))
    volume = max(0.0, min(1.0, volume))
    angle = (pan + 1.0) * math.pi / 4.0
    return volume * math.cos(angle), volume * math.sin(angle)


def to_stereo_int16(wave: np.ndarray, source_rate: int, target_rate: int) -> np.ndarray:
    """
    Turn any array the Mixer accepts into 16-bit stereo at target_rate.

    16-bit integers count from -32768 to 32767 instead of -1 to 1, so
    floats are scaled up by 32768 and integers come back unchanged.

    Args:
        wave: A mono or stereo wave, float or int16.
        source_rate: The wave's sample rate.
        target_rate: The sample rate wanted.

    Returns:
        A stereo int16 array at target_rate.

    Raises:
        ValueError: If the array isn't mono or stereo.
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


def muffle(pcm: np.ndarray, sample_rate: int) -> np.ndarray:
    """
    Make the muffled copy of a sound, the way it sounds from behind.

    It's a gentle low-pass filter, then scaled back up so its loudest
    moment matches the original's. Losing the highs already makes it
    sound further away, so it shouldn't also get much quieter.

    Args:
        pcm: The sound as a 16-bit stereo array.
        sample_rate: Its sample rate.

    Returns:
        The muffled sound, also 16-bit stereo.
    """

    wave = pcm.astype(np.float64) / 32768.0
    cutoff = min(MUFFLE_CUTOFF, sample_rate * 0.49)
    sos = signal.butter(2, cutoff, btype="lowpass", fs=sample_rate, output="sos")
    dull = signal.sosfilt(sos, wave, axis=0)
    peak, dull_peak = np.max(np.abs(wave)), np.max(np.abs(dull))
    if dull_peak > 0:
        dull *= peak / dull_peak
    return to_stereo_int16(dull, sample_rate, sample_rate)


def fold(pcm: np.ndarray) -> np.ndarray | None:
    """
    Make the mono copy of a wide stereo sound, for mono mode.

    Both ears get the average of the left and right channels, scaled
    back up so its loudest moment matches the original's. Averaging two
    different noises makes them quieter, and a sound mostly in one ear
    would come out at half volume, so without the rescale folded sounds
    would seem further away. It can't clip, since its peak is the
    original's.

    Args:
        pcm: The sound as a 16-bit stereo array.

    Returns:
        The folded sound, 16-bit stereo with both channels the same, or
        None if both channels were already the same.
    """

    if np.array_equal(pcm[:, 0], pcm[:, 1]):
        return None
    wave = pcm.astype(np.float64) / 32768.0
    middle = (wave[:, 0] + wave[:, 1]) / 2.0
    peak, middle_peak = np.max(np.abs(wave)), np.max(np.abs(middle))
    if middle_peak > 0:
        middle *= peak / middle_peak
    return to_stereo_int16(middle, 1, 1)


def room_copy_name(name: str, room: str) -> str:
    """
    The name a sound's echoing copy for a room is loaded under (see
    reverb_loader.py).

    Args:
        name: The sound's own name, like "footstep.walk.tile".
        room: The room's name, like "mansion".

    Returns:
        The copy's name, like "footstep.walk.tile@mansion".
    """

    return f"{name}@{room}"


def loop_copy_name(name: str) -> str:
    """
    The name an echo's folded copy for looping is loaded under.

    Args:
        name: The echo's name, like "engine@mansion".

    Returns:
        The folded copy's name, like "engine@mansion~loop".
    """

    return f"{name}~loop"


def wrap_loop(wave: np.ndarray, length: int) -> np.ndarray:
    """
    Fold a wave onto a loop of length samples: cut it into pieces that
    long and add them on top of each other. A looping sound's echo made
    this way is exactly as long as the sound, and the ring off the end
    of each go spills over the start of the next, the way it does in a
    real room. (The maths name for it is circular convolution.)

    Args:
        wave: The wave, mono or stereo, with time down the first axis.
        length: The loop's length, in samples.

    Returns:
        The folded wave, length samples long.
    """

    wave = np.asarray(wave, dtype=np.float64)
    pieces = -(-len(wave) // length)
    padding = [(0, pieces * length - len(wave))] + [(0, 0)] * (wave.ndim - 1)
    wave = np.pad(wave, padding)
    folded = wave.reshape(pieces, length, *wave.shape[1:]).sum(axis=0)
    return np.clip(folded, -1.0, 1.0)


def resample(wave: np.ndarray, source_rate: int, target_rate: int) -> np.ndarray:
    """
    Change a wave's sample rate without changing its pitch or length.

    Going from 22,050 to 44,100 means making two samples out of every
    one. SciPy does it by slipping blank samples between the real ones,
    then smoothing with a low-pass filter so the blanks fill in with
    the in-between values, a bit like a smooth hand tracing through
    dots. Going down, it smooths first so no pitch too high for the new
    rate sneaks through as a whistle, then keeps only some samples.
    Odd pairs like 48,000 to 44,100 are done as 147 up, then 160 down.

    Args:
        wave: The wave, with time running down the first axis.
        source_rate: Its sample rate now.
        target_rate: The sample rate wanted.

    Returns:
        The resampled wave.
    """

    common = gcd(int(source_rate), int(target_rate))
    up, down = int(target_rate) // common, int(source_rate) // common
    return signal.resample_poly(wave, up, down, axis=0)


class Glide:
    """
    A number that slides toward a target over a set time, like a dimmer
    instead of a light switch.

    set() picks a new target and how many seconds to take getting there,
    starting from wherever the value is right now. step() moves it along
    by one frame's worth of time. A glide always arrives on time, however
    far it has to go, so changing it again halfway never makes it lag.
    """

    def __init__(self, value: float) -> None:
        """
        Make a glide resting at value.

        Args:
            value: Where it starts.
        """

        self.value = value
        self.target = value
        self._speed = 0.0

    def set(self, target: float, seconds: float) -> None:
        """
        Start sliding toward a new target.

        Args:
            target: Where to end up.
            seconds: How long to take. 0 or less jumps straight there.
        """

        self.target = target
        if seconds <= 0:
            self.value = target
            self._speed = 0.0
        else:
            self._speed = abs(target - self.value) / seconds

    def step(self, seconds: float) -> None:
        """
        Move along by one frame, stopping exactly on the target.

        Args:
            seconds: How long the frame lasted.
        """

        distance = self.target - self.value
        move = self._speed * seconds
        if abs(distance) <= move:
            self.value = self.target
        else:
            self.value += move if distance > 0 else -move

    @property
    def moving(self) -> bool:
        """True while the value hasn't reached the target yet."""
        return self.value != self.target


class Handle:
    """
    One playing sound. Keep it to move, quiet or stop the sound later.
    A handle for a sound that couldn't play (no sound device, or every
    channel busy) still works, it just never plays.
    """

    def __init__(
        self,
        mixer: Mixer,
        name: str,
        bus: str,
        volume: float,
        pan: float,
        loop: bool,
        channel: pygame.mixer.Channel | None,
        sound: pygame.mixer.Sound | None,
        variant: int = 0,
        muffled: bool = False,
        is_echo: bool = False,
    ) -> None:
        """
        Make a handle. Mixer.play does this; games never need to.

        Args:
            mixer: The Mixer playing the sound.
            name: The sound's name.
            bus: The bus it plays on.
            volume: From 0 to 1.
            pan: -1 for left to 1 for right.
            loop: Whether it loops.
            channel: The pygame channel playing it, or None.
            sound: The pygame sound playing, or None.
            variant: Which take is playing, counting from 0.
            muffled: Whether it's the muffled copy.
            is_echo: Whether it's another sound's echo, which the
                reverb volume turns up and down.
        """

        self._mixer = mixer
        self.name = name
        self.bus = bus
        self.loop = loop
        self.variant = variant
        self.muffled = muffled
        self.is_echo = is_echo
        # This sound's echo, playing alongside it on its own channel
        # indoors, or None. It follows this handle's volume, pan,
        # pausing and stopping.
        self.echo: Handle | None = None
        # The handle this one's loop has to stay in step with, like a
        # looping sound for its echo, or None.
        self.loop_partner: Handle | None = None
        # A new sound starts right where it was asked to, with no glide.
        self._volume = Glide(max(0.0, min(1.0, volume)))
        self._pan = Glide(max(-1.0, min(1.0, pan)))
        self._channel = channel
        self._sound = sound
        # The (left, right) volumes last sent to the channel.
        self.levels = (0.0, 0.0)
        self.paused = False
        self._apply()

    @property
    def is_playing(self) -> bool:
        """True while the sound is still playing on its channel."""
        # pygame reuses channels, so a channel that's busy might be
        # playing some other sound by now. Check it's still ours.
        if self._channel is None:
            return False
        try:
            return self._channel.get_busy() and self._channel.get_sound() is self._sound
        except pygame.error:
            return False

    # volume and pan report where the sound is headed. levels reports
    # what the channel is actually playing at right now.

    @property
    def volume(self) -> float:
        """The volume the sound is at or headed for. Setting it glides."""
        return self._volume.target

    @volume.setter
    def volume(self, value: float) -> None:
        self.set_volume(value)

    def set_volume(self, value: float, glide: float = DEFAULT_GLIDE) -> None:
        """
        Slide to a new volume (0 to 1) over glide seconds.

        Args:
            value: The new volume.
            glide: Seconds to take. 0 jumps.
        """
        self._volume.set(max(0.0, min(1.0, value)), glide)
        self._apply()
        if self.echo is not None:
            self.echo.set_volume(value, glide)

    @property
    def pan(self) -> float:
        """The pan the sound is at or headed for. Setting it glides."""
        return self._pan.target

    @pan.setter
    def pan(self, value: float) -> None:
        self.set_pan(value)

    def set_pan(self, value: float, glide: float = DEFAULT_GLIDE) -> None:
        """
        Slide to a new pan (-1 left to 1 right) over glide seconds.

        Args:
            value: The new pan.
            glide: Seconds to take. 0 jumps.
        """
        self._pan.set(max(-1.0, min(1.0, value)), glide)
        self._apply()
        if self.echo is not None:
            self.echo.set_pan(value * ECHO_LEAN, glide)

    def stop(self, fade_out: float = 0.0) -> None:
        """
        Stop the sound, right away or fading out over fade_out seconds.

        Args:
            fade_out: Seconds to fade out over. 0 stops at once.
        """
        if self.echo is not None:
            self.echo.stop(fade_out)
        if not self.is_playing:
            return
        try:
            if fade_out > 0:
                self._channel.fadeout(int(fade_out * 1000))
            else:
                self._channel.stop()
        except pygame.error:
            pass

    def pause(self) -> None:
        """Pause the sound where it is, to carry on later with resume()."""
        if self.echo is not None:
            self.echo.pause()
        if self.paused or not self.is_playing:
            return
        self.paused = True
        try:
            self._channel.pause()
        except pygame.error:
            pass

    def resume(self) -> None:
        """Carry on playing a paused sound from where it stopped."""
        if self.echo is not None:
            self.echo.resume()
        if not self.paused:
            return
        self.paused = False
        if self._channel is None:
            return
        try:
            self._channel.unpause()
        except pygame.error:
            pass

    def _swap_copy(self, fade: float, force: bool = False) -> bool:
        """
        Switch a looping sound to its stereo or folded copy after mono
        mode changes, so a wide loop like wind changes straight away
        instead of the next time it starts.

        The new copy starts its loop on a fresh channel, fading in while
        the old one fades out, so the swap is a smooth crossfade instead
        of a cut. If no channel is free, or the sound is paused (so
        nothing would be heard anyway), it starts over on its own
        channel instead.

        force restarts the loop even when its copy hasn't changed, so it
        starts again in step with a partner that did change.

        Args:
            fade: Seconds to crossfade over.
            force: Whether to restart even with the same copy.

        Returns:
            True if the loop started again.
        """

        if not self.loop or not self.is_playing:
            return False
        sound = self._mixer._pick(self.name, self.variant, self.muffled)
        if sound is self._sound and not force:
            return False
        fade_ms = int(fade * 1000)
        try:
            channel = None
            if not self.paused and fade_ms > 0:
                channel = sound.play(loops=-1, fade_ms=fade_ms)
            if channel is None or channel is self._channel:
                self._channel.play(sound, loops=-1)
                if self.paused:
                    self._channel.pause()
            else:
                self._channel.fadeout(fade_ms)
                self._channel = channel
        except pygame.error:
            return False
        self._sound = sound
        return True

    def _step(self, seconds: float) -> None:
        """
        Move this sound's glides along by one frame. Mixer.update calls it.

        Args:
            seconds: How long the frame lasted.
        """
        self._volume.step(seconds)
        self._pan.step(seconds)
        self._apply()

    def _apply(self) -> None:
        """Send this sound's volume, bus volume and pan to its channel."""
        # Pan and loudness glide separately and become left and right
        # levels here, so a sound crossing the middle keeps equal power
        # the whole way instead of dipping.
        loudness = self._volume.value * self._mixer._bus_volumes[self.bus].value
        if self.is_echo:
            loudness *= self._mixer._reverb_volume.value / ECHO_BOOST
        left, right = pan_volumes(self._pan.value, loudness)
        # Each mode's share of the mix, which slides between modes, so
        # switching fades instead of jumping. Usually one share is 1 and
        # the others 0.
        even = self._mixer._mono_shares["even"].value
        depth = self._mixer._mono_shares["depth"].value
        stereo = max(0.0, 1.0 - even - depth)
        even_level = loudness * HALF_POWER
        depth_level = (left + right) / 2.0
        self.levels = (
            left * stereo + even_level * even + depth_level * depth,
            right * stereo + even_level * even + depth_level * depth,
        )
        if not self.is_playing:
            return
        try:
            self._channel.set_volume(*self.levels)
        except pygame.error:
            pass


class Mixer:
    """Plays sounds by name, on buses, with panning. The App owns one."""

    def __init__(
        self, sample_rate: int = DEFAULT_SAMPLE_RATE, channels: int = CHANNELS
    ) -> None:
        """
        Make a Mixer. Nothing plays until start() is called.

        Args:
            sample_rate: Samples a second.
            channels: How many sounds can play at once.
        """

        self.sample_rate = int(sample_rate)
        self.channels = channels
        self.enabled = False
        self.history: list[str] = []
        self._sources: dict[str, tuple[list[SoundSource], int]] = {}
        self._sounds: dict[str, list[pygame.mixer.Sound]] = {}
        # Names loaded with muffle=True, and their muffled copies.
        self._muffle_names: set[str] = set()
        self._muffled: dict[str, list[pygame.mixer.Sound]] = {}
        # Folded copies for mono mode, by (name, muffled), one for each
        # variant, or None for a variant that's already the same in both
        # ears and can play as it is.
        self._folded: dict[tuple[str, bool], list[pygame.mixer.Sound | None]] = {}
        self.mono_mode = "off"
        # How much of the mix each mono mode has (stereo gets the rest).
        self._mono_shares = {"even": Glide(0.0), "depth": Glide(0.0)}
        self._bus_volumes = {bus: Glide(1.0) for bus in BUSES}
        # How loud every echo is, next to its usual level (see ECHO_BOOST).
        self._reverb_volume = Glide(1.0)
        self._handles: list[Handle] = []

    # ---------- starting and stopping ----------

    def start(self) -> None:
        """
        Start pygame's mixer at our sample rate, in 16-bit stereo, and
        prepare every sound loaded so far. The App calls this.
        """

        try:
            # allowedchanges=0 makes SDL give us exactly this format,
            # converting for the sound card itself if it has to.
            pygame.mixer.init(self.sample_rate, -16, 2, 512, allowedchanges=0)
            pygame.mixer.set_num_channels(self.channels)
        except pygame.error as error:
            print(f"Soundstage: no sound, the mixer couldn't start ({error})")
            return

        self.enabled = True
        for name, (sources, rate) in self._sources.items():
            self._prepare(name, sources, rate)

    def shutdown(self) -> None:
        """Stop every sound and close pygame's mixer. Safe to repeat."""
        if self.enabled:
            pygame.mixer.quit()
        self.enabled = False
        self._sounds.clear()
        self._muffled.clear()
        self._folded.clear()
        self._handles.clear()

    # ---------- loading ----------

    def load(
        self,
        name: str,
        source: SoundSource | list[SoundSource],
        sample_rate: int | None = None,
        muffle: bool = False,
    ) -> None:
        """
        Give a sound a name. source is a WAV file path, or a NumPy array
        plus its sample_rate (the Mixer's own rate if left out, which is
        right for anything made with app.synth). A list of those makes
        a sound with variants. Loading a name again replaces it.

        muffle=True also makes a muffled copy of each variant, for
        positional audio to fade to when the sound is behind the player.

        Args:
            name: The sound's name.
            source: A path or array, or a list of them for variants.
            sample_rate: The arrays' sample rate, or None for the Mixer's.
            muffle: Whether to make muffled copies too.

        Raises:
            ValueError: If source is an empty list.
        """

        if sample_rate is None:
            sample_rate = self.sample_rate
        sources = list(source) if isinstance(source, list) else [source]
        if not sources:
            raise ValueError(f"sound {name!r} needs at least one variant")
        self._sources[name] = (sources, sample_rate)
        if muffle:
            self._muffle_names.add(name)
        else:
            self._muffle_names.discard(name)
            self._muffled.pop(name, None)
        if self.enabled:
            self._prepare(name, sources, sample_rate)

    def unload(self, name: str) -> None:
        """
        Forget a loaded sound, freeing its memory. Copies already playing
        finish. Unloading a name that isn't loaded does nothing.

        Args:
            name: The sound's name.
        """

        # An echo's folded copy for looping goes with it.
        for each in (name, loop_copy_name(name)):
            self._sources.pop(each, None)
            self._sounds.pop(each, None)
            self._muffled.pop(each, None)
            self._muffle_names.discard(each)
            self._folded.pop((each, False), None)
            self._folded.pop((each, True), None)

    def sources(self, name: str) -> tuple[list[SoundSource], int]:
        """
        What a sound was loaded from, for making copies of it.

        Args:
            name: The sound's name.

        Returns:
            (its paths or arrays, one for each variant, their sample rate).

        Raises:
            KeyError: If no sound has that name.
        """

        return self._sources[name]

    def has(self, name: str) -> bool:
        """
        Check whether a sound is loaded.

        Args:
            name: The sound's name.

        Returns:
            True if it's loaded.
        """

        return name in self._sources

    def has_muffled(self, name: str) -> bool:
        """
        Check whether a sound was loaded with muffled copies.

        Args:
            name: The sound's name.

        Returns:
            True if it was loaded with muffle=True.
        """

        return name in self._muffle_names

    def variant_count(self, name: str) -> int:
        """
        How many variants a loaded sound has (1 for most sounds).

        Args:
            name: The sound's name.

        Returns:
            The number of variants.
        """

        return len(self._sources[name][0])

    def _prepare(self, name: str, sources: list[SoundSource], sample_rate: int) -> None:
        """
        Turn a sound's sources into pygame sounds, ready to play.

        Args:
            name: The sound's name.
            sources: Its paths or arrays, one for each variant.
            sample_rate: The arrays' sample rate.
        """

        self._sounds[name] = [self._make_sound(s, sample_rate) for s in sources]
        if name in self._muffle_names:
            self._muffled[name] = [
                pygame.sndarray.make_sound(
                    muffle(pygame.sndarray.array(sound), self.sample_rate)
                )
                for sound in self._sounds[name]
            ]
        self._folded[(name, False)] = self._fold_all(self._sounds[name])
        if name in self._muffled:
            self._folded[(name, True)] = self._fold_all(self._muffled[name])

    def _fold_all(
        self, sounds: list[pygame.mixer.Sound]
    ) -> list[pygame.mixer.Sound | None]:
        """
        Make the folded copy of each variant, for mono mode.

        Args:
            sounds: The variants, as pygame sounds.

        Returns:
            A folded pygame sound for each wide variant, or None for one
            that's already the same in both ears.
        """

        folded = []
        for sound in sounds:
            pcm = fold(pygame.sndarray.array(sound))
            folded.append(None if pcm is None else pygame.sndarray.make_sound(pcm))
        return folded

    def _pick(
        self, name: str, variant: int, muffled: bool
    ) -> pygame.mixer.Sound | None:
        """
        Find the pygame sound to play: the folded copy in mono mode when
        the sound has one, otherwise the sound as it was loaded.

        Args:
            name: The sound's name.
            variant: Which take, counting from 0.
            muffled: Whether to use the muffled copy.

        Returns:
            The pygame sound, or None if it isn't ready (no sound device).
        """

        sounds = self._muffled if muffled else self._sounds
        if name not in sounds:
            return None
        if self.mono_mode != "off":
            folded = self._folded.get((name, muffled))
            if folded is not None and folded[variant] is not None:
                return folded[variant]
        return sounds[name][variant]

    def _make_sound(self, source: SoundSource, sample_rate: int) -> pygame.mixer.Sound:
        """
        Turn one path or array into a pygame sound.

        Args:
            source: A WAV path or a NumPy array.
            sample_rate: The array's sample rate.

        Returns:
            The pygame sound.
        """
        if isinstance(source, (str, Path)):
            # pygame reads the WAV and converts it to the mixer's format.
            return pygame.mixer.Sound(str(source))
        pcm = to_stereo_int16(source, sample_rate, self.sample_rate)
        return pygame.sndarray.make_sound(pcm)

    # ---------- mono mode ----------

    def set_mono(self, mode: str, fade: float = MONO_FADE) -> None:
        """
        Pick mono assist's mode: "off" for stereo, or "even" or "depth"
        (see MONO_MODES), changing sounds already playing too.

        Playing sounds fade into the new mode over fade seconds, and
        looping wide sounds crossfade to their stereo or folded copy. A
        short wide sound already playing finishes as it started.

        Args:
            mode: "off", "even" or "depth".
            fade: Seconds to fade over. 0 switches at once.

        Raises:
            ValueError: For an unknown mode.
        """

        if mode not in MONO_MODES:
            raise ValueError(f"unknown mono mode {mode!r}, use one of {MONO_MODES}")
        self.mono_mode = mode
        for name, share in self._mono_shares.items():
            share.set(1.0 if name == mode else 0.0, fade)
        handles = self._playing_handles()
        restarted = {id(h) for h in handles if h._swap_copy(fade)}
        # A loop and its partner, like a sound and its echo, have to start
        # again together, or they'd play out of step from now on.
        for handle in handles:
            partner = handle.loop_partner
            if partner is None or not partner.is_playing:
                continue
            if (id(handle) in restarted) != (id(partner) in restarted):
                behind = partner if id(handle) in restarted else handle
                behind._swap_copy(fade, force=True)
                restarted.add(id(behind))
        for handle in handles:
            handle._apply()

    # ---------- buses ----------

    def bus_volume(self, bus: str) -> float:
        """
        The volume a bus is set to (or headed for, mid-glide).

        Args:
            bus: The bus's name.

        Returns:
            Its volume, from 0 to 1.
        """
        return self._bus_volumes[bus].target

    def set_bus_volume(
        self, bus: str, volume: float, glide: float = DEFAULT_GLIDE
    ) -> None:
        """
        Turn a whole bus up or down over glide seconds, including sounds
        already playing.

        Args:
            bus: The bus's name.
            volume: The new volume, from 0 to 1.
            glide: Seconds to take. 0 jumps.

        Raises:
            ValueError: For an unknown bus.
        """

        if bus not in self._bus_volumes:
            raise ValueError(f"unknown bus {bus!r}, use one of {BUSES}")
        self._bus_volumes[bus].set(max(0.0, min(1.0, volume)), glide)
        for handle in self._playing_handles():
            if handle.bus == bus:
                handle._apply()

    @property
    def reverb_volume(self) -> float:
        """How loud echoes are, from 0 to 2, where 1 is their usual level."""
        return self._reverb_volume.target

    def set_reverb_volume(self, volume: float, glide: float = DEFAULT_GLIDE) -> None:
        """
        Turn every echo up or down over glide seconds, including echoes
        already playing.

        Args:
            volume: From 0 (no echo) to 2 (double), where 1 is usual.
            glide: Seconds to take. 0 jumps.
        """

        self._reverb_volume.set(max(0.0, min(MAX_REVERB_VOLUME, volume)), glide)
        for handle in self._playing_handles():
            if handle.is_echo:
                handle._apply()

    def pause_buses(self, buses: tuple[str, ...]) -> list[Handle]:
        """
        Pause every sound playing on these buses, so they carry on from
        the same spot after resume_buses. A GameArea pauses the effects,
        ambience and music buses while its pause menu is open.

        Args:
            buses: The names of the buses to pause.

        Returns:
            The handles this paused, so whoever paused them can resume
            or stop exactly those later.
        """

        paused = []
        for handle in self._playing_handles():
            if handle.bus in buses and not handle.paused:
                handle.pause()
                paused.append(handle)
        return paused

    def resume_buses(self, buses: tuple[str, ...]) -> None:
        """
        Carry on every sound paused on these buses.

        Args:
            buses: The names of the buses to resume.
        """

        for handle in self._playing_handles():
            if handle.bus in buses:
                handle.resume()

    def stop_buses(self, buses: tuple[str, ...], fade_out: float = 0.0) -> None:
        """
        Stop every sound playing on these buses, leaving the others
        alone. A sound tutorial stops the game buses when it closes, so
        a looping demo can't follow the player into a game while the
        menu's own back sound still plays.

        Args:
            buses: The names of the buses to stop.
            fade_out: Seconds to fade out over. 0 stops at once.
        """

        for handle in self._playing_handles():
            if handle.bus in buses:
                handle.stop(fade_out)

    # ---------- every frame ----------

    def update(self, seconds: float) -> None:
        """
        Move every glide along by one frame. The App calls this every
        frame, so games never need to.

        Args:
            seconds: How long the frame lasted.
        """

        for glide in self._bus_volumes.values():
            glide.step(seconds)
        self._reverb_volume.step(seconds)
        for share in self._mono_shares.values():
            share.step(seconds)
        self._handles = self._playing_handles()
        for handle in self._handles:
            handle._step(seconds)

    # ---------- playing ----------

    def play(
        self,
        name: str,
        bus: str = "effects",
        volume: float = 1.0,
        pan: float = 0.0,
        loop: bool = False,
        fade_in: float = 0.0,
        variant: int = 0,
        muffled: bool = False,
        record: bool = True,
        room: str | None = None,
    ) -> Handle:
        """
        Play a loaded sound and return its Handle.

        volume is 0 to 1, pan is -1 (left) to 1 (right), loop=True keeps
        it going until stopped, fade_in is in seconds, and variant picks
        which take of a sound with variants to play, counting from 0.

        muffled=True plays the muffled copy instead, for a sound loaded
        with muffle=True. record=False leaves the play out of history,
        so a positional sound playing its bright and muffled copies
        together is logged once, not twice.

        room also plays the sound's echo for that room alongside it, if
        one is loaded (see play_echo and reverb_loader.py). The echo is
        handle.echo, and follows the handle.

        Args:
            name: The sound's name.
            bus: Which bus it plays on.
            volume: From 0 to 1.
            pan: -1 for left to 1 for right.
            loop: Whether to keep playing until stopped.
            fade_in: Seconds to fade in over.
            variant: Which take to play, counting from 0.
            muffled: Whether to play the muffled copy.
            record: Whether to log the play in history.
            room: The room whose echo to play along with it, or None.

        Returns:
            The Handle for the playing sound.

        Raises:
            KeyError: If no sound has that name, or a muffled copy is
                asked for but the sound wasn't loaded with muffle=True.
            ValueError: For an unknown bus.
            IndexError: If the sound has no such variant.
        """

        if name not in self._sources:
            raise KeyError(f"no sound named {name!r} has been loaded")
        if bus not in self._bus_volumes:
            raise ValueError(f"unknown bus {bus!r}, use one of {BUSES}")
        if not 0 <= variant < self.variant_count(name):
            raise IndexError(f"sound {name!r} has no variant {variant}")

        if muffled and name not in self._muffle_names:
            raise KeyError(f"sound {name!r} wasn't loaded with muffle=True")
        if record:
            self.history.append(name)
            del self.history[:-HISTORY_LIMIT]

        sound = self._pick(name, variant, muffled)
        channel = self._start(sound, loop, fade_in)
        handle = Handle(
            self, name, bus, volume, pan, loop, channel, sound, variant, muffled
        )
        self._keep(handle)
        if room is not None:
            handle.echo = self.play_echo(
                name, room, bus, volume, pan, loop, fade_in, variant
            )
            if handle.echo is not None:
                handle.echo.loop_partner = handle
        return handle

    def play_echo(
        self,
        name: str,
        room: str,
        bus: str,
        volume: float = 1.0,
        pan: float = 0.0,
        loop: bool = False,
        fade_in: float = 0.0,
        variant: int = 0,
    ) -> Handle | None:
        """
        Play a sound's echo for a room on its own channel, if one is
        loaded (see reverb_loader.py). It's nearly centred, leaning
        ECHO_LEAN of the way toward pan, and isn't logged in history.
        An echo can have fewer variants than its sound, so variant
        wraps round to fit. A looping echo plays its folded copy, the
        same length as the sound, so the two stay in step (see
        wrap_loop).

        Args:
            name: The sound's own name, like "door".
            room: The room's name, like "mansion".
            bus: The sound's bus.
            volume: The sound's volume, from 0 to 1.
            pan: The sound's pan; the echo leans toward it.
            loop: Whether it loops.
            fade_in: Seconds to fade in over.
            variant: The sound's variant.

        Returns:
            The echo's Handle, or None if there's no echo loaded.
        """

        copy = room_copy_name(name, room)
        if copy not in self._sources:
            return None
        if loop:
            copy = self._loop_copy(name, copy)
        variant %= self.variant_count(copy)
        sound = self._pick(copy, variant, False)
        channel = self._start(sound, loop, fade_in)
        handle = Handle(
            self,
            copy,
            bus,
            volume,
            pan * ECHO_LEAN,
            loop,
            channel,
            sound,
            variant,
            is_echo=True,
        )
        self._keep(handle)
        return handle

    def _loop_copy(self, name: str, echo: str) -> str:
        """
        Make an echo's folded copy for looping, the first time a looping
        sound needs it: one take for each of the sound's own takes, each
        exactly as long as that take.

        Args:
            name: The sound's own name.
            echo: The echo's name.

        Returns:
            The folded copy's name.
        """

        looped = loop_copy_name(echo)
        if looped not in self._sources:
            sources, rate = self._sources[name]
            echoes, echo_rate = self._sources[echo]
            waves = [
                wrap_loop(
                    to_stereo_int16(echoes[number % len(echoes)], echo_rate, echo_rate)
                    / 32768.0,
                    self._played_length(name, number, source, rate),
                )
                for number, source in enumerate(sources)
            ]
            self.load(looped, waves, echo_rate)
        return looped

    def _played_length(
        self, name: str, variant: int, source: SoundSource, sample_rate: int
    ) -> int:
        """
        How many samples one take of a sound lasts as it plays.

        Args:
            name: The sound's name.
            variant: Which take.
            source: The take's path or array.
            sample_rate: The array's sample rate.

        Returns:
            Its length in samples at the Mixer's rate.
        """

        if name in self._sounds:
            # What pygame really plays, to the very sample.
            return len(pygame.sndarray.array(self._sounds[name][variant]))
        if isinstance(source, (str, Path)):
            with open_wav(str(source)) as file:
                frames, sample_rate = file.getnframes(), file.getframerate()
        else:
            frames = len(source)
        common = gcd(int(sample_rate), self.sample_rate)
        up, down = self.sample_rate // common, int(sample_rate) // common
        return -(-frames * up // down)

    def _start(
        self, sound: pygame.mixer.Sound | None, loop: bool, fade_in: float
    ) -> pygame.mixer.Channel | None:
        """
        Start a pygame sound on a free channel.

        Args:
            sound: The pygame sound, or None if it isn't ready.
            loop: Whether to loop it.
            fade_in: Seconds to fade in over.

        Returns:
            The channel playing it, or None if it couldn't play.
        """

        if not self.enabled or sound is None:
            return None
        try:
            return sound.play(loops=-1 if loop else 0, fade_ms=int(fade_in * 1000))
        except pygame.error:
            return None

    def _keep(self, handle: Handle) -> None:
        """
        Remember a handle while it plays, so glides keep reaching it.

        Args:
            handle: The new handle.
        """

        self._handles = self._playing_handles()
        if handle.is_playing:
            self._handles.append(handle)

    def stop_all(self) -> None:
        """Stop every sound at once."""
        if self.enabled:
            pygame.mixer.stop()
        self._handles.clear()

    @property
    def last(self) -> str | None:
        """The name of the most recently played sound, or None."""
        return self.history[-1] if self.history else None

    def _playing_handles(self) -> list[Handle]:
        """
        Find the handles whose sounds are still playing.

        Returns:
            A list of those handles.
        """

        return [h for h in self._handles if h.is_playing]
