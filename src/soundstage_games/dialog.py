"""
Dialog: a screen holding controls, like a settings form.

A Dialog's children are its controls (see controls.py), in Tab order.
Dialogs never block: each Button has its own function, which gets every
value in the Dialog by name when the player presses it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from .accessible_object import AccessibleObject, FocusHints
from .controls import Button, Control, Group, focusable, groups_of
from .screens import Screen, joined

if TYPE_CHECKING:
    from .app import Timer
    from .keys import KeyEvent


class Dialog(FocusHints, Screen, AccessibleObject):
    """
    A screen of controls that the player moves between with Tab.

    Keys:
        Tab and Shift Tab  the next or previous control, wrapping around
        Enter              the focused control if it uses Enter, like a
                           Button, or else the default button
        Escape             close, saying "Dialog closed", and press the
                           cancel button if there is one (a Dialog at
                           the bottom of the stack ignores it)

    Groups (see controls.Group) sort controls into named sections. Tab
    goes through every control inside them in order, and moving into a
    Group says its name first, like "Audio group. Volume. Slider".

    Every other key goes to the focused control. Opening plays
    ui.dialog.open and says "{title} dialog", the message if there is
    one, and the first control. Each control's hint comes after a pause,
    like in a menu. Holding Tab moves quietly and speaks the control the
    player lands on when they let go.

    A Button that closes the Dialog does it quietly before its function
    runs, so whatever the function opens speaks next. If it opens
    nothing, the screen underneath is announced as usual, after any text
    the function returns, like "Settings saved".

    Every Dialog comes with an OK button (the default, so Enter presses
    it from other controls) and a Cancel button (pressed by Escape),
    which always stay last in the Tab order, whatever is added after
    them. on_ok and on_cancel are their functions. Either can be left
    out: a Yes or No question passes ok=False and adds its own Yes
    button. Enter presses the game's own default button if it added
    one, and the built-in OK otherwise.
    """

    def __init__(
        self,
        title: str,
        message: str = "",
        hint: str = "",
        on_ok: Callable[[dict[str, Any]], str | None] | None = None,
        on_cancel: Callable[[dict[str, Any]], str | None] | None = None,
        ok: bool = True,
        cancel: bool = True,
    ) -> None:
        """
        Make a dialog holding just its built-in OK and Cancel buttons.

        Args:
            title: The dialog's name, spoken as "{title} dialog".
            message: Something to say after the title when it opens,
                like "Roll the dice?", or empty text for nothing.
            hint: How to use the dialog, for F1 later.
            on_ok: Called with every value when OK is pressed, or None
                to just close. It may return text to say before the
                screen underneath, like "Settings saved".
            on_cancel: Called with every value when Cancel or Escape is
                pressed, or None to just close.
            ok: Whether to add the built-in OK button.
            cancel: Whether to add the built-in Cancel button.
        """

        Screen.__init__(self, title)
        AccessibleObject.__init__(self, title, "dialog", hint=hint)
        self.message = message
        self.index = 0
        self._hint_timer: Timer | None = None
        self._just_opened = False
        self._landed_silently = False
        # The control spoken last, so moving into a Group can say its name.
        self._last_spoken: Control | None = None
        self.ok_button: Button | None = None
        self.cancel_button: Button | None = None
        if ok:
            self.ok_button = self.add_child(Button("OK", on_ok, default=True))
        if cancel:
            self.cancel_button = self.add_child(
                Button("Cancel", on_cancel, cancel=True)
            )

    # ---------- building ----------

    def add(self, control: Control | Group) -> Control | Group:
        """
        Add a control or a Group to the end of the Tab order, just before
        the OK and Cancel buttons, and return it.

        Args:
            control: The control or Group to add.

        Returns:
            The same control, so it can be made and added in one line.

        Raises:
            TypeError: If control isn't a Control or a Group.
        """

        if not isinstance(control, (Control, Group)):
            raise TypeError(
                f"a Dialog holds controls and groups, not {type(control).__name__}"
            )
        # Take OK and Cancel off the end and put them back after the new
        # control, so they're always last.
        standard = [b for b in (self.ok_button, self.cancel_button) if b is not None]
        for button in standard:
            self.remove_child(button)
        self.add_child(control)
        for button in standard:
            self.add_child(button)
        return control

    @property
    def controls(self) -> tuple[Control, ...]:
        """Every control in Tab order, including the ones inside groups."""
        return tuple(focusable(self))

    @property
    def focused(self) -> Control | None:
        """The control the player is on, or None if there are none."""
        controls = self.controls
        if not controls:
            return None
        return controls[self.index]

    @property
    def focus_name(self) -> str:
        """The focused control's name, for the caption view's header."""
        control = self.focused
        return control.name if control is not None else ""

    @property
    def values(self) -> dict[str, Any]:
        """Every control's value by name, leaving out buttons."""
        return {
            control.name: control.value
            for control in self.controls
            if not isinstance(control, Button)
        }

    # ---------- the screen stack ----------

    def on_pushed(self) -> None:
        """Start on the first control and play the opening sound."""
        self.index = 0
        self._just_opened = True
        self._last_spoken = None
        self.app.sounds.play("ui.dialog.open")

    def on_popped(self) -> None:
        """Drop any waiting hint, since the dialog closed."""
        self._cancel_hint()

    def announce(self, prefix: str = "") -> None:
        """
        Say "{title} dialog", the message and the first control when it
        opens, and just the focused control when the player comes back.

        Args:
            prefix: Something to say first, or empty text for nothing.
        """

        if self._just_opened:
            opening = (f"{self.title} dialog", self.message)
        else:
            opening = ()
        coming_back = not self._just_opened
        self._just_opened = False
        self._landed_silently = False
        if coming_back:
            # The player was here a moment ago, so groups aren't news.
            self._last_spoken = self.focused
        control = self._describe(self.focused) if self.focused else ""
        self.speak(joined(prefix, *opening, control))
        self._start_hint()

    # ---------- keys ----------

    def handle_key(self, event: KeyEvent) -> bool:
        """
        Move focus, press buttons or close, as the class docstring lists,
        and pass everything else to the focused control.

        Args:
            event: The key pressed.

        Returns:
            True if the dialog or a control used the key.
        """

        if event.is_modifier:
            return False
        # Any key means the player has moved on, so a waiting hint is dropped.
        self._cancel_hint()

        if event.key == "tab" and self.controls:
            step = -1 if event.shift else 1
            self.move_to(self.index + step, speak=not event.repeat)
            return True
        if self.focused is not None and self.focused.handle_key(event):
            return True
        if event.repeat:
            return False
        if event.key == "enter":
            default = self._button(default=True)
            if default is not None:
                self.press(default)
            else:
                self.app.sounds.play("ui.nothing")
            return True
        if event.key == "escape":
            return self.close()
        return False

    def key_released(self, key: str) -> None:
        """
        Speak what a held key landed on: the control after holding Tab,
        or the control's new value after holding an arrow.

        Args:
            key: The name of the key that came up.
        """

        if self._landed_silently:
            self._landed_silently = False
            self.speak(self._describe(self.focused))
            self._start_hint()
        elif self.focused is not None:
            self.focused.key_released(key)

    # ---------- actions ----------

    def move_to(self, index: int, speak: bool = True) -> None:
        """
        Focus the control at index, wrapping past either end. Plays
        ui.focus.move, or ui.menu.wrap when it wraps and the Wrap sound
        setting is on.

        Args:
            index: The control to focus, counting from 0.
            speak: Whether to speak it now, or when the held key comes up.
        """

        wrapped = index % len(self.controls)
        self.index = wrapped
        self.app.sounds.play(self.app.move_sound(wrapped != index, "ui.focus.move"))
        if speak:
            self._landed_silently = False
            self.speak(self._describe(self.focused))
            self._start_hint()
        else:
            self._landed_silently = True

    def focus(self, control: Control) -> None:
        """
        Put focus on a control without a sound or speech, for a game
        that wants a dialog to open somewhere other than the top. Call
        it after the dialog is pushed.

        Args:
            control: One of this dialog's controls.

        Raises:
            ValueError: If control isn't in this dialog.
        """

        if control not in self.controls:
            raise ValueError(f"{control.name} isn't in {self.title}")
        self.index = self.controls.index(control)
        self._last_spoken = control

    def _describe(self, control: Control) -> str:
        """
        What to say about a control the player just landed on: the name
        of each Group they've just moved into, outermost first, then the
        control, like "Audio group. Volume. Slider. Seventy percent. One
        of two".

        Args:
            control: The control landed on.

        Returns:
            The text to speak.
        """

        before = groups_of(self._last_spoken) if self._last_spoken else []
        entered = [group for group in groups_of(control) if group not in before]
        self._last_spoken = control
        names = [f"{group.name} group" for group in entered]
        return joined(*names, control.spoken_description)

    def press(self, button: Button) -> None:
        """
        Press a button: close quietly first if it closes the dialog, then
        call its function with every value. The cancel button says
        "Dialog closed" first, the same as Escape.

        Args:
            button: The button pressed.
        """

        if button.closes:
            # Cancel does what Escape does, so it sounds the same.
            self._close_then(button, "Dialog closed" if button.cancel else "")
            return
        self.app.sounds.play("ui.button.press")
        if button.on_press is not None:
            button.on_press(self.values)

    def close(self) -> bool:
        """
        Close with Escape: play ui.dialog.close, call the cancel button's
        function if there is one, and say "Dialog closed" with the screen
        underneath. A dialog at the bottom of the stack never closes this
        way, so a game can't be quit by accident.

        Returns:
            True if the dialog closed.
        """

        if len(self.app.screens) < 2:
            return False
        self._close_then(self._button(cancel=True), "Dialog closed")
        return True

    def _close_then(self, button: Button | None, prefix: str = "") -> None:
        """
        Close the dialog quietly, call the button's function, then say
        where the player is, unless the function opened or closed a
        screen, which speaks for itself. Text the function returns is
        said first, after prefix, like "Saved. Main. Play. Menu item".

        Args:
            button: The button whose function to call, or None.
            prefix: Something to say before everything else, like
                "Dialog closed", or empty text for nothing.
        """

        values = self.values
        self.app.sounds.play("ui.dialog.close")
        self.app.pop_through(self, announce=False)
        underneath = self.app.top
        depth = len(self.app.screens)
        said = None
        if button is not None and button.on_press is not None:
            said = button.on_press(values)
        if (
            underneath is not None
            and self.app.top is underneath
            and len(self.app.screens) == depth
        ):
            underneath.announce(joined(prefix, said or ""))

    def _button(self, default: bool = False, cancel: bool = False) -> Button | None:
        """
        Find the default or cancel button.

        Args:
            default: Look for the default button.
            cancel: Look for the cancel button.

        Returns:
            The first matching button, or None.
        """

        # The game's own buttons come first, so the built-in OK and Cancel
        # are only used when the game didn't add one of its own.
        built_in = (self.ok_button, self.cancel_button)
        buttons = [c for c in self.controls if isinstance(c, Button)]
        buttons.sort(key=lambda button: button in built_in)
        for button in buttons:
            if (default and button.default) or (cancel and button.cancel):
                return button
        return None
