from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from src.pipeline import DB_PATH

ACCOUNT_ID = "176940082"
CURRENCY = "USD"
STATEMENT_PERIOD = "2026-08"
SNAPSHOT_DATE = "2026-08-31"

ALLOWED_MOVEMENT_TYPES = {
    "BUY",
    "SELL",
    "CASH_IN",
    "CASH_OUT",
    "INTERNAL_TRANSFER",
    "DIVIDEND",
    "INTEREST",
    "WITHHOLDING",
    "FEE",
    "SPLIT_IN",
    "SPLIT_OUT",
    "CORP_ACTION_IN",
    "CORP_ACTION_OUT",
}

MOVEMENT_TYPE_MAP = {
    "buy": "BUY",
    "sell": "SELL",
    "deposit": "CASH_IN",
    "withdrawal": "CASH_OUT",
    "transfer": "INTERNAL_TRANSFER",
    "dividend": "DIVIDEND",
    "interest": "INTEREST",
    "tax_withholding": "WITHHOLDING",
    "withholding": "WITHHOLDING",
    "fee": "FEE",
    "commission": "FEE",
}

ALLOWED_STATUSES = {"active", "void"}

# Ejecuciones conciliadas de agosto 2026 (agregar aquí cada ejecución con el mismo formato que JULY_TRADES)
AUGUST_TRADES: list[dict[str, str | None]] = []

# Movimientos no-trade del estado de cuenta mensual (Deposits & Withdrawals + Income en agosto 2026.pdf)
AUGUST_NON_TRADE_MOVEMENTS = [
    {
        "trade_date": "2026-08-03",
        "movement_type": "CASH_IN",
        "ticker": None,
        "net_cash_usd": "0.13",
        "external_ref_id": "fea77232-a942-5243-96e8-1f919ed07c55",
        "notes": "Journal Entry(Cash)",
    },
    {
        "trade_date": "2026-08-05",
        "movement_type": "CASH_IN",
        "ticker": None,
        "net_cash_usd": "3289.01",
        "external_ref_id": "c48eaad5-bc10-47b8-a451-34eb36a8a2c5",
        "notes": "Journal Entry (Cash)",
    },
    {
        "trade_date": "2026-08-05",
        "movement_type": "CASH_OUT",
        "ticker": None,
        "net_cash_usd": "-3211.12",
        "external_ref_id": "74223dbc-6745-46b8-a441-7dfeeb3c5718",
        "notes": "Journal Entry(Cash)",
    },
    {
        "trade_date": "2026-08-05",
        "movement_type": "CASH_OUT",
        "ticker": None,
        "net_cash_usd": "-1865.79",
        "external_ref_id": "830a8452-3688-404f-ac18-4960026f5bb5",
        "notes": "Journal Entry(Cash)",
    },
    {
        "trade_date": "2026-08-06",
        "movement_type": "CASH_IN",
        "ticker": None,
        "net_cash_usd": "0.01",
        "external_ref_id": "22e8c67d-eac2-58a6-a800-b0af80d86cb3",
        "notes": "Journal Entry(Cash)",
    },
    {
        "trade_date": "2026-08-14",
        "movement_type": "CASH_OUT",
        "ticker": None,
        "net_cash_usd": "-15300.00",
        "external_ref_id": "82d4df35-bdbb-4b3b-bdd2-c04bfa041ceb",
        "notes": "Journal Entry(Cash)",
    },
    {
        "trade_date": "2026-08-20",
        "movement_type": "CASH_IN",
        "ticker": None,
        "net_cash_usd": "879.08",
        "external_ref_id": "387dfc7a-dcb9-456c-8c52-8f5da1d39074",
        "notes": "Journal Entry(Cash)",
    },
    {
        "trade_date": "2026-08-14",
        "movement_type": "DIVIDEND",
        "ticker": "ACN",
        "net_cash_usd": "1.22",
        "external_ref_id": "div-2026-08-14-acn",
        "notes": "Cash DIV @ 1.2225, Pos QTY: 1, Rec Date: 2026-07-09",
    },
    {
        "trade_date": "2026-08-31",
        "movement_type": "INTEREST",
        "ticker": None,
        "net_cash_usd": "12.22",
        "external_ref_id": "sweep-int-2026-08-31",
        "notes": "Cash Interest - August 2026 Sweep",
    },
]

# Posiciones largas de cierre al 2026-08-31 (40 emisoras; total mercado: $5,490.18; efectivo: $194.86)
AUGUST_HOLDINGS = [
    ("AAPL", "APPLE INC COM", "0.033926974", "316.85", "10.75", "316.22", "0.02", "10.73"),
    ("AMD", "ADVANCED MICRO DEVICES INC COM", "0.087944125", "470.72", "41.40", "467.54", "0.28", "41.12"),
    ("AMZN", "AMAZON COM INC COM", "0.157414038", "259.77", "40.89", "258.81", "0.15", "40.74"),
    ("APP", "APPLOVIN CORP COM CL A", "0.128897891", "312.06", "40.22", "313.41", "-0.17", "40.40"),
    ("ARM", "ARM HOLDINGS PLC SPONSORED ADS", "0.088382542", "241.91", "21.38", "241.76", "0.01", "21.37"),
    ("ASML", "ASML HLDG NV N Y REGISTRY SHS", "0.094753023", "1696.01", "160.70", "1699.15", "-0.30", "161.00"),
    ("AVGO", "BROADCOM INC COM", "0.002602974", "370.34", "0.96", "350.73", "0.05", "0.91"),
    ("BABA", "ALIBABA GROUP HLDG LTD SPONSORED ADS", "12.211328421", "114.02", "1392.34", "116.29", "-27.66", "1420.00"),
    ("COST", "COSTCO WHOLESALE CORPORATION COM", "0.085423848", "943.89", "80.63", "950.81", "-0.59", "81.22"),
    ("CRM", "SALESFORCE INC COM", "0.000886443", "257.54", "0.23", "205.47", "0.05", "0.18"),
    ("CSCO", "CISCO SYS INC COM", "0.902840435", "110.49", "99.75", "110.76", "-0.25", "100.00"),
    ("EYPT", "EYEPOINT INC COM NEW", "150.500086192", "4.50", "677.25", "4.44", "8.43", "668.82"),
    ("GOOG", "ALPHABET INC CAP STK CL C", "1.687604645", "335.41", "566.04", "337.76", "-3.96", "570.00"),
    ("INTC", "INTEL CORP COM", "0.03698361", "89.51", "3.31", "87.63", "0.07", "3.24"),
    ("KLAC", "KLA CORP COM NEW", "3.385633483", "175.45", "594.01", "177.93", "-8.39", "602.40"),
    ("KLAR", "KLARNA GROUP PLC SHS", "0.070868039", "14.69", "1.04", "14.07", "0.04", "1.00"),
    ("LLY", "ELI LILLY & CO COM", "0.440946221", "1156.73", "510.06", "1174.75", "-7.94", "518.00"),
    ("MA", "MASTERCARD INCORPORATED CL A", "0.016914205", "589.31", "9.97", "591.22", "-0.03", "10.00"),
    ("MBLY", "MOBILEYE GLOBAL INC COMMON CLASS A", "4.080243582", "8.53", "34.80", "8.58", "-0.19", "34.99"),
    ("META", "META PLATFORMS INC CL A", "0.003016285", "572.34", "1.73", "552.61", "0.06", "1.67"),
    ("MSFT", "MICROSOFT CORP COM", "0.001304987", "507.29", "0.66", "479.48", "0.04", "0.63"),
    ("MSTR", "STRATEGY INC CL A NEW", "0.000434448", "132.94", "0.06", "127.50", "0.00", "0.06"),
    ("MU", "MICRON TECHNOLOGY INC COM", "0.000269911", "958.73", "0.26", "910.87", "0.01", "0.25"),
    ("NBIS", "NEBIUS GROUP N.V. SHS CLASS A", "0.097493461", "206.32", "20.11", "205.14", "0.11", "20.00"),
    ("NFLX", "NETFLIX INC. COM", "0.192000202", "81.05", "15.56", "81.06", "0.00", "15.56"),
    ("NOW", "SERVICENOW INC COM", "0.001371102", "147.99", "0.20", "125.46", "0.03", "0.17"),
    ("NVDA", "NVIDIA CORPORATION COM", "0.00174298", "220.78", "0.38", "210.14", "0.02", "0.37"),
    ("OPEN", "OPENDOOR TECHNOLOGIES INC COM", "0.312529299", "3.20", "1.00", "3.20", "0.00", "1.00"),
    ("ORCL", "ORACLE CORP COM", "0.003542323", "149.12", "0.53", "143.86", "0.02", "0.51"),
    ("PLTR", "PALANTIR TECHNOLOGIES INC CL A", "0.002937867", "186.38", "0.55", "173.22", "0.04", "0.51"),
    ("PYPL", "PAYPAL HLDGS INC COM", "0.398504367", "52.67", "20.99", "52.70", "-0.01", "21.00"),
    ("SAP", "SAP SE SPON ADR", "0.002726139", "220.89", "0.60", "208.45", "0.03", "0.57"),
    ("SNDK", "SANDISK CORP COM", "0.020324176", "1566.70", "31.84", "1477.03", "1.82", "30.02"),
    ("SPCX", "SPACE EXPLORATION TECHN CORP CLASS A COM STK", "0.009065234", "143.69", "1.30", "135.95", "0.07", "1.23"),
    ("STX", "SEAGATE TECHNOLOGY HLDNGS PLC ORD SHS", "0.001367943", "828.38", "1.13", "794.53", "0.05", "1.09"),
    ("TSLA", "TESLA INC COM", "0.000634502", "367.95", "0.23", "347.27", "0.01", "0.22"),
    ("TSM", "TAIWAN SEMICONDUCTOR MANUFACT SPONSORED ADS", "0.003360057", "415.32", "1.40", "411.07", "0.01", "1.38"),
    ("V", "VISA INC COM CL A", "0.01054288", "379.37", "4.00", "379.40", "0.00", "4.00"),
    ("WDC", "WESTERN DIGITAL CORP COM", "0.048809777", "450.55", "21.99", "449.00", "0.08", "21.92"),
    ("WMT", "WALMART INC COM", "10.29758142", "104.87", "1079.91", "103.91", "9.91", "1070.00"),
]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normalize_movement_type(raw_type: str) -> str:
    key = str(raw_type or "").strip().upper()
    if key in ALLOWED_MOVEMENT_TYPES:
        return key
    mapped = MOVEMENT_TYPE_MAP.get(str(raw_type or "").strip().lower())
    if mapped in ALLOWED_MOVEMENT_TYPES:
        return mapped
    raise ValueError(f"movement_type no permitido por CHECK constraint: {raw_type!r}")


def normalize_status(raw_status: str = "active") -> str:
    val = str(raw_status or "active").strip().lower()
    if val in ALLOWED_STATUSES:
        return val
    return "active"


def to_nanos(qty_str: str) -> int:
    d = Decimal(str(qty_str)).copy_abs() * Decimal("1000000000")
    return int(d.to_integral_value(rounding=ROUND_HALF_UP))


def to_minor(usd_str: str, non_negative: bool = False) -> int:
    d = Decimal(str(usd_str))
    if non_negative:
        d = d.copy_abs()
    d = d * Decimal("100")
    return int(d.to_integral_value(rounding=ROUND_HALF_UP))


def make_dedup_key(*parts: str) -> str:
    raw = "|".join(str(p or "") for p in parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def get_table_columns(cursor: sqlite3.Cursor, table: str) -> list[str]:
    cursor.execute(f"PRAGMA table_info({table});")
    return [row[1] for row in cursor.fetchall()]


def resolve_statement_id(cursor: sqlite3.Cursor) -> int | str:
    """Busca o crea el statement_id correspondiente específicamente a agosto 2026."""
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='statements';")
    if cursor.fetchone():
        stmt_info = cursor.execute("PRAGMA table_info(statements);").fetchall()
        stmt_cols = [r[1] for r in stmt_info]
        id_col = "id" if "id" in stmt_cols else ("statement_id" if "statement_id" in stmt_cols else None)

        if id_col:
            search_cols = [
                c
                for c in stmt_cols
                if any(k in c.lower() for k in ("period", "month", "date", "file", "name", "label"))
            ]
            for col in search_cols:
                cursor.execute(
                    f"""
                    SELECT {id_col} FROM statements
                    WHERE LOWER(CAST({col} AS TEXT)) LIKE '%2026-08%'
                       OR LOWER(CAST({col} AS TEXT)) LIKE '%august%'
                       OR LOWER(CAST({col} AS TEXT)) LIKE '%agosto%'
                    ORDER BY {id_col} DESC LIMIT 1;
                    """
                )
                row = cursor.fetchone()
                if row and row[0] is not None:
                    return row[0]

            now = utc_now()
            stmt_candidate = {
                "account_id": ACCOUNT_ID,
                "period": STATEMENT_PERIOD,
                "statement_period": STATEMENT_PERIOD,
                "start_date": "2026-08-01",
                "end_date": SNAPSHOT_DATE,
                "period_end": SNAPSHOT_DATE,
                "source_file": "agosto 2026.pdf",
                "file_name": "agosto 2026.pdf",
                "currency": CURRENCY,
                "cash_beginning_minor": to_minor("0.16"),
                "cash_ending_minor": to_minor("194.86"),
                "total_market_value_minor": to_minor("5685.04"),
                "created_at": now,
                "updated_at": now,
            }
            insert_data = {k: v for k, v in stmt_candidate.items() if k in stmt_cols}
            if insert_data:
                cols_sql = ", ".join(insert_data.keys())
                vals_sql = ", ".join(f":{k}" for k in insert_data.keys())
                cursor.execute(f"INSERT INTO statements ({cols_sql}) VALUES ({vals_sql});", insert_data)
                if cursor.lastrowid:
                    return cursor.lastrowid

    return f"stmt-{ACCOUNT_ID}-{STATEMENT_PERIOD}"


def insert_movements(cursor: sqlite3.Cursor) -> tuple[int, int]:
    now = utc_now()
    inserted = 0
    skipped = 0

    sql = """
    INSERT INTO movements (
        account_id,
        daily_source_file,
        reconciliation_status,
        trade_date,
        trade_time_et,
        settle_date,
        movement_type,
        ticker,
        quantity_nanos,
        execution_price_decimal,
        statement_price_decimal,
        gross_amount_minor,
        commission_minor,
        other_fees_minor,
        net_cash_impact_minor,
        currency,
        broker_order_id,
        execution_capacity,
        executing_venue,
        external_ref_id,
        notes,
        dedup_key,
        status,
        created_at,
        updated_at
    ) VALUES (
        :account_id,
        :daily_source_file,
        :reconciliation_status,
        :trade_date,
        :trade_time_et,
        :settle_date,
        :movement_type,
        :ticker,
        :quantity_nanos,
        :execution_price_decimal,
        :statement_price_decimal,
        :gross_amount_minor,
        :commission_minor,
        :other_fees_minor,
        :net_cash_impact_minor,
        :currency,
        :broker_order_id,
        :execution_capacity,
        :executing_venue,
        :external_ref_id,
        :notes,
        :dedup_key,
        :status,
        :created_at,
        :updated_at
    );
    """

    for idx, t in enumerate(AUGUST_TRADES, start=1):
        mtype = normalize_movement_type(str(t["movement_type"]))
        qty_nanos = to_nanos(str(t["qty"]))
        time_part = str(t["trade_time_et"] or "")
        dedup = make_dedup_key(
            ACCOUNT_ID,
            str(t["trade_date"]),
            time_part,
            str(t["order_id"]),
            str(t["capacity"]),
            str(t["ticker"]),
            str(qty_nanos),
        )
        cursor.execute("SELECT 1 FROM movements WHERE dedup_key = ?;", (dedup,))
        if cursor.fetchone():
            skipped += 1
            continue

        params = {
            "account_id": ACCOUNT_ID,
            "daily_source_file": t["daily_file"],
            "reconciliation_status": "reconciled",
            "trade_date": t["trade_date"],
            "trade_time_et": t["trade_time_et"],
            "settle_date": t["settle_date"],
            "movement_type": mtype,
            "ticker": t["ticker"],
            "quantity_nanos": qty_nanos,
            "execution_price_decimal": t["exec_price"],
            "statement_price_decimal": t["stmt_price"],
            "gross_amount_minor": to_minor(str(t["gross_usd"]), non_negative=True),
            "commission_minor": to_minor(str(t["comm_usd"]), non_negative=True),
            "other_fees_minor": 0,
            "net_cash_impact_minor": to_minor(str(t["net_cash_usd"])),
            "currency": CURRENCY,
            "broker_order_id": t["order_id"],
            "execution_capacity": t["capacity"],
            "executing_venue": t["venue"],
            "external_ref_id": f"{t['order_id']}:{t['capacity']}",
            "notes": f"Reconciled August 2026 trade #{idx}",
            "dedup_key": dedup,
            "status": normalize_status("active"),
            "created_at": now,
            "updated_at": now,
        }
        cursor.execute(sql, params)
        inserted += 1

    for m in AUGUST_NON_TRADE_MOVEMENTS:
        mtype = normalize_movement_type(m["movement_type"])
        dedup = make_dedup_key(
            ACCOUNT_ID,
            m["trade_date"],
            mtype,
            m["external_ref_id"],
            m["net_cash_usd"],
        )
        cursor.execute("SELECT 1 FROM movements WHERE dedup_key = ?;", (dedup,))
        if cursor.fetchone():
            skipped += 1
            continue

        net_minor = to_minor(m["net_cash_usd"])
        params = {
            "account_id": ACCOUNT_ID,
            "daily_source_file": "agosto 2026.pdf",
            "reconciliation_status": "reconciled",
            "trade_date": m["trade_date"],
            "trade_time_et": None,
            "settle_date": m["trade_date"],
            "movement_type": mtype,
            "ticker": m["ticker"],
            "quantity_nanos": None,
            "execution_price_decimal": None,
            "statement_price_decimal": None,
            "gross_amount_minor": abs(net_minor),
            "commission_minor": 0,
            "other_fees_minor": 0,
            "net_cash_impact_minor": net_minor,
            "currency": CURRENCY,
            "broker_order_id": None,
            "execution_capacity": None,
            "executing_venue": None,
            "external_ref_id": m["external_ref_id"],
            "notes": m["notes"],
            "dedup_key": dedup,
            "status": normalize_status("active"),
            "created_at": now,
            "updated_at": now,
        }
        cursor.execute(sql, params)
        inserted += 1

    return inserted, skipped


def insert_holding_snapshots(cursor: sqlite3.Cursor) -> tuple[int, int, int | str]:
    cols = set(get_table_columns(cursor, "holding_snapshots"))
    if not cols:
        raise RuntimeError("La tabla 'holding_snapshots' no existe en trading.db.")

    now = utc_now()
    statement_id = resolve_statement_id(cursor)
    inserted = 0
    skipped = 0

    ticker_col = next((c for c in ("ticker", "symbol") if c in cols), None)

    for ticker, desc, qty_s, mprice_s, mval_s, cprice_s, unrl_s, cbasis_s in AUGUST_HOLDINGS:
        qty_dec = Decimal(qty_s)
        mprice_dec = Decimal(mprice_s)
        mval_dec = Decimal(mval_s)
        cprice_dec = Decimal(cprice_s)
        unrl_dec = Decimal(unrl_s)
        cbasis_dec = Decimal(cbasis_s)

        candidate_data = {
            "statement_id": statement_id,
            "account_id": ACCOUNT_ID,
            "snapshot_date": SNAPSHOT_DATE,
            "as_of_date": SNAPSHOT_DATE,
            "period": STATEMENT_PERIOD,
            "source_file": "agosto 2026.pdf",
            "ticker": ticker,
            "symbol": ticker,
            "description": desc,
            "quantity_nanos": to_nanos(qty_s),
            "quantity": float(qty_dec),
            "shares": float(qty_dec),
            "market_price_decimal": mprice_s,
            "market_price": float(mprice_dec),
            "market_value_minor": to_minor(mval_s),
            "market_value": float(mval_dec),
            "cost_price_decimal": cprice_s,
            "avg_price": float(cprice_dec),
            "cost_basis_minor": to_minor(cbasis_s),
            "cost_basis": float(cbasis_dec),
            "unrealized_pnl_minor": to_minor(unrl_s),
            "unrealized_pnl": float(unrl_dec),
            "cash_balance_minor": to_minor("194.86"),
            "cash_balance": 194.86,
            "currency": CURRENCY,
            "reconciliation_status": "reconciled",
            "notes": "Monthly Statement AUGUST - 2026 (Cash ending: $194.86, Long Market Value: $5,490.18)",
            "created_at": now,
            "updated_at": now,
        }

        row_data = {k: v for k, v in candidate_data.items() if k in cols}

        if "statement_id" in row_data and ticker_col:
            cursor.execute(
                f"SELECT 1 FROM holding_snapshots WHERE statement_id = ? AND UPPER(TRIM({ticker_col})) = ?;",
                (row_data["statement_id"], ticker),
            )
            if cursor.fetchone():
                skipped += 1
                continue

        col_names = ", ".join(row_data.keys())
        placeholders = ", ".join(f":{k}" for k in row_data.keys())
        cursor.execute(f"INSERT INTO holding_snapshots ({col_names}) VALUES ({placeholders});", row_data)
        inserted += 1

    return inserted, skipped, statement_id


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    try:
        ins_mov, skip_mov = insert_movements(cursor)
        ins_snap, skip_snap, stmt_id = insert_holding_snapshots(cursor)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    print(f"Movimientos insertados: {ins_mov} | Omitidos (ya existían): {skip_mov}")
    print(f"Snapshots insertados: {ins_snap} | Omitidos: {skip_snap} (statement_id={stmt_id})")


if __name__ == "__main__":
    main()