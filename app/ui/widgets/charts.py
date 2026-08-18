from __future__ import annotations

from dataclasses import dataclass
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import QWidget


NAVY = QColor("#3555C6")
BLUE = QColor("#3C8DCE")
LIGHT_BLUE = QColor("#E1EBF7")
GRID = QColor("#DFE6F0")
TEXT = QColor("#22344E")
MUTED = QColor("#718096")
GREEN = QColor("#20A78F")
AMBER = QColor("#DA983B")
RED = QColor("#D65D73")
PALETTE = (
    QColor("#3555C6"),
    QColor("#27AFA3"),
    QColor("#8069D9"),
    QColor("#E2A246"),
    QColor("#D65D73"),
    QColor("#3C8DCE"),
)


def compact_number(value: float, currency: bool = False) -> str:
    absolute = abs(float(value))
    prefix = "$ " if currency else ""

    if absolute >= 1_000_000_000:
        return f"{prefix}{value / 1_000_000_000:.1f}B".replace(".", ",")

    if absolute >= 1_000_000:
        return f"{prefix}{value / 1_000_000:.1f}M".replace(".", ",")

    if absolute >= 1_000:
        return f"{prefix}{value / 1_000:.1f}k".replace(".", ",")

    if abs(value - round(value)) < 0.001:
        return f"{prefix}{value:,.0f}".replace(",", ".")

    return (
        f"{prefix}{value:,.1f}"
        .replace(",", "X")
        .replace(".", ",")
        .replace("X", ".")
    )


class HorizontalBarChart(QWidget):
    def __init__(
        self,
        parent=None,
        *,
        currency: bool = False,
        percent: bool = False,
    ) -> None:
        super().__init__(parent)
        self.currency = currency
        self.percent = percent
        self.data: list[tuple[str, float]] = []
        self.setMinimumHeight(220)

    def set_data(
        self,
        data: list[tuple[str, float]],
    ) -> None:
        self.data = list(data)
        self.setMinimumHeight(max(190, 38 * len(self.data) + 30))
        self.update()

    def _format(self, value: float) -> str:
        if self.percent:
            return f"{value * 100:.1f} %".replace(".", ",")
        return compact_number(value, self.currency)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = self.rect().adjusted(8, 8, -8, -8)

        if not self.data:
            painter.setPen(MUTED)
            painter.drawText(
                rect,
                Qt.AlignmentFlag.AlignCenter,
                "Sin datos para mostrar",
            )
            return

        max_value = max(abs(value) for _, value in self.data) or 1
        label_width = min(210, max(105, int(rect.width() * 0.34)))
        value_width = 88
        chart_left = rect.left() + label_width
        chart_right = rect.right() - value_width
        chart_width = max(20, chart_right - chart_left)
        row_height = rect.height() / len(self.data)

        font = QFont(self.font())
        font.setPointSize(9)
        painter.setFont(font)

        for index, (label, value) in enumerate(self.data):
            center_y = rect.top() + row_height * index + row_height / 2
            bar_height = min(14, row_height * 0.45)
            label_rect = QRectF(
                rect.left(),
                center_y - row_height / 2,
                label_width - 10,
                row_height,
            )
            painter.setPen(TEXT)
            painter.drawText(
                label_rect,
                Qt.AlignmentFlag.AlignLeft
                | Qt.AlignmentFlag.AlignVCenter,
                label[:34],
            )

            track = QRectF(
                chart_left,
                center_y - bar_height / 2,
                chart_width,
                bar_height,
            )
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#EAF0F6"))
            painter.drawRoundedRect(track, 5, 5)

            width = chart_width * abs(value) / max_value
            bar = QRectF(
                chart_left,
                center_y - bar_height / 2,
                width,
                bar_height,
            )
            painter.setBrush(PALETTE[index % len(PALETTE)])
            painter.drawRoundedRect(bar, 5, 5)

            value_rect = QRectF(
                chart_right + 8,
                center_y - row_height / 2,
                value_width - 8,
                row_height,
            )
            painter.setPen(TEXT)
            painter.drawText(
                value_rect,
                Qt.AlignmentFlag.AlignRight
                | Qt.AlignmentFlag.AlignVCenter,
                self._format(value),
            )


class DonutChart(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.data: list[tuple[str, float]] = []
        self.center_text = ""
        self.setMinimumHeight(250)

    def set_data(
        self,
        data: list[tuple[str, float]],
        center_text: str = "",
    ) -> None:
        self.data = [
            (label, max(0.0, float(value)))
            for label, value in data
            if float(value) > 0
        ]
        self.center_text = center_text
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(8, 8, -8, -8)

        if not self.data:
            painter.setPen(MUTED)
            painter.drawText(
                rect,
                Qt.AlignmentFlag.AlignCenter,
                "Sin datos para mostrar",
            )
            return

        total = sum(value for _, value in self.data)
        side = min(rect.height() - 10, rect.width() * 0.48)
        donut_rect = QRectF(
            rect.left(),
            rect.center().y() - side / 2,
            side,
            side,
        )

        start = 90 * 16
        painter.setPen(Qt.PenStyle.NoPen)

        for index, (_, value) in enumerate(self.data):
            span = -int(360 * 16 * value / total)
            painter.setBrush(PALETTE[index % len(PALETTE)])
            painter.drawPie(donut_rect, start, span)
            start += span

        inner = donut_rect.adjusted(
            side * 0.24,
            side * 0.24,
            -side * 0.24,
            -side * 0.24,
        )
        painter.setBrush(QColor("#FBFCFF"))
        painter.drawEllipse(inner)

        center_font = QFont(self.font())
        center_font.setPointSize(14)
        center_font.setBold(True)
        painter.setFont(center_font)
        painter.setPen(NAVY)
        painter.drawText(
            inner,
            Qt.AlignmentFlag.AlignCenter,
            self.center_text or compact_number(total),
        )

        legend_left = donut_rect.right() + 22
        legend_width = rect.right() - legend_left
        row_height = 28
        legend_top = rect.center().y() - len(self.data) * row_height / 2

        label_font = QFont(self.font())
        label_font.setPointSize(9)
        painter.setFont(label_font)

        for index, (label, value) in enumerate(self.data):
            y = legend_top + index * row_height
            painter.setBrush(PALETTE[index % len(PALETTE)])
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(
                QRectF(legend_left, y + 7, 12, 12),
                3,
                3,
            )
            painter.setPen(TEXT)
            painter.drawText(
                QRectF(
                    legend_left + 20,
                    y,
                    max(20, legend_width - 85),
                    row_height,
                ),
                Qt.AlignmentFlag.AlignLeft
                | Qt.AlignmentFlag.AlignVCenter,
                label,
            )
            painter.setPen(MUTED)
            painter.drawText(
                QRectF(
                    rect.right() - 75,
                    y,
                    75,
                    row_height,
                ),
                Qt.AlignmentFlag.AlignRight
                | Qt.AlignmentFlag.AlignVCenter,
                f"{value / total * 100:.1f} %".replace(".", ","),
            )


class LineChart(QWidget):
    def __init__(
        self,
        parent=None,
        *,
        currency: bool = True,
    ) -> None:
        super().__init__(parent)
        self.currency = currency
        self.labels: list[str] = []
        self.series: list[
            tuple[str, list[float], QColor]
        ] = []
        self.setMinimumHeight(310)

    def set_data(
        self,
        labels: list[str],
        series: list[tuple[str, list[float]]],
    ) -> None:
        self.labels = list(labels)
        self.series = [
            (
                name,
                [float(value) for value in values],
                PALETTE[index % len(PALETTE)],
            )
            for index, (name, values) in enumerate(series)
        ]
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(12, 12, -12, -12)

        values = [
            value
            for _, series, _ in self.series
            for value in series
        ]

        if not self.labels or not values:
            painter.setPen(MUTED)
            painter.drawText(
                rect,
                Qt.AlignmentFlag.AlignCenter,
                "Sin datos para mostrar",
            )
            return

        legend_height = 30
        plot = rect.adjusted(68, legend_height + 5, -18, -38)
        min_value = min(0.0, min(values))
        max_value = max(values)

        if math.isclose(max_value, min_value):
            max_value = min_value + 1

        painter.setPen(QPen(GRID, 1))

        for step in range(5):
            y = plot.bottom() - plot.height() * step / 4
            painter.drawLine(
                QPointF(plot.left(), y),
                QPointF(plot.right(), y),
            )
            value = min_value + (max_value - min_value) * step / 4
            painter.setPen(MUTED)
            label = compact_number(value, self.currency)
            painter.drawText(
                QRectF(rect.left(), y - 9, 58, 18),
                Qt.AlignmentFlag.AlignRight
                | Qt.AlignmentFlag.AlignVCenter,
                label,
            )
            painter.setPen(QPen(GRID, 1))

        count = len(self.labels)
        x_step = plot.width() / max(1, count - 1)

        tick_indexes = sorted(
            set(
                [
                    0,
                    count - 1,
                    *[
                        round(index * (count - 1) / 4)
                        for index in range(1, 4)
                    ],
                ]
            )
        )

        painter.setPen(MUTED)
        for index in tick_indexes:
            x = plot.left() + x_step * index
            painter.drawText(
                QRectF(x - 35, plot.bottom() + 8, 70, 20),
                Qt.AlignmentFlag.AlignCenter,
                self.labels[index],
            )

        for name_index, (name, series, color) in enumerate(self.series):
            if not series:
                continue

            path = QPainterPath()

            for index, value in enumerate(series):
                x = plot.left() + x_step * index
                y = plot.bottom() - (
                    (value - min_value)
                    / (max_value - min_value)
                    * plot.height()
                )

                if index == 0:
                    path.moveTo(x, y)
                else:
                    path.lineTo(x, y)

            painter.setPen(QPen(color, 2.3))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)

            for index, value in enumerate(series):
                if count > 40 and index % 3:
                    continue
                x = plot.left() + x_step * index
                y = plot.bottom() - (
                    (value - min_value)
                    / (max_value - min_value)
                    * plot.height()
                )
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color)
                painter.drawEllipse(QPointF(x, y), 3, 3)

            legend_x = plot.left() + name_index * 150
            painter.setBrush(color)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(
                QRectF(legend_x, rect.top() + 8, 18, 5),
                2,
                2,
            )
            painter.setPen(TEXT)
            painter.drawText(
                QRectF(
                    legend_x + 25,
                    rect.top(),
                    120,
                    22,
                ),
                Qt.AlignmentFlag.AlignLeft
                | Qt.AlignmentFlag.AlignVCenter,
                name,
            )


class BreakdownChart(QWidget):
    def __init__(self, parent=None, *, compact: bool = False) -> None:
        super().__init__(parent)
        self.compact = compact
        self.data: list[tuple[str, float, bool]] = []
        self.setMinimumHeight(280 if compact else 360)

    def set_data(
        self,
        data: list[tuple[str, float, bool]],
    ) -> None:
        self.data = list(data)
        if self.compact:
            self.setMinimumHeight(max(270, len(self.data) * 22 + 18))
        else:
            self.setMinimumHeight(max(300, len(self.data) * 38 + 25))
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(10, 10, -10, -10)

        if not self.data:
            painter.setPen(MUTED)
            painter.drawText(
                rect,
                Qt.AlignmentFlag.AlignCenter,
                "Ingresá una venta para ver el desglose",
            )
            return

        max_value = max(abs(value) for _, value, _ in self.data) or 1
        label_width = min(220, int(rect.width() * 0.36))
        value_width = 100
        chart_left = rect.left() + label_width
        chart_width = rect.width() - label_width - value_width
        row_height = rect.height() / len(self.data)

        for index, (label, value, positive) in enumerate(self.data):
            y = rect.top() + row_height * index
            painter.setPen(TEXT)
            painter.drawText(
                QRectF(rect.left(), y, label_width - 8, row_height),
                Qt.AlignmentFlag.AlignLeft
                | Qt.AlignmentFlag.AlignVCenter,
                label,
            )

            track = QRectF(
                chart_left,
                y + row_height * 0.32,
                chart_width,
                row_height * 0.36,
            )
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#EAF0F6"))
            painter.drawRoundedRect(track, 5, 5)

            width = chart_width * abs(value) / max_value
            bar = QRectF(
                chart_left,
                y + row_height * 0.32,
                width,
                row_height * 0.36,
            )
            painter.setBrush(GREEN if positive else RED)
            painter.drawRoundedRect(bar, 5, 5)

            painter.setPen(GREEN if positive else RED)
            sign = "" if positive else "−"
            painter.drawText(
                QRectF(
                    chart_left + chart_width + 8,
                    y,
                    value_width - 8,
                    row_height,
                ),
                Qt.AlignmentFlag.AlignRight
                | Qt.AlignmentFlag.AlignVCenter,
                f"{sign}{compact_number(abs(value), True)}",
            )
