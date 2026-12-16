"""
Ambience demo: walk through every built-in zone and hear how it sounds.

There are 16 zones, from a river and a forest to a rainy city, a
mansion and a DIY recording studio. Each has its own sound, little
events now and then (birds, passing cars, thunder, a creaking floor),
and its own ground underfoot. Some ground is mixed: snow is sometimes
ice and a forest is sometimes rocks, so walk a while and listen for
patches. Indoors, your footsteps echo to match the room.

Keys:
    Up Arrow        hold to walk
    Shift Up Arrow  hold to run
    Right Arrow     the next zone
    Left Arrow      the zone before
    Space           jump, to hear a landing on the ground here
    Z               say the zone you're in
    Escape          pause menu, and Escape again quits to the main menu

Primary plus Comma opens the settings, where Ambience volume and
Footsteps volume balance the two.

Run it:
    uv run python examples/ambience_demo.py
"""

from soundstage_games import (
    AMBIENCES,
    App,
    GameArea,
    KeyEvent,
    MainMenu,
    MenuItem,
    register_ambiences,
)

app = App(
    "Ambience demo",
    artist="Soundstage Games",
    copyright="2026 Soundstage Games contributors",
    license="MIT",
)
# Make every zone's sounds at startup, so switching never pauses.
register_ambiences(app.sounds)

ZONES = list(AMBIENCES)


class Walk(GameArea):
    """A walk through every zone, one at a time."""

    def __init__(self) -> None:
        """Start in the first zone."""
        super().__init__("Ambience walk")
        self.number = 0

    def on_pushed(self) -> None:
        """Make footsteps that follow the zone, and step into the first."""
        self.steps = self.footsteps()
        self.set_zone(ZONES[self.number])

    def on_key(self, event: KeyEvent) -> None:
        """
        Change zones, jump, or say where you are.

        Args:
            event: The key pressed.
        """

        if event.repeat:
            return
        if event.key in ("left", "right"):
            step = 1 if event.key == "right" else -1
            self.number = (self.number + step) % len(ZONES)
            self.app.speaker.silence()
            self.set_zone(ZONES[self.number])
        elif event.key == "space":
            self.steps.land()
        elif event.key == "z":
            self.speak(AMBIENCES[self.zone].title)

    def on_update(self, seconds: float) -> None:
        """
        Walk or run while Up is held.

        Args:
            seconds: The seconds since the last frame.
        """

        if self.is_held("up"):
            if self.is_held("shift"):
                if self.steps.gait != "run":
                    self.steps.run()
            elif self.steps.gait != "walk":
                self.steps.walk()
        elif self.steps.moving:
            self.steps.stop()


def start(item: MenuItem) -> None:
    """
    Start the walk.

    Args:
        item: The menu item chosen.
    """

    app.push(Walk())


main = MainMenu("Ambience demo")
main.add_item(
    "Start walking",
    start,
    hint="Hold Up Arrow to walk, and Left and Right to change zones.",
)

if __name__ == "__main__":
    app.run(main)
