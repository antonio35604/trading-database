import json
import sqlite3
from decimal import Decimal

DB_PATH = "data/trading.db"
DRY_RUN = False  # Cambia a False para insertar y conciliar abril 2026 en data/trading.db
ACCOUNT_ID = 1

DAILY_TRADES = [
    {
        "trade_date": "2026-04-23",
        "trade_time_et": "11:29:38 AM (ET)",
        "settle_date": "2026-04-24",
        "broker_order_id": "686b8d24-2d2b-4057-9355-21625d3fed4d",
        "execution_capacity": "agency",
        "executing_venue": "New York Stock Exchange",
        "movement_type": "SELL",
        "ticker": "CRM",
        "cusip": "79466L302",
        "exchange_name": "New York Stock Exchange",
        "asset_type": "Equity",
        "qty_dec": Decimal("2"),
        "execution_price_decimal": "173.360000",
        "gross_minor": 34672,
        "comm_minor": 121,
        "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 23 de abril de 2026.pdf",
    },
    {
        "trade_date": "2026-04-23",
        "trade_time_et": "11:29:38 AM (ET)",
        "settle_date": "2026-04-24",
        "broker_order_id": "686b8d24-2d2b-4057-9355-21625d3fed4d",
        "execution_capacity": "principal",
        "executing_venue": "New York Stock Exchange",
        "movement_type": "SELL",
        "ticker": "CRM",
        "cusip": "79466L302",
        "exchange_name": "New York Stock Exchange",
        "asset_type": "Equity",
        "qty_dec": Decimal("1.287955699"),
        "execution_price_decimal": "173.360000",
        "gross_minor": 22328,
        "comm_minor": 78,
        "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 23 de abril de 2026.pdf",
    },
    {
        "trade_date": "2026-04-24",
        "trade_time_et": "10:11:40 AM (ET)",
        "settle_date": "2026-04-27",
        "broker_order_id": "6cfbd08e-ccdb-47eb-839c-9110834840de",
        "execution_capacity": "agency",
        "executing_venue": "New York Stock Exchange",
        "movement_type": "BUY",
        "ticker": "CRM",
        "cusip": "79466L302",
        "exchange_name": "New York Stock Exchange",
        "asset_type": "Equity",
        "qty_dec": Decimal("4"),
        "execution_price_decimal": "176.570000",
        "gross_minor": 70628,
        "comm_minor": 247,
        "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 24 de abril de 2026.pdf",
    },
    {
        "trade_date": "2026-04-24",
        "trade_time_et": "10:11:40 AM (ET)",
        "settle_date": "2026-04-27",
        "broker_order_id": "6cfbd08e-ccdb-47eb-839c-9110834840de",
        "execution_capacity": "principal",
        "executing_venue": "New York Stock Exchange",
        "movement_type": "BUY",
        "ticker": "CRM",
        "cusip": "79466L302",
        "exchange_name": "New York Stock Exchange",
        "asset_type": "Equity",
        "qty_dec": Decimal("1.802401313"),
        "execution_price_decimal": "176.570000",
        "gross_minor": 31825,
        "comm_minor": 111,
        "other_fees_minor": 0,
        "daily_source_file": "Operaciones del 24 de abril de 2026.pdf",
    },
]

MONTHLY_ITEMS = [
    # Operaciones SELL / BUY de abril 2026
    {"kind": "TRADE", "period": "2026-04", "trade_date": "2026-04-23", "movement_type": "SELL", "ticker": "CRM", "qty_dec": Decimal("2"), "statement_price_decimal": "173.36", "gross_minor": 34672, "comm_minor": 121, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-04", "trade_date": "2026-04-23", "movement_type": "SELL", "ticker": "CRM", "qty_dec": Decimal("1.287955699"), "statement_price_decimal": "173.36", "gross_minor": 22328, "comm_minor": 78, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-04", "trade_date": "2026-04-24", "movement_type": "BUY", "ticker": "CRM", "qty_dec": Decimal("4"), "statement_price_decimal": "176.57", "gross_minor": 70628, "comm_minor": 247, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    {"kind": "TRADE", "period": "2026-04", "trade_date": "2026-04-24", "movement_type": "BUY", "ticker": "CRM", "qty_dec": Decimal("1.802401313"), "statement_price_decimal": "176.57", "gross_minor": 31825, "comm_minor": 111, "other_fees_minor": 0, "ext_ref": None, "notes": None},
    # Dividendos y retención NRA (04/23/2026)
    {"kind": "CASH", "period": "2026-04", "trade_date": "2026-04-23", "movement_type": "DIVIDEND", "ticker": "CRM", "qty_dec": Decimal("0"), "statement_price_decimal": None, "gross_minor": 230, "comm_minor": 0, "other_fees_minor": 0, "ext_ref": "CRM-DIV-20260423-REC20260409", "notes": "Cash DIV @ 0.44, Pos QTY: 5.217997531, Rec Date: 2026-04-09"},
    {"kind": "CASH", "period": "2026-04", "trade_date": "2026-04-23", "movement_type": "WITHHOLDING", "ticker": "CRM", "qty_dec": Decimal("0"), "statement_price_decimal": None, "gross_minor": 23, "comm_minor": 0, "other_fees_minor": 0, "ext_ref": "CRM-NRA-20260423", "notes": "DIV tax withholding on $2.3 at 10% for tax country MEX; w8w9: w8"},
    # Depósito y retiro en efectivo (04/24/2026)
    {"kind": "CASH", "period": "2026-04", "trade_date": "2026-04-24", "movement_type": "CASH_OUT", "ticker": None, "qty_dec": Decimal("0"), "statement_price_decimal": None, "gross_minor": 57000, "comm_minor": 0, "other_fees_minor": 0, "ext_ref": "ec48f962-af86-4de4-b259-aa7c203651d3", "notes": "Journal Entry(Cash) withdrawal"},
    {"kind": "CASH", "period": "2026-04", "trade_date": "2026-04-24", "movement_type": "CASH_IN", "ticker": None, "qty_dec": Decimal("0"), "statement_price_decimal": None, "gross_minor": 102803, "comm_minor": 0, "other_fees_minor": 0, "ext_ref": "d8866850-90f3-4e3e-b9ab-5c180f8c1343", "notes": "Journal Entry(Cash) deposit"},
    # High-Yield Cash Sweep (04/28/2026)
    {"kind": "CASH", "period": "2026-04", "trade_date": "2026-04-28", "movement_type": "INTERNAL_TRANSFER", "ticker": None, "qty_dec": Decimal("0"), "statement_price_decimal": None, "gross_minor": 1, "comm_minor": 0, "other_fees_minor": 0, "ext_ref": "441118a0-ad41-43ae-9900-d30efec4bd0f", "notes": "High-Yield Cash Sweep banking_id=019dd5e9-229a-b956-906c-90277fd380d7"},
]


def to_nanos(dec: Decimal) -> int:
    return int((dec * Decimal("1000000000")).quantize(Decimal("1")))


def calc_net_cash_impact(movement_type: str, gross: int, comm: int, fees: int) -> int:
    total_fees = comm + fees
    if movement_type in ("BUY", "CASH_OUT", "WITHHOLDING", "FEE"):
        return -(gross + total_fees)
    if movement_type in ("SELL", "CASH_IN", "DIVIDEND", "INTEREST"):
        return gross - total_fees
    if movement_type == "INTERNAL_TRANSFER":
        return -gross
    return 0


def make_dedup_key(
    account_id: int,
    trade_date: str,
    movement_type: str,
    ticker: str | None,
    qty_nanos: int,
    gross_minor: int,
    comm_minor: int,
    ext_ref: str | None = None,
) -> str:
    t = (ticker or "CASH").upper()
    if movement_type in ("BUY", "SELL"):
        return f"{account_id}|{trade_date}|{movement_type}|{t}|{qty_nanos}|{gross_minor}|{comm_minor}"
    return f"{account_id}|{trade_date}|{movement_type}|{t}|{gross_minor}|{ext_ref or 'NO_REF'}"


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON;")

        print("=== 1. PREVISUALIZACIÓN OPERACIONES DIARIAS (ABRIL 2026) ===")
        for tr in DAILY_TRADES:
            qty_nanos = to_nanos(tr["qty_dec"])
            net_cash = calc_net_cash_impact(
                tr["movement_type"], tr["gross_minor"], tr["comm_minor"], tr["other_fees_minor"]
            )
            dkey = make_dedup_key(
                ACCOUNT_ID, tr["trade_date"], tr["movement_type"], tr["ticker"],
                qty_nanos, tr["gross_minor"], tr["comm_minor"]
            )
            print(
                f"  {tr['trade_date']} | {tr['movement_type']:<4} {tr['ticker']:<4} | "
                f"qty={qty_nanos:>10} | net_cash={net_cash:>7} | key={dkey}"
            )
            if not DRY_RUN:
                with conn:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO instruments (ticker, currency, cusip, exchange_name, asset_type)
                        VALUES (?, 'USD', ?, ?, ?)
                        """,
                        (tr["ticker"], tr["cusip"], tr["exchange_name"], tr["asset_type"]),
                    )
                    conn.execute(
                        """
                        INSERT INTO movements (
                            account_id, daily_source_file, reconciliation_status,
                            trade_date, trade_time_et, settle_date, movement_type,
                            ticker, quantity_nanos, execution_price_decimal,
                            gross_amount_minor, commission_minor, other_fees_minor,
                            net_cash_impact_minor, currency, broker_order_id,
                            execution_capacity, executing_venue, dedup_key, status
                        )
                        VALUES (?, ?, 'daily_only', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'USD', ?, ?, ?, ?, 'active')
                        """,
                        (
                            ACCOUNT_ID, tr["daily_source_file"], tr["trade_date"],
                            tr["trade_time_et"], tr["settle_date"], tr["movement_type"],
                            tr["ticker"], qty_nanos, tr["execution_price_decimal"],
                            tr["gross_minor"], tr["comm_minor"], tr["other_fees_minor"],
                            net_cash, tr["broker_order_id"], tr["execution_capacity"],
                            tr["executing_venue"], dkey,
                        ),
                    )

        print("\n=== 2. PREVISUALIZACIÓN CONCILIACIÓN ESTADO MENSUAL (ABRIL 2026) ===")
        for item in MONTHLY_ITEMS:
            raw_nanos = to_nanos(item["qty_dec"])
            db_nanos = None if item["kind"] == "CASH" or raw_nanos == 0 else raw_nanos
            net_cash = calc_net_cash_impact(
                item["movement_type"], item["gross_minor"], item["comm_minor"], item["other_fees_minor"]
            )
            dkey = make_dedup_key(
                ACCOUNT_ID, item["trade_date"], item["movement_type"], item["ticker"],
                raw_nanos, item["gross_minor"], item["comm_minor"], item["ext_ref"]
            )
            print(
                f"  {item['trade_date']} | {item['movement_type']:<17} {item['ticker'] or 'CASH':<4} | "
                f"qty_db={str(db_nanos):<10} | net_cash={net_cash:>7} | key={dkey}"
            )
            if not DRY_RUN:
                with conn:
                    existing = conn.execute(
                        """
                        SELECT movement_id, statement_price_decimal, reconciliation_status
                        FROM movements
                        WHERE account_id = ? AND dedup_key = ? AND status = 'active'
                        """,
                        (ACCOUNT_ID, dkey),
                    ).fetchone()
                    if existing:
                        conn.execute(
                            """
                            UPDATE movements
                            SET statement_price_decimal = COALESCE(?, statement_price_decimal),
                                reconciliation_status = 'reconciled',
                                updated_at = datetime('now')
                            WHERE movement_id = ?
                            """,
                            (item["statement_price_decimal"], existing["movement_id"]),
                        )
                        conn.execute(
                            """
                            INSERT INTO movement_audit (
                                movement_id, action, previous_values_json, new_values_json, reason
                            )
                            VALUES (?, 'UPDATE', ?, ?, ?)
                            """,
                            (
                                existing["movement_id"],
                                json.dumps({
                                    "statement_price_decimal": existing["statement_price_decimal"],
                                    "reconciliation_status": existing["reconciliation_status"],
                                }),
                                json.dumps({
                                    "statement_price_decimal": item["statement_price_decimal"],
                                    "reconciliation_status": "reconciled",
                                }),
                                f"Conciliado con estado mensual {item['period']}",
                            ),
                        )
                    else:
                        conn.execute(
                            """
                            INSERT INTO movements (
                                account_id, reconciliation_status, trade_date, movement_type,
                                ticker, quantity_nanos, statement_price_decimal,
                                gross_amount_minor, commission_minor, other_fees_minor,
                                net_cash_impact_minor, currency, external_ref_id, notes, dedup_key, status
                            )
                            VALUES (?, 'statement_only', ?, ?, ?, ?, ?, ?, ?, ?, ?, 'USD', ?, ?, ?, 'active')
                            """,
                            (
                                ACCOUNT_ID, item["trade_date"], item["movement_type"],
                                item["ticker"], db_nanos, item["statement_price_decimal"],
                                item["gross_minor"], item["comm_minor"], item["other_fees_minor"],
                                net_cash, item["ext_ref"], item["notes"], dkey,
                            ),
                        )

        if DRY_RUN:
            print("\nDRY_RUN=True: no se insertó nada. Cambia DRY_RUN = False para aplicar.")
        else:
            pos = conn.execute("SELECT * FROM v_current_positions ORDER BY ticker").fetchall()
            cf = conn.execute("SELECT * FROM v_monthly_cash_flow ORDER BY ym").fetchall()
            print("\n=== POSICIONES ACTUALES (v_current_positions) ===")
            for p in pos:
                print(f"  {p['ticker']:<6} | qty={p['net_quantity']} ({p['net_quantity_nanos']} nanos) | movs={p['movement_count']}")
            print("\n=== FLUJO MENSUAL (v_monthly_cash_flow) ===")
            for c in cf:
                print(
                    f"  {c['ym']} | in={c['cash_in_minor']} | out={c['cash_out_minor']} | "
                    f"buy={c['buy_gross_minor']} | sell={c['sell_gross_minor']} | "
                    f"div={c['dividend_minor']} | wh={c['withholding_minor']} | "
                    f"fees={c['total_fees_minor']} | net_cash={c['net_cash_impact_minor']}"
                )
    finally:
        conn.close()


if __name__ == "__main__":
    main()