from __future__ import annotations

from itertools import cycle

from PySide6.QtCore import QPoint
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QLabel,
    QVBoxLayout,
)


class StatCard(QFrame):
    _tones = cycle(("ocean", "mint", "violet", "amber", "rose"))

    def __init__(
        self,
        label: str,
        value: str,
        note: str = "",
        tone: str | None = None,
    ) -> None:
        super().__init__()
        self.tone = tone or next(self._tones)
        self.setObjectName("StatCard")
        self.setProperty("tone", self.tone)
        self.setMinimumHeight(122)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(22)
        shadow.setOffset(QPoint(0, 5))
        shadow.setColor(QColor(24, 45, 78, 24))
        self.setGraphicsEffect(shadow)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        accent = QFrame()
        accent.setObjectName("StatAccent")
        accent.setProperty("tone", self.tone)
        accent.setFixedHeight(5)
        layout.addWidget(accent)

        body = QVBoxLayout()
        body.setContentsMargins(18, 13, 18, 15)
        body.setSpacing(5)

        self.label_widget = QLabel(label)
        self.label_widget.setObjectName("StatLabel")

        self.value_widget = QLabel(value)
        self.value_widget.setObjectName("StatValue")

        self.note_widget = QLabel(note)
        self.note_widget.setObjectName("HelperText")
        self.note_widget.setWordWrap(True)

        body.addWidget(self.label_widget)
        body.addWidget(self.value_widget)
        body.addWidget(self.note_widget)
        body.addStretch()
        layout.addLayout(body)

    def set_value(self, value: str, note: str | None = None) -> None:
        self.value_widget.setText(value)

        if note is not None:
            self.note_widget.setText(note)
