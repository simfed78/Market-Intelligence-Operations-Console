"""Session-scoped historical coverage and descriptive volatility research."""
from __future__ import annotations

import json
import sqlite3
import math
from datetime import datetime
import pandas as pd
import streamlit as st
from app.methodology import methodology_note
from app.intraday_archive import render_intraday_archive
from src.intelligence.historical_warehouse import store


def render_archive():
    st.subheader("Historical Data Warehouse")
    st.caption("Import market-only JSON snapshots from the private archive. This hosted view is session-only; do not upload private trades, account data or licensed data not permitted for this use.")
    uploads = st.file_uploader("Historical archive JSON",type=["json"],accept_multiple_files=True,key="js_archive")
    if not uploads:
        st.info("Carica un export di dati di mercato autorizzato per aprire candele, corpo e code, rapporti di volatilità e volume SPY.")
        return
    if sum(f.size for f in uploads)>20*1024*1024:
        st.error("Maximum combined upload 20 MB.")
        return
    try:
        with sqlite3.connect(":memory:") as db:
            for file in uploads:
                records=json.loads(file.getvalue().decode("utf-8-sig"))
                if not isinstance(records,list):
                    raise ValueError("Expected a JSON array of warehouse records")
                store(db,records)
            frame=pd.read_sql_query("""SELECT source,instrument,series,quality,
                 count(*) as versions,count(DISTINCT observed_at) as observations,
                 min(observed_at) as first_observation,max(observed_at) as latest_observation
                 FROM observations GROUP BY source,instrument,series,quality""",db)
            st.dataframe(frame,hide_index=True)
            st.caption("UNVERIFIED observations are not eligible for point-in-time validation.")
            maps=pd.read_sql_query("""SELECT observed_at,acquired_at,quality,payload FROM observations
                WHERE series='PREMARKET_MAP' ORDER BY observed_at DESC,acquired_at DESC LIMIT 20""",db)
            for i,row in maps.iterrows():
                payload=json.loads(row["payload"])
                with st.expander(f"SPX map · {payload.get('session_date',row['observed_at'])} · {row['quality']}"):
                    st.caption(f"Acquired: {row['acquired_at']}")
                    levels=payload.get("levels")
                    if isinstance(levels,list) and all(isinstance(x,dict) for x in levels):
                        st.dataframe(pd.DataFrame(levels),hide_index=True)
            bars=pd.read_sql_query("""SELECT instrument,source,observed_at,acquired_at,payload
                    FROM observations WHERE series='OHLC_1d' AND instrument IN ('^GSPC','^VIX')
                    ORDER BY acquired_at""",db)
            render_intraday_archive(db)
            _volatility(bars)
    except (ValueError,TypeError,KeyError,AttributeError,sqlite3.Error,OverflowError) as exc:
        st.error(f"Archive rejected: {exc}")


def _volatility(bars):
    st.subheader("Volatility Lab")
    methodology_note("Descriptive, backward-looking volatility; not a calibrated forecast or implied-versus-future-realized trading edge.")
    if bars.empty:
        st.info("Daily SPX and VIX observations required for volatility charts.")
        return
    bars=bars.copy()
    bars["close"]=bars["payload"].map(lambda p: float(json.loads(p)["close"]))
    bars=bars[bars.close.map(lambda x: math.isfinite(x) and x>0)]
    sources=sorted(bars.source.unique())
    if not sources:
        st.info("No usable daily closes.")
        return
    source=st.selectbox("Daily price source",sources,key="js_vol_source")
    data=bars[bars.source==source].sort_values("acquired_at").drop_duplicates(["instrument","observed_at"],keep="last")
    data["date"]=pd.to_datetime(data.observed_at,utc=True).dt.date
    if data.duplicated(["date","instrument"]).any():
        st.error("Multiple daily observations per instrument/date; reconcile timestamps.")
        return
    panel=data.pivot(index="date",columns="instrument",values="close").sort_index()
    if "^GSPC" not in panel:
        st.info("SPX closes unavailable.")
        return
    s=panel["^GSPC"].dropna()
    ret=s.map(math.log).diff()
    vol=pd.DataFrame({"Realized 21 observations (%)":ret.rolling(21).std()*math.sqrt(252)*100,
                      "Realized 63 observations (%)":ret.rolling(63).std()*math.sqrt(252)*100})
    if "^VIX" in panel:
        vol["VIX (30-day implied, %)"]=panel["^VIX"]
    st.line_chart(vol)
    methodology_note("Annualization assumes 252 trading sessions and consecutive observations; missing sessions must be audited before research use. VIX and trailing realized volatility have different time windows.")
