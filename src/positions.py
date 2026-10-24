from __future__ import annotations

from src.pipeline import connect, initialize_db


def initialize_positions(conn) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS positions (
            position_id INTEGER PRIMARY KEY,
            account TEXT NOT NULL DEFAULT 'Principal'
                CHECK(length(trim(account)) > 0),
            ticker TEXT NOT NULL,
            quantity REAL NOT NULL CHECK(quantity >= 0),
            avg_cost REAL NOT NULL CHECK(avg_cost >= 0),
            currency TEXT NOT NULL DEFAULT 'USD'
                CHECK(length(currency) = 3),
            notes TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(account, ticker),
            FOREIGN KEY(ticker)
                REFERENCES instruments(ticker)
                ON DELETE RESTRICT
        )
    """)
    conn.commit()


def main() -> None:
    conn = connect()

    try:
        initialize_db(conn)
        initialize_positions(conn)

        columns = conn.execute(
            "PRAGMA table_info(positions)"
        ).fetchall()

        print("Tabla positions lista.")
        print("Columnas:", ", ".join(column[1] for column in columns))
    finally:
        conn.close()


if __name__ == "__main__":
    main()