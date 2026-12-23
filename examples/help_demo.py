"""
Help reader demo: read a short help document by ear.

Choose "How to play" from the main menu to open the help window.

Keys in the help window:
    Up and Down                  move one sentence
    Command (macOS) or Control,
    plus Up and Down             move one paragraph and read all of it
    H and Shift plus H           next and previous heading
    1 to 6, Shift for previous   next heading at that level
    Home and End, or Command
    plus Left and Right (macOS)  go to the start and end
    Space                        read everything from here; Space again stops
    F2                           where am I
    Escape                       close the help window
    Control                      silences speech

The help text comes from help_demo.md, a Markdown file next to this
one, so you can edit it and hear the changes.

Run it:
    uv run python examples/help_demo.py
"""

from pathlib import Path

from soundstage_games import App, ContentNote, HelpReader, License, MainMenu, MenuItem

# The help text lives in a Markdown file next to this one.
HELP_FILE = Path(__file__).with_name("help_demo.md")

app = App(
    "Help demo",
    artist="Soundstage Games",
    copyright="2026 Soundstage Games contributors",
    license=License.MIT,
    content_notes=ContentNote.NONE,
)


def open_help(item: MenuItem) -> None:
    """
    Open the help window.

    Args:
        item: The How to play menu item.
    """

    app.push(HelpReader.from_file("How to play", HELP_FILE))


main = MainMenu()
main.add_item("How to play", open_help, hint="Press Enter to read the help")

if __name__ == "__main__":
    app.run(main)
