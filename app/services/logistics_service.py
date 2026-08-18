"""Catálogo logístico asistido de CommerceFlow.

Funciones:
- Detectar hojas y encabezados aunque existan títulos previos.
- Validar unidades, pesos y dimensiones.
- Comparar cambios contra el catálogo local.
- Separar registros limpios, sospechosos y bloqueados.
- Exportar un Excel de revisión.
- Guardar únicamente datos aprobados en SQLite.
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
VOLUMETRIC_FACTOR = 4000.0


@dataclass(slots=True, frozen=True)
class LogisticsRecord:
    pn: str
    brand: str
    height_cm: float
    width_cm: float
    length_cm: float
    physical_weight_kg: float
    source_file: str

    @property
    def has_complete_dimensions(self) -> bool:
        return (
            self.height_cm > 0
            and self.width_cm > 0
            and self.length_cm > 0
        )

    @property
    def volume_cm3(self) -> float:
        if not self.has_complete_dimensions:
            return 0.0
        return self.height_cm * self.width_cm * self.length_cm

    @property
    def volume_liters(self) -> float:
        return self.volume_cm3 / 1000.0

    @property
    def volumetric_weight_kg(self) -> float:
        return self.volume_cm3 / VOLUMETRIC_FACTOR

    @property
    def billable_weight_kg(self) -> float:
        return max(self.physical_weight_kg, self.volumetric_weight_kg)


@dataclass(slots=True, frozen=True)
class LogisticsIssue:
    pn: str
    severity: str
    code: str
    message: str
    status: str
    record: LogisticsRecord | None

    @property
    def is_blocking(self) -> bool:
        return self.severity == "ERROR"

    @property
    def is_warning(self) -> bool:
        return self.severity == "ALERTA"


@dataclass(slots=True)
class LogisticsImportAnalysis:
    source_path: Path
    source_sheet: str
    records: dict[str, LogisticsRecord]
    existing_records: dict[str, LogisticsRecord]
    new_pns: list[str]
    changed_pns: list[str]
    unchanged_count: int
    invalid_count: int
    duplicate_count: int
    issues: list[LogisticsIssue] = field(default_factory=list)

    @property
    def valid_count(self) -> int:
        return len(self.records)

    @property
    def warning_pns(self) -> set[str]:
        return {
            issue.pn
            for issue in self.issues
            if issue.is_warning and issue.pn
        }

    @property
    def blocked_pns(self) -> set[str]:
        # Solo incluye PN que llegaron a convertirse en registros utilizables.
        # Las filas totalmente inválidas ya se contabilizan en invalid_count.
        return {
            issue.pn
            for issue in self.issues
            if (
                issue.is_blocking
                and issue.pn
                and issue.pn in self.records
            )
        }

    @property
    def warning_count(self) -> int:
        return len(self.warning_pns)

    @property
    def blocked_count(self) -> int:
        return len(self.blocked_pns) + self.invalid_count

    @property
    def clean_pns(self) -> set[str]:
        return set(self.records) - self.warning_pns - self.blocked_pns

    @property
    def clean_count(self) -> int:
        return len(self.clean_pns)


@dataclass(slots=True, frozen=True)
class LogisticsApplyResult:
    inserted: int
    updated: int
    preserved: int
    skipped_warnings: int
    blocked: int
    invalid: int
    duplicates: int
    total_catalog: int


def _connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS logistics_catalog (
            pn TEXT PRIMARY KEY,
            brand TEXT NOT NULL DEFAULT '',
            height_cm REAL NOT NULL DEFAULT 0,
            width_cm REAL NOT NULL DEFAULT 0,
            length_cm REAL NOT NULL DEFAULT 0,
            physical_weight_kg REAL NOT NULL DEFAULT 0,
            source_file TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL
        )
        """
    )
    connection.commit()
    return connection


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
    if value is None or pd.isna(value):
        return 0.0

    if isinstance(value, (int, float)):
        return float(value)

    text = str(value).strip().upper()
    if not text:
        return 0.0

    text = (
        text.replace("$", "")
        .replace("%", "")
        .replace("KGS", "")
        .replace("KG", "")
        .replace("CMS", "")
        .replace("CM", "")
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


def _clean_pn(value: object) -> str:
    if value is None or pd.isna(value):
        return ""

    text = str(value).strip().upper()
    text = re.sub(r"\s+", "", text)

    if text.endswith(".0") and text[:-2].isdigit():
        text = text[:-2]

    return text


def _header_mapping(columns: list[object]) -> dict[str, str | None]:
    candidate_names = {
        "pn": (
            "CODIGO",
            "CÓDIGO",
            "NRO DE PIEZA",
            "NUMERO DE PIEZA",
            "PN",
            "SKU",
        ),
        "brand": ("MARCA", "BRAND"),
        "height": ("ALTURA", "ALTO", "HEIGHT"),
        "width": ("ANCHO", "WIDTH"),
        "length": ("LARGO", "LONGITUD", "LENGTH"),
        "weight": (
            "PESO FISICO KG",
            "PESO FÍSICO KG",
            "PESO FISICO",
            "PESO",
            "WEIGHT",
        ),
    }

    string_columns = [str(column).strip() for column in columns]

    return {
        key: _find_column(string_columns, candidates)
        for key, candidates in candidate_names.items()
    }


def _is_valid_header(mapping: dict[str, str | None]) -> bool:
    return (
        mapping["pn"] is not None
        and (
            mapping["weight"] is not None
            or all(
                mapping[key] is not None
                for key in ("height", "width", "length")
            )
        )
    )


def _find_header_row(preview: pd.DataFrame) -> int | None:
    best_row: int | None = None
    best_score = -1

    max_rows = min(len(preview), 40)

    for row_index in range(max_rows):
        mapping = _header_mapping(preview.iloc[row_index].tolist())

        if not _is_valid_header(mapping):
            continue

        score = sum(value is not None for value in mapping.values())

        if score > best_score:
            best_row = row_index
            best_score = score

    return best_row


def _load_candidate_sheets(path: Path) -> list[tuple[str, pd.DataFrame]]:
    suffix = path.suffix.lower()
    candidates: list[tuple[str, pd.DataFrame]] = []

    if suffix == ".csv":
        preview = pd.read_csv(
            path,
            sep=None,
            engine="python",
            dtype=object,
            header=None,
            nrows=40,
        )
        header_row = _find_header_row(preview)

        if header_row is None:
            return []

        dataframe = pd.read_csv(
            path,
            sep=None,
            engine="python",
            dtype=object,
            header=header_row,
        )
        return [("CSV", dataframe)]

    if suffix not in {".xlsx", ".xlsm", ".xls"}:
        raise ValueError(
            "Formato no compatible. Usá XLSX, XLSM, XLS o CSV."
        )

    workbook = pd.ExcelFile(path)

    for sheet_name in workbook.sheet_names:
        try:
            preview = pd.read_excel(
                workbook,
                sheet_name=sheet_name,
                dtype=object,
                header=None,
                nrows=40,
            )
        except Exception:
            continue

        header_row = _find_header_row(preview)

        if header_row is None:
            continue

        try:
            dataframe = pd.read_excel(
                workbook,
                sheet_name=sheet_name,
                dtype=object,
                header=header_row,
            )
        except Exception:
            continue

        candidates.append((sheet_name, dataframe))

    return candidates


def _detect_catalog_sheet(
    path: Path,
) -> tuple[str, pd.DataFrame, dict[str, str | None]]:
    best_match = None
    best_score = -1

    for sheet_name, dataframe in _load_candidate_sheets(path):
        dataframe = dataframe.copy()
        dataframe.columns = [str(column).strip() for column in dataframe.columns]
        mapping = _header_mapping(list(dataframe.columns))

        if not _is_valid_header(mapping):
            continue

        score = sum(value is not None for value in mapping.values())

        if score > best_score:
            best_match = (sheet_name, dataframe, mapping)
            best_score = score

    if best_match is None:
        raise ValueError(
            "No encontré una hoja con código de pieza y datos de peso o dimensiones."
        )

    return best_match


def get_catalog_count() -> int:
    with _connect() as connection:
        row = connection.execute(
            "SELECT COUNT(*) AS total FROM logistics_catalog"
        ).fetchone()

    return int(row["total"])


def get_catalog_preview(limit: int = 25) -> list[sqlite3.Row]:
    with _connect() as connection:
        return connection.execute(
            """
            SELECT
                pn,
                brand,
                height_cm,
                width_cm,
                length_cm,
                physical_weight_kg,
                source_file
            FROM logistics_catalog
            ORDER BY pn
            LIMIT ?
            """,
            (limit,),
        ).fetchall()


def _load_existing_records(
    pns: list[str],
) -> dict[str, LogisticsRecord]:
    if not pns:
        return {}

    placeholders = ",".join("?" for _ in pns)

    with _connect() as connection:
        rows = connection.execute(
            f"""
            SELECT
                pn,
                brand,
                height_cm,
                width_cm,
                length_cm,
                physical_weight_kg,
                source_file
            FROM logistics_catalog
            WHERE pn IN ({placeholders})
            """,
            pns,
        ).fetchall()

    return {
        row["pn"]: LogisticsRecord(
            pn=row["pn"],
            brand=row["brand"],
            height_cm=float(row["height_cm"]),
            width_cm=float(row["width_cm"]),
            length_cm=float(row["length_cm"]),
            physical_weight_kg=float(row["physical_weight_kg"]),
            source_file=row["source_file"],
        )
        for row in rows
    }


def _records_are_different(
    current: LogisticsRecord,
    incoming: LogisticsRecord,
) -> bool:
    tolerance = 0.001

    numeric_pairs = (
        (current.height_cm, incoming.height_cm),
        (current.width_cm, incoming.width_cm),
        (current.length_cm, incoming.length_cm),
        (current.physical_weight_kg, incoming.physical_weight_kg),
    )

    return (
        any(abs(left - right) > tolerance for left, right in numeric_pairs)
        or current.brand.strip().upper() != incoming.brand.strip().upper()
    )


def _relative_change(old: float, new: float) -> float:
    if old <= 0:
        return 0.0 if new <= 0 else float("inf")
    return abs(new - old) / old


def _analyze_record(
    record: LogisticsRecord,
    current: LogisticsRecord | None,
    status: str,
) -> list[LogisticsIssue]:
    issues: list[LogisticsIssue] = []
    dimensions = (
        record.height_cm,
        record.width_cm,
        record.length_cm,
    )
    positive_dimensions = sum(value > 0 for value in dimensions)

    if record.physical_weight_kg < 0 or any(value < 0 for value in dimensions):
        issues.append(
            LogisticsIssue(
                record.pn,
                "ERROR",
                "NEGATIVE_VALUE",
                "El peso o alguna dimensión tiene un valor negativo.",
                status,
                record,
            )
        )
        return issues

    if record.physical_weight_kg > 300:
        issues.append(
            LogisticsIssue(
                record.pn,
                "ERROR",
                "WEIGHT_OVER_LIMIT",
                "El peso físico supera 300 kg y queda fuera de la tabla tarifaria.",
                status,
                record,
            )
        )

    if any(value > 500 for value in dimensions):
        issues.append(
            LogisticsIssue(
                record.pn,
                "ERROR",
                "DIMENSION_OVER_LIMIT",
                "Alguna dimensión supera 500 cm. Revisá la unidad cargada.",
                status,
                record,
            )
        )

    if positive_dimensions in (1, 2):
        issues.append(
            LogisticsIssue(
                record.pn,
                "ALERTA",
                "PARTIAL_DIMENSIONS",
                "Las dimensiones están incompletas; no se puede calcular correctamente el peso volumétrico.",
                status,
                record,
            )
        )

    if record.has_complete_dimensions:
        max_dimension = max(dimensions)
        volume_liters = record.volume_liters
        volumetric = record.volumetric_weight_kg

        if (
            max_dimension >= 300
            and all(0 < value / 10 <= 300 for value in dimensions)
        ):
            issues.append(
                LogisticsIssue(
                    record.pn,
                    "ALERTA",
                    "POSSIBLE_MM_AS_CM",
                    "Las dimensiones parecen estar expresadas en milímetros pero fueron leídas como centímetros.",
                    status,
                    record,
                )
            )

        if record.physical_weight_kg > 0 and volume_liters > 0:
            density = record.physical_weight_kg / volume_liters

            if density > 30:
                issues.append(
                    LogisticsIssue(
                        record.pn,
                        "ERROR",
                        "IMPOSSIBLE_DENSITY",
                        "El peso es físicamente incompatible con el volumen declarado.",
                        status,
                        record,
                    )
                )
            elif density > 12:
                issues.append(
                    LogisticsIssue(
                        record.pn,
                        "ALERTA",
                        "EXTREME_DENSITY",
                        "El producto es extremadamente pesado para el volumen declarado.",
                        status,
                        record,
                    )
                )

            if volume_liters <= 0.5 and record.physical_weight_kg >= 5:
                issues.append(
                    LogisticsIssue(
                        record.pn,
                        "ALERTA",
                        "SMALL_HEAVY_ITEM",
                        "Producto muy pequeño con un peso físico elevado. Posible error de unidad.",
                        status,
                        record,
                    )
                )
            elif volume_liters <= 5 and record.physical_weight_kg >= 15:
                issues.append(
                    LogisticsIssue(
                        record.pn,
                        "ALERTA",
                        "COMPACT_HEAVY_ITEM",
                        "Producto compacto con peso físico muy alto. Requiere revisión.",
                        status,
                        record,
                    )
                )

            if volumetric > 0:
                physical_to_volumetric = record.physical_weight_kg / volumetric
                volumetric_to_physical = volumetric / record.physical_weight_kg

                if (
                    physical_to_volumetric > 30
                    and record.physical_weight_kg >= 5
                ):
                    issues.append(
                        LogisticsIssue(
                            record.pn,
                            "ALERTA",
                            "PHYSICAL_VOLUMETRIC_GAP",
                            "El peso físico es más de 30 veces el peso volumétrico.",
                            status,
                            record,
                        )
                    )

                if (
                    volumetric_to_physical > 100
                    and record.physical_weight_kg <= 0.1
                    and volumetric >= 10
                ):
                    issues.append(
                        LogisticsIssue(
                            record.pn,
                            "ALERTA",
                            "VERY_LIGHT_LARGE_ITEM",
                            "El volumen es muy grande frente al peso físico informado.",
                            status,
                            record,
                        )
                    )

    if current is not None:
        weight_change = _relative_change(
            current.physical_weight_kg,
            record.physical_weight_kg,
        )

        if (
            weight_change > 2
            and abs(record.physical_weight_kg - current.physical_weight_kg) >= 1
        ):
            issues.append(
                LogisticsIssue(
                    record.pn,
                    "ALERTA",
                    "LARGE_WEIGHT_CHANGE",
                    "El peso cambia más de 200% respecto del dato guardado.",
                    status,
                    record,
                )
            )

        current_dimensions = (
            current.height_cm,
            current.width_cm,
            current.length_cm,
        )
        dimension_changes = [
            _relative_change(old, new)
            for old, new in zip(current_dimensions, dimensions)
            if old > 0 and new > 0
        ]

        if (
            dimension_changes
            and max(dimension_changes) > 2
            and any(
                abs(new - old) >= 5
                for old, new in zip(current_dimensions, dimensions)
            )
        ):
            issues.append(
                LogisticsIssue(
                    record.pn,
                    "ALERTA",
                    "LARGE_DIMENSION_CHANGE",
                    "Alguna dimensión cambia más de 200% respecto del dato guardado.",
                    status,
                    record,
                )
            )

    # Evitar mensajes duplicados de la misma clase para un mismo PN.
    unique: dict[str, LogisticsIssue] = {}
    for issue in issues:
        unique.setdefault(issue.code, issue)

    return list(unique.values())


def analyze_logistics_file(
    path: str | Path,
) -> LogisticsImportAnalysis:
    source_path = Path(path)

    if not source_path.exists():
        raise FileNotFoundError(f"No existe el archivo: {source_path}")

    sheet_name, dataframe, mapping = _detect_catalog_sheet(source_path)

    pn_column = str(mapping["pn"])
    brand_column = str(mapping["brand"]) if mapping["brand"] else None
    height_column = str(mapping["height"]) if mapping["height"] else None
    width_column = str(mapping["width"]) if mapping["width"] else None
    length_column = str(mapping["length"]) if mapping["length"] else None
    weight_column = str(mapping["weight"]) if mapping["weight"] else None

    records: dict[str, LogisticsRecord] = {}
    duplicate_records: dict[str, LogisticsRecord] = {}
    invalid_count = 0
    duplicate_count = 0
    issues: list[LogisticsIssue] = []

    for _, row in dataframe.iterrows():
        pn = _clean_pn(row.get(pn_column))

        if not pn:
            invalid_count += 1
            continue

        record = LogisticsRecord(
            pn=pn,
            brand=(
                str(row.get(brand_column) or "").strip()
                if brand_column
                else ""
            ),
            height_cm=(
                _parse_number(row.get(height_column))
                if height_column
                else 0.0
            ),
            width_cm=(
                _parse_number(row.get(width_column))
                if width_column
                else 0.0
            ),
            length_cm=(
                _parse_number(row.get(length_column))
                if length_column
                else 0.0
            ),
            physical_weight_kg=(
                _parse_number(row.get(weight_column))
                if weight_column
                else 0.0
            ),
            source_file=source_path.name,
        )

        has_weight = record.physical_weight_kg > 0
        has_dimensions = record.has_complete_dimensions

        if not has_weight and not has_dimensions:
            invalid_count += 1
            issues.append(
                LogisticsIssue(
                    pn,
                    "ERROR",
                    "NO_LOGISTICS_DATA",
                    "No tiene peso físico ni las tres dimensiones completas.",
                    "NUEVO",
                    record,
                )
            )
            continue

        if pn in records:
            duplicate_count += 1
            previous = records[pn]
            duplicate_records[pn] = previous

            if _records_are_different(previous, record):
                issues.append(
                    LogisticsIssue(
                        pn,
                        "ALERTA",
                        "CONFLICTING_DUPLICATE",
                        "El archivo contiene el mismo PN con pesos o dimensiones diferentes; se tomará la última fila.",
                        "DUPLICADO",
                        record,
                    )
                )

        records[pn] = record

    existing = _load_existing_records(list(records))

    new_pns: list[str] = []
    changed_pns: list[str] = []
    unchanged_count = 0

    for pn, incoming in records.items():
        current = existing.get(pn)

        if current is None:
            new_pns.append(pn)
            status = "NUEVO"
        elif _records_are_different(current, incoming):
            changed_pns.append(pn)
            status = "MODIFICADO"
        else:
            unchanged_count += 1
            status = "SIN CAMBIOS"

        issues.extend(
            _analyze_record(
                incoming,
                current,
                status,
            )
        )

    return LogisticsImportAnalysis(
        source_path=source_path,
        source_sheet=sheet_name,
        records=records,
        existing_records=existing,
        new_pns=new_pns,
        changed_pns=changed_pns,
        unchanged_count=unchanged_count,
        invalid_count=invalid_count,
        duplicate_count=duplicate_count,
        issues=issues,
    )


def apply_logistics_import(
    analysis: LogisticsImportAnalysis,
    update_existing: bool,
    include_warnings: bool = False,
) -> LogisticsApplyResult:
    now = datetime.now(timezone.utc).isoformat()

    inserted = 0
    updated = 0
    preserved = 0
    skipped_warnings = 0

    new_set = set(analysis.new_pns)
    changed_set = set(analysis.changed_pns)
    warning_set = analysis.warning_pns
    blocked_set = analysis.blocked_pns

    with _connect() as connection:
        for pn, record in analysis.records.items():
            if pn in blocked_set:
                continue

            if pn in warning_set and not include_warnings:
                skipped_warnings += 1
                continue

            if pn in new_set:
                connection.execute(
                    """
                    INSERT INTO logistics_catalog (
                        pn,
                        brand,
                        height_cm,
                        width_cm,
                        length_cm,
                        physical_weight_kg,
                        source_file,
                        updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        record.pn,
                        record.brand,
                        record.height_cm,
                        record.width_cm,
                        record.length_cm,
                        record.physical_weight_kg,
                        record.source_file,
                        now,
                    ),
                )
                inserted += 1
                continue

            if pn in changed_set and update_existing:
                connection.execute(
                    """
                    UPDATE logistics_catalog
                    SET
                        brand = ?,
                        height_cm = ?,
                        width_cm = ?,
                        length_cm = ?,
                        physical_weight_kg = ?,
                        source_file = ?,
                        updated_at = ?
                    WHERE pn = ?
                    """,
                    (
                        record.brand,
                        record.height_cm,
                        record.width_cm,
                        record.length_cm,
                        record.physical_weight_kg,
                        record.source_file,
                        now,
                        record.pn,
                    ),
                )
                updated += 1
            elif pn in changed_set:
                preserved += 1

        connection.commit()

    return LogisticsApplyResult(
        inserted=inserted,
        updated=updated,
        preserved=preserved,
        skipped_warnings=skipped_warnings,
        blocked=len(blocked_set),
        invalid=analysis.invalid_count,
        duplicates=analysis.duplicate_count,
        total_catalog=get_catalog_count(),
    )


def create_logistics_template(destination: str | Path) -> Path:
    path = Path(destination)

    if path.suffix.lower() != ".xlsx":
        path = path.with_suffix(".xlsx")

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "CATALOGO LOGISTICO"

    headers = [
        "CODIGO",
        "MARCA",
        "ALTURA",
        "ANCHO",
        "LARGO",
        "PESO FISICO (KG)",
    ]
    sheet.append(headers)
    sheet.append(["94759617", "GM", 6, 21, 23, 0.70])
    sheet.append(["93326521", "GM", 4, 4, 4, 0.04])

    guide = workbook.create_sheet("INSTRUCCIONES")
    guide_rows = [
        ["CAMPO", "REQUISITO"],
        ["CODIGO", "Obligatorio. Un PN por fila."],
        ["MARCA", "Opcional."],
        ["ALTURA / ANCHO / LARGO", "Centímetros. Completá las tres dimensiones."],
        ["PESO FISICO (KG)", "Kilogramos. Usá 0,25 para 250 gramos."],
        ["IMPORTANTE", "No uses milímetros ni gramos sin convertir."],
    ]
    for row in guide_rows:
        guide.append(row)

    header_fill = PatternFill("solid", fgColor="0E4E8A")
    header_font = Font(color="FFFFFF", bold=True)
    light_fill = PatternFill("solid", fgColor="EAF2FA")
    thin = Side(style="thin", color="D8E3EF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for target in (sheet, guide):
        target.freeze_panes = "A2"
        for cell in target[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = border

        for row_index in range(2, target.max_row + 1):
            if row_index % 2 == 0:
                for cell in target[row_index]:
                    cell.fill = light_fill
            for cell in target[row_index]:
                cell.border = border
                cell.alignment = Alignment(vertical="center")

    widths = [18, 18, 14, 14, 14, 22]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width

    guide.column_dimensions["A"].width = 28
    guide.column_dimensions["B"].width = 70

    workbook.save(path)
    return path


def export_logistics_review(
    analysis: LogisticsImportAnalysis,
    destination: str | Path,
) -> Path:
    path = Path(destination)

    if path.suffix.lower() != ".xlsx":
        path = path.with_suffix(".xlsx")

    workbook = Workbook()
    summary = workbook.active
    summary.title = "RESUMEN"

    summary_rows = [
        ["CONCEPTO", "CANTIDAD"],
        ["Registros válidos leídos", analysis.valid_count],
        ["Registros limpios", analysis.clean_count],
        ["PN con alertas", analysis.warning_count],
        ["PN bloqueados", len(analysis.blocked_pns)],
        ["Filas inválidas", analysis.invalid_count],
        ["PN nuevos", len(analysis.new_pns)],
        ["PN existentes modificados", len(analysis.changed_pns)],
        ["Duplicados", analysis.duplicate_count],
        ["Archivo", analysis.source_path.name],
        ["Hoja", analysis.source_sheet],
    ]

    for row in summary_rows:
        summary.append(row)

    review = workbook.create_sheet("REVISION")
    review_headers = [
        "SEVERIDAD",
        "ESTADO",
        "CODIGO",
        "MARCA",
        "ALTURA CM",
        "ANCHO CM",
        "LARGO CM",
        "PESO FISICO KG",
        "PESO VOLUMETRICO KG",
        "PESO FACTURABLE KG",
        "CODIGO ALERTA",
        "MOTIVO",
        "ARCHIVO",
    ]
    review.append(review_headers)

    severity_order = {"ERROR": 0, "ALERTA": 1}
    sorted_issues = sorted(
        analysis.issues,
        key=lambda issue: (
            severity_order.get(issue.severity, 9),
            issue.pn,
            issue.code,
        ),
    )

    for issue in sorted_issues:
        record = issue.record
        review.append([
            issue.severity,
            issue.status,
            issue.pn,
            record.brand if record else "",
            record.height_cm if record else "",
            record.width_cm if record else "",
            record.length_cm if record else "",
            record.physical_weight_kg if record else "",
            record.volumetric_weight_kg if record else "",
            record.billable_weight_kg if record else "",
            issue.code,
            issue.message,
            record.source_file if record else analysis.source_path.name,
        ])

    clean = workbook.create_sheet("LIMPIOS")
    clean_headers = [
        "CODIGO",
        "MARCA",
        "ALTURA",
        "ANCHO",
        "LARGO",
        "PESO FISICO KG",
        "PESO VOLUMETRICO KG",
        "ESTADO",
    ]
    clean.append(clean_headers)

    new_set = set(analysis.new_pns)
    changed_set = set(analysis.changed_pns)

    for pn in sorted(analysis.clean_pns):
        record = analysis.records[pn]
        if pn in new_set:
            status = "NUEVO"
        elif pn in changed_set:
            status = "MODIFICADO"
        else:
            status = "SIN CAMBIOS"

        clean.append([
            record.pn,
            record.brand,
            record.height_cm,
            record.width_cm,
            record.length_cm,
            record.physical_weight_kg,
            record.volumetric_weight_kg,
            status,
        ])

    header_fill = PatternFill("solid", fgColor="0E4E8A")
    header_font = Font(color="FFFFFF", bold=True)
    warning_fill = PatternFill("solid", fgColor="FFF4CE")
    error_fill = PatternFill("solid", fgColor="FDE7E9")
    light_fill = PatternFill("solid", fgColor="F5F8FC")
    thin = Side(style="thin", color="D8E3EF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for sheet in workbook.worksheets:
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions

        for cell in sheet[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = border

    # La hoja de revisión suele ser relativamente pequeña: se colorea por severidad.
    for row in review.iter_rows(
        min_row=2,
        max_row=review.max_row,
        min_col=1,
        max_col=len(review_headers),
    ):
        severity = str(row[0].value or "")
        fill = error_fill if severity == "ERROR" else warning_fill

        for cell in row:
            cell.fill = fill
            cell.border = border
            cell.alignment = Alignment(vertical="top", wrap_text=True)

    # En resumen se aplican bordes simples.
    for row in summary.iter_rows(
        min_row=2,
        max_row=summary.max_row,
        min_col=1,
        max_col=2,
    ):
        for cell in row:
            cell.border = border
            cell.alignment = Alignment(vertical="top", wrap_text=True)

    # La hoja LIMPIOS puede tener decenas de miles de filas. Para mantener
    # la exportación rápida, solo se formatea el encabezado y las columnas.

    review_widths = [12, 15, 18, 16, 13, 13, 13, 18, 22, 20, 25, 65, 32]
    for index, width in enumerate(review_widths, start=1):
        review.column_dimensions[get_column_letter(index)].width = width

    clean_widths = [18, 16, 12, 12, 12, 18, 22, 16]
    for index, width in enumerate(clean_widths, start=1):
        clean.column_dimensions[get_column_letter(index)].width = width

    summary.column_dimensions["A"].width = 34
    summary.column_dimensions["B"].width = 45

    workbook.save(path)
    return path
