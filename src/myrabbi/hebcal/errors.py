"""Errors for the deterministic calendar / zmanim module.

All of these derive from :class:`myrabbi.errors.FailClosedError`: when a calendar or
zmanim computation cannot be completed with an explicit, named convention, the only safe
behaviour is to *not* produce a value (never a guess).
"""

from __future__ import annotations

from myrabbi.errors import FailClosedError


class HebCalError(FailClosedError):
    """Invalid input to, or impossible request of, the calendar/zmanim module."""


class ConventionRequired(HebCalError):
    """A zman was requested without the explicit convention it depends on.

    Disputed conventions (day model, alot, tzeit, candle-lighting offset, horizon) are never
    defaulted. The caller must pass them.
    """
