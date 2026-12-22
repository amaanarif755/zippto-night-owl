"""Unit tests for Phase 3 Break-Even Simulator (zero hardcoded city numbers)."""

from pathlib import Path
import sys
import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.metrics import load_simulator_arms, simulate_night_results  # noqa: E402

PLAN_STORES = {"Bengaluru": 4, "Mumbai": 4, "Gurugram": 2, "Hyderabad": 2}
FULL_RETENTION = {"Bengaluru": 1.0, "Mumbai": 1.0, "Gurugram": 1.0, "Hyderabad": 1.0}


@pytest.fixture(scope="module")
def sim_arms():
    return load_simulator_arms()


def test_simulator_arms_has_both_tested_fees_for_all_cities(sim_arms):
    assert len(sim_arms) == 8
    assert set(sim_arms["city"]) == set(PLAN_STORES.keys())
    assert set(sim_arms["experiment_group"]) == {"control", "free_delivery"}
    assert sim_arms.groupby("city")["arm_assigned_users"].sum().sum() == 42_000


def test_simulator_reproduces_plan_totals_all_refund_modes(sim_arms):
    """Defaults (₹25 fee, 4/4/2/2 stores, 100% retention, ₹58 rider) match verified plan."""
    p_none = simulate_night_results(sim_arms, 25, PLAN_STORES, FULL_RETENTION, 58.0, "none")
    p_22 = simulate_night_results(sim_arms, 25, PLAN_STORES, FULL_RETENTION, 58.0, "22%")
    p_full = simulate_night_results(sim_arms, 25, PLAN_STORES, FULL_RETENTION, 58.0, "full")

    assert round(float(p_none["net_result_lakh"].sum()), 2) == 1.47
    assert round(float(p_22["net_result_lakh"].sum()), 2) == 0.69
    assert round(float(p_full["net_result_lakh"].sum()), 2) == -2.07


def test_fewer_retained_orders_never_improves_result_when_unit_margin_positive(sim_arms):
    """Monotonicity check: lower retention never improves profit when unit margin >= 0."""
    for refund_mode in ("none", "22%", "full"):
        for fee in (25, 0):
            base = simulate_night_results(sim_arms, fee, PLAN_STORES, FULL_RETENTION, 58.0, refund_mode)
            assert (base["unit_margin"] >= 0).all()
            prev = float(base["net_result_8wk"].sum())
            for r in (0.95, 0.90, 0.80, 0.65, 0.50):
                ret_map = {c: r for c in PLAN_STORES}
                cur_df = simulate_night_results(sim_arms, fee, PLAN_STORES, ret_map, 58.0, refund_mode)
                cur = float(cur_df["net_result_8wk"].sum())
                assert cur <= prev, f"Retention {r} improved result ({cur} > {prev}) for fee={fee}, refund={refund_mode}"
                prev = cur


def test_only_tested_fee_scenarios_allowed(sim_arms):
    with pytest.raises(ValueError):
        simulate_night_results(sim_arms, 15, PLAN_STORES, FULL_RETENTION, 58.0, "none")


def test_simulator_tab_renders_with_zero_exceptions():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=30)
    at.run()
    assert len(at.exception) == 0
    assert any("Break-Even Simulator" in t.label for t in at.tabs)
