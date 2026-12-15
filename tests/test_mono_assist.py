"""Tests for mono assist's callouts, chimes, sonar, F2 and Control."""

import math

import pytest

from soundstage_games import CALLOUT, URGENT, App, GameArea, NamedSource, SoundTutorial
from soundstage_games.mono_assist import (
    CALLOUT_KEY,
    COOLDOWN,
    DEFAULT_WARNING_TIMES,
    direction,
    in_zone,
)
from soundstage_games.mono_sounds import CHIMES, SONAR, chime_name
from soundstage_games.soundstage_settings import (
    MONO_ASSIST,
    MONO_ASSIST_WARNING,
    soundstage_settings,
)

FRAME = 1 / 60


@pytest.fixture
def app(tmp_path):
    game = App("Field", headless=True, settings_folder=tmp_path, mono_assist="even")
    game.start()
    yield game
    game.shutdown()


@pytest.fixture
def area(app):
    area = GameArea("Field")
    app.push(area)
    app.speaker.history.clear()
    app.mixer.history.clear()
    return area


def run(app, seconds):
    for _ in range(round(seconds / FRAME)):
        app.step(FRAME)


def callouts(app):
    return [line for line in app.speaker.history if line != "Field"]


# ---------- direction words ----------


@pytest.mark.parametrize(
    ("angle", "word"),
    [
        (0, "front"),
        (14, "front"),
        (-14, "front"),
        (30, "front right"),
        (-30, "front left"),
        (80, "right"),
        (-80, "left"),
        (120, "behind"),
        (-120, "behind"),
        (180, "behind"),
        (540, "behind"),
    ],
)
def test_angles_become_direction_words(angle, word):
    assert direction(angle) == word


def test_a_border_needs_crossing_clearly():
    assert direction(16, "front") == "front"
    assert direction(20, "front") == "front right"


def test_coming_back_also_needs_crossing_clearly():
    assert direction(14, "front right") == "front right"
    assert direction(10, "front right") == "front"


def test_behind_has_overlap_too():
    assert direction(103, "behind") == "behind"
    assert direction(100, "behind") == "right"


def test_in_zone_knows_every_word():
    assert in_zone("front", 0)
    assert in_zone("left", -90)
    assert in_zone("behind", 170)
    assert not in_zone("sideways", 0)


# ---------- named sources ----------


def test_a_named_source_needs_a_name():
    with pytest.raises(ValueError):
        NamedSource("  ", 0, 0)


@pytest.mark.parametrize("priority", [0, 6, -1])
def test_priority_must_be_one_to_five(priority):
    with pytest.raises(ValueError):
        NamedSource("rock", 0, 0, priority)


def test_track_returns_a_source_the_area_watches(area):
    rock = area.track("obstacle", 0, 10, priority=5)
    assert rock in area.mono.sources
    assert rock.priority == 5


def test_removed_sources_are_forgotten(app, area):
    rock = area.track("obstacle", 0, 10)
    rock.remove()
    app.step(FRAME)
    assert rock not in area.mono.sources


# ---------- coming into range ----------


def test_something_close_is_called_out(app, area):
    area.track("obstacle", 0, 2)
    run(app, 0.1)
    assert callouts(app) == ["obstacle front"]


def test_something_far_and_still_is_not(app, area):
    area.track("obstacle", 0, 10)
    run(app, 1)
    assert callouts(app) == []


def test_something_approaching_is_called_out_by_time_to_contact(app, area):
    rock = area.track("obstacle", 0, 30)
    y = 30.0
    # Ten units a second: medium warning is two and a half seconds, so
    # it's called out at about 25 units away.
    for _ in range(60 * 3):
        y -= 10 * FRAME
        rock.move_to(0, y)
        app.step(FRAME)
        if callouts(app):
            break
    assert callouts(app) == ["obstacle front"]
    assert 22 < y < 26


def test_the_player_moving_counts_too(app, area):
    area.track("obstacle", 0, 30)
    for _ in range(60 * 3):
        area.listener.move_to(0, area.listener.y + 10 * FRAME)
        app.step(FRAME)
        if callouts(app):
            break
    assert callouts(app) == ["obstacle front"]
    assert 4 < area.listener.y < 8


def test_slow_warning_calls_out_earlier(app, area):
    app.soundstage_settings.get(MONO_ASSIST_WARNING).set_value("slow")
    rock = area.track("obstacle", 0, 60)
    y = 60.0
    while not callouts(app):
        y -= 10 * FRAME
        rock.move_to(0, y)
        app.step(FRAME)
    assert 37 < y < 41


def test_fast_warning_calls_out_later(app, area):
    app.soundstage_settings.get(MONO_ASSIST_WARNING).set_value("fast")
    rock = area.track("obstacle", 0, 60)
    y = 60.0
    while not callouts(app):
        y -= 10 * FRAME
        rock.move_to(0, y)
        app.step(FRAME)
    assert 10 < y < 14


def test_the_default_warning_times_are_spread_wide():
    assert DEFAULT_WARNING_TIMES == {"slow": 4.0, "medium": 2.5, "fast": 1.25}


def test_a_game_can_set_its_own_warning_times(app):
    area = GameArea("Field", warning_times={"medium": 0.5})
    app.push(area)
    assert area.mono.warning_time == 0.5
    assert area.mono.warning_times["slow"] == DEFAULT_WARNING_TIMES["slow"]


def test_a_game_can_set_its_own_fallback_distance(app):
    area = GameArea("Field", fallback_distance=6)
    app.push(area)
    app.speaker.history.clear()
    area.track("monster", 5, 0)
    run(app, 0.1)
    assert callouts(app) == ["monster right"]


# ---------- the chime ----------


def test_coming_into_range_plays_its_priority_chime(app, area):
    area.track("obstacle", 0, 2, priority=5)
    app.step(FRAME)
    assert chime_name(5) in app.mixer.history


def test_staying_in_range_doesnt_chime_again(app, area):
    area.track("obstacle", 0, 2, priority=4)
    run(app, 2)
    assert app.mixer.history.count(chime_name(4)) == 1


def test_leaving_and_coming_back_chimes_and_speaks_again(app, area):
    rock = area.track("obstacle", 0, 2, priority=2)
    run(app, 1.2)
    rock.move_to(0, 50)
    run(app, 0.5)
    rock.move_to(0, 2)
    run(app, 1.2)
    assert app.mixer.history.count(chime_name(2)) == 2
    assert callouts(app) == ["obstacle front", "obstacle front"]


def test_chimes_get_higher_and_louder_from_three():
    pitches = [CHIMES[p][0] for p in (3, 4, 5)]
    levels = [CHIMES[p][1] for p in (3, 4, 5)]
    assert pitches == sorted(pitches)
    assert levels == sorted(levels)
    assert CHIMES[2][1] < CHIMES[3][1]
    assert CHIMES[1][0] < CHIMES[3][0]


# ---------- direction changes and the cooldown ----------


def test_a_direction_change_is_called_out(app, area):
    rock = area.track("obstacle", 0, 2)
    run(app, 1.2)
    rock.move_to(2, 0)
    run(app, 0.1)
    assert callouts(app) == ["obstacle front", "obstacle right"]


def test_the_same_direction_is_not_repeated(app, area):
    rock = area.track("obstacle", 0, 2)
    run(app, 1.2)
    rock.move_to(0.1, 2)
    run(app, 1.2)
    assert callouts(app) == ["obstacle front"]


def test_changes_during_the_cooldown_wait(app, area):
    rock = area.track("obstacle", 0, 2)
    run(app, 0.1)
    rock.move_to(2, 0)
    run(app, 0.3)
    assert callouts(app) == ["obstacle front"]
    run(app, COOLDOWN)
    assert callouts(app) == ["obstacle front", "obstacle right"]


def test_only_the_newest_direction_is_said(app, area):
    rock = area.track("obstacle", 0, 2)
    run(app, 0.1)
    rock.move_to(2, 0)
    run(app, 0.2)
    rock.move_to(-2, 0)
    run(app, COOLDOWN)
    assert callouts(app) == ["obstacle front", "obstacle left"]


def test_several_changes_are_one_sentence_highest_priority_first(app, area):
    area.track("power-up", -1, 1, priority=1)
    area.track("obstacle", 1, 1, priority=5)
    run(app, 0.1)
    assert callouts(app) == ["obstacle front right power-up front left"]


def test_ties_go_to_whatever_comes_sooner(app, area):
    near = area.track("near", 0, 6, priority=3)
    far = area.track("far", 1, 9, priority=3)
    y_near, y_far = 6.0, 9.0
    for _ in range(30):
        y_near -= 3 * FRAME
        y_far -= 3 * FRAME
        near.move_to(0, y_near)
        far.move_to(1, y_far)
        app.step(FRAME)
    assert area.mono.in_range()[0] is near


def test_callouts_have_no_commas_or_periods(app, area):
    area.track("power-up", -1, 1, priority=1)
    area.track("obstacle", 1, 1, priority=5)
    run(app, 0.1)
    assert "," not in callouts(app)[0]
    assert "." not in callouts(app)[0]


def test_callouts_go_above_urgent_speech(app, area):
    app.speaker.hold_speech = True
    area.speak("You lost a life", interrupt=False, priority=URGENT)
    area.track("obstacle", 0, 2, priority=1)
    app.step(FRAME)
    assert app.speaker.current.key == CALLOUT_KEY
    assert app.speaker.current.priority == CALLOUT + 1


def test_a_higher_callout_cuts_off_a_lower_one(app, area):
    app.speaker.hold_speech = True
    area.track("power-up", -2, 0, priority=2)
    app.step(FRAME)
    run(app, COOLDOWN + 0.1)
    area.track("obstacle", 0, 2, priority=5)
    before = app.speaker.silence_count
    run(app, 0.05)
    assert app.speaker.silence_count == before + 1
    assert app.speaker.last == "obstacle front"


def test_a_lower_callout_waits_for_a_higher_one(app, area):
    app.speaker.hold_speech = True
    area.track("obstacle", 0, 2, priority=5)
    app.step(FRAME)
    run(app, COOLDOWN + 0.1)
    area.track("power-up", -2, 0, priority=2)
    before = app.speaker.silence_count
    run(app, 0.05)
    assert app.speaker.silence_count == before
    assert app.speaker.last == "obstacle front"


def test_callouts_are_captioned_while_speech_is_muted(app, area):
    app.speaker.set_muted(True)
    area.track("obstacle", 0, 2)
    run(app, 0.1)
    assert "obstacle front" in app.speaker.history


# ---------- the sonar ----------


def test_the_sonar_pings_at_something_in_front(app, area):
    area.track("obstacle", 0, 2)
    run(app, 1)
    assert app.mixer.history.count(SONAR) >= 8


def test_the_sonar_is_slower_off_to_one_side(app, area):
    area.track("obstacle", 1.5, 1.5)
    run(app, 1)
    pings = app.mixer.history.count(SONAR)
    assert 2 <= pings <= 6


def test_nothing_to_the_side_or_behind_gets_sonar(app, area):
    area.track("monster", 2, 0)
    area.track("ghost", 0, -2)
    run(app, 1)
    assert SONAR not in app.mixer.history


def test_the_sonar_locks_on_the_highest_priority(app, area):
    area.track("power-up", 0, 2, priority=1)
    rock = area.track("obstacle", 1, 2, priority=5)
    run(app, 0.1)
    assert area.mono.sonar_target is rock


def test_the_sonar_gets_louder_as_it_gets_closer(app, area, monkeypatch):
    volumes = []
    play = app.sounds.play

    def recording_play(name, **kwargs):
        if name == SONAR:
            volumes.append(kwargs.get("volume", 1.0))
        return play(name, **kwargs)

    monkeypatch.setattr(app.sounds, "play", recording_play)
    rock = area.track("obstacle", 0, 2.9)
    run(app, 0.2)
    rock.move_to(0, 0.5)
    run(app, 0.2)
    assert volumes[0] < volumes[-1]


# ---------- F2 ----------


def test_f2_reads_everything_in_range_then_the_area(app, area):
    area.track("obstacle", 0, -2, priority=5)
    area.track("power-up", 2, 0, priority=1)
    run(app, 0.1)
    app.press("f2")
    assert app.speaker.last == "obstacle behind power-up right Field"


def test_f2_with_nothing_in_view(app, area):
    app.press("f2")
    assert app.speaker.last == "nothing in view Field"


def test_f2_with_mono_assist_off_says_the_area(app, area):
    app.soundstage_settings.get(MONO_ASSIST).set_value("off")
    area.track("obstacle", 0, 2)
    run(app, 0.1)
    app.press("f2")
    assert app.speaker.last == "Field"


def test_f2_ignores_the_cooldown_and_restarts_it(app, area):
    rock = area.track("obstacle", 0, 2)
    run(app, 0.1)
    rock.move_to(2, 0)
    run(app, 0.1)
    app.press("f2")
    assert app.speaker.last == "obstacle right Field"
    run(app, COOLDOWN + 0.1)
    assert app.speaker.last == "obstacle right Field"


def test_f2_in_a_menu_says_its_title(app):
    from soundstage_games import Menu

    app.push(Menu("Options"))
    app.press("f2")
    assert app.speaker.last == "Options"


# ---------- Control ----------


def test_control_stops_speech_but_keeps_waiting_callouts(app, area):
    app.speaker.hold_speech = True
    area.track("obstacle", 0, 2, priority=5)
    app.step(FRAME)
    run(app, COOLDOWN + 0.1)
    area.track("power-up", -2, 0, priority=2)
    run(app, 0.05)
    area.speak("speed five", interrupt=False)
    app.press("control")
    app.step(FRAME)
    assert app.speaker.last == "power-up left"
    assert "speed five" not in app.speaker.history


def test_control_drops_waiting_game_speech(app):
    app.speaker.hold_speech = True
    app.speaker.speak("one", interrupt=False)
    app.speaker.speak("two", interrupt=False)
    app.press("control")
    app.step(FRAME)
    assert app.speaker.history == ["one"]


# ---------- on and off ----------


def test_nothing_happens_while_off(app, area):
    app.soundstage_settings.get(MONO_ASSIST).set_value("off")
    area.track("obstacle", 0, 2)
    run(app, 1)
    assert callouts(app) == []
    assert SONAR not in app.mixer.history


def test_depth_works_too(app, area):
    app.soundstage_settings.get(MONO_ASSIST).set_value("depth")
    area.track("obstacle", 0, 2)
    run(app, 0.1)
    assert callouts(app) == ["obstacle front"]


def test_turning_it_on_calls_out_what_is_already_there(app, area):
    app.soundstage_settings.get(MONO_ASSIST).set_value("off")
    area.track("obstacle", 0, 2)
    run(app, 0.5)
    app.soundstage_settings.get(MONO_ASSIST).set_value("even")
    run(app, 0.1)
    assert callouts(app) == ["obstacle front"]


def test_the_warning_setting_exists_with_medium_default():
    setting = soundstage_settings().get(MONO_ASSIST_WARNING)
    assert setting.value == "medium"
    assert setting.options == ["slow", "medium", "fast"]


# ---------- play_at with a callout ----------


def test_play_at_can_name_its_source(app, area):
    app.sounds.register("growl", lambda synth, seed: synth.tone(200, 2.0))
    app.sounds.load_all()
    growl = area.play_at("growl", 2, 0, loop=True, callout="monster", priority=4)
    run(app, 0.1)
    assert growl.source.name == "monster"
    assert callouts(app) == ["monster right"]


def test_stopping_the_sound_stops_the_callouts(app, area):
    app.sounds.register("growl", lambda synth, seed: synth.tone(200, 2.0))
    app.sounds.load_all()
    growl = area.play_at("growl", 2, 0, loop=True, callout="monster")
    growl.stop()
    app.step(FRAME)
    assert growl.source not in area.mono.sources


def test_moving_the_sound_moves_its_source(app, area):
    app.sounds.register("growl", lambda synth, seed: synth.tone(200, 2.0))
    app.sounds.load_all()
    growl = area.play_at("growl", 2, 0, loop=True, callout="monster")
    growl.move_to(5, 5)
    assert (growl.source.x, growl.source.y) == (5, 5)


def test_unnamed_sounds_are_not_watched(app, area):
    app.sounds.register("wind", lambda synth, seed: synth.tone(200, 2.0))
    app.sounds.load_all()
    wind = area.play_at("wind", 1, 0, loop=True)
    assert wind.source is None
    assert area.mono.sources == []


# ---------- leaving the game ----------


def test_quitting_forgets_every_source(app, area):
    area.track("obstacle", 0, 2)
    run(app, 0.1)
    area.quit_game()
    assert area.mono.sources == [] or all(s.removed for s in area.mono.sources)


def test_pausing_stops_callouts_until_resume(app, area):
    rock = area.track("obstacle", 0, 2)
    run(app, 0.1)
    area.pause()
    rock.move_to(2, 0)
    run(app, 2)
    assert "obstacle right" not in app.speaker.history
    app.press("enter")
    run(app, COOLDOWN)
    assert "obstacle right" in app.speaker.history


# ---------- the sound tutorial ----------


def test_the_tutorial_teaches_mono_sounds_last_while_on(app):
    app.sounds.register("door", lambda synth, seed: synth.tone(440, 0.1))
    tutorial = SoundTutorial()
    app.push(tutorial)
    names = [entry.name for entry in tutorial.chosen_entries()]
    assert names[0] == "door"
    assert names[-1] == chime_name(5)
    assert SONAR in names


def test_the_tutorial_leaves_mono_sounds_out_while_off(app):
    app.soundstage_settings.get(MONO_ASSIST).set_value("off")
    tutorial = SoundTutorial()
    app.push(tutorial)
    assert not [e for e in tutorial.chosen_entries() if e.name.startswith("mono.")]


def test_time_to_contact_is_none_when_not_closing():
    rock = NamedSource("rock", 0, 0)
    rock.distance = 5
    assert rock.time_to_contact is None
    rock.closing_speed = 2.5
    assert rock.time_to_contact == pytest.approx(2)
    assert math.isinf(NamedSource("x", 0, 0).distance)


def test_chimes_are_short():
    from soundstage_games.mono_sounds import CHIME_LENGTH, chime
    from soundstage_games.synth import Synth

    synth = Synth()
    for priority in CHIMES:
        wave = chime(synth, priority)
        assert len(wave) / synth.sample_rate <= CHIME_LENGTH + 0.01
        assert abs(wave).max() == pytest.approx(CHIMES[priority][1], abs=1e-3)
