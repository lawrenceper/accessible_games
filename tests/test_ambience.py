"""Tests for ambiences, zones and footsteps that follow them."""

import random

import numpy as np
import pytest

from soundstage_games import (
    AMBIENCES,
    INDOOR,
    OUTDOOR,
    SPECIAL,
    App,
    GameArea,
    SoundTutorial,
    register_ambiences,
)
from soundstage_games.ambience import bed_name, event_name, get_ambience
from soundstage_games.ambience_sounds import BED_SECONDS
from soundstage_games.footstep_sounds import SURFACES
from soundstage_games.footsteps import step_name
from soundstage_games.mixer import room_copy_name
from soundstage_games.synth import Synth

FRAME = 1 / 60

NAMES = [
    "river",
    "snowy weather",
    "forest",
    "mountain",
    "rainy weather",
    "city",
    "rainy city",
    "thunder with rain",
    "windy weather",
    "park",
    "busy street",
    "woods",
    "open field",
    "station",
    "big room",
    "medium room",
    "small room",
    "apartment",
    "house",
    "mansion",
    "recording studio",
    "programming lab",
    "gymnasium",
    "stadium",
    "shop",
    "car",
    "train",
    "airplane",
    "spaceship",
    "science lab",
    "factory",
]


@pytest.fixture
def app():
    game = App("Zones", headless=True)
    game.start()
    yield game
    game.shutdown()


@pytest.fixture
def area(app):
    area = GameArea("Zones")
    app.push(area)
    app.speaker.history.clear()
    return area


def run(app, seconds):
    for _ in range(round(seconds / FRAME)):
        app.step(FRAME)


# ---------- the table ----------


def test_every_asked_for_ambience_is_built_in():
    assert list(AMBIENCES) == NAMES


def test_outdoor_indoor_and_special_split():
    assert set(OUTDOOR) | set(INDOOR) | set(SPECIAL) == set(NAMES)
    assert not set(OUTDOOR) & set(INDOOR)
    assert not set(INDOOR) & set(SPECIAL)
    assert "forest" in OUTDOOR
    assert "mansion" in INDOOR
    assert len(OUTDOOR) == 14
    assert len(INDOOR) == 11
    assert len(SPECIAL) == 6


@pytest.mark.parametrize(
    ("name", "category"),
    [
        ("park", "outdoor"),
        ("busy street", "outdoor"),
        ("woods", "outdoor"),
        ("open field", "outdoor"),
        ("station", "outdoor"),
        ("programming lab", "indoor"),
        ("gymnasium", "indoor"),
        ("stadium", "indoor"),
        ("shop", "indoor"),
        ("car", "special"),
        ("train", "special"),
        ("airplane", "special"),
        ("spaceship", "special"),
        ("science lab", "special"),
        ("factory", "special"),
    ],
)
def test_new_ambiences_are_in_their_categories(name, category):
    assert AMBIENCES[name].category == category


@pytest.mark.parametrize(
    "name", ["programming lab", "science lab", "spaceship", "factory"]
)
def test_labs_spaceship_and_factory_beep(name):
    events = AMBIENCES[name].events
    assert any(
        "beep" in event.caption.lower() or "chirp" in event.caption.lower()
        for event in events
    )


def test_every_footstep_surface_is_used_somewhere():
    used = {s for a in AMBIENCES.values() for s in a.footsteps.surfaces}
    assert used == set(SURFACES)


def test_every_mix_uses_built_in_surfaces():
    for ambience in AMBIENCES.values():
        for surface in ambience.footsteps.surfaces:
            assert surface in SURFACES


def test_patches_are_sensible():
    for ambience in AMBIENCES.values():
        for patch in ambience.footsteps.patches:
            assert 0 < patch.chance < 0.5
            assert 1 <= patch.shortest <= patch.longest


def test_places_with_walls_echo_and_outdoor_ones_dont():
    for ambience in AMBIENCES.values():
        assert (ambience.room is not None) == (ambience.category != "outdoor")


def test_snow_is_sometimes_ice():
    mix = AMBIENCES["snowy weather"].footsteps
    assert mix.main == "snow"
    assert "ice" in mix.surfaces


def test_a_forest_is_sometimes_rocks():
    mix = AMBIENCES["forest"].footsteps
    assert mix.main == "grass"
    assert "rocks" in mix.surfaces


def test_the_stadium_echoes_longest_and_the_studio_least():
    rooms = {name: AMBIENCES[name].room for name in INDOOR}
    assert max(rooms, key=lambda n: rooms[n].rt60) == "stadium"
    assert min(rooms, key=lambda n: rooms[n].mix) == "recording studio"


def test_a_car_hardly_echoes_and_a_factory_booms():
    assert AMBIENCES["car"].room.rt60 < 0.2
    assert AMBIENCES["factory"].room.rt60 > 2


def test_unknown_ambience_is_refused():
    with pytest.raises(ValueError):
        get_ambience("volcano")


def test_titles_are_spoken_words():
    assert AMBIENCES["thunder with rain"].title == "Thunder with rain"
    assert AMBIENCES["recording studio"].title == "DIY recording studio"
    assert AMBIENCES["car"].title == "Car interior"
    assert AMBIENCES["station"].title == "Transit station"
    assert AMBIENCES["science lab"].title == "Science laboratory"


# ---------- the sounds ----------


@pytest.mark.parametrize("name", NAMES)
def test_every_bed_is_a_clean_stereo_loop(name):
    synth = Synth()
    wave = AMBIENCES[name].bed(synth, 0)
    assert wave.ndim == 2 and wave.shape[1] == 2
    assert len(wave) == synth.length(BED_SECONDS)
    assert np.isfinite(wave).all()
    assert np.max(np.abs(wave)) <= 1.0


@pytest.mark.parametrize(
    "event",
    sorted(
        {e.name + "|" + a.name: e for a in AMBIENCES.values() for e in a.events}.items()
    ),
    ids=lambda item: item[0],
)
def test_every_event_is_clean(event):
    synth = Synth()
    wave = event[1].recipe(synth, 3)
    assert np.isfinite(wave).all()
    assert 0 < np.max(np.abs(wave)) <= 1.0
    assert len(wave) / synth.sample_rate < 10


def test_registering_makes_bed_events_and_footsteps(app):
    register_ambiences(app.sounds, "mansion")
    mansion = AMBIENCES["mansion"]
    assert app.sounds.entry(bed_name(mansion)).bus == "ambience"
    for event in mansion.events:
        assert app.sounds.has(event_name(mansion, event))
    assert app.sounds.has(step_name("walk", "tile"))


def test_registering_makes_no_echoes_up_front(app):
    register_ambiences(app.sounds, "mansion")
    assert not [e.name for e in app.sounds.entries() if "@" in e.name]
    assert not [e.name for e in app.sounds.entries() if ".footstep." in e.name]


def test_beds_never_echo(app):
    register_ambiences(app.sounds, "gymnasium")
    assert not app.sounds.entry("ambience.gymnasium").reverb
    assert app.sounds.entry("ambience.gymnasium.ball").reverb


def test_events_with_their_own_echo_keep_it(app):
    register_ambiences(app.sounds, "mansion", "big room")
    assert not app.sounds.entry("ambience.mansion.door").reverb
    assert not app.sounds.entry("ambience.big-room.clank").reverb
    assert app.sounds.entry("ambience.mansion.creak").reverb


def test_ambience_sounds_are_not_positional(app):
    register_ambiences(app.sounds, "city")
    assert not app.sounds.entry("ambience.city").positional
    assert not app.sounds.entry("ambience.city.car").positional


def test_outdoor_zones_have_no_room(app, area):
    area.set_zone("forest")
    assert app.sounds.reverb.room is None


def test_each_ambience_gets_its_own_cache_file(app):
    register_ambiences(app.sounds, "rainy city")
    entry = app.sounds.entry("ambience.rainy-city.car")
    assert app.sounds._cache_file(entry) == "builtin-ambience-rainy-city"


# ---------- zones ----------


def test_set_zone_plays_the_bed_and_says_the_zone(app, area):
    area.set_zone("forest")
    assert app.mixer.last == "ambience.forest"
    assert area.ambience.bed.is_playing
    assert app.speaker.history == ["Forest"]
    assert area.zone == "forest"


def test_the_same_zone_twice_does_nothing(app, area):
    area.set_zone("forest")
    area.set_zone("forest")
    assert app.speaker.history == ["Forest"]


def test_a_new_zone_replaces_the_old_one(app, area):
    area.set_zone("forest")
    first = area.ambience.bed
    area.set_zone("city")
    assert area.ambience.bed is not first
    assert app.speaker.last == "City"


def test_announce_false_is_quiet(app, area):
    area.set_zone("river", announce=False)
    assert app.speaker.history == []


def test_no_zone_is_silence(app, area):
    area.set_zone("forest")
    bed = area.ambience.bed
    area.set_zone(None, fade=0)
    assert area.zone is None
    assert not bed.is_playing


def test_events_play_now_and_then(app, area):
    area.set_zone("forest")
    run(app, 20)
    assert "ambience.forest.bird" in app.mixer.history


def test_no_events_while_paused(app, area):
    area.set_zone("forest")
    area.pause()
    app.mixer.history.clear()
    run(app, 20)
    assert "ambience.forest.bird" not in app.mixer.history


def test_pausing_pauses_the_bed(app, area):
    area.set_zone("river")
    area.pause()
    assert area.ambience.bed.paused


def test_quitting_stops_the_ambience(app, area):
    area.set_zone("river")
    bed = area.ambience.bed
    area.quit_game()
    assert not bed.is_playing
    assert area.zone is None


# ---------- footsteps in zones ----------


def test_footsteps_with_no_surface_follow_the_zone(app, area):
    steps = area.footsteps()
    area.set_zone("snowy weather")
    assert steps.following
    assert steps.surface == "snow"


def test_footsteps_made_in_a_zone_start_on_its_ground(app, area):
    area.set_zone("city")
    steps = area.footsteps()
    assert steps.surface == "concrete"


def test_footsteps_with_a_surface_ignore_the_zone(app, area):
    steps = area.footsteps("metal")
    area.set_zone("forest")
    assert not steps.following
    assert steps.surface == "metal"


def test_set_surface_stops_following(app, area):
    steps = area.footsteps()
    area.set_zone("forest")
    steps.set_surface("wood")
    area.set_zone("city")
    assert steps.surface == "wood"


def test_snow_has_patches_of_ice(app, area):
    steps = area.footsteps()
    steps._rng = random.Random(4)
    area.set_zone("snowy weather")
    surfaces = []
    for _ in range(300):
        steps.step()
        surfaces.append(steps.surface)
    ice = surfaces.count("ice")
    assert 0.05 * 300 < ice < 0.6 * 300
    assert surfaces.count("snow") > ice


def test_a_patch_lasts_a_few_steps_in_a_row(app, area):
    steps = area.footsteps()
    steps._rng = random.Random(9)
    area.set_zone("snowy weather")
    surfaces = []
    for _ in range(400):
        steps.step()
        surfaces.append(steps.surface)
    runs, length = [], 0
    for surface in surfaces:
        if surface == "ice":
            length += 1
        elif length:
            runs.append(length)
            length = 0
    assert runs
    assert all(run_length >= 2 for run_length in runs)


def test_a_patch_is_captioned_when_it_starts(app, area):
    captions = []
    app.sounds.on_caption = captions.append
    steps = area.footsteps()
    steps._rng = random.Random(4)
    area.set_zone("snowy weather")
    for _ in range(300):
        steps.step()
    assert "Walking on ice" in captions
    assert "Walking on snow" in captions


def test_indoor_steps_echo_once_their_echo_is_ready(app, area):
    area.footsteps()
    area.set_zone("small room")
    app.sounds.reverb.wait()
    name = step_name("walk", "carpet")
    handle = app.sounds.play(name)
    assert handle.name == name
    assert handle.echo.name == room_copy_name(name, "small-room")
    assert app.mixer.last == name


def test_indoor_landing_echoes_too(app, area):
    area.footsteps()
    area.set_zone("small room")
    app.sounds.reverb.wait()
    name = step_name("land", "carpet")
    assert app.sounds.play(name).echo.name == room_copy_name(name, "small-room")


def test_outdoor_steps_are_plain(app, area):
    steps = area.footsteps()
    area.set_zone("forest")
    steps.step()
    assert app.mixer.last == step_name("walk", steps.surface)
    assert not app.mixer.has(room_copy_name(step_name("walk", "grass"), "forest"))


# ---------- the sound tutorial ----------


def test_the_tutorial_teaches_beds_but_not_echoing_steps(app):
    register_ambiences(app.sounds, "house")
    tutorial = SoundTutorial()
    app.push(tutorial)
    names = [entry.name for entry in tutorial.chosen_entries()]
    assert "ambience.house" in names
    assert not [name for name in names if ".footstep." in name]
