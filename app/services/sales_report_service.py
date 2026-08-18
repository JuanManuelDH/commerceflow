"""Exportación del análisis de ventas Mercado Libre sin datos personales."""

from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import (
    Alignment,
    Border,
    Font,
    PatternFill,
    Side,
)
from openpyxl.utils import get_column_letter

from app.services.sales_service import SalesAnalytics


def export_sales_analysis(
    analytics: SalesAnalytics,
    destination: str | Path,
) -> Path:
    if not analytics.configured:
        raise ValueError(
            "No hay ventas importadas para exportar."
        )

    path = Path(destination)

    if path.suffix.lower() != ".xlsx":
        path = path.with_suffix(".xlsx")

    path.parent.mkdir(parents=True, exist_ok=True)

    workbook = Workbook()
    summary = workbook.active
    summary.title = "RESUMEN"

    summary_rows = [
        ["MÉTRICA", "VALOR"],
        ["Período desde", analytics.date_from],
        ["Período hasta", analytics.date_to],
        ["Días", analytics.period_days],
        ["Operaciones financieras", analytics.order_count],
        ["Operaciones con liquidación", analytics.settled_order_count],
        ["Líneas de producto", analytics.item_lines],
        ["Unidades", analytics.units],
        ["Venta bruta reportada", analytics.gross_attempted],
        ["Productos con liquidación", analytics.gross_product],
        ["Venta revertida o sin liquidación", analytics.reversed_gross],
        ["Neto liquidado por ML", analytics.net_settlement],
        ["Impacto total ML", analytics.marketplace_retention],
        ["Impacto total ML %", analytics.marketplace_retention_rate],
        ["Ticket promedio", analytics.average_ticket],
        ["Cargo por venta", analytics.sale_fee],
        ["Cargo por venta efectivo %", analytics.effective_commission_rate],
        ["Costo fijo", analytics.fixed_cost],
        ["Costo de cuotas", analytics.installment_cost],
        ["Costo de cuotas efectivo %", analytics.effective_installment_rate],
        ["Costo de envío bruto", analytics.shipping_cost],
        ["Costo de envío neto", analytics.net_shipping_cost],
        ["Costo de envío neto %", analytics.effective_net_shipping_rate],
        ["Impuestos", analytics.taxes],
        ["Impuestos efectivos %", analytics.effective_tax_rate],
        ["Reembolsos al comprador", analytics.buyer_refunds],
        ["Ajustes favorables", analytics.favorable_adjustments],
        ["Operaciones afectadas", analytics.adverse_orders],
        ["Tasa de operaciones afectadas", analytics.adverse_rate],
        ["Venta bruta afectada", analytics.affected_gross],
        ["Órdenes con cuotas", analytics.installment_orders],
        ["Participación de cuotas", analytics.installment_share],
        ["Órdenes Full", analytics.full_orders],
        ["Participación Full", analytics.full_share],
        ["Costo de reposición estimado", analytics.estimated_cost],
        ["Neto ML con costo cruzado", analytics.estimated_net_matched],
        ["Utilidad estimada sobre neto cubierto", analytics.estimated_profit],
        ["Margen estimado", analytics.estimated_margin],
        ["Cobertura de costos", analytics.cost_match_rate],
        ["Operaciones por día", analytics.average_orders_per_day],
        ["Unidades por operación", analytics.average_units_per_order],
    ]

    for row in summary_rows:
        summary.append(row)

    trend = workbook.create_sheet("EVOLUCION")
    trend.append([
        "FECHA",
        "VENTA BRUTA",
        "NETO ML",
        "OPERACIONES",
        "UNIDADES",
    ])
    for point in analytics.trend:
        trend.append([
            point.date,
            point.gross_product,
            point.net_settlement,
            point.orders,
            point.units,
        ])

    charges = workbook.create_sheet("CARGOS")
    charges.append(["CARGO", "IMPORTE", "% VENTA"])
    for charge in analytics.charges:
        charges.append([
            charge.label,
            charge.amount,
            charge.rate,
        ])

    statuses = workbook.create_sheet("ESTADOS")
    statuses.append([
        "ESTADO",
        "OPERACIONES",
        "VENTA BRUTA",
        "PARTICIPACION",
    ])
    for status in analytics.statuses:
        statuses.append([
            status.label,
            status.count,
            status.amount,
            status.share,
        ])

    products = workbook.create_sheet("PRODUCTOS")
    products.append([
        "SKU",
        "PRODUCTO",
        "UNIDADES",
        "OPERACIONES",
        "VENTA BRUTA",
        "NETO ML",
        "COSTO ESTIMADO",
        "UTILIDAD ESTIMADA",
        "MARGEN ESTIMADO",
        "COSTO CRUZADO",
    ])
    for product in analytics.products:
        products.append([
            product.sku,
            product.title,
            product.units,
            product.orders,
            product.gross_product,
            product.net_settlement,
            product.estimated_cost,
            product.estimated_profit,
            product.estimated_margin,
            "SÍ" if product.cost_matched else "NO",
        ])

    provinces = workbook.create_sheet("PROVINCIAS")
    provinces.append([
        "PROVINCIA",
        "OPERACIONES",
        "VENTA BRUTA",
        "PARTICIPACION",
    ])
    for province in analytics.provinces:
        provinces.append([
            province.label,
            province.count,
            province.amount,
            province.share,
        ])

    insights = workbook.create_sheet("INSIGHTS")
    insights.append(["NIVEL", "HALLAZGO", "DETALLE"])
    for insight in analytics.insights:
        insights.append([
            insight.level.upper(),
            insight.title,
            insight.detail,
        ])

    navy = "0E4E8A"
    white = "FFFFFF"
    light = "F5F8FC"
    warning = "FFF4CE"
    success = "E7F6EC"
    info = "EAF2FA"
    thin = Side(style="thin", color="D8E3EF")
    border = Border(
        left=thin,
        right=thin,
        top=thin,
        bottom=thin,
    )

    for sheet in workbook.worksheets:
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        sheet.sheet_view.showGridLines = False
        sheet.row_dimensions[1].height = 28

        for cell in sheet[1]:
            cell.fill = PatternFill("solid", fgColor=navy)
            cell.font = Font(color=white, bold=True)
            cell.alignment = Alignment(
                horizontal="center",
                vertical="center",
                wrap_text=True,
            )
            cell.border = border

        for row_index in range(2, sheet.max_row + 1):
            for cell in sheet[row_index]:
                cell.border = border
                cell.alignment = Alignment(
                    vertical="top",
                    wrap_text=True,
                )
                if row_index % 2 == 0:
                    cell.fill = PatternFill(
                        "solid",
                        fgColor=light,
                    )

    for row_index in range(2, insights.max_row + 1):
        level = str(insights.cell(row_index, 1).value or "")
        fill = (
            warning
            if level == "WARNING"
            else success if level == "OK" else info
        )
        for cell in insights[row_index]:
            cell.fill = PatternFill("solid", fgColor=fill)

    summary.column_dimensions["A"].width = 38
    summary.column_dimensions["B"].width = 26
    trend.column_dimensions["A"].width = 15
    charges.column_dimensions["A"].width = 30
    statuses.column_dimensions["A"].width = 24
    products.column_dimensions["A"].width = 20
    products.column_dimensions["B"].width = 55
    provinces.column_dimensions["A"].width = 28
    insights.column_dimensions["A"].width = 15
    insights.column_dimensions["B"].width = 34
    insights.column_dimensions["C"].width = 95

    for sheet in (trend, charges, statuses, products, provinces):
        for column in range(1, sheet.max_column + 1):
            letter = get_column_letter(column)
            if sheet.column_dimensions[letter].width is None:
                sheet.column_dimensions[letter].width = 18

    percentage_summary_rows = {
        14,
        17,
        20,
        23,
        25,
        29,
        32,
        34,
        37,
        38,
    }
    money_summary_rows = {
        9,
        10,
        11,
        12,
        13,
        15,
        16,
        18,
        19,
        21,
        22,
        24,
        26,
        27,
        30,
        35,
        36,
    }

    for row_index in percentage_summary_rows:
        summary.cell(row_index, 2).number_format = "0.00%"

    for row_index in money_summary_rows:
        summary.cell(row_index, 2).number_format = '$ #,##0.00'

    for row_index in range(2, trend.max_row + 1):
        trend.cell(row_index, 2).number_format = '$ #,##0.00'
        trend.cell(row_index, 3).number_format = '$ #,##0.00'

    for row_index in range(2, charges.max_row + 1):
        charges.cell(row_index, 2).number_format = '$ #,##0.00'
        charges.cell(row_index, 3).number_format = "0.00%"

    for row_index in range(2, statuses.max_row + 1):
        statuses.cell(row_index, 3).number_format = '$ #,##0.00'
        statuses.cell(row_index, 4).number_format = "0.00%"

    for row_index in range(2, products.max_row + 1):
        for column in range(5, 9):
            products.cell(row_index, column).number_format = '$ #,##0.00'
        products.cell(row_index, 9).number_format = "0.00%"

    for row_index in range(2, provinces.max_row + 1):
        provinces.cell(row_index, 3).number_format = '$ #,##0.00'
        provinces.cell(row_index, 4).number_format = "0.00%"

    workbook.save(path)
    return path
