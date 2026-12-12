"""
Footsteps demo: hear every built-in surface, walking, running and landing.

It opens straight into a GameArea, a bit like a treadmill: pick a
surface, then start walking or running on it, and change the surface
while you go to hear the difference.

Keys:
    Up and Down     pick the surface, like "Snow. Nine of fifteen"
    W               start or stop walking
    R               start or stop running
    Space           land from a jump
    D               describe the surface
    Escape          pause menu, and Escape again quits
    Control         silences speech

Run it:
    uv run python examples/footsteps_demo.py
"""

from soundstage_games import App, GameArea, KeyEvent, Number, register_footsteps
from soundstage_games.footstep_sounds import SURFACES

app = App(
    "Footsteps demo",
    artist="Lawrence",
    copyright="2026 Lawrence",
    license="MIT",
)
# Every surface is made at startup, so switching never pauses to make one.
register_footsteps(app.sounds)

surfaces = list(SURFACES)


class Treadmill(GameArea):
    """Walk or run in place on any surface."""

    def __init__(self) -> None:
        """Start on the first surface, standing still."""
        super().__init__("Footsteps. Up and down pick a surface, W walks, R runs")
        self.index = 0
        self.steps = None

    def on_pushed(self) -> None:
        """Make the footsteps once the game area is on the stack."""
        self.steps = self.footsteps(surfaces[self.index])

    def on_key(self, event: KeyEvent) -> None:
        """
        Pick a surface, walk, run or land.

        Args:
            event: The key pressed.
        """

        if event.key in ("up", "down"):
            step = 1 if event.key == "down" else -1
            self.index = (self.index + step) % len(surfaces)
            self.steps.set_surface(surfaces[self.index])
            self.speak(
                f"{surfaces[self.index].capitalize()}. "
                f"{Number(self.index + 1)} of {Number(len(surfaces))}"
            )
        elif event.repeat:
            return
        elif event.key == "w":
            self.toggle("walk")
        elif event.key == "r":
            self.toggle("run")
        elif event.key == "space":
            self.steps.land()
        elif event.key == "d":
            self.speak(SURFACES[surfaces[self.index]][1])

    def toggle(self, gait: str) -> None:
        """
        Start walking or running, or stop if already doing it.

        Args:
            gait: "walk" or "run".
        """

        if self.steps.gait == gait:
            self.steps.stop()
            self.speak("Stopped")
        elif gait == "walk":
            self.steps.walk(0.5)
            self.speak("Walking")
        else:
            self.steps.run(0.3)
            self.speak("Running")


if __name__ == "__main__":
    app.run(Treadmill())
