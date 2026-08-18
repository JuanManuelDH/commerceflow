"""Historial persistente de corridas de CommerceFlow."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

import pandas as pd

from app.core.pricing_engine import (
    PricingItem,
    PricingRun,
    PricingSummary,
)
from app.services.strategy_service import StrategyConfig


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DATABASE_PATH = DATA_DIR / "priceflow.sqlite3"


@dataclass(slots=True, frozen=True)
class HistoryRunSummary:
    run_id: int
    created_at: str
    source_file: str
    source_sheet: str
    calculated_products: int
    applicable_products: int
    review_products: int
    without_logistics: int
    average_net_margin: float
    export_count: int
    last_export_path: str


def _connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS pricing_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            source_file TEXT NOT NULL DEFAULT '',
            source_sheet TEXT NOT NULL DEFAULT '',
            app_version TEXT NOT NULL DEFAULT '',
            strategy_json TEXT NOT NULL,
            summary_json TEXT NOT NULL,
            export_count INTEGER NOT NULL DEFAULT 0,
            last_export_path TEXT NOT NULL DEFAULT '',
            last_exported_at TEXT NOT NULL DEFAULT ''
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS pricing_run_items (
            run_id INTEGER NOT NULL,
            ordinal INTEGER NOT NULL,
            payload_json TEXT NOT NULL,
            PRIMARY KEY (run_id, ordinal),
            FOREIGN KEY (run_id)
                REFERENCES pricing_runs(id)
                ON DELETE CASCADE
        )
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_pricing_runs_created_at
        ON pricing_runs(created_at DESC)
        """
    )
    connection.commit()
    return connection


def save_pricing_run(
    run: PricingRun,
    source_file: str,
    source_sheet: str,
    app_version: str,
) -> int:
    created_at = datetime.now(timezone.utc).isoformat()

    with _connect() as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        cursor = connection.execute(
            """
            INSERT INTO pricing_runs (
                created_at,
                source_file,
                source_sheet,
                app_version,
                strategy_json,
                summary_json
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                created_at,
                source_file,
                source_sheet,
                app_version,
                json.dumps(
                    asdict(run.strategy),
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
                json.dumps(
                    asdict(run.summary),
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
            ),
        )
        run_id = int(cursor.lastrowid)

        connection.executemany(
            """
            INSERT INTO pricing_run_items (
                run_id,
                ordinal,
                payload_json
            )
            VALUES (?, ?, ?)
            """,
            [
                (
                    run_id,
                    ordinal,
                    json.dumps(
                        asdict(item),
                        ensure_ascii=False,
                        separators=(",", ":"),
                    ),
                )
                for ordinal, item in enumerate(run.items)
            ],
        )
        connection.commit()

    run.run_id = run_id
    run.source_file = source_file
    run.source_sheet = source_sheet
    run.created_at = created_at
    return run_id


def list_pricing_runs(
    limit: int = 250,
) -> list[HistoryRunSummary]:
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT
                id,
                created_at,
                source_file,
                source_sheet,
                summary_json,
                export_count,
                last_export_path
            FROM pricing_runs
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    results: list[HistoryRunSummary] = []

    for row in rows:
        summary = json.loads(row["summary_json"])
        results.append(
            HistoryRunSummary(
                run_id=int(row["id"]),
                created_at=str(row["created_at"]),
                source_file=str(row["source_file"] or ""),
                source_sheet=str(row["source_sheet"] or ""),
                calculated_products=int(
                    summary.get("calculated_products", 0)
                ),
                applicable_products=int(
                    summary.get("applicable_products", 0)
                ),
                review_products=int(
                    summary.get("review_products", 0)
                ),
                without_logistics=int(
                    summary.get("without_logistics", 0)
                ),
                average_net_margin=float(
                    summary.get("average_net_margin", 0)
                ),
                export_count=int(row["export_count"] or 0),
                last_export_path=str(
                    row["last_export_path"] or ""
                ),
            )
        )

    return results


def load_pricing_run(run_id: int) -> PricingRun:
    with _connect() as connection:
        metadata = connection.execute(
            """
            SELECT
                id,
                created_at,
                source_file,
                source_sheet,
                strategy_json,
                summary_json
            FROM pricing_runs
            WHERE id = ?
            """,
            (run_id,),
        ).fetchone()

        if metadata is None:
            raise ValueError(
                f"No existe la corrida #{run_id}."
            )

        rows = connection.execute(
            """
            SELECT payload_json
            FROM pricing_run_items
            WHERE run_id = ?
            ORDER BY ordinal
            """,
            (run_id,),
        ).fetchall()

    strategy = StrategyConfig(
        **json.loads(metadata["strategy_json"])
    )
    summary = PricingSummary(
        **json.loads(metadata["summary_json"])
    )
    items = [
        PricingItem(**json.loads(row["payload_json"]))
        for row in rows
    ]
    dataframe = pd.DataFrame(
        [item.as_row() for item in items]
    )

    return PricingRun(
        dataframe=dataframe,
        items=items,
        summary=summary,
        strategy=strategy,
        run_id=int(metadata["id"]),
        source_file=str(metadata["source_file"] or ""),
        source_sheet=str(metadata["source_sheet"] or ""),
        created_at=str(metadata["created_at"]),
    )


def get_latest_pricing_run() -> PricingRun | None:
    with _connect() as connection:
        row = connection.execute(
            """
            SELECT id
            FROM pricing_runs
            ORDER BY id DESC
            LIMIT 1
            """
        ).fetchone()

    if row is None:
        return None

    return load_pricing_run(int(row["id"]))


def register_export(
    run_id: int | None,
    path: str | Path,
) -> None:
    if run_id is None:
        return

    exported_at = datetime.now(timezone.utc).isoformat()

    with _connect() as connection:
        connection.execute(
            """
            UPDATE pricing_runs
            SET
                export_count = export_count + 1,
                last_export_path = ?,
                last_exported_at = ?
            WHERE id = ?
            """,
            (
                str(path),
                exported_at,
                run_id,
            ),
        )
        connection.commit()


def delete_pricing_run(run_id: int) -> None:
    with _connect() as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(
            "DELETE FROM pricing_run_items WHERE run_id = ?",
            (run_id,),
        )
        connection.execute(
            "DELETE FROM pricing_runs WHERE id = ?",
            (run_id,),
        )
        connection.commit()


def get_history_count() -> int:
    with _connect() as connection:
        row = connection.execute(
            "SELECT COUNT(*) AS total FROM pricing_runs"
        ).fetchone()

    return int(row["total"] or 0)
