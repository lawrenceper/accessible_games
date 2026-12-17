"""
Soundstage's own settings, shared by every game built on the framework.

They live in settings.json in the .soundstage folder in the player's
home folder, so a player sets them once for every game. The App loads
them at startup and makes each change heard right away (see
App._apply_setting). The settings dialog shows them after the game's own
settings, in the Speech, Audio, Menus and dialogs, and Captions groups.

Mute, text-only mode and the sound theme aren't here yet.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .footstep_sounds import FOOTSTEPS_DEFAULT_VOLUME
from .number import Number
from .reverb_loader import DEFAULT_MODE, MODES
from .settings import BoolSetting, ListSetting, Setting, Settings, SliderSetting
from .speech import (
    DEFAULT_PITCH,
    DEFAULT_RATE,
    DEFAULT_VOLUME,
    HIGHEST_PITCH,
    LOWEST_PITCH,
)
from .voices import SYSTEM_VOICE

# The settings' names, which are also their keys in settings.json.
SPEECH_RATE = "Speech rate"
SPEECH_VOLUME = "Speech volume"
VOICE = "Voice"
PITCH = "Pitch"
USE_SCREEN_READER = "Use screen reader"
EFFECTS_VOLUME = "Effects volume"
FOOTSTEPS_VOLUME = "Footsteps volume"
AMBIENCE_VOLUME = "Ambience volume"
MUSIC_VOLUME = "Music volume"
INTERFACE_VOLUME = "Interface volume"
MONO_ASSIST = "Mono assist"
MONO_ASSIST_WARNING = "Mono assist warning"
WRAP_SOUND = "Wrap sound"
CONTROL_HINTS = "Control hints"
HINT_DELAY = "Hint delay"
CAPTION_VIEW = "Caption view"
SOUND_CAPTIONS = "Sound captions"
REVERB = "Reverb"
REVERB_VOLUME = "Reverb volume"

# Which mixer bus each volume setting turns up and down.
VOLUME_BUSES = {
    EFFECTS_VOLUME: "effects",
    FOOTSTEPS_VOLUME: "footsteps",
    AMBIENCE_VOLUME: "ambience",
    MUSIC_VOLUME: "music",
    INTERFACE_VOLUME: "ui",
}

# Seconds a control hint can wait. 0.8 was the wait before the setting.
HINT_DELAYS = [0.5, 0.8, 1, 1.5, 2, 3]
DEFAULT_HINT_DELAY = 0.8


class VoiceSetting(Setting):
    """
    The setting that remembers the player's voice, by its id.

    Any voice id is allowed, since the voices aren't known until speech
    starts. A voice the computer doesn't have plays as the computer's
    own voice. The settings dialog shows it as two combo boxes, Voice
    language and Voice.
    """

    def __init__(self, name: str, hint: str = "", group: str = "") -> None:
        """
        Make the voice setting, starting at the computer's own voice.

        Args:
            name: The setting's name.
            hint: What the setting does.
            group: The group it's shown in.
        """

        super().__init__(name, SYSTEM_VOICE, hint, group)

    def is_valid(self, value: Any) -> bool:
        """
        Check that value could be a voice id.

        Args:
            value: The value to check.

        Returns:
            True for any text that isn't empty.
        """

        return isinstance(value, str) and bool(value.strip())


def seconds_label(seconds: float) -> str:
    """
    Say a number of seconds in words.

    Args:
        seconds: How many seconds.

    Returns:
        Words like "one second" or "zero point five seconds".
    """

    unit = "second" if seconds == 1 else "seconds"
    return f"{Number(seconds)} {unit}"


def pitch_label(semitones: float) -> str:
    """
    Say a pitch in words.

    Args:
        semitones: How many semitones above (or below, when negative)
            the voice's own pitch.

    Returns:
        "Normal", or words like "two semitones higher" or "one semitone
        lower".
    """

    if semitones == 0:
        return "Normal"
    steps = abs(semitones)
    unit = "semitone" if steps == 1 else "semitones"
    direction = "higher" if semitones > 0 else "lower"
    return f"{Number(steps)} {unit} {direction}"


def soundstage_settings(path: str | Path | None = None) -> Settings:
    """
    Make Soundstage's own settings, all at their defaults.

    Args:
        path: The settings.json file they save to and load from, or
            None for no file.

    Returns:
        The settings, in the order the settings dialog shows them.
    """

    speech = "Speech"
    audio = "Audio"
    menus = "Menus and dialogs"
    captions = "Captions"
    volumes = [
        SliderSetting(
            name,
            0,
            100,
            10,
            default=100,
            scale=100,
            hint=f"How loud {bus_words} sounds are.",
            group=audio,
        )
        for name, bus_words in (
            (EFFECTS_VOLUME, "the game's effect"),
            (AMBIENCE_VOLUME, "background and ambience"),
            (MUSIC_VOLUME, "music"),
            (INTERFACE_VOLUME, "menu and dialog"),
        )
    ]
    # Footsteps come right after effects. 70 percent is how they always
    # sounded, and turning them down helps other sounds stand out.
    volumes.insert(
        1,
        SliderSetting(
            FOOTSTEPS_VOLUME,
            0,
            100,
            10,
            default=round(FOOTSTEPS_DEFAULT_VOLUME * 100),
            scale=100,
            hint=(
                "How loud your own footsteps are. Turn them down to hear "
                "other sounds more clearly."
            ),
            group=audio,
        ),
    )
    voice_settings = [
        # Off by default, so the game sounds the same everywhere until
        # the player asks for their screen reader.
        BoolSetting(
            USE_SCREEN_READER,
            default=False,
            hint=(
                "Talks through your running screen reader, with its own "
                "voice and speed. Speech rate, volume, pitch and voice then "
                "only change the game's own voice."
            ),
            group=speech,
        ),
        SliderSetting(
            SPEECH_RATE,
            0,
            100,
            5,
            default=DEFAULT_RATE,
            hint=(
                "How fast the game talks. Fifty percent is your computer's usual speed."
            ),
            group=speech,
        ),
        # Never below ten percent, so speech can't go silent and leave
        # the player unable to hear the dialog to fix it.
        SliderSetting(
            SPEECH_VOLUME,
            10,
            100,
            10,
            default=DEFAULT_VOLUME,
            unit="percent",
            hint="How loud the game talks.",
            group=speech,
        ),
        # Hidden in the settings dialog when the computer's speech can't
        # change pitch, like on Windows.
        SliderSetting(
            PITCH,
            LOWEST_PITCH,
            HIGHEST_PITCH,
            1,
            default=DEFAULT_PITCH,
            describe=pitch_label,
            hint=(
                "How high or low the voice is, a semitone a press. Some "
                "voices stop changing before the ends."
            ),
            group=speech,
        ),
        VoiceSetting(
            VOICE,
            hint="Which voice the game talks with.",
            group=speech,
        ),
    ]
    return Settings(
        [
            *voice_settings,
            *volumes,
            ListSetting(
                MONO_ASSIST,
                ["off", "even", "depth"],
                labels=["Off", "Even", "Depth"],
                hint=(
                    "Plays every sound in both ears, for one ear, hearing "
                    "loss or one speaker. Even keeps every sound the same "
                    "loudness. Depth keeps a little of where sounds are."
                ),
                group=audio,
            ),
            ListSetting(
                MONO_ASSIST_WARNING,
                ["slow", "medium", "fast"],
                default="medium",
                labels=["Slow", "Medium", "Fast"],
                hint=(
                    "How early mono assist tells you about things coming up. "
                    "Slow warns earliest, fast warns latest."
                ),
                group=audio,
            ),
            ListSetting(
                REVERB,
                list(MODES),
                default=DEFAULT_MODE,
                labels=["Ambience only", "Ambience and game sounds", "Off"],
                hint=(
                    "How indoor places echo. Ambience only echoes the "
                    "background sounds, like a door down the hall. Ambience "
                    "and game sounds also echoes your footsteps and the "
                    "game's effects. Off turns echoes off."
                ),
                group=audio,
            ),
            # The slider speaks the percentage of its range, so fifty
            # percent is the usual echo and a hundred doubles it.
            SliderSetting(
                REVERB_VOLUME,
                0,
                100,
                10,
                default=50,
                scale=50,
                hint=(
                    "How loud echoes are indoors. Fifty percent is the usual "
                    "echo, a hundred percent doubles it, and zero turns echoes "
                    "off without turning off the Reverb setting."
                ),
                group=audio,
            ),
            BoolSetting(
                WRAP_SOUND,
                default=True,
                hint="Plays a sound when a menu or dialog wraps to the other end.",
                group=menus,
            ),
            BoolSetting(
                CONTROL_HINTS,
                default=True,
                hint="Speaks how to use each item after a pause.",
                group=menus,
            ),
            ListSetting(
                HINT_DELAY,
                HINT_DELAYS,
                default=DEFAULT_HINT_DELAY,
                labels=[seconds_label(seconds) for seconds in HINT_DELAYS],
                hint="How long to wait before speaking a hint.",
                group=menus,
            ),
            BoolSetting(
                CAPTION_VIEW,
                hint=(
                    "Shows what's spoken in large text in the game window, "
                    "for sighted helpers and players who read."
                ),
                group=captions,
            ),
            BoolSetting(
                SOUND_CAPTIONS,
                default=True,
                hint="Describes sounds in the caption view, like closed captions.",
                group=captions,
            ),
        ],
        path,
    )
