from pathlib import Path
import sqlite3
from datetime import datetime, timezone
from src.pipeline import DB_PATH, connect, initialize_db
import contextlib

SCHEMA_PATH = Path(__file__).with_name("portfolio_schema.sql")


def initialize_portfolio(conn):
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    _add_statement_variance_columns(conn)


def _add_statement_variance_columns(conn):
    columns = {
        row[1]
        for row in conn.execute(
            "PRAGMA table_info(statements)"
        ).fetchall()
    }

    if "reported_detail_variance_minor" not in columns:
        conn.execute(
            """
            ALTER TABLE statements
            ADD COLUMN reported_detail_variance_minor
            INTEGER NOT NULL DEFAULT 0
            """
        )

    if "reported_detail_variance_reason" not in columns:
        conn.execute(
            """
            ALTER TABLE statements
            ADD COLUMN reported_detail_variance_reason TEXT
            """
        )

    if "review_notes" not in columns:
        conn.execute(
            """
            ALTER TABLE statements
            ADD COLUMN review_notes TEXT
            """
        )


def main():
    conn = connect()
    try:
        if conn.execute("PRAGMA user_version").fetchone() is None:
            raise RuntimeError("No se pudo comprobar SQLite")

        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        backup = Path(DB_PATH).with_name(
            f"trading-before-portfolio-{stamp}.db"
        )

        with contextlib.closing(sqlite3.connect(backup)) as target:
            conn.backup(target)

        initialize_db(conn)
        initialize_portfolio(conn)

        violations = conn.execute("PRAGMA foreign_key_check").fetchall()
        if violations:
            raise RuntimeError(f"Revisar claves externas: {violations}")

        print(f"Respaldo local: {backup.name}")
        print("Esquema portfolio v1 listo. No se importaron movimientos.")
        print("La tabla positions existente no se ha modificado.")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()