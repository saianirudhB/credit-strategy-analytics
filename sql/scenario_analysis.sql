-- ============================================================================
-- scenario_analysis.sql
-- Lending-policy scenario analysis in SQL (mirrors src/scenario_analysis.py).
--
-- SYNTHETIC data. Elasticities are ROUND-NUMBER ASSUMPTIONS, not estimates.
-- The output shows the shape of a trade-off, not a forecast.
--
-- Assumptions used below:
--   * Scenario B: +25% limit for Low-risk, High-value, utilisation < 60%.
--     Customers spend 10p of every extra £1 of limit (SPEND_ELASTICITY_UP).
--   * Scenario C: -30% limit for High-risk band or the vulnerable segment,
--     floored at the greater of £500 and current balance; balances that end
--     up over the new limit are assumed 60% repaid.
--   * Incremental annual spend = incremental balance x 2.0 (card turnover).
--   * Interchange 1.5% of spend; interest = 45% of balance x 22.9% APR;
--     expected loss = balance x 12% x risk_score/100.
--
-- Run:  sqlite3 data/processed/credit_strategy.db < sql/scenario_analysis.sql
-- ============================================================================

.headers on
.mode column

-- ----------------------------------------------------------------------------
-- 1. Scenario B - targeted limit increase.
-- ----------------------------------------------------------------------------
WITH scoped AS (
    SELECT
        customer_id,
        risk_score,
        credit_limit,
        current_balance,
        CASE
            WHEN risk_band = 'Low'
             AND value_tier = 'High'
             AND credit_utilisation < 0.60
             AND account_status IN ('Active', 'Dormant')
            THEN 1 ELSE 0
        END AS in_scope
    FROM customer_analytics
),
modelled AS (
    SELECT
        *,
        CASE WHEN in_scope = 1
             THEN ROUND(credit_limit * 1.25) ELSE credit_limit END AS new_limit
    FROM scoped
),
balances AS (
    SELECT
        *,
        (new_limit - credit_limit)                        AS delta_limit,
        CASE WHEN in_scope = 1 THEN
            MIN(current_balance + 0.10 * (new_limit - credit_limit),
                0.90 * new_limit)
        ELSE current_balance END                          AS new_balance
    FROM modelled
)
SELECT
    'B: +25% limit, Low-risk high-value, util < 60%'     AS scenario,
    SUM(in_scope)                                        AS customers_affected,
    ROUND(SUM(delta_limit), 0)                           AS delta_committed_limit,
    ROUND(SUM(new_balance - current_balance), 0)         AS delta_balance,
    ROUND(SUM((new_balance - current_balance) * 2.0) * 0.015, 0) AS delta_interchange_annual,
    ROUND(SUM((new_balance - current_balance) * 0.45 * 0.229), 0) AS delta_interest_annual,
    ROUND(SUM((new_balance - current_balance) * 0.12 * risk_score / 100.0), 0)
                                                        AS delta_expected_loss,
    ROUND(
        SUM((new_balance - current_balance) * 2.0) * 0.015
        + SUM((new_balance - current_balance) * 0.45 * 0.229)
        - SUM((new_balance - current_balance) * 0.12 * risk_score / 100.0), 0)
                                                        AS net_value_delta
FROM balances;

-- ----------------------------------------------------------------------------
-- 2. Scenario C - conservative limits for stressed customers.
-- ----------------------------------------------------------------------------
WITH scoped AS (
    SELECT
        customer_id,
        risk_score,
        credit_limit,
        current_balance,
        CASE
            WHEN (risk_band = 'High'
                  OR analytical_segment = 'Potentially Vulnerable / High Utilisation')
             AND account_status IN ('Active', 'Dormant')
            THEN 1 ELSE 0
        END AS in_scope
    FROM customer_analytics
),
modelled AS (
    SELECT
        *,
        CASE WHEN in_scope = 1
             THEN MAX(ROUND(credit_limit * 0.70), current_balance, 500)
             ELSE credit_limit END AS new_limit
    FROM scoped
),
balances AS (
    SELECT
        *,
        CASE WHEN in_scope = 1 THEN
            MIN(current_balance
                - 0.60 * MAX(current_balance - new_limit, 0)
                - 0.05 * current_balance,
                new_limit)
        ELSE current_balance END AS new_balance
    FROM modelled
)
SELECT
    'C: -30% limit, High-risk / vulnerable'              AS scenario,
    SUM(in_scope)                                        AS customers_affected,
    ROUND(SUM(new_limit - credit_limit), 0)              AS delta_committed_limit,
    ROUND(SUM(new_balance - current_balance), 0)         AS delta_balance,
    ROUND(SUM((new_balance - current_balance) * 0.45 * 0.229), 0) AS delta_interest_annual,
    ROUND(SUM((current_balance - new_balance) * 0.12 * risk_score / 100.0), 0)
                                                        AS expected_loss_reduction
FROM balances;

-- ----------------------------------------------------------------------------
-- 3. Baseline exposure for reference.
-- ----------------------------------------------------------------------------
SELECT
    'A: baseline (no change)'                        AS scenario,
    COUNT(*)                                         AS customers,
    ROUND(SUM(credit_limit), 0)                      AS total_committed_limit,
    ROUND(SUM(current_balance), 0)                   AS total_balance,
    ROUND(SUM(current_balance) / SUM(credit_limit), 4) AS portfolio_utilisation
FROM customer_analytics;
