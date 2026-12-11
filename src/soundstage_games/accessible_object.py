"""

accessible_object.py

Accessibility object. Menus, dialogs, buttons, etc. are all accessible objects and
inherit from this class.

Objects form a tree. A menu's children are its menu items, and a dialog's
children are its controls. The order children are added in is their focus order,
and an object's place among its parent's children is its position, like "3 of 7".

"""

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
        """This object's place among its parent's children, like "3 of 7", or an
        empty string when it has no parent."""
        if self.parent is None:
            return ""
        siblings = self.parent._children
        return f"{siblings.index(self) + 1} of {len(siblings)}"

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


# Example use

if __name__ == "__main__":
    audio = AccessibleObject("Audio", "menu")
    audio.add_child(AccessibleObject("Volume", "menu item"))
    checkbox = audio.add_child(AccessibleObject("Play Music", "checkbox", "checked"))
    print(checkbox.spoken_description)
