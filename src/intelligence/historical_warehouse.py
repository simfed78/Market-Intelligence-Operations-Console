"""Private incremental research warehouse. Never commit the SQLite file."""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
import math

SCHEMA = """
CREATE TABLE IF NOT EXISTS observations (
    source TEXT NOT NULL, instrument TEXT NOT NULL, series TEXT NOT NULL,
    observed_at TEXT NOT NULL, available_at TEXT, acquired_at TEXT NOT NULL,
    quality TEXT NOT NULL, payload TEXT NOT NULL, fingerprint TEXT NOT NULL,
    PRIMARY KEY (source,instrument,series,observed_at,fingerprint)
);
CREATE INDEX IF NOT EXISTS observations_asof ON observations
    (instrument,series,available_at,acquired_at);
"""


def utc(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.utcoffset() is None:
        raise ValueError("Timezone required")
    return dt.astimezone(timezone.utc).isoformat()


def store(db, records):
    db.executescript(SCHEMA)
    added = 0
    with db:
        for record in records:
            source, instrument, series = (record[k] for k in ("source","instrument","series"))
            if not all(isinstance(v,str) and v.strip() for v in (source,instrument,series)):
                raise ValueError("Missing identity")
            observed, acquired = utc(record["observed_at"]), utc(record["acquired_at"])
            available = utc(record["available_at"]) if record.get("available_at") else None
            quality = record["quality"]
            if quality not in ("VALID","UNVERIFIED","DEGRADED","MISSING"):
                raise ValueError("Invalid quality")
            if quality == "VALID" and (available is None or not observed <= available <= acquired):
                raise ValueError("VALID requires documented observation and availability chronology")
            if observed > acquired or (available and available > acquired):
                raise ValueError("Future observation or availability")
            payload = json.dumps(record["payload"],sort_keys=True,allow_nan=False)
            fingerprint = hashlib.sha256(json.dumps([available,quality,payload]).encode()).hexdigest()
            added += db.execute("""INSERT OR IGNORE INTO observations VALUES (?,?,?,?,?,?,?,?,?)""",
                                (source,instrument,series,observed,available,acquired,quality,payload,fingerprint)).rowcount
    return added


def collect_yahoo(db, symbols, period="5d", interval="5m"):
    """Personal research only, respect provider terms. Provisional snapshots:
    historical availability cannot be proven from retrieval alone.
    No continuous futures contract, proxy substitution or fabricated bars.
    """
    import yfinance as yf
    import pandas as pd
    results = {}
    if interval not in ("1m","5m","1d"):
        raise ValueError("Unsupported interval")
    for symbol in symbols:
        try:
            frame = yf.Ticker(symbol).history(period=period,interval=interval,auto_adjust=False,
                                               actions=False,prepost=False,raise_errors=True)
            acquired = datetime.now(timezone.utc)
            records = []
            if frame.empty or frame.index.tz is None:
                raise ValueError("Empty or timezone-naive provider response")
            for ts,row in frame.iterrows():
                start = ts.to_pydatetime().astimezone(timezone.utc)
                if interval == "1d":
                    # Daily session date only: don't claim actual close timestamp.
                    observed = start
                else:
                    from datetime import timedelta
                    observed = start + timedelta(minutes=int(interval[:-1]))
                if observed >= acquired:
                    continue
                o,h,l,c = (float(row[k]) for k in ("Open","High","Low","Close"))
                if not all(math.isfinite(x) and x>0 for x in (o,h,l,c)) or not l<=min(o,c)<=max(o,c)<=h:
                    continue
                vol = row.get("Volume")
                volume = float(vol) if pd.notna(vol) and math.isfinite(float(vol)) and float(vol)>=0 else None
                if symbol.startswith("^"):
                    volume = None
                records.append({"source":"Yahoo Finance via yfinance","instrument":symbol,
                                "series":"OHLC_"+interval,"observed_at":observed.isoformat(),
                                "available_at":None,"acquired_at":acquired.isoformat(),"quality":"UNVERIFIED",
                                "payload":{"bar_start":start.isoformat(),"open":o,"high":h,"low":l,"close":c,
                                           "volume":volume,"adjusted":False,"daily_timestamp_is_session_label":interval=="1d"}})
            results[symbol] = {"received":len(records),"added":store(db,records),
                               "status":"UNVERIFIED" if records else "MISSING"}
        except Exception as exc:
            results[symbol] = {"status":"MISSING","error":str(exc)}
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db",required=True,help="Private SQLite path outside public repository")
    parser.add_argument("--import-json",type=Path)
    parser.add_argument("--yahoo",action="store_true")
    parser.add_argument("--period",default="5d")
    parser.add_argument("--interval",default="5m",choices=["1m","5m","1d"])
    args=parser.parse_args()
    path=Path(args.db).expanduser()
    path.parent.mkdir(parents=True,exist_ok=True)
    with sqlite3.connect(path) as db:
        db.executescript(SCHEMA)
        if args.import_json:
            print(json.dumps({"imported":store(db,json.loads(args.import_json.read_text()))}))
        if args.yahoo:
            print(json.dumps(collect_yahoo(db,["^GSPC","SPY","^VIX","^VIX9D","^VIX3M","^VVIX"],args.period,args.interval)))
        print(json.dumps({"coverage":db.execute("SELECT instrument,series,quality,count(*) FROM observations GROUP BY 1,2,3").fetchall()}))


if __name__=="__main__":
    main()
