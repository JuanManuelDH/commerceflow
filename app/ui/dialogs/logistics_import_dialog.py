from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QLabel,
    QRadioButton,
    QVBoxLayout,
)

from app.services.logistics_service import LogisticsImportAnalysis


class LogisticsImportDialog(QDialog):
    def __init__(
        self,
        analysis: LogisticsImportAnalysis,
        parent=None,
    ) -> None:
        super().__init__(parent)

        self.setWindowTitle("Actualizar catálogo logístico")
        self.setMinimumWidth(540)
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
            QRadioButton {
                color: #182230;
                spacing: 8px;
                padding: 5px 0;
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

        title = QLabel("Revisar actualización logística")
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
        summary_layout.setSpacing(5)

        figures = [
            ("Registros válidos", analysis.valid_count),
            ("PN nuevos", len(analysis.new_pns)),
            ("PN existentes modificados", len(analysis.changed_pns)),
            ("Sin cambios", analysis.unchanged_count),
            ("Duplicados dentro del archivo", analysis.duplicate_count),
            ("Filas inválidas", analysis.invalid_count),
        ]

        for label, value in figures:
            row = QLabel(f"<b>{value:,}</b> · {label}".replace(",", "."))
            summary_layout.addWidget(row)

        strategy_label = QLabel("¿Qué hacemos con los PN que ya existen?")
        strategy_label.setStyleSheet("font-weight:700;")

        self.keep_existing = QRadioButton(
            "Conservar los datos actuales y agregar solamente PN nuevos"
        )
        self.keep_existing.setChecked(True)

        self.update_existing = QRadioButton(
            "Actualizar también los PN existentes que tengan diferencias"
        )

        group = QButtonGroup(self)
        group.addButton(self.keep_existing)
        group.addButton(self.update_existing)

        note = QLabel(
            "La opción conservadora es la recomendada para la primera importación. "
            "Después podrás revisar y actualizar diferencias cuando corresponda."
        )
        note.setStyleSheet("color:#667085;")
        note.setWordWrap(True)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.Ok
        )
        buttons.button(
            QDialogButtonBox.StandardButton.Ok
        ).setText("Aplicar actualización")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout.addWidget(title)
        layout.addWidget(description)
        layout.addWidget(summary)
        layout.addWidget(strategy_label)
        layout.addWidget(self.keep_existing)
        layout.addWidget(self.update_existing)
        layout.addWidget(note)
        layout.addWidget(buttons)

    def should_update_existing(self) -> bool:
        return self.update_existing.isChecked()
