from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from . import aggregates, config, exports, io, transform_flights, transform_passengers


def _percent_null(series: pd.Series) -> float:
    if len(series) == 0:
        return 0.0
    return float(series.isna().mean()) * 100.0


def _print_data_quality_report(*, fact_flights: pd.DataFrame) -> None:
    print("\nData quality report")
    print("- Rows (fact_flights_clean):", len(fact_flights))

    for field in ["scheduled_dt", "estimated_dt", "delay_minutes"]:
        if field in fact_flights.columns:
            print(f"- % null {field}:", f"{_percent_null(fact_flights[field]):.2f}%")
        else:
            print(f"- % null {field}: N/A (missing column)")

    if "direction" in fact_flights.columns and "on_time_flag" in fact_flights.columns:
        by_dir = (
            fact_flights.groupby("direction", dropna=False)["on_time_flag"]
            .mean()
            .sort_index()
        )
        print("- On-time rate by direction:")
        for direction, rate in by_dir.items():
            rate_txt = "NaN" if pd.isna(rate) else f"{float(rate):.4f}"
            print(f"  - {direction}: {rate_txt}")


def build_pipeline_outputs(flights_path: Path, pax_path: Path) -> tuple[dict[str, pd.DataFrame], dict[str, object]]:
    flights_raw = io.read_csv(flights_path)
    pax_raw = io.read_csv(pax_path)

    fact_flights, flights_profile = transform_flights.build_fact_flights_clean(
        flights_raw, source_file=flights_path.name
    )
    dim_airline, dim_airport = transform_flights.build_dimensions_from_flights(fact_flights)

    fact_pax, pax_profile = transform_passengers.build_fact_passengers_monthly(pax_raw, source_file=pax_path.name)

    fact_flights_monthly = aggregates.build_fact_flights_monthly_agg(fact_flights)

    # StarLux-only tables
    fact_flights_starlux = transform_flights.filter_starlux_flights(fact_flights)
    fact_flights_monthly_starlux = aggregates.build_fact_flights_monthly_agg(fact_flights_starlux)

    tables = {
        "fact_flights_clean": fact_flights,
        "fact_flights_clean_starlux": fact_flights_starlux,
        "dim_airline": dim_airline,
        "dim_airport": dim_airport,
        "fact_passengers_monthly": fact_pax,
        "fact_flights_monthly_agg": fact_flights_monthly,
        "fact_flights_monthly_agg_starlux": fact_flights_monthly_starlux,
    }

    profiles: dict[str, object] = {
        "flights": flights_profile,
        "passengers": pax_profile,
    }

    return tables, profiles


def main(argv: list[str] | None = None) -> None:
    paths = config.get_paths()

    parser = argparse.ArgumentParser(description="Build Tableau-ready exports from Taoyuan airport CSVs")
    parser.add_argument(
        "--flights",
        default=str(paths.data_raw / config.DEFAULT_FLIGHTS_FILENAME),
        help="Path to flights CSV (default: data/raw/...)",
    )
    parser.add_argument(
        "--pax",
        default=str(paths.data_raw / config.DEFAULT_PAX_FILENAME),
        help="Path to passenger monthly CSV (default: data/raw/...)",
    )
    parser.add_argument(
        "--outdir",
        default=str(paths.out_tableau),
        help="Output directory for Tableau-ready CSVs (default: data/output/tableau_ready)",
    )

    args = parser.parse_args(argv)

    flights_path = Path(args.flights)
    pax_path = Path(args.pax)
    outdir = Path(args.outdir)

    outdir.mkdir(parents=True, exist_ok=True)
    paths.out_profiles.mkdir(parents=True, exist_ok=True)

    tables, profiles = build_pipeline_outputs(flights_path, pax_path)

    written = exports.write_many_csv(tables, outdir, config.TABLEAU_FILENAMES)
    exports.write_profile(profiles["flights"], paths.out_profiles / config.PROFILE_FILENAMES["flights"])
    exports.write_profile(profiles["passengers"], paths.out_profiles / config.PROFILE_FILENAMES["passengers"])

    print("Wrote Tableau-ready tables to:", outdir)
    print("Wrote profiles to:", paths.out_profiles)

    # Row counts for each output
    print("\nRow counts")
    for key, df in tables.items():
        print(f"- {config.TABLEAU_FILENAMES[key]}: {len(df)}")

    _print_data_quality_report(fact_flights=tables["fact_flights_clean"])


if __name__ == "__main__":
    main()
