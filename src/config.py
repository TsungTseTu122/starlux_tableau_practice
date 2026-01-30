from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Paths:
    root: Path
    data_raw: Path
    out_tableau: Path
    out_profiles: Path


def get_paths(project_root: Path | None = None) -> Paths:
    root = project_root or Path(__file__).resolve().parents[1]
    data_raw = root / "data" / "raw"
    out_tableau = root / "data" / "output" / "tableau_ready"
    out_profiles = root / "data" / "output" / "profiles"
    return Paths(root=root, data_raw=data_raw, out_tableau=out_tableau, out_profiles=out_profiles)


# Defaults chosen to match the current workspace raw filenames.
DEFAULT_FLIGHTS_FILENAME = "taoyuan_flight_status.csv.csv"
DEFAULT_PAX_FILENAME = "airport_passenger_stats.csv"


TABLEAU_FILENAMES = {
    "fact_flights_clean": "fact_flights_clean.csv",
    "fact_flights_clean_starlux": "fact_flights_clean_starlux.csv",
    "dim_airline": "dim_airline.csv",
    "dim_airport": "dim_airport.csv",
    "fact_passengers_monthly": "fact_passengers_monthly.csv",
    "fact_flights_monthly_agg": "fact_flights_monthly_agg.csv",
    "fact_flights_monthly_agg_starlux": "fact_flights_monthly_agg_starlux.csv",
}

PROFILE_FILENAMES = {
    "flights": "profile_flights.json",
    "passengers": "profile_passengers.json",
}
