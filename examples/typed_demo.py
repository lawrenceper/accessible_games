"""
Typed demo: what happens when a game gives an attribute the wrong type.

GameObject's name and role must be strings and its hp must be an int.
The demo makes one good object, then tries two mistakes, catching each
TypeError so it can print the message instead of crashing.

Run it:
    uv run python examples/typed_demo.py
"""

from soundstage_games.typed import Typed


class GameObject:
    """A thing in a game whose attributes only take the right type."""

    name = Typed(str)
    role = Typed(str)
    hp = Typed(int)

    def __init__(self, name: str, role: str, hp: int = 100) -> None:
        """
        Make a game object. Wrong types raise TypeError right here.

        Args:
            name: What it's called.
            role: What kind of thing it is.
            hp: Its hit points.
        """
        self.name = name
        self.role = role
        self.hp = hp


def main() -> None:
    """Make one good object, then show two mistakes being caught."""
    sword = GameObject("iron sword", "weapon")
    print(f"Made {sword.name}, a {sword.role} with {sword.hp} hp.")

    try:
        sword.hp = "lots"
    except TypeError as error:
        print(f"Setting hp to the text lots failed: {error}")

    try:
        GameObject(42, "weapon")
    except TypeError as error:
        print(f"Naming an object 42 failed: {error}")


if __name__ == "__main__":
    main()
