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

Settings named in hidden are left out, like Pitch when the computer's
speech can't change it.

The Voice setting is shown as two combo boxes, Voice language and Voice,
followed by a Test system voice button, which always uses the game's
own voice. Use screen reader is followed by a Test screen reader button,
so the player can hear their screen reader works before checking it. Moving through Voice language switches
to a voice in that language right away (see VoiceCatalog.pick_for) and
fills the Voice combo box with that language's voices, so each language
is spoken in its own voice.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .controls import Button, Checkbox, ComboBox, Control, Group, Slider
from .dialog import Dialog
from .screens import joined
from .settings import BoolSetting, ListSetting, Setting, Settings, SliderSetting
from .soundstage_settings import USE_SCREEN_READER, VoiceSetting
from .voices import VoiceCatalog

# What the Test system voice button says.
VOICE_SAMPLE = (
    "This is how your games will sound. The quick brown fox jumps over the lazy dog."
)
# What the Test screen reader button says.
SCREEN_READER_SAMPLE = (
    "This is your screen reader. Check Use screen reader to have the game "
    "talk through it."
)
VOICE_LANGUAGE = "Voice language"
TEST_VOICE = "Test system voice"
TEST_SCREEN_READER = "Test screen reader"

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable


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
            unit=setting.unit,
            describe=setting.describe,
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
        voices: VoiceCatalog | None = None,
        hidden: Collection[str] = (),
    ) -> None:
        """
        Make the settings dialog, with a control for every setting.

        Args:
            game_title: The game's name, which names the group holding
                its settings that don't have a group of their own.
            game_settings: The game's own settings, shown first.
            soundstage_settings: Soundstage's settings, shown after.
            voices: The computer's voices, for the Voice setting, or
                None to offer only the computer's own voice.
            hidden: Names of settings to leave out, like Pitch when the
                computer's speech can't change it.
        """

        super().__init__(
            "Settings",
            hint="Changes are heard right away. OK saves them and Cancel undoes them.",
            on_ok=self.save,
            on_cancel=self.undo,
        )
        self.game_settings = game_settings
        self.soundstage_settings = soundstage_settings
        self.voices = voices or VoiceCatalog([])
        self.hidden = set(hidden)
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
            if setting.name in self.hidden:
                continue
            name = setting.group or fallback
            if name not in groups:
                groups[name] = Group(name)
                self.add(groups[name])
            if isinstance(setting, VoiceSetting):
                for control in self._voice_controls(setting):
                    groups[name].add(control)
            else:
                groups[name].add(control_for(setting))
            if setting.name == USE_SCREEN_READER:
                groups[name].add(self._screen_reader_test())

    def _screen_reader_test(self) -> Button:
        """
        Make the Test screen reader button.

        Returns:
            The button.
        """

        return Button(
            TEST_SCREEN_READER,
            on_press=lambda values: self.app.speaker.test_screen_reader(
                SCREEN_READER_SAMPLE
            ),
            closes=False,
            hint=(
                "Reads a sample sentence through your screen reader, so you "
                "can hear it works before checking Use screen reader."
            ),
        )

    def _voice_controls(self, setting: VoiceSetting) -> list[Control]:
        """
        Make the Voice language and Voice combo boxes and the Test system
        voice button, which together change the Voice setting.

        Args:
            setting: The Voice setting.

        Returns:
            The two combo boxes and the button, in Tab order.
        """

        catalog = self.voices
        language = catalog.language_of(setting.value)
        voice_ids = catalog.choices(language)

        def voice_index(voice_id: str) -> int:
            """
            Find a voice in the Voice combo box.

            Args:
                voice_id: The voice's id.

            Returns:
                Where it is, or 0 (the first voice) if it isn't there.
            """

            return voice_ids.index(voice_id) if voice_id in voice_ids else 0

        def language_changed(box: ComboBox) -> None:
            """
            Switch to a voice in the new language and list its voices.

            Args:
                box: The Voice language combo box.
            """

            nonlocal voice_ids
            code = catalog.languages[box.selected]
            voice_ids = catalog.choices(code)
            setting.set_value(catalog.pick_for(code))
            voice_box.set_options(
                [catalog.voice_label(voice_id) for voice_id in voice_ids],
                voice_index(setting.value),
            )

        def voice_changed(box: ComboBox) -> None:
            """
            Switch to the voice picked.

            Args:
                box: The Voice combo box.
            """

            setting.set_value(voice_ids[box.selected])

        language_box = ComboBox(
            VOICE_LANGUAGE,
            [catalog.language_label(code) for code in catalog.languages],
            selected=catalog.languages.index(language),
            on_change=language_changed,
        )
        language_box.hint = joined(
            "Which language's voices to choose from. Each one switches to a "
            "voice that speaks it.",
            language_box.hint,
        )
        voice_box = ComboBox(
            setting.name,
            [catalog.voice_label(voice_id) for voice_id in voice_ids],
            selected=voice_index(setting.value),
            on_change=voice_changed,
        )
        voice_box.hint = joined(setting.hint, voice_box.hint)
        test = Button(
            TEST_VOICE,
            on_press=lambda values: self.app.speaker.test_own_voice(VOICE_SAMPLE),
            closes=False,
            hint=(
                "Reads a sample sentence with the game's own voice, rate, "
                "volume and pitch, even while your screen reader is used."
            ),
        )
        return [language_box, voice_box, test]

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
