"""
Keys: the framework's own names for keyboard keys.

Games never see pygame key codes. Instead, every key press arrives as
a KeyEvent with a plain name, like "up", "enter", "escape", "a" or
"f1", plus which modifier keys were held down.

This module is the only place outside the Engine that knows pygame's
key codes exist. It works like a phrasebook: translate() looks up a
pygame key and hands back the framework's word for it.

Key names:

    Arrows         up, down, left, right
    Editing        enter, escape, space, tab, backspace, delete
    Movement       home, end, page up, page down
    Function keys  f1 through f12
    Letters        a through z (always lowercase; check shift for capitals)
    Numbers        0 through 9 (the keypad's digits count too)
    Modifiers      shift, control, alt, command (when pressed on their own)

Keys not in this list are ignored for now.
"""

import sys
from dataclasses import dataclass

import pygame

IS_MAC = sys.platform == "darwin"


@dataclass(frozen=True)
class KeyEvent:
    """
    One key press.

    key is the framework's name for the key. text is the character it
    typed, if any, which text boxes will use later. The four flags say
    which modifiers were held.
    """

    key: str
    text: str = ""
    shift: bool = False
    control: bool = False
    alt: bool = False
    command: bool = False

    @property
    def primary(self):
        """
        The main shortcut modifier: Command on macOS, Control elsewhere.
        For example, the settings key is primary plus comma.
        """

        return self.command if IS_MAC else self.control

    @property
    def is_modifier(self):
        """True when this press is just a modifier key on its own."""
        return self.key in ("shift", "control", "alt", "command")


def _build_names():
    names = {
        pygame.K_UP: "up",
        pygame.K_DOWN: "down",
        pygame.K_LEFT: "left",
        pygame.K_RIGHT: "right",
        pygame.K_RETURN: "enter",
        pygame.K_KP_ENTER: "enter",
        pygame.K_ESCAPE: "escape",
        pygame.K_SPACE: "space",
        pygame.K_TAB: "tab",
        pygame.K_BACKSPACE: "backspace",
        pygame.K_DELETE: "delete",
        pygame.K_HOME: "home",
        pygame.K_END: "end",
        pygame.K_PAGEUP: "page up",
        pygame.K_PAGEDOWN: "page down",
        pygame.K_COMMA: "comma",
        pygame.K_PERIOD: "period",
        pygame.K_LSHIFT: "shift",
        pygame.K_RSHIFT: "shift",
        pygame.K_LCTRL: "control",
        pygame.K_RCTRL: "control",
        pygame.K_LALT: "alt",
        pygame.K_RALT: "alt",
        pygame.K_LGUI: "command",
        pygame.K_RGUI: "command",
    }

    for number in range(1, 13):
        names[getattr(pygame, f"K_F{number}")] = f"f{number}"

    for letter in "abcdefghijklmnopqrstuvwxyz":
        names[getattr(pygame, f"K_{letter}")] = letter

    for digit in "0123456789":
        names[getattr(pygame, f"K_{digit}")] = digit
        names[getattr(pygame, f"K_KP_{digit}")] = digit

    return names


_NAMES = _build_names()


def translate(pygame_key, pygame_mods=0, text=""):
    """
    Turn a pygame key code and modifier flags into a KeyEvent.

    Returns None for keys the framework doesn't know yet, so the Engine
    can quietly ignore them.
    """

    name = _NAMES.get(pygame_key)
    if name is None:
        return None

    return KeyEvent(
        key=name,
        text=text,
        shift=bool(pygame_mods & pygame.KMOD_SHIFT),
        control=bool(pygame_mods & pygame.KMOD_CTRL),
        alt=bool(pygame_mods & pygame.KMOD_ALT),
        command=bool(pygame_mods & pygame.KMOD_GUI),
    )
