"""

accessible_object.py

Accessibility object. Menus, dialogs, buttons, etc. are all accessible objects and
inherit from this class.

Objects form a tree. A menu's children are its menu items, and a dialog's
children are its controls. The order children are added in is their focus order,
and an object's place among its parent's children is its position, like "3 of 7".

"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from .number import Number
from .screens import Screen, joined
from .typed import Typed

if TYPE_CHECKING:
    from .app import App, Timer
    from .keys import KeyEvent


class AccessibleObject:
    """Describes an accessible object."""

    name = Typed(str)
    role = Typed(str)
    # E.G. Unchecked or Checked, or a number for a slider
    descriptive_value = Typed(str)
    # E.G. "Press Enter to activate the menu item", "use the arrow keys to change the value"
    hint = Typed(str)
    # how long to wait before announcing the hint
    hint_wait_time = Typed(float)

    def __init__(
        self,
        name: str,
        role: str,
        descriptive_value: str = "",
        hint: str = "",
        hint_wait_time: float = 0.8,
    ) -> None:
        """
        Make an accessible object with no parent and no children.

        Args:
            name: What the object is called, like "Play Music".
            role: What kind of thing it is, like "checkbox".
            descriptive_value: Its value in words, like "checked".
            hint: How to use it, spoken after a pause.
            hint_wait_time: Seconds to wait before speaking the hint.
        """

        self.name = name
        self.role = role
        # Controls like Checkbox and Slider work their value out from
        # what they hold, as a property, so there's nothing to set.
        if not isinstance(type(self).descriptive_value, property):
            self.descriptive_value = descriptive_value
        self.hint = hint
        self.hint_wait_time = hint_wait_time
        self.parent: AccessibleObject | None = None
        self._children: list[AccessibleObject] = []

    # ---------- the tree ----------

    @property
    def children(self) -> tuple[AccessibleObject, ...]:
        """The children in focus order. A tuple, so they can only change through
        add_child and remove_child, which keep each child's parent up to date."""
        return tuple(self._children)

    def add_child(self, child: AccessibleObject) -> AccessibleObject:
        """Adds child to the end of this object's children and returns it.

        A child that already has a parent moves here from its old parent.

        Args:
            child: The object to add.

        Returns:
            The same child, so it can be made and added in one line.

        Raises:
            TypeError: If child isn't an AccessibleObject.
            ValueError: If child is this object or one of its ancestors.
        """
        if not isinstance(child, AccessibleObject):
            raise TypeError(
                f"child must be an AccessibleObject, not {type(child).__name__}"
            )
        if child is self or child in self.ancestors:
            raise ValueError(f"{child.name} can't be inside itself")
        if child.parent is not None:
            child.parent.remove_child(child)
        child.parent = self
        self._children.append(child)
        return child

    def remove_child(self, child: AccessibleObject) -> None:
        """
        Takes child out of this object's children.

        Args:
            child: The child to remove.

        Raises:
            ValueError: If child isn't one of this object's children.
        """

        if child not in self._children:
            raise ValueError(f"{child.name} isn't a child of {self.name}")
        self._children.remove(child)
        child.parent = None

    @property
    def ancestors(self) -> list[AccessibleObject]:
        """The parent, then its parent, and so on up to the top of the tree.
        F2, where am I, will use this to say things like "in Settings dialog"."""
        found = []
        parent = self.parent
        while parent is not None:
            found.append(parent)
            parent = parent.parent
        return found

    @property
    def descriptive_position(self) -> str:
        """This object's place among its parent's children in words, like
        "three of seven", or an empty string when it has no parent."""
        if self.parent is None:
            return ""
        siblings = self.parent._children
        return f"{Number(siblings.index(self) + 1)} of {Number(len(siblings))}"

    # ---------- speaking ----------

    @property
    def spoken_description(self) -> str:
        """
        Everything a screen reader would say about this object, like
        "Play Music. Checkbox. Checked. Two of three".
        """

        # Each part starts with a capital letter so screen readers pause between
        # them. Only the first letter changes, so "Play Music" and "OK" stay as is.
        return ". ".join(
            [
                i[0].upper() + i[1:]
                for i in (
                    self.name,
                    self.role,
                    self.descriptive_value,
                    self.descriptive_position,
                )
                if i != ""
            ]
        )

    def speak_object(self) -> None:
        """Not built yet. Will speak this object."""
        # Add speaking behavior here


class MenuItem(AccessibleObject):
    """One choice in a Menu, spoken like "Start game. Menu item. 1 of 3".

    on_activate is a function that takes the item, called when the player
    presses Enter on it. It can be left out while a game is still being built.
    """

    def __init__(
        self,
        name: str,
        on_activate: Callable[[MenuItem], None] | None = None,
        hint: str = "",
        **traits: Any,
    ) -> None:
        """
        Make a menu item.

        Args:
            name: What the item says, like "Start game".
            on_activate: Called with the item when the player presses
                Enter on it, or None to do nothing.
            hint: How to use it, spoken after a pause.
            **traits: Any other AccessibleObject setting, like
                hint_wait_time.
        """

        super().__init__(name, "menu item", hint=hint, **traits)
        self.on_activate = on_activate


class Submenu(MenuItem):
    """A menu item that opens another Menu, spoken like "Options. Submenu. 2 of
    3" so the player knows it leads somewhere. Enter or Right Arrow opens it.
    """

    def __init__(self, name: str, menu: Menu, hint: str = "", **traits: Any) -> None:
        """
        Make a submenu item.

        Args:
            name: What the item says, like "Options".
            menu: The Menu it opens.
            hint: How to use it, spoken after a pause.
            **traits: Any other AccessibleObject setting, like
                hint_wait_time.
        """

        super().__init__(name, hint=hint, **traits)
        self.role = "submenu"
        self.menu = menu


class FocusHints:
    """
    Speaks the focused object's hint after a pause, for screens that
    move focus, like Menu and Dialog.

    The countdown starts once the object has finished being read, and
    the hint is only spoken if the screen is still on top with the same
    object focused, so fast arrowing or tabbing never hears hints. A
    screen using this needs app, focused and a _hint_timer that starts
    as None.
    """

    _hint_timer: Timer | None
    app: App

    def _start_hint(self) -> None:
        """Start the timer for the focused item's hint, if it has one. The
        countdown starts once the item has finished being read."""
        self._cancel_hint()
        item = self.focused
        if item is None or not item.hint:
            return

        def speak_hint() -> None:
            """Speak the hint, queued after whatever is speaking."""
            # Only if the player is still in this menu, on the same item.
            if self.app.top is self and self.focused is item:
                self.speak(item.hint, interrupt=False)

        self._hint_timer = self.app.after(
            item.hint_wait_time, speak_hint, after_speech=True
        )

    def _cancel_hint(self) -> None:
        """Stop the waiting hint timer, if there is one."""
        if self._hint_timer is not None:
            self._hint_timer.cancel()
            self._hint_timer = None


class Menu(FocusHints, Screen, AccessibleObject):
    """A list of menu items that sits on the screen stack.

    Keys:
        Up and Down      move, wrapping from the bottom to the top and back
        Home and End     jump to the first and last items (Command plus Left
                         and Right Arrow on macOS, Control plus them elsewhere)
        A letter or digit  jump to the next item starting with it
        Enter            activate the item, or open its submenu
        Right Arrow      open the item's submenu
        Left Arrow       close this submenu, saying "Menu closed"
        Escape           the same (a main menu ignores both)

    Opening says "{title} menu" and the first item. The item's hint, if it
    has one, comes hint_wait_time seconds after the item has finished being
    read, but only if the player is still there, so fast arrowing never
    hears hints.

    Holding Up, Down or a letter repeats it (see keys.KeyRepeat). Each repeat
    plays its move or wrap sound without speaking, and the item the player
    lands on is spoken when they let go, so held arrows never pile up speech.
    Other keys don't repeat in menus, so holding Enter or Escape can't choose
    or close twice.
    """

    def __init__(self, title: str, hint: str = "") -> None:
        """
        Make an empty menu.

        Args:
            title: The menu's name, spoken as "{title} menu" when it opens.
            hint: How to use the menu, spoken after a pause.
        """

        Screen.__init__(self, title)
        AccessibleObject.__init__(self, title, "menu", hint=hint)
        self.index = 0
        self._hint_timer: Timer | None = None
        self._just_opened = False
        self._landed_silently = False

    # ---------- building ----------

    @property
    def items(self) -> tuple[AccessibleObject, ...]:
        """The menu items, in order. Add them with add_item or add_child."""
        return self.children

    def add_item(
        self,
        name: str,
        on_activate: Callable[[MenuItem], None] | None = None,
        hint: str = "",
        **traits: Any,
    ) -> MenuItem:
        """
        Make a MenuItem, add it to the end of the menu, and return it.

        Args:
            name: What the item says.
            on_activate: Called with the item when the player presses
                Enter on it.
            hint: How to use it, spoken after a pause.
            **traits: Any other AccessibleObject setting.

        Returns:
            The new MenuItem.
        """

        return self.add_child(MenuItem(name, on_activate, hint, **traits))

    def add_submenu(
        self, name: str, menu: Menu, hint: str = "", **traits: Any
    ) -> Submenu:
        """
        Make a Submenu item that opens menu, add it to the end, and return it.

        Args:
            name: What the item says.
            menu: The Menu it opens.
            hint: How to use it, spoken after a pause.
            **traits: Any other AccessibleObject setting.

        Returns:
            The new Submenu.
        """

        return self.add_child(Submenu(name, menu, hint, **traits))

    @property
    def focused(self) -> AccessibleObject | None:
        """The item the player is on, or None if the menu is empty."""
        if not self._children:
            return None
        return self._children[self.index]

    @property
    def focus_name(self) -> str:
        """The focused item's name, for the caption view's header."""
        item = self.focused
        return item.name if item is not None else ""

    # ---------- the screen stack ----------

    def on_pushed(self) -> None:
        """Start at the top, since the menu just opened."""
        # Every time a menu opens, it starts at the top, like a real menu.
        self.index = 0
        self._just_opened = True

    def on_popped(self) -> None:
        """Drop any waiting hint, since the menu closed."""
        self._cancel_hint()

    def announce(self, prefix: str = "") -> None:
        """Say "{title} menu" when it first opens, then just the item after
        that, like when the player comes back from a submenu or a game."""
        title = f"{self.title} menu" if self._just_opened else ""
        self._just_opened = False
        self._landed_silently = False
        item = self.focused.spoken_description if self.focused else "Empty"
        self.speak(joined(prefix, title, item))
        self._start_hint()

    # ---------- keys ----------

    def handle_key(self, event: KeyEvent) -> bool:
        """
        Move, jump, activate or close, as the class docstring lists.

        Args:
            event: The key pressed.

        Returns:
            True if the menu used the key.
        """

        if event.is_modifier:
            return False
        # Any key means the player has moved on, so a waiting hint is dropped.
        self._cancel_hint()

        if event.key == "escape":
            return self.close()
        if not self._children:
            return False
        if event.repeat:
            return self._handle_repeat(event)

        jump = event.key in ("left", "right") and event.primary
        if event.key == "home" or (jump and event.key == "left"):
            self.move_to(0)
        elif event.key == "end" or (jump and event.key == "right"):
            self.move_to(len(self._children) - 1)
        elif event.key == "down":
            self.move_to(self.index + 1)
        elif event.key == "up":
            self.move_to(self.index - 1)
        elif event.key == "enter" or (
            event.key == "right" and isinstance(self.focused, Submenu)
        ):
            self.activate()
        elif event.key == "left":
            return self.close()
        elif len(event.key) == 1 and not (event.control or event.command or event.alt):
            self.jump_to_letter(event.key)
        else:
            return False
        return True

    def _handle_repeat(self, event: KeyEvent) -> bool:
        """
        A held key repeating: only moving keys repeat, and quietly.

        Args:
            event: The repeat press.

        Returns:
            True if the menu used it.
        """

        if event.key == "down":
            self.move_to(self.index + 1, speak=False)
        elif event.key == "up":
            self.move_to(self.index - 1, speak=False)
        elif len(event.key) == 1 and not (event.control or event.command or event.alt):
            self.jump_to_letter(event.key, speak=False)
        else:
            return False
        return True

    def key_released(self, key: str) -> None:
        """
        Speak the item the player landed on while holding a key.

        Args:
            key: The name of the key that came up.
        """

        if self._landed_silently:
            self._landed_silently = False
            self.speak(self.focused.spoken_description)
            self._start_hint()

    # ---------- actions ----------

    def move_to(self, index: int, speak: bool = True) -> None:
        """Focus the item at index, wrapping past either end, and speak it
        unless speak is False. Plays ui.menu.wrap when it wraps, and
        ui.menu.move otherwise.

        Args:
            index: The item to focus, counting from 0. Past either end
                wraps around.
            speak: Whether to speak the item now.
        """
        wrapped = index % len(self._children)
        sound = "ui.menu.move" if wrapped == index else "ui.menu.wrap"
        self._focus(wrapped, sound, speak)

    def jump_to_letter(self, letter: str, speak: bool = True) -> None:
        """Focus the next item whose name starts with letter, looking past
        the current one and wrapping around, and speak it unless speak is
        False. Plays ui.nothing if no item matches.

        Args:
            letter: The letter or digit pressed.
            speak: Whether to speak the item now.
        """
        count = len(self._children)
        for step in range(1, count + 1):
            index = (self.index + step) % count
            if self._children[index].name.lower().startswith(letter.lower()):
                sound = "ui.menu.move" if index > self.index else "ui.menu.wrap"
                self._focus(index, sound, speak)
                return
        self.app.sounds.play("ui.nothing")

    def activate(self) -> None:
        """Open the focused item's submenu, or call its on_activate function.
        Nothing extra is spoken, so whatever happens next speaks first."""
        item = self.focused
        if isinstance(item, Submenu):
            self.app.sounds.play("ui.menu.open")
            self.app.push(item.menu)
        else:
            self.app.sounds.play("ui.menu.select")
            if item.on_activate is not None:
                item.on_activate(item)

    def close(self) -> bool:
        """Go back to the screen underneath, playing ui.menu.back and
        saying "Menu closed" first. Escape and Left Arrow both do this.
        The bottom menu never closes this way, so a game can't be quit by
        accident.

        Returns:
            True if the menu closed, False for the bottom menu.
        """
        if len(self.app.screens) < 2:
            return False
        self.app.sounds.play("ui.menu.back")
        self.app.pop("Menu closed")
        return True

    # ---------- focus ----------

    def _focus(self, index: int, sound: str, speak: bool = True) -> None:
        """
        Focus an item, play a sound, and speak it or save it for later.

        Args:
            index: The item to focus, already wrapped.
            sound: The registered sound to play, like "ui.menu.move".
            speak: Whether to speak now, or when the held key comes up.
        """

        self.index = index
        self.app.sounds.play(sound)
        if speak:
            self._landed_silently = False
            self.speak(self.focused.spoken_description)
            self._start_hint()
        else:
            # Spoken by key_released once the player lets go.
            self._landed_silently = True


# Example use

if __name__ == "__main__":
    audio = AccessibleObject("Audio", "menu")
    audio.add_child(AccessibleObject("Volume", "menu item"))
    checkbox = audio.add_child(AccessibleObject("Play Music", "checkbox", "checked"))
    print(checkbox.spoken_description)
