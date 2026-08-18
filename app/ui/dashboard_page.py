from __future__ import annotations

from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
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

from app.services.stock_dashboard_service import StockDashboardData
from app.ui.widgets.charts import (
    DonutChart,
    HorizontalBarChart,
)
from app.ui.widgets.stat_card import StatCard


def _money(value: float) -> str:
    return (
        f"$ {value:,.0f}"
        .replace(",", ".")
    )


def _number(value: float) -> str:
    return (
        f"{value:,.0f}"
        .replace(",", ".")
    )


class StockDashboardPage(QWidget):
    refresh_requested = Signal()
    open_sales_requested = Signal()
    open_pricing_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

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

        title = QLabel("Dashboard de stock")
        title.setObjectName("TopTitle")

        self.subtitle = QLabel(
            "Visión ejecutiva del stock actual, cobertura de pricing "
            "y rotación con ventas Mercado Libre."
        )
        self.subtitle.setObjectName("TopSubtitle")
        self.subtitle.setWordWrap(True)

        heading.addWidget(title)
        heading.addWidget(self.subtitle)

        refresh = QPushButton("Actualizar métricas")
        refresh.setProperty("secondary", True)
        refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh.clicked.connect(self.refresh_requested.emit)

        header.addLayout(heading, 1)
        header.addWidget(refresh, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(header)

        cards = QGridLayout()
        cards.setHorizontalSpacing(13)
        cards.setVerticalSpacing(13)

        self.products_card = StatCard(
            "PN en stock",
            "0",
            "Productos normalizados.",
        )
        self.units_card = StatCard(
            "Unidades",
            "0",
            "Stock disponible acumulado.",
        )
        self.capital_card = StatCard(
            "Capital de reposición",
            "$ 0",
            "Valor conservador con el mayor costo del PN.",
        )
        self.sale_value_card = StatCard(
            "Valor potencial de venta",
            "$ 0",
            "Usa el menor precio aplicable por PN base.",
        )
        self.profit_card = StatCard(
            "Utilidad potencial",
            "$ 0",
            "Escenario conservador sobre el stock.",
        )
        self.pricing_card = StatCard(
            "Cobertura de pricing",
            "0,0 %",
            "PN con al menos una variante aplicable.",
        )
        self.logistics_card = StatCard(
            "Cobertura logística",
            "0,0 %",
            "PN con peso utilizable.",
        )
        self.risk_card = StatCard(
            "Riesgo de quiebre",
            "0",
            "Cobertura menor a 15 días.",
        )

        card_widgets = [
            self.products_card,
            self.units_card,
            self.capital_card,
            self.sale_value_card,
            self.profit_card,
            self.pricing_card,
            self.logistics_card,
            self.risk_card,
        ]

        for index, card in enumerate(card_widgets):
            cards.addWidget(card, index // 4, index % 4)

        root.addLayout(cards)

        notice = QFrame()
        notice.setObjectName("StrategyNotice")
        notice_layout = QHBoxLayout(notice)
        notice_layout.setContentsMargins(18, 13, 18, 13)

        self.notice_label = QLabel(
            "Importá un reporte de ventas para activar rotación, "
            "cobertura y riesgo de quiebre."
        )
        self.notice_label.setWordWrap(True)

        self.notice_button = QPushButton("Abrir Ventas ML")
        self.notice_button.setProperty("secondary", True)
        self.notice_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.notice_button.clicked.connect(
            self.open_sales_requested.emit
        )

        notice_layout.addWidget(self.notice_label, 1)
        notice_layout.addWidget(self.notice_button)
        root.addWidget(notice)

        charts = QHBoxLayout()
        charts.setSpacing(16)

        availability_panel = QFrame()
        availability_panel.setObjectName("Panel")
        availability_layout = QVBoxLayout(availability_panel)
        availability_layout.setContentsMargins(20, 18, 20, 18)
        availability_title = QLabel("Distribución de disponibilidad")
        availability_title.setObjectName("PanelTitle")
        self.availability_chart = DonutChart()
        availability_layout.addWidget(availability_title)
        availability_layout.addWidget(self.availability_chart)
        charts.addWidget(availability_panel, 4)

        capital_panel = QFrame()
        capital_panel.setObjectName("Panel")
        capital_layout = QVBoxLayout(capital_panel)
        capital_layout.setContentsMargins(20, 18, 20, 18)
        capital_title = QLabel("Mayor capital inmovilizado")
        capital_title.setObjectName("PanelTitle")
        self.capital_chart = HorizontalBarChart(currency=True)
        capital_layout.addWidget(capital_title)
        capital_layout.addWidget(self.capital_chart)
        charts.addWidget(capital_panel, 6)

        root.addLayout(charts)

        secondary = QHBoxLayout()
        secondary.setSpacing(16)

        operational_panel = QFrame()
        operational_panel.setObjectName("Panel")
        operational_layout = QVBoxLayout(operational_panel)
        operational_layout.setContentsMargins(20, 18, 20, 18)

        operational_title = QLabel("Indicadores operativos")
        operational_title.setObjectName("PanelTitle")

        self.operational_grid = QGridLayout()
        self.operational_grid.setHorizontalSpacing(10)
        self.operational_grid.setVerticalSpacing(10)

        self.low_stock_card = StatCard(
            "Stock bajo",
            "0",
            "PN con hasta 2 unidades.",
        )
        self.single_card = StatCard(
            "Una sola unidad",
            "0",
            "Mayor fragilidad de disponibilidad.",
        )
        self.no_sales_card = StatCard(
            "Sin ventas 30 días",
            "0",
            "Requiere revisar rotación.",
        )
        self.overstock_card = StatCard(
            "Exceso relativo",
            "0",
            "Más de 120 días o stock inmovilizado.",
        )

        for index, card in enumerate([
            self.low_stock_card,
            self.single_card,
            self.no_sales_card,
            self.overstock_card,
        ]):
            self.operational_grid.addWidget(
                card,
                index // 2,
                index % 2,
            )

        operational_layout.addWidget(operational_title)
        operational_layout.addLayout(self.operational_grid)
        secondary.addWidget(operational_panel, 5)

        concentration_panel = QFrame()
        concentration_panel.setObjectName("Panel")
        concentration_layout = QVBoxLayout(concentration_panel)
        concentration_layout.setContentsMargins(20, 18, 20, 18)

        concentration_title = QLabel("Concentración de unidades")
        concentration_title.setObjectName("PanelTitle")
        self.units_chart = HorizontalBarChart()
        concentration_layout.addWidget(concentration_title)
        concentration_layout.addWidget(self.units_chart)
        secondary.addWidget(concentration_panel, 5)

        root.addLayout(secondary)

        risk_panel = QFrame()
        risk_panel.setObjectName("Panel")
        risk_layout = QVBoxLayout(risk_panel)
        risk_layout.setContentsMargins(20, 18, 20, 18)
        risk_layout.setSpacing(12)

        risk_header = QHBoxLayout()
        risk_title = QLabel("Alertas accionables")
        risk_title.setObjectName("PanelTitle")
        pricing_button = QPushButton("Revisar precios")
        pricing_button.setProperty("secondary", True)
        pricing_button.setCursor(Qt.CursorShape.PointingHandCursor)
        pricing_button.clicked.connect(
            self.open_pricing_requested.emit
        )
        risk_header.addWidget(risk_title)
        risk_header.addStretch()
        risk_header.addWidget(pricing_button)

        self.risk_table = QTableWidget(0, 7)
        self.risk_table.setHorizontalHeaderLabels([
            "PN",
            "Descripción",
            "Stock",
            "Ventas 30d",
            "Cobertura",
            "Capital",
            "Estado",
        ])
        self.risk_table.verticalHeader().setVisible(False)
        self.risk_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.risk_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.risk_table.setAlternatingRowColors(True)

        header_view = self.risk_table.horizontalHeader()
        header_view.setSectionResizeMode(
            0,
            QHeaderView.ResizeMode.ResizeToContents,
        )
        header_view.setSectionResizeMode(
            1,
            QHeaderView.ResizeMode.Stretch,
        )
        for column in range(2, 7):
            header_view.setSectionResizeMode(
                column,
                QHeaderView.ResizeMode.ResizeToContents,
            )

        risk_layout.addLayout(risk_header)
        risk_layout.addWidget(self.risk_table)
        root.addWidget(risk_panel)

        scroll.setWidget(content)
        outer.addWidget(scroll)

    def set_data(self, data: StockDashboardData) -> None:
        if not data.configured:
            self.subtitle.setText(
                "Importá el stock crudo para activar el dashboard."
            )
            self._clear()
            return

        self.subtitle.setText(
            "Stock actual con valuación conservadora, cobertura de pricing "
            "y rotación de los últimos 30 días."
        )
        self.products_card.set_value(
            _number(data.product_count),
            f"Promedio: {data.average_units_per_pn:.1f} unidades por PN."
            .replace(".", ","),
        )
        self.units_card.set_value(
            _number(data.total_units),
            (
                f"Top 10 concentran "
                f"{data.top10_unit_concentration * 100:.1f}%."
            ).replace(".", ","),
        )
        self.capital_card.set_value(
            _money(data.replacement_value),
            "Mayor costo disponible por PN base.",
        )
        self.sale_value_card.set_value(
            _money(data.potential_sale_value),
            "Solo PN con pricing aplicable.",
        )
        self.profit_card.set_value(
            _money(data.potential_profit),
            "Contribución potencial estimada sobre el stock.",
        )
        self.pricing_card.set_value(
            f"{data.pricing_coverage * 100:.1f} %".replace(".", ","),
            f"{data.priced_products:,} PN cubiertos.".replace(",", "."),
        )
        self.logistics_card.set_value(
            f"{data.logistics_coverage * 100:.1f} %".replace(".", ","),
            f"{data.logistics_ready_products:,} PN con peso.".replace(",", "."),
        )
        self.risk_card.set_value(
            _number(data.stockout_risk_products),
            (
                f"{data.sold_units_30d:,.0f} unidades vendidas en 30 días."
                .replace(",", ".")
                if data.sales_data_available
                else "Requiere ventas importadas."
            ),
        )

        self.low_stock_card.set_value(
            _number(data.low_stock_products)
        )
        self.single_card.set_value(
            _number(data.single_unit_products)
        )
        self.no_sales_card.set_value(
            (
                _number(data.no_sales_products)
                if data.sales_data_available
                else "—"
            ),
            (
                "PN sin movimiento."
                if data.sales_data_available
                else "Importá ventas para calcular."
            ),
        )
        self.overstock_card.set_value(
            (
                _number(data.overstock_risk_products)
                if data.sales_data_available
                else "—"
            ),
            (
                "Capital con baja rotación."
                if data.sales_data_available
                else "Importá ventas para calcular."
            ),
        )

        self.availability_chart.set_data(
            [
                (band.label, band.count)
                for band in data.availability_bands
            ],
            center_text=_number(data.product_count),
        )
        self.capital_chart.set_data(
            [
                (product.pn, product.replacement_value)
                for product in data.top_by_capital
            ]
        )
        self.units_chart.set_data(
            [
                (product.pn, product.available)
                for product in data.top_by_units
            ]
        )

        if data.sales_data_available:
            self.notice_label.setText(
                (
                    f"Rotación activa: {data.sold_units_30d:,.0f} unidades "
                    f"vendidas en 30 días. "
                    f"Proxy de salida sobre stock actual: "
                    f"{data.sell_through_proxy * 100:.1f}%."
                )
                .replace(",", "X")
                .replace(".", ",")
                .replace("X", ".")
            )
            self.notice_button.setText("Ver análisis de ventas")
        else:
            self.notice_label.setText(
                "Importá un reporte de ventas para activar rotación, "
                "cobertura y riesgo de quiebre."
            )
            self.notice_button.setText("Abrir Ventas ML")

        alerts = list(data.replenishment_risk)
        remaining = 30 - len(alerts)
        if remaining > 0:
            alerts.extend(list(data.dormant_stock[:remaining]))

        self.risk_table.setRowCount(len(alerts))

        for row_index, product in enumerate(alerts):
            cover = (
                f"{product.cover_days:.0f} días"
                if product.cover_days is not None
                else "Sin ventas"
            )
            values = [
                product.pn,
                product.description,
                _number(product.available),
                _number(product.units_sold_30d),
                cover,
                _money(product.replacement_value),
                product.status,
            ]

            for column_index, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column_index in {2, 3, 4, 5}:
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight
                        | Qt.AlignmentFlag.AlignVCenter
                    )
                self.risk_table.setItem(
                    row_index,
                    column_index,
                    item,
                )

    def _clear(self) -> None:
        for card in (
            self.products_card,
            self.units_card,
            self.capital_card,
            self.sale_value_card,
            self.profit_card,
            self.pricing_card,
            self.logistics_card,
            self.risk_card,
            self.low_stock_card,
            self.single_card,
            self.no_sales_card,
            self.overstock_card,
        ):
            card.set_value("0")
        self.availability_chart.set_data([])
        self.capital_chart.set_data([])
        self.units_chart.set_data([])
        self.risk_table.setRowCount(0)
