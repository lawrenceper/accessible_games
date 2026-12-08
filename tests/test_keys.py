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
