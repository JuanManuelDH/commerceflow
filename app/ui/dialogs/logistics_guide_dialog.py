from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)


class LogisticsGuideDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.action: str | None = None

        self.setWindowTitle("Preparar catálogo logístico")
        self.setMinimumWidth(720)
        self.setStyleSheet(
            """
            QDialog { background:#F4F7FB; color:#182230; font-family:'Segoe UI'; font-size:13px; }
            QLabel { color:#182230; }
            QFrame#GuideCard { background:#FFFFFF; border:1px solid #DCE5EF; border-radius:12px; }
            QLabel#Muted { color:#667085; }
            QLabel#CodeLine { background:#F2F6FA; border:1px solid #E0E8F0; border-radius:7px; padding:9px; font-family:Consolas; color:#24415F; }
            QLabel#Warning { background:#FFF7E6; color:#8A5A00; border:1px solid #F4D79A; border-radius:8px; padding:10px; }
            QPushButton { border-radius:9px; padding:10px 15px; font-weight:650; }
            QPushButton#Primary { background:#0B64B4; color:white; border:none; }
            QPushButton#Secondary { background:#EAF2FA; color:#0A579B; border:1px solid #CFE0F2; }
            QPushButton#Ghost { background:transparent; color:#667085; border:none; }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 24, 26, 22)
        layout.setSpacing(15)

        title = QLabel("Preparar catálogo logístico")
        title.setStyleSheet("font-size:21px;font-weight:700;")

        description = QLabel(
            "CommerceFlow acepta un Excel con una fila por número de pieza. "
            "Los nombres de la pestaña pueden variar; la estructura se reconoce por los encabezados."
        )
        description.setObjectName("Muted")
        description.setWordWrap(True)

        card = QFrame()
        card.setObjectName("GuideCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(18, 15, 18, 15)
        card_layout.setSpacing(8)

        card_title = QLabel("Estructura esperada")
        card_title.setStyleSheet("font-size:15px;font-weight:700;")

        code = QLabel(
            "CODIGO | MARCA | ALTURA | ANCHO | LARGO | PESO FISICO (KG)"
        )
        code.setObjectName("CodeLine")
        code.setWordWrap(True)
        code.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        units = QLabel(
            "ALTURA, ANCHO y LARGO deben expresarse en centímetros. "
            "PESO FÍSICO debe expresarse en kilogramos: 250 gramos = 0,25 kg."
        )
        units.setObjectName("Muted")
        units.setWordWrap(True)

        card_layout.addWidget(card_title)
        card_layout.addWidget(code)
        card_layout.addWidget(units)

        warning = QLabel(
            "Antes de guardar, CommerceFlow detectará valores imposibles, pesos atípicos, "
            "posibles errores de gramos/kilogramos o milímetros/centímetros y cambios extremos."
        )
        warning.setObjectName("Warning")
        warning.setWordWrap(True)

        buttons = QHBoxLayout()
        buttons.addStretch()

        cancel = QPushButton("Cancelar")
        cancel.setObjectName("Ghost")
        cancel.clicked.connect(self.reject)

        template = QPushButton("Descargar plantilla")
        template.setObjectName("Secondary")
        template.clicked.connect(lambda: self._choose("template"))

        select = QPushButton("Seleccionar archivo")
        select.setObjectName("Primary")
        select.clicked.connect(lambda: self._choose("select"))

        buttons.addWidget(cancel)
        buttons.addWidget(template)
        buttons.addWidget(select)

        layout.addWidget(title)
        layout.addWidget(description)
        layout.addWidget(card)
        layout.addWidget(warning)
        layout.addLayout(buttons)

    def _choose(self, action: str) -> None:
        self.action = action
        self.accept()
