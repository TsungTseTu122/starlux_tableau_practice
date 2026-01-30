from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd


WORKDIR = Path(__file__).resolve().parent
RAW_FLIGHTS = WORKDIR / "Taoyuan International Airport real-time flights V2.csv"
RAW_PAX = WORKDIR / "Taoyuan International Airport passenger traffic monthly statistics.csv"
OUT_DIR = WORKDIR / "output" / "tableau_ready"
PROFILE_DIR = WORKDIR / "output" / "profiles"


@dataclass
class Profile:
    file: str
    rows: int
    columns: list[str]
    null_counts: dict[str, int]
    notes: list[str]


def _read_csv(path: Path) -> pd.DataFrame:
    # Try UTF-8-SIG first (common for Excel-exported CSVs).
    # Fall back to UTF-8 if needed.
    try:
        return pd.read_csv(path, encoding="utf-8-sig")
    except UnicodeDecodeError:
        return pd.read_csv(path, encoding="utf-8")


def _coerce_nulls(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for col in df.columns:
        if df[col].dtype == object:
            df[col] = df[col].replace({"null": pd.NA, "NULL": pd.NA, "": pd.NA})
    return df


def _normalize_str(series: pd.Series) -> pd.Series:
    # Trim, collapse internal whitespace.
    s = series.astype("string")
    s = s.str.strip()
    s = s.str.replace(r"\s+", " ", regex=True)
    return s


def _parse_local_dt(date_series: pd.Series, time_series: pd.Series) -> pd.Series:
    """Parse date+time that include '+08:00' suffix into tz-aware datetime.

    Example inputs:
      date: '2025-10-20+08:00'
      time: '01:00:00+08:00'
    """
    date_clean = _normalize_str(date_series).str.replace("+08:00", "", regex=False)
    time_clean = _normalize_str(time_series).str.replace("+08:00", "", regex=False)

    # Some rows may have time without seconds; pandas handles both.
    dt_text = (date_clean.fillna("") + " " + time_clean.fillna("")).str.strip()
    dt = pd.to_datetime(dt_text, errors="coerce")

    # Treat parsed timestamps as Asia/Taipei local time.
    # Keep tz-aware internally; we can output a string for Tableau.
    try:
        dt = dt.dt.tz_localize("Asia/Taipei", nonexistent="shift_forward", ambiguous="NaT")
    except TypeError:
        # If dt already has tz (rare here), convert instead.
        dt = dt.dt.tz_convert("Asia/Taipei")

    return dt


def build_fact_flights_clean(df: pd.DataFrame) -> tuple[pd.DataFrame, Profile]:
    df = _coerce_nulls(df)

    expected = [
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

    # Normalize key text fields
    df["航廈"] = _normalize_str(df.get("航廈"))
    df["方向"] = _normalize_str(df.get("方向"))
    df["航空公司代碼"] = _normalize_str(df.get("航空公司代碼")).str.upper()
    df["航空公司中文"] = _normalize_str(df.get("航空公司中文"))
    df["班次"] = _normalize_str(df.get("班次")).str.replace(" ", "", regex=False)
    df["往來地點"] = _normalize_str(df.get("往來地點")).str.upper()
    df["往來地點英文"] = _normalize_str(df.get("往來地點英文"))
    df["往來地點中文"] = _normalize_str(df.get("往來地點中文"))
    df["備註"] = _normalize_str(df.get("備註"))
    df["機門"] = _normalize_str(df.get("機門"))
    df["行李轉盤"] = _normalize_str(df.get("行李轉盤"))
    df["報到櫃台"] = _normalize_str(df.get("報到櫃台"))
    df["航班動態中文"] = _normalize_str(df.get("航班動態中文"))
    df["航班動態英文"] = _normalize_str(df.get("航班動態英文"))

    # Parse datetimes
    scheduled_dt = _parse_local_dt(df.get("表訂日期"), df.get("表訂時間"))
    estimated_dt = _parse_local_dt(df.get("預計日期"), df.get("預計時間"))

    out = pd.DataFrame(
        {
            "terminal": df["航廈"],
            "direction": df["方向"],
            "airline_code": df["航空公司代碼"],
            "airline_name_zh": df["航空公司中文"],
            "flight_number": df["班次"],
            "gate": df["機門"],
            "scheduled_dt": scheduled_dt,
            "estimated_dt": estimated_dt,
            "airport_code": df["往來地點"],
            "city_en": df["往來地點英文"],
            "city_zh": df["往來地點中文"],
            "note": df["備註"],
            "baggage_carousel": df["行李轉盤"],
            "checkin_counter": df["報到櫃台"],
            "movement_zh": df["航班動態中文"],
            "movement_en": df["航班動態英文"],
        }
    )

    # Derived fields for ops analysis
    out["scheduled_date"] = out["scheduled_dt"].dt.date
    out["scheduled_hour"] = out["scheduled_dt"].dt.hour
    out["month_key"] = out["scheduled_dt"].dt.strftime("%Y%m")

    # Delay in minutes (nullable)
    delay_td = out["estimated_dt"] - out["scheduled_dt"]
    out["delay_minutes"] = (delay_td / pd.Timedelta(minutes=1)).round().astype("Int64")

    # Simple on-time definition: <= 15 minutes
    out["on_time_flag"] = pd.NA
    mask_delay = out["delay_minutes"].notna()
    out.loc[mask_delay, "on_time_flag"] = (out.loc[mask_delay, "delay_minutes"] <= 15).astype("Int64")

    # Human-friendly status buckets for Tableau
    status_map = {
        "準時": "On Time",
        "已到": "Arrived",
        "改時": "Rescheduled",
    }
    out["status_category"] = out["note"].map(status_map).fillna("Other")

    # Stable-ish flight id for dedupe / linking
    out["flight_code"] = out["airline_code"] + out["flight_number"]
    out["flight_id"] = (
        out["flight_code"]
        + "-"
        + out["direction"].fillna("")
        + "-"
        + out["scheduled_dt"].dt.strftime("%Y%m%d%H%M").fillna("")
    )

    # Tableau tends to work best with datetime strings (local time) if you don't want timezone logic.
    out["scheduled_dt_local"] = out["scheduled_dt"].dt.tz_convert("Asia/Taipei").dt.strftime("%Y-%m-%d %H:%M:%S")
    out["estimated_dt_local"] = out["estimated_dt"].dt.tz_convert("Asia/Taipei").dt.strftime("%Y-%m-%d %H:%M:%S")

    # Drop tz-aware columns for CSV portability; keep *_local
    out = out.drop(columns=["scheduled_dt", "estimated_dt"]).rename(
        columns={"scheduled_dt_local": "scheduled_dt", "estimated_dt_local": "estimated_dt"}
    )

    profile = Profile(
        file=str(RAW_FLIGHTS.name),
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


def build_fact_passengers_monthly(df: pd.DataFrame) -> tuple[pd.DataFrame, Profile]:
    df = _coerce_nulls(df)

    expected = ["西元年月", "每月入境人數", "每月出境人數", "每月過境人數", "每月總計"]
    missing = [c for c in expected if c not in df.columns]
    notes: list[str] = []
    if missing:
        notes.append(f"Missing expected columns: {missing}")

    out = pd.DataFrame(
        {
            "month_key": _normalize_str(df.get("西元年月")).str.zfill(6),
            "inbound": pd.to_numeric(df.get("每月入境人數"), errors="coerce"),
            "outbound": pd.to_numeric(df.get("每月出境人數"), errors="coerce"),
            "transit": pd.to_numeric(df.get("每月過境人數"), errors="coerce"),
            "total": pd.to_numeric(df.get("每月總計"), errors="coerce"),
        }
    )

    out["month_start_date"] = pd.to_datetime(out["month_key"] + "01", format="%Y%m%d", errors="coerce").dt.date
    out["total_calc"] = out[["inbound", "outbound", "transit"]].sum(axis=1)
    out["total_matches"] = (out["total"].notna()) & (out["total_calc"].notna()) & (out["total"] == out["total_calc"])

    profile = Profile(
        file=str(RAW_PAX.name),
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


def build_fact_flights_monthly_agg(fact: pd.DataFrame) -> pd.DataFrame:
    # Aggregate to month × direction × terminal.
    # Keep metrics helpful for Tableau joining to passenger totals.
    g = fact.groupby(["month_key", "direction", "terminal"], dropna=False)

    agg = g.agg(
        flights_count=("flight_id", "count"),
        avg_delay_minutes=("delay_minutes", "mean"),
        median_delay_minutes=("delay_minutes", "median"),
        on_time_rate=("on_time_flag", "mean"),
    ).reset_index()

    # Tableau prefers integers for counts and readable floats.
    agg["flights_count"] = agg["flights_count"].astype("int64")

    for col in ["avg_delay_minutes", "median_delay_minutes", "on_time_rate"]:
        agg[col] = pd.to_numeric(agg[col], errors="coerce")

    agg["avg_delay_minutes"] = agg["avg_delay_minutes"].round(2)
    agg["median_delay_minutes"] = agg["median_delay_minutes"].round(2)
    agg["on_time_rate"] = agg["on_time_rate"].round(4)

    return agg


def write_profile(profile: Profile, out_path: Path) -> None:
    out_path.write_text(json.dumps(asdict(profile), ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)

    # 1) Read
    flights_raw = _read_csv(RAW_FLIGHTS)
    pax_raw = _read_csv(RAW_PAX)

    # 2) Transform
    fact_flights, flights_profile = build_fact_flights_clean(flights_raw)
    dim_airline, dim_airport = build_dimensions_from_flights(fact_flights)
    fact_pax, pax_profile = build_fact_passengers_monthly(pax_raw)
    fact_flights_monthly = build_fact_flights_monthly_agg(fact_flights)

    # 3) Export for Tableau
    fact_flights.to_csv(OUT_DIR / "fact_flights_clean.csv", index=False, encoding="utf-8-sig")
    dim_airline.to_csv(OUT_DIR / "dim_airline.csv", index=False, encoding="utf-8-sig")
    dim_airport.to_csv(OUT_DIR / "dim_airport.csv", index=False, encoding="utf-8-sig")
    fact_pax.to_csv(OUT_DIR / "fact_passengers_monthly.csv", index=False, encoding="utf-8-sig")
    fact_flights_monthly.to_csv(OUT_DIR / "fact_flights_monthly_agg.csv", index=False, encoding="utf-8-sig")

    write_profile(flights_profile, PROFILE_DIR / "profile_flights.json")
    write_profile(pax_profile, PROFILE_DIR / "profile_passengers.json")

    # Small console summary
    print("Wrote Tableau-ready tables to:", OUT_DIR)
    print("Wrote profiles to:", PROFILE_DIR)
    print("fact_flights_clean rows:", len(fact_flights))
    print("fact_passengers_monthly rows:", len(fact_pax))
    print("fact_flights_monthly_agg rows:", len(fact_flights_monthly))


if __name__ == "__main__":
    main()
