-- ============================================================================
-- risk_analysis.sql
-- Transparent risk-score analysis: bands, drivers and behaviour links.
--
-- SYNTHETIC data. The risk_score is a rules-based heuristic (see
-- src/risk_analysis.py) - NOT a credit score or a lending-decision model.
--
-- Run:  sqlite3 data/processed/credit_strategy.db < sql/risk_analysis.sql
-- ============================================================================

.headers on
.mode column

-- ----------------------------------------------------------------------------
-- 1. Risk band distribution and balance concentration.
-- ----------------------------------------------------------------------------
SELECT
    risk_band,
    COUNT(*)                                              AS customers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)    AS pct_customers,
    ROUND(AVG(risk_score), 1)                             AS avg_risk_score,
    ROUND(SUM(current_balance), 0)                        AS total_balance,
    ROUND(100.0 * SUM(current_balance)
          / SUM(SUM(current_balance)) OVER (), 1)         AS pct_of_balance,
    ROUND(100.0 * AVG(CASE WHEN account_status = 'Defaulted'
                           THEN 1.0 ELSE 0.0 END), 2)     AS default_rate_pct
FROM customer_analytics
GROUP BY risk_band
ORDER BY avg_risk_score;

-- ----------------------------------------------------------------------------
-- 2. Utilisation band vs payment behaviour (CASE-based banding).
-- ----------------------------------------------------------------------------
SELECT
    CASE
        WHEN credit_utilisation < 0.30 THEN '1: <30%'
        WHEN credit_utilisation < 0.60 THEN '2: 30-60%'
        WHEN credit_utilisation < 0.80 THEN '3: 60-80%'
        WHEN credit_utilisation < 0.90 THEN '4: 80-90%'
        ELSE '5: >=90%'
    END                                                 AS utilisation_band,
    COUNT(*)                                             AS customers,
    ROUND(AVG(late_payments), 3)                         AS avg_late_payments,
    ROUND(AVG(payment_history_score), 1)                 AS avg_payment_history,
    ROUND(100.0 * AVG(CASE WHEN late_payments >= 1
                           THEN 1.0 ELSE 0.0 END), 1)    AS pct_ever_late,
    ROUND(AVG(risk_score), 1)                            AS avg_risk_score
FROM customer_analytics
GROUP BY utilisation_band
ORDER BY utilisation_band;

-- ----------------------------------------------------------------------------
-- 3. Average contribution of each risk-score component (where is risk coming
--    from?).
-- ----------------------------------------------------------------------------
SELECT
    ROUND(AVG(risk_pts_utilisation), 2)         AS avg_pts_utilisation,
    ROUND(AVG(risk_pts_late_payments), 2)       AS avg_pts_late_payments,
    ROUND(AVG(risk_pts_payment_history), 2)     AS avg_pts_payment_history,
    ROUND(AVG(risk_pts_income), 2)              AS avg_pts_income,
    ROUND(AVG(risk_pts_balance_to_income), 2)   AS avg_pts_balance_to_income,
    ROUND(AVG(risk_score), 2)                   AS avg_total_score
FROM customer_analytics;

-- ----------------------------------------------------------------------------
-- 4. Highest-risk customer in each segment (CTE + ROW_NUMBER window function).
-- ----------------------------------------------------------------------------
WITH ranked AS (
    SELECT
        customer_id,
        analytical_segment,
        risk_score,
        credit_utilisation,
        late_payments,
        current_balance,
        ROW_NUMBER() OVER (PARTITION BY analytical_segment
                           ORDER BY risk_score DESC, current_balance DESC) AS rn
    FROM customer_analytics
)
SELECT customer_id, analytical_segment, risk_score,
       credit_utilisation, late_payments, current_balance
FROM ranked
WHERE rn = 1
ORDER BY risk_score DESC;

-- ----------------------------------------------------------------------------
-- 5. Exposure at risk: balance held by High-risk-band customers, by product
--    (JOIN customer_analytics -> accounts).
-- ----------------------------------------------------------------------------
SELECT
    a.product_type,
    COUNT(DISTINCT c.customer_id)                          AS high_risk_customers,
    ROUND(SUM(c.current_balance), 0)                       AS high_risk_balance,
    ROUND(AVG(a.interest_rate), 2)                         AS avg_apr
FROM customer_analytics c
JOIN accounts a ON a.customer_id = c.customer_id
WHERE c.risk_band = 'High'
GROUP BY a.product_type
ORDER BY high_risk_balance DESC;
