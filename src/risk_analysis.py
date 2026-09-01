"""Transparent, rules-based analytical risk score.

WHAT THIS IS
------------
A simple, fully explainable 0-100 points score built from five customer
attributes. Higher points = more financial-risk signals present. It is used in
this project to *segment and compare groups of synthetic customers*.

WHAT THIS IS NOT
----------------
* It is not a credit score.
* It is not a probability of default.
* It is not a lending or affordability decision model.
* It has not been fitted to, or validated against, any outcome data
  (because in a synthetic dataset there is no real "default" to predict).

A production credit risk model would be a monitored, regularly re-fitted
statistical model built on observed repayment outcomes, subject to fair-lending
testing, model-risk governance and regulatory scrutiny. This is a heuristic for
analysis only.

SCORE COMPONENTS (max 100)
--------------------------
| Component              | Max pts | Rationale                                   |
|------------------------|---------|---------------------------------------------|
| Credit utilisation     | 35      | High revolving use is a classic stress sign |
| Late payments (12m)    | 25      | Direct evidence of missed obligations       |
| Payment-history score  | 20      | Lower history score = weaker track record   |
| Income level           | 10      | Lower income = thinner affordability buffer |
| Balance-to-income      | 10      | High debt relative to income = more strain  |

Run::

    python -m src.risk_analysis
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src import config

# Component weights (documented above).
MAX_POINTS = {
    "utilisation": 35,
    "late_payments": 25,
    "payment_history": 20,
    "income": 10,
    "balance_to_income": 10,
}


def _utilisation_points(util: pd.Series) -> pd.Series:
    """0 pts below 30% use, ramping linearly to the max at 100% use."""
    return ((util.clip(0, 1) - 0.30) / 0.70).clip(0, 1) * MAX_POINTS["utilisation"]


def _late_payment_points(late: pd.Series) -> pd.Series:
    """Each late payment costs points; capped at 5 late payments."""
    return (late.clip(0, 5) / 5) * MAX_POINTS["late_payments"]


def _payment_history_points(score: pd.Series) -> pd.Series:
    """Payment-history score of 100 -> 0 pts; 40 or below -> max pts."""
    return ((100 - score.clip(40, 100)) / 60) * MAX_POINTS["payment_history"]


def _income_points(income: pd.Series) -> pd.Series:
    """Full points below £15k, zero at/above £45k, linear in between."""
    return ((45_000 - income.clip(15_000, 45_000)) / 30_000) * MAX_POINTS["income"]


def _balance_to_income_points(balance: pd.Series, income: pd.Series) -> pd.Series:
    """Ratio of card balance to monthly income; 0 pts at 0, max at >=1.5x."""
    ratio = (balance / (income / 12)).replace([np.inf, -np.inf], np.nan).fillna(0)
    return (ratio.clip(0, 1.5) / 1.5) * MAX_POINTS["balance_to_income"]


def compute_risk_score(customers: pd.DataFrame) -> pd.DataFrame:
    """Return ``customers`` with risk component columns, ``risk_score`` and
    ``risk_band`` added."""
    df = customers.copy()

    df["risk_pts_utilisation"] = _utilisation_points(df["credit_utilisation"]).round(2)
    df["risk_pts_late_payments"] = _late_payment_points(df["late_payments"]).round(2)
    df["risk_pts_payment_history"] = _payment_history_points(df["payment_history_score"]).round(2)
    df["risk_pts_income"] = _income_points(df["annual_income"]).round(2)
    df["risk_pts_balance_to_income"] = _balance_to_income_points(
        df["current_balance"], df["annual_income"]
    ).round(2)

    df["risk_score"] = (
        df["risk_pts_utilisation"]
        + df["risk_pts_late_payments"]
        + df["risk_pts_payment_history"]
        + df["risk_pts_income"]
        + df["risk_pts_balance_to_income"]
    ).round(2).clip(0, 100)

    df["risk_band"] = assign_risk_band(df["risk_score"])
    return df


def assign_risk_band(score: pd.Series) -> pd.Series:
    """Map a numeric score to Low / Medium / High using ``config.RISK_BANDS``."""
    conditions = [
        score < config.RISK_BANDS["Low"][1],
        score < config.RISK_BANDS["Medium"][1],
    ]
    return pd.Series(
        np.select(conditions, ["Low", "Medium"], default="High"),
        index=score.index,
        name="risk_band",
    )


def main() -> None:
    config.ensure_dirs()
    customers = pd.read_csv(config.CLEAN_CUSTOMERS)
    scored = compute_risk_score(customers)
    scored.to_csv(config.CUSTOMER_ANALYTICS, index=False)

    band_counts = scored["risk_band"].value_counts().reindex(["Low", "Medium", "High"])
    print("Risk score computed for", f"{len(scored):,}", "customers")
    print(f"  mean risk_score  : {scored['risk_score'].mean():.1f}")
    print(f"  median risk_score: {scored['risk_score'].median():.1f}")
    print("  risk bands       :")
    for band, n in band_counts.items():
        print(f"    {band:<7} {n:>7,}  ({n / len(scored):.1%})")
    print(f"\nWritten to {config.CUSTOMER_ANALYTICS.relative_to(config.PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
