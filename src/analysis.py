"""Exploratory analysis: compute portfolio metrics from the processed data.

Everything here is calculated from the generated data - no numbers are
hard-coded. Results are written to ``reports/analysis_results.json`` and are
consumed by the report, the recommendations step and the dashboard.

Run::

    python -m src.analysis
"""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pandas as pd

from src import config
from src.fraud_analysis import main as run_fraud_analysis
from src.segmentation import segment_summary


def _load() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    customers = pd.read_csv(config.CUSTOMER_ANALYTICS)
    transactions = pd.read_csv(config.CLEAN_TRANSACTIONS, parse_dates=["transaction_date"])
    accounts = pd.read_csv(config.CLEAN_ACCOUNTS, parse_dates=["account_open_date"])
    return customers, transactions, accounts


def _pct(mask: pd.Series) -> float:
    return round(float(mask.mean()) * 100, 2)


def portfolio_overview(customers, transactions, accounts) -> dict[str, Any]:
    active = customers["account_status"].isin(["Active", "Dormant"])
    purchases = transactions[transactions["transaction_type"] == "Purchase"]
    return {
        "n_customers": int(len(customers)),
        "n_accounts": int(len(accounts)),
        "n_transactions": int(len(transactions)),
        "transaction_date_min": str(transactions["transaction_date"].min().date()),
        "transaction_date_max": str(transactions["transaction_date"].max().date()),
        "pct_active_or_dormant": _pct(active),
        "pct_defaulted": _pct(customers["account_status"] == "Defaulted"),
        "total_credit_limit_gbp": round(float(customers["credit_limit"].sum()), 0),
        "total_current_balance_gbp": round(float(customers["current_balance"].sum()), 0),
        "portfolio_utilisation": round(
            float(customers["current_balance"].sum() / customers["credit_limit"].sum()), 4
        ),
        "total_monthly_spend_gbp": round(float(customers["monthly_spend"].sum()), 0),
        "total_purchase_value_gbp": round(float(purchases["transaction_amount"].sum()), 0),
        "avg_accounts_per_customer": round(len(accounts) / len(customers), 3),
    }


def demographics(customers) -> dict[str, Any]:
    return {
        "age_mean": round(float(customers["age"].mean()), 1),
        "age_median": float(customers["age"].median()),
        "age_p25": float(customers["age"].quantile(0.25)),
        "age_p75": float(customers["age"].quantile(0.75)),
        "annual_income_mean": round(float(customers["annual_income"].mean()), 0),
        "annual_income_median": round(float(customers["annual_income"].median()), 0),
        "customers_by_region": customers["region"].value_counts().to_dict(),
        "median_income_by_region": customers.groupby("region")["annual_income"]
        .median().round(0).sort_values(ascending=False).to_dict(),
        "tenure_months_median": float(customers["customer_tenure_months"].median()),
    }


def spending_behaviour(customers, transactions) -> dict[str, Any]:
    purchases = transactions[transactions["transaction_type"] == "Purchase"]
    by_cat = (
        purchases.groupby("merchant_category")["transaction_amount"]
        .agg(["count", "sum", "mean"]).round(2)
        .sort_values("sum", ascending=False)
    )
    return {
        "monthly_spend_mean": round(float(customers["monthly_spend"].mean()), 2),
        "monthly_spend_median": round(float(customers["monthly_spend"].median()), 2),
        "purchase_amount_mean": round(float(purchases["transaction_amount"].mean()), 2),
        "purchase_amount_median": round(float(purchases["transaction_amount"].median()), 2),
        "pct_transactions_online": _pct(transactions["is_online"] == 1),
        "spend_share_by_category_pct": (
            by_cat["sum"] / by_cat["sum"].sum() * 100
        ).round(1).to_dict(),
        "avg_ticket_by_category": by_cat["mean"].to_dict(),
        "transactions_by_type": transactions["transaction_type"].value_counts().to_dict(),
    }


def credit_and_utilisation(customers) -> dict[str, Any]:
    return {
        "utilisation_mean": round(float(customers["credit_utilisation"].mean()), 4),
        "utilisation_median": round(float(customers["credit_utilisation"].median()), 4),
        "high_utilisation_rate_gt80_pct": _pct(customers["credit_utilisation"] > 0.80),
        "very_high_utilisation_rate_gt90_pct": _pct(customers["credit_utilisation"] > 0.90),
        "credit_limit_mean_gbp": round(float(customers["credit_limit"].mean()), 0),
        "credit_limit_median_gbp": round(float(customers["credit_limit"].median()), 0),
        "utilisation_by_income_quartile": (
            customers.assign(
                income_q=pd.qcut(customers["annual_income"], 4,
                                labels=["Q1 (low)", "Q2", "Q3", "Q4 (high)"])
            )
            .groupby("income_q", observed=True)["credit_utilisation"].mean().round(3).to_dict()
        ),
    }


def payment_behaviour(customers) -> dict[str, Any]:
    return {
        "late_payment_rate_ge1_pct": _pct(customers["late_payments"] >= 1),
        "late_payment_rate_ge3_pct": _pct(customers["late_payments"] >= 3),
        "avg_late_payments": round(float(customers["late_payments"].mean()), 3),
        "payment_history_score_mean": round(float(customers["payment_history_score"].mean()), 1),
        "payment_history_score_median": float(customers["payment_history_score"].median()),
        "late_payments_by_utilisation_band": (
            customers.assign(
                util_band=pd.cut(
                    customers["credit_utilisation"],
                    [-0.01, 0.3, 0.6, 0.8, 0.9, 1.01],
                    labels=["<30%", "30-60%", "60-80%", "80-90%", ">90%"],
                )
            )
            .groupby("util_band", observed=True)["late_payments"].mean().round(3).to_dict()
        ),
    }


def risk_profile(customers) -> dict[str, Any]:
    band_counts = customers["risk_band"].value_counts()
    return {
        "risk_score_mean": round(float(customers["risk_score"].mean()), 2),
        "risk_score_median": round(float(customers["risk_score"].median()), 2),
        "risk_band_counts": band_counts.to_dict(),
        "risk_band_pct": (band_counts / len(customers) * 100).round(2).to_dict(),
        "high_risk_share_of_balance_pct": round(
            float(
                customers.loc[customers["risk_band"] == "High", "current_balance"].sum()
                / customers["current_balance"].sum() * 100
            ), 2
        ),
        "avg_risk_component_contribution": {
            "utilisation": round(float(customers["risk_pts_utilisation"].mean()), 2),
            "late_payments": round(float(customers["risk_pts_late_payments"].mean()), 2),
            "payment_history": round(float(customers["risk_pts_payment_history"].mean()), 2),
            "income": round(float(customers["risk_pts_income"].mean()), 2),
            "balance_to_income": round(float(customers["risk_pts_balance_to_income"].mean()), 2),
        },
        "default_rate_by_risk_band_pct": (
            customers.groupby("risk_band")["account_status"]
            .apply(lambda s: (s == "Defaulted").mean() * 100).round(2).to_dict()
        ),
    }


def customer_value(customers) -> dict[str, Any]:
    by_tier = customers.groupby("value_tier")["estimated_annual_value_gbp"].agg(
        ["count", "mean", "sum"]
    ).round(2)
    total_value = customers["estimated_annual_value_gbp"].sum()
    top_decile_cut = customers["estimated_annual_value_gbp"].quantile(0.9)
    top_decile = customers[customers["estimated_annual_value_gbp"] >= top_decile_cut]
    return {
        "total_estimated_annual_value_gbp": round(float(total_value), 0),
        "avg_estimated_annual_value_gbp": round(float(customers["estimated_annual_value_gbp"].mean()), 2),
        "value_by_tier": {
            tier: {"customers": int(r["count"]), "avg_value": float(r["mean"]),
                   "total_value": float(r["sum"])}
            for tier, r in by_tier.iterrows()
        },
        "top_decile_share_of_value_pct": round(
            float(top_decile["estimated_annual_value_gbp"].sum() / total_value * 100), 1
        ),
        "negative_value_customer_share_pct": _pct(customers["estimated_annual_value_gbp"] < 0),
    }


def to_native(obj):
    """Recursively convert numpy / pandas scalars to plain Python for JSON."""
    if isinstance(obj, dict):
        return {str(k): to_native(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_native(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    return obj


def main() -> dict[str, Any]:
    config.ensure_dirs()
    customers, transactions, accounts = _load()

    print("Running fraud / anomaly analysis ...")
    fraud = run_fraud_analysis()

    results: dict[str, Any] = {
        "_notice": (
            "Synthetic data. Illustrative only. Not Capital One customers, "
            "systems or policies."
        ),
        "portfolio_overview": portfolio_overview(customers, transactions, accounts),
        "demographics": demographics(customers),
        "spending_behaviour": spending_behaviour(customers, transactions),
        "credit_and_utilisation": credit_and_utilisation(customers),
        "payment_behaviour": payment_behaviour(customers),
        "risk_profile": risk_profile(customers),
        "customer_value": customer_value(customers),
        "fraud_anomaly": fraud,
        "segments": to_native(
            segment_summary(customers).reset_index().to_dict(orient="records")
        ),
    }
    results = to_native(results)

    config.ANALYSIS_RESULTS.write_text(json.dumps(results, indent=2))
    print(f"\nAnalysis results written to "
          f"{config.ANALYSIS_RESULTS.relative_to(config.PROJECT_ROOT)}")

    # Console summary of the headline numbers.
    ov = results["portfolio_overview"]
    rp = results["risk_profile"]
    print("\n--- Headline metrics ---")
    print(f"  Customers                : {ov['n_customers']:,}")
    print(f"  Transactions             : {ov['n_transactions']:,}")
    print(f"  Portfolio utilisation    : {ov['portfolio_utilisation']:.1%}")
    print(f"  High-utilisation (>80%)  : {results['credit_and_utilisation']['high_utilisation_rate_gt80_pct']}%")
    print(f"  Late-payment rate (>=1)  : {results['payment_behaviour']['late_payment_rate_ge1_pct']}%")
    print(f"  Mean risk score          : {rp['risk_score_mean']}")
    print(f"  High-risk share of base  : {rp['risk_band_pct'].get('High', 0)}%")
    print(f"  High-risk share of bal.  : {rp['high_risk_share_of_balance_pct']}%")
    print(f"  Anomaly detector P/R     : {fraud['precision']:.2f} / {fraud['recall']:.2f}")
    return results


if __name__ == "__main__":
    main()
