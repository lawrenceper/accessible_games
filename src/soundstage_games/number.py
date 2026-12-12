"""
number.py

Number turns numbers into words for speech, so every voice says them the
same way: Number(3) speaks as "three", Number(2.5) as "two point five", and
Number(-1234) as "negative one thousand, two hundred thirty-four".

Use str(Number(x)) or an f-string like f"{Number(x)} percent" whenever the
framework or a game speaks a number. A Number keeps its exact value for math
and comparisons, and only rounds when it's spoken, to two decimal places by
default: Number(3.14159) speaks as "three point one four", and
Number(3.14159, places=4) as "three point one four one six". Numbers can be
added, subtracted, multiplied, divided and compared.

ChatGPT wrote the first version of this class, and Claude added rounding and
the math operators.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Context, Decimal, InvalidOperation
from functools import total_ordering

# A private decimal "workspace" with enough precision for numbers just under
# one decillion plus plenty of decimal places, and school-style rounding
# (.5 goes up).
_CTX = Context(prec=60, rounding=ROUND_HALF_UP)
_LIMIT = Decimal(10) ** 33

# The most decimal places a Number will speak. More than this rambles.
MAX_PLACES = 10


@total_ordering
class Number:
    """
    A number that speaks itself in words.

    str(Number(x)) gives the words, rounded to places decimal places.
    The exact value is kept in value for math and comparisons.
    """

    ONES = (
        "zero",
        "one",
        "two",
        "three",
        "four",
        "five",
        "six",
        "seven",
        "eight",
        "nine",
        "ten",
        "eleven",
        "twelve",
        "thirteen",
        "fourteen",
        "fifteen",
        "sixteen",
        "seventeen",
        "eighteen",
        "nineteen",
    )

    TENS = (
        "",
        "",
        "twenty",
        "thirty",
        "forty",
        "fifty",
        "sixty",
        "seventy",
        "eighty",
        "ninety",
    )

    SCALES = (
        "",
        "thousand",
        "million",
        "billion",
        "trillion",
        "quadrillion",
        "quintillion",
        "sextillion",
        "septillion",
        "octillion",
        "nonillion",
    )

    def __init__(self, value: Number | float | str | Decimal, places: int = 2) -> None:
        """value is the exact number. places is how many decimal places to
        speak, from 0 (whole numbers only) to MAX_PLACES."""
        if isinstance(places, bool) or not isinstance(places, int):
            raise TypeError("places must be a whole number, like 2.")
        if not 0 <= places <= MAX_PLACES:
            raise ValueError(f"places must be from 0 to {MAX_PLACES}.")
        self.value = self._to_decimal(value)
        self.places = places

    # ---------- conversion helpers ----------

    @staticmethod
    def _to_decimal(value: Number | float | str | Decimal) -> Decimal:
        """Turn an int, float, str, Decimal, or Number into an exact Decimal."""
        if isinstance(value, Number):
            return value.value

        if isinstance(value, bool):
            raise TypeError("Number does not accept True or False.")

        if isinstance(value, float):
            # str() first, so 2.675 stays 2.675 instead of 2.67499999...
            value = str(value)

        if not isinstance(value, (int, str, Decimal)):
            raise TypeError("Number requires an int, float, str, or Decimal.")

        try:
            result = Decimal(value)
        except InvalidOperation:
            raise ValueError(f"Can't read {value!r} as a number.") from None

        if not result.is_finite():
            raise ValueError("Number can't be infinity or NaN.")

        if result.copy_abs() >= _LIMIT:
            raise ValueError("Number must be smaller than one decillion.")

        return result

    @classmethod
    def _other(cls, other: object) -> Decimal:
        """Convert the other side of a math operation, or signal 'not supported'."""
        if isinstance(other, bool):
            return NotImplemented
        if isinstance(other, (Number, int, float, Decimal)):
            return cls._to_decimal(other)
        return NotImplemented

    # ---------- math operators ----------

    def __add__(self, other: object) -> Number:
        """
        Add another number to this one, like Number(2) + 3.

        Args:
            other: A Number, int, float or Decimal.

        Returns:
            A new Number with this one's places, or NotImplemented for
            things that aren't numbers.
        """

        other = self._other(other)
        if other is NotImplemented:
            return NotImplemented
        return Number(_CTX.add(self.value, other), self.places)

    def __radd__(self, other: object) -> Number:
        """
        Add this Number to a plain number on its left, like 3 + Number(2).

        Args:
            other: An int, float or Decimal.

        Returns:
            A new Number with this one's places.
        """

        return self.__add__(other)

    def __sub__(self, other: object) -> Number:
        """
        Subtract another number from this one, like Number(5) - 2.

        Args:
            other: A Number, int, float or Decimal.

        Returns:
            A new Number with this one's places.
        """

        other = self._other(other)
        if other is NotImplemented:
            return NotImplemented
        return Number(_CTX.subtract(self.value, other), self.places)

    def __rsub__(self, other: object) -> Number:
        """
        Subtract this Number from a plain number, like 5 - Number(2).

        Args:
            other: An int, float or Decimal.

        Returns:
            A new Number with this one's places.
        """

        other = self._other(other)
        if other is NotImplemented:
            return NotImplemented
        return Number(_CTX.subtract(other, self.value), self.places)

    def __mul__(self, other: object) -> Number:
        """
        Multiply this Number by another number, like Number(2) * 3.

        Args:
            other: A Number, int, float or Decimal.

        Returns:
            A new Number with this one's places.
        """

        other = self._other(other)
        if other is NotImplemented:
            return NotImplemented
        return Number(_CTX.multiply(self.value, other), self.places)

    def __rmul__(self, other: object) -> Number:
        """
        Multiply a plain number by this Number, like 3 * Number(2).

        Args:
            other: An int, float or Decimal.

        Returns:
            A new Number with this one's places.
        """

        return self.__mul__(other)

    def __truediv__(self, other: object) -> Number:
        """
        Divide this Number by another number, like Number(6) / 3.

        Args:
            other: A Number, int, float or Decimal.

        Returns:
            A new Number with this one's places.

        Raises:
            ZeroDivisionError: If other is zero.
        """

        other = self._other(other)
        if other is NotImplemented:
            return NotImplemented
        if other == 0:
            raise ZeroDivisionError("Can't divide by zero.")
        return Number(_CTX.divide(self.value, other), self.places)

    def __rtruediv__(self, other: object) -> Number:
        """
        Divide a plain number by this Number, like 6 / Number(3).

        Args:
            other: An int, float or Decimal.

        Returns:
            A new Number with this one's places.

        Raises:
            ZeroDivisionError: If this Number is zero.
        """

        other = self._other(other)
        if other is NotImplemented:
            return NotImplemented
        if self.value == 0:
            raise ZeroDivisionError("Can't divide by zero.")
        return Number(_CTX.divide(other, self.value), self.places)

    def __neg__(self) -> Number:
        """
        Flip the sign, like -Number(3).

        Returns:
            A new Number with the opposite sign and the same places.
        """

        return Number(self.value.copy_negate(), self.places)

    def __abs__(self) -> Number:
        """
        Drop the sign, like abs(Number(-3)).

        Returns:
            A new Number that isn't negative, with the same places.
        """

        return Number(self.value.copy_abs(), self.places)

    # ---------- comparisons ----------

    def __eq__(self, other: object) -> bool:
        """
        Check whether two numbers are equal, using exact values, not
        rounded ones.

        Args:
            other: A Number, int, float or Decimal.

        Returns:
            True if they're equal, or NotImplemented for things that
            aren't numbers.
        """

        other = self._other(other)
        if other is NotImplemented:
            return NotImplemented
        return self.value == other

    def __lt__(self, other: object) -> bool:
        """
        Check whether this Number is smaller. total_ordering builds the
        other comparisons from this one and __eq__.

        Args:
            other: A Number, int, float or Decimal.

        Returns:
            True if this Number is smaller than other.
        """

        other = self._other(other)
        if other is NotImplemented:
            return NotImplemented
        return self.value < other

    def __hash__(self) -> int:
        """
        Hash by exact value, so Number(2) and 2 land in the same spot in
        a set or dictionary.

        Returns:
            The hash of the exact value.
        """

        return hash(self.value)

    # ---------- conversions back to plain Python ----------

    def __int__(self) -> int:
        """
        Turn into a plain int, dropping any decimal part.

        Returns:
            The whole number part of the exact value.
        """

        return int(self.value)

    def __float__(self) -> float:
        """
        Turn into a plain float.

        Returns:
            The exact value as a float.
        """

        return float(self.value)

    def __bool__(self) -> bool:
        """
        Count as false when zero, like plain numbers do.

        Returns:
            False for zero, True for anything else.
        """

        return self.value != 0

    def __repr__(self) -> str:
        """
        Show the Number the way it was made, for debugging.

        Returns:
            Text like Number('2.5', places=2).
        """

        return f"Number('{self.value.normalize():f}', places={self.places})"

    # ---------- words ----------

    @classmethod
    def _under_thousand(cls, number: int) -> str:
        """
        Say a whole number from 0 to 999 in words.

        Args:
            number: The number, from 0 to 999.

        Returns:
            Words like "three hundred forty-two", or empty text for 0.
        """

        words = []

        hundreds, remainder = divmod(number, 100)

        if hundreds:
            words.extend((cls.ONES[hundreds], "hundred"))

        if remainder >= 20:
            tens, ones = divmod(remainder, 10)
            if ones:
                words.append(f"{cls.TENS[tens]}-{cls.ONES[ones]}")
            else:
                words.append(cls.TENS[tens])

        elif remainder:
            words.append(cls.ONES[remainder])

        return " ".join(words)

    @classmethod
    def _whole_to_words(cls, number: int) -> str:
        """
        Say any whole number that isn't negative in words, in groups of
        three digits with commas between them.

        Args:
            number: The whole number.

        Returns:
            Words like "one thousand, two hundred thirty-four".
        """

        if number == 0:
            return "zero"

        groups = []

        while number:
            number, remainder = divmod(number, 1000)

            if remainder:
                words = cls._under_thousand(remainder)
                scale = cls.SCALES[len(groups)]

                if scale:
                    words += " " + scale

                groups.append(words)
            else:
                groups.append("")

        return ", ".join(group for group in reversed(groups) if group)

    def rounded(self) -> Decimal:
        """The value rounded to this Number's places, as a Decimal."""
        return _CTX.quantize(self.value, Decimal(1).scaleb(-self.places))

    def __str__(self) -> str:
        """
        Say the number in words, rounded to this Number's places.

        Returns:
            Words like "negative two point five".
        """

        # Rounding happens only here, on a copy, so the exact value never changes.
        value = self.rounded()
        if value == 0:
            # Also catches tiny negatives like -0.001, so nobody hears
            # "negative zero".
            return "zero"

        whole_digits, _, decimal_digits = f"{value.copy_abs():f}".partition(".")
        result = self._whole_to_words(int(whole_digits))

        decimal_digits = decimal_digits.rstrip("0")
        if decimal_digits:
            result += " point " + " ".join(self.ONES[int(d)] for d in decimal_digits)

        if value < 0:
            result = "negative " + result

        return result
