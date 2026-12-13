import pytest
from app.operational_workspace import map_levels, route_workspace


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
