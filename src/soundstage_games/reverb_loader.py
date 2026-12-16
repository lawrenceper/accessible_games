"""
The reverb loader: echoing copies of sounds for indoor zones, made in
the background so the game never waits for them.

Indoors, sounds should ring like the room they're in. A door slammed in
a gymnasium booms on, and the same door in a car is dead and close.
Making those echoes takes real work (see reverb.py), too much to do for
every sound in every room at startup. So the game starts with every
sound dry, and the echoes come later, like a stage crew changing the
set behind the curtain while the play goes on.

Here's how it goes:

    The player walks into an indoor zone. AmbiencePlayer tells the
    loader about the zone's Room and which sounds to get ready, the
    ones heard soonest first: footsteps on the zone's ground, then the
    zone's own events, then the game's effects.

    A background thread makes each sound's echo, or reads it from the
    cache if it was made before, while the game keeps running. An echo
    is only the room's answer, with none of the sound itself in it.

    Each finished echo is handed to the Mixer on the main thread, a
    few each frame so the game never stutters. From then on, whenever
    that sound plays, its echo plays alongside it on its own channel,
    nearly centred, while the sound itself stays panned to its spot
    (see Mixer.play_echo). Until then the sound plays dry.

    A sound played that wasn't asked for yet, like footsteps on ground
    the game picked itself, is asked for on the spot, the same way.

    Leaving the room unloads its copies to free memory. Coming back
    reads them from the cache, which is quick.

The player's Reverb setting picks which sounds echo:

    "ambience"   only the ambience's events, like a door down the hall.
    "all"        those, plus the game's effects and footsteps.
    "off"        nothing echoes, and nothing is made or loaded.

Ambience beds never echo: they're long loops, and each bed already
sounds like its place. Any sound registered with reverb=False never
echoes either, like mono assist's pings, which must stay crisp.

The player's Reverb volume setting turns every echo up or down, up to
double, and the Mixer does that as they play.

Echoes are cached like every other sound, one small file for
each sound in each room, in the reverb folder inside the sound cache.
Each file is named after a fingerprint of the dry sound, the room and
the reverb code, so a changed sound or room is made fresh, never stale.
"""

from __future__ import annotations

import hashlib
import inspect
import queue
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import astuple, dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
from scipy.io import wavfile

from . import reverb as reverb_module
from . import synth as synth_module
from .cache import SoundCache, file_name
from .mixer import ECHO_BOOST, resample, room_copy_name

if TYPE_CHECKING:
    from .mixer import Mixer, SoundSource
    from .sounds import SoundEntry
    from .synth import Synth

# The Reverb setting's choices, in the order the combo box shows them.
MODES = ("ambience", "all", "off")
DEFAULT_MODE = "all"

# Which buses echo in each mode.
REVERB_BUSES = {
    "ambience": ("ambience",),
    "all": ("ambience", "effects", "footsteps"),
    "off": (),
}

# Every sound in a room echoes off the same walls, so they share one
# impulse response, built from this seed.
ROOM_SEED = 1

# How many takes each echoing copy gets. Fewer than most dry sounds,
# since an echo makes each one long and stereo, and the echo itself
# hides how alike they are. A sound with more takes wraps round.
ROOM_VARIANTS = 3

# Seconds each frame may spend handing finished copies to the Mixer.
# At least one is handed over each frame, however long it takes.
FRAME_BUDGET = 0.004


@dataclass(frozen=True)
class Room:
    """
    How an indoor place echoes, with convoluted reverb (see reverb.py
    and Synth.room_reverb). rt60 is how long the echo takes to fade
    away, in seconds. damping is how much faster the highs fade, from 0
    to 1. early is how loud the first wall bounces are. predelay is
    seconds before the room answers, which makes big rooms feel big.
    mix is how loud the echo is next to the sound, from 0 to 1, and
    width how far it spreads to the sides.
    """

    rt60: float
    damping: float = 0.5
    early: float = 0.5
    predelay: float = 0.0
    mix: float = 0.2
    width: float = 0.6


@dataclass(frozen=True)
class Job:
    """One sound to make an echoing copy of, for one room."""

    room_name: str
    room: Room
    name: str
    sources: list[SoundSource]
    sample_rate: int


def _code_fingerprint() -> bytes:
    """
    A fingerprint of the code that makes echoes, so changing it makes
    every cached echo fresh.

    Returns:
        The fingerprint.
    """

    digest = hashlib.sha256()
    for module in (reverb_module, synth_module, sys.modules[__name__]):
        try:
            digest.update(inspect.getsource(module).encode())
        except (OSError, TypeError):
            # Built apps ship without source code; the version is the
            # next best thing.
            digest.update(str(getattr(module, "__file__", "")).encode())
    return digest.digest()


def echo(synth: Synth, wave: np.ndarray, room: Room) -> np.ndarray:
    """
    Make a room's echo of a sound, with none of the sound itself in it,
    to play alongside the sound. Its loudness next to the sound follows
    room.mix, made ECHO_BOOST times louder, since the Mixer plays echoes
    that much quieter to leave room for the reverb volume to turn them up.

    Args:
        synth: The Synth.
        wave: The dry sound, mono or stereo.
        room: The room.

    Returns:
        The stereo echo, as long as the sound plus the room's ring.
    """

    dry = np.asarray(wave, dtype=np.float64)
    peak = float(np.max(np.abs(dry))) if dry.size else 0.0
    wet = synth.room_reverb(
        dry,
        ROOM_SEED,
        rt60=room.rt60,
        damping=room.damping,
        width=room.width,
        early=room.early,
        predelay=room.predelay,
        mix=1.0,
    )
    # mix is the echo's share of the sound plus echo, so next to the
    # sound alone, the echo is mix / (1 - mix) as loud.
    level = peak * room.mix / max(1.0 - room.mix, 0.05) * ECHO_BOOST
    return synth.finish(wet, min(1.0, level))


def read_wave(source: SoundSource, sample_rate: int, target_rate: int) -> np.ndarray:
    """
    Turn one of a sound's sources into a float wave at the target rate.

    Args:
        source: A WAV path or an array.
        sample_rate: The array's sample rate (a WAV says its own).
        target_rate: The sample rate wanted.

    Returns:
        The wave, from -1 to 1.
    """

    if isinstance(source, (str, Path)):
        sample_rate, data = wavfile.read(str(source))
        if data.dtype.kind == "i":
            wave = data / float(np.iinfo(data.dtype).max)
        elif data.dtype.kind == "u":
            middle = (np.iinfo(data.dtype).max + 1) / 2
            wave = (data - middle) / middle
        else:
            wave = data.astype(np.float64)
    else:
        wave = np.asarray(source, dtype=np.float64)
    if sample_rate != target_rate:
        wave = resample(wave, sample_rate, target_rate)
    return wave


class ReverbLoader:
    """
    Makes and loads echoing copies of sounds for the room the player is
    in, in the background. The SoundRegistry owns one as sounds.reverb.
    """

    def __init__(self, mixer: Mixer, synth: Synth, cache: SoundCache | None) -> None:
        """
        Make the loader, with no room yet. Its thread starts the first
        time there's something to make.

        Args:
            mixer: The Mixer copies are loaded into.
            synth: The Synth that makes the echoes.
            cache: The game's sound cache, or None to make copies fresh
                every time. Copies go in its reverb folder.
        """

        self.mixer = mixer
        self.synth = synth
        self.cache = SoundCache(cache.folder / "reverb") if cache else None
        self.mode = DEFAULT_MODE
        self.room_name: str | None = None
        self.room: Room | None = None
        # The sounds to get ready in this room, soonest heard first.
        self._wanted: list[SoundEntry] = []
        # Sounds asked for in this room, and those whose copies are in
        # the Mixer, ready to play.
        self._asked: set[str] = set()
        self._ready: set[str] = set()
        self._jobs: queue.Queue[list[Job] | None] = queue.Queue()
        self._results: queue.Queue[tuple[Job, list[np.ndarray]]] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._code = _code_fingerprint()

    # ---------- what the game tells it ----------

    def set_mode(self, mode: str) -> None:
        """
        Change which sounds echo, from the Reverb setting. Turning
        echoes back on gets the room's sounds ready again.

        Args:
            mode: "ambience", "all" or "off".

        Raises:
            ValueError: For any other mode.
        """

        if mode not in MODES:
            raise ValueError(f"unknown reverb mode {mode!r}, use one of {MODES}")
        self.mode = mode
        self.ask(self._wanted)

    def set_room(
        self, name: str | None, room: Room | None, entries: list[SoundEntry]
    ) -> None:
        """
        Move into a room, or out of every room with None, and start
        getting its sounds ready. The last room's copies are unloaded.

        Args:
            name: The room's name, like "mansion", or None.
            room: How it echoes, or None for no echo.
            entries: The sounds to get ready, soonest heard first.
        """

        if room is None:
            name = None
        if name != self.room_name or room != self.room:
            self._unload()
            self.room_name = name
            self.room = room
        self._wanted = list(entries) if room is not None else []
        self.ask(self._wanted)

    def forget(self, name: str) -> None:
        """
        Drop a sound's echoing copy, because the sound itself changed.
        The next time it plays, a new copy is asked for.

        Args:
            name: The sound's name.
        """

        if self.room_name is not None:
            self.mixer.unload(room_copy_name(name, self.room_name))
        self._asked.discard(name)
        self._ready.discard(name)

    # ---------- playing ----------

    def wants(self, entry: SoundEntry) -> bool:
        """
        Check whether a sound should echo here and now.

        Args:
            entry: The sound.

        Returns:
            True in a room, for a sound that echoes, on a bus the
            Reverb setting echoes.
        """

        return (
            self.room is not None
            and entry.reverb
            and entry.bus in REVERB_BUSES[self.mode]
        )

    def is_ready(self, name: str) -> bool:
        """
        Check whether a sound's echoing copy for this room is loaded.

        Args:
            name: The sound's name.

        Returns:
            True once the copy is in the Mixer.
        """

        return name in self._ready

    def room_for(self, entry: SoundEntry) -> str | None:
        """
        Which room's copy to play a sound with. If the sound should echo
        but its copy isn't ready, it's asked for, and plays dry this
        time.

        Args:
            entry: The sound about to play.

        Returns:
            The room's name if its copy is ready, otherwise None.
        """

        if not self.wants(entry):
            return None
        if entry.name in self._ready:
            return self.room_name
        self.ask([entry])
        return None

    def ask(self, entries: list[SoundEntry]) -> None:
        """
        Queue echoing copies of sounds for this room, skipping any that
        shouldn't echo, were asked for already, or aren't loaded yet.

        Args:
            entries: The sounds, soonest heard first.
        """

        if self.room_name is None or self.room is None:
            return
        batch = []
        for entry in entries:
            name = entry.name
            if name in self._asked or not self.wants(entry):
                continue
            if not self.mixer.has(name):
                continue
            sources, sample_rate = self.mixer.sources(name)
            self._asked.add(name)
            batch.append(
                Job(
                    self.room_name,
                    self.room,
                    name,
                    sources,
                    sample_rate,
                )
            )
        if batch:
            self._start()
            self._jobs.put(batch)

    # ---------- every frame ----------

    def update(self, budget: float | None = FRAME_BUDGET) -> None:
        """
        Hand finished copies to the Mixer, for up to budget seconds. The
        App calls this every frame.

        Args:
            budget: Seconds to spend, or None to hand over everything
                that's finished.
        """

        deadline = None if budget is None else time.monotonic() + budget
        while True:
            try:
                job, waves = self._results.get_nowait()
            except queue.Empty:
                return
            if self._still_wanted(job):
                # Echoes need no muffled copies: they're already soft and
                # all around.
                self.mixer.load(room_copy_name(job.name, job.room_name), waves)
                self._ready.add(job.name)
            if deadline is not None and time.monotonic() > deadline:
                return

    def wait(self) -> None:
        """
        Wait until everything asked for is made, then hand it all to the
        Mixer. For tests, which can't wait frame by frame.
        """

        self._jobs.join()
        self.update(budget=None)

    def shutdown(self) -> None:
        """Stop the background thread. Safe to repeat."""
        if self._thread is not None:
            self._jobs.put(None)
            self._thread.join(timeout=1.0)
            self._thread = None

    # ---------- inside ----------

    def _still_wanted(self, job: Job) -> bool:
        """
        Check that a finished copy still fits: same room, still asked
        for, and the sound hasn't changed since.

        Args:
            job: The finished job.

        Returns:
            True if its copy should be loaded.
        """

        return (
            job.room_name == self.room_name
            and job.room == self.room
            and job.name in self._asked
            and self.mixer.has(job.name)
            and self.mixer.sources(job.name)[0] is job.sources
        )

    def _unload(self) -> None:
        """Unload this room's copies and forget what was asked for."""
        if self.room_name is not None:
            for name in self._ready:
                self.mixer.unload(room_copy_name(name, self.room_name))
        self._asked.clear()
        self._ready.clear()

    def _start(self) -> None:
        """Start the background thread, if it isn't running yet."""
        if self._thread is None:
            self._thread = threading.Thread(
                target=self._work, name="soundstage-reverb", daemon=True
            )
            self._thread.start()

    def _work(self) -> None:
        """
        The background thread: make each queued copy and pass it back,
        until told to stop. Jobs for a room the player already left are
        skipped.
        """

        while True:
            batch = self._jobs.get()
            try:
                if batch is None:
                    return
                for job in batch:
                    if job.room_name != self.room_name:
                        continue
                    try:
                        waves = self._make(job)
                    except Exception as error:  # noqa: BLE001 - a bad sound must never crash a game
                        print(f"Soundstage: couldn't echo {job.name!r} ({error})")
                        continue
                    self._results.put((job, waves))
            finally:
                self._jobs.task_done()

    def _make(self, job: Job) -> list[np.ndarray]:
        """
        Make one sound's echoing copy, or read it from the cache.

        Args:
            job: The sound and room.

        Returns:
            The copy's waves, one for each variant.
        """

        sources = job.sources[:ROOM_VARIANTS]
        rate = self.synth.sample_rate

        def maker(source: SoundSource) -> Callable[[], np.ndarray]:
            """Wrap one variant's echo so the cache makes it only if needed."""
            return lambda: echo(
                self.synth, read_wave(source, job.sample_rate, rate), job.room
            )

        wanted = {f"v{number}": maker(s) for number, s in enumerate(sources)}
        if self.cache is None:
            return [make() for make in wanted.values()]
        name = f"{file_name(job.room_name)}-{self._key(job, sources)}"
        waves = self.cache.make_all(name, wanted)
        return [waves[key] for key in wanted]

    def _key(self, job: Job, sources: list[SoundSource]) -> str:
        """
        A fingerprint of a copy: the dry sound, the room and the code.

        Args:
            job: The sound and room.
            sources: The variants being echoed.

        Returns:
            A short hex string.
        """

        digest = hashlib.sha256(self._code)
        digest.update(repr(astuple(job.room)).encode())
        digest.update(f"{job.sample_rate} {self.synth.sample_rate}".encode())
        for source in sources:
            if isinstance(source, (str, Path)):
                path = Path(source)
                stat = path.stat()
                digest.update(
                    f"{path.resolve()} {stat.st_mtime_ns} {stat.st_size}".encode()
                )
            else:
                wave = np.ascontiguousarray(source)
                digest.update(f"{wave.dtype} {wave.shape}".encode())
                digest.update(wave.tobytes())
        return digest.hexdigest()[:24]
