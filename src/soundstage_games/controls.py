"""
The controls that go in a Dialog: Button, Checkbox, ComboBox, Slider and
TextBox, plus Group to sort them into named sections.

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
from .keys import IS_MAC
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


class Group(AccessibleObject):
    """
    A named section of related controls in a Dialog, like "Audio".

    A Group isn't focused itself. Tab goes through the controls inside
    it, and moving into it from outside says "{name} group" before the
    control. Each control's position counts within its group, like "One
    of three". Groups can hold other groups.
    """

    def __init__(self, name: str, hint: str = "", **traits: Any) -> None:
        """
        Make an empty group.

        Args:
            name: What the section is called, like "Audio".
            hint: What the section is for, for F1 later.
            **traits: Any other AccessibleObject setting.
        """

        super().__init__(name, "group", hint=hint, **traits)

    def add(self, control: Control | Group) -> Control | Group:
        """
        Add a control or another Group to the end of this group.

        Args:
            control: The control or Group to add.

        Returns:
            The same control, so it can be made and added in one line.

        Raises:
            TypeError: If control isn't a Control or a Group.
        """

        if not isinstance(control, (Control, Group)):
            raise TypeError(
                f"a Group holds controls and groups, not {type(control).__name__}"
            )
        return self.add_child(control)


def focusable(container: AccessibleObject) -> list[Control]:
    """
    Every control inside a Dialog or Group, in Tab order, looking inside
    groups along the way.

    Args:
        container: The Dialog or Group to look in.

    Returns:
        The controls, in order.
    """

    found: list[Control] = []
    for child in container.children:
        if isinstance(child, Control):
            found.append(child)
        elif isinstance(child, Group):
            found.extend(focusable(child))
    return found


def groups_of(control: Control) -> list[Group]:
    """
    The groups a control is inside, outermost first.

    Args:
        control: The control.

    Returns:
        Its Group ancestors, from the outermost to the innermost.
    """

    return [a for a in reversed(control.ancestors) if isinstance(a, Group)]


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

    def set_options(self, options: Sequence[Any], selected: int = 0) -> None:
        """
        Swap in a new list of choices quietly, like the Voice combo box
        does when the Voice language changes. on_change isn't called.

        Args:
            options: The new choices, in order.
            selected: Which one is chosen, counting from 0.

        Raises:
            ValueError: If there are no options, or selected isn't one
                of them.
        """

        if not options:
            raise ValueError(f"{self.name} needs at least one option")
        if not 0 <= selected < len(options):
            raise ValueError(
                f"{self.name}: selected must be from 0 to {len(options) - 1}"
            )
        self.options = list(options)
        self.selected = selected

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
        self.app.sounds.play(self.app.move_sound(wrapped != index, "ui.combo.change"))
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
        unit: str = "",
        describe: Callable[[float], str] | None = None,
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
            unit: What the value counts, like "percent", to speak the
                real value with it instead of a percentage of the range.
                Empty text speaks the percentage of the range.
            describe: A function that turns the value into words, like
                "two semitones higher", used instead of a percentage or
                unit when given.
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
        self.unit = unit
        self.describe = describe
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
        one point two five". A slider with a unit says its real value
        with the unit instead, like "ten percent" for a slider from 10
        to 100. A slider with describe says whatever describe says.
        """

        if self.describe is not None:
            return self.describe(self.value)
        if self.unit:
            return f"{Number(self.value)} {self.unit}"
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


# Names for characters a speech engine might skip or say oddly.
CHARACTER_NAMES = {
    " ": "space",
    ".": "period",
    ",": "comma",
    "!": "exclamation mark",
    "?": "question mark",
    ":": "colon",
    ";": "semicolon",
    "'": "apostrophe",
    '"': "quote",
    "-": "dash",
    "_": "underscore",
    "/": "slash",
    "\\": "backslash",
    "(": "left paren",
    ")": "right paren",
    "[": "left bracket",
    "]": "right bracket",
    "{": "left brace",
    "}": "right brace",
    "@": "at",
    "#": "number sign",
    "$": "dollar",
    "%": "percent",
    "&": "and",
    "*": "star",
    "+": "plus",
    "=": "equals",
    "<": "less than",
    ">": "greater than",
    "^": "caret",
    "~": "tilde",
    "`": "grave",
    "|": "bar",
}

# Characters that end a word, for word echo.
WORD_ENDS = " .,!?:;"


def spoken_character(character: str) -> str:
    """
    A character as a word a speech engine will say clearly, like "space"
    for " " or "question mark" for "?". Letters and digits stay as they
    are.

    Args:
        character: One character.

    Returns:
        What to say for it.
    """

    return CHARACTER_NAMES.get(character, character)


class TextBox(Control):
    """
    A one-line box to type into, spoken like "Name. Edit box. Sam. One
    of three", or "Blank" when it's empty.

    Keys:
        Typing             adds the character at the cursor and says it
        Backspace          deletes the character before the cursor
        Delete             deletes the character at the cursor
        Option plus        delete back to the start of the word, or on
        Backspace and      to the start of the next one, saying what
        Delete             went (Control plus them elsewhere)
        Left and Right     move the cursor and say the character there
        Option plus Left   the start of the previous or next word, saying
        and Right          the word (Control plus Left and Right
                           elsewhere)
        Home and End       the start and end (or Command plus Left and
                           Right Arrow on macOS)
        Up and Down        read everything in the box
        Shift plus any     select as they move, saying what was selected
        of those moves     or unselected, like "c, selected"
        Command A          select everything (Control A elsewhere)
        Command C, X, V    copy, cut and paste (Control elsewhere)

    With text selected, typing, Backspace, Delete and paste replace it,
    and Left or Right without Shift drops the selection at its start or
    end. A word is a run of characters without spaces.

    Typing plays ui.text.type, or ui.text.space for spaces, and
    Backspace and Delete play ui.text.backspace. Running into either end
    plays ui.edge. echo_words=True also says each word when it ends.

    password=True never says what's typed, not even "star": each
    character plays ui.text.password instead, Backspace plays its sound
    without naming the character, moving taps instead of speaking,
    reading the box or a selection says how many characters, like
    "Eight characters", and copying and cutting do nothing.

    Enter isn't used, so it presses the Dialog's default button.
    """

    def __init__(
        self,
        name: str,
        text: str = "",
        password: bool = False,
        max_length: int | None = None,
        echo_words: bool = False,
        on_change: Callable[[TextBox], None] | None = None,
        hint: str = "Type to enter text.",
        **traits: Any,
    ) -> None:
        """
        Make a text box, with the cursor at the end of any starting text.

        Args:
            name: What it's called, like "Name".
            text: The text it starts with.
            password: Whether to hide what's typed.
            max_length: The most characters it holds, or None for no
                limit.
            echo_words: Whether to also say each word when it ends.
            on_change: Called with the text box whenever its text changes.
            hint: How to use it, spoken after a pause.
            **traits: Any other AccessibleObject setting.

        Raises:
            ValueError: If max_length is below 1, or text is longer.
        """

        if max_length is not None and max_length < 1:
            raise ValueError(f"{name}: max_length must be at least 1")
        if max_length is not None and len(text) > max_length:
            raise ValueError(f"{name}: text is longer than max_length")
        role = "password edit box" if password else "edit box"
        super().__init__(name, role, hint, on_change, **traits)
        self.text = text
        self.password = password
        self.max_length = max_length
        self.echo_words = echo_words
        self.cursor = len(text)
        # Where a selection started, or None. The selection runs from
        # here to the cursor, in either direction.
        self.anchor: int | None = None

    @property
    def value(self) -> str:
        """The text in the box."""
        return self.text

    @property
    def descriptive_value(self) -> str:
        """
        The text, "blank" when it's empty, or for a password, how many
        characters it holds, like "eight characters".
        """

        if not self.text:
            return "blank"
        if self.password:
            return self._count(self.text)
        return self.text

    @property
    def selection(self) -> tuple[int, int] | None:
        """The (start, end) of the selected text, or None if there's none."""
        if self.anchor is None or self.anchor == self.cursor:
            return None
        return min(self.anchor, self.cursor), max(self.anchor, self.cursor)

    @property
    def selected_text(self) -> str:
        """The selected text, or empty text if nothing's selected."""
        if self.selection is None:
            return ""
        start, end = self.selection
        return self.text[start:end]

    @property
    def all_selected(self) -> bool:
        """True when every character is selected."""
        return bool(self.text) and self.selection == (0, len(self.text))

    def handle_key(self, event: KeyEvent) -> bool:
        """
        Type, delete, move, select or use the clipboard, as the class
        docstring lists.

        Args:
            event: The key pressed.

        Returns:
            True if the text box used the key.
        """

        if event.primary and event.key in ("a", "c", "x", "v"):
            if event.repeat:
                return True
            if event.key == "a":
                self.select_all()
            elif event.key == "c":
                self.copy()
            elif event.key == "x":
                self.cut()
            else:
                self.paste()
            return True
        target = self._move_target(event)
        if target is not None:
            if event.shift:
                self.select_to(target)
            elif event.key in ("left", "right") and event.word:
                self.move_to_word(target)
            else:
                self.move_cursor(target, by_one=event.key in ("left", "right"))
        elif event.key in ("up", "down"):
            self.anchor = None
            self.speak_value()
        elif event.key == "backspace":
            self.delete(before=True, by_word=event.word)
        elif event.key == "delete":
            self.delete(before=False, by_word=event.word)
        else:
            # Tests often press a letter without its text, so the key's
            # own name stands in.
            character = event.text or (event.key if len(event.key) == 1 else "")
            if event.key == "space":
                character = " "
            if (
                len(character) != 1
                or not character.isprintable()
                or event.control
                or event.command
            ):
                return False
            self.type_character(character, speak=not event.repeat)
        return True

    def _move_target(self, event: KeyEvent) -> int | None:
        """
        Where a moving key would put the cursor, or None if the key
        doesn't move it.

        Args:
            event: The key pressed.

        Returns:
            The new cursor position, which may be past either end when
            Left or Right has nowhere to go.
        """

        # Command plus Left or Right is Home or End on macOS. Elsewhere,
        # Control plus Left or Right moves by word instead.
        jump = event.key in ("left", "right") and event.command and IS_MAC
        # Shift plus Up or Down selects to the start or end, like macOS.
        if event.key == "home" or (jump and event.key == "left"):
            return 0
        if event.key == "end" or (jump and event.key == "right"):
            return len(self.text)
        if event.shift and event.key == "up":
            return 0
        if event.shift and event.key == "down":
            return len(self.text)
        if event.key not in ("left", "right"):
            return None
        forward = event.key == "right"
        if event.word:
            return self.word_after() if forward else self.word_before()
        if self.selection is not None and not event.shift:
            # A plain arrow drops a selection at its start or end.
            start, end = self.selection
            return end if forward else start
        return self.cursor + (1 if forward else -1)

    # ---------- typing ----------

    def type_character(self, character: str, speak: bool = True) -> None:
        """
        Add a character at the cursor, replacing any selection, and say
        it (or play the password tap).

        Args:
            character: The character typed.
            speak: Whether to say it, which held keys skip.
        """

        room = self._room()
        if room is not None and room < 1:
            self.app.sounds.play("ui.edge")
            return
        self._insert(character)
        if self.password:
            self.app.sounds.play("ui.text.password")
        else:
            sound = "ui.text.space" if character == " " else "ui.text.type"
            self.app.sounds.play(sound)
            if speak:
                self._echo(character)
        self._changed_text()

    def _echo(self, character: str) -> None:
        """
        Say a typed character, or with echo_words, the word it ended.

        Args:
            character: The character just typed.
        """

        if self.echo_words and character in WORD_ENDS:
            before = self.text[: self.cursor - 1]
            word = before.split(" ")[-1].rstrip(WORD_ENDS)
            if word:
                self.screen.speak(word)
                return
        self.screen.speak(spoken_character(character))

    def delete(self, before: bool, by_word: bool = False) -> None:
        """
        Delete the character before the cursor (Backspace) or at it
        (Delete), a word with by_word, or the selection if there is one,
        and say what went. Plays ui.edge when there's nothing to delete.

        Args:
            before: True for Backspace, False for Delete.
            by_word: Whether to delete back to the start of the word, or
                forward to the start of the next one.
        """

        had_selection = self.selection is not None
        if had_selection:
            start, end = self.selection
        elif by_word:
            start, end = (
                (self.word_before(), self.cursor)
                if before
                else (self.cursor, self.word_after())
            )
        else:
            start, end = (
                (self.cursor - 1, self.cursor)
                if before
                else (self.cursor, self.cursor + 1)
            )
        if start < 0 or end > len(self.text) or start == end:
            self.app.sounds.play("ui.edge")
            return
        gone = self.text[start:end]
        self.text = self.text[:start] + self.text[end:]
        self.cursor = start
        self.anchor = None
        self.app.sounds.play("ui.text.backspace")
        if had_selection and not self.text:
            self.screen.speak("Blank")
        elif not self.password:
            self.screen.speak(self._spoken(gone))
        self._changed_text()

    # ---------- moving ----------

    def move_cursor(self, index: int, by_one: bool = False) -> None:
        """
        Move the cursor, dropping any selection, and say the character
        it's on, "blank" at the end, or play the password tap.

        Args:
            index: Where to move, from 0 (before the first character) to
                the text's length (after the last).
            by_one: Whether this was one arrow press, which plays ui.edge
                when there's nowhere to go.
        """

        self.anchor = None
        if not 0 <= index <= len(self.text):
            if by_one:
                self.app.sounds.play("ui.edge")
            return
        self.cursor = index
        if self.password:
            self.app.sounds.play("ui.text.password")
        elif index == len(self.text):
            self.screen.speak("Blank")
        else:
            self.screen.speak(spoken_character(self.text[index]))

    def move_to_word(self, index: int) -> None:
        """
        Move the cursor to the start of a word, dropping any selection,
        and say the word, "blank" at the end, or play the password tap.
        Plays ui.edge when the cursor can't move.

        Args:
            index: Where the word starts, from word_before or word_after.
        """

        had_selection = self.selection is not None
        self.anchor = None
        if index == self.cursor and not had_selection:
            self.app.sounds.play("ui.edge")
            return
        self.cursor = index
        if self.password:
            self.app.sounds.play("ui.text.password")
        elif index == len(self.text):
            self.screen.speak("Blank")
        else:
            self.screen.speak(self.text[index:].split(" ")[0] or "space")

    def word_after(self) -> int:
        """
        Find the start of the next word, or the end of the text if
        there's no next word.

        Returns:
            The new cursor position.
        """

        index = self.cursor
        while index < len(self.text) and self.text[index] != " ":
            index += 1
        while index < len(self.text) and self.text[index] == " ":
            index += 1
        return index

    def word_before(self) -> int:
        """
        Find the start of the word the cursor is in, or of the word
        before if the cursor is already at a word's start.

        Returns:
            The new cursor position.
        """

        index = self.cursor
        while index > 0 and self.text[index - 1] == " ":
            index -= 1
        while index > 0 and self.text[index - 1] != " ":
            index -= 1
        return index

    # ---------- selecting ----------

    def select_to(self, index: int) -> None:
        """
        Move the cursor while keeping where the selection started, and
        say what was selected or unselected, like "c, selected". Plays
        ui.edge when the cursor can't move.

        Args:
            index: Where to move the cursor, which is kept within the text.
        """

        index = max(0, min(index, len(self.text)))
        if index == self.cursor:
            self.app.sounds.play("ui.edge")
            return
        if self.anchor is None:
            self.anchor = self.cursor
        old = self.cursor
        self.cursor = index
        before = old - self.anchor
        after = index - self.anchor
        if before * after < 0:
            # Swung past where it started, so say the whole new selection.
            said = f"{self._spoken(self.selected_text)}, selected"
        else:
            passed = self.text[min(old, index) : max(old, index)]
            growing = abs(after) > abs(before)
            said = f"{self._spoken(passed)}, {'selected' if growing else 'unselected'}"
        if self.password:
            self.app.sounds.play("ui.text.password")
        self.screen.speak(said)

    def select_all(self) -> None:
        """Select everything, saying what's selected."""
        if not self.text:
            self.screen.speak("Blank")
            return
        self.anchor = 0
        self.cursor = len(self.text)
        self.screen.speak(f"{self.descriptive_value}, selected")

    # ---------- the clipboard ----------

    def copy(self) -> None:
        """Copy the selected text. Passwords never copy."""
        if self.password or self.selection is None:
            self.app.sounds.play("ui.nothing")
            return
        self.app.copy_text(self.selected_text)
        self.screen.speak("Copied")

    def cut(self) -> None:
        """Copy the selected text, then delete it. Passwords never cut."""
        if self.password or self.selection is None:
            self.app.sounds.play("ui.nothing")
            return
        self.app.copy_text(self.selected_text)
        self._insert("")
        self.screen.speak("Cut")
        self._changed_text()

    def paste(self) -> None:
        """
        Paste the clipboard's first line at the cursor, replacing any
        selection, cut short at max_length.
        """

        lines = self.app.paste_text().splitlines()
        pasted = lines[0] if lines else ""
        room = self._room()
        if room is not None:
            pasted = pasted[:room]
        if not pasted:
            self.app.sounds.play("ui.nothing")
            return
        self._insert(pasted)
        self.screen.speak("Pasted" if self.password else pasted)
        self._changed_text()

    # ---------- helpers ----------

    def _insert(self, new: str) -> None:
        """
        Put new text in place of the selection, or at the cursor if
        nothing's selected, and leave the cursor after it. The caller
        tells on_change, once it's finished changing the text.

        Args:
            new: The text to put in, or empty text to just delete.
        """

        start, end = self.selection or (self.cursor, self.cursor)
        self.text = self.text[:start] + new + self.text[end:]
        self.cursor = start + len(new)
        self.anchor = None

    def _room(self) -> int | None:
        """
        How many more characters fit, counting the selection as room,
        since typing or pasting replaces it.

        Returns:
            The number of characters, or None when there's no limit.
        """

        if self.max_length is None:
            return None
        return self.max_length - len(self.text) + len(self.selected_text)

    def _count(self, text: str) -> str:
        """
        How many characters some text holds, like "eight characters".

        Args:
            text: The text to count.

        Returns:
            The count in words.
        """

        count = len(text)
        return f"{Number(count)} character{'' if count == 1 else 's'}"

    def _spoken(self, text: str) -> str:
        """
        Some text the way it should be said: one character by name, a
        count for a password, or the text itself.

        Args:
            text: The text to say.

        Returns:
            The words to speak.
        """

        if self.password:
            return self._count(text)
        if len(text) == 1:
            return spoken_character(text)
        return text

    def _changed_text(self) -> None:
        """Tell on_change the text changed, if there's an on_change."""
        if self.on_change is not None:
            self.on_change(self)
