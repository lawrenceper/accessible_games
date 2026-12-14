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
    Punctuation    comma and period by name, and any other key that types a
                   character by that character, like "/" or "é"

Keys not in this list are ignored for now.
"""

import sys
from dataclasses import dataclass, replace

import pygame

IS_MAC = sys.platform == "darwin"


@dataclass(frozen=True)
class KeyEvent:
    """
    One key press.

    key is the framework's name for the key. text is the character it
    typed, if any, which text boxes will use later. The four flags say
    which modifiers were held. repeat is True when the key is being held
    down and this press is a repeat (see KeyRepeat), so a screen can
    treat repeats differently, like a menu moving without speaking.
    """

    key: str
    text: str = ""
    shift: bool = False
    control: bool = False
    alt: bool = False
    command: bool = False
    repeat: bool = False

    @property
    def primary(self) -> bool:
        """
        The main shortcut modifier: Command on macOS, Control elsewhere.
        For example, the settings key is primary plus comma.
        """

        return self.command if IS_MAC else self.control

    @property
    def word(self) -> bool:
        """
        The modifier that moves by word in text: Option (alt) on macOS,
        Control elsewhere. For example, word plus Right Arrow.
        """

        return self.alt if IS_MAC else self.control

    @property
    def is_modifier(self) -> bool:
        """True when this press is just a modifier key on its own."""
        return self.key in ("shift", "control", "alt", "command")


# Key repeat timing, decided December 11, 2026.
REPEAT_DELAY = 1.0  # seconds held before the first repeat
REPEAT_INTERVAL = 0.25  # seconds between repeats at first
FAST_REPEAT_AFTER = 5.0  # seconds of repeating before it speeds up
FAST_REPEAT_INTERVAL = 0.125  # seconds between repeats once it's fast


class KeyRepeat:
    """
    Makes a held key press again and again, like holding a key in a
    text editor.

    Holding a key does nothing extra for the first second. Then it
    repeats every quarter second, and once it has been repeating for
    five seconds it speeds up to every eighth of a second, so long lists
    scroll faster the longer the key is held. Only one key repeats at a
    time, the last one pressed, and lone modifier keys never repeat.

    It's a metronome that only ticks while a finger is on the key: the
    App tells it when keys go down and up, moves it along each frame
    with update(seconds), and gets back the repeat presses that are due.
    """

    def __init__(self) -> None:
        """Start with no key held."""

        self.held: KeyEvent | None = None
        self._seconds_held = 0.0
        self._next_repeat = REPEAT_DELAY

    def press(self, event: KeyEvent) -> None:
        """
        A key went down. It becomes the held key, unless it's a modifier.

        Args:
            event: The KeyEvent for the key that went down.
        """

        if event.is_modifier:
            return
        self.held = event
        self._seconds_held = 0.0
        self._next_repeat = REPEAT_DELAY

    def release(self, key: str) -> bool:
        """
        A key came up. Returns True if it was the held key, which stops
        repeating.
        """

        if self.held is None or self.held.key != key:
            return False
        self.held = None
        return True

    def stop(self) -> None:
        """Forget the held key, like when the window loses focus."""
        self.held = None

    def update(self, seconds: float) -> list[KeyEvent]:
        """
        Move time along and collect the repeat presses that are due.

        Args:
            seconds: How long since the last update.

        Returns:
            A list of KeyEvents with repeat set to True, empty if no
            repeat is due or no key is held.
        """

        if self.held is None:
            return []
        self._seconds_held += seconds
        repeats = []
        while self._seconds_held >= self._next_repeat:
            repeats.append(replace(self.held, repeat=True))
            fast = self._next_repeat >= REPEAT_DELAY + FAST_REPEAT_AFTER
            self._next_repeat += FAST_REPEAT_INTERVAL if fast else REPEAT_INTERVAL
        return repeats


def _build_names() -> dict[int, str]:
    """
    Make the phrasebook from pygame key codes to the framework's names.

    Returns:
        A dictionary from each pygame key code to its key name.
    """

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


def character_name(pygame_key: int) -> str | None:
    """
    Name a key that types a character, like "/" or "é", by that character.

    SDL gives these keys the code of the character they type without
    Shift, on whatever keyboard layout the player uses, so the same key
    gets the same name going down and coming up.

    Args:
        pygame_key: pygame's code for the key.

    Returns:
        The character, or None if the key doesn't type one.
    """

    if 32 < pygame_key < 0x110000 and chr(pygame_key).isprintable():
        return chr(pygame_key).lower()
    return None


def translate(pygame_key: int, pygame_mods: int = 0, text: str = "") -> KeyEvent | None:
    """
    Turn a pygame key code and modifier flags into a KeyEvent.

    Args:
        pygame_key: pygame's code for the key.
        pygame_mods: pygame's flags for the modifier keys held down.
        text: The character the key typed, if any.

    Returns:
        A KeyEvent, or None for keys the framework doesn't know yet, so
        the Engine can quietly ignore them.
    """

    name = _NAMES.get(pygame_key) or character_name(pygame_key)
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
