"""Deterministic fixed-window lump-sum versus monthly DCA comparison.

This module implements one pure calculation, :func:`compare_window`.  It
performs no I/O, generates no calendar dates, and fills no missing values.

Caller-supplied sessions are authoritative
------------------------------------------
``sessions`` is the exact list of expected ISO session dates in the fixed
window.  The caller constructs it from official holidays and a verified
benchmark reference.  Consequently, a calendar date omitted from
``sessions`` (for example, a valid holiday) needs no price and is never
synthesised.  Conversely, every supplied session needs a price: there is no
forward filling, interpolation, weekend/holiday padding, or segment
stitching.

``anchors`` is the list of the first expected session of each month in the
window, in chronological order.  ``final_date`` must be exactly the last
supplied session.  Prices keyed by dates outside ``sessions`` are ignored
entirely, including for drawdown.

Formulas
--------
Let ``first`` be the (converted) price on ``sessions[0]``, ``final`` be the
(converted) price on ``final_date``, and ``anchor_price`` be the converted
price on each anchor date.  The returned fractional returns are::

    lump    = final / first - 1
    dca     = final * sum(1 / anchor_price for each anchor)
              / len(anchors) - 1
    drawdown = min over sessions in order of
               converted_price / running_peak - 1

``drawdown`` is therefore zero or negative.  The DCA formula values equal
cash purchases made at each anchor price; the fractional return removes the
common purchase amount.  Sums use :func:`math.fsum` for determinism.

Currency conversion
-------------------
Only ``"USD"`` and ``"TWD"`` are supported, for both ``currency`` (the
reporting currency) and ``market_currency`` (the currency of ``prices``).
An unsupported currency raises ``ValueError("fx")``, including when both
currencies are the same unsupported value.

When the supported currencies are the same, FX is bypassed entirely.
Otherwise conversion uses ``fx``, a chronological sequence of
``(iso_date, close)`` pairs, with the same direction and strictly-prior
rule as ``convertQuotes`` in ``docs/assets/dca-core.js``:

* USD market price to TWD multiplies by the FX close;
* TWD market price to USD divides by the FX close.

For each session, the selected FX close is the latest entry dated strictly
before that session date.  Same-day and future closes are never used.  The
selected close must be positive and finite and at most seven calendar days
old (exactly seven days is allowed).  Unlike the JavaScript helper, which
returns usable segments, this fixed-window function requires exact session
coverage, so any session without a usable strictly prior FX close fails
with ``ValueError("fx")`` instead of stitching across a gap.

Errors
------
All failures raise ``ValueError`` with exactly one of these arguments:

``"history"``
    The window or its in-session prices are structurally insufficient or
    invalid: empty sessions/anchors/prices, a malformed, duplicate, or
    non-chronological date, an anchor outside ``sessions``,
    ``final_date`` other than the last session, a non-mapping ``prices``,
    or an in-session price that is boolean, non-numeric, non-finite, or
    not positive.

``"missing_session"``
    A supplied session -- including an anchor or the final session once
    the window shape above is valid -- has no price in ``prices``.

``"fx"``
    The currency pair is unsupported, or conversion is needed but a
    session has no strictly prior FX close within seven calendar days,
    or the selected FX close is boolean, non-numeric, non-finite, or not
    positive.
"""

import math
import numbers
import re
from bisect import bisect_left
from collections.abc import Mapping
from datetime import date

__all__ = ["compare_window"]

_SUPPORTED_CURRENCIES = frozenset({"USD", "TWD"})
_MAX_FX_AGE_DAYS = 7
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _parse_iso_date(value):
    """Return the ``date`` for a canonical ``YYYY-MM-DD`` string, else None."""
    if not isinstance(value, str) or _ISO_DATE.fullmatch(value) is None:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _parse_iso_date_sequence(value):
    """Validate a non-empty, strictly chronological ISO date sequence."""
    if isinstance(value, (str, bytes, Mapping)):
        raise ValueError("history")
    try:
        items = list(value)
    except TypeError:
        raise ValueError("history") from None
    if not items:
        raise ValueError("history")

    parsed = []
    previous = None
    for item in items:
        current = _parse_iso_date(item)
        if current is None or (previous is not None and current <= previous):
            raise ValueError("history")
        parsed.append(current)
        previous = current
    return items, parsed


def _positive_finite_float(value):
    """Return ``value`` as a positive finite float, else ``None``."""
    if isinstance(value, bool) or not isinstance(value, numbers.Number):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(number) or number <= 0:
        return None
    return number


def _fx_entries(fx):
    """Collect parseable ``(date, sequence_index, raw_close)`` FX entries."""
    if isinstance(fx, (str, bytes, Mapping)):
        raise ValueError("fx")
    try:
        iterator = iter(fx)
    except TypeError:
        raise ValueError("fx") from None

    entries = []
    for index, entry in enumerate(iterator):
        try:
            fx_date_value, raw_close = entry
        except (TypeError, ValueError):
            continue
        fx_date = _parse_iso_date(fx_date_value)
        if fx_date is not None:
            entries.append((fx_date, index, raw_close))
    return entries


def _convert_price(raw_price, session_date, fx_entries, fx_dates, multiply):
    """Convert using the latest close strictly earlier than the session."""
    index = bisect_left(fx_dates, session_date) - 1
    if index < 0:
        raise ValueError("fx")
    fx_date, _, raw_close = fx_entries[index]
    if (session_date - fx_date).days > _MAX_FX_AGE_DAYS:
        raise ValueError("fx")
    rate = _positive_finite_float(raw_close)
    if rate is None:
        raise ValueError("fx")

    converted = raw_price * rate if multiply else raw_price / rate
    if not math.isfinite(converted):
        raise ValueError("fx")
    return converted


def compare_window(
    prices,
    sessions,
    anchors,
    final_date,
    currency,
    market_currency,
    fx=(),
):
    """Compare lump-sum and monthly-anchor DCA returns over a fixed window.

    Parameters
    ----------
    prices:
        Mapping of ISO date strings to positive prices.  Only entries for
        supplied sessions are used or validated.
    sessions:
        Non-empty, strictly chronological expected ISO session dates.
    anchors:
        Non-empty, strictly chronological subset of ``sessions`` giving the
        first expected session of each month.
    final_date:
        ISO date exactly equal to ``sessions[-1]``.
    currency:
        Reporting currency, ``"USD"`` or ``"TWD"``.
    market_currency:
        Currency of ``prices``, ``"USD"`` or ``"TWD"``.
    fx:
        Chronological ``(iso_date, close)`` pairs used only when the two
        supported currencies differ.

    Returns
    -------
    dict
        ``{"lump": float, "dca": float, "drawdown": float}`` fractional
        returns, with ``drawdown`` zero or negative.

    Raises
    ------
    ValueError
        With argument ``"history"``, ``"missing_session"``, or ``"fx"`` as
        specified in the module docstring.
    """
    if currency not in _SUPPORTED_CURRENCIES or (
        market_currency not in _SUPPORTED_CURRENCIES
    ):
        raise ValueError("fx")

    session_strings, session_dates = _parse_iso_date_sequence(sessions)
    anchor_strings, _anchor_dates = _parse_iso_date_sequence(anchors)

    final_parsed = _parse_iso_date(final_date)
    if final_parsed is None or final_parsed != session_dates[-1]:
        raise ValueError("history")
    if not set(anchor_strings).issubset(session_strings):
        raise ValueError("history")

    if not isinstance(prices, Mapping) or not prices:
        raise ValueError("history")

    raw_prices = []
    for session in session_strings:
        if session not in prices:
            raise ValueError("missing_session")
        raw_price = _positive_finite_float(prices[session])
        if raw_price is None:
            raise ValueError("history")
        raw_prices.append(raw_price)

    if currency == market_currency:
        converted_prices = raw_prices
    else:
        entries = sorted(_fx_entries(fx), key=lambda entry: (entry[0], entry[1]))
        fx_dates = [entry[0] for entry in entries]
        multiply = market_currency == "USD"
        converted_prices = [
            _convert_price(raw_price, session_date, entries, fx_dates, multiply)
            for raw_price, session_date in zip(raw_prices, session_dates)
        ]

    converted_by_date = dict(zip(session_strings, converted_prices))
    final_price = converted_by_date[final_date]

    lump = final_price / converted_prices[0] - 1.0
    dca = (
        final_price
        * math.fsum(
            1.0 / converted_by_date[anchor] for anchor in anchor_strings
        )
        / len(anchor_strings)
        - 1.0
    )

    peak = converted_prices[0]
    drawdown = 0.0
    for converted_price in converted_prices:
        peak = max(peak, converted_price)
        drawdown = min(drawdown, converted_price / peak - 1.0)

    return {
        "lump": float(lump),
        "dca": float(dca),
        "drawdown": float(drawdown),
    }
