"""Rule-based analytical customer segmentation.

The segments are defined by transparent business rules, not a clustering
algorithm, so that every customer's segment can be explained in one sentence.
This mirrors how a strategy team would define actionable portfolio cuts.

Inputs used
-----------
* ``estimated_annual_value_gbp`` - a simple revenue proxy built here (see
  :func:`estimate_customer_value`).
* ``risk_band`` - from ``src/risk_analysis.py``.
* ``credit_utilisation``, ``customer_tenure_months``, ``monthly_spend``,
  ``late_payments`` - from the cleaned customer table.

Segment definitions (evaluated top to bottom; first match wins)
--------------------------------------------------------------
1. Potentially Vulnerable / High Utilisation - utilisation >= 90%
   (regardless of value; this cut is about customer outcomes, not profit).
2. High Value / Low Risk - value in the top 30% and risk band Low.
3. High Value / Higher Risk - value in the top 30% and risk band Medium/High.
4. Financial Pressure - High risk band OR (utilisation >= 70% AND
   late_payments >= 2), and not already matched above.
5. Emerging Customers - tenure < 12 months and not matched above.
6. Low Engagement - monthly_spend in the bottom 25% and utilisation < 30%.
7. Core - everyone else (mid value, manageable risk).

VALUE PROXY - all coefficients are illustrative assumptions, not Capital One
economics. See README "Limitations".
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src import config

# --- Value proxy assumptions (illustrative) -------------------------------- #
INTERCHANGE_RATE = 0.015          # merchant fee proxy on spend
REVOLVING_SHARE = 0.45            # assumed share of balance carried month-to-month
ASSUMED_APR = 0.229               # blended APR used for the interest proxy
EXPECTED_LOSS_RATE_AT_MAX_RISK = 0.12  # loss on balance for a risk_score of 100
SERVICING_COST_ANNUAL = 55       # assumed fixed cost to service an account/year
                                 # (servicing + rewards + funding drag proxy)


def estimate_customer_value(customers: pd.DataFrame) -> pd.Series:
    """Illustrative estimated annual value (GBP) per customer.

    value = card-spend interchange + revolving-interest proxy
            - expected-loss proxy (scaled by risk_score) - servicing cost
    """
    interchange = customers["monthly_spend"] * 12 * INTERCHANGE_RATE
    interest = customers["current_balance"] * REVOLVING_SHARE * ASSUMED_APR
    expected_loss = (
        customers["current_balance"]
        * EXPECTED_LOSS_RATE_AT_MAX_RISK
        * (customers["risk_score"] / 100)
    )
    return (interchange + interest - expected_loss - SERVICING_COST_ANNUAL).round(2)


def assign_segments(customers: pd.DataFrame) -> pd.DataFrame:
    """Return ``customers`` with ``estimated_annual_value_gbp``, ``value_tier``
    and ``analytical_segment`` columns added."""
    df = customers.copy()

    df["estimated_annual_value_gbp"] = estimate_customer_value(df)

    value_hi = df["estimated_annual_value_gbp"].quantile(0.70)
    value_lo = df["estimated_annual_value_gbp"].quantile(0.30)
    df["value_tier"] = np.select(
        [df["estimated_annual_value_gbp"] >= value_hi,
         df["estimated_annual_value_gbp"] <= value_lo],
        ["High", "Low"],
        default="Medium",
    )

    spend_p25 = df["monthly_spend"].quantile(0.25)
    high_value = df["estimated_annual_value_gbp"] >= value_hi

    conditions = [
        df["credit_utilisation"] >= 0.90,
        high_value & (df["risk_band"] == "Low"),
        high_value & (df["risk_band"].isin(["Medium", "High"])),
        (df["risk_band"] == "High")
        | ((df["credit_utilisation"] >= 0.70) & (df["late_payments"] >= 2)),
        df["customer_tenure_months"] < 12,
        (df["monthly_spend"] <= spend_p25) & (df["credit_utilisation"] < 0.30),
    ]
    choices = [
        "Potentially Vulnerable / High Utilisation",
        "High Value / Low Risk",
        "High Value / Higher Risk",
        "Financial Pressure",
        "Emerging Customers",
        "Low Engagement",
    ]
    df["analytical_segment"] = np.select(conditions, choices, default="Core")
    return df


def segment_summary(customers: pd.DataFrame) -> pd.DataFrame:
    """Segment-level profile table used by the report and dashboard."""
    grouped = customers.groupby("analytical_segment")
    summary = pd.DataFrame({
        "customers": grouped.size(),
        "pct_of_base": (grouped.size() / len(customers) * 100).round(1),
        "avg_annual_income": grouped["annual_income"].mean().round(0),
        "avg_monthly_spend": grouped["monthly_spend"].mean().round(2),
        "avg_utilisation": grouped["credit_utilisation"].mean().round(3),
        "avg_late_payments": grouped["late_payments"].mean().round(2),
        "avg_payment_history": grouped["payment_history_score"].mean().round(1),
        "avg_risk_score": grouped["risk_score"].mean().round(1),
        "pct_high_risk": (grouped["risk_band"].apply(lambda s: (s == "High").mean()) * 100).round(1),
        "avg_estimated_value_gbp": grouped["estimated_annual_value_gbp"].mean().round(2),
        "total_credit_limit_gbp": grouped["credit_limit"].sum().round(0),
        "total_current_balance_gbp": grouped["current_balance"].sum().round(0),
    })
    return summary.sort_values("customers", ascending=False)


def main() -> None:
    config.ensure_dirs()
    customers = pd.read_csv(config.CUSTOMER_ANALYTICS)
    segmented = assign_segments(customers)
    segmented.to_csv(config.CUSTOMER_ANALYTICS, index=False)

    summary = segment_summary(segmented)
    print("Analytical segments:\n")
    print(summary.to_string())
    print(f"\nWritten to {config.CUSTOMER_ANALYTICS.relative_to(config.PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
