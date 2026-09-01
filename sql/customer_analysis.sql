-- ============================================================================
-- customer_analysis.sql
-- Customer-level demographics, value and segmentation analysis.
--
-- Portfolio project using SYNTHETIC data. Illustrative only - not Capital One
-- customers, systems or policies.
--
-- Run:  sqlite3 data/processed/credit_strategy.db < sql/customer_analysis.sql
-- (build the DB first with:  python -m src.build_database)
-- ============================================================================

.headers on
.mode column

-- ----------------------------------------------------------------------------
-- 1. Portfolio snapshot: one row summarising the whole book.
-- ----------------------------------------------------------------------------
SELECT
    COUNT(*)                                             AS customers,
    ROUND(AVG(age), 1)                                   AS avg_age,
    ROUND(AVG(annual_income), 0)                         AS avg_income,
    ROUND(AVG(monthly_spend), 2)                         AS avg_monthly_spend,
    ROUND(AVG(credit_utilisation), 3)                    AS avg_utilisation,
    ROUND(SUM(current_balance) / SUM(credit_limit), 4)   AS portfolio_utilisation,
    ROUND(SUM(credit_limit), 0)                          AS total_credit_limit,
    ROUND(SUM(current_balance), 0)                       AS total_balance
FROM customer_analytics;

-- ----------------------------------------------------------------------------
-- 2. Region breakdown with a CASE-based income banding.
-- ----------------------------------------------------------------------------
SELECT
    region,
    COUNT(*)                                     AS customers,
    ROUND(AVG(annual_income), 0)                 AS avg_income,
    SUM(CASE WHEN annual_income < 25000 THEN 1 ELSE 0 END) AS n_lower_income,
    SUM(CASE WHEN annual_income >= 60000 THEN 1 ELSE 0 END) AS n_higher_income,
    ROUND(AVG(credit_utilisation), 3)            AS avg_utilisation
FROM customer_analytics
GROUP BY region
ORDER BY customers DESC;

-- ----------------------------------------------------------------------------
-- 3. Analytical segment profile (size, spend, utilisation, risk, value).
-- ----------------------------------------------------------------------------
SELECT
    analytical_segment,
    COUNT(*)                                                  AS customers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)        AS pct_of_base,
    ROUND(AVG(monthly_spend), 2)                              AS avg_spend,
    ROUND(AVG(credit_utilisation), 3)                         AS avg_util,
    ROUND(AVG(late_payments), 2)                              AS avg_late_pmts,
    ROUND(AVG(risk_score), 1)                                 AS avg_risk_score,
    ROUND(AVG(estimated_annual_value_gbp), 2)                 AS avg_value,
    ROUND(SUM(estimated_annual_value_gbp), 0)                 AS total_value
FROM customer_analytics
GROUP BY analytical_segment
ORDER BY total_value DESC;

-- ----------------------------------------------------------------------------
-- 4. Customer value deciles - how concentrated is value?
--    CTE + NTILE window function.
-- ----------------------------------------------------------------------------
WITH ranked AS (
    SELECT
        customer_id,
        estimated_annual_value_gbp,
        NTILE(10) OVER (ORDER BY estimated_annual_value_gbp DESC) AS value_decile
    FROM customer_analytics
)
SELECT
    value_decile,
    COUNT(*)                                              AS customers,
    ROUND(SUM(estimated_annual_value_gbp), 0)             AS total_value,
    ROUND(100.0 * SUM(estimated_annual_value_gbp)
          / SUM(SUM(estimated_annual_value_gbp)) OVER (), 1) AS pct_of_total_value
FROM ranked
GROUP BY value_decile
ORDER BY value_decile;

-- ----------------------------------------------------------------------------
-- 5. Top 10 customers by spend, with their account details (JOIN).
-- ----------------------------------------------------------------------------
SELECT
    c.customer_id,
    c.analytical_segment,
    c.monthly_spend,
    c.credit_utilisation,
    a.product_type,
    a.interest_rate,
    a.account_status
FROM customer_analytics c
JOIN accounts a ON a.customer_id = c.customer_id
ORDER BY c.monthly_spend DESC
LIMIT 10;
