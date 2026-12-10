"""Jane Street-inspired decision-quality research, not a proprietary model."""
from __future__ import annotations

import math

MODEL_VERSION = "jane-street-ev-v1"


def _number(value):
    if isinstance(value, bool):
        raise ValueError("Boolean is not a numeric assumption")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("Assumptions must be finite")
    return value


def binary_scenario(probability, reward, loss, costs, probability_low, probability_high):
    """Two mutually exclusive outcomes; all payoffs in the same units.
    Assumptions only: no calibration, sizing approval or trade signal.
    """
    p, w, l, c, lo, hi = map(_number, (
        probability, reward, loss, costs, probability_low, probability_high))
    if not 0 <= lo <= p <= hi <= 1 or w <= 0 or l <= 0 or c < 0:
        raise ValueError("Require 0 <= low <= p <= high <= 1, positive payoff/loss and nonnegative costs")
    total = w + l
    if not math.isfinite(total):
        raise ValueError("Payoffs too large")
    def ev(q):
        return q * w - (1 - q) * l - c
    values = (ev(p), ev(lo), ev(hi))
    breakeven = (l + c) / total
    if not all(math.isfinite(v) for v in (*values, breakeven)):
        raise ValueError("Scenario exceeds numeric range")
    return {
        "expected_value": values[0], "ev_low": values[1], "ev_high": values[2],
        "break_even_probability": breakeven, "reward_risk": w / l,
        "state": "HYPOTHETICAL", "model_version": MODEL_VERSION,
    }


def committee_assessment(row):
    """Fail closed: existing market snapshots do not contain a certified payoff
    distribution or calibrated, out-of-sample setup probabilities.
    Never derive a probability from the opportunity rank or technical score.
    """
    return {
        "engine": "Jane Street", "state": "ABSTAIN",
        "thesis": "Decision quality and net expected value cannot be certified from price structure alone.",
        "evidence": ["Probability and realized outcome must be evaluated separately."],
        "missing": [
            "Defined entry, exit, invalidation and time horizon",
            "Point-in-time setup history and net payoff distribution",
            "Out-of-sample probability calibration with uncertainty",
            "Execution costs, tail risk and portfolio risk budget",
        ],
        "confidence": "UNAVAILABLE",
        "model_version": MODEL_VERSION,
    }
