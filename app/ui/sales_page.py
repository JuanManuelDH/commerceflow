from __future__ import annotations

from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.services.sales_service import SalesAnalytics
from app.ui.widgets.charts import (
    DonutChart,
    HorizontalBarChart,
    LineChart,
)
from app.ui.widgets.stat_card import StatCard


def _money(value: float) -> str:
    return (
        f"$ {value:,.0f}"
        .replace(",", ".")
    )


def _number(value: float) -> str:
    return f"{value:,.0f}".replace(",", ".")


class SalesDashboardPage(QWidget):
    import_requested = Signal()
    export_requested = Signal()
    period_changed = Signal(int)
    refresh_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.analytics: SalesAnalytics | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(34, 28, 34, 32)
        root.setSpacing(18)

        header = QHBoxLayout()
        heading = QVBoxLayout()
        heading.setSpacing(4)

        title = QLabel("Ventas Mercado Libre")
        title.setObjectName("TopTitle")

        self.subtitle = QLabel(
            "Importá el resumen oficial de ventas para medir cargos, "
            "rotación, devoluciones y rentabilidad estimada."
        )
        self.subtitle.setObjectName("TopSubtitle")
        self.subtitle.setWordWrap(True)

        heading.addWidget(title)
        heading.addWidget(self.subtitle)

        self.period_combo = QComboBox()
        self.period_combo.addItem("Últimos 30 días", 30)
        self.period_combo.addItem("Últimos 60 días", 60)
        self.period_combo.addItem("Últimos 90 días", 90)
        self.period_combo.addItem("Todo el historial", 0)
        self.period_combo.setCurrentIndex(1)
        self.period_combo.currentIndexChanged.connect(
            self._emit_period
        )

        refresh = QPushButton("Actualizar")
        refresh.setProperty("secondary", True)
        refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh.clicked.connect(self.refresh_requested.emit)

        export_button = QPushButton("Exportar análisis")
        export_button.setProperty("secondary", True)
        export_button.setCursor(Qt.CursorShape.PointingHandCursor)
        export_button.clicked.connect(self.export_requested.emit)

        import_button = QPushButton("Importar resumen ML")
        import_button.setProperty("primary", True)
        import_button.setCursor(Qt.CursorShape.PointingHandCursor)
        import_button.clicked.connect(self.import_requested.emit)

        header.addLayout(heading, 1)
        header.addWidget(
            self.period_combo,
            0,
            Qt.AlignmentFlag.AlignTop,
        )
        header.addWidget(refresh, 0, Qt.AlignmentFlag.AlignTop)
        header.addWidget(
            export_button,
            0,
            Qt.AlignmentFlag.AlignTop,
        )
        header.addWidget(
            import_button,
            0,
            Qt.AlignmentFlag.AlignTop,
        )
        root.addLayout(header)

        self.privacy_notice = QFrame()
        self.privacy_notice.setObjectName("StrategyNotice")
        privacy_layout = QHBoxLayout(self.privacy_notice)
        privacy_layout.setContentsMargins(18, 12, 18, 12)
        privacy_label = QLabel(
            "Privacidad: CommerceFlow procesa únicamente datos operativos. "
            "No guarda compradores, DNI, CUIT ni domicilios."
        )
        privacy_label.setWordWrap(True)
        privacy_layout.addWidget(privacy_label)
        root.addWidget(self.privacy_notice)

        cards = QGridLayout()
        cards.setHorizontalSpacing(13)
        cards.setVerticalSpacing(13)

        self.gmv_card = StatCard(
            "Venta bruta reportada",
            "$ 0",
            "Incluye operaciones luego canceladas.",
        )
        self.settled_gross_card = StatCard(
            "Productos con liquidación",
            "$ 0",
            "Operaciones con total distinto de cero.",
        )
        self.net_card = StatCard(
            "Neto liquidado por ML",
            "$ 0",
            "Antes del costo de reposición.",
        )
        self.orders_card = StatCard(
            "Operaciones",
            "0",
            "Órdenes financieras del reporte.",
        )
        self.units_card = StatCard(
            "Unidades",
            "0",
            "Líneas de producto importadas.",
        )
        self.ticket_card = StatCard(
            "Ticket promedio",
            "$ 0",
            "Venta bruta por operación.",
        )
        self.retention_card = StatCard(
            "Impacto total ML",
            "0,0 %",
            "Cargos y ajustes sobre venta liquidada.",
        )
        self.margin_card = StatCard(
            "Margen estimado",
            "—",
            "Neto ML menos costo de reposición actual.",
        )

        card_widgets = [
            self.gmv_card,
            self.settled_gross_card,
            self.net_card,
            self.orders_card,
            self.units_card,
            self.ticket_card,
            self.retention_card,
            self.margin_card,
        ]

        for index, card in enumerate(card_widgets):
            cards.addWidget(card, index // 4, index % 4)

        root.addLayout(cards)

        trend_panel = QFrame()
        trend_panel.setObjectName("Panel")
        trend_layout = QVBoxLayout(trend_panel)
        trend_layout.setContentsMargins(20, 18, 20, 18)
        trend_layout.setSpacing(8)

        trend_title = QLabel("Evolución diaria")
        trend_title.setObjectName("PanelTitle")
        self.trend_chart = LineChart(currency=True)

        trend_layout.addWidget(trend_title)
        trend_layout.addWidget(self.trend_chart)
        root.addWidget(trend_panel)

        charts = QHBoxLayout()
        charts.setSpacing(16)

        charges_panel = QFrame()
        charges_panel.setObjectName("Panel")
        charges_layout = QVBoxLayout(charges_panel)
        charges_layout.setContentsMargins(20, 18, 20, 18)

        charges_title = QLabel("Principales cargos")
        charges_title.setObjectName("PanelTitle")
        self.charges_chart = HorizontalBarChart(currency=True)

        charges_layout.addWidget(charges_title)
        charges_layout.addWidget(self.charges_chart)
        charts.addWidget(charges_panel, 6)

        status_panel = QFrame()
        status_panel.setObjectName("Panel")
        status_layout = QVBoxLayout(status_panel)
        status_layout.setContentsMargins(20, 18, 20, 18)

        status_title = QLabel("Estado de las operaciones")
        status_title.setObjectName("PanelTitle")
        self.status_chart = DonutChart()

        status_layout.addWidget(status_title)
        status_layout.addWidget(self.status_chart)
        charts.addWidget(status_panel, 4)

        root.addLayout(charts)

        operations = QGridLayout()
        operations.setHorizontalSpacing(13)
        operations.setVerticalSpacing(13)

        self.commission_card = StatCard(
            "Cargo por venta efectivo",
            "0,0 %",
            "Comparado con Estrategia.",
        )
        self.tax_card = StatCard(
            "Impuestos efectivos",
            "0,0 %",
            "Retenciones sobre productos liquidados.",
        )
        self.installments_card = StatCard(
            "Órdenes con cuotas",
            "0,0 %",
            "Incidencia y costo financiero.",
        )
        self.shipping_card = StatCard(
            "Envío neto",
            "0,0 %",
            "Costo menos aportes del comprador.",
        )
        self.adverse_card = StatCard(
            "Operaciones afectadas",
            "0",
            "Cancelaciones, devoluciones y mediaciones.",
        )
        self.full_card = StatCard(
            "Mercado Envíos Full",
            "0,0 %",
            "Participación sobre operaciones.",
        )
        self.cost_match_card = StatCard(
            "Cobertura de costos",
            "0,0 %",
            "Unidades cruzadas con CommerceFlow.",
        )
        self.velocity_card = StatCard(
            "Ritmo diario",
            "0",
            "Operaciones promedio por día.",
        )

        operation_cards = [
            self.commission_card,
            self.tax_card,
            self.installments_card,
            self.shipping_card,
            self.adverse_card,
            self.full_card,
            self.cost_match_card,
            self.velocity_card,
        ]

        for index, card in enumerate(operation_cards):
            operations.addWidget(card, index // 4, index % 4)

        root.addLayout(operations)

        products_panel = QFrame()
        products_panel.setObjectName("Panel")
        products_layout = QVBoxLayout(products_panel)
        products_layout.setContentsMargins(20, 18, 20, 18)
        products_layout.setSpacing(10)

        products_title = QLabel("Productos con mayor venta")
        products_title.setObjectName("PanelTitle")

        self.products_table = QTableWidget(0, 9)
        self.products_table.setHorizontalHeaderLabels([
            "SKU",
            "Producto",
            "Unidades",
            "Órdenes",
            "Venta bruta",
            "Neto ML",
            "Costo est.",
            "Utilidad est.",
            "Margen est.",
        ])
        self.products_table.verticalHeader().setVisible(False)
        self.products_table.setAlternatingRowColors(True)
        self.products_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.products_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        header_view = self.products_table.horizontalHeader()
        header_view.setSectionResizeMode(
            0,
            QHeaderView.ResizeMode.ResizeToContents,
        )
        header_view.setSectionResizeMode(
            1,
            QHeaderView.ResizeMode.Stretch,
        )
        for column in range(2, 9):
            header_view.setSectionResizeMode(
                column,
                QHeaderView.ResizeMode.ResizeToContents,
            )

        products_layout.addWidget(products_title)
        products_layout.addWidget(self.products_table)
        root.addWidget(products_panel)

        lower = QHBoxLayout()
        lower.setSpacing(16)

        provinces_panel = QFrame()
        provinces_panel.setObjectName("Panel")
        provinces_layout = QVBoxLayout(provinces_panel)
        provinces_layout.setContentsMargins(20, 18, 20, 18)

        provinces_title = QLabel("Venta por provincia")
        provinces_title.setObjectName("PanelTitle")
        self.provinces_chart = HorizontalBarChart(currency=True)

        provinces_layout.addWidget(provinces_title)
        provinces_layout.addWidget(self.provinces_chart)
        lower.addWidget(provinces_panel, 5)

        insights_panel = QFrame()
        insights_panel.setObjectName("Panel")
        insights_layout = QVBoxLayout(insights_panel)
        insights_layout.setContentsMargins(20, 18, 20, 18)
        insights_layout.setSpacing(9)

        insights_title = QLabel("Devolución automática de CommerceFlow")
        insights_title.setObjectName("PanelTitle")
        self.insights_layout = QVBoxLayout()
        self.insights_layout.setSpacing(8)

        insights_layout.addWidget(insights_title)
        insights_layout.addLayout(self.insights_layout)
        insights_layout.addStretch()
        lower.addWidget(insights_panel, 5)

        root.addLayout(lower)

        scroll.setWidget(content)
        outer.addWidget(scroll)

    def _emit_period(self, *_args) -> None:
        self.period_changed.emit(
            int(self.period_combo.currentData() or 0)
        )

    def selected_days(self) -> int:
        return int(self.period_combo.currentData() or 0)

    def set_data(self, data: SalesAnalytics) -> None:
        self.analytics = data

        if not data.configured:
            self.subtitle.setText(
                "Importá el resumen oficial de Mercado Libre "
                "para activar el análisis."
            )
            self._clear()
            return

        self.subtitle.setText(
            (
                f"Período {data.date_from} a {data.date_to} · "
                f"{data.period_days} días · "
                f"{data.order_count:,} operaciones."
            ).replace(",", ".")
        )

        self.gmv_card.set_value(
            _money(data.gross_attempted),
            (
                f"Revertido o sin liquidación: "
                f"{_money(data.reversed_gross)}."
            ),
        )
        self.settled_gross_card.set_value(
            _money(data.gross_product),
            f"{data.settled_order_count:,} operaciones con liquidación."
            .replace(",", "."),
        )
        self.net_card.set_value(
            _money(data.net_settlement),
            f"Neto promedio: {_money(data.net_per_order)}.",
        )
        self.orders_card.set_value(
            _number(data.order_count),
            f"{data.item_lines:,} líneas de producto.".replace(",", "."),
        )
        self.units_card.set_value(
            _number(data.units),
            (
                f"{data.average_units_per_order:.2f} unidades por operación."
            ).replace(".", ","),
        )
        self.ticket_card.set_value(
            _money(data.average_ticket),
            "Sobre venta bruta reportada.",
        )
        self.retention_card.set_value(
            f"{data.marketplace_retention_rate * 100:.1f} %".replace(".", ","),
            _money(data.marketplace_retention),
        )
        self.margin_card.set_value(
            (
                f"{data.estimated_margin * 100:.1f} %".replace(".", ",")
                if data.eligible_cost_units > 0
                else "—"
            ),
            (
                f"Utilidad sobre neto cubierto: {_money(data.estimated_profit)}."
                if data.eligible_cost_units > 0
                else "Calculable cuando hay costos cruzados."
            ),
        )

        self.commission_card.set_value(
            f"{data.effective_commission_rate * 100:.2f} %".replace(".", ","),
            _money(data.sale_fee),
        )
        self.tax_card.set_value(
            f"{data.effective_tax_rate * 100:.2f} %".replace(".", ","),
            _money(data.taxes),
        )
        self.installments_card.set_value(
            f"{data.installment_share * 100:.1f} %".replace(".", ","),
            (
                f"{data.installment_orders} órdenes · "
                f"{_money(data.installment_cost)}."
            ),
        )
        self.shipping_card.set_value(
            f"{data.effective_net_shipping_rate * 100:.2f} %".replace(".", ","),
            _money(data.net_shipping_cost),
        )
        self.adverse_card.set_value(
            _number(data.adverse_orders),
            (
                f"{data.adverse_rate * 100:.1f}% · "
                f"{_money(data.affected_gross)} afectados."
            ).replace(".", ","),
        )
        self.full_card.set_value(
            f"{data.full_share * 100:.1f} %".replace(".", ","),
            f"{data.full_orders} operaciones Full.",
        )
        self.cost_match_card.set_value(
            (
                f"{data.cost_match_rate * 100:.1f} %".replace(".", ",")
                if data.eligible_cost_units > 0
                else "—"
            ),
            (
                f"{data.cost_match_units:,.0f} de "
                f"{data.eligible_cost_units:,.0f} unidades."
                .replace(",", ".")
                if data.eligible_cost_units > 0
                else "Sin corrida de precios compatible."
            ),
        )
        self.velocity_card.set_value(
            f"{data.average_orders_per_day:.1f}".replace(".", ","),
            "Operaciones promedio por día calendario.",
        )

        self.trend_chart.set_data(
            [point.label for point in data.trend],
            [
                (
                    "Venta bruta",
                    [point.gross_product for point in data.trend],
                ),
                (
                    "Neto ML",
                    [point.net_settlement for point in data.trend],
                ),
            ],
        )
        self.charges_chart.set_data(
            [
                (charge.label, charge.amount)
                for charge in data.charges
            ]
        )
        self.status_chart.set_data(
            [
                (status.label, status.count)
                for status in data.statuses
            ],
            center_text=_number(data.order_count),
        )
        self.provinces_chart.set_data(
            [
                (province.label, province.amount)
                for province in data.provinces[:10]
            ]
        )

        products = list(data.products[:30])
        self.products_table.setRowCount(len(products))

        for row_index, product in enumerate(products):
            values = [
                product.sku,
                product.title,
                _number(product.units),
                _number(product.orders),
                _money(product.gross_product),
                _money(product.net_settlement),
                (
                    _money(product.estimated_cost)
                    if product.cost_matched
                    else "Sin cruce"
                ),
                (
                    _money(product.estimated_profit)
                    if product.cost_matched
                    else "—"
                ),
                (
                    f"{product.estimated_margin * 100:.1f} %".replace(".", ",")
                    if product.cost_matched
                    else "—"
                ),
            ]

            for column_index, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column_index >= 2:
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight
                        | Qt.AlignmentFlag.AlignVCenter
                    )
                self.products_table.setItem(
                    row_index,
                    column_index,
                    item,
                )

        self._clear_insights()

        for insight in data.insights:
            frame = QFrame()
            frame.setObjectName(
                "InsightWarning"
                if insight.level == "warning"
                else (
                    "InsightOk"
                    if insight.level == "ok"
                    else "InsightInfo"
                )
            )
            layout = QVBoxLayout(frame)
            layout.setContentsMargins(13, 10, 13, 10)
            layout.setSpacing(3)

            title = QLabel(insight.title)
            title.setStyleSheet("font-weight:700;")
            detail = QLabel(insight.detail)
            detail.setWordWrap(True)
            detail.setObjectName("PanelDescription")

            layout.addWidget(title)
            layout.addWidget(detail)
            self.insights_layout.addWidget(frame)

    def _clear_insights(self) -> None:
        while self.insights_layout.count():
            item = self.insights_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _clear(self) -> None:
        for card in (
            self.gmv_card,
            self.settled_gross_card,
            self.net_card,
            self.orders_card,
            self.units_card,
            self.ticket_card,
            self.retention_card,
            self.margin_card,
            self.commission_card,
            self.tax_card,
            self.installments_card,
            self.shipping_card,
            self.adverse_card,
            self.full_card,
            self.cost_match_card,
            self.velocity_card,
        ):
            card.set_value("0")

        self.trend_chart.set_data([], [])
        self.charges_chart.set_data([])
        self.status_chart.set_data([])
        self.provinces_chart.set_data([])
        self.products_table.setRowCount(0)
        self._clear_insights()
