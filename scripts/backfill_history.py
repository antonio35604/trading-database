from __future__ import annotations

import argparse
import time
from pathlib import Path

from src.market_pipeline import connect, export_current, get_active_ticker_pairs, save_price, upsert_instrument
from src.yahoo_client import extract_ticker_rows, fetch_yahoo_daily


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill histórico en market_daily por lotes")
    parser.add_argument("--days", type=int, default=1860, help="Días calendario hacia atrás (~5.1 años)")
    parser.add_argument("--batch-size", type=int, default=50, help="Tickers por lote")
    parser.add_argument("--sleep", type=float, default=2.5, help="Segundos de pausa entre lotes")
    parser.add_argument("--no-export", action="store_true", help="No exportar CSV al terminar")
    args = parser.parse_args()

    conn = connect()
    try:
        pairs = get_active_ticker_pairs(conn)
        if not pairs:
            print("No hay tickers activos.")
            return

        total = len(pairs)
        total_batches = (total + args.batch_size - 1) // args.batch_size
        print(f"Iniciando backfill de {args.days} días para {total} tickers en {total_batches} lotes...")

        saved_rows = 0
        for b_idx in range(total_batches):
            chunk = pairs[b_idx * args.batch_size : (b_idx + 1) * args.batch_size]
            yf_symbols = sorted({yf_tk for _, yf_tk in chunk})
            print(f"[Lote {b_idx + 1}/{total_batches}] Descargando {len(yf_symbols)} símbolos...")

            try:
                df = fetch_yahoo_daily(yf_symbols, days=args.days)
            except Exception as exc:
                print(f"  Error en lote {b_idx + 1}: {exc}")
                time.sleep(args.sleep)
                continue

            batch_count = 0
            for ticker, yf_tk in chunk:
                upsert_instrument(conn, ticker)
                rows = extract_ticker_rows(df, yf_tk)
                for row in rows:
                    save_price(conn, ticker, row, source="yfinance_backfill")
                    batch_count += 1

            conn.commit()
            saved_rows += batch_count
            print(f"  Lote {b_idx + 1} guardado ({batch_count} barras). Acumulado: {saved_rows:,}")

            if b_idx + 1 < total_batches:
                time.sleep(args.sleep)

        if not args.no_export:
            export_current(conn)
            print("market_current.csv regenerado.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
