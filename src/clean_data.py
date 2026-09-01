"""Clean the raw data and write analysis-ready files to data/processed/.

Each fix below maps directly to a failing check in ``src/validate_data.py``.
The function logs how many rows it changed so the run is auditable.

Cleaning decisions (documented on purpose)
-----------------------------------------
* Duplicate customer rows      -> keep the first occurrence.
* Missing annual_income        -> impute the regional median (a reasonable,
                                  transparent choice for a demo; a real build
                                  would investigate why it is missing).
* Invalid age                  -> set to NaN then impute the overall median,
                                  and add an ``age_imputed`` flag.
* Utilisation outside [0, 1]   -> recompute from balance / limit and clip to
                                  [0, 1].
* Negative Purchase amounts    -> take the absolute value (assumed sign error).
* Missing merchant_category    -> fill with "Unknown".
* Orphan transactions/accounts -> drop (cannot be tied to a customer).
* Future transaction dates     -> drop (cannot be trusted).
* Future account open dates    -> cap at today.

Run::

    python -m src.clean_data
"""

from __future__ import annotations

import pandas as pd

from src import config


def _log(action: str, n: int) -> None:
    print(f"  - {action}: {n:,} row(s)")


def clean_customers(customers: pd.DataFrame) -> pd.DataFrame:
    df = customers.copy()

    before = len(df)
    df = df.drop_duplicates(subset="customer_id", keep="first").reset_index(drop=True)
    _log("dropped duplicate customer rows", before - len(df))

    # Missing income -> regional median.
    missing_income = df["annual_income"].isna()
    if missing_income.any():
        regional_median = df.groupby("region")["annual_income"].transform("median")
        overall_median = df["annual_income"].median()
        df["annual_income"] = df["annual_income"].fillna(regional_median).fillna(overall_median)
        _log("imputed missing annual_income (regional median)", int(missing_income.sum()))
    df["income_imputed"] = missing_income.astype(int)

    # Invalid age -> median + flag.
    bad_age = (df["age"] < 18) | (df["age"] > 100)
    df["age_imputed"] = bad_age.astype(int)
    if bad_age.any():
        median_age = int(df.loc[~bad_age, "age"].median())
        df.loc[bad_age, "age"] = median_age
        _log(f"imputed invalid age -> {median_age}", int(bad_age.sum()))

    # Utilisation outside [0, 1] -> recompute from balance / limit, then clip.
    bad_util = (df["credit_utilisation"] < 0) | (df["credit_utilisation"] > 1)
    if bad_util.any():
        recomputed = (df["current_balance"] / df["credit_limit"]).clip(0, 1)
        df.loc[bad_util, "credit_utilisation"] = recomputed[bad_util].round(4)
        _log("recomputed out-of-range credit_utilisation", int(bad_util.sum()))
    df["credit_utilisation"] = df["credit_utilisation"].clip(0, 1)

    # Defensive: non-positive income (none expected after imputation).
    bad_income = df["annual_income"] <= 0
    if bad_income.any():
        df.loc[bad_income, "annual_income"] = df.loc[~bad_income, "annual_income"].median()
        _log("fixed non-positive annual_income", int(bad_income.sum()))

    df["age"] = df["age"].astype(int)
    return df


def clean_accounts(accounts: pd.DataFrame, valid_customer_ids: set[str]) -> pd.DataFrame:
    df = accounts.copy()

    before = len(df)
    df = df[df["customer_id"].isin(valid_customer_ids)].reset_index(drop=True)
    _log("dropped orphan accounts", before - len(df))

    dates = pd.to_datetime(df["account_open_date"], errors="coerce")
    today = pd.Timestamp.today().normalize()
    future = dates > today
    if future.any():
        dates = dates.where(~future, today)
        _log("capped future account_open_date at today", int(future.sum()))
    dates = dates.fillna(today)
    df["account_open_date"] = dates.dt.date.astype("string")

    return df


def clean_transactions(
    transactions: pd.DataFrame, valid_customer_ids: set[str]
) -> pd.DataFrame:
    df = transactions.copy()

    before = len(df)
    df = df.drop_duplicates(subset="transaction_id", keep="first")
    _log("dropped duplicate transaction rows", before - len(df))

    before = len(df)
    df = df[df["customer_id"].isin(valid_customer_ids)]
    _log("dropped orphan transactions", before - len(df))

    # Future / unparseable dates -> drop.
    parsed = pd.to_datetime(df["transaction_date"], errors="coerce")
    cutoff = pd.Timestamp.today().normalize() + pd.Timedelta(days=1)
    keep = parsed.notna() & (parsed <= cutoff)
    _log("dropped future/unparseable transaction dates", int((~keep).sum()))
    df = df[keep].copy()
    df["transaction_date"] = parsed[keep].values

    # Negative Purchase amounts -> absolute value (assumed sign error).
    neg_purchase = (df["transaction_type"] == "Purchase") & (df["transaction_amount"] <= 0)
    if neg_purchase.any():
        df.loc[neg_purchase, "transaction_amount"] = df.loc[
            neg_purchase, "transaction_amount"
        ].abs()
        _log("corrected negative Purchase amounts", int(neg_purchase.sum()))

    # Missing merchant category -> "Unknown".
    missing_cat = df["merchant_category"].isna()
    if missing_cat.any():
        df["merchant_category"] = df["merchant_category"].fillna("Unknown")
        _log("filled missing merchant_category with 'Unknown'", int(missing_cat.sum()))

    df["is_online"] = df["is_online"].astype(int)
    df["fraud_indicator"] = df["fraud_indicator"].astype(int)

    return df.reset_index(drop=True)


def main() -> None:
    config.ensure_dirs()
    print("Cleaning raw data ...")

    customers_raw = pd.read_csv(config.RAW_CUSTOMERS)
    accounts_raw = pd.read_csv(config.RAW_ACCOUNTS)
    transactions_raw = pd.read_csv(config.RAW_TRANSACTIONS)

    print("\ncustomers:")
    customers = clean_customers(customers_raw)
    valid_ids = set(customers["customer_id"])

    print("\naccounts:")
    accounts = clean_accounts(accounts_raw, valid_ids)

    print("\ntransactions:")
    transactions = clean_transactions(transactions_raw, valid_ids)

    customers.to_csv(config.CLEAN_CUSTOMERS, index=False)
    accounts.to_csv(config.CLEAN_ACCOUNTS, index=False)
    transactions.to_csv(config.CLEAN_TRANSACTIONS, index=False)

    print("\nProcessed data written to data/processed/:")
    print(f"  customers_clean.csv     {len(customers):>8,} rows")
    print(f"  accounts_clean.csv      {len(accounts):>8,} rows")
    print(f"  transactions_clean.csv  {len(transactions):>8,} rows")


if __name__ == "__main__":
    main()
