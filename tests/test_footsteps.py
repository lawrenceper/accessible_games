"""Tests for the built-in footsteps and the Footsteps class."""

import numpy as np
import pytest

from soundstage_games import App, Footsteps, register_footsteps
from soundstage_games.footstep_sounds import KINDS, PEAKS, SURFACES
from soundstage_games.synth import Synth


@pytest.fixture
def app():
    game = App("Test Game", headless=True)
    game.start()
    yield game
    game.shutdown()


def test_there_are_at_least_fifteen_surfaces():
    assert len(SURFACES) >= 15


@pytest.mark.parametrize("surface", list(SURFACES))
def test_every_surface_makes_clean_steps_of_every_kind(surface):
    synth = Synth()
    recipe, description = SURFACES[surface]
    assert description
    for number, kind in enumerate(KINDS):
        wave = recipe(synth, number * 1000)
        assert wave.ndim == 1
        assert np.isfinite(wave).all()
        assert np.max(np.abs(wave)) <= PEAKS[kind] + 1e-6
        assert 0.1 < len(wave) / synth.sample_rate < 1.0


def test_the_same_seed_makes_the_same_step_and_variants_differ():
    synth = Synth()
    recipe = SURFACES["snow"][0]
    assert np.array_equal(recipe(synth, 3), recipe(synth, 3))
    assert not np.array_equal(recipe(synth, 3), recipe(synth, 4))


def test_registering_some_surfaces_names_walk_run_and_land(app):
    register_footsteps(app.sounds, "grass", "ice")
    for surface in ("grass", "ice"):
        for kind in KINDS:
            assert app.sounds.has(f"footstep.{kind}.{surface}")
    assert not app.sounds.has("footstep.walk.wood")
    assert app.sounds.entry("footstep.run.ice").caption == "Running on ice"


def test_an_unknown_surface_explains_the_choices(app):
    with pytest.raises(ValueError, match="gravel"):
        register_footsteps(app.sounds, "lava")


def test_a_games_own_step_wins_over_the_built_in(app):
    app.sounds.register("footstep.walk.wood", lambda synth, seed: synth.tone(100, 0.1))
    register_footsteps(app.sounds, "wood")
    assert not app.sounds.entry("footstep.walk.wood").builtin


def test_walking_steps_right_away_then_at_its_pace(app):
    steps = Footsteps(app.sounds, "grass")
    steps.walk(0.5)
    steps.update(0.01)
    assert app.mixer.history == ["footstep.walk.grass"]
    steps.update(0.4)
    assert len(app.mixer.history) == 1
    steps.update(0.1)
    assert len(app.mixer.history) == 2


def test_running_while_walking_switches_from_the_next_step(app):
    steps = Footsteps(app.sounds, "wood")
    steps.walk(0.5)
    steps.update(0.01)
    steps.update(0.1)
    steps.run(0.3)
    steps.update(0.3)
    assert app.mixer.history == ["footstep.walk.wood", "footstep.run.wood"]


def test_stop_ends_the_steps_and_walking_again_steps_at_once(app):
    steps = Footsteps(app.sounds)
    steps.walk(0.5)
    steps.update(0.01)
    steps.stop()
    steps.update(5.0)
    assert len(app.mixer.history) == 1
    steps.walk(0.5)
    steps.update(0.01)
    assert len(app.mixer.history) == 2


def test_set_surface_changes_the_next_step(app):
    steps = Footsteps(app.sounds, "grass")
    steps.walk(0.5)
    steps.update(0.01)
    steps.set_surface("mud")
    steps.update(0.5)
    assert app.mixer.history == ["footstep.walk.grass", "footstep.walk.mud"]


def test_feet_alternate_left_and_right(app, monkeypatch):
    pans = []
    real_play = app.sounds.play

    def play(name, pan=0.0, **options):
        pans.append(pan)
        return real_play(name, pan=pan, **options)

    monkeypatch.setattr(app.sounds, "play", play)
    steps = Footsteps(app.sounds, "concrete")
    steps.walk(0.5)
    for _ in range(4):
        steps.update(0.5)
    assert pans[0] < 0 < pans[1]
    assert pans[2] < 0 < pans[3]


def test_on_step_is_called_for_each_step(app):
    landed = []
    steps = Footsteps(app.sounds, on_step=lambda: landed.append(1))
    steps.run(0.25)
    for _ in range(4):
        steps.update(0.25)
    assert len(landed) == 4


def test_land_plays_a_landing(app):
    steps = Footsteps(app.sounds, "sand")
    steps.land()
    assert app.mixer.history == ["footstep.land.sand"]


def test_a_game_can_time_its_own_steps(app):
    steps = Footsteps(app.sounds, "tile")
    steps.step(gait="run")
    steps.step()
    assert app.mixer.history == ["footstep.run.tile", "footstep.walk.tile"]
    assert steps.steps_taken == 2


def test_a_step_can_be_quieter(app, monkeypatch):
    volumes = []
    real_play = app.sounds.play

    def play(name, volume=1.0, **options):
        volumes.append(volume)
        return real_play(name, volume=volume, **options)

    monkeypatch.setattr(app.sounds, "play", play)
    steps = Footsteps(app.sounds, "tile", volume=0.8)
    steps.step(volume=0.5)
    assert volumes[0] <= 0.4 + 1e-9
