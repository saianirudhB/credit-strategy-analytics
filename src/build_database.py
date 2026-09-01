"""Load the processed CSVs into a local SQLite database for the SQL scripts.

Using SQLite keeps the project self-contained and reproducible - a recruiter
can run every ``.sql`` file with no database server to install.

Tables created: ``customers``, ``accounts``, ``transactions``,
``customer_analytics`` (the enriched customer table with segment + risk score),
and ``transaction_anomalies`` (per-transaction anomaly flags).

Run::

    python -m src.build_database
"""

from __future__ import annotations

import sqlite3

import pandas as pd

from src import config

TABLES: dict[str, "pd.Path | object"] = {
    "customers": config.CLEAN_CUSTOMERS,
    "accounts": config.CLEAN_ACCOUNTS,
    "transactions": config.CLEAN_TRANSACTIONS,
    "customer_analytics": config.CUSTOMER_ANALYTICS,
    "transaction_anomalies": config.PROCESSED_DIR / "transaction_anomalies.csv",
}


def main() -> None:
    config.ensure_dirs()
    if config.SQLITE_DB.exists():
        config.SQLITE_DB.unlink()

    with sqlite3.connect(config.SQLITE_DB) as conn:
        for table, path in TABLES.items():
            if not path.exists():
                print(f"  ! skipping {table}: {path.name} not found (run the pipeline first)")
                continue
            df = pd.read_csv(path)
            df.to_sql(table, conn, index=False, if_exists="replace")
            print(f"  loaded {table:<22} {len(df):>8,} rows")

        # Helpful indexes for the join-heavy queries.
        cur = conn.cursor()
        cur.executescript(
            """
            CREATE INDEX IF NOT EXISTS idx_txn_customer ON transactions(customer_id);
            CREATE INDEX IF NOT EXISTS idx_acc_customer ON accounts(customer_id);
            CREATE INDEX IF NOT EXISTS idx_ca_segment ON customer_analytics(analytical_segment);
            """
        )
        conn.commit()

    print(f"\nSQLite database written to "
          f"{config.SQLITE_DB.relative_to(config.PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
