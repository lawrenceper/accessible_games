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

from .accessible_object import AccessibleObject, Menu, MenuItem, Submenu
from .ambience import (
    AMBIENCES,
    INDOOR,
    OUTDOOR,
    SPECIAL,
    Ambience,
    FootstepMix,
    Patch,
    Room,
    register_ambiences,
)
from .app import App, Timer
from .controls import (
    Button,
    Checkbox,
    ComboBox,
    Control,
    Group,
    Slider,
    TextBox,
)
from .dialog import Dialog
from .footsteps import Footsteps, register_footsteps
from .game_area import GameArea
from .keys import KeyEvent
from .main_menu import MainMenu
from .metadata import (
    ContentNote,
    CustomLicense,
    License,
    MissingContentNotesError,
)
from .mixer import Handle, Mixer
from .mono_assist import MonoAssist, NamedSource
from .number import Number
from .positional import Listener, PositionalSound
from .reader import Block, HelpReader, Line, TextReader
from .screens import Screen, joined
from .settings import (
    BoolSetting,
    ListSetting,
    Setting,
    Settings,
    SliderSetting,
)
from .settings_dialog import SettingsDialog
from .sound_tutorial import SoundTutorial
from .sounds import SoundRegistry
from .speech import CALLOUT, HIGH, LOW, NORMAL, URGENT, Speaker
from .synth import Synth

__all__ = [
    "AMBIENCES",
    "CALLOUT",
    "HIGH",
    "INDOOR",
    "LOW",
    "NORMAL",
    "OUTDOOR",
    "SPECIAL",
    "URGENT",
    "AccessibleObject",
    "Ambience",
    "App",
    "Block",
    "BoolSetting",
    "Button",
    "Checkbox",
    "ComboBox",
    "ContentNote",
    "Control",
    "CustomLicense",
    "Dialog",
    "FootstepMix",
    "Footsteps",
    "GameArea",
    "Group",
    "Handle",
    "HelpReader",
    "KeyEvent",
    "License",
    "Line",
    "ListSetting",
    "Listener",
    "MainMenu",
    "Menu",
    "MenuItem",
    "MissingContentNotesError",
    "Mixer",
    "MonoAssist",
    "NamedSource",
    "Number",
    "Patch",
    "PositionalSound",
    "Room",
    "Screen",
    "Setting",
    "Settings",
    "SettingsDialog",
    "Slider",
    "SliderSetting",
    "SoundRegistry",
    "SoundTutorial",
    "Speaker",
    "Submenu",
    "Synth",
    "TextBox",
    "TextReader",
    "Timer",
    "joined",
    "register_ambiences",
    "register_footsteps",
]
