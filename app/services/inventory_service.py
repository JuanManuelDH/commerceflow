"""Persistencia del último stock normalizado."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

import pandas as pd

from app.services.normalizer_service import NormalizationResult


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DATABASE_PATH = DATA_DIR / "priceflow.sqlite3"


@dataclass(slots=True, frozen=True)
class InventorySnapshotStatus:
    configured: bool
    product_count: int
    total_units: float
    source_file: str
    source_sheet: str
    saved_at: str


def _connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS normalized_stock_snapshot (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            source_path TEXT NOT NULL DEFAULT '',
            source_file TEXT NOT NULL DEFAULT '',
            source_sheet TEXT NOT NULL DEFAULT '',
            raw_rows INTEGER NOT NULL DEFAULT 0,
            skipped_empty INTEGER NOT NULL DEFAULT 0,
            skipped_zero_stock INTEGER NOT NULL DEFAULT 0,
            skipped_alternatives INTEGER NOT NULL DEFAULT 0,
            product_count INTEGER NOT NULL DEFAULT 0,
            total_units REAL NOT NULL DEFAULT 0,
            saved_at TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS normalized_stock_items (
            ordinal INTEGER PRIMARY KEY,
            payload_json TEXT NOT NULL
        )
        """
    )
    connection.commit()
    return connection


def _json_safe(value: object) -> object:
    if value is None:
        return None

    try:
        if pd.isna(value):
            return None
    except Exception:
        pass

    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            pass

    if isinstance(value, (str, int, float, bool)):
        return value

    return str(value)


def save_normalization_result(
    result: NormalizationResult,
) -> InventorySnapshotStatus:
    saved_at = datetime.now(timezone.utc).isoformat()

    payloads: list[tuple[int, str]] = []
    for ordinal, record in enumerate(
        result.dataframe.to_dict(orient="records")
    ):
        safe_record = {
            str(key): _json_safe(value)
            for key, value in record.items()
        }
        payloads.append(
            (
                ordinal,
                json.dumps(
                    safe_record,
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
            )
        )

    with _connect() as connection:
        connection.execute("DELETE FROM normalized_stock_items")
        connection.executemany(
            """
            INSERT INTO normalized_stock_items (
                ordinal,
                payload_json
            )
            VALUES (?, ?)
            """,
            payloads,
        )
        connection.execute(
            """
            INSERT INTO normalized_stock_snapshot (
                id,
                source_path,
                source_file,
                source_sheet,
                raw_rows,
                skipped_empty,
                skipped_zero_stock,
                skipped_alternatives,
                product_count,
                total_units,
                saved_at
            )
            VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                source_path = excluded.source_path,
                source_file = excluded.source_file,
                source_sheet = excluded.source_sheet,
                raw_rows = excluded.raw_rows,
                skipped_empty = excluded.skipped_empty,
                skipped_zero_stock = excluded.skipped_zero_stock,
                skipped_alternatives = excluded.skipped_alternatives,
                product_count = excluded.product_count,
                total_units = excluded.total_units,
                saved_at = excluded.saved_at
            """,
            (
                str(result.source_path),
                result.source_path.name,
                result.source_sheet,
                result.raw_rows,
                result.skipped_empty,
                result.skipped_zero_stock,
                result.skipped_alternatives,
                result.product_count,
                result.total_units,
                saved_at,
            ),
        )
        connection.commit()

    return InventorySnapshotStatus(
        configured=True,
        product_count=result.product_count,
        total_units=result.total_units,
        source_file=result.source_path.name,
        source_sheet=result.source_sheet,
        saved_at=saved_at,
    )


def load_normalization_result() -> NormalizationResult | None:
    with _connect() as connection:
        metadata = connection.execute(
            """
            SELECT
                source_path,
                source_file,
                source_sheet,
                raw_rows,
                skipped_empty,
                skipped_zero_stock,
                skipped_alternatives
            FROM normalized_stock_snapshot
            WHERE id = 1
            """
        ).fetchone()

        if metadata is None:
            return None

        rows = connection.execute(
            """
            SELECT payload_json
            FROM normalized_stock_items
            ORDER BY ordinal
            """
        ).fetchall()

    if not rows:
        return None

    records = [
        json.loads(row["payload_json"])
        for row in rows
    ]
    dataframe = pd.DataFrame(records)

    source_path = Path(
        str(metadata["source_path"] or metadata["source_file"] or "")
    )

    return NormalizationResult(
        dataframe=dataframe,
        source_path=source_path,
        source_sheet=str(metadata["source_sheet"] or ""),
        raw_rows=int(metadata["raw_rows"] or 0),
        skipped_empty=int(metadata["skipped_empty"] or 0),
        skipped_zero_stock=int(metadata["skipped_zero_stock"] or 0),
        skipped_alternatives=int(metadata["skipped_alternatives"] or 0),
    )


def get_inventory_snapshot_status() -> InventorySnapshotStatus:
    with _connect() as connection:
        row = connection.execute(
            """
            SELECT
                product_count,
                total_units,
                source_file,
                source_sheet,
                saved_at
            FROM normalized_stock_snapshot
            WHERE id = 1
            """
        ).fetchone()

    if row is None:
        return InventorySnapshotStatus(
            configured=False,
            product_count=0,
            total_units=0,
            source_file="",
            source_sheet="",
            saved_at="",
        )

    return InventorySnapshotStatus(
        configured=True,
        product_count=int(row["product_count"] or 0),
        total_units=float(row["total_units"] or 0),
        source_file=str(row["source_file"] or ""),
        source_sheet=str(row["source_sheet"] or ""),
        saved_at=str(row["saved_at"] or ""),
    )


def clear_inventory_snapshot() -> None:
    with _connect() as connection:
        connection.execute("DELETE FROM normalized_stock_items")
        connection.execute("DELETE FROM normalized_stock_snapshot")
        connection.commit()
