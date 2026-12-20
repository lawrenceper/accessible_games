"""
Ambience demo: walk through every built-in zone and hear how it sounds.

There are 31 zones in three categories: outdoor places, from a river
and a forest to a busy street and a transit station; indoor places,
from a mansion to a programming lab, a gymnasium and a stadium; and
special places, like the inside of a car, a train, an airplane or a
spaceship, a science lab and a factory. Each has its own sound, little
events now and then (birds, passing cars, thunder, computer beeps), and
its own ground underfoot. Some ground is mixed: snow is sometimes ice
and a forest is sometimes rocks, so walk a while and listen for
patches.

Indoors and in special places, your footsteps and the zone's events
echo to match the room. The echoes are made in the background, so for
the first moment in a new room, steps can sound dry until their echo is
ready. The Reverb setting chooses what echoes: the ambience only, the
ambience and game sounds, or nothing.

Keys:
    Up Arrow        hold to walk
    Shift Up Arrow  hold to run
    Right Arrow     the next zone
    Left Arrow      the zone before
    Space           jump, to hear a landing on the ground here
    Z               say the zone you're in
    C               say the zone's category
    Escape          pause menu, and Escape again quits to the main menu

Primary plus Comma opens the settings, where Ambience volume and
Footsteps volume balance the two, and Reverb changes the echoes.

Run it:
    uv run python examples/ambience_demo.py
"""

from soundstage_games import (
    AMBIENCES,
    App,
    ContentNote,
    GameArea,
    KeyEvent,
    License,
    MainMenu,
    MenuItem,
    register_ambiences,
)

app = App(
    "Ambience demo",
    artist="Soundstage Games",
    copyright="2026 Soundstage Games contributors",
    license=License.MIT,
    content_notes=ContentNote.SUDDEN_LOUD_SOUNDS,
)
# Make every zone's sounds at startup, so switching never pauses.
register_ambiences(app.sounds)

ZONES = list(AMBIENCES)
CATEGORY_NAMES = {
    "outdoor": "Outdoor",
    "indoor": "Indoor",
    "special": "Special place",
}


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
        elif event.key == "c":
            self.speak(CATEGORY_NAMES[AMBIENCES[self.zone].category])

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
