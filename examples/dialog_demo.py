"""
Dialog demo: every phase five control in one settings dialog.

The main menu has Game options, Show settings and the built-in Quit.
Game options opens a dialog with three groups. Player has a name box
and a secret code box (a password field). Sound has a checkbox, a
volume slider and a Test button. Gameplay has a combo box and two more
sliders. Then come the OK and Cancel buttons every dialog has. OK keeps
the changes, Cancel or Escape throws them away, and Test plays a sound
at the effects volume without closing.

Keys in the dialog:
    Tab and Shift Tab   next and previous control, wrapping around,
                        saying a group's name when you move into it
    Typing              type into a text box, which says each character
                        (the secret code box only taps)
    Backspace           delete the character before the cursor
    Left and Right      move a text box's cursor, or a slider
    Up and Down         read a whole text box
    Command A, C, X, V  select all, copy, cut and paste in a text box
                        (Control elsewhere)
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
    ContentNote,
    Dialog,
    Group,
    License,
    MainMenu,
    MenuItem,
    Number,
    Slider,
    TextBox,
)

app = App(
    "Dialog demo",
    artist="Soundstage Games",
    copyright="2026 Soundstage Games contributors",
    license=License.MIT,
    content_notes=ContentNote.NONE,
)

# The settings the dialog changes, kept between visits.
settings: dict[str, Any] = {
    "Player name": "",
    "Secret code": "",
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
    player = dialog.add(Group("Player"))
    player.add(TextBox("Player name", text=settings["Player name"], echo_words=True))
    player.add(
        TextBox(
            "Secret code", text=settings["Secret code"], password=True, max_length=8
        )
    )

    sound = dialog.add(Group("Sound"))
    sound.add(Checkbox("Music", checked=settings["Music"]))
    sound.add(Slider("Effects volume", 0, 100, 10, value=settings["Effects volume"]))
    sound.add(Button("Test", test_sound, closes=False))

    gameplay = dialog.add(Group("Gameplay"))
    levels = ["Easy", "Normal", "Hard", "Nightmare"]
    gameplay.add(
        ComboBox("Difficulty", levels, selected=levels.index(settings["Difficulty"]))
    )
    gameplay.add(
        Slider(
            "Game speed", 0.5, 2.0, 0.1, value=settings["Game speed"], show_value=True
        )
    )
    gameplay.add(Slider("Odd steps", 0, 100, 30, value=settings["Odd steps"]))
    app.push(dialog)


def show_settings(item: MenuItem) -> None:
    """
    Say every setting.

    Args:
        item: The Show settings menu item.
    """

    name = settings["Player name"] or "blank"
    code = len(settings["Secret code"])
    music = "on" if settings["Music"] else "off"
    app.speaker.speak(
        f"Player name {name}. Secret code, {Number(code)} characters. "
        f"Music {music}. Difficulty {settings['Difficulty']}. "
        f"Effects volume {Number(settings['Effects volume'])}. "
        f"Game speed {Number(settings['Game speed'])}. "
        f"Odd steps {Number(settings['Odd steps'])}."
    )


main = MainMenu()
main.add_item("Game options", open_options, hint="Press Enter to open the dialog")
main.add_item("Show settings", show_settings)

if __name__ == "__main__":
    app.run(main)
