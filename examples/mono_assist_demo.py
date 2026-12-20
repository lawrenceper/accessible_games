"""
Mono assist demo: walk or run down a long road, dodging rocks and
picking up coins, with mono assist calling them out.

The road is 9 steps wide, from minus 4 on the left to 4 on the right,
and runs north forever. Rocks knock now and then, and coins sparkle
the whole time. Mono assist starts on, set to even, so you hear:

    a chime when something comes into view, low and quiet for a coin,
    high and clear for a rock,
    a spoken callout like "rock front left" or "coin right", again
    whenever its direction changes,
    a sonar ping while something is ahead of you, faster the closer it
    is to dead ahead, and louder the nearer it gets.

Rocks are priority 5 and coins priority 1, so rocks are said first and
get the sonar. Walking into a rock bumps you, and walking into a coin
collects it.

Keys on the road:
    Up Arrow        hold to walk north
    Shift Up Arrow  hold to run
    Left and Right  step one step left or right
    F2              say everything in view, then where you are
    M               switch mono assist between off, even and depth
    C               say your score
    Control         stops speech; waiting callouts still come next
    Escape          pause menu, and Escape again quits to the main menu

Primary plus Comma opens the settings, where Mono assist warning picks
how early things are called out, and Footsteps volume turns your
footsteps up or down.

Run it:
    uv run python examples/mono_assist_demo.py
"""

import random

import numpy as np

from soundstage_games import (
    App,
    ContentNote,
    GameArea,
    KeyEvent,
    License,
    MainMenu,
    MenuItem,
    NamedSource,
    Number,
    PositionalSound,
    Synth,
)

app = App(
    "Mono assist demo",
    artist="Soundstage Games",
    copyright="2026 Soundstage Games contributors",
    license=License.MIT,
    content_notes=ContentNote.NONE,
    mono_assist="even",
)

ROAD_EDGE = 4
WALK_SPEED = 3.0
RUN_SPEED = 7.0
# How far apart things are along the road, and how far ahead and behind
# they're kept.
SPACING = 12.0
AHEAD = 60.0
BEHIND = 10.0
# How close counts as touching a rock or a coin.
TOUCH = 0.6
# Seconds between a rock's knocks.
KNOCK_GAP = 0.9
MONO_NAMES = {
    "off": "Mono assist, off",
    "even": "Mono assist, even",
    "depth": "Mono assist, depth",
}


# ---------- sounds ----------


def make_knock(synth: Synth, seed: int) -> np.ndarray:
    """
    A dull knock, like tapping a big stone.

    Args:
        synth: The Synth.
        seed: The noise seed.

    Returns:
        The wave.
    """

    thump = synth.tone(110, 0.15, harmonics=[0.4, 0.2]) * synth.envelope(0.15, 30)
    grit = synth.lowpass(synth.noise(0.15, seed), 900) * synth.envelope(0.15, 60)
    return synth.finish(thump + 0.5 * grit, 0.6)


def make_sparkle(synth: Synth, seed: int) -> np.ndarray:
    """
    A soft twinkle that loops, for a coin waiting on the road.

    Args:
        synth: The Synth.
        seed: Not used.

    Returns:
        The wave.
    """

    total = 0.8
    wave = np.zeros(synth.length(total))
    for number, pitch in enumerate((1568, 2093, 1760, 2349)):
        bell = synth.bell(pitch, 0.2, decay=20, brightness=0.2)
        wave += synth.place(bell, number * 0.2, total)
    return synth.finish(wave, 0.35)


def make_coin(synth: Synth, seed: int) -> np.ndarray:
    """
    Two quick rising notes for picking up a coin.

    Args:
        synth: The Synth.
        seed: Not used.

    Returns:
        The wave.
    """

    total = 0.25
    low = synth.bell(988, 0.2, decay=15)
    high = synth.bell(1319, 0.2, decay=15)
    wave = synth.place(low, 0, total) + synth.place(high, 0.06, total)
    return synth.finish(wave, 0.5)


def make_bump(synth: Synth, seed: int) -> np.ndarray:
    """
    A thud for walking into a rock.

    Args:
        synth: The Synth.
        seed: Not used.

    Returns:
        The wave.
    """

    return synth.finish(synth.sweep(160, 60, 0.25) * synth.envelope(0.25, 12), 0.7)


app.sounds.register(
    "rock",
    make_knock,
    caption="Rock knocks",
    description="A rock on the road. Don't walk into it.",
    variants=3,
)
app.sounds.register(
    "coin",
    make_sparkle,
    caption="Coin sparkles",
    description="A coin waiting on the road. Walk into it to pick it up.",
)
app.sounds.register(
    "coin.collected",
    make_coin,
    caption="Coin collected",
    description="You picked up a coin.",
    positional=False,
)
app.sounds.register(
    "bump",
    make_bump,
    caption="Bump",
    description="You walked into a rock.",
    positional=False,
)


# ---------- the road ----------


class Road(GameArea):
    """The road. Rocks and coins appear ahead as you go north."""

    def __init__(self) -> None:
        """Make the road, with nothing on it yet."""
        super().__init__("Road")
        self.rocks: list[tuple[NamedSource, float]] = []
        self.coins: list[PositionalSound] = []
        self.score = 0
        self.next_spot = SPACING
        self.random = random.Random()

    def on_pushed(self) -> None:
        """Start in the middle of the road with footsteps on gravel."""
        self.steps = self.footsteps("gravel")
        self.place_things()

    def place_things(self) -> None:
        """Put a rock or a coin every SPACING steps, out to AHEAD."""
        while self.next_spot < self.listener.y + AHEAD:
            x = float(self.random.randint(-ROAD_EDGE, ROAD_EDGE))
            y = self.next_spot
            if self.random.random() < 0.6:
                self.rocks.append((self.track("rock", x, y, priority=5), 0.0))
            else:
                coin = self.play_at(
                    "coin", x, y, loop=True, fade_in=0.5, callout="coin", priority=1
                )
                self.coins.append(coin)
            self.next_spot += SPACING

    def on_key(self, event: KeyEvent) -> None:
        """
        Step sideways, check the score, or switch mono assist.

        Args:
            event: The key pressed.
        """

        key = event.key
        if key in ("left", "right") and not event.repeat:
            step = -1 if key == "left" else 1
            x = max(-ROAD_EDGE, min(ROAD_EDGE, self.listener.x + step))
            if x == self.listener.x:
                self.app.sounds.play("ui.edge")
            else:
                self.listener.move_to(x, self.listener.y)
                self.steps.step()
                self.touch()
        elif key == "c" and not event.repeat:
            self.speak(f"{Number(self.score)} coins")
        elif key == "m" and not event.repeat:
            setting = self.app.soundstage_settings.get("Mono assist")
            modes = list(MONO_NAMES)
            setting.set_value(modes[(modes.index(setting.value) + 1) % len(modes)])
            self.speak(MONO_NAMES[setting.value])

    def on_update(self, seconds: float) -> None:
        """
        Walk while Up is held, knock the rocks, and tidy up behind.

        Args:
            seconds: The seconds since the last frame.
        """

        if self.is_held("up"):
            running = self.is_held("shift")
            speed = RUN_SPEED if running else WALK_SPEED
            if running and self.steps.gait != "run":
                self.steps.run()
            elif not running and self.steps.gait != "walk":
                self.steps.walk()
            self.listener.move_to(self.listener.x, self.listener.y + speed * seconds)
            self.touch()
            self.place_things()
        elif self.steps.moving:
            self.steps.stop()
        self.knock(seconds)
        self.tidy()

    def knock(self, seconds: float) -> None:
        """
        Knock each rock now and then, placed where it sits.

        Args:
            seconds: The seconds since the last frame.
        """

        knocked = []
        for rock, wait in self.rocks:
            wait -= seconds
            if wait <= 0:
                self.play_at("rock", rock.x, rock.y)
                wait = KNOCK_GAP
            knocked.append((rock, wait))
        self.rocks = knocked

    def touch(self) -> None:
        """Bump into a rock or pick up a coin you're standing on."""
        x, y = self.listener.x, self.listener.y
        for rock, wait in list(self.rocks):
            if abs(rock.x - x) < TOUCH and abs(rock.y - y) < TOUCH:
                rock.remove()
                self.rocks.remove((rock, wait))
                self.play("bump")
                self.speak("Bump", interrupt=False)
        for coin in list(self.coins):
            if abs(coin.x - x) < TOUCH and abs(coin.y - y) < TOUCH:
                coin.stop()
                self.coins.remove(coin)
                self.score += 1
                self.play("coin.collected")

    def tidy(self) -> None:
        """Forget rocks and coins left far behind."""
        behind = self.listener.y - BEHIND
        for rock, wait in list(self.rocks):
            if rock.y < behind:
                rock.remove()
                self.rocks.remove((rock, wait))
        for coin in list(self.coins):
            if coin.y < behind:
                coin.stop(fade_out=0.3)
                self.coins.remove(coin)


# ---------- the main menu ----------


def start(item: MenuItem) -> None:
    """
    Start a new walk down the road.

    Args:
        item: The menu item chosen.
    """

    app.push(Road())


main = MainMenu("Mono assist demo")
main.add_item(
    "Start",
    start,
    hint=(
        "Hold Up Arrow to walk, Left and Right to step aside, "
        "F2 for what's around, and M to switch mono assist."
    ),
)

if __name__ == "__main__":
    app.run(main)
