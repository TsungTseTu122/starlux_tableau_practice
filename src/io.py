from __future__ import annotations

from pathlib import Path

import pandas as pd


def read_csv(path: str | Path) -> pd.DataFrame:
    """Read a CSV trying UTF-8-SIG first (Excel-friendly), then UTF-8."""
    p = Path(path)
    try:
        return pd.read_csv(p, encoding="utf-8-sig")
    except UnicodeDecodeError:
        return pd.read_csv(p, encoding="utf-8")


def coerce_nulls(df: pd.DataFrame) -> pd.DataFrame:
    """Convert common string null markers to missing values."""
    df = df.copy()
    for col in df.columns:
        if df[col].dtype == object:
            df[col] = df[col].replace({"null": pd.NA, "NULL": pd.NA, "": pd.NA})
    return df
