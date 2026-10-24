import argparse
import contextlib
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from src.preview_statement_income import preview_database, cash_entries


def ledger(conn, aid):
    balances = dict(
        conn.execute(
            """
            SELECT c.cash_bucket, SUM(c.amount_minor)
              FROM cash_entries c
              JOIN movements m ON m.movement_id = c.movement_id
             WHERE m.account_id = ?
               AND m.status = 'active'
               AND m.classification_status = 'confirmed'
               AND c.currency = 'USD'
               AND c.cash_bucket IN ('BROKER_CASH', 'BANK_SWEEP')
             GROUP BY c.cash_bucket
            """,
            (aid,),
        )
    )

    quantities = dict(
        conn.execute(
            """
            SELECT ticker, quantity_nanos
              FROM portfolio_quantities
             WHERE account_id = ?
               AND currency = 'USD'
               AND quantity_nanos != 0
            """,
            (aid,),
        )
    )

    return balances, quantities


def import_income(conn, data, alias, pdf, digest):
    if data.get("review_required", False):
        notes = data.get("review_notes", [])
        detail = " | ".join(str(note) for note in notes)

        raise ValueError(
            "Importación bloqueada: el archivo requiere revisión. "
            + detail
        )

    if conn.in_transaction:
        raise ValueError(
            "Se requiere una conexion sin transaccion pendiente"
        )

    try:
        conn.execute("BEGIN IMMEDIATE")

        if conn.execute(
            "SELECT 1 FROM statements WHERE file_sha256 = ?",
            (digest,),
        ).fetchone():
            raise ValueError("PDF ya importado")

        expected_balances, expected_qty, fees = preview_database(
            conn, data, alias
        )

        aid = conn.execute(
            "SELECT account_id FROM accounts WHERE alias = ?",
            (alias,),
        ).fetchone()[0]

        snapshots = {
            h["ticker"]: h["quantity_nanos"]
            for h in data["holdings"]
            if h["quantity_nanos"]
        }

        if (
            len({h["ticker"] for h in data["holdings"]})
            != len(data["holdings"])
            or snapshots != expected_qty
        ):
            raise ValueError(
                "Las posiciones reportadas no coinciden con "
                "cantidades calculadas"
            )

        detail_market_value = sum(
            h["market_value_minor"]
            for h in data["holdings"]
        )

        market_value = data.get(
            "reported_long_value_minor",
            detail_market_value,
        )

        closing_cash = data["closing_cash_minor"]

        if (
            type(market_value) is not int
            or type(closing_cash) is not int
        ):
            raise ValueError(
                "Los valores agregados y el efectivo deben "
                "expresarse como enteros en centavos"
            )

        variance = data.get("reported_detail_variance_minor", 0)
        variance_reason = data.get("reported_detail_variance_reason")
        review_notes = data.get("review_notes", [])

        if type(variance) is not int:
            raise ValueError(
                "La varianza del detalle debe expresarse "
                "como entero en centavos"
            )

        if variance != 0:
            if variance_reason not in {
                "rounding",
                "statement_adjustment",
            }:
                raise ValueError(
                    "La varianza distinta de cero requiere un motivo válido"
                )

            if market_value != detail_market_value + variance:
                raise ValueError(
                    "El Long reportado no coincide con el detalle "
                    "más la varianza documentada"
                )

        if data.get("review_required") and not review_notes:
            raise ValueError(
                "Un estado marcado para revisión requiere notas "
                "de revisión"
            )

        total_value = data.get(
            "reported_total_value_minor",
            market_value + closing_cash,
        )

        if type(total_value) is not int:
            raise ValueError(
                "El valor total debe expresarse "
                "como enteros en centavos"
            )

        if total_value != market_value + closing_cash:
            raise ValueError(
                "El total reportado no coincide con posiciones "
                "más efectivo"
            )

        sid = conn.execute(
            """
            INSERT INTO statements(
                account_id, period_start, period_end, file_name,
                file_sha256, opening_cash_minor, closing_cash_minor,
                reported_long_value_minor, reported_total_value_minor,
                reported_realized_pl_minor, reported_costs_fees_minor,
                currency, import_status, reconciliation_status,
                reported_detail_variance_minor,
                reported_detail_variance_reason, review_notes
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'USD',
                'imported', 'quantity_cash_checked', ?, ?, ?
            )
            """,
            (
                aid,
                data["period_start"],
                data["period_end"],
                pdf.name,
                digest,
                data["opening_cash_minor"],
                data["closing_cash_minor"],
                market_value,
                total_value,
                data.get("reported_realized_pl_minor"),
                fees,
                variance,
                variance_reason,
                json.dumps(review_notes, ensure_ascii=False),
            ),
        ).lastrowid

        count_entries = 0

        for seq, r in enumerate(data["movements"], 1):
            if r.get("ticker"):
                conn.execute(
                    """
                    INSERT OR IGNORE INTO instruments(
                        ticker, created_at, updated_at
                    )
                    VALUES (?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                    """,
                    (r["ticker"],),
                )

            typ = r["type"]

            section = (
                "Income"
                if typ in ("DIVIDEND", "WITHHOLDING", "INTEREST")
                else "Transaction"
                if typ in ("BUY", "SELL", "INTERNAL_TRANSFER")
                else "Deposit & Withdrawals"
            )

            label = {
                "BUY": "Trade Entry",
                "SELL": "Trade Entry",
                "DIVIDEND": "Dividends",
                "WITHHOLDING": "Div. Adj(NRA Withheld)",
                "INTEREST": "Cash Interest",
                "INTERNAL_TRANSFER": "High-Yield Cash Sweep",
            }.get(typ, "Journal Entry(Cash)")

            rid = conn.execute(
                """
                INSERT INTO statement_rows(
                    statement_id, page_number, section, row_number,
                    raw_text, raw_entry_type, raw_symbol, review_status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 'reviewed')
                """,
                (
                    sid,
                    r["page"],
                    section,
                    r["row"],
                    json.dumps(r, ensure_ascii=False),
                    label,
                    r.get("ticker"),
                ),
            ).lastrowid

            mid = conn.execute(
                """
                INSERT INTO movements(
                    account_id, source_row_id, movement_type, ticker,
                    trade_date, source_sequence, quantity_nanos,
                    unit_price_decimal, gross_amount_minor,
                    commission_minor, currency, classification_status
                )
                VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'USD', 'confirmed'
                )
                """,
                (
                    aid,
                    rid,
                    typ,
                    r.get("ticker"),
                    r["date"],
                    seq,
                    r.get("qty"),
                    r.get("price"),
                    r["amount"],
                    r.get("commission", 0),
                ),
            ).lastrowid

            for bucket, amount in cash_entries(r):
                conn.execute(
                    """
                    INSERT INTO cash_entries(
                        movement_id, cash_bucket, amount_minor, currency
                    )
                    VALUES (?, ?, ?, 'USD')
                    """,
                    (mid, bucket, amount),
                )
                count_entries += 1

        for h in data["holdings"]:
            conn.execute(
                """
                INSERT INTO holding_snapshots(
                    statement_id, ticker, quantity_nanos,
                    market_price_decimal, market_value_minor,
                    average_cost_decimal, cost_basis_minor,
                    unrealized_pl_minor
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sid,
                    h["ticker"],
                    h["quantity_nanos"],
                    h["market_price"],
                    h["market_value_minor"],
                    h["average_cost"],
                    h["cost_basis_minor"],
                    h["unrealized_pl_minor"],
                ),
            )

        balances, qty = ledger(conn, aid)
        buckets = set(balances) | set(expected_balances)

        if qty != expected_qty or any(
            balances.get(k, 0) != expected_balances.get(k, 0)
            for k in buckets
        ):
            raise ValueError("Conciliacion posterior fallida")

        if conn.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("Error de integridad referencial")

        conn.commit()

        return {
            "movements": len(data["movements"]),
            "cash_entries": count_entries,
            "statement_id": sid,
        }

    except Exception:
        conn.rollback()
        raise


def main():
    from src.pipeline import DB_PATH

    p = argparse.ArgumentParser(
        description=(
            "Importacion mensual USD con ingresos y "
            "transferencias internas"
        )
    )
    p.add_argument("--data", required=True, type=Path)
    p.add_argument("--pdf", type=Path)
    p.add_argument("--account", default="Principal")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--confirm-reviewed-pdf", action="store_true")
    a = p.parse_args()

    data = json.loads(a.data.read_text(encoding="utf-8"))
    db = Path(DB_PATH).resolve()

    with contextlib.closing(
        sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)
    ) as conn:
        balances, qty, fees = preview_database(conn, data, a.account)
        print("Continuidad y conciliacion: OK")
        print("Movimientos:", len(data["movements"]))
        print("Efectivo total USD:", Decimal(sum(balances.values())) / 100)

        if not a.apply:
            print("VISTA PREVIA: sin cambios")
            return

        if (
            not a.pdf
            or not a.pdf.is_file()
            or not a.confirm_reviewed_pdf
        ):
            p.error("Requiere --pdf existente y --confirm-reviewed-pdf")

    digest = hashlib.sha256(a.pdf.read_bytes()).hexdigest()

    with contextlib.closing(sqlite3.connect(db)) as conn:
        conn.execute("PRAGMA foreign_keys=ON")

        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        backup = db.with_name(
            f"trading-before-income-import-{stamp}.db"
        )

        with contextlib.closing(sqlite3.connect(backup)) as target:
            conn.backup(target)

        result = import_income(
            conn, data, a.account, a.pdf, digest
        )

        print(
            "Importacion confirmada: "
            f"{result['movements']} movimientos, "
            f"{result['cash_entries']} efectos de efectivo."
        )
        print("Respaldo:", backup.name)
        print("positions y Google Sheets sin modificar.")


if __name__ == "__main__":
    main()