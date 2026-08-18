"""Calculadora fiscal y comercial de una venta Mercado Libre."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sqlite3

from app.core.fiscal_engine import (
    calculate_fiscal_breakdown,
    required_gross_sale_price,
)
from app.core.pricing_engine import (
    LogisticsData,
    ShippingRate,
    UnitRate,
    _apply_rounding,
    _load_rates,
    _resolve_logistics_charge,
)
from app.services.strategy_service import (
    StrategyConfig,
    validate_strategy,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DATABASE_PATH = DATA_DIR / "priceflow.sqlite3"


@dataclass(slots=True, frozen=True)
class SaleCalculatorInput:
    final_sale_price: float
    replacement_cost: float
    billable_weight_kg: float
    visible_discount_pct: float
    commission_pct: float
    advertising_pct: float
    taxes_pct: float
    installments_pct: float
    other_variables_pct: float
    fixed_cost: float
    packaging_cost: float
    target_margin_pct: float
    logistics_override: float = 0.0
    rounding_mode: str = "TERMINAR_990"
    shipping_threshold: float = 33000.0
    high_shipping_threshold: float = 50000.0

    fiscal_mode: str = "SIMPLE"
    vat_sale_pct: float = 21.0
    vat_purchases_pct: float = 21.0
    vat_ml_charges_pct: float = 21.0
    costs_include_vat: bool = True
    ml_charges_include_vat: bool = True
    tax_advances_pct: float = 0.0


@dataclass(slots=True, frozen=True)
class SaleBreakdown:
    final_sale_price: float
    equivalent_publication_price: float
    visible_discount_amount: float

    sale_net_of_vat: float
    vat_debit: float

    replacement_cost: float
    replacement_cost_net: float
    vat_credit_product: float

    commission: float
    advertising: float
    taxes: float
    installments: float
    other_variables: float
    fixed_costs: float
    unit_cost_ml: float
    shipping_ml: float
    logistics_total: float

    marketplace_charges_net: float
    vat_credit_marketplace: float
    vat_credit_total: float
    vat_balance: float
    tax_advances: float

    total_marketplace_charges: float
    settlement_before_product_cost: float
    payout_deductions: float
    estimated_payout: float
    net_profit: float
    net_margin: float
    cash_profit_after_advances: float
    cash_margin_after_advances: float

    break_even_price: float
    target_final_price: float
    target_publication_price: float
    target_achieved_margin: float
    target_is_valid: bool
    price_gap_to_target: float

    warnings: tuple[str, ...]

    fiscal_mode: str
    logistics_type: str
    logistics_band: str
    logistics_status: str


def _connect() -> sqlite3.Connection:
    if not DATABASE_PATH.exists():
        raise FileNotFoundError(
            "No existe la base local de CommerceFlow."
        )

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def _round(value: float) -> float:
    return round(float(value) + 1e-12, 2)


def _strategy(data: SaleCalculatorInput) -> StrategyConfig:
    strategy = StrategyConfig(
        rentabilidad_neta=data.target_margin_pct,
        descuento_visible=data.visible_discount_pct,
        comision_ml=data.commission_pct,
        publicidad=data.advertising_pct,
        impuestos=data.taxes_pct,
        otros_variables=data.other_variables_pct,
        costo_fijo=data.fixed_cost,
        embalaje=data.packaging_cost,
        umbral_envio=data.shipping_threshold,
        umbral_tarifa_alta=data.high_shipping_threshold,
        factor_volumetrico=4000,
        redondeo=data.rounding_mode,
        fiscal_mode=data.fiscal_mode,
        iva_venta=data.vat_sale_pct,
        iva_compras=data.vat_purchases_pct,
        iva_cargos_ml=data.vat_ml_charges_pct,
        costos_incluyen_iva=data.costs_include_vat,
        cargos_ml_incluyen_iva=data.ml_charges_include_vat,
        percepciones_pago_cuenta=data.tax_advances_pct,
    )
    validate_strategy(strategy)
    return strategy


def _validate(data: SaleCalculatorInput) -> None:
    if data.final_sale_price < 0:
        raise ValueError("El precio de venta no puede ser negativo.")

    if data.replacement_cost < 0:
        raise ValueError("El costo de reposición no puede ser negativo.")

    if data.billable_weight_kg < 0:
        raise ValueError("El peso facturable no puede ser negativo.")

    if data.installments_pct < 0 or data.installments_pct >= 100:
        raise ValueError(
            "El costo de cuotas debe estar entre 0% y 99,99%."
        )

    _strategy(data)


def _load_marketplace_rates() -> tuple[
    list[ShippingRate],
    list[UnitRate],
]:
    with _connect() as connection:
        return _load_rates(connection)


def _logistics_data(weight: float) -> LogisticsData | None:
    if weight <= 0:
        return None

    return LogisticsData(
        physical_weight_kg=weight,
        height_cm=0,
        width_cm=0,
        length_cm=0,
        volumetric_weight_kg=0,
        billable_weight_kg=weight,
    )


def _resolve_charge(
    final_price: float,
    data: SaleCalculatorInput,
    shipping_rates: list[ShippingRate] | None,
    unit_rates: list[UnitRate] | None,
    strategy: StrategyConfig,
) -> dict[str, object]:
    if data.logistics_override > 0:
        return {
            "shipping": data.logistics_override,
            "unit_cost": 0.0,
            "type": "CARGO MANUAL",
            "band": "Definido por el usuario",
            "status": "MANUAL",
        }

    if data.billable_weight_kg <= 0:
        return {
            "shipping": 0.0,
            "unit_cost": 0.0,
            "type": "SIN PESO",
            "band": "Sin peso facturable",
            "status": "SIN DATOS LOGÍSTICOS",
        }

    if shipping_rates is None or unit_rates is None:
        return {
            "shipping": 0.0,
            "unit_cost": 0.0,
            "type": "SIN TARIFAS",
            "band": "Tarifas no disponibles",
            "status": "SIN TARIFAS",
        }

    return _resolve_logistics_charge(
        final_price,
        _logistics_data(data.billable_weight_kg),
        shipping_rates,
        unit_rates,
        strategy,
    )


def _target_price(
    data: SaleCalculatorInput,
    target_margin_pct: float,
    shipping_rates: list[ShippingRate] | None,
    unit_rates: list[UnitRate] | None,
    strategy: StrategyConfig,
) -> tuple[float, float, float, bool]:
    logistics = max(0.0, data.logistics_override)
    final_price = required_gross_sale_price(
        replacement_gross=data.replacement_cost,
        fixed_gross=data.fixed_cost + data.packaging_cost,
        logistics_gross=logistics,
        strategy=strategy,
        target_margin_pct=target_margin_pct,
        extra_ml_rate_pct=data.installments_pct,
        nonrecoverable_rate_override_pct=data.taxes_pct,
        other_rate_override_pct=data.other_variables_pct,
    )

    for _ in range(24):
        charge = _resolve_charge(
            final_price,
            data,
            shipping_rates,
            unit_rates,
            strategy,
        )
        new_logistics = (
            float(charge["shipping"])
            + float(charge["unit_cost"])
        )
        new_final = required_gross_sale_price(
            replacement_gross=data.replacement_cost,
            fixed_gross=data.fixed_cost + data.packaging_cost,
            logistics_gross=new_logistics,
            strategy=strategy,
            target_margin_pct=target_margin_pct,
            extra_ml_rate_pct=data.installments_pct,
            nonrecoverable_rate_override_pct=data.taxes_pct,
            other_rate_override_pct=data.other_variables_pct,
        )

        if abs(new_final - final_price) < 0.01:
            final_price = new_final
            break

        final_price = new_final

    discount = data.visible_discount_pct / 100.0

    if discount >= 1:
        return 0.0, 0.0, 0.0, False

    publication = _apply_rounding(
        final_price / (1.0 - discount),
        data.rounding_mode,
    )

    # El redondeo puede mover el precio a otra banda logística (por ejemplo,
    # al cruzar los umbrales de costo por unidad o envío). Revalidamos siempre
    # con el precio que efectivamente se publicará y sólo permitimos ajustes
    # hacia arriba para no perder el margen objetivo.
    for _ in range(24):
        rounded_final = publication * (1.0 - discount)
        charge = _resolve_charge(
            rounded_final,
            data,
            shipping_rates,
            unit_rates,
            strategy,
        )
        logistics = (
            float(charge["shipping"])
            + float(charge["unit_cost"])
        )
        required_final = required_gross_sale_price(
            replacement_gross=data.replacement_cost,
            fixed_gross=data.fixed_cost + data.packaging_cost,
            logistics_gross=logistics,
            strategy=strategy,
            target_margin_pct=target_margin_pct,
            extra_ml_rate_pct=data.installments_pct,
            nonrecoverable_rate_override_pct=data.taxes_pct,
            other_rate_override_pct=data.other_variables_pct,
        )
        required_publication = _apply_rounding(
            required_final / (1.0 - discount),
            data.rounding_mode,
        )
        new_publication = max(publication, required_publication)

        if abs(new_publication - publication) < 0.01:
            break
        publication = new_publication

    rounded_final = publication * (1.0 - discount)
    final_charge = _resolve_charge(
        rounded_final,
        data,
        shipping_rates,
        unit_rates,
        strategy,
    )
    final_logistics = (
        float(final_charge["shipping"])
        + float(final_charge["unit_cost"])
    )
    final_fiscal = calculate_fiscal_breakdown(
        sale_gross=rounded_final,
        replacement_gross=data.replacement_cost,
        fixed_gross=data.fixed_cost + data.packaging_cost,
        logistics_gross=final_logistics,
        strategy=strategy,
        extra_ml_rate_pct=data.installments_pct,
        nonrecoverable_rate_override_pct=data.taxes_pct,
        other_rate_override_pct=data.other_variables_pct,
    )
    achieved_margin = final_fiscal.economic_margin
    logistics_valid = str(final_charge["status"]) in {"OK", "MANUAL"}
    margin_valid = achieved_margin + 0.000001 >= target_margin_pct / 100.0

    return (
        _round(rounded_final),
        _round(publication),
        achieved_margin,
        logistics_valid and margin_valid,
    )


def calculate_sale_breakdown(
    data: SaleCalculatorInput,
) -> SaleBreakdown:
    _validate(data)
    strategy = _strategy(data)

    try:
        shipping_rates, unit_rates = _load_marketplace_rates()
    except Exception:
        shipping_rates = None
        unit_rates = None

    final_price = float(data.final_sale_price)
    charge = _resolve_charge(
        final_price,
        data,
        shipping_rates,
        unit_rates,
        strategy,
    )
    unit_cost = float(charge["unit_cost"])
    shipping = float(charge["shipping"])
    logistics_total = unit_cost + shipping
    fixed_costs = data.fixed_cost + data.packaging_cost

    fiscal = calculate_fiscal_breakdown(
        sale_gross=final_price,
        replacement_gross=data.replacement_cost,
        fixed_gross=fixed_costs,
        logistics_gross=logistics_total,
        strategy=strategy,
        extra_ml_rate_pct=data.installments_pct,
        nonrecoverable_rate_override_pct=data.taxes_pct,
        other_rate_override_pct=data.other_variables_pct,
    )

    # Indicador operativo equivalente a "Recibís" de Mercado Libre.
    # Representa el dinero estimado que queda acreditado por la venta antes
    # de descontar producto, publicidad, embalaje y otros costos internos.
    # Incluye sólo conceptos que pueden descontarse de la liquidación:
    # comisión, financiación, logística, impuestos no recuperables y
    # percepciones/pagos a cuenta configurados.
    payout_deductions = (
        fiscal.commission_gross
        + fiscal.extra_ml_gross
        + logistics_total
        + fiscal.nonrecoverable_taxes
        + fiscal.tax_advances
    )
    estimated_payout = final_price - payout_deductions

    discount = data.visible_discount_pct / 100.0
    publication = (
        final_price / (1.0 - discount)
        if 0 <= discount < 1
        else 0.0
    )
    discount_amount = max(0.0, publication - final_price)

    break_even, _, _, break_even_valid = _target_price(
        data,
        target_margin_pct=0.0,
        shipping_rates=shipping_rates,
        unit_rates=unit_rates,
        strategy=strategy,
    )
    (
        target_final,
        target_publication,
        target_achieved_margin,
        target_is_valid,
    ) = _target_price(
        data,
        target_margin_pct=data.target_margin_pct,
        shipping_rates=shipping_rates,
        unit_rates=unit_rates,
        strategy=strategy,
    )

    warnings: list[str] = []
    logistics_status = str(charge["status"])
    if logistics_status not in {"OK", "MANUAL"}:
        warnings.append(
            "El cálculo no está validado: falta un cargo logístico "
            "confiable para el peso y la banda de precio indicados."
        )
    if data.replacement_cost <= 0:
        warnings.append(
            "El costo de reposición es cero; el margen no representa "
            "una operación comercial completa."
        )
    if not target_is_valid:
        warnings.append(
            "El precio objetivo no pudo validarse contra margen y "
            "logística después del redondeo."
        )
    if not break_even_valid:
        warnings.append(
            "El punto de equilibrio es orientativo porque la logística "
            "no quedó validada."
        )

    return SaleBreakdown(
        final_sale_price=_round(final_price),
        equivalent_publication_price=_round(publication),
        visible_discount_amount=_round(discount_amount),
        sale_net_of_vat=_round(fiscal.sale_net),
        vat_debit=_round(fiscal.vat_debit),
        replacement_cost=_round(data.replacement_cost),
        replacement_cost_net=_round(fiscal.replacement_net),
        vat_credit_product=_round(fiscal.vat_credit_product),
        commission=_round(fiscal.commission_gross),
        advertising=_round(fiscal.advertising_gross),
        taxes=_round(fiscal.nonrecoverable_taxes),
        installments=_round(fiscal.extra_ml_gross),
        other_variables=_round(fiscal.other_variables),
        fixed_costs=_round(fixed_costs),
        unit_cost_ml=_round(unit_cost),
        shipping_ml=_round(shipping),
        logistics_total=_round(logistics_total),
        marketplace_charges_net=_round(
            fiscal.marketplace_charges_net
        ),
        vat_credit_marketplace=_round(
            fiscal.vat_credit_marketplace
        ),
        vat_credit_total=_round(fiscal.vat_credit_total),
        vat_balance=_round(fiscal.vat_balance),
        tax_advances=_round(fiscal.tax_advances),
        total_marketplace_charges=_round(
            fiscal.marketplace_charges_gross
        ),
        settlement_before_product_cost=_round(
            fiscal.settlement_before_product_cost_gross
        ),
        payout_deductions=_round(payout_deductions),
        estimated_payout=_round(estimated_payout),
        net_profit=_round(fiscal.economic_profit),
        net_margin=fiscal.economic_margin,
        cash_profit_after_advances=_round(
            fiscal.cash_profit_after_advances
        ),
        cash_margin_after_advances=
            fiscal.cash_margin_after_advances,
        break_even_price=_round(break_even),
        target_final_price=_round(target_final),
        target_publication_price=_round(target_publication),
        target_achieved_margin=target_achieved_margin,
        target_is_valid=target_is_valid,
        price_gap_to_target=_round(final_price - target_final),
        warnings=tuple(warnings),
        fiscal_mode=strategy.fiscal_mode,
        logistics_type=str(charge["type"]),
        logistics_band=str(charge["band"]),
        logistics_status=str(charge["status"]),
    )
