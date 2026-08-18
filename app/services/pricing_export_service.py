"""Exportaciones auxiliares del motor de precios."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.core.pricing_engine import PricingRun


@dataclass(slots=True)
class MissingLogisticsRow:
    pn_base: str
    description: str = ""
    variants: set[str] = field(default_factory=set)
    types: set[str] = field(default_factory=set)
    available: float = 0.0
    costs: list[float] = field(default_factory=list)

    @property
    def minimum_cost(self) -> float:
        return min(self.costs) if self.costs else 0.0

    @property
    def maximum_cost(self) -> float:
        return max(self.costs) if self.costs else 0.0


@dataclass(slots=True, frozen=True)
class MissingLogisticsExportResult:
    path: Path
    unique_pns: int
    affected_variants: int


def collect_missing_logistics(
    run: PricingRun,
) -> list[MissingLogisticsRow]:
    grouped: dict[str, MissingLogisticsRow] = {}

    for item in run.items:
        if item.status != "SIN DATOS LOGÍSTICOS":
            continue

        pn_base = str(item.pn_base or "").strip()

        if not pn_base:
            continue

        row = grouped.setdefault(
            pn_base,
            MissingLogisticsRow(
                pn_base=pn_base,
                description=item.description,
            ),
        )

        if not row.description and item.description:
            row.description = item.description

        row.variants.add(item.pn)
        row.types.add(item.item_type)
        row.available = max(row.available, float(item.available or 0))
        row.costs.append(float(item.replacement_cost or 0))

    return [
        grouped[pn]
        for pn in sorted(grouped, key=lambda value: value.casefold())
    ]


def export_missing_logistics_workbook(
    run: PricingRun,
    destination: str | Path,
) -> MissingLogisticsExportResult:
    rows = collect_missing_logistics(run)

    if not rows:
        raise ValueError(
            "La corrida actual no contiene PN sin datos logísticos."
        )

    path = Path(destination)

    if path.suffix.lower() != ".xlsx":
        path = path.with_suffix(".xlsx")

    workbook = Workbook()
    pending = workbook.active
    pending.title = "PENDIENTES LOGISTICA"

    headers = [
        "CODIGO",
        "MARCA",
        "ALTURA",
        "ANCHO",
        "LARGO",
        "PESO FISICO (KG)",
        "DESCRIPCION",
        "VARIANTES AFECTADAS",
        "TIPOS",
        "DISPONIBLE",
        "COSTO MINIMO",
        "COSTO MAXIMO",
        "ESTADO",
        "OBSERVACIONES",
    ]
    pending.append(headers)

    affected_variants = 0

    for row in rows:
        variants = sorted(row.variants)
        affected_variants += len(variants)

        pending.append([
            row.pn_base,
            "",
            "",
            "",
            "",
            "",
            row.description,
            " | ".join(variants),
            " | ".join(sorted(row.types)),
            row.available,
            row.minimum_cost,
            row.maximum_cost,
            "PENDIENTE",
            "Completar peso físico o las tres dimensiones.",
        ])

    instructions = workbook.create_sheet("INSTRUCCIONES")
    instructions_rows = [
        ["COMMERCEFLOW — PN SIN LOGÍSTICA", ""],
        ["PN base únicos", len(rows)],
        ["Variantes afectadas", affected_variants],
        ["", ""],
        ["CÓMO COMPLETAR", "DETALLE"],
        [
            "ALTURA / ANCHO / LARGO",
            "Expresar las tres medidas en centímetros.",
        ],
        [
            "PESO FISICO (KG)",
            "Expresar en kilogramos. Ejemplo: 250 gramos = 0,25.",
        ],
        [
            "MARCA",
            "Opcional.",
        ],
        [
            "IMPORTACIÓN",
            (
                "Una vez completado, guardá el archivo y cargalo desde "
                "Catálogo logístico. CommerceFlow detectará esta misma hoja."
            ),
        ],
        [
            "IMPORTANTE",
            (
                "No modifiques CODIGO. Las columnas informativas pueden "
                "permanecer en el archivo."
            ),
        ],
    ]

    for instruction_row in instructions_rows:
        instructions.append(instruction_row)

    # -----------------------------------------------------------------
    # Estilos
    # -----------------------------------------------------------------
    navy = "0E4E8A"
    light_blue = "EAF2FA"
    edit_yellow = "FFF4CE"
    light_gray = "F5F8FC"
    green = "E7F6EC"
    white = "FFFFFF"
    text_dark = "172B4D"
    muted = "5F6B7A"

    thin_side = Side(style="thin", color="D8E3EF")
    border = Border(
        left=thin_side,
        right=thin_side,
        top=thin_side,
        bottom=thin_side,
    )

    pending.freeze_panes = "A2"
    pending.auto_filter.ref = pending.dimensions
    pending.sheet_view.showGridLines = False
    pending.row_dimensions[1].height = 28

    for cell in pending[1]:
        cell.fill = PatternFill("solid", fgColor=navy)
        cell.font = Font(color=white, bold=True)
        cell.alignment = Alignment(
            horizontal="center",
            vertical="center",
            wrap_text=True,
        )
        cell.border = border

    for row_index in range(2, pending.max_row + 1):
        for column_index in range(1, pending.max_column + 1):
            cell = pending.cell(row_index, column_index)
            cell.border = border
            cell.alignment = Alignment(
                vertical="top",
                wrap_text=True,
            )

            if column_index in {3, 4, 5, 6}:
                cell.fill = PatternFill("solid", fgColor=edit_yellow)
            elif column_index == 13:
                cell.fill = PatternFill("solid", fgColor=green)
            elif row_index % 2 == 0:
                cell.fill = PatternFill("solid", fgColor=light_gray)

        pending.cell(row_index, 1).number_format = "@"
        pending.cell(row_index, 3).number_format = "0.00"
        pending.cell(row_index, 4).number_format = "0.00"
        pending.cell(row_index, 5).number_format = "0.00"
        pending.cell(row_index, 6).number_format = "0.000"
        pending.cell(row_index, 10).number_format = "0.00"
        pending.cell(row_index, 11).number_format = '$ #,##0.00'
        pending.cell(row_index, 12).number_format = '$ #,##0.00'

    column_widths = {
        "A": 18,
        "B": 18,
        "C": 12,
        "D": 12,
        "E": 12,
        "F": 20,
        "G": 36,
        "H": 28,
        "I": 14,
        "J": 13,
        "K": 17,
        "L": 17,
        "M": 14,
        "N": 45,
    }

    for column, width in column_widths.items():
        pending.column_dimensions[column].width = width

    instructions.sheet_view.showGridLines = False
    instructions.column_dimensions["A"].width = 30
    instructions.column_dimensions["B"].width = 85
    instructions.row_dimensions[1].height = 30

    instructions.merge_cells("A1:B1")
    instructions["A1"].fill = PatternFill("solid", fgColor=navy)
    instructions["A1"].font = Font(color=white, bold=True, size=15)
    instructions["A1"].alignment = Alignment(
        horizontal="left",
        vertical="center",
    )

    for row_index in range(2, instructions.max_row + 1):
        for cell in instructions[row_index]:
            cell.border = border
            cell.alignment = Alignment(
                vertical="top",
                wrap_text=True,
            )
            cell.font = Font(color=text_dark)

        if row_index == 5:
            for cell in instructions[row_index]:
                cell.fill = PatternFill("solid", fgColor=navy)
                cell.font = Font(color=white, bold=True)
        elif row_index in {2, 3}:
            instructions.cell(row_index, 1).fill = PatternFill(
                "solid",
                fgColor=light_blue,
            )
            instructions.cell(row_index, 1).font = Font(
                color=text_dark,
                bold=True,
            )
            instructions.cell(row_index, 2).font = Font(
                color=navy,
                bold=True,
            )
        elif row_index % 2 == 0:
            for cell in instructions[row_index]:
                cell.fill = PatternFill("solid", fgColor=light_gray)

    workbook.save(path)

    return MissingLogisticsExportResult(
        path=path,
        unique_pns=len(rows),
        affected_variants=affected_variants,
    )
