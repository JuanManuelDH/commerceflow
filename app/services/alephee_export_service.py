"""Exportador Alephee confirmado para CommerceFlow.

Formato exacto:
PN | MERCADO LIBRE | DISPONIBLE

- PN conserva la variante calculada: PN normal o E/PN.
- MERCADO LIBRE usa el precio de publicación calculado.
- DISPONIBLE usa la disponibilidad acumulada del PN base:
  stock normal + stock equalizado.
- Solo se exportan filas con estado APLICAR.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from app.core.pricing_engine import PricingRun


ALEPHEE_HEADERS = (
    "PN",
    "MERCADO LIBRE",
    "DISPONIBLE",
)


@dataclass(slots=True, frozen=True)
class AlepheeExportRow:
    pn: str
    marketplace_price: float
    available: float


@dataclass(slots=True, frozen=True)
class AlepheeBuildResult:
    rows: tuple[AlepheeExportRow, ...]
    exported_count: int
    skipped_count: int
    duplicate_pns: tuple[str, ...]


@dataclass(slots=True, frozen=True)
class AlepheeExportResult:
    path: Path
    exported_count: int
    skipped_count: int


def _safe_pn(value: object) -> str:
    text = str(value or "").strip()

    # Evita que Excel interprete un PN como fórmula.
    if text.startswith(("=", "+", "-", "@")):
        return "'" + text

    return text


def build_alephee_rows(
    run: PricingRun,
) -> AlepheeBuildResult:
    rows: list[AlepheeExportRow] = []
    skipped = 0
    seen: set[str] = set()
    duplicates: set[str] = set()

    for item in run.items:
        if item.status != "APLICAR":
            skipped += 1
            continue

        pn = _safe_pn(item.pn)

        if not pn or item.publication_price <= 0:
            skipped += 1
            continue

        if pn in seen:
            duplicates.add(pn)
            continue

        seen.add(pn)
        rows.append(
            AlepheeExportRow(
                pn=pn,
                marketplace_price=float(
                    round(item.publication_price)
                ),
                # El normalizador ya acumuló la disponibilidad de
                # normal + equalizado en el PN base. El motor conserva
                # ese total en ambas variantes calculadas.
                available=max(0.0, float(item.available or 0)),
            )
        )

    return AlepheeBuildResult(
        rows=tuple(rows),
        exported_count=len(rows),
        skipped_count=skipped,
        duplicate_pns=tuple(sorted(duplicates)),
    )


def export_alephee_workbook(
    run: PricingRun,
    destination: str | Path,
) -> AlepheeExportResult:
    build = build_alephee_rows(run)

    if build.duplicate_pns:
        sample = ", ".join(build.duplicate_pns[:10])
        raise ValueError(
            "La corrida contiene PN duplicados para Alephee. "
            f"Ejemplos: {sample}"
        )

    if not build.rows:
        raise ValueError(
            "No hay productos con estado APLICAR para exportar."
        )

    path = Path(destination)

    if path.suffix.lower() != ".xlsx":
        path = path.with_suffix(".xlsx")

    path.parent.mkdir(parents=True, exist_ok=True)

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "ALEPHEE"
    sheet.append(list(ALEPHEE_HEADERS))

    for row in build.rows:
        sheet.append([
            row.pn,
            int(row.marketplace_price),
            row.available,
        ])

    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    sheet.sheet_view.showGridLines = False
    sheet.row_dimensions[1].height = 28

    navy = "0E4E8A"
    white = "FFFFFF"
    light = "F5F8FC"
    thin_side = Side(style="thin", color="D8E3EF")
    border = Border(
        left=thin_side,
        right=thin_side,
        top=thin_side,
        bottom=thin_side,
    )

    for cell in sheet[1]:
        cell.fill = PatternFill("solid", fgColor=navy)
        cell.font = Font(color=white, bold=True)
        cell.alignment = Alignment(
            horizontal="center",
            vertical="center",
        )
        cell.border = border

    for row_index in range(2, sheet.max_row + 1):
        for column_index in range(1, 4):
            cell = sheet.cell(row_index, column_index)
            cell.border = border
            cell.alignment = Alignment(
                vertical="center",
                horizontal=(
                    "right" if column_index in {2, 3} else "left"
                ),
            )

            if row_index % 2 == 0:
                cell.fill = PatternFill(
                    "solid",
                    fgColor=light,
                )

        sheet.cell(row_index, 1).number_format = "@"
        sheet.cell(row_index, 2).number_format = "0"
        sheet.cell(row_index, 3).number_format = "0.00"

    sheet.column_dimensions["A"].width = 24
    sheet.column_dimensions["B"].width = 22
    sheet.column_dimensions["C"].width = 18

    workbook.save(path)

    return AlepheeExportResult(
        path=path,
        exported_count=build.exported_count,
        skipped_count=build.skipped_count,
    )
