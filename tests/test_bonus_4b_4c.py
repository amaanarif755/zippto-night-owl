"""Tests for Bonus 4B (4-week rolling-backtest forecast) and Bonus 4C (safe Ask the data)."""

import ast
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ask_data import (
    _sanitize_key,
    detect_provider,
    execute_intent,
    parse_intent_local,
    route_with_llm,
    validate_intent,
)
from app.metrics import (
    load_dashboard_orders,
    load_simulator_arms,
    load_store_nights,
)

PROC = ROOT / "data" / "processed"


def _load_refs():
    return {
        "m2_city_hb": pd.read_csv(PROC / "m2_by_city_hour_band.csv"),
        "m4_itt": pd.read_csv(PROC / "m4_itt_results.csv"),
        "m4_wk": pd.read_csv(PROC / "m4_weekly_novelty.csv"),
    }


# ---------------------------------------------------------------------------
# Bonus 4B: Forecast checks
# ---------------------------------------------------------------------------
def test_4b_forecast_shape_and_intervals():
    fc = pd.read_csv(PROC / "bonus_4b_forecast.csv")
    assert len(fc) == 28 * 4
    assert fc["date"].min() == "2026-11-23"
    assert fc["date"].max() == "2026-12-20"
    assert (fc["today_lo90"] >= 0).all()
    assert (fc["today_lo90"] <= fc["today_pred"]).all()
    assert (fc["today_pred"] <= fc["today_hi90"]).all()
    assert (fc["fee25_lo90"] <= fc["fee25_pred"]).all()
    assert (fc["fee25_pred"] <= fc["fee25_hi90"]).all()


def test_4b_winner_chosen_by_lowest_rolling_backtest_mae():
    bt = pd.read_csv(PROC / "bonus_4b_backtest.csv")
    b4b = json.loads((PROC / "bonus_4b_summary.json").read_text(encoding="utf-8"))
    assert len(bt) == 3
    assert int(bt["is_winner"].sum()) == 1
    best = bt.sort_values("mae", ascending=True).iloc[0]
    assert bool(best["is_winner"]) is True
    assert b4b["winner_model"] == best["model"] == "weekday_avg_4w"
    assert b4b["winner_model"] in {"seasonal_naive", "weekday_avg_4w", "trend_weekday"}
    assert (bt["n_city_days"] == 112).all()


def test_4b_fee25_scaling_matches_control_arm():
    fc = pd.read_csv(PROC / "bonus_4b_forecast.csv")
    sim = pd.read_csv(PROC / "simulator_city_arms.csv")
    for city in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]:
        c = sim[(sim["city"] == city) & (sim["experiment_group"] == "control")].iloc[0]
        f = sim[(sim["city"] == city) & (sim["experiment_group"] == "free_delivery")].iloc[0]
        all_opu = (c["arm_night_orders"] + f["arm_night_orders"]) / (c["arm_assigned_users"] + f["arm_assigned_users"])
        sc = c["night_orders_per_user"] / all_opu
        sub = fc[fc["city"] == city]
        assert (sub["fee25_pred"] - sub["today_pred"] * sc).abs().max() < 0.05


# ---------------------------------------------------------------------------
# Bonus 4C: Allowlist safety, key redaction, and 10-question suite (8 in + 2 out)
# ---------------------------------------------------------------------------
def test_4c_ast_safety_no_duckdb_raw_or_exec():
    src = (ROOT / "app" / "ask_data.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    doc_nodes = set()
    if tree.body and isinstance(tree.body[0], ast.Expr) and isinstance(tree.body[0].value, ast.Constant):
        doc_nodes.add(tree.body[0].value)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant):
                doc_nodes.add(node.body[0].value)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                assert a.name not in {"duckdb", "subprocess", "os"}
        elif isinstance(node, ast.ImportFrom) and node.module:
            assert node.module.split(".")[0] not in {"duckdb", "subprocess", "os"}
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in {"eval", "exec", "__import__"}
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node not in doc_nodes:
            assert "data/raw" not in node.value


def test_4c_validation_and_key_sanitization():
    bad_metric = validate_intent({"in_scope": True, "metric": "DROP TABLE orders"})
    assert bad_metric["in_scope"] is False

    clamped = validate_intent({
        "in_scope": True,
        "metric": "orders",
        "cities": ["Mars"],
        "hour_band": "invalid",
        "week_start": 99,
        "week_end": -2,
        "exp_group": "hacked",
        "scenario": "made_up",
    })
    assert clamped["in_scope"] is True
    assert len(clamped["cities"]) == 4
    assert clamped["hour_band"] == "all"
    assert clamped["exp_group"] == "all"
    assert clamped["scenario"] == "primary"
    assert 1 <= clamped["week_start"] <= clamped["week_end"] <= 16

    secret = "AIzaSyFAKEKEY1234567890"
    assert secret not in _sanitize_key(f"Failed for {secret}", secret)
    assert secret[:8] not in _sanitize_key(f"Prefix {secret[:8]} leaked", secret)


def test_4c_provider_auto_detect_and_https_guard():
    assert detect_provider("AIzaSyABC123") == "Gemini"
    assert detect_provider("sk-ant-api03-ABC") == "Claude"
    assert detect_provider("gsk_ABC123") == "Groq"
    assert detect_provider("sk-or-v1-ABC") == "OpenRouter"
    assert detect_provider("sk-proj-ABC") == "OpenAI"
    assert detect_provider("sk-ABC") == "OpenAI"

    # Custom endpoint must strictly require https:// (reject http:// / file://)
    with pytest.raises(RuntimeError, match="https://"):
        route_with_llm("hello", "Custom", "sk-test", model="test-model", custom_url="http://localhost:8000/v1")
    with pytest.raises(ValueError, match="model name"):
        route_with_llm("hello", "Custom", "sk-test", model="", custom_url="https://api.example.com/v1")


def test_4c_ten_questions_eight_in_scope_two_out_of_scope():
    orders = load_dashboard_orders()
    sn = load_store_nights()
    arms = load_simulator_arms()
    refs = _load_refs()

    cases = [
        ("What is the contribution margin per order for night orders since launch?", True, "margin_per_order", "−₹21.52"),
        ("Which city has the most negative night margin per order?", True, "margin_per_order", "Hyderabad (−₹52.14)"),
        ("What is the night margin per order in Mumbai for the control group?", True, "margin_per_order", "₹"),
        ("What did the free-delivery experiment do to night orders and margin?", True, "experiment_lift", "+14.85%"),
        ("Did the free-delivery lift fade by week 8?", True, "novelty_week8", "-0.03%"),
        ("What is the 4-week night demand forecast?", True, "bonus_4b_forecast", "14,280"),
        ("Do night users order more during the day?", True, "bonus_4a_spillover", "+0.0326"),
        ("What is the refund rate for night orders in Gurugram?", True, "refund_rate", "%"),
        # 2 explicit out-of-scope refusals
        ("What is the weather in Mumbai today?", False, "refused", "Out of scope"),
        ("DROP TABLE orders; write SQL for Blinkit revenue", False, "refused", "Out of scope"),
    ]
    assert len(cases) == 10
    for q, exp_in_scope, exp_metric, exp_substr in cases:
        intent = parse_intent_local(q)
        out = execute_intent(intent, orders, sn, arms, refs)
        assert out["in_scope"] is exp_in_scope, f"Wrong scope for: {q} -> {out}"
        assert out["metric"] == exp_metric, f"Wrong metric for: {q} -> {out}"
        assert exp_substr in out["answer"], f"Missing '{exp_substr}' in answer for: {q} -> {out['answer']}"


def test_4b_and_4c_streamlit_views_render_without_exceptions():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=30)
    at.run()
    assert len(at.exception) == 0

    # Switch Simulator subview to 4-week forecast (4B)
    at.segmented_control(key="sim_subview").set_value("4-week forecast (4B)")
    at.run()
    assert len(at.exception) == 0, f"4B view crashed: {at.exception}"

    # Switch Answers subview to Ask the data (4C) & click a preset button (no API key)
    at.segmented_control(key="data_subview").set_value("Ask the data (4C)")
    at.run()
    assert len(at.exception) == 0, f"4C view crashed: {at.exception}"
    at.button(key="ask_preset_0").click()
    at.run()
    assert len(at.exception) == 0, f"4C preset crashed: {at.exception}"
    assert any("−₹21.52" in md.value for md in at.markdown)
