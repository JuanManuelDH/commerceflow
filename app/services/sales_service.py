"""Importación y análisis de reportes de ventas de Mercado Libre.

CommerceFlow conserva únicamente información operativa y financiera.
No guarda nombres, DNI, CUIT, direcciones ni datos de compradores.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
import math
import re
import sqlite3
import unicodedata
import warnings

import pandas as pd

from app.core.pricing_engine import PricingRun
from app.services.strategy_service import StrategyConfig


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DATABASE_PATH = DATA_DIR / "priceflow.sqlite3"


@dataclass(slots=True, frozen=True)
class SalesImportResult:
    source_path: Path
    source_sheet: str
    report_rows: int
    orders: int
    item_lines: int
    units: float
    date_from: str
    date_to: str
    new_orders: int
    updated_orders: int


@dataclass(slots=True, frozen=True)
class SalesDatabaseStatus:
    configured: bool
    order_count: int
    item_count: int
    total_units: float
    date_from: str
    date_to: str
    last_imported_at: str
    last_source_file: str


@dataclass(slots=True, frozen=True)
class SalesTrendPoint:
    date: str
    label: str
    gross_product: float
    net_settlement: float
    orders: int
    units: float


@dataclass(slots=True, frozen=True)
class SalesCategoryMetric:
    label: str
    count: int
    amount: float
    share: float


@dataclass(slots=True, frozen=True)
class SalesChargeMetric:
    label: str
    amount: float
    rate: float


@dataclass(slots=True, frozen=True)
class SalesProductMetric:
    sku: str
    title: str
    units: float
    orders: int
    gross_product: float
    net_settlement: float
    estimated_cost: float
    estimated_profit: float
    estimated_margin: float
    cost_matched: bool


@dataclass(slots=True, frozen=True)
class SalesInsight:
    level: str
    title: str
    detail: str


@dataclass(slots=True, frozen=True)
class SalesAnalytics:
    configured: bool
    date_from: str
    date_to: str
    period_days: int
    order_count: int
    settled_order_count: int
    item_lines: int
    units: float
    gross_attempted: float
    gross_product: float
    reversed_gross: float
    shipping_income: float
    net_settlement: float
    marketplace_retention: float
    marketplace_retention_rate: float
    average_ticket: float
    net_per_order: float
    sale_fee: float
    fixed_cost: float
    installment_cost: float
    shipping_cost: float
    net_shipping_cost: float
    taxes: float
    buyer_refunds: float
    favorable_adjustments: float
    effective_commission_rate: float
    effective_tax_rate: float
    effective_installment_rate: float
    effective_net_shipping_rate: float
    completed_orders: int
    active_orders: int
    cancelled_orders: int
    returned_orders: int
    mediation_orders: int
    adverse_orders: int
    adverse_rate: float
    affected_gross: float
    installment_orders: int
    installment_share: float
    full_orders: int
    full_share: float
    estimated_cost: float
    estimated_net_matched: float
    estimated_profit: float
    estimated_margin: float
    cost_match_units: float
    eligible_cost_units: float
    cost_match_rate: float
    average_orders_per_day: float
    average_units_per_order: float
    trend: tuple[SalesTrendPoint, ...]
    statuses: tuple[SalesCategoryMetric, ...]
    charges: tuple[SalesChargeMetric, ...]
    products: tuple[SalesProductMetric, ...]
    provinces: tuple[SalesCategoryMetric, ...]
    insights: tuple[SalesInsight, ...]


MONTHS_ES = {
    "ENERO": 1,
    "FEBRERO": 2,
    "MARZO": 3,
    "ABRIL": 4,
    "MAYO": 5,
    "JUNIO": 6,
    "JULIO": 7,
    "AGOSTO": 8,
    "SEPTIEMBRE": 9,
    "OCTUBRE": 10,
    "NOVIEMBRE": 11,
    "DICIEMBRE": 12,
}


FINANCIAL_KEYS = (
    "product_revenue",
    "sale_fee",
    "fixed_cost",
    "installment_cost",
    "shipping_income",
    "shipping_cost",
    "declared_shipping_cost",
    "weight_difference_charge",
    "taxes",
    "discounts",
    "refunds",
    "net_total",
)


COLUMN_CANDIDATES = {
    "order_id": ("# DE VENTA", "NUMERO DE VENTA", "NRO DE VENTA"),
    "sale_date": ("FECHA DE VENTA",),
    "status": ("ESTADO",),
    "status_description": ("DESCRIPCION DEL ESTADO",),
    "multi_product": ("PAQUETE DE VARIOS PRODUCTOS",),
    "kit": ("PERTENECE A UN KIT",),
    "units": ("UNIDADES",),
    "product_revenue": ("INGRESOS POR PRODUCTOS ARS",),
    "sale_fee": ("CARGO POR VENTA",),
    "fixed_cost": ("COSTO FIJO",),
    "installment_cost": ("COSTO POR OFRECER CUOTAS",),
    "shipping_income": ("INGRESOS POR ENVIO ARS",),
    "shipping_cost": ("COSTOS DE ENVIO ARS",),
    "declared_shipping_cost": (
        "COSTO DE ENVIO BASADO EN MEDIDAS Y PESO DECLARADOS",
    ),
    "weight_difference_charge": (
        "CARGO POR DIFERENCIAS EN MEDIDAS Y PESO DEL PAQUETE",
    ),
    "taxes": ("IMPUESTOS",),
    "discounts": ("DESCUENTOS Y BONIFICACIONES",),
    "refunds": ("ANULACIONES Y REEMBOLSOS ARS",),
    "net_total": ("TOTAL ARS",),
    "billing_month": ("MES DE FACTURACION DE TUS CARGOS",),
    "purchase_order": ("ORDEN DE COMPRA",),
    "ad_sale": ("VENTA POR PUBLICIDAD",),
    "sku": ("SKU",),
    "listing_id": ("# DE PUBLICACION", "NUMERO DE PUBLICACION"),
    "channel": ("CANAL DE VENTA",),
    "official_store": ("TIENDA OFICIAL",),
    "title": ("TITULO DE LA PUBLICACION",),
    "variant": ("VARIANTE",),
    "unit_price": (
        "PRECIO UNITARIO DE VENTA DE LA PUBLICACION ARS",
    ),
    "installments_added": ("TIENE CUOTAS AGREGADAS",),
    "delivery_method": ("FORMA DE ENTREGA",),
    "province": ("ESTADO 1",),
    "claim_open": ("RECLAMO ABIERTO",),
    "claim_closed": ("RECLAMO CERRADO",),
    "mediation": ("CON MEDIACION",),
}


def _connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS sales_imports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            imported_at TEXT NOT NULL,
            source_file TEXT NOT NULL,
            source_sheet TEXT NOT NULL,
            report_rows INTEGER NOT NULL,
            order_count INTEGER NOT NULL,
            item_count INTEGER NOT NULL,
            units REAL NOT NULL,
            date_from TEXT NOT NULL,
            date_to TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS sales_orders (
            order_id TEXT PRIMARY KEY,
            sale_date TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT '',
            status_group TEXT NOT NULL DEFAULT '',
            status_description TEXT NOT NULL DEFAULT '',
            units REAL NOT NULL DEFAULT 0,
            product_revenue REAL NOT NULL DEFAULT 0,
            sale_fee REAL NOT NULL DEFAULT 0,
            fixed_cost REAL NOT NULL DEFAULT 0,
            installment_cost REAL NOT NULL DEFAULT 0,
            shipping_income REAL NOT NULL DEFAULT 0,
            shipping_cost REAL NOT NULL DEFAULT 0,
            declared_shipping_cost REAL NOT NULL DEFAULT 0,
            weight_difference_charge REAL NOT NULL DEFAULT 0,
            taxes REAL NOT NULL DEFAULT 0,
            discounts REAL NOT NULL DEFAULT 0,
            refunds REAL NOT NULL DEFAULT 0,
            net_total REAL NOT NULL DEFAULT 0,
            billing_month TEXT NOT NULL DEFAULT '',
            channel TEXT NOT NULL DEFAULT '',
            delivery_method TEXT NOT NULL DEFAULT '',
            province TEXT NOT NULL DEFAULT '',
            has_installments INTEGER NOT NULL DEFAULT 0,
            is_package INTEGER NOT NULL DEFAULT 0,
            import_id INTEGER,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (import_id)
                REFERENCES sales_imports(id)
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS sales_items (
            line_id TEXT PRIMARY KEY,
            order_id TEXT NOT NULL,
            sale_line_id TEXT NOT NULL DEFAULT '',
            sku TEXT NOT NULL DEFAULT '',
            listing_id TEXT NOT NULL DEFAULT '',
            title TEXT NOT NULL DEFAULT '',
            variant TEXT NOT NULL DEFAULT '',
            units REAL NOT NULL DEFAULT 0,
            unit_price REAL NOT NULL DEFAULT 0,
            line_gross REAL NOT NULL DEFAULT 0,
            allocated_product_revenue REAL NOT NULL DEFAULT 0,
            allocated_sale_fee REAL NOT NULL DEFAULT 0,
            allocated_fixed_cost REAL NOT NULL DEFAULT 0,
            allocated_installment_cost REAL NOT NULL DEFAULT 0,
            allocated_shipping_income REAL NOT NULL DEFAULT 0,
            allocated_shipping_cost REAL NOT NULL DEFAULT 0,
            allocated_taxes REAL NOT NULL DEFAULT 0,
            allocated_refunds REAL NOT NULL DEFAULT 0,
            allocated_net_total REAL NOT NULL DEFAULT 0,
            FOREIGN KEY (order_id)
                REFERENCES sales_orders(order_id)
                ON DELETE CASCADE
        )
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_sales_orders_date
        ON sales_orders(sale_date)
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_sales_items_sku
        ON sales_items(sku)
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
    return re.sub(r"\s+", " ", text).strip()


def _clean_text(value: object) -> str:
    if value is None:
        return ""

    try:
        if pd.isna(value):
            return ""
    except Exception:
        pass

    return re.sub(r"\s+", " ", str(value).strip())


def _number(value: object) -> float:
    if value is None:
        return 0.0

    try:
        if pd.isna(value):
            return 0.0
    except Exception:
        pass

    if isinstance(value, (int, float)):
        return float(value)

    text = _clean_text(value)
    if not text:
        return 0.0

    text = text.replace("$", "").replace("ARS", "").replace(" ", "")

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


def _parse_sale_date(value: object) -> datetime | None:
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()

    if isinstance(value, datetime):
        return value

    text = _clean_text(value)

    if not text:
        return None

    normalized = _normalize_label(text)
    match = re.search(
        r"(\d{1,2}) DE ([A-Z]+) DE (\d{4}) "
        r"(\d{1,2}) (\d{2})",
        normalized,
    )

    if match:
        day, month_name, year, hour, minute = match.groups()
        month = MONTHS_ES.get(month_name)

        if month is not None:
            return datetime(
                int(year),
                month,
                int(day),
                int(hour),
                int(minute),
            )

    try:
        parsed = pd.to_datetime(value, errors="coerce")
        if pd.isna(parsed):
            return None
        return parsed.to_pydatetime()
    except Exception:
        return None


def _yes(value: object) -> bool:
    return _normalize_label(value) in {"SI", "YES", "TRUE", "1"}


def _status_group(status: str) -> str:
    normalized = _normalize_label(status)

    if "CANCELAD" in normalized:
        return "CANCELADA"

    if "DEVOLU" in normalized or "REEMBOLSO" in normalized:
        return "DEVOLUCIÓN"

    if "MEDIACION" in normalized:
        return "MEDIACIÓN"

    if normalized.startswith("PAQUETE DE "):
        return "PAQUETE"

    if "ENTREGADO" in normalized or "VENTA CONCRETADA" in normalized:
        return "CONCRETADA"

    return "EN CURSO"


def _package_status(
    child_records: list[dict[str, object]],
    fallback: str,
) -> tuple[str, str]:
    child_statuses = [
        _clean_text(child.get("status"))
        for child in child_records
        if _clean_text(child.get("status"))
    ]

    if not child_statuses:
        return fallback, _status_group(fallback)

    groups = [
        _status_group(status)
        for status in child_statuses
    ]

    for priority in (
        "MEDIACIÓN",
        "DEVOLUCIÓN",
        "CANCELADA",
        "EN CURSO",
        "CONCRETADA",
    ):
        if priority in groups:
            unique_statuses = list(dict.fromkeys(child_statuses))
            return " | ".join(unique_statuses), priority

    return " | ".join(
        list(dict.fromkeys(child_statuses))
    ), "EN CURSO"


def _find_header(
    path: Path,
) -> tuple[str, int]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        workbook = pd.ExcelFile(path)

    for sheet_name in workbook.sheet_names:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                preview = pd.read_excel(
                    workbook,
                    sheet_name=sheet_name,
                    header=None,
                    nrows=15,
                    dtype=object,
                )
        except Exception:
            continue

        for row_index, row in preview.iterrows():
            labels = {
                _normalize_label(value)
                for value in row.tolist()
                if _clean_text(value)
            }

            required = {
                _normalize_label("# de venta"),
                _normalize_label("Fecha de venta"),
                _normalize_label("Total (ARS)"),
                _normalize_label("SKU"),
            }

            if required.issubset(labels):
                return sheet_name, int(row_index)

    raise ValueError(
        "No encontré la cabecera del reporte de ventas de Mercado Libre."
    )


def _column_mapping(
    dataframe: pd.DataFrame,
) -> dict[str, str | None]:
    columns = list(dataframe.columns)
    normalized_columns: dict[str, str] = {}

    for column in columns:
        normalized_columns.setdefault(
            _normalize_label(column),
            str(column),
        )

    mapping: dict[str, str | None] = {}

    for key, candidates in COLUMN_CANDIDATES.items():
        match = None

        for candidate in candidates:
            normalized = _normalize_label(candidate)
            if normalized in normalized_columns:
                match = normalized_columns[normalized]
                break

        mapping[key] = match

    required = {
        "order_id",
        "sale_date",
        "status",
        "product_revenue",
        "net_total",
        "sku",
        "unit_price",
        "units",
    }
    missing = [
        key
        for key in required
        if mapping.get(key) is None
    ]

    if missing:
        raise ValueError(
            "El reporte no contiene todas las columnas necesarias: "
            + ", ".join(sorted(missing))
        )

    return mapping


def _raw_value(
    record: pd.Series,
    column: str | None,
) -> object:
    if column is None:
        return None
    return record.get(column)


def _record_from_series(
    record: pd.Series,
    mapping: dict[str, str | None],
    row_number: int,
) -> dict[str, object]:
    result: dict[str, object] = {
        "row_number": row_number,
    }

    for key in (
        "order_id",
        "status",
        "status_description",
        "multi_product",
        "kit",
        "billing_month",
        "purchase_order",
        "ad_sale",
        "sku",
        "listing_id",
        "channel",
        "official_store",
        "title",
        "variant",
        "installments_added",
        "delivery_method",
        "province",
        "claim_open",
        "claim_closed",
        "mediation",
    ):
        result[key] = _clean_text(
            _raw_value(record, mapping.get(key))
        )

    result["sale_date"] = _parse_sale_date(
        _raw_value(record, mapping.get("sale_date"))
    )

    result["financial_present"] = any(
        _clean_text(
            _raw_value(record, mapping.get(key))
        )
        != ""
        for key in FINANCIAL_KEYS
    )

    for key in (
        "units",
        "product_revenue",
        "sale_fee",
        "fixed_cost",
        "installment_cost",
        "shipping_income",
        "shipping_cost",
        "declared_shipping_cost",
        "weight_difference_charge",
        "taxes",
        "discounts",
        "refunds",
        "net_total",
        "unit_price",
    ):
        result[key] = _number(
            _raw_value(record, mapping.get(key))
        )

    return result


def _package_count(status: str) -> int:
    normalized = _normalize_label(status)
    match = re.search(
        r"PAQUETE DE (\d+) PRODUCT",
        normalized,
    )

    if not match:
        return 0

    return int(match.group(1))


def _allocate_items(
    order: dict[str, object],
    child_records: list[dict[str, object]],
) -> list[dict[str, object]]:
    if not child_records:
        return []

    bases = []
    for child in child_records:
        units = max(0.0, float(child.get("units") or 0))
        if units <= 0:
            units = 1.0

        unit_price = max(
            0.0,
            float(child.get("unit_price") or 0),
        )
        bases.append(unit_price * units)

    total_basis = sum(bases)

    if total_basis <= 0:
        shares = [1.0 / len(child_records)] * len(child_records)
    else:
        shares = [basis / total_basis for basis in bases]

    items: list[dict[str, object]] = []
    allocated_fields = (
        "product_revenue",
        "sale_fee",
        "fixed_cost",
        "installment_cost",
        "shipping_income",
        "shipping_cost",
        "taxes",
        "refunds",
        "net_total",
    )

    for index, (child, share) in enumerate(
        zip(child_records, shares),
        start=1,
    ):
        units = max(0.0, float(child.get("units") or 0))
        if units <= 0:
            units = 1.0

        unit_price = max(
            0.0,
            float(child.get("unit_price") or 0),
        )
        sale_line_id = _clean_text(child.get("order_id"))
        sku = _clean_text(child.get("sku")).upper()

        item = {
            "line_id": (
                f"{order['order_id']}|"
                f"{sale_line_id or child['row_number']}|{index}"
            ),
            "order_id": order["order_id"],
            "sale_line_id": sale_line_id,
            "sku": sku,
            "listing_id": _clean_text(child.get("listing_id")),
            "title": _clean_text(child.get("title")),
            "variant": _clean_text(child.get("variant")),
            "units": units,
            "unit_price": unit_price,
            "line_gross": unit_price * units,
        }

        for field in allocated_fields:
            item[f"allocated_{field}"] = (
                float(order.get(field) or 0) * share
            )

        items.append(item)

    return items


def _build_orders_and_items(
    dataframe: pd.DataFrame,
    mapping: dict[str, str | None],
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    records = [
        _record_from_series(
            row,
            mapping,
            row_number=index + 1,
        )
        for index, (_, row) in enumerate(dataframe.iterrows())
    ]

    orders: list[dict[str, object]] = []
    items: list[dict[str, object]] = []
    index = 0

    while index < len(records):
        record = records[index]

        if not bool(record["financial_present"]):
            index += 1
            continue

        order_id = _clean_text(record.get("order_id"))

        if not order_id:
            index += 1
            continue

        sale_date = record.get("sale_date")
        if not isinstance(sale_date, datetime):
            index += 1
            continue

        package_count = (
            _package_count(_clean_text(record.get("status")))
            if not _clean_text(record.get("sku"))
            else 0
        )

        child_records: list[dict[str, object]] = []

        if package_count > 0:
            cursor = index + 1

            while (
                cursor < len(records)
                and len(child_records) < package_count
            ):
                candidate = records[cursor]

                if (
                    bool(candidate["financial_present"])
                    and not _clean_text(candidate.get("sku"))
                ):
                    break

                if _clean_text(candidate.get("sku")):
                    child_records.append(candidate)

                cursor += 1

            next_index = cursor
        else:
            if _clean_text(record.get("sku")):
                child_records = [record]
            next_index = index + 1

        parent_status = _clean_text(record.get("status"))
        if package_count > 0:
            operational_status, operational_group = _package_status(
                child_records,
                parent_status,
            )
        else:
            operational_status = parent_status
            operational_group = _status_group(parent_status)

        order = {
            "order_id": order_id,
            "sale_date": sale_date.isoformat(),
            "status": operational_status,
            "status_group": operational_group,
            "status_description": _clean_text(
                record.get("status_description")
            ),
            "units": sum(
                max(1.0, float(child.get("units") or 0))
                for child in child_records
            ) if child_records else max(
                0.0,
                float(record.get("units") or 0),
            ),
            "product_revenue": float(
                record.get("product_revenue") or 0
            ),
            "sale_fee": float(record.get("sale_fee") or 0),
            "fixed_cost": float(record.get("fixed_cost") or 0),
            "installment_cost": float(
                record.get("installment_cost") or 0
            ),
            "shipping_income": float(
                record.get("shipping_income") or 0
            ),
            "shipping_cost": float(
                record.get("shipping_cost") or 0
            ),
            "declared_shipping_cost": float(
                record.get("declared_shipping_cost") or 0
            ),
            "weight_difference_charge": float(
                record.get("weight_difference_charge") or 0
            ),
            "taxes": float(record.get("taxes") or 0),
            "discounts": float(record.get("discounts") or 0),
            "refunds": float(record.get("refunds") or 0),
            "net_total": float(record.get("net_total") or 0),
            "billing_month": _clean_text(
                record.get("billing_month")
            ),
            "channel": _clean_text(record.get("channel")),
            "delivery_method": _clean_text(
                record.get("delivery_method")
            ),
            "province": _clean_text(record.get("province")),
            "has_installments": 1 if _yes(
                record.get("installments_added")
            ) else 0,
            "is_package": 1 if package_count > 0 else 0,
        }
        orders.append(order)

        if child_records:
            items.extend(
                _allocate_items(order, child_records)
            )

        index = next_index

    return orders, items


def import_sales_report(
    path: str | Path,
) -> SalesImportResult:
    source_path = Path(path)

    if not source_path.exists():
        raise FileNotFoundError(
            f"No existe el archivo: {source_path}"
        )

    if source_path.suffix.lower() not in {".xlsx", ".xlsm", ".xls"}:
        raise ValueError(
            "El resumen de ventas debe ser un archivo Excel."
        )

    sheet_name, header_row = _find_header(source_path)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        dataframe = pd.read_excel(
            source_path,
            sheet_name=sheet_name,
            header=header_row,
            dtype=object,
        )
    mapping = _column_mapping(dataframe)

    orders, items = _build_orders_and_items(
        dataframe,
        mapping,
    )

    if not orders:
        raise ValueError(
            "No encontré ventas financieras válidas en el reporte."
        )

    order_dates = [
        datetime.fromisoformat(str(order["sale_date"]))
        for order in orders
    ]
    date_from = min(order_dates).date().isoformat()
    date_to = max(order_dates).date().isoformat()
    total_units = sum(float(item["units"]) for item in items)
    imported_at = datetime.now(timezone.utc).isoformat()

    with _connect() as connection:
        report_order_ids = {
            str(order["order_id"])
            for order in orders
        }
        existing_ids = {
            str(row["order_id"])
            for row in connection.execute(
                "SELECT order_id FROM sales_orders"
            ).fetchall()
            if str(row["order_id"]) in report_order_ids
        }

        cursor = connection.execute(
            """
            INSERT INTO sales_imports (
                imported_at,
                source_file,
                source_sheet,
                report_rows,
                order_count,
                item_count,
                units,
                date_from,
                date_to
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                imported_at,
                source_path.name,
                sheet_name,
                int(len(dataframe)),
                len(orders),
                len(items),
                total_units,
                date_from,
                date_to,
            ),
        )
        import_id = int(cursor.lastrowid)

        order_sql = """
            INSERT INTO sales_orders (
                order_id,
                sale_date,
                status,
                status_group,
                status_description,
                units,
                product_revenue,
                sale_fee,
                fixed_cost,
                installment_cost,
                shipping_income,
                shipping_cost,
                declared_shipping_cost,
                weight_difference_charge,
                taxes,
                discounts,
                refunds,
                net_total,
                billing_month,
                channel,
                delivery_method,
                province,
                has_installments,
                is_package,
                import_id,
                updated_at
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
            ON CONFLICT(order_id) DO UPDATE SET
                sale_date = excluded.sale_date,
                status = excluded.status,
                status_group = excluded.status_group,
                status_description = excluded.status_description,
                units = excluded.units,
                product_revenue = excluded.product_revenue,
                sale_fee = excluded.sale_fee,
                fixed_cost = excluded.fixed_cost,
                installment_cost = excluded.installment_cost,
                shipping_income = excluded.shipping_income,
                shipping_cost = excluded.shipping_cost,
                declared_shipping_cost = excluded.declared_shipping_cost,
                weight_difference_charge = excluded.weight_difference_charge,
                taxes = excluded.taxes,
                discounts = excluded.discounts,
                refunds = excluded.refunds,
                net_total = excluded.net_total,
                billing_month = excluded.billing_month,
                channel = excluded.channel,
                delivery_method = excluded.delivery_method,
                province = excluded.province,
                has_installments = excluded.has_installments,
                is_package = excluded.is_package,
                import_id = excluded.import_id,
                updated_at = excluded.updated_at
        """

        for order in orders:
            connection.execute(
                order_sql,
                (
                    order["order_id"],
                    order["sale_date"],
                    order["status"],
                    order["status_group"],
                    order["status_description"],
                    order["units"],
                    order["product_revenue"],
                    order["sale_fee"],
                    order["fixed_cost"],
                    order["installment_cost"],
                    order["shipping_income"],
                    order["shipping_cost"],
                    order["declared_shipping_cost"],
                    order["weight_difference_charge"],
                    order["taxes"],
                    order["discounts"],
                    order["refunds"],
                    order["net_total"],
                    order["billing_month"],
                    order["channel"],
                    order["delivery_method"],
                    order["province"],
                    order["has_installments"],
                    order["is_package"],
                    import_id,
                    imported_at,
                ),
            )
            connection.execute(
                "DELETE FROM sales_items WHERE order_id = ?",
                (order["order_id"],),
            )

        connection.executemany(
            """
            INSERT INTO sales_items (
                line_id,
                order_id,
                sale_line_id,
                sku,
                listing_id,
                title,
                variant,
                units,
                unit_price,
                line_gross,
                allocated_product_revenue,
                allocated_sale_fee,
                allocated_fixed_cost,
                allocated_installment_cost,
                allocated_shipping_income,
                allocated_shipping_cost,
                allocated_taxes,
                allocated_refunds,
                allocated_net_total
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?
            )
            """,
            [
                (
                    item["line_id"],
                    item["order_id"],
                    item["sale_line_id"],
                    item["sku"],
                    item["listing_id"],
                    item["title"],
                    item["variant"],
                    item["units"],
                    item["unit_price"],
                    item["line_gross"],
                    item["allocated_product_revenue"],
                    item["allocated_sale_fee"],
                    item["allocated_fixed_cost"],
                    item["allocated_installment_cost"],
                    item["allocated_shipping_income"],
                    item["allocated_shipping_cost"],
                    item["allocated_taxes"],
                    item["allocated_refunds"],
                    item["allocated_net_total"],
                )
                for item in items
            ],
        )
        connection.commit()

    new_orders = len(
        [
            order
            for order in orders
            if order["order_id"] not in existing_ids
        ]
    )

    return SalesImportResult(
        source_path=source_path,
        source_sheet=sheet_name,
        report_rows=int(len(dataframe)),
        orders=len(orders),
        item_lines=len(items),
        units=total_units,
        date_from=date_from,
        date_to=date_to,
        new_orders=new_orders,
        updated_orders=len(orders) - new_orders,
    )


def get_sales_database_status() -> SalesDatabaseStatus:
    with _connect() as connection:
        totals = connection.execute(
            """
            SELECT
                COUNT(*) AS orders,
                COALESCE(SUM(units), 0) AS units,
                MIN(date(sale_date)) AS date_from,
                MAX(date(sale_date)) AS date_to
            FROM sales_orders
            """
        ).fetchone()
        item_row = connection.execute(
            """
            SELECT COUNT(*) AS items
            FROM sales_items
            """
        ).fetchone()
        last_import = connection.execute(
            """
            SELECT
                imported_at,
                source_file
            FROM sales_imports
            ORDER BY id DESC
            LIMIT 1
            """
        ).fetchone()

    order_count = int(totals["orders"] or 0)

    return SalesDatabaseStatus(
        configured=order_count > 0,
        order_count=order_count,
        item_count=int(item_row["items"] or 0),
        total_units=float(totals["units"] or 0),
        date_from=str(totals["date_from"] or ""),
        date_to=str(totals["date_to"] or ""),
        last_imported_at=(
            str(last_import["imported_at"])
            if last_import is not None
            else ""
        ),
        last_source_file=(
            str(last_import["source_file"])
            if last_import is not None
            else ""
        ),
    )


def _cost_map(
    pricing_run: PricingRun | None,
) -> dict[str, float]:
    if pricing_run is None:
        return {}

    result: dict[str, float] = {}

    for item in pricing_run.items:
        pn = _clean_text(item.pn).upper()

        if not pn:
            continue

        result[pn] = max(
            result.get(pn, 0.0),
            float(item.replacement_cost or 0),
        )

    return result


def _query_period(
    connection: sqlite3.Connection,
    days: int | None,
) -> tuple[str, str]:
    row = connection.execute(
        """
        SELECT
            MIN(date(sale_date)) AS minimum_date,
            MAX(date(sale_date)) AS maximum_date
        FROM sales_orders
        """
    ).fetchone()

    maximum = str(row["maximum_date"] or "")
    minimum = str(row["minimum_date"] or "")

    if not maximum:
        return "", ""

    if days is None or days <= 0:
        return minimum, maximum

    end_date = datetime.fromisoformat(maximum).date()
    start_date = end_date - timedelta(days=days - 1)
    return max(minimum, start_date.isoformat()), maximum


def _money(value: float) -> float:
    return round(float(value) + 1e-12, 2)


def _rate(amount: float, base: float) -> float:
    return amount / base if base > 0 else 0.0


def _format_number(value: float, decimals: int = 2) -> str:
    return f"{value:.{decimals}f}".replace(".", ",")


def _format_money0(value: float) -> str:
    return f"$ {value:,.0f}".replace(",", ".")


def _format_integer(value: float) -> str:
    return f"{int(round(value)):,}".replace(",", ".")


def _format_pct_difference(
    actual: float,
    configured: float,
) -> str:
    difference = (actual - configured) * 100.0
    sign = "+" if difference >= 0 else ""
    return f"{sign}{_format_number(difference)} p.p."


def get_sales_analytics(
    days: int | None = 60,
    pricing_run: PricingRun | None = None,
    strategy: StrategyConfig | None = None,
) -> SalesAnalytics:
    with _connect() as connection:
        date_from, date_to = _query_period(connection, days)

        if not date_to:
            return SalesAnalytics(
                configured=False,
                date_from="",
                date_to="",
                period_days=0,
                order_count=0,
                settled_order_count=0,
                item_lines=0,
                units=0,
                gross_attempted=0,
                gross_product=0,
                reversed_gross=0,
                shipping_income=0,
                net_settlement=0,
                marketplace_retention=0,
                marketplace_retention_rate=0,
                average_ticket=0,
                net_per_order=0,
                sale_fee=0,
                fixed_cost=0,
                installment_cost=0,
                shipping_cost=0,
                net_shipping_cost=0,
                taxes=0,
                buyer_refunds=0,
                favorable_adjustments=0,
                effective_commission_rate=0,
                effective_tax_rate=0,
                effective_installment_rate=0,
                effective_net_shipping_rate=0,
                completed_orders=0,
                active_orders=0,
                cancelled_orders=0,
                returned_orders=0,
                mediation_orders=0,
                adverse_orders=0,
                adverse_rate=0,
                affected_gross=0,
                installment_orders=0,
                installment_share=0,
                full_orders=0,
                full_share=0,
                estimated_cost=0,
                estimated_net_matched=0,
                estimated_profit=0,
                estimated_margin=0,
                cost_match_units=0,
                eligible_cost_units=0,
                cost_match_rate=0,
                average_orders_per_day=0,
                average_units_per_order=0,
                trend=(),
                statuses=(),
                charges=(),
                products=(),
                provinces=(),
                insights=(),
            )

        order_rows = connection.execute(
            """
            SELECT *
            FROM sales_orders
            WHERE date(sale_date) BETWEEN ? AND ?
            ORDER BY sale_date
            """,
            (date_from, date_to),
        ).fetchall()

        item_rows = connection.execute(
            """
            SELECT
                i.*,
                o.sale_date,
                o.status_group,
                o.net_total AS order_net_total
            FROM sales_items AS i
            JOIN sales_orders AS o
              ON o.order_id = i.order_id
            WHERE date(o.sale_date) BETWEEN ? AND ?
            ORDER BY o.sale_date, i.line_id
            """,
            (date_from, date_to),
        ).fetchall()

    orders = [dict(row) for row in order_rows]
    items = [dict(row) for row in item_rows]
    order_count = len(orders)
    item_lines = len(items)

    settled_orders = [
        row
        for row in orders
        if abs(float(row["net_total"] or 0)) > 0.005
    ]
    settled_order_count = len(settled_orders)
    gross_attempted = sum(
        float(row["product_revenue"])
        for row in orders
    )
    gross_product = sum(
        float(row["product_revenue"])
        for row in settled_orders
    )
    reversed_gross = max(0.0, gross_attempted - gross_product)
    shipping_income = sum(
        float(row["shipping_income"])
        for row in settled_orders
    )
    net_settlement = sum(float(row["net_total"]) for row in orders)

    sale_fee = max(
        0.0,
        -sum(float(row["sale_fee"]) for row in settled_orders),
    )
    fixed_cost = max(
        0.0,
        -sum(float(row["fixed_cost"]) for row in settled_orders),
    )
    installment_cost = max(
        0.0,
        -sum(float(row["installment_cost"]) for row in settled_orders),
    )
    shipping_cost = max(
        0.0,
        -sum(float(row["shipping_cost"]) for row in settled_orders),
    )
    taxes = max(
        0.0,
        -sum(float(row["taxes"]) for row in settled_orders),
    )
    refunds_sum = sum(float(row["refunds"]) for row in orders)
    buyer_refunds = max(
        0.0,
        -sum(
            min(0.0, float(row["refunds"]))
            for row in orders
        ),
    )
    favorable_adjustments = max(
        0.0,
        sum(
            max(0.0, float(row["refunds"]))
            for row in orders
        ),
    )
    net_shipping_cost = max(
        0.0,
        shipping_cost - shipping_income,
    )
    marketplace_retention = (
        gross_product + shipping_income - net_settlement
    )

    status_counts: dict[str, dict[str, float]] = {}
    province_counts: dict[str, dict[str, float]] = {}
    trend_map: dict[str, dict[str, float]] = {}

    for order in orders:
        status = str(order["status_group"] or "SIN CLASIFICAR")
        status_entry = status_counts.setdefault(
            status,
            {"count": 0, "amount": 0.0},
        )
        status_entry["count"] += 1
        status_entry["amount"] += float(order["product_revenue"])

        province = str(order["province"] or "Sin provincia")
        province_entry = province_counts.setdefault(
            province,
            {"count": 0, "amount": 0.0},
        )
        province_entry["count"] += 1
        province_entry["amount"] += float(order["product_revenue"])

        day = str(order["sale_date"])[:10]
        trend_entry = trend_map.setdefault(
            day,
            {
                "gross": 0.0,
                "net": 0.0,
                "orders": 0,
                "units": 0.0,
            },
        )
        trend_entry["gross"] += float(order["product_revenue"])
        trend_entry["net"] += float(order["net_total"])
        trend_entry["orders"] += 1
        trend_entry["units"] += float(order["units"])

    total_units = sum(float(item["units"]) for item in items)
    completed_orders = int(status_counts.get("CONCRETADA", {}).get("count", 0))
    active_orders = int(status_counts.get("EN CURSO", {}).get("count", 0))
    cancelled_orders = int(status_counts.get("CANCELADA", {}).get("count", 0))
    returned_orders = int(status_counts.get("DEVOLUCIÓN", {}).get("count", 0))
    mediation_orders = int(status_counts.get("MEDIACIÓN", {}).get("count", 0))
    adverse_orders = (
        cancelled_orders
        + returned_orders
        + mediation_orders
    )
    affected_gross = sum(
        float(order["product_revenue"])
        for order in orders
        if str(order["status_group"]) in {
            "CANCELADA",
            "DEVOLUCIÓN",
            "MEDIACIÓN",
        }
    )
    installment_orders = sum(
        1 for order in orders if int(order["has_installments"] or 0) == 1
    )
    full_orders = sum(
        1
        for order in orders
        if "FULL" in _normalize_label(order["delivery_method"])
    )

    costs = _cost_map(pricing_run)
    product_map: dict[str, dict[str, object]] = {}
    estimated_cost = 0.0
    estimated_net_matched = 0.0
    cost_match_units = 0.0
    eligible_cost_units = 0.0

    for item in items:
        sku = _clean_text(item["sku"]).upper()
        if not sku:
            sku = "SIN SKU"

        units = float(item["units"] or 0)
        eligible = float(item["order_net_total"] or 0) > 0

        if eligible:
            eligible_cost_units += units

        unit_cost = costs.get(sku)
        matched = unit_cost is not None and unit_cost > 0
        item_cost = (
            float(unit_cost) * units
            if matched and eligible
            else 0.0
        )

        if matched and eligible:
            estimated_cost += item_cost
            estimated_net_matched += float(
                item["allocated_net_total"] or 0
            )
            cost_match_units += units

        entry = product_map.setdefault(
            sku,
            {
                "title": _clean_text(item["title"]),
                "units": 0.0,
                "orders": set(),
                "gross": 0.0,
                "net": 0.0,
                "cost": 0.0,
                "matched_units": 0.0,
                "eligible_units": 0.0,
            },
        )
        if not entry["title"] and _clean_text(item["title"]):
            entry["title"] = _clean_text(item["title"])

        entry["units"] = float(entry["units"]) + units
        entry["orders"].add(str(item["order_id"]))
        entry["gross"] = float(entry["gross"]) + float(
            item["allocated_product_revenue"] or 0
        )
        entry["net"] = float(entry["net"]) + float(
            item["allocated_net_total"] or 0
        )
        entry["cost"] = float(entry["cost"]) + item_cost

        if eligible:
            entry["eligible_units"] = (
                float(entry["eligible_units"]) + units
            )
            if matched:
                entry["matched_units"] = (
                    float(entry["matched_units"]) + units
                )

    products: list[SalesProductMetric] = []

    for sku, entry in product_map.items():
        product_net = float(entry["net"])
        product_cost = float(entry["cost"])
        profit = product_net - product_cost
        margin = profit / product_net if product_net > 0 else 0.0
        eligible_units = float(entry["eligible_units"])
        matched_units = float(entry["matched_units"])

        products.append(
            SalesProductMetric(
                sku=sku,
                title=str(entry["title"]),
                units=float(entry["units"]),
                orders=len(entry["orders"]),
                gross_product=_money(float(entry["gross"])),
                net_settlement=_money(product_net),
                estimated_cost=_money(product_cost),
                estimated_profit=_money(profit),
                estimated_margin=margin,
                cost_matched=(
                    eligible_units > 0
                    and matched_units + 1e-9 >= eligible_units
                ),
            )
        )

    products.sort(
        key=lambda product: product.gross_product,
        reverse=True,
    )

    estimated_profit = estimated_net_matched - estimated_cost
    estimated_margin = (
        estimated_profit / estimated_net_matched
        if estimated_net_matched > 0
        else 0.0
    )
    cost_match_rate = (
        cost_match_units / eligible_cost_units
        if eligible_cost_units > 0
        else 0.0
    )

    period_days = (
        datetime.fromisoformat(date_to).date()
        - datetime.fromisoformat(date_from).date()
    ).days + 1

    trend = tuple(
        SalesTrendPoint(
            date=day,
            label=datetime.fromisoformat(day).strftime("%d/%m"),
            gross_product=_money(values["gross"]),
            net_settlement=_money(values["net"]),
            orders=int(values["orders"]),
            units=float(values["units"]),
        )
        for day, values in sorted(trend_map.items())
    )

    statuses = tuple(
        SalesCategoryMetric(
            label=label,
            count=int(values["count"]),
            amount=_money(values["amount"]),
            share=(
                int(values["count"]) / order_count
                if order_count
                else 0.0
            ),
        )
        for label, values in sorted(
            status_counts.items(),
            key=lambda pair: pair[1]["count"],
            reverse=True,
        )
    )

    provinces = tuple(
        SalesCategoryMetric(
            label=label,
            count=int(values["count"]),
            amount=_money(values["amount"]),
            share=_rate(values["amount"], gross_attempted),
        )
        for label, values in sorted(
            province_counts.items(),
            key=lambda pair: pair[1]["amount"],
            reverse=True,
        )[:12]
    )

    charges = tuple(
        SalesChargeMetric(label, _money(amount), _rate(amount, gross_product))
        for label, amount in (
            ("Cargo por venta", sale_fee),
            ("Costo fijo", fixed_cost),
            ("Cuotas", installment_cost),
            ("Envío neto", net_shipping_cost),
            ("Impuestos", taxes),
            ("Reembolsos al comprador", buyer_refunds),
        )
        if amount > 0
    )

    actual_commission = _rate(sale_fee, gross_product)
    actual_taxes = _rate(taxes, gross_product)
    actual_installments = _rate(installment_cost, gross_product)
    actual_shipping = _rate(net_shipping_cost, gross_product)

    insights: list[SalesInsight] = []

    if strategy is not None:
        configured_commission = strategy.comision_ml / 100.0
        commission_level = (
            "warning"
            if actual_commission > configured_commission + 0.003
            else "ok"
        )
        insights.append(
            SalesInsight(
                commission_level,
                "Comisión efectiva",
                (
                    f"Mercado Libre retuvo "
                    f"{_format_number(actual_commission * 100)}% "
                    f"por cargo de venta. La estrategia usa "
                    f"{_format_number(strategy.comision_ml)}% "
                    f"({_format_pct_difference(actual_commission, configured_commission)})."
                ),
            )
        )

        configured_taxes = strategy.impuestos / 100.0
        tax_level = (
            "warning"
            if actual_taxes > configured_taxes + 0.003
            else "ok"
        )
        insights.append(
            SalesInsight(
                tax_level,
                "Impuestos reales",
                (
                    f"Los impuestos representaron "
                    f"{_format_number(actual_taxes * 100)}% "
                    f"de los ingresos por producto. La estrategia usa "
                    f"{_format_number(strategy.impuestos)}% "
                    f"({_format_pct_difference(actual_taxes, configured_taxes)})."
                ),
            )
        )

    insights.append(
        SalesInsight(
            "info",
            "Impacto logístico",
            (
                f"El costo de envío neto de aportes del comprador fue "
                f"{_format_number(actual_shipping * 100)}% "
                "de las ventas de productos."
            ),
        )
    )

    if installment_orders > 0:
        insights.append(
            SalesInsight(
                "info",
                "Cuotas",
                (
                    f"{installment_orders} órdenes tuvieron cuotas "
                    f"({_format_number(installment_orders / order_count * 100, 1)}%). "
                    f"El costo financiero fue "
                    f"{_format_number(actual_installments * 100)}% "
                    "sobre la facturación de productos."
                ),
            )
        )

    if adverse_orders > 0:
        insights.append(
            SalesInsight(
                "warning",
                "Cancelaciones, devoluciones y mediaciones",
                (
                    f"{adverse_orders} órdenes estuvieron afectadas "
                    f"({_format_number(adverse_orders / order_count * 100, 1)}%), "
                    f"por {_format_money0(affected_gross)} "
                    "de ingresos brutos."
                ),
            )
        )

    if products:
        top = products[0]
        insights.append(
            SalesInsight(
                "info",
                "Concentración del producto líder",
                (
                    f"El SKU {top.sku} explicó "
                    f"{_format_number(top.gross_product / gross_attempted * 100, 1)}% "
                    f"de la venta bruta del período, con "
                    f"{_format_integer(top.units)} unidades."
                ),
            )
        )

    if eligible_cost_units > 0:
        level = "ok" if cost_match_rate >= 0.9 else "warning"
        insights.append(
            SalesInsight(
                level,
                "Cobertura de costos",
                (
                    f"CommerceFlow pudo cruzar costo de reposición para "
                    f"{_format_number(cost_match_rate * 100, 1)}% "
                    f"de las unidades cobradas. El margen estimado "
                    f"sobre el neto cubierto es "
                    f"{_format_number(estimated_margin * 100, 1)}%."
                ),
            )
        )

    return SalesAnalytics(
        configured=True,
        date_from=date_from,
        date_to=date_to,
        period_days=period_days,
        order_count=order_count,
        settled_order_count=settled_order_count,
        item_lines=item_lines,
        units=_money(total_units),
        gross_attempted=_money(gross_attempted),
        gross_product=_money(gross_product),
        reversed_gross=_money(reversed_gross),
        shipping_income=_money(shipping_income),
        net_settlement=_money(net_settlement),
        marketplace_retention=_money(marketplace_retention),
        marketplace_retention_rate=_rate(
            marketplace_retention,
            gross_product,
        ),
        average_ticket=_money(
            gross_attempted / order_count if order_count else 0
        ),
        net_per_order=_money(
            net_settlement / settled_order_count
            if settled_order_count
            else 0
        ),
        sale_fee=_money(sale_fee),
        fixed_cost=_money(fixed_cost),
        installment_cost=_money(installment_cost),
        shipping_cost=_money(shipping_cost),
        net_shipping_cost=_money(net_shipping_cost),
        taxes=_money(taxes),
        buyer_refunds=_money(buyer_refunds),
        favorable_adjustments=_money(favorable_adjustments),
        effective_commission_rate=actual_commission,
        effective_tax_rate=actual_taxes,
        effective_installment_rate=actual_installments,
        effective_net_shipping_rate=actual_shipping,
        completed_orders=completed_orders,
        active_orders=active_orders,
        cancelled_orders=cancelled_orders,
        returned_orders=returned_orders,
        mediation_orders=mediation_orders,
        adverse_orders=adverse_orders,
        adverse_rate=(
            adverse_orders / order_count
            if order_count
            else 0.0
        ),
        affected_gross=_money(affected_gross),
        installment_orders=installment_orders,
        installment_share=(
            installment_orders / order_count
            if order_count
            else 0.0
        ),
        full_orders=full_orders,
        full_share=(
            full_orders / order_count
            if order_count
            else 0.0
        ),
        estimated_cost=_money(estimated_cost),
        estimated_net_matched=_money(estimated_net_matched),
        estimated_profit=_money(estimated_profit),
        estimated_margin=estimated_margin,
        cost_match_units=_money(cost_match_units),
        eligible_cost_units=_money(eligible_cost_units),
        cost_match_rate=cost_match_rate,
        average_orders_per_day=(
            order_count / period_days
            if period_days
            else 0.0
        ),
        average_units_per_order=(
            total_units / order_count
            if order_count
            else 0.0
        ),
        trend=trend,
        statuses=statuses,
        charges=charges,
        products=tuple(products[:100]),
        provinces=provinces,
        insights=tuple(insights),
    )


def get_sales_units_by_sku(
    days: int = 30,
) -> dict[str, float]:
    with _connect() as connection:
        date_from, date_to = _query_period(connection, days)

        if not date_to:
            return {}

        rows = connection.execute(
            """
            SELECT
                UPPER(TRIM(i.sku)) AS sku,
                SUM(i.units) AS units
            FROM sales_items AS i
            JOIN sales_orders AS o
              ON o.order_id = i.order_id
            WHERE date(o.sale_date) BETWEEN ? AND ?
              AND o.net_total > 0
              AND UPPER(o.status_group) <> 'CANCELADA'
            GROUP BY UPPER(TRIM(i.sku))
            """,
            (date_from, date_to),
        ).fetchall()

    return {
        str(row["sku"]): float(row["units"] or 0)
        for row in rows
        if str(row["sku"] or "").strip()
    }
