"""Descriptive macro evidence, never a calibrated entry or return signal.

No macro probabilities, cross-asset forecasts or proprietary numeric spreads.
Each driver uses only independently dated, qualified observations. An absent
driver must not be interpreted as neutral or as a passed investment gate.
"""
from __future__ import annotations

from datetime import datetime, timezone
import math

from .macro import SERIES

CREDIT = {"BAMLC0A0CM", "BAMLH0A0HYM2"}
CONTEXT = ("CPIAUCSL", "INDPRO", "DGS10", "DFII10", "T10YIE",
           "NFCI", "BAMLC0A0CM", "BAMLH0A0HYM2")


def _instant(value):
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc) if dt.tzinfo else None
    except (ValueError, TypeError):
        return None


def _finite(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (ValueError, TypeError, OverflowError):
        return None


def macro_drivers(macro, *, as_of=None):
    """Return descriptive drivers and explicit numeric/provenance coverage.

    Freshness uses observation dates and acquisition timestamps, not the
    time the dashboard was opened. Metadata-only does not imply a known level.
    """
    now = _instant(as_of) if as_of is not None else datetime.now(timezone.utc)
    if now is None:
        raise ValueError("Timezone-aware evaluation time required")
    observations = (macro or {}).get("observations")
    if hasattr(observations, "to_dict"):
        observations = observations.to_dict("records")
    rows = {r.get("series"): r for r in observations or []
            if isinstance(r, dict) and r.get("series") in SERIES}
    result = []
    for code in CONTEXT:
        name, unit, age = SERIES[code]
        row = rows.get(code, {})
        observed = row.get("observed_at")
        acquired = _instant(row.get("retrieved_at"))
        day = None
        try:
            if isinstance(observed, str) and len(observed) == 10:
                day = datetime.fromisoformat(observed).date()
        except ValueError:
            pass
        fresh = (day is not None and acquired is not None
                 and acquired.date() >= day and acquired <= now
                 and 0 <= (now.date() - day).days <= age
                 and row.get("stale") is not True)
        qualified = row.get("status") in ("VALID", "DEGRADED", "ARCHIVED_METADATA")
        value = _finite(row.get("value"))
        if not qualified or day is None or acquired is None:
            state, meaning, value = "MISSING", "No qualified observation", None
        elif not fresh:
            state, meaning, value = "STALE", "Outside observation freshness window", None
        elif code in CREDIT:
            state, meaning, value = "METADATA_ONLY", "Source acquired; level not republished", None
        elif value is None or row.get("status") == "ARCHIVED_METADATA":
            state, meaning, value = "METADATA_ONLY", "Numeric observation unavailable", None
        else:
            state = "OBSERVED"
            if code == "DFII10":
                meaning = ("Positive real yield: real-rate hurdle for duration assets"
                           if value > 0 else "Non-positive real yield: lower real-rate hurdle")
            elif code == "NFCI":
                meaning = ("Financial conditions tighter than historical average" if value > 0
                           else "Financial conditions looser than historical average" if value < 0
                           else "Financial conditions at historical average")
            elif code == "T10YIE":
                meaning = "Market-implied inflation compensation; includes risk/liquidity premia"
            elif code == "DGS10":
                meaning = "Nominal ten-year discount-rate reference; level alone is not a trend"
            else:
                meaning = "Published index level; growth/inflation requires calendar comparisons"
        result.append(dict(series=code, name=name, unit=unit, state=state,
                           value=value, observed_at=observed, retrieved_at=row.get("retrieved_at"), source=row.get("source"),
                           attribution=row.get("source_attribution"),
                           source_url=row.get("source_url"), meaning=meaning))
    return {"drivers": result,
            "numeric": sum(r["state"] == "OBSERVED" for r in result),
            "metadata_only": sum(r["state"] == "METADATA_ONLY" for r in result),
            "stale": sum(r["state"] == "STALE" for r in result),
            "missing": sum(r["state"] == "MISSING" for r in result),
            "total": len(result),
            "status": "CONTEXT_ONLY",
            "entry_permission": False}
