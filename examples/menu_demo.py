"""
Menu demo: a playable main menu built on Soundstage Games, with no pygame.

The main menu has Start Game, an Options submenu, About and Quit. Start
Game opens a tiny "game" screen that says so, and Escape comes back.

Keys in any menu:
    Up and Down     move, wrapping from the bottom to the top
    Home and End    first and last items (Command plus Left and Right
                    Arrow on macOS)
    A letter        jump to the next item starting with it
    Enter           choose, or open a submenu
    Right Arrow     open a submenu
    Left Arrow      close a submenu, saying "Menu closed"
    Escape          close a submenu, saying "Menu closed"
    Control         silences speech

Sit on an item for a moment to hear its hint.

Run it:
    uv run python examples/menu_demo.py
"""

from soundstage_games import App, Menu, MenuItem, Screen

app = App(
    "Menu demo",
    artist="Lawrence",
    copyright="2026 Lawrence",
    license="MIT",
)


class GameScreen(Screen):
    """A stand-in for the game itself. Escape goes back to the menu."""

    def __init__(self) -> None:
        """Make the screen, titled with what it stands in for."""
        super().__init__("The game would start here. Escape to go back")


def start_game(item: MenuItem) -> None:
    """
    Open the stand-in game screen.

    Args:
        item: The Start game menu item.
    """

    app.push(GameScreen())


def about(item: MenuItem) -> None:
    """
    Say the game's title, artist and copyright.

    Args:
        item: The About menu item.
    """

    app.speaker.speak(f"{app.title}, by {app.artist}. Copyright {app.copyright}.")


def quit_game(item: MenuItem) -> None:
    """
    Quit the demo.

    Args:
        item: The Quit menu item.
    """

    app.quit()


def toggle_music(item: MenuItem) -> None:
    """
    Switch the Music item between on and off, and say which.

    Args:
        item: The Music menu item, whose value says on or off.
    """

    on = item.descriptive_value == "on"
    item.descriptive_value = "off" if on else "on"
    app.speaker.speak(f"Music {item.descriptive_value}")


options = Menu("Options")
options.add_item(
    "Music", toggle_music, descriptive_value="on", hint="Press Enter to switch"
)
options.add_item("Difficulty", hint="Not built yet")
options.add_item("Controls", hint="Not built yet")

main = Menu("Main")
main.add_item("Start game", start_game, hint="Press Enter to play")
main.add_submenu("Options", options, hint="Press Enter or Right Arrow to open")
main.add_item("About", about)
main.add_item("Quit", quit_game)

if __name__ == "__main__":
    app.run(main)
