from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .io import coerce_nulls


@dataclass
class Profile:
    file: str
    rows: int
    columns: list[str]
    null_counts: dict[str, int]
    notes: list[str]


def _normalize_str(series: pd.Series) -> pd.Series:
    s = series.astype("string")
    s = s.str.strip()
    s = s.str.replace(r"\s+", " ", regex=True)
    return s


def _get_series(df: pd.DataFrame, col: str) -> pd.Series:
    if col in df.columns:
        return df[col]
    return pd.Series([pd.NA] * len(df), dtype="string")


def build_fact_passengers_monthly(df: pd.DataFrame, *, source_file: str = "") -> tuple[pd.DataFrame, Profile]:
    df = coerce_nulls(df)

    expected = ["西元年月", "每月入境人數", "每月出境人數", "每月過境人數", "每月總計"]
    missing = [c for c in expected if c not in df.columns]
    notes: list[str] = []
    if missing:
        notes.append(f"Missing expected columns: {missing}")

    out = pd.DataFrame(
        {
            "month_key": _normalize_str(_get_series(df, "西元年月")).str.zfill(6),
            "inbound": pd.to_numeric(_get_series(df, "每月入境人數"), errors="coerce"),
            "outbound": pd.to_numeric(_get_series(df, "每月出境人數"), errors="coerce"),
            "transit": pd.to_numeric(_get_series(df, "每月過境人數"), errors="coerce"),
            "total": pd.to_numeric(_get_series(df, "每月總計"), errors="coerce"),
        }
    )

    out["month_start_date"] = pd.to_datetime(
        out["month_key"].astype("string") + "01", format="%Y%m%d", errors="coerce"
    ).dt.date
    out["total_calc"] = out[["inbound", "outbound", "transit"]].sum(axis=1)
    out["total_matches"] = (out["total"].notna()) & (out["total_calc"].notna()) & (out["total"] == out["total_calc"])

    profile = Profile(
        file=source_file,
        rows=int(len(df)),
        columns=list(df.columns),
        null_counts={c: int(df[c].isna().sum()) for c in df.columns},
        notes=notes
        + [
            f"Month range: {out['month_key'].min()} .. {out['month_key'].max()}",
            f"Total-matches rate: {float(out['total_matches'].mean()) if len(out) else 0.0:.3f}",
        ],
    )

    return out, profile
