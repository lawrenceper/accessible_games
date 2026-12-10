"""
Soundstage Games: a framework for building self-voicing, accessible audio games.

Games built on Soundstage Games never import pygame. The framework owns the
window, the event loop, keyboard input, speech, focus and audio, so a game
only writes accessible objects, menus, dialogs, game logic and sounds.

This package is in its earliest stage. See soundstage-games-design.md in the
repository for the full plan.
"""

from importlib.metadata import version

# pyproject.toml is the one place the version is written down.
__version__ = version("soundstage-games")

from .app import App
from .keys import KeyEvent
from .mixer import Handle, Mixer
from .screens import Screen
from .sounds import SoundRegistry
from .synth import Synth

__all__ = ["App", "Handle", "KeyEvent", "Mixer", "Screen", "SoundRegistry", "Synth"]
