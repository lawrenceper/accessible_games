"""

accessible_object.py

Accessibility object. Menus, dialogs, buttons, etc. are all accessible objects and
inherit from this class.

Objects form a tree. A menu's children are its menu items, and a dialog's
children are its controls. The order children are added in is their focus order,
and an object's place among its parent's children is its position, like "3 of 7".

"""

from .number import Number
from .screens import Screen, joined
from .typed import Typed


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
        name,
        role,
        descriptive_value="",
        hint="",
        hint_wait_time=0.8,
    ):
        self.name = name
        self.role = role
        self.descriptive_value = descriptive_value
        self.hint = hint
        self.hint_wait_time = hint_wait_time
        self.parent = None
        self._children = []

    # ---------- the tree ----------

    @property
    def children(self):
        """The children in focus order. A tuple, so they can only change through
        add_child and remove_child, which keep each child's parent up to date."""
        return tuple(self._children)

    def add_child(self, child):
        """Adds child to the end of this object's children and returns it.

        A child that already has a parent moves here from its old parent.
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

    def remove_child(self, child):
        """Takes child out of this object's children."""
        if child not in self._children:
            raise ValueError(f"{child.name} isn't a child of {self.name}")
        self._children.remove(child)
        child.parent = None

    @property
    def ancestors(self):
        """The parent, then its parent, and so on up to the top of the tree.
        F2, where am I, will use this to say things like "in Settings dialog"."""
        found = []
        parent = self.parent
        while parent is not None:
            found.append(parent)
            parent = parent.parent
        return found

    @property
    def descriptive_position(self):
        """This object's place among its parent's children in words, like
        "three of seven", or an empty string when it has no parent."""
        if self.parent is None:
            return ""
        siblings = self.parent._children
        return f"{Number(siblings.index(self) + 1)} of {Number(len(siblings))}"

    # ---------- speaking ----------

    @property
    def spoken_description(self):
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

    def speak_object(self):
        # Add speaking behavior here
        pass


class MenuItem(AccessibleObject):
    """One choice in a Menu, spoken like "Start game. Menu item. 1 of 3".

    on_activate is a function that takes the item, called when the player
    presses Enter on it. It can be left out while a game is still being built.
    """

    def __init__(self, name, on_activate=None, hint="", **traits):
        super().__init__(name, "menu item", hint=hint, **traits)
        self.on_activate = on_activate


class Submenu(MenuItem):
    """A menu item that opens another Menu, spoken like "Options. Submenu. 2 of
    3" so the player knows it leads somewhere. Enter or Right Arrow opens it.
    """

    def __init__(self, name, menu, hint="", **traits):
        super().__init__(name, hint=hint, **traits)
        self.role = "submenu"
        self.menu = menu


class Menu(Screen, AccessibleObject):
    """A list of menu items that sits on the screen stack.

    Keys:
        Up and Down      move, wrapping from the bottom to the top and back
        Home and End     jump to the first and last items (Command plus Left
                         and Right Arrow on macOS, Control plus them elsewhere)
        A letter or digit  jump to the next item starting with it
        Enter            activate the item, or open its submenu
        Right Arrow      open the item's submenu
        Left Arrow       close this submenu (a main menu ignores it)
        Escape           close this submenu, saying "Menu closed"

    Opening says "{title} menu" and the first item. The item's hint, if it
    has one, comes hint_wait_time seconds after the player lands on it, but
    only if they're still there, so fast arrowing never hears hints.

    Holding Up, Down or a letter repeats it (see keys.KeyRepeat). Each repeat
    plays its move or wrap sound without speaking, and the item the player
    lands on is spoken when they let go, so held arrows never pile up speech.
    Other keys don't repeat in menus, so holding Enter or Escape can't choose
    or close twice.
    """

    def __init__(self, title, hint=""):
        Screen.__init__(self, title)
        AccessibleObject.__init__(self, title, "menu", hint=hint)
        self.index = 0
        self._hint_timer = None
        self._just_opened = False
        self._landed_silently = False

    # ---------- building ----------

    @property
    def items(self):
        """The menu items, in order. Add them with add_item or add_child."""
        return self.children

    def add_item(self, name, on_activate=None, hint="", **traits):
        """Make a MenuItem, add it to the end of the menu, and return it."""
        return self.add_child(MenuItem(name, on_activate, hint, **traits))

    def add_submenu(self, name, menu, hint="", **traits):
        """Make a Submenu item that opens menu, add it to the end, and return it."""
        return self.add_child(Submenu(name, menu, hint, **traits))

    @property
    def focused(self):
        """The item the player is on, or None if the menu is empty."""
        if not self._children:
            return None
        return self._children[self.index]

    # ---------- the screen stack ----------

    def on_pushed(self):
        # Every time a menu opens, it starts at the top, like a real menu.
        self.index = 0
        self._just_opened = True

    def on_popped(self):
        self._cancel_hint()

    def announce(self, prefix=""):
        """Say "{title} menu" when it first opens, then just the item after
        that, like when the player comes back from a submenu or a game."""
        title = f"{self.title} menu" if self._just_opened else ""
        self._just_opened = False
        self._landed_silently = False
        item = self.focused.spoken_description if self.focused else "Empty"
        self.speak(joined(prefix, title, item))
        self._start_hint()

    # ---------- keys ----------

    def handle_key(self, event):
        if event.is_modifier:
            return False
        # Any key means the player has moved on, so a waiting hint is dropped.
        self._cancel_hint()

        if event.key == "escape":
            return self.close(escaped=True)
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
            return self.close(escaped=False)
        elif len(event.key) == 1 and not (event.control or event.command or event.alt):
            self.jump_to_letter(event.key)
        else:
            return False
        return True

    def _handle_repeat(self, event):
        """A held key repeating: only moving keys repeat, and quietly."""
        if event.key == "down":
            self.move_to(self.index + 1, speak=False)
        elif event.key == "up":
            self.move_to(self.index - 1, speak=False)
        elif len(event.key) == 1 and not (event.control or event.command or event.alt):
            self.jump_to_letter(event.key, speak=False)
        else:
            return False
        return True

    def key_released(self, key):
        """Speak the item the player landed on while holding a key."""
        if self._landed_silently:
            self._landed_silently = False
            self.speak(self.focused.spoken_description)
            self._start_hint()

    # ---------- actions ----------

    def move_to(self, index, speak=True):
        """Focus the item at index, wrapping past either end, and speak it
        unless speak is False. Plays ui.menu.wrap when it wraps, and
        ui.menu.move otherwise."""
        wrapped = index % len(self._children)
        sound = "ui.menu.move" if wrapped == index else "ui.menu.wrap"
        self._focus(wrapped, sound, speak)

    def jump_to_letter(self, letter, speak=True):
        """Focus the next item whose name starts with letter, looking past
        the current one and wrapping around, and speak it unless speak is
        False. Plays ui.nothing if no item matches."""
        count = len(self._children)
        for step in range(1, count + 1):
            index = (self.index + step) % count
            if self._children[index].name.lower().startswith(letter.lower()):
                sound = "ui.menu.move" if index > self.index else "ui.menu.wrap"
                self._focus(index, sound, speak)
                return
        self.app.sounds.play("ui.nothing")

    def activate(self):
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

    def close(self, escaped):
        """Go back to the screen underneath, playing ui.menu.back. Leaving
        with Escape says "Menu closed" first. The bottom menu never closes
        this way, so a game can't be quit by accident."""
        if len(self.app.screens) < 2:
            return False
        self.app.sounds.play("ui.menu.back")
        self.app.pop("Menu closed" if escaped else "")
        return True

    # ---------- focus and hints ----------

    def _focus(self, index, sound, speak=True):
        self.index = index
        self.app.sounds.play(sound)
        if speak:
            self._landed_silently = False
            self.speak(self.focused.spoken_description)
            self._start_hint()
        else:
            # Spoken by key_released once the player lets go.
            self._landed_silently = True

    def _start_hint(self):
        self._cancel_hint()
        item = self.focused
        if item is None or not item.hint:
            return

        def speak_hint():
            # Only if the player is still in this menu, on the same item.
            if self.app.top is self and self.focused is item:
                self.speak(item.hint, interrupt=False)

        self._hint_timer = self.app.after(item.hint_wait_time, speak_hint)

    def _cancel_hint(self):
        if self._hint_timer is not None:
            self._hint_timer.cancel()
            self._hint_timer = None


# Example use

if __name__ == "__main__":
    audio = AccessibleObject("Audio", "menu")
    audio.add_child(AccessibleObject("Volume", "menu item"))
    checkbox = audio.add_child(AccessibleObject("Play Music", "checkbox", "checked"))
    print(checkbox.spoken_description)
