"""
Footsteps: walking and running sounds on their own timer.

A Footsteps object is like a metronome strapped to the player's feet.
The game says walk, run or stop, and which ground they're on, and
Footsteps plays each step on time. The game stays in charge of where
the player actually is. Footsteps only does the sound.

    steps = area.footsteps("grass")
    steps.walk(0.5)          # a step every half second, starting now
    steps.run(0.3)           # switch to running, from the next step
    steps.set_surface("wood")
    steps.stop()

Steps alternate a little left and a little right, like a left foot and a
right foot, with a touch of randomness in the pan and loudness so they
sound human.

Footsteps can also follow a zone's ambience (see ambience.py) with
follow(ambience). Then each step lands on the zone's main ground, with
patches of other ground now and then, like a few steps of ice in the
snow, and indoors each step echoes like the room. set_surface stops
following and keeps to one surface, for games that choose their own.

The built-in surfaces live in footstep_sounds.py. A game registers the
ones it uses with register_footsteps, before the game starts if it can,
so they're made at startup with everything else instead of in the
middle of play. Using a surface that isn't registered yet registers it
on the spot.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import TYPE_CHECKING

from .footstep_sounds import KINDS, SEEDS_PER_KIND, SURFACES

if TYPE_CHECKING:
    from .ambience import Ambience, FootstepMix
    from .sounds import SoundRegistry

# How many variants of each kind of step every surface gets.
STEP_VARIANTS = 6

# How far left and right each foot is, and how much that wobbles.
FOOT_PAN = 0.15
FOOT_PAN_WOBBLE = 0.04

# The quietest a step plays, next to the loudest, so steps vary.
QUIETEST_STEP = 0.86

DEFAULT_WALK_INTERVAL = 0.5
DEFAULT_RUN_INTERVAL = 0.3


def step_name(kind: str, surface: str) -> str:
    """
    The registered name of one kind of step on a surface.

    Args:
        kind: walk, run or land.
        surface: The surface's name, like "wood".

    Returns:
        The name, like "footstep.walk.wood".
    """

    return f"footstep.{kind}.{surface}"


def room_step_name(zone: str, kind: str, surface: str) -> str:
    """
    The registered name of an echoing footstep in an indoor zone.

    Args:
        zone: The ambience's name, like "mansion".
        kind: walk, run or land.
        surface: The surface, like "tile".

    Returns:
        The name, like "ambience.mansion.footstep.walk.tile".
    """

    return f"ambience.{zone.replace(' ', '-')}.footstep.{kind}.{surface}"


def register_footsteps(sounds: SoundRegistry, *surfaces: str) -> None:
    """
    Register the built-in footsteps for some surfaces, or for every
    surface if none are named. Each surface gets a walking, running and
    landing sound, as built-ins on the footsteps bus (so the player's
    Footsteps volume setting turns them up and down), and a game's own
    sound with the same name still wins.

        register_footsteps(app.sounds, "grass", "wood")

    Args:
        sounds: The game's sound registry, app.sounds.
        *surfaces: The surfaces to register, like "grass" and "wood".

    Raises:
        ValueError: For a surface that isn't built in.
    """

    for surface in surfaces or tuple(SURFACES):
        if surface not in SURFACES:
            raise ValueError(
                f"there's no built-in surface called {surface!r}, use one of "
                + ", ".join(SURFACES)
            )
        recipe, description = SURFACES[surface]
        for number, kind in enumerate(KINDS):
            name = step_name(kind, surface)
            if sounds.has(name):
                continue
            caption = {
                "walk": f"Walking on {surface}",
                "run": f"Running on {surface}",
                "land": f"Landing on {surface}",
            }[kind]
            sounds.register(
                name,
                recipe,
                caption=caption,
                description=description,
                bus="footsteps",
                variants=STEP_VARIANTS,
                seed=number * SEEDS_PER_KIND,
                builtin=True,
            )


class Footsteps:
    """
    The player's footsteps, on their own timer.

    walk and run start steps at a pace, stop ends them, set_surface
    changes the ground from the next step, and land plays a jump
    landing. Something has to call update every frame: a GameArea does
    that for footsteps made with area.footsteps().

    The caption view shows a step's caption, like "Walking on grass",
    only when something changes: setting off, switching between walking
    and running, or stepping onto new ground. Every landing is shown.
    """

    def __init__(
        self,
        sounds: SoundRegistry,
        surface: str = "gravel",
        on_step: Callable[[], None] | None = None,
        volume: float = 1.0,
    ) -> None:
        """
        Make footsteps, standing still.

        Args:
            sounds: The game's sound registry, app.sounds.
            surface: The ground to start on, like "grass".
            on_step: An optional function, taking nothing, called each
                time a foot lands, for games that want movement locked
                to the steps.
            volume: How loud the steps are, from 0 to 1.
        """

        self.sounds = sounds
        self.on_step = on_step
        self.volume = volume
        self.gait: str | None = None
        self.interval = DEFAULT_WALK_INTERVAL
        self.steps_taken = 0
        # The (gait, surface) last captioned, so the caption view shows
        # walking or running starting, not every single step.
        self._captioned: tuple[str, str] | None = None
        self._until_next = 0.0
        self._rng = random.Random()
        self.surface = surface
        # The zone's ambience while following one, or None.
        self.zone: Ambience | None = None
        self.following = False
        # The patch being walked across: its surface and steps left.
        self._patch: str | None = None
        self._patch_left = 0
        register_footsteps(sounds, surface)

    @property
    def moving(self) -> bool:
        """True while walking or running."""
        return self.gait is not None

    def walk(self, interval: float = DEFAULT_WALK_INTERVAL) -> None:
        """
        Walk, a step every interval seconds. From standing still, the
        first step comes right away. If already moving, the change
        starts from the next step.

        Args:
            interval: Seconds between steps.
        """

        self._set_gait("walk", interval)

    def run(self, interval: float = DEFAULT_RUN_INTERVAL) -> None:
        """
        Run, a step every interval seconds. From standing still, the
        first step comes right away. If already moving, the change
        starts from the next step.

        Args:
            interval: Seconds between steps.
        """

        self._set_gait("run", interval)

    def stop(self) -> None:
        """
        Stop stepping. The next walk or run steps right away, and its
        first step is captioned again.
        """

        self.gait = None
        self._captioned = None

    def set_surface(self, surface: str) -> None:
        """
        Change the ground, starting with the next step. This stops
        following a zone, so the ground stays this surface.

        Args:
            surface: The new surface, like "wood".
        """

        register_footsteps(self.sounds, surface)
        self.surface = surface
        self.following = False
        self.zone = None
        self._patch_left = 0

    def follow(self, ambience: Ambience | None) -> None:
        """
        Follow a zone's ground from the next step: its main surface,
        patches of other surfaces, and indoors, the room's echo.

        Following the zone it already follows does nothing, so a game
        can call this before every step without cutting a patch short.

        Args:
            ambience: The zone's ambience, or None to keep following
                zones but stay on the current ground until there is one.
        """

        if self.following and ambience is self.zone:
            return
        self.following = True
        self.zone = ambience
        self._patch_left = 0
        if ambience is not None:
            register_footsteps(self.sounds, *ambience.footsteps.surfaces)
            self.surface = ambience.footsteps.main

    @property
    def mix(self) -> FootstepMix | None:
        """The zone's footstep mix while following one, or None."""
        return self.zone.footsteps if self.zone is not None else None

    def land(self) -> None:
        """Play a jump landing on the current surface, both feet at once."""
        self.sounds.play(self.sound_name("land", self.surface), volume=self.volume)

    def sound_name(self, kind: str, surface: str) -> str:
        """
        The sound to play for one step: the room's echoing step while
        following an indoor zone, otherwise the plain step.

        Args:
            kind: walk, run or land.
            surface: The surface, like "tile".

        Returns:
            The registered sound's name.
        """

        if self.zone is not None and self.zone.footsteps.room is not None:
            name = room_step_name(self.zone.name, kind, surface)
            if self.sounds.has(name):
                return name
        return step_name(kind, surface)

    def next_surface(self) -> str:
        """
        Pick the ground for the next step. Following a zone, a step can
        start a patch of other ground, which lasts a few steps, and then
        it's back to the zone's main ground.

        Returns:
            The surface, which also becomes self.surface.
        """

        mix = self.mix
        if mix is None:
            return self.surface
        if self._patch_left > 0:
            self._patch_left -= 1
        else:
            self._patch = None
            for patch in mix.patches:
                if self._rng.random() < patch.chance:
                    self._patch = patch.surface
                    steps = self._rng.randint(patch.shortest, patch.longest)
                    self._patch_left = steps - 1
                    break
        self.surface = self._patch or mix.main
        return self.surface

    def update(self, seconds: float) -> None:
        """
        Move the step timer along, and step when it's time.

        Args:
            seconds: How long since the last update.
        """

        if self.gait is None:
            return
        self._until_next -= seconds
        if self._until_next <= 0:
            self.step()
            # Carry any overshoot over, so the pace stays steady even
            # when frames don't land exactly on a step.
            self._until_next = max(0.0, self._until_next + self.interval)

    def step(self, gait: str | None = None, volume: float = 1.0) -> None:
        """
        Play one step now, on the current surface, alternating feet.
        update calls this, but a game that times its own steps (say,
        one per stride of distance covered) can call it itself.

        Args:
            gait: "walk" or "run" for this step, or None for the
                current gait (walking when standing still).
            volume: Multiplies this step's loudness, from 0 to 1, like
                louder steps at higher speeds.
        """

        kind = gait or self.gait or "walk"
        surface = self.next_surface()
        # Left foot, then right foot, each with a little wobble.
        side = -1 if self.steps_taken % 2 == 0 else 1
        pan = side * FOOT_PAN + self._rng.uniform(-FOOT_PAN_WOBBLE, FOOT_PAN_WOBBLE)
        volume *= self.volume * self._rng.uniform(QUIETEST_STEP, 1.0)
        # Only caption a step that starts something new: setting off,
        # switching between walking and running, or new ground.
        now = (kind, surface)
        self.sounds.play(
            self.sound_name(kind, surface),
            pan=pan,
            volume=volume,
            caption=now != self._captioned,
        )
        self._captioned = now
        self.steps_taken += 1
        if self.on_step is not None:
            self.on_step()

    def _set_gait(self, gait: str, interval: float) -> None:
        """
        Start walking or running, or switch between them.

        Args:
            gait: "walk" or "run".
            interval: Seconds between steps.
        """

        if self.gait is None:
            # Standing still: step right away.
            self._until_next = 0.0
        else:
            # Already moving: don't wait longer than the new pace.
            self._until_next = min(self._until_next, interval)
        self.gait = gait
        self.interval = interval
