"""
Settings demo: a game with settings of its own, and the settings dialog
every game gets.

The game lists three settings when it makes its App: Difficulty, Enemy
speed and Background music. That's all it does. The framework loads
them, shows them in the settings dialog after Soundstage's own settings,
and saves them when you press OK.

Soft music plays on the main menu, so open Settings and move the Music
volume slider to hear it change right away. Then press Escape to hear
it go back, or OK to keep it. Uncheck Background music to hear the game
stop the music by itself, using the setting's on_change.

The Speech group changes the game's own voice. Move Speech rate or
Speech volume to hear each new value spoken at that rate or volume.
Move through Voice language to hear each language named in one of its
voices, pick a voice in the Voice combo box, and press Test system voice to hear
a sample sentence. Going back to your computer's own language goes back
to System default.

Start game opens a cave. Every so often an enemy chirps, faster or
slower with Enemy speed. Press D to hear your difficulty, and Escape to
pause. Open Settings from the pause menu and move the Effects volume
slider: the game is paused, so a bell rings at the new loudness.

Keys:
    Command plus Comma (Control plus Comma on Windows and Linux)
                    open the settings from anywhere
    Tab and Shift Tab   move through the settings
    Space           check or uncheck
    Up and Down     change a combo box or slider
    Enter           OK, saving the settings
    Escape          Cancel, undoing every change

The settings are saved in the .soundstage folder in your home folder.
Delete .soundstage/games/settings-demo to start this demo's settings
over.

Run it:
    uv run python examples/settings_demo.py
"""

from __future__ import annotations

import random

import numpy as np

from soundstage_games import (
    App,
    BoolSetting,
    ContentNote,
    GameArea,
    Handle,
    KeyEvent,
    License,
    ListSetting,
    MainMenu,
    MenuItem,
    Number,
    Setting,
    SliderSetting,
    Synth,
)

music: Handle | None = None


def music_changed(setting: Setting) -> None:
    """
    Start or stop the music when Background music is checked or
    unchecked, even while the settings dialog is still open.

    Args:
        setting: The Background music setting.
    """

    if setting.value:
        start_music()
    else:
        stop_music()


app = App(
    "Settings demo",
    artist="Soundstage Games",
    copyright="2026 Soundstage Games contributors",
    license=License.MIT,
    content_notes=ContentNote.NONE,
    settings=[
        ListSetting(
            "Difficulty",
            ["easy", "normal", "hard"],
            default="normal",
            labels=["Easy", "Normal", "Hard"],
            hint="How tough the cave is.",
        ),
        SliderSetting(
            "Enemy speed",
            1,
            10,
            1,
            default=5,
            show_value=True,
            hint="How often the enemy chirps.",
        ),
        BoolSetting(
            "Background music",
            default=True,
            hint="Plays music on the main menu.",
            on_change=music_changed,
        ),
    ],
)


# ---------- sounds ----------


def make_music(synth: Synth, seed: int) -> np.ndarray:
    """
    A slow, soft loop of bell notes climbing a chord.

    Args:
        synth: The Synth.
        seed: Not used, since the tune is always the same.

    Returns:
        The wave.
    """

    notes = [220.0, 277.2, 329.6, 440.0, 329.6, 277.2]
    total = 0.5 * len(notes)
    wave = np.zeros(synth.length(total))
    for number, pitch in enumerate(notes):
        note = synth.bell(pitch, 1.2, decay=4)
        wave += synth.place(note, number * 0.5, total)
    return synth.finish(wave, 0.3)


def make_chirp(synth: Synth, seed: int) -> np.ndarray:
    """
    The enemy's quick chirp, rising.

    Args:
        synth: The Synth.
        seed: Not used.

    Returns:
        The wave.
    """

    chirp = synth.sweep(600, 1200, 0.12) * synth.envelope(0.12, 30, 0.005)
    return synth.finish(chirp, 0.5)


app.sounds.register(
    "music",
    make_music,
    caption="Soft bells play",
    description="The main menu music.",
    bus="music",
)
app.sounds.register(
    "chirp",
    make_chirp,
    caption="The enemy chirps",
    description="An enemy somewhere in the cave.",
)


def start_music() -> None:
    """Start the music if it's wanted and not already playing."""
    global music
    if not app.settings["Background music"]:
        return
    if music is None or not music.is_playing:
        music = app.sounds.play("music", loop=True, fade_in=1.0)


def stop_music() -> None:
    """Stop the music if it's playing."""
    global music
    if music is not None:
        music.stop()
        music = None


# ---------- the cave ----------


class Cave(GameArea):
    """A dark cave with an enemy chirping somewhere in it."""

    def __init__(self) -> None:
        """Make the cave."""
        super().__init__("The cave. Press D for your difficulty")

    def on_pushed(self) -> None:
        """Stop the menu music and start the enemy chirping."""
        stop_music()
        self.chirp()

    def chirp(self) -> None:
        """Chirp from a random side, then wait for the next chirp. The
        wait is read from Enemy speed every time, so changes in the
        settings dialog count straight away."""
        self.play("chirp", pan=random.uniform(-0.8, 0.8))
        speed = self.app.settings["Enemy speed"]
        self.after(6 / speed, self.chirp)

    def on_key(self, event: KeyEvent) -> None:
        """
        Say the difficulty on D.

        Args:
            event: The key pressed.
        """

        if event.key == "d":
            label = self.app.settings.get("Difficulty").label
            self.speak(f"Difficulty: {label}")

    def on_popped(self) -> None:
        """Bring the menu music back."""
        super().on_popped()
        start_music()


# ---------- the main menu ----------


class DemoMenu(MainMenu):
    """The main menu, which starts the music."""

    def on_pushed(self) -> None:
        """Start the music, then open as usual."""
        start_music()
        super().on_pushed()


menu = DemoMenu("Settings demo")
menu.add_item(
    "Start game",
    lambda item: app.push(Cave()),
    hint="Press Enter to go into the cave.",
)


def say_settings(item: MenuItem) -> None:
    """
    Say every game setting, the way a game reads them.

    Args:
        item: The menu item.
    """

    settings = app.settings
    app.speaker.speak(
        f"Difficulty {settings.get('Difficulty').label}. "
        f"Enemy speed {Number(settings['Enemy speed'])}. "
        f"Background music {'on' if settings['Background music'] else 'off'}."
    )


menu.add_item("Say my settings", say_settings)

if __name__ == "__main__":
    app.run(menu)
