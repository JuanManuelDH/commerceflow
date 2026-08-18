from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QVBoxLayout,
)

from app.services.normalizer_service import NormalizationOptions


class NormalizationDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        self.setWindowTitle("Opciones de normalización")
        self.setMinimumWidth(430)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(13)

        title = QLabel("Preparar stock crudo")
        title.setStyleSheet("font-size:18px;font-weight:700;")

        description = QLabel(
            "Elegí cómo querés limpiar el archivo antes de calcular precios."
        )
        description.setWordWrap(True)
        description.setStyleSheet("color:#667085;")

        self.omit_zero_stock = QCheckBox(
            "Omitir productos con disponibilidad cero"
        )
        self.omit_zero_stock.setChecked(True)

        self.omit_alternatives = QCheckBox(
            "Omitir piezas alternativas X"
        )
        self.omit_alternatives.setChecked(False)

        self.include_location = QCheckBox(
            "Conservar ubicaciones"
        )
        self.include_location.setChecked(True)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.Ok
        )
        buttons.button(
            QDialogButtonBox.StandardButton.Ok
        ).setText("Normalizar archivo")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout.addWidget(title)
        layout.addWidget(description)
        layout.addSpacing(5)
        layout.addWidget(self.omit_zero_stock)
        layout.addWidget(self.omit_alternatives)
        layout.addWidget(self.include_location)
        layout.addSpacing(8)
        layout.addWidget(buttons)

    def options(self) -> NormalizationOptions:
        return NormalizationOptions(
            omit_zero_stock=self.omit_zero_stock.isChecked(),
            omit_alternatives=self.omit_alternatives.isChecked(),
            include_location=self.include_location.isChecked(),
        )
