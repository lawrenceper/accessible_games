"""
Mono assist's built-in sounds: the front sonar ping and the five
into-view chimes, one for each priority.

The sonar is a soft sine ping, like a gentle submarine sonar. Mono
assist plays it faster the closer something is to dead ahead, and
louder the closer it gets, so its pitch never changes.

The chimes are bells. Priority 1 and 2 are low and quiet, so a field
full of power-ups never turns into wind chimes. Priority 3, 4 and 5 are
clearly louder, and each one is higher than the last, so priority 5
stands out most. Every chime fades in over a few milliseconds, so even
the loudest grabs attention without a startling click.

The App registers them all as built-ins on the effects bus, so a game
can swap in its own by registering sounds with the same names. A game
that replaces the chimes should replace all five and keep the same
pattern. They have no captions, since the spoken callouts are already
captioned.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from .number import Number
from .synth import Synth

if TYPE_CHECKING:
    from .sounds import SoundRegistry

SONAR = "mono.sonar"

# The sonar's pitch, in hertz, and how long one ping rings.
SONAR_PITCH = 1100.0
SONAR_LENGTH = 0.09

# Each priority's chime: (pitch in hertz, how loud it peaks). 1 and 2
# are low and quiet, then 3, 4 and 5 climb a C major chord, louder each
# step.
CHIMES = {
    1: (261.63, 0.18),
    2: (329.63, 0.22),
    3: (523.25, 0.45),
    4: (659.25, 0.55),
    5: (783.99, 0.65),
}

# How long a chime takes to fade in, and how long it rings, in seconds.
# Half a second rang on too long, so it's a quick ding now.
CHIME_ATTACK = 0.008
CHIME_LENGTH = 0.25


def chime_name(priority: int) -> str:
    """
    The registered name of one priority's chime.

    Args:
        priority: From 1 to 5.

    Returns:
        The name, like "mono.chime.5".
    """

    return f"mono.chime.{priority}"


def sonar(synth: Synth, seed: int) -> np.ndarray:
    """
    One soft sonar ping: a sine with a whisper of its octave, a gentle
    start and a quick fade.

    Args:
        synth: The Synth.
        seed: Not used, since every ping is the same.

    Returns:
        The wave.
    """

    tone = synth.tone(SONAR_PITCH, SONAR_LENGTH, harmonics=[0.12])
    wave = tone * synth.envelope(SONAR_LENGTH, decay=35, attack=0.004)
    return synth.finish(wave, 0.5)


def chime(synth: Synth, priority: int) -> np.ndarray:
    """
    One priority's into-view chime: a short bell with a soft attack.

    Args:
        synth: The Synth.
        priority: From 1 to 5.

    Returns:
        The wave.
    """

    pitch, level = CHIMES[priority]
    length = CHIME_LENGTH
    bell = synth.tone(pitch, length) * synth.envelope(length, 18, CHIME_ATTACK)
    overtone = synth.tone(pitch * 2.76, length) * synth.envelope(
        length, 36, CHIME_ATTACK
    )
    return synth.finish(bell + 0.25 * overtone, level)


def register_mono_sounds(sounds: SoundRegistry) -> None:
    """
    Register the sonar and the five chimes as built-ins.

    Args:
        sounds: The game's sound registry.
    """

    sounds.register(
        SONAR,
        sonar,
        description=(
            "Mono assist's sonar. It pings faster as something in front "
            "of you gets closer to dead ahead, and louder as it gets nearer."
        ),
        bus="effects",
        reverb=False,
        builtin=True,
        positional=False,
    )
    for priority in CHIMES:
        sounds.register(
            chime_name(priority),
            lambda synth, seed, priority=priority: chime(synth, priority),
            description=(
                f"Mono assist's chime when a priority {Number(priority)} thing "
                "comes into view."
            ),
            bus="effects",
            reverb=False,
            builtin=True,
            positional=False,
        )
