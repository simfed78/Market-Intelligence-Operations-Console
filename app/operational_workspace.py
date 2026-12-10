"""Compact decision-first UI. No changes to ranking, risk policy or order execution."""
from __future__ import annotations

from datetime import datetime
import json
import math
import sqlite3
from zoneinfo import ZoneInfo
import pandas as pd
import streamlit as st

from src.intelligence.opportunities import top10
from src.intelligence.decision_cards import decision_summary
from src.intelligence.phase3_committee import ranked_decisions
from src.intelligence.historical_warehouse import store
from app.phase3_cockpit import _jane_street_lab, _decision_journal_lab
from app.etoro_workspace import etoro_workspace

SECTIONS = ["Mercati", "SPX intraday", "Portafogli", "Ricerca"]

def route_workspace(value):
    if value in SECTIONS:
        return value
    if value == "Overview":
        return "Mercati"
    if value in ("eToro · Piano operativo", "Fineco · Piano operativo"):
        return "Portafogli" if value.startswith("eToro") else "Ricerca"
    if value == "Jane Street · Expected Value":
        return "SPX intraday"
    return "Ricerca"

def number(value):
    try:
        x = float(value)
        return f"{x:,.2f}" if math.isfinite(x) else "—"
    except (ValueError, TypeError):
        return "—"

def compact_market(data, ranked, open_asset):
    macro = data.get("macro") or {}
    st.subheader("Contesto di mercato")
    st.write(f"**{macro.get('label') or 'Non disponibile'}** · {macro.get('status') or 'MISSING'}")
    with st.expander("Evidenza macro e fonti"):
        st.write(str(macro.get("reason") or "Contesto non qualificato."))
    st.subheader("Opportunità da monitorare")
    st.caption("Ranking tecnico, non rendimento atteso. Nessun ingresso autorizzato dalla sola graduatoria.")
    if ranked.empty:
        st.info("Nessuna opportunità disponibile.")
        return
    candidates = top10(ranked)
    if candidates.empty:
        st.info("Nessun candidato supera i filtri di qualità.")
        return
    decisions = {d["symbol"]: d for d in ranked_decisions(candidates, macro, limit=10)}
    count = st.radio("Mostra", [5, 10], horizontal=True, key="ops_count", label_visibility="collapsed")
    rows = candidates.head(count).to_dict("records")
    labels = {"WAIT":"ATTENDERE", "AVOID":"EVITARE", "NO TRADE":"NON OPERARE",
              "BUY NOW":"CONDIZIONI MODELLO SUPERATE"}
    table = []
    for row in rows:
        d = decisions.get(row["symbol"], {})
        table.append({"Strumento": row["symbol"],
                      "Azione": labels.get(d.get("action"), "NON OPERARE"),
                      "Prezzo": number(d.get("price")),
                      "Conferma >": number(d.get("entry_threshold")),
                      "Invalidazione <": number(d.get("invalidation")),
                      "Rischio": d.get("risk", {}).get("state", "MISSING")})
    st.dataframe(pd.DataFrame(table), hide_index=True, width="stretch")
    st.caption("Prezzi di fine seduta. Conferma e invalidazione sono riferimenti tecnici a 20 sedute, non ordini o stop. EV non validato.")
    with st.expander("Dettaglio opportunità · motivazione, grafici e fonti"):
        for row in candidates.head(count).to_dict("records"):
            symbol = row["symbol"]
            d = decisions.get(symbol, {})
            action = {"WAIT":"ATTENDERE", "AVOID":"EVITARE", "NO TRADE":"NON OPERARE",
                      "BUY NOW":"CONDIZIONI MODELLO SUPERATE"}.get(d.get("action"), "NON OPERARE")
            with st.container(border=True):
                left, right = st.columns([3, 2])
                left.markdown(f"**{symbol} · {row.get('name') or ''}**")
                right.markdown(f"**{action}**")
                st.caption(f"Chiusura {number(d.get('price'))} {row.get('currency') or ''} · seduta {row.get('observed_at') or '—'}")
                details = decision_summary(row)
                st.write("**Interessante perché:** " + str(row.get("rationale") or "Tesi non disponibile"))
                if d.get("entry_threshold") is not None or d.get("invalidation") is not None:
                    st.caption(f"Resistenza 20 sedute {number(d.get('entry_threshold'))} · supporto 20 sedute {number(d.get('invalidation'))} (non ordini/stop)")
                with st.expander("Conferme, blocchi e fonti"):
                    st.write("**Da considerare se:** " + details["confirmation"])
                    st.write("**Tesi da riesaminare se:** " + details["invalidation"])
                    st.write("Risk Officer: " + str(d.get("risk", {}).get("state", "MISSING")))
                    for reason in d.get("risk", {}).get("blockers", []):
                        st.caption(reason)
                    for engine, assessment in d.get("engines", {}).items():
                        st.caption(f"{engine} · {assessment['state']} · {assessment['thesis']}")
                    st.caption(f"Fonte: {row.get('source') or '—'} · acquisizione: {row.get('retrieved_at') or row.get('updated_at') or '—'}")
                st.button("Apri grafico e livelli", key=f"ops_asset_{symbol}", on_click=open_asset, args=(symbol,))
    early = ranked[ranked.early_opportunity.eq(True) & ranked.signal_state.ne("BLOCKED")]
    if not early.empty:
        with st.expander("Possibili rotazioni in anticipo"):
            cols = [c for c in ("symbol","name","rvol_20","rs_improvement","observed_at") if c in early]
            st.dataframe(early[cols].head(5), hide_index=True)
            st.caption("Segnali descrittivi di volume e forza relativa, non flussi netti o ingressi validati.")

def map_levels(records):
    """Use only the latest archive map, with quality and session metadata visible."""
    if not isinstance(records, list):
        raise ValueError("Atteso un array JSON di record warehouse.")
    with sqlite3.connect(":memory:") as db:
        store(db, records)
        rows = db.execute("""SELECT source,observed_at,available_at,acquired_at,quality,payload
                         FROM observations WHERE instrument='SPX' AND series='PREMARKET_MAP'
                         ORDER BY observed_at DESC, acquired_at DESC LIMIT 1""").fetchone()
    if not rows:
        raise ValueError("Nessuna mappa SPX presente nel file.")
    source, observed, available, acquired, quality, raw = rows
    payload = json.loads(raw)
    session = payload.get("session_date")
    if not isinstance(session, str):
        raise ValueError("Data della seduta mancante.")
    datetime.strptime(session, "%Y-%m-%d")
    values = []
    for level in payload.get("levels", []):
        if not isinstance(level, dict) or level.get("enabled") is not True:
            continue
        v = level.get("value")
        label = level.get("label")
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0 or not isinstance(label, str):
            continue
        values.append({"Livello":label,"SPX":v,"Gruppo":str(level.get("group") or "Altro")})
    return {"session":session,"source":source,"available":available,"acquired":acquired,"quality":quality,"levels":values}

def spx_scenarios(levels):
    """Conditional research hypotheses; no live signal or calibrated probability."""
    values = {}
    for row in levels:
        label = row["Livello"].upper()
        if label in ("DEM HIGH", "DEM LOW"):
            values.setdefault(label, set()).add(row["SPX"])
    if any(len(values.get(k, set())) != 1 for k in ("DEM HIGH", "DEM LOW")):
        return []
    hi, lo = next(iter(values["DEM HIGH"])), next(iter(values["DEM LOW"]))
    if hi <= lo:
        return []
    return [
        {"Setup":"Rejection high", "Direzione":"SHORT", "Conferma (ipot.)":f"5m torna sotto {hi:,.2f} dopo il breach", "Invalidazione":f"5m torna sopra {hi:,.2f}", "Riferimento target":f"Mid DEM {(hi+lo)/2:,.2f}"},
        {"Setup":"Rejection low", "Direzione":"LONG", "Conferma (ipot.)":f"5m torna sopra {lo:,.2f} dopo il breach", "Invalidazione":f"5m torna sotto {lo:,.2f}", "Riferimento target":f"Mid DEM {(hi+lo)/2:,.2f}"},
        {"Setup":"Breakout high", "Direzione":"LONG", "Conferma (ipot.)":f"5m chiude sopra {hi:,.2f}", "Invalidazione":f"5m rientra sotto {hi:,.2f}", "Riferimento target":"Non validato"},
        {"Setup":"Breakout low", "Direzione":"SHORT", "Conferma (ipot.)":f"5m chiude sotto {lo:,.2f}", "Invalidazione":f"5m rientra sopra {lo:,.2f}", "Riferimento target":"Non validato"},
    ]


def compact_spx():
    st.subheader("SPX · Mappa e decisione")
    st.caption("Stato: WAIT · nessun feed intraday collegato e nessun edge certificato.")
    upload = st.file_uploader("Carica snapshot della Pre-Market Map (JSON)",type=["json"],key="ops_spx_map",
                              help="File warehouse esportato dall'archivio privato; nessun dato broker.")
    if upload is None:
        st.info("Mappa non caricata. Nessun livello corrente verificato.")
    else:
        try:
            if upload.size > 5 * 1024 * 1024:
                raise ValueError("File oltre 5 MB.")
            m = map_levels(json.loads(upload.getvalue().decode("utf-8-sig")))
            today = datetime.now(ZoneInfo("America/New_York")).date().isoformat()
            st.caption(f"Seduta {m['session']} · {m['quality']} · fonte {m['source']} · acquisizione {m['acquired']}")
            if m["session"] != today or m["quality"] != "VALID" or not m["available"]:
                st.warning("Mappa storica o non certificata: consultazione soltanto, nessun segnale attuale validato.")
            frame = pd.DataFrame(m["levels"])
            if frame.empty:
                st.info("Nessun livello attivo disponibile.")
            else:
                focus = frame[frame["Gruppo"].isin(["Daily","0DTE","Full chain"])]
                higher = frame[~frame["Gruppo"].isin(["Daily","0DTE","Full chain"])]
                st.markdown("**Livelli della seduta · DEM, 0DTE e full chain**")
                if not focus.empty:
                    st.dataframe(focus, hide_index=True, column_config={"SPX":st.column_config.NumberColumn(format="%.2f")})
                else:
                    st.info("Livelli della seduta non disponibili.")
                if not focus["Livello"].str.contains("0DTE Call Wall",case=False,regex=False).any():
                    st.caption("0DTE Call Wall: non disponibile nello snapshot.")
                if not focus["Livello"].str.contains("0DTE Put Support",case=False,regex=False).any():
                    st.caption("0DTE Put Support: non disponibile nello snapshot.")
                with st.expander("Expected Moves W/M/Q/Y, collar JPM e altri livelli"):
                    if not higher.empty:
                        st.dataframe(higher, hide_index=True, column_config={"SPX":st.column_config.NumberColumn(format="%.2f")})
                    else:
                        st.info("Livelli superiori non disponibili.")
                st.caption("Livelli SPX, non quotazioni CFD/ES; verificare il basis sullo strumento negoziato.")
                plans = spx_scenarios(m["levels"])
                if plans:
                    st.markdown("**Scenari condizionati · non segnali di ingresso**")
                    st.dataframe(pd.DataFrame(plans), hide_index=True, width="stretch")
                    st.caption("Ipotesi 5 minuti da verificare; nessun monitoraggio live, stop eseguibile o probabilità calibrata. Su mappe non certificate o storiche gli scenari sono solo illustrativi.")
        except (ValueError, TypeError, KeyError, AttributeError, sqlite3.Error, OverflowError) as exc:
            st.error(f"Mappa rifiutata: {exc}")
    with st.expander("Valuta la scommessa · Expected Value", expanded=False):
        _jane_street_lab()
    with st.expander("Registra e rivedi la decisione"):
        _decision_journal_lab()

def compact_portfolios(data):
    broker = st.radio("Conto", ["eToro", "Scalable Capital"], horizontal=True, key="ops_broker")
    if broker == "eToro":
        etoro_workspace(data)
        return
    st.subheader("Scalable Capital · PAC")
    st.info("Nessun collegamento live a Scalable nella dashboard. I valori qui sotto sono inseriti manualmente e restano nella sessione.")
    a,b = st.columns(2)
    cash = a.number_input("Liquidità disponibile (€)",min_value=0.0,value=None,key="ops_scalable_cash")
    budget = b.number_input("Budget PAC confermato (€)",min_value=0.0,value=None,key="ops_scalable_budget")
    if cash is not None and budget is not None:
        st.metric("Massimo budget compatibile con la liquidità",f"€ {min(cash,budget):,.2f}")
        st.caption("Tetto aritmetico, non allocazione consigliata; riserva di emergenza e posizioni da verificare separatamente.")
    st.caption("Consulta Mercati per il contesto; nessun acquisto suggerito senza posizioni e strumenti negoziabili verificati.")
