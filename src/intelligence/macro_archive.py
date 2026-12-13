"""A small macro publication with public-sector latest values, no raw histories.

The public branch contains only selected latest values, derived regime commentary,
source attribution, freshness metadata and hashes. Proprietary ICE BofA values
and raw histories are never published. This is a personal research dashboard.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen

import pandas as pd

from .macro import SERIES, macro_context
from .store import Store
from .official_macro import CPI_URL, IP_URL

SCHEMA_VERSION = "macro-research-summary.v2"
# Only latest observations, with issuer attribution; never ICE BofA values.
# FRED terms: public-domain and citation-required series may be displayed
# with the original source and FRED acknowledged.
PUBLIC_LEVELS = {
    "CPIAUCSL": "Bureau of Labor Statistics",
    "INDPRO": "Board of Governors of the Federal Reserve System",
    "DGS10": "Board of Governors of the Federal Reserve System via FRED",
    "DFII10": "Board of Governors of the Federal Reserve System via FRED",
    "T10YIE": "Federal Reserve Bank of St. Louis via FRED",
    "NFCI": "Federal Reserve Bank of Chicago via FRED",
}


def _public_value_valid(code, value):
    if code not in PUBLIC_LEVELS or isinstance(value, bool):
        return False
    if not isinstance(value, (int, float)) or not math.isfinite(value):
        return False
    if code in ("CPIAUCSL", "INDPRO"):
        return 0 < value < 1_000_000
    return -100 < value < 100

ARCHIVE_URL = (
    "https://raw.githubusercontent.com/simfed78/"
    "Market-Intelligence-Operations-Console/research-data/"
    "exports/research/macro_latest.json"
)
LOCAL_COPY = Path("data/processed/macro_published_summary.json")


def atomic_json(path, document):
    """Write a validated small derived-only record without partial replacements."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8",
                                         dir=target.parent, suffix=".tmp",
                                         delete=False) as handle:
            temp = Path(handle.name)
            json.dump(document, handle, ensure_ascii=False, sort_keys=True,
                      allow_nan=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        temp.replace(target)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def _utc(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed.astimezone(timezone.utc) if parsed.tzinfo else None
    except (TypeError, ValueError):
        return None


def _digest(document):
    payload = {k: v for k, v in document.items() if k != "integrity_sha256"}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"),
                                      ensure_ascii=False).encode("utf-8")).hexdigest()


def _valid(document, *, now=None):
    now = _utc(now) if now is not None else datetime.now(timezone.utc)
    if not isinstance(document, dict) or document.get("schema_version") != SCHEMA_VERSION:
        return False
    compiled = _utc(document.get("compiled_at"))
    if compiled is None or now is None or compiled > now:
        return False
    if document.get("integrity_sha256") != _digest(document):
        return False
    observations = document.get("observations")
    if not isinstance(observations, list) or not observations or len(observations) > len(SERIES):
        return False
    seen = set()
    for item in observations:
        if not isinstance(item, dict):
            return False
        code = item.get("series")
        if code not in SERIES or code in seen:
            return False
        seen.add(code)
        observed, acquired = item.get("observed_at"), _utc(item.get("retrieved_at"))
        if not isinstance(observed, str) or len(observed) != 10 or acquired is None:
            return False
        try:
            day = datetime.fromisoformat(observed).date()
        except ValueError:
            return False
        if day > compiled.date() or acquired > compiled or acquired.date() < day:
            return False
        if item.get("source_url") != f"https://fred.stlouisfed.org/series/{code}":
            return False
        if not isinstance(item.get("input_sha256"), str) or len(item["input_sha256"]) != 64:
            return False
        if item.get("acquisition_source") not in ("FRED", "FRED-MD","BLS","FRB-G17"):
            return False
        if item.get("acquisition_source") == "FRED-MD" and code not in ("CPIAUCSL", "INDPRO"):
            return False
        if (item.get("acquisition_source") == "BLS" and code != "CPIAUCSL"
                or item.get("acquisition_source") == "FRB-G17" and code != "INDPRO"):
            return False
        if item.get("acquisition_source") == "BLS" and item.get("acquisition_url") != CPI_URL:
            return False
        if item.get("acquisition_source") == "FRB-G17" and item.get("acquisition_url") != IP_URL:
            return False
        if "payload" in item or "api_key" in item:
            return False
        if "value" in item:
            value = item["value"]
            if not _public_value_valid(code, value):
                return False
            if code not in ("CPIAUCSL", "INDPRO") and (
                    item.get("acquisition_source") != "FRED" or
                    item.get("source_attribution") != PUBLIC_LEVELS[code]):
                return False
    derived = document.get("derived_regime")
    if not isinstance(derived, dict):
        return False
    if derived.get("label") is not None and (not isinstance(derived["label"], str) or len(derived["label"]) > 160):
        return False
    if derived.get("reason") is not None and (not isinstance(derived["reason"], str) or len(derived["reason"]) > 750):
        return False
    if any(k not in {"label", "reason", "observation_time"} for k in derived):
        return False
    evaluated = _utc(derived.get("observation_time"))
    if evaluated is None or evaluated > compiled:
        return False
    if derived.get("label") and not {"CPIAUCSL", "INDPRO"}.issubset(seen):
        return False
    return True


def build_archive(root, *, now=None):
    """Compile derived facts from genuine, hash-checked FRED snapshots."""
    now = _utc(now) if now is not None else datetime.now(timezone.utc)
    if now is None:
        raise ValueError("Timezone-aware now required")
    snapshots = Store(Path(root)).latest_snapshots(as_of=now.isoformat())
    result = macro_context(snapshots, now.isoformat())
    observations = []
    for row in result["observations"].to_dict("records"):
        code = row["series"]
        if (row.get("value") is None or pd.isna(row.get("value"))
                or row.get("observed_at") is None):
            continue
        original = snapshots.get("FRED:" + code)
        if not isinstance(original, dict) or original.get("source") not in ("FRED","FRED-MD","BLS","FRB-G17"):
            continue
        item = {
            "series": code,
            "observed_at": row["observed_at"],
            "retrieved_at": row["retrieved_at"],
            "source_url": f"https://fred.stlouisfed.org/series/{code}",
            "acquisition_source": original["source"],
            "input_sha256": original["sha256"],
            **({"acquisition_url": original["source_url"]}
               if original["source"] in ("BLS","FRB-G17") else {}),
        }
        # Display only the latest permitted value with its attribution.
        # ICE credit-spread observations remain provenance-only.
        value = float(row["value"])
        if _public_value_valid(code, value):
            item["value"] = value
            item["source_attribution"] = PUBLIC_LEVELS[code] + (
                " via FRED" if original["source"] in ("FRED","FRED-MD")
                and code in ("CPIAUCSL","INDPRO") else "")
        observations.append(item)
    derived = {
        "label": result["label"] if result["label"] != "Non disponibile" else None,
        "reason": result["reason"] if result["label"] != "Non disponibile" else None,
        "observation_time": now.isoformat(),
    }
    document = {"schema_version": SCHEMA_VERSION, "compiled_at": now.isoformat(),
                "observations": sorted(observations, key=lambda x: x["series"]),
                "derived_regime": derived}
    document["integrity_sha256"] = _digest(document)
    return document


def merge_archive(previous, incoming, *, now=None):
    """Outages retain previous dated observations, never replace them with blanks."""
    now = _utc(now) if now is not None else datetime.now(timezone.utc)
    if now is None:
        raise ValueError("Timezone-aware now required")
    old = previous if _valid(previous, now=now) else {}
    new = incoming if _valid(incoming, now=now) else {}
    entries = {item["series"]: item for item in old.get("observations", [])}
    for item in new.get("observations", []):
        before = entries.get(item["series"])
        key = (item["observed_at"], _utc(item["retrieved_at"]))
        prior_key = (before["observed_at"], _utc(before["retrieved_at"])) if before else None
        richer = (before is not None and key == prior_key
                  and item["input_sha256"] == before["input_sha256"]
                  and "value" in item and "value" not in before)
        if before is None or key > prior_key or richer:
            entries[item["series"]] = item
    # A regime must describe the exact CPI/IP inputs selected in this merge.
    # Do not silently attach an old inference to a newer partial release.
    derived = {}
    for candidate in (new, old):
        proposed = candidate.get("derived_regime") or {}
        evidence = {item["series"]: item for item in candidate.get("observations", [])}
        if proposed.get("label") and all(
            code in entries and code in evidence
            and entries[code]["input_sha256"] == evidence[code]["input_sha256"]
            and entries[code]["observed_at"] == evidence[code]["observed_at"]
            for code in ("CPIAUCSL", "INDPRO")
        ):
            derived = proposed
            break
    document = {"schema_version": SCHEMA_VERSION, "compiled_at": now.isoformat(),
                "observations": [entries[k] for k in sorted(entries)],
                "derived_regime": derived or {"label": None, "reason": None,
                                             "observation_time": now.isoformat()}}
    document["integrity_sha256"] = _digest(document)
    return document


def bootstrap_public_macro(root, *, url=ARCHIVE_URL, now=None):
    """Read-only Cloud bootstrap. No FRED network requests and no raw data."""
    try:
        request = Request(url, headers={"User-Agent": "TradingDesk-ReadOnly/1.0"})
        with urlopen(request, timeout=7) as response:
            raw = response.read(120_001)
        if len(raw) > 120_000:
            return {"status": "UNAVAILABLE", "imported": 0}
        document = json.loads(raw.decode("utf-8"))
        if not _valid(document, now=now):
            return {"status": "UNAVAILABLE", "imported": 0}
        target = Path(root) / LOCAL_COPY
        if target.exists() and target.stat().st_size <= 120_000:
            try:
                previous = json.loads(target.read_text(encoding="utf-8"))
                document = merge_archive(previous, document, now=now)
            except (OSError, ValueError, TypeError):
                pass
        atomic_json(target, document)
        return {"status": "ARCHIVED", "imported": len(document["observations"])}
    except (OSError, ValueError, TypeError, KeyError):
        return {"status": "UNAVAILABLE", "imported": 0}


def archived_macro_context(root, *, as_of=None):
    """Derived evidence only; stale observations cannot carry forward a regime."""
    now = _utc(as_of) if as_of is not None else datetime.now(timezone.utc)
    if now is None:
        return None
    path = Path(root) / LOCAL_COPY
    try:
        if not path.exists() or path.stat().st_size > 120_000:
            return None
        document = json.loads(path.read_text(encoding="utf-8"))
        if not _valid(document, now=now):
            return None
    except (OSError, ValueError):
        return None
    observations = []
    saved = {item["series"]: item for item in document["observations"]}
    for code, (name, unit, max_age) in SERIES.items():
        item = saved.get(code)
        observed = item["observed_at"] if item else None
        stale = ((now.date() - datetime.fromisoformat(observed).date()).days > max_age
                 if observed else None)
        observations.append({
            "series": code, "name": name, "unit": unit,
            "value": item.get("value") if item else None,
            "observed_at": observed, "retrieved_at": item["retrieved_at"] if item else None,
            "available_at": item["retrieved_at"] if item else None,
            "source": item["acquisition_source"] if item else "FRED",
            "source_attribution": item.get("source_attribution") if item else None,
            "source_url": (item.get("acquisition_url")
                           if item and item.get("acquisition_url")
                           else f"https://fred.stlouisfed.org/series/{code}"),
            "status": ("DEGRADED" if item and "value" in item else
                       "ARCHIVED_METADATA" if item else "MISSING"),
            "stale": stale, "vintage": "Revised latest; original release vintage not verified",
            "reason": ("Latest attributable observation; history at source"
                       if item and "value" in item else
                       "Historical series withheld; see linked official source"
                       if item else "No verified published indicator"),
        })
    fresh_macro = all(code in saved and "value" in saved[code]
                      and (now.date() - datetime.fromisoformat(
        saved[code]["observed_at"]).date()).days <= SERIES[code][2]
                      for code in ("CPIAUCSL", "INDPRO"))
    derived = document["derived_regime"]
    label = derived.get("label") if fresh_macro and derived.get("label") else "Non disponibile"
    reason = (derived.get("reason") if label != "Non disponibile" else
              "Archived macro observations are incomplete/stale or regime derivation unavailable.")
    return {"label": label, "reason": reason, "status": "DEGRADED",
            "observations": pd.DataFrame(observations), "archived": True}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    now = datetime.now(timezone.utc)
    if args.candidate is None:
        result = build_archive(args.root, now=now)
    else:
        def read_optional(path):
            if not path or not path.exists() or not path.stat().st_size:
                return {}
            return json.loads(path.read_text(encoding="utf-8"))
        result = merge_archive(read_optional(args.previous),
                               read_optional(args.candidate), now=now)
    if result["observations"]:
        atomic_json(args.output, result)
    print(json.dumps({"published_indicators": len(result["observations"]),
                      "latest_values_published": sum("value" in item for item in result["observations"]),
                      "raw_histories_published": 0}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
