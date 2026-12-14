"""Private, research-only multi-asset console; no broker or legacy workflow imports."""

from __future__ import annotations

from pathlib import Path
import sys
import sqlite3

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.intelligence.service import load_dashboard
from src.intelligence.store import Store
from src.intelligence.hosted import start_public_refresh, public_status
from src.intelligence.macro_drivers import macro_drivers
from src.intelligence.opportunities import rank_opportunities, top10, MODEL_VERSION, WEIGHTS
from src.intelligence.decision_cards import decision_summary
from app.fineco_workspace import fineco_workspace
from app.etoro_workspace import etoro_workspace
from app.phase3_cockpit import render_cockpit, render_engine_view
from src.intelligence.phase3_committee import ranked_decisions
from app.operational_workspace import SECTIONS, route_workspace, compact_market, compact_spx, compact_portfolios
from app.methodology import methodology_note, methodology_footer

GREEN = "#35d8c3"
AMBER = "#f5b963"
RED = "#fb7185"
COLORS = ["#b197ff", "#42dfba", "#62b5f5", "#f5c46b", "#d782e7", RED, "#b3c2d8"]
APP_RELEASE = "4C-STUDIO-COMPOSITION-2026-12-13"
VIEWS = ["Overview", "Investment Committee", "Druckenmiller · Macro", "Livermore · Execution", "Burry · Mispricing", "Buffett · Quality", "Jane Street · Expected Value", "Fineco · Piano operativo", "eToro · Piano operativo", "Asset explorer", "Capital flows", "Macro & relative value", "Trading Desk monitor", "Data quality"]
HORIZONS = {"1 mese": ("momentum_1m", "ret_21"), "3 mesi": ("momentum_3m", "ret_63"), "6 mesi": ("momentum_6m", "ret_126"), "12 mesi": ("momentum_12m", "ret_252")}
READINESS_ORDER = {"research candidate": 2, "watch": 1, "blocked": 0}


@st.cache_data(ttl=30, show_spinner=False)
def _load(root: str) -> dict:
    return load_dashboard(Path(root))


def _frame(value) -> pd.DataFrame:
    if isinstance(value, pd.DataFrame):
        return value.copy()
    if isinstance(value, list):
        return pd.DataFrame(value)
    return pd.DataFrame()


def _number(value, pct: bool = False) -> str:
    try:
        value = float(value)
        if not np.isfinite(value):
            return "—"
        return f"{value * 100:+.2f}%" if pct else f"{value:,.2f}"
    except (TypeError, ValueError):
        return "—"


def _styles() -> None:
    st.markdown("""<style>
    :root {
      --td-ink:#f2f1f8;--td-muted:#aaaab9;--td-teal:#42dfba;
      --td-violet:#b197ff;--td-line:#32323e;--td-panel:#1a1a23;
    }
    .stApp [data-testid="stAppViewContainer"] {
      background:radial-gradient(ellipse at 82% 0%,#20172d 0%,#0b0b10 42%);
      color:var(--td-ink);font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;
    }
    .stApp .block-container {padding-top:2rem;padding-bottom:3rem;max-width:1480px;}
    .stApp h1,.stApp h2,.stApp h3,.stApp h4 {letter-spacing:-.025em;color:var(--td-ink);font-weight:640;}
    .stApp h1 {font-size:calc(2rem + 1pt);margin-bottom:.05rem;}
    .stApp h2 {font-size:calc(1.55rem + 1pt);}
    .stApp h3 {font-size:calc(1.2rem + 1pt);}
    .stApp [data-testid="stSidebar"] {background:#13131a;border-right:1px solid var(--td-line);}
    .stApp [data-testid="stSidebar"] [role="radiogroup"] label {padding:.2rem .45rem;border-radius:12px;}
    .stApp [data-testid="stSidebar"] [role="radiogroup"] label:hover {background:#233049;}
    .stApp .st-key-ops_section [role="radiogroup"] {
      background:#1a1a23;border:1px solid var(--td-line);padding:.35rem .5rem;
      border-radius:999px;gap:.45rem;flex-wrap:wrap;
    }
    .stApp .st-key-ops_section [role="radiogroup"] label {
      padding:.5rem .85rem;margin:0;border-radius:999px;min-height:44px;
    }
    .stApp .st-key-ops_section [role="radiogroup"] label:has(input:checked) {
      background:#6e46c9;box-shadow:0 3px 14px #7f50e42e;
    }
    .stApp [data-testid="stMetric"] {
      border:1px solid var(--td-line);border-radius:18px;padding:.85rem 1rem;
      background:linear-gradient(145deg,#22222e,var(--td-panel));min-height:100px;box-shadow:0 6px 22px #00000030;
    }
    .stApp [data-testid="stMetricLabel"] {color:var(--td-muted);font-size:calc(.82rem + 1pt);font-weight:650;}
    .stApp [data-testid="stMetricValue"] {color:var(--td-ink);font-weight:680;letter-spacing:-.035em;}
    .stApp [data-testid="stExpander"] {border-radius:18px!important;border-color:var(--td-line)!important;background:var(--td-panel);}
    .stApp [data-testid="stDataFrame"] {border-radius:10px;overflow:hidden;border:1px solid var(--td-line);}
    .stApp button {border-radius:12px;min-height:40px;}
    .stApp div[data-testid="stButton"] button[kind="primary"] {
      border:1px solid #42dfba;background:#167a74;color:white;font-weight:700;
    }
    .stApp [data-testid="stCaptionContainer"] {color:var(--td-muted);font-size:calc(.875rem + 1pt);}
    .stApp [data-testid="stCaptionContainer"] p {font-size:inherit;}
    .stApp [data-testid="stMarkdownContainer"] p,
    .stApp [data-testid="stMarkdownContainer"] li,
    .stApp [data-testid="stWidgetLabel"] p,
    .stApp [role="radiogroup"] label p,
    .stApp button p {font-size:calc(1rem + 1pt);}
    .stApp [data-testid="stExpander"] summary p {font-size:calc(1rem + 1pt);}
    .td-hero {background:linear-gradient(110deg,#19253b,#20324b);border:1px solid var(--td-line);border-radius:18px;padding:1rem 1.3rem;margin:.5rem 0;}
    .td-hero .kicker,.td-section-kicker {font-size:calc(.72rem + 1pt);letter-spacing:.1em;font-weight:680;color:var(--td-teal);}
    .td-hero .headline {font-size:calc(1.25rem + 1pt);font-weight:680;margin:.2rem 0;}
    .td-hero .sub,.td-release {font-size:calc(.82rem + 1pt);color:var(--td-muted);}
    .td-risk-banner {border-left:3px solid #fb7185;border-radius:12px;padding:.8rem 1rem;background:#352131;color:#ffd9df;}
    .td-action-label {font-size:calc(.75rem + 1pt);font-weight:680;letter-spacing:.06em;margin-bottom:.3rem;}
    .td-signal-band {border:1px solid #34465c;background:#18263c;border-radius:10px;padding:.8rem 1rem;margin:.5rem 0;color:var(--td-ink);}
    .td-kpi-grid {display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:.45rem 0 .85rem;}
    .td-kpi {background:linear-gradient(155deg,#252032,var(--td-panel) 75%);border:1px solid var(--td-line);border-radius:18px;padding:.85rem 1rem;border-top:2px solid #9673ea;min-width:0;box-shadow:0 6px 22px #00000030;}
    .td-kpi.good {border-top-color:#42dfba;background:linear-gradient(150deg,#18352f,var(--td-panel) 75%);} .td-kpi.warn {border-top-color:#f5c46b;background:linear-gradient(150deg,#352a20,var(--td-panel) 75%);} .td-kpi.info {border-top-color:#b197ff;}
    .td-kpi-label {font-size:calc(.72rem + 1pt);font-weight:650;color:var(--td-muted);letter-spacing:.045em;}
    .td-kpi-value {font-size:calc(1.5rem + 1pt);font-weight:690;line-height:1.3;color:var(--td-ink);overflow-wrap:anywhere;font-variant-numeric:tabular-nums;}
    .td-kpi-note {font-size:calc(.74rem + 1pt);color:var(--td-muted);line-height:1.3;}
    .td-priority {background:linear-gradient(145deg,#222033,#1a1a23 72%);border:1px solid var(--td-line);border-left:3px solid #b197ff;border-radius:18px;padding:1rem 1.1rem;min-height:126px;box-shadow:0 6px 20px #00000030;}
    .td-priority .ticker {font-size:calc(1.18rem + 1pt);font-weight:690;line-height:1.3;}
    .td-priority .status {font-size:calc(.74rem + 1pt);font-weight:700;color:#f5c46b;letter-spacing:.025em;overflow-wrap:anywhere;}
    .td-priority .status.blocked {color:#fb91a2;}
    .td-priority .status.clear {color:#42dfba;}
    .td-priority .levels {font-size:calc(.8rem + 1pt);color:var(--td-muted);line-height:1.65;margin-top:.4rem;font-variant-numeric:tabular-nums;}
    .stApp .st-key-td_methodology {margin-top:1.75rem;border-top:1px solid #32323e;padding-top:.7rem;}
    .stApp .st-key-td_methodology [data-testid="stExpander"] {background:transparent;border-color:#32323e!important;box-shadow:none;}
    .stApp .st-key-td_methodology [data-testid="stExpander"] summary p,
    .stApp .st-key-td_methodology [data-testid="stCaptionContainer"],
    .stApp .st-key-td_methodology [data-testid="stCaptionContainer"] p {
      font-size:.78rem;line-height:1.45;color:#aaaab9;
    }
    .stApp [data-testid="stPlotlyChart"] {background:#1a1a23;border:1px solid #32323e;border-radius:18px;padding:.3rem .5rem;box-shadow:0 6px 22px #00000025;}
    @media(max-width:760px) {
      .stApp .block-container {padding:2.6rem .7rem 2rem;}
      .stApp h1 {font-size:calc(1.7rem + 1pt);}
      .stApp h2 {font-size:calc(1.35rem + 1pt);}
      .stApp h3 {font-size:calc(1.12rem + 1pt);}
      .stApp .st-key-ops_section [role="radiogroup"] {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4px;}
      .stApp .st-key-ops_section [role="radiogroup"] label {padding:.45rem .35rem;min-width:0;}
      .td-kpi-grid {grid-template-columns:repeat(2,minmax(0,1fr));gap:7px;}
      .td-kpi {padding:.65rem .7rem;}
      .td-kpi-value {font-size:calc(1.25rem + 1pt);}
      .td-priority {min-height:0;}
      .stApp [data-testid="stMetric"] {min-height:84px;padding:.7rem;}
      .stApp [data-testid="stMetricValue"] {font-size:calc(1.3rem + 1pt);}
    }
    /* Studio composition: surface hierarchy rather than outlined widgets. */
    .stApp [data-testid="stAppViewContainer"] {background:#0b0b10;}
    .stApp .block-container {max-width:1320px;padding-top:4.15rem;}
    .stApp [data-testid="stVerticalBlock"] {gap:.8rem;}
    .stApp .st-key-td_header [data-testid="stHorizontalBlock"] {align-items:center;}
    .stApp .st-key-td_header h1 {font-size:calc(1.45rem + 1pt);letter-spacing:-.045em;font-weight:650;}
    .stApp .st-key-ops_section [role="radiogroup"] {
      background:transparent;border:0;padding:0;gap:6px;justify-content:flex-end;
    }
    .stApp .st-key-ops_section [role="radiogroup"] label {
      background:#1b1b24;min-height:40px;padding:.45rem .9rem;position:relative;
    }
    .stApp .st-key-ops_section [role="radiogroup"] label:has(input:checked) {
      background:#eeeaf9;color:#181322;box-shadow:none;
    }
    .stApp .st-key-ops_section [role="radiogroup"] label:has(input:checked) p {color:#181322;}
    .stApp .st-key-ops_section [role="radiogroup"] label p {font-size:calc(.83rem + 1pt);font-weight:550;}
    .stApp .st-key-ops_section [role="radiogroup"] label:focus-within {outline:2px solid #b197ff;outline-offset:3px;}
    .td-market-surface {display:grid;grid-template-columns:minmax(0, .9fr) minmax(0, 1.4fr);gap:22px;padding:24px;
      background:linear-gradient(125deg,#15131c,#111117 70%);border-radius:24px;
      box-shadow:0 16px 42px #00000036;align-items:stretch;}
    .td-market-lead {min-width:0;display:flex;flex-direction:column;justify-content:center;padding:5px 12px 5px 2px;}
    .td-eyebrow {color:#9e9baa;font-size:calc(.67rem + 1pt);letter-spacing:.105em;font-weight:550;}
    .td-lead-number {font-size:clamp(2.6rem,4vw,4rem);font-weight:570;letter-spacing:-.075em;line-height:1.12;margin-top:8px;font-variant-numeric:tabular-nums;}
    .td-lead-number span {font-size:.52em;color:#888596;font-weight:450;letter-spacing:-.045em;}
    .td-lead-label {color:#c6c3d0;font-size:calc(.85rem + 1pt);}
    .td-coverage-track {height:7px;background:#282431;border-radius:20px;overflow:hidden;margin:16px 0 24px;max-width:340px;}
    .td-coverage-track>div {height:100%;border-radius:20px;background:linear-gradient(90deg,#845cf2,#c4aaff);}
    .td-regime {border-top:1px solid #282531;padding-top:14px;}
    .td-regime-name {font-size:calc(1.05rem + 1pt);line-height:1.45;font-weight:540;margin:6px 0;}
    .td-context-status {display:inline-block;border-radius:20px;background:#24222c;color:#c5b7df;padding:4px 10px;font-size:.73rem;}
    .td-market-chart {min-width:0;border-left:1px solid #282531;padding-left:22px;}
    .td-chart-heading {display:flex;justify-content:space-between;align-items:flex-end;margin-bottom:16px;gap:10px;}
    .td-chart-title {font-size:calc(1.17rem + 1pt);font-weight:560;letter-spacing:-.035em;margin-top:3px;}
    .td-chart-scale {font-size:.75rem;color:#aaa5b7;white-space:nowrap;}
    .td-score-row {display:grid;grid-template-columns:58px minmax(0,1fr) 42px;gap:10px;align-items:center;
      margin:9px 0;font-size:calc(.78rem + 1pt);font-variant-numeric:tabular-nums;}
    .td-score-row>span:first-child {white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
    .td-score-track {height:9px;border-radius:20px;background:#282531;overflow:hidden;}
    .td-score-track>div {height:100%;border-radius:20px;box-shadow:0 0 12px #a88aff18;}
    .td-score-number {text-align:right;color:#c6c3d0;}
    .td-market-mini {display:flex;gap:24px;flex-wrap:wrap;border-top:1px solid #282531;margin-top:18px;padding-top:14px;}
    .td-market-mini>div {display:flex;flex-direction:column;gap:3px;}
    .td-market-mini span {color:#aaa5b7;font-size:calc(.7rem + 1pt);}
    .td-market-mini strong {font-size:calc(1.25rem + 1pt);font-weight:560;font-variant-numeric:tabular-nums;}
    .td-empty {color:#aaa5b7;padding:15px 0;font-size:.85rem;}
    .td-priority {background:#1b1a22;border:0;border-radius:20px;padding:18px;
      min-height:175px;box-shadow:0 8px 26px #00000030;}
    .td-priority-top {display:flex;align-items:center;justify-content:space-between;gap:6px;}
    .td-priority .ticker {font-weight:620;letter-spacing:-.035em;}
    .td-priority-asset {font-size:.72rem;color:#aaa5b7;max-width:50%;text-align:right;}
    .td-priority-price {font-size:calc(1.65rem + 1pt);font-weight:550;letter-spacing:-.05em;margin:8px 0 4px;font-variant-numeric:tabular-nums;}
    .td-priority-price span {font-size:.74rem;letter-spacing:0;color:#9e9baa;}
    .td-priority .status {font-size:calc(.68rem + 1pt);font-weight:570;letter-spacing:0;}
    .td-priority .levels {border-top:1px solid #302d38;padding-top:8px;margin-top:10px;font-size:calc(.73rem + 1pt);line-height:1.65;}
    @media(max-width:760px) {
      .stApp .st-key-td_header [data-testid="stHorizontalBlock"],
      .stApp .st-key-td_priorities [data-testid="stHorizontalBlock"] {flex-wrap:wrap;}
      .stApp .st-key-td_header [data-testid="stColumn"],
      .stApp .st-key-td_priorities [data-testid="stColumn"] {width:100%!important;flex:1 1 100%!important;}
      .stApp .st-key-ops_section [role="radiogroup"] {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));}
      .td-market-surface {grid-template-columns:1fr;padding:18px;gap:18px;border-radius:20px;}
      .td-market-lead {padding:0;}
      .td-market-chart {border-left:0;border-top:1px solid #282531;padding:16px 0 0;}
      .td-priority {min-height:0;}
    }
    /* Override the native Streamlit font on the actual rendered containers. */
    .stApp .block-container,
    .stApp .block-container [data-testid="stMarkdownContainer"],
    .stApp .block-container [data-testid="stMarkdownContainer"] p,
    .stApp .block-container h1,.stApp .block-container h2,.stApp .block-container h3,
    .stApp .block-container [role="radiogroup"] label,
    .stApp .block-container [data-testid="stCaptionContainer"],
    .td-market-surface,.td-priority {
      font-family:system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif!important;
    }
    .stApp [data-testid="stHeader"] {background:transparent;}
    .stApp .st-key-ops_section [role="radiogroup"] label[data-baseweb="radio"] > div:first-child {
      position:absolute;opacity:0;width:1px;height:1px;overflow:hidden;
    }
    .stApp .st-key-ops_section [role="radiogroup"] label {justify-content:center;}
    .stApp .st-key-ops_section [role="radiogroup"] label p {white-space:nowrap;}
    .stApp .st-key-td_header h1 {font-weight:620;}
    .stApp .block-container h3 {font-weight:600;}
    .stApp .st-key-td_methodology [data-testid="stCaptionContainer"] p {font-size:.78rem;}
    @media(max-width:760px) {
      .stApp .block-container {padding-top:3.85rem;}
      .stApp .st-key-td_header [data-testid="stVerticalBlock"] {gap:.4rem;}
      .td-market-lead {padding:0;}
      .td-regime {padding-top:10px;}
      .td-coverage-track {margin:12px 0 16px;}
    }
    </style>""", unsafe_allow_html=True)


def _plot(fig, key: str, height: int = 360) -> None:
    fig.update_layout(
        height=height, template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)", font={"color": "#f2f1f8", "size": 13, "family": "Inter, Segoe UI, sans-serif"},
        margin={"l": 10, "r": 15, "t": 25, "b": 15},
        legend={"orientation": "h", "y": 1.1, "x": 0},
        colorway=COLORS, hovermode="x unified",
    )
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor="#33333e", zerolinecolor="#555363")
    fig.update_traces(selector={"type": "scatter", "mode": "lines"}, line_width=1.8)
    st.plotly_chart(fig, width="stretch", key=key, config={"displaylogo": False})


def _table(frame: pd.DataFrame, columns: list[str] | None = None, key: str | None = None) -> None:
    if frame.empty:
        st.info("Nessuna osservazione disponibile per questi filtri.")
        return
    shown = frame[[c for c in columns if c in frame.columns]] if columns else frame
    config = {
        "symbol": st.column_config.TextColumn("Simbolo", pinned=True),
        "name": "Strumento", "asset_class": "Asset class", "region": "Area", "kind": "Tipo",
        "currency": "Valuta", "price_status": "Prezzi", "volume_status": "Volumi",
        "source_url": st.column_config.LinkColumn("Fonte"),
        "ret_21": st.column_config.NumberColumn("1 mese", format="percent"),
        "ret_63": st.column_config.NumberColumn("3 mesi", format="percent"),
        "ret_252": st.column_config.NumberColumn("12 mesi", format="percent"),
        "drawdown_sample": st.column_config.NumberColumn("Drawdown campione", format="percent"),
        "momentum_1m": st.column_config.NumberColumn("Momentum 1m", format="%.1f"),
        "ret_126": st.column_config.NumberColumn("6 mesi",format="percent"),
        "momentum_6m": st.column_config.NumberColumn("Momentum 6m",format="%.1f"),
        "momentum_3m": st.column_config.NumberColumn("Momentum 3m", format="%.1f"),
        "momentum_12m": st.column_config.NumberColumn("Momentum 12m", format="%.1f"),
        "timing_score": st.column_config.NumberColumn("Conferma tecnica", format="%.1f"),
        "risk_score": st.column_config.NumberColumn("Rischio", format="%.1f"),
        "opportunity_score": st.column_config.NumberColumn("Opportunity score", format="%.1f"),
        "technical_score": st.column_config.NumberColumn("Score tecnico", format="%.1f"),
        "momentum": st.column_config.NumberColumn("Momentum", format="%.1f"),
        "readiness": st.column_config.NumberColumn("Prontezza", format="%.0f"),
        "status": "Stato", "driver": "Driver", "liquidity": "Liquidità", "flow_data_quality": "Qualità flow",
        "priority_reason": "Motivo priorità", "technical_levels": "Livelli tecnici verificati",
        "entry_assessment": "Valutazione ingresso", "source": "Fonte",
        "score_change": st.column_config.NumberColumn("Δ score", format="%+.1f"),
        "rvol_5": st.column_config.NumberColumn("RVOL 5", format="%.2fx"),
        "rvol_20": st.column_config.NumberColumn("RVOL 20", format="%.2fx"),
        "rvol_60": st.column_config.NumberColumn("RVOL 60", format="%.2fx"),
        "volume_z60": st.column_config.NumberColumn("Z-score volume 60", format="%.2f"),
        "obv_change20": st.column_config.NumberColumn("Variation OBV 20", format="compact"),
        "cmf20": st.column_config.NumberColumn("Chaikin MF 20", format="%.3f"),
        "data_confidence": "Qualità evidenza", "reason": "Spiegazione",
        "observed_at": "Osservazione", "available_at": "Disponibilità", "retrieved_at": "Acquisizione",
    }
    st.dataframe(shown, column_config=config, hide_index=True, width="stretch", key=key)


def _history(histories: dict, symbol: str) -> pd.DataFrame:
    frame = _frame(histories.get(symbol))
    if frame.empty:
        return frame
    if "date" not in frame.columns:
        frame = frame.reset_index().rename(columns={frame.index.name or "index": "date"})
    if "date" not in frame.columns:
        return pd.DataFrame()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce", utc=True)
    return frame.dropna(subset=["date"]).sort_values("date")


def _comparison(histories: dict, symbols: list[str], days: int, key: str) -> None:
    series = []
    for symbol in symbols:
        frame = _history(histories, symbol)
        if frame.empty or "adj_close" not in frame:
            continue
        part = frame.set_index("date")["adj_close"].rename(symbol)
        # Align sessions, not exchange opening timestamps. Never fill missing prices.
        part.index = part.index.normalize()
        if part.index.has_duplicates:
            continue
        series.append(part)
    if not series:
        st.info("Serie rettificate non disponibili per il confronto.")
        return
    combined = pd.concat(series, axis=1, join="inner").tail(days).dropna(how="any")
    if len(combined) < 2 or (combined.iloc[0] <= 0).any():
        st.info("Servono almeno due sedute comuni con prezzi rettificati disponibili.")
        return
    rebased = combined / combined.iloc[0] * 100
    fig = px.line(rebased, labels={"value": "Base 100", "date": "", "variable": "Strumento"})
    _plot(fig, key)
    st.caption(f"Base 100 · {combined.index[0]:%d/%m/%Y}–{combined.index[-1]:%d/%m/%Y} · solo sedute comuni. Rendimenti nella valuta di quotazione; nessuna conversione valutaria.")


def _finite(value) -> float | None:
    try:
        number = float(value)
        return number if np.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def _technical_levels(row: pd.Series, histories: dict) -> str:
    """Return only price levels reproducible from the validated daily series."""
    if str(row.get("price_status", "")) != "VALID":
        return "Non verificati: prezzi non VALID"
    history = _history(histories, str(row.get("symbol", "")))
    if history.empty or "close" not in history:
        return "Non verificati: storico close assente"
    close = pd.to_numeric(history["close"], errors="coerce").dropna()
    if len(close) < 200:
        return "Non verificati: meno di 200 sedute"
    last, sma50, sma200 = close.iloc[-1], close.tail(50).mean(), close.tail(200).mean()
    if not np.isfinite([last, sma50, sma200]).all():
        return "Non verificati: serie non finita"
    return f"Close {last:,.2f} · SMA50 {sma50:,.2f} · SMA200 {sma200:,.2f}"


def _open_asset(symbol: str) -> None:
    st.session_state["selected_asset"] = symbol
    st.session_state["ops_section"] = "Ricerca"
    st.session_state["ops_research"] = "Asset explorer"


def _ranked(data: dict, score: str) -> pd.DataFrame:
    horizon=score.removeprefix("momentum_")
    ranked=(data.get("opportunities") or {}).get(horizon)
    if isinstance(ranked,pd.DataFrame):return ranked.copy()
    metrics=_frame(data.get('metrics'))
    if metrics.empty:
        metrics=_frame(data.get('universe'))
        metrics['price_status']='MISSING'
        metrics['ranking_eligible']=False
    return rank_opportunities(metrics,horizon)


def _compact_default() -> bool:
    return True


def _opportunity_cards(frame: pd.DataFrame, key: str, histories=None) -> None:
    histories = histories or {}
    records = frame.to_dict('records')
    for offset in range(0, len(records), 3):
        columns = st.columns(3)
        for column, row in zip(columns, records[offset:offset+3]):
            with column, st.container(border=True):
                details = decision_summary(row)
                st.markdown(f"**{row['priority']}. {row['symbol']}**")
                st.caption(str(row.get('name', '')))
                st.caption(f"{row.get('asset_class', '—')} · {row.get('subcategory', '—')} · {row.get('region', '—')}")
                price = _finite(row.get('price'))
                st.markdown(f"**{price:,.2f} {row.get('currency', '')}**" if price is not None and row.get('price_status') == 'VALID' else '**Prezzo non disponibile**')
                history = _history(histories, row['symbol'])
                if row.get('price_status') == 'VALID' and not history.empty and 'adj_close' in history:
                    series = pd.to_numeric(history.adj_close.tail(60), errors='coerce')
                    if len(series) > 1 and series.notna().all() and np.isfinite(series).all() and (series > 0).all():
                        color = GREEN if series.iloc[-1] >= series.iloc[0] else RED
                        spark = go.Figure(go.Scatter(x=history.date.tail(60), y=series, mode='lines', line=dict(color=color, width=2), hovertemplate='%{x|%d/%m/%Y} · %{y:.2f}<extra></extra>'))
                        spark.update_layout(height=85, margin=dict(l=0,r=0,t=4,b=4), xaxis=dict(visible=False), yaxis=dict(visible=False), showlegend=False, paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)')
                        st.plotly_chart(spark, width='stretch', key=f"{key}_spark_{row['symbol']}", config={'displayModeBar':False})
                        st.caption('Ultime 60 sedute · prezzo rettificato')
                state = str(row.get('signal_state', 'BLOCKED'))
                action = 'Da approfondire' if state == 'RESEARCH CANDIDATE' else 'Attendere conferma' if state == 'WATCHLIST' else 'Verificare lo stato del segnale'
                st.markdown(f"**{action}** · {state}")
                st.caption("Committee: " + str(row.get("committee_action", "NO TRADE")) + " · " + str(row.get("trade_readiness", "DATA UNAVAILABLE")))
                st.write(f"Trend: {details['trend']} · Momentum: {details['momentum']}")
                if details['extension'] is not None:
                    st.caption(f"Distanza dalla SMA50: {details['extension']:+.1f}% · nessuna classificazione automatica di ipervenduto")
                tech = _finite(row.get('technical_score'))
                percentile = _finite(row.get('opportunity_score'))
                st.write(f"Technical Score {tech:.1f}/100" if tech is not None else 'Technical Score MISSING')
                if percentile is not None:
                    st.caption(f"Priorità entro classe {percentile:.1f}/100 · {row.get('peer_count', '—')} peer; non rendimento atteso")
                st.caption(f"Orizzonte {row.get('horizon', '—')} · Rischio volatilità {row.get('risk_category', '—')}")
                delta = _finite(row.get('rank_change'))
                st.caption(f"Δ ranking globale {delta:+.0f}" if delta is not None else 'Δ ranking globale non confrontabile')
                st.markdown('**Interessante perché…**')
                st.write(str(row.get('rationale', 'Spiegazione non disponibile')))
                st.caption(details['volume'])
                if row.get('early_opportunity') is True:
                    st.caption('Early Opportunity · classificazione sperimentale, capacità predittiva non validata')
                with st.expander('Conferme, rischi e fonti'):
                    st.markdown('**Da considerare se…**')
                    st.write(details['confirmation'])
                    st.markdown('**Tesi da riesaminare se…**')
                    st.write(details['invalidation'])
                    st.caption('Momentum: rendimento 1m rispetto al rendimento medio mensile composto degli ultimi 3m. Trend: prezzo rispetto a SMA50 e SMA200.')
                    st.write(f"Qualità prezzi: {row.get('price_status', 'MISSING')} · volumi: {row.get('volume_status', 'MISSING')} · Data confidence: {row.get('data_confidence', 'MISSING')}")
                    st.caption(f"Fonte: {row.get('source', 'MISSING')} · Seduta: {row.get('observed_at', '—')} · Disponibilità: {row.get('available_at', '—')} · Acquisizione: {row.get('updated_at', row.get('retrieved_at', '—'))}")
                    st.caption('Fattori inclusi: ' + str(row.get('included_factors', 'MISSING')))
                    st.caption('Macro Alignment, Relative Value e Capital Flow Score: MISSING. Nessun valore neutrale imputato. Ingresso non validato.')
                st.button('Apri scheda', key=f"{key}_card_{row['symbol']}", on_click=_open_asset, args=(row['symbol'],))


@st.fragment(run_every='3s')
def _refresh_notice() -> None:
    state=public_status(PROJECT_ROOT)
    status=state.get('status')
    if status=='RUNNING':
        completed=state.get('completed',0);total=max(state.get('total',153),1)
        st.progress(min(completed/total,1.0),text=f"Caricamento dati: {completed}/{total} fonti verificate")
        st.caption('Aggiornamento in corso. La pagina si aggiorna da sola al termine; eventuali dati precedenti restano visibili.')
    elif status in ('COMPLETE','FAILED'):
        job=state.get('job_id')
        if job and st.session_state.get('completed_refresh_id')!=job:
            st.session_state['completed_refresh_id']=job
            _load.clear()
            st.rerun()
        result=state.get('result',{})
        errors=result.get('errors',[])
        if errors:
            st.caption(f"Aggiornamento concluso: {result.get('acquired',0)} fonti scaricate, {result.get('cached',0)} in cache, {len(errors)} non aggiornate. Dettagli nel menu Data quality.")


def _ranking_table(frame: pd.DataFrame, key: str, histories=None) -> None:
    compact=st.checkbox('Vista compatta',value=_compact_default(),key=key+'_compact',help='Schede decisionali responsive; disattiva per la tabella ordinabile.')
    if compact:
        _opportunity_cards(frame,key,histories)
        return
    columns=["priority","symbol","name","committee_action","trade_readiness","asset_class","subcategory","opportunity_score","rank_change",
             "ret_21","ret_63","ret_126","ret_252","volume_signal","risk_category","horizon","signal_state","rationale","observed_at","updated_at"]
    config={"priority":st.column_config.NumberColumn("Priorità",pinned=True),
            "symbol":st.column_config.TextColumn("Ticker",pinned=True),"name":"Nome completo",
            "committee_action":"Committee action","trade_readiness":"Trade readiness",
            "asset_class":"Asset class","subcategory":"Sottocategoria",
            "opportunity_score":st.column_config.ProgressColumn("Opportunity · tecnico",min_value=0,max_value=100,format="%.1f"),
            "rank_change":st.column_config.NumberColumn("Δ rank globale",format="%+d"),
            "ret_21":st.column_config.NumberColumn("Momentum 1m",format="percent"),
            "ret_63":st.column_config.NumberColumn("3m",format="percent"),
            "ret_126":st.column_config.NumberColumn("6m",format="percent"),
            "ret_252":st.column_config.NumberColumn("12m",format="percent"),
            "risk_category":"Rischio volatilità","horizon":"Orizzonte","signal_state":"Stato",
            "rationale":"Perché è selezionato","observed_at":"Seduta","updated_at":"Acquisizione"}
    event=st.dataframe(frame[[c for c in columns if c in frame]],column_config=config,
             hide_index=True,width="stretch",height=min(425,55+len(frame)*35),
             on_select="rerun",selection_mode="single-row",key=key)
    if event.selection.rows:
        st.session_state["detail_selection"]=frame.iloc[event.selection.rows[0]].symbol
    options=frame.symbol.tolist()
    selected=st.session_state.get("detail_selection")
    index=options.index(selected) if selected in options else 0
    choice=st.selectbox("Apri una scheda strumento",options,index=index,
                        format_func=lambda x:f"{x} · {frame.set_index('symbol').loc[x,'name']}",key=key+"_detail")
    st.button("Apri analisi completa",key=key+"_open",on_click=_open_asset,args=(choice,))


def _overview(data: dict, filtered: pd.DataFrame, score: str, return_col: str) -> None:
    render_cockpit(data, filtered, score.removeprefix("momentum_"))
    st.subheader("Global Macro & Risk Regime")
    macro=data.get("macro",{}) or {}
    label=str(macro.get("label","Non disponibile"))
    valid=int(filtered.price_status.eq('VALID').sum())
    st.caption(f"{label} · macro {macro.get('status','MISSING')} · prezzi validi {valid}/{len(filtered)} · ingressi validati 0")
    with st.expander('Dettagli del contesto macro'):
        st.write(str(macro.get('reason','Fonti macro mancanti.')))
    st.markdown(
        '<div class="td-signal-band"><b>Segnali operativi</b> · '
        'il ranking alimenta Fineco ed eToro, ma non autorizza acquisti o vendite. '
        'La qualità delle fonti è parte della decisione.</div>',unsafe_allow_html=True,
    )
    st.subheader("Top 10 Multi-Asset Opportunities")
    methodology_note("Candidati di ricerca, non acquisti validati. La posizione tecnica nel gruppo non misura il rendimento atteso.")
    ranked=_ranked(data,score)
    universe_symbols=set(filtered.symbol)
    scope=ranked[ranked.symbol.isin(universe_symbols)].copy()
    risk=st.session_state.get("risk_filter",["Basso","Medio","Alto","Non determinabile"])
    scope=scope[scope.risk_category.isin(risk)]
    if st.session_state.get("early_filter",False):scope=scope[scope.early_opportunity.eq(True)]
    states=st.session_state.get("signal_filter",["RESEARCH CANDIDATE","WATCHLIST","ENTRY CANDIDATE"])
    scope=scope[scope.signal_state.isin(states)]
    top=top10(scope)
    if top.empty:
        st.info("Nessuna opportunità supera questi filtri e i controlli. Nessun valore neutrale sostituisce i fattori mancanti.")
    else:
        committee = {item["symbol"]: item for item in ranked_decisions(top, data.get("macro"), limit=10)}
        top["committee_action"] = top.symbol.map(lambda symbol: committee[symbol]["action"] if symbol in committee else "NO TRADE")
        top["trade_readiness"] = top.symbol.map(lambda symbol: committee[symbol]["readiness"] if symbol in committee else "DATA UNAVAILABLE")
        _ranking_table(top,"top_opportunities",data.get("histories",{}))
        chart_top=top.head(8).sort_values("technical_score",ascending=True)
        if not chart_top.empty and chart_top.technical_score.notna().any():
            colors=chart_top.asset_class.map({
                "Azioni":"#0c8d87","Obbligazioni":"#6b87bd",
                "Commodities":"#c49343","Forex":"#8b79b3",
            }).fillna("#8296ab")
            bar=go.Figure(go.Bar(
                x=chart_top.technical_score,y=chart_top.symbol,
                orientation="h",marker_color=colors,
                customdata=chart_top[["asset_class","risk_category"]],
                hovertemplate="%{y} · %{customdata[0]} · score %{x:.1f}/100"
                              "<br>Rischio: %{customdata[1]}<extra></extra>",
            ))
            bar.update_layout(
                title="Intensità tecnica dei leader selezionati (non rendimento atteso)",
                xaxis=dict(range=[0,105],title="Technical score",gridcolor="#29364b"),
                yaxis=dict(title=""),height=300,
                margin=dict(l=5,r=20,t=45,b=25),
            )
            _plot(bar,"overview_technical_signal_bars",height=300)
    with st.expander("Come leggere il ranking e i quattro stati"):
        st.write("Technical Score: media pesata dei quattro indici di momentum, con pesi diversi per asset class e orizzonte. Opportunity Score: 100 × (rango medio entro classe − 1)/(numero peer − 1), con almeno tre peer validi. Pesi non ottimizzati retrospettivamente e non calibrati sui rendimenti futuri. A parità di percentile, ordine deterministico per asset class e ticker.")
        st.write("RESEARCH CANDIDATE: Technical Score ≥60 e conferma tecnica ≥50. WATCHLIST: dati sufficienti, condizioni tecniche ancora deboli. BLOCKED: dati essenziali non validi, benchmark non negoziabile o meno di tre peer. ENTRY CANDIDATE: riservato a un modello di ingresso validato; attualmente nessuno. Un gate Core aperto non valida questo modello.")
        st.write("I filtri non ricalcolano i percentili. La priorità 1–10 è la coda nel filtro; Δ rank confronta i ranghi globali a parità di modello, orizzonte e copertura. Un trattino significa che non esiste un confronto valido, non variazione zero. Rischio basso/medio/alto descrive soltanto la volatilità storica normalizzata.")
        _table(top,["symbol","technical_score","opportunity_score","macro_alignment","relative_value_score","capital_flow_score","risk_score","data_confidence","included_factors","peer_count","entry_validation"],"factor_breakdown")
    st.subheader("Emerging Opportunities / Capital Flow Radar")
    early=scope[scope.early_opportunity.eq(True)]
    methodology_note("Early Opportunity sperimentale: rialzo ancora contenuto, RVOL20 ≥1,2, OBV20 e CMF20 positivi, forza relativa a 63 sedute in miglioramento. È una combinazione descrittiva di prezzo e volume; capacità predittiva non validata, nessuna deduzione di acquisti istituzionali.")
    if early.empty:
        st.info("Nessuna Early Opportunity confermata dalle regole descrittive nei dati e filtri correnti.")
    else:
        _table(early,["symbol","name","ret_21","rvol_20","volume_z60","obv_change20","cmf20","rs_improvement","accumulation","observed_at"],"early_radar")
    _table(scope[scope.volume_signal.eq('Volume anomalo')].head(8),["symbol","name","rvol_20","volume_z60","volume_signal","price_volume_divergence"],"volume_radar")
    st.subheader("Equity vs Bonds Relative Value")
    observations=_frame(macro.get("observations"))
    if not observations.empty:
        rates=observations[observations.series.isin(["DGS10","DFII10","T10YIE","BAMLC0A0CM","BAMLH0A0HYM2"])]
        _table(rates,["name","value","unit","status","observed_at"],"relative_value_rates")
    methodology_note("Rendimenti reali/nominali, inflazione implicita e spread credito sono contesto. Earnings yield, term premium e duration non sono qualificati: Relative Value Score MISSING. Nessuna graduatoria equity/bond viene inventata.")
    compare=[s for s in ["SPY","IEF","TLT"] if s in universe_symbols]
    _comparison(data.get("histories",{}),compare,252,"overview_equity_bonds")
    st.subheader("Market Risk & Vulnerabilities")
    weak=scope[scope.signal_state.ne('BLOCKED')].sort_values(["opportunity_score","symbol"]).head(5)
    _table(weak,["symbol","name","asset_class","technical_score","risk_category","drawdown_sample","signal_state"],"vulnerabilities")
    blocked=ranked[ranked.symbol.isin(universe_symbols)&ranked.signal_state.eq('BLOCKED')]
    with st.expander(f"Strumenti BLOCKED · {len(blocked)}"):
        _table(blocked,["symbol","name","price_status","volume_status","signal_state","rationale","reason"],"blocked_assets")


def _explorer(data: dict, filtered: pd.DataFrame) -> None:
    if filtered.empty:
        st.info("Seleziona almeno un asset nei filtri laterali.")
        return
    labels = dict(zip(filtered["symbol"], filtered["name"]))
    options=filtered["symbol"].tolist()
    selected=st.session_state.get("selected_asset")
    symbol = st.selectbox("Asset", options, index=options.index(selected) if selected in options else 0, format_func=lambda s: f"{s} · {labels.get(s, s)}")
    row = filtered[filtered["symbol"].eq(symbol)].iloc[0]
    st.caption(f"{row.get('kind', '—')} · {row.get('asset_class', '—')} · {row.get('region', '—')} · quotazione {row.get('currency', '—')}")
    registry = _frame(data.get("universe"))
    asset = registry[registry["symbol"].eq(symbol)] if not registry.empty and "symbol" in registry else pd.DataFrame()
    if not asset.empty and asset.iloc[0].get("exposure_note"):
        st.info(str(asset.iloc[0]["exposure_note"]))
    cols = st.columns(4)
    cols[0].metric("Ultima chiusura", _number(row.get("close", row.get("price")) ))
    cols[1].metric("1 mese", _number(row.get("ret_21"), True))
    cols[2].metric("3 mesi", _number(row.get("ret_63"), True))
    cols[3].metric("Dal massimo del campione", _number(row.get("drawdown_sample"), True))
    methodology_note("Il massimo del campione non equivale al massimo storico assoluto (ATH). I rendimenti usano la serie rettificata del provider, ancora non certificata per il backtest Core.")
    frame = _history(data.get("histories", {}), symbol)
    days = st.select_slider("Sedute visualizzate", options=[63, 126, 252, 504], value=252)
    frame = frame.tail(days)
    if frame.empty or "close" not in frame:
        st.info("Storico prezzo non disponibile. La diagnostica dell’asset resta consultabile.")
    else:
        fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=.07, row_heights=[.76, .24])
        fig.add_trace(go.Scatter(x=frame["date"], y=frame["close"], name="Chiusura", line={"color": GREEN, "width": 2}), row=1, col=1)
        for length, color in [(20, AMBER), (50, "#758eab")]:
            # Compute on the displayed sample only; initial warmup remains visibly absent.
            fig.add_trace(go.Scatter(x=frame["date"], y=frame["close"].rolling(length).mean(), name=f"Media {length}", line={"color": color, "width": 1}), row=1, col=1)
        if "volume" in frame and frame["volume"].notna().any() and row.get("volume_status") != "MISSING":
            fig.add_trace(go.Bar(x=frame["date"], y=frame["volume"], name="Volume scambiato", marker_color="#829e94"), row=2, col=1)
        fig.update_yaxes(title_text=str(row.get("currency", "")), row=1, col=1)
        fig.update_yaxes(title_text="Volume", row=2, col=1)
        _plot(fig, "asset_chart", 480)
    st.subheader("Confronto normalizzato")
    defaults = [s for s in [symbol, "SPY", "IEF"] if s in filtered["symbol"].values]
    compare = st.multiselect("Strumenti da confrontare", filtered["symbol"].tolist(), default=list(dict.fromkeys(defaults)), max_selections=6)
    _comparison(data.get("histories", {}), compare, days, "asset_comparison")
    st.subheader("Tesi di ricerca e condizioni")
    st.write(str(row.get("rationale","Dati non sufficienti per una tesi.")))
    st.caption(f"Stato: {row.get('signal_state','BLOCKED')} · Regime macro: {data.get('macro',{}).get('label','MISSING')}")
    _table(pd.DataFrame([row]),["symbol","benchmark","ret_21","ret_63","ret_126","ret_252","rs_21","rs_63","rs_improvement","rs_status"],"asset_relative_strength")
    _table(pd.DataFrame([row]),["symbol","technical_score","opportunity_score","macro_alignment","relative_value_score","capital_flow_score","risk_score","data_confidence","included_factors"],"asset_scores")
    st.write("**Fattori favorevoli:** " + ("medie mobili allineate; " if row.get('timing_score')==100 else "conferma tecnica incompleta; ") + str(row.get('accumulation','volume non qualificato')))
    st.write("**Fattori contrari:** valutazione, carry e flussi netti non qualificati; concentrazione/fattori sovrapposti da analizzare. " + str(row.get('exposure_note','')))
    _table(pd.DataFrame([row]),["sma50","sma200","support20","resistance20","breakout_confirmed","rvol_20","volume_z60","cmf20"],"asset_levels")
    st.info("Per considerare un ingresso: modello di ingresso validato, dati liquidi e aggiornati, trend e forza relativa confermati. Un superamento della resistenza delle 20 sedute precedenti è solo una conferma tecnica descrittiva. Perdita di SMA50/supporto20, peggioramento della forza relativa o dati degradati richiedono revisione della tesi. Nessuno stop o target automatico.")
    st.caption(str(row.get('entry_validation','MISSING · ingresso non validato')))
    _table(pd.DataFrame([row]), ["symbol", "price_status", "volume_status", "observed_at", "available_at", "retrieved_at", "source", "source_url"], "asset_sources")


def _flows(filtered: pd.DataFrame) -> None:
    st.subheader("Attività di mercato e divergenze")
    methodology_note("RVOL confronta il volume osservato con la sua base storica. Il volume scambiato misura attività, non afflussi netti né acquisti istituzionali.")
    methodology_note("Gli indici e il forex possono non avere un volume centralizzato: il valore mancante resta MISSING.")
    measured = filtered[filtered.get("volume_status", pd.Series(dtype=str)).eq("VALID")].copy()
    if "rvol_20" in measured:
        values = measured.dropna(subset=["rvol_20", "ret_21"])
        if not values.empty:
            fig = px.scatter(values, x="ret_21", y="rvol_20", color="asset_class", hover_name="symbol", hover_data=["name"], color_discrete_sequence=COLORS)
            fig.add_hline(y=1, line_dash="dot", line_color="#929d94")
            fig.add_vline(x=0, line_dash="dot", line_color="#929d94")
            fig.update_xaxes(title="Performance 1 mese", tickformat="+.0%")
            fig.update_yaxes(title="RVOL 20")
            _plot(fig, "flow_scatter")
    _table(filtered, ["symbol", "name", "ret_21", "rvol_5", "rvol_20", "rvol_60", "volume_z60", "obv_change20", "cmf20", "volume_status", "observed_at"], "flow_table")
    methodology_note("RVOL = volume dell’ultima seduta / media delle precedenti 5, 20 o 60 sedute. Lo z-score confronta lo stesso volume con media e deviazione standard delle precedenti 60. OBV 20 somma i volumi con segno della variazione del close; Chaikin MF usa close, massimi e minimi reali. Nessuno di questi indicatori misura flussi netti.")
    st.subheader("Copertura dei flussi")
    st.dataframe(pd.DataFrame([
        {"Dato": "ETF creazioni/rimborsi e flussi netti", "Stato": "MISSING", "Interpretazione": "Richiede una fonte dedicata; nessuna stima dal volume."},
        {"Dato": "Futures open interest e CFTC/COT", "Stato": "MISSING", "Interpretazione": "Integrazione prevista nel secondo incremento."},
        {"Dato": "Volume profile e POC", "Stato": "MISSING", "Interpretazione": "Servono dati intraday o per prezzo; nessun POC ricostruito da barre daily."},
        {"Dato": "Flow–Price Divergence", "Stato": "MISSING", "Interpretazione": "Indicatore sperimentale da definire e validare storicamente."},
    ]), hide_index=True, width="stretch")


def _macro(data: dict, filtered: pd.DataFrame) -> None:
    macro = data.get("macro", {}) or {}
    st.subheader("Regime macroeconomico")
    st.markdown(f"**{macro.get('label', 'Non disponibile')}** · `{macro.get('status', 'MISSING')}`")
    st.write(str(macro.get("reason", "La classificazione richiede osservazioni macro verificabili e date di disponibilità.")))
    observations = _frame(macro.get("observations"))
    if not observations.empty:
        report = macro_drivers(macro)
        st.caption(f"Valori numerici freschi: {report['numeric']}/{report['total']} · "
                   f"solo metadati freschi: {report['metadata_only']} · "
                   f"obsoleti: {report['stale']} · mancanti: {report['missing']}. "
                   "Contesto descrittivo, non autorizzazione di ingresso.")
        with st.expander("Indicatori macro · schede leggibili su telefono", expanded=True):
            for item in report["drivers"]:
                code, state = item["series"], item["state"]
                url = f"https://fred.stlouisfed.org/series/{code}"
                with st.container(border=True):
                    st.markdown(f"**{item['name']}** · `{code}`")
                    if state == "OBSERVED":
                        st.markdown(f"**{item['value']:,.3f} {item['unit']}** · {state}")
                    else:
                        st.markdown(f"**Valore corrente non disponibile** · {state}")
                    st.caption(f"Osservazione: {item['observed_at'] or 'Non disponibile'} · "
                               f"Fonte: {item['attribution'] or item['source'] or 'Non disponibile'} · "
                               f"Acquisizione: {item['retrieved_at'] or 'Non disponibile'}")
                    st.write(item["meaning"])
                    st.markdown(f"[Serie e storico ufficiale]({url})")
                    if item["source"] == "BLS":
                        st.markdown("[Fonte primaria BLS · CPI-U](https://api.bls.gov/publicAPI/v1/timeseries/data/CUSR0000SA0)")
                    elif item["source"] == "FRB-G17":
                        st.markdown("[Fonte primaria Federal Reserve · G.17](https://www.federalreserve.gov/releases/g17/Current/ipdisk/ip_sa.txt)")
        with st.expander("Tabella macro completa e metadati", expanded=False):
            safe_observations = observations.copy()
            if data.get("public_mode") and {"series", "value"}.issubset(safe_observations.columns):
                safe_observations.loc[safe_observations.series.isin(["BAMLC0A0CM", "BAMLH0A0HYM2"]), "value"] = None
            _table(safe_observations, key="macro_observations")
    else:
        st.warning("Macro DATA UNAVAILABLE — nessuna fonte verificata per l'orizzonte selezionato.")
    st.subheader("Azioni e obbligazioni")
    candidates = [s for s in ["SPY", "IEF", "TLT", "LQD", "HYG", "TIP"] if s in filtered.get("symbol", pd.Series(dtype=str)).values]
    selected = st.multiselect("Proxy del confronto", candidates, default=candidates[:3], max_selections=6)
    _comparison(data.get("histories", {}), selected, 252, "equity_bonds")
    methodology_note("Questo confronto descrive prezzi rettificati e rischio realizzato, non una stima dell’equity risk premium. I proxy in USD non rappresentano automaticamente il rendimento per un investitore in EUR.")
    methodology_note("Earnings yield, aspettative sugli utili, rendimenti reali e nominali, term premium, spread IG/HY, duration e coperture valutarie devono avere fonti e qualità indipendenti. Lo score di valore relativo rimane MISSING finché queste componenti non sono disponibili.")
    st.subheader("Eventi macro e geopolitici")
    st.info("MISSING · Nessun feed di notizie verificato è collegato a questa vista. Gli eventi non vengono convertiti automaticamente in segnali.")


def _monitor(data: dict) -> None:
    st.subheader("Stato del Trading Desk Core")
    methodology_note("Lettura di artifact locali sanitizzati. La dashboard non esegue il motore, non accede al broker e non modifica i gate.")
    core = data.get("core", {}) or {}
    if not core:
        st.info("MISSING · Artifact Core non disponibili.")
        return
    keys = ["mode", "core_observed_at", "loaded_at", "phase1_gate", "phase2_gate", "market_performance_computed"]
    st.dataframe(pd.DataFrame([{"Campo": k, "Stato": str(core[k])} for k in keys if k in core]), hide_index=True, width="stretch")
    for key, title in [("dataset", "Dati di mercato"), ("backtest", "Backtest"), ("demo", "Riconciliazione Demo"), ("tests", "Verifiche ingegneristiche")]:
        if key in core:
            with st.expander(title, expanded=True):
                st.json(core[key], expanded=True)
    if core.get("status") or core.get("reason"):
        st.info(f"{core.get('status', '')} · {core.get('reason', '')}")


def _quality(data: dict, filtered: pd.DataFrame) -> None:
    st.subheader("Qualità e provenienza")
    methodology_note("VALID: controlli di ricerca superati. DEGRADED: dato presente con limiti. MISSING: assente. SYNTHETIC: simulato ed escluso dal ranking.")
    methodology_note("VALID nella dashboard non certifica dividendi, calendario, diritti d’uso o adeguatezza per un backtest nel Core. Data confidence descrive la copertura delle fonti, non la probabilità di un trade vincente.")
    _table(filtered, ["symbol", "name", "kind", "currency", "price_status", "volume_status", "ranking_eligible", "data_confidence", "observed_at", "available_at", "retrieved_at", "source", "source_url", "reason"], "quality_table")
    st.subheader("Ultimo aggiornamento")
    latest = data.get("latest_run")
    if isinstance(latest, dict):
        st.json(latest)
    elif latest:
        st.write(str(latest))
    else:
        st.info("Nessun run acquisito. Puoi consultare l’universo anche senza una fonte disponibile.")
    errors = data.get("errors", [])
    if errors:
        with st.expander("Fonti e controlli da verificare", expanded=True):
            for error in errors[:30]:
                st.write(error)
    st.download_button("Esporta la vista CSV", filtered.to_csv(index=False).encode("utf-8"), file_name="research_quality.csv", mime="text/csv")


def _render_page() -> None:
    st.set_page_config(page_title="Trading Desk", page_icon="◈", layout="wide", initial_sidebar_state="collapsed")
    # Keep old deep links usable; migrate the legacy navigation once.
    if "ops_section" not in st.session_state:
        old = st.session_state.get("workspace", "Overview")
        st.session_state["ops_section"] = route_workspace(old)
        if old in VIEWS and old != "Overview":
            st.session_state["ops_research"] = old
    for param, section, detail in (
        ("jane", "SPX intraday", None),
        ("etoro", "Portafogli", "eToro"),
        ("fineco", "Ricerca", "Fineco · Piano operativo"),
        ("scalable", "Portafogli", "Scalable Capital"),
    ):
        if st.query_params.get(param) == "1":
            st.session_state["ops_section"] = section
            if section == "Portafogli":
                st.session_state["ops_broker"] = detail
            elif section == "Ricerca":
                st.session_state["ops_research"] = detail
            del st.query_params[param]
    _styles()
    with st.container(key="td_header"):
        brand, navigation = st.columns([1.1, 3.9], vertical_alignment="center")
        with brand:
            st.title("Trading Desk")
        with navigation:
            view = st.radio("Area operativa", SECTIONS, horizontal=True, key="ops_section",
                            label_visibility="collapsed")
    st.caption("RESEARCH ONLY · " + APP_RELEASE)
    if view == "SPX intraday":
        compact_spx()
        return
    with st.spinner("Lettura dati…"):
        try:
            data = _load(str(PROJECT_ROOT))
        except (OSError, ValueError, KeyError) as exc:
            st.error(f"Snapshot non leggibile: {exc}")
            return
    if data.get("public_mode") and data.get("latest_run") is None:
        start_public_refresh(PROJECT_ROOT)
    _refresh_notice()
    metrics = _frame(data.get("metrics"))
    universe = _frame(data.get("universe"))
    latest = data.get("latest_run") or {}
    if metrics.empty:
        metrics = universe.copy()
        metrics["price_status"] = "MISSING"
        metrics["volume_status"] = "MISSING"
        metrics["ranking_eligible"] = False
    valid = int(metrics.get("price_status", pd.Series(dtype=str)).eq("VALID").sum())
    st.caption(f"Dati di fine seduta · ultimo run {latest.get('run_at') or '—'} · prezzi VALID {valid}/{len(metrics)}")
    if (latest.get("errors") or not valid) and public_status(PROJECT_ROOT).get("status") != "RUNNING":
        st.warning("Copertura dati incompleta: verifica le fonti prima di usare i risultati.")
    if view == "Portafogli":
        compact_portfolios(data)
        return
    with st.sidebar:
        st.markdown("### Dati e filtri")
        if st.button("Aggiorna dati pubblici", width="stretch"):
            start_public_refresh(PROJECT_ROOT, force=True)
            st.rerun()
        if st.button("Rileggi snapshot", width="stretch"):
            _load.clear()
            st.rerun()
        horizon = st.radio("Orizzonte", list(HORIZONS), index=1)
        classes = sorted(metrics.get("asset_class", pd.Series(dtype=str)).dropna().unique())
        selected_classes = st.multiselect("Asset class", classes, default=classes)
        query = st.text_input("Cerca strumento", placeholder="SPY, Europa, Treasury…")
        with st.expander("Altri filtri"):
            regions = sorted(metrics.get("region", pd.Series(dtype=str)).dropna().unique())
            selected_regions = st.multiselect("Area geografica", regions, default=regions)
            risk = st.multiselect("Volatilità storica", ["Basso","Medio","Alto","Non determinabile"],
                                 default=["Basso","Medio","Alto","Non determinabile"], key="risk_filter")
            states = st.multiselect("Stato del segnale", ["ENTRY CANDIDATE","RESEARCH CANDIDATE","WATCHLIST","BLOCKED"],
                                    default=["ENTRY CANDIDATE","RESEARCH CANDIDATE","WATCHLIST"],key="signal_filter")
            early_only = st.checkbox("Solo Early Opportunity", key="early_filter")
            only_valid = st.checkbox("Solo prezzi VALID")
            only_shortlist = st.checkbox("Solo shortlist")
        st.caption("RESEARCH ONLY · DEMO READ ONLY")
    filtered = metrics.copy()
    if "asset_class" in filtered:
        filtered = filtered[filtered.asset_class.isin(selected_classes)]
    if "region" in filtered:
        filtered = filtered[filtered.region.isin(selected_regions)]
    if query:
        match = filtered.get("symbol", pd.Series("",index=filtered.index)).str.contains(query,case=False,regex=False,na=False)
        match |= filtered.get("name", pd.Series("",index=filtered.index)).str.contains(query,case=False,regex=False,na=False)
        filtered = filtered[match]
    if only_valid:
        filtered = filtered[filtered.price_status.eq("VALID")]
    store = Store(PROJECT_ROOT)
    if data.get("public_mode"):
        class SessionShortlist:
            def get_shortlist(self):
                return st.session_state.get("public_shortlist", [])
            def set_shortlist(self,symbols):
                if len(symbols)>10:
                    raise ValueError("Massimo 10 strumenti")
                st.session_state["public_shortlist"] = list(symbols)
        store = SessionShortlist()
    try:
        shortlist = store.get_shortlist()
    except (OSError, ValueError, sqlite3.DatabaseError):
        shortlist = []
    if only_shortlist and "symbol" in filtered:
        filtered = filtered[filtered.symbol.isin(shortlist)]
    with st.sidebar.expander(f"Shortlist · {len(shortlist)}/10"):
        options = universe.get("symbol",pd.Series(dtype=str)).tolist()
        choice = st.multiselect("Strumenti", options, default=[s for s in shortlist if s in options], max_selections=10)
        if st.button("Salva shortlist", width="stretch"):
            try:
                store.set_shortlist(choice)
                st.rerun()
            except (OSError, ValueError, sqlite3.DatabaseError) as exc:
                st.error(str(exc))
    score, ret = HORIZONS[horizon]
    suffix = score.removeprefix("momentum_")
    # Preserve horizon-specific score delta used by the detailed research views.
    filtered["score_change"] = filtered.get(f"score_change_{suffix}")
    ranked = _ranked(data, score)
    if not ranked.empty and "symbol" in filtered:
        added = [c for c in ranked.columns if c not in filtered.columns or c=="opportunity_score"]
        filtered = filtered.drop(columns=["opportunity_score"],errors="ignore").merge(
            ranked[["symbol"]+[c for c in added if c!="symbol"]],on="symbol",how="left",validate="one_to_one")
    if view == "Mercati":
        scope = ranked
        if not ranked.empty:
            scope = ranked[ranked.symbol.isin(set(filtered.get("symbol",[])))].copy()
            scope = scope[scope.risk_category.isin(risk) & scope.signal_state.isin(states)]
            if early_only:
                scope = scope[scope.early_opportunity.eq(True)]
        compact_market(data, scope, _open_asset)
        return
    # Keep the existing detailed Overview reachable, without adding a fifth tab.
    research_views = [v for v in VIEWS if v != "eToro · Piano operativo"]
    if st.session_state.get("ops_research") not in research_views:
        st.session_state["ops_research"] = "Asset explorer"
    detail = st.selectbox("Approfondimenti", research_views, key="ops_research",
        format_func=lambda v: ("Fineco · archivio legacy" if v == "Fineco · Piano operativo"
                               else "Overview · ricerca completa" if v == "Overview" else v))
    if detail == "Overview":
        _overview(data, filtered, score, ret)
    elif detail == "Fineco · Piano operativo":
        st.warning("Workspace storico Fineco: non rappresenta il portafoglio Scalable Capital.")
        fineco_workspace(data)
    elif detail in ("Investment Committee","Druckenmiller · Macro","Livermore · Execution",
                    "Burry · Mispricing","Buffett · Quality","Jane Street · Expected Value"):
        render_engine_view(detail, data, filtered, suffix)
    elif detail == "Asset explorer":
        _explorer(data, filtered)
    elif detail == "Capital flows":
        _flows(filtered)
    elif detail == "Macro & relative value":
        _macro(data, filtered)
    elif detail == "Trading Desk monitor":
        _monitor(data)
    else:
        _quality(data, filtered)


def main() -> None:
    with methodology_footer():
        _render_page()


if __name__ == "__main__":
    main()
