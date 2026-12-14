"""Phase 3 decision cockpit layered onto the existing Streamlit research terminal.

No brokerage access or account data are loaded here. All unverified execution
conditions fail closed in the Committee policy.
"""
from __future__ import annotations

import json
import pandas as pd
import streamlit as st
from app.methodology import methodology_note

from src.intelligence.phase3_committee import ranked_decisions, evaluate
from src.intelligence.jane_street import binary_scenario
from src.intelligence.spx_edge_library import SETUPS, FIELDS, parse_events, evaluate_library
from src.intelligence.decision_journal import pretrade_record, posttrade_record
from app.jane_street_archive import render_archive

ENGINE_VIEWS = {
    "Investment Committee": None,
    "Druckenmiller · Macro": "Druckenmiller",
    "Livermore · Execution": "Livermore",
    "Burry · Mispricing": "Burry",
    "Buffett · Quality": "Buffett",
    "Jane Street · Expected Value": "Jane Street",
}


def _candidates(data, filtered, horizon):
    opportunities = (data.get("opportunities") or {}).get(horizon)
    if not isinstance(opportunities, pd.DataFrame) or opportunities.empty:
        return pd.DataFrame()
    frame = opportunities[opportunities.symbol.isin(set(filtered.get("symbol", [])))].copy()
    return frame[frame.get("rank", pd.Series(index=frame.index, dtype=float)).notna()]


def _portfolio_note():
    methodology_note(
        "Portfolio impact: DATA UNAVAILABLE in the public Committee. "
        "Scalable and eToro remain separate, session-private workflows; "
        "an account snapshot is not inferred from prices, and no orders are sent."
    )


def _engine_summary(item, key):
    state = item["state"]
    st.markdown(f"**{key}: {state}** — {item['thesis']}")
    for fact in item.get("evidence", ()):
        st.caption("Evidence: " + str(fact))
    if item.get("missing"):
        st.caption("Missing: " + "; ".join(item["missing"]))
    st.caption("Confidence: " + item["confidence"])


def _decision_card(item, idx):
    with st.container(border=True):
        ticker = item.get("symbol") or "UNKNOWN"
        st.markdown(f"**{idx}. {ticker} — {item['action']}**")
        st.caption(f"{item.get('name') or 'Name unavailable'} · horizon {item.get('horizon') or 'unknown'}")
        st.write(f"Attractiveness: technical within-class rank {item.get('technical_rank') or '—'}; "
                 f"readiness: {item['readiness']}. Not a forecast of returns.")
        tech = item["engines"]["Livermore"]
        st.write(tech["thesis"])
        if item.get("price") is not None:
            st.caption(f"Observed price {item['price']:.2f} (provider quote currency).")
        if item.get("entry_threshold") is not None:
            st.caption(f"Prior-20-session resistance {item['entry_threshold']:.2f}: "
                       "research confirmation only, NOT an approved entry.")
        if item.get("invalidation") is not None:
            st.caption(f"Prior-20-session support {item['invalidation']:.2f}: "
                       "structure invalidation, NOT a broker stop.")
        st.caption(f"Position sizing: {'DATA UNAVAILABLE' if item['position_size'] is None else str(item['position_size'])}. "
                   f"Risk Officer: {item['risk']['state']}. Confidence: {item['confidence']}.")
        st.caption("Source: " + str(item.get("source") or "MISSING") + " · Observed: "
                   + str(item.get("observed_at") or "MISSING") + " · Acquired: "
                   + str(item.get("retrieved_at") or "MISSING"))
        with st.expander("Engine assessments, risk gates and portfolio effects"):
            for key, value in item["engines"].items():
                _engine_summary(value, key)
            for blocker in item["risk"]["blockers"]:
                st.caption("RISK BLOCK: " + blocker)
            st.write("Portfolio: " + item["portfolio_impact"])
            st.caption(item["policy"])


def render_cockpit(data, filtered, horizon):
    """Overview first: max 3 researched decisions, no unqualified BUY flags."""
    candidates = _candidates(data, filtered, horizon)
    selections = ranked_decisions(candidates, data.get("macro"), limit=3)
    macro = data.get("macro") or {}
    st.markdown("### PHASE 3 — INVESTMENT DECISION COCKPIT")
    st.caption(f"Regime: {macro.get('label') or 'DATA UNAVAILABLE'} · macro evidence: "
               f"{macro.get('status') or 'MISSING'} · no synthetic probabilities")
    comparable = candidates.get("rank_change", pd.Series(dtype=float)).dropna()
    if comparable.empty:
        st.caption("What changed: DATA UNAVAILABLE — no comparable previous ranking/model coverage.")
    else:
        st.caption(f"What changed: {len(comparable)} comparable rank observations. "
                   "See individual rank deltas below; no inference about market cause.")
    if not selections:
        st.warning("NO TRADE — no qualified shortlisted instruments. Check acquisition and data-quality gates.")
    else:
        columns = st.columns(min(3, len(selections)))
        for i, (column, decision) in enumerate(zip(columns, selections), start=1):
            with column:
                _decision_card(decision, i)
    methodology_note("Acting now vs waiting: entries are blocked until independently validated "
               "strategy, market data, risk, broker suitability and portfolio checks pass. "
               "The ranking is attractiveness research, not entry readiness.")
    _portfolio_note()


def _jane_street_lab():
    st.subheader("Expected value laboratory")
    st.caption("Hypothetical inputs only. No validated probability, position sizing or trade signal.")
    p = st.slider("Assumed success probability (%)", 0, 100, 42, key="js_p")
    lo = st.slider("Lower probability scenario (%)", 0, 100, 30, key="js_lo")
    hi = st.slider("Upper probability scenario (%)", 0, 100, 55, key="js_hi")
    reward = st.number_input("Gross winning payoff (points or currency)", min_value=0.01, value=20.0, key="js_w")
    loss = st.number_input("Gross losing payoff (same units)", min_value=0.01, value=10.0, key="js_l")
    costs = st.number_input("Round-trip costs (same units)", min_value=0.0, value=0.8, key="js_c")
    try:
        result = binary_scenario(p / 100, reward, loss, costs, lo / 100, hi / 100)
    except (ValueError, OverflowError) as exc:
        st.error(str(exc))
        return
    a, b, c = st.columns(3)
    a.metric("Net EV", f"{result['expected_value']:+.2f}")
    b.metric("Break-even probability", f"{result['break_even_probability']:.1%}")
    c.metric("Reward / risk", f"{result['reward_risk']:.2f}")
    st.write(f"EV sensitivity range: {result['ev_low']:+.2f} to {result['ev_high']:+.2f}")
    methodology_note("The range is a user-defined sensitivity scenario, not a statistical confidence interval. "
               "Actual losses may exceed the assumed loss. The Risk Officer remains independent.")


def _spx_edge_lab():
    st.subheader("SPX Statistical Edge Library")
    st.caption("Upload independently labelled events; session only. No live signal. Input provenance is not certified by the parser.")
    st.dataframe(pd.DataFrame([{"setup": k, "name": v} for k, v in SETUPS.items()]), hide_index=True)
    st.download_button("Download empty CSV template", ",".join(FIELDS) + "\n",
                       file_name="spx_edge_events.csv", mime="text/csv")
    file = st.file_uploader("Historical event CSV", type=["csv"], key="js_edge_file")
    cutoff = st.text_input("Predeclared holdout start (ISO 8601 with timezone)",
                           value="", placeholder="2026-07-01T00:00:00Z", key="js_cutoff")
    stress = st.number_input("Additional execution cost (R per event)", min_value=0.0,
                             value=0.10, step=0.05, key="js_cost_stress")
    if file is None or not cutoff:
        st.info("DATA UNAVAILABLE — historical events and fixed cutoff required.")
        return
    try:
        if file.size > 10 * 1024 * 1024:
            raise ValueError("CSV exceeds 10 MB limit")
        results = evaluate_library(parse_events(file.getvalue().decode("utf-8-sig")), cutoff, stress)
    except (ValueError, UnicodeError, OverflowError) as exc:
        st.error(str(exc))
        return
    if not results:
        st.warning("No events to evaluate.")
        return
    rows = []
    for r in results:
        a, b = r["train"], r["holdout"]
        rows.append({"Setup": r["setup"], "Instrument": r["instrument"], "Rules": r["rules_version"],
                     "Regime": r["regime"], "Train n": a["n"], "Holdout n": b["n"],
                     "Train EV (R)": a["net_ev_r"], "Holdout EV (R)": b["net_ev_r"],
                     "Stressed EV (R)": r["holdout_stress"]["net_ev_r"],
                     "Holdout win rate": b["win_rate"], "Brier baseline": r["brier_baseline"],
                     "Drawdown (R)": b.get("max_drawdown_r"), "Overlaps": r["overlap_excluded"],
                     "Purged": r["boundary_purged"], "State": r["state"]})
    st.dataframe(pd.DataFrame(rows), hide_index=True)
    methodology_note("Fixed holdout, descriptive metrics only. Do not select or tune setups on the holdout; no approval follows from a positive EV or sample count.")


def _decision_journal_lab():
    st.subheader("Decision Quality Journal")
    st.caption("Use the local dashboard for private trades. Records remain in this session unless you download them; the hash is not a trusted timestamp or immutable storage.")
    with st.form("js_pretrade"):
        instrument = st.text_input("Instrument", value="SPX500")
        setup = st.selectbox("Setup", list(SETUPS))
        horizon = st.text_input("Time horizon / exit deadline")
        direction = st.selectbox("Direction", ["LONG", "SHORT"])
        a, b, c = st.columns(3)
        entry = a.number_input("Entry", min_value=0.01, value=6000.0)
        stop = b.number_input("Stop", min_value=0.01, value=5990.0)
        target = c.number_input("Target", min_value=0.01, value=6020.0)
        costs = st.number_input("Round-trip costs (points)", min_value=0.0, value=1.0)
        p = st.slider("Assumed probability (%)", 0, 100, 42)
        lo = st.slider("Lower assumption (%)", 0, 100, 30)
        hi = st.slider("Upper assumption (%)", 0, 100, 55)
        source = st.text_input("Probability provenance (include uncertainty)")
        evidence = st.text_area("Ex-ante evidence and thesis")
        invalidation = st.text_area("Invalidation, risk limit and planned response")
        submitted = st.form_submit_button("Freeze hypothetical pre-trade record")
    if submitted:
        try:
            record = pretrade_record(instrument, setup, horizon, direction, entry, stop, target,
                                     costs, p/100, lo/100, hi/100, evidence, source, invalidation)
            st.session_state["js_pre_record"] = record
            st.session_state.pop("js_post_record", None)
        except (ValueError, TypeError, OverflowError) as exc:
            st.error(str(exc))
    pre = st.session_state.get("js_pre_record")
    if pre is None:
        return
    st.write(f"Saved in session: {pre['instrument']} · {pre['direction']} · {pre['created_at']}")
    st.caption(f"Expected value (hypothetical): {pre['scenario']['expected_value']:+.2f} points · ID {pre['decision_id'][:12]}")
    st.download_button("Download pre-trade JSON", json.dumps(pre, indent=2), file_name="decision_pre.json", mime="application/json")
    with st.form("js_posttrade"):
        actual_entry = st.number_input("Actual entry", min_value=0.01, value=float(pre["entry"]))
        actual_exit = st.number_input("Actual exit", min_value=0.01, value=float(pre["stop"]))
        actual_cost = st.number_input("Actual total costs (points)", min_value=0.0, value=float(pre["cost_points"]))
        adherence = st.selectbox("Process adherence", ["UNKNOWN", "FOLLOWED_PLAN", "DEVIATED"])
        notes = st.text_area("Review evidence: what was known at entry, what changed, execution deviations")
        reviewed = st.form_submit_button("Record separate post-trade review")
    if reviewed:
        try:
            st.session_state["js_post_record"] = posttrade_record(pre, actual_entry, actual_exit, actual_cost, adherence, notes)
        except (ValueError, TypeError, OverflowError) as exc:
            st.error(str(exc))
    post = st.session_state.get("js_post_record")
    if post:
        st.write(f"Outcome: {post['realized_outcome']} · {post['net_r']:+.2f}R · Process: {post['process_adherence']}")
        methodology_note("A loss is not evidence of a bad decision; plan adherence is not proof of positive EV. Decision quality remains unvalidated.")
        st.download_button("Download post-trade JSON", json.dumps(post, indent=2), file_name="decision_post.json", mime="application/json")


def render_engine_view(view, data, filtered, horizon):
    """Persistent research-terminal views, deliberately not a second standalone app."""
    st.markdown(f"### {view}")
    if view == "Jane Street · Expected Value":
        ev, edge, archive, journal = st.tabs(["Expected Value", "Statistical Edge", "Historical Archive & Volatility", "Decision Journal"])
        with ev:
            _jane_street_lab()
        with edge:
            _spx_edge_lab()
        with archive:
            render_archive()
        with journal:
            _decision_journal_lab()
    candidates = _candidates(data, filtered, horizon)
    items = ranked_decisions(candidates, data.get("macro"), limit=10)
    if not items:
        st.warning("DATA UNAVAILABLE — no qualified instruments in the selected scope.")
        return
    engine_key = ENGINE_VIEWS.get(view)
    if engine_key == "Druckenmiller":
        macro = data.get("macro") or {}
        st.write(macro.get("reason") or "Macro observations unavailable.")
        methodology_note("Historical release vintages unavailable; not a point-in-time macro backtest.")
    methodology_note("Every assessment lists evidence, missing inputs and confidence. "
               "ABSTAIN is not a neutral score; research is not a portfolio order.")
    for decision in items:
        label = f"{decision.get('symbol') or 'UNKNOWN'} · {decision['action']} · {decision['readiness']}"
        with st.expander(label):
            if engine_key:
                _engine_summary(decision["engines"][engine_key], engine_key)
            else:
                for engine, result in decision["engines"].items():
                    _engine_summary(result, engine)
                st.write("Committee: " + decision["action"])
                st.write("Risk Officer: " + decision["risk"]["state"])
                for blocker in decision["risk"]["blockers"]:
                    st.caption("RISK BLOCK: " + blocker)
                st.caption("Portfolio: " + decision["portfolio_impact"])
                st.caption("Model: " + decision["model_version"] + " · ID " + decision["id"])
    _portfolio_note()
