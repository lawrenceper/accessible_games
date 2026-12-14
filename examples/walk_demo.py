"""
Walk demo: a small field to walk around, with sounds placed in the world.

The field is 21 steps across, from minus 10 to 10 each way, with you
starting in the middle facing north. The ground changes as you go:
grass in the middle, a wooden bridge running north and south through
the middle of the east side, and gravel along the south edge. A
campfire crackles to the north east, a stream runs along the west edge,
and a bird sings now and then from a tree in the north west. Walk
around them and listen: things to your right are in your right ear,
closer is louder, and anything behind you sounds muffled.

Keys in the field:
    Up Arrow        hold to walk forward, a step at a time
    Shift Up Arrow  hold to run
    Left and Right  turn a quarter turn
    Down Arrow      turn around
    C               say where you are
    F               say which way you face
    M               switch mono assist between off, even and depth
    Escape          pause menu, and Escape again quits to the main menu
    Control         silences speech

The main menu also has Learn game sounds, which plays every sound in
the demo with its caption and description.

Run it:
    uv run python examples/walk_demo.py
"""

import random

import numpy as np

from soundstage_games import (
    App,
    GameArea,
    KeyEvent,
    Menu,
    MenuItem,
    Number,
    SoundTutorial,
    Synth,
)

app = App(
    "Walk demo",
    artist="Lawrence",
    copyright="2026 Lawrence",
    license="MIT",
)

FIELD_EDGE = 10
COMPASS = {0: "north", 90: "east", 180: "south", 270: "west"}
# What M steps through, to compare mono assist's modes by ear (see
# MONO_MODES in mixer.py), and what it says for each.
MONO_NAMES = {
    "off": "Mono assist, off",
    "even": "Mono assist, even",
    "depth": "Mono assist, depth",
}
FIRE_SPOT = (5, 6)
BIRD_SPOT = (-6, 7)
STREAM_X = -9


# ---------- sounds ----------


def make_fire(synth: Synth, seed: int) -> np.ndarray:
    """
    A crackling campfire, made to loop: a low rumble of flames with
    sharp little pops scattered through it.

    Args:
        synth: The Synth.
        seed: The noise seed.

    Returns:
        The wave.
    """

    rng = np.random.default_rng(seed)

    def fire(duration: float) -> np.ndarray:
        """The fire for this many seconds."""
        roar = synth.lowpass(synth.noise(duration, seed), 400) * 0.5
        pops = np.zeros(synth.length(duration))
        for _ in range(int(duration * 14)):
            size = rng.uniform(0.004, 0.015)
            pop = synth.highpass(synth.noise(size, int(rng.integers(1, 99999))), 1500)
            pop *= synth.envelope(size, 400) * rng.uniform(0.2, 1.0)
            pops += synth.place(pop, rng.uniform(0, duration - size), duration)
        return roar + pops

    return synth.finish(synth.loop(fire, 3.0), 0.6)


def make_stream(synth: Synth, seed: int) -> np.ndarray:
    """
    A babbling stream, made to loop: soft rushing water that rises and
    falls a little, with a wide stereo spread.

    Args:
        synth: The Synth.
        seed: The noise seed.

    Returns:
        The wave.
    """

    def water(duration: float) -> np.ndarray:
        """The stream for this many seconds, in stereo."""

        def side(side_seed: int) -> np.ndarray:
            """One ear's water."""
            rush = synth.bandpass(synth.noise(duration, side_seed), 300, 3000)
            t = synth.time(duration)
            return rush * (0.7 + 0.3 * np.sin(2 * np.pi * 0.4 * t + side_seed))

        return synth.spread(side, seed, width=0.6)

    return synth.finish(synth.loop(water, 4.0, overlap=1.0), 0.5)


def make_bird(synth: Synth, seed: int) -> np.ndarray:
    """
    A bird's call: two or three quick, bright chirps that swoop up.

    Args:
        synth: The Synth.
        seed: Picks the call's pitch and rhythm.

    Returns:
        The wave.
    """

    rng = np.random.default_rng(seed)
    total = 0.6
    wave = np.zeros(synth.length(total))
    at = 0.0
    for _ in range(int(rng.integers(2, 4))):
        size = rng.uniform(0.06, 0.1)
        low = rng.uniform(2500, 3200)
        chirp = synth.sweep(low, low * 1.5, size, curve=0.6)
        chirp *= synth.envelope(size, 25, 0.01)
        wave += synth.place(chirp, at, total)
        at += size + rng.uniform(0.03, 0.08)
    return synth.finish(wave, 0.5)


app.sounds.register(
    "fire",
    make_fire,
    caption="A campfire crackles",
    description="A campfire in the north east of the field. Walk toward it.",
    bus="ambience",
)
app.sounds.register(
    "stream",
    make_stream,
    caption="A stream babbles",
    description="A stream running all along the west edge of the field.",
    bus="ambience",
)
app.sounds.register(
    "bird",
    make_bird,
    caption="A bird sings",
    description="A bird in a tree in the north west, singing now and then.",
    variants=4,
)


# ---------- the field ----------


class Field(GameArea):
    """The field you walk around in."""

    def __init__(self) -> None:
        """Make the field, with you in the middle facing north."""
        super().__init__("The field. Hold up arrow to walk", hearing_distance=24)
        self.x = 0
        self.y = 0
        self.steps = None
        self.stream = None

    def on_pushed(self) -> None:
        """Start the sounds of the field and your footsteps."""
        self.listener.move_to(self.x, self.y)
        self.listener.facing = 0
        self.steps = self.footsteps(self.ground(), on_step=self.step_forward)
        self.play_at("fire", *FIRE_SPOT, loop=True, fade_in=1.0)
        self.stream = self.play_at("stream", STREAM_X, self.y, loop=True, fade_in=1.0)
        self.after(random.uniform(2, 5), self.sing)

    def ground(self) -> str:
        """
        The surface under your feet.

        Returns:
            Its name, like "grass".
        """

        if self.y <= -FIELD_EDGE + 1:
            return "gravel"
        if 3 <= self.x <= 4:
            return "wood"
        return "grass"

    def sing(self) -> None:
        """The bird sings, then waits a while to sing again."""
        self.play_at("bird", *BIRD_SPOT)
        self.after(random.uniform(4, 9), self.sing)

    def on_key(self, event: KeyEvent) -> None:
        """
        Walk, run, turn, or ask where you are.

        Args:
            event: The key pressed.
        """

        if event.key == "up" and not event.repeat:
            if event.shift:
                self.steps.run(0.3)
            else:
                self.steps.walk(0.5)
        elif event.repeat:
            return
        elif event.key in ("left", "right", "down"):
            turn = {"left": -90, "right": 90, "down": 180}[event.key]
            self.listener.turn(turn)
            self.speak(COMPASS[round(self.listener.facing) % 360])
        elif event.key == "c":
            self.speak(self.where())
        elif event.key == "f":
            self.speak(f"Facing {COMPASS[round(self.listener.facing) % 360]}")
        elif event.key == "m":
            self.next_mixdown()

    def next_mixdown(self) -> None:
        """Switch to mono assist's next mode, fading into it, and say it."""
        modes = list(MONO_NAMES)
        mode = modes[(modes.index(app.mixer.mono_mode) + 1) % len(modes)]
        app.mixer.set_mono(mode)
        self.speak(MONO_NAMES[mode])

    def on_key_up(self, key: str) -> None:
        """
        Stop walking when the up arrow comes up.

        Args:
            key: The name of the key that came up.
        """

        if key == "up":
            self.steps.stop()

    def on_update(self, seconds: float) -> None:
        """
        Keep the stream beside you, since it runs the whole west edge.

        Args:
            seconds: The seconds since the last frame.
        """

        if self.stream is not None:
            self.stream.move_to(STREAM_X, self.y)

    def where(self) -> str:
        """
        Say how far you are from the middle of the field.

        Returns:
            Something like "3 east, 2 south", or "The middle of the field".
        """

        parts = []
        if self.x:
            parts.append(f"{Number(abs(self.x))} {'east' if self.x > 0 else 'west'}")
        if self.y:
            parts.append(f"{Number(abs(self.y))} {'north' if self.y > 0 else 'south'}")
        return ", ".join(parts) or "The middle of the field"

    def step_forward(self) -> None:
        """Move one step the way you face, unless the field ends there."""
        dx, dy = {0: (0, 1), 90: (1, 0), 180: (0, -1), 270: (-1, 0)}[
            round(self.listener.facing) % 360
        ]
        x, y = self.x + dx, self.y + dy
        if abs(x) > FIELD_EDGE or abs(y) > FIELD_EDGE:
            self.steps.stop()
            self.play("ui.edge")
            self.speak("The edge of the field")
            return
        self.x, self.y = x, y
        self.listener.move_to(x, y)
        surface = self.ground()
        if surface != self.steps.surface:
            self.steps.set_surface(surface)


# ---------- the main menu ----------


def start(item: MenuItem) -> None:
    """
    Walk into the field.

    Args:
        item: The Start item.
    """

    app.push(Field())


def quit_demo(item: MenuItem) -> None:
    """
    Quit the demo.

    Args:
        item: The Quit item.
    """

    app.quit()


main = Menu("Walk demo")
main.add_item("Start", start, hint="Walk around a field full of sounds.")
main.add_submenu("Learn game sounds", SoundTutorial())
main.add_item("Quit", quit_demo)


if __name__ == "__main__":
    app.run(main)
