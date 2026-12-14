"""
The controls that go in a Dialog: Button, Checkbox, ComboBox and Slider.

Each control is an AccessibleObject, so it speaks like "Music. Checkbox.
Checked. Two of four". A Dialog hands the focused control every key
first, and the control returns True if it used it. Controls with a
value (Checkbox, ComboBox and Slider) call on_change with themselves
whenever it changes, and a Dialog gathers every value by name for its
buttons.

Holding an arrow on a ComboBox or Slider works like a menu: each repeat
plays its sound without speaking, and the value is spoken once the
player lets go, so held arrows never pile up speech.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any

from .accessible_object import AccessibleObject
from .number import Number
from .screens import Screen
from .settings import slider_stops

if TYPE_CHECKING:
    from .app import App
    from .keys import KeyEvent

# How many stops Page Up and Page Down move a Slider.
BIG_STEP = 5


class Control(AccessibleObject):
    """
    The base class for everything that goes in a Dialog.

    Subclasses fill in handle_key, and value if they hold one. A control
    finds its app through the screen it's in, so it can only play sounds
    and speak once its Dialog is open.
    """

    # Whether the control uses Enter itself. If not, Enter presses the
    # Dialog's default button.
    uses_enter = False

    def __init__(
        self,
        name: str,
        role: str,
        hint: str = "",
        on_change: Callable[[Any], None] | None = None,
        **traits: Any,
    ) -> None:
        """
        Make a control.

        Args:
            name: What it's called, like "Music volume". A Dialog also
                uses it to look up the control's value.
            role: What kind of control it is, like "slider".
            hint: How to use it, spoken after a pause.
            on_change: Called with the control whenever its value
                changes, or None.
            **traits: Any other AccessibleObject setting.
        """

        super().__init__(name, role, hint=hint, **traits)
        self.on_change = on_change
        # Set when a held key changed the value without speaking it.
        self._changed_silently = False

    @property
    def screen(self) -> Screen | None:
        """The Dialog (or other screen) this control is in, or None."""
        for ancestor in self.ancestors:
            if isinstance(ancestor, Screen):
                return ancestor
        return None

    @property
    def app(self) -> App:
        """The App running the screen this control is in."""
        return self.screen.app

    @property
    def value(self) -> Any:
        """The control's value, or None for controls without one."""
        return None

    def speak_value(self) -> None:
        """Speak the value on its own, starting with a capital letter so
        it reads like a sentence, like "Seventy percent"."""
        text = self.descriptive_value
        self.screen.speak(text[:1].upper() + text[1:])

    def handle_key(self, event: KeyEvent) -> bool:
        """
        Respond to a key. The base control uses none.

        Args:
            event: The key pressed.

        Returns:
            True if the control used the key.
        """

        return False

    def key_released(self, key: str) -> None:
        """
        Speak the new value if a held key changed it quietly.

        Args:
            key: The name of the key that came up.
        """

        if self._changed_silently:
            self._changed_silently = False
            self.speak_value()

    def _changed(self, speak: bool) -> None:
        """
        Tell on_change, then speak the new value or save it for later.

        Args:
            speak: Whether to speak now, or when the held key comes up.
        """

        if self.on_change is not None:
            self.on_change(self)
        if speak:
            self._changed_silently = False
            self.speak_value()
        else:
            self._changed_silently = True


class Button(Control):
    """
    A button, spoken like "OK. Button. Three of three". Enter or Space
    presses it.

    on_press is called with a dictionary of the Dialog's values, every
    Checkbox, ComboBox and Slider looked up by name. By default the
    Dialog closes first, quietly, so whatever on_press opens speaks next.
    If it opens nothing, it can return a few words, like "Settings
    saved", which are said before the screen underneath is announced, so
    they aren't cut off. closes=False keeps the Dialog open, for a button
    like "Test voice".
    """

    uses_enter = True

    def __init__(
        self,
        name: str,
        on_press: Callable[[dict[str, Any]], str | None] | None = None,
        closes: bool = True,
        default: bool = False,
        cancel: bool = False,
        hint: str = "",
        **traits: Any,
    ) -> None:
        """
        Make a button.

        Args:
            name: What it says, like "OK".
            on_press: Called with the Dialog's values when it's pressed,
                or None to do nothing but close. It may return text to
                say before the screen underneath.
            closes: Whether pressing it closes the Dialog first.
            default: Whether Enter presses it from controls that don't
                use Enter themselves, like a Checkbox.
            cancel: Whether Escape presses it. Pressing it says "Dialog
                closed" first, the same as Escape.
            hint: How to use it, spoken after a pause.
            **traits: Any other AccessibleObject setting.
        """

        super().__init__(name, "button", hint=hint, **traits)
        self.on_press = on_press
        self.closes = closes
        self.default = default
        self.cancel = cancel

    def handle_key(self, event: KeyEvent) -> bool:
        """
        Press the button on Enter or Space.

        Args:
            event: The key pressed.

        Returns:
            True if the button used the key.
        """

        if event.key in ("enter", "space") and not event.repeat:
            self.screen.press(self)
            return True
        return False


class Checkbox(Control):
    """
    A checkbox, spoken like "Music. Checkbox. Checked. One of four".
    Space checks or unchecks it, playing a rising or falling tick and
    saying "Checked" or "Unchecked". Its value is True or False.
    """

    def __init__(
        self,
        name: str,
        checked: bool = False,
        on_change: Callable[[Checkbox], None] | None = None,
        hint: str = "Press Space to check or uncheck.",
        **traits: Any,
    ) -> None:
        """
        Make a checkbox.

        Args:
            name: What it's called, like "Music".
            checked: Whether it starts checked.
            on_change: Called with the checkbox whenever it's checked or
                unchecked.
            hint: How to use it, spoken after a pause.
            **traits: Any other AccessibleObject setting.
        """

        super().__init__(name, "checkbox", hint, on_change, **traits)
        self.checked = checked

    @property
    def value(self) -> bool:
        """True if it's checked."""
        return self.checked

    @property
    def descriptive_value(self) -> str:
        """Either "checked" or "unchecked"."""
        return "checked" if self.checked else "unchecked"

    def handle_key(self, event: KeyEvent) -> bool:
        """
        Toggle on Space.

        Args:
            event: The key pressed.

        Returns:
            True if the checkbox used the key.
        """

        if event.key == "space" and not event.repeat:
            self.toggle()
            return True
        return False

    def toggle(self) -> None:
        """Check it if it's unchecked and uncheck it if it's checked."""
        self.checked = not self.checked
        sound = "ui.checkbox.checked" if self.checked else "ui.checkbox.unchecked"
        self.app.sounds.play(sound)
        self._changed(speak=True)


class ComboBox(Control):
    """
    A list of choices showing one at a time, spoken like "Difficulty.
    Combo box. Hard. Two of four".

    Keys:
        Up and Down      the choice before or after, wrapping around
        Home and End     the first and last choices (Command plus Left
                         and Right Arrow on macOS, Control elsewhere)
        A letter or digit  the next choice starting with it

    Each change plays a flick (ui.combo.change), or the wrap sound when
    it wraps, and speaks the new choice. Holding Up or Down plays the
    sounds and speaks the choice landed on when the key comes up. Its
    value is the chosen option itself.
    """

    def __init__(
        self,
        name: str,
        options: Sequence[Any],
        selected: int = 0,
        on_change: Callable[[ComboBox], None] | None = None,
        hint: str = "Use Up and Down Arrow to choose.",
        **traits: Any,
    ) -> None:
        """
        Make a combo box.

        Args:
            name: What it's called, like "Difficulty".
            options: The choices, in order. Each is spoken with str(),
                so they can be words or anything else.
            selected: Which choice it starts on, counting from 0.
            on_change: Called with the combo box whenever the choice
                changes.
            hint: How to use it, spoken after a pause.
            **traits: Any other AccessibleObject setting.

        Raises:
            ValueError: If there are no options, or selected isn't one
                of them.
        """

        if not options:
            raise ValueError(f"{name} needs at least one option")
        if not 0 <= selected < len(options):
            raise ValueError(f"{name}: selected must be from 0 to {len(options) - 1}")
        super().__init__(name, "combo box", hint, on_change, **traits)
        self.options = list(options)
        self.selected = selected

    @property
    def value(self) -> Any:
        """The chosen option."""
        return self.options[self.selected]

    @property
    def descriptive_value(self) -> str:
        """The chosen option in words."""
        return str(self.value)

    def handle_key(self, event: KeyEvent) -> bool:
        """
        Change the choice, as the class docstring lists.

        Args:
            event: The key pressed.

        Returns:
            True if the combo box used the key.
        """

        speak = not event.repeat
        jump = event.key in ("left", "right") and event.primary
        modified = event.control or event.command or event.alt
        if event.key == "down":
            self.choose(self.selected + 1, speak)
        elif event.key == "up":
            self.choose(self.selected - 1, speak)
        elif event.repeat:
            return False
        elif event.key == "home" or (jump and event.key == "left"):
            self.choose(0)
        elif event.key == "end" or (jump and event.key == "right"):
            self.choose(len(self.options) - 1)
        elif len(event.key) == 1 and not modified:
            self.jump_to_letter(event.key)
        else:
            return False
        return True

    def choose(self, index: int, speak: bool = True) -> None:
        """
        Pick the choice at index, wrapping past either end.

        Args:
            index: The choice, counting from 0.
            speak: Whether to speak it now, or when the held key comes up.
        """

        wrapped = index % len(self.options)
        if wrapped == self.selected:
            self.app.sounds.play("ui.nothing")
            return
        self.selected = wrapped
        self.app.sounds.play("ui.combo.change" if wrapped == index else "ui.menu.wrap")
        self._changed(speak)

    def jump_to_letter(self, letter: str) -> None:
        """
        Pick the next choice starting with letter, wrapping around.
        Plays ui.nothing if none match.

        Args:
            letter: The letter or digit pressed.
        """

        count = len(self.options)
        for step in range(1, count + 1):
            index = (self.selected + step) % count
            if str(self.options[index]).lower().startswith(letter.lower()):
                self.choose(index)
                return
        self.app.sounds.play("ui.nothing")


class Slider(Control):
    """
    A value that moves between a minimum and a maximum in steps, spoken
    like "Music volume. Slider. Seventy percent. Two of four".

    It moves between stops (see settings.slider_stops), so the maximum
    can always be reached, even when the range isn't a whole number of
    steps. The value is read as a percentage of the way from minimum to
    maximum, the way screen readers read sliders. show_value=True adds
    the real value after it, like "Fifty percent, one point two five".

    Keys:
        Left and Right, or Down and Up     one step
        Page Down and Page Up              BIG_STEP steps (also Command
                                           plus Down and Up Arrow on
                                           macOS, Control elsewhere)
        Home and End                       the minimum and maximum
                                           (also Command plus Left and
                                           Right Arrow on macOS)

    Each move plays the slider tick, pitched to the value: low for small
    values, high for big ones. Trying to move past either end plays the
    edge bonk. Holding a key plays the ticks and speaks the value when
    the key comes up.
    """

    def __init__(
        self,
        name: str,
        minimum: float,
        maximum: float,
        step: float,
        value: float | None = None,
        show_value: bool = False,
        big_step: int = BIG_STEP,
        on_change: Callable[[Slider], None] | None = None,
        hint: str = "Use the arrow keys to adjust.",
        **traits: Any,
    ) -> None:
        """
        Make a slider.

        Args:
            name: What it's called, like "Music volume".
            minimum: The lowest value.
            maximum: The highest value.
            step: How far one arrow press moves.
            value: The value it starts at, moved to the nearest stop.
                None means minimum.
            show_value: Whether to speak the real value after the
                percentage.
            big_step: How many stops Page Up and Page Down move.
            on_change: Called with the slider whenever its value changes.
            hint: How to use it, spoken after a pause.
            **traits: Any other AccessibleObject setting.

        Raises:
            ValueError: If minimum isn't below maximum, or step or
                big_step isn't above zero.
        """

        if big_step < 1:
            raise ValueError(f"{name}: big_step must be at least 1")
        super().__init__(name, "slider", hint, on_change, **traits)
        self.minimum = minimum
        self.maximum = maximum
        self.stops = slider_stops(minimum, maximum, step)
        self.show_value = show_value
        self.big_step = big_step
        self.index = 0
        if value is not None:
            self.set_value(value)

    @property
    def value(self) -> float:
        """The slider's value."""
        return self.stops[self.index]

    @property
    def percent(self) -> float:
        """How far the value is from minimum to maximum, from 0 to 100."""
        return (self.value - self.minimum) / (self.maximum - self.minimum) * 100

    @property
    def descriptive_value(self) -> str:
        """
        The value as a whole percentage, like "seventy percent", with the
        real value after it when show_value is on, like "fifty percent,
        one point two five".
        """

        spoken = f"{Number(self.percent, places=0)} percent"
        if self.show_value:
            spoken += f", {Number(self.value)}"
        return spoken

    def set_value(self, value: float) -> None:
        """
        Move to the stop nearest value, without a sound or speech. For a
        game setting the slider itself.

        Args:
            value: The value to move to.
        """

        nearest = min(self.stops, key=lambda stop: abs(stop - value))
        self.index = self.stops.index(nearest)

    def handle_key(self, event: KeyEvent) -> bool:
        """
        Move the slider, as the class docstring lists. Home and End
        don't repeat, since there's nowhere further to go.

        Args:
            event: The key pressed.

        Returns:
            True if the slider used the key.
        """

        speak = not event.repeat
        last = len(self.stops) - 1
        if event.primary and event.key in ("up", "down"):
            big = self.big_step if event.key == "up" else -self.big_step
            self.move_to(self.index + big, speak)
        elif event.primary and event.key == "left" and not event.repeat:
            self.move_to(0)
        elif event.primary and event.key == "right" and not event.repeat:
            self.move_to(last)
        elif event.key in ("right", "up"):
            self.move_to(self.index + 1, speak)
        elif event.key in ("left", "down"):
            self.move_to(self.index - 1, speak)
        elif event.key == "page up":
            self.move_to(self.index + self.big_step, speak)
        elif event.key == "page down":
            self.move_to(self.index - self.big_step, speak)
        elif event.key == "home" and not event.repeat:
            self.move_to(0)
        elif event.key == "end" and not event.repeat:
            self.move_to(last)
        else:
            return False
        return True

    def move_to(self, index: int, speak: bool = True) -> None:
        """
        Move to the stop at index, stopping at either end. Plays the
        pitched tick, or the edge bonk when it was already at the end.

        Args:
            index: The stop to move to, counting from 0. Past either end
                stops at the end.
            speak: Whether to speak the value now, or when the held key
                comes up.
        """

        clamped = max(0, min(index, len(self.stops) - 1))
        if clamped == self.index:
            self.app.sounds.play("ui.edge")
            # Moving a slider the player can't see past its end: say
            # where it is, unless the key is being held.
            if speak:
                self.speak_value()
            return
        self.index = clamped
        self.app.sounds.play("ui.slider.tick", variant=self.pitch)
        self._changed(speak)

    @property
    def pitch(self) -> int:
        """
        Which variant of the slider tick to play: 0 at the minimum, the
        last one at the maximum, spread evenly between.
        """

        pitches = self.app.sounds.variant_count("ui.slider.tick")
        return round(self.percent / 100 * (pitches - 1))
