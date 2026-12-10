"""Research-only, chronological evaluation of externally labelled SPX events.

Inputs are supplied by the researcher. This module cannot certify their provenance.
No price data or success probabilities are fabricated.
"""
from __future__ import annotations

import csv
from collections import Counter
from datetime import datetime
import io
import math
from statistics import mean, stdev

VERSION = "spx-edge-library-v1"
SETUPS = {
    "DEM_REJECTION": "Expected Move Rejection",
    "VWAP_REVERSION": "VWAP Mean Reversion",
    "GAMMA_FLIP_BREAKOUT": "Gamma Flip Breakout",
    "VALUE_AREA_REJECTION": "Value Area Rejection",
    "OPENING_RANGE_BREAKOUT": "Opening Range Breakout",
}
FIELDS = ("event_id", "setup", "instrument", "rules_version", "regime", "signal_at",
          "feature_available_at", "entry_at", "exit_at", "direction", "entry", "stop",
          "target", "exit_price", "exit_reason", "cost_points", "source", "quality")


def stamp(s):
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if t.utcoffset() is None:
        raise ValueError("Timezone required")
    return t


def parse_events(raw):
    """Strict CSV validation. Reject entire dataset on malformed records."""
    reader = csv.DictReader(io.StringIO(raw))
    if not reader.fieldnames or set(FIELDS) - set(reader.fieldnames):
        raise ValueError("Missing required columns: " + ", ".join(sorted(set(FIELDS) - set(reader.fieldnames or []))))
    events, ids = [], set()
    for i, row in enumerate(reader, 2):
        try:
            if None in row or any(not row.get(k, "").strip() for k in FIELDS):
                raise ValueError("Empty or malformed field")
            if row["event_id"] in ids:
                raise ValueError("Duplicate event ID")
            if row["setup"] not in SETUPS or row["quality"] != "VALID":
                raise ValueError("Unknown setup or unqualified data")
            signal, available, entry_at, end = [stamp(row[k]) for k in
                ("signal_at", "feature_available_at", "entry_at", "exit_at")]
            if not available <= signal < entry_at < end:
                raise ValueError("Invalid chronological ordering / look-ahead")
            entry, stop, target, exit_price, cost = [float(row[k]) for k in
                ("entry", "stop", "target", "exit_price", "cost_points")]
            if not all(math.isfinite(x) for x in (entry, stop, target, exit_price, cost)):
                raise ValueError("Non-finite price/cost")
            direction = {"LONG": 1, "SHORT": -1}[row["direction"]]
            if min(entry, stop, target, exit_price) <= 0 or cost < 0:
                raise ValueError("Prices must be positive; costs nonnegative")
            risk = direction * (entry - stop)
            if risk <= 0 or direction * (target - entry) <= 0:
                raise ValueError("Inconsistent stop/target")
            reason = row["exit_reason"]
            if reason not in ("TARGET", "STOP", "TIMEOUT", "OTHER"):
                raise ValueError("Unknown exit reason")
            if reason == "TARGET" and direction * (exit_price - target) < -1e-8:
                raise ValueError("Target label inconsistent with fill")
            if reason == "STOP" and direction * (exit_price - stop) > 1e-8:
                raise ValueError("Stop label inconsistent with fill")
            net = (direction * (exit_price - entry) - cost) / risk
            if not math.isfinite(net):
                raise ValueError("Non-finite net return")
            events.append({**row, "start": entry_at, "end": end, "signal": signal,
                           "net_r": net, "cost_r": cost / risk})
            ids.add(row["event_id"])
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
            raise ValueError(f"CSV line {i}: {exc}") from exc
    return events


def _metrics(events, extra_cost_r=0.0):
    values = [e["net_r"] - extra_cost_r for e in events]
    n = len(values)
    if not n:
        return {"n": 0, "net_ev_r": None, "win_rate": None}
    wins = [v for v in values if v > 0]
    losses = [-v for v in values if v < 0]
    equity = peak = max_dd = 0.0
    for v in values:
        equity += v
        peak = max(peak, equity)
        max_dd = max(max_dd, peak - equity)
    return {"n": n, "net_ev_r": mean(values), "win_rate": len(wins) / n,
            "average_win_r": mean(wins) if wins else None,
            "average_loss_r": mean(losses) if losses else None,
            "std_r": stdev(values) if n > 1 else None,
            "max_drawdown_r": max_dd, "exit_counts": dict(Counter(e["exit_reason"] for e in events))}


def evaluate_library(events, cutoff, extra_cost_r=0.10):
    """One explicit, fixed temporal holdout; no parameter tuning.
    Within each setup/instrument/rules version/regime discard overlapping
    events conservatively, and purge any label not finalized before cutoff.
    Independent groups are not combined into a portfolio.
    """
    split = stamp(cutoff)
    if not math.isfinite(extra_cost_r) or extra_cost_r < 0:
        raise ValueError("Extra cost must be nonnegative and finite")
    groups = {}
    for e in events:
        key = tuple(e[k] for k in ("setup", "instrument", "rules_version", "regime"))
        groups.setdefault(key, []).append(e)
    results = []
    for key, group in sorted(groups.items()):
        accepted = []
        last_end = None
        overlap = purged = 0
        for e in sorted(group, key=lambda x: (x["start"], x["event_id"])):
            if e["signal"] < split <= e["end"]:
                purged += 1
                continue
            if last_end is not None and e["start"] <= last_end:
                overlap += 1
                continue
            accepted.append(e)
            last_end = e["end"]
        train = [e for e in accepted if e["end"] < split]
        test = [e for e in accepted if e["signal"] >= split]
        a, b = _metrics(train), _metrics(test)
        # Freeze the simple training frequency before the holdout; this is a
        # baseline probability of positive net R, not target-hit probability.
        p = a["win_rate"]
        brier = mean((p - float(e["net_r"] > 0)) ** 2 for e in test) if p is not None and test else None
        results.append({"setup": key[0], "instrument": key[1], "rules_version": key[2],
                        "regime": key[3], "train": a, "holdout": b,
                        "holdout_stress": _metrics(test, extra_cost_r),
                        "overlap_excluded": overlap, "boundary_purged": purged,
                        "brier_baseline": brier,
                        "state": "INSUFFICIENT_SAMPLE" if len(train) < 100 or len(test) < 50
                        else "RESEARCH_ONLY_UNCERTIFIED"})
    return results
