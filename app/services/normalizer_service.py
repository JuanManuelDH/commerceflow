"""Importación y normalización del stock crudo de CommerceFlow."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import unicodedata

import pandas as pd


@dataclass(slots=True, frozen=True)
class NormalizationOptions:
    omit_zero_stock: bool = True
    omit_alternatives: bool = False
    include_location: bool = True


@dataclass(slots=True)
class NormalizationResult:
    dataframe: pd.DataFrame
    source_path: Path
    source_sheet: str
    raw_rows: int
    skipped_empty: int
    skipped_zero_stock: int
    skipped_alternatives: int

    @property
    def product_count(self) -> int:
        return int(len(self.dataframe))

    @property
    def total_units(self) -> float:
        values = pd.to_numeric(
            self.dataframe["DISPONIBLE"],
            errors="coerce",
        ).fillna(0)
        return float(values.sum())


def _normalize_label(value: object) -> str:
    text = str(value or "").strip()
    text = unicodedata.normalize("NFD", text)
    text = "".join(
        character
        for character in text
        if unicodedata.category(character) != "Mn"
    )
    text = text.upper()
    text = re.sub(r"[._\-/]+", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _find_column(
    columns: list[str],
    candidates: tuple[str, ...],
) -> str | None:
    normalized = {
        _normalize_label(column): column
        for column in columns
    }

    for candidate in candidates:
        match = normalized.get(_normalize_label(candidate))
        if match is not None:
            return match

    return None


def _parse_number(value: object) -> float:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return 0.0

    if isinstance(value, (int, float)):
        return float(value)

    text = str(value).strip()
    if not text:
        return 0.0

    text = (
        text.replace("$", "")
        .replace("%", "")
        .replace(" ", "")
    )

    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")

    try:
        return float(text)
    except ValueError:
        return 0.0


def _split_type_and_pn(value: object) -> tuple[str, str]:
    text = str(value or "").strip().upper()
    text = re.sub(r"\s+", "", text)

    if not text:
        return "NORMAL", ""

    if text.startswith("X/"):
        return "X", text[2:].strip()

    if text.startswith("E/"):
        return "E", text[2:].strip()

    if text.startswith("/"):
        return "NORMAL", text[1:].strip()

    return "NORMAL", text


def _load_candidate_sheets(path: Path) -> list[tuple[str, pd.DataFrame]]:
    suffix = path.suffix.lower()

    if suffix == ".csv":
        dataframe = pd.read_csv(path, sep=None, engine="python", dtype=object)
        return [("CSV", dataframe)]

    if suffix not in {".xlsx", ".xlsm", ".xls"}:
        raise ValueError(
            "Formato no compatible. Usá XLSX, XLSM, XLS o CSV."
        )

    workbook = pd.ExcelFile(path)
    results: list[tuple[str, pd.DataFrame]] = []

    for sheet_name in workbook.sheet_names:
        try:
            dataframe = pd.read_excel(
                workbook,
                sheet_name=sheet_name,
                dtype=object,
            )
        except Exception:
            continue

        results.append((sheet_name, dataframe))

    return results


def _detect_raw_sheet(
    path: Path,
) -> tuple[str, pd.DataFrame, dict[str, str | None]]:
    required_candidates = {
        "pn": ("NRO DE PIEZA", "NUMERO DE PIEZA", "PN", "SKU"),
        "description": ("DESCRIPCION", "PRODUCTO"),
        "cost": ("COSTO",),
        "available": ("DISPONIBLE", "STOCK DISPONIBLE"),
        "location": ("UBICACION", "UBICACIONES"),
    }

    best_match = None
    best_score = -1

    for sheet_name, dataframe in _load_candidate_sheets(path):
        dataframe = dataframe.copy()
        dataframe.columns = [str(column).strip() for column in dataframe.columns]
        columns = list(dataframe.columns)

        mapping = {
            key: _find_column(columns, candidates)
            for key, candidates in required_candidates.items()
        }

        required_found = all(
            mapping[key] is not None
            for key in ("pn", "description", "cost", "available")
        )

        if not required_found:
            continue

        score = sum(value is not None for value in mapping.values())

        if score > best_score:
            best_match = (sheet_name, dataframe, mapping)
            best_score = score

    if best_match is None:
        raise ValueError(
            "No encontré una hoja cruda con NRO. DE PIEZA, DESCRIPCIÓN, COSTO y DISPONIBLE."
        )

    return best_match


def normalize_raw_stock(
    path: str | Path,
    options: NormalizationOptions,
) -> NormalizationResult:
    source_path = Path(path)

    if not source_path.exists():
        raise FileNotFoundError(f"No existe el archivo: {source_path}")

    sheet_name, dataframe, mapping = _detect_raw_sheet(source_path)

    pn_column = str(mapping["pn"])
    description_column = str(mapping["description"])
    cost_column = str(mapping["cost"])
    available_column = str(mapping["available"])
    location_column = (
        str(mapping["location"])
        if mapping["location"] is not None
        else None
    )

    grouped: dict[str, dict[str, object]] = {}
    skipped_empty = 0
    skipped_zero_stock = 0
    skipped_alternatives = 0

    for _, record in dataframe.iterrows():
        raw_pn = record.get(pn_column)

        if pd.isna(raw_pn) or not str(raw_pn).strip():
            skipped_empty += 1
            continue

        item_type, pn = _split_type_and_pn(raw_pn)

        if not pn:
            skipped_empty += 1
            continue

        if options.omit_alternatives and item_type == "X":
            skipped_alternatives += 1
            continue

        available = _parse_number(record.get(available_column))

        if options.omit_zero_stock and available == 0:
            skipped_zero_stock += 1
            continue

        cost = _parse_number(record.get(cost_column))
        description = str(record.get(description_column) or "").strip()

        key = f"X|{pn}" if item_type == "X" else f"ORIGINAL|{pn}"

        if key not in grouped:
            grouped[key] = {
                "pn": pn,
                "description": description,
                "base_cost": 0.0,
                "equalized_cost": 0.0,
                "available": 0.0,
                "has_normal": False,
                "has_equalized": False,
                "is_alternative": item_type == "X",
                "locations": set(),
            }

        grouped_item = grouped[key]

        if not grouped_item["description"] and description:
            grouped_item["description"] = description

        if item_type == "E":
            grouped_item["has_equalized"] = True
            grouped_item["equalized_cost"] = max(
                float(grouped_item["equalized_cost"]),
                cost,
            )
        else:
            grouped_item["has_normal"] = True
            grouped_item["base_cost"] = max(
                float(grouped_item["base_cost"]),
                cost,
            )

        grouped_item["available"] = (
            float(grouped_item["available"]) + available
        )

        if (
            options.include_location
            and location_column is not None
        ):
            location = str(record.get(location_column) or "").strip()
            if location:
                grouped_item["locations"].add(location)

    rows: list[dict[str, object]] = []

    for item in grouped.values():
        if item["is_alternative"]:
            output_type = "X"
        elif item["has_normal"] and item["has_equalized"]:
            output_type = "NORMAL + E"
        elif item["has_equalized"]:
            output_type = "E"
        else:
            output_type = "NORMAL"

        row: dict[str, object] = {
            "TIPO": output_type,
            "NRO. DE PIEZA": item["pn"],
            "DESCRIPCIÓN": item["description"],
            "COSTO BASE": (
                round(float(item["base_cost"]), 2)
                if float(item["base_cost"]) > 0
                else None
            ),
            "COSTO EQUALIZADO": (
                round(float(item["equalized_cost"]), 2)
                if float(item["equalized_cost"]) > 0
                else None
            ),
            "DISPONIBLE": round(float(item["available"]), 2),
        }

        if options.include_location:
            row["UBICACIÓN"] = " | ".join(
                sorted(item["locations"])
            )

        rows.append(row)

    if not rows:
        raise ValueError(
            "No quedaron productos después de aplicar los filtros."
        )

    normalized = pd.DataFrame(rows)
    normalized["_SORT"] = normalized["NRO. DE PIEZA"].astype(str)
    normalized = normalized.sort_values(
        by="_SORT",
        key=lambda series: series.str.pad(30, fillchar="0"),
        kind="stable",
    ).drop(columns=["_SORT"])
    normalized = normalized.reset_index(drop=True)

    return NormalizationResult(
        dataframe=normalized,
        source_path=source_path,
        source_sheet=sheet_name,
        raw_rows=int(len(dataframe)),
        skipped_empty=skipped_empty,
        skipped_zero_stock=skipped_zero_stock,
        skipped_alternatives=skipped_alternatives,
    )
