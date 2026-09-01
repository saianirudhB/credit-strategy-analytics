"""Tests for the analytical layers: risk score, segmentation, value and the
validation checks themselves."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from src import config
from src.risk_analysis import compute_risk_score
from src.segmentation import assign_segments
from src.validate_data import run_all_checks


# --------------------------------------------------------------------------- #
# Risk score
# --------------------------------------------------------------------------- #
def test_risk_score_within_range(customers: pd.DataFrame) -> None:
    assert customers["risk_score"].between(0, 100).all()


def test_risk_band_values(customers: pd.DataFrame) -> None:
    assert set(customers["risk_band"].unique()).issubset({"Low", "Medium", "High"})


def test_risk_band_matches_score(customers: pd.DataFrame) -> None:
    lo = customers.loc[customers["risk_band"] == "Low", "risk_score"].max()
    hi = customers.loc[customers["risk_band"] == "High", "risk_score"].min()
    assert lo < 25
    assert hi >= 50


def test_risk_components_sum_to_score() -> None:
    df = pd.DataFrame({
        "credit_utilisation": [0.1, 0.5, 0.95],
        "late_payments": [0, 2, 6],
        "payment_history_score": [95, 70, 40],
        "annual_income": [80_000, 30_000, 12_000],
        "current_balance": [500, 3_000, 6_000],
    })
    scored = compute_risk_score(df)
    component_cols = [c for c in scored.columns if c.startswith("risk_pts_")]
    recomputed = scored[component_cols].sum(axis=1).clip(0, 100).round(2)
    assert np.allclose(recomputed, scored["risk_score"], atol=0.01)


def test_higher_utilisation_increases_risk() -> None:
    base = dict(late_payments=0, payment_history_score=90,
               annual_income=40_000, current_balance=1_000)
    low = compute_risk_score(pd.DataFrame([{**base, "credit_utilisation": 0.1}]))
    high = compute_risk_score(pd.DataFrame([{**base, "credit_utilisation": 0.95}]))
    assert high["risk_score"].iloc[0] > low["risk_score"].iloc[0]


# --------------------------------------------------------------------------- #
# Segmentation
# --------------------------------------------------------------------------- #
def test_every_customer_has_one_segment(customers: pd.DataFrame) -> None:
    assert customers["analytical_segment"].notna().all()
    assert (customers.groupby("customer_id").size() == 1).all()


def test_segments_are_from_the_defined_set(customers: pd.DataFrame) -> None:
    expected = {
        "Potentially Vulnerable / High Utilisation",
        "High Value / Low Risk",
        "High Value / Higher Risk",
        "Financial Pressure",
        "Emerging Customers",
        "Low Engagement",
        "Core",
    }
    assert set(customers["analytical_segment"].unique()).issubset(expected)


def test_vulnerable_segment_is_high_utilisation(customers: pd.DataFrame) -> None:
    vuln = customers[customers["analytical_segment"]
                     == "Potentially Vulnerable / High Utilisation"]
    if len(vuln):
        assert (vuln["credit_utilisation"] >= 0.90).all()


def test_value_proxy_is_finite(customers: pd.DataFrame) -> None:
    assert np.isfinite(customers["estimated_annual_value_gbp"]).all()


# --------------------------------------------------------------------------- #
# Validation checks catch the injected raw-data issues
# --------------------------------------------------------------------------- #
def test_validation_detects_injected_issues() -> None:
    results = {r.name: r for r in run_all_checks()}
    # Structural checks pass on the raw data...
    assert results["customers: required columns present"].passed
    # ...but the injected row-level issues are detected.
    assert not results["customers: unique customer_id"].passed
    assert not results["customers: age within [18, 100]"].passed
    assert not results["customers: credit_utilisation within [0, 1]"].passed
    assert not results["transactions: customer_id exists in customers"].passed


# --------------------------------------------------------------------------- #
# Analysis / scenario outputs
# --------------------------------------------------------------------------- #
def test_analysis_results_json_is_valid() -> None:
    data = json.loads(config.ANALYSIS_RESULTS.read_text())
    assert data["portfolio_overview"]["n_customers"] == config.N_CUSTOMERS
    assert 0 <= data["risk_profile"]["risk_score_mean"] <= 100
    assert 0 <= data["fraud_anomaly"]["precision"] <= 1


def test_scenario_results_have_expected_shape() -> None:
    data = json.loads(config.SCENARIO_RESULTS.read_text())
    b = data["scenario_B_limit_increase"]
    assert b["customers_affected"] > 0
    assert b["delta_credit_limit_gbp"] > 0  # a limit increase adds exposure
    c = data["scenario_C_limit_decrease"]
    assert c["delta_credit_limit_gbp"] < 0  # a limit cut reduces exposure
