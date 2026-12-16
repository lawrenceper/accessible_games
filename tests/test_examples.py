"""Smoke tests: the phase four demos start and play headlessly."""

import importlib
import sys
from pathlib import Path

import pytest

import soundstage_games

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


@pytest.fixture
def load_example(monkeypatch):
    """Import an example with its App made headless, so nothing speaks aloud."""
    real_app = soundstage_games.App

    def headless_app(*args, **kwargs):
        kwargs["headless"] = True
        return real_app(*args, **kwargs)

    monkeypatch.setattr(soundstage_games, "App", headless_app)
    monkeypatch.syspath_prepend(str(EXAMPLES))
    loaded = []

    def load(name):
        sys.modules.pop(name, None)
        module = importlib.import_module(name)
        loaded.append(module)
        return module

    yield load
    for module in loaded:
        if hasattr(module, "app"):
            module.app.shutdown()
        sys.modules.pop(module.__name__, None)


@pytest.mark.parametrize("path", sorted(EXAMPLES.glob("*.py")), ids=lambda p: p.stem)
def test_every_example_imports(load_example, path):
    load_example(path.stem)


def test_walk_demo_walks_to_the_edge(load_example):
    demo = load_example("walk_demo")
    app = demo.app
    app.start()
    app.push(demo.main)
    app.press("enter")
    field = app.top
    assert isinstance(field, demo.Field)
    app.hold("up")
    for _ in range(80):
        app.step(0.1)
    app.release("up")
    assert field.y == demo.FIELD_EDGE
    assert "The edge of the field" in app.speaker.history
    app.press("c")
    assert app.speaker.last == "ten north"
    app.press("right")
    assert app.speaker.last == "east"
    app.press("m")
    assert app.speaker.last == "Mono assist, even"
    assert app.mixer.mono_mode == "even"
    app.press("m")
    assert app.speaker.last == "Mono assist, depth"
    assert app.mixer.mono_mode == "depth"
    app.press("m")
    assert app.speaker.last == "Mono assist, off"
    assert app.mixer.mono_mode == "off"
    app.press("escape")
    app.press("escape")
    assert app.top is demo.main


def test_footsteps_demo_walks_every_surface(load_example):
    demo = load_example("footsteps_demo")
    app = demo.app
    app.start()
    app.push(demo.Treadmill())
    app.press("w")
    for _ in range(len(demo.surfaces)):
        app.step(0.5)
        app.press("down")
    walked = {name for name in app.mixer.history if name.startswith("footstep.walk")}
    assert len(walked) == len(demo.surfaces)


def test_dialog_demo_saves_and_cancels(load_example):
    demo = load_example("dialog_demo")
    app = demo.app
    app.start()
    app.push(demo.main)
    app.press("enter")
    assert app.speaker.last.startswith("Game options dialog")
    assert "Player group. Player name. Edit box" in app.speaker.last
    for letter in "Sam":
        app.press(letter.lower(), text=letter)
    app.press("escape")
    assert app.speaker.last.startswith("Dialog closed. Nothing changed")
    assert demo.settings["Player name"] == ""
    app.press("enter")
    for letter in "Sam":
        app.press(letter.lower(), text=letter)
    app.press("tab")
    app.press("tab")
    assert app.speaker.last.startswith("Sound group. Music")
    app.press("space")
    app.press("enter")
    assert app.speaker.last.startswith("Settings saved")
    assert demo.settings["Player name"] == "Sam"
    assert demo.settings["Music"] is False


def test_settings_demo_music_follows_the_settings(load_example):
    demo = load_example("settings_demo")
    app = demo.app
    app.start()
    app.push(demo.menu)
    assert demo.music is not None and demo.music.is_playing
    primary = {"command": True} if sys.platform == "darwin" else {"control": True}
    app.press("comma", **primary)
    assert app.speaker.last.startswith("Settings dialog. Settings demo group")
    app.press("tab")
    app.press("tab")
    assert app.top.focused.name == "Background music"
    app.press("space")
    assert demo.music is None
    app.press("escape")
    assert app.settings["Background music"] is True
    assert demo.music is not None and demo.music.is_playing
    app.press("enter")
    app.press("d")
    assert app.speaker.last == "Difficulty: Normal"


def test_mono_assist_demo_calls_out_what_is_ahead(load_example):
    demo = load_example("mono_assist_demo")
    app = demo.app
    app.start()
    app.push(demo.main)
    app.press("enter")
    road = app.top
    assert isinstance(road, demo.Road)
    road.rocks.append((road.track("rock", 0, 5, priority=5), 0.0))
    app.hold("up")
    for _ in range(60):
        app.step(1 / 60)
    app.release("up")
    assert "rock front" in " ".join(app.speaker.history)
    app.press("f2")
    assert app.speaker.last.endswith("Road")


def test_mono_assist_demo_m_switches_modes(load_example):
    demo = load_example("mono_assist_demo")
    app = demo.app
    app.start()
    app.push(demo.main)
    app.press("enter")
    app.press("m")
    assert app.speaker.last == "Mono assist, depth"
    app.press("m")
    assert app.speaker.last == "Mono assist, off"


def test_ambience_demo_walks_through_zones(load_example):
    demo = load_example("ambience_demo")
    app = demo.app
    app.start()
    app.push(demo.main)
    app.press("enter")
    walk = app.top
    assert isinstance(walk, demo.Walk)
    assert walk.zone == "river"
    app.press("right")
    assert walk.zone == "snowy weather"
    assert app.speaker.last == "Snowy weather"
    app.hold("up")
    for _ in range(60):
        app.step(1 / 60)
    app.release("up")
    assert any(name.startswith("footstep.") for name in app.mixer.history)
    app.press("left")
    app.press("left")
    assert walk.zone == "recording studio"
