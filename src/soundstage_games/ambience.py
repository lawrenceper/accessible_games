"""
Ambiences and zones: the sound of the place the player is in.

Every place in a game world can be a zone with a built-in ambience,
like a forest, a rainy city or a mansion. A game says which zone the
player is in:

    area.set_zone("forest")

and Soundstage does the rest. The old zone's sound fades out as the
new one fades in, the zone's name is spoken ("Forest"), and footsteps
that follow the zone switch to its ground.

The built-in ambiences come in three categories, in OUTDOOR, INDOOR and
SPECIAL: outdoor places, rooms and buildings, and special places like
the inside of a car, a train or a spaceship.

Each ambience is a few things:

    a bed, a long stereo loop that plays the whole time, like a river's
    rush or a room's quiet air (see ambience_sounds.py),

    events, short sounds that play now and then at random, like a bird
    in the forest or a car driving past in the city, so the loop never
    gets boring,

    a footstep mix: the main ground underfoot, plus patches of other
    ground. Snow is sometimes ice, and a forest is sometimes rocks, so
    every so often the player walks onto a patch for a few steps, then
    back,

    and for every indoor and special place, a Room: how it echoes. A
    gymnasium booms on, a car hardly at all. Events, footsteps and the
    game's own effects echo like the room, made in the background as
    they're needed (see reverb_loader.py), depending on the player's
    Reverb setting.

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

from . import ambience_sounds as sound
from .footstep_sounds import KINDS
from .footsteps import register_footsteps, step_name
from .reverb_loader import Room

if TYPE_CHECKING:
    from .game_area import GameArea
    from .mixer import Handle
    from .sounds import SoundRegistry

# Seconds the old zone fades out over while the new one fades in.
CROSSFADE = 2.0

# How many takes each event gets, so it never repeats exactly.
EVENT_VARIANTS = 4

# The categories, in the order they're listed.
CATEGORIES = ("outdoor", "indoor", "special")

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
class FootstepMix:
    """How footsteps sound in a zone: the main surface and patches."""

    main: str
    patches: tuple[Patch, ...] = ()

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
    reverb=False keeps it from echoing with the room, for an event
    that already has its own echo built in.
    """

    name: str
    recipe: sound.Recipe
    caption: str
    description: str
    shortest: float
    longest: float
    volume: tuple[float, float] = (0.5, 1.0)
    spread: float = 0.8
    reverb: bool = True


@dataclass(frozen=True)
class Ambience:
    """
    One built-in ambience: its bed, events, footsteps, category and, for
    places with walls, the room it echoes like.
    """

    name: str
    title: str
    description: str
    bed: sound.Recipe
    footsteps: FootstepMix
    events: tuple[Event, ...] = field(default_factory=tuple)
    category: str = "outdoor"
    room: Room | None = None

    @property
    def slug(self) -> str:
        """The name as it appears in sound names, like "rainy-city"."""
        return self.name.replace(" ", "-")

    @property
    def indoor(self) -> bool:
        """True for the indoor category (not special places)."""
        return self.category == "indoor"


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
    reverb: bool = True,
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
        reverb: Whether it echoes with the room.

    Returns:
        The Event.
    """

    return Event(
        name, recipe, caption, description, shortest, longest, volume, spread, reverb
    )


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
BRAKES = _event(
    "brakes",
    sound.air_brakes,
    "Air brakes hiss",
    "A bus letting out its air brakes.",
    15,
    40,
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
TYPING = _event(
    "typing", sound.typing, "Someone types", "A burst of typing.", 12, 30, spread=0.4
)
MOUSE = _event(
    "mouse",
    sound.mouse_click,
    "A mouse clicks",
    "A computer mouse clicking.",
    6,
    15,
    spread=0.4,
)
COMPUTER_BEEPS = _event(
    "beeps",
    sound.computer_beeps,
    "A computer beeps",
    "A computer chattering in quick, high beeps.",
    6,
    16,
)
PA_CHIME = _event(
    "chime",
    sound.pa_chime,
    "An announcement chime",
    "Three falling notes before an announcement.",
    25,
    50,
    spread=0.0,
    reverb=False,
)

# Outdoor places: no walls, so nothing echoes like a room.
_OUTDOOR = (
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
        (CAR, HORN, BRAKES),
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
        "park",
        "Public park",
        "A public park: a fountain, a breeze in the trees and the city beyond.",
        sound.park_bed,
        FootstepMix(
            "grass",
            (Patch("gravel", 0.06), Patch("dirt", 0.04), Patch("leaves", 0.04)),
        ),
        (
            BIRD,
            _event(
                "dog",
                sound.dog_bark,
                "A dog barks",
                "A dog barking across the park.",
                15,
                40,
            ),
            _event(
                "bike bell",
                sound.bike_bell,
                "A bicycle bell rings",
                "A bicycle bell ringing on the path.",
                20,
                45,
            ),
        ),
    ),
    Ambience(
        "busy street",
        "Busy street",
        "Heavy traffic, idling engines and a crowd on the pavement.",
        sound.busy_street_bed,
        FootstepMix(
            "concrete", (Patch("metal", 0.05, 2, 4), Patch("tile", 0.03))
        ),
        (
            _event(
                "car",
                sound.dry_car,
                "A car passes",
                "A car driving past.",
                2,
                6,
                spread=0.0,
            ),
            _event(
                "motorbike",
                sound.motorbike,
                "A motorbike passes",
                "A motorbike buzzing past.",
                12,
                30,
                spread=0.0,
            ),
            _event(
                "horn",
                sound.horn,
                "A car horn",
                "A car horn down the street.",
                6,
                18,
            ),
            BRAKES,
            _event(
                "crosswalk",
                sound.crosswalk,
                "A crosswalk signal ticks",
                "A crosswalk's accessible signal ticking while it's safe to cross.",
                25,
                50,
                spread=0.5,
            ),
        ),
    ),
    Ambience(
        "woods",
        "The woods",
        "Deep, dark woods, still but for the wind high in the trees.",
        sound.woods_bed,
        FootstepMix(
            "leaves",
            (
                Patch("dirt", 0.06),
                Patch("mud", 0.04),
                Patch("rocks", 0.04),
                Patch("grass", 0.04),
            ),
        ),
        (
            _event("owl", sound.owl, "An owl hoots", "An owl far off in the trees.", 15, 40),
            _event(
                "woodpecker",
                sound.woodpecker,
                "A woodpecker drums",
                "A woodpecker drumming on a hollow trunk.",
                15,
                40,
            ),
            _event(
                "twig",
                sound.twig_snap,
                "A twig snaps",
                "A twig snapping somewhere nearby.",
                10,
                30,
            ),
            BRANCH,
        ),
    ),
    Ambience(
        "open field",
        "Open field",
        "Wind across wide open grass, with crickets all around.",
        sound.field_bed,
        FootstepMix("grass", (Patch("dirt", 0.05), Patch("sand", 0.03))),
        (
            _event(
                "songbird",
                sound.songbird,
                "A bird sings",
                "A meadow bird singing its sliding song.",
                8,
                20,
            ),
            _event(
                "plane",
                sound.distant_plane,
                "A plane passes overhead",
                "A plane passing high overhead.",
                40,
                90,
                spread=0.0,
            ),
        ),
    ),
    Ambience(
        "station",
        "Transit station",
        "A busy bus and train station, echoing under a high roof.",
        sound.station_bed,
        FootstepMix(
            "concrete", (Patch("tile", 0.06), Patch("metal", 0.04, 2, 4))
        ),
        (
            PA_CHIME,
            _event(
                "train",
                sound.train_arrives,
                "A train pulls in",
                "A train pulling into the station, its brakes squealing.",
                30,
                60,
                spread=0.0,
            ),
            BRAKES,
            _event(
                "door beeps",
                sound.door_beeps,
                "Doors beep",
                "Quick beeps as doors are about to close.",
                20,
                45,
            ),
        ),
    ),
)

# Indoor places: rooms and buildings, each echoing like its room.
_INDOOR = (
    Ambience(
        "big room",
        "Big room",
        "A big, echoing room.",
        sound.big_room_bed,
        FootstepMix("tile", (Patch("concrete", 0.05),)),
        (
            _event(
                "clank",
                sound.clank,
                "Something clanks",
                "Something metal set down far across the room.",
                15,
                35,
                reverb=False,
            ),
        ),
        "indoor",
        Room(1.4, damping=0.5, early=0.5, predelay=0.015, mix=0.3),
    ),
    Ambience(
        "medium room",
        "Medium room",
        "A quiet room.",
        sound.medium_room_bed,
        FootstepMix("wood", (Patch("carpet", 0.06),)),
        (FLOOR_CREAK,),
        "indoor",
        Room(0.6, damping=0.5, early=0.6, predelay=0.008, mix=0.22),
    ),
    Ambience(
        "small room",
        "Small room",
        "A small, close room.",
        sound.small_room_bed,
        FootstepMix("carpet", (Patch("wood", 0.06),)),
        (),
        "indoor",
        Room(0.25, damping=0.6, early=0.7, mix=0.14),
    ),
    Ambience(
        "apartment",
        "Apartment",
        "A fridge humming, with traffic outside.",
        sound.apartment_bed,
        FootstepMix("wood", (Patch("tile", 0.05), Patch("carpet", 0.05))),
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
        "indoor",
        Room(0.4, damping=0.6, early=0.6, predelay=0.005, mix=0.15),
    ),
    Ambience(
        "house",
        "House",
        "A ticking clock in a quiet house.",
        sound.house_bed,
        FootstepMix("carpet", (Patch("wood", 0.06), Patch("tile", 0.04))),
        (FLOOR_CREAK,),
        "indoor",
        Room(0.5, damping=0.55, early=0.6, predelay=0.005, mix=0.18),
    ),
    Ambience(
        "mansion",
        "Mansion",
        "A grand, echoing hall with a grandfather clock.",
        sound.mansion_bed,
        FootstepMix("wood", (Patch("tile", 0.06), Patch("carpet", 0.05))),
        (
            _event(
                "door",
                sound.far_door,
                "A door shuts",
                "A heavy door shutting far down the hall.",
                20,
                45,
                reverb=False,
            ),
            FLOOR_CREAK,
        ),
        "indoor",
        Room(2.0, damping=0.4, early=0.5, predelay=0.03, mix=0.35),
    ),
    Ambience(
        "recording studio",
        "DIY recording studio",
        "A DIY recording studio: a computer fan and a hushed room.",
        sound.studio_bed,
        FootstepMix("carpet", (Patch("concrete", 0.04),)),
        (
            MOUSE,
            TYPING,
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
        "indoor",
        Room(0.15, damping=0.8, early=0.3, mix=0.06),
    ),
    Ambience(
        "programming lab",
        "Programming lab",
        "A programming lab: humming computers, typing, and beeping machines.",
        sound.programming_lab_bed,
        FootstepMix("carpet", (Patch("tile", 0.05),)),
        (
            TYPING,
            MOUSE,
            COMPUTER_BEEPS,
            _event(
                "build",
                sound.build_chime,
                "A build finishes",
                "Two soft rising notes as a build finishes.",
                25,
                60,
            ),
        ),
        "indoor",
        Room(0.5, damping=0.6, early=0.5, predelay=0.006, mix=0.15),
    ),
    Ambience(
        "gymnasium",
        "Gymnasium",
        "A huge, booming gym with a polished wooden court.",
        sound.gym_bed,
        FootstepMix("wood", (Patch("concrete", 0.03),)),
        (
            _event(
                "ball",
                sound.ball_bounce,
                "A ball bounces",
                "A basketball being dribbled down the court.",
                8,
                20,
                spread=0.0,
            ),
            _event(
                "squeak",
                sound.sneaker_squeak,
                "Sneakers squeak",
                "Sneakers squeaking on the court.",
                5,
                14,
            ),
            _event(
                "whistle",
                sound.whistle,
                "A whistle blows",
                "A coach's whistle.",
                25,
                60,
            ),
        ),
        "indoor",
        Room(1.8, damping=0.4, early=0.6, predelay=0.02, mix=0.33),
    ),
    Ambience(
        "stadium",
        "Stadium",
        "An indoor stadium packed with a restless crowd.",
        sound.stadium_bed,
        FootstepMix("concrete", (Patch("metal", 0.05, 2, 4),)),
        (
            _event(
                "cheer",
                sound.cheer,
                "The crowd cheers",
                "The crowd cheering, swelling up and dying back down.",
                15,
                40,
                spread=0.0,
            ),
            _event(
                "air horn",
                sound.air_horn,
                "An air horn",
                "An air horn blaring in the stands.",
                25,
                60,
            ),
            PA_CHIME,
        ),
        "indoor",
        Room(3.0, damping=0.45, early=0.4, predelay=0.06, mix=0.3, width=0.9),
    ),
    Ambience(
        "shop",
        "Shop",
        "A shop: humming freezers, a few quiet shoppers and the checkout.",
        sound.shop_bed,
        FootstepMix("tile", (Patch("carpet", 0.05),)),
        (
            _event(
                "scanner",
                sound.scanner_beep,
                "A checkout beeps",
                "A checkout scanner beeping.",
                8,
                20,
            ),
            _event(
                "door chime",
                sound.door_chime,
                "The door chimes",
                "The shop door's ding-dong chime.",
                20,
                50,
            ),
            _event(
                "cart",
                sound.cart_rattle,
                "A cart rattles",
                "A shopping cart rattling past.",
                12,
                30,
                spread=0.0,
            ),
        ),
        "indoor",
        Room(0.6, damping=0.6, early=0.5, predelay=0.008, mix=0.15),
    ),
)

# Special places: inside vehicles, and places out of the ordinary.
_SPECIAL = (
    Ambience(
        "car",
        "Car interior",
        "Inside a car on the road: the engine, the tyres and the wind.",
        sound.car_bed,
        FootstepMix("carpet"),
        (
            _event(
                "turn signal",
                sound.turn_signal,
                "The turn signal ticks",
                "The car's turn signal ticking.",
                20,
                45,
                spread=0.3,
            ),
            _event(
                "bump",
                sound.road_bump,
                "A bump in the road",
                "The car going over a bump.",
                10,
                30,
                spread=0.0,
            ),
            _event(
                "truck",
                sound.truck_passes,
                "A truck passes",
                "A truck passing outside, muffled by the windows.",
                15,
                35,
                spread=0.0,
            ),
        ),
        "special",
        Room(0.1, damping=0.8, early=0.6, mix=0.06, width=0.4),
    ),
    Ambience(
        "train",
        "Train",
        "Inside a train: a deep rumble and wheels clacking over the rails.",
        sound.train_bed,
        FootstepMix("carpet", (Patch("metal", 0.05, 2, 4),)),
        (
            _event(
                "horn",
                sound.train_horn,
                "The train's horn",
                "The train's horn from far up front.",
                30,
                70,
                spread=0.3,
            ),
            _event(
                "chime",
                sound.cabin_chime,
                "A chime",
                "A soft chime before an announcement.",
                30,
                60,
                spread=0.0,
            ),
        ),
        "special",
        Room(0.35, damping=0.6, early=0.6, mix=0.12, width=0.5),
    ),
    Ambience(
        "airplane",
        "Airplane",
        "Inside an airplane: the steady roar of the engines.",
        sound.airplane_bed,
        FootstepMix("carpet"),
        (
            _event(
                "seatbelt",
                sound.cabin_chime,
                "A cabin chime",
                "The seatbelt sign's soft chime.",
                30,
                70,
                spread=0.0,
            ),
            _event(
                "call",
                sound.call_bell,
                "A call bell",
                "A passenger pressing the call button.",
                25,
                60,
            ),
        ),
        "special",
        Room(0.2, damping=0.8, early=0.5, mix=0.08, width=0.5),
    ),
    Ambience(
        "spaceship",
        "Spaceship",
        "A spaceship: a deep reactor hum and consoles chirping on the bridge.",
        sound.spaceship_bed,
        FootstepMix("metal", (Patch("tile", 0.05),)),
        (
            _event(
                "console",
                sound.console_chirp,
                "A console chirps",
                "A console chirping in buzzy beeps.",
                5,
                14,
            ),
            COMPUTER_BEEPS,
            _event(
                "door",
                sound.door_whoosh,
                "A door slides open",
                "A sliding door hissing open.",
                15,
                40,
            ),
        ),
        "special",
        Room(0.9, damping=0.25, early=0.6, predelay=0.01, mix=0.22),
    ),
    Ambience(
        "science lab",
        "Science laboratory",
        "A science lab: a fume hood, something bubbling, and beeping instruments.",
        sound.science_lab_bed,
        FootstepMix("tile", (Patch("concrete", 0.04),)),
        (
            _event(
                "ready",
                sound.ready_beeps,
                "An instrument beeps",
                "A lab instrument beeping that it's done.",
                10,
                25,
            ),
            COMPUTER_BEEPS,
            _event(
                "glass",
                sound.glass_clink,
                "Glass clinks",
                "Glassware clinking on a bench.",
                10,
                25,
            ),
            _event(
                "centrifuge",
                sound.centrifuge,
                "A centrifuge winds down",
                "A centrifuge's whine falling away.",
                30,
                70,
            ),
        ),
        "special",
        Room(0.7, damping=0.45, early=0.6, predelay=0.008, mix=0.18),
    ),
    Ambience(
        "factory",
        "Factory",
        "A factory: droning machines, a stamping press and a conveyor belt.",
        sound.factory_bed,
        FootstepMix("concrete", (Patch("metal", 0.08, 2, 5), Patch("gravel", 0.02))),
        (
            _event(
                "warning",
                sound.warning_beeps,
                "Warning beeps",
                "A machine's slow warning beeps, like a forklift backing up.",
                12,
                30,
            ),
            _event(
                "steam",
                sound.steam_hiss,
                "Steam hisses",
                "A valve letting off a burst of steam.",
                10,
                25,
            ),
            _event(
                "clang",
                sound.clang,
                "Something clangs",
                "A heavy metal part dropped on the floor.",
                15,
                40,
            ),
        ),
        "special",
        Room(2.5, damping=0.4, early=0.5, predelay=0.04, mix=0.3),
    ),
)

AMBIENCES: dict[str, Ambience] = {
    ambience.name: ambience for ambience in (*_OUTDOOR, *_INDOOR, *_SPECIAL)
}

OUTDOOR = tuple(name for name, a in AMBIENCES.items() if a.category == "outdoor")
INDOOR = tuple(name for name, a in AMBIENCES.items() if a.category == "indoor")
SPECIAL = tuple(name for name, a in AMBIENCES.items() if a.category == "special")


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


def register_ambiences(sounds: SoundRegistry, *names: str) -> None:
    """
    Register built-in ambiences: each one's bed, events and footsteps.
    With no names, registers them all. They're built-ins on the ambience
    bus (footsteps on the footsteps bus), so a game's own sound with the
    same name still wins. Echoes aren't made here: they're made in the
    background once the player is in the room (see reverb_loader.py).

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
        register_footsteps(sounds, *ambience.footsteps.surfaces)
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
                reverb=event.reverb,
            )
        # The bed goes last, so a registered bed means everything else is.
        # Beds never echo: each already sounds like its place.
        sounds.register(
            bed_name(ambience),
            ambience.bed,
            caption=f"{ambience.title} ambience",
            description=ambience.description,
            bus="ambience",
            builtin=True,
            positional=False,
            reverb=False,
        )


# ==================================================================
# Playing
# ==================================================================


class AmbiencePlayer:
    """
    Plays a GameArea's zone: its bed, its events at random times, and
    tells footsteps that follow the zone about it, and the reverb loader
    about its room. A GameArea makes one as area.ambience and updates it
    every frame.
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
        Move into a zone: crossfade to its ambience, say its name,
        switch footsteps that follow the zone to its ground, and start
        getting the room's echoes ready. Setting the zone the player is
        already in does nothing.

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
        self.update_room()

    def update_room(self) -> None:
        """
        Tell the reverb loader which room the player is in, and which
        sounds to get echoes ready for, the ones heard soonest first:
        footsteps on the ground underfoot, the zone's events, then every
        effect the game registered.
        """

        sounds = self.area.app.sounds
        ambience = self.zone
        if ambience is None or ambience.room is None:
            sounds.reverb.set_room(None, None, [])
            return
        surfaces = dict.fromkeys(
            [
                *ambience.footsteps.surfaces,
                *(steps.surface for steps in self.area.all_footsteps()),
            ]
        )
        names = [step_name(kind, surface) for surface in surfaces for kind in KINDS]
        names += [event_name(ambience, event) for event in ambience.events]
        names += [entry.name for entry in sounds.entries() if entry.bus == "effects"]
        entries = [sounds.entry(name) for name in names if sounds.has(name)]
        sounds.reverb.set_room(ambience.slug, ambience.room, entries)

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
        """Stop the ambience at once, forget the zone and leave its room."""
        if self.bed is not None:
            self.bed.stop()
        self.bed = None
        self.zone = None
        self.waits = []
        self.area.app.sounds.reverb.set_room(None, None, [])
