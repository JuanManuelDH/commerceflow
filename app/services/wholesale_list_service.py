"""Generador persistente de listas de precios mayoristas.

Replica la lógica validada del Generador de Listas Pro:
- PVP normal desde COSTO BASE.
- Oferta desde COSTO EQUALIZADO únicamente cuando es menor al PVP normal.
- IVA opcional del 21%.
- Alternativas X opcionales.
- Omisión configurable de filas sin stock o sin precio.
- Vista previa, historial, Excel y PDF.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
from xml.sax.saxutils import escape

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import (
    Alignment,
    Border,
    Font,
    PatternFill,
    Side,
)
from openpyxl.utils import get_column_letter
try:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        Image as RLImage,
        LongTable,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )
    REPORTLAB_AVAILABLE = True
except ImportError:
    colors = None
    TA_CENTER = TA_LEFT = None
    A4 = landscape = None
    ParagraphStyle = getSampleStyleSheet = None
    mm = None
    RLImage = LongTable = Paragraph = None
    SimpleDocTemplate = Spacer = Table = TableStyle = None
    REPORTLAB_AVAILABLE = False

from app.services.normalizer_service import NormalizationResult
from app.services.branding_service import load_branding


IVA_RATE = 21.0
MAX_MARGIN = 500.0
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DATABASE_PATH = DATA_DIR / "priceflow.sqlite3"


@dataclass(slots=True, frozen=True)
class WholesaleListOptions:
    client: str
    validity: str
    margin_pct: float
    include_vat: bool = True
    omit_without_price: bool = True
    omit_without_stock: bool = False
    include_alternatives: bool = True


@dataclass(slots=True, frozen=True)
class WholesaleListItem:
    pn: str
    description: str
    available: float
    item_type: str
    base_cost: float
    equalized_cost: float
    normal_price_without_vat: float | None
    normal_price_with_vat: float | None
    offer_price_without_vat: float | None
    offer_price_with_vat: float | None
    observation: str


@dataclass(slots=True, frozen=True)
class DiscardedEqualizedOffer:
    pn: str
    description: str
    normal_price: float
    equalized_price: float
    difference: float
    difference_pct: float


@dataclass(slots=True, frozen=True)
class WholesaleListSummary:
    source_rows: int
    included: int
    units: float
    with_normal_price: int
    with_offer: int
    discarded_offers: int
    alternatives: int
    without_stock_included: int
    omitted_without_stock: int
    omitted_without_price: int
    omitted_alternatives: int
    minimum_price: float | None
    maximum_price: float | None
    partial_totals: bool


@dataclass(slots=True)
class WholesaleListRun:
    options: WholesaleListOptions
    items: tuple[WholesaleListItem, ...]
    discarded_equalized: tuple[DiscardedEqualizedOffer, ...]
    summary: WholesaleListSummary
    warnings: tuple[str, ...]
    source_file: str
    source_sheet: str
    created_at: str
    list_id: int | None = None
    last_excel_path: str = ""
    last_pdf_path: str = ""


@dataclass(slots=True, frozen=True)
class WholesaleHistoryEntry:
    list_id: int
    created_at: str
    client: str
    validity: str
    margin_pct: float
    included: int
    units: float
    with_offer: int
    source_file: str
    last_excel_path: str
    last_pdf_path: str


def _connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS wholesale_lists (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            source_file TEXT NOT NULL DEFAULT '',
            source_sheet TEXT NOT NULL DEFAULT '',
            client TEXT NOT NULL,
            validity TEXT NOT NULL,
            margin_pct REAL NOT NULL,
            options_json TEXT NOT NULL,
            summary_json TEXT NOT NULL,
            warnings_json TEXT NOT NULL,
            discarded_json TEXT NOT NULL,
            last_excel_path TEXT NOT NULL DEFAULT '',
            last_pdf_path TEXT NOT NULL DEFAULT ''
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS wholesale_list_items (
            list_id INTEGER NOT NULL,
            ordinal INTEGER NOT NULL,
            payload_json TEXT NOT NULL,
            PRIMARY KEY (list_id, ordinal),
            FOREIGN KEY (list_id)
                REFERENCES wholesale_lists(id)
                ON DELETE CASCADE
        )
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_wholesale_lists_created
        ON wholesale_lists(created_at DESC)
        """
    )
    connection.commit()
    return connection


def _clean_text(value: object, maximum: int = 80) -> str:
    text = re.sub(r"\s+", " ", str(value or "").strip())
    return text[:maximum]


def _number(value: object) -> float:
    try:
        parsed = pd.to_numeric(
            pd.Series([value]),
            errors="coerce",
        ).fillna(0).iloc[0]
        return float(parsed)
    except Exception:
        return 0.0


def _round_money(value: float) -> float:
    return round(float(value) + 1e-12, 2)


def _natural_key(text: str) -> tuple[object, ...]:
    return tuple(
        int(part) if part.isdigit() else part.casefold()
        for part in re.split(r"(\d+)", text)
    )


def validate_options(
    options: WholesaleListOptions,
) -> WholesaleListOptions:
    client = _clean_text(options.client)
    validity = _clean_text(options.validity)
    margin = float(options.margin_pct)

    if not client:
        raise ValueError("Ingresá el nombre del cliente.")

    if not validity:
        raise ValueError("Ingresá la vigencia de la lista.")

    if margin < 0 or margin > MAX_MARGIN:
        raise ValueError(
            f"El margen debe estar entre 0 y {MAX_MARGIN:.0f}%."
        )

    return WholesaleListOptions(
        client=client,
        validity=validity,
        margin_pct=margin,
        include_vat=bool(options.include_vat),
        omit_without_price=bool(options.omit_without_price),
        omit_without_stock=bool(options.omit_without_stock),
        include_alternatives=bool(options.include_alternatives),
    )


def _export_pn(pn: str, item_type: str) -> str:
    clean = _clean_text(pn, 120).upper()

    if item_type == "X" and not clean.startswith("X/"):
        return f"X/{clean}"

    return clean


def build_wholesale_list(
    normalization: NormalizationResult,
    options: WholesaleListOptions,
) -> WholesaleListRun:
    options = validate_options(options)

    if normalization is None or normalization.dataframe.empty:
        raise ValueError(
            "No hay stock normalizado para generar la lista."
        )

    factor_margin = 1.0 + options.margin_pct / 100.0
    factor_vat = 1.0 + IVA_RATE / 100.0

    items: list[WholesaleListItem] = []
    discarded: list[DiscardedEqualizedOffer] = []
    price_values: list[float] = []

    with_normal = 0
    with_offer = 0
    alternatives = 0
    no_stock_included = 0
    omitted_no_stock = 0
    omitted_no_price = 0
    omitted_alternatives = 0
    total_units = 0.0

    for _, record in normalization.dataframe.iterrows():
        item_type = _clean_text(
            record.get("TIPO", "NORMAL"),
            40,
        ).upper()
        pn = _clean_text(
            record.get("NRO. DE PIEZA", ""),
            120,
        ).upper()

        if not pn:
            continue

        is_alternative = item_type == "X"

        if is_alternative and not options.include_alternatives:
            omitted_alternatives += 1
            continue

        available = _number(record.get("DISPONIBLE"))

        if options.omit_without_stock and available <= 0:
            omitted_no_stock += 1
            continue

        base_cost = max(0.0, _number(record.get("COSTO BASE")))
        equalized_cost = max(
            0.0,
            _number(record.get("COSTO EQUALIZADO")),
        )
        no_price = base_cost <= 0 and equalized_cost <= 0

        if no_price and options.omit_without_price:
            omitted_no_price += 1
            continue

        normal_without_vat = (
            _round_money(base_cost * factor_margin)
            if base_cost > 0
            else None
        )
        normal_with_vat = (
            _round_money(normal_without_vat * factor_vat)
            if options.include_vat and normal_without_vat is not None
            else None
        )
        calculated_equalized = (
            _round_money(equalized_cost * factor_margin)
            if equalized_cost > 0
            else None
        )

        has_real_offer = (
            calculated_equalized is not None
            and (
                normal_without_vat is None
                or calculated_equalized < normal_without_vat
            )
        )
        offer_without_vat = (
            calculated_equalized
            if has_real_offer
            else None
        )
        offer_with_vat = (
            _round_money(offer_without_vat * factor_vat)
            if options.include_vat and offer_without_vat is not None
            else None
        )

        if (
            calculated_equalized is not None
            and normal_without_vat is not None
            and calculated_equalized >= normal_without_vat
        ):
            difference = _round_money(
                calculated_equalized - normal_without_vat
            )
            difference_pct = (
                difference / normal_without_vat * 100.0
                if normal_without_vat > 0
                else 0.0
            )
            discarded.append(
                DiscardedEqualizedOffer(
                    pn=_export_pn(pn, item_type),
                    description=_clean_text(
                        record.get("DESCRIPCIÓN", ""),
                        500,
                    ),
                    normal_price=normal_without_vat,
                    equalized_price=calculated_equalized,
                    difference=difference,
                    difference_pct=_round_money(difference_pct),
                )
            )

        observations: list[str] = []

        if has_real_offer:
            observations.append("PRECIO OFERTA")
            with_offer += 1

        if is_alternative:
            observations.append("PIEZA ALTERNATIVA")
            alternatives += 1

        if no_price:
            observations.append("SIN PRECIO")

        if normal_without_vat is not None:
            with_normal += 1
            price_values.append(normal_without_vat)

        if available <= 0:
            no_stock_included += 1

        total_units += available

        items.append(
            WholesaleListItem(
                pn=_export_pn(pn, item_type),
                description=_clean_text(
                    record.get("DESCRIPCIÓN", ""),
                    500,
                ),
                available=_round_money(available),
                item_type=item_type,
                base_cost=_round_money(base_cost),
                equalized_cost=_round_money(equalized_cost),
                normal_price_without_vat=normal_without_vat,
                normal_price_with_vat=normal_with_vat,
                offer_price_without_vat=offer_without_vat,
                offer_price_with_vat=offer_with_vat,
                observation=" - ".join(observations),
            )
        )

    if not items:
        raise ValueError(
            "No quedaron productos con las opciones seleccionadas."
        )

    items.sort(key=lambda item: _natural_key(item.pn))
    discarded.sort(key=lambda item: _natural_key(item.pn))

    partial = any(
        value > 0
        for value in (
            omitted_no_stock,
            omitted_no_price,
            omitted_alternatives,
        )
    )

    summary = WholesaleListSummary(
        source_rows=int(len(normalization.dataframe)),
        included=len(items),
        units=_round_money(total_units),
        with_normal_price=with_normal,
        with_offer=with_offer,
        discarded_offers=len(discarded),
        alternatives=alternatives,
        without_stock_included=no_stock_included,
        omitted_without_stock=omitted_no_stock,
        omitted_without_price=omitted_no_price,
        omitted_alternatives=omitted_alternatives,
        minimum_price=min(price_values) if price_values else None,
        maximum_price=max(price_values) if price_values else None,
        partial_totals=partial,
    )

    warnings: list[str] = []

    if omitted_no_price:
        warnings.append(
            f"{omitted_no_price} PN sin precio fueron omitidos."
        )

    if omitted_no_stock:
        warnings.append(
            f"{omitted_no_stock} PN sin stock fueron omitidos."
        )

    if omitted_alternatives:
        warnings.append(
            f"{omitted_alternatives} alternativas X fueron omitidas."
        )

    if no_stock_included:
        warnings.append(
            f"{no_stock_included} PN sin stock permanecen visibles."
        )

    if discarded:
        warnings.append(
            f"{len(discarded)} PN tienen precio equalizado igual o "
            "mayor al normal; no se publicaron como oferta."
        )

    return WholesaleListRun(
        options=options,
        items=tuple(items),
        discarded_equalized=tuple(discarded),
        summary=summary,
        warnings=tuple(warnings),
        source_file=normalization.source_path.name or "Stock guardado",
        source_sheet=normalization.source_sheet,
        created_at=datetime.now(timezone.utc).isoformat(),
    )


def save_wholesale_list(run: WholesaleListRun) -> int:
    with _connect() as connection:
        cursor = connection.execute(
            """
            INSERT INTO wholesale_lists (
                created_at,
                source_file,
                source_sheet,
                client,
                validity,
                margin_pct,
                options_json,
                summary_json,
                warnings_json,
                discarded_json,
                last_excel_path,
                last_pdf_path
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run.created_at,
                run.source_file,
                run.source_sheet,
                run.options.client,
                run.options.validity,
                run.options.margin_pct,
                json.dumps(
                    asdict(run.options),
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
                json.dumps(
                    asdict(run.summary),
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
                json.dumps(
                    list(run.warnings),
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
                json.dumps(
                    [asdict(item) for item in run.discarded_equalized],
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
                run.last_excel_path,
                run.last_pdf_path,
            ),
        )
        list_id = int(cursor.lastrowid)

        connection.executemany(
            """
            INSERT INTO wholesale_list_items (
                list_id,
                ordinal,
                payload_json
            )
            VALUES (?, ?, ?)
            """,
            [
                (
                    list_id,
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

    run.list_id = list_id
    return list_id


def list_wholesale_history(
    limit: int = 200,
) -> list[WholesaleHistoryEntry]:
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT
                id,
                created_at,
                client,
                validity,
                margin_pct,
                summary_json,
                source_file,
                last_excel_path,
                last_pdf_path
            FROM wholesale_lists
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    entries: list[WholesaleHistoryEntry] = []

    for row in rows:
        summary = json.loads(row["summary_json"])
        entries.append(
            WholesaleHistoryEntry(
                list_id=int(row["id"]),
                created_at=str(row["created_at"]),
                client=str(row["client"]),
                validity=str(row["validity"]),
                margin_pct=float(row["margin_pct"]),
                included=int(summary.get("included", 0)),
                units=float(summary.get("units", 0)),
                with_offer=int(summary.get("with_offer", 0)),
                source_file=str(row["source_file"] or ""),
                last_excel_path=str(row["last_excel_path"] or ""),
                last_pdf_path=str(row["last_pdf_path"] or ""),
            )
        )

    return entries


def load_wholesale_list(list_id: int) -> WholesaleListRun:
    with _connect() as connection:
        metadata = connection.execute(
            """
            SELECT *
            FROM wholesale_lists
            WHERE id = ?
            """,
            (list_id,),
        ).fetchone()

        if metadata is None:
            raise ValueError(
                f"No existe la lista mayorista #{list_id}."
            )

        rows = connection.execute(
            """
            SELECT payload_json
            FROM wholesale_list_items
            WHERE list_id = ?
            ORDER BY ordinal
            """,
            (list_id,),
        ).fetchall()

    return WholesaleListRun(
        options=WholesaleListOptions(
            **json.loads(metadata["options_json"])
        ),
        items=tuple(
            WholesaleListItem(
                **json.loads(row["payload_json"])
            )
            for row in rows
        ),
        discarded_equalized=tuple(
            DiscardedEqualizedOffer(**item)
            for item in json.loads(metadata["discarded_json"])
        ),
        summary=WholesaleListSummary(
            **json.loads(metadata["summary_json"])
        ),
        warnings=tuple(json.loads(metadata["warnings_json"])),
        source_file=str(metadata["source_file"] or ""),
        source_sheet=str(metadata["source_sheet"] or ""),
        created_at=str(metadata["created_at"]),
        list_id=int(metadata["id"]),
        last_excel_path=str(metadata["last_excel_path"] or ""),
        last_pdf_path=str(metadata["last_pdf_path"] or ""),
    )


def delete_wholesale_list(list_id: int) -> None:
    with _connect() as connection:
        connection.execute(
            "DELETE FROM wholesale_list_items WHERE list_id = ?",
            (list_id,),
        )
        connection.execute(
            "DELETE FROM wholesale_lists WHERE id = ?",
            (list_id,),
        )
        connection.commit()


def get_wholesale_history_count() -> int:
    with _connect() as connection:
        row = connection.execute(
            "SELECT COUNT(*) AS total FROM wholesale_lists"
        ).fetchone()
    return int(row["total"] or 0)


def _register_export(
    run: WholesaleListRun,
    path: Path,
    export_type: str,
) -> None:
    if run.list_id is None:
        return

    column = (
        "last_excel_path"
        if export_type == "excel"
        else "last_pdf_path"
    )

    with _connect() as connection:
        connection.execute(
            f"""
            UPDATE wholesale_lists
            SET {column} = ?
            WHERE id = ?
            """,
            (str(path), run.list_id),
        )
        connection.commit()

    if export_type == "excel":
        run.last_excel_path = str(path)
    else:
        run.last_pdf_path = str(path)


def _excel_headers(include_vat: bool) -> list[str]:
    headers = [
        "NRO. DE PIEZA",
        "DESCRIPCIÓN",
        "DISPONIBLE",
        "PVP SIN IVA",
    ]

    if include_vat:
        headers.append("PVP CON IVA")

    headers.append("PRECIO OFERTA SIN IVA")

    if include_vat:
        headers.append("PRECIO OFERTA CON IVA")

    headers.append("OBSERVACIÓN")
    return headers


def _item_values(
    item: WholesaleListItem,
    include_vat: bool,
) -> list[object]:
    values: list[object] = [
        item.pn,
        item.description,
        item.available,
        item.normal_price_without_vat,
    ]

    if include_vat:
        values.append(item.normal_price_with_vat)

    values.append(item.offer_price_without_vat)

    if include_vat:
        values.append(item.offer_price_with_vat)

    values.append(item.observation)
    return values


def _safe_excel_text(value: object) -> object:
    if not isinstance(value, str):
        return value

    if value.startswith(("=", "+", "-", "@")):
        return "'" + value

    return value


def _safe_filename_part(value: str) -> str:
    clean = re.sub(r'[<>:"/\\|?*]+', " ", value)
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean[:60] or "CLIENTE"


def export_wholesale_excel(
    run: WholesaleListRun,
    destination: str | Path,
) -> Path:
    path = Path(destination)

    if path.suffix.lower() != ".xlsx":
        path = path.with_suffix(".xlsx")

    path.parent.mkdir(parents=True, exist_ok=True)

    branding = load_branding()
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "LISTA DE PRECIOS"
    workbook.properties.creator = branding.display_name
    workbook.properties.title = (
        f"Lista mayorista - {run.options.client}"
    )
    headers = _excel_headers(run.options.include_vat)
    columns = len(headers)

    sheet.merge_cells(
        start_row=1,
        start_column=1,
        end_row=1,
        end_column=columns,
    )
    sheet.cell(1, 1).value = (
        f"{branding.display_name.upper()} · LISTA DE PRECIOS MAYORISTA"
    )
    sheet.cell(2, 1).value = "CLIENTE"
    sheet.merge_cells(
        start_row=2,
        start_column=2,
        end_row=2,
        end_column=columns,
    )
    sheet.cell(2, 2).value = run.options.client
    sheet.cell(3, 1).value = "VIGENCIA"
    sheet.merge_cells(
        start_row=3,
        start_column=2,
        end_row=3,
        end_column=columns,
    )
    sheet.cell(3, 2).value = run.options.validity
    sheet.cell(4, 1).value = "PREPARADA"
    sheet.merge_cells(
        start_row=4,
        start_column=2,
        end_row=4,
        end_column=columns,
    )
    try:
        prepared = datetime.fromisoformat(
            run.created_at.replace("Z", "+00:00")
        ).strftime("%d/%m/%Y %H:%M")
    except Exception:
        prepared = run.created_at
    sheet.cell(4, 2).value = prepared

    for column_index, header in enumerate(headers, start=1):
        sheet.cell(6, column_index).value = header

    for row_index, item in enumerate(run.items, start=7):
        for column_index, value in enumerate(
            _item_values(item, run.options.include_vat),
            start=1,
        ):
            sheet.cell(row_index, column_index).value = (
                _safe_excel_text(value)
            )

    navy = "0E4E8A"
    dark = "082F55"
    pale = "EAF2F8"
    white = "FFFFFF"
    light = "F7FAFD"
    offer = "FFF4CE"
    border_color = "D6E2F0"
    thin = Side(style="thin", color=border_color)
    border = Border(
        left=thin,
        right=thin,
        top=thin,
        bottom=thin,
    )

    title = sheet.cell(1, 1)
    title.fill = PatternFill("solid", fgColor=navy)
    title.font = Font(color=white, bold=True, size=16)
    title.alignment = Alignment(
        horizontal="center",
        vertical="center",
    )
    sheet.row_dimensions[1].height = 34

    for row_index in (2, 3, 4):
        label = sheet.cell(row_index, 1)
        label.fill = PatternFill("solid", fgColor=pale)
        label.font = Font(color=dark, bold=True)
        label.alignment = Alignment(vertical="center")
        value = sheet.cell(row_index, 2)
        value.font = Font(color=dark, bold=row_index == 2)
        value.alignment = Alignment(vertical="center")

    for cell in sheet[6]:
        cell.fill = PatternFill("solid", fgColor=dark)
        cell.font = Font(color=white, bold=True)
        cell.alignment = Alignment(
            horizontal="center",
            vertical="center",
            wrap_text=True,
        )
        cell.border = border
    sheet.row_dimensions[6].height = 30

    offer_columns = {
        headers.index("PRECIO OFERTA SIN IVA") + 1
    }
    if run.options.include_vat:
        offer_columns.add(
            headers.index("PRECIO OFERTA CON IVA") + 1
        )

    for row_index in range(7, sheet.max_row + 1):
        for column_index in range(1, columns + 1):
            cell = sheet.cell(row_index, column_index)
            cell.border = border
            cell.alignment = Alignment(
                vertical="top",
                wrap_text=column_index in {2, columns},
            )

            if row_index % 2 == 0:
                cell.fill = PatternFill("solid", fgColor=light)

            if (
                column_index in offer_columns
                and cell.value not in (None, "")
            ):
                cell.fill = PatternFill("solid", fgColor=offer)

        sheet.cell(row_index, 1).number_format = "@"
        sheet.cell(row_index, 3).number_format = "0.00"

        for header_name in (
            "PVP SIN IVA",
            "PVP CON IVA",
            "PRECIO OFERTA SIN IVA",
            "PRECIO OFERTA CON IVA",
        ):
            if header_name in headers:
                column = headers.index(header_name) + 1
                sheet.cell(row_index, column).number_format = (
                    '$ #,##0.00'
                )

    widths = {
        "NRO. DE PIEZA": 22,
        "DESCRIPCIÓN": 48,
        "DISPONIBLE": 14,
        "PVP SIN IVA": 18,
        "PVP CON IVA": 18,
        "PRECIO OFERTA SIN IVA": 24,
        "PRECIO OFERTA CON IVA": 24,
        "OBSERVACIÓN": 28,
    }

    for index, header in enumerate(headers, start=1):
        sheet.column_dimensions[
            get_column_letter(index)
        ].width = widths.get(header, 18)

    sheet.freeze_panes = "A7"
    sheet.auto_filter.ref = (
        f"A6:{get_column_letter(columns)}{sheet.max_row}"
    )
    sheet.sheet_view.showGridLines = False
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.fitToWidth = 1
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.print_title_rows = "1:6"
    sheet.oddFooter.center.text = (
        "Lista de precios - "
        f"{run.options.client} - Página &P de &N"
    )

    workbook.save(path)
    _register_export(run, path, "excel")
    return path


def _pdf_money(value: float | None) -> str:
    if value is None:
        return ""
    return (
        f"$ {value:,.2f}"
        .replace(",", "X")
        .replace(".", ",")
        .replace("X", ".")
    )


def _pdf_number(value: float) -> str:
    return (
        f"{value:,.2f}"
        .replace(",", "X")
        .replace(".", ",")
        .replace("X", ".")
    )


def export_wholesale_pdf(
    run: WholesaleListRun,
    destination: str | Path,
) -> Path:
    if not REPORTLAB_AVAILABLE:
        raise RuntimeError(
            "Para exportar PDF instalá reportlab con: pip install reportlab"
        )

    path = Path(destination)

    if path.suffix.lower() != ".pdf":
        path = path.with_suffix(".pdf")

    path.parent.mkdir(parents=True, exist_ok=True)

    branding = load_branding()
    page_size = landscape(A4)
    document = SimpleDocTemplate(
        str(path),
        pagesize=page_size,
        leftMargin=10 * mm,
        rightMargin=10 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        title=f"Lista mayorista - {run.options.client}",
        # Documento comercial marca blanca: la aplicación que lo genera no
        # debe aparecer ni en la página ni en sus metadatos.
        author="",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "WholesaleTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=17,
        leading=20,
        textColor=colors.HexColor("#0E4E8A"),
        alignment=TA_CENTER,
        spaceAfter=6,
    )
    metadata_style = ParagraphStyle(
        "WholesaleMetadata",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#243244"),
    )
    cell_style = ParagraphStyle(
        "WholesaleCell",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=6.7,
        leading=8.1,
        alignment=TA_LEFT,
    )
    small_style = ParagraphStyle(
        "WholesaleSmall",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=7,
        leading=9,
        textColor=colors.HexColor("#5F6368"),
    )

    story: list[object] = []

    title_text = "LISTA DE PRECIOS MAYORISTA"
    title_paragraph = Paragraph(title_text, title_style)

    logo_flowable = None
    if branding.logo_path and Path(branding.logo_path).exists():
        try:
            logo_flowable = RLImage(branding.logo_path)
            source_width = float(logo_flowable.imageWidth or 1)
            source_height = float(logo_flowable.imageHeight or 1)
            max_width = 42 * mm
            max_height = 18 * mm
            scale = min(
                max_width / source_width,
                max_height / source_height,
            )
            logo_flowable.drawWidth = source_width * scale
            logo_flowable.drawHeight = source_height * scale
            logo_flowable.hAlign = "CENTER"
        except Exception:
            logo_flowable = None

    if logo_flowable is not None:
        story.append(
            Table(
                [[logo_flowable, title_paragraph]],
                colWidths=[48 * mm, 185 * mm],
                style=TableStyle(
                    [
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("ALIGN", (0, 0), (0, 0), "CENTER"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 0),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                        ("TOPPADDING", (0, 0), (-1, -1), 0),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                    ]
                ),
            )
        )
    else:
        story.append(title_paragraph)

    story.extend([
        Table(
            [
                [
                    Paragraph("<b>CLIENTE</b>", metadata_style),
                    Paragraph(escape(run.options.client), metadata_style),
                    Paragraph("<b>VIGENCIA</b>", metadata_style),
                    Paragraph(escape(run.options.validity), metadata_style),
                ]
            ],
            colWidths=[24 * mm, 90 * mm, 24 * mm, 90 * mm],
            style=TableStyle(
                [
                    ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#EAF2F8")),
                    ("BACKGROUND", (2, 0), (2, 0), colors.HexColor("#EAF2F8")),
                    ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#D6E2F0")),
                    ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D6E2F0")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            ),
        ),
        Spacer(1, 5 * mm),
    ])

    headers = _excel_headers(run.options.include_vat)
    data: list[list[object]] = [
        [
            Paragraph(
                header.replace(" ", "<br/>")
                if header.startswith("PRECIO OFERTA")
                else header,
                ParagraphStyle(
                    "WholesaleHeader",
                    parent=cell_style,
                    fontName="Helvetica-Bold",
                    textColor=colors.white,
                    alignment=TA_CENTER,
                ),
            )
            for header in headers
        ]
    ]

    for item in run.items:
        values: list[object] = [
            item.pn,
            item.description,
            _pdf_number(item.available),
            _pdf_money(item.normal_price_without_vat),
        ]

        if run.options.include_vat:
            values.append(_pdf_money(item.normal_price_with_vat))

        values.append(_pdf_money(item.offer_price_without_vat))

        if run.options.include_vat:
            values.append(_pdf_money(item.offer_price_with_vat))

        values.append(item.observation)

        data.append(
            [
                Paragraph(escape(str(value or "")), cell_style)
                for value in values
            ]
        )

    if run.options.include_vat:
        widths = [
            25 * mm,
            77 * mm,
            18 * mm,
            27 * mm,
            27 * mm,
            32 * mm,
            32 * mm,
            37 * mm,
        ]
    else:
        widths = [
            29 * mm,
            91 * mm,
            20 * mm,
            32 * mm,
            38 * mm,
            53 * mm,
        ]

    table = LongTable(
        data,
        colWidths=widths,
        repeatRows=1,
        hAlign="CENTER",
    )
    style_commands = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#082F55")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D6E2F0")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]

    for row_index in range(1, len(data)):
        if row_index % 2 == 0:
            style_commands.append(
                (
                    "BACKGROUND",
                    (0, row_index),
                    (-1, row_index),
                    colors.HexColor("#F7FAFD"),
                )
            )

    offer_start = 5 if run.options.include_vat else 4
    offer_end = 6 if run.options.include_vat else 4

    for row_index, item in enumerate(run.items, start=1):
        if item.offer_price_without_vat is not None:
            style_commands.append(
                (
                    "BACKGROUND",
                    (offer_start, row_index),
                    (offer_end, row_index),
                    colors.HexColor("#FFF4CE"),
                )
            )

    table.setStyle(TableStyle(style_commands))
    story.append(table)
    story.append(Spacer(1, 4 * mm))
    story.append(
        Paragraph(
            "Los precios están expresados en pesos argentinos. "
            "La vigencia indicada prevalece sobre cualquier copia anterior.",
            small_style,
        )
    )

    def draw_footer(canvas, doc) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#6B7788"))
        canvas.drawString(
            10 * mm,
            7 * mm,
            f"Lista de precios - {run.options.client}",
        )
        canvas.drawRightString(
            page_size[0] - 10 * mm,
            7 * mm,
            f"Página {doc.page}",
        )
        canvas.restoreState()

    document.build(
        story,
        onFirstPage=draw_footer,
        onLaterPages=draw_footer,
    )
    _register_export(run, path, "pdf")
    return path


def default_export_basename(run: WholesaleListRun) -> str:
    return (
        "LISTA_MAYORISTA_"
        + _safe_filename_part(run.options.client).replace(" ", "_")
    )
