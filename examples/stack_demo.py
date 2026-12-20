"""
Screen stack demo: the smallest real game built on Soundstage Games.

It never imports pygame. It only uses the framework's App, Screen and
key names, which is the whole point.

Keys on the main screen:
    Up and Down    move through the rooms
    Enter          go into the room you're on
    Any letter     speaks "you pressed the E key"
    F1             help
    Escape         quit

Inside a room:
    Enter          describe the room again
    Escape         go back to the main screen
    Control        silences speech, anywhere

Run it:
    uv run python examples/stack_demo.py
"""

from soundstage_games import App, ContentNote, KeyEvent, License, Screen, joined

ROOMS = [
    ("Kitchen", "Something is bubbling on the stove."),
    ("Library", "Old books creak on the shelves."),
    ("Garden", "Crickets chirp somewhere in the grass."),
]


class RoomScreen(Screen):
    """One room. Enter describes it again, and Escape goes back."""

    def __init__(self, name: str, description: str) -> None:
        """
        Make a room screen.

        Args:
            name: The room's name, used as the title.
            description: What the room sounds like.
        """

        super().__init__(name)
        self.description = description

    def announce(self, prefix: str = "") -> None:
        """
        Say the room's name and description.

        Args:
            prefix: Something to say first, or empty text for nothing.
        """

        self.speak(joined(prefix, self.title, self.description))

    def handle_key(self, event: KeyEvent) -> bool:
        """
        Describe the room again on Enter. Other keys go to Screen, so
        Escape goes back.

        Args:
            event: The key pressed.

        Returns:
            True if the key was used.
        """

        if event.key == "enter":
            self.announce()
            return True
        return super().handle_key(event)


class MainScreen(Screen):
    """The list of rooms. Up and Down pick one, and Enter goes in."""

    def __init__(self) -> None:
        """Start on the first room."""
        super().__init__("Soundstage demo")
        self.index = 0

    def current_room(self) -> str:
        """
        Describe the room the player is on.

        Returns:
            Its name and position, like "Kitchen, 1 of 3".
        """

        name, _ = ROOMS[self.index]
        return f"{name}, {self.index + 1} of {len(ROOMS)}"

    def announce(self, prefix: str = "") -> None:
        """
        Say the title and the room the player is on.

        Args:
            prefix: Something to say first, or empty text for nothing.
        """

        self.speak(joined(prefix, self.title, self.current_room()))

    def handle_key(self, event: KeyEvent) -> bool:
        """
        Move between rooms, go in, get help, quit, or name a letter key.

        Args:
            event: The key pressed.

        Returns:
            True if the key was used.
        """

        if event.key in ("up", "down"):
            step = -1 if event.key == "up" else 1
            self.index = (self.index + step) % len(ROOMS)
            self.speak(self.current_room())
        elif event.key == "enter":
            self.app.push(RoomScreen(*ROOMS[self.index]))
        elif event.key == "f1":
            self.speak(
                "Up and down arrows pick a room. Enter goes in. "
                "Escape goes back, or quits from here. Control stops speech."
            )
        elif event.key == "escape":
            self.app.pop()  # popping the last screen ends the game
        elif len(event.key) == 1 and event.key.isalpha():
            self.speak(f"You pressed the {event.key.upper()} key")
        else:
            return False
        return True


def main() -> None:
    """Make the App and start on the main screen."""
    app = App(
        "Soundstage Demo",
        artist="Soundstage Games",
        copyright="2026 Soundstage Games contributors",
        license=License.MIT,
        content_notes=ContentNote.NONE,
    )
    app.run(MainScreen())


if __name__ == "__main__":
    main()
