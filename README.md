# Flight analytics → Tableau-ready pipeline

This project turns Taoyuan airport raw CSVs into Tableau-ready fact/dimension tables and a Tableau showcase workbook.

## Folder layout

- `data/raw/` — input CSVs (not tracked in Git)
- `data/output/tableau_ready/` — Tableau-ready exports from the CLI pipeline
- `data/output/tableau_exports/` — Tableau-ready exports from the notebook showcase
- `data/output/profiles/` — simple JSON profiles of the raw inputs
- `src/` — pipeline code + CLI entrypoint
- `tableau/` — Tableau workbook (to be updated)

## Setup

Create/activate a virtual environment and install requirements:

```powershell
py -3.11 -m venv .venv311
.\.venv311\Scripts\Activate.ps1
pip install -r requirements.txt
pip install ipykernel
```

If you use VS Code notebooks (Jupyter), select the kernel: **flight_analytics (py311)**.

## Run (defaults)

Defaults expect this file to exist locally:

- `data/raw/taoyuan_flight_status.csv`

Run:

```powershell
python -m src.main
```

Outputs:

- `data/output/tableau_ready/fact_flights_clean.csv`
- `data/output/tableau_ready/dim_airline.csv`
- `data/output/tableau_ready/dim_airport.csv`
- `data/output/tableau_ready/fact_flights_monthly_agg.csv`
- `data/output/tableau_ready/fact_flights_clean_starlux.csv`
- `data/output/tableau_ready/fact_flights_monthly_agg_starlux.csv`

Profiles:

- `data/output/profiles/profile_flights.json`

## Notebook workflow (showcase)

The notebook generates a Tableau-focused dataset set for StarLux analysis:

- `data/output/tableau_exports/airline_performance_benchmark.csv`
- `data/output/tableau_exports/starlux_vs_market_kpi.csv`
- `data/output/tableau_exports/delay_distribution_by_airline.csv`

Open the notebook in VS Code and run all cells.

## GitHub notes

- Raw data and generated outputs are excluded from Git for size/privacy.
- Place raw files under `data/raw/` before running.

## Tableau assets

- Workbook: `tableau/starlux vs market.twbx`
- Final dashboard image: **pending** (will be added when ready)

## Run (explicit paths)

```powershell
python -m src.main \
  --flights "path/to/flights.csv" \
  --outdir "data/output/tableau_ready"
```

## Transformation notes (kept consistent with the original script)

- Parses scheduled/estimated date+time fields that include `+08:00` and treats them as **Asia/Taipei** local time.
- Derives: `delay_minutes`, `on_time_flag` (<= 15 minutes), `scheduled_hour`, `scheduled_date`, `month_key`, `flight_id`.
- Writes datetime columns as local-time strings (`YYYY-MM-DD HH:MM:SS`) for Tableau.
- Never crashes if optional fields are missing (`gate`, `baggage_carousel`, `checkin_counter`, `movement_zh`, `movement_en`).
