"""
Screens: the things the Engine stacks on top of each other.

Think of the screen stack like a stack of plates. Only the top plate
hears the keyboard. Pushing a new screen puts a plate on top and speaks
its title. Popping takes the top plate off and re-announces the one
underneath, so the player always knows where they landed.

Menus, dialogs, the help reader, the console and the game area will all
be Screens. For now, games can subclass Screen directly.
"""


def joined(*parts):
    """
    Join the parts that aren't empty with periods, so a screen reader
    pauses between them: joined("Menu closed", "Main") is
    "Menu closed. Main".
    """

    return ". ".join(part for part in parts if part)


class Screen:
    """
    The base class for everything that goes on the screen stack.

    Subclasses usually override handle_key, and sometimes announce and
    update. self.app is filled in when the screen is pushed, so a
    screen can speak with self.speak() and move around the stack with
    self.app.push() and self.app.pop().
    """

    def __init__(self, title):
        self.title = title
        self.app = None

    def speak(self, text, interrupt=True):
        """A shortcut for speaking through the app's Speaker."""
        self.app.speaker.speak(text, interrupt)

    def announce(self, prefix=""):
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

    def handle_key(self, event):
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

    def key_released(self, key):
        """
        Called when a held key comes back up, with its name. Only the
        key that was repeating counts. A menu uses this to speak the
        item the player landed on after holding an arrow.
        """

    def update(self, seconds):
        """Called once per frame with the seconds since the last frame."""

    def on_pushed(self):
        """Called right after this screen goes on the stack."""

    def on_popped(self):
        """Called right after this screen comes off the stack."""
