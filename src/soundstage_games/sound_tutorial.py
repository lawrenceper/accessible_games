"""
The sound tutorial: a "Learn game sounds" menu every game gets for free.

Since every registered sound has a caption and a description, the
framework can list them all in a menu. Each item is named by its
caption, like "Walking on grass", Enter plays the sound exactly as it
sounds in the game, and the description comes as the item's hint after
a pause. A game puts it wherever it likes, usually on the main menu:

    main.add_submenu("Learn game sounds", SoundTutorial())

By default it lists the game's own sounds and the built-in footsteps it
uses, but not the interface sounds (the ones named ui. something),
since every menu already teaches those. include_interface=True adds
them, and names= picks exactly which sounds to list, in that order.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .accessible_object import Menu, MenuItem
from .soundstage_settings import MONO_ASSIST

if TYPE_CHECKING:
    from .mixer import Handle
    from .sounds import SoundEntry


class SoundItem(MenuItem):
    """One sound in the tutorial: named by its caption, hinted by its description."""

    def __init__(self, entry: SoundEntry) -> None:
        """
        Make the item for one sound.

        Args:
            entry: The sound's SoundEntry.
        """

        super().__init__(entry.caption or entry.name, hint=entry.description)
        self.sound_name = entry.name


class SoundTutorial(Menu):
    """A menu of the game's sounds. Enter plays one. See the top of this file."""

    def __init__(
        self,
        title: str = "Learn game sounds",
        include_interface: bool = False,
        names: list[str] | None = None,
    ) -> None:
        """
        Make the tutorial. Its items are filled in each time it opens,
        so sounds registered later still show up.

        Args:
            title: The menu's name.
            include_interface: Whether to list the ui sounds too.
            names: Exactly which sounds to list, in order, or None for
                every sound the game uses.
        """

        super().__init__(title)
        self.include_interface = include_interface
        self.names = names
        self._playing: Handle | None = None

    def chosen_entries(self) -> list[SoundEntry]:
        """
        The sounds this tutorial lists.

        Returns:
            Their SoundEntry records, in menu order.
        """

        sounds = self.app.sounds
        if self.names is not None:
            return [sounds.entry(name) for name in self.names]
        chosen = [
            entry
            for entry in sounds.entries()
            if (self.include_interface or not entry.name.startswith("ui."))
            and not entry.name.startswith("mono.")
            and ".footstep." not in entry.name
        ]
        # Mono assist's sonar and chimes come last, and only while the
        # player has mono assist on.
        if self.app.soundstage_settings[MONO_ASSIST] != "off":
            chosen += [e for e in sounds.entries() if e.name.startswith("mono.")]
        return chosen

    def on_pushed(self) -> None:
        """Fill in one item for each sound, then start at the top."""
        for item in self.items:
            self.remove_child(item)
        for entry in self.chosen_entries():
            self.add_child(SoundItem(entry))
        super().on_pushed()

    def activate(self) -> None:
        """Play the focused sound, stopping the one before it."""
        item = self.focused
        if item is None:
            return
        self.stop_playing()
        self._playing = self.app.sounds.play(item.sound_name)

    def stop_playing(self) -> None:
        """Stop the sound the tutorial last played, if it's still going."""
        if self._playing is not None:
            self._playing.stop()
            self._playing = None

    def on_popped(self) -> None:
        """Stop any playing sound as the tutorial closes."""
        self.stop_playing()
        super().on_popped()
