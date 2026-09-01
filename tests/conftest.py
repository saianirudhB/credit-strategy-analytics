"""Shared pytest fixtures.

If the processed data is missing, the full pipeline is run once for the test
session so the suite is self-contained (``pytest`` works on a fresh clone).
"""

from __future__ import annotations

import pandas as pd
import pytest

from src import config


def _pipeline_outputs_exist() -> bool:
    return all(
        p.exists()
        for p in (
            config.CLEAN_CUSTOMERS,
            config.CLEAN_TRANSACTIONS,
            config.CLEAN_ACCOUNTS,
            config.CUSTOMER_ANALYTICS,
            config.ANALYSIS_RESULTS,
        )
    )


@pytest.fixture(scope="session", autouse=True)
def ensure_pipeline() -> None:
    if not _pipeline_outputs_exist():
        from src import run_pipeline

        run_pipeline.main()


@pytest.fixture(scope="session")
def customers() -> pd.DataFrame:
    return pd.read_csv(config.CUSTOMER_ANALYTICS)


@pytest.fixture(scope="session")
def transactions() -> pd.DataFrame:
    return pd.read_csv(config.CLEAN_TRANSACTIONS, parse_dates=["transaction_date"])


@pytest.fixture(scope="session")
def accounts() -> pd.DataFrame:
    return pd.read_csv(config.CLEAN_ACCOUNTS)


@pytest.fixture(scope="session")
def raw_customers() -> pd.DataFrame:
    return pd.read_csv(config.RAW_CUSTOMERS)
