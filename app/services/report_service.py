"""Informe completo y auditable de una corrida de precios."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.core.pricing_engine import PricingRun


def export_pricing_report(
    run: PricingRun,
    destination: str | Path,
) -> Path:
    path = Path(destination)

    if path.suffix.lower() != ".xlsx":
        path = path.with_suffix(".xlsx")

    path.parent.mkdir(parents=True, exist_ok=True)

    workbook = Workbook()
    summary_sheet = workbook.active
    summary_sheet.title = "RESUMEN"

    summary = run.summary
    summary_rows = [
        ["CONCEPTO", "VALOR"],
        ["ID corrida", run.run_id or ""],
        ["Fecha", run.created_at],
        ["Archivo de stock", run.source_file],
        ["Hoja de stock", run.source_sheet],
        ["Productos fuente", summary.source_products],
        ["Precios calculados", summary.calculated_products],
        ["Listos para aplicar", summary.applicable_products],
        ["Requieren revisión", summary.review_products],
        ["Sin costo", summary.without_cost],
        ["Con costo por unidad", summary.with_unit_cost],
        ["Con envío", summary.with_shipping],
        ["Sin datos logísticos", summary.without_logistics],
        ["Peso fuera de tabla", summary.weight_outside_table],
        ["Margen estimado bajo", summary.low_margin],
        ["Margen de contribución estimado promedio", summary.average_net_margin],
        ["Precio publicación promedio", summary.average_publication_price],
        ["Contribución estimada sobre stock", summary.net_profit_stock],
        ["Valor final del stock", summary.publishable_stock_value],
    ]

    for row in summary_rows:
        summary_sheet.append(row)

    strategy_sheet = workbook.create_sheet("ESTRATEGIA")
    strategy_sheet.append(["PARÁMETRO", "VALOR"])

    for key, value in asdict(run.strategy).items():
        strategy_sheet.append([
            key.replace("_", " ").upper(),
            value,
        ])

    prices = workbook.create_sheet("PRECIOS")
    headers = list(run.items[0].as_row().keys()) if run.items else []
    prices.append(headers)

    for item in run.items:
        row = item.as_row()
        prices.append([row.get(header) for header in headers])

    review = workbook.create_sheet("REVISAR")
    review.append(headers)

    for item in run.items:
        if item.status == "APLICAR":
            continue
        row = item.as_row()
        review.append([row.get(header) for header in headers])

    navy = "0E4E8A"
    white = "FFFFFF"
    light = "F5F8FC"
    warning = "FFF4CE"
    thin_side = Side(style="thin", color="D8E3EF")
    border = Border(
        left=thin_side,
        right=thin_side,
        top=thin_side,
        bottom=thin_side,
    )

    for sheet in workbook.worksheets:
        sheet.freeze_panes = "A2"
        sheet.sheet_view.showGridLines = False

        if sheet.max_column > 0:
            sheet.auto_filter.ref = sheet.dimensions

        for cell in sheet[1]:
            cell.fill = PatternFill("solid", fgColor=navy)
            cell.font = Font(color=white, bold=True)
            cell.alignment = Alignment(
                horizontal="center",
                vertical="center",
                wrap_text=True,
            )
            cell.border = border

    for row_index in range(2, summary_sheet.max_row + 1):
        for cell in summary_sheet[row_index]:
            cell.border = border
            cell.alignment = Alignment(
                vertical="top",
                wrap_text=True,
            )
            if row_index % 2 == 0:
                cell.fill = PatternFill("solid", fgColor=light)

    for row_index in range(2, strategy_sheet.max_row + 1):
        for cell in strategy_sheet[row_index]:
            cell.border = border
            cell.alignment = Alignment(
                vertical="top",
                wrap_text=True,
            )
            if row_index % 2 == 0:
                cell.fill = PatternFill("solid", fgColor=light)

    for row_index in range(2, review.max_row + 1):
        for cell in review[row_index]:
            cell.fill = PatternFill("solid", fgColor=warning)
            cell.border = border
            cell.alignment = Alignment(
                vertical="top",
                wrap_text=True,
            )

    # PRECIOS puede tener miles de filas: formatear únicamente columnas clave.
    prices.column_dimensions["A"].width = 22
    prices.column_dimensions["B"].width = 18
    prices.column_dimensions["D"].width = 42
    review.column_dimensions["A"].width = 22
    review.column_dimensions["D"].width = 42

    for sheet in (prices, review):
        for index, header in enumerate(headers, start=1):
            width = 18
            if header in {"DESCRIPCIÓN", "OBSERVACIÓN"}:
                width = 45
            elif header in {"BANDA LOGÍSTICA", "ESTADO LOGÍSTICA"}:
                width = 28
            elif header in {"PN", "PN BASE"}:
                width = 20
            sheet.column_dimensions[
                get_column_letter(index)
            ].width = width

    summary_sheet.column_dimensions["A"].width = 35
    summary_sheet.column_dimensions["B"].width = 55
    strategy_sheet.column_dimensions["A"].width = 38
    strategy_sheet.column_dimensions["B"].width = 28

    # Formatos numéricos del resumen.
    summary_sheet["B16"].number_format = "0.00%"
    summary_sheet["B17"].number_format = '$ #,##0.00'
    summary_sheet["B18"].number_format = '$ #,##0.00'
    summary_sheet["B19"].number_format = '$ #,##0.00'

    workbook.save(path)
    return path
