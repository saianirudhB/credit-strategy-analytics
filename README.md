# Credit Card Customer & Lending Strategy Analytics

End-to-end **strategy-analytics** project on a **synthetic** credit-card book:
data generation → data-quality validation → cleaning → exploratory analysis →
customer segmentation → a transparent risk score → a fraud/anomaly layer →
lending-policy scenario modelling → strategic recommendations → an interactive
dashboard.

> ⚠️ **Portfolio project using synthetic data.** All data is randomly generated
> by the code in this repo. Nothing here represents Capital One (or any other
> organisation's) customers, systems, models or policies. Every number in this
> README is produced by running the pipeline (fixed seed = 42) and can be
> reproduced.

Built as a portfolio piece for a **Strategy Analyst (Graduate)** application.

---

## Table of contents

- [Project overview](#project-overview)
- [Business problem & why it matters](#business-problem--why-it-matters)
- [Architecture](#architecture)
- [Dataset](#dataset)
- [Methodology](#methodology)
- [Technologies](#technologies)
- [Install](#install)
- [Run it](#run-it)
- [Example SQL](#example-sql)
- [Key findings (from the generated data)](#key-findings-from-the-generated-data)
- [Strategic recommendations](#strategic-recommendations)
- [Limitations](#limitations)
- [Future improvements](#future-improvements)
- [Repository layout](#repository-layout)

---

## Project overview

A credit-card lender needs to understand **who its customers are**, **where
credit risk is building**, and **what changing lending policy would do** to
commercial performance and risk exposure. This project builds that analytical
scaffolding on a synthetic book of **50,000 customers**, **57,399 accounts** and
**~200,000 transactions**, and turns the output into strategy recommendations
with explicit trade-offs.

It demonstrates: quantitative analysis, Python (pandas/numpy), SQL, data
cleaning & validation, customer segmentation, credit/lending risk analysis,
fraud/anomaly analysis, scenario modelling, business problem solving, dashboard
development, and clear communication of findings.

## Business problem & why it matters

Credit limits are the core lever of a card business. Set them too low and you
leave revenue on the table and lose customers to competitors; set them too high
for the wrong customers and you grow losses and cause financial harm. Good limit
strategy needs a clear view of customer value **and** risk, an early-warning
read on stress, and an honest model of the trade-offs before anything ships. The
same segmentation and risk lenses also drive retention, collections and fraud
triage.

## Architecture

```
                +------------------+
                | generate_data.py |  synthetic customers / accounts / transactions
                +--------+---------+  (+ 233 injected data-quality issues)
                         |
                 data/raw/*.csv
                         |
                +--------v---------+
                | validate_data.py |  23 checks -> reports/data_quality_report.md
                +--------+---------+
                         |
                +--------v---------+
                |  clean_data.py   |  fix every failing check
                +--------+---------+
                         |
              data/processed/*.csv
                         |
        +----------------+-----------------+
        |                |                 |
+-------v------+ +-------v--------+ +------v----------+
|risk_analysis | | segmentation  | | fraud_analysis  |
|  (0-100)     | | (7 segments + | | (rules + eval)  |
|              | |  value proxy) | |                 |
+-------+------+ +-------+--------+ +------+----------+
        |                |                 |
        +--------+-------+--------+--------+
                 |                |
          +------v------+  +------v-----------+
          | analysis.py |  | scenario_analysis|
          | (metrics)   |  | (A / B / C)      |
          +------+------+  +------+-----------+
                 |                |
          reports/*.json   reports/*.json
                 |                |
          +------v----------------v------+     +-----------------+
          |     recommendations.py      |     | build_database  | -> SQLite
          +--------------+--------------+     +--------+--------+
                         |                             |
                 +-------v-------------+        sql/*.sql runs here
                 | dashboard/app.py    |
                 | (Streamlit, 7 pages)|
                 +---------------------+
```

`python -m src.run_pipeline` runs steps 1–9 in order (~11 seconds).

## Dataset

Synthetic, generated with a fixed seed. Relationships are designed in so the
data is analysable, not random:

- higher income → higher credit limits and spend;
- lower income / higher utilisation → more late payments, lower payment-history
  scores, higher default probability;
- transaction volume scales with monthly spend;
- fraud is injected into ~0.9% of money-out transactions and made to look
  anomalous (inflated amount, often foreign / odd-hour / online).

| Table | Rows | Selected fields |
|-------|-----:|-----------------|
| `customers` | 50,000 | `age`, `annual_income`, `region`, `customer_tenure_months`, `credit_limit`, `current_balance`, `credit_utilisation`, `monthly_spend`, `payment_history_score`, `late_payments`, `account_status` |
| `accounts` | 57,399 | `product_type`, `credit_limit`, `interest_rate`, `account_open_date`, `account_status` |
| `transactions` | ~200,000 | `transaction_date`, `transaction_amount`, `merchant_category`, `transaction_type`, `location`, `is_online`, `fraud_indicator` |

**Data quality is demonstrated, not assumed.** The generator injects 233 known
issues (duplicate IDs, missing values, invalid ages, impossible utilisations,
negative purchase amounts, orphan transactions, future dates, …). The validation
step catches all of them (14/23 raw checks pass); the cleaning step fixes them;
32 pytest assertions then verify the processed data.

## Methodology

| Area | Approach | Key output |
|------|----------|-----------|
| **Validation** | 23 explicit checks: uniqueness, ranges, referential integrity, domains, date sanity | `reports/data_quality_report.md` |
| **Risk score** | Transparent 0–100 **points** model: utilisation (35) + late payments (25) + payment history (20) + income (10) + balance-to-income (10). **Not** a credit model — see [Limitations](#limitations) | `risk_score`, `risk_band` |
| **Segmentation** | 7 rule-based segments (first match wins), e.g. *High Value / Low Risk*, *Financial Pressure*, *Potentially Vulnerable / High Utilisation* | `analytical_segment` |
| **Customer value** | Revenue proxy = interchange on spend + interest on revolving balance − expected-loss proxy − servicing cost | `estimated_annual_value_gbp` |
| **Fraud / anomaly** | 5 transparent rules on money-out transactions, points ≥ 3 flags; evaluated vs the synthetic label | precision / recall / F1 |
| **Scenarios** | A (baseline), B (+25% limit for low-risk high-value), C (−30% limit for stressed), with labelled elasticities + a sensitivity sweep | `reports/scenario_results.json` |
| **Recommendations** | Generated from the calculated metrics: finding → implication → action → trade-off → what to test next | `reports/recommendations.json` |

## Technologies

Python 3.11–3.14 · pandas · numpy · scikit-learn / scipy · SQLite (stdlib
`sqlite3`) · SQL · Streamlit · Plotly · pytest.

## Install

```bash
git clone https://github.com/saianirudhB/credit-strategy-analytics.git
cd credit-strategy-analytics

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

## Run it

```bash
# 1. Run the whole pipeline (generate -> validate -> clean -> analyse ->
#    segment -> risk -> scenarios -> recommendations -> build SQLite DB)
python -m src.run_pipeline

# ...or run the steps individually:
python -m src.generate_data
python -m src.validate_data
python -m src.clean_data
python -m src.risk_analysis
python -m src.segmentation
python -m src.analysis
python -m src.scenario_analysis
python -m src.recommendations
python -m src.build_database

# 2. Tests
pytest -q

# 3. SQL (after build_database)
sqlite3 data/processed/credit_strategy.db < sql/customer_analysis.sql
sqlite3 data/processed/credit_strategy.db < sql/risk_analysis.sql
sqlite3 data/processed/credit_strategy.db < sql/fraud_analysis.sql
sqlite3 data/processed/credit_strategy.db < sql/scenario_analysis.sql

# 4. Dashboard
streamlit run dashboard/app.py
```

### Dashboard

Seven sections: **Executive Overview**, **Customer Segmentation**, **Customer
Value**, **Credit & Risk**, **Fraud / Anomaly Analysis**, **Lending Scenario
Analysis**, **Strategic Recommendations**. KPI cards, Plotly charts, and
region / risk-band / status filters. A synthetic-data disclaimer is shown on
every page.

| Executive Overview | Lending Scenario Analysis |
|---|---|
| ![Executive Overview](docs/screenshots/01_executive_overview.png) | ![Lending Scenario Analysis](docs/screenshots/06_lending_scenarios.png) |
| **Credit & Risk** | **Fraud / Anomaly Analysis** |
| ![Credit & Risk](docs/screenshots/04_credit_and_risk.png) | ![Fraud / Anomaly Analysis](docs/screenshots/05_fraud_anomaly.png) |

More in [`docs/screenshots/`](docs/screenshots/).

## Example SQL

From `sql/risk_analysis.sql` — highest-risk customer in each segment using a CTE
and a window function:

```sql
WITH ranked AS (
    SELECT
        customer_id,
        analytical_segment,
        risk_score,
        ROW_NUMBER() OVER (PARTITION BY analytical_segment
                           ORDER BY risk_score DESC, current_balance DESC) AS rn
    FROM customer_analytics
)
SELECT customer_id, analytical_segment, risk_score
FROM ranked
WHERE rn = 1
ORDER BY risk_score DESC;
```

The four scripts together cover `SELECT` / `WHERE` / `GROUP BY` / `CASE` /
`JOIN` / CTEs / window functions (`NTILE`, `ROW_NUMBER`, running totals) /
conditional aggregation for a confusion matrix / customer-, risk- and
transaction-level analysis.

## Key findings (from the generated data)

_Reproduce with `python -m src.run_pipeline`; full detail in
`reports/strategy_report.md`._

- **Portfolio utilisation 44.8%**, but the **11.3%** of customers in the High
  risk band hold **15.1%** of balances and default at **1.5%** vs **0.5%**
  elsewhere.
- **Utilisation tracks payment stress:** average late payments rise from
  **0.17** (utilisation < 30%) to **1.06** (> 90%). The lowest income quartile
  runs **56%** utilisation vs **39%** for the highest.
- **Late-payment rate (≥1 in 12m): 30.9%**; (≥3): **1.2%**.
- **Value is concentrated:** top 10% of customers = **27%** of estimated annual
  value; **1.8%** of customers are estimated value-negative.
- **Segments:** Core 48.5% · High Value / Higher Risk 16.8% · High Value / Low
  Risk 13.0% · Financial Pressure 7.7% · Emerging 7.2% · Low Engagement 4.5% ·
  Potentially Vulnerable / High Utilisation 2.2%.
- **Anomaly detector:** flags **0.91%** of money-out transactions, **70%**
  precision / **71%** recall / **0.71** F1 vs the synthetic fraud label; flagged
  transactions average **£421** vs **£28**.
- **Scenario B** (+25% limit for ~6,300 low-risk high-value customers):
  **+£17.8m** committed exposure, **+£237k** revenue proxy, **+£33k** expected
  loss → **+£204k** net value (ranges **£102k–£408k** across the elasticity
  sweep).
- **Scenario C** (−30% limit for ~5,400 stressed customers): **−£5.0m**
  committed exposure, **−£72k** expected loss, **−£136k** revenue proxy →
  **−£64k** net value — a risk-reduction play, not a value play.

## Strategic recommendations

1. **Test targeted credit-limit increases** for High Value / Low Risk customers
   with a randomised test + hold-out control; measure real spend elasticity,
   delinquency roll and attrition before roll-out.
2. **Proactively support financial-pressure customers** (pre-arrears outreach,
   repayment options, budgeting tools) before blanket limit cuts.
3. **Use a utilisation-trend trigger** (e.g. crossing 80% for two consecutive
   statements) to route customers to support and affordability checks.
4. **Protect concentrated value** with a top-decile retention watch-list and a
   "path to profitability" programme for value-negative accounts.
5. **Run the anomaly score as a triage queue** and use it as the baseline any
   supervised fraud model must beat.

Each recommendation in `reports/recommendations.json` has: finding, business
implication, recommended action, risk/trade-off, and what to test next.

## Limitations

- **Synthetic data** — cannot validate any real hypothesis; relationships are
  the ones the generator encodes.
- **The risk score is a transparent heuristic**, not a fitted/validated model.
  No probability-of-default calibration, no fair-lending testing, no model
  governance. Not a lending-decision tool.
- **The value figure is a proxy** built from assumed rates, not P&L.
- **Scenario elasticities are assumptions** — outputs are trade-off shapes, not
  forecasts.
- **The anomaly layer is rules-based**, evaluated only on a synthetic label.
- Single six-month snapshot; no true time series / cohort ageing.

## Future improvements

- Swap the risk heuristic for a monitored model on observed repayment outcomes,
  with fairness/stability testing.
- Replace the value proxy with actual revenue and cost-to-serve.
- Estimate elasticities empirically from a limit-change experiment.
- Add device / merchant-history / velocity features to the anomaly layer and
  benchmark a supervised model.
- Extend to a multi-period panel to model transitions into arrears.
- Package the pipeline (CLI + config file), add CI to run `pytest` on push.

## Repository layout

```
credit-strategy-analytics/
├── README.md
├── requirements.txt
├── LICENSE                     # MIT + explicit "no real data" note
├── .gitignore
├── data/
│   ├── raw/                    # generated CSVs (gitignored, reproducible)
│   └── processed/              # cleaned CSVs + SQLite DB (gitignored)
├── sql/
│   ├── customer_analysis.sql
│   ├── risk_analysis.sql
│   ├── fraud_analysis.sql
│   └── scenario_analysis.sql
├── src/
│   ├── config.py               # paths, seed, reference data
│   ├── generate_data.py
│   ├── validate_data.py
│   ├── clean_data.py
│   ├── risk_analysis.py
│   ├── segmentation.py
│   ├── fraud_analysis.py
│   ├── analysis.py
│   ├── scenario_analysis.py
│   ├── recommendations.py
│   ├── build_database.py
│   └── run_pipeline.py
├── dashboard/
│   └── app.py                  # Streamlit, 7 pages
├── tests/
│   ├── conftest.py
│   ├── test_data_quality.py
│   └── test_analytics.py
├── notebooks/
│   └── exploratory_analysis.ipynb
└── reports/
    ├── strategy_report.md
    └── (generated: analysis_results.json, scenario_results.json,
         recommendations.json, data_quality_report.md)
```
