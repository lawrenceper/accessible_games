"""Tests for Number, which turns numbers into words for speech."""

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


def test_negative_numbers():
    assert str(Number(-0.75)) == "negative zero point seven five"
    assert str(Number(-12)) == "negative twelve"


def test_works_in_f_strings():
    assert f"{Number(3)} of {Number(7)}" == "three of seven"


def test_math_and_comparisons():
    assert Number(2) + 3 == 5
    assert 10 - Number(4) == 6
    assert Number(1) / 3 == Number("0.33")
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
