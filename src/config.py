"""Central configuration: paths, constants and shared reference data.

Everything that multiple pipeline steps need to agree on lives here so the
project stays reproducible and easy to reason about.
"""

from __future__ import annotations

from pathlib import Path

# --------------------------------------------------------------------------- #
# Paths
# --------------------------------------------------------------------------- #
PROJECT_ROOT: Path = Path(__file__).resolve().parents[1]

DATA_DIR: Path = PROJECT_ROOT / "data"
RAW_DIR: Path = DATA_DIR / "raw"
PROCESSED_DIR: Path = DATA_DIR / "processed"
REPORTS_DIR: Path = PROJECT_ROOT / "reports"
SQL_DIR: Path = PROJECT_ROOT / "sql"

# Raw (as-generated, deliberately contains data-quality issues)
RAW_CUSTOMERS: Path = RAW_DIR / "customers.csv"
RAW_TRANSACTIONS: Path = RAW_DIR / "transactions.csv"
RAW_ACCOUNTS: Path = RAW_DIR / "accounts.csv"

# Processed (cleaned + enriched with segment and risk score)
CLEAN_CUSTOMERS: Path = PROCESSED_DIR / "customers_clean.csv"
CLEAN_TRANSACTIONS: Path = PROCESSED_DIR / "transactions_clean.csv"
CLEAN_ACCOUNTS: Path = PROCESSED_DIR / "accounts_clean.csv"
CUSTOMER_ANALYTICS: Path = PROCESSED_DIR / "customer_analytics.csv"

# Analysis outputs
ANALYSIS_RESULTS: Path = REPORTS_DIR / "analysis_results.json"
SCENARIO_RESULTS: Path = REPORTS_DIR / "scenario_results.json"
RECOMMENDATIONS_JSON: Path = REPORTS_DIR / "recommendations.json"
DATA_QUALITY_REPORT: Path = REPORTS_DIR / "data_quality_report.md"

# SQLite database (built from the processed data for the SQL scripts)
SQLITE_DB: Path = PROCESSED_DIR / "credit_strategy.db"

# --------------------------------------------------------------------------- #
# Reproducibility
# --------------------------------------------------------------------------- #
RANDOM_SEED: int = 42

# --------------------------------------------------------------------------- #
# Dataset size
# --------------------------------------------------------------------------- #
N_CUSTOMERS: int = 50_000
N_TRANSACTIONS: int = 200_000
TRANSACTION_WINDOW_DAYS: int = 180

# --------------------------------------------------------------------------- #
# Reference data (UK-flavoured, entirely illustrative)
# --------------------------------------------------------------------------- #
UK_REGIONS: dict[str, float] = {
    "London": 0.17,
    "South East": 0.15,
    "North West": 0.11,
    "East of England": 0.10,
    "West Midlands": 0.09,
    "South West": 0.09,
    "Yorkshire and the Humber": 0.08,
    "East Midlands": 0.07,
    "Scotland": 0.08,
    "Wales": 0.05,
    "North East": 0.04,
    "Northern Ireland": 0.03,
}

# Rough regional income multipliers (London higher, etc.) - illustrative only.
REGION_INCOME_MULTIPLIER: dict[str, float] = {
    "London": 1.28,
    "South East": 1.15,
    "East of England": 1.04,
    "South West": 0.98,
    "Scotland": 0.98,
    "West Midlands": 0.95,
    "North West": 0.95,
    "Yorkshire and the Humber": 0.90,
    "East Midlands": 0.92,
    "Wales": 0.88,
    "North East": 0.87,
    "Northern Ireland": 0.88,
}

PRODUCT_TYPES: list[str] = [
    "Classic",
    "Rewards",
    "Gold",
    "Platinum",
    "Balance Transfer",
    "Student",
]

# Representative purchase APR by product (%). Illustrative, not a rate card.
PRODUCT_BASE_APR: dict[str, float] = {
    "Classic": 24.9,
    "Rewards": 23.9,
    "Gold": 21.9,
    "Platinum": 18.9,
    "Balance Transfer": 22.9,
    "Student": 27.9,
}

MERCHANT_CATEGORIES: dict[str, float] = {
    "Groceries": 0.22,
    "Dining": 0.13,
    "Retail": 0.15,
    "Fuel": 0.10,
    "Travel": 0.08,
    "Entertainment": 0.08,
    "Utilities": 0.07,
    "Online Services": 0.09,
    "Healthcare": 0.05,
    "Cash Advance": 0.03,
}

TRANSACTION_TYPES: list[str] = ["Purchase", "Payment", "Refund", "Cash Advance", "Fee"]

UK_CITIES: list[str] = [
    "London",
    "Manchester",
    "Birmingham",
    "Leeds",
    "Glasgow",
    "Liverpool",
    "Bristol",
    "Sheffield",
    "Edinburgh",
    "Cardiff",
    "Nottingham",
    "Newcastle",
    "Belfast",
    "Leicester",
    "Southampton",
]

# A small set of non-UK locations used to seed "unusual location" anomalies.
FOREIGN_LOCATIONS: list[str] = [
    "Dublin, IE",
    "Paris, FR",
    "Madrid, ES",
    "Lagos, NG",
    "New York, US",
    "Dubai, AE",
    "Bangkok, TH",
]

ACCOUNT_STATUSES: list[str] = ["Active", "Dormant", "Defaulted", "Closed"]

# --------------------------------------------------------------------------- #
# Risk score configuration (transparent, rules-based - see risk_analysis.py)
# --------------------------------------------------------------------------- #
RISK_BANDS: dict[str, tuple[float, float]] = {
    "Low": (0.0, 25.0),
    "Medium": (25.0, 50.0),
    "High": (50.0, 100.01),
}


def ensure_dirs() -> None:
    """Create the data/report directories if they do not yet exist."""
    for directory in (RAW_DIR, PROCESSED_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)
