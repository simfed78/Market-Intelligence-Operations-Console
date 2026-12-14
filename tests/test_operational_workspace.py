from datetime import datetime, timezone

import pytest
from app.operational_workspace import action_label, map_levels, map_readiness, route_workspace


def test_navigation_migration():
    assert route_workspace("Overview") == "Mercati"
    assert route_workspace("Jane Street · Expected Value") == "SPX intraday"
    assert route_workspace("eToro · Piano operativo") == "Portafogli"
    assert route_workspace("Fineco · Piano operativo") == "Ricerca"
    assert route_workspace("Asset explorer") == "Ricerca"


def test_map_preserves_source_and_quality_and_excludes_placeholders():
    record = {
        "source": "fixture",
        "instrument": "SPX",
        "series": "PREMARKET_MAP",
        "observed_at": "2026-01-02T00:00:00Z",
        "available_at": None,
        "acquired_at": "2026-01-02T10:00:00Z",
        "quality": "UNVERIFIED",
        "payload": {"session_date": "2026-01-02", "levels": [
            {"label":"DEM HIGH","group":"Daily","value":6000,"enabled":True},
            {"label":"Gamma Flip","group":"Full chain","value":5990,"enabled":False},
            {"label":"0DTE Call Wall","group":"0DTE","value":0,"enabled":True},
        ]},
    }
    result = map_levels([record])
    assert result["levels"] == [{"Livello":"DEM HIGH","SPX":6000,"Gruppo":"Daily"}]
    assert result["quality"] == "UNVERIFIED"
    assert result["available"] is None
    assert result["source"] == "fixture"
    assert result["session"] == "2026-01-02"


def test_missing_map_is_not_invented():
    with pytest.raises(ValueError):
        map_levels([])


def test_action_cannot_claim_model_clearance_without_risk_pass():
    assert action_label({"action": "BUY NOW", "risk": {"state": "BLOCK"}}) == "NON OPERARE"
    assert action_label({"action": "BUY NOW"}) == "NON OPERARE"
    assert action_label({"action": "WAIT", "risk": {"state": "BLOCK"}}) == "ATTENDERE"
    assert action_label({"action": "BUY NOW", "risk": {"state": "PASS"}}) == "CONDIZIONI MODELLO SUPERATE"
    assert action_label({}) == "NON OPERARE"


def test_map_readiness_never_promotes_historical_future_or_unverified_data():
    now = datetime(2026, 12, 11, 15, 0, tzinfo=timezone.utc)
    snapshot = {
        "session": "2026-12-11", "quality": "VALID",
        "available": "2026-12-11T13:00:00Z",
        "acquired": "2026-12-11T13:15:00Z",
    }
    assert map_readiness(snapshot, now=now) == "SESSION_REFERENCE"
    assert map_readiness({**snapshot, "session": "2026-12-10"}, now=now) == "HISTORICAL"
    assert map_readiness({**snapshot, "session": "2026-12-14"}, now=now) == "FUTURE"
    assert map_readiness({**snapshot, "acquired": "2026-12-11T16:00:00Z"}, now=now) == "FUTURE"
    assert map_readiness({**snapshot, "quality": "UNVERIFIED"}, now=now) == "UNQUALIFIED"
    assert map_readiness({**snapshot, "available": None}, now=now) == "UNQUALIFIED"
    assert map_readiness({**snapshot, "available": "2026-12-11T13:00:00"}, now=now) == "UNQUALIFIED"
    assert map_readiness({**snapshot, "available": "2026-12-11T13:30:00Z"}, now=now) == "UNQUALIFIED"


def test_map_readiness_weekend_never_claims_current_reference():
    now = datetime(2026, 12, 13, 16, 0, tzinfo=timezone.utc)
    snapshot = {
        "session": "2026-12-13", "quality": "VALID",
        "available": "2026-12-13T10:00:00Z",
        "acquired": "2026-12-13T10:15:00Z",
    }
    assert map_readiness(snapshot, now=now) == "HISTORICAL"
    with pytest.raises(ValueError):
        map_readiness(snapshot, now=datetime(2026, 12, 13, 16, 0))


def test_terminal_cards_escape_external_text_and_never_promote_blocked_risk():
    from app.operational_workspace import _kpi_card, _priority_card
    kpi = _kpi_card("<script>", "2/8", "<img>", "unexpected")
    assert "&lt;script&gt;" in kpi and "&lt;img&gt;" in kpi
    assert "<script>" not in kpi and 'class="td-kpi info"' in kpi
    card = _priority_card({"symbol": "<SPY>", "currency": "USD"},
                          {"action": "BUY NOW", "risk": {"state": "BLOCK"}})
    assert "&lt;SPY&gt;" in card and "NON OPERARE" in card
    assert "CONDIZIONI MODELLO SUPERATE" not in card
    assert "Conferma &gt; —" in card and "Invalidazione &lt; —" in card


def test_studio_chart_displays_only_bounded_actual_scores_and_escapes_labels():
    import pandas as pd
    from app.operational_workspace import _score_bars
    rows = pd.DataFrame([
        {"symbol":"<TEST>","technical_score":73.5,"asset_class":"Azioni"},
        {"symbol":"INVALID","technical_score":101,"asset_class":"Forex"},
        {"symbol":"MISSING","technical_score":float("nan"),"asset_class":"Azioni"},
    ])
    rendered = _score_bars(rows)
    assert "width:73.500%" in rendered and "&lt;TEST&gt;" in rendered
    assert "INVALID" not in rendered and "MISSING" not in rendered
    assert "Score qualificati non disponibili" in _score_bars(rows.iloc[0:0])
