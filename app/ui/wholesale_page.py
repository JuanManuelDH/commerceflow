from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.services.normalizer_service import NormalizationResult
from app.services.wholesale_list_service import (
    WholesaleHistoryEntry,
    WholesaleListOptions,
    WholesaleListRun,
    build_wholesale_list,
    default_export_basename,
    delete_wholesale_list,
    export_wholesale_excel,
    export_wholesale_pdf,
    list_wholesale_history,
    load_wholesale_list,
    save_wholesale_list,
)
from app.ui.widgets.stat_card import StatCard


def _money(value: float | None) -> str:
    if value is None:
        return "—"

    return (
        f"$ {value:,.2f}"
        .replace(",", "X")
        .replace(".", ",")
        .replace("X", ".")
    )


def _number(value: float) -> str:
    return (
        f"{value:,.2f}"
        .replace(",", "X")
        .replace(".", ",")
        .replace("X", ".")
    )


class WholesaleListsPage(QWidget):
    history_changed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.normalization: NormalizationResult | None = None
        self.current_run: WholesaleListRun | None = None
        self._loading_form = False

        root = QVBoxLayout(self)
        root.setContentsMargins(34, 28, 34, 28)
        root.setSpacing(17)

        header = QHBoxLayout()
        heading = QVBoxLayout()
        heading.setSpacing(4)

        title = QLabel("Listas de precios mayoristas")
        title.setObjectName("TopTitle")

        subtitle = QLabel(
            "Generá listas comerciales desde el stock normalizado, "
            "con precio normal, ofertas equalizadas, IVA opcional "
            "y una revisión previa antes de exportar."
        )
        subtitle.setObjectName("TopSubtitle")
        subtitle.setWordWrap(True)

        heading.addWidget(title)
        heading.addWidget(subtitle)

        self.stock_status = QLabel("Sin stock normalizado")
        self.stock_status.setObjectName("HelperText")
        self.stock_status.setAlignment(
            Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignTop
        )

        header.addLayout(heading, 1)
        header.addWidget(self.stock_status)
        root.addLayout(header)

        configuration = QFrame()
        configuration.setObjectName("Panel")
        configuration_layout = QVBoxLayout(configuration)
        configuration_layout.setContentsMargins(20, 18, 20, 18)
        configuration_layout.setSpacing(13)

        config_title = QLabel("1. Configurar la lista")
        config_title.setObjectName("PanelTitle")

        helper = QLabel(
            "El margen es interno y no aparece en los archivos "
            "entregados al cliente."
        )
        helper.setObjectName("PanelDescription")
        helper.setWordWrap(True)

        configuration_layout.addWidget(config_title)
        configuration_layout.addWidget(helper)

        form = QGridLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)

        self.client_input = QLineEdit()
        self.client_input.setPlaceholderText("Ej.: Cliente Demo")
        self.client_input.setMaxLength(80)

        self.validity_input = QLineEdit()
        self.validity_input.setPlaceholderText("Ej.: 31/08/2026")
        self.validity_input.setMaxLength(80)

        self.margin_input = QDoubleSpinBox()
        self.margin_input.setRange(0, 500)
        self.margin_input.setDecimals(2)
        self.margin_input.setSingleStep(1)
        self.margin_input.setSuffix(" %")
        self.margin_input.setValue(10)

        form.addLayout(
            self._field("Cliente", self.client_input),
            0,
            0,
        )
        form.addLayout(
            self._field("Vigencia", self.validity_input),
            0,
            1,
        )
        form.addLayout(
            self._field("Margen sobre costo", self.margin_input),
            0,
            2,
        )

        options_frame = QFrame()
        options_frame.setObjectName("StrategyNotice")
        options_layout = QGridLayout(options_frame)
        options_layout.setContentsMargins(15, 12, 15, 12)
        options_layout.setHorizontalSpacing(20)
        options_layout.setVerticalSpacing(8)

        self.include_vat = QCheckBox("Incluir precios con IVA (21%)")
        self.include_vat.setChecked(True)

        self.omit_without_price = QCheckBox(
            "Omitir productos sin precio"
        )
        self.omit_without_price.setChecked(True)

        self.omit_without_stock = QCheckBox(
            "Omitir productos sin stock"
        )
        self.omit_without_stock.setChecked(False)

        self.include_alternatives = QCheckBox(
            "Incluir piezas alternativas X"
        )
        self.include_alternatives.setChecked(True)
        self.include_alternatives.setToolTip(
            "Solo estarán disponibles las alternativas X que hayan sido "
            "conservadas al importar y normalizar el stock."
        )

        options_layout.addWidget(self.include_vat, 0, 0)
        options_layout.addWidget(self.omit_without_price, 0, 1)
        options_layout.addWidget(self.omit_without_stock, 1, 0)
        options_layout.addWidget(self.include_alternatives, 1, 1)

        form.addWidget(options_frame, 1, 0, 1, 3)
        configuration_layout.addLayout(form)

        actions = QHBoxLayout()

        self.preview_button = QPushButton("Revisar lista")
        self.preview_button.setProperty("primary", True)
        self.preview_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.preview_button.clicked.connect(self._preview)

        self.save_button = QPushButton("Guardar lista definitiva")
        self.save_button.setProperty("secondary", True)
        self.save_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_button.setEnabled(False)
        self.save_button.clicked.connect(self._save_current)

        self.excel_button = QPushButton("Exportar Excel")
        self.excel_button.setProperty("secondary", True)
        self.excel_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.excel_button.setEnabled(False)
        self.excel_button.clicked.connect(self._export_excel)

        self.pdf_button = QPushButton("Exportar PDF")
        self.pdf_button.setProperty("secondary", True)
        self.pdf_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pdf_button.setEnabled(False)
        self.pdf_button.clicked.connect(self._export_pdf)

        actions.addWidget(self.preview_button)
        actions.addWidget(self.save_button)
        actions.addStretch()
        actions.addWidget(self.excel_button)
        actions.addWidget(self.pdf_button)
        configuration_layout.addLayout(actions)
        root.addWidget(configuration)

        cards = QGridLayout()
        cards.setHorizontalSpacing(13)

        self.included_card = StatCard(
            "PN incluidos",
            "0",
            "Esperando una vista previa.",
        )
        self.units_card = StatCard(
            "Unidades",
            "0",
            "Disponibilidad acumulada.",
        )
        self.offers_card = StatCard(
            "Ofertas reales",
            "0",
            "Equalizado menor al precio normal.",
        )
        self.omitted_card = StatCard(
            "Omitidos",
            "0",
            "Por las opciones elegidas.",
        )
        self.range_card = StatCard(
            "Rango PVP sin IVA",
            "—",
            "Precio normal mínimo y máximo.",
        )

        for column, card in enumerate(
            [
                self.included_card,
                self.units_card,
                self.offers_card,
                self.omitted_card,
                self.range_card,
            ]
        ):
            cards.addWidget(card, 0, column)

        root.addLayout(cards)

        self.warning_frame = QFrame()
        self.warning_frame.setObjectName("InsightWarning")
        warning_layout = QVBoxLayout(self.warning_frame)
        warning_layout.setContentsMargins(14, 11, 14, 11)
        self.warning_label = QLabel("")
        self.warning_label.setWordWrap(True)
        warning_layout.addWidget(self.warning_label)
        self.warning_frame.setVisible(False)
        root.addWidget(self.warning_frame)

        self.tabs = QTabWidget()
        self.tabs.addTab(
            self._build_preview_tab(),
            "Vista previa",
        )
        self.tabs.addTab(
            self._build_equalized_tab(),
            "Equalizados para revisar",
        )
        self.tabs.addTab(
            self._build_history_tab(),
            "Historial",
        )
        root.addWidget(self.tabs, 1)

        for control in (
            self.client_input,
            self.validity_input,
        ):
            control.textChanged.connect(self._invalidate_preview)

        self.margin_input.valueChanged.connect(self._invalidate_preview)

        for control in (
            self.include_vat,
            self.omit_without_price,
            self.omit_without_stock,
            self.include_alternatives,
        ):
            control.toggled.connect(self._invalidate_preview)

        self.refresh_history()

    def _field(self, label: str, widget) -> QVBoxLayout:
        layout = QVBoxLayout()
        layout.setSpacing(5)
        label_widget = QLabel(label)
        label_widget.setObjectName("HelperText")
        layout.addWidget(label_widget)
        layout.addWidget(widget)
        return layout

    def _build_preview_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.setSpacing(10)

        controls = QHBoxLayout()

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(
            "Buscar PN o descripción…"
        )
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(
            self._filter_preview
        )

        self.preview_counter = QLabel("Sin vista previa")
        self.preview_counter.setObjectName("HelperText")

        controls.addWidget(self.search_input, 1)
        controls.addWidget(self.preview_counter)
        layout.addLayout(controls)

        self.preview_table = QTableWidget(0, 8)
        self.preview_table.setHorizontalHeaderLabels(
            [
                "PN",
                "Descripción",
                "Disponible",
                "PVP sin IVA",
                "PVP con IVA",
                "Oferta sin IVA",
                "Oferta con IVA",
                "Observación",
            ]
        )
        self.preview_table.verticalHeader().setVisible(False)
        self.preview_table.setAlternatingRowColors(True)
        self.preview_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.preview_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.preview_table.setSortingEnabled(True)

        header = self.preview_table.horizontalHeader()
        header.setSectionResizeMode(
            0,
            QHeaderView.ResizeMode.ResizeToContents,
        )
        header.setSectionResizeMode(
            1,
            QHeaderView.ResizeMode.Stretch,
        )
        for column in range(2, 8):
            header.setSectionResizeMode(
                column,
                QHeaderView.ResizeMode.ResizeToContents,
            )

        layout.addWidget(self.preview_table)
        return page

    def _build_equalized_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.setSpacing(10)

        helper = QLabel(
            "Estos precios equalizados no se publican como oferta "
            "porque son iguales o mayores que el PVP normal."
        )
        helper.setObjectName("PanelDescription")
        helper.setWordWrap(True)
        layout.addWidget(helper)

        self.equalized_table = QTableWidget(0, 6)
        self.equalized_table.setHorizontalHeaderLabels(
            [
                "PN",
                "Descripción",
                "Precio normal",
                "Precio equalizado",
                "Diferencia",
                "Diferencia %",
            ]
        )
        self.equalized_table.verticalHeader().setVisible(False)
        self.equalized_table.setAlternatingRowColors(True)
        self.equalized_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.equalized_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.equalized_table.setSortingEnabled(True)

        header = self.equalized_table.horizontalHeader()
        header.setSectionResizeMode(
            0,
            QHeaderView.ResizeMode.ResizeToContents,
        )
        header.setSectionResizeMode(
            1,
            QHeaderView.ResizeMode.Stretch,
        )
        for column in range(2, 6):
            header.setSectionResizeMode(
                column,
                QHeaderView.ResizeMode.ResizeToContents,
            )

        layout.addWidget(self.equalized_table)
        return page

    def _build_history_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.setSpacing(10)

        buttons = QHBoxLayout()

        open_button = QPushButton("Abrir lista")
        open_button.setProperty("secondary", True)
        open_button.setCursor(Qt.CursorShape.PointingHandCursor)
        open_button.clicked.connect(self._open_history)

        excel_button = QPushButton("Exportar Excel")
        excel_button.setProperty("secondary", True)
        excel_button.setCursor(Qt.CursorShape.PointingHandCursor)
        excel_button.clicked.connect(self._export_history_excel)

        pdf_button = QPushButton("Exportar PDF")
        pdf_button.setProperty("secondary", True)
        pdf_button.setCursor(Qt.CursorShape.PointingHandCursor)
        pdf_button.clicked.connect(self._export_history_pdf)

        delete_button = QPushButton("Eliminar")
        delete_button.setProperty("secondary", True)
        delete_button.setCursor(Qt.CursorShape.PointingHandCursor)
        delete_button.clicked.connect(self._delete_history)

        refresh_button = QPushButton("Actualizar")
        refresh_button.setProperty("secondary", True)
        refresh_button.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh_button.clicked.connect(self.refresh_history)

        buttons.addWidget(open_button)
        buttons.addWidget(excel_button)
        buttons.addWidget(pdf_button)
        buttons.addStretch()
        buttons.addWidget(delete_button)
        buttons.addWidget(refresh_button)
        layout.addLayout(buttons)

        self.history_table = QTableWidget(0, 9)
        self.history_table.setHorizontalHeaderLabels(
            [
                "ID",
                "Fecha",
                "Cliente",
                "Vigencia",
                "Margen",
                "PN",
                "Unidades",
                "Ofertas",
                "Stock origen",
            ]
        )
        self.history_table.verticalHeader().setVisible(False)
        self.history_table.setAlternatingRowColors(True)
        self.history_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.history_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.history_table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.history_table.doubleClicked.connect(self._open_history)

        header = self.history_table.horizontalHeader()
        header.setSectionResizeMode(
            0,
            QHeaderView.ResizeMode.ResizeToContents,
        )
        header.setSectionResizeMode(
            1,
            QHeaderView.ResizeMode.ResizeToContents,
        )
        header.setSectionResizeMode(
            2,
            QHeaderView.ResizeMode.Stretch,
        )
        for column in range(3, 9):
            header.setSectionResizeMode(
                column,
                QHeaderView.ResizeMode.ResizeToContents,
            )

        layout.addWidget(self.history_table)
        return page

    def set_normalization(
        self,
        normalization: NormalizationResult | None,
    ) -> None:
        self.normalization = normalization
        self._invalidate_preview()

        if normalization is None:
            self.stock_status.setText("Sin stock normalizado")
            self.preview_button.setEnabled(False)
            return

        self.stock_status.setText(
            (
                f"{normalization.product_count:,} PN · "
                f"{normalization.total_units:,.0f} unidades · "
                f"{normalization.source_path.name or 'Stock guardado'}"
            )
            .replace(",", "X")
            .replace(".", ",")
            .replace("X", ".")
        )
        self.preview_button.setEnabled(True)

    def _options(self) -> WholesaleListOptions:
        return WholesaleListOptions(
            client=self.client_input.text(),
            validity=self.validity_input.text(),
            margin_pct=self.margin_input.value(),
            include_vat=self.include_vat.isChecked(),
            omit_without_price=self.omit_without_price.isChecked(),
            omit_without_stock=self.omit_without_stock.isChecked(),
            include_alternatives=self.include_alternatives.isChecked(),
        )

    def _invalidate_preview(self, *_args) -> None:
        if self._loading_form:
            return

        self.current_run = None
        self.save_button.setText("Guardar lista definitiva")
        self.save_button.setEnabled(False)
        self.excel_button.setEnabled(False)
        self.pdf_button.setEnabled(False)
        self.warning_frame.setVisible(False)
        self.preview_table.setRowCount(0)
        self.equalized_table.setRowCount(0)
        self.preview_counter.setText(
            "Configuración modificada: revisá nuevamente."
        )

    def _preview(self) -> None:
        if self.normalization is None:
            QMessageBox.warning(
                self,
                "Falta el stock",
                "Importá y normalizá el stock antes de generar una lista.",
            )
            return

        try:
            run = build_wholesale_list(
                self.normalization,
                self._options(),
            )
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudo preparar la lista",
                str(error),
            )
            return

        self.current_run = run
        self._show_run(run)
        self.save_button.setEnabled(True)
        self.excel_button.setEnabled(True)
        self.pdf_button.setEnabled(True)
        self.tabs.setCurrentIndex(0)

    def _show_run(self, run: WholesaleListRun) -> None:
        summary = run.summary
        omitted = (
            summary.omitted_without_stock
            + summary.omitted_without_price
            + summary.omitted_alternatives
        )

        self.included_card.set_value(
            f"{summary.included:,}".replace(",", "."),
            f"Desde {summary.source_rows:,} PN de origen.".replace(",", "."),
        )
        self.units_card.set_value(
            _number(summary.units),
            "Disponibilidad publicada.",
        )
        self.offers_card.set_value(
            f"{summary.with_offer:,}".replace(",", "."),
            (
                f"{summary.discarded_offers:,} equalizados descartados."
                .replace(",", ".")
            ),
        )
        self.omitted_card.set_value(
            f"{omitted:,}".replace(",", "."),
            (
                f"Sin precio: {summary.omitted_without_price:,} · "
                f"Sin stock: {summary.omitted_without_stock:,} · "
                f"Alternativas: {summary.omitted_alternatives:,}"
            ).replace(",", "."),
        )
        self.range_card.set_value(
            (
                f"{_money(summary.minimum_price)} — "
                f"{_money(summary.maximum_price)}"
                if summary.minimum_price is not None
                else "—"
            ),
            "PVP normal sin IVA.",
        )

        if run.warnings:
            self.warning_label.setText(
                " • ".join(run.warnings)
            )
            self.warning_frame.setVisible(True)
        else:
            self.warning_frame.setVisible(False)

        self._populate_preview(run)
        self._populate_equalized(run)

    def _populate_preview(self, run: WholesaleListRun) -> None:
        self.preview_table.setSortingEnabled(False)
        self.preview_table.setRowCount(len(run.items))

        for row_index, item in enumerate(run.items):
            values = [
                item.pn,
                item.description,
                _number(item.available),
                _money(item.normal_price_without_vat),
                (
                    _money(item.normal_price_with_vat)
                    if run.options.include_vat
                    else "—"
                ),
                _money(item.offer_price_without_vat),
                (
                    _money(item.offer_price_with_vat)
                    if run.options.include_vat
                    else "—"
                ),
                item.observation or "—",
            ]

            for column_index, value in enumerate(values):
                cell = QTableWidgetItem(value)
                cell.setData(
                    Qt.ItemDataRole.UserRole,
                    f"{item.pn} {item.description}".casefold(),
                )

                if column_index in {2, 3, 4, 5, 6}:
                    cell.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight
                        | Qt.AlignmentFlag.AlignVCenter
                    )

                self.preview_table.setItem(
                    row_index,
                    column_index,
                    cell,
                )

        self.preview_table.setColumnHidden(
            4,
            not run.options.include_vat,
        )
        self.preview_table.setColumnHidden(
            6,
            not run.options.include_vat,
        )
        self.preview_table.setSortingEnabled(True)
        self._filter_preview()

    def _populate_equalized(self, run: WholesaleListRun) -> None:
        self.equalized_table.setSortingEnabled(False)
        self.equalized_table.setRowCount(
            len(run.discarded_equalized)
        )

        for row_index, item in enumerate(
            run.discarded_equalized
        ):
            values = [
                item.pn,
                item.description,
                _money(item.normal_price),
                _money(item.equalized_price),
                _money(item.difference),
                f"{item.difference_pct:.2f} %".replace(".", ","),
            ]

            for column_index, value in enumerate(values):
                cell = QTableWidgetItem(value)

                if column_index >= 2:
                    cell.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight
                        | Qt.AlignmentFlag.AlignVCenter
                    )

                self.equalized_table.setItem(
                    row_index,
                    column_index,
                    cell,
                )

        self.equalized_table.setSortingEnabled(True)
        self.tabs.setTabText(
            1,
            (
                f"Equalizados para revisar "
                f"({len(run.discarded_equalized):,})"
            ).replace(",", "."),
        )

    def _filter_preview(self) -> None:
        search = self.search_input.text().strip().casefold()
        visible = 0

        for row in range(self.preview_table.rowCount()):
            cell = self.preview_table.item(row, 0)
            searchable = (
                str(cell.data(Qt.ItemDataRole.UserRole))
                if cell is not None
                else ""
            )
            show = not search or search in searchable
            self.preview_table.setRowHidden(row, not show)

            if show:
                visible += 1

        self.preview_counter.setText(
            f"{visible:,} PN visibles".replace(",", ".")
        )

    def _ensure_saved(self) -> WholesaleListRun | None:
        if self.current_run is None:
            QMessageBox.warning(
                self,
                "Falta la vista previa",
                "Primero pulsá Revisar lista.",
            )
            return None

        if self.current_run.list_id is None:
            try:
                save_wholesale_list(self.current_run)
            except Exception as error:
                QMessageBox.critical(
                    self,
                    "No se pudo guardar la lista",
                    str(error),
                )
                return None

            self.refresh_history()
            self.history_changed.emit()
            self.save_button.setText(
                f"Lista guardada #{self.current_run.list_id}"
            )
            self.save_button.setEnabled(False)

        return self.current_run

    def _save_current(self) -> None:
        run = self._ensure_saved()

        if run is None:
            return

        QMessageBox.information(
            self,
            "Lista mayorista guardada",
            (
                f"Lista #{run.list_id}\n"
                f"Cliente: {run.options.client}\n"
                f"PN incluidos: {run.summary.included:,}\n\n"
                "Ya podés exportarla a Excel o PDF."
            ).replace(",", "."),
        )

    def _export_excel(self) -> None:
        run = self._ensure_saved()

        if run is None:
            return

        filename = default_export_basename(run) + ".xlsx"
        destination, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar lista mayorista en Excel",
            filename,
            "Libro de Excel (*.xlsx)",
        )

        if not destination:
            return

        try:
            path = export_wholesale_excel(run, destination)
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudo exportar Excel",
                str(error),
            )
            return

        self.refresh_history()
        QMessageBox.information(
            self,
            "Excel exportado",
            f"Archivo guardado en:\n{path}",
        )

    def _export_pdf(self) -> None:
        run = self._ensure_saved()

        if run is None:
            return

        filename = default_export_basename(run) + ".pdf"
        destination, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar lista mayorista en PDF",
            filename,
            "Documento PDF (*.pdf)",
        )

        if not destination:
            return

        try:
            path = export_wholesale_pdf(run, destination)
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudo exportar PDF",
                str(error),
            )
            return

        self.refresh_history()
        QMessageBox.information(
            self,
            "PDF exportado",
            f"Archivo guardado en:\n{path}",
        )

    def refresh_history(self) -> None:
        try:
            entries = list_wholesale_history()
        except Exception:
            entries = []

        self.history_table.setRowCount(len(entries))

        for row_index, entry in enumerate(entries):
            try:
                created = datetime.fromisoformat(
                    entry.created_at.replace("Z", "+00:00")
                ).strftime("%d/%m/%Y %H:%M")
            except Exception:
                created = entry.created_at

            values = [
                str(entry.list_id),
                created,
                entry.client,
                entry.validity,
                f"{entry.margin_pct:.2f} %".replace(".", ","),
                f"{entry.included:,}".replace(",", "."),
                _number(entry.units),
                f"{entry.with_offer:,}".replace(",", "."),
                entry.source_file,
            ]

            for column_index, value in enumerate(values):
                cell = QTableWidgetItem(value)
                cell.setData(
                    Qt.ItemDataRole.UserRole,
                    entry.list_id,
                )

                if column_index in {0, 4, 5, 6, 7}:
                    cell.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight
                        | Qt.AlignmentFlag.AlignVCenter
                    )

                self.history_table.setItem(
                    row_index,
                    column_index,
                    cell,
                )

        if entries:
            self.history_table.selectRow(0)

    def _selected_history_id(self) -> int | None:
        row = self.history_table.currentRow()

        if row < 0:
            return None

        cell = self.history_table.item(row, 0)

        if cell is None:
            return None

        value = cell.data(Qt.ItemDataRole.UserRole)
        return int(value) if value is not None else None

    def _load_selected_history(self) -> WholesaleListRun | None:
        list_id = self._selected_history_id()

        if list_id is None:
            QMessageBox.warning(
                self,
                "Seleccioná una lista",
                "Elegí una fila del historial.",
            )
            return None

        try:
            return load_wholesale_list(list_id)
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudo abrir la lista",
                str(error),
            )
            return None

    def _open_history(self, *_args) -> None:
        run = self._load_selected_history()

        if run is None:
            return

        self._loading_form = True
        self.client_input.setText(run.options.client)
        self.validity_input.setText(run.options.validity)
        self.margin_input.setValue(run.options.margin_pct)
        self.include_vat.setChecked(run.options.include_vat)
        self.omit_without_price.setChecked(
            run.options.omit_without_price
        )
        self.omit_without_stock.setChecked(
            run.options.omit_without_stock
        )
        self.include_alternatives.setChecked(
            run.options.include_alternatives
        )
        self._loading_form = False

        self.current_run = run
        self._show_run(run)
        self.save_button.setText(
            f"Lista guardada #{run.list_id}"
        )
        self.save_button.setEnabled(False)
        self.excel_button.setEnabled(True)
        self.pdf_button.setEnabled(True)
        self.tabs.setCurrentIndex(0)

    def _export_history_excel(self) -> None:
        run = self._load_selected_history()

        if run is None:
            return

        self.current_run = run
        self._export_excel()

    def _export_history_pdf(self) -> None:
        run = self._load_selected_history()

        if run is None:
            return

        self.current_run = run
        self._export_pdf()

    def _delete_history(self) -> None:
        list_id = self._selected_history_id()

        if list_id is None:
            QMessageBox.warning(
                self,
                "Seleccioná una lista",
                "Elegí una fila del historial.",
            )
            return

        answer = QMessageBox.question(
            self,
            "Eliminar lista mayorista",
            (
                f"¿Eliminar la lista #{list_id} del historial?\n\n"
                "Los archivos Excel o PDF ya exportados no se borrarán."
            ),
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            delete_wholesale_list(list_id)
        except Exception as error:
            QMessageBox.critical(
                self,
                "No se pudo eliminar",
                str(error),
            )
            return

        if (
            self.current_run is not None
            and self.current_run.list_id == list_id
        ):
            self._invalidate_preview()

        self.refresh_history()
        self.history_changed.emit()
