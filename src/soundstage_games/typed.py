"""
Typed, a descriptor that makes an attribute only accept one type.

Phase three's AccessibleObject will use it so a game's names and
descriptions are always strings. Giving one the wrong type raises a
TypeError right away, with a message saying which attribute and what
type it got, instead of failing later in some confusing place.

    class Door:
        name = Typed(str)

    door = Door()
    door.name = "front door"   # fine
    door.name = 42             # TypeError: name must be str, not int

examples/typed_demo.py shows it working.
"""

from typing import Any


class Typed:
    """
    An attribute that only accepts values of one type.

    Put it in a class body, like name = Typed(str). The real value is
    stored on each object under the same name with an underscore in
    front, so name lives in _name.
    """

    def __init__(self, expected_type: type) -> None:
        """
        Make an attribute that only accepts one type.

        Args:
            expected_type: The type every value must be, like str.
        """

        self.expected_type = expected_type

    def __set_name__(self, owner: type, name: str) -> None:
        """
        Remember the attribute's name. Python calls this by itself when
        the class is made.

        Args:
            owner: The class the attribute was put in.
            name: The attribute's name, like "name".
        """

        self.name = name
        self.storage_name = "_" + name

    def __get__(self, obj: object | None, objtype: type | None = None) -> Any:
        """
        Read the attribute.

        Args:
            obj: The object it's read from, or None when it's read from
                the class itself.
            objtype: The class it's read through.

        Returns:
            The stored value, or this Typed itself when read from the
            class.
        """

        if obj is None:
            return self
        return getattr(obj, self.storage_name)

    def __set__(self, obj: object, value: Any) -> None:
        """
        Set the attribute, after checking the value's type.

        Args:
            obj: The object it's set on.
            value: The new value.

        Raises:
            TypeError: If value isn't the expected type.
        """

        if not isinstance(value, self.expected_type):
            raise TypeError(
                f"{self.name} must be {self.expected_type.__name__}, "
                f"not {type(value).__name__}"
            )
        setattr(obj, self.storage_name, value)
