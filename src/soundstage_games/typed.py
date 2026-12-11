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


class Typed:
    def __init__(self, expected_type):
        self.expected_type = expected_type

    def __set_name__(self, owner, name):
        self.name = name
        self.storage_name = "_" + name

    def __get__(self, obj, objtype=None):
        if obj is None:
            return self
        return getattr(obj, self.storage_name)

    def __set__(self, obj, value):
        if not isinstance(value, self.expected_type):
            raise TypeError(
                f"{self.name} must be {self.expected_type.__name__}, "
                f"not {type(value).__name__}"
            )
        setattr(obj, self.storage_name, value)
