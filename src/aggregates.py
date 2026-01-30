from __future__ import annotations

import pandas as pd


def build_fact_flights_monthly_agg(fact: pd.DataFrame) -> pd.DataFrame:
    """Aggregate to month × direction × terminal.

    Matches `prepare_tableau.py` exactly: count flights by flight_id and compute mean/median delay + mean on_time_flag.
    """
    g = fact.groupby(["month_key", "direction", "terminal"], dropna=False)

    agg = (
        g.agg(
            flights_count=("flight_id", "count"),
            avg_delay_minutes=("delay_minutes", "mean"),
            median_delay_minutes=("delay_minutes", "median"),
            on_time_rate=("on_time_flag", "mean"),
        )
        .reset_index()
    )

    agg["flights_count"] = agg["flights_count"].astype("int64")

    for col in ["avg_delay_minutes", "median_delay_minutes", "on_time_rate"]:
        agg[col] = pd.to_numeric(agg[col], errors="coerce")

    agg["avg_delay_minutes"] = agg["avg_delay_minutes"].round(2)
    agg["median_delay_minutes"] = agg["median_delay_minutes"].round(2)
    agg["on_time_rate"] = agg["on_time_rate"].round(4)

    return agg
