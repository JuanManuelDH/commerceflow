from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.config import APP_VERSION, OWNER_LABEL
from app.core.pricing_engine import PricingRun, calculate_prices
from app.services.logistics_service import (
    analyze_logistics_file,
    apply_logistics_import,
    create_logistics_template,
    export_logistics_review,
    get_catalog_count,
)
from app.services.normalizer_service import (
    NormalizationResult,
    normalize_raw_stock,
)
from app.services.rates_service import (
    analyze_marketplace_rates_file,
    apply_marketplace_rates,
    create_rates_template,
    get_rates_status,
)
from app.services.strategy_service import load_strategy
from app.services.pricing_export_service import export_missing_logistics_workbook
from app.services.alephee_export_service import export_alephee_workbook
from app.services.report_service import export_pricing_report
from app.services.backup_service import create_backup
from app.services.inventory_service import (
    DATABASE_PATH,
    clear_inventory_snapshot,
    get_inventory_snapshot_status,
    load_normalization_result,
    save_normalization_result,
)
from app.services.history_service import (
    delete_pricing_run,
    get_history_count,
    get_latest_pricing_run,
    list_pricing_runs,
    load_pricing_run,
    register_export,
    save_pricing_run,
)
from app.services.sales_service import (
    get_sales_analytics,
    get_sales_database_status,
    import_sales_report as import_ml_sales_report,
)
from app.services.stock_dashboard_service import build_stock_dashboard
from app.services.sales_report_service import export_sales_analysis
from app.services.wholesale_list_service import get_wholesale_history_count
from app.services.branding_service import (
    BrandingConfig,
    clear_brand_logo,
    import_brand_logo,
    load_branding,
    save_branding,
)
from app.ui.dialogs.logistics_guide_dialog import LogisticsGuideDialog
from app.ui.dialogs.logistics_validation_dialog import LogisticsValidationDialog
from app.ui.dialogs.normalization_dialog import NormalizationDialog
from app.ui.dialogs.rates_guide_dialog import RatesGuideDialog
from app.ui.dialogs.rates_validation_dialog import RatesValidationDialog
from app.ui.styles import APP_STYLESHEET
from app.ui.strategy_page import StrategyPage
from app.ui.results_page import ResultsPage
from app.ui.import_page import ImportPage
from app.ui.export_page import ExportPage
from app.ui.history_page import HistoryPage
from app.ui.settings_page import SettingsPage
from app.ui.dashboard_page import StockDashboardPage
from app.ui.calculator_page import SaleCalculatorPage
from app.ui.sales_page import SalesDashboardPage
from app.ui.wholesale_page import WholesaleListsPage
from app.ui.widgets.stat_card import StatCard


class MainWindow(QMainWindow):

    def __init__(self) -> None:
        super().__init__()

        self.normalization_result: NormalizationResult | None = None
        self.pricing_run: PricingRun | None = None
        self.branding: BrandingConfig = load_branding()
        self.step_status_labels: dict[str, QLabel] = {}
        self.nav_buttons: dict[str, QPushButton] = {}
        self.page_indexes: dict[str, int] = {}

        self.setWindowTitle(f"{self.branding.display_name} · {APP_VERSION}")
        icon_path = (
            Path(__file__).resolve().parents[1]
            / "assets"
            / "priceflow_icon.svg"
        )
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.resize(1500, 940)
        self.setMinimumSize(1220, 760)
        self.setStyleSheet(APP_STYLESHEET)

        root = QWidget()
        root.setObjectName("AppShell")
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.stack = QStackedWidget()
        self.stack.setObjectName("ContentStack")
        root_layout.addWidget(self._build_sidebar())
        root_layout.addWidget(self.stack, 1)
        self.setCentralWidget(root)

        self.dashboard_page = StockDashboardPage(self)
        self.dashboard_page.refresh_requested.connect(
            self._refresh_dashboard
        )
        self.dashboard_page.open_sales_requested.connect(
            lambda: self._navigate("sales")
        )
        self.dashboard_page.open_pricing_requested.connect(
            lambda: self._navigate("summary")
        )
        self._register_page("dashboard", self.dashboard_page)

        self._register_page("summary", self._build_content())

        self.import_page = ImportPage(self)
        self.import_page.import_stock_requested.connect(
            self.import_raw_stock
        )
        self.import_page.import_logistics_requested.connect(
            self.import_logistics_catalog
        )
        self.import_page.import_rates_requested.connect(
            self.import_marketplace_rates
        )
        self.import_page.import_sales_requested.connect(
            self.import_sales_report
        )
        self._register_page("import", self.import_page)

        self.wholesale_page = WholesaleListsPage(self)
        self.wholesale_page.history_changed.connect(
            self._refresh_settings
        )
        self._register_page("wholesale", self.wholesale_page)

        self.strategy_page = StrategyPage(self)
        self.strategy_page.strategy_saved.connect(
            self._on_strategy_saved
        )
        self._register_page("strategy", self.strategy_page)

        self.calculator_page = SaleCalculatorPage(self)
        self._register_page("calculator", self.calculator_page)

        self.results_page = ResultsPage(self)
        self.results_page.back_button.clicked.connect(
            lambda: self._navigate("summary")
        )
        self.results_page.export_missing_requested.connect(
            self._export_missing_logistics
        )
        self.results_page.export_alephee_requested.connect(
            self._export_alephee
        )
        self.results_page.export_report_requested.connect(
            self._export_current_report
        )
        self._register_page("results", self.results_page)

        self.export_page = ExportPage(self)
        self.export_page.export_alephee_requested.connect(
            self._export_alephee
        )
        self.export_page.export_report_requested.connect(
            self._export_current_report
        )
        self._register_page("export", self.export_page)

        self.sales_page = SalesDashboardPage(self)
        self.sales_page.import_requested.connect(
            self.import_sales_report
        )
        self.sales_page.export_requested.connect(
            self._export_sales_analysis
        )
        self.sales_page.period_changed.connect(
            self._refresh_sales
        )
        self.sales_page.refresh_requested.connect(
            lambda: self._refresh_sales(
                self.sales_page.selected_days()
            )
        )
        self._register_page("sales", self.sales_page)

        self.history_page = HistoryPage(self)
        self.history_page.open_requested.connect(
            self._open_history_run
        )
        self.history_page.export_report_requested.connect(
            self._export_history_report
        )
        self.history_page.delete_requested.connect(
            self._delete_history_run
        )
        self.history_page.refresh_requested.connect(
            self._refresh_history
        )
        self._register_page("history", self.history_page)

        self.settings_page = SettingsPage(self)
        self.settings_page.backup_requested.connect(
            self._create_backup
        )
        self.settings_page.clear_stock_requested.connect(
            self._clear_saved_stock
        )
        self.settings_page.strategy_requested.connect(
            lambda: self._navigate("strategy")
        )
        self.settings_page.branding_save_requested.connect(
            self._save_branding_identity
        )
        self.settings_page.logo_upload_requested.connect(
            self._choose_brand_logo
        )
        self.settings_page.logo_clear_requested.connect(
            self._remove_brand_logo
        )
        self._register_page("settings", self.settings_page)

        self._restore_persisted_state()
        self._restore_latest_run()
        self._refresh_logistics_status()
        self._refresh_rates_status()
        self._refresh_alephee_status()
        self._refresh_sales_status()
        self._refresh_history()
        self._refresh_settings()
        self._apply_branding()
        self._refresh_calculator()
        self.wholesale_page.set_normalization(
            self.normalization_result
        )
        self._refresh_sales(self.sales_page.selected_days())
        self._refresh_dashboard()
        self._navigate("dashboard")

    def _register_page(self, key: str, page: QWidget) -> None:
        self.page_indexes[key] = self.stack.addWidget(page)

    def _navigate(self, key: str) -> None:
        index = self.page_indexes.get(key)
        if index is None:
            return

        if key == "dashboard":
            self._refresh_dashboard()
        elif key == "history":
            self._refresh_history()
        elif key == "settings":
            self._refresh_settings()
        elif key == "export":
            self.export_page.set_run(self.pricing_run)
        elif key == "calculator":
            self._refresh_calculator()
        elif key == "wholesale":
            self.wholesale_page.set_normalization(
                self.normalization_result
            )
            self.wholesale_page.refresh_history()
        elif key == "sales":
            self._refresh_sales(
                self.sales_page.selected_days()
            )

        self.stack.setCurrentIndex(index)

        for button_key, button in self.nav_buttons.items():
            button.setProperty("active", button_key == key)
            button.style().unpolish(button)
            button.style().polish(button)
            button.update()

    def _build_placeholder_page(
        self,
        title_text: str,
        description_text: str,
        button_text: str,
        target_key: str,
    ) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(34, 28, 34, 28)
        layout.setSpacing(20)

        title = QLabel(title_text)
        title.setObjectName("TopTitle")

        description = QLabel(description_text)
        description.setObjectName("TopSubtitle")
        description.setWordWrap(True)

        card = QFrame()
        card.setObjectName("Panel")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(24, 22, 24, 22)
        card_layout.setSpacing(13)

        card_title = QLabel("Módulo en preparación")
        card_title.setObjectName("PanelTitle")

        card_text = QLabel(
            "Este botón ya responde y no volverá a quedar silencioso. "
            "CommerceFlow mostrará acá la función correspondiente cuando esté conectada."
        )
        card_text.setObjectName("PanelDescription")
        card_text.setWordWrap(True)

        action = QPushButton(button_text)
        action.setProperty("secondary", True)
        action.setCursor(Qt.CursorShape.PointingHandCursor)
        action.clicked.connect(lambda: self._navigate(target_key))
        action.setMaximumWidth(220)

        card_layout.addWidget(card_title)
        card_layout.addWidget(card_text)
        card_layout.addWidget(action)
        card_layout.addStretch()

        layout.addWidget(title)
        layout.addWidget(description)
        layout.addWidget(card)
        layout.addStretch()
        return page

    def _build_sidebar(self) -> QWidget:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(264)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 18, 16, 16)
        layout.setSpacing(4)

        brand_panel = QFrame()
        brand_panel.setObjectName("BrandPanel")
        brand_layout = QHBoxLayout(brand_panel)
        brand_layout.setContentsMargins(12, 12, 12, 12)
        brand_layout.setSpacing(11)

        self.brand_logo_label = QLabel()
        self.brand_logo_label.setObjectName("BrandLogo")
        self.brand_logo_label.setFixedSize(52, 52)
        self.brand_logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        brand_text = QVBoxLayout()
        brand_text.setSpacing(2)
        self.brand_title_label = QLabel(self.branding.display_name)
        self.brand_title_label.setObjectName("BrandTitle")
        self.brand_subtitle_label = QLabel(self.branding.subtitle)
        self.brand_subtitle_label.setObjectName("BrandSubtitle")
        self.brand_subtitle_label.setWordWrap(True)
        brand_text.addWidget(self.brand_title_label)
        brand_text.addWidget(self.brand_subtitle_label)

        brand_layout.addWidget(self.brand_logo_label)
        brand_layout.addLayout(brand_text, 1)
        layout.addWidget(brand_panel)
        layout.addSpacing(12)

        navigation_sections = [
            (
                "OPERACIÓN",
                [
                    ("dashboard", "▦   Dashboard"),
                    ("summary", "◆   Precios"),
                    ("import", "⇩   Importar datos"),
                    ("wholesale", "≡   Listas mayoristas"),
                ],
            ),
            (
                "ANÁLISIS",
                [
                    ("calculator", "∑   Calculadora ML"),
                    ("sales", "↗   Ventas ML"),
                    ("strategy", "◎   Estrategia"),
                    ("results", "✓   Resultados"),
                ],
            ),
            (
                "GESTIÓN",
                [
                    ("export", "⇧   Exportar Alephee"),
                    ("history", "◷   Historial"),
                    ("settings", "⚙   Configuración"),
                ],
            ),
        ]

        for section_name, navigation in navigation_sections:
            section = QLabel(section_name)
            section.setObjectName("NavSection")
            layout.addWidget(section)

            for key, text in navigation:
                button = QPushButton(text)
                button.setProperty("nav", True)
                button.setProperty("ml", key == "calculator")
                button.setProperty("active", key == "dashboard")
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.clicked.connect(
                    lambda checked=False, page_key=key: self._navigate(page_key)
                )
                self.nav_buttons[key] = button
                layout.addWidget(button)

        layout.addStretch()

        status = QLabel("●  LOCAL · PRIVADO")
        status.setObjectName("SidebarStatus")
        status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(status)

        self.sidebar_footer_label = QLabel(
            f"{OWNER_LABEL}  ·  Versión {APP_VERSION}"
        )
        self.sidebar_footer_label.setObjectName("SidebarFooter")
        self.sidebar_footer_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sidebar_footer_label.setWordWrap(True)
        layout.addWidget(self.sidebar_footer_label)

        return sidebar

    def _build_content(self) -> QWidget:
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(34, 28, 34, 28)
        layout.setSpacing(21)

        top = QHBoxLayout()
        top.setSpacing(18)

        heading = QVBoxLayout()
        heading.setSpacing(4)

        title = QLabel("Preparar precios")
        title.setObjectName("TopTitle")

        subtitle = QLabel(
            "Prepará una nueva corrida de precios con stock, logística, tarifas y estrategia."
        )
        subtitle.setObjectName("TopSubtitle")
        subtitle.setWordWrap(True)
        subtitle.setMinimumWidth(520)

        heading.addWidget(title)
        heading.addWidget(subtitle)

        calculate_button = QPushButton("Calcular precios")
        calculate_button.setProperty("primary", True)
        calculate_button.setCursor(Qt.CursorShape.PointingHandCursor)
        calculate_button.setMinimumWidth(150)
        calculate_button.clicked.connect(self._calculate_prices)

        top.addLayout(heading, 1)
        top.addWidget(
            calculate_button,
            0,
            Qt.AlignmentFlag.AlignTop,
        )
        layout.addLayout(top)

        cards = QGridLayout()
        cards.setHorizontalSpacing(13)

        self.products_card = StatCard(
            "Productos normalizados",
            "0",
            "Esperando archivo crudo.",
        )
        self.units_card = StatCard(
            "Unidades disponibles",
            "0",
            "Se acumulan por número de pieza.",
        )
        self.logistics_card = StatCard(
            "Catálogo logístico",
            "0",
            "Pesos y dimensiones guardados localmente.",
        )
        self.alerts_card = StatCard(
            "Filas descartadas",
            "0",
            "Vacías, sin stock o alternativas filtradas.",
        )

        for column, card in enumerate([
            self.products_card,
            self.units_card,
            self.logistics_card,
            self.alerts_card,
        ]):
            cards.addWidget(card, 0, column)

        layout.addLayout(cards)

        body = QHBoxLayout()
        body.setSpacing(16)
        body.addWidget(self._build_workflow_panel(), 5)
        body.addWidget(self._build_preview_panel(), 7)
        layout.addLayout(body, 1)

        return content

    def _build_workflow_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("Panel")
        panel.setMinimumWidth(430)

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(10)

        title = QLabel("Preparar una corrida")
        title.setObjectName("PanelTitle")
        description = QLabel(
            "El stock crudo se normaliza y luego se cruza con el catálogo logístico local."
        )
        description.setObjectName("PanelDescription")
        description.setWordWrap(True)

        layout.addWidget(title)
        layout.addWidget(description)

        steps = [
            ("stock", "1", "Stock crudo", "No cargado"),
            ("normalized", "2", "Normalización", "Pendiente"),
            ("logistics", "3", "Base logística", "No cargada"),
            ("rates", "4", "Tarifas Mercado Libre", "No cargadas"),
            ("alephee", "5", "Formato de Alephee", "Pendiente"),
        ]

        for key, number, name, status in steps:
            row = QFrame()
            row.setObjectName("Panel")
            row.setMinimumHeight(62)

            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(13, 9, 13, 9)

            badge = QLabel(number)
            badge.setFixedSize(28, 28)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            badge.setStyleSheet(
                "background:#E7F0FA;color:#0E4E8A;"
                "border-radius:14px;font-weight:700;"
            )

            text_layout = QVBoxLayout()
            text_layout.setSpacing(2)

            name_label = QLabel(name)
            name_label.setStyleSheet("font-weight:650;")

            status_label = QLabel(status)
            status_label.setObjectName("HelperText")
            status_label.setWordWrap(True)
            self.step_status_labels[key] = status_label

            text_layout.addWidget(name_label)
            text_layout.addWidget(status_label)

            row_layout.addWidget(badge)
            row_layout.addSpacing(7)
            row_layout.addLayout(text_layout)
            row_layout.addStretch()
            layout.addWidget(row)

        layout.addStretch()

        actions = QGridLayout()
        actions.setHorizontalSpacing(10)
        actions.setVerticalSpacing(9)

        stock_button = QPushButton("Importar stock crudo")
        stock_button.setProperty("primary", True)
        stock_button.setCursor(Qt.CursorShape.PointingHandCursor)
        stock_button.clicked.connect(self.import_raw_stock)

        logistics_button = QPushButton("Catálogo logístico")
        logistics_button.setProperty("secondary", True)
        logistics_button.setCursor(Qt.CursorShape.PointingHandCursor)
        logistics_button.clicked.connect(self.import_logistics_catalog)

        rates_button = QPushButton("Tarifas Mercado Libre")
        rates_button.setProperty("secondary", True)
        rates_button.setCursor(Qt.CursorShape.PointingHandCursor)
        rates_button.clicked.connect(self.import_marketplace_rates)

        actions.addWidget(stock_button, 0, 0, 1, 2)
        actions.addWidget(logistics_button, 1, 0)
        actions.addWidget(rates_button, 1, 1)

        layout.addLayout(actions)

        return panel

    def _build_preview_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("Panel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(14)

        title = QLabel("Vista previa normalizada")
        title.setObjectName("PanelTitle")
        layout.addWidget(title)

        self.preview_table = QTableWidget(0, 6)
        self.preview_table.setHorizontalHeaderLabels([
            "Tipo",
            "PN",
            "Descripción",
            "Costo base",
            "Costo equalizado",
            "Disponible",
        ])
        self.preview_table.setAlternatingRowColors(True)
        self.preview_table.verticalHeader().setVisible(False)
        self.preview_table.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers
        )
        self.preview_table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        self.preview_table.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )

        header = self.preview_table.horizontalHeader()
        header.setStretchLastSection(True)
        header.setSectionResizeMode(0, header.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, header.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, header.ResizeMode.Stretch)
        header.setSectionResizeMode(3, header.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, header.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, header.ResizeMode.ResizeToContents)

        layout.addWidget(self.preview_table, 1)
        return panel

    def import_raw_stock(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar stock crudo",
            "",
            "Archivos de datos (*.xlsx *.xlsm *.xls *.csv);;Todos (*.*)",
        )

        if not file_path:
            return

        dialog = NormalizationDialog(self)

        if not dialog.exec():
            return

        try:
            result = normalize_raw_stock(
                file_path,
                dialog.options(),
            )
            save_normalization_result(result)
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudo normalizar",
                str(error),
            )
            return

        self.normalization_result = result
        self.pricing_run = None
        self.results_page.clear_run()
        self.export_page.set_run(None)
        self._apply_normalization_result(
            result,
            persisted=False,
        )
        self._refresh_alephee_status()
        self._refresh_settings()
        self._refresh_calculator()
        self.wholesale_page.set_normalization(
            self.normalization_result
        )
        self._refresh_dashboard()
        self._refresh_sales(
            self.sales_page.selected_days()
        )

        QMessageBox.information(
            self,
            "Normalización completada",
            (
                f"CommerceFlow normalizó {result.product_count:,} productos "
                f"desde {result.raw_rows:,} filas crudas.\n\n"
                "El stock quedó guardado localmente y se recuperará "
                "al volver a abrir la aplicación."
            ).replace(",", "."),
        )
    def import_logistics_catalog(self) -> None:
        guide = LogisticsGuideDialog(self)

        if not guide.exec():
            return

        if guide.action == "template":
            destination, _ = QFileDialog.getSaveFileName(
                self,
                "Guardar plantilla de catálogo logístico",
                "Plantilla Catalogo Logistico CommerceFlow.xlsx",
                "Libro de Excel (*.xlsx)",
            )

            if not destination:
                return

            try:
                created_path = create_logistics_template(destination)
            except Exception as error:
                QMessageBox.critical(
                    self,
                    "No se pudo crear la plantilla",
                    str(error),
                )
                return

            QMessageBox.information(
                self,
                "Plantilla creada",
                (
                    f"La plantilla se guardó en:\n{created_path}\n\n"
                    "Completala en centímetros y kilogramos, y volvé a Catálogo logístico."
                ),
            )
            return

        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar base de pesos y dimensiones",
            "",
            "Archivos de datos (*.xlsx *.xlsm *.xls *.csv);;Todos (*.*)",
        )

        if not file_path:
            return

        try:
            analysis = analyze_logistics_file(file_path)
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudo leer la base logística",
                str(error),
            )
            return

        while True:
            dialog = LogisticsValidationDialog(analysis, self)

            if not dialog.exec():
                return

            if dialog.action == "export":
                destination, _ = QFileDialog.getSaveFileName(
                    self,
                    "Guardar revisión logística",
                    "COMMERCEFLOW_REVISION_LOGISTICA.xlsx",
                    "Libro de Excel (*.xlsx)",
                )

                if not destination:
                    continue

                try:
                    exported = export_logistics_review(
                        analysis,
                        destination,
                    )
                except Exception as error:
                    QMessageBox.critical(
                        self,
                        "No se pudo exportar la revisión",
                        str(error),
                    )
                    continue

                QMessageBox.information(
                    self,
                    "Revisión exportada",
                    f"El archivo se guardó en:\n{exported}",
                )
                continue

            try:
                result = apply_logistics_import(
                    analysis,
                    update_existing=dialog.should_update_existing(),
                    include_warnings=dialog.should_include_warnings(),
                )
            except Exception as error:
                QMessageBox.critical(
                    self,
                    "No se pudo actualizar el catálogo",
                    str(error),
                )
                return

            self._refresh_logistics_status()

            QMessageBox.information(
                self,
                "Catálogo actualizado",
                (
                    f"PN nuevos: {result.inserted:,}\n"
                    f"PN actualizados: {result.updated:,}\n"
                    f"Diferencias conservadas: {result.preserved:,}\n"
                    f"Alertas no importadas: {result.skipped_warnings:,}\n"
                    f"Bloqueados: {result.blocked:,}\n"
                    f"Filas inválidas: {result.invalid:,}\n"
                    f"Duplicados: {result.duplicates:,}\n\n"
                    f"Catálogo total: {result.total_catalog:,} PN"
                ).replace(",", "."),
            )
            return

    def import_marketplace_rates(self) -> None:
        guide = RatesGuideDialog(self)

        if not guide.exec():
            return

        if guide.action == "template":
            destination, _ = QFileDialog.getSaveFileName(
                self,
                "Guardar plantilla de tarifas",
                "Plantilla Tarifas Mercado Libre.xlsx",
                "Libro de Excel (*.xlsx)",
            )

            if not destination:
                return

            try:
                created_path = create_rates_template(destination)
            except Exception as error:
                QMessageBox.critical(
                    self,
                    "No se pudo crear la plantilla",
                    str(error),
                )
                return

            QMessageBox.information(
                self,
                "Plantilla creada",
                (
                    f"La plantilla se guardó en:\n{created_path}\n\n"
                    "Completá las dos pestañas y volvé a Tarifas Mercado Libre."
                ),
            )
            return

        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar archivo completo de tarifas",
            "",
            "Archivos de datos (*.xlsx *.xlsm *.xls *.csv);;Todos (*.*)",
        )

        if not file_path:
            return

        try:
            analysis = analyze_marketplace_rates_file(file_path)
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudieron leer las tarifas",
                str(error),
            )
            return

        validation = RatesValidationDialog(analysis, self)

        if not validation.exec():
            return

        try:
            result = apply_marketplace_rates(analysis)
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudieron guardar las tarifas",
                str(error),
            )
            return

        self._refresh_rates_status()

        QMessageBox.information(
            self,
            "Tarifas actualizadas",
            (
                f"Tramos de envío: {result.shipping_count}\n"
                f"Tramos de costo por unidad: {result.unit_count}\n"
                f"Archivo de origen: {result.source_file}\n\n"
                "Ambas tablas quedaron guardadas localmente."
            ),
        )

    def import_sales_report(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar resumen de ventas Mercado Libre",
            "",
            "Archivos de Excel (*.xlsx *.xlsm *.xls);;Todos (*.*)",
        )

        if not file_path:
            return

        try:
            result = import_ml_sales_report(file_path)
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudo importar el resumen de ventas",
                str(error),
            )
            return

        self._refresh_sales_status()
        self._refresh_sales(
            self.sales_page.selected_days()
        )
        self._refresh_dashboard()
        self._refresh_settings()
        self._navigate("sales")

        QMessageBox.information(
            self,
            "Ventas Mercado Libre actualizadas",
            (
                f"Período: {result.date_from} a {result.date_to}\n"
                f"Operaciones financieras: {result.orders:,}\n"
                f"Líneas de producto: {result.item_lines:,}\n"
                f"Unidades: {result.units:,.0f}\n"
                f"Nuevas: {result.new_orders:,}\n"
                f"Actualizadas: {result.updated_orders:,}\n\n"
                "Los estados se actualizan sin duplicar operaciones. "
                "CommerceFlow no guardó nombres, documentos ni domicilios "
                "de compradores."
            )
            .replace(",", "X")
            .replace(".", ",")
            .replace("X", "."),
        )

    def _export_sales_analysis(self) -> None:
        try:
            analytics = get_sales_analytics(
                days=self.sales_page.selected_days(),
                pricing_run=self.pricing_run,
                strategy=load_strategy(),
            )
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudo preparar el análisis",
                str(error),
            )
            return

        if not analytics.configured:
            QMessageBox.warning(
                self,
                "No hay ventas",
                "Primero importá un resumen de ventas Mercado Libre.",
            )
            return

        timestamp = datetime.now().strftime("%Y%m%d_%H%M")
        destination, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar análisis de ventas",
            f"COMMERCEFLOW_ANALISIS_VENTAS_{timestamp}.xlsx",
            "Libro de Excel (*.xlsx)",
        )

        if not destination:
            return

        try:
            exported_path = export_sales_analysis(
                analytics,
                destination,
            )
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudo exportar el análisis",
                str(error),
            )
            return

        QMessageBox.information(
            self,
            "Análisis exportado",
            (
                "El informe sin datos personales incluye resumen, evolución, "
                "cargos, estados, productos, provincias e insights.\n\n"
                f"Archivo:\n{exported_path}"
            ),
        )

    def _refresh_sales_status(self) -> None:
        try:
            status = get_sales_database_status()
        except Exception:
            status = None

        if status is None or not status.configured:
            self.import_page.set_sales_status(
                "Sin ventas importadas."
            )
            return

        self.import_page.set_sales_status(
            (
                f"{status.order_count:,} operaciones · "
                f"{status.total_units:,.0f} unidades · "
                f"{status.date_from} a {status.date_to} · "
                f"{status.last_source_file}"
            )
            .replace(",", "X")
            .replace(".", ",")
            .replace("X", ".")
        )

    def _refresh_sales(self, days: int | None = None) -> None:
        if days is None:
            days = self.sales_page.selected_days()

        try:
            analytics = get_sales_analytics(
                days=days,
                pricing_run=self.pricing_run,
                strategy=load_strategy(),
            )
        except Exception as error:
            QMessageBox.warning(
                self,
                "No se pudo actualizar Ventas ML",
                str(error),
            )
            return

        self.sales_page.set_data(analytics)

    def _refresh_dashboard(self) -> None:
        try:
            data = build_stock_dashboard(
                self.normalization_result,
                self.pricing_run,
            )
        except Exception as error:
            QMessageBox.warning(
                self,
                "No se pudo actualizar el dashboard",
                str(error),
            )
            return

        self.dashboard_page.set_data(data)

    def _on_strategy_saved(self, config) -> None:
        self.calculator_page.set_strategy(config)
        self._refresh_sales(
            self.sales_page.selected_days()
        )

        if self.pricing_run is not None:
            self.step_status_labels["alephee"].setText(
                "Estrategia modificada · recalculá precios antes de exportar"
            )

    def _refresh_calculator(self) -> None:
        try:
            strategy = load_strategy()
        except Exception:
            strategy = None

        if strategy is not None:
            self.calculator_page.set_strategy(strategy)

        self.calculator_page.set_run(self.pricing_run)

    def _refresh_rates_status(self) -> None:
        status = get_rates_status()

        if status.configured:
            text = (
                f"Lista · {status.shipping_count} envíos · "
                f"{status.unit_count} unitarios"
            )
            self.step_status_labels["rates"].setText(text)
            self.import_page.set_rates_status(text)
        else:
            text = "Pendiente · importá las dos tablas"
            self.step_status_labels["rates"].setText(text)
            self.import_page.set_rates_status(text)

    def _refresh_logistics_status(self) -> None:
        total = get_catalog_count()

        self.logistics_card.set_value(
            f"{total:,}".replace(",", "."),
            "Pesos y dimensiones persistentes.",
        )

        if total > 0:
            text = f"Lista · {total:,} PN guardados".replace(",", ".")
        else:
            text = "No cargada"

        self.step_status_labels["logistics"].setText(text)
        self.import_page.set_logistics_status(text)

    def _populate_preview(self, result: NormalizationResult) -> None:
        preview = result.dataframe.head(35)
        self.preview_table.setRowCount(len(preview))

        columns = [
            "TIPO",
            "NRO. DE PIEZA",
            "DESCRIPCIÓN",
            "COSTO BASE",
            "COSTO EQUALIZADO",
            "DISPONIBLE",
        ]

        for row_index, (_, record) in enumerate(preview.iterrows()):
            for column_index, column in enumerate(columns):
                value = record.get(column, "")
                if value is None or (
                    isinstance(value, float) and pd.isna(value)
                ):
                    value = ""

                item = QTableWidgetItem(str(value))
                self.preview_table.setItem(
                    row_index,
                    column_index,
                    item,
                )


    def _export_missing_logistics(self) -> None:
        if self.pricing_run is None:
            QMessageBox.warning(
                self,
                "No hay resultados",
                "Primero calculá los precios.",
            )
            return

        destination, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar PN sin logística",
            "COMMERCEFLOW_PN_SIN_LOGISTICA.xlsx",
            "Libro de Excel (*.xlsx)",
        )

        if not destination:
            return

        try:
            result = export_missing_logistics_workbook(
                self.pricing_run,
                destination,
            )
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudo exportar",
                str(error),
            )
            return

        QMessageBox.information(
            self,
            "Pendientes exportados",
            (
                f"PN base únicos: {result.unique_pns:,}\n"
                f"Variantes afectadas: {result.affected_variants:,}\n\n"
                f"Archivo guardado en:\n{result.path}\n\n"
                "Completá ALTURA, ANCHO, LARGO y/o PESO FÍSICO. "
                "Después importá el mismo archivo desde Catálogo logístico."
            ).replace(",", "."),
        )

    def _calculate_prices(self) -> None:
        if self.normalization_result is None:
            QMessageBox.warning(
                self,
                "Falta el stock",
                "Primero importá y normalizá el archivo crudo.",
            )
            return

        if get_catalog_count() == 0:
            QMessageBox.warning(
                self,
                "Falta el catálogo logístico",
                "Importá la base de pesos y dimensiones antes de calcular.",
            )
            return

        if not get_rates_status().configured:
            QMessageBox.warning(
                self,
                "Faltan las tarifas completas",
                "Importá las tarifas de envío y costo por unidad.",
            )
            return

        try:
            strategy = load_strategy()
            run = calculate_prices(
                self.normalization_result.dataframe,
                strategy,
            )
            save_pricing_run(
                run,
                source_file=(
                    self.normalization_result.source_path.name
                    or "Stock guardado"
                ),
                source_sheet=self.normalization_result.source_sheet,
                app_version=APP_VERSION,
            )
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudieron calcular los precios",
                str(error),
            )
            return

        self._set_active_run(run)
        self._refresh_history()
        self._refresh_settings()
        self._refresh_calculator()
        self._refresh_sales(
            self.sales_page.selected_days()
        )
        self._refresh_dashboard()
        self._navigate("results")

        summary = run.summary
        QMessageBox.information(
            self,
            "Cálculo completado",
            (
                f"Corrida guardada: #{run.run_id}\n"
                f"Precios calculados: {summary.calculated_products:,}\n"
                f"Listos para aplicar: {summary.applicable_products:,}\n"
                f"Requieren revisión: {summary.review_products:,}\n"
                f"Sin datos logísticos: {summary.without_logistics:,}\n"
                f"Peso fuera de tabla: {summary.weight_outside_table:,}\n\n"
                f"Margen de contribución estimado promedio: "
                f"{summary.average_net_margin * 100:.2f}%"
            ).replace(",", "."),
        )

    def _apply_normalization_result(
        self,
        result: NormalizationResult,
        persisted: bool,
    ) -> None:
        discarded = (
            result.skipped_empty
            + result.skipped_zero_stock
            + result.skipped_alternatives
        )

        note = (
            "Recuperado de la base local."
            if persisted
            else f"Desde {result.raw_rows:,} filas crudas."
            .replace(",", ".")
        )

        self.products_card.set_value(
            f"{result.product_count:,}".replace(",", "."),
            note,
        )
        self.units_card.set_value(
            f"{result.total_units:,.0f}".replace(",", "."),
            "Disponibilidad normal + equalizada acumulada.",
        )
        self.alerts_card.set_value(
            f"{discarded:,}".replace(",", "."),
            "Filas omitidas por los filtros.",
        )

        source_name = result.source_path.name or "Stock guardado"
        self.step_status_labels["stock"].setText(
            (
                f"Guardado · {source_name}"
                if persisted
                else f"Cargado · {source_name}"
            )
        )
        self.step_status_labels["normalized"].setText(
            f"Lista · {result.product_count:,} PN · hoja {result.source_sheet}"
            .replace(",", ".")
        )
        self.import_page.set_stock_status(
            (
                f"{result.product_count:,} productos · "
                f"{result.total_units:,.0f} unidades · {source_name}"
            ).replace(",", ".")
        )
        self._populate_preview(result)

        if hasattr(self, "wholesale_page"):
            self.wholesale_page.set_normalization(result)

        if hasattr(self, "dashboard_page"):
            self._refresh_dashboard()

    def _restore_persisted_state(self) -> None:
        try:
            result = load_normalization_result()
        except Exception:
            result = None

        if result is None:
            self.import_page.set_stock_status(
                "Sin stock normalizado guardado."
            )
            return

        self.normalization_result = result
        self._apply_normalization_result(
            result,
            persisted=True,
        )

    def _restore_latest_run(self) -> None:
        try:
            run = get_latest_pricing_run()
        except Exception:
            run = None

        if run is not None:
            self._set_active_run(run)

    def _set_active_run(self, run: PricingRun) -> None:
        self.pricing_run = run
        self.results_page.set_run(run)
        self.export_page.set_run(run)
        self.calculator_page.set_run(run)

        run_label = (
            f"#{run.run_id}"
            if run.run_id is not None
            else "actual"
        )
        self.step_status_labels["alephee"].setText(
            (
                f"Lista · corrida {run_label} · "
                f"{run.summary.applicable_products:,} exportables"
            ).replace(",", ".")
        )

    def _refresh_alephee_status(self) -> None:
        if self.pricing_run is None:
            self.step_status_labels["alephee"].setText(
                "Listo · PN | MERCADO LIBRE | DISPONIBLE"
            )

    def _export_alephee(self) -> None:
        if self.pricing_run is None:
            QMessageBox.warning(
                self,
                "No hay resultados",
                "Calculá precios o abrí una corrida del historial.",
            )
            return

        timestamp = datetime.now().strftime("%Y%m%d_%H%M")
        destination, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar archivo Alephee",
            f"ALEPHEE_COMMERCEFLOW_{timestamp}.xlsx",
            "Libro de Excel (*.xlsx)",
        )

        if not destination:
            return

        try:
            result = export_alephee_workbook(
                self.pricing_run,
                destination,
            )
            register_export(
                self.pricing_run.run_id,
                result.path,
            )
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudo exportar Alephee",
                str(error),
            )
            return

        self._refresh_history()
        self._refresh_settings()

        QMessageBox.information(
            self,
            "Archivo Alephee creado",
            (
                f"Filas exportadas: {result.exported_count:,}\n"
                f"Filas omitidas: {result.skipped_count:,}\n\n"
                "Columnas:\nPN | MERCADO LIBRE | DISPONIBLE\n\n"
                f"Archivo:\n{result.path}"
            ).replace(",", "."),
        )

    def _export_current_report(self) -> None:
        if self.pricing_run is None:
            QMessageBox.warning(
                self,
                "No hay resultados",
                "Calculá precios o abrí una corrida del historial.",
            )
            return

        self._export_report_for_run(self.pricing_run)

    def _export_history_report(self, run_id: int) -> None:
        try:
            run = load_pricing_run(run_id)
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudo abrir la corrida",
                str(error),
            )
            return

        self._export_report_for_run(run)

    def _export_report_for_run(self, run: PricingRun) -> None:
        run_label = run.run_id or "actual"
        destination, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar informe completo",
            f"COMMERCEFLOW_INFORME_CORRIDA_{run_label}.xlsx",
            "Libro de Excel (*.xlsx)",
        )

        if not destination:
            return

        try:
            path = export_pricing_report(
                run,
                destination,
            )
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudo exportar el informe",
                str(error),
            )
            return

        QMessageBox.information(
            self,
            "Informe exportado",
            f"El informe completo se guardó en:\n{path}",
        )

    def _refresh_history(self) -> None:
        try:
            runs = list_pricing_runs()
        except Exception:
            runs = []

        self.history_page.set_runs(runs)

    def _open_history_run(self, run_id: int) -> None:
        try:
            run = load_pricing_run(run_id)
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudo abrir la corrida",
                str(error),
            )
            return

        self._set_active_run(run)
        self._navigate("results")

    def _delete_history_run(self, run_id: int) -> None:
        answer = QMessageBox.question(
            self,
            "Eliminar corrida",
            (
                f"¿Eliminar definitivamente la corrida #{run_id}?\n\n"
                "Los archivos ya exportados no se borrarán."
            ),
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            delete_pricing_run(run_id)
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudo eliminar",
                str(error),
            )
            return

        if (
            self.pricing_run is not None
            and self.pricing_run.run_id == run_id
        ):
            self.pricing_run = None
            self.results_page.clear_run()
            self.export_page.set_run(None)
            self._restore_latest_run()
            self._refresh_alephee_status()

        self._refresh_history()
        self._refresh_settings()

    @staticmethod
    def _brand_initials(display_name: str) -> str:
        words = [word for word in display_name.split() if word]
        if not words:
            return "PF"
        if len(words) == 1:
            return words[0][:2].upper()
        return (words[0][0] + words[1][0]).upper()

    def _apply_branding(self) -> None:
        self.setWindowTitle(
            f"{self.branding.display_name} · {APP_VERSION}"
        )

        if hasattr(self, "brand_title_label"):
            self.brand_title_label.setText(
                self.branding.display_name
            )
            self.brand_subtitle_label.setText(
                self.branding.subtitle
            )

            if self.branding.logo_path:
                pixmap = QPixmap(self.branding.logo_path)
                if not pixmap.isNull():
                    scaled = pixmap.scaled(
                        44,
                        44,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    self.brand_logo_label.setText("")
                    self.brand_logo_label.setPixmap(scaled)
                else:
                    self.brand_logo_label.setPixmap(QPixmap())
                    self.brand_logo_label.setText(
                        self._brand_initials(
                            self.branding.display_name
                        )
                    )
            else:
                self.brand_logo_label.setPixmap(QPixmap())
                self.brand_logo_label.setText(
                    self._brand_initials(
                        self.branding.display_name
                    )
                )

        if hasattr(self, "settings_page"):
            self.settings_page.set_branding(
                self.branding.display_name,
                self.branding.subtitle,
                self.branding.logo_path,
            )

    def _save_branding_identity(
        self,
        display_name: str,
        subtitle: str,
    ) -> None:
        try:
            self.branding = save_branding(
                display_name,
                subtitle,
            )
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudo guardar la identidad",
                str(error),
            )
            return

        self._apply_branding()
        QMessageBox.information(
            self,
            "Identidad actualizada",
            "El nombre y el subtítulo quedaron guardados.",
        )

    def _choose_brand_logo(self) -> None:
        source, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar logo",
            "",
            "Imágenes (*.png *.jpg *.jpeg *.webp *.bmp)",
        )

        if not source:
            return

        preview = QPixmap(source)
        if preview.isNull():
            QMessageBox.warning(
                self,
                "Logo no válido",
                "No pude abrir esa imagen. Probá con un PNG o JPG.",
            )
            return

        try:
            self.branding = import_brand_logo(source)
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudo cargar el logo",
                str(error),
            )
            return

        self._apply_branding()
        QMessageBox.information(
            self,
            "Logo cargado",
            "El logo quedó guardado y aparecerá al abrir CommerceFlow.",
        )

    def _remove_brand_logo(self) -> None:
        if not self.branding.logo_path:
            return

        answer = QMessageBox.question(
            self,
            "Quitar logo",
            "¿Querés volver al monograma automático?",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            self.branding = clear_brand_logo()
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudo quitar el logo",
                str(error),
            )
            return

        self._apply_branding()

    def _create_backup(self) -> None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M")
        destination, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar copia de seguridad",
            f"COMMERCEFLOW_BACKUP_{timestamp}.zip",
            "Archivo ZIP (*.zip)",
        )

        if not destination:
            return

        try:
            path = create_backup(destination)
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudo crear el respaldo",
                str(error),
            )
            return

        QMessageBox.information(
            self,
            "Copia de seguridad creada",
            f"El respaldo se guardó en:\n{path}",
        )

    def _clear_saved_stock(self) -> None:
        answer = QMessageBox.question(
            self,
            "Borrar stock guardado",
            (
                "Se eliminará el último stock normalizado de la base local.\n"
                "El catálogo, las tarifas, la estrategia y el historial "
                "no se modificarán.\n\n¿Continuar?"
            ),
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            clear_inventory_snapshot()
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudo borrar el stock",
                str(error),
            )
            return

        self.normalization_result = None
        self.products_card.set_value(
            "0",
            "Esperando archivo crudo.",
        )
        self.units_card.set_value(
            "0",
            "Se acumulan por número de pieza.",
        )
        self.alerts_card.set_value(
            "0",
            "Vacías, sin stock o alternativas filtradas.",
        )
        self.preview_table.setRowCount(0)
        self.step_status_labels["stock"].setText("No cargado")
        self.step_status_labels["normalized"].setText("Pendiente")
        self.import_page.set_stock_status(
            "Sin stock normalizado guardado."
        )
        self.wholesale_page.set_normalization(None)
        self._refresh_dashboard()
        self._refresh_settings()

    def _refresh_settings(self) -> None:
        try:
            stock = get_inventory_snapshot_status()
            history_count = get_history_count()
            logistics_count = get_catalog_count()
            sales = get_sales_database_status()
            wholesale_count = get_wholesale_history_count()
        except Exception:
            return

        self.settings_page.set_status(
            history_count=history_count,
            stock_count=stock.product_count,
            logistics_count=logistics_count,
            sales_count=sales.order_count,
            wholesale_count=wholesale_count,
            database_path=str(DATABASE_PATH),
        )
