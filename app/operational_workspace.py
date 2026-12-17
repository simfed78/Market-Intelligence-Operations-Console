"""Compact decision-first UI. No changes to ranking, risk policy or order execution."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from html import escape
import math
import sqlite3
from zoneinfo import ZoneInfo
import pandas as pd
import streamlit as st
from app.methodology import methodology_note

from src.intelligence.opportunities import top10
from src.intelligence.decision_cards import decision_summary
from src.intelligence.phase3_committee import ranked_decisions
from src.intelligence.macro_drivers import macro_drivers
from src.intelligence.historical_warehouse import store
from src.intelligence.spx_map_feed import load_automatic, report_map
from app.phase3_cockpit import _jane_street_lab, _decision_journal_lab
from app.etoro_workspace import etoro_workspace

SECTIONS = ["Mercati", "SPX intraday", "Portafogli", "Ricerca"]

def route_workspace(value):
    if value in SECTIONS:
        return value
    if value == "Overview":
        return "Mercati"
    if value == "eToro · Piano operativo":
        return "Portafogli"
    if value == "Jane Street · Expected Value":
        return "SPX intraday"
    return "Ricerca"

def number(value):
    try:
        x = float(value)
        return f"{x:,.2f}" if math.isfinite(x) else "—"
    except (ValueError, TypeError):
        return "—"

ACTION_LABELS = {
    "WAIT": "ATTENDERE", "AVOID": "EVITARE", "NO TRADE": "NON OPERARE",
    "BUY NOW": "CONDIZIONI MODELLO SUPERATE",
}


def action_label(decision):
    """Research labels only; an inconsistent or missing risk gate fails closed."""
    action = decision.get("action")
    if action == "BUY NOW" and (decision.get("risk") or {}).get("state") != "PASS":
        return "NON OPERARE"
    return ACTION_LABELS.get(action, "NON OPERARE")


def _kpi_card(label, value, note, tone="info"):
    tone = tone if tone in {"good", "warn", "info"} else "info"
    return (f'<div class="td-kpi {tone}"><div class="td-kpi-label">{escape(str(label))}</div>'
            f'<div class="td-kpi-value">{escape(str(value))}</div>'
            f'<div class="td-kpi-note">{escape(str(note))}</div></div>')


def _score_bars(candidates):
    """Chart actual technical scores on a fixed 0–100 scale, not returns."""
    colors = {"Azioni":"#ac8aff","Obbligazioni":"#55d8bb",
              "Commodities":"#efbd75","Forex":"#68b8f5"}
    rows = []
    for row in candidates.head(6).to_dict("records"):
        try:
            score = float(row.get("technical_score"))
        except (ValueError,TypeError):
            continue
        if not math.isfinite(score) or not 0 <= score <= 100:
            continue
        color = colors.get(row.get("asset_class"), "#b7a9cf")
        symbol = escape(str(row.get("symbol") or "—"))
        rows.append(f'<div class="td-score-row"><span>{symbol}</span>'
                    f'<div class="td-score-track"><div style="width:{score:.3f}%;background:{color}"></div></div>'
                    f'<span class="td-score-number">{score:.1f}</span></div>')
    return "".join(rows) or '<div class="td-empty">Score qualificati non disponibili</div>'


def _market_kpis(data, evidence, candidates):
    metrics = data.get("metrics")
    count = len(metrics) if isinstance(metrics, pd.DataFrame) else 0
    valid = (int(metrics["price_status"].eq("VALID").sum())
             if count and "price_status" in metrics.columns else 0)
    macro = data.get("macro") or {}
    label = escape(str(macro.get("label") or "Non disponibile"))
    status = escape(str(macro.get("status") or "MISSING"))
    coverage = valid / count * 100 if count else 0
    return (
        '<div class="td-market-surface"><section class="td-market-lead">'
        '<div class="td-eyebrow">MARKET COVERAGE</div>'
        f'<div class="td-lead-number">{valid if count else "—"}<span> / {count if count else "—"}</span></div>'
        '<div class="td-lead-label">Prezzi qualificati</div>'
        f'<div class="td-coverage-track"><div style="width:{coverage:.3f}%"></div></div>'
        '<div class="td-regime"><div class="td-eyebrow">REGIME USA</div>'
        f'<div class="td-regime-name">{label}</div><span class="td-context-status">{status}</span></div>'
        '</section><section class="td-market-chart"><div class="td-chart-heading">'
        '<div><div class="td-eyebrow">MARKET LEADERS</div><div class="td-chart-title">Forza tecnica</div></div>'
        '<span class="td-chart-scale">0 — 100</span></div>'
        + _score_bars(candidates) +
        '<div class="td-market-mini">'
        f'<div><span>Macro fresco</span><strong>{int(evidence["numeric"])}/{int(evidence["total"])}</strong></div>'
        f'<div><span>Candidati nel ranking</span><strong>{len(candidates)}</strong></div>'
        '</div></section></div>'
    )


def _priority_card(row, decision):
    risk = (decision.get("risk") or {}).get("state", "MISSING")
    label = action_label(decision)
    tone = "blocked" if risk != "PASS" else "clear" if decision.get("action") == "BUY NOW" else ""
    return (f'<div class="td-priority"><div class="td-priority-top"><div class="ticker">{escape(str(row["symbol"]))}</div>'
            f'<span class="td-priority-asset">{escape(str(row.get("asset_class") or ""))}</span></div>'
            f'<div class="td-priority-price">{escape(number(decision.get("price")))} '
            f'<span>{escape(str(row.get("currency") or ""))}</span></div>'
            f'<div class="status {tone}">{escape(label)} · Risk Officer: {escape(str(risk))}</div>'
            f'<div class="levels"><div>Conferma &gt; {escape(number(decision.get("entry_threshold")))}</div>'
            f'<div>Invalidazione &lt; {escape(number(decision.get("invalidation")))}</div></div></div>')


def compact_market(data, ranked, open_asset):
    macro = data.get("macro") or {}
    st.subheader("Contesto di mercato")
    evidence = macro_drivers(macro)
    candidates = top10(ranked) if not ranked.empty else ranked
    st.markdown(_market_kpis(data, evidence, candidates), unsafe_allow_html=True)
    st.caption(f"Macro: {evidence['numeric']}/{evidence['total']} valori freschi · "
               f"{evidence['metadata_only']} solo metadati · "
               f"{evidence['stale']} obsoleti · {evidence['missing']} mancanti.")
    with st.expander("Evidenza macro e fonti"):
        st.write(str(macro.get("reason") or "Contesto non qualificato."))
        for item in evidence["drivers"]:
            value = (f"{number(item['value'])} {item['unit']}"
                     if item["state"] == "OBSERVED" else "—")
            st.write(f"**{item['name']}**: {value} · {item['state']}")
            st.caption(f"Osservato: {item['observed_at'] or '—'} · "
                       f"Fonte: {item['attribution'] or item['source'] or '—'}")
            if item.get("source_url"):
                st.markdown(f"[Serie ufficiale]({item['source_url']})")
        methodology_note("Contesto descrittivo: nessuna autorizzazione di ingresso.")
    st.subheader("Opportunità da monitorare")
    methodology_note("Ranking tecnico, non rendimento atteso. Nessun ingresso autorizzato dalla sola graduatoria.")
    if ranked.empty:
        st.info("Nessuna opportunità disponibile.")
        return
    if candidates.empty:
        st.info("Nessun candidato supera i filtri di qualità.")
        return
    decisions = {d["symbol"]: d for d in ranked_decisions(candidates, macro, limit=10)}
    st.markdown("**Tre priorità di ricerca · non ordini**")
    priority_rows = candidates.head(3).to_dict("records")
    with st.container(key="td_priorities"):
        for col, row in zip(st.columns(len(priority_rows)), priority_rows):
            with col:
                st.markdown(_priority_card(row, decisions.get(row["symbol"], {})),
                            unsafe_allow_html=True)
    count = st.radio("Mostra", [5, 10], index=0, horizontal=True,
                     key="ops_count", label_visibility="collapsed")
    rows = candidates.head(count).to_dict("records")
    table = []
    for row in rows:
        d = decisions.get(row["symbol"], {})
        table.append({"Strumento": row["symbol"],
                      "Azione": action_label(d),
                      "Prezzo": number(d.get("price")),
                      "Conferma >": number(d.get("entry_threshold")),
                      "Invalidazione <": number(d.get("invalidation")),
                      "Rischio": d.get("risk", {}).get("state", "MISSING")})
    st.dataframe(pd.DataFrame(table), hide_index=True, width="stretch")
    methodology_note("Prezzi di fine seduta. Conferma e invalidazione sono riferimenti tecnici a 20 sedute, non ordini o stop. EV non validato.")
    with st.expander("Dettaglio opportunità · motivazione, grafici e fonti"):
        for row in candidates.head(count).to_dict("records"):
            symbol = row["symbol"]
            d = decisions.get(symbol, {})
            action = action_label(d)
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
                    st.write("Risk Officer: " + str((d.get("risk") or {}).get("state", "MISSING")))
                    methodology_note("Target, rapporto rendimento/rischio ed EV non disponibili "
                               "senza un setup validato. Nessuna dimensione operativa proposta.")
                    for reason in d.get("risk", {}).get("blockers", []):
                        st.caption(reason)
                    for engine, assessment in d.get("engines", {}).items():
                        st.caption(f"{engine} · {assessment['state']} · {assessment['thesis']}")
                    st.caption(f"Fonte: {row.get('source') or '—'} · acquisizione: {row.get('retrieved_at') or row.get('updated_at') or '—'}")
                st.button("Apri grafico e livelli", key=f"ops_asset_{symbol}", on_click=open_asset, args=(symbol,))
    early = (ranked[ranked.early_opportunity.eq(True) & ranked.signal_state.ne("BLOCKED")]
             if {"early_opportunity", "signal_state"}.issubset(ranked.columns)
             else ranked.iloc[0:0])
    if not early.empty:
        with st.expander("Possibili rotazioni in anticipo"):
            cols = [c for c in ("symbol","name","rvol_20","rs_improvement","observed_at") if c in early]
            st.dataframe(early[cols].head(5), hide_index=True)
            methodology_note("Segnali descrittivi di volume e forza relativa, non flussi netti o ingressi validati.")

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
        entry = {"Livello":label,"SPX":v,"Gruppo":str(level.get("group") or "Altro")}
        if isinstance(level.get("source"),str):
            entry["Fonte"] = level["source"]
        values.append(entry)
    return {"session":session,"source":source,"available":available,"acquired":acquired,"quality":quality,"levels":values}

def map_readiness(snapshot, *, now=None):
    """Classify archive visibility, never market-open status or trade permission."""
    now = now or datetime.now(timezone.utc)
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise ValueError("Evaluation time must have a timezone")
    try:
        session = datetime.strptime(snapshot["session"], "%Y-%m-%d").date()
        acquired = datetime.fromisoformat(snapshot["acquired"].replace("Z", "+00:00"))
        if acquired.utcoffset() is None:
            return "UNQUALIFIED"
        today = now.astimezone(ZoneInfo("America/New_York")).date()
        if session > today or acquired > now:
            return "FUTURE"
        available = snapshot.get("available")
        if available:
            available = datetime.fromisoformat(available.replace("Z", "+00:00"))
            if available.utcoffset() is None or available > acquired:
                return "UNQUALIFIED"
            if available > now:
                return "FUTURE"
        if snapshot.get("quality") != "VALID" or not available:
            return "UNQUALIFIED"
        if session != today or today.weekday() >= 5:
            return "HISTORICAL"
        return "SESSION_REFERENCE"
    except (KeyError, ValueError, TypeError, AttributeError):
        return "UNQUALIFIED"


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


@st.cache_data(ttl=300, show_spinner=False)
def _automatic_snapshot():
    return load_automatic()


@st.cache_data(ttl=300, show_spinner=False)
def _encrypted_snapshot():
    # Cache only ciphertext, never decrypted data or unlock keys.
    from src.intelligence.spx_private_feed import fetch_encrypted
    return fetch_encrypted()


def _lock_spx():
    st.session_state.pop("ops_spx_unlock",None)
    st.session_state.pop("ops_spx_private_last",None)
    st.session_state.pop("ops_spx_unlock_fingerprint",None)


def _personal_map(unlock):
    if not unlock:
        st.session_state.pop("ops_spx_private_last",None)
        st.session_state.pop("ops_spx_unlock_fingerprint",None)
        return None,None
    import hashlib
    fingerprint=hashlib.sha256(unlock.strip().encode()).hexdigest()
    if st.session_state.get("ops_spx_unlock_fingerprint")!=fingerprint:
        st.session_state.pop("ops_spx_private_last",None)
        st.session_state["ops_spx_unlock_fingerprint"]=fingerprint
    from src.intelligence.spx_private_feed import decrypt_report
    encrypted=_encrypted_snapshot()
    if encrypted is None:
        previous=st.session_state.get("ops_spx_private_last")
        return previous,("Ultima mappa personale in sessione · feed non disponibile" if previous else None)
    candidate=decrypt_report(encrypted,unlock)
    previous=st.session_state.get("ops_spx_private_last")
    key=lambda item:(item["session"],datetime.fromisoformat(item["acquired"].replace("Z","+00:00")))
    if previous is None or key(candidate)>=key(previous):
        st.session_state["ops_spx_private_last"]=candidate
    return st.session_state["ops_spx_private_last"],"Sincronizzazione automatica personale · feed cifrato"


def _decode_snapshot(document):
    if isinstance(document, list):
        return map_levels(document)
    return report_map(document)



def render_private_archive():
    """Aggregate only; no automatic upload of market data or persistent cloud cache."""
    import os
    import platform
    import json
    from pathlib import Path
    from src.intelligence.spx_archive_insights import validate
    st.markdown("**Contesto operativo · archivio cash SPX**")
    st.warning("ATTENDERE · Nessuna probabilità o ingresso certificati. Verifica quotazione live e mappa della seduta.")
    local = None
    if platform.system()=="Darwin" and os.getenv("TRADING_DESK_PUBLIC")!="1":
        local=Path(os.getenv("TRADING_DESK_SPX_INSIGHTS_FILE",
            str(Path.home()/"Documents"/"TRADING DESK"/"data"/"cache"/"spx_archive_insights.json"))).expanduser()
    upload = st.file_uploader("Carica riepilogo privato Studio 4C (JSON, solo statistiche)",
        type=["json"],key="ops_spx_insights",help="Non caricare warehouse, CSV, dati broker o credenziali. Il riepilogo caricato viene elaborato dal runtime Streamlit della sessione; usa il Mac se non vuoi trasmettere il file.")
    try:
        if upload is not None:
            raw=upload.getvalue()
        elif local is not None and local.is_file():
            with local.open("rb") as f:
                raw=f.read(100001)
        else:
            st.info("Riepilogo non caricato: scarica il JSON aggregato dalla Library. Nessuna statistica simulata.")
            return
        if len(raw)>100000:
            raise ValueError("File troppo grande")
        doc=validate(json.loads(raw.decode("utf-8-sig")))
        if not doc["cohorts"]:
            st.info("Nessuna seduta completa nel riepilogo.")
            return
        choices=doc["cohorts"]
        index=st.selectbox("Serie nativa",range(len(choices)),format_func=lambda i:
            f"{choices[i]['interval_minutes']}m · {choices[i]['source']} · {choices[i]['complete_sessions']} sedute",key="ops_spx_insights_cohort")
        c=choices[index]; m=c["metrics"]; n=c["complete_sessions"]
        st.caption(f"{c['first_session']} — {c['last_session']} · {c['bars']} barre · {c['pit_bars']} con disponibilità documentata · non live")
        a,b,d=st.columns(3)
        a.metric("Sedute complete",n)
        b.metric("Range seduta mediano",f"{m['median_session_range']:.1f} pt")
        d.metric("Range 30m mediano",f"{m['median_opening_range_30m']:.1f} pt")
        st.markdown("**Cosa osservare durante la seduta**")
        st.write("Dopo le 10:00 NY, delimita massimo e minimo dei primi 30 minuti. Una rottura non basta a dimostrare un vantaggio: attendi conferma o rifiuto del livello, verifica DEM e gamma della stessa seduta.")
        st.write(f"Nel campione, {m['or_both_sides']}/{n} sedute hanno superato entrambi i lati del range iniziale; solo lato alto {m['or_up_only']}/{n}, solo lato basso {m['or_down_only']}/{n}, nessuno {m['or_neither']}/{n}. Frequenze descrittive, non probabilità previsionali.")
        with st.expander("Dimensioni candele e qualità"):
            st.write(f"Corpo mediano {m['median_bar_body']:.2f} pt · coda superiore {m['median_upper_wick']:.2f} · inferiore {m['median_lower_wick']:.2f}.")
            st.caption("Range e code non sono livelli di stop/target. Frequenze native alternative sullo stesso periodo non sono campioni indipendenti. Nessuna validazione out-of-sample; nessun edge certificato.")
    except (ValueError,TypeError,KeyError,AttributeError,OSError,UnicodeError,OverflowError) as exc:
        st.error(f"Riepilogo rifiutato: {exc}")


@st.fragment(run_every="5m")
def compact_spx():
    st.subheader("SPX · Mappa e decisione")
    render_private_archive()
    if st.button("Aggiorna mappa SPX", key="ops_spx_reload"):
        _automatic_snapshot.clear()
        _encrypted_snapshot.clear()
    with st.expander("Mappa personale · anche UNVERIFIED", expanded=not bool(st.session_state.get("ops_spx_unlock"))):
        unlock=st.text_input("Codice personale SPX",type="password",key="ops_spx_unlock",
                             help="Sblocca il feed cifrato per questa sessione; non è una credenziale broker.")
        st.button("Blocca mappa personale",key="ops_spx_lock",on_click=_lock_spx)
        methodology_note("I dati non verificati restano visibili con fonte e data. Nessun segnale certificato.")
    with st.expander("Caricamento manuale alternativo"):
        upload = st.file_uploader("Carica snapshot della Pre-Market Map (JSON)",type=["json"],key="ops_spx_map",
                                  help="Report o export warehouse; mai credenziali o dati broker.")
    m, origin = None, None
    try:
        if upload is not None:
            if upload.size > 5 * 1024 * 1024:
                raise ValueError("File oltre 5 MB.")
            m = _decode_snapshot(json.loads(upload.getvalue().decode("utf-8-sig")))
            origin = "Importazione manuale"
        else:
            try:
                m, origin = _personal_map(unlock)
            except ImportError:
                st.warning("Feed cifrato indisponibile. Verificare cryptography.")
                m, origin = None, None
            except ValueError:
                st.warning("Mappa personale non sbloccata: verifica il codice o aggiorna il feed.")
            auto = _automatic_snapshot() if m is None else {}
            if auto.get("origin") in {"LOCAL","PUBLIC"}:
                candidate = auto.get("map") or map_levels(auto["records"])
                if map_readiness(candidate) != "FUTURE" and candidate.get("levels"):
                    previous = st.session_state.get("ops_spx_last_auto")
                    # Never replace a newer snapshot with an older one on a transient failure.
                    # Compare parsed UTC timestamps, not lexical offsets.
                    if not previous or (candidate["session"], datetime.fromisoformat(candidate["acquired"].replace("Z","+00:00"))) >= (
                            previous["session"], datetime.fromisoformat(previous["acquired"].replace("Z","+00:00"))):
                        st.session_state["ops_spx_last_auto"] = candidate
                        st.session_state["ops_spx_last_origin"] = auto["origin"]
                    m = st.session_state["ops_spx_last_auto"]
                    origin = "Sincronizzazione automatica " + st.session_state["ops_spx_last_origin"]
            if m is None and st.session_state.get("ops_spx_last_auto"):
                m = st.session_state["ops_spx_last_auto"]
                origin = "Ultimo snapshot automatico in sessione · aggiornamento non riuscito"
    except (ValueError,TypeError,KeyError,AttributeError,sqlite3.Error,OverflowError) as exc:
        st.error(f"Mappa rifiutata: {exc}")
        if upload is None and st.session_state.get("ops_spx_last_auto"):
            m = st.session_state["ops_spx_last_auto"]
            origin = "Ultimo snapshot automatico in sessione · aggiornamento non riuscito"
    if m is None:
        st.info("Nessuna mappa disponibile in chiaro. Sblocca il feed personale oppure usa l'importazione manuale.")
    else:
        try:
            st.caption(origin)
            readiness = map_readiness(m)
            st.caption(f"Seduta {m['session']} · {m['quality']} · {readiness} · "
                       f"fonte {m['source']} · acquisizione {m['acquired']} · "
                       f"disponibile da {m['available'] or '—'}")
            if readiness == "FUTURE":
                raise ValueError("Snapshot futuro rispetto all'ora di valutazione.")
            if readiness != "SESSION_REFERENCE":
                st.warning("Mappa storica o non certificata: consultazione soltanto, nessun segnale attuale validato.")
            else:
                st.caption("Riferimento della stessa data USA; apertura della borsa e prezzo live non verificati.")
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
                if m.get("context"):
                    with st.expander("Volatilità e gamma exposure · unità e date originali",expanded=True):
                        st.dataframe(pd.DataFrame(m["context"]),hide_index=True)
                methodology_note("Livelli SPX, non quotazioni CFD/ES; verificare il basis sullo strumento negoziato.")
                plans = spx_scenarios(m["levels"])
                if plans:
                    with st.expander("Scenari condizionati · non segnali di ingresso",
                                     expanded=readiness == "SESSION_REFERENCE"):
                        st.dataframe(pd.DataFrame(plans), hide_index=True, width="stretch")
                        methodology_note("Ipotesi 5 minuti da verificare; nessun monitoraggio live, stop eseguibile "
                                   "o probabilità calibrata. Su mappe non certificate o storiche gli scenari "
                                   "sono solo illustrativi.")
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
    st.subheader("Scalable Capital · Trading e deposito")
    st.info("Nessun collegamento live a Scalable nella dashboard. I valori qui sotto sono inseriti manualmente e restano nella sessione.")
    a,b = st.columns(2)
    cash = a.number_input("Liquidità Trading (€)",min_value=0.0,value=None,key="ops_scalable_cash")
    budget = b.number_input("Budget PAC confermato (€)",min_value=0.0,value=None,key="ops_scalable_budget")
    st.number_input("Deposito non vincolato (€) · escluso dal PAC", min_value=0.0, value=None, key="ops_scalable_deposit")
    if cash is not None and budget is not None:
        st.metric("Massimo budget compatibile con la liquidità",f"€ {min(cash,budget):,.2f}")
        methodology_note("Tetto aritmetico, non allocazione consigliata; riserva di emergenza e posizioni da verificare separatamente.")
    methodology_note("Consulta Mercati per il contesto; nessun acquisto suggerito senza posizioni e strumenti negoziabili verificati.")
