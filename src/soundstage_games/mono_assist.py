"""
Mono assist's callouts, sonar and chimes, for players who can't rely on
left and right. Design/mono_assist.md says how and why it all works.

The mono mixdown lives in the mixer. This file is the rest: while the
Mono assist setting is even or depth, a GameArea's MonoAssist tells the
player where named things are, by speech and by sound.

Picture a co-driver in a rally car. They watch everything the game
named, like "obstacle" or "power-up", and call out each one as it comes
into range ("obstacle front left"), and again whenever its direction
changes. A chime plays the moment it comes into view, pitched by how
serious it is. And while something is ahead, a sonar pings faster the
closer it gets to dead ahead, like a parking sensor, so the player can
line up with it or steer away.

A game names things in one of two ways:

    rock = area.track("obstacle", x, y, priority=5)
    rock.move_to(x, y)       # whenever it moves
    rock.remove()            # when it's gone

for things heard by short repeating pings, like the running game's
obstacles, or

    monster = area.play_at("growl", x, y, loop=True, callout="monster",
                           priority=4)

for things with one long sound, which are tracked while the sound plays.
Things without a name, like ambience, music and footsteps, are only
mixed down to mono.

When things are called out
--------------------------

A thing comes into range when the player will reach it within the
warning time (the Mono assist warning setting: slow, medium or fast),
or is within the fallback distance whether or not anything is moving.
Time to contact is worked out here from how fast the gap shrinks, so
games never pass speeds in.

Callouts are run-on sentences with no commas or periods, so the speech
engine never pauses: "obstacle front left power-up behind". There's a
one second cooldown across the whole game. Changes during the cooldown
are gathered, and each thing is said once, in its newest direction,
priority 5 first. Callouts sit above every other priority of game
speech (see speech.CALLOUT).
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from .mono_sounds import SONAR, chime_name
from .soundstage_settings import MONO_ASSIST, MONO_ASSIST_WARNING
from .speech import CALLOUT

if TYPE_CHECKING:
    from .game_area import GameArea

# How many seconds before contact each warning setting calls things
# out, unless the game sets its own. Spread wide so the three settings
# are easy to tell apart by ear: 3, 2 and 1 sounded alike.
DEFAULT_WARNING_TIMES = {"slow": 4.0, "medium": 2.5, "fast": 1.25}

# Anything this close is in range whether or not it's getting closer,
# in the game's own distance units.
DEFAULT_FALLBACK_DISTANCE = 3.0

# The fewest seconds between one callout sentence and the next.
COOLDOWN = 1.0

# The speech key every callout sentence shares, so a newer one replaces
# a waiting one.
CALLOUT_KEY = "mono assist"

# The direction zones, as (word, lowest angle, highest angle), with 0
# straight ahead and positive to the right. Anything past 105 degrees
# either side is behind.
ZONES = (
    ("front", -15.0, 15.0),
    ("front right", 15.0, 60.0),
    ("right", 60.0, 105.0),
    ("front left", -60.0, -15.0),
    ("left", -105.0, -60.0),
)
BEHIND = "behind"
BEHIND_ANGLE = 105.0

# Each border overlaps by about this many degrees, so a thing sitting
# on a border has to cross clearly into the next zone before its
# direction changes.
OVERLAP = 5.0

# How long, in seconds, the closing speed takes to settle, so a game
# that moves things in jumps (a square at a time) still gets a steady
# time to contact.
SMOOTHING = 0.5

# Slower than this, in units a second, isn't counted as getting closer.
MIN_CLOSING_SPEED = 0.05

# A thing in range only leaves once it's this much further out than
# the way in, so one sitting on the edge doesn't chime over and over.
LEAVE_MARGIN = 1.25

# The sonar: pings a second at the edge of front left or front right,
# and dead ahead.
SONAR_EDGE = 60.0
SONAR_SLOWEST = 2.0
SONAR_FASTEST = 10.0
# The sonar's volume when its target has only just come into range. It
# swells to full as the target arrives.
SONAR_QUIETEST = 0.35


def direction(angle: float, previous: str | None = None) -> str:
    """
    Turn an angle into a direction word.

    Args:
        angle: Degrees from straight ahead, positive to the right.
        previous: The thing's direction last time, if it had one. It
            keeps that direction until the angle is clearly past the
            border.

    Returns:
        front, front left, front right, left, right or behind.
    """

    angle = (angle + 180.0) % 360.0 - 180.0
    margin = OVERLAP / 2
    if previous is not None and in_zone(previous, angle, margin):
        return previous
    for word, low, high in ZONES:
        if low <= angle <= high:
            return word
    return BEHIND


def in_zone(word: str, angle: float, margin: float = 0.0) -> bool:
    """
    Check whether an angle is in a direction's zone.

    Args:
        word: The direction, like "front left".
        angle: Degrees from straight ahead, positive to the right.
        margin: Degrees to widen the zone by on each side.

    Returns:
        True if it's in the zone.
    """

    if word == BEHIND:
        return abs(angle) >= BEHIND_ANGLE - margin
    for zone, low, high in ZONES:
        if zone == word:
            return low - margin <= angle <= high + margin
    return False


class NamedSource:
    """
    A named thing mono assist watches, like an obstacle or a power-up.
    Make one with GameArea.track, or with play_at's callout argument.
    """

    def __init__(self, name: str, x: float, y: float, priority: int = 3) -> None:
        """
        Make a named thing.

        Args:
            name: What it's called out as, short, like "obstacle".
            x: Where it is, east.
            y: Where it is, north.
            priority: From 1 to 5, and 5 is the most serious. It
                decides who's spoken first, who gets the sonar and
                which chime plays.

        Raises:
            ValueError: For an empty name or a priority outside 1 to 5.
        """

        if not name.strip():
            raise ValueError("a named source needs a name")
        if priority not in range(1, 6):
            raise ValueError(f"priority must be 1 to 5, not {priority!r}")
        self.name = name.strip()
        self.x = x
        self.y = y
        self.priority = priority
        self.removed = False
        # What mono assist knows about it, refreshed every frame.
        self.angle = 0.0
        self.distance = math.inf
        self.closing_speed: float | None = None
        self.direction: str | None = None
        self.entry_distance = 0.0

    def move_to(self, x: float, y: float) -> None:
        """
        Move it.

        Args:
            x: Its new x.
            y: Its new y.
        """

        self.x, self.y = x, y

    def remove(self) -> None:
        """Stop watching it, like when it's collected or gone."""
        self.removed = True

    @property
    def in_range(self) -> bool:
        """True while it's in announcement range."""
        return self.direction is not None

    @property
    def time_to_contact(self) -> float | None:
        """Seconds until the player reaches it, or None if the gap
        isn't shrinking."""
        speed = self.closing_speed
        if speed is None or speed < MIN_CLOSING_SPEED:
            return None
        return self.distance / speed

    def urgency(self) -> tuple[int, float, float]:
        """
        How it sorts against other things: highest priority first, then
        whichever the player will reach soonest, then the nearest.

        Returns:
            A key where bigger means more urgent.
        """

        contact = self.time_to_contact
        soon = contact if contact is not None else math.inf
        return self.priority, -soon, -self.distance

    def callout(self) -> str:
        """
        Its name and direction, like "obstacle front left".

        Returns:
            The words, or "" while it's out of range.
        """

        return f"{self.name} {self.direction}" if self.direction else ""


class MonoAssist:
    """
    Watches a GameArea's named things and calls them out. The GameArea
    makes one as area.mono and updates it every frame. It does nothing
    while the Mono assist setting is off.
    """

    def __init__(
        self,
        area: GameArea,
        warning_times: dict[str, float] | None = None,
        fallback_distance: float = DEFAULT_FALLBACK_DISTANCE,
    ) -> None:
        """
        Make mono assist for a game area.

        Args:
            area: The GameArea it watches for.
            warning_times: Seconds before contact for "slow", "medium"
                and "fast", or None for the defaults (4, 2.5 and 1.25).
            fallback_distance: Anything this close is in range even if
                it isn't getting closer.
        """

        self.area = area
        self.warning_times = dict(DEFAULT_WARNING_TIMES)
        if warning_times:
            self.warning_times.update(warning_times)
        self.fallback_distance = fallback_distance
        self.sources: list[NamedSource] = []
        # Game time, counting only frames mono assist saw.
        self.clock = 0.0
        self.last_spoken = -math.inf
        # Things whose direction changed and isn't spoken yet, in the
        # order they changed. Each is said once, in its newest direction.
        self.unspoken: list[NamedSource] = []
        self.sonar_target: NamedSource | None = None
        self._last_ping = -math.inf
        self._was_on = False

    # ---------- for games ----------

    def track(
        self, name: str, x: float, y: float, priority: int = 3
    ) -> NamedSource:
        """
        Start watching a named thing. GameArea.track calls this.

        Args:
            name: What it's called out as, like "obstacle".
            x: Where it is, east.
            y: Where it is, north.
            priority: From 1 to 5.

        Returns:
            The NamedSource, to move or remove later.
        """

        source = NamedSource(name, x, y, priority)
        self.sources.append(source)
        return source

    @property
    def on(self) -> bool:
        """True while the Mono assist setting is even or depth."""
        return self.area.app.soundstage_settings[MONO_ASSIST] != "off"

    @property
    def warning_time(self) -> float:
        """Seconds before contact that things come into range, from the
        player's Mono assist warning setting."""
        choice = self.area.app.soundstage_settings[MONO_ASSIST_WARNING]
        return float(self.warning_times.get(choice, DEFAULT_WARNING_TIMES["medium"]))

    def in_range(self) -> list[NamedSource]:
        """
        Every thing in range now, most urgent first.

        Returns:
            The NamedSources.
        """

        found = [s for s in self.sources if s.in_range and not s.removed]
        return sorted(found, key=NamedSource.urgency, reverse=True)

    def where_am_i(self) -> str:
        """
        What F2 says before the area's name: everything in range with
        its direction, most urgent first, or "nothing in view". Since
        that tells the player everything, the waiting callouts are
        dropped and the cooldown starts again.

        Returns:
            The words.
        """

        self._drop_callouts()
        self.last_spoken = self.clock
        words = [source.callout() for source in self.in_range()]
        return " ".join(words) if words else "nothing in view"

    # ---------- every frame ----------

    def update(self, seconds: float) -> None:
        """
        Work out where every named thing is, chime and call out what
        changed, and ping the sonar.

        Args:
            seconds: The seconds since the last frame.
        """

        self.sources = [s for s in self.sources if not s.removed]
        self.unspoken = [s for s in self.unspoken if not s.removed and s.in_range]
        if not self.on:
            if self._was_on:
                self.reset()
            return
        self._was_on = True
        self.clock += seconds
        listener = self.area.listener
        for source in self.sources:
            ahead, side, distance = listener.relative(source.x, source.y)
            self._measure(source, distance, seconds)
            source.angle = math.degrees(math.atan2(side, ahead))
            self._check_range(source)
        self._queue_callouts()
        self._ping()

    def reset(self) -> None:
        """Forget what's in range, as if mono assist just turned on,
        and drop any waiting callout."""
        self._drop_callouts()
        for source in self.sources:
            source.direction = None
            source.closing_speed = None
            source.distance = math.inf
        self.sonar_target = None
        self._last_ping = -math.inf
        self._was_on = False

    def _measure(self, source: NamedSource, distance: float, seconds: float) -> None:
        """
        Update how far away a thing is and how fast the gap is closing,
        smoothed so things that move in jumps still give a steady speed.

        Args:
            source: The thing.
            distance: How far away it is now.
            seconds: The seconds since the last frame.
        """

        if math.isfinite(source.distance) and seconds > 0:
            speed = (source.distance - distance) / seconds
            if source.closing_speed is None:
                source.closing_speed = speed
            else:
                blend = min(1.0, seconds / SMOOTHING)
                source.closing_speed += (speed - source.closing_speed) * blend
        source.distance = distance

    def _close_enough(self, source: NamedSource, stretch: float) -> bool:
        """
        Check whether a thing is near enough to be in range.

        Args:
            source: The thing.
            stretch: 1 for coming into range, or LEAVE_MARGIN for
                staying in range.

        Returns:
            True if it's within the fallback distance or the warning
            time, each stretched.
        """

        if source.distance <= self.fallback_distance * stretch:
            return True
        contact = source.time_to_contact
        return contact is not None and contact <= self.warning_time * stretch

    def _check_range(self, source: NamedSource) -> None:
        """
        Chime for a thing coming into range, note when its direction
        changes, and forget it when it leaves.

        Args:
            source: The thing.
        """

        if not source.in_range:
            if self._close_enough(source, 1.0):
                source.direction = direction(source.angle)
                source.entry_distance = max(source.distance, 1e-6)
                self.area.app.sounds.play(chime_name(source.priority))
                self._changed(source)
            return
        if not self._close_enough(source, LEAVE_MARGIN):
            source.direction = None
            if source in self.unspoken:
                self.unspoken.remove(source)
            return
        new = direction(source.angle, source.direction)
        if new != source.direction:
            source.direction = new
            self._changed(source)

    def _changed(self, source: NamedSource) -> None:
        """
        Remember that a thing needs calling out.

        Args:
            source: The thing.
        """

        if source not in self.unspoken:
            self.unspoken.append(source)

    # ---------- speech ----------

    def _queue_callouts(self) -> None:
        """
        Once the cooldown is over, put one callout sentence in the
        speech line for everything waiting. Its words are worked out
        when it's spoken, so it's always up to date, and its priority
        is the most serious thing in it, so it cuts off a less serious
        callout that's talking, but waits for an equal or more serious
        one.
        """

        if not self.unspoken or self.clock - self.last_spoken < COOLDOWN:
            return
        priority = CALLOUT + max(source.priority for source in self.unspoken)
        speaker = self.area.app.speaker
        waiting = [m for m in speaker.waiting if m.key == CALLOUT_KEY]
        if waiting and waiting[0].priority >= priority:
            return
        speaker.speak(
            self._sentence, interrupt=False, key=CALLOUT_KEY, priority=priority
        )

    def _sentence(self) -> str:
        """
        The callout sentence, made at the moment it's spoken: every
        waiting thing in its newest direction, most urgent first, with
        no commas or periods. Starts the cooldown.

        Returns:
            The words, or "" if nothing's left to say.
        """

        waiting = [s for s in self.unspoken if s.in_range and not s.removed]
        self.unspoken.clear()
        if not waiting:
            return ""
        self.last_spoken = self.clock
        waiting.sort(key=NamedSource.urgency, reverse=True)
        return " ".join(source.callout() for source in waiting)

    def _drop_callouts(self) -> None:
        """Forget every callout waiting to be said."""
        self.unspoken.clear()
        speaker = self.area.app.speaker
        speaker.waiting = [m for m in speaker.waiting if m.key != CALLOUT_KEY]

    # ---------- sonar ----------

    def _ping(self) -> None:
        """
        Ping the sonar at the most urgent thing ahead, faster the closer
        it is to dead ahead and louder the nearer it gets.
        """

        ahead = [s for s in self.in_range() if abs(s.angle) <= SONAR_EDGE]
        target = ahead[0] if ahead else None
        self.sonar_target = target
        if target is None:
            self._last_ping = -math.inf
            return
        off_centre = min(1.0, abs(target.angle) / SONAR_EDGE)
        rate = SONAR_FASTEST - (SONAR_FASTEST - SONAR_SLOWEST) * off_centre
        if self.clock - self._last_ping < 1.0 / rate:
            return
        self._last_ping = self.clock
        nearness = 1.0 - min(1.0, target.distance / target.entry_distance)
        volume = SONAR_QUIETEST + (1.0 - SONAR_QUIETEST) * nearness
        self.area.app.sounds.play(SONAR, volume=volume)
