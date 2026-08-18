from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)


class RatesGuideDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.action: str | None = None

        self.setWindowTitle("Preparar archivo de tarifas")
        self.setMinimumWidth(690)
        self.setStyleSheet(
            """
            QDialog { background:#F4F7FB; color:#182230; font-family:'Segoe UI'; font-size:13px; }
            QLabel { color:#182230; }
            QFrame#RateCard { background:#FFFFFF; border:1px solid #DCE5EF; border-radius:12px; }
            QLabel#Muted { color:#667085; }
            QLabel#CodeLine { background:#F2F6FA; border:1px solid #E0E8F0; border-radius:7px; padding:9px; font-family:Consolas; color:#24415F; }
            QPushButton { border-radius:9px; padding:10px 15px; font-weight:650; }
            QPushButton#Primary { background:#0B64B4; color:white; border:none; }
            QPushButton#Secondary { background:#EAF2FA; color:#0A579B; border:1px solid #CFE0F2; }
            QPushButton#Ghost { background:transparent; color:#667085; border:none; }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 24, 26, 22)
        layout.setSpacing(15)

        title = QLabel("Preparar archivo de tarifas")
        title.setStyleSheet("font-size:21px;font-weight:700;")
        description = QLabel(
            "Usá un único Excel con estas dos tablas. Los nombres de las pestañas pueden variar; "
            "CommerceFlow reconoce la estructura por sus encabezados."
        )
        description.setObjectName("Muted")
        description.setWordWrap(True)

        layout.addWidget(title)
        layout.addWidget(description)
        layout.addWidget(
            self._card(
                "1 · Envíos desde $33.000",
                "Una fila por tramo de peso.",
                "DESDE (PESO KG) | HASTA (PESO KG) | De $33.000 a $49.999 | Más de $50.000",
            )
        )
        layout.addWidget(
            self._card(
                "2 · Costo por unidad menor a $33.000",
                "El peso puede escribirse como “Hasta 0,3 kg”, “De 0,3 a 0,5 kg” o “Más de 180 kg”.",
                "PESO | Hasta $15.999 | De $16.000 a $23.999 | De $24.000 a $32.999",
            )
        )

        note = QLabel(
            "CommerceFlow tolera filas de títulos antes de las tablas, tildes, símbolos $ y separadores de miles. "
            "Antes de guardar vas a ver una validación completa."
        )
        note.setObjectName("Muted")
        note.setWordWrap(True)
        layout.addWidget(note)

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
        layout.addLayout(buttons)

    def _card(self, title_text: str, description_text: str, code_text: str) -> QFrame:
        card = QFrame()
        card.setObjectName("RateCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(18, 15, 18, 15)
        card_layout.setSpacing(7)

        title = QLabel(title_text)
        title.setStyleSheet("font-size:15px;font-weight:700;")
        description = QLabel(description_text)
        description.setObjectName("Muted")
        description.setWordWrap(True)
        code = QLabel(code_text)
        code.setObjectName("CodeLine")
        code.setWordWrap(True)
        code.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        card_layout.addWidget(title)
        card_layout.addWidget(description)
        card_layout.addWidget(code)
        return card

    def _choose(self, action: str) -> None:
        self.action = action
        self.accept()
