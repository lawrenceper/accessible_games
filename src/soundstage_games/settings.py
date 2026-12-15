"""
Settings: list, slider and true or false settings, and Settings, a
collection that saves and loads them as JSON.

A game lists its settings when it makes its App, and the framework does
the rest: it loads them from the game's settings file at startup, shows
them in the settings dialog, and saves them when the player presses OK.

    app = App("Cave Run", settings=[
        ListSetting("Difficulty", ["Easy", "Normal", "Hard"], default="Normal"),
        SliderSetting("Enemy speed", 1, 10, 1, default=5),
        BoolSetting("Auto run", hint="Run without holding Shift."),
    ])
    if app.settings["Auto run"]:
        ...

Each setting's name is what the player hears and its key in the JSON
file, so renaming a setting forgets what players picked. Values have to
be JSON friendly: words, numbers, True and False.

on_change is called with the setting every time its value changes,
including while the player is still in the settings dialog and when
Cancel puts the old value back, so a game can make changes heard right
away. It isn't called when the settings file is loaded at startup, since
the game hasn't started yet and reads its settings when it does. A game
that only reads values when it needs them can leave it out.
"""

from __future__ import annotations

import json
import math
import os
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator, Sequence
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

    def __init__(
        self,
        name: str,
        default: Any,
        hint: str = "",
        group: str = "",
        on_change: Callable[[Setting], None] | None = None,
    ) -> None:
        """
        Make a setting, starting at its default.

        Args:
            name: The setting's name, spoken in the settings dialog and
                used as its key in the JSON file.
            default: The value it starts at and resets to.
            hint: What the setting does, spoken after a pause in the
                settings dialog, before how to change it.
            group: The group it's shown in, like "Controls". Empty text
                puts a game's setting in a group named after the game.
            on_change: Called with the setting whenever its value
                changes, or None.
        """

        self.name = name
        self.default = default
        self.hint = hint
        self.group = group
        self.on_change = on_change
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

    def _change(self, value: Any, notify: bool = True) -> None:
        """
        Store a new value and call on_change, but only if it's different.

        Args:
            value: The new value, already checked.
            notify: Whether to call on_change.
        """

        if value == self._value and type(value) is type(self._value):
            return
        self._value = value
        if notify and self.on_change is not None:
            self.on_change(self)

    def set_value(self, value: Any, notify: bool = True) -> None:
        """
        Change the value. Falls back to default if invalid, so a broken
        settings file can never leave a setting holding nonsense.

        Args:
            value: The value to set.
            notify: Whether to call on_change if the value changes.
        """

        self._change(value if self.is_valid(value) else self.default, notify)

    def reset(self) -> None:
        """Put the setting back to its default."""
        self._change(self.default)


class ListSetting(Setting):
    """A setting that picks one choice from a list, like a difficulty."""

    def __init__(
        self,
        name: str,
        options: Sequence[Any],
        default: Any = None,
        labels: Sequence[str] | None = None,
        hint: str = "",
        group: str = "",
        on_change: Callable[[Setting], None] | None = None,
    ) -> None:
        """
        Make a list setting.

        Args:
            name: The setting's name.
            options: The choices, in order. There must be at least one.
            default: The choice it starts at. None means the first one.
            labels: What the player hears for each choice, in the same
                order, like "Half a second" for 0.5. None speaks each
                choice as it is.
            hint: What the setting does.
            group: The group it's shown in.
            on_change: Called with the setting whenever it changes.

        Raises:
            ValueError: If options is empty, default isn't one of them,
                or there isn't one label for each option.
        """

        if not options:
            raise ValueError(f"{name} needs at least one option")
        self.options = list(options)
        if default is None:
            default = self.options[0]
        if default not in self.options:
            raise ValueError(f"{name}: the default must be one of the options")
        if labels is None:
            labels = [str(option) for option in self.options]
        if len(labels) != len(self.options):
            raise ValueError(f"{name} needs one label for each option")
        self.labels = list(labels)
        super().__init__(name, default, hint, group, on_change)

    @property
    def index(self) -> int:
        """Where the current choice is in options, counting from 0."""
        return self.options.index(self._value)

    @property
    def label(self) -> str:
        """What the player hears for the current choice."""
        return self.labels[self.index]

    def is_valid(self, value: Any) -> bool:
        """
        Check that value is one of the choices.

        Args:
            value: The value to check.

        Returns:
            True if value is in options.
        """

        return value in self.options

    def set_value(self, value: Any, notify: bool = True) -> None:
        """
        Change the choice, falling back to the default if value isn't
        one of the options. A loaded 1 matches an option of 1.0, so the
        stored value is always the option itself.

        Args:
            value: The value to set.
            notify: Whether to call on_change if the value changes.
        """

        if self.is_valid(value):
            value = self.options[self.options.index(value)]
        super().set_value(value, notify)

    def increase(self) -> None:
        """Move to the next choice. Stays put at the last one."""
        i = self.index
        if i < len(self.options) - 1:
            self._change(self.options[i + 1])

    def decrease(self) -> None:
        """Move to the choice before. Stays put at the first one."""
        i = self.index
        if i > 0:
            self._change(self.options[i - 1])


class SliderSetting(Setting):
    """
    A whole number setting that moves in steps, like a volume.

    It moves between stops (see slider_stops), so the maximum can always
    be reached even when the range isn't a whole number of steps. The
    settings dialog shows it as a Slider, which speaks a percentage, and
    show_value adds the number itself.
    """

    def __init__(
        self,
        name: str,
        minimum: int,
        maximum: int,
        step: int,
        default: int | None = None,
        scale: float = 1,
        show_value: bool = False,
        hint: str = "",
        group: str = "",
        on_change: Callable[[Setting], None] | None = None,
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
            show_value: Whether the slider speaks the number after the
                percentage, like "fifty percent, five".
            hint: What the setting does.
            group: The group it's shown in.
            on_change: Called with the setting whenever it changes.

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
        self.show_value = show_value
        self.stops = slider_stops(minimum, maximum, step)
        start = minimum if default is None else self._snap(default)
        super().__init__(name, start, hint, group, on_change)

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

    def set_value(self, value: Any, notify: bool = True) -> None:
        """
        Set the value, falling back to the default if it's invalid, then
        snapping it onto the nearest stop.

        Args:
            value: The value to set.
            notify: Whether to call on_change if the value changes.
        """

        if not self.is_valid(value):
            value = self.default
        self._change(self._snap(value), notify)

    def increase(self) -> None:
        """Move up to the next stop. Stays put at maximum."""
        index = self.stops.index(self._value)
        self._change(self.stops[min(index + 1, len(self.stops) - 1)])

    def decrease(self) -> None:
        """Move down to the stop before. Stays put at minimum."""
        index = self.stops.index(self._value)
        self._change(self.stops[max(index - 1, 0)])


class BoolSetting(Setting):
    """A setting that's either on or off."""

    def __init__(
        self,
        name: str,
        default: bool = False,
        hint: str = "",
        group: str = "",
        on_change: Callable[[Setting], None] | None = None,
    ) -> None:
        """
        Make a true or false setting.

        Args:
            name: The setting's name.
            default: Whether it starts on.
            hint: What the setting does.
            group: The group it's shown in.
            on_change: Called with the setting whenever it changes.
        """

        super().__init__(name, default, hint, group, on_change)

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
        self._change(not self._value)


class Settings:
    """
    A collection of settings, looked up by name, that saves to and loads
    from one JSON file.

    settings["Difficulty"] is a setting's value, and settings.get(
    "Difficulty") is the Setting itself.
    """

    def __init__(
        self, settings: Sequence[Setting], path: str | Path | None = None
    ) -> None:
        """
        Hold some settings.

        Args:
            settings: The settings, in the order the player moves
                through them.
            path: The JSON file that save and load use when they're not
                given one, or None for no file, like in tests.

        Raises:
            ValueError: If two settings share a name.
        """

        self.settings = list(settings)
        self.path = Path(path) if path is not None else None
        names = [setting.name for setting in self.settings]
        for name in names:
            if names.count(name) > 1:
                raise ValueError(f"two settings are called {name!r}")
        self._by_name = {setting.name: setting for setting in self.settings}

    def __getitem__(self, name: str) -> Any:
        """
        A setting's value.

        Args:
            name: The setting's name.

        Returns:
            Its current value.

        Raises:
            KeyError: If there's no setting with that name.
        """

        return self.get(name).value

    def __contains__(self, name: object) -> bool:
        """
        Check whether there's a setting with a name.

        Args:
            name: The name to look for.

        Returns:
            True if one of the settings has that name.
        """

        return name in self._by_name

    def __iter__(self) -> Iterator[Setting]:
        """
        Go through the settings in order.

        Returns:
            An iterator over the settings.
        """

        return iter(self.settings)

    def __len__(self) -> int:
        """How many settings there are."""
        return len(self.settings)

    def get(self, name: str) -> Setting:
        """
        Find a setting by name.

        Args:
            name: The setting's name.

        Returns:
            The Setting.

        Raises:
            KeyError: If there's no setting with that name.
        """

        if name not in self._by_name:
            raise KeyError(f"there's no setting called {name!r}")
        return self._by_name[name]

    def to_dict(self) -> dict[str, Any]:
        """
        Gather every setting's value.

        Returns:
            A dictionary from each setting's name to its value.
        """

        return {s.name: s.value for s in self.settings}

    def restore(self, values: dict[str, Any], notify: bool = True) -> None:
        """
        Put settings back to values from to_dict, like when the player
        presses Cancel.

        Args:
            values: Setting names and values. Names it doesn't mention
                keep their values, and unknown names are ignored.
            notify: Whether each setting that changes calls its
                on_change.
        """

        for s in self.settings:
            if s.name in values:
                s.set_value(values[s.name], notify)

    def save(self, path: str | Path | None = None) -> None:
        """
        Save every setting's value to a JSON file, making its folder if
        needed. It writes a temporary file and then swaps it in, so a
        crash halfway through can't leave a broken settings file behind.

        Args:
            path: Where to save, or None for the path given when the
                Settings was made. With neither, nothing is saved.

        Raises:
            OSError: If the file can't be written.
        """

        path = Path(path) if path is not None else self.path
        if path is None:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_text(json.dumps(self.to_dict(), indent=4), encoding="utf-8")
        os.replace(temporary, path)

    def load(self, path: str | Path | None = None) -> None:
        """
        Load values from a JSON file, without calling on_change. A
        missing, unreadable or broken file changes nothing, names the
        file doesn't mention keep their values, and bad values fall back
        to their defaults.

        Args:
            path: The file to load, or None for the path given when the
                Settings was made. With neither, nothing is loaded.
        """

        path = Path(path) if path is not None else self.path
        if path is None:
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            # Missing, unreadable, not UTF-8 or not JSON: keep the defaults.
            return
        if isinstance(data, dict):
            self.restore(data, notify=False)
