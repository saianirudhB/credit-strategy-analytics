"""Analytical fraud / anomaly detection on the transaction data.

METHOD
------
A transparent, rules-based anomaly score plus a light statistical check:

1. **Large amount for this customer** - purchase far above the customer's own
   typical purchase size (robust threshold from their median and 95th
   percentile). Flags "this spend is unusual *for this person*".
2. **Foreign location** - purchase in a non-UK location.
3. **Odd hour** - transaction between 01:00 and 05:00 *and* above the
   customer's median purchase.
4. **Elevated cash advance** - cash advance above 3x the customer's median.
5. **High-value online** - online purchase above the customer's 90th
   percentile.

Each rule contributes points; transactions above a points threshold are
flagged as anomalies. We then compare the flagged set against the synthetic
``fraud_indicator`` to report precision / recall.

WHY THIS APPROACH
-----------------
* Fully explainable - every flag can be traced to a specific rule.
* No training data or labels required at scoring time.
* Cheap to run and easy for a strategy/ops team to tune.

LIMITATIONS
-----------
* Rules and thresholds are hand-set, not learned - they will miss novel
  fraud patterns and over-flag unusual-but-genuine behaviour.
* No network / device / merchant-history features, which real fraud systems
  rely on heavily.
* Evaluated here against a *synthetic* fraud flag, so the precision/recall
  numbers describe this dataset only and are not a benchmark.
* This is NOT production fraud detection.

Run::

    python -m src.fraud_analysis
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src import config

ODD_HOUR_START, ODD_HOUR_END = 1, 5
ANOMALY_POINT_THRESHOLD = 3.0

RULE_POINTS = {
    "large_amount": 3.0,
    "foreign_location": 2.0,
    "odd_hour": 1.0,
    "elevated_cash_advance": 1.0,
    "high_value_online": 1.0,
}


def score_anomalies(transactions: pd.DataFrame) -> pd.DataFrame:
    """Return the purchase-side transactions with anomaly rule flags, an
    ``anomaly_score`` and an ``anomaly_flag`` column."""
    df = transactions.copy()
    df["transaction_date"] = pd.to_datetime(df["transaction_date"])

    # Focus on money-out activity (purchases and cash advances).
    spend = df[df["transaction_type"].isin(["Purchase", "Cash Advance"])].copy()
    spend["amount_abs"] = spend["transaction_amount"].abs()

    # Per-customer spend profile. The median and 90th percentile are used
    # because they are robust to a single large (potentially fraudulent) row.
    grp = spend.groupby("customer_id")["amount_abs"]
    cust_median = grp.transform("median")
    cust_p90 = grp.transform(lambda s: s.quantile(0.90))
    cust_std = grp.transform("std").fillna(0.0)
    spend["amount_zscore"] = np.where(
        cust_std > 0, (spend["amount_abs"] - grp.transform("mean")) / cust_std, 0.0
    ).round(2)

    # 1. Large amount for this customer: > 6x their median purchase, with a
    #    £300 floor so tiny-median customers are not swamped with flags.
    large_threshold = np.maximum(cust_median * 6, 300.0)
    spend["flag_large_amount"] = spend["amount_abs"] > large_threshold

    # 2. Foreign location.
    spend["flag_foreign_location"] = spend["location"].isin(config.FOREIGN_LOCATIONS)

    # 3. Odd hour AND above the customer's median.
    hr = spend["transaction_date"].dt.hour
    spend["flag_odd_hour"] = (
        (hr >= ODD_HOUR_START) & (hr <= ODD_HOUR_END)
        & (spend["amount_abs"] > cust_median)
    )

    # 4. Elevated cash advance.
    spend["flag_elevated_cash_advance"] = (
        (spend["transaction_type"] == "Cash Advance")
        & (spend["amount_abs"] > cust_median * 3)
    )

    # 5. High-value online.
    spend["flag_high_value_online"] = (
        (spend["is_online"] == 1) & (spend["amount_abs"] > cust_p90)
    )

    spend["anomaly_score"] = (
        spend["flag_large_amount"] * RULE_POINTS["large_amount"]
        + spend["flag_foreign_location"] * RULE_POINTS["foreign_location"]
        + spend["flag_odd_hour"] * RULE_POINTS["odd_hour"]
        + spend["flag_elevated_cash_advance"] * RULE_POINTS["elevated_cash_advance"]
        + spend["flag_high_value_online"] * RULE_POINTS["high_value_online"]
    )
    spend["anomaly_flag"] = spend["anomaly_score"] >= ANOMALY_POINT_THRESHOLD

    return spend


def evaluate(scored: pd.DataFrame) -> dict:
    """Compare anomaly flags to the synthetic fraud_indicator."""
    flagged = scored["anomaly_flag"]
    actual = scored["fraud_indicator"] == 1

    tp = int((flagged & actual).sum())
    fp = int((flagged & ~actual).sum())
    fn = int((~flagged & actual).sum())

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

    return {
        "scored_transactions": int(len(scored)),
        "flagged_transactions": int(flagged.sum()),
        "flagged_rate": round(float(flagged.mean()), 4),
        "synthetic_fraud_transactions": int(actual.sum()),
        "synthetic_fraud_rate": round(float(actual.mean()), 4),
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "rule_hit_rates": {
            rule: round(float(scored[f"flag_{rule}"].mean()), 4)
            for rule in RULE_POINTS
        },
        "avg_amount_flagged": round(float(scored.loc[flagged, "amount_abs"].mean()), 2),
        "avg_amount_not_flagged": round(float(scored.loc[~flagged, "amount_abs"].mean()), 2),
    }


def main() -> dict:
    config.ensure_dirs()
    transactions = pd.read_csv(config.CLEAN_TRANSACTIONS)
    scored = score_anomalies(transactions)
    results = evaluate(scored)

    # Persist the per-transaction anomaly flags for the dashboard.
    keep_cols = [
        "transaction_id", "customer_id", "transaction_date", "transaction_amount",
        "amount_abs", "merchant_category", "transaction_type", "location",
        "is_online", "amount_zscore", "flag_large_amount", "flag_foreign_location",
        "flag_odd_hour", "flag_elevated_cash_advance", "flag_high_value_online",
        "anomaly_score", "anomaly_flag", "fraud_indicator",
    ]
    scored[keep_cols].to_csv(config.PROCESSED_DIR / "transaction_anomalies.csv", index=False)

    print("Fraud / anomaly analysis")
    for k, v in results.items():
        print(f"  {k}: {v}")
    return results


if __name__ == "__main__":
    main()
