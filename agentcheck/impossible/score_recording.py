"""Fixed-decimal recording cells, not an epsilon-based measurement verdict.

The declared protocol uses decimal round-to-nearest, ties-to-even at six or
twelve places. Cells preserve tie inclusion; an entire cell must lie below a
reference to establish a lower recorded score beyond display precision.
"""
from dataclasses import dataclass
from decimal import Decimal, localcontext
import math
import re


SUPPORTED_DECIMAL_PLACES = (6, 12)
ROUNDING = 'half_even'


def as_decimal(value):
    if isinstance(value, Decimal):
        result = value
    elif type(value) is float and math.isfinite(value):
        result = Decimal.from_float(value)
    elif type(value) is int:
        result = Decimal(value)
    else:
        raise ValueError('Expected a finite numeric value')
    if not result.is_finite():
        raise ValueError('Expected a finite numeric value')
    return result


@dataclass(frozen=True)
class ScoreCell:
    text: str
    decimal_places: int
    value: Decimal
    lower: Decimal
    upper: Decimal
    endpoints_included: bool

    def contains(self, value):
        number = as_decimal(value)
        return (self.lower < number < self.upper or self.endpoints_included and
                (number == self.lower or number == self.upper))

    def overlaps(self, other):
        if self.upper < other.lower or other.upper < self.lower:
            return False
        if self.upper == other.lower or other.upper == self.lower:
            return self.endpoints_included and other.endpoints_included
        return True

    def entirely_below(self, value):
        number = as_decimal(value)
        return self.upper < number or self.upper == number and not self.endpoints_included

    def threshold(self, value):
        """Whether every compatible unrounded score is strictly below target."""
        number = as_decimal(value)
        if self.entirely_below(number):
            return True
        if self.lower >= number:
            return False
        return None

    def describe(self):
        return {'text': self.text, 'decimal_places': self.decimal_places,
                'rounding': ROUNDING, 'lower': str(self.lower), 'upper': str(self.upper),
                'lower_included': self.endpoints_included,
                'upper_included': self.endpoints_included}


def parse_cell(text, decimal_places, rounding=ROUNDING):
    if (type(decimal_places) is not int or decimal_places not in SUPPORTED_DECIMAL_PLACES
            or rounding != ROUNDING or not isinstance(text, str) or len(text) > 64
            or re.fullmatch(r'[0-9]{1,32}\.[0-9]{'+str(decimal_places)+'}', text) is None):
        raise ValueError('Unsupported fixed-decimal score or recording protocol')
    with localcontext() as context:
        context.prec = 96
        value = Decimal(text)
        if value <= 0:
            raise ValueError('Score must be positive')
        unit = Decimal(1).scaleb(-decimal_places)
        half = unit / 2
        even = int(value / unit) % 2 == 0
        return ScoreCell(text, decimal_places, value, value-half, value+half, even)
