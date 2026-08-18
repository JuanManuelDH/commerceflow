"""Importación asistida de tarifas de Mercado Libre.

CommerceFlow espera un único libro con dos tablas:
- Envíos desde $33.000.
- Costo por unidad para productos menores a $33.000.

Las tablas pueden estar en pestañas diferentes, tener filas informativas antes del
encabezado y usar símbolos, tildes o separadores de miles en los títulos.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
import re
import sqlite3
import unicodedata

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DATABASE_PATH = DATA_DIR / "priceflow.sqlite3"

EXPECTED_SHIPPING_ROWS = 27
EXPECTED_UNIT_ROWS = 27

SHIPPING_WEIGHT_RANGES = [
    (0.0, 0.3),
    (0.3, 0.5),
    (0.5, 1.0),
    (1.0, 1.5),
    (1.5, 2.0),
    (2.0, 3.0),
    (3.0, 4.0),
    (4.0, 5.0),
    (5.0, 8.0),
    (8.0, 10.0),
    (10.0, 13.0),
    (13.0, 15.0),
    (15.0, 20.0),
    (20.0, 25.0),
    (25.0, 30.0),
    (30.0, 40.0),
    (40.0, 50.0),
    (50.0, 60.0),
    (60.0, 70.0),
    (70.0, 80.0),
    (80.0, 90.0),
    (90.0, 100.0),
    (100.0, 120.0),
    (120.0, 140.0),
    (140.0, 160.0),
    (160.0, 180.0),
    (180.0, 300.0),
]

UNIT_WEIGHT_LABELS = [
    "Hasta 0,3 kg",
    "De 0,3 a 0,5 kg",
    "De 0,5 a 1 kg",
    "De 1 a 1,5 kg",
    "De 1,5 a 2 kg",
    "De 2 a 3 kg",
    "De 3 a 4 kg",
    "De 4 a 5 kg",
    "De 5 a 8 kg",
    "De 8 a 10 kg",
    "De 10 a 13 kg",
    "De 13 a 15 kg",
    "De 15 a 20 kg",
    "De 20 a 25 kg",
    "De 25 a 30 kg",
    "De 30 a 40 kg",
    "De 40 a 50 kg",
    "De 50 a 60 kg",
    "De 60 a 70 kg",
    "De 70 a 80 kg",
    "De 80 a 90 kg",
    "De 90 a 100 kg",
    "De 100 a 120 kg",
    "De 120 a 140 kg",
    "De 140 a 160 kg",
    "De 160 a 180 kg",
    "Más de 180 kg",
]


@dataclass(slots=True, frozen=True)
class ShippingRate:
    min_weight_kg: float
    max_weight_kg: float
    medium_price: float
    high_price: float


@dataclass(slots=True, frozen=True)
class UnitCostRate:
    min_weight_kg: float
    max_weight_kg: float | None
    price_until_15999: float
    price_16000_23999: float
    price_24000_32999: float
    label: str


@dataclass(slots=True)
class RatesImportAnalysis:
    source_path: Path
    shipping_sheet: str | None = None
    unit_sheet: str | None = None
    shipping_rates: list[ShippingRate] = field(default_factory=list)
    unit_rates: list[UnitCostRate] = field(default_factory=list)
    shipping_invalid_rows: int = 0
    unit_invalid_rows: int = 0
    shipping_duplicates: int = 0
    unit_duplicates: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def shipping_count(self) -> int:
        return len(self.shipping_rates)

    @property
    def unit_count(self) -> int:
        return len(self.unit_rates)

    @property
    def is_valid(self) -> bool:
        return not self.errors


@dataclass(slots=True, frozen=True)
class RatesStatus:
    configured: bool
    shipping_count: int
    unit_count: int
    source_file: str
    imported_at: str


@dataclass(slots=True, frozen=True)
class RatesApplyResult:
    shipping_count: int
    unit_count: int
    source_file: str
    imported_at: str


def _connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS shipping_rates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            min_weight_kg REAL NOT NULL,
            max_weight_kg REAL NOT NULL,
            medium_price REAL NOT NULL,
            high_price REAL NOT NULL,
            source_file TEXT NOT NULL DEFAULT '',
            source_sheet TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS unit_cost_rates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            min_weight_kg REAL NOT NULL,
            max_weight_kg REAL,
            price_until_15999 REAL NOT NULL,
            price_16000_23999 REAL NOT NULL,
            price_24000_32999 REAL NOT NULL,
            label TEXT NOT NULL DEFAULT '',
            source_file TEXT NOT NULL DEFAULT '',
            source_sheet TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS app_metadata (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
        """
    )

    # Migraciones suaves para bases creadas por versiones anteriores.
    _ensure_column(connection, "shipping_rates", "source_sheet", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(connection, "unit_cost_rates", "label", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(connection, "unit_cost_rates", "source_file", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(connection, "unit_cost_rates", "source_sheet", "TEXT NOT NULL DEFAULT ''")
    connection.commit()
    _repair_legacy_money_scale(connection)
    return connection


def _ensure_column(
    connection: sqlite3.Connection,
    table: str,
    column: str,
    definition: str,
) -> None:
    columns = {
        row["name"]
        for row in connection.execute(f"PRAGMA table_info({table})").fetchall()
    }
    if column not in columns:
        connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")



def _repair_legacy_money_scale(connection: sqlite3.Connection) -> None:
    """Repara tarifas importadas por v0.9 con punto de miles leído como decimal.

    Ejemplo del error histórico:
    "$ 1.230" se guardaba como 1.23 en vez de 1230.

    La reparación solo se aplica cuando existen las 27 filas de cada tabla y
    todos sus importes son positivos pero menores a 100, algo incompatible con
    los umbrales en pesos argentinos usados por CommerceFlow.
    """

    metadata_key = "marketplace_rates_money_scale_v091"
    metadata = connection.execute(
        "SELECT value FROM app_metadata WHERE key = ?",
        (metadata_key,),
    ).fetchone()

    if metadata is not None:
        return

    shipping_stats = connection.execute(
        """
        SELECT
            COUNT(*) AS total,
            MIN(MIN(medium_price, high_price)) AS minimum_value,
            MAX(MAX(medium_price, high_price)) AS maximum_value
        FROM shipping_rates
        """
    ).fetchone()

    unit_stats = connection.execute(
        """
        SELECT
            COUNT(*) AS total,
            MIN(MIN(price_until_15999, price_16000_23999, price_24000_32999))
                AS minimum_value,
            MAX(MAX(price_until_15999, price_16000_23999, price_24000_32999))
                AS maximum_value
        FROM unit_cost_rates
        """
    ).fetchone()

    shipping_total = int(shipping_stats["total"] or 0)
    unit_total = int(unit_stats["total"] or 0)

    # En una instalación nueva todavía no hay tarifas. No dejamos marcada
    # la migración hasta que existan ambas tablas completas.
    if (
        shipping_total != EXPECTED_SHIPPING_ROWS
        or unit_total != EXPECTED_UNIT_ROWS
    ):
        return

    repaired_shipping = False
    repaired_unit = False

    if (
        float(shipping_stats["minimum_value"] or 0) > 0
        and float(shipping_stats["maximum_value"] or 0) < 100
    ):
        connection.execute(
            """
            UPDATE shipping_rates
            SET
                medium_price = medium_price * 1000,
                high_price = high_price * 1000
            """
        )
        repaired_shipping = True

    if (
        float(unit_stats["minimum_value"] or 0) > 0
        and float(unit_stats["maximum_value"] or 0) < 100
    ):
        connection.execute(
            """
            UPDATE unit_cost_rates
            SET
                price_until_15999 = price_until_15999 * 1000,
                price_16000_23999 = price_16000_23999 * 1000,
                price_24000_32999 = price_24000_32999 * 1000
            """
        )
        repaired_unit = True

    connection.execute(
        """
        INSERT INTO app_metadata (key, value)
        VALUES (?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """,
        (
            metadata_key,
            (
                f"shipping={int(repaired_shipping)};"
                f"unit={int(repaired_unit)}"
            ),
        ),
    )
    connection.commit()

def _normalize_label(value: object) -> str:
    text = str(value or "").strip()
    text = unicodedata.normalize("NFD", text)
    text = "".join(
        character
        for character in text
        if unicodedata.category(character) != "Mn"
    )
    text = text.upper()
    text = re.sub(r"[^A-Z0-9]+", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _parse_number(value: object) -> float:
    if value is None or pd.isna(value):
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)

    text = str(value).strip().upper()
    if not text:
        return 0.0

    text = (
        text.replace("$", "")
        .replace("KG", "")
        .replace("ARS", "")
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


def _parse_money(value: object) -> float:
    """Interpreta moneda argentina sin confundir miles con decimales.

    Casos admitidos:
    1230        -> 1230
    $ 1.230     -> 1230
    $ 1.230,50  -> 1230.50
    1,230.50    -> 1230.50
    """

    if value is None or pd.isna(value):
        return 0.0

    if isinstance(value, (int, float)):
        return float(value)

    text = str(value).strip().upper()
    if not text:
        return 0.0

    text = (
        text.replace("$", "")
        .replace("ARS", "")
        .replace("KG", "")
        .replace("\\u00A0", "")
        .replace(" ", "")
    )

    # Ambos separadores: el último identifica la parte decimal.
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")

    # Solo punto: un grupo final de tres dígitos es separador de miles.
    elif "." in text:
        groups = text.split(".")
        if (
            len(groups) > 1
            and all(group.isdigit() for group in groups)
            and all(len(group) == 3 for group in groups[1:])
        ):
            text = "".join(groups)

    # Solo coma: dos dígitos se consideran centavos; grupos de tres, miles.
    elif "," in text:
        groups = text.split(",")
        if (
            len(groups) > 1
            and all(group.isdigit() for group in groups)
            and all(len(group) == 3 for group in groups[1:])
        ):
            text = "".join(groups)
        else:
            text = text.replace(",", ".")

    try:
        return float(text)
    except ValueError:
        return 0.0


def _find_column(
    columns: list[str],
    candidates: tuple[str, ...],
) -> str | None:
    normalized = {_normalize_label(column): column for column in columns}
    for candidate in candidates:
        match = normalized.get(_normalize_label(candidate))
        if match is not None:
            return match
    return None


def _shipping_mapping(columns: list[object]) -> dict[str, str | None]:
    string_columns = [str(column).strip() for column in columns]
    return {
        "min_weight": _find_column(
            string_columns,
            ("DESDE PESO KG", "PESO DESDE KG", "DESDE KG", "DESDE PESO"),
        ),
        "max_weight": _find_column(
            string_columns,
            ("HASTA PESO KG", "PESO HASTA KG", "HASTA KG", "HASTA PESO"),
        ),
        "medium_price": _find_column(
            string_columns,
            (
                "DE 33000 A 49999",
                "DE 33 000 A 49 999",
                "33000 A 49999",
                "33 000 A 49 999",
            ),
        ),
        "high_price": _find_column(
            string_columns,
            (
                "MAS DE 50000",
                "MAS DE 50 000",
                "DESDE 50000",
                "DESDE 50 000",
                "50 000 O MAS",
            ),
        ),
    }


def _unit_mapping(columns: list[object]) -> dict[str, str | None]:
    string_columns = [str(column).strip() for column in columns]
    return {
        "weight": _find_column(
            string_columns,
            ("PESO", "PESO KG", "TRAMO DE PESO", "RANGO DE PESO"),
        ),
        "low_price": _find_column(
            string_columns,
            ("HASTA 15999", "HASTA 15 999"),
        ),
        "middle_price": _find_column(
            string_columns,
            ("DE 16000 A 23999", "DE 16 000 A 23 999"),
        ),
        "high_price": _find_column(
            string_columns,
            ("DE 24000 A 32999", "DE 24 000 A 32 999"),
        ),
    }


def _mapping_complete(mapping: dict[str, str | None]) -> bool:
    return all(mapping.values())


def _find_header_rows(raw: pd.DataFrame) -> tuple[list[int], list[int]]:
    shipping_rows: list[int] = []
    unit_rows: list[int] = []
    max_rows = min(len(raw), 80)

    for row_index in range(max_rows):
        values = raw.iloc[row_index].tolist()
        if _mapping_complete(_shipping_mapping(values)):
            shipping_rows.append(row_index)
        if _mapping_complete(_unit_mapping(values)):
            unit_rows.append(row_index)

    return shipping_rows, unit_rows


def _load_raw_sheets(path: Path) -> list[tuple[str, pd.DataFrame]]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        raw = pd.read_csv(
            path,
            sep=None,
            engine="python",
            dtype=object,
            header=None,
        )
        return [("CSV", raw)]

    if suffix not in {".xlsx", ".xlsm", ".xls"}:
        raise ValueError("Formato no compatible. Usá XLSX, XLSM, XLS o CSV.")

    workbook = pd.ExcelFile(path)
    sheets: list[tuple[str, pd.DataFrame]] = []
    for sheet_name in workbook.sheet_names:
        try:
            raw = pd.read_excel(
                workbook,
                sheet_name=sheet_name,
                dtype=object,
                header=None,
            )
        except Exception:
            continue
        sheets.append((sheet_name, raw))
    return sheets


def _dataframe_from_header(raw: pd.DataFrame, header_row: int) -> pd.DataFrame:
    headers = [str(value).strip() for value in raw.iloc[header_row].tolist()]
    dataframe = raw.iloc[header_row + 1 :].copy()
    dataframe.columns = headers
    dataframe = dataframe.dropna(how="all")
    return dataframe


def _parse_weight_range(label: object) -> tuple[float, float | None] | None:
    original = str(label or "").strip()
    if not original:
        return None

    normalized = _normalize_label(original)
    numbers = [
        float(number.replace(",", "."))
        for number in re.findall(r"\d+(?:[\.,]\d+)?", original)
    ]

    if normalized.startswith("HASTA") and numbers:
        return 0.0, numbers[0]
    if normalized.startswith("DE") and len(numbers) >= 2:
        return numbers[0], numbers[1]
    if normalized.startswith("MAS DE") and numbers:
        return numbers[0], None
    return None


def _parse_shipping_table(
    dataframe: pd.DataFrame,
) -> tuple[list[ShippingRate], int, int]:
    mapping = _shipping_mapping(list(dataframe.columns))
    if not _mapping_complete(mapping):
        return [], 0, 0

    rates_by_range: dict[tuple[float, float], ShippingRate] = {}
    invalid = 0
    duplicates = 0

    for _, row in dataframe.iterrows():
        minimum = _parse_number(row.get(str(mapping["min_weight"])))
        maximum = _parse_number(row.get(str(mapping["max_weight"])))
        medium = _parse_money(row.get(str(mapping["medium_price"])))
        high = _parse_money(row.get(str(mapping["high_price"])))

        if not any((minimum, maximum, medium, high)):
            continue
        if maximum <= minimum or medium <= 0 or high <= 0:
            invalid += 1
            continue

        key = (round(minimum, 6), round(maximum, 6))
        if key in rates_by_range:
            duplicates += 1
        rates_by_range[key] = ShippingRate(minimum, maximum, medium, high)

    rates = sorted(rates_by_range.values(), key=lambda item: item.min_weight_kg)
    return rates, invalid, duplicates


def _parse_unit_table(
    dataframe: pd.DataFrame,
) -> tuple[list[UnitCostRate], int, int]:
    mapping = _unit_mapping(list(dataframe.columns))
    if not _mapping_complete(mapping):
        return [], 0, 0

    rates_by_range: dict[tuple[float, float | None], UnitCostRate] = {}
    invalid = 0
    duplicates = 0

    for _, row in dataframe.iterrows():
        label = str(row.get(str(mapping["weight"])) or "").strip()
        weight_range = _parse_weight_range(label)
        low = _parse_money(row.get(str(mapping["low_price"])))
        middle = _parse_money(row.get(str(mapping["middle_price"])))
        high = _parse_money(row.get(str(mapping["high_price"])))

        if not label and not any((low, middle, high)):
            continue
        if weight_range is None or min(low, middle, high) <= 0:
            invalid += 1
            continue

        minimum, maximum = weight_range
        key = (round(minimum, 6), None if maximum is None else round(maximum, 6))
        if key in rates_by_range:
            duplicates += 1
        rates_by_range[key] = UnitCostRate(
            minimum,
            maximum,
            low,
            middle,
            high,
            label,
        )

    rates = sorted(rates_by_range.values(), key=lambda item: item.min_weight_kg)
    return rates, invalid, duplicates


def analyze_marketplace_rates_file(path: str | Path) -> RatesImportAnalysis:
    source_path = Path(path)
    if not source_path.exists():
        raise FileNotFoundError(f"No existe el archivo: {source_path}")

    analysis = RatesImportAnalysis(source_path=source_path)

    for sheet_name, raw in _load_raw_sheets(source_path):
        shipping_headers, unit_headers = _find_header_rows(raw)

        if analysis.shipping_sheet is None and shipping_headers:
            dataframe = _dataframe_from_header(raw, shipping_headers[0])
            rates, invalid, duplicates = _parse_shipping_table(dataframe)
            if rates:
                analysis.shipping_sheet = sheet_name
                analysis.shipping_rates = rates
                analysis.shipping_invalid_rows = invalid
                analysis.shipping_duplicates = duplicates

        if analysis.unit_sheet is None and unit_headers:
            dataframe = _dataframe_from_header(raw, unit_headers[0])
            rates, invalid, duplicates = _parse_unit_table(dataframe)
            if rates:
                analysis.unit_sheet = sheet_name
                analysis.unit_rates = rates
                analysis.unit_invalid_rows = invalid
                analysis.unit_duplicates = duplicates

    if analysis.shipping_sheet is None:
        analysis.errors.append(
            "No encontré la tabla de envíos con DESDE PESO, HASTA PESO y las dos bandas de precio."
        )
    if analysis.unit_sheet is None:
        analysis.errors.append(
            "No encontré la tabla de costo por unidad con PESO y las tres bandas menores a $33.000."
        )

    if analysis.shipping_count and analysis.shipping_count != EXPECTED_SHIPPING_ROWS:
        analysis.errors.append(
            f"La tabla de envíos tiene {analysis.shipping_count} tramos; se esperaban {EXPECTED_SHIPPING_ROWS}."
        )
    if analysis.unit_count and analysis.unit_count != EXPECTED_UNIT_ROWS:
        analysis.errors.append(
            f"La tabla de costo por unidad tiene {analysis.unit_count} tramos; se esperaban {EXPECTED_UNIT_ROWS}."
        )

    if analysis.shipping_rates:
        maximum_shipping = max(
            max(rate.medium_price, rate.high_price)
            for rate in analysis.shipping_rates
        )
        if maximum_shipping < 100:
            analysis.errors.append(
                "Los importes de envío parecen estar mil veces por debajo de su escala. "
                "Revisá los separadores de miles."
            )

    if analysis.unit_rates:
        maximum_unit = max(
            max(
                rate.price_until_15999,
                rate.price_16000_23999,
                rate.price_24000_32999,
            )
            for rate in analysis.unit_rates
        )
        if maximum_unit < 100:
            analysis.errors.append(
                "Los costos por unidad parecen estar mil veces por debajo de su escala. "
                "Revisá los separadores de miles."
            )

    if analysis.shipping_invalid_rows:
        analysis.warnings.append(
            f"Se ignoraron {analysis.shipping_invalid_rows} filas inválidas en la tabla de envíos."
        )
    if analysis.unit_invalid_rows:
        analysis.warnings.append(
            f"Se ignoraron {analysis.unit_invalid_rows} filas inválidas en la tabla de costo por unidad."
        )
    if analysis.shipping_duplicates:
        analysis.warnings.append(
            f"Se consolidaron {analysis.shipping_duplicates} tramos duplicados de envío."
        )
    if analysis.unit_duplicates:
        analysis.warnings.append(
            f"Se consolidaron {analysis.unit_duplicates} tramos duplicados de costo por unidad."
        )

    return analysis


def apply_marketplace_rates(analysis: RatesImportAnalysis) -> RatesApplyResult:
    if not analysis.is_valid:
        raise ValueError("No se pueden guardar tarifas con errores de estructura.")

    imported_at = datetime.now(timezone.utc).isoformat()

    with _connect() as connection:
        try:
            connection.execute("BEGIN")
            connection.execute("DELETE FROM shipping_rates")
            connection.execute("DELETE FROM unit_cost_rates")

            connection.executemany(
                """
                INSERT INTO shipping_rates (
                    min_weight_kg,
                    max_weight_kg,
                    medium_price,
                    high_price,
                    source_file,
                    source_sheet,
                    updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        rate.min_weight_kg,
                        rate.max_weight_kg,
                        rate.medium_price,
                        rate.high_price,
                        analysis.source_path.name,
                        analysis.shipping_sheet or "",
                        imported_at,
                    )
                    for rate in analysis.shipping_rates
                ],
            )

            connection.executemany(
                """
                INSERT INTO unit_cost_rates (
                    min_weight_kg,
                    max_weight_kg,
                    price_until_15999,
                    price_16000_23999,
                    price_24000_32999,
                    label,
                    source_file,
                    source_sheet,
                    updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        rate.min_weight_kg,
                        rate.max_weight_kg,
                        rate.price_until_15999,
                        rate.price_16000_23999,
                        rate.price_24000_32999,
                        rate.label,
                        analysis.source_path.name,
                        analysis.unit_sheet or "",
                        imported_at,
                    )
                    for rate in analysis.unit_rates
                ],
            )

            metadata = {
                "marketplace_rates_source_file": analysis.source_path.name,
                "marketplace_rates_imported_at": imported_at,
                "marketplace_rates_shipping_sheet": analysis.shipping_sheet or "",
                "marketplace_rates_unit_sheet": analysis.unit_sheet or "",
            }
            connection.executemany(
                """
                INSERT INTO app_metadata (key, value)
                VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                list(metadata.items()),
            )
            connection.commit()
        except Exception:
            connection.rollback()
            raise

    return RatesApplyResult(
        shipping_count=len(analysis.shipping_rates),
        unit_count=len(analysis.unit_rates),
        source_file=analysis.source_path.name,
        imported_at=imported_at,
    )


def get_rates_status() -> RatesStatus:
    with _connect() as connection:
        shipping_count = int(
            connection.execute("SELECT COUNT(*) AS total FROM shipping_rates").fetchone()["total"]
        )
        unit_count = int(
            connection.execute("SELECT COUNT(*) AS total FROM unit_cost_rates").fetchone()["total"]
        )
        metadata_rows = connection.execute(
            "SELECT key, value FROM app_metadata WHERE key LIKE 'marketplace_rates_%'"
        ).fetchall()

    metadata = {row["key"]: row["value"] for row in metadata_rows}
    source_file = metadata.get("marketplace_rates_source_file", "")
    imported_at = metadata.get("marketplace_rates_imported_at", "")

    return RatesStatus(
        configured=(
            shipping_count == EXPECTED_SHIPPING_ROWS
            and unit_count == EXPECTED_UNIT_ROWS
            and bool(source_file)
        ),
        shipping_count=shipping_count,
        unit_count=unit_count,
        source_file=source_file,
        imported_at=imported_at,
    )


def get_shipping_rate_count() -> int:
    return get_rates_status().shipping_count


def get_unit_cost_rate_count() -> int:
    return get_rates_status().unit_count


def create_rates_template(destination: str | Path) -> Path:
    path = Path(destination)
    if path.suffix.lower() != ".xlsx":
        path = path.with_suffix(".xlsx")

    workbook = Workbook()
    shipping = workbook.active
    shipping.title = "ENVIOS DESDE 33000"
    unit = workbook.create_sheet("COSTO POR UNIDAD")

    header_fill = PatternFill("solid", fgColor="0E4E8A")
    header_font = Font(color="FFFFFF", bold=True)
    light_fill = PatternFill("solid", fgColor="EAF2FA")
    thin = Side(style="thin", color="D8E3EF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    shipping.append([
        "DESDE (PESO KG)",
        "HASTA (PESO KG)",
        "De $33.000 a $49.999",
        "Más de $50.000",
    ])
    for minimum, maximum in SHIPPING_WEIGHT_RANGES:
        shipping.append([minimum, maximum, None, None])

    unit.append([
        "PESO",
        "Hasta $15.999",
        "De $16.000 a $23.999",
        "De $24.000 a $32.999",
    ])
    for label in UNIT_WEIGHT_LABELS:
        unit.append([label, None, None, None])

    for sheet in (shipping, unit):
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = f"A1:D{sheet.max_row}"
        for cell in sheet[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = border
        for row_index in range(2, sheet.max_row + 1):
            if row_index % 2 == 0:
                for cell in sheet[row_index]:
                    cell.fill = light_fill
            for cell in sheet[row_index]:
                cell.border = border
                cell.alignment = Alignment(vertical="center")
        widths = [22, 22, 24, 22]
        for index, width in enumerate(widths, start=1):
            sheet.column_dimensions[get_column_letter(index)].width = width
        sheet.row_dimensions[1].height = 28

    for row_index in range(2, shipping.max_row + 1):
        shipping.cell(row_index, 3).number_format = '$ #,##0.00'
        shipping.cell(row_index, 4).number_format = '$ #,##0.00'
    for row_index in range(2, unit.max_row + 1):
        for column_index in (2, 3, 4):
            unit.cell(row_index, column_index).number_format = '$ #,##0.00'

    workbook.save(path)
    return path
