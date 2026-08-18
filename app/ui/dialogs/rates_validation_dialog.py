from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFrame,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from app.services.rates_service import RatesImportAnalysis


class RatesValidationDialog(QDialog):
    def __init__(self, analysis: RatesImportAnalysis, parent=None) -> None:
        super().__init__(parent)
        self.analysis = analysis

        self.setWindowTitle("Validar tarifas Mercado Libre")
        self.setMinimumWidth(650)
        self.setStyleSheet(
            """
            QDialog { background:#F4F7FB; color:#182230; font-family:'Segoe UI'; font-size:13px; }
            QLabel { color:#182230; }
            QFrame#Summary { background:#FFFFFF; border:1px solid #DCE5EF; border-radius:12px; }
            QLabel#Muted { color:#667085; }
            QLabel#Success { color:#087A55; font-weight:650; }
            QLabel#Warning { color:#9A6700; font-weight:650; }
            QLabel#Error { color:#B42318; font-weight:650; }
            QPushButton { min-width:115px; padding:9px 14px; }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(25, 23, 25, 22)
        layout.setSpacing(14)

        title = QLabel("Resultado de la validación")
        title.setStyleSheet("font-size:20px;font-weight:700;")
        subtitle = QLabel(f"Archivo: {analysis.source_path.name}")
        subtitle.setObjectName("Muted")
        subtitle.setWordWrap(True)

        summary = QFrame()
        summary.setObjectName("Summary")
        summary_layout = QVBoxLayout(summary)
        summary_layout.setContentsMargins(18, 15, 18, 15)
        summary_layout.setSpacing(7)

        shipping = QLabel(
            f"{'✓' if analysis.shipping_count == 27 else '✕'} "
            f"{analysis.shipping_count} tramos de envío · "
            f"{analysis.shipping_sheet or 'tabla no detectada'}"
        )
        shipping.setObjectName(
            "Success" if analysis.shipping_count == 27 else "Error"
        )
        unit = QLabel(
            f"{'✓' if analysis.unit_count == 27 else '✕'} "
            f"{analysis.unit_count} tramos de costo por unidad · "
            f"{analysis.unit_sheet or 'tabla no detectada'}"
        )
        unit.setObjectName("Success" if analysis.unit_count == 27 else "Error")
        invalid = QLabel(
            f"Filas inválidas: {analysis.shipping_invalid_rows + analysis.unit_invalid_rows} · "
            f"Duplicados consolidados: {analysis.shipping_duplicates + analysis.unit_duplicates}"
        )
        invalid.setObjectName("Muted")

        summary_layout.addWidget(shipping)
        summary_layout.addWidget(unit)
        summary_layout.addWidget(invalid)

        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(summary)

        if analysis.errors:
            error_title = QLabel("Corregí estos puntos antes de guardar:")
            error_title.setObjectName("Error")
            layout.addWidget(error_title)
            for message in analysis.errors:
                label = QLabel(f"• {message}")
                label.setObjectName("Error")
                label.setWordWrap(True)
                layout.addWidget(label)

        if analysis.warnings:
            warning_title = QLabel("Advertencias:")
            warning_title.setObjectName("Warning")
            layout.addWidget(warning_title)
            for message in analysis.warnings:
                label = QLabel(f"• {message}")
                label.setObjectName("Warning")
                label.setWordWrap(True)
                layout.addWidget(label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.Ok
        )
        save_button: QPushButton = buttons.button(QDialogButtonBox.StandardButton.Ok)
        save_button.setText("Guardar ambas tablas")
        save_button.setEnabled(analysis.is_valid)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(
            "Cerrar" if not analysis.is_valid else "Cancelar"
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
