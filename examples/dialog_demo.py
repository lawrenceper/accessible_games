"""
Dialog demo: every phase five control in one settings dialog.

The main menu has Game options, Show settings and Quit. Game options
opens a dialog with a checkbox, a combo box, three sliders, a Test
button and the OK and Cancel buttons every dialog has. OK keeps the
changes, Cancel or Escape throws them away, and Test plays a sound at
the effects volume without closing.

Keys in the dialog:
    Tab and Shift Tab   next and previous control, wrapping around
    Space               check or uncheck a checkbox, or press a button
    Enter               press a button, or OK from any other control
    Escape              cancel, saying "Dialog closed"
    Up and Down         change a combo box's choice
    A letter            jump to a combo box choice starting with it
    Arrows              move a slider one step
    Page Up and Down    move a slider five steps (Command plus Up and
                        Down Arrow on macOS)
    Home and End        a slider's minimum and maximum (Command plus
                        Left and Right Arrow on macOS)
    Control             silences speech

Hold an arrow to hear the slider's ticks rise or fall in pitch, and its
value is spoken when you let go. The Odd steps slider goes up in steps
of 30 but still reaches 100.

Run it:
    uv run python examples/dialog_demo.py
"""

from typing import Any

from soundstage_games import (
    App,
    Button,
    Checkbox,
    ComboBox,
    Dialog,
    Menu,
    MenuItem,
    Number,
    Slider,
)

app = App(
    "Dialog demo",
    artist="Soundstage Games",
    copyright="2026 Soundstage Games contributors",
    license="MIT",
)

# The settings the dialog changes, kept between visits.
settings: dict[str, Any] = {
    "Music": True,
    "Difficulty": "Normal",
    "Effects volume": 80,
    "Game speed": 1.0,
    "Odd steps": 90,
}


def test_sound(values: dict[str, Any]) -> None:
    """
    Play the ready chime at the effects volume the slider shows now.

    Args:
        values: Every value in the dialog, by name.
    """

    app.sounds.play("ui.app.ready", volume=values["Effects volume"] / 100)


def keep(values: dict[str, Any]) -> str:
    """
    Keep the dialog's values.

    Args:
        values: Every value in the dialog, by name.

    Returns:
        What to say before the main menu is announced again.
    """

    settings.update(values)
    return "Settings saved"


def discard(values: dict[str, Any]) -> str:
    """
    Throw the dialog's values away.

    Args:
        values: Every value in the dialog, by name.

    Returns:
        What to say before the main menu is announced again.
    """

    return "Nothing changed"


def open_options(item: MenuItem) -> None:
    """
    Open the options dialog, filled in with the current settings.

    Args:
        item: The Game options menu item.
    """

    # Every Dialog comes with OK and Cancel at the end; these are their
    # functions.
    dialog = Dialog(
        "Game options",
        message="Tab moves between controls.",
        on_ok=keep,
        on_cancel=discard,
    )
    dialog.add(Checkbox("Music", checked=settings["Music"]))
    levels = ["Easy", "Normal", "Hard", "Nightmare"]
    dialog.add(
        ComboBox("Difficulty", levels, selected=levels.index(settings["Difficulty"]))
    )
    dialog.add(Slider("Effects volume", 0, 100, 10, value=settings["Effects volume"]))
    dialog.add(
        Slider(
            "Game speed", 0.5, 2.0, 0.1, value=settings["Game speed"], show_value=True
        )
    )
    dialog.add(Slider("Odd steps", 0, 100, 30, value=settings["Odd steps"]))
    dialog.add(Button("Test", test_sound, closes=False))
    app.push(dialog)


def show_settings(item: MenuItem) -> None:
    """
    Say every setting.

    Args:
        item: The Show settings menu item.
    """

    music = "on" if settings["Music"] else "off"
    app.speaker.speak(
        f"Music {music}. Difficulty {settings['Difficulty']}. "
        f"Effects volume {Number(settings['Effects volume'])}. "
        f"Game speed {Number(settings['Game speed'])}. "
        f"Odd steps {Number(settings['Odd steps'])}."
    )


def quit_game(item: MenuItem) -> None:
    """
    Quit the demo.

    Args:
        item: The Quit menu item.
    """

    app.quit()


main = Menu("Main")
main.add_item("Game options", open_options, hint="Press Enter to open the dialog")
main.add_item("Show settings", show_settings)
main.add_item("Quit", quit_game)

if __name__ == "__main__":
    app.run(main)
