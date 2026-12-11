import json
from abc import ABC, abstractmethod
from pathlib import Path


class Setting(ABC):
    """Describes a setting. Doesn't know how the value changes."""

    def __init__(self, name, default):
        self.name = name
        self.default = default
        self._value = default

    @property
    def value(self):
        return self._value

    @abstractmethod
    def is_valid(self, value):
        """Each subclass decides what counts as a legal value."""

    def set_value(self, value):
        """Used when loading from JSON. Falls back to default if invalid."""
        self._value = value if self.is_valid(value) else self.default

    def reset(self):
        self._value = self.default


class ListSetting(Setting):
    def __init__(self, name, options, default=None):
        if not options:
            raise ValueError(f"{name} needs at least one option")
        self.options = list(options)
        super().__init__(name, default if default is not None else self.options[0])

    def is_valid(self, value):
        return value in self.options

    def increase(self):
        i = self.options.index(self._value)
        if i < len(self.options) - 1:
            self._value = self.options[i + 1]

    def decrease(self):
        i = self.options.index(self._value)
        if i > 0:
            self._value = self.options[i - 1]


class SliderSetting(Setting):
    type_name = "slider"

    def __init__(self, name, minimum, maximum, step, default=None, scale=1):
        if not all(isinstance(n, int) for n in (minimum, maximum, step)):
            raise TypeError(f"{name}: slider bounds and step must be ints")
        if minimum >= maximum or step <= 0:
            raise ValueError(f"{name}: bad range or step")
        self.minimum = minimum
        self.maximum = maximum
        self.step = step
        self.scale = scale
        super().__init__(name, default if default is not None else minimum)

    @property
    def scaled(self):
        """The value in the units your engine wants, e.g. 70 -> 0.7."""
        return self._value / self.scale

    def _snap(self, value):
        value = max(self.minimum, min(self.maximum, value))
        steps = round((value - self.minimum) / self.step)
        return min(self.minimum + steps * self.step, self.maximum)

    def is_valid(self, value):
        return (
            isinstance(value, int)
            and not isinstance(value, bool)
            and self.minimum <= value <= self.maximum
        )

    def set_value(self, value):
        super().set_value(value)
        self._value = self._snap(self._value)

    def increase(self):
        self._value = self._snap(self._value + self.step)

    def decrease(self):
        self._value = self._snap(self._value - self.step)


class BoolSetting(Setting):
    def __init__(self, name, default=False):
        super().__init__(name, default)

    def is_valid(self, value):
        return isinstance(value, bool)

    def toggle(self):
        self._value = not self._value


class Settings:
    """Holds settings and a cursor. That's it."""

    def __init__(self, settings):
        self.settings = list(settings)
        self.cursor = 0

    @property
    def current(self):
        return self.settings[self.cursor]

    def increase(self):
        self.cursor = (self.cursor + 1) % len(self.settings)

    def decrease(self):
        self.cursor = (self.cursor - 1) % len(self.settings)

    def to_dict(self):
        return {s.name: s.value for s in self.settings}

    def save(self, path):
        Path(path).write_text(json.dumps(self.to_dict(), indent=4))

    def load(self, path):
        path = Path(path)
        if not path.exists():
            return
        try:
            data = json.loads(path.read_text())
        except json.JSONDecodeError:
            return
        for s in self.settings:
            if s.name in data:
                s.set_value(data[s.name])
