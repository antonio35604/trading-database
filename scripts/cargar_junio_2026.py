from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from src.pipeline import DB_PATH

ACCOUNT_ID = "176940082"
CURRENCY = "USD"
STATEMENT_PERIOD = "2026-06"
SNAPSHOT_DATE = "2026-06-30"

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

# 18 ejecuciones exactas extraídas de las confirmaciones diarias de junio 2026
JUNE_TRADES = [
    # --- 2026-06-01 ---
    {
        "trade_date": "2026-06-01",
        "trade_time_et": "10:18:59",
        "settle_date": "2026-06-02",
        "movement_type": "SELL",
        "ticker": "CORT",
        "qty": "-1",
        "exec_price": "69.400000",
        "stmt_price": "69.40",
        "gross_usd": "69.40",
        "comm_usd": "0.24",
        "net_cash_usd": "69.16",
        "order_id": "a7e7d4f9-32da-4d8b-b0d1-394f8dfe9661",
        "capacity": "agency",
        "venue": "XNAS",
        "daily_file": "Operaciones del 1 de junio de 2026.pdf",
    },
    {
        "trade_date": "2026-06-01",
        "trade_time_et": "13:41:15",
        "settle_date": "2026-06-02",
        "movement_type": "BUY",
        "ticker": "ETHA",
        "qty": "3",
        "exec_price": "14.976300",
        "stmt_price": "14.98",
        "gross_usd": "-44.93",
        "comm_usd": "0.15",
        "net_cash_usd": "-45.08",
        "order_id": "4d72ebbe-c29b-4294-bd95-4cca8331bca3",
        "capacity": "agency",
        "venue": "XNAS",
        "daily_file": "Operaciones del 1 de junio de 2026.pdf",
    },
    {
        "trade_date": "2026-06-01",
        "trade_time_et": "13:41:16",
        "settle_date": "2026-06-02",
        "movement_type": "BUY",
        "ticker": "ETHA",
        "qty": "1.65060796",
        "exec_price": "14.976300",
        "stmt_price": "14.98",
        "gross_usd": "-24.72",
        "comm_usd": "0.08",
        "net_cash_usd": "-24.80",
        "order_id": "4d72ebbe-c29b-4294-bd95-4cca8331bca3",
        "capacity": "principal",
        "venue": "XNAS",
        "daily_file": "Operaciones del 1 de junio de 2026.pdf",
    },
    {
        "trade_date": "2026-06-01",
        "trade_time_et": "15:11:49",
        "settle_date": "2026-06-02",
        "movement_type": "SELL",
        "ticker": "SGOV",
        "qty": "-1",
        "exec_price": "100.390000",
        "stmt_price": "100.39",
        "gross_usd": "100.39",
        "comm_usd": "0.35",
        "net_cash_usd": "100.04",
        "order_id": "22939232-db13-44c3-bda8-011a913157af",
        "capacity": "agency",
        "venue": "XNYS",
        "daily_file": "Operaciones del 1 de junio de 2026.pdf",
    },
    {
        "trade_date": "2026-06-01",
        "trade_time_et": "15:12:17",
        "settle_date": "2026-06-02",
        "movement_type": "BUY",
        "ticker": "ETHA",
        "qty": "5",
        "exec_price": "15.025000",
        "stmt_price": "15.03",
        "gross_usd": "-75.13",
        "comm_usd": "0.26",
        "net_cash_usd": "-75.39",
        "order_id": "897c3416-067e-499b-b5e7-51d1137afad1",
        "capacity": "agency",
        "venue": "XNAS",
        "daily_file": "Operaciones del 1 de junio de 2026.pdf",
    },
    {
        "trade_date": "2026-06-01",
        "trade_time_et": "15:12:17",
        "settle_date": "2026-06-02",
        "movement_type": "BUY",
        "ticker": "ETHA",
        "qty": "1.635940099",
        "exec_price": "15.025000",
        "stmt_price": "15.03",
        "gross_usd": "-24.58",
        "comm_usd": "0.08",
        "net_cash_usd": "-24.66",
        "order_id": "897c3416-067e-499b-b5e7-51d1137afad1",
        "capacity": "principal",
        "venue": "XNAS",
        "daily_file": "Operaciones del 1 de junio de 2026.pdf",
    },
    {
        "trade_date": "2026-06-01",
        "trade_time_et": "15:12:47",
        "settle_date": "2026-06-02",
        "movement_type": "SELL",
        "ticker": "MA",
        "qty": "-1",
        "exec_price": "496.330000",
        "stmt_price": "496.33",
        "gross_usd": "496.33",
        "comm_usd": "1.73",
        "net_cash_usd": "494.60",
        "order_id": "dd741955-8080-4d12-a49f-cf862c483224",
        "capacity": "agency",
        "venue": "XNYS",
        "daily_file": "Operaciones del 1 de junio de 2026.pdf",
    },
    {
        "trade_date": "2026-06-01",
        "trade_time_et": "15:13:03",
        "settle_date": "2026-06-02",
        "movement_type": "BUY",
        "ticker": "ETHA",
        "qty": "31",
        "exec_price": "15.026900",
        "stmt_price": "15.03",
        "gross_usd": "-465.83",
        "comm_usd": "1.63",
        "net_cash_usd": "-467.46",
        "order_id": "f0e4f36d-b713-485d-bb5f-087baa08736f",
        "capacity": "agency",
        "venue": "XNAS",
        "daily_file": "Operaciones del 1 de junio de 2026.pdf",
    },
    {
        "trade_date": "2026-06-01",
        "trade_time_et": "15:13:03",
        "settle_date": "2026-06-02",
        "movement_type": "BUY",
        "ticker": "ETHA",
        "qty": "1.800105144",
        "exec_price": "15.026900",
        "stmt_price": "15.03",
        "gross_usd": "-27.05",
        "comm_usd": "0.09",
        "net_cash_usd": "-27.14",
        "order_id": "f0e4f36d-b713-485d-bb5f-087baa08736f",
        "capacity": "principal",
        "venue": "XNAS",
        "daily_file": "Operaciones del 1 de junio de 2026.pdf",
    },
    # --- 2026-06-02 ---
    {
        "trade_date": "2026-06-02",
        "trade_time_et": "12:09:42",
        "settle_date": "2026-06-03",
        "movement_type": "BUY",
        "ticker": "ETHA",
        "qty": "81",
        "exec_price": "14.477200",
        "stmt_price": "14.48",
        "gross_usd": "-1172.65",
        "comm_usd": "4.10",
        "net_cash_usd": "-1176.75",
        "order_id": "992a1332-c307-4b28-a49d-c5b8063fc8b2",
        "capacity": "agency",
        "venue": "XNAS",
        "daily_file": "Operaciones del 2 de junio de 2026.pdf",
    },
    {
        "trade_date": "2026-06-02",
        "trade_time_et": "12:09:42",
        "settle_date": "2026-06-03",
        "movement_type": "BUY",
        "ticker": "ETHA",
        "qty": "1.889177465",
        "exec_price": "14.477200",
        "stmt_price": "14.48",
        "gross_usd": "-27.35",
        "comm_usd": "0.09",
        "net_cash_usd": "-27.44",
        "order_id": "992a1332-c307-4b28-a49d-c5b8063fc8b2",
        "capacity": "principal",
        "venue": "XNAS",
        "daily_file": "Operaciones del 2 de junio de 2026.pdf",
    },
    {
        "trade_date": "2026-06-02",
        "trade_time_et": "12:10:36",
        "settle_date": "2026-06-03",
        "movement_type": "BUY",
        "ticker": "ETHA",
        "qty": "77",
        "exec_price": "14.487500",
        "stmt_price": "14.49",
        "gross_usd": "-1115.54",
        "comm_usd": "3.90",
        "net_cash_usd": "-1119.44",
        "order_id": "4a489278-534f-4ec8-82c5-15aa3e00f0d3",
        "capacity": "agency",
        "venue": "XNAS",
        "daily_file": "Operaciones del 2 de junio de 2026.pdf",
    },
    {
        "trade_date": "2026-06-02",
        "trade_time_et": "12:10:36",
        "settle_date": "2026-06-03",
        "movement_type": "BUY",
        "ticker": "ETHA",
        "qty": "1.688352027",
        "exec_price": "14.487500",
        "stmt_price": "14.49",
        "gross_usd": "-24.46",
        "comm_usd": "0.08",
        "net_cash_usd": "-24.54",
        "order_id": "4a489278-534f-4ec8-82c5-15aa3e00f0d3",
        "capacity": "principal",
        "venue": "XNAS",
        "daily_file": "Operaciones del 2 de junio de 2026.pdf",
    },
    # --- 2026-06-03 ---
    {
        "trade_date": "2026-06-03",
        "trade_time_et": "13:06:13",
        "settle_date": "2026-06-04",
        "movement_type": "SELL",
        "ticker": "ETHA",
        "qty": "-305",
        "exec_price": "13.735000",
        "stmt_price": "13.74",
        "gross_usd": "4189.18",
        "comm_usd": "14.66",
        "net_cash_usd": "4174.52",
        "order_id": "2e2a7cce-710f-4344-839d-fdde22c740ff",
        "capacity": "agency",
        "venue": "XNAS",
        "daily_file": "Operaciones del 3 de junio de 2026.pdf",
    },
    {
        "trade_date": "2026-06-03",
        "trade_time_et": "13:06:13",
        "settle_date": "2026-06-04",
        "movement_type": "SELL",
        "ticker": "ETHA",
        "qty": "-0.664182695",
        "exec_price": "13.735000",
        "stmt_price": "13.74",
        "gross_usd": "9.12",
        "comm_usd": "0.03",
        "net_cash_usd": "9.09",
        "order_id": "2e2a7cce-710f-4344-839d-fdde22c740ff",
        "capacity": "principal",
        "venue": "XNAS",
        "daily_file": "Operaciones del 3 de junio de 2026.pdf",
    },
    # --- 2026-06-04 ---
    {
        "trade_date": "2026-06-04",
        "trade_time_et": "10:18:17",
        "settle_date": "2026-06-05",
        "movement_type": "BUY",
        "ticker": "ETHA",
        "qty": "307",
        "exec_price": "13.485900",
        "stmt_price": "13.49",
        "gross_usd": "-4140.17",
        "comm_usd": "14.49",
        "net_cash_usd": "-4154.66",
        "order_id": "34664133-7b13-4a1b-9269-ec20cdf3f03c",
        "capacity": "agency",
        "venue": "XNAS",
        "daily_file": "Operaciones del 4 de junio de 2026.pdf",
    },
    {
        "trade_date": "2026-06-04",
        "trade_time_et": "10:18:17",
        "settle_date": "2026-06-05",
        "movement_type": "BUY",
        "ticker": "ETHA",
        "qty": "2.140754417",
        "exec_price": "13.485900",
        "stmt_price": "13.49",
        "gross_usd": "-28.87",
        "comm_usd": "0.10",
        "net_cash_usd": "-28.97",
        "order_id": "34664133-7b13-4a1b-9269-ec20cdf3f03c",
        "capacity": "principal",
        "venue": "XNAS",
        "daily_file": "Operaciones del 4 de junio de 2026.pdf",
    },
    # --- 2026-06-24 ---
    {
        "trade_date": "2026-06-24",
        "trade_time_et": "14:21:28",
        "settle_date": "2026-06-25",
        "movement_type": "BUY",
        "ticker": "ETHA",
        "qty": "310",
        "exec_price": "11.900000",
        "stmt_price": "11.90",
        "gross_usd": "-3689.00",
        "comm_usd": "12.91",
        "net_cash_usd": "-3701.91",
        "order_id": "b7ed9001-46a1-476d-bb17-306528610e17",
        "capacity": "agency",
        "venue": "XNAS",
        "daily_file": "Operaciones del 24 de junio de 2026.pdf",
    },
]

# Movimientos no-trade del estado de cuenta mensual (junio 2026.pdf)
JUNE_NON_TRADE_MOVEMENTS = [
    {
        "trade_date": "2026-06-01",
        "movement_type": "CASH_OUT",
        "ticker": None,
        "net_cash_usd": "-2252.00",
        "external_ref_id": "bea2d186-8f49-4e48-9803-5b2c8fddb5b6",
        "notes": "Journal Entry(Cash) withdrawal",
    },
    {
        "trade_date": "2026-06-02",
        "movement_type": "CASH_IN",
        "ticker": None,
        "net_cash_usd": "1204.20",
        "external_ref_id": "019e8918-c660-729a-8644-6e18ef68c988",
        "notes": "Journal Entry (Cash) deposit 1",
    },
    {
        "trade_date": "2026-06-02",
        "movement_type": "CASH_IN",
        "ticker": None,
        "net_cash_usd": "1143.99",
        "external_ref_id": "019e8919-9897-799c-9143-827a8977cba6",
        "notes": "Journal Entry (Cash) deposit 2",
    },
    {
        "trade_date": "2026-06-04",
        "movement_type": "DIVIDEND",
        "ticker": "SGOV",
        "net_cash_usd": "0.30",
        "external_ref_id": "div-sgov-2026-06-04",
        "notes": "Cash DIV @ 0.299492, Pos QTY: 1, Rec Date: 2026-06-01",
    },
    {
        "trade_date": "2026-06-04",
        "movement_type": "WITHHOLDING",
        "ticker": "SGOV",
        "net_cash_usd": "-0.03",
        "external_ref_id": "nra-sgov-2026-06-04",
        "notes": "DIV tax withholding on $0.30 at 10% for tax country MEX; w8w9: w8",
    },
    {
        "trade_date": "2026-06-24",
        "movement_type": "CASH_IN",
        "ticker": None,
        "net_cash_usd": "4512.64",
        "external_ref_id": "630f8b69-985a-4017-aefe-8b9a229e2dba",
        "notes": "Journal Entry(Cash) deposit 3",
    },
    {
        "trade_date": "2026-06-30",
        "movement_type": "INTEREST",
        "ticker": None,
        "net_cash_usd": "0.33",
        "external_ref_id": "sweep-int-2026-06-30",
        "notes": "June 2026 Sweep Cash Interest",
    },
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
    """Devuelve siempre la magnitud positiva (> 0) en nanounidades para cumplir el CHECK de movements."""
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
    """Busca un statement_id existente para junio 2026 en `statements` o crea/retorna uno válido."""
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='statements';")
    if cursor.fetchone():
        stmt_cols = get_table_columns(cursor, "statements")
        id_col = "id" if "id" in stmt_cols else ("statement_id" if "statement_id" in stmt_cols else None)
        if id_col:
            cursor.execute(f"SELECT {id_col} FROM statements ORDER BY {id_col} DESC LIMIT 1;")
            row = cursor.fetchone()
            if row and row[0] is not None:
                return row[0]

    # Respaldo si no existe registro en `statements`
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

    for idx, t in enumerate(JUNE_TRADES, start=1):
        mtype = normalize_movement_type(t["movement_type"])
        qty_nanos = to_nanos(t["qty"])
        dedup = make_dedup_key(
            ACCOUNT_ID,
            t["trade_date"],
            t["trade_time_et"],
            t["order_id"],
            t["capacity"],
            t["ticker"],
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
            "gross_amount_minor": to_minor(t["gross_usd"], non_negative=True),
            "commission_minor": to_minor(t["comm_usd"], non_negative=True),
            "other_fees_minor": 0,
            "net_cash_impact_minor": to_minor(t["net_cash_usd"]),
            "currency": CURRENCY,
            "broker_order_id": t["order_id"],
            "execution_capacity": t["capacity"],
            "executing_venue": t["venue"],
            "external_ref_id": f"{t['order_id']}:{t['capacity']}",
            "notes": f"Reconciled June 2026 trade #{idx}",
            "dedup_key": dedup,
            "status": normalize_status("active"),
            "created_at": now,
            "updated_at": now,
        }
        cursor.execute(sql, params)
        inserted += 1

    for m in JUNE_NON_TRADE_MOVEMENTS:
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
            "daily_source_file": "junio 2026.pdf",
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


def insert_holding_snapshot(cursor: sqlite3.Cursor) -> str:
    """Inserta el snapshot de cierre al 2026-06-30 adaptándose a las columnas de holding_snapshots."""
    cols = set(get_table_columns(cursor, "holding_snapshots"))
    if not cols:
        raise RuntimeError("La tabla 'holding_snapshots' no existe en trading.db.")

    now = utc_now()
    statement_id = resolve_statement_id(cursor)

    candidate_data = {
        "statement_id": statement_id,
        "account_id": ACCOUNT_ID,
        "snapshot_date": SNAPSHOT_DATE,
        "as_of_date": SNAPSHOT_DATE,
        "period": STATEMENT_PERIOD,
        "source_file": "junio 2026.pdf",
        "ticker": "ETHA",
        "symbol": "ETHA",
        "description": "ISHARES ETHEREUM TR SHS",
        "quantity_nanos": to_nanos("619.140754417"),
        "quantity": 619.140754417,
        "shares": 619.140754417,
        "market_price_decimal": "11.89",
        "market_price": 11.89,
        "market_value_minor": to_minor("7361.58"),
        "market_value": 7361.58,
        "cost_price_decimal": "12.69",
        "avg_price": 12.69184744,
        "cost_basis_minor": to_minor("7858.04"),
        "cost_basis": 7858.04,
        "unrealized_pnl_minor": to_minor("-496.46"),
        "unrealized_pnl": -496.46,
        "cash_balance_minor": to_minor("811.34"),
        "cash_balance": 811.34,
        "currency": CURRENCY,
        "reconciliation_status": "reconciled",
        "notes": "Monthly Statement JUNE - 2026 (Cash ending: $811.34, Total Market Value: $8,172.92)",
        "created_at": now,
        "updated_at": now,
    }

    row_data = {k: v for k, v in candidate_data.items() if k in cols}

    date_col = next((c for c in ("snapshot_date", "as_of_date", "period") if c in row_data), None)
    ticker_col = next((c for c in ("ticker", "symbol") if c in row_data), None)

    if date_col and ticker_col:
        cursor.execute(
            f"SELECT 1 FROM holding_snapshots WHERE {date_col} = ? AND UPPER(TRIM({ticker_col})) = ?;",
            (row_data[date_col], "ETHA"),
        )
        if cursor.fetchone():
            return "Snapshot de ETHA al 2026-06-30 ya existía (omitido)."

    col_names = ", ".join(row_data.keys())
    placeholders = ", ".join(f":{k}" for k in row_data.keys())
    cursor.execute(f"INSERT INTO holding_snapshots ({col_names}) VALUES ({placeholders});", row_data)
    return f"Snapshot de cierre 2026-06-30 (statement_id={statement_id}, 619.140754417 ETHA @ $11.89, Costo Base $7,858.04) insertado."


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    try:
        ins_mov, skip_mov = insert_movements(cursor)
        snap_msg = insert_holding_snapshot(cursor)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    print(f"Movimientos insertados: {ins_mov} | Omitidos (ya existían): {skip_mov}")
    print(snap_msg)


if __name__ == "__main__":
    main()