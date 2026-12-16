"""
Positional audio: sounds that come from a place in the game world.

Picture the player standing on a big flat map. x grows to the east (to
the right on a map) and y grows to the north (up on a map). The player
is the Listener: they stand at some x and y and face a compass
direction, 0 for north, 90 for east, 180 for south and 270 for west.

A sound placed somewhere on that map is worked out from where it is
compared with the listener, the same way your ears do it:

    Left and right become stereo pan. Straight ahead is centre, and
    straight out to one side is fully in that ear.

    Distance becomes volume. Close sounds are loud, and sounds fade out
    completely at the hearing distance.

    Front and back become brightness. A sound in front is clear, and a
    sound behind the player is muffled and a little quieter, because
    in real life your head shadows the high frequencies of anything
    behind you. Both copies of the sound play at once and fade into
    each other, so a sound walking around you gets duller smoothly as
    it passes your shoulder.

Games don't work out pan numbers themselves. A GameArea has a listener
and a play_at method, and moves every positional sound along each
frame. The maths is borrowed from the earlier running game.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .mixer import DEFAULT_GLIDE, ECHO_LEAN

if TYPE_CHECKING:
    from .mixer import Handle
    from .mono_assist import NamedSource

# How far away a sound can be heard, in the game's own distance units
# (squares, metres, whatever the game uses), unless the game says.
DEFAULT_HEARING_DISTANCE = 20.0

# How loud a sound directly behind the player is, next to the same
# sound in front. From the running game.
BEHIND_VOLUME = 0.45

# The quietest a sound gets while it's still inside the hearing
# distance, so far-off things stay audible until they fade out.
FAR_VOLUME = 0.12


@dataclass(frozen=True)
class Placement:
    """
    How a sound at one spot should play for the listener.

    pan is -1 for left to 1 for right. volume is 0 to 1. behind is 0 for
    in front or beside the listener, rising to 1 for directly behind,
    and says how much of the muffled copy to play.
    """

    pan: float
    volume: float
    behind: float


class Listener:
    """
    The player's ears: where they stand and which way they face.

    facing is a compass direction in degrees: 0 is north (y growing), 90
    is east (x growing), 180 is south and 270 is west.
    """

    def __init__(self, x: float = 0.0, y: float = 0.0, facing: float = 0.0) -> None:
        """
        Put the listener somewhere.

        Args:
            x: How far east they stand.
            y: How far north they stand.
            facing: The compass direction they face, in degrees.
        """

        self.x = x
        self.y = y
        self.facing = facing % 360

    def move_to(self, x: float, y: float) -> None:
        """
        Stand somewhere else, still facing the same way.

        Args:
            x: How far east.
            y: How far north.
        """

        self.x, self.y = x, y

    def turn(self, degrees: float) -> None:
        """
        Turn on the spot. Positive turns right (clockwise), negative
        turns left.

        Args:
            degrees: How far to turn.
        """

        self.facing = (self.facing + degrees) % 360

    def relative(self, x: float, y: float) -> tuple[float, float, float]:
        """
        Where a spot is compared with the listener.

        Args:
            x: The spot's x.
            y: The spot's y.

        Returns:
            (ahead, side, distance). ahead is negative when the spot is
            behind the listener, and side is positive to their right.
        """

        dx, dy = x - self.x, y - self.y
        angle = math.radians(self.facing)
        forward = (math.sin(angle), math.cos(angle))
        right = (math.cos(angle), -math.sin(angle))
        ahead = dx * forward[0] + dy * forward[1]
        side = dx * right[0] + dy * right[1]
        return ahead, side, math.hypot(dx, dy)


def place(
    listener: Listener,
    x: float,
    y: float,
    hearing_distance: float = DEFAULT_HEARING_DISTANCE,
) -> Placement:
    """
    Work out the pan, volume and muffling for a sound at a spot.

    Args:
        listener: The player's ears.
        x: The sound's x.
        y: The sound's y.
        hearing_distance: How far away sounds fade out completely.

    Returns:
        The Placement.
    """

    ahead, side, distance = listener.relative(x, y)
    if distance < 1e-6:
        # Right on top of the listener: centre, full volume, clear.
        return Placement(0.0, 1.0, 0.0)

    pan = max(-1.0, min(1.0, side / distance))
    behind = max(0.0, min(1.0, -ahead / distance))

    closeness = max(0.0, 1.0 - distance / hearing_distance)
    # The running game's curve: loud up close, falling off quickly,
    # with a quiet floor until the sound nears the hearing distance.
    # The floor itself fades away over the last tenth of the distance,
    # so a moving sound fades out instead of cutting off.
    floor = FAR_VOLUME * min(1.0, closeness / 0.1)
    volume = floor + (1.0 - FAR_VOLUME) * closeness**1.6
    volume *= 1.0 - (1.0 - BEHIND_VOLUME) * behind
    return Placement(pan, volume, behind)


class PositionalSound:
    """
    One sound playing at a spot in the world. A GameArea makes these
    with play_at and keeps them up to date. Keep it to move or stop the
    sound later.
    """

    def __init__(
        self,
        name: str,
        bright: Handle,
        muffled: Handle | None,
        listener: Listener,
        x: float,
        y: float,
        volume: float,
        hearing_distance: float,
        echo: Handle | None = None,
    ) -> None:
        """
        Make a positional sound. GameArea.play_at does this.

        Args:
            name: The sound's name.
            bright: The Handle playing the clear copy.
            muffled: The Handle playing the muffled copy, or None for a
                sound with no muffled copy.
            listener: Whose ears it's placed for.
            x: Where it is, east.
            y: Where it is, north.
            volume: Its own volume, before distance, from 0 to 1.
            hearing_distance: How far away it fades out completely.
            echo: The Handle playing its echo indoors, or None.
        """

        self.name = name
        self.bright = bright
        self.muffled = muffled
        self.echo = echo
        self.listener = listener
        self.x = x
        self.y = y
        self.volume = volume
        self.hearing_distance = hearing_distance
        self.placement = place(listener, x, y, hearing_distance)
        # The named thing mono assist watches for this sound, if the
        # game gave it a callout name. It moves and stops with the sound.
        self.source: NamedSource | None = None

    @property
    def is_playing(self) -> bool:
        """True while the sound is still playing."""
        return self.bright.is_playing

    def move_to(self, x: float, y: float) -> None:
        """
        Move the sound. It glides to its new pan and volume.

        Args:
            x: Its new x.
            y: Its new y.
        """

        self.x, self.y = x, y
        if self.source is not None:
            self.source.move_to(x, y)
        self.update()

    def stop(self, fade_out: float = 0.0) -> None:
        """
        Stop the sound, right away or fading out.

        Args:
            fade_out: Seconds to fade out over. 0 stops at once.
        """

        self.bright.stop(fade_out)
        if self.muffled is not None:
            self.muffled.stop(fade_out)
        if self.echo is not None:
            self.echo.stop(fade_out)
        if self.source is not None:
            self.source.remove()

    def update(self, glide: float = DEFAULT_GLIDE) -> None:
        """
        Work out the placement again, after the sound or the listener
        moved, and glide the two copies to it.

        Args:
            glide: Seconds to glide over. 0 jumps.
        """

        self.placement = place(self.listener, self.x, self.y, self.hearing_distance)
        bright, muffled = self.levels()
        self.bright.set_pan(self.placement.pan, glide)
        self.bright.set_volume(bright, glide)
        if self.muffled is not None:
            self.muffled.set_pan(self.placement.pan, glide)
            self.muffled.set_volume(muffled, glide)
        if self.echo is not None:
            self.echo.set_pan(self.placement.pan * ECHO_LEAN, glide)
            self.echo.set_volume(bright + muffled, glide)

    def levels(self) -> tuple[float, float]:
        """
        How loud the bright and muffled copies should be right now.

        Returns:
            (bright volume, muffled volume).
        """

        loudness = self.volume * self.placement.volume
        if self.muffled is None:
            return loudness, 0.0
        behind = self.placement.behind
        # A straight crossfade: the two copies are the same sound with
        # the same low end, so they add up evenly as they swap.
        return loudness * (1.0 - behind), loudness * behind
