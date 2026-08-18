from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.services.history_service import HistoryRunSummary


class HistoryPage(QWidget):
    open_requested = Signal(int)
    export_report_requested = Signal(int)
    delete_requested = Signal(int)
    refresh_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        root = QVBoxLayout(self)
        root.setContentsMargins(34, 28, 34, 28)
        root.setSpacing(18)

        header = QHBoxLayout()
        heading = QVBoxLayout()
        heading.setSpacing(4)

        title = QLabel("Historial")
        title.setObjectName("TopTitle")

        subtitle = QLabel(
            "Cada cálculo queda guardado con su estrategia, resultados "
            "y estado de exportación."
        )
        subtitle.setObjectName("TopSubtitle")
        subtitle.setWordWrap(True)

        heading.addWidget(title)
        heading.addWidget(subtitle)

        refresh = QPushButton("Actualizar")
        refresh.setProperty("secondary", True)
        refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh.clicked.connect(self.refresh_requested.emit)

        header.addLayout(heading, 1)
        header.addWidget(refresh, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(header)

        panel = QFrame()
        panel.setObjectName("Panel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(20, 18, 20, 19)
        panel_layout.setSpacing(12)

        self.counter = QLabel("Sin corridas guardadas")
        self.counter.setObjectName("HelperText")
        panel_layout.addWidget(self.counter)

        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels([
            "ID",
            "Fecha",
            "Archivo",
            "Calculados",
            "Aplicar",
            "Revisar",
            "Sin logística",
            "Rent. prom.",
            "Exportaciones",
        ])
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.table.doubleClicked.connect(self._open_selected)

        header_view = self.table.horizontalHeader()
        header_view.setSectionResizeMode(
            0,
            QHeaderView.ResizeMode.ResizeToContents,
        )
        header_view.setSectionResizeMode(
            1,
            QHeaderView.ResizeMode.ResizeToContents,
        )
        header_view.setSectionResizeMode(
            2,
            QHeaderView.ResizeMode.Stretch,
        )
        for column in range(3, 9):
            header_view.setSectionResizeMode(
                column,
                QHeaderView.ResizeMode.ResizeToContents,
            )

        panel_layout.addWidget(self.table, 1)

        buttons = QHBoxLayout()

        self.open_button = QPushButton("Abrir resultados")
        self.open_button.setProperty("primary", True)
        self.open_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_button.clicked.connect(self._open_selected)

        self.report_button = QPushButton("Exportar informe")
        self.report_button.setProperty("secondary", True)
        self.report_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.report_button.clicked.connect(self._export_selected)

        self.delete_button = QPushButton("Eliminar corrida")
        self.delete_button.setProperty("secondary", True)
        self.delete_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_button.clicked.connect(self._delete_selected)

        buttons.addWidget(self.open_button)
        buttons.addWidget(self.report_button)
        buttons.addStretch()
        buttons.addWidget(self.delete_button)

        panel_layout.addLayout(buttons)
        root.addWidget(panel, 1)

        self._update_buttons()

        self.table.itemSelectionChanged.connect(
            self._update_buttons
        )

    def set_runs(
        self,
        runs: list[HistoryRunSummary],
    ) -> None:
        self.table.setRowCount(len(runs))

        for row_index, run in enumerate(runs):
            try:
                parsed = datetime.fromisoformat(
                    run.created_at.replace("Z", "+00:00")
                )
                date_text = parsed.strftime("%d/%m/%Y %H:%M")
            except Exception:
                date_text = run.created_at

            values = [
                str(run.run_id),
                date_text,
                run.source_file or "Stock guardado",
                f"{run.calculated_products:,}".replace(",", "."),
                f"{run.applicable_products:,}".replace(",", "."),
                f"{run.review_products:,}".replace(",", "."),
                f"{run.without_logistics:,}".replace(",", "."),
                f"{run.average_net_margin * 100:.2f} %".replace(".", ","),
                str(run.export_count),
            ]

            for column_index, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(
                    Qt.ItemDataRole.UserRole,
                    run.run_id,
                )

                if column_index in {0, 3, 4, 5, 6, 7, 8}:
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight
                        | Qt.AlignmentFlag.AlignVCenter
                    )

                self.table.setItem(
                    row_index,
                    column_index,
                    item,
                )

        self.counter.setText(
            (
                f"{len(runs):,} corridas guardadas"
                if runs
                else "Sin corridas guardadas"
            ).replace(",", ".")
        )

        if runs:
            self.table.selectRow(0)

        self._update_buttons()

    def selected_run_id(self) -> int | None:
        row = self.table.currentRow()

        if row < 0:
            return None

        item = self.table.item(row, 0)

        if item is None:
            return None

        value = item.data(Qt.ItemDataRole.UserRole)
        return int(value) if value is not None else None

    def _update_buttons(self) -> None:
        enabled = self.selected_run_id() is not None
        self.open_button.setEnabled(enabled)
        self.report_button.setEnabled(enabled)
        self.delete_button.setEnabled(enabled)

    def _open_selected(self, *_args) -> None:
        run_id = self.selected_run_id()
        if run_id is not None:
            self.open_requested.emit(run_id)

    def _export_selected(self) -> None:
        run_id = self.selected_run_id()
        if run_id is not None:
            self.export_report_requested.emit(run_id)

    def _delete_selected(self) -> None:
        run_id = self.selected_run_id()
        if run_id is not None:
            self.delete_requested.emit(run_id)
