"""
MainMenu: the menu a game starts on, with the framework's own items
built in.

A game adds its own items, like Start game, and the MainMenu keeps its
built-in items after them, always last: Learn game sounds when the game
has sounds of its own, then About, then Settings, then Quit. Help will
join them when the HelpReader is built.

App.run warns when a game starts on anything else, since every player
should find Learn game sounds, Settings and Quit in the same place in
every game.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .accessible_object import AccessibleObject, Menu, MenuItem, Submenu
from .sound_tutorial import SoundTutorial

if TYPE_CHECKING:
    from .app import App


def has_game_sounds(app: App) -> bool:
    """
    Check whether a game registered any sounds of its own, leaving out
    the framework's built-in interface sounds and footsteps.

    Args:
        app: The running App.

    Returns:
        True if there's at least one sound for Learn game sounds to list.
    """

    return any(not entry.builtin for entry in app.sounds.entries())


class MainMenu(Menu):
    """
    The menu a game starts on, spoken like "Main menu. Start game. Menu
    item. One of three".

    The built-in items always stay after the game's own, however many
    are added: Learn game sounds (a SoundTutorial), About (the game's
    title, artist, copyright, license and content notes, from
    App.about_text), Settings (the SettingsDialog) and then Quit. Learn
    game sounds appears when the game registered sounds of its own,
    unless learn_sounds says otherwise. Quit ends the game. Like any
    bottom menu, Escape and Left Arrow do nothing, so a game can't be
    quit by accident.
    """

    def __init__(
        self,
        title: str = "Main",
        hint: str = "",
        learn_sounds: bool | None = None,
    ) -> None:
        """
        Make a main menu holding just its built-in items.

        Args:
            title: The menu's name, spoken as "{title} menu".
            hint: How to use the menu, spoken after a pause.
            learn_sounds: True to always list Learn game sounds, False
                to never list it, or None to list it only when the game
                has sounds of its own.
        """

        super().__init__(title, hint)
        self.learn_sounds = learn_sounds
        self.tutorial = SoundTutorial()
        self.learn_item = Submenu(
            "Learn game sounds",
            self.tutorial,
            hint="Press Enter to hear every sound in the game.",
        )
        self.about_item = MenuItem(
            "About",
            lambda item: self.speak(self.app.about_text()),
            hint="Press Enter to hear who made the game, its license and "
            "its content notes.",
        )
        self.settings_item = MenuItem(
            "Settings",
            lambda item: self.app.open_settings(),
            hint="Press Enter to change the game's settings and Soundstage's.",
        )
        self.quit_item = MenuItem("Quit", self.quit_game)
        # Added the plain way, since this class's add_child keeps them last.
        super().add_child(self.about_item)
        super().add_child(self.settings_item)
        super().add_child(self.quit_item)

    @property
    def built_in_items(self) -> list[AccessibleObject]:
        """The built-in items the menu holds right now, in order."""
        items = (
            self.learn_item,
            self.about_item,
            self.settings_item,
            self.quit_item,
        )
        return [item for item in items if item.parent]

    def add_child(self, child: AccessibleObject) -> AccessibleObject:
        """
        Add an item just before the built-in items and return it.
        add_item and add_submenu both come through here.

        Args:
            child: The item to add.

        Returns:
            The same item.
        """

        built_in = self.built_in_items
        for item in built_in:
            self.remove_child(item)
        super().add_child(child)
        for item in built_in:
            super().add_child(item)
        return child

    def on_pushed(self) -> None:
        """
        Put Learn game sounds in or take it out, now that the game's
        sounds are known, then start at the top.
        """

        wanted = self.learn_sounds
        if wanted is None:
            wanted = has_game_sounds(self.app)
        if wanted and self.learn_item.parent is None:
            rest = (self.about_item, self.settings_item, self.quit_item)
            for item in rest:
                self.remove_child(item)
            for item in (self.learn_item, *rest):
                super().add_child(item)
        elif not wanted and self.learn_item.parent is self:
            self.remove_child(self.learn_item)
        super().on_pushed()

    def quit_game(self, item: MenuItem) -> None:
        """
        End the game.

        Args:
            item: The Quit menu item.
        """

        self.app.quit()
