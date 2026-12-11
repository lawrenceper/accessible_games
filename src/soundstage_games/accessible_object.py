"""

accessible_object.py

Accessibility object. Menues, dialogs, buttons, etc. are all accessible objects and inherit from this class.

"""

from .typed import Typed


class AccessibleObject:
    """Describes an accessible object."""

    name = Typed(str)
    role = Typed(str)
    descriptive_value = Typed(
        str
    )  # E.G. Unchecked or Checked, or a number for a slider
    descriptive_position = Typed(
        str
    )  # used for menus, ETC that need to anounce their position
    hint = Typed(
        str
    )  # E.G. "Press Enter to activate the menu item", "use the arrow keys to change the value"
    hint_wait_time = Typed(float)  # how long to wait before announcing the hint

    def __init__(
        self,
        name,
        role,
        descriptive_value="",
        descriptive_position="",
        hint="",
        hint_wait_time=0.8,
    ):
        self.name = name
        self.role = role
        self.descriptive_value = descriptive_value
        self.descriptive_position = descriptive_position
        self.hint = hint
        self.hint_wait_time = hint_wait_time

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
    checkbox = AccessibleObject("Play Music", "checkbox", "checked")
    print(checkbox.spoken_description)
