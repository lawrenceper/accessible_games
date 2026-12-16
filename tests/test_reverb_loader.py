"""Tests for the background reverb loader and the Reverb setting."""

import numpy as np
import pytest
from scipy.io import wavfile

from soundstage_games import App, GameArea, reverb_loader
from soundstage_games.footsteps import step_name
from soundstage_games.mixer import (
    ECHO_BOOST,
    ECHO_LEAN,
    loop_copy_name,
    pan_volumes,
    room_copy_name,
    wrap_loop,
)
from soundstage_games.reverb_loader import (
    DEFAULT_MODE,
    MODES,
    ROOM_VARIANTS,
    Room,
    echo,
)
from soundstage_games.settings import ListSetting
from soundstage_games.soundstage_settings import REVERB, REVERB_VOLUME
from soundstage_games.synth import Synth


def knock(synth, seed):
    return synth.finish(synth.tone(300 + seed, 0.1) * synth.envelope(0.1, 40), 0.5)


@pytest.fixture
def app():
    game = App("Rooms", headless=True)
    game.sounds.register("door", knock, bus="effects", variants=5)
    game.sounds.register("blip", knock, bus="ui")
    game.start()
    yield game
    game.shutdown()


@pytest.fixture
def area(app):
    area = GameArea("Rooms")
    app.push(area)
    return area


def copy(name, room="small-room"):
    return room_copy_name(name, room)


# ---------- the setting ----------


def test_the_setting_is_a_combo_box_of_three_choices(app):
    setting = app.soundstage_settings.get(REVERB)
    assert isinstance(setting, ListSetting)
    assert setting.options == list(MODES) == ["ambience", "all", "off"]
    assert setting.labels == ["Ambience only", "Ambience and game sounds", "Off"]
    assert setting.group == "Audio"


def test_the_default_echoes_everything(app):
    assert DEFAULT_MODE == "all"
    assert app.soundstage_settings[REVERB] == "all"
    assert app.sounds.reverb.mode == "all"


def test_changing_the_setting_reaches_the_loader(app):
    app.soundstage_settings.get(REVERB).set_value("off")
    assert app.sounds.reverb.mode == "off"


def test_an_unknown_mode_is_refused(app):
    with pytest.raises(ValueError):
        app.sounds.reverb.set_mode("cathedral")


# ---------- what echoes ----------


def test_effects_echo_in_a_room(app, area):
    area.set_zone("small room")
    app.sounds.reverb.wait()
    assert app.mixer.has(copy("door"))
    assert app.sounds.play("door").echo.name == copy("door")


def test_history_still_logs_the_sound_by_its_own_name(app, area):
    area.set_zone("small room")
    app.sounds.reverb.wait()
    app.sounds.play("door")
    assert app.mixer.last == "door"


def test_sounds_play_dry_until_their_echo_is_handed_over(app, area):
    area.set_zone("small room")
    # The thread may be done, but nothing is handed over until update.
    assert app.sounds.play("door").echo is None
    app.sounds.reverb.wait()
    assert app.sounds.play("door").echo.name == copy("door")


def test_interface_sounds_never_echo(app, area):
    area.set_zone("small room")
    app.sounds.reverb.wait()
    assert not app.mixer.has(copy("blip"))
    assert app.sounds.play("blip").echo is None


def test_mono_assist_sounds_never_echo(app, area):
    area.set_zone("small room")
    app.sounds.reverb.wait()
    assert not app.sounds.entry("mono.sonar").reverb
    assert not app.mixer.has(copy("mono.sonar"))


def test_reverb_false_keeps_a_sound_dry(app, area):
    app.sounds.register("loop", knock, bus="effects", reverb=False)
    area.set_zone("small room")
    app.sounds.reverb.wait()
    assert not app.mixer.has(copy("loop"))


def test_ambience_only_echoes_events_but_not_footsteps_or_effects(app, area):
    app.soundstage_settings.get(REVERB).set_value("ambience")
    area.footsteps()
    area.set_zone("apartment")
    app.sounds.reverb.wait()
    room = "apartment"
    assert app.mixer.has(copy("ambience.apartment.door", room))
    assert not app.mixer.has(copy(step_name("walk", "wood"), room))
    assert not app.mixer.has(copy("door", room))


def test_all_echoes_footsteps_and_effects_too(app, area):
    area.footsteps()
    area.set_zone("apartment")
    app.sounds.reverb.wait()
    room = "apartment"
    assert app.mixer.has(copy(step_name("walk", "wood"), room))
    assert app.mixer.has(copy("door", room))
    assert app.mixer.has(copy("ambience.apartment.pipes", room))


def test_off_makes_and_loads_nothing(app, area):
    app.soundstage_settings.get(REVERB).set_value("off")
    area.footsteps()
    area.set_zone("mansion")
    app.sounds.reverb.wait()
    assert app.sounds.reverb._thread is None
    assert not [name for name in app.mixer._sources if "@" in name]
    assert app.sounds.play("door").echo is None


def test_turning_reverb_back_on_indoors_gets_echoes_ready(app, area):
    app.soundstage_settings.get(REVERB).set_value("off")
    area.set_zone("small room")
    app.soundstage_settings.get(REVERB).set_value("all")
    app.sounds.reverb.wait()
    assert app.mixer.has(copy("door"))


def test_turning_reverb_off_plays_dry_at_once(app, area):
    area.set_zone("small room")
    app.sounds.reverb.wait()
    app.soundstage_settings.get(REVERB).set_value("off")
    assert app.sounds.play("door").echo is None


def test_outdoors_nothing_echoes(app, area):
    area.set_zone("forest")
    app.sounds.reverb.wait()
    assert app.sounds.play("door").echo is None
    assert not [name for name in app.mixer._sources if "@" in name]


# ---------- on demand ----------


def test_a_sound_not_asked_for_is_made_the_first_time_it_plays(app, area):
    area.set_zone("small room")
    app.sounds.reverb.wait()
    app.sounds.register("late", knock, bus="effects")
    assert app.sounds.play("late").echo is None
    app.sounds.reverb.wait()
    assert app.sounds.play("late").echo.name == copy("late")


def test_footsteps_on_ground_the_game_picked_echo_too(app, area):
    steps = area.footsteps("metal")
    area.set_zone("small room")
    app.sounds.reverb.wait()
    steps.step()
    assert app.sounds.play(step_name("walk", "metal")).echo.name == copy(
        step_name("walk", "metal")
    )


def test_registering_a_sound_again_drops_its_old_echo(app, area):
    area.set_zone("small room")
    app.sounds.reverb.wait()
    app.sounds.register("door", knock, bus="effects", variants=2)
    assert not app.mixer.has(copy("door"))
    app.sounds.play("door")
    app.sounds.reverb.wait()
    assert app.mixer.has(copy("door"))


# ---------- moving between rooms ----------


def test_leaving_a_room_unloads_its_echoes(app, area):
    area.set_zone("small room")
    app.sounds.reverb.wait()
    area.set_zone("forest")
    assert not app.mixer.has(copy("door"))
    assert app.sounds.reverb.room is None


def test_echoes_for_a_room_already_left_are_dropped(app, area):
    area.set_zone("small room")
    area.set_zone("big room")
    app.sounds.reverb.wait()
    assert not app.mixer.has(copy("door"))
    assert app.mixer.has(copy("door", "big-room"))


def test_quitting_the_game_leaves_the_room(app, area):
    area.set_zone("small room")
    area.quit_game()
    assert app.sounds.reverb.room is None


def test_each_room_gets_its_own_echo(app, area):
    area.set_zone("small room")
    app.sounds.reverb.wait()
    small = app.mixer.sources(copy("door"))[0][0]
    area.set_zone("mansion")
    app.sounds.reverb.wait()
    big = app.mixer.sources(copy("door", "mansion"))[0][0]
    assert len(big) > len(small)


# ---------- the copies ----------


def test_copies_have_at_most_three_takes_and_wrap_round(app, area):
    area.set_zone("small room")
    app.sounds.reverb.wait()
    assert app.mixer.variant_count(copy("door")) == ROOM_VARIANTS
    handle = app.sounds.play("door", variant=4)
    assert handle.variant == 4
    assert handle.echo.variant == 4 % ROOM_VARIANTS


def test_echoes_need_no_muffled_copies(app, area):
    area.set_zone("small room")
    app.sounds.reverb.wait()
    assert app.mixer.has_muffled("door")
    assert not app.mixer.has_muffled(copy("door"))


def test_the_echo_is_stereo_longer_and_follows_the_rooms_mix():
    synth = Synth()
    dry = knock(synth, 0)
    wet = echo(synth, dry, Room(1.0, mix=0.3))
    assert wet.ndim == 2
    assert len(wet) > len(dry) + synth.length(0.9)
    peak = np.max(np.abs(dry))
    expected = peak * 0.3 / 0.7 * ECHO_BOOST
    assert np.max(np.abs(wet)) == pytest.approx(expected, rel=0.02)


def test_the_echo_holds_none_of_the_dry_sound():
    synth = Synth()
    dry = knock(synth, 0)
    room = Room(1.0, mix=0.3, predelay=0.05, early=0)
    wet = echo(synth, dry, room)
    # With a pre-delay, nothing comes back from the room for a moment.
    assert np.max(np.abs(wet[: synth.length(0.04)])) < 1e-3


def test_a_wetter_room_echoes_louder():
    synth = Synth()
    dry = knock(synth, 0)
    quiet = echo(synth, dry, Room(1.0, mix=0.1))
    loud = echo(synth, dry, Room(1.0, mix=0.4))
    assert np.max(np.abs(loud)) > 3 * np.max(np.abs(quiet))


def test_wav_files_echo_too(tmp_path):
    path = tmp_path / "clap.wav"
    synth = Synth()
    wavfile.write(path, 22050, (knock(synth, 0)[::2] * 32767).astype(np.int16))
    game = App("Wavs", headless=True)
    game.sounds.register("clap", str(path), bus="effects")
    game.start()
    try:
        area = GameArea("Wavs")
        game.push(area)
        area.set_zone("small room")
        game.sounds.reverb.wait()
        assert game.mixer.has(copy("clap"))
    finally:
        game.shutdown()


def test_a_failing_echo_never_crashes_the_game(app, area, monkeypatch, capsys):
    def broken(*args):
        raise RuntimeError("no room")

    monkeypatch.setattr(reverb_loader, "echo", broken)
    area.set_zone("small room")
    app.sounds.reverb.wait()
    assert app.sounds.play("door").echo is None
    assert "couldn't echo" in capsys.readouterr().out


def test_update_hands_over_at_least_one_copy_a_frame(app, area):
    area.set_zone("small room")
    loader = app.sounds.reverb
    loader._jobs.join()
    before = len(loader._ready)
    loader.update(budget=0)
    assert len(loader._ready) == before + 1


# ---------- the cache ----------


def test_echoes_are_cached_and_read_back(tmp_path):
    def play_in_room():
        game = App("Cached", headless=True, cache_folder=tmp_path)
        game.sounds.register("door", knock, bus="effects")
        game.start()
        try:
            area = GameArea("Cached")
            game.push(area)
            area.set_zone("small room")
            game.sounds.reverb.wait()
            assert game.mixer.has(copy("door"))
            return game.sounds.reverb.cache
        finally:
            game.shutdown()

    play_in_room()
    files = sorted((tmp_path / "reverb").glob("small-room-*.npz"))
    assert files
    times = [file.stat().st_mtime_ns for file in files]
    cache = play_in_room()
    assert cache.made == 0
    assert [file.stat().st_mtime_ns for file in files] == times


def test_headless_games_without_a_cache_folder_cache_nothing(app):
    assert app.sounds.reverb.cache is None


# ---------- the mixer's part ----------


def test_the_mixer_plays_dry_when_no_copy_is_loaded(app):
    handle = app.mixer.play("door", room="nowhere")
    assert handle.name == "door"
    assert handle.echo is None


def test_the_mixer_can_unload_a_sound(app):
    app.mixer.unload("door")
    assert not app.mixer.has("door")
    app.mixer.unload("door")


def test_shutdown_is_safe_to_repeat(app, area):
    area.set_zone("small room")
    app.sounds.reverb.wait()
    app.sounds.reverb.shutdown()
    app.sounds.reverb.shutdown()
    assert app.sounds.reverb._thread is None


# ---------- the echo's own channel ----------


@pytest.fixture
def echoing(app, area):
    area.set_zone("small room")
    app.sounds.reverb.wait()
    return app


def test_a_hard_panned_sound_still_echoes_in_both_ears(echoing):
    handle = echoing.sounds.play("door", pan=-1.0)
    assert handle.levels[1] == pytest.approx(0.0, abs=1e-9)
    left, right = handle.echo.levels
    assert right > 0.5 * left > 0


def test_the_echo_leans_a_little_toward_the_sound(echoing):
    handle = echoing.sounds.play("door", pan=1.0)
    assert handle.echo.pan == pytest.approx(ECHO_LEAN)
    left, right = handle.echo.levels
    assert right > left


def test_moving_the_sound_moves_its_echo(echoing):
    handle = echoing.sounds.play("door", pan=0.0)
    handle.set_pan(-1.0, glide=0)
    assert handle.echo.pan == pytest.approx(-ECHO_LEAN)


def test_turning_the_sound_down_turns_its_echo_down(echoing):
    handle = echoing.sounds.play("door")
    handle.set_volume(0.2, glide=0)
    assert handle.echo.volume == pytest.approx(0.2)


def test_stopping_the_sound_stops_its_echo(echoing):
    handle = echoing.sounds.play("door", loop=True)
    handle.stop()
    assert not handle.echo.is_playing


def test_pausing_the_sound_pauses_its_echo(echoing):
    handle = echoing.sounds.play("door", loop=True)
    handle.pause()
    assert handle.echo.paused
    handle.resume()
    assert not handle.echo.paused


def test_pausing_the_game_pauses_echoes_too(echoing):
    area = echoing.top
    handle = area.play("door", loop=True)
    area.pause()
    assert handle.echo.paused


def test_echoes_are_not_logged_in_history(echoing):
    echoing.mixer.history.clear()
    echoing.sounds.play("door")
    assert echoing.mixer.history == ["door"]


def test_positional_sounds_echo_from_all_around(echoing):
    area = echoing.top
    sound = area.play_at("door", -5, 0)
    assert sound.echo is not None
    assert sound.echo.pan == pytest.approx(sound.placement.pan * ECHO_LEAN)
    assert min(sound.echo.levels) > 0


def test_a_positional_echo_follows_the_whole_sound_not_one_copy(echoing):
    area = echoing.top
    sound = area.play_at("door", 0, -3)
    bright, muffled = sound.levels()
    assert sound.echo.volume == pytest.approx(bright + muffled)


def test_stopping_a_positional_sound_stops_its_echo(echoing):
    area = echoing.top
    sound = area.play_at("door", 2, 2, loop=True)
    sound.stop()
    assert not sound.echo.is_playing


def test_echo_handles_are_marked_as_echoes(echoing):
    handle = echoing.sounds.play("door")
    assert not handle.is_echo
    assert handle.echo.is_echo


# ---------- the Reverb volume setting ----------


def test_reverb_volume_is_a_slider_starting_at_fifty_percent(app):
    setting = app.soundstage_settings.get(REVERB_VOLUME)
    assert setting.value == 50
    assert setting.scaled == pytest.approx(1.0)
    assert setting.group == "Audio"
    assert app.mixer.reverb_volume == pytest.approx(1.0)


def test_a_hundred_percent_doubles_the_echo(app):
    app.soundstage_settings.get(REVERB_VOLUME).set_value(100)
    assert app.mixer.reverb_volume == pytest.approx(2.0)


def test_reverb_volume_turns_echoes_up_and_down(echoing):
    handle = echoing.sounds.play("door", volume=0.3)
    before = sum(handle.echo.levels)
    echoing.soundstage_settings.get(REVERB_VOLUME).set_value(100)
    echoing.step(0.5)
    assert sum(handle.echo.levels) == pytest.approx(2 * before)


def test_zero_reverb_volume_silences_echoes_only(echoing):
    echoing.soundstage_settings.get(REVERB_VOLUME).set_value(0)
    echoing.step(0.5)
    handle = echoing.sounds.play("door")
    assert sum(handle.echo.levels) == 0
    assert sum(handle.levels) > 0


def test_reverb_volume_leaves_other_sounds_alone(echoing):
    handle = echoing.sounds.play("door", volume=0.5)
    before = handle.levels
    echoing.soundstage_settings.get(REVERB_VOLUME).set_value(100)
    echoing.step(0.5)
    assert handle.levels == pytest.approx(before)


def test_the_mixer_keeps_reverb_volume_in_range(app):
    app.mixer.set_reverb_volume(5, glide=0)
    assert app.mixer.reverb_volume == 2.0
    app.mixer.set_reverb_volume(-1, glide=0)
    assert app.mixer.reverb_volume == 0.0


def test_echo_levels_at_the_default_match_the_room(echoing):
    handle = echoing.sounds.play("door", volume=0.5)
    expected = pan_volumes(0.0, 0.5 / ECHO_BOOST)
    assert handle.echo.levels == pytest.approx(expected)


def test_a_full_volume_sound_can_still_have_its_echo_doubled(echoing):
    handle = echoing.sounds.play("door", volume=1.0)
    usual = sum(handle.echo.levels)
    echoing.soundstage_settings.get(REVERB_VOLUME).set_value(100)
    echoing.step(0.5)
    assert sum(handle.echo.levels) == pytest.approx(2 * usual)


# ---------- looping sounds and their echoes ----------


def hum(synth, seed):
    return synth.finish(synth.tone(220, 0.5), 0.4)


@pytest.fixture
def looping(app, area):
    app.sounds.register("hum", hum, bus="effects")
    app.sounds.register("odd", lambda synth, seed: hum(synth, seed)[:12345])
    area.set_zone("mansion")
    app.sounds.reverb.wait()
    return app


def length_of(app, name, variant=0):
    return len(app.mixer.sources(name)[0][variant])


def test_a_one_shot_echo_rings_on_past_its_sound(looping):
    handle = looping.sounds.play("hum")
    assert handle.echo.name == copy("hum", "mansion")
    assert length_of(looping, handle.echo.name) > length_of(looping, "hum")


def test_a_looping_echo_is_exactly_as_long_as_its_sound(looping):
    handle = looping.sounds.play("hum", loop=True)
    assert handle.echo.name == loop_copy_name(copy("hum", "mansion"))
    assert length_of(looping, handle.echo.name) == length_of(looping, "hum")


def test_an_odd_length_loop_stays_in_step_too(looping):
    handle = looping.sounds.play("odd", loop=True)
    assert length_of(looping, handle.echo.name) == length_of(looping, "odd") == 12345


def test_a_looping_echo_loops_too(looping):
    handle = looping.sounds.play("hum", loop=True)
    assert handle.echo.loop


def test_the_folded_copy_is_made_once_and_kept(looping):
    first = looping.sounds.play("hum", loop=True).echo
    waves = looping.mixer.sources(first.name)[0]
    second = looping.sounds.play("hum", loop=True).echo
    assert looping.mixer.sources(second.name)[0] is waves


def test_leaving_the_room_drops_the_folded_copy_too(looping):
    name = looping.sounds.play("hum", loop=True).echo.name
    looping.top.set_zone("forest")
    assert not looping.mixer.has(name)


def test_a_looping_echo_and_its_sound_are_partners(looping):
    handle = looping.sounds.play("hum", loop=True)
    assert handle.echo.loop_partner is handle


def test_a_positional_loop_echo_partners_the_bright_copy(looping):
    sound = looping.top.play_at("hum", 3, 3, loop=True)
    assert sound.echo.loop_partner is sound.bright
    assert sound.muffled.loop_partner is sound.bright
    assert length_of(looping, sound.echo.name) == length_of(looping, "hum")


def test_wrap_loop_folds_the_tail_onto_the_start():
    wave = np.zeros((10, 2))
    wave[2] = 0.5
    wave[7] = 0.25
    folded = wrap_loop(wave, 5)
    assert folded.shape == (5, 2)
    assert folded[2, 0] == pytest.approx(0.75)


def test_wrap_loop_keeps_everything():
    rng = np.random.default_rng(1)
    wave = rng.uniform(-0.1, 0.1, (1003, 2))
    folded = wrap_loop(wave, 250)
    assert folded.sum() == pytest.approx(wave.sum())


def test_wrap_loop_never_clips_past_full():
    folded = wrap_loop(np.full((20, 2), 0.9), 5)
    assert np.max(folded) == 1.0


def test_wrap_loop_leaves_a_short_wave_padded():
    folded = wrap_loop(np.ones((3, 2)) * 0.2, 8)
    assert folded.shape == (8, 2)
    assert folded[5:].sum() == 0


def test_a_folded_echo_joins_up_round_the_loop():
    synth = Synth()
    loop = hum(synth, 0)
    wet = echo(synth, loop, Room(2.0, mix=0.4))
    folded = wrap_loop(wet, len(loop))
    # The ring off the end lands on the start, so the start isn't silent
    # and the seam has no jump.
    assert np.max(np.abs(folded[:200])) > 0.01
    assert np.max(np.abs(folded[0] - folded[-1])) < 0.05


def test_mono_switches_restart_a_loop_and_its_echo_together(looping):
    handle = looping.sounds.play("hum", loop=True)
    echo_sound = handle.echo._sound
    dry_sound = handle._sound
    looping.mixer.set_mono("even", fade=0)
    # The stereo echo gets a folded copy and the mono hum doesn't, but
    # the hum starts again with it, so the two stay in step.
    assert handle.echo._sound is not echo_sound
    assert handle._sound is dry_sound
    assert handle.is_playing and handle.echo.is_playing


def test_swap_copy_reports_whether_it_restarted(looping):
    handle = looping.sounds.play("hum", loop=True)
    assert handle._swap_copy(0) is False
    assert handle._swap_copy(0, force=True) is True
