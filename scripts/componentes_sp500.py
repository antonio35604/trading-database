from io import StringIO
from pathlib import Path
import pandas as pd
import requests

URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
HEADERS = {"User-Agent": "Mozilla/5.0"}


def get_sp500_df(url: str = URL) -> pd.DataFrame:
  response = requests.get(url, headers=HEADERS, timeout=15)
  response.raise_for_status()

  df = pd.read_html(StringIO(response.text), header=0)[0]
  df["Symbol"] = df["Symbol"].astype(str).str.strip()
  df["Ticker_YF"] = df["Symbol"].str.replace(".", "-", regex=False)
  return df


def save_sp500_csv(output_path: str = "data/sp500_completo.csv") -> pd.DataFrame:
  df = get_sp500_df()
  path = Path(output_path)
  path.parent.mkdir(parents=True, exist_ok=True)
  df.to_csv(path, index=False, encoding="utf-8-sig")
  print(f"Guardado: {path} ({len(df)} filas)")
  return df


if __name__ == "__main__":
  df_sp500 = save_sp500_csv()