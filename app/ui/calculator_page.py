from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.core.pricing_engine import PricingRun
from app.services.calculator_service import (
    SaleCalculatorInput,
    calculate_sale_breakdown,
)
from app.services.strategy_service import (
    FISCAL_MODE_OPTIONS,
    StrategyConfig,
)
from app.ui.widgets.charts import BreakdownChart
from app.ui.widgets.stat_card import StatCard


def _money(value: float) -> str:
    return (
        f"$ {value:,.2f}"
        .replace(",", "X")
        .replace(".", ",")
        .replace("X", ".")
    )


def _percent(value: float) -> str:
    return f"{value:.2f} %".replace(".", ",")


class SaleCalculatorPage(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.run: PricingRun | None = None
        self.strategy = StrategyConfig()
        self.items_by_pn: dict[str, object] = {}
        self._updating = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        content.setObjectName("MLCalculator")
        root = QVBoxLayout(content)
        root.setContentsMargins(24, 18, 24, 20)
        root.setSpacing(12)

        hero = QFrame()
        hero.setObjectName("MLHero")
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(22, 13, 22, 13)
        hero_layout.setSpacing(16)

        hero_copy = QVBoxLayout()
        hero_copy.setSpacing(5)
        title = QLabel("Calculadora de venta Mercado Libre")
        title.setObjectName("MLHeroTitle")

        self.subtitle = QLabel(
            "Visualizá el desglose económico y de caja de una venta."
        )
        self.subtitle.setObjectName("MLHeroSubtitle")
        self.subtitle.setWordWrap(True)

        hero_copy.addWidget(title)
        hero_copy.addWidget(self.subtitle)

        brand = QFrame()
        brand.setObjectName("MLBrandBadge")
        brand_layout = QHBoxLayout(brand)
        brand_layout.setContentsMargins(12, 8, 14, 8)
        brand_layout.setSpacing(8)
        brand_mark = QLabel("🤝")
        brand_mark.setObjectName("MLBrandMark")
        brand_mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand_mark.setFixedSize(34, 34)
        brand_text = QLabel("MERCADO LIBRE\nANÁLISIS DE PRICING")
        brand_text.setObjectName("MLBrandText")
        brand_layout.addWidget(brand_mark)
        brand_layout.addWidget(brand_text)

        hero_layout.addLayout(hero_copy, 1)
        hero_layout.addWidget(brand)
        root.addWidget(hero)

        selector_panel = QFrame()
        selector_panel.setObjectName("MLSelector")
        selector_layout = QHBoxLayout(selector_panel)
        selector_layout.setContentsMargins(16, 10, 16, 10)

        selector_label = QLabel("Cargar datos desde un PN")
        selector_label.setStyleSheet("font-weight:700;")

        self.pn_combo = QComboBox()
        self.pn_combo.setEditable(True)
        self.pn_combo.setInsertPolicy(
            QComboBox.InsertPolicy.NoInsert
        )
        self.pn_combo.setMinimumWidth(320)
        self.pn_combo.currentIndexChanged.connect(
            self._load_selected_pn
        )

        self.fiscal_badge = QLabel("")
        self.fiscal_badge.setObjectName("HelperText")

        mode_label = QLabel("Quiero")
        mode_label.setStyleSheet("font-weight:700;")
        self.mode_combo = QComboBox()
        self.mode_combo.addItem(
            "Calcular precio recomendado",
            "RECOMMEND",
        )
        self.mode_combo.addItem(
            "Evaluar un precio existente",
            "EVALUATE",
        )
        self.mode_combo.setMinimumWidth(250)

        selector_layout.addWidget(selector_label)
        selector_layout.addWidget(self.pn_combo, 1)
        selector_layout.addWidget(mode_label)
        selector_layout.addWidget(self.mode_combo)
        selector_layout.addWidget(self.fiscal_badge)
        root.addWidget(selector_panel)

        self.warning_frame = QFrame()
        self.warning_frame.setObjectName("InsightWarning")
        warning_layout = QVBoxLayout(self.warning_frame)
        warning_layout.setContentsMargins(14, 11, 14, 11)
        self.warning_label = QLabel("")
        self.warning_label.setWordWrap(True)
        warning_layout.addWidget(self.warning_label)
        self.warning_frame.setVisible(False)
        root.addWidget(self.warning_frame)

        inputs_panel = QFrame()
        inputs_panel.setObjectName("MLInputsPanel")
        inputs_layout = QVBoxLayout(inputs_panel)
        inputs_layout.setContentsMargins(18, 15, 18, 15)
        inputs_layout.setSpacing(10)

        self.inputs_title = QLabel("Definí el objetivo")
        self.inputs_title.setObjectName("PanelTitle")
        inputs_layout.addWidget(self.inputs_title)

        self.inputs_helper = QLabel(
            "Elegí el producto y el margen buscado. CommerceFlow calcula "
            "el precio completo con IVA, cargos y logística."
        )
        self.inputs_helper.setObjectName("HelperText")
        self.inputs_helper.setWordWrap(True)
        inputs_layout.addWidget(self.inputs_helper)

        self.final_price = self._money_spin(0, 1_000_000_000)
        self.replacement_cost = self._money_spin(
            0,
            1_000_000_000,
        )
        self.weight = self._number_spin(0, 10_000, 3, " kg")
        self.discount = self._number_spin(0, 99.99, 2, " %")
        self.commission = self._number_spin(0, 99.99, 2, " %")
        self.advertising = self._number_spin(0, 99.99, 2, " %")
        self.taxes = self._number_spin(0, 99.99, 2, " %")
        self.installments = self._number_spin(0, 99.99, 2, " %")
        self.installments_plan = QComboBox()
        self.installments_plan.addItem("Sin cuotas", 0.0)
        self.installments_plan.addItem(
            "3 a 12 cuotas con interés bajo · 5,00%",
            5.0,
        )
        self.installments_plan.addItem("3 cuotas · 8,40%", 8.40)
        self.installments_plan.addItem("6 cuotas · 12,30%", 12.30)
        self.installments_plan.addItem("9 cuotas · 15,70%", 15.70)
        self.installments_plan.addItem("12 cuotas · 19,20%", 19.20)
        self.installments_plan.addItem("Personalizado", None)
        self.other_variables = self._number_spin(
            0,
            99.99,
            2,
            " %",
        )
        self.fixed_cost = self._money_spin(0, 1_000_000_000)
        self.packaging = self._money_spin(0, 1_000_000_000)
        self.target_margin = self._number_spin(
            0,
            99.99,
            2,
            " %",
        )
        self.logistics_override = self._money_spin(
            0,
            1_000_000_000,
        )
        self.logistics_override.setSpecialValueText("Automático")

        primary_grid = QGridLayout()
        primary_grid.setHorizontalSpacing(14)
        primary_grid.setVerticalSpacing(11)

        self.final_price_field = self._field(
            "Precio final a evaluar",
            self.final_price,
        )
        self.replacement_cost_field = self._field(
            "Costo de reposición con IVA",
            self.replacement_cost,
        )
        self.weight_field = self._field("Peso facturable", self.weight)
        self.target_margin_field = self._field(
            "Margen que quiero obtener",
            self.target_margin,
        )
        self.discount_field = self._field(
            "Descuento visible",
            self.discount,
        )
        self.commission_field = self._field(
            "Cargo por vender",
            self.commission,
        )
        self.installments_plan_field = self._field(
            "Plan de cuotas",
            self.installments_plan,
        )
        self.installments_custom_field = self._field(
            "Costo de cuotas personalizado",
            self.installments,
        )
        self.installments_custom_field.setVisible(False)
        self.primary_fields = [
            self.final_price_field,
            self.replacement_cost_field,
            self.weight_field,
            self.target_margin_field,
            self.discount_field,
            self.commission_field,
            self.installments_plan_field,
            self.installments_custom_field,
        ]
        self.primary_grid = primary_grid
        inputs_layout.addLayout(primary_grid)

        self.strategy_summary = QLabel("")
        self.strategy_summary.setObjectName("HelperText")
        self.strategy_summary.setWordWrap(True)
        inputs_layout.addWidget(self.strategy_summary)

        self.advanced_toggle = QPushButton("Ver ajustes avanzados")
        self.advanced_toggle.setCheckable(True)
        self.advanced_toggle.setObjectName("MLAdvancedButton")
        self.advanced_toggle.setMaximumWidth(210)
        inputs_layout.addWidget(self.advanced_toggle)

        self.advanced_panel = QFrame()
        self.advanced_panel.setObjectName("MLAdvancedPanel")
        advanced_grid = QGridLayout(self.advanced_panel)
        advanced_grid.setContentsMargins(14, 14, 14, 14)
        advanced_grid.setHorizontalSpacing(14)
        advanced_grid.setVerticalSpacing(11)
        advanced_fields = [
            self._field("Publicidad", self.advertising),
            self._field("IIBB / no recuperables", self.taxes),
            self._field("Otros cargos variables", self.other_variables),
            self._field("Costo fijo", self.fixed_cost),
            self._field("Embalaje", self.packaging),
            self._field(
                "Cargo logístico manual",
                self.logistics_override,
            ),
        ]
        for index, field in enumerate(advanced_fields):
            advanced_grid.addWidget(field, index // 3, index % 3)
        self.advanced_panel.setVisible(False)
        inputs_layout.addWidget(self.advanced_panel)

        cards = QGridLayout()
        cards.setHorizontalSpacing(13)
        cards.setVerticalSpacing(13)

        self.publication_card = StatCard(
            "Publicá a",
            "$ 0",
            "Precio recomendado en Mercado Libre.",
            tone="ml-yellow",
        )
        self.customer_pays_card = StatCard(
            "El cliente paga",
            "$ 0",
            "Después del descuento visible.",
            tone="ml-blue",
        )
        self.payout_card = StatCard(
            "Recibís de Mercado Libre",
            "$ 0",
            "Antes de descontar el producto.",
            tone="ml-yellow",
        )
        self.profit_card = StatCard(
            "Te queda como contribución",
            "$ 0",
            "Después de costos y cargos configurados.",
            tone="ml-green",
        )
        self.margin_card = StatCard(
            "Margen obtenido",
            "0,00 %",
            "Margen validado neto de IVA.",
            tone="ml-blue",
        )
        self.logistics_card = StatCard(
            "Envío incluido",
            "$ 0",
            "Logística contemplada en el precio.",
            tone="ml-yellow",
        )

        card_widgets = [
            self.publication_card,
            self.customer_pays_card,
            self.payout_card,
            self.profit_card,
            self.margin_card,
            self.logistics_card,
        ]

        for index, card in enumerate(card_widgets):
            cards.addWidget(card, index // 3, index % 3)

        for card in card_widgets:
            card.setMinimumHeight(106)

        results_panel = QFrame()
        results_panel.setObjectName("MLResultsPanel")
        results_layout = QVBoxLayout(results_panel)
        results_layout.setContentsMargins(14, 12, 14, 14)
        results_layout.setSpacing(9)
        results_title = QLabel("Resultado recomendado")
        results_title.setObjectName("PanelTitle")
        results_layout.addWidget(results_title)
        results_layout.addLayout(cards)

        operating_row = QHBoxLayout()
        operating_row.setSpacing(14)
        operating_row.addWidget(inputs_panel, 5)
        operating_row.addWidget(results_panel, 7)
        root.addLayout(operating_row)

        body = QHBoxLayout()
        body.setSpacing(16)

        breakdown_panel = QFrame()
        breakdown_panel.setObjectName("Panel")
        breakdown_layout = QVBoxLayout(breakdown_panel)
        breakdown_layout.setContentsMargins(16, 13, 16, 13)

        breakdown_title = QLabel("Desglose visual")
        breakdown_title.setObjectName("PanelTitle")
        self.breakdown_chart = BreakdownChart(compact=True)

        breakdown_layout.addWidget(breakdown_title)
        breakdown_layout.addWidget(self.breakdown_chart)
        body.addWidget(breakdown_panel, 5)

        table_panel = QFrame()
        table_panel.setObjectName("Panel")
        table_layout = QVBoxLayout(table_panel)
        table_layout.setContentsMargins(16, 13, 16, 13)

        table_title = QLabel("Detalle económico y fiscal")
        table_title.setObjectName("PanelTitle")

        detail_tables = QHBoxLayout()
        detail_tables.setSpacing(8)
        self.table_left = self._detail_table()
        self.table_right = self._detail_table()
        detail_tables.addWidget(self.table_left)
        detail_tables.addWidget(self.table_right)

        self.logistics_detail = QLabel("")
        self.logistics_detail.setObjectName("HelperText")
        self.logistics_detail.setWordWrap(True)

        table_layout.addWidget(table_title)
        table_layout.addLayout(detail_tables)
        table_layout.addWidget(self.logistics_detail)
        body.addWidget(table_panel, 4)

        root.addLayout(body, 1)

        scroll.setWidget(content)
        outer.addWidget(scroll)

        for widget in (
            self.final_price,
            self.replacement_cost,
            self.weight,
            self.discount,
            self.commission,
            self.advertising,
            self.taxes,
            self.installments,
            self.other_variables,
            self.fixed_cost,
            self.packaging,
            self.target_margin,
            self.logistics_override,
        ):
            widget.valueChanged.connect(self._recalculate)

        self.mode_combo.currentIndexChanged.connect(
            self._update_mode
        )
        self.advanced_toggle.toggled.connect(
            self._toggle_advanced
        )
        self.installments_plan.currentIndexChanged.connect(
            self._installment_plan_changed
        )

        self.set_strategy(self.strategy)
        self._update_mode()

    def _field(self, label: str, widget: QWidget) -> QWidget:
        field = QWidget()
        layout = QVBoxLayout(field)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        label_widget = QLabel(label)
        label_widget.setObjectName("HelperText")
        layout.addWidget(label_widget)
        layout.addWidget(widget)
        return field

    def _detail_table(self) -> QTableWidget:
        table = QTableWidget(0, 3)
        table.setHorizontalHeaderLabels(
            ["Concepto", "Importe", "% venta"]
        )
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(23)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        table.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        table.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        header = table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        table.setMinimumHeight(310)
        table.setMaximumHeight(310)
        return table

    def _populate_detail_table(
        self,
        table: QTableWidget,
        rows: list[tuple[str, float]],
        base: float,
    ) -> None:
        table.setRowCount(len(rows))
        for row_index, (label, amount) in enumerate(rows):
            label_item = QTableWidgetItem(label)
            amount_item = QTableWidgetItem(_money(amount))
            rate_item = QTableWidgetItem(
                (
                    f"{amount / base * 100:.2f} %"
                    if base > 0
                    else "0,00 %"
                ).replace(".", ",")
            )
            amount_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight
                | Qt.AlignmentFlag.AlignVCenter
            )
            rate_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight
                | Qt.AlignmentFlag.AlignVCenter
            )
            table.setItem(row_index, 0, label_item)
            table.setItem(row_index, 1, amount_item)
            table.setItem(row_index, 2, rate_item)

    def _refresh_primary_fields(self) -> None:
        while self.primary_grid.count():
            self.primary_grid.takeAt(0)

        recommend = self._mode() == "RECOMMEND"
        custom_installments = self.installments_plan.currentData() is None
        visible_fields = [
            self.replacement_cost_field,
            self.weight_field,
            self.target_margin_field,
            self.discount_field,
            self.commission_field,
            self.installments_plan_field,
        ]
        if not recommend:
            visible_fields.insert(0, self.final_price_field)
        if custom_installments:
            visible_fields.append(self.installments_custom_field)

        for field in self.primary_fields:
            field.setVisible(field in visible_fields)

        for index, field in enumerate(visible_fields):
            self.primary_grid.addWidget(field, index // 3, index % 3)

    def _toggle_advanced(self, visible: bool) -> None:
        self.advanced_panel.setVisible(visible)
        self.advanced_toggle.setText(
            "Ocultar ajustes avanzados"
            if visible
            else "Ver ajustes avanzados"
        )

    def _installment_plan_changed(self, *_args) -> None:
        rate = self.installments_plan.currentData()
        custom = rate is None
        if not custom:
            self._updating = True
            self.installments.setValue(float(rate))
            self._updating = False
        self._refresh_primary_fields()
        self._recalculate()

    def _update_mode(self, *_args) -> None:
        recommend = self._mode() == "RECOMMEND"
        self._refresh_primary_fields()
        self.inputs_title.setText(
            "Definí el objetivo"
            if recommend
            else "Evaluá el precio actual"
        )
        self.inputs_helper.setText(
            (
                "Elegí el producto y el margen buscado. CommerceFlow "
                "calcula el precio completo con IVA, cargos y logística."
            )
            if recommend
            else (
                "Ingresá el precio que paga el comprador para compararlo "
                "con el precio recomendado."
            )
        )
        self._recalculate()

    def _mode(self) -> str:
        return str(self.mode_combo.currentData() or "RECOMMEND")

    def _money_spin(
        self,
        minimum: float,
        maximum: float,
    ) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setRange(minimum, maximum)
        spin.setDecimals(2)
        spin.setSingleStep(100)
        spin.setPrefix("$ ")
        spin.setGroupSeparatorShown(True)
        return spin

    def _number_spin(
        self,
        minimum: float,
        maximum: float,
        decimals: int,
        suffix: str,
    ) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setRange(minimum, maximum)
        spin.setDecimals(decimals)
        spin.setSingleStep(0.1)
        spin.setSuffix(suffix)
        spin.setGroupSeparatorShown(True)
        return spin

    def set_strategy(
        self,
        strategy: StrategyConfig,
    ) -> None:
        self.strategy = strategy
        self._updating = True
        self.discount.setValue(strategy.descuento_visible)
        self.commission.setValue(strategy.comision_ml)
        self.advertising.setValue(strategy.publicidad)
        self.taxes.setValue(strategy.impuestos)
        self.other_variables.setValue(strategy.otros_variables)
        self.fixed_cost.setValue(strategy.costo_fijo)
        self.packaging.setValue(strategy.embalaje)
        self.target_margin.setValue(strategy.rentabilidad_neta)
        self._updating = False

        label = FISCAL_MODE_OPTIONS.get(
            strategy.fiscal_mode,
            strategy.fiscal_mode,
        )
        self.fiscal_badge.setText(f"Modo: {label}")
        self.strategy_summary.setText(
            "Se aplican automáticamente: "
            f"comisión {_percent(strategy.comision_ml)} · "
            f"IIBB/no recuperables {_percent(strategy.impuestos)} · "
            f"IVA venta {_percent(strategy.iva_venta)} · "
            f"redondeo {strategy.redondeo.lower().replace('_', ' ')}."
        )

        if strategy.fiscal_mode == "RESPONSABLE_INSCRIPTO":
            self.subtitle.setText(
                "La utilidad se calcula sobre venta y costos netos de IVA. "
                "El saldo IVA y las percepciones se muestran por separado."
            )
        else:
            self.subtitle.setText(
                "Modo comercial histórico: los importes se trabajan "
                "directamente en bruto, sin débito ni crédito fiscal."
            )

        self._recalculate()

    def set_run(self, run: PricingRun | None) -> None:
        self.run = run
        self.items_by_pn = {}
        self.pn_combo.blockSignals(True)
        self.pn_combo.clear()
        self.pn_combo.addItem("Seleccionar PN…", "")

        if run is not None:
            for item in sorted(
                run.items,
                key=lambda value: value.pn.casefold(),
            ):
                self.items_by_pn[item.pn.upper()] = item
                self.pn_combo.addItem(
                    f"{item.pn} · {item.description[:55]}",
                    item.pn.upper(),
                )

        self.pn_combo.blockSignals(False)

    def _load_selected_pn(self, *_args) -> None:
        key = str(self.pn_combo.currentData() or "")
        item = self.items_by_pn.get(key)

        if item is None:
            return

        self._updating = True
        self.final_price.setValue(item.final_customer_price)
        self.replacement_cost.setValue(item.replacement_cost)
        self.weight.setValue(item.billable_weight_kg)
        self.logistics_override.setValue(0)
        self._updating = False
        self._recalculate()

    def _input(self) -> SaleCalculatorInput:
        return SaleCalculatorInput(
            final_sale_price=self.final_price.value(),
            replacement_cost=self.replacement_cost.value(),
            billable_weight_kg=self.weight.value(),
            visible_discount_pct=self.discount.value(),
            commission_pct=self.commission.value(),
            advertising_pct=self.advertising.value(),
            taxes_pct=self.taxes.value(),
            installments_pct=self.installments.value(),
            other_variables_pct=self.other_variables.value(),
            fixed_cost=self.fixed_cost.value(),
            packaging_cost=self.packaging.value(),
            target_margin_pct=self.target_margin.value(),
            logistics_override=self.logistics_override.value(),
            rounding_mode=self.strategy.redondeo,
            shipping_threshold=self.strategy.umbral_envio,
            high_shipping_threshold=
                self.strategy.umbral_tarifa_alta,
            fiscal_mode=self.strategy.fiscal_mode,
            vat_sale_pct=self.strategy.iva_venta,
            vat_purchases_pct=self.strategy.iva_compras,
            vat_ml_charges_pct=self.strategy.iva_cargos_ml,
            costs_include_vat=
                self.strategy.costos_incluyen_iva,
            ml_charges_include_vat=
                self.strategy.cargos_ml_incluyen_iva,
            tax_advances_pct=
                self.strategy.percepciones_pago_cuenta,
        )

    def _recalculate(self) -> None:
        if self._updating:
            return

        try:
            input_data = self._input()
            result = calculate_sale_breakdown(input_data)
            target_result = calculate_sale_breakdown(
                replace(
                    input_data,
                    final_sale_price=result.target_final_price,
                )
            )
        except Exception as error:
            self.logistics_detail.setText(str(error))
            return

        recommend = self._mode() == "RECOMMEND"
        scenario = target_result if recommend else result

        if recommend:
            self.publication_card.label_widget.setText("Publicá a")
            self.customer_pays_card.label_widget.setText(
                "El cliente paga"
            )
            publication_value = result.target_publication_price
            customer_value = result.target_final_price
            publication_note = (
                "Precio de lista antes del descuento visible."
                if input_data.visible_discount_pct > 0
                else "Precio recomendado para publicar."
            )
            customer_note = (
                f"Después del descuento del "
                f"{_percent(input_data.visible_discount_pct)}."
                if input_data.visible_discount_pct > 0
                else "Precio final de la operación."
            )
        else:
            self.publication_card.label_widget.setText(
                "Precio publicado evaluado"
            )
            self.customer_pays_card.label_widget.setText(
                "El cliente paga"
            )
            publication_value = result.equivalent_publication_price
            customer_value = result.final_sale_price
            publication_note = (
                "Precio antes del descuento visible."
            )
            customer_note = (
                f"Objetivo recomendado: "
                f"{_money(result.target_final_price)}."
            )

        self.publication_card.set_value(
            _money(publication_value),
            publication_note,
        )
        self.customer_pays_card.set_value(
            _money(customer_value),
            customer_note,
        )
        self.payout_card.set_value(
            _money(scenario.estimated_payout),
            (
                "Después de comisión, cuotas, envío, impuestos "
                "y percepciones."
            ),
        )
        self.profit_card.set_value(
            _money(scenario.net_profit),
            "Después del costo del producto y los cargos configurados.",
        )
        self.margin_card.set_value(
            _percent(scenario.net_margin * 100),
            (
                f"Objetivo: {_percent(input_data.target_margin_pct)} · "
                f"{'validado' if result.target_is_valid else 'no validado'}."
            ),
        )
        self.logistics_card.set_value(
            _money(scenario.logistics_total),
            f"{scenario.logistics_type} · {scenario.logistics_band}",
        )

        if recommend:
            gap_message = (
                "Precio recomendado validado después del redondeo "
                "y de recalcular la banda logística."
                if result.target_is_valid
                else "El precio recomendado requiere revisión."
            )
        else:
            gap_message = (
                f"El precio evaluado supera el objetivo en "
                f"{_money(result.price_gap_to_target)}."
                if result.price_gap_to_target >= 0
                else f"Faltan {_money(abs(result.price_gap_to_target))} "
                "para alcanzar el objetivo."
            )

        rows = [
            ("El cliente paga", scenario.final_sale_price, True),
            ("Recibís de Mercado Libre", scenario.estimated_payout, True),
            ("Comisión ML bruta", scenario.commission, False),
            ("Costo de cuotas", scenario.installments, False),
            ("Logística ML", scenario.logistics_total, False),
            ("IIBB / no recuperables", scenario.taxes, False),
            ("Percepciones / pagos a cuenta", scenario.tax_advances, False),
            ("Publicidad", scenario.advertising, False),
            ("Otros variables", scenario.other_variables, False),
            ("Fijos y embalaje", scenario.fixed_costs, False),
            ("Costo de reposición bruto", scenario.replacement_cost, False),
            ("Saldo IVA estimado", abs(scenario.vat_balance),
             scenario.vat_balance < 0),
            ("Te queda como contribución", scenario.net_profit,
             scenario.net_profit >= 0),
        ]
        self.breakdown_chart.set_data(rows)

        table_rows = [
            ("Precio publicado", publication_value),
            ("El cliente paga", scenario.final_sale_price),
            ("Deducciones para el cobro", scenario.payout_deductions),
            ("Recibís de Mercado Libre", scenario.estimated_payout),
            ("Venta neta sin IVA", scenario.sale_net_of_vat),
            ("IVA débito", scenario.vat_debit),
            ("Comisión ML bruta", scenario.commission),
            ("Costo de cuotas", scenario.installments),
            ("Costo por unidad ML", scenario.unit_cost_ml),
            ("Envío ML", scenario.shipping_ml),
            ("IIBB / no recuperables", scenario.taxes),
            ("Percepciones / pagos a cuenta", scenario.tax_advances),
            ("Publicidad bruta", scenario.advertising),
            ("Otros variables", scenario.other_variables),
            ("Fijos y embalaje brutos", scenario.fixed_costs),
            ("Costo reposición bruto", scenario.replacement_cost),
            ("Costo reposición neto", scenario.replacement_cost_net),
            ("IVA crédito producto", scenario.vat_credit_product),
            ("IVA crédito cargos ML", scenario.vat_credit_marketplace),
            ("IVA crédito total", scenario.vat_credit_total),
            ("Saldo IVA estimado", scenario.vat_balance),
            ("Te queda como contribución", scenario.net_profit),
            ("Contribución de caja", scenario.cash_profit_after_advances),
        ]

        base = scenario.final_sale_price
        split = (len(table_rows) + 1) // 2
        self._populate_detail_table(
            self.table_left,
            table_rows[:split],
            base,
        )
        self._populate_detail_table(
            self.table_right,
            table_rows[split:],
            base,
        )

        warnings = tuple(dict.fromkeys(result.warnings + scenario.warnings))
        self.warning_frame.setVisible(bool(warnings))
        self.warning_label.setText("\n".join(warnings))
        validation = (
            "PRECIO OBJETIVO VALIDADO"
            if result.target_is_valid
            else "PRECIO OBJETIVO NO VALIDADO"
        )
        self.logistics_detail.setText(
            f"{gap_message} · {scenario.logistics_type} · "
            f"{scenario.logistics_band} · {validation}"
        )
