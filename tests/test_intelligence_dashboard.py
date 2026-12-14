"""UI acceptance tests use explicitly synthetic fixtures, never real signals."""
from copy import deepcopy
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest
from app import intelligence_dashboard as ui
from app import fineco_workspace as fineco_ui
from app import etoro_workspace as etoro_ui
from src.intelligence.etoro_planner import parse_private_snapshot
from src.intelligence.opportunities import rank_opportunities,HORIZONS

class MemoryStore:
    shortlist=[]
    def __init__(self,root):pass
    def get_shortlist(self):return MemoryStore.shortlist.copy()
    def set_shortlist(self,symbols):
        if len(symbols)>10:raise ValueError('Max10')
        MemoryStore.shortlist=list(symbols)

@pytest.fixture
def dashboard_model():
    assets=[];metrics=[];histories={}
    dates=pd.bdate_range(end='2026-11-06',periods=300)
    history=pd.DataFrame(dict(date=dates,close=range(100,400),adj_close=range(100,400),high=range(101,401),low=range(99,399),volume=range(1000,1300)))
    for symbol,ac,level in [('SPY','Azioni',65),('QQQ','Azioni',70),('IWM','Azioni',75),('IEF','Obbligazioni',65),('TLT','Obbligazioni',70),('LQD','Obbligazioni',75),('FAKE','Azioni',99),('NONE','Forex',50)]:
        status='SYNTHETIC' if symbol=='FAKE' else 'MISSING' if symbol=='NONE' else 'VALID'
        asset=dict(symbol=symbol,name=symbol+' declared fixture',asset_class=ac,region='USA',kind='ETF',currency='USD',benchmark='SPY',exposure_note='Declared fixture')
        assets.append(asset)
        metrics.append(dict(**asset,price_status=status,volume_status=status,source='Declared fixture',source_url='https://example.test/fixture',observed_at='2026-11-06',available_at='2026-11-07T08:00:00Z',retrieved_at='2026-11-07T08:00:00Z',price=123.45,
            ret_21=.02,ret_63=.06,ret_126=.08,ret_252=.1,drawdown_sample=-.01,momentum_1m=level,momentum_3m=level+2,momentum_6m=level+3,momentum_12m=level+4,timing_score=100,risk_score=30,rvol_5=1.1,rvol_20=1.2,rvol_60=1.3,
            volume_z60=0.1,obv_change20=1.,cmf20=.1,opportunity_score=None,data_confidence=status,ranking_eligible=status!='MISSING',early_opportunity=False,volume_signal='Volume nella norma',reason='Declared fixture only',
            score_change_1m=1.,score_change_3m=2.,score_change_6m=2.5,score_change_12m=3.))
        histories[symbol]=history.copy()
    f=pd.DataFrame(metrics)
    return dict(universe=pd.DataFrame(assets),metrics=f,histories=histories,opportunities={h:rank_opportunities(f,h) for h in HORIZONS},public_mode=False,
        macro=dict(status='MISSING',label='Non disponibile',reason='Declared missing source',observations=pd.DataFrame()),core=dict(mode='RESEARCH_ONLY',phase1_gate='OPEN',phase2_gate='BLOCKED',market_performance_computed=False,demo=dict(mode='DEMO_READ_ONLY')),latest_run=dict(run_at='2026-11-07T08:00:00Z'),errors=[])


def launch(monkeypatch,model,*,cards=False):
    ui._load.clear();MemoryStore.shortlist=[]
    monkeypatch.setattr(ui,'load_dashboard',lambda root:deepcopy(model))
    monkeypatch.setattr(ui,'Store',MemoryStore)
    monkeypatch.setattr(fineco_ui,'_published_research',lambda:None)
    monkeypatch.setattr(etoro_ui,'_read_private_upload',lambda:None)
    monkeypatch.setattr(etoro_ui,'_published_research',lambda:None)
    from app import operational_workspace as ops
    monkeypatch.setattr(ops, '_automatic_snapshot', lambda: {'origin':'MISSING'})
    app=AppTest.from_string('from app.intelligence_dashboard import main\nmain()',default_timeout=25)
    app.session_state['top_opportunities_compact']=cards
    return app.run()


def check(app):assert not app.exception,[e.message for e in app.exception]


def navigate(app, section, detail=None):
    app.radio(key="ops_section").set_value(section).run()
    check(app)
    if detail is not None:
        app.selectbox(key="ops_research").set_value(detail).run()
        check(app)
    return app


def cards(app):
    return [b for b in app.button if b.label == "Apri grafico e livelli"]


def test_homepage_order_top10_factors_and_all_views(monkeypatch,dashboard_model):
    from src.intelligence.opportunities import top10
    app=launch(monkeypatch,dashboard_model);check(app)
    assert app.radio(key="ops_section").options == ["Mercati","SPX intraday","Portafogli","Ricerca"]
    assert [h.value for h in app.subheader][:2] == ["Contesto di mercato","Opportunità da monitorare"]
    assert len(cards(app))==5
    app.radio(key="ops_count").set_value(10).run();check(app)
    for h in ["1 mese","6 mesi","12 mesi","3 mesi"]:
        next(r for r in app.radio if r.label=="Orizzonte").set_value(h).run();check(app)
        expected=top10(dashboard_model["opportunities"][ui.HORIZONS[h][0].removeprefix("momentum_")])
        assert expected.opportunity_score.is_monotonic_decreasing
        assert "FAKE" not in expected.symbol.tolist()
        assert expected.signal_state.eq("RESEARCH CANDIDATE").all()
        assert expected.rank_change.isna().all()
        assert expected[["macro_alignment","relative_value_score","capital_flow_score"]].isna().all().all()
        assert [b.key for b in cards(app)]==["ops_asset_"+s for s in expected.symbol]
    for section in ["SPX intraday","Portafogli","Ricerca"]:
        navigate(app,section)
    for view in ui.VIEWS:
        if view not in ("Overview","eToro · Piano operativo"):
            navigate(app,"Ricerca",view)
            if view=="Asset explorer":assert len(app.get("plotly_chart"))==2
            if view=="Data quality":assert "source_url" in app.dataframe[0].value


def test_filters_empty_asset_region_risk_and_early(monkeypatch,dashboard_model):
    app=launch(monkeypatch,dashboard_model)
    next(x for x in app.multiselect if x.label=="Asset class").set_value(["Azioni"]).run();check(app)
    assert {b.key for b in cards(app)}=={"ops_asset_SPY","ops_asset_QQQ","ops_asset_IWM"}
    next(x for x in app.multiselect if x.label=="Volatilità storica").set_value(["Alto"]).run();check(app)
    assert not cards(app)
    next(x for x in app.multiselect if x.label=="Asset class").set_value([]).run();check(app)
    for view in ("Asset explorer","Capital flows","Macro & relative value","Data quality"):
        navigate(app,"Ricerca",view)


def test_top10_detail_navigation_and_shortlist(monkeypatch,dashboard_model):
    app=launch(monkeypatch,dashboard_model)
    expected=cards(app)[0].key.removeprefix("ops_asset_")
    cards(app)[0].click().run();check(app)
    assert app.radio(key="ops_section").value=="Ricerca"
    assert app.selectbox(key="ops_research").value=="Asset explorer"
    assert next(x for x in app.selectbox if x.label=="Asset").value==expected
    assert any("Tesi di ricerca" in h.value for h in app.subheader)
    next(x for x in app.multiselect if x.label=="Strumenti").set_value(["SPY","IEF"]).run()
    next(b for b in app.button if b.label=="Salva shortlist").click().run();check(app)
    assert set(MemoryStore.shortlist)=={"SPY","IEF"}
    next(x for x in app.checkbox if x.label=="Solo shortlist").check().run();check(app)
    assert set(next(x for x in app.selectbox if x.label=="Asset").options)=={"SPY · SPY declared fixture","IEF · IEF declared fixture"}


def test_missing_sources_and_public_core_independent(monkeypatch,dashboard_model):
    model=deepcopy(dashboard_model);model["metrics"]=pd.DataFrame();model["opportunities"]={};model["histories"]={};model["core"]={};model["latest_run"]=None
    app=launch(monkeypatch,model);check(app)
    assert not cards(app)
    for section in ["SPX intraday","Portafogli","Ricerca"]:
        navigate(app,section)
    navigate(app,"Ricerca","Data quality")
    assert app.dataframe[0].value.price_status.eq("MISSING").all()


def test_public_shortlists_are_session_private(monkeypatch,dashboard_model):
    model=deepcopy(dashboard_model);model["public_mode"]=True
    app=launch(monkeypatch,model)
    next(m for m in app.multiselect if m.label=="Strumenti").set_value(["SPY"]).run()
    next(b for b in app.button if b.label=="Salva shortlist").click().run();check(app)
    assert app.session_state["public_shortlist"]==["SPY"]
    assert MemoryStore.shortlist==[]
    other=launch(monkeypatch,model);check(other)
    assert next(m for m in other.multiselect if m.label=="Strumenti").value==[]


def test_hosted_cold_start_shows_progress_not_false_outage(monkeypatch,dashboard_model):
    model=deepcopy(dashboard_model);model["public_mode"]=True;model["latest_run"]=None
    calls=[]
    def start(root,**kwargs):
        calls.append(root);return {"status":"RUNNING","completed":44,"total":153}
    monkeypatch.setattr(ui,"start_public_refresh",start)
    monkeypatch.setattr(ui,"public_status",lambda root:{"status":"RUNNING","completed":44,"total":153})
    app=launch(monkeypatch,model);check(app)
    assert len(calls)==1 and not app.warning
    assert app.get("progress") and not MemoryStore.shortlist


def test_mobile_compact_cards_put_action_near_ticker(monkeypatch,dashboard_model):
    app=launch(monkeypatch,dashboard_model);check(app)
    assert not app.metric
    assert len(cards(app))==5
    assert any(any(s in w.value for s in ("ATTENDERE","NON OPERARE","EVITARE")) for w in app.markdown)
    cards(app)[0].click().run();check(app)
    assert app.radio(key="ops_section").value=="Ricerca"


def test_fineco_workspace_default_is_private_and_no_unfunded_orders(monkeypatch,dashboard_model):
    app=launch(monkeypatch,dashboard_model)
    navigate(app,"Ricerca","Fineco · Piano operativo")
    actions=app.dataframe[0].value
    assert set(actions["ETF/ETC"])=={"VALL","PRAB","SGLN"}
    assert actions["EUR massimo"].eq(0).all()
    assert all(actions["Azione"]=="ATTENDERE")
    assert not any("612.56" in str(m.value) for m in app.markdown)
    assert any("Budget investibile non confermato" in w.value for w in app.warning)
    assert any("Commodities" in m.value for m in app.markdown)


def test_scalable_primary_navigation_and_release_are_visible(monkeypatch,dashboard_model):
    app=launch(monkeypatch,dashboard_model);check(app)
    assert any(ui.APP_RELEASE in x.value for x in app.caption)
    navigate(app,"Portafogli")
    app.radio(key="ops_broker").set_value("Scalable Capital").run();check(app)
    assert not app.metric
    assert any("Nessun collegamento live" in x.value for x in app.info)
    app.number_input(key="ops_scalable_cash").set_value(100).run()
    app.number_input(key="ops_scalable_budget").set_value(200).run();check(app)
    assert "100.00" in app.metric[0].value
    assert not any("Invia ordine" in b.label for b in app.button)


def test_etoro_navigation_and_empty_state_never_invents_balance(monkeypatch,dashboard_model):
    app=launch(monkeypatch,dashboard_model);check(app)
    assert any(ui.APP_RELEASE in x.value for x in app.caption)
    navigate(app,"Portafogli")
    assert app.radio(key="ops_broker").value=="eToro"
    assert any("Nessun dato del conto" in x.value for x in app.info)
    assert not app.metric
    assert not app.get("plotly_chart")


def test_etoro_uploaded_fixture_has_two_real_charts_and_no_trade_buttons(monkeypatch,dashboard_model):
    from datetime import datetime,timezone
    test_now=datetime.now(timezone.utc).isoformat()
    fixture={
        "schema_version":"etoro-private-snapshot.v1","account":"real","currency":"USD",
        "as_of":test_now,
        "totals":{"equity":6000,"available_cash":60,"used_margin":3000,
                  "unrealized_pnl":-1000},
        "holdings":[
            {"symbol":"SPX500","value":200,"exposure":-6000,"pnl":-1000,
             "leverage":20,"position_count":1},
            {"symbol":"BOND","value":2000,"exposure":2000,"pnl":-20,
             "leverage":1,"position_count":10},
        ],
        "positions":[{"position_id":1,"symbol":"SPX500","direction":"short",
                      "units":1,"current_rate":6000,"leverage":20,
                      "pnl":-1000,"stop_loss":6600}],
        "pending_orders_count":0,
    }
    original=etoro_ui._read_private_upload
    monkeypatch.setattr(etoro_ui,'_read_private_upload',
                        lambda:parse_private_snapshot(fixture))
    app=launch(monkeypatch,dashboard_model)
    # launch deliberately resets upload to None; explicitly set patched fixture
    monkeypatch.setattr(etoro_ui,'_read_private_upload',
                        lambda:parse_private_snapshot(fixture))
    navigate(app, "Portafogli")
    assert len(app.get("plotly_chart"))==2
    assert any("Short SPX500" in x.label for x in app.metric)
    assert not any("Invia ordine" in x.label for x in app.button)
    slider=next(x for x in app.slider if "riduzione" in x.label)
    slider.set_value(70).run();check(app)
    assert len(app.get("plotly_chart"))==2


def test_decision_cards_explain_data_gaps_and_preserve_ranking(monkeypatch,dashboard_model):
    from src.intelligence.opportunities import top10
    app=launch(monkeypatch,dashboard_model);check(app)
    messages=" ".join(x.value for x in app.markdown)+" ".join(x.value for x in app.caption)
    assert "Interessante perché" in messages and "Da considerare se" in messages
    assert "Tesi da riesaminare se" in messages and "Fonte:" in messages
    assert "MISSING" in messages and "FAKE" not in messages
    expected=top10(dashboard_model["opportunities"]["3m"])
    assert cards(app)[0].key=="ops_asset_"+expected.iloc[0].symbol


def test_compact_market_macro_coverage_and_three_research_priorities(monkeypatch, dashboard_model):
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    observed = (now - timedelta(days=2)).date().isoformat()
    recent = (now - timedelta(hours=1)).isoformat()
    old = (now - timedelta(days=40)).date().isoformat()
    dashboard_model["macro"] = {
        "status": "DEGRADED", "label": "Declared synthetic context",
        "reason": "Fixture only; not a current market observation",
        "observations": pd.DataFrame([
            {"series": "CPIAUCSL", "value": 300.0, "observed_at": observed,
             "retrieved_at": recent, "status": "DEGRADED", "source": "Fixture"},
            {"series": "INDPRO", "value": 100.0, "observed_at": observed,
             "retrieved_at": recent, "status": "DEGRADED", "source": "Fixture"},
            {"series": "BAMLC0A0CM", "value": None, "observed_at": observed,
             "retrieved_at": recent, "status": "ARCHIVED_METADATA", "source": "Fixture"},
            {"series": "DGS10", "value": 4.0, "observed_at": old,
             "retrieved_at": recent, "status": "DEGRADED", "source": "Fixture"},
        ]),
    }
    app = launch(monkeypatch, dashboard_model)
    check(app)
    captions = " ".join(x.value for x in app.caption)
    assert "Macro: 2/8 valori freschi" in captions
    assert "1 solo metadati" in captions and "1 obsoleti" in captions and "4 mancanti" in captions
    assert any("Tre priorità di ricerca" in x.value for x in app.markdown)
    summaries = [x for x in app.markdown if "Risk Officer:" in x.value and " · " in x.value]
    assert len(summaries) == 3
    assert len(cards(app)) == 5


def test_full_legacy_overview_remains_in_research(monkeypatch, dashboard_model):
    app = launch(monkeypatch, dashboard_model)
    navigate(app, "Ricerca", "Overview")
    assert app.selectbox(key="ops_research").value == "Overview"


def test_spx_auto_snapshot_and_last_good_session(monkeypatch, dashboard_model):
    from app import operational_workspace as ops
    from datetime import datetime, timedelta, timezone
    from zoneinfo import ZoneInfo
    now = datetime.now(timezone.utc)
    acquired = (now - timedelta(minutes=5)).isoformat()
    session = (now.astimezone(ZoneInfo("America/New_York")).date()
               - timedelta(days=1)).isoformat()
    snapshot = {"session":session, "source":"Synthetic test", "available":None,
                "acquired":acquired, "quality":"UNVERIFIED",
                "levels":[{"Livello":"DEM HIGH","SPX":6000,"Gruppo":"Daily"},
                          {"Livello":"DEM LOW","SPX":5800,"Gruppo":"Daily"}]}
    app = launch(monkeypatch, dashboard_model)
    monkeypatch.setattr(ops,"_automatic_snapshot",lambda:{"origin":"LOCAL","map":snapshot})
    navigate(app,"SPX intraday")
    assert any("Sincronizzazione automatica LOCAL" in x.value for x in app.caption)
    assert app.session_state["ops_spx_last_auto"] == snapshot
    monkeypatch.setattr(ops,"_automatic_snapshot",lambda:{"origin":"MISSING"})
    app.run();check(app)
    assert any("Ultimo snapshot automatico in sessione" in x.value for x in app.caption)
    assert any("Mappa storica o non certificata" in x.value for x in app.warning)


def test_methodology_footer_is_single_collapsed_and_preserves_risk(monkeypatch, dashboard_model):
    app = launch(monkeypatch, dashboard_model)
    check(app)
    def footer():
        nodes = [node for node in app.get("expander") if node.label == "Note metodologiche e limiti"]
        assert len(nodes) == 1
        assert nodes[0].proto.expanded is False
        return nodes[0]
    footer()
    assert any("Ranking tecnico, non rendimento atteso" in item.value for item in app.caption)
    assert any("Risk Officer:" in item.value for item in app.markdown)
    for section in ("SPX intraday", "Portafogli", "Ricerca", "Mercati"):
        navigate(app, section)
        footer()
    assert any("RESEARCH_ONLY" in item.value for item in app.caption)
