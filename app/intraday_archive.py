"""Descriptive views of an explicitly supplied intraday research archive."""
import json
import math

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

INSTRUMENTS = ("^GSPC", "SPY", "DXY", "^VIX", "^VIX9D", "^VIX3M", "^VVIX")


def prepare_bars(rows, frequency):
    """Use one source and one revision per timestamp, with no forward fill."""
    bars = []
    for instrument, stamp, acquired, quality, raw in rows:
        payload = json.loads(raw)
        values = [payload.get(k) for k in ("open", "high", "low", "close")]
        if any(isinstance(v, bool) or not isinstance(v, (float, int)) or not math.isfinite(v) or v <= 0 for v in values):
            continue
        o, h, l, c = values
        if not l <= min(o, c) <= max(o, c) <= h:
            continue
        end = pd.Timestamp(stamp).tz_convert("America/New_York")
        if end > pd.Timestamp.now(tz="America/New_York") or pd.Timestamp(acquired) < end:
            continue
        volume = payload.get("volume")
        if instrument != "SPY" or isinstance(volume, bool) or not isinstance(volume, (int, float)) or not math.isfinite(volume) or volume < 0:
            volume = None
        start = pd.Timestamp(payload["bar_start"]).tz_convert("America/New_York")
        if end - start != pd.Timedelta(minutes=frequency):
            continue
        bars.append(dict(instrument=instrument, end=end, acquired=pd.Timestamp(acquired),
                         date=end.date(), open=o, high=h, low=l, close=c, volume=volume,
                         quality=quality))
    frame = pd.DataFrame(bars)
    if frame.empty:
        return frame
    # Discard conflicting versions with the same acquisition timestamp.
    frame = frame.drop_duplicates()
    return frame[~frame.duplicated(["instrument", "end", "acquired"], keep=False)].sort_values(
        "acquired").drop_duplicates(["instrument", "end"], keep="last")


def render_intraday_archive(db):
    st.markdown("#### Archivio intraday · SPX e altre serie")
    st.caption("Candela SPX, corpo e code, volatilità e volumi SPY. Dati storici per ricerca descrittiva.")
    options = db.execute(
        """SELECT DISTINCT source,series FROM observations WHERE instrument='^GSPC'
           AND series IN ('OHLC_1m','OHLC_5m','OHLC_15m') AND quality IN ('VALID','UNVERIFIED','DEGRADED')
           ORDER BY source, series"""
    ).fetchall()
    if not options:
        st.info("Per visualizzare le sedute carica un export autorizzato con barre dell’indice cash SPX.")
        return
    source, series = st.selectbox("Fonte e frequenza", options, format_func=lambda x: f"{x[0]} · {x[1][5:]}")
    rows = db.execute(
        """SELECT instrument,observed_at,acquired_at,quality,payload FROM observations
           WHERE source=? AND series=? AND instrument IN (?,?,?,?,?,?,?)
           AND quality IN ('VALID','UNVERIFIED','DEGRADED') LIMIT 150001""",
        (source, series, *INSTRUMENTS),
    ).fetchall()
    if len(rows) > 150000:
        st.info("Carica un intervallo più breve per esplorare questo archivio.")
        return
    frame = prepare_bars(rows, int(series[5:-1]))
    if frame.empty or not frame.instrument.eq("^GSPC").any():
        st.info("Nessuna barra SPX interpretabile in questa selezione.")
        return
    spx = frame[frame.instrument.eq("^GSPC")]
    sessions = sorted(spx.date.unique(), reverse=True)
    day = st.selectbox("Seduta di New York", sessions)
    selected = frame[frame.date.eq(day)].sort_values("end")
    summary = selected.groupby("instrument", sort=False).agg(
        Barre=("end", "size"), Qualità=("quality", lambda x: ", ".join(sorted(set(x)))))
    st.dataframe(summary, width="stretch")
    cash = selected[selected.instrument.eq("^GSPC")].copy()
    st.plotly_chart(go.Figure(go.Candlestick(
        x=cash.end, open=cash.open, high=cash.high, low=cash.low, close=cash.close,
        name="SPX")).update_layout(template="plotly_dark", xaxis_rangeslider_visible=False),
        width="stretch")
    cash["Corpo"] = (cash.close - cash.open).abs()
    cash["Coda superiore"] = cash.high - cash[["open", "close"]].max(axis=1)
    cash["Coda inferiore"] = cash[["open", "close"]].min(axis=1) - cash.low
    close_panel = selected.pivot(index="end", columns="instrument", values="close")
    available = [instrument for instrument in INSTRUMENTS if instrument in close_panel]
    st.caption(f"{len(close_panel[available].dropna())} intervalli coincidenti su {len(available)} serie presenti nella seduta.")
    if "^VIX9D" in close_panel and "^VIX" in close_panel:
        st.line_chart((close_panel["^VIX9D"] / close_panel["^VIX"]).rename("VIX9D / VIX").dropna())
    if "^VIX" in close_panel and "^VIX3M" in close_panel:
        st.line_chart((close_panel["^VIX"] / close_panel["^VIX3M"]).rename("VIX / VIX3M").dropna())
    spy = selected[selected.instrument.eq("SPY")].dropna(subset=["volume"])
    if not spy.empty:
        st.bar_chart(spy.set_index("end").volume.rename("Volume SPY"))
    with st.expander("OHLC, corpo e code SPX"):
        st.dataframe(cash[["end", "open", "high", "low", "close", "Corpo",
                          "Coda superiore", "Coda inferiore", "quality"]], hide_index=True)
