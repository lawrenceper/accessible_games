"""
number.py

Number turns numbers into words for speech, so every voice says them the
same way: Number(3) speaks as "three", Number(2.5) as "two point five", and
Number(-1234) as "negative one thousand, two hundred thirty-four".

Use str(Number(x)) or an f-string like f"{Number(x)} percent" whenever the
framework or a game speaks a number. Values are rounded to two decimal places,
and Numbers can be added, subtracted, multiplied, divided and compared.

ChatGPT wrote the first version of this class, and Claude added rounding and
the math operators.
"""

from decimal import ROUND_HALF_UP, Context, Decimal, InvalidOperation
from functools import total_ordering

# A private decimal "workspace" with enough precision for numbers just under
# one decillion plus two decimal places, and school-style rounding (.5 goes up).
_CTX = Context(prec=60, rounding=ROUND_HALF_UP)
_CENTS = Decimal("0.01")
_LIMIT = Decimal(10) ** 33


@total_ordering
class Number:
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

    def __init__(self, value):
        self.value = self._to_decimal(value)

    # ---------- conversion helpers ----------

    @staticmethod
    def _to_decimal(value):
        """Turn an int, float, str, Decimal, or Number into a rounded Decimal."""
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

        result = _CTX.quantize(result, _CENTS)

        if result.copy_abs() >= _LIMIT:
            raise ValueError("Number must be smaller than one decillion.")

        return result

    @classmethod
    def _other(cls, other):
        """Convert the other side of a math operation, or signal 'not supported'."""
        if isinstance(other, bool):
            return NotImplemented
        if isinstance(other, (Number, int, float, Decimal)):
            return cls._to_decimal(other)
        return NotImplemented

    # ---------- math operators ----------

    def __add__(self, other):
        other = self._other(other)
        if other is NotImplemented:
            return NotImplemented
        return Number(_CTX.add(self.value, other))

    def __radd__(self, other):
        return self.__add__(other)

    def __sub__(self, other):
        other = self._other(other)
        if other is NotImplemented:
            return NotImplemented
        return Number(_CTX.subtract(self.value, other))

    def __rsub__(self, other):
        other = self._other(other)
        if other is NotImplemented:
            return NotImplemented
        return Number(_CTX.subtract(other, self.value))

    def __mul__(self, other):
        other = self._other(other)
        if other is NotImplemented:
            return NotImplemented
        return Number(_CTX.multiply(self.value, other))

    def __rmul__(self, other):
        return self.__mul__(other)

    def __truediv__(self, other):
        other = self._other(other)
        if other is NotImplemented:
            return NotImplemented
        if other == 0:
            raise ZeroDivisionError("Can't divide by zero.")
        return Number(_CTX.divide(self.value, other))

    def __rtruediv__(self, other):
        other = self._other(other)
        if other is NotImplemented:
            return NotImplemented
        if self.value == 0:
            raise ZeroDivisionError("Can't divide by zero.")
        return Number(_CTX.divide(other, self.value))

    def __neg__(self):
        return Number(self.value.copy_negate())

    def __abs__(self):
        return Number(self.value.copy_abs())

    # ---------- comparisons ----------

    def __eq__(self, other):
        other = self._other(other)
        if other is NotImplemented:
            return NotImplemented
        return self.value == other

    def __lt__(self, other):
        other = self._other(other)
        if other is NotImplemented:
            return NotImplemented
        return self.value < other

    def __hash__(self):
        return hash(self.value)

    # ---------- conversions back to plain Python ----------

    def __int__(self):
        return int(self.value)

    def __float__(self):
        return float(self.value)

    def __bool__(self):
        return self.value != 0

    def __repr__(self):
        return f"Number('{self.value.normalize():f}')"

    # ---------- words ----------

    @classmethod
    def _under_thousand(cls, number):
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
    def _whole_to_words(cls, number):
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

    def __str__(self):
        if self.value == 0:
            return "zero"

        magnitude = self.value.copy_abs()
        whole = int(magnitude)
        cents = int(_CTX.multiply(_CTX.subtract(magnitude, whole), 100))

        result = self._whole_to_words(whole)

        if cents:
            digits = f"{cents:02d}".rstrip("0")
            result += " point " + " ".join(self.ONES[int(d)] for d in digits)

        if self.value < 0:
            result = "negative " + result

        return result
