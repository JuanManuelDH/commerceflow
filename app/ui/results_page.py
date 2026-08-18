from __future__ import annotations

from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.core.pricing_engine import PricingRun
from app.ui.widgets.stat_card import StatCard


class ResultsPage(QWidget):
    export_missing_requested = Signal()
    export_alephee_requested = Signal()
    export_report_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.run: PricingRun | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(34, 28, 34, 28)
        root.setSpacing(17)

        header = QHBoxLayout()

        heading = QVBoxLayout()
        heading.setSpacing(4)

        title = QLabel("Resultados")
        title.setObjectName("TopTitle")

        self.subtitle = QLabel(
            "Precios calculados con margen de contribución estimado, cargos logísticos "
            "y redondeo comercial."
        )
        self.subtitle.setObjectName("TopSubtitle")
        self.subtitle.setWordWrap(True)

        heading.addWidget(title)
        heading.addWidget(self.subtitle)

        self.export_missing_button = QPushButton(
            "Exportar PN sin logística"
        )
        self.export_missing_button.setProperty("secondary", True)
        self.export_missing_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        self.export_missing_button.setEnabled(False)
        self.export_missing_button.clicked.connect(
            self.export_missing_requested.emit
        )

        self.export_alephee_button = QPushButton("Exportar Alephee")
        self.export_alephee_button.setProperty("primary", True)
        self.export_alephee_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        self.export_alephee_button.setEnabled(False)
        self.export_alephee_button.clicked.connect(
            self.export_alephee_requested.emit
        )

        self.report_button = QPushButton("Informe completo")
        self.report_button.setProperty("secondary", True)
        self.report_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.report_button.setEnabled(False)
        self.report_button.clicked.connect(
            self.export_report_requested.emit
        )

        self.back_button = QPushButton("Volver al resumen")
        self.back_button.setProperty("secondary", True)
        self.back_button.setCursor(Qt.CursorShape.PointingHandCursor)

        header.addLayout(heading, 1)
        header.addWidget(
            self.export_missing_button,
            0,
            Qt.AlignmentFlag.AlignTop,
        )
        header.addWidget(
            self.report_button,
            0,
            Qt.AlignmentFlag.AlignTop,
        )
        header.addWidget(
            self.export_alephee_button,
            0,
            Qt.AlignmentFlag.AlignTop,
        )
        header.addWidget(
            self.back_button,
            0,
            Qt.AlignmentFlag.AlignTop,
        )
        root.addLayout(header)

        cards = QGridLayout()
        cards.setHorizontalSpacing(13)

        self.calculated_card = StatCard(
            "Precios calculados",
            "0",
            "Esperando una corrida.",
        )
        self.apply_card = StatCard(
            "Listos para aplicar",
            "0",
            "Cumplen el objetivo.",
        )
        self.review_card = StatCard(
            "Requieren revisión",
            "0",
            "Logística o margen.",
        )
        self.margin_card = StatCard(
            "Margen estimado promedio",
            "0,00 %",
            "Según la base fiscal seleccionada.",
        )
        self.fiscal_card = StatCard(
            "Saldo IVA del stock",
            "$ 0",
            "Débito menos créditos estimados.",
        )

        for column, card in enumerate([
            self.calculated_card,
            self.apply_card,
            self.review_card,
            self.margin_card,
            self.fiscal_card,
        ]):
            cards.addWidget(card, 0, column)

        root.addLayout(cards)

        panel = QFrame()
        panel.setObjectName("Panel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(20, 18, 20, 19)
        panel_layout.setSpacing(12)

        controls = QHBoxLayout()

        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar PN o descripción…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._apply_filters)

        self.status_filter = QComboBox()
        self.status_filter.addItem("Todos los estados", "")
        self.status_filter.addItem("Aplicar", "APLICAR")
        self.status_filter.addItem(
            "Sin datos logísticos",
            "SIN DATOS LOGÍSTICOS",
        )
        self.status_filter.addItem(
            "Peso fuera de tabla",
            "PESO FUERA DE TABLA",
        )
        self.status_filter.addItem(
            "Margen estimado bajo",
            "RENTABILIDAD BAJA",
        )
        self.status_filter.addItem("No publicar", "NO PUBLICAR")
        self.status_filter.currentIndexChanged.connect(
            self._apply_filters
        )

        self.counter = QLabel("Sin resultados")
        self.counter.setObjectName("HelperText")

        controls.addWidget(self.search, 2)
        controls.addWidget(self.status_filter, 1)
        controls.addWidget(self.counter)
        panel_layout.addLayout(controls)

        self.table = QTableWidget(0, 13)
        self.table.setHorizontalHeaderLabels([
            "PN",
            "Tipo",
            "Descripción",
            "Disponible",
            "Costo bruto",
            "Peso fact.",
            "Cargo logístico",
            "Venta final",
            "Venta neta",
            "Saldo IVA",
            "Publicación",
            "Margen econ.",
            "Margen caja",
        ])
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers
        )
        self.table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        self.table.setSortingEnabled(True)

        header_view = self.table.horizontalHeader()
        header_view.setStretchLastSection(False)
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
        for column in range(3, 13):
            header_view.setSectionResizeMode(
                column,
                QHeaderView.ResizeMode.ResizeToContents,
            )

        panel_layout.addWidget(self.table, 1)
        root.addWidget(panel, 1)

        self.detail = QLabel(
            "Calculá precios desde Resumen para ver el detalle."
        )
        self.detail.setObjectName("HelperText")
        self.detail.setWordWrap(True)
        root.addWidget(self.detail)

    def clear_run(self) -> None:
        self.run = None
        self.subtitle.setText(
            "Precios calculados con margen de contribución estimado, cargos logísticos "
            "y redondeo comercial."
        )
        self.calculated_card.set_value(
            "0",
            "Esperando una corrida.",
        )
        self.apply_card.set_value(
            "0",
            "Cumplen el objetivo.",
        )
        self.review_card.set_value(
            "0",
            "Logística o margen.",
        )
        self.margin_card.set_value(
            "0,00 %",
            "Según la base fiscal seleccionada.",
        )
        self.fiscal_card.set_value(
            "$ 0",
            "Débito menos créditos estimados.",
        )
        self.table.setRowCount(0)
        self.counter.setText("Sin resultados")
        self.detail.setText(
            "Calculá precios desde Resumen para ver el detalle."
        )
        self.export_missing_button.setEnabled(False)
        self.export_missing_button.setText(
            "Exportar PN sin logística"
        )
        self.export_alephee_button.setEnabled(False)
        self.report_button.setEnabled(False)

    def set_run(self, run: PricingRun) -> None:
        self.run = run
        summary = run.summary

        run_text = (
            f"Corrida #{run.run_id}"
            if run.run_id is not None
            else "Corrida actual"
        )
        source_text = run.source_file or "stock actual"
        fiscal_label = (
            "Responsable inscripto · neto de IVA"
            if run.strategy.fiscal_mode == "RESPONSABLE_INSCRIPTO"
            else "Comercial / caja histórica"
        )
        self.subtitle.setText(
            f"{run_text} · {source_text} · {fiscal_label}."
        )

        self.calculated_card.set_value(
            f"{summary.calculated_products:,}".replace(",", "."),
            f"Desde {summary.source_products:,} productos normalizados."
            .replace(",", "."),
        )
        self.apply_card.set_value(
            f"{summary.applicable_products:,}".replace(",", "."),
            "Cumplen margen y logística.",
        )
        self.review_card.set_value(
            f"{summary.review_products:,}".replace(",", "."),
            (
                f"Sin logística: {summary.without_logistics:,} · "
                f"Fuera de tabla: {summary.weight_outside_table:,}"
            ).replace(",", "."),
        )
        margin_basis = (
            "Sobre venta neta sin IVA."
            if run.strategy.fiscal_mode == "RESPONSABLE_INSCRIPTO"
            else "Sobre venta final bruta."
        )
        self.margin_card.set_value(
            f"{summary.average_net_margin * 100:.2f} %".replace(".", ","),
            margin_basis,
        )

        vat_stock = sum(
            item.vat_balance * max(0.0, item.available)
            for item in run.items
        )
        advances_stock = sum(
            item.tax_advances * max(0.0, item.available)
            for item in run.items
        )
        vat_text = (
            f"$ {vat_stock:,.2f}"
            .replace(",", "X")
            .replace(".", ",")
            .replace("X", ".")
        )
        advances_text = (
            f"$ {advances_stock:,.2f}"
            .replace(",", "X")
            .replace(".", ",")
            .replace("X", ".")
        )
        self.fiscal_card.set_value(
            vat_text,
            (
                f"Pagos a cuenta sobre stock: {advances_text}."
                if run.strategy.fiscal_mode == "RESPONSABLE_INSCRIPTO"
                else "No se separa IVA en el modo comercial."
            ),
        )

        self.detail.setText(
            (
                f"Costo por unidad: {summary.with_unit_cost:,} productos · "
                f"Envío: {summary.with_shipping:,} · "
                f"Sin costo: {summary.without_cost:,}. "
                f"Modo fiscal: {fiscal_label}."
            ).replace(",", ".")
        )

        self.export_missing_button.setEnabled(
            summary.without_logistics > 0
        )
        self.export_missing_button.setText(
            (
                f"Exportar {summary.without_logistics:,} sin logística"
                if summary.without_logistics > 0
                else "Sin PN logísticos pendientes"
            ).replace(",", ".")
        )
        self.export_alephee_button.setEnabled(
            summary.applicable_products > 0
        )
        self.report_button.setEnabled(True)

        self._populate_table()
        self.search.clear()
        self.status_filter.setCurrentIndex(0)
        self._apply_filters()

    def _populate_table(self) -> None:
        if self.run is None:
            self.table.setRowCount(0)
            return

        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(self.run.items))

        for row_index, item in enumerate(self.run.items):
            logistics_amount = item.unit_cost_ml + item.shipping_ml
            values = [
                item.pn,
                item.item_type,
                item.description,
                f"{item.available:,.2f}",
                f"$ {item.replacement_cost:,.2f}",
                f"{item.billable_weight_kg:,.2f} kg",
                f"$ {logistics_amount:,.2f}",
                f"$ {item.final_customer_price:,.2f}",
                f"$ {item.sale_net_of_vat:,.2f}",
                f"$ {item.vat_balance:,.2f}",
                f"$ {item.publication_price:,.2f}",
                f"{item.net_margin * 100:.2f} %",
                f"{item.cash_margin_after_advances * 100:.2f} %",
            ]

            for column_index, value in enumerate(values):
                formatted = (
                    value
                    .replace(",", "X")
                    .replace(".", ",")
                    .replace("X", ".")
                )
                cell = QTableWidgetItem(formatted)

                if column_index in {3, 4, 5, 6, 7, 8, 9, 10, 11, 12}:
                    cell.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight
                        | Qt.AlignmentFlag.AlignVCenter
                    )

                cell.setData(
                    Qt.ItemDataRole.UserRole,
                    item.status,
                )
                self.table.setItem(
                    row_index,
                    column_index,
                    cell,
                )

        self.table.setSortingEnabled(True)

    def _apply_filters(self) -> None:
        search_text = self.search.text().strip().casefold()
        selected_status = str(
            self.status_filter.currentData() or ""
        )
        visible = 0

        for row in range(self.table.rowCount()):
            pn = (
                self.table.item(row, 0).text().casefold()
                if self.table.item(row, 0)
                else ""
            )
            description = (
                self.table.item(row, 2).text().casefold()
                if self.table.item(row, 2)
                else ""
            )
            status = (
                str(
                    self.table.item(row, 0).data(
                        Qt.ItemDataRole.UserRole
                    )
                )
                if self.table.item(row, 0)
                else ""
            )

            matches_search = (
                not search_text
                or search_text in pn
                or search_text in description
            )
            matches_status = (
                not selected_status
                or status == selected_status
            )

            show = matches_search and matches_status
            self.table.setRowHidden(row, not show)

            if show:
                visible += 1

        self.counter.setText(
            f"{visible:,} resultados visibles".replace(",", ".")
        )
