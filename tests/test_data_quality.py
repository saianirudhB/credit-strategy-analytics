"""Data-quality tests for the *processed* (cleaned) data.

These assert that ``src/clean_data.py`` produced analysis-ready tables: unique
keys, valid ranges, referential integrity and required columns. They should all
pass on a clean run of the pipeline.
"""

from __future__ import annotations

import pandas as pd

from src import config

CUSTOMER_REQUIRED = [
    "customer_id", "age", "annual_income", "region", "customer_tenure_months",
    "credit_limit", "current_balance", "credit_utilisation", "monthly_spend",
    "payment_history_score", "late_payments", "account_status",
    "risk_score", "risk_band", "analytical_segment", "estimated_annual_value_gbp",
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


# --------------------------------------------------------------------------- #
# Required columns
# --------------------------------------------------------------------------- #
def test_customer_required_columns(customers: pd.DataFrame) -> None:
    assert set(CUSTOMER_REQUIRED).issubset(customers.columns)


def test_transaction_required_columns(transactions: pd.DataFrame) -> None:
    assert set(TRANSACTION_REQUIRED).issubset(transactions.columns)


def test_account_required_columns(accounts: pd.DataFrame) -> None:
    assert set(ACCOUNT_REQUIRED).issubset(accounts.columns)


# --------------------------------------------------------------------------- #
# Unique identifiers
# --------------------------------------------------------------------------- #
def test_customer_ids_unique(customers: pd.DataFrame) -> None:
    assert customers["customer_id"].is_unique


def test_transaction_ids_unique(transactions: pd.DataFrame) -> None:
    assert transactions["transaction_id"].is_unique


def test_account_ids_unique(accounts: pd.DataFrame) -> None:
    assert accounts["account_id"].is_unique


# --------------------------------------------------------------------------- #
# Referential integrity (no orphans)
# --------------------------------------------------------------------------- #
def test_no_orphan_transactions(customers: pd.DataFrame, transactions: pd.DataFrame) -> None:
    known = set(customers["customer_id"])
    assert transactions["customer_id"].isin(known).all()


def test_no_orphan_accounts(customers: pd.DataFrame, accounts: pd.DataFrame) -> None:
    known = set(customers["customer_id"])
    assert accounts["customer_id"].isin(known).all()


def test_every_customer_has_an_account(customers: pd.DataFrame, accounts: pd.DataFrame) -> None:
    assert set(customers["customer_id"]).issubset(set(accounts["customer_id"]))


# --------------------------------------------------------------------------- #
# Value ranges
# --------------------------------------------------------------------------- #
def test_no_missing_values_in_required_columns(customers, transactions, accounts) -> None:
    assert customers[CUSTOMER_REQUIRED].notna().all().all()
    assert transactions[TRANSACTION_REQUIRED].notna().all().all()
    assert accounts[ACCOUNT_REQUIRED].notna().all().all()


def test_age_within_valid_range(customers: pd.DataFrame) -> None:
    assert customers["age"].between(18, 100).all()


def test_income_positive(customers: pd.DataFrame) -> None:
    assert (customers["annual_income"] > 0).all()


def test_utilisation_within_zero_one(customers: pd.DataFrame) -> None:
    assert customers["credit_utilisation"].between(0, 1).all()


def test_credit_limit_positive(customers: pd.DataFrame) -> None:
    assert (customers["credit_limit"] > 0).all()


def test_balance_not_far_above_limit(customers: pd.DataFrame) -> None:
    assert (customers["current_balance"] <= customers["credit_limit"] * 1.2).all()


def test_purchase_amounts_positive(transactions: pd.DataFrame) -> None:
    purchases = transactions[transactions["transaction_type"] == "Purchase"]
    assert (purchases["transaction_amount"] > 0).all()


def test_payment_amounts_negative(transactions: pd.DataFrame) -> None:
    pays = transactions[transactions["transaction_type"].isin(["Payment", "Refund"])]
    assert (pays["transaction_amount"] <= 0).all()


def test_transaction_dates_not_in_future(transactions: pd.DataFrame) -> None:
    cutoff = pd.Timestamp.today().normalize() + pd.Timedelta(days=1)
    assert (transactions["transaction_date"] <= cutoff).all()


def test_status_domains(customers: pd.DataFrame, accounts: pd.DataFrame,
                        transactions: pd.DataFrame) -> None:
    assert set(customers["account_status"]).issubset(config.ACCOUNT_STATUSES)
    assert set(accounts["account_status"]).issubset(config.ACCOUNT_STATUSES)
    assert set(transactions["transaction_type"]).issubset(config.TRANSACTION_TYPES)


def test_flags_are_binary(transactions: pd.DataFrame) -> None:
    assert set(transactions["is_online"].unique()).issubset({0, 1})
    assert set(transactions["fraud_indicator"].unique()).issubset({0, 1})
