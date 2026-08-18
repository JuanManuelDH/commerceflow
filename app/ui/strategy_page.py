from __future__ import annotations

from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.services.strategy_service import (
    FISCAL_MODE_OPTIONS,
    ROUNDING_OPTIONS,
    StrategyConfig,
    load_strategy,
    save_strategy,
)


class StrategyPage(QWidget):
    strategy_saved = Signal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.inputs: dict[str, QDoubleSpinBox] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(34, 28, 34, 28)
        root.setSpacing(18)

        header = QHBoxLayout()
        heading = QVBoxLayout()
        heading.setSpacing(4)

        title = QLabel("Estrategia comercial y fiscal")
        title.setObjectName("TopTitle")

        subtitle = QLabel(
            "Definí qué cargos debe cubrir cada precio y cómo medir "
            "la rentabilidad: sobre caja histórica o sobre importes netos de IVA."
        )
        subtitle.setObjectName("TopSubtitle")
        subtitle.setWordWrap(True)

        heading.addWidget(title)
        heading.addWidget(subtitle)

        self.save_button = QPushButton("Guardar estrategia")
        self.save_button.setProperty("primary", True)
        self.save_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_button.clicked.connect(self.save)

        header.addLayout(heading, 1)
        header.addWidget(
            self.save_button,
            0,
            Qt.AlignmentFlag.AlignTop,
        )
        root.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet(
            "QScrollArea { background:transparent; }"
        )

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 4, 4)
        content_layout.setSpacing(15)

        explanation = QFrame()
        explanation.setObjectName("StrategyNotice")
        explanation_layout = QVBoxLayout(explanation)
        explanation_layout.setContentsMargins(18, 15, 18, 15)
        explanation_layout.setSpacing(5)

        explanation_title = QLabel("Qué cambia con el modo fiscal")
        explanation_title.setStyleSheet(
            "font-size:15px;font-weight:700;"
        )

        self.explanation_text = QLabel("")
        self.explanation_text.setObjectName("PanelDescription")
        self.explanation_text.setWordWrap(True)

        explanation_layout.addWidget(explanation_title)
        explanation_layout.addWidget(self.explanation_text)
        content_layout.addWidget(explanation)

        grid = QGridLayout()
        grid.setHorizontalSpacing(15)
        grid.setVerticalSpacing(15)
        grid.addWidget(self._build_variable_card(), 0, 0)
        grid.addWidget(self._build_logistics_card(), 0, 1)
        grid.addWidget(self._build_fiscal_card(), 1, 0, 1, 2)
        grid.addWidget(self._build_rounding_card(), 2, 0, 1, 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        content_layout.addLayout(grid)

        self.status = QLabel("")
        self.status.setObjectName("StrategySaved")
        self.status.setWordWrap(True)
        content_layout.addWidget(self.status)
        content_layout.addStretch()

        scroll.setWidget(content)
        root.addWidget(scroll, 1)
        self.load()

    def _card(
        self,
        title_text: str,
        description_text: str,
    ) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("Panel")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(21, 19, 21, 20)
        layout.setSpacing(13)

        title = QLabel(title_text)
        title.setObjectName("PanelTitle")

        description = QLabel(description_text)
        description.setObjectName("PanelDescription")
        description.setWordWrap(True)

        layout.addWidget(title)
        layout.addWidget(description)
        return card, layout

    def _percentage_input(self, key: str) -> QDoubleSpinBox:
        widget = QDoubleSpinBox()
        widget.setRange(0, 99.99)
        widget.setDecimals(2)
        widget.setSingleStep(0.25)
        widget.setSuffix(" %")
        widget.setMinimumWidth(170)
        self.inputs[key] = widget
        return widget

    def _money_input(self, key: str) -> QDoubleSpinBox:
        widget = QDoubleSpinBox()
        widget.setRange(0, 999_999_999)
        widget.setDecimals(2)
        widget.setSingleStep(100)
        widget.setPrefix("$ ")
        widget.setGroupSeparatorShown(True)
        widget.setMinimumWidth(190)
        self.inputs[key] = widget
        return widget

    def _number_input(self, key: str) -> QDoubleSpinBox:
        widget = QDoubleSpinBox()
        widget.setRange(1, 100_000)
        widget.setDecimals(0)
        widget.setSingleStep(100)
        widget.setGroupSeparatorShown(True)
        widget.setMinimumWidth(190)
        self.inputs[key] = widget
        return widget

    def _build_variable_card(self) -> QFrame:
        card, layout = self._card(
            "Rentabilidad y cargos variables",
            "Comisión, publicidad e impuestos se estiman sobre "
            "el precio final pagado por el comprador.",
        )

        form = QFormLayout()
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(12)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        form.addRow(
            "Margen de contribución objetivo",
            self._percentage_input("rentabilidad_neta"),
        )
        form.addRow(
            "Descuento visible ML",
            self._percentage_input("descuento_visible"),
        )
        form.addRow(
            "Comisión Mercado Libre",
            self._percentage_input("comision_ml"),
        )
        form.addRow(
            "Publicidad",
            self._percentage_input("publicidad"),
        )
        form.addRow(
            "IIBB y otros impuestos no recuperables",
            self._percentage_input("impuestos"),
        )
        form.addRow(
            "Otros cargos variables",
            self._percentage_input("otros_variables"),
        )

        note = QLabel(
            "No cargues el IVA del 21% en «impuestos no recuperables». "
            "El IVA se separa en el bloque fiscal cuando corresponde."
        )
        note.setObjectName("HelperText")
        note.setWordWrap(True)

        layout.addLayout(form)
        layout.addWidget(note)
        return card

    def _build_logistics_card(self) -> QFrame:
        card, layout = self._card(
            "Cargos fijos y logística",
            "El costo por unidad o el envío se toma automáticamente "
            "de las tablas cargadas.",
        )

        form = QFormLayout()
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(12)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        form.addRow(
            "Cargo fijo manual por unidad",
            self._money_input("costo_fijo"),
        )
        form.addRow(
            "Embalaje por unidad",
            self._money_input("embalaje"),
        )
        form.addRow(
            "Envío a cargo del vendedor desde",
            self._money_input("umbral_envio"),
        )
        form.addRow(
            "Tarifa alta desde",
            self._money_input("umbral_tarifa_alta"),
        )
        form.addRow(
            "Factor volumétrico",
            self._number_input("factor_volumetrico"),
        )

        note = QLabel(
            "Factor validado: 4000. Peso facturable = mayor entre "
            "peso físico y peso volumétrico."
        )
        note.setObjectName("HelperText")
        note.setWordWrap(True)

        layout.addLayout(form)
        layout.addWidget(note)
        return card

    def _build_fiscal_card(self) -> QFrame:
        card, layout = self._card(
            "Tratamiento de IVA y pagos a cuenta",
            "El modo Responsable Inscripto calcula utilidad sobre "
            "venta, costos y cargos netos de IVA.",
        )

        top = QHBoxLayout()
        label = QLabel("Modo fiscal")
        label.setStyleSheet("font-weight:700;")

        self.fiscal_mode = QComboBox()
        for key, text in FISCAL_MODE_OPTIONS.items():
            self.fiscal_mode.addItem(text, key)
        self.fiscal_mode.setMinimumWidth(330)
        self.fiscal_mode.currentIndexChanged.connect(
            self._update_fiscal_state
        )

        top.addWidget(label)
        top.addWidget(self.fiscal_mode)
        top.addStretch()
        layout.addLayout(top)

        fiscal_grid = QGridLayout()
        fiscal_grid.setHorizontalSpacing(20)
        fiscal_grid.setVerticalSpacing(11)

        left_form = QFormLayout()
        left_form.setHorizontalSpacing(18)
        left_form.setVerticalSpacing(11)
        left_form.addRow(
            "IVA incluido en la venta",
            self._percentage_input("iva_venta"),
        )
        left_form.addRow(
            "IVA incluido en compras y costos",
            self._percentage_input("iva_compras"),
        )
        left_form.addRow(
            "IVA incluido en cargos ML",
            self._percentage_input("iva_cargos_ml"),
        )
        left_form.addRow(
            "Percepciones / pagos a cuenta",
            self._percentage_input(
                "percepciones_pago_cuenta"
            ),
        )

        right = QVBoxLayout()
        right.setSpacing(10)

        self.costs_include_vat = QCheckBox(
            "El costo de reposición, fijos y embalaje incluyen IVA"
        )
        self.ml_charges_include_vat = QCheckBox(
            "Comisión, publicidad y logística de ML incluyen IVA"
        )

        note = QLabel(
            "Las percepciones se muestran como dinero inmovilizado o "
            "pago a cuenta. No reducen la utilidad económica, pero sí "
            "la caja disponible de la operación."
        )
        note.setObjectName("HelperText")
        note.setWordWrap(True)

        right.addWidget(self.costs_include_vat)
        right.addWidget(self.ml_charges_include_vat)
        right.addWidget(note)
        right.addStretch()

        fiscal_grid.addLayout(left_form, 0, 0)
        fiscal_grid.addLayout(right, 0, 1)
        fiscal_grid.setColumnStretch(0, 1)
        fiscal_grid.setColumnStretch(1, 1)
        layout.addLayout(fiscal_grid)

        self.fiscal_inputs = [
            self.inputs["iva_venta"],
            self.inputs["iva_compras"],
            self.inputs["iva_cargos_ml"],
            self.inputs["percepciones_pago_cuenta"],
            self.costs_include_vat,
            self.ml_charges_include_vat,
        ]
        return card

    def _build_rounding_card(self) -> QFrame:
        card, layout = self._card(
            "Presentación comercial",
            "El redondeo se aplica al precio publicado antes "
            "del descuento visible.",
        )

        row = QHBoxLayout()
        label = QLabel("Redondeo comercial")
        label.setStyleSheet("font-weight:600;")

        self.rounding = QComboBox()
        for key, text in ROUNDING_OPTIONS.items():
            self.rounding.addItem(text, key)
        self.rounding.setMinimumWidth(250)

        restore = QPushButton("Restaurar valores validados")
        restore.setProperty("secondary", True)
        restore.setCursor(Qt.CursorShape.PointingHandCursor)
        restore.clicked.connect(self.restore_defaults)

        row.addWidget(label)
        row.addWidget(self.rounding)
        row.addStretch()
        row.addWidget(restore)
        layout.addLayout(row)
        return card

    def _update_fiscal_state(self, *_args) -> None:
        responsible = (
            str(self.fiscal_mode.currentData())
            == "RESPONSABLE_INSCRIPTO"
        )

        for widget in self.fiscal_inputs:
            widget.setEnabled(responsible)

        if responsible:
            self.explanation_text.setText(
                "La venta final se separa en neto e IVA débito. "
                "Los costos y cargos marcados como «incluyen IVA» "
                "generan crédito fiscal. La rentabilidad se mide sobre "
                "la venta neta sin IVA; las percepciones se informan "
                "por separado como efecto de caja."
            )
        else:
            self.explanation_text.setText(
                "Conserva la fórmula histórica: costo y cargos se restan "
                "directamente del precio final bruto. Este modo no separa "
                "IVA débito ni crédito fiscal y mantiene los resultados "
                "anteriores de CommerceFlow."
            )

    def load(self) -> None:
        self.set_config(load_strategy())
        self.status.setText("")

    def restore_defaults(self) -> None:
        self.set_config(StrategyConfig())
        self.status.setText(
            "Valores validados restaurados en pantalla. "
            "Pulsá Guardar estrategia para confirmarlos."
        )

    def set_config(self, config: StrategyConfig) -> None:
        values = {
            "rentabilidad_neta": config.rentabilidad_neta,
            "descuento_visible": config.descuento_visible,
            "comision_ml": config.comision_ml,
            "publicidad": config.publicidad,
            "impuestos": config.impuestos,
            "otros_variables": config.otros_variables,
            "costo_fijo": config.costo_fijo,
            "embalaje": config.embalaje,
            "umbral_envio": config.umbral_envio,
            "umbral_tarifa_alta": config.umbral_tarifa_alta,
            "factor_volumetrico": config.factor_volumetrico,
            "iva_venta": config.iva_venta,
            "iva_compras": config.iva_compras,
            "iva_cargos_ml": config.iva_cargos_ml,
            "percepciones_pago_cuenta":
                config.percepciones_pago_cuenta,
        }

        for key, value in values.items():
            self.inputs[key].setValue(value)

        fiscal_index = self.fiscal_mode.findData(
            config.fiscal_mode
        )
        self.fiscal_mode.setCurrentIndex(
            max(0, fiscal_index)
        )
        self.costs_include_vat.setChecked(
            config.costos_incluyen_iva
        )
        self.ml_charges_include_vat.setChecked(
            config.cargos_ml_incluyen_iva
        )

        rounding_index = self.rounding.findData(config.redondeo)
        self.rounding.setCurrentIndex(
            max(0, rounding_index)
        )
        self._update_fiscal_state()

    def current_config(self) -> StrategyConfig:
        return StrategyConfig(
            rentabilidad_neta=
                self.inputs["rentabilidad_neta"].value(),
            descuento_visible=
                self.inputs["descuento_visible"].value(),
            comision_ml=self.inputs["comision_ml"].value(),
            publicidad=self.inputs["publicidad"].value(),
            impuestos=self.inputs["impuestos"].value(),
            otros_variables=
                self.inputs["otros_variables"].value(),
            costo_fijo=self.inputs["costo_fijo"].value(),
            embalaje=self.inputs["embalaje"].value(),
            umbral_envio=self.inputs["umbral_envio"].value(),
            umbral_tarifa_alta=
                self.inputs["umbral_tarifa_alta"].value(),
            factor_volumetrico=
                self.inputs["factor_volumetrico"].value(),
            redondeo=str(self.rounding.currentData()),
            fiscal_mode=str(self.fiscal_mode.currentData()),
            iva_venta=self.inputs["iva_venta"].value(),
            iva_compras=self.inputs["iva_compras"].value(),
            iva_cargos_ml=
                self.inputs["iva_cargos_ml"].value(),
            costos_incluyen_iva=
                self.costs_include_vat.isChecked(),
            cargos_ml_incluyen_iva=
                self.ml_charges_include_vat.isChecked(),
            percepciones_pago_cuenta=
                self.inputs[
                    "percepciones_pago_cuenta"
                ].value(),
        )

    def save(self) -> None:
        try:
            config = save_strategy(self.current_config())
        except Exception as error:
            QMessageBox.warning(
                self,
                "Revisar estrategia",
                str(error),
            )
            return

        self.status.setText(
            "✓ Estrategia comercial y fiscal guardada localmente."
        )
        self.strategy_saved.emit(config)

        fiscal_label = FISCAL_MODE_OPTIONS.get(
            config.fiscal_mode,
            config.fiscal_mode,
        )
        QMessageBox.information(
            self,
            "Estrategia guardada",
            (
                "La configuración quedó guardada.\n\n"
                f"Modo fiscal: {fiscal_label}\n"
                f"Margen de contribución objetivo: "
                f"{config.rentabilidad_neta:.2f}%\n"
                f"Comisión ML: {config.comision_ml:.2f}%\n"
                f"IIBB / no recuperables: "
                f"{config.impuestos:.2f}%\n"
                f"Percepciones de caja: "
                f"{config.percepciones_pago_cuenta:.2f}%"
            ),
        )
