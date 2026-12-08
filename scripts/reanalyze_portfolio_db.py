import sqlite3

DB_PATH = "data/trading.db"


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON;")

        print("=== 1. CONTEO GENERAL POR TABLA ===")
        tables = [
            "accounts",
            "statements",
            "statement_rows",
            "instruments",
            "movements",
            "movement_audit",
            "holding_snapshots",
        ]
        for tbl in tables:
            exists = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
                (tbl,),
            ).fetchone()
            if exists:
                cnt = conn.execute(f"SELECT COUNT(*) AS c FROM {tbl}").fetchone()["c"]
                print(f"  {tbl:<20}: {cnt} filas")
            else:
                print(f"  {tbl:<20}: (no existe)")

        print("\n=== 2. MOVIMIENTOS ACTIVOS POR MES Y TIPO ===")
        rows = conn.execute(
            """
            SELECT
                COALESCE(strftime('%Y-%m', trade_date), 'SIN_FECHA') AS ym,
                movement_type,
                COALESCE(source_doc_type, 'legacy/sin_tipo') AS src_type,
                COUNT(*) AS tx_cnt,
                SUM(CASE WHEN quantity_nanos IS NULL THEN 1 ELSE 0 END) AS null_qty_cnt,
                SUM(gross_amount_minor) AS gross_minor,
                SUM(commission_minor) AS comm_minor
            FROM movements
            WHERE status = 'active'
            GROUP BY ym, movement_type, src_type
            ORDER BY ym, movement_type, src_type
            """
        ).fetchall()
        for r in rows:
            print(
                f"  {r['ym']} | {r['movement_type']:<10} | {r['src_type']:<19} | "
                f"tx={r['tx_cnt']:>3} | qty_null={r['null_qty_cnt']:>2} | "
                f"gross=${(r['gross_minor'] or 0)/100:9.2f} | comm=${(r['comm_minor'] or 0)/100:6.2f}"
            )

        print("\n=== 3. VERIFICACIÓN DE NULOS / INCONSISTENCIAS EN MOVEMENTS ===")
        missing_dedup = conn.execute(
            """
            SELECT COUNT(*) AS c FROM movements
            WHERE status = 'active' AND (dedup_key IS NULL OR TRIM(dedup_key) = '')
            """
        ).fetchone()["c"]
        bad_cash_qty = conn.execute(
            """
            SELECT movement_id, trade_date, movement_type, quantity_nanos
            FROM movements
            WHERE status = 'active'
              AND movement_type IN ('CASH_IN', 'CASH_OUT', 'DIVIDEND', 'INTEREST')
              AND quantity_nanos IS NOT NULL
            """
        ).fetchall()
        bad_trade_qty = conn.execute(
            """
            SELECT movement_id, trade_date, movement_type, ticker, quantity_nanos
            FROM movements
            WHERE status = 'active'
              AND movement_type IN ('BUY', 'SELL')
              AND (quantity_nanos IS NULL OR quantity_nanos <= 0 OR ticker IS NULL)
            """
        ).fetchall()
        print(f"  Activos sin dedup_key: {missing_dedup}")
        print(f"  Efectivo/ingresos con quantity_nanos no nulo: {len(bad_cash_qty)}")
        print(f"  BUY/SELL con cantidad o ticker inválido: {len(bad_trade_qty)}")

        print("\n=== 4. CRUCE MOVEMENTS VS HOLDING_SNAPSHOTS (STATEMENT_ID = 10) ===")
        mismatches = conn.execute(
            """
            WITH net_pos AS (
                SELECT
                    ticker,
                    SUM(
                        CASE
                            WHEN movement_type = 'BUY' THEN COALESCE(quantity_nanos, 0)
                            WHEN movement_type = 'SELL' THEN -COALESCE(quantity_nanos, 0)
                            ELSE 0
                        END
                    ) AS net_nanos
                FROM movements
                WHERE status = 'active' AND ticker IS NOT NULL
                GROUP BY ticker
            ),
            snap AS (
                SELECT ticker, quantity_nanos AS snap_nanos
                FROM holding_snapshots
                WHERE statement_id = 10
            ),
            combined AS (
                SELECT
                    n.ticker AS ticker,
                    COALESCE(n.net_nanos, 0) AS net_nanos,
                    COALESCE(s.snap_nanos, 0) AS snap_nanos
                FROM net_pos n
                LEFT JOIN snap s ON n.ticker = s.ticker
                UNION ALL
                SELECT
                    s.ticker AS ticker,
                    0 AS net_nanos,
                    COALESCE(s.snap_nanos, 0) AS snap_nanos
                FROM snap s
                LEFT JOIN net_pos n ON s.ticker = n.ticker
                WHERE n.ticker IS NULL
            )
            SELECT
                ticker,
                net_nanos,
                snap_nanos,
                (net_nanos - snap_nanos) AS diff_nanos
            FROM combined
            WHERE net_nanos != snap_nanos
            ORDER BY ticker
            """
        ).fetchall()
        print(f"  Diferencias totales movements vs snapshot nov-2026: {len(mismatches)}")
        for m in mismatches[:25]:
            print(
                f"    {m['ticker']:<10} | net={m['net_nanos']/1e9:.9f} | "
                f"snap={m['snap_nanos']/1e9:.9f} | diff={m['diff_nanos']/1e9:+.9f}"
            )

        print("\n=== 5. ÚLTIMOS REGISTROS EN MOVEMENT_AUDIT ===")
        audit_cols = [
            r["name"] for r in conn.execute("PRAGMA table_info(movement_audit)").fetchall()
        ]
        print(f"  Columnas en movement_audit: {audit_cols}")
        audits = conn.execute(
            """
            SELECT *
            FROM movement_audit
            ORDER BY audit_id DESC
            LIMIT 15
            """
        ).fetchall()
        for a in audits:
            row_dict = dict(a)
            ts = (
                row_dict.get("created_at")
                or row_dict.get("changed_at")
                or row_dict.get("timestamp")
                or ""
            )
            ts_str = f" | {ts}" if ts else ""
            print(
                f"  #{row_dict.get('audit_id')} | mov={row_dict.get('movement_id')} | "
                f"{str(row_dict.get('action', '')):<7}{ts_str} | {row_dict.get('reason')}"
            )
    finally:
        conn.close()


if __name__ == "__main__":
    main()