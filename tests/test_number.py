"""Tests for Number, which turns numbers into words for speech."""

from decimal import Decimal

import pytest

from soundstage_games import Number


def test_small_numbers_become_words():
    assert str(Number(0)) == "zero"
    assert str(Number(7)) == "seven"
    assert str(Number(13)) == "thirteen"
    assert str(Number(42)) == "forty-two"
    assert str(Number(100)) == "one hundred"


def test_big_numbers_group_by_thousands():
    assert str(Number(1234)) == "one thousand, two hundred thirty-four"
    assert str(Number(2_000_005)) == "two million, five"


def test_decimals_read_digit_by_digit():
    assert str(Number(2.5)) == "two point five"
    assert str(Number(0.25)) == "zero point two five"
    assert str(Number("3.10")) == "three point one"


def test_rounds_to_two_places_with_halves_going_up():
    assert str(Number(2.675)) == "two point six eight"
    assert str(Number(1.004)) == "one"


def test_places_changes_how_many_decimals_are_spoken():
    assert str(Number(3.14159, places=4)) == "three point one four one six"
    assert str(Number(3.14159, places=0)) == "three"
    assert str(Number(2.5, places=0)) == "three"


def test_rounding_only_happens_when_speaking():
    number = Number(1.004)
    assert str(number) == "one"
    assert number.value == Decimal("1.004")
    assert number != 1
    assert str(Number(1) / 3 * 3) == "one"


def test_tiny_negatives_never_say_negative_zero():
    assert str(Number(-0.001)) == "zero"


def test_math_answers_keep_the_left_sides_places():
    assert (Number(2, places=1) + 0.25).places == 1
    assert (1 - Number(0.5, places=3)).places == 3
    assert (-Number(1, places=0)).places == 0


def test_bad_places():
    with pytest.raises(TypeError):
        Number(1, places=1.5)
    with pytest.raises(TypeError):
        Number(1, places=True)
    with pytest.raises(ValueError):
        Number(1, places=-1)
    with pytest.raises(ValueError):
        Number(1, places=11)


def test_negative_numbers():
    assert str(Number(-0.75)) == "negative zero point seven five"
    assert str(Number(-12)) == "negative twelve"


def test_works_in_f_strings():
    assert f"{Number(3)} of {Number(7)}" == "three of seven"


def test_math_and_comparisons():
    assert Number(2) + 3 == 5
    assert 10 - Number(4) == 6
    assert str(Number(1) / 3) == "zero point three three"
    assert Number(2) < Number(3)
    assert isinstance(Number(2) * 2, Number)


def test_rejects_bad_values():
    with pytest.raises(TypeError):
        Number(True)
    with pytest.raises(TypeError):
        Number([1])
    with pytest.raises(ValueError):
        Number("lots")
    with pytest.raises(ValueError):
        Number(float("inf"))
    with pytest.raises(ZeroDivisionError):
        Number(1) / 0
