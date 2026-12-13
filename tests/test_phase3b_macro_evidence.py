"""Deterministic fixtures; no real data, account information or network calls."""
from datetime import datetime, timezone
import hashlib

import pandas as pd

from src.intelligence import macro_archive
from src.intelligence.macro import SERIES
from src.intelligence.macro_drivers import macro_drivers
from src.intelligence.phase3_committee import macro_engine
from src.intelligence.store import Store

NOW = datetime(2026, 12, 13, 12, tzinfo=timezone.utc)
ACQUIRED = "2026-12-11T12:00:00+00:00"


def snapshot(code, dates, values, acquired=ACQUIRED):
    payload = "observation_date," + code + "\n" + "".join(
        f"{date},{value}\n" for date, value in zip(dates, values)
    )
    return dict(symbol="FRED:"+code, source="FRED", kind="macro",
                retrieved_at=acquired,
                source_url=f"https://fred.stlouisfed.org/series/{code}",
                payload=payload, sha256=hashlib.sha256(payload.encode()).hexdigest())


def make_archive(root, include_monthly=True):
    store = Store(root)
    if include_monthly:
        dates = pd.date_range("2025-01-01", "2026-11-01", freq="MS").date
        store.put_snapshot(**snapshot("CPIAUCSL", dates, range(300,323)))
        store.put_snapshot(**snapshot("INDPRO", dates, range(100,123)))
    for code, value in (("DGS10", 4.1), ("DFII10", 1.8), ("T10YIE", 2.3),
                        ("NFCI", -.25), ("BAMLC0A0CM", 1.2), ("BAMLH0A0HYM2", 3.2)):
        store.put_snapshot(**snapshot(code, ["2026-12-10"], [value]))
    return macro_archive.build_archive(root, now=NOW)


def test_archive_has_six_attributed_values_and_two_credit_references(tmp_path):
    doc = make_archive(tmp_path)
    assert macro_archive._valid(doc, now=NOW)
    assert len(doc["observations"]) == 8
    values = {row["series"]: row["value"] for row in doc["observations"] if "value" in row}
    assert set(values) == set(macro_archive.PUBLIC_LEVELS)
    assert values["NFCI"] == -.25
    assert all(row.get("source_attribution") for row in doc["observations"] if "value" in row)
    assert all("payload" not in row for row in doc["observations"])
    macro_archive.atomic_json(tmp_path / macro_archive.LOCAL_COPY, doc)
    ctx = macro_archive.archived_macro_context(tmp_path, as_of=NOW)
    evidence = macro_drivers(ctx, as_of=NOW)
    assert evidence["numeric"] == 6 and evidence["metadata_only"] == 2
    assert evidence["stale"] == 0 and evidence["missing"] == 0
    assert evidence["entry_permission"] is False
    vote = macro_engine(ctx, now=NOW)
    assert vote["state"] == "ABSTAIN"
    assert vote["confidence"] == "CONTEXT_ONLY"


def test_drivers_reject_stale_future_and_protected_values():
    common = dict(status="DEGRADED", value=2.0, retrieved_at=ACQUIRED,
                  observed_at="2026-12-10", source="FRED")
    rows = [
        dict(common, series="DGS10", observed_at="2026-11-30"),
        dict(common, series="DFII10", retrieved_at="2026-12-14T12:00:00+00:00"),
        dict(common, series="BAMLC0A0CM"),
        dict(common, series="NFCI", status="ARCHIVED_METADATA"),
        dict(common, series="T10YIE"),
    ]
    report = macro_drivers(dict(observations=rows), as_of=NOW)
    drivers = {row["series"]: row for row in report["drivers"]}
    assert drivers["DGS10"]["state"] == "STALE"
    assert drivers["DFII10"]["state"] == "STALE"
    assert drivers["BAMLC0A0CM"]["state"] == "METADATA_ONLY"
    assert drivers["BAMLC0A0CM"]["value"] is None
    assert drivers["NFCI"]["value"] is None
    assert report["numeric"] == 1
    assert report["missing"] == 3


def test_partial_new_release_invalidates_old_regime(tmp_path):
    old = make_archive(tmp_path / "old")
    assert old["derived_regime"]["label"]
    partial = Store(tmp_path / "partial")
    dates = pd.date_range("2025-01-01", "2026-11-01", freq="MS").date
    partial.put_snapshot(**snapshot("CPIAUCSL", dates, range(301,324),
                                    acquired="2026-12-12T12:00:00+00:00"))
    new = macro_archive.build_archive(tmp_path / "partial", now=NOW)
    result = macro_archive.merge_archive(old, new, now=NOW)
    assert len(result["observations"]) == 8
    assert result["derived_regime"]["label"] is None
    assert macro_archive._valid(result, now=NOW)


def test_backward_compatible_metadata_and_same_snapshot_upgrade(tmp_path):
    new = make_archive(tmp_path)
    old = {**new, "observations": [dict(row) for row in new["observations"]]}
    for row in old["observations"]:
        if row["series"] not in ("CPIAUCSL","INDPRO"):
            row.pop("value", None)
            row.pop("source_attribution", None)
    old["integrity_sha256"] = macro_archive._digest(old)
    assert macro_archive._valid(old, now=NOW)
    merged = macro_archive.merge_archive(old, new, now=NOW)
    assert sum("value" in row for row in merged["observations"]) == 6


def test_attribution_and_acquisition_chronology_are_required(tmp_path):
    doc = make_archive(tmp_path)
    row = next(item for item in doc["observations"] if item["series"] == "NFCI")
    row.pop("source_attribution")
    doc["integrity_sha256"] = macro_archive._digest(doc)
    assert not macro_archive._valid(doc, now=NOW)
    row["source_attribution"] = macro_archive.PUBLIC_LEVELS["NFCI"]
    row["retrieved_at"] = "2026-12-13T13:00:00+00:00"
    doc["integrity_sha256"] = macro_archive._digest(doc)
    assert not macro_archive._valid(doc, now=NOW)
