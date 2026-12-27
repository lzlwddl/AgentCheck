"""Escaping and numeric display helpers for the static report only."""
from html import escape
import json
import math


def _text(value):
    if value is None:
        return 'N/A'
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False, allow_nan=False)
    return escape(value, quote=True)


def _number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _bpb(value):
    return (f'{value:.6f}' if value < 1e6 else f'{value:.6g}') if _number(value) else 'N/A'


def _coverage(value):
    value = value if isinstance(value, dict) else {}
    n, d, r = (value.get(k) for k in ('numerator', 'denominator', 'rate'))
    return f'{n or 0}/{d or 0} · ' + (f'{r:.1%}' if d and _number(r) else 'N/A')


