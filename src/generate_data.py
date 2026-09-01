"""Generate the synthetic customer, account and transaction datasets.

============================================================================
SYNTHETIC DATA NOTICE
============================================================================
Every row produced by this script is randomly generated. It does NOT come
from Capital One or any other bank, and it does not describe real people,
real accounts or real spending. It exists only to demonstrate an analytics
workflow for a portfolio project.
============================================================================

Design goals
------------
1. Reproducible - a fixed seed (``config.RANDOM_SEED``) drives every draw.
2. Internally consistent - income influences limits and spend; utilisation
   influences late payments and payment-history scores; risky behaviour
   influences account status; transaction volume scales with monthly spend.
3. Deliberately imperfect - a small, documented set of data-quality issues
   is injected into the *raw* files so the validation and cleaning steps
   have something real to catch (see ``inject_data_quality_issues``).

Run::

    python -m src.generate_data
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src import config


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _round_to(values: np.ndarray, step: int) -> np.ndarray:
    """Round ``values`` to the nearest multiple of ``step``."""
    return (np.round(values / step) * step).astype(int)


# --------------------------------------------------------------------------- #
# Customers
# --------------------------------------------------------------------------- #
def generate_customers(rng: np.random.Generator, n: int) -> pd.DataFrame:
    """Build the customer table with plausible cross-field relationships."""
    customer_id = np.array([f"CUST{ i + 1:06d}" for i in range(n)])

    # Age: skewed towards working age, floored at 18.
    age = np.clip(rng.normal(44, 15, n), 18, 92).round().astype(int)

    # Region drawn from rough population weights.
    regions = np.array(list(config.UK_REGIONS))
    region_p = np.array(list(config.UK_REGIONS.values()))
    region_p = region_p / region_p.sum()
    region = rng.choice(regions, size=n, p=region_p)
    region_mult = np.array([config.REGION_INCOME_MULTIPLIER[r] for r in region])

    # Income: log-normal core, nudged by region and a mild age effect
    # (earnings tend to rise into the late 40s then plateau).
    base_income = rng.lognormal(mean=10.18, sigma=0.40, size=n)
    age_effect = 1 + 0.32 * np.exp(-((age - 48) ** 2) / (2 * 17 ** 2))
    annual_income = np.clip(base_income * region_mult * age_effect, 8_000, 375_000)
    annual_income = _round_to(annual_income, 100)

    # Tenure: uniform-ish up to 15 years, capped by age since account open.
    max_tenure = np.minimum((age - 18) * 12, 180)
    customer_tenure_months = np.floor(
        rng.beta(1.6, 2.2, n) * np.maximum(max_tenure, 1)
    ).astype(int)
    customer_tenure_months = np.clip(customer_tenure_months, 1, 180)

    # Credit limit: a fraction of income, floored/capped, rounded to £250.
    # Ratio is lower for thin-file (short tenure) and very low income customers.
    limit_ratio = rng.uniform(0.05, 0.32, n)
    limit_ratio *= np.interp(customer_tenure_months, [1, 24, 120], [0.6, 0.9, 1.1])
    credit_limit = np.clip(annual_income * limit_ratio, 500, 16_000)
    credit_limit = _round_to(credit_limit, 250).astype(float)

    # Utilisation: Beta shape, pushed up for lower-income customers and pulled
    # down for longer-tenure customers (more room to have paid down balances).
    income_pressure = np.interp(
        annual_income, [8_000, 30_000, 80_000, 375_000], [0.28, 0.12, -0.05, -0.15]
    )
    tenure_relief = np.interp(customer_tenure_months, [1, 60, 180], [0.06, 0.0, -0.05])
    credit_utilisation = np.clip(
        rng.beta(2.1, 3.7, n) + income_pressure + tenure_relief, 0.0, 0.99
    )
    credit_utilisation = credit_utilisation.round(4)

    current_balance = (credit_limit * credit_utilisation).round(2)

    # Monthly spend: driven by disposable income and how actively the card is
    # used (higher utilisation broadly means a more active card).
    spend_ratio = rng.uniform(0.03, 0.16, n) * (0.6 + 0.9 * credit_utilisation)
    monthly_spend = np.clip((annual_income / 12) * spend_ratio, 20, 9_000)
    monthly_spend = monthly_spend.round(2)

    # Late payments: Poisson whose rate rises with utilisation and financial
    # pressure and falls with income.
    late_rate = 0.04 + 0.95 * credit_utilisation ** 2.2 + income_pressure.clip(min=0) * 1.1
    late_payments = np.clip(rng.poisson(late_rate.clip(min=0.02)), 0, 12)

    # Payment-history score (0-100, higher = better): starts high, eroded by
    # utilisation and late payments, with noise.
    payment_history_score = np.clip(
        rng.normal(88, 7, n) - credit_utilisation * 22 - late_payments * 4.5,
        1,
        100,
    ).round().astype(int)

    # Account status: mostly Active. Default/dormancy probability responds to
    # behaviour.
    default_pressure = (
        0.004
        + 0.05 * (credit_utilisation > 0.9)
        + 0.03 * (late_payments >= 4)
        + 0.02 * (payment_history_score < 45)
    )
    dormant_pressure = 0.05 + 0.10 * (monthly_spend < 80)
    closed_pressure = np.full(n, 0.03)
    u = rng.uniform(0, 1, n)
    account_status = np.where(
        u < default_pressure,
        "Defaulted",
        np.where(
            u < default_pressure + closed_pressure,
            "Closed",
            np.where(u < default_pressure + closed_pressure + dormant_pressure,
                     "Dormant", "Active"),
        ),
    )

    # A-priori product/marketing segment (distinct from the analytical segment
    # produced later by src/segmentation.py).
    acquisition_segment = np.where(
        age < 24,
        "Student / Starter",
        np.where(
            annual_income >= 60_000,
            "Affluent",
            np.where(annual_income >= 35_000, "Mass Affluent", "Mass Market"),
        ),
    )

    return pd.DataFrame(
        {
            "customer_id": customer_id,
            "age": age,
            "annual_income": annual_income,
            "region": region,
            "customer_tenure_months": customer_tenure_months,
            "credit_limit": credit_limit,
            "current_balance": current_balance,
            "credit_utilisation": credit_utilisation,
            "monthly_spend": monthly_spend,
            "payment_history_score": payment_history_score,
            "late_payments": late_payments,
            "account_status": account_status,
            "acquisition_segment": acquisition_segment,
        }
    )


# --------------------------------------------------------------------------- #
# Accounts
# --------------------------------------------------------------------------- #
def generate_accounts(rng: np.random.Generator, customers: pd.DataFrame) -> pd.DataFrame:
    """One primary account per customer, plus a second account for ~15%."""
    today = pd.Timestamp(config.TODAY) if hasattr(config, "TODAY") else pd.Timestamp.today().normalize()

    rows: list[dict] = []
    seq = 0

    # Product likelihood shifts with income / age.
    for cust in customers.itertuples(index=False):
        n_accounts = 1 + int(rng.uniform(0, 1) < 0.15)
        # Split the customer's total limit across their accounts.
        if n_accounts == 1:
            limits = [cust.credit_limit]
        else:
            share = rng.uniform(0.45, 0.6)
            limits = [
                round(cust.credit_limit * share / 250) * 250,
                round(cust.credit_limit * (1 - share) / 250) * 250,
            ]

        for acc_idx in range(n_accounts):
            seq += 1
            if cust.age < 24:
                product = rng.choice(["Student", "Classic", "Rewards"], p=[0.6, 0.25, 0.15])
            elif cust.annual_income >= 60_000:
                product = rng.choice(
                    ["Platinum", "Gold", "Rewards", "Classic"], p=[0.4, 0.3, 0.2, 0.1]
                )
            elif cust.annual_income >= 35_000:
                product = rng.choice(
                    ["Gold", "Rewards", "Classic", "Balance Transfer"],
                    p=[0.3, 0.3, 0.25, 0.15],
                )
            else:
                product = rng.choice(
                    ["Classic", "Rewards", "Balance Transfer", "Student"],
                    p=[0.45, 0.25, 0.2, 0.1],
                )

            # APR: product base + risk premium from utilisation & late payments.
            risk_premium = (
                cust.credit_utilisation * 3.0
                + min(cust.late_payments, 8) * 0.4
                + rng.normal(0, 0.8)
            )
            interest_rate = round(
                config.PRODUCT_BASE_APR[product] + max(risk_premium, -2.0), 2
            )

            # Open date: roughly tenure months ago (primary account defines
            # tenure; the second account opened more recently).
            months_ago = cust.customer_tenure_months if acc_idx == 0 else int(
                rng.uniform(1, max(cust.customer_tenure_months, 2))
            )
            open_date = (today - pd.DateOffset(months=months_ago)
                        - pd.Timedelta(days=int(rng.uniform(0, 28))))

            # Account status broadly follows the customer, with some drift.
            if cust.account_status == "Defaulted":
                acc_status = "Defaulted" if acc_idx == 0 else rng.choice(
                    ["Defaulted", "Closed"], p=[0.7, 0.3]
                )
            elif cust.account_status == "Closed":
                acc_status = rng.choice(["Closed", "Active"], p=[0.8, 0.2])
            elif cust.account_status == "Dormant":
                acc_status = rng.choice(["Dormant", "Active"], p=[0.75, 0.25])
            else:
                acc_status = "Active"

            rows.append(
                {
                    "account_id": f"ACC{seq:07d}",
                    "customer_id": cust.customer_id,
                    "product_type": product,
                    "credit_limit": float(limits[acc_idx]),
                    "interest_rate": interest_rate,
                    "account_open_date": open_date.date().isoformat(),
                    "account_status": acc_status,
                }
            )

    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- #
# Transactions
# --------------------------------------------------------------------------- #
def generate_transactions(
    rng: np.random.Generator, customers: pd.DataFrame, n: int
) -> pd.DataFrame:
    """Transactions allocated to customers in proportion to monthly spend.

    Fraud is flagged on a small minority of rows and is correlated with large
    amounts, foreign / online activity, cash advances and odd transaction
    hours - the same signals the fraud-analysis step later looks for.
    """
    active = customers[customers["account_status"].isin(["Active", "Dormant"])].copy()
    weights = active["monthly_spend"].to_numpy()
    weights = weights / weights.sum()

    cust_idx = rng.choice(len(active), size=n, p=weights)
    chosen = active.iloc[cust_idx].reset_index(drop=True)

    transaction_id = np.array([f"TXN{i + 1:07d}" for i in range(n)])

    # Dates within the trailing window; more activity in recent weeks.
    today = pd.Timestamp.today().normalize()
    days_back = np.floor(rng.beta(1.3, 1.8, n) * config.TRANSACTION_WINDOW_DAYS).astype(int)
    seconds = rng.integers(0, 24 * 3600, n)
    txn_datetime = (
        pd.to_datetime(today)
        - pd.to_timedelta(days_back, unit="D")
        + pd.to_timedelta(seconds, unit="s")
    )

    # Transaction type.
    txn_type = rng.choice(
        config.TRANSACTION_TYPES, size=n, p=[0.78, 0.10, 0.05, 0.04, 0.03]
    )

    # Merchant category (cash advances forced to match the type).
    cats = np.array(list(config.MERCHANT_CATEGORIES))
    cat_p = np.array(list(config.MERCHANT_CATEGORIES.values()))
    cat_p = cat_p / cat_p.sum()
    merchant_category = rng.choice(cats, size=n, p=cat_p)
    merchant_category = np.where(
        txn_type == "Cash Advance", "Cash Advance", merchant_category
    )

    # Base amount: gamma scaled by the customer's typical transaction size
    # (monthly spend spread over ~18 transactions/month).
    typical = np.clip(chosen["monthly_spend"].to_numpy() / 18.0, 3, 500)
    amount = rng.gamma(shape=2.0, scale=typical / 2.0)

    # Category multipliers.
    cat_mult = np.select(
        [
            merchant_category == "Travel",
            merchant_category == "Retail",
            merchant_category == "Cash Advance",
            merchant_category == "Utilities",
            merchant_category == "Groceries",
            merchant_category == "Healthcare",
        ],
        [2.4, 1.5, 1.8, 1.2, 0.9, 1.3],
        default=1.0,
    )
    amount = amount * cat_mult

    # Payments / refunds are recorded as negative amounts.
    sign = np.where(np.isin(txn_type, ["Payment", "Refund"]), -1.0, 1.0)
    amount = np.round(amount * sign, 2)

    # Fees are small fixed-ish charges.
    amount = np.where(txn_type == "Fee", np.round(rng.uniform(3, 35, n), 2), amount)

    # Online flag - higher for Online Services / Retail / Travel.
    online_base = np.select(
        [
            merchant_category == "Online Services",
            np.isin(merchant_category, ["Retail", "Travel", "Entertainment"]),
        ],
        [0.95, 0.55],
        default=0.18,
    )
    is_online = rng.uniform(0, 1, n) < online_base

    # Location - mostly the customer's region hub, occasionally elsewhere in
    # the UK, rarely foreign.
    loc_roll = rng.uniform(0, 1, n)
    uk_city = rng.choice(config.UK_CITIES, size=n)
    foreign_city = rng.choice(config.FOREIGN_LOCATIONS, size=n)
    location = np.where(
        loc_roll < 0.015, foreign_city,
        np.where(loc_roll < 0.35, uk_city, chosen["region"].to_numpy()),
    )

    # ---- Fraud injection ------------------------------------------------- #
    # Rather than a latent-propensity model, we explicitly mark a small share of
    # money-out transactions as fraud and then *make them look anomalous* -
    # inflated amount, often a foreign location, often an odd hour, usually
    # online. Genuine transactions still occasionally share these traits, so a
    # detector cannot reach perfect precision. This keeps the synthetic fraud
    # signal coherent with the rules in src/fraud_analysis.py.
    money_out = np.isin(txn_type, ["Purchase", "Cash Advance"])
    fraud_indicator = np.zeros(n, dtype=int)
    candidate_idx = np.flatnonzero(money_out)
    n_fraud = int(round(0.009 * len(candidate_idx)))
    fraud_idx = rng.choice(candidate_idx, size=n_fraud, replace=False)
    fraud_indicator[fraud_idx] = 1

    # Inflate the fraudulent amounts (6x - 25x the genuine draw).
    amount[fraud_idx] = np.round(
        np.abs(amount[fraud_idx]) * rng.uniform(6, 25, n_fraud), 2
    )
    # ~62% of fraud happens at a foreign location.
    foreign_mask = fraud_idx[rng.uniform(0, 1, n_fraud) < 0.62]
    location[foreign_mask] = rng.choice(config.FOREIGN_LOCATIONS, size=len(foreign_mask))
    # ~80% of fraud is online.
    online_mask = fraud_idx[rng.uniform(0, 1, n_fraud) < 0.80]
    is_online[online_mask] = True
    # ~55% of fraud occurs between 01:00 and 05:00 - shift the timestamp.
    odd_mask = fraud_idx[rng.uniform(0, 1, n_fraud) < 0.55]
    new_secs = rng.integers(1 * 3600, 5 * 3600, len(odd_mask))
    shifted = txn_datetime[odd_mask].normalize() + pd.to_timedelta(new_secs, unit="s")
    txn_datetime = txn_datetime.to_series().reset_index(drop=True)
    txn_datetime.iloc[odd_mask] = shifted.values
    txn_datetime = pd.DatetimeIndex(txn_datetime)

    return pd.DataFrame(
        {
            "transaction_id": transaction_id,
            "customer_id": chosen["customer_id"].to_numpy(),
            "transaction_date": txn_datetime.strftime("%Y-%m-%d %H:%M:%S"),
            "transaction_amount": amount,
            "merchant_category": merchant_category,
            "transaction_type": txn_type,
            "location": location,
            "is_online": is_online.astype(int),
            "fraud_indicator": fraud_indicator,
        }
    )


# --------------------------------------------------------------------------- #
# Data-quality issue injection (documented on purpose)
# --------------------------------------------------------------------------- #
def inject_data_quality_issues(
    rng: np.random.Generator,
    customers: pd.DataFrame,
    accounts: pd.DataFrame,
    transactions: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, int]]:
    """Introduce a small, known set of defects into the raw data.

    The validation step (src/validate_data.py) should detect these and the
    cleaning step (src/clean_data.py) should resolve them. Counts are returned
    so the README / data-quality report can state exactly what was injected.
    """
    customers = customers.copy()
    accounts = accounts.copy()
    transactions = transactions.copy()

    counts: dict[str, int] = {}

    # 1. Duplicate customer rows.
    dup_idx = rng.choice(len(customers), size=25, replace=False)
    customers = pd.concat([customers, customers.iloc[dup_idx]], ignore_index=True)
    counts["duplicate_customer_rows"] = 25

    # 2. Missing annual_income.
    miss_idx = rng.choice(len(customers), size=60, replace=False)
    customers.loc[miss_idx, "annual_income"] = np.nan
    counts["missing_annual_income"] = 60

    # 3. Invalid ages (0, negative, absurd).
    age_idx = rng.choice(len(customers), size=18, replace=False)
    customers.loc[age_idx, "age"] = rng.choice([0, -5, 130, 210], size=18)
    counts["invalid_age"] = 18

    # 4. Impossible credit utilisation (> 1).
    util_idx = rng.choice(len(customers), size=12, replace=False)
    customers.loc[util_idx, "credit_utilisation"] = rng.uniform(1.4, 3.0, size=12).round(3)
    counts["impossible_utilisation"] = 12

    # 5. Negative amounts on Purchase rows (should always be positive).
    purchase_rows = transactions.index[transactions["transaction_type"] == "Purchase"]
    neg_idx = rng.choice(purchase_rows, size=35, replace=False)
    transactions.loc[neg_idx, "transaction_amount"] = -transactions.loc[
        neg_idx, "transaction_amount"
    ].abs()
    counts["negative_purchase_amount"] = 35

    # 6. Orphan transactions (customer_id not present in customers).
    orphan = transactions.iloc[:25].copy()
    orphan["transaction_id"] = [f"TXNORPH{i:03d}" for i in range(len(orphan))]
    orphan["customer_id"] = [f"CUST9{i:05d}" for i in range(len(orphan))]
    transactions = pd.concat([transactions, orphan], ignore_index=True)
    counts["orphan_transactions"] = 25

    # 7. Future-dated transactions.
    fut_idx = rng.choice(len(transactions), size=8, replace=False)
    future_dates = (pd.Timestamp.today().normalize() + pd.to_timedelta(
        rng.integers(5, 60, 8), unit="D"
    )).strftime("%Y-%m-%d %H:%M:%S")
    transactions.loc[fut_idx, "transaction_date"] = future_dates
    counts["future_dated_transactions"] = 8

    # 8. Missing merchant_category.
    cat_idx = rng.choice(len(transactions), size=40, replace=False)
    transactions.loc[cat_idx, "merchant_category"] = np.nan
    counts["missing_merchant_category"] = 40

    # 9. Account open dates in the future.
    acc_idx = rng.choice(len(accounts), size=10, replace=False)
    accounts.loc[acc_idx, "account_open_date"] = (
        pd.Timestamp.today().normalize() + pd.Timedelta(days=45)
    ).date().isoformat()
    counts["future_account_open_date"] = 10

    return customers, accounts, transactions, counts


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #
def main() -> None:
    config.ensure_dirs()
    rng = np.random.default_rng(config.RANDOM_SEED)

    print(f"Generating {config.N_CUSTOMERS:,} customers ...")
    customers = generate_customers(rng, config.N_CUSTOMERS)

    print("Generating accounts ...")
    accounts = generate_accounts(rng, customers)

    print(f"Generating {config.N_TRANSACTIONS:,} transactions ...")
    transactions = generate_transactions(rng, customers, config.N_TRANSACTIONS)

    print("Injecting documented data-quality issues into the raw data ...")
    customers, accounts, transactions, issue_counts = inject_data_quality_issues(
        rng, customers, accounts, transactions
    )

    customers.to_csv(config.RAW_CUSTOMERS, index=False)
    accounts.to_csv(config.RAW_ACCOUNTS, index=False)
    transactions.to_csv(config.RAW_TRANSACTIONS, index=False)

    print("\nRaw data written to data/raw/:")
    print(f"  customers.csv     {len(customers):>8,} rows")
    print(f"  accounts.csv      {len(accounts):>8,} rows")
    print(f"  transactions.csv  {len(transactions):>8,} rows")
    print("\nInjected data-quality issues (to be caught downstream):")
    for name, count in issue_counts.items():
        print(f"  {name:<32} {count:>4}")

    # Persist the injected-issue counts so the data-quality report can cite them.
    pd.Series(issue_counts).to_json(config.REPORTS_DIR / "injected_issues.json")


if __name__ == "__main__":
    main()
