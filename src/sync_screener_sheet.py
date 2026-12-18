from __future__ import annotations

from pathlib import Path

import pandas as pd

from scripts.screener_entradas import (
    DEFAULT_CSV_PATH,
    DEFAULT_DB_PATH,
    build_screener_df,
)
from src.sheets_client import ROOT_DIR, utc_now, write_table

TARGET_WORKSHEET = "Screener_Entradas"
SCREENER_DIR = ROOT_DIR / "data" / "screeners"


def _format_cell(val: object) -> str | int | float:
    if pd.isna(val):
        return ""
    if isinstance(val, bool):
        return "TRUE" if val else "FALSE"
    if isinstance(val, float):
        return round(val, 4)
    return str(val)


def export_to_google_sheets(csv_path: Path | None = None) -> None:
    if csv_path is not None and csv_path.exists():
        target_csv = csv_path
        df = pd.read_csv(target_csv)
    else:
        df = build_screener_df(
            csv_path=DEFAULT_CSV_PATH,
            db_path=DEFAULT_DB_PATH,
        )
        if df.empty:
            print("El screener no genero candidatos; se omite exportacion.")
            return
        latest_date = str(df["trade_date"].dropna().max() or "latest")
        SCREENER_DIR.mkdir(parents=True, exist_ok=True)
        target_csv = SCREENER_DIR / f"screener_{latest_date}.csv"
        df.to_csv(target_csv, index=False, encoding="utf-8-sig")

    if df.empty:
        print(f"El archivo {target_csv.name} esta vacio; se omite exportacion.")
        return

    if "ticker" in df.columns:
        ordered = ["ticker"] + [c for c in df.columns if c != "ticker"]
        df = df[ordered]
    df["Actualizado"] = utc_now()
    headers = list(df.columns)
    rows = [
        [_format_cell(v) for v in row]
        for row in df.itertuples(index=False, name=None)
    ]

    write_table(
        TARGET_WORKSHEET,
        headers,
        rows,
        extra_rows=20,
        extra_cols=2,
        min_rows=100,
        min_cols=20,
    )

    print(
        f"Exportacion completada: {len(rows)} candidatos desde "
        f"'{target_csv.name}' en la pestana '{TARGET_WORKSHEET}'."
    )


if __name__ == "__main__":
    export_to_google_sheets()
