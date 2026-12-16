"""
The sound cache: keeps rendered sounds on disk so games start fast.

Making every sound at startup can take a while on a Raspberry Pi, so
the first time a recipe is made, the wave is saved. Next time the game
starts, it's read back instead of made again.

Sounds are saved as NumPy .npz files, which are zip files holding many
named arrays. They live in the cache folder, ~/.soundstage/cache unless
the App is told otherwise. The registry splits sounds across files:

    builtin-ui.npz          the framework's own ui sounds
    builtin-footstep.npz    the framework's footsteps, and so on, one
                            file for each first part of a built-in name
    game-sound-demo.npz     one file for each game, named after its title

A .npz can't change one sound without rewriting the whole file, so
splitting them up means a game's sounds changing never rewrites the
built-in files, and the big footstep file is rarely rewritten at all.

Each wave is stored under a key made from a fingerprint of its recipe,
its seed and the sample rate. Think of the key as a recipe card's
barcode. If the recipe's code changes, or the mixer runs at a different
sample rate, the barcode changes, the old wave no longer matches, and
the sound is made fresh. So the cache never plays a stale copy, and
since every recipe is seeded, a cached wave is exactly what a fresh one
would be. Old waves nobody asked for are dropped when a file is saved.

A recipe's fingerprint covers the whole Python file it's written in,
plus the Synth's code. Changing a helper in that same file counts as a
change. A helper in a different file of the game doesn't, so after
changing one of those, delete the cache folder to start fresh.

The cache must never stop a game. If a file is unreadable it's treated
as empty, and if it can't be saved the game just renders next time too.
"""

import hashlib
import inspect
import marshal
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from . import reverb as reverb_module
from . import synth as synth_module

DEFAULT_FOLDER = Path.home() / ".soundstage" / "cache"


def file_name(text: str) -> str:
    """
    Turn a game's title into a safe file name, like "Sound Demo" to "sound-demo".

    Args:
        text: The title.

    Returns:
        Lowercase letters and digits joined by dashes, or "game" if
        nothing is left.
    """
    name = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return name or "game"


def _source_of(thing: Any) -> str | None:
    """
    The source code of a module, or None if Python can't find it.

    Args:
        thing: A module, or anything else inspect can read.

    Returns:
        The source code as text, or None.
    """
    try:
        return inspect.getsource(thing)
    except (OSError, TypeError):
        return None


def recipe_fingerprint(recipe: Callable[..., Any]) -> str | None:
    """
    A short text that changes whenever the recipe's code might have
    changed, or None if the recipe can't be fingerprinted (then it's
    just made fresh every time).

    Args:
        recipe: The recipe function.

    Returns:
        The fingerprint text, or None.
    """

    name = getattr(recipe, "__qualname__", None)
    module = inspect.getmodule(recipe)
    code = _source_of(module) if module is not None else None
    if code is None:
        # Built apps, like ones from PyInstaller, ship without source
        # code, so fall back to the recipe's compiled code.
        try:
            code = marshal.dumps(recipe.__code__).hex()
        except (AttributeError, ValueError):
            return None
    if name is None:
        return None
    # The Synth and the reverb it uses are shared by every recipe, so
    # changing either remakes every sound.
    shared = [
        _source_of(module) or getattr(module, "__file__", "")
        for module in (synth_module, reverb_module)
    ]
    return "\n".join([name, code, *shared])


def wave_key(fingerprint: str, seed: int, sample_rate: int) -> str:
    """
    The barcode a wave is stored under.

    Args:
        fingerprint: The recipe's fingerprint.
        seed: The seed the wave is made with.
        sample_rate: The sample rate it's made at.

    Returns:
        A short key starting with k, safe to use as a name in a .npz.
    """
    text = f"{fingerprint}\n{seed}\n{sample_rate}"
    return "k" + hashlib.sha256(text.encode()).hexdigest()[:32]


class SoundCache:
    """Reads and writes rendered waves in .npz files in one folder."""

    def __init__(self, folder: str | Path | None = None) -> None:
        """
        Make a cache. Nothing is read until make_all is called.

        Args:
            folder: Where the cache files live, or None for
                ~/.soundstage/cache.
        """
        self.folder = Path(folder) if folder is not None else DEFAULT_FOLDER
        # How many waves the last make_all read back and made, for tests.
        self.reused = 0
        self.made = 0

    def path(self, name: str) -> Path:
        """
        Where a cache file lives.

        Args:
            name: The file's name without .npz, like "builtin-ui".

        Returns:
            The full path to the file.
        """
        return self.folder / f"{name}.npz"

    def make_all(
        self,
        name: str,
        wanted: dict[str, Callable[[], np.ndarray]],
        keep_others: bool = False,
    ) -> dict[str, np.ndarray]:
        """
        Get waves from the cache file called name, making any that are
        missing and saving the file if anything changed.

        wanted maps each key to a function that makes that wave. Returns
        a dictionary of key to wave. keep_others keeps waves in the file
        that weren't asked for this time, for sounds registered late.

        Args:
            name: The cache file's name without .npz.
            wanted: Each key mapped to a function that makes its wave.
            keep_others: Whether to keep waves nobody asked for.

        Returns:
            Each wanted key mapped to its wave.
        """

        stored = self._read(name)
        waves = {}
        self.reused = 0
        self.made = 0
        for key, make in wanted.items():
            if key in stored:
                waves[key] = stored[key]
                self.reused += 1
            else:
                waves[key] = np.asarray(make())
                self.made += 1

        to_save = dict(waves)
        if keep_others:
            for key, wave in stored.items():
                to_save.setdefault(key, wave)
        if self.made or set(stored) != set(to_save):
            self._write(name, to_save)
        return waves

    def _read(self, name: str) -> dict[str, np.ndarray]:
        """
        Read every wave in a cache file.

        Args:
            name: The cache file's name without .npz.

        Returns:
            Each key mapped to its wave, or an empty dictionary if the
            file is missing or broken.
        """

        path = self.path(name)
        if not path.exists():
            return {}
        try:
            with np.load(path, allow_pickle=False) as file:
                return {key: file[key] for key in file.files}
        except Exception as error:  # noqa: BLE001 - a bad cache must never crash a game
            print(f"Soundstage: ignoring an unreadable sound cache, {path} ({error})")
            return {}

    def _write(self, name: str, waves: dict[str, np.ndarray]) -> None:
        """
        Save waves to a cache file, replacing it. Prints a note instead
        of crashing if it can't.

        Args:
            name: The cache file's name without .npz.
            waves: Each key mapped to its wave.
        """

        path = self.path(name)
        temporary = path.with_name(path.name + ".tmp")
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            with open(temporary, "wb") as file:
                np.savez(file, **waves)
            # Swapping the finished file in at the end means a game that
            # quits halfway through saving never leaves a broken cache.
            os.replace(temporary, path)
        except Exception as error:  # noqa: BLE001 - a full disk must never crash a game
            print(f"Soundstage: couldn't save the sound cache, {path} ({error})")
