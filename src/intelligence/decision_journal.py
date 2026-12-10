"""Local/session research journal. Hash identifies content, not a trusted timestamp."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import math

from src.intelligence.jane_street import binary_scenario


def pretrade_record(instrument, setup, horizon, direction, entry, stop, target, costs,
                    probability, probability_low, probability_high, evidence,
                    probability_source, invalidation, now=None):
    if not all(isinstance(s, str) and s.strip() for s in
               (instrument, setup, horizon, evidence, probability_source, invalidation)):
        raise ValueError("Instrument, setup, horizon, evidence, provenance and invalidation are required")
    if direction not in ("LONG", "SHORT"):
        raise ValueError("Direction must be LONG or SHORT")
    entry, stop, target = map(float, (entry, stop, target))
    if not all(math.isfinite(x) and x > 0 for x in (entry, stop, target)):
        raise ValueError("Finite positive prices required")
    sign = 1 if direction == "LONG" else -1
    risk = sign * (entry - stop)
    reward = sign * (target - entry)
    scenario = binary_scenario(probability, reward, risk, costs, probability_low, probability_high)
    timestamp = now or datetime.now(timezone.utc)
    if timestamp.utcoffset() is None:
        raise ValueError("Timezone-aware timestamp required")
    record = {
        "schema": "decision-journal.pre.v1", "created_at": timestamp.isoformat(),
        "instrument": instrument, "setup": setup, "horizon": horizon,
        "direction": direction, "entry": entry, "stop": stop, "target": target,
        "cost_points": float(costs), "probability": float(probability),
        "probability_low": float(probability_low), "probability_high": float(probability_high),
        "probability_source": probability_source, "evidence": evidence,
        "invalidation": invalidation, "planned_risk_points": risk,
        "scenario": scenario, "status": "HYPOTHETICAL_NOT_APPROVED",
    }
    record["decision_id"] = digest(record)
    return record


def digest(record):
    return hashlib.sha256(json.dumps(record, sort_keys=True, ensure_ascii=False,
                                     allow_nan=False).encode("utf-8")).hexdigest()


def posttrade_record(pre, actual_entry, actual_exit, actual_cost, process_state, notes, now=None):
    original = {k: v for k, v in pre.items() if k != "decision_id"}
    if pre.get("decision_id") != digest(original):
        raise ValueError("Pre-trade record hash mismatch")
    if process_state not in ("FOLLOWED_PLAN", "DEVIATED", "UNKNOWN"):
        raise ValueError("Process adherence classification required")
    if not isinstance(notes, str) or not notes.strip():
        raise ValueError("Review notes required")
    a, b, c = map(float, (actual_entry, actual_exit, actual_cost))
    if not all(math.isfinite(x) for x in (a, b, c)) or min(a, b) <= 0 or c < 0:
        raise ValueError("Invalid actual fills/cost")
    timestamp = now or datetime.now(timezone.utc)
    if timestamp.utcoffset() is None or timestamp <= datetime.fromisoformat(pre["created_at"]):
        raise ValueError("Review must follow the pre-trade record")
    net = (b-a) * (1 if pre["direction"] == "LONG" else -1) - c
    net_r = net / pre["planned_risk_points"]
    if not math.isfinite(net_r):
        raise ValueError("Non-finite result")
    return {"schema": "decision-journal.post.v1", "decision_id": pre["decision_id"],
            "reviewed_at": timestamp.isoformat(), "actual_entry": a, "actual_exit": b,
            "actual_cost_points": c, "net_points": net, "net_r": net_r,
            "realized_outcome": "WIN" if net > 0 else "LOSS" if net < 0 else "FLAT",
            "process_adherence": process_state, "review_notes": notes,
            "decision_quality": "UNVALIDATED"}
