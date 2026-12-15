"""
SettingsDialog: the one settings dialog every game gets, showing the
game's own settings first and then Soundstage's.

Games don't build it. They list their settings when making the App (see
settings.py), and the player opens the dialog with Settings in the main
menu or pause menu, or with Command plus Comma (Control plus Comma on
Windows and Linux) from anywhere. App.open_settings opens it too.

Each setting becomes a control: a BoolSetting a Checkbox, a
SliderSetting a Slider and a ListSetting a ComboBox. Settings are sorted
into groups by their group, and a game's settings without one go in a
group named after the game.

Changes are heard right away: every move of a control changes its
setting, which calls the setting's on_change. OK saves both settings
files and says "Settings saved". Cancel or Escape puts every setting back
the way it was when the dialog opened.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .controls import Checkbox, ComboBox, Control, Group, Slider
from .dialog import Dialog
from .screens import joined
from .settings import BoolSetting, ListSetting, Setting, Settings, SliderSetting

if TYPE_CHECKING:
    from collections.abc import Iterable


def control_for(setting: Setting) -> Control:
    """
    Make the control that changes a setting, already showing its value.
    The setting's hint comes first, then how to use the control.

    Args:
        setting: The setting.

    Returns:
        A Checkbox, Slider or ComboBox that changes the setting.

    Raises:
        TypeError: If the setting isn't a BoolSetting, SliderSetting or
            ListSetting.
    """

    control: Control
    if isinstance(setting, BoolSetting):
        control = Checkbox(
            setting.name,
            checked=setting.value,
            on_change=lambda box: setting.set_value(box.value),
        )
    elif isinstance(setting, SliderSetting):
        control = Slider(
            setting.name,
            setting.minimum,
            setting.maximum,
            setting.step,
            value=setting.value,
            show_value=setting.show_value,
            on_change=lambda slider: setting.set_value(slider.value),
        )
    elif isinstance(setting, ListSetting):
        control = ComboBox(
            setting.name,
            setting.labels,
            selected=setting.index,
            on_change=lambda box: setting.set_value(setting.options[box.selected]),
        )
    else:
        raise TypeError(f"the settings dialog can't show a {type(setting).__name__}")
    control.hint = joined(setting.hint, control.hint)
    return control


class SettingsDialog(Dialog):
    """
    The settings dialog, spoken like "Settings dialog. Cave Run group.
    Difficulty. Combo box. Normal. One of ten". See the top of this file.
    """

    def __init__(
        self,
        game_title: str,
        game_settings: Settings,
        soundstage_settings: Settings,
    ) -> None:
        """
        Make the settings dialog, with a control for every setting.

        Args:
            game_title: The game's name, which names the group holding
                its settings that don't have a group of their own.
            game_settings: The game's own settings, shown first.
            soundstage_settings: Soundstage's settings, shown after.
        """

        super().__init__(
            "Settings",
            hint="Changes are heard right away. OK saves them and Cancel undoes them.",
            on_ok=self.save,
            on_cancel=self.undo,
        )
        self.game_settings = game_settings
        self.soundstage_settings = soundstage_settings
        # What every setting was when the dialog opened, for Cancel.
        self._before = [
            (settings, settings.to_dict())
            for settings in (game_settings, soundstage_settings)
        ]
        self._add_groups(game_settings, game_title)
        self._add_groups(soundstage_settings, "Soundstage")

    def _add_groups(self, settings: Iterable[Setting], fallback: str) -> None:
        """
        Add a Group for each group name, in the order the names first
        appear, holding a control for each of its settings.

        Args:
            settings: The settings to add.
            fallback: The group for settings that don't name one.
        """

        groups: dict[str, Group] = {}
        for setting in settings:
            name = setting.group or fallback
            if name not in groups:
                groups[name] = Group(name)
                self.add(groups[name])
            groups[name].add(control_for(setting))

    def save(self, values: dict[str, Any]) -> str:
        """
        Save both settings files, for the OK button.

        Args:
            values: Every control's value, which isn't needed, since
                each control already changed its setting.

        Returns:
            "Settings saved", or a warning if a file couldn't be written.
        """

        try:
            self.game_settings.save()
            self.soundstage_settings.save()
        except OSError:
            return "Settings couldn't be saved"
        return "Settings saved"

    def undo(self, values: dict[str, Any]) -> None:
        """
        Put every setting back the way it was when the dialog opened,
        for the Cancel button and Escape.

        Args:
            values: Every control's value, which isn't needed.
        """

        for settings, before in self._before:
            settings.restore(before)
