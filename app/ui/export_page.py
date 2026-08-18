from __future__ import annotations

from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.core.pricing_engine import PricingRun
from app.services.alephee_export_service import build_alephee_rows
from app.ui.widgets.stat_card import StatCard


class ExportPage(QWidget):
    export_alephee_requested = Signal()
    export_report_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.run: PricingRun | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(34, 28, 34, 28)
        root.setSpacing(19)

        title = QLabel("Exportar Alephee")
        title.setObjectName("TopTitle")

        subtitle = QLabel(
            "Generá el archivo final con el formato confirmado para Alephee."
        )
        subtitle.setObjectName("TopSubtitle")
        subtitle.setWordWrap(True)

        root.addWidget(title)
        root.addWidget(subtitle)

        structure = QFrame()
        structure.setObjectName("StrategyNotice")
        structure_layout = QVBoxLayout(structure)
        structure_layout.setContentsMargins(19, 16, 19, 16)
        structure_layout.setSpacing(6)

        structure_title = QLabel("Estructura exacta")
        structure_title.setStyleSheet("font-size:15px;font-weight:700;")

        structure_code = QLabel("PN  |  MERCADO LIBRE  |  DISPONIBLE")
        structure_code.setStyleSheet(
            "font-family:Consolas;font-size:15px;font-weight:700;color:#0E4E8A;"
        )

        structure_text = QLabel(
            "MERCADO LIBRE usa el precio de publicación. "
            "DISPONIBLE usa el acumulado normal + equalizado del PN base. "
            "Solo se exportan resultados con estado APLICAR."
        )
        structure_text.setObjectName("PanelDescription")
        structure_text.setWordWrap(True)

        structure_layout.addWidget(structure_title)
        structure_layout.addWidget(structure_code)
        structure_layout.addWidget(structure_text)
        root.addWidget(structure)

        cards = QGridLayout()
        cards.setHorizontalSpacing(13)

        self.run_card = StatCard(
            "Corrida activa",
            "Sin corrida",
            "Calculá precios o abrí una corrida del historial.",
        )
        self.exportable_card = StatCard(
            "Filas exportables",
            "0",
            "Solo estado APLICAR.",
        )
        self.skipped_card = StatCard(
            "Filas omitidas",
            "0",
            "Quedan fuera del archivo Alephee.",
        )

        cards.addWidget(self.run_card, 0, 0)
        cards.addWidget(self.exportable_card, 0, 1)
        cards.addWidget(self.skipped_card, 0, 2)
        root.addLayout(cards)

        panel = QFrame()
        panel.setObjectName("Panel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(22, 20, 22, 20)
        panel_layout.setSpacing(12)

        panel_title = QLabel("Salida")
        panel_title.setObjectName("PanelTitle")

        self.current_label = QLabel(
            "Todavía no hay una corrida seleccionada."
        )
        self.current_label.setObjectName("PanelDescription")
        self.current_label.setWordWrap(True)

        buttons = QHBoxLayout()

        self.export_button = QPushButton("Exportar Alephee")
        self.export_button.setProperty("primary", True)
        self.export_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(
            self.export_alephee_requested.emit
        )

        self.report_button = QPushButton("Exportar informe completo")
        self.report_button.setProperty("secondary", True)
        self.report_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.report_button.setEnabled(False)
        self.report_button.clicked.connect(
            self.export_report_requested.emit
        )

        buttons.addWidget(self.export_button)
        buttons.addWidget(self.report_button)
        buttons.addStretch()

        panel_layout.addWidget(panel_title)
        panel_layout.addWidget(self.current_label)
        panel_layout.addLayout(buttons)

        root.addWidget(panel)
        root.addStretch()

    def set_run(self, run: PricingRun | None) -> None:
        self.run = run

        if run is None:
            self.run_card.set_value(
                "Sin corrida",
                "Calculá precios o abrí una corrida del historial.",
            )
            self.exportable_card.set_value("0")
            self.skipped_card.set_value("0")
            self.current_label.setText(
                "Todavía no hay una corrida seleccionada."
            )
            self.export_button.setEnabled(False)
            self.report_button.setEnabled(False)
            return

        build = build_alephee_rows(run)
        run_label = (
            f"#{run.run_id}"
            if run.run_id is not None
            else "Actual"
        )

        self.run_card.set_value(
            run_label,
            run.source_file or "Stock actual",
        )
        self.exportable_card.set_value(
            f"{build.exported_count:,}".replace(",", "."),
            "PN normales y E/PN listos.",
        )
        self.skipped_card.set_value(
            f"{build.skipped_count:,}".replace(",", "."),
            "Sin logística, fuera de tabla o no aplicables.",
        )
        self.current_label.setText(
            (
                f"Corrida {run_label} · "
                f"{run.summary.calculated_products:,} precios calculados · "
                f"{build.exported_count:,} filas para Alephee."
            ).replace(",", ".")
        )
        self.export_button.setEnabled(build.exported_count > 0)
        self.report_button.setEnabled(True)
