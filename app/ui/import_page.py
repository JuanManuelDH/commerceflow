from __future__ import annotations

from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class ImportPage(QWidget):
    import_stock_requested = Signal()
    import_logistics_requested = Signal()
    import_rates_requested = Signal()
    import_sales_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.status_labels: dict[str, QLabel] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(34, 28, 34, 28)
        root.setSpacing(20)

        title = QLabel("Importar datos")
        title.setObjectName("TopTitle")

        subtitle = QLabel(
            "Administrá stock, logística, tarifas y ventas Mercado Libre "
            "desde una sola pantalla."
        )
        subtitle.setObjectName("TopSubtitle")
        subtitle.setWordWrap(True)

        root.addWidget(title)
        root.addWidget(subtitle)

        grid = QGridLayout()
        grid.setHorizontalSpacing(15)
        grid.setVerticalSpacing(15)

        stock = self._build_card(
            key="stock",
            title="Stock crudo",
            description=(
                "Normaliza PN normales y equalizados, acumula la disponibilidad "
                "y conserva el resultado en la base local."
            ),
            button_text="Importar stock crudo",
            callback=self.import_stock_requested.emit,
        )
        logistics = self._build_card(
            key="logistics",
            title="Catálogo logístico",
            description=(
                "Importa peso físico y dimensiones, detecta anomalías "
                "y conserva los datos aprobados."
            ),
            button_text="Administrar catálogo",
            callback=self.import_logistics_requested.emit,
        )
        rates = self._build_card(
            key="rates",
            title="Tarifas Mercado Libre",
            description=(
                "Carga las 27 bandas de envío y las 27 bandas "
                "de costo por unidad."
            ),
            button_text="Administrar tarifas",
            callback=self.import_rates_requested.emit,
        )
        sales = self._build_card(
            key="sales",
            title="Resumen de ventas Mercado Libre",
            description=(
                "Importa el reporte oficial, actualiza estados sin duplicar "
                "operaciones y genera KPI de venta, cargos y rotación."
            ),
            button_text="Importar resumen ML",
            callback=self.import_sales_requested.emit,
        )

        grid.addWidget(stock, 0, 0)
        grid.addWidget(logistics, 0, 1)
        grid.addWidget(rates, 1, 0)
        grid.addWidget(sales, 1, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)

        root.addLayout(grid)
        root.addStretch()

    def _build_card(
        self,
        key: str,
        title: str,
        description: str,
        button_text: str,
        callback,
    ) -> QFrame:
        card = QFrame()
        card.setObjectName("Panel")

        layout = QVBoxLayout(card)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(11)

        title_label = QLabel(title)
        title_label.setObjectName("PanelTitle")

        description_label = QLabel(description)
        description_label.setObjectName("PanelDescription")
        description_label.setWordWrap(True)

        status = QLabel("Sin datos")
        status.setObjectName("HelperText")
        status.setWordWrap(True)
        self.status_labels[key] = status

        button = QPushButton(button_text)
        button.setProperty("secondary", True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(callback)
        button.setMaximumWidth(235)

        layout.addWidget(title_label)
        layout.addWidget(description_label)
        layout.addWidget(status)
        layout.addStretch()
        layout.addWidget(button)
        return card

    def set_stock_status(self, text: str) -> None:
        self.status_labels["stock"].setText(text)

    def set_logistics_status(self, text: str) -> None:
        self.status_labels["logistics"].setText(text)

    def set_rates_status(self, text: str) -> None:
        self.status_labels["rates"].setText(text)

    def set_sales_status(self, text: str) -> None:
        self.status_labels["sales"].setText(text)
