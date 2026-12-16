"""
Ambiences and zones: the sound of the place the player is in.

Every place in a game world can be a zone with a built-in ambience,
like a forest, a rainy city or a mansion. A game says which zone the
player is in:

    area.set_zone("forest")

and Soundstage does the rest. The old zone's sound fades out as the
new one fades in, the zone's name is spoken ("Forest"), and footsteps
that follow the zone switch to its ground.

Each ambience is three things:

    a bed, a long stereo loop that plays the whole time, like a river's
    rush or a room's quiet air (see ambience_sounds.py),

    events, short sounds that play now and then at random, like a bird
    in the forest or a car driving past in the city, so the loop never
    gets boring,

    a footstep mix: the main ground underfoot, plus patches of other
    ground. Snow is sometimes ice, and a forest is sometimes rocks, so
    every so often the player walks onto a patch for a few steps, then
    back. Indoor ambiences also echo the footsteps to match the room:
    a mansion's hall rings on, a small room hardly at all.

Every one of the 15 built-in footstep surfaces turns up in at least
one ambience.

Games can let footsteps follow the zone (area.footsteps() with no
surface), or choose their own ground with a surface, like
area.footsteps("metal"), which ignores the zone.

register_ambiences makes an ambience's sounds. A game that knows its
zones registers them before the game starts, so they're made at
startup. Setting a zone that isn't registered yet registers it on the
spot.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np

from . import ambience_sounds as sound
from .footstep_sounds import KINDS, SEEDS_PER_KIND, SURFACES
from .footsteps import register_footsteps, room_step_name

if TYPE_CHECKING:
    from .game_area import GameArea
    from .mixer import Handle
    from .sounds import SoundRegistry
    from .synth import Synth

# Seconds the old zone fades out over while the new one fades in.
CROSSFADE = 2.0

# How many takes each event gets, so it never repeats exactly.
EVENT_VARIANTS = 4

# How many takes each echoing indoor step gets. Fewer than plain steps,
# since an echo makes each one long and stereo, and the echo itself
# hides how alike they are.
ROOM_STEP_VARIANTS = 3

# Every step in a room echoes off the same walls, so they share one
# impulse response, built from this seed.
ROOM_SEED = 1

# Captions for echoing indoor steps, the same as plain steps'.
STEP_CAPTIONS = {
    "walk": "Walking on {surface}",
    "run": "Running on {surface}",
    "land": "Landing on {surface}",
}


@dataclass(frozen=True)
class Patch:
    """
    A patch of other ground inside a zone, like ice in the snow.

    surface is the footstep surface, like "ice". chance is how likely
    each step is to start a patch, from 0 to 1. A patch lasts from
    shortest to longest steps.
    """

    surface: str
    chance: float
    shortest: int = 3
    longest: int = 8


@dataclass(frozen=True)
class Room:
    """
    How an indoor ambience echoes footsteps, with convoluted reverb (see
    reverb.py and Synth.room_reverb). rt60 is how long the echo takes to
    fade away, in seconds. damping is how much faster the highs fade,
    from 0 to 1. early is how loud the first wall bounces are. predelay
    is seconds before the room answers, which makes big rooms feel big.
    mix is how loud the echo is next to the step, from 0 to 1, and width
    how far it spreads to the sides.
    """

    rt60: float
    damping: float = 0.5
    early: float = 0.5
    predelay: float = 0.0
    mix: float = 0.2
    width: float = 0.6


@dataclass(frozen=True)
class FootstepMix:
    """
    How footsteps sound in a zone: the main surface, patches of other
    surfaces, and for indoor zones, the room's echo.
    """

    main: str
    patches: tuple[Patch, ...] = ()
    room: Room | None = None

    @property
    def surfaces(self) -> tuple[str, ...]:
        """Every surface the mix uses, the main one first."""
        return (self.main, *(patch.surface for patch in self.patches))


@dataclass(frozen=True)
class Event:
    """
    A short sound an ambience plays now and then, like a bird.

    name is the event's name inside the ambience. It plays every
    shortest to longest seconds, at a volume between the two in volume,
    and up to spread of the way to either side (0 keeps it centred,
    for events that move across on their own, like a passing car).
    """

    name: str
    recipe: sound.Recipe
    caption: str
    description: str
    shortest: float
    longest: float
    volume: tuple[float, float] = (0.5, 1.0)
    spread: float = 0.8


@dataclass(frozen=True)
class Ambience:
    """One built-in ambience: its bed, events and footsteps."""

    name: str
    title: str
    description: str
    bed: sound.Recipe
    footsteps: FootstepMix
    events: tuple[Event, ...] = field(default_factory=tuple)
    indoor: bool = False

    @property
    def slug(self) -> str:
        """The name as it appears in sound names, like "rainy-city"."""
        return self.name.replace(" ", "-")


def bed_name(ambience: Ambience) -> str:
    """
    The registered name of an ambience's bed.

    Args:
        ambience: The ambience.

    Returns:
        The name, like "ambience.forest".
    """

    return f"ambience.{ambience.slug}"


def event_name(ambience: Ambience, event: Event) -> str:
    """
    The registered name of one of an ambience's events.

    Args:
        ambience: The ambience.
        event: The event.

    Returns:
        The name, like "ambience.forest.bird".
    """

    return f"ambience.{ambience.slug}.{event.name}"


# ==================================================================
# The built-in ambiences
# ==================================================================


def _event(
    name: str,
    recipe: sound.Recipe,
    caption: str,
    description: str,
    shortest: float,
    longest: float,
    volume: tuple[float, float] = (0.5, 1.0),
    spread: float = 0.8,
) -> Event:
    """
    Make an Event, keeping the table below short.

    Args:
        name: The event's name inside its ambience.
        recipe: How to make it.
        caption: A short phrase for the caption view.
        description: A sentence for the sound tutorial.
        shortest: The fewest seconds between plays.
        longest: The most seconds between plays.
        volume: The quietest and loudest it plays.
        spread: How far to the sides it can be, 0 to 1.

    Returns:
        The Event.
    """

    return Event(name, recipe, caption, description, shortest, longest, volume, spread)


BIRD = _event("bird", sound.bird, "A bird chirps", "A small bird in the trees.", 3, 9)
BRANCH = _event(
    "branch", sound.branch_creak, "A branch creaks", "A branch creaking.", 8, 20
)
CAR = _event(
    "car", sound.dry_car, "A car passes", "A car driving past.", 4, 12, spread=0.0
)
HORN = _event(
    "horn", sound.horn, "A car horn", "A car horn a few streets away.", 15, 40
)
THUNDER = _event(
    "thunder",
    sound.thunder,
    "Thunder",
    "Thunder cracking and rolling overhead.",
    10,
    25,
    volume=(0.6, 1.0),
    spread=0.0,
)
FLOOR_CREAK = _event(
    "creak", sound.floor_creak, "A floorboard creaks", "A creaking floorboard.", 12, 30
)

AMBIENCES: dict[str, Ambience] = {
    ambience.name: ambience
    for ambience in (
        Ambience(
            "river",
            "River",
            "A river rushing and bubbling past.",
            sound.river_bed,
            FootstepMix(
                "gravel",
                (Patch("water", 0.05, 2, 5), Patch("mud", 0.04), Patch("rocks", 0.04)),
            ),
            (BIRD,),
        ),
        Ambience(
            "snowy weather",
            "Snowy weather",
            "A soft winter wind with snow falling.",
            sound.snow_bed,
            FootstepMix("snow", (Patch("ice", 0.08, 2, 6),)),
            (
                _event(
                    "flump",
                    sound.snow_flump,
                    "Snow falls from a branch",
                    "Snow sliding off a branch and landing.",
                    8,
                    20,
                ),
            ),
        ),
        Ambience(
            "forest",
            "Forest",
            "A breeze through the leaves, with birds.",
            sound.forest_bed,
            FootstepMix(
                "grass",
                (Patch("leaves", 0.06), Patch("rocks", 0.05), Patch("dirt", 0.05)),
            ),
            (BIRD, BRANCH),
        ),
        Ambience(
            "mountain",
            "Mountain",
            "Thin, whistling mountain wind.",
            sound.mountain_bed,
            FootstepMix(
                "rocks",
                (Patch("gravel", 0.06), Patch("dirt", 0.04), Patch("snow", 0.03)),
            ),
            (
                _event(
                    "raptor",
                    sound.raptor,
                    "A hawk cries",
                    "A bird of prey crying far away.",
                    15,
                    35,
                ),
                _event(
                    "rockfall",
                    sound.rockfall,
                    "Stones tumble",
                    "Little stones tumbling down a slope.",
                    12,
                    30,
                ),
            ),
        ),
        Ambience(
            "rainy weather",
            "Rainy weather",
            "Steady rain all around.",
            sound.rain_bed,
            FootstepMix(
                "dirt",
                (Patch("mud", 0.08), Patch("water", 0.05, 2, 4), Patch("grass", 0.05)),
            ),
        ),
        Ambience(
            "city",
            "City",
            "Traffic and the hum of a city.",
            sound.city_bed,
            FootstepMix(
                "concrete",
                (
                    Patch("metal", 0.04, 2, 4),
                    Patch("tile", 0.03),
                    Patch("gravel", 0.02),
                ),
            ),
            (
                CAR,
                HORN,
                _event(
                    "brakes",
                    sound.air_brakes,
                    "Air brakes hiss",
                    "A bus letting out its air brakes.",
                    15,
                    40,
                ),
            ),
        ),
        Ambience(
            "rainy city",
            "Rainy city",
            "City traffic in the rain, on wet roads.",
            sound.rainy_city_bed,
            FootstepMix(
                "concrete", (Patch("water", 0.07, 2, 4), Patch("metal", 0.04, 2, 4))
            ),
            (
                _event(
                    "car",
                    sound.wet_car,
                    "A car passes",
                    "A car swishing past on a wet road.",
                    4,
                    12,
                    spread=0.0,
                ),
                HORN,
            ),
        ),
        Ambience(
            "thunder with rain",
            "Thunder with rain",
            "A downpour with thunder.",
            sound.storm_bed,
            FootstepMix("mud", (Patch("water", 0.08, 2, 5), Patch("grass", 0.05))),
            (
                THUNDER,
                _event(
                    "far thunder",
                    sound.far_thunder,
                    "Distant thunder",
                    "Thunder rolling far away.",
                    8,
                    18,
                    spread=0.5,
                ),
            ),
        ),
        Ambience(
            "windy weather",
            "Windy weather",
            "Strong gusts of wind.",
            sound.wind_bed,
            FootstepMix("grass", (Patch("dirt", 0.06), Patch("sand", 0.05))),
            (
                _event(
                    "gust",
                    sound.gust,
                    "A gust of wind",
                    "A gust of wind rushing past.",
                    5,
                    14,
                    spread=0.0,
                ),
            ),
        ),
        Ambience(
            "big room",
            "Big room",
            "A big, echoing room.",
            sound.big_room_bed,
            FootstepMix(
                "tile",
                (Patch("concrete", 0.05),),
                Room(1.4, damping=0.5, early=0.5, predelay=0.015, mix=0.3),
            ),
            (
                _event(
                    "clank",
                    sound.clank,
                    "Something clanks",
                    "Something metal set down far across the room.",
                    15,
                    35,
                ),
            ),
            indoor=True,
        ),
        Ambience(
            "medium room",
            "Medium room",
            "A quiet room.",
            sound.medium_room_bed,
            FootstepMix(
                "wood",
                (Patch("carpet", 0.06),),
                Room(0.6, damping=0.5, early=0.6, predelay=0.008, mix=0.22),
            ),
            (FLOOR_CREAK,),
            indoor=True,
        ),
        Ambience(
            "small room",
            "Small room",
            "A small, close room.",
            sound.small_room_bed,
            FootstepMix(
                "carpet",
                (Patch("wood", 0.06),),
                Room(0.25, damping=0.6, early=0.7, mix=0.14),
            ),
            indoor=True,
        ),
        Ambience(
            "apartment",
            "Apartment",
            "A fridge humming, with traffic outside.",
            sound.apartment_bed,
            FootstepMix(
                "wood",
                (Patch("tile", 0.05), Patch("carpet", 0.05)),
                Room(0.4, damping=0.6, early=0.6, predelay=0.005, mix=0.15),
            ),
            (
                _event(
                    "door",
                    sound.door,
                    "A door closes",
                    "A neighbour's door closing.",
                    15,
                    40,
                ),
                _event(
                    "pipes",
                    sound.pipes,
                    "Pipes knock",
                    "Water pipes knocking in the walls.",
                    20,
                    45,
                ),
            ),
            indoor=True,
        ),
        Ambience(
            "house",
            "House",
            "A ticking clock in a quiet house.",
            sound.house_bed,
            FootstepMix(
                "carpet",
                (Patch("wood", 0.06), Patch("tile", 0.04)),
                Room(0.5, damping=0.55, early=0.6, predelay=0.005, mix=0.18),
            ),
            (FLOOR_CREAK,),
            indoor=True,
        ),
        Ambience(
            "mansion",
            "Mansion",
            "A grand, echoing hall with a grandfather clock.",
            sound.mansion_bed,
            FootstepMix(
                "wood",
                (Patch("tile", 0.06), Patch("carpet", 0.05)),
                Room(2.0, damping=0.4, early=0.5, predelay=0.03, mix=0.35),
            ),
            (
                _event(
                    "door",
                    sound.far_door,
                    "A door shuts",
                    "A heavy door shutting far down the hall.",
                    20,
                    45,
                ),
                FLOOR_CREAK,
            ),
            indoor=True,
        ),
        Ambience(
            "recording studio",
            "DIY recording studio",
            "A DIY recording studio: a computer fan and a hushed room.",
            sound.studio_bed,
            FootstepMix(
                "carpet",
                (Patch("concrete", 0.04),),
                Room(0.15, damping=0.8, early=0.3, mix=0.06),
            ),
            (
                _event(
                    "mouse",
                    sound.mouse_click,
                    "A mouse clicks",
                    "A computer mouse clicking.",
                    6,
                    15,
                    spread=0.4,
                ),
                _event(
                    "typing",
                    sound.typing,
                    "Someone types",
                    "A burst of typing.",
                    12,
                    30,
                    spread=0.4,
                ),
                _event(
                    "guitar",
                    sound.guitar_pluck,
                    "A guitar string",
                    "Someone idly plucking a guitar string.",
                    15,
                    40,
                ),
                _event(
                    "chair",
                    sound.chair_creak,
                    "A chair creaks",
                    "An office chair creaking.",
                    20,
                    45,
                ),
            ),
            indoor=True,
        ),
    )
}

OUTDOOR = tuple(name for name, a in AMBIENCES.items() if not a.indoor)
INDOOR = tuple(name for name, a in AMBIENCES.items() if a.indoor)


def get_ambience(name: str) -> Ambience:
    """
    Look up a built-in ambience by name.

    Args:
        name: Its name, like "rainy city".

    Returns:
        The Ambience.

    Raises:
        ValueError: For a name that isn't built in.
    """

    if name not in AMBIENCES:
        raise ValueError(
            f"there's no built-in ambience called {name!r}, use one of "
            + ", ".join(AMBIENCES)
        )
    return AMBIENCES[name]


# ==================================================================
# Registering
# ==================================================================


def room_step(recipe: sound.Recipe, room: Room) -> sound.Recipe:
    """
    Turn a footstep recipe into one that echoes like a room, just as
    loud at its peak as the dry step.

    Args:
        recipe: The surface's footstep recipe.
        room: The room's echo.

    Returns:
        The echoing recipe.
    """

    def echoing(synth: Synth, seed: int) -> np.ndarray:
        """
        One echoing step.

        Args:
            synth: The Synth.
            seed: The footstep seed.

        Returns:
            The wave.
        """

        dry = recipe(synth, seed)
        peak = float(np.max(np.abs(dry)))
        wet = synth.room_reverb(
            dry,
            ROOM_SEED,
            rt60=room.rt60,
            damping=room.damping,
            width=room.width,
            early=room.early,
            predelay=room.predelay,
            mix=room.mix,
        )
        return synth.finish(wet, peak)

    return echoing


def register_ambiences(sounds: SoundRegistry, *names: str) -> None:
    """
    Register built-in ambiences: each one's bed, events and footsteps,
    plus echoing footsteps for indoor ones. With no names, registers
    them all. They're built-ins on the ambience bus (footsteps on the
    footsteps bus), so a game's own sound with the same name still
    wins.

        register_ambiences(app.sounds, "forest", "river")

    Args:
        sounds: The game's sound registry, app.sounds.
        *names: The ambiences to register, like "forest".

    Raises:
        ValueError: For an ambience that isn't built in.
    """

    for name in names or tuple(AMBIENCES):
        ambience = get_ambience(name)
        if sounds.has(bed_name(ambience)):
            continue
        mix = ambience.footsteps
        register_footsteps(sounds, *mix.surfaces)
        for event in ambience.events:
            sounds.register(
                event_name(ambience, event),
                event.recipe,
                caption=event.caption,
                description=event.description,
                bus="ambience",
                variants=EVENT_VARIANTS,
                builtin=True,
                positional=False,
            )
        if mix.room is not None:
            for surface in mix.surfaces:
                recipe = room_step(SURFACES[surface][0], mix.room)
                for number, kind in enumerate(KINDS):
                    sounds.register(
                        room_step_name(ambience.name, kind, surface),
                        recipe,
                        caption=STEP_CAPTIONS[kind].format(surface=surface),
                        description=(
                            f"{STEP_CAPTIONS[kind].format(surface=surface)}, "
                            f"echoing in the {ambience.title.lower()}."
                        ),
                        bus="footsteps",
                        variants=ROOM_STEP_VARIANTS,
                        seed=number * SEEDS_PER_KIND,
                        builtin=True,
                        positional=False,
                    )
        # The bed goes last, so a registered bed means everything else is.
        sounds.register(
            bed_name(ambience),
            ambience.bed,
            caption=f"{ambience.title} ambience",
            description=ambience.description,
            bus="ambience",
            builtin=True,
            positional=False,
        )


# ==================================================================
# Playing
# ==================================================================


class AmbiencePlayer:
    """
    Plays a GameArea's zone: its bed, its events at random times, and
    tells footsteps that follow the zone about it. A GameArea makes one
    as area.ambience and updates it every frame.
    """

    def __init__(self, area: GameArea) -> None:
        """
        Make the player, with no zone yet.

        Args:
            area: The GameArea it plays for.
        """

        self.area = area
        # How loud the bed and events play, from 0 to 1, on top of the
        # player's Ambience volume. A game whose own cues matter most,
        # like a runner's obstacle pings, can turn this down.
        self.volume = 1.0
        self.zone: Ambience | None = None
        self.bed: Handle | None = None
        # Seconds until each of the zone's events plays next.
        self.waits: list[float] = []
        self.random = random.Random()

    def set_zone(
        self, name: str | None, announce: bool = True, fade: float = CROSSFADE
    ) -> None:
        """
        Move into a zone: crossfade to its ambience, say its name, and
        switch footsteps that follow the zone to its ground. Setting
        the zone the player is already in does nothing.

        Args:
            name: The ambience's name, like "forest", or None for no
                ambience at all.
            announce: Whether to say the zone's name.
            fade: Seconds to crossfade over.
        """

        ambience = get_ambience(name) if name is not None else None
        if ambience is self.zone:
            return
        sounds = self.area.app.sounds
        if ambience is not None and not sounds.has(bed_name(ambience)):
            register_ambiences(sounds, ambience.name)
        if self.bed is not None:
            self.bed.stop(fade)
            self.bed = None
        self.zone = ambience
        self.waits = []
        if ambience is not None:
            self.bed = self.area.play(
                bed_name(ambience), volume=self.volume, loop=True, fade_in=fade
            )
            # The first of each event comes a little sooner than usual.
            self.waits = [
                self.random.uniform(event.shortest / 2, event.longest)
                for event in ambience.events
            ]
            if announce:
                self.area.speak(ambience.title, interrupt=False)
        for steps in self.area.zone_footsteps():
            steps.follow(ambience)

    def update(self, seconds: float) -> None:
        """
        Play any events that are due.

        Args:
            seconds: The seconds since the last frame.
        """

        if self.zone is None:
            return
        for number, event in enumerate(self.zone.events):
            self.waits[number] -= seconds
            if self.waits[number] > 0:
                continue
            self.waits[number] = self.random.uniform(event.shortest, event.longest)
            self.area.play(
                event_name(self.zone, event),
                pan=self.random.uniform(-event.spread, event.spread),
                volume=self.volume * self.random.uniform(*event.volume),
            )

    def stop(self) -> None:
        """Stop the ambience at once and forget the zone."""
        if self.bed is not None:
            self.bed.stop()
        self.bed = None
        self.zone = None
        self.waits = []
