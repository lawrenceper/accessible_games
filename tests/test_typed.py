"""Tests for the Typed descriptor."""

import pytest

from soundstage_games.typed import Typed


class Thing:
    name = Typed(str)
    hp = Typed(int)


def test_right_type_is_stored():
    thing = Thing()
    thing.name = "lamp"
    thing.hp = 5
    assert thing.name == "lamp"
    assert thing.hp == 5


def test_wrong_type_raises_with_a_clear_message():
    thing = Thing()
    with pytest.raises(TypeError, match="name must be str, not int"):
        thing.name = 42


def test_wrong_type_keeps_the_old_value():
    thing = Thing()
    thing.hp = 5
    with pytest.raises(TypeError):
        thing.hp = "lots"
    assert thing.hp == 5


def test_each_object_has_its_own_value():
    first, second = Thing(), Thing()
    first.name = "lamp"
    second.name = "rug"
    assert first.name == "lamp"
    assert second.name == "rug"


def test_reading_from_the_class_gives_the_descriptor():
    assert isinstance(Thing.name, Typed)
