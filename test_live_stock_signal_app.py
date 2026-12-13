from __future__ import annotations

import importlib
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from scripts.build_dashboard_snapshots import build_dashboard_snapshot, build_breadth_snapshot, run


def _write_pair(tmp_path, *, generated_at=None, schema_version=1, mismatch=False):
    generated_at = generated_at or datetime.now(timezone.utc).isoformat()
    fresh_until = (datetime.fromisoformat(generated_at) + timedelta(hours=1)).isoformat()
    dashboard = {
        "schema_version": schema_version,
        "provenance": {"builder_name": "scripts.build_dashboard_snapshots", "builder_schema_version": 1, "market_data_provider": "yfinance/Yahoo Finance", "price_adjustment": "unadjusted", "intervals": {}},
        "generation_id": "generation-a",
        "generated_at": generated_at,
        "market_status": {"phase_code": "B"},
        "quality": {"valid_count": 500, "fresh_until": fresh_until, "session_status": "open"},
        "buy_targets": [],
    }
    breadth = {
        "schema_version": schema_version,
        "provenance": {"builder_name": "scripts.build_dashboard_snapshots", "builder_schema_version": 1, "market_data_provider": "yfinance/Yahoo Finance", "price_adjustment": "unadjusted", "intervals": {}},
        "generation_id": "generation-b" if mismatch else "generation-a",
        "generated_at": generated_at,
        "quality": {"valid_count": 500, "fresh_until": fresh_until, "session_status": "open"},
        "records": [],
        "latest_transition": None,
    }
    (tmp_path / "dashboard_snapshot.json").write_text(json.dumps(dashboard))
    (tmp_path / "breadth_15m.json").write_text(json.dumps(breadth))
    return dashboard, breadth


def _import_app(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    sys.modules.pop("live_stock_signal_app", None)
    return importlib.import_module("live_stock_signal_app")


def test_display_routes_use_snapshots_without_market_dependencies(tmp_path, monkeypatch):
    dashboard, breadth = _write_pair(tmp_path)
    # A display-only import must work even when market libraries are unavailable.
    monkeypatch.setitem(sys.modules, "yfinance", None)
    monkeypatch.setitem(sys.modules, "pandas", None)
    monkeypatch.setitem(sys.modules, "numpy", None)
    app_module = _import_app(monkeypatch, tmp_path)

    assert {route.path for route in app_module.app.router.routes} == {
        "/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc",
        "/", "/breadth", "/api/signals", "/api/breadth",
    }
    assert type(app_module.app.router.lifespan_context).__name__ == "_DefaultLifespan"

    with TestClient(app_module.app) as client:
        assert client.get("/").status_code == 200
        assert client.get("/breadth").status_code == 200
        signal_response = client.get("/api/signals")
        breadth_response = client.get("/api/breadth")

    assert signal_response.status_code == 200
    assert signal_response.json() | {"stale": False} == dashboard | {"stale": False, "data_as_of": None}
    assert breadth_response.status_code == 200
    assert breadth_response.json() | {"stale": False} == breadth | {"stale": False, "data_as_of": None}


def test_stale_snapshot_remains_available(tmp_path, monkeypatch):
    generated_at = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
    _write_pair(tmp_path, generated_at=generated_at)
    app_module = _import_app(monkeypatch, tmp_path)

    response = TestClient(app_module.app).get("/api/signals")

    assert response.status_code == 200
    assert response.json()["stale"] is True
    assert response.json()["generated_at"] == generated_at


def test_future_generated_at_is_unavailable(tmp_path, monkeypatch):
    generated_at = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    _write_pair(tmp_path, generated_at=generated_at)
    app_module = _import_app(monkeypatch, tmp_path)

    response = TestClient(app_module.app).get("/api/signals")

    assert response.status_code == 503
    assert "future" in response.json()["error"].lower()


def test_incompatible_schema_is_unavailable_but_html_renders(tmp_path, monkeypatch):
    _write_pair(tmp_path, schema_version=99)
    app_module = _import_app(monkeypatch, tmp_path)
    client = TestClient(app_module.app)

    response = client.get("/api/signals")

    assert response.status_code == 503
    assert response.json()["available"] is False
    assert "schema" in response.json()["error"].lower()
    assert client.get("/").status_code == 200
    assert client.get("/breadth").status_code == 200


def test_schema_version_requires_exact_integer_type(tmp_path, monkeypatch):
    for schema_version in (True, 1.0):
        case_dir = tmp_path / repr(schema_version)
        case_dir.mkdir()
        _write_pair(case_dir, schema_version=schema_version)
        app_module = _import_app(monkeypatch, case_dir)

        response = TestClient(app_module.app).get("/api/signals")

        assert response.status_code == 503
        assert "schema" in response.json()["error"].lower()


def test_generation_mismatch_makes_both_apis_unavailable(tmp_path, monkeypatch):
    _write_pair(tmp_path, mismatch=True)
    app_module = _import_app(monkeypatch, tmp_path)
    client = TestClient(app_module.app)

    for route in ("/api/signals", "/api/breadth"):
        response = client.get(route)
        assert response.status_code == 503
        assert response.json()["available"] is False
        assert "generation" in response.json()["error"].lower()


def test_invalid_nested_dashboard_fields_are_unavailable(tmp_path, monkeypatch):
    _write_pair(tmp_path)
    path = tmp_path / "dashboard_snapshot.json"
    payload = json.loads(path.read_text())
    payload["buy_targets"] = [{"symbol": 123, "universe": "sp500", "rank": 1, "target_weight_pct": 60}]
    path.write_text(json.dumps(payload))
    app_module = _import_app(monkeypatch, tmp_path)

    response = TestClient(app_module.app).get("/api/signals")

    assert response.status_code == 503
    assert "symbol" in response.json()["error"]


def test_strategy_buy_target_requires_sleeve_weights(tmp_path, monkeypatch):
    _write_pair(tmp_path)
    path = tmp_path / "dashboard_snapshot.json"
    payload = json.loads(path.read_text())
    payload["strategy"] = {
        "strategy_id": "mvs_dipadv10_pool15_v1",
        "selection_mode": "regular_long",
        "gross_exposure_pct": 112.5,
        "reference_account_usd": 100000,
    }
    payload["buy_targets"] = [{
        "symbol": "AAPL", "universe": "nasdaq100", "rank": 1,
        "target_weight_pct": 30.0, "liquidity_leg_weight_pct": 18.75,
    }]
    path.write_text(json.dumps(payload))
    app_module = _import_app(monkeypatch, tmp_path)

    response = TestClient(app_module.app).get("/api/signals")

    assert response.status_code == 503
    assert "trend_leg_weight_pct" in response.json()["error"]


def test_strategy_gross_exposure_must_equal_target_sum(tmp_path, monkeypatch):
    _write_pair(tmp_path)
    path = tmp_path / "dashboard_snapshot.json"
    payload = json.loads(path.read_text())
    payload["strategy"] = {
        "strategy_id": "mvs_dipadv10_pool15_v1", "selection_mode": "regular_long",
        "gross_exposure_pct": 112.5, "reference_account_usd": 100000,
    }
    payload["buy_targets"] = [{
        "symbol": "AAPL", "universe": "nasdaq100", "rank": 1,
        "target_weight_pct": 30.0, "liquidity_leg_weight_pct": 18.75,
        "trend_leg_weight_pct": 11.25,
    }]
    path.write_text(json.dumps(payload))
    app_module = _import_app(monkeypatch, tmp_path)

    response = TestClient(app_module.app).get("/api/signals")

    assert response.status_code == 503
    assert "gross_exposure_pct" in response.json()["error"]


def test_invalid_breadth_record_is_unavailable(tmp_path, monkeypatch):
    _write_pair(tmp_path)
    path = tmp_path / "breadth_15m.json"
    payload = json.loads(path.read_text())
    payload["records"] = [{"t": 123, "s": "high"}]
    path.write_text(json.dumps(payload))
    app_module = _import_app(monkeypatch, tmp_path)

    response = TestClient(app_module.app).get("/api/breadth")

    assert response.status_code == 503
    assert "record" in response.json()["error"]


def test_naive_breadth_timestamp_is_unavailable(tmp_path, monkeypatch):
    _write_pair(tmp_path)
    path = tmp_path / "breadth_15m.json"
    payload = json.loads(path.read_text())
    payload["records"] = [{"t": "2026-07-11T15:00:00", "s": 40, "bd": 20}]
    path.write_text(json.dumps(payload))
    app_module = _import_app(monkeypatch, tmp_path)

    response = TestClient(app_module.app).get("/api/breadth")

    assert response.status_code == 503
    assert "timezone" in response.json()["error"].lower()


def test_non_finite_json_is_unavailable(tmp_path, monkeypatch):
    _write_pair(tmp_path)
    path = tmp_path / "breadth_15m.json"
    path.write_text(path.read_text().replace('"records": []', '"records": [{"t":"now","s":NaN}]'))
    app_module = _import_app(monkeypatch, tmp_path)

    response = TestClient(app_module.app).get("/api/breadth")

    assert response.status_code == 503
    assert "finite" in response.json()["error"].lower()


def test_malicious_target_is_rejected(tmp_path, monkeypatch):
    _write_pair(tmp_path)
    path = tmp_path / "dashboard_snapshot.json"
    payload = json.loads(path.read_text())
    payload["buy_targets"] = [{
        "symbol": "<img src=x onerror=alert(1)>", "universe": "sp500",
        "rank": 1, "target_weight_pct": 60,
    }]
    path.write_text(json.dumps(payload))
    app_module = _import_app(monkeypatch, tmp_path)

    assert TestClient(app_module.app).get("/api/signals").status_code == 503


def test_web_module_has_no_live_market_or_network_code():
    source = (Path(__file__).parent / "live_stock_signal_app.py").read_text()
    for forbidden in ("yfinance", "requests", "pandas", "numpy", "threading", "socket", "compute_signals", "compute_breadth"):
        assert forbidden not in source


def test_actual_builder_payload_is_served_and_homepage_consumes_buy_targets(tmp_path, monkeypatch):
    now = datetime.now(timezone.utc)
    quality = {
        "fresh_until": (now + timedelta(hours=1)).isoformat(),
        "session_status": "open",
    }
    dashboard = build_dashboard_snapshot(
        {"sp500": [{"symbol": "AAPL", "rank": 1}]},
        generated_at=now, market_status={}, quality=quality,
    )
    breadth = build_breadth_snapshot([], generated_at=now, quality=quality)
    dashboard["generation_id"] = breadth["generation_id"] = "integration"
    (tmp_path / "dashboard_snapshot.json").write_text(json.dumps(dashboard))
    (tmp_path / "breadth_15m.json").write_text(json.dumps(breadth))
    app_module = _import_app(monkeypatch, tmp_path)
    client = TestClient(app_module.app)

    assert client.get("/api/signals").status_code == 200
    html = client.get("/").text
    assert "data.buy_targets" in html
    assert "data.nasdaq100" not in html
    assert "data.sp500" not in html
    assert "innerHTML" not in html
    assert "textContent" in html


def test_homepage_is_action_first_professional_decision_dashboard(tmp_path, monkeypatch):
    _write_pair(tmp_path)
    app_module = _import_app(monkeypatch, tmp_path)

    html = TestClient(app_module.app).get("/").text

    # Stable action/freshness and four-indicator contracts.
    for element_id in (
        "currentAction", "marketPhase", "freshnessBadge", "dataTimestamp",
        "strongValue", "breakdownValue", "ntssValue", "momentumValue",
        "buyTargetBody", "buyTargetMessage", "shortRadar", "qualityDisclosure",
    ):
        assert f'id="{element_id}"' in html

    # One combined, semantic account-level MVS portfolio table.
    assert '<table id="buyTargetTable"' in html
    headings = (
        "排名", "标的", "流动性腿", "趋势/Dip腿", "账户权重", "计划金额", "整股数量",
        "最新价", "EMA200 距离", "ADV 排名", "复核日",
    )
    assert [html.index(f">{heading}</th>") for heading in headings] == sorted(
        html.index(f">{heading}</th>") for heading in headings
    )
    assert "NASDAQ 100 / QQQ" not in html
    assert "S&amp;P 500 / SPY" not in html

    # Snapshot data is rendered through safe DOM APIs, never string HTML.
    assert "data.buy_targets" in html
    assert "document.createElement" in html
    assert ".textContent" in html
    assert "innerHTML" not in html
    assert "localeCompare" in html
    assert "overflow-x: auto" in html
    assert "@media (max-width:640px)" in html
    assert "nth-child(3)" in html and "nth-child(5)" in html
    assert "display:none" in html
    assert "setText(\"targetCount\",\"0 个\")" in html
    assert "setText(\"dataTimestamp\",\"数据时间 —\")" in html
    assert "universe_source" in html
    assert "universe_warning" in html
    assert "候选不足" in html
    assert "const PHASES" not in html
    assert "status.phase" in html and "status.label" in html and "status.action" in html
    assert 'status.signal==="short"' in html
    assert 'status.signal==="short_watch"' in html
    assert "status.short_type" in html
    assert 'phase==="G"||phase==="H"' not in html
    assert 'ntss!==null&&ntss<0' not in html
    assert 'breakdown!==null&&breakdown>=35' not in html
    assert 'setText("shortRadarTitle","正在加载市场风险")' in html
    assert 'setText("qualityDisclosure","正在检查覆盖率与新鲜度。")' in html
    assert '<main id="dashboard"' in html
    assert 'aria-live="polite"' in html
    assert 'role="status"' in html
    assert 'setAttribute("role","alert")' in html
    assert 'setDashboardBusy(true)' in html
    assert 'setDashboardBusy(false)' in html


def test_homepage_has_account_sizing_and_strategy_breakdown(tmp_path, monkeypatch):
    _write_pair(tmp_path)
    app_module = _import_app(monkeypatch, tmp_path)

    html = TestClient(app_module.app).get("/").text

    for element_id in ("accountEquity", "strategyMode", "grossExposure"):
        assert f'id="{element_id}"' in html
    for heading in ("流动性腿", "趋势/Dip腿", "账户权重", "计划金额", "整股数量"):
        assert f">{heading}</th>" in html
    assert "target.liquidity_leg_weight_pct" in html
    assert "target.trend_leg_weight_pct" in html
    assert "Math.floor" in html
    assert 'accountEquity.addEventListener("input"' in html


def test_builder_market_status_contract_is_consumed_by_homepage(tmp_path, monkeypatch):
    now = datetime.now(timezone.utc)
    class Provider:
        def compute_signals(self, universe):
            return {"valid_count": 100, "failed_count": 2, "ema200_selected": [
                {"symbol": "AAPL", "rank": 1, "distance_pct": 12.5}
            ]}

        def compute_breadth(self):
            return {"n_stocks": 500, "n_valid_15m": 498, "records": [{
                "t": now.isoformat(), "phase_code": "C", "s": 57.5,
                "bd": 13.5, "mid": 1.25, "mom": 4.5,
            }]}

    run(tmp_path, provider=Provider(), generated_at=now)
    client = TestClient(_import_app(monkeypatch, tmp_path).app)
    response = client.get("/api/signals")
    assert response.status_code == 200
    assert response.json()["market_status"] | {"as_of": now.isoformat()} == {
        "phase_code": "C", "phase": "牛市回调", "signal": "long",
        "phase_class": "safe", "label": "多头窗口", "short_type": None,
        "ntss_state": "CAUTION", "ntss_class": "caution",
        "action": "Phase C 牛市回调：使用 ADV Top3 流动性腿 + ADV Top10 等权 Dip 代理腿。",
        "basis": "NTSS = VIX3M - VIX; positive=calm, negative=panic",
        "as_of": now.isoformat(), "strong": 57.5, "breakdown": 13.5,
        "ntss": 1.25, "momentum": 4.5, "net_momentum_pine": None,
    }
    html = client.get("/").text

    for contract_value in ("strong", "breakdown", "ntss", "net_momentum_pine", "action", "distance_pct"):
        assert f'status.{contract_value}' in html or f'target.{contract_value}' in html


def test_dashboard_javascript_executes_state_transitions_and_safe_sorting(tmp_path, monkeypatch):
    _write_pair(tmp_path)
    html = TestClient(_import_app(monkeypatch, tmp_path).app).get("/").text
    scripts = re.findall(r"<script>(.*?)</script>", html, flags=re.S)
    dashboard_script = scripts[-1]
    harness = r'''
const ids = ["dashboard","runBtn","currentAction","actionBasis","marketPhase","phaseBadge",
 "freshnessBadge","dataTimestamp","strongValue","breakdownValue","ntssValue","momentumValue",
 "ntssState","shortRadarTitle","shortRadarText","qualityDisclosure","targetCount","buyTargetBody",
 "buyTargetTable","buyTargetMessage"];
function element(id) { return {id, textContent:"", className:"", hidden:false, children:[], attrs:{},
  style:{}, addEventListener(){}, setAttribute(k,v){this.attrs[k]=v;}, removeAttribute(k){delete this.attrs[k];},
  appendChild(v){this.children.push(v);}, replaceChildren(...v){this.children=v;} }; }
const elements = Object.fromEntries(ids.map(id => [id, element(id)]));
globalThis.document = {getElementById(id){return elements[id]||(elements[id]=element(id));}, createElement(tag){return element(tag);}};
globalThis.fetch = () => new Promise(() => {});
'''
    assertions = r'''
renderStatus({market_status:{phase_code:"B",phase:"强势整固",signal:"long",label:"多头窗口",
 action:"多头优先",strong:50,breakdown:20,ntss:-1,momentum:2,ntss_state:"PANIC"}});
setDashboardBusy(false);
if(elements.currentAction.textContent!=="多头窗口") throw new Error("success label");
if(elements.ntssState.textContent!=="PANIC") throw new Error("success ntss state");
if(elements.dashboard.attrs["aria-busy"]!=="false") throw new Error("success busy");
if(elements.shortRadarTitle.textContent.includes("Risk Off")) throw new Error("radar re-derived risk");
renderStatus({strategy:{action_label:"继续持有",action:"账本 Long"},market_status:{phase_code:"E",phase:"震荡整理",signal:"short_watch",label:"空头雷达"}});
if(elements.currentAction.textContent!=="继续持有"||elements.actionBasis.textContent!=="账本 Long") throw new Error("ledger action");
setLoading();
if(elements.ntssState.textContent!=="等待") throw new Error("loading ntss reset");
if(elements.dashboard.attrs["aria-busy"]!=="true") throw new Error("loading busy");
setUnavailable("boom");
if(elements.ntssState.textContent!=="—") throw new Error("error ntss reset");
if(elements.dashboard.attrs["aria-busy"]!=="false") throw new Error("error busy");
if(elements.buyTargetMessage.attrs.role!=="alert") throw new Error("missing alert");
const sorted=sortedTargets([{rank:2,universe:"sp500",symbol:"B"},{rank:1,universe:"sp500",symbol:"Z"},{rank:1,universe:"nasdaq100",symbol:"A"}]);
if(sorted.map(x=>x.symbol).join("")!=="AZB") throw new Error("sort contract");
const safe=cell("<img onerror=bad>"); if(safe.textContent!=="<img onerror=bad>") throw new Error("unsafe text");
'''
    result = subprocess.run(
        ["node", "-e", harness + dashboard_script + assertions],
        text=True, capture_output=True, check=False,
    )
    assert result.returncode == 0, result.stderr


def test_breadth_page_is_lightweight_intraday_radar(tmp_path, monkeypatch):
    _write_pair(tmp_path)
    html = TestClient(_import_app(monkeypatch, tmp_path).app).get("/breadth").text

    for element_id in (
        "breadthDashboard", "priceChart", "breadthAction", "breadthFreshness",
        "breadthTimestamp", "strongValue", "strongDelta", "breakdownValue",
        "breakdownDelta", "ntssValue", "ntssDelta", "intradayChart", "ntssChart",
        "rangeOptions", "coverageLabel", "cursorDetails",
        "benchmarkCoverage", "ma20Value", "ma50Value", "ma200Value",
        "momentumValue", "qualityDetails", "seriesSummary",
    ):
        assert f'id="{element_id}"' in html
    assert "当前阶段" not in html and "最近阶段切换" not in html
    assert "<details" in html and "研究详情" in html
    assert "<svg" in html and "viewBox=" in html
    assert "Plotly" not in html and "plotly" not in html
    assert "innerHTML" not in html
    assert "document.createElementNS" in html
    assert 'aria-labelledby="chartTitle chartDescription"' in html
    assert 'aria-live="polite"' in html
    assert 'aria-busy="true"' in html
    assert "session_status" in html
    assert 'data-range="1D"' in html and 'data-range="3M"' in html
    assert "localStorage" in html and "filterRange" in html


def test_breadth_javascript_renders_deltas_today_transition_and_resets_safely(tmp_path, monkeypatch):
    _write_pair(tmp_path)
    html = TestClient(_import_app(monkeypatch, tmp_path).app).get("/breadth").text
    script = re.findall(r"<script>(.*?)</script>", html, flags=re.S)[-1]
    harness = r'''
const ids=["breadthDashboard","refreshBtn","breadthPhase","phaseBadge","breadthAction",
 "breadthFreshness","breadthTimestamp","strongValue","strongDelta","breakdownValue",
 "breakdownDelta","ntssValue","ntssDelta","intradayChart","ntssChart","chartEmpty","latestTransition",
 "ma20Value","ma50Value","ma200Value","momentumValue","qualityDetails","latestBar","seriesSummary",
 "coverageLabel","cursorDetails","rangeOptions"];
function el(id){return {id,textContent:"",className:"",hidden:false,children:[],attrs:{},style:{},
 addEventListener(){},setAttribute(k,v){this.attrs[k]=v;},appendChild(v){this.children.push(v);},
 replaceChildren(...v){this.children=v;}};}
const elements=Object.fromEntries(ids.map(id=>[id,el(id)]));
globalThis.document={getElementById(id){return elements[id]||(elements[id]=el(id));},
 createElementNS(ns,tag){const node=el(tag);node.tag=tag;return node;}};
const stored={};globalThis.localStorage={getItem(k){return stored[k]||null;},setItem(k,v){stored[k]=String(v);}};
globalThis.fetch=()=>new Promise(()=>{});
'''
    assertions = r'''
const data={generated_at:"2026-07-11T15:20:00Z",stale:false,
 quality:{session_status:"open",valid_count:498,failed_count:2},
 records:[
  {t:"2026-07-10T15:00:00Z",phase_code:"A",s:90,bd:1,mid:8},
  {t:"2026-07-11T14:45:00Z",phase_code:"B",phase_label:"强势整固",action:"继续持有",s:40,bd:20,mid:1,a20:55,a50:50,a200:45,mom:2,a20_n:490,a50_n:489,a200_n:480},
  {t:"2026-07-11T15:00:00Z",phase_code:"E",phase_label:"震荡整理",action:"降低仓位",s:43,bd:18,mid:.5,a20:56,a50:51,a200:46,mom:-1,a20_n:491,a50_n:490,a200_n:481}],
 latest_transition:{from:"B",from_label:"强势整固",to:"E",to_label:"震荡整理",at:"2026-07-11T15:00:00Z"}};
renderBreadth(data);

if(elements.breadthAction.textContent!=="降低仓位") throw new Error("producer action");
if(elements.strongDelta.textContent!=="+3.0% vs 15 分钟前") throw new Error("strong delta "+elements.strongDelta.textContent);
if(elements.breakdownDelta.textContent!=="−2.0% vs 15 分钟前") throw new Error("breakdown delta");
if(elements.ntssDelta.textContent!=="−0.50 vs 15 分钟前") throw new Error("ntss delta");

if(elements.intradayChart.children.length<4) throw new Error("chart not rendered");
if(!elements.intradayChart.children.some(x=>x.tag==="title"&&x.textContent.includes("5D"))) throw new Error("svg title");
if(!elements.intradayChart.children.some(x=>x.tag==="desc"&&x.textContent.includes("实际覆盖"))) throw new Error("svg description");
if(!elements.ntssChart.children.some(x=>x.tag==="title"&&x.textContent.includes("NTSS"))) throw new Error("ntss title");
if(!elements.seriesSummary.textContent.includes("共享时间轴")) throw new Error("text summary");
if(elements.intradayChart.children.some(x=>x.tag==="text"&&x.textContent==="E 震荡整理")) throw new Error("unexpected phase annotation");
if(elements.qualityDetails.textContent.indexOf("有效 498")<0) throw new Error("quality");
if(elements.breadthDashboard.attrs["aria-busy"]!=="false") throw new Error("busy success");
if(!elements.ntssChart.children.some(x=>x.tag==="line"&&x.attrs.stroke==="#8b98a9")) throw new Error("ntss zero axis");
if(!elements.ntssChart.children.some(x=>x.tag==="polyline"&&x.attrs.stroke==="#5ba7ff")) throw new Error("ntss series");
const comparison=[{t:"2026-09-15T13:30:00Z",s:40,bd:20,mid:1,spy:600,qqq:500},{t:"2026-09-15T13:45:00Z",s:42,bd:19,mid:2,spy:606,qqq:510},{t:"2026-09-15T14:00:00Z",s:43,bd:18,mid:3,spy:null,qqq:515}];
renderBreadth({...data,records:comparison});
if(!elements.priceChart.children.some(x=>x.tag==="polyline")) throw new Error("price series missing");
if(!elements.intradayChart.children.some(x=>x.tag==="text"&&x.textContent.includes("09:30"))) throw new Error("intraday time ticks missing");
renderCursor(1);
if(!elements.cursorDetails.textContent.includes("606.00")||!elements.cursorDetails.textContent.includes("2.00%")) throw new Error("price cursor");
if(!elements.cursorDetails.textContent.includes("09:45")||!elements.cursorDetails.textContent.includes("ET")) throw new Error("Eastern cursor");
inspectChart({currentTarget:{getBoundingClientRect(){return {left:0,top:0,width:900,height:250}},viewBox:{baseVal:{width:900,height:250}}},clientX:460,clientY:100});
if(selectedRecordIndex!==1) throw new Error("plot bounds cursor");
const normalizedPrice=benchmarkSeries(comparison);
if(Math.abs(normalizedPrice[1].spyReturn-1)>1e-9||normalizedPrice[2].spyReturn!==null) throw new Error("returns or gaps");
const late=benchmarkSeries([{t:comparison[0].t,spy:600,qqq:null},{t:comparison[1].t,spy:606,qqq:510},{t:comparison[2].t,spy:609,qqq:515}]);
if(late[0].spyReturn!==null||late[1].spyReturn!==0||late[1].qqqReturn!==0) throw new Error("common baseline");
renderBreadth(data);
if(!elements.benchmarkCoverage.textContent.includes("暂无")) throw new Error("old snapshot price absence");
const many=[];for(let d=1;d<=25;d++){many.push({t:`2026-06-${String(d).padStart(2,"0")}T14:30:00Z`,s:d,bd:100-d,mid:d-13})}
if(new Set(filterRange(many,"1D").map(x=>dayKey(x.t))).size!==1) throw new Error("1D filter");
if(new Set(filterRange(many,"5D").map(x=>dayKey(x.t))).size!==5) throw new Error("5D filter");
if(new Set(filterRange(many,"20D").map(x=>dayKey(x.t))).size!==20) throw new Error("20D filter");
if(filterRange([{t:"2026-02-01T14:30:00Z"},{t:"2026-06-25T14:30:00Z"}],"3M").length!==1) throw new Error("3M filter");
setRange("20D");if(stored.mvsBreadthRange!=="20D"||activeRange!=="20D") throw new Error("range persistence");
inspectChart({key:"ArrowLeft",preventDefault(){}});if(!elements.cursorDetails.textContent.includes("NTSS")) throw new Error("shared cursor");
const stress=[];for(let i=0;i<1700;i++){const t=new Date(Date.UTC(2026,3,1,13,30)+i*900000).toISOString();stress.push({t,phase_code:i%200<100?"A":"E",phase_label:i%200<100?"全面牛市":"震荡整理",action:"观察",s:40+i%30,bd:35-i%20,mid:i%17===0?null:(i%40-20)/10})}
setRange("3M");renderBreadth({...data,records:stress});
if(visibleRecords.length!==1700) throw new Error("3M stress record count");
if(elements.intradayChart.children.length>100||elements.ntssChart.children.length>150) throw new Error("unbounded svg nodes");
setLoading();
if(elements.strongValue.textContent!=="—"||elements.intradayChart.children.length!==0) throw new Error("loading reset");
if(elements.chartEmpty.hidden!==false||elements.chartEmpty.textContent!=="正在加载历史轨迹。") throw new Error("loading empty reset");
if(elements.breadthDashboard.attrs["aria-busy"]!=="true") throw new Error("busy loading");
setUnavailable("<img onerror=bad>");
if(elements.chartEmpty.hidden!==false||elements.chartEmpty.textContent!=="轨迹不可用。") throw new Error("error empty reset");
if(elements.breadthAction.textContent.indexOf("<img onerror=bad>")<0) throw new Error("safe error text");
if(elements.breadthFreshness.attrs.role!=="alert") throw new Error("alert state");
renderBreadth({...data,records:[data.records[2]],latest_transition:null});
if(elements.chartEmpty.hidden!==false||!elements.chartEmpty.textContent.includes("不足")) throw new Error("one point chart state");
setLoading();if(elements.chartEmpty.hidden!==false||elements.seriesSummary.textContent!=="正在加载历史轨迹。") throw new Error("one point loading reset");
setUnavailable("boom");if(elements.chartEmpty.hidden!==false||elements.seriesSummary.textContent!=="轨迹不可用。") throw new Error("one point error reset");
const normalized=normalizeRecords([
 {t:"2026-07-11T15:00:00Z",s:3},{t:"bad",s:9},{t:"2026-07-11T14:30:00Z",s:1},
 {t:"2026-07-11T15:00:00Z",s:4},{t:"2026-07-11T14:45:00Z",s:2}]);
if(normalized.length!==3||normalized.map(r=>r.s).join("")!=="124") throw new Error("normalize order/dedupe");
const gap=metric(4,1,1,"%",30);if(gap[1]!=="+3.0% vs 30 分钟前") throw new Error("30m gap");
if(metric(4,1,1,"%",0)[1]!=="—") throw new Error("invalid elapsed");
const mixed={...data,records:[
 {...data.records[1],t:"2026-07-11T14:30:00Z",s:30,bd:25},
 {...data.records[1],t:"2026-07-11T14:45:00Z",s:null,bd:20},
 {...data.records[2],t:"2026-07-11T15:00:00Z",s:40,bd:15},
 {...data.records[2],t:"2026-07-11T15:15:00Z",s:null,bd:9}],latest_transition:null};
renderBreadth(mixed);
if(elements.strongValue.textContent!=="—"||elements.strongDelta.textContent!=="—") throw new Error("incomplete latest card");
if(!elements.seriesSummary.textContent.includes("共享时间轴")) throw new Error("mixed gap filtering");
if(elements.seriesSummary.textContent.includes("NaN")||elements.seriesSummary.textContent.includes("Infinity")) throw new Error("unsafe mixed summary");
const analogData={...data,analogs:{history_start:"2006-12-29",history_end:"2026-09-24",method:"描述性统计",
 current:{strong:26.8,breakdown:53.7,mid:3.05,qqq_drawdown_pct:-0.3,above_ma200:true,strong_percentile:19.8,breakdown_percentile:89,mid_percentile:81.5},
 rows:[{label:"基准：全部交易日",condition:"全部",n_days:4904,n_events:null,thin:false,f20_mean:1.3,f60_mean:3.9,f60_median:4.7,f60_neg_pct:26.9,mdd60_median:-3.7,mdd60_le10_pct:18},
  {label:"宽度相近 + 位置相同",condition:"<b>2%</b>",n_days:2,n_events:2,thin:true,f20_mean:2,f60_mean:2.1,f60_median:2.1,f60_neg_pct:50,mdd60_median:-7.3,mdd60_le10_pct:50,
   episodes:[{date:"2015-12-09",strong:30.4,breakdown:55.7,mid:2.46,f20:-7.9,f60:-7.7,mdd60:-14.7},{date:"2026-09-21",strong:26,breakdown:49.5,mid:3.42,f20:null,f60:null,mdd60:null}]}],
 risk_off:{zone:true,breakdown_gt_50:true,breakdown_gt_strong:true,net_momentum:-2.58,momentum_trigger:-5,history_waiting_days:457,triggered_within_5d_pct:54,triggered_within_10d_pct:76.4,triggered_within_20d_pct:86.7}}};
renderBreadth(analogData);
if(elements.analogRows.children.length!==3) throw new Error("analog rows "+elements.analogRows.children.length);
if(elements.analogSummary.children.length!==4) throw new Error("analog summary tiles");
const thinRow=elements.analogRows.children[1];if(thinRow.className!=="thin"||!thinRow.children[0].children.some(x=>x.textContent==="样本不足")) throw new Error("thin flag");
if(thinRow.children[0].children.some(x=>x.tag==="b")) throw new Error("condition must stay text");
if(!elements.analogRows.children[2].children[0].textContent.includes("进行中")) throw new Error("open episode");
if(elements.riskOffBox.hidden||!elements.riskOffBox.textContent.includes("-2.58")&&!elements.riskOffBox.textContent.includes("−2.58")) throw new Error("risk off box "+elements.riskOffBox.textContent);
renderBreadth(data);
if(elements.analogRows.children.length!==1||!elements.riskOffBox.hidden) throw new Error("missing analogs state");
renderBreadth({...data,records:[{...data.records[2],s:null,bd:null}],latest_transition:null});
if(elements.chartEmpty.hidden!==false||!elements.chartEmpty.textContent.includes("不足")) throw new Error("all missing state");
if(elements.seriesSummary.textContent.includes("NaN")||elements.seriesSummary.textContent.includes("Infinity")) throw new Error("unsafe missing summary");
'''
    result = subprocess.run(["node", "-e", harness + script + assertions], text=True, capture_output=True)
    assert result.returncode == 0, result.stderr


def test_snapshot_responses_prevent_caching_and_expose_data_age(tmp_path, monkeypatch):
    dashboard, breadth = _write_pair(tmp_path)
    breadth['records'] = [{'t': '2026-09-18T19:15:00Z', 's': 40, 'bd': 20}]
    (tmp_path / 'breadth_15m.json').write_text(json.dumps(breadth))
    client = TestClient(_import_app(monkeypatch, tmp_path).app)
    for route in ('/api/signals','/api/breadth'):
        response=client.get(route)
        assert response.headers['cache-control']=='no-store'
        assert response.json()['data_as_of']=='2026-09-18T19:15:00Z'
        assert response.json()['stale'] is True


def test_bootstrap_is_inert_and_matches_poll_response(tmp_path, monkeypatch):
    dashboard, breadth = _write_pair(tmp_path)
    danger = "</script><script>alert('unsafe')</script>"
    for name, payload in [('dashboard_snapshot', dashboard), ('breadth_15m', breadth)]:
        payload['quality']['note'] = danger
        (tmp_path / f'{name}.json').write_text(json.dumps(payload))
    client = TestClient(_import_app(monkeypatch, tmp_path).app)
    for page, api in [('/', '/api/signals?preview=true'), ('/breadth', '/api/breadth')]:
        html = client.get(page)
        assert html.headers['cache-control'] == 'no-store'
        assert danger not in html.text
        embedded = re.search(r"""id="snapshot" data-tag='([^']+)'>(.*?)</script>""", html.text)
        response = client.get(api)
        assert json.loads(embedded[2]) == response.json()
        assert response.headers['etag'] == embedded[1]
        same = client.get(api, headers={'If-None-Match': embedded[1]})
        assert same.status_code == 304 and not same.content


def test_revalidation_tracks_expiry_changed_files_and_errors(tmp_path, monkeypatch):
    dashboard, breadth = _write_pair(tmp_path)
    module = _import_app(monkeypatch, tmp_path)
    client = TestClient(module.app)
    url = '/api/signals?preview=true'
    tag = client.get(url).headers['etag']
    monkeypatch.setattr(module, '_is_stale', lambda _: True)
    expired = client.get(url, headers={'If-None-Match': tag})
    assert expired.status_code == 200 and expired.json()['stale']
    path = tmp_path / 'breadth_15m.json'
    breadth['records'] = [{'t': dashboard['generated_at'], 's': 30, 'bd': 40}]
    path.write_text(json.dumps(breadth))
    changed = client.get(url, headers={'If-None-Match': expired.headers['etag']})
    assert changed.status_code == 200 and changed.json()['trend'][0][1:] == [30, 40]
    assert 'trend' not in client.get('/api/signals').json()
    path.write_text('{')
    assert client.get(url, headers={'If-None-Match': changed.headers['etag']}).status_code == 503
    assert 'id="snapshot"' not in client.get('/').text


def test_cached_views_do_not_leak_mutation(tmp_path, monkeypatch):
    _write_pair(tmp_path)
    module = _import_app(monkeypatch, tmp_path)
    module.load_snapshot('breadth')['records'].append({'bad': 1})
    assert module.load_snapshot('breadth')['records'] == []
