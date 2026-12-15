"""Tests for the sound cache, using a temporary folder instead of ~/.soundstage."""

import numpy as np
import pytest

from soundstage_games import App
from soundstage_games.cache import (
    SoundCache,
    file_name,
    recipe_fingerprint,
    wave_key,
)

made = []


def counted_blip(synth, seed):
    made.append(seed)
    return synth.finish(synth.noise(0.05, seed), 0.3)


def other_blip(synth, seed):
    return synth.finish(synth.tone(440, 0.05), 0.3)


@pytest.fixture(autouse=True)
def forget_made():
    made.clear()


def start_game(folder, title="Cache Test", sample_rate=44100, builtin=False):
    game = App(title, headless=True, cache_folder=folder, sample_rate=sample_rate)
    game.sounds.register("blip", counted_blip, variants=3, builtin=builtin)
    game.start()
    return game


def wave_of(game, name, variant=0):
    return game.mixer._sources[name][0][variant]


# ---------- keys and names ----------


def test_file_names_are_safe():
    assert file_name("Sound Demo") == "sound-demo"
    assert file_name("  The Dragon's Game! 2 ") == "the-dragon-s-game-2"
    assert file_name("!!!") == "game"


def test_keys_change_with_seed_and_sample_rate():
    fingerprint = recipe_fingerprint(counted_blip)
    key = wave_key(fingerprint, 1, 44100)
    assert key == wave_key(fingerprint, 1, 44100)
    assert key != wave_key(fingerprint, 2, 44100)
    assert key != wave_key(fingerprint, 1, 48000)


def test_keys_change_with_the_recipe():
    assert recipe_fingerprint(counted_blip) != recipe_fingerprint(other_blip)


def test_things_without_code_are_not_fingerprinted():
    class Maker:
        def __call__(self, synth, seed):
            return np.zeros(10)

    assert recipe_fingerprint(Maker()) is None


# ---------- caching ----------


def test_second_start_reads_instead_of_making(tmp_path):
    first = start_game(tmp_path)
    assert made == [0, 1, 2]
    first_waves = [wave_of(first, "blip", n) for n in range(3)]
    first.shutdown()

    made.clear()
    second = start_game(tmp_path)
    assert made == []
    for number in range(3):
        assert np.array_equal(wave_of(second, "blip", number), first_waves[number])
    assert second.sounds.cache.reused == 3
    second.shutdown()


def test_cached_waves_play(tmp_path):
    start_game(tmp_path).shutdown()
    game = start_game(tmp_path)
    assert game.sounds.play("blip").is_playing
    game.shutdown()


def test_new_sample_rate_makes_fresh_waves(tmp_path):
    start_game(tmp_path).shutdown()
    made.clear()
    game = start_game(tmp_path, sample_rate=22050)
    assert made == [0, 1, 2]
    game.shutdown()


def test_game_and_built_in_sounds_get_their_own_files(tmp_path):
    game = App("Sound Demo", headless=True, cache_folder=tmp_path)
    game.sounds.register("door.open", counted_blip)
    game.sounds.register("footstep.walk.grass", counted_blip, builtin=True)
    game.start()
    names = sorted(path.name for path in tmp_path.iterdir())
    assert names == [
        "builtin-footstep.npz",
        "builtin-mono.npz",
        "builtin-ui.npz",
        "game-sound-demo.npz",
    ]
    game.shutdown()


def test_old_waves_are_dropped(tmp_path):
    start_game(tmp_path).shutdown()
    game = App("Cache Test", headless=True, cache_folder=tmp_path)
    game.sounds.register("blip", counted_blip, variants=1)
    game.start()
    with np.load(tmp_path / "game-cache-test.npz") as file:
        assert len(file.files) == 1
    game.shutdown()


def test_sounds_registered_late_are_cached_too(tmp_path):
    game = start_game(tmp_path)
    game.sounds.register("late", other_blip)
    game.shutdown()
    with np.load(tmp_path / "game-cache-test.npz") as file:
        assert len(file.files) == 4


def test_unchanged_cache_is_not_rewritten(tmp_path):
    start_game(tmp_path).shutdown()
    path = tmp_path / "game-cache-test.npz"
    before = path.stat().st_mtime_ns
    start_game(tmp_path).shutdown()
    assert path.stat().st_mtime_ns == before


def test_broken_cache_file_is_ignored(tmp_path, capsys):
    (tmp_path / "game-cache-test.npz").write_bytes(b"not a zip file")
    game = start_game(tmp_path)
    assert made == [0, 1, 2]
    assert "unreadable" in capsys.readouterr().out
    game.shutdown()
    made.clear()
    start_game(tmp_path).shutdown()
    assert made == []


def test_unwritable_cache_does_not_crash(tmp_path, capsys):
    blocker = tmp_path / "blocked"
    blocker.write_text("a file where the folder should be")
    game = start_game(blocker)
    assert made == [0, 1, 2]
    assert "couldn't save" in capsys.readouterr().out
    game.shutdown()


def test_headless_games_skip_the_cache_unless_given_a_folder():
    game = App("No Cache", headless=True)
    assert game.sounds.cache is None
    game.sounds.register("blip", counted_blip)
    game.start()
    assert made == [0]
    game.shutdown()


def test_make_all_keeps_others_only_when_asked(tmp_path):
    cache = SoundCache(tmp_path)
    cache.make_all("test", {"ka": lambda: np.zeros(4)})
    cache.make_all("test", {"kb": lambda: np.ones(4)}, keep_others=True)
    with np.load(tmp_path / "test.npz") as file:
        assert sorted(file.files) == ["ka", "kb"]
    cache.make_all("test", {"kb": lambda: np.ones(4)})
    with np.load(tmp_path / "test.npz") as file:
        assert file.files == ["kb"]
