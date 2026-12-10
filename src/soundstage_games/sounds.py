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

Sounds are made when the game starts, all at once, and handed to the
Mixer. A sound registered after that is made right away. Recipes are
kept in the sound cache (see cache.py), so the next start is quick.
"""

import random
from collections import deque
from dataclasses import dataclass
from typing import Any

from .cache import file_name, recipe_fingerprint, wave_key
from .mixer import BUSES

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


class SoundRegistry:
    def __init__(self, mixer, synth, cache=None, game_name="game"):
        """
        cache is a SoundCache, or None to make every sound fresh each
        time. game_name picks the game's own cache file.
        """

        self.mixer = mixer
        self.synth = synth
        self.cache = cache
        self.game_name = game_name
        self._entries = {}
        self._recent = {}
        self._rng = random.Random()
        self._loaded = False

    # ---------- registering ----------

    def register(
        self,
        name,
        source,
        caption="",
        description="",
        bus="effects",
        volume=1.0,
        variants=1,
        seed=0,
        builtin=False,
    ):
        """
        Add a sound, or replace one with the same name.

        source is a recipe, a WAV path, an array, or a list of paths and
        arrays (see the top of this file). variants only applies to
        recipes. builtin is for the framework's own sounds: a built-in
        never replaces a sound the game registered under the same name,
        so the game's version always wins.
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
        )
        self._entries[name] = entry
        self._recent.pop(name, None)
        if self._loaded:
            self._make([entry], keep_others=True)

    def has(self, name):
        return name in self._entries

    def entry(self, name):
        """The SoundEntry for a name, with its caption, description and so on."""
        if name not in self._entries:
            raise KeyError(f"no sound named {name!r} has been registered")
        return self._entries[name]

    def entries(self):
        """Every registered sound, in the order they were first registered."""
        return list(self._entries.values())

    # ---------- making the sounds ----------

    def load_all(self):
        """
        Make every registered sound, or read it from the cache, and hand
        it to the Mixer. The App calls this when the game starts.
        """

        self._make(list(self._entries.values()), keep_others=False)
        self._loaded = True

    def _make(self, entries, keep_others):
        """
        Hand these entries' waves to the Mixer. Recipes are gathered up by
        cache file, so each file is read once and saved at most once.
        """

        # For each cache file: key -> how to make that wave.
        jobs = {}
        # For each entry: the list of (cache file, key) for its variants,
        # or None for a variant that's made fresh with no cache.
        plans = {}
        for entry in entries:
            if not callable(entry.source):
                continue
            fingerprint = recipe_fingerprint(entry.source)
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
            self.mixer.load(entry.name, waves)

    def _maker(self, recipe, seed):
        return lambda: recipe(self.synth, seed)

    def _cache_file(self, entry):
        """Which cache file a sound lives in (see cache.py)."""
        if entry.builtin:
            return "builtin-" + file_name(entry.name.split(".")[0])
        return "game-" + file_name(self.game_name)

    # ---------- playing ----------

    def play(self, name, pan=0.0, volume=1.0, loop=False, fade_in=0.0):
        """
        Play a sound by name on its own bus and return its Handle.

        volume here is on top of the registered volume, so 0.5 plays it
        at half its usual loudness. pan is -1 (left) to 1 (right),
        loop=True keeps it going until stopped, fade_in is in seconds.
        """

        entry = self.entry(name)
        if not self._loaded:
            raise RuntimeError(
                f"the sound {name!r} is registered, but sounds are only made "
                "when the game starts, so it can't play until app.start() or "
                "app.run() has been called"
            )
        return self.mixer.play(
            name,
            bus=entry.bus,
            volume=entry.volume * volume,
            pan=pan,
            loop=loop,
            fade_in=fade_in,
            variant=self._pick_variant(name),
        )

    def _pick_variant(self, name):
        """
        A random variant, skipping the ones heard most recently, so the
        same take never plays twice in a row and there's no fixed order
        for the ear to latch onto.
        """

        entry = self._entries[name]
        if isinstance(entry.source, list):
            count = len(entry.source)
        else:
            count = entry.variants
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
