from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

import pandas as pd

from .io import coerce_nulls


@dataclass
class Profile:
    file: str
    rows: int
    columns: list[str]
    null_counts: dict[str, int]
    notes: list[str]


def _na_series(length: int, *, dtype: str = "string") -> pd.Series:
    return pd.Series([pd.NA] * length, dtype=dtype)


def _get_series(df: pd.DataFrame, col: str) -> pd.Series:
    if col in df.columns:
        return df[col]
    return _na_series(len(df))


def _normalize_str(series: pd.Series) -> pd.Series:
    s = series.astype("string")
    s = s.str.strip()
    s = s.str.replace(r"\s+", " ", regex=True)
    return s


def _parse_local_dt(date_series: pd.Series, time_series: pd.Series) -> pd.Series:
    """Parse date+time that include '+08:00' suffix into tz-aware datetime."""
    date_clean = _normalize_str(date_series).str.replace("+08:00", "", regex=False)
    time_clean = _normalize_str(time_series).str.replace("+08:00", "", regex=False)

    dt_text = (date_clean.fillna("") + " " + time_clean.fillna("")).str.strip()
    dt = pd.to_datetime(dt_text, errors="coerce")

    try:
        dt = dt.dt.tz_localize("Asia/Taipei", nonexistent="shift_forward", ambiguous="NaT")
    except TypeError:
        dt = dt.dt.tz_convert("Asia/Taipei")

    return dt


OPTIONAL_FLIGHT_COLUMNS_ZH = {
    "機門": "gate",
    "行李轉盤": "baggage_carousel",
    "報到櫃台": "checkin_counter",
    "航班動態中文": "movement_zh",
    "航班動態英文": "movement_en",
}


def build_fact_flights_clean(df: pd.DataFrame, *, source_file: str = "") -> tuple[pd.DataFrame, Profile]:
    df = coerce_nulls(df)

    expected: list[str] = [
        "航廈",
        "方向",
        "航空公司代碼",
        "航空公司中文",
        "班次",
        "機門",
        "表訂日期",
        "表訂時間",
        "預計日期",
        "預計時間",
        "往來地點",
        "往來地點英文",
        "往來地點中文",
        "備註",
        "行李轉盤",
        "報到櫃台",
        "航班動態中文",
        "航班動態英文",
    ]

    missing = [c for c in expected if c not in df.columns]
    notes: list[str] = []
    if missing:
        notes.append(f"Missing expected columns: {missing}")

    # Normalize key text fields (robust to missing columns)
    terminal = _normalize_str(_get_series(df, "航廈"))
    direction = _normalize_str(_get_series(df, "方向"))
    airline_code = _normalize_str(_get_series(df, "航空公司代碼")).str.upper()
    airline_name_zh = _normalize_str(_get_series(df, "航空公司中文"))
    flight_number = _normalize_str(_get_series(df, "班次")).str.replace(" ", "", regex=False)
    airport_code = _normalize_str(_get_series(df, "往來地點")).str.upper()
    city_en = _normalize_str(_get_series(df, "往來地點英文"))
    city_zh = _normalize_str(_get_series(df, "往來地點中文"))
    note = _normalize_str(_get_series(df, "備註"))

    gate = _normalize_str(_get_series(df, "機門"))
    baggage_carousel = _normalize_str(_get_series(df, "行李轉盤"))
    checkin_counter = _normalize_str(_get_series(df, "報到櫃台"))
    movement_zh = _normalize_str(_get_series(df, "航班動態中文"))
    movement_en = _normalize_str(_get_series(df, "航班動態英文"))

    scheduled_dt = _parse_local_dt(_get_series(df, "表訂日期"), _get_series(df, "表訂時間"))
    estimated_dt = _parse_local_dt(_get_series(df, "預計日期"), _get_series(df, "預計時間"))

    out = pd.DataFrame(
        {
            "terminal": terminal,
            "direction": direction,
            "airline_code": airline_code,
            "airline_name_zh": airline_name_zh,
            "flight_number": flight_number,
            "gate": gate,
            "scheduled_dt": scheduled_dt,
            "estimated_dt": estimated_dt,
            "airport_code": airport_code,
            "city_en": city_en,
            "city_zh": city_zh,
            "note": note,
            "baggage_carousel": baggage_carousel,
            "checkin_counter": checkin_counter,
            "movement_zh": movement_zh,
            "movement_en": movement_en,
        }
    )

    # Derived fields
    out["scheduled_date"] = out["scheduled_dt"].dt.date
    out["scheduled_hour"] = out["scheduled_dt"].dt.hour
    out["month_key"] = out["scheduled_dt"].dt.strftime("%Y%m")

    delay_td = out["estimated_dt"] - out["scheduled_dt"]
    out["delay_minutes"] = (delay_td.dt.total_seconds() / 60).round().astype("Int64")

    out["on_time_flag"] = pd.NA
    mask_delay = out["delay_minutes"].notna()
    out.loc[mask_delay, "on_time_flag"] = (out.loc[mask_delay, "delay_minutes"] <= 15).astype("Int64")

    status_map = {
        "準時": "On Time",
        "已到": "Arrived",
        "改時": "Rescheduled",
    }
    out["status_category"] = out["note"].map(status_map).fillna("Other")

    out["flight_code"] = out["airline_code"].astype("string") + out["flight_number"].astype("string")
    out["flight_id"] = (
        out["flight_code"].astype("string")
        + "-"
        + out["direction"].fillna("")
        + "-"
        + out["scheduled_dt"].dt.strftime("%Y%m%d%H%M").fillna("")
    )

    out["scheduled_dt_local"] = out["scheduled_dt"].dt.tz_convert("Asia/Taipei").dt.strftime("%Y-%m-%d %H:%M:%S")
    out["estimated_dt_local"] = out["estimated_dt"].dt.tz_convert("Asia/Taipei").dt.strftime("%Y-%m-%d %H:%M:%S")

    out = out.drop(columns=["scheduled_dt", "estimated_dt"]).rename(
        columns={"scheduled_dt_local": "scheduled_dt", "estimated_dt_local": "estimated_dt"}
    )

    # Match original column order for stable downstream Tableau workbooks.
    ordered_cols = [
        "terminal",
        "direction",
        "airline_code",
        "airline_name_zh",
        "flight_number",
        "gate",
        "airport_code",
        "city_en",
        "city_zh",
        "note",
        "baggage_carousel",
        "checkin_counter",
        "movement_zh",
        "movement_en",
        "scheduled_date",
        "scheduled_hour",
        "month_key",
        "delay_minutes",
        "on_time_flag",
        "status_category",
        "flight_code",
        "flight_id",
        "scheduled_dt",
        "estimated_dt",
    ]
    out = out[ordered_cols]

    profile = Profile(
        file=source_file,
        rows=int(len(df)),
        columns=list(df.columns),
        null_counts={c: int(df[c].isna().sum()) for c in df.columns},
        notes=notes
        + [
            f"Unique scheduled dates: {int(pd.Series(out['scheduled_date']).nunique())}",
            f"Direction values: {sorted(pd.Series(out['direction'].dropna().unique()).tolist())}",
            f"Terminal values: {sorted(pd.Series(out['terminal'].dropna().unique()).tolist())}",
        ],
    )

    return out, profile


def build_dimensions_from_flights(fact: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    dim_airline = (
        fact[["airline_code", "airline_name_zh"]]
        .dropna(subset=["airline_code"])
        .drop_duplicates()
        .sort_values(["airline_code"])
        .reset_index(drop=True)
    )

    dim_airport = (
        fact[["airport_code", "city_en", "city_zh"]]
        .dropna(subset=["airport_code"])
        .drop_duplicates()
        .sort_values(["airport_code"])
        .reset_index(drop=True)
    )

    return dim_airline, dim_airport


def filter_starlux_flights(fact: pd.DataFrame) -> pd.DataFrame:
    """StarLux filter rule:

    - include if airline_code == 'JX'
    - OR if airline_code is missing and flight_number starts with 'JX'
    """
    airline_code = fact.get("airline_code", pd.Series([pd.NA] * len(fact), dtype="string")).astype("string").str.upper()
    flight_number = fact.get("flight_number", pd.Series([pd.NA] * len(fact), dtype="string")).astype("string").str.upper()

    mask_code = airline_code == "JX"
    mask_fallback = airline_code.isna() & flight_number.str.startswith("JX", na=False)
    return fact.loc[mask_code | mask_fallback].copy()
