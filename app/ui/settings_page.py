from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.config import APP_VERSION
from app.ui.widgets.stat_card import StatCard


class SettingsPage(QWidget):
    backup_requested = Signal()
    clear_stock_requested = Signal()
    strategy_requested = Signal()
    branding_save_requested = Signal(str, str)
    logo_upload_requested = Signal()
    logo_clear_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        root = QVBoxLayout(self)
        root.setContentsMargins(34, 28, 34, 28)
        root.setSpacing(19)

        title = QLabel("Configuración")
        title.setObjectName("TopTitle")

        subtitle = QLabel(
            "Identidad visual, estado de la base local, respaldos y "
            "mantenimiento de CommerceFlow."
        )
        subtitle.setObjectName("TopSubtitle")
        subtitle.setWordWrap(True)

        root.addWidget(title)
        root.addWidget(subtitle)

        cards = QGridLayout()
        cards.setHorizontalSpacing(13)
        cards.setVerticalSpacing(13)

        self.version_card = StatCard(
            "Versión",
            APP_VERSION,
            "Aplicación local.",
            tone="violet",
        )
        self.history_card = StatCard(
            "Corridas guardadas",
            "0",
            "Historial persistente.",
            tone="ocean",
        )
        self.stock_card = StatCard(
            "Stock persistente",
            "0",
            "Productos normalizados guardados.",
            tone="mint",
        )
        self.logistics_card = StatCard(
            "Catálogo logístico",
            "0",
            "PN aprobados.",
            tone="amber",
        )
        self.sales_card = StatCard(
            "Operaciones ML",
            "0",
            "Ventas importadas sin datos personales.",
            tone="rose",
        )
        self.wholesale_card = StatCard(
            "Listas mayoristas",
            "0",
            "Listas definitivas guardadas.",
            tone="mint",
        )

        cards.addWidget(self.version_card, 0, 0)
        cards.addWidget(self.history_card, 0, 1)
        cards.addWidget(self.stock_card, 0, 2)
        cards.addWidget(self.logistics_card, 0, 3)
        cards.addWidget(self.sales_card, 1, 0)
        cards.addWidget(self.wholesale_card, 1, 1)
        root.addLayout(cards)

        branding_panel = QFrame()
        branding_panel.setObjectName("Panel")
        branding_layout = QHBoxLayout(branding_panel)
        branding_layout.setContentsMargins(22, 20, 22, 20)
        branding_layout.setSpacing(22)

        self.brand_preview = QLabel("PF")
        self.brand_preview.setObjectName("BrandPreview")
        self.brand_preview.setFixedSize(185, 112)
        self.brand_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.brand_preview.setScaledContents(False)

        brand_form = QVBoxLayout()
        brand_form.setSpacing(10)

        brand_title = QLabel("Identidad visual")
        brand_title.setObjectName("PanelTitle")

        brand_description = QLabel(
            "Personalizá el nombre, el subtítulo y el logo. La identidad "
            "queda guardada en la carpeta data y sobrevive a las actualizaciones."
        )
        brand_description.setObjectName("PanelDescription")
        brand_description.setWordWrap(True)

        fields = QGridLayout()
        fields.setHorizontalSpacing(12)
        fields.setVerticalSpacing(5)

        name_label = QLabel("Nombre visible")
        name_label.setObjectName("HelperText")
        self.brand_name_input = QLineEdit()
        self.brand_name_input.setPlaceholderText("CommerceFlow")
        self.brand_name_input.setMaxLength(60)

        subtitle_label = QLabel("Subtítulo")
        subtitle_label.setObjectName("HelperText")
        self.brand_subtitle_input = QLineEdit()
        self.brand_subtitle_input.setPlaceholderText("Inteligencia comercial")
        self.brand_subtitle_input.setMaxLength(90)

        fields.addWidget(name_label, 0, 0)
        fields.addWidget(subtitle_label, 0, 1)
        fields.addWidget(self.brand_name_input, 1, 0)
        fields.addWidget(self.brand_subtitle_input, 1, 1)

        brand_buttons = QHBoxLayout()

        save_brand = QPushButton("Guardar identidad")
        save_brand.setProperty("primary", True)
        save_brand.setCursor(Qt.CursorShape.PointingHandCursor)
        save_brand.clicked.connect(
            lambda: self.branding_save_requested.emit(
                self.brand_name_input.text(),
                self.brand_subtitle_input.text(),
            )
        )

        upload_logo = QPushButton("Cargar o cambiar logo")
        upload_logo.setProperty("secondary", True)
        upload_logo.setCursor(Qt.CursorShape.PointingHandCursor)
        upload_logo.clicked.connect(self.logo_upload_requested.emit)

        clear_logo = QPushButton("Quitar logo")
        clear_logo.setProperty("secondary", True)
        clear_logo.setCursor(Qt.CursorShape.PointingHandCursor)
        clear_logo.clicked.connect(self.logo_clear_requested.emit)

        brand_buttons.addWidget(save_brand)
        brand_buttons.addWidget(upload_logo)
        brand_buttons.addWidget(clear_logo)
        brand_buttons.addStretch()

        hint = QLabel(
            "Formatos admitidos: PNG, JPG, WEBP y BMP. Para un resultado más "
            "limpio, usá un PNG con fondo transparente."
        )
        hint.setObjectName("BrandingHint")
        hint.setWordWrap(True)

        brand_form.addWidget(brand_title)
        brand_form.addWidget(brand_description)
        brand_form.addLayout(fields)
        brand_form.addLayout(brand_buttons)
        brand_form.addWidget(hint)

        branding_layout.addWidget(self.brand_preview)
        branding_layout.addLayout(brand_form, 1)
        root.addWidget(branding_panel)

        backup_panel = QFrame()
        backup_panel.setObjectName("Panel")
        backup_layout = QVBoxLayout(backup_panel)
        backup_layout.setContentsMargins(22, 20, 22, 20)
        backup_layout.setSpacing(11)

        backup_title = QLabel("Copia de seguridad")
        backup_title.setObjectName("PanelTitle")

        backup_text = QLabel(
            "El respaldo incluye catálogo logístico, tarifas, estrategia, stock, "
            "historial, ventas, listas mayoristas e identidad visual."
        )
        backup_text.setObjectName("PanelDescription")
        backup_text.setWordWrap(True)

        backup_button = QPushButton("Crear copia de seguridad")
        backup_button.setProperty("primary", True)
        backup_button.setCursor(Qt.CursorShape.PointingHandCursor)
        backup_button.setMaximumWidth(240)
        backup_button.clicked.connect(self.backup_requested.emit)

        backup_layout.addWidget(backup_title)
        backup_layout.addWidget(backup_text)
        backup_layout.addWidget(backup_button)

        maintenance_panel = QFrame()
        maintenance_panel.setObjectName("Panel")
        maintenance_layout = QVBoxLayout(maintenance_panel)
        maintenance_layout.setContentsMargins(22, 20, 22, 20)
        maintenance_layout.setSpacing(11)

        maintenance_title = QLabel("Mantenimiento")
        maintenance_title.setObjectName("PanelTitle")

        self.database_label = QLabel("")
        self.database_label.setObjectName("PanelDescription")
        self.database_label.setWordWrap(True)

        strategy_button = QPushButton("Abrir Estrategia")
        strategy_button.setProperty("secondary", True)
        strategy_button.setCursor(Qt.CursorShape.PointingHandCursor)
        strategy_button.setMaximumWidth(210)
        strategy_button.clicked.connect(self.strategy_requested.emit)

        clear_button = QPushButton("Borrar stock normalizado guardado")
        clear_button.setProperty("secondary", True)
        clear_button.setCursor(Qt.CursorShape.PointingHandCursor)
        clear_button.setMaximumWidth(285)
        clear_button.clicked.connect(self.clear_stock_requested.emit)

        maintenance_layout.addWidget(maintenance_title)
        maintenance_layout.addWidget(self.database_label)
        maintenance_layout.addWidget(strategy_button)
        maintenance_layout.addWidget(clear_button)

        root.addWidget(backup_panel)
        root.addWidget(maintenance_panel)
        root.addStretch()

    @staticmethod
    def _initials(display_name: str) -> str:
        words = [word for word in display_name.split() if word]
        if not words:
            return "PF"
        if len(words) == 1:
            return words[0][:2].upper()
        return (words[0][0] + words[1][0]).upper()

    def set_branding(
        self,
        display_name: str,
        subtitle: str,
        logo_path: str,
    ) -> None:
        self.brand_name_input.setText(display_name)
        self.brand_subtitle_input.setText(subtitle)
        self.brand_preview.setToolTip(
            str(Path(logo_path)) if logo_path else "Sin logo cargado"
        )

        if logo_path:
            pixmap = QPixmap(logo_path)
            if not pixmap.isNull():
                scaled = pixmap.scaled(
                    160,
                    88,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self.brand_preview.setText("")
                self.brand_preview.setPixmap(scaled)
                return

        self.brand_preview.setPixmap(QPixmap())
        self.brand_preview.setText(self._initials(display_name))

    def set_status(
        self,
        history_count: int,
        stock_count: int,
        logistics_count: int,
        sales_count: int,
        wholesale_count: int,
        database_path: str,
    ) -> None:
        self.history_card.set_value(
            f"{history_count:,}".replace(",", ".")
        )
        self.stock_card.set_value(
            f"{stock_count:,}".replace(",", ".")
        )
        self.logistics_card.set_value(
            f"{logistics_count:,}".replace(",", ".")
        )
        self.sales_card.set_value(
            f"{sales_count:,}".replace(",", ".")
        )
        self.wholesale_card.set_value(
            f"{wholesale_count:,}".replace(",", ".")
        )
        self.database_label.setText(
            f"Base local:\n{database_path}"
        )
