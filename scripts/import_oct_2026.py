import json
import re
import sqlite3
from datetime import datetime
from decimal import Decimal, InvalidOperation

DB_PATH = "data/trading.db"
FILE_NAME = "oct-2026.pdf"
DRY_RUN = False # Cambia a False cuando confirmes el resumen en consola

MONTHS_ES = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "oct": 10, "nov": 11, "dic": 12,
}

# Patrón para: "Nov 02, 2026 09:54 a.m. Venta BABA 1.41 USD 103.71 USD 146.23 USD 0.34"
TRADE_RE = re.compile(
    r"^(?P<mon>[A-Za-z]{3})\s+(?P<day>\d{1,2}),\s+(?P<year>\d{4})\s+"
    r"(?P<time>\d{1,2}:\d{2}\s*[ap]\.m\.)\s+"
    r"(?P<side>Compra|Venta)\s+(?P<ticker>[A-Z0-9.\-]+)\s+"
    r"(?P<qty>[0-9,]+(?:\.[0-9]+)?)\s+USD\s+"
    r"(?P<price>[0-9,]+(?:\.[0-9]+)?)\s+USD\s+"
    r"(?P<gross>[0-9,]+(?:\.[0-9]+)?)\s+USD\s+"
    r"(?P<comm>[0-9,]+(?:\.[0-9]+)?)$",
    re.IGNORECASE,
)

# Patrón para: Depósito, Retiro, Dividendo, Pago de interés
CASH_RE = re.compile(
    r"^(?P<mon>[A-Za-z]{3})\s+(?P<day>\d{1,2}),\s+(?P<year>\d{4})\s+"
    r"(?P<time>\d{1,2}:\d{2}\s*[ap]\.m\.)\s+"
    r"(?P<kind>Depósito|Retiro|Dividendo|Pago de interés)\s+"
    r"(?:(?P<ticker>[A-Z0-9.\-]+)\s+)?-?USD\s+(?P<amount>[0-9,]+(?:\.[0-9]+)?)",
    re.IGNORECASE,
)


def parse_dec(val: str) -> Decimal:
    return Decimal(val.replace(",", "").strip())


def to_minor(dec: Decimal) -> int:
    return int((dec * Decimal("100")).quantize(Decimal("1")))


def to_nanos(dec: Decimal) -> int:
    return int((dec * Decimal("1000000000")).quantize(Decimal("1")))


def parse_date_iso(mon_str: str, day_str: str, year_str: str) -> str:
    month = MONTHS_ES.get(mon_str[:3].lower())
    if not month:
        raise ValueError(f"Mes no reconocido: {mon_str}")
    dt = datetime(int(year_str), month, int(day_str))
    return dt.strftime("%Y-%m-%d")


def parse_row(raw_text: str) -> dict | None:
    text = " ".join((raw_text or "").strip().split())
    if not text:
        return None

    # Excluir explícitamente encabezados, pie regulatorio y comisiones de asesoría
    lower = text.lower()
    if (
        lower.startswith("operación ")
        or "comisión por servicios de asesoría" in lower
        or "comisión nacional bancaria" in lower
    ):
        return None

    m_trade = TRADE_RE.match(text)
    if m_trade:
        try:
            trade_date = parse_date_iso(
                m_trade.group("mon"), m_trade.group("day"), m_trade.group("year")
            )
            qty = parse_dec(m_trade.group("qty"))
            price = parse_dec(m_trade.group("price"))
            gross = parse_dec(m_trade.group("gross"))
            comm = parse_dec(m_trade.group("comm"))
            side = m_trade.group("side").lower()
            return {
                "trade_date": trade_date,
                "movement_type": "BUY" if side == "compra" else "SELL",
                "ticker": m_trade.group("ticker").upper(),
                "quantity_nanos": to_nanos(qty),
                "unit_price_decimal": f"{price:.2f}",
                "gross_amount_minor": to_minor(gross),
                "commission_minor": to_minor(comm),
                "currency": "USD",
            }
        except (ValueError, InvalidOperation):
            return None

    m_cash = CASH_RE.match(text)
    if m_cash:
        try:
            trade_date = parse_date_iso(
                m_cash.group("mon"), m_cash.group("day"), m_cash.group("year")
            )
            amount = abs(parse_dec(m_cash.group("amount")))
            kind = m_cash.group("kind").lower()
            ticker = (m_cash.group("ticker") or "").upper() or None

            if kind == "depósito":
                m_type = "CASH_IN"
            elif kind == "retiro":
                m_type = "CASH_OUT"
            elif kind == "dividendo":
                m_type = "DIVIDEND"
            else:
                m_type = "INTEREST"

            return {
                "trade_date": trade_date,
                "movement_type": m_type,
                "ticker": ticker,
                "quantity_nanos": None,
                "unit_price_decimal": None,
                "gross_amount_minor": to_minor(amount),
                "commission_minor": 0,
                "currency": "USD",
            }
        except (ValueError, InvalidOperation):
            return None

    return None


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON;")

        stmt = conn.execute(
            "SELECT statement_id, account_id FROM statements WHERE file_name = ?",
            (FILE_NAME,),
        ).fetchone()
        if not stmt:
            raise RuntimeError(f"No se encontró {FILE_NAME} en statements.")

        existing_ids = {
            r["source_row_id"]
            for r in conn.execute(
                "SELECT source_row_id FROM movements WHERE source_row_id IS NOT NULL"
            )
        }

        sr_rows = conn.execute(
            """
            SELECT source_row_id, row_number, raw_text
            FROM statement_rows
            WHERE statement_id = ?
            ORDER BY page_number, row_number
            """,
            (stmt["statement_id"],),
        ).fetchall()

        candidates = []
        for sr in sr_rows:
            if sr["source_row_id"] in existing_ids:
                continue
            parsed = parse_row(sr["raw_text"])
            if parsed:
                parsed["source_row_id"] = sr["source_row_id"]
                parsed["account_id"] = stmt["account_id"]
                candidates.append(parsed)

        counts = {}
        for c in candidates:
            counts[c["movement_type"]] = counts.get(c["movement_type"], 0) + 1

        print(f"Candidatos listos para {FILE_NAME}: {len(candidates)} | Desglose: {counts}")
        for c in candidates[:10]:
            print("  ->", c)
        if len(candidates) > 10:
            print(f"  ... ({len(candidates) - 10} más)")

        if DRY_RUN:
            print("\nDRY_RUN=True: no se insertó nada. Revisa y pon DRY_RUN=False para aplicar.")
            return

        with conn:
            for c in candidates:
                if c["ticker"]:
                    conn.execute(
                        "INSERT OR IGNORE INTO instruments (ticker, currency) VALUES (?, ?)",
                        (c["ticker"], c["currency"]),
                    )

                cur = conn.execute(
                    """
                    INSERT INTO movements (
                        account_id, source_row_id, trade_date, movement_type,
                        ticker, quantity_nanos, unit_price_decimal,
                        gross_amount_minor, commission_minor, currency,
                        classification_status, status
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'confirmed', 'active')
                    """,
                    (
                        c["account_id"],
                        c["source_row_id"],
                        c["trade_date"],
                        c["movement_type"],
                        c["ticker"],
                        c["quantity_nanos"],
                        c["unit_price_decimal"],
                        c["gross_amount_minor"],
                        c["commission_minor"],
                        c["currency"],
                    ),
                )
                new_id = cur.lastrowid
                conn.execute(
                    """
                    INSERT INTO movement_audit (
                        movement_id, action, previous_values_json, new_values_json, reason
                    )
                    VALUES (?, 'RESTORE', '{}', ?, ?)
                    """,
                    (
                        new_id,
                        json.dumps(c, ensure_ascii=False),
                        f"Importación inicial auditada desde {FILE_NAME} (source_row_id={c['source_row_id']})",
                    ),
                )                

        print(f"\nInsertados {len(candidates)} movimientos en {DB_PATH}.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()