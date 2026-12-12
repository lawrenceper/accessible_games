"""Tests for the sound registry, run headless on SDL's dummy audio driver."""

import wave

import numpy as np
import pygame
import pytest

from soundstage_games import App
from soundstage_games.mixer import to_stereo_int16


@pytest.fixture
def app():
    game = App("Sounds Test", headless=True)
    yield game
    game.shutdown()


def blip(synth, seed):
    return synth.finish(synth.tone(880, 0.1), 0.3)


def noisy(synth, seed):
    return synth.finish(synth.noise(0.1, seed), 0.3)


def played_wave(app, name, variant):
    return pygame.sndarray.array(app.mixer._sounds[name][variant])


def test_registered_sounds_play_by_name(app):
    app.sounds.register("ui.menu.move", blip, bus="ui")
    app.start()
    handle = app.sounds.play("ui.menu.move")
    assert handle.is_playing
    assert handle.bus == "ui"
    assert app.mixer.history[-1] == "ui.menu.move"


def test_sounds_are_made_when_the_game_starts(app):
    made = []

    def counting(synth, seed):
        made.append(seed)
        return blip(synth, seed)

    app.sounds.register("blip", counting)
    assert made == []
    app.start()
    assert made == [0]


def test_sounds_registered_after_start_are_made_right_away(app):
    app.start()
    app.sounds.register("late", blip)
    assert app.sounds.play("late").is_playing


def test_arrays_files_and_lists_work_too(app, tmp_path):
    path = tmp_path / "click.wav"
    with wave.open(str(path), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(44100)
        file.writeframes((np.ones(2205) * 1000).astype(np.int16).tobytes())

    app.sounds.register("array", np.zeros(4410))
    app.sounds.register("file", path)
    app.sounds.register("pair", [np.zeros(4410), path])
    app.start()
    assert app.mixer.variant_count("array") == 1
    assert app.mixer.variant_count("file") == 1
    assert app.mixer.variant_count("pair") == 2
    assert app.sounds.play("file").is_playing


def test_registered_volume_and_play_volume_multiply(app):
    app.sounds.register("quiet", blip, volume=0.5)
    app.start()
    handle = app.sounds.play("quiet", volume=0.5, pan=1.0)
    assert handle.volume == 0.25
    assert handle.levels == pytest.approx((0.0, 0.25))


def test_play_passes_loop_and_fade(app):
    app.sounds.register("hum", blip, bus="ambience")
    app.start()
    handle = app.sounds.play("hum", loop=True, fade_in=0.2)
    assert handle.loop
    assert handle.bus == "ambience"


def test_captions_and_descriptions_are_kept(app):
    app.sounds.register(
        "door.open", blip, caption="Door opens", description="A creaky door."
    )
    entry = app.sounds.entry("door.open")
    assert entry.caption == "Door opens"
    assert entry.description == "A creaky door."
    assert entry.bus == "effects"


def test_entries_keep_registration_order(app):
    app.sounds.register("b.second", blip)
    app.sounds.register("a.third", blip)
    names = [entry.name for entry in app.sounds.entries()]
    assert names[-2:] == ["b.second", "a.third"]


def test_unknown_sound_is_an_error(app):
    app.start()
    with pytest.raises(KeyError):
        app.sounds.play("nope")
    with pytest.raises(KeyError):
        app.sounds.entry("nope")


def test_playing_before_the_game_starts_says_why(app):
    app.sounds.register("blip", blip)
    with pytest.raises(RuntimeError, match="only made when the game starts"):
        app.sounds.play("blip")


def test_unknown_bus_is_an_error(app):
    with pytest.raises(ValueError):
        app.sounds.register("blip", blip, bus="loud")


def test_variants_need_a_recipe(app):
    with pytest.raises(ValueError):
        app.sounds.register("blip", np.zeros(100), variants=3)
    with pytest.raises(ValueError):
        app.sounds.register("blip", blip, variants=0)


# ---------- variants ----------


def test_variants_use_their_own_seeds(app):
    app.sounds.register("step", noisy, variants=3, seed=10)
    app.start()
    waves = [played_wave(app, "step", number) for number in range(3)]
    assert not np.array_equal(waves[0], waves[1])
    assert not np.array_equal(waves[1], waves[2])
    # The second variant is made with seed 11, the base seed plus one.
    expected = to_stereo_int16(noisy(app.synth, 11), 44100, 44100)
    assert np.array_equal(waves[1], expected)


def test_variants_never_repeat_recent_ones(app):
    app.sounds.register("step", noisy, variants=5)
    app.start()
    picks = [app.sounds._pick_variant("step") for _ in range(300)]
    for one, two, three in zip(picks, picks[1:], picks[2:]):
        assert three not in (one, two)
    assert set(picks) == set(range(5))


def test_two_variants_take_turns(app):
    app.sounds.register("tick", noisy, variants=2)
    app.start()
    picks = [app.sounds._pick_variant("tick") for _ in range(10)]
    assert picks in ([0, 1] * 5, [1, 0] * 5)


def test_one_variant_always_plays_the_same(app):
    app.sounds.register("blip", blip)
    app.start()
    assert {app.sounds._pick_variant("blip") for _ in range(10)} == {0}


# ---------- replacing sounds ----------


def test_registering_again_replaces(app):
    app.sounds.register("blip", np.zeros(100), caption="old")
    app.sounds.register("blip", blip, caption="new")
    app.start()
    assert app.sounds.entry("blip").caption == "new"
    assert played_wave(app, "blip", 0).any()


def test_a_game_can_replace_a_built_in(app):
    app.sounds.register("ui.app.ready", blip, caption="Spooky ready", bus="ui")
    assert app.sounds.entry("ui.app.ready").caption == "Spooky ready"


def test_a_built_in_never_replaces_the_games_sound(app):
    app.sounds.register("ui.menu.move", blip, caption="Game's own")
    app.sounds.register("ui.menu.move", noisy, caption="Built in", builtin=True)
    assert app.sounds.entry("ui.menu.move").caption == "Game's own"


def test_the_ready_chime_is_a_registered_built_in(app):
    entry = app.sounds.entry("ui.app.ready")
    assert entry.builtin
    assert entry.bus == "ui"
    assert entry.caption


def test_lambdas_from_one_spot_never_share_a_cache_entry(tmp_path):
    from soundstage_games import App

    def register_tones(app):
        for freq in (300, 600):
            app.sounds.register(
                f"tone.{freq}", lambda synth, seed, f=freq: synth.tone(f, 0.1)
            )

    for _ in range(2):  # the second time reads from the cache
        app = App("Lambda Test", headless=True, cache_folder=tmp_path)
        register_tones(app)
        app.start()
        low = app.mixer._sounds["tone.300"][0].get_raw()
        high = app.mixer._sounds["tone.600"][0].get_raw()
        app.shutdown()
        assert low != high


def test_play_can_ask_for_the_muffled_copy():
    from soundstage_games import App

    app = App("Muffle Test", headless=True)
    app.sounds.register("thud", lambda synth, seed: synth.tone(2000, 0.3))
    app.sounds.register("blip", lambda synth, seed: synth.tone(2000, 0.3), bus="ui")
    app.start()
    muffled = app.sounds.play("thud", muffled=True)
    assert muffled._sound is app.mixer._muffled["thud"][0]
    clear = app.sounds.play("blip", muffled=True)
    assert clear._sound is app.mixer._sounds["blip"][0]
    app.shutdown()
