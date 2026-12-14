"""Read-only SPX snapshot bridge. Never republishes the private warehouse.

Public input is a separately reviewed, minimal JSON export, not the original
producer report. The SHA-256 fingerprint detects accidental corruption only;
it does not authenticate a source or establish redistribution rights.
"""
from __future__ import annotations

from datetime import datetime, timezone, date
import hashlib
import json
import math
import os
import platform
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

PUBLIC_URL = ("https://raw.githubusercontent.com/simfed78/"
              "Market-Intelligence-Operations-Console/research-data/"
              "exports/research/spx_map_latest.json")
SCHEMA = "spx-public-map.v1"
MAX_BYTES = 256_000
RIGHTS = {"public_domain", "independently_calculated", "redistribution_authorized"}
GROUPS = {"Daily","Weekly","Monthly","Quarterly","Yearly","0DTE","Full chain",
          "Volatility","Reference","JPM collar","Other"}


def _utc(value):
    dt = datetime.fromisoformat(value.replace("Z","+00:00"))
    if dt.utcoffset() is None:
        raise ValueError("Timezone-aware timestamp required")
    return dt.astimezone(timezone.utc)


def _number(value):
    return (not isinstance(value,bool) and isinstance(value,(int,float))
            and math.isfinite(value) and 0 < value < 1_000_000)


def _text(value, limit=240):
    return isinstance(value,str) and bool(value.strip()) and len(value)<=limit


def _session(value):
    if not isinstance(value,str) or len(value)!=10:
        raise ValueError("Invalid session date")
    return date.fromisoformat(value)


def digest(document):
    clean = {k:v for k,v in document.items() if k!="integrity_sha256"}
    return hashlib.sha256(json.dumps(clean,sort_keys=True,separators=(",",":"),
                                     ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def validate_public(document, *, now=None):
    """Return sanitized records only after explicit per-level rights attestation.

    Producer must independently establish permissions; this is a schema gate,
    not a substitute for provider licensing review.
    """
    now = now or datetime.now(timezone.utc)
    if not isinstance(document,dict) or set(document)!={"schema_version","published_at","records","integrity_sha256"}:
        raise ValueError("Unexpected public export fields")
    if document["schema_version"]!=SCHEMA or document["integrity_sha256"]!=digest(document):
        raise ValueError("Public export schema or hash mismatch")
    published=_utc(document["published_at"])
    if published>now:
        raise ValueError("Future publication")
    records=document["records"]
    if not isinstance(records,list) or len(records)!=1:
        raise ValueError("Exactly one public map required")
    row=records[0]
    if not isinstance(row,dict) or set(row)!={"source","instrument","series","observed_at","available_at","acquired_at","quality","payload"}:
        raise ValueError("Unexpected map fields")
    if row["instrument"]!="SPX" or row["series"]!="PREMARKET_MAP" or not _text(row["source"]):
        raise ValueError("Unexpected map identity")
    observed,acquired=_utc(row["observed_at"]),_utc(row["acquired_at"])
    available=_utc(row["available_at"]) if row["available_at"] else None
    if not observed<=acquired<=published or (available and not observed<=available<=acquired):
        raise ValueError("Invalid map chronology")
    if row["quality"] not in {"VALID","DEGRADED","UNVERIFIED"} or (row["quality"]=="VALID" and available is None):
        raise ValueError("Invalid map quality")
    payload=row["payload"]
    if not isinstance(payload,dict) or set(payload)!={"session_date","levels"}:
        raise ValueError("Only session and approved levels may be published")
    if _session(payload["session_date"])>now.astimezone(ZoneInfo("America/New_York")).date():
        raise ValueError("Future trading session")
    levels=payload["levels"]
    if not isinstance(levels,list) or not 1<=len(levels)<=100:
        raise ValueError("No approved levels or too many levels")
    seen=set()
    for level in levels:
        if not isinstance(level,dict) or set(level)!={"label","group","value","enabled","source","rights_basis","rights_reference"}:
            raise ValueError("Unexpected public level fields")
        if (not _text(level["label"],100) or level["group"] not in GROUPS
                or not _number(level["value"]) or level["enabled"] is not True
                or not _text(level["source"]) or level["rights_basis"] not in RIGHTS
                or not _text(level["rights_reference"],500)):
            raise ValueError("Invalid level or missing publication attestation")
        key=(level["group"],level["label"])
        if key in seen:
            raise ValueError("Duplicate public level")
        seen.add(key)
    return records


def public_document(record, *, now=None):
    """Package one already rights-reviewed record; does not write or publish."""
    now=now or datetime.now(timezone.utc)
    doc={"schema_version":SCHEMA,"published_at":now.isoformat(),"records":[record]}
    doc["integrity_sha256"]=digest(doc)
    validate_public(doc,now=now)
    return doc


def _read_json(raw):
    if len(raw)>MAX_BYTES:
        raise ValueError("SPX map exceeds size limit")
    return json.loads(raw.decode("utf-8-sig"),parse_constant=lambda x: (_ for _ in ()).throw(ValueError("Nonfinite JSON")))


def report_map(report, *, now=None):
    """Adapt actual report format without inventing timestamps or missing values.

    A derived report is always UNVERIFIED here; not a warehouse record and
    never eligible for point-in-time tests. Preserve separate source labels.
    """
    now=now or datetime.now(timezone.utc)
    if not isinstance(report,dict) or report.get("instrument")!="SPX" or report.get("series")!="PREMARKET_MAP":
        raise ValueError("Not an SPX report")
    session=_session(report["session_date"])
    acquired=_utc(report["acquired_at"])
    if session>now.astimezone(ZoneInfo("America/New_York")).date() or acquired>now:
        raise ValueError("Future report")
    source=report.get("source")
    if not _text(source,500):
        raise ValueError("Missing report source")
    levels=[]
    context=[]
    def add(label,value,group,origin,observed=None):
        if _number(value):
            levels.append({"Livello":label,"SPX":value,"Gruppo":group,
                           "Fonte":str(origin or source)[:240],
                           "Data fonte":observed})
    def evidence(label,value,unit,origin,observed):
        if isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value):
            context.append({"Indicatore":label,"Valore":value,"Unità":unit,
                            "Fonte":str(origin or source)[:240],"Data fonte":observed})
    periods={"DEM":"Daily","WEM":"Weekly","MEM":"Monthly","QEM":"Quarterly","YEM":"Yearly"}
    for move in report.get("expected_moves",[]):
        period=move.get("period")
        if period not in periods:
            continue
        low,high=move.get("low"),move.get("high")
        if not (_number(low) and _number(high) and low<high):
            continue
        # Keep published bounds and anchors unchanged, including provisional years.
        suffix=" (prov.)" if move.get("provisional") is True else ""
        for side,value in (("LOW",low),("HIGH",high),("ANCHOR",move.get("anchor"))):
            add(f"{period} {side}{suffix}",value,periods[period],move.get("source"),move.get("period_start"))
    for entry in report.get("full_chain",[]):
        origin=entry.get("source")
        if not _text(origin):
            continue
        for key,label in (("gamma_flip","Gamma Flip"),("call_wall","Call Wall"),
                          ("call_wall_oi","Call Wall OI"),("put_wall","Put Support"),
                          ("max_gex","Highest GEX")):
            add(f"{label} · {origin}",entry.get(key),"Full chain",origin,entry.get("observed_at"))
        evidence("Net GEX full chain",entry.get("net_gex_usd_billions"),"USD mld",
                 origin,entry.get("observed_at"))
    zero=report.get("zero_dte") or {}
    for key,label in (("gamma_flip","0DTE Gamma Flip"),("call_wall","0DTE Call Wall"),
                      ("put_wall","0DTE Put Support"),("max_gex","0DTE Highest GEX"),
                      ("gamma_magnet","0DTE Gamma Magnet"),("max_pain","0DTE Max Pain (report)")):
        add(label,zero.get(key),"0DTE",zero.get("source"),
            zero.get("max_pain_observation_date") if key=="max_pain" else zero.get("observed_at"))
    evidence("Net GEX 0DTE (storico)",zero.get("stale_net_gex_usd_billions"),
             "USD mld",zero.get("stale_source"),zero.get("stale_observation_date"))
    collar=report.get("jpm_collar") or {}
    for key,label in (("short_call","JPM Short Call"),("long_put","JPM Long Put"),("short_put","JPM Short Put")):
        add(label,collar.get(key),"JPM collar",collar.get("source"),collar.get("holdings_date"))
    vol=report.get("volatility") or {}
    add("Volatility Trigger",vol.get("proprietary_trigger"),"Volatility",vol.get("source"),vol.get("observation_date"))
    for key in ("vix","vix3m","vix9d","vvix"):
        evidence(key.upper(),vol.get(key),"indice",vol.get("source"),vol.get("observation_date"))
    # Volatility indices are not SPX price levels; don't mix their units.
    reference=report.get("reference") or {}
    add("SPX Reference",reference.get("value"),"Reference",source,reference.get("observation_date"))
    if not levels or len(levels)>100:
        raise ValueError("No usable SPX report levels")
    return {"session":session.isoformat(),"source":source,"available":None,
            "acquired":acquired.isoformat(),"quality":"UNVERIFIED","levels":levels,"context":context}


def local_map_path():
    # Cloud must not read a private file even if a path is accidentally configured.
    private = os.getenv("TRADING_DESK_PUBLIC")!="1" and platform.system()=="Darwin"
    if not private:
        return None
    configured=os.getenv("TRADING_DESK_SPX_MAP_FILE")
    return Path(configured).expanduser() if configured else (
        Path.home()/"Documents"/"TRADING DESK"/"data"/"cache"/"spx_map_latest.json")


def load_automatic(*, now=None, opener=None, local_path=None):
    """Read local original (Mac only) or reviewed public export. No writes."""
    now=now or datetime.now(timezone.utc)
    path=local_map_path() if local_path is None else Path(local_path)
    if path is not None:
        try:
            with path.open("rb") as handle:
                raw=handle.read(MAX_BYTES+1)
            doc=_read_json(raw)
            if isinstance(doc,list):
                return {"origin":"LOCAL","records":doc}
            return {"origin":"LOCAL","map":report_map(doc,now=now)}
        except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
            return {"origin":"MISSING","reason":"Local SPX export missing or invalid"}
    try:
        request=Request(PUBLIC_URL,headers={"User-Agent":"TradingDesk-ReadOnly/1.0","Accept":"application/json"})
        with (opener or urlopen)(request,timeout=5) as response:
            document=_read_json(response.read(MAX_BYTES+1))
        return {"origin":"PUBLIC","records":validate_public(document,now=now)}
    except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
        return {"origin":"MISSING","reason":"Approved public SPX export not available"}
