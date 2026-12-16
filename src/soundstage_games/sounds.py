"""
The sound registry: every sound a game uses, by name, in one place.

A game registers each sound once, saying how to make it and how it
should play, then plays it by name from anywhere. Think of it as a coat
check: hand the coat over once, and after that you only ever use the
ticket.

    app.sounds.register(
        "door.open",
        make_door,
        caption="Door opens",
        description="A wooden door creaking open.",
        bus="effects",
    )
    app.sounds.play("door.open", pan=0.5)

How to make a sound can be any of these:

    A recipe: a function that takes the Synth and a seed and returns a
    wave, like make_door(synth, seed). The seed picks the random noise,
    so the same seed always makes exactly the same sound.

    A WAV file path, or a NumPy array made some other way.

    A list of paths or arrays, which become variants.

Names use dots to group related sounds, like "ui.menu.move" or
"footstep.walk.grass". Registering a name again replaces the old sound,
which is how a game swaps a built-in sound for its own: a spooky game
registers its own "ui.menu.move" and every menu uses it.

Variants are slightly different takes of one sound, so sounds you hear
over and over, like footsteps, never sound like a copy machine. A
recipe registered with variants=8 is made eight times with the seeds
seed, seed + 1 and so on. Each play picks one at random, skipping the
ones heard most recently, so the same take never plays twice in a row.

Each sound also gets a caption (a short phrase for the caption view)
and a description (a sentence for the "learn game sounds" menu), plus
the bus it plays on and its volume.

Sounds on the effects and ambience buses can be placed in the game
world with play_at (usually through a GameArea), so they get a muffled
copy made for when they're behind the player. register's positional
argument can turn that on or off for any sound.

Sounds are made when the game starts, all at once, and handed to the
Mixer. A sound registered after that is made right away. Recipes are
kept in the sound cache (see cache.py), so the next start is quick.

Indoors, sounds on the effects, footsteps and ambience buses echo like
the room, depending on the player's Reverb setting. Their echoes are
made in the background when they're first needed (see
reverb_loader.py), and until they're ready the sound plays dry. Once
ready, each echo plays alongside its sound on its own channel.
register's reverb argument can keep any sound dry, like a long loop.
"""

from __future__ import annotations

import random
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from .cache import SoundCache, file_name, recipe_fingerprint, wave_key
from .mixer import BUSES, Handle, Mixer
from .positional import DEFAULT_HEARING_DISTANCE, Listener, PositionalSound, place
from .reverb_loader import REVERB_BUSES, ReverbLoader
from .synth import Synth

# A recipe takes the Synth and a seed and returns a wave.
Recipe = Callable[[Synth, int], np.ndarray]
# Anything register accepts as how to make a sound.
Source = Recipe | str | Path | np.ndarray | list[str | Path | np.ndarray]

# Sounds on these buses get muffled copies for positional audio unless
# register says otherwise.
POSITIONAL_BUSES = ("effects", "ambience")

# Sounds on these buses never show in the caption view: menu blips and
# typing clicks would bury the spoken lines.
UNCAPTIONED_BUSES = ("ui",)

# How many of the most recently played variants are skipped when picking
# the next one. A sound with fewer variants holds back fewer, so there's
# always at least one to pick.
AVOID_RECENT = 2


@dataclass
class SoundEntry:
    """Everything the registry knows about one sound."""

    name: str
    source: Any
    caption: str
    description: str
    bus: str
    volume: float
    variants: int
    seed: int
    builtin: bool
    positional: bool
    reverb: bool = True


class SoundRegistry:
    """Every sound a game uses, by name. The App owns one as app.sounds."""

    def __init__(
        self,
        mixer: Mixer,
        synth: Synth,
        cache: SoundCache | None = None,
        game_name: str = "game",
    ) -> None:
        """
        cache is a SoundCache, or None to make every sound fresh each
        time. game_name picks the game's own cache file.

        Args:
            mixer: The Mixer sounds are loaded into and played on.
            synth: The Synth recipes are given.
            cache: Where made sounds are kept, or None.
            game_name: The game's title, for its cache file.
        """

        self.mixer = mixer
        self.synth = synth
        self.cache = cache
        self.game_name = game_name
        self._entries: dict[str, SoundEntry] = {}
        self._recent: dict[str, deque[int]] = {}
        self._rng = random.Random()
        self._loaded = False
        # Echoing copies of sounds for the room the player is in.
        self.reverb = ReverbLoader(mixer, synth, cache)
        # Told each played sound's caption. The App points this at the
        # caption view.
        self.on_caption: Callable[[str], None] | None = None

    # ---------- registering ----------

    def register(
        self,
        name: str,
        source: Source,
        caption: str = "",
        description: str = "",
        bus: str = "effects",
        volume: float = 1.0,
        variants: int = 1,
        seed: int = 0,
        builtin: bool = False,
        positional: bool | None = None,
        reverb: bool | None = None,
    ) -> None:
        """
        Add a sound, or replace one with the same name.

        source is a recipe, a WAV path, an array, or a list of paths and
        arrays (see the top of this file). variants only applies to
        recipes. builtin is for the framework's own sounds: a built-in
        never replaces a sound the game registered under the same name,
        so the game's version always wins.

        positional=True makes a muffled copy too, so the sound can be
        placed in the world with play_at. Left as None, sounds on the
        effects and ambience buses are positional and the rest aren't.

        reverb=False keeps a sound dry indoors, which suits long loops
        and cues that must stay crisp. Left as None, sounds on the
        effects, footsteps and ambience buses echo indoors and the rest
        don't (see reverb_loader.py).

        Args:
            name: The sound's name, like "door.open".
            source: How to make it.
            caption: A short phrase for the caption view.
            description: A sentence for the sound tutorial.
            bus: Which bus it plays on: ui, effects, ambience or music.
            volume: Its usual volume, from 0 to 1.
            variants: How many takes a recipe makes.
            seed: The first take's seed.
            builtin: True for the framework's own sounds.
            positional: Whether it can be placed in the world, or None
                to decide by its bus.
            reverb: Whether it echoes indoors, or None to decide by its
                bus.

        Raises:
            ValueError: For an unknown bus, fewer than one variant, or
                variants on something that isn't a recipe.
        """

        if bus not in BUSES:
            raise ValueError(f"unknown bus {bus!r}, use one of {BUSES}")
        if variants < 1:
            raise ValueError("a sound needs at least one variant")
        if variants > 1 and not callable(source):
            raise ValueError(
                "variants=... needs a recipe; for files or arrays, pass a list"
            )

        existing = self._entries.get(name)
        if builtin and existing is not None and not existing.builtin:
            return

        entry = SoundEntry(
            name=name,
            source=source,
            caption=caption,
            description=description,
            bus=bus,
            volume=max(0.0, min(1.0, volume)),
            variants=variants,
            seed=seed,
            builtin=builtin,
            positional=bus in POSITIONAL_BUSES if positional is None else positional,
            reverb=bus in REVERB_BUSES["all"] if reverb is None else reverb,
        )
        self._entries[name] = entry
        self._recent.pop(name, None)
        if self._loaded:
            self._make([entry], keep_others=True)
            self.reverb.forget(name)

    def has(self, name: str) -> bool:
        """
        Check whether a sound is registered.

        Args:
            name: The sound's name.

        Returns:
            True if a sound with that name is registered.
        """

        return name in self._entries

    def entry(self, name: str) -> SoundEntry:
        """
        The SoundEntry for a name, with its caption, description and so on.

        Args:
            name: The sound's name.

        Returns:
            Its SoundEntry.

        Raises:
            KeyError: If no sound has that name.
        """
        if name not in self._entries:
            raise KeyError(f"no sound named {name!r} has been registered")
        return self._entries[name]

    def entries(self) -> list[SoundEntry]:
        """
        Every registered sound, in the order they were first registered.

        Returns:
            A list of SoundEntry.
        """
        return list(self._entries.values())

    # ---------- making the sounds ----------

    def load_all(self) -> None:
        """
        Make every registered sound, or read it from the cache, and hand
        it to the Mixer. The App calls this when the game starts.
        """

        self._make(list(self._entries.values()), keep_others=False)
        self._loaded = True

    def _make(self, entries: list[SoundEntry], keep_others: bool) -> None:
        """
        Hand these entries' waves to the Mixer. Recipes are gathered up by
        cache file, so each file is read once and saved at most once.

        Args:
            entries: The sounds to make.
            keep_others: Whether cache files keep waves not asked for.
        """

        # For each cache file: key -> how to make that wave.
        jobs: dict[str, dict[str, Callable[[], np.ndarray]]] = {}
        # For each entry: the list of (cache file, key) for its variants,
        # or None for a variant that's made fresh with no cache.
        plans: dict[str, list[Any]] = {}
        for entry in entries:
            if not callable(entry.source):
                continue
            fingerprint = recipe_fingerprint(entry.source)
            if fingerprint is not None:
                # The sound's own name goes in too. Small recipes written
                # in the same spot, like lambdas made in a loop, share
                # their code, and only the name tells them apart.
                fingerprint = f"{entry.name}\n{fingerprint}"
            plan = []
            for seed in range(entry.seed, entry.seed + entry.variants):
                make = self._maker(entry.source, seed)
                if self.cache is None or fingerprint is None:
                    plan.append(make)
                    continue
                key = wave_key(fingerprint, seed, self.synth.sample_rate)
                cache_file = self._cache_file(entry)
                jobs.setdefault(cache_file, {})[key] = make
                plan.append((cache_file, key))
            plans[entry.name] = plan

        waves_by_file = {
            cache_file: self.cache.make_all(cache_file, wanted, keep_others)
            for cache_file, wanted in jobs.items()
        }

        for entry in entries:
            if entry.name in plans:
                waves = []
                for step in plans[entry.name]:
                    if callable(step):
                        waves.append(step())
                    else:
                        cache_file, key = step
                        waves.append(waves_by_file[cache_file][key])
            elif isinstance(entry.source, list):
                waves = entry.source
            else:
                waves = [entry.source]
            self.mixer.load(entry.name, waves, muffle=entry.positional)

    def _maker(self, recipe: Recipe, seed: int) -> Callable[[], np.ndarray]:
        """
        Wrap a recipe and seed into a function that takes nothing, so the
        cache can make the wave only if it needs to.

        Args:
            recipe: The recipe.
            seed: The seed to make it with.

        Returns:
            A function that makes the wave.
        """

        return lambda: recipe(self.synth, seed)

    def _cache_file(self, entry: SoundEntry) -> str:
        """
        Which cache file a sound lives in (see cache.py).

        Args:
            entry: The sound.

        Returns:
            The cache file's name, like "builtin-ui" or "game-sound-demo".
        """
        if entry.builtin:
            parts = entry.name.split(".")
            # Each ambience gets its own file, since a game uses only a
            # few and each is big.
            group = parts[:2] if parts[0] == "ambience" else parts[:1]
            return "builtin-" + file_name("-".join(group))
        return "game-" + file_name(self.game_name)

    # ---------- playing ----------

    def play(
        self,
        name: str,
        pan: float = 0.0,
        volume: float = 1.0,
        loop: bool = False,
        fade_in: float = 0.0,
        muffled: bool = False,
        caption: bool = True,
        variant: int | None = None,
    ) -> Handle:
        """
        Play a sound by name on its own bus and return its Handle.

        volume here is on top of the registered volume, so 0.5 plays it
        at half its usual loudness. pan is -1 (left) to 1 (right),
        loop=True keeps it going until stopped, fade_in is in seconds.
        muffled=True plays the muffled copy, the way it sounds from
        behind, for games that work out positions themselves.

        Args:
            name: The sound's name.
            pan: -1 for left, 0 for centre, 1 for right.
            volume: Multiplies the registered volume.
            loop: Whether to keep playing until stopped.
            fade_in: Seconds to fade in over.
            muffled: Whether to play the muffled copy. Sounds that
                aren't positional have none, and play clear.
            caption: Whether to show the sound's caption in the caption
                view. Footsteps turn it off for all but the first step.
            variant: Which variant to play, counting from 0, or None
                for a random one that wasn't heard recently. A Slider
                uses this to pick the slider tick's pitch.

        Returns:
            The Handle for the playing sound.

        Raises:
            KeyError: If no sound has that name.
            RuntimeError: If the game hasn't started yet.
        """

        entry = self.entry(name)
        if not self._loaded:
            raise RuntimeError(
                f"the sound {name!r} is registered, but sounds are only made "
                "when the game starts, so it can't play until app.start() or "
                "app.run() has been called"
            )
        if caption:
            self._caption(entry)
        return self.mixer.play(
            name,
            bus=entry.bus,
            volume=entry.volume * volume,
            pan=pan,
            loop=loop,
            fade_in=fade_in,
            variant=self._pick_variant(name) if variant is None else variant,
            muffled=muffled and self.mixer.has_muffled(name),
            room=self.reverb.room_for(entry),
        )

    def play_at(
        self,
        name: str,
        listener: Listener,
        x: float,
        y: float,
        volume: float = 1.0,
        loop: bool = False,
        fade_in: float = 0.0,
        hearing_distance: float = DEFAULT_HEARING_DISTANCE,
        caption: bool = True,
    ) -> PositionalSound:
        """
        Play a sound at a spot in the world, placed for the listener's
        ears (see positional.py). A GameArea's play_at calls this and
        keeps the sound up to date as things move.

        A positional sound plays its bright and muffled copies together,
        and fades between them as it goes behind the listener. A sound
        registered with positional=False still gets pan and distance,
        just without the muffling.

        Args:
            name: The sound's name.
            listener: The player's ears.
            x: Where the sound is, east.
            y: Where the sound is, north.
            volume: Multiplies the registered volume.
            loop: Whether to keep playing until stopped.
            fade_in: Seconds to fade in over.
            hearing_distance: How far away it fades out completely.
            caption: Whether to show the sound's caption in the caption
                view.

        Returns:
            The PositionalSound, to move or stop it later.

        Raises:
            KeyError: If no sound has that name.
            RuntimeError: If the game hasn't started yet.
        """

        entry = self.entry(name)
        if not self._loaded:
            raise RuntimeError(
                f"the sound {name!r} can't play until the game has started"
            )
        if caption:
            self._caption(entry)
        variant = self._pick_variant(name)
        volume = entry.volume * volume
        spot = place(listener, x, y, hearing_distance)
        muffle = entry.positional and self.mixer.has_muffled(name)
        behind = spot.behind if muffle else 0.0
        loudness = volume * spot.volume
        room = self.reverb.room_for(entry)

        def start(level: float, muffled: bool) -> Handle:
            """Start one copy, logging only the bright one in history."""
            return self.mixer.play(
                name,
                bus=entry.bus,
                volume=level,
                pan=spot.pan,
                loop=loop,
                fade_in=fade_in,
                variant=variant,
                muffled=muffled,
                record=not muffled,
            )

        bright = start(loudness * (1.0 - behind), muffled=False)
        muffled = start(loudness * behind, muffled=True) if muffle else None
        if muffled is not None:
            muffled.loop_partner = bright
        # The echo follows the whole sound's loudness, not just one copy's,
        # since the room echoes it whichever way the player faces.
        echo = None
        if room is not None:
            echo = self.mixer.play_echo(
                name, room, entry.bus, loudness, spot.pan, loop, fade_in, variant
            )
            if echo is not None:
                echo.loop_partner = bright
        return PositionalSound(
            name, bright, muffled, listener, x, y, volume, hearing_distance, echo
        )

    def _caption(self, entry: SoundEntry) -> None:
        """
        Send a sound's caption to the caption view, if it has one.
        Interface sounds are left out, since every arrow press in a
        menu would bury the spoken lines.

        Args:
            entry: The sound being played.
        """

        if (
            self.on_caption is not None
            and entry.caption
            and entry.bus not in UNCAPTIONED_BUSES
        ):
            self.on_caption(entry.caption)

    def variant_count(self, name: str) -> int:
        """
        How many variants a sound has.

        Args:
            name: The sound's name.

        Returns:
            The number of variants, 1 for a sound with none.

        Raises:
            KeyError: If no sound has that name.
        """

        entry = self.entry(name)
        if isinstance(entry.source, list):
            return len(entry.source)
        return entry.variants

    def _pick_variant(self, name: str) -> int:
        """
        A random variant, skipping the ones heard most recently, so the
        same take never plays twice in a row and there's no fixed order
        for the ear to latch onto.

        Args:
            name: The sound's name.

        Returns:
            The variant to play, counting from 0.
        """

        count = self.variant_count(name)
        if count == 1:
            return 0
        recent = self._recent.get(name)
        if recent is None:
            recent = deque(maxlen=min(AVOID_RECENT, count - 1))
            self._recent[name] = recent
        choices = [number for number in range(count) if number not in recent]
        variant = self._rng.choice(choices)
        recent.append(variant)
        return variant
