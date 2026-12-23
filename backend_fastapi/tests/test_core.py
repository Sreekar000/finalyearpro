from datetime import date, timedelta
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.indicators import compute_indicators_df
from app.services.rule_engine import evaluate_condition_list


def test_health_endpoint():
    with TestClient(app) as client:
        res = client.get("/api/health")
        assert res.status_code == 200
        assert res.json()["status"] == "ok"


def test_rule_engine_and_or_and_missing_data():
    data = {"roi": 35.0, "pe_ratio": 22.0, "rsi_14": 65.0}
    conds = [
        {"indicator": "roi", "operator": ">", "value": 30, "connector": "AND"},
        {"indicator": "pe_ratio", "operator": "<", "value": 25, "connector": "AND"},
        {"indicator": "rsi_14", "operator": "<", "value": 70, "connector": "AND"},
    ]
    passed, results, missing = evaluate_condition_list(conds, data, "AND")
    assert passed is True
    assert missing == []
    assert all(r["status"] == "PASS" for r in results)

    # Fail one AND condition
    conds_fail = list(conds) + [{"indicator": "pe_ratio", "operator": "<", "value": 15, "connector": "AND"}]
    passed_f, results_f, _ = evaluate_condition_list(conds_fail, data, "AND")
    assert passed_f is False
    assert results_f[-1]["status"] == "FAIL"

    # OR logic passes when at least one passes
    conds_or = [
        {"indicator": "pe_ratio", "operator": "<", "value": 10, "connector": "OR"},
        {"indicator": "roi", "operator": ">", "value": 30, "connector": "OR"},
    ]
    passed_or, _, _ = evaluate_condition_list(conds_or, data, "OR")
    assert passed_or is True

    # Missing data returns None (INSUFFICIENT_DATA) rather than fabricating values
    conds_missing = [{"indicator": "dividend_yield", "operator": ">", "value": 2.0, "connector": "AND"}]
    passed_m, results_m, missing_m = evaluate_condition_list(conds_missing, data, "AND")
    assert passed_m is None
    assert "dividend_yield" in missing_m
    assert results_m[0]["status"] == "MISSING_DATA"


def test_indicator_computation_is_causal():
    n = 260
    dates = [date(2024, 1, 1) + timedelta(days=i) for i in range(n)]
    close = np.linspace(100.0, 200.0, n)
    df = pd.DataFrame({
        "trade_date": dates,
        "open": close - 0.5,
        "high": close + 1.0,
        "low": close - 1.0,
        "close": close,
        "volume": np.full(n, 100000.0),
    })
    ind_full = compute_indicators_df(df)
    ind_cut = compute_indicators_df(df.iloc[:150].copy())
    # Row 149 must match identically regardless of future rows (zero look-ahead bias!)
    for col in ("sma_20", "sma_50", "rsi_14", "macd", "volatility_20d", "return_1m"):
        v_full = ind_full.iloc[149][col]
        v_cut = ind_cut.iloc[149][col]
        if pd.isna(v_full) and pd.isna(v_cut):
            continue
        assert abs(float(v_full) - float(v_cut)) < 1e-9, f"Look-ahead leak in {col}"


def test_auth_strategy_crud_and_predefined_flow():
    with TestClient(app) as client:
        # Signup
        email = "pytest_dss_user@example.com"
        resp = client.post("/api/auth/signup", json={"name": "Test Analyst", "email": email, "password": "Password123!"})
        if resp.status_code == 400:
            resp = client.post("/api/auth/login", json={"email": email, "password": "Password123!"})
        assert resp.status_code in (200, 201)
        token = resp.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        # /me
        me = client.get("/api/auth/me", headers=headers)
        assert me.status_code == 200
        assert me.json()["email"] == email

        # Predefined strategies seeded (9 strategies)
        ps = client.get("/api/strategies/predefined", headers=headers)
        assert ps.status_code == 200
        assert len(ps.json()["strategies"]) == 9

        # Create custom strategy
        create_res = client.post(
            "/api/strategies/custom",
            headers=headers,
            json={
                "name": "Quality Value Test",
                "description": "Test strategy",
                "signal_type": "BUY",
                "logical_operator": "AND",
                "apply_to_all": True,
                "conditions": [
                    {"indicator": "roe", "operator": ">=", "value": 12, "connector": "AND"},
                    {"indicator": "pe_ratio", "operator": "<", "value": 30, "connector": "AND"},
                    {"indicator": "rsi_14", "operator": "<", "value": 70, "connector": "AND"},
                ],
            },
        )
        assert create_res.status_code == 201
        strat_id = create_res.json()["id"]

        # Update custom strategy
        upd_res = client.put(
            f"/api/strategies/custom/{strat_id}",
            headers=headers,
            json={"name": "Quality Value Test Updated"},
        )
        assert upd_res.status_code == 200
        assert upd_res.json()["name"] == "Quality Value Test Updated"

        # Delete custom strategy
        del_res = client.delete(f"/api/strategies/custom/{strat_id}", headers=headers)
        assert del_res.status_code == 200

        # Watchlist & Alert CRUD
        wls = client.get("/api/watchlists", headers=headers)
        assert wls.status_code == 200
        alert_res = client.post(
            "/api/alerts",
            headers=headers,
            json={"symbol": "RELIANCE", "alert_type": "price", "condition_operator": ">", "threshold_value": 1000},
        )
        assert alert_res.status_code == 201
        aid = alert_res.json()["id"]
        assert client.delete(f"/api/alerts/{aid}", headers=headers).status_code == 200

        # System status
        st = client.get("/api/auth/system-status")
        assert st.status_code == 200
        assert "providers" in st.json()
