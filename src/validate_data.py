"""Validate the raw data and write a data-quality report.

This step runs a battery of explicit checks against the raw CSVs. Each check
returns a :class:`CheckResult` with a pass/fail flag and the number of offending
rows. Nothing is modified here - fixing the issues is the job of
``src/clean_data.py``.

Run::

    python -m src.validate_data
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd

from src import config


@dataclass
class CheckResult:
    """Outcome of a single data-quality check."""

    name: str
    passed: bool
    n_bad: int
    detail: str = ""
    sample: list = field(default_factory=list)


# --------------------------------------------------------------------------- #
# Individual checks
# --------------------------------------------------------------------------- #
def check_unique_ids(df: pd.DataFrame, col: str, label: str) -> CheckResult:
    dupes = df[col][df[col].duplicated()].unique().tolist()
    return CheckResult(
        name=f"{label}: unique {col}",
        passed=len(dupes) == 0,
        n_bad=len(dupes),
        detail=f"{len(dupes)} duplicated {col} value(s)",
        sample=dupes[:5],
    )


def check_missing_values(df: pd.DataFrame, required: list[str], label: str) -> CheckResult:
    missing = {c: int(df[c].isna().sum()) for c in required if df[c].isna().any()}
    total = sum(missing.values())
    return CheckResult(
        name=f"{label}: missing values in required columns",
        passed=total == 0,
        n_bad=total,
        detail=", ".join(f"{c}={n}" for c, n in missing.items()) or "none",
        sample=list(missing.items())[:5],
    )


def check_required_columns(df: pd.DataFrame, required: list[str], label: str) -> CheckResult:
    absent = [c for c in required if c not in df.columns]
    return CheckResult(
        name=f"{label}: required columns present",
        passed=len(absent) == 0,
        n_bad=len(absent),
        detail=f"absent: {absent}" if absent else "all present",
        sample=absent,
    )


def check_age_range(customers: pd.DataFrame) -> CheckResult:
    bad = customers[(customers["age"] < 18) | (customers["age"] > 100)]
    return CheckResult(
        name="customers: age within [18, 100]",
        passed=bad.empty,
        n_bad=len(bad),
        detail=f"{len(bad)} customer(s) with implausible age",
        sample=bad["customer_id"].head(5).tolist(),
    )


def check_utilisation_range(customers: pd.DataFrame) -> CheckResult:
    bad = customers[(customers["credit_utilisation"] < 0) | (customers["credit_utilisation"] > 1)]
    return CheckResult(
        name="customers: credit_utilisation within [0, 1]",
        passed=bad.empty,
        n_bad=len(bad),
        detail=f"{len(bad)} customer(s) with utilisation outside [0, 1]",
        sample=bad["customer_id"].head(5).tolist(),
    )


def check_negative_income(customers: pd.DataFrame) -> CheckResult:
    bad = customers[customers["annual_income"] <= 0]
    return CheckResult(
        name="customers: annual_income strictly positive",
        passed=bad.empty,
        n_bad=len(bad),
        detail=f"{len(bad)} customer(s) with non-positive income",
        sample=bad["customer_id"].head(5).tolist(),
    )


def check_balance_vs_limit(customers: pd.DataFrame) -> CheckResult:
    # Allow a small tolerance for over-limit balances (fees can push a balance
    # slightly over), but flag anything more than 20% over the limit.
    bad = customers[customers["current_balance"] > customers["credit_limit"] * 1.2]
    return CheckResult(
        name="customers: current_balance not far above credit_limit",
        passed=bad.empty,
        n_bad=len(bad),
        detail=f"{len(bad)} customer(s) with balance >120% of limit",
        sample=bad["customer_id"].head(5).tolist(),
    )


def check_negative_purchase_amounts(transactions: pd.DataFrame) -> CheckResult:
    bad = transactions[
        (transactions["transaction_type"] == "Purchase")
        & (transactions["transaction_amount"] <= 0)
    ]
    return CheckResult(
        name="transactions: Purchase amounts strictly positive",
        passed=bad.empty,
        n_bad=len(bad),
        detail=f"{len(bad)} Purchase row(s) with non-positive amount",
        sample=bad["transaction_id"].head(5).tolist(),
    )


def check_payment_sign(transactions: pd.DataFrame) -> CheckResult:
    bad = transactions[
        (transactions["transaction_type"].isin(["Payment", "Refund"]))
        & (transactions["transaction_amount"] > 0)
    ]
    return CheckResult(
        name="transactions: Payment/Refund amounts are negative",
        passed=bad.empty,
        n_bad=len(bad),
        detail=f"{len(bad)} Payment/Refund row(s) with positive amount",
        sample=bad["transaction_id"].head(5).tolist(),
    )


def check_orphan_transactions(
    transactions: pd.DataFrame, customers: pd.DataFrame
) -> CheckResult:
    known = set(customers["customer_id"])
    orphans = transactions[~transactions["customer_id"].isin(known)]
    return CheckResult(
        name="transactions: customer_id exists in customers",
        passed=orphans.empty,
        n_bad=len(orphans),
        detail=f"{len(orphans)} transaction(s) referencing an unknown customer",
        sample=orphans["transaction_id"].head(5).tolist(),
    )


def check_orphan_accounts(accounts: pd.DataFrame, customers: pd.DataFrame) -> CheckResult:
    known = set(customers["customer_id"])
    orphans = accounts[~accounts["customer_id"].isin(known)]
    return CheckResult(
        name="accounts: customer_id exists in customers",
        passed=orphans.empty,
        n_bad=len(orphans),
        detail=f"{len(orphans)} account(s) referencing an unknown customer",
        sample=orphans["account_id"].head(5).tolist(),
    )


def check_future_transaction_dates(transactions: pd.DataFrame) -> CheckResult:
    dates = pd.to_datetime(transactions["transaction_date"], errors="coerce")
    now = pd.Timestamp.today().normalize() + pd.Timedelta(days=1)
    bad = transactions[(dates > now) | dates.isna()]
    return CheckResult(
        name="transactions: transaction_date not in the future / parseable",
        passed=bad.empty,
        n_bad=len(bad),
        detail=f"{len(bad)} transaction(s) with a future or unparseable date",
        sample=bad["transaction_id"].head(5).tolist(),
    )


def check_future_account_dates(accounts: pd.DataFrame) -> CheckResult:
    dates = pd.to_datetime(accounts["account_open_date"], errors="coerce")
    now = pd.Timestamp.today().normalize() + pd.Timedelta(days=1)
    bad = accounts[(dates > now) | dates.isna()]
    return CheckResult(
        name="accounts: account_open_date not in the future / parseable",
        passed=bad.empty,
        n_bad=len(bad),
        detail=f"{len(bad)} account(s) with a future or unparseable open date",
        sample=bad["account_id"].head(5).tolist(),
    )


def check_status_domain(df: pd.DataFrame, col: str, allowed: list[str], label: str) -> CheckResult:
    bad = df[~df[col].isin(allowed)]
    return CheckResult(
        name=f"{label}: {col} in allowed set",
        passed=bad.empty,
        n_bad=len(bad),
        detail=f"{len(bad)} row(s) with an unexpected {col}",
        sample=bad[col].dropna().unique().tolist()[:5],
    )


def check_account_customer_status_consistency(
    accounts: pd.DataFrame, customers: pd.DataFrame
) -> CheckResult:
    """A customer marked Defaulted should not have only Active accounts."""
    merged = accounts.merge(
        customers[["customer_id", "account_status"]],
        on="customer_id",
        suffixes=("_acc", "_cust"),
        how="inner",
    )
    defaulted_cust = merged[merged["account_status_cust"] == "Defaulted"]
    inconsistent = (
        defaulted_cust.groupby("customer_id")["account_status_acc"]
        .apply(lambda s: (s == "Active").all())
        .pipe(lambda s: s[s].index.tolist())
    )
    return CheckResult(
        name="accounts: defaulted customers have a non-Active account",
        passed=len(inconsistent) == 0,
        n_bad=len(inconsistent),
        detail=f"{len(inconsistent)} defaulted customer(s) with only Active accounts",
        sample=inconsistent[:5],
    )


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #
CUSTOMER_REQUIRED = [
    "customer_id", "age", "annual_income", "region", "customer_tenure_months",
    "credit_limit", "current_balance", "credit_utilisation", "monthly_spend",
    "payment_history_score", "late_payments", "account_status",
]
TRANSACTION_REQUIRED = [
    "transaction_id", "customer_id", "transaction_date", "transaction_amount",
    "merchant_category", "transaction_type", "location", "is_online",
    "fraud_indicator",
]
ACCOUNT_REQUIRED = [
    "account_id", "customer_id", "product_type", "credit_limit",
    "interest_rate", "account_open_date", "account_status",
]


def run_all_checks() -> list[CheckResult]:
    """Load the raw data and run every check. Returns the list of results."""
    customers = pd.read_csv(config.RAW_CUSTOMERS)
    transactions = pd.read_csv(config.RAW_TRANSACTIONS)
    accounts = pd.read_csv(config.RAW_ACCOUNTS)

    results: list[CheckResult] = [
        check_required_columns(customers, CUSTOMER_REQUIRED, "customers"),
        check_required_columns(transactions, TRANSACTION_REQUIRED, "transactions"),
        check_required_columns(accounts, ACCOUNT_REQUIRED, "accounts"),
        check_unique_ids(customers, "customer_id", "customers"),
        check_unique_ids(transactions, "transaction_id", "transactions"),
        check_unique_ids(accounts, "account_id", "accounts"),
        check_missing_values(customers, CUSTOMER_REQUIRED, "customers"),
        check_missing_values(transactions, TRANSACTION_REQUIRED, "transactions"),
        check_missing_values(accounts, ACCOUNT_REQUIRED, "accounts"),
        check_age_range(customers),
        check_negative_income(customers),
        check_utilisation_range(customers),
        check_balance_vs_limit(customers),
        check_negative_purchase_amounts(transactions),
        check_payment_sign(transactions),
        check_orphan_transactions(transactions, customers),
        check_orphan_accounts(accounts, customers),
        check_future_transaction_dates(transactions),
        check_future_account_dates(accounts),
        check_status_domain(customers, "account_status", config.ACCOUNT_STATUSES, "customers"),
        check_status_domain(accounts, "account_status", config.ACCOUNT_STATUSES, "accounts"),
        check_status_domain(transactions, "transaction_type", config.TRANSACTION_TYPES, "transactions"),
        check_account_customer_status_consistency(accounts, customers),
    ]
    return results


def write_report(results: list[CheckResult]) -> None:
    n_pass = sum(r.passed for r in results)
    lines = [
        "# Data Quality Report",
        "",
        "> Portfolio project using synthetic data. Results are illustrative and do "
        "not represent Capital One customers, systems or policies.",
        "",
        f"_Generated: {datetime.now():%Y-%m-%d %H:%M}_",
        "",
        f"**{n_pass} / {len(results)} checks passed on the raw data.** "
        "Failing checks below are the data-quality issues that "
        "`src/clean_data.py` resolves before analysis.",
        "",
        "| Check | Status | Bad rows | Detail |",
        "|-------|--------|----------|--------|",
    ]
    for r in results:
        status = "✅ pass" if r.passed else "❌ fail"
        lines.append(f"| {r.name} | {status} | {r.n_bad} | {r.detail} |")

    injected_path = config.REPORTS_DIR / "injected_issues.json"
    if injected_path.exists():
        injected = pd.read_json(injected_path, typ="series")
        lines += [
            "",
            "## Issues deliberately injected into the raw data",
            "",
            "These are added by `src/generate_data.py` so the pipeline can "
            "demonstrate detection and remediation.",
            "",
            "| Issue | Count |",
            "|-------|-------|",
        ]
        lines += [f"| {k} | {v} |" for k, v in injected.items()]

    config.DATA_QUALITY_REPORT.write_text("\n".join(lines) + "\n")


def main() -> int:
    config.ensure_dirs()
    results = run_all_checks()

    print(f"\nData quality checks ({sum(r.passed for r in results)}/{len(results)} passed)\n")
    for r in results:
        flag = "PASS" if r.passed else "FAIL"
        print(f"  [{flag}] {r.name}")
        if not r.passed:
            print(f"         -> {r.detail}  sample={r.sample}")

    write_report(results)
    print(f"\nReport written to {config.DATA_QUALITY_REPORT.relative_to(config.PROJECT_ROOT)}")

    # Exit non-zero only if a *structural* check fails (missing columns). The
    # injected row-level issues are expected on the raw data and handled by the
    # cleaning step, so they do not fail the pipeline.
    structural = [r for r in results if "required columns present" in r.name]
    return 0 if all(r.passed for r in structural) else 1


if __name__ == "__main__":
    sys.exit(main())
