"""
Settings: list, slider and true or false settings, and a holder that
saves and loads them as JSON.

This is Lawrence's first draft. It isn't wired into the App yet.
"""

import json
import math
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any


def slider_stops(minimum: float, maximum: float, step: float) -> list[float]:
    """
    Every value a slider can land on, from minimum to maximum.

    The stops start at minimum and go up by step. The maximum is always
    the last stop, even when it isn't a whole number of steps away, so
    0 to 100 in steps of 30 gives 0, 30, 60, 90 and 100, with a shorter
    last step, the way Windows and macOS sliders work. Each stop is
    worked out as minimum plus a count of steps, never by adding step
    over and over, so decimal steps like 0.1 don't drift.

    Args:
        minimum: The lowest value.
        maximum: The highest value, above minimum.
        step: How far apart the stops are, above zero.

    Returns:
        The stops in order. Whole number bounds and steps give ints.

    Raises:
        ValueError: If minimum isn't below maximum or step isn't above
            zero.
    """

    if minimum >= maximum or step <= 0:
        raise ValueError("a slider needs minimum below maximum and a positive step")
    whole = all(isinstance(n, int) for n in (minimum, maximum, step))
    # The tiny extra stops 0.3 / 0.1 counting as 2.9999999999999996 steps.
    count = math.floor((maximum - minimum) / step + 1e-9)
    stops = []
    for number in range(count + 1):
        stop = minimum + number * step
        stops.append(stop if whole else round(stop, 10))
    if math.isclose(stops[-1], maximum, rel_tol=0, abs_tol=step * 1e-6):
        stops[-1] = maximum
    else:
        stops.append(maximum)
    return stops


class Setting(ABC):
    """Describes a setting. Doesn't know how the value changes."""

    def __init__(self, name: str, default: Any) -> None:
        """
        Make a setting, starting at its default.

        Args:
            name: The setting's name, also its key in the JSON file.
            default: The value it starts at and resets to.
        """

        self.name = name
        self.default = default
        self._value = default

    @property
    def value(self) -> Any:
        """The setting's current value. Read only; change it with methods."""
        return self._value

    @abstractmethod
    def is_valid(self, value: Any) -> bool:
        """
        Each subclass decides what counts as a legal value.

        Args:
            value: The value to check.

        Returns:
            True if the setting could hold this value.
        """

    def set_value(self, value: Any) -> None:
        """
        Used when loading from JSON. Falls back to default if invalid.

        Args:
            value: The value to set.
        """

        self._value = value if self.is_valid(value) else self.default

    def reset(self) -> None:
        """Put the setting back to its default."""
        self._value = self.default


class ListSetting(Setting):
    """A setting that picks one choice from a list, like a difficulty."""

    def __init__(self, name: str, options: list[Any], default: Any = None) -> None:
        """
        Make a list setting.

        Args:
            name: The setting's name.
            options: The choices, in order. There must be at least one.
            default: The choice it starts at. None means the first one.

        Raises:
            ValueError: If options is empty.
        """

        if not options:
            raise ValueError(f"{name} needs at least one option")
        self.options = list(options)
        super().__init__(name, default if default is not None else self.options[0])

    def is_valid(self, value: Any) -> bool:
        """
        Check that value is one of the choices.

        Args:
            value: The value to check.

        Returns:
            True if value is in options.
        """

        return value in self.options

    def increase(self) -> None:
        """Move to the next choice. Stays put at the last one."""
        i = self.options.index(self._value)
        if i < len(self.options) - 1:
            self._value = self.options[i + 1]

    def decrease(self) -> None:
        """Move to the choice before. Stays put at the first one."""
        i = self.options.index(self._value)
        if i > 0:
            self._value = self.options[i - 1]


class SliderSetting(Setting):
    """
    A whole number setting that moves in steps, like a volume.

    It moves between stops (see slider_stops), so the maximum can always
    be reached even when the range isn't a whole number of steps.
    """

    type_name = "slider"

    def __init__(
        self,
        name: str,
        minimum: int,
        maximum: int,
        step: int,
        default: int | None = None,
        scale: float = 1,
    ) -> None:
        """
        Make a slider setting.

        Args:
            name: The setting's name.
            minimum: The lowest value.
            maximum: The highest value.
            step: How far one increase or decrease moves.
            default: The value it starts at, moved to the nearest stop.
                None means minimum.
            scale: What to divide by for scaled, like 100 to turn 70
                into 0.7.

        Raises:
            TypeError: If minimum, maximum or step isn't an int.
            ValueError: If minimum isn't below maximum or step isn't
                above zero.
        """

        if not all(isinstance(n, int) for n in (minimum, maximum, step)):
            raise TypeError(f"{name}: slider bounds and step must be ints")
        if minimum >= maximum or step <= 0:
            raise ValueError(f"{name}: bad range or step")
        self.minimum = minimum
        self.maximum = maximum
        self.step = step
        self.scale = scale
        self.stops = slider_stops(minimum, maximum, step)
        super().__init__(name, minimum)
        if default is not None:
            self.default = self._snap(default)
            self._value = self.default

    @property
    def scaled(self) -> float:
        """The value in the units your engine wants, e.g. 70 -> 0.7."""
        return self._value / self.scale

    def _snap(self, value: int) -> int:
        """
        Find the stop nearest a value.

        Args:
            value: The value to snap.

        Returns:
            The nearest stop. Halfway between two picks the lower one.
        """

        return min(self.stops, key=lambda stop: abs(stop - value))

    def is_valid(self, value: Any) -> bool:
        """
        Check that value is a whole number in range. True and False
        don't count, even though Python treats them as numbers.

        Args:
            value: The value to check.

        Returns:
            True if value is an int from minimum to maximum.
        """

        return (
            isinstance(value, int)
            and not isinstance(value, bool)
            and self.minimum <= value <= self.maximum
        )

    def set_value(self, value: Any) -> None:
        """
        Set the value, falling back to the default if it's invalid, then
        snapping it onto the nearest stop.

        Args:
            value: The value to set.
        """

        super().set_value(value)
        self._value = self._snap(self._value)

    def increase(self) -> None:
        """Move up to the next stop. Stays put at maximum."""
        index = self.stops.index(self._value)
        self._value = self.stops[min(index + 1, len(self.stops) - 1)]

    def decrease(self) -> None:
        """Move down to the stop before. Stays put at minimum."""
        index = self.stops.index(self._value)
        self._value = self.stops[max(index - 1, 0)]


class BoolSetting(Setting):
    """A setting that's either on or off."""

    def __init__(self, name: str, default: bool = False) -> None:
        """
        Make a true or false setting.

        Args:
            name: The setting's name.
            default: Whether it starts on.
        """

        super().__init__(name, default)

    def is_valid(self, value: Any) -> bool:
        """
        Check that value is True or False.

        Args:
            value: The value to check.

        Returns:
            True if value is a bool.
        """

        return isinstance(value, bool)

    def toggle(self) -> None:
        """Turn it on if it's off, and off if it's on."""
        self._value = not self._value


class Settings:
    """Holds settings and a cursor. That's it."""

    def __init__(self, settings: list[Setting]) -> None:
        """
        Hold some settings, with the cursor on the first.

        Args:
            settings: The settings, in the order the player moves through
                them.
        """

        self.settings = list(settings)
        self.cursor = 0

    @property
    def current(self) -> Setting:
        """The setting the cursor is on."""
        return self.settings[self.cursor]

    def increase(self) -> None:
        """Move the cursor to the next setting, wrapping to the first."""
        self.cursor = (self.cursor + 1) % len(self.settings)

    def decrease(self) -> None:
        """Move the cursor to the setting before, wrapping to the last."""
        self.cursor = (self.cursor - 1) % len(self.settings)

    def to_dict(self) -> dict[str, Any]:
        """
        Gather every setting's value.

        Returns:
            A dictionary from each setting's name to its value.
        """

        return {s.name: s.value for s in self.settings}

    def save(self, path: str | Path) -> None:
        """
        Save every setting's value to a JSON file.

        Args:
            path: Where to save.
        """

        Path(path).write_text(json.dumps(self.to_dict(), indent=4))

    def load(self, path: str | Path) -> None:
        """
        Load values from a JSON file. A missing or broken file changes
        nothing, and names the file doesn't mention keep their values.

        Args:
            path: The file to load.
        """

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
