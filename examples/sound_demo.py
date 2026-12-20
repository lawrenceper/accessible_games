"""
Sound demo: try the Synth, the Mixer and the sound registry by ear.

Every sound here is a recipe registered with app.sounds and played by
name, and the game never imports pygame.

Keys:
    1 to 4         the running game's menu blips: move, wrap, select, back
    5              a bell
    6              a falling whistle (a pitch sweep)
    7              a knock in a small room (reverb)
    8              a footstep with 8 variants that never repeat
    W              starts or stops a looping wind
    Left, Right    moves the wind across your head
    Up, Down       turns the ambience bus (the wind's bus) up or down
    F1             help
    Escape         quit
    Control        silences speech

Run it:
    uv run python examples/sound_demo.py
"""

import numpy as np

from soundstage_games import (
    App,
    ContentNote,
    Handle,
    KeyEvent,
    License,
    Number,
    Screen,
    SoundRegistry,
    Synth,
)

HELP = (
    "1 to 4 play menu blips. 5 is a bell, 6 a falling whistle, "
    "7 a knock in a small room, 8 a footstep that never repeats. W starts or stops the wind. Left and right "
    "move the wind. Up and down change the ambience volume. Escape quits."
)


def menu_blip(synth: Synth, freq: float, duration: float, decay: float) -> np.ndarray:
    """The running game's menu blip: a sine plus a soft octave, quickly fading."""
    tone = synth.tone(freq, duration, harmonics=[0.3])
    return tone * synth.envelope(duration, decay, attack=0.001)


def two_blips(synth: Synth, first: float, second: float) -> np.ndarray:
    """
    Two blips, the second starting before the first fades.

    Args:
        synth: The Synth.
        first: The first blip's pitch in hertz.
        second: The second blip's pitch in hertz.

    Returns:
        The finished wave.
    """

    total = 0.18
    wave = synth.place(menu_blip(synth, first, 0.08, 30), 0, total)
    wave += synth.place(menu_blip(synth, second, 0.12, 25), 0.06, total)
    return synth.finish(wave, 0.4)


# Each recipe takes the Synth and a seed and returns a finished wave.


def menu_move(synth: Synth, seed: int) -> np.ndarray:
    """One quick high blip."""
    return synth.finish(menu_blip(synth, 800, 0.06, 55), 0.3)


def menu_wrap(synth: Synth, seed: int) -> np.ndarray:
    """Two lower ticks, the second a little quieter."""
    tick = menu_blip(synth, 660, 0.05, 60)
    wrap = synth.place(tick, 0, 0.12) + synth.place(tick, 0.06, 0.12) * 0.8
    return synth.finish(wrap, 0.3)


def menu_select(synth: Synth, seed: int) -> np.ndarray:
    """Two blips going up a fifth, for yes."""
    return two_blips(synth, 660, 990)


def menu_back(synth: Synth, seed: int) -> np.ndarray:
    """Two blips going down a fifth, for back."""
    return two_blips(synth, 990, 660)


def bell(synth: Synth, seed: int) -> np.ndarray:
    """A bell ringing on for a second and a half."""
    return synth.finish(synth.bell(880, 1.5, decay=4), 0.5)


def whistle(synth: Synth, seed: int) -> np.ndarray:
    """A whistle falling from high to low, swelling in and out."""
    wave = synth.sweep(1800, 500, 0.5, curve=1.5) * synth.swell(0.5)
    return synth.finish(wave, 0.4)


def knock(synth: Synth, seed: int) -> np.ndarray:
    """A dull knock of muffled noise, in a small room."""
    wave = synth.lowpass(synth.noise(0.08, seed), 900)
    wave *= synth.envelope(0.08, decay=60)
    return synth.finish(synth.reverb(wave, seed=seed + 1), 0.6)


def footstep(synth: Synth, seed: int) -> np.ndarray:
    """A soft gravel step. Each seed gives different grit, so variants differ."""
    wave = synth.bandpass(synth.noise(0.09, seed), 300, 2500, order=2)
    wave *= synth.envelope(0.09, decay=45, attack=0.004)
    return synth.finish(wave, 0.4)


def wind(synth: Synth, seed: int) -> np.ndarray:
    """Four seconds of wind that loops without a seam."""

    def gust(seconds: float) -> np.ndarray:
        """
        Breathy filtered noise that swells a little.

        Args:
            seconds: How long to make it.

        Returns:
            The wave.
        """

        air = synth.bandpass(synth.noise(seconds, seed), 200, 1200, order=2)
        return air * (0.6 + 0.4 * synth.swell(seconds))

    return synth.finish(synth.loop(gust, 4.0, overlap=0.5), 0.5)


def register_sounds(sounds: SoundRegistry) -> None:
    """
    Register every sound the demo plays.

    Args:
        sounds: The game's sound registry.
    """

    sounds.register("ui.menu.move", menu_move, caption="Menu move", bus="ui")
    sounds.register("ui.menu.wrap", menu_wrap, caption="Menu wraps", bus="ui")
    sounds.register("ui.menu.select", menu_select, caption="Selected", bus="ui")
    sounds.register("ui.menu.back", menu_back, caption="Back", bus="ui")
    sounds.register("demo.bell", bell, caption="Bell")
    sounds.register("demo.whistle", whistle, caption="Falling whistle")
    sounds.register("demo.knock", knock, caption="Knock", seed=11)
    sounds.register("demo.footstep", footstep, caption="Footstep", variants=8)
    sounds.register("demo.wind", wind, caption="Wind", bus="ambience", seed=21)


class SoundScreen(Screen):
    """The demo's only screen: number keys play sounds, W plays wind."""

    def __init__(self) -> None:
        """Start with the wind off and centred."""
        super().__init__("Sound demo. Press F1 for help")
        self.wind: Handle | None = None
        self.wind_pan = 0.0

    def handle_key(self, event: KeyEvent) -> bool:
        """
        Play a sound, move the wind, change the ambience bus, or get
        help. Other keys go to Screen, so Escape quits.

        Args:
            event: The key pressed.

        Returns:
            True if the key was used.
        """

        mixer = self.app.mixer
        plays = {
            "1": "ui.menu.move",
            "2": "ui.menu.wrap",
            "3": "ui.menu.select",
            "4": "ui.menu.back",
            "5": "demo.bell",
            "6": "demo.whistle",
            "7": "demo.knock",
            "8": "demo.footstep",
        }
        if event.key in plays:
            self.app.sounds.play(plays[event.key])
        elif event.key == "w":
            self.toggle_wind()
        elif event.key in ("left", "right") and self.wind is not None:
            step = -0.25 if event.key == "left" else 0.25
            self.wind_pan = max(-1.0, min(1.0, self.wind_pan + step))
            self.wind.pan = self.wind_pan
            self.speak(f"pan {Number(self.wind_pan)}")
        elif event.key in ("up", "down"):
            step = 0.1 if event.key == "up" else -0.1
            volume = round(mixer.bus_volume("ambience") + step, 1)
            mixer.set_bus_volume("ambience", max(0.0, min(1.0, volume)))
            percent = Number(round(mixer.bus_volume("ambience") * 100))
            self.speak(f"ambience {percent} percent")
        elif event.key == "f1":
            self.speak(HELP)
        else:
            return super().handle_key(event)
        return True

    def toggle_wind(self) -> None:
        """Start the looping wind, or fade it out if it's playing."""
        if self.wind is not None and self.wind.is_playing:
            self.wind.stop(fade_out=1.0)
            self.wind = None
            self.speak("wind off")
        else:
            self.wind = self.app.sounds.play(
                "demo.wind", pan=self.wind_pan, loop=True, fade_in=1.0
            )
            self.speak("wind on")


if __name__ == "__main__":
    app = App(
        "Sound Demo",
        artist="Soundstage Games",
        copyright="2026 Soundstage Games contributors",
        license=License.MIT,
        content_notes=ContentNote.NONE,
    )
    register_sounds(app.sounds)
    app.run(SoundScreen())
