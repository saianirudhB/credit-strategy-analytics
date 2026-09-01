-- ============================================================================
-- fraud_analysis.sql
-- Transaction anomaly / fraud analysis.
--
-- SYNTHETIC data. The anomaly flags come from a transparent rules engine
-- (see src/fraud_analysis.py) and are evaluated against a synthetic
-- fraud_indicator. NOT production fraud detection.
--
-- Run:  sqlite3 data/processed/credit_strategy.db < sql/fraud_analysis.sql
-- ============================================================================

.headers on
.mode column

-- ----------------------------------------------------------------------------
-- 1. Detector performance vs the synthetic fraud flag (confusion matrix +
--    precision / recall via conditional aggregation).
-- ----------------------------------------------------------------------------
WITH cm AS (
    SELECT
        SUM(CASE WHEN anomaly_flag = 1 AND fraud_indicator = 1 THEN 1 ELSE 0 END) AS tp,
        SUM(CASE WHEN anomaly_flag = 1 AND fraud_indicator = 0 THEN 1 ELSE 0 END) AS fp,
        SUM(CASE WHEN anomaly_flag = 0 AND fraud_indicator = 1 THEN 1 ELSE 0 END) AS fn,
        SUM(CASE WHEN anomaly_flag = 0 AND fraud_indicator = 0 THEN 1 ELSE 0 END) AS tn
    FROM transaction_anomalies
)
SELECT
    tp, fp, fn, tn,
    ROUND(1.0 * tp / NULLIF(tp + fp, 0), 3) AS precision,
    ROUND(1.0 * tp / NULLIF(tp + fn, 0), 3) AS recall,
    ROUND(2.0 * tp / NULLIF(2 * tp + fp + fn, 0), 3) AS f1
FROM cm;

-- ----------------------------------------------------------------------------
-- 2. Anomaly rate and value by merchant category.
-- ----------------------------------------------------------------------------
SELECT
    merchant_category,
    COUNT(*)                                                  AS transactions,
    SUM(anomaly_flag)                                         AS flagged,
    ROUND(100.0 * AVG(anomaly_flag), 2)                       AS flagged_rate_pct,
    ROUND(AVG(amount_abs), 2)                                 AS avg_amount,
    ROUND(AVG(CASE WHEN anomaly_flag = 1 THEN amount_abs END), 2) AS avg_flagged_amount
FROM transaction_anomalies
GROUP BY merchant_category
ORDER BY flagged_rate_pct DESC;

-- ----------------------------------------------------------------------------
-- 3. Which rules are doing the work? Hit rate per rule.
-- ----------------------------------------------------------------------------
SELECT
    ROUND(100.0 * AVG(flag_large_amount), 3)         AS pct_large_amount,
    ROUND(100.0 * AVG(flag_foreign_location), 3)     AS pct_foreign_location,
    ROUND(100.0 * AVG(flag_odd_hour), 3)             AS pct_odd_hour,
    ROUND(100.0 * AVG(flag_elevated_cash_advance), 3) AS pct_elevated_cash_advance,
    ROUND(100.0 * AVG(flag_high_value_online), 3)    AS pct_high_value_online
FROM transaction_anomalies;

-- ----------------------------------------------------------------------------
-- 4. Customers with the most flagged transactions, joined to their risk band.
--    (CTE aggregation + JOIN to customer_analytics.)
-- ----------------------------------------------------------------------------
WITH flagged_by_customer AS (
    SELECT
        customer_id,
        COUNT(*)                        AS n_flagged,
        ROUND(SUM(amount_abs), 2)       AS flagged_value
    FROM transaction_anomalies
    WHERE anomaly_flag = 1
    GROUP BY customer_id
)
SELECT
    f.customer_id,
    f.n_flagged,
    f.flagged_value,
    c.risk_band,
    c.analytical_segment
FROM flagged_by_customer f
JOIN customer_analytics c ON c.customer_id = f.customer_id
ORDER BY f.n_flagged DESC, f.flagged_value DESC
LIMIT 15;

-- ----------------------------------------------------------------------------
-- 5. Rolling context: each flagged transaction with the customer's running
--    count of flags (window function).
-- ----------------------------------------------------------------------------
SELECT
    transaction_id,
    customer_id,
    transaction_date,
    amount_abs,
    location,
    COUNT(*) OVER (PARTITION BY customer_id
                   ORDER BY transaction_date
                   ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS customer_flag_seq
FROM transaction_anomalies
WHERE anomaly_flag = 1
ORDER BY customer_id, transaction_date
LIMIT 20;
