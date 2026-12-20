"""
UI sounds demo: listen to every built-in interface sound, one by one.

It's a simple list, like a tiny version of the "learn game sounds" menu
every game will get later. Up and down move through the sounds and say
each one's caption, Enter or Space plays it, and D reads its longer
description.

Keys:
    Up, Down       move to the previous or next sound
    Home, End      jump to the first or last sound
    Enter, Space   play the sound
    D              describe the sound
    F1             help
    Escape         quit
    Control        silences speech

Run it:
    uv run python examples/ui_sounds_demo.py
"""

from soundstage_games import App, ContentNote, KeyEvent, License, Number, Screen
from soundstage_games.sounds import SoundEntry

HELP = (
    "Up and down move through the sounds. Enter or space plays one. "
    "D describes it. Home and end jump to the first or last. Escape quits."
)


class UISoundsScreen(Screen):
    """A list of every built-in ui sound, to hear and read about."""

    def __init__(self) -> None:
        """Start with an empty list, filled in once the screen is pushed."""
        super().__init__("UI sounds. Press F1 for help")
        self.entries: list[SoundEntry] = []
        self.position = 0

    def on_pushed(self) -> None:
        """Gather every registered sound whose name starts with ui."""
        self.entries = [
            e for e in self.app.sounds.entries() if e.name.startswith("ui.")
        ]

    def announce(self, prefix: str = "") -> None:
        """
        Say the title, then how many sounds there are.

        Args:
            prefix: Something to say first, or empty text for nothing.
        """

        super().announce(prefix)
        self.speak(
            f"{Number(len(self.entries))} sounds. Down arrow to start.",
            interrupt=False,
        )

    def handle_key(self, event: KeyEvent) -> bool:
        """
        Move, play, describe or get help. Other keys go to Screen, so
        Escape quits.

        Args:
            event: The key pressed.

        Returns:
            True if the key was used.
        """

        last = len(self.entries) - 1
        if event.key in ("up", "down", "home", "end"):
            moves = {
                "up": max(0, self.position - 1),
                "down": min(last, self.position + 1),
                "home": 0,
                "end": last,
            }
            self.position = moves[event.key]
            self.say_current()
        elif event.key in ("enter", "space"):
            self.app.sounds.play(self.current.name)
        elif event.key == "d":
            self.speak(self.current.description)
        elif event.key == "f1":
            self.speak(HELP)
        else:
            return super().handle_key(event)
        return True

    @property
    def current(self) -> SoundEntry:
        """The sound the player is on."""
        return self.entries[self.position]

    def say_current(self) -> None:
        """Say the current sound's caption if it has one, then its name
        and position."""
        entry = self.current
        position = f"{Number(self.position + 1)} of {Number(len(self.entries))}"
        parts = [entry.caption, entry.name, position]
        self.speak(", ".join(part for part in parts if part))


if __name__ == "__main__":
    App(
        "UI Sounds Demo",
        artist="Soundstage Games",
        copyright="2026 Soundstage Games contributors",
        license=License.MIT,
        content_notes=ContentNote.NONE,
    ).run(UISoundsScreen())
