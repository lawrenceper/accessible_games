"""Tests for loose name matching when settings load, and for warning the
player about settings that couldn't be read."""

import json

import pytest

from soundstage_games import (
    App,
    BoolSetting,
    ListSetting,
    Menu,
    Settings,
    SliderSetting,
)
from soundstage_games.app import folder_name
from soundstage_games.settings import name_key, spoken_list


def cave_settings():
    return [
        ListSetting(
            "Difficulty",
            ["easy", "normal", "hard"],
            default="normal",
            labels=["Easy", "Normal", "Hard"],
        ),
        SliderSetting("Enemy speed", 1, 10, 1, default=5),
        BoolSetting("Auto run"),
    ]


def load(tmp_path, data, settings=None):
    path = tmp_path / "settings.json"
    path.write_text(data if isinstance(data, str) else json.dumps(data))
    collection = Settings(settings or cave_settings(), path)
    collection.load()
    return collection


# ---------- name_key and spoken_list ----------


def test_name_key_ignores_capitals_spaces_and_punctuation():
    assert name_key("Enemy speed") == "enemyspeed"
    assert name_key("enemy_speed") == "enemyspeed"
    assert name_key("ENEMY-SPEED") == "enemyspeed"
    assert name_key("Enemy–speed") == "enemyspeed"
    assert name_key("Enemy.Speed!") == "enemyspeed"


def test_name_key_keeps_digits():
    assert name_key("Slot 1") != name_key("Slot 2")


def test_spoken_list():
    assert spoken_list([]) == ""
    assert spoken_list(["A"]) == "A"
    assert spoken_list(["A", "B"]) == "A and B"
    assert spoken_list(["A", "B", "C"]) == "A, B and C"


# ---------- loose name matching ----------


@pytest.mark.parametrize(
    "key", ["enemy speed", "enemy_speed", "Enemy-Speed", "ENEMY–SPEED", "EnemySpeed"]
)
def test_loose_names_find_their_setting(tmp_path, key):
    settings = load(tmp_path, {key: 8})
    assert settings["Enemy speed"] == 8
    assert settings.reset_settings == []


def test_an_exact_name_wins_over_a_loose_one(tmp_path):
    settings = load(tmp_path, {"enemy_speed": 2, "Enemy speed": 9})
    assert settings["Enemy speed"] == 9
    settings = load(tmp_path, {"Enemy speed": 9, "enemy_speed": 2})
    assert settings["Enemy speed"] == 9


def test_saving_after_a_loose_match_uses_the_real_name(tmp_path):
    settings = load(tmp_path, {"auto_run": True})
    settings.save()
    saved = json.loads((tmp_path / "settings.json").read_text())
    assert saved["Auto run"] is True
    assert "auto_run" not in saved


def test_settings_that_differ_only_in_punctuation_are_refused():
    with pytest.raises(ValueError, match="too alike"):
        Settings([BoolSetting("Auto run"), BoolSetting("auto-run")])


def test_two_settings_with_the_same_name_are_still_refused():
    with pytest.raises(ValueError, match="two settings"):
        Settings([BoolSetting("Auto run"), BoolSetting("Auto run")])


def test_list_choices_match_loosely(tmp_path):
    settings = load(tmp_path, {"Difficulty": "HARD"})
    assert settings["Difficulty"] == "hard"
    assert settings.reset_settings == []


def test_list_choices_with_spaces_match_loosely(tmp_path):
    speed = ListSetting("Game speed", ["Very slow", "Normal"], default="Normal")
    settings = load(tmp_path, {"Game speed": "very_slow"}, [speed])
    assert settings["Game speed"] == "Very slow"


def test_a_whole_number_with_a_decimal_point_loads_into_a_slider(tmp_path):
    settings = load(tmp_path, {"Enemy speed": 7.0})
    assert settings["Enemy speed"] == 7
    assert isinstance(settings["Enemy speed"], int)
    assert settings.reset_settings == []


# ---------- what load notices ----------


def test_a_bad_value_is_reset_and_remembered(tmp_path):
    settings = load(tmp_path, {"Enemy speed": "fast", "Auto run": True})
    assert settings["Enemy speed"] == 5
    assert settings["Auto run"] is True
    assert [s.name for s in settings.reset_settings] == ["Enemy speed"]


def test_every_bad_value_is_remembered_in_order(tmp_path):
    settings = load(
        tmp_path, {"Auto run": "yes", "Difficulty": "impossible", "Enemy speed": 99}
    )
    names = [s.name for s in settings.reset_settings]
    assert names == ["Difficulty", "Enemy speed", "Auto run"]


def test_a_bad_value_under_a_loose_name_is_reset(tmp_path):
    settings = load(tmp_path, {"auto_run": "maybe"})
    assert [s.name for s in settings.reset_settings] == ["Auto run"]


def test_a_missing_file_is_not_a_problem(tmp_path):
    settings = Settings(cave_settings(), tmp_path / "nothing.json")
    settings.load()
    assert not settings.unreadable
    assert settings.problem("Cave Run") == ""


def test_settings_missing_from_the_file_are_not_a_problem(tmp_path):
    settings = load(tmp_path, {"Auto run": True})
    assert settings.reset_settings == []
    assert settings.problem("Cave Run") == ""


def test_unknown_names_are_fine_when_every_setting_is_there(tmp_path):
    data = {"Difficulty": "hard", "Enemy speed": 3, "Auto run": True, "Old": 3}
    settings = load(tmp_path, data)
    assert settings.problem("Cave Run") == ""


# ---------- garbled names ----------


def test_a_garbled_name_resets_the_missing_setting(tmp_path):
    data = {"Difficulty": "hard", "hojeojiegjgejseg": 3, "Auto run": True}
    settings = load(tmp_path, data)
    assert [s.name for s in settings.reset_settings] == ["Enemy speed"]
    assert settings["Enemy speed"] == 5
    assert settings["Difficulty"] == "hard"


def test_a_garbled_name_is_named_to_the_player(tmp_path):
    data = {"Difficulty": "hard", "hojeojiegjgejseg": 3, "Auto run": True}
    settings = load(tmp_path, data)
    assert settings.problem("Cave Run") == (
        "The Enemy speed setting couldn't be read, so it's back to its default"
    )


def test_a_garbled_name_resets_a_value_set_before_loading(tmp_path):
    settings = Settings(cave_settings(), tmp_path / "settings.json")
    settings.get("Enemy speed").set_value(9)
    (tmp_path / "settings.json").write_text(json.dumps({"xyz": 1}))
    settings.load()
    assert settings["Enemy speed"] == 5


def test_every_missing_setting_is_named_when_a_name_is_garbled(tmp_path):
    settings = load(tmp_path, {"xyz": 1})
    assert len(settings.reset_settings) == 3


def test_a_garbled_name_doesnt_call_on_change(tmp_path):
    changes = []
    speed = SliderSetting(
        "Enemy speed", 1, 10, 1, default=5, on_change=changes.append
    )
    speed.set_value(9, notify=False)
    load(tmp_path, {"xyz": 1}, [speed])
    assert changes == []


# ---------- the backup ----------


def saved(tmp_path, **values):
    settings = Settings(cave_settings(), tmp_path / "settings.json")
    for name, value in values.items():
        settings.get(name.replace("_", " ").capitalize()).set_value(value)
    settings.save()
    return settings


def test_save_writes_a_matching_backup(tmp_path):
    saved(tmp_path, Enemy_speed=8)
    main = (tmp_path / "settings.json").read_text()
    assert (tmp_path / "settings.backup.json").read_text() == main


def test_an_unreadable_file_is_restored_from_the_backup(tmp_path):
    saved(tmp_path, Enemy_speed=8, Difficulty="hard")
    settings = load(tmp_path, "{not json")
    assert settings["Enemy speed"] == 8
    assert settings["Difficulty"] == "hard"
    assert settings.unreadable and settings.had_backup
    assert settings.reset_settings == []


def test_an_unreadable_file_restored_from_a_backup_says_so(tmp_path):
    saved(tmp_path, Enemy_speed=8)
    settings = load(tmp_path, "{not json")
    assert settings.problem("Cave Run") == (
        "Your Cave Run settings couldn't be read, "
        "so your last saved settings were brought back from a backup"
    )


def test_a_bad_value_is_restored_from_the_backup(tmp_path):
    saved(tmp_path, Enemy_speed=8)
    settings = load(tmp_path, {"Enemy speed": "fast"})
    assert settings["Enemy speed"] == 8
    assert [s.name for s in settings.restored_settings] == ["Enemy speed"]
    assert settings.problem("Cave Run") == (
        "The Enemy speed setting couldn't be read, "
        "so its last saved value was brought back"
    )


def test_a_garbled_name_is_restored_from_the_backup(tmp_path):
    saved(tmp_path, Enemy_speed=8, Auto_run=True)
    data = {"Difficulty": "normal", "hojeojiegjgejseg": 3, "Auto run": True}
    settings = load(tmp_path, data)
    assert settings["Enemy speed"] == 8
    assert [s.name for s in settings.restored_settings] == ["Enemy speed"]


def test_several_restored_settings_are_named_together(tmp_path):
    saved(tmp_path, Enemy_speed=8, Auto_run=True)
    settings = load(tmp_path, {"Difficulty": "normal", "Enemy speed": "x", "Auto run": 4})
    assert settings.problem("Cave Run") == (
        "The Enemy speed and Auto run settings couldn't be read, "
        "so their last saved values were brought back"
    )


def test_a_broken_backup_value_still_goes_to_the_default(tmp_path):
    (tmp_path / "settings.backup.json").write_text(json.dumps({"Enemy speed": "x"}))
    settings = load(tmp_path, {"Enemy speed": "fast"})
    assert settings["Enemy speed"] == 5
    assert [s.name for s in settings.reset_settings] == ["Enemy speed"]


def test_restored_and_reset_settings_are_both_named(tmp_path):
    (tmp_path / "settings.backup.json").write_text(json.dumps({"Enemy speed": 8}))
    settings = load(tmp_path, {"Enemy speed": "fast", "Auto run": 4})
    assert settings.problem("Cave Run") == (
        "The Enemy speed setting couldn't be read, so its last saved value was "
        "brought back. The Auto run setting couldn't be read, so it's back to "
        "its default"
    )


def test_an_unreadable_backup_is_no_help(tmp_path):
    (tmp_path / "settings.backup.json").write_text("{also broken")
    settings = load(tmp_path, "{not json")
    assert not settings.had_backup
    assert settings.problem("Cave Run") == (
        "Your Cave Run settings couldn't be read, so they're all back to their defaults"
    )


def test_settings_missing_from_the_backup_arent_named(tmp_path):
    (tmp_path / "settings.backup.json").write_text(json.dumps({"Enemy speed": 8}))
    settings = load(tmp_path, "{not json")
    assert settings["Enemy speed"] == 8
    assert settings.reset_settings == []


def test_a_missing_file_doesnt_use_the_backup(tmp_path):
    (tmp_path / "settings.backup.json").write_text(json.dumps({"Enemy speed": 8}))
    settings = Settings(cave_settings(), tmp_path / "settings.json")
    settings.load()
    assert settings["Enemy speed"] == 5
    assert settings.problem("Cave Run") == ""


def test_a_good_file_ignores_the_backup(tmp_path):
    (tmp_path / "settings.backup.json").write_text(json.dumps({"Enemy speed": 8}))
    settings = load(tmp_path, {"Enemy speed": 3})
    assert settings["Enemy speed"] == 3
    assert settings.restored_settings == []


def test_restoring_doesnt_call_on_change(tmp_path):
    changes = []
    speed = SliderSetting(
        "Enemy speed", 1, 10, 1, default=5, on_change=changes.append
    )
    (tmp_path / "settings.backup.json").write_text(json.dumps({"Enemy speed": 8}))
    load(tmp_path, "{not json", [speed])
    assert speed.value == 8
    assert changes == []


def test_broken_json_is_unreadable(tmp_path):
    settings = load(tmp_path, "{not json")
    assert settings.unreadable
    assert settings["Enemy speed"] == 5


def test_json_that_isnt_an_object_is_unreadable(tmp_path):
    assert load(tmp_path, "[1, 2, 3]").unreadable


def test_a_file_that_isnt_text_is_unreadable(tmp_path):
    path = tmp_path / "settings.json"
    path.write_bytes(b"\xff\xfe\x00garbage")
    settings = Settings(cave_settings(), path)
    settings.load()
    assert settings.unreadable


def test_loading_again_forgets_old_problems(tmp_path):
    settings = load(tmp_path, {"Enemy speed": "fast"})
    (tmp_path / "settings.json").write_text(json.dumps({"Enemy speed": 3}))
    settings.load()
    assert settings.reset_settings == []
    assert not settings.unreadable


# ---------- problem ----------


def test_problem_names_one_setting(tmp_path):
    settings = load(tmp_path, {"Enemy speed": "fast"})
    assert settings.problem("Cave Run") == (
        "The Enemy speed setting couldn't be read, so it's back to its default"
    )


def test_problem_names_several_settings(tmp_path):
    settings = load(tmp_path, {"Difficulty": 4, "Enemy speed": "fast", "Auto run": 1})
    assert settings.problem("Cave Run") == (
        "The Difficulty, Enemy speed and Auto run settings couldn't be read, "
        "so they're back to their defaults"
    )


def test_problem_for_an_unreadable_file_names_whose_settings(tmp_path):
    settings = load(tmp_path, "{not json")
    assert settings.problem("Cave Run") == (
        "Your Cave Run settings couldn't be read, so they're all back to their defaults"
    )


def test_problem_is_quiet_with_no_settings(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{not json")
    settings = Settings([], path)
    settings.load()
    assert settings.unreadable
    assert settings.problem("Cave Run") == ""


# ---------- the App tells the player ----------


def make_app(folder, **kwargs):
    game = App(
        "Cave Run",
        headless=True,
        settings_folder=folder,
        settings=cave_settings(),
        **kwargs,
    )
    game.start()
    return game


def write_game_file(folder, text):
    path = folder / "games" / folder_name("Cave Run") / "settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def test_the_player_hears_which_game_setting_was_reset(tmp_path):
    write_game_file(tmp_path, json.dumps({"Enemy speed": "fast"}))
    game = make_app(tmp_path)
    game.push(Menu("Main"))
    spoken = game.speaker.history[-1]
    assert spoken.startswith("The Enemy speed setting couldn't be read")
    assert "Main menu" in spoken
    game.shutdown()


def test_the_warning_comes_before_the_first_screen(tmp_path):
    write_game_file(tmp_path, "{not json")
    game = make_app(tmp_path)
    game.push(Menu("Main"))
    spoken = game.speaker.history[-1]
    assert spoken.index("Your Cave Run settings") < spoken.index("Main menu")
    game.shutdown()


def test_the_player_hears_about_broken_soundstage_settings(tmp_path):
    tmp_path.mkdir(exist_ok=True)
    (tmp_path / "settings.json").write_text("{not json")
    game = make_app(tmp_path)
    game.push(Menu("Main"))
    assert "Your Soundstage settings couldn't be read" in game.speaker.history[-1]
    game.shutdown()


def test_a_reset_soundstage_setting_is_named(tmp_path):
    (tmp_path / "settings.json").write_text(json.dumps({"Music volume": "loud"}))
    game = make_app(tmp_path)
    game.push(Menu("Main"))
    assert "The Music volume setting couldn't be read" in game.speaker.history[-1]
    assert game.soundstage_settings["Music volume"] == 100
    game.shutdown()


def test_both_warnings_are_said_together(tmp_path):
    (tmp_path / "settings.json").write_text(json.dumps({"Wrap sound": "loud"}))
    write_game_file(tmp_path, json.dumps({"Auto run": 3}))
    game = make_app(tmp_path)
    game.push(Menu("Main"))
    spoken = game.speaker.history[-1]
    assert spoken.index("Wrap sound") < spoken.index("Auto run")
    game.shutdown()


def test_the_warning_is_said_only_once(tmp_path):
    write_game_file(tmp_path, json.dumps({"Enemy speed": "fast"}))
    game = make_app(tmp_path)
    game.push(Menu("Main"))
    game.push(Menu("Options"))
    assert "couldn't be read" not in game.speaker.history[-1]
    game.pop()
    assert "couldn't be read" not in game.speaker.history[-1]
    game.shutdown()


def test_good_settings_say_nothing_extra(tmp_path):
    write_game_file(tmp_path, json.dumps({"Enemy speed": 3, "difficulty": "Hard"}))
    game = make_app(tmp_path)
    game.push(Menu("Main"))
    assert "couldn't be read" not in game.speaker.history[-1]
    assert game.settings["Enemy speed"] == 3
    assert game.settings["Difficulty"] == "hard"
    game.shutdown()


def test_a_first_launch_says_nothing_extra(tmp_path):
    game = make_app(tmp_path)
    game.push(Menu("Main"))
    assert game.speaker.history[-1] == "Main menu. Empty"
    game.shutdown()


def test_a_loose_name_in_the_game_file_is_kept(tmp_path):
    write_game_file(tmp_path, json.dumps({"auto_run": True}))
    game = make_app(tmp_path)
    assert game.settings["Auto run"] is True
    game.shutdown()


def test_the_app_restores_from_the_backup_and_says_so(tmp_path):
    game = make_app(tmp_path)
    game.settings.get("Enemy speed").set_value(8)
    game.settings.save()
    game.shutdown()
    write_game_file(tmp_path, "{not json")
    game = make_app(tmp_path)
    game.push(Menu("Main"))
    assert game.settings["Enemy speed"] == 8
    assert "brought back from a backup" in game.speaker.history[-1]
    game.shutdown()


def test_the_app_names_a_garbled_soundstage_setting(tmp_path):
    (tmp_path / "settings.json").write_text(json.dumps({"hojeojiegjgejseg": 50}))
    game = make_app(tmp_path)
    game.push(Menu("Main"))
    assert "Ambience volume" in game.speaker.history[-1]
    game.shutdown()
