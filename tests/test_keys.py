"""Tests for translating pygame keys into framework key names."""

import pygame
import pytest

from soundstage_games import keys
from soundstage_games.keys import KeyEvent, translate


@pytest.mark.parametrize(
    ("pygame_key", "name"),
    [
        (pygame.K_UP, "up"),
        (pygame.K_RETURN, "enter"),
        (pygame.K_KP_ENTER, "enter"),
        (pygame.K_ESCAPE, "escape"),
        (pygame.K_PAGEDOWN, "page down"),
        (pygame.K_F1, "f1"),
        (pygame.K_F12, "f12"),
        (pygame.K_e, "e"),
        (pygame.K_7, "7"),
        (pygame.K_KP_7, "7"),
        (pygame.K_RCTRL, "control"),
        (pygame.K_LGUI, "command"),
    ],
)
def test_known_keys_get_framework_names(pygame_key, name):
    assert translate(pygame_key).key == name


def test_unknown_keys_are_ignored():
    assert translate(pygame.K_SCROLLLOCK) is None


def test_modifiers_are_read_from_pygame_flags():
    event = translate(pygame.K_s, pygame.KMOD_LSHIFT | pygame.KMOD_RCTRL)
    assert event.shift
    assert event.control
    assert not event.alt
    assert not event.command


def test_typed_text_comes_along():
    assert translate(pygame.K_a, pygame.KMOD_SHIFT, "A").text == "A"


def test_primary_is_command_on_mac_and_control_elsewhere(monkeypatch):
    event = KeyEvent("comma", command=True)
    monkeypatch.setattr(keys, "IS_MAC", True)
    assert event.primary
    monkeypatch.setattr(keys, "IS_MAC", False)
    assert not event.primary


def test_modifier_keys_on_their_own():
    assert translate(pygame.K_LCTRL).is_modifier
    assert not translate(pygame.K_c).is_modifier


# ---------- key repeat ----------


def held_repeats(steps, seconds=0.125):
    """Hold down for steps frames of seconds each, returning repeats per frame."""
    repeater = keys.KeyRepeat()
    repeater.press(KeyEvent("down"))
    return [len(repeater.update(seconds)) for _ in range(steps)]


def test_nothing_repeats_in_the_first_second():
    assert sum(held_repeats(7)) == 0
    assert held_repeats(8)[-1] == 1


def test_repeats_come_every_quarter_second_then_every_eighth():
    repeater = keys.KeyRepeat()
    repeater.press(KeyEvent("down"))
    assert len(repeater.update(1.0)) == 1
    # Five seconds of repeating at a quarter second: 20 more.
    assert len(repeater.update(5.0)) == 20
    # Then twice as fast.
    assert len(repeater.update(1.0)) == 8


def test_repeats_are_marked_and_keep_modifiers():
    repeater = keys.KeyRepeat()
    repeater.press(KeyEvent("down", shift=True))
    (repeat,) = repeater.update(1.0)
    assert repeat == KeyEvent("down", shift=True, repeat=True)


def test_releasing_the_held_key_stops_it():
    repeater = keys.KeyRepeat()
    repeater.press(KeyEvent("down"))
    assert not repeater.release("up")
    assert repeater.release("down")
    assert repeater.update(5.0) == []


def test_a_new_key_takes_over_and_starts_the_wait_again():
    repeater = keys.KeyRepeat()
    repeater.press(KeyEvent("down"))
    repeater.update(0.9)
    repeater.press(KeyEvent("up"))
    assert repeater.update(0.9) == []
    assert [event.key for event in repeater.update(0.1)] == ["up"]


def test_modifiers_never_repeat_or_interrupt_a_held_key():
    repeater = keys.KeyRepeat()
    repeater.press(KeyEvent("down"))
    repeater.press(KeyEvent("shift"))
    assert [event.key for event in repeater.update(1.0)] == ["down"]


def test_stop_forgets_the_held_key():
    repeater = keys.KeyRepeat()
    repeater.press(KeyEvent("down"))
    repeater.stop()
    assert repeater.update(5.0) == []
