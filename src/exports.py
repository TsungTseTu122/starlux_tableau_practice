from __future__ import annotations

import json
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any, Mapping, cast

import pandas as pd


def write_csv(df: pd.DataFrame, out_path: str | Path) -> None:
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_path, index=False, encoding="utf-8-sig")


def write_profile(profile: Any, out_path: str | Path) -> None:
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if not is_dataclass(profile):
        raise TypeError("profile must be a dataclass instance")
    p.write_text(json.dumps(asdict(cast(Any, profile)), ensure_ascii=False, indent=2), encoding="utf-8")


def write_many_csv(tables: Mapping[str, pd.DataFrame], out_dir: str | Path, filenames: Mapping[str, str]) -> dict[str, Path]:
    out_dir_p = Path(out_dir)
    out_dir_p.mkdir(parents=True, exist_ok=True)

    written: dict[str, Path] = {}
    for key, df in tables.items():
        name = filenames[key]
        path = out_dir_p / name
        write_csv(df, path)
        written[key] = path
    return written
