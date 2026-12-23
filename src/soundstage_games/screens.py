"""
Screens: the things the Engine stacks on top of each other.

Think of the screen stack like a stack of plates. Only the top plate
hears the keyboard. Pushing a new screen puts a plate on top and speaks
its title. Popping takes the top plate off and re-announces the one
underneath, so the player always knows where they landed.

Menus, dialogs, the help reader, the console and the game area will all
be Screens. For now, games can subclass Screen directly.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .speech import NORMAL, SpeechText

if TYPE_CHECKING:
    from .app import App
    from .keys import KeyEvent


def joined(*parts: str) -> str:
    """
    Join the parts that aren't empty with periods, so a screen reader
    pauses between them: joined("Menu closed", "Main") is
    "Menu closed. Main". A part that already ends in a period, question
    mark or exclamation mark just gets a space, so it never doubles up
    into "Enter.. Main".

    Args:
        *parts: The pieces of text to join. Empty ones are skipped.

    Returns:
        The joined text.
    """

    text = ""
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if text:
            text += " " if text.endswith((".", "?", "!")) else ". "
        text += part
    return text


class Screen:
    """
    The base class for everything that goes on the screen stack.

    Subclasses usually override handle_key, and sometimes announce and
    update. self.app is filled in when the screen is pushed, so a
    screen can speak with self.speak() and move around the stack with
    self.app.push() and self.app.pop().
    """

    def __init__(self, title: str) -> None:
        """
        Make a screen.

        Args:
            title: What the screen is called, spoken when it's pushed.
        """

        self.title = title
        self.app: App | None = None

    @property
    def focus_name(self) -> str:
        """
        The name of what the player is on, for the caption view's
        header, like a menu's focused item. Empty for screens with
        nothing to focus, like a GameArea.
        """

        return ""

    def speak(
        self,
        text: SpeechText,
        interrupt: bool = True,
        key: str | None = None,
        priority: int = NORMAL,
        replace: bool = False,
        max_age: float | None = None,
        own_voice: bool = False,
    ) -> None:
        """
        A shortcut for speaking through the app's Speaker (see
        Speaker.speak for what each argument does).

        Args:
            text: What to say, or a function that returns it.
            interrupt: Whether to stop current speech and the line first.
            key: What the message is about, or None.
            priority: LOW, NORMAL, HIGH or URGENT.
            replace: Whether to cut off speech with the same key.
            max_age: Seconds it may wait before it's dropped, or None.
            own_voice: Whether to use the game's own voice even while
                the screen reader is in use.
        """
        self.app.speaker.speak(
            text,
            interrupt,
            key=key,
            priority=priority,
            replace=replace,
            max_age=max_age,
            own_voice=own_voice,
        )

    def announce(self, prefix: str = "") -> None:
        """
        Say where the player is. Called when the screen is pushed and
        again when the player comes back to it. The default just speaks
        the title. A menu adds the focused item, for example.

        prefix is something to say first in the same sentence, like
        "Menu closed" when the player escapes out of a menu back to
        this screen. Screens that override announce should take prefix
        too and say it first, which joined() makes easy.
        """

        self.speak(joined(prefix, self.title))

    def where_am_i(self) -> None:
        """
        Answer F2, the "where am I?" key, by saying the screen's title.
        A GameArea adds mono assist's view of what's around.
        """

        self.speak(self.title)

    def handle_key(self, event: KeyEvent) -> bool:
        """
        Respond to a KeyEvent. Return True if the key was used.

        Holding a key sends repeats with event.repeat set to True.
        Screens should ignore repeats of keys that shouldn't happen
        twice by accident, like Enter. The default makes Escape go back to the screen underneath, as
        long as there is one, since Escape means "back" everywhere.
        """

        if event.key == "escape" and not event.repeat and len(self.app.screens) > 1:
            self.app.pop()
            return True
        return False

    def key_released(self, key: str) -> None:
        """
        Called when a held key comes back up, with its name. Only the
        key that was repeating counts. A menu uses this to speak the
        item the player landed on after holding an arrow.
        """

    def key_up(self, key: str) -> None:
        """
        Called for every key that comes back up, with its name. Most
        screens don't need it. A GameArea passes it on to the game.

        Args:
            key: The name of the key that came up.
        """

    def update(self, seconds: float) -> None:
        """Called once per frame with the seconds since the last frame."""

    def on_pushed(self) -> None:
        """Called right after this screen goes on the stack."""

    def on_popped(self) -> None:
        """Called right after this screen comes off the stack."""

    def on_covered(self) -> None:
        """Called when another screen is pushed on top of this one."""

    def on_uncovered(self) -> None:
        """Called when the screen on top of this one is popped, so this
        one is on top again. It's called before announce."""
