"""Synthetic test cases for the SPX bridge; no real source levels committed."""
from datetime import datetime, timezone
from io import BytesIO
import json

import pytest

from src.intelligence.spx_map_feed import (
    digest, load_automatic, public_document, report_map, validate_public, PUBLIC_URL,
)
from app.operational_workspace import map_levels

NOW = datetime(2026,12,13,20,tzinfo=timezone.utc)

def fixture_record():
    return {
        "source":"Synthetic fixture, not market data","instrument":"SPX",
        "series":"PREMARKET_MAP","observed_at":"2026-12-11T08:00:00Z",
        "available_at":"2026-12-11T08:01:00Z","acquired_at":"2026-12-11T08:02:00Z",
        "quality":"VALID","payload":{"session_date":"2026-12-11","levels":[
            {"label":"DEM HIGH","group":"Daily","value":6000,"enabled":True,
             "source":"Synthetic fixture","rights_basis":"independently_calculated",
             "rights_reference":"Test fixture only; not a publication claim"}
        ]}
    }


def fixture_report():
    return {"instrument":"SPX","series":"PREMARKET_MAP","session_date":"2026-12-11",
            "source":"Synthetic derived report","observed_at":None,"available_at":None,
            "acquired_at":"2026-12-11T22:16:00Z","quality":"UNVERIFIED",
            "expected_moves":[{"period":"DEM","low":5800,"high":6000,"anchor":5900},
                              {"period":"WEM","low":5700,"high":6100,"anchor":5900},
                              {"period":"YEM","low":5000,"high":7000,"provisional":True}],
            "full_chain":[{"source":"Fixture A","gamma_flip":5900,"call_wall":6000},
                          {"source":"Fixture B","gamma_flip":5920,"call_wall_oi":6050}],
            "zero_dte":{"gamma_flip":None,"call_wall":None,"max_pain":5900},
            "volatility":{"proprietary_trigger":None,"vix":20},
            "jpm_collar":{"source":"Fixture filing","long_put":5800}}


def test_public_envelope_round_trip_and_rights_gate():
    doc=public_document(fixture_record(),now=NOW)
    rows=validate_public(doc,now=NOW)
    assert map_levels(rows)["levels"]==[
        {"Livello":"DEM HIGH","SPX":6000,"Gruppo":"Daily","Fonte":"Synthetic fixture"}]
    doc["records"][0]["payload"]["levels"][0]["rights_reference"]=""
    doc["integrity_sha256"]=digest(doc)
    with pytest.raises(ValueError):
        validate_public(doc,now=NOW)


def test_tampering_private_fields_and_future_are_rejected():
    doc=public_document(fixture_record(),now=NOW)
    doc["records"][0]["payload"]["levels"][0]["value"]=9999
    with pytest.raises(ValueError):
        validate_public(doc,now=NOW)
    row=fixture_record()
    row["payload"]["account"]="private"
    with pytest.raises(ValueError):
        public_document(row,now=NOW)
    row=fixture_record()
    row["payload"]["session_date"]="2026-12-14"
    with pytest.raises(ValueError):
        public_document(row,now=NOW)


def test_original_report_keeps_anchors_and_source_disagreements():
    m=report_map(fixture_report(),now=NOW)
    levels={r["Livello"]:r["SPX"] for r in m["levels"]}
    assert m["quality"]=="UNVERIFIED" and m["available"] is None
    assert levels["DEM HIGH"]==6000 and levels["WEM ANCHOR"]==5900
    assert levels["YEM HIGH (prov.)"]==7000
    assert levels["Gamma Flip · Fixture A"]==5900
    assert levels["Gamma Flip · Fixture B"]==5920
    assert "0DTE Call Wall" not in levels
    assert "Volatility Trigger" not in levels
    assert "VIX" not in levels


def test_local_read_preserves_original_file(tmp_path):
    p=tmp_path/"spx_map_latest.json"
    raw=json.dumps(fixture_report())
    p.write_text(raw)
    result=load_automatic(local_path=p,now=NOW)
    assert result["origin"]=="LOCAL"
    assert result["map"]["quality"]=="UNVERIFIED"
    assert p.read_text()==raw


def test_public_fetch_is_bounded_and_fail_closed(monkeypatch):
    from src.intelligence import spx_map_feed
    monkeypatch.setattr(spx_map_feed,"local_map_path",lambda:None)
    def opener(req,timeout):
        assert req.full_url==PUBLIC_URL and timeout==5
        return BytesIO(json.dumps(public_document(fixture_record(),now=NOW)).encode())
    assert load_automatic(now=NOW,opener=opener)["origin"]=="PUBLIC"
    def unavailable(req,timeout):
        raise TimeoutError("fixture")
    assert load_automatic(now=NOW,opener=unavailable)["origin"]=="MISSING"
    assert load_automatic(now=NOW,opener=lambda req,timeout:BytesIO(b"x"*256001))["origin"]=="MISSING"


def test_public_mode_disables_private_path(monkeypatch):
    from src.intelligence import spx_map_feed
    monkeypatch.setenv("TRADING_DESK_PUBLIC","1")
    monkeypatch.setenv("TRADING_DESK_SPX_MAP_FILE","/private/warehouse.json")
    monkeypatch.setattr(spx_map_feed.platform,"system",lambda:"Darwin")
    assert spx_map_feed.local_map_path() is None
