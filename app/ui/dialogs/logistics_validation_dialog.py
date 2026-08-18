from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
)

from app.services.logistics_service import LogisticsImportAnalysis


class LogisticsValidationDialog(QDialog):
    def __init__(
        self,
        analysis: LogisticsImportAnalysis,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.analysis = analysis
        self.action: str | None = None

        self.setWindowTitle("Validar catálogo logístico")
        self.setMinimumWidth(690)
        self.setStyleSheet(
            """
            QDialog { background:#F4F7FB; color:#182230; font-family:'Segoe UI'; font-size:13px; }
            QLabel { color:#182230; }
            QFrame#Summary { background:#FFFFFF; border:1px solid #DCE5EF; border-radius:12px; }
            QLabel#Muted { color:#667085; }
            QLabel#Success { color:#087A55; font-weight:650; }
            QLabel#Warning { color:#9A6700; font-weight:650; }
            QLabel#Error { color:#B42318; font-weight:650; }
            QRadioButton, QCheckBox { color:#182230; spacing:7px; padding:3px 0; }
            QPushButton { border-radius:9px; padding:9px 14px; font-weight:650; }
            QPushButton#Primary { background:#0B64B4; color:white; border:none; }
            QPushButton#Secondary { background:#EAF2FA; color:#0A579B; border:1px solid #CFE0F2; }
            QPushButton#Ghost { background:transparent; color:#667085; border:none; }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(25, 23, 25, 22)
        layout.setSpacing(13)

        title = QLabel("Resultado de la validación logística")
        title.setStyleSheet("font-size:20px;font-weight:700;")

        subtitle = QLabel(
            f"Archivo: {analysis.source_path.name}\n"
            f"Hoja detectada: {analysis.source_sheet}"
        )
        subtitle.setObjectName("Muted")
        subtitle.setWordWrap(True)

        summary = QFrame()
        summary.setObjectName("Summary")
        summary_layout = QVBoxLayout(summary)
        summary_layout.setContentsMargins(18, 15, 18, 15)
        summary_layout.setSpacing(7)

        clean = QLabel(f"✓ {analysis.clean_count:,} PN limpios".replace(",", "."))
        clean.setObjectName("Success")

        warnings = QLabel(
            f"⚠ {analysis.warning_count:,} PN con valores atípicos".replace(",", ".")
        )
        warnings.setObjectName("Warning" if analysis.warning_count else "Muted")

        blocked = QLabel(
            f"✕ {analysis.blocked_count:,} registros bloqueados o inválidos".replace(",", ".")
        )
        blocked.setObjectName("Error" if analysis.blocked_count else "Muted")

        changes = QLabel(
            (
                f"Nuevos: {len(analysis.new_pns):,} · "
                f"Modificados: {len(analysis.changed_pns):,} · "
                f"Sin cambios: {analysis.unchanged_count:,} · "
                f"Duplicados: {analysis.duplicate_count:,}"
            ).replace(",", ".")
        )
        changes.setObjectName("Muted")
        changes.setWordWrap(True)

        summary_layout.addWidget(clean)
        summary_layout.addWidget(warnings)
        summary_layout.addWidget(blocked)
        summary_layout.addWidget(changes)

        strategy_title = QLabel("Tratamiento de PN existentes")
        strategy_title.setStyleSheet("font-weight:700;")

        self.keep_existing = QRadioButton(
            "Conservar los datos actuales y agregar solamente PN nuevos"
        )
        self.keep_existing.setChecked(True)

        self.update_existing = QRadioButton(
            "Actualizar también PN existentes con diferencias"
        )

        group = QButtonGroup(self)
        group.addButton(self.keep_existing)
        group.addButton(self.update_existing)

        self.include_warnings = QCheckBox(
            "Importar también los PN con alertas"
        )
        self.include_warnings.setChecked(False)
        self.include_warnings.setEnabled(analysis.warning_count > 0)

        caution = QLabel(
            "Recomendado: exportá la revisión y dejá desmarcada la importación de alertas. "
            "Los registros bloqueados nunca se guardan."
        )
        caution.setObjectName("Muted")
        caution.setWordWrap(True)

        buttons = QHBoxLayout()

        close = QPushButton("Cancelar")
        close.setObjectName("Ghost")
        close.clicked.connect(self.reject)

        export = QPushButton("Exportar revisión")
        export.setObjectName("Secondary")
        export.setEnabled(bool(analysis.issues))
        export.clicked.connect(lambda: self._choose("export"))

        apply = QPushButton("Aplicar datos aprobados")
        apply.setObjectName("Primary")
        apply.setEnabled(analysis.clean_count > 0 or analysis.warning_count > 0)
        apply.clicked.connect(lambda: self._choose("apply"))

        buttons.addStretch()
        buttons.addWidget(close)
        buttons.addWidget(export)
        buttons.addWidget(apply)

        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(summary)
        layout.addWidget(strategy_title)
        layout.addWidget(self.keep_existing)
        layout.addWidget(self.update_existing)
        layout.addWidget(self.include_warnings)
        layout.addWidget(caution)
        layout.addLayout(buttons)

    def should_update_existing(self) -> bool:
        return self.update_existing.isChecked()

    def should_include_warnings(self) -> bool:
        return self.include_warnings.isChecked()

    def _choose(self, action: str) -> None:
        self.action = action
        self.accept()
