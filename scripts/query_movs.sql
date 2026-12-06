WITH monthly_movs AS (
    SELECT
        strftime('%Y-%m', trade_date) AS ym,
        movement_type,
        COUNT(*) AS tx_count,
        SUM(gross_amount_minor) AS gross_minor,
        SUM(commission_minor) AS comm_minor
    FROM movements
    WHERE status = 'active'
      AND strftime('%Y-%m', trade_date) IN ('2026-10', '2026-11', '2026-12')
    GROUP BY strftime('%Y-%m', trade_date), movement_type
)
SELECT
    ym,
    COALESCE(SUM(CASE WHEN movement_type = 'CASH_IN' THEN gross_minor END), 0) / 100.0 AS deposits_usd,
    COALESCE(SUM(CASE WHEN movement_type = 'CASH_OUT' THEN gross_minor END), 0) / 100.0 AS withdrawals_usd,
    COALESCE(SUM(CASE WHEN movement_type = 'BUY' THEN gross_minor END), 0) / 100.0 AS buys_gross_usd,
    COALESCE(SUM(CASE WHEN movement_type = 'SELL' THEN gross_minor END), 0) / 100.0 AS sells_gross_usd,
    COALESCE(SUM(CASE WHEN movement_type = 'DIVIDEND' THEN gross_minor END), 0) / 100.0 AS dividends_usd,
    COALESCE(SUM(CASE WHEN movement_type = 'INTEREST' THEN gross_minor END), 0) / 100.0 AS interest_usd,
    COALESCE(SUM(comm_minor), 0) / 100.0 AS recorded_commissions_usd,
    ROUND(COALESCE(SUM(comm_minor), 0) * 1.16 / 100.0, 2) AS comm_plus_16_iva_est_usd
FROM monthly_movs
GROUP BY ym
ORDER BY ym;