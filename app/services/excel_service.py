"""Servicios de importación y exportación de Excel."""

from pathlib import Path

import pandas as pd


def read_excel(path: str | Path, sheet_name: str | int = 0) -> pd.DataFrame:
    file_path = Path(path)

    if not file_path.exists():
        raise FileNotFoundError(f"No existe el archivo: {file_path}")

    return pd.read_excel(file_path, sheet_name=sheet_name)
