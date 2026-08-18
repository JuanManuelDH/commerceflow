from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFrame,
    QLabel,
    QVBoxLayout,
)

from app.services.rates_service import ShippingImportAnalysis


class RatesImportDialog(QDialog):
    def __init__(
        self,
        analysis: ShippingImportAnalysis,
        unit_cost_count: int,
        parent=None,
    ) -> None:
        super().__init__(parent)

        self.setWindowTitle("Actualizar tarifas Mercado Libre")
        self.setMinimumWidth(520)
        self.setStyleSheet(
            """
            QDialog {
                background: #F4F7FB;
                color: #182230;
                font-family: "Segoe UI";
                font-size: 13px;
            }
            QLabel {
                color: #182230;
            }
            QFrame#Summary {
                background: #FFFFFF;
                border: 1px solid #DCE5EF;
                border-radius: 12px;
            }
            QPushButton {
                min-width: 110px;
                padding: 8px 14px;
            }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)

        title = QLabel("Revisar tarifas de Mercado Libre")
        title.setStyleSheet("font-size:19px;font-weight:700;")

        description = QLabel(
            f"Archivo: {analysis.source_path.name}\n"
            f"Hoja detectada: {analysis.source_sheet}"
        )
        description.setStyleSheet("color:#667085;")
        description.setWordWrap(True)

        summary = QFrame()
        summary.setObjectName("Summary")
        summary_layout = QVBoxLayout(summary)
        summary_layout.setContentsMargins(18, 15, 18, 15)
        summary_layout.setSpacing(6)

        shipping_label = QLabel(
            f"<b>{analysis.rate_count}</b> · tramos de envío desde $33.000"
        )
        unit_label = QLabel(
            f"<b>{unit_cost_count}</b> · tramos de costo por unidad menor a $33.000"
        )
        invalid_label = QLabel(
            f"<b>{analysis.invalid_rows}</b> · filas tarifarias inválidas"
        )

        summary_layout.addWidget(shipping_label)
        summary_layout.addWidget(unit_label)
        summary_layout.addWidget(invalid_label)

        note = QLabel(
            "Al aplicar, CommerceFlow reemplazará únicamente la tabla de envíos. "
            "La tabla de costo por unidad queda incorporada y se puede actualizar "
            "en una versión posterior cuando Mercado Libre cambie sus valores."
        )
        note.setStyleSheet("color:#667085;")
        note.setWordWrap(True)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.Ok
        )
        buttons.button(
            QDialogButtonBox.StandardButton.Ok
        ).setText("Guardar tarifas")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout.addWidget(title)
        layout.addWidget(description)
        layout.addWidget(summary)
        layout.addWidget(note)
        layout.addWidget(buttons)
